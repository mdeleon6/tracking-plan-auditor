"""Draft tickets with Claude from the problem descriptions, and check the numbers in each draft."""

import re
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import anthropic
import pandas as pd

import plan
from checks import check_saved_results, split_low_days
from describe import (
    describe_coverage_dips,
    describe_dependency_breaks,
    describe_event_audit,
    describe_field_gaps,
    describe_low_days_by_event,
    describe_low_days_together,
    describe_missing_days,
    describe_repeated_item_counts,
    describe_type_mismatches,
    format_stretch,
)
from plan import load_event_severities, load_event_uses, load_field_uses, load_holidays
from run_checks import SNAPSHOT, load_snapshot, run_all_checks
from settings import APP_FOLDER, run_settings

SYSTEM_PROMPT = """
You write data quality tickets from the results of automated tracking checks. The checks have already run and detected the problem. You do not run anything and you cannot see the underlying data, so you only know what is in the input.

Write for someone outside the immediate team who has no background on this problem. The ticket must make sense on its own.

Never state why a problem happened unless the input confirms the cause. If you mention a possible cause, label it as possible and unconfirmed. Problems that appear together do not prove a shared cause.

Only call a date a holiday if the check results name a holiday next to it. A holiday is context, not a cause: mention it only as a possible, unconfirmed explanation, and say where it is observed. Do not use your own knowledge of holidays, seasons or weekdays to describe or explain a date.

A check result only shows what was received. No rows on a day does not prove whether the activity happened, so do not say a gap comes from missing data rather than real behavior. Rows on a day do not prove the data is complete, so do not use them to say that totals are correct or unaffected.

Only use numbers and dates exactly as they appear in the input. Do not calculate, convert or round any number. Do not work out any date either, such as the day before or after a date you were given, or the days between two dates. If a number or date you would want is missing, say it is missing. Never estimate.

Do not invent queries, code, file names, links or people.

Choose severity by what the problem breaks, and give your reason in the Impact section:
- High: key business numbers cannot be trusted, such as revenue, orders, units sold or conversion rates.
- Medium: a secondary total or one type of breakdown is affected, but no key business number depends on the missing data. A breakdown of a key number, such as conversion by product, is Medium when the overall number is not affected.
- Low: too small to change any decision, such as a few events on a single day, or reporting nobody acts on.
If the check results say "Severity set by the tracking plan", use that severity exactly. If you think it should be different, keep the plan's severity and add a next step asking the plan owner to review the rating.
In the header, write the severity as "**Severity:** High", "**Severity:** Medium" or "**Severity:** Low", with nothing after it on that line. Give the reason in the Impact section, not in the header.

You will be given an example ticket inside <example_ticket> tags. Copy its sections, order and tone only. Never reuse its events, dates, numbers or references to past experience. Leave "Found by" and "Date found" blank for a person to fill in. Do not carry over any possible cause, impact, next step or acceptance criterion from the example. Do not reuse the example's wording or the questions it asks.

In the ticket, call the information you were given "the check results". Never write "the input".
"""

OUTPUT_FOLDER = Path(__file__).parent / "ai_drafts"

# How many times a draft with numbers or dates not in the check results, or no readable severity, is sent back to
# Claude to correct. Each is another paid call, made only for a flagged draft.
MAX_REVISIONS = 2


def reply_text(response) -> str:
    """Return the ticket text of Claude's reply, or raise a clear error when there is no full ticket."""
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to write this ticket.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The ticket was cut off before it was finished, so it was not saved. Try drafting it again.")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise RuntimeError("Claude returned no ticket text. Try drafting it again.")
    return text


