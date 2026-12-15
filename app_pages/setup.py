"""Choose the data source and tracking plan to audit."""

import contextlib
import os
import time
import uuid
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import last_run
from build_sql import check_billing_project, check_table
from plan import (
    PLAN_CHECKS,
    check_dependency_events,
    check_event_case,
    check_field_events,
    check_locations,
    check_plan_folder,
    plan_dir,
    read_plan_csv,
)
from run_checks import DEMO
from run_duck import check_database
from settings import (
    APP_FOLDER,
    MAX_DAYS_AGO,
    MIN_FRACTION,
    SETTINGS_PATH,
    SOURCES,
    check_settings_text,
    latest_end_date,
    load_settings,
    settings_text,
)


def to_date(text: str) -> date:
    """Turn a GA4-style 20201101 date into a date the date picker understands."""
    return datetime.strptime(text, "%Y%m%d").date()


def check_source_fit(uploaded: pd.DataFrame, file_name: str, source: str, fix: str) -> None:
    """Stop when an uploaded plan file can't be audited on this source: its field locations, or, for DuckDB, event
    names that differ only in case. fix says what to do about a wrong location."""
    if file_name == "event_fields.csv":
        check_locations(uploaded, source, fix)
    if file_name == "events.csv" and source == "duckdb":
        check_event_case(uploaded)


def holds(path: Path, content: str | bytes) -> bool:
    """Whether the file already holds this content, so saving it would change nothing. Text is compared as it reads
    back, so line endings don't count."""
    try:
        return (path.read_text(encoding="utf-8") if isinstance(content, str) else path.read_bytes()) == content
    except (OSError, UnicodeDecodeError):
        return False


def replace_when_free(source: Path, target: Path) -> None:
    """Swap source in for target. On Windows a file another tab is reading for a moment (every page reads
    settings.toml) can't be replaced, so it is tried again for up to a second; a file held longer, e.g. open in Excel,
    raises PermissionError."""
    deadline = time.monotonic() + 1
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def save_file(path: Path, content: str | bytes) -> None:
    """Save text (with this system's line endings, as before) or an upload's bytes as written.

    Written to a file of its own next to it, then swapped in in one step, so another tab reading it meanwhile (every
    page reads settings.toml) gets the old file or the new one, never half of one. A failed save (e.g. the file is
    open in Excel, which locks it on Windows, or its folder was deleted) leaves the file as it was and is explained in
    the error.
    """
    partial = path.with_name(f".{path.name}.{uuid.uuid4().hex}.new")
    try:
        if isinstance(content, str):
            partial.write_text(content, encoding="utf-8")
        else:
            partial.write_bytes(content)
        replace_when_free(partial, path)
    except FileNotFoundError as error:
        # Only a plan file's folder can be swapped for another in Setup; settings.toml lives in the app folder.
        fix = (
            "Restore it."
            if path == SETTINGS_PATH
            else "Restore it, or pick another tracking plan folder above and save settings."
        )
        raise OSError(f"{path.name} couldn't be saved: the folder {path.parent} no longer exists. {fix}") from error
    except OSError as error:
        raise OSError(f"{path.name} couldn't be saved: {error}. Close it in other programs and try again.") from error
    finally:
        # Gone once swapped in; left only by a failed save.
        with contextlib.suppress(OSError):
            partial.unlink(missing_ok=True)


def save_unless_running(path: Path, content: str | bytes) -> None:
    """Save the file (see save_file) holding the inputs lock, so it is never changed while an audit reads it. Raises
    OSError saying so when an audit is running, in this or another tab."""
    with last_run.inputs_lock(wait=last_run.INPUTS_WAIT_SECONDS) as held:
        if not held:
            raise OSError(
                f"{path.name} can't be saved while an audit is running, as the audit is reading it. Save it once the "
                "audit finishes."
            )
        save_file(path, content)


def folder_conflict(folder: Path, file_name: str, uploaded: pd.DataFrame) -> str | None:
    """Say how an uploaded plan file disagrees with the folder's other plan files, e.g. events.csv without an event
    event_fields.csv still lists, or return None.

    Such a file is still allowed: replacing a plan one file at a time passes through a mismatch, and refusing it would
    leave no way through. The audit stops on the mismatch until the other file is replaced too.
    """
    plans = {}
    for name in ("events.csv", "event_fields.csv", "event_dependencies.csv"):
        if name == file_name:
            plans[name] = uploaded
        elif (folder / name).exists():
            try:
                plans[name] = read_plan_csv(folder / name, name)
                PLAN_CHECKS[name](plans[name])
            except (ValueError, OSError):
                return None  # That file can't be compared; its own tab shows what is wrong with it.
    if file_name not in plans or "events.csv" not in plans:
        return None
    try:
        # Only the checks this file is part of, so a mismatch between two other files isn't laid on it.
        if file_name in ("events.csv", "event_fields.csv") and "event_fields.csv" in plans:
            check_field_events(plans["event_fields.csv"], plans["events.csv"])
        if file_name in ("events.csv", "event_dependencies.csv"):
            check_dependency_events(plans.get("event_dependencies.csv"), plans["events.csv"])
    except ValueError as error:
        return str(error)
    return None


