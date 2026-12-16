"""Turn check results into problem descriptions: the text Claude writes tickets from."""

import re
from collections.abc import Callable

import numpy as np
import pandas as pd

from checks import find_days_without_data, period_days, split_never_seen


def plural(count: int, noun: str) -> str:
    """Write a count with its noun, singular for 1: 1 day, 2 days."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def round_clearly(value: float, misleads: Callable[[float], bool]) -> float:
    """Round to 1 decimal, or to as many as it takes until what is shown doesn't mislead, up to 6."""
    for digits in range(1, 7):
        shown = round(value, digits)
        if not misleads(shown):
            break
    return shown


def percent(share: float, below: float | None = None) -> float:
    """Write a share as a percentage, rounded so it never reads as 0% or 100% when it isn't, nor, for a share flagged
    for being below a threshold, as reaching it: 98.96% stays 98.96% next to "below 99%", not 99.0%."""
    value = share * 100
    limit = None if below is None else round(below * 100, 6)
    return round_clearly(
        value, lambda shown: (shown in (0, 100) and shown != value) or (limit is not None and shown >= limit)
    )


def format_typical(count: float) -> str:
    """Write a median count in full, however large: a whole number, or halfway between two days' counts."""
    return f"{count:.1f}".removesuffix(".0")


def group_consecutive_dates(dates: set[str]) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Turn a set of YYYYMMDD dates into (first day, last day) stretches."""
    days = sorted(pd.to_datetime(list(dates), format="%Y%m%d"))
    stretches = []
    start = days[0]
    previous = days[0]

    for day in days[1:]:
        if (day - previous).days != 1:
            stretches.append((start, previous))
            start = day
        previous = day

    stretches.append((start, previous))
    return stretches


def format_day(day: pd.Timestamp) -> str:
    """Write a date like Nov 2, 2020."""
    return f"{day:%b} {day.day}, {day.year}"


def format_stretch(start: pd.Timestamp, end: pd.Timestamp) -> str:
    """Write a stretch of dates, or one date if it starts and ends on the same day."""
    if start == end:
        return format_day(start)
    return f"{format_day(start)} to {format_day(end)}"


def list_stretches(dates: set[str]) -> list[str]:
    """Write a set of YYYYMMDD dates as one line per stretch, or a single line saying none."""
    if not dates:
        return ["- none"]
    return [f"- {format_stretch(start, end)}" for start, end in group_consecutive_dates(dates)]


def format_day_with_holiday(event_date: str, holidays: dict[str, str]) -> str:
    """Format a YYYYMMDD date, adding the holiday name if the calendar has one."""
    day = pd.to_datetime(event_date, format="%Y%m%d")
    holiday = holidays.get(event_date)
    if holiday:
        return f"{format_day(day)} ({holiday})"
    return format_day(day)


def add_unreadable_dates(problem: str, unreadable: dict[str, int]) -> str:
    """Add to a problem description how many records of the events it names were left out, as their event_date can't be
    read, so a ticket never takes records with a bad date for records that never arrived."""
    every_event = "Event: all events" in problem
    left_out = [
        f"{event} {count}"
        for event, count in sorted(unreadable.items())
        if every_event or re.search(rf"(?<!\w){re.escape(event)}(?!\w)", problem)
    ]
    if not left_out:
        return problem
    return (
        f"{problem}\nRecords in the database left out of every count above, because their event_date can't be read as a "
        f"day: {', '.join(left_out)}. These records exist, but the check results do not say which days they belong to, "
        "or whether they fall in the data period. Without them, these events can look lower than they are, or missing."
    )


def describe_days_without_data(days: set[str], period: str, total_days: int) -> str:
    """Write the problem description for days when no event arrived at all."""
    lines = [
        "Check: days with no data at all. A day in the data period is flagged when no event at all has rows on it.",
        f"Data period: {period} ({plural(total_days, 'day')}).",
        "Event: all events",
        f"Days with no data for any event: {len(days)} of {total_days}.",
        (
            "This can mean tracking stopped, or the data for those days was never loaded, such as a missing daily "
            "table. The check results do not say which."
        ),
        "Dates with no data:",
    ]
    lines.extend(f"- {format_stretch(start, end)}" for start, end in group_consecutive_dates(days))
    return "\n".join(lines)


def describe_missing_days(
    missing: dict[str, set[str]],
    daily: pd.DataFrame,
    severities: dict[str, str],
    uses: dict[str, str],
    start_date: str,
    end_date: str,
) -> list[str]:
    """Write one problem description for days when no event arrived, then one per event that has days with no data
    while other events arrived."""
    no_data = find_days_without_data(daily, start_date, end_date)
    first, last = pd.to_datetime(start_date, format="%Y%m%d"), pd.to_datetime(end_date, format="%Y%m%d")
    period = format_stretch(first, last)
    total_days = (last - first).days + 1

    # Each event's own gaps: days no event arrived are described once, for all events.
    own = {event: gaps - no_data for event, gaps in missing.items() if gaps - no_data}
    # Counted from the data, as an event that isn't flagged may still have gaps (see events_not_expected).
    days_seen = daily.groupby("event_name")["event_date"].nunique()
    complete_events = sorted(days_seen.index[days_seen == daily["event_date"].nunique()])
    every_day = "every day of the period" if not no_data else "every day of the period that had any data"

    problems = [describe_days_without_data(no_data, period, total_days)] if no_data else []
    for event_name, gaps in own.items():
        severity = severities.get(event_name, "not rated").capitalize()
        event_rows = daily[daily["event_name"] == event_name]
        total_events = event_rows["event_count"].astype(int).sum()
        event_days = set(event_rows["event_date"]) & period_days(start_date, end_date)
        days_with_data = total_days - len(gaps) - len(no_data)
        stretches = group_consecutive_dates(gaps)
        lines = [
            (
                "Check: missing days. An event is flagged for any day in the data period when it has no rows, "
                "while other events arrived."
            ),
            f"Event: {event_name}",
            f"Severity set by the tracking plan: {severity}.",
            f"Used in, according to the tracking plan: {uses.get(event_name, 'not listed')}.",
            f"Data period: {period} ({plural(total_days, 'day')}).",
            f"Total events received on the {plural(days_with_data, 'day')} with data: {total_events}.",
            f"Days with no data for this event: {len(gaps)} of {total_days}.",
            "At least one other event was received on every one of these days.",
        ]
        if no_data:
            lines.append(
                f"No event at all arrived on {plural(len(no_data), 'other day')}, described in a separate problem, so "
                f"this event has no data on {len(gaps) + len(no_data)} of {total_days} days in all."
            )
        lines += [
            f"Events with data on {every_day}: {', '.join(complete_events) or 'none'}.",
            "Dates with data for this event:",
            *list_stretches(event_days),
            "Dates with no data:",
        ]
        for start, end in stretches:
            lines.append(f"- {format_stretch(start, end)}")
        for other_event, other_gaps in own.items():
            shared = gaps & other_gaps
            if other_event != event_name and shared:
                shared_stretches = group_consecutive_dates(shared)
                shared_dates = "; ".join(format_stretch(start, end) for start, end in shared_stretches)
                lines.append(
                    f"{other_event} also has no data on {len(shared)} of these days: {shared_dates}. "
                    f"Across the whole period, {other_event} has no data on {plural(len(other_gaps), 'day')} "
                    "when other events arrived."
                )
        problems.append("\n".join(lines))
    return problems


def describe_field_gaps(
    gaps: pd.DataFrame,
    uses: dict[tuple[str, str], str],
    co_missing: pd.DataFrame,
    drops: pd.DataFrame,
    shifts: pd.DataFrame | None = None,
    period: str | None = None,
    min_coverage: float = 0.99,
    max_drop: float = 0.10,
    window: int = 7,
) -> list[str]:
    """Group field gaps into problem descriptions, one per event and coverage rate."""
    problems = []
    for (event_name, rate), rows in gaps.groupby(["event_name", "coverage_rate"]):
        coverage = percent(rate, below=min_coverage)
        missing = round(100 - coverage, 6)  # From the coverage shown, so the two always add up to 100%.
        gap = percent(min_coverage - rate)
        lines = [
            f"Check: required field coverage. A field is flagged when coverage is below {min_coverage * 100:g}%.",
            f"Event: {event_name}",
            f"Share of events or products missing each field: {missing}%. Gap to threshold: {gap} percentage points.",
            f"Flagged fields, all with coverage {coverage}%:",
        ]
        if period is not None:
            lines.insert(1, f"Data period: {period}.")
        never_seen, no_products = split_never_seen(rows)
        for (_, row), never, empty in zip(rows.iterrows(), never_seen, no_products, strict=True):
            unit = row["measured_per"]
            used = uses.get((event_name, row["field_name"]), "not listed")
            note = ", never appeared in the data" if never else ", no products to measure" if empty else ""
            lines.append(
                f"- {row['field_name']} (location: {row['location']}, measured per {unit}; used in: {used}{note})"
            )
        if never_seen.any():
            lines.append(
                "A field that never appeared has no values at all in the data period. This can mean it is never sent, "
                "or that its name in the tracking plan does not match the name in the data, such as a typo or a renamed field."
            )
        if no_products.any():
            lines.append(
                f"No {event_name} record in the data period had any products, so its items fields had nothing to "
                "measure. The products list itself is missing from this event."
            )
        if ((rows["location"] == "items") & (rows["measured_per"] == "event")).any():
            lines.append(
                "The tracking plan expects these fields on one product per event, the product actually added, so an event counts as covered if at least one of its products has the field."
            )
        fields = set(rows["field_name"])
        lines.extend(describe_linked_pairs(co_missing, event_name, fields))
        lines.extend(describe_coverage_drops(drops, event_name, fields, max_drop=max_drop))
        if shifts is not None:
            lines.extend(describe_coverage_shifts(shifts, event_name, fields, window=window, max_drop=max_drop))
        problems.append("\n".join(lines))
    return problems


def describe_linked_pairs(co_missing: pd.DataFrame, event_name: str, fields: set[str]) -> list[str]:
    """Write a line for each flagged pair of the event's fields that went missing together on the same records.

    A pair with a products field is counted only on records with products. When that is fewer than all the event's
    records (event_records), the line says so, or its missing counts would not match the field's coverage elsewhere.
    Results saved before pairs carried their own total have no such note.
    """
    linked = co_missing[
        (co_missing["event_name"] == event_name)
        & (co_missing["missing_both"] > 0)
        & (co_missing["field_a"].isin(fields) | co_missing["field_b"].isin(fields))
    ]
    counted = {"total", "event_records"} <= set(linked.columns)
    lines = []
    for _, pair in linked.iterrows():
        fewer = counted and pair["total"] < pair["event_records"]
        counted_on = f" of the {plural(pair['total'], event_name + ' record')} with products" if fewer else ""
        lines.append(
            f"Records missing both {pair['field_a']} and {pair['field_b']}: {pair['missing_both']}{counted_on} "
            f"({pair['field_a']} missing on {pair['missing_a']}, {pair['field_b']} missing on {pair['missing_b']}; "
            f"about {round(pair['expected'])} expected if they went missing independently)."
        )
    return lines


def describe_coverage_dips(
    gaps: pd.DataFrame,
    uses: dict[tuple[str, str], str],
    co_missing: pd.DataFrame,
    drops: pd.DataFrame,
    shifts: pd.DataFrame,
    period: str,
    min_coverage: float = 0.99,
    max_drop: float = 0.10,
    window: int = 7,
) -> list[str]:
    """Write one problem description per event for required fields that meet the overall coverage threshold but dropped on some days.

    Fields that miss the threshold are described with their field gap instead, so nothing is reported twice.
    """
    gap_keys = set(zip(gaps["event_name"], gaps["field_name"], strict=True))
    flagged = pd.concat([drops[["event_name", "field_name"]], shifts[["event_name", "field_name"]]]).drop_duplicates()
    described = [key in gap_keys for key in zip(flagged["event_name"], flagged["field_name"], strict=True)]
    # An array, as pandas reads an empty list as choosing no columns, which failed whenever no coverage had dropped.
    flagged = flagged[~np.array(described, dtype=bool)]
    problems = []
    for event_name, rows in flagged.groupby("event_name"):
        fields = set(rows["field_name"])
        lines = [
            f"Check: daily field coverage. These required fields meet the {min_coverage * 100:g}% coverage threshold over the whole period, but their coverage fell on some days.",
            f"Data period: {period}.",
            f"Event: {event_name}",
            "Fields:",
        ]
        for field in sorted(fields):
            lines.append(f"- {field} (used in: {uses.get((event_name, field), 'not listed')})")
        lines.extend(describe_linked_pairs(co_missing, event_name, fields))
        lines.extend(describe_coverage_drops(drops, event_name, fields, max_drop=max_drop))
        lines.extend(describe_coverage_shifts(shifts, event_name, fields, window=window, max_drop=max_drop))
        problems.append("\n".join(lines))
    return problems


def describe_coverage_drops(
    drops: pd.DataFrame, event_name: str, fields: set[str], max_drop: float = 0.10
) -> list[str]:
    """Write lines listing the stretches of days when each field's coverage dropped."""
    rows = drops[(drops["event_name"] == event_name) & drops["field_name"].isin(fields)]
    if rows.empty:
        return []
    by_text = {}
    for field, days in rows.groupby("field_name"):
        dates = pd.to_datetime(days["event_date"], format="%Y%m%d")
        parts = []
        for start, end in group_consecutive_dates(set(days["event_date"])):
            stretch = days[(dates >= start) & (dates <= end)]
            present, total = int(stretch["present"].sum()), int(stretch["total"].sum())
            parts.append(f"{format_stretch(start, end)}: {present} of {total} ({percent(present / total)}%)")
        typical = percent(days["typical"].iloc[0])
        missing_on_days = int((days["total"] - days["present"]).sum())
        text = f"(typical daily coverage {typical}%, {missing_on_days} missing records on these days): " + "; ".join(
            parts
        )
        by_text.setdefault(text, []).append(field)
    lines = [
        (
            f"Days when coverage was more than {max_drop * 100:g} percentage points below the field's typical daily coverage, "
            "and the drop was too large to be chance at that day's volume (checked with a binomial test, corrected for the number of days and fields checked):"
        ),
    ]
    for text, names in by_text.items():
        lines.append(f"- {', '.join(names)} {text}")
    return lines


