import pandas as pd
import pytest

from checks import (
    RESULT_COLUMNS,
    audit_events,
    check_has_data,
    daily_field_coverage,
    events_not_expected,
    find_coverage_drops,
    find_coverage_shifts,
    find_days_without_data,
    find_dependency_breaks,
    find_deprecated_events,
    find_field_gaps,
    find_linked_gaps,
    find_low_days,
    find_missing_days,
    find_repeated_item_counts,
    find_type_mismatches,
    split_low_days,
)
from describe import (
    describe_coverage_dips,
    describe_coverage_drops,
    describe_coverage_shifts,
    describe_dependency_breaks,
    describe_event_audit,
    describe_field_gaps,
    describe_linked_pairs,
    describe_low_days_by_event,
    describe_low_days_together,
    describe_missing_days,
    describe_repeated_item_counts,
    describe_type_mismatches,
    format_day_with_holiday,
    group_consecutive_dates,
    percent,
    plural,
)


def test_stops_with_a_clear_message_when_no_data_is_in_the_date_range():
    # Requirement: on BigQuery, daily tables in the dates that hold no events are named as the cause, as the export's
    # tables were already found for those dates.
    daily = pd.DataFrame(columns=["event_date", "event_name", "event_count"])

    with pytest.raises(ValueError) as caught:
        check_has_data(daily, "20201101", "20210131")
    assert str(caught.value) == (
        "No records between Nov 1, 2020 and Jan 31, 2021. The export has daily tables for these dates, but they hold "
        "no events: check the GA4 export."
    )


def test_field_gaps_skip_events_that_never_arrived():
    required = pd.DataFrame(
        {
            "event_name": ["purchase", "refund"],
            "field_name": ["value", "transaction_id"],
            "location": ["column", "column"],
            "measured_per": ["event", "event"],
        }
    )
    coverage = pd.DataFrame(
        {
            "event_name": ["purchase"],
            "field_name": ["value"],
            "location": ["column"],
            "coverage_rate": [0.5],
            "measured_per": ["event"],
        }
    )

    gaps = find_field_gaps(required, coverage, observed={"purchase"})

    assert list(gaps["event_name"]) == ["purchase"]


def active_plan(events: set[str]) -> pd.DataFrame:
    return pd.DataFrame({"event_name": sorted(events), "status": "active"})


def test_finds_missing_and_unplanned_events():
    result = audit_events(active_plan({"event1", "event2", "event3"}), {"event2", "event4"})
    assert result["missing_in_data"] == {"event1", "event3"}
    assert result["not_in_plan"] == {"event4"}


def test_no_differences():
    result = audit_events(active_plan({"a", "b"}), {"a", "b"})
    assert result["missing_in_data"] == set()
    assert result["not_in_plan"] == set()


def test_nothing_observed():
    result = audit_events(active_plan({"a", "b"}), set())
    assert result["missing_in_data"] == {"a", "b"}
    assert result["not_in_plan"] == set()


def test_deprecated_event_still_firing():
    deprecated = {"event1", "event2"}
    observed = {"event2", "event3"}
    result = find_deprecated_events(deprecated, observed)
    assert result == {"event2"}


def test_deprecated_event_stopped():
    deprecated = {"event1", "event2"}
    observed = {"event3", "event4"}
    result = find_deprecated_events(deprecated, observed)
    assert result == set()


def test_field_gaps_finds_low_and_missing_fields():
    required = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase", "purchase"],
            "field_name": ["value", "tax", "currency"],
            "location": ["event_params", "event_params", "event_params"],
            "measured_per": ["event", "event", "event"],
        }
    )
    coverage = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase"],
            "field_name": ["value", "tax"],
            "location": ["event_params", "event_params"],
            "measured_per": ["event", "event"],
            "coverage_rate": [1.0, 0.92],
        }
    )

    gaps = find_field_gaps(required, coverage)

    assert set(gaps["field_name"]) == {"tax", "currency"}


def test_finds_days_an_event_is_missing():
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201103", "20201101", "20201103"],
            "event_name": ["page_view", "page_view", "page_view", "add_to_cart", "add_to_cart"],
            "event_count": [100, 120, 90, 10, 8],
        }
    )

    result = find_missing_days(daily)

    assert result == {"add_to_cart": {"20201102"}}


def test_finds_days_when_no_event_arrived_at_all():
    # Nov 3 has no rows for any event, and Nov 5 is after the last day with data.
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201104", "20201101", "20201102", "20201104"],
            "event_name": ["page_view"] * 3 + ["purchase"] * 3,
            "event_count": [100, 120, 90, 10, 8, 9],
        }
    )

    assert find_missing_days(daily) == {}
    assert find_days_without_data(daily, "20201101", "20201105") == {"20201103", "20201105"}


def test_describes_days_with_no_data_at_all_once_for_every_event():
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201104", "20201101", "20201104"],
            "event_name": ["page_view", "page_view", "page_view", "purchase", "purchase"],
            "event_count": [100, 120, 90, 10, 9],
        }
    )

    problems = describe_missing_days(find_missing_days(daily), daily, {}, {}, "20201101", "20201104")

    assert len(problems) == 2
    assert "Event: all events" in problems[0]
    assert "Days with no data for any event: 1 of 4." in problems[0]
    assert "- Nov 3, 2020" in problems[0]
    assert "Event: purchase" in problems[1]
    assert "Days with no data for this event: 1 of 4." in problems[1]
    assert "Total events received on the 2 days with data: 19." in problems[1]
    # The event's own days without data are counted apart from the day nothing arrived, and the total is given too, so
    # a ticket copying the numbers can't understate how many days the event has no data.
    assert (
        "No event at all arrived on 1 other day, described in a separate problem, so this event has no data on 2 of 4 "
        "days in all." in problems[1]
    )
    assert "Events with data on every day of the period that had any data: page_view." in problems[1]


