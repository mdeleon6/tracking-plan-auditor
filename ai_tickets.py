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
    add_unreadable_dates,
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

Write every date exactly as the input writes dates: the 3-letter month, the day and the year. Never leave out the year, spell out the month, or write a date any other way. Write a stretch of days as its first and last dates in full, joined by "to", never as a range like a month followed by two days. Never put a bare number straight after a date, where it reads as the last day of a range: say what it counts, like "to 12 purchases" rather than "to 12".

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

    A draft that fails the checks (see draft_issues) is sent back with what is wrong, up to MAX_REVISIONS times, or
    until a correction comes back with exactly what the draft before it had flagged: sending the same correction again
    would pay for another call that most likely changes nothing. The first draft that passes is returned. When none
    does, or a correction fails (an API error, a cut-off reply), the finished draft with the fewest flags (see
    count_flags) is returned: it keeps its flags on the Tickets page, so it is never taken for a correct one, and the
    calls already paid for aren't wasted.
    """
    client = anthropic.Anthropic()
    example_path = Path(__file__).parent / "findings" / "003-purchase-missing-shipping-tier.md"
    example = example_path.read_text(encoding="utf-8")
    user_message = (
        f"<example_ticket>\n{example}\n</example_ticket>\n\n<detected_problem>\n{problem}\n</detected_problem>"
    )
    messages = [{"role": "user", "content": user_message}]

    best = None
    previous = None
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
            draft = reply_text(response)
        except (RuntimeError, anthropic.AnthropicError):
            if best is None:
                raise
            return best[1]
        flags = count_flags(draft, problem)
        if not flags:
            return draft
        # A correction can come back worse, so the draft with the fewest flags is kept; of equals, the latest.
        if best is None or flags <= best[0]:
            best = (flags, draft)
        # The issues name every flagged number and date, so the same issues mean the correction changed nothing.
        if (issues := draft_issues(draft, problem)) == previous:
            break
        previous = issues
        correction = "Revise the ticket. " + " ".join(issues) + " Return the whole corrected ticket and nothing else."
        messages += [{"role": "assistant", "content": draft}, {"role": "user", "content": correction}]
    return best[1]


def count_flags(ticket: str, problem: str) -> int:
    """Count what in a draft fails the checks: each number and date not in the check results, and a missing severity.
    0 means it passes."""
    numbers = find_unsupported_numbers(ticket, problem)
    dates = find_unsupported_dates(ticket, problem)
    return len(numbers) + len(dates) + (find_severity(ticket) is None)


def numbers_in(text: str) -> set[str]:
    """Return the numbers in the text, read the same with or without thousands separators (1,533 is 1533)."""
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text)))


def find_unsupported_numbers(ticket: str, problem: str) -> set[str]:
    """Return numbers in the ticket that do not appear in the problem text."""
    return numbers_in(ticket) - numbers_in(problem)


# A date as the check results write every date: a 3-letter month, the day and the year, like Nov 1, 2020.
FULL_DATE = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}, \d{4}(?!\d)")
# The end of a stretch written as a bare day after a full date, like Nov 1, 2020 to 22 or Nov 1, 2020-22. A number
# followed by a word or another number, like Nov 1, 2020 - 12 events, is a count, not a day; one followed by a percent
# sign, or a decimal point or comma and a digit, like Nov 1, 2020 to 57.0%, is a value, not a day either.
RANGE_TO = r"\s*(?:-|\u2013|\u2014|to|through|until|till)\s*"
NOT_A_DAY_AFTER = r"(?!\s*[A-Za-z0-9/%]|[.,]\d)"
BARE_END = re.compile(rf"{RANGE_TO}\d{{1,2}}(?!\d)(?:st|nd|rd|th)?{NOT_A_DAY_AFTER}")
MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)(?![a-z])"
)
# A date written any other way: without its year (Nov 1), with the month spelled out or the day first (November 1,
# 2020, 1 Nov, 1st of November), or in numbers (2020-11-01, 11/01/2020, or 20201101 as GA4 stores dates).
# A year that is the start of a date in numbers (2020-11-03) isn't the year of the words before it, so it is left for
# that date to be read whole.
YEAR = r"\d{4}(?!\d|[-/]\d)"
DAY = r"\d{1,2}(?!\d)(?:st|nd|rd|th)?"
# A stretch of days in one month is read whole, like Nov 1-22, 2020 or 1-22 Nov: the date flagged is the one written.
# As in BARE_END, a number after the dash followed by a word or a value's sign, like Dec 24 - 12 events or Dec 24 -
# 57.0%, is a count or a value, not a day.
OTHER_DATE = re.compile(
    rf"\b{MONTH}\.?\s*{DAY}(?:{RANGE_TO}{DAY}(?=,?\s*{YEAR}|{NOT_A_DAY_AFTER}))?(?:,?\s*{YEAR})?"
    rf"|\b(?:{DAY}{RANGE_TO})?{DAY}\s+(?:of\s+)?{MONTH}\.?(?:,?\s*{YEAR})?"
    r"|\b\d{4}-\d{1,2}-\d{1,2}\b"
    r"|\b\d{1,2}/\d{1,2}/\d{2,4}\b"
    r"|\b(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\b"
)


def other_dates(text: str) -> set[str]:
    """Return the dates in the text written any way but in full (see OTHER_DATE), each as written, on one line and
    without a full stop that ends the sentence."""
    # Full dates are hidden from OTHER_DATE, which would otherwise read their month and day as a date without a year.
    masked = FULL_DATE.sub(lambda match: "#" * len(match.group()), text)
    return {" ".join(match.group().split()).rstrip(".") for match in OTHER_DATE.finditer(masked)}


def find_unsupported_dates(ticket: str, problem: str) -> set[str]:
    """Return the dates in the ticket, as it writes them, that aren't written in full as the check results write every
    date (Nov 1, 2020), or aren't in the check results.

    Holding Claude to the one way the check results write dates keeps the check simple and strict: a date written any
    other way can't be misread, as it is flagged whatever it says. Text the check results hold word for word always
    passes, though: e.g. a holiday's name from the tracking plan, like Independence Day (4th of July), is copied, not
    worked out.
    """
    given = set(FULL_DATE.findall(problem))
    unsupported = set()
    for match in FULL_DATE.finditer(ticket):
        if match.group() not in given:
            unsupported.add(match.group())
        if bare_end := BARE_END.match(ticket, match.end()):
            stretch = ticket[match.start() : bare_end.end()]
            if stretch not in problem:
                unsupported.add(stretch)
    unsupported.update(other_dates(ticket) - other_dates(problem))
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
            f"These dates are not in the check results, or not written as they write dates: {'; '.join(sorted(dates))}. "
            "Use only dates the check results give, each written in full exactly as they write it, with the 3-letter "
            'month, the day and the year, and a stretch of days as its first and last dates joined by "to". Do not '
            "work out a date. If a date you need is missing, say it is missing. Follow a number written straight after a "
            "date with what it counts, so it can't be read as the last day of a range."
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
    problems = {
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
            results["type_mismatches"],
            field_uses,
            settings["start_date"],
            settings["end_date"],
            location="column" if settings.get("source") == "duckdb" else "event_params",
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
    # Runs saved before these were counted have none to add.
    unreadable = results.get("unreadable_dates", {})
    return {check: [add_unreadable_dates(text, unreadable) for text in texts] for check, texts in problems.items()}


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