def replaced_notice(
    file_name: str,
    path: Path,
    uploaded: pd.DataFrame,
    source: str,
    saved_source: str,
    unchanged: bool,
    conflict: str | None,
) -> tuple[str, str]:
    """Say what replacing a plan file did, as ("success" or "warning", message), dropping the last run if it used it
    and bringing back a saved run made with the new plan, if there is one.

    Only the saved source's plan is one the last run used; another source's plan leaves it current.
    """
    if unchanged:
        return "success", f"{file_name} already holds this file's contents, so nothing changed."
    # Problems the audit would stop on, or a saved run out of reach just now, come first, as a warning; the step for
    # another source's folder is no problem, since that folder isn't audited until it is saved.
    problems = [f"{conflict} Replace the other file to match before running the audit."] if conflict else []
    steps = []
    if path.parent.resolve() != plan_dir().resolve():
        steps.append(f"Save settings with {SOURCES[source]} to audit with it.")
    else:
        # The session's run was made with the old file. It is put away, never lost, and comes back if the file does.
        last_run.put_away()
        try:
            if saved_source != source:
                check_source_fit(uploaded, file_name, saved_source, "")
        except ValueError:
            # Both sources use this folder. Refusing the file here would leave no way to switch: saving the new
            # source needs a plan that suits it. So it is kept, and the step said.
            problems.append(
                f"It suits {SOURCES[source]}, but {SOURCES[saved_source]} is the source saved now, which this "
                f"folder's plan no longer suits. Save settings with {SOURCES[source]} before running the audit."
            )
        else:
            if not problems:
                # A run saved with this plan comes back, e.g. after putting back the file it replaced.
                last_run.restore()
                if "results" in st.session_state:
                    steps.append("The last run made with this plan is back, with its drafts.")
                elif reason := last_run.out_of_reach("run the audit on the Results page"):
                    problems.append(reason)
                else:
                    steps.append("Run the audit again on the Results page.")
    return ("warning" if problems else "success"), " ".join([f"{file_name} replaced.", *problems, *steps])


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
except FileNotFoundError as error:
    st.error(f"{error} Then reload this page.", icon=":material/error:")
    st.stop()
except OSError as error:
    st.error(
        f"settings.toml couldn't be read: {error}. Close it in other programs, then reload this page.",
        icon=":material/error:",
    )
    st.stop()

# Saving is checked again when Save is pressed, as an audit may start after this page was shown.
running = not DEMO and last_run.audit_running()
if running:
    st.info(
        "An audit is running, so settings and the tracking plan can't be changed until it finishes. Reload this page "
        "once it has.",
        icon=":material/lock:",
    )

