"""Errors from BigQuery and DuckDB reach the app as messages, not tracebacks."""

import duckdb
import pytest
from google.api_core.exceptions import Forbidden, NotFound
from google.auth.exceptions import DefaultCredentialsError

import bq
import plan
import run_duck
from ai_tickets import describe_all
from checks import unreadable_dates_message
from describe import add_unreadable_dates
from settings import DEFAULTS


class FailingClient:
    """Stands in for bigquery.Client, failing the way a mistyped dataset does."""

    def __init__(self, project):
        pass

    def query(self, sql):
        raise NotFound("Dataset project:dataset was not found")


def test_a_bigquery_error_is_shown_as_a_message(monkeypatch):
    monkeypatch.setattr(bq.bigquery, "Client", FailingClient)

    with pytest.raises(
        ValueError, match=r"BigQuery could not run the query: Dataset project:dataset was not found\. Check the table"
    ):
        bq.run_query("SELECT 1")


def test_a_bigquery_job_error_shows_only_what_went_wrong(monkeypatch):
    class DeniedClient(FailingClient):
        def query(self, sql):
            # As a failed query job raises it: the request URL, BigQuery's list of problems, then its job footer.
            denied = "Access Denied: Dataset p:no_such_dataset: Permission bigquery.tables.list denied"
            raise Forbidden(
                f"GET https://bigquery.googleapis.com/bigquery/v2/projects/p/queries/abc?location=US: {denied}"
                "\n\nLocation: US\nJob ID: abc\n",
                errors=[{"reason": "accessDenied", "message": denied}, {"reason": "accessDenied", "message": denied}],
            )

    monkeypatch.setattr(bq.bigquery, "Client", DeniedClient)

    with pytest.raises(ValueError) as caught:
        bq.run_query("SELECT 1")

    assert str(caught.value) == (
        "BigQuery could not run the query: Access Denied: Dataset p:no_such_dataset: "
        "Permission bigquery.tables.list denied. Check the table, billing project and your login."
    )


def test_a_bigquery_error_without_a_list_of_problems_loses_its_url_and_job_footer(monkeypatch):
    class TimedOutClient(FailingClient):
        def query(self, sql):
            raise NotFound(
                "GET https://bigquery.googleapis.com/x: Not found: Job p:US.abc\n\nLocation: US\nJob ID: abc\n"
            )

    monkeypatch.setattr(bq.bigquery, "Client", TimedOutClient)

    with pytest.raises(ValueError) as caught:
        bq.run_query("SELECT 1")

    assert str(caught.value).startswith("BigQuery could not run the query: Not found: Job p:US.abc. Check")


def test_a_quick_query_waits_only_its_timeout_and_says_when_bigquery_cant_be_reached(monkeypatch):
    # Requirement: a query a page load makes (see last_run.bigquery_data_version) gives up after its timeout, instead of
    # BigQuery's retries of up to 10 minutes, and says BigQuery couldn't be reached rather than raising a traceback.
    asked = {}

    class SlowJob:
        def result(self, **limits):
            asked["result"] = limits
            raise TimeoutError()

    class OfflineClient(FailingClient):
        def query(self, sql, **limits):
            asked["query"] = limits
            return SlowJob()

    monkeypatch.setattr(bq, "load_settings", lambda: DEFAULTS | {"billing_project": "my-project"})
    monkeypatch.setattr(bq.bigquery, "Client", OfflineClient)

    with pytest.raises(ValueError) as caught:
        bq.run_query("SELECT 1", timeout=10)

    assert str(caught.value) == (
        "BigQuery could not be reached: no answer in time. Check your connection, then try again."
    )
    for limits in (asked["query"], asked["result"]):
        assert limits["timeout"] == 10
        assert limits["retry"].timeout == 10  # Retries stop within the timeout too.
        assert limits["job_retry"] is None  # A failed query isn't run again from the start.


def test_no_bigquery_login_is_shown_as_a_message(monkeypatch):
    def no_login(project):
        raise DefaultCredentialsError("Your default credentials were not found")

    monkeypatch.setattr(bq.bigquery, "Client", no_login)

    with pytest.raises(ValueError, match="credentials were not found"):
        bq.run_query("SELECT 1")


def test_a_database_that_is_not_duckdb_is_shown_as_a_message(tmp_path, monkeypatch):
    (tmp_path / "shop.duckdb").write_bytes(b"not a database")
    monkeypatch.setattr(run_duck, "APP_FOLDER", tmp_path)
    monkeypatch.setattr(run_duck, "load_settings", lambda: DEFAULTS | {"database": "shop.duckdb"})

    with pytest.raises(ValueError, match="Could not open the database at"):
        run_duck.connect()


