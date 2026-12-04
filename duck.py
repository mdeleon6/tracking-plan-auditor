"""Run the auditor's counts on a DuckDB database with one table per event."""
import duckdb
import pandas as pd


def event_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return the name of every event table in the database."""
    tables = con.sql("SELECT table_name FROM information_schema.tables WHERE table_type = 'BASE TABLE' ORDER BY table_name").df()
    return tables["table_name"].tolist()


def daily_event_counts(con: duckdb.DuckDBPyConnection, start_date: str, end_date: str) -> pd.DataFrame:
    """Return how many times each event fired on each day, between dates in YYYYMMDD format."""
    parts = [
        f"""SELECT strftime(event_date, '%Y%m%d') AS event_date, '{table}' AS event_name, COUNT(*) AS event_count
        FROM "{table}"
        WHERE strftime(event_date, '%Y%m%d') BETWEEN '{start_date}' AND '{end_date}'
        GROUP BY 1"""
        for table in event_tables(con)
    ]
    return con.sql(" UNION ALL ".join(parts) + " ORDER BY event_date, event_name").df()
