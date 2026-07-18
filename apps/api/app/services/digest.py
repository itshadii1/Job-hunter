"""Digest runner — the Phase 5 automation core.

For a saved search it: ingests fresh jobs from the keyword aggregators AND the
user's target company boards, scores everything through the existing matching
funnel (free by default; Claude only within budget), then records a digest of
the **new high-fit jobs since the last run**. That digest is the in-app
morning-notification; email is optional (see `notify`).

This function is deliberately plain and synchronous so a cron job, a Celery
task, or an HTTP endpoint can all call it the same way.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connectors.base import JobQuery
from app.connectors.company_boards import fetch_targets
from app.models import Digest, Job, MatchResult, SavedSearch, User
from app.services import notify
from app.services.matching import run_match
from app.services.search import run_search, store_jobs

logger = logging.getLogger(__name__)


def _keyword_matches(sq: SavedSearch) -> bool:
    return bool((sq.keywords or "").strip())


def _digest_items(
    db: Session, matches: list[MatchResult], since: datetime | None, min_fit: int, limit: int
) -> list[dict]:
    """Pick new (first-seen-after `since`) matches at/above `min_fit`, top by fit."""
    job_ids = [m.job_id for m in matches]
    jobs = {j.id: j for j in db.scalars(select(Job).where(Job.id.in_(job_ids or [-1])))}

    items: list[dict] = []
    for m in matches:  # run_match returns fit-desc
        if m.fit_score < min_fit:
            continue
        job = jobs.get(m.job_id)
        if job is None:
            continue
        if since is not None and job.first_seen_at is not None and job.first_seen_at <= since:
            continue  # not new since the last run
        items.append(
            {
                "job_id": job.id,
                "title": job.title,
                "company": job.company_name,
                "location": job.location,
                "url": job.url,
                "source": job.source,
                "fit_score": m.fit_score,
                "reasons": m.reasons,
            }
        )
        if len(items) >= limit:
            break
    return items


def run_saved_search(db: Session, user: User, sq: SavedSearch) -> Digest:
    """Run one saved search end-to-end and persist a Digest."""
    s = get_settings()
    since = sq.last_run_at
    started = datetime.now(timezone.utc)

    # 1. Keyword aggregators (Adzuna/mock) — only if the search has keywords.
    if _keyword_matches(sq):
        run_search(
            db,
            JobQuery(
                keywords=sq.keywords,
                location=sq.location or "",
                remote=sq.remote,
                limit=50,
            ),
        )

    # 2. Target company boards (Greenhouse/Lever/Ashby) — poll + store.
    board_raws, board_errors = fetch_targets(sq.target_companies or [])
    if board_raws:
        store_jobs(db, board_raws)
    if board_errors:
        logger.info("digest %s: board sources with no results/errors: %s", sq.id, board_errors)

    # 3. Score everything through the funnel (cached; free by default).
    matches = run_match(db, user.profile, user.id)

    # 4. Select the new, high-fit jobs.
    items = _digest_items(db, matches, since, sq.min_fit, s.digest_max_items)

    title = f"{sq.name}: {len(items)} new high-fit job{'s' if len(items) != 1 else ''}"
    digest = Digest(
        user_id=user.id,
        saved_search_id=sq.id,
        title=title,
        items=items,
        item_count=len(items),
    )
    db.add(digest)

    sq.last_run_at = started
    db.commit()
    db.refresh(digest)

    # 5. Optional email (no-op unless the user opted in).
    if items:
        digest.emailed = notify.maybe_email_digest(digest)
        db.commit()
        db.refresh(digest)

    return digest


def run_all_saved_searches(db: Session, user: User) -> list[Digest]:
    """Run every saved search for the user (what the scheduler calls)."""
    searches = list(
        db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id))
    )
    return [run_saved_search(db, user, sq) for sq in searches]