def describe_coverage_shifts(
    shifts: pd.DataFrame, event_name: str, fields: set[str], window: int = 7, max_drop: float = 0.10
) -> list[str]:
    """Write lines listing days when coverage fell well below the previous days combined."""
    rows = shifts[(shifts["event_name"] == event_name) & shifts["field_name"].isin(fields)]
    if rows.empty:
        return []
    lines = [
        (
            f"Days when coverage was more than {max_drop * 100:g} percentage points below the previous {plural(window, 'day')} with data combined, and too large to be chance at that day's volume (statistical test, corrected for the number of days checked). "
            "A flagged day can mark where a lasting change starts: once the lower level becomes normal, later days are not flagged."
        ),
    ]
    for _, row in rows.iterrows():
        day = format_day(pd.to_datetime(row["event_date"], format="%Y%m%d"))
        coverage = percent(row["coverage"])
        before = percent(row["before"])
        if pd.isna(row["after"]):
            after = "none in the data"
        elif row["after"] >= row["before"] - max_drop:
            after = f"{percent(row['after'])}%, back within {max_drop * 100:g} points of the previous {plural(window, 'day')} combined"
        else:
            after = f"{percent(row['after'])}%, still more than {max_drop * 100:g} points below the previous {plural(window, 'day')} combined"
        lines.append(
            f"- {row['field_name']} on {day}: {row['present']} of {row['total']} ({coverage}%), previous {plural(window, 'day')} combined {before}%, next day with data {after}"
        )
    return lines


