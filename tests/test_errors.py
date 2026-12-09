"""Errors from BigQuery and DuckDB reach the app as messages, not tracebacks."""

import duckdb
import pytest
from google.api_core.exceptions import NotFound
from google.auth.exceptions import DefaultCredentialsError

import bq
import plan
import run_duck
from settings import DEFAULTS


class FailingClient:
    """Stands in for bigquery.Client, failing the way a mistyped dataset does."""

    def __init__(self, project):
        pass

    def query(self, sql):
        raise NotFound("Dataset project:dataset was not found")


def test_a_bigquery_error_is_shown_as_a_message(monkeypatch):
    monkeypatch.setattr(bq.bigquery, "Client", FailingClient)

    with pytest.raises(ValueError, match="BigQuery could not run the query: 404 Dataset project:dataset was not found"):
        bq.run_query("SELECT 1")


def test_no_bigquery_login_is_shown_as_a_message(monkeypatch):
    def no_login(project):
        raise DefaultCredentialsError("Your default credentials were not found")

    monkeypatch.setattr(bq.bigquery, "Client", no_login)

    with pytest.raises(ValueError, match="credentials were not found"):
        bq.run_query("SELECT 1")


def test_a_database_that_is_not_duckdb_is_shown_as_a_message(tmp_path, monkeypatch):
    (tmp_path / "shop.duckdb").write_bytes(b"not a database")
    monkeypatch.setattr(run_duck, "ROOT", tmp_path)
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
