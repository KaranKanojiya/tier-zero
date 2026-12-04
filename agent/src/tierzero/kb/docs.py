"""Load Markdown documents with front matter and split them into section chunks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from tierzero.kb.access import AUDIENCES

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)
_SECTION = re.compile(r"^## +(.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    id: str          # stable citation id: "<source>#<section-slug>"
    source: str      # path relative to the knowledge folder, e.g. "public/refund-policy.md"
    title: str
    heading: str
    audience: str
    area: str
    text: str        # what gets embedded and shown to the model: title and heading, then the section


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def parse(source: str, raw: str) -> tuple[dict, str]:
    match = _FRONT_MATTER.match(raw.replace("\r\n", "\n"))
    if not match:
        raise ValueError(f"{source}: missing front matter (--- title/audience/area ---)")
    meta = yaml.safe_load(match.group(1)) or {}
    for key in ("title", "audience", "area"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise ValueError(f"{source}: front matter needs a non-empty '{key}'")
    if meta["audience"] not in AUDIENCES:
        raise ValueError(f"{source}: audience {meta['audience']!r} is not one of {AUDIENCES}")
    return meta, match.group(2)


def chunk(source: str, raw: str) -> list[Chunk]:
    """One chunk per `##` section. Text before the first section becomes an "overview" chunk."""
    meta, body = parse(source, raw)
    parts = _SECTION.split(body)
    sections: list[tuple[str, str]] = []
    if parts[0].strip():
        sections.append(("Overview", parts[0].strip()))
    sections += [(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts), 2)]
    chunks = []
    for heading, text in sections:
        if not text:
            continue
        chunks.append(Chunk(
            id=f"{source}#{slug(heading)}",
            source=source,
            title=meta["title"],
            heading=heading,
            audience=meta["audience"],
            area=meta["area"],
            text=f"{meta['title']}: {heading}\n\n{text}",
        ))
    return chunks


def load(folder: Path) -> list[Chunk]:
    """Every chunk from every Markdown file under the folder, in a stable order."""
    if not folder.is_dir():
        raise FileNotFoundError(f"knowledge folder not found: {folder}")
    chunks: list[Chunk] = []
    for path in sorted(folder.rglob("*.md")):
        chunks += chunk(path.relative_to(folder).as_posix(), path.read_text(encoding="utf-8"))
    ids = [c.id for c in chunks]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"duplicate chunk ids (two sections with the same heading?): {sorted(duplicates)}")
    return chunks
