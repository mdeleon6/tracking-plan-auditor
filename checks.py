"""The checks themselves: pure functions on data that is already loaded. No BigQuery here."""

from collections.abc import Collection

import pandas as pd
from scipy.stats import betabinom, binom, hypergeom

# The columns of the tables the checks return, which the app and ticket descriptions read.
# Empty tables carry them too, so every run has the same shape.
COVERAGE_DROP_COLUMNS = ["event_date", "present", "total", "coverage", "chance", "event_name", "field_name", "typical"]
COVERAGE_SHIFT_COLUMNS = [
    "event_date",
    "present",
    "total",
    "coverage",
    "before",
    "after",
    "chance",
    "event_name",
    "field_name",
]
DEPENDENCY_BREAK_COLUMNS = [
    "event_name",
    "requires",
    "reason",
    "event_date",
    "event_count",
    "required_count",
    "event_total",
    "required_total",
    "chance",
]


def format_date(text: str) -> str:
    """Write a YYYYMMDD date like Nov 1, 2020."""
    day = pd.to_datetime(text, format="%Y%m%d")
    return f"{day:%b} {day.day}, {day.year}"


def covered_dates_hint(start_date: str, end_date: str, first: str, last: str, runs: str) -> str:
    """Say which days the data covers, from its first and last day, when there is none between the dates.

    runs starts the sentence, e.g. "The data runs". Dates outside the data are told to move within it; dates that
    reach into it fall in a gap, where moving within it isn't enough.
    """
    span = f"{runs} from {format_date(first)} to {format_date(last)}"
    if end_date < first or start_date > last:
        return f"{span}: set the dates in Setup within that."
    return f"{span}, with a gap over those dates: pick dates in Setup that have data."


def no_data_message(start_date: str, end_date: str, covered: tuple[str, str] | None, has_rows: bool = True) -> str:
    """Say there is no data between the dates, and which dates the data does cover (first and last day), if any.

    has_rows says whether the data has any records at all, so empty tables aren't blamed on unreadable dates.
    """
    message = f"No records between {format_date(start_date)} and {format_date(end_date)}."
    if not has_rows:
        return f"{message} The data has no records at all: its event tables are empty, or it has none."
    if covered is None:
        return (
            f"{message} The data has no records with an event_date the audit can read "
            "(a date, or text like 20260105 or 2026-01-05)."
        )
    return f"{message} {covered_dates_hint(start_date, end_date, *covered, 'The data runs')}"


def unreadable_dates_message(unreadable: dict[str, int]) -> str:
    """Say how many records were left out of every check because their event_date can't be read, by event."""
    total = sum(unreadable.values())
    records, them = ("1 record", "it") if total == 1 else (f"{total:,} records", "them")
    events = ", ".join(f"{event} {count:,}" for event, count in sorted(unreadable.items()))
    return (
        f"No check counts {records} in the database, as the event_date isn't a day the audit can read: {events}. "
        f"These events can look lower, or missing, without {them}. Store event_date as a date, or as text like "
        "20260105 or 2026-01-05."
    )


def check_has_data(daily: pd.DataFrame, start_date: str, end_date: str) -> None:
    """Stop a BigQuery audit if no events fall between the dates, since every check would report false problems.

    It runs once the export is known to have daily tables in the dates (see run_checks.ga4_schema), so they are empty.
    """
    if daily.empty:
        raise ValueError(
            f"No records between {format_date(start_date)} and {format_date(end_date)}. The export has daily tables "
            "for these dates, but they hold no events: check the GA4 export."
        )


def find_deprecated_events(deprecated: set[str], observed: set[str]) -> set[str]:
    """Return deprecated events that are still appearing in the data."""
    return deprecated.intersection(observed)


def audit_events(plan: pd.DataFrame, observed: set[str]) -> dict[str, set[str]]:
    """Check observed events against the tracking plan.

    Active events must arrive. Any event listed in the plan, whatever its status, is not "not in the plan";
    a planned event that already fires is expected soon, so it is not flagged.
    """
    active_events = set(plan.loc[plan["status"] == "active", "event_name"])
    deprecated_events = set(plan.loc[plan["status"] == "deprecated", "event_name"])
    return {
        "missing_in_data": active_events - observed,
        "not_in_plan": observed - set(plan["event_name"]),
        "deprecated_still_firing": find_deprecated_events(deprecated_events, observed),
    }


