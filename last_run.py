"""Keep the last audit run and its ticket drafts on disk, so a browser refresh or an app restart doesn't lose them.

Each run has its own file in the last_runs folder, holding its results (aggregates only), its drafts, when it ran, its
id, and a fingerprint of the settings, plan files and DuckDB database it used. A page shows the newest run whose
fingerprint matches theirs now, so a run made with other settings, plan files or data is never shown, even when they
were changed outside the app. One that no longer matches keeps its file, so changing them back brings it and its
drafts back. As no two runs share a file, a tab saving its run or a draft never replaces another tab's run.
"""

import contextlib
import hashlib
import json
import os
import pickle
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import streamlit as st

import plan
import settings
from run_checks import DEMO

RUNS = Path(__file__).parent / "last_runs"
KEYS = ("results", "drafts", "ran_at", "inputs", "run_id")
# How long a save waits for another tab's save to finish.
LOCK_WAIT_SECONDS = 5
# How many runs are kept: the newest for each set of settings, plan files and data, up to this many, the least
# recently saved deleted first.
KEEP_RUNS = 10
# Every tab of one app is a thread of the same process, so they share this lock.
TABS_LOCK = threading.Lock()

if os.name == "nt":
    import msvcrt

    def lock_file(f) -> None:
        """Lock the file's first byte for this handle, or raise OSError if another handle holds it."""
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

    def unlock_file(f) -> None:
        """Unlock the file's first byte."""
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def lock_file(f) -> None:
        """Lock the file for this handle, or raise OSError if another handle holds it."""
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def unlock_file(f) -> None:
        """Unlock the file."""
        fcntl.flock(f, fcntl.LOCK_UN)


def used_settings(saved: dict) -> dict:
    """Return the settings a run's results depend on: the source, its data, plan folder and dates, and the thresholds.

    The other source's settings, the billing project and the last fully listed day don't change the results, so
    changing them (or a comment in settings.toml) keeps the run and its drafts.
    """
    data = "table" if saved["source"] == "bigquery" else "database"
    keys = ("source", data, "plan_dir", "start_date", "end_date", "min_records_per_day", *settings.THRESHOLD_SETTINGS)
    return {key: saved[key] for key in keys}


def inputs_fingerprint() -> str | None:
    """Hash the settings the run depends on (see used_settings), the four plan files and, for DuckDB, the size and the
    time it last changed of the database file and its .wal file, or None when they can't be read (the run would fail
    too).

    Only the plan files the audit reads count, so other files in the folder (notes, or the ~$ lock file Excel leaves
    while a plan file is open) can't drop the run or keep it from being saved. A plan file that isn't there counts as
    missing, since the optional ones may be left out. Rebuilding the database changes its time, so a run made on the
    old data is dropped; a whole database is too large to hash on every page load. DuckDB keeps new changes in the .wal
    file next to the database until it copies them in, and the audit reads them from there, so it counts too.
    """
    digest = hashlib.sha256()
    try:
        saved = settings.load_settings()
        digest.update(json.dumps(used_settings(saved), sort_keys=True).encode() + b"\0")
        folder = plan.plan_dir()
        for file_name in plan.PLAN_CHECKS:
            path = folder / file_name
            content = path.read_bytes() if path.exists() else b"missing"
            digest.update(file_name.encode() + b"\0" + content + b"\0")
        if saved["source"] == "duckdb":
            database = settings.APP_FOLDER / saved["database"]
            stat = database.stat()  # A missing database fails here, as the run would.
            digest.update(f"database {stat.st_size} {stat.st_mtime_ns}\0".encode())
            wal = database.with_name(database.name + ".wal")
            if wal.exists():
                stat = wal.stat()
                digest.update(f"wal {stat.st_size} {stat.st_mtime_ns}".encode())
            else:
                digest.update(b"wal missing")
    except (ValueError, OSError):
        return None
    return digest.hexdigest()


def run_file(inputs: str, run_id: str) -> Path:
    """Return a run's own file: named by its inputs' fingerprint, so the runs made with them are found without reading
    the others, and by its id, so no other run is ever written to it."""
    return RUNS / f"{inputs[:32]}_{run_id}.pkl"


def runs_made_with(inputs: str) -> list[dict]:
    """Return the saved runs made with these inputs, oldest first, deleting any unreadable file among them. The caller
    holds the save lock."""
    runs = []
    for path in RUNS.glob(f"{inputs[:32]}_*.pkl"):
        saved = read_run(path)
        if saved is None:
            path.unlink(missing_ok=True)
        elif saved["inputs"] == inputs:
            runs.append(saved)
    return sorted(runs, key=lambda run: run["ran_at"])


