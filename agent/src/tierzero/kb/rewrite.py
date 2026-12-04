"""Rewrite a follow-up question into a standalone search query.

"And for monthly ones?" means nothing to a search index. With the conversation, it becomes
"refund policy for monthly plans". Questions without history are searched as they are.
"""

from __future__ import annotations

from typing import Callable

SYSTEM = (
    "You rewrite the user's LAST message into one standalone search query for a help center. "
    "Use the earlier messages only to resolve what the last message refers to. "
    "Keep product terms exactly as written. Do not answer the question. "
    "Output only the query, on one line, with no quotes."
)
MAX_QUERY_CHARS = 300


def rewrite(question: str, history: list[dict], chat: Callable[[list[dict]], str]) -> str:
    """`history` is a list of {"role": "user"|"assistant", "content": ...}; `chat(messages) -> text`."""
    if not history:
        return question
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
    answer = chat([
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Conversation:\n{transcript}\n\nLast message: {question}\n\nStandalone query:"},
    ])
    query = answer.strip().splitlines()[0].strip().strip('"') if answer.strip() else ""
    if not query or len(query) > MAX_QUERY_CHARS:
        return question
    return query
