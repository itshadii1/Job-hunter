from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import JobQuery
from app.database import get_db
from app.models import Job
from app.schemas import JobOut, SearchRequest, SearchResponse
from app.services.search import run_search

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/search", response_model=SearchResponse)
def search_jobs(payload: SearchRequest, db: Session = Depends(get_db)) -> SearchResponse:
    result = run_search(
        db,
        JobQuery(
            keywords=payload.keywords,
            location=payload.location,
            remote=payload.remote,
            limit=payload.limit,
            max_days_old=payload.max_days_old,
        ),
    )
    return SearchResponse(**result)


@router.get("", response_model=list[JobOut])
def list_jobs(
    db: Session = Depends(get_db),
    limit: int = Query(50, le=200),
    offset: int = 0,
) -> list[Job]:
    stmt = (
        select(Job)
        .order_by(Job.posted_at.desc().nullslast(), Job.first_seen_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))
