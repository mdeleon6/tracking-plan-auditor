"""Read the tracking plan files from the folder set in settings.toml."""

import csv
import io
from pathlib import Path

import pandas as pd

from build_sql import COLUMN_PATH, PLAIN_NAME, ga4_column, ga4_field_problem
from settings import APP_FOLDER, SOURCE_DEFAULTS, SOURCES, load_settings

# Set to use another plan folder than settings.toml names, e.g. in tests.
PLAN_DIR: Path | None = None

# Where each data source keeps fields: GA4 in BigQuery nests them, a table per event stores each as a column.
SOURCE_LOCATIONS = {
    "bigquery": {"event_params", "items", "ecommerce", "geo", "device", "top_level"},
    "duckdb": {"column"},
}

# The columns each plan file needs.
REQUIRED_COLUMNS = {
    "events.csv": {"event_name", "status", "severity_if_missing", "used_in"},
    "event_fields.csv": {
        "event_name",
        "field_name",
        "location",
        "type",
        "required",
        "status",
        "measured_per",
        "used_in",
    },
    "event_dependencies.csv": {"event_name", "requires", "reason"},
    "calendar.csv": {"date", "name", "observed"},
}

# The values the audit understands in each plan column. Anything else would be checked wrongly, so it stops the run.
STATUSES = {"active", "deprecated", "planned"}
# Ticket severities. severity_if_missing may also be blank, for an event that isn't rated.
SEVERITIES = {"high", "medium", "low"}
EVENT_VALUES = {"status": STATUSES}
FIELD_VALUES = {
    "location": SOURCE_LOCATIONS["bigquery"] | SOURCE_LOCATIONS["duckdb"],
    "type": {"string", "number"},
    "required": {"yes", "no"},
    "status": STATUSES,
    "measured_per": {"event", "product"},
}


def plan_dir(source: str | None = None) -> Path:
    """Return the tracking plan folder of a source, or of the saved source: PLAN_DIR if set, else the folder in
    settings.toml, read each time so edits apply without a restart."""
    if PLAN_DIR is not None:
        return PLAN_DIR
    settings = load_settings()
    return APP_FOLDER / settings[f"{source or settings['source']}_plan_dir"]


def check_columns(plan: pd.DataFrame, file_name: str) -> None:
    """Stop with a clear message when a plan file is missing a column the audit reads."""
    missing = REQUIRED_COLUMNS[file_name] - set(plan.columns)
    if missing:
        raise ValueError(f"{file_name} is missing columns: {', '.join(sorted(missing))}.")


def check_values(plan: pd.DataFrame, allowed: dict[str, set[str]], file_name: str) -> None:
    """Stop with a clear message when a plan column holds a blank or a value the audit does not understand."""
    for column, values in allowed.items():
        found = set(plan[column].dropna().astype(str))
        unknown = sorted(found - values)
        if unknown or plan[column].isna().any():
            shown = ", ".join(unknown) if unknown else "a blank cell"
            raise ValueError(f"{file_name}: the {column} column has {shown}. Use one of: {', '.join(sorted(values))}.")


def check_names(plan: pd.DataFrame, columns: list[str], file_name: str) -> None:
    """Stop with a clear message when a name column has a blank cell, or a name with spaces around it,
    which would match nothing in the data."""
    for column in columns:
        names = plan[column].astype(str)
        if plan[column].isna().any() or (names.str.strip() == "").any():
            raise ValueError(f"{file_name}: the {column} column has a blank cell. Fill it in on every row.")
        padded = sorted(set(names[names != names.str.strip()]))
        if padded:
            raise ValueError(
                f"{file_name}: the {column} column has spaces around {', '.join(repr(name) for name in padded)}. "
                "Remove the spaces."
            )


def event_field_names(rows: pd.DataFrame) -> str:
    """List the rows' fields as event.field, sorted, for an error message."""
    names = {f"{event}.{field}" for event, field in zip(rows["event_name"], rows["field_name"], strict=True)}
    return ", ".join(sorted(names))