def describe_type_mismatches(
    mismatches: pd.DataFrame,
    uses: dict[tuple[str, str], str],
    start_date: str,
    end_date: str,
    location: str = "event_params",
) -> list[str]:
    """Write one problem per event and field that arrived with a different type than the plan sets. location is where
    the source keeps the fields whose types are checked: event_params in GA4, columns in DuckDB.

    Lists the days with only the wrong type and the days with none, so the ticket never has to work them out.
    """
    first, last = pd.to_datetime(start_date, format="%Y%m%d"), pd.to_datetime(end_date, format="%Y%m%d")
    period = format_stretch(first, last)
    problems = []
    for (event_name, field), days in mismatches.groupby(["event_name", "field_name"]):
        planned = days["type"].iloc[0]
        received = "number" if planned == "string" else "string"
        lines = [
            "Check: field data type. A field is flagged when any value arrives as a different type than the tracking plan sets.",
            f"Data period: {period}.",
            f"Event: {event_name}",
            f"Field: {field} (location: {location}; used in: {uses.get((event_name, field), 'not listed')})",
            f"Type set by the tracking plan: {planned}. Some values arrived as: {received}.",
            "Days with values of the wrong type:",
        ]
        dates = pd.to_datetime(days["event_date"], format="%Y%m%d")
        for start, end in group_consecutive_dates(set(days["event_date"])):
            stretch = days[(dates >= start) & (dates <= end)]
            wrong, total = int(stretch["wrong_type"].sum()), int(stretch["total"].sum())
            lines.append(
                f"- {format_stretch(start, end)}: {wrong} of {plural(total, 'value')} ({percent(wrong / total)}%)"
            )
        # Values of the planned type, counted directly: total also holds values with no content, which are neither type.
        right_type = days["text_values"] if planned == "string" else days["number_values"]
        only_wrong = set(days.loc[right_type == 0, "event_date"])
        if only_wrong:
            lines.append(f"Days when no value arrived as {planned}:")
            lines.extend(list_stretches(only_wrong))
        mixed = days[right_type > 0]
        if not mixed.empty:
            lines.append("Days when both types arrived:")
            for _, day in mixed.iterrows():
                lines.append(
                    f"- {format_day(pd.to_datetime(day['event_date'], format='%Y%m%d'))}: {day['wrong_type']} of {day['total']} as {received}"
                )
        empty = int(days["empty_values"].sum())
        if empty > 0:
            lines.append(f"Values with no content on these days: {empty}.")
        lines.append(
            "Days in the period with no values of the wrong type (including any days the field had no values):"
        )
        lines.extend(list_stretches(period_days(start_date, end_date) - set(days["event_date"])))
        problems.append("\n".join(lines))
    return problems


