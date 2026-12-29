"""`maestro` command-line entry point."""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from maestro import __version__
from maestro.application.audit import AuditTail
from maestro.application.charts import RenderCharts
from maestro.application.kb import (
    AddNote,
    AskKnowledgeBase,
    ExportKnowledgeBase,
    IndexKnowledgeBase,
    KnowledgeBaseStatus,
)
from maestro.application.metrics import ComputeDora, ComputePrFlow
from maestro.application.observatory import WriteObservatory
from maestro.application.review import PullRequestNotFoundError, ReviewOptions, ReviewPullRequest
from maestro.application.seed import GenerateSeed
from maestro.application.seed_docs import write_docs
from maestro.domain.metrics import DoraLevel
from maestro.domain.ports import DevOpsProvider
from maestro.domain.review import PublishError
from maestro.infrastructure.charts.matplotlib_png import MatplotlibChartRenderer
from maestro.infrastructure.config import Settings, load_settings
from maestro.infrastructure.devops.local_json import LocalJsonDatasetWriter
from maestro.infrastructure.factories import build_audit, build_kb, build_llm, build_provider, build_publisher
from maestro.infrastructure.kb.markdown_source import MarkdownFolderSource
from maestro.infrastructure.kb.sqlite_fts5 import SqliteFts5Store
from maestro.presentation.mcp.server import build_server

ConfigOption = Annotated[Path, typer.Option("--config", "-c", help="Config file (TOML).")]
MonthsOption = Annotated[
    int, typer.Option("--months", "-m", min=1, max=36, help="Analysis window in 30-day months.")
]
RepoOption = Annotated[str | None, typer.Option("--repo", "-r", help="Filter by repository id or name.")]
JsonFlag = Annotated[bool, typer.Option("--json", help="Print JSON instead of a table.")]

# Fixed reference date so `seed` and `metrics` agree without arguments (dataset ends here).
DATASET_END = datetime(2026, 12, 1, tzinfo=UTC)
LEVEL_STYLE = {
    DoraLevel.ELITE: "bold green",
    DoraLevel.HIGH: "green",
    DoraLevel.MEDIUM: "yellow",
    DoraLevel.LOW: "red",
}

app = typer.Typer(
    name="maestro",
    help="AI-native engineering management toolkit — MCP · RAG · agents · DORA.",
    no_args_is_help=True,
    rich_markup_mode="rich",
)
metrics_app = typer.Typer(help="DORA and pull-request flow metrics.", no_args_is_help=True)
app.add_typer(metrics_app, name="metrics")
kb_app = typer.Typer(
    help="Knowledge base (RAG): index Markdown, ask with citations, add notes.", no_args_is_help=True
)
app.add_typer(kb_app, name="kb")
audit_app = typer.Typer(help="Append-only audit trail (JSON Lines).", no_args_is_help=True)
app.add_typer(audit_app, name="audit")
mcp_app = typer.Typer(
    help="Model Context Protocol server (read-only tools, allow-listed).", no_args_is_help=True
)
app.add_typer(mcp_app, name="mcp")
console = Console()


def _kb(settings: Settings) -> tuple[MarkdownFolderSource, SqliteFts5Store]:
    return build_kb(settings)


def _provider(settings: Settings) -> DevOpsProvider:
    try:
        return build_provider(settings)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


def _fmt(value: float | None, suffix: str = "", digits: int = 1) -> str:
    return "—" if value is None else f"{value:.{digits}f}{suffix}"


def _level(level: DoraLevel) -> str:
    return f"[{LEVEL_STYLE[level]}]{level.value}[/]"


@app.command()
def seed(
    config: ConfigOption = Path("maestro.toml"),
    seed_value: Annotated[
        int | None, typer.Option("--seed", help="Random seed (default from config).")
    ] = None,
    months: Annotated[
        int | None, typer.Option("--months", "-m", help="Months of history (default from config).")
    ] = None,
) -> None:
    """Generate the deterministic synthetic dataset (repositories, PRs, deployments, incidents)."""
    settings = load_settings(config)
    dataset = GenerateSeed(
        seed=seed_value if seed_value is not None else settings.seed.default,
        months=months or settings.seed.months,
        end=DATASET_END,
    ).execute()
    out = LocalJsonDatasetWriter(settings.devops.data_dir).write(dataset)
    console.print(
        f"[green]✓[/] dataset written to [bold]{out}[/]: {len(dataset.repositories)} repositories · "
        f"{len(dataset.pull_requests)} PRs · {len(dataset.commits)} commits · "
        f"{len(dataset.deployments)} deployments · {len(dataset.incidents)} incidents"
    )
    if settings.kb.sources:
        n = write_docs(
            settings.kb.sources[0],
            seed=seed_value if seed_value is not None else settings.seed.default,
            end=DATASET_END,
        )
        console.print(
            f"[green]✓[/] {n} synthetic documents written to [bold]{settings.kb.sources[0]}[/] "
            "(run `maestro kb index`)"
        )


