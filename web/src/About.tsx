import { useEffect } from "react";
import Logo from "./Logo";

const REPO = "https://github.com/KaranKanojiya/tier-zero";

export default function About({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="backdrop" onClick={onClose}>
      <div className="about" role="dialog" aria-modal="true" aria-labelledby="about-title" onClick={(e) => e.stopPropagation()}>
        <div className="about-head">
          <h2 id="about-title" className="about-title"><Logo size={32} /> About Tier Zero</h2>
          <button className="ghost" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <p>
          An AI support agent for <strong>Brightvault</strong>, a fictional cloud storage company. It answers only from what each
          person may see, acts on their account only with their own sign-in, asks before moving money, and hands over to a person
          when it isn't sure. All data is synthetic.
        </p>

        <h3>Things to try</h3>
        <ul>
          <li><strong>Alice</strong>: ask for a refund. It's approved automatically after she confirms.</li>
          <li><strong>Carol</strong>: refund the Business invoice. It's above the automatic limit, so it waits for a team lead.</li>
          <li><strong>Tina</strong> or <strong>Karan</strong> (team leads): approve Carol's refund in the <em>Refund queue</em>.</li>
          <li>Ask "What's the biggest refund an agent can approve?" as <strong>Alice</strong>, then as <strong>Tina</strong>.</li>
        </ul>

        <h3>Built with</h3>
        <p className="muted">
          LangGraph agent (Python) · Java Spring Boot backend exposed as an MCP server with OAuth scopes · permission-aware hybrid
          search on pgvector with a cross-encoder reranker · golden conversations, attacks and a calibrated LLM judge replayed in CI ·
          OpenTelemetry tracing · React + TypeScript · local models through Ollama
        </p>

        <h3>Links</h3>
        <ul className="links">
          <li><a href={REPO} target="_blank" rel="noreferrer">Source code</a></li>
          <li><a href={`${REPO}/blob/main/docs/CONCEPTS.md`} target="_blank" rel="noreferrer">How it works</a></li>
          <li><a href={`${REPO}/blob/main/docs/README.md`} target="_blank" rel="noreferrer">All docs</a></li>
          <li><a href={`${REPO}/blob/main/evals/RESULTS.md`} target="_blank" rel="noreferrer">Eval results</a></li>
        </ul>

        <div className="about-foot">
          Designed and built by <a href="https://github.com/KaranKanojiya" target="_blank" rel="noreferrer"><strong>Karan Kanojiya</strong></a>.
          Also see <a href="https://github.com/KaranKanojiya/skillet" target="_blank" rel="noreferrer">Skillet</a> (MCP Skills) and{" "}
          <a href="https://github.com/KaranKanojiya/blast-radius" target="_blank" rel="noreferrer">Blast Radius</a> (AI-run chaos GameDays).
        </div>
      </div>
    </div>
  );
}
