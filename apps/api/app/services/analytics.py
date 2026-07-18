"""Application funnel & response-rate analytics (Phase 6).

Pure, free computation over the tracker — no LLM. `active` = applications that
left the "saved" stage (i.e. actually applied to). "Responses" are anything past
a submitted application: interviewing, offer, or (an explicit) rejection.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, GeneratedDoc

# Stages that represent a submitted application (left "saved").
_SUBMITTED = ("applied", "interviewing", "offer", "rejected", "closed")
# A "response" from the employer (positive or negative), post-submission.
_RESPONDED = ("interviewing", "offer", "rejected")
_POSITIVE = ("interviewing", "offer")


def _pct(numerator: int, denominator: int) -> float:
    return round(100 * numerator / denominator, 1) if denominator else 0.0


def funnel(db: Session, user_id: int) -> dict:
    counts = dict(
        db.execute(
            select(Application.status, func.count())
            .where(Application.user_id == user_id)
            .group_by(Application.status)
        ).all()
    )
    by_status = {s: int(counts.get(s, 0)) for s in
                 ("saved", "applied", "interviewing", "offer", "rejected", "closed")}

    total = sum(by_status.values())
    submitted = sum(by_status[s] for s in _SUBMITTED)
    responded = sum(by_status[s] for s in _RESPONDED)
    positive = sum(by_status[s] for s in _POSITIVE)
    offers = by_status["offer"]

    docs_generated = int(
        db.scalar(
            select(func.count())
            .select_from(GeneratedDoc)
            .join(Application, Application.id == GeneratedDoc.application_id)
            .where(Application.user_id == user_id)
        )
        or 0
    )

    return {
        "total": total,
        "by_status": by_status,
        "submitted": submitted,
        "responses": responded,
        "interviews": by_status["interviewing"] + by_status["offer"],
        "offers": offers,
        # Rates (percent). Response = employer replied after you applied.
        "response_rate": _pct(responded, submitted),
        "interview_rate": _pct(positive, submitted),
        "offer_rate": _pct(offers, submitted),
        "docs_generated": docs_generated,
    }
