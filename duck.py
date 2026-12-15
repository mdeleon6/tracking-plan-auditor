"""Run the auditor's counts on a DuckDB database with one table per event."""

from itertools import combinations

import duckdb
import pandas as pd

from checks import CO_MISSING_COLUMNS

# The day written at the start of event_date, whether the column is a DATE, a TIMESTAMP, a number like 20260101, or text
# like 20260101, 2026-01-01, 2026-1-1 or 2026/01/01, whatever follows it (a time, a time zone, .0), as long as the day's
# digits end there or run into a time (20260101103000). Blank when it starts with anything else, and in a FLOAT column,
# which can't hold a number this long exactly: 20260105 is stored as 20260104.
WRITTEN_DAY = (
    r"regexp_extract(CASE typeof(event_date) WHEN 'FLOAT' THEN NULL ELSE CAST(event_date AS VARCHAR) END, "
    r"'^\s*(\d{4}-\d{1,2}-\d{1,2}|\d{4}/\d{1,2}/\d{1,2}|\d{8})(?:[01]\d[0-5]\d[0-5]\d|2[0-3][0-5]\d[0-5]\d)?(?:\D|$)', 1)"
)
# event_date as YYYYMMDD text, or NULL when it isn't a real day the audit can read (blank, 01/05/2026, 2026-02-30).
DAY = f"strftime(try_strptime({WRITTEN_DAY}, ['%Y-%m-%d', '%Y/%m/%d', '%Y%m%d']), '%Y%m%d')"


def name(identifier: str) -> str:
    """Quote a table or column name for SQL, doubling any double quote inside it."""
    return '"' + identifier.replace('"', '""') + '"'


def text(value: str) -> str:
    """Quote a value as SQL text, doubling any single quote inside it."""
    return "'" + value.replace("'", "''") + "'"


# Column types whose values are numbers.
NUMBER_TYPES = (
    "TINYINT",
    "SMALLINT",
    "INTEGER",
    "BIGINT",
    "HUGEINT",
    "UTINYINT",
    "USMALLINT",
    "UINTEGER",
    "UBIGINT",
    "UHUGEINT",
    "FLOAT",
    "REAL",
    "DOUBLE",
    "DECIMAL",
)


def in_range(start_date: str, end_date: str) -> str:
    """Write the SQL filter keeping rows between two dates in YYYYMMDD format."""
    return f"{DAY} BETWEEN {text(start_date)} AND {text(end_date)}"


def event_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return every table in the default schema that has an event_date column, so tables like users are skipped."""
    tables = con.sql(
        "SELECT table_name FROM information_schema.columns "
        "WHERE lower(column_name) = 'event_date' AND table_schema = current_schema() "
        "ORDER BY table_name"
    ).df()
    return tables["table_name"].tolist()


def column_key(table: str, column: str) -> tuple[str, str]:
    """Return a (table, column) pair in lower case: DuckDB names ignore case, so the plan's spelling may differ."""
    return table.lower(), column.lower()


def column_types(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], str]:
    """Return the data type of every (table, column) pair in the default schema, keyed by column_key."""
    columns = con.sql(
        "SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema = current_schema()"
    ).df()
    return {
        column_key(table, column): data_type
        for table, column, data_type in zip(
            columns["table_name"], columns["column_name"], columns["data_type"], strict=True
        )
    }


def table_columns(con: duckdb.DuckDBPyConnection) -> set[tuple[str, str]]:
    """Return every (table, column) pair in the default schema, keyed by column_key."""
    return set(column_types(con))


def filled(field: str) -> str:
    """Write the SQL test for a field holding a value: not NULL, not blank text, and in a number column not NaN, which
    is how a failed calculation is stored. NaN in a text column was sent as text, so it counts, as text."""
    value = f"CAST({name(field)} AS VARCHAR)"
    not_a_number = f"typeof({name(field)}) IN ('FLOAT', 'DOUBLE') AND {value} IN ('nan', '-nan')"
    return f"COALESCE(TRIM({value}) != '' AND NOT ({not_a_number}), FALSE)"


def data_dates(con: duckdb.DuckDBPyConnection) -> tuple[str, str] | None:
    """Return the first and last day any event table has rows for, in YYYYMMDD format, or None when none has any.

    Only rows whose event_date reads as a real day count, so values like 01/05/2026 or blanks can't be reported as days.
    """
    parts = [
        f"SELECT MIN({DAY}) AS first_day, MAX({DAY}) AS last_day FROM {name(table)}" for table in event_tables(con)
    ]
    if not parts:
        return None
    first, last = con.sql(f"SELECT MIN(first_day), MAX(last_day) FROM ({' UNION ALL '.join(parts)})").fetchall()[0]
    return None if first is None else (first, last)


