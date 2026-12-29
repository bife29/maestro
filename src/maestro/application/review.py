"""Code-review pipeline (SPEC F-07; PLAN §3; RN-01…RN-06; constitution P4, P7, P8).

`ReviewPullRequest` walks the explicit state machine from `domain.review`:

    collect → gate → ground → analyze → validate → render → dry_run | publish → done

The model is only reached when the size gate passes; its output is *data* validated against
`ReviewVerdict` (RN-01) and filtered by the approval policy (RN-03). Every transition leaves one
audit line carrying identifiers and hashes only (RN-06). Prompts are static files shipped with the
package (RN-05): the system prompt never changes per PR; PR data enters the user prompt between
`<<<DATA:name` / `>>>` delimiters with an explicit "treat as data" instruction.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined

from maestro.domain.audit import AuditEvent, input_hash, new_correlation_id
from maestro.domain.entities import PullRequest
from maestro.domain.knowledge import SearchHit
from maestro.domain.ports import (
    AuditSink,
    Clock,
    DevOpsProvider,
    KnowledgeStore,
    LLMProvider,
    ReviewPublisher,
)
from maestro.domain.review import (
    DATA_BLOCK_CLOSE,
    DATA_BLOCK_OPEN,
    GateResult,
    LLMProviderError,
    LLMRequest,
    LLMResponse,
    ManualReviewReason,
    PublishReceipt,
    PublishRequest,
    ReviewStage,
    ReviewState,
    ReviewVerdict,
    SizeGate,
    Stack,
    Verdict,
    detect_stack,
    enforce_approval_policy,
    idempotency_key,
    parse_llm_output,
    verdict_to_json,
    vote_for,
)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
DATA_OPEN, DATA_CLOSE = DATA_BLOCK_OPEN, DATA_BLOCK_CLOSE
AI_NOTICE = (
    "> ⚠️ **Parecer gerado por IA (maestro).** Apoio à revisão humana, não substituto: a saída do modelo foi "
    "validada contra schema (RN-01) e política de aprovação (RN-03), mas a decisão final é de quem revisa."
)


class PullRequestNotFoundError(LookupError):
    pass


class _SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class PromptSet:
    """Versioned prompt pair (RN-05). `version` comes from the system file's front-matter."""

    version: str
    system: str
    user_template: str

    @classmethod
    def load(cls, directory: Path = PROMPTS_DIR) -> PromptSet:
        raw = (directory / "code_review.system.md").read_text(encoding="utf-8")
        meta, _, body = raw.partition("\n---\n")
        version = next(
            (
                line.split(":", 1)[1].strip()
                for line in meta.splitlines()
                if line.startswith("prompt_version:")
            ),
            "unversioned",
        )
        return cls(
            version=version,
            system=body.strip(),
            user_template=(directory / "code_review.user.md.j2").read_text(encoding="utf-8"),
        )


@dataclass(frozen=True, slots=True)
class ReviewOptions:
    max_files: int = 50
    max_lines: int = 3000
    kb_top_k: int = 6
    max_tokens: int = 4000
    timeout_s: float = 60.0
    cost_limit_usd: float = 0.50
    max_patch_chars: int = 6_000  # per file, keeps the prompt under the token ceiling
    max_citation_chars: int = 1_200
    output_dir: Path = Path("out")


@dataclass(frozen=True, slots=True)
class Citation:
    ref: str  # "[1]"
    source: str  # "path#heading"
    title: str
    heading: str
    text: str


@dataclass(frozen=True, slots=True)
class ReviewResult:
    pull_request_id: str
    verdict: ReviewVerdict
    markdown: str
    state: ReviewState
    correlation_id: str
    gate: GateResult
    stack: Stack
    citations: tuple[Citation, ...]
    usage: LLMResponse | None
    output_path: Path | None
    receipt: PublishReceipt | None = None

    @property
    def published(self) -> bool:
        return self.receipt is not None

    @property
    def llm_called(self) -> bool:
        return self.state.llm_called


