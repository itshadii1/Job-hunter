"""Matching orchestrator — the Phase 3 funnel.

  1. Embed jobs + resume locally (free, cached; only re-embed on change).
  2. Cosine recall -> top-K shortlist.
  3. Rerank the shortlist (Claude Haiku if enabled + in budget, else heuristic).
  4. Upsert MatchResult rows, reusing cached scores when the resume is unchanged.
"""
from __future__ import annotations

import hashlib

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import cosine_topk, get_embedder
from app.ai.reranker import Candidate, get_reranker
from app.config import get_settings
from app.models import Job, MatchResult, Profile


def _job_text(job: Job) -> str:
    parts = [job.title or "", job.company_name or "", job.location or "", (job.description or "")[:2000]]
    return "\n".join(parts)


def _resume_text(profile: Profile) -> str:
    prefs = profile.preferences or {}
    return "\n".join([
        profile.headline or "",
        " ".join(profile.skills or []),
        " ".join(prefs.get("roles", [])),
        profile.summary or "",
        (profile.raw_text or "")[:4000],
    ])


def _resume_hash(profile: Profile) -> str:
    return hashlib.sha1(_resume_text(profile).encode()).hexdigest()


def ensure_job_embeddings(db: Session) -> int:
    """Embed any jobs missing an embedding or embedded by a different model."""
    embedder = get_embedder()
    stale = list(
        db.scalars(
            select(Job).where((Job.embedding.is_(None)) | (Job.embedding_model != embedder.name))
        )
    )
    if not stale:
        return 0
    vectors = embedder.embed([_job_text(j) for j in stale])
    for job, vec in zip(stale, vectors):
        job.embedding = vec
        job.embedding_model = embedder.name
    db.commit()
    return len(stale)


def ensure_profile_embedding(db: Session, profile: Profile) -> None:
    embedder = get_embedder()
    h = _resume_hash(profile)
    if profile.embedding and profile.embedding_model == embedder.name and profile.embedding_hash == h:
        return
    profile.embedding = embedder.embed([_resume_text(profile)])[0]
    profile.embedding_model = embedder.name
    profile.embedding_hash = h
    db.commit()


def run_match(db: Session, profile: Profile, user_id: int) -> list[MatchResult]:
    s = get_settings()
    embedder = get_embedder()

    ensure_job_embeddings(db)
    ensure_profile_embedding(db, profile)

    jobs = list(db.scalars(select(Job).where(Job.embedding_model == embedder.name)))
    if not jobs:
        return []

    matrix = np.asarray([j.embedding for j in jobs], dtype=np.float32)
    top = cosine_topk(profile.embedding, matrix, s.match_recall_k)

    resume_hash = _resume_hash(profile)

    # Reuse cached scores for jobs already matched against this exact resume+model.
    reranker = get_reranker(db)
    existing = {
        m.job_id: m
        for m in db.scalars(select(MatchResult).where(MatchResult.user_id == user_id))
    }

    to_score: list[Candidate] = []
    reused: list[MatchResult] = []
    for row_idx, sim in top:
        job = jobs[row_idx]
        cached = existing.get(job.id)
        if cached and cached.resume_hash == resume_hash and cached.model == reranker.name:
            cached.recall_score = sim  # refresh recall; keep cached judgment
            reused.append(cached)
        else:
            to_score.append(Candidate(job=job, recall_score=sim))

    scored = reranker.rerank(profile, to_score, db) if to_score else []

    for sc in scored:
        m = existing.get(sc.job.id)
        if m is None:
            m = MatchResult(user_id=user_id, job_id=sc.job.id)
            db.add(m)
        m.recall_score = sc.recall_score
        m.fit_score = sc.fit_score
        m.matched_skills = sc.matched_skills
        m.skill_gaps = sc.skill_gaps
        m.reasons = sc.reasons
        m.model = sc.model
        m.resume_hash = resume_hash

    db.commit()

    results = reused + list(db.scalars(
        select(MatchResult)
        .where(MatchResult.user_id == user_id)
        .where(MatchResult.job_id.in_([sc.job.id for sc in scored] or [-1]))
    ))
    # De-dup + sort by fit desc.
    uniq = {m.job_id: m for m in results}
    return sorted(uniq.values(), key=lambda m: m.fit_score, reverse=True)
