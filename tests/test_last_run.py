"""Check the last run and its drafts come back after a refresh, and never when they are stale."""

import contextlib
import os
import pickle
import shutil
from pathlib import Path

import pytest
from streamlit.runtime.scriptrunner.script_runner import ScriptRunner
from streamlit.runtime.scriptrunner_utils.script_requests import RerunData
from streamlit.testing.v1 import AppTest

import last_run
import plan

ROOT = Path(__file__).parent.parent
SNAPSHOT = ROOT / "demo" / "results.pkl"
# The real BigQuery data check, kept before the stand-in every test gets replaces it (see conftest).
REAL_DATA_VERSION = last_run.bigquery_data_version


def save_a_run_with_a_draft(results: dict) -> None:
    """Run in a session: keep a run, as Run audit does, then a draft, as Draft ticket does."""
    import streamlit as st

    import last_run

    last_run.remember(results, last_run.inputs_fingerprint())
    st.session_state["drafts"]["events_1"] = "A drafted ticket"
    last_run.save()


def saved_runs() -> list[dict]:
    """Return every readable saved run, newest first."""
    runs = [last_run.read_run(path) for path in last_run.RUNS.glob("*.pkl")]
    return sorted((run for run in runs if run), key=lambda run: run["ran_at"], reverse=True)


def save_run(run: dict) -> None:
    """Write a run straight to its file, as an earlier save would have."""
    last_run.RUNS.mkdir(exist_ok=True)
    last_run.run_file(run["inputs"], run["run_id"]).write_bytes(pickle.dumps(run))


def unreadable_run() -> Path:
    """Write a cut-short run file, named as one made with the current inputs."""
    last_run.RUNS.mkdir(exist_ok=True)
    path = last_run.run_file(last_run.inputs_fingerprint(), "cut-short")
    path.write_bytes(b"cut short")
    return path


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
    assert len(saved_runs()) == 1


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
    assert len(saved_runs()) == 1

    events.write_bytes(original)

    assert new_session().session_state["drafts"] == {"events_1": "A drafted ticket"}


def test_other_files_in_the_plan_folder_do_not_drop_the_run(plan_copy):
    # Requirement: only the plan files the audit reads decide whether a saved run is current: not Excel's lock file
    # for an open plan file, nor notes kept next to the plan.
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    (plan_copy / "~$events.csv").write_bytes(b"lock")
    (plan_copy / "notes.csv").write_text("anything", encoding="utf-8")

    assert "results" in new_session().session_state


@pytest.mark.parametrize(
    "contents",
    [
        b"cut short",
        b"\x80\x04\x8c\x02\xff\xfe\x94.",  # Text no pickle could hold.
        b"\x80\x04\x8e" + (2**63 + 5).to_bytes(8, "little") + b"x",  # A length no pickle could hold.
    ],
    ids=["cut short", "bad text", "impossible length"],
)
def test_an_unreadable_saved_run_is_dropped(plan_copy, contents):
    # Requirement: a run file that can only be bad bytes is deleted, so it never takes a place among the runs kept.
    path = unreadable_run()
    path.write_bytes(contents)

    page = new_session()

    assert not page.exception
    assert "results" not in page.session_state
    assert not path.exists()


@pytest.mark.parametrize(
    "contents",
    [
        b"cno_such_module\nThing\n(tR.",  # Whole, but holding a class a library update moved.
        pickle.dumps({"results": {}, "a key a later version adds": 1}),  # Whole, but saved by another version.
    ],
    ids=["class moved", "another version"],
)
def test_a_saved_run_this_version_cant_read_is_never_deleted(plan_copy, contents):
    # Requirement: only a broken run file (cut short or garbled) is deleted. A whole one this version can't read, e.g.
    # after a pandas update, is skipped and kept, so its paid drafts come back with a version that reads it.
    last_run.RUNS.mkdir(exist_ok=True)
    path = last_run.run_file(last_run.inputs_fingerprint(), "unreadable-here")
    path.write_bytes(contents)

    page = new_session()

    assert not page.exception
    assert "results" not in page.session_state
    assert path.read_bytes() == contents


def test_results_and_tickets_say_when_the_run_was_made(plan_copy):
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )

    for name in ("results.py", "tickets.py"):
        page = AppTest.from_file(str(ROOT / "app_pages" / name), default_timeout=60)
        for key, value in saved_runs()[0].items():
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


