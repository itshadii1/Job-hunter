# JobHunter AI — Architecture & Build Plan

> An AI agent that reads a user's resume + preferences, searches the internet for matching jobs, ranks them by real fit, and helps the user tailor applications, track them, and prep for interviews.

**Status:** Planning · **Owner:** Hadi · **Last updated:** 2026-07-18

**Decisions locked (2026-07-18):** ① v1 is **single-user / local-first** (data model stays multi-tenant-ready for later). ② Stack is **Next.js frontend + FastAPI backend**. ③ Job-source geography is **driven dynamically by the location the user enters** — connectors switch country/region per search rather than being hardwired.

---

## 0. Read this first — honest constraints

Building this well means being clear-eyed about three things up front:

1. **Legality / Terms of Service.** Scraping LinkedIn and Indeed directly violates their ToS and can get *your users'* accounts banned and expose you to legal risk (see *hiQ v. LinkedIn*). **We do not scrape login-walled sites.** We build on legitimate job-board **APIs** and **public** company career-page APIs (Greenhouse/Lever/Ashby), plus licensed aggregators. This is a feature, not a limitation — it keeps the product shippable and defensible.
2. **"Auto-apply" is human-in-the-loop, always.** Fully autonomous mass-applying is both against most boards' ToS and a great way to torch a candidate's reputation. Our agent *prepares* everything (tailored resume, cover letter, answers) and the user approves each submission. This is also a legal/safety requirement on my side — I won't automate form submissions without a human confirmation gate.
3. **Cost discipline is designed in, not bolted on.** With limited Claude credits, the architecture uses a **cheap-filter → expensive-LLM** funnel: free local embeddings do the heavy lifting on thousands of jobs; Claude only touches the shortlist. Everything is cached. Details in §6.

---

## 1. Vision & scope

**One-liner:** Paste your resume, say what you want, and wake up to a ranked shortlist of *real* matching jobs — each with a fit explanation, a tailored resume, and a draft cover letter, one click from applying.

**Who it's for (v1):** An individual job seeker (single-tenant-per-user SaaS). "Enterprise-level" here means *enterprise-grade engineering* — clean architecture, background workers, observability, multi-tenant-ready data model — not necessarily selling to enterprises on day one.

**Explicit non-goals (v1):** No scraping of auth-walled sites, no fully autonomous applying, no recruiter-side/ATS product, no mobile-native app (responsive web only).

---

## 2. Personas & core journeys

**Persona A — Active seeker:** wants volume + quality fast; values tailored docs and a tracker.
**Persona B — Passive seeker:** wants a weekly digest of only high-fit roles; low effort.
**Persona C — Career switcher:** wants gap analysis and roles adjacent to current skills.

**Golden path:**
1. Sign up → upload resume → confirm parsed profile → set preferences (role, location, remote, salary, seniority).
2. Agent runs a search across sources → dedupes → scores fit → returns a ranked shortlist with explanations.
3. User opens a job → sees fit breakdown + skill gaps → clicks "Tailor" → gets an ATS-optimized resume + cover letter draft.
4. User applies (assisted), job moves into the tracker.
5. Recurring: nightly search → morning digest of new high-fit jobs → interview prep when a job hits "Interviewing".

---

## 3. Feature catalog

Tagged **[MVP]** (Phases 1–4), **[V2]** (Phases 5–6), **[Later]** (Phase 7+).

### 3.1 Profile & resume
- **[MVP]** Resume upload (PDF/DOCX) → structured parse (skills, roles, dates, education, seniority signal).
- **[MVP]** Editable profile + job preferences (roles, locations, remote/hybrid/onsite, salary floor, seniority, industries, visa/sponsorship, relocation).
- **[V2]** Multiple resume/profile variants ("Backend" vs "ML" targeting).
- **[Later]** Resume builder from scratch; LinkedIn PDF import.

### 3.2 Job discovery & aggregation
- **[MVP]** Multi-source search via legitimate APIs (see §7).
- **[MVP]** Deduplication of the same role across sources.
- **[MVP]** Freshness filter + source attribution + original apply link.
- **[V2]** Company career-page watchers (Greenhouse/Lever/Ashby boards for target companies).
- **[V2]** Saved searches with alerts.
- **[Later]** Salary enrichment / company ratings enrichment.

