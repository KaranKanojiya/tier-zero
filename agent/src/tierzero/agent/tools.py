"""Tools for one request: the backend's MCP tools, connected with the caller's own token."""

from __future__ import annotations

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

# Read-only lookups the agent runs itself before asking the model (a small model calls tools
# unreliably, so code gathers the facts and the model reasons over them).
ACCOUNT_FACTS = {
    "billing": ("get_my_subscription", "list_my_invoices", "list_my_refunds"),
    "account": ("get_my_account", "get_my_subscription"),
    "technical": (),
}
STAFF_TOOLS = {"staff_lookup_customer", "staff_list_pending_refunds"}


async def mcp_tools(backend_url: str, token: str | None) -> dict[str, BaseTool]:
    """All MCP tools, authenticated as the caller. Anonymous visitors get none."""
    if not token:
        return {}
    client = MultiServerMCPClient({"brightvault": {
        "transport": "streamable_http",
        "url": f"{backend_url}/mcp",
        "headers": {"Authorization": f"Bearer {token}"},
    }})
    return {t.name: t for t in await client.get_tools()}


def for_route(all_tools: dict[str, BaseTool], route: str, role: str) -> list[BaseTool]:
    """Tools the model may call itself: only staff lookups. Customers' facts are fetched by code,
    and refunds go through their own confirmed step. The backend enforces scopes regardless."""
    if role == "staff":
        # sorted: the prompt must not depend on the order a server happens to list its tools in
        return [all_tools[n] for n in sorted(all_tools) if n in STAFF_TOOLS]
    return []


def fact_tools(route: str, role: str) -> tuple[str, ...]:
    return ACCOUNT_FACTS.get(route, ()) if role in ("customer", "business") else ()


def text_of(result) -> str:
    """MCP tool results arrive as content blocks; join their text."""
    if isinstance(result, str):
        return result
    if isinstance(result, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in result)
    return str(result)