def test_a_draft_on_an_older_run_shows_with_the_newer_run_made_with_the_same_inputs(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    newer = AppTest.from_function(keep_a_run, args=(results, "newer")).run()

    # The older tab drafts a ticket afterwards.
    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for key in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[key] = older.session_state[key]
    script = script.run()

    assert not script.exception
    assert script.session_state["kept"] is True
    page = new_session()
    assert page.session_state["run_id"] == newer.session_state["run_id"]
    assert page.session_state["drafts"] == {"events_1": "Draft events_1"}


def test_a_new_run_keeps_the_drafts_of_the_run_it_replaces(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run().exception

    newer = AppTest.from_function(keep_a_run, args=(results, "newer")).run()

    assert newer.session_state["drafts"] == {"events_1": "A drafted ticket"}
    assert [run["run_id"] for run in saved_runs()] == [newer.session_state["run_id"]]


def test_two_tabs_on_the_same_run_keep_each_others_drafts(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(keep_a_run, args=(results, "run")).run().exception
    first, second = new_session(), new_session()

    for tab, key in ((first, "events_1"), (second, "events_2")):
        script = AppTest.from_function(draft_and_save, args=(key,))
        for name in ("results", "drafts", "ran_at", "inputs", "run_id"):
            script.session_state[name] = tab.session_state[name]
        assert script.run().session_state["kept"] is True

    assert set(saved_runs()[0]["drafts"]) == {"events_1", "events_2"}
    assert not list(last_run.RUNS.glob("*.new"))


def test_a_saved_run_locked_for_a_moment_is_kept_for_the_next_page_load(plan_copy, monkeypatch):
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )

    def locked(path, *args, **kwargs):
        if Path(path).suffix == ".pkl":
            raise PermissionError(13, "The file is in use by another process")
        return open(path, *args, **kwargs)

    monkeypatch.setattr(last_run, "open", locked, raising=False)
    page = new_session()

    assert not page.exception
    assert "results" not in page.session_state
    assert list(last_run.RUNS.glob("*.pkl"))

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
    assert not list(last_run.RUNS.glob("*.pkl"))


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
    lock = last_run.RUNS / ".lock"
    lock.write_bytes(b"left by an app that stopped mid-save")
    tab = new_session()

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[name] = tab.session_state[name]
    script = script.run()

    assert script.session_state["kept"] is True
    assert set(saved_runs()[0]["drafts"]) == {"events_1"}


def test_a_save_waits_for_another_copy_of_the_app(plan_copy, monkeypatch):
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)
    last_run.RUNS.mkdir()
    lock = last_run.RUNS / ".lock"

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


def test_tabs_on_other_inputs_never_replace_each_others_runs(plan_copy):
    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()
    events = plan_copy / "events.csv"
    original = events.read_bytes()

    # Another tab runs on other plan files and drafts a ticket, then they are changed back.
    events.write_bytes(original + b"\n")
    other = AppTest.from_function(keep_a_run, args=(results, "other")).run()
    script = AppTest.from_function(draft_and_save, args=("events_2",))
    for key in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[key] = other.session_state[key]
    assert script.run().session_state["kept"] is True
    events.write_bytes(original)

    # The first tab drafts a ticket on its own run.
    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for key in ("results", "drafts", "ran_at", "inputs", "run_id"):
        script.session_state[key] = older.session_state[key]
    script = script.run()

    assert not script.exception
    assert script.session_state["kept"] is True
    assert new_session().session_state["drafts"] == {"events_1": "Draft events_1"}
    events.write_bytes(original + b"\n")
    assert new_session().session_state["drafts"] == {"events_2": "Draft events_2"}


def keep_a_run_made_before_the_plan_changed(results: dict, events: str) -> None:
    """Run in a session: take the fingerprint, as Run audit does, then change the plan outside the app while the run
    goes on. Each later run of the script is a page load."""
    import streamlit as st

    import last_run

    if "message" in st.session_state:
        last_run.restore()
        return
    inputs = last_run.inputs_fingerprint(fresh=True)
    with open(events, "ab") as f:
        f.write(b"\n")
    try:
        last_run.remember(results, inputs)
    except last_run.RunNotKeptError as error:
        st.session_state["message"] = str(error)


def test_a_run_whose_plan_changed_while_it_ran_is_shown_once_and_never_kept(plan_copy):
    # Requirement: a run whose inputs changed while it ran may mix old and new, so it is shown once with why, never
    # saved, never brought back with either the old or the new inputs, and leaves other runs as they were.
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
    assert "results" in page.session_state  # Shown this once.
    mixed_run = page.session_state["run_id"]

    page = page.run()  # The next page load, with the plan as it is now.

    assert not page.exception
    # The other tab's run, made with the plan as it is now, is the current one; the mixed run is gone.
    assert page.session_state["run_id"] == current.session_state["run_id"]
    assert [run["run_id"] for run in saved_runs()] == [current.session_state["run_id"]]

    events.write_bytes(original)  # The plan changed back, as when the run started.

    page = page.run()

    assert "results" not in page.session_state
    assert mixed_run not in [run["run_id"] for run in saved_runs()]


def test_a_draft_on_a_run_whose_plan_changed_while_it_ran_never_saves_it(plan_copy):
    # Requirement: no later save, e.g. drafting a ticket, saves a run that may mix old and new inputs.
    results = pickle.loads(SNAPSHOT.read_bytes())
    events = plan_copy / "events.csv"
    original = events.read_bytes()
    page = AppTest.from_function(keep_a_run_made_before_the_plan_changed, args=(results, str(events))).run()
    events.write_bytes(original)  # Changed back, so the old fingerprint matches again.

    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in last_run.KEYS:
        script.session_state[name] = page.session_state[name]
    script = script.run()

    assert not script.exception
    assert script.session_state["kept"] is False
    assert not saved_runs()


def test_a_run_whose_first_save_failed_is_saved_with_its_first_draft(plan_copy):
    from datetime import timedelta

    results = pickle.loads(SNAPSHOT.read_bytes())
    older = AppTest.from_function(keep_a_run, args=(results, "older")).run()

    # A newer run whose own save failed (e.g. the lock was busy).
    script = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in ("results", "inputs"):
        script.session_state[name] = older.session_state[name]
    script.session_state["drafts"] = {}
    script.session_state["ran_at"] = older.session_state["ran_at"] + timedelta(minutes=5)
    script.session_state["run_id"] = "newer"
    script = script.run()

    assert script.session_state["kept"] is True
    newest = saved_runs()[0]
    assert (newest["run_id"], set(newest["drafts"])) == ("newer", {"events_1"})
    assert new_session().session_state["run_id"] == "newer"


def test_a_new_run_deletes_older_runs_and_leftovers_beyond_what_it_keeps(plan_copy, monkeypatch):
    monkeypatch.setattr(last_run, "KEEP_RUNS", 3)
    results = pickle.loads(SNAPSHOT.read_bytes())
    first = AppTest.from_function(keep_a_run, args=(results, "first")).run()
    template = {key: first.session_state[key] for key in last_run.KEYS}
    # Runs made with other inputs, the oldest saved first.
    for number in range(4):
        save_run(template | {"inputs": f"other inputs {number}", "run_id": f"other{number}"})
        path = last_run.run_file(f"other inputs {number}", f"other{number}")
        os.utime(path, ns=(number * 1_000_000_000, number * 1_000_000_000))
    (last_run.RUNS / "left by a crash.pkl.1234.new").write_bytes(b"half a run")

    newer = AppTest.from_function(keep_a_run, args=(results, "newer")).run()

    assert sorted(run["run_id"] for run in saved_runs()) == sorted([newer.session_state["run_id"], "other2", "other3"])
    assert not list(last_run.RUNS.glob("*.new"))


def keep_a_run_that_cant_be_fingerprinted(results: dict) -> None:
    """Run in a session: keep a run whose inputs couldn't be read, then on each later page load check it."""
    import streamlit as st

    import last_run

    if "message" in st.session_state:
        last_run.restore()
        return
    try:
        last_run.remember(results, None)
    except last_run.RunNotKeptError as error:
        st.session_state["message"] = str(error)


def test_a_run_that_cant_be_fingerprinted_is_shown_once_and_never_saved(plan_copy, monkeypatch):
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)
    page = AppTest.from_function(keep_a_run_that_cant_be_fingerprinted, args=(pickle.loads(SNAPSHOT.read_bytes()),))
    page = page.run()

    assert not page.exception
    assert page.session_state["message"].startswith("the settings, tracking plan files or data couldn't be read")
    assert "results" in page.session_state

    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state
    assert not list(last_run.RUNS.glob("*.pkl"))


