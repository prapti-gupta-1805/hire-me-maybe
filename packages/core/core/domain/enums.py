"""Every fixed set of values the database stores as text.

Each enum is mirrored in Postgres as a CHECK constraint (see core.db.types.enum_check),
so a typo can't sneak into the database even from raw SQL.
"""

from enum import StrEnum


# --- profile ------------------------------------------------------------------
class FactKind(StrEnum):
    EXPERIENCE = "experience"
    EDUCATION = "education"
    PROJECT = "project"
    SKILL = "skill"
    CERTIFICATION = "certification"
    ACHIEVEMENT = "achievement"
    PUBLICATION = "publication"
    LINK = "link"


class ParseStatus(StrEnum):
    PENDING = "pending"
    PARSING = "parsing"
    PARSED = "parsed"
    FAILED = "failed"


class WorkAuthStatus(StrEnum):
    CITIZEN = "citizen"
    PERMANENT_RESIDENT = "permanent_resident"
    AUTHORIZED = "authorized"  # e.g. holds a work visa that doesn't need a new sponsor
    NEEDS_SPONSORSHIP = "needs_sponsorship"


# --- preferences --------------------------------------------------------------
class UnknownPolicy(StrEnum):
    """What to do when a job doesn't state a fact a hard constraint needs (ADR-05)."""

    STRICT = "strict"  # missing data counts as a failure
    LENIENT = "lenient"  # missing data passes, but is flagged


class OnUnknown(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    FLAG = "flag"


# --- companies & jobs ---------------------------------------------------------
class AtsType(StrEnum):
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ASHBY = "ashby"
    WORKABLE = "workable"
    SMARTRECRUITERS = "smartrecruiters"
    RECRUITEE = "recruitee"


class JobStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CLOSED = "closed"
    UNKNOWN = "unknown"


class ExtractionStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class EmploymentType(StrEnum):
    INTERNSHIP = "internship"
    FULL_TIME = "full_time"
    CONTRACT = "contract"
    PART_TIME = "part_time"


class Seniority(StrEnum):
    INTERN = "intern"
    NEW_GRAD = "new_grad"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"


class WorkplaceType(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class TriState(StrEnum):
    """yes / no / unknown: for facts a job posting may simply not mention."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class CompPeriod(StrEnum):
    HOUR = "hour"
    MONTH = "month"
    YEAR = "year"
    TOTAL = "total"  # one-off stipend for a fixed-length internship


# --- matching -----------------------------------------------------------------
class Eligibility(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class MatchTier(StrEnum):
    EXCELLENT = "excellent"
    STRONG = "strong"
    POTENTIAL = "potential"
    LOW = "low"
    INELIGIBLE = "ineligible"


class MatchFeedback(StrEnum):
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"
    HIDDEN = "hidden"


# --- tracker ------------------------------------------------------------------
class ApplicationStatus(StrEnum):
    """Allowed transitions between these live in core.domain.tracker (Phase 8)."""

    DISCOVERED = "discovered"
    SHORTLISTED = "shortlisted"
    RESEARCHING = "researching"
    PREPARED = "prepared"
    AWAITING_APPROVAL = "awaiting_approval"
    APPLIED = "applied"
    RECRUITER_CONTACTED = "recruiter_contacted"
    FOLLOW_UP_DUE = "follow_up_due"
    ASSESSMENT = "assessment"
    INTERVIEW_SCHEDULED = "interview_scheduled"
    OFFER_RECEIVED = "offer_received"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


# --- platform -----------------------------------------------------------------
class LlmCallStatus(StrEnum):
    OK = "ok"
    ERROR = "error"
    FALLBACK = "fallback"  # primary provider failed, secondary answered
