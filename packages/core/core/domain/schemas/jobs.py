"""The shape of the JSONB columns on job_extractions.

These are facts an LLM pulled out of a job description (ADR-04: the LLM only extracts;
deterministic code decides eligibility). Anything the posting doesn't say stays None
or "unknown": never guessed.
"""

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from core.domain.enums import CompPeriod
from core.domain.schemas.base import CountryCode, CurrencyCode, Schema, Score01


class JobLocation(Schema):
    city: str | None = None
    region: str | None = None  # state / province
    country: str | None = None
    iso2: CountryCode | None = None


class Compensation(Schema):
    currency: CurrencyCode | None = None
    period: CompPeriod | None = None
    min: float | None = Field(default=None, ge=0)
    max: float | None = Field(default=None, ge=0)
    fixed_pct: float | None = Field(default=None, ge=0, le=100)  # share that isn't variable
    has_equity: bool | None = None
    is_paid: bool | None = None  # None = posting doesn't say
    source_span: str | None = None  # the exact JD text this came from

    @model_validator(mode="after")
    def _min_le_max(self) -> "Compensation":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("comp min is greater than max")
        return self


class SkillRequirement(Schema):
    name: str = Field(min_length=1)  # as written in the JD: "Postgres"
    canonical: str | None = None  # normalized: "postgresql"
    evidence_span: str | None = None


class EducationRequirement(Schema):
    level: Literal["high_school", "associate", "bachelor", "master", "phd", "any"] | None = None
    fields: list[str] = []  # "Computer Science", "related field"...
    required: bool = True  # False = "preferred"
    evidence_span: str | None = None


class GraduationWindow(Schema):
    """For internships/new-grad roles: "graduating between Dec 2026 and Jun 2027"."""

    earliest: date | None = None
    latest: date | None = None
    evidence_span: str | None = None


FieldConfidence = dict[str, Score01]
"""Per extracted field, how sure the extractor is: {"comp": 0.9, "visa_sponsorship": 0.3}."""

FieldEvidence = dict[str, str]
"""Per extracted field, the quoted JD span it came from."""
