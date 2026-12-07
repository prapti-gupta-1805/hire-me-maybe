"""Fill a dev database with demo data: `just seed` (or `python -m core.dev.seed`).

Safe to run repeatedly:
- companies and job sources are upserted (inserted, or updated if they already exist);
- the demo user is deleted and rebuilt, which removes their profile, facts and
  preferences through ON DELETE CASCADE.

The demo candidate is fictional. The companies are real, and every board token was
checked against the ATS's public job-board API when this file was written.
"""

import asyncio
from datetime import date
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import CandidateProfile, Company, JobSource, PreferenceSet, ProfileFact, User
from core.db.session import get_engine, get_sessionmaker
from core.domain.enums import AtsType, FactKind, UnknownPolicy, WorkAuthStatus
from core.domain.schemas.matching import WorkAuthorizationEntry
from core.domain.schemas.preferences import ScoringWeights, SoftPreferences

DEMO_AUTH_ID = "dev|demo-user"

BOARD_URL = {
    AtsType.GREENHOUSE: "https://job-boards.greenhouse.io/{token}",
    AtsType.LEVER: "https://jobs.lever.co/{token}",
    AtsType.ASHBY: "https://jobs.ashbyhq.com/{token}",
}

# (name, domain, ats, board token, industries)
COMPANIES: list[tuple[str, str, AtsType, str, list[str]]] = [
    ("Anthropic", "anthropic.com", AtsType.GREENHOUSE, "anthropic", ["ai"]),
    ("Stripe", "stripe.com", AtsType.GREENHOUSE, "stripe", ["fintech", "payments"]),
    ("Airbnb", "airbnb.com", AtsType.GREENHOUSE, "airbnb", ["travel", "consumer"]),
    ("Figma", "figma.com", AtsType.GREENHOUSE, "figma", ["design_tools", "saas"]),
    ("Discord", "discord.com", AtsType.GREENHOUSE, "discord", ["consumer", "social"]),
    ("Databricks", "databricks.com", AtsType.GREENHOUSE, "databricks", ["data", "ai"]),
    ("Cloudflare", "cloudflare.com", AtsType.GREENHOUSE, "cloudflare", ["infrastructure"]),
    ("Robinhood", "robinhood.com", AtsType.GREENHOUSE, "robinhood", ["fintech"]),
    ("Dropbox", "dropbox.com", AtsType.GREENHOUSE, "dropbox", ["productivity", "saas"]),
    ("Duolingo", "duolingo.com", AtsType.GREENHOUSE, "duolingo", ["edtech", "consumer"]),
    ("Reddit", "reddit.com", AtsType.GREENHOUSE, "reddit", ["social", "consumer"]),
    ("Vercel", "vercel.com", AtsType.GREENHOUSE, "vercel", ["developer_tools"]),
    ("Palantir", "palantir.com", AtsType.LEVER, "palantir", ["data", "defense"]),
    ("Spotify", "spotify.com", AtsType.LEVER, "spotify", ["media", "consumer"]),
    ("Zoox", "zoox.com", AtsType.LEVER, "zoox", ["autonomous_vehicles"]),
    ("OpenAI", "openai.com", AtsType.ASHBY, "openai", ["ai"]),
    ("Ramp", "ramp.com", AtsType.ASHBY, "ramp", ["fintech"]),
    ("Linear", "linear.app", AtsType.ASHBY, "linear", ["developer_tools", "productivity"]),
    ("Notion", "notion.so", AtsType.ASHBY, "notion", ["productivity", "saas"]),
    ("Supabase", "supabase.com", AtsType.ASHBY, "supabase", ["developer_tools", "data"]),
]


async def seed_companies(db: AsyncSession) -> int:
    for name, domain, ats, token, industries in COMPANIES:
        values: dict[str, Any] = {
            "name": name,
            "normalized_name": name.lower(),
            "domain": domain,
            "ats_type": ats,
            "ats_board_token": token,
            "careers_url": BOARD_URL[ats].format(token=token),
            "industries": industries,
        }
        stmt = insert(Company).values(**values)
        company_id = await db.scalar(
            stmt.on_conflict_do_update(
                constraint="uq_companies_ats_type_ats_board_token",
                set_={
                    k: stmt.excluded[k] for k in values if k not in ("ats_type", "ats_board_token")
                },
            ).returning(Company.id)
        )
        await db.execute(
            insert(JobSource)
            .values(kind=ats, company_id=company_id, config={"board_token": token})
            .on_conflict_do_nothing(constraint="uq_job_sources_kind_company_id")
        )
    return len(COMPANIES)


