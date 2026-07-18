from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import budget
from app.ai.reranker import ClaudeReranker
from app.database import get_db
from app.deps import current_user
from app.models import Job, MatchResult, User
from app.schemas import MatchOut, MatchRunResponse
from app.services.matching import run_match

router = APIRouter(prefix="/match", tags=["match"])


def _to_out(m: MatchResult, job: Job) -> MatchOut:
    return MatchOut(
        job_id=m.job_id,
        fit_score=m.fit_score,
        recall_score=m.recall_score,
        matched_skills=m.matched_skills or [],
        skill_gaps=m.skill_gaps or [],
        reasons=m.reasons,
        model=m.model,
        computed_at=m.computed_at,
        job=job,
    )


@router.post("/run", response_model=MatchRunResponse)
def run(user: User = Depends(current_user), db: Session = Depends(get_db)) -> MatchRunResponse:
    results = run_match(db, user.profile, user.id)
    jobs = {j.id: j for j in db.scalars(select(Job).where(Job.id.in_([m.job_id for m in results] or [-1])))}
    llm_used = any(m.model != "heuristic-v1" for m in results)
    return MatchRunResponse(
        reranker="claude" if ClaudeReranker.is_enabled() else "heuristic",
        llm_used=llm_used,
        budget_remaining_usd=round(budget.budget_remaining(db), 4),
        count=len(results),
        matches=[_to_out(m, jobs[m.job_id]) for m in results if m.job_id in jobs],
    )


@router.get("", response_model=list[MatchOut])
def list_matches(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    limit: int = Query(50, le=200),
) -> list[MatchOut]:
    rows = db.scalars(
        select(MatchResult)
        .where(MatchResult.user_id == user.id)
        .order_by(MatchResult.fit_score.desc())
        .limit(limit)
    ).all()
    jobs = {j.id: j for j in db.scalars(select(Job).where(Job.id.in_([m.job_id for m in rows] or [-1])))}
    return [_to_out(m, jobs[m.job_id]) for m in rows if m.job_id in jobs]
