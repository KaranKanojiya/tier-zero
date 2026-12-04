"""Who may read what.

Every document has one audience. A role can read its own audience and every audience below it:
public < customer < business < staff.
"""

from __future__ import annotations

AUDIENCES: tuple[str, ...] = ("public", "customer", "business", "staff")

ROLES: dict[str, tuple[str, ...]] = {
    "anonymous": ("public",),
    "customer": ("public", "customer"),
    "business": ("public", "customer", "business"),
    "staff": AUDIENCES,
}


def audiences_for(role: str) -> tuple[str, ...]:
    """The audiences a role may read. Unknown roles are refused rather than defaulted."""
    try:
        return ROLES[role]
    except KeyError:
        raise ValueError(f"unknown role {role!r}; known roles: {', '.join(ROLES)}") from None


def can_read(role: str, audience: str) -> bool:
    return audience in audiences_for(role)
