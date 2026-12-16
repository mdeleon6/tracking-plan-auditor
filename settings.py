"""Read and write settings.toml, which says where the auditor reads data from. No BigQuery here, so any module can use it."""

import re
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta
from pathlib import Path

# The folder the database and plan_dir paths in settings.toml are relative to.
APP_FOLDER = Path(__file__).parent
SETTINGS_PATH = APP_FOLDER / "settings.toml"

# Used when settings.toml predates a setting, so older settings files keep working.
DEFAULTS = {
    "min_records_per_day": 1,
    # GA4 can update a day's export table for up to 72 hours after the day ends, so 4 days before today is the last
    # day it has in full.
    "last_complete_days_ago": 4,
    "source": "bigquery",
    # Empty until set in Setup, so a settings file written for DuckDB alone still opens. A BigQuery run is refused
    # with a clear message until both are set (see check_table and check_billing_project).
    "table": "",
    "billing_project": "",
    "database": "samples/shop.duckdb",
    "min_coverage": 0.99,
    "max_drop": 0.1,
    "shift_window_days": 7,
    "alpha": 0.05,
    "low_day_ratio": 0.5,
    "low_day_min_events": 5,
    "repeated_count_share": 0.5,
}

# Each source keeps its own tracking plan folder and dates, so switching source brings back the ones that suit it.
# These start on the samples: Google's public GA4 export, and the shop database samples/make_shop_db.py builds.
PER_SOURCE = ("plan_dir", "start_date", "end_date")
SOURCE_DEFAULTS = {
    "bigquery": {"plan_dir": "tracking_plan", "start_date": "20201101", "end_date": "20210131"},
    "duckdb": {"plan_dir": "samples/shop_plan", "start_date": "20260101", "end_date": "20260331"},
}

# The plan folder settings files used before each source had its own, when they named none.
OLDER_PLAN_DIR = "tracking_plan"

