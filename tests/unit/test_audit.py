"""Audit trail (F-09, P7): events are hashed, append-only, and the sink has no rewrite path."""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

import pytest

import maestro.infrastructure.audit.jsonl_append_only as sink_module
from maestro.application.audit import Audited, AuditTail
from maestro.domain.audit import AuditEvent, input_hash, new_correlation_id
from maestro.infrastructure.audit.jsonl_append_only import JsonlAppendOnlyAuditSink


def _event(
    action: str = "kb_search", status: str = "ok", ts: str = "2026-12-02T10:00:00.000+00:00"
) -> AuditEvent:
    return AuditEvent(
        correlation_id=new_correlation_id(),
        timestamp=ts,
        actor="mcp",
        action=action,
        input_hash=input_hash({"q": "x"}),
        status="ok" if status == "ok" else "error",
        duration_ms=3,
    )


def test_input_hash_is_stable_and_order_insensitive() -> None:
    assert input_hash({"a": 1, "b": [1, 2]}) == input_hash({"b": [1, 2], "a": 1})
    assert input_hash({"a": 1}) != input_hash({"a": 2})
    assert re.fullmatch(r"[0-9a-f]{64}", input_hash("texto"))


def test_append_writes_one_json_line_per_event_in_monthly_file(tmp_path: Path) -> None:
    sink = JsonlAppendOnlyAuditSink(tmp_path / "audit")
    sink.append(_event("a"))
    sink.append(_event("b", ts="2026-12-15T10:00:00.000+00:00"))
    sink.append(_event("c", ts="2027-01-01T00:00:00.000+00:00"))
    files = sorted(p.name for p in (tmp_path / "audit").glob("*.jsonl"))
    assert files == ["2026-12.jsonl", "2027-01.jsonl"]
    lines = (tmp_path / "audit" / "2026-12.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and all(json.loads(line)["actor"] == "mcp" for line in lines)
    assert [e.action for e in sink.tail(10)] == ["a", "b", "c"]
    assert [e.action for e in sink.tail(2)] == ["b", "c"]
    assert sink.tail(0) == []


def test_tail_on_missing_dir_is_empty(tmp_path: Path) -> None:
    assert JsonlAppendOnlyAuditSink(tmp_path / "nope").tail() == []
    assert AuditTail(JsonlAppendOnlyAuditSink(tmp_path / "nope")).execute() == []


def test_sink_module_has_no_rewrite_or_delete_path() -> None:
    """P7: the only file mode in the sink is append; nothing truncates, rewrites or removes."""
    src = inspect.getsource(sink_module)
    forbidden = [
        r"open\([^)]*[\"'](w|w\+|r\+|a\+|x)[\"']",
        r"write_text\(",
        r"write_bytes\(",
        r"unlink\(",
        r"rmtree\(",
        r"truncate\(",
        r"os\.remove",
        r"os\.rename",
        r"replace\(",
    ]
    for pattern in forbidden:
        assert not re.search(pattern, src), f"forbidden write path in audit sink: {pattern}"
    assert re.search(r"open\(\s*[\"']a[\"']", src)


def test_audited_records_ok_and_error_with_actor_and_hash(tmp_path: Path) -> None:
    sink = JsonlAppendOnlyAuditSink(tmp_path)
    audited = Audited(sink=sink, actor="cli")
    assert audited.run("sum", {"a": 1, "b": 2}, lambda: 3, model="dry", verdict="ok") == 3

    def boom() -> None:
        msg = "no"
        raise RuntimeError(msg)

    with pytest.raises(RuntimeError):
        audited.run("explode", {"x": 1}, boom, correlation_id="fixed-id")
    ok, err = sink.tail(2)
    assert (ok.actor, ok.action, ok.status, ok.model, ok.verdict) == ("cli", "sum", "ok", "dry", "ok")
    assert ok.input_hash == input_hash({"a": 1, "b": 2})
    assert (err.action, err.status, err.error, err.correlation_id) == (
        "explode",
        "error",
        "RuntimeError",
        "fixed-id",
    )
    assert all(k not in json.dumps(ok.to_dict()) for k in ('"a": 1', "payload"))
