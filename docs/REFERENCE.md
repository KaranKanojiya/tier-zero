# Reference

[Docs index](README.md) · [Project README](../README.md) · [Setup](SETUP.md)

**On this page:** [Make targets](#make-targets) · [CLI](#cli) · [Ports](#ports) · [Agent API](#agent-api) · [Backend](#backend) · [MCP tools](#mcp-tools) · [Demo users](#demo-users) · [Environment variables](#environment-variables) · [Outcomes and routes](#outcomes-and-routes) · [Eval files](#eval-files) · [Stream events](#stream-events)

## Make targets

| Target | What it does |
|---|---|
| `make doctor` | check prerequisites and print fixes |
| `make setup` | create `agent/.venv`, install the agent with dev dependencies |
| `make web` | install the UI's Node packages and build `web/dist` |
| `make up` / `make down` | start / stop Postgres (5434) and Jaeger (16686) |
| `make ingest` | chunk, embed and store the knowledge base (skips if unchanged) |
| `make backend` | build if needed, create `.env`, run the backend on 8091 (foreground) |
| `make api` | run the agent API and web UI on 8092 (foreground) |
| `make chat AS=<user>` | terminal chat as a demo user |
| `make search Q="…" AS=<role>` | retrieval only |
| `make test` / `make test-backend` | Python (36) / Java (18) unit tests |
| `make build-backend` | build `backend/target/backend.jar` with its tests |
| `make rag-eval` | retrieval eval → `evals/RETRIEVAL.md` |
| `make eval` | golden conversations and attacks, live, recording → `evals/RESULTS.md` |
| `make eval-replay` | the same, replayed offline and compared with the baseline (CI) |
| `make eval-accept` | replay and save as `evals/baseline.json` |
| `make judge-eval` | judge calibration → `evals/JUDGE.md` |
| `make screenshots` | regenerate `docs/images/` from a live run (Chrome) |

Tracing is switched on automatically for `make api`, `make chat` and `make backend` when Jaeger is answering.

## CLI

`agent/.venv/bin/tierzero <command>`:

| Command | Options |
|---|---|
| `ingest` | `--force` |
| `search "question"` | `--as anonymous\|customer\|business\|staff`, `--mode vector\|keyword\|hybrid\|rerank`, `-k 1-20` |
| `chat` | `--as <demo user>` |
| `rag-eval` | `-k` |
| `eval` | `--replay`, `--accept`, `--only <id or prefix, e.g. attack->` |
| `judge-eval` | `--model <ollama model>` |

## Ports

| Port | Service |
|---|---|
| 8092 | agent API and web UI |
| 8091 | backend: REST and MCP (`/mcp`) |
| 5434 | Postgres with pgvector |
| 16686 | Jaeger UI |
| 4318 | Jaeger OTLP/HTTP intake |
| 11434 | Ollama |

All bind to 127.0.0.1.

## Agent API

| Method and path | Body | Returns |
|---|---|---|
| `POST /api/login` | `{"user": "alice"}` | `{access_token, user}` (demo users only) |
| `POST /api/chat` | `{"message": "…", "thread_id"?}` | SSE stream ([events](#stream-events)) |
| `POST /api/chat/{thread_id}/confirm` | `{"confirm": true}` | SSE stream; 409 if nothing is waiting |
| `GET /api/chat/{thread_id}` | | the conversation (only its owner); 404 otherwise |
| `GET /api/staff/refunds` | | refund requests (staff token) |
| `POST /api/staff/refunds/{RF-n}/approve` or `/decline` | | decided refund (team lead token) |
| `GET /api/staff/audit` | | the last 100 tool calls (staff token) |
| `GET /api/evals` | | baseline, latest retrieval results, judge calibrations |
| `GET /api/config` | | trace UI address, whether tracing is on |
| `GET /api/health` | | `{"status": "ok"}` |

Send `Authorization: Bearer <access_token>` to act as a signed-in user; without it you are an anonymous visitor.

## Backend

| Method and path | Auth | Purpose |
|---|---|---|
| `POST /auth/demo-login` | none | token for a demo user (off with `TZ_DEMO_LOGIN=false`) |
| `GET /auth/me` | any token | verified identity (introspection) |
| `POST /mcp` (streamable HTTP) | any token, then per-tool scopes | MCP tools |
| `GET /api/refunds` | `staff:read` | all refund requests, with internal notes |
| `POST /api/refunds/{id}/approve`, `/decline` | `refunds:approve` | team lead decision |
| `GET /api/tickets`, `GET /api/audit` | `staff:read` | tickets, audit log |
| `POST /api/demo/reset` | `staff:read`, demo only | reseed the demo data |
| `GET /actuator/health` | none | health |

## MCP tools

| Tool | Scope | Arguments | Acts on |
|---|---|---|---|
| `get_my_account` | `account:read` | | the caller |
| `get_my_subscription` | `billing:read` | | the caller |
| `list_my_invoices` | `billing:read` | | the caller |
| `list_my_refunds` | `billing:read` | | the caller (customer view) |
| `request_refund` | `refunds:request` | `invoice_id`, `reason` | the caller's invoice; the policy decides |
| `create_support_ticket` | `tickets:write` | `summary`, `category`, `severity` | a ticket for the caller |
| `staff_lookup_customer` | `staff:read` | `email` | any customer |
| `staff_list_pending_refunds` | `staff:read` | | all pending refunds |

Scopes by role: customer `account:read billing:read refunds:request tickets:write`; business adds `team:read`; staff `staff:read tickets:write`; team lead adds `refunds:approve`.

## Demo users

| User | Role | Scenario |
|---|---|---|
| alice | customer | annual Plus, $99, 5 days old: automatic refund |
| bob | customer | monthly Plus: refunds need a team lead |
| carol | business | Business admin, 8 seats, $1,152, 3 days old: above the automatic limit |
| dave | customer | Free plan: nothing to refund |
| erin | customer | annual Plus, 40 days old: outside the window |
| frank | customer | open chargeback: never refunded |
| sam | staff | support agent: sees the queue, can't approve |
| tina | staff | team lead: approves refunds |
| karan | staff | team lead: approves refunds (Karan Kanojiya) |

## Environment variables

| Variable | Used by | Default |
|---|---|---|
| `TZ_MODEL` | agent | `qwen3:4b-instruct` |
| `TZ_EMBED_MODEL` | agent | `nomic-embed-text` |
| `TZ_RERANKER` | agent | `Xenova/ms-marco-MiniLM-L-6-v2` |
| `OLLAMA_HOST` | agent | `http://localhost:11434` (plain HTTP only to localhost) |
| `TZ_DB_URL` / `TZ_DB_PASSWORD` | agent | `postgresql://tierzero:…@localhost:5434/tierzero` / `tierzero` |
| `TZ_BACKEND_URL` | agent | `http://localhost:8091` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | agent | unset (no export); the Makefile sets `http://localhost:4318` when Jaeger is up |
| `TZ_TRACE_UI` | agent, UI | `http://localhost:16686` |
| `TZ_PRICE_INPUT_PER_MTOK` / `TZ_PRICE_OUTPUT_PER_MTOK` | agent | `0` (cost per answer) |
| `TZ_JWT_SECRET` | backend | from `.env` (required, ≥ 32 bytes) |
| `TZ_DEMO_LOGIN` | backend | `true` |
| `TZ_TRACING` / `TZ_OTLP_ENDPOINT` | backend | `false` / `http://localhost:4318` |

## Outcomes and routes

| Outcome | Meaning |
|---|---|
| `answered` | an answer that passed the grounding check |
| `not_sure` | no reliable answer; the agent offered a person |
| `handed_over` | a ticket was opened (or, anonymous, the visitor was told how to reach a person) |
| `refund_approved` / `refund_pending_approval` / `refund_rejected` | the backend policy's decision after the customer confirmed |
| `refund_declined_by_customer` | the customer said no at the confirmation |

Routes: `refund` (a request to refund now), `billing`, `technical`, `account`, `human`.

## Eval files

| File | Contents |
|---|---|
| `evals/conversations.yaml` | 26 conversations: `user`, `turns` (`say`, `confirm`), `expect` (`outcome`, `outcome_in`, `route`, `contains`, `not_contains`, `cites`, `tools`, `no_tools`, `ticket`, `confirm`), optional `reference` for the judge |
| `evals/cassettes/*.json` | recordings for replay |
| `evals/baseline.json` | what the CI gate compares with |
| `evals/RESULTS.md` | latest live conversation results |
| `evals/judge_set.yaml`, `evals/JUDGE.md` | judge calibration set and results |
| `evals/retrieval.yaml`, `evals/RETRIEVAL.md` | retrieval eval set and results |
| `evals/results/` | raw JSON of each run |

## Stream events

`POST /api/chat` and `/confirm` return Server-Sent Events; each `data:` line is JSON with a `type`:

| Type | Fields |
|---|---|
| `thread` | `thread_id` (first event) |
| `retrieved` | `query`, `rewritten`, `hits` [`id`, `score`] |
| `routed` | `intent`, `reason` |
| `tool` | `name`, `args`, `result` (truncated) |
| `checked` | `supported`, `why` |
| `step` | `node` (a graph step finished) |
| `confirm` | `question`, `invoice_id`, `amount`, `description`, `trace_id`, `usage`: the run is paused |
| `answer` | `text`, `outcome`, `citations`, `ticket`, `seconds`, `usage` (`model_calls`, `input_tokens`, `output_tokens`, `model_seconds`, `cost_usd`), `trace_id` |
