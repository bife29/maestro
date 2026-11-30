"""Observatory history: schema, append-only with idempotent re-run, cap (SPEC-002 RN-10/RN-13, CA-08)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from maestro.application.observatory import (
    MAX_RUNS,
    SCHEMA_VERSION,
    ObservatoryFile,
    ObservatoryRun,
    WriteObservatory,
    append_run,
    load_history,
)
from maestro.application.seed import GenerateSeed
from maestro.infrastructure.devops.local_json import LocalJsonDatasetWriter, LocalJsonProvider

END = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.fixture
def provider(tmp_path: Path) -> LocalJsonProvider:
    data = tmp_path / "data"
    LocalJsonDatasetWriter(data).write(GenerateSeed(seed=7, months=3, end=END).execute())
    return LocalJsonProvider(data)


def test_write_is_idempotent_per_date_and_appends_other_dates(
    provider: LocalJsonProvider, tmp_path: Path
) -> None:
    out = tmp_path / "obs.json"
    uc = WriteObservatory(provider, out, source="local")
    first = uc.execute(end=END, months=3, now=END)
    again = uc.execute(end=END, months=3, now=END + timedelta(hours=2))  # same day → replaces
    later = uc.execute(end=END, months=3, now=END + timedelta(days=7))

    assert len(first.runs) == 1 and len(again.runs) == 1 and len(later.runs) == 2
    assert [r.run_date for r in later.runs] == ["2026-12-01", "2026-12-08"]
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["schema_version"] == SCHEMA_VERSION and "proxies" in payload
    snap = payload["runs"][0]["repositories"][0]
    assert {"repository", "dora", "monthly", "pr_flow"} <= set(snap)
    assert snap["dora"]["overall_level"] in {"elite", "high", "medium", "low"}
    assert len(snap["monthly"]) == 3


def test_history_is_capped(provider: LocalJsonProvider) -> None:
    history = ObservatoryFile(generated_at=END)
    for i in range(MAX_RUNS + 5):
        run = ObservatoryRun(
            run_date=(END + timedelta(days=i)).strftime("%Y-%m-%d"),
            run_at=END + timedelta(days=i),
            end=END,
            months=1,
            source="local",
            repositories=[],
        )
        history = append_run(history, run)
    assert len(history.runs) == MAX_RUNS
    assert history.runs[0].run_date == (END + timedelta(days=5)).strftime("%Y-%m-%d")


def test_invalid_file_is_rejected_not_overwritten(tmp_path: Path) -> None:
    bad = tmp_path / "obs.json"
    bad.write_text('{"schema_version": 1, "runs": "nope"}', encoding="utf-8")
    with pytest.raises(ValidationError):
        load_history(bad)


def test_missing_file_starts_empty(tmp_path: Path) -> None:
    assert load_history(tmp_path / "none.json").runs == []