def test_a_run_is_hidden_while_the_inputs_cant_be_read_and_comes_back_once_they_can(plan_copy, monkeypatch):
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run().exception
    page = new_session()
    assert "results" in page.session_state

    # E.g. the DuckDB file is being rebuilt: the run can't be checked against it, so it isn't shown as current.
    fingerprint = last_run.inputs_fingerprint
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)
    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state
    assert len(saved_runs()) == 1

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
    path = unreadable_run()
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)

    with last_run.save_lock():  # Another tab is saving.
        page = new_session()
        assert not page.exception
        assert path.exists()

    assert not new_session().exception
    assert not path.exists()


def test_the_newest_run_is_shown_even_across_the_clocks_going_back(plan_copy):
    from datetime import datetime, timedelta, timezone

    results = pickle.loads(SNAPSHOT.read_bytes())
    tab = AppTest.from_function(keep_a_run, args=(results, "run")).run()
    run = {key: tab.session_state[key] for key in last_run.KEYS}
    # One run at 1:30 summer time, and one 40 minutes later, at 1:10 winter time.
    save_run(run | {"run_id": "earlier", "ran_at": datetime(2026, 11, 1, 1, 30, tzinfo=timezone(timedelta(hours=-4)))})
    save_run(run | {"run_id": "later", "ran_at": datetime(2026, 11, 1, 1, 10, tzinfo=timezone(timedelta(hours=-5)))})
    last_run.run_file(run["inputs"], run["run_id"]).unlink()

    assert new_session().session_state["run_id"] == "later"


def test_run_times_without_a_time_zone_are_never_compared(plan_copy):
    from datetime import datetime

    results = pickle.loads(SNAPSHOT.read_bytes())
    tab = AppTest.from_function(keep_a_run, args=(results, "run")).run()
    path = last_run.run_file(tab.session_state["inputs"], tab.session_state["run_id"])
    saved = last_run.read_run(path)
    saved["ran_at"] = datetime(2026, 12, 9, 14, 5)  # As runs were saved before.
    path.write_bytes(pickle.dumps(saved))
    assert last_run.read_run(path) is None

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


