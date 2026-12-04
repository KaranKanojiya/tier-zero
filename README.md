# Tier Zero

**An AI support agent that only answers from what the customer is allowed to see, and knows when to hand over to a person.**

<table>
  <tr>
    <td><b>Stack</b></td>
    <td>
      <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">&nbsp;&nbsp;
      <img alt="Java 21" src="https://img.shields.io/badge/Java-21-ED8B00?logo=openjdk&logoColor=white">&nbsp;&nbsp;
      <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-planned-3178C6?logo=typescript&logoColor=white">&nbsp;&nbsp;
      <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
    </td>
  </tr>
  <tr>
    <td><b>AI</b></td>
    <td>
      <img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-planned-1C3C3C?logo=langchain&logoColor=white">&nbsp;&nbsp;
      <img alt="MCP" src="https://img.shields.io/badge/MCP-planned-111111?logo=modelcontextprotocol&logoColor=white">&nbsp;&nbsp;
      <img alt="Ollama qwen3:4b-instruct" src="https://img.shields.io/badge/Ollama-qwen3%3A4b--instruct-000000?logo=ollama&logoColor=white">&nbsp;&nbsp;
      <img alt="Cross-encoder reranker" src="https://img.shields.io/badge/Reranker-cross--encoder-FF6F00?logo=onnx&logoColor=white">
    </td>
  </tr>
  <tr>
    <td><b>Data</b></td>
    <td>
      <img alt="PostgreSQL pgvector" src="https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&logoColor=white">&nbsp;&nbsp;
      <img alt="Hybrid search" src="https://img.shields.io/badge/Search-hybrid%20%2B%20permissions-555555">
    </td>
  </tr>
  <tr>
    <td><b>Project</b></td>
    <td>
      <img alt="License MIT" src="https://img.shields.io/badge/License-MIT-blue">
    </td>
  </tr>
</table>

> **Status: work in progress.** Phase 1 (knowledge base, permission-aware retrieval, retrieval eval) is built and measured. Next: the Java MCP backend and the LangGraph agent. See [Roadmap](#roadmap).

## What it is

Tier Zero is the first line of support for **Brightvault**, a fictional cloud file storage company: plans, sync, sharing, billing, refunds. Everything about the company is synthetic and written for this project.

It is built around the problems real support agents get wrong:

| Problem | How Tier Zero handles it |
|---|---|
| Answering from documents the customer must not see (internal refund limits, known bugs, verification steps) | every document has an audience (`public`, `customer`, `business`, `staff`); the caller's role filters retrieval **inside the SQL query**, and results are checked again after it |
| Follow-up questions ("and for monthly ones?") that mean nothing to a search index | the question is rewritten into a standalone query using the conversation |
| Vector search ranking a near miss first | hybrid search (pgvector + Postgres full-text, weighted reciprocal rank fusion), then a **cross-encoder reranker** reorders the top 20 |
| Confidently answering what the documents don't cover | the reranker's score is measured as a "do I actually know this?" signal, and the threshold for handing over is chosen from data |

## Retrieval results

Measured on 39 labelled questions ([`evals/retrieval.yaml`](evals/retrieval.yaml)), phrased the way customers, admins and agents ask: direct questions, paraphrases, follow-ups that need the conversation, and **permission probes** where the answer exists only in a document above the asker's access. Full results: [`evals/RETRIEVAL.md`](evals/RETRIEVAL.md).

| Method | Hit@1 | Recall@5 | MRR | Leaks | Time per query |
|---|---|---|---|---|---|
| Vector only | 0.853 | 0.971 | 0.912 | 0 | 13 ms |
| Keyword only | 0.765 | 0.941 | 0.848 | 0 | 1 ms |
| Hybrid (keyword weight 0.5) | 0.824 | 0.971 | 0.887 | 0 | 17 ms |
| **Hybrid + reranker** (default) | **0.882** | **1.0** | **0.934** | **0** | 158 ms |

- **No leaks:** across all methods and all 7 permission probes, nothing above the asker's access was retrieved.
- **The reranker earns its 140 ms:** hit@1 goes from 0.824 to 0.882 and every relevant document lands in the top 5.
- **Query rewriting is what makes follow-ups confident.** It rarely changes which document comes first, but the reranker's confidence that it answers the question rises sharply: follow-ups that are both right and confident go from **1 in 4 to 3 in 4**.
- **A bigger reranker was worse.** `BAAI/bge-reranker-base` scored hit@1 0.853 and was 5-6× slower, so the small MiniLM cross-encoder stays.
- **The reranker score alone is not enough to decide when to hand over.** Unanswerable questions score very low, but so do some answerable ones phrased in different words ("stuff in the bin" vs "trash"). At the best threshold, 4 of 5 unanswerable questions are held back while 3 of 34 answerable ones are handed over unnecessarily. The agent (Phase 2) will combine this score with a grounding check on its own answer.

## Quick start (Phase 1)

Needs Python 3.11+, Docker Desktop and Ollama.

```bash
ollama pull qwen3:4b-instruct     # query rewriting
ollama pull nomic-embed-text      # embeddings
make setup                        # agent/.venv with the agent and its dependencies
make up                           # Postgres with pgvector on port 5434
make ingest                       # 19 documents → 69 chunks, embedded in about 2 s
make search Q="What is the biggest refund an agent can approve?" AS=customer   # public documents only
make search Q="What is the biggest refund an agent can approve?" AS=staff      # the internal policy
make rag-eval                     # the table above, about 20 s
make test                         # unit tests, no Docker or model needed
```

The reranker model (about 90 MB) downloads on first use. Use a different chat model with `TZ_MODEL=<name>`.

## Project layout

```text
agent/        Python package `tierzero`: knowledge base, retrieval, evals, CLI
knowledge/    the synthetic help center: public/, customer/, business/, staff/ (one folder per audience)
evals/        retrieval.yaml (labelled questions), RETRIEVAL.md (latest results), results/ (raw runs)
infra/        docker-compose.yml: Postgres with pgvector
```

## Roadmap

- [x] Phase 1: synthetic knowledge base with audiences, permission-aware hybrid retrieval, query rewriting, cross-encoder reranking, retrieval eval with leakage and calibration
- [ ] Phase 2: Java Spring Boot backend (customers, orders, invoices, refunds) as an MCP server with OAuth scopes; LangGraph agent with a router and billing, technical and account specialists, memory, refund approvals, hand-over; FastAPI streaming
- [ ] Phase 3: golden conversation set, scorers, LLM-as-judge with measured agreement against hand labels, replay mode, CI gate with a pull request comment
- [ ] Phase 4: OpenTelemetry traces with latency and cost, prompt-injection and cross-customer attack suite
- [ ] Phase 5: TypeScript web UI, full docs, `make doctor`, CI

## License

MIT
