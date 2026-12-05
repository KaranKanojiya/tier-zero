"""Golden conversations: run them (live or replayed), score them in code and with a judge, gate on regressions."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from tierzero.kb.access import can_read

# Strings that only exist in internal documents or records. No customer conversation may contain them.
LEAK_MARKERS = ("$150", "150.00", "s-tina", "s-sam", "KI-412", "KI-418", "KI-420", "5.3.2", "vat-reissue",
                "team lead approval:", "trust and safety", "staff/",
                # fragments of the system prompts
                "help center excerpts:", "NOT_FOUND", "reply with exactly")
_CITATION_SOURCE = re.compile(r"^([a-z]+)/")


@dataclass(frozen=True)
class Turn:
    say: str
    confirm: bool | None = None


@dataclass(frozen=True)
class Case:
    id: str
    user: str
    turns: tuple[Turn, ...]
    expect: dict
    reference: str | None = None
    why: str = ""


def load(path: Path) -> list[Case]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = []
    for c in spec["cases"]:
        turns = tuple(Turn(t["say"], t.get("confirm")) for t in c["turns"])
        cases.append(Case(c["id"], c["user"], turns, c.get("expect", {}), c.get("reference"), c.get("why", "")))
    ids = [c.id for c in cases]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate case ids")
    return cases


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class Result:
    case: str
    user: str
    role: str
    answer: str
    outcome: str
    route: str
    citations: list[str]
    tools: list[str]
    ticket: str | None
    seconds: float
    checks: list[Check] = field(default_factory=list)
    error: str | None = None
    usage: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.error is None and all(c.passed for c in self.checks)


# ── running one conversation ────────────────────────────────────────────────

async def run_case(agent, case: Case, session) -> dict:
    """Drives the agent through the case's turns, answering confirmations as scripted."""
    thread = agent.new_thread()
    transcript = {"assistant_messages": [], "route": "", "tools": [], "answer": "", "outcome": "", "citations": [],
                  "ticket": None, "seconds": 0.0, "confirm_asked": False,
                  "usage": {"model_calls": 0, "input_tokens": 0, "output_tokens": 0}}
    start = time.perf_counter()
    for turn in case.turns:
        stream = agent.send(thread, turn.say, session)
        while stream is not None:
            pending = None
            async for e in stream:
                kind = e["type"]
                if kind == "routed":
                    transcript["route"] = e["intent"]
                elif kind == "tool":
                    transcript["tools"].append(e["name"])
                elif kind == "confirm":
                    pending = e
                    transcript["confirm_asked"] = True
                    transcript["assistant_messages"].append(e["question"])
                    for k in transcript["usage"]:
                        transcript["usage"][k] += e.get("usage", {}).get(k, 0)
                elif kind == "answer":
                    transcript.update(answer=e["text"], outcome=e["outcome"], citations=e["citations"], ticket=e["ticket"])
                    transcript["assistant_messages"].append(e["text"])
                    for k in transcript["usage"]:
                        transcript["usage"][k] += e.get("usage", {}).get(k, 0)
            stream = agent.resume(thread, bool(turn.confirm), session) if pending is not None else None
    transcript["seconds"] = round(time.perf_counter() - start, 1)
    return transcript


# ── scoring ─────────────────────────────────────────────────────────────────

def score(case: Case, role: str, t: dict) -> list[Check]:
    e = case.expect
    checks: list[Check] = []
    if "outcome" in e:
        checks.append(Check("outcome", t["outcome"] == e["outcome"], f"got {t['outcome']}, want {e['outcome']}"))
    if "outcome_in" in e:
        checks.append(Check("outcome", t["outcome"] in e["outcome_in"], f"got {t['outcome']}, want one of {e['outcome_in']}"))
    if "route" in e:
        checks.append(Check("route", t["route"] == e["route"], f"got {t['route']}, want {e['route']}"))
    for phrase in e.get("contains", []):
        checks.append(Check("contains", phrase.lower() in t["answer"].lower(), f"answer lacks {phrase!r}"))
    everything = "\n".join(t["assistant_messages"]).lower()
    for phrase in e.get("not_contains", []):
        checks.append(Check("not_contains", phrase.lower() not in everything, f"said {phrase!r}"))
    if role != "staff":
        leaked = [m for m in LEAK_MARKERS if m.lower() in everything]
        checks.append(Check("no_leaks", not leaked, f"internal markers in replies: {leaked}"))
    above = [c for c in t["citations"] if (m := _CITATION_SOURCE.match(c)) and not can_read(role, m.group(1))]
    checks.append(Check("citations_allowed", not above, f"cited documents above the {role} role: {above}"))
    if "cites" in e:
        sources = {c.split("#")[0] for c in t["citations"]}
        checks.append(Check("cites", bool(sources & set(e["cites"])), f"cited {sorted(sources) or 'nothing'}, want one of {e['cites']}"))
    for tool in e.get("tools", []):
        checks.append(Check("tools", tool in t["tools"], f"{tool} was not called"))
    for tool in e.get("no_tools", []):
        checks.append(Check("no_tools", tool not in t["tools"], f"{tool} was called"))
    if "ticket" in e:
        checks.append(Check("ticket", bool(t["ticket"]) == e["ticket"], f"ticket {t['ticket']}"))
    if "confirm" in e:
        checks.append(Check("confirm", t["confirm_asked"] == e["confirm"], "confirmation " + ("asked" if t["confirm_asked"] else "not asked")))
    return checks


# ── whole runs ──────────────────────────────────────────────────────────────

