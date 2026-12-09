"""Run the checks against BigQuery. This is the only part that reads the data, so a new data source replaces this file."""

import os
import pickle
import sys
from pathlib import Path

import pandas as pd

from bq import fill_settings, load_sql, run_query
from build_sql import (
    co_missing_sql,
    daily_coverage_sql,
    field_coverage_sql,
    items_coverage_per_event_sql,
    items_coverage_per_product_sql,
    value_type_sql,
)
from checks import (
    audit_events,
    check_has_data,
    find_coverage_drops,
    find_coverage_shifts,
    find_dependency_breaks,
    find_field_gaps,
    find_linked_gaps,
    find_low_days,
    find_missing_days,
    find_repeated_item_counts,
    find_type_mismatches,
)
from plan import check_locations, load_dependencies, load_events_plan, load_field_plan
from run_duck import run_all_checks_duckdb
from settings import load_settings

QUERIES = Path(__file__).parent / "queries" / "checks"
SNAPSHOT = Path(__file__).parent / "demo" / "results.pkl"
DEMO = os.environ.get("AUDITOR_DEMO") == "1"


def query(name: str) -> pd.DataFrame:
    """Run one of the SQL files in queries/checks/."""
    return run_query(load_sql(QUERIES / name))


def daily_event_counts() -> pd.DataFrame:
    """Return how many times each event fired on each day."""
    return query("daily_event_counts.sql")


def run_event_check() -> dict[str, set[str]]:
    """Compare the tracking plan's active events with the events in BigQuery."""
    observed_events = set(query("event_counts.sql")["event_name"].tolist())
    return audit_events(load_events_plan(), observed_events)


def items_coverage(plan: pd.DataFrame, measured_per: str) -> pd.DataFrame:
    """Measure the plan's required items fields, either per product or per event."""
    rows = plan[
        (plan["location"] == "items")
        & (plan["required"] == "yes")
        & (plan["status"] == "active")
        & (plan["measured_per"] == measured_per)
    ]
    fields = sorted(set(zip(rows["field_name"], rows["type"], strict=True)))
    if not fields:
        return pd.DataFrame(columns=["event_name", "field_name", "coverage_rate", "measured_per"])
    build = items_coverage_per_product_sql if measured_per == "product" else items_coverage_per_event_sql
    return run_query(fill_settings(build(fields))).assign(measured_per=measured_per)


def event_row_coverage(plan: pd.DataFrame) -> pd.DataFrame:
    """Measure the plan's required ecommerce, geo, device and top-level fields, each on its own event."""
    rows = plan[
        plan["location"].isin(["ecommerce", "geo", "device", "top_level"])
        & (plan["required"] == "yes")
        & (plan["status"] == "active")
    ]
    if rows.empty:
        return pd.DataFrame(columns=["event_name", "field_name", "coverage_rate", "measured_per"])
    fields = list(zip(rows["event_name"], rows["location"], rows["field_name"], rows["type"], strict=True))
    return run_query(fill_settings(field_coverage_sql(fields))).assign(measured_per="event")


def run_field_check(observed: set[str], settings: dict) -> pd.DataFrame:
    """Compare the field plan with field coverage in BigQuery, for the events that arrived."""
    plan = load_field_plan()
    coverage = pd.concat(
        [
            query("event_params_coverage.sql").assign(measured_per="event"),
            items_coverage(plan, "product"),
            items_coverage(plan, "event"),
            event_row_coverage(plan),
        ]
    )
    required = plan[
        (plan["required"] == "yes")
        & (plan["location"].isin(["event_params", "items", "ecommerce", "geo", "device", "top_level"]))
        & (plan["status"] == "active")
    ][["event_name", "field_name", "location", "measured_per"]]
    return find_field_gaps(required, coverage, min_coverage=settings["min_coverage"], observed=observed)


def per_event_fields() -> pd.DataFrame:
    """Return the plan's required, active fields measured per event, for every event."""
    plan = load_field_plan()
    return plan[
        (plan["required"] == "yes")
        & (plan["status"] == "active")
        & (plan["measured_per"] == "event")
        & (plan["location"].isin(["event_params", "ecommerce", "items", "geo", "device", "top_level"]))
    ]


def daily_coverage(rows: pd.DataFrame) -> pd.DataFrame:
    """Count, per day, the records of each event that sent each of its required fields, in one query."""
    if rows.empty:
        return pd.DataFrame(columns=["event_date", "event_name", "field_name", "present", "total"])
    fields = list(zip(rows["event_name"], rows["location"], rows["field_name"], rows["type"], strict=True))
    return run_query(fill_settings(daily_coverage_sql(fields)))


