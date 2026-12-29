"""Ports (interfaces) the application layer depends on. Implemented in `infrastructure`."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol, runtime_checkable

from maestro.domain.audit import AuditEvent
from maestro.domain.entities import Commit, Dataset, Deployment, Incident, Period, PullRequest, Repository
from maestro.domain.knowledge import Document, IndexReport, KnowledgeStatus, SearchHit
from maestro.domain.review import LLMRequest, LLMResponse, PublishReceipt, PublishRequest


class LLMProvider(Protocol):
    """Completes a prompt under a token ceiling and timeout (NFR 5). `dry` needs no network or key (P2).

    Implementations retry transient failures themselves and raise `LLMProviderError` when exhausted;
    they never raise raw transport exceptions into the application layer.
    """

    @property
    def name(self) -> str: ...

    def complete(self, request: LLMRequest) -> LLMResponse: ...


class ReviewPublisher(Protocol):
    """The only write path of the toolkit (RN-04, NFR 8). Kept apart from `DevOpsProvider` so the
    read-only surface exposed through MCP can never publish by accident.

    Must be idempotent on `request.idempotency_key`: a second identical publication returns a receipt
    with `created=False` and creates nothing.
    """

    @property
    def name(self) -> str: ...

    def publish(self, request: PublishRequest) -> PublishReceipt: ...


class AuditSink(Protocol):
    """Append-only trail (P7). Implementations must never rewrite or delete lines."""

    def append(self, event: AuditEvent) -> None: ...

    def tail(self, n: int = 20) -> list[AuditEvent]: ...


class KnowledgeStore(Protocol):
    """Indexes documents by chunk and answers lexical searches with citations. No LLM involved (P2)."""

    def index(self, documents: list[Document]) -> IndexReport: ...

    def search(
        self, query: str, k: int = 5, project: str | None = None, topic: str | None = None
    ) -> list[SearchHit]: ...

    def status(self) -> KnowledgeStatus: ...


class DocumentSource(Protocol):
    """Loads Markdown documents (with front-matter) from somewhere — a folder, later maybe a wiki."""

    def load(self) -> list[Document]: ...


@runtime_checkable
class Clock(Protocol):
    """Source of time — injected so use cases are deterministic in tests."""

    def now(self) -> datetime: ...


class DevOpsProvider(Protocol):
    """Read-only access to engineering data (repositories, commits, PRs, deployments, incidents)."""

    def list_repositories(self) -> list[Repository]: ...

    def list_commits(self, repository_id: str, period: Period) -> list[Commit]: ...

    def list_pull_requests(self, repository_id: str, period: Period) -> list[PullRequest]: ...

    def list_deployments(self, repository_id: str, period: Period) -> list[Deployment]: ...

    def list_incidents(self, repository_id: str, period: Period) -> list[Incident]: ...

    def get_pull_request(self, pull_request_id: str) -> PullRequest | None: ...


class DatasetWriter(Protocol):
    """Persists a generated dataset so a `DevOpsProvider` can read it back."""

    def write(self, dataset: Dataset) -> Path: ...


class ChartRenderer(Protocol):
    """Turns already-computed series into image files. Knows nothing about how numbers were produced."""

    def line_grid(
        self,
        title: str,
        panels: list[tuple[str, str, dict[str, list[float]]]],
        x_labels: list[str],
        output: Path,
    ) -> Path:
        """`panels` = [(panel_title, y_label, {series_name: values}), ...] sharing `x_labels`."""
        ...

    def histogram(
        self, title: str, x_label: str, values: list[float], output: Path, bins: int = 20
    ) -> Path: ...

    def heatmap(
        self, title: str, rows: list[str], cols: list[str], matrix: list[list[float]], output: Path
    ) -> Path: ...

    def funnel(self, title: str, stages: list[tuple[str, int]], output: Path) -> Path: ...
