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
    ga4_schema_sql,
    ga4_table_dates_sql,
    items_coverage_per_event_sql,
    items_coverage_per_product_sql,
    value_type_sql,
)
from checks import (
    CO_MISSING_COLUMNS,
    audit_events,
    check_has_data,
    covered_dates_hint,
    events_not_expected,
    find_coverage_drops,
    find_coverage_shifts,
    find_days_without_data,
    find_dependency_breaks,
    find_field_gaps,
    find_linked_gaps,
    find_low_days,
    find_missing_days,
    find_repeated_item_counts,
    find_type_mismatches,
    format_date,
    unreadable_dates_message,
)
from plan import (
    SOURCE_LOCATIONS,
    check_dependency_events,
    check_field_events,
    check_ga4_columns,
    check_locations,
    load_dependencies,
    load_events_plan,
    load_field_plan,
    load_holidays,
)
from run_duck import run_all_checks_duckdb
from settings import check_last_complete_day, load_settings, use_settings

QUERIES = Path(__file__).parent / "queries" / "checks"
SNAPSHOT = Path(__file__).parent / "demo" / "results.pkl"
DEMO = os.environ.get("AUDITOR_DEMO") == "1"

# Field coverage from every query, labelled with the field's location, so a field is never matched
# to the coverage of a field with the same name elsewhere (e.g. transaction_id in event_params and in ecommerce).
COVERAGE_COLUMNS = ["event_name", "field_name", "location", "coverage_rate", "measured_per"]


def query(name: str) -> pd.DataFrame:
    """Run one of the SQL files in queries/checks/."""
    return run_query(load_sql(QUERIES / name))


def ga4_schema(settings: dict) -> dict[str, set[str]]:
    """Return each column path the audit's scans can read (e.g. geo.country), in lower case, with its BigQuery types.

    A column can have more than one type when the export changed it within the dates, so every type is kept.
    """
    columns = run_query(ga4_schema_sql(settings["table"], settings["start_date"], settings["end_date"]))
    if not columns["in_range"].any():
        start, end = settings["start_date"], settings["end_date"]
        no_tables = f"No tables match {settings['table']} between {format_date(start)} and {format_date(end)}."
        # One more metadata query, only when there is nothing to audit, to say which dates the export covers. If it
        # fails, the dates are still the problem: its error would send the user to check their login instead.
        try:
            days = run_query(ga4_table_dates_sql(settings["table"]))
        except ValueError:
            raise ValueError(f"{no_tables} Check the table and the dates in Setup.") from None
        first, last = (days["first_day"].iloc[0], days["last_day"].iloc[0]) if not days.empty else (None, None)
        if pd.isna(first):
            raise ValueError(f"No daily tables match {settings['table']}. Check the table in Setup.")
        raise ValueError(f"{no_tables} {covered_dates_hint(start, end, first, last, 'Its daily tables run')}")
    schema: dict[str, set[str]] = {}
    for path, data_type in zip(columns["field_path"], columns["data_type"], strict=True):
        schema.setdefault(path.lower(), set()).add(data_type)
    return schema


def daily_event_counts() -> pd.DataFrame:
    """Return how many times each event fired on each day."""
    return query("daily_event_counts.sql")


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
        return pd.DataFrame(columns=COVERAGE_COLUMNS)
    build = items_coverage_per_product_sql if measured_per == "product" else items_coverage_per_event_sql
    return run_query(fill_settings(build(fields))).assign(location="items", measured_per=measured_per)


def event_row_coverage(plan: pd.DataFrame) -> pd.DataFrame:
    """Measure the plan's required ecommerce, geo, device and top-level fields, each on its own event."""
    rows = plan[
        plan["location"].isin(SOURCE_LOCATIONS["bigquery"] - {"event_params", "items"})
        & (plan["required"] == "yes")
        & (plan["status"] == "active")
    ]
    if rows.empty:
        return pd.DataFrame(columns=COVERAGE_COLUMNS)
    fields = list(zip(rows["event_name"], rows["location"], rows["field_name"], rows["type"], strict=True))
    return run_query(fill_settings(field_coverage_sql(fields))).assign(measured_per="event")


def run_field_check(plan: pd.DataFrame, observed: set[str], settings: dict) -> pd.DataFrame:
    """Compare the field plan with field coverage in BigQuery, for the events that arrived."""
    coverage = pd.concat(
        [
            query("event_params_coverage.sql").assign(location="event_params", measured_per="event"),
            items_coverage(plan, "product"),
            items_coverage(plan, "event"),
            event_row_coverage(plan),
        ]
    )
    required = plan[(plan["required"] == "yes") & (plan["status"] == "active")][
        ["event_name", "field_name", "location", "measured_per"]
    ]
    return find_field_gaps(required, coverage, min_coverage=settings["min_coverage"], observed=observed)


