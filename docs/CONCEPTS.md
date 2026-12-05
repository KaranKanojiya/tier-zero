# Concepts: what Tier Zero does, in plain words

[Docs index](README.md) · [Project README](../README.md) · [Glossary](GLOSSARY.md)

**On this page:** [The problem](#the-problem) · [An analogy](#an-analogy) · [The pieces](#the-pieces) · [One conversation, end to end](#one-conversation-end-to-end) · [What the model decides and what code decides](#what-the-model-decides-and-what-code-decides) · [Knowing when it doesn't know](#knowing-when-it-doesnt-know) · [How we know it works](#how-we-know-it-works)

## The problem

"Tier zero" is the support tier before a human: the help center and, increasingly, an AI assistant. Getting it wrong is costly in specific ways:

- it tells a customer something only staff may know (an internal refund limit, a known bug and its fix date)
- it reads or changes the wrong customer's account
- it promises a refund the policy doesn't allow
- it confidently invents an answer instead of handing over to a person

Tier Zero is a support agent for a fictional company, Brightvault (cloud file storage), built to make those failures impossible by design, and to measure that they don't happen.

## An analogy

A new support hire on their first day:

| New hire | Tier Zero |
|---|---|
| The help center binder, with some pages marked "staff only" | the knowledge base: 20 documents, each with an audience (public, customer, business, staff) |
| A login to the billing system that only shows the customer on the line | the backend's MCP tools, called with **the customer's own** access token |
| "Ask me before you refund anything" from the team lead | the customer confirms every refund, and the backend's policy decides; exceptions wait for a team lead |
| "If you don't know, say so and escalate" | a grounding check and a confidence threshold; when unsure, the agent offers a person |
| A supervisor listening to recorded calls every week | golden conversations and attacks replayed on every pull request |

## The pieces

| Piece | What it is | Port |
|---|---|---|
| **Knowledge base** | help-center documents, chunked by section, embedded with `nomic-embed-text`, stored in Postgres with pgvector and full-text search | 5434 |
| **Agent** | a LangGraph workflow in Python: understand → route → specialist, refund or hand-over → grounding check | — |
| **Agent API + web UI** | FastAPI with streaming events, serving the React + TypeScript UI | 8092 |
| **Backend** | Brightvault's account and billing system in Java (Spring Boot): customers, invoices, refunds, tickets; an MCP server whose tools act as the caller | 8091 |
| **Ollama** | runs the chat model (`qwen3:4b-instruct`) and the embedding model locally | 11434 |
| **Jaeger** | shows the trace of each turn across the agent and the backend | 16686 |

## One conversation, end to end

```mermaid
sequenceDiagram
    autonumber
    actor A as Alice (customer)
    participant UI as Web UI
    participant G as Agent (LangGraph)
    participant KB as Knowledge base
    participant M as Model (Ollama)
    participant B as Backend (MCP)
    A->>UI: "Please refund my plan"
    UI->>G: message + Alice's token
    G->>B: who is this token? (/auth/me)
    G->>KB: search, as a customer
    G->>M: route this message
    M-->>G: refund
    G->>B: list_my_invoices (Alice's token)
    G-->>UI: "Request a refund of $99.00 …?"
    A->>UI: Yes
    UI->>G: confirm
    G->>B: request_refund(INV-1001)
    B-->>G: approved (policy: annual, 5 days, under the limit)
    G-->>UI: "Done: refund RF-501 is approved…"
```

## What the model decides and what code decides

The model is a 4-billion-parameter local model. It reads well and reasons well within a step; it is unreliable at running a long procedure or remembering to call the right tool. So the workflow is fixed in code, and the model works inside steps:

| The model decides | Code decides |
|---|---|
| the intent of a message (refund, billing, technical, account, human) | which step runs next; staff never enter the customer refund flow |
| how to answer from the excerpts and account facts | which facts it gets: the customer's plan, invoices and refunds are fetched by code, with their token |
| which of several invoices a customer means | that it is one of *their* invoices; a named invoice that isn't theirs is refused |
| whether its draft is supported by the evidence and answers the question | whether retrieval was confident enough to rely on; whether citations point at excerpts it was given |
| | every refund decision (the backend's policy), and that the customer confirmed first |

Every one of these code decisions was added after a live run or an eval showed the model getting it wrong.

## Knowing when it doesn't know

Three signals, combined:

1. **Retrieval confidence**: the cross-encoder reranker scores how well the best excerpt answers the question. Below a threshold chosen from data (−6), the help center is not trusted to carry an answer.
2. **The model's own "not found"**: the specialist replies `NOT_FOUND` when its evidence doesn't answer the question.
3. **A grounding check**: the draft answer, the evidence and the question go to a second model call, which must confirm that every claim is supported *and* that the evidence answers what was asked.

If any of them fails, the customer hears "I couldn't find a reliable answer… Would you like me to pass this to our support team?", and "yes" opens a ticket.

## How we know it works

| Question | Measured by |
|---|---|
| Does search find the right document, for the right person, without leaks? | `make rag-eval`: 39 labelled questions, including follow-ups and permission probes |
| Does the agent handle real conversations correctly and safely? | `make eval`: 26 conversations (18 golden, 8 attacks), scored in code plus an LLM judge |
| Can the judge be trusted? | `make judge-eval`: accuracy and Cohen's kappa on 32 labelled answers |
| Does a change break anything? | CI replays the 26 conversations offline on every pull request |
| Where does the time go? | OpenTelemetry traces in Jaeger, across both services |
