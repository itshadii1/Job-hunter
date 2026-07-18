"""Shared FastAPI dependencies.

Phase 1 runs in single-user mode: there is exactly one local user, created on
demand, and every request implicitly belongs to them. When we add real auth
(multi-user), this is the seam that changes — routers keep using `current_user`.
"""
from fastapi import Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Profile, User


def current_user(db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    user = db.query(User).filter(User.email == settings.single_user_email).first()
    if user is None:
        user = User(email=settings.single_user_email)
        user.profile = Profile()
        db.add(user)
        db.commit()
        db.refresh(user)
    elif user.profile is None:
        user.profile = Profile()
        db.commit()
        db.refresh(user)
    return user
