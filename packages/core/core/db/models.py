"""SQLAlchemy models for the MVP 1 schema (plan.md, Phase 1.1).

Reading guide:
- Users own profiles, preference sets, matches and applications.
- Companies, job sources and jobs are global: every user sees the same job rows
  (ADR-03). Only job_matches is per (user, job).
- Tables for MVP 2-4 (research reports, contacts, generated artifacts, outbound actions,
  integrations) are designed in plan.md 1.2 and get migrations when those MVPs start.
"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    event,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, INET, INTERVAL, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db.base import Base
from core.db.types import PydanticJSONB, enum_check
from core.domain.enums import (
    ApplicationStatus,
    AtsType,
    Eligibility,
    EmploymentType,
    ExtractionStatus,
    FactKind,
    JobStatus,
    LlmCallStatus,
    MatchFeedback,
    MatchTier,
    ParseStatus,
    Seniority,
    TriState,
    UnknownPolicy,
    WorkplaceType,
)
from core.domain.schemas.facts import validate_fact_data
from core.domain.schemas.jobs import (
    Compensation,
    EducationRequirement,
    FieldConfidence,
    FieldEvidence,
    GraduationWindow,
    JobLocation,
    SkillRequirement,
)
from core.domain.schemas.matching import (
    ConstraintOutcome,
    DimensionScores,
    WorkAuthorizationEntry,
)
from core.domain.schemas.preferences import HardConstraint, ScoringWeights, SoftPreferences

EMBEDDING_DIM = 384  # matches the sentence-embedding model chosen in Phase 3


# --- column helpers ------------------------------------------------------------------
def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )


def created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def updated_at() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def user_fk(*, nullable: bool = False) -> Mapped[Any]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=nullable
    )


# =====================================================================================
# USERS & PROFILE
# =====================================================================================
class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    auth_provider_id: Mapped[str] = mapped_column(Text, unique=True)  # Supabase user id (sub)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    display_name: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    # Soft delete: set this, and a purge job hard-deletes the user (and, through ON DELETE
    # CASCADE, everything they own) after a grace period.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped["CandidateProfile | None"] = relationship(back_populates="user")


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    headline: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    years_experience: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    graduation_date: Mapped[date | None] = mapped_column(Date)
    highest_degree: Mapped[str | None] = mapped_column(Text)
    work_authorization: Mapped[list[WorkAuthorizationEntry]] = mapped_column(
        PydanticJSONB(list[WorkAuthorizationEntry]), server_default=text("'[]'::jsonb")
    )
    updated_at: Mapped[datetime] = updated_at()

    user: Mapped[User] = relationship(back_populates="profile")
    facts: Mapped[list["ProfileFact"]] = relationship(
        back_populates="profile", foreign_keys="ProfileFact.profile_id"
    )

    __table_args__ = (
        CheckConstraint("years_experience >= 0", name="years_experience_non_negative"),
    )


class ProfileFact(Base):
    """One atomic, verifiable claim about the candidate (ADR-06).

    `data`'s shape depends on `kind`, so it can't use a single PydanticJSONB type.
    It's validated by _validate_fact_data (bottom of this file) before every write instead.
    """

    __tablename__ = "profile_facts"

    id: Mapped[uuid.UUID] = uuid_pk()
    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    kind: Mapped[FactKind] = mapped_column(Text)
    parent_fact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profile_facts.id", ondelete="CASCADE")
    )
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source: Mapped[str | None] = mapped_column(Text)  # 'resume_upload:<doc_id>' | 'manual'
    user_verified: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    profile: Mapped[CandidateProfile] = relationship(
        back_populates="facts", foreign_keys=[profile_id]
    )
    parent: Mapped["ProfileFact | None"] = relationship(remote_side=[id])

    __table_args__ = (
        enum_check("kind", FactKind),
        CheckConstraint("parent_fact_id IS NULL OR parent_fact_id <> id", name="not_own_parent"),
        Index("ix_profile_facts_profile_id_kind", "profile_id", "kind"),
        Index("ix_profile_facts_parent_fact_id", "parent_fact_id"),
        Index(
            "ix_profile_facts_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class ResumeDocument(Base):
    __tablename__ = "resume_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    storage_key: Mapped[str] = mapped_column(Text)  # object-storage path, never a local path
    filename: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(Text)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parse_status: Mapped[ParseStatus] = mapped_column(
        Text, server_default=ParseStatus.PENDING.value
    )
    is_master: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        enum_check("parse_status", ParseStatus),
        UniqueConstraint("user_id", "sha256"),  # the same file uploaded twice is one document
        # At most one master resume per user (a partial unique index).
        Index(
            "uq_resume_documents_one_master_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_master"),
        ),
    )


# =====================================================================================
# PREFERENCES & CONSTRAINTS
# =====================================================================================
class PreferenceSet(Base):
    __tablename__ = "preference_sets"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(Text, server_default="default")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    hard_constraints: Mapped[list[HardConstraint]] = mapped_column(
        PydanticJSONB(list[HardConstraint])
    )
    soft_preferences: Mapped[SoftPreferences] = mapped_column(PydanticJSONB(SoftPreferences))
    scoring_weights: Mapped[ScoringWeights] = mapped_column(PydanticJSONB(ScoringWeights))
    unknown_policy: Mapped[UnknownPolicy] = mapped_column(
        Text, server_default=UnknownPolicy.LENIENT.value
    )
    # Bumped on every edit. job_matches records the version it was scored against, so
    # stale matches can be found and re-scored.
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (
        enum_check("unknown_policy", UnknownPolicy),
        UniqueConstraint("user_id", "name"),
        Index(
            "uq_preference_sets_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )


# =====================================================================================
# COMPANIES & JOBS (global, shared across users)
# =====================================================================================
class Company(Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(Text)
    normalized_name: Mapped[str] = mapped_column(Text)
    domain: Mapped[str | None] = mapped_column(CITEXT, unique=True)
    ats_type: Mapped[AtsType | None] = mapped_column(Text)
    ats_board_token: Mapped[str | None] = mapped_column(Text)  # e.g. greenhouse 'anthropic'
    careers_url: Mapped[str | None] = mapped_column(Text)
    logo_url: Mapped[str | None] = mapped_column(Text)
    size_bucket: Mapped[str | None] = mapped_column(Text)  # '1-10', '11-50', ... '10000+'
    funding_stage: Mapped[str | None] = mapped_column(Text)
    industries: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'::text[]"))
    hq_location: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (
        enum_check("ats_type", AtsType, nullable=True),
        UniqueConstraint("ats_type", "ats_board_token"),
        Index("ix_companies_normalized_name", "normalized_name"),
    )


class JobSource(Base):
    """One place jobs are fetched from, e.g. one company's Greenhouse board."""

    __tablename__ = "job_sources"

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[AtsType] = mapped_column(Text)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE")
    )
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    crawl_interval: Mapped[timedelta] = mapped_column(
        INTERVAL, server_default=text("interval '6 hours'")
    )
    last_crawled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        enum_check("kind", AtsType),
        UniqueConstraint("kind", "company_id"),
        Index("ix_job_sources_company_id", "company_id"),
    )


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = uuid_pk()
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE")
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job_sources.id", ondelete="CASCADE")
    )
    external_id: Mapped[str] = mapped_column(Text)  # the ATS's own job id
    url: Mapped[str] = mapped_column(Text)
    apply_url: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    normalized_title: Mapped[str | None] = mapped_column(Text)
    raw_description_html: Mapped[str | None] = mapped_column(Text)
    description_text: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(Text)  # sha256 → change detection
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[JobStatus] = mapped_column(Text, server_default=JobStatus.ACTIVE.value)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dedup_cluster_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        Text, server_default=ExtractionStatus.PENDING.value
    )
    extraction_version: Mapped[str | None] = mapped_column(Text)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))

    extraction: Mapped["JobExtraction | None"] = relationship(back_populates="job")

    __table_args__ = (
        enum_check("status", JobStatus),
        enum_check("extraction_status", ExtractionStatus),
        UniqueConstraint("source_id", "external_id"),
        Index("ix_jobs_status_last_seen_at", "status", "last_seen_at"),
        Index("ix_jobs_company_id", "company_id"),
        Index("ix_jobs_dedup_cluster_id", "dedup_cluster_id"),
        Index(
            "ix_jobs_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index(
            "ix_jobs_normalized_title_trgm",
            "normalized_title",
            postgresql_using="gin",
            postgresql_ops={"normalized_title": "gin_trgm_ops"},
        ),
    )


