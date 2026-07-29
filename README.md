# JobHunter AI

An AI agent that reads your resume + preferences, searches the internet for matching jobs,
ranks them by real fit, and helps you tailor applications and prep for interviews.

See [plan.md](plan.md) for the full architecture and phased roadmap, and
**[DEPLOY.md](DEPLOY.md)** to ship it live for **free**.

## Two ways to run it

- **Streamlit** (simplest, and the free-deploy target): one command, one file.
  ```bash
  pip install -r requirements.txt
  streamlit run streamlit_app.py     # http://localhost:8501
  ```
  The Streamlit UI reuses the same Python backend directly. Runs on SQLite locally;
  set `DATABASE_URL` (Neon) in `.streamlit/secrets.toml` for a hosted DB.
- **Next.js + FastAPI** (the polished web app): see "Run it" below.

## Status

**Phases 0–6 — done.**
- **Phase 0/1:** resume upload (PDF/DOCX) → deterministic parse → editable profile + preferences; Next.js upload + profile pages; Postgres (pgvector-ready) + Redis via Docker.
- **Phase 2:** pluggable job-source connectors with dedup + idempotent storage, a `/jobs/search` + `/jobs` API, and a jobs search UI. Ships with a **mock connector** so it runs with zero keys, plus a real **Adzuna** connector that routes by the location you enter.
- **Phase 3 — matching engine:** local embeddings → cosine recall → reranker producing a fit score, a one-line "why", matched skills, and skill gaps. `/match/run` + `/match` API and a Matches UI. Result caching (keyed on resume hash) and a daily LLM budget guard are built in.
- **Phase 4 — application assistance + tracker:** save a match to a Kanban **Tracker** (Saved → Applied → Interviewing → Offer → Rejected → Closed) with per-card notes and an auto-recorded timeline. Per job, generate a **JD-tailored résumé + cover letter** with a deterministic ATS keyword-coverage score. `/applications` (+ `/board`, `/{id}/docs`) API and a Tracker UI.
- **Phase 5 — automation & notifications:** **Saved searches** (keywords + target **company boards**) you can run on demand or nightly. A **digest** run ingests fresh jobs from the aggregators *and* public **Greenhouse / Lever / Ashby** boards, scores them through the funnel, and records a **morning digest of new high-fit jobs** (in-app; optional email). `/searches` + `/digests` API, Searches + Digests UIs, and a `python -m app.workers.scheduled` cron entrypoint.
- **Phase 6 — interview prep & analytics:** per-card **interview prep** — a posting-grounded **company brief** and **likely questions** with talking points mapped to your real overlap (truthful; free heuristic or Claude). An **Analytics** page/API computes the application **funnel + response / interview / offer rates** from the tracker (pure, no LLM). Prep flows through the same `/applications/{id}/docs` endpoint; `/analytics/funnel` powers the dashboard.

### Truthful, cost-aware document generation
- **Zero keys → truthful templates.** Without an Anthropic key, docs are assembled purely from your profile facts (skills reordered so JD-relevant ones lead) — it never invents employers, titles, or skills.
- **With a key → Claude Sonnet**, on demand only, with prompt caching on your resume and guarded by the same daily budget cap as the reranker (falls back to the template generator when the cap is hit). Set `GENERATION_MODEL` / pricing in config to tune.

### The matching cost funnel
- **Recall is free.** A built-in numpy **hashing embedder** ranks jobs against your resume with zero heavy deps. Want true semantic recall? `pip install -r apps/api/requirements-ml.txt` (pulls torch) and it auto-upgrades to sentence-transformers.
- **Rerank is heuristic by default (also free)** — skill overlap + recall. Add an **Anthropic key** and it upgrades to a **Claude Haiku** rerank (better scores + explanations), guarded by a per-day budget cap.

### Enabling the Claude reranker (optional)
Put your key in `.env`:
```
ANTHROPIC_API_KEY=sk-ant-...
```
Restart the API. `/match/run` then uses Haiku (with prompt caching on your resume) until the daily
`DAILY_LLM_BUDGET_USD` cap is hit, at which point it transparently falls back to the heuristic scorer.

### Job sources — real listings with zero keys
Searches fan out to **free key-less APIs out of the box** — **Remotive**, **Jobicy**, and
**Arbeitnow** — so a fresh deploy fetches real postings with no configuration
(`ENABLE_FREE_SOURCES=true` by default). A failing source is skipped and reported, never fatal.

For broader, location-specific coverage add **Adzuna** (free at https://developer.adzuna.com/):
```
ADZUNA_APP_ID=your_id
ADZUNA_APP_KEY=your_key
```
Results are deduped across sources (same role + company collapses; keyed sources win ties).

## Run it

### Option A — Docker (everything)

```bash
cp .env.example .env
docker compose up --build
```

- Web: http://localhost:3000
- API docs: http://localhost:8000/docs

### Option B — Local, no Docker (quick backend check)

```bash
cd apps/api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# SQLite = zero-setup smoke test:
DATABASE_URL="sqlite:///./dev.db" uvicorn app.main:app --reload
```

Then in another terminal:

```bash
cd apps/web
npm install
npm run dev
```

## Tests

```bash
cd apps/api
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

## Layout

```
apps/api/   FastAPI backend (routers, models, services, connectors, ai, workers)
apps/web/   Next.js frontend (App Router + Tailwind)
plan.md     Architecture & roadmap
```

### Company boards & scheduled digests
- **Target companies** are polled straight from public JSON boards — add them to a saved search as
  `greenhouse:stripe`, `lever:netflix`, `ashby:ramp`. Freshest data, no ToS risk, no keys.
- **Scheduling:** run `python -m app.workers.scheduled` (wire it to cron or Celery beat) to run every
  saved search and print/email the digest — a morning brief without opening the app.
- **Email is opt-in.** Digests always land in-app; set `EMAIL_ENABLED=true` + SMTP in `.env` to also
  receive them by email. Nothing is sent unless you configure it.

## Next up (Phase 7)

Advanced: multiple resume/profile variants ("Backend" vs "ML" targeting), feedback-learned ranking
(thumbs up/down retrains weights), networking/referral paths, and a mock-interview chat.
# Job-finder
# Job-hunter
