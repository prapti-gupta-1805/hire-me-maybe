# HireMeMaybe
### Your personal AI job search agent.

**Tagline:** Your job search, on autopilot. (Almost.)

**Working domain:** hirememaybe.com  
**Product category:** AI-powered job discovery, application intelligence and automation platform  
**Product type:** Full-stack AI SaaS  
**Status:** Concept / pre-development

---

# 1. Product Vision

HireMeMaybe is an autonomous, personalized job search and application agent that manages the entire job-search lifecycle.

Instead of manually browsing job boards, evaluating hundreds of listings, researching companies, tailoring resumes, drafting cold emails and maintaining spreadsheets, users delegate the workflow to HireMeMaybe.

The platform discovers relevant opportunities, evaluates them against individual preferences and constraints, researches companies and hiring teams, prepares personalized applications, facilitates outreach and maintains a centralized application tracker.

**Core philosophy:**

Don't make users search for jobs. Find the jobs they should be applying to.

HireMeMaybe should operate as a personal recruiting assistant that understands the user's professional background, career goals, preferences and deal-breakers.

It should not simply find jobs. It should identify which opportunities are genuinely worth pursuing.

# 2. The Problem

Job searching is fragmented and unnecessarily time-consuming.

A typical applicant must:

1. Search multiple job boards and company career pages.
2. Identify relevant opportunities.
3. Read and evaluate individual job descriptions.
4. Check eligibility and compensation.
5. Research companies and their products.
6. Find founders, recruiters and hiring managers.
7. Tailor resumes for individual openings.
8. Write cover letters and application answers.
9. Draft cold emails and LinkedIn messages.
10. Submit applications.
11. Track applications and follow-ups.
12. Remember deadlines, interviews and responses.

Most existing tools address only one or two of these activities.

HireMeMaybe aims to connect the entire workflow into one intelligent system.

# 3. Target Users

### Primary users

- University students looking for internships.
- Recent graduates seeking full-time roles.
- Software engineers looking for new opportunities.
- People applying to early-stage startups.
- Candidates conducting international job searches.

### Secondary users

- Experienced professionals changing industries.
- Freelancers looking for contract opportunities.
- Candidates applying to remote positions.
- People managing large volumes of applications.

### Initial target market

Students and early-career technical professionals seeking internships and entry-level software engineering, AI and related technology roles.

The initial product should be particularly useful for candidates applying to startups and smaller technology companies.

# 4. Core Product Modules

The product consists of six interconnected systems.

## Module 01: Opportunity Discovery Engine

**Purpose:** Find job openings across multiple sources.

Potential sources:

- Company career pages.
- YC Work at a Startup.
- Wellfound.
- Greenhouse-hosted job boards.
- Lever-hosted job boards.
- Other startup job boards.
- Permitted LinkedIn integrations and accessible listings.
- Public company recruitment pages.

### Features

1. Multi-source job discovery.
2. Automated job listing ingestion.
3. Job description extraction.
4. Duplicate listing detection.
5. Expired listing detection.
6. Job ID extraction.
7. Application URL collection.
8. Publication date and listing freshness tracking.
9. Location and compensation extraction.
10. Continuous opportunity monitoring.

Every job should be stored as a structured record.

Example:

- Company: Example AI
- Position: Software Engineering Intern
- Location: San Francisco / Remote
- Compensation: $5,000/month
- Employment type: Internship
- Duration: 3 months
- Job ID: SWE-2027-104
- Source: Company career page
- Application URL: Original listing URL
- Date discovered: Timestamp
- Last verified: Timestamp

The platform must preserve the original source and listing URL.

## Module 02: Personal Intelligence & Job Matching Engine

**Purpose:** Understand the user and identify the opportunities that are genuinely relevant to them.

This is one of the most important parts of HireMeMaybe.

### Personal profile

Users create a professional profile containing:

- Resume and work experience.
- Education.
- Technical skills.
- Projects.
- Certifications.
- Previous internships.
- Preferred job titles.
- Career interests.
- Geographic preferences.
- Compensation expectations.
- Employment preferences.

### Personal constraints

Users should be able to define both hard constraints and soft preferences.

Examples:

**Location**
- Preferred countries.
- Preferred cities.
- Remote, hybrid or onsite.
- Willingness to relocate.
- Work authorization requirements.

