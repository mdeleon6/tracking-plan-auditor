"""Render the app pages without a browser and check they show without errors."""

import pickle
from pathlib import Path

import pandas as pd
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
