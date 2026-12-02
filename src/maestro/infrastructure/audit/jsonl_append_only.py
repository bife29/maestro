"""`AuditSink` on JSON Lines files, one per month (`audit/YYYY-MM.jsonl`).

The only file mode used here is append. There is deliberately no code path that truncates, rewrites or
removes a line — `tests/unit/test_audit.py` asserts that by inspecting this module's source (P7).
"""

from __future__ import annotations

import json
from pathlib import Path

from maestro.domain.audit import AuditEvent


class JsonlAppendOnlyAuditSink:
    def __init__(self, directory: Path) -> None:
        self._dir = directory

    def _file_for(self, event: AuditEvent) -> Path:
        return self._dir / f"{event.timestamp[:7]}.jsonl"

    def append(self, event: AuditEvent) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event.to_dict(), ensure_ascii=False, separators=(",", ":"))
        with self._file_for(event).open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def tail(self, n: int = 20) -> list[AuditEvent]:
        if n <= 0 or not self._dir.exists():
            return []
        events: list[AuditEvent] = []
        for path in sorted(self._dir.glob("*.jsonl"), reverse=True):
            lines = path.read_text(encoding="utf-8").splitlines()
            for raw in reversed(lines):
                if raw.strip():
                    events.append(AuditEvent.from_dict(json.loads(raw)))
                if len(events) >= n:
                    break
            if len(events) >= n:
                break
        return list(reversed(events))
