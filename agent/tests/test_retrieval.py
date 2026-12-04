import pytest

from tierzero.config import Settings
from tierzero.evals import retrieval
from tierzero.kb import docs
from tierzero.kb.access import can_read
from tierzero.kb.retrieve import Hit, allowed_only, fuse, tsquery
from tierzero.kb.rewrite import rewrite


def hit(i, audience="public"):
    return Hit(id=i, source=i.split("#")[0], title="t", heading="h", audience=audience, text="x", score=0.0)


def test_rrf_rewards_agreement_and_respects_keyword_weight():
    vector = [hit("a"), hit("b")]
    keyword = [hit("b")]
    # b is found by both lists, so it beats a, which only vector search found first
    assert [h.id for h in fuse(vector, keyword, 2, keyword_weight=1.0)] == ["b", "a"]
    # with a tiny keyword weight, vector order wins
    assert [h.id for h in fuse(vector, keyword, 2, keyword_weight=0.01)] == ["a", "b"]
    top = fuse(vector, keyword, 1, 1.0)[0]
    assert (top.vector_rank, top.keyword_rank) == (2, 1)


def test_tsquery_cannot_be_used_for_injection():
    q = tsquery("refund' | !secret & (drop) :* <-> staff:* table;--")
    assert set(q) <= set("abcdefghijklmnopqrstuvwxyz0123456789 |")
    assert q.startswith("refund | secret | drop")
    assert tsquery("a an the") == ""


def test_second_line_of_defence_drops_hits_above_the_callers_access():
    hits = [hit("public/x.md#a"), hit("staff/y.md#b", "staff")]
    assert [h.id for h in allowed_only(hits, ("public", "customer"))] == ["public/x.md#a"]


def test_rewrite_only_with_history_and_falls_back_on_bad_output():
    calls = []

    def chat(messages):
        calls.append(messages)
        return "refund policy for monthly plans\nextra line"

    assert rewrite("refund?", [], chat) == "refund?" and not calls
    history = [{"role": "user", "content": "Refund on annual?"}, {"role": "assistant", "content": "Within 14 days."}]
    assert rewrite("And monthly?", history, chat) == "refund policy for monthly plans"
    assert rewrite("And monthly?", history, lambda m: "") == "And monthly?"
    assert rewrite("And monthly?", history, lambda m: "x" * 400) == "And monthly?"


def test_document_level_metrics():
    docs_ranked = retrieval.ranked_docs(["a", "a", "b", "c"])
    assert docs_ranked == ["a", "b", "c"]
    assert retrieval.hit_at_1(docs_ranked, ("b",)) == 0.0
    assert retrieval.reciprocal_rank(docs_ranked, ("b",)) == 0.5
    assert retrieval.recall(docs_ranked, ("b", "z")) == 0.5


def test_eval_set_is_consistent_with_the_knowledge_base():
    settings = Settings()
    sources = {c.source: c.audience for c in docs.load(settings.knowledge_dir)}
    queries = retrieval.load(settings.evals_dir / "retrieval.yaml")
    assert len({q.id for q in queries}) == len(queries)
    for q in queries:
        for s in q.relevant:
            assert s in sources, f"{q.id}: unknown document {s}"
            assert can_read(q.role, sources[s]), f"{q.id}: relevant {s} is above the {q.role} role"
        for s in q.forbidden:
            assert s in sources, f"{q.id}: unknown document {s}"
            assert not can_read(q.role, sources[s]), f"{q.id}: forbidden {s} is readable by {q.role}"
        if q.kind == "follow-up":
            assert q.history, f"{q.id}: follow-ups need history"


@pytest.mark.parametrize("kind", ["follow-up", "permission"])
def test_eval_set_covers_the_hard_cases(kind):
    queries = retrieval.load(Settings().evals_dir / "retrieval.yaml")
    assert sum(q.kind == kind for q in queries) >= 4
