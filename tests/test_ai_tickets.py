from types import SimpleNamespace

import pandas as pd
import pytest

import ai_tickets
from ai_tickets import find_severity, find_unsupported_dates, find_unsupported_numbers, with_event_records


def test_find_severity_reads_the_header():
    assert find_severity("**Found by:** · **Date found:** · **Severity:** Medium\n") == "Medium"


@pytest.mark.parametrize(
    "header",
    ["**Severity:** Medium, set by the tracking plan.\n", "**Severity:** High (set by the tracking plan)\n"],
    ids=["after a comma", "in brackets"],
)
def test_a_severity_with_anything_after_it_is_not_read(header):
    assert find_severity(header) is None


@pytest.mark.parametrize(
    "instruction",
    [
        "Do not work out any date either, such as the day before or after a date you were given",
        "Write every date exactly as the input writes dates",
        "Never put a bare number straight after a date",
    ],
    ids=["no worked-out dates", "dates written as the check results write them", "no bare number after a date"],
)
def test_claude_is_told_how_to_handle_dates(instruction):
    # Requirement: Claude is told the date rules, so fewer drafts are flagged and sent back as paid corrections. Claude
    # is a stand-in in every other test, so only this test notices an instruction going missing.
    assert instruction in ai_tickets.SYSTEM_PROMPT


@pytest.mark.parametrize(
    ("ticket", "problem"),
    [("1,533 records", "1533 records"), ("1533 records", "1,533 records"), ("1,533 records", "1,533 records")],
    ids=["separator in the ticket", "separator in the check results", "copied with its separator"],
)
def test_unsupported_numbers_ignore_thousands_separators(ticket, problem):
    # Requirement: a number in the check results passes however either side writes its thousands.
    assert find_unsupported_numbers(f"{ticket} on Nov 1, 2020", f"{problem} on Nov 1, 2020") == set()


@pytest.mark.parametrize(
    ("ticket", "flagged"),
    [
        ("Coverage is 92.1, which is 7.5 below 99.", {"7.5"}),  # A difference.
        ("85.0% of records had it.", {"85.0"}),  # A percentage: 100% less the 15.0% missing.
        ("Together 23 records lacked it.", {"23"}),  # A sum: 3 + 20.
    ],
    ids=["difference", "percentage", "sum"],
)
def test_numbers_worked_out_from_the_check_results_are_flagged(ticket, flagged):
    # Requirement: every number in a ticket is copied from the check results, never worked out from them.
    problem = "Coverage is 92.1 and the threshold is 99. Missing on 3 of 20 records (15.0%)."

    assert find_unsupported_numbers(ticket, problem) == flagged


def fake_client(stop_reason: str, content: list) -> SimpleNamespace:
    """Return a stand-in for the Anthropic client that answers with the given reply."""
    reply = SimpleNamespace(stop_reason=stop_reason, content=content)
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: reply)))


PERIOD = "Dates with no data:\n- Nov 1, 2020 to Nov 22, 2020\nDec 24, 2020: 12 events"


def test_dates_in_full_from_the_check_results_pass():
    ticket = "From Nov 1, 2020 to Nov 22, 2020, and on Dec 24, 2020 - 12 events arrived. 12 of 92 days, 1/2 of them."

    assert find_unsupported_dates(ticket, PERIOD) == set()


def test_dates_worked_out_or_not_in_the_check_results_are_flagged():
    assert find_unsupported_dates("Data starts on Nov 23, 2020. Dec 8, 2020 too.", PERIOD) == {
        "Nov 23, 2020",
        "Dec 8, 2020",
    }


