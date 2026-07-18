import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import current_user
from app.models import ResumeFile, User
from app.schemas import ResumeUploadOut
from app.services.resume_parser import parse_resume

router = APIRouter(prefix="/resume", tags=["resume"])

ALLOWED = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",  # some browsers send this for .docx
}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("/upload", response_model=ResumeUploadOut)
async def upload_resume(
    file: UploadFile,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ResumeUploadOut:
    name = (file.filename or "").lower()
    if file.content_type not in ALLOWED and not name.endswith((".pdf", ".docx")):
        raise HTTPException(415, "Only PDF or DOCX resumes are supported.")

    data = await file.read()
    if len(data) == 0:
        raise HTTPException(400, "Empty file.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File too large (max 10 MB).")

    # Persist raw file to dev blob storage.
    settings = get_settings()
    storage_dir = Path(settings.storage_dir) / str(user.id)
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{Path(name).name or 'resume'}"
    storage_path = storage_dir / stored_name
    storage_path.write_bytes(data)

    resume = ResumeFile(
        user_id=user.id,
        filename=file.filename or stored_name,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(data),
        storage_path=str(storage_path),
    )
    db.add(resume)

    # Parse -> pre-fill the profile (without clobbering fields the user set).
    try:
        parsed = parse_resume(data, file.content_type or "", file.filename or name)
    except Exception as exc:  # parsing is best-effort in Phase 1
        raise HTTPException(422, f"Could not parse resume: {exc}") from exc

    profile = user.profile
    profile.raw_text = parsed.get("raw_text")
    if parsed.get("full_name") and not profile.full_name:
        profile.full_name = parsed["full_name"]
    if parsed.get("email") and not profile.email:
        profile.email = parsed["email"]
    if parsed.get("phone") and not profile.phone:
        profile.phone = parsed["phone"]
    if parsed.get("links"):
        profile.links = {**(profile.links or {}), **parsed["links"]}
    if parsed.get("skills"):
        # union existing + parsed, keep sorted & unique
        profile.skills = sorted(set(profile.skills or []) | set(parsed["skills"]))

    db.commit()
    db.refresh(resume)
    db.refresh(profile)

    return ResumeUploadOut(
        resume_id=resume.id,
        filename=resume.filename,
        size_bytes=resume.size_bytes,
        profile=profile,
    )
