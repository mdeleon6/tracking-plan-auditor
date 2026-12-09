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
            "event_name": ["session_start", "purchase"],
            "location": ["device", "ecommerce"],
            "field_name": ["screen_size", "purchase_revenu"],
            "type": ["string", "number"],
        }
    )

    with pytest.raises(ValueError, match=r"purchase\.purchase_revenu .* session_start\.screen_size"):
        plan.check_locations(fields, "bigquery")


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
