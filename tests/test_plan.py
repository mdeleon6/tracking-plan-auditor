import io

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
            "required": ["yes", "yes"],
            "status": ["active", "active"],
        }
    )

    with pytest.raises(ValueError, match=r"uses a location BigQuery data doesn't have: column\. These are DuckDB"):
        plan.check_locations(fields, "bigquery")
    with pytest.raises(
        ValueError,
        match=r"a location DuckDB data doesn't have: event_params\. .* In Setup, set the DuckDB tracking plan folder",
    ):
        plan.check_locations(fields, "duckdb")


def test_ga4_plan_with_an_unknown_column_stops_with_a_clear_message():
    fields = pd.DataFrame(
        {
            "event_name": ["session_start", "purchase", "purchase"],
            "location": ["device", "ecommerce", "ecommerce"],
            "field_name": ["screen_size", "purchase_revenu", "old_revenue"],
            "type": ["string", "number", "number"],
            "required": ["yes", "yes", "yes"],
            "status": ["active", "active", "deprecated"],
        }
    )
    schema = {"device.category": {"STRING"}, "ecommerce.purchase_revenue": {"FLOAT64"}}

    with pytest.raises(ValueError, match=r"purchase\.purchase_revenu .* session_start\.screen_size") as error:
        plan.check_ga4_columns(fields, schema)
    assert "old_revenue" not in str(error.value)


def test_ga4_plan_with_an_odd_event_name_stops_with_a_clear_message():
    fields = pd.DataFrame(
        {
            "event_name": ["add to cart"],
            "location": ["event_params"],
            "field_name": ["value"],
            "type": ["number"],
            "required": ["yes"],
            "status": ["active"],
        }
    )

    with pytest.raises(ValueError, match="not plain names: 'add to cart'"):
        plan.check_locations(fields, "bigquery")


def test_fields_the_audit_never_reads_cannot_stop_it():
    # An optional items field the export lacks, a deprecated param with a legacy name, and a planned field
    # in a location this source doesn't have: none is queried, so none may stop the audit.
    fields = pd.DataFrame(
        {
            "event_name": ["purchase", "purchase", "purchase"],
            "location": ["items", "event_params", "column"],
            "field_name": ["item_variant", "old-param", "tax"],
            "type": ["string", "string", "number"],
            "required": ["no", "yes", "yes"],
            "status": ["active", "deprecated", "planned"],
        }
    )

    plan.check_locations(fields, "bigquery")
    plan.check_ga4_columns(fields, {"items.quantity": {"INT64"}})


def test_an_optional_event_params_field_is_still_name_checked_since_its_type_is_queried():
    fields = pd.DataFrame(
        {
            "event_name": ["purchase"],
            "location": ["event_params"],
            "field_name": ["coupon code"],
            "type": ["string"],
            "required": ["no"],
            "status": ["active"],
        }
    )

    with pytest.raises(ValueError, match="not plain names: 'coupon code'"):
        plan.check_locations(fields, "bigquery")


def test_only_columns_of_the_event_row_may_be_dotted_paths():
    fields = pd.DataFrame(
        {
            "event_name": ["session_start", "purchase"],
            "location": ["top_level", "items"],
            "field_name": ["traffic_source.medium", "item_params.key"],
            "type": ["string", "string"],
            "required": ["yes", "yes"],
            "status": ["active", "active"],
        }
    )

    with pytest.raises(ValueError, match=r"not plain names: 'item_params\.key'\. Use"):
        plan.check_locations(fields, "bigquery")


def test_a_stray_space_in_a_name_is_visible_in_the_message():
    fields = pd.DataFrame(
        {
            "event_name": ["page_view"],
            "location": ["event_params"],
            "field_name": ["page_location "],
            "type": ["string"],
            "required": ["yes"],
            "status": ["active"],
        }
    )

    with pytest.raises(ValueError, match="not plain names: 'page_location '"):
        plan.check_locations(fields, "bigquery")


def test_a_missing_plan_file_stops_with_a_clear_message(plan_folder):
    with pytest.raises(ValueError, match=r"has no event_fields\.csv"):
        plan.load_field_plan()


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
    monkeypatch.setattr(
        run_checks,
        "load_settings",
        lambda: DEFAULTS | {"source": "bigquery", "start_date": "20201101", "end_date": "20210131"},
    )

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
        return pd.DataFrame(
            {"field_path": ["ecommerce.purchase_revenue"], "data_type": ["FLOAT64"], "in_range": [True]}
        )

    monkeypatch.setattr(run_checks, "run_query", schema_only)
    monkeypatch.setattr(run_checks, "load_settings", lambda: GA4_SETTINGS)

    with pytest.raises(ValueError, match=r"no column ecommerce\.purchase_revenu"):
        run_checks.run_all_checks()
    assert len(queries) == 1


