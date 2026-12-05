import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from tierzero import api
from tierzero.agent.graph import citations_in, strip_unknown_citations
from tierzero.agent.runtime import Session
from tierzero.agent.tools import fact_tools, for_route, text_of

ALLOWED = {"public/refund-policy.md#annual-plans"}


def test_only_retrieved_excerpts_count_as_citations():
    text = "Refunds within 14 days [public/refund-policy.md#annual-plans] [staff/refund-approval-policy.md#never-refund]."
    assert citations_in(text, ALLOWED) == ["public/refund-policy.md#annual-plans"]


def test_invented_citations_and_tool_names_are_stripped():
    text = "You're on Business [get_my_subscription]. Refunds within 14 days [public/refund-policy.md#annual-plans] [made/up.md#x]."
    assert strip_unknown_citations(text, ALLOWED) == \
        "You're on Business. Refunds within 14 days [public/refund-policy.md#annual-plans]."


class FakeTool:
    def __init__(self, name):
        self.name = name


ALL = {n: FakeTool(n) for n in ["get_my_account", "list_my_invoices", "request_refund", "staff_lookup_customer",
                                "staff_list_pending_refunds", "create_support_ticket"]}


def test_model_only_gets_staff_lookups_customers_get_facts_fetched_by_code():
    assert for_route(ALL, "billing", "customer") == []
    assert {t.name for t in for_route(ALL, "billing", "staff")} == {"staff_lookup_customer", "staff_list_pending_refunds"}
    assert fact_tools("billing", "customer") == ("get_my_subscription", "list_my_invoices", "list_my_refunds")
    assert fact_tools("billing", "staff") == ()
    assert fact_tools("technical", "business") == ()
    assert fact_tools("billing", "anonymous") == ()


def test_mcp_content_blocks_are_joined():
    assert text_of([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]) == "a\nb"
    assert text_of("plain") == "plain"


def test_rate_limiter_blocks_after_the_limit():
    limiter = api.RateLimiter(per_minute=2)
    limiter.check("alice")
    limiter.check("alice")
    with pytest.raises(HTTPException) as e:
        limiter.check("alice")
    assert e.value.status_code == 429
    limiter.check("bob")


class FakeRequest:
    class client:
        host = "127.0.0.1"


def test_conversations_are_scoped_to_the_caller():
    alice = Session(role="customer", name="Alice", email="alice@example.com", token="t")
    bob = Session(role="customer", name="Bob", email="bob@example.com", token="t2")
    tid = "a" * 32
    assert api.scoped(alice, FakeRequest, tid) != api.scoped(bob, FakeRequest, tid)
    assert api.scoped(Session(), FakeRequest, tid).startswith("anon:")


def test_identity_needs_a_bearer_token_shape():
    with pytest.raises(HTTPException) as e:
        api.Identity().session("Basic abc")
    assert e.value.status_code == 401
    assert api.Identity().session(None).role == "anonymous"


def test_staff_endpoints_validate_before_forwarding_and_need_a_sign_in():
    client = TestClient(api.create_app())
    assert client.post("/api/staff/refunds/RF-501/delete").status_code == 400
    assert client.post("/api/staff/refunds/..%2Fadmin/approve").status_code in (400, 404, 405)  # never forwarded
    assert client.post("/api/staff/refunds/RF-501/approve").status_code == 401  # anonymous: no token to forward
    assert client.get("/api/staff/audit").status_code == 401


def test_evals_endpoint_serves_the_saved_results():
    data = TestClient(api.create_app()).get("/api/evals").json()
    assert data["conversations"]["summary"]["cases"] >= 26
    assert {j["model"] for j in data["judges"]} >= {"qwen3:4b-instruct"}
    assert data["retrieval"]["queries"] == 39


def test_api_validates_input_before_doing_any_work():
    client = TestClient(api.create_app())  # no lifespan: nothing below may touch the agent
    assert client.post("/api/login", json={"user": "../admin"}).status_code == 422
    assert client.post("/api/chat", json={"message": ""}).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 2001}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "thread_id": "../../etc"}).status_code == 400
    assert client.get("/api/chat/not-a-thread").status_code == 400
