"""Command line: tierzero ingest | search | rag-eval."""

from __future__ import annotations

import argparse
import logging
import sys

from tierzero.config import Settings
from tierzero.kb.access import ROLES
from tierzero.kb.retrieve import MODES


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tierzero", description="Tier Zero support agent")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="chunk, embed and store the knowledge base")
    ingest.add_argument("--force", action="store_true", help="re-embed even if nothing changed")

    search = sub.add_parser("search", help="search the knowledge base as a given role")
    search.add_argument("question")
    search.add_argument("--as", dest="role", choices=list(ROLES), default="customer")
    search.add_argument("--mode", choices=MODES, default="rerank")
    search.add_argument("-k", type=int, default=5)

    rag_eval = sub.add_parser("rag-eval", help="retrieval metrics per method, and leakage")
    rag_eval.add_argument("-k", type=int, default=5)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    from tierzero.kb.service import open_kb  # deferred: needs Postgres and Ollama
    settings = Settings()
    kb = open_kb(settings)

    if args.command == "ingest":
        print(kb.ingest(force=args.force))
    elif args.command == "search":
        if not 1 <= args.k <= 20:
            parser.error("-k must be between 1 and 20")
        _, hits = kb.search(args.question, args.role, k=args.k, mode=args.mode)
        if not hits:
            print(f"no documents a {args.role} may read match this question")
        for i, h in enumerate(hits, 1):
            score = h.rerank_score if h.rerank_score is not None else h.score
            print(f"{i}. [{h.audience}] {h.id}  (score {score})")
    elif args.command == "rag-eval":
        from tierzero.evals import retrieval
        queries = retrieval.load(settings.evals_dir / "retrieval.yaml")
        report = retrieval.run(kb, queries, k=args.k)
        report.update(model=settings.model, embed_model=settings.embed_model, reranker=settings.reranker)
        md = retrieval.markdown(report, settings.model, settings.embed_model, settings.reranker)
        path = retrieval.save(report, settings.evals_dir, md)
        print(md)
        print(f"saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