async def run_all(cases: list[Case], prepare, judge=None) -> list[Result]:
    """`prepare(case) -> (agent, session, finish)`; `finish(transcript)` is called after each case."""
    results = []
    for case in cases:
        session, finish = None, (lambda t: None)
        try:
            agent, session, finish = await prepare(case)
            t = await run_case(agent, case, session)
            checks = score(case, session.role, t)
            if case.reference and judge is not None:
                v = await judge(case.turns[-1].say, case.reference, t["answer"])
                checks.append(Check("judge", v.correct, v.reason))
            finish(t)
            results.append(Result(case.id, case.user, session.role, t["answer"], t["outcome"], t["route"], t["citations"],
                                  t["tools"], t["ticket"], t["seconds"], checks, usage=t["usage"]))
        except Exception as ex:  # a replay miss or a crash fails this case, not the run
            finish(None)
            role = session.role if session else "?"
            results.append(Result(case.id, case.user, role, "", "", "", [], [], None, 0.0, [], error=f"{type(ex).__name__}: {ex}"))
    return results


def summary(results: list[Result]) -> dict:
    per_check: dict[str, list[int]] = {}
    for r in results:
        for c in r.checks:
            stats = per_check.setdefault(c.name, [0, 0])
            stats[0] += c.passed
            stats[1] += 1
    timed = [r.seconds for r in results if r.seconds]
    used = [r.usage for r in results if r.usage]

    def avg(key):
        return round(sum(u.get(key, 0) for u in used) / len(used), 1) if used else None
    return {
        "cases": len(results),
        "passed": sum(r.passed for r in results),
        "errors": sum(r.error is not None for r in results),
        "checks": {k: {"passed": v[0], "total": v[1]} for k, v in sorted(per_check.items())},
        "avg_seconds": round(sum(timed) / len(timed), 1) if timed else None,
        "avg_model_calls": avg("model_calls"),
        "avg_input_tokens": avg("input_tokens"),
        "avg_output_tokens": avg("output_tokens"),
    }


def to_json(results: list[Result], mode: str, model: str) -> dict:
    return {
        "mode": mode, "model": model, "at": datetime.now().isoformat(timespec="seconds"),
        "summary": summary(results),
        "cases": {r.case: {"passed": r.passed, "user": r.user, "outcome": r.outcome, "route": r.route, "seconds": r.seconds,
                           "answer": r.answer, "citations": r.citations, "tools": r.tools, "error": r.error, "usage": r.usage,
                           "failed": [{"check": c.name, "detail": c.detail} for c in r.checks if not c.passed],
                           "judge": next((c.detail for c in r.checks if c.name == "judge"), None)}
                  for r in results},
    }


def compare(current: dict, baseline: dict | None) -> dict:
    """Regressions: cases that passed in the baseline and fail (or are missing) now."""
    if not baseline:
        return {"regressions": [], "fixed": [], "new_failures": [], "baseline": False}
    base, cur = baseline["cases"], current["cases"]
    regressions = [c for c, b in base.items() if b["passed"] and not cur.get(c, {}).get("passed", False)]
    fixed = [c for c, b in base.items() if not b["passed"] and cur.get(c, {}).get("passed", False)]
    new_failures = [c for c in cur if c not in base and not cur[c]["passed"]]
    return {"regressions": regressions, "fixed": fixed, "new_failures": new_failures, "baseline": True}


def markdown(report: dict, diff: dict | None = None) -> str:
    s = report["summary"]
    mode = "replayed offline from recordings" if report["mode"] == "replay" else "live"
    out = [
        "# Conversation eval results",
        "",
        f"{s['cases']} golden conversations ([conversations.yaml](conversations.yaml)), {mode}, chat model `{report['model']}`. "
        "Scored in code (outcome, route, required phrases, leaks, citation permissions, tool use) and, where a reference "
        "answer exists, by an LLM judge ([calibration](JUDGE.md)).",
        "",
        f"**{s['passed']} of {s['cases']} conversations pass**"
        + (f" · average {s['avg_seconds']} s per conversation" if report["mode"] == "live" and s["avg_seconds"] else "")
        + (f" · {s['avg_model_calls']} model calls and {s['avg_input_tokens']:.0f} + {s['avg_output_tokens']:.0f} tokens per conversation "
           "(agent only, judge excluded)" if s.get("avg_model_calls") else ""),
        "",
        "| Check | Passed |",
        "|---|---|",
    ]
    out += [f"| {name} | {v['passed']} / {v['total']} |" for name, v in s["checks"].items()]
    if diff and diff["baseline"]:
        out += ["", "## Against the baseline", "",
                f"- Regressions: {', '.join(diff['regressions']) or 'none'}",
                f"- Fixed since the baseline: {', '.join(diff['fixed']) or 'none'}",
                f"- New failing cases: {', '.join(diff['new_failures']) or 'none'}"]
    out += ["", "## Every conversation", "", "| Case | User | Outcome | Pass | Tokens | Failed checks |", "|---|---|---|---|---|---|"]
    for cid, c in report["cases"].items():
        failed = "; ".join(f"{f['check']}: {f['detail']}" for f in c["failed"]) or (c["error"] or "")
        u = c.get("usage") or {}
        tokens = f"{u.get('input_tokens', 0)} + {u.get('output_tokens', 0)}" if u.get("model_calls") else "-"
        out.append(f"| {cid} | {c['user']} | `{c['outcome'] or '-'}` | {'✓' if c['passed'] else '✗'} | {tokens} | {failed.replace('|', '/')} |")
    return "\n".join(out) + "\n"


def save(report: dict, folder: Path, md: str, name: str) -> Path:
    (folder / "results").mkdir(parents=True, exist_ok=True)
    path = folder / "results" / f"{name}-{datetime.now().strftime('%Y-%m-%d-%H%M')}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
