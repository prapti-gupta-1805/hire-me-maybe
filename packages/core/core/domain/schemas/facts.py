"""The shape of profile_facts.data, one model per fact kind (ADR-06).

A fact is one small, verifiable claim about the candidate. Generated resumes, cover
letters and emails must cite fact IDs, which is how "never invent experience" is enforced.
Resume bullets are their own facts (kind=achievement) whose parent is the experience
or project they belong to.
"""

from datetime import date
from typing import Literal

from pydantic import Field, HttpUrl, model_validator

from core.domain.enums import FactKind
from core.domain.schemas.base import Schema


class _Dated(Schema):
    start_date: date | None = None
    end_date: date | None = None  # None with is_current=True means "present"
    is_current: bool = False

    @model_validator(mode="after")
    def _check_dates(self) -> "_Dated":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        if self.is_current and self.end_date:
            raise ValueError("a current entry can't have an end_date")
        return self


class ExperienceFact(_Dated):
    company: str = Field(min_length=1)
    title: str = Field(min_length=1)
    location: str | None = None
    employment_type: str | None = None  # free text here; jobs use the EmploymentType enum
    summary: str | None = None


class EducationFact(_Dated):
    institution: str = Field(min_length=1)
    degree: str | None = None  # "B.Tech", "BS", "MS"...
    field_of_study: str | None = None
    gpa: float | None = Field(default=None, ge=0)
    gpa_scale: float | None = Field(default=None, gt=0)
    honors: list[str] = []


class ProjectFact(_Dated):
    name: str = Field(min_length=1)
    description: str | None = None
    url: HttpUrl | None = None
    technologies: list[str] = []


class SkillFact(Schema):
    name: str = Field(min_length=1)
    category: Literal["language", "framework", "tool", "platform", "domain", "soft"] | None = None
    years: float | None = Field(default=None, ge=0)


class CertificationFact(Schema):
    name: str = Field(min_length=1)
    issuer: str | None = None
    issued_on: date | None = None
    expires_on: date | None = None
    credential_url: HttpUrl | None = None


class AchievementFact(Schema):
    """Usually a resume bullet; its parent_fact_id points at an experience or project."""

    text: str = Field(min_length=1)
    metrics: list[str] = []  # quantities quoted in the text, e.g. ["40%", "2M users"]


class PublicationFact(Schema):
    title: str = Field(min_length=1)
    venue: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2100)
    authors: list[str] = []
    url: HttpUrl | None = None


class LinkFact(Schema):
    label: Literal["github", "linkedin", "portfolio", "scholar", "other"]
    url: HttpUrl


FACT_SCHEMAS: dict[FactKind, type[Schema]] = {
    FactKind.EXPERIENCE: ExperienceFact,
    FactKind.EDUCATION: EducationFact,
    FactKind.PROJECT: ProjectFact,
    FactKind.SKILL: SkillFact,
    FactKind.CERTIFICATION: CertificationFact,
    FactKind.ACHIEVEMENT: AchievementFact,
    FactKind.PUBLICATION: PublicationFact,
    FactKind.LINK: LinkFact,
}


def validate_fact_data(kind: FactKind | str, data: object) -> dict[str, object]:
    """Validate `data` against the schema for `kind`; return the JSON-ready dict to store."""
    model = FACT_SCHEMAS[FactKind(kind)]
    return model.model_validate(data).model_dump(mode="json")