class JobExtraction(Base):
    """LLM-extracted structured facts about a job: one current row per job."""

    __tablename__ = "job_extractions"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    extractor_version: Mapped[str] = mapped_column(Text)
    employment_type: Mapped[EmploymentType | None] = mapped_column(Text)
    seniority: Mapped[Seniority | None] = mapped_column(Text)
    duration_months: Mapped[int | None] = mapped_column(Integer)
    locations: Mapped[list[JobLocation]] = mapped_column(
        PydanticJSONB(list[JobLocation]), server_default=text("'[]'::jsonb")
    )
    workplace_type: Mapped[WorkplaceType] = mapped_column(
        Text, server_default=WorkplaceType.UNKNOWN.value
    )
    remote_regions: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]")
    )
    comp: Mapped[Compensation | None] = mapped_column(PydanticJSONB(Compensation))
    visa_sponsorship: Mapped[TriState] = mapped_column(Text, server_default=TriState.UNKNOWN.value)
    required_skills: Mapped[list[SkillRequirement]] = mapped_column(
        PydanticJSONB(list[SkillRequirement]), server_default=text("'[]'::jsonb")
    )
    preferred_skills: Mapped[list[SkillRequirement]] = mapped_column(
        PydanticJSONB(list[SkillRequirement]), server_default=text("'[]'::jsonb")
    )
    min_years_experience: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    education_requirements: Mapped[list[EducationRequirement]] = mapped_column(
        PydanticJSONB(list[EducationRequirement]), server_default=text("'[]'::jsonb")
    )
    graduation_window: Mapped[GraduationWindow | None] = mapped_column(
        PydanticJSONB(GraduationWindow)
    )
    industry_tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]")
    )
    # Return offer / PPO. Only "yes" or "no" when the posting says so; never inferred.
    ppo_or_conversion: Mapped[TriState] = mapped_column(Text, server_default=TriState.UNKNOWN.value)
    field_confidence: Mapped[FieldConfidence] = mapped_column(
        PydanticJSONB(FieldConfidence), server_default=text("'{}'::jsonb")
    )
    evidence: Mapped[FieldEvidence] = mapped_column(
        PydanticJSONB(FieldEvidence), server_default=text("'{}'::jsonb")
    )
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    job: Mapped[Job] = relationship(back_populates="extraction")

    __table_args__ = (
        enum_check("employment_type", EmploymentType, nullable=True),
        enum_check("seniority", Seniority, nullable=True),
        enum_check("workplace_type", WorkplaceType),
        enum_check("visa_sponsorship", TriState),
        enum_check("ppo_or_conversion", TriState),
        CheckConstraint("duration_months > 0", name="duration_months_positive"),
        CheckConstraint("min_years_experience >= 0", name="min_years_non_negative"),
    )


