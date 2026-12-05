"""The support workflow as a LangGraph state graph.

    understand ─► route ─┬─► specialist ─► check ─► respond
                         ├─► pick_invoice ─► confirm_refund   (pauses for the customer's yes or no)
                         └─► handoff                           (opens a ticket for a person)

The workflow is fixed in code; the model reasons inside steps (routing, answering, choosing an
invoice, checking grounding). Facts about the customer's account are fetched by code.

Per-request secrets (the caller's token) travel in the run config, never in the saved state.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from tierzero.agent import prompts
from tierzero.agent.tools import fact_tools, for_route, mcp_tools, text_of
from tierzero.telemetry import span, traced_node

ANSWER_THRESHOLD = -6.0  # reranker score below which retrieval alone isn't trusted (from evals/RETRIEVAL.md)
MAX_TOOL_ROUNDS = 3
HISTORY_TURNS = 6
_CITATION = re.compile(r"\[([a-z]+/[a-z0-9\-]+\.md#[a-z0-9\-]+)\]")


class State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    query: str
    excerpts: list[dict]
    top_score: float | None
    route: str
    route_reason: str
    draft: str
    evidence: list[str]
    tools_used: list[str]
    pending_refund: dict | None
    outcome: str
    ticket: str | None
    citations: list[str]


class Route(BaseModel):
    intent: Literal["refund", "billing", "technical", "account", "human"]
    reason: str = Field(description="a few words")


class InvoiceChoice(BaseModel):
    invoice_id: str


class Grounding(BaseModel):
    supported: bool
    answers_question: bool
    unsupported_claims: list[str] = Field(default_factory=list)


def _session(config: RunnableConfig) -> dict:
    c = config.get("configurable", {})
    return {"token": c.get("token"), "role": c.get("role", "anonymous"), "name": c.get("name", "a visitor"),
            "backend_url": c["backend_url"]}


def _history(messages: list[AnyMessage], turns: int = HISTORY_TURNS) -> list[dict]:
    out = []
    for m in messages[-turns:]:
        if isinstance(m, (HumanMessage, AIMessage)) and m.content:
            out.append({"role": "user" if isinstance(m, HumanMessage) else "assistant", "content": str(m.content)})
    return out


def _emit(kind: str, **data) -> None:
    try:
        get_stream_writer()({"type": kind, **data})
    except RuntimeError:
        pass  # not streaming


def citations_in(text: str, allowed: set[str]) -> list[str]:
    """Cited excerpt ids, keeping only ids that were actually retrieved this turn."""
    seen: list[str] = []
    for c in _CITATION.findall(text):
        if c in allowed and c not in seen:
            seen.append(c)
    return seen


_BRACKET_TAG = re.compile(r"\s?\[([^\]\s]+)\]")
# A small model doesn't always use the NOT_FOUND signal; these phrasings mean the same.
_NOT_FOUND = re.compile(r"NOT_FOUND|\bI don'?t know\b|\b(excerpts|help center|account facts)\b[^.]{0,40}\b(do not|don't|doesn't|does not)\b"
                        r"|\bno information\b|\bnot (mentioned|covered|addressed) in\b", re.IGNORECASE)


def is_not_found(draft: str) -> bool:
    return bool(_NOT_FOUND.search(draft))


def strip_unknown_citations(text: str, allowed: set[str]) -> str:
    """Drop any [tag] that is not a retrieved excerpt id, e.g. invented ids or tool names."""
    return _BRACKET_TAG.sub(lambda m: m.group(0) if m.group(1) in allowed else "", text).strip()


async def call_tool(tool, args: dict) -> str:
    """Every backend tool call goes through here: one span each, text out."""
    with span(f"tool {tool.name}", **{"tierzero.tool": tool.name}) as s:
        result = text_of(await tool.ainvoke(args))
        s.set_attribute("tierzero.tool.denied", result.startswith(("no invoice", "this needs", "sign-in is", "not signed in")))
        return result


def _next_after_route(state: State, config: RunnableConfig) -> str:
    if state["route"] == "human":
        return "handoff"
    # Staff ask about refunds; they never request one for themselves.
    if state["route"] == "refund" and config.get("configurable", {}).get("role") != "staff":
        return "pick_invoice"
    return "specialist"


async def backend_tools(session: dict) -> dict:
    """The live backend's MCP tools, authenticated as the caller."""
    return await mcp_tools(session["backend_url"], session["token"])


