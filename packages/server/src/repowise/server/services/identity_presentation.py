"""Explicit projections of repository identities for server responses."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from repowise.core.author_identity import IdentityResolver
from repowise.core.identity_presentation import (
    IdentityPresenter,
    PresentedIdentity,
    get_identity_presenter,
)
from repowise.core.persistence.models import Change, GitCommit
from repowise.server.services.owner_profile import owner_data


def ambiguous_owner_names(data: Any) -> set[str]:
    """Names used by multiple resolved owners in the stored ownership inventory."""
    keys: dict[str, set[str]] = {}
    for row in data.git_rows:
        observations = [
            (row["primary_owner_name"], row["primary_owner_email"]),
            *((author.get("name"), author.get("email")) for author in row["top_authors_json"]),
        ]
        for name, email in observations:
            if name:
                keys.setdefault(name, set()).add(data.resolve(name, email))
    return {name for name, identities in keys.items() if len(identities) > 1}


async def author_observations(
    session: AsyncSession, repo_id: str, author: str | None
) -> tuple[tuple[str | None, str | None], ...] | None:
    """Resolve a visible or raw contributor label within this repository."""
    presenter = get_identity_presenter()
    if not presenter.protected or author is None:
        return None
    data = await owner_data(session, repo_id)
    resolve = data.resolve
    keys: set[str] = set()
    for acc in data.accs.values():
        person = presenter.present(acc.key, acc.name, acc.email, acc.kind)
        if author in (acc.name, acc.email, person.key, person.name, person.email):
            keys.add(acc.key)
    observations: list[tuple[str, str | None, str | None]] = []
    for model in (GitCommit, Change):
        rows = await session.execute(
            select(model.author_name, model.author_email)
            .where(model.repository_id == repo_id)
            .distinct()
        )
        for name, email in rows:
            key = resolve(name, email) if name or email else ""
            if key:
                person = presenter.present(key, name or "", email, resolve.kind(key))
                if author in (name, email, person.key, person.name, person.email):
                    keys.add(key)
                observations.append((key, name, email))
    if not keys:
        return None
    return tuple({(name, email) for key, name, email in observations if key in keys})


def present_observation(
    resolve: IdentityResolver | None, name: str | None, email: str | None
) -> PresentedIdentity | None:
    """Present an observation, falling back to a stable name-only pseudonym."""
    if not name and not email:
        return None
    key = resolve(name, email) if resolve is not None else ""
    if not key:
        value = (name or email or "").strip().casefold()
        key = f"name:{value}" if name else value
    kind = resolve.kind(key) if resolve is not None else "human"
    return get_identity_presenter().present(key, name or "", email, kind)


def project_git_metadata(
    response: Any, resolve: IdentityResolver, presenter: IdentityPresenter | None = None
) -> Any:
    """Project the documented GitMetadataResponse fields without mutating its source."""
    presenter = presenter or get_identity_presenter()
    if not presenter.protected:
        return response
    result = response.model_copy(deep=True)
    name, email = result.primary_owner_name, result.primary_owner_email
    key = resolve(name, email) if name or email else ""
    if key:
        person = presenter.present(key, name or "", email, resolve.kind(key))
        result.primary_owner_name = person.name if name else name
        result.primary_owner_email = person.email
    if result.recent_owner_name:
        recent_key = resolve(result.recent_owner_name, None)
        if recent_key:
            result.recent_owner_name = presenter.present(
                recent_key, result.recent_owner_name, None, resolve.kind(recent_key)
            ).name
    authors = []
    for author in result.top_authors:
        name, email = author.get("name"), author.get("email")
        key = resolve(name, email) if name or email else ""
        if not key:
            authors.append(author)
            continue
        person = presenter.present(key, name or "", email, resolve.kind(key))
        authors.append(
            {
                **author,
                **({"name": person.name} if name else {}),
                **({"email": person.email} if email else {}),
            }
        )
    result.top_authors = authors
    for commit in result.significant_commits:
        name, email = commit.get("author_name"), commit.get("author_email")
        key = resolve(name, email) if name or email else ""
        if key:
            person = presenter.present(key, name or "", email, resolve.kind(key))
            if name:
                commit["author_name"] = person.name
            if email:
                commit["author_email"] = person.email
    return result