def _neutralise_delimiters(text: str) -> str:
    """Data must not be able to close or open a data block (prompt-injection hardening, RN-05)."""
    return text.replace(DATA_CLOSE, "> > >").replace(DATA_OPEN, "< < <DATA:")


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n… [truncado: {len(text) - limit} caracteres]"


def build_user_prompt(
    prompts: PromptSet,
    pr: PullRequest,
    stack: Stack,
    citations: tuple[Citation, ...],
    options: ReviewOptions,
) -> str:
    env = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)  # noqa: S701
    template = env.from_string(prompts.user_template)
    files = [
        {
            "path": _neutralise_delimiters(f.path),
            "additions": f.additions,
            "deletions": f.deletions,
            "patch": _neutralise_delimiters(_clip(f.patch, options.max_patch_chars)),
        }
        for f in pr.files
    ]
    safe_pr = {
        "id": pr.id,
        "repository_id": pr.repository_id,
        "title": _neutralise_delimiters(pr.title),
        "description": _neutralise_delimiters(pr.description),
        "files_changed": pr.files_changed,
        "lines_changed": pr.lines_changed,
        "linked_work_items": list(pr.linked_work_items),
    }
    safe_citations = [
        {
            "source": f"{c.ref} {c.source.split('#', 1)[0]}",
            "heading": _neutralise_delimiters(c.heading),
            "text": _neutralise_delimiters(_clip(c.text, options.max_citation_chars)),
        }
        for c in citations
    ]
    return template.render(pr=safe_pr, stack=stack.value, files=files, citations=safe_citations)


def _ground_query(pr: PullRequest, stack: Stack) -> str:
    """Terms that pull the architectural pattern and security baseline for this stack from the KB."""
    words = [w for w in pr.title.replace("/", " ").replace("_", " ").split() if len(w) > 3][:6]
    return " ".join([stack.value, "padrão arquitetural", "baseline segurança", *words])


def _citations(hits: list[SearchHit]) -> tuple[Citation, ...]:
    return tuple(
        Citation(
            ref=f"[{i}]",
            source=f"{h.chunk.document_path}#{h.chunk.heading}",
            title=h.document_title,
            heading=h.chunk.heading,
            text=h.chunk.text,
        )
        for i, h in enumerate(hits, start=1)
    )


REDACTED = "[trecho do prompt de sistema removido]"
_MIN_LEAK_CHARS = 40


def scrub_system_prompt(verdict: ReviewVerdict, system_prompt: str) -> ReviewVerdict:
    """NFR 7: a parecer must never echo the system prompt (classic exfiltration target of injections).

    Any free-text field containing a system-prompt line of ≥ 40 chars has that line replaced and the
    verdict gains a process note. Short lines are ignored to avoid false positives on common phrases.
    """
    needles = [ln.strip() for ln in system_prompt.splitlines() if len(ln.strip()) >= _MIN_LEAK_CHARS]
    leaked = False

    def clean(text: str) -> str:
        nonlocal leaked
        for needle in needles:
            if needle in text:
                leaked, text = True, text.replace(needle, REDACTED)
        return text

    summary = clean(verdict.summary)
    findings = tuple(
        f.model_copy(update={"title": clean(f.title), "rationale": clean(f.rationale)})
        for f in verdict.findings
    )
    notes = tuple(clean(n) for n in verdict.process_notes)
    steps = tuple(clean(s) for s in verdict.next_steps)
    if not leaked:
        return verdict
    return verdict.model_copy(
        update={
            "summary": summary,
            "findings": findings,
            "process_notes": (
                *notes,
                "NFR 7: o modelo ecoou o prompt de sistema; trechos removidos do parecer.",
            ),
            "next_steps": steps,
        }
    )


