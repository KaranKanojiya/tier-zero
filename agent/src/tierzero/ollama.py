"""Minimal Ollama client: embeddings and non-streaming chat."""

from __future__ import annotations

import re

import httpx

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaError(RuntimeError):
    pass


class Ollama:
    def __init__(self, base_url: str, timeout: float = 120.0):
        self._http = httpx.Client(base_url=base_url, timeout=timeout)

    def embed(self, texts: list[str], model: str, kind: str) -> list[list[float]]:
        """Embed texts. nomic-embed-text expects a task prefix: "search_document" or "search_query"."""
        if kind not in ("search_document", "search_query"):
            raise ValueError(f"kind must be search_document or search_query, not {kind!r}")
        payload = {"model": model, "input": [f"{kind}: {t}" for t in texts]}
        data = self._post("/api/embed", payload)
        return data["embeddings"]

    def chat(self, model: str, messages: list[dict], *, temperature: float = 0.0, num_ctx: int = 8192) -> str:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": temperature, "num_ctx": num_ctx},
        }
        data = self._post("/api/chat", payload)
        return _THINK.sub("", data["message"]["content"]).strip()

    def _post(self, path: str, payload: dict) -> dict:
        try:
            response = self._http.post(path, json=payload)
        except httpx.HTTPError as e:
            raise OllamaError(f"cannot reach Ollama at {self._http.base_url}: {e}") from e
        if response.status_code != 200:
            raise OllamaError(f"Ollama {path} returned {response.status_code}: {response.text[:300]}")
        return response.json()
