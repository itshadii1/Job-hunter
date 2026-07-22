"""Search orchestrator: fan out to connectors, dedup, persist.

Kept LLM-free (Phase 2). Fit scoring against the resume arrives in Phase 3;
it will read these stored jobs rather than re-fetching.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import JobQuery, RawJob
from app.connectors.registry import active_connectors
from app.models import Job

logger = logging.getLogger(__name__)


def _dedup(raws: list[RawJob]) -> list[RawJob]:
    """Collapse the same role across sources; first connector wins."""
    seen: set[str] = set()
    out: list[RawJob] = []
    for r in raws:
        h = r.dedup_hash()
        if h in seen:
            continue
        seen.add(h)
        out.append(r)
    return out


def store_jobs(db: Session, raws: list[RawJob]) -> tuple[list[Job], int]:
    """Dedup + persist raw jobs idempotently. Returns (stored_jobs, new_count).

    Shared by the keyword search path and the company-board polling path so both
    get the same dedup/idempotency guarantees.
    """
    deduped = _dedup(raws)
    stored: list[Job] = []
    new_count = 0
    for r in deduped:
        h = r.dedup_hash()
        existing = db.scalar(
            select(Job).where((Job.source == r.source) & (Job.external_id == r.external_id))
        ) or db.scalar(select(Job).where(Job.dedup_hash == h))

        if existing:
            stored.append(existing)
            continue

        job = Job(
            source=r.source,
            external_id=r.external_id,
            dedup_hash=h,
            title=r.title,
            company_name=r.company,
            location=r.location,
            remote=r.remote,
            description=r.description,
            url=r.url,
            salary_min=r.salary_min,
            salary_max=r.salary_max,
            salary_currency=r.salary_currency,
            posted_at=r.posted_at,
            raw=r.raw,
        )
        db.add(job)
        stored.append(job)
        new_count += 1

    db.commit()
    for j in stored:
        db.refresh(j)
    return stored, new_count


def purge_sample_jobs(db: Session) -> int:
    """Delete every mock-sourced job and anything derived from it.

    Sample jobs stored before the mock source was made opt-in keep resurfacing
    in matches, since matching ranks whatever is in the table. Dependants are
    removed explicitly rather than relying on ON DELETE CASCADE, which SQLite
    does not enforce unless foreign keys are switched on.
    """
    from app.models import Application, MatchResult

    job_ids = list(db.scalars(select(Job.id).where(Job.source == "mock")))
    if not job_ids:
        return 0

    for model in (MatchResult, Application):
        for row in db.scalars(select(model).where(model.job_id.in_(job_ids))):
            db.delete(row)
    for job in db.scalars(select(Job).where(Job.id.in_(job_ids))):
        db.delete(job)

    db.commit()
    return len(job_ids)


def run_search(db: Session, query: JobQuery) -> dict:
    """Execute a search, persist new jobs, return a run summary + the jobs."""
    connectors = active_connectors(query.location)
    raws: list[RawJob] = []
    errors: list[str] = []

    for connector in connectors:
        try:
            raws.extend(connector.search(query))
        except Exception as exc:  # one bad source shouldn't kill the run
            logger.warning("connector %s failed: %s", connector.name, exc)
            errors.append(f"{connector.name}: {exc}")

    found = len(raws)
    stored, new_count = store_jobs(db, raws)

    return {
        "sources": [c.name for c in connectors],
        "found": found,
        "after_dedup": len(stored),
        "new": new_count,
        "errors": errors,
        "jobs": stored,
    }
