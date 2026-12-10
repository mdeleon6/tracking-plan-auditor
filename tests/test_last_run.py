"""Check the last run and its drafts come back after a refresh, and never when they are stale."""

import pickle
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import last_run
import plan

ROOT = Path(__file__).parent.parent
SNAPSHOT = ROOT / "demo" / "results.pkl"


def save_a_run_with_a_draft(results: dict) -> None:
    """Run in a session: keep a run, as Run audit does, then a draft, as Draft ticket does."""
    import streamlit as st

    import last_run

    last_run.remember(results, last_run.inputs_fingerprint())
    st.session_state["drafts"]["events_1"] = "A drafted ticket"
    last_run.save()


def new_session() -> AppTest:
    """Open the app in a new session, as a browser refresh or an app restart does."""
    return AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()


@pytest.fixture
def plan_copy(tmp_path, monkeypatch):
    """A copy of the tracking plan the tests can change."""
    folder = tmp_path / "plan"
    shutil.copytree(ROOT / "tracking_plan", folder)
    monkeypatch.setattr(plan, "PLAN_DIR", folder)
    return folder


def test_the_last_run_and_its_drafts_come_back_in_a_new_session(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run().exception

    page = new_session()

    assert not page.exception
    assert page.session_state["drafts"] == {"events_1": "A drafted ticket"}
    assert set(page.session_state["results"]) == set(results)
    assert last_run.LAST_RUN.exists()


def test_a_run_made_with_other_plan_files_is_not_shown_but_comes_back_when_they_do(plan_copy):
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    events = plan_copy / "events.csv"
    original = events.read_bytes()
    events.write_bytes(original + b"\n")

    page = new_session()

    assert not page.exception
    assert "results" not in page.session_state
    assert last_run.LAST_RUN.exists()

    events.write_bytes(original)

    assert new_session().session_state["drafts"] == {"events_1": "A drafted ticket"}


def test_an_excel_lock_file_does_not_drop_the_run(plan_copy):
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    (plan_copy / "~$events.csv").write_bytes(b"lock")

    assert "results" in new_session().session_state


def test_an_unreadable_saved_run_is_dropped(plan_copy):
    last_run.LAST_RUN.write_bytes(b"cut short")

    page = new_session()

    assert not page.exception
    assert "results" not in page.session_state
    assert not last_run.LAST_RUN.exists()


def test_results_and_tickets_say_when_the_run_was_made(plan_copy):
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )

    for name in ("results.py", "tickets.py"):
        page = AppTest.from_file(str(ROOT / "app_pages" / name), default_timeout=60)
        with open(last_run.LAST_RUN, "rb") as f:
            for key, value in pickle.load(f).items():
                page.session_state[key] = value
        page.run()

        assert not page.exception
        assert any(caption.value.startswith("Last run: ") for caption in page.caption), name


def keep_a_run(results: dict, name: str) -> None:
    """Run in a session: keep a run, as Run audit does, and note its id."""
    import streamlit as st

    import last_run

    last_run.remember(results, last_run.inputs_fingerprint())
    st.session_state["name"] = name


def draft_and_save(key: str) -> None:
    """Run in a session: add a draft and save, as Draft ticket does, noting whether it was kept."""
    import streamlit as st

    import last_run

    st.session_state["drafts"][key] = f"Draft {key}"
    st.session_state["kept"] = last_run.save()