# --- the demo candidate's facts -------------------------------------------------------
# (kind, data, children): children are bullets (achievement facts) under that fact.
Fact = tuple[FactKind, dict[str, Any], list[dict[str, Any]]]

DEMO_FACTS: list[Fact] = [
    (FactKind.EDUCATION, {
        "institution": "Demo Institute of Technology", "degree": "B.Tech",
        "field_of_study": "Computer Science and Engineering",
        "start_date": "2022-08-01", "end_date": "2026-05-31", "gpa": 8.7, "gpa_scale": 10,
        "honors": ["Dean's List (4 semesters)"],
    }, []),
    (FactKind.EXPERIENCE, {
        "company": "Example Analytics", "title": "Machine Learning Intern",
        "location": "Bengaluru, India", "employment_type": "internship",
        "start_date": "2025-05-15", "end_date": "2025-08-15",
    }, [
        {"text": "Built a retrieval pipeline over 2M support tickets with FastAPI and pgvector, "
                 "cutting median answer lookup time from 40s to 3s.", "metrics": ["2M", "40s", "3s"]},
        {"text": "Fine-tuned a 384-dim sentence-embedding model on in-domain pairs, raising "
                 "recall@10 from 0.61 to 0.78.", "metrics": ["0.61", "0.78"]},
        {"text": "Wrote the evaluation harness the team now runs in CI on every model change."},
    ]),
    (FactKind.EXPERIENCE, {
        "company": "Campus Open Source Club", "title": "Backend Lead (volunteer)",
        "start_date": "2023-09-01", "is_current": True,
    }, [
        {"text": "Lead a team of 6 maintaining the club's event platform (Django, Postgres, Redis).",
         "metrics": ["6"]},
        {"text": "Moved deploys to Docker Compose and GitHub Actions; releases went from monthly "
                 "to weekly."},
        {"text": "Mentored 15 first-year students through their first open-source pull requests.",
         "metrics": ["15"]},
    ]),
    (FactKind.PROJECT, {
        "name": "PaperTrail", "url": "https://demo.example.com/papertrail",
        "description": "Semantic search over arXiv abstracts with citations graph browsing.",
        "technologies": ["Python", "FastAPI", "PostgreSQL", "pgvector", "Next.js"],
        "start_date": "2024-12-01", "end_date": "2025-03-01",
    }, [
        {"text": "Indexed 400k abstracts; p95 search latency under 120ms on a single VM.",
         "metrics": ["400k", "120ms"]},
        {"text": "Reached 1,200 monthly users after a post on a university forum.",
         "metrics": ["1,200"]},
    ]),
    (FactKind.PROJECT, {
        "name": "TinyGrad Notes", "url": "https://demo.example.com/tinygrad-notes",
        "description": "A from-scratch autograd engine with a written walkthrough of each part.",
        "technologies": ["Python", "NumPy"],
        "start_date": "2024-06-01", "end_date": "2024-08-01",
    }, [
        {"text": "Implemented reverse-mode autodiff and trained an MLP to 97% on MNIST with it.",
         "metrics": ["97%"]},
        {"text": "Walkthrough has been used in two student reading groups."},
    ]),
    (FactKind.PROJECT, {
        "name": "Queue Doctor", "url": "https://demo.example.com/queue-doctor",
        "description": "A dashboard that spots stuck and retrying Celery tasks.",
        "technologies": ["Python", "Celery", "Redis", "React"],
        "start_date": "2025-09-01", "end_date": "2025-11-01",
    }, [
        {"text": "Detects stuck tasks from Redis broker state without touching worker code."},
        {"text": "Adopted by the campus club's platform to debug failed email jobs."},
    ]),
    *[
        (FactKind.SKILL, {"name": name, "category": cat}, [])
        for name, cat in [
            ("Python", "language"), ("TypeScript", "language"), ("SQL", "language"),
            ("C++", "language"), ("FastAPI", "framework"), ("PyTorch", "framework"),
            ("React", "framework"), ("PostgreSQL", "platform"), ("Redis", "platform"),
            ("Docker", "tool"), ("Git", "tool"), ("Information retrieval", "domain"),
        ]
    ],
    (FactKind.CERTIFICATION, {
        "name": "Demo Cloud Practitioner", "issuer": "Example Cloud Academy",
        "issued_on": "2024-11-10",
    }, []),
    (FactKind.PUBLICATION, {
        "title": "Cheap Hard Negatives for Small Retrieval Models", "venue": "Demo Student Workshop",
        "year": 2025, "authors": ["D. Candidate", "A. Advisor"],
    }, []),
    (FactKind.LINK, {"label": "portfolio", "url": "https://demo.example.com"}, []),
    (FactKind.LINK, {"label": "github", "url": "https://demo.example.com/code"}, []),
]  # fmt: skip


