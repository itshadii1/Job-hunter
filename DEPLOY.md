# Deploying JobHunter AI — free tier

The whole app runs on **$0/month**, with **no Anthropic or job-board keys needed** —
it uses the free local funnel (numpy embeddings + truthful templates). There are
two deploy options; **A is the simplest.**

> **You don't need your Claude key.** Everything works without it. Add
> `ANTHROPIC_API_KEY` later (in Streamlit Secrets or the host's env) only if you
> want Claude-written explanations/tailoring. It's pay-per-token, so leaving it
> off keeps you at exactly $0.

---

## Push just this folder to GitHub

This project lives inside a larger folder, but it's now its **own git repo** (a
`git init` was run in `Job hunting/`), so you push **only this folder** — not your
other projects. Your `.env` and `.streamlit/secrets.toml` are gitignored and never
leave your machine.

1. Create a new **empty** repo on GitHub (no README/license), e.g. `jobhunter-ai`.
2. From this folder:
   ```bash
   git remote add origin https://github.com/<you>/jobhunter-ai.git
   git push -u origin main
   ```
   (A commit is already prepared for you.)

---

# Option A (recommended): Streamlit Community Cloud + Neon

**Two free services, ~10 minutes.** The Streamlit UI (`streamlit_app.py`) reuses
the same Python backend directly.

| Piece | Host | Free? |
|---|---|---|
| App (UI + logic) | **Streamlit Community Cloud** | ✅ free |
| Database | **Neon** Postgres | ✅ free forever |

### 1. Database — Neon (2 min)
1. Create a free project at <https://neon.tech> → copy the connection string.
2. Add the psycopg2 driver prefix so SQLAlchemy uses it:
   ```
   postgresql+psycopg2://USER:PASSWORD@HOST/DBNAME?sslmode=require
   ```
   (Neon persists your data across restarts — Streamlit Cloud's own disk is
   ephemeral, so a hosted DB is what keeps your profile/applications.)

### 2. App — Streamlit Community Cloud (5 min)
1. Push this repo to GitHub (see "Push just this folder" above).
2. Go to <https://share.streamlit.io> → **Create app** → pick your repo.
3. **Main file path:** `streamlit_app.py`. Branch: `main`.
4. **Advanced settings → Secrets:** paste (from `.streamlit/secrets.toml.example`):
   ```toml
   DATABASE_URL = "postgresql+psycopg2://USER:PASSWORD@HOST/DBNAME?sslmode=require"
   # ANTHROPIC_API_KEY = "sk-ant-..."   # optional, leave off to stay free
   ```
5. **Deploy.** First build installs `requirements.txt` (torch-free, so it's quick
   and fits the free tier). You get a public `*.streamlit.app` URL.

That's it — the app is live. Tables auto-create on first load.

### 3. Nightly digests (optional)
Streamlit Cloud has no scheduler, but you can open the app and hit **Run all
searches now** on the Searches page. For hands-off digests, use the Next.js/API
path's GitHub Action, or a free external pinger.

---

# Option B: Next.js + Render + Neon

The original polished Next.js UI. Three free services.

| Piece | Host | Free? | Notes |
|---|---|---|---|
| Database | **Neon** Postgres | ✅ free forever | No card. pgvector not required (embeddings are JSON). |
| Backend API | **Render** web service (Docker) | ✅ free | Sleeps after 15 min idle; first request wakes it (~30s). |
| Frontend | **Vercel** | ✅ free | Auto-builds the Next.js app from the repo. |
| Nightly digests | **GitHub Actions** cron | ✅ free | Pings the API; no paid scheduler needed. |

> Same cost note: runs on the free local funnel; torch-free so it fits Render's 512 MB free RAM.

---

## 0. Push the repo to GitHub

All three hosts deploy from a Git repo. Push this project to a GitHub repo you own.

## 1. Database — Neon (2 min)

1. Create a free project at <https://neon.tech> → you get a connection string.
2. Convert it to the SQLAlchemy/psycopg2 form (add `+psycopg2`):
   ```
   postgresql+psycopg2://USER:PASSWORD@HOST/DBNAME?sslmode=require
   ```
   Keep this for step 2. (Any free Postgres works — Supabase, Railway, etc.)

