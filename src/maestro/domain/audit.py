"""Audit trail entities (SPEC F-09, constitution P7).

One `AuditEvent` per agent execution, MCP tool call or publication. Fields are identifiers, hashes and
numbers only — never e-mails, names or diff content (RN-06). The sink that stores them is append-only.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal

Actor = Literal["cli", "mcp", "agent"]


def new_correlation_id() -> str:
    """Opaque id generated at the edge (CLI/MCP) and propagated down to providers."""
    return uuid.uuid4().hex


def input_hash(payload: Any) -> str:
    """Stable SHA-256 of the call input so a line can be matched to a request without storing it."""
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class AuditEvent:
    correlation_id: str
    timestamp: str
    actor: Actor
    action: str
    input_hash: str
    status: Literal["ok", "error"]
    duration_ms: int
    model: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    verdict: str | None = None
    error: str | None = None

    @staticmethod
    def now_iso() -> str:
        return datetime.now(UTC).isoformat(timespec="milliseconds")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuditEvent:
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in known})