**Compensation**
- Minimum fixed stipend.
- Maximum acceptable variable-pay proportion.
- Minimum total compensation.
- Paid versus unpaid opportunities.

**Industry**
- Industries they prefer.
- Industries they want to avoid.
- Specific company categories they do not wish to work for.

**Role**
- Preferred job functions.
- Technologies and skills of interest.
- Roles they do not want.
- Internship versus full-time preferences.
- Research versus engineering roles.

**Company**
- Startup versus established company.
- Company size.
- Funding stage.
- PPO opportunities.
- International versus domestic companies.

### Hard constraints versus soft preferences

This distinction is essential.

Hard constraints are non-negotiable.

For example:
- Exclude fintech.
- Exclude unpaid internships.
- Exclude roles with unacceptable variable compensation.
- Exclude locations the user cannot work in.

Soft preferences affect ranking rather than eligibility.

For example:
- Prefer AI startups.
- Prefer early-stage companies.
- Prefer opportunities with PPO potential.
- Prefer companies using Python and FastAPI.

A job violating a hard constraint should be filtered out, not merely given a lower score.

### Job compatibility scoring

Every eligible opportunity receives a compatibility score.

Proposed initial scoring model:

| Dimension | Weight |
|---|---:|
| Technical skill match | 25% |
| Experience and eligibility | 20% |
| Compensation | 15% |
| Location preference | 10% |
| Industry preference | 10% |
| Role preference | 10% |
| Career growth and PPO potential | 10% |
| Total | 100% |

Weights should be configurable.

Each recommendation should include:

- Overall compatibility score.
- Individual dimension scores.
- Positive matching factors.
- Missing qualifications.
- Potential concerns.
- Hard-constraint validation.
- Explanation of why the job was ranked there.

The system should distinguish between verified facts and unknown information.

For example, PPO availability should not be assumed simply because a company offers internships.

### Opportunity ranking

Jobs are divided into:

1. Excellent matches.
2. Strong matches.
3. Potential matches.
4. Low-priority matches.
5. Ineligible opportunities.

Users can filter, sort and explore the results.

# Module 03: Company Intelligence Agent

**Purpose:** Research companies before the user applies.

When a user selects a job, HireMeMaybe initiates a company research workflow.

### Research sources

- Official company website.
- Product pages.
- Company About page.
- Public announcements.
- Company blog.
- Publicly available funding information.
- Public founder profiles.
- Public recruiter and hiring manager profiles.
- Public LinkedIn information where access is permitted.

### Information to collect

**Company intelligence**
- What the company builds.
- Its product and business model.
- Target customers.
- Industry and market.
- Company size.
- Funding stage, when verifiable.
- Recent developments.
- Technology stack, when publicly documented.

**Founder intelligence**
- Founder names.
- Professional background.
- Previous companies.
- Public professional experience.
- Relevant interests and company-building history.

**Recruitment intelligence**
- Relevant recruiter or hiring manager.
- Public professional profile.
- Relevant hiring contact information.
- Whether the company has a dedicated recruitment team.

### Output: Company Intelligence Brief

Each researched opportunity receives a report containing:

1. Company overview.
2. Product overview.
3. Business model.
4. Company stage and size.
5. Relevant founders and leadership.
6. Relevant hiring contacts.
7. Why the candidate might be a good fit.
8. Potential concerns.
9. Recommended outreach strategy.
10. Source links and research timestamps.

The system should never invent contact information or present unverified information as fact.

# Module 04: Application Intelligence Agent

**Purpose:** Generate customized application materials for every opportunity.

The system compares the user's professional profile against the selected job description.

### Resume intelligence

- Extract resume information.
- Parse education and experience.
- Identify technical skills.
- Understand project descriptions.
- Identify relevant accomplishments.
- Maintain a structured master candidate profile.

### Resume tailoring

For each job:

1. Parse the job description.
2. Identify required qualifications.
3. Identify preferred qualifications.
4. Match relevant projects and experiences.
5. Rank relevant resume content.
6. Suggest changes to bullet points.
7. Generate a tailored resume.
8. Preserve factual accuracy.

The system must never invent skills, employment history, projects, certifications or achievements.

Every tailored resume should be traceable to the original candidate profile.

### Additional application materials

Generate:

