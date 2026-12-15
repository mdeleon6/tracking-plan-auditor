"""Show the results of every check."""

import contextlib

import pandas as pd
import streamlit as st

import last_run
from checks import check_saved_results, find_days_without_data, split_never_seen, unreadable_dates_message
from describe import group_consecutive_dates, plural
from run_checks import DEMO, load_snapshot, run_all_checks
from settings import SOURCES, check_last_complete_day, load_settings, run_settings

# The Event shown for days when no event arrived at all.
NO_EVENTS = "No events at all"
# What keeping the last run did, shown by the page that follows it: the one it ran in, or the one a click made then.
NOTICE = "audit_notice"


def load_results() -> dict:
    """Run every check on the current settings and plan, or load the saved run in the demo.

    Not cached: pressing Run audit always reads the data again, so edits to settings.toml,
    the plan files or the data itself are never hidden behind an older run.
    """
    if DEMO:
        return load_snapshot()
    return run_all_checks()


def checks_spinner() -> contextlib.AbstractContextManager:
    """Say the checks are running, in the source they read; the demo's saved run loads at once, so it says nothing."""
    if DEMO:
        return contextlib.nullcontext()
    return st.spinner(f"Running the checks in {SOURCES[load_settings()['source']]}...")


def keep(results: dict, inputs: str) -> str | None:
    """Keep a finished run (see last_run.remember), returning what to say about how it was kept, or None."""
    try:
        # Only the fingerprint taken before the run is the one it was made from: one taken after could include
        # edits made during it.
        last_run.remember(results, inputs)
    except last_run.RunNotKeptError as error:
        return f"This run isn't kept: {error}. Its results are shown below until your next click. Run the audit again."
    except last_run.RunNotConfirmedError as error:
        return (
            f"This run isn't saved yet: {error}. It stays on this page, and is saved once they can be checked and still "
            "match."
        )
    except OSError as error:
        return (
            f"This run couldn't be saved for next time: {error}. It stays on this page, and each click tries to save it "
            "again."
        )
    return None


def count(label: str, **options) -> st.column_config.NumberColumn:
    """A number column with thousands separators, e.g. 12,345, and no trailing .0 on whole numbers."""
    return st.column_config.NumberColumn(label, format="localized", **options)


def show_table(table: pd.DataFrame, empty: str, **options) -> None:
    """Show a check's table, or say what the check found when it found nothing, instead of an empty table."""
    if table.empty:
        st.success(empty, icon=":material/check_circle:")
    else:
        st.dataframe(table, hide_index=True, **options)


def with_dates(table: pd.DataFrame) -> pd.DataFrame:
    """Turn GA4's 20201101-style dates into real dates for display."""
    return table.assign(event_date=pd.to_datetime(table["event_date"], format="%Y%m%d"))


st.title("Results")
if DEMO:
    st.info("Demo: a saved run on Google's public GA4 sample, Nov 1, 2020 to Jan 31, 2021.", icon=":material/info:")


def run_audit() -> None:
    """Run every check and keep the run, saying what was and wasn't kept. The caller holds the inputs lock."""
    # The fingerprint is taken before the run, so edits made outside the app while it runs make it stale, not current.
    # A run whose inputs can't be read could never be kept, so its paid queries aren't run.
    if not DEMO:
        try:
            # Checked first, as the audit itself checks it first: dates ending on days still loading are refused before
            # BigQuery is asked anything, so they cost no query and no wait.
            check_last_complete_day(load_settings())
        except (ValueError, OSError) as error:
            st.error(str(error), icon=":material/error:")
            return
    try:
        inputs = last_run.read_inputs_fingerprint(fresh=True)
    except (ValueError, OSError) as error:
        st.error(
            f"The audit didn't start, as the settings, tracking plan files or data it reads couldn't be checked, so its "
            f"results couldn't be kept: {error}",
            icon=":material/error:",
        )
        return
    try:
        with checks_spinner():
            results = load_results()
            # Kept before the spinner closes: a click while the checks run stops this script at its next change to the
            # page, which the spinner closing is, and the paid results would be lost.
            st.session_state[NOTICE] = keep(results, inputs)
    except (ValueError, OSError) as error:
        # The last run that worked, and its paid drafts, are kept when it was made with the same settings, plan files
        # and data: a failed run (e.g. a network error) changes nothing. Otherwise the run no longer matches them; it is
        # put away, never lost, and comes back once they match.
        if st.session_state.get("inputs") != inputs:
            last_run.put_away()
        kept = " The results below are from the last run that worked." if "results" in st.session_state else ""
        st.error(f"{error}{kept}", icon=":material/error:")


def audit_with_inputs_locked() -> None:
    """Run the audit holding the inputs lock for the whole run, so Setup can't change the settings or plan files it
    reads; or say why it can't start."""
    with last_run.inputs_lock(wait=last_run.INPUTS_WAIT_SECONDS) as held:
        if held:
            run_audit()
        else:
            st.warning(
                "An audit is already running, or settings are being saved, in another tab. Run the audit once it "
                "finishes.",
                icon=":material/warning:",
            )


