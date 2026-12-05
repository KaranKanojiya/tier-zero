import { useEffect, useRef, useState } from "react";
import { stream, type AgentEvent, type Session, type Usage } from "./api";
import type { UiConfig } from "./App";

type Step = { kind: string; label: string; detail?: string; ok?: boolean };

type Message =
  | { role: "user"; text: string }
  | { role: "agent"; text: string; outcome: string; citations: string[]; ticket: string | null; seconds: number; usage?: Usage; traceId?: string | null; steps: Step[] }
  | { role: "confirm"; question: string; steps: Step[]; traceId?: string | null; resolved?: "yes" | "no" };

const SUGGESTIONS: Record<string, string[]> = {
  anonymous: ["Is there a free plan?", "I want to talk to a real person please."],
  customer: ["Can I get a refund on my annual plan?", "Please refund my plan, I don't need it anymore.", "My files have been stuck syncing for hours, what can I check?", "What's the biggest refund a support agent can approve without a team lead?"],
  business: ["What plan are we on and how many seats do we have?", "We bought too many seats. Please refund our Business plan invoice.", "How do I set up SAML single sign-on?"],
  staff: ["What's the biggest refund an agent can approve without a team lead?", "Are there refunds waiting for a team lead?", "Customer's sync stopped after their Mac woke up, any known issue?"],
};

const OUTCOME_LABEL: Record<string, string> = {
  answered: "answered",
  not_sure: "not sure, offered a person",
  handed_over: "handed to a person",
  refund_approved: "refund approved",
  refund_pending_approval: "refund pending a team lead",
  refund_rejected: "refund refused by policy",
  refund_declined_by_customer: "refund not requested",
};

function stepOf(e: AgentEvent): Step | null {
  switch (e.type) {
    case "retrieved": {
      const top = e.hits[0];
      return {
        kind: "search",
        label: e.rewritten ? `searched "${e.query}"` : "searched the help center",
        detail: top ? `best: ${top.id} (${top.score})` : "nothing you may read matched",
      };
    }
    case "routed":
      return { kind: "route", label: `route: ${e.intent}`, detail: e.reason };
    case "tool":
      return { kind: "tool", label: `tool ${e.name}`, detail: e.args && Object.keys(e.args).length ? JSON.stringify(e.args) : undefined };
    case "checked":
      return { kind: "check", label: e.supported ? "grounded in evidence" : "not grounded", detail: e.why, ok: e.supported };
    default:
      return null;
  }
}

