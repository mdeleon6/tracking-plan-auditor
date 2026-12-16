"""Render the app pages without a browser and check they show without errors."""

import pickle
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import settings

ROOT = Path(__file__).parent.parent
SNAPSHOT = ROOT / "demo" / "results.pkl"


def render_results(results: dict) -> AppTest:
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60)
    page.session_state["results"] = results
    return page.run()


def test_results_page_shows_a_saved_run():
    results = pickle.loads(SNAPSHOT.read_bytes())

    page = render_results(results)

    assert not page.exception
    assert "Required fields below 99%" in [heading.value for heading in page.subheader]


def test_results_page_shows_a_run_saved_before_settings_were_stored():
    results = pickle.loads(SNAPSHOT.read_bytes())
    del results["settings"]

    assert not render_results(results).exception


def test_setup_page_explains_a_bad_threshold(tmp_path, monkeypatch):
    bad = tmp_path / "settings.toml"
    bad.write_text(
        settings.SETTINGS_PATH.read_text(encoding="utf-8").replace("alpha = 0.05", "alpha = 5"), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", bad)

    page = AppTest.from_file(str(ROOT / "app_pages" / "setup.py"), default_timeout=60).run()

    assert not page.exception
    assert "alpha in settings.toml" in page.error[0].value


def test_every_ticket_group_has_a_label_and_a_draft_prefix():
    from ai_tickets import PREFIXES, describe_all

    groups = set(describe_all(pickle.loads(SNAPSHOT.read_bytes())))
    tickets = AppTest.from_file(str(ROOT / "app_pages" / "tickets.py"), default_timeout=60)
    tickets.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())

    assert groups == set(PREFIXES)
    assert not tickets.run().exception
    options = tickets.segmented_control[0].options
    assert len(options) == len(groups)
    assert "Coverage dips" in options


def test_pages_ask_for_a_new_run_when_a_saved_run_is_too_old_to_read():
    results = pickle.loads(SNAPSHOT.read_bytes())
    results["co_missing"] = results["co_missing"].drop(columns=["expected"])

    for name in ("results", "tickets"):
        page = AppTest.from_file(str(ROOT / "app_pages" / f"{name}.py"), default_timeout=60)
        page.session_state["results"] = results
        page.run()
        assert not page.exception
        assert "co_missing has no expected. Run the audit again." in page.error[0].value


def test_pages_show_a_run_saved_before_pairs_carried_their_own_total():
    results = pickle.loads(SNAPSHOT.read_bytes())
    results["co_missing"] = results["co_missing"].drop(columns=["total"])

    assert not render_results(results).exception
    tickets = AppTest.from_file(str(ROOT / "app_pages" / "tickets.py"), default_timeout=60)
    tickets.session_state["results"] = results
    assert not tickets.run().exception


def setup_page_with_settings_copy(tmp_path, monkeypatch) -> tuple[AppTest, Path]:
    copy = tmp_path / "settings.toml"
    copy.write_text(settings.SETTINGS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    return AppTest.from_file(str(ROOT / "app_pages" / "setup.py"), default_timeout=60).run(), copy


def save_settings(page: AppTest) -> AppTest:
    return next(button for button in page.button if button.label == "Save settings").click().run()


def change_billing_project(page: AppTest) -> None:
    next(box for box in page.text_input if box.label == "Billing project").input("another-project")


def test_setup_refuses_a_table_the_scans_cant_read(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")

    next(box for box in page.text_input if box.label == "GA4 export table").input("project.dataset.events_20210131")
    page = save_settings(page)

    assert not page.exception
    assert "must name the dataset and end in *" in page.error[0].value
    assert copy.read_text(encoding="utf-8") == before


def test_setup_explains_a_settings_file_it_cant_save(tmp_path, monkeypatch):
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)

    def locked(self, *args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "write_text", locked)
    change_billing_project(page)
    page = save_settings(page)

    assert not page.exception
    assert "settings.toml couldn't be saved" in page.error[0].value


def test_results_page_shows_items_fields_without_products_apart_from_never_seen_fields():
    results = pickle.loads(SNAPSHOT.read_bytes())
    gaps = results["field_gaps"]
    extra = gaps.iloc[:2].assign(
        field_name=["test_items_field", "test_param"],
        location=["items", "event_params"],
        coverage_rate=0.0,
        never_seen=True,
    )
    results["field_gaps"] = pd.concat([gaps, extra], ignore_index=True)

    page = render_results(results)

    assert not page.exception
    shown = page.dataframe[0].value
    item = shown[shown["field_name"] == "test_items_field"].iloc[0]
    param = shown[shown["field_name"] == "test_param"].iloc[0]
    assert item["no_products"] and not item["never_seen"]
    assert param["never_seen"] and not param["no_products"]


def test_results_page_shows_how_many_times_chance_each_pair_went_missing_strongest_first():
    import json

    results = pickle.loads(SNAPSHOT.read_bytes())

    page = render_results(results)

    assert not page.exception
    shown = page.dataframe[1]
    times = list(shown.value["times"])
    assert times == sorted(times, reverse=True)
    first = shown.value.iloc[0]
    assert first["times"] == pytest.approx(450 / 35.576247, rel=1e-6)
    assert "chance" not in shown.value.columns
    assert json.loads(shown.proto.columns)["times"]["type_config"]["format"] == "%.1f\u00d7"
    assert any(
        caption.value.startswith("Every pair listed went missing on the same records far more often than chance")
        and "at the 0.05 level" in caption.value
        for caption in page.caption
    )


def test_results_page_says_no_pair_went_missing_together_beyond_chance_when_none_did():
    results = pickle.loads(SNAPSHOT.read_bytes())
    results["co_missing"] = results["co_missing"].iloc[0:0]

    page = render_results(results)

    assert not page.exception
    assert any(
        message.value == "No two required fields went missing on the same records more often than chance allows."
        for message in page.success
    )
    assert not any(caption.value.startswith("Every pair listed") for caption in page.caption)


def test_results_page_lists_the_dates_each_event_had_no_data():
    results = pickle.loads(SNAPSHOT.read_bytes())
    results["missing_days"] = {"purchase": {"20260210", "20260211", "20260212", "20260301"}, "refund": set()}

    page = render_results(results)

    assert not page.exception
    missing = next(table.value for table in page.dataframe if "From" in table.value.columns)
    assert missing.to_dict("records") == [
        {"Event": "purchase", "From": pd.Timestamp("2026-02-10"), "To": pd.Timestamp("2026-02-12"), "Days": 3},
        {"Event": "purchase", "From": pd.Timestamp("2026-03-01"), "To": pd.Timestamp("2026-03-01"), "Days": 1},
    ]


def saved_run_file(content: bytes, inputs: str = "other inputs") -> Path:
    """Write a saved run's file, named as one made with the given inputs' fingerprint."""
    import last_run

    last_run.RUNS.mkdir(exist_ok=True)
    path = last_run.run_file(inputs, "saved")
    path.write_bytes(content)
    return path


def test_saving_settings_drops_a_run_it_cant_check_and_an_unreadable_saved_run(tmp_path, monkeypatch):
    import last_run

    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    saved = saved_run_file(b"a saved run", last_run.inputs_fingerprint())

    change_billing_project(page)
    page = save_settings(page)

    assert not page.exception
    assert "results" not in page.session_state
    assert not saved.exists()


def test_saving_unchanged_settings_keeps_the_run_and_its_drafts(tmp_path, monkeypatch):
    import last_run

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_bytes()
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    saved = saved_run_file(b"a saved run", last_run.inputs_fingerprint())

    page = save_settings(page)

    assert not page.exception
    assert "results" in page.session_state
    assert saved.read_bytes() == b"a saved run"
    assert copy.read_bytes() == before
    assert page.success[0].value == "No changes to save. The last run is kept."


def test_saving_unchanged_settings_without_a_run_just_says_nothing_changed(tmp_path, monkeypatch):
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)

    page = save_settings(page)

    assert page.success[0].value == "No changes to save."


