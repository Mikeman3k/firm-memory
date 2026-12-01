"""Unit tests for Firm Memory's rules. No model needed: these run anywhere, including CI.

The model is only asked to extract and to write answers. Who can see what, whether a quote
is real, and which citations survive are all decided in code, and that is what's tested here.
"""
import pytest

from firm_memory import answer, extract, retrieve, store

USERS = {
    "alex": {"id": "alex", "name": "Alex", "role": "partner", "deals": ["ledgerline"]},
    "sam": {"id": "sam", "name": "Sam", "role": "principal", "deals": ["ledgerline"]},
    "riley": {"id": "riley", "name": "Riley", "role": "analyst", "deals": []},
}


def src(con, visibility, deal="ledgerline", author="alex", text="Maya: We closed in five days."):
    return store.add_source(con, {"title": f"{visibility} call", "kind": "customer", "date": "2026-11-01",
                                  "author": author, "deal": deal, "visibility": visibility}, text)


def fact(con, sid, statement, grounded=True):
    return store.add_fact(con, sid, {"company": "Ledgerline", "person": "Maya", "kind": "metric",
                                     "statement": statement, "quote": statement}, grounded)


@pytest.fixture
def con():
    return store.connect(":memory:")


def seen(con, uid):
    return {f["statement"] for f in store.visible_facts(con, USERS[uid])}


def test_permissions_firm_deal_partners(con):
    fact(con, src(con, "firm"), "firm-wide fact")
    fact(con, src(con, "deal"), "deal-team fact")
    fact(con, src(con, "partners"), "partners-only fact")
    assert seen(con, "alex") == {"firm-wide fact", "deal-team fact", "partners-only fact"}
    assert seen(con, "sam") == {"firm-wide fact", "deal-team fact"}   # on the deal, not a partner
    assert seen(con, "riley") == {"firm-wide fact"}                   # analyst, no deals


def test_author_always_sees_their_own_notes(con):
    fact(con, src(con, "partners", author="riley"), "riley's own reference notes")
    assert "riley's own reference notes" in seen(con, "riley")


def test_ungrounded_facts_are_never_visible(con):
    fact(con, src(con, "firm"), "made-up fact", grounded=False)
    assert seen(con, "alex") == set()


def test_retrieval_cannot_return_what_the_user_cannot_see(con):
    fact(con, src(con, "partners"), "Dana Whitfield left after the reorg")
    assert retrieve.search(con, USERS["riley"], "Dana Whitfield reorg") == []
    assert retrieve.search(con, USERS["alex"], "Dana Whitfield reorg")


def test_grounding_requires_a_real_quote():
    text = "Maya: Month-end close went from nine days to five after we switched."
    assert extract.ground("month-end close went from nine days to five", text)
    assert not extract.ground("close went from nine days to two", text)
    assert not extract.ground("close went from 9 days to 4", "Maya: close went from 9 days to 5 after we switched")
    assert extract.ground("month end close went from nine days to five after", text)  # small differences are fine
    assert not extract.ground("nine days", text)  # too short to mean anything


def test_fallback_finds_the_supporting_sentence_verbatim():
    text = "Jordan: How was the rollout?\nMaya: The NetSuite integration took eleven weeks. We were promised four."
    s = extract.best_supporting_sentence("NetSuite integration took eleven weeks", text)
    assert s == "The NetSuite integration took eleven weeks."
    assert extract.best_supporting_sentence("They love the pricing page", text) is None
    # the interviewer's own words never count as a source
    assert extract.best_supporting_sentence("How was the rollout", text) is None


def test_feedback_rules(con):
    fid = fact(con, src(con, "partners"), "burn is up 30%")
    with pytest.raises(PermissionError):
        store.record_feedback(con, USERS["riley"], fid, "reject")
    store.record_feedback(con, USERS["alex"], fid, "reject")
    assert seen(con, "alex") == set()


def test_answers_keep_only_citations_the_model_was_given(con, monkeypatch):
    fid = fact(con, src(con, "firm"), "month-end close went from nine days to five")
    hidden = fact(con, src(con, "partners"), "partners-only close detail")
    monkeypatch.setattr(answer.llm, "chat_json", lambda *a, **k: {
        "answerable": True, "answer": f"Close dropped to five days [F{fid}] [F{hidden}] [F999].", "citations": [fid]})
    out = answer.ask(con, USERS["riley"], "how fast is month-end close")
    assert out["citations"] == [fid]
    assert out["invalid_citations"] == [hidden, 999]  # shown to the user, never silently kept