def test_says_none_when_no_event_has_data_on_every_day():
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102"],
            "event_name": ["page_view", "purchase"],
            "event_count": [100, 10],
        }
    )

    problems = describe_missing_days(find_missing_days(daily), daily, {}, {}, "20201101", "20201102")

    assert all("Events with data on every day of the period: none." in problem for problem in problems)


def test_finds_low_days_compared_with_same_weekday():
    daily = pd.DataFrame(
        {
            "event_date": [
                "20201101",
                "20201108",
                "20201115",
                "20201122",
                "20201129",
                "20201102",
                "20201109",
                "20201116",
            ],
            "event_name": ["page_view"] * 8,
            "event_count": [100, 110, 10, 105, 95, 30, 32, 28],
        }
    )

    low = find_low_days(daily)

    assert set(low["event_date"]) == {"20201115"}


def test_groups_fields_with_same_event_and_rate():
    gaps = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase", "purchase"],
            "field_name": ["value", "tax", "shipping_tier"],
            "location": ["event_params", "event_params", "event_params"],
            "coverage_rate": [0.92, 0.92, 0.73],
            "never_seen": [False, False, False],
            "measured_per": ["event", "event", "event"],
        }
    )
    co_missing = pd.DataFrame(
        {
            "event_name": ["purchase", "add_to_cart"],
            "field_a": ["value", "value"],
            "field_b": ["shipping_tier", "shipping_tier"],
            "missing_a": [8, 3],
            "missing_b": [27, 3],
            "missing_both": [8, 3],
            "total": [450, 120],
            "expected": [0.5, 0.2],
        }
    )
    drops = pd.DataFrame(columns=["event_name", "field_name", "event_date", "present", "total", "typical"])

    problems = describe_field_gaps(gaps, {("purchase", "value"): "revenue"}, co_missing, drops)

    assert len(problems) == 2
    assert any("Gap to threshold: 7.0 percentage points" in p for p in problems)
    assert any("Share of events or products missing each field: 8.0%." in p for p in problems)
    assert any("used in: revenue" in p for p in problems)
    assert all("Records missing both value and shipping_tier: 8 " in p for p in problems)
    assert not any(": 3 (" in p for p in problems)
    assert not any("never appeared" in p for p in problems)


def test_describes_fields_that_never_appear():
    gaps = pd.DataFrame(
        {
            "event_name": ["purchase"],
            "field_name": ["transactionId"],
            "location": ["event_params"],
            "coverage_rate": [0.0],
            "measured_per": ["event"],
            "never_seen": [True],
        }
    )
    co_missing = pd.DataFrame(
        columns=["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both", "total"]
    )
    drops = pd.DataFrame(columns=["event_name", "field_name", "event_date", "present", "total", "typical"])

    problem = describe_field_gaps(gaps, {}, co_missing, drops)[0]

    assert (
        "- transactionId (location: event_params, measured per event; used in: not listed, never appeared in the data)"
        in problem
    )
    assert "such as a typo or a renamed field" in problem


def test_groups_consecutive_dates_into_stretches():
    dates = {"20201231", "20210101", "20210105"}

    result = group_consecutive_dates(dates)

    assert result == [
        (pd.Timestamp("2020-12-31"), pd.Timestamp("2021-01-01")),
        (pd.Timestamp("2021-01-05"), pd.Timestamp("2021-01-05")),
    ]


def test_an_event_the_plan_doesnt_expect_every_day_has_no_missing_or_low_days():
    days = [f"202601{day:02}" for day in range(1, 29)]
    rows = [(day, "page_view", 100) for day in days]
    # Both stop after three weeks, with one far quieter day before that.
    for event in ("old_click", "purchase"):
        rows += [(day, event, 5 if day == "20260115" else 100) for day in days[:21]]
    daily = pd.DataFrame(rows, columns=["event_date", "event_name", "event_count"])
    plan = pd.DataFrame(
        {
            "event_name": ["page_view", "purchase", "old_click", "soon"],
            "status": ["active", "active", "deprecated", "planned"],
        }
    )

    not_expected = events_not_expected(plan)
    missing = find_missing_days(daily, not_expected)
    low = find_low_days(daily, not_expected=not_expected)
    (problem,) = describe_missing_days(missing, daily, {}, {}, "20260101", "20260128")

    assert not_expected == {"old_click", "soon"}
    # A deprecated event that stops is doing what the plan says; an active one that stops is a problem.
    assert missing == {"purchase": set(days[21:])}
    assert list(zip(low["event_name"], low["event_date"], strict=True)) == [("purchase", "20260115")]
    # old_click isn't flagged, but it has gaps too, so the ticket can't list it as arriving every day.
    assert "Events with data on every day of the period: page_view." in problem


def test_describes_missing_days_with_counts_and_stretches():
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201103", "20201104"],
            "event_name": ["purchase", "purchase", "purchase", "purchase"],
            "event_count": [5, 5, 5, 5],
        }
    )
    missing = {"add_to_cart": {"20201102", "20201103"}}

    problems = describe_missing_days(missing, daily, {"add_to_cart": "high"}, {}, "20201101", "20201104")

    assert len(problems) == 1
    assert "Days with no data for this event: 2 of 4." in problems[0]
    assert "- Nov 2, 2020 to Nov 3, 2020" in problems[0]
    assert "Events with data on every day of the period: purchase." in problems[0]
    assert "Severity set by the tracking plan: High." in problems[0]