def describe_dependency_breaks(breaks: pd.DataFrame, uses: dict[str, str], period: str) -> list[str]:
    """Write one problem description per event pair, listing the days the event fired more often than the event it requires."""
    problems = []
    for (event, required), days in breaks.groupby(["event_name", "requires"]):
        stretches = [format_stretch(start, end) for start, end in group_consecutive_dates(set(days["event_date"]))]
        event_total, required_total = int(days["event_count"].sum()), int(days["required_count"].sum())
        lines = [
            (
                "Check: event dependencies. A day is flagged when an event fires more often that day than the event it requires, "
                "by more than chance allows given how the two events compare over the whole period (binomial test, corrected for the number of days checked)."
            ),
            f"Data period: {period}. Every day with data in the period was checked; days not listed had no break.",
            f"Event: {event}",
            f"Requires: {required}, because {days['reason'].iloc[0]}.",
            f"Days flagged: {len(days)} ({'; '.join(stretches)}).",
            f"On those days {event} fired {plural(event_total, 'time')} and {required} fired {plural(required_total, 'time')}.",
        ]
        if required_total > 0:
            # Every day listed had more of this event, so it never reads as 1.0 times as often.
            times = round_clearly(event_total / required_total, lambda shown: shown <= 1)
            lines.append(f"{event} fired {times} times as often as {required} on those days.")
        else:
            lines.append(f"{required} never fired on those days.")
        lines.append(
            f"Over the whole data period {event} fired {plural(days['event_total'].iloc[0], 'time')} and {required} fired {plural(days['required_total'].iloc[0], 'time')}."
        )
        if len(days) <= 10:
            for row in days.itertuples():
                day = format_day(pd.to_datetime(row.event_date, format="%Y%m%d"))
                lines.append(f"- {day}: {event} {row.event_count}, {required} {row.required_count}")
        lines.append(
            f"Used in, according to the tracking plan: {event}: {uses.get(event, 'not listed')}; {required}: {uses.get(required, 'not listed')}."
        )
        problems.append("\n".join(lines))
    return problems


