"""Code-review domain (SPEC F-07, RN-01…RN-03; constitution P4, P8).

Everything here is pure: the schema the LLM output must satisfy (`ReviewVerdict`), the rules that turn
raw model output into a verdict a human can trust (RN-01 schema → `REVISAO_MANUAL`, RN-03 downgrade),
the size gate that keeps big PRs away from the model (RN-02), stack detection used to ground the review
in the right KB documents, and the explicit state machine of the pipeline. No I/O, no provider, no prompt.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from maestro.domain.entities import PullRequest

SCHEMA_VERSION = "1"
MAX_FINDINGS = 50
# RN-05: data enters the user prompt only between these delimiters, never in the system prompt.
DATA_BLOCK_OPEN, DATA_BLOCK_CLOSE = "<<<DATA:", ">>>"


class Verdict(StrEnum):
    APROVADO = "APROVADO"
    APROVADO_COM_RESSALVA = "APROVADO_COM_RESSALVA"
    REPROVADO = "REPROVADO"
    REVISAO_MANUAL = "REVISAO_MANUAL"


class FindingSeverity(StrEnum):
    BLOCKER = "blocker"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


BLOCKING_SEVERITIES: frozenset[FindingSeverity] = frozenset({FindingSeverity.BLOCKER, FindingSeverity.HIGH})


class ManualReviewReason(StrEnum):
    """Why the pipeline refused to decide and handed the PR to a human."""

    SIZE_GATE = "size_gate"
    SCHEMA_INVALID = "schema_invalid"
    PROVIDER_ERROR = "provider_error"
    COST_LIMIT = "cost_limit"


class Stack(StrEnum):
    PYTHON = "python"
    DOTNET = "dotnet"
    NODE = "node"
    PHP = "php"
    SQL = "sql"
    IAC = "iac"
    UNKNOWN = "unknown"


_EXTENSION_STACK: dict[str, Stack] = {
    ".py": Stack.PYTHON,
    ".pyi": Stack.PYTHON,
    ".cs": Stack.DOTNET,
    ".csproj": Stack.DOTNET,
    ".js": Stack.NODE,
    ".jsx": Stack.NODE,
    ".ts": Stack.NODE,
    ".tsx": Stack.NODE,
    ".mjs": Stack.NODE,
    ".php": Stack.PHP,
    ".sql": Stack.SQL,
    ".tf": Stack.IAC,
    ".yml": Stack.IAC,
    ".yaml": Stack.IAC,
    ".sh": Stack.IAC,
    ".ps1": Stack.IAC,
}


def detect_stack(paths: list[str] | tuple[str, ...]) -> Stack:
    """Majority vote over file extensions; ties resolved by first appearance; no code file → UNKNOWN."""
    votes: Counter[Stack] = Counter()
    order: dict[Stack, int] = {}
    for position, path in enumerate(paths):
        suffix = "." + path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
        stack = _EXTENSION_STACK.get(suffix)
        if stack is None:
            continue
        votes[stack] += 1
        order.setdefault(stack, position)
    if not votes:
        return Stack.UNKNOWN
    return max(votes, key=lambda s: (votes[s], -order[s]))


# ── Schema the model output must satisfy (P4, RN-01) ─────────────────────────────────────────────


class Finding(BaseModel):
    """One concrete problem in the diff. `source` cites the KB chunk that justifies it, when any."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    severity: FindingSeverity
    file: str = Field(min_length=1, max_length=500)
    line: int | None = Field(default=None, ge=1)
    title: str = Field(min_length=3, max_length=200)
    rationale: str = Field(min_length=3, max_length=2_000)
    source: str | None = Field(default=None, max_length=300)

    @property
    def is_blocking(self) -> bool:
        return self.severity in BLOCKING_SEVERITIES