- Cover letters.
- Application form responses.
- Why this company?
- Why this role?
- Relevant project explanations.
- Professional summaries.
- Recruiter introductions.
- Custom application answers.

Each artifact should be saved against its corresponding job ID.

# Module 05: Outreach & Application Agent

**Purpose:** Prepare and facilitate the actual application process.

### Email generation

Generate personalized emails for:

- Founders.
- Hiring managers.
- Recruiters.
- HR representatives.
- Engineering managers.

Each email should consider:

- Company background.
- Job description.
- Relevant candidate experience.
- Why the candidate is interested.
- Why the candidate could contribute.
- Appropriate tone and length.

### LinkedIn outreach

Generate:

- Connection requests.
- Personalized introductions.
- Recruiter messages.
- Founder messages.
- Follow-up messages.

Messages should be tailored to the recipient and should not falsely imply an existing relationship.

### Application execution

Where supported, the platform can:

- Open the original application page.
- Populate supported application fields.
- Attach the correct tailored resume.
- Prepare answers.
- Submit the application after explicit user approval.

For email outreach, integrate with Gmail or other supported email providers.

For browser-based applications, use permitted automation and preserve a human approval step.

No application or message should be sent without the user's explicit authorization.

# Module 06: Application CRM & Tracker

**Purpose:** Maintain a centralized record of the entire job-search process.

Every opportunity should be logged, whether the user applies through HireMeMaybe or manually.

### Application database fields

| Field | Description |
|---|---|
| Company | Company name |
| Position | Job title |
| Job ID | Original job identifier |
| Job URL | Original listing |
| Location | City / country / remote |
| Compensation | Fixed and variable pay |
| Date discovered | Discovery timestamp |
| Date applied | Submission date |
| Resume version | Resume used |
| Recruiter | Relevant contact |
| Outreach | Email / LinkedIn message |
| Application status | Current stage |
| Follow-up date | Next action |
| Interview date | Scheduled interview |
| Notes | Personal observations |
| Outcome | Rejected / offer / pending |

### Application statuses

- Discovered.
- Shortlisted.
- Researching.
- Application prepared.
- Awaiting approval.
- Applied.
- Recruiter contacted.
- Follow-up due.
- Interview scheduled.
- Assessment.
- Offer received.
- Rejected.
- Withdrawn.

### Integrations

- Native HireMeMaybe application dashboard.
- CSV export.
- Google Sheets integration.
- Notion integration.

The native tracker should be the source of truth, with external tools acting as optional synchronization destinations.

# 5. AI Architecture

HireMeMaybe should use a coordinated multi-agent architecture controlled by deterministic workflows.

The objective is not to have one enormous LLM prompt perform everything.

Each agent should have a defined responsibility, input schema, output schema and evaluation criteria.

### Agent 1: Job Discovery Agent

Responsibilities:
- Search configured job sources.
- Retrieve listings.
- Extract structured information.
- Deduplicate opportunities.
- Detect expired listings.

### Agent 2: Eligibility & Matching Agent

Responsibilities:
- Evaluate hard constraints.
- Calculate compatibility scores.
- Identify skill matches.
- Identify missing qualifications.
- Explain rankings.

Important: Hard constraints should be enforced through deterministic code rather than relying solely on LLM judgment.

### Agent 3: Company Research Agent

Responsibilities:
- Research company websites.
- Retrieve permitted public information.
- Identify founders and hiring contacts.
- Build company intelligence briefs.
- Cite supporting sources.

### Agent 4: Resume Intelligence Agent

Responsibilities:
- Parse the master resume.
- Match experience against job requirements.
- Select relevant projects.
- Generate tailored resumes.
- Preserve factual consistency.

### Agent 5: Outreach Agent

Responsibilities:
- Draft emails.
- Generate LinkedIn messages.
- Create follow-up suggestions.
- Prepare application answers.

### Agent 6: Application Execution Agent

Responsibilities:
- Populate supported application forms.
- Attach approved documents.
- Submit authorized applications.
- Record submission confirmations.

This agent must operate under explicit approval controls.

### Agent 7: Tracking Agent

Responsibilities:
- Update application statuses.
- Synchronize external trackers.
- Detect upcoming follow-ups.
- Maintain application history.
- Generate progress summaries.