def test_missing_days_list_the_days_the_event_has_data():
    daily = pd.DataFrame(
        {
            "event_date": ["20260101", "20260102", "20260103", "20260104", "20260105", "20260101", "20260104"],
            "event_name": ["page_view"] * 5 + ["purchase"] * 2,
            "event_count": [100, 120, 90, 80, 70, 10, 9],
        }
    )

    problems = describe_missing_days(find_missing_days(daily), daily, {}, {}, "20260101", "20260105")

    assert "Dates with data for this event:\n- Jan 1, 2026\n- Jan 4, 2026\nDates with no data:" in problems[0]
    assert "Dates with no data:\n- Jan 2, 2026 to Jan 3, 2026\n- Jan 5, 2026" in problems[0]


def test_describes_dates_shared_with_other_events():
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201103", "20201104"],
            "event_name": ["purchase", "purchase", "purchase", "purchase"],
            "event_count": [5, 5, 5, 5],
        }
    )
    missing = {
        "add_to_cart": {"20201102", "20201103"},
        "select_item": {"20201103", "20201104"},
    }

    problems = describe_missing_days(missing, daily, {}, {}, "20201101", "20201104")

    assert "select_item also has no data on 1 of these days: Nov 3, 2020." in problems[0]
    assert "add_to_cart also has" not in problems[0]
    assert "Severity set by the tracking plan: Not rated." in problems[0]


def test_splits_days_when_many_events_drop_together():
    low = pd.DataFrame(
        {
            "event_date": ["20201224", "20201224", "20201224", "20201105"],
            "event_name": ["purchase", "view_item", "add_to_cart", "purchase"],
        }
    )

    together, separate = split_low_days(low, min_events=3)

    assert len(together) == 3
    assert set(together["event_date"]) == {"20201224"}
    assert len(separate) == 1
    assert list(separate["event_date"]) == ["20201105"]


def test_describes_low_days_for_one_event():
    separate = pd.DataFrame(
        {
            "event_date": ["20201105", "20210105"],
            "event_name": ["purchase", "purchase"],
            "event_count": [26, 29],
            "typical": [54.0, 60.0],
        }
    )
    separate["ratio"] = separate["event_count"] / separate["typical"]
    together = pd.DataFrame(
        {
            "event_date": ["20201224", "20201225", "20201224"],
            "event_name": ["purchase", "purchase", "view_item"],
        }
    )
    missing = {"purchase": {"20201201", "20201202"}}

    problems = describe_low_days_by_event(
        separate,
        together,
        missing,
        {"purchase": "high"},
        {},
        {"purchase": "orders, revenue"},
        "Nov 1, 2020 to Jan 31, 2021",
    )
    problem = problems[0]

    assert len(problems) == 1
    assert "below 50% of its typical count" in problem
    assert "Data period: Nov 1, 2020 to Jan 31, 2021." in problem
    assert "Tracking plan rating if this event stopped arriving entirely: High." in problem
    assert "- Nov 5, 2020: 26 events, typical 54, 48.1% of typical" in problem
    assert problem.count("This event was also below threshold") == 1
    assert "Dec 24, 2020, Dec 25, 2020." in problem
    assert "This event also has days with no rows while other events arrived: Dec 1, 2020 to Dec 2, 2020." in problem
    assert "Date ranges are not checked against the calendar." in problem
    assert "Used in, according to the tracking plan: orders, revenue." in problem
    assert "covered in a separate missing-day ticket" in problem


def test_describes_days_when_many_events_drop_together():
    together = pd.DataFrame(
        {
            "event_date": ["20201224", "20201224", "20201225"],
            "event_name": ["purchase", "view_item", "purchase"],
            "ratio": [0.3, 0.4, 0.2],
        }
    )
    severities = {"purchase": "high", "view_item": "medium"}
    holidays = {"20201224": "Christmas Eve", "20201225": "Christmas Day"}
    uses = {"purchase": "orders"}

    period = "Nov 1, 2020 to Jan 31, 2021"
    problem = describe_low_days_together(together, severities, holidays, uses, period)[0]

    assert "each below 50% of their typical count" in problem
    assert f"Data period: {period}." in problem
    assert "Days listed: 2. Different events affected: 2." in problem
    assert "rated High in the tracking plan if they stopped arriving entirely: purchase." in problem
    assert "- Dec 24, 2020 (Christmas Eve): 2 events below threshold: purchase 30.0%, view_item 40.0%" in problem
    assert "used in, according to the tracking plan: purchase: orders." in problem
    assert "Days each affected event was below threshold, out of the days listed: purchase 2, view_item 1." in problem

    no_ratings = describe_low_days_together(together, {}, holidays, uses, period)[0]
    assert "if they stopped arriving entirely: none." in no_ratings
    assert describe_low_days_together(together.iloc[0:0], severities, holidays, uses, period) == []


def test_adds_holiday_name_to_date():
    holidays = {"20201224": "Christmas Eve"}

    assert format_day_with_holiday("20201224", holidays) == "Dec 24, 2020 (Christmas Eve)"
    assert format_day_with_holiday("20201105", holidays) == "Nov 5, 2020"


def test_field_gaps_uses_the_plans_measurement():
    required = pd.DataFrame(
        {
            "event_name": ["add_to_cart"],
            "field_name": ["quantity"],
            "location": ["items"],
            "measured_per": ["event"],
        }
    )
    coverage = pd.DataFrame(
        {
            "event_name": ["add_to_cart", "add_to_cart"],
            "field_name": ["quantity", "quantity"],
            "location": ["items", "items"],
            "measured_per": ["product", "event"],
            "coverage_rate": [0.06, 0.64],
        }
    )

    gaps = find_field_gaps(required, coverage)

    assert list(gaps["coverage_rate"]) == [0.64]