def describe_repeated_item_counts(
    repeated: pd.DataFrame, uses: dict[str, str], checked: set[str], period: str, min_share: float = 0.5
) -> list[str]:
    """Write one problem description for events where many records carry the same number of products, above 1."""
    if repeated.empty:
        return []
    lines = [
        f"Check: repeated product counts. An event is flagged when at least {min_share * 100:g}% of its records with products carry the same number of products, above 1.",
        f"Data period: {period}.",
        "The tracking plan does not say how many products each event should carry.",
    ]
    for _, row in repeated.iterrows():
        event = row["event_name"]
        lines.append(
            f"- {event}: {row['events']} of {plural(row['total'], 'record')} with products ({percent(row['share'])}%) carry exactly {row['items_in_event']} products. "
            f"No record carries more than {row['max_items']}. Used in, according to the tracking plan: {uses.get(event, 'not listed')}."
        )
    not_flagged = sorted(checked - set(repeated["event_name"]))
    lines.append(f"Checked and not flagged: {', '.join(not_flagged) or 'none'}.")
    return ["\n".join(lines)]


def describe_event_audit(
    results: dict[str, set[str]], severities: dict[str, str], uses: dict[str, str], period: str
) -> list[str]:
    """Write one problem per planned event that never arrived, plus one each for unplanned and deprecated events."""
    problems = []
    for event in sorted(results["missing_in_data"]):
        problems.append(
            "\n".join(
                [
                    "Check: planned events. An event is flagged when the tracking plan lists it as active but it never appears in the data.",
                    f"Data period: {period}.",
                    f"Event: {event}",
                    f"Rows received for {event} in the whole period: 0.",
                    f"Severity set by the tracking plan: {severities.get(event, 'not rated').capitalize()}.",
                    f"Used in, according to the tracking plan: {uses.get(event, 'not listed')}.",
                ]
            )
        )
    if results["not_in_plan"]:
        problems.append(
            "\n".join(
                [
                    "Check: unplanned events. An event is flagged when it appears in the data but is not in the tracking plan.",
                    f"Data period: {period}.",
                    f"Events not in the plan: {', '.join(sorted(results['not_in_plan']))}.",
                ]
            )
        )
    if results["deprecated_still_firing"]:
        problems.append(
            "\n".join(
                [
                    "Check: deprecated events. An event is flagged when the tracking plan marks it as deprecated but it still appears in the data.",
                    f"Data period: {period}.",
                    f"Deprecated events still received: {', '.join(sorted(results['deprecated_still_firing']))}.",
                ]
            )
        )
    return problems


