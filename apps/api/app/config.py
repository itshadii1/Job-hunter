"""Application configuration, loaded from environment / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Load the project-root .env regardless of the current working directory, so
# `cd apps/api && uvicorn ...` still picks up secrets kept at the repo root.
# (In Docker the vars come from the compose `environment:` block, which always
# takes precedence; a missing file here is simply ignored.)
_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_ROOT_ENV), extra="ignore")

    # Core
    app_name: str = "JobHunter AI"
    environment: str = "development"

    # Database. Defaults to local Postgres; docker-compose overrides the host.
    # For a quick no-Postgres smoke test, set DATABASE_URL=sqlite:///./dev.db
    database_url: str = "postgresql+psycopg://jobhunter:jobhunter@localhost:5432/jobhunter"

    # Where uploaded resumes are stored on disk (dev blob storage).
    storage_dir: Path = Path("storage")

    # CORS origins for the Next.js dev server.
    cors_origins: list[str] = ["http://localhost:3000"]

    # Single-user mode (Phase 1): no auth, everything belongs to one local user.
    single_user_email: str = "local@jobhunter.dev"

    # Anthropic — unused until Phase 3. Left blank on purpose.
    anthropic_api_key: str = ""

    # Job sources (Phase 2). Blank keys => connector inactive.
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    # Sample/demo postings with fake apply links. OFF by default: a deployed app
    # must never pass fabricated listings off as real openings. Turn on only for
    # local demos where no real credentials exist.
    enable_mock_jobs: bool = False
    # Fallback Adzuna country when the search location gives no hint.
    default_country: str = "in"
    # Free key-less job APIs (Remotive, Jobicy, Arbeitnow). ON by default so a
    # fresh deploy fetches real postings with zero configuration; set to false
    # to search only keyed sources.
    enable_free_sources: bool = True

    # ---- Phase 3: matching engine ----
    # Local embeddings are the default (free, no key). Set to False to force the
    # zero-dependency hashing embedder even if sentence-transformers is installed.
    use_sentence_transformers: bool = True
    embedding_model_st: str = "sentence-transformers/all-MiniLM-L6-v2"
    # How many top jobs (by cosine recall) get passed to the reranker.
    match_recall_k: int = 30
    # Claude model for the rerank stage (only used when ANTHROPIC_API_KEY is set).
    rerank_model: str = "claude-haiku-4-5-20251001"
    # Daily spend cap for LLM calls. When today's estimated spend exceeds this,
    # matching silently falls back to the heuristic reranker.
    daily_llm_budget_usd: float = 1.0
    # NOTE: placeholder prices — confirm against Anthropic docs before relying on
    # the budget guard for real spend control (done when we enable the key).
    haiku_input_usd_per_mtok: float = 1.0
    haiku_output_usd_per_mtok: float = 5.0

    # ---- Phase 4: application assistance (doc generation) ----
    # Sonnet handles user-facing generation (tailored resume + cover letter),
    # only when the user explicitly asks for a specific job. Shares the same
    # daily budget guard as the reranker; falls back to a truthful template
    # generator when no key is set or the cap is hit.
    generation_model: str = "claude-sonnet-5"
    sonnet_input_usd_per_mtok: float = 3.0
    sonnet_output_usd_per_mtok: float = 15.0

    # ---- Phase 5: automation & notifications ----
    # Default fit threshold for a saved search's digest, and how many jobs a
    # digest surfaces at most.
    digest_default_min_fit: int = 60
    digest_max_items: int = 10
    # Per-company-board fetch timeout (seconds) for Greenhouse/Lever/Ashby polls.
    board_http_timeout: float = 15.0

    # Email digests are OFF by default — the app stores digests in-app. To have
    # scheduled runs also email you, set email_enabled + SMTP creds in .env.
    # (Nothing is ever sent unless you configure this yourself.)
    email_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    digest_email_to: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
