"""Run the checks on a DuckDB database with one table per event, the same way run_checks.py does on BigQuery."""

from pathlib import Path

import duckdb
import pandas as pd

import duck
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
    find_type_mismatches,
)
from plan import load_dependencies, load_events_plan, load_field_plan
from settings import load_settings

ROOT = Path(__file__).parent

NO_ITEM_CHECK = pd.DataFrame(columns=["event_name", "items_in_event", "events", "total", "share", "max_items"])


def connect() -> duckdb.DuckDBPyConnection:
    """Open the DuckDB file named in settings.toml, read-only, or explain how to get it if it is missing."""
    path = ROOT / load_settings()["database"]
    if not path.exists():
        raise ValueError(
            f"No database at {path}. Check the database setting, "
            "or build the shop sample with: python samples/make_shop_db.py"
        )
    return duckdb.connect(str(path), read_only=True)


def required_columns() -> pd.DataFrame:
    """Return the plan's required, active fields stored as columns."""
    plan = active_columns()
    return plan[plan["required"] == "yes"]


def active_columns() -> pd.DataFrame:
    """Return the plan's active fields stored as columns, required or not."""
    plan = load_field_plan()
    return plan[(plan["location"] == "column") & (plan["status"] == "active")]


def run_all_checks_duckdb() -> dict:
    """Run every check the DuckDB connector supports, returning the same keys as run_checks.run_all_checks."""
    settings = load_settings()
    start, end = settings["start_date"], settings["end_date"]
    min_records = settings["min_records_per_day"]
    fields = required_columns()
    typed = active_columns()
    pairs = list(zip(fields["event_name"], fields["field_name"], strict=True))
    with connect() as con:
        daily = duck.daily_event_counts(con, start, end)
        check_has_data(daily, start, end)
        arrived = fields[fields["event_name"].isin(set(daily["event_name"]))]
        arrived_pairs = list(zip(arrived["event_name"], arrived["field_name"], strict=True))
        field_coverage = duck.field_coverage(con, pairs, start, end)
        event_daily = duck.daily_coverage(con, arrived_pairs, start, end)
        missing_pairs = [
            duck.co_missing(con, event, event_rows["field_name"].tolist(), start, end)
            for event, event_rows in arrived.groupby("event_name")
            if len(event_rows) >= 2
        ]
        value_types = duck.value_types(
            con, list(zip(typed["event_name"], typed["field_name"], typed["type"], strict=True)), start, end
        )
    co_missing_columns = ["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both"]
    co_missing = (
        pd.concat(missing_pairs, ignore_index=True) if missing_pairs else pd.DataFrame(columns=co_missing_columns)
    )
    totals = daily.groupby("event_name")["event_count"].sum().astype(int).to_dict()
    dependencies = load_dependencies()
    return {
        "events": audit_events(load_events_plan(), set(daily["event_name"])),
        "field_gaps": find_field_gaps(
            fields[["event_name", "field_name", "location", "measured_per"]],
            field_coverage,
            min_coverage=settings["min_coverage"],
            observed=set(daily["event_name"]),
        ),
        "co_missing": find_linked_gaps(co_missing, totals, alpha=settings["alpha"]),
        "coverage_drops": find_coverage_drops(
            event_daily, arrived_pairs, max_drop=settings["max_drop"], min_records=min_records, alpha=settings["alpha"]
        ),
        "coverage_shifts": find_coverage_shifts(
            event_daily,
            arrived_pairs,
            window=settings["shift_window_days"],
            max_drop=settings["max_drop"],
            min_records=min_records,
            alpha=settings["alpha"],
        ),
        "type_mismatches": find_type_mismatches(value_types, typed),
        "dependency_breaks": find_dependency_breaks(daily, dependencies, alpha=settings["alpha"])
        if dependencies is not None
        else pd.DataFrame(columns=["event_date", "event_name", "requires", "reason", "event_count", "required_count"]),
        "repeated_item_counts": NO_ITEM_CHECK,
        "item_count_events_checked": set(),
        "not_run": {
            "repeated_item_counts": "this data stores one product per record, so there are no product lists to count."
        },
        "daily_event_counts": daily,
        "missing_days": find_missing_days(daily),
        "low_days": find_low_days(daily, min_ratio=settings["low_day_ratio"]),
        "settings": settings,
    }
