from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import current_user
from app.models import User
from app.schemas import ProfileOut, ProfileUpdate

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def get_profile(user: User = Depends(current_user)) -> ProfileOut:
    return user.profile


@router.patch("", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = user.profile
    data = payload.model_dump(exclude_unset=True)

    if "preferences" in data and data["preferences"] is not None:
        # Merge onto existing preferences so partial updates don't wipe fields.
        merged = {**(profile.preferences or {}), **data.pop("preferences")}
        profile.preferences = merged

    for field, value in data.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)
    return profile
