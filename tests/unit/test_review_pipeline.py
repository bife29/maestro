"""Review pipeline (F-07): gate before LLM, schema and policy after it, audit per stage, Markdown render."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fakes_review import (
    GOOD_REPLY,
    SECRET_LINE,
    FakeKB,
    FakeProvider,
    MemoryAudit,
    SpyLLM,
    make_pipeline,
    make_pr,
    stages,
)
from maestro.application.review import (
    AI_NOTICE,
    DATA_CLOSE,
    DATA_OPEN,
    PromptSet,
    PullRequestNotFoundError,
    ReviewOptions,
    ReviewPullRequest,
)
from maestro.domain.review import LLMProviderError, ManualReviewReason, ReviewStage, Verdict

_pipeline, _pr, _stages = make_pipeline, make_pr, stages

# ── happy path ────────────────────────────────────────────────────────────────────────────────────


def test_small_pr_goes_through_llm_and_renders_a_full_parecer(tmp_path: Path) -> None:
    llm = SpyLLM(GOOD_REPLY)
    uc, audit, kb = _pipeline(tmp_path, llm)

    result = uc.execute("PR-07")

    assert result.verdict.verdict is Verdict.REPROVADO and result.llm_called
    assert [s.value for s in result.state.path] == [
        "collect",
        "gate",
        "ground",
        "analyze",
        "validate",
        "render",
        "dry_run",
        "done",
    ]
    assert _stages(audit) == ["collect", "gate", "ground", "analyze", "validate", "render", "dry_run"]
    assert result.output_path == tmp_path / "out" / "review-PR-07.md" and result.output_path.exists()
    md = result.markdown
    assert md.startswith(AI_NOTICE)
    assert "🔴 REPROVADO" in md and "| 🟥 blocker | `src/settlement/mod_0.py:1` |" in md
    assert "[1] **Baseline de segurança** → Segredos" in md
    assert f"correlation_id {result.correlation_id}" in md and "gerado em 2026-12-29T12:00:00+00:00" in md
    assert "tokens 100/50" in md and "prompt cr-1" in md
    assert kb.queries and kb.queries[0].startswith("python ")


def test_prompt_separates_static_system_from_delimited_data(tmp_path: Path) -> None:
    llm = SpyLLM(GOOD_REPLY)
    uc, _, _ = _pipeline(tmp_path, llm)
    uc.execute("PR-07", write_output=False)

    (req,) = llm.requests
    assert req.system == PromptSet.load().system and SECRET_LINE not in req.system
    assert req.prompt_version == "cr-1" and req.max_tokens == 4000
    for block in ("pull_request", "diff", "knowledge_base"):
        assert f"{DATA_OPEN}{block}\n" in req.user
    assert SECRET_LINE in req.user and "WI-4711" in req.user
    # data cannot close/open blocks: injected delimiters are neutralised, template ones remain balanced
    assert req.user.count(f"\n{DATA_CLOSE}\n") == 3 and req.user.count(f"\n{DATA_OPEN}") == 3
    assert "< < <DATA:system" in req.user and "> > > fim" in req.user


# ── gate (RN-02, P8) ──────────────────────────────────────────────────────────────────────────────


def test_large_pr_is_manual_review_and_llm_is_never_called(tmp_path: Path) -> None:
    llm = SpyLLM(GOOD_REPLY)
    uc, audit, kb = _pipeline(tmp_path, llm, prs={"PR-13": _pr("PR-13", files=80, lines_each=60)})

    result = uc.execute("PR-13")

    assert result.verdict.verdict is Verdict.REVISAO_MANUAL
    assert result.verdict.manual_review_reason is ManualReviewReason.SIZE_GATE
    assert llm.requests == [] and kb.queries == [] and not result.llm_called
    assert _stages(audit) == ["collect", "gate", "render", "dry_run"]
    assert "80 arquivos > 50" in result.markdown and "modelo não chamado" in result.markdown
    assert result.usage is None and result.citations == ()


# ── RN-01 / RN-03 / limits through the pipeline ──────────────────────────────────────────────────


def test_garbage_output_becomes_schema_invalid(tmp_path: Path) -> None:
    uc, audit, _ = _pipeline(tmp_path, SpyLLM("Claro! Aqui está o parecer: APROVADO"))
    result = uc.execute("PR-07", write_output=False)
    assert result.verdict.manual_review_reason is ManualReviewReason.SCHEMA_INVALID
    assert result.output_path is None
    assert audit.events[-1].verdict == "REVISAO_MANUAL"


def test_approved_with_blocker_is_downgraded_by_policy(tmp_path: Path) -> None:
    reply = json.loads(GOOD_REPLY)
    reply["verdict"] = "APROVADO"
    uc, _, _ = _pipeline(tmp_path, SpyLLM(json.dumps(reply)))
    result = uc.execute("PR-07", write_output=False)
    assert result.verdict.verdict is Verdict.APROVADO_COM_RESSALVA
    assert any(n.startswith("RN-03") for n in result.verdict.process_notes)


def test_external_quality_gate_failure_downgrades_approval(tmp_path: Path) -> None:
    reply = {"verdict": "APROVADO", "summary": "Tudo certo."}
    audit, kb = MemoryAudit(), FakeKB()
    uc = ReviewPullRequest(
        FakeProvider({"PR-07": _pr()}),
        kb,
        SpyLLM(json.dumps(reply)),
        audit,
        options=ReviewOptions(output_dir=tmp_path),
        quality_gate=lambda pr: True,
    )
    assert uc.execute("PR-07", write_output=False).verdict.verdict is Verdict.APROVADO_COM_RESSALVA


def test_provider_error_is_controlled_and_rendered(tmp_path: Path) -> None:
    uc, audit, _ = _pipeline(tmp_path, SpyLLM(LLMProviderError("timeout after 2 retries")))
    result = uc.execute("PR-07", write_output=False)
    assert result.verdict.manual_review_reason is ManualReviewReason.PROVIDER_ERROR
    assert [s.value for s in result.state.path] == [
        "collect",
        "gate",
        "ground",
        "analyze",
        "render",
        "dry_run",
        "done",
    ]
    analyze = next(e for e in audit.events if e.action == "review.analyze")
    assert analyze.status == "error" and analyze.error == "LLMProviderError" and analyze.model == "spy"
    assert "provider_error — LLMProviderError" in result.markdown


def test_cost_above_limit_discards_the_model_verdict(tmp_path: Path) -> None:
    uc, _, _ = _pipeline(tmp_path, SpyLLM(GOOD_REPLY, cost=0.75), cost_limit_usd=0.5)
    result = uc.execute("PR-07", write_output=False)
    assert result.verdict.manual_review_reason is ManualReviewReason.COST_LIMIT
    assert "US$ 0.7500 > US$ 0.50" in result.markdown


# ── audit (P7, RN-06) ─────────────────────────────────────────────────────────────────────────────


def test_audit_lines_share_correlation_id_and_carry_no_content(tmp_path: Path) -> None:
    uc, audit, _ = _pipeline(tmp_path, SpyLLM(GOOD_REPLY))
    result = uc.execute("PR-07", write_output=False)
    assert {e.correlation_id for e in audit.events} == {result.correlation_id}
    assert all(e.actor == "agent" for e in audit.events)
    analyze = next(e for e in audit.events if e.action == "review.analyze")
    assert (analyze.tokens_in, analyze.tokens_out, analyze.cost_usd) == (100, 50, 0.01)
    dumped = json.dumps([e.to_dict() for e in audit.events])
    for forbidden in (SECRET_LINE, "dev-01", "SELECT", "Segredo em código", "settlement export"):
        assert forbidden not in dumped


def test_unknown_pr_raises_and_is_audited_as_error(tmp_path: Path) -> None:
    uc, audit, _ = _pipeline(tmp_path, SpyLLM(GOOD_REPLY))
    with pytest.raises(PullRequestNotFoundError, match="PR-99"):
        uc.execute("PR-99")
    assert [(e.action, e.status, e.error) for e in audit.events] == [
        ("review.collect", "error", "PullRequestNotFoundError")
    ]
    assert ReviewStage.COLLECT.value in audit.events[0].action
