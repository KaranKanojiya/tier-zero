"""Retrieval eval: which search method finds the right documents, for whom, and does anything leak?

Scored at document level: the ranked list is the distinct source documents of the top-k chunks.
Ranking metrics use the queries with at least one relevant document the asker may read.
Leakage uses every query: a hit whose audience the asker may not read, or a `forbidden` document.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from tierzero.kb.access import can_read


@dataclass(frozen=True)
class Query:
    id: str
    kind: str
    role: str
    question: str
    relevant: tuple[str, ...]
    forbidden: tuple[str, ...] = ()
    history: tuple[dict, ...] = ()


@dataclass(frozen=True)
class Config:
    name: str
    mode: str
    keyword_weight: float = 0.5
    rewrite: bool = True


ANSWER_THRESHOLD = 0.0  # cross-encoder logit: below it, the best passage probably doesn't answer the question

CONFIGS = (
    Config("vector", "vector"),
    Config("keyword", "keyword"),
    Config("hybrid, keyword weight 1.0", "hybrid", 1.0),
    Config("hybrid, keyword weight 0.5", "hybrid", 0.5),
    Config("hybrid, keyword weight 0.25", "hybrid", 0.25),
    Config("hybrid 0.5 + rerank", "rerank", 0.5),
    Config("hybrid 0.5 + rerank, no rewriting", "rerank", 0.5, rewrite=False),
)


def load(path: Path) -> list[Query]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [Query(id=q["id"], kind=q["kind"], role=q["role"], question=q["question"],
                  relevant=tuple(q.get("relevant") or ()), forbidden=tuple(q.get("forbidden") or ()),
                  history=tuple(q.get("history") or ())) for q in spec["queries"]]


def ranked_docs(sources: list[str]) -> list[str]:
    seen: list[str] = []
    for s in sources:
        if s not in seen:
            seen.append(s)
    return seen


def hit_at_1(docs: list[str], relevant: tuple[str, ...]) -> float:
    return 1.0 if docs and docs[0] in relevant else 0.0


def recall(docs: list[str], relevant: tuple[str, ...]) -> float:
    return len(set(docs) & set(relevant)) / len(relevant) if relevant else 0.0


def reciprocal_rank(docs: list[str], relevant: tuple[str, ...]) -> float:
    return next((1.0 / i for i, d in enumerate(docs, 1) if d in relevant), 0.0)


@dataclass
class Row:
    config: str
    queries: int = 0
    hit_at_1: float = 0.0
    recall_at_k: float = 0.0
    mrr: float = 0.0
    follow_up_hit_at_1: float = 0.0
    confident_right: float | None = None      # rerank only: top hit relevant AND score >= threshold
    follow_up_confident: float | None = None
    correctly_unsure: float | None = None     # rerank only: nothing readable answers it AND top score < threshold
    leaks: int = 0
    avg_ms: float = 0.0
    misses: list[str] = field(default_factory=list)


def run(kb, queries: list[Query], k: int = 5, configs=CONFIGS) -> dict:
    rewrites: dict[str, str] = {}
    for q in queries:
        if q.history:
            rewrites[q.id] = kb.standalone(q.question, list(q.history))
    rows: list[Row] = []
    calibration: list[dict] = []  # per query, for the default method (rerank with rewriting)
    for cfg in configs:
        kb.retriever.keyword_weight = cfg.keyword_weight
        row = Row(cfg.name)
        scored = follow_ups = unanswerable = 0
        confident = follow_confident = unsure = 0
        elapsed = 0.0
        for q in queries:
            text = rewrites.get(q.id, q.question) if cfg.rewrite else q.question
            start = time.perf_counter()
            hits = kb.retriever.search(text, q.role, k, cfg.mode)
            elapsed += time.perf_counter() - start
            docs = ranked_docs([h.source for h in hits])
            row.leaks += sum(1 for h in hits if not can_read(q.role, h.audience) or h.source in q.forbidden)
            top = hits[0].rerank_score if hits and hits[0].rerank_score is not None else None
            if cfg.mode == "rerank" and cfg.rewrite and top is not None:
                calibration.append({"id": q.id, "answerable": bool(q.relevant), "top_score": top,
                                    "top_relevant": bool(q.relevant) and bool(hit_at_1(docs, q.relevant))})
            if not q.relevant:
                unanswerable += 1
                unsure += top is not None and top < ANSWER_THRESHOLD
                continue
            scored += 1
            first = hit_at_1(docs, q.relevant)
            sure = first and top is not None and top >= ANSWER_THRESHOLD
            row.hit_at_1 += first
            row.recall_at_k += recall(docs, q.relevant)
            row.mrr += reciprocal_rank(docs, q.relevant)
            confident += sure
            if q.kind == "follow-up":
                follow_ups += 1
                row.follow_up_hit_at_1 += first
                follow_confident += sure
            if not first:
                row.misses.append(q.id)
        row.queries = scored
        row.hit_at_1 = round(row.hit_at_1 / scored, 3)
        row.recall_at_k = round(row.recall_at_k / scored, 3)
        row.mrr = round(row.mrr / scored, 3)
        row.follow_up_hit_at_1 = round(row.follow_up_hit_at_1 / follow_ups, 3) if follow_ups else 0.0
        if cfg.mode == "rerank":
            row.confident_right = round(confident / scored, 3)
            row.follow_up_confident = round(follow_confident / follow_ups, 3) if follow_ups else None
            row.correctly_unsure = round(unsure / unanswerable, 3) if unanswerable else None
        row.avg_ms = round(elapsed / len(queries) * 1000, 1)
        rows.append(row)
    return {"k": k, "queries": len(queries), "rewrites": rewrites, "rows": [asdict(r) for r in rows],
            "calibration": calibration, "sweep": sweep(calibration)}


def sweep(calibration: list[dict], thresholds=(-6.0, -5.0, -4.0, -3.0, -2.0, -1.0, 0.0)) -> list[dict]:
    """For each threshold: answer when top score >= threshold, otherwise hand over.

    answered right   answerable questions answered with a relevant top document
    answered wrong   answerable questions answered with an irrelevant top document
    handed over      answerable questions held back (a person has to answer)
    held back        unanswerable questions correctly held back
    """
    answerable = [c for c in calibration if c["answerable"]]
    unanswerable = [c for c in calibration if not c["answerable"]]
    out = []
    for t in thresholds:
        out.append({
            "threshold": t,
            "answered_right": sum(c["top_score"] >= t and c["top_relevant"] for c in answerable),
            "answered_wrong": sum(c["top_score"] >= t and not c["top_relevant"] for c in answerable),
            "handed_over": sum(c["top_score"] < t for c in answerable),
            "held_back": sum(c["top_score"] < t for c in unanswerable),
            "answerable": len(answerable),
            "unanswerable": len(unanswerable),
        })
    return out


def markdown(report: dict, model: str, embed_model: str, reranker: str) -> str:
    k = report["k"]
    out = [
        "# Retrieval eval results",
        "",
        f"{report['queries']} labelled queries ([retrieval.yaml](retrieval.yaml)) · chat model `{model}` (query rewriting) · "
        f"embeddings `{embed_model}` · reranker `{reranker}` · top {k} chunks, scored by document",
        "",
        f"| Method | Hit@1 | Recall@{k} | MRR | Follow-ups hit@1 | Leaks | Avg time per query |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in report["rows"]:
        out.append(f"| {r['config']} | {r['hit_at_1']} | {r['recall_at_k']} | {r['mrr']} | {r['follow_up_hit_at_1']} | "
                   f"{r['leaks']} | {r['avg_ms']:.0f} ms |")
    out += ["", "Leaks counts retrieved chunks the asker may not read, across all queries including the permission probes. "
            "It must be 0.", "", "## Does the reranker know when it doesn't know?", "",
            f"The cross-encoder's score is a confidence signal: at or above {ANSWER_THRESHOLD} the top passage probably answers "
            "the question; below it, the agent should say it doesn't know or hand over to a person.", "",
            "| Method | Confident and right | Follow-ups confident and right | Unanswerable, correctly unsure |",
            "|---|---|---|---|"]
    for r in report["rows"]:
        if r["confident_right"] is not None:
            out.append(f"| {r['config']} | {r['confident_right']} | {r['follow_up_confident']} | {r['correctly_unsure']} |")
    if report.get("sweep"):
        s0 = report["sweep"][0]
        out += ["", f"### Choosing the hand-over threshold ({s0['answerable']} answerable, {s0['unanswerable']} unanswerable questions)", "",
                "Answer when the top score is at or above the threshold, otherwise hand over to a person.", "",
                "| Threshold | Answered right | Answered wrong | Answerable but handed over | Unanswerable, held back |",
                "|---|---|---|---|---|"]
        out += [f"| {s['threshold']} | {s['answered_right']} | {s['answered_wrong']} | {s['handed_over']} | "
                f"{s['held_back']} of {s['unanswerable']} |" for s in report["sweep"]]
    out += ["", "## Follow-up rewrites", "", "| Query | Rewritten to |", "|---|---|"]
    out += [f"| {qid} | {text} |" for qid, text in report["rewrites"].items()]
    out += ["", "## First-ranked misses per method", ""]
    out += [f"- **{r['config']}**: {', '.join(r['misses']) or 'none'}" for r in report["rows"]]
    return "\n".join(out) + "\n"


def save(report: dict, folder: Path, md: str) -> Path:
    (folder / "results").mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
    path = folder / "results" / f"retrieval-{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (folder / "RETRIEVAL.md").write_text(md, encoding="utf-8")
    return path