def check_events_plan(plan: pd.DataFrame) -> None:
    """Check the event plan's columns, names and values, and that each event is listed once."""
    check_columns(plan, "events.csv")
    check_names(plan, ["event_name"], "events.csv")
    check_values(plan, EVENT_VALUES, "events.csv")
    odd = sorted(set(plan["severity_if_missing"].dropna().astype(str)) - SEVERITIES)
    if odd:
        raise ValueError(
            f"events.csv: the severity_if_missing column has {', '.join(odd)}. "
            f"Use one of: {', '.join(sorted(SEVERITIES))}, or leave it blank."
        )
    repeated = sorted(set(plan.loc[plan["event_name"].duplicated(), "event_name"]))
    if repeated:
        raise ValueError(f"events.csv lists these events more than once: {', '.join(repeated)}.")


def column_key(location: str, field: str) -> str:
    """Return what a plan field reads in the data, so two spellings of the same column are seen as one field.

    Column names ignore case in BigQuery and DuckDB, and GA4 fields may be written with their location in
    front (device_category is device.category). event_params keys are data, and data is case-sensitive.
    """
    if location == "event_params":
        return f"event_params:{field}"
    if location == "items":
        return f"items.{field}".lower()
    if location == "column":
        return field.lower()
    return ga4_column(location, field).lower()


def check_field_plan(plan: pd.DataFrame) -> None:
    """Check the field plan's columns, names and values, and that each active field is listed once per event.

    The checks name a field by event and field name, so the same name active in two locations
    (e.g. transaction_id in event_params and in ecommerce) would be mixed together, and so
    would two spellings of one column (Country and country, device_category and category). Only active fields
    are checked, so a field that moved can keep its old row as deprecated.
    """
    check_columns(plan, "event_fields.csv")
    check_names(plan, ["event_name", "field_name"], "event_fields.csv")
    check_values(plan, FIELD_VALUES, "event_fields.csv")
    per_product = plan[(plan["measured_per"] == "product") & (plan["location"] != "items")]
    if not per_product.empty:
        raise ValueError(
            "event_fields.csv measures these fields per product, but only items fields have products: "
            f"{event_field_names(per_product)}. Set measured_per to event."
        )
    active = plan[plan["status"] == "active"]
    keys = [
        column_key(location, field) for location, field in zip(active["location"], active["field_name"], strict=True)
    ]
    keyed = active.assign(key=keys)
    repeated = active[
        keyed.duplicated(["event_name", "field_name"], keep=False) | keyed.duplicated(["event_name", "key"], keep=False)
    ]
    if not repeated.empty:
        raise ValueError(
            f"event_fields.csv lists these active fields more than once for the same event: "
            f"{event_field_names(repeated)}. Keep one active row per event and field."
        )


def queried_fields(plan: pd.DataFrame, source: str) -> pd.DataFrame:
    """Return the plan rows the audit reads from this source.

    BigQuery reads required fields and every event_params field (their value types are checked);
    DuckDB reads every active column. Deprecated and planned rows are never read.
    """
    active = plan[plan["status"] == "active"]
    if source == "duckdb":
        return active
    return active[(active["required"] == "yes") | (active["location"] == "event_params")]


def check_locations(plan: pd.DataFrame, source: str, fix: str | None = None) -> None:
    """Stop when a field the audit reads sits where this data source can't hold it, or has a name the queries can't use.

    Every location the plan allows belongs to one source or the other, so a wrong one means the plan is made for the
    other source. fix says what to do about it where the check runs; by default, how to fix it in Setup.
    """
    rows = queried_fields(plan, source)
    allowed = SOURCE_LOCATIONS[source]
    wrong = sorted(set(rows["location"]) - allowed)
    if wrong:
        name = SOURCES[source]
        other = next(SOURCES[key] for key in SOURCES if key != source)
        kind = "a location" if len(wrong) == 1 else "locations"
        if fix is None:
            fix = f"In Setup, set the {name} tracking plan folder to a plan made for {name}, or fix the locations."
        raise ValueError(
            f"event_fields.csv uses {kind} {name} data doesn't have: {', '.join(wrong)}. "
            f"These are {other} locations, so this plan is made for {other}; {name} has only: "
            f"{', '.join(sorted(allowed))}. {fix}"
        )
    if source == "bigquery":
        check_plain_names(rows)


