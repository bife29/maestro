"""Knowledge-base use cases (F-05): index, ask (lexical, with citations, no LLM), status and note."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from maestro.domain.knowledge import Document, IndexReport, KnowledgeStatus, SearchHit, chunk_document
from maestro.domain.ports import DocumentSource, KnowledgeStore


class IndexKnowledgeBase:
    def __init__(self, source: DocumentSource, store: KnowledgeStore) -> None:
        self.source, self.store = source, store

    def execute(self) -> IndexReport:
        return self.store.index(self.source.load())


class ExportKnowledgeBase:
    """Static JSON of documents + chunks so the wiki can search the same corpus in the browser."""

    def __init__(self, source: DocumentSource) -> None:
        self.source = source

    def execute(self, out: Path, now: datetime | None = None) -> dict[str, int]:
        docs = self.source.load()
        documents = [
            {
                "path": d.path,
                "title": d.title,
                "project": d.project,
                "topic": d.topic,
                "updated": d.updated,
                "tags": list(d.tags),
            }
            for d in docs
        ]
        chunks = [
            {
                "id": c.id,
                "path": c.document_path,
                "title": d.title,
                "heading": c.heading,
                "position": c.position,
                "project": c.project,
                "topic": c.topic,
                "text": c.text,
            }
            for d in docs
            for c in chunk_document(d)
        ]
        payload = {
            "schema_version": 1,
            "generated_at": (now or datetime.now(UTC)).isoformat(),
            "documents": documents,
            "chunks": chunks,
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        return {"documents": len(documents), "chunks": len(chunks)}


@dataclass(frozen=True, slots=True)
class Answer:
    query: str
    hits: list[SearchHit]

    @property
    def sources(self) -> list[str]:
        seen: list[str] = []
        for h in self.hits:
            ref = f"{h.chunk.document_path} > {h.chunk.heading}"
            if ref not in seen:
                seen.append(ref)
        return seen


class AskKnowledgeBase:
    """Deterministic retrieval: returns the best chunks with their sources. Synthesis by LLM is phase 4."""

    def __init__(self, store: KnowledgeStore) -> None:
        self.store = store

    def execute(self, query: str, k: int = 5, project: str | None = None, topic: str | None = None) -> Answer:
        return Answer(query, self.store.search(query, k=k, project=project, topic=topic))


class KnowledgeBaseStatus:
    def __init__(self, store: KnowledgeStore) -> None:
        self.store = store

    def execute(self) -> KnowledgeStatus:
        return self.store.status()


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return s[:60] or "nota"


class AddNote:
    """Writes a dated note with front-matter into the notes folder and re-indexes (idempotent by content)."""

    def __init__(self, notes_dir: Path, source: DocumentSource, store: KnowledgeStore) -> None:
        self.notes_dir, self.source, self.store = notes_dir, source, store

    def execute(
        self, title: str, project: str, topic: str, text: str, now: datetime | None = None
    ) -> tuple[Path, IndexReport]:
        when = (now or datetime.now(UTC)).strftime("%Y-%m-%d")
        path = self.notes_dir / f"{when}_{_slug(title)}.md"
        n = 2
        while path.exists():
            path = self.notes_dir / f"{when}_{_slug(title)}-{n}.md"
            n += 1
        doc = Document(path.name, title, project, topic, when, f"# {title}\n\n{text.strip()}\n", ("nota",))
        path.parent.mkdir(parents=True, exist_ok=True)
        front = (
            f"---\ntitle: {doc.title}\nproject: {doc.project}\ntopic: {doc.topic}\n"
            f"updated: {doc.updated}\ntags: [nota]\n---\n\n"
        )
        path.write_text(front + doc.body, encoding="utf-8")
        return path, self.store.index(self.source.load())


__all__ = [
    "AddNote",
    "Answer",
    "AskKnowledgeBase",
    "ExportKnowledgeBase",
    "IndexKnowledgeBase",
    "KnowledgeBaseStatus",
]
