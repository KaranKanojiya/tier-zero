import pytest

from tierzero.config import Settings
from tierzero.kb import docs
from tierzero.kb.access import AUDIENCES, audiences_for, can_read

DOC = """---
title: Refund policy
audience: public
area: billing
---

Intro line.

## Annual plans

Refunds within 14 days.

## Monthly plans

No partial refunds.
"""


def test_chunks_one_per_section_with_title_prefix_and_stable_ids():
    chunks = docs.chunk("public/refund-policy.md", DOC)
    assert [c.id for c in chunks] == [
        "public/refund-policy.md#overview",
        "public/refund-policy.md#annual-plans",
        "public/refund-policy.md#monthly-plans",
    ]
    assert chunks[1].text.startswith("Refund policy: Annual plans\n\n")
    assert {c.audience for c in chunks} == {"public"}


@pytest.mark.parametrize("front, error", [
    ("title: X\narea: billing", "audience"),
    ("title: X\naudience: secret\narea: billing", "is not one of"),
])
def test_front_matter_is_validated(front, error):
    with pytest.raises(ValueError, match=error):
        docs.chunk("x.md", f"---\n{front}\n---\n\n## A\n\ntext\n")


def test_missing_front_matter_is_refused():
    with pytest.raises(ValueError, match="missing front matter"):
        docs.chunk("x.md", "## A\n\ntext\n")


def test_real_knowledge_base_loads_with_valid_audiences_matching_its_folder():
    chunks = docs.load(Settings().knowledge_dir)
    assert len({c.source for c in chunks}) == 20
    for c in chunks:
        assert c.audience in AUDIENCES
        assert c.source.split("/")[0] == c.audience, f"{c.source} is in the wrong folder for audience {c.audience}"


def test_roles_read_their_audience_and_everything_below():
    assert audiences_for("anonymous") == ("public",)
    assert can_read("customer", "customer") and not can_read("customer", "business")
    assert can_read("business", "customer") and not can_read("business", "staff")
    assert all(can_read("staff", a) for a in AUDIENCES)


def test_unknown_role_is_refused_not_defaulted():
    with pytest.raises(ValueError, match="unknown role"):
        audiences_for("admin")
