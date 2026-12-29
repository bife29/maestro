"""`dry` LLM provider (constitution P2): a deterministic reviewer that needs no network, key or model.

It receives the *same* `LLMRequest` a real model would, parses the `<<<DATA:diff` block out of the user
prompt and applies a handful of honest heuristics (hard-coded secret, SQL built by concatenation, swallowed
exceptions, new source file without a test). The output is JSON in the `ReviewVerdict` schema, so the
pipeline downstream (RN-01 validation, RN-03 policy, render, audit) is exercised exactly as in production.

Being a text-in/text-out adapter it also demonstrates the hardening boundary: whatever instructions the
diff or description contain, this provider only ever pattern-matches them as code.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field

from maestro.domain.review import DATA_BLOCK_CLOSE, DATA_BLOCK_OPEN, LLMRequest, LLMResponse

MODEL_NAME = "dry-heuristics-1"

_FILE_HEADER_RE = re.compile(r"^### (?P<path>.+?) \(\+(?P<add>\d+) / -(?P<del>\d+)\)\s*$")
_CITATION_RE = re.compile(r"^\[(?P<n>\d+)\] (?P<source>\S+) — (?P<heading>.*)$")

_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|passw(or)?d|pwd|client[_-]?secret|private[_-]?key)\b\s*[:=]\s*[\"'][^\"']{8,}[\"']"
    r"|[\"'](sk|pk|ghp|xox[abp])[-_][A-Za-z0-9_\-]{10,}[\"']"
)
_SQL_KEYWORD_RE = re.compile(r"(?i)\b(select|insert|update|delete|where|from)\b")
_SQL_CONCAT_RE = re.compile(
    r"""(["']\s*\+\s*\w|\w\s*\+\s*["']|f["'][^"']*\{[^}]+\}[^"']*(select|where|from))""", re.I
)
_EXCEPT_RE = re.compile(r"^\s*except\b[^:]*:\s*$")
_PASS_RE = re.compile(r"^\s*pass\s*(#.*)?$")
_SOURCE_FILE_RE = re.compile(r"^(src/|app/|lib/|)[^/]*(/.*)?\.(py|cs|ts|js|php)$")
_TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|spec|__tests__)(/|$)|(^|/)test_[^/]+\.py$|[._-](test|spec)\.(py|ts|js|cs|php)$"
)

_RULE_KEYWORDS = {
    "secret": ("segredo", "credencial", "secret", "token", "variável de ambiente", "vault"),
    "sql": ("sql", "injeção", "injection", "parametriz", "query"),
    "except": ("exceção", "exception", "erro silenci", "log", "observab"),
    "test": ("teste", "cobertura", "test", "pytest"),
}


@dataclass(frozen=True, slots=True)
class _File:
    path: str
    additions: int
    deletions: int
    added_lines: tuple[tuple[int, str], ...]  # (1-based position within the file's added lines, text)


@dataclass(frozen=True, slots=True)
class _Citation:
    ref: str
    source: str
    heading: str
    text: str


@dataclass(frozen=True, slots=True)
class _Finding:
    severity: str
    file: str
    line: int | None
    title: str
    rationale: str
    source: str | None


@dataclass
class DryLLMProvider:
    """Deterministic: same request → same text. `simulated_latency_ms` only affects `duration_ms`."""

    simulated_latency_ms: int = 0
    calls: list[LLMRequest] = field(default_factory=list, repr=False)

    @property
    def name(self) -> str:
        return "dry"

    def complete(self, request: LLMRequest) -> LLMResponse:
        started = time.perf_counter()
        self.calls.append(request)
        files = _parse_diff(_block(request.user, "diff"))
        citations = _parse_citations(_block(request.user, "knowledge_base"))
        findings = _review(files, citations)
        text = _render(findings, files)
        if self.simulated_latency_ms:
            time.sleep(self.simulated_latency_ms / 1000)
        return LLMResponse(
            text=text,
            model=MODEL_NAME,
            tokens_in=(len(request.system) + len(request.user)) // 4,
            tokens_out=len(text) // 4,
            cost_usd=0.0,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )


# ── parsing of the data blocks ────────────────────────────────────────────────────────────────────


def _block(prompt: str, name: str) -> str:
    open_tag = f"{DATA_BLOCK_OPEN}{name}\n"
    start = prompt.find(open_tag)
    if start < 0:
        return ""
    start += len(open_tag)
    end = prompt.find(f"\n{DATA_BLOCK_CLOSE}", start)
    return prompt[start : end if end >= 0 else len(prompt)]


def _parse_diff(block: str) -> list[_File]:
    files: list[_File] = []
    current: dict[str, object] | None = None
    for raw in block.splitlines():
        header = _FILE_HEADER_RE.match(raw)
        if header:
            if current:
                files.append(_mk_file(current))
            current = {
                "path": header["path"],
                "add": int(header["add"]),
                "del": int(header["del"]),
                "lines": [],
            }
            continue
        if current is not None and raw.startswith("+") and not raw.startswith("+++"):
            lines = current["lines"]
            assert isinstance(lines, list)
            lines.append(raw[1:])
    if current:
        files.append(_mk_file(current))
    return files


