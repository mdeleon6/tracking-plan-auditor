import duckdb
import pandas as pd

import duck
from checks import find_type_mismatches

EVENT, ID, TIER = "order's", 'id "v2"', "customer's tier"


def shop_with_awkward_names(date_sql: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.sql(
        f"CREATE TABLE {duck.name(EVENT)} AS SELECT * FROM (VALUES ({date_sql}, 'A1', NULL), ({date_sql}, '', 'x')) "
        f"AS t(event_date, {duck.name(ID)}, {duck.name(TIER)})"
    )
    con.sql("CREATE TABLE users AS SELECT 1 AS id")
    return con


def test_names_with_quotes_and_dates_stored_as_text_or_timestamps():
    for date_sql in ["DATE '2026-01-05'", "TIMESTAMP '2026-01-05 23:59:00'", "'20260105'", "'2026-01-05'"]:
        con = shop_with_awkward_names(date_sql)
        fields = [(EVENT, ID), (EVENT, TIER)]

        daily = duck.daily_event_counts(con, "20260101", "20260131")
        coverage = duck.daily_coverage(con, fields, "20260101", "20260131")
        pairs = duck.co_missing(con, EVENT, [ID, TIER], "20260101", "20260131")

        assert daily.values.tolist() == [["20260105", EVENT, 2]], date_sql
        assert coverage[["present", "total"]].values.tolist() == [[1, 2], [1, 2]], date_sql
        assert pairs[["missing_a", "missing_b", "missing_both"]].values.tolist() == [[1, 1, 0]], date_sql


def test_field_coverage_skips_events_with_no_rows_in_the_date_range():
    con = shop_with_awkward_names("DATE '2026-01-05'")

    coverage = duck.field_coverage(con, [(EVENT, TIER)], "20250101", "20250131")

    assert coverage.empty
    assert set(coverage.columns) == {"event_name", "field_name", "location", "coverage_rate", "measured_per"}


def test_value_types_catch_text_in_number_fields_and_numbers_in_text_fields():
    con = duckdb.connect()
    con.sql(
        "CREATE TABLE purchase AS SELECT * FROM (VALUES "
        "(DATE '2026-01-05', '12.50', 1001, '00042'), (DATE '2026-01-05', 'N/A', 1002, 'T7'), (DATE '2026-01-05', NULL, 1003, '')) "
        "AS t(event_date, price, transaction_id, order_ref)"
    )
    plan = pd.DataFrame(
        {
            "event_name": ["purchase"] * 3,
            "field_name": ["price", "transaction_id", "order_ref"],
            "type": ["number", "string", "string"],
        }
    )

    counts = duck.value_types(
        con, list(zip(plan["event_name"], plan["field_name"], plan["type"], strict=True)), "20260101", "20260131"
    )
    mismatches = find_type_mismatches(counts, plan)

    assert dict(zip(mismatches["field_name"], mismatches["wrong_type"], strict=True)) == {
        "price": 1,
        "transaction_id": 3,
    }


def test_not_a_number_is_no_number_whether_it_arrived_as_text_or_in_a_number_column():
    con = duckdb.connect()
    con.sql(
        "CREATE TABLE purchase AS SELECT DATE '2026-01-05' AS event_date, * FROM (VALUES "
        "('12.50', 1.5::DOUBLE), ('NaN', 'NaN'::DOUBLE), ('Infinity', 2), (' 7 ', 3), (NULL, -('NaN'::DOUBLE))) AS t(price, tax)"
    )
    dates = ("20260101", "20260131")

    counts = duck.value_types(con, [("purchase", "price", "number"), ("purchase", "tax", "number")], *dates)
    coverage = duck.field_coverage(con, [("purchase", "price"), ("purchase", "tax")], *dates)
    daily = duck.daily_coverage(con, [("purchase", "tax")], *dates)

    # Sent as text, NaN and Infinity are words where the plan expects a number, like N/A: filled, with the wrong type.
    types = counts.set_index("field_name")[["text_values", "number_values"]]
    assert types.loc["price"].tolist() == [2, 2]
    # In a number column, NaN is what a failed calculation leaves: no value, so the field is missing.
    assert types.loc["tax"].tolist() == [0, 3]
    assert dict(zip(coverage["field_name"], coverage["coverage_rate"], strict=True)) == {"price": 0.8, "tax": 0.6}
    assert daily["present"].tolist() == [3]


def test_a_day_when_every_value_has_the_wrong_type_is_counted():
    con = duckdb.connect()
    con.sql(
        "CREATE TABLE purchase AS SELECT * FROM (VALUES (DATE '2026-01-05', 'oops'), (DATE '2026-01-05', 'N/A'), "
        "(DATE '2026-01-06', '2')) AS t(event_date, price)"
    )

    counts = duck.value_types(con, [("purchase", "price", "number")], "20260101", "20260131")

    assert counts[["event_date", "text_values", "number_values"]].values.tolist() == [
        ["20260105", 2, 0],
        ["20260106", 0, 1],
    ]


def test_a_table_is_an_event_however_its_event_date_column_is_capitalized():
    con = duckdb.connect()
    con.sql("CREATE TABLE purchase AS SELECT DATE '2026-01-05' AS EVENT_DATE, 'T1' AS transaction_id")
    con.sql("CREATE TABLE refund AS SELECT '01/07/2026' AS Event_Date")

    daily = duck.daily_event_counts(con, "20260101", "20260131")

    assert duck.event_tables(con) == ["purchase", "refund"]
    assert daily.values.tolist() == [["20260105", "purchase", 1]]
    assert duck.unreadable_dates(con) == {"refund": 1}