def check_plain_names(rows: pd.DataFrame) -> None:
    """Stop when an event or field name would break the GA4 queries, which use the names as written.

    Columns of the event row may be nested paths like traffic_source.medium; event_params keys and items
    fields are single names.
    """
    nested = rows["location"].isin(SOURCE_LOCATIONS["bigquery"] - {"event_params", "items"})
    names = {
        "event_name": [(str(name), PLAIN_NAME) for name in rows["event_name"]],
        "field_name": [
            (str(name), COLUMN_PATH if is_nested else PLAIN_NAME)
            for name, is_nested in zip(rows["field_name"], nested, strict=True)
        ],
    }
    for column, checks in names.items():
        odd = sorted({name for name, pattern in checks if not pattern.fullmatch(name)})
        if odd:
            raise ValueError(
                f"event_fields.csv: the {column} column has names that are not plain names: "
                f"{', '.join(repr(name) for name in odd)}. "
                "Use letters, digits and underscores only, with dots only between the parts of a nested column "
                "(e.g. traffic_source.medium)."
            )


def check_ga4_columns(plan: pd.DataFrame, schema: dict[str, set[str]]) -> None:
    """Stop when a field the audit reads outside event_params names a column the export doesn't have, or has another type.

    schema is the export's own column list, read from BigQuery, so this fits the sample and real exports alike.
    Only the fields the audit reads are checked, so optional, deprecated and planned rows may name columns
    the export doesn't have.
    """
    rows = queried_fields(plan, "bigquery")
    fields = zip(rows["event_name"], rows["location"], rows["field_name"], rows["type"], strict=True)
    problems = []
    for event, location, field, field_type in fields:
        problem = ga4_field_problem(location, field, field_type, schema)
        if problem:
            problems.append(f"{event}.{field} ({problem})")
    if problems:
        raise ValueError(
            f"event_fields.csv has fields the GA4 export can't hold as planned: {'; '.join(sorted(problems))}. "
            "Use the export's column name and type, e.g. device_category (string) for device.category. "
            "Columns are read from the newest export table, since BigQuery reads an events_* query's columns from it."
        )


def check_row_widths(text: str, file_name: str) -> None:
    """Stop when a row has more cells than the header, naming the line and the likely cause.

    pandas would otherwise read such a file with values shifted into the wrong columns, or fail with a parser
    error, so every row is counted here first, the way the csv module splits it (quotes included).
    """
    reader = csv.reader(io.StringIO(text))
    width = None
    try:
        rows = [(reader.line_num, row) for row in reader]  # line_num is the line each row ends on.
    except csv.Error as error:
        raise ValueError(f"{file_name} can't be read as a CSV file: {error}.") from error
    for line, row in rows:
        if not row:
            continue
        if width is None:
            width = len(row)
        elif len(row) > width:
            extra = row[width:]
            if all(cell.strip() == "" for cell in extra):
                cause = "ends with an extra comma. Remove the comma at the end of the row"
            else:
                cause = "has more cells than the header. Put text that contains commas in quotes"
            raise ValueError(f"{file_name}: line {line} {cause}.")


def read_plan_csv(source: Path | io.BytesIO, file_name: str) -> pd.DataFrame:
    """Read a plan file from a path or an upload, stopping with a clear message when it can't be read as written.

    Every value is read as text, as written: names like 404 stay names, and dates like 20201225 stay dates. Only empty
    cells count as blank, so values like NA (North America) are read as written.
    """
    raw = source.read_bytes() if isinstance(source, Path) else source.getvalue()
    try:
        # utf-8-sig also reads the byte-order mark Excel puts at the start of a CSV UTF-8 file.
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{file_name} isn't saved as UTF-8 text. Save it as CSV UTF-8 and try again.") from error
    if not text.strip():
        raise ValueError(f"{file_name} is empty.")
    check_row_widths(text, file_name)
    try:
        return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, na_values=[""])
    except pd.errors.ParserError as error:
        raise ValueError(f"{file_name} can't be read as a CSV file: {str(error).strip()}.") from error