def drafts_of(runs: list[dict]) -> dict:
    """Return the drafts saved with these runs, a newer run's draft of a problem in place of an older one's.

    Runs made with the same inputs can share drafts: each draft is filed under its problem's text (see draft_key), so
    it only shows next to that exact problem, whichever run found it.
    """
    drafts = {}
    for run in runs:
        drafts.update(run["drafts"])
    return drafts


def read_run(path: Path) -> dict | None:
    """Return the run saved in path, or None when there is none or its contents are unreadable. The caller holds the
    save lock.

    Raises OSError when the file can't be read right now (e.g. antivirus has it open), so a run that is only out of
    reach is never taken for a broken one and deleted. Every read, write and delete holds the lock, so none can
    overlap: on Windows a file another handle has open can't be replaced.
    """
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None
    try:
        saved = pickle.loads(data)
    except Exception:  # Any contents that can't be unpickled count as no saved run.
        return None
    if not (
        isinstance(saved, dict)
        and set(saved) == set(KEYS)
        and isinstance(saved["inputs"], str)
        and has_run_time(saved["ran_at"])
    ):
        return None  # Not a run this version saved, so it can't be compared or checked.
    return saved


def has_run_time(ran_at: object) -> bool:
    """Whether a run time can be compared with others: one with its time zone, as runs have been saved since.

    Times without one can't be: when the clocks go back, a later run would look earlier.
    """
    return isinstance(ran_at, datetime) and ran_at.tzinfo is not None


def can_save() -> bool:
    """Whether the session holds a run that can be saved: one with every part a saved run has, a fingerprint to check
    it against later, and a run time to tell which of two runs is newer."""
    return (
        all(key in st.session_state for key in KEYS)
        and st.session_state["inputs"] is not None
        and has_run_time(st.session_state["ran_at"])
    )


@contextlib.contextmanager
def save_lock() -> Iterator[None]:
    """Hold the save lock, so only one tab at a time reads, merges, writes or deletes saved runs.

    Tabs of one app share TABS_LOCK. Two copies of the app (e.g. the desktop app opened twice) also share an operating
    system lock on last_runs/.lock. The system frees that lock when its holder exits, even in a crash, so a lock is
    never left behind; the file itself stays, unlocked. Raises OSError if the lock is held past LOCK_WAIT_SECONDS.
    """
    if not TABS_LOCK.acquire(timeout=LOCK_WAIT_SECONDS):
        raise OSError("another tab is still saving")
    try:
        RUNS.mkdir(exist_ok=True)
        with open(RUNS / ".lock", "a+b") as lock:
            deadline = time.monotonic() + LOCK_WAIT_SECONDS
            while True:
                try:
                    lock_file(lock)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise OSError("another copy of the app is still saving") from None
                    time.sleep(0.05)
            try:
                yield
            finally:
                unlock_file(lock)
    finally:
        TABS_LOCK.release()


def save(new_run: bool = False) -> bool:
    """Write the session's run and drafts to the run's own file, replacing it in one step so a crash never leaves half
    a file.

    No other run is written to its file, so a save never replaces another tab's run. Drafts another tab saved for the
    same run are added to this tab's, so neither tab's drafts are lost. A new run takes the drafts saved with older
    runs made with the same inputs, for the problems it finds too, then deletes those runs (see prune).
    A session whose run can't be saved (see can_save) returns False: one made before runs were saved, or one whose
    settings and plan files couldn't be read to fingerprint it, which could never be checked when brought back.
    """
    if DEMO or "results" not in st.session_state:
        return True
    if not can_save():
        return False
    path = run_file(st.session_state["inputs"], st.session_state["run_id"])
    # A file of its own for each save, so two tabs saving the same run at once can't write into the same one.
    partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.new")
    try:
        # Locked from read to write, so another tab's draft for the same run saved in between can't be overwritten.
        with save_lock():
            saved = runs_made_with(st.session_state["inputs"]) if new_run else [read_run(path)]
            # This session's drafts are the newest of each.
            st.session_state["drafts"] = drafts_of([run for run in saved if run] + [st.session_state])
            with open(partial, "wb") as f:
                pickle.dump({key: st.session_state[key] for key in KEYS}, f)
            os.replace(partial, path)
            if new_run:
                prune(path)
    except OSError:
        with contextlib.suppress(OSError):
            partial.unlink(missing_ok=True)
        raise  # Each caller says what wasn't kept: the run, or a draft.
    return True


