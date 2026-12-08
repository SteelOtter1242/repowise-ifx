"""Protected contributor output and navigation, without changing indexed identities."""

from __future__ import annotations

import json
from urllib.parse import quote

import pytest

from repowise.core.identity_presentation import IdentityPresenter, get_identity_presenter
from repowise.core.persistence import crud
from repowise.core.persistence.database import get_session
from repowise.server.routers.owners import _to_profile
from repowise.server.services.owner_profile import _OwnerAccumulator, aggregate_owners
from tests.unit.server.conftest import create_test_repo
from tests.unit.server.test_history_routes import _commit
from tests.unit.server.test_owners import _seed


@pytest.fixture
def identity_policy(tmp_path, monkeypatch):
    key = tmp_path / "key"
    key.write_bytes(b"synthetic-output-presentation-key")
    key.chmod(0o600)
    monkeypatch.setenv("REPOWISE_IDENTITY_MODE", "pseudonymized")
    monkeypatch.setenv("REPOWISE_IDENTITY_SCOPE", "fixture-workspace")
    monkeypatch.setenv("REPOWISE_IDENTITY_KEY_VERSION", "test1")
    monkeypatch.setenv("REPOWISE_IDENTITY_KEY_FILE", str(key))
    get_identity_presenter.cache_clear()
    yield get_identity_presenter()
    get_identity_presenter.cache_clear()


async def test_protected_contributor_outputs_and_navigation(client, app, identity_policy):
    repo = await create_test_repo(client)
    repo_id = repo["id"]
    await _seed(app.state.session_factory, repo_id)
    base = f"/api/repos/{repo_id}/owners"
    directory = (await client.get(base)).json()
    assert directory["total"] == 2
    expected = identity_policy.present("alice@example.com", "Alice", "alice@example.com")
    alice = next(entry for entry in directory["items"] if entry["key"] == expected.key)
    assert alice["files_owned"] == alice["hotspots_owned"] == 1
    assert alice["name"] == expected.name

    profile_response = await client.get(f"{base}/{alice['key']}")
    assert profile_response.status_code == 200
    profile = profile_response.json()
    assert profile["aliases"] == {"names": [expected.name], "emails": [expected.email]}
    coauthor = profile["co_authors"][0]
    assert coauthor["key"] != alice["key"]
    assert (await client.get(f"{base}/{coauthor['key']}")).status_code == 200
    assert (await client.get(f"{base}/{quote(coauthor['email'], safe='')}")).status_code == 200
    assert (await client.get(f"{base}/{quote('alice@example.com', safe='')}")).status_code == 200
    raw_search = (await client.get(base, params={"q": "Alice"})).json()
    assert raw_search["total"] == 1
    assert raw_search["items"][0]["name"] == expected.name
    assert (await client.get(base, params={"q": expected.name})).json()["total"] == 1

    summary = await client.get(f"{base}/summary")
    matrix_response = await client.get(f"{base}/knowledge-matrix")
    assert summary.status_code == matrix_response.status_code == 200
    matrix = matrix_response.json()
    assert matrix["identity_presentation"] == identity_policy.provenance.to_dict()
    assert {author["key"] for author in matrix["authors"]} == {
        entry["key"] for entry in directory["items"]
    }
    assert profile["name"] == expected.name
    assert matrix["authors"][0]["name"] == expected.name
    assert matrix["authors"][0]["email"] != "alice@example.com"
    assert summary.json()["concentration"]["owners"][0]["name"] != "Alice"

    async with get_session(app.state.session_factory) as session:
        raw, _ = await aggregate_owners(session, repo_id)
    assert raw["alice@example.com"].name == "Alice"
    assert raw["alice@example.com"].alias_emails == ["alice@example.com"]


def test_alias_presentation_preserves_counts_and_cached_identity(monkeypatch, identity_policy):
    acc = _OwnerAccumulator(
        key="person@example.invalid",
        name="Fixture Person",
        email="person@example.invalid",
        alias_names=["Fixture Person", "Other Name"],
        alias_emails=["person@example.invalid", "alias@example.invalid"],
        files_owned=4,
        hotspots_owned=2,
    )
    monkeypatch.setattr(
        "repowise.server.routers.owners.get_identity_presenter", lambda: IdentityPresenter()
    )
    raw = _to_profile(acc, {}).model_dump()
    assert raw["aliases"] == {"names": acc.alias_names, "emails": acc.alias_emails}

    monkeypatch.setattr(
        "repowise.server.routers.owners.get_identity_presenter", lambda: identity_policy
    )
    projected = _to_profile(acc, {}).model_dump()
    assert projected["aliases"] == {
        "names": [projected["name"]] * len(acc.alias_names),
        "emails": [projected["email"]] * len(acc.alias_emails),
    }
    assert projected["files_owned"] == raw["files_owned"] == 4
    assert projected["hotspots_owned"] == raw["hotspots_owned"] == 2
    assert _to_profile(acc, {}).model_dump()["aliases"] == projected["aliases"]
    assert acc.alias_names == ["Fixture Person", "Other Name"]
    assert acc.alias_emails == ["person@example.invalid", "alias@example.invalid"]
    acc.email = None
    no_primary_email = _to_profile(acc, {}).model_dump()
    assert no_primary_email["email"] is None
    assert no_primary_email["aliases"]["emails"] == projected["aliases"]["emails"]


async def test_name_only_identity_keeps_missing_email_and_safe_links(client, app, identity_policy):
    repo = await create_test_repo(client)
    async with get_session(app.state.session_factory) as session:
        await crud.upsert_git_metadata(
            session,
            repository_id=repo["id"],
            file_path="src/name_only.py",
            primary_owner_name="Fixture Person",
            primary_owner_commit_pct=1.0,
            top_authors_json=json.dumps([{"name": "Fixture Person", "commit_count": 1}]),
        )
        await crud.upsert_git_commits_bulk(session, repo["id"], [_commit("a", 1, "Other")])
    base = f"/api/repos/{repo['id']}/owners"
    directory = (await client.get(base)).json()
    person = directory["items"][0]
    assert person["email"] is None
    assert person["key"].startswith("pid1_test1_")
    profile = await client.get(f"{base}/{person['key']}")
    assert profile.status_code == 200
    assert profile.json()["aliases"] == {"names": [person["name"]], "emails": []}
    legacy_key = quote(f"name:{person['name']}", safe="")
    assert (await client.get(f"{base}/{legacy_key}")).status_code == 200
    matrix = (await client.get(f"{base}/knowledge-matrix")).json()
    assert matrix["authors"][0]["email"] is None
    assert matrix["authors"][0]["name"].startswith("Contributor-")
    for path in ("commits", "commits/health-summary", "changes", "changes/summary", "wins"):
        url = f"/api/repos/{repo['id']}/{path}"
        response = await client.get(url, params={"author": person["key"]})
        assert response.status_code == 200, (path, response.text)
        assert (await client.get(url, params={"author": "Fixture Person"})).status_code == 200
    commits = await client.get(f"/api/repos/{repo['id']}/commits", params={"author": person["key"]})
    assert commits.json()["total"] == 0
    unfiltered = await client.get(f"/api/repos/{repo['id']}/commits")
    assert unfiltered.json()["total"] == 1
