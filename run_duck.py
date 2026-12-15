"""Run the checks on a DuckDB database with one table per event, the same way run_checks.py does on BigQuery."""

from collections.abc import Iterable
from pathlib import Path

import duckdb
import pandas as pd

import duck
from checks import (
    CO_MISSING_COLUMNS,
    audit_events,
    events_not_expected,
    find_coverage_drops,
    find_coverage_shifts,
    find_dependency_breaks,
    find_field_gaps,
    find_linked_gaps,
    find_low_days,
    find_missing_days,
    find_type_mismatches,
    no_data_message,
    unreadable_dates_message,
)
from plan import (
    check_dependency_events,
    check_event_case,
    check_field_events,
    check_locations,
    load_dependencies,
    load_events_plan,
    load_field_plan,
    load_holidays,
)
from settings import APP_FOLDER, load_settings

NO_ITEM_CHECK = pd.DataFrame(columns=["event_name", "items_in_event", "events", "total", "share", "max_items"])


def connect() -> duckdb.DuckDBPyConnection:
    """Open the DuckDB file named in settings.toml, read-only, or explain why it can't be opened."""
    return open_database(APP_FOLDER / load_settings()["database"])


def check_database(path: Path) -> None:
    """Stop with a clear message unless the file is a DuckDB database with at least one event table.

    Run when a database is picked in Setup, so a wrong file (e.g. a CSV) is caught before it is saved.
    """
    with open_database(path) as con:
        try:
            tables = duck.event_tables(con)
        except duckdb.Error as error:
            raise ValueError(f"Could not read the database at {path}: {error}") from error
    if not tables:
        raise ValueError(
            f"The database at {path} has no event tables. The audit reads one table per event, "
            "each with an event_date column."
        )


def check_database_exists(path: Path) -> None:
    """Raise ValueError saying how to fix it when there is no database file at path."""
    if not path.is_file():
        raise ValueError(
            f"No database at {path}. Check the database setting, "
            "or build the shop sample with: python samples/make_shop_db.py"
        )


def open_database(path: Path) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB file read-only, or explain why it can't be opened."""
    check_database_exists(path)
    try:
        return duckdb.connect(str(path), read_only=True)
    except duckdb.Error as error:
        raise ValueError(f"Could not open the database at {path}: {error}") from error


def active_columns(plan: pd.DataFrame) -> pd.DataFrame:
    """Return the plan's active fields stored as columns, required or not."""
    return plan[(plan["location"] == "column") & (plan["status"] == "active")]


def plan_spelling(tables: Iterable[str], events: pd.DataFrame) -> list[str]:
    """Name each table's event as events.csv spells it: table names ignore case, so Purchase is the purchase table."""
    spelling = {name.lower(): name for name in events["event_name"]}
    return [spelling.get(table.lower(), table) for table in tables]


def run_all_checks_duckdb() -> dict:
    """Run every check the DuckDB connector supports, returning the same keys as run_checks.run_all_checks."""
    settings = load_settings()
    start, end = settings["start_date"], settings["end_date"]
    min_records = settings["min_records_per_day"]
    # Read and check every plan file before the first query.
    events = load_events_plan()
    plan = load_field_plan()
    dependencies = load_dependencies()
    load_holidays()  # Used by the ticket descriptions, checked now so a bad calendar can't fail after the queries.
    check_field_events(plan, events)
    check_dependency_events(dependencies, events)
    check_locations(plan, "duckdb")
    check_event_case(events)
    typed = active_columns(plan)
    fields = typed[typed["required"] == "yes"]
    try:
        with connect() as con:
            unreadable = duck.unreadable_dates(con)
            unreadable = dict(zip(plan_spelling(unreadable, events), unreadable.values(), strict=True))
            daily = duck.daily_event_counts(con, start, end)
            daily = daily.assign(event_name=plan_spelling(daily["event_name"], events))
            if daily.empty:
                # Say which dates the data covers, so the right ones can be set in Setup.
                covered = duck.data_dates(con)
                message = no_data_message(start, end, covered, duck.has_rows(con))
                # With no readable date at all, the message already says so.
                if unreadable and covered is not None:
                    message = f"{message} {unreadable_dates_message(unreadable)}"
                raise ValueError(message)
            # Only tables with event rows in the dates are queried: a table without event_date (e.g. users)
            # is not an event, and an event with no rows has nothing to measure.
            observed = set(daily["event_name"])
            arrived = fields[fields["event_name"].isin(observed)]
            arrived_typed = typed[typed["event_name"].isin(observed)]
            arrived_pairs = list(zip(arrived["event_name"], arrived["field_name"], strict=True))
            field_coverage = duck.field_coverage(con, arrived_pairs, start, end)
            event_daily = duck.daily_coverage(con, arrived_pairs, start, end)
            missing_pairs = [
                duck.co_missing(con, event, event_rows["field_name"].tolist(), start, end)
                for event, event_rows in arrived.groupby("event_name")
                if len(event_rows) >= 2
            ]
            value_types = duck.value_types(
                con,
                list(zip(arrived_typed["event_name"], arrived_typed["field_name"], arrived_typed["type"], strict=True)),
                start,
                end,
            )
    except duckdb.Error as error:
        raise ValueError(f"DuckDB could not run the checks: {error}") from error
    co_missing = (
        pd.concat(missing_pairs, ignore_index=True) if missing_pairs else pd.DataFrame(columns=CO_MISSING_COLUMNS)
    )
    return {
        "events": audit_events(events, set(daily["event_name"])),
        "field_gaps": find_field_gaps(
            fields[["event_name", "field_name", "location", "measured_per"]],
            field_coverage,
            min_coverage=settings["min_coverage"],
            observed=set(daily["event_name"]),
        ),
        "co_missing": find_linked_gaps(co_missing, alpha=settings["alpha"]),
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
        "dependency_breaks": find_dependency_breaks(daily, dependencies, alpha=settings["alpha"]),
        "repeated_item_counts": NO_ITEM_CHECK,
        "item_count_events_checked": set(),
        "not_run": {
            "repeated_item_counts": "this data stores one product per record, so there are no product lists to count."
        },
        "unreadable_dates": unreadable,
        "daily_event_counts": daily,
        "missing_days": find_missing_days(daily, events_not_expected(events)),
        "low_days": find_low_days(daily, settings["low_day_ratio"], events_not_expected(events)),
        "settings": settings,
    }
