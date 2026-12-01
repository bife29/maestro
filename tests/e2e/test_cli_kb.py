"""End-to-end: seed writes docs → kb index → kb ask / status / note through the CLI."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from maestro.presentation.cli.app import app

runner = CliRunner()


def _config(tmp_path: Path) -> Path:
    cfg = tmp_path / "maestro.toml"
    docs = (tmp_path / "docs").as_posix()
    kb_path = (tmp_path / "kb.sqlite").as_posix()
    cfg.write_text(
        f'[devops]\nprovider = "local"\ndata_dir = "{(tmp_path / "data").as_posix()}"\n'
        f"[seed]\ndefault = 5\nmonths = 2\n"
        f'[kb]\npath = "{kb_path}"\nsources = ["{docs}"]\nnotes_dir = "{docs}/notas"\n',
        encoding="utf-8",
    )
    return cfg


def test_kb_flow(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    seeded = runner.invoke(app, ["seed", "--config", str(cfg)])
    assert seeded.exit_code == 0 and "40 synthetic documents" in seeded.output

    idx = runner.invoke(app, ["kb", "index", "--config", str(cfg)])
    assert idx.exit_code == 0 and "40 indexed" in idx.output
    again = runner.invoke(app, ["kb", "index", "--config", str(cfg)])
    assert "0 indexed" in again.output and "40 unchanged" in again.output

    ask = runner.invoke(
        app, ["kb", "ask", "outbox transacional broker", "--config", str(cfg), "--top", "3", "--json"]
    )
    assert ask.exit_code == 0, ask.output
    hits = json.loads(ask.output)
    assert hits and any("ADR-002" in h["path"] or "PM-06" in h["path"] for h in hits)

    human = runner.invoke(app, ["kb", "ask", "outbox", "--config", str(cfg), "-p", "atlas-ledger-worker"])
    assert human.exit_code == 0 and "sources:" in human.output

    status = runner.invoke(app, ["kb", "status", "--config", str(cfg)])
    assert status.exit_code == 0 and "40 documents" in status.output

    note = runner.invoke(
        app,
        [
            "kb",
            "note",
            "Decidimos usar OIDC para o backoffice.",
            "--title",
            "IdP do backoffice",
            "-p",
            "atlas-payments-api",
            "-t",
            "decisoes",
            "--config",
            str(cfg),
        ],
    )
    assert note.exit_code == 0 and "1 document(s) re-indexed" in note.output
    found = runner.invoke(app, ["kb", "ask", "OIDC backoffice", "--config", str(cfg), "--json"])
    assert "idp-do-backoffice" in found.output

    out = tmp_path / "site" / "kb.json"
    exported = runner.invoke(app, ["kb", "export", "--config", str(cfg), "--out", str(out)])
    assert exported.exit_code == 0 and out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1 and len(payload["documents"]) == 41
    assert {"id", "path", "title", "heading", "project", "topic", "text"} <= set(payload["chunks"][0])