def test_a_page_load_never_reads_runs_while_another_tab_is_saving(plan_copy, monkeypatch):
    # Requirement: saved runs are only read under the save lock, so a page never reads one half written; once the
    # save is done, the next page load brings the run back.
    assert (
        not AppTest.from_function(save_a_run_with_a_draft, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run().exception
    )
    monkeypatch.setattr(last_run, "LOCK_WAIT_SECONDS", 0.2)

    with last_run.save_lock():  # Another tab is saving.
        page = new_session()
        assert not page.exception
        assert "results" not in page.session_state

    assert new_session().session_state["drafts"] == {"events_1": "A drafted ticket"}


def test_the_inputs_lock_is_held_by_one_holder_at_a_time():
    # Requirement: while an audit holds it, no other audit or settings save can, and it is free again afterwards.
    with last_run.inputs_lock() as first:
        assert first is True
        assert last_run.audit_running()
        with last_run.inputs_lock() as second:
            assert second is False

    assert not last_run.audit_running()
    with last_run.inputs_lock() as again:
        assert again is True


def test_the_inputs_lock_is_refused_while_another_copy_of_the_app_holds_it():
    # Requirement: two copies of the app (e.g. the desktop app opened twice) share the lock too.
    last_run.RUNS.mkdir()
    with open(last_run.RUNS / ".inputs.lock", "a+b") as other_app:
        last_run.lock_file(other_app)
        with last_run.inputs_lock() as held:
            assert held is False
        last_run.unlock_file(other_app)

    with last_run.inputs_lock() as held:
        assert held is True


def test_the_inputs_lock_is_freed_when_its_holder_fails():
    # Requirement: an audit that fails or crashes never leaves settings locked.
    with pytest.raises(RuntimeError), last_run.inputs_lock():
        raise RuntimeError("the audit failed")

    assert not last_run.audit_running()


def table_metadata(versions: list[str]):
    """A stand-in for BigQuery that answers each metadata query with the next version of the export's tables, and
    notes the SQL it was sent."""
    import pandas as pd

    answers = iter(versions)
    sent = []

    def run_query(sql, timeout=None):
        sent.append(sql)
        return pd.DataFrame({"table_id": ["events_20201101"], "last_modified_time": [next(answers)], "row_count": [10]})

    return run_query, sent


@pytest.fixture
def real_export_check(monkeypatch):
    """Use the real BigQuery data check in place of the stand-in every test gets, with nothing asked yet."""
    monkeypatch.setattr(last_run, "bigquery_data_version", REAL_DATA_VERSION)
    monkeypatch.setattr(last_run, "DATA_VERSIONS", {})


def test_the_export_check_reads_only_metadata_of_the_tables_in_the_dates(monkeypatch, real_export_check):
    # Requirement: no data is scanned, only the daily tables in the audit dates are listed, views and intraday aren't.
    run_query, sent = table_metadata(["t1"])
    monkeypatch.setattr(last_run, "run_query", run_query)
    saved = {
        "billing_project": "p",
        "table": "project.dataset.events_*",
        "start_date": "20201101",
        "end_date": "20210131",
    }

    last_run.bigquery_data_version(saved, fresh=True)

    assert sent == [
        (
            "SELECT table_id, last_modified_time, row_count FROM `project.dataset.__TABLES__` "
            "WHERE table_id BETWEEN 'events_20201101' AND 'events_20210131' AND type = 1 ORDER BY table_id"
        )
    ]


def test_a_changed_export_table_makes_the_run_stale(monkeypatch, real_export_check):
    # Requirement: a re-export or backfill of a day in the dates changes the fingerprint, so the old run isn't current.
    run_query, _ = table_metadata(["changed at 1:00", "changed at 2:00"])
    monkeypatch.setattr(last_run, "run_query", run_query)

    before = last_run.inputs_fingerprint(fresh=True)
    after = last_run.inputs_fingerprint(fresh=True)

    assert before is not None
    assert after != before


def test_the_export_check_is_reused_between_clicks_but_a_run_always_asks(monkeypatch, real_export_check):
    # Requirement: a click doesn't wait on BigQuery within DATA_CHECK_SECONDS, but a run's own fingerprints always ask.
    run_query, sent = table_metadata(["first", "second", "third"])
    monkeypatch.setattr(last_run, "run_query", run_query)

    first = last_run.inputs_fingerprint(fresh=True)
    assert last_run.inputs_fingerprint() == first  # A click: the answer is reused.
    assert len(sent) == 1

    assert last_run.inputs_fingerprint(fresh=True) != first  # A run: BigQuery is asked again.
    assert len(sent) == 2

    monkeypatch.setattr(last_run, "DATA_CHECK_SECONDS", 0)
    last_run.inputs_fingerprint()  # Past DATA_CHECK_SECONDS, a click asks again too.
    assert len(sent) == 3


def test_when_bigquery_cant_be_asked_the_run_cant_be_checked(monkeypatch, real_export_check):
    # Requirement: inputs that can't be read give no fingerprint (the run would fail too), so no run is shown as current.
    def unreachable(sql, timeout=None):
        raise ValueError("BigQuery could not run the query: network down.")

    monkeypatch.setattr(last_run, "run_query", unreachable)

    assert last_run.inputs_fingerprint(fresh=True) is None


def test_a_slow_answer_replaces_a_failure_that_came_back_while_it_was_on_its_way(monkeypatch, real_export_check):
    # Requirement: a run's answer that arrives after another tab's page load gave up is kept, as it proves BigQuery
    # answers now, so later clicks don't say BigQuery isn't answering when it just answered.
    import threading

    import pandas as pd

    run_asked = threading.Event()
    page_load_failed = threading.Event()

    def run_query(sql, timeout=None):
        if timeout is not None:  # A page load's check, asked while the run's is on its way, and giving up.
            raise ValueError("BigQuery could not be reached: no answer in time.")
        run_asked.set()
        assert page_load_failed.wait(5)  # The run's own check, slow to answer.
        return pd.DataFrame({"table_id": ["events_20201101"], "last_modified_time": ["t1"], "row_count": [10]})

    monkeypatch.setattr(last_run, "run_query", run_query)
    saved = {
        "billing_project": "p",
        "table": "project.dataset.events_*",
        "start_date": "20201101",
        "end_date": "20201101",
    }
    answers = []
    run = threading.Thread(target=lambda: answers.append(last_run.bigquery_data_version(saved, fresh=True)))
    run.start()
    assert run_asked.wait(5)
    with pytest.raises(ValueError, match="no answer in time"):
        last_run.bigquery_data_version(saved, fresh=False)
    page_load_failed.set()
    run.join(5)

    assert not run.is_alive()
    assert last_run.bigquery_data_version(saved, fresh=False) == answers[0]  # A later click reuses the answer.


def test_a_page_load_that_times_out_never_replaces_the_answer_a_run_got_meanwhile(monkeypatch, real_export_check):
    # Requirement: when one tab's page-load check times out after another tab's run got an answer, the answer is kept,
    # so later clicks don't say BigQuery isn't answering when it just answered.
    import threading

    import pandas as pd

    asked = threading.Event()
    answered = threading.Event()

    def run_query(sql, timeout=None):
        if timeout is None:  # The run's own check.
            return pd.DataFrame({"table_id": ["events_20201101"], "last_modified_time": ["t1"], "row_count": [10]})
        asked.set()
        answered.wait(5)  # The page load's check, still waiting when the run's is answered.
        raise ValueError("BigQuery could not be reached: no answer in time.")

    monkeypatch.setattr(last_run, "run_query", run_query)
    saved = {
        "billing_project": "p",
        "table": "project.dataset.events_*",
        "start_date": "20201101",
        "end_date": "20201101",
    }
    said = []

    def check_on_page_load():
        try:
            last_run.bigquery_data_version(saved, fresh=False)
        except ValueError as error:
            said.append(str(error))

    page_load = threading.Thread(target=check_on_page_load)
    page_load.start()
    assert asked.wait(5)

    version = last_run.bigquery_data_version(saved, fresh=True)  # The run, asking after the page load did.
    answered.set()
    page_load.join(5)

    assert not page_load.is_alive()
    assert said == ["BigQuery could not be reached: no answer in time."]
    assert last_run.bigquery_data_version(saved, fresh=False) == version  # A later click reuses the answer.


def test_bigquery_not_answering_is_remembered_so_clicks_dont_wait_on_it_again(monkeypatch, real_export_check):
    # Requirement: while BigQuery can't be reached, a page waits on it briefly and at most once per DATA_CHECK_SECONDS,
    # so every page, Setup included, stays usable (e.g. to switch to DuckDB). A run still asks, without the short wait.
    asked = []

    def unreachable(sql, timeout=None):
        asked.append(timeout)
        raise ValueError("BigQuery could not be reached: no answer in time. Check your connection, then try again.")

    monkeypatch.setattr(last_run, "run_query", unreachable)

    assert last_run.inputs_fingerprint() is None
    assert last_run.inputs_fingerprint() is None  # A second click: not asked again.
    assert asked == [last_run.DATA_CHECK_TIMEOUT_SECONDS]  # And asked with the short wait.

    assert last_run.inputs_fingerprint(fresh=True) is None  # A run asks again,
    assert asked[1] is None  # waiting as long as its queries would, so a slow answer never throws away a paid audit.

    monkeypatch.setattr(last_run, "DATA_CHECK_SECONDS", 0)
    last_run.inputs_fingerprint()  # Past DATA_CHECK_SECONDS, a click asks again too.
    assert len(asked) == 3


def test_the_demo_never_asks_bigquery(monkeypatch, real_export_check):
    # Requirement: the demo reads a saved run, so it never queries BigQuery.
    def never(sql, timeout=None):
        raise AssertionError("BigQuery was asked")

    monkeypatch.setattr(last_run, "run_query", never)
    monkeypatch.setattr(last_run, "DEMO", True)

    assert last_run.inputs_fingerprint(fresh=True) is not None


def test_an_audit_waits_out_a_moment_another_tab_holds_the_lock_to_check_it():
    # Requirement: a tab only checking whether an audit runs never turns an audit or a save away.
    import threading

    inside, release = threading.Event(), threading.Event()

    def check():
        with last_run.inputs_lock():
            inside.set()
            release.wait(5)

    checker = threading.Thread(target=check)
    checker.start()
    assert inside.wait(5)
    threading.Timer(0.2, release.set).start()

    with last_run.inputs_lock(wait=last_run.INPUTS_WAIT_SECONDS) as held:
        assert held is True
    checker.join(5)


def test_two_tabs_checking_at_the_same_instant_never_see_a_running_audit():
    # Requirement: Setup says an audit is running (and disables saving) only when one is, never because another tab
    # was checking the lock at the same instant.
    import threading

    stop = threading.Event()
    other_tab = []

    def keep_checking():
        while not stop.is_set():
            other_tab.append(last_run.audit_running())

    checker = threading.Thread(target=keep_checking)
    checker.start()
    try:
        seen = [last_run.audit_running() for _ in range(50)]
    finally:
        stop.set()
        checker.join(5)

    assert other_tab  # The other tab was checking meanwhile.
    assert not any(seen) and not any(other_tab)


def test_a_page_load_with_no_run_to_check_or_load_never_asks_about_the_data(monkeypatch):
    # Requirement: with no current run and none saved (e.g. first use), no page waits on reading the data, such as a
    # BigQuery that can't be reached.
    def never(fresh=False):
        raise AssertionError("the inputs were read with no run to check or load")

    monkeypatch.setattr(last_run, "inputs_fingerprint", never)

    assert not new_session().exception


def test_an_audit_still_waits_no_longer_than_a_moment(monkeypatch):
    # Requirement: while an audit really runs, a second one is told so after a moment, not left waiting.
    import time

    monkeypatch.setattr(last_run, "INPUTS_WAIT_SECONDS", 0.2)
    with last_run.inputs_lock():
        start = time.monotonic()
        with last_run.inputs_lock(wait=last_run.INPUTS_WAIT_SECONDS) as held:
            assert held is False
        assert time.monotonic() - start < 2


def test_an_app_folder_that_cant_be_written_still_lets_one_audit_run_at_a_time(tmp_path, monkeypatch):
    # Requirement: the lock never stops an audit just because its file can't be made (e.g. a read-only app folder),
    # as audits ran there before the lock existed; tabs of the app still take turns.
    (tmp_path / "a file").write_text("", encoding="utf-8")
    monkeypatch.setattr(last_run, "RUNS", tmp_path / "a file" / "last_runs")  # Can't be made: its parent is a file.

    with last_run.inputs_lock() as held:
        assert held
        with last_run.inputs_lock() as second:
            assert not second
        assert last_run.audit_running()

    assert not last_run.audit_running()


def keep_a_run_and_then_restore(results: dict) -> None:
    """Run in a session: keep a run, as Run audit does, noting what remember said; on each later page load, restore."""
    import streamlit as st

    import last_run

    if "said" in st.session_state:
        last_run.restore()
        return
    st.session_state["said"] = None
    try:
        last_run.remember(results, last_run.inputs_fingerprint(fresh=True))
    except (OSError, last_run.RunNotKeptError, last_run.RunNotConfirmedError) as error:
        st.session_state["said"] = str(error)
    st.session_state["saved_while_unconfirmed"] = last_run.save()


def test_an_unsaved_run_comes_back_after_its_inputs_could_not_be_read_for_a_moment(plan_copy, monkeypatch):
    # Requirement: a run only on the page (its save failed) is hidden while its inputs can't be read, never lost: it is
    # back, with its drafts, once they can be read and still match.
    def busy(new_run=False, run=None):
        raise OSError("another tab is saving")

    monkeypatch.setattr(last_run, "save", busy)
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),))
    page = page.run()
    assert "results" in page.session_state
    run_id = page.session_state["run_id"]

    fingerprint = last_run.inputs_fingerprint
    monkeypatch.setattr(last_run, "inputs_fingerprint", lambda fresh=False: None)  # E.g. events.csv open in Excel.
    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state  # Not shown, as it can't be checked.

    monkeypatch.setattr(last_run, "inputs_fingerprint", fingerprint)
    page = page.run()

    assert not page.exception
    assert page.session_state["run_id"] == run_id
    assert not saved_runs()