def small_shop(tmp_path, monkeypatch, fields: str, events: tuple[str, ...] = ("purchase",)) -> None:
    """A DuckDB shop with a purchase table and a users table (no event_date), and a plan for it."""
    database = tmp_path / "shop.duckdb"
    with duckdb.connect(str(database)) as con:
        con.sql(
            "CREATE TABLE purchase AS SELECT * FROM (VALUES (DATE '2026-01-05', 1.5), (DATE '2026-01-06', 2.0)) AS t(event_date, tax)"
        )
        con.sql("CREATE TABLE users AS SELECT 'US' AS country")
    (tmp_path / "events.csv").write_text(
        "event_name,category,description,status,severity_if_missing,used_in\n"
        + "".join(f"{event},ecommerce,Order,active,high,revenue\n" for event in events)
    )
    (tmp_path / "event_fields.csv").write_text(
        "event_name,field_name,location,type,required,field_role,status,measured_per,used_in\n" + fields
    )
    monkeypatch.setattr(plan, "PLAN_DIR", tmp_path)
    monkeypatch.setattr(
        run_duck,
        "load_settings",
        lambda: (
            DEFAULTS | {"source": "duckdb", "database": str(database), "start_date": "20260101", "end_date": "20260131"}
        ),
    )


def test_duckdb_columns_match_ignoring_case_and_tables_without_events_are_skipped(tmp_path, monkeypatch):
    small_shop(
        tmp_path,
        monkeypatch,
        "purchase,Tax,column,number,yes,metric,active,event,revenue\n"
        "users,country,column,string,yes,dimension,active,event,geo\n",
        events=("purchase", "users"),
    )

    results = run_duck.run_all_checks_duckdb()

    assert results["field_gaps"].empty
    assert results["type_mismatches"].empty


def test_duckdb_event_tables_match_the_plan_ignoring_case(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "Purchase,tax,column,number,yes,metric,active,event,revenue\n", ("Purchase",))

    results = run_duck.run_all_checks_duckdb()

    assert results["events"]["missing_in_data"] == set()
    assert results["events"]["not_in_plan"] == set()
    assert set(results["daily_event_counts"]["event_name"]) == {"Purchase"}
    assert results["field_gaps"].empty


def test_two_plan_events_that_are_one_duckdb_table_stop_with_a_clear_message(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "", ("purchase", "Purchase"))

    with pytest.raises(ValueError, match="Purchase, purchase, which DuckDB reads from the same table"):
        run_duck.run_all_checks_duckdb()