def find_field_gaps(
    required: pd.DataFrame,
    coverage: pd.DataFrame,
    min_coverage: float = 0.99,
    observed: set[str] | None = None,
) -> pd.DataFrame:
    """Return required fields whose coverage is below min_coverage, skipping events not in observed, which the event check already reports."""
    if observed is not None:
        required = required[required["event_name"].isin(observed)]
    merged = required.merge(coverage, on=["event_name", "field_name", "location", "measured_per"], how="left")
    merged["never_seen"] = merged["coverage_rate"].isna()
    merged["coverage_rate"] = merged["coverage_rate"].fillna(0)
    return merged[merged["coverage_rate"] < min_coverage]


def split_never_seen(gaps: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Split the field gaps with no coverage at all into (never seen, no products).

    An items field has no coverage when its event never had products, so there was nothing to measure:
    its column was checked against the export before the audit ran. Any other field never appeared.
    """
    no_products = gaps["never_seen"] & (gaps["location"] == "items")
    return gaps["never_seen"] & ~no_products, no_products


def daily_field_coverage(counts: pd.DataFrame, event: str, field: str) -> pd.DataFrame:
    """Return each day's count of one event's records with the field, total records, and coverage, from the daily coverage table."""
    rows = counts[(counts["event_name"] == event) & (counts["field_name"] == field)]
    daily = rows[["event_date", "present", "total"]].astype({"present": int, "total": int}).sort_values("event_date")
    daily["coverage"] = daily["present"] / daily["total"]
    return daily.reset_index(drop=True)


# An event with fewer records than this on its median day is quiet: one record moves a day's coverage by over a point.
QUIET_DAY_RECORDS = 100
# How many days with data are combined to see how often a quiet event's field is usually sent (see usual_rate).
USUAL_RATE_DAYS = 14


def usual_rate(daily: pd.DataFrame) -> pd.Series:
    """Return, for each day, how often the field is usually sent, for testing whether that day's drop is chance.

    That is the median day's coverage, except on a quiet event: there, most days have every record filled even when 1
    in 25 is missing, so the median is 100%, and any missing record looks impossible. Its days are combined in
    stretches first, and the median stretch is used, so an outage on some days doesn't lower it.

    However many records had the field, the next may still lack it, so the rate is never above what the other days'
    records can show: with n of them all filled, (n + 1) / (n + 2).
    """
    usual = daily["coverage"].median()
    if daily["total"].median() < QUIET_DAY_RECORDS:
        days = min(USUAL_RATE_DAYS, len(daily))
        stretches = daily["present"].rolling(days).sum() / daily["total"].rolling(days).sum()
        usual = min(usual, stretches.median())
    others = daily["total"].sum() - daily["total"]
    return ((others + 1) / (others + 2)).clip(upper=usual)


def find_coverage_drops(
    counts: pd.DataFrame,
    fields: list[tuple[str, str]],
    max_drop: float = 0.10,
    min_records: int = 1,
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Return days when an event field's coverage is more than max_drop below typical and too low to be chance, after a Bonferroni correction."""
    if not fields:
        return pd.DataFrame(columns=COVERAGE_DROP_COLUMNS)
    drops = []
    tests = 0
    for event, field in fields:
        daily = daily_field_coverage(counts, event, field)
        typical = daily["coverage"].median()
        checked = daily[daily["total"] >= min_records]
        tests += len(checked)
        chance = binom.cdf(checked["present"], checked["total"], usual_rate(daily)[checked.index])
        low = checked.assign(chance=chance)
        low = low[low["coverage"] < typical - max_drop]
        drops.append(low.assign(event_name=event, field_name=field, typical=typical))
    drops = pd.concat(drops, ignore_index=True)
    return drops[drops["chance"] < alpha / max(tests, 1)]


def find_coverage_shifts(
    counts: pd.DataFrame,
    fields: list[tuple[str, str]],
    window: int = 7,
    max_drop: float = 0.10,
    min_records: int = 1,
    alpha: float = 0.05,
) -> pd.DataFrame:
    """Return days when an event field's coverage is more than max_drop below the previous window days combined and too low to be chance, after a Bonferroni correction."""
    if not fields:
        return pd.DataFrame(columns=COVERAGE_SHIFT_COLUMNS)
    shifts = []
    tests = 0
    for event, field in fields:
        daily = daily_field_coverage(counts, event, field)
        present_before = daily["present"].shift(1).rolling(window, min_periods=window).sum()
        total_before = daily["total"].shift(1).rolling(window, min_periods=window).sum()
        daily["before"] = present_before / total_before
        # The previous days are only a sample of how often the field is sent, so the test allows for how few records
        # they hold (a beta-binomial test): after 9 filled records out of 9, one missing isn't impossible.
        daily["filled_before"], daily["blank_before"] = present_before + 1, total_before - present_before + 1
        daily["after"] = daily["coverage"].shift(-1)
        checked = daily[(daily["total"] >= min_records) & daily["before"].notna()]
        tests += len(checked)
        # Tested only on the days far enough below, as the test is slow on busy events; every day checked is counted.
        low = checked[checked["coverage"] < checked["before"] - max_drop]
        chance = betabinom.cdf(low["present"], low["total"], low["filled_before"], low["blank_before"])
        low = low.assign(chance=chance).drop(columns=["filled_before", "blank_before"])
        shifts.append(low.assign(event_name=event, field_name=field))
    shifts = pd.concat(shifts, ignore_index=True)
    return shifts[shifts["chance"] < alpha / max(tests, 1)]


# The columns of the co-missing counts, which every data source returns, even when it has no pairs to count.
CO_MISSING_COLUMNS = ["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both", "total"]


def find_linked_gaps(co_missing: pd.DataFrame, alpha: float = 0.05) -> pd.DataFrame:
    """Return field pairs missing together far more often than chance, after a Bonferroni correction.

    Each pair carries its own total: the records it was counted on. A pair with a products field is counted
    only on records with products, the same records the coverage checks use for that field.
    """
    pairs = co_missing.astype({"missing_a": int, "missing_b": int, "missing_both": int, "total": int})
    total = pairs["total"]
    expected = pairs["missing_a"] * pairs["missing_b"] / total
    chance = hypergeom.sf(pairs["missing_both"] - 1, total, pairs["missing_a"], pairs["missing_b"])
    pairs = pairs.assign(expected=expected, chance=chance)
    linked = pairs[pairs["chance"] < alpha / max(len(pairs), 1)]
    return linked.sort_values(["event_name", "field_a", "field_b"]).reset_index(drop=True)


def find_type_mismatches(counts: pd.DataFrame, plan: pd.DataFrame) -> pd.DataFrame:
    """Return days when a field arrived with a different type than the plan sets, from the value type table."""
    merged = counts.merge(plan[["event_name", "field_name", "type"]], on=["event_name", "field_name"])
    merged["wrong_type"] = merged["number_values"].where(merged["type"] == "string", merged["text_values"])
    merged["empty_values"] = merged["total"] - merged["text_values"] - merged["number_values"]
    mismatches = merged[merged["wrong_type"] > 0]
    return mismatches.sort_values(["event_name", "field_name", "event_date"]).reset_index(drop=True)


def find_repeated_item_counts(counts: pd.DataFrame, min_share: float = 0.5) -> pd.DataFrame:
    """Return events where most records carry the same number of products, above 1."""
    counts = counts.assign(total=counts.groupby("event_name")["events"].transform("sum"))
    counts = counts.assign(share=counts["events"] / counts["total"])
    counts = counts.assign(max_items=counts.groupby("event_name")["items_in_event"].transform("max"))
    repeated = counts[(counts["items_in_event"] > 1) & (counts["share"] >= min_share)]
    return repeated.sort_values(["event_name", "items_in_event"]).reset_index(drop=True)


def find_dependency_breaks(daily: pd.DataFrame, dependencies: pd.DataFrame | None, alpha: float = 0.05) -> pd.DataFrame:
    """Return the days an event fired more often than the event it requires, by more than chance allows.

    Each day is tested against the pair's split over the whole period, capped at even, so a pair that is
    broken every day is still flagged, and an event that rarely fires is not flagged for one stray record.
    The test is corrected for the number of days and pairs checked. A plan with no dependencies has none to break.
    """
    if dependencies is None:
        return pd.DataFrame(columns=DEPENDENCY_BREAK_COLUMNS)
    counts = daily[["event_date", "event_name", "event_count"]].astype({"event_count": int})
    rows = dependencies.merge(counts[["event_date"]].drop_duplicates(), how="cross")
    rows = rows.merge(counts, on=["event_date", "event_name"], how="left")
    rows = rows.merge(
        counts.rename(columns={"event_name": "requires", "event_count": "required_count"}),
        on=["event_date", "requires"],
        how="left",
    )
    rows[["event_count", "required_count"]] = rows[["event_count", "required_count"]].fillna(0).astype(int)
    both = rows["event_count"] + rows["required_count"]
    pair = rows.groupby(["event_name", "requires"])
    rows["event_total"] = pair["event_count"].transform("sum")
    rows["required_total"] = pair["required_count"].transform("sum")
    usual_share = (rows["event_total"] / (rows["event_total"] + rows["required_total"])).clip(upper=0.5)
    rows["chance"] = binom.sf(rows["event_count"] - 1, both, usual_share)
    tests = max(int((both > 0).sum()), 1)
    breaks = rows[(rows["event_count"] > rows["required_count"]) & (rows["chance"] < alpha / tests)]
    return breaks.sort_values(["event_name", "event_date"]).reset_index(drop=True)


def period_days(start_date: str, end_date: str) -> set[str]:
    """Return every day from start to end, in YYYYMMDD format."""
    days = pd.date_range(pd.to_datetime(start_date, format="%Y%m%d"), pd.to_datetime(end_date, format="%Y%m%d"))
    return {f"{day:%Y%m%d}" for day in days}


def find_days_without_data(daily: pd.DataFrame, start_date: str, end_date: str) -> set[str]:
    """Return the days between the dates when no event arrived at all.

    find_missing_days compares each event with the days other events arrived, so it can't see a day when nothing
    arrived (tracking down, or the day's data not loaded). Found from the daily counts, so saved runs get it too.
    """
    return period_days(start_date, end_date) - set(daily["event_date"])


def events_not_expected(plan: pd.DataFrame) -> set[str]:
    """Return the events the plan lists as deprecated or planned: one being switched off, or not yet live, isn't
    expected every day, so days without it are no problem. A deprecated event still sent is reported by audit_events."""
    return set(plan.loc[plan["status"] != "active", "event_name"])


def find_missing_days(daily: pd.DataFrame, not_expected: Collection[str] = ()) -> dict[str, set[str]]:
    """Return the dates each event did not appear on, out of the days other events did (see find_days_without_data),
    skipping events in not_expected (see events_not_expected)."""
    all_dates = set(daily["event_date"].tolist())
    missing = {}
    for event_name, rows in daily[~daily["event_name"].isin(not_expected)].groupby("event_name"):
        event_dates = set(rows["event_date"].tolist())
        gaps = all_dates - event_dates
        if gaps:
            missing[event_name] = gaps
    return missing


def find_low_days(daily: pd.DataFrame, min_ratio: float = 0.5, not_expected: Collection[str] = ()) -> pd.DataFrame:
    """Return days where an event was far below its typical count for that weekday, skipping events in not_expected
    (see events_not_expected)."""
    result = daily[~daily["event_name"].isin(not_expected)].copy()
    dates = pd.to_datetime(result["event_date"], format="%Y%m%d")
    result["weekday"] = dates.dt.day_name()
    result["typical"] = result.groupby(["weekday", "event_name"])["event_count"].transform("median")
    result["ratio"] = result["event_count"] / result["typical"]
    return result[result["ratio"] < min_ratio]


def split_low_days(low: pd.DataFrame, min_events: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate days when many events dropped together from drops on just a few events."""
    events_per_day = low.groupby("event_date")["event_name"].transform("nunique")
    together = low[events_per_day >= min_events]
    separate = low[events_per_day < min_events]
    return together, separate


# The tables in a run's results and the columns the app and ticket descriptions read from each.
# A pair's total is left out: runs saved before pairs carried one are still described, without the note it adds.
RESULT_COLUMNS = {
    "field_gaps": ["event_name", "field_name", "location", "measured_per", "coverage_rate", "never_seen"],
    "co_missing": ["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both", "expected", "chance"],
    "coverage_drops": COVERAGE_DROP_COLUMNS,
    "coverage_shifts": COVERAGE_SHIFT_COLUMNS,
    "type_mismatches": [
        "event_date",
        "event_name",
        "field_name",
        "text_values",
        "number_values",
        "total",
        "type",
        "wrong_type",
        "empty_values",
    ],
    "dependency_breaks": DEPENDENCY_BREAK_COLUMNS,
    "repeated_item_counts": ["event_name", "items_in_event", "events", "total", "share", "max_items"],
    "daily_event_counts": ["event_date", "event_name", "event_count"],
    "low_days": ["event_date", "event_name", "event_count", "weekday", "typical", "ratio"],
}
OTHER_RESULTS = ["events", "missing_days", "item_count_events_checked"]


def check_saved_results(results: dict) -> None:
    """Stop with a clear message when a saved run lacks a table or column the app reads, as a run saved by an older version can."""
    for key in [*RESULT_COLUMNS, *OTHER_RESULTS]:
        if key not in results:
            raise ValueError(
                f"This run was saved by an older version of the auditor and has no {key}. Run the audit again."
            )
    for key, columns in RESULT_COLUMNS.items():
        missing = [column for column in columns if column not in results[key].columns]
        if missing:
            raise ValueError(
                f"This run was saved by an older version of the auditor: {key} has no {', '.join(missing)}. "
                "Run the audit again."
            )