TEMPLATE = """# Where the data lives: "bigquery" (GA4's single shared table) or "duckdb" (one table per event).
source = {source}

# BigQuery: the GA4 export to audit, the project billed for the queries, the tracking plan folder (relative to this
# file) and the days to audit.
billing_project = {billing_project}
table = {table}
bigquery_plan_dir = {bigquery_plan_dir}
bigquery_start_date = {bigquery_start_date}
bigquery_end_date = {bigquery_end_date}

# DuckDB: the database file to audit, the tracking plan folder (both relative to this file) and the days to audit.
database = {database}
duckdb_plan_dir = {duckdb_plan_dir}
duckdb_start_date = {duckdb_start_date}
duckdb_end_date = {duckdb_end_date}

# The last day whose data is fully listed, as days before today: 1 is yesterday, and at most 365. The end dates must
# be on or before it, so a day whose data is still loading isn't reported as missing data. GA4 can update a day's
# table for up to 3 days (72 hours) after it ends, so its last fully listed day is 4 days before today.
last_complete_days_ago = {last_complete_days_ago}

# Days with fewer records than this are skipped by the daily coverage check.
min_records_per_day = {min_records_per_day}

# Check thresholds. Shares are fractions (0.99 = 99%).
# Required fields must be present on at least this share of their events or products.
min_coverage = {min_coverage}

# A day's coverage must fall at least this far below normal to be flagged (0.1 = 10 points).
max_drop = {max_drop}

# Days with data before each day that it is compared with when looking for lasting drops.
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

TEXT_SETTINGS = (
    "source",
    "billing_project",
    "table",
    "database",
    *(f"{source}_{key}" for source in SOURCE_DEFAULTS for key in PER_SOURCE),
)
FRACTION_SETTINGS = ("min_coverage", "max_drop", "alpha", "low_day_ratio", "repeated_count_share")
COUNT_SETTINGS = ("min_records_per_day", "shift_window_days", "low_day_min_events")
# Smallest share a threshold can be set to; settings_text keeps 4 decimals, so anything smaller would save as 0.
MIN_FRACTION = 0.0001
# Most last_complete_days_ago can be: a year is far past any warehouse's loading delay, and a much larger number would
# take the last fully listed day before the first day a date can hold.
MAX_DAYS_AGO = 365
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
    if not isinstance(values["source"], str) or values["source"] not in SOURCES:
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
    value = values["last_complete_days_ago"]
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_DAYS_AGO:
        raise ValueError(
            f"last_complete_days_ago in settings.toml must be a whole number from 1 to {MAX_DAYS_AGO}, not {value!r}."
        )


def written_name(key: str, written: set[str], source: str) -> str:
    """Name a per-source setting as the file writes it: an older file has plain plan_dir, start_date and end_date,
    which are the saved source's (see with_source_settings). The other source's come from its defaults, so keep their
    own names."""
    plain = key.split("_", 1)[1]
    if key.startswith(f"{source}_") and key not in written and plain in written:
        return plain
    return key


def check_plain_settings(written: dict) -> None:
    """Stop with a clear message when a file with per-source settings also has plain plan_dir, start_date or end_date.

    Those are only read from older files, which have no per-source settings, so here they would be silently ignored
    and the audit would run on settings other than the ones written.
    """
    if not any(f"{source}_{key}" in written for source in SOURCE_DEFAULTS for key in PER_SOURCE):
        return
    for key in PER_SOURCE:
        if key in written:
            names = " or ".join(f"{source}_{key}" for source in SOURCE_DEFAULTS)
            raise ValueError(f"{key} in settings.toml is no longer read: write it as {names} instead.")


def check_text(values: dict, written: set[str]) -> None:
    """Stop with a clear message unless the table, billing project, database and plan folders are text in quotes.

    A number there (e.g. database = 2026) would otherwise fail as a traceback on every page, Setup included.
    """
    for key in ("billing_project", "table", "database", *(f"{source}_plan_dir" for source in SOURCE_DEFAULTS)):
        if key in values and not isinstance(values[key], str):
            name = written_name(key, written, values["source"]) if key.endswith("_plan_dir") else key
            raise ValueError(f"{name} in settings.toml must be text in quotes, not {values[key]!r}.")


def check_dates(values: dict, written: set[str]) -> None:
    """Stop with a clear message unless each source's dates are real days written as "YYYYMMDD", start before end.

    Whether they end by the last fully listed day is checked when saving and running (see check_last_complete_day),
    not here: every page, Setup included, reads the settings, and an end date that only time or an older file put
    past it must not keep Setup from opening to change it. written is the settings in the file, so a date an older
    file wrote as plain start_date or end_date is named that way, as a line the file has.
    """

    def line(key: str) -> str:
        return written_name(key, written, values["source"])

    for source in SOURCE_DEFAULTS:
        start_key, end_key = f"{source}_start_date", f"{source}_end_date"
        for key in (start_key, end_key):
            value = values[key]
            try:
                # Eight digits, checked before strptime, which would also take a space before a one-digit day.
                if not (isinstance(value, str) and re.fullmatch(r"[0-9]{8}", value)):
                    raise ValueError
                datetime.strptime(value, "%Y%m%d")
            except ValueError:
                raise ValueError(
                    f'{line(key)} in settings.toml must be a date written YYYYMMDD in quotes, e.g. "20201101", '
                    f"not {value!r}."
                ) from None
        if values[start_key] > values[end_key]:
            raise ValueError(f"{line(start_key)} in settings.toml is after {line(end_key)}.")


def check_last_complete_day(values: dict) -> None:
    """Stop with a clear message when the saved source's dates end after the last fully listed day.

    A day that is still loading has only part of its data, so the audit would report false gaps on it. Run before an
    audit and before Setup saves; the other source's dates aren't audited, so they may end later.
    """
    latest = latest_end_date(values["last_complete_days_ago"])
    if values["end_date"] > f"{latest:%Y%m%d}":
        end = datetime.strptime(values["end_date"], "%Y%m%d")
        raise ValueError(
            f"The {SOURCES[values['source']]} dates to audit end on {end:%b} {end.day}, {end.year}, after "
            f"{latest:%b} {latest.day}, {latest.year}, the last fully listed day: later days' data may still be "
            "loading, and would look like missing data. In Setup, pick an earlier end date, or fewer days before "
            "today for the last fully listed day."
        )


def latest_end_date(days_ago: int) -> date:
    """Return the last day the audit can end on: the last fully listed day, days_ago days before today."""
    return date.today() - timedelta(days=days_ago)


def with_source_settings(values: dict) -> dict:
    """Give each source its plan folder and dates, and the chosen source's as plan_dir, start_date and end_date.

    Settings files from before each source had its own (plain plan_dir, start_date and end_date) keep them for the
    source they were saved with. Those files had tracking_plan as the plan folder when they named none, whatever the
    source, so that stays theirs. Any other source with none gets the ones for its sample.
    """
    values = dict(values)
    older = not any(f"{source}_{key}" in values for source in SOURCE_DEFAULTS for key in PER_SOURCE)
    for source, defaults in SOURCE_DEFAULTS.items():
        for key in PER_SOURCE:
            own = f"{source}_{key}"
            if own in values:
                continue
            if source == values["source"] and key in values:
                values[own] = values[key]
            elif source == values["source"] and older and key == "plan_dir":
                values[own] = OLDER_PLAN_DIR
            else:
                values[own] = defaults[key]
    for key in PER_SOURCE:
        values[key] = values[f"{values['source']}_{key}"]
    return values


# The settings a running audit was started with, while it runs (see use_settings). A ContextVar, so each browser
# tab's run, in its own thread, has its own.
RUNNING_SETTINGS: ContextVar[dict | None] = ContextVar("run_settings", default=None)


@contextmanager
def use_settings(values: dict) -> Iterator[None]:
    """Make load_settings return these settings until the block ends, instead of reading settings.toml again.

    A run reads the settings in many places (each query's billing project, table and dates, the plan folder, the
    database), so a save from another tab while it runs could otherwise change it partway through.
    """
    token = RUNNING_SETTINGS.set(values)
    try:
        yield
    finally:
        RUNNING_SETTINGS.reset(token)


def load_settings() -> dict:
    """Read the settings, filling in defaults for any setting the file lacks, and check them.

    While an audit runs, returns the settings it started with (see use_settings).
    """
    if (running := RUNNING_SETTINGS.get()) is not None:
        return dict(running)
    try:
        with open(SETTINGS_PATH, "rb") as f:
            written = tomllib.load(f)
    except FileNotFoundError:
        # Every page shows this message, so it says how to get the file back.
        raise FileNotFoundError(
            f"settings.toml is missing from {APP_FOLDER}. Restore it, e.g. with git checkout settings.toml."
        ) from None
    return checked_settings(written)


def with_days_ago(written: dict) -> dict:
    """Turn loading_days, which older settings files have, into last_complete_days_ago: the days a day's data kept
    arriving after it ended, so one more day back. A file with both stops with a clear message."""
    if "loading_days" not in written:
        return written
    if "last_complete_days_ago" in written:
        raise ValueError(
            "settings.toml has both loading_days and last_complete_days_ago: keep only last_complete_days_ago."
        )
    value = written["loading_days"]
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < MAX_DAYS_AGO:
        raise ValueError(
            f"loading_days in settings.toml must be a whole number from 0 to {MAX_DAYS_AGO - 1}, not {value!r}."
        )
    return {key: item for key, item in written.items() if key != "loading_days"} | {"last_complete_days_ago": value + 1}


def check_settings_text(text: str) -> None:
    """Stop with the message load_settings would give if this text were saved as settings.toml, or the audit would give
    for its dates (see check_last_complete_day), so Setup never saves settings that would then be refused."""
    check_last_complete_day(checked_settings(tomllib.loads(text)))


def checked_settings(written: dict) -> dict:
    """Fill in defaults for any setting written lacks, and check them all."""
    check_plain_settings(written)
    values = DEFAULTS | with_days_ago(written)
    check_thresholds(values)
    values = with_source_settings(values)
    check_dates(values, set(written))
    check_text(values, set(written))
    return values


def toml_text(value: str) -> str:
    """Write a value as a TOML string, escaping backslashes and quotes so Windows paths and odd names save safely."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def settings_text(settings: dict) -> str:
    """Write the settings as the text of settings.toml, with its comments.

    Each source's own plan folder and dates are written; plain plan_dir, start_date and end_date are only used when a
    source has none of its own (see with_source_settings).
    """
    settings = with_source_settings(settings)
    values = {key: toml_text(str(settings[key])) for key in TEXT_SETTINGS}
    values |= {key: round(float(settings[key]), 4) for key in FRACTION_SETTINGS}
    values |= {key: int(settings[key]) for key in (*COUNT_SETTINGS, "last_complete_days_ago")}
    return TEMPLATE.format(**values)