def test_the_events_check_uses_the_daily_counts_and_pays_for_no_query_of_its_own(plan_folder, monkeypatch):
    # Requirement: which events arrived is read from the daily counts the audit already has, so a GA4 audit never
    # pays for a second scan to find the same events.
    (plan_folder / "events.csv").write_text(
        EVENTS + "purchase,ecommerce,Order,active,high,revenue\nrefund,x,y,active,,\n"
    )
    (plan_folder / "event_fields.csv").write_text(
        FIELDS + "purchase,purchase_revenue,ecommerce,number,yes,metric,active,event,revenue\n"
    )

    def bigquery(sql):
        if "INFORMATION_SCHEMA" in sql:
            return pd.DataFrame(
                {"field_path": ["ecommerce.purchase_revenue"], "data_type": ["FLOAT64"], "in_range": [True]}
            )
        if "ORDER BY event_count DESC" in sql:
            raise AssertionError("a second query was paid for to find the events that arrived")
        if "COUNT(*) AS event_count" in sql:
            return pd.DataFrame(
                {
                    "event_date": ["20201101", "20201102"],
                    "event_name": ["purchase", "debug_click"],
                    "event_count": [2, 1],
                }
            )
        if "items_in_event" in sql:
            return pd.DataFrame(columns=["event_name", "items_in_event", "events"])
        if "param_keys" in sql:
            return pd.DataFrame(columns=["event_name", "field_name", "coverage_rate"])
        if "AS present" in sql:
            return pd.DataFrame(columns=["event_date", "event_name", "field_name", "present", "total"])
        if "coverage_rate" in sql:
            return pd.DataFrame(
                {
                    "event_name": ["purchase"],
                    "field_name": ["purchase_revenue"],
                    "location": ["ecommerce"],
                    "coverage_rate": [1.0],
                }
            )
        raise AssertionError(f"unexpected query: {sql}")

    monkeypatch.setattr(run_checks, "run_query", bigquery)
    monkeypatch.setattr(run_checks, "load_settings", lambda: GA4_SETTINGS)

    events = run_checks.run_all_checks()["events"]

    assert events == {"missing_in_data": {"refund"}, "not_in_plan": {"debug_click"}, "deprecated_still_firing": set()}