st.subheader("Data source")
# Outside the form, so choosing a source shows its own fields straight away.
source = st.segmented_control(
    "Source",
    list(SOURCES),
    format_func=SOURCES.get,
    default=settings["source"],
    required=True,
    disabled=DEMO,
    help="BigQuery reads a GA4 export. DuckDB reads a database file with one table per event.",
)
# Outside the form too, so the latest day the date picker offers follows it straight away. The saved value is part of
# the key, so the box reloads when settings.toml changes.
days_ago = st.number_input(
    "Last fully listed day: days before today",
    min_value=1,
    max_value=MAX_DAYS_AGO,
    value=int(settings["last_complete_days_ago"]),
    key=f"days_ago_{settings['last_complete_days_ago']}",
    disabled=DEMO,
    help="The last day whose data is complete, counted back from today: 1 is yesterday. The dates to audit end on "
    "it or before, so a day whose data is still loading isn't reported as missing data. GA4 can update a day's "
    "table for up to 3 days after it ends, so use 4 for GA4. Saved with the settings below.",
)
latest = latest_end_date(int(days_ago))
st.caption(f"Last fully listed day: {latest:%b} {latest.day}, {latest.year}")
with st.form("settings"):
    # Each source keeps its own saved settings, so switching the source fills in that source's saved values. Only the
    # chosen source's boxes are shown, and a form sends nothing until Save, so a value typed but not saved is lost when
    # the source changes.
    table, billing_project, database = settings["table"], settings["billing_project"], settings["database"]
    if source == "bigquery":
        table = st.text_input(
            "GA4 export table",
            value=table,
            help="The dataset's daily tables, ending in *, e.g. project.dataset.events_*. The dates pick the days.",
        )
        billing_project = st.text_input(
            "Billing project", value=billing_project, help="The Google Cloud project charged for the queries."
        )
    else:
        database = st.text_input(
            "DuckDB database file",
            value=database,
            help="The .duckdb file to audit: a full path, or one relative to the app folder.",
        )
    plan_folder = st.text_input(
        "Tracking plan folder",
        value=settings[f"{source}_plan_dir"],
        # The saved value is part of the key, so the box reloads when settings.toml changes (e.g. in another tab)
        # instead of keeping an old value that the next save would write back.
        key=f"plan_dir_{source}_{settings[f'{source}_plan_dir']}",
        help="The folder holding events.csv, event_fields.csv and the other plan files: "
        "a full path, or one relative to the app folder.",
    )
    saved_dates = (to_date(settings[f"{source}_start_date"]), to_date(settings[f"{source}_end_date"]))
    # Only the saved source's dates must end by the last fully listed day (see check_last_complete_day), so the other
    # source's may end later. The picker can't show a day past it, so they are brought back to it, and saved that way.
    shown_dates = tuple(min(day, latest) for day in saved_dates)
    if saved_dates[0] > latest:
        st.info(
            f"The {SOURCES[source]} dates saved start on {saved_dates[0]:%b} {saved_dates[0].day}, "
            f"{saved_dates[0].year}, after the last fully listed day, so both are moved back to one day on or "
            "before it. Pick an earlier start date.",
            icon=":material/info:",
        )
    elif shown_dates != saved_dates:
        st.info(
            f"The {SOURCES[source]} dates saved end on {saved_dates[1]:%b} {saved_dates[1].day}, "
            f"{saved_dates[1].year}, after the last fully listed day, so they are moved back to end by it.",
            icon=":material/info:",
        )
    dates = st.date_input(
        "Dates to audit",
        value=shown_dates,
        # The saved dates are part of the key, so the box reloads when settings.toml changes. The latest day isn't:
        # changing the last fully listed day (or midnight passing) keeps a pick still within it, and Streamlit puts
        # one past it back to the value above.
        key=f"dates_{source}_{settings[f'{source}_start_date']}_{settings[f'{source}_end_date']}",
        # Days whose data may still be loading can't be picked, or a partly loaded day would look like missing data.
        max_value=latest,
        help=f"Up to {latest:%b} {latest.day}, {latest.year}, the last fully listed day: later days' data may still "
        "be loading.",
    )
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
            "Days with data to compare for lasting drops",
            min_value=1,
            value=int(settings["shift_window_days"]),
            help="Each day is compared with this many previous days with data combined.",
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
    saved = st.form_submit_button("Save settings", type="primary", icon=":material/save:", disabled=DEMO or running)


if saved:
    if len(dates) != 2:
        st.error("Pick both a start and an end date.")
        st.stop()
    start, end = dates
    try:
        # Paths are relative to the app folder, as the audit reads them. Only a new source, database or plan folder is
        # checked, so a database another program has open, or a plan midway through being replaced file by file,
        # can't block saving another setting. The audit checks them again when it runs.
        new_source = source != settings["source"]
        if source == "bigquery":
            check_table(table.strip())
            check_billing_project(billing_project.strip())
        elif new_source or database.strip() != settings["database"]:
            check_database(APP_FOLDER / database.strip())
        if new_source or plan_folder.strip() != settings[f"{source}_plan_dir"]:
            check_plan_folder(APP_FOLDER / plan_folder.strip(), source)
        new_settings = settings_text(
            settings
            | {
                "source": source,
                "billing_project": billing_project.strip(),
                "table": table.strip(),
                "database": database.strip(),
                f"{source}_plan_dir": plan_folder.strip(),
                f"{source}_start_date": start.strftime("%Y%m%d"),
                f"{source}_end_date": end.strftime("%Y%m%d"),
                "min_records_per_day": int(min_records),
                "last_complete_days_ago": int(days_ago),
                "min_coverage": min_coverage,
                "max_drop": max_drop,
                "shift_window_days": int(shift_window_days),
                "alpha": alpha,
                "low_day_ratio": low_day_ratio,
                "low_day_min_events": int(low_day_min_events),
                "repeated_count_share": repeated_count_share,
            }
        )
        # Checked as every page would read it, e.g. dates that end after the last fully listed day.
        check_settings_text(new_settings)
        # Saving the same settings again changes nothing, so the last run and its paid drafts are kept.
        changed = not holds(SETTINGS_PATH, new_settings)
        if changed:
            save_unless_running(SETTINGS_PATH, new_settings)
    except (ValueError, OSError) as error:
        st.error(str(error), icon=":material/error:")
        st.stop()
    if changed:
        # Only a change to what the run read (its data, plan folder, dates or thresholds) makes it stale; others, like
        # the billing project or the last fully listed day, keep it and its paid drafts.
        before = st.session_state.get("run_id")
        last_run.restore()
        if "results" in st.session_state and st.session_state.get("run_id") == before:
            st.success("Settings saved. The last run still matches them, so it and its drafts are kept.")
        elif "results" in st.session_state:
            # Restore loaded the saved run made with these settings, e.g. after changing a setting and back.
            st.success("Settings saved. The last run made with them is back, with its drafts.")
        elif reason := last_run.out_of_reach("run the audit on the Results page"):
            st.warning(f"Settings saved. {reason}", icon=":material/warning:")
        else:
            st.success("Settings saved. Run the audit again on the Results page.")
    else:
        kept = " The last run is kept." if "results" in st.session_state else ""
        st.success(f"No changes to save.{kept}")