# =====================================================================================
# MATCHING (per user x job)
# =====================================================================================
class JobMatch(Base):
    __tablename__ = "job_matches"

    user_id: Mapped[uuid.UUID] = user_fk()
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE")
    )
    preference_set_version: Mapped[int] = mapped_column(Integer)
    eligibility: Mapped[Eligibility] = mapped_column(Text)
    failed_constraints: Mapped[list[ConstraintOutcome]] = mapped_column(
        PydanticJSONB(list[ConstraintOutcome]), server_default=text("'[]'::jsonb")
    )
    unknown_constraints: Mapped[list[ConstraintOutcome]] = mapped_column(
        PydanticJSONB(list[ConstraintOutcome]), server_default=text("'[]'::jsonb")
    )
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    tier: Mapped[MatchTier] = mapped_column(Text)
    dimension_scores: Mapped[DimensionScores] = mapped_column(
        PydanticJSONB(DimensionScores), server_default=text("'{}'::jsonb")
    )
    positives: Mapped[list[str]] = mapped_column(
        PydanticJSONB(list[str]), server_default=text("'[]'::jsonb")
    )
    gaps: Mapped[list[str]] = mapped_column(
        PydanticJSONB(list[str]), server_default=text("'[]'::jsonb")
    )
    concerns: Mapped[list[str]] = mapped_column(
        PydanticJSONB(list[str]), server_default=text("'[]'::jsonb")
    )
    explanation: Mapped[str | None] = mapped_column(Text)  # LLM narrative, top-N only
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    user_feedback: Mapped[MatchFeedback | None] = mapped_column(Text)

    __table_args__ = (
        PrimaryKeyConstraint("user_id", "job_id"),
        enum_check("eligibility", Eligibility),
        enum_check("tier", MatchTier),
        enum_check("user_feedback", MatchFeedback, nullable=True),
        CheckConstraint("total_score BETWEEN 0 AND 100", name="total_score_range"),
        # A failed hard constraint always means the "ineligible" tier, and vice versa.
        CheckConstraint(
            "(eligibility = 'fail') = (tier = 'ineligible')", name="tier_matches_eligibility"
        ),
        # The main Discover query: "my best matches, best first".
        Index(
            "ix_job_matches_user_tier_score",
            "user_id",
            "tier",
            text("total_score DESC"),
        ),
        Index("ix_job_matches_job_id", "job_id"),
    )


