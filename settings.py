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
    "min_coverage": 0.99,
    "max_drop": 0.1,
    "shift_window_days": 7,
    "alpha": 0.05,
    "low_day_ratio": 0.5,
    "low_day_min_events": 5,
    "repeated_count_share": 0.5,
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

# Check thresholds. Shares are fractions (0.99 = 99%).
# Required fields must be present on at least this share of their events or products.
min_coverage = {min_coverage}

# A day's coverage must fall at least this far below normal to be flagged (0.1 = 10 points).
max_drop = {max_drop}

# Days of history each day is compared with when looking for lasting drops.
shift_window_days = {shift_window_days}

# Chance level for the statistical tests: lower means fewer flags, so only stronger evidence is flagged.
alpha = {alpha}

# A day is low volume when an event is below this share of its typical count for that weekday.
low_day_ratio = {low_day_ratio}

# Low days are grouped into one ticket when at least this many events are low on the same day.
low_day_min_events = {low_day_min_events}

# Product counts are flagged when at least this share of records carry the same count above 1.
repeated_count_share = {repeated_count_share}
"""

TEXT_SETTINGS = ("billing_project", "table", "start_date", "end_date", "plan_dir", "source", "database")
FRACTION_SETTINGS = ("min_coverage", "max_drop", "alpha", "low_day_ratio", "repeated_count_share")
COUNT_SETTINGS = ("min_records_per_day", "shift_window_days", "low_day_min_events")
# Smallest share a threshold can be set to; settings_text keeps 4 decimals, so anything smaller would save as 0.
MIN_FRACTION = 0.0001
THRESHOLD_SETTINGS = (
    "min_coverage",
    "max_drop",
    "shift_window_days",
    "alpha",
    "low_day_ratio",
    "low_day_min_events",
    "repeated_count_share",
)


def run_settings(results: dict) -> dict:
    """Return the settings a run used. Runs saved before settings were stored used the default thresholds, and the dates in settings.toml."""
    if "settings" in results:
        return results["settings"]
    return load_settings() | {key: DEFAULTS[key] for key in THRESHOLD_SETTINGS}


# The data sources the audit can read, with the names shown in the app.
SOURCES = {"bigquery": "BigQuery", "duckdb": "DuckDB"}


def check_thresholds(values: dict) -> None:
    """Stop with a clear message when the source or a threshold in settings.toml is not one the audit understands."""
    if values["source"] not in SOURCES:
        raise ValueError(f"source in settings.toml must be {' or '.join(SOURCES)}, not {values['source']!r}.")
    for key in FRACTION_SETTINGS:
        value = values[key]
        if isinstance(value, bool) or not isinstance(value, int | float) or not MIN_FRACTION <= value <= 1:
            raise ValueError(
                f"{key} in settings.toml must be a number from {MIN_FRACTION} to 1 (0.99 = 99%), not {value!r}."
            )
    for key in COUNT_SETTINGS:
        value = values[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{key} in settings.toml must be a whole number of 1 or more, not {value!r}.")


def load_settings() -> dict:
    """Read the settings, filling in defaults for any setting the file lacks, and check the thresholds."""
    with open(SETTINGS_PATH, "rb") as f:
        values = DEFAULTS | tomllib.load(f)
    check_thresholds(values)
    return values


def toml_text(value: str) -> str:
    """Write a value as a TOML string, escaping backslashes and quotes so Windows paths and odd names save safely."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def settings_text(settings: dict) -> str:
    """Write the settings as the text of settings.toml, with its comments."""
    values = {key: toml_text(str(settings[key])) for key in TEXT_SETTINGS}
    values |= {key: round(float(settings[key]), 4) for key in FRACTION_SETTINGS}
    values |= {key: int(settings[key]) for key in COUNT_SETTINGS}
    return TEMPLATE.format(**values)
