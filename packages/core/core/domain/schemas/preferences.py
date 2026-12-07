"""The shape of preference_sets JSONB columns.

hard_constraints: rules a job must pass to be shown at all (Phase 5 evaluates them).
soft_preferences: things that only move the score (Phase 6).
scoring_weights:  how much each scoring dimension counts.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from core.domain.enums import CompPeriod, EmploymentType, OnUnknown
from core.domain.schemas.base import CountryCode, CurrencyCode, Schema


# --- hard constraints (the constraint DSL, plan Phase 5.1) ---------------------
class _Constraint(Schema):
    id: str = Field(min_length=1)
    # None = fall back to the preference set's unknown_policy.
    on_unknown: OnUnknown | None = None


class ExcludeIndustry(_Constraint):
    type: Literal["exclude_industry"] = "exclude_industry"
    values: list[str] = Field(min_length=1)


class RequirePaid(_Constraint):
    type: Literal["require_paid"] = "require_paid"


class MinFixedComp(_Constraint):
    type: Literal["min_fixed_comp"] = "min_fixed_comp"
    amount: float = Field(gt=0)
    currency: CurrencyCode
    period: CompPeriod


class MaxVariablePct(_Constraint):
    type: Literal["max_variable_pct"] = "max_variable_pct"
    value: float = Field(ge=0, le=100)


class LocationAllowed(_Constraint):
    type: Literal["location_allowed"] = "location_allowed"
    countries: list[CountryCode] = []
    cities: list[str] = []
    allow_remote: bool = True
    remote_must_include_country: CountryCode | None = None


class WorkAuthorization(_Constraint):
    type: Literal["work_authorization"] = "work_authorization"
    needs_sponsorship_in: list[CountryCode] = Field(min_length=1)


class EmploymentTypeIn(_Constraint):
    type: Literal["employment_type_in"] = "employment_type_in"
    values: list[EmploymentType] = Field(min_length=1)


class ExcludeCompanies(_Constraint):
    type: Literal["exclude_companies"] = "exclude_companies"
    company_ids: list[UUID] = Field(min_length=1)


class ExcludeTitleKeywords(_Constraint):
    type: Literal["exclude_title_keywords"] = "exclude_title_keywords"
    values: list[str] = Field(min_length=1)


class MaxYearsRequired(_Constraint):
    type: Literal["max_years_required"] = "max_years_required"
    value: float = Field(ge=0)


HardConstraint = Annotated[
    ExcludeIndustry
    | RequirePaid
    | MinFixedComp
    | MaxVariablePct
    | LocationAllowed
    | WorkAuthorization
    | EmploymentTypeIn
    | ExcludeCompanies
    | ExcludeTitleKeywords
    | MaxYearsRequired,
    Field(discriminator="type"),  # the "type" key picks which model validates the rest
]


# --- soft preferences -------------------------------------------------------------
class TargetComp(Schema):
    amount: float = Field(gt=0)
    currency: CurrencyCode
    period: CompPeriod


class Boost(Schema):
    """A user-weighted nudge like "prefer AI startups": ±10 points at most (plan 6.1)."""

    id: str = Field(min_length=1)
    label: str
    keywords: list[str] = []
    points: float = Field(ge=-10, le=10)


class SoftPreferences(Schema):
    preferred_titles: list[str] = []
    preferred_industries: list[str] = []
    preferred_cities: list[str] = []
    preferred_countries: list[CountryCode] = []
    remote_preference: Literal["prefer", "neutral", "avoid"] = "neutral"
    open_to_relocation: bool = False
    target_comp: TargetComp | None = None
    boosts: list[Boost] = []


# --- scoring weights ----------------------------------------------------------------
class ScoringWeights(Schema):
    """Defaults from plan 6.1. Weights are normalized when scoring, so only ratios matter."""

    skills: float = Field(default=0.25, ge=0)
    experience: float = Field(default=0.20, ge=0)
    compensation: float = Field(default=0.15, ge=0)
    location: float = Field(default=0.10, ge=0)
    industry: float = Field(default=0.10, ge=0)
    role: float = Field(default=0.10, ge=0)
    growth: float = Field(default=0.10, ge=0)

    @model_validator(mode="after")
    def _not_all_zero(self) -> "ScoringWeights":
        if sum(self.model_dump().values()) <= 0:
            raise ValueError("at least one scoring weight must be positive")
        return self