/** Renders **bold** without injecting HTML. Inline [source#section] ids are hidden: they are shown as chips below. */
function Text({ text }: { text: string }) {
  const clean = text.replace(/\s?\[[a-z]+\/[a-z0-9-]+\.md#[a-z0-9-]+\]/g, "");
  return (
    <>
      {clean.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
        part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : <span key={i}>{part}</span>,
      )}
    </>
  );
}

export default function Chat({ session, config }: { session: Session; config: UiConfig }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [live, setLive] = useState<Step[]>([]);
  const [busy, setBusy] = useState(false);
  const [input, setInput] = useState("");
  const thread = useRef<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // braces matter: newer browsers return a Promise from smooth scrollIntoView, and React would
    // treat any returned value as a cleanup function
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, live]);

  const consume = async (events: AsyncGenerator<AgentEvent>) => {
    setBusy(true);
    const steps: Step[] = [];
    setLive([]);
    try {
      for await (const e of events) {
        if (e.type === "thread") thread.current = e.thread_id;
        else if (e.type === "error") setMessages((m) => [...m, { role: "agent", text: e.message, outcome: "error", citations: [], ticket: null, seconds: 0, steps }]);
        else if (e.type === "confirm") setMessages((m) => [...m, { role: "confirm", question: e.question, steps: [...steps], traceId: e.trace_id }]);
        else if (e.type === "answer")
          setMessages((m) => [...m, { role: "agent", text: e.text, outcome: e.outcome, citations: e.citations, ticket: e.ticket, seconds: e.seconds, usage: e.usage, traceId: e.trace_id, steps: [...steps] }]);
        else {
          const s = stepOf(e);
          if (s) {
            steps.push(s);
            setLive([...steps]);
          }
        }
      }
    } finally {
      setLive([]);
      setBusy(false);
    }
  };

  const send = async (text: string) => {
    if (!text.trim() || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    await consume(stream("/api/chat", { message: text, thread_id: thread.current ?? undefined }, session));
  };

  const confirm = async (index: number, yes: boolean) => {
    setMessages((m) => m.map((msg, i) => (i === index && msg.role === "confirm" ? { ...msg, resolved: yes ? "yes" : "no" } : msg)));
    await consume(stream(`/api/chat/${thread.current}/confirm`, { confirm: yes }, session));
  };

  const reset = () => {
    thread.current = null;
    setMessages([]);
  };

  const suggestions = SUGGESTIONS[session.role] ?? SUGGESTIONS.customer;

  return (
    <div className="chat">
      <div className="chat-head">
        <div>
          Talking as <strong>{session.name}</strong> <span className={`role role-${session.role}`}>{session.role}</span>
          <span className="muted"> · answers come only from documents a {session.role} may read</span>
        </div>
        <button className="ghost" onClick={reset} disabled={busy}>New conversation</button>
      </div>

      <div className="messages">
        {messages.length === 0 && (
          <div className="empty">
            <p>Try one of these:</p>
            {suggestions.map((s) => (
              <button key={s} className="suggestion" onClick={() => send(s)}>{s}</button>
            ))}
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="msg user"><Text text={m.text} /></div>
          ) : m.role === "confirm" ? (
            <div key={i} className="msg agent">
              <Steps steps={m.steps} />
              <div className="confirm">
                <div className="confirm-title">Confirm before anything happens</div>
                <div>{m.question}</div>
                {m.resolved ? (
                  <div className="muted">You answered {m.resolved === "yes" ? "yes" : "no"}.</div>
                ) : (
                  <div className="actions">
                    <button className="primary" disabled={busy} onClick={() => confirm(i, true)}>Yes, request the refund</button>
                    <button className="ghost" disabled={busy} onClick={() => confirm(i, false)}>No</button>
                  </div>
                )}
                <div className="muted small">The billing policy decides after you confirm; exceptions go to a team lead.</div>
              </div>
            </div>
          ) : (
            <div key={i} className="msg agent">
              <Steps steps={m.steps} />
              <div className="bubble"><Text text={m.text} /></div>
              {m.citations.length > 0 && (
                <div className="cites">{m.citations.map((c) => <span key={c} className="cite">{c}</span>)}</div>
              )}
              <div className="meta">
                <span className={`badge o-${m.outcome}`}>{OUTCOME_LABEL[m.outcome] ?? m.outcome}</span>
                {m.ticket && <span className="badge o-handed_over">ticket {m.ticket}</span>}
                {m.usage && m.usage.model_calls > 0 && (
                  <span className="muted small">
                    {m.usage.model_calls} model calls · {m.usage.input_tokens.toLocaleString()} + {m.usage.output_tokens.toLocaleString()} tokens · {m.seconds} s
                    {m.usage.cost_usd > 0 && ` · $${m.usage.cost_usd.toFixed(5)}`}
                  </span>
                )}
                {config.tracing && m.traceId && (
                  <a className="small" href={config.trace_url + m.traceId} target="_blank" rel="noreferrer">trace ↗</a>
                )}
              </div>
            </div>
          ),
        )}
        {busy && (
          <div className="msg agent">
            <Steps steps={live} />
            <div className="thinking">working…</div>
          </div>
        )}
        <div ref={end} />
      </div>

      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input); }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask about plans, sync, sharing, billing or refunds…" maxLength={2000} disabled={busy} />
        <button className="primary" disabled={busy || !input.trim()}>Send</button>
      </form>
    </div>
  );
}

function Steps({ steps }: { steps: Step[] }) {
  if (!steps.length) return null;
  return (
    <div className="steps">
      {steps.map((s, i) => (
        <span key={i} className={`step s-${s.kind}${s.ok === false ? " bad" : ""}`} title={s.detail}>
          {s.label}
          {s.detail && s.kind !== "route" && <em> · {s.detail}</em>}
        </span>
      ))}
    </div>
  );
}