def unreadable_dates(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Return how many rows of each event table have an event_date that isn't a day the audit can read, for the tables
    with any. No check can count them, as nothing says which day, or even which period, they belong to."""
    parts = [
        f"SELECT {text(table)} AS event_name, COUNT(*) AS records FROM {name(table)} WHERE {DAY} IS NULL"
        for table in event_tables(con)
    ]
    if not parts:
        return {}
    rows = con.sql(f"SELECT * FROM ({' UNION ALL '.join(parts)}) WHERE records > 0 ORDER BY event_name").fetchall()
    return dict(rows)


def has_rows(con: duckdb.DuckDBPyConnection) -> bool:
    """Say whether any event table has a row, whatever its event_date holds."""
    parts = [f"(SELECT 1 FROM {name(table)} LIMIT 1)" for table in event_tables(con)]
    return bool(parts) and bool(con.sql(" UNION ALL ".join(parts)).limit(1).fetchall())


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


def field_coverage(
    con: duckdb.DuckDBPyConnection, fields: list[tuple[str, str]], start_date: str, end_date: str
) -> pd.DataFrame:
    """Return the share of each event's rows where each (event, field) is filled, skipping fields with no column and events with no rows."""
    columns = table_columns(con)
    parts = [
        f"""SELECT {text(event)} AS event_name, {text(field)} AS field_name,
        COUNT_IF({filled(field)}) / COUNT(*) AS coverage_rate
        FROM {name(event)}
        WHERE {in_range(start_date, end_date)}
        HAVING COUNT(*) > 0"""
        for event, field in fields
        if column_key(event, field) in columns
    ]
    if not parts:
        return pd.DataFrame(columns=["event_name", "field_name", "location", "coverage_rate", "measured_per"])
    return con.sql(" UNION ALL ".join(parts)).df().assign(location="column", measured_per="event")


def daily_coverage(
    con: duckdb.DuckDBPyConnection, fields: list[tuple[str, str]], start_date: str, end_date: str
) -> pd.DataFrame:
    """Count, per day, the rows of each event and how many have each (event, field) filled, skipping fields with no column."""
    columns = table_columns(con)
    parts = [
        f"""SELECT {DAY} AS event_date, {text(event)} AS event_name, {text(field)} AS field_name,
        CAST(COUNT_IF({filled(field)}) AS BIGINT) AS present, COUNT(*) AS total
        FROM {name(event)}
        WHERE {in_range(start_date, end_date)}
        GROUP BY 1"""
        for event, field in fields
        if column_key(event, field) in columns
    ]
    if not parts:
        return pd.DataFrame(columns=["event_date", "event_name", "field_name", "present", "total"])
    return con.sql(" UNION ALL ".join(parts) + " ORDER BY event_date, event_name, field_name").df()


def value_types(
    con: duckdb.DuckDBPyConnection, fields: list[tuple[str, str, str]], start_date: str, end_date: str
) -> pd.DataFrame:
    """Count, per day, each field's values that arrived as text and as numbers, for (event, field, planned type).

    A number column holds only numbers. In a text column, values count as numbers only when the plan
    expects a number and the text reads as one, so text like "N/A", "NaN" or "Infinity" in a price column is caught,
    while digits in a text column planned as text, like an order id, stay text.
    """
    types = column_types(con)
    parts = []
    for event, field, planned in fields:
        column_type = types.get(column_key(event, field))
        if column_type is None:
            continue
        if column_type.startswith(NUMBER_TYPES):
            number_values, text_values = f"COUNT_IF({filled(field)})", "0"
        elif planned == "number":
            # isfinite, as DuckDB also reads the words NaN and Infinity as numbers. Text that isn't a number must count
            # as FALSE, not NULL: on a day with nothing else, COUNT_IF would return NULL and the day would be lost.
            number = f"TRY_CAST(TRIM(CAST({name(field)} AS VARCHAR)) AS DOUBLE)"
            number_values = f"COUNT_IF({filled(field)} AND COALESCE(isfinite({number}), FALSE))"
            text_values = f"COUNT_IF({filled(field)}) - {number_values}"
        else:
            number_values, text_values = "0", f"COUNT_IF({filled(field)})"
        parts.append(
            f"""SELECT {DAY} AS event_date, {text(event)} AS event_name, {text(field)} AS field_name,
            CAST({text_values} AS BIGINT) AS text_values, CAST({number_values} AS BIGINT) AS number_values, COUNT(*) AS total
            FROM {name(event)}
            WHERE {in_range(start_date, end_date)}
            GROUP BY 1"""
        )
    if not parts:
        return pd.DataFrame(columns=["event_date", "event_name", "field_name", "text_values", "number_values", "total"])
    return con.sql(" UNION ALL ".join(parts) + " ORDER BY event_date, event_name, field_name").df()


def co_missing(
    con: duckdb.DuckDBPyConnection, event: str, fields: list[str], start_date: str, end_date: str
) -> pd.DataFrame:
    """Count one event's rows missing each pair of fields, alone and together, and the rows counted, skipping fields with no column."""
    columns = table_columns(con)
    present = [field for field in fields if column_key(event, field) in columns]
    pairs = list(combinations(present, 2))
    if not pairs:
        return pd.DataFrame(columns=CO_MISSING_COLUMNS)
    flags = ", ".join(f"NOT ({filled(field)}) AS {name(field)}" for field in present)
    blocks = [
        f"""SELECT {text(event)} AS event_name, {text(a)} AS field_a, {text(b)} AS field_b,
        CAST(COUNT_IF({name(a)}) AS BIGINT) AS missing_a,
        CAST(COUNT_IF({name(b)}) AS BIGINT) AS missing_b,
        CAST(COUNT_IF({name(a)} AND {name(b)}) AS BIGINT) AS missing_both,
        CAST(COUNT(*) AS BIGINT) AS total
        FROM flags"""
        for a, b in pairs
    ]
    return con.sql(
        f"""WITH flags AS (SELECT {flags} FROM {name(event)}
        WHERE {in_range(start_date, end_date)})
        """
        + " UNION ALL ".join(blocks)
    ).df()