def test_daily_field_coverage():
    counts = pd.DataFrame(
        {
            "event_date": ["20210126", "20210125", "20210125", "20210125"],
            "event_name": ["purchase", "purchase", "purchase", "add_to_cart"],
            "field_name": ["shipping_tier", "shipping_tier", "value", "shipping_tier"],
            "present": [1, 2, 0, 0],
            "total": [2, 2, 2, 5],
        }
    )

    daily = daily_field_coverage(counts, "purchase", "shipping_tier")

    assert list(daily["coverage"]) == [1.0, 0.5]


def test_coverage_drops_skip_days_below_minimum():
    counts = pd.DataFrame(
        {
            "event_date": ["20210101", "20210102", "20210103", "20210104"],
            "event_name": ["e"] * 4,
            "field_name": ["x"] * 4,
            "present": [40, 40, 40, 0],
            "total": [40, 40, 40, 10],
        }
    )

    assert len(find_coverage_drops(counts, [("e", "x")])) == 1
    assert len(find_coverage_drops(counts, [("e", "x")], min_records=11)) == 0


def daily_counts_of(present: list[int], total: int) -> pd.DataFrame:
    """One field's daily counts, with the same number of records every day."""
    days = [f"{day:%Y%m%d}" for day in pd.date_range("2026-01-01", periods=len(present))]
    return pd.DataFrame(
        {"event_date": days, "event_name": "refund", "field_name": "id", "present": present, "total": total}
    )


@pytest.mark.parametrize("find", [find_coverage_drops, find_coverage_shifts])
@pytest.mark.parametrize("per_day", [1, 2, 5, 9])
def test_one_stray_missing_record_of_a_field_that_is_otherwise_always_sent_is_not_flagged(find, per_day):
    # A field sent on every record so far can still miss one by chance, so one record can't prove a problem.
    present = [per_day] * 60
    present[40] -= 1

    assert find(daily_counts_of(present, per_day), [("refund", "id")]).empty


@pytest.mark.parametrize("find", [find_coverage_drops, find_coverage_shifts])
def test_a_quiet_day_missing_two_records_is_not_flagged_when_the_field_often_misses_one(find):
    # 1 of 9 records is missing every 3rd day, about 4% in all, so 2 of 9 on one of 60 days is ordinary chance,
    # although most days have every record filled.
    present = [8 if day % 3 == 0 else 9 for day in range(60)]
    present[40] = 7

    assert find(daily_counts_of(present, 9), [("refund", "id")]).empty


@pytest.mark.parametrize("find", [find_coverage_drops, find_coverage_shifts])
def test_a_real_outage_on_a_quiet_day_is_still_flagged(find):
    present = [9] * 60
    present[40] = 2

    flagged = find(daily_counts_of(present, 9), [("refund", "id")])

    assert list(flagged["event_date"]) == ["20260210"]


def test_a_busy_day_is_tested_against_the_median_day():
    # 462 records can tell 43% from a usual 53%. Every day weighs the same in the median, so the long run of busier,
    # slightly lower days doesn't move the usual coverage.
    present, total = [533] * 40 + [5000] * 34 + [199], [1000] * 40 + [10000] * 34 + [462]
    counts = daily_counts_of(present, 1).assign(total=total)

    assert list(find_coverage_drops(counts, [("refund", "id")])["event_date"]) == ["20260316"]


def test_a_three_week_outage_does_not_hide_itself_by_lowering_the_usual_coverage():
    present = [20] * 90
    present[30:50] = [8] * 20

    flagged = find_coverage_drops(daily_counts_of(present, 20), [("refund", "id")])

    assert len(flagged) == 20


def test_describes_coverage_drops_as_stretches():
    drops = pd.DataFrame(
        {
            "event_name": ["purchase"] * 3,
            "field_name": ["value", "value", "value"],
            "event_date": ["20210126", "20210127", "20210130"],
            "present": [2, 1, 0],
            "total": [10, 10, 5],
            "typical": [0.95, 0.95, 0.95],
        }
    )

    lines = describe_coverage_drops(drops, "purchase", {"value"})

    assert (
        "- value (typical daily coverage 95.0%, 22 missing records on these days): Jan 26, 2021 to Jan 27, 2021: 3 of 20 (15.0%); Jan 30, 2021: 0 of 5 (0.0%)"
        in lines
    )


def test_coverage_drops_ignore_dips_likely_by_chance_on_small_days():
    normal_days = [f"202101{day:02d}" for day in range(1, 21)]
    counts = pd.DataFrame(
        {
            "event_date": [*normal_days, "20210121", "20210122"],
            "event_name": ["e"] * 22,
            "field_name": ["x"] * 22,
            "present": [90] * 20 + [7, 700],
            "total": [100] * 20 + [10, 1000],
        }
    )

    drops = find_coverage_drops(counts, [("e", "x")])

    assert list(drops["event_date"]) == ["20210122"]


def test_flags_event_firing_more_than_the_event_it_requires():
    daily = pd.DataFrame(
        {
            "event_name": ["view_item_list", "select_item", "begin_checkout", "purchase"],
            "event_count": [10, 400, 100, 20],
            "event_date": ["20201201", "20201201", "20201201", "20201201"],
        }
    )
    dependencies = pd.DataFrame(
        {
            "event_name": ["select_item", "purchase"],
            "requires": ["view_item_list", "begin_checkout"],
        }
    )

    breaks = find_dependency_breaks(daily, dependencies)

    assert list(breaks["event_name"]) == ["select_item"]


def test_flags_dependency_break_on_one_day_even_when_totals_are_fine():
    daily = pd.DataFrame(
        {
            "event_date": ["20260120", "20260120", "20260122", "20260122"],
            "event_name": ["begin_checkout", "add_payment_info", "begin_checkout", "add_payment_info"],
            "event_count": [80, 108, 500, 60],
        }
    )
    dependencies = pd.DataFrame(
        {
            "event_name": ["add_payment_info"],
            "requires": ["begin_checkout"],
            "reason": ["payment details are entered during checkout"],
        }
    )

    breaks = find_dependency_breaks(daily, dependencies)

    assert list(breaks["event_date"]) == ["20260120"]
    assert list(breaks["event_count"]) == [108]
    assert list(breaks["required_count"]) == [80]


