# HireMeMaybe: Technical Build Plan

> The product spec covers the *what*. This document covers the *how*: the order to build things in, the decisions behind each step, and how to know a step is finished.
>
> **Build order:** Foundations → Data model → Profile → Job ingestion → Eligibility → Matching → Discover UI → Tracker (**MVP 1**) → Company research (**MVP 2**) → Application materials (**MVP 3**) → Outreach and approved execution (**MVP 4**) → Monitoring and analytics (**MVP 5**).

---

## Table of Contents

0. [Guiding Technical Decisions](#0-guiding-technical-decisions)
1. [Repository Layout](#1-repository-layout)
2. [Phase 0: Foundations & Tooling](#phase-0-foundations--tooling)
3. [Phase 1: Data Model](#phase-1-data-model)
4. [Phase 2: Auth & User Profile](#phase-2-auth--user-profile)
5. [Phase 3: Resume Parsing → Candidate Fact Store](#phase-3-resume-parsing--candidate-fact-store)
6. [Phase 4: Job Source Connectors & Ingestion Pipeline](#phase-4-job-source-connectors--ingestion-pipeline)
7. [Phase 5: Eligibility Engine (Hard Constraints)](#phase-5-eligibility-engine-hard-constraints)
8. [Phase 6: Matching & Ranking Engine](#phase-6-matching--ranking-engine)
9. [Phase 7: Discover & Dashboard UI](#phase-7-discover--dashboard-ui)
10. [Phase 8: Application Tracker (CRM)](#phase-8-application-tracker-crm)
11. [MVP 1 Release Checklist](#mvp-1-release-checklist)
12. [Phase 9: Company Intelligence Agent (MVP 2)](#phase-9-company-intelligence-agent-mvp-2)
13. [Phase 10: Application Intelligence (MVP 3)](#phase-10-application-intelligence-mvp-3)
14. [Phase 11: Outreach & Approved Execution (MVP 4)](#phase-11-outreach--approved-execution-mvp-4)
15. [Phase 12: Advanced Intelligence (MVP 5)](#phase-12-advanced-intelligence-mvp-5)
16. [Cross-Cutting: LLM Gateway, Evals, Observability](#cross-cutting-llm-gateway-evals-observability)
17. [Cross-Cutting: Security & Privacy](#cross-cutting-security--privacy)
18. [Cross-Cutting: Testing Strategy](#cross-cutting-testing-strategy)
19. [Deployment (AWS)](#deployment-aws)
20. [Timeline Estimate](#timeline-estimate)
21. [Risks & Open Questions](#risks--open-questions)

---

## 0. Guiding Technical Decisions

These decisions affect every later phase. Each is a short architecture decision record (ADR); copy them into `docs/adr/` once the repo exists.

| # | Decision | Why |
|---|---|---|
| ADR-01 | **Monorepo** with `apps/web` (Next.js), `apps/api` (FastAPI), `apps/worker` (Celery), and `packages/` for shared code. | One PR can change the API and UI together. A single CI pipeline. |
| ADR-02 | **Postgres is the single source of truth.** It holds relational data, `pgvector` embeddings, the job queue's results, the audit log and the LangGraph checkpoints. Redis is only a broker and cache. | Fewer moving parts. One backup strategy. |
| ADR-03 | **Jobs are global; matches are per user.** Job ingestion and LLM extraction run **once per job**, not once per user. Scoring runs per `(user, job)` pair and is mostly deterministic. | This keeps LLM cost proportional to the number of jobs rather than jobs × users. |
| ADR-04 | **Hard constraints run in deterministic code.** The LLM only *extracts* structured fields from job descriptions. It never decides eligibility. | Spec requirement. Makes eligibility testable and auditable. |
| ADR-05 | **Eligibility is tri-state: `PASS` / `FAIL` / `UNKNOWN`.** It is never boolean. | Job descriptions often omit pay, visa or variable-pay details. A missing field must not become an assumed pass, so users choose how `UNKNOWN` is handled. |
| ADR-06 | **The candidate profile is stored as atomic, ID'd facts** (the "fact store"). Every generated resume bullet, cover letter claim or email claim must cite fact IDs. | This makes "never invent experience" enforceable and makes every claim traceable. |
| ADR-07 | **Use only official and public APIs for job sources.** MVP 1 uses public ATS job-board APIs (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee). There is no LinkedIn, Wellfound or YC WaaS scraping. | Legal and ToS safety. These APIs are also more reliable than scraping. |
| ADR-08 | **External actions go through an approval queue.** Sending email, submitting an application and any message all become an `action` row in `pending_approval` state. Nothing leaves the system without a user click. Every action is written to an append-only audit log. | Spec requirement. Makes actions reversible where possible and auditable. |
| ADR-09 | **All LLM calls go through one internal gateway** (`packages/llm`) with typed Pydantic I/O, prompt versioning, cost logging and provider fallback (Claude primary, Gemini secondary). | Providers can be swapped, and spend and quality are measurable per prompt version. |
| ADR-10 | **Workflows are deterministic first and agentic only where needed.** MVP 1 is plain Celery task chains. LangGraph is introduced in MVP 2 for the research agent (open-ended browsing) and in MVP 4 for approval interrupts. | Agents are more expensive and harder to test. Use them only where the task really is open-ended. |
| ADR-11 | **Browser-based application filling happens in the user's own browser** through a Chrome extension (MVP 4). It does not run in server-side headless Playwright. Playwright is used for E2E tests and for rendering pages that need JavaScript. | This avoids anti-bot evasion, keeps the user in control and keeps the user's own session. It also satisfies "must not bypass anti-bot mechanisms". |
| ADR-12 | **OpenAPI is the contract.** FastAPI generates the OpenAPI spec and the frontend generates a typed client from it with `openapi-typescript`. | One source of truth for API types. |

---

## 1. Repository Layout

```
hire-me-maybe/
├── apps/
│   ├── web/                      # Next.js 15 (App Router) + TS + Tailwind + shadcn/ui
│   │   ├── app/
│   │   │   ├── (auth)/           # sign-in, sign-up
│   │   │   ├── dashboard/
│   │   │   ├── discover/
│   │   │   ├── jobs/[jobId]/
│   │   │   ├── profile/
│   │   │   ├── companies/[companyId]/
│   │   │   ├── studio/[jobId]/   # MVP 3
│   │   │   ├── tracker/
│   │   │   └── settings/
│   │   ├── components/
│   │   ├── lib/api/              # generated OpenAPI client + TanStack Query hooks
│   │   └── e2e/                  # Playwright tests
│   ├── api/                      # FastAPI
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── config.py         # pydantic-settings
│   │   │   ├── deps.py           # db session, current_user
│   │   │   ├── routers/          # profile, jobs, matches, tracker, companies, studio, actions
│   │   │   ├── services/         # business logic (no FastAPI imports)
│   │   │   └── schemas/          # Pydantic request/response models
│   │   └── tests/
│   ├── worker/                   # Celery app + tasks
│   │   ├── worker/
│   │   │   ├── celery_app.py
│   │   │   ├── beat_schedule.py
│   │   │   └── tasks/            # ingest, extract, embed, match, research, tailor, send
│   │   └── tests/
│   └── extension/                # MVP 4: Chrome MV3 extension (autofill)
├── packages/
│   ├── core/                     # Python: SQLAlchemy models, domain types, shared by api+worker
│   │   ├── core/db/              # models.py, session.py
│   │   ├── core/domain/          # eligibility/, scoring/, dedup/, normalization/
│   │   └── migrations/           # Alembic
│   ├── connectors/               # Python: one module per job source
│   ├── llm/                      # Python: LLM gateway, prompts/, schemas/
│   └── agents/                   # Python: LangGraph graphs (MVP 2+)
├── evals/                        # golden datasets + eval runners per LLM task
├── infra/
│   ├── docker/                   # Dockerfiles
│   ├── compose/                  # docker-compose.yml (+ .override for dev)
│   └── terraform/                # AWS (Phase 19)
├── docs/
│   ├── adr/
│   └── runbooks/
├── .github/workflows/
├── pyproject.toml                # uv workspace root
├── package.json / pnpm-workspace.yaml
└── plan.md
```

**Python tooling:** `uv` (workspace), Python 3.12, `ruff` (lint and format), `pyright` (types), `pytest`, `pytest-asyncio`, `SQLAlchemy 2.0` (async), `asyncpg`, `alembic`, `pydantic v2`, `pydantic-settings`, `httpx`, `tenacity`, `structlog`.

**JS tooling:** `pnpm`, Node 22, Next.js 15, TypeScript strict mode, `@tanstack/react-query`, `react-hook-form` + `zod`, `openapi-typescript` + `openapi-fetch`, `@dnd-kit` (Kanban), `recharts` (analytics), Playwright, Vitest, ESLint, Prettier.

---

## Phase 0: Foundations & Tooling

**Goal:** `docker compose up` gives you a running (empty) web app, API, worker, Postgres with pgvector and Redis. CI is green.

### Steps

1. **Initialize the workspaces.**
   - `uv init --workspace` at the root. Add `apps/api`, `apps/worker`, `packages/core`, `packages/connectors`, `packages/llm` and `packages/agents` as workspace members.
   - `pnpm create next-app apps/web --ts --tailwind --app --eslint`, then `npx shadcn@latest init`.
2. **Write the Docker Compose file** (`infra/compose/docker-compose.yml`):
   - `postgres`: image `pgvector/pgvector:pg17`, with a volume and a healthcheck.
   - `redis`: `redis:7-alpine`.
   - `api`: uvicorn with `--reload` in dev, depends on postgres and redis.
   - `worker`: `celery -A worker.celery_app worker -Q default,ingest,llm -c 4`.
   - `beat`: `celery -A worker.celery_app beat`.
   - `web`: `pnpm dev`.
   - Optional `mailpit` to capture outbound email in dev (MVP 4).
3. **Configuration:** `apps/api/app/config.py` uses `pydantic-settings`, with a committed `.env.example` and a gitignored `.env`. Secrets are never committed. Add `gitleaks` as a pre-commit hook.
4. **API skeleton:** `GET /healthz` checks the DB and Redis. Logging uses `structlog` JSON output with a request-ID middleware. CORS is configured for the web origin.
5. **Worker skeleton:** a Celery app with three queues:
   - `ingest`: I/O bound, high concurrency.
   - `llm`: rate-limited.
   - `default`.
   - Add a `ping` task.
6. **Alembic:** `packages/core/migrations` with an async env. The first migration only runs `CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS citext;`.
7. **Pre-commit hooks:** ruff, ruff-format, pyright (CI only, because it's slow), prettier, eslint, gitleaks.
8. **CI** (`.github/workflows/ci.yml`):
   - Job `python`: `uv sync` → `ruff check` → `pyright` → `pytest`, against a Postgres service container (`pgvector/pgvector:pg17`) and a Redis service.
   - Job `web`: `pnpm i` → `lint` → `typecheck` → `vitest` → `next build`.
   - Job `contract`: export the OpenAPI spec from FastAPI, regenerate the TS client and fail if `git diff` is non-empty.
9. **Makefile / justfile:** `dev`, `test`, `migrate`, `gen-client`, `seed`, `eval`.

**Done when:** a fresh clone runs `just dev`, the browser shows the Next.js page calling `/healthz` successfully and CI passes.

---

## Phase 1: Data Model

**Goal:** the full MVP 1 schema migrated, with room reserved for MVP 2–4 tables. Design the whole schema now and migrate only what MVP 1 needs.

### 1.1 Core entities (MVP 1)

```sql
-- USERS & PROFILE ---------------------------------------------------------
users (
  id uuid pk, auth_provider_id text unique not null,  -- Supabase user id (sub)
  email citext unique not null, display_name text,
  created_at timestamptz, deleted_at timestamptz       -- soft delete → hard purge job
)

candidate_profiles (
  id uuid pk, user_id uuid fk unique,
  headline text, summary text,
  years_experience numeric(4,1),
  graduation_date date, highest_degree text,
  work_authorization jsonb,      -- [{country:"US", status:"needs_sponsorship"}, ...]
  updated_at timestamptz
)

-- The fact store (ADR-06): every atomic, verifiable claim about the candidate
profile_facts (
  id uuid pk, profile_id uuid fk,
  kind text check (kind in ('experience','education','project','skill',
                            'certification','achievement','publication','link')),
  parent_fact_id uuid null fk,   -- e.g. a bullet belongs to an experience
  data jsonb not null,           -- typed per kind (validated by Pydantic)
  source text,                   -- 'resume_upload:<doc_id>' | 'manual'
  user_verified bool default false,
  embedding vector(384),
  created_at, updated_at
)

resume_documents (
  id uuid pk, user_id fk, storage_key text, filename text, mime text,
  sha256 text, parsed_at timestamptz, parse_status text, is_master bool
)

-- PREFERENCES & CONSTRAINTS -----------------------------------------------
preference_sets (
  id uuid pk, user_id fk, name text default 'default', is_active bool,
  hard_constraints jsonb not null,  -- constraint DSL, see Phase 5
  soft_preferences jsonb not null,  -- weighted prefs, see Phase 6
  scoring_weights jsonb not null,   -- {"skills":0.25, "experience":0.20, ...}
  unknown_policy text check (unknown_policy in ('strict','lenient')) default 'lenient',
  version int not null, updated_at
)

-- COMPANIES & JOBS (global, shared across users) --------------------------
companies (
  id uuid pk, name text, normalized_name text, domain citext unique null,
  ats_type text, ats_board_token text,       -- e.g. greenhouse / 'anthropic'
  careers_url text, logo_url text,
  size_bucket text, funding_stage text, industries text[],
  hq_location text, is_active bool,
  unique (ats_type, ats_board_token)
)

job_sources (
  id uuid pk, kind text,          -- 'greenhouse' | 'lever' | 'ashby' | ...
  company_id fk null, config jsonb, crawl_interval interval,
  last_crawled_at, last_status text, consecutive_failures int
)

jobs (
  id uuid pk, company_id fk, source_id fk,
  external_id text not null,         -- ATS job id
  url text not null, apply_url text,
  title text not null, normalized_title text,
  raw_description_html text, description_text text,
  content_hash text,                 -- sha256 of normalized text → change detection
  posted_at timestamptz, first_seen_at, last_seen_at, last_verified_at,
  status text check (status in ('active','expired','closed','unknown')),
  closed_at timestamptz,
  dedup_cluster_id uuid null,        -- cross-source duplicates share a cluster
  extraction_status text, extraction_version text,
  embedding vector(384),
  unique (source_id, external_id)
)

-- LLM-extracted structured facts about a job (one current row per job)
job_extractions (
  job_id uuid pk fk,
  extractor_version text,
  employment_type text,              -- internship | full_time | contract | part_time
  seniority text,                    -- intern | new_grad | junior | mid | senior
  duration_months int null,
  locations jsonb,                   -- [{city, region, country, iso2}]
  workplace_type text,               -- remote | hybrid | onsite | unknown
  remote_regions text[],             -- "US only", "EU", "worldwide"
  comp jsonb,                        -- {currency, period, min, max, fixed_pct, has_equity,
                                     --  is_paid, source_span}
  visa_sponsorship text,             -- yes | no | unknown
  required_skills jsonb,             -- [{name, canonical, evidence_span}]
  preferred_skills jsonb,
  min_years_experience numeric null,
  education_requirements jsonb,
  graduation_window jsonb null,      -- for internships/new-grad
  industry_tags text[],
  ppo_or_conversion text,            -- yes | no | unknown (never inferred, see spec)
  field_confidence jsonb,            -- per-field 0..1
  evidence jsonb,                    -- field -> quoted span from JD
  extracted_at timestamptz
)

-- MATCHING (per user × job) -----------------------------------------------
job_matches (
  user_id fk, job_id fk, preference_set_version int,
  eligibility text check (eligibility in ('pass','fail','unknown')),
  failed_constraints jsonb,          -- [{constraint_id, reason, evidence}]
  unknown_constraints jsonb,
  total_score numeric(5,2), tier text,  -- excellent|strong|potential|low|ineligible
  dimension_scores jsonb,            -- {skills:{score, confidence, evidence:[...]}, ...}
  positives jsonb, gaps jsonb, concerns jsonb,
  explanation text null,             -- LLM narrative, only for top-N
  computed_at timestamptz,
  user_feedback text null,           -- thumbs_up | thumbs_down | hidden
  primary key (user_id, job_id)
)

-- TRACKER -----------------------------------------------------------------
applications (
  id uuid pk, user_id fk, job_id fk null,   -- null = manually-added external job
  manual_company text, manual_title text, manual_url text,
  status text not null,              -- enum, see Phase 8
  date_applied date, follow_up_at timestamptz, interview_at timestamptz,
  resume_version_id uuid null,       -- MVP 3
  contact_id uuid null,              -- MVP 2
  outcome text, notes text, position int,  -- position = Kanban order
  created_at, updated_at,
  unique (user_id, job_id)
)

application_events (               -- full history, append-only
  id bigserial pk, application_id fk, actor text,  -- user | system | agent:<name>
  type text, from_status text, to_status text, payload jsonb, created_at
)

-- PLATFORM ----------------------------------------------------------------
audit_log (id bigserial pk, user_id, actor, action, target_type, target_id,
           payload jsonb, ip inet, created_at)       -- append-only, no UPDATE grant
llm_calls (id bigserial pk, task text, prompt_version text, model text,
           input_tokens int, output_tokens int, cache_read_tokens int,
           cost_usd numeric(10,6), latency_ms int, status text,
           job_id uuid null, user_id uuid null, created_at)
```

### 1.2 Tables reserved for later MVPs (design now, migrate later)

- **MVP 2:**
  - `company_research_reports (id, company_id, job_id, version, status, brief jsonb, created_at)`
  - `research_sources (id, report_id, url, title, fetched_at, content_hash, snippet)`
  - `contacts (id, company_id, name, role, profile_url, email, email_status, source_ids uuid[], verified bool)`
- **MVP 3:**
  - `generated_artifacts (id, user_id, job_id, kind, version, content jsonb, rendered_storage_key, fact_ids uuid[], validation jsonb, status, created_at)`, where `kind` is `resume | cover_letter | answer | summary`.
- **MVP 4:**
  - `outbound_actions (id, user_id, kind, target, payload jsonb, status, approved_at, executed_at, result jsonb, idempotency_key unique)`
  - `integrations (id, user_id, provider, scopes, encrypted_tokens bytea, status)`

### 1.3 Indexes

- `jobs(status, last_seen_at)`, `jobs(company_id)` and `jobs USING hnsw (embedding vector_cosine_ops)`.
- `jobs USING gin (normalized_title gin_trgm_ops)` for fuzzy title search.
- `job_matches(user_id, tier, total_score desc)`, which is the main Discover query.
- `profile_facts USING hnsw (embedding vector_cosine_ops)`.
- `applications(user_id, status)` and `applications(user_id, follow_up_at)`.

### Steps

1. Write the SQLAlchemy models in `packages/core/core/db/models.py`. Put enums in `core/domain/enums.py` (Python `StrEnum`, mirrored as `CHECK` constraints).
2. Write one Pydantic model per `profile_facts.kind` and per `job_extractions` JSON column. JSONB is always validated on write.
3. Generate the Alembic migration, review it by hand, then apply it.
4. Write a seed script (`just seed`) that creates a demo user, a profile with about 30 facts, about 20 companies with real public ATS board tokens and a default preference set.

**Done when:** migrations run up and down cleanly in CI and the seed script populates a usable dev database.

---

## Phase 2: Auth & User Profile

**Goal:** sign up, sign in, and create and edit a profile and preferences.

### Steps

1. **Auth provider:** use Supabase Auth, hosted (email magic link + Google OAuth). The app keeps its own Postgres; Supabase is used only for identity.
   - **Web:** `@supabase/ssr` for session cookies, plus middleware that protects every route except `(auth)`.
   - **API:** verify the Supabase JWT on every request (fetch the JWKS, cache it, check `aud`, `exp` and `iss`). `deps.current_user` upserts the `users` row on first sight.
   - Keep auth behind an `AuthVerifier` interface so you can switch to Clerk or Cognito later.
2. **Profile API:**
   - `GET/PUT /me/profile`
   - `GET/POST/PATCH/DELETE /me/facts`
   - `GET/PUT /me/preferences`
   - `POST /me/preferences/preview`, which returns how many active jobs would pass the constraints. Users get instant feedback while editing constraints.
3. **Profile UI** (`/profile`), with these tabs:
   - **Overview:** headline, summary, work authorization.
   - **Experience / Education / Projects / Skills:** editable fact cards. Each card shows a verified/unverified badge and its source.
   - **Constraints:** a form builder for hard constraints. Each row is a constraint with an "exclude if unknown" toggle.
   - **Preferences:** soft preferences, plus scoring-weight sliders that are forced to sum to 100%.
4. **Onboarding flow:** a 4-step wizard: upload resume → review parsed facts → set constraints → set preferences. Then trigger the first match run.
5. **Account deletion:** `DELETE /me` sets `deleted_at`. A nightly purge job hard-deletes after 7 days, including S3 objects. Build this now; it's much harder to add later.

**Done when:** a new user can sign up, complete onboarding (with a manual fact entry if parsing isn't built yet) and edit everything afterward.

---

## Phase 3: Resume Parsing → Candidate Fact Store

**Goal:** upload a PDF or DOCX and get structured, user-verified `profile_facts`.

### Pipeline

```
upload → S3 (private, SSE-KMS) → resume_documents row
       → task: extract_text   (PyMuPDF for PDF, python-docx for DOCX; keep layout blocks)
       → task: parse_resume   (LLM structured output → CandidateProfileDraft)
       → task: diff_and_stage (compare with existing facts; stage as user_verified=false)
       → task: embed_facts    (sentence-transformers → profile_facts.embedding)
       → UI: user reviews/edits/approves each fact
```

### Steps

1. **Upload:** `POST /me/resumes` returns a presigned S3 PUT URL (max 5 MB, PDF or DOCX only). The client uploads directly, then calls `POST /me/resumes/{id}/complete`. Check the MIME type with magic bytes, not the extension.
2. **Text extraction:**
   - Use PyMuPDF `page.get_text("dict")` to keep blocks and font sizes. Headings help segmentation.
   - If the extracted text is under about 200 characters, the PDF is probably scanned. Fall back to sending the PDF itself to Claude as a `document` content block, which handles scanned PDFs natively.
3. **LLM parse:** add the task `resume.parse.v1` to the gateway (see Cross-Cutting).
   - Output schema: a `CandidateProfileDraft` Pydantic model containing experiences (each with bullets), education, projects, skills (raw and canonical), certifications and links.
   - Use structured outputs (`client.messages.parse(..., output_format=CandidateProfileDraft)`) so the response is schema-valid.
   - System-prompt rule: *extract only what is written; never infer or embellish; preserve the original bullet wording verbatim in `original_text`*.
4. **Skill canonicalization:** keep a curated `skills_taxonomy` table (canonical name, aliases, category). Seed it with about 1,500 tech skills from an open taxonomy (for example ESCO or a hand-curated list), then map them:
   - First an exact or alias match.
   - Then a trigram match.
   - Then an embedding nearest-neighbour match, accepted only above a similarity threshold.
   - Anything unmatched is kept as a raw skill.
5. **Diff and stage:** when re-uploading, match new facts to existing ones by type and fuzzy similarity. The user sees a diff of new, changed and unchanged items. Never delete facts automatically.
6. **Embeddings:**
   - Model: `BAAI/bge-small-en-v1.5` (384-dim, strong for its size, runs on CPU). Use the same model for job embeddings, and pin it in config.
   - Load it once per worker process.
   - The embedding text for an experience is the role, the company and its bullets joined together.
7. **Verification UI:** each fact card has Accept, Edit and Delete. Only `user_verified = true` facts can be cited in generated content (MVP 3).

**Eval:** 25 real resumes, anonymized, with hand-labelled expected facts. Measure field-level precision and recall, and set a hard target of **0 hallucinated facts** (precision on fact existence must be 100%).

**Done when:** uploading a typical student resume yields at least 90% of facts correct with no invented facts, and the user can verify all of them in under 3 minutes.

---

## Phase 4: Job Source Connectors & Ingestion Pipeline

**Goal:** thousands of fresh, deduplicated, structured job records, refreshed automatically.

### 4.1 Source strategy (MVP 1)

| Source | Endpoint (public, no auth) | Notes |
|---|---|---|
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | Very common at startups. Includes `absolute_url`, `updated_at`, location and HTML content. |
| Lever | `GET https://api.lever.co/v0/postings/{company}?mode=json` | Includes `categories` (commitment, location, team) and sometimes `salaryRange`. |
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true` | Common at AI startups. Has structured compensation. |
| Workable | `GET https://apply.workable.com/api/v1/widget/accounts/{subdomain}` | |
| SmartRecruiters | `GET https://api.smartrecruiters.com/v1/companies/{id}/postings` | Paginated. Fetch details per posting. |
| Recruitee | `GET https://{company}.recruitee.com/api/offers/` | |

**Out of scope for MVP 1:**

- **LinkedIn, Wellfound and YC Work at a Startup.** None of them offers a public listings API, and their ToS restrict scraping. Revisit only through official partnerships or feeds.
- **Generic career pages.** Planned for MVP 2+ through a careful HTML connector that respects robots.txt and only reads JSON-LD `JobPosting` markup.

> Verify each endpoint's current shape and terms before building its connector. Write a contract test per connector against a recorded fixture.

**Building the company list (the real bottleneck):** the ATS APIs are per company, so you need a list of board tokens.

1. Seed it by hand with 200–500 target companies (YC batches, AI startups, the user's own wishlist).
2. **ATS detection:** given a company domain or careers URL, fetch the page and look for `boards.greenhouse.io/<token>`, `jobs.lever.co/<co>`, `jobs.ashbyhq.com/<board>` and similar patterns, then save `(ats_type, token)`.
3. **User-contributed:** "Add a company": the user pastes a careers URL, ATS detection runs and the board is added to the shared crawl list.
4. Validate a token by calling the API once: 200 with JSON means valid.

### 4.2 Connector interface

```python
# packages/connectors/connectors/base.py
class RawJob(BaseModel):
    external_id: str
    title: str
    url: HttpUrl
    apply_url: HttpUrl | None
    description_html: str
    location_raw: str | None
    posted_at: datetime | None
    updated_at: datetime | None
    structured_comp: dict | None        # when the ATS provides it (Ashby/Lever)
    raw: dict                           # full original payload, stored for re-processing

class Connector(Protocol):
    kind: ClassVar[str]
    async def list_jobs(self, source: JobSource) -> AsyncIterator[RawJob]: ...
    async def validate(self, token: str) -> bool: ...
```

Every connector:

- Uses a shared `httpx.AsyncClient` with an honest `User-Agent` (`HireMeMaybeBot/0.1 (+https://hirememaybe.com/bot)`) and a 20 s timeout.
- Retries with `tenacity` (exponential backoff, and honours `Retry-After` on 429).
- Rate-limits per host with a Redis token bucket, for example 2 requests per second per host.
- Records `last_status` and `consecutive_failures`. After 5 failures it backs off exponentially, and after 20 it is deactivated and an admin is alerted.

### 4.3 Ingestion pipeline (Celery)

```
beat (every 15 min) → schedule_due_sources
   → for each due source: crawl_source(source_id)          [queue: ingest]
        → upsert jobs (by source_id+external_id)
        → compute content_hash on normalized text
        → if new or hash changed: extract_job.delay(job_id)  [queue: llm]
        → jobs not seen in this crawl: mark candidate_expired
   → reconcile_expired: candidate_expired for ≥2 consecutive crawls → status=closed
extract_job(job_id)   → LLM extraction → job_extractions
                      → normalize (locations, comp, skills)
                      → embed_job → dedup_job → fan_out_matching(job_id)
```

### 4.4 Steps

1. **Normalization (deterministic, before the LLM):**
   - HTML → clean text with `BeautifulSoup` + `html2text`. Strip boilerplate such as EEO statements, but keep their spans for evidence.
   - Title normalization: lowercase, strip seniority and level markers, map synonyms ("SWE" → "software engineer").
   - Location parsing: try the ATS's structured location fields first, then `geonamescache` / `pycountry`, and finally the LLM.
2. **LLM extraction** (`job.extract.v1`):
   - Input: title, company, the cleaned description and the ATS's structured fields.
   - Output: the `JobExtraction` Pydantic schema, which maps to the `job_extractions` columns.
   - **Every extracted field must include an `evidence_span`** (a verbatim quote from the JD) **or be `unknown`.** Validate deterministically that each `evidence_span` is a substring of the source text. If it isn't, null the field and mark it `unknown`. This is the main guard against hallucination.
   - Rules in the prompt: *no inference of PPO, visa, comp or remote status without explicit text*.
   - **Volume:** run extraction through the **Message Batches API** (50% cheaper, asynchronous). Collect jobs needing extraction every 10 minutes and submit one batch. Results can arrive in any order, so key them by `custom_id = job_id`. Keep a synchronous path for jobs a user adds by hand.
3. **Compensation normalization:**
   - Convert to annual and monthly amounts in the original currency and in USD.
   - FX rates come from a daily-cached table.
   - Store `fixed_pct` only when it's stated. Otherwise leave it null, which the eligibility engine treats as unknown.
4. **Dedup:**
   - *Within a source:* the unique key `(source_id, external_id)`.
   - *Across sources* (the same job on Greenhouse and on the career page): a candidate pair needs the same `company_id`, the same normalized title (trigram ≥ 0.9), overlapping location, and embedding cosine ≥ 0.95. Matching pairs join a `dedup_cluster_id`. The UI shows one item per cluster and prefers the canonical ATS URL.
5. **Expiry detection:**
   - Absent from 2 consecutive successful crawls → `closed`.
   - For jobs a user has saved, also send a HEAD/GET to `url` daily; a 404/410 or a redirect to the board root means `closed`.
   - Never mark jobs expired when the crawl itself failed.
6. **Freshness:** record `first_seen_at`, `last_seen_at`, `last_verified_at` and `posted_at` (from the ATS; may be missing). The UI shows "Posted 3d ago · verified 2h ago".
7. **Re-extraction:** when `extractor_version` changes, a backfill task re-extracts the active jobs in batches. Keeping `raw` makes this possible.
8. **Admin page** (internal, `/admin/sources`): list sources with their status, job counts, last error and a manual "crawl now" button.

**Metrics** (export from day one): jobs ingested per hour, extraction success rate, mean `unknown` rate per field, duplicate rate, expiry rate, connector error rate, LLM cost per job.

**Done when:** 300+ companies are crawled every 6 h or more often, at least 5,000 active jobs are extracted, field-level extraction accuracy is ≥ 90% on the eval set (Cross-Cutting §E), and closed jobs disappear within 24 h.

---

## Phase 5: Eligibility Engine (Hard Constraints)

**Goal:** a deterministic, unit-tested rules engine. A job that violates a hard constraint is **filtered out**, never just scored lower.

### 5.1 Constraint DSL (stored in `preference_sets.hard_constraints`)

```json
[
  {"id":"c1","type":"exclude_industry","values":["fintech","gambling","defense"],"on_unknown":"pass"},
  {"id":"c2","type":"require_paid","on_unknown":"fail"},
  {"id":"c3","type":"min_fixed_comp","amount":3000,"currency":"USD","period":"month","on_unknown":"pass"},
  {"id":"c4","type":"max_variable_pct","value":20,"on_unknown":"pass"},
  {"id":"c5","type":"location_allowed","countries":["IN","US"],"cities":[],"allow_remote":true,
            "remote_must_include_country":"IN","on_unknown":"pass"},
  {"id":"c6","type":"work_authorization","needs_sponsorship_in":["US"],"on_unknown":"pass"},
  {"id":"c7","type":"employment_type_in","values":["internship"]},
  {"id":"c8","type":"exclude_companies","company_ids":["..."]},
  {"id":"c9","type":"exclude_title_keywords","values":["sales","recruiter"]},
  {"id":"c10","type":"max_years_required","value":2,"on_unknown":"pass"}
]
```

`on_unknown` can be `pass`, `fail` or `flag`; a missing value falls back to the preference set's `unknown_policy`.

### 5.2 Implementation

```python
# packages/core/core/domain/eligibility/engine.py
class Verdict(StrEnum): PASS="pass"; FAIL="fail"; UNKNOWN="unknown"

@dataclass(frozen=True)
class ConstraintResult:
    constraint_id: str
    verdict: Verdict
    reason: str           # human-readable: "Stipend $2,000/mo is below your $3,000/mo minimum"
    evidence: str | None  # JD span from job_extractions.evidence

RULES: dict[str, Callable[[Constraint, JobFacts, Profile], ConstraintResult]] = {...}

def evaluate(constraints, job_facts, profile) -> EligibilityResult:
    results = [RULES[c.type](c, job_facts, profile) for c in constraints]
    # FAIL if any FAIL; UNKNOWN if any UNKNOWN whose on_unknown is 'fail' or 'flag'; else PASS
```

### Steps

1. Implement each rule as a pure function. It takes a `JobFacts` view built from `jobs`, `job_extractions` and `companies`.
2. **Industry rule:** a job's industries are the union of `companies.industries` and `job_extractions.industry_tags`, each mapped to a fixed taxonomy of about 40 industries. Without data, the result is `UNKNOWN`.
3. **Property-based tests** (Hypothesis) plus table-driven tests. Each rule needs at least 10 cases, including a missing field, currency conversion, edge equality and remote-region mismatches. **Target 100% branch coverage** on `eligibility/`.
4. **SQL pre-filter for speed:** turn the cheap constraints (employment type, excluded company IDs, country) into SQL `WHERE` clauses that narrow candidates. Then run the full Python engine on what remains. Rule of thumb: SQL may only narrow; Python decides.
5. **The UI shows why.** Ineligible jobs stay visible in an "Ineligible" tab with the failed constraint, its reason and the evidence quote. This builds trust and helps users notice extraction mistakes.
6. **"Report wrong extraction"** button: it flags the job's extraction for review and feeds the eval set.

**Done when:** the hard-constraint violation rate is 0 on a 500-job labelled test set (excluding `UNKNOWN`s the user allowed), and every FAIL comes with a human-readable reason.

---

## Phase 6: Matching & Ranking Engine

**Goal:** every eligible job gets a 0–100 compatibility score with per-dimension scores, evidence, gaps and concerns. Scoring is cheap enough to run for every `(user, job)` pair.

### 6.1 Dimension scoring (mostly deterministic)

| Dimension (default weight) | Method | Output 0–1 |
|---|---|---|
| **Technical skills (25%)** | Canonical skill overlap: `required_skills` matched by the user's verified skill facts (weight 1.0) plus skills evidenced in experience or project facts (weight 0.8). Fuzzy matching uses an embedding similarity between each JD skill and the user's facts above a threshold. `0.7·required_coverage + 0.3·preferred_coverage`. | score, matched[], missing[] |
| **Experience & eligibility (20%)** | Years vs. `min_years_experience`; graduation date vs. `graduation_window`; degree requirements; seniority fit (an intern applying to senior roles scores 0). | score, notes |
| **Compensation (15%)** | Piecewise-linear: below the user's target goes 0 → 0.5 at the minimum; target and above → 1.0. Variable-pay penalty. `UNKNOWN` → 0.5 with confidence 0.2. | score, confidence |
| **Location (10%)** | Preference ranking: preferred city = 1.0, preferred country = 0.8, remote that matches = per user preference, relocation = 0.5. | |
| **Industry (10%)** | Preferred industries → 1.0; neutral → 0.5. | |
| **Role (10%)** | Embedding similarity between the job's title and summary and the user's preferred titles and interests, plus keyword boosts (research vs. engineering). | |
| **Growth / PPO (10%)** | `ppo_or_conversion == yes` (evidenced) → 1.0; company stage preferences; `unknown` → 0.5 at low confidence. **Never inferred.** | |

**Semantic similarity bonus:** cosine similarity between the job embedding and the user's top-k fact embeddings, using pgvector. It goes into the Skills and Role dimensions as a secondary signal.

**Aggregation:**

```
total = 100 × Σ wᵢ·sᵢ / Σ wᵢ
confidence = Σ wᵢ·cᵢ / Σ wᵢ              # shown as a "data completeness" meter
Tier: ≥80 excellent · 65–79 strong · 50–64 potential · <50 low · eligibility=FAIL → ineligible
```

**Soft-preference boosts** (for example "prefer AI startups" or "prefer Python/FastAPI") are user-weighted additive adjustments capped at ±10 points. Each one is shown as a separate line in the explanation.

### 6.2 When matching runs

- **New or changed job** → `fan_out_matching(job_id)`. A cheap SQL pre-filter (employment type and country) picks the users who could plausibly match; then `score(user, job)` runs for each.
- **Profile or preferences change** → `rematch_user(user_id)` over all active jobs, with debounce (wait 30 s after the last edit). Use pgvector to pull the 2,000 nearest jobs first, then filter and score.
- **Results** go to `job_matches` and are tagged with `preference_set_version` so stale rows can be detected.

### 6.3 LLM explanation (top-N only)

- Only for jobs in the Excellent and Strong tiers, and only once the user opens the job (generated lazily, then cached).
- The task `match.explain.v1` receives the **already computed** dimension scores, matched and missing skills, and the evidence spans. It writes 3–5 sentences of explanation. **It may not change scores.**
- This puts LLM cost per user at roughly the number of jobs they view, not the number of jobs that exist.

### 6.4 Learning from feedback (later in MVP 1)

- Record thumbs up/down and hide, together with shortlist and apply events.
- At first, report the "recommendation acceptance rate" per tier. Once there are 500+ feedback events, fit per-user weight adjustments, or a small learning-to-rank model, offline. Don't build ML ranking before there's data.

### Steps

1. Implement `core/domain/scoring/` with one module per dimension, each pure and unit-tested.
2. Build the skill matcher, including a test set of tricky aliases ("Postgres" ↔ "PostgreSQL", "JS" ↔ "JavaScript", "k8s" ↔ "Kubernetes").
3. Write a calibration notebook: score 200 jobs for 5 diverse test profiles, hand-label the expected tier, then tune the thresholds and curves.
4. Add the Celery tasks `fan_out_matching` and `rematch_user`, with idempotency (same inputs → same rows).
5. Add the explanation endpoint `GET /me/matches/{job_id}/explanation`, which is lazy and cached.

**Done when:** on the calibration set, at least 80% of jobs hand-labelled "excellent" land in Excellent or Strong. Re-scoring 10,000 jobs for one user takes under 30 s on a worker.

---

## Phase 7: Discover & Dashboard UI

**Goal:** a fast, filterable, explainable list of ranked opportunities.

### Endpoints

- `GET /me/matches?tier=&q=&location=&remote=&min_comp=&employment_type=&company_stage=&posted_within=&sort=score|posted|comp&cursor=` uses keyset pagination.
- `GET /jobs/{id}`: the full job, its extraction, evidence and source links.
- `POST /me/matches/{job_id}/feedback`
- `POST /me/applications` (shortlist = create an application with status `shortlisted`)
- `GET /me/dashboard`: counts by tier for new matches since the last visit, applications by status, follow-ups due and interviews this week.

### Pages

1. **`/discover`**
   - Left filter rail. URL-synced state through `nuqs`.
   - Tabs: Excellent · Strong · Potential · Low · Ineligible.
   - Each job card shows the company logo and name, title, location/remote, comp (or "Not listed"), the score ring, the top 3 matched skills, the top gap, "Posted 3d · verified 2h", and Save/Hide buttons.
   - The list is virtualized (`@tanstack/react-virtual`).
2. **`/jobs/[jobId]`** (detail)
   - Score breakdown: one bar per dimension, with a confidence badge.
   - ✅ positives / ⚠️ gaps / ❓ unknowns. Each item opens its evidence quote from the JD.
   - Hard-constraint checklist.
   - The LLM explanation.
   - The original JD and an **"Apply on original site"** link (the original URL is always kept).
   - Actions: Shortlist, Mark applied, Hide.
3. **`/dashboard`:** KPI tiles, a "Top 5 new matches" list, "Follow-ups due", "Upcoming interviews" and a funnel chart (discovered → shortlisted → applied → interview → offer).
4. **Empty states and onboarding nudges:** "Add more skills to improve matching", and "12 jobs hidden because compensation is unknown. Change your policy?"

**Performance budget:** Discover p95 API latency under 300 ms, and an LCP under 2 s.

**Done when:** a test user can find, understand and shortlist jobs end to end without help.

---

## Phase 8: Application Tracker (CRM)

**Goal:** the native, authoritative record of every opportunity, including jobs applied to outside HireMeMaybe.

### Status machine

```
discovered → shortlisted → researching → prepared → awaiting_approval → applied
applied → recruiter_contacted | follow_up_due | assessment | interview_scheduled
interview_scheduled → assessment | offer_received | rejected
any → withdrawn | rejected
```

The allowed transitions are kept in `core/domain/tracker/transitions.py` and the API enforces them. A manual override is still possible but is logged. Every change writes to `application_events`.

### Steps

1. **API:**
   - CRUD `/me/applications`.
   - `POST /me/applications/manual`: paste any job URL. If the URL belongs to a supported ATS, it's ingested through the normal pipeline; otherwise a manual record is created.
   - `PATCH .../status`.
   - `GET .../events`.
2. **Kanban** (`/tracker`): one column per status group, built with `@dnd-kit`, with optimistic updates. A table view toggle with sortable and filterable columns (all the fields listed in the spec).
3. **Detail drawer:** all fields, a notes editor, the event timeline, follow-up and interview date pickers.
4. **Reminders:** a Celery beat task runs hourly. When `follow_up_at` or `interview_at` passes, it moves the application to `follow_up_due` or sends a notification. Notifications are in-app in MVP 1 and by email digest later through Resend or SES.
5. **Default follow-up:** when an application is marked `applied`, `follow_up_at` is set to applied + 7 days (configurable).
6. **CSV export:** `GET /me/applications/export.csv`.
7. **Google Sheets and Notion sync:** postponed to MVP 4. Design it as one-way push from native to external (`SyncDestination` interface, idempotent upsert keyed by `application.id`).

**Done when:** a user can manage 50+ applications with drag-and-drop, reminders fire correctly and the CSV export round-trips.

---

## MVP 1 Release Checklist

- [ ] 10 beta users (students), each with a real profile.
- [ ] ≥ 5,000 active, extracted jobs from ≥ 300 companies.
- [ ] 0 hard-constraint violations on the labelled test set.
- [ ] Extraction evals pass their thresholds and are wired into CI (gated on prompt changes).
- [ ] Sentry (web, API and worker), structured logs, an LLM cost dashboard.
- [ ] Account deletion works end to end.
- [ ] Privacy policy and terms written. The crawler UA page `/bot` is live.
- [ ] Backups: automated daily snapshots, with one restore drill done.
- [ ] Instrumented metrics from Spec §11: discovery → shortlist conversion, acceptance rate per tier, duplicate % and expired %.

---

## Phase 9: Company Intelligence Agent (MVP 2)

**Goal:** selecting a job produces an evidence-backed company brief in under 2 minutes. Every claim cites a source, and nothing is invented.

### Design: LangGraph workflow

```
[start: company_id, job_id]
   → plan_research          (deterministic: which sections are missing/stale?)
   → gather_official         (fetch company site: /, /about, /team, /blog, /careers;
                              robots.txt respected; extract JSON-LD + text)
   → gather_public_web       (Claude web_search + web_fetch server tools, domain-scoped
                              queries: funding, launches, founders' public bios)
   → extract_claims          (LLM → list[Claim{text, section, source_url, quote}])
   → verify_claims           (deterministic: quote must appear in fetched source text;
                              drop unverifiable; cross-source agreement raises confidence)
   → identify_contacts       (founders/recruiters from official site + public pages;
                              NO email guessing unless an email is published)
   → synthesize_brief        (LLM writes the 10-section brief ONLY from verified claims,
                              each sentence → claim ids)
   → fit_analysis            (candidate facts × company → "why you fit" + concerns)
   → persist                 (report + sources + contacts, with timestamps)
```

### Steps

1. Add `packages/agents/company_research/graph.py` with a LangGraph `StateGraph` and a **Postgres checkpointer**, so a run can resume after a crash and every step can be inspected.
2. **Fetching:** create a `SafeFetcher` that:
   - Checks robots.txt.
   - Rate-limits per domain.
   - Allows only http(s) and blocks private IP ranges to prevent SSRF.
   - Caps response size at 2 MB.
   - Records `content_hash` and `fetched_at`.
   - For JS-heavy sites, falls back to Playwright in a sandboxed container (render only; never log in).
3. **Web search:** Claude's server-side `web_search` / `web_fetch` tools (current versions `web_search_20260318` and `web_fetch_20260318`), with `max_uses` caps. Use `blocked_domains` to exclude linkedin.com and other sites whose terms forbid automated access. Server-tool errors come back as result blocks with HTTP 200, not as exceptions, so handle that case.
4. **Claim verification:** the deterministic substring/fuzzy-quote check against stored source text is the core trust mechanism. Unverified claims are dropped; they are never shown "with a warning".
5. **Contacts policy:**
   - Store only names and roles that appear on public, official or self-published pages, together with their source URL.
   - Store an email only if it is **published** (for example `careers@`, or a founder's public email).
   - **Don't use email-permutation guessing or third-party enrichment** in MVP 2. If added later, it must come from a licensed provider with a verification status, and the UI must show that.
6. **Caching:** company-level sections (overview, product, founders) are shared across users and have a 14-day TTL. The fit analysis is per user.
7. **UI** (`/companies/[id]`, plus a tab on the job page): the brief has collapsible sections. Each sentence carries a citation marker that shows the source and quote on hover. Contacts show "source + last verified". There's a **"Regenerate"** button.
8. **Eval:** 30 companies with hand-written fact sheets. Measure claim precision (target ≥ 95%), the citation validity rate (target 100%) and section coverage.

**Done when:** briefs come back in under 2 minutes, every sentence links to a source, the eval passes and the cost per brief is tracked.

---

## Phase 10: Application Intelligence (MVP 3)

**Goal:** a tailored, accurate application package per job, where every claim traces back to verified profile facts.

### 10.1 Resume tailoring pipeline

```
JD extraction (already have) + verified profile_facts
  → requirement_mapping      (deterministic + embeddings: requirement → candidate facts)
  → content_selection        (rank experiences/projects/bullets by relevance; respect 1-page budget)
  → bullet_rewrite (LLM)     (rewrite selected bullets toward JD language;
                              output: [{text, source_fact_ids, changes_made}])
  → factual_validation       (see 10.3)
  → render                   (Typst template → PDF; python-docx → DOCX)
  → generated_artifacts row  (version N, fact_ids, validation report)
```

### 10.2 Other artifacts

The task family `studio.*.v1` covers the cover letter, "Why this company?", "Why this role?", custom application answers (the user pastes the question), a professional summary and a recruiter intro. Every one of them:

- Takes as input the job extraction, the company brief (MVP 2) and the selected verified facts.
- Produces structured output with `paragraphs[] → source_fact_ids[] + source_claim_ids[]` (company claims from MVP 2).
- Goes through the same validator.

### 10.3 Factual consistency validator (the critical piece)

1. **Structural:** every sentence must cite at least one fact or claim ID, and every cited ID must exist, belong to this user and be verified.
2. **Deterministic entity check:** pull out the numbers, percentages, dates, company names, technologies and degrees from the generated text. Each must appear in the cited facts (normalized). Example: if the text says "improved latency by 40%", "40%" must be in a cited fact.
3. **LLM judge** (`studio.verify.v1`): a separate call with no access to the writer's prompt. It gets each sentence plus its cited facts and labels it `supported | partially_supported | unsupported`. Anything other than `supported` blocks the artifact or sends it back for regeneration (at most 2 retries). After that, the sentence is highlighted for the user.
4. The UI shows a "Traceability" view: click any sentence to see the original facts.

### 10.4 Studio UI (`/studio/[jobId]`)

- Three panes: the JD with highlighted requirements | the generated artifact editor | a requirement coverage checklist ("Python ✅ via Project X", "Kubernetes ❌ no evidence, not claimed").
- Version history with diffs, and a "Mark as final" button, which links the version to `applications.resume_version_id`.
- When the user edits, the validator runs again on the edited text, and new unsupported claims are flagged. The user may keep them, but the decision is logged.

### Steps

1. Build 2–3 ATS-friendly Typst resume templates: single column, no tables in the critical sections, embedded fonts.
2. Implement the requirement mapper and the content selector, with a page-budget heuristic (estimated characters per line, then iterate on render).
3. Write the prompts and schemas. Use prompt caching on the static system prompt plus the user's fact block, because the same user generates many artifacts.
4. Build the validator with 100% unit coverage of the deterministic parts. Add an adversarial eval set of injected fake claims; the validator must catch at least 98% of them.
5. Wire up artifact storage (S3), versioning and the Studio UI.

**Done when:** a full package is generated in under 60 s, it contains 0 unsupported claims on the eval set and a user rates it "would send with minor edits" at least 70% of the time.

---

## Phase 11: Outreach & Approved Execution (MVP 4)

**Goal:** the user prepares and authorizes the whole workflow from one interface. **Nothing is sent without an explicit click.**

### 11.1 Approval queue (ADR-08)

```
outbound_actions.status:
  draft → pending_approval → approved → executing → succeeded | failed
                         ↘ rejected / expired (auto-expire after 7 days)
```

- Every action has an `idempotency_key` so a retry can never double-send.
- Approving shows an **exact preview** (the rendered email with headers, or the form fields and values) and requires a click. It's never auto-approved. There's no "approve all" for sends in MVP 4.
- Every state change is written to `audit_log`.
- **Undo window:** after approval, an email waits 60 s in `approved` before executing. "Undo send" moves it back to draft.

### 11.2 Email (Gmail first)

1. Google OAuth with incremental consent. Default to **drafts-only mode**: create the email as a Gmail **draft**, and the user sends it from Gmail or from a "Send" button that calls the send API.
2. Scope plan: start with the smallest scopes needed for drafts and send. **Budget time for Google's OAuth app verification**: Gmail scopes are sensitive or restricted, and a public launch may need a third-party security assessment. Until then, run in "Testing" mode with a list of allowed beta users.
3. Encrypt tokens at the application level (KMS envelope encryption) into `integrations.encrypted_tokens`. Refresh them on use.
4. Generation (`outreach.email.v1`):
   - Input: recipient (a verified contact from MVP 2), role, company brief and selected facts.
   - Output: subject and body, at most 150 words by default.
   - Validator rule: **no false implication of an existing relationship** (a regex and LLM check for phrases like "as we discussed" or "great to reconnect").
5. Reply detection (optional, needs read scope): poll the thread by `threadId`. A reply moves the application to `recruiter_contacted` and suggests a status.

### 11.3 LinkedIn

- **Generate text only:** connection notes (≤ 300 chars), intros, recruiter and founder messages, follow-ups.
- The user copies the message, and a deep link opens the recipient's profile in a new tab. **No automation of LinkedIn.**

### 11.4 Application form autofill: Chrome extension (ADR-11)

1. A Manifest V3 extension (`apps/extension`) that authenticates to the API with a short-lived token from the web app.
2. On supported ATS application pages (`boards.greenhouse.io/*`, `jobs.lever.co/*`, `jobs.ashbyhq.com/*`), it detects the form and fetches the **approved** package for that job ID: field values, the final resume PDF and answers.
3. It fills fields with per-ATS field mappers, attaches the resume through a `DataTransfer` file injection and highlights fields it couldn't fill.
4. **The user clicks the site's own Submit button.** The extension never submits. It detects the confirmation page or URL, then reports `submitted` back to the API. The API sets the application to `applied` and records the confirmation.
5. Server-side Playwright submission isn't planned. If it's ever reconsidered, it needs a per-ATS legal review and must never solve CAPTCHAs.

### 11.5 Follow-ups and external sync

- **Follow-up scheduler:** at `follow_up_at`, draft a follow-up email into the approval queue and notify the user. It is never sent automatically.
- **Google Sheets sync** (Sheets API, one-way push) and **Notion sync** (a Notion database, one-way push), built on the `SyncDestination` interface from Phase 8.

### 11.6 LangGraph for the end-to-end flow

`apply_workflow` graph: research (cached) → generate package → **interrupt (human review)** → create outbound actions → **interrupt (approval)** → execute → update the tracker. LangGraph's `interrupt()` with the Postgres checkpointer makes the pauses durable, so they can last days.

**Done when:** a user goes from shortlist to a reviewed package, an approved email and an extension-filled, user-submitted application, with the tracker updated automatically. The audit log shows every step.

---

## Phase 12: Advanced Intelligence (MVP 5)

Build in this order, each after its data exists:

1. **Personalized alerts:** after each ingestion, notify about new Excellent matches (email digest, daily or instant).
2. **Company watchlists:** a high-frequency crawl for watched companies, with a notification on new roles.
3. **Analytics:** a per-user funnel; response rate by outreach type, resume version and company stage; time-to-response.
4. **Resume effectiveness:** compare interview rates across resume versions. Show it only when n ≥ 10 per version, with a "low sample size" warning.
5. **Interview prep:** use the company brief plus the JD to generate likely questions, project talking points (from facts) and questions to ask.
6. **Learning-to-rank:** use the accumulated feedback to train a LightGBM ranker on dimension scores as features. A/B test it against the heuristic ranking.
7. **Trend analysis:** aggregated, anonymized views such as skills in demand and comp ranges by role and city.

---

## Cross-Cutting: LLM Gateway, Evals, Observability

### A. LLM gateway (`packages/llm`)

```python
class LLMTask(Generic[In, Out]):
    name: str                 # "job.extract"
    version: str              # "v3"  → prompt file prompts/job.extract.v3.md
    model: str                # from config, per task
    effort: Literal["low","medium","high"]
    output_schema: type[Out]  # Pydantic
    cache_system: bool = True

async def run(task, input, *, user_id=None, job_id=None) -> Out:
    # 1. render prompt (Jinja) from versioned file
    # 2. call provider adapter (Claude primary; Gemini fallback on 5xx/overload)
    # 3. validate output with Pydantic; on failure, one repair retry, then raise
    # 4. log llm_calls row (tokens, cost, latency, prompt_version)
```

**Claude specifics** (based on the current API surface; re-check the docs when implementing):

- **Model:** default to `claude-opus-5-5` for every task. Set `output_config.effort` explicitly per task, because its default is `medium`:
  - `low` for extraction and parsing.
  - `medium` for explanations.
  - `high` for tailoring, research synthesis and the verifier.
- Use **adaptive thinking** (the default on this model). Don't send `temperature` or `budget_tokens`; both are rejected.
- **Structured outputs:** `client.messages.parse()` with Pydantic models (`output_config.format`). **Don't rely on forced `tool_choice`** (rejected on current models) or assistant prefill (also rejected).
- **Prompt caching:** stable system prompt first, then the cached user fact block, then the per-request content. Check `usage.cache_read_input_tokens` in `llm_calls`.
- **Message Batches** for bulk job extraction and backfills (50% cheaper). Key results by `custom_id`.
- **Refusals:** check `stop_reason == "refusal"` before reading content. Enable server-side fallbacks (`fallbacks: "default"` with the `server-side-fallback-2026-07-01` beta).
- **Streaming** for long generations (Studio artifacts), so the UI can show progress and avoid HTTP timeouts.
- **Cost lever to evaluate, not assume:** high-volume, low-difficulty tasks (`job.extract`, `resume.parse`) could move to `claude-haiku-5-5`, which costs about 40× less per token. Run the extraction eval on both models and switch only if accuracy holds. That's a product decision once the eval numbers exist.

**Rough cost model** (`job.extract` at about 3k input and 1k output tokens per job): about $0.03 per job on Opus 5.5, about $0.016 with Batches, and well under $0.001 on Haiku 5.5. At 10,000 new or changed jobs a week, that's roughly $160 a week on Opus with Batches, versus a few dollars on Haiku. Extraction runs once per job (ADR-03), so this cost doesn't grow with the number of users.

### B. Prompt management

- Prompts live in `packages/llm/prompts/<task>.<version>.md`, never inline.
- A prompt change means a new version file, which forces the eval to run in CI.
- `llm_calls.prompt_version` lets you compare quality and cost across versions in production.

### C. Evals (`evals/`)

| Task | Dataset | Metrics | CI gate |
|---|---|---|---|
| `resume.parse` | 25 labelled resumes | fact precision/recall; hallucinated facts | precision on existence = 100% |
| `job.extract` | 300 labelled JDs (stratified by ATS, role, country) | field accuracy, unknown-vs-wrong rate, evidence-span validity | ≥ 90% overall; 0 invalid spans |
| eligibility | 500 (job, constraints) pairs | violation rate | 0 |
| ranking | 5 profiles × 200 jobs | tier agreement, NDCG@20 | ≥ 0.8 agreement |
| `company.research` | 30 companies | claim precision, citation validity | ≥ 95%, 100% |
| `studio.*` + verifier | 50 jobs + 100 injected fake claims | unsupported claims, catch rate | 0 unsupported; ≥ 98% catch |

`just eval <task>` runs locally. CI runs the affected evals when `packages/llm/prompts/**` or the extraction or scoring code changes. Mark these jobs required on the PR.

### D. Observability

- **Errors:** Sentry for web, API and worker.
- **Logs:** structlog JSON → CloudWatch, with request IDs carried through Celery task headers.
- **Metrics:** Prometheus-format counters (`prometheus_client`) for ingestion, extraction and matching; a Grafana or CloudWatch dashboard.
- **Tracing:** OpenTelemetry for FastAPI, httpx, SQLAlchemy and Celery. LangGraph runs are inspectable through the checkpointer tables (optionally LangSmith).
- **LLM dashboard:** a SQL view over `llm_calls`: cost per day per task, p95 latency, error rate and cache hit rate.

---

## Cross-Cutting: Security & Privacy

| Area | Implementation |
|---|---|
| AuthN/Z | Supabase JWT verified server-side. **Every query is scoped by `user_id`** through a repository layer. Add Postgres RLS as defense in depth for user-owned tables (`SET app.user_id` per transaction). |
| Data at rest | RDS encryption (KMS), S3 SSE-KMS, application-level envelope encryption for OAuth tokens and other secrets. |
| Data in transit | TLS everywhere; HSTS. |
| Secrets | AWS Secrets Manager, injected as env vars at runtime. Never in images or the repo. gitleaks in CI. |
| File uploads | Size and MIME limits (magic bytes). Parsing runs in the worker, never in the API process. Files stay private. Downloads use presigned URLs with a 5-minute expiry. |
| SSRF | `SafeFetcher` blocks private/link-local IPs, re-checks after redirects and allows only http(s). |
| Prompt injection | JD and web text are **untrusted data**. They're wrapped in delimiters, the system prompt says to treat them as data, and LLM output never triggers actions directly: everything goes through deterministic validators and the approval queue. |
| External actions | Approval queue, idempotency keys, audit log, undo window (ADR-08). |
| Retention | Raw resume files: keep the latest 3 versions. Fetched web pages: 30 days. LLM call logs store metadata only, never prompt bodies (or bodies redacted for 7 days, for debugging only). |
| User rights | Data export (`GET /me/export`, a zip of JSON plus files) and hard deletion (Phase 2). |
| Compliance | ToS review per source before enabling a connector. Robots.txt respected. An honest bot UA with a contact page. Write a DPIA-style document before public launch; plan for GDPR and India's DPDP Act given the target users. |
| Rate limiting | Per-user API limits (Redis), stricter on LLM-backed endpoints. Per-user daily LLM budget caps. |

---

## Cross-Cutting: Testing Strategy

| Layer | Tooling | Focus |
|---|---|---|
| Domain unit tests | pytest + Hypothesis | Eligibility rules, scoring curves, dedup, comp normalization, status transitions, validators. These need the highest coverage. |
| Connector contract tests | pytest + recorded fixtures (`respx`) | Each ATS payload shape → `RawJob`. A weekly CI job hits the live endpoints to detect API drift. |
| DB/integration | pytest + real Postgres (CI service) | Repositories, migrations, pgvector queries, RLS policies. |
| API | `httpx.AsyncClient` against the app | Auth, user scoping (user A can't read user B's data; test this for every endpoint), pagination. |
| LLM tasks | Eval suites (above) + a stub provider in unit tests | Prompt or version changes are gated on the evals. |
| Frontend | Vitest + Testing Library | Components, filter state, forms. |
| E2E | Playwright | Onboarding → discover → shortlist → tracker; Studio generate → approve. |
| Load | k6 | Discover endpoint at 50 RPS; matching fan-out for 1,000 users × 1,000 new jobs. |

---

## Deployment (AWS)

### Topology

- **Web:** Vercel is the simplest option for Next.js. If everything must stay on AWS, use Amplify Hosting or ECS + CloudFront.
- **API:** ECS Fargate service (2+ tasks) behind an ALB, with autoscaling on CPU and request count.
- **Workers:** separate ECS services per queue: `ingest` (scales with queue depth), `llm` (concurrency capped to respect API rate limits) and `default`. One `beat` task (exactly one replica).
- **DB:** RDS PostgreSQL 17 (pgvector supported), Multi-AZ in production, PITR backups, plus PgBouncer or RDS Proxy.
- **Redis:** ElastiCache.
- **Storage:** S3 (resumes, artifacts, fetched pages), private, with lifecycle rules.
- **Secrets:** Secrets Manager. KMS for application-level encryption.
- **IaC:** Terraform in `infra/terraform`, with separate `staging` and `prod` workspaces.
- **Email:** SES (or Resend) for transactional and digest email.

### CI/CD

1. A PR runs CI (lint, types, tests, contract check and the affected evals).
2. A merge to `main` builds images, pushes them to ECR, runs `alembic upgrade head` as a one-off ECS task and deploys to **staging**, followed by Playwright smoke tests against staging.
3. Production deploys on a manual approval in GitHub Environments (rolling deploy, with automatic rollback on health-check failure).
4. Migrations must be backward-compatible (expand → migrate → contract) so old and new code can run side by side.

**Cost note (early stage):** a single small Fargate task per service, a `db.t4g.medium` RDS instance and a `cache.t4g.micro` Redis is roughly $150–250/month before LLM spend. Use Single-AZ in staging.

---

## Timeline Estimate

Rough estimate for **one full-time engineer** (halve the calendar time for two). Treat it as planning input, not a commitment.

| Phase | Scope | Weeks |
|---|---|---|
| 0 | Foundations, CI, compose | 1 |
| 1 | Data model + seed | 1 |
| 2 | Auth + profile + onboarding | 1.5 |
| 3 | Resume parsing + fact store + eval | 2 |
| 4 | Connectors (3 ATS first), ingestion, extraction, dedup, expiry | 3 |
| 5 | Eligibility engine | 1 |
| 6 | Matching + calibration | 2 |
| 7 | Discover + dashboard UI | 2 |
| 8 | Tracker | 1.5 |
| — | **MVP 1 hardening + beta** | 1.5 |
| | **MVP 1 total** | **≈ 16–17 weeks** |
| 9 | Company intelligence (MVP 2) | 3–4 |
| 10 | Application intelligence (MVP 3) | 4 |
| 11 | Outreach + extension + approvals (MVP 4) | 5–6 (+ Google verification lead time) |
| 12 | Advanced (MVP 5) | ongoing |

**Suggested first 2 weeks, in detail:**

- **Days 1–2:** Phase 0 (repo, compose, CI green).
- **Days 3–5:** Phase 1 (schema, migrations, seed).
- **Days 6–7:** the Greenhouse connector and raw ingestion into `jobs`, without the LLM. This proves the data source early, since everything else depends on it.
- **Days 8–10:** `job.extract.v1` plus 50 hand-labelled JDs and the first eval run. Extraction quality is the biggest technical risk, so measure it early.

---

## Risks & Open Questions

| Risk | Impact | Mitigation |
|---|---|---|
| **Job coverage:** MVP 1 sees only companies whose ATS board tokens we know | Users think "it doesn't have my jobs" | ATS detection plus user-contributed companies. Be clear in the UI about which sources are covered. Prioritize the companies students target. |
| **Extraction accuracy** on comp, visa and remote status | Wrong eligibility destroys trust | Evidence spans plus deterministic span validation, tri-state `UNKNOWN`, the "Report wrong extraction" loop and evals in CI. |
| **Hallucinated resume or outreach content** | Severe: reputational and ethical harm to users | The fact store (ADR-06), citation-required generation, a 3-layer validator and an adversarial eval. |
| **Source ToS changes / blocking** | Lost coverage | Public APIs only, polite crawling, connector health monitoring, multiple sources. |
| **Gmail OAuth verification** | Delays MVP 4 launch | Start verification early; drafts-only mode; Testing mode for the beta. |
| **LLM cost growth** | Margin | Global extraction (ADR-03), Batches, caching, lazy explanations, per-user budgets, evaluating a cheaper model for bulk tasks. |
| **Prompt injection via JDs or web pages** | Manipulated output | Untrusted-data handling, no LLM-triggered actions, the approval queue. |
| **Scope creep** | Nothing ships | Ship MVP 1 to real users before starting MVP 2. |

### Open questions to decide before or during MVP 1

1. ~~**Geography:**~~ **Decided: India first.** What this means:
   - Compensation defaults to INR, monthly for internships and annual (LPA) for full-time.
   - The location parser must handle Indian cities, including aliases such as Bengaluru/Bangalore and Gurugram/Gurgaon.
   - PPO is a common, explicit field in Indian internship postings.
   - When seeding companies in Phase 4, measure how many Indian startups use the public ATS APIs (Greenhouse, Lever, Ashby and others). Many use Indian ATSs (Keka, Darwinbox, Zoho Recruit) without public job APIs. If coverage is thin, look into those platforms' public career pages next.
2. **Unknown policy default:** should `lenient` (show with a flag) or `strict` (hide) be the default for unknown compensation? The recommendation is `lenient`, with a visible "N hidden / N unknown" counter.
3. **Multiple preference sets per user** (for example "Summer internship" vs. "Full-time 2027")? The schema supports it; the UI could defer it.
4. **Auth vendor:** Supabase Auth (as proposed) or Clerk? Both fit the `AuthVerifier` interface.
5. **Domain and trademark:** confirm that `hirememaybe.com` is available and check for trademark conflicts before branding work.
6. **Pricing experiments:** which features to gate in the Free tier needs usage data from MVP 1, so defer the decision.
