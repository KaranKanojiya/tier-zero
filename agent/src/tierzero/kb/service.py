"""Wires the knowledge base together from settings."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tierzero.config import Settings
from tierzero.kb import docs, store
from tierzero.kb.rerank import Reranker
from tierzero.kb.retrieve import Hit, Retriever
from tierzero.kb.rewrite import rewrite
from tierzero.ollama import Ollama


@dataclass
class KnowledgeBase:
    settings: Settings
    ollama: Ollama
    conn: object
    retriever: Retriever

    def ingest(self, force: bool = False) -> str:
        chunks = docs.load(self.settings.knowledge_dir)
        return store.ingest(self.conn, chunks, self.embed_documents, self.settings.embed_model,
                            self.settings.embed_dimensions, force)

    def standalone(self, question: str, history: list[dict]) -> str:
        return rewrite(question, history, lambda messages: self.ollama.chat(self.settings.model, messages))

    def search(self, question: str, role: str, history: list[dict] | None = None, k: int = 5,
               mode: str = "rerank") -> tuple[str, list[Hit]]:
        """Returns the query actually searched (rewritten if there was history) and the hits."""
        query = self.standalone(question, history or [])
        return query, self.retriever.search(query, role, k, mode)

    def embed_documents(self, texts: list[str]) -> list[np.ndarray]:
        out: list[np.ndarray] = []
        for i in range(0, len(texts), 32):
            batch = self.ollama.embed(texts[i:i + 32], self.settings.embed_model, "search_document")
            out += [np.asarray(v, dtype=np.float32) for v in batch]
        return out


def open_kb(settings: Settings | None = None, keyword_weight: float = 0.5) -> KnowledgeBase:
    settings = settings or Settings()
    ollama = Ollama(settings.ollama_url)

    def embed_query(text: str) -> np.ndarray:
        return np.asarray(ollama.embed([text], settings.embed_model, "search_query")[0], dtype=np.float32)

    conn = store.connect(settings.db_url)
    retriever = Retriever(conn, embed_query, Reranker(settings.reranker), keyword_weight=keyword_weight)
    return KnowledgeBase(settings, ollama, conn, retriever)
