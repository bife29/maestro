"""End-to-end: `maestro observe` over the synthetic seed writes a valid, idempotent history (CA-08)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from maestro.presentation.cli.app import app

runner = CliRunner()


def _config(tmp_path: Path) -> Path:
    cfg = tmp_path / "maestro.toml"
    data_file = (tmp_path / "docs" / "data" / "observatory.json").as_posix()
    cfg.write_text(
        f'[devops]\nprovider = "local"\ndata_dir = "{(tmp_path / "data").as_posix()}"\n'
        f"[seed]\ndefault = 3\nmonths = 3\n"
        f'[observatory]\nmonths = 3\ndata_file = "{data_file}"\n',
        encoding="utf-8",
    )
    return cfg


def test_observe_writes_history(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    assert runner.invoke(app, ["seed", "--config", str(cfg)]).exit_code == 0

    first = runner.invoke(app, ["observe", "--config", str(cfg), "--end", "2026-12-01T00:00:00Z"])
    assert first.exit_code == 0, first.output
    assert "runs=1" in first.output

    second = runner.invoke(app, ["observe", "--config", str(cfg), "--end", "2026-12-01T12:00:00Z"])
    assert second.exit_code == 0 and "runs=1" in second.output

    third = runner.invoke(app, ["observe", "--config", str(cfg), "--end", "2026-12-08T00:00:00Z"])
    assert third.exit_code == 0 and "runs=2" in third.output

    payload = json.loads((tmp_path / "docs" / "data" / "observatory.json").read_text(encoding="utf-8"))
    assert [r["run_date"] for r in payload["runs"]] == ["2026-12-01", "2026-12-08"]
    assert len(payload["runs"][0]["repositories"]) == 6
    assert payload["runs"][0]["source"] == "local"


def test_unknown_provider_is_rejected(tmp_path: Path) -> None:
    cfg = tmp_path / "maestro.toml"
    cfg.write_text('[devops]\nprovider = "nope"\n', encoding="utf-8")
    result = runner.invoke(app, ["metrics", "dora", "--config", str(cfg)])
    assert result.exit_code != 0 and "Unknown devops.provider" in (result.output + str(result.exception))