@pytest.mark.parametrize(
    ("ticket", "flagged"),
    [
        ("On Dec 24 - 12 events arrived.", "Dec 24"),  # No year.
        ("Nov 1-22, 2020 had no data.", "Nov 1-22, 2020"),  # A range, named whole.
        ("On 1-22 Nov 2020.", "1-22 Nov 2020"),  # A range, day first.
        ("From Dec 24, 2020 to 26.", "Dec 24, 2020 to 26"),  # A range ending in a bare day.
        ("From Dec 24, 2020-26, 2020.", "Dec 24, 2020-26"),
        ("On December 24, 2020.", "December 24, 2020"),  # Month spelled out.
        ("On Dec. 24, 2020.", "Dec. 24, 2020"),
        ("On Dec 24 2020.", "Dec 24 2020"),  # No comma.
        ("On 24 Dec 2020.", "24 Dec 2020"),  # Day first.
        ("On the 24th of December.", "24th of December"),
        ("The 3 Dec. events.", "3 Dec"),
        ("On 2020-12-24.", "2020-12-24"),  # In numbers.
        ("On 12/24/2020.", "12/24/2020"),
        ("event_date 20201224", "20201224"),  # As GA4 stores dates.
    ],
)
def test_dates_not_written_as_the_check_results_write_them_are_flagged(ticket, flagged):
    assert find_unsupported_dates(ticket, PERIOD) == {flagged}


@pytest.mark.parametrize(
    "copied",
    [
        "Independence Day (4th of July)",  # A holiday's name from the tracking plan's calendar.
        "Boxing Day (Dec 26 in UK)",  # Its observed column.
        "the 1st of May promotion",
        "Jul 4, 2026 (Independence Day (4th of July))",  # As a low-days problem lists a holiday.
    ],
)
def test_text_the_check_results_hold_word_for_word_passes(copied):
    # Requirement: text copied exactly from the check results is never flagged, however it writes a date.
    problem = f"Low days:\n- {copied}"

    assert find_unsupported_dates(f"See {copied}.", problem) == set()


def test_a_date_only_partly_in_the_check_results_is_still_flagged():
    # Requirement: only text the check results hold word for word passes, not a date that shares part of it.
    problem = "Low days:\n- Jul 4, 2026 (Independence Day (4th of July))"

    assert find_unsupported_dates("On Jul 4 and on the 4th of July, 2026.", problem) == {"Jul 4", "4th of July, 2026"}


def test_a_date_in_numbers_after_words_ending_in_a_year_is_read_whole():
    # Requirement: every date not in the check results is named, so Claude is told exactly what to fix.
    assert find_unsupported_dates("The 2nd of December, 2020-11-03 and 11/03/2020.", PERIOD) == {
        "2nd of December",
        "2020-11-03",
        "11/03/2020",
    }


def test_a_count_after_a_date_is_not_read_as_a_day():
    assert find_unsupported_dates("On Dec 24, 2020 - 12 events, and Dec 24, 2020 to 12 more.", PERIOD) == set()


@pytest.mark.parametrize(
    ("ticket", "flagged"),
    [
        ("Coverage fell on Dec 24, 2020 to 57.0%.", set()),
        ("Dec 24, 2020 - 57.0% of records.", set()),
        ("Dec 24, 2020 to 57%.", set()),
        ("Dec 24, 2020 to 12,000 events.", set()),
        ("On Dec 24 - 57.0% of them.", {"Dec 24"}),  # Flagged for its missing year only, not as Dec 24 to 57.
    ],
    ids=["decimal percent", "after a dash", "whole percent", "thousands", "date without its year"],
)
def test_a_value_after_a_date_is_not_read_as_the_end_of_a_range(ticket, flagged):
    # Requirement: a percentage or a number with decimals or thousands after a date is a value, not a day, so a
    # ticket copying the check results isn't flagged (a paid correction) and an unsupported date is named as written.
    problem = "Dec 24, 2020: 57.0% of 12,000 events."

    assert find_unsupported_dates(ticket, problem) == flagged


def replying_client(replies: list[str], sent: list) -> SimpleNamespace:
    """Return a stand-in for the Anthropic client that answers with each reply in turn, noting the messages sent."""
    replies = iter(replies)

    def create(**kwargs):
        sent.append([dict(message) for message in kwargs["messages"]])
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        if reply is None:
            return SimpleNamespace(stop_reason="max_tokens", content=[SimpleNamespace(type="text", text="# Half")])
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=reply)])

    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))


PROBLEM = "Event: purchase\nDates with no data:\n- Nov 1, 2020 to Nov 22, 2020\nDays: 22 of 92."
CLEAN = "# purchase has no data\n**Severity:** High\nNo data on 22 of 92 days, Nov 1, 2020 to Nov 22, 2020."