def test_settings_saved_during_a_run_dont_change_it(tmp_path, monkeypatch):
    import bq
    import settings

    copy = tmp_path / "settings.toml"
    copy.write_text(settings.SETTINGS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    started = settings.load_settings()

    def audit(values: dict) -> dict:
        """Save other settings partway through, as another tab's Setup could, then read them as later queries do."""
        changed = values | {"billing_project": "another-project", "table": "other.dataset.events_*"}
        copy.write_text(settings.settings_text(changed), encoding="utf-8")
        return {"read": settings.load_settings(), "query": bq.fill_settings("SELECT 1 FROM `{table}`")}

    monkeypatch.setattr(run_checks, "audit", audit)

    seen = run_checks.run_all_checks()

    assert seen["read"] == started
    assert seen["query"] == f"SELECT 1 FROM `{started['table']}`"
    assert settings.load_settings()["billing_project"] == "another-project"  # Read from the file again after the run.


def test_no_export_tables_in_the_date_range_stops_with_a_clear_message(monkeypatch):
    # No tables at all, or only the newest table, outside the dates: either way there is nothing to audit.
    nothing = pd.DataFrame(columns=["field_path", "data_type", "in_range"])
    only_newest = pd.DataFrame({"field_path": ["platform"], "data_type": ["STRING"], "in_range": [False]})

    export_days = pd.DataFrame({"first_day": ["20210201"], "last_day": ["20210430"]})

    for rows in (nothing, only_newest):

        def metadata(sql, rows=rows):
            return export_days if "first_day" in sql else rows

        monkeypatch.setattr(run_checks, "run_query", metadata)
        with pytest.raises(ValueError) as caught:
            run_checks.ga4_schema(GA4_SETTINGS)
        assert str(caught.value) == (
            "No tables match project.dataset.events_* between Nov 1, 2020 and Jan 31, 2021. "
            "Its daily tables run from Feb 1, 2021 to Apr 30, 2021: set the dates in Setup within that."
        )


def test_no_export_tables_in_the_date_range_still_says_so_when_the_export_dates_cant_be_read(monkeypatch):
    nothing = pd.DataFrame(columns=["field_path", "data_type", "in_range"])

    def metadata(sql):
        if "first_day" in sql:
            raise ValueError("BigQuery could not run the query: quota exceeded.")
        return nothing

    monkeypatch.setattr(run_checks, "run_query", metadata)

    with pytest.raises(ValueError) as caught:
        run_checks.ga4_schema(GA4_SETTINGS)
    assert str(caught.value) == (
        "No tables match project.dataset.events_* between Nov 1, 2020 and Jan 31, 2021. "
        "Check the table and the dates in Setup."
    )


def test_an_export_with_no_daily_tables_says_to_check_the_table(monkeypatch):
    nothing = pd.DataFrame(columns=["field_path", "data_type", "in_range"])
    no_days = pd.DataFrame({"first_day": [None], "last_day": [None]})
    monkeypatch.setattr(run_checks, "run_query", lambda sql: no_days if "first_day" in sql else nothing)

    with pytest.raises(ValueError, match=r"No daily tables match project\.dataset\.events_\*\. Check the table"):
        run_checks.ga4_schema(GA4_SETTINGS)


def test_the_schema_keeps_every_type_a_column_has_across_tables_in_lower_case(monkeypatch):
    rows = pd.DataFrame(
        {
            "field_path": ["stream_id", "stream_id", "Platform"],
            "data_type": ["INT64", "STRING", "STRING"],
            "in_range": [True, False, True],
        }
    )
    monkeypatch.setattr(run_checks, "run_query", lambda sql: rows)

    assert run_checks.ga4_schema(GA4_SETTINGS) == {"stream_id": {"INT64", "STRING"}, "platform": {"STRING"}}


def test_values_like_na_are_read_as_written_and_only_empty_cells_are_blank():
    content = b"date,name,observed\n20201126,Thanksgiving,NA\n20201225,Christmas Day,\n"

    calendar = plan.read_plan_csv(io.BytesIO(content), "calendar.csv")

    assert calendar["observed"].iloc[0] == "NA"
    assert pd.isna(calendar["observed"].iloc[1])


def test_an_unclosed_quote_is_reported_as_unreadable_not_as_extra_cells():
    content = b'event_name,status\npurchase,"active\n'

    with pytest.raises(ValueError, match="can't be read as a CSV file") as error:
        plan.read_plan_csv(io.BytesIO(content), "events.csv")
    assert "commas" not in str(error.value)


def test_a_blank_calendar_date_says_the_date_is_missing(plan_folder):
    (plan_folder / "calendar.csv").write_text("date,name,observed\n,Christmas Day,\n")

    with pytest.raises(ValueError, match=r"date column has a blank cell\. Fill it in on every row"):
        plan.load_holidays()


def test_a_plan_file_that_cant_be_read_as_written_stops_with_a_clear_message():
    # Each shows as a message in Setup and on Results, not a traceback, and names the file.
    cases = {
        b"": "events.csv is empty",
        b"event_name,status\npurchase,active\nrefund,active,extra\n": "more cells than the header",
        "event_name,status\nNoël,active\n".encode("latin-1"): "isn't saved as UTF-8",
    }
    for content, message in cases.items():
        with pytest.raises(ValueError, match=message):
            plan.read_plan_csv(io.BytesIO(content), "events.csv")


def test_an_extra_cell_in_the_first_row_is_refused_not_shifted():
    # pandas would read this as event_name=Order, status=active, with "purchase" moved into the row labels.
    content = b"event_name,description,status\npurchase,Order, completed,active\n"

    with pytest.raises(ValueError, match="more cells than the header"):
        plan.read_plan_csv(io.BytesIO(content), "events.csv")


def test_every_plan_file_has_a_check():
    assert set(plan.PLAN_CHECKS) == set(plan.REQUIRED_COLUMNS)


def test_a_calendar_missing_a_column_stops_with_a_clear_message(plan_folder):
    (plan_folder / "calendar.csv").write_text("date,name\n20201225,Christmas Day\n")

    with pytest.raises(ValueError, match=r"calendar\.csv is missing columns: observed"):
        plan.load_holidays()


@pytest.mark.parametrize(
    "written",
    ["2020-12-25", "20202512", "20210229"],
    ids=["not YYYYMMDD", "day and month swapped", "no such day"],
)
def test_a_calendar_date_that_isnt_a_real_day_written_yyyymmdd_stops_with_a_clear_message(plan_folder, written):
    # Requirement: a date that isn't a real day written YYYYMMDD would match no day, so its holiday would be left out
    # of the tickets without a word; it stops with a message naming it instead.
    (plan_folder / "calendar.csv").write_text(f"date,name,observed\n{written},Christmas Day,\n")

    with pytest.raises(ValueError, match=f"date column has {written}. Write each date as a real day, YYYYMMDD"):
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


def test_an_event_name_with_spaces_around_it_stops_with_a_clear_message(plan_folder):
    (plan_folder / "events.csv").write_text(EVENTS + "purchase ,ecommerce,Order,active,high,revenue\n")

    with pytest.raises(ValueError, match="event_name column has spaces around 'purchase '"):
        plan.load_events_plan()


def fields_plan(*rows: tuple[str, str, str]) -> pd.DataFrame:
    """A field plan with active, required rows of (event_name, location, field_name)."""
    return pd.DataFrame(
        {
            "event_name": [row[0] for row in rows],
            "field_name": [row[2] for row in rows],
            "location": [row[1] for row in rows],
            "type": ["string"] * len(rows),
            "required": ["yes"] * len(rows),
            "status": ["active"] * len(rows),
            "measured_per": ["event"] * len(rows),
            "used_in": ["orders"] * len(rows),
        }
    )


def test_two_spellings_of_one_column_count_as_the_same_field():
    same_column = [
        fields_plan(("purchase", "geo", "Country"), ("purchase", "geo", "country")),
        fields_plan(("purchase", "device", "device_category"), ("purchase", "device", "category")),
        fields_plan(("purchase", "column", "Tax"), ("purchase", "column", "tax")),
        fields_plan(("purchase", "event_params", "transaction_id"), ("purchase", "ecommerce", "transaction_id")),
    ]
    for fields in same_column:
        with pytest.raises(ValueError, match="lists these active fields more than once"):
            plan.check_field_plan(fields)


def test_event_params_keys_differing_in_case_are_different_fields():
    # Param keys are data, and data is case-sensitive, so these are two keys.
    plan.check_field_plan(fields_plan(("purchase", "event_params", "Coupon"), ("purchase", "event_params", "coupon")))


def test_a_dependency_on_an_event_not_in_the_plan_stops_the_audit_before_any_query(plan_folder, monkeypatch):
    (plan_folder / "event_fields.csv").write_text(FIELDS)
    (plan_folder / "event_dependencies.csv").write_text(
        "event_name,requires,reason\npurchase,begin_chekout,checkout first\n"
    )

    def no_queries(sql):
        raise AssertionError("BigQuery was queried before the plan was checked")

    monkeypatch.setattr(run_checks, "run_query", no_queries)
    monkeypatch.setattr(run_checks, "load_settings", lambda: GA4_SETTINGS)

    with pytest.raises(ValueError, match=r"names events that aren't in events\.csv: begin_chekout"):
        run_checks.run_all_checks()


def test_two_holidays_on_one_date_keep_both_labels(plan_folder):
    (plan_folder / "calendar.csv").write_text(
        "date,name,observed\n20201225,Christmas Day,\n20201225,Regional festival,Region A\n"
    )

    assert plan.load_holidays() == {"20201225": "Christmas Day; Regional festival: Region A"}


def test_rows_shifted_by_an_extra_cell_are_refused_whatever_pandas_makes_of_the_row_labels(tmp_path):
    # With a whole-number first column, pandas labels the shifted rows 1, 2, ... as if nothing were wrong.
    path = tmp_path / "events.csv"
    path.write_text(
        "id,event_name,status,severity_if_missing,used_in\n1,purchase,active,high,revenue, AOV\n2,refund,active,high,net\n"
    )

    with pytest.raises(ValueError, match="line 2 has more cells than the header"):
        plan.read_plan_csv(path, "events.csv")


def test_a_trailing_comma_is_named_as_the_cause():
    content = io.BytesIO(b"event_name,status\npurchase,active,\n")

    with pytest.raises(ValueError, match="line 2 ends with an extra comma"):
        plan.read_plan_csv(content, "events.csv")


def test_a_file_the_csv_reader_cant_read_is_shown_as_a_message():
    with pytest.raises(ValueError, match="can't be read as a CSV file"):
        # A cell longer than the csv module allows (131,072 characters by default).
        content = b'event_name,status\n"' + b"x" * 200_000 + b'",active\n'
        plan.read_plan_csv(io.BytesIO(content), "events.csv")


def test_an_excel_byte_order_mark_is_not_part_of_the_first_column_name():
    frame = plan.read_plan_csv(io.BytesIO(b"\xef\xbb\xbfevent_name,status\npurchase,active\n"), "events.csv")

    assert list(frame.columns) == ["event_name", "status"]


def test_an_unknown_severity_stops_with_a_clear_message(plan_folder):
    (plan_folder / "events.csv").write_text(EVENTS + "refund,ecommerce,Refund,active,N/A,net revenue\n")

    with pytest.raises(ValueError, match="severity_if_missing column has N/A"):
        plan.load_events_plan()


def test_a_dependency_on_a_deprecated_event_stops_with_a_clear_message():
    events = pd.DataFrame({"event_name": ["purchase", "begin_checkout_v1"], "status": ["active", "deprecated"]})
    dependencies = pd.DataFrame({"event_name": ["purchase"], "requires": ["begin_checkout_v1"], "reason": ["x"]})

    with pytest.raises(ValueError, match=r"aren't active in events\.csv: begin_checkout_v1"):
        plan.check_dependency_events(dependencies, events)


def test_a_dependency_listed_twice_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_dependencies.csv").write_text(
        "event_name,requires,reason\npurchase,begin_checkout,checkout first\npurchase,begin_checkout,again\n"
    )

    with pytest.raises(ValueError, match="more than once: purchase requires begin_checkout"):
        plan.load_dependencies()


