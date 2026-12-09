from types import SimpleNamespace

import pandas as pd
import pytest

import ai_tickets
from ai_tickets import find_severity, find_unsupported_numbers, with_event_records


def test_find_severity_reads_the_header():
    assert find_severity("**Found by:** · **Date found:** · **Severity:** Medium\n") == "Medium"


def test_find_severity_rejects_anything_else():
    assert find_severity("**Severity:** Medium, set by the tracking plan.\n") is None


def test_unsupported_numbers_ignore_thousands_separators():
    assert find_unsupported_numbers("1,533 records on Nov 1, 2020", "1533 records on Nov 1, 2020") == set()


def fake_client(stop_reason: str, content: list) -> SimpleNamespace:
    """Return a stand-in for the Anthropic client that answers with the given reply."""
    reply = SimpleNamespace(stop_reason=stop_reason, content=content)
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: reply)))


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
