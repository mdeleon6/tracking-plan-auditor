"""Keep the last audit run and its ticket drafts on disk, so a browser refresh or an app restart doesn't lose them.

Each run has its own file in the last_runs folder, holding its results (aggregates only), its drafts, when it ran, its
id, and a fingerprint of the settings, plan files and data it used: the DuckDB database, or the GA4 export's daily
tables in its dates. A page shows the newest run whose fingerprint matches theirs now, so a run made with other
settings, plan files or data is never shown, even when they were changed outside the app. One that no longer matches
keeps its file, so changing them back brings it and its drafts back. As no two runs share a file, a tab saving its run
or a draft never replaces another tab's run.

While an audit runs, Setup can't save settings or plan files (see inputs_lock), so the app never changes what a run
reads. A change made outside the app during a run is still caught when the run ends (see remember).
"""

import contextlib
import hashlib
import json
import os
import pickle
import threading
import time
import uuid
from collections.abc import Iterator, MutableMapping
from datetime import datetime
from pathlib import Path

import streamlit as st

import plan
import settings
from bq import run_query
from build_sql import ga4_tables_version_sql
from run_checks import DEMO
from run_duck import check_database_exists

RUNS = Path(__file__).parent / "last_runs"
KEYS = ("results", "drafts", "ran_at", "inputs", "run_id")
# How long a save waits for another tab's save to finish.
LOCK_WAIT_SECONDS = 5
# How many runs are kept: the newest for each set of settings, plan files and data, up to this many, the least
# recently saved deleted first.
KEEP_RUNS = 10
# Every tab of one app is a thread of the same process, so they share this lock.
TABS_LOCK = threading.Lock()
# Held while an audit runs or Setup saves settings or a plan file (see inputs_lock).
INPUTS_LOCK = threading.Lock()
# How long an audit or a save waits for that lock: far longer than a check of it takes, far shorter than an audit.
INPUTS_WAIT_SECONDS = 1
# How long Setup's check whether an audit is running waits: far longer than another tab's check holds the lock (a few
# milliseconds), short enough that Setup doesn't feel slow on each click while an audit runs.
CHECK_WAIT_SECONDS = 0.2
# How long the GA4 export tables' last change, or BigQuery not answering, is reused before BigQuery is asked again, so
# a click doesn't wait on BigQuery. A run's own fingerprints, taken as it starts and ends, always ask.
DATA_CHECK_SECONDS = 60
# How long a page load's check waits for BigQuery, so a BigQuery it can't reach never hangs the page. A run's own
# checks wait as long as its queries do.
DATA_CHECK_TIMEOUT_SECONDS = 10
# The GA4 export tables' last change, by billing project, table and dates: (when it came back, the answer, or why
# BigQuery couldn't give one). Shared by every tab, so it is only changed holding DATA_VERSIONS_LOCK.
DATA_VERSIONS: dict[tuple[str, ...], tuple[float, str | ValueError]] = {}
DATA_VERSIONS_LOCK = threading.Lock()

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


def bigquery_data_version(saved: dict, fresh: bool) -> str:
    """Return when each of the GA4 export's daily tables in the dates last changed, and its row count, from table
    metadata only, so no data is scanned.

    A re-export or backfill of a day in the dates changes it. The answer is reused for DATA_CHECK_SECONDS after it came
    back unless fresh (see keep_data_version), and so is a failure, so while BigQuery can't be reached each click
    doesn't wait on it again. A page load gives BigQuery at most about DATA_CHECK_TIMEOUT_SECONDS for each step; a
    run's own checks (fresh) wait as long as its queries would, so a slow answer never throws away a paid audit. Raises
    ValueError when BigQuery can't be asked.
    """
    key = (saved["billing_project"], saved["table"], saved["start_date"], saved["end_date"])
    asked = DATA_VERSIONS.get(key)
    if not fresh and asked and time.monotonic() - asked[0] < DATA_CHECK_SECONDS:
        if isinstance(asked[1], ValueError):
            raise ValueError(str(asked[1]))
        return asked[1]
    sql = ga4_tables_version_sql(saved["table"], saved["start_date"], saved["end_date"])
    asked_at = time.monotonic()
    try:
        version = run_query(sql, timeout=None if fresh else DATA_CHECK_TIMEOUT_SECONDS).to_csv(index=False)
    except ValueError as error:
        keep_data_version(key, asked_at, error)
        raise
    keep_data_version(key, asked_at, version)
    return version


