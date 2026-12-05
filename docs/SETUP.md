# Setup: prerequisites and running Tier Zero on a Mac

[Docs index](README.md) · [Project README](../README.md)

**On this page:** [1. Prerequisites](#1-prerequisites) · [2. Install](#2-install) · [3. First run](#3-first-run) · [4. Day-to-day](#4-day-to-day) · [5. Choosing the model](#5-choosing-the-model) · [6. Corporate networks](#6-corporate-networks) · [7. Troubleshooting](#7-troubleshooting)

Run `make doctor` at any point: it checks everything on this page and prints the fix for anything missing.

## 1. Prerequisites

| Tool | Version | Needed for | Install |
|---|---|---|---|
| macOS | 13 or newer, Apple Silicon recommended | everything | n/a |
| Python | **3.11+** (tested on 3.12) | the agent, API, evals | `brew install python@3.12` |
| Java (JDK) | **21+** | the backend | `brew install openjdk@21` |
| Maven | 3.8+ | building the backend | `brew install maven` |
| Node | **20+** (tested on 22) | building the web UI | `brew install node` |
| Docker Desktop | with Compose v2 | Postgres (pgvector) and Jaeger | `brew install --cask docker`, then open it once |
| Ollama | recent (tested on 0.40) | the chat and embedding models | `brew install ollama` |
| Chat model | `qwen3:4b-instruct` (2.5 GB) | routing, answers, rewriting, grounding checks, judge | `ollama pull qwen3:4b-instruct` |
| Embedding model | `nomic-embed-text` (274 MB) | search | `ollama pull nomic-embed-text` |
| Google Chrome | any recent | only for `make screenshots` | optional |

No API keys and no cloud accounts. The reranker (about 90 MB) downloads from Hugging Face on first use, anonymously.

**Memory and disk**, measured on an M3 Pro with everything running:

| Component | Memory |
|---|---|
| `qwen3:4b-instruct` in Ollama (8k context) | 3.9 GB |
| `nomic-embed-text` in Ollama | 0.34 GB |
| Agent API (Python, with the reranker loaded) | 0.31 GB |
| Backend (Java) | 0.20 GB |
| Postgres + Jaeger containers | 0.09 GB |
| **Total** | **about 4.8 GB** |

| | Minimum | Recommended |
|---|---|---|
| RAM | 16 GB | 18 GB or more |
| Free disk | 8 GB (models 2.8 GB, images 0.8 GB, Python packages 0.3 GB, Node packages 0.1 GB, Maven cache ~0.5 GB, headroom) | 15 GB |

## 2. Install

```bash
brew install python@3.12 openjdk@21 maven node ollama
brew install --cask docker                 # open Docker Desktop once and accept the terms
echo 'export PATH="/opt/homebrew/opt/openjdk@21/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc

brew services start ollama                 # or run `ollama serve` in its own terminal
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text
```

Use `qwen3:4b-instruct`, not plain `qwen3:4b`: the plain tag resolves to a thinking-only build that takes 30-80 s per answer instead of a few seconds.

## 3. First run

```bash
git clone https://github.com/KaranKanojiya/tier-zero.git && cd tier-zero
make doctor          # everything green?
make setup           # agent/.venv with the agent and its dependencies
make web             # builds the web UI into web/dist
make up              # Postgres (5434) and Jaeger (16686)
make ingest          # 20 documents → 72 chunks, about 2 s

make backend         # terminal 1: backend + MCP server on 8091; creates .env with a random signing key
make api             # terminal 2: agent API and web UI on 8092
open http://localhost:8092
```

Pick a demo user in the top-right corner and use the suggested questions. The first answer after a restart can take 10-30 s while Ollama loads the model.

Prefer the terminal? `make chat AS=alice` instead of `make api`.

## 4. Day-to-day

| Task | Command |
|---|---|
| Run the unit tests (no Docker, no model) | `make test` (Python) and `make test-backend` (Java) |
| What CI runs: replay the golden conversations offline | `make eval-replay` |
| Re-record the golden conversations live | `make eval` (everything running), review `evals/RESULTS.md`, then `make eval-accept` |
| Measure retrieval | `make rag-eval` |
| Measure the judge | `make judge-eval` (add `--model gpt-oss:20b` via `agent/.venv/bin/tierzero judge-eval --model …`) |
| Regenerate the screenshots in docs/images | `make screenshots` (everything running, Chrome installed) |
| Stop everything | Ctrl+C in the backend and API terminals, then `make down` |
| Start from clean demo data | restart the backend (data is in memory) |

After changing the backend, rebuild before starting it again (`make build-backend`). Starting the old jar while Maven replaces it fails with `NoClassDefFoundError`.

## 5. Choosing the model

| Your RAM | Chat model | Notes |
|---|---|---|
| 8 GB | `TZ_MODEL=qwen3:1.7b` | untested; expect weaker routing and more "not sure" answers |
| **16 GB** | **`qwen3:4b-instruct`** (default) | all measured results use it |
| 24 GB+ | default, plus `gpt-oss:20b` as the eval judge | the bigger judge scored 1.0 vs 0.969 on the calibration set, 6.7× slower |

`ollama pull <model>` downloads a model once for the whole Mac; choosing it is per run: `TZ_MODEL=qwen3:1.7b make api`. Changing the model changes every prompt's recording key, so `make eval-replay` will ask you to re-record (`make eval`).

To use less memory: `ollama stop qwen3:4b-instruct` frees the model at once (Ollama also unloads it after 5 idle minutes); `OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 ollama serve` roughly halves the context window's memory.

## 6. Corporate networks

Company laptops often route traffic through a proxy or require internal package mirrors. Tier Zero needs the network only for setup (pip, Maven, npm, Docker images, Ollama models, the reranker download); running it is entirely local.

| Tool | Behind a mirror or proxy |
|---|---|
| pip | `PIP_INDEX_URL=https://<your-mirror>/simple make setup`, or `python3 -m pip config set global.index-url …`; `PIP_CERT=/path/to/company-ca.pem` for TLS inspection |
| Maven | add a `<mirror>` to `~/.m2/settings.xml`; build offline with `make build-backend MVN_FLAGS="-B -q -o"` once the cache is warm |
| npm | `web/.npmrc` pins the public registry so `package-lock.json` never records an internal host; to use a mirror, run `npm config set registry https://<your-mirror>/ --location=project` in `web/` locally and don't commit it |
| Docker | registry mirror in Docker Desktop → Settings → Docker Engine; proxy in Settings → Resources → Proxies |
| Ollama | set `HTTPS_PROXY` where the Ollama server runs (`launchctl setenv HTTPS_PROXY …`, then `brew services restart ollama`) |
| Hugging Face (reranker) | `HTTPS_PROXY`, or `HF_ENDPOINT=https://<your-mirror>` |
| Local calls | if you set `HTTP_PROXY`, also set `NO_PROXY=localhost,127.0.0.1` |

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| UI shows "sign-in failed … Is the backend running?" | backend not started | `make backend` |
| `TZ_JWT_SECRET must be set` | started the jar without `.env` | use `make backend` (it creates `.env`) |
| `cannot reach Ollama` | Ollama not running | `brew services start ollama` |
| `model "…" not found` | model not pulled | `ollama pull qwen3:4b-instruct` and `ollama pull nomic-embed-text` |
| Answers take 30-80 s | thinking-only `qwen3:4b` build | use `qwen3:4b-instruct` |
| `ReplayMiss: … re-record live` | a prompt, model, tool or library changed since the recordings | `make eval` (live), review, `make eval-accept` |
| `NoClassDefFoundError` from the backend | the jar was rebuilt while it was starting | stop it, `make build-backend`, start again |
| No traces in Jaeger | Jaeger wasn't up when `make api` / `make backend` started (export is decided at start) | `make up`, then restart both |
| `npm ci` fails with a 401/404 from an internal registry | a global npm registry setting | `web/.npmrc` overrides it; check `npm config get registry` inside `web/` |
| Port already in use | another process | `lsof -nP -iTCP:<port> -sTCP:LISTEN` |
