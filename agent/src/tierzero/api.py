"""HTTP API for the agent: sign-in (demo), chat with streamed events, refund confirmation, history.

Identity: the caller sends the backend's access token as `Authorization: Bearer …`. The agent holds
no signing key; it introspects the token at the backend (`/auth/me`) and uses the verified role to
filter documents. Conversations are stored under the caller's subject, so nobody can read or
continue someone else's conversation by guessing its id.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from tierzero.agent.runtime import Agent, Session, backend_url, demo_login, open_agent
from tierzero.config import REPO_ROOT, Settings

_THREAD_ID = re.compile(r"^[a-f0-9]{32}$")
_REFUND_ID = re.compile(r"^RF-\d{1,9}$")
_INTROSPECTION_TTL = 60.0
_RATE_LIMIT = 20  # messages per caller per minute


class LoginRequest(BaseModel):
    user: str = Field(pattern=r"^[a-z]{2,20}$")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None


class ConfirmRequest(BaseModel):
    confirm: bool


class Identity:
    """Verified sessions, cached briefly per token."""

    def __init__(self):
        self._cache: dict[str, tuple[float, Session]] = {}

    def session(self, authorization: str | None) -> Session:
        if not authorization:
            return Session()
        if not authorization.startswith("Bearer "):
            raise HTTPException(401, "Authorization must be 'Bearer <token>'")
        token = authorization[7:].strip()
        hit = self._cache.get(token)
        if hit and time.monotonic() - hit[0] < _INTROSPECTION_TTL:
            return hit[1]
        r = httpx.get(f"{backend_url()}/auth/me", headers={"Authorization": f"Bearer {token}"}, timeout=10)
        if r.status_code != 200:
            raise HTTPException(401, "sign-in is invalid or expired")
        me = r.json()
        s = Session(role=me["role"], name=me["name"], email=me["email"], token=token)
        self._cache[token] = (time.monotonic(), s)
        return s


class RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            raise HTTPException(429, "too many messages; try again in a minute")
        q.append(now)


def owner(session: Session, request: Request) -> str:
    return session.email or f"anon:{request.client.host if request.client else 'unknown'}"


def scoped(session: Session, request: Request, thread_id: str) -> str:
    """The stored conversation key: the caller's identity plus the public thread id."""
    return f"{owner(session, request)}|{thread_id}"


def create_app() -> FastAPI:
    state: dict = {}
    identity = Identity()
    limiter = RateLimiter(_RATE_LIMIT)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with open_agent() as agent:
            state["agent"] = agent
            yield

    app = FastAPI(title="Tier Zero agent", lifespan=lifespan)

    def stream(events, thread_id: str):
        async def gen():
            yield {"event": "thread", "data": json.dumps({"thread_id": thread_id})}
            async for e in events:
                yield {"event": e["type"], "data": json.dumps(e, default=str)}
        return EventSourceResponse(gen())

    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    @app.post("/api/login")
    async def login(req: LoginRequest):
        try:
            s = demo_login(req.user)
        except ValueError:
            raise HTTPException(401, "unknown demo user") from None
        return {"access_token": s.token, "user": {"name": s.name, "email": s.email, "role": s.role}}

    @app.post("/api/chat")
    async def chat(req: ChatRequest, request: Request, authorization: str | None = Header(default=None)):
        session = identity.session(authorization)
        limiter.check(owner(session, request))
        thread_id = req.thread_id or Agent.new_thread()
        if not _THREAD_ID.match(thread_id):
            raise HTTPException(400, "thread_id must be 32 hex characters")
        agent: Agent = state["agent"]
        return stream(agent.send(scoped(session, request, thread_id), req.message, session), thread_id)

    @app.post("/api/chat/{thread_id}/confirm")
    async def confirm(thread_id: str, req: ConfirmRequest, request: Request, authorization: str | None = Header(default=None)):
        if not _THREAD_ID.match(thread_id):
            raise HTTPException(400, "thread_id must be 32 hex characters")
        session = identity.session(authorization)
        agent: Agent = state["agent"]
        key = scoped(session, request, thread_id)
        snapshot = await agent.graph.aget_state({"configurable": {"thread_id": key}})
        if not snapshot.next:
            raise HTTPException(409, "nothing is waiting for confirmation in this conversation")
        return stream(agent.resume(key, req.confirm, session), thread_id)

    # ── staff: forwarded to the backend with the caller's own token (the backend enforces scopes) ──

    def _forward(method: str, path: str, session: Session):
        if not session.token:
            raise HTTPException(401, "sign in first")
        r = httpx.request(method, f"{backend_url()}{path}", headers={"Authorization": f"Bearer {session.token}"}, timeout=10)
        if r.status_code >= 400:
            raise HTTPException(r.status_code, r.json().get("error", r.reason_phrase) if r.content else r.reason_phrase)
        return r.json()

    @app.get("/api/staff/refunds")
    async def staff_refunds(authorization: str | None = Header(default=None)):
        return _forward("GET", "/api/refunds", identity.session(authorization))

    @app.post("/api/staff/refunds/{refund_id}/{decision}")
    async def staff_decide(refund_id: str, decision: str, authorization: str | None = Header(default=None)):
        if not _REFUND_ID.match(refund_id) or decision not in ("approve", "decline"):
            raise HTTPException(400, "expected /api/staff/refunds/RF-<number>/approve or /decline")
        return _forward("POST", f"/api/refunds/{refund_id}/{decision}", identity.session(authorization))

    @app.get("/api/staff/audit")
    async def staff_audit(authorization: str | None = Header(default=None)):
        return _forward("GET", "/api/audit", identity.session(authorization))[-100:]

    # ── eval results and UI config ──

    @app.get("/api/evals")
    async def evals():
        settings = Settings()
        folder = settings.evals_dir

        def latest(pattern: str):
            files = sorted((folder / "results").glob(pattern))
            return json.loads(files[-1].read_text(encoding="utf-8")) if files else None
        baseline = folder / "baseline.json"
        return {
            "conversations": json.loads(baseline.read_text(encoding="utf-8")) if baseline.exists() else None,
            "retrieval": latest("retrieval-*.json"),
            "judges": [json.loads(p.read_text(encoding="utf-8")) for p in sorted((folder / "results").glob("judge-*.json"))],
        }

    @app.get("/api/config")
    async def config():
        return {"trace_url": os.environ.get("TZ_TRACE_UI", "http://localhost:16686") + "/trace/",
                "tracing": bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"))}

    @app.get("/api/chat/{thread_id}")
    async def history(thread_id: str, request: Request, authorization: str | None = Header(default=None)):
        if not _THREAD_ID.match(thread_id):
            raise HTTPException(400, "thread_id must be 32 hex characters")
        session = identity.session(authorization)
        agent: Agent = state["agent"]
        snapshot = await agent.graph.aget_state({"configurable": {"thread_id": scoped(session, request, thread_id)}})
        messages = snapshot.values.get("messages", []) if snapshot.values else []
        if not messages:
            raise HTTPException(404, "no such conversation")
        return {"thread_id": thread_id, "waiting_for_confirmation": bool(snapshot.next),
                "messages": [{"role": "user" if m.type == "human" else "assistant", "text": str(m.content)} for m in messages]}

    # The built web UI (web/dist), if present, is served from the same origin as the API.
    dist = REPO_ROOT / "web" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

    return app


app = create_app()