### 3.3 AI matching & ranking (the core)
- **[MVP]** Semantic fit score (resume ↔ JD) with a plain-English "why it matches / why it might not."
- **[MVP]** Skill-gap analysis (must-haves you're missing).
- **[MVP]** Ranked shortlist with adjustable weights (relevance / recency / salary).
- **[V2]** "Stretch vs safe" classification; seniority-fit check.
- **[Later]** Learn from user feedback (thumbs up/down retrains ranking weights).

### 3.4 Application assistance
- **[MVP]** ATS-optimized, JD-tailored resume generation (keeps facts truthful — no fabrication).
- **[MVP]** Cover letter draft per job.
- **[V2]** Screening-question answer drafts; resume-vs-JD ATS score.
- **[V2]** Assisted apply (browser automation that pre-fills, **user confirms submit**).
- **[Later]** Application autofill browser extension.

### 3.5 Application tracker
- **[MVP]** Kanban: Saved → Applied → Interviewing → Offer → Rejected/Closed.
- **[MVP]** Per-job notes, timeline, documents used.
- **[V2]** Follow-up reminders; status-change nudges.

### 3.6 Automation & notifications
- **[V2]** Scheduled nightly/weekly searches (cron worker).
- **[V2]** Email digest of new high-fit jobs; in-app notifications.
- **[Later]** Push notifications; Slack/Telegram digest.

### 3.7 Interview prep
- **[V2]** Company research brief (from public sources) per job.
- **[V2]** Likely questions from the JD; talking points mapped to the user's experience.
- **[Later]** Mock interview chat; salary-negotiation coach.

### 3.8 Analytics
- **[V2]** Application funnel + response-rate tracking.
- **[Later]** Market insights (in-demand skills, salary benchmarks), resume A/B testing.

### 3.9 Networking
- **[Later]** Find referral paths / recruiters; outreach templates (compose-only, user sends).

---

## 4. System architecture

```mermaid
flowchart TB
    subgraph Client
      UI[Next.js Web App<br/>React + Tailwind + shadcn/ui]
    end

    subgraph API[Backend API — FastAPI]
      Auth[Auth / Sessions]
      Profile[Profile & Resume Service]
      Search[Search Orchestrator]
      Match[Matching & Ranking Service]
      Docs[Doc Generation Service]
      Tracker[Application Tracker]
    end

    subgraph Workers[Background Workers — Celery/RQ]
      Ingest[Job Ingestion Jobs]
      Score[Batch Scoring Jobs]
      Cron[Scheduled Searches]
      Notify[Digest / Notifications]
    end

    subgraph Data
      PG[(PostgreSQL + pgvector)]
      Redis[(Redis — cache + queue)]
      Blob[(Object storage — resumes)]
    end

    subgraph External
      Boards[Job-board APIs<br/>Adzuna, JSearch, Remotive, USAJobs…]
      ATS[Greenhouse / Lever / Ashby public boards]
      Claude[Claude API<br/>Haiku / Sonnet / Opus]
      Embed[Local embeddings<br/>sentence-transformers]
      Mail[Email provider]
    end

    UI --> Auth & Profile & Search & Match & Docs & Tracker
    Search --> Ingest
    Ingest --> Boards & ATS
    Ingest --> PG
    Score --> Embed & Claude & PG
    Cron --> Ingest & Score
    Notify --> Mail
    API --> PG & Redis & Blob
    Match --> Claude & Embed
    Docs --> Claude
    Workers --> Redis
```

**Why this shape:**
- **Next.js frontend + FastAPI backend.** You already work in FastAPI (Namaaz tracker) — reuse that muscle. Next.js gives a fast, modern UI and easy deploys.
- **Postgres + pgvector = one database** for relational data *and* vector search. No separate vector DB to run/pay for.
- **Redis** doubles as cache and the job-queue broker.
- **Background workers** keep the request path fast: searching, scraping company boards, and batch-scoring never block the UI.

---

## 5. Data model (core entities)

```
User ─┬─ Profile (1:1)          # parsed structured resume + preferences
      ├─ ResumeFile (1:N)       # raw uploads in blob storage
      ├─ SavedSearch (1:N)      # role/location/filters + schedule
      └─ Application (1:N)      # tracker card

Job ──┬─ JobSource (N:1)        # which board it came from
      ├─ Company (N:1)
      └─ JobEmbedding (1:1)     # pgvector column

MatchResult (User × Job)        # fit score, explanation, gaps, computed_at
GeneratedDoc (Application 1:N)  # tailored resume / cover letter versions
Event / Notification            # timeline + digests
```

Key indexes: `Job(source_id, external_id)` unique for dedup; pgvector HNSW index on `JobEmbedding`; `MatchResult(user_id, score desc)`.

---

## 6. AI/ML design — the matching engine (and cost strategy)

This is where the product lives or dies, and where credits get burned. The pipeline is a **funnel** so Claude only ever sees a tiny, pre-filtered set.

**Stage 1 — Ingest & normalize (no LLM).** Pull jobs from APIs, normalize to a common schema, dedup by (title + company + location) fuzzy hash. Cheap, cached.

**Stage 2 — Vector recall (free, local).** Embed each JD once with a **local `sentence-transformers` model** (e.g. `bge-small-en` / `all-MiniLM-L6-v2`) — **$0 per job**, runs on CPU. Embed the resume once. Cosine similarity in pgvector shortlists the top ~30–50 jobs. Embeddings are stored, so we never re-embed a job.

**Stage 3 — Lightweight rerank (Haiku, batched).** For the shortlist only, one **Claude Haiku 4.5** call scores fit and extracts skill gaps. Cheap model, small candidate set, **Batch API** for the nightly runs (50% cheaper, non-realtime is fine for digests).

**Stage 4 — Rich generation (Sonnet, on demand).** Tailored resume + cover letter + detailed fit explanation use **Claude Sonnet 5**, and *only when the user asks* for a specific job. Opus 4.8 reserved for cases that genuinely need deeper reasoning.

**Cost guardrails baked in:**
- **Prompt caching** on the big static context (the user's resume, system instructions) across all per-job calls in a run — this is the single biggest saver when scoring many jobs against one resume.
- **Local embeddings** → the thousands-of-jobs step costs nothing.
- **Batch API** for scheduled/overnight scoring.
- **Model tiering:** Haiku for extract/classify/screen, Sonnet for user-facing generation, Opus only when needed.
- **Cache everything with a content hash:** JD → parse, JD → embedding, (resume_hash × jd_hash) → match result, company → research brief. Recompute only on change.
- **Per-user daily budget cap** with a hard stop + graceful "you've hit today's AI limit" state.

> Anthropic model IDs for reference: `claude-haiku-4-5-20251001`, `claude-sonnet-5`, `claude-opus-4-8`. We'll confirm exact pricing against the docs when we wire up the client, not from memory.

**Truthfulness rule for generation:** tailoring rewrites and reframes real experience to match a JD's language; it **never invents** employers, titles, dates, or skills. This is a product-integrity guardrail, enforced in the prompt and surfaced to the user.

---

## 7. Job data sources — strategy

**Tier 1 — Free/legit APIs (start here):**
- **Adzuna** — global aggregator, generous free tier.
- **JSearch (RapidAPI)** — aggregates Google-for-Jobs coverage (incl. LinkedIn/Indeed listings) *via a licensed API*, freemium.
- **Remotive**, **Arbeitnow**, **The Muse**, **Reed (UK)**, **USAJobs (US gov)** — all free, remote/regional coverage.

**Tier 2 — Public company boards (huge value, fully legal):**
- **Greenhouse**, **Lever**, **Ashby** expose **public JSON endpoints** per company board. For a user's target companies, we poll these directly — freshest, cleanest data, no ToS issue.

**Tier 3 — Paid, add if budget allows:**
- **SerpAPI Google Jobs** for broad coverage.

**Hard no:** direct scraping of LinkedIn/Indeed/Glassdoor behind auth. Not worth the legal and account-ban risk.

**Geography is dynamic.** The user's entered location drives which connectors run: Adzuna (supports ~20 countries via a `country` param) and JSearch are global and act as the always-on baseline; region-specific sources (USAJobs for US, Reed for UK, etc.) are activated only when the location falls in their coverage. A location→connector router decides the source set per search.

Design the ingestion layer as **pluggable connectors** (one interface, one adapter per source) so adding/removing a source is isolated and testable.

---

## 8. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | Next.js (App Router), TypeScript, Tailwind, shadcn/ui | Fast, modern, great DX |
| Backend | FastAPI (Python 3.12) | Reuses your FastAPI experience; best for AI/ML glue |
| DB | PostgreSQL 16 + pgvector | Relational + vector in one |
| Queue/cache | Redis + Celery (or RQ) | Background jobs + caching + rate-limit buffers |
| Embeddings | `sentence-transformers` (local) | $0/job; upgrade to Voyage later if needed |
| LLM | Claude (Anthropic API) | Your credits; Haiku/Sonnet/Opus tiering |
| Blob | S3-compatible (or local disk in dev) | Resume storage |
| Auth | Auth.js or Supabase Auth | Fast to stand up |
| Parsing | `pdfplumber` / `python-docx` + LLM cleanup | Robust resume extraction |
| Browser (assisted apply) | Playwright | Human-confirmed autofill only |
| Infra/dev | Docker Compose | One-command local stack |
| Observability | Structured logs + a cost/usage dashboard | Track spend per user/run |

---

## 9. Security, privacy & compliance

- Resumes are **PII** — encrypt at rest, scope every query by `user_id`, never log full resume text.
- Secrets (Anthropic key, board API keys) in env / secret manager — **never in the repo**.
- Per-user data export + delete (GDPR-friendly), since we hold sensitive personal data.
- Rate-limit and back off per external API; respect each source's ToS and caching rules.
- Assisted-apply always requires an explicit user confirmation before any form submits.

---

## 10. Phased roadmap

Each phase is independently demoable. **Walking skeleton first**, then depth.

### Phase 0 — Foundations *(scaffold)*
- Monorepo layout (§11), Docker Compose (Postgres+pgvector, Redis), FastAPI + Next.js hello-world, env/secrets handling, CI lint/test.
- **Done when:** `docker compose up` gives a running API + UI + DB, health check green.

### Phase 1 — Profile & resume ingestion
- Upload → parse → structured profile → editable preferences UI.
- **Done when:** a user uploads a real resume and sees an accurate, editable profile.

### Phase 2 — Job aggregation (walking skeleton of discovery)
- 1–2 connectors (Adzuna + one), normalize, dedup, store, list in UI with source links.
- **Done when:** a search returns real, deduped jobs for a role+location.

### Phase 3 — Matching & ranking engine *(the core)*
- Local embeddings + pgvector recall → Haiku rerank → fit score, explanation, skill gaps → ranked shortlist UI. Caching + budget cap wired in.
- **Done when:** shortlist is visibly better than keyword search and each job shows a credible "why."

### Phase 4 — Application assistance + tracker
- Tailored resume + cover letter (Sonnet), ATS score, Kanban tracker with notes/timeline.
- **Done when:** user goes job → tailored docs → tracked application end-to-end.

### Phase 5 — Automation & notifications
- Scheduled nightly search (Batch API scoring) + email digest of new high-fit jobs + saved searches/alerts + more connectors (Greenhouse/Lever/Ashby).
- **Done when:** user gets a useful morning digest without opening the app.

### Phase 6 — Interview prep & analytics
- Company brief, likely questions, funnel analytics, response-rate tracking.

### Phase 7 — Advanced
- Multiple resume variants, feedback-learned ranking, networking/referrals, browser extension, mock interview.

---

## 11. Repo structure (proposed)

```
Job hunting/
├── plan.md
├── docker-compose.yml
├── .env.example
├── apps/
│   ├── web/                 # Next.js frontend
│   └── api/                 # FastAPI backend
│       ├── app/
│       │   ├── routers/     # auth, profile, search, match, docs, tracker
│       │   ├── services/    # business logic
│       │   ├── connectors/  # one adapter per job source
│       │   ├── ai/          # claude client, prompts, caching, budget
│       │   ├── models/      # SQLAlchemy + pydantic schemas
│       │   └── workers/     # celery tasks: ingest, score, cron, notify
│       └── tests/
└── packages/
    └── shared/              # shared types/contracts if useful
```

---

## 12. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Claude spend runs away | Funnel + local embeddings + caching + Batch API + hard per-user daily cap |
| Job-board API limits / changes | Pluggable connectors, per-source rate limiting, cache, graceful degradation |
| Legal/ToS exposure | APIs + public boards only; no auth-walled scraping; human-confirmed apply |
| Resume parsing is messy | Deterministic extract + LLM cleanup + user confirms before use |
| Match quality feels generic | Show transparent fit breakdown + gaps; add feedback loop in Phase 7 |
| PII handling | Encrypt at rest, per-user scoping, export/delete, minimal logging |

---

## 13. Open decisions

**Resolved:** ① single-user/local-first · ② Next.js + FastAPI · ③ dynamic location-driven connectors.

**Still open (can decide later, don't block Phase 0):**
1. **Assisted apply appetite:** ship the Playwright human-confirmed autofill in v1, or defer to keep scope tight? *(Leaning defer — it's Phase 4+.)*

**Resolved since:**
2. **Hosting:** deploy on a **$0 stack — Vercel (web) + Render (API, Docker) + Neon (Postgres)**, with GitHub Actions cron for nightly digests. Runs on the free local funnel (no paid keys). See [DEPLOY.md](DEPLOY.md).

---

## 14. Suggested first move

Start **Phase 0 + a thin slice of Phase 1**: stand up the Docker stack and get resume-upload → parsed-profile working. It's the highest-signal, lowest-cost milestone and makes everything after it concrete. We spend ~zero credits until Phase 3, by design.