# 6. Proposed Technical Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js + React + TypeScript |
| Styling | Tailwind CSS + shadcn/ui |
| Backend | Python + FastAPI |
| Agent orchestration | LangGraph |
| LLM | Claude API |
| Secondary LLM | Gemini API |
| Embeddings | Sentence Transformers |
| Database | PostgreSQL |
| Vector search | pgvector |
| Background jobs | Celery |
| Message broker | Redis |
| Browser automation | Playwright |
| Web extraction | BeautifulSoup |
| Document processing | PyMuPDF / python-docx |
| Authentication | Supabase Auth or equivalent |
| Deployment | AWS |
| Containers | Docker + Docker Compose |
| CI/CD | GitHub Actions |

The architecture should remain modular so that individual model providers and integrations can be replaced without rewriting the application.

# 7. High-Level System Architecture

USER PROFILE
- Resume.
- Education.
- Experience.
- Skills.
- Career preferences.
- Hard constraints.
- Soft preferences.

↓

JOB DISCOVERY PIPELINE
- Source connectors.
- Listing ingestion.
- Extraction.
- Normalization.
- Deduplication.

↓

ELIGIBILITY ENGINE
- Hard constraint validation.
- Ineligible listing removal.

↓

MATCHING ENGINE
- Skill matching.
- Experience matching.
- Compensation scoring.
- Location scoring.
- Preference scoring.

↓

COMPANY RESEARCH AGENT
- Company website.
- Product intelligence.
- Founder research.
- Hiring contact discovery.

↓

APPLICATION INTELLIGENCE
- Resume tailoring.
- Cover letter generation.
- Application answers.

↓

OUTREACH & EXECUTION
- Email drafts.
- LinkedIn drafts.
- Application preparation.
- Human approval.
- Authorized submission.

↓

APPLICATION CRM
- Application records.
- Status tracking.
- Follow-up reminders.
- Analytics.

# 8. Product Interface

The proposed application should have the following primary sections.

### 1. Dashboard

A centralized overview of the job search.

Display:
- New opportunities.
- Top matches.
- Applications submitted.
- Interviews scheduled.
- Follow-ups due.
- Application conversion metrics.

### 2. Discover

The main job discovery interface.

Features:
- Search and filtering.
- Compatibility scores.
- Compensation information.
- Eligibility status.
- Company information.
- Save and shortlist actions.

### 3. My Profile

Manage:
- Resume.
- Professional background.
- Skills.
- Experience.
- Career preferences.
- Hard constraints.
- Soft preferences.

### 4. Company Intelligence

Explore company research reports, founder information and recruitment contacts.

### 5. Application Studio

Generate and review:
- Tailored resumes.
- Cover letters.
- Application answers.
- Emails.
- LinkedIn messages.

### 6. Application Tracker

A Kanban-style application pipeline with detailed records and follow-up dates.

### 7. Settings & Integrations

Manage:
- Email integration.
- Notion integration.
- Google Sheets integration.
- Job source preferences.
- Notification preferences.
- Data permissions.

# 9. MVP Scope

The complete product is ambitious. Development should happen in stages.

### MVP 1: Discovery + Matching + Tracking

The first usable version should include:

1. User profile creation.
2. Resume upload and parsing.
3. Personal preference configuration.
4. Job discovery from a few supported sources.
5. Job description extraction.
6. Hard constraint filtering.
7. Compatibility scoring.
8. Ranked opportunity dashboard.
9. Save and shortlist functionality.
10. Native application tracker.

**Success criterion:** A user can configure their profile, discover real opportunities, identify relevant jobs and maintain an organized application pipeline.

### MVP 2: Company Intelligence

Add:

1. Company website research.
2. Product and business model extraction.
3. Founder research.
4. Hiring contact discovery.
5. Company intelligence briefs.
6. Source attribution.

**Success criterion:** Selecting a job produces a useful, evidence-backed company research report.

### MVP 3: Application Intelligence

Add:

1. Master resume parsing.
2. Job-specific resume tailoring.
3. Cover letter generation.
4. Application answer generation.
5. Version management.
6. Factual consistency validation.

**Success criterion:** A user can generate a customized, accurate application package for any shortlisted job.

### MVP 4: Outreach & Execution

Add:

1. Gmail integration.
2. Email generation.
3. LinkedIn message generation.
4. Follow-up scheduling.
5. Supported application form automation.
6. Explicit submission approval.
7. Automatic CRM updates after confirmed submission.