def test_an_older_tab_does_not_overwrite_a_newer_run(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    newer = AppTest.from_function(keep_a_run, args=(results, "newer")).run()
    newer_id = newer.session_state["run_id"]

    # The older tab drafts a ticket afterwards.
    older.session_state["drafts"]["events_1"] = "Draft events_1"
    script = AppTest.from_function(draft_and_save, args=("events_2",))
    for key in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[key] = older.session_state[key]
    script = script.run()

    assert not script.exception
    assert script.session_state["kept"] is False
    assert last_run.read_saved()["run_id"] == newer_id


def test_two_tabs_on_the_same_run_keep_each_others_drafts(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(keep_a_run, args=(results, "run")).run().exception
    first, second = new_session(), new_session()

    for tab, key in ((first, "events_1"), (second, "events_2")):
        script = AppTest.from_function(draft_and_save, args=(key,))
        for name in ("results", "drafts", "ran_at", "inputs", "run_id"):
            script.session_state[name] = tab.session_state[name]
        assert script.run().session_state["kept"] is True

    assert set(last_run.read_saved()["drafts"]) == {"events_1", "events_2"}
    assert not list(last_run.LAST_RUN.parent.glob("*.new"))


def test_a_saved_run_locked_for_a_moment_is_kept_for_the_next_page_load(plan_copy, monkeypatch):
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )

    def locked(path, *args, **kwargs):
        if Path(path) == last_run.LAST_RUN:
            raise PermissionError(13, "The file is in use by another process")
        return open(path, *args, **kwargs)

    monkeypatch.setattr(last_run, "open", locked, raising=False)
    page = new_session()

    assert not page.exception
    assert "results" not in page.session_state
    assert last_run.LAST_RUN.exists()

    monkeypatch.delattr(last_run, "open")
    assert new_session().session_state["drafts"] == {"events_1": "A drafted ticket"}


def save_a_draft_in_a_session_from_before_runs_were_saved(results: dict) -> None:
    """Run in a session that has results and drafts but no run id, run time or fingerprint."""
    import streamlit as st

    import last_run

    st.session_state["results"] = results
    st.session_state["drafts"] = {"events_1": "A drafted ticket"}
    st.session_state["kept"] = last_run.save()


def test_a_session_from_before_runs_were_saved_drafts_without_crashing(plan_copy):
    page = AppTest.from_function(
        save_a_draft_in_a_session_from_before_runs_were_saved, args=(pickle.loads(SNAPSHOT.read_bytes()),)
    ).run()

    assert not page.exception
    assert page.session_state["kept"] is False
    assert not last_run.LAST_RUN.exists()


def test_the_save_lock_lets_one_save_in_at_a_time():
    import threading
    import time

    order = []
    inside, release = threading.Event(), threading.Event()

    def first():
        with last_run.save_lock():
            order.append("first in")
            inside.set()
            release.wait(5)
            order.append("first out")

    def second():
        with last_run.save_lock():
            order.append("second in")

    holder = threading.Thread(target=first)
    holder.start()
    assert inside.wait(5)
    waiter = threading.Thread(target=second)
    waiter.start()
    time.sleep(0.2)
    assert order == ["first in"]

    release.set()
    holder.join(5)
    waiter.join(5)
    assert order == ["first in", "first out", "second in"]


def test_a_lock_file_left_behind_does_not_block_saving(plan_copy):
    assert not AppTest.from_function(keep_a_run, args=(pickle.loads(SNAPSHOT.read_bytes()), "run")).run().exception
    lock = last_run.LAST_RUN.with_name(last_run.LAST_RUN.name + ".lock")
    lock.write_bytes(b"left by an app that stopped mid-save")
    tab = new_session()

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[name] = tab.session_state[name]
    script = script.run()

    assert script.session_state["kept"] is True
    assert set(last_run.read_saved()["drafts"]) == {"events_1"}


def test_a_save_waits_for_another_copy_of_the_app(plan_copy, monkeypatch):
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)
    lock = last_run.LAST_RUN.with_name(last_run.LAST_RUN.name + ".lock")

    # Another copy of the app holds the lock through a handle of its own.
    with open(lock, "a+b") as other_app:
        last_run.lock_file(other_app)
        with pytest.raises(OSError, match="another copy of the app is still saving"), last_run.save_lock():
            pass
        last_run.unlock_file(other_app)

    with last_run.save_lock():
        pass


def test_a_save_that_cant_get_the_lock_says_so(plan_copy, monkeypatch):
    assert not AppTest.from_function(keep_a_run, args=(pickle.loads(SNAPSHOT.read_bytes()), "run")).run().exception
    tab = new_session()
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)

    with last_run.save_lock():
        script = AppTest.from_function(draft_and_save, args=("events_1",))
        for name in ("results", "drafts", "ran_at", "inputs", "run_id"):
            script.session_state[name] = tab.session_state[name]
        script = script.run()

    assert script.exception[0].message == "another tab is still saving"