@metrics_app.command("dora")
def metrics_dora(
    config: ConfigOption = Path("maestro.toml"),
    months: MonthsOption = 12,
    repo: RepoOption = None,
    as_json: JsonFlag = False,
) -> None:
    """Deployment frequency, lead time, change failure rate and MTTR per repository (DORA)."""
    results = ComputeDora(_provider(load_settings(config))).execute(DATASET_END, months, repo)
    if as_json:
        payload = [
            {
                "repository": r.repository.name,
                **_dora_dict(r.overall),
                "overall_level": r.overall.overall_level.value,
            }
            for r in results
        ]
        console.print_json(json.dumps(payload))
        return
    table = Table(title=f"DORA metrics — last {months} months (ending {DATASET_END:%d/%m/%Y})")
    for col in ("Repository", "Deploys/wk", "Lead time p50", "CFR", "MTTR p50", "Overall"):
        table.add_column(col, justify="right" if col != "Repository" else "left")
    for r in results:
        m = r.overall
        table.add_row(
            r.repository.name,
            f"{_fmt(m.deployment_frequency_per_week)} {_level(m.frequency_level)}",
            f"{_fmt(m.lead_time_hours_p50, 'h')} {_level(m.lead_time_level)}",
            f"{m.change_failure_rate:.0%} {_level(m.cfr_level)}",
            f"{_fmt(m.mttr_hours_p50, 'h')} {_level(m.mttr_level)}",
            _level(m.overall_level),
        )
    console.print(table)
    console.print(
        "[dim]Overall = worst of the four metrics (a team is as fast as its slowest capability).[/]"
    )


def _dora_dict(m: object) -> dict[str, object]:
    d: dict[str, object] = dict(asdict(m))  # type: ignore[call-overload]
    d.pop("period", None)
    return d


@metrics_app.command("pr-flow")
def metrics_pr_flow(
    config: ConfigOption = Path("maestro.toml"),
    months: MonthsOption = 12,
    repo: RepoOption = None,
    as_json: JsonFlag = False,
) -> None:
    """Pull-request flow: review latency, cycle time, size, rework and AI-review coverage."""
    results = ComputePrFlow(_provider(load_settings(config))).execute(DATASET_END, months, repo)
    if as_json:
        console.print_json(
            json.dumps([{"repository": r.repository.name, **_dora_dict(r.metrics)} for r in results])
        )
        return
    table = Table(title=f"Pull-request flow — last {months} months")
    for col in (
        "Repository",
        "Opened",
        "Merged",
        "1st review p50",
        "Cycle p50",
        "Size (lines)",
        "Rework",
        "AI-reviewed",
    ):
        table.add_column(col, justify="right" if col != "Repository" else "left")
    for r in results:
        m = r.metrics
        table.add_row(
            r.repository.name,
            str(m.opened),
            str(m.merged),
            _fmt(m.time_to_first_review_hours_p50, "h"),
            _fmt(m.cycle_time_hours_p50, "h"),
            _fmt(m.size_lines_mean, "", 0),
            f"{m.rework_rate:.0%}",
            f"{m.ai_reviewed_rate:.0%}",
        )
    console.print(table)


@app.command()
def charts(
    config: ConfigOption = Path("maestro.toml"),
    months: MonthsOption = 12,
    out: Annotated[Path, typer.Option("--out", "-o", help="Output directory for PNGs.")] = Path(
        "docs/assets/charts"
    ),
) -> None:
    """Render the DORA trend, PR size distribution, deploy heatmap and pipeline funnel as PNG files."""
    paths = RenderCharts(_provider(load_settings(config)), MatplotlibChartRenderer(), out).execute(
        DATASET_END, months
    )
    for p in paths:
        console.print(f"[green]✓[/] {p}")


@app.command()
def demo(config: ConfigOption = Path("maestro.toml")) -> None:
    """Run the whole flow: seed → DORA → PR flow → charts → kb index → kb ask → review PR-07."""
    seed(config)
    metrics_dora(config)
    metrics_pr_flow(config)
    charts(config)
    kb_index(config)
    kb_ask("como rotacionar credencial sem derrubar o login", config=config, k=3)
    review("PR-07", config=config)