**Success criterion:** A user can prepare and authorize an end-to-end application workflow from one interface.

### MVP 5: Advanced Intelligence

Future features:

- Continuous job monitoring.
- Personalized opportunity alerts.
- Automatic job discovery schedules.
- Application performance analytics.
- Resume effectiveness analysis.
- Interview preparation.
- Follow-up recommendations.
- Company watchlists.
- Opportunity trend analysis.

# 10. Privacy, Security & Responsible Automation

HireMeMaybe handles sensitive professional information, including resumes, employment history, contact details and application records.

Security must be part of the initial architecture.

Requirements:

- Secure authentication.
- Encrypted data storage.
- Secure handling of API keys.
- User-controlled document access.
- Limited retention of unnecessary personal data.
- Explicit email and application submission approval.
- Audit logs for external actions.
- Clear source attribution.
- Compliance with applicable website terms and privacy requirements.

The platform should use official APIs, permitted integrations and publicly accessible information where allowed.

It must not bypass anti-bot mechanisms, access restricted accounts or collect private personal information.

Every external action must be traceable and reversible where technically possible.

# 11. Success Metrics

The product should measure actual user value, not just the number of AI calls.

### Discovery metrics
- Number of relevant jobs discovered.
- Percentage of duplicate listings.
- Percentage of expired listings.
- Discovery-to-shortlist conversion.

### Matching metrics
- Ranking accuracy.
- User acceptance rate of recommendations.
- Hard-constraint violation rate.
- Percentage of recommendations with complete evidence.

### Application metrics
- Time saved per application.
- Number of tailored application packages generated.
- Number of applications submitted.
- Application-to-interview conversion.

### Product metrics
- Weekly active users.
- Repeat usage.
- Applications managed per user.
- User retention.
- Time saved compared with manual job searching.

# 12. Potential Business Model

Potential future monetization:

**Free**
- Limited job discovery.
- Basic matching.
- Basic application tracker.

**Pro**
- Higher discovery limits.
- Advanced personalized matching.
- Company intelligence.
- Resume tailoring.
- Outreach generation.
- Application analytics.

**Premium**
- Advanced automation.
- Continuous monitoring.
- Multiple resume profiles.
- Advanced integrations.
- More extensive research workflows.

Pricing should be determined after testing willingness to pay.

# 13. Differentiation

HireMeMaybe should not position itself as another job board or resume generator.

Its differentiation is the integration of:

1. Personalized opportunity discovery.
2. Hard-constraint-aware matching.
3. Company and hiring-team intelligence.
4. Job-specific application generation.
5. Outreach preparation.
6. Approved application execution.
7. Centralized application management.

The central differentiator is that the product understands the individual candidate and manages the entire workflow around them.

# 14. Development Roadmap

Proposed development order:

1. Product requirements and architecture.
2. Database schema.
3. User authentication and profile.
4. Resume parsing.
5. Job source integrations.
6. Job ingestion pipeline.
7. Eligibility engine.
8. Matching and ranking engine.
9. Discovery dashboard.
10. Application tracker.
11. Company research agent.
12. Resume tailoring pipeline.
13. Outreach generation.
14. Email integration.
15. Browser automation.
16. Dockerization.
17. Cloud deployment.
18. Testing, documentation and production hardening.

The first priority is a reliable discovery and matching engine, not autonomous application submission.

# 15. Final Product Definition

**HireMeMaybe is a personalized AI recruiting agent that discovers relevant opportunities, evaluates them against individual career preferences, researches companies, generates tailored applications and facilitates the application process while maintaining a complete record of every opportunity.**

The long-term ambition is to turn job searching from a fragmented, manual process into a coordinated, intelligent workflow.

**Product philosophy:**

Find the right opportunities. Know why they're right. Make applying easier. Keep everything organized.

---

**Project identity:** HireMeMaybe  
**Domain:** hirememaybe.com (availability and trademark status not yet verified)  
**Tagline:** Your job search, on autopilot. (Almost.)  
**Primary category:** AI agents / Career technology / Recruiting automation  
**Initial target:** Students and early-career technology professionals  
**Development priority:** Discovery → Matching → Tracking → Research → Application generation → Approved execution.
