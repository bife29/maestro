"""`local` publisher: the parecer lands in `out/published/` instead of a real PR thread.

Idempotent (RN-04): the file name carries the idempotency key, so publishing the same parecer twice
returns the existing path with `created=False`. The vote is recorded in a sidecar JSON next to the
Markdown so the demo can show what *would* have been voted — nothing is sent anywhere.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from maestro.domain.review import PublishError, PublishReceipt, PublishRequest

BOT_TOKEN_ENV = "MAESTRO_BOT_TOKEN"  # noqa: S105 — environment variable *name*, not a secret


@dataclass(frozen=True, slots=True)
class LocalReviewPublisher:
    out_dir: Path = Path("out/published")

    @property
    def name(self) -> str:
        return "local"

    def publish(self, request: PublishRequest) -> PublishReceipt:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in request.pull_request_id)
        path = self.out_dir / f"review-{safe_id}-{request.idempotency_key[:12]}.md"
        if path.exists():
            return PublishReceipt(self.name, False, str(path), request.vote, request.idempotency_key)
        path.write_text(request.markdown, encoding="utf-8")
        path.with_suffix(".json").write_text(
            json.dumps(
                {
                    "pull_request_id": request.pull_request_id,
                    "repository_id": request.repository_id,
                    "verdict": request.verdict.value,
                    "vote": request.vote.value if request.vote else None,
                    "idempotency_key": request.idempotency_key,
                    "correlation_id": request.correlation_id,
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return PublishReceipt(self.name, True, str(path), request.vote, request.idempotency_key)


def require_bot_token(provider: str, env: dict[str, str] | None = None) -> str:
    """Remote publishers use the agent's own identity (constitution NFR 1), never the operator's PAT.

    Raises `PublishError` with an actionable message — and without echoing any value — when missing.
    """
    token = (env if env is not None else os.environ).get(BOT_TOKEN_ENV, "").strip()
    if not token:
        msg = (
            f"publishing to {provider!r} requires the {BOT_TOKEN_ENV} environment variable "
            "(a token for the bot identity, not your personal one). Nothing was published."
        )
        raise PublishError(msg)
    return token
