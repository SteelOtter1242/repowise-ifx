"""/api/repos/{repo_id}/dead-code — Dead code findings endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from repowise.core.analysis.dead_code.risk_factors import (
    RISK_CAP_CONFIDENCE,
)
from repowise.core.analysis.dead_code.serving import (
    FindingFilters,
    ServedFinding,
    serve_findings,
    split_production,
)
from repowise.core.identity_presentation import get_identity_presenter
from repowise.core.persistence import crud
from repowise.core.persistence.crud.analysis.dead_code import finding_origins
from repowise.server.deps import cross_repo_cut_inputs, get_db_session, verify_api_key
from repowise.server.routers._unverified import UnverifiedQuery
from repowise.server.schemas import (
    DeadCodeAnalyzeResponse,
    DeadCodeFindingResponse,
    DeadCodePatchRequest,
    DeadCodeSummaryResponse,
)
from repowise.server.services.analysis_ran_at import dead_code_analyzed_at
from repowise.server.services.identity_presentation import present_observation
from repowise.server.services.owner_profile import OwnerData, owner_data

router = APIRouter(
    tags=["dead-code"],
    dependencies=[Depends(verify_api_key)],
)


@dataclass(frozen=True)
class _ProtectedOwners:
    data: OwnerData
    by_path: dict[str, dict[str, Any]]


async def _protected_owners(session: AsyncSession, repo_id: str) -> _ProtectedOwners | None:
    if not get_identity_presenter().protected:
        return None
    data = await owner_data(session, repo_id)
    return _ProtectedOwners(data, {row["file_path"]: row for row in data.git_rows})


def _response(f: ServedFinding, context: _ProtectedOwners | None = None) -> DeadCodeFindingResponse:
    response = DeadCodeFindingResponse.from_orm(f)
    if f.cross_repo_note:
        # Evidence is the list the finding's signals already render from.
        response.evidence.append(f.cross_repo_note)
    if get_identity_presenter().protected:
        row = context.by_path.get(f.file_path) if context else None
        if response.primary_owner:
            person = present_observation(
                context.data.resolve if context else None,
                row["primary_owner_name"] if row else response.primary_owner,
                row["primary_owner_email"] if row else None,
            )
            response.primary_owner = person.name if person else None
    return response


@router.get(
    "/api/repos/{repo_id}/dead-code",
    response_model=list[DeadCodeFindingResponse],
)
async def list_dead_code(
    repo_id: str,
    request: Request,
    kind: str | None = Query(None, description="Filter by finding kind"),
    min_confidence: float = Query(RISK_CAP_CONFIDENCE, ge=0.0, le=1.0),
    status: str = Query("open"),
    safe_only: bool = Query(False),
    limit: int = Query(100, ge=1, le=500),
    include_unverified: bool = UnverifiedQuery,
    session: AsyncSession = Depends(get_db_session),
) -> list[DeadCodeFindingResponse]:
    """List dead code findings for a repository."""
    # The cut only lowers confidence, so the SQL floor keeps a superset.
    rows = await crud.get_dead_code_findings(
        session,
        repo_id,
        kind=kind,
        min_confidence=min_confidence,
        status=status,
        include_unverified=include_unverified,
    )
    filters = FindingFilters(
        kind=None, safe_only=safe_only, min_confidence=min_confidence, directory=None, owner=None
    )
    findings = serve_findings(rows, **cross_repo_cut_inputs(request, repo_id), filters=filters)
    # Production code only, as the summary counts it.
    findings, _outside = split_production(
        findings, await finding_origins(session, repo_id, findings)
    )
    findings.sort(key=lambda f: -f.confidence)
    context = await _protected_owners(session, repo_id)
    return [_response(f, context) for f in findings[:limit]]


@router.post(
    "/api/repos/{repo_id}/dead-code/analyze",
    response_model=DeadCodeAnalyzeResponse,
    status_code=202,
)
async def analyze_dead_code(
    repo_id: str,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Trigger a fresh dead code analysis.

    Runs an index-only pipeline job (no LLM work) — dead-code detection is
    part of the analysis stage, so a re-index refreshes the findings. Returns
    202 with the job id; poll or stream it like any other job.
    """
    from sqlalchemy import select

    from repowise.core.persistence.models import GenerationJob
    from repowise.server.routers.repos import _launch_job_task

    repo = await crud.get_repository(session, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    active = await session.execute(
        select(GenerationJob.id)
        .where(GenerationJob.repository_id == repo_id)
        .where(GenerationJob.status.in_(["pending", "running"]))
        .limit(1)
    )
    if active.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409, detail="A job is already in progress for this repository"
        )

    job = await crud.upsert_generation_job(
        session,
        repository_id=repo_id,
        status="pending",
        config={"mode": "index_only", "source": "dead_code_analyze"},
    )
    # Commit so the background task's separate session can see the row.
    await session.commit()
    _launch_job_task(request, job.id, repo_id)
    return {"job_id": job.id, "status": "accepted", "repository_id": repo_id}


@router.get(
    "/api/repos/{repo_id}/dead-code/summary",
    response_model=DeadCodeSummaryResponse,
)
async def dead_code_summary(
    repo_id: str,
    request: Request,
    include_unverified: bool = UnverifiedQuery,
    session: AsyncSession = Depends(get_db_session),
) -> DeadCodeSummaryResponse:
    """Get aggregate dead code statistics for a repository."""
    summary = await crud.get_dead_code_summary(
        session, repo_id, include_unverified=include_unverified, **cross_repo_cut_inputs(request, repo_id)
    )
    analyzed_at = await dead_code_analyzed_at(session, repo_id)
    return DeadCodeSummaryResponse(**summary, analyzed_at=analyzed_at)


@router.patch("/api/dead-code/{finding_id}", response_model=DeadCodeFindingResponse)
async def resolve_finding(
    finding_id: str,
    body: DeadCodePatchRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> DeadCodeFindingResponse:
    """Update the status of a dead code finding."""
    valid_statuses = {"acknowledged", "resolved", "false_positive", "open"}
    if body.status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {sorted(valid_statuses)}",
        )

    finding = await crud.update_dead_code_status(session, finding_id, body.status, body.note)
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    repo_id = finding.repository_id
    context = await _protected_owners(session, repo_id)
    return _response(serve_findings([finding], **cross_repo_cut_inputs(request, repo_id))[0], context)
