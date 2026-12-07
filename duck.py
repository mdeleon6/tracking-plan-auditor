"""Run the auditor's counts on a DuckDB database with one table per event."""
from itertools import combinations

import duckdb
import pandas as pd


def event_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return every table in the default schema that has an event_date column, so tables like users are skipped."""
    tables = con.sql(
        "SELECT table_name FROM information_schema.columns "
        "WHERE column_name = 'event_date' AND table_schema = current_schema() "
        "ORDER BY table_name"
    ).df()
    return tables["table_name"].tolist()


def table_columns(con: duckdb.DuckDBPyConnection) -> set[tuple[str, str]]:
    """Return every (table, column) pair in the database."""
    columns = con.sql("SELECT table_name, column_name FROM information_schema.columns").df()
    return set(zip(columns["table_name"], columns["column_name"], strict=True))


def filled(field: str) -> str:
    """Write the SQL test for a field holding a value: not NULL and not blank text."""
    return f"""NULLIF(TRIM(CAST("{field}" AS VARCHAR)), '') IS NOT NULL"""


def daily_event_counts(con: duckdb.DuckDBPyConnection, start_date: str, end_date: str) -> pd.DataFrame:
    """Return how many times each event fired on each day, between dates in YYYYMMDD format."""
    parts = [
        f"""SELECT strftime(event_date, '%Y%m%d') AS event_date, '{table}' AS event_name, COUNT(*) AS event_count
        FROM "{table}"
        WHERE strftime(event_date, '%Y%m%d') BETWEEN '{start_date}' AND '{end_date}'
        GROUP BY 1"""
        for table in event_tables(con)
    ]
    if not parts:
        return pd.DataFrame(columns=["event_date", "event_name", "event_count"])
    return con.sql(" UNION ALL ".join(parts) + " ORDER BY event_date, event_name").df()


def field_coverage(con: duckdb.DuckDBPyConnection, fields: list[tuple[str, str]], start_date: str, end_date: str) -> pd.DataFrame:
    """Return the share of each event's rows where each (event, field) is filled, skipping fields with no column."""
    columns = table_columns(con)
    parts = [
        f"""SELECT '{event}' AS event_name, '{field}' AS field_name,
        COUNT_IF({filled(field)}) / COUNT(*) AS coverage_rate
        FROM "{event}"
        WHERE strftime(event_date, '%Y%m%d') BETWEEN '{start_date}' AND '{end_date}'"""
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
        f"""SELECT strftime(event_date, '%Y%m%d') AS event_date, '{event}' AS event_name, '{field}' AS field_name,
        CAST(COUNT_IF({filled(field)}) AS BIGINT) AS present, COUNT(*) AS total
        FROM "{event}"
        WHERE strftime(event_date, '%Y%m%d') BETWEEN '{start_date}' AND '{end_date}'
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
    flags = ", ".join(f'NOT ({filled(field)}) AS "{field}"' for field in present)
    blocks = [
        f"""SELECT '{event}' AS event_name, '{a}' AS field_a, '{b}' AS field_b,
        CAST(COUNT_IF("{a}") AS BIGINT) AS missing_a,
        CAST(COUNT_IF("{b}") AS BIGINT) AS missing_b,
        CAST(COUNT_IF("{a}" AND "{b}") AS BIGINT) AS missing_both
        FROM flags"""
        for a, b in pairs
    ]
    return con.sql(
        f"""WITH flags AS (SELECT {flags} FROM "{event}"
        WHERE strftime(event_date, '%Y%m%d') BETWEEN '{start_date}' AND '{end_date}')
        """ + " UNION ALL ".join(blocks)
    ).df()
