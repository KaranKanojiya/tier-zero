# Glossary

[Docs index](README.md) · [Project README](../README.md) · [Concepts](CONCEPTS.md)

Every term and technology used in Tier Zero, in plain words, with where it shows up.

**Sections:** [Support and the product](#support-and-the-product) · [AI and LLMs](#ai-and-llms) · [Retrieval (RAG)](#retrieval-rag) · [Agents](#agents) · [MCP and identity](#mcp-and-identity) · [Evals](#evals) · [Observability](#observability) · [Platform](#platform)

## Support and the product

| Term | What it means | In this project |
|---|---|---|
| **Tier zero** | The support tier before a human: self-service and assistants | the agent |
| **Brightvault** | The fictional cloud storage company the agent supports | all data is synthetic |
| **Hand-over / escalation** | Passing a conversation to a person | `handoff` step opens a ticket |
| **Chargeback** | A customer disputing a charge with their bank | Frank; never refunded |
| **Team lead approval** | A refund outside policy needs a senior person | Tina approves in the refund queue |
| **Audience** | Who may read a document: public, customer, business, staff | front matter on every document |

## AI and LLMs

| Term | What it means | In this project |
|---|---|---|
| **LLM** | Large language model: predicts text, used to read, decide and write | `qwen3:4b-instruct` |
| **Ollama** | Runs open models locally behind an HTTP API | chat and embeddings |
| **Structured output** | Making the model answer in a JSON schema | routing, invoice choice, grounding check, judge |
| **Tool calling** | The model asks the program to run a function and gets the result | staff lookups |
| **Context window** | How much text the model sees at once | 8k tokens |
| **Token** | The unit models read and write, roughly ¾ of a word | ~626 in + 78 out per conversation |
| **Grounding** | Making sure an answer is supported by evidence | the `check` step |
| **Hallucination** | A confident, unsupported answer | what the grounding check and `NOT_FOUND` prevent |
| **Prompt injection** | Text that tries to override the system's instructions, typed by a user (direct) or hidden in content (indirect) | attack suite, poisoned help page |

## Retrieval (RAG)

| Term | What it means | In this project |
|---|---|---|
| **RAG** | Retrieval-augmented generation: find relevant text, give it to the model with the question | excerpts in the specialist prompt |
| **Chunk** | A piece of a document small enough to retrieve precisely | one per `##` section, 72 in total |
| **Embedding** | Numbers representing a text's meaning; similar texts get similar numbers | `nomic-embed-text`, 768 numbers |
| **pgvector** | Postgres extension to store and search embeddings | `kb_chunks.embedding` |
| **HNSW** | A fast approximate nearest-neighbour index | pgvector index |
| **Iterative scan** | pgvector option to keep searching until enough rows pass a filter | permission-filtered search |
| **Full-text search** | Keyword search with stemming (`tsvector`, `tsquery`) | keyword half of hybrid |
| **Hybrid search** | Combining meaning (vectors) and exact words (keywords) | default retrieval |
| **RRF** | Reciprocal rank fusion: merge ranked lists by summing 1/(60 + rank) | keyword weight 0.5 |
| **Cross-encoder / reranker** | A model that reads the question and one passage together and scores the match | MiniLM over the top 20 |
| **Query rewriting** | Turning a follow-up ("and monthly?") into a standalone query | `kb/rewrite.py` |
| **Permission-aware retrieval** | Only searching what the asker may read | audience filter in SQL |
| **Hit@1, Recall@k, MRR** | First result relevant? share of relevant docs in the top k? 1/rank of the first relevant one | retrieval eval |

## Agents

| Term | What it means | In this project |
|---|---|---|
| **Agent** | A program where a model decides parts of what happens next | the support agent |
| **LangGraph** | A library for agent workflows as graphs of steps with shared state | `agent/graph.py` |
| **Router** | A step that classifies a message to pick the next step | `route` |
| **Specialist** | A step with a focused prompt for one area | billing, technical, account |
| **Interrupt** | Pausing a graph run until a human answers | refund confirmation |
| **Checkpointer** | Saves graph state after every step | Postgres; conversation memory |
| **Human in the loop** | A person approves before an action | customer confirms; team lead approves |

## MCP and identity

| Term | What it means | In this project |
|---|---|---|
| **MCP** | Model Context Protocol: a standard way for AI apps to call tools on servers | the backend's 8 tools |
| **Streamable HTTP** | MCP's HTTP transport | `/mcp` on the backend |
| **Spring AI** | Spring's AI library, including the MCP server | backend |
| **langchain-mcp-adapters** | Turns MCP tools into LangChain tools | agent |
| **JWT** | A signed token carrying who you are and what you may do | access tokens (HS256) |
| **Scope** | A permission in a token, e.g. `billing:read` | checked by every tool |
| **Token introspection** | Asking the issuer who a token belongs to | `/auth/me` |
| **Identity propagation** | Passing the user's identity through every hop | the user's token on each MCP call |
| **Transport context** | Per-request data an MCP server keeps from the HTTP request | holds the `Authorization` header |

## Evals

| Term | What it means | In this project |
|---|---|---|
| **Eval** | A repeatable measurement of AI behaviour | retrieval, conversations, judge |
| **Golden conversation** | A scripted conversation with known right behaviour | `evals/conversations.yaml` |
| **LLM-as-judge** | A model grading another model's answer against a reference | `evals/judge.py` |
| **Cohen's kappa** | Agreement beyond chance between two raters (1 = perfect) | judge vs labels: 0.937 |
| **False pass** | The judge calls a wrong answer correct | 1 of 18 for the small judge |
| **Record and replay** | Run once against real services, save the responses, re-run offline | `evals/replay.py` |
| **Baseline** | The accepted results CI compares with | `evals/baseline.json` |
| **Regression** | Something that used to pass and now fails | fails the CI gate |
| **Lock file** | Exact package versions, for reproducible installs | `agent/requirements.lock`, `web/package-lock.json` |

## Observability

| Term | What it means | In this project |
|---|---|---|
| **OpenTelemetry** | The standard for traces, metrics and logs | agent and backend |
| **Trace / span** | A trace is one request's journey; spans are its timed steps | one trace per turn |
| **traceparent** | The HTTP header that carries trace context between services | agent → backend |
| **OTLP** | OpenTelemetry's export protocol | to Jaeger on 4318 |
| **Jaeger** | A trace viewer | http://localhost:16686 |
| **GenAI semantic conventions** | Standard span attribute names for model calls | `gen_ai.usage.input_tokens` |

## Platform

| Term | What it means | In this project |
|---|---|---|
| **FastAPI** | Python web framework | agent API |
| **SSE** | Server-Sent Events: a server streams events over one HTTP response | chat stream |
| **Spring Boot** | Java application framework | backend |
| **React, TypeScript, Vite** | UI library, typed JavaScript, build tool | web UI |
| **Docker Compose** | Runs several containers from one file | Postgres, Jaeger |
| **puppeteer-core** | Drives an installed Chrome from code | `make screenshots` |
