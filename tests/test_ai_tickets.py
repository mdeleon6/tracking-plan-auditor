from types import SimpleNamespace

import pandas as pd
import pytest

import ai_tickets
from ai_tickets import find_severity, find_unsupported_dates, find_unsupported_numbers, with_event_records


def test_find_severity_reads_the_header():
    assert find_severity("**Found by:** · **Date found:** · **Severity:** Medium\n") == "Medium"


def test_find_severity_rejects_anything_else():
    assert find_severity("**Severity:** Medium, set by the tracking plan.\n") is None


def test_claude_is_told_not_to_work_out_dates():
    assert "Do not work out any date either, such as the day before or after a date you were given" in (
        ai_tickets.SYSTEM_PROMPT
    )


def test_unsupported_numbers_ignore_thousands_separators():
    assert find_unsupported_numbers("1,533 records on Nov 1, 2020", "1533 records on Nov 1, 2020") == set()


def fake_client(stop_reason: str, content: list) -> SimpleNamespace:
    """Return a stand-in for the Anthropic client that answers with the given reply."""
    reply = SimpleNamespace(stop_reason=stop_reason, content=content)
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: reply)))


PERIOD = "Dates with no data:\n- Nov 1, 2020 to Nov 22, 2020\nDec 24, 2020: 12 events"


def test_claude_is_told_to_write_every_date_as_the_check_results_do():
    assert "Write every date exactly as the input writes dates" in ai_tickets.SYSTEM_PROMPT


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
        ("Nov 1-22, 2020 had no data.", "Nov 1"),  # A range.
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


def test_a_count_after_a_date_is_not_read_as_a_day():
    assert find_unsupported_dates("On Dec 24, 2020 - 12 events, and Dec 24, 2020 to 12 more.", PERIOD) == set()


def test_severity_with_a_note_after_it_is_not_read():
    assert find_severity("**Severity:** High (set by the tracking plan)\n") is None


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


def test_a_clean_draft_is_not_sent_back(monkeypatch):
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client([CLEAN], sent))

    assert ai_tickets.draft_ticket(PROBLEM) == CLEAN
    assert len(sent) == 1


def test_a_draft_still_flagged_after_the_last_revision_is_returned_with_its_flags(monkeypatch):
    drafts = [f"# Draft {number}\n**Severity:** High\nData starts on Nov 23, 2020." for number in range(1, 4)]
    sent = []
    monkeypatch.setattr(ai_tickets.anthropic, "Anthropic", lambda: replying_client(drafts, sent))

    assert ai_tickets.draft_ticket(PROBLEM) == drafts[-1]
    assert len(sent) == ai_tickets.MAX_REVISIONS + 1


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