def fingerprints_in_turn(answers: list) -> callable:
    """A stand-in for read_inputs_fingerprint giving each answer in turn: a fingerprint, or an error to raise."""
    answers = iter(answers)

    def read(fresh=False):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return read


def test_a_run_whose_inputs_cant_be_checked_as_it_ends_is_kept_and_saved_once_they_still_match(plan_copy, monkeypatch):
    # Requirement: a paid run isn't thrown away because its inputs couldn't be read as it ended (nothing says they
    # changed): it stays on the page, unsaved, and is saved once a page load reads them and they still match.
    unreachable = ValueError("BigQuery could not be reached: no answer in time.")
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", fingerprints_in_turn(["start", unreachable, "start"]))
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run()

    assert not page.exception
    assert page.session_state["said"] == (
        "the settings, tracking plan files or data couldn't be checked as it ended (BigQuery could not be reached: no "
        "answer in time.)"
    )
    assert "results" in page.session_state
    assert page.session_state["saved_while_unconfirmed"] is False  # E.g. a draft doesn't save it before it's confirmed.
    assert not saved_runs()

    page = page.run()

    assert not page.exception
    assert "results" in page.session_state
    assert [run["run_id"] for run in saved_runs()] == [page.session_state["run_id"]]


def test_a_run_whose_inputs_cant_be_checked_as_it_ends_is_dropped_if_they_turn_out_changed(plan_copy, monkeypatch):
    # Requirement: a run whose inputs may have changed while it ran is never kept as a run made with either.
    unreachable = ValueError("BigQuery could not be reached: no answer in time.")
    answers = ["start", unreachable, "changed"]
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", fingerprints_in_turn(answers))
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run()

    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state
    assert not saved_runs()


