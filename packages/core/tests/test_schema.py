"""The database enforces the rules, not just the Python code.

Each test tries to write something invalid and checks that it's refused.
"""

import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import (
    Application,
    ApplicationEvent,
    AuditLog,
    CandidateProfile,
    Company,
    Job,
    JobMatch,
    JobSource,
    PreferenceSet,
    ProfileFact,
    User,
)
from core.domain.enums import ApplicationStatus, AtsType, FactKind, OnUnknown
from core.domain.schemas.preferences import RequirePaid, ScoringWeights, SoftPreferences


async def make_user(db: AsyncSession, email: str = "a@example.com") -> User:
    user = User(auth_provider_id=f"test|{uuid.uuid4()}", email=email)
    db.add(user)
    await db.flush()
    return user


def prefs(user: User, **overrides: object) -> PreferenceSet:
    fields: dict[str, object] = {
        "user_id": user.id,
        "hard_constraints": [],
        "soft_preferences": SoftPreferences(),
        "scoring_weights": ScoringWeights(),
    }
    return PreferenceSet(**(fields | overrides))


# --- CHECK constraints from enums ---------------------------------------------------
async def test_check_constraint_rejects_unknown_status(db: AsyncSession) -> None:
    user = await make_user(db)
    db.add(Application(user_id=user.id, manual_title="SWE Intern", status="aplied"))  # typo
    with pytest.raises(IntegrityError, match="ck_applications_status_valid"):
        await db.flush()


async def test_application_needs_job_or_manual_title(db: AsyncSession) -> None:
    user = await make_user(db)
    db.add(Application(user_id=user.id, status=ApplicationStatus.SHORTLISTED))
    with pytest.raises(IntegrityError, match="ck_applications_job_or_manual_title"):
        await db.flush()


async def test_email_is_case_insensitive(db: AsyncSession) -> None:
    await make_user(db, "Someone@Example.com")
    found = await db.scalar(select(User).where(User.email == "someone@example.com"))
    assert found is not None
    db.add(User(auth_provider_id="test|dupe", email="SOMEONE@example.com"))
    with pytest.raises(IntegrityError, match="uq_users_email"):
        await db.flush()


async def test_tier_must_match_eligibility(db: AsyncSession) -> None:
    """A failed hard constraint must always land in the 'ineligible' tier."""
    user = await make_user(db)
    # Only touch rows this test creates: the database may already hold seed data.
    company = Company(name="Acme Test", normalized_name="acme test")
    db.add(company)
    await db.flush()
    source = JobSource(kind=AtsType.GREENHOUSE, company_id=company.id)
    db.add(source)
    await db.flush()
    job = Job(
        company_id=company.id, source_id=source.id, external_id="1",
        url="https://x.test/1", title="SWE",
    )  # fmt: skip
    db.add(job)
    await db.flush()
    db.add(
        JobMatch(
            user_id=user.id, job_id=job.id, preference_set_version=1,
            eligibility="fail", tier="strong", total_score=70,
        )
    )  # fmt: skip
    with pytest.raises(IntegrityError, match="ck_job_matches_tier_matches_eligibility"):
        await db.flush()


# --- partial unique indexes -----------------------------------------------------------
async def test_only_one_active_preference_set_per_user(db: AsyncSession) -> None:
    user = await make_user(db)
    db.add(prefs(user, name="default"))
    await db.flush()
    db.add(prefs(user, name="backup"))  # also active
    with pytest.raises(IntegrityError, match="uq_preference_sets_one_active_per_user"):
        await db.flush()


async def test_inactive_preference_sets_are_unlimited(db: AsyncSession) -> None:
    user = await make_user(db)
    db.add_all([prefs(user, name="a"), prefs(user, name="b", is_active=False)])
    db.add(prefs(user, name="c", is_active=False))
    await db.flush()