def test_a_flagged_draft_is_sent_back_with_what_is_wrong(monkeypatch):
    flagged = "# purchase has no data\n**Severity:** High (set by the plan)\nData starts on Nov 23, 2020, 23 days in."
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([flagged, CLEAN], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == CLEAN

    assert len(sent) == 2
    assert sent[1][1] == {"role": "assistant", "content": flagged}
    correction = sent[1][2]["content"]
    assert "These numbers are not in the check results: 23." in correction
    assert "These dates are not in the check results, or not written as they write dates: Nov 23, 2020." in correction
    assert "The header has no severity the checks can read." in correction


def test_a_count_read_as_the_end_of_a_range_is_sent_back_with_how_to_write_it(monkeypatch):
    # Requirement: a count straight after a date reads exactly like the last day of a range, so it is flagged; the
    # correction says to write what the number counts, so the redraft passes instead of being flagged again.
    flagged = "# purchase has no data\n**Severity:** High\nNo data on 22 of 92 days, Nov 1, 2020 to 22."
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([flagged, CLEAN], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == CLEAN

    correction = sent[1][2]["content"]
    assert "not written as they write dates: Nov 1, 2020 to 22." in correction
    assert "Follow a number written straight after a date with what it counts" in correction


def test_a_clean_draft_is_not_sent_back(monkeypatch):
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([CLEAN], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == CLEAN
    assert len(sent) == 1


def test_drafts_still_flagged_after_the_last_revision_return_the_latest_of_the_least_flagged(monkeypatch):
    # Requirement: when no draft passes, the one with the fewest flags is kept; of equals, the latest. Each correction
    # changes what is flagged (another wrong date each time), so every revision is made.
    drafts = [f"# Draft\n**Severity:** High\nData starts on Nov {day}, 2020." for day in (23, 24, 25)]
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client(drafts, sent))

    assert ai_tickets.draft_ticket(PROBLEM) == drafts[-1]
    assert len(sent) == ai_tickets.MAX_REVISIONS + 1


def test_a_correction_that_leaves_the_same_flags_is_not_sent_back_again(monkeypatch):
    # Requirement: a correction that comes back with exactly what the draft before it had flagged isn't paid for
    # again, as the same correction would most likely change nothing; the latest of them is kept, with its flags.
    drafts = [f"# Draft {name}\n**Severity:** High\nData starts on Nov 23, 2020." for name in ("one", "two", "three")]
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client(drafts, sent))

    assert ai_tickets.draft_ticket(PROBLEM) == drafts[1]
    assert len(sent) == 2


def test_a_correction_that_comes_back_worse_does_not_replace_a_better_draft(monkeypatch):
    # Requirement: the paid draft with the fewest flags is kept, not just the last one.
    better = "# purchase has no data\n**Severity:** High\nData starts on Nov 23, 2020."  # 2 flags: the number 23 and the date.
    worse = "# purchase has no data\n**Severity:** High\nData starts on Nov 23, 2020 and Nov 24, 2020."  # 4 flags.
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([better, worse, worse], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == better


def test_a_failed_correction_after_a_worse_one_keeps_the_better_draft(monkeypatch):
    # Requirement: when a correction fails, the best finished draft so far is kept.
    better = "# purchase has no data\n**Severity:** High\nData starts on Nov 23, 2020."
    worse = "# purchase has no data\n**Severity:** High\nData starts on Nov 23, 2020 and Nov 24, 2020."
    sent = []
    failure = ai_tickets.anthropic.AnthropicError("network down")
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([better, worse, failure], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == better


def test_flags_count_each_unsupported_number_and_date_and_a_missing_severity():
    # Requirement: 0 means the draft passes; each failing item counts once.
    assert ai_tickets.count_flags(CLEAN, PROBLEM) == 0
    ticket = "# purchase has no data\n**Severity:** High (set by the plan)\nData starts on Nov 23, 2020, 23 days in."
    assert ai_tickets.count_flags(ticket, PROBLEM) == 3  # The number 23, the date Nov 23, 2020 and the severity.


@pytest.mark.parametrize(
    "failure",
    [None, ai_tickets.anthropic.AnthropicError("network down")],
    ids=["cut off", "connection error"],
)
def test_a_failed_correction_keeps_the_draft_already_paid_for(monkeypatch, failure):
    flagged = "# purchase has no data\n**Severity:** High\nData starts on Nov 23, 2020."
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([flagged, failure], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == flagged
    assert len(sent) == 2


def test_a_cut_off_ticket_is_not_returned(monkeypatch):
    text = SimpleNamespace(type="text", text="# Half a ticket")
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: fake_client("max_tokens", [text]))

    with pytest.raises(RuntimeError, match="cut off"):
        ai_tickets.draft_ticket("problem")


def test_a_ticket_claude_declines_to_write_says_so(monkeypatch):
    # Requirement: a refusal is shown as a message saying Claude declined, not as a blank or broken ticket.
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: fake_client("refusal", []))

    with pytest.raises(RuntimeError, match=r"^Claude declined to write this ticket\."):
        ai_tickets.draft_ticket("problem")


def test_a_reply_with_no_text_raises_a_clear_error(monkeypatch):
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: fake_client("end_turn", []))

    with pytest.raises(RuntimeError, match="no ticket text"):
        ai_tickets.draft_ticket("problem")


def test_old_drafts_are_kept_when_drafting_fails(tmp_path, monkeypatch):
    (tmp_path / "draft_1.md").write_text("old ticket", encoding="utf-8")
    monkeypatch.setattr(ai_tickets, "OUTPUT_FOLDER", tmp_path)
    monkeypatch.setattr(ai_tickets, "run_all_checks", lambda: {})
    monkeypatch.setattr(ai_tickets, "describe_all", lambda results: {"field_gaps": ["problem 1", "problem 2"]})
    replies = iter(["new ticket"])

    def draft(problem: str) -> str:
        """Draft the first ticket, then fail, like an API error halfway through."""
        try:
            return next(replies)
        except StopIteration:
            raise RuntimeError("API error") from None

    monkeypatch.setattr(ai_tickets, "draft_ticket", draft)

    with pytest.raises(RuntimeError):
        ai_tickets.draft_all_tickets()

    assert [path.name for path in tmp_path.glob("*.md")] == ["draft_1.md"]
    assert (tmp_path / "draft_1.md").read_text(encoding="utf-8") == "old ticket"


def test_saved_drafts_use_the_saved_run_and_its_plan_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_tickets, "OUTPUT_FOLDER", tmp_path / "drafts")
    monkeypatch.setattr(ai_tickets.plan, "PLAN_DIR", None)
    monkeypatch.setattr(ai_tickets, "run_all_checks", lambda: pytest.fail("the audit should not run"))
    monkeypatch.setattr(ai_tickets, "load_snapshot", lambda: {"settings": {"plan_dir": "saved_plan"}})
    seen = {}

    def describe(results: dict) -> dict:
        """Note the results and plan folder the drafts are described from."""
        seen.update(results=results, plan_dir=ai_tickets.plan.PLAN_DIR)
        return {"field_gaps": ["problem 1"]}

    monkeypatch.setattr(ai_tickets, "describe_all", describe)
    monkeypatch.setattr(ai_tickets, "draft_ticket", lambda problem: "new ticket")

    ai_tickets.draft_all_tickets(saved=True)

    assert seen == {
        "results": {"settings": {"plan_dir": "saved_plan"}},
        "plan_dir": ai_tickets.APP_FOLDER / "saved_plan",
    }
    assert (tmp_path / "drafts" / "draft_1.md").read_text(encoding="utf-8") == "new ticket"


