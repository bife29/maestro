"""CA-03: the MCP server exposes exactly the allow-listed tools, refuses others, and audits every call."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.client.client import Client
from mcp.types import CallToolResult
from typer.testing import CliRunner

from maestro.domain.audit import AuditEvent
from maestro.infrastructure.audit.jsonl_append_only import JsonlAppendOnlyAuditSink
from maestro.infrastructure.config import load_settings
from maestro.infrastructure.devops.local_json import LocalJsonProvider
from maestro.infrastructure.kb.sqlite_fts5 import SqliteFts5Store
from maestro.presentation.cli.app import app
from maestro.presentation.mcp.server import MANIFEST_PATH, Deps, build_server, load_manifest

EXPECTED = ["list_repositories", "get_pull_request", "dora_metrics", "kb_search", "kb_status", "audit_tail"]


@pytest.fixture(scope="module")
def workspace(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seed + index once for the module (same flow as `maestro demo`)."""
    root = tmp_path_factory.mktemp("mcp")
    cfg = root / "maestro.toml"
    cfg.write_text(
        f'[devops]\nprovider = "local"\ndata_dir = "{(root / "data").as_posix()}"\n'
        f"[seed]\ndefault = 7\nmonths = 3\n"
        f'[kb]\npath = "{(root / "kb.sqlite").as_posix()}"\nsources = ["{(root / "docs").as_posix()}"]\n'
        f'[audit]\ndir = "{(root / "audit").as_posix()}"\n',
        encoding="utf-8",
    )
    runner = CliRunner()
    assert runner.invoke(app, ["seed", "--config", str(cfg)]).exit_code == 0
    assert runner.invoke(app, ["kb", "index", "--config", str(cfg)]).exit_code == 0
    return root


def _deps(root: Path, audit_dir: Path) -> Deps:
    settings = load_settings(root / "maestro.toml")
    return Deps(
        provider=LocalJsonProvider(settings.devops.data_dir),
        store=SqliteFts5Store(settings.kb.path),
        audit=JsonlAppendOnlyAuditSink(audit_dir),
    )


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


async def _session(
    server: Any, calls: list[tuple[str, dict[str, Any]]]
) -> tuple[list[str], list[CallToolResult]]:
    async with Client(server) as client:
        listed = sorted(t.name for t in (await client.list_tools()).tools)
        results = [await client.call_tool(name, args) for name, args in calls]
    return listed, results


def test_manifest_is_read_only_allow_list() -> None:
    m = load_manifest(MANIFEST_PATH)
    assert list(m.names) == EXPECTED
    assert all(t.read_only for t in m.tools) and all(t.description for t in m.tools)


def test_manifest_rejects_write_tools_and_unknown_version(tmp_path: Path) -> None:
    bad = tmp_path / "tools.yaml"
    bad.write_text("version: 1\ntools:\n  - name: drop\n    read_only: false\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not read_only"):
        load_manifest(bad)
    bad.write_text("version: 2\ntools: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        load_manifest(bad)


def test_manifest_tool_without_implementation_fails_at_startup(workspace: Path, tmp_path: Path) -> None:
    manifest = tmp_path / "tools.yaml"
    manifest.write_text("version: 1\ntools:\n  - name: ghost\n    read_only: true\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ghost"):
        build_server(
            load_settings(workspace / "maestro.toml"), manifest, _deps(workspace, tmp_path / "audit")
        )


def test_server_lists_exactly_manifest_tools_refuses_others_and_audits_each_call(
    workspace: Path, tmp_path: Path
) -> None:
    audit_dir = tmp_path / "audit"
    server = build_server(load_settings(workspace / "maestro.toml"), deps=_deps(workspace, audit_dir))
    listed, (status, search, dora, repos, pr, unknown) = _run(
        _session(
            server,
            [
                ("kb_status", {}),
                ("kb_search", {"query": "outbox broker", "k": 2}),
                ("dora_metrics", {"months": 3}),
                ("list_repositories", {}),
                ("get_pull_request", {"pull_request_id": "does-not-exist"}),
                ("drop_database", {}),
            ],
        )
    )
    assert listed == sorted(EXPECTED)

    assert status.structured_content["documents"] == 40
    assert 1 <= len(search.structured_content["hits"]) <= 2 and search.structured_content["sources"]
    assert dora.structured_content["result"] and "levels" in dora.structured_content["result"][0]
    assert len(repos.structured_content["result"]) >= 1
    assert pr.structured_content == {"result": None}
    assert unknown.is_error and "drop_database" in unknown.content[0].text  # type: ignore[union-attr]

    lines = [
        json.loads(line)
        for line in (audit_dir / sorted(p.name for p in audit_dir.iterdir())[0]).read_text().splitlines()
    ]
    assert [line["action"] for line in lines] == [
        "kb_status",
        "kb_search",
        "dora_metrics",
        "list_repositories",
        "get_pull_request",
    ]
    assert all(line["actor"] == "mcp" and line["status"] == "ok" for line in lines)
    assert all("outbox" not in json.dumps(line) for line in lines), (
        "payload must not be stored, only its hash"
    )


def test_audit_tail_tool_reads_the_trail_it_is_part_of(workspace: Path, tmp_path: Path) -> None:
    server = build_server(
        load_settings(workspace / "maestro.toml"), deps=_deps(workspace, tmp_path / "audit")
    )
    _, (_, tail) = _run(_session(server, [("kb_status", {}), ("audit_tail", {"n": 5})]))
    actions = [e["action"] for e in tail.structured_content["result"]]
    assert actions == ["kb_status"]  # audit_tail's own line is appended after it returns


def test_cli_audit_tail_and_mcp_help(workspace: Path) -> None:
    runner = CliRunner()
    cfg = str(workspace / "maestro.toml")
    empty = runner.invoke(app, ["audit", "tail", "--config", cfg])
    assert empty.exit_code == 0 and "empty" in empty.output
    JsonlAppendOnlyAuditSink(load_settings(Path(cfg)).audit.dir).append(
        AuditEvent(
            correlation_id="c" * 32,
            timestamp="2026-12-02T10:00:00.000+00:00",
            actor="cli",
            action="x",
            input_hash="h" * 64,
            status="ok",
            duration_ms=1,
        )
    )
    shown = runner.invoke(app, ["audit", "tail", "--config", cfg, "--json"])
    assert shown.exit_code == 0 and json.loads(shown.output)[0]["action"] == "x"
    assert runner.invoke(app, ["mcp", "serve", "--help"]).exit_code == 0