def prune(new: Path) -> None:
    """Delete what a new run, saved in new, leaves redundant. The caller holds the save lock.

    Older runs made with the same inputs would never be shown again, as the newest is, and their drafts are in it.
    Beyond KEEP_RUNS, the least recently saved go. Half-written files left by a crash go too: every write holds the
    lock, so none is in progress. A tab still showing a deleted run saves it again with its next draft. A file that
    can't be deleted right now is left for the next run.
    """
    same_inputs = f"{new.name.split('_')[0]}_"
    others = [path for path in RUNS.glob("*.pkl") if path != new]
    for path in [*RUNS.glob("*.new"), *(path for path in others if path.name.startswith(same_inputs))]:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
    kept = []
    for path in others:
        with contextlib.suppress(OSError):
            kept.append((path.stat().st_mtime_ns, path))
    for _, path in sorted(kept, reverse=True)[KEEP_RUNS - 1 :]:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def remember(results: dict, inputs: str | None) -> None:
    """Keep a new run in the session and on disk, with any drafts already saved for its problems (see save).

    A run whose inputs couldn't be fingerprinted, or changed while it ran, is kept in the session only, and OSError
    says why it wasn't saved. One whose inputs changed while it ran may have read some of the new ones, so it isn't
    saved as a run made with the old: changing them back would bring it back as if it were.
    """
    # The demo's run was saved long before, so it gets no run time.
    st.session_state.update(
        results=results,
        drafts={},
        # With its time zone, so runs on either side of a clock change still compare in the right order.
        ran_at=None if DEMO else datetime.now().astimezone(),
        inputs=inputs,
        run_id=uuid.uuid4().hex,
    )
    if inputs is not None and inputs_fingerprint() != inputs:
        raise OSError(
            "the settings, tracking plan files or data changed while it ran, or can't be read now, so it can't be shown "
            "as current. It is cleared when the page next reloads: run the audit again"
        )
    if not save(new_run=True):
        raise OSError(
            "the settings or tracking plan files couldn't be read when it started, so it can't be checked against them. "
            "It is cleared when the page next reloads: run the audit again"
        )


def draft_key(check: str, problem: str) -> str:
    """Name a draft by its check and a hash of its problem's text, so a saved draft only ever shows next to the problem
    it was written for, even when a newer version of the app lists the problems in another order."""
    return f"{check}_{hashlib.sha256(problem.encode()).hexdigest()[:16]}"


def drop_from_session() -> None:
    """Drop the run and drafts from this session only. The run keeps its file, so it comes back if it matches again."""
    for key in KEYS:
        st.session_state.pop(key, None)


def restore() -> None:
    """Keep the session's run in step with the settings, plan files and database, before any page shows it.

    Runs on every page load. A session's run made with other inputs (changed outside the app, e.g. before a run that
    then failed) is dropped from the session. A session without a run then loads the newest saved run made with the
    inputs there are now, if there is one, so changing them back (e.g. switching the source and back) brings a run and
    its paid drafts back. It comes with the drafts of any older run made with them, e.g. one drafted in another tab.
    An unreadable run file is deleted. While the inputs can't be read (the run would fail too), the session's run
    can't be checked, so it is dropped from the session and nothing is loaded; its file stays, and it comes back once
    they can be read. A session's run with no fingerprint (its inputs couldn't be read when it ran)
    can't be checked either, and isn't saved, so it is dropped on the next page load.
    """
    if DEMO:
        return
    inputs = inputs_fingerprint()
    if "results" in st.session_state:
        if inputs is not None and st.session_state.get("inputs") == inputs:
            return
        # Made with other inputs, or with inputs that couldn't be read when it ran or can't be read now, so it can't be
        # shown as current.
        drop_from_session()
    if inputs is None or not RUNS.is_dir():
        return
    try:
        # Read, checked and, if broken, deleted under the lock, so a run another tab saves meanwhile can't be the one
        # deleted.
        with save_lock():
            if runs := runs_made_with(inputs):
                st.session_state.update(runs[-1], drafts=drafts_of(runs))
    except OSError:
        return  # The lock or a file is busy for a moment: the next page load tries again.


def describe_run_time() -> str | None:
    """Say when the session's run was made, e.g. "Last run: Dec 9, 2026 at 14:05", or None for the demo's saved run."""
    ran_at = st.session_state.get("ran_at")
    if ran_at is None:
        return None
    return f"Last run: {ran_at:%b} {ran_at.day}, {ran_at.year} at {ran_at:%H:%M}"