def test_a_duckdb_query_error_is_shown_as_a_message(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n")

    def broken(*args):
        raise duckdb.BinderException("Referenced column not found")

    monkeypatch.setattr(run_duck.duck, "field_coverage", broken)

    with pytest.raises(ValueError, match=r"DuckDB could not run the checks: .*Referenced column not found"):
        run_duck.run_all_checks_duckdb()


def test_duckdb_dates_with_no_data_say_which_dates_the_data_covers(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n")
    shop_settings = run_duck.load_settings()
    monkeypatch.setattr(
        run_duck, "load_settings", lambda: shop_settings | {"start_date": "20201101", "end_date": "20210131"}
    )

    with pytest.raises(ValueError) as caught:
        run_duck.run_all_checks_duckdb()

    assert str(caught.value) == (
        "No records between Nov 1, 2020 and Jan 31, 2021. "
        "The data runs from Jan 5, 2026 to Jan 6, 2026: set the dates in Setup within that."
    )


def test_duckdb_event_dates_that_arent_days_are_left_out_of_the_dates_the_data_covers(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n")
    with duckdb.connect(str(tmp_path / "shop.duckdb")) as con:
        con.sql("CREATE TABLE refund AS SELECT * FROM (VALUES ('01/05/2026'), (''), ('20261399')) AS t(event_date)")
    shop_settings = run_duck.load_settings()
    monkeypatch.setattr(
        run_duck, "load_settings", lambda: shop_settings | {"start_date": "20201101", "end_date": "20210131"}
    )

    with pytest.raises(ValueError, match=r"The data runs from Jan 5, 2026 to Jan 6, 2026: set the dates"):
        run_duck.run_all_checks_duckdb()


def test_duckdb_data_with_no_readable_event_dates_says_so(tmp_path):
    database = tmp_path / "odd.duckdb"
    with duckdb.connect(str(database)) as con:
        con.sql("CREATE TABLE refund AS SELECT * FROM (VALUES ('01/05/2026'), ('')) AS t(event_date)")
        assert run_duck.duck.data_dates(con) is None


@pytest.mark.parametrize(
    ("project", "problem"),
    [
        ("", r"^Enter the billing project: .* Fix it in Setup, or as billing_project in settings\.toml\.$"),
        ("  ", r"^Enter the billing project: .* Fix it in Setup, or as billing_project in settings\.toml\.$"),
        # Written into settings.toml by hand with quotes inside, as happened when "" was typed into Setup.
        (
            '""',
            r"^The billing project '\"\"' isn't a Google Cloud project ID: .* Fix it in Setup, or as billing_project in settings\.toml\.$",
        ),
    ],
)
def test_a_bigquery_run_without_a_valid_billing_project_says_to_fix_it(monkeypatch, project, problem):
    monkeypatch.setattr(bq, "load_settings", lambda: DEFAULTS | {"billing_project": project})
    monkeypatch.setattr(bq.bigquery, "Client", None)  # Never reached: the message comes before any query.

    with pytest.raises(ValueError, match=problem):
        bq.run_query("SELECT 1")


def test_duckdb_event_tables_with_no_rows_say_the_data_has_none(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n")
    with duckdb.connect(str(tmp_path / "shop.duckdb")) as con:
        con.sql("DELETE FROM purchase")

    with pytest.raises(ValueError) as caught:
        run_duck.run_all_checks_duckdb()

    assert str(caught.value) == (
        "No records between Jan 1, 2026 and Jan 31, 2026. "
        "The data has no records at all: its event tables are empty, or it has none."
    )


def test_duckdb_rows_without_readable_dates_still_say_the_dates_cant_be_read(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n")
    with duckdb.connect(str(tmp_path / "shop.duckdb")) as con:
        con.sql("DELETE FROM purchase")
        con.sql("CREATE TABLE refund AS SELECT * FROM (VALUES ('01/05/2026')) AS t(event_date)")

    with pytest.raises(ValueError, match=r"The data has no records with an event_date the audit can read"):
        run_duck.run_all_checks_duckdb()


def test_has_rows_counts_any_event_tables_row_whatever_its_date(tmp_path):
    with duckdb.connect(str(tmp_path / "odd.duckdb")) as con:
        assert not run_duck.duck.has_rows(con)  # No event tables at all.
        con.sql("CREATE TABLE refund AS SELECT * FROM (VALUES ('01/05/2026')) AS t(event_date)")
        con.sql("CREATE TABLE empty_one (event_date VARCHAR)")
        assert run_duck.duck.has_rows(con)
        con.sql("DELETE FROM refund")
        assert not run_duck.duck.has_rows(con)


def add_dated_refunds(tmp_path, dates: list[str | None]) -> None:
    """Add a Refund table whose event_date is text, with one row for each date given."""
    with duckdb.connect(str(tmp_path / "shop.duckdb")) as con:
        con.sql("CREATE TABLE Refund (event_date VARCHAR)")
        con.executemany("INSERT INTO Refund VALUES (?)", [(date,) for date in dates])


def test_every_way_of_writing_a_day_the_audit_reads_is_counted_on_that_day(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n", ("refund",))
    (tmp_path / "event_fields.csv").write_text(
        "event_name,field_name,location,type,required,field_role,status,measured_per,used_in\n"
    )
    same_day = [
        "2026-01-05",
        "2026-01-5",
        "2026-1-5",
        "2026/01/05",
        "2026/1/5",
        "20260105",
        "20260105.0",
        "20260105.00",
    ]
    # What follows the day (spaces, a time, a time zone, a stray comma) doesn't change which day it is.
    same_day += [" 2026-01-05 ", "2026-01-05,", "2026-01-05Z", "2026-01-05+00:00", "2026-01-05\t10:30"]
    same_day += ["2026-01-05 23:59:59", "2026-01-05T10:30:00Z", "20260105T103000Z", "20260105103000"]
    add_dated_refunds(tmp_path, same_day)

    results = run_duck.run_all_checks_duckdb()

    daily = results["daily_event_counts"]
    refunds = daily[daily["event_name"] == "refund"]
    assert list(zip(refunds["event_date"], refunds["event_count"], strict=True)) == [("20260105", 17)]
    assert results["unreadable_dates"] == {}


def test_records_whose_date_cant_be_read_are_left_out_and_counted_not_dropped_silently(tmp_path, monkeypatch):
    small_shop(
        tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n", ("purchase", "refund")
    )
    # Blank, month or day first unclear, days that don't exist, a timestamp in seconds, and a day with a digit too many.
    unclear = [None, "", "01/07/2026", "2026-01-99", "2026-02-30", "1767571200", "2026-01-055"]
    add_dated_refunds(tmp_path, ["2026-01-05", *unclear])

    results = run_duck.run_all_checks_duckdb()

    daily = results["daily_event_counts"]
    refunds = daily[daily["event_name"] == "refund"]
    assert list(zip(refunds["event_date"], refunds["event_count"], strict=True)) == [("20260105", 1)]
    assert results["unreadable_dates"] == {"refund": 7}


def test_dates_in_a_float_column_are_unreadable_as_it_cant_hold_them_exactly(tmp_path):
    with duckdb.connect(str(tmp_path / "shop.duckdb")) as con:
        con.sql("CREATE TABLE refund AS SELECT CAST(20260105 AS FLOAT) AS event_date")

        # Read as a number, the stored value is Jan 4: the record would be counted on a day it didn't happen.
        assert run_duck.duck.unreadable_dates(con) == {"refund": 1}


def test_tickets_say_when_an_events_records_were_left_out_for_their_dates(tmp_path, monkeypatch):
    small_shop(
        tmp_path,
        monkeypatch,
        "purchase,tax,column,number,yes,metric,active,event,revenue\n",
        ("purchase", "refund", "add_to_cart"),
    )
    add_dated_refunds(tmp_path, ["01/07/2026"] * 500)

    problems = describe_all(run_duck.run_all_checks_duckdb())

    # 500 refunds exist, so a ticket saying only that refund never arrived would blame the tracking for a date format.
    never_received = {text.split("Event: ")[1].splitlines()[0]: text for text in problems["events"]}
    assert "can't be read as a day: refund 500. These records exist" in never_received["refund"]
    # add_to_cart really never arrived, so its ticket has nothing to add.
    assert "can't be read" not in never_received["add_to_cart"]
    # A day no event arrived could hold any of the records left out.
    assert "Event: all events" in problems["missing_days"][0]
    assert "refund 500" in problems["missing_days"][0]


@pytest.mark.parametrize(
    ("problem", "named"),
    [
        ("Event: refund", True),
        ("Affected: purchase, refund.", True),
        ("Event: all events", True),
        ("Event: refund_request", False),
        ("Event: partial_refund", False),
        ("Event: purchase", False),
    ],
)
def test_the_left_out_records_are_only_added_to_problems_about_their_event(problem, named):
    described = add_unreadable_dates(problem, {"refund": 6})

    assert described.startswith(problem)
    assert ("refund 6." in described) is named
    assert add_unreadable_dates(problem, {}) == problem


def test_dates_with_no_data_also_say_which_records_have_no_readable_date(tmp_path, monkeypatch):
    small_shop(
        tmp_path, monkeypatch, "purchase,tax,column,number,yes,metric,active,event,revenue\n", ("purchase", "refund")
    )
    add_dated_refunds(tmp_path, ["01/07/2026"])
    shop_settings = run_duck.load_settings()
    monkeypatch.setattr(
        run_duck, "load_settings", lambda: shop_settings | {"start_date": "20201101", "end_date": "20210131"}
    )

    with pytest.raises(
        ValueError, match=r"set the dates in Setup within that\. No check counts 1 record .*: refund 1\."
    ):
        run_duck.run_all_checks_duckdb()


def test_the_unreadable_dates_message_names_each_event_and_how_many():
    message = unreadable_dates_message({"refund": 1200, "purchase": 34})

    assert message.startswith(
        "No check counts 1,234 records in the database, as the event_date isn't a day the audit can read: "
        "purchase 34, refund 1,200. These events can look lower, or missing, without them."
    )


def test_a_duckdb_audit_reports_no_missing_days_for_a_deprecated_event_that_stopped(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "", ("purchase",))
    with (tmp_path / "events.csv").open("a") as plan_file:
        plan_file.write("refund,ecommerce,Old refund,deprecated,low,\n")
    add_dated_refunds(tmp_path, ["2026-01-05"])

    results = run_duck.run_all_checks_duckdb()

    assert results["missing_days"] == {}
    assert results["events"]["deprecated_still_firing"] == {"refund"}


def test_a_duckdb_wrong_type_ticket_says_the_field_is_a_column(tmp_path, monkeypatch):
    small_shop(tmp_path, monkeypatch, "purchase,tax,column,string,yes,metric,active,event,revenue\n")

    (problem,) = describe_all(run_duck.run_all_checks_duckdb())["type_mismatches"]

    # Only GA4 has event_params, so a ticket naming them would send the reader to a place DuckDB data doesn't have.
    assert "Field: tax (location: column; used in: revenue)" in problem
