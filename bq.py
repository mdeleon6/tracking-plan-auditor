"""Read the settings and run SQL in BigQuery."""
import tomllib
from pathlib import Path

import pandas as pd
from google.cloud import bigquery

SETTINGS_PATH = Path(__file__).parent / "settings.toml"

# Used when settings.toml predates a setting, so older settings files keep working.
DEFAULTS = {
    "min_records_per_day": 1,
    "plan_dir": "tracking_plan",
    "source": "bigquery",
    "database": "samples/shop.duckdb",
}


def load_settings() -> dict[str, str]:
    """Read where the auditor gets its data from, filling in defaults for any setting the file lacks."""
    with open(SETTINGS_PATH, "rb") as f:
        return DEFAULTS | tomllib.load(f)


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
    """Run a SQL query and return the results as a pandas DataFrame."""
    client = bigquery.Client(project=load_settings()["billing_project"])
    query_job = client.query(sql)
    results = query_job.result()
    return results.to_dataframe(create_bqstorage_client=False)


if __name__ == "__main__":
    sql_path = Path(__file__).parent / "queries" / "checks" / "event_counts.sql"
    sql = load_sql(sql_path)

    df = run_query(sql)

    print(df)

    assert len(df) == 17, "Expected 17 event names"
    assert df.iloc[0]["event_name"] == "page_view"
