import { useEffect, useState } from "react";
import { DEMO_USERS, getJson, login, type Session } from "./api";
import About from "./About";
import Chat from "./Chat";
import Logo from "./Logo";
import Evals from "./Evals";
import Staff from "./Staff";

type Tab = "chat" | "staff" | "evals";
export type UiConfig = { trace_url: string; tracing: boolean };

export default function App() {
  const params = new URLSearchParams(location.search);
  const [tab, setTab] = useState<Tab>((params.get("tab") as Tab) || "chat");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [config, setConfig] = useState<UiConfig>({ trace_url: "", tracing: false });
  const [about, setAbout] = useState(params.get("about") === "1");

  const signIn = async (user: string) => {
    setError(null);
    try {
      setSession(await login(user));
    } catch (e) {
      setError(String((e as Error).message));
    }
  };

  useEffect(() => {
    signIn(params.get("as") || "alice");
    getJson<UiConfig>("/api/config").then(setConfig).catch(() => undefined);
  }, []);

  const isStaff = session?.role === "staff";
  const tabs: [Tab, string][] = [["chat", "Chat"], ...(isStaff ? [["staff", "Refund queue"] as [Tab, string]] : []), ["evals", "Evals"]];

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <Logo size={36} />
          <div>
            <div className="title">Tier Zero</div>
            <div className="subtitle">Brightvault support agent</div>
          </div>
        </div>
        <nav>
          {tabs.map(([id, label]) => (
            <button key={id} className={tab === id ? "tab active" : "tab"} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
          <button className="tab" onClick={() => setAbout(true)}>About</button>
          {config.tracing && (
            <a className="tab" href={config.trace_url.replace(/\/trace\/$/, "/search?service=tier-zero-agent")} target="_blank" rel="noreferrer">
              Traces ↗
            </a>
          )}
        </nav>
        <label className="who">
          <span>Signed in as</span>
          <select value={session?.user ?? ""} onChange={(e) => signIn(e.target.value)}>
            {DEMO_USERS.map((u) => (
              <option key={u.user} value={u.user}>
                {u.name} · {u.role} · {u.about}
              </option>
            ))}
          </select>
        </label>
      </header>
      {error && <div className="banner error">{error}. Is the backend running (`make backend`)?</div>}
      <main>
        {session && tab === "chat" && <Chat key={session.user} session={session} config={config} />}
        {session && tab === "staff" && isStaff && <Staff session={session} />}
        {tab === "evals" && <Evals />}
      </main>
      <footer className="foot">
        Tier Zero · designed and built by{" "}
        <a href="https://github.com/KaranKanojiya" target="_blank" rel="noreferrer">Karan Kanojiya</a>
        {" · "}
        <button className="link" onClick={() => setAbout(true)}>About</button>
        {" · "}
        <a href="https://github.com/KaranKanojiya/tier-zero" target="_blank" rel="noreferrer">source on GitHub</a>
        {" · "}all data is synthetic
      </footer>
      {about && <About onClose={() => setAbout(false)} />}
    </div>
  );
}