def test_saved_drafts_without_a_saved_run_say_how_to_save_one(monkeypatch):
    def missing() -> dict:
        """Fail like a missing demo/results.pkl."""
        raise FileNotFoundError("results.pkl")

    monkeypatch.setattr(ai_tickets, "load_snapshot", missing)

    with pytest.raises(FileNotFoundError, match=r"run_checks\.py --snapshot"):
        ai_tickets.draft_all_tickets(saved=True)


def test_each_pair_gets_its_events_record_count_over_the_whole_period():
    co_missing = pd.DataFrame({"event_name": ["purchase", "add_to_cart"], "total": [7, 3]})
    daily = pd.DataFrame(
        {
            "event_date": ["20201101", "20201102", "20201101"],
            "event_name": ["purchase", "purchase", "add_to_cart"],
            "event_count": ["4", "3", "5"],
        }
    )

    assert list(with_event_records(co_missing, daily)["event_records"]) == [7, 5]


def drafts_in(folder) -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in folder.glob("*.md")}


def test_new_drafts_replace_all_the_old_ones(tmp_path, monkeypatch):
    drafts, new = tmp_path / "ai_drafts", tmp_path / "new"
    drafts.mkdir()
    new.mkdir()
    (drafts / "draft_1.md").write_text("old", encoding="utf-8")
    (drafts / "draft_2.md").write_text("old", encoding="utf-8")
    (new / "draft_1.md").write_text("new", encoding="utf-8")
    monkeypatch.setattr(ai_tickets, "OUTPUT_FOLDER", drafts)

    ai_tickets.replace_drafts(new)

    assert drafts_in(drafts) == {"draft_1.md": "new"}
    assert sorted(path.name for path in tmp_path.iterdir()) == ["ai_drafts", "new"]


