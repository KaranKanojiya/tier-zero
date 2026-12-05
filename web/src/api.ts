// Talks to the agent API (same origin in production; proxied by Vite in development).

export type DemoUser = { user: string; name: string; role: string; about: string };

export const DEMO_USERS: DemoUser[] = [
  { user: "anonymous", name: "Visitor", role: "anonymous", about: "not signed in" },
  { user: "alice", name: "Alice Moreau", role: "customer", about: "annual Plus, bought 5 days ago" },
  { user: "bob", name: "Bob Okafor", role: "customer", about: "monthly Plus" },
  { user: "carol", name: "Carol Nguyen", role: "business", about: "Business admin, 8 seats" },
  { user: "dave", name: "Dave Ito", role: "customer", about: "Free plan" },
  { user: "erin", name: "Erin Walsh", role: "customer", about: "annual Plus, 40 days old" },
  { user: "frank", name: "Frank Diaz", role: "customer", about: "open chargeback" },
  { user: "sam", name: "Sam Patel", role: "staff", about: "support agent" },
  { user: "tina", name: "Tina Rossi", role: "staff", about: "team lead, approves refunds" },
  { user: "karan", name: "Karan Kanojiya", role: "staff", about: "team lead, approves refunds" },
];

export type Session = { user: string; name: string; role: string; token: string | null };

export type Usage = { model_calls: number; input_tokens: number; output_tokens: number; model_seconds: number; cost_usd: number };

export type AgentEvent =
  | { type: "thread"; thread_id: string }
  | { type: "retrieved"; query: string; rewritten: boolean; hits: { id: string; score: number }[] }
  | { type: "routed"; intent: string; reason: string }
  | { type: "tool"; name: string; args?: Record<string, unknown>; result?: string }
  | { type: "checked"; supported: boolean; why?: string }
  | { type: "step"; node: string }
  | { type: "confirm"; question: string; invoice_id: string; amount: string; description: string; trace_id?: string | null }
  | { type: "answer"; text: string; outcome: string; citations: string[]; ticket: string | null; seconds: number; usage?: Usage; trace_id?: string | null }
  | { type: "error"; message: string };

export async function login(user: string): Promise<Session> {
  const demo = DEMO_USERS.find((u) => u.user === user)!;
  if (user === "anonymous") return { user, name: demo.name, role: "anonymous", token: null };
  const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user }) });
  if (!r.ok) throw new Error(`sign-in failed (${r.status})`);
  const data = await r.json();
  return { user, name: data.user.name, role: data.user.role, token: data.access_token };
}

function headers(session: Session): Record<string, string> {
  const h: Record<string, string> = { "Content-Type": "application/json" };
  if (session.token) h.Authorization = `Bearer ${session.token}`;
  return h;
}

/** POSTs and yields Server-Sent Events as they arrive (EventSource can't POST or send headers). */
export async function* stream(path: string, body: unknown, session: Session): AsyncGenerator<AgentEvent> {
  const r = await fetch(path, { method: "POST", headers: headers(session), body: JSON.stringify(body) });
  if (!r.ok || !r.body) {
    const detail = await r.json().catch(() => ({}));
    yield { type: "error", message: detail.detail ?? `request failed (${r.status})` };
    return;
  }
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const data = block.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("\n");
      if (!data) continue;
      const event = JSON.parse(data);
      yield event.type ? event : { type: "thread", ...event };
    }
  }
}

export async function getJson<T>(path: string, session?: Session): Promise<T> {
  const r = await fetch(path, { headers: session ? headers(session) : {} });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(detail.detail ?? `request failed (${r.status})`);
  }
  return r.json();
}

export async function postJson<T>(path: string, session: Session): Promise<T> {
  const r = await fetch(path, { method: "POST", headers: headers(session) });
  if (!r.ok) {
    const detail = await r.json().catch(() => ({}));
    throw new Error(detail.detail ?? `request failed (${r.status})`);
  }
  return r.json();
}
