"""Profile, facts and preferences. Every query is scoped to the signed-in user.

Rule: look rows up *through* the user (WHERE profile.user_id = :me). A fact id that
belongs to someone else is then simply "not found": a 404, never a 403, so the API
doesn't even reveal that the id exists.
"""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.me import FactIn, FactPatch, PreferencesIn, PreferencesOut, PreferencesPreview
from core.db.models import CandidateProfile, Job, JobExtraction, PreferenceSet, ProfileFact, User
from core.domain.enums import FactKind, JobStatus
from core.domain.schemas.facts import validate_fact_data
from core.domain.schemas.preferences import EmploymentTypeIn, ExcludeCompanies


def _not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")


# --- profile -------------------------------------------------------------------------
async def get_profile(db: AsyncSession, user: User) -> CandidateProfile | None:
    return await db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))


async def get_or_create_profile(db: AsyncSession, user: User) -> CandidateProfile:
    profile = await get_profile(db, user)
    if profile is None:
        profile = CandidateProfile(user_id=user.id, work_authorization=[])
        db.add(profile)
        await db.flush()
    return profile


async def put_profile(db: AsyncSession, user: User, values: dict[str, Any]) -> CandidateProfile:
    profile = await get_or_create_profile(db, user)
    for field, value in values.items():
        setattr(profile, field, value)
    await db.commit()
    await db.refresh(profile)
    return profile


# --- facts ---------------------------------------------------------------------------
def _my_facts(user: User):
    return (
        select(ProfileFact)
        .join(CandidateProfile, ProfileFact.profile_id == CandidateProfile.id)
        .where(CandidateProfile.user_id == user.id)
    )


async def list_facts(db: AsyncSession, user: User, kind: FactKind | None) -> list[ProfileFact]:
    stmt = _my_facts(user).order_by(ProfileFact.kind, ProfileFact.created_at)
    if kind is not None:
        stmt = stmt.where(ProfileFact.kind == kind)
    return list(await db.scalars(stmt))


async def get_fact(db: AsyncSession, user: User, fact_id: UUID) -> ProfileFact:
    fact = await db.scalar(_my_facts(user).where(ProfileFact.id == fact_id))
    if fact is None:
        raise _not_found("fact")
    return fact


async def _check_parent(db: AsyncSession, user: User, parent_id: UUID | None) -> None:
    if parent_id is None:
        return
    parent = await get_fact(db, user, parent_id)  # 404 if it isn't ours
    if parent.kind not in (FactKind.EXPERIENCE, FactKind.PROJECT, FactKind.EDUCATION):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "only experience, project and education facts can have child facts",
        )


async def create_fact(db: AsyncSession, user: User, body: FactIn) -> ProfileFact:
    profile = await get_or_create_profile(db, user)
    await _check_parent(db, user, body.parent_fact_id)
    fact = ProfileFact(
        profile_id=profile.id,
        kind=body.kind,
        data=body.data,
        parent_fact_id=body.parent_fact_id,
        source="manual",
        user_verified=True,  # the user typed it themselves
    )
    db.add(fact)
    await db.commit()
    await db.refresh(fact)
    return fact


async def patch_fact(db: AsyncSession, user: User, fact_id: UUID, body: FactPatch) -> ProfileFact:
    fact = await get_fact(db, user, fact_id)
    changes = body.model_dump(exclude_unset=True)
    if "data" in changes and changes["data"] is not None:
        fact.data = validate_fact_data(fact.kind, changes["data"])
    if "parent_fact_id" in changes:
        if changes["parent_fact_id"] == fact.id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "a fact can't be its own parent"
            )
        await _check_parent(db, user, changes["parent_fact_id"])
        fact.parent_fact_id = changes["parent_fact_id"]
    # Reviewing or editing a parsed fact is the user vouching for it (ADR-06).
    fact.user_verified = True
    await db.commit()
    await db.refresh(fact)
    return fact


async def delete_fact(db: AsyncSession, user: User, fact_id: UUID) -> None:
    fact = await get_fact(db, user, fact_id)
    await db.delete(fact)  # child facts (bullets) go too: ON DELETE CASCADE
    await db.commit()


async def count_facts(db: AsyncSession, user: User) -> int:
    stmt = select(func.count()).select_from(_my_facts(user).subquery())
    return await db.scalar(stmt) or 0


# --- preferences -----------------------------------------------------------------------
async def get_active_preferences(db: AsyncSession, user: User) -> PreferenceSet | None:
    return await db.scalar(
        select(PreferenceSet).where(PreferenceSet.user_id == user.id, PreferenceSet.is_active)
    )


def preferences_out(ps: PreferenceSet | None) -> PreferencesOut:
    if ps is None:  # never saved: show the defaults
        return PreferencesOut(**PreferencesIn().model_dump(), version=0, updated_at=None)
    return PreferencesOut(
        hard_constraints=ps.hard_constraints,
        soft_preferences=ps.soft_preferences,
        scoring_weights=ps.scoring_weights,
        unknown_policy=ps.unknown_policy,
        version=ps.version,
        updated_at=ps.updated_at,
    )


async def put_preferences(db: AsyncSession, user: User, body: PreferencesIn) -> PreferenceSet:
    ps = await get_active_preferences(db, user)
    if ps is None:
        ps = PreferenceSet(user_id=user.id, name="default", is_active=True, version=0)
        db.add(ps)
    ps.hard_constraints = body.hard_constraints
    ps.soft_preferences = body.soft_preferences
    ps.scoring_weights = body.scoring_weights
    ps.unknown_policy = body.unknown_policy
    # Every save is a new version, so matches scored against an older one can be found
    # and re-scored.
    ps.version = (ps.version or 0) + 1
    await db.commit()
    await db.refresh(ps)
    return ps


async def preview(db: AsyncSession, body: PreferencesIn) -> PreferencesPreview:
    """How many active jobs pass the cheap constraints. Phase 5 replaces this with the
    full eligibility engine."""
    active = select(Job.id).where(Job.status == JobStatus.ACTIVE)
    passing = active
    for c in body.hard_constraints:
        if isinstance(c, ExcludeCompanies):
            passing = passing.where(Job.company_id.not_in(c.company_ids))
        elif isinstance(c, EmploymentTypeIn):
            # Drop jobs whose *known* type is outside the allowed list. Jobs with no
            # extraction yet (unknown type) are kept, since this count is an upper bound.
            # NOT EXISTS (not a join) so several such constraints can stack safely.
            wrong_type = select(JobExtraction.job_id).where(
                JobExtraction.job_id == Job.id,
                JobExtraction.employment_type.not_in([v.value for v in c.values]),
            )
            passing = passing.where(~wrong_type.exists())

    async def count(stmt: Any) -> int:
        return await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    return PreferencesPreview(
        active_jobs=await count(active), passing=await count(passing), approximate=True
    )