@kb_app.command("index")
def kb_index(config: ConfigOption = Path("maestro.toml")) -> None:
    """Index every Markdown document (with front-matter) from the configured sources. Idempotent."""
    settings = load_settings(config)
    source, store = _kb(settings)
    r = IndexKnowledgeBase(source, store).execute()
    console.print(
        f"[green]✓[/] kb [bold]{settings.kb.path}[/]: {r.documents_seen} documents seen · "
        f"{r.documents_indexed} indexed · {r.documents_unchanged} unchanged · "
        f"{r.chunks_written} chunks written"
    )


@kb_app.command("ask")
def kb_ask(
    query: Annotated[str, typer.Argument(help="Question or keywords.")],
    *,
    config: ConfigOption = Path("maestro.toml"),
    k: Annotated[int, typer.Option("--top", "-k", min=1, max=20)] = 5,
    project: Annotated[str | None, typer.Option("--project", "-p")] = None,
    topic: Annotated[str | None, typer.Option("--topic", "-t")] = None,
    as_json: JsonFlag = False,
) -> None:
    """Lexical search (BM25) with citations — deterministic, no LLM. Synthesis arrives in phase 4."""
    _, store = _kb(load_settings(config))
    answer = AskKnowledgeBase(store).execute(query, k=k, project=project, topic=topic)
    if as_json:
        console.print_json(
            json.dumps(
                [
                    {
                        "score": h.score,
                        "title": h.document_title,
                        "path": h.chunk.document_path,
                        "heading": h.chunk.heading,
                        "project": h.chunk.project,
                        "topic": h.chunk.topic,
                        "text": h.chunk.text,
                    }
                    for h in answer.hits
                ],
                ensure_ascii=False,
            )
        )
        return
    if not answer.hits:
        console.print("[yellow]no results[/] — run `maestro kb index` or broaden the query")
        return
    for i, h in enumerate(answer.hits, 1):
        console.print(
            f"[bold]{i}. {h.document_title}[/] · [dim]{h.chunk.heading}[/]  "
            f"[cyan]{h.chunk.project}[/]/[cyan]{h.chunk.topic}[/]  score {h.score}"
        )
        excerpt = h.chunk.text.strip().replace("\n", " ")
        console.print(f"   {excerpt[:280]}{'…' if len(excerpt) > 280 else ''}")
    console.print("[dim]sources:[/] " + " · ".join(answer.sources))


@kb_app.command("status")
def kb_status(config: ConfigOption = Path("maestro.toml")) -> None:
    """Documents and chunks indexed, by project and topic."""
    _, store = _kb(load_settings(config))
    s = KnowledgeBaseStatus(store).execute()
    table = Table(
        title=f"kb status — {s.documents} documents · {s.chunks} chunks · "
        f"last index {s.last_indexed_at or '—'}"
    )
    table.add_column("project")
    table.add_column("docs", justify="right")
    table.add_column("topic")
    table.add_column("docs ", justify="right")
    projects, topics = list(s.by_project.items()), list(s.by_topic.items())
    for i in range(max(len(projects), len(topics))):
        p = projects[i] if i < len(projects) else ("", "")
        t = topics[i] if i < len(topics) else ("", "")
        table.add_row(p[0], str(p[1]) if p[0] else "", t[0], str(t[1]) if t[0] else "")
    console.print(table)


@kb_app.command("export")
def kb_export(
    config: ConfigOption = Path("maestro.toml"),
    out: Annotated[Path, typer.Option("--out", "-o", help="Static JSON for the wiki.")] = Path(
        "docs/data/kb.json"
    ),
) -> None:
    """Export documents + chunks as JSON so the wiki page can search the corpus in the browser."""
    source, _ = _kb(load_settings(config))
    r = ExportKnowledgeBase(source).execute(out)
    console.print(f"[green]✓[/] {r['documents']} documents · {r['chunks']} chunks → [bold]{out}[/]")


@kb_app.command("note")
def kb_note(
    text: Annotated[str, typer.Argument(help="Note body (Markdown allowed).")],
    title: Annotated[str, typer.Option("--title")],
    project: Annotated[str, typer.Option("--project", "-p")],
    topic: Annotated[str, typer.Option("--topic", "-t")],
    config: ConfigOption = Path("maestro.toml"),
) -> None:
    """Add a dated note (decision, incident, rule) with front-matter and re-index."""
    settings = load_settings(config)
    source, store = _kb(settings)
    path, r = AddNote(settings.kb.notes_dir, source, store).execute(title, project, topic, text)
    console.print(
        f"[green]✓[/] note written to [bold]{path}[/] · {r.documents_indexed} document(s) re-indexed"
    )


