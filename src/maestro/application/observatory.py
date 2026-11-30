"""Public observatory (SPEC-002): compute DORA + PR-flow for the configured repositories and append one run
to a versioned JSON history. Schema is enforced by pydantic before anything is written (RN-13); the history
is append-only with a hard cap (RN-10); no person is ever named (RN-09 — providers already anonymise)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from maestro.application.metrics import ComputeDora, ComputePrFlow, RepositoryDora, RepositoryPrFlow
from maestro.domain.metrics import DoraMetrics, PrFlowMetrics
from maestro.domain.ports import DevOpsProvider

SCHEMA_VERSION = 1
MAX_RUNS = 104  # two years of weekly runs

PROXIES = {
    "deployment": "release publicada (não-draft)",
    "lead_time": "commit de idade mediana entre a release anterior e esta -> published_at - authored_at",
    "incident": "issue com label de bug; started_at = created_at, resolved_at = closed_at",
    "change_failure": "issue de bug aberta até N dias após uma release é atribuída a ela",
    "pr_flow": "amostra das N PRs mais recentes; 1o review, rounds = CHANGES_REQUESTED + 1, bot = IA",
    "people": "author_id é sempre 'anon' — métrica de time, nunca de pessoa",
}


class DoraPoint(BaseModel):
    period_start: datetime
    period_end: datetime
    deployments: int
    failed_deployments: int
    deployment_frequency_per_week: float
    lead_time_hours_p50: float | None
    change_failure_rate: float
    mttr_hours_p50: float | None
    incidents: int
    frequency_level: str
    lead_time_level: str
    cfr_level: str
    mttr_level: str
    overall_level: str

    @classmethod
    def from_domain(cls, m: DoraMetrics) -> DoraPoint:
        return cls(
            period_start=m.period.start,
            period_end=m.period.end,
            deployments=m.deployments,
            failed_deployments=m.failed_deployments,
            deployment_frequency_per_week=m.deployment_frequency_per_week,
            lead_time_hours_p50=m.lead_time_hours_p50,
            change_failure_rate=m.change_failure_rate,
            mttr_hours_p50=m.mttr_hours_p50,
            incidents=m.incidents,
            frequency_level=m.frequency_level.value,
            lead_time_level=m.lead_time_level.value,
            cfr_level=m.cfr_level.value,
            mttr_level=m.mttr_level.value,
            overall_level=m.overall_level.value,
        )


class PrFlowPoint(BaseModel):
    opened: int
    merged: int
    time_to_first_review_hours_p50: float | None
    cycle_time_hours_p50: float | None
    size_files_mean: float
    size_lines_mean: float
    rework_rate: float
    ai_reviewed_rate: float

    @classmethod
    def from_domain(cls, m: PrFlowMetrics) -> PrFlowPoint:
        return cls(
            opened=m.opened,
            merged=m.merged,
            time_to_first_review_hours_p50=m.time_to_first_review_hours_p50,
            cycle_time_hours_p50=m.cycle_time_hours_p50,
            size_files_mean=m.size_files_mean,
            size_lines_mean=m.size_lines_mean,
            rework_rate=m.rework_rate,
            ai_reviewed_rate=m.ai_reviewed_rate,
        )


class RepositorySnapshot(BaseModel):
    repository: str
    language: str
    team: str
    dora: DoraPoint
    monthly: list[DoraPoint]
    pr_flow: PrFlowPoint | None = None


class ObservatoryRun(BaseModel):
    run_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    run_at: datetime
    end: datetime
    months: int
    source: str
    repositories: list[RepositorySnapshot]


class ObservatoryFile(BaseModel):
    schema_version: int = SCHEMA_VERSION
    generated_at: datetime
    proxies: dict[str, str] = Field(default_factory=lambda: dict(PROXIES))
    runs: list[ObservatoryRun] = Field(default_factory=list)


def build_run(
    provider: DevOpsProvider, *, end: datetime, months: int, source: str, now: datetime | None = None
) -> ObservatoryRun:
    moment = now or datetime.now(UTC)
    dora: list[RepositoryDora] = ComputeDora(provider).execute(end, months)
    flow_results: list[RepositoryPrFlow] = ComputePrFlow(provider).execute(end, months)
    flow = {r.repository.id: r for r in flow_results}
    snapshots = [
        RepositorySnapshot(
            repository=r.repository.name,
            language=r.repository.language,
            team=r.repository.team,
            dora=DoraPoint.from_domain(r.overall),
            monthly=[DoraPoint.from_domain(m) for m in r.monthly],
            pr_flow=(
                PrFlowPoint.from_domain(flow[r.repository.id].metrics) if r.repository.id in flow else None
            ),
        )
        for r in dora
    ]
    return ObservatoryRun(
        run_date=moment.strftime("%Y-%m-%d"),
        run_at=moment,
        end=end,
        months=months,
        source=source,
        repositories=snapshots,
    )


def load_history(path: Path) -> ObservatoryFile:
    if not path.exists():
        return ObservatoryFile(generated_at=datetime.now(UTC))
    return ObservatoryFile.model_validate_json(path.read_text(encoding="utf-8"))


def append_run(history: ObservatoryFile, run: ObservatoryRun) -> ObservatoryFile:
    """Same `run_date` replaces itself (idempotent re-run); otherwise append. Oldest beyond the cap drop."""
    runs = [r for r in history.runs if r.run_date != run.run_date]
    runs.append(run)
    runs.sort(key=lambda r: r.run_date)
    return ObservatoryFile(
        schema_version=SCHEMA_VERSION,
        generated_at=run.run_at,
        proxies=dict(PROXIES),
        runs=runs[-MAX_RUNS:],
    )


class WriteObservatory:
    def __init__(self, provider: DevOpsProvider, data_file: Path, source: str) -> None:
        self.provider = provider
        self.data_file = data_file
        self.source = source

    def execute(self, *, end: datetime, months: int, now: datetime | None = None) -> ObservatoryFile:
        run = build_run(self.provider, end=end, months=months, source=self.source, now=now)
        history = append_run(load_history(self.data_file), run)
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(history.model_dump_json())
        self.data_file.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return history


__all__ = [
    "MAX_RUNS",
    "PROXIES",
    "SCHEMA_VERSION",
    "DoraPoint",
    "ObservatoryFile",
    "ObservatoryRun",
    "PrFlowPoint",
    "RepositorySnapshot",
    "WriteObservatory",
    "append_run",
    "build_run",
    "load_history",
]
