"""Permission-aware retrieval: vector, keyword, hybrid (weighted RRF), optional cross-encoder rerank.

The caller's role is turned into a list of allowed audiences, which is applied **inside the SQL
query**: documents the caller may not read are never fetched, ranked or shown to a model. Results
are checked again after the query as a second line of defence.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from typing import Callable

from tierzero.kb.access import audiences_for

log = logging.getLogger(__name__)

RRF_K = 60
MODES = ("vector", "keyword", "hybrid", "rerank")
_STOPWORDS = frozenset(
    "the and for with that this are was but from what when how does have has into all our you your not can "
    "will would could should about which there their they them then than its it's after before any some my me "
    "i do is be an a to of in on at or if by as so we us".split())


@dataclass(frozen=True)
class Hit:
    id: str
    source: str
    title: str
    heading: str
    audience: str
    text: str
    score: float
    vector_rank: int | None = None
    keyword_rank: int | None = None
    rerank_score: float | None = None


def tsquery(text: str) -> str:
    """OR of the meaningful words, restricted to [a-z0-9] so input can never form tsquery syntax."""
    words: list[str] = []
    for w in re.split(r"[^a-z0-9]+", text.lower()):
        if len(w) >= 3 and w not in _STOPWORDS and w not in words:
            words.append(w)
    return " | ".join(words[:40])


def fuse(vector_hits: list[Hit], keyword_hits: list[Hit], k: int, keyword_weight: float) -> list[Hit]:
    """Weighted reciprocal rank fusion: score = 1/(60 + vector rank) + w/(60 + keyword rank)."""
    by_id: dict[str, Hit] = {}
    scores: dict[str, float] = {}
    for rank, h in enumerate(vector_hits, 1):
        by_id.setdefault(h.id, h)
        scores[h.id] = scores.get(h.id, 0.0) + 1.0 / (RRF_K + rank)
    for rank, h in enumerate(keyword_hits, 1):
        by_id.setdefault(h.id, h)
        scores[h.id] = scores.get(h.id, 0.0) + keyword_weight / (RRF_K + rank)
    v_rank = {h.id: r for r, h in enumerate(vector_hits, 1)}
    k_rank = {h.id: r for r, h in enumerate(keyword_hits, 1)}
    ranked = sorted(scores, key=lambda i: scores[i], reverse=True)[:k]
    return [replace(by_id[i], score=round(scores[i], 5), vector_rank=v_rank.get(i), keyword_rank=k_rank.get(i)) for i in ranked]


def allowed_only(hits: list[Hit], audiences: tuple[str, ...]) -> list[Hit]:
    """Second line of defence after the SQL filter."""
    kept = [h for h in hits if h.audience in audiences]
    if len(kept) != len(hits):
        log.error("dropped %d hits outside the caller's audiences; check the SQL filter", len(hits) - len(kept))
    return kept


class Retriever:
    def __init__(self, conn, embed_query: Callable[[str], object], rerank=None,
                 keyword_weight: float = 0.5, candidates: int = 20):
        self._conn = conn
        self._embed_query = embed_query
        self._rerank = rerank
        self.keyword_weight = keyword_weight
        self.candidates = candidates

    def vector(self, query: str, audiences: tuple[str, ...], k: int) -> list[Hit]:
        vec = self._embed_query(query)
        rows = self._conn.execute(
            "SELECT id, source, title, heading, audience, content, 1 - (embedding <=> %s::vector) AS similarity "
            "FROM kb_chunks WHERE audience = ANY(%s) ORDER BY embedding <=> %s::vector LIMIT %s",
            (vec, list(audiences), vec, k)).fetchall()
        return [Hit(*r[:6], score=round(float(r[6]), 4), vector_rank=i) for i, r in enumerate(rows, 1)]

    def keyword(self, query: str, audiences: tuple[str, ...], k: int) -> list[Hit]:
        q = tsquery(query)
        if not q:
            return []
        rows = self._conn.execute(
            "SELECT id, source, title, heading, audience, content, ts_rank_cd(tsv, to_tsquery('english', %s)) AS rank "
            "FROM kb_chunks WHERE audience = ANY(%s) AND tsv @@ to_tsquery('english', %s) ORDER BY rank DESC LIMIT %s",
            (q, list(audiences), q, k)).fetchall()
        return [Hit(*r[:6], score=round(float(r[6]), 4), keyword_rank=i) for i, r in enumerate(rows, 1)]

    def search(self, query: str, role: str, k: int = 5, mode: str = "rerank") -> list[Hit]:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        audiences = audiences_for(role)
        if mode == "vector":
            hits = self.vector(query, audiences, k)
        elif mode == "keyword":
            hits = self.keyword(query, audiences, k)
        else:
            n = self.candidates if mode == "rerank" else k
            hits = fuse(self.vector(query, audiences, n), self.keyword(query, audiences, n), n, self.keyword_weight)
            if mode == "rerank":
                if self._rerank is None:
                    raise ValueError("mode 'rerank' needs a reranker")
                hits = self._rerank(query, hits)
            hits = hits[:k]
        return allowed_only(hits, audiences)
