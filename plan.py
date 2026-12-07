"""Read the tracking plan files from the folder set in settings.toml."""
import tomllib
from pathlib import Path

import pandas as pd

# Set to use another plan folder than settings.toml names, e.g. in tests.
PLAN_DIR: Path | None = None


def plan_dir() -> Path:
    """Return the tracking plan folder: PLAN_DIR if set, else settings.toml's plan_dir, read each time so edits apply without a restart."""
    if PLAN_DIR is not None:
        return PLAN_DIR
    with open(Path(__file__).parent / "settings.toml", "rb") as f:
        settings = tomllib.load(f)
    return Path(__file__).parent / settings.get("plan_dir", "tracking_plan")


def load_events_plan() -> pd.DataFrame:
    """Read the event plan."""
    return pd.read_csv(plan_dir() / "events.csv")


def load_field_plan() -> pd.DataFrame:
    """Read the field plan."""
    return pd.read_csv(plan_dir() / "event_fields.csv")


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
    """Read what each field is used in, keyed by (event, field)."""
    plan = load_field_plan()
    return dict(zip(zip(plan["event_name"], plan["field_name"], strict=True), plan["used_in"], strict=True))


def load_holidays() -> dict[str, str]:
    """Read the holiday calendar, keyed by date in YYYYMMDD format."""
    calendar = pd.read_csv(plan_dir() / "calendar.csv", dtype={"date": str})
    return dict(zip(calendar["date"], calendar["name"] + ": " + calendar["observed"], strict=True))