def draft_ticket(problem: str) -> str:
    """Ask Claude to draft a ticket for one detected problem.

    A draft that fails the checks (see draft_issues) is sent back with what is wrong, up to MAX_REVISIONS times.
    The last finished draft is returned either way, also when a correction fails (an API error, a cut-off reply):
    one still flagged keeps its flags on the Tickets page, and the calls already paid for aren't wasted.
    """
    client = anthropic.Anthropic()
    example_path = Path(__file__).parent / "findings" / "003-purchase-missing-shipping-tier.md"
    example = example_path.read_text(encoding="utf-8")
    user_message = (
        f"<example_ticket>\n{example}\n</example_ticket>\n\n<detected_problem>\n{problem}\n</detected_problem>"
    )
    messages = [{"role": "user", "content": user_message}]

    draft = None
    for _ in range(MAX_REVISIONS + 1):
        try:
            response = client.beta.messages.create(
                model="claude-opus-5-5",
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "medium"},
                system=SYSTEM_PROMPT,
                messages=messages,
            )
            text = reply_text(response)
        except (RuntimeError, anthropic.AnthropicError):
            if draft is None:
                raise
            return draft
        draft = text
        issues = draft_issues(draft, problem)
        if not issues:
            return draft
        correction = "Revise the ticket. " + " ".join(issues) + " Return the whole corrected ticket and nothing else."
        messages += [{"role": "assistant", "content": draft}, {"role": "user", "content": correction}]
    return draft


def find_unsupported_numbers(ticket: str, problem: str) -> set[str]:
    """Return numbers in the ticket that do not appear in the problem text."""
    pattern = r"\d+(?:\.\d+)?"
    ticket = re.sub(r"(?<=\d),(?=\d{3})", "", ticket)
    ticket_numbers = set(re.findall(pattern, ticket))
    problem_numbers = set(re.findall(pattern, problem))
    return ticket_numbers - problem_numbers


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH = (
    r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)(?![a-z])"
)
# A date like Nov 1, Nov 1st, Nov 1, 2020, November 1 or Sept 1, with the end of a range like Nov 1-10 (hyphen or en
# dash).
DATE = re.compile(
    rf"\b{MONTH}\.? (\d{{1,2}})(?!\d)(?:st|nd|rd|th)?"
    rf"(?:\s?[-\u2013]\s?(\d{{1,2}})(?![\d:])(?:st|nd|rd|th)?)?(?:,? (\d{{4}})(?![\d/-]))?"
)
# A date written day first, like 3 Nov, 3 Nov 2020 or 3rd of November.
DAY_FIRST = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?{MONTH}\.?(?:,? (\d{{4}})(?![\d/-]))?")
# A date in numbers with its year: 2020-11-03, or 11/03/2020, which can be month or day first.
ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def month_day(month: int, day: int) -> str | None:
    """Return the month's 3-letter name, or None when month and day can't be a date's."""
    return MONTHS[month - 1] if 1 <= month <= 12 and 1 <= day <= 31 else None


def find_dates(text: str) -> set[tuple[str, int, str | None]]:
    """Return the dates in text as (month, day, year) with the month shortened to 3 letters, and year None if not given.

    A range like Nov 1-10 gives both ends. Dates written with slashes are left to find_unsupported_dates, as they can
    be read either way round.
    """
    dates = set()
    for month, day, range_end, year in DATE.findall(text):
        for each in (day, range_end):
            if each:
                dates.add((month[:3], int(each), year or None))
    for day, month, year in DAY_FIRST.findall(text):
        dates.add((month[:3], int(day), year or None))
    for year, month, day in ISO_DATE.findall(text):
        if name := month_day(int(month), int(day)):
            dates.add((name, int(day), year))
    return dates


def find_unsupported_dates(ticket: str, problem: str) -> set[str]:
    """Return the dates in the ticket that are not in the problem text, like Dec 8 or Dec 8, 2020.

    A date written without its year counts if the problem has that month and day in any year.
    """
    given = find_dates(problem)
    days = {(month, day) for month, day, _ in given}
    unsupported = set()
    for first, second, year in SLASH_DATE.findall(ticket):
        readings = {(month_day(int(a), int(b)), int(b), year) for a, b in ((first, second), (second, first))}
        if not readings & given:
            unsupported.add(f"{first}/{second}/{year}")
    for month, day, year in find_dates(ticket):
        if (month, day, year) not in given and not (year is None and (month, day) in days):
            unsupported.add(f"{month} {day}, {year}" if year else f"{month} {day}")
    return unsupported