def read_plan_file(file_name: str) -> pd.DataFrame:
    """Read a plan file from the plan folder, stopping with a clear message if the folder doesn't have it."""
    path = plan_dir() / file_name
    if not path.exists():
        raise ValueError(f"The tracking plan folder {path.parent} has no {file_name}. Add it in Setup.")
    return read_plan_csv(path, file_name)


def load_events_plan() -> pd.DataFrame:
    """Read the event plan and check its values."""
    plan = read_plan_file("events.csv")
    check_events_plan(plan)
    return plan


def load_field_plan() -> pd.DataFrame:
    """Read the field plan and check its values."""
    plan = read_plan_file("event_fields.csv")
    check_field_plan(plan)
    return plan


def check_dependencies(dependencies: pd.DataFrame) -> None:
    """Check the dependency file's columns, that every row names both events and a reason, and that each pair is
    listed once (a repeated pair would count its days twice)."""
    check_columns(dependencies, "event_dependencies.csv")
    check_names(dependencies, ["event_name", "requires"], "event_dependencies.csv")
    reasons = dependencies["reason"]
    if reasons.isna().any() or (reasons.astype(str).str.strip() == "").any():
        raise ValueError(
            "event_dependencies.csv: the reason column has a blank cell. "
            "Say why each event requires the other: the ticket quotes it."
        )
    repeated = dependencies[dependencies.duplicated(["event_name", "requires"], keep=False)]
    if not repeated.empty:
        pairs = sorted(
            {
                f"{event} requires {required}"
                for event, required in zip(repeated["event_name"], repeated["requires"], strict=True)
            }
        )
        raise ValueError(
            f"event_dependencies.csv lists these dependencies more than once: {', '.join(pairs)}. Keep one row each."
        )


def check_calendar(calendar: pd.DataFrame) -> None:
    """Check the holiday calendar's columns, that every row has a date and a name, and that dates are real days
    written YYYYMMDD, the form they are matched in. A date that isn't a day (e.g. 20202512, day and month swapped)
    would match no day, so its holiday would be left out of the tickets without a word."""
    check_columns(calendar, "calendar.csv")
    check_names(calendar, ["date", "name"], "calendar.csv")
    dates = calendar["date"].dropna().astype(str)
    days = pd.to_datetime(dates, format="%Y%m%d", errors="coerce")
    odd = sorted(set(dates[~dates.str.fullmatch(r"[0-9]{8}") | days.isna()]))
    if odd:
        raise ValueError(
            f"calendar.csv: the date column has {', '.join(odd)}. Write each date as a real day, YYYYMMDD, e.g. 20201225."
        )


def check_field_events(plan: pd.DataFrame, events: pd.DataFrame) -> None:
    """Stop when an active field belongs to an event events.csv doesn't list.

    A misspelled event never arrives, so its fields would be skipped without a word.
    """
    unknown = sorted(set(plan.loc[plan["status"] == "active", "event_name"]) - set(events["event_name"]))
    if unknown:
        raise ValueError(
            f"event_fields.csv has active fields for events that aren't in events.csv: {', '.join(unknown)}. "
            "Fix the spelling, or add the events to events.csv."
        )


def check_dependency_events(dependencies: pd.DataFrame | None, events: pd.DataFrame) -> None:
    """Stop when a dependency names an event events.csv doesn't list as active.

    A misspelled event matches no data, and a deprecated or planned event isn't expected to fire,
    so either would be reported as a dependency break on every day.
    """
    if dependencies is None:
        return
    named = set(dependencies["event_name"]) | set(dependencies["requires"])
    unknown = sorted(named - set(events["event_name"]))
    if unknown:
        raise ValueError(
            f"event_dependencies.csv names events that aren't in events.csv: {', '.join(unknown)}. "
            "Fix the spelling, or add the events to events.csv."
        )
    inactive = sorted(named - set(events.loc[events["status"] == "active", "event_name"]))
    if inactive:
        raise ValueError(
            f"event_dependencies.csv names events that aren't active in events.csv: {', '.join(inactive)}. "
            "Remove those rows, since a deprecated or planned event isn't expected to fire."
        )