def describe_low_days_by_event(
    separate: pd.DataFrame,
    together: pd.DataFrame,
    missing: dict[str, set[str]],
    severities: dict[str, str],
    holidays: dict[str, str],
    uses: dict[str, str],
    period: str,
    min_ratio: float = 0.5,
) -> list[str]:
    """Write one problem description per event with low days."""
    problems = []
    for event_name, rows in separate.groupby("event_name"):
        rating = severities.get(event_name, "not rated").capitalize()
        lines = [
            f"Check: low volume. A day is flagged when an event's count is below {min_ratio * 100:g}% of its typical count, meaning the median for that weekday.",
            f"Data period: {period}.",
            f"Event: {event_name}",
            f"Tracking plan rating if this event stopped arriving entirely: {rating}.",
            f"Used in, according to the tracking plan: {uses.get(event_name, 'not listed')}.",
            f"Number of flagged days: {len(rows)}.",
            "Holiday names next to dates come from the holiday calendar in the tracking plan, followed by where each holiday is observed as a day off. A single date without a name is not on that calendar. Date ranges are not checked against the calendar.",
            "Flagged days:",
        ]
        for _, row in rows.sort_values("event_date").iterrows():
            lines.append(
                f"- {format_day_with_holiday(row['event_date'], holidays)}: {plural(row['event_count'], 'event')}, typical {format_typical(row['typical'])}, {percent(row['ratio'], below=min_ratio)}% of typical"
            )

        grouped_days = sorted(together[together["event_name"] == event_name]["event_date"])
        if grouped_days:
            days = ", ".join(format_day_with_holiday(d, holidays) for d in grouped_days)
            lines.append(
                f"This event was also below threshold on {plural(len(grouped_days), 'more day')} when many events dropped together. "
                f"Those days are covered in a separate multi-event ticket: {days}."
            )

        if event_name in missing:
            stretches = group_consecutive_dates(missing[event_name])
            dates = "; ".join(format_stretch(start, end) for start, end in stretches)
            lines.append(
                f"This event also has days with no rows while other events arrived: {dates}. "
                "Those days are covered in a separate missing-day ticket and are not part of this one."
            )

        problems.append("\n".join(lines))
    return problems


