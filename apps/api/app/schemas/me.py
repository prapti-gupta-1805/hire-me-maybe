"""Request/response shapes for /me endpoints. The JSONB shapes reuse core's schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.domain.enums import FactKind, UnknownPolicy
from core.domain.schemas.facts import validate_fact_data
from core.domain.schemas.matching import WorkAuthorizationEntry
from core.domain.schemas.preferences import HardConstraint, ScoringWeights, SoftPreferences


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


# --- account -----------------------------------------------------------------------
class OnboardingStatus(ApiModel):
    has_profile: bool
    fact_count: int
    has_preferences: bool
    complete: bool  # enough to start matching: a profile, at least one fact, preferences


class MeOut(ApiModel):
    id: UUID
    email: str
    display_name: str | None
    created_at: datetime
    deletion_scheduled_for: datetime | None
    onboarding: OnboardingStatus


class MeUpdate(ApiModel):
    display_name: str | None = Field(default=None, max_length=100)


# --- profile -----------------------------------------------------------------------
class ProfileIn(ApiModel):
    headline: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=5000)
    years_experience: Decimal | None = Field(default=None, ge=0, le=99)
    graduation_date: date | None = None
    highest_degree: str | None = Field(default=None, max_length=100)
    work_authorization: list[WorkAuthorizationEntry] = []


class ProfileOut(ProfileIn):
    updated_at: datetime | None  # None until the profile is first saved


# --- facts -------------------------------------------------------------------------
class FactIn(ApiModel):
    kind: FactKind
    data: dict[str, Any]
    parent_fact_id: UUID | None = None

    @model_validator(mode="after")
    def _data_matches_kind(self) -> "FactIn":
        # Validate here too (not only on DB write) so the client gets a clear 422.
        self.data = validate_fact_data(self.kind, self.data)
        return self


class FactPatch(ApiModel):
    """Kind can't change: delete and re-create instead. Any user edit marks it verified."""

    data: dict[str, Any] | None = None
    parent_fact_id: UUID | None = None


class FactOut(ApiModel):
    id: UUID
    kind: FactKind
    parent_fact_id: UUID | None
    data: dict[str, Any]
    source: str | None
    user_verified: bool
    created_at: datetime
    updated_at: datetime


# --- preferences ---------------------------------------------------------------------
class PreferencesIn(ApiModel):
    hard_constraints: list[HardConstraint] = []
    soft_preferences: SoftPreferences = SoftPreferences()
    scoring_weights: ScoringWeights = ScoringWeights()
    unknown_policy: UnknownPolicy = UnknownPolicy.LENIENT

    @model_validator(mode="after")
    def _unique_constraint_ids(self) -> "PreferencesIn":
        ids = [c.id for c in self.hard_constraints]
        if len(ids) != len(set(ids)):
            raise ValueError("hard constraint ids must be unique")
        return self


class PreferencesOut(PreferencesIn):
    version: int  # 0 = never saved; these are the defaults
    updated_at: datetime | None


class PreferencesPreview(ApiModel):
    active_jobs: int
    passing: int
    # True until the full eligibility engine (Phase 5) exists: only the cheap constraints
    # (employment type, excluded companies) are applied, so `passing` is an upper bound.
    approximate: bool
