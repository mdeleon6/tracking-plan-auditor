"""Read the settings and run SQL in BigQuery."""

from pathlib import Path

import pandas as pd
from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import GoogleAuthError
from google.cloud import bigquery

from settings import load_settings


def fill_settings(sql: str) -> str:
    """Fill in the table and date range from the settings."""
    settings = load_settings()
    for key in ("table", "start_date", "end_date"):
        sql = sql.replace("{" + key + "}", settings[key])
    return sql


def load_sql(path: str | Path) -> str:
    """Load SQL from a file and fill in the table and date range from the settings."""
    with open(path) as f:
        return fill_settings(f.read())


def run_query(sql: str) -> pd.DataFrame:
    """Run a SQL query and return the results as a pandas DataFrame.

    BigQuery and login errors (a mistyped table, no access, an expired login) are raised as ValueError,
    so the app shows them as a message.
    """
    try:
        client = bigquery.Client(project=load_settings()["billing_project"])
        return client.query(sql).result().to_dataframe(create_bqstorage_client=False)
    except (GoogleAPIError, GoogleAuthError) as error:
        raise ValueError(
            f"BigQuery could not run the query: {error}. Check the table, billing project and your login."
        ) from error


if __name__ == "__main__":
    sql_path = Path(__file__).parent / "queries" / "checks" / "event_counts.sql"
    sql = load_sql(sql_path)

    df = run_query(sql)

    print(df)

    assert len(df) == 17, "Expected 17 event names"
    assert df.iloc[0]["event_name"] == "page_view"