def draft_and_save_on_the_page_dict(key: str) -> None:
    """Run in a session: add a draft and save, as Draft ticket does, noting which drafts the page's own dict holds."""
    import streamlit as st

    import last_run

    page_drafts = st.session_state["drafts"]  # As Tickets holds it while it lists the problems.
    page_drafts[key] = f"Draft {key}"
    last_run.save()
    st.session_state["page_sees"] = sorted(page_drafts)


def test_a_page_sees_another_tabs_drafts_as_soon_as_it_saves(plan_copy):
    # Requirement: once a save merges in the drafts another tab saved for the same run, the page shows them at once,
    # not only after the next click.
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(keep_a_run, args=(results, "run")).run().exception
    first, second = new_session(), new_session()
    other_tab = AppTest.from_function(draft_and_save, args=("events_1",))
    for name in last_run.KEYS:
        other_tab.session_state[name] = first.session_state[name]
    assert other_tab.run().session_state["kept"] is True

    this_tab = AppTest.from_function(draft_and_save_on_the_page_dict, args=("events_2",))
    for name in last_run.KEYS:
        this_tab.session_state[name] = second.session_state[name]

    assert this_tab.run().session_state["page_sees"] == ["events_1", "events_2"]


def test_a_run_waiting_to_be_confirmed_stays_on_the_page_while_its_inputs_still_cant_be_read(plan_copy, monkeypatch):
    # Requirement: as the page promised, a run whose end check failed stays on the page, unsaved, on the next clicks
    # while its inputs still can't be read; it is saved once they can and still match.
    unreachable = ValueError("BigQuery could not be reached: no answer in time.")
    answers = ["start", unreachable, unreachable, "start"]
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", fingerprints_in_turn(answers))
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run()
    run_id = page.session_state["run_id"]

    page = page.run()  # A click within the minute the failed check is remembered.

    assert not page.exception
    assert page.session_state["run_id"] == run_id
    assert not saved_runs()

    page = page.run()

    assert [run["run_id"] for run in saved_runs()] == [run_id]


def test_a_run_confirmed_late_never_deletes_a_newer_run_made_with_the_same_inputs(plan_copy, monkeypatch):
    # Requirement: saving a run confirmed late only replaces older runs made with its inputs, never another tab's newer
    # one, which is the one shown.
    from datetime import timedelta

    unreachable = ValueError("BigQuery could not be reached: no answer in time.")
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", fingerprints_in_turn(["start", unreachable, "start"]))
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run()
    newer = {
        "results": {},
        "drafts": {},
        "ran_at": page.session_state["ran_at"] + timedelta(minutes=5),
        "inputs": "start",
        "run_id": "newer",
    }
    save_run(newer)  # Another tab's run, made while this one waited to be confirmed.

    page = page.run()

    assert not page.exception
    assert [run["run_id"] for run in saved_runs()] == ["newer", page.session_state["run_id"]]


def redraft_and_save(key: str, ticket: str) -> None:
    """Run in a session: draft a ticket and save, as Draft ticket does, noting whether it was kept."""
    import streamlit as st

    import last_run

    last_run.add_draft(key, ticket)
    st.session_state["kept"] = last_run.save()


def test_a_tab_holding_an_older_draft_never_overwrites_a_newer_one_another_tab_saved(plan_copy):
    # Requirement: a draft a tab only loaded never replaces a newer, paid draft of the same problem saved by another
    # tab; each tab's own new drafts are kept too.
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run().exception
    first, second = new_session(), new_session()  # Both hold events_1's first draft.

    for tab, key, ticket in ((first, "events_1", "A newer draft"), (second, "events_2", "Another problem's draft")):
        script = AppTest.from_function(redraft_and_save, args=(key, ticket))
        for name in last_run.KEYS:
            script.session_state[name] = tab.session_state[name]
        assert script.run().session_state["kept"] is True

    assert saved_runs()[0]["drafts"] == {"events_1": "A newer draft", "events_2": "Another problem's draft"}


def test_a_run_that_couldnt_be_saved_survives_its_inputs_changing_and_comes_back_when_they_change_back(
    plan_copy, monkeypatch
):
    # Requirement: no unsaved run, nor its paid drafts, is lost when the inputs change: it is set aside, back when they
    # change back, and saved once saving works.
    real_save = last_run.save

    def busy(new_run=False, run=None):
        raise OSError("another tab is saving")

    monkeypatch.setattr(last_run, "save", busy)
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run()
    page.session_state["drafts"]["events_1"] = "A paid draft"
    page.session_state[last_run.MINE] = {"events_1"}
    run_id = page.session_state["run_id"]
    calendar = plan_copy / "calendar.csv"
    original = calendar.read_bytes()

    calendar.write_bytes(original.rstrip(b"\r\n") + b"\n20201010,A made-up holiday,\n")  # E.g. a plan file replaced.
    page = page.run()

    assert not page.exception
    assert "results" not in page.session_state

    calendar.write_bytes(original)  # And put back.
    page = page.run()

    assert not page.exception
    assert page.session_state["run_id"] == run_id
    assert page.session_state["drafts"] == {"events_1": "A paid draft"}
    assert not saved_runs()

    monkeypatch.setattr(last_run, "save", real_save)
    calendar.write_bytes(original + b"20201011,Another made-up holiday,\n")
    page = page.run()  # Changed again, now with saving working: the run is saved as it is put away.

    assert [(run["run_id"], run["drafts"]) for run in saved_runs()] == [(run_id, {"events_1": "A paid draft"})]


def test_a_run_whose_inputs_turn_out_changed_is_never_kept_even_if_they_change_back(plan_copy, monkeypatch):
    # Requirement: a run whose end check failed and whose inputs are then read and differ may have read some old and
    # some new, so it is dropped, and never saved as a run made with either, even when they change back.
    unreachable = ValueError("BigQuery could not be reached: no answer in time.")
    answers = ["start", unreachable, "changed", "start", "start"]
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", fingerprints_in_turn(answers))
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(pickle.loads(SNAPSHOT.read_bytes()),)).run()

    page = page.run()  # The inputs are read, and differ.
    page = page.run()  # And change back.

    assert not page.exception
    assert "results" not in page.session_state
    assert not saved_runs()


