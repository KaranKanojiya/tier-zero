# Copilot instructions: Tier Zero

Full project context (workflow, repository map, commands, gotchas) is in [AGENTS.md](../AGENTS.md) at the repository root. Read it before larger changes.

Tier Zero is a customer-support AI agent for a fictional company, Brightvault: a Python LangGraph agent with a FastAPI API and web UI (`agent/`, port 8092), a Java 21 Spring Boot backend exposed as an MCP server with OAuth-style scopes (`backend/`, port 8091), and a React + TypeScript UI (`web/`). Postgres with pgvector and Jaeger run in Docker; models run locally in Ollama.

Build and test: `make test` (Python), `make test-backend` (Java), `cd web && npm run build` (TypeScript), `make eval-replay` (offline eval gate, what CI runs).

Rules to follow and to check in reviews:

- All data is synthetic. No real company names, people, tickets, hostnames or credentials.
- No secrets in code; read them from environment variables (the JWT key lives in the git-ignored `.env`).
- MCP tools read the user from the token in the MCP transport context, never from tool arguments.
- Knowledge-base retrieval filters by the user's audience in SQL, never after retrieval.
- Customers only see the customer view of records (`Refund.forCustomer()`, `customerNote`); staff ids, internal limits and staff-only docs must never reach them.
- Refunds always pause for the customer's confirmation (`interrupt()`); larger ones wait for a staff team lead.
- Changes to prompts, the graph, tools or retrieval need re-recorded eval cassettes (`make eval`, then `make eval-accept`) committed with the code, or CI's replay gate fails.
- Python dependencies are pinned in `agent/requirements.lock`; npm uses only `registry.npmjs.org` (`web/.npmrc`).
- Validate external input, escape output, use HTTPS for remote calls, no `eval`/`exec`/`pickle`, strict equality in TypeScript.
- Keep `docs/` and `AGENTS.md` in step with behaviour changes.
