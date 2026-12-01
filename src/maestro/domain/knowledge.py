"""Knowledge-base entities and the pure chunking rule (SPEC F-05, RN-08).

A `Document` is a Markdown file with front-matter (`project`, `topic`, `updated`). It is split into
`Chunk`s by heading so that a search hit always points to a citable section, never to an arbitrary window.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
MAX_CHUNK_CHARS = 3_000  # ~800 tokens; longer sections are split on paragraph boundaries


@dataclass(frozen=True, slots=True)
class Document:
    path: str
    title: str
    project: str
    topic: str
    updated: str
    body: str
    tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.body.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Chunk:
    id: str
    document_path: str
    heading: str
    position: int
    text: str
    project: str
    topic: str


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk: Chunk
    score: float
    document_title: str


@dataclass(frozen=True, slots=True)
class IndexReport:
    documents_seen: int
    documents_indexed: int
    documents_unchanged: int
    chunks_written: int


@dataclass(frozen=True, slots=True)
class KnowledgeStatus:
    documents: int
    chunks: int
    by_project: dict[str, int]
    by_topic: dict[str, int]
    last_indexed_at: str | None


def _split_long(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for para in re.split(r"\n{2,}", text):
        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) > limit and current:
            parts.append(current)
            current = para
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def chunk_document(doc: Document, max_chars: int = MAX_CHUNK_CHARS) -> list[Chunk]:
    """Split by Markdown headings; heading path (`H1 > H2`) is kept so every chunk is self-describing."""
    sections: list[tuple[str, list[str]]] = []
    trail: list[tuple[int, str]] = []
    current: list[str] = []
    heading = doc.title
    for line in doc.body.splitlines():
        m = HEADING_RE.match(line)
        if m:
            if current and "".join(current).strip():
                sections.append((heading, current))
            level, text = len(m.group(1)), m.group(2).strip()
            trail = [t for t in trail if t[0] < level] + [(level, text)]
            visible = [t[1] for t in trail if not (t[0] == 1 and t[1] == doc.title)]
            heading = " > ".join(visible) or doc.title
            current = []
        else:
            current.append(line)
    if current and "".join(current).strip():
        sections.append((heading, current))

    chunks: list[Chunk] = []
    for head, lines in sections:
        text = "\n".join(lines).strip()
        for piece in _split_long(text, max_chars):
            pos = len(chunks)
            cid = hashlib.sha1(f"{doc.path}#{pos}".encode()).hexdigest()[:16]  # noqa: S324 — id, not security
            chunks.append(Chunk(cid, doc.path, head, pos, piece, doc.project, doc.topic))
    return chunks


__all__ = [
    "MAX_CHUNK_CHARS",
    "Chunk",
    "Document",
    "IndexReport",
    "KnowledgeStatus",
    "SearchHit",
    "chunk_document",
]