if st.button("Run audit", type="primary", icon=":material/play_arrow:"):
    if DEMO:
        run_audit()  # The demo's settings and plan are read-only, so nothing can change them during a run.
    else:
        audit_with_inputs_locked()
if notice := st.session_state.pop(NOTICE, None):
    st.warning(notice, icon=":material/warning:")

if "results" not in st.session_state:
    last_run.explain_no_run("run the audit", "to see results")
    st.stop()

results = st.session_state["results"]
if run_time := last_run.describe_run_time():
    st.caption(run_time)
try:
    check_saved_results(results)
    settings = run_settings(results)
except (ValueError, OSError) as error:
    st.error(str(error), icon=":material/error:")
    st.stop()
# Runs saved before these were counted have none to show.
if unreadable := results.get("unreadable_dates"):
    st.warning(unreadable_dates_message(unreadable), icon=":material/event_busy:")
with st.container(horizontal=True):
    st.metric("Field gaps", f"{len(results['field_gaps']):,}", border=True)
    # Days, not rows: one day can have several events low, or several fields with the wrong type.
    st.metric("Type mismatch days", f"{results['type_mismatches']['event_date'].nunique():,}", border=True)
    st.metric("Low days", f"{results['low_days']['event_date'].nunique():,}", border=True)
    st.metric("Planned events never received", f"{len(results['events']['missing_in_data']):,}", border=True)

events, fields, coverage, volume, types, rules = st.tabs(["Events", "Fields", "Coverage", "Volume", "Types", "Rules"])
with events:
    groups = [
        ("Planned but never received", "missing_in_data"),
        ("Sent but not in the plan", "not_in_plan"),
        ("Deprecated but still sent", "deprecated_still_firing"),
    ]
    with st.container(horizontal=True):
        for title, key in groups:
            with st.container(border=True):
                st.subheader(title)
                names = sorted(results["events"][key])
                st.markdown("\n".join(f"- `{name}`" for name in names) or "None")
with fields:
    min_coverage = f"{settings['min_coverage'] * 100:g}"
    st.subheader(f"Required fields below {min_coverage}%")
    gaps = results["field_gaps"]
    never_seen, no_products = split_never_seen(gaps)
    listed = gaps.assign(never_seen=never_seen)
    # Only product (items) fields can have no products to measure, so data without them gets no such column.
    if (gaps["location"] == "items").any():
        listed = listed.assign(no_products=no_products)
    show_table(
        listed,
        f"Every required field of the events received reached {min_coverage}% coverage.",
        alt=f"Required fields below {min_coverage}% coverage",
        column_config={
            "event_name": "Event",
            "field_name": "Field",
            "location": "Location",
            "measured_per": "Measured per",
            "coverage_rate": st.column_config.ProgressColumn("Coverage", format="percent", min_value=0, max_value=1),
            "never_seen": st.column_config.CheckboxColumn("Never seen"),
            "no_products": st.column_config.CheckboxColumn("No products"),
        },
    )
    st.subheader("Fields missing on the same records")
    pairs = results["co_missing"]
    shared = pairs[pairs["missing_both"] > 0]
    if not shared.empty:
        st.caption(
            f"Every pair listed went missing on the same records far more often than chance allows (a hypergeometric "
            f"test at the {settings['alpha']:g} level, corrected for the number of pairs checked). Times expected shows "
            "how far: missing both, divided by the number expected by chance."
        )
    show_table(
        # Rounded here, as a format like %.1f would drop the thousands separator. Strongest links first; the chance
        # itself isn't shown, as every listed pair already passed the test and most are too small to show.
        shared.assign(expected=shared["expected"].round(1), times=shared["missing_both"] / shared["expected"])
        .sort_values("times", ascending=False)
        .drop(columns="chance"),
        "No two required fields went missing on the same records more often than chance allows.",
        alt="Pairs of required fields missing on the same records",
        column_config={
            "event_name": "Event",
            "field_a": "Field A",
            "field_b": "Field B",
            "missing_a": count("Missing A"),
            "missing_b": count("Missing B"),
            "missing_both": count("Missing both"),
            "total": count(
                "Records checked", help="Pairs with a products field are counted only on records with products."
            ),
            "expected": count("Expected by chance"),
            "times": st.column_config.NumberColumn(
                "Times expected",
                format="%.1f\u00d7",
                help="Missing both, divided by the number expected if the two fields went missing independently.",
            ),
        },
    )
