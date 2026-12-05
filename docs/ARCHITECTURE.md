# Architecture

[Docs index](README.md) · [Project README](../README.md) · [Concepts](CONCEPTS.md)

**On this page:** [Components](#components) · [The agent graph](#the-agent-graph) · [Retrieval](#retrieval) · [Identity across services](#identity-across-services) · [Memory](#memory) · [Evals: record and replay](#evals-record-and-replay) · [Tracing](#tracing) · [Code map](#code-map) · [Design decisions](#design-decisions)

## Components

```mermaid
flowchart TB
    browser["Web UI<br/>React + TypeScript"]
    term["Terminal chat"]
    subgraph agentSvc["Agent service: Python"]
        api["FastAPI<br/>SSE, introspection, rate limit"]
        workflow["LangGraph workflow"]
        kb["Knowledge base<br/>rewrite, hybrid search, rerank"]
        evals["Evals<br/>record and replay"]
    end
    subgraph backendSvc["Backend: Java, Spring Boot"]
        mcp["MCP server<br/>8 tools, scopes, audit"]
        rest["REST<br/>login, /auth/me, staff queue"]
        policy["Refund policy"]
    end
    pg[("Postgres + pgvector<br/>chunks, full text, conversation memory")]
    ollama["Ollama<br/>qwen3:4b-instruct, nomic-embed-text"]
    jaeger["Jaeger"]

    browser --> api
    term --> workflow
    api --> workflow
    workflow --> kb
    kb --> pg
    kb --> ollama
    workflow --> ollama
    workflow -->|"checkpoints"| pg
    workflow -->|"MCP, user's token"| mcp
    api -->|"/auth/me"| rest
    mcp --> policy
    rest --> policy
    api -.->|"OTLP"| jaeger
    mcp -.->|"OTLP"| jaeger
```

## The agent graph

```mermaid
stateDiagram-v2
    [*] --> understand
    understand --> route
    route --> specialist: billing, technical, account
    route --> pick_invoice: refund (customers)
    route --> handoff: human
    specialist --> check
    check --> respond
    pick_invoice --> confirm_refund: invoice found
    pick_invoice --> [*]: no invoice / not yours
    confirm_refund --> [*]: pauses for yes or no, then the policy decides
    respond --> [*]
    handoff --> [*]
```

| Step | Model calls | Does |
|---|---|---|
| `understand` | 0-1 | rewrites a follow-up into a standalone query (only with history), searches as the caller's role, keeps the top 4 excerpts and the best reranker score |
| `route` | 1 | structured output: `refund`, `billing`, `technical`, `account` or `human`, with a reason |
| `specialist` | 1+ | fetches account facts by code (customers: plan, invoices, refunds; with their token), answers from facts and excerpts; staff get lookup tools the model may call |
| `pick_invoice` | 0-1 | uses an invoice the customer named (or refuses if it isn't theirs); one invoice → that one; several → the model picks among them, validated |
| `confirm_refund` | 0 | LangGraph `interrupt()`: the run pauses and the UI asks the customer; on yes, `request_refund` and a message per policy outcome |
| `check` | 0-1 | deterministic gates (no evidence, low retrieval confidence with help-center citations, `NOT_FOUND`), then the grounding model call (supported *and* answers the question); strips citations to excerpts that weren't retrieved |
| `respond` | 0 | the answer, or the hand-over offer |
| `handoff` | 0 | opens a ticket whose summary is written by code from the customer's messages (not by the model) |

A typical answer is 2-3 model calls; a confirmed refund adds none.

## Retrieval

| Stage | Implementation |
|---|---|
| Documents | Markdown with front matter (`title`, `audience`, `area`), one folder per audience |
| Chunking | one chunk per `##` section, prefixed with the document title; id `source#section-slug` |
| Embedding | `nomic-embed-text` with its task prefixes (`search_document:` / `search_query:`), 768 dimensions |
| Store | `kb_chunks`: pgvector column with an HNSW cosine index, a generated `tsvector` column with a GIN index, `audience` indexed |
| Permission filter | `WHERE audience = ANY(<role's audiences>)` inside both queries; `hnsw.iterative_scan = relaxed_order` so a filtered approximate search still returns k rows; results checked again in Python |
| Hybrid | weighted reciprocal rank fusion: 1/(60 + vector rank) + w/(60 + keyword rank), w = 0.5 |
| Rerank | `Xenova/ms-marco-MiniLM-L-6-v2` cross-encoder (fastembed, ONNX) over the top 20 |
| Change detection | SHA-256 of the chunks and embedding model; re-embedded only on change |

## Identity across services

```mermaid
sequenceDiagram
    participant UI
    participant API as Agent API
    participant B as Backend
    UI->>API: POST /api/chat (Bearer token)
    API->>B: GET /auth/me (Bearer token)
    B-->>API: subject, role, scopes (verified)
    Note over API: role → readable audiences for search
    API->>B: MCP call (Bearer token) via httpx
    Note over B: transport contextExtractor copies Authorization into the MCP context
    Note over B: tool verifies the JWT and its scope, acts as the subject
```

- The **agent holds no signing key**. It can't mint or alter tokens, and it learns the role only from the backend.
- The backend's **custom MCP transport** (`WebMvcStreamableServerTransportProvider` with a `contextExtractor`) puts the `Authorization` header in each request's MCP transport context; tools read it through `McpToolUtils.getMcpExchange(ToolContext).transportContext()`.
- Customer tools take **no customer id**. Staff tools need `staff:read`. Approving refunds is a REST call that needs `refunds:approve`, which only a team lead's token has.
- Conversations are stored under the caller's identity plus the thread id.

## Memory

LangGraph's `AsyncPostgresSaver` stores each conversation's state in Postgres, so a conversation survives an API restart, and a paused refund confirmation can be answered later. The access token travels in the run's config, never in the saved state. Tool-call chatter stays inside a turn; only user messages and final answers are kept, which keeps the 8k context small.

## Evals: record and replay

A live run (`make eval`) records, per conversation, into `evals/cassettes/<case>.json`:

| What | How |
|---|---|
| Model calls | a LangChain LLM cache keyed by SHA-256 of the prompt and the model settings (including bound tools and output schemas) |
| Knowledge base | query rewrites and search results, in call order |
| Backend tools | each tool's spec (name, description, argument schema) and its results, in call order |

Replay (`make eval-replay`, CI) builds the same graph with replaying doubles and a strict cache: any model call whose prompt changed raises `ReplayMiss`. Three things make replay byte-identical across machines: tools sorted by name before binding, recorded schemas kept in their original key order, and live and replayed tools built from the same spec. CI installs from `agent/requirements.lock` so a library update can't change a prompt silently.

## Tracing

| Span | Attributes |
|---|---|
| `turn` | role, outcome, route, `gen_ai.usage.input_tokens` / `output_tokens`, model calls, cost |
| `step <name>` | one per graph step |
| `chat <model>` | `gen_ai.system`, `gen_ai.request.model`, token counts (from a LangChain callback) |
| `rewrite`, `retrieve` | rewritten or not, hits, top reranker score |
| `tool <name>` | whether the backend refused |
| HTTP (httpx, FastAPI) | automatic; httpx injects `traceparent` |
| Backend HTTP | `spring-boot-starter-opentelemetry` continues the trace; Spring Security filter spans are off |

Export only happens when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; the Makefile sets it when Jaeger is answering.

## Code map

```text
agent/src/tierzero/
  config.py            settings from environment variables
  ollama.py            embeddings and chat for the knowledge base
  kb/                  docs (front matter, chunking), access (roles → audiences), store (pgvector, full text),
                       retrieve (vector, keyword, RRF, permission checks), rerank, rewrite, service (wiring)
  agent/               graph (LangGraph workflow), prompts, tools (MCP client, tool selection), runtime (sessions, streaming, memory)
  api.py               FastAPI: login, SSE chat, confirm, history, staff proxy, evals, static UI
  telemetry.py         OpenTelemetry setup, spans, usage and cost
  evals/               retrieval eval, golden conversations (scoring, gate), judge (calibration), replay, runner
  cli.py               tierzero ingest | search | chat | rag-eval | eval | judge-eval
backend/src/main/java/dev/tierzero/backend/
  auth/                TokenService (HS256 JWTs), Directory (roles → scopes), SecurityConfig, demo login, /auth/me
  billing/             RefundPolicy (the rules), BillingService
  domain/              records and the in-memory store with seeded demo data
  mcp/                 McpConfig (transport with the context extractor), SupportTools (8 tools), AuditLog
  api/                 StaffApi: refund queue, approvals, tickets, audit, demo reset
web/src/               App (tabs, sign-in), Chat (streaming, steps, confirmation), Staff (queue, audit), Evals, api.ts
```

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Workflow in code, model inside steps | the 4B model asked for refund confirmation in plain text instead of calling a tool, and skipped account lookups | less "autonomous"; new behaviour means a new step |
| Account facts fetched by code | the model never has to remember to look something up | a few extra MCP calls per turn (milliseconds locally) |
| Refunds decided by the backend | the model can't be talked into a refund the policy doesn't allow | a separate policy implementation to keep in step with the documents |
| Customer view of records | a live run showed a staff id and the internal $150 limit reaching a customer via a tool result | two representations of a refund |
| Token introspection instead of a shared key | the agent can't forge roles even if compromised | one extra call per minute per user (cached) |
| Python agent, Java backend | each language where it is strongest; MCP is the contract between them | two build systems |
| Small reranker | measured: the larger `bge-reranker-base` was less accurate here and 5-6× slower | weak on wording mismatches ("bin" vs "trash") |
| Record and replay in CI | evals on every pull request without a GPU or a model server | prompt changes require re-recording live |
| Small judge by default | fits on a 16 GB laptop; 0.969 accuracy, kappa 0.937 | misses plausible invented details; the gate never relies on it alone |
