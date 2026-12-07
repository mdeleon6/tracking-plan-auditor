"""Read and write settings.toml, which says where the auditor reads data from. No BigQuery here, so any module can use it."""
import tomllib
from pathlib import Path

SETTINGS_PATH = Path(__file__).parent / "settings.toml"

# Used when settings.toml predates a setting, so older settings files keep working.
DEFAULTS = {
    "min_records_per_day": 1,
    "plan_dir": "tracking_plan",
    "source": "bigquery",
    "database": "samples/shop.duckdb",
}

TEMPLATE = """# Where the auditor reads data from. Change these to point at another GA4 export.
billing_project = {billing_project}
table = {table}
start_date = {start_date}
end_date = {end_date}

# Days with fewer records than this are skipped by the daily coverage check.
min_records_per_day = {min_records_per_day}

# Folder holding the tracking plan CSVs, relative to this file.
plan_dir = {plan_dir}

# Where the data lives: "bigquery" (GA4's single shared table) or "duckdb" (one table per event).
source = {source}

# DuckDB file to audit when source is "duckdb", relative to this file.
database = {database}
"""

TEXT_SETTINGS = ("billing_project", "table", "start_date", "end_date", "plan_dir", "source", "database")


def load_settings() -> dict:
    """Read the settings, filling in defaults for any setting the file lacks."""
    with open(SETTINGS_PATH, "rb") as f:
        return DEFAULTS | tomllib.load(f)


def toml_text(value: str) -> str:
    """Write a value as a TOML string, escaping backslashes and quotes so Windows paths and odd names save safely."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def settings_text(settings: dict) -> str:
    """Write the settings as the text of settings.toml, with its comments."""
    values = {key: toml_text(str(settings[key])) for key in TEXT_SETTINGS}
    return TEMPLATE.format(**values, min_records_per_day=int(settings["min_records_per_day"]))
