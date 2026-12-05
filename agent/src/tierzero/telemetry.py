"""Tracing and usage accounting.

- Traces: OpenTelemetry spans for each turn, graph step, model call (GenAI semantic conventions:
  gen_ai.request.model, gen_ai.usage.input_tokens / output_tokens), tool call and search. Exported
  over OTLP when OTEL_EXPORTER_OTLP_ENDPOINT is set (`make up` starts Jaeger on :16686). httpx is
  instrumented, so MCP calls carry a traceparent header to the Java backend.
- Usage: a LangChain callback counts model calls, tokens and model time per turn, and prices them
  with TZ_PRICE_INPUT_PER_MTOK / TZ_PRICE_OUTPUT_PER_MTOK (default 0: the local model costs nothing).
  Works with or without tracing, and in replay (recorded generations keep their token counts).
"""

from __future__ import annotations

import functools
import logging
import os
import time
from contextlib import contextmanager
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

log = logging.getLogger(__name__)
tracer = trace.get_tracer("tierzero")
_configured = False


def setup(service: str = "tier-zero-agent") -> bool:
    """Exports spans if an OTLP endpoint is configured. Safe to call more than once."""
    global _configured
    if _configured:
        return True
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    HTTPXClientInstrumentor().instrument()
    _configured = True
    log.info("tracing to %s", endpoint)
    return True


def trace_id() -> str | None:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


@contextmanager
def span(name: str, **attributes):
    # Exceptions are classified here, not by the SDK's default (which marks every exception as an error).
    with tracer.start_as_current_span(name, record_exception=False, set_status_on_exception=False) as s:
        for k, v in attributes.items():
            if v is not None:
                s.set_attribute(k, v)
        try:
            yield s
        except Exception as e:
            if type(e).__name__ == "GraphInterrupt":
                # LangGraph pauses a run (e.g. for refund confirmation) by raising; that is not an error
                s.set_attribute("tierzero.paused", True)
            else:
                s.record_exception(e)
                s.set_status(Status(StatusCode.ERROR, str(e)))
            raise


def traced_node(name: str):
    """Wraps a graph node in a span named after the step."""
    def wrap(fn):
        @functools.wraps(fn)
        async def run(*args, **kwargs):
            with span(f"step {name}", **{"tierzero.step": name}):
                return await fn(*args, **kwargs)
        return run
    return wrap


def _price(name: str) -> float:
    try:
        return float(os.environ.get(name, "0") or 0)
    except ValueError:
        return 0.0


class Usage(BaseCallbackHandler):
    """Counts model calls and tokens for one turn, and opens a span per model call."""

    run_inline = True  # keep the caller's context so model spans nest under the step that made them

    def __init__(self):
        self.model_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.model_seconds = 0.0
        self._open: dict[UUID, tuple[float, object]] = {}

    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, **kwargs):
        params = kwargs.get("invocation_params") or {}
        model = params.get("model") or (kwargs.get("metadata") or {}).get("ls_model_name") or "unknown"
        # Parented to the current step, but not attached to the context: LangChain fires start and
        # end callbacks in different async contexts, so attach/detach pairs would not match.
        s = tracer.start_span(f"chat {model}", attributes={"gen_ai.system": "ollama", "gen_ai.operation.name": "chat",
                                                          "gen_ai.request.model": model})
        self._open[run_id] = (time.perf_counter(), s)

    def on_llm_end(self, response, *, run_id: UUID, **kwargs):
        start, s = self._open.pop(run_id, (time.perf_counter(), None))
        self.model_calls += 1
        self.model_seconds += time.perf_counter() - start
        usage = _usage_of(response)
        self.input_tokens += usage[0]
        self.output_tokens += usage[1]
        if s is not None:
            s.set_attribute("gen_ai.usage.input_tokens", usage[0])
            s.set_attribute("gen_ai.usage.output_tokens", usage[1])
            s.end()

    def on_llm_error(self, error, *, run_id: UUID, **kwargs):
        _, s = self._open.pop(run_id, (None, None))
        if s is not None:
            s.set_status(Status(StatusCode.ERROR, str(error)))
            s.end()

    def summary(self) -> dict:
        cost = (self.input_tokens * _price("TZ_PRICE_INPUT_PER_MTOK") + self.output_tokens * _price("TZ_PRICE_OUTPUT_PER_MTOK")) / 1e6
        return {"model_calls": self.model_calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "model_seconds": round(self.model_seconds, 1), "cost_usd": round(cost, 6)}


def _usage_of(response) -> tuple[int, int]:
    """Token counts from a LangChain LLMResult (Ollama's prompt_eval_count / eval_count)."""
    for gens in getattr(response, "generations", []) or []:
        for g in gens:
            meta = getattr(getattr(g, "message", None), "usage_metadata", None)
            if meta:
                return int(meta.get("input_tokens", 0)), int(meta.get("output_tokens", 0))
    return 0, 0