def test_a_dependency_without_a_reason_stops_with_a_clear_message(plan_folder):
    (plan_folder / "event_dependencies.csv").write_text("event_name,requires,reason\npurchase,begin_checkout,\n")

    with pytest.raises(ValueError, match="reason column has a blank cell"):
        plan.load_dependencies()


def test_active_fields_for_an_event_not_in_the_plan_stop_with_a_clear_message():
    events = pd.DataFrame({"event_name": ["purchase"], "status": ["active"]})
    fields = fields_plan(("purchse", "event_params", "transaction_id"))

    with pytest.raises(ValueError, match="active fields for events that aren't in events"):
        plan.check_field_events(fields, events)
    plan.check_field_events(fields.assign(status="deprecated"), events)


def test_a_plan_folder_needs_events_and_fields(tmp_path):
    (tmp_path / "event_fields.csv").write_text(FIELDS, encoding="utf-8")

    with pytest.raises(ValueError, match=r"has no events\.csv"):
        plan.check_plan_folder(tmp_path, "bigquery")


def test_a_plan_folder_is_checked_across_its_files(tmp_path):
    (tmp_path / "events.csv").write_text(EVENTS + "purchase,shop,Bought,active,high,revenue\n", encoding="utf-8")
    (tmp_path / "event_fields.csv").write_text(
        FIELDS + "purchse,value,event_params,number,yes,metric,active,event,revenue\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match=r"aren't in events\.csv: purchse"):
        plan.check_plan_folder(tmp_path, "bigquery")


def test_a_duckdb_plan_folder_cant_list_events_that_differ_only_in_case(tmp_path):
    (tmp_path / "events.csv").write_text(
        EVENTS + "purchase,shop,Bought,active,high,revenue\nPurchase,shop,Bought,active,high,revenue\n",
        encoding="utf-8",
    )
    (tmp_path / "event_fields.csv").write_text(
        FIELDS + "purchase,tax,column,number,yes,metric,active,event,revenue\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match=r"events\.csv lists Purchase, purchase, which DuckDB reads from the same"):
        plan.check_plan_folder(tmp_path, "duckdb")


def test_event_names_made_of_digits_are_read_as_names():
    content = b"event_name,status,severity_if_missing,used_in\n404,active,high,x\n500,active,low,y\n"

    events = plan.read_plan_csv(io.BytesIO(content), "events.csv")

    assert list(events["event_name"]) == ["404", "500"]
    plan.check_events_plan(events)
    plan.check_event_case(events)  # Raised AttributeError when the names were read as numbers.


@pytest.mark.parametrize("source", ["bigquery", "duckdb"])
def test_dates_ending_after_the_last_fully_listed_day_stop_the_audit_before_any_query(monkeypatch, source):
    def no_queries(*args):
        raise AssertionError("data was read before the dates were checked")

    monkeypatch.setattr(run_checks, "run_query", no_queries)
    monkeypatch.setattr(run_checks, "run_all_checks_duckdb", no_queries)
    monkeypatch.setattr(
        run_checks,
        "load_settings",
        lambda: DEFAULTS | {"source": source, "start_date": "20201101", "end_date": "29991231"},
    )

    with pytest.raises(ValueError, match=r"end on Dec 31, 2999, after .*, the last fully listed day"):
        run_checks.run_all_checks()