st.subheader("Tracking plan")
# The plan of the source picked above, so its files can be replaced before switching source is saved.
st.caption(f"The {SOURCES[source]} plan, in {plan_dir(source)}.")
plan_files = {
    "Events": "events.csv",
    "Fields": "event_fields.csv",
    "Dependencies": "event_dependencies.csv",
    "Holidays": "calendar.csv",
}
# Keyed, so the tab picked stays open when the page reruns after a file is replaced.
tabs = st.tabs(list(plan_files), key="plan_tab", on_change="rerun")
for tab, file_name in zip(tabs, plan_files.values(), strict=True):
    with tab:
        path = plan_dir(source) / file_name
        # Each source has its own upload boxes, so a file uploaded for one source's plan never shows under the other's.
        # A replaced file starts a new box (round), so the used file doesn't stay in it, offering to replace again.
        box = f"{source}_{file_name}"
        round_number = st.session_state.get(f"upload_round_{box}", 0)
        upload = (
            None if DEMO else st.file_uploader(f"Replace {file_name}", type="csv", key=f"upload_{box}_{round_number}")
        )
        # What the last replacement did, kept over the rerun that emptied the box.
        if notice := st.session_state.pop(f"upload_notice_{box}", None):
            kind, message = notice
            if kind == "warning":
                st.warning(message, icon=":material/warning:")
            else:
                st.success(message, icon=":material/check_circle:")
        if upload is not None:
            problem = None
            # The file checks the audit runs when it reads the file, so a file the audit can't use is never saved.
            try:
                uploaded = read_plan_csv(upload, file_name)
                PLAN_CHECKS[file_name](uploaded)
                # Checked against the source picked above, even before it is saved, so switching source and
                # replacing the plan can be done in either order. The run checks it again against the saved source.
                other = next(SOURCES[key] for key in SOURCES if key != source)
                check_source_fit(
                    uploaded,
                    file_name,
                    source,
                    f"Upload a {file_name} made for {SOURCES[source]}, or pick {other} above.",
                )
            except ValueError as error:
                problem = str(error)
            conflict = None if problem else folder_conflict(path.parent, file_name, uploaded)
            if problem:
                st.error(problem, icon=":material/error:")
            elif conflict:
                st.warning(
                    f"{conflict} This file can still be used, but the audit stops on this until the other file "
                    "is replaced to match.",
                    icon=":material/warning:",
                )
            if not problem and st.button(
                f"Use the uploaded {file_name}", type="primary", key=f"use_{box}_{round_number}", disabled=running
            ):
                content = upload.getvalue()
                unchanged = holds(path, content)
                try:
                    if not unchanged:
                        save_unless_running(path, content)
                except OSError as error:
                    st.error(str(error), icon=":material/error:")
                else:
                    notice = replaced_notice(file_name, path, uploaded, source, settings["source"], unchanged, conflict)
                    st.session_state[f"upload_notice_{box}"] = notice
                    st.session_state[f"upload_round_{box}"] = round_number + 1
                    st.rerun()
        if path.exists():
            try:
                saved_plan = read_plan_csv(path, file_name)
            except (ValueError, OSError) as error:
                st.error(str(error), icon=":material/error:")
            else:
                st.dataframe(saved_plan, hide_index=True, alt=f"Tracking plan file {file_name}")
        else:
            st.info(f"No {file_name} yet.")