def test_a_new_run_with_the_same_inputs_saves_the_one_waiting_to_be_confirmed_with_its_drafts(plan_copy, monkeypatch):
    # Requirement: a run waiting to be confirmed whose inputs a new run reads as unchanged is confirmed then, so the
    # drafts paid for on it carry over to the new run.
    unreachable = ValueError("BigQuery could not be reached: no answer in time.")
    answers = ["start", unreachable, "start", "start", "start"]
    monkeypatch.setattr(last_run, "read_inputs_fingerprint", fingerprints_in_turn(answers))
    results = pickle.loads(SNAPSHOT.read_bytes())
    page = AppTest.from_function(keep_a_run_and_then_restore, args=(results,)).run()
    page.session_state["drafts"]["events_1"] = "A paid draft"
    page.session_state[last_run.MINE] = {"events_1"}

    script = AppTest.from_function(run_again, args=(results,))
    for name in page.session_state:
        script.session_state[name] = page.session_state[name]
    script = script.run()

    assert not script.exception
    assert script.session_state["drafts"] == {"events_1": "A paid draft"}
    assert [run["drafts"] for run in saved_runs()] == [{"events_1": "A paid draft"}]


def run_again(results: dict) -> None:
    """Run in a session: keep a new run, as Run audit does, with the start fingerprint read as Run audit reads it."""
    import last_run

    last_run.remember(results, last_run.read_inputs_fingerprint(fresh=True))


def test_putting_away_a_fully_saved_run_never_brings_back_a_file_a_newer_run_replaced(plan_copy):
    # Requirement: a run with nothing unsaved isn't written again when taken off the page, so the file of a run another
    # tab's newer run (made with the same inputs) replaced doesn't come back and take a place among the runs kept.
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(keep_a_run, args=(results, "older")).run().exception
    tab = new_session()  # Showing the older run, saved.
    assert not AppTest.from_function(keep_a_run, args=(results, "newer")).run().exception  # Replaces the older file.
    newest = saved_runs()[0]["run_id"]
    calendar = plan_copy / "calendar.csv"
    calendar.write_bytes(calendar.read_bytes() + b"20201010,A made-up holiday,\n")

    tab.run()  # The inputs changed, so the tab takes its run off the page.

    assert [run["run_id"] for run in saved_runs()] == [newest]


def keep_a_run_and_then_load_pages(results: dict) -> None:
    """Run in a session: keep a run, as Run audit does, noting what failed to save; on each later page load, restore."""
    import streamlit as st

    import last_run

    if "said" in st.session_state:
        last_run.restore()
        return
    st.session_state["said"] = None
    try:
        last_run.remember(results, last_run.inputs_fingerprint(fresh=True))
    except OSError as error:
        st.session_state["said"] = str(error)


def test_a_run_whose_save_failed_is_saved_on_the_next_page_load_that_can(plan_copy, monkeypatch):
    # Requirement: a run that couldn't be saved (e.g. another tab held the lock) is saved on the next page load that
    # can save it, as a new run (taking the drafts of the older run made with its inputs, whose file goes), so a
    # browser refresh after it never loses the paid run.
    results = pickle.loads(SNAPSHOT.read_bytes())
    AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run()
    older = saved_runs()[0]["run_id"]
    real_save = last_run.save

    def busy(new_run=False, run=None):
        raise OSError("another tab is saving")

    monkeypatch.setattr(last_run, "save", busy)
    page = AppTest.from_function(keep_a_run_and_then_load_pages, args=(results,)).run()
    assert page.session_state["said"] == "another tab is saving"
    run_id = page.session_state["run_id"]
    assert run_id != older

    page = page.run()  # A click while saving still fails.
    assert [run["run_id"] for run in saved_runs()] == [older]

    monkeypatch.setattr(last_run, "save", real_save)
    page = page.run()  # The next click, once saving works.

    assert not page.exception
    assert [(run["run_id"], run["drafts"]) for run in saved_runs()] == [(run_id, {"events_1": "A drafted ticket"})]
    assert new_session().session_state["run_id"] == run_id


def test_a_saved_run_whose_file_was_deleted_to_keep_the_limit_is_saved_again_as_it_is_put_away(plan_copy, monkeypatch):
    # Requirement: a run a tab still shows, whose file was deleted as the oldest beyond KEEP_RUNS, is saved again as
    # the tab takes it off the page, so its paid drafts come back when its inputs do.
    monkeypatch.setattr(last_run, "KEEP_RUNS", 2)
    results = pickle.loads(SNAPSHOT.read_bytes())
    AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run()
    tab = new_session()  # Showing the run, saved with its draft.
    run_id = tab.session_state["run_id"]
    template = {key: tab.session_state[key] for key in last_run.KEYS}
    newer = []
    for number in range(2):  # Newer runs made with other inputs, as another tab saves them.
        save_run(template | {"inputs": f"other inputs {number}", "run_id": f"other{number}"})
        newer.append(last_run.run_file(f"other inputs {number}", f"other{number}"))
    os.utime(last_run.run_file(template["inputs"], run_id), ns=(0, 0))  # Saved least recently.
    last_run.prune(newer[1], [])  # As the newest of them was saved: only KEEP_RUNS stay.
    assert sorted(run["run_id"] for run in saved_runs()) == ["other0", "other1"]
    calendar = plan_copy / "calendar.csv"
    original = calendar.read_bytes()

    calendar.write_bytes(original + b"20201010,A made-up holiday,\n")
    tab = tab.run()  # The inputs changed, so the tab takes its run off the page.
    calendar.write_bytes(original)  # And put back.

    assert not tab.exception
    assert "results" not in tab.session_state
    back = new_session()
    assert (back.session_state["run_id"], back.session_state["drafts"]) == (run_id, {"events_1": "A drafted ticket"})


def draft_then_load_pages(key: str) -> None:
    """Run in a session: write a draft and save it, as Draft ticket does, noting what failed; on later loads, restore."""
    import streamlit as st

    import last_run

    if "said" in st.session_state:
        last_run.restore()
        return
    last_run.add_draft(key, "A paid draft")
    try:
        last_run.save()
        st.session_state["said"] = None
    except OSError as error:
        st.session_state["said"] = str(error)


