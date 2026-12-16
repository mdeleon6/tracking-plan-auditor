"""Review the ticket drafts Claude writes from the results."""

import os
import re

import anthropic
import streamlit as st

import last_run
from ai_tickets import (
    OUTPUT_FOLDER,
    PREFIXES,
    describe_all,
    draft_ticket,
    find_severity,
    find_unsupported_dates,
    find_unsupported_numbers,
)
from checks import unreadable_dates_message
from run_checks import DEMO

LABELS = {
    "events": "Events",
    "field_gaps": "Field gaps",
    "coverage_dips": "Coverage dips",
    "type_mismatches": "Types",
    "missing_days": "Missing days",
    "low_days": "Low days",
    "dependency_breaks": "Dependencies",
    "repeated_item_counts": "Product counts",
}


def tidy(ticket: str) -> str:
    """Shrink the ticket's headings to fit in an expander and keep the header lines on separate lines."""
    ticket = re.sub(r"^## ", "#### ", ticket, flags=re.MULTILINE)
    ticket = re.sub(r"^# ", "### ", ticket, flags=re.MULTILINE)
    return ticket.replace("\n**", "  \n**")


st.title("Tickets")
if "results" not in st.session_state:
    last_run.explain_no_run("run the audit on the Results page", "to draft tickets")
    st.stop()
if run_time := last_run.describe_run_time():
    st.caption(run_time)

try:
    problems = describe_all(st.session_state["results"])
except (ValueError, OSError) as error:
    st.error(str(error), icon=":material/error:")
    st.stop()
# Runs saved before these were counted have none to show.
if unreadable := st.session_state["results"].get("unreadable_dates"):
    st.warning(unreadable_dates_message(unreadable), icon=":material/event_busy:")
check = st.segmented_control("Check", list(LABELS), format_func=LABELS.get, default="events", required=True)
not_run = st.session_state["results"].get("not_run", {})
if check in not_run:
    st.info(f"Not run on this data: {not_run[check]}", icon=":material/info:")
else:
    found = len(problems[check])
    st.caption(f"{found} {'problem' if found == 1 else 'problems'} found by this check.")
drafts = st.session_state.setdefault("drafts", {})
for number, problem in enumerate(problems[check], start=1):
    # Widgets and file names go by position; the draft itself by its problem's text (see last_run.draft_key).
    key = f"{check}_{number}"
    draft = last_run.draft_key(check, problem)
    with st.expander(f"Problem {number}"):
        st.code(problem, language=None, wrap_lines=True)
        if DEMO:
            saved = OUTPUT_FOLDER / f"{PREFIXES[check]}{number}.md"
            if saved.exists():
                drafts[draft] = saved.read_text(encoding="utf-8")
            else:
                st.caption("No saved draft for this problem in the demo.")
        elif not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            st.info(
                "Set the ANTHROPIC_API_KEY environment variable to draft tickets with Claude.", icon=":material/key:"
            )
        elif st.button("Draft ticket", key=f"draft_{key}", icon=":material/edit_note:"):
            # Taken before Claude is asked, so a click while it writes can't lose the paid draft (see hold_run).
            run = last_run.hold_run()
            with st.spinner("Claude is drafting the ticket, then correcting any numbers or dates it can't support..."):
                try:
                    last_run.add_draft(draft, draft_ticket(problem), run)
                except (RuntimeError, OSError, anthropic.AnthropicError) as error:
                    st.error(f"No ticket drafted: {error}", icon=":material/error:")
                else:
                    # A draft that isn't kept is still shown below, with its Download button: each warning points
                    # there, since a refresh would lose it.
                    try:
                        kept = last_run.save(run=run)
                    except OSError as error:
                        st.warning(
                            f"This draft couldn't be saved for next time: {error}. It stays on this page, and each "
                            "click tries to save it again. To be sure of keeping it, download it below.",
                            icon=":material/warning:",
                        )
                    else:
                        if not kept and st.session_state.get(last_run.UNCONFIRMED):
                            st.info(
                                "This draft is saved with the run, once the settings, tracking plan files and data can "
                                "be checked and still match. Download it below to keep a copy now.",
                                icon=":material/info:",
                            )
                        elif not kept:
                            st.warning(
                                "This draft wasn't kept for next time, as this run isn't saved. Download it below "
                                "to keep it, and run the audit again to keep drafts for next time.",
                                icon=":material/warning:",
                            )
        if draft in drafts:
            ticket = drafts[draft]
            severity = find_severity(ticket)
            unsupported = find_unsupported_numbers(ticket, problem)
            unsupported_dates = find_unsupported_dates(ticket, problem)
            with st.container(horizontal=True):
                if severity:
                    st.badge(f"Severity: {severity}", icon=":material/flag:", color="blue")
                else:
                    st.badge("Severity missing", icon=":material/error:", color="red")
                if unsupported:
                    st.badge(
                        f"Check these numbers: {', '.join(sorted(unsupported))}",
                        icon=":material/warning:",
                        color="orange",
                    )
                if unsupported_dates:
                    st.badge(
                        f"Check these dates: {'; '.join(sorted(unsupported_dates))}",
                        icon=":material/warning:",
                        color="orange",
                    )
                if not unsupported and not unsupported_dates:
                    st.badge("Every number and date is in the check results", icon=":material/check:", color="green")
            with st.container(border=True):
                st.markdown(tidy(ticket))
            st.download_button(
                "Download ticket",
                data=ticket,
                file_name=f"{key}.md",
                mime="text/markdown",
                icon=":material/download:",
                key=f"download_{key}",
            )
