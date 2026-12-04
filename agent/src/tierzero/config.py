"""Settings from environment variables, with defaults for a local Mac."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[3]


def _ollama_url() -> str:
    raw = os.environ.get("OLLAMA_HOST", "http://localhost:11434").strip()
    url = raw if raw.startswith(("http://", "https://")) else f"http://{raw}"
    parsed = urlparse(url)
    # Prompts and documents go to this server: plain HTTP is allowed only on this machine.
    if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError(f"OLLAMA_HOST {raw!r} uses plain HTTP to another machine; use HTTPS")
    return url.rstrip("/")


def _db_url() -> str:
    if url := os.environ.get("TZ_DB_URL"):
        return url
    password = os.environ.get("TZ_DB_PASSWORD", "tierzero")  # local throwaway database from infra/docker-compose.yml
    return f"postgresql://tierzero:{password}@localhost:5434/tierzero"


@dataclass(frozen=True)
class Settings:
    db_url: str = field(default_factory=_db_url)
    ollama_url: str = field(default_factory=_ollama_url)
    model: str = field(default_factory=lambda: os.environ.get("TZ_MODEL", "qwen3:4b-instruct"))
    embed_model: str = field(default_factory=lambda: os.environ.get("TZ_EMBED_MODEL", "nomic-embed-text"))
    reranker: str = field(default_factory=lambda: os.environ.get("TZ_RERANKER", "Xenova/ms-marco-MiniLM-L-6-v2"))
    knowledge_dir: Path = REPO_ROOT / "knowledge"
    evals_dir: Path = REPO_ROOT / "evals"
    embed_dimensions: int = 768