def test_dependency_check_ignores_small_overshoots_on_quiet_days():
    daily = pd.DataFrame(
        {
            "event_date": ["20260101", "20260101", "20260102", "20260102"],
            "event_name": ["purchase", "begin_checkout", "purchase", "begin_checkout"],
            "event_count": [3, 2, 10, 30],
        }
    )
    dependencies = pd.DataFrame(
        {"event_name": ["purchase"], "requires": ["begin_checkout"], "reason": ["checkout comes first"]}
    )

    assert find_dependency_breaks(daily, dependencies).empty


def test_dependency_check_ignores_one_stray_record_of_an_event_that_rarely_fires():
    days = [f"202601{day:02d}" for day in range(1, 21)]
    daily = pd.DataFrame(
        {
            "event_date": [day for day in days for _ in (0, 1)],
            "event_name": ["purchase", "begin_checkout"] * 20,
            "event_count": [0, 5] * 19 + [1, 0],
        }
    )
    dependencies = pd.DataFrame(
        {"event_name": ["purchase"], "requires": ["begin_checkout"], "reason": ["checkout comes first"]}
    )

    assert find_dependency_breaks(daily, dependencies).empty


def test_describes_dependency_break_with_ratio():
    breaks = pd.DataFrame(
        {
            "event_name": ["select_item"],
            "event_date": ["20201201"],
            "requires": ["view_item_list"],
            "reason": ["an item can only be selected from a list that was shown"],
            "event_count": [400],
            "required_count": [10],
            "event_total": [900],
            "required_total": [500],
        }
    )

    problem = describe_dependency_breaks(breaks, {}, "Dec 1, 2020")[0]

    assert "Over the whole data period select_item fired 900 times and view_item_list fired 500 times." in problem

    assert "select_item fired 40.0 times as often as view_item_list on those days." in problem
    assert "Used in, according to the tracking plan: select_item: not listed" in problem


def test_flags_most_events_sharing_one_item_count_above_one():
    counts = pd.DataFrame(
        {
            "event_name": ["add_to_cart", "add_to_cart", "begin_checkout", "begin_checkout"],
            "items_in_event": [12, 1, 1, 3],
            "events": [90, 10, 80, 20],
        }
    )

    repeated = find_repeated_item_counts(counts)

    assert list(repeated["event_name"]) == ["add_to_cart"]
    assert list(repeated["max_items"]) == [12]


def test_repeated_item_counts_say_none_when_every_event_checked_is_flagged():
    # Requirement: the line of events checked and not flagged never ends with nothing listed.
    repeated = pd.DataFrame(
        {
            "event_name": ["add_to_cart"],
            "items_in_event": [12],
            "events": [90],
            "total": [100],
            "share": [0.9],
            "max_items": [12],
        }
    )

    problem = describe_repeated_item_counts(repeated, {}, {"add_to_cart"}, "Nov 1, 2020 to Jan 31, 2021")[0]

    assert "Checked and not flagged: none." in problem


def test_describes_repeated_item_counts():
    repeated = pd.DataFrame(
        {
            "event_name": ["add_to_cart"],
            "items_in_event": [12],
            "events": [90],
            "total": [100],
            "share": [0.9],
            "max_items": [12],
        }
    )

    problem = describe_repeated_item_counts(repeated, {}, {"add_to_cart", "purchase"}, "Nov 1, 2020 to Jan 31, 2021")[0]

    assert "add_to_cart: 90 of 100 records with products (90.0%) carry exactly 12 products." in problem
    assert "Checked and not flagged: purchase." in problem
    assert "Data period: Nov 1, 2020 to Jan 31, 2021." in problem


def test_coverage_shifts_flag_the_start_of_a_lasting_drop():
    counts = pd.DataFrame(
        {
            "event_date": ["20201201", "20201202", "20201203", "20201204", "20201205"],
            "event_name": ["add_to_cart"] * 5,
            "field_name": ["quantity"] * 5,
            "present": [95, 95, 60, 60, 60],
            "total": [100, 100, 100, 100, 100],
        }
    )

    shifts = find_coverage_shifts(counts, [("add_to_cart", "quantity")], window=2)

    assert list(shifts["event_date"]) == ["20201203", "20201204"]


def test_describes_coverage_shifts():
    shifts = pd.DataFrame(
        {
            "event_name": ["add_to_cart"],
            "field_name": ["quantity"],
            "event_date": ["20201209"],
            "present": [57],
            "total": [100],
            "coverage": [0.57],
            "before": [0.886],
            "after": [0.58],
        }
    )

    lines = describe_coverage_shifts(shifts, "add_to_cart", {"quantity"})

    assert (
        "- quantity on Dec 9, 2020: 57 of 100 (57.0%), previous 7 days combined 88.6%, next day with data 58.0%, still more than 10 points below the previous 7 days combined"
        in lines
    )


def test_counts_of_one_are_written_in_the_singular():
    assert plural(1, "day") == "1 day"
    assert plural(0, "day") == "0 days"
    assert plural(2, "time") == "2 times"


def test_coverage_shifts_against_one_previous_day_say_day():
    shifts = pd.DataFrame(
        {
            "event_name": ["add_to_cart"],
            "field_name": ["quantity"],
            "event_date": ["20201209"],
            "present": [57],
            "total": [100],
            "coverage": [0.57],
            "before": [0.886],
            "after": [0.58],
        }
    )

    lines = describe_coverage_shifts(shifts, "add_to_cart", {"quantity"}, window=1)

    assert "previous 1 day with data combined" in lines[0]
    assert "previous 1 day combined 88.6%" in lines[1]


