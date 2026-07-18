"""Analytics (Phase 6) — free, computed over the tracker."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import current_user
from app.models import User
from app.schemas import FunnelOut
from app.services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/funnel", response_model=FunnelOut)
def get_funnel(user: User = Depends(current_user), db: Session = Depends(get_db)) -> FunnelOut:
    return FunnelOut(**analytics.funnel(db, user.id))
