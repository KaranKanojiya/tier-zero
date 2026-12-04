# Tier Zero: run `make help` for the list of targets.
SHELL    := /bin/bash
PYTHON   ?= python3.12
VENV     := agent/.venv
PY       := $(VENV)/bin/python
TZ       := $(VENV)/bin/tierzero
COMPOSE  := docker compose -f infra/docker-compose.yml

.PHONY: help setup test up down ingest search rag-eval

help:  ## show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-9s %s\n", $$1, $$2}'

setup:  ## create agent/.venv and install the agent with dev dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -q --upgrade pip
	$(VENV)/bin/pip install -q -e "agent[dev]"

test:  ## unit tests (no Docker, no model needed)
	$(PY) -m pytest -q agent/tests

up:  ## start Postgres with pgvector (port 5434)
	$(COMPOSE) up -d --wait

down:  ## stop and remove the containers
	$(COMPOSE) down

ingest:  ## chunk, embed and store the knowledge base (only re-embeds when it changed)
	$(TZ) ingest

search:  ## try retrieval: make search Q="how do I get a refund" AS=customer
	$(TZ) search "$(Q)" --as $(or $(AS),customer)

rag-eval:  ## retrieval eval: vector, keyword, hybrid, hybrid + rerank, with and without query rewriting
	$(TZ) rag-eval
