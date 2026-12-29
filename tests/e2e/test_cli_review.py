"""End-to-end (CA-04, part 1): seed → kb index → `maestro review` with the `dry` provider."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from maestro.presentation.cli.app import app

runner = CliRunner()


def _config(tmp_path: Path) -> Path:
    d = tmp_path.as_posix()
    cfg = tmp_path / "maestro.toml"
    cfg.write_text(
        f'[devops]\nprovider = "local"\ndata_dir = "{d}/data"\n'
        "[seed]\ndefault = 42\nmonths = 2\n"
        f'[kb]\npath = "{d}/kb.sqlite"\nsources = ["{d}/docs"]\nnotes_dir = "{d}/docs/notas"\n'
        f'[audit]\ndir = "{d}/audit"\n',
        encoding="utf-8",
    )
    return cfg


def test_review_flow_small_and_large_pr(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    assert runner.invoke(app, ["seed", "--config", str(cfg)]).exit_code == 0
    assert runner.invoke(app, ["kb", "index", "--config", str(cfg)]).exit_code == 0
    out = tmp_path / "out"

    small = runner.invoke(app, ["review", "PR-07", "--config", str(cfg), "--out", str(out), "--json"])
    assert small.exit_code == 0, small.output
    payload = json.loads(small.output)
    assert payload["verdict"]["verdict"] == "REPROVADO" and payload["llm_called"] and payload["gate_passed"]
    titles = {f["title"] for f in payload["verdict"]["findings"]}
    assert {"Segredo em código", "SQL montado por concatenação"} <= titles
    assert all(f["source"] for f in payload["verdict"]["findings"])  # grounded in the seeded KB
    assert len(payload["citations"]) == 6
    parecer = out / "review-PR-07.md"
    assert parecer.exists() and payload["output_path"] == str(parecer)
    md = parecer.read_text(encoding="utf-8")
    assert md.startswith("> ⚠️ **Parecer gerado por IA") and "🔴 REPROVADO" in md and "sk-live" not in md

    large = runner.invoke(app, ["review", "PR-13", "--config", str(cfg), "--out", str(out)])
    assert large.exit_code == 0, large.output
    assert "REVISAO_MANUAL" in large.output and "llm skipped" in large.output and "size_gate" in large.output
    assert (out / "review-PR-13.md").exists()

    human = runner.invoke(app, ["review", "PR-07", "--config", str(cfg), "--out", str(out), "--show"])
    assert human.exit_code == 0 and "REPROVADO" in human.output and "## Achados (3)" in human.output

    missing = runner.invoke(app, ["review", "PR-999", "--config", str(cfg), "--out", str(out)])
    assert missing.exit_code == 1 and "not found" in missing.output

    tail = runner.invoke(app, ["audit", "tail", "--config", str(cfg), "-n", "50", "--json"])
    events = json.loads(tail.output)
    actions = [e["action"] for e in events]
    assert actions.count("review.analyze") == 2 and actions.count("review.collect") == 4
    assert all(e["actor"] == "agent" for e in events)
    assert "sk-live" not in tail.output and "merchant_id" not in tail.output


def test_confirm_publishes_locally_and_is_idempotent(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    cfg = _config(tmp_path)
    runner.invoke(app, ["seed", "--config", str(cfg)])
    runner.invoke(app, ["kb", "index", "--config", str(cfg)])
    out = tmp_path / "out"

    first = runner.invoke(app, ["review", "PR-07", "--config", str(cfg), "--out", str(out), "--confirm"])
    assert first.exit_code == 0, first.output
    assert "published via local" in first.output and "vote reject" in first.output
    second = runner.invoke(
        app, ["review", "PR-07", "--config", str(cfg), "--out", str(out), "--confirm", "--json"]
    )
    payload = json.loads(second.output)
    assert payload["published"] and payload["receipt"]["created"] is False
    assert len(list((out / "published").glob("review-PR-07-*.md"))) == 1
    assert not (out / "review-PR-07.md").exists()  # confirmed runs do not leave a dry-run copy

    manual = runner.invoke(app, ["review", "PR-13", "--config", str(cfg), "--out", str(out), "--confirm"])
    assert manual.exit_code == 0 and "no vote" in manual.output and "size_gate" in manual.output

    monkeypatch.delenv("MAESTRO_BOT_TOKEN", raising=False)
    remote = runner.invoke(
        app,
        ["review", "PR-07", "--config", str(cfg), "--out", str(out), "--confirm", "--publish-to", "github"],
    )
    assert (
        remote.exit_code == 2
        and "MAESTRO_BOT_TOKEN" in remote.output
        and "Nothing was published" in remote.output
    )
    assert (
        len(list((out / "published").glob("*.md"))) == 2
    )  # PR-07 + PR-13 only; the failed attempt wrote nothing
