"""Run the checks on a DuckDB database with one table per event, the same way run_checks.py does on BigQuery."""
from pathlib import Path

import duckdb
import pandas as pd

import duck
from bq import load_settings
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
)
from plan import load_dependencies, load_events_plan, load_field_plan

ROOT = Path(__file__).parent

NO_TYPE_CHECK = pd.DataFrame(columns=["event_date", "event_name", "field_name", "type", "wrong_type", "total", "text_values", "number_values", "empty_values"])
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
    plan = load_field_plan()
    return plan[(plan["location"] == "column") & (plan["required"] == "yes") & (plan["status"] == "active")]


def run_all_checks_duckdb() -> dict:
    """Run every check the DuckDB connector supports, returning the same keys as run_checks.run_all_checks."""
    settings = load_settings()
    start, end = settings["start_date"], settings["end_date"]
    min_records = settings["min_records_per_day"]
    con = connect()
    fields = required_columns()
    pairs = list(zip(fields["event_name"], fields["field_name"], strict=True))
    purchase_fields = fields[fields["event_name"] == "purchase"]["field_name"].tolist()
    daily = duck.daily_event_counts(con, start, end)
    check_has_data(daily, start, end)
    purchases = int(daily.loc[daily["event_name"] == "purchase", "event_count"].sum())
    purchase_daily = duck.daily_coverage(con, [("purchase", field) for field in purchase_fields], start, end)
    dependencies = load_dependencies()
    return {
        "events": audit_events(load_events_plan(), set(daily["event_name"])),
        "field_gaps": find_field_gaps(fields[["event_name", "field_name", "location", "measured_per"]], duck.field_coverage(con, pairs, start, end), observed=set(daily["event_name"])),
        "co_missing": find_linked_gaps(duck.co_missing(con, "purchase", purchase_fields, start, end), purchases),
        "coverage_drops": find_coverage_drops(purchase_daily, purchase_fields, min_records=min_records).assign(event_name="purchase"),
        "coverage_shifts": find_coverage_shifts(purchase_daily, purchase_fields, min_records=min_records).assign(event_name="purchase"),
        "type_mismatches": NO_TYPE_CHECK,
        "dependency_breaks": find_dependency_breaks(daily, dependencies) if dependencies is not None else pd.DataFrame(columns=["event_date", "event_name", "requires", "reason", "event_count", "required_count"]),
        "repeated_item_counts": NO_ITEM_CHECK,
        "item_count_events_checked": set(),
        "daily_event_counts": daily,
        "missing_days": find_missing_days(daily),
        "low_days": find_low_days(daily),
    }
