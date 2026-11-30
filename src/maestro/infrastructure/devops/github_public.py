"""`DevOpsProvider` over the public GitHub REST API — read-only, token optional, no third-party HTTP client.

Open-source projects have neither "production deployments" nor formal "incidents", so this adapter applies
explicit proxies (SPEC-002 §3): releases are deployments, bug-labelled issues are incidents, and a bug opened
shortly after a release is attributed to it. People are never identified: every `author_id` is ``"anon"``
(RN-09). Every request has a timeout, bounded retries and an on-disk cache with TTL (RN-12).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from maestro.domain.entities import (
    ChangedFile,
    Commit,
    Deployment,
    Incident,
    Period,
    PullRequest,
    Repository,
    Severity,
)

API = "https://api.github.com"
ANON = "anon"  # RN-09: metrics are about teams, never about individuals
PER_PAGE = 100
MAX_COMMIT_PAGES = 10
MAX_RELEASE_PAGES = 3
MAX_ISSUE_PAGES = 3
MAX_PR_PAGES = 5
RETRY_STATUSES = {500, 502, 503, 504}

# (status, headers, body) — injectable so tests never touch the network.
Fetch = Callable[[str, dict[str, str]], tuple[int, dict[str, str], bytes]]


class GitHubRateLimitedError(RuntimeError):
    def __init__(self, reset_at: datetime | None) -> None:
        when = f" — resets at {reset_at:%Y-%m-%d %H:%M} UTC" if reset_at else ""
        super().__init__(
            f"GitHub API rate limit reached{when}. "
            "Set GITHUB_TOKEN (5.000 req/h) or observe fewer repositories."
        )
        self.reset_at = reset_at


class GitHubApiError(RuntimeError):
    pass


def urllib_fetch(
    url: str, headers: dict[str, str], timeout_s: float = 20
) -> tuple[int, dict[str, str], bytes]:
    if not url.startswith(f"{API}/"):
        msg = f"Refusing to fetch outside {API}: {url}"
        raise GitHubApiError(msg)
    req = urllib.request.Request(url, headers=headers)  # noqa: S310 — host fixed above
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True, slots=True)
class GitHubPublicOptions:
    repos: tuple[str, ...]
    max_prs: int = 40
    incident_labels: tuple[str, ...] = ("bug",)
    cfr_attribution_days: int = 7
    cache_dir: Path | None = Path("data/local/cache/github")
    cache_ttl_hours: int = 6
    timeout_s: int = 20
    max_retries: int = 2


class GitHubPublicProvider:
    """Read-only `DevOpsProvider` for public repositories (``owner/name``)."""

    def __init__(
        self,
        options: GitHubPublicOptions,
        token: str | None = None,
        fetch: Fetch | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.options = options
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN") or None
        self._fetch: Fetch = fetch or (lambda url, headers: urllib_fetch(url, headers, options.timeout_s))
        self._sleep = sleep
        self._clock = clock
        self._memo: dict[str, Any] = {}

    # ── HTTP ────────────────────────────────────────────────────────────────
    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "maestro-toolkit (https://github.com/bife29/maestro)",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _cache_path(self, url: str) -> Path | None:
        if self.options.cache_dir is None:
            return None
        return self.options.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _get(self, path: str, **params: str | int) -> Any:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"{API}{path}" + (f"?{query}" if query else "")
        if url in self._memo:
            return self._memo[url]
        cache = self._cache_path(url)
        if cache and cache.exists():
            entry = json.loads(cache.read_text(encoding="utf-8"))
            fetched = datetime.fromisoformat(entry["fetched_at"])
            if self._clock() - fetched < timedelta(hours=self.options.cache_ttl_hours):
                self._memo[url] = entry["body"]
                return entry["body"]
        body = self._request(url)
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(
                json.dumps({"fetched_at": self._clock().isoformat(), "url": url, "body": body}),
                encoding="utf-8",
            )
        self._memo[url] = body
        return body

    def _request(self, url: str) -> Any:
        attempt = 0
        while True:
            status, headers, raw = self._fetch(url, self._headers())
            if status == 200:
                return json.loads(raw.decode("utf-8"))
            if status in (403, 429) and headers.get("x-ratelimit-remaining") == "0":
                reset = headers.get("x-ratelimit-reset")
                raise GitHubRateLimitedError(datetime.fromtimestamp(int(reset), tz=UTC) if reset else None)
            if status in RETRY_STATUSES and attempt < self.options.max_retries:
                attempt += 1
                self._sleep(2**attempt * 0.5)
                continue
            msg = f"GitHub API {status} for {url}: {raw[:200]!r}"
            raise GitHubApiError(msg)

    def _paged(self, path: str, max_pages: int, **params: str | int) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            batch = self._get(path, per_page=PER_PAGE, page=page, **params)
            if not isinstance(batch, list):
                break
            items.extend(batch)
            if len(batch) < PER_PAGE:
                break
        return items

    # ── DevOpsProvider ──────────────────────────────────────────────────────
    def list_repositories(self) -> list[Repository]:
        repos: list[Repository] = []
        for full_name in self.options.repos:
            data = self._get(f"/repos/{full_name}")
            repos.append(
                Repository(
                    id=data["full_name"],
                    name=data["full_name"],
                    language=data.get("language") or "unknown",
                    team=data["owner"]["login"],
                )
            )
        return repos

    def list_commits(self, repository_id: str, period: Period) -> list[Commit]:
        raw = self._paged(
            f"/repos/{repository_id}/commits",
            MAX_COMMIT_PAGES,
            since=_iso(period.start),
            until=_iso(period.end),
        )
        commits: list[Commit] = []
        for c in raw:
            authored = _dt((c.get("commit") or {}).get("author", {}).get("date"))
            if authored is None or not period.contains(authored):
                continue
            commits.append(
                Commit(
                    sha=c["sha"],
                    repository_id=repository_id,
                    authored_at=authored,
                    author_id=ANON,
                    additions=0,
                    deletions=0,
                    files_changed=0,
                )
            )
        return commits

    def _releases(self, repository_id: str) -> list[dict[str, Any]]:
        raw = self._paged(f"/repos/{repository_id}/releases", MAX_RELEASE_PAGES)
        published = [r for r in raw if not r.get("draft") and r.get("published_at")]
        return sorted(published, key=lambda r: r["published_at"])

    def list_deployments(self, repository_id: str, period: Period) -> list[Deployment]:
        """Release → deployment; `commit_sha` = median-aged commit since the previous release (§3)."""
        releases = self._releases(repository_id)
        if not releases:
            return []
        first = _dt(releases[0]["published_at"])
        assert first is not None
        lookback = Period(min(first, period.start) - timedelta(days=120), period.end)
        commits = sorted(self.list_commits(repository_id, lookback), key=lambda c: c.authored_at)
        deployments: list[Deployment] = []
        previous: datetime | None = None
        for rel in releases:
            published = _dt(rel["published_at"])
            assert published is not None
            batch = [
                c
                for c in commits
                if (previous is None or c.authored_at > previous) and c.authored_at <= published
            ]
            sha = batch[len(batch) // 2].sha if batch else f"release-{rel['id']}"
            previous = published
            if period.contains(published):
                deployments.append(
                    Deployment(
                        id=f"release-{rel['id']}",
                        repository_id=repository_id,
                        deployed_at=published,
                        commit_sha=sha,
                        succeeded=True,
                    )
                )
        return deployments

    def list_incidents(self, repository_id: str, period: Period) -> list[Incident]:
        """Bug-labelled issue → incident; attributed to a release published up to N days before it opened."""
        raw = self._paged(
            f"/repos/{repository_id}/issues",
            MAX_ISSUE_PAGES,
            state="all",
            labels=",".join(self.options.incident_labels),
            since=_iso(period.start),
            sort="created",
            direction="desc",
        )
        releases = self._releases(repository_id)
        window = timedelta(days=self.options.cfr_attribution_days)
        incidents: list[Incident] = []
        for issue in raw:
            if "pull_request" in issue:
                continue
            started = _dt(issue.get("created_at"))
            if started is None or not period.contains(started):
                continue
            caused_by = None
            for rel in reversed(releases):
                published = _dt(rel["published_at"])
                if published is not None and published <= started:
                    if started - published <= window:
                        caused_by = f"release-{rel['id']}"
                    break
            incidents.append(
                Incident(
                    id=f"issue-{issue['number']}",
                    repository_id=repository_id,
                    started_at=started,
                    resolved_at=_dt(issue.get("closed_at")),
                    severity=Severity.SEV2,
                    caused_by_deployment_id=caused_by,
                )
            )
        return incidents

    def list_pull_requests(self, repository_id: str, period: Period) -> list[PullRequest]:
        """Most recent `max_prs` PRs created in the period, enriched with detail + reviews (2 calls each)."""
        candidates: list[dict[str, Any]] = []
        for page in range(1, MAX_PR_PAGES + 1):
            batch = self._get(
                f"/repos/{repository_id}/pulls",
                state="all",
                sort="created",
                direction="desc",
                per_page=PER_PAGE,
                page=page,
            )
            if not batch:
                break
            reached_start = False
            for pr in batch:
                created = _dt(pr["created_at"])
                if created is None:
                    continue
                if created < period.start:
                    reached_start = True
                    break
                if period.contains(created):
                    candidates.append(pr)
            if reached_start or len(batch) < PER_PAGE or len(candidates) >= self.options.max_prs:
                break
        return [self._pull_request(repository_id, pr) for pr in candidates[: self.options.max_prs]]

    def _pull_request(self, repository_id: str, summary: dict[str, Any]) -> PullRequest:
        number = summary["number"]
        detail = self._get(f"/repos/{repository_id}/pulls/{number}")
        reviews = self._get(f"/repos/{repository_id}/pulls/{number}/reviews", per_page=PER_PAGE)
        reviews = reviews if isinstance(reviews, list) else []
        submitted = sorted(d for d in (_dt(r.get("submitted_at")) for r in reviews) if d is not None)
        rounds = 1 + sum(1 for r in reviews if r.get("state") == "CHANGES_REQUESTED")
        ai_reviewed = any((r.get("user") or {}).get("type") == "Bot" for r in reviews)
        return PullRequest(
            id=f"{repository_id}#{number}",
            repository_id=repository_id,
            title=str(detail.get("title") or ""),
            author_id=ANON,
            created_at=_dt(detail["created_at"]) or datetime.now(UTC),
            first_review_at=submitted[0] if submitted else None,
            merged_at=_dt(detail.get("merged_at")),
            review_rounds=rounds,
            ai_reviewed=ai_reviewed,
            description="",
            files=_spread_files(
                int(detail.get("changed_files") or 0),
                int(detail.get("additions") or 0),
                int(detail.get("deletions") or 0),
            ),
        )

    def get_pull_request(self, pull_request_id: str) -> PullRequest | None:
        repo, _, number = pull_request_id.partition("#")
        if not number.isdigit():
            return None
        return self._pull_request(repo, {"number": int(number)})


def _spread_files(count: int, additions: int, deletions: int) -> tuple[ChangedFile, ...]:
    """The REST summary only gives totals; spread them over `count` placeholder files so sizes stay right."""
    if count <= 0:
        return ()
    add_each, add_rest = divmod(additions, count)
    del_each, del_rest = divmod(deletions, count)
    return tuple(
        ChangedFile(
            path=f"file-{i + 1}",
            additions=add_each + (add_rest if i == 0 else 0),
            deletions=del_each + (del_rest if i == 0 else 0),
        )
        for i in range(count)
    )


__all__ = [
    "ANON",
    "GitHubApiError",
    "GitHubPublicOptions",
    "GitHubPublicProvider",
    "GitHubRateLimitedError",
    "urllib_fetch",
]
