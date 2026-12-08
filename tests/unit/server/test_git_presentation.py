"""Assessment labels use pseudonyms while Git detail and technical access remain intact."""

import json

from repowise.core.persistence import crud
from repowise.core.persistence.database import get_session
from repowise.server.routers.knowledge_map import router as knowledge_map_router
from tests.unit.server.conftest import create_test_repo
from tests.unit.server.test_history_routes import _seed
from tests.unit.server.test_owners_presentation import identity_policy  # noqa: F401


async def test_history_filters_and_output(client, app, identity_policy):  # noqa: F811
    repo = await create_test_repo(client)
    await _seed(app, repo["id"])
    base = f"/api/repos/{repo['id']}"
    ann = identity_policy.present("ann@example.com", "Ann", "ann@example.com")
    commits = await client.get(f"{base}/commits", params={"author": ann.key})
    assert commits.status_code == 200, commits.text
    assert commits.json()["total"] == 3
    assert all(c["author_name"] == ann.name for c in commits.json()["items"])
    assert all(c["subject"] for c in commits.json()["items"])
    by_label = await client.get(f"{base}/commits", params={"author": ann.name})
    assert by_label.json()["total"] == 3
    by_email = await client.get(f"{base}/commits", params={"author": ann.email})
    assert by_email.status_code == 200
    assert by_email.json()["total"] == 3
    other_repo = await create_test_repo(client)
    other_commits = await client.get(
        f"/api/repos/{other_repo['id']}/commits", params={"author": ann.key}
    )
    assert other_commits.status_code == 200
    assert other_commits.json()["total"] == 0
    for path in ("commits", "commits/health-summary", "changes", "changes/summary", "wins"):
        response = await client.get(f"{base}/{path}", params={"author": "Ann"})
        assert response.status_code == 200, (path, response.text)
    changes = await client.get(f"{base}/changes", params={"author": ann.key})
    assert changes.status_code == 200, changes.text
    wins = await client.get(f"{base}/wins", params={"author": ann.key})
    assert wins.status_code == 200, wins.text
    assert wins.json()["author"] == ann.key


async def test_nested_git_metadata_and_silos(client, app, identity_policy):  # noqa: F811
    app.include_router(knowledge_map_router)
    repo = await create_test_repo(client)
    async with get_session(app.state.session_factory) as session:
        await crud.upsert_git_metadata(
            session,
            repository_id=repo["id"],
            file_path="src/example.py",
            primary_owner_name="Fixture Person",
            primary_owner_email="person@example.com",
            primary_owner_commit_pct=0.9,
            recent_owner_name="Fixture Person",
            top_authors_json=json.dumps(
                [{"name": "Fixture Person", "email": "person@example.com", "commit_count": 8}]
            ),
            significant_commits_json=json.dumps(
                [
                    {
                        "sha": "abc",
                        "author": "Fixture Person",
                        "message": "person@example.com",
                        "body": "Fixture Person",
                    }
                ]
            ),
            is_hotspot=True,
        )
    base = f"/api/repos/{repo['id']}"
    for path, params in (
        ("git-metadata", {"file_path": "src/example.py"}),
        ("knowledge-map", {}),
        ("hotspots", {}),
        ("ownership", {"granularity": "file"}),
        ("git-summary", {}),
        ("reviewer-suggestions", {"paths": "src/example.py"}),
        ("modules/health", {}),
        ("modules/health/src", {}),
    ):
        response = await client.get(f"{base}/{path}", params=params)
        assert response.status_code == 200, (path, response.text)
    metadata = (
        await client.get(f"{base}/git-metadata", params={"file_path": "src/example.py"})
    ).json()
    assert metadata["primary_owner_commit_pct"] == 0.9
    assert metadata["top_authors"][0]["commit_count"] == 8
    assert metadata["significant_commits"][0]["author"] == "Fixture Person"
    assert metadata["significant_commits"][0]["message"] == "person@example.com"
    assert metadata["recent_owner_name"].startswith("Contributor-")
    searched = await client.get(f"{base}/hotspots", params={"q": "Fixture Person"})
    assert searched.json()["total"] == 1

    expected = identity_policy.present("person@example.com", "Fixture Person", "person@example.com")
    for path, params in (
        ("health/files/breakdown", {"file_path": "src/example.py"}),
        ("files/src/example.py", {}),
    ):
        response = await client.get(f"{base}/{path}", params=params)
        assert response.status_code == 200, (path, response.text)
        payload = response.json()
        signals = payload["signals"] if path.startswith("health/") else payload["health"]["signals"]
        assert signals["primary_owner_name"] == expected.name
        assert signals["recent_owner_name"].startswith("Contributor-")
        assert signals["primary_owner_commit_pct"] == 0.9


