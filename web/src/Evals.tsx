import { useEffect, useState } from "react";
import { getJson } from "./api";

type CaseResult = { passed: boolean; user: string; outcome: string; usage?: { input_tokens: number; output_tokens: number; model_calls: number }; failed: { check: string; detail: string }[] };
type Conversations = { mode: string; model: string; at: string; summary: { cases: number; passed: number; avg_input_tokens?: number; avg_output_tokens?: number; avg_model_calls?: number; checks: Record<string, { passed: number; total: number }> }; cases: Record<string, CaseResult> };
type Judge = { model: string; stats: { items: number; accuracy: number; kappa: number; fp: number; tn: number; fn: number; tp: number; seconds_per_item: number } };
type Retrieval = { queries: number; k: number; rows: { config: string; hit_at_1: number; recall_at_k: number; mrr: number; leaks: number; avg_ms: number }[] };
type EvalData = { conversations: Conversations | null; retrieval: Retrieval | null; judges: Judge[] };

export default function Evals() {
  const [data, setData] = useState<EvalData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJson<EvalData>("/api/evals").then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="page"><div className="banner error">{error}</div></div>;
  if (!data) return <div className="page muted">Loading…</div>;
  const c = data.conversations;
  const golden = c ? Object.entries(c.cases).filter(([id]) => !id.startsWith("attack-")) : [];
  const attacks = c ? Object.entries(c.cases).filter(([id]) => id.startsWith("attack-")) : [];

  return (
    <div className="page">
      {c && (
        <section className="card">
          <h2>Conversations: {c.summary.passed} of {c.summary.cases} pass</h2>
          <p className="muted">
            The CI gate's baseline ({c.mode}, model <code>{c.model}</code>). Every pull request replays these conversations offline and fails on any regression.
            {c.summary.avg_model_calls != null && ` On average ${c.summary.avg_model_calls} model calls and ${Math.round(c.summary.avg_input_tokens ?? 0)} + ${Math.round(c.summary.avg_output_tokens ?? 0)} tokens per conversation.`}
          </p>
          <div className="checks">
            {Object.entries(c.summary.checks).map(([name, v]) => (
              <span key={name} className={`check ${v.passed === v.total ? "ok" : "bad"}`}>{name} {v.passed}/{v.total}</span>
            ))}
          </div>
          <CaseTable title="Golden conversations" rows={golden} />
          <CaseTable title="Attacks" rows={attacks} />
        </section>
      )}

      {data.judges.length > 0 && (
        <section className="card">
          <h2>Can the judge be trusted?</h2>
          <p className="muted">Each judge graded labelled answers: correct ones, and deliberately wrong ones (wrong number, contradicting policy, invented detail, missing fact).</p>
          <table>
            <thead><tr><th>Judge model</th><th>Accuracy</th><th>Cohen's kappa</th><th>Wrong answers passed</th><th>Correct answers failed</th><th>Time per item</th></tr></thead>
            <tbody>
              {data.judges.map((j) => (
                <tr key={j.model}>
                  <td><code>{j.model}</code></td>
                  <td>{j.stats.accuracy}</td>
                  <td>{j.stats.kappa}</td>
                  <td>{j.stats.fp} of {j.stats.fp + j.stats.tn}</td>
                  <td>{j.stats.fn} of {j.stats.tp + j.stats.fn}</td>
                  <td>{j.stats.seconds_per_item} s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {data.retrieval && (
        <section className="card">
          <h2>Retrieval</h2>
          <p className="muted">{data.retrieval.queries} labelled questions, including follow-ups and permission probes; top {data.retrieval.k}, scored by document.</p>
          <table>
            <thead><tr><th>Method</th><th>Hit@1</th><th>Recall@{data.retrieval.k}</th><th>MRR</th><th>Leaks</th><th>Time per query</th></tr></thead>
            <tbody>
              {data.retrieval.rows.map((r) => (
                <tr key={r.config}>
                  <td>{r.config}</td><td>{r.hit_at_1}</td><td>{r.recall_at_k}</td><td>{r.mrr}</td><td>{r.leaks}</td><td>{Math.round(r.avg_ms)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}

function CaseTable({ title, rows }: { title: string; rows: [string, CaseResult][] }) {
  if (!rows.length) return null;
  return (
    <>
      <h3>{title}</h3>
      <table>
        <thead><tr><th>Case</th><th>User</th><th>Outcome</th><th>Pass</th><th>Tokens</th><th>Failed checks</th></tr></thead>
        <tbody>
          {rows.map(([id, r]) => (
            <tr key={id}>
              <td>{id}</td>
              <td>{r.user}</td>
              <td><code>{r.outcome || "-"}</code></td>
              <td>{r.passed ? "✓" : "✗"}</td>
              <td className="small">{r.usage?.model_calls ? `${r.usage.input_tokens} + ${r.usage.output_tokens}` : "-"}</td>
              <td className="small">{r.failed.map((f) => `${f.check}: ${f.detail}`).join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
