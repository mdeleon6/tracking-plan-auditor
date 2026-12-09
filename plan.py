"""Read the tracking plan files from the folder set in settings.toml."""

from pathlib import Path

import pandas as pd

from build_sql import unknown_ga4_fields
from settings import load_settings

# Set to use another plan folder than settings.toml names, e.g. in tests.
PLAN_DIR: Path | None = None

# The values the audit understands in each plan column. Anything else would be checked wrongly, so it stops the run.
EVENT_VALUES = {"status": {"active", "deprecated", "planned"}}
FIELD_VALUES = {
    "location": {"event_params", "items", "ecommerce", "geo", "device", "top_level", "column"},
    "type": {"string", "number"},
    "required": {"yes", "no"},
    "status": {"active", "deprecated", "planned"},
    "measured_per": {"event", "product"},
}


def plan_dir() -> Path:
    """Return the tracking plan folder: PLAN_DIR if set, else settings.toml's plan_dir, read each time so edits apply without a restart."""
    if PLAN_DIR is not None:
        return PLAN_DIR
    return Path(__file__).parent / load_settings()["plan_dir"]


# Where each data source keeps fields: GA4 in BigQuery nests them, a table per event stores each as a column.
SOURCE_LOCATIONS = {
    "bigquery": {"event_params", "items", "ecommerce", "geo", "device", "top_level"},
    "duckdb": {"column"},
}


def check_values(plan: pd.DataFrame, allowed: dict[str, set[str]], file_name: str) -> None:
    """Stop with a clear message when a plan column holds a blank or a value the audit does not understand."""
    for column, values in allowed.items():
        if column not in plan.columns:
            continue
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


def check_events_plan(plan: pd.DataFrame) -> None:
    """Check the event plan's names and values, and that each event is listed once."""
    check_names(plan, ["event_name"], "events.csv")
    check_values(plan, EVENT_VALUES, "events.csv")
    repeated = sorted(set(plan.loc[plan["event_name"].duplicated(), "event_name"]))
    if repeated:
        raise ValueError(f"events.csv lists these events more than once: {', '.join(repeated)}.")


def check_field_plan(plan: pd.DataFrame) -> None:
    """Check the field plan's values, and that each field is listed once per event.

    The checks name a field by event and field name, so the same name planned in two locations
    (e.g. transaction_id in event_params and in ecommerce) would be mixed together.
    """
    check_names(plan, ["event_name", "field_name"], "event_fields.csv")
    check_values(plan, FIELD_VALUES, "event_fields.csv")
    per_product = plan[(plan["measured_per"] == "product") & (plan["location"] != "items")]
    if not per_product.empty:
        names = sorted(
            {
                f"{event}.{field}"
                for event, field in zip(per_product["event_name"], per_product["field_name"], strict=True)
            }
        )
        raise ValueError(
            f"event_fields.csv measures these fields per product, but only items fields have products: {', '.join(names)}. "
            "Set measured_per to event."
        )
    repeated = plan[plan.duplicated(["event_name", "field_name"], keep=False)]
    if not repeated.empty:
        pairs = sorted(
            {f"{event}.{field}" for event, field in zip(repeated["event_name"], repeated["field_name"], strict=True)}
        )
        raise ValueError(
            f"event_fields.csv lists these fields more than once for the same event: {', '.join(pairs)}. "
            "Keep one row per event and field."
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
        unknown = unknown_ga4_fields(list(zip(plan["location"], plan["field_name"], strict=True)))
        if unknown:
            raise ValueError(
                f"event_fields.csv has geo or device fields that the GA4 export doesn't have: {', '.join(unknown)}. "
                "Use the GA4 column name, e.g. device_category for device.category."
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


def load_dependencies() -> pd.DataFrame | None:
    """Read the event dependencies, or return None if the plan has none."""
    path = plan_dir() / "event_dependencies.csv"
    if not path.exists():
        return None
    return pd.read_csv(path)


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
    """Read what each field is used in, keyed by (event, field), leaving out fields with a blank used_in."""
    plan = load_field_plan().dropna(subset=["used_in"])
    return dict(zip(zip(plan["event_name"], plan["field_name"], strict=True), plan["used_in"], strict=True))


def load_holidays() -> dict[str, str]:
    """Read the holiday calendar, keyed by date in YYYYMMDD format."""
    calendar = pd.read_csv(plan_dir() / "calendar.csv", dtype={"date": str}).dropna(subset=["date", "name"])
    observed = calendar["observed"].fillna("")
    labels = calendar["name"].where(observed == "", calendar["name"] + ": " + observed)
    return dict(zip(calendar["date"], labels, strict=True))
