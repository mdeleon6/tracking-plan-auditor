"""Render the app pages without a browser and check they show without errors."""

import pickle
from pathlib import Path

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
