<img src="images/logo.svg" width="48" alt="Tier Zero logo">

# Tier Zero documentation

| Doc | Read it when | Time |
|---|---|---|
| [CONCEPTS.md](CONCEPTS.md) | you are new to the project: the problem, the pieces, one conversation end to end, what the model decides and what code decides | 5 min |
| [SETUP.md](SETUP.md) | you want to run it: prerequisites, measured memory and disk, first run, model choices, corporate networks, troubleshooting | 10 min |
| [CONSOLE.md](CONSOLE.md) | you want to use the web UI: chat, refund confirmation, the team lead's queue, evals and traces, with screenshots | 10 min |
| [ARCHITECTURE.md](ARCHITECTURE.md) | you want the design: components, the agent graph, retrieval, identity across services, memory, record and replay, tracing, design decisions | 15 min |
| [SECURITY.md](SECURITY.md) | you want the threat model, every control with its code and test, the attack suite, and defects found by testing | 10 min |
| [REFERENCE.md](REFERENCE.md) | you need a command, endpoint, MCP tool, demo user, environment variable or event format | lookup |
| [GLOSSARY.md](GLOSSARY.md) | you meet an unfamiliar term or technology | lookup |

Measured results live next to the evals: [conversations](../evals/RESULTS.md), [judge](../evals/JUDGE.md), [retrieval](../evals/RETRIEVAL.md).

**First time:** CONCEPTS → SETUP → `make api` → CONSOLE.

**Preparing to explain the project:** CONCEPTS (the new-hire analogy) → ARCHITECTURE (design decisions) → SECURITY (threat model and defects found) → the eval results.
