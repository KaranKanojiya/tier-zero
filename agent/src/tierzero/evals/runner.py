"""Live and replay runs of the golden conversations."""

from __future__ import annotations

import httpx
from langchain_core.globals import set_llm_cache
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver

from tierzero.agent.graph import backend_tools, build
from tierzero.agent.runtime import Agent, Session, backend_url, demo_login
from tierzero.config import Settings
from tierzero.evals import conversations
from tierzero.evals.judge import make_judge
from tierzero.evals.replay import (Cassette, CassetteLLMCache, RecordingKB, ReplayKB, ReplayMiss, recording_tools,
                                   replay_tools)


def chat_model(settings: Settings) -> ChatOllama:
    return ChatOllama(model=settings.model, base_url=settings.ollama_url, temperature=0, num_ctx=8192, reasoning=False)


async def live(settings: Settings, cases: list[conversations.Case]) -> list[conversations.Result]:
    """Runs against the real model, knowledge base and backend, recording a cassette per conversation."""
    from tierzero.kb.service import open_kb  # needs Postgres
    kb = open_kb(settings)
    llm = chat_model(settings)
    lead = demo_login("tina")
    folder = settings.evals_dir / "cassettes"

    async def prepare(case):
        r = httpx.post(f"{backend_url()}/api/demo/reset", headers={"Authorization": f"Bearer {lead.token}"}, timeout=10)
        r.raise_for_status()
        cassette = Cassette()
        set_llm_cache(CassetteLLMCache(cassette, strict=False))
        session = demo_login(case.user)
        cassette.data["session"] = {"role": session.role, "name": session.name, "email": session.email, "signed_in": bool(session.token)}
        graph = build(RecordingKB(kb, cassette), llm, InMemorySaver(), recording_tools(backend_tools, cassette))

        def finish(transcript):
            cassette.data["live"] = {"seconds": transcript["seconds"] if transcript else None}
            cassette.save(folder / f"{case.id}.json")
        return Agent(graph), session, finish

    try:
        return await conversations.run_all(cases, prepare, make_judge(llm))
    finally:
        set_llm_cache(None)


async def replay(settings: Settings, cases: list[conversations.Case]) -> list[conversations.Result]:
    """Runs the real graph code against the recordings: no model, database, backend or network."""
    llm = chat_model(settings)  # never called: the strict cache answers every model call or raises
    folder = settings.evals_dir / "cassettes"

    async def prepare(case):
        path = folder / f"{case.id}.json"
        if not path.exists():
            raise ReplayMiss(f"no recording for {case.id}; run `make eval` live")
        cassette = Cassette.load(path)
        set_llm_cache(CassetteLLMCache(cassette, strict=True))
        s = cassette.data["session"]
        session = Session(role=s["role"], name=s["name"], email=s["email"], token="replay" if s["signed_in"] else None)
        graph = build(ReplayKB(cassette), llm, InMemorySaver(), replay_tools(cassette))
        return Agent(graph), session, lambda t: None

    try:
        return await conversations.run_all(cases, prepare, make_judge(llm))
    finally:
        set_llm_cache(None)
