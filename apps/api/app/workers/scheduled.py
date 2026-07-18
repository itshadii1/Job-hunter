"""Scheduled digest runner.

Run nightly to get a morning digest without opening the app:

    python -m app.workers.scheduled

Wire it to cron or a Celery beat schedule (the plan's Redis/Celery worker) — it
just calls the same `run_all_saved_searches` the HTTP endpoint uses. Kept
dependency-light on purpose: no broker required for the single-user local setup.
"""
from __future__ import annotations

import logging

from app.database import SessionLocal
from app.deps import current_user
from app.services.digest import run_all_saved_searches
from app.services.notify import render_digest_text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("digest-worker")


def main() -> None:
    db = SessionLocal()
    try:
        user = current_user(db)  # single-user mode
        digests = run_all_saved_searches(db, user)
        if not digests:
            logger.info("No saved searches to run.")
            return
        for d in digests:
            logger.info("Digest '%s' — %d item(s)%s", d.title, d.item_count,
                        " (emailed)" if d.emailed else "")
            logger.info("\n%s", render_digest_text(d))
    finally:
        db.close()


if __name__ == "__main__":
    main()