def keep_data_version(key: tuple[str, ...], asked_at: float, answer: str | ValueError) -> None:
    """Keep what BigQuery gave, asked at asked_at, for other page loads to reuse, unless what is kept is newer news.

    An answer proves BigQuery answers now, so it replaces whatever is kept, even a failure that came back while it was
    slow to arrive. A failure replaces only what came back before it was asked: one asked earlier, e.g. a page load that
    waited out its timeout while another tab's run got an answer, is older news. The lock isn't held while BigQuery is
    asked, so no tab waits on another's query.
    """
    with DATA_VERSIONS_LOCK:
        kept = DATA_VERSIONS.get(key)
        if kept is None or not isinstance(answer, ValueError) or asked_at >= kept[0]:
            DATA_VERSIONS[key] = (time.monotonic(), answer)


def inputs_fingerprint(fresh: bool = False) -> str | None:
    """Return read_inputs_fingerprint, or None when the inputs can't be read (the run would fail too)."""
    try:
        return read_inputs_fingerprint(fresh)
    except (ValueError, OSError):
        return None


def read_inputs_fingerprint(fresh: bool = False) -> str:
    """Hash the settings the run depends on (see used_settings), the four plan files and the data. Raises ValueError or
    OSError saying why when they can't be read, so an audit can say why it didn't start.

    Only the plan files the audit reads count, so other files in the folder (notes, or the ~$ lock file Excel leaves
    while a plan file is open) can't drop the run or keep it from being saved. A plan file that isn't there counts as
    missing, since the optional ones may be left out.

    For DuckDB the data is the size and the time it last changed of the database file and its .wal file: rebuilding
    the database changes its time, so a run made on the old data is dropped; a whole database is too large to hash on
    every page load. DuckDB keeps new changes in the .wal file next to the database until it copies them in, and the
    audit reads them from there, so it counts too. For BigQuery it is when each daily table in the dates last changed
    (see bigquery_data_version), asked again only when fresh or after DATA_CHECK_SECONDS. The demo never reads BigQuery.
    """
    digest = hashlib.sha256()
    saved = settings.load_settings()
    digest.update(json.dumps(used_settings(saved), sort_keys=True).encode() + b"\0")
    folder = plan.plan_dir()
    for file_name in plan.PLAN_CHECKS:
        path = folder / file_name
        content = path.read_bytes() if path.exists() else b"missing"
        digest.update(file_name.encode() + b"\0" + content + b"\0")
    if saved["source"] == "bigquery" and not DEMO:
        digest.update(b"tables\0" + bigquery_data_version(saved, fresh).encode())
    elif saved["source"] == "duckdb":
        database = settings.APP_FOLDER / saved["database"]
        # A missing database fails here as the run would, saying how to build the sample.
        check_database_exists(database)
        stat = database.stat()
        digest.update(f"database {stat.st_size} {stat.st_mtime_ns}\0".encode())
        wal = database.with_name(database.name + ".wal")
        if wal.exists():
            stat = wal.stat()
            digest.update(f"wal {stat.st_size} {stat.st_mtime_ns}".encode())
        else:
            digest.update(b"wal missing")
    return digest.hexdigest()


def run_file(inputs: str, run_id: str) -> Path:
    """Return a run's own file: named by its inputs' fingerprint, so the runs made with them are found without reading
    the others, and by its id, so no other run is ever written to it."""
    return RUNS / f"{inputs[:32]}_{run_id}.pkl"


def runs_made_with(inputs: str) -> list[dict]:
    """Return the saved runs made with these inputs, oldest first, deleting any broken file among them (see read_run).
    The caller holds the save lock."""
    runs = []
    for path in RUNS.glob(f"{inputs[:32]}_*.pkl"):
        try:
            saved = read_run(path)
        except BrokenRunError:
            path.unlink(missing_ok=True)
            continue
        if saved is not None and saved["inputs"] == inputs:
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