def test_setup_stops_the_date_picker_before_days_still_loading(tmp_path, monkeypatch):
    from datetime import date, timedelta

    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)

    # By default the last fully listed day is 4 days before today.
    assert page.date_input[0].max == date.today() - timedelta(days=4)


def days_ago_box(page: AppTest):
    return next(box for box in page.number_input if box.label == "Last fully listed day: days before today")


def test_a_later_last_complete_day_lets_later_dates_be_picked_before_saving(tmp_path, monkeypatch):
    from datetime import date, timedelta

    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)

    page = days_ago_box(page).set_value(1).run()

    assert page.date_input[0].max == date.today() - timedelta(days=1)
    yesterday = date.today() - timedelta(days=1)
    assert page.caption[0].value == f"Last fully listed day: {yesterday:%b} {yesterday.day}, {yesterday.year}"


def test_an_earlier_last_complete_day_moves_saved_dates_back_and_saves_them_that_way(tmp_path, monkeypatch):
    from datetime import date, timedelta

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    latest_now = date.today() - timedelta(days=4)
    text = copy.read_text(encoding="utf-8")
    copy.write_text(
        text.replace('bigquery_end_date = "20210131"', f'bigquery_end_date = "{latest_now:%Y%m%d}"'), encoding="utf-8"
    )
    page = page.run()

    page = days_ago_box(page).set_value(8).run()

    latest = date.today() - timedelta(days=8)
    assert page.date_input[0].value == (date(2020, 11, 1), latest)
    assert "after the last fully listed day, so they are moved back to end by it." in page.info[0].value

    page = save_settings(page)

    assert not page.error
    saved = settings.load_settings()
    assert (saved["last_complete_days_ago"], saved["bigquery_end_date"]) == (8, f"{latest:%Y%m%d}")


def test_an_earlier_last_complete_day_saves_when_only_the_other_sources_dates_are_too_late(tmp_path, monkeypatch):
    # DuckDB's dates aren't shown while BigQuery is picked, so they can't block saving BigQuery's settings.
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    text = copy.read_text(encoding="utf-8").replace('duckdb_end_date = "20260331"', 'duckdb_end_date = "29991231"')
    copy.write_text(text, encoding="utf-8")
    page = page.run()
    days_ago_box(page).set_value(31)

    page = save_settings(page)

    assert not page.exception
    assert not page.error
    assert settings.load_settings()["last_complete_days_ago"] == 31


def test_setup_moves_the_other_sources_late_dates_back_to_the_latest_day_and_says_so(tmp_path, monkeypatch):
    from datetime import date, timedelta

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    text = copy.read_text(encoding="utf-8").replace('duckdb_start_date = "20260101"', 'duckdb_start_date = "29990101"')
    copy.write_text(text.replace('duckdb_end_date = "20260331"', 'duckdb_end_date = "29991231"'), encoding="utf-8")

    page = choose_duckdb(page.run())

    latest = date.today() - timedelta(days=4)
    assert not page.exception
    assert page.date_input[0].value == (latest, latest)
    assert page.info[0].value == (
        "The DuckDB dates saved start on Jan 1, 2999, after the last fully listed day, so both are moved back to one "
        "day on or before it. Pick an earlier start date."
    )

    text_box(page, "DuckDB database file").input(str(make_database(tmp_path)))
    page = save_settings(page)

    assert not page.error
    assert settings.load_settings()["duckdb_end_date"] == f"{latest:%Y%m%d}"


def test_setup_keeps_the_last_complete_day_from_1_to_365_days_ago(tmp_path, monkeypatch):
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)

    assert (days_ago_box(page).min, days_ago_box(page).max) == (1, 365)


