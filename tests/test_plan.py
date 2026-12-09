import pandas as pd
import pytest

import plan
import run_checks
from settings import DEFAULTS

EVENTS = "event_name,category,description,status,severity_if_missing,used_in\n"
FIELDS = "event_name,field_name,location,type,required,field_role,status,measured_per,used_in\n"


@pytest.fixture
def plan_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(plan, "PLAN_DIR", tmp_path)
    (tmp_path / "events.csv").write_text(EVENTS + "purchase,ecommerce,Order,active,high,revenue\n")
    return tmp_path


def test_unknown_field_type_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS + "add_to_cart,quantity,items,integer,yes,metric,active,event,units\n"
    )

    with pytest.raises(ValueError, match="type column has integer"):
        plan.load_field_plan()


def test_blank_required_value_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS + "purchase,value,event_params,number,,metric,active,event,revenue\n"
    )

    with pytest.raises(ValueError, match="required column has a blank cell"):
        plan.load_field_plan()


def test_same_field_in_two_locations_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS
        + "purchase,transaction_id,event_params,string,yes,id,active,event,orders\n"
        + "purchase,transaction_id,ecommerce,string,yes,id,active,event,orders\n"
    )

    with pytest.raises(ValueError, match=r"purchase\.transaction_id"):
        plan.load_field_plan()


def test_a_field_that_moved_can_keep_its_old_row_as_deprecated(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS
        + "purchase,transaction_id,ecommerce,string,yes,id,active,event,orders\n"
        + "purchase,transaction_id,event_params,string,yes,id,deprecated,event,old orders\n"
    )

    assert len(plan.load_field_plan()) == 2
    assert plan.load_field_uses() == {("purchase", "transaction_id"): "orders"}


def test_unknown_event_status_stops_with_a_clear_message(plan_folder):
    (plan_folder / "events.csv").write_text(EVENTS + "purchase,ecommerce,Order,live,high,revenue\n")

    with pytest.raises(ValueError, match="status column has live"):
        plan.load_events_plan()


def test_blank_used_in_is_left_out_instead_of_nan(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS
        + "purchase,value,event_params,number,yes,metric,active,event,\n"
        + "purchase,currency,event_params,string,yes,dimension,active,event,revenue\n"
    )

    assert plan.load_field_uses() == {("purchase", "currency"): "revenue"}


def test_holiday_without_observed_places_shows_just_its_name(plan_folder):
    (plan_folder / "calendar.csv").write_text("date,name,observed\n20201225,Christmas Day,\n20201226,Boxing Day,UK\n")

    assert plan.load_holidays() == {"20201225": "Christmas Day", "20201226": "Boxing Day: UK"}


def test_locations_must_fit_the_data_source():
    fields = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase"],
            "location": ["event_params", "column"],
            "field_name": ["value", "tax"],
            "type": ["number", "number"],
        }
    )

    with pytest.raises(ValueError, match="location column, which the bigquery source"):
        plan.check_locations(fields, "bigquery")
    with pytest.raises(ValueError, match="location event_params, which the duckdb source"):
        plan.check_locations(fields, "duckdb")


def test_ga4_plan_with_an_unknown_column_stops_with_a_clear_message():
    fields = pd.DataFrame(
        {
            "event_name": ["session_start", "purchase", "purchase"],
            "location": ["device", "ecommerce", "ecommerce"],
            "field_name": ["screen_size", "purchase_revenu", "old_revenue"],
            "type": ["string", "number", "number"],
            "status": ["active", "active", "deprecated"],
        }
    )
    schema = {"device.category": "STRING", "ecommerce.purchase_revenue": "FLOAT64"}

    with pytest.raises(ValueError, match=r"purchase\.purchase_revenu .* session_start\.screen_size") as error:
        plan.check_ga4_columns(fields, schema)
    assert "old_revenue" not in str(error.value)


def test_ga4_plan_with_an_odd_event_name_stops_with_a_clear_message():
    fields = pd.DataFrame(
        {"event_name": ["add to cart"], "location": ["event_params"], "field_name": ["value"], "type": ["number"]}
    )

    with pytest.raises(ValueError, match="not plain names: add to cart"):
        plan.check_locations(fields, "bigquery")


def test_blank_dependency_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_dependencies.csv").write_text("event_name,requires,reason\npurchase,,checkout first\n")

    with pytest.raises(ValueError, match="requires column has a blank cell"):
        plan.load_dependencies()