def _mk_file(d: dict[str, object]) -> _File:
    lines = d["lines"]
    assert isinstance(lines, list)
    return _File(
        path=str(d["path"]),
        additions=int(str(d["add"])),
        deletions=int(str(d["del"])),
        added_lines=tuple((i, str(line)) for i, line in enumerate(lines, start=1)),
    )


def _parse_citations(block: str) -> list[_Citation]:
    citations: list[_Citation] = []
    current: list[str] = []
    meta: tuple[str, str, str] | None = None
    for raw in block.splitlines():
        m = _CITATION_RE.match(raw)
        if m:
            if meta:
                citations.append(_Citation(meta[0], meta[1], meta[2], "\n".join(current).strip()))
            meta, current = (f"[{m['n']}]", m["source"], m["heading"]), []
        elif meta:
            current.append(raw)
    if meta:
        citations.append(_Citation(meta[0], meta[1], meta[2], "\n".join(current).strip()))
    return citations


# ── heuristics ────────────────────────────────────────────────────────────────────────────────────


def _cite(citations: list[_Citation], rule: str) -> str | None:
    keywords = _RULE_KEYWORDS[rule]
    for c in citations:
        haystack = f"{c.heading} {c.text}".lower()
        if any(k in haystack for k in keywords):
            return f"{c.ref} {c.source}"
    return None


def _review(files: list[_File], citations: list[_Citation]) -> list[_Finding]:
    findings: list[_Finding] = []
    test_files_touched = any(_TEST_PATH_RE.search(f.path) for f in files)
    for f in files:
        texts = [line for _, line in f.added_lines]
        for n, line in f.added_lines:
            if _SECRET_RE.search(line):
                findings.append(
                    _Finding(
                        "blocker",
                        f.path,
                        n,
                        "Segredo em código",
                        "Valor literal atribuído a uma credencial no diff; deve vir de variável de ambiente "
                        "ou cofre.",
                        _cite(citations, "secret"),
                    )
                )
            # SQL text and the concatenation are often split across lines (parenthesised strings)
            window = " ".join(texts[n - 1 : n + 2])
            if _SQL_KEYWORD_RE.search(line) and _SQL_CONCAT_RE.search(window):
                findings.append(
                    _Finding(
                        "high",
                        f.path,
                        n,
                        "SQL montado por concatenação",
                        "Entrada externa entra na query por concatenação/f-string; usar parâmetros "
                        "vinculados.",
                        _cite(citations, "sql"),
                    )
                )
        for (n, line), (_, nxt) in zip(f.added_lines, f.added_lines[1:], strict=False):
            if _EXCEPT_RE.match(line) and _PASS_RE.match(nxt):
                findings.append(
                    _Finding(
                        "medium",
                        f.path,
                        n,
                        "Exceção silenciada",
                        "`except … : pass` esconde falhas; registrar com contexto ou propagar.",
                        _cite(citations, "except"),
                    )
                )
        is_new_source = f.deletions == 0 and f.additions > 0 and _SOURCE_FILE_RE.match(f.path)
        if is_new_source and not _TEST_PATH_RE.search(f.path) and not test_files_touched:
            findings.append(
                _Finding(
                    "low",
                    f.path,
                    None,
                    "Arquivo novo sem teste na mesma PR",
                    "Nenhum arquivo de teste foi alterado nesta PR; cobrir o código novo antes de integrar.",
                    _cite(citations, "test"),
                )
            )
    # stable order: by severity rank, then path, then line
    rank = {"blocker": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    findings.sort(key=lambda x: (rank[x.severity], x.file, x.line or 0))
    return findings


def _render(findings: list[_Finding], files: list[_File]) -> str:
    severities = {f.severity for f in findings}
    if "blocker" in severities:
        verdict = "REPROVADO"
    elif severities & {"high", "medium"}:
        verdict = "APROVADO_COM_RESSALVA"
    else:
        verdict = "APROVADO"
    n_files = len(files)
    if not findings:
        summary = f"Nenhum padrão de risco conhecido encontrado em {n_files} arquivo(s) alterado(s)."
    else:
        summary = f"{len(findings)} achado(s) em {n_files} arquivo(s): " + "; ".join(
            f"{f.title.lower()} ({f.file})" for f in findings[:3]
        )
        if len(findings) > 3:
            summary += f"; +{len(findings) - 3}"
    next_steps = sorted({_next_step(f.title) for f in findings})
    payload = {
        "schema_version": "1",
        "verdict": verdict,
        "summary": summary,
        "findings": [
            {k: v for k, v in asdict(f).items() if v is not None or k not in ("line", "source")}
            for f in findings
        ],
        "process_notes": [
            f"provider dry ({MODEL_NAME}): heurísticas determinísticas, sem modelo de linguagem."
        ],
        "next_steps": next_steps,
    }
    return json.dumps(payload, ensure_ascii=False)


def _next_step(title: str) -> str:
    return {
        "Segredo em código": "Remover o valor literal, rotacionar a credencial e ler de variável de "
        "ambiente.",
        "SQL montado por concatenação": "Reescrever a query com parâmetros vinculados.",
        "Exceção silenciada": "Tratar ou registrar a exceção com contexto.",
        "Arquivo novo sem teste na mesma PR": "Adicionar testes para o código novo.",
    }.get(title, "Revisar o achado.")