def test_rebuilding_the_duckdb_database_drops_the_saved_run(tmp_path, monkeypatch, plan_copy):
    import os

    import settings

    database = tmp_path / "shop.duckdb"
    database.write_bytes(b"the data")
    copy = tmp_path / "settings.toml"
    copy.write_text(
        settings.settings_text(settings.load_settings() | {"source": "duckdb", "database": str(database)}),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    before = last_run.inputs_fingerprint()

    database.write_bytes(b"the data, rebuilt")
    later = os.stat(database).st_mtime_ns + 1_000_000_000
    os.utime(database, ns=(later, later))

    assert before is not None
    assert last_run.inputs_fingerprint() != before


def check_the_session(results: dict, inputs: str) -> None:
    """Run in a session holding a run made with the given inputs, as a page load does."""
    import streamlit as st

    import last_run

    if "checked" not in st.session_state:
        st.session_state.update(results=results, drafts={"events_1": "A draft"}, inputs=inputs, checked=True)
    last_run.restore()


def test_a_session_run_made_with_other_inputs_is_dropped_on_the_next_page_load(plan_copy):
    page = AppTest.from_function(
        check_the_session, args=(pickle.loads(SNAPSHOT.read_bytes()), "made with other plan files")
    ).run()

    assert not page.exception
    assert "results" not in page.session_state
    assert "drafts" not in page.session_state


def test_a_session_run_made_with_the_same_inputs_is_kept(plan_copy):
    page = AppTest.from_function(
        check_the_session, args=(pickle.loads(SNAPSHOT.read_bytes()), last_run.inputs_fingerprint())
    ).run()

    assert page.session_state["drafts"] == {"events_1": "A draft"}


def test_a_newer_run_made_with_other_inputs_is_replaced_by_this_tabs_run(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    events = plan_copy / "events.csv"
    original = events.read_bytes()

    # Another tab runs on other plan files, then they are changed back, so the older tab's run matches again.
    events.write_bytes(original + b"\n")
    assert not AppTest.from_function(keep_a_run, args=(results, "newer")).run().exception
    events.write_bytes(original)

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for key in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[key] = older.session_state[key]
    script = script.run()

    assert not script.exception
    assert script.session_state["kept"] is True
    assert last_run.read_saved()["run_id"] == older.session_state["run_id"]
    assert new_session().session_state["drafts"] == {"events_1": "Draft events_1"}


def keep_a_run_made_before_the_plan_changed(results: dict, events: str) -> None:
    """Run in a session: take the fingerprint, as Run audit does, then change the plan while the run goes on."""
    import streamlit as st

    import last_run

    inputs = last_run.inputs_fingerprint()
    with open(events, "ab") as f:
        f.write(b"\n")
    try:
        last_run.remember(results, inputs)
    except OSError as error:
        st.session_state["message"] = str(error)


def test_a_run_out_of_date_when_it_finishes_does_not_replace_the_saved_run(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    events = plan_copy / "events.csv"
    original = events.read_bytes()
    # Another tab's run, made with the plan as it will be once this tab's slow run finishes.
    events.write_bytes(original + b"\n")
    current = AppTest.from_function(keep_a_run, args=(results, "current")).run()
    events.write_bytes(original)

    page = AppTest.from_function(keep_a_run_made_before_the_plan_changed, args=(results, str(events))).run()

    assert not page.exception
    assert page.session_state["message"].startswith("the settings, tracking plan files or data changed while it ran")
    assert "results" in page.session_state
    assert last_run.read_saved()["run_id"] == current.session_state["run_id"]


def test_a_newer_run_is_kept_while_the_inputs_cant_be_read(plan_copy, monkeypatch):
    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    newer = AppTest.from_function(keep_a_run, args=(results, "newer")).run()
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda: None)

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for key in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[key] = older.session_state[key]
    script = script.run()

    assert script.session_state["kept"] is False
    assert last_run.read_saved()["run_id"] == newer.session_state["run_id"]


def test_a_newer_run_that_failed_to_save_replaces_the_older_one_with_its_first_draft(plan_copy):
    from datetime import timedelta

    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    older_id = older.session_state["run_id"]

    # A newer run whose own save failed (e.g. the lock was busy), so the file still holds the older run.
    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in ("results", "inputs"):
        script.session_state[name] = older.session_state[name]
    script.session_state["drafts"] = {}
    script.session_state["ran_at"] = older.session_state["ran_at"] + timedelta(minutes=5)
    script.session_state["run_id"] = "newer"
    script = script.run()

    assert script.session_state["kept"] is True
    saved = last_run.read_saved()
    assert (saved["run_id"], set(saved["drafts"])) == ("newer", {"events_1"})
    assert saved["run_id"] != older_id


def test_other_files_in_the_plan_folder_do_not_change_the_fingerprint(plan_copy):
    before = last_run.inputs_fingerprint()
    (plan_copy / "notes.csv").write_text("anything", encoding="utf-8")
    (plan_copy / "~$events.csv").write_bytes(b"lock")

    assert last_run.inputs_fingerprint() == before


def keep_a_run_that_cant_be_fingerprinted(results: dict) -> None:
    """Run in a session: keep a run whose inputs couldn't be read, then on each later page load check it."""
    import streamlit as st

    import last_run

    if "message" in st.session_state:
        last_run.restore()
        return
    try:
        last_run.remember(results, None)
    except OSError as error:
        st.session_state["message"] = str(error)


def test_a_run_that_cant_be_fingerprinted_is_shown_once_and_never_saved(plan_copy, monkeypatch):
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda: None)
    page = AppTest.from_function(keep_a_run_that_cant_be_fingerprinted, args=(pickle.loads(SNAPSHOT.read_bytes()),))
    page = page.run()

    assert not page.exception
    assert page.session_state["message"].startswith("the settings or tracking plan files couldn't be read")
    assert "results" in page.session_state

    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state
    assert not last_run.LAST_RUN.exists()


def test_a_run_is_hidden_while_the_inputs_cant_be_read_and_comes_back_once_they_can(plan_copy, monkeypatch):
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run().exception
    page = new_session()
    assert "results" in page.session_state

    # E.g. the DuckDB file is being rebuilt: the run can't be checked against it, so it isn't shown as current.
    fingerprint = last_run.inputs_fingerprint
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda: None)
    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state
    assert last_run.LAST_RUN.exists()

    monkeypatch.setattr(last_run, "inputs_fingerprint", fingerprint)
    page = page.run()

    assert page.session_state["drafts"] == {"events_1": "A drafted ticket"}


