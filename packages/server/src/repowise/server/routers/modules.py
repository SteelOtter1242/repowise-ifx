"""/api/repos/{repo_id}/modules — Module Health endpoints.

Per-module rollups of ownership, churn, dead-code, docs, and decisions.
No core ingestion changes.
"""

from __future__ import annotations

from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from repowise.core.identity_presentation import get_identity_presenter
from repowise.core.persistence.models import DecisionRecord
from repowise.server.deps import get_db_session, verify_api_key
from repowise.server.schemas import (
    GoverningDecisionRef,
    ModuleHealthDetail,
    ModuleHealthOwner,
    ModuleHealthSummary,
    Paginated,
)
from repowise.server.services.identity_presentation import (
    present_observation,
)
from repowise.server.services.module_health import (
    aggregate_modules,
    build_single_file_health,
    detail_extras,
    summarize,
)
from repowise.server.services.owner_profile import owner_data

router = APIRouter(
    prefix="/api/repos",
    tags=["modules"],
    dependencies=[Depends(verify_api_key)],
)


@router.get(
    "/{repo_id}/modules/health",
    response_model=Paginated[ModuleHealthSummary],
)
async def list_module_health(
    repo_id: str,
    sort: str = Query(
        "health_score", description="health_score | hotspot_count | dead_code_lines | file_count"
    ),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
) -> Paginated[ModuleHealthSummary]:
    accs = await aggregate_modules(session, repo_id)
    data = await owner_data(session, repo_id) if get_identity_presenter().protected else None
    resolve = data.resolve if data else None
    rows = []
    for acc in accs.values():
        base = summarize(acc)
        if resolve and base["primary_owner"]:
            name = base["primary_owner"]
            person = present_observation(resolve, name, acc.owner_emails.get(name))
            base["primary_owner"] = person.name if person else name
        rows.append(ModuleHealthSummary(**base))

    # Default ascending for health_score (worst first); descending for others.
    if sort == "health_score":
        rows.sort(key=lambda r: r.health_score)
    elif sort == "hotspot_count":
        rows.sort(key=lambda r: r.hotspot_count, reverse=True)
    elif sort == "dead_code_lines":
        rows.sort(key=lambda r: r.dead_code_lines, reverse=True)
    elif sort == "file_count":
        rows.sort(key=lambda r: r.file_count, reverse=True)

    total = len(rows)
    page = rows[offset : offset + limit]
    next_offset = offset + limit if offset + limit < total else None
    return Paginated[ModuleHealthSummary](
        items=page,
        total=total,
        has_more=next_offset is not None,
        next_offset=next_offset,
    )


async def _decision_refs(
    session: AsyncSession, repo_id: str, decision_ids: list[str]
) -> list[GoverningDecisionRef]:
    """Hydrate decision ids into title-bearing refs (UUIDs are unreadable)."""
    if not decision_ids:
        return []
    rows = (
        (
            await session.execute(
                select(DecisionRecord).where(
                    DecisionRecord.repository_id == repo_id,
                    DecisionRecord.id.in_(decision_ids),
                )
            )
        )
        .scalars()
        .all()
    )
    by_id = {d.id: d for d in rows}
    refs: list[GoverningDecisionRef] = []
    for did in decision_ids:
        d = by_id.get(did)
        refs.append(
            GoverningDecisionRef(
                id=did,
                title=d.title if d else did,
                status=d.status if d else "unknown",
            )
        )
    return refs


def _project_owners(base: dict, owners: list[dict], resolve) -> None:
    if not resolve:
        return
    primary = base["primary_owner"]
    for owner in owners:
        raw_name = owner["name"]
        person = present_observation(resolve, raw_name, owner.get("email"))
        if person is not None:
            owner["key"] = person.key
            owner["name"] = person.name
            owner["email"] = person.email
        if raw_name == primary:
            base["primary_owner"] = owner["name"]


@router.get(
    "/{repo_id}/modules/health/{module_path:path}",
    response_model=ModuleHealthDetail,
)
async def get_module_health(
    repo_id: str,
    module_path: str,
    session: AsyncSession = Depends(get_db_session),
) -> ModuleHealthDetail:
    from repowise.server.services.module_health import top_level_module

    accs = await aggregate_modules(session, repo_id)
    data = await owner_data(session, repo_id) if get_identity_presenter().protected else None
    resolve = data.resolve if data else None
    decoded = unquote(module_path)

    # 1. Exact module match
    acc = accs.get(decoded)
    if acc is not None:
        base = summarize(acc)
        extras = detail_extras(acc)
        _project_owners(base, extras["owners"], resolve)
        return ModuleHealthDetail(
            **base,
            owners=[ModuleHealthOwner(**o) for o in extras["owners"]],
            top_hotspots=extras["top_hotspots"],
            governing_decisions=await _decision_refs(
                session, repo_id, extras["governing_decisions"]
            ),
            contributor_count=extras["contributor_count"],
        )

    # 2. Single-file health from individual DB rows
    single = await build_single_file_health(session, repo_id, decoded)
    if single is not None:
        owners = single.pop("owners")
        top_hotspots = single.pop("top_hotspots")
        governing_decisions = single.pop("governing_decisions")
        contributor_count = single.pop("contributor_count")
        _project_owners(single, owners, resolve)
        return ModuleHealthDetail(
            **single,
            owners=[ModuleHealthOwner(**o) for o in owners],
            top_hotspots=top_hotspots,
            governing_decisions=await _decision_refs(session, repo_id, governing_decisions),
            contributor_count=contributor_count,
        )

    # 3. Parent module fallback
    acc = accs.get(top_level_module(decoded))
    if acc is not None:
        base = summarize(acc)
        extras = detail_extras(acc)
        _project_owners(base, extras["owners"], resolve)
        return ModuleHealthDetail(
            **base,
            owners=[ModuleHealthOwner(**o) for o in extras["owners"]],
            top_hotspots=extras["top_hotspots"],
            governing_decisions=await _decision_refs(
                session, repo_id, extras["governing_decisions"]
            ),
            contributor_count=extras["contributor_count"],
        )

    raise HTTPException(status_code=404, detail="Module not found")