def per_event_fields(plan: pd.DataFrame) -> pd.DataFrame:
    """Return the plan's required, active fields measured per event, for every event."""
    return plan[(plan["required"] == "yes") & (plan["status"] == "active") & (plan["measured_per"] == "event")]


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
        return pd.DataFrame(columns=CO_MISSING_COLUMNS)
    return pd.concat(results, ignore_index=True)


def run_type_check(plan: pd.DataFrame) -> pd.DataFrame:
    """Find days when an event_params field arrived with a different type than the plan sets."""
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


def run_dependency_check(daily: pd.DataFrame, dependencies: pd.DataFrame | None, settings: dict) -> pd.DataFrame:
    """Find events that fired more often than the event they require."""
    return find_dependency_breaks(daily, dependencies, alpha=settings["alpha"])


def run_item_count_check(settings: dict) -> tuple[pd.DataFrame, set[str]]:
    """Find events where most records carry the same number of products, and return every event checked."""
    counts = query("items_per_event.sql")
    return find_repeated_item_counts(counts, min_share=settings["repeated_count_share"]), set(counts["event_name"])


def run_all_checks() -> dict:
    """Run every check on the source set in settings.toml and return the results together.

    The settings are read once: every later read during the run gets the same ones, even if Setup saves meanwhile.
    """
    settings = load_settings()
    with use_settings(settings):
        return audit(settings)


def audit(settings: dict) -> dict:
    """Run every check with these settings (see run_all_checks)."""
    # Before anything is read, so dates ending on days still loading cost no queries.
    check_last_complete_day(settings)
    if settings["source"] == "duckdb":
        return run_all_checks_duckdb()
    # Read and check every plan file before the first query, so a plan mistake costs no BigQuery scans.
    events = load_events_plan()
    plan = load_field_plan()
    dependencies = load_dependencies()
    load_holidays()  # Used by the ticket descriptions, checked now so a bad calendar can't fail after the queries.
    check_field_events(plan, events)
    check_dependency_events(dependencies, events)
    check_locations(plan, "bigquery")
    check_ga4_columns(plan, ga4_schema(settings))
    daily = daily_event_counts()
    check_has_data(daily, settings["start_date"], settings["end_date"])
    repeated, checked = run_item_count_check(settings)
    observed = set(daily["event_name"])
    rows = per_event_fields(plan)
    rows = rows[rows["event_name"].isin(observed)]
    counts = daily_coverage(rows)
    pairs = list(zip(rows["event_name"], rows["field_name"], strict=True))
    return {
        # The events that arrived come from the daily counts already read, so no other query is paid for.
        "events": audit_events(events, observed),
        "field_gaps": run_field_check(plan, observed, settings),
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
        "type_mismatches": run_type_check(plan),
        "dependency_breaks": run_dependency_check(daily, dependencies, settings),
        "repeated_item_counts": repeated,
        "item_count_events_checked": checked,
        "not_run": {},
        "unreadable_dates": {},  # BigQuery picks each record's day by its daily table, so every record has one.
        "daily_event_counts": daily,
        "missing_days": find_missing_days(daily, events_not_expected(events)),
        "low_days": find_low_days(daily, settings["low_day_ratio"], events_not_expected(events)),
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


def print_summary(results: dict) -> None:
    """Print how many problems each check found, for running the audit from the terminal."""
    # Runs saved before these were counted have none to show.
    if unreadable := results.get("unreadable_dates"):
        print(unreadable_dates_message(unreadable))
    print("Planned events never received:", sorted(results["events"]["missing_in_data"]))
    print("Events not in the plan:", sorted(results["events"]["not_in_plan"]))
    print("Deprecated events still firing:", sorted(results["events"]["deprecated_still_firing"]))
    print("Field gaps:", len(results["field_gaps"]))
    print("Field pairs missing together:", int((results["co_missing"]["missing_both"] > 0).sum()))
    # Days, not rows: one day can have several events or fields flagged.
    print("Coverage drop days:", results["coverage_drops"]["event_date"].nunique())
    print("Coverage shift days:", results["coverage_shifts"]["event_date"].nunique())
    print("Type mismatch days:", results["type_mismatches"]["event_date"].nunique())
    print("Dependency breaks:", len(results["dependency_breaks"]))
    print("Events with repeated product counts:", sorted(results["repeated_item_counts"]["event_name"]))
    settings = results["settings"]
    no_data = find_days_without_data(results["daily_event_counts"], settings["start_date"], settings["end_date"])
    print("Days with no data at all:", len(no_data))
    missing = {event: len(days) for event, days in results["missing_days"].items()}
    print("Missing days while other events arrived:", missing)
    print("Low days:", results["low_days"]["event_date"].nunique())


if __name__ == "__main__":
    results = run_all_checks()
    print_summary(results)
    if "--snapshot" in sys.argv:
        save_snapshot(results)