class BrokenRunError(Exception):
    """A run file whose contents can only be bad bytes (see read_run), so it can never be read and is deleted."""


def read_run(path: Path) -> dict | None:
    """Return the run saved in path, or None when there is none or it isn't one this version can read. The caller
    holds the save lock.

    Raises BrokenRunError when the contents can only be bad bytes: cut short, not a pickle, or holding text or a length
    no pickle could. Any other failure is skipped, never deleted, as it may be a whole run this version can't read
    (e.g. one saved before a library update moved or changed a class it holds, by a newer Python, or by another version
    of the app; or the machine is out of memory for now): its paid drafts come back with a version that reads it, and
    it goes only when it is among the oldest beyond KEEP_RUNS (see prune).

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
    except (pickle.UnpicklingError, EOFError, UnicodeDecodeError, OverflowError) as error:
        raise BrokenRunError(str(error)) from error
    except Exception:  # Whole, but holding something this version can't rebuild.
        return None
    if not (
        isinstance(saved, dict)
        and set(saved) == set(KEYS)
        and isinstance(saved["inputs"], str)
        and has_run_time(saved["ran_at"])
    ):
        return None  # Not a run this version saved, so it can't be compared or checked.
    return saved


def read_own_file(path: Path) -> dict | None:
    """Return the run saved in a run's own file (see read_run), or None when it is broken too, as saving replaces it."""
    try:
        return read_run(path)
    except BrokenRunError:
        return None


def has_run_time(ran_at: object) -> bool:
    """Whether a run time can be compared with others: one with its time zone, as runs have been saved since.

    Times without one can't be: when the clocks go back, a later run would look earlier.
    """
    return isinstance(ran_at, datetime) and ran_at.tzinfo is not None


