"""Run the auditor's counts on a DuckDB database with one table per event."""
from itertools import combinations

import duckdb
import pandas as pd

# event_date as YYYYMMDD text, whether the column is a DATE, a TIMESTAMP, or text like 20260101 or 2026-01-01.
DAY = "replace(left(CAST(event_date AS VARCHAR), 10), '-', '')"


def name(identifier: str) -> str:
    """Quote a table or column name for SQL, doubling any double quote inside it."""
    return '"' + identifier.replace('"', '""') + '"'


def text(value: str) -> str:
    """Quote a value as SQL text, doubling any single quote inside it."""
    return "'" + value.replace("'", "''") + "'"


def in_range(start_date: str, end_date: str) -> str:
    """Write the SQL filter keeping rows between two dates in YYYYMMDD format."""
    return f"{DAY} BETWEEN {text(start_date)} AND {text(end_date)}"


def event_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return every table in the default schema that has an event_date column, so tables like users are skipped."""
    tables = con.sql(
        "SELECT table_name FROM information_schema.columns "
        "WHERE column_name = 'event_date' AND table_schema = current_schema() "
        "ORDER BY table_name"
    ).df()
    return tables["table_name"].tolist()


def table_columns(con: duckdb.DuckDBPyConnection) -> set[tuple[str, str]]:
    """Return every (table, column) pair in the default schema."""
    columns = con.sql("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = current_schema()").df()
    return set(zip(columns["table_name"], columns["column_name"], strict=True))


def filled(field: str) -> str:
    """Write the SQL test for a field holding a value: not NULL and not blank text."""
    return f"NULLIF(TRIM(CAST({name(field)} AS VARCHAR)), '') IS NOT NULL"


def daily_event_counts(con: duckdb.DuckDBPyConnection, start_date: str, end_date: str) -> pd.DataFrame:
    """Return how many times each event fired on each day, between dates in YYYYMMDD format."""
    parts = [
        f"""SELECT {DAY} AS event_date, {text(table)} AS event_name, COUNT(*) AS event_count
        FROM {name(table)}
        WHERE {in_range(start_date, end_date)}
        GROUP BY 1"""
        for table in event_tables(con)
    ]
    if not parts:
        return pd.DataFrame(columns=["event_date", "event_name", "event_count"])
    return con.sql(" UNION ALL ".join(parts) + " ORDER BY event_date, event_name").df()


def field_coverage(con: duckdb.DuckDBPyConnection, fields: list[tuple[str, str]], start_date: str, end_date: str) -> pd.DataFrame:
    """Return the share of each event's rows where each (event, field) is filled, skipping fields with no column and events with no rows."""
    columns = table_columns(con)
    parts = [
        f"""SELECT {text(event)} AS event_name, {text(field)} AS field_name,
        COUNT_IF({filled(field)}) / COUNT(*) AS coverage_rate
        FROM {name(event)}
        WHERE {in_range(start_date, end_date)}
        HAVING COUNT(*) > 0"""
        for event, field in fields
        if (event, field) in columns
    ]
    if not parts:
        return pd.DataFrame(columns=["event_name", "field_name", "coverage_rate", "measured_per"])
    return con.sql(" UNION ALL ".join(parts)).df().assign(measured_per="event")


def daily_coverage(con: duckdb.DuckDBPyConnection, fields: list[tuple[str, str]], start_date: str, end_date: str) -> pd.DataFrame:
    """Count, per day, the rows of each event and how many have each (event, field) filled, skipping fields with no column."""
    columns = table_columns(con)
    parts = [
        f"""SELECT {DAY} AS event_date, {text(event)} AS event_name, {text(field)} AS field_name,
        CAST(COUNT_IF({filled(field)}) AS BIGINT) AS present, COUNT(*) AS total
        FROM {name(event)}
        WHERE {in_range(start_date, end_date)}
        GROUP BY 1"""
        for event, field in fields
        if (event, field) in columns
    ]
    if not parts:
        return pd.DataFrame(columns=["event_date", "event_name", "field_name", "present", "total"])
    return con.sql(" UNION ALL ".join(parts) + " ORDER BY event_date, event_name, field_name").df()


def co_missing(con: duckdb.DuckDBPyConnection, event: str, fields: list[str], start_date: str, end_date: str) -> pd.DataFrame:
    """Count one event's rows missing each pair of fields, alone and together, skipping fields with no column."""
    columns = table_columns(con)
    present = [field for field in fields if (event, field) in columns]
    pairs = list(combinations(present, 2))
    if not pairs:
        return pd.DataFrame(columns=["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both"])
    flags = ", ".join(f"NOT ({filled(field)}) AS {name(field)}" for field in present)
    blocks = [
        f"""SELECT {text(event)} AS event_name, {text(a)} AS field_a, {text(b)} AS field_b,
        CAST(COUNT_IF({name(a)}) AS BIGINT) AS missing_a,
        CAST(COUNT_IF({name(b)}) AS BIGINT) AS missing_b,
        CAST(COUNT_IF({name(a)} AND {name(b)}) AS BIGINT) AS missing_both
        FROM flags"""
        for a, b in pairs
    ]
    return con.sql(
        f"""WITH flags AS (SELECT {flags} FROM {name(event)}
        WHERE {in_range(start_date, end_date)})
        """ + " UNION ALL ".join(blocks)
    ).df()
