"""Application tracker (Phase 4).

A Kanban board of application cards, one per (user, job). Every status change,
note edit, and document generation is recorded on the card's timeline. Tailored
resume + cover-letter generation hangs off a card via `POST /applications/{id}/docs`.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.generator import DOC_KINDS, generate_doc
from app.ai.interview import PREP_KINDS, generate_prep

_KIND_LABELS = {
    "resume": "resume",
    "cover_letter": "cover letter",
    "company_brief": "company brief",
    "interview_questions": "interview questions",
}
_ALL_KINDS = DOC_KINDS + PREP_KINDS
from app.database import get_db
from app.deps import current_user
from app.models import (
    APPLICATION_STATUSES,
    Application,
    ApplicationEvent,
    GeneratedDoc,
    Job,
    User,
)
from app.schemas import (
    ApplicationCreate,
    ApplicationOut,
    ApplicationUpdate,
    BoardColumn,
    BoardResponse,
    GeneratedDocOut,
    GenerateDocRequest,
)

router = APIRouter(prefix="/applications", tags=["tracker"])


def _get_card(db: Session, user: User, app_id: int) -> Application:
    card = db.get(Application, app_id)
    if card is None or card.user_id != user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    return card


def _log(card: Application, kind: str, detail: str | None = None) -> None:
    card.events.append(ApplicationEvent(kind=kind, detail=detail))


@router.post("", response_model=ApplicationOut, status_code=201)
def create_application(
    payload: ApplicationCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Application:
    if payload.status not in APPLICATION_STATUSES:
        raise HTTPException(status_code=422, detail=f"invalid status: {payload.status}")
    job = db.get(Job, payload.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    # Idempotent: saving a job you've already tracked returns the existing card.
    existing = db.scalar(
        select(Application).where(
            Application.user_id == user.id, Application.job_id == payload.job_id
        )
    )
    if existing is not None:
        return existing

    card = Application(user_id=user.id, job_id=payload.job_id, status=payload.status)
    db.add(card)
    _log(card, "created", f"Saved to tracker as '{payload.status}'.")
    db.commit()
    db.refresh(card)
    return card


@router.get("", response_model=list[ApplicationOut])
def list_applications(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    status: str | None = Query(None),
) -> list[Application]:
    stmt = select(Application).where(Application.user_id == user.id)
    if status is not None:
        stmt = stmt.where(Application.status == status)
    stmt = stmt.order_by(Application.updated_at.desc())
    return list(db.scalars(stmt))


@router.get("/board", response_model=BoardResponse)
def board(user: User = Depends(current_user), db: Session = Depends(get_db)) -> BoardResponse:
    cards = list(
        db.scalars(
            select(Application)
            .where(Application.user_id == user.id)
            .order_by(Application.updated_at.desc())
        )
    )
    by_status: dict[str, list[Application]] = {s: [] for s in APPLICATION_STATUSES}
    for c in cards:
        by_status.setdefault(c.status, []).append(c)
    return BoardResponse(
        columns=[BoardColumn(status=s, applications=by_status[s]) for s in APPLICATION_STATUSES]
    )


@router.get("/{app_id}", response_model=ApplicationOut)
def get_application(
    app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Application:
    return _get_card(db, user, app_id)


@router.patch("/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: int,
    payload: ApplicationUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Application:
    card = _get_card(db, user, app_id)

    if payload.status is not None and payload.status != card.status:
        if payload.status not in APPLICATION_STATUSES:
            raise HTTPException(status_code=422, detail=f"invalid status: {payload.status}")
        _log(card, "status_change", f"{card.status} → {payload.status}")
        card.status = payload.status

    if payload.notes is not None and payload.notes != (card.notes or ""):
        card.notes = payload.notes
        _log(card, "note", "Notes updated.")

    db.commit()
    db.refresh(card)
    return card


@router.delete("/{app_id}", status_code=204)
def delete_application(
    app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    card = _get_card(db, user, app_id)
    db.delete(card)
    db.commit()


@router.post("/{app_id}/docs", response_model=GeneratedDocOut, status_code=201)
def generate_application_doc(
    app_id: int,
    payload: GenerateDocRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> GeneratedDoc:
    if payload.kind not in _ALL_KINDS:
        raise HTTPException(status_code=422, detail=f"invalid kind: {payload.kind}")
    card = _get_card(db, user, app_id)
    job = db.get(Job, card.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    # Tailoring docs (resume/cover letter) vs. interview-prep artefacts share the
    # same storage + timeline; only the generator differs.
    if payload.kind in PREP_KINDS:
        result = generate_prep(db, user.profile, job, payload.kind)
    else:
        result = generate_doc(db, user.profile, job, payload.kind)

    doc = GeneratedDoc(
        application_id=card.id,
        kind=payload.kind,
        content=result.content,
        model=result.model,
        ats_score=result.ats_score,
    )
    db.add(doc)
    label = _KIND_LABELS.get(payload.kind, payload.kind)
    ats = f", ATS {result.ats_score}" if result.ats_score is not None else ""
    _log(card, "doc_generated", f"Generated {label} ({result.model}{ats}).")
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{app_id}/docs", response_model=list[GeneratedDocOut])
def list_application_docs(
    app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[GeneratedDoc]:
    card = _get_card(db, user, app_id)
    return list(card.docs)
