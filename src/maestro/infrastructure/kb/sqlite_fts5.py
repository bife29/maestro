"""`KnowledgeStore` on SQLite FTS5 (BM25, unicode61 without diacritics) — ADR-002: no embeddings by default.

Idempotent: a document whose body hash is unchanged is skipped; a changed one has its chunks replaced.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from maestro.domain.knowledge import (
    Chunk,
    Document,
    IndexReport,
    KnowledgeStatus,
    SearchHit,
    chunk_document,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
  path TEXT PRIMARY KEY, title TEXT NOT NULL, project TEXT NOT NULL, topic TEXT NOT NULL,
  updated TEXT NOT NULL, sha256 TEXT NOT NULL, indexed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
  id TEXT PRIMARY KEY,
  document_path TEXT NOT NULL REFERENCES documents(path) ON DELETE CASCADE,
  heading TEXT NOT NULL, position INTEGER NOT NULL, text TEXT NOT NULL,
  project TEXT NOT NULL, topic TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_chunks_doc ON chunks(document_path);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
  heading, text, project UNINDEXED, topic UNINDEXED, chunk_id UNINDEXED,
  tokenize = 'unicode61 remove_diacritics 2'
);
"""
_WORD = re.compile(r"[\w\-]+", re.UNICODE)


def _fts_query(query: str) -> str:
    """Lenient lexical query: every token OR-ed, prefix match, so 'idempotência' finds 'idempotente'."""
    tokens = [t for t in _WORD.findall(query.lower()) if len(t) >= 2]
    if not tokens:
        return '""'
    return " OR ".join(f'"{t}"*' for t in tokens)


class SqliteFts5Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        # MCP tools run in worker threads; CPython's sqlite3 is built serialized (threadsafety=3).
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    # ── KnowledgeStore ──────────────────────────────────────────────────────
    def index(self, documents: list[Document]) -> IndexReport:
        now = datetime.now(UTC).isoformat()
        indexed = unchanged = written = 0
        cur = self._conn.cursor()
        for doc in documents:
            row = cur.execute("SELECT sha256 FROM documents WHERE path = ?", (doc.path,)).fetchone()
            if row and row[0] == doc.sha256:
                unchanged += 1
                continue
            self._delete_doc(cur, doc.path)
            cur.execute(
                "INSERT INTO documents(path, title, project, topic, updated, sha256, indexed_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (doc.path, doc.title, doc.project, doc.topic, doc.updated, doc.sha256, now),
            )
            for ch in chunk_document(doc):
                self._insert_chunk(cur, ch)
                written += 1
            indexed += 1
        self._conn.commit()
        return IndexReport(len(documents), indexed, unchanged, written)

    def search(
        self, query: str, k: int = 5, project: str | None = None, topic: str | None = None
    ) -> list[SearchHit]:
        sql = (
            "SELECT c.id, c.document_path, c.heading, c.position, c.text, c.project, c.topic, d.title, "
            "bm25(chunks_fts, 3.0, 1.0) AS rank FROM chunks_fts f "
            "JOIN chunks c ON c.id = f.chunk_id JOIN documents d ON d.path = c.document_path "
            "WHERE chunks_fts MATCH ?"
        )
        params: list[object] = [_fts_query(query)]
        if project:
            sql += " AND c.project = ?"
            params.append(project)
        if topic:
            sql += " AND c.topic = ?"
            params.append(topic)
        sql += " ORDER BY rank LIMIT ?"
        params.append(k * 6)  # over-fetch, then keep the best chunk per document
        rows = self._conn.execute(sql, params).fetchall()
        hits: list[SearchHit] = []
        seen: set[str] = set()
        for r in rows:
            if r[1] in seen:
                continue
            seen.add(r[1])
            hits.append(
                SearchHit(
                    Chunk(r[0], r[1], r[2], r[3], r[4], r[5], r[6]),
                    score=round(-float(r[8]), 4),
                    document_title=r[7],
                )
            )
            if len(hits) == k:
                break
        return hits

    def status(self) -> KnowledgeStatus:
        c = self._conn
        docs = c.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        chunks = c.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        by_p = dict(
            c.execute("SELECT project, COUNT(*) FROM documents GROUP BY project ORDER BY 2 DESC").fetchall()
        )
        by_t = dict(
            c.execute("SELECT topic, COUNT(*) FROM documents GROUP BY topic ORDER BY 2 DESC").fetchall()
        )
        last = c.execute("SELECT MAX(indexed_at) FROM documents").fetchone()[0]
        return KnowledgeStatus(docs, chunks, by_p, by_t, last)

    # ── helpers ─────────────────────────────────────────────────────────────
    def _delete_doc(self, cur: sqlite3.Cursor, path: str) -> None:
        ids = [r[0] for r in cur.execute("SELECT id FROM chunks WHERE document_path = ?", (path,)).fetchall()]
        if ids:
            cur.executemany("DELETE FROM chunks_fts WHERE chunk_id = ?", [(i,) for i in ids])
        cur.execute("DELETE FROM chunks WHERE document_path = ?", (path,))
        cur.execute("DELETE FROM documents WHERE path = ?", (path,))

    @staticmethod
    def _insert_chunk(cur: sqlite3.Cursor, ch: Chunk) -> None:
        cur.execute(
            "INSERT INTO chunks(id, document_path, heading, position, text, project, topic) "
            "VALUES (?,?,?,?,?,?,?)",
            (ch.id, ch.document_path, ch.heading, ch.position, ch.text, ch.project, ch.topic),
        )
        cur.execute(
            "INSERT INTO chunks_fts(heading, text, project, topic, chunk_id) VALUES (?,?,?,?,?)",
            (ch.heading, ch.text, ch.project, ch.topic, ch.id),
        )


__all__ = ["SqliteFts5Store"]