def find_severity(ticket: str) -> str | None:
    """Return the severity from the ticket header, or None if it is not High, Medium or Low."""
    match = re.search(r"\*\*Severity:\*\* (High|Medium|Low)\s*$", ticket, re.MULTILINE)
    return match.group(1) if match else None


def draft_issues(ticket: str, problem: str) -> list[str]:
    """Say what in a draft fails the checks, as instructions to Claude for correcting it, or nothing if it passes."""
    issues = []
    if numbers := find_unsupported_numbers(ticket, problem):
        issues.append(
            f"These numbers are not in the check results: {', '.join(sorted(numbers))}. Remove each one, or use a "
            "number exactly as the check results give it. If a number you need is missing, say it is missing."
        )
    if dates := find_unsupported_dates(ticket, problem):
        issues.append(
            f"These dates are not in the check results: {'; '.join(sorted(dates))}. Use only dates exactly as the "
            "check results give them, and do not work out a date. If a date you need is missing, say it is missing."
        )
    if not find_severity(ticket):
        issues.append(
            'The header has no severity the checks can read. Write it as "**Severity:** High", "**Severity:** Medium" '
            'or "**Severity:** Low", with nothing after it on that line, and give the reason in the Impact section.'
        )
    return issues


def save_drafts(
    problems: list[str],
    prefix: str,
    skip: Callable[[str], bool] = lambda problem: False,
    folder: Path = OUTPUT_FOLDER,
) -> None:
    """Draft a ticket for each problem, save it in folder, and print its severity and any numbers or dates not in the
    check results."""
    folder.mkdir(exist_ok=True)
    for number, problem in enumerate(problems, start=1):
        if skip(problem):
            continue
        ticket = draft_ticket(problem)
        (folder / f"{prefix}{number}.md").write_text(ticket, encoding="utf-8")
        severity = find_severity(ticket) or "SEVERITY MISSING"
        print(
            f"{prefix}{number}",
            severity,
            find_unsupported_numbers(ticket, problem) or "",
            find_unsupported_dates(ticket, problem) or "",
        )


def data_period(settings: dict) -> str:
    """Write the period set in settings.toml, like Nov 1, 2020 to Jan 31, 2021."""
    start = pd.to_datetime(settings["start_date"], format="%Y%m%d")
    end = pd.to_datetime(settings["end_date"], format="%Y%m%d")
    return format_stretch(start, end)