def describe_low_days_together(
    together: pd.DataFrame,
    severities: dict[str, str],
    holidays: dict[str, str],
    uses: dict[str, str],
    period: str,
    min_events: int = 5,
    min_ratio: float = 0.5,
) -> list[str]:
    """Write one problem description for days when many events dropped together."""
    if together.empty:
        return []

    events = sorted(together["event_name"].unique())
    high_events = [event for event in events if severities.get(event) == "high"]
    high_uses = "; ".join(f"{event}: {uses[event]}" for event in high_events if event in uses)
    day_counts = together.groupby("event_name")["event_date"].nunique()
    counts_text = ", ".join(f"{event} {count}" for event, count in day_counts.items())
    lines = [
        f"Check: low volume across many events. A day is listed when {min_events} or more events are each below {min_ratio * 100:g}% of their typical count, meaning the median for that weekday.",
        f"Data period: {period}.",
        "Event: multiple events",
        f"Days each affected event was below threshold, out of the days listed: {counts_text}.",
        f"Days listed: {together['event_date'].nunique()}. Different events affected: {len(events)}.",
        f"Affected events rated High in the tracking plan if they stopped arriving entirely: {', '.join(high_events) or 'none'}.",
        f"What the High-rated events are used in, according to the tracking plan: {high_uses or 'none'}.",
        "Holiday names next to dates come from the holiday calendar in the tracking plan, followed by where each holiday is observed as a day off. A single date without a name is not on that calendar. Date ranges are not checked against the calendar.",
        "Days listed, with each affected event's count as a percentage of its typical count:",
    ]
    for event_date, rows in together.groupby("event_date"):
        drops = ", ".join(
            f"{row['event_name']} {percent(row['ratio'], below=min_ratio)}%"
            for _, row in rows.sort_values("event_name").iterrows()
        )
        lines.append(
            f"- {format_day_with_holiday(event_date, holidays)}: {plural(len(rows), 'event')} below threshold: {drops}"
        )

    return ["\n".join(lines)]