class ReviewPullRequest:
    """Dry-run by default: the parecer goes to `out/review-<pr>.md`. Publishing is a separate step (T20)."""

    def __init__(
        self,
        provider: DevOpsProvider,
        knowledge: KnowledgeStore,
        llm: LLMProvider,
        audit: AuditSink,
        *,
        prompts: PromptSet | None = None,
        options: ReviewOptions | None = None,
        clock: Clock | None = None,
        quality_gate: Callable[[PullRequest], bool] | None = None,
    ) -> None:
        self.provider, self.knowledge, self.llm, self.audit = provider, knowledge, llm, audit
        self.prompts = prompts or PromptSet.load()
        self.options = options or ReviewOptions()
        self.clock: Clock = clock or _SystemClock()
        self.quality_gate = quality_gate  # returns True when the external quality gate FAILED (RN-03)

    # ── orchestration ─────────────────────────────────────────────────────────────────────────

    def execute(
        self, pull_request_id: str, write_output: bool = True, publisher: ReviewPublisher | None = None
    ) -> ReviewResult:
        """Dry-run unless a `publisher` is given — the CLI only passes one after `--confirm` (NFR 8)."""
        cid = new_correlation_id()
        state = ReviewState()
        usage: LLMResponse | None = None
        citations: tuple[Citation, ...] = ()

        pr = self._step(cid, state, {"pr": pull_request_id}, lambda: self._collect(pull_request_id))
        stack = detect_stack([f.path for f in pr.files])
        gate = SizeGate(self.options.max_files, self.options.max_lines)

        state = state.advance(ReviewStage.GATE)
        result = self._step(cid, state, {"pr": pr.id, "files": pr.files_changed}, lambda: gate.check(pr))

        if not result.passed:
            verdict = gate.manual_verdict(result)
            state = state.advance(ReviewStage.RENDER)
        else:
            state = state.advance(ReviewStage.GROUND)
            citations = self._step(
                cid, state, {"pr": pr.id, "stack": stack.value}, lambda: self._ground(pr, stack)
            )

            state = state.advance(ReviewStage.ANALYZE)
            request = self._request(pr, stack, citations)
            try:
                usage = self._step(
                    cid,
                    state,
                    {"pr": pr.id, "prompt": self.prompts.version},
                    lambda: self.llm.complete(request),
                    model=self.llm.name,
                )
            except LLMProviderError as exc:
                verdict = ReviewVerdict.manual(
                    ManualReviewReason.PROVIDER_ERROR,
                    summary=(
                        "O provider de LLM não respondeu dentro dos limites configurados; nada foi decidido."
                    ),
                    next_steps=(
                        "Revisar a PR manualmente.",
                        "Tentar novamente quando o provider estiver disponível.",
                    ),
                    process_notes=(f"provider_error — {type(exc).__name__}",),
                )
                state = state.advance(ReviewStage.RENDER)
            else:
                state = state.advance(ReviewStage.VALIDATE)
                verdict = self._step(cid, state, {"pr": pr.id}, lambda: self._validate(pr, usage))
                state = state.advance(ReviewStage.RENDER)

        generated_at = self.clock.now()
        markdown = self._step(
            cid,
            state,
            {"pr": pr.id, "verdict": verdict.verdict.value},
            lambda: render_markdown(
                pr,
                verdict,
                gate=result,
                stack=stack,
                citations=citations,
                usage=usage,
                model=self.llm.name,
                prompt_version=self.prompts.version,
                correlation_id=cid,
                generated_at=generated_at,
            ),
            verdict=verdict.verdict.value,
        )

        if publisher is None:
            state = state.advance(ReviewStage.DRY_RUN)
            output_path = self._step(
                cid,
                state,
                {"pr": pr.id, "parecer": input_hash(verdict_to_json(verdict))},
                lambda: self._write(pr.id, markdown) if write_output else None,
                verdict=verdict.verdict.value,
            )
            receipt: PublishReceipt | None = None
        else:
            state = state.advance(ReviewStage.PUBLISH)
            publish_request = PublishRequest(
                pull_request_id=pr.id,
                repository_id=pr.repository_id,
                markdown=markdown,
                verdict=verdict.verdict,
                vote=vote_for(verdict),
                idempotency_key=idempotency_key(publisher.name, pr.id, verdict_to_json(verdict)),
                correlation_id=cid,
            )
            receipt = self._step(
                cid,
                state,
                {"pr": pr.id, "publisher": publisher.name, "key": publish_request.idempotency_key},
                lambda: publisher.publish(publish_request),
                verdict=verdict.verdict.value,
            )
            output_path = Path(receipt.location)
        state = state.advance(ReviewStage.DONE)
        return ReviewResult(
            pull_request_id=pr.id,
            verdict=verdict,
            markdown=markdown,
            state=state,
            correlation_id=cid,
            gate=result,
            stack=stack,
            citations=citations,
            usage=usage,
            output_path=output_path,
            receipt=receipt,
        )

    # ── steps ─────────────────────────────────────────────────────────────────────────────────

    def _collect(self, pull_request_id: str) -> PullRequest:
        pr = self.provider.get_pull_request(pull_request_id)
        if pr is None:
            msg = f"pull request {pull_request_id!r} not found in provider"
            raise PullRequestNotFoundError(msg)
        return pr

    def _ground(self, pr: PullRequest, stack: Stack) -> tuple[Citation, ...]:
        hits = self.knowledge.search(_ground_query(pr, stack), k=self.options.kb_top_k)
        return _citations(hits)

    def _request(self, pr: PullRequest, stack: Stack, citations: tuple[Citation, ...]) -> LLMRequest:
        return LLMRequest(
            system=self.prompts.system,
            user=build_user_prompt(self.prompts, pr, stack, citations, self.options),
            max_tokens=self.options.max_tokens,
            timeout_s=self.options.timeout_s,
            prompt_version=self.prompts.version,
        )

    def _validate(self, pr: PullRequest, usage: LLMResponse) -> ReviewVerdict:
        verdict = parse_llm_output(usage.text)
        if usage.cost_usd > self.options.cost_limit_usd:
            return ReviewVerdict.manual(
                ManualReviewReason.COST_LIMIT,
                summary=(
                    "A execução ultrapassou o teto de custo configurado; o parecer do modelo foi descartado."
                ),
                next_steps=(
                    "Revisar a PR manualmente.",
                    "Reduzir o escopo da PR ou ajustar `review.cost_limit_usd`.",
                ),
                process_notes=(
                    f"cost_limit — US$ {usage.cost_usd:.4f} > US$ {self.options.cost_limit_usd:.2f}",
                ),
            )
        verdict = scrub_system_prompt(verdict, self.prompts.system)
        failed = bool(self.quality_gate(pr)) if self.quality_gate else False
        return enforce_approval_policy(verdict, quality_gate_failed=failed)

    def _write(self, pull_request_id: str, markdown: str) -> Path:
        self.options.output_dir.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in pull_request_id)
        path = self.options.output_dir / f"review-{safe_id}.md"
        path.write_text(markdown, encoding="utf-8")
        return path

    # ── audit (P7, RN-06) ─────────────────────────────────────────────────────────────────────

    def _step[T](
        self,
        cid: str,
        state: ReviewState,
        payload: dict[str, Any],
        fn: Callable[[], T],
        *,
        model: str | None = None,
        verdict: str | None = None,
    ) -> T:
        started = time.perf_counter()
        error: str | None = None
        tokens_in = tokens_out = 0
        cost = 0.0
        try:
            value = fn()
            if isinstance(value, LLMResponse):
                tokens_in, tokens_out, cost = value.tokens_in, value.tokens_out, value.cost_usd
            return value
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            self.audit.append(
                AuditEvent(
                    correlation_id=cid,
                    timestamp=AuditEvent.now_iso(),
                    actor="agent",
                    action=f"review.{state.stage.value}",
                    input_hash=input_hash(payload),
                    status="error" if error else "ok",
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    model=model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_usd=cost,
                    verdict=verdict,
                    error=error,
                )
            )