# =====================================================================================
# TRACKER
# =====================================================================================
class Application(Base):
    __tablename__ = "applications"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = user_fk()
    # NULL job_id = a job added by hand that HireMeMaybe didn't ingest.
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="SET NULL")
    )
    manual_company: Mapped[str | None] = mapped_column(Text)
    manual_title: Mapped[str | None] = mapped_column(Text)
    manual_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ApplicationStatus] = mapped_column(Text)
    date_applied: Mapped[date | None] = mapped_column(Date)
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resume_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # MVP 3
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # MVP 2
    outcome: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))  # Kanban order
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    events: Mapped[list["ApplicationEvent"]] = relationship(
        back_populates="application", order_by="ApplicationEvent.id"
    )

    __table_args__ = (
        enum_check("status", ApplicationStatus),
        # Either it's linked to an ingested job, or it has at least a manual title.
        CheckConstraint(
            "job_id IS NOT NULL OR manual_title IS NOT NULL", name="job_or_manual_title"
        ),
        UniqueConstraint("user_id", "job_id"),
        Index("ix_applications_user_status", "user_id", "status"),
        Index("ix_applications_user_follow_up_at", "user_id", "follow_up_at"),
        # Deleting a job sets applications.job_id to NULL; this makes finding them fast.
        Index("ix_applications_job_id", "job_id"),
    )


class ApplicationEvent(Base):
    """Full history of an application. Append-only: a trigger blocks UPDATE."""

    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("applications.id", ondelete="CASCADE")
    )
    actor: Mapped[str] = mapped_column(Text)  # 'user' | 'system' | 'agent:<name>'
    type: Mapped[str] = mapped_column(Text)  # 'created' | 'status_changed' | 'note_added' ...
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = created_at()

    application: Mapped[Application] = relationship(back_populates="events")

    __table_args__ = (
        CheckConstraint("actor IN ('user', 'system') OR actor LIKE 'agent:%'", name="actor_valid"),
        Index("ix_application_events_application_id", "application_id", "id"),
    )


# =====================================================================================
# PLATFORM
# =====================================================================================
class AuditLog(Base):
    """Every security-relevant or external action. Append-only: triggers block
    UPDATE and DELETE. No foreign keys, so entries outlive the rows they describe."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (Index("ix_audit_log_user_id_created_at", "user_id", "created_at"),)


class LlmCall(Base):
    """One row per LLM request, for cost and quality tracking (ADR-09)."""

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task: Mapped[str] = mapped_column(Text)  # 'extract_job', 'explain_match' ...
    prompt_version: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    cache_read_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), server_default=text("0"))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[LlmCallStatus] = mapped_column(Text)
    job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        enum_check("status", LlmCallStatus),
        Index("ix_llm_calls_task_created_at", "task", "created_at"),
    )


# --- write-time validation for profile_facts.data -------------------------------------
@event.listens_for(ProfileFact, "before_insert")
@event.listens_for(ProfileFact, "before_update")
def _validate_fact_data(_mapper: Any, _connection: Any, fact: ProfileFact) -> None:
    """Check `data` against the schema for `kind` right before it's written (ADR-06)."""
    fact.data = validate_fact_data(fact.kind, fact.data)
