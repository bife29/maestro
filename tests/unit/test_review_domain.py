"""Review domain (F-07): schema as contract (RN-01), approval policy (RN-03), size gate (RN-02), states."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from maestro.domain.entities import ChangedFile, PullRequest
from maestro.domain.review import (
    Finding,
    FindingSeverity,
    InvalidTransitionError,
    LLMRequest,
    ManualReviewReason,
    ReviewStage,
    ReviewState,
    ReviewVerdict,
    SizeGate,
    Stack,
    Verdict,
    detect_stack,
    enforce_approval_policy,
    parse_llm_output,
    verdict_to_json,
)

VALID = {
    "verdict": "APROVADO_COM_RESSALVA",
    "summary": "Mudança pequena; um achado de segurança.",
    "findings": [
        {
            "severity": "blocker",
            "file": "src/app/db.py",
            "line": 12,
            "title": "Segredo em código",
            "rationale": "Token literal atribuído a constante.",
            "source": "baseline-seguranca#segredos",
        }
    ],
    "next_steps": ["Mover o segredo para variável de ambiente."],
}


def _pr(files: int, lines_each: int = 10, ext: str = ".py") -> PullRequest:
    return PullRequest(
        id="PR-1",
        repository_id="atlas-x",
        title="t",
        author_id="anon",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        first_review_at=None,
        merged_at=None,
        review_rounds=0,
        ai_reviewed=False,
        files=tuple(ChangedFile(f"src/f{i}{ext}", lines_each, 0) for i in range(files)),
    )


# ── RN-01: schema ─────────────────────────────────────────────────────────────────────────────────


def test_valid_json_parses_and_counts_blocking_findings() -> None:
    verdict = parse_llm_output(json.dumps(VALID))
    assert verdict.verdict is Verdict.APROVADO_COM_RESSALVA
    assert verdict.blocking_findings == 1 and verdict.allows_vote
    assert verdict.findings[0].is_blocking and verdict.findings[0].source == "baseline-seguranca#segredos"


def test_fenced_json_is_accepted() -> None:
    fenced = "```json\n" + json.dumps(VALID) + "\n```"
    assert parse_llm_output(fenced).verdict is Verdict.APROVADO_COM_RESSALVA


@pytest.mark.parametrize(
    "text",
    [
        "not json at all",
        json.dumps({**VALID, "verdict": "SHIP_IT"}),
        json.dumps({**VALID, "approve_anyway": True}),  # extra key → forbid
        json.dumps({**VALID, "verdict": "REVISAO_MANUAL"}),  # manual without reason
        json.dumps({**VALID, "schema_version": "99"}),
        json.dumps({**VALID, "findings": [{**VALID["findings"][0], "line": 0}]}),  # type: ignore[dict-item]
        json.dumps({**VALID, "summary": ""}),
    ],
)
def test_invalid_output_becomes_manual_review_never_exception(text: str) -> None:
    verdict = parse_llm_output(text)
    assert verdict.verdict is Verdict.REVISAO_MANUAL
    assert verdict.manual_review_reason is ManualReviewReason.SCHEMA_INVALID
    assert not verdict.allows_vote
    assert any(note.startswith("schema_invalid — ") for note in verdict.process_notes)


def test_decided_verdict_cannot_carry_manual_reason() -> None:
    with pytest.raises(ValidationError):
        ReviewVerdict(
            verdict=Verdict.APROVADO, summary="ok", manual_review_reason=ManualReviewReason.SIZE_GATE
        )


def test_verdict_is_frozen_and_json_is_canonical() -> None:
    verdict = parse_llm_output(json.dumps(VALID))
    with pytest.raises(ValidationError):
        verdict.verdict = Verdict.APROVADO  # type: ignore[misc]
    a = verdict_to_json(verdict)
    b = verdict_to_json(ReviewVerdict.model_validate_json(a))
    assert a == b and '"schema_version": "1"' in a


# ── RN-03: approval policy ────────────────────────────────────────────────────────────────────────


def _finding(sev: FindingSeverity) -> Finding:
    return Finding(severity=sev, file="a.py", title="Algo", rationale="Porque sim.")


@pytest.mark.parametrize(
    ("findings", "gate_failed", "expected"),
    [
        ((), False, Verdict.APROVADO),
        ((FindingSeverity.LOW, FindingSeverity.INFO), False, Verdict.APROVADO),
        ((FindingSeverity.HIGH,), False, Verdict.APROVADO_COM_RESSALVA),
        ((FindingSeverity.BLOCKER,), False, Verdict.APROVADO_COM_RESSALVA),
        ((), True, Verdict.APROVADO_COM_RESSALVA),
    ],
)
def test_approved_only_without_blocking_findings_and_with_passing_gate(
    findings: tuple[FindingSeverity, ...], gate_failed: bool, expected: Verdict
) -> None:
    verdict = ReviewVerdict(verdict=Verdict.APROVADO, summary="ok", findings=tuple(map(_finding, findings)))
    result = enforce_approval_policy(verdict, quality_gate_failed=gate_failed)
    assert result.verdict is expected
    if expected is not Verdict.APROVADO:
        assert any(n.startswith("RN-03") for n in result.process_notes)
        assert verdict.verdict is Verdict.APROVADO  # original untouched


def test_policy_never_upgrades_or_touches_other_verdicts() -> None:
    reprovado = ReviewVerdict(verdict=Verdict.REPROVADO, summary="x")
    assert enforce_approval_policy(reprovado, quality_gate_failed=True) is reprovado
    manual = ReviewVerdict.manual(ManualReviewReason.PROVIDER_ERROR, "down")
    assert enforce_approval_policy(manual) is manual


# ── RN-02: size gate ──────────────────────────────────────────────────────────────────────────────


def test_size_gate_blocks_on_files_or_lines_and_explains() -> None:
    gate = SizeGate(max_files=50, max_lines=3000)
    assert gate.check(_pr(50, 60)).passed  # exactly at both limits → passes
    by_files = gate.check(_pr(80, 1))
    assert not by_files.passed and by_files.reason == "80 arquivos > 50"
    by_lines = gate.check(_pr(10, 400))
    assert not by_lines.passed and by_lines.reason == "4000 linhas > 3000"
    both = gate.check(_pr(51, 100))
    assert both.reason == "51 arquivos > 50; 5100 linhas > 3000"


def test_size_gate_manual_verdict_cites_rule_and_checklist() -> None:
    gate = SizeGate(max_files=5, max_lines=100)
    verdict = gate.manual_verdict(gate.check(_pr(6)))
    assert verdict.verdict is Verdict.REVISAO_MANUAL
    assert verdict.manual_review_reason is ManualReviewReason.SIZE_GATE
    assert "6 arquivos > 5" in verdict.summary and len(verdict.next_steps) >= 2
    assert verdict.process_notes == ("RN-02: gate de porte — 6 arquivos > 5",)


def test_size_gate_rejects_nonsense_limits() -> None:
    with pytest.raises(ValueError, match=">= 1"):
        SizeGate(max_files=0, max_lines=10)


# ── stack detection ───────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        (["src/a.py", "tests/test_a.py", "README.md"], Stack.PYTHON),
        (["Api/Program.cs", "Api/Api.csproj"], Stack.DOTNET),
        (["web/app.tsx", "web/index.js", "infra/main.tf"], Stack.NODE),
        (["a.py", "b.cs"], Stack.PYTHON),  # tie → first seen
        (["README.md", "LICENSE", "Makefile"], Stack.UNKNOWN),
        ([], Stack.UNKNOWN),
        (["deploy/k8s.yaml", "deploy/vars.yml", "x.php"], Stack.IAC),
    ],
)
def test_detect_stack_by_majority_extension(paths: list[str], expected: Stack) -> None:
    assert detect_stack(paths) is expected


# ── pipeline states ───────────────────────────────────────────────────────────────────────────────


def test_happy_path_and_gate_shortcut_are_valid_paths() -> None:
    full = ReviewState()
    for stage in (
        ReviewStage.GATE,
        ReviewStage.GROUND,
        ReviewStage.ANALYZE,
        ReviewStage.VALIDATE,
        ReviewStage.RENDER,
        ReviewStage.DRY_RUN,
        ReviewStage.DONE,
    ):
        full = full.advance(stage)
    assert full.is_done and full.llm_called and len(full.path) == 8

    short = ReviewState().advance(ReviewStage.GATE).advance(ReviewStage.RENDER).advance(ReviewStage.PUBLISH)
    assert not short.llm_called and short.advance(ReviewStage.DONE).is_done


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (ReviewStage.COLLECT, ReviewStage.ANALYZE),  # cannot skip the gate
        (ReviewStage.GATE, ReviewStage.PUBLISH),
        (ReviewStage.VALIDATE, ReviewStage.ANALYZE),  # no going back
        (ReviewStage.DONE, ReviewStage.COLLECT),
    ],
)
def test_invalid_transitions_raise(current: ReviewStage, target: ReviewStage) -> None:
    state = ReviewState(stage=current, path=(current,))
    with pytest.raises(InvalidTransitionError, match=f"{current.value} -> {target.value}"):
        state.advance(target)


def test_llm_request_validates_limits() -> None:
    LLMRequest(system="s", user="u", max_tokens=1, timeout_s=0.1, prompt_version="v1")
    with pytest.raises(ValueError, match="max_tokens"):
        LLMRequest(system="s", user="u", max_tokens=0, timeout_s=1, prompt_version="v1")
