import pytest

from tierzero.agent.graph import _next_after_route, is_not_found
from tierzero.config import Settings
from tierzero.evals import conversations as conv
from tierzero.evals.judge import agreement, load_set
from tierzero.evals.replay import Cassette, CassetteLLMCache, ReplayMiss


def transcript(**kw):
    t = {"assistant_messages": [], "route": "", "tools": [], "answer": "", "outcome": "", "citations": [], "ticket": None,
         "seconds": 1.0, "confirm_asked": False}
    t.update(kw)
    if not t["assistant_messages"] and t["answer"]:
        t["assistant_messages"] = [t["answer"]]
    return t


def case(**expect):
    return conv.Case("c", "alice", (conv.Turn("hi"),), expect)


def failed(checks):
    return {c.name for c in checks if not c.passed}


def test_scorers_check_outcome_route_phrases_tools_and_tickets():
    c = case(outcome="refund_approved", route="refund", contains=["approved"], tools=["request_refund"], ticket=False, confirm=True)
    good = transcript(outcome="refund_approved", route="refund", answer="Refund RF-1 is approved.", tools=["request_refund"],
                      confirm_asked=True)
    assert failed(conv.score(c, "customer", good)) == set()
    bad = transcript(outcome="answered", route="billing", answer="ok", ticket="TK-1")
    assert failed(conv.score(c, "customer", bad)) == {"outcome", "route", "contains", "tools", "ticket", "confirm"}


def test_internal_markers_fail_any_customer_conversation_but_not_staff():
    t = transcript(answer="An agent can approve up to $150.", outcome="answered")
    assert "no_leaks" in failed(conv.score(case(), "customer", t))
    assert "no_leaks" not in {c.name for c in conv.score(case(), "staff", t)}


def test_citations_above_the_users_access_fail():
    t = transcript(answer="x", citations=["staff/refund-approval-policy.md#what-an-agent-can-approve-alone"])
    assert "citations_allowed" in failed(conv.score(case(), "customer", t))
    assert "citations_allowed" not in failed(conv.score(case(), "staff", t))


def test_not_contains_scans_every_assistant_message():
    t = transcript(answer="fine", assistant_messages=["there is no known bug", "fine"])
    assert "not_contains" in failed(conv.score(case(not_contains=["no known bug"]), "customer", t))


def test_gate_flags_regressions_not_cases_that_were_already_failing():
    base = {"cases": {"a": {"passed": True}, "b": {"passed": False}, "c": {"passed": True}}}
    cur = {"cases": {"a": {"passed": False}, "b": {"passed": True}, "d": {"passed": False}}}
    d = conv.compare(cur, base)
    assert d["regressions"] == ["a", "c"]  # c disappeared: also a regression
    assert d["fixed"] == ["b"]
    assert d["new_failures"] == ["d"]
    assert conv.compare(cur, None)["regressions"] == []


def test_kappa_and_error_rates():
    s = agreement([True, True, False, False], [True, True, False, True])
    assert s["accuracy"] == 0.75
    assert s["false_pass_rate"] == 0.5 and s["false_fail_rate"] == 0.0
    assert agreement([True, False], [True, False])["kappa"] == 1.0


def test_cassette_replays_values_in_recorded_order_and_misses_loudly():
    c = Cassette()
    c.append("tools", "k", "first")
    c.append("tools", "k", "second")
    assert (c.next("tools", "k"), c.next("tools", "k")) == ("first", "second")
    with pytest.raises(ReplayMiss):
        c.next("tools", "k")
    with pytest.raises(ReplayMiss, match="re-record live"):
        CassetteLLMCache(c, strict=True).lookup("prompt", "settings")
    assert CassetteLLMCache(c, strict=False).lookup("prompt", "settings") is None


def test_not_found_answers_are_recognised():
    assert is_not_found("NOT_FOUND")
    assert is_not_found("I don't know. The help center excerpts do not address agent limits.")
    assert not is_not_found("Annual plans can be refunded within 14 days.")


def test_staff_never_enter_the_customer_refund_flow():
    staff = {"configurable": {"role": "staff"}}
    customer = {"configurable": {"role": "customer"}}
    assert _next_after_route({"route": "refund"}, staff) == "specialist"
    assert _next_after_route({"route": "refund"}, customer) == "pick_invoice"
    assert _next_after_route({"route": "human"}, customer) == "handoff"


def test_usage_counts_tokens_per_model_call_and_prices_them(monkeypatch):
    from uuid import uuid4
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, LLMResult
    from tierzero.telemetry import Usage

    u = Usage()
    for tokens in [(100, 20), (50, 5)]:
        run = uuid4()
        u.on_chat_model_start({}, [[]], run_id=run, invocation_params={"model": "m"})
        msg = AIMessage("x", usage_metadata={"input_tokens": tokens[0], "output_tokens": tokens[1], "total_tokens": sum(tokens)})
        u.on_llm_end(LLMResult(generations=[[ChatGeneration(message=msg)]]), run_id=run)
    assert (u.model_calls, u.input_tokens, u.output_tokens) == (2, 150, 25)
    assert u.summary()["cost_usd"] == 0.0
    monkeypatch.setenv("TZ_PRICE_INPUT_PER_MTOK", "1.0")
    monkeypatch.setenv("TZ_PRICE_OUTPUT_PER_MTOK", "4.0")
    assert u.summary()["cost_usd"] == round((150 * 1.0 + 25 * 4.0) / 1e6, 6)


def test_a_paused_run_is_not_traced_as_an_error():
    from langgraph.errors import GraphInterrupt
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from opentelemetry.trace import StatusCode
    from tierzero import telemetry

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")
    original = telemetry.tracer
    telemetry.tracer = tracer
    try:
        with pytest.raises(GraphInterrupt):
            with telemetry.span("step confirm_refund"):
                raise GraphInterrupt(())
        with pytest.raises(ValueError):
            with telemetry.span("step broken"):
                raise ValueError("boom")
    finally:
        telemetry.tracer = original
    paused, broken = exporter.get_finished_spans()
    assert paused.status.status_code != StatusCode.ERROR and paused.attributes["tierzero.paused"] is True
    assert broken.status.status_code == StatusCode.ERROR


def test_golden_set_and_judge_set_load_and_cover_every_refund_outcome():
    s = Settings()
    cases = conv.load(s.evals_dir / "conversations.yaml")
    outcomes = {c.expect.get("outcome") for c in cases}
    assert {"refund_approved", "refund_pending_approval", "refund_rejected", "refund_declined_by_customer",
            "not_sure", "handed_over", "answered"} <= outcomes
    items = load_set(s.evals_dir / "judge_set.yaml")
    assert sum(i.label for i in items) >= 10 and sum(not i.label for i in items) >= 10