def test_a_draft_whose_save_failed_is_saved_on_the_next_page_load_that_can(plan_copy, monkeypatch):
    # Requirement: as the Tickets page says, a draft that couldn't be saved stays on the page and each click tries to
    # save it again, so nobody pays to draft it again.
    results = pickle.loads(SNAPSHOT.read_bytes())
    AppTest.from_function(keep_a_run, args=(results, "run")).run()
    page = new_session()  # Showing the saved run.
    real_save = last_run.save

    def busy(new_run=False, run=None):
        raise OSError("another tab is still saving")

    monkeypatch.setattr(last_run, "save", busy)
    script = AppTest.from_function(draft_then_load_pages, args=("events_1",))
    for name in page.session_state:
        script.session_state[name] = page.session_state[name]
    script = script.run()
    assert script.session_state["said"] == "another tab is still saving"
    assert saved_runs()[0]["drafts"] == {}

    monkeypatch.setattr(last_run, "save", real_save)
    script = script.run()  # The next click.

    assert not script.exception
    assert saved_runs()[0]["drafts"] == {"events_1": "A paid draft"}


class Clicks:
    """Clicks made while the script is busy: each asks Streamlit to stop the script the next time it uses the page or
    st.session_state, and start it again, as a real click does."""

    def __init__(self, monkeypatch):
        self.wait = None  # How many more of those uses pass before the click; None is no click.
        check = ScriptRunner._maybe_handle_execution_control_request

        def check_for_click(runner):
            if self.wait is not None:
                self.wait -= 1
                if self.wait < 0:
                    self.wait = None
                    runner._requests.request_rerun(RerunData())
            check(runner)

        monkeypatch.setattr(ScriptRunner, "_maybe_handle_execution_control_request", check_for_click)


def open_page(name: str) -> AppTest:
    """Open a page of the whole app, so each run of the script starts with restore, as it does for a user."""
    page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    return page.switch_page(f"app_pages/{name}.py").run()


def press(page: AppTest, label: str) -> AppTest:
    return next(button for button in page.button if button.label == label).click().run()


# From the first use of the page or st.session_state after the paid work, to well past the last one that keeps it.
CLICK_AFTER = pytest.mark.parametrize("uses", [0, 1, 2, 5, 10, 20, 40])


@CLICK_AFTER
def test_a_click_while_the_checks_run_never_loses_the_run_whenever_it_lands(plan_copy, monkeypatch, uses):
    # Requirement: a finished run was paid for, so it is on the page and on disk whenever the user clicked.
    import run_checks

    clicks = Clicks(monkeypatch)

    def checks():
        clicks.wait = uses
        return pickle.loads(SNAPSHOT.read_bytes())

    monkeypatch.setattr(run_checks, "run_all_checks", checks)

    page = press(open_page("results"), "Run audit")

    assert not page.exception
    assert "results" in page.session_state
    assert [run["run_id"] for run in saved_runs()] == [page.session_state["run_id"]]


@CLICK_AFTER
def test_a_click_while_claude_writes_never_loses_the_draft_whenever_it_lands(plan_copy, monkeypatch, uses):
    # Requirement: a draft is paid for, so it is in the session and on disk whenever the user clicked.
    import ai_tickets

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    clicks = Clicks(monkeypatch)

    def draft(problem):
        clicks.wait = uses
        return "A paid draft"

    monkeypatch.setattr(ai_tickets, "draft_ticket", draft)
    results = pickle.loads(SNAPSHOT.read_bytes())
    assert not AppTest.from_function(save_a_run_with_a_draft, args=(results,)).run().exception

    page = press(open_page("tickets"), "Draft ticket")

    assert not page.exception
    assert "A paid draft" in page.session_state["drafts"].values()
    assert "A paid draft" in saved_runs()[0]["drafts"].values()


@CLICK_AFTER
def test_a_run_whose_inputs_changed_is_never_saved_even_when_a_click_lands_as_it_is_checked(
    plan_copy, monkeypatch, uses
):
    # Requirement: such a run may mix old and new data, so it must never come back as a run made with either, e.g. once
    # the old plan file is put back.
    import run_checks

    clicks = Clicks(monkeypatch)
    events = plan_copy / "events.csv"
    original = events.read_bytes()

    def checks():
        events.write_bytes(original + b"\n")  # Changed outside the app, partway through the run.
        clicks.wait = uses
        return pickle.loads(SNAPSHOT.read_bytes())

    monkeypatch.setattr(run_checks, "run_all_checks", checks)

    page = press(open_page("results"), "Run audit")
    assert not page.exception
    page.run()
    events.write_bytes(original)

    assert saved_runs() == []
    assert "results" not in new_session().session_state


def test_drafts_stay_on_the_page_when_the_audit_is_run_again_and_nothing_can_be_saved(plan_copy, monkeypatch):
    # Requirement: the same problems keep their paid drafts in a new run, with the last_runs folder out of reach too,
    # and they are saved once it can be written.
    import run_checks

    @contextlib.contextmanager
    def out_of_reach():
        raise OSError("the folder can't be written")
        yield

    monkeypatch.setattr(run_checks, "run_all_checks", lambda: pickle.loads(SNAPSHOT.read_bytes()))
    real_lock = last_run.save_lock
    monkeypatch.setattr(last_run, "save_lock", out_of_reach)
    page = press(open_page("results"), "Run audit")
    first_run = page.session_state["run_id"]
    last_run.add_draft("events_1", "A paid draft", last_run_of(page))

    page = press(page, "Run audit")

    assert page.session_state["run_id"] != first_run
    assert page.session_state["drafts"] == {"events_1": "A paid draft"}

    monkeypatch.setattr(last_run, "save_lock", real_lock)
    page.run()

    assert [run["drafts"] for run in saved_runs()] == [{"events_1": "A paid draft"}]


def last_run_of(page: AppTest) -> dict:
    """The page's run as hold_run gives it: a plain dict sharing the session's drafts."""
    return {key: page.session_state[key] for key in ("drafts", last_run.MINE)}
