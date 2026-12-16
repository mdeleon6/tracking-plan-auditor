"""Read the settings and run SQL in BigQuery."""

import re
from pathlib import Path

import pandas as pd
import requests
from google.api_core.exceptions import GoogleAPICallError, GoogleAPIError
from google.auth.exceptions import GoogleAuthError
from google.cloud import bigquery
from google.cloud.bigquery.retry import DEFAULT_RETRY

from build_sql import check_billing_project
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


def core_message(error: GoogleAPIError | GoogleAuthError) -> str:
    """Say what went wrong, without the request URL, status code, location and job ID BigQuery wraps around it.

    BigQuery lists each problem in error.errors; when it gives none, the request URL and the footer are cut from the
    message instead.
    """
    if not isinstance(error, GoogleAPICallError):
        return str(error).strip().rstrip(".")
    listed = [item["message"] for item in error.errors if isinstance(item, dict) and item.get("message")]
    if listed:
        message = "; ".join(dict.fromkeys(listed))  # The same problem can be listed more than once.
    else:
        message = re.sub(r"^[A-Z]+ https?://\S+: ", "", error.message.split("\n\nLocation:")[0])
    return message.strip().rstrip(".")


def run_query(sql: str, timeout: float | None = None) -> pd.DataFrame:
    """Run a SQL query and return the results as a pandas DataFrame.

    BigQuery and login errors (a mistyped table, no access, an expired login) are raised as ValueError,
    so the app shows them as a message. A timeout is for a quick query a page load makes: BigQuery then gets that many
    seconds for each step (sending the query, and waiting for its results), retrying only within them, instead of for
    up to 10 minutes, so the page never hangs while BigQuery can't be reached.
    """
    billing_project = load_settings()["billing_project"]
    try:
        check_billing_project(billing_project)
    except ValueError as error:
        # The audit runs from Results or the terminal, so it names both places to fix it.
        raise ValueError(f"{error} Fix it in Setup, or as billing_project in settings.toml.") from None
    limits = (
        {} if timeout is None else {"retry": DEFAULT_RETRY.with_timeout(timeout), "timeout": timeout, "job_retry": None}
    )
    try:
        client = bigquery.Client(project=billing_project)
        return client.query(sql, **limits).result(**limits).to_dataframe(create_bqstorage_client=False)
    except (GoogleAPIError, GoogleAuthError) as error:
        raise ValueError(
            f"BigQuery could not run the query: {core_message(error)}. Check the table, billing project and your login."
        ) from error
    except (TimeoutError, requests.RequestException) as error:
        raise ValueError(
            f"BigQuery could not be reached: {str(error) or 'no answer in time'}. Check your connection, then try again."
        ) from error


if __name__ == "__main__":
    sql_path = Path(__file__).parent / "queries" / "checks" / "event_counts.sql"
    sql = load_sql(sql_path)

    df = run_query(sql)

    print(df)

    assert len(df) == 17, "Expected 17 event names"
    assert df.iloc[0]["event_name"] == "page_view"
