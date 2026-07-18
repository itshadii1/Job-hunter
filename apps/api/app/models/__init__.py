"""SQLAlchemy models. Importing this package registers every model on Base."""
from app.models.application import (
    APPLICATION_STATUSES,
    Application,
    ApplicationEvent,
    GeneratedDoc,
)
from app.models.automation import Digest, SavedSearch
from app.models.job import Job
from app.models.match import LlmUsage, MatchResult
from app.models.profile import Profile
from app.models.resume import ResumeFile
from app.models.user import User

__all__ = [
    "User",
    "Profile",
    "ResumeFile",
    "Job",
    "MatchResult",
    "LlmUsage",
    "Application",
    "ApplicationEvent",
    "GeneratedDoc",
    "APPLICATION_STATUSES",
    "SavedSearch",
    "Digest",
]