with coverage:
    percent = {"format": "percent"}
    st.subheader("Days far below the field's usual coverage")
    show_table(
        with_dates(results["coverage_drops"]),
        "No day fell far below a field's usual coverage.",
        alt="Days far below the field's usual coverage",
        column_order=["event_date", "event_name", "field_name", "present", "total", "coverage", "typical"],
        column_config={
            "event_date": st.column_config.DateColumn("Date", format="MMM D, YYYY"),
            "event_name": "Event",
            "field_name": "Field",
            "present": count("Sent"),
            "total": count("Events"),
            "coverage": st.column_config.NumberColumn("Coverage", **percent),
            "typical": st.column_config.NumberColumn("Usual coverage", **percent),
        },
    )
    window = plural(settings["shift_window_days"], "day")
    st.subheader(f"Days far below the previous {window} with data")
    show_table(
        with_dates(results["coverage_shifts"]),
        f"No day fell far below a field's coverage in the previous {window} with data.",
        alt=f"Days far below the previous {window} with data",
        column_order=["event_date", "event_name", "field_name", "present", "total", "before", "coverage", "after"],
        column_config={
            "event_date": st.column_config.DateColumn("Date", format="MMM D, YYYY"),
            "event_name": "Event",
            "field_name": "Field",
            "present": count("Sent"),
            "total": count("Events"),
            "before": st.column_config.NumberColumn(f"Previous {window} with data", **percent),
            "coverage": st.column_config.NumberColumn("Coverage", **percent),
            "after": st.column_config.NumberColumn("Next day with data", **percent),
        },
    )
with volume:
    st.subheader("Days with no data")
    # One row per stretch of consecutive days, as in the tickets, so a long list scrolls down instead of being cut off.
    # Days no event arrived come first, once for all events; each event's rows are the days other events arrived.
    no_data = find_days_without_data(results["daily_event_counts"], settings["start_date"], settings["end_date"])
    days_by_event = [(NO_EVENTS, no_data)] + [
        (event, days - no_data) for event, days in sorted(results["missing_days"].items())
    ]
    missing = pd.DataFrame(
        [
            (event, start, end, (end - start).days + 1)
            for event, days in days_by_event
            if days
            for start, end in group_consecutive_dates(days)
        ],
        columns=["Event", "From", "To", "Days"],
    )
    show_table(
        missing,
        "No event had days with no data, leaving out events the tracking plan marks as deprecated or planned.",
        alt="Stretches of days with no data, for all events or for each event",
        column_config={
            "From": st.column_config.DateColumn("From", format="MMM D, YYYY"),
            "To": st.column_config.DateColumn("To", format="MMM D, YYYY"),
            "Days": count("Days"),
        },
    )
    st.subheader("Days far below the usual count")
    show_table(
        with_dates(results["low_days"]),
        "No day fell far below an event's usual count for that weekday, leaving out events the tracking plan marks as deprecated or planned.",
        alt="Days far below the usual count",
        column_order=["event_date", "weekday", "event_name", "event_count", "typical", "ratio"],
        column_config={
            "event_date": st.column_config.DateColumn("Date", format="MMM D, YYYY"),
            "weekday": "Weekday",
            "event_name": "Event",
            "event_count": count("Count"),
            "typical": count(
                "Typical for weekday",
                help="The median count for that weekday: a whole number, or halfway between two days' counts.",
            ),
            "ratio": st.column_config.NumberColumn("Share of typical", format="percent"),
        },
    )
with types:
    st.subheader("Days with values of the wrong type")
    show_table(
        with_dates(results["type_mismatches"]),
        "Every value received arrived as the type the tracking plan sets.",
        alt="Days with values of the wrong type",
        column_order=[
            "event_date",
            "event_name",
            "field_name",
            "type",
            "wrong_type",
            "total",
            "text_values",
            "number_values",
            "empty_values",
        ],
        column_config={
            "event_date": st.column_config.DateColumn("Date", format="MMM D, YYYY"),
            "event_name": "Event",
            "field_name": "Field",
            "type": "Planned type",
            "wrong_type": count("Wrong type"),
            "total": count("Values"),
            "text_values": count("As text"),
            "number_values": count("As number"),
            "empty_values": count("Empty"),
        },
    )
with rules:
    st.subheader("Events that outnumber the event they require")
    show_table(
        with_dates(results["dependency_breaks"]),
        "No event outnumbered the event it requires.",
        alt="Events that outnumber the event they require",
        column_order=["event_date", "event_name", "event_count", "requires", "required_count", "reason"],
        column_config={
            "event_date": st.column_config.DateColumn("Date", format="MMM D, YYYY"),
            "event_name": "Event",
            "event_count": count("Count"),
            "requires": "Requires",
            "required_count": count("Required event count"),
            "reason": "Why",
        },
    )
    share = f"{settings['repeated_count_share'] * 100:g}"
    st.subheader(f"Events where at least {share}% of records carry the same product count")
    not_run = results.get("not_run", {})
    if "repeated_item_counts" in not_run:
        st.info(f"Not run on this data: {not_run['repeated_item_counts']}", icon=":material/info:")
    else:
        show_table(
            results["repeated_item_counts"],
            f"No event had {share}% of its records carrying the same product count.",
            alt=f"Events where at least {share}% of records carry the same product count",
            column_order=["event_name", "items_in_event", "events", "total", "share", "max_items"],
            column_config={
                "event_name": "Event",
                "items_in_event": count("Products per record"),
                "events": count("Records"),
                "total": count("All records"),
                "share": st.column_config.NumberColumn("Share", format="percent"),
                "max_items": count("Most products seen"),
            },
        )