def test_a_run_that_cant_be_fingerprinted_is_dropped_once_the_inputs_can_be_read(plan_copy):
    # The plan files may have changed since it ran, and nothing says whether they did.
    page = AppTest.from_function(keep_a_run_that_cant_be_fingerprinted, args=(pickle.loads(SNAPSHOT.read_bytes()),))
    page = page.run().run()

    assert not page.exception
    assert "results" not in page.session_state


def test_an_unreadable_saved_run_is_only_deleted_under_the_lock(plan_copy, monkeypatch):
    last_run.LAST_RUN.write_bytes(b"cut short")
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)

    with last_run.save_lock():  # Another tab is saving.
        page = new_session()
        assert not page.exception
        assert last_run.LAST_RUN.exists()

    assert not new_session().exception
    assert not last_run.LAST_RUN.exists()


def test_reading_the_saved_run_waits_for_a_save(plan_copy, monkeypatch):
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)

    with last_run.save_lock(), pytest.raises(OSError, match="another tab is still saving"):
        last_run.read_saved()


def test_runs_either_side_of_the_clocks_going_back_compare_in_the_right_order(plan_copy):
    from datetime import datetime, timedelta, timezone

    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    # The saved run at 1:30 summer time; this tab's run 40 minutes later, at 1:10 winter time.
    saved = last_run.read_saved()
    saved["ran_at"] = datetime(2026, 11, 1, 1, 30, tzinfo=timezone(timedelta(hours=-4)))
    last_run.LAST_RUN.write_bytes(pickle.dumps(saved))

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in ("results", "inputs"):
        script.session_state[name] = older.session_state[name]
    script.session_state["drafts"] = {}
    script.session_state["ran_at"] = datetime(2026, 11, 1, 1, 10, tzinfo=timezone(timedelta(hours=-5)))
    script.session_state["run_id"] = "later"
    script = script.run()

    assert script.session_state["kept"] is True
    assert last_run.read_saved()["run_id"] == "later"