def test_setup_refuses_bigquery_without_a_billing_project(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    next(box for box in page.text_input if box.label == "Billing project").input("  ")

    page = save_settings(page)

    assert not page.exception
    assert page.error[0].value == "Enter the billing project: the Google Cloud project charged for the queries."
    assert copy.read_text(encoding="utf-8") == before


@pytest.mark.parametrize(
    ("box", "typed"), [("Billing project", '""'), ("GA4 export table", '"project.dataset.events_*"')]
)
def test_setup_refuses_quotes_typed_around_a_bigquery_setting(tmp_path, monkeypatch, box, typed):
    # The box takes the value itself, so quotes typed as in settings.toml would be saved as part of it.
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    next(text for text in page.text_input if text.label == box).input(typed)

    page = save_settings(page)

    assert not page.exception
    assert repr(typed) in page.error[0].value
    assert copy.read_text(encoding="utf-8") == before


def test_setup_opens_a_duckdb_settings_file_without_a_table_or_billing_project(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    lines = copy.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.startswith(("table =", "billing_project ="))]
    copy.write_text("\n".join(kept).replace('source = "bigquery"', 'source = "duckdb"'), encoding="utf-8")

    page = page.run()

    assert not page.exception
    assert not page.error


def test_results_page_shows_typical_counts_without_a_trailing_decimal():
    import json

    page = render_results(pickle.loads(SNAPSHOT.read_bytes()))

    low_days = next(table for table in page.dataframe if "weekday" in table.value.columns)
    assert json.loads(low_days.proto.columns)["typical"]["type_config"]["format"] == "localized"


def test_results_page_counts_days_not_rows_for_low_and_wrong_type_days():
    results = pickle.loads(SNAPSHOT.read_bytes())
    for check in ("low_days", "type_mismatches"):
        # Two rows on one day, and one on another: two days.
        rows = results[check].iloc[:3]
        results[check] = rows.assign(event_date=["20201224", "20201224", "20201225"])

    shown = {metric.label: metric.value for metric in render_results(results).metric}

    assert shown["Low days"] == "2"
    assert shown["Type mismatch days"] == "2"


@pytest.mark.parametrize("name", ["results", "tickets"])
def test_pages_show_a_run_whose_coverage_never_dropped(name):
    # A healthy site has no coverage drops to list, which is a result to show, not an error.
    results = pickle.loads(SNAPSHOT.read_bytes())
    for check in ("coverage_drops", "coverage_shifts"):
        results[check] = results[check].iloc[0:0]
    page = AppTest.from_file(str(ROOT / "app_pages" / f"{name}.py"), default_timeout=60)
    page.session_state["results"] = results
    page = page.run()

    assert not page.exception
    if name == "tickets":
        page = page.segmented_control[0].set_value("coverage_dips").run()
        assert not page.exception
        assert "0 problems found by this check." in [caption.value for caption in page.caption]


@pytest.mark.parametrize("name", ["results", "tickets"])
def test_pages_warn_about_records_whose_date_cant_be_read_only_when_there_are_some(name):
    def render(results: dict) -> AppTest:
        page = AppTest.from_file(str(ROOT / "app_pages" / f"{name}.py"), default_timeout=60)
        page.session_state["results"] = results
        return page.run()

    results = pickle.loads(SNAPSHOT.read_bytes())

    assert not any("event_date" in warning.value for warning in render(results).warning)
    page = render(results | {"unreadable_dates": {"refund": 6}})

    assert not page.exception
    assert page.warning[0].value.startswith("No check counts 6 records in the database")
    assert "refund 6" in page.warning[0].value


def test_lasting_drops_say_the_days_compared_are_days_with_data():
    # The check compares each day with the previous days that have data, and the next day with data, so a page
    # that said "previous 7 days" or "next day" would misstate it whenever an event skips a day.
    import json

    page = render_results(pickle.loads(SNAPSHOT.read_bytes()))

    assert "Days far below the previous 7 days with data" in [heading.value for heading in page.subheader]
    shifts = next(table for table in page.dataframe if "after" in table.value.columns)
    labels = {column: config.get("label") for column, config in json.loads(shifts.proto.columns).items()}
    assert labels["before"] == "Previous 7 days with data"
    assert labels["after"] == "Next day with data"


def test_results_page_says_so_when_a_check_found_nothing():
    results = pickle.loads(SNAPSHOT.read_bytes())
    for key in (
        "field_gaps",
        "co_missing",
        "coverage_drops",
        "coverage_shifts",
        "low_days",
        "type_mismatches",
        "dependency_breaks",
        "repeated_item_counts",
    ):
        results[key] = results[key].iloc[0:0]
    results["missing_days"] = {}

    page = render_results(results)

    assert not page.exception
    assert len(page.dataframe) == 0
    messages = [message.value for message in page.success]
    assert len(messages) == 9
    assert "Every required field of the events received reached 99% coverage." in messages
    # Events never received have no rows to check, so the all-clear names only the events received.
    assert (
        "No event had days with no data, leaving out events the tracking plan marks as deprecated or planned."
        in messages
    )
    assert "Every value received arrived as the type the tracking plan sets." in messages


def test_results_page_leaves_out_the_no_products_column_when_no_listed_field_is_a_product_field():
    results = pickle.loads(SNAPSHOT.read_bytes())
    gaps = results["field_gaps"]
    results["field_gaps"] = gaps[gaps["location"] != "items"]

    page = render_results(results)

    assert not page.exception
    listed = next(table.value for table in page.dataframe if "never_seen" in table.value.columns)
    assert "no_products" not in listed.columns


def make_database(tmp_path: Path) -> Path:
    """A small DuckDB database with one event table, as Setup accepts."""
    import duckdb

    database = tmp_path / "shop.duckdb"
    with duckdb.connect(str(database)) as con:
        con.sql("CREATE TABLE purchase AS SELECT DATE '2026-01-05' AS event_date, 1.5 AS tax")
    return database


def choose_duckdb(page: AppTest) -> AppTest:
    return page.segmented_control[0].set_value("duckdb").run()


def text_box(page: AppTest, label: str):
    return next(box for box in page.text_input if box.label == label)


def test_setup_shows_only_the_chosen_sources_fields(tmp_path, monkeypatch):
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    labels = {box.label for box in page.text_input}
    assert {"GA4 export table", "Billing project"} <= labels
    assert "DuckDB database file" not in labels

    page = choose_duckdb(page)

    labels = {box.label for box in page.text_input}
    assert "DuckDB database file" in labels
    assert not {"GA4 export table", "Billing project"} & labels


def test_setup_switches_to_a_duckdb_database_and_its_plan(tmp_path, monkeypatch):
    page, _copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    database = make_database(tmp_path)
    page = choose_duckdb(page)
    text_box(page, "DuckDB database file").input(str(database))
    text_box(page, "Tracking plan folder").input(str(ROOT / "samples" / "shop_plan"))

    page = save_settings(page)

    assert not page.exception
    assert not page.error
    saved = settings.load_settings()
    assert (saved["source"], saved["database"]) == ("duckdb", str(database))
    assert saved["plan_dir"] == str(ROOT / "samples" / "shop_plan")
    # The BigQuery settings are kept for switching back.
    assert saved["table"] == "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*"


def test_setup_refuses_a_database_file_that_isnt_there(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    page = choose_duckdb(page)
    text_box(page, "DuckDB database file").input(str(tmp_path / "missing.duckdb"))

    page = save_settings(page)

    assert "No database at" in page.error[0].value
    assert copy.read_text(encoding="utf-8") == before


def test_setup_refuses_a_plan_the_chosen_source_cant_audit(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    database = make_database(tmp_path)
    page = choose_duckdb(page)
    text_box(page, "DuckDB database file").input(str(database))
    text_box(page, "Tracking plan folder").input("tracking_plan")  # The GA4 plan, with fields DuckDB doesn't have.

    page = save_settings(page)

    message = page.error[0].value
    assert message.startswith("event_fields.csv uses locations DuckDB data doesn't have: device, ")
    assert "These are BigQuery locations, so this plan is made for BigQuery; DuckDB has only: column." in message
    assert message.endswith(
        "Set the tracking plan folder to one made for DuckDB (e.g. samples/shop_plan), or replace event_fields.csv below."
    )
    assert copy.read_text(encoding="utf-8") == before


def test_setup_refuses_a_plan_folder_that_isnt_there(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    text_box(page, "Tracking plan folder").input(str(tmp_path / "no_plan"))

    page = save_settings(page)

    assert "No folder at" in page.error[0].value
    assert copy.read_text(encoding="utf-8") == before


@pytest.mark.parametrize(("found", "caption"), [(1, "1 problem found"), (2, "2 problems found")])
def test_tickets_page_counts_problems_in_plain_english(found, caption):
    results = pickle.loads(SNAPSHOT.read_bytes())
    results["events"] = {"missing_in_data": {"refund"}, "not_in_plan": set(), "deprecated_still_firing": set()}
    if found == 2:
        results["events"]["missing_in_data"].add("view_cart")
    tickets = AppTest.from_file(str(ROOT / "app_pages" / "tickets.py"), default_timeout=60)
    tickets.session_state["results"] = results

    page = tickets.run()

    assert not page.exception
    assert any(caption_element.value.startswith(caption) for caption_element in page.caption)


def test_results_page_shows_every_count_with_thousands_separators():
    import json

    page = render_results(pickle.loads(SNAPSHOT.read_bytes()))

    formats = {
        (label, config["label"]): config["type_config"].get("format")
        for table in page.dataframe
        for label, config in json.loads(table.proto.columns).items()
        if config.get("type_config", {}).get("type") == "number"
    }
    assert formats
    times = formats.pop(("times", "Times expected"))  # A ratio, not a count.
    assert times == "%.1f\u00d7"
    assert {fmt for fmt in formats.values()} == {"localized", "percent"}
    assert all(metric.value.replace(",", "").isdigit() for metric in page.metric)


def test_setup_can_switch_source_and_replace_the_plan_in_the_same_folder(tmp_path, monkeypatch):
    import shutil

    import plan

    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    monkeypatch.setattr(plan, "PLAN_DIR", folder)
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    page = choose_duckdb(page)

    # The plan is replaced first, while the saved source is still BigQuery.
    for file_name in ("events.csv", "event_fields.csv", "event_dependencies.csv", "calendar.csv"):
        content = (ROOT / "samples" / "shop_plan" / file_name).read_bytes()
        page.file_uploader(key=f"upload_duckdb_{file_name}_0").set_value((file_name, content, "text/csv"))
        page = page.run()
        assert not page.error, page.error[0].value
        page = page.button(key=f"use_duckdb_{file_name}_0").click().run()
        assert (folder / file_name).read_bytes() == content
        # The used file leaves the box, so it isn't offered again.
        assert page.file_uploader(key=f"upload_duckdb_{file_name}_1").value is None

    database = make_database(tmp_path)
    text_box(page, "DuckDB database file").input(str(database))
    text_box(page, "Tracking plan folder").input(str(folder))
    page = save_settings(page)

    assert not page.error, page.error[0].value
    assert settings.load_settings()["source"] == "duckdb"


def results_page_with_a_run_that_will_fail(monkeypatch, inputs: str | None) -> AppTest:
    import run_checks

    def unreachable():
        raise ValueError("BigQuery could not run the query: Service unavailable.")

    monkeypatch.setattr(run_checks, "run_all_checks", unreachable)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    page.session_state["drafts"] = {"events_1": "A paid draft"}
    page.session_state["inputs"] = inputs
    saved_run_file(b"the saved run")
    return page.run()


def test_a_failed_run_keeps_the_last_run_and_its_drafts(monkeypatch):
    import last_run

    page = results_page_with_a_run_that_will_fail(monkeypatch, last_run.inputs_fingerprint())

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert "The results below are from the last run that worked." in page.error[0].value
    assert page.session_state["drafts"] == {"events_1": "A paid draft"}
    assert "Required fields below 99%" in [heading.value for heading in page.subheader]
    assert last_run.run_file("other inputs", "saved").read_bytes() == b"the saved run"


def test_a_failed_run_drops_a_last_run_made_with_other_settings_or_plan_files(monkeypatch):
    import last_run

    page = results_page_with_a_run_that_will_fail(monkeypatch, "made with other plan files")

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert page.error[0].value == "BigQuery could not run the query: Service unavailable."
    assert "results" not in page.session_state
    assert "drafts" not in page.session_state
    # Only the session's copy is dropped: the run keeps its file, and comes back if it matches again.
    assert last_run.run_file("other inputs", "saved").read_bytes() == b"the saved run"


def test_a_failed_run_drops_a_last_run_it_cant_compare_with_unreadable_settings(monkeypatch):
    import last_run

    # Neither the session's run nor the settings now can be fingerprinted, so None would equal None.
    page = results_page_with_a_run_that_will_fail(monkeypatch, None)
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert page.error[0].value == "BigQuery could not run the query: Service unavailable."
    assert "results" not in page.session_state


def test_setup_fills_in_the_chosen_sources_plan_folder_and_dates(tmp_path, monkeypatch):
    from datetime import date

    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    assert text_box(page, "Tracking plan folder").value == "tracking_plan"

    page = choose_duckdb(page)

    assert text_box(page, "Tracking plan folder").value == "samples/shop_plan"
    assert page.date_input[0].value == (date(2026, 1, 1), date(2026, 3, 31))
    assert "The DuckDB plan, in" in page.caption[-1].value

    page = page.segmented_control[0].set_value("bigquery").run()

    assert text_box(page, "Tracking plan folder").value == "tracking_plan"
    assert page.date_input[0].value == (date(2020, 11, 1), date(2021, 1, 31))


def test_replacing_the_other_sources_plan_keeps_the_saved_run(tmp_path, monkeypatch):
    import shutil

    shop_plan = tmp_path / "shop_plan"
    shutil.copytree(ROOT / "samples" / "shop_plan", shop_plan)
    copy = tmp_path / "settings.toml"
    copy.write_text(
        settings.settings_text(settings.load_settings() | {"duckdb_plan_dir": str(shop_plan)}), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    page = AppTest.from_file(str(ROOT / "app_pages" / "setup.py"), default_timeout=60)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    saved = saved_run_file(b"the saved BigQuery run")
    page = choose_duckdb(page.run())

    content = (ROOT / "samples" / "shop_plan" / "events.csv").read_bytes() + b"\n"
    page.file_uploader(key="upload_duckdb_events.csv_0").set_value(("events.csv", content, "text/csv"))
    page = page.run().button(key="use_duckdb_events.csv_0").click().run()

    assert not page.exception
    assert (shop_plan / "events.csv").read_bytes() == content
    assert "Save settings with DuckDB to audit with it." in page.success[0].value
    assert "results" in page.session_state
    assert saved.read_bytes() == b"the saved BigQuery run"


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"event_name,category\npurchase,shop\n", "Could not open the database at"),
        (None, "has no event tables"),
    ],
)
def test_setup_refuses_a_file_that_isnt_a_duckdb_database_of_events(tmp_path, monkeypatch, content, problem):
    import duckdb

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    database = tmp_path / "other.duckdb"
    if content is None:
        with duckdb.connect(str(database)) as con:
            con.sql("CREATE TABLE users AS SELECT 'US' AS country")
    else:
        database.write_bytes(content)
    page = choose_duckdb(page)
    text_box(page, "DuckDB database file").input(str(database))

    page = save_settings(page)

    assert problem in page.error[0].value
    assert copy.read_text(encoding="utf-8") == before


def test_an_upload_for_one_sources_plan_does_not_show_under_the_others(tmp_path, monkeypatch):
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    content = (ROOT / "tracking_plan" / "events.csv").read_bytes()
    page.file_uploader(key="upload_bigquery_events.csv_0").set_value(("events.csv", content, "text/csv"))
    page = page.run()
    assert any(button.label == "Use the uploaded events.csv" for button in page.button)

    page = choose_duckdb(page)

    assert not page.exception
    assert not any(button.label == "Use the uploaded events.csv" for button in page.button)


def test_setup_shows_settings_changed_since_the_page_opened(tmp_path, monkeypatch):
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    assert text_box(page, "Tracking plan folder").value == "tracking_plan"

    # Another tab saves a different plan folder.
    copy.write_text(
        settings.settings_text(settings.load_settings() | {"bigquery_plan_dir": "samples/shop_plan"}), encoding="utf-8"
    )
    page = page.run()

    assert text_box(page, "Tracking plan folder").value == "samples/shop_plan"


def test_an_upload_into_a_folder_both_sources_use_says_to_save_the_new_source_first(tmp_path, monkeypatch):
    import shutil

    import plan

    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    monkeypatch.setattr(plan, "PLAN_DIR", folder)  # Both sources read the same folder.
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    page = choose_duckdb(page)
    content = (ROOT / "samples" / "shop_plan" / "event_fields.csv").read_bytes()

    page.file_uploader(key="upload_duckdb_event_fields.csv_0").set_value(("event_fields.csv", content, "text/csv"))
    page = page.run().button(key="use_duckdb_event_fields.csv_0").click().run()

    assert not page.exception
    assert (folder / "event_fields.csv").read_bytes() == content
    assert "Save settings with DuckDB before running the audit." in page.warning[0].value


def test_uploading_a_plan_file_the_folder_already_holds_keeps_the_run(tmp_path, monkeypatch):
    import shutil

    import plan

    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    monkeypatch.setattr(plan, "PLAN_DIR", folder)
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    saved = saved_run_file(b"a saved run")
    content = (folder / "events.csv").read_bytes()

    page.file_uploader(key="upload_bigquery_events.csv_0").set_value(("events.csv", content, "text/csv"))
    page = page.run().button(key="use_bigquery_events.csv_0").click().run()

    assert not page.exception
    assert "already holds this file's contents" in page.success[0].value
    assert "results" in page.session_state
    assert saved.read_bytes() == b"a saved run"


def test_an_audit_whose_inputs_cant_be_checked_doesnt_run_and_says_why(monkeypatch):
    # Requirement: a run whose settings, plan files or data can't be checked as it starts could never be kept, so its
    # paid queries aren't run, and the page gives the actual reason.
    import last_run
    import run_checks

    def unreadable(fresh=False):
        raise ValueError("BigQuery could not run the query: Access Denied: Dataset p:d.")

    monkeypatch.setattr(run_checks, "run_all_checks", lambda: pytest.fail("the paid queries ran"))
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", unreadable)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert page.error[0].value == (
        "The audit didn't start, as the settings, tracking plan files or data it reads couldn't be checked, so its "
        "results couldn't be kept: BigQuery could not run the query: Access Denied: Dataset p:d."
    )
    assert "results" not in page.session_state
    assert not list(last_run.RUNS.glob("*.pkl"))


@pytest.mark.parametrize(
    ("save", "warning"),
    [
        (
            "raises",
            (
                "This draft couldn't be saved for next time: another tab is still saving. It stays on this page, and "
                "each click tries to save it again. To be sure of keeping it, download it below."
            ),
        ),
        ("unsaved run", "This draft wasn't kept for next time, as this run isn't saved. Download it below"),
    ],
)
def test_a_draft_that_isnt_kept_says_so_and_points_to_its_download(monkeypatch, save, warning):
    # Requirement: a draft not saved says why and points to its download. One whose save failed says each click tries
    # again (see last_run.restore), so nobody pays to draft it again.
    import ai_tickets
    import last_run

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(ai_tickets, "draft_ticket", lambda problem: "# A drafted ticket\n**Severity:** High")
    if save == "raises":

        def busy(run=None):
            raise OSError("another tab is still saving")

        monkeypatch.setattr(last_run, "save", busy)
    page = AppTest.from_file(str(ROOT / "app_pages" / "tickets.py"), default_timeout=60)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    page = page.run()

    page = next(button for button in page.button if button.label == "Draft ticket").click().run()

    assert not page.exception
    assert page.warning[0].value.startswith(warning)
    assert any(button.label == "Download ticket" for button in page.get("download_button"))


def test_a_saved_draft_only_shows_next_to_the_problem_it_was_written_for(monkeypatch):
    import last_run
    from ai_tickets import describe_all

    monkeypatch.setattr(last_run, "save", lambda run=None: True)
    results = pickle.loads(SNAPSHOT.read_bytes())
    first, second = describe_all(results)["events"][:2]
    page = AppTest.from_file(str(ROOT / "app_pages" / "tickets.py"), default_timeout=60)
    page.session_state["results"] = results
    # One draft filed under its problem, and one filed by position, as before drafts were filed by their problem: a
    # newer version of the app may list the problems in another order.
    page.session_state["drafts"] = {
        last_run.draft_key("events", second): "# The second problem's ticket\n**Severity:** Low",
        "events_1": "# A ticket filed by position\n**Severity:** High",
    }
    page = page.run()

    shown = [text.value for text in page.markdown if "ticket" in text.value]
    assert not page.exception
    assert first != second
    assert len(shown) == 1
    assert "The second problem's ticket" in shown[0]
    assert [button.key for button in page.get("download_button")] == ["download_events_2"]


def test_a_draft_with_a_date_not_in_the_check_results_is_flagged(monkeypatch):
    import ai_tickets
    import last_run

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(
        ai_tickets, "draft_ticket", lambda problem: "# A drafted ticket\n**Severity:** High\nDec 8, 2020"
    )
    monkeypatch.setattr(last_run, "save", lambda run=None: True)
    page = AppTest.from_file(str(ROOT / "app_pages" / "tickets.py"), default_timeout=60)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    page = page.run()

    page = next(button for button in page.button if button.label == "Draft ticket").click().run()

    badges = [text.value for text in page.markdown if "-badge[" in text.value]
    assert not page.exception
    assert any("Check these dates: Dec 8, 2020" in badge for badge in badges)
    assert not any("Every number and date" in badge for badge in badges)


def test_results_page_lists_days_no_event_arrived_once_for_all_events():
    results = pickle.loads(SNAPSHOT.read_bytes())
    daily = results["daily_event_counts"]
    results["daily_event_counts"] = daily[daily["event_date"] != "20201225"]

    page = render_results(results)

    assert not page.exception
    missing = next(table for table in page.dataframe if "From" in table.value.columns).value
    outage = missing[missing["Event"] == "No events at all"]
    assert len(outage) == 1
    assert outage.iloc[0]["Days"] == 1


def test_setup_explains_a_missing_settings_file(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "SETTINGS_PATH", tmp_path / "settings.toml")

    page = AppTest.from_file(str(ROOT / "app_pages" / "setup.py"), default_timeout=60).run()

    assert not page.exception
    assert "settings.toml is missing" in page.error[0].value
    assert "git checkout settings.toml" in page.error[0].value


def plan_folder_copy(tmp_path, monkeypatch) -> tuple[AppTest, Path]:
    """Setup on a settings copy whose BigQuery plan folder is a copy of the GA4 plan the test can change."""
    import shutil

    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    copy = tmp_path / "settings.toml"
    copy.write_text(
        settings.settings_text(settings.load_settings() | {"bigquery_plan_dir": str(folder)}), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    return AppTest.from_file(str(ROOT / "app_pages" / "setup.py"), default_timeout=60).run(), folder


def without_refund(folder: Path) -> bytes:
    """The folder's events.csv without the refund event, which event_dependencies.csv still names."""
    lines = (folder / "events.csv").read_bytes().splitlines(keepends=True)
    return b"".join(line for line in lines if not line.startswith(b"refund,"))


def test_an_upload_that_disagrees_with_the_other_plan_files_is_allowed_with_a_warning(tmp_path, monkeypatch):
    page, folder = plan_folder_copy(tmp_path, monkeypatch)
    content = without_refund(folder)

    page.file_uploader(key="upload_bigquery_events.csv_0").set_value(("events.csv", content, "text/csv"))
    page = page.run()
    assert "refund" in page.warning[0].value
    assert "can still be used" in page.warning[0].value

    page = page.button(key="use_bigquery_events.csv_0").click().run()

    assert not page.exception
    assert (folder / "events.csv").read_bytes() == content
    assert "Replace the other file to match before running the audit." in page.warning[0].value
    assert not page.success


def test_replacing_a_file_in_a_deleted_plan_folder_says_the_folder_is_gone(tmp_path, monkeypatch):
    import shutil

    page, folder = plan_folder_copy(tmp_path, monkeypatch)
    content = (folder / "calendar.csv").read_bytes()
    page.file_uploader(key="upload_bigquery_calendar.csv_0").set_value(("calendar.csv", content, "text/csv"))
    page = page.run()
    shutil.rmtree(folder)

    page = page.button(key="use_bigquery_calendar.csv_0").click().run()

    assert not page.exception
    assert f"calendar.csv couldn't be saved: the folder {folder} no longer exists." in page.error[0].value


def test_saving_a_threshold_isnt_blocked_by_a_plan_midway_through_being_replaced(tmp_path, monkeypatch):
    page, folder = plan_folder_copy(tmp_path, monkeypatch)
    (folder / "events.csv").write_bytes(without_refund(folder))

    change_billing_project(page)
    page = save_settings(page)

    assert not page.exception
    assert not page.error
    assert settings.load_settings()["billing_project"] == "another-project"


def test_an_upload_isnt_warned_about_a_mismatch_between_two_other_files(tmp_path, monkeypatch):
    page, folder = plan_folder_copy(tmp_path, monkeypatch)
    (folder / "events.csv").write_bytes(without_refund(folder))  # events.csv and the dependencies now disagree.
    content = (folder / "calendar.csv").read_bytes()

    page.file_uploader(key="upload_bigquery_calendar.csv_0").set_value(("calendar.csv", content, "text/csv"))
    page = page.run()

    assert not page.exception
    assert not page.warning


def setup_page_with_a_matching_run(tmp_path, monkeypatch) -> tuple[AppTest, Path]:
    """Setup on a settings copy, in a session holding a run made with those settings."""
    import last_run

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    page.session_state["results"] = pickle.loads(SNAPSHOT.read_bytes())
    page.session_state["inputs"] = last_run.inputs_fingerprint()
    return page.run(), copy


def test_saving_a_setting_the_run_doesnt_use_keeps_the_run(tmp_path, monkeypatch):
    page, _ = setup_page_with_a_matching_run(tmp_path, monkeypatch)
    days_ago_box(page).set_value(5)

    page = save_settings(page)

    assert not page.error
    assert page.success[0].value == "Settings saved. The last run still matches them, so it and its drafts are kept."
    assert "results" in page.session_state
    assert settings.load_settings()["last_complete_days_ago"] == 5


def test_saving_a_threshold_drops_the_run_made_with_the_old_one(tmp_path, monkeypatch):
    page, _ = setup_page_with_a_matching_run(tmp_path, monkeypatch)
    next(box for box in page.number_input if box.label == "Required field coverage").set_value(0.9)

    page = save_settings(page)

    assert page.success[0].value == "Settings saved. Run the audit again on the Results page."
    assert "results" not in page.session_state


def test_saving_while_the_inputs_cant_be_read_doesnt_say_the_run_is_kept(tmp_path, monkeypatch):
    import last_run

    page, _ = setup_page_with_a_matching_run(tmp_path, monkeypatch)
    # E.g. the DuckDB file is missing, so the run can't be checked against the new settings.
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)
    next(box for box in page.number_input if box.label == "Required field coverage").set_value(0.9)

    page = save_settings(page)

    assert page.success[0].value == "Settings saved. Run the audit again on the Results page."
    assert "results" not in page.session_state


def test_saving_while_saved_runs_cant_be_matched_says_so_rather_than_to_run_the_audit_again(tmp_path, monkeypatch):
    # Requirement: when saved runs can't be matched to the saved settings for now (e.g. BigQuery isn't answering),
    # Setup doesn't send the user to rerun a paid audit: it says why none is shown.
    import last_run

    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    assert (
        not AppTest.from_function(keep_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)
    next(box for box in page.number_input if box.label == "Required field coverage").set_value(0.9)

    page = save_settings(page)

    assert not page.success
    assert page.warning[0].value.startswith(
        "Settings saved. The settings, tracking plan files or data can't be read right now"
    )


def keep_a_run_with_a_draft(results: dict) -> None:
    """Run in a session: keep a run made with the current settings, and a paid draft, as the Tickets page does."""
    import streamlit as st

    import last_run

    last_run.remember(results, last_run.inputs_fingerprint())
    st.session_state["drafts"]["events_1"] = "A paid draft"
    last_run.save()


def test_changing_a_setting_and_back_brings_the_saved_run_and_its_drafts_back(tmp_path, monkeypatch):
    import last_run

    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    assert (
        not AppTest.from_function(keep_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    coverage = settings.load_settings()["min_coverage"]

    next(box for box in page.number_input if box.label == "Required field coverage").set_value(0.9)
    page = save_settings(page)

    assert "results" not in page.session_state
    assert list(last_run.RUNS.glob("*.pkl"))

    page = page.run()  # The box is a new widget once its saved value changes.
    next(box for box in page.number_input if box.label == "Required field coverage").set_value(coverage)
    page = save_settings(page)

    assert page.success[0].value == "Settings saved. The last run made with them is back, with its drafts."
    assert page.session_state["drafts"] == {"events_1": "A paid draft"}


def test_changing_the_last_fully_listed_day_keeps_the_date_box_and_any_pick_in_it(tmp_path, monkeypatch):
    # A pick in the form isn't sent until Save, so the browser keeps it as long as the box stays the same widget.
    # Changing the last fully listed day (or midnight passing) changes only the latest day it offers, not the box.
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = page.date_input[0].id

    page = days_ago_box(page).set_value(10).run()

    assert page.date_input[0].id == before


def test_setup_opens_when_the_saved_dates_end_after_the_last_fully_listed_day(tmp_path, monkeypatch):
    # As an older settings file can, whose end date was allowed before the last fully listed day existed.
    from datetime import date, timedelta

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    yesterday = date.today() - timedelta(days=1)
    text = copy.read_text(encoding="utf-8")
    copy.write_text(
        text.replace('bigquery_end_date = "20210131"', f'bigquery_end_date = "{yesterday:%Y%m%d}"'), encoding="utf-8"
    )

    page = page.run()

    assert not page.exception
    assert not page.error
    assert page.date_input[0].value == (date(2020, 11, 1), date.today() - timedelta(days=4))
    assert "so they are moved back to end by it." in page.info[0].value


def test_setup_says_settings_are_locked_and_disables_saving_while_an_audit_runs(tmp_path, monkeypatch):
    # Requirement: while an audit runs, Setup says settings can't be changed, and Save can't be pressed.
    import last_run

    with last_run.inputs_lock():  # An audit is running in another tab.
        page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)

    assert not page.exception
    assert page.info[0].value.startswith("An audit is running, so settings and the tracking plan can't be changed")
    assert next(button for button in page.button if button.label == "Save settings").disabled


def test_pressing_save_after_an_audit_started_saves_nothing_and_says_why(tmp_path, monkeypatch):
    # Requirement: settings are never changed while an audit reads them, even when the audit started after Setup
    # was shown, and Setup says why.
    import last_run

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    change_billing_project(page)

    with last_run.inputs_lock():
        page = save_settings(page)

    assert not page.exception
    assert page.info[0].value.startswith("An audit is running, so settings and the tracking plan can't be changed")
    assert copy.read_text(encoding="utf-8") == before


def test_setup_refuses_settings_when_an_audit_starts_just_after_it_checked(tmp_path, monkeypatch):
    # Requirement: even an audit starting between Setup's check and the save (a split second) can't have its settings
    # changed: the save itself holds the lock, and says why it couldn't.
    import last_run

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    change_billing_project(page)
    monkeypatch.setattr(last_run, "audit_running", lambda: False)  # Checked before the audit started.

    with last_run.inputs_lock():
        page = save_settings(page)

    assert not page.exception
    assert page.error[0].value.startswith("settings.toml can't be saved while an audit is running")
    assert copy.read_text(encoding="utf-8") == before


def test_setup_refuses_a_plan_file_saved_after_an_audit_started(tmp_path, monkeypatch):
    # Requirement: plan files are never changed while an audit reads them.
    import shutil

    import last_run
    import plan

    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    monkeypatch.setattr(plan, "PLAN_DIR", folder)
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = (folder / "events.csv").read_bytes()
    page.file_uploader(key="upload_bigquery_events.csv_0").set_value(("events.csv", before + b"\n", "text/csv"))
    page = page.run()

    monkeypatch.setattr(last_run, "audit_running", lambda: False)  # Checked before the audit started.
    with last_run.inputs_lock():
        page = page.button(key="use_bigquery_events.csv_0").click().run()

    assert not page.exception
    assert page.error[0].value.startswith("events.csv can't be saved while an audit is running")
    assert (folder / "events.csv").read_bytes() == before


def test_an_audit_holds_the_lock_while_it_runs_and_frees_it_after(monkeypatch):
    # Requirement: settings are locked for the whole run, and unlocked once it ends.
    import last_run
    import run_checks

    during = []

    def run_all_checks():
        during.append(last_run.audit_running())
        return pickle.loads(SNAPSHOT.read_bytes())

    monkeypatch.setattr(run_checks, "run_all_checks", run_all_checks)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert during == [True]
    assert not last_run.audit_running()


def test_a_second_audit_doesnt_start_while_one_is_running(monkeypatch):
    # Requirement: only one audit (or settings save) at a time; the second is told why it didn't start.
    import last_run
    import run_checks

    def never():
        raise AssertionError("a second audit started")

    monkeypatch.setattr(run_checks, "run_all_checks", never)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()

    with last_run.inputs_lock():
        page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert page.warning[0].value.startswith("An audit is already running, or settings are being saved, in another tab")


# Each page that needs a run, with what it says to do when it has none: where to run the audit, and what for.
NO_RUN_PAGES = pytest.mark.parametrize(
    ("page_file", "run_it"),
    [
        ("results.py", "Run the audit to see results."),
        ("tickets.py", "Run the audit on the Results page to draft tickets."),
    ],
    ids=["results", "tickets"],
)


@NO_RUN_PAGES
def test_a_page_says_no_saved_run_matches_when_others_are_saved(page_file, run_it):
    # Requirement: when runs are saved but none was made with the current inputs, the page says so, not just "run it".
    saved_run_file(b"a run made with other inputs")

    page = AppTest.from_file(str(ROOT / "app_pages" / page_file), default_timeout=60).run()

    assert not page.exception
    assert page.info[0].value == (
        f"No saved run was made with the current settings, tracking plan files and data, so none is shown. {run_it}"
    )


@NO_RUN_PAGES
def test_a_page_says_the_inputs_cant_be_read_rather_than_that_no_saved_run_matches(monkeypatch, page_file, run_it):
    # Requirement: when the settings, plan files or data can't be read for now (e.g. BigQuery isn't answering), the page
    # says so, not that no saved run matches or none was run, which would send the user to rerun a paid audit for
    # nothing.
    import last_run

    saved_run_file(b"a run that may match once the inputs can be read")
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)

    page = AppTest.from_file(str(ROOT / "app_pages" / page_file), default_timeout=60).run()

    assert not page.exception
    assert page.warning[0].value.startswith("The settings, tracking plan files or data can't be read right now")
    assert not page.info


@NO_RUN_PAGES
def test_a_page_asks_for_a_run_when_none_is_saved(page_file, run_it):
    page = AppTest.from_file(str(ROOT / "app_pages" / page_file), default_timeout=60).run()

    assert page.info[0].value == run_it


def test_saving_settings_never_leaves_half_a_file_for_another_tab_to_read(tmp_path, monkeypatch):
    # Requirement: until the new settings are complete they aren't in settings.toml, so a reader gets the old file or
    # the new one, never half; no leftover file stays behind.
    import os

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")
    replace = os.replace
    seen_before_swap = []

    def swap(source, target):
        seen_before_swap.append(Path(target).read_text(encoding="utf-8"))
        replace(source, target)

    monkeypatch.setattr(os, "replace", swap)
    change_billing_project(page)
    page = save_settings(page)

    assert not page.exception
    assert seen_before_swap == [before]
    assert 'billing_project = "another-project"' in copy.read_text(encoding="utf-8")
    assert sorted(path.name for path in tmp_path.iterdir() if path.name.endswith(".new")) == []


def test_a_settings_save_that_fails_leaves_the_file_and_no_leftover(tmp_path, monkeypatch):
    # Requirement: a failed save changes nothing and leaves no half-written file behind.
    import os

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    before = copy.read_text(encoding="utf-8")

    def locked(source, target):
        raise PermissionError(13, "The file is in use by another process")

    monkeypatch.setattr(os, "replace", locked)
    change_billing_project(page)
    page = save_settings(page)

    assert not page.exception
    assert page.error[0].value.startswith("settings.toml couldn't be saved")
    assert copy.read_text(encoding="utf-8") == before
    assert not [path for path in tmp_path.iterdir() if path.name.endswith(".new")]


def test_setup_disables_using_an_uploaded_plan_file_while_an_audit_runs(tmp_path, monkeypatch):
    # Requirement: while an audit runs, a plan file can't be replaced from Setup either.
    import shutil

    import last_run
    import plan

    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    monkeypatch.setattr(plan, "PLAN_DIR", folder)
    page, _ = setup_page_with_settings_copy(tmp_path, monkeypatch)
    content = (folder / "events.csv").read_bytes() + b"\n"
    page.file_uploader(key="upload_bigquery_events.csv_0").set_value(("events.csv", content, "text/csv"))

    with last_run.inputs_lock():
        page = page.run()

    assert not page.exception
    assert page.button(key="use_bigquery_events.csv_0").disabled


def test_a_settings_save_that_meets_a_tab_reading_for_a_moment_still_saves(tmp_path, monkeypatch):
    # Requirement: another tab reading settings.toml for a moment (Windows refuses the swap then) never fails a save.
    import os

    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    replace = os.replace
    refusals = [PermissionError(13, "The file is in use by another process")] * 2

    def busy_then_free(source, target):
        if refusals:
            raise refusals.pop()
        replace(source, target)

    monkeypatch.setattr(os, "replace", busy_then_free)
    change_billing_project(page)
    page = save_settings(page)

    assert not page.exception
    assert not page.error
    assert 'billing_project = "another-project"' in copy.read_text(encoding="utf-8")


def test_an_audit_still_runs_when_the_app_folder_cant_be_written(tmp_path, monkeypatch):
    # Requirement: as before the inputs lock existed, a folder the app can't write to (e.g. a read-only copy) only stops
    # the run being saved, which the page says; the audit still runs and shows its results.
    import last_run
    import run_checks

    (tmp_path / "a file").write_text("", encoding="utf-8")
    monkeypatch.setattr(last_run, "RUNS", tmp_path / "a file" / "last_runs")  # Can't be made: its parent is a file.
    monkeypatch.setattr(run_checks, "run_all_checks", lambda: pickle.loads(SNAPSHOT.read_bytes()))
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert not page.error
    assert page.warning[0].value.startswith("This run couldn't be saved for next time: ")
    assert "Required fields below 99%" in [heading.value for heading in page.subheader]


def test_replacing_a_plan_file_while_the_inputs_cant_be_read_says_so_rather_than_to_run_the_audit_again(
    tmp_path, monkeypatch
):
    # Requirement: when the saved runs can't be matched to the plan for now (e.g. BigQuery isn't answering), Setup
    # doesn't send the user to rerun a paid audit after replacing a plan file: it says why none is shown.
    import last_run

    page, folder = plan_folder_copy(tmp_path, monkeypatch)
    assert (
        not AppTest.from_function(keep_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)
    changed = (folder / "calendar.csv").read_bytes().rstrip(b"\r\n") + b"\n20201010,A made-up holiday,\n"

    page.file_uploader(key="upload_bigquery_calendar.csv_0").set_value(("calendar.csv", changed, "text/csv"))
    page = page.run().button(key="use_bigquery_calendar.csv_0").click().run()

    assert not page.exception
    assert not page.success
    assert page.warning[0].value.startswith(
        "calendar.csv replaced. The settings, tracking plan files or data can't be read right now"
    )


def test_running_the_audit_without_the_duckdb_database_says_how_to_build_it(tmp_path, monkeypatch):
    # Requirement: a missing database (e.g. the shop sample on a fresh clone, as it isn't committed) is named, with how
    # to build the sample, rather than as a raw file error.
    page, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    text = copy.read_text(encoding="utf-8").replace('source = "bigquery"', 'source = "duckdb"')
    copy.write_text(text.replace('database = "samples/shop.duckdb"', 'database = "samples/missing.duckdb"'))
    assert settings.load_settings()["database"] == "samples/missing.duckdb"

    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()
    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert "No database at " in page.error[0].value
    assert "build the shop sample with: python samples/make_shop_db.py" in page.error[0].value


def test_dates_ending_after_the_last_fully_listed_day_are_refused_before_bigquery_is_asked(tmp_path, monkeypatch):
    # Requirement: the audit refuses dates ending on days still loading before asking BigQuery anything, so they cost
    # no query and no wait when BigQuery is slow.
    from datetime import date, timedelta

    import last_run

    _, copy = setup_page_with_settings_copy(tmp_path, monkeypatch)
    yesterday = f"{date.today() - timedelta(days=1):%Y%m%d}"  # After the last fully listed day, 4 days ago.
    copy.write_text(
        settings.settings_text(settings.load_settings() | {"bigquery_end_date": yesterday}), encoding="utf-8"
    )

    def never(saved, fresh):
        raise AssertionError("BigQuery was asked")

    monkeypatch.setattr(last_run, "bigquery_data_version", never)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()
    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert not page.exception
    assert page.error[0].value.startswith("The BigQuery dates to audit end on ")
    assert "the last fully listed day: later days' data may still be loading" in page.error[0].value


def test_putting_back_a_plan_file_says_the_run_made_with_it_is_back(tmp_path, monkeypatch):
    # Requirement: Setup never says to run the audit again when the run made with the plan as it now is, and its paid
    # drafts, are already back, as after saving settings changed and back.
    page, folder = plan_folder_copy(tmp_path, monkeypatch)
    assert (
        not AppTest.from_function(keep_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    original = (folder / "calendar.csv").read_bytes()
    changed = original.rstrip(b"\r\n") + b"\n20201010,A made-up holiday,\n"

    page.file_uploader(key="upload_bigquery_calendar.csv_0").set_value(("calendar.csv", changed, "text/csv"))
    page = page.run().button(key="use_bigquery_calendar.csv_0").click().run()

    assert not page.exception
    assert page.success[0].value == "calendar.csv replaced. Run the audit again on the Results page."
    assert "results" not in page.session_state

    page.file_uploader(key="upload_bigquery_calendar.csv_1").set_value(("calendar.csv", original, "text/csv"))
    page = page.run().button(key="use_bigquery_calendar.csv_1").click().run()

    assert not page.exception
    assert page.success[0].value == "calendar.csv replaced. The last run made with this plan is back, with its drafts."
    assert page.session_state["drafts"] == {"events_1": "A paid draft"}


def spinner_stopped_on_close(monkeypatch) -> None:
    """Make the spinner's closing stop the script, as Streamlit does when the user clicks while the checks run."""
    import contextlib

    import streamlit

    @contextlib.contextmanager
    def stopped_on_close(*args, **kwargs):
        yield
        raise RuntimeError("a click stopped the script")

    monkeypatch.setattr(streamlit, "spinner", stopped_on_close)


def test_a_click_while_the_checks_run_never_loses_the_finished_run(monkeypatch):
    # Requirement: the paid results are kept, in the session and on disk, even when a click stops the page as the
    # checks finish.
    import last_run
    import run_checks

    monkeypatch.setattr(run_checks, "run_all_checks", lambda: pickle.loads(SNAPSHOT.read_bytes()))
    spinner_stopped_on_close(monkeypatch)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()

    page = next(button for button in page.button if button.label == "Run audit").click().run()

    assert "results" in page.session_state
    assert len(list(last_run.RUNS.glob("*.pkl"))) == 1


def test_what_keeping_a_run_said_shows_on_the_page_after_a_click_stopped_it(monkeypatch):
    # Requirement: what keeping the run said (e.g. it couldn't be saved) isn't lost with the stopped page: the next one
    # shows it.
    import last_run
    import run_checks

    def busy(new_run=False, run=None):
        raise OSError("another tab is saving")

    monkeypatch.setattr(run_checks, "run_all_checks", lambda: pickle.loads(SNAPSHOT.read_bytes()))
    monkeypatch.setattr(last_run, "save", busy)
    spinner_stopped_on_close(monkeypatch)
    page = AppTest.from_file(str(ROOT / "app_pages" / "results.py"), default_timeout=60).run()
    page = next(button for button in page.button if button.label == "Run audit").click().run()

    page = page.run()

    assert not page.exception
    assert page.warning[0].value == (
        "This run couldn't be saved for next time: another tab is saving. It stays on this page, and each click tries "
        "to save it again."
    )


@NO_RUN_PAGES
def test_a_page_says_a_saved_run_couldnt_be_loaded_for_a_moment_rather_than_that_none_matches(
    monkeypatch, page_file, run_it
):
    # Requirement: when the saved run made with the current inputs can't be loaded for a moment (another tab is
    # saving), the page says so, not that no saved run matches or none was run, which would send the user to rerun a
    # paid audit.
    import last_run

    assert (
        not AppTest.from_function(keep_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)

    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).switch_page(f"app_pages/{page_file}")
    with last_run.save_lock():  # Another tab is saving.
        page = app.run()

    assert not page.exception
    assert page.warning[0].value.startswith("The saved run couldn't be loaded just now, as another tab is saving")
