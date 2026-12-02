"""MCP server (SPEC F-06, constitution P5/P7).

Tools are registered **only** if declared in `tools.yaml` — the manifest is the allow-list, the code is just
the catalogue of what *could* be exposed. Every call goes through `Audited`, so one JSON line lands in the
audit trail whether the tool succeeds or fails. All tools are read-only in this phase.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from maestro.application.audit import Audited, AuditTail
from maestro.application.kb import AskKnowledgeBase, KnowledgeBaseStatus
from maestro.application.metrics import ComputeDora
from maestro.domain.ports import AuditSink, DevOpsProvider, KnowledgeStore
from maestro.infrastructure.config import Settings
from maestro.infrastructure.factories import build_audit, build_kb, build_provider

MANIFEST_PATH = Path(__file__).with_name("tools.yaml")
DATASET_END = datetime(2026, 12, 1, tzinfo=UTC)  # same fixed reference as the CLI


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    read_only: bool


@dataclass(frozen=True, slots=True)
class Manifest:
    name: str
    instructions: str
    tools: tuple[ToolSpec, ...]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(t.name for t in self.tools)


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if raw.get("version") != 1:
        msg = f"{path}: unsupported manifest version {raw.get('version')!r}"
        raise ValueError(msg)
    tools: list[ToolSpec] = []
    for item in raw.get("tools") or []:
        spec = ToolSpec(
            name=str(item["name"]),
            description=str(item.get("description", "")).strip(),
            read_only=bool(item.get("read_only", False)),
        )
        if not spec.read_only:
            msg = f"{path}: tool {spec.name!r} is not read_only — writes are not allowed in this phase"
            raise ValueError(msg)
        tools.append(spec)
    if len({t.name for t in tools}) != len(tools):
        msg = f"{path}: duplicated tool names"
        raise ValueError(msg)
    server = raw.get("server") or {}
    return Manifest(
        name=str(server.get("name", "maestro")),
        instructions=str(server.get("instructions", "")).strip(),
        tools=tuple(tools),
    )


@dataclass(frozen=True, slots=True)
class Deps:
    provider: DevOpsProvider
    store: KnowledgeStore
    audit: AuditSink


def _catalogue(deps: Deps) -> dict[str, Callable[..., Any]]:
    """Everything the server *could* expose. `tools.yaml` decides what it *does* expose."""

    def list_repositories() -> list[dict[str, Any]]:
        return [
            {"id": r.id, "name": r.name, "language": r.language, "team": r.team}
            for r in deps.provider.list_repositories()
        ]

    def get_pull_request(pull_request_id: str) -> dict[str, Any] | None:
        pr = deps.provider.get_pull_request(pull_request_id)
        if pr is None:
            return None
        return {
            "id": pr.id,
            "repository_id": pr.repository_id,
            "title": pr.title,
            "author_id": pr.author_id,
            "created_at": pr.created_at.isoformat(),
            "first_review_at": pr.first_review_at.isoformat() if pr.first_review_at else None,
            "merged_at": pr.merged_at.isoformat() if pr.merged_at else None,
            "review_rounds": pr.review_rounds,
            "ai_reviewed": pr.ai_reviewed,
            "files_changed": len(pr.files),
            "additions": sum(f.additions for f in pr.files),
            "deletions": sum(f.deletions for f in pr.files),
        }

    def dora_metrics(months: int = 12, repository: str | None = None) -> list[dict[str, Any]]:
        months = max(1, min(36, months))
        out: list[dict[str, Any]] = []
        for r in ComputeDora(deps.provider).execute(DATASET_END, months, repository):
            m = r.overall
            out.append(
                {
                    "repository": r.repository.name,
                    "deployments": m.deployments,
                    "deployment_frequency_per_week": m.deployment_frequency_per_week,
                    "lead_time_hours_p50": m.lead_time_hours_p50,
                    "change_failure_rate": m.change_failure_rate,
                    "mttr_hours_p50": m.mttr_hours_p50,
                    "levels": {
                        "frequency": m.frequency_level.value,
                        "lead_time": m.lead_time_level.value,
                        "cfr": m.cfr_level.value,
                        "mttr": m.mttr_level.value,
                        "overall": m.overall_level.value,
                    },
                }
            )
        return out

    def kb_search(
        query: str, k: int = 5, project: str | None = None, topic: str | None = None
    ) -> dict[str, Any]:
        answer = AskKnowledgeBase(deps.store).execute(
            query, k=max(1, min(20, k)), project=project, topic=topic
        )
        return {
            "hits": [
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
            "sources": list(answer.sources),
        }

    def kb_status() -> dict[str, Any]:
        s = KnowledgeBaseStatus(deps.store).execute()
        return {
            "documents": s.documents,
            "chunks": s.chunks,
            "last_indexed_at": s.last_indexed_at,
            "by_project": dict(s.by_project),
            "by_topic": dict(s.by_topic),
        }

    def audit_tail(n: int = 20) -> list[dict[str, Any]]:
        return [e.to_dict() for e in AuditTail(deps.audit).execute(max(1, min(500, n)))]

    return {
        "list_repositories": list_repositories,
        "get_pull_request": get_pull_request,
        "dora_metrics": dora_metrics,
        "kb_search": kb_search,
        "kb_status": kb_status,
        "audit_tail": audit_tail,
    }


def _audited(fn: Callable[..., Any], name: str, audited: Audited) -> Callable[..., Any]:
    @functools.wraps(fn)
    def wrapper(**kwargs: Any) -> Any:
        return audited.run(name, kwargs, lambda: fn(**kwargs))

    return wrapper


def build_server(
    settings: Settings, manifest_path: Path = MANIFEST_PATH, deps: Deps | None = None
) -> MCPServer:
    manifest = load_manifest(manifest_path)
    if deps is None:
        _, store = build_kb(settings)
        deps = Deps(provider=build_provider(settings), store=store, audit=build_audit(settings))
    catalogue = _catalogue(deps)
    missing = [t.name for t in manifest.tools if t.name not in catalogue]
    if missing:
        msg = f"tools.yaml declares tools without implementation: {missing}"
        raise ValueError(msg)

    server = MCPServer(manifest.name, instructions=manifest.instructions or None)
    audited = Audited(sink=deps.audit, actor="mcp")
    for spec in manifest.tools:
        server.add_tool(
            _audited(catalogue[spec.name], spec.name, audited),
            name=spec.name,
            description=spec.description,
            annotations=ToolAnnotations(
                read_only_hint=spec.read_only, destructive_hint=False, open_world_hint=False
            ),
        )
    return server