def can_save(run: MutableMapping | None = None) -> bool:
    """Whether a run (the session's, by default) can be saved: one with every part a saved run has, a fingerprint to
    check it against later, and a run time to tell which of two runs is newer. A run not yet confirmed (see remember)
    can't be saved until it is."""
    run = st.session_state if run is None else run
    return (
        all(key in run for key in KEYS)
        and run["inputs"] is not None
        and has_run_time(run["ran_at"])
        and not run.get(UNCONFIRMED)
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


@contextlib.contextmanager
def inputs_lock(wait: float = 0) -> Iterator[bool]:
    """Try to hold the lock an audit holds while it runs, and Setup while it saves settings or a plan file, waiting up
    to wait seconds. Yields whether it is held; when it isn't, an audit is running or Setup is saving, in this or
    another tab.

    So Setup can't change the settings or plan files while an audit reads them, and an audit can't start while Setup is
    writing them. An audit or a save waits a moment (INPUTS_WAIT_SECONDS), so another tab only checking the lock (see
    audit_running) never turns it away. Tabs of one app share INPUTS_LOCK; copies of the app share an operating system
    lock on last_runs/.inputs.lock, which the system frees when its holder exits, even in a crash, so it is never left
    held.

    When last_runs/.inputs.lock can't be made (e.g. the app folder can't be written), INPUTS_LOCK alone is held, so an
    audit still runs, as it did before the lock existed; only saving the run fails, and says so. Another copy of the app
    changing a plan file meanwhile is still caught: a run whose inputs changed while it ran is never kept (see remember).
    """
    deadline = time.monotonic() + wait
    acquired = INPUTS_LOCK.acquire(timeout=wait) if wait > 0 else INPUTS_LOCK.acquire(blocking=False)
    if not acquired:
        yield False
        return
    try:
        try:
            RUNS.mkdir(exist_ok=True)
            lock = open(RUNS / ".inputs.lock", "a+b")  # noqa: SIM115 - closed by the with below, once the holder is done.
        except OSError:
            lock = None
        if lock is None:
            yield True
            return
        with lock:
            while True:
                try:
                    lock_file(lock)
                    held = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        held = False
                        break
                    time.sleep(0.05)
            try:
                yield held
            finally:
                if held:
                    # Closing the file frees the lock too, so a failed unlock never leaves it held.
                    with contextlib.suppress(OSError):
                        unlock_file(lock)
    finally:
        INPUTS_LOCK.release()


def audit_running() -> bool:
    """Whether an audit is running (or Setup is saving) in this or another tab, so Setup can say why it can't save.

    It waits a moment (CHECK_WAIT_SECONDS), so another tab only checking too, at the same instant, is never taken for a
    running audit.
    """
    with inputs_lock(wait=CHECK_WAIT_SECONDS) as held:
        return not held


def hold_run() -> dict:
    """Return the session's run as a plain dict sharing its drafts, taken before a paid draft is asked for.

    A click while Claude writes stops the script the next time it reads or writes st.session_state, so a draft filed
    through it then would be lost. One filed in this dict (see add_draft) is in the session at once, and can be saved
    (see save) before the script can be stopped.
    """
    st.session_state.setdefault("drafts", {})
    st.session_state.setdefault(MINE, set())
    return session_run()


def add_draft(key: str, ticket: str, run: dict | None = None) -> None:
    """File a draft this tab just wrote under its problem (see draft_key) in a run (see hold_run; the session's, by
    default), noting it as this tab's own, so the next save keeps it over the copy on disk (see save)."""
    run = hold_run() if run is None else run
    run["drafts"][key] = ticket
    run[MINE].add(key)


def save(new_run: bool = False, run: MutableMapping | None = None) -> bool:
    """Write a run (the session's, by default) and its drafts to the run's own file, replacing it in one step so a
    crash never leaves half a file.

    No other run is written to its file, so a save never replaces another tab's run. Drafts are merged with the ones
    saved for the same run, by this or another tab: the saved one of each problem is the newest, unless this tab wrote
    its own since it last saved (see add_draft), so a draft a tab only loaded never replaces a newer one another tab
    paid for, and none is lost. They are merged into the run's own dict, so a page already holding it (e.g. Tickets,
    mid-way through listing the problems) shows the other tab's drafts too. A new run takes the drafts saved with
    older runs made with the same inputs, for the problems it finds too, then deletes those runs (see prune). A run this
    tab never wrote is saved as a new run, whoever saves it, so one whose first save failed still does both.

    A run that can't be saved (see can_save) returns False: one made before runs were saved, one with no fingerprint,
    as its inputs couldn't be read or changed while it ran, or one not yet confirmed (see remember).
    """
    run = st.session_state if run is None else run
    if DEMO or "results" not in run:
        return True
    if not can_save(run):
        return False
    new_run = new_run or not run.get(SAVED)
    path = run_file(run["inputs"], run["run_id"])
    # A file of its own for each save, so two tabs saving the same run at once can't write into the same one.
    partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.new")
    try:
        # Locked from read to write, so another tab's draft for the same run saved in between can't be overwritten.
        with save_lock():
            saved = [found for found in (runs_made_with(run["inputs"]) if new_run else [read_own_file(path)]) if found]
            merged = drafts_of(saved)
            merged.update({key: run["drafts"][key] for key in run.get(MINE, ()) if key in run["drafts"]})
            run["drafts"].update(merged)
            with open(partial, "wb") as f:
                pickle.dump({key: run[key] for key in KEYS}, f)
            os.replace(partial, path)
            run[SAVED] = True
            if new_run:
                older = [
                    run_file(found["inputs"], found["run_id"]) for found in saved if found["ran_at"] < run["ran_at"]
                ]
                prune(path, older)
    except OSError:
        with contextlib.suppress(OSError):
            partial.unlink(missing_ok=True)
        raise  # Each caller says what wasn't kept: the run, or a draft.
    # Saved, so the copy on disk now holds this tab's drafts. Emptied in place, as the session shares it (see hold_run).
    if run.get(MINE):
        run[MINE].clear()
    return True


def prune(new: Path, older: list[Path]) -> None:
    """Delete what a new run, saved in new, leaves redundant. The caller holds the save lock.

    Older runs made with the same inputs (older) would never be shown again, as the newest is, and their drafts are in
    it. A newer one, e.g. another tab's run made while this one waited to be confirmed, is kept. Beyond KEEP_RUNS, the
    least recently saved go. Half-written files left by a crash go too: every write holds the lock, so none is in
    progress. A tab still showing a deleted run saves it again with its next draft, or as it takes it off the page. A
    file that can't be deleted right now is left for the next run.
    """
    others = [path for path in RUNS.glob("*.pkl") if path != new and path not in older]
    for path in [*RUNS.glob("*.new"), *older]:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
    kept = []
    for path in others:
        with contextlib.suppress(OSError):
            kept.append((path.stat().st_mtime_ns, path))
    for _, path in sorted(kept, reverse=True)[KEEP_RUNS - 1 :]:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


class RunNotKeptError(Exception):
    """A run that is shown once and never kept, with why: what it read can't be checked or may be mixed."""


class RunNotConfirmedError(Exception):
    """A run kept on the page but not saved yet, as its inputs couldn't be checked when it ended (see remember)."""


# Session keys, none saved with a run: the run being made, until it is on the page (see expect_run); what keeping it
# said, shown by the next page; a run waiting to be confirmed (see remember); whether the run has a file of its
# own, written or loaded by this tab; the drafts this tab wrote since it last saved (see add_draft); runs this tab
# couldn't save, set aside by their inputs (see put_away); and whether the last page load couldn't load a saved run for
# a moment (see restore).
INCOMING = "incoming"
NOTICE = "audit_notice"
UNCONFIRMED = "unconfirmed"
SAVED = "saved"
MINE = "my_drafts"
SET_ASIDE = "set_aside"
LOAD_FAILED = "load_failed"


def expect_run(inputs: str | None) -> dict:
    """Put a plain dict in the session for the run about to be made with these inputs, and return it.

    A click while the checks run stops the script the next time it reads or writes st.session_state, so a finished run
    put there then would be lost. One put in this dict (see remember) is in the session already, and is moved onto the
    page (see take_in) by this script, or by the next page load when a click stops this one. It starts with the drafts
    this tab has for the same inputs, so they show next to the problems the new run finds again, even when nothing can
    be saved.
    """
    incoming = {"started": inputs, "drafts": {}, MINE: set()}
    if inputs is not None:
        for run in (st.session_state.get(SET_ASIDE, {}).get(inputs), session_run()):
            if run is not None and run.get("inputs") == inputs:
                incoming["drafts"].update(run["drafts"])
                incoming[MINE].update(run.get(MINE, ()))
    st.session_state[INCOMING] = incoming
    return incoming


def take_in() -> None:
    """Move a run made since the last page load, if any, from where expect_run left room for it onto the page.

    Every step can be stopped by a click and done again by the next page load: the run leaves INCOMING last.
    """
    incoming = st.session_state.get(INCOMING)
    if incoming is None:
        return
    if notice := incoming.get("notice"):
        st.session_state[NOTICE] = notice
    if (run := incoming.get("run")) is not None:
        confirmed = run["inputs"] is not None and not run.get(UNCONFIRMED)
        if st.session_state.get("run_id") != run["run_id"]:
            same = incoming["started"] is not None and st.session_state.get("inputs") == incoming["started"]
            if same:
                # Its inputs were just read as the new run started, and still match, so it is confirmed.
                st.session_state.pop(UNCONFIRMED, None)
            if same and confirmed:
                drop_from_session()  # The new run replaces it, and has its drafts.
            else:
                put_away()  # Saved, or set aside, if anything of it is unsaved.
        show(run)
        if confirmed:
            st.session_state.get(SET_ASIDE, {}).pop(run["inputs"], None)  # The new run has its drafts too.
    st.session_state.pop(INCOMING)


def show(run: dict) -> None:
    """Put a run on the page. Its results go last: without them a page has no run, so one stopped by a click partway
    is never taken for a whole run, nor mixed with the one it replaces."""
    drop_from_session()
    for key in (*KEYS, UNCONFIRMED, SAVED, MINE):
        if key in run and key != "results":
            st.session_state[key] = run[key]
    st.session_state["results"] = run["results"]


def remember(results: dict, inputs: str | None, incoming: dict | None = None) -> None:
    """Keep a new run in the session and on disk, with any drafts already saved for its problems (see save).

    incoming is where expect_run left room for it before the checks ran. Nothing here touches st.session_state then, so
    a click made while they ran can't stop the script before the run is checked and saved; the caller moves it onto the
    page (see take_in). Without one, the run is moved there too.

    inputs is the fingerprint taken as the run started. A run whose inputs couldn't be fingerprinted, or changed while
    it ran (outside the app: Setup can't save during a run), raises RunNotKeptError saying why. It stays in the session
    with no fingerprint, so it is shown this once but never saved, and the next page load drops it (see restore): one
    whose inputs changed may have read some old and some new, so it must never come back as a run made with either.

    When the inputs can't be read as it ends (e.g. BigQuery doesn't answer), nothing says they changed, so the paid run
    isn't thrown away: it stays on the page, unconfirmed and unsaved, and RunNotConfirmedError says so. A later page
    load that reads the inputs saves it if they still match (the same check, made later), or drops it if they don't.

    Raises OSError when the run can't be saved right now (e.g. another tab holds the lock); it stays current in the
    session, and the next page load tries again (see restore).
    """
    if incoming is None:
        try:
            incoming = expect_run(inputs)
            remember(results, inputs, incoming)
        finally:
            take_in()
        return
    run = {
        "results": results,
        "drafts": incoming["drafts"],
        # With its time zone, so runs on either side of a clock change still compare in the right order. The demo's
        # run was saved long before, so it gets no run time.
        "ran_at": None if DEMO else datetime.now().astimezone(),
        "inputs": inputs,
        "run_id": uuid.uuid4().hex,
        MINE: incoming[MINE],
        SAVED: False,
        UNCONFIRMED: True,  # Until its inputs are read again below, so it is never saved before they are known to match.
    }
    incoming["run"] = run
    if inputs is None:
        del run[UNCONFIRMED]
        raise RunNotKeptError("the settings, tracking plan files or data couldn't be read when it started")
    try:
        ended = read_inputs_fingerprint(fresh=True)
    except (ValueError, OSError) as error:
        raise RunNotConfirmedError(
            f"the settings, tracking plan files or data couldn't be checked as it ended ({error})"
        ) from error
    del run[UNCONFIRMED]
    if ended != inputs:
        run["inputs"] = None
        raise RunNotKeptError(
            "the settings, tracking plan files or data changed while it ran, or can't be read now, so its results may "
            "mix old and new"
        )
    save(new_run=True, run=run)


def draft_key(check: str, problem: str) -> str:
    """Name a draft by its check and a hash of its problem's text, so a saved draft only ever shows next to the problem
    it was written for, even when a newer version of the app lists the problems in another order."""
    return f"{check}_{hashlib.sha256(problem.encode()).hexdigest()[:16]}"


def drop_from_session() -> None:
    """Drop the run and drafts from this session only. The run keeps its file, so it comes back if it matches again."""
    for key in (*KEYS, UNCONFIRMED, SAVED, MINE):
        st.session_state.pop(key, None)


def session_run() -> dict:
    """Return the session's run with what this tab knows about it: whether it has its own file, its own drafts, and
    whether it is still to be confirmed."""
    return {key: st.session_state[key] for key in (*KEYS, SAVED, MINE, UNCONFIRMED) if key in st.session_state}


def unsaved(run: MutableMapping) -> bool:
    """Whether a run with a fingerprint holds anything not on disk: it was never saved, this tab wrote drafts since it
    last saved, or its file was deleted to keep KEEP_RUNS (see prune) and no run made with its inputs is left. A run
    whose file a newer run made with the same inputs replaced isn't: that run took its drafts, and saving it again would
    bring back the file it replaced."""
    if not run.get(SAVED) or run.get(MINE):
        return True
    return not any(RUNS.glob(f"{run['inputs'][:32]}_*.pkl"))


def set_aside(run: dict) -> None:
    """Keep a confirmed run this tab couldn't save in the session, by its inputs, to save or show once that can be done.

    One is kept for each set of inputs, the newest, with the drafts of an older one set aside with them; up to
    KEEP_RUNS, the oldest going first, as on disk.
    """
    aside = st.session_state.setdefault(SET_ASIDE, {})
    if (earlier := aside.get(run["inputs"])) is not None:
        older, newer = sorted((earlier, run), key=lambda found: found["ran_at"])
        newer["drafts"] = {**older["drafts"], **newer["drafts"]}
        newer[MINE] = older.get(MINE, set()) | newer.get(MINE, set())
        run = newer
    aside[run["inputs"]] = run
    while len(aside) > KEEP_RUNS:
        del aside[min(aside, key=lambda inputs: aside[inputs]["ran_at"])]


def put_away() -> None:
    """Take the session's run off the page, as its inputs no longer match, without losing it: saved first if anything
    of it isn't, so it comes back from its file when they match again; or set aside in the session when it can't be
    saved right now (another tab holds the lock). A run still to be confirmed is dropped: its inputs are known to
    differ from those it started with, so it may have read some old and some new (see remember). So is one with no
    fingerprint, which could never be checked."""
    if "results" not in st.session_state:
        return
    if can_save() and unsaved(st.session_state):
        try:
            save()
        except OSError:
            set_aside(session_run())
    drop_from_session()


def save_set_aside(inputs: str) -> None:
    """Save the runs set aside with other inputs than these, now that the inputs can be read; any still out of reach
    stay set aside for the next page load."""
    aside = st.session_state.get(SET_ASIDE, {})
    for other in [other for other in aside if other != inputs]:
        with contextlib.suppress(OSError):
            save(run=aside[other])
            del aside[other]


def restore() -> None:
    """Keep the session's run in step with the settings, plan files and database, before any page shows it.

    Runs on every page load. A session's run made with other inputs (changed outside the app, e.g. before a run that
    then failed) is put away (see put_away): never lost, though it may not be saved. A session without a run then
    loads the run made with the inputs there are now: one this tab set aside, or the newest saved one, so changing
    them back (e.g. switching the source and back) brings a run and its paid drafts back. A saved run comes with the
    drafts of any older run made with them, e.g. one drafted in another tab. A broken run file is deleted. A run
    kept unconfirmed (see remember) is saved once its inputs are read and still match; one whose save failed, on the
    next page load that can save it; and runs set aside, once they can be.

    While the inputs can't be read (the run would fail too), a confirmed run can't be checked, so it isn't shown: it is
    set aside if anything of it is unsaved (else its file brings it back), and comes back once they can be read and
    still match. A run still to be confirmed stays on the page, unsaved, as remember said it would: it was just made,
    and nothing says its inputs changed; once they are read and differ, it is dropped (see put_away). A session's run
    with no fingerprint (its inputs couldn't be read when it ran, or changed while it ran) can't ever be checked, and
    isn't saved, so it is dropped on the next page load. When a saved run can't be loaded for a moment (another tab is
    saving), LOAD_FAILED says so, so a page doesn't say none matches.
    """
    st.session_state.pop(LOAD_FAILED, None)
    take_in()  # A run that finished as a click stopped the page comes first, so it is checked like any other.
    if DEMO:
        return
    if not runs_to_match():
        return  # Nothing to check or load, so the data isn't asked about (for BigQuery, a query a page would wait on).
    inputs = inputs_fingerprint()
    if inputs is None:
        if st.session_state.get(UNCONFIRMED):
            return
        if can_save() and unsaved(st.session_state):
            set_aside(session_run())
        drop_from_session()
        return
    save_set_aside(inputs)
    if "results" in st.session_state:
        if st.session_state.get("inputs") == inputs:
            # Read and still matching, so a run kept unconfirmed is confirmed. Anything of it unsaved (it was just
            # confirmed, or a save failed, e.g. another tab held the lock) is saved now, so a refresh can't lose it; a
            # save that fails again is tried on the next page load.
            st.session_state.pop(UNCONFIRMED, None)
            # A run set aside with the same inputs (one this run replaced while unconfirmed) has drafts for it too.
            if (older := st.session_state.get(SET_ASIDE, {}).get(inputs)) is not None:
                run = hold_run()
                for key in older["drafts"].keys() - run["drafts"].keys():
                    run["drafts"][key] = older["drafts"][key]
                    if key in older.get(MINE, ()):
                        run[MINE].add(key)
                st.session_state[SET_ASIDE].pop(inputs, None)
            if can_save() and unsaved(st.session_state):
                with contextlib.suppress(OSError):
                    save()
            return
        # Made with other inputs, or with inputs that couldn't be read when it ran, so it can't be shown as current.
        put_away()
    aside = st.session_state.get(SET_ASIDE, {})
    if (match := aside.get(inputs)) is not None:
        try:
            save(run=match)  # Then loaded from its file below, with the drafts of any other run made with these inputs.
        except OSError:
            show(match)
            aside.pop(inputs)  # Only once it is on the page, so a click that stops this never loses it.
            return
        aside.pop(inputs)
    if not RUNS.is_dir():
        return
    try:
        # Read, checked and, if broken, deleted under the lock, so a run another tab saves meanwhile can't be the one
        # deleted.
        with save_lock():
            if runs := runs_made_with(inputs):
                show(runs[-1] | {"drafts": drafts_of(runs), MINE: set(), SAVED: True})
    except OSError:
        st.session_state[LOAD_FAILED] = True  # The lock or a file is busy for a moment: the next page load tries again.


def out_of_reach(run_the_audit: str) -> str | None:
    """Say why a saved run may only be out of reach just now, after a page load (see restore) left none in the session,
    or None when nothing is: run_the_audit says where to run it, to see what's wrong.

    So a page never sends anyone to pay for a run they already have, when it only couldn't be loaded or matched.
    """
    if st.session_state.get(LOAD_FAILED):
        return (
            "The saved run couldn't be loaded just now, as another tab is saving or a file is busy. Reload in a moment."
        )
    if runs_to_match() and inputs_fingerprint() is None:  # Reused from the page load's check: BigQuery isn't asked.
        return (
            "The settings, tracking plan files or data can't be read right now (e.g. BigQuery isn't answering), so the "
            f"saved runs can't be matched to them and none is shown. Reload in a minute, or {run_the_audit} to see "
            "what's wrong."
        )
    return None


def explain_no_run(run_the_audit: str, to_do: str) -> None:
    """Say why a page has no run to show, and what to do: run_the_audit says where to run it (e.g. "run the audit on
    the Results page"), and to_do what for (e.g. "to draft tickets").

    A saved run that only couldn't be loaded or matched just now isn't reported as missing (see out_of_reach).
    """
    run_it = run_the_audit[0].upper() + run_the_audit[1:]
    if reason := out_of_reach(run_the_audit):
        st.warning(reason, icon=":material/warning:")
    elif has_saved_runs():
        st.info(
            "No saved run was made with the current settings, tracking plan files and data, so none is shown. "
            f"{run_it} {to_do}."
        )
    else:
        st.info(f"{run_it} {to_do}.")


def has_saved_runs() -> bool:
    """Whether any run is saved, so a page with no current run can say none matches, rather than that none was run."""
    return RUNS.is_dir() and any(RUNS.glob("*.pkl"))


def runs_to_match() -> bool:
    """Whether any run could be shown once it matches the inputs: the session's, one set aside, or a saved one."""
    return "results" in st.session_state or bool(st.session_state.get(SET_ASIDE)) or has_saved_runs()


def describe_run_time() -> str | None:
    """Say when the session's run was made, e.g. "Last run: Dec 9, 2026 at 14:05", or None for the demo's saved run."""
    ran_at = st.session_state.get("ran_at")
    if ran_at is None:
        return None
    return f"Last run: {ran_at:%b} {ran_at.day}, {ran_at.year} at {ran_at:%H:%M}"