def test_describes_event_audit():
    results = {
        "missing_in_data": {"refund"},
        "not_in_plan": {"promo_click"},
        "deprecated_still_firing": set(),
    }

    problems = describe_event_audit(
        results, {"refund": "high"}, {"refund": "net revenue"}, "Nov 1, 2020 to Jan 31, 2021"
    )

    assert len(problems) == 2
    assert "Severity set by the tracking plan: High." in problems[0]
    assert "Events not in the plan: promo_click." in problems[1]


def test_type_mismatches_flag_values_sent_as_the_wrong_type():
    counts = pd.DataFrame(
        {
            "event_date": ["20201203", "20201201", "20201201", "20201202"],
            "event_name": ["purchase"] * 4,
            "field_name": ["transaction_id", "transaction_id", "value", "transaction_id"],
            "text_values": [5, 8, 0, 10],
            "number_values": [5, 2, 10, 0],
            "total": [10, 10, 10, 10],
        }
    )
    plan = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase"],
            "field_name": ["transaction_id", "value"],
            "type": ["string", "number"],
        }
    )

    mismatches = find_type_mismatches(counts, plan)

    assert list(mismatches["event_date"]) == ["20201201", "20201203"]
    assert list(mismatches["wrong_type"]) == [2, 5]


def test_describes_type_mismatches_with_stretches_and_mixed_days():
    mismatches = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201103"],
            "event_name": ["purchase"] * 3,
            "field_name": ["transaction_id"] * 3,
            "type": ["string"] * 3,
            "text_values": [0, 0, 6],
            "number_values": [10, 10, 4],
            "total": [10, 10, 10],
            "wrong_type": [10, 10, 4],
            "empty_values": [0, 0, 0],
        }
    )

    problems = describe_type_mismatches(
        mismatches, {("purchase", "transaction_id"): "order matching"}, "20201101", "20201103"
    )

    assert len(problems) == 1
    assert "Data period: Nov 1, 2020 to Nov 3, 2020." in problems[0]
    assert "Type set by the tracking plan: string. Some values arrived as: number." in problems[0]
    assert "- Nov 1, 2020 to Nov 3, 2020: 24 of 30 values (80.0%)" in problems[0]
    assert "Days when no value arrived as string:\n- Nov 1, 2020 to Nov 2, 2020\n" in problems[0]
    assert "- Nov 3, 2020: 4 of 10 as number" in problems[0]
    assert "Values with no content" not in problems[0]
    assert problems[0].endswith("(including any days the field had no values):\n- none")


def test_type_mismatches_list_the_days_with_no_wrong_values_and_count_empty_values_as_neither_type():
    mismatches = pd.DataFrame(
        {
            "event_date": ["20260103", "20260104"],
            "event_name": ["add_to_cart"] * 2,
            "field_name": ["quantity"] * 2,
            "type": ["number"] * 2,
            "text_values": [8, 3],
            "number_values": [0, 5],
            "total": [10, 8],
            "wrong_type": [8, 3],
            "empty_values": [2, 0],
        }
    )

    problems = describe_type_mismatches(mismatches, {}, "20260101", "20260106")

    assert "Days when no value arrived as number:\n- Jan 3, 2026\n" in problems[0]
    assert "Days when both types arrived:\n- Jan 4, 2026: 3 of 8 as string" in problems[0]
    assert "- Jan 3, 2026: 8 of 10" not in problems[0]
    assert "Values with no content on these days: 2." in problems[0]
    assert problems[0].endswith(
        "(including any days the field had no values):\n- Jan 1, 2026 to Jan 2, 2026\n- Jan 5, 2026 to Jan 6, 2026"
    )


def test_field_gaps_mark_fields_that_never_appear():
    required = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase"],
            "field_name": ["transaction_id", "transactionId"],
            "location": ["event_params", "event_params"],
            "measured_per": ["event", "event"],
        }
    )
    coverage = pd.DataFrame(
        {
            "event_name": ["purchase"],
            "field_name": ["transaction_id"],
            "location": ["event_params"],
            "measured_per": ["event"],
            "coverage_rate": [0.5],
        }
    )

    gaps = find_field_gaps(required, coverage)

    assert list(gaps["never_seen"]) == [False, True]
    assert list(gaps["coverage_rate"]) == [0.5, 0.0]


def test_linked_gaps_keep_only_pairs_missing_together_more_than_chance():
    co_missing = pd.DataFrame(
        {
            "event_name": ["purchase"] * 2,
            "field_a": ["value", "value"],
            "field_b": ["currency", "shipping_tier"],
            "missing_a": [179, 179],
            "missing_b": [179, 364],
            "missing_both": [179, 21],
            "total": [3756, 3756],
        }
    )

    linked = find_linked_gaps(co_missing)

    assert list(linked["field_b"]) == ["currency"]


def test_coverage_checks_return_empty_tables_when_no_fields_are_planned():
    counts = pd.DataFrame(columns=["event_date", "event_name", "field_name", "present", "total"])

    assert find_coverage_drops(counts, []).empty
    assert find_coverage_shifts(counts, []).empty


def test_coverage_checks_keep_the_same_field_on_different_events_apart():
    days = [f"202101{day:02d}" for day in range(1, 11)]
    counts = pd.DataFrame(
        {
            "event_date": days * 2,
            "event_name": ["purchase"] * 10 + ["add_to_cart"] * 10,
            "field_name": ["currency"] * 20,
            "present": [100] * 9 + [10] + [100] * 10,
            "total": [100] * 20,
        }
    )

    drops = find_coverage_drops(counts, [("purchase", "currency"), ("add_to_cart", "currency")])

    assert list(zip(drops["event_name"], drops["event_date"], strict=True)) == [("purchase", "20210110")]