class ReviewVerdict(BaseModel):
    """The only shape a review can take. Anything else is `REVISAO_MANUAL` (RN-01), never an exception."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    schema_version: str = SCHEMA_VERSION
    verdict: Verdict
    summary: str = Field(min_length=1, max_length=4_000)
    findings: tuple[Finding, ...] = Field(default=(), max_length=MAX_FINDINGS)
    process_notes: tuple[str, ...] = Field(default=(), max_length=20)
    next_steps: tuple[str, ...] = Field(default=(), max_length=20)
    manual_review_reason: ManualReviewReason | None = None

    @model_validator(mode="after")
    def _manual_requires_reason(self) -> ReviewVerdict:
        if self.verdict is Verdict.REVISAO_MANUAL and self.manual_review_reason is None:
            msg = "REVISAO_MANUAL requires manual_review_reason"
            raise ValueError(msg)
        if self.verdict is not Verdict.REVISAO_MANUAL and self.manual_review_reason is not None:
            msg = "manual_review_reason is only valid with REVISAO_MANUAL"
            raise ValueError(msg)
        if self.schema_version != SCHEMA_VERSION:
            msg = f"unsupported schema_version {self.schema_version!r}"
            raise ValueError(msg)
        return self

    @property
    def blocking_findings(self) -> int:
        return sum(1 for f in self.findings if f.is_blocking)

    @property
    def allows_vote(self) -> bool:
        """Only decided verdicts may become a vote on the PR; manual review never votes."""
        return self.verdict is not Verdict.REVISAO_MANUAL

    @classmethod
    def manual(
        cls,
        reason: ManualReviewReason,
        summary: str,
        next_steps: tuple[str, ...] = (),
        process_notes: tuple[str, ...] = (),
    ) -> ReviewVerdict:
        return cls(
            verdict=Verdict.REVISAO_MANUAL,
            summary=summary,
            manual_review_reason=reason,
            next_steps=next_steps,
            process_notes=process_notes,
        )


_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def parse_llm_output(text: str) -> ReviewVerdict:
    """RN-01: validate model output; any failure becomes `REVISAO_MANUAL(schema_invalid)` with the cause."""
    candidate = text.strip()
    fenced = _FENCE_RE.match(candidate)
    if fenced:
        candidate = fenced.group(1)
    try:
        return ReviewVerdict.model_validate_json(candidate)
    except ValidationError as exc:
        errors = exc.errors()
        if errors:
            where = ".".join(str(p) for p in errors[0]["loc"]) or "root"
            cause = f"{where}: {errors[0]['msg']}"
        else:
            cause = "root: invalid"
    except (ValueError, TypeError) as exc:  # not even JSON
        cause = f"root: {exc}"
    return ReviewVerdict.manual(
        ManualReviewReason.SCHEMA_INVALID,
        summary="A saída do modelo não obedeceu ao schema do parecer; nada foi decidido automaticamente.",
        next_steps=("Revisar a PR manualmente.", "Verificar o provider/prompt (schema inválido)."),
        process_notes=(f"schema_invalid — {cause}",),
    )


def enforce_approval_policy(verdict: ReviewVerdict, quality_gate_failed: bool = False) -> ReviewVerdict:
    """RN-03: `APROVADO` only with zero blocking findings and a passing quality gate; else downgrade."""
    if verdict.verdict is not Verdict.APROVADO:
        return verdict
    reasons: list[str] = []
    if verdict.blocking_findings:
        reasons.append(f"{verdict.blocking_findings} achado(s) bloqueante(s)")
    if quality_gate_failed:
        reasons.append("quality gate reprovado")
    if not reasons:
        return verdict
    note = "RN-03: rebaixado de APROVADO para APROVADO_COM_RESSALVA — " + "; ".join(reasons)
    return verdict.model_copy(
        update={
            "verdict": Verdict.APROVADO_COM_RESSALVA,
            "process_notes": (*verdict.process_notes, note),
        }
    )


# ── Size gate (RN-02, P8) ─────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class GateResult:
    passed: bool
    files: int
    lines: int
    max_files: int
    max_lines: int

    @property
    def reason(self) -> str | None:
        if self.passed:
            return None
        parts = []
        if self.files > self.max_files:
            parts.append(f"{self.files} arquivos > {self.max_files}")
        if self.lines > self.max_lines:
            parts.append(f"{self.lines} linhas > {self.max_lines}")
        return "; ".join(parts)


@dataclass(frozen=True, slots=True)
class SizeGate:
    max_files: int
    max_lines: int

    def __post_init__(self) -> None:
        if self.max_files < 1 or self.max_lines < 1:
            msg = "SizeGate limits must be >= 1"
            raise ValueError(msg)

    def check(self, pull_request: PullRequest) -> GateResult:
        files, lines = pull_request.files_changed, pull_request.lines_changed
        return GateResult(
            passed=files <= self.max_files and lines <= self.max_lines,
            files=files,
            lines=lines,
            max_files=self.max_files,
            max_lines=self.max_lines,
        )

    def manual_verdict(self, result: GateResult) -> ReviewVerdict:
        """The verdict rendered when the gate fails — lists why and what a human should look at."""
        summary = f"PR acima do porte revisável automaticamente ({result.reason}). O modelo não foi chamado."
        return ReviewVerdict.manual(
            ManualReviewReason.SIZE_GATE,
            summary=summary,
            next_steps=(
                "Dividir a PR em mudanças menores e independentes, se possível.",
                "Revisar manualmente: arquivos novos, pontos de entrada, migrações e configuração.",
                "Confirmar cobertura de testes para o código novo antes de aprovar.",
            ),
            process_notes=(f"RN-02: gate de porte — {result.reason}",),
        )


# ── Pipeline state machine (F-07) ────────────────────────────────────────────────────────────────


class ReviewStage(StrEnum):
    COLLECT = "collect"
    GATE = "gate"
    GROUND = "ground"
    ANALYZE = "analyze"
    VALIDATE = "validate"
    RENDER = "render"
    PUBLISH = "publish"
    DRY_RUN = "dry_run"
    DONE = "done"


TRANSITIONS: dict[ReviewStage, frozenset[ReviewStage]] = {
    ReviewStage.COLLECT: frozenset({ReviewStage.GATE}),
    ReviewStage.GATE: frozenset({ReviewStage.GROUND, ReviewStage.RENDER}),  # RENDER when the gate fails
    ReviewStage.GROUND: frozenset({ReviewStage.ANALYZE}),
    ReviewStage.ANALYZE: frozenset({ReviewStage.VALIDATE, ReviewStage.RENDER}),  # RENDER on provider error
    ReviewStage.VALIDATE: frozenset({ReviewStage.RENDER}),
    ReviewStage.RENDER: frozenset({ReviewStage.PUBLISH, ReviewStage.DRY_RUN}),
    ReviewStage.PUBLISH: frozenset({ReviewStage.DONE}),
    ReviewStage.DRY_RUN: frozenset({ReviewStage.DONE}),
    ReviewStage.DONE: frozenset(),
}


class InvalidTransitionError(ValueError):
    def __init__(self, current: ReviewStage, target: ReviewStage) -> None:
        super().__init__(f"invalid review transition {current.value} -> {target.value}")
        self.current, self.target = current, target


@dataclass(frozen=True, slots=True)
class ReviewState:
    """Immutable cursor over the pipeline; every `advance` returns a new state with the full path kept."""

    stage: ReviewStage = ReviewStage.COLLECT
    path: tuple[ReviewStage, ...] = (ReviewStage.COLLECT,)

    def advance(self, target: ReviewStage) -> ReviewState:
        if target not in TRANSITIONS[self.stage]:
            raise InvalidTransitionError(self.stage, target)
        return ReviewState(stage=target, path=(*self.path, target))

    @property
    def is_done(self) -> bool:
        return self.stage is ReviewStage.DONE

    @property
    def llm_called(self) -> bool:
        return ReviewStage.ANALYZE in self.path


# ── LLM port payloads (NFR 5: timeout, retries, token ceiling, cost) ─────────────────────────────


@dataclass(frozen=True, slots=True)
class LLMRequest:
    """System prompt is static and versioned (RN-05); `user` carries the delimited data blocks."""

    system: str
    user: str
    max_tokens: int
    timeout_s: float
    prompt_version: str

    def __post_init__(self) -> None:
        if self.max_tokens < 1 or self.timeout_s <= 0:
            msg = "LLMRequest requires max_tokens >= 1 and timeout_s > 0"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class LLMResponse:
    text: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    duration_ms: int = 0


class LLMProviderError(RuntimeError):
    """Raised by providers after retries are exhausted; the pipeline turns it into REVISAO_MANUAL."""


def verdict_to_json(verdict: ReviewVerdict) -> str:
    """Canonical JSON used for hashing (RN-04 idempotency) and for the dry provider's output."""
    payload: dict[str, Any] = verdict.model_dump(mode="json")
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


