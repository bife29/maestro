"""Knowledge base: chunking, FTS5 store (idempotent, ranked, filtered), front-matter loader, notes (CA-02)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from maestro.application.kb import AddNote, AskKnowledgeBase, IndexKnowledgeBase, KnowledgeBaseStatus
from maestro.application.seed_docs import generate_docs, write_docs
from maestro.domain.knowledge import Document, chunk_document
from maestro.infrastructure.kb.markdown_source import MarkdownFolderSource, parse_front_matter
from maestro.infrastructure.kb.sqlite_fts5 import SqliteFts5Store


def _doc(path: str = "a.md", body: str = "", project: str = "p", topic: str = "t") -> Document:
    return Document(path, "Título", project, topic, "2026-01-01", body)


# ── chunking ────────────────────────────────────────────────────────────────
def test_chunks_follow_headings_and_keep_heading_trail() -> None:
    doc = _doc(
        body="# Guia\n\nintro\n\n## Passo 1\n\nfaça A\n\n### Detalhe\n\nmais\n\n## Passo 2\n\nfaça B\n"
    )
    chunks = chunk_document(doc)
    assert [c.heading for c in chunks] == [
        "Guia",
        "Guia > Passo 1",
        "Guia > Passo 1 > Detalhe",
        "Guia > Passo 2",
    ]
    assert [c.position for c in chunks] == [0, 1, 2, 3]
    assert len({c.id for c in chunks}) == 4


def test_long_section_is_split_on_paragraphs() -> None:
    body = "# T\n\n" + "\n\n".join("x" * 400 for _ in range(10))
    chunks = chunk_document(_doc(body=body), max_chars=1000)
    assert len(chunks) >= 4 and all(len(c.text) <= 1000 for c in chunks)


def test_front_matter_parsing() -> None:
    meta, body = parse_front_matter("---\ntitle: X\nproject: p\ntags: [a, b]\n---\n\n# X\n\ncorpo")
    assert meta == {"title": "X", "project": "p", "tags": ["a", "b"]} and body.startswith("# X")


# ── store ───────────────────────────────────────────────────────────────────
@pytest.fixture
def kb(tmp_path: Path) -> tuple[Path, SqliteFts5Store, MarkdownFolderSource]:
    docs_dir = tmp_path / "docs"
    assert write_docs(docs_dir, seed=42, end=datetime(2026, 12, 1, tzinfo=UTC)) == 40
    store = SqliteFts5Store(tmp_path / "kb.sqlite")
    return docs_dir, store, MarkdownFolderSource([docs_dir])


def test_synthetic_docs_are_deterministic_and_citable() -> None:
    a, b = generate_docs(42), generate_docs(42)
    assert [d.render() for d in a] == [d.render() for d in b]
    assert all(d.project and d.topic and d.updated for d in a)


def test_index_is_idempotent_and_reindexes_changed_docs(
    kb: tuple[Path, SqliteFts5Store, MarkdownFolderSource],
) -> None:
    docs_dir, store, source = kb
    first = IndexKnowledgeBase(source, store).execute()
    assert first.documents_indexed == 40 and first.chunks_written > 100
    second = IndexKnowledgeBase(source, store).execute()
    assert second.documents_indexed == 0 and second.documents_unchanged == 40 and second.chunks_written == 0
    target = next(docs_dir.rglob("ADR-001.md"))
    target.write_text(
        target.read_text(encoding="utf-8") + "\n## Adendo\n\nchave de idempotência revisada\n",
        encoding="utf-8",
    )
    third = IndexKnowledgeBase(source, store).execute()
    assert third.documents_indexed == 1 and third.documents_unchanged == 39
    assert KnowledgeBaseStatus(store).execute().documents == 40  # no duplicates


@pytest.mark.parametrize(
    ("query", "expected_path_part"),
    [
        ("rotação de chave derrubou login por dois dias", "post-mortems/PM-03"),
        ("idempotency key pagamento duplicado", "adr/ADR-001"),
        ("dead-letter queue reprocessar mensagens", "runbooks/RB-04"),
        ("SQL por concatenação consulta parametrizada", "padrao/python-05"),
        ("prompt de sistema conteúdo de terceiro schema", "seguranca/baseline-06"),
    ],
)
def test_relevant_document_in_top3(
    kb: tuple[Path, SqliteFts5Store, MarkdownFolderSource], query: str, expected_path_part: str
) -> None:
    _, store, source = kb
    IndexKnowledgeBase(source, store).execute()
    hits = AskKnowledgeBase(store).execute(query, k=3).hits
    assert any(expected_path_part in h.chunk.document_path for h in hits), [
        h.chunk.document_path for h in hits
    ]


def test_filters_by_project_and_topic(kb: tuple[Path, SqliteFts5Store, MarkdownFolderSource]) -> None:
    _, store, source = kb
    IndexKnowledgeBase(source, store).execute()
    ask = AskKnowledgeBase(store)
    only_risk = ask.execute("modelo versão", k=10, project="atlas-risk-engine").hits
    assert only_risk and all(h.chunk.project == "atlas-risk-engine" for h in only_risk)
    only_sec = ask.execute("segredo", k=10, topic="seguranca").hits
    assert only_sec and all(h.chunk.topic == "seguranca" for h in only_sec)
    assert ask.execute("segredo", k=10, project="nao-existe").hits == []


def test_status_counts_by_project_and_topic(kb: tuple[Path, SqliteFts5Store, MarkdownFolderSource]) -> None:
    _, store, source = kb
    IndexKnowledgeBase(source, store).execute()
    s = KnowledgeBaseStatus(store).execute()
    assert s.documents == 40 and sum(s.by_project.values()) == 40 and sum(s.by_topic.values()) == 40
    assert {"arquitetura", "operacao", "incidente", "padrao", "seguranca"} <= set(s.by_topic)
    assert s.last_indexed_at


def test_note_is_written_with_front_matter_and_indexed(
    kb: tuple[Path, SqliteFts5Store, MarkdownFolderSource],
) -> None:
    docs_dir, store, source = kb
    IndexKnowledgeBase(source, store).execute()
    path, report = AddNote(docs_dir / "notas", source, store).execute(
        "Decisão: zebra roxa no cofre",
        "atlas-platform-infra",
        "decisoes",
        "A zebra roxa passa a viver no cofre.",
        now=datetime(2026, 12, 1, tzinfo=UTC),
    )
    assert path.name == "2026-12-01_decisao-zebra-roxa-no-cofre.md" and report.documents_indexed == 1
    assert path.read_text(encoding="utf-8").startswith(
        "---\ntitle: Decisão: zebra roxa no cofre\nproject: atlas-platform-infra"
    )
    hits = AskKnowledgeBase(store).execute("zebra roxa", k=3).hits
    assert hits and hits[0].chunk.document_path.endswith("zebra-roxa-no-cofre.md")
    path2, _ = AddNote(docs_dir / "notas", source, store).execute(
        "Decisão: zebra roxa no cofre",
        "atlas-platform-infra",
        "decisoes",
        "outra",
        now=datetime(2026, 12, 1, tzinfo=UTC),
    )
    assert path2.name.endswith("-2.md")  # never overwrites


def test_documents_without_project_or_topic_are_ignored(tmp_path: Path) -> None:
    (tmp_path / "x.md").write_text("---\ntitle: sem meta\n---\n\n# sem meta\n\ntexto", encoding="utf-8")
    (tmp_path / "y.md").write_text("---\nproject: p\ntopic: t\n---\n\n# ok\n\ntexto", encoding="utf-8")
    docs = MarkdownFolderSource([tmp_path]).load()
    assert [d.path for d in docs] == ["y.md"] and docs[0].title == "ok"
