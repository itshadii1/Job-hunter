"""Pydantic request/response schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Preferences(BaseModel):
    roles: list[str] = []
    locations: list[str] = []
    remote: str = "any"  # remote | hybrid | onsite | any
    salary_floor: int | None = None
    seniority: str | None = None
    industries: list[str] = []


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    headline: str | None = None
    summary: str | None = None
    links: dict = {}
    skills: list[str] = []
    preferences: dict = {}
    updated_at: datetime | None = None


class ProfileUpdate(BaseModel):
    """All fields optional — patch semantics."""
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    headline: str | None = None
    summary: str | None = None
    links: dict | None = None
    skills: list[str] | None = None
    preferences: Preferences | None = None


class ResumeUploadOut(BaseModel):
    resume_id: int
    filename: str
    size_bytes: int
    profile: ProfileOut


class SearchRequest(BaseModel):
    keywords: str
    location: str = ""
    remote: bool = False
    limit: int = 25
    max_days_old: int | None = None


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    title: str
    company_name: str | None = None
    location: str | None = None
    remote: bool = False
    url: str
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    posted_at: datetime | None = None


class SearchResponse(BaseModel):
    sources: list[str]
    found: int
    after_dedup: int
    new: int
    errors: list[str]
    jobs: list[JobOut]


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    fit_score: int
    recall_score: float
    matched_skills: list[str] = []
    skill_gaps: list[str] = []
    reasons: str | None = None
    model: str
    computed_at: datetime | None = None
    job: JobOut


class MatchRunResponse(BaseModel):
    reranker: str
    llm_used: bool
    budget_remaining_usd: float
    count: int
    matches: list[MatchOut]


# ---- Phase 4: application tracker + generated docs ----


class GeneratedDocOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str  # resume | cover_letter
    content: str
    model: str
    ats_score: int | None = None
    created_at: datetime | None = None


class ApplicationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    detail: str | None = None
    created_at: datetime | None = None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    status: str
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    job: JobOut
    events: list[ApplicationEventOut] = []
    docs: list[GeneratedDocOut] = []


class ApplicationCreate(BaseModel):
    job_id: int
    status: str = "saved"


class ApplicationUpdate(BaseModel):
    """Patch semantics — omit a field to leave it unchanged."""
    status: str | None = None
    notes: str | None = None


class GenerateDocRequest(BaseModel):
    kind: str  # resume | cover_letter


class BoardColumn(BaseModel):
    status: str
    applications: list[ApplicationOut]


class BoardResponse(BaseModel):
    """Applications grouped into ordered Kanban columns."""
    columns: list[BoardColumn]


# ---- Phase 5: saved searches + digests ----


class TargetCompany(BaseModel):
    provider: str  # greenhouse | lever | ashby
    slug: str


class SavedSearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    keywords: str
    location: str
    remote: bool
    target_companies: list[dict] = []
    min_fit: int
    last_run_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SavedSearchCreate(BaseModel):
    name: str
    keywords: str = ""
    location: str = ""
    remote: bool = False
    target_companies: list[TargetCompany] = []
    min_fit: int = 60


class SavedSearchUpdate(BaseModel):
    name: str | None = None
    keywords: str | None = None
    location: str | None = None
    remote: bool | None = None
    target_companies: list[TargetCompany] | None = None
    min_fit: int | None = None


class DigestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    saved_search_id: int | None = None
    title: str
    items: list[dict] = []
    item_count: int
    emailed: bool = False
    read: bool = False
    created_at: datetime | None = None


class DigestRunRequest(BaseModel):
    """Omit saved_search_id to run every saved search."""
    saved_search_id: int | None = None


class DigestRunResponse(BaseModel):
    ran: int
    total_new_items: int
    digests: list[DigestOut]


# ---- Phase 6: analytics ----


class FunnelOut(BaseModel):
    total: int
    by_status: dict
    submitted: int
    responses: int
    interviews: int
    offers: int
    response_rate: float
    interview_rate: float
    offer_rate: float
    docs_generated: int