async def seed_demo_user(db: AsyncSession) -> tuple[User, int]:
    await db.execute(delete(User).where(User.auth_provider_id == DEMO_AUTH_ID))

    user = User(auth_provider_id=DEMO_AUTH_ID, email="demo@example.com", display_name="Demo")
    db.add(user)
    await db.flush()

    profile = CandidateProfile(
        user_id=user.id,
        headline="Final-year CS student building search and ML systems",
        summary="Backend + applied ML. Looking for ML / backend internships and new-grad roles.",
        graduation_date=date(2026, 5, 31),
        highest_degree="B.Tech",
        work_authorization=[
            WorkAuthorizationEntry(country="IN", status=WorkAuthStatus.CITIZEN),
            WorkAuthorizationEntry(country="US", status=WorkAuthStatus.NEEDS_SPONSORSHIP),
        ],
    )
    db.add(profile)
    await db.flush()

    count = 0
    for kind, data, children in DEMO_FACTS:
        fact = ProfileFact(
            profile_id=profile.id, kind=kind, data=data, source="manual", user_verified=True
        )
        db.add(fact)
        await db.flush()  # gives fact an id for its children
        count += 1
        for child in children:
            db.add(
                ProfileFact(
                    profile_id=profile.id,
                    kind=FactKind.ACHIEVEMENT,
                    parent_fact_id=fact.id,
                    data=child,
                    source="manual",
                    user_verified=True,
                )
            )
            count += 1

    palantir_id = await db.scalar(select(Company.id).where(Company.ats_board_token == "palantir"))
    db.add(
        PreferenceSet(
            user_id=user.id,
            name="default",
            is_active=True,
            unknown_policy=UnknownPolicy.LENIENT,
            hard_constraints=[
                {"id": "c1", "type": "exclude_industry", "values": ["gambling", "defense"]},
                {"id": "c2", "type": "require_paid", "on_unknown": "fail"},
                {
                    "id": "c5",
                    "type": "location_allowed",
                    "countries": ["IN", "US"],
                    "allow_remote": True,
                    "remote_must_include_country": "IN",
                },
                {"id": "c6", "type": "work_authorization", "needs_sponsorship_in": ["US"]},
                {"id": "c7", "type": "employment_type_in", "values": ["internship", "full_time"]},
                {"id": "c8", "type": "exclude_companies", "company_ids": [str(palantir_id)]},
                {"id": "c9", "type": "exclude_title_keywords", "values": ["sales", "recruiter"]},
                {"id": "c10", "type": "max_years_required", "value": 2},
            ],
            soft_preferences=SoftPreferences(
                preferred_titles=["Machine Learning Engineer", "Backend Engineer", "ML Intern"],
                preferred_industries=["ai", "developer_tools", "data"],
                preferred_cities=["Bengaluru", "San Francisco"],
                preferred_countries=["IN", "US"],
                remote_preference="prefer",
            ),
            scoring_weights=ScoringWeights(),
        )
    )
    await db.flush()
    return user, count


async def main() -> None:
    async with get_sessionmaker()() as db, db.begin():  # one transaction: all or nothing
        n_companies = await seed_companies(db)
        user, n_facts = await seed_demo_user(db)
    await get_engine().dispose()
    print(f"seeded {n_companies} companies, demo user {user.email} with {n_facts} facts")


if __name__ == "__main__":
    asyncio.run(main())
