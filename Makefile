# Tier Zero: run `make help` for the list of targets.
SHELL    := /bin/bash
PYTHON   ?= python3.12
VENV     := agent/.venv
PY       := $(VENV)/bin/python
TZ       := $(VENV)/bin/tierzero
COMPOSE  := docker compose -f infra/docker-compose.yml

# Export traces only when the Jaeger container from `make up` is answering.
OTLP     := $(shell curl -sf -o /dev/null --max-time 1 http://localhost:16686 && echo http://localhost:4318)
TRACE_ENV := $(if $(OTLP),OTEL_EXPORTER_OTLP_ENDPOINT=$(OTLP),)
MVN      ?= mvn
MVN_FLAGS ?= -B -q

.PHONY: help doctor screenshots web setup test test-backend build-backend backend api chat up down ingest search rag-eval eval eval-replay eval-accept judge-eval

help:  ## show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-9s %s\n", $$1, $$2}'

doctor:  ## check prerequisites (Python, Java, Node, Docker, Ollama, models, ports) and print fixes
	@scripts/doctor.sh

setup:  ## create agent/.venv and install the agent with dev dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -q --upgrade pip
	$(VENV)/bin/pip install -q -e "agent[dev]"

test:  ## unit tests (no Docker, no model needed)
	$(PY) -m pytest -q agent/tests

test-backend:  ## Java backend tests
	$(MVN) $(MVN_FLAGS) -f backend/pom.xml test

build-backend:  ## build backend/target/backend.jar (runs its tests)
	$(MVN) $(MVN_FLAGS) -f backend/pom.xml package

.env:
	@umask 077 && echo "TZ_JWT_SECRET=$$(openssl rand -hex 32)" > .env && echo "created .env with a random token signing key (not committed)"

backend: .env  ## run the Java backend + MCP server (foreground, port 8091)
	@test -f backend/target/backend.jar || $(MAKE) build-backend
	set -a && . ./.env && set +a && $(if $(OTLP),TZ_TRACING=true TZ_OTLP_ENDPOINT=$(OTLP),) java -jar backend/target/backend.jar

screenshots:  ## regenerate docs/images from a live run of the UI (needs everything running and Chrome)
	cd web && npm run screenshots

web:  ## build the web UI into web/dist (the API serves it on http://localhost:8092)
	cd web && npm ci --no-fund --no-audit && npm run build

api:  ## run the agent's HTTP API and web UI (foreground, port 8092); needs Postgres, the backend and Ollama
	$(TRACE_ENV) $(VENV)/bin/uvicorn tierzero.api:app --host 127.0.0.1 --port 8092

chat:  ## chat in the terminal: make chat AS=alice (customers: alice bob carol dave erin frank; staff: sam tina karan)
	$(TRACE_ENV) $(TZ) chat --as $(or $(AS),anonymous)

up:  ## start Postgres with pgvector (5434) and the Jaeger trace viewer (16686)
	$(COMPOSE) up -d --wait

down:  ## stop and remove the containers
	$(COMPOSE) down

ingest:  ## chunk, embed and store the knowledge base (only re-embeds when it changed)
	$(TZ) ingest

search:  ## try retrieval: make search Q="how do I get a refund" AS=customer
	$(TZ) search "$(Q)" --as $(or $(AS),customer)

rag-eval:  ## retrieval eval: vector, keyword, hybrid, hybrid + rerank, with and without query rewriting
	$(TZ) rag-eval

eval:  ## golden conversations, live: records evals/cassettes/, writes evals/RESULTS.md (needs everything running)
	$(TZ) eval

eval-replay:  ## golden conversations replayed offline from the recordings, compared with the baseline (what CI runs)
	$(TZ) eval --replay

eval-accept:  ## replay and save the result as the new baseline
	$(TZ) eval --replay --accept

judge-eval:  ## how often the LLM judge agrees with labelled answers; writes evals/JUDGE.md
	$(TZ) judge-eval