def test_linked_gaps_use_each_pairs_own_total():
    co_missing = pd.DataFrame(
        {
            "event_name": ["purchase", "add_to_cart"],
            "field_a": ["value", "value"],
            "field_b": ["currency", "currency"],
            "missing_a": [50, 50],
            "missing_b": [50, 50],
            "missing_both": [50, 50],
            "total": [100, 10000],
        }
    )

    linked = find_linked_gaps(co_missing)

    assert dict(zip(linked["event_name"], linked["expected"], strict=True)) == {"purchase": 25.0, "add_to_cart": 0.25}


def test_coverage_dips_describe_fields_that_pass_overall_but_dropped_on_some_days():
    gaps = pd.DataFrame({"event_name": ["purchase"], "field_name": ["transaction_id"]})
    drops = pd.DataFrame(
        {
            "event_date": ["20210110", "20210110"],
            "event_name": ["purchase", "add_to_cart"],
            "field_name": ["transaction_id", "currency"],
            "present": [10, 20],
            "total": [100, 100],
            "typical": [0.99, 0.98],
        }
    )
    shifts = pd.DataFrame(
        columns=["event_date", "event_name", "field_name", "present", "total", "coverage", "before", "after"]
    )
    co_missing = pd.DataFrame(
        columns=["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both", "total", "expected"]
    )

    problems = describe_coverage_dips(
        gaps,
        {("add_to_cart", "currency"): "revenue by currency"},
        co_missing,
        drops,
        shifts,
        "Jan 1, 2021 to Jan 31, 2021",
        max_drop=0.15,
    )

    assert len(problems) == 1
    assert "Event: add_to_cart" in problems[0]
    assert "- currency (used in: revenue by currency)" in problems[0]
    assert "more than 15 percentage points below" in problems[0]
    assert "transaction_id" not in problems[0]


def test_coverage_dips_are_empty_when_every_drop_has_a_field_gap():
    gaps = pd.DataFrame({"event_name": ["purchase"], "field_name": ["value"]})
    drops = pd.DataFrame(
        {
            "event_date": ["20210110"],
            "event_name": ["purchase"],
            "field_name": ["value"],
            "present": [1],
            "total": [10],
            "typical": [0.99],
        }
    )
    shifts = pd.DataFrame(columns=["event_date", "event_name", "field_name"])

    assert describe_coverage_dips(gaps, {}, pd.DataFrame(), drops, shifts, "Jan 2021") == []


def test_events_with_any_plan_status_are_not_reported_as_not_in_the_plan():
    plan = pd.DataFrame(
        {
            "event_name": ["purchase", "view_promotion", "checkout_progress"],
            "status": ["active", "planned", "deprecated"],
        }
    )

    results = audit_events(plan, {"purchase", "view_promotion", "checkout_progress", "debug_click"})

    assert results["not_in_plan"] == {"debug_click"}
    assert results["missing_in_data"] == set()
    assert results["deprecated_still_firing"] == {"checkout_progress"}


def test_no_dependencies_means_no_breaks():
    daily = pd.DataFrame({"event_date": ["20260101"], "event_name": ["purchase"], "event_count": [5]})
    assert find_dependency_breaks(daily, None).empty


def test_field_gaps_use_the_coverage_of_the_planned_location():
    required = pd.DataFrame(
        {
            "event_name": ["purchase"],
            "field_name": ["transaction_id"],
            "location": ["ecommerce"],
            "measured_per": ["event"],
        }
    )
    coverage = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase"],
            "field_name": ["transaction_id", "transaction_id"],
            "location": ["event_params", "ecommerce"],
            "measured_per": ["event", "event"],
            "coverage_rate": [1.0, 0.6],
        }
    )

    gaps = find_field_gaps(required, coverage)

    assert list(gaps["coverage_rate"]) == [0.6]


def linked_pairs(totals: list[int]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "event_name": ["add_to_cart", "add_to_cart"],
            "field_a": ["value", "value"],
            "field_b": ["currency", "quantity"],
            "missing_a": [200, 180],
            "missing_b": [200, 150],
            "missing_both": [200, 150],
            "total": totals,
            "event_records": [1000, 1000],
            "expected": [10.0, 8.0],
        }
    )


def test_linked_pairs_say_when_a_pair_was_counted_only_on_records_with_products():
    lines = describe_linked_pairs(linked_pairs([1000, 900]), "add_to_cart", {"value"})

    assert "and currency: 200 (" in lines[0]
    assert "and quantity: 150 of the 900 add_to_cart records with products (" in lines[1]


def test_linked_pairs_say_it_even_when_the_only_pair_was_counted_on_records_with_products():
    lines = describe_linked_pairs(linked_pairs([1000, 900]).iloc[[1]], "add_to_cart", {"value"})

    assert "of the 900 add_to_cart records with products" in lines[0]


def test_linked_pairs_from_a_run_saved_before_pairs_had_a_total_still_describe():
    old_run = linked_pairs([1000, 900]).drop(columns=["total", "event_records"])

    lines = describe_linked_pairs(old_run, "add_to_cart", {"value"})

    assert len(lines) == 2
    assert "records with products" not in "".join(lines)


def test_empty_results_carry_every_column_the_app_reads():
    daily = pd.DataFrame({"event_date": ["20260101"], "event_name": ["purchase"], "event_count": [3]})
    counts = pd.DataFrame(columns=["event_date", "event_name", "field_name", "present", "total"])

    assert list(find_dependency_breaks(daily, None).columns) == RESULT_COLUMNS["dependency_breaks"]
    assert list(find_coverage_drops(counts, []).columns) == RESULT_COLUMNS["coverage_drops"]
    assert list(find_coverage_shifts(counts, []).columns) == RESULT_COLUMNS["coverage_shifts"]