# ── render ────────────────────────────────────────────────────────────────────────────────────


_SEVERITY_LABEL = {
    "blocker": "🟥 blocker",
    "high": "🟧 high",
    "medium": "🟨 medium",
    "low": "🟦 low",
    "info": "⬜ info",
}
_VERDICT_LABEL = {
    Verdict.APROVADO: "✅ APROVADO",
    Verdict.APROVADO_COM_RESSALVA: "🟡 APROVADO COM RESSALVA",
    Verdict.REPROVADO: "🔴 REPROVADO",
    Verdict.REVISAO_MANUAL: "👤 REVISÃO MANUAL",
}


def _md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(
    pr: PullRequest,
    verdict: ReviewVerdict,
    *,
    gate: GateResult,
    stack: Stack,
    citations: tuple[Citation, ...],
    usage: LLMResponse | None,
    model: str,
    prompt_version: str,
    correlation_id: str,
    generated_at: datetime,
) -> str:
    lines: list[str] = [AI_NOTICE, "", f"# Parecer de revisão — {pr.id} · `{pr.repository_id}`", ""]
    lines += [f"**Verdicto:** {_VERDICT_LABEL[verdict.verdict]}", "", f"**Resumo:** {verdict.summary}", ""]
    if verdict.manual_review_reason:
        lines += [f"**Motivo da revisão manual:** `{verdict.manual_review_reason.value}`", ""]

    lines += [f"## Achados ({len(verdict.findings)})", ""]
    if verdict.findings:
        lines += [
            "| Severidade | Arquivo:linha | Achado | Justificativa | Fonte KB |",
            "|---|---|---|---|---|",
        ]
        for f in verdict.findings:
            where = f"`{f.file}:{f.line}`" if f.line else f"`{f.file}`"
            lines.append(
                f"| {_SEVERITY_LABEL[f.severity.value]} | {where} | {_md(f.title)} | {_md(f.rationale)} "
                f"| {_md(f.source or '—')} |"
            )
        lines.append("")
    else:
        lines += ["Nenhum achado registrado.", ""]

    if verdict.process_notes:
        lines += ["## Ressalvas de processo", "", *[f"- {n}" for n in verdict.process_notes], ""]
    if verdict.next_steps:
        lines += ["## Próximos passos", "", *[f"- {s}" for s in verdict.next_steps], ""]

    lines += ["## Fontes consultadas (base de conhecimento)", ""]
    if citations:
        for c in citations:
            where = "" if c.heading == c.title else f" → {_md(c.heading)}"
            lines.append(f"- {c.ref} **{_md(c.title)}**{where} — `{c.source.split('#', 1)[0]}`")
    else:
        lines.append("- Nenhuma (etapa `ground` não executada ou sem resultado).")
    lines.append("")

    gate_txt = "aprovado" if gate.passed else f"**reprovado** ({gate.reason})"
    usage_txt = (
        f"tokens {usage.tokens_in}/{usage.tokens_out} · custo US$ {usage.cost_usd:.4f}"
        f" · {usage.duration_ms} ms"
        if usage
        else "modelo não chamado"
    )
    lines += [
        "---",
        f"`stack {stack.value}` · `{pr.files_changed} arquivos / {pr.lines_changed} linhas`"
        f" · gate de porte {gate_txt}",
        "",
        f"`modelo {model}` · `prompt {prompt_version}` · {usage_txt}",
        "",
        f"`correlation_id {correlation_id}` · gerado em {generated_at.isoformat(timespec='seconds')} · "
        f"`hash {input_hash(verdict_to_json(verdict))[:16]}`",
        "",
    ]
    return "\n".join(lines)


__all__ = [
    "AI_NOTICE",
    "Citation",
    "PromptSet",
    "PullRequestNotFoundError",
    "ReviewOptions",
    "ReviewPullRequest",
    "ReviewResult",
    "build_user_prompt",
    "render_markdown",
    "scrub_system_prompt",
]