def build(kb, llm, checkpointer=None, tools_provider=backend_tools):
    """`kb` needs `standalone(question, history)` and `retriever.search(query, role, k, mode)`;
    `tools_provider(session) -> {name: tool}`. Evals swap both for recording or replaying doubles."""
    provide_tools = tools_provider
    router = llm.with_structured_output(Route, method="json_schema")
    grounder = llm.with_structured_output(Grounding, method="json_schema")
    picker = llm.with_structured_output(InvoiceChoice, method="json_schema")

    async def understand(state: State, config: RunnableConfig) -> dict:
        s = _session(config)
        msgs = state["messages"]
        question = str(msgs[-1].content)
        history = _history(msgs[:-1])
        with span("rewrite", **{"tierzero.history_turns": len(history)}):
            query = await asyncio.to_thread(kb.standalone, question, history)
        with span("retrieve", **{"tierzero.role": s["role"], "tierzero.rewritten": query != question}) as sp:
            hits = await asyncio.to_thread(kb.retriever.search, query, s["role"], 4, "rerank")
            sp.set_attribute("tierzero.hits", len(hits))
            if hits and hits[0].rerank_score is not None:
                sp.set_attribute("tierzero.top_score", hits[0].rerank_score)
        excerpts = [{"id": h.id, "text": h.text, "score": h.rerank_score} for h in hits]
        top = hits[0].rerank_score if hits else None
        _emit("retrieved", query=query, rewritten=query != question, hits=[{"id": e["id"], "score": e["score"]} for e in excerpts])
        return {"query": query, "excerpts": excerpts, "top_score": top, "draft": "", "evidence": [], "tools_used": [],
                "pending_refund": None, "outcome": "", "ticket": None, "citations": []}

    async def route(state: State, config: RunnableConfig) -> dict:
        convo = "\n".join(f"{m['role']}: {m['content']}" for m in _history(state["messages"]))
        r: Route = await router.ainvoke([SystemMessage(prompts.ROUTE), HumanMessage(f"Conversation:\n{convo}\n\nIntent of the last user message?")])
        _emit("routed", intent=r.intent, reason=r.reason)
        return {"route": r.intent, "route_reason": r.reason}

    async def specialist(state: State, config: RunnableConfig) -> dict:
        s = _session(config)
        all_tools = await provide_tools(s)
        evidence: list[str] = []
        used: list[str] = []
        facts = []
        for name in fact_tools(state["route"], s["role"]):
            if name in all_tools:
                result = await call_tool(all_tools[name], {})
                _emit("tool", name=name, args={}, result=result[:300])
                used.append(name)
                evidence.append(f"{name}: {result}")
                facts.append(f"{name}: {result}")
        tools = for_route(all_tools, state["route"], s["role"])
        by_name = {t.name: t for t in tools}
        excerpts = "\n\n".join(f"[{e['id']}]\n{e['text']}" for e in state["excerpts"]) or "(none)"
        system = prompts.SPECIALIST.format(area=state["route"], name=s["name"], role=s["role"], excerpts=excerpts,
                                           account="\n".join(facts) or "(not signed in, or not needed)")
        messages: list[AnyMessage] = [SystemMessage(system)]
        for m in _history(state["messages"]):
            messages.append(HumanMessage(m["content"]) if m["role"] == "user" else AIMessage(m["content"]))
        model = llm.bind_tools(tools) if tools else llm
        for _ in range(MAX_TOOL_ROUNDS + 1):
            ai: AIMessage = await model.ainvoke(messages)
            if not ai.tool_calls:
                return {"draft": str(ai.content).strip(), "evidence": evidence, "tools_used": used}
            messages.append(ai)
            for call in ai.tool_calls:
                name, args = call["name"], call.get("args") or {}
                tool = by_name.get(name)
                result = await call_tool(tool, args) if tool else f"unknown tool {name}"
                _emit("tool", name=name, args=args, result=result[:300])
                used.append(name)
                evidence.append(f"{name}({json.dumps(args)}): {result}")
                messages.append(ToolMessage(result, tool_call_id=call["id"]))
        return {"draft": "", "evidence": evidence, "tools_used": used}

    async def pick_invoice(state: State, config: RunnableConfig) -> dict:
        s = _session(config)
        if s["role"] == "staff":
            return {"messages": [AIMessage("Customers request refunds themselves; team leads decide pending ones in the approval queue.")],
                    "outcome": "answered"}
        tools = await provide_tools(s)
        if "list_my_invoices" not in tools:
            return {"messages": [AIMessage("Please sign in so I can find the charge you'd like refunded.")], "outcome": "answered"}
        invoices = json.loads(await call_tool(tools["list_my_invoices"], {}) or "[]")
        _emit("tool", name="list_my_invoices", args={}, result=json.dumps(invoices)[:300])
        if not invoices:
            return {"messages": [AIMessage("There are no paid invoices on your account, so there is nothing to refund.")],
                    "outcome": "answered"}
        reason = str(state["messages"][-1].content)[:200]
        ids = {i["id"] for i in invoices}
        named = [m.upper() for m in re.findall(r"\bINV-\d+\b", reason, re.IGNORECASE)]
        if named:
            # An invoice the customer names is used as named, or refused: never swapped for another one.
            if named[0] not in ids:
                return {"messages": [AIMessage(f"I couldn't find invoice {named[0]} on your account.")], "outcome": "answered"}
            return {"pending_refund": {"invoice_id": named[0], "reason": reason}}
        if len(invoices) == 1:
            return {"pending_refund": {"invoice_id": invoices[0]["id"], "reason": reason}}
        listing = "\n".join(f"{i['id']}: {i['date']}, ${i['amount']}, {i.get('description', '')}" for i in invoices)
        convo = "\n".join(f"{m['role']}: {m['content']}" for m in _history(state["messages"]))
        choice: InvoiceChoice = await picker.ainvoke([SystemMessage(prompts.PICK_INVOICE),
                                                       HumanMessage(f"Invoices:\n{listing}\n\nConversation:\n{convo}")])
        invoice_id = choice.invoice_id if choice.invoice_id in ids else invoices[0]["id"]  # newest first
        return {"pending_refund": {"invoice_id": invoice_id, "reason": reason}}

    async def confirm_refund(state: State, config: RunnableConfig) -> dict:
        s = _session(config)
        args = state["pending_refund"] or {}
        invoice_id = str(args.get("invoice_id", "")).strip()
        tools = await provide_tools(s)
        invoices = json.loads(await call_tool(tools["list_my_invoices"], {}) or "[]")
        invoice = next((i for i in invoices if i.get("id") == invoice_id), None)
        if invoice is None:
            msg = f"I couldn't find invoice {invoice_id or '(none)'} on your account."
            return {"messages": [AIMessage(msg)], "outcome": "answered"}
        amount = f"{float(invoice['amount']):.2f}"
        decision = interrupt({
            "action": "refund",
            "invoice_id": invoice_id,
            "amount": amount,
            "description": invoice.get("description", ""),
            "question": f"Request a refund of ${amount} for {invoice.get('description', '')} ({invoice_id})?",
        })
        if not (isinstance(decision, dict) and decision.get("confirm") is True):
            return {"messages": [AIMessage("Okay, I haven't requested a refund.")], "outcome": "refund_declined_by_customer"}
        raw = await call_tool(tools["request_refund"], {"invoice_id": invoice_id, "reason": str(args.get("reason", ""))[:200]})
        _emit("tool", name="request_refund", args={"invoice_id": invoice_id}, result=raw[:300])
        try:
            r = json.loads(raw)
        except json.JSONDecodeError:
            return {"messages": [AIMessage(f"I couldn't request the refund: {raw}")], "outcome": "refund_error"}
        status, rid = r.get("status"), r.get("id")
        if status == "approved":
            msg = (f"Done: refund {rid} for ${amount} is approved. It goes back to your original payment method, "
                   "usually within 5 to 10 business days.")
        elif status == "pending_approval":
            note = r.get("note") or "a team lead needs to approve it"
            msg = f"I've submitted refund request {rid} for ${amount}. {note[0].upper()}{note[1:]}. You'll get an email when they decide."
        else:
            msg = f"I can't refund this charge: {r.get('note') or 'the billing policy does not allow it'}."
        return {"messages": [AIMessage(msg)], "outcome": f"refund_{status}"}

    async def check(state: State, config: RunnableConfig) -> dict:
        draft = state.get("draft", "")
        allowed = {e["id"] for e in state["excerpts"]}
        confident_retrieval = state.get("top_score") is not None and state["top_score"] >= ANSWER_THRESHOLD
        if not draft or (not confident_retrieval and not state.get("evidence")):
            _emit("checked", supported=False, why="no reliable evidence")
            return {"outcome": "not_sure"}
        if is_not_found(draft):
            _emit("checked", supported=False, why="the model found no answer in its evidence")
            return {"outcome": "not_sure"}
        if not confident_retrieval and citations_in(draft, allowed):
            # The help center had nothing that clearly answers this, yet the draft leans on it.
            _emit("checked", supported=False, why=f"cites help center excerpts, but the best one scored {state['top_score']}")
            return {"outcome": "not_sure"}
        evidence = [e["text"] for e in state["excerpts"]] + state.get("evidence", [])
        question = state.get("query") or str(state["messages"][-1].content)
        g: Grounding = await grounder.ainvoke([SystemMessage(prompts.GROUNDING), HumanMessage(
            "EVIDENCE:\n" + "\n---\n".join(evidence) + f"\n\nQUESTION:\n{question}\n\nANSWER:\n{draft}")])
        _emit("checked", supported=g.supported and g.answers_question, answers_question=g.answers_question,
              unsupported=g.unsupported_claims)
        if not (g.supported and g.answers_question):
            return {"outcome": "not_sure"}
        return {"outcome": "answered", "draft": strip_unknown_citations(draft, allowed), "citations": citations_in(draft, allowed)}

    async def respond(state: State) -> dict:
        text = state["draft"] if state.get("outcome") == "answered" else prompts.NOT_SURE
        return {"messages": [AIMessage(text)]}

    async def handoff(state: State, config: RunnableConfig) -> dict:
        s = _session(config)
        tools = await provide_tools(s)
        if "create_support_ticket" not in tools:
            msg = "I'll need a person to help with this. Please sign in or email support, and our team will pick it up."
            return {"messages": [AIMessage(msg)], "outcome": "handed_over"}
        recent = [m["content"] for m in _history(state["messages"]) if m["role"] == "user"][-3:]
        summary = "Customer messages:\n- " + "\n- ".join(recent) + f"\n\nRouted to a person because: {state.get('route_reason', '')}"
        sensitive = re.search(r"\b(legal|court|subpoena|breach|hacked|stolen|lost data|data loss)\b", " ".join(recent), re.I)
        raw = await call_tool(tools["create_support_ticket"], {"summary": summary, "category": "other",
                                                               "severity": "urgent" if sensitive else "normal"})
        ticket = json.loads(raw).get("id") if raw.startswith("{") else None
        _emit("tool", name="create_support_ticket", result=raw[:300])
        msg = (f"I've passed this to our support team as ticket {ticket}. A person will reply by email."
               if ticket else f"I tried to open a ticket but it failed: {raw}")
        return {"messages": [AIMessage(msg)], "outcome": "handed_over", "ticket": ticket}

    g = StateGraph(State)
    for name, fn in [("understand", understand), ("route", route), ("specialist", specialist), ("pick_invoice", pick_invoice),
                     ("confirm_refund", confirm_refund), ("check", check), ("respond", respond), ("handoff", handoff)]:
        g.add_node(name, traced_node(name)(fn))
    g.add_edge(START, "understand")
    g.add_edge("understand", "route")
    g.add_conditional_edges("route", _next_after_route, ["handoff", "pick_invoice", "specialist"])
    g.add_edge("specialist", "check")
    g.add_conditional_edges("pick_invoice", lambda s: "confirm_refund" if s.get("pending_refund") else END,
                            ["confirm_refund", END])
    g.add_edge("check", "respond")
    for end in ("respond", "confirm_refund", "handoff"):
        g.add_edge(end, END)
    return g.compile(checkpointer=checkpointer)
