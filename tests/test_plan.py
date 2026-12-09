import pytest

import plan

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