def with_event_records(co_missing: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    """Add each event's record count over the whole period, for comparing with the records each pair was counted on."""
    records = daily.astype({"event_count": int}).groupby("event_name")["event_count"].sum()
    return co_missing.assign(event_records=co_missing["event_name"].map(records))


def describe_all(results: dict) -> dict[str, list[str]]:
    """Turn every check's results into problem descriptions, grouped by check, using the settings the checks ran with."""
    check_saved_results(results)
    settings = run_settings(results)
    severities = load_event_severities()
    event_uses = load_event_uses()
    field_uses = load_field_uses()
    holidays = load_holidays()
    period = data_period(settings)
    min_ratio = settings["low_day_ratio"]
    together, separate = split_low_days(results["low_days"], min_events=settings["low_day_min_events"])
    co_missing = with_event_records(results["co_missing"], results["daily_event_counts"])
    return {
        "events": describe_event_audit(results["events"], severities, event_uses, period),
        "field_gaps": describe_field_gaps(
            results["field_gaps"],
            field_uses,
            co_missing,
            results["coverage_drops"],
            results["coverage_shifts"],
            period,
            min_coverage=settings["min_coverage"],
            max_drop=settings["max_drop"],
            window=settings["shift_window_days"],
        ),
        "type_mismatches": describe_type_mismatches(
            results["type_mismatches"], field_uses, settings["start_date"], settings["end_date"]
        ),
        "missing_days": describe_missing_days(
            results["missing_days"],
            results["daily_event_counts"],
            severities,
            event_uses,
            settings["start_date"],
            settings["end_date"],
        ),
        "low_days": (
            describe_low_days_together(
                together,
                severities,
                holidays,
                event_uses,
                period,
                min_events=settings["low_day_min_events"],
                min_ratio=min_ratio,
            )
            + describe_low_days_by_event(
                separate,
                together,
                results["missing_days"],
                severities,
                holidays,
                event_uses,
                period,
                min_ratio=min_ratio,
            )
        ),
        "dependency_breaks": describe_dependency_breaks(results["dependency_breaks"], event_uses, period),
        "coverage_dips": describe_coverage_dips(
            results["field_gaps"],
            field_uses,
            co_missing,
            results["coverage_drops"],
            results["coverage_shifts"],
            period,
            min_coverage=settings["min_coverage"],
            max_drop=settings["max_drop"],
            window=settings["shift_window_days"],
        ),
        "repeated_item_counts": describe_repeated_item_counts(
            results["repeated_item_counts"],
            event_uses,
            results["item_count_events_checked"],
            period,
            min_share=settings["repeated_count_share"],
        ),
    }


PREFIXES = {
    "events": "draft_events_",
    "field_gaps": "draft_",
    "coverage_dips": "draft_coverage_dip_",
    "type_mismatches": "draft_type_",
    "missing_days": "draft_missing_days_",
    "low_days": "draft_low_days_",
    "dependency_breaks": "draft_dependency_",
    "repeated_item_counts": "draft_item_count_",
}


def is_example_ticket(problem: str) -> bool:
    """Skip the shipping_tier problem, because finding 003 is the example ticket for it."""
    return "- shipping_tier (" in problem


def replace_drafts(new_folder: Path) -> None:
    """Put the drafts in new_folder in place of the old drafts, keeping the old drafts if anything fails.

    The new drafts are copied next to the drafts folder, then the two folders are swapped by renaming,
    so the drafts folder never holds a mix of old and new drafts. If the swap fails, the old folder is put back.
    """
    staging = OUTPUT_FOLDER.with_name(OUTPUT_FOLDER.name + ".new")
    backup = OUTPUT_FOLDER.with_name(OUTPUT_FOLDER.name + ".old")
    # A run stopped mid-swap leaves the old drafts in backup: put them back before anything else.
    if backup.exists() and not OUTPUT_FOLDER.exists():
        backup.rename(OUTPUT_FOLDER)
    shutil.rmtree(staging, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)
    try:
        shutil.copytree(new_folder, staging)
        if OUTPUT_FOLDER.exists():
            OUTPUT_FOLDER.rename(backup)
        try:
            staging.rename(OUTPUT_FOLDER)
        except OSError:
            if backup.exists():
                backup.rename(OUTPUT_FOLDER)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    shutil.rmtree(backup, ignore_errors=True)


def saved_run() -> dict:
    """Load the saved demo run, and read the tracking plan it was checked against rather than the one in Setup."""
    try:
        results = load_snapshot()
    except FileNotFoundError:
        raise FileNotFoundError(
            f"There is no saved run at {SNAPSHOT}. Save one with python run_checks.py --snapshot."
        ) from None
    plan.PLAN_DIR = APP_FOLDER / run_settings(results)["plan_dir"]
    return results


def draft_all_tickets(saved: bool = False) -> None:
    """Draft a ticket for every problem found, replacing the old drafts.

    Runs every check once, or with saved, uses the saved demo run, so the drafts match what the demo shows.
    New drafts are written to a temporary folder first, so if the checks or any draft fail,
    the old drafts stay as they were.
    """
    problems_by_check = describe_all(saved_run() if saved else run_all_checks())
    with tempfile.TemporaryDirectory() as temporary:
        new_folder = Path(temporary)
        for check, problems in problems_by_check.items():
            skip = is_example_ticket if check == "field_gaps" else (lambda problem: False)
            save_drafts(problems, PREFIXES[check], skip=skip, folder=new_folder)
        replace_drafts(new_folder)


if __name__ == "__main__":
    draft_all_tickets(saved="--saved" in sys.argv)