## 2. Backend — Render (5 min)

The repo ships a **[render.yaml](render.yaml)** blueprint.

1. Render → **New → Blueprint** → pick your GitHub repo.
2. It detects `jobhunter-api`. Fill the prompted env vars:
   - `DATABASE_URL` → the Neon string from step 1.
   - `CORS_ORIGINS` → leave as `["*"]` for now (you'll pin it in step 4).
   - Anthropic / Adzuna keys → optional, leave blank.
3. Deploy. When it's live, note the URL, e.g. `https://jobhunter-api.onrender.com`.
4. Check `‹that URL›/health` → `{"status":"ok","database":"ok"}`.

Tables are auto-created on first boot (dev-style bootstrap; swap for Alembic later).

## 3. Frontend — Vercel (3 min)

1. Vercel → **Add New → Project** → import the repo.
2. **Root Directory:** `apps/web` (important — it's a monorepo).
3. **Environment variable:** `NEXT_PUBLIC_API_URL` = your Render API URL from step 2
   (no trailing slash). This is inlined at build time, so set it before deploying.
4. Deploy. You get e.g. `https://your-app.vercel.app`.

## 4. Pin CORS (30 sec)

Back in Render → `jobhunter-api` → Environment → set
`CORS_ORIGINS` = `["https://your-app.vercel.app"]` and save (it redeploys).
This restricts the API to your frontend. (Leaving `["*"]` also works — the API
has no cookies/auth — but pinning is tidier.)

## 5. Nightly digests — GitHub Actions (1 min, optional)

To get a morning digest without opening the app:

1. Create a saved search in the app (Searches tab) with target company boards.
2. In your GitHub repo → **Settings → Secrets and variables → Actions** → add
   secret `API_BASE_URL` = your Render API URL.
3. **[.github/workflows/nightly-digest.yml](.github/workflows/nightly-digest.yml)**
   runs nightly (06:00 UTC) and hits `/digests/run`. Trigger it once manually from
   the Actions tab to confirm.

Want digests **emailed**? Set `EMAIL_ENABLED=true` + the `SMTP_*` / `DIGEST_EMAIL_TO`
env vars on Render (see [.env.example](.env.example)).

---

## Environment variables

| Var | Where | Required | Default / example |
|---|---|---|---|
| `DATABASE_URL` | API | ✅ | `postgresql+psycopg2://…?sslmode=require` |
| `CORS_ORIGINS` | API | ✅ | `["https://your-app.vercel.app"]` or `["*"]` |
| `PORT` | API | auto | injected by Render |
| `ANTHROPIC_API_KEY` | API | ❌ | enables Claude rerank + generation |
| `ADZUNA_APP_ID` / `_KEY` | API | ❌ | real listings (else mock connector) |
| `EMAIL_ENABLED` + `SMTP_*` | API | ❌ | email digests (off by default) |
| `NEXT_PUBLIC_API_URL` | Web | ✅ | the Render API URL |

## Self-hosting with Docker (alternative)

Both apps have production Dockerfiles.

```bash
# API (binds $PORT)
docker build -t jobhunter-api apps/api
docker run -e DATABASE_URL=… -e CORS_ORIGINS='["*"]' -p 8000:8000 jobhunter-api

# Web (NEXT_PUBLIC_API_URL is a build arg — inlined into the client bundle)
docker build -t jobhunter-web --build-arg NEXT_PUBLIC_API_URL=https://api.example.com apps/web
docker run -p 3000:3000 jobhunter-web
```

Or the full local stack (Postgres + Redis + API + web): `docker compose up --build`.

## Notes & gotchas

- **First request is slow.** Render free sleeps; the first hit after idle takes
  ~30s to wake. The nightly workflow allows for this with retries.
- **Data persistence.** All state lives in Neon Postgres, so redeploys/sleeps
  don't lose data. (Uploaded resume *files* are on the API's ephemeral disk, but
  the parsed profile — the part that matters — is in Postgres.)
- **pgvector.** Not required. If your Postgres has it, startup enables it; if not,
  startup logs a note and continues (recall runs in numpy).
