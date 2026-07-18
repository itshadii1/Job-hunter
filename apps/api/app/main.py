"""JobHunter AI — FastAPI application entrypoint."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db
from app.routers import analytics, automation, health, jobs, match, profile, resume, tracker

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Dev bootstrap: create tables on startup. Replaced by Alembic later.
    init_db()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

# CORS: the browser talks to this API from the (separately hosted) frontend.
# Set CORS_ORIGINS to your deployed frontend URL, e.g. ["https://foo.vercel.app"].
# A literal ["*"] allows any origin — fine here because the API uses no cookies
# (single-user, no credentialed requests), so we drop allow_credentials in that
# case as the spec requires. Prefer pinning the exact origin in production.
_allow_all = "*" in settings.cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all else settings.cors_origins,
    allow_credentials=not _allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(profile.router)
app.include_router(resume.router)
app.include_router(jobs.router)
app.include_router(match.router)
app.include_router(tracker.router)
app.include_router(automation.router)
app.include_router(analytics.router)


@app.get("/")
def root() -> dict:
    return {"app": settings.app_name, "version": "0.1.0", "docs": "/docs"}