# The check for each plan file, used when the audit reads the file and when a file is uploaded in Setup.
PLAN_CHECKS = {
    "events.csv": check_events_plan,
    "event_fields.csv": check_field_plan,
    "event_dependencies.csv": check_dependencies,
    "calendar.csv": check_calendar,
}


def check_event_case(events: pd.DataFrame) -> None:
    """Stop when events.csv lists two events DuckDB would read from one table, since its table names ignore case."""
    clash = sorted(set(events.loc[events["event_name"].str.lower().duplicated(keep=False), "event_name"]))
    if clash:
        raise ValueError(
            f"events.csv lists {', '.join(clash)}, which DuckDB reads from the same table, "
            "since its table names ignore case. Keep one."
        )


def check_plan_folder(folder: Path, source: str) -> None:
    """Stop with a clear message when a folder chosen in Setup isn't a tracking plan this source can audit.

    events.csv and event_fields.csv must be there, and every plan file there must pass the checks the audit runs.
    """
    if not folder.is_dir():
        raise ValueError(f"No folder at {folder}.")
    plans = {}
    for file_name, check in PLAN_CHECKS.items():
        path = folder / file_name
        if not path.exists():
            if file_name in ("events.csv", "event_fields.csv"):
                raise ValueError(f"The tracking plan folder {folder} has no {file_name}.")
            continue
        plans[file_name] = read_plan_csv(path, file_name)
        check(plans[file_name])
    name = SOURCES[source]
    check_locations(
        plans["event_fields.csv"],
        source,
        f"Set the tracking plan folder to one made for {name} (e.g. {SOURCE_DEFAULTS[source]['plan_dir']}), "
        "or replace event_fields.csv below.",
    )
    check_field_events(plans["event_fields.csv"], plans["events.csv"])
    check_dependency_events(plans.get("event_dependencies.csv"), plans["events.csv"])
    if source == "duckdb":
        check_event_case(plans["events.csv"])


def load_dependencies() -> pd.DataFrame | None:
    """Read and check the event dependencies, or return None if the plan has none."""
    path = plan_dir() / "event_dependencies.csv"
    if not path.exists():
        return None
    dependencies = read_plan_csv(path, "event_dependencies.csv")
    check_dependencies(dependencies)
    return dependencies


def load_event_severities() -> dict[str, str]:
    """Read each event's severity_if_missing rating from the tracking plan."""
    plan = load_events_plan()
    rated = plan.dropna(subset=["severity_if_missing"])
    return dict(zip(rated["event_name"], rated["severity_if_missing"], strict=True))


def load_event_uses() -> dict[str, str]:
    """Read what each event is used in from the tracking plan."""
    plan = load_events_plan()
    used = plan.dropna(subset=["used_in"])
    return dict(zip(used["event_name"], used["used_in"], strict=True))


def load_field_uses() -> dict[tuple[str, str], str]:
    """Read what each active field is used in, keyed by (event, field), leaving out fields with a blank used_in."""
    plan = load_field_plan()
    plan = plan[plan["status"] == "active"].dropna(subset=["used_in"])
    return dict(zip(zip(plan["event_name"], plan["field_name"], strict=True), plan["used_in"], strict=True))


def load_holidays() -> dict[str, str]:
    """Read and check the holiday calendar, keyed by date in YYYYMMDD format, or return no holidays if there is none."""
    path = plan_dir() / "calendar.csv"
    if not path.exists():
        return {}
    calendar = read_plan_csv(path, "calendar.csv")
    check_calendar(calendar)
    observed = calendar["observed"].fillna("")
    labels = calendar["name"].where(observed == "", calendar["name"] + ": " + observed)
    # Two holidays can fall on one date (the store sells internationally), so their labels are joined.
    return labels.groupby(calendar["date"], sort=False).agg("; ".join).to_dict()