def test_run_times_without_a_time_zone_are_never_compared(plan_copy):
    from datetime import datetime

    results = pickle.loads(SNAPSHOT.read_bytes())
    tab = AppTest.from_function(keep_a_run, args=(results, "run")).run()
    saved = last_run.read_saved()
    saved["ran_at"] = datetime(2026, 12, 9, 14, 5)  # As runs were saved before.
    last_run.LAST_RUN.write_bytes(pickle.dumps(saved))
    assert last_run.read_saved() is None

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in ("results", "drafts", "inputs", "run_id"):
        script.session_state[name] = tab.session_state[name]
    script.session_state["ran_at"] = datetime(2026, 12, 9, 14, 5)
    script = script.run()

    assert not script.exception
    assert script.session_state["kept"] is False


def test_changes_duckdb_keeps_in_its_wal_file_make_the_run_stale(tmp_path, monkeypatch):
    import duckdb

    import settings

    database = tmp_path / "shop.duckdb"
    with duckdb.connect(str(database)) as con:
        con.sql("CREATE TABLE purchase AS SELECT DATE '2026-01-05' AS event_date")
    copy = tmp_path / "settings.toml"
    copy.write_text(
        settings.settings_text(settings.load_settings() | {"source": "duckdb", "database": str(database)}),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    before = last_run.inputs_fingerprint()

    # A loader stopped before DuckDB copied its changes into the database file leaves them in the .wal file.
    database.with_name("shop.duckdb.wal").write_bytes(b"new rows")

    assert before is not None
    assert last_run.inputs_fingerprint() != before


def fingerprint_after(tmp_path, monkeypatch, pattern: str, replacement: str) -> tuple[str, str]:
    """The fingerprint of a copy of settings.toml, before and after one change to its text."""
    import re

    import settings

    copy = tmp_path / "settings.toml"
    text = settings.SETTINGS_PATH.read_text(encoding="utf-8")
    copy.write_text(text, encoding="utf-8")
    monkeypatch.setattr(settings, "SETTINGS_PATH", copy)
    before = last_run.inputs_fingerprint()
    changed = re.sub(pattern, replacement, text, count=1, flags=re.MULTILINE)
    assert changed != text
    copy.write_text(changed, encoding="utf-8")
    return before, last_run.inputs_fingerprint()


@pytest.mark.parametrize(
    ("pattern", "replacement"),
    [
        (r"^billing_project = .*$", 'billing_project = "another-project"'),
        (r"^last_complete_days_ago = .*$", "last_complete_days_ago = 9"),
        (r"^duckdb_start_date = .*$", 'duckdb_start_date = "20260102"'),  # The other source's.
        (r"^# Days with fewer records", "# Days with fewer rows"),  # A comment.
    ],
)
def test_settings_the_run_doesnt_use_keep_its_fingerprint(tmp_path, monkeypatch, pattern, replacement):
    before, after = fingerprint_after(tmp_path, monkeypatch, pattern, replacement)

    assert before is not None
    assert after == before


@pytest.mark.parametrize(
    ("pattern", "replacement"),
    [
        (r"^table = .*$", 'table = "project.dataset.events_*"'),
        (r"^bigquery_end_date = .*$", 'bigquery_end_date = "20210130"'),
        (r"^min_coverage = .*$", "min_coverage = 0.9"),
        (r"^min_records_per_day = .*$", "min_records_per_day = 2"),
        (r'^source = "bigquery"$', 'source = "duckdb"'),
    ],
)
def test_settings_the_run_uses_change_its_fingerprint(tmp_path, monkeypatch, pattern, replacement):
    before, after = fingerprint_after(tmp_path, monkeypatch, pattern, replacement)

    assert after != before
