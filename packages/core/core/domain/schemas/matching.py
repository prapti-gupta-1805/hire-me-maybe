"""The shape of job_matches JSONB columns and candidate_profiles.work_authorization."""

from typing import Any

from pydantic import Field

from core.domain.enums import WorkAuthStatus
from core.domain.schemas.base import CountryCode, Schema, Score01


class ConstraintOutcome(Schema):
    """Why a hard constraint failed (or couldn't be checked) for this job."""

    constraint_id: str
    reason: str  # human-readable: "Stipend $2,000/mo is below your $3,000/mo minimum"
    evidence: str | None = None  # quoted JD span


class DimensionScore(Schema):
    score: Score01
    confidence: Score01 = 1.0
    evidence: list[str] = []
    details: dict[str, Any] = {}  # dimension-specific extras, e.g. matched/missing skills


DimensionScores = dict[str, DimensionScore]
"""{"skills": DimensionScore, "experience": ...}: keys match ScoringWeights fields."""


class WorkAuthorizationEntry(Schema):
    country: CountryCode
    status: WorkAuthStatus
    note: str | None = Field(default=None, max_length=500)
