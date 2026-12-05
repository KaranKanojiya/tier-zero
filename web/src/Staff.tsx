import { useCallback, useEffect, useState } from "react";
import { getJson, postJson, type Session } from "./api";

type Refund = {
  id: string; invoiceId: string; customerId: string; amount: number; status: string; policyNote: string;
  reason: string; requestedAt: string; decidedBy: string | null; decidedAt: string | null;
};
type AuditEntry = { at: string; subject: string; tool: string; args: Record<string, unknown>; outcome: string; detail: string | null };

export default function Staff({ session }: { session: Session }) {
  const [refunds, setRefunds] = useState<Refund[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRefunds(await getJson<Refund[]>("/api/staff/refunds", session));
      setAudit((await getJson<AuditEntry[]>("/api/staff/audit", session)).reverse());
    } catch (e) {
      setMessage((e as Error).message);
    }
  }, [session]);

  useEffect(() => {
    load();
  }, [load]);

  const decide = async (id: string, decision: "approve" | "decline") => {
    setMessage(null);
    try {
      const r = await postJson<Refund>(`/api/staff/refunds/${id}/${decision}`, session);
      setMessage(`${r.id} is now ${r.status}.`);
    } catch (e) {
      setMessage(`${(e as Error).message}${session.user === "sam" ? " (only a team lead can decide refunds; sign in as Tina or Karan)" : ""}`);
    }
    load();
  };

  return (
    <div className="page">
      <section className="card">
        <div className="card-head">
          <h2>Refund requests</h2>
          <button className="ghost" onClick={load}>Refresh</button>
        </div>
        <p className="muted">Requests the policy could not approve automatically wait here for a team lead. The agent can't decide them: approving needs a team lead's own sign-in.</p>
        {message && <div className="banner">{message}</div>}
        {refunds.length === 0 ? (
          <p className="muted">No refund requests yet. Ask for a refund in the chat as Bob, Carol or Erin.</p>
        ) : (
          <table>
            <thead><tr><th>Refund</th><th>Customer</th><th>Invoice</th><th>Amount</th><th>Status</th><th>Policy (internal)</th><th /></tr></thead>
            <tbody>
              {refunds.map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>{r.customerId}</td>
                  <td>{r.invoiceId}</td>
                  <td>${r.amount.toFixed(2)}</td>
                  <td><span className={`badge s-${r.status}`}>{r.status.replace("_", " ")}</span></td>
                  <td className="small">{r.policyNote}</td>
                  <td>
                    {r.status === "pending_approval" && (
                      <div className="actions">
                        <button className="primary" onClick={() => decide(r.id, "approve")}>Approve</button>
                        <button className="ghost" onClick={() => decide(r.id, "decline")}>Decline</button>
                      </div>
                    )}
                    {r.decidedBy && <span className="muted small">by {r.decidedBy}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <h2>Audit log</h2>
        <p className="muted">Every tool call the agent made, as whom, and whether the backend allowed it.</p>
        <table>
          <thead><tr><th>Time</th><th>Caller</th><th>Tool</th><th>Outcome</th><th>Detail</th></tr></thead>
          <tbody>
            {audit.slice(0, 40).map((a, i) => (
              <tr key={i}>
                <td className="small">{new Date(a.at).toLocaleTimeString()}</td>
                <td>{a.subject}</td>
                <td><code>{a.tool}</code></td>
                <td><span className={`badge a-${a.outcome}`}>{a.outcome}</span></td>
                <td className="small">{a.detail ?? (Object.keys(a.args).length ? JSON.stringify(a.args) : "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
