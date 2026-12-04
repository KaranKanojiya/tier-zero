"""Record a live conversation once, replay it offline forever.

A live eval run records everything the agent gets from the outside world:

- model calls, through LangChain's LLM cache (key: prompt + model settings + bound tools)
- knowledge base calls: query rewriting and permission-aware search
- backend MCP tool results, with each tool's name, description and argument schema

Replay runs the real graph code against those recordings: no Ollama, Postgres, backend or network.
If a code change alters any prompt, the model-call key no longer matches and replay stops with
ReplayMiss, which means "behaviour may have changed: re-record live". That is the CI contract.
"""

from __future__ import annotations

import hashlib
import json
import warnings
from dataclasses import asdict
from pathlib import Path
from typing import Any

from langchain_core.caches import BaseCache
from langchain_core.load import dumps, loads
from langchain_core.tools import StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool

from tierzero.agent.tools import text_of
from tierzero.kb.retrieve import Hit


class ReplayMiss(RuntimeError):
    """Replay needed something that was not recorded."""


def _key(*parts: Any) -> str:
    return json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)


class Cassette:
    """Everything recorded for one conversation."""

    def __init__(self, data: dict | None = None):
        self.data = data or {"llm": {}, "standalone": {}, "search": {}, "tools": {}, "tool_specs": {}, "session": {}, "live": {}}
        self._cursor: dict[str, int] = {}

    @classmethod
    def load(cls, path: Path) -> "Cassette":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def save(self, path: Path) -> None:
        # Key order is preserved on purpose: recorded tool schemas end up in model-call keys,
        # and a schema with reordered keys is a different key.
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")

    def append(self, section: str, key: str, value: Any) -> None:
        self.data[section].setdefault(key, []).append(value)

    def next(self, section: str, key: str) -> Any:
        """Recorded values for the same key come back in the order they were recorded."""
        values = self.data[section].get(key)
        i = self._cursor.get(section + key, 0)
        if not values or i >= len(values):
            raise ReplayMiss(f"no recorded {section} result for {key[:200]}")
        self._cursor[section + key] = i + 1
        return values[i]


class CassetteLLMCache(BaseCache):
    """LangChain LLM cache backed by a cassette. Strict mode raises on a miss instead of calling the model."""

    def __init__(self, cassette: Cassette, strict: bool):
        self.cassette = cassette
        self.strict = strict

    @staticmethod
    def key(prompt: str, llm_string: str) -> str:
        return hashlib.sha256(f"{prompt}\0{llm_string}".encode()).hexdigest()

    def lookup(self, prompt: str, llm_string: str):
        stored = self.cassette.data["llm"].get(self.key(prompt, llm_string))
        if stored is not None:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # langchain_core.load.loads is marked beta
                return loads(stored)
        if self.strict:
            raise ReplayMiss("no recorded model call for this prompt: a prompt, model setting or tool changed; re-record live")
        return None

    def update(self, prompt: str, llm_string: str, return_val) -> None:
        self.cassette.data["llm"][self.key(prompt, llm_string)] = dumps(return_val)

    def clear(self, **kwargs) -> None:
        self.cassette.data["llm"].clear()


# ── knowledge base ──────────────────────────────────────────────────────────

class _RecordingRetriever:
    def __init__(self, inner, cassette: Cassette):
        self._inner, self._c = inner, cassette

    def search(self, query: str, role: str, k: int = 5, mode: str = "rerank") -> list[Hit]:
        hits = self._inner.search(query, role, k, mode)
        self._c.append("search", _key(query, role, k, mode), [asdict(h) for h in hits])
        return hits


class RecordingKB:
    def __init__(self, kb, cassette: Cassette):
        self._kb, self._c = kb, cassette
        self.retriever = _RecordingRetriever(kb.retriever, cassette)

    def standalone(self, question: str, history: list[dict]) -> str:
        out = self._kb.standalone(question, history)
        self._c.append("standalone", _key(question, history), out)
        return out


class _ReplayRetriever:
    def __init__(self, cassette: Cassette):
        self._c = cassette

    def search(self, query: str, role: str, k: int = 5, mode: str = "rerank") -> list[Hit]:
        return [Hit(**h) for h in self._c.next("search", _key(query, role, k, mode))]


class ReplayKB:
    def __init__(self, cassette: Cassette):
        self._c = cassette
        self.retriever = _ReplayRetriever(cassette)

    def standalone(self, question: str, history: list[dict]) -> str:
        return self._c.next("standalone", _key(question, history))


# ── backend tools ───────────────────────────────────────────────────────────

def recording_tools(inner_provider, cassette: Cassette):
    """Wraps the live tools provider: results recorded as text. The wrapper is built from the
    recorded spec, exactly as replay builds it, so prompts with bound tools match byte for byte."""
    async def provide(session: dict) -> dict:
        tools = await inner_provider(session)
        wrapped = {}
        for name, tool in tools.items():
            spec = convert_to_openai_tool(tool)["function"]
            cassette.data["tool_specs"][name] = spec
            wrapped[name] = _tool_from_spec(name, spec, _recorder(tool, cassette))
        return wrapped
    return provide


def _recorder(tool, cassette: Cassette):
    async def call(**kwargs):
        result = text_of(await tool.ainvoke(kwargs))
        cassette.append("tools", _key(tool.name, kwargs), result)
        return result
    return call


def _tool_from_spec(name: str, spec: dict, coroutine) -> StructuredTool:
    return StructuredTool(name=name, description=spec.get("description", ""),
                          args_schema=spec.get("parameters", {"type": "object", "properties": {}}), coroutine=coroutine)


def replay_tools(cassette: Cassette):
    """Tools rebuilt from their recorded specs (so bound-tool prompts match), returning recorded results."""
    async def provide(session: dict) -> dict:
        if not session.get("token"):
            return {}
        return {name: _tool_from_spec(name, spec, _replayer(name, cassette)) for name, spec in cassette.data["tool_specs"].items()}
    return provide


def _replayer(name: str, cassette: Cassette):
    async def call(**kwargs):
        return cassette.next("tools", _key(name, kwargs))
    return call