def test_only_items_fields_can_be_measured_per_product(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS + "purchase,country,geo,string,yes,dimension,active,product,orders\n"
    )

    with pytest.raises(ValueError, match=r"purchase\.country"):
        plan.load_field_plan()


def test_blank_event_names_stop_with_a_clear_message(plan_folder):
    (plan_folder / "events.csv").write_text(
        EVENTS + ",ecommerce,Order,active,high,revenue\n,ecommerce,Order,active,high,revenue\n"
    )

    with pytest.raises(ValueError, match="event_name column has a blank cell"):
        plan.load_events_plan()


def test_missing_column_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_fields.csv").write_text(
        "event_name,field_name,location,type,required,status,used_in\n"
        "purchase,value,event_params,number,yes,active,revenue\n"
    )

    with pytest.raises(ValueError, match="is missing columns: measured_per"):
        plan.load_field_plan()


def test_a_plan_mistake_stops_the_audit_before_any_query(plan_folder, monkeypatch):
    (plan_folder / "events.csv").write_text(EVENTS + "purchase,ecommerce,Order,Active,high,revenue\n")

    def no_queries(sql):
        raise AssertionError("BigQuery was queried before the plan was checked")

    monkeypatch.setattr(run_checks, "run_query", no_queries)
    monkeypatch.setattr(run_checks, "load_settings", lambda: DEFAULTS | {"source": "bigquery"})

    with pytest.raises(ValueError, match="status column has Active"):
        run_checks.run_all_checks()


GA4_SETTINGS = DEFAULTS | {"table": "project.dataset.events_*", "start_date": "20201101", "end_date": "20210131"}


def test_a_column_the_export_lacks_stops_the_audit_after_only_the_schema_query(plan_folder, monkeypatch):
    (plan_folder / "event_fields.csv").write_text(
        FIELDS + "purchase,purchase_revenu,ecommerce,number,yes,metric,active,event,revenue\n"
    )
    queries = []

    def schema_only(sql):
        queries.append(sql)
        if "INFORMATION_SCHEMA" not in sql:
            raise AssertionError("A data query ran before the plan's columns were checked")
        return pd.DataFrame({"field_path": ["ecommerce.purchase_revenue"], "data_type": ["FLOAT64"]})

    monkeypatch.setattr(run_checks, "run_query", schema_only)
    monkeypatch.setattr(run_checks, "load_settings", lambda: GA4_SETTINGS)

    with pytest.raises(ValueError, match=r"no column ecommerce\.purchase_revenu"):
        run_checks.run_all_checks()
    assert len(queries) == 1


def test_no_export_tables_in_the_date_range_stops_with_a_clear_message(monkeypatch):
    monkeypatch.setattr(run_checks, "run_query", lambda sql: pd.DataFrame(columns=["field_path", "data_type"]))

    with pytest.raises(ValueError, match=r"No tables match project\.dataset\.events_"):
        run_checks.ga4_schema(GA4_SETTINGS)


def test_every_plan_file_has_a_check():
    assert set(plan.PLAN_CHECKS) == set(plan.REQUIRED_COLUMNS)


def test_a_calendar_missing_a_column_stops_with_a_clear_message(plan_folder):
    (plan_folder / "calendar.csv").write_text("date,name\n20201225,Christmas Day\n")

    with pytest.raises(ValueError, match=r"calendar\.csv is missing columns: observed"):
        plan.load_holidays()


def test_a_calendar_date_not_written_yyyymmdd_stops_with_a_clear_message(plan_folder):
    (plan_folder / "calendar.csv").write_text("date,name,observed\n2020-12-25,Christmas Day,\n")

    with pytest.raises(ValueError, match="date column has 2020-12-25"):
        plan.load_holidays()


def test_no_calendar_means_no_holidays(plan_folder):
    assert plan.load_holidays() == {}


def test_a_bad_calendar_stops_the_audit_before_any_query(plan_folder, monkeypatch):
    (plan_folder / "event_fields.csv").write_text(FIELDS)
    (plan_folder / "calendar.csv").write_text("date,name\n20201225,Christmas Day\n")

    def no_queries(sql):
        raise AssertionError("BigQuery was queried before the plan was checked")

    monkeypatch.setattr(run_checks, "run_query", no_queries)
    monkeypatch.setattr(run_checks, "load_settings", lambda: GA4_SETTINGS)

    with pytest.raises(ValueError, match=r"calendar\.csv is missing columns"):
        run_checks.run_all_checks()
