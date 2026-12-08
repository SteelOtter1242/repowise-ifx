from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from repowise.server.routers.code_health import churn_routes


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("git_metadata", "expected"),
    [
        (
            {
                "scored.py": SimpleNamespace(
                    commit_count_90d=0,
                    churn_percentile=0.0,
                    last_commit_at=datetime(2026, 7, 1, tzinfo=UTC),
                ),
                "unscored.py": SimpleNamespace(
                    commit_count_90d=2,
                    churn_percentile=1.0,
                    last_commit_at=datetime(2026, 10, 1, tzinfo=UTC),
                ),
            },
            "2026-07-01T00:00:00+00:00",
        ),
        ({}, None),
    ],
)
async def test_churn_reports_latest_change_for_scored_files(monkeypatch, git_metadata, expected):
    async def repo(_session, _repo_id):
        return SimpleNamespace(id="r")

    async def metrics(_session, _repo_id):
        return [
            SimpleNamespace(file_path="scored.py", score=7.0, max_ccn=9, nloc=40),
            SimpleNamespace(file_path="unscored.py", score=None, max_ccn=0, nloc=0),
        ]

    async def git_meta(_session, _repo_id):
        return git_metadata

    monkeypatch.setattr(churn_routes.crud, "get_repository", repo)
    monkeypatch.setattr(churn_routes.crud, "get_health_metrics", metrics)
    monkeypatch.setattr(churn_routes.crud, "get_all_git_metadata", git_meta)

    payload = await churn_routes.churn_complexity("r", limit=300, session=None)

    assert payload["total"] == 0
    assert payload["latest_change_at"] == expected
