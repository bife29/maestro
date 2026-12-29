"""Publication (T20): idempotent (RN-04), vote only when allowed, bot token required, clear messages."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fakes_review import GOOD_REPLY, SpyLLM
from fakes_review import make_pipeline as _pipeline
from fakes_review import make_pr as _pr
from fakes_review import stages as _stages
from maestro.domain.review import (
    ManualReviewReason,
    PublishError,
    PublishReceipt,
    PublishRequest,
    ReviewStage,
    ReviewVerdict,
    Verdict,
    Vote,
    idempotency_key,
    verdict_to_json,
    vote_for,
)
from maestro.infrastructure.devops.local_publisher import (
    BOT_TOKEN_ENV,
    LocalReviewPublisher,
    require_bot_token,
)
from maestro.infrastructure.factories import build_publisher


class RecordingPublisher:
    def __init__(self) -> None:
        self.requests: list[PublishRequest] = []

    @property
    def name(self) -> str:
        return "recording"

    def publish(self, request: PublishRequest) -> PublishReceipt:
        self.requests.append(request)
        return PublishReceipt(
            self.name, True, f"recording://{request.pull_request_id}", request.vote, request.idempotency_key
        )


# ── domain rules ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [
        (Verdict.APROVADO, Vote.APPROVE),
        (Verdict.APROVADO_COM_RESSALVA, Vote.APPROVE_WITH_SUGGESTIONS),
        (Verdict.REPROVADO, Vote.REJECT),
    ],
)
def test_vote_follows_decided_verdicts(verdict: Verdict, expected: Vote) -> None:
    assert vote_for(ReviewVerdict(verdict=verdict, summary="x")) is expected


def test_manual_review_never_votes() -> None:
    manual = ReviewVerdict.manual(ManualReviewReason.SIZE_GATE, "big")
    assert vote_for(manual) is None


def test_idempotency_key_depends_on_provider_pr_and_parecer() -> None:
    base = idempotency_key("local", "PR-07", "# parecer")
    assert base == idempotency_key("local", "PR-07", "# parecer")
    assert base != idempotency_key("github", "PR-07", "# parecer")
    assert base != idempotency_key("local", "PR-08", "# parecer")
    assert base != idempotency_key("local", "PR-07", "# parecer v2")


# ── pipeline with publisher ───────────────────────────────────────────────────────────────────────


def test_confirmed_run_publishes_instead_of_dry_run(tmp_path: Path) -> None:
    uc, audit, _ = _pipeline(tmp_path, SpyLLM(GOOD_REPLY))
    publisher = RecordingPublisher()

    result = uc.execute("PR-07", publisher=publisher)

    assert result.published and result.receipt and result.receipt.created
    assert ReviewStage.PUBLISH in result.state.path and ReviewStage.DRY_RUN not in result.state.path
    assert _stages(audit)[-1] == "publish" and audit.events[-1].verdict == "REPROVADO"
    (req,) = publisher.requests
    assert req.vote is Vote.REJECT and req.correlation_id == result.correlation_id
    assert req.idempotency_key == idempotency_key("recording", "PR-07", verdict_to_json(result.verdict))
    assert req.markdown.startswith("> ⚠️")
    assert not (tmp_path / "out").exists()  # no dry-run file when publishing


def test_gate_failure_publishes_manual_review_without_vote(tmp_path: Path) -> None:
    uc, _, _ = _pipeline(tmp_path, SpyLLM(GOOD_REPLY), prs={"PR-13": _pr("PR-13", files=80)})
    publisher = RecordingPublisher()
    result = uc.execute("PR-13", publisher=publisher)
    assert result.verdict.verdict is Verdict.REVISAO_MANUAL and publisher.requests[0].vote is None
    assert result.receipt is not None and result.receipt.vote_applied is None


def test_local_publisher_is_idempotent_and_records_vote(tmp_path: Path) -> None:
    uc, _, _ = _pipeline(tmp_path, SpyLLM(GOOD_REPLY))
    publisher = LocalReviewPublisher(tmp_path / "published")

    first = uc.execute("PR-07", publisher=publisher)
    second = uc.execute("PR-07", publisher=publisher)

    assert first.receipt and second.receipt
    assert first.receipt.created and not second.receipt.created
    assert first.receipt.location == second.receipt.location
    files = sorted(p.name for p in (tmp_path / "published").iterdir())
    assert len(files) == 2 and files[0].endswith(".json") and files[1].endswith(".md")
    sidecar = json.loads((tmp_path / "published" / files[0]).read_text(encoding="utf-8"))
    assert sidecar["vote"] == "reject" and sidecar["verdict"] == "REPROVADO"
    assert sidecar["idempotency_key"] == first.receipt.idempotency_key


# ── factory / token ───────────────────────────────────────────────────────────────────────────────


def test_remote_publisher_without_bot_token_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(BOT_TOKEN_ENV, raising=False)
    with pytest.raises(PublishError) as exc:
        build_publisher("github")
    assert BOT_TOKEN_ENV in str(exc.value) and "Nothing was published" in str(exc.value)


def test_remote_publisher_with_token_is_not_implemented_yet_and_never_echoes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(BOT_TOKEN_ENV, "ghp_fake_token_value_for_test")
    with pytest.raises(PublishError) as exc:
        build_publisher("github")
    assert "phase 6" in str(exc.value) and "ghp_fake" not in str(exc.value)
    assert require_bot_token("github") == "ghp_fake_token_value_for_test"


def test_unknown_target_and_local_default(tmp_path: Path) -> None:
    with pytest.raises(PublishError, match="Unknown publish target"):
        build_publisher("gitlab")
    assert build_publisher("local", tmp_path).name == "local"