def test_an_items_field_on_an_event_without_products_is_not_called_a_typo():
    gaps = pd.DataFrame(
        {
            "event_name": ["add_to_cart"],
            "field_name": ["item_id"],
            "location": ["items"],
            "coverage_rate": [0.0],
            "measured_per": ["event"],
            "never_seen": [True],
        }
    )
    co_missing = pd.DataFrame(
        columns=["event_name", "field_a", "field_b", "missing_a", "missing_b", "missing_both", "total"]
    )
    drops = pd.DataFrame(columns=["event_name", "field_name", "event_date", "present", "total", "typical"])

    problem = describe_field_gaps(gaps, {}, co_missing, drops)[0]

    assert "- item_id (location: items, measured per event; used in: not listed, no products to measure)" in problem
    assert "No add_to_cart record in the data period had any products" in problem
    assert "never appeared" not in problem
    assert "typo" not in problem


def test_no_data_message_says_when_the_data_has_no_records_at_all():
    from checks import no_data_message

    assert no_data_message("20201101", "20210131", None) == (
        "No records between Nov 1, 2020 and Jan 31, 2021. The data has no records with an event_date the audit can "
        "read (a date, or text like 20260105 or 2026-01-05)."
    )


def test_no_data_message_tells_dates_outside_the_data_to_move_and_dates_in_a_gap_to_pick_days_with_data():
    from checks import no_data_message

    covered = ("20201101", "20210131")

    assert no_data_message("20250101", "20250131", covered).endswith(
        "The data runs from Nov 1, 2020 to Jan 31, 2021: set the dates in Setup within that."
    )
    assert no_data_message("20201205", "20201220", covered).endswith(
        "The data runs from Nov 1, 2020 to Jan 31, 2021, with a gap over those dates: pick dates in Setup that have data."
    )


def test_the_terminal_summary_counts_days_with_no_data_at_all(capsys):
    import pickle

    from run_checks import SNAPSHOT, print_summary

    results = pickle.loads(SNAPSHOT.read_bytes())
    daily = results["daily_event_counts"]
    results["daily_event_counts"] = daily[~daily["event_date"].isin(["20201201", "20201202"])]

    print_summary(results)

    lines = capsys.readouterr().out.splitlines()
    assert "Days with no data at all: 2" in lines
    assert not any("event_date" in line for line in lines)
    assert any(line.startswith("Missing days while other events arrived: {") for line in lines)


@pytest.mark.parametrize(
    ("share", "below", "shown"),
    [
        (0.881, 0.99, 88.1),
        (0.9896, 0.99, 98.96),
        (0.98999, 0.99, 98.999),
        (0.4996, 0.5, 49.96),
        (0.99951, None, 99.95),
        (0.0004, None, 0.04),
        (1.0, None, 100.0),
        (0.0, 0.99, 0.0),
    ],
)
def test_a_percentage_never_reads_as_reaching_a_threshold_it_missed_or_as_all_or_none(share, below, shown):
    assert percent(share, below) == shown


def test_tickets_for_near_misses_show_the_miss():
    gaps = pd.DataFrame(
        [("purchase", "tax", "column", "event", 0.9896, False)],
        columns=["event_name", "field_name", "location", "measured_per", "coverage_rate", "never_seen"],
    )
    pairs = pd.DataFrame(columns=RESULT_COLUMNS["co_missing"])
    drops = pd.DataFrame(columns=RESULT_COLUMNS["coverage_drops"])
    low = pd.DataFrame([("20260105", "purchase", 4996, "Monday", 10000.0, 0.4996)], columns=RESULT_COLUMNS["low_days"])
    breaks = pd.DataFrame(
        [("purchase", "add_to_cart", "needs it", "20260105", 10400, 10000, 10400, 10000, 0.001)],
        columns=RESULT_COLUMNS["dependency_breaks"],
    )

    (gap,) = describe_field_gaps(gaps, {}, pairs, drops)
    (alone,) = describe_low_days_by_event(low, low.iloc[:0], {}, {}, {}, {}, "Jan 2026")
    (together,) = describe_low_days_together(low, {}, {}, {}, "Jan 2026", min_events=1)
    (dependency,) = describe_dependency_breaks(breaks, {}, "Jan 2026")

    assert "missing each field: 1.04%. Gap to threshold: 0.04 percentage points." in gap
    assert "all with coverage 98.96%:" in gap
    assert "49.96% of typical" in alone
    assert "purchase 49.96%" in together
    assert "purchase fired 1.04 times as often as add_to_cart" in dependency


def test_the_terminal_summary_counts_days_not_rows(capsys):
    import pickle

    from run_checks import SNAPSHOT, print_summary

    results = pickle.loads(SNAPSHOT.read_bytes())
    # Two events low on one day, and one on another: two low days.
    results["low_days"] = pd.DataFrame(
        {"event_date": ["20201224", "20201224", "20201225"], "event_name": ["purchase", "view_item", "purchase"]}
    )

    print_summary(results)

    assert "Low days: 2" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    ("typical", "shown"), [(54.0, "54"), (60.5, "60.5"), (123456.5, "123456.5"), (1234567.0, "1234567")]
)
def test_a_low_day_ticket_gives_the_typical_count_in_full_however_busy_the_event(typical, shown):
    low = pd.DataFrame([("20260105", "page_view", 3, "Monday", typical, 0.1)], columns=RESULT_COLUMNS["low_days"])

    (problem,) = describe_low_days_by_event(low, low.iloc[:0], {}, {}, {}, {}, "Jan 2026")

    # Claude may only use numbers as the check results give them, so a shortened one here is wrong in the ticket.
    assert f"3 events, typical {shown}, 10.0% of typical" in problem
