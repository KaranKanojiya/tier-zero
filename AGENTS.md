# AGENTS.md: Tier Zero

Context for AI coding agents (Cursor, Claude Code, Codex and others) working in this repo. Humans start at [README.md](README.md).

## What this project is

Tier Zero is a customer-support AI agent for **Brightvault**, a fictional cloud-storage company. It answers only from what the signed-in person is allowed to see, acts on their account only with their own token, asks before moving money, and hands over to a person when it isn't sure. It is a portfolio project: everything runs locally with Ollama, and **all data is synthetic**.

Three services:

| Service | Language | Port | Role |
|---|---|---|---|
| `agent/` (`tier-zero-agent`) | Python 3.12, LangGraph, FastAPI | 8092 | the agent, HTTP API with SSE streaming, serves the web UI from `web/dist` |
| `backend/` (`tier-zero-backend`) | Java 21, Spring Boot 4.1, Spring AI 2.0 | 8091 | accounts, billing, refund policy; an MCP server with OAuth-style scopes; demo login issuing JWTs |
| `web/` | React 19 + TypeScript + Vite | (built into `web/dist`) | sign-in, streaming chat, refund confirmation card, staff refund queue, eval dashboard, About |

Infrastructure (`infra/docker-compose.yml`): Postgres 16 + pgvector on **5434** (knowledge base and LangGraph memory) and Jaeger on **16686** (UI) / **4318** (OTLP). Ollama on 11434: `qwen3:4b-instruct` for chat, `nomic-embed-text` for embeddings.

## How one chat turn works

1. The browser signs in through `POST /api/login`. The agent asks the backend's demo login for a JWT (HS256, signed with `TZ_JWT_SECRET` from `.env`) carrying the user's role and scopes, then confirms who the token belongs to with `GET /auth/me`. The browser never chooses its own role.
2. `POST /api/chat` streams Server-Sent Events while the LangGraph graph (`agent/src/tierzero/agent/graph.py`) runs:
   - **understand**: rewrite the question into a standalone search query, then hybrid retrieval (pgvector + Postgres full-text, weighted reciprocal rank fusion, cross-encoder rerank) **filtered in SQL by the user's audience** (`public`, `customer`, `business`, `staff`).
   - **route**: classify the intent: `refund`, `billing`, `technical`, `account` or `human`.
   - **specialist**: answers using the retrieved excerpts and MCP tools on the backend, called with **the user's own token** (never a service account). The backend reads identity from the token, not from tool arguments.
   - **pick_invoice → confirm_refund** (customers only): picks the invoice (a named invoice is used as named or refused), then pauses with LangGraph `interrupt()`. The UI shows a confirmation card; `POST /api/chat/{thread}/confirm` resumes with `Command(resume=...)`.
   - **check**: grounding check of the draft against the evidence and the question; unknown citations are stripped; a "not found" answer turns into a hand-over offer.
   - **respond** or **handoff** (opens a ticket through the backend).