# ── Publication (RN-04, NFR 8) ────────────────────────────────────────────────────────────────────


class Vote(StrEnum):
    APPROVE = "approve"
    APPROVE_WITH_SUGGESTIONS = "approve_with_suggestions"
    REJECT = "reject"


_VOTE_FOR_VERDICT: dict[Verdict, Vote | None] = {
    Verdict.APROVADO: Vote.APPROVE,
    Verdict.APROVADO_COM_RESSALVA: Vote.APPROVE_WITH_SUGGESTIONS,
    Verdict.REPROVADO: Vote.REJECT,
    Verdict.REVISAO_MANUAL: None,
}


def vote_for(verdict: ReviewVerdict) -> Vote | None:
    """Vote the publication may carry. Manual review never votes; nothing here auto-approves a blocker."""
    return _VOTE_FOR_VERDICT[verdict.verdict] if verdict.allows_vote else None


def idempotency_key(provider: str, pull_request_id: str, parecer_json: str) -> str:
    """RN-04: `(provider, pr_id, sha256(parecer))` collapsed into one stable key.

    `parecer_json` is the canonical verdict (`verdict_to_json`), not the rendered Markdown: the Markdown
    carries per-run metadata (correlation id, timestamp) that must not defeat idempotency.
    """
    digest = hashlib.sha256(parecer_json.encode("utf-8")).hexdigest()
    return hashlib.sha256(f"{provider}\n{pull_request_id}\n{digest}".encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class PublishRequest:
    pull_request_id: str
    repository_id: str
    markdown: str
    verdict: Verdict
    vote: Vote | None
    idempotency_key: str
    correlation_id: str


@dataclass(frozen=True, slots=True)
class PublishReceipt:
    provider: str
    created: bool  # False when the same parecer was already published (idempotent replay)
    location: str  # URL, path or id where the parecer lives
    vote_applied: Vote | None
    idempotency_key: str


class PublishError(RuntimeError):
    """Publication refused or failed with a message safe to show the operator (never a token)."""
