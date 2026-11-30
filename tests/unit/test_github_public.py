"""`github_public` provider against recorded responses — no network, no people (RN-09), SPEC-002 proxies."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from maestro.domain.entities import Period
from maestro.infrastructure.devops.github_public import (
    ANON,
    GitHubApiError,
    GitHubPublicOptions,
    GitHubPublicProvider,
    GitHubRateLimitedError,
)

REPO = "acme/widgets"
END = datetime(2026, 12, 1, tzinfo=UTC)
PERIOD = Period(END - timedelta(days=360), END)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _commit(sha: str, when: datetime) -> dict[str, Any]:
    return {"sha": sha, "commit": {"author": {"date": _iso(when), "name": "Someone", "email": "x@y"}}}


def _release(rid: int, when: datetime, draft: bool = False) -> dict[str, Any]:
    return {"id": rid, "tag_name": f"v{rid}", "published_at": _iso(when), "draft": draft}


def _issue(number: int, created: datetime, closed: datetime | None, pr: bool = False) -> dict[str, Any]:
    issue: dict[str, Any] = {
        "number": number,
        "created_at": _iso(created),
        "closed_at": _iso(closed) if closed else None,
        "user": {"login": "someone"},
    }
    if pr:
        issue["pull_request"] = {"url": "..."}
    return issue


def _pr(number: int, created: datetime, merged: datetime | None) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"PR {number}",
        "created_at": _iso(created),
        "merged_at": _iso(merged) if merged else None,
        "user": {"login": "someone"},
        "changed_files": 3,
        "additions": 10,
        "deletions": 2,
    }


R1 = END - timedelta(days=200)
R2 = END - timedelta(days=100)
R3 = END - timedelta(days=10)
COMMITS = [
    _commit("c1", R1 - timedelta(days=5)),
    _commit("c2", R2 - timedelta(days=30)),
    _commit("c3", R2 - timedelta(days=20)),
    _commit("c4", R2 - timedelta(days=10)),
    _commit("c5", R3 - timedelta(days=2)),
]
RELEASES = [_release(3, R3), _release(1, R1), _release(2, R2), _release(9, R3, draft=True)]
ISSUES = [
    _issue(10, R2 + timedelta(days=2), R2 + timedelta(days=3)),  # attributed to release 2, resolved in 24h
    _issue(11, R2 + timedelta(days=30), None),  # too late to attribute, unresolved
    _issue(12, R2 + timedelta(days=1), None, pr=True),  # pull request disguised as issue → skipped
]
PRS = [_pr(1, END - timedelta(days=20), END - timedelta(days=18)), _pr(2, END - timedelta(days=15), None)]


def _review(state: str, when: datetime, kind: str = "User") -> dict[str, Any]:
    return {"state": state, "submitted_at": _iso(when), "user": {"type": kind, "login": "someone"}}


REVIEWS = {
    1: [
        _review("COMMENTED", END - timedelta(days=19, hours=12)),
        _review("CHANGES_REQUESTED", END - timedelta(days=19)),
        _review("APPROVED", END - timedelta(days=18, hours=1), kind="Bot"),
    ],
    2: [],
}


class FakeGitHub:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail_next: list[int] = []
        self.rate_limited = False

    def __call__(self, url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        self.calls.append(url)
        if self.rate_limited:
            return 403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1800000000"}, b"{}"
        if self.fail_next:
            return self.fail_next.pop(0), {}, b"boom"
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        page = int(qs.get("page", ["1"])[0])
        path = parsed.path
        body: Any
        if path == f"/repos/{REPO}":
            body = {"full_name": REPO, "language": "Python", "owner": {"login": "acme"}}
        elif path == f"/repos/{REPO}/commits":
            body = COMMITS if page == 1 else []
        elif path == f"/repos/{REPO}/releases":
            body = RELEASES if page == 1 else []
        elif path == f"/repos/{REPO}/issues":
            body = ISSUES if page == 1 else []
        elif path == f"/repos/{REPO}/pulls":
            body = PRS if page == 1 else []
        elif path.startswith(f"/repos/{REPO}/pulls/") and path.endswith("/reviews"):
            body = REVIEWS[int(path.split("/")[-2])]
        elif path.startswith(f"/repos/{REPO}/pulls/"):
            body = next(p for p in PRS if p["number"] == int(path.split("/")[-1]))
        else:
            return 404, {}, b"not found"
        return 200, {}, json.dumps(body).encode()


@pytest.fixture
def fake() -> FakeGitHub:
    return FakeGitHub()


def _provider(fake: FakeGitHub, cache_dir: Path | None = None, **kw: Any) -> GitHubPublicProvider:
    opts = GitHubPublicOptions(repos=(REPO,), cache_dir=cache_dir, max_retries=2, **kw)
    return GitHubPublicProvider(opts, token="", fetch=fake, sleep=lambda _s: None)


def test_repository_and_commits_are_anonymous(fake: FakeGitHub) -> None:
    p = _provider(fake)
    repos = p.list_repositories()
    assert [r.id for r in repos] == [REPO] and repos[0].team == "acme" and repos[0].language == "Python"
    commits = p.list_commits(REPO, PERIOD)
    assert {c.sha for c in commits} == {"c1", "c2", "c3", "c4", "c5"}
    assert all(c.author_id == ANON for c in commits)


def test_releases_become_deployments_with_median_commit(fake: FakeGitHub) -> None:
    deployments = _provider(fake).list_deployments(REPO, PERIOD)
    by_id = {d.id: d for d in deployments}
    assert set(by_id) == {"release-1", "release-2", "release-3"}  # draft excluded
    assert by_id["release-1"].commit_sha == "c1"
    assert by_id["release-2"].commit_sha == "c3"  # median of c2, c3, c4
    assert by_id["release-3"].commit_sha == "c5"
    assert all(d.succeeded for d in deployments)


def test_bug_issues_become_incidents_attributed_to_recent_release(fake: FakeGitHub) -> None:
    incidents = _provider(fake).list_incidents(REPO, PERIOD)
    by_id = {i.id: i for i in incidents}
    assert set(by_id) == {"issue-10", "issue-11"}  # PR-shaped issue skipped
    assert by_id["issue-10"].caused_by_deployment_id == "release-2" and by_id["issue-10"].is_resolved
    assert by_id["issue-11"].caused_by_deployment_id is None and not by_id["issue-11"].is_resolved


def test_pull_requests_sample_reviews_and_bots(fake: FakeGitHub) -> None:
    prs = _provider(fake).list_pull_requests(REPO, PERIOD)
    assert [p.id for p in prs] == [f"{REPO}#1", f"{REPO}#2"]
    first = prs[0]
    assert first.author_id == ANON and first.is_merged and first.ai_reviewed and first.review_rounds == 2
    assert first.first_review_at == END - timedelta(days=19, hours=12)
    assert first.files_changed == 3 and first.lines_changed == 12
    assert prs[1].first_review_at is None and not prs[1].ai_reviewed
    assert _provider(fake).get_pull_request(f"{REPO}#2") is not None
    assert _provider(fake).get_pull_request("nonsense") is None


def test_max_prs_caps_the_sample(fake: FakeGitHub) -> None:
    assert len(_provider(fake, max_prs=1).list_pull_requests(REPO, PERIOD)) == 1


def test_no_login_leaks_into_entities(fake: FakeGitHub) -> None:
    p = _provider(fake)
    blob = json.dumps(
        [
            *(c.__dict__ if hasattr(c, "__dict__") else str(c) for c in p.list_commits(REPO, PERIOD)),
            *(str(pr) for pr in p.list_pull_requests(REPO, PERIOD)),
            *(str(i) for i in p.list_incidents(REPO, PERIOD)),
        ],
        default=str,
    )
    assert "someone" not in blob.lower() and "x@y" not in blob


def test_disk_cache_avoids_second_request(fake: FakeGitHub, tmp_path: Path) -> None:
    _provider(fake, cache_dir=tmp_path).list_repositories()
    calls = len(fake.calls)
    _provider(fake, cache_dir=tmp_path).list_repositories()  # new instance → memo empty → disk cache hit
    assert len(fake.calls) == calls
    assert any(tmp_path.glob("*.json"))


def test_retries_on_server_error_then_succeeds(fake: FakeGitHub) -> None:
    fake.fail_next = [502, 503]
    assert _provider(fake).list_repositories()[0].id == REPO
    assert len(fake.calls) == 3


def test_gives_up_after_retries(fake: FakeGitHub) -> None:
    fake.fail_next = [500, 500, 500]
    with pytest.raises(GitHubApiError):
        _provider(fake).list_repositories()


def test_rate_limit_is_explicit(fake: FakeGitHub) -> None:
    fake.rate_limited = True
    with pytest.raises(GitHubRateLimitedError) as exc:
        _provider(fake).list_repositories()
    assert exc.value.reset_at is not None and "GITHUB_TOKEN" in str(exc.value)


def test_token_header_only_when_present(fake: FakeGitHub) -> None:
    seen: list[dict[str, str]] = []

    def spy(url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        seen.append(headers)
        return fake(url, headers)

    opts = GitHubPublicOptions(repos=(REPO,), cache_dir=None)
    GitHubPublicProvider(opts, token="", fetch=spy).list_repositories()
    GitHubPublicProvider(opts, token="t0k", fetch=spy).list_repositories()
    assert "Authorization" not in seen[0] and seen[1]["Authorization"] == "Bearer t0k"