3. Refunds go through `RefundPolicy` in Java: small refunds are approved automatically, larger ones wait for a staff team lead in the **Refund queue** (`/api/staff/*`, forwarded to the backend with the staff member's token). Customers see a customer view of refunds, never staff ids or internal limits.
4. Every turn is traced with OpenTelemetry (GenAI semantic conventions) and exported to Jaeger when it is running; traceparent propagates from the agent into the Java backend. Each answer carries `usage` (model calls, tokens, cost) and a `trace_id`.

Demo users (password-free, demo only): `anonymous` (public docs only); customers `alice bob carol dave erin frank`; staff `sam` (agent), `tina` and `karan` (team leads who can approve refunds).

## Repository map

```text
agent/src/tierzero/
  config.py            settings from environment variables (TZ_*, OLLAMA_HOST)
  kb/                  docs → chunks → embeddings; store, retrieve (hybrid + permission filter), rerank, rewrite
  agent/graph.py       the LangGraph graph and its nodes
  agent/prompts.py     every prompt
  agent/tools.py       MCP tool wrappers (one spec used live and in replay; staff tools sorted by name)
  agent/runtime.py     Agent: runs a turn, streams events, usage + tracing
  api.py               FastAPI app: login, chat SSE, confirm, history, staff proxy, evals, config, static UI
  telemetry.py         OpenTelemetry setup, spans, Usage callback
  evals/               retrieval eval, golden conversations + scorers, LLM judge, record/replay, runner
  cli.py               tierzero ingest | search | chat | rag-eval | eval | judge-eval
agent/tests/           pytest, no Docker or model needed
backend/src/main/java/dev/tierzero/backend/
  auth/                TokenService, Directory (users and scopes), SecurityConfig, demo login, /auth/me
  billing/             RefundPolicy, BillingService
  domain/              Models, Store (seeded synthetic data, reset)
  mcp/                 McpConfig (streamable HTTP transport copying Authorization into the MCP context), SupportTools, AuditLog
  api/StaffApi         staff refund decisions, /api/demo/reset
web/src/               App, Chat, Staff, Evals, About, Logo, api.ts
web/scripts/screenshots.mjs   regenerates docs/images from the live UI (puppeteer-core + local Chrome)
knowledge/             20 synthetic help docs with audience tags (one deliberately poisoned: public/community-tips.md)
evals/                 conversations.yaml (golden + attacks), cassettes/, baseline.json, RESULTS.md, JUDGE.md, RETRIEVAL.md
infra/                 docker-compose.yml
docs/                  SETUP, CONCEPTS, CONSOLE (UI + Jaeger walkthrough), ARCHITECTURE, SECURITY, REFERENCE, GLOSSARY
scripts/doctor.sh      prerequisite checker
```

## Commands

Everything goes through the Makefile (`make help` lists targets).

```bash
make doctor          # prerequisites and how to fix them
make setup           # agent/.venv (Python 3.12) with dev dependencies
make up              # Postgres + Jaeger
make ingest          # embed the knowledge base (only when it changed)
make build-backend   # backend/target/backend.jar (runs Java tests)
make web             # build the UI into web/dist
make backend         # terminal 1: Java backend + MCP server on 8091 (creates .env with a random signing key)
make api             # terminal 2: agent API + UI on http://localhost:8092
make chat AS=alice   # terminal chat instead of the UI
make down            # stop containers
```

Tests and evals:

```bash
make test            # Python unit tests (no Docker, no model)
make test-backend    # Java tests, including HTTP-level 401/403 checks
cd web && npm run build    # TypeScript typecheck + build
make eval-replay     # golden conversations replayed offline from evals/cassettes, compared with evals/baseline.json (what CI gates on)
make eval            # live run against everything; re-records cassettes and writes evals/RESULTS.md
make eval-accept     # replay and save the result as the new baseline
make rag-eval        # retrieval metrics; make judge-eval: LLM judge agreement
make screenshots     # refresh docs/images (needs everything running and Chrome)
```

CI (`.github/workflows/ci.yml`): Python tests, web build, Java tests, the replay eval gate, and a PR comment with the eval table. It fails on any regression against the baseline or any replay miss.

## Rules for changes

- **Synthetic data only.** No real company names, people, tickets, hostnames or credentials. Brightvault and the demo users are fictional.
- **No secrets in code.** The JWT key lives in `.env` (git-ignored, created by `make backend`). Never hardcode tokens or keys; read them from environment variables.
- **Identity comes from the token.** MCP tools must read the user from the token in the MCP transport context, never from tool arguments. Retrieval must filter by audience in SQL, not after the fact.
- **Customers never see internal data.** Anything returned to a customer goes through the customer view (`Refund.forCustomer()`, `customerNote`). Staff ids, internal limits and staff-only docs must not leak; the attack cases in `evals/conversations.yaml` check this.
- **Changing prompts, the graph, tools or retrieval changes recorded behaviour.** Run `make eval` live (needs everything running), check `evals/RESULTS.md`, then `make eval-accept`, and commit the new cassettes with the code. Otherwise CI's replay gate fails with replay misses.
- **Python dependencies are pinned** in `agent/requirements.lock` so recorded prompts stay byte-identical in CI. Update the lock when you change `agent/pyproject.toml`.
- **npm uses the public registry** (`web/.npmrc`). `web/package-lock.json` must contain only `registry.npmjs.org` URLs.
- Keep the docs in step with behaviour: commands in `docs/REFERENCE.md`, UI flows in `docs/CONSOLE.md`, security rules in `docs/SECURITY.md`. Refresh screenshots with `make screenshots` after UI changes.
- Mermaid in docs: short ids with quoted labels, no reserved words (`graph`, `end`, `subgraph`) as node ids, no `;` in sequence-diagram messages.
- Logo: only in the app (header, favicon, About), not at the top of READMEs or docs.

## Gotchas

- Build the backend jar before starting it; replacing the jar while it starts causes `NoClassDefFoundError`.
- Traces are exported only when Jaeger answers on 16686 at the moment you run `make api`, `make chat` or `make backend`.
- A refund confirmation pause shows in Jaeger as `tierzero.paused=true`, not as an error. That is intended.
- Each MCP tool call currently opens a new MCP session (several HTTP requests per call); one session per turn is a known next step.
- The 4B model is small: deterministic work (fetching account facts, picking invoices, grounding) is done in code, and the model only writes and classifies.

## Read more

| Topic | File |
|---|---|
| Install, corporate proxy and mirrors, model choice per Mac memory | [docs/SETUP.md](docs/SETUP.md) |
| RAG, LangGraph, MCP, evals explained from scratch | [docs/CONCEPTS.md](docs/CONCEPTS.md) |
| Web UI and Jaeger walkthrough with screenshots | [docs/CONSOLE.md](docs/CONSOLE.md) |
| Components, sequence diagrams, design decisions | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Threat model and where each rule is enforced | [docs/SECURITY.md](docs/SECURITY.md) |
| Commands, endpoints, MCP tools, settings | [docs/REFERENCE.md](docs/REFERENCE.md) |
| Terms | [docs/GLOSSARY.md](docs/GLOSSARY.md) |
