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

    ev = sub.add_parser("eval", help="golden conversations: live (records) or --replay (offline, for CI)")
    ev.add_argument("--replay", action="store_true", help="replay the recordings; no model, database or backend")
    ev.add_argument("--accept", action="store_true", help="save this run as the baseline the CI gate compares against")
    ev.add_argument("--only", help="run cases whose id is or starts with this, e.g. attack-")

    je = sub.add_parser("judge-eval", help="measure the LLM judge on labelled correct and wrong answers")
    je.add_argument("--model", help="judge model to measure (default: TZ_MODEL); results for other models go to evals/results/")

    chat = sub.add_parser("chat", help="talk to the agent in the terminal")
    chat.add_argument("--as", dest="user", default="anonymous",
                      help="demo user: alice, bob, carol, dave, erin, frank (customers), sam, tina (staff), or anonymous")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    if args.command == "chat":
        import asyncio
        return asyncio.run(_chat(args.user))
    if args.command == "eval":
        import asyncio
        return asyncio.run(_eval(args.replay, args.accept, args.only))
    if args.command == "judge-eval":
        import asyncio
        return asyncio.run(_judge_eval(args.model))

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


async def _eval(replay: bool, accept: bool, only: str | None) -> int:
    import json
    from tierzero.evals import conversations, runner
    settings = Settings()
    cases = conversations.load(settings.evals_dir / "conversations.yaml")
    if only:
        cases = [c for c in cases if c.id == only or c.id.startswith(only)]
        if not cases:
            print(f"no case {only!r}")
            return 2
    results = await (runner.replay(settings, cases) if replay else runner.live(settings, cases))
    report = conversations.to_json(results, "replay" if replay else "live", settings.model)
    baseline_path = settings.evals_dir / "baseline.json"
    baseline = json.loads(baseline_path.read_text()) if baseline_path.exists() else None
    diff = conversations.compare(report, baseline) if not only else None
    md = conversations.markdown(report, diff)
    print(md)
    if replay:
        out = settings.evals_dir / "out"
        out.mkdir(exist_ok=True)
        (out / "replay.md").write_text(md, encoding="utf-8")
    elif not only:
        (settings.evals_dir / "RESULTS.md").write_text(md, encoding="utf-8")
        print(f"saved {conversations.save(report, settings.evals_dir, md, 'conversations')}")
    if accept:
        baseline_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"baseline saved: {report['summary']['passed']} of {report['summary']['cases']} passing")
        return 0
    if diff and (diff["regressions"] or report["summary"]["errors"]):
        print(f"GATE FAILED: regressions {diff['regressions']}, errors {report['summary']['errors']}")
        return 1
    return 0


async def _judge_eval(model: str | None) -> int:
    import dataclasses
    import json
    from tierzero.evals import judge, runner
    settings = Settings()
    judged = dataclasses.replace(settings, model=model) if model else settings
    items = judge.load_set(settings.evals_dir / "judge_set.yaml")
    report = await judge.calibrate(runner.chat_model(judged), items)
    md = judge.markdown(report, judged.model)
    if judged.model == settings.model:
        (settings.evals_dir / "JUDGE.md").write_text(md, encoding="utf-8")
    report["model"] = judged.model
    out = settings.evals_dir / "results" / f"judge-{judged.model.replace(':', '-').replace('/', '-')}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(md)
    return 0


def _show(event: dict) -> None:
    kind = event["type"]
    if kind == "retrieved":
        top = event["hits"][0] if event["hits"] else None
        rewritten = f"  (rewritten: {event['query']})" if event["rewritten"] else ""
        print(f"  · searched{rewritten}; best: {top['id']} ({top['score']})" if top else "  · searched; nothing readable matched")
    elif kind == "routed":
        print(f"  · route: {event['intent']} ({event['reason']})")
    elif kind == "tool":
        print(f"  · tool {event['name']} {event.get('args', '')}")
    elif kind == "checked":
        print(f"  · grounded: {'yes' if event['supported'] else 'no'}")


async def _chat(user: str) -> int:
    from tierzero.agent.runtime import Agent, demo_login, open_agent
    session = demo_login(user)
    print(f"Signed in as {session.name} ({session.role}). Type your question; 'exit' to quit.\n")
    async with open_agent() as agent:
        thread = Agent.new_thread()
        while True:
            try:
                text = input("you> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if text.lower() in ("exit", "quit"):
                return 0
            if not text:
                continue
            stream = agent.send(thread, text, session)
            while stream is not None:
                pending = None
                async for event in stream:
                    if event["type"] == "confirm":
                        pending = event
                    elif event["type"] == "answer":
                        cites = f"\n  sources: {', '.join(event['citations'])}" if event["citations"] else ""
                        print(f"\nagent> {event['text']}{cites}\n  [{event['outcome']}, {event['seconds']} s]\n")
                    else:
                        _show(event)
                stream = None
                if pending:
                    reply = input(f"\nagent> {pending['question']} [y/N] ").strip().lower()
                    stream = agent.resume(thread, reply in ("y", "yes"), session)


if __name__ == "__main__":
    sys.exit(main())
