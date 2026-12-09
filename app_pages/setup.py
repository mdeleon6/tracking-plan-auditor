"""Choose the data source and tracking plan to audit."""

from datetime import date, datetime
from pathlib import Path

import streamlit as st

from build_sql import check_table
from plan import PLAN_CHECKS, check_locations, plan_dir, read_plan_csv
from run_checks import DEMO
from settings import MIN_FRACTION, SETTINGS_PATH, load_settings, settings_text


def to_date(text: str) -> date:
    """Turn a GA4-style 20201101 date into a date the date picker understands."""
    return datetime.strptime(text, "%Y%m%d").date()


def save_file(path: Path, content: str | bytes) -> None:
    """Save text (with this system's line endings, as before) or an upload's bytes as written.

    A failed save (e.g. the file is open in Excel, which locks it on Windows) is explained in the error.
    """
    try:
        if isinstance(content, str):
            path.write_text(content, encoding="utf-8")
        else:
            path.write_bytes(content)
    except OSError as error:
        raise OSError(f"{path.name} couldn't be saved: {error}. Close it in other programs and try again.") from error


def forget_results() -> None:
    """Drop results and drafts made with the old settings or plan, so nothing stale is shown."""
    for key in ("results", "drafts"):
        st.session_state.pop(key, None)


st.title("Setup")
if DEMO:
    st.info(
        "Demo: settings and the tracking plan are read-only. Clone the repo to audit your own GA4 export.",
        icon=":material/lock:",
    )
try:
    settings = load_settings()
except ValueError as error:
    st.error(f"{error} Fix it in settings.toml, then reload this page.", icon=":material/error:")
    st.stop()

with st.form("settings"):
    st.subheader("Data source")
    table = st.text_input(
        "GA4 export table",
        value=settings["table"],
        help="The dataset's daily tables, ending in *, e.g. project.dataset.events_*. The dates pick the days.",
    )
    billing_project = st.text_input(
        "Billing project", value=settings["billing_project"], help="The Google Cloud project charged for the queries."
    )
    dates = st.date_input("Dates to audit", value=(to_date(settings["start_date"]), to_date(settings["end_date"])))
    min_records = st.number_input(
        "Skip days with fewer records than", min_value=1, value=settings["min_records_per_day"]
    )
    with st.expander("Check thresholds", icon=":material/tune:"):
        min_coverage = st.number_input(
            "Required field coverage",
            min_value=MIN_FRACTION,
            max_value=1.0,
            step=0.01,
            format="%.4f",
            value=float(settings["min_coverage"]),
            help="Required fields must be present on at least this share of their events or products. 0.99 = 99%.",
        )
        max_drop = st.number_input(
            "Coverage drop to flag",
            min_value=MIN_FRACTION,
            max_value=1.0,
            step=0.01,
            format="%.4f",
            value=float(settings["max_drop"]),
            help="How far a day's coverage must fall below normal to be flagged. 0.10 = 10 percentage points.",
        )
        shift_window_days = st.number_input(
            "Days of history for lasting drops",
            min_value=1,
            value=int(settings["shift_window_days"]),
            help="Each day is compared with this many previous days combined.",
        )
        alpha = st.number_input(
            "Chance level (alpha)",
            min_value=MIN_FRACTION,
            max_value=1.0,
            step=0.01,
            format="%.4f",
            value=float(settings["alpha"]),
            help="Lower means only stronger evidence is flagged.",
        )
        low_day_ratio = st.number_input(
            "Low day ratio",
            min_value=MIN_FRACTION,
            max_value=1.0,
            step=0.01,
            format="%.4f",
            value=float(settings["low_day_ratio"]),
            help="A day is low when an event is below this share of its typical count for that weekday.",
        )
        low_day_min_events = st.number_input(
            "Events low together for one ticket",
            min_value=1,
            value=int(settings["low_day_min_events"]),
            help="Low days are grouped into one ticket when at least this many events are low on the same day.",
        )
        repeated_count_share = st.number_input(
            "Repeated product count share",
            min_value=MIN_FRACTION,
            max_value=1.0,
            step=0.01,
            format="%.4f",
            value=float(settings["repeated_count_share"]),
            help="Flag an event when at least this share of its records carry the same product count above 1.",
        )
    saved = st.form_submit_button("Save settings", type="primary", icon=":material/save:", disabled=DEMO)


if saved:
    if len(dates) != 2:
        st.error("Pick both a start and an end date.")
        st.stop()
    start, end = dates
    try:
        if settings["source"] == "bigquery":
            check_table(table.strip())
        save_file(
            SETTINGS_PATH,
            settings_text(
                settings
                | {
                    "billing_project": billing_project.strip(),
                    "table": table.strip(),
                    "start_date": start.strftime("%Y%m%d"),
                    "end_date": end.strftime("%Y%m%d"),
                    "min_records_per_day": int(min_records),
                    "min_coverage": min_coverage,
                    "max_drop": max_drop,
                    "shift_window_days": int(shift_window_days),
                    "alpha": alpha,
                    "low_day_ratio": low_day_ratio,
                    "low_day_min_events": int(low_day_min_events),
                    "repeated_count_share": repeated_count_share,
                }
            ),
        )
    except (ValueError, OSError) as error:
        st.error(str(error), icon=":material/error:")
        st.stop()
    forget_results()
    st.success("Settings saved. Run the audit again on the Results page.")


st.subheader("Tracking plan")
plan_files = {
    "Events": "events.csv",
    "Fields": "event_fields.csv",
    "Dependencies": "event_dependencies.csv",
    "Holidays": "calendar.csv",
}
for tab, file_name in zip(st.tabs(list(plan_files)), plan_files.values(), strict=True):
    with tab:
        path = plan_dir() / file_name
        upload = None if DEMO else st.file_uploader(f"Replace {file_name}", type="csv", key=f"upload_{file_name}")
        if upload is not None:
            problem = None
            # The file checks the audit runs when it reads the file, so a file the audit can't use is never saved.
            try:
                # Read as text, so values like calendar dates are checked as written, not as numbers.
                uploaded = read_plan_csv(upload, file_name, dtype=str)
                PLAN_CHECKS[file_name](uploaded)
                if file_name == "event_fields.csv":
                    check_locations(uploaded, load_settings()["source"])
            except ValueError as error:
                problem = str(error)
            if problem:
                st.error(problem, icon=":material/error:")
            elif st.button(f"Use the uploaded {file_name}", type="primary", key=f"use_{file_name}"):
                try:
                    save_file(path, upload.getvalue())
                except OSError as error:
                    st.error(str(error), icon=":material/error:")
                else:
                    forget_results()
                    st.success(f"{file_name} replaced. Run the audit again on the Results page.")
        if path.exists():
            try:
                saved_plan = read_plan_csv(path, file_name)
            except (ValueError, OSError) as error:
                st.error(str(error), icon=":material/error:")
            else:
                st.dataframe(saved_plan, hide_index=True, alt=f"Tracking plan file {file_name}")
        else:
            st.info(f"No {file_name} yet.")