async def test_blast_radius_symbols_decisions_and_metrics_keep_details(
    client, app, tmp_path, identity_policy  # noqa: F811
):
    from datetime import UTC, datetime

    from repowise.core.persistence.models import (
        GitCommit,
        GitCommitFile,
        GitFunctionBlame,
        GraphEdge,
        GraphNode,
        WikiSymbol,
    )
    from repowise.server.routers.blast_radius import router as blast_router
    from repowise.server.routers.decisions import router as decisions_router
    from repowise.server.routers.symbols import router as symbols_router
    from repowise.server.routers.workspace import router as workspace_router
    from repowise.server.routers.workspace_metrics import router as metrics_router

    app.include_router(blast_router)
    app.include_router(symbols_router)
    app.include_router(decisions_router)
    app.include_router(metrics_router)
    app.include_router(workspace_router)

    repo = await create_test_repo(client)
    rid = repo["id"]
    sha = "b" * 40
    async with get_session(app.state.session_factory) as session:
        session.add(GraphNode(id="n0", repository_id=rid, node_id="src/core.py", node_type="file"))
        session.add(GraphNode(id="n1", repository_id=rid, node_id="src/app.py", node_type="file"))
        session.add(
            GraphEdge(
                id="e0",
                repository_id=rid,
                source_node_id="src/app.py",
                target_node_id="src/core.py",
                edge_type="imports",
            )
        )
        await crud.upsert_git_metadata(
            session,
            repository_id=rid,
            file_path="src/core.py",
            primary_owner_name="Alice Real",
            primary_owner_email="alice.real@example.com",
            primary_owner_commit_pct=1.0,
        )
        await crud.upsert_git_metadata(
            session,
            repository_id=rid,
            file_path="src/app.py",
            primary_owner_name="Bob Real",
            primary_owner_email="bob.real@example.com",
            primary_owner_commit_pct=0.8,
        )
        session.add(
            GitCommit(
                repository_id=rid,
                sha=sha,
                author_name="Alice Real",
                author_email="alice.real@example.com",
                subject="fix: Alice Real touched src/core.py",
                committed_at=datetime(2026, 10, 1, tzinfo=UTC),
                files_changed=1,
            )
        )
        session.add(GitCommitFile(repository_id=rid, sha=sha, file_path="src/core.py"))
        session.add(
            WikiSymbol(
                id="sym1",
                repository_id=rid,
                symbol_id="src/core.py::run",
                name="run",
                qualified_name="core.run",
                kind="function",
                file_path="src/core.py",
                language="python",
            )
        )
        session.add(
            GitFunctionBlame(
                repository_id=rid,
                symbol_id="src/core.py::run",
                file_path="src/core.py",
                owner_name="Alice Real",
                owner_line_pct=1.0,
                mod_count=2,
                recent_mod_count=1,
            )
        )
        rec = await crud.upsert_decision(
            session,
            repository_id=rid,
            title="Keep core pure",
            status="proposed",
            decision="No IO in core",
            rationale="Testable",
            affected_files=["src/core.py"],
            source="cli",
        )
        await crud.accept_decision(session, rec, accepter="Alice Real", kind="person")

    expected_alice = identity_policy.present(
        "alice.real@example.com", "Alice Real", "alice.real@example.com"
    )
    expected_bob = identity_policy.present(
        "bob.real@example.com", "Bob Real", "bob.real@example.com"
    )
    base = f"/api/repos/{rid}"
    candidates = await client.get(f"{base}/blast-radius/changes")
    assert candidates.status_code == 200
    assert candidates.json()["changes"][0]["author"] == expected_alice.name
    assert candidates.json()["changes"][0]["title"]

    blast = await client.post(
        f"{base}/blast-radius", json={"changed_files": ["src/core.py"], "with_graph": True}
    )
    assert blast.status_code == 200
    assert blast.json()["changed_owners"][0]["email"] == expected_alice.email
    assert {r["email"] for r in blast.json()["recommended_reviewers"]} == {
        expected_alice.email,
        expected_bob.email,
    }

    symbols = await client.get("/api/symbols", params={"repo_id": rid})
    assert symbols.status_code == 200
    assert symbols.json()["items"][0]["blame_owner_name"] == expected_alice.name

    sym_detail = await client.get(
        "/api/symbols/detail", params={"repo_id": rid, "symbol_id": "src/core.py::run"}
    )
    assert sym_detail.status_code == 200
    assert sym_detail.json()["symbol"]["blame_owner_name"] == expected_alice.name

    decisions = await client.get(f"{base}/decisions")
    assert decisions.status_code == 200
    assert decisions.json()[0]["accepter"] == "Alice Real"
    assert decisions.json()[0]["evidence_preview"] is None

    ws_resp = await client.get("/api/workspace")
    assert ws_resp.status_code == 200
    assert ws_resp.json()["identity_mode"] == "pseudonymized"

    from repowise.core.precedent.store import Episode, EpisodeStore, default_store_path
    from repowise.server.routers.episodes import router as episodes_router

    app.include_router(episodes_router)
    repo_row = await client.get(f"/api/repos/{rid}")
    local_root = tmp_path / "ep-repo"
    local_root.mkdir()
    async with get_session(app.state.session_factory) as session:
        db_repo = await crud.get_repository(session, rid)
        db_repo.local_path = str(local_root)
    with EpisodeStore(default_store_path(local_root)) as store:
        store._upsert(
            [
                Episode(
                    tier="git",
                    kind="code_fix",
                    subject="Alice Real fixed core",
                    body="Signed-off-by: Alice Real <alice.real@example.com>",
                    evidence="alice.real@example.com",
                    nodes=("src/core.py",),
                    birth_commit=sha,
                    birth_at=1700000000.0,
                )
            ],
            1700000000.0,
        )
        store._conn.commit()
    episodes = await client.get(f"{base}/episodes")
    assert episodes.status_code == 200
    assert episodes.json()["episodes"][0]["subject"] == "Alice Real fixed core"
    assert episodes.json()["episodes"][0]["evidence"] == "alice.real@example.com"
    _ = repo_row

    metrics = await client.get(f"{base}/workspace-metrics")
    assert metrics.status_code == 200

