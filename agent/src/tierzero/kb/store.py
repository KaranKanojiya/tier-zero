"""Postgres storage for chunks: pgvector embeddings plus a generated full-text column."""

from __future__ import annotations

import hashlib
import logging
import time

import psycopg
from pgvector.psycopg import register_vector

from tierzero.kb.docs import Chunk

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_chunks (
    id        text PRIMARY KEY,
    source    text NOT NULL,
    title     text NOT NULL,
    heading   text NOT NULL,
    audience  text NOT NULL,
    area      text NOT NULL,
    content   text NOT NULL,
    embedding vector({dims}) NOT NULL,
    tsv       tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);
CREATE INDEX IF NOT EXISTS kb_chunks_embedding ON kb_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS kb_chunks_tsv ON kb_chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS kb_chunks_audience ON kb_chunks (audience);
CREATE TABLE IF NOT EXISTS kb_meta (key text PRIMARY KEY, value text NOT NULL);
"""


def connect(db_url: str) -> psycopg.Connection:
    conn = psycopg.connect(db_url, autocommit=True)
    register_vector(conn)
    # With a WHERE filter, a plain HNSW scan can return fewer than k rows (it filters after
    # the approximate search). Iterative scans keep searching until k allowed rows are found.
    try:
        conn.execute("SET hnsw.iterative_scan = relaxed_order")
    except psycopg.Error:
        log.warning("pgvector < 0.8: filtered vector search may return fewer results than asked for")
    return conn


def corpus_hash(chunks: list[Chunk], embed_model: str) -> str:
    sha = hashlib.sha256(embed_model.encode())
    for c in chunks:
        for part in (c.id, c.audience, c.area, c.text):
            sha.update(part.encode())
            sha.update(b"\0")
    return sha.hexdigest()


def ingest(conn: psycopg.Connection, chunks: list[Chunk], embed, embed_model: str, dims: int, force: bool = False) -> str:
    """Embed and store the chunks, unless the stored corpus already matches. `embed(texts) -> vectors`."""
    conn.execute(SCHEMA.format(dims=dims))
    digest = corpus_hash(chunks, embed_model)
    row = conn.execute("SELECT value FROM kb_meta WHERE key = 'corpus_hash'").fetchone()
    if not force and row and row[0] == digest:
        return f"{len(chunks)} chunks, up to date"
    start = time.monotonic()
    vectors = embed([c.text for c in chunks])
    with conn.transaction():
        conn.execute("DELETE FROM kb_chunks")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO kb_chunks (id, source, title, heading, audience, area, content, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(c.id, c.source, c.title, c.heading, c.audience, c.area, c.text, v) for c, v in zip(chunks, vectors)],
            )
        conn.execute(
            "INSERT INTO kb_meta (key, value) VALUES ('corpus_hash', %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", (digest,))
    sources = len({c.source for c in chunks})
    return f"{len(chunks)} chunks from {sources} documents embedded in {time.monotonic() - start:.1f} s"
