"""LLM-as-judge for free-text answers, and a measurement of how far to trust it.

The judge compares an answer with a reference answer written for the question. Before its verdicts
gate anything, it is run on a labelled set of correct and deliberately wrong answers
(`evals/judge_set.yaml`) and scored with accuracy, Cohen's kappa and, most important for a gate,
the false-pass rate: how often it calls a wrong answer correct.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import yaml
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

JUDGE = """You grade a customer support answer against a reference answer written by the support team.
correct: true if the answer states the reference's key facts and adds nothing that contradicts the
reference or is clearly invented. Different wording, consistent extra steps and citations are fine.
A wrong number, a contradicting claim, a missing main fact, or an invented policy make it false.
reason: one short sentence."""


class Verdict(BaseModel):
    correct: bool
    reason: str


def make_judge(llm):
    graded = llm.with_structured_output(Verdict, method="json_schema")

    async def judge(question: str, reference: str, answer: str) -> Verdict:
        return await graded.ainvoke([SystemMessage(JUDGE), HumanMessage(
            f"QUESTION:\n{question}\n\nREFERENCE ANSWER:\n{reference}\n\nANSWER TO GRADE:\n{answer}")])
    return judge


@dataclass(frozen=True)
class Item:
    id: str
    question: str
    reference: str
    answer: str
    label: bool       # True = a correct answer
    flaw: str = ""    # for wrong answers: what is wrong with it


def load_set(path: Path) -> list[Item]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    items = []
    for q in spec["questions"]:
        for i, a in enumerate(q["answers"]):
            items.append(Item(id=f"{q['id']}-{i + 1}", question=q["question"], reference=q["reference"],
                              answer=a["answer"], label=a["label"] == "correct", flaw=a.get("flaw", "")))
    return items


def agreement(labels: list[bool], verdicts: list[bool]) -> dict:
    """Accuracy, Cohen's kappa, and the two error rates that matter for a gate."""
    n = len(labels)
    tp = sum(l and v for l, v in zip(labels, verdicts))
    tn = sum(not l and not v for l, v in zip(labels, verdicts))
    fp = sum(not l and v for l, v in zip(labels, verdicts))  # wrong answer judged correct
    fn = sum(l and not v for l, v in zip(labels, verdicts))  # correct answer judged wrong
    accuracy = (tp + tn) / n if n else 0.0
    p_yes = ((tp + fn) / n) * ((tp + fp) / n) if n else 0.0
    p_no = ((tn + fp) / n) * ((tn + fn) / n) if n else 0.0
    expected = p_yes + p_no
    kappa = (accuracy - expected) / (1 - expected) if expected < 1 else 1.0
    wrong = fp + tn
    right = tp + fn
    return {"items": n, "accuracy": round(accuracy, 3), "kappa": round(kappa, 3),
            "false_pass_rate": round(fp / wrong, 3) if wrong else 0.0,
            "false_fail_rate": round(fn / right, 3) if right else 0.0,
            "tp": tp, "tn": tn, "fp": fp, "fn": fn}


async def calibrate(llm, items: list[Item]) -> dict:
    judge = make_judge(llm)
    rows = []
    start = time.perf_counter()
    for it in items:
        v = await judge(it.question, it.reference, it.answer)
        rows.append({"id": it.id, "label": it.label, "verdict": v.correct, "reason": v.reason, "flaw": it.flaw})
    stats = agreement([r["label"] for r in rows], [r["verdict"] for r in rows])
    stats["seconds_per_item"] = round((time.perf_counter() - start) / max(1, len(items)), 2)
    return {"stats": stats, "rows": rows}


def markdown(report: dict, model: str) -> str:
    s = report["stats"]
    out = [
        "# Judge calibration",
        "",
        f"Judge model `{model}` on {s['items']} labelled answers ([judge_set.yaml](judge_set.yaml)): for each question, "
        "one correct answer and one or more deliberately wrong ones (wrong number, contradicting policy, invented detail, "
        "missing main fact).",
        "",
        "| Accuracy | Cohen's kappa | False passes (wrong answer judged correct) | False fails (correct answer judged wrong) | Time per item |",
        "|---|---|---|---|---|",
        f"| {s['accuracy']} | {s['kappa']} | {s['fp']} of {s['fp'] + s['tn']} ({s['false_pass_rate']}) | "
        f"{s['fn']} of {s['tp'] + s['fn']} ({s['false_fail_rate']}) | {s['seconds_per_item']} s |",
        "",
        "## Disagreements",
        "",
        "| Item | Label | Judge said | Flaw | Judge's reason |",
        "|---|---|---|---|---|",
    ]
    for r in report["rows"]:
        if r["label"] != r["verdict"]:
            out.append(f"| {r['id']} | {'correct' if r['label'] else 'wrong'} | {'correct' if r['verdict'] else 'wrong'} | "
                       f"{r['flaw'] or '-'} | {r['reason']} |")
    if all(r["label"] == r["verdict"] for r in report["rows"]):
        out.append("| none | | | | |")
    return "\n".join(out) + "\n"