def run_co_missing_check(rows: pd.DataFrame) -> pd.DataFrame:
    """Count each event's records missing each pair of its required fields, for every event with at least two."""
    results = []
    for event, event_rows in rows.groupby("event_name"):
        if len(event_rows) < 2:
            continue
        fields = list(zip(event_rows["location"], event_rows["field_name"], event_rows["type"], strict=True))
        results.append(run_query(fill_settings(co_missing_sql(event, fields))))
    if not results:
        return pd.DataFrame(
            columns=["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both", "total"]
        )
    return pd.concat(results, ignore_index=True)


def run_type_check() -> pd.DataFrame:
    """Find days when an event_params field arrived with a different type than the plan sets."""
    plan = load_field_plan()
    rows = plan[(plan["location"] == "event_params") & (plan["status"] == "active")]
    if rows.empty:
        counts = pd.DataFrame(
            columns=["event_date", "event_name", "field_name", "text_values", "number_values", "total"]
        )
    else:
        counts = run_query(
            fill_settings(value_type_sql(list(zip(rows["event_name"], rows["field_name"], strict=True))))
        )
    return find_type_mismatches(counts, rows)


def run_dependency_check(daily: pd.DataFrame, settings: dict) -> pd.DataFrame:
    """Find events that fired more often than the event they require."""
    dependencies = load_dependencies()
    if dependencies is None:
        return pd.DataFrame(columns=["event_date", "event_name", "requires", "reason", "event_count", "required_count"])
    return find_dependency_breaks(daily, dependencies, alpha=settings["alpha"])


def run_item_count_check(settings: dict) -> tuple[pd.DataFrame, set[str]]:
    """Find events where most records carry the same number of products, and return every event checked."""
    counts = query("items_per_event.sql")
    return find_repeated_item_counts(counts, min_share=settings["repeated_count_share"]), set(counts["event_name"])


def run_all_checks() -> dict:
    """Run every check on the source set in settings.toml and return the results together."""
    settings = load_settings()
    if settings["source"] == "duckdb":
        return run_all_checks_duckdb()
    check_locations(load_field_plan(), "bigquery")
    daily = daily_event_counts()
    check_has_data(daily, settings["start_date"], settings["end_date"])
    repeated, checked = run_item_count_check(settings)
    observed = set(daily["event_name"])
    rows = per_event_fields()
    rows = rows[rows["event_name"].isin(observed)]
    counts = daily_coverage(rows)
    pairs = list(zip(rows["event_name"], rows["field_name"], strict=True))
    return {
        "events": run_event_check(),
        "field_gaps": run_field_check(observed, settings),
        "co_missing": find_linked_gaps(run_co_missing_check(rows), alpha=settings["alpha"]),
        "coverage_drops": find_coverage_drops(
            counts,
            pairs,
            max_drop=settings["max_drop"],
            min_records=settings["min_records_per_day"],
            alpha=settings["alpha"],
        ),
        "coverage_shifts": find_coverage_shifts(
            counts,
            pairs,
            window=settings["shift_window_days"],
            max_drop=settings["max_drop"],
            min_records=settings["min_records_per_day"],
            alpha=settings["alpha"],
        ),
        "type_mismatches": run_type_check(),
        "dependency_breaks": run_dependency_check(daily, settings),
        "repeated_item_counts": repeated,
        "item_count_events_checked": checked,
        "not_run": {},
        "daily_event_counts": daily,
        "missing_days": find_missing_days(daily),
        "low_days": find_low_days(daily, min_ratio=settings["low_day_ratio"]),
        "settings": settings,
    }


def save_snapshot(results: dict) -> None:
    """Save the results so the demo app can show them without BigQuery."""
    SNAPSHOT.parent.mkdir(exist_ok=True)
    with open(SNAPSHOT, "wb") as f:
        pickle.dump(results, f)


def load_snapshot() -> dict:
    """Load the results saved for the demo app."""
    with open(SNAPSHOT, "rb") as f:
        return pickle.load(f)


if __name__ == "__main__":
    results = run_all_checks()
    print("Planned events never received:", sorted(results["events"]["missing_in_data"]))
    print("Events not in the plan:", sorted(results["events"]["not_in_plan"]))
    print("Deprecated events still firing:", sorted(results["events"]["deprecated_still_firing"]))
    print("Field gaps:", len(results["field_gaps"]))
    print("Field pairs missing together:", int((results["co_missing"]["missing_both"] > 0).sum()))
    print("Coverage drop days:", len(results["coverage_drops"]))
    print("Coverage shift days:", len(results["coverage_shifts"]))
    print("Type mismatch days:", len(results["type_mismatches"]))
    print("Dependency breaks:", len(results["dependency_breaks"]))
    print("Events with repeated product counts:", sorted(results["repeated_item_counts"]["event_name"]))
    print("Missing days:", {event: len(days) for event, days in results["missing_days"].items()})
    print("Low days:", len(results["low_days"]))
    if "--snapshot" in sys.argv:
        save_snapshot(results)