def test_old_drafts_are_kept_when_copying_the_new_ones_fails(tmp_path, monkeypatch):
    drafts, new = tmp_path / "ai_drafts", tmp_path / "new"
    drafts.mkdir()
    new.mkdir()
    (drafts / "draft_1.md").write_text("old", encoding="utf-8")
    (new / "draft_1.md").write_text("new", encoding="utf-8")
    monkeypatch.setattr(ai_tickets, "OUTPUT_FOLDER", drafts)

    def disk_full(source, target):
        target.mkdir()
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ai_tickets.shutil, "copytree", disk_full)

    with pytest.raises(OSError):
        ai_tickets.replace_drafts(new)
    assert drafts_in(drafts) == {"draft_1.md": "old"}
    assert sorted(path.name for path in tmp_path.iterdir()) == ["ai_drafts", "new"]


def test_drafts_left_aside_by_a_stopped_run_are_put_back_first(tmp_path, monkeypatch):
    drafts, new = tmp_path / "ai_drafts", tmp_path / "new"
    (tmp_path / "ai_drafts.old").mkdir()
    (tmp_path / "ai_drafts.old" / "draft_1.md").write_text("old", encoding="utf-8")
    new.mkdir()
    monkeypatch.setattr(ai_tickets, "OUTPUT_FOLDER", drafts)

    def fails(source, target):
        raise OSError("copy failed")

    monkeypatch.setattr(ai_tickets.shutil, "copytree", fails)

    with pytest.raises(OSError):
        ai_tickets.replace_drafts(new)
    assert drafts_in(drafts) == {"draft_1.md": "old"}


def test_every_sample_draft_answers_a_problem_of_the_saved_run_and_passes_the_checks(monkeypatch):
    # The README says every sample draft passes, and the live demo shows each one under its problem, so each file
    # must belong to a problem of the saved run and come through the same checks a new draft goes through.
    # saved_run points the plan folder at the saved run's plan for the whole process; put it back afterwards.
    monkeypatch.setattr(ai_tickets.plan, "PLAN_DIR", ai_tickets.plan.PLAN_DIR)
    problems = ai_tickets.describe_all(ai_tickets.saved_run())
    expected = {
        f"{prefix}{number}.md": problem
        for check, prefix in ai_tickets.PREFIXES.items()
        for number, problem in enumerate(problems.get(check, []), start=1)
        if not ai_tickets.is_example_ticket(problem)
    }

    drafts = {path.name: path.read_text(encoding="utf-8") for path in ai_tickets.OUTPUT_FOLDER.glob("*.md")}

    assert set(drafts) == set(expected)
    issues = {name: ai_tickets.draft_issues(draft, expected[name]) for name, draft in drafts.items()}
    assert {name: found for name, found in issues.items() if found} == {}