@app.command()
def observe(
    config: ConfigOption = Path("maestro.toml"),
    months: Annotated[
        int | None, typer.Option("--months", "-m", min=1, max=36, help="Window (default from config).")
    ] = None,
    end: Annotated[
        datetime | None,
        typer.Option("--end", help="End of the analysis window (ISO). Default: now (UTC)."),
    ] = None,
    out: Annotated[Path | None, typer.Option("--out", "-o", help="JSON history file.")] = None,
) -> None:
    """Measure the configured repositories and append one run to the public observatory JSON (SPEC-002)."""
    settings = load_settings(config)
    end_at = (end or datetime.now(UTC)).replace(tzinfo=end.tzinfo if end and end.tzinfo else UTC)
    history = WriteObservatory(
        _provider(settings), out or settings.observatory.data_file, settings.devops.provider
    ).execute(end=end_at, months=months or settings.observatory.months, now=end_at if end else None)
    run = history.runs[-1]
    console.print(f"[green]✓[/] run {run.run_date} → [bold]{out or settings.observatory.data_file}[/]")
    console.print(f"   repositories={len(run.repositories)} runs={len(history.runs)}")
    for snap in run.repositories:
        console.print(f"   {snap.repository:40s} overall {_level(DoraLevel(snap.dora.overall_level))}")


@app.command()
def review(
    pull_request_id: Annotated[str, typer.Argument(help="Pull request id in the provider (e.g. PR-07).")],
    *,
    config: ConfigOption = Path("maestro.toml"),
    out: Annotated[Path | None, typer.Option("--out", "-o", help="Folder for the dry-run parecer.")] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help="Publish the parecer (default is dry-run). Human decision.")
    ] = False,
    publish_to: Annotated[
        str, typer.Option("--publish-to", help="Publication target: local (out/published) or github.")
    ] = "local",
    show: Annotated[bool, typer.Option("--show", help="Print the rendered Markdown.")] = False,
    as_json: JsonFlag = False,
) -> None:
    """Governed code review: gate → KB → LLM → schema → parecer. Dry-run unless --confirm."""
    settings = load_settings(config)
    _, store = _kb(settings)
    try:
        llm = build_llm(settings)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    publisher = None
    if confirm:
        try:
            publisher = build_publisher(publish_to, (out or Path("out")) / "published")
        except PublishError as exc:
            console.print(f"[red]✗[/] {exc}")
            raise typer.Exit(code=2) from exc
    options = ReviewOptions(
        max_files=settings.review.max_files,
        max_lines=settings.review.max_lines,
        kb_top_k=settings.review.kb_top_k,
        max_tokens=settings.llm.max_tokens,
        timeout_s=float(settings.llm.timeout_s),
        cost_limit_usd=settings.review.cost_limit_usd,
        output_dir=out or Path("out"),
    )
    use_case = ReviewPullRequest(_provider(settings), store, llm, build_audit(settings), options=options)
    try:
        result = use_case.execute(pull_request_id, publisher=publisher)
    except PullRequestNotFoundError as exc:
        console.print(f"[red]✗[/] {exc}")
        raise typer.Exit(code=1) from exc
    except PublishError as exc:
        console.print(f"[red]✗[/] publication failed: {exc}")
        raise typer.Exit(code=2) from exc

    if as_json:
        receipt = result.receipt
        console.print_json(
            json.dumps(
                {
                    "pull_request_id": result.pull_request_id,
                    "verdict": result.verdict.model_dump(mode="json"),
                    "stack": result.stack.value,
                    "gate_passed": result.gate.passed,
                    "llm_called": result.llm_called,
                    "citations": [c.source for c in result.citations],
                    "correlation_id": result.correlation_id,
                    "output_path": str(result.output_path) if result.output_path else None,
                    "published": result.published,
                    "receipt": asdict(receipt) if receipt else None,
                },
                ensure_ascii=False,
                default=str,
            )
        )
        return
    verdict = result.verdict
    style = {
        "APROVADO": "green",
        "APROVADO_COM_RESSALVA": "yellow",
        "REPROVADO": "red",
        "REVISAO_MANUAL": "magenta",
    }[verdict.verdict.value]
    gate_txt = "ok" if result.gate.passed else "failed"
    llm_txt = "called" if result.llm_called else "skipped"
    console.print(
        f"[{style}]●[/] [bold]{verdict.verdict.value}[/] — {result.pull_request_id} · "
        f"stack {result.stack.value} · gate {gate_txt} · llm {llm_txt} · {len(verdict.findings)} finding(s)"
    )
    for f in verdict.findings:
        where = f"{f.file}:{f.line}" if f.line else f.file
        console.print(f"   [{_SEVERITY_STYLE[f.severity.value]}]{f.severity.value:8s}[/] {where} — {f.title}")
    if verdict.manual_review_reason:
        console.print(f"   [magenta]manual review:[/] {verdict.manual_review_reason.value}")
    console.print(f"[dim]correlation_id {result.correlation_id}[/]")
    if result.receipt:
        r = result.receipt
        state = "published" if r.created else "already published (idempotent, nothing created)"
        vote = f" · vote {r.vote_applied.value}" if r.vote_applied else " · no vote (manual review)"
        console.print(f"[green]✓[/] {state} via [bold]{r.provider}[/] → {r.location}{vote}")
    elif result.output_path:
        console.print(f"[green]✓[/] parecer (dry-run) → [bold]{result.output_path}[/]")
    if show:
        console.print(result.markdown, markup=False)


