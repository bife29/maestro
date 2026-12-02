"""Audit use cases: wrap any call so it leaves exactly one line in the sink, and read the tail (F-09)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from maestro.domain.audit import Actor, AuditEvent, input_hash, new_correlation_id
from maestro.domain.ports import AuditSink

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Audited:
    """Runs `fn()` and appends one `AuditEvent` whether it succeeds or raises. Input is kept as a hash."""

    sink: AuditSink
    actor: Actor

    def run(
        self,
        action: str,
        payload: Any,
        fn: Callable[[], T],
        *,
        correlation_id: str | None = None,
        model: str | None = None,
        verdict: str | None = None,
    ) -> T:
        cid = correlation_id or new_correlation_id()
        started = time.perf_counter()
        error: str | None = None
        try:
            return fn()
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            self.sink.append(
                AuditEvent(
                    correlation_id=cid,
                    timestamp=AuditEvent.now_iso(),
                    actor=self.actor,
                    action=action,
                    input_hash=input_hash(payload),
                    status="error" if error else "ok",
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    model=model,
                    verdict=verdict,
                    error=error,
                )
            )


@dataclass(frozen=True, slots=True)
class AuditTail:
    sink: AuditSink

    def execute(self, n: int = 20) -> list[AuditEvent]:
        return self.sink.tail(n)
