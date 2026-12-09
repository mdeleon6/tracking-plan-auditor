"""Read the tracking plan files from the folder set in settings.toml."""

from pathlib import Path

import pandas as pd

from build_sql import PLAIN_NAME, ga4_field_problem
from settings import load_settings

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
EVENT_VALUES = {"status": STATUSES}
FIELD_VALUES = {
    "location": SOURCE_LOCATIONS["bigquery"] | SOURCE_LOCATIONS["duckdb"],
    "type": {"string", "number"},
    "required": {"yes", "no"},
    "status": STATUSES,
    "measured_per": {"event", "product"},
}


def plan_dir() -> Path:
    """Return the tracking plan folder: PLAN_DIR if set, else settings.toml's plan_dir, read each time so edits apply without a restart."""
    if PLAN_DIR is not None:
        return PLAN_DIR
    return Path(__file__).parent / load_settings()["plan_dir"]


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
    """Stop with a clear message when a name column has a blank cell."""
    for column in columns:
        if plan[column].isna().any() or (plan[column].astype(str).str.strip() == "").any():
            raise ValueError(f"{file_name}: the {column} column has a blank cell. Every row needs a name.")


def event_field_names(rows: pd.DataFrame) -> str:
    """List the rows' fields as event.field, sorted, for an error message."""
    names = {f"{event}.{field}" for event, field in zip(rows["event_name"], rows["field_name"], strict=True)}
    return ", ".join(sorted(names))


def check_events_plan(plan: pd.DataFrame) -> None:
    """Check the event plan's columns, names and values, and that each event is listed once."""
    check_columns(plan, "events.csv")
    check_names(plan, ["event_name"], "events.csv")
    check_values(plan, EVENT_VALUES, "events.csv")
    repeated = sorted(set(plan.loc[plan["event_name"].duplicated(), "event_name"]))
    if repeated:
        raise ValueError(f"events.csv lists these events more than once: {', '.join(repeated)}.")


def check_field_plan(plan: pd.DataFrame) -> None:
    """Check the field plan's columns, names and values, and that each active field is listed once per event.

    The checks name a field by event and field name, so the same name active in two locations
    (e.g. transaction_id in event_params and in ecommerce) would be mixed together. Only active fields are
    checked, so a field that moved can keep its old row as deprecated.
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
    repeated = active[active.duplicated(["event_name", "field_name"], keep=False)]
    if not repeated.empty:
        raise ValueError(
            f"event_fields.csv lists these active fields more than once for the same event: "
            f"{event_field_names(repeated)}. Keep one active row per event and field."
        )


def check_locations(plan: pd.DataFrame, source: str) -> None:
    """Stop when the plan places fields where this data source can't hold them, since those fields would go unchecked."""
    allowed = SOURCE_LOCATIONS[source]
    wrong = sorted(set(plan["location"].dropna()) - allowed)
    if wrong:
        raise ValueError(
            f"event_fields.csv uses the location {', '.join(wrong)}, which the {source} source doesn't have. "
            f"Use one of: {', '.join(sorted(allowed))}, or change source in settings.toml."
        )
    if source == "bigquery":
        check_plain_names(plan)


def check_plain_names(plan: pd.DataFrame) -> None:
    """Stop when an event or field name would break the GA4 queries, which use the names as written."""
    for column in ("event_name", "field_name"):
        odd = sorted({str(name) for name in plan[column] if not PLAIN_NAME.fullmatch(str(name))})
        if odd:
            raise ValueError(
                f"event_fields.csv: the {column} column has names that are not plain names: {', '.join(odd)}. "
                "Use letters, digits and underscores only."
            )


def check_ga4_columns(plan: pd.DataFrame, schema: dict[str, str]) -> None:
    """Stop when an active field outside event_params names a column the export doesn't have, or has another type.

    schema is the export's own column list, read from BigQuery, so this fits the sample and real exports alike.
    Only active fields are queried, so deprecated and planned rows may name columns the export no longer has.
    """
    active = plan[plan["status"] == "active"]
    rows = zip(active["event_name"], active["location"], active["field_name"], active["type"], strict=True)
    problems = []
    for event, location, field, field_type in rows:
        problem = ga4_field_problem(location, field, field_type, schema)
        if problem:
            problems.append(f"{event}.{field} ({problem})")
    if problems:
        raise ValueError(
            f"event_fields.csv has fields the GA4 export can't hold as planned: {'; '.join(sorted(problems))}. "
            "Use the export's column name and type, e.g. device_category (string) for device.category."
        )


def load_events_plan() -> pd.DataFrame:
    """Read the event plan and check its values."""
    plan = pd.read_csv(plan_dir() / "events.csv")
    check_events_plan(plan)
    return plan


def load_field_plan() -> pd.DataFrame:
    """Read the field plan and check its values."""
    plan = pd.read_csv(plan_dir() / "event_fields.csv")
    check_field_plan(plan)
    return plan


def check_dependencies(dependencies: pd.DataFrame) -> None:
    """Check the dependency file's columns, and that every row names both events."""
    check_columns(dependencies, "event_dependencies.csv")
    check_names(dependencies, ["event_name", "requires"], "event_dependencies.csv")


def check_calendar(calendar: pd.DataFrame) -> None:
    """Check the holiday calendar's columns, and that its dates are written YYYYMMDD, the form they are matched in."""
    check_columns(calendar, "calendar.csv")
    dates = calendar["date"].dropna().astype(str)
    odd = sorted(set(dates[~dates.str.fullmatch(r"\d{8}")]))
    if odd:
        raise ValueError(f"calendar.csv: the date column has {', '.join(odd)}. Write dates as YYYYMMDD, e.g. 20201225.")


# The check for each plan file, used when the audit reads the file and when a file is uploaded in Setup.
PLAN_CHECKS = {
    "events.csv": check_events_plan,
    "event_fields.csv": check_field_plan,
    "event_dependencies.csv": check_dependencies,
    "calendar.csv": check_calendar,
}


def load_dependencies() -> pd.DataFrame | None:
    """Read and check the event dependencies, or return None if the plan has none."""
    path = plan_dir() / "event_dependencies.csv"
    if not path.exists():
        return None
    dependencies = pd.read_csv(path)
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
    calendar = pd.read_csv(path, dtype={"date": str})
    check_calendar(calendar)
    calendar = calendar.dropna(subset=["date", "name"])
    observed = calendar["observed"].fillna("")
    labels = calendar["name"].where(observed == "", calendar["name"] + ": " + observed)
    return dict(zip(calendar["date"], labels, strict=True))
