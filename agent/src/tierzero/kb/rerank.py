"""Cross-encoder reranking with fastembed (ONNX, runs on CPU, no PyTorch).

A bi-encoder (the embedding model) encodes query and document separately, which is fast but
coarse. A cross-encoder reads the query and one candidate together and scores how well that
candidate answers the query: slower, so it only reorders the top candidates from hybrid search.
"""

from __future__ import annotations

from dataclasses import replace

from tierzero.kb.retrieve import Hit


class Reranker:
    def __init__(self, model: str):
        self.model = model
        self._encoder = None

    def _load(self):
        if self._encoder is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder  # slow import, first use only
            self._encoder = TextCrossEncoder(self.model)
        return self._encoder

    def __call__(self, query: str, hits: list[Hit]) -> list[Hit]:
        if not hits:
            return []
        scores = list(self._load().rerank(query, [h.text for h in hits]))
        rescored = [replace(h, rerank_score=round(float(s), 3)) for h, s in zip(hits, scores)]
        return sorted(rescored, key=lambda h: h.rerank_score, reverse=True)
