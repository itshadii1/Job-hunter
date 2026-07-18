"""Saved searches + digests (Phase 5).

`/searches`  — CRUD for reusable searches (keywords + target company boards).
`/digests`   — the in-app morning-notification feed, plus a `run` endpoint that
               drives the same digest logic a scheduler would.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.company_boards import PROVIDERS
from app.database import get_db
from app.deps import current_user
from app.models import Digest, SavedSearch, User
from app.schemas import (
    DigestOut,
    DigestRunRequest,
    DigestRunResponse,
    SavedSearchCreate,
    SavedSearchOut,
    SavedSearchUpdate,
)
from app.services.digest import run_all_saved_searches, run_saved_search

router = APIRouter(tags=["automation"])


def _validate_targets(targets: list) -> None:
    for t in targets:
        provider = t.provider if hasattr(t, "provider") else t.get("provider")
        if provider not in PROVIDERS:
            raise HTTPException(
                status_code=422,
                detail=f"invalid provider '{provider}' (expected one of {', '.join(PROVIDERS)})",
            )


def _get_search(db: Session, user: User, search_id: int) -> SavedSearch:
    sq = db.get(SavedSearch, search_id)
    if sq is None or sq.user_id != user.id:
        raise HTTPException(status_code=404, detail="Saved search not found")
    return sq


# --- Saved searches ---------------------------------------------------------


@router.post("/searches", response_model=SavedSearchOut, status_code=201)
def create_search(
    payload: SavedSearchCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SavedSearch:
    _validate_targets(payload.target_companies)
    sq = SavedSearch(
        user_id=user.id,
        name=payload.name,
        keywords=payload.keywords,
        location=payload.location,
        remote=payload.remote,
        target_companies=[t.model_dump() for t in payload.target_companies],
        min_fit=payload.min_fit,
    )
    db.add(sq)
    db.commit()
    db.refresh(sq)
    return sq


@router.get("/searches", response_model=list[SavedSearchOut])
def list_searches(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[SavedSearch]:
    return list(
        db.scalars(
            select(SavedSearch)
            .where(SavedSearch.user_id == user.id)
            .order_by(SavedSearch.created_at.desc())
        )
    )


@router.patch("/searches/{search_id}", response_model=SavedSearchOut)
def update_search(
    search_id: int,
    payload: SavedSearchUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> SavedSearch:
    sq = _get_search(db, user, search_id)
    data = payload.model_dump(exclude_unset=True)
    if "target_companies" in data and data["target_companies"] is not None:
        _validate_targets(payload.target_companies)
        data["target_companies"] = [t.model_dump() for t in payload.target_companies]
    for k, v in data.items():
        setattr(sq, k, v)
    db.commit()
    db.refresh(sq)
    return sq


@router.delete("/searches/{search_id}", status_code=204)
def delete_search(
    search_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    sq = _get_search(db, user, search_id)
    db.delete(sq)
    db.commit()


# --- Digests ----------------------------------------------------------------


@router.post("/digests/run", response_model=DigestRunResponse)
def run_digests(
    payload: DigestRunRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DigestRunResponse:
    if payload.saved_search_id is not None:
        sq = _get_search(db, user, payload.saved_search_id)
        digests = [run_saved_search(db, user, sq)]
    else:
        digests = run_all_saved_searches(db, user)
    return DigestRunResponse(
        ran=len(digests),
        total_new_items=sum(d.item_count for d in digests),
        digests=digests,
    )


@router.get("/digests", response_model=list[DigestOut])
def list_digests(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    limit: int = Query(50, le=200),
) -> list[Digest]:
    return list(
        db.scalars(
            select(Digest)
            .where(Digest.user_id == user.id)
            .order_by(Digest.created_at.desc())
            .limit(limit)
        )
    )


@router.post("/digests/{digest_id}/read", response_model=DigestOut)
def mark_read(
    digest_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Digest:
    d = db.get(Digest, digest_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status_code=404, detail="Digest not found")
    d.read = True
    db.commit()
    db.refresh(d)
    return d