# --- JSONB validated on write ---------------------------------------------------------
async def test_jsonb_column_round_trips_as_typed_objects(db: AsyncSession) -> None:
    user = await make_user(db)
    ps = prefs(user, hard_constraints=[{"id": "c2", "type": "require_paid", "on_unknown": "fail"}])
    db.add(ps)
    await db.flush()
    await db.refresh(ps)  # re-read every column from Postgres, through the read path
    assert ps.hard_constraints == [RequirePaid(id="c2", on_unknown=OnUnknown.FAIL)]
    assert ps.scoring_weights.skills == 0.25


async def test_jsonb_rejects_invalid_constraint(db: AsyncSession) -> None:
    user = await make_user(db)
    bad = {"id": "c3", "type": "min_fixed_comp", "amount": -5, "currency": "USD", "period": "month"}
    db.add(prefs(user, hard_constraints=[bad]))
    with pytest.raises(Exception) as err:  # SQLAlchemy wraps the pydantic error
        await db.flush()
    assert "greater than 0" in str(err.value)


async def test_jsonb_rejects_unknown_keys(db: AsyncSession) -> None:
    """A typo'd key is an error, not silently stored."""
    with pytest.raises(ValidationError):
        SoftPreferences.model_validate({"preferred_titel": ["ML Engineer"]})


async def test_profile_fact_data_validated_against_its_kind(db: AsyncSession) -> None:
    user = await make_user(db)
    profile = CandidateProfile(user_id=user.id)
    db.add(profile)
    await db.flush()

    good = ProfileFact(profile_id=profile.id, kind=FactKind.SKILL, data={"name": "Python"})
    db.add(good)
    await db.flush()
    assert good.data == {"name": "Python", "category": None, "years": None}

    # Valid as a skill, but this fact says it's an experience: missing company and title.
    db.add(ProfileFact(profile_id=profile.id, kind=FactKind.EXPERIENCE, data={"name": "Python"}))
    with pytest.raises(ValidationError):
        await db.flush()


# --- append-only tables ---------------------------------------------------------------
async def test_audit_log_rejects_update_and_delete(db: AsyncSession) -> None:
    db.add(AuditLog(actor="system", action="test"))
    await db.flush()
    for stmt in ("UPDATE audit_log SET action = 'edited'", "DELETE FROM audit_log"):
        # The savepoint sees the error and rolls back just the failed statement,
        # so the transaction stays usable for the next one.
        with pytest.raises(DBAPIError, match="append-only"):
            async with db.begin_nested():
                await db.execute(text(stmt))


async def test_application_events_reject_update_but_cascade_delete(db: AsyncSession) -> None:
    user = await make_user(db)
    app = Application(user_id=user.id, manual_title="SWE", status=ApplicationStatus.APPLIED)
    db.add(app)
    await db.flush()
    db.add(ApplicationEvent(application_id=app.id, actor="user", type="created"))
    await db.flush()

    with pytest.raises(DBAPIError, match="append-only"):
        async with db.begin_nested():
            await db.execute(
                text("UPDATE application_events SET type = 'edited' WHERE application_id = :id"),
                {"id": app.id},
            )

    # Deleting the application removes its history through ON DELETE CASCADE.
    await db.execute(text("DELETE FROM applications WHERE id = :id"), {"id": app.id})
    remaining = await db.scalar(
        text("SELECT count(*) FROM application_events WHERE application_id = :id"),
        {"id": app.id},
    )
    assert remaining == 0


async def test_company_ats_token_is_unique_per_ats(db: AsyncSession) -> None:
    db.add(Company(name="A", normalized_name="a", ats_type="greenhouse", ats_board_token="x"))
    db.add(Company(name="B", normalized_name="b", ats_type="lever", ats_board_token="x"))
    await db.flush()  # same token on a different ATS is fine
    db.add(Company(name="C", normalized_name="c", ats_type="greenhouse", ats_board_token="x"))
    with pytest.raises(IntegrityError, match="uq_companies_ats_type_ats_board_token"):
        await db.flush()
