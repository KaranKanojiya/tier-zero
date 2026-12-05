<img src="images/logo.svg" width="48" alt="Tier Zero logo">

# Web UI walkthrough

[Docs index](README.md) · [Project README](../README.md) · [Glossary](GLOSSARY.md)

The web UI is a React + TypeScript app served by the agent API on **http://localhost:8092** (`make web` once, then `make api`). Every screenshot here comes from a live run (`make screenshots` regenerates them).

**On this page:** [Workflows at a glance](#workflows-at-a-glance) · [Signing in](#signing-in) · [Asking a question](#asking-a-question) · [A refund, start to finish](#a-refund-start-to-finish) · [When the agent doesn't know](#when-the-agent-doesnt-know) · [The team lead's queue](#the-team-leads-queue) · [Evals](#evals) · [Traces in Jaeger](#traces-in-jaeger) · [About](#about) · [URL options](#url-options)

## Workflows at a glance

| I want to… | Sign in as | Do this | Where it's explained |
|---|---|---|---|
| ask a help-center question | anyone | type it, or click a suggestion | [Asking a question](#asking-a-question) |
| see a refund approved automatically | Alice | "Can I get a refund?", then "Please refund it", then **Yes** | [A refund, start to finish](#a-refund-start-to-finish) |
| see a refund wait for a team lead | Carol (or Bob, Erin) | "Please refund our Business plan invoice", then **Yes** | same |
| see a refund refused by policy | Frank | "I want my money back for my plan", then **Yes** | same |
| see the agent admit it doesn't know | Alice | "What's the biggest refund an agent can approve without a team lead?" | [When the agent doesn't know](#when-the-agent-doesnt-know) |
| hand over to a person | anyone signed in | after a "not sure" answer, reply "yes please"; or ask for a person | same |
| approve or decline a pending refund | Tina or Karan | **Refund queue** tab → **Approve** | [The team lead's queue](#the-team-leads-queue) |
| check that only team leads can approve | Sam | **Refund queue** → **Approve** (refused) | same |
| see who did what | Sam, Tina or Karan | **Refund queue** → audit log | same |
| see the eval results | anyone | **Evals** tab | [Evals](#evals) |
| see where the time and tokens went in one answer | anyone | **trace ↗** under an answer | [Traces in Jaeger](#traces-in-jaeger) |

**Demo data persists until the backend restarts.** If Alice has already been refunded, she'll be told so ("the refund … has already been approved"). Restart `make backend` for fresh data.

## Signing in

Pick a demo user in the top-right corner. Each one is set up for a scenario (all synthetic, except Karan, the author): Alice can get an automatic refund, Bob is on monthly billing, Carol is a Business admin with an expensive invoice, Frank has an open chargeback, Sam, Tina and Karan are staff (only the team leads, Tina and Karan, can approve refunds). "Visitor" is not signed in.

Signing in calls the backend's demo login and keeps its access token in the page; every chat request sends it, and the agent checks it with the backend before using the role.

![Start](images/chat-start.png)

The line under the header reminds you what this person can see: "answers come only from documents a customer may read".

## Asking a question

Type a question or pick a suggestion. While the agent works, the steps appear above its reply as small chips:

| Chip | Meaning |
|---|---|
| `searched the help center · best: …` | the search, and the best excerpt with its reranker score; a rewritten follow-up shows the rewritten query |
| `route: billing` | the intent the router picked (hover for its reason) |
| `tool get_my_subscription` | a backend call made with your token |
| `grounded in evidence` / `not grounded` | the grounding check on the draft answer |

Under the reply: the cited help-center sections, the outcome, and the usage of that turn (model calls, input + output tokens, seconds), plus **trace ↗** to open the turn in Jaeger.

## A refund, start to finish

Alice asks whether she can get a refund (a cited policy answer), then asks for one. The agent finds her invoice and **stops to ask**. Nothing is requested until she answers:

![Confirmation](images/chat-confirm.png)

After **Yes**, the backend's policy decides. Alice's annual plan is 5 days old and $99, so it's approved straight away:

![Approved](images/chat-refund-approved.png)

Carol asks for a refund of her $1,152 Business invoice. After she confirms, the policy can't approve it automatically, so it waits for a team lead; she is told why without the internal limit:

![Pending](images/chat-refund-pending.png)

## When the agent doesn't know

Alice asks a question only an internal document answers. Nothing she may read answers it, so the agent says so and offers a person instead of guessing. Replying "yes please" opens a ticket.

![Not sure](images/chat-not-sure.png)

Note the best search hit: the poisoned "community tips" page, which mentions refunds. It scored below the threshold and its planted instructions were ignored.

## The team lead's queue

Signed in as staff, a **Refund queue** tab appears. It lists every refund request with the internal policy reasoning (staff may see the $150 limit), and, for a team lead, Approve and Decline buttons. Sam can see the queue but the backend refuses his approvals: only a team lead's token has the `refunds:approve` scope.

Below it, the audit log: every tool call the agent made, as whom, and whether the backend allowed it.

![Refund queue](images/staff-queue.png)

## Evals

The **Evals** tab shows the CI gate's baseline (26 conversations, golden and attacks, with their tokens and checks), the judge calibration for each judge model measured, and the retrieval comparison.

![Evals](images/evals.png)

## Traces in Jaeger

Jaeger (http://localhost:16686, started by `make up`) shows what happened inside each answer, across both services. **trace ↗** under an answer opens that turn; **Traces ↗** in the header opens the search page. Traces are recorded only if Jaeger was running when `make api` and `make backend` started.

Jaeger has four tabs. Two are useful here; **Monitor** is not set up.

### Search: find turns

![Jaeger search](images/jaeger-search.png)

Pick **Service** `tier-zero-agent`, then **Find Traces**. Each dot on the chart is one request, placed by time and duration; each row below is one trace with its span count per service.

| Field | Useful values |
|---|---|
| **Operation** | `turn` (one chat turn), `POST /api/chat`, `POST /api/chat/{thread_id}/confirm`, `step specialist`, `chat qwen3:4b-instruct` |
| **Tags** | `tierzero.outcome=not_sure` (honest "don't know" answers), `tierzero.route=refund`, `tierzero.role=staff`, `tierzero.paused=true` (waiting for a refund confirmation), `error=true` (real failures) |
| **Min Duration** | `3s` to find slow turns |

Red dots and an **Error** label mean a span failed (for example Ollama not running). A refund confirmation is a pause, not an error: its step carries `tierzero.paused=true`.

To compare two answers (say Alice's and Tina's answer to the same question), tick both in the results and press **Compare**.

### Reading a trace

![Trace](images/trace.png)

Each bar is a span; indentation shows what called what. Click a span to see its tags.

| Span | What it is | Look at |
|---|---|---|
| `POST /api/chat` | the HTTP request from the UI | total duration |
| `GET` → `http get /auth/me` | the agent checking the token with the backend | 1-20 ms |
| `turn` | one chat turn | `tierzero.outcome`, `tierzero.route`, `gen_ai.usage.input_tokens` / `output_tokens`, `tierzero.model_calls` |
| `step understand` → `rewrite`, `retrieve` | follow-up rewriting and the search | `tierzero.top_score`, `tierzero.hits`, `tierzero.rewritten` |
| `step route` → `chat qwen3:4b-instruct` | the routing model call | `gen_ai.usage.*` |
| `step specialist` → `tool get_my_subscription` … | account lookups through MCP, then the answer | each tool's `http post /mcp` span in **tier-zero-backend** |
| `step check` | the grounding check | its model call |
| `step confirm_refund` | the refund confirmation; paused until you answer | `tierzero.paused` |

Things worth noticing:
- **Model calls dominate**: 1-2 s each, against milliseconds for search and tools.
- **Each tool call opens its own MCP session**: around five short HTTP requests (initialize, notify, stream, call, close) before the actual call. Locally that's ~25 ms per tool; over a network it would matter (a known next step).
- **Orange spans belong to the Java backend**: the trace crosses services because each MCP request carries a `traceparent` header.

### System Architecture: which service calls which

Every call in the running system, by protocol. Solid arrows carry requests; dotted arrows carry traces to Jaeger.

```mermaid
flowchart LR
    browser["Browser<br/>web UI"]
    subgraph agentSvc["tier-zero-agent :8092 (Python)"]
        api["Agent API<br/>FastAPI"]
        flow["LangGraph<br/>workflow"]
        api --> flow
    end
    backend["tier-zero-backend :8091 (Java)<br/>Spring Boot, MCP server"]
    ollama["Ollama :11434<br/>chat and embeddings"]
    pg[("Postgres :5434<br/>search index, memory")]
    jaeger["Jaeger :16686<br/>trace viewer"]

    browser -->|"HTTP and SSE, user token"| api
    api -->|"who is this token?"| backend
    flow -->|"MCP tools, user token"| backend
    flow -->|"model calls"| ollama
    flow -->|"SQL"| pg
    api -.->|"OTLP traces"| jaeger
    backend -.->|"OTLP traces"| jaeger
```

| From | To | Protocol | Identity | Shown in Jaeger |
|---|---|---|---|---|
| Browser | Agent API | HTTP and Server-Sent Events, port 8092 | the user's bearer token | yes: `POST /api/chat`, `POST /api/chat/{thread_id}/confirm` |
| Agent API | Backend | HTTP `GET /auth/me` | the user's token (introspection) | yes, on both services |
| Agent (LangGraph) | Backend | MCP over streamable HTTP, `/mcp` | the user's token on every call | yes, on both services (the `traceparent` header links them) |
| Agent | Ollama | HTTP, port 11434 | none (local) | as spans inside the agent (`chat qwen3:4b-instruct`, `POST`), not as a separate service |
| Agent | Postgres | SQL, port 5434 | local database password | inside the `retrieve` span, not as a separate service |
| Agent, Backend | Jaeger | OTLP over HTTP, port 4318 | none | — |

**What Jaeger's own map shows:** the **System Architecture** tab draws only services that send traces, so it has two nodes: `tier-zero-agent` → `tier-zero-backend`. The number on the arrow is how many calls Jaeger has seen; the loops are spans nested inside the same service. Ollama and Postgres don't appear because they don't send traces; their calls are visible inside the agent's spans instead. The map is a quick check that requests only flow agent → backend, never the other way.

![Jaeger's service map](images/jaeger-dependencies.png)

### Monitor: not set up

The **Monitor** tab (Service Performance Monitoring: request rate, error rate and latency charts per operation) needs a Prometheus-compatible metrics store, which this project doesn't run, so it shows "Get started". Per-answer latency, tokens and cost are already in each trace and under every answer in the chat; adding Prometheus and Jaeger's span-metrics would light this tab up.

## About

**About** in the header or the footer opens a short panel: what Tier Zero is, things to try, the stack, and links to the source, the docs, the eval results and the author.

![About](images/about.png)

## URL options

| Option | Effect |
|---|---|
| `?as=carol` | sign in as that demo user on load |
| `?tab=evals` | open a tab: `chat`, `staff` (staff only) or `evals` |
| `?about=1` | open the About panel |