_SEVERITY_STYLE = {"blocker": "bold red", "high": "red", "medium": "yellow", "low": "cyan", "info": "dim"}


@audit_app.command("tail")
def audit_tail(
    config: ConfigOption = Path("maestro.toml"),
    n: Annotated[int, typer.Option("--lines", "-n", min=1, max=500)] = 20,
    as_json: JsonFlag = False,
) -> None:
    """Last N audit lines (identifiers and hashes only — never payloads)."""
    events = AuditTail(build_audit(load_settings(config))).execute(n)
    if as_json:
        console.print_json(json.dumps([e.to_dict() for e in events]))
        return
    if not events:
        console.print("[yellow]audit trail is empty[/]")
        return
    table = Table(title=f"audit — last {len(events)} line(s)")
    for col in ("timestamp", "actor", "action", "status", "ms", "correlation_id", "input_hash"):
        table.add_column(col, justify="right" if col == "ms" else "left")
    for e in events:
        style = "green" if e.status == "ok" else "red"
        table.add_row(
            e.timestamp[:19],
            e.actor,
            e.action,
            f"[{style}]{e.status}[/]",
            str(e.duration_ms),
            e.correlation_id[:12],
            e.input_hash[:12],
        )
    console.print(table)


@mcp_app.command("serve")
def mcp_serve(config: ConfigOption = Path("maestro.toml")) -> None:
    """Run the MCP server over stdio. Only `tools.yaml` tools are exposed; every call is audited."""
    build_server(load_settings(config)).run(transport="stdio")


@app.command()
def version() -> None:
    """Show the installed version."""
    console.print(f"maestro [bold]{__version__}[/bold]")


@app.command()
def doctor(config: ConfigOption = Path("maestro.toml")) -> None:
    """Check local setup: Python, config file, providers and data directories."""
    settings = load_settings(config)
    table = Table(title="maestro doctor", show_lines=False)
    table.add_column("Check", style="cyan")
    table.add_column("Value")
    table.add_column("Status", justify="center")

    table.add_row("python", f"{platform.python_version()} ({sys.executable})", "✅")
    table.add_row("config", str(config), "✅" if config.exists() else "⚠️ defaults")
    table.add_row("devops.provider", settings.devops.provider, "✅")
    table.add_row("llm.provider", settings.llm.provider, "✅")
    table.add_row(
        "data_dir",
        str(settings.devops.data_dir),
        "✅" if settings.devops.data_dir.exists() else "⚠️ run `maestro seed`",
    )
    table.add_row(
        "audit.dir",
        str(settings.audit.dir),
        "✅" if settings.audit.dir.exists() else "— created on first write",
    )
    table.add_row(
        "observatory",
        f"{len(settings.observatory.repos)} repos → {settings.observatory.data_file}",
        "✅" if settings.observatory.data_file.exists() else "— run `maestro observe`",
    )
    table.add_row(
        "kb",
        f"{settings.kb.path} ← {', '.join(str(s) for s in settings.kb.sources)}",
        "✅" if settings.kb.path.exists() else "— run `maestro kb index`",
    )
    console.print(table)


def main() -> None:
    # Windows consoles often default to cp1252; Rich output uses UTF-8 symbols.
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
