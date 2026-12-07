"""Everything under /me: the signed-in user's own account, profile, facts and preferences.

There is deliberately no /users/{id}: a user can only ever address their own data.
"""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.deps import AnyStateUser, CurrentUser, DbSession
from app.schemas.me import (
    FactIn,
    FactOut,
    FactPatch,
    MeOut,
    MeUpdate,
    OnboardingStatus,
    PreferencesIn,
    PreferencesOut,
    PreferencesPreview,
    ProfileIn,
    ProfileOut,
)
from app.services import profile as svc
from app.services import users
from core.db.models import CandidateProfile, User
from core.domain.enums import FactKind

router = APIRouter(prefix="/me", tags=["me"])


async def _me_out(db: DbSession, user: User) -> MeOut:
    prof = await svc.get_profile(db, user)
    facts = await svc.count_facts(db, user)
    prefs = await svc.get_active_preferences(db, user)
    return MeOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
        deletion_scheduled_for=users.purge_due_at(user),
        onboarding=OnboardingStatus(
            has_profile=prof is not None,
            fact_count=facts,
            has_preferences=prefs is not None,
            complete=prof is not None and facts > 0 and prefs is not None,
        ),
    )


def _profile_out(p: CandidateProfile | None) -> ProfileOut:
    if p is None:
        return ProfileOut(updated_at=None)
    return ProfileOut.model_validate(p)


# --- account -------------------------------------------------------------------------
@router.get("", response_model=MeOut)
async def get_me(db: DbSession, user: CurrentUser) -> MeOut:
    return await _me_out(db, user)


@router.patch("", response_model=MeOut)
async def update_me(db: DbSession, user: CurrentUser, body: MeUpdate) -> MeOut:
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.commit()
    return await _me_out(db, user)


@router.delete("", status_code=status.HTTP_202_ACCEPTED, response_model=MeOut)
async def delete_me(db: DbSession, user: CurrentUser) -> MeOut:
    """Schedule the account for deletion. It's purged for good after 7 days."""
    await users.schedule_deletion(db, user)
    return await _me_out(db, user)


@router.post("/restore", response_model=MeOut)
async def restore_me(db: DbSession, user: AnyStateUser) -> MeOut:
    """Cancel a pending deletion (only possible before the purge runs)."""
    await users.restore(db, user)
    return await _me_out(db, user)


# --- profile -------------------------------------------------------------------------
@router.get("/profile", response_model=ProfileOut)
async def get_profile(db: DbSession, user: CurrentUser) -> ProfileOut:
    return _profile_out(await svc.get_profile(db, user))


@router.put("/profile", response_model=ProfileOut)
async def put_profile(db: DbSession, user: CurrentUser, body: ProfileIn) -> ProfileOut:
    return _profile_out(await svc.put_profile(db, user, body.model_dump()))


# --- facts ---------------------------------------------------------------------------
@router.get("/facts", response_model=list[FactOut])
async def list_facts(
    db: DbSession, user: CurrentUser, kind: FactKind | None = None
) -> list[FactOut]:
    return [FactOut.model_validate(f) for f in await svc.list_facts(db, user, kind)]


@router.post("/facts", status_code=status.HTTP_201_CREATED, response_model=FactOut)
async def create_fact(db: DbSession, user: CurrentUser, body: FactIn) -> FactOut:
    return FactOut.model_validate(await svc.create_fact(db, user, body))


@router.patch("/facts/{fact_id}", response_model=FactOut)
async def patch_fact(db: DbSession, user: CurrentUser, fact_id: UUID, body: FactPatch) -> FactOut:
    return FactOut.model_validate(await svc.patch_fact(db, user, fact_id, body))


@router.delete("/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fact(db: DbSession, user: CurrentUser, fact_id: UUID) -> Response:
    await svc.delete_fact(db, user, fact_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- preferences ---------------------------------------------------------------------
@router.get("/preferences", response_model=PreferencesOut)
async def get_preferences(db: DbSession, user: CurrentUser) -> PreferencesOut:
    return svc.preferences_out(await svc.get_active_preferences(db, user))


@router.put("/preferences", response_model=PreferencesOut)
async def put_preferences(db: DbSession, user: CurrentUser, body: PreferencesIn) -> PreferencesOut:
    return svc.preferences_out(await svc.put_preferences(db, user, body))


@router.post("/preferences/preview", response_model=PreferencesPreview)
async def preview_preferences(
    db: DbSession, user: CurrentUser, body: PreferencesIn
) -> PreferencesPreview:
    """How many active jobs would pass these constraints. Nothing is saved."""
    return await svc.preview(db, body)
