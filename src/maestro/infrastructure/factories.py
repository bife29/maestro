"""Builds adapters from settings. Shared by the CLI and the MCP server so both wire things identically."""

from __future__ import annotations

from pathlib import Path

from maestro.domain.ports import AuditSink, DevOpsProvider, LLMProvider, ReviewPublisher
from maestro.domain.review import PublishError
from maestro.infrastructure.audit.jsonl_append_only import JsonlAppendOnlyAuditSink
from maestro.infrastructure.config import Settings
from maestro.infrastructure.devops.github_public import GitHubPublicOptions, GitHubPublicProvider
from maestro.infrastructure.devops.local_json import LocalJsonProvider
from maestro.infrastructure.devops.local_publisher import LocalReviewPublisher, require_bot_token
from maestro.infrastructure.kb.markdown_source import MarkdownFolderSource
from maestro.infrastructure.kb.sqlite_fts5 import SqliteFts5Store
from maestro.infrastructure.llm.dry import DryLLMProvider


def build_provider(settings: Settings) -> DevOpsProvider:
    if settings.devops.provider == "github_public":
        o = settings.observatory
        return GitHubPublicProvider(
            GitHubPublicOptions(
                repos=tuple(o.repos),
                max_prs=o.max_prs,
                incident_labels=tuple(o.incident_labels),
                cfr_attribution_days=o.cfr_attribution_days,
                cache_dir=o.cache_dir,
                cache_ttl_hours=o.cache_ttl_hours,
                timeout_s=o.timeout_s,
                max_retries=o.max_retries,
            )
        )
    if settings.devops.provider == "local":
        return LocalJsonProvider(settings.devops.data_dir)
    msg = f"Unknown devops.provider {settings.devops.provider!r} (expected 'local' or 'github_public')."
    raise ValueError(msg)


def build_kb(settings: Settings) -> tuple[MarkdownFolderSource, SqliteFts5Store]:
    return MarkdownFolderSource(list(settings.kb.sources)), SqliteFts5Store(settings.kb.path)


def build_audit(settings: Settings) -> AuditSink:
    return JsonlAppendOnlyAuditSink(settings.audit.dir)


def build_llm(settings: Settings) -> LLMProvider:
    if settings.llm.provider == "dry":
        return DryLLMProvider()
    msg = (
        f"Unknown llm.provider {settings.llm.provider!r} — only 'dry' is available in this version "
        "('openai_compatible' and 'bedrock' arrive in phase 6)."
    )
    raise ValueError(msg)


def build_publisher(target: str, out_dir: Path | None = None) -> ReviewPublisher:
    """`local` writes to `out/published/`; remote targets need the bot token *before* anything runs."""
    if target == "local":
        return LocalReviewPublisher(out_dir or Path("out/published"))
    if target in {"github", "azure_devops"}:
        require_bot_token(target)  # raises PublishError with a clear message when missing
        msg = f"publisher {target!r} is not implemented yet (phase 6, T28). Nothing was published."
        raise PublishError(msg)
    msg = f"Unknown publish target {target!r} (expected 'local', 'github' or 'azure_devops')."
    raise PublishError(msg)
