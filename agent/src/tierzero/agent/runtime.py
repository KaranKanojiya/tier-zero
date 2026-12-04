"""Runs conversations: sign-in, the graph with Postgres memory, and a stream of events per turn."""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from langchain_core.messages import HumanMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

from tierzero.agent.graph import build
from tierzero.config import Settings
from tierzero.kb.service import open_kb


@dataclass(frozen=True)
class Session:
    """Who is chatting. The token stays in memory for the run; it is never written to the checkpoint store."""
    role: str = "anonymous"
    name: str = "a visitor"
    email: str | None = None
    token: str | None = None


def backend_url() -> str:
    return os.environ.get("TZ_BACKEND_URL", "http://localhost:8091").rstrip("/")


def demo_login(user: str) -> Session:
    if not user or user == "anonymous":
        return Session()
    r = httpx.post(f"{backend_url()}/auth/demo-login", json={"user": user}, timeout=10)
    if r.status_code != 200:
        raise ValueError(f"sign-in failed for {user!r}: {r.status_code} {r.text[:200]}")
    data = r.json()
    u = data["user"]
    return Session(role=u["role"], name=u["name"], email=u["email"], token=data["access_token"])


class Agent:
    def __init__(self, graph):
        self.graph = graph

    @staticmethod
    def new_thread() -> str:
        return uuid.uuid4().hex

    def _config(self, thread_id: str, session: Session) -> dict:
        return {"configurable": {"thread_id": thread_id, "token": session.token, "role": session.role,
                                 "name": session.name, "backend_url": backend_url()}}

    async def send(self, thread_id: str, text: str, session: Session) -> AsyncIterator[dict]:
        async for event in self._run({"messages": [HumanMessage(text)]}, thread_id, session):
            yield event

    async def resume(self, thread_id: str, confirm: bool, session: Session) -> AsyncIterator[dict]:
        async for event in self._run(Command(resume={"confirm": confirm}), thread_id, session):
            yield event

    async def _run(self, payload, thread_id: str, session: Session) -> AsyncIterator[dict]:
        config = self._config(thread_id, session)
        start = time.perf_counter()
        async for mode, chunk in self.graph.astream(payload, config, stream_mode=["custom", "updates"]):
            if mode == "custom":
                yield chunk
            elif "__interrupt__" in chunk:
                yield {**chunk["__interrupt__"][0].value, "type": "confirm"}
                return
            else:
                for node in chunk:
                    yield {"type": "step", "node": node}
        state = (await self.graph.aget_state(config)).values
        last = state["messages"][-1]
        yield {"type": "answer", "text": str(last.content), "outcome": state.get("outcome", ""),
               "citations": state.get("citations", []), "ticket": state.get("ticket"),
               "seconds": round(time.perf_counter() - start, 1)}


@asynccontextmanager
async def open_agent(settings: Settings | None = None):
    settings = settings or Settings()
    kb = open_kb(settings)
    llm = ChatOllama(model=settings.model, base_url=settings.ollama_url, temperature=0, num_ctx=8192, reasoning=False)
    async with AsyncPostgresSaver.from_conn_string(settings.db_url) as saver:
        await saver.setup()
        yield Agent(build(kb, llm, saver))
