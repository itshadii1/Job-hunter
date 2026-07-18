"""Rerankers: turn recall candidates into fit scores + explanations + skill gaps.

`get_reranker(db)` returns the Claude reranker when a key is configured AND the
daily budget allows; otherwise the heuristic reranker. Both share the same
output shape, so the rest of the system doesn't care which ran.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai import budget
from app.config import get_settings
from app.models import Job, Profile
from app.services.resume_parser import SKILL_LEXICON

_SKILL_PATTERNS = {s: re.compile(r"(?<![a-z0-9])" + re.escape(s) + r"(?![a-z0-9])") for s in SKILL_LEXICON}


@dataclass
class Candidate:
    job: Job
    recall_score: float  # cosine, may be <0 for hashing embedder


@dataclass
class Scored:
    job: Job
    recall_score: float
    fit_score: int
    matched_skills: list[str]
    skill_gaps: list[str]
    reasons: str
    model: str


def _job_skills(job: Job) -> set[str]:
    text = f"{job.title or ''} {job.description or ''}".lower()
    return {s for s, pat in _SKILL_PATTERNS.items() if pat.search(text)}


class HeuristicReranker:
    """Zero-cost fit scoring: recall similarity + skill overlap (+ small recency)."""

    name = "heuristic-v1"

    def rerank(self, profile: Profile, candidates: list[Candidate], db: Session | None = None) -> list[Scored]:
        prof_skills = {s.lower() for s in (profile.skills or [])}
        out: list[Scored] = []
        for c in candidates:
            jskills = _job_skills(c.job)
            matched = sorted(prof_skills & jskills)
            gaps = sorted(jskills - prof_skills)

            recall = max(0.0, min(1.0, c.recall_score))
            skill_ratio = len(matched) / len(jskills) if jskills else 0.0
            fit = round(100 * (0.55 * recall + 0.45 * skill_ratio))
            fit = max(1, min(100, fit))

            if matched:
                reason = f"Overlaps on {', '.join(matched[:5])}."
            else:
                reason = "Matched on role/keyword similarity."
            if gaps:
                reason += f" Likely wants: {', '.join(gaps[:4])}."

            out.append(
                Scored(
                    job=c.job,
                    recall_score=c.recall_score,
                    fit_score=fit,
                    matched_skills=matched,
                    skill_gaps=gaps,
                    reasons=reason,
                    model=self.name,
                )
            )
        out.sort(key=lambda s: s.fit_score, reverse=True)
        return out


class ClaudeReranker:
    """LLM rerank via Claude Haiku, with prompt caching on the resume context.

    Only constructed when a key is present; `rerank` also re-checks the budget
    and falls back to the heuristic scorer if the daily cap is hit mid-run.
    """

    def __init__(self) -> None:
        self.name = get_settings().rerank_model
        self._fallback = HeuristicReranker()

    @staticmethod
    def is_enabled() -> bool:
        s = get_settings()
        if not s.anthropic_api_key:
            return False
        try:
            import anthropic  # noqa: F401
        except Exception:
            return False
        return True

    def rerank(self, profile: Profile, candidates: list[Candidate], db: Session) -> list[Scored]:
        if not budget.can_spend(db):
            return self._fallback.rerank(profile, candidates)

        import anthropic  # lazy: optional dep

        s = get_settings()
        client = anthropic.Anthropic(api_key=s.anthropic_api_key)

        resume_context = _resume_context(profile)
        jobs_block = "\n\n".join(
            f"[{i}] {c.job.title} @ {c.job.company_name or 'N/A'}\n"
            f"{(c.job.description or '')[:900]}"
            for i, c in enumerate(candidates)
        )
        system = [
            {
                "type": "text",
                "text": (
                    "You are a precise technical recruiter. Score how well each job fits the "
                    "candidate on a 0-100 scale. Never invent candidate experience. Return ONLY "
                    "a JSON array; one object per job index."
                ),
            },
            {
                "type": "text",
                "text": f"CANDIDATE RESUME:\n{resume_context}",
                "cache_control": {"type": "ephemeral"},  # cache the resume across jobs/runs
            },
        ]
        user = (
            f"Jobs:\n{jobs_block}\n\n"
            'Return: [{"i": <index>, "fit": <0-100>, "matched": [..], "gaps": [..], '
            '"reason": "<one sentence>"}]'
        )

        msg = client.messages.create(
            model=s.rerank_model,
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": user}],
        )

        in_tok = msg.usage.input_tokens
        out_tok = msg.usage.output_tokens
        cost = budget.estimate_cost(s.haiku_input_usd_per_mtok, s.haiku_output_usd_per_mtok, in_tok, out_tok)
        budget.log_usage(db, s.rerank_model, in_tok, out_tok, cost)

        parsed = _parse_json_array("".join(b.text for b in msg.content if b.type == "text"))
        by_i = {int(o.get("i", -1)): o for o in parsed} if parsed else {}

        out: list[Scored] = []
        for i, c in enumerate(candidates):
            o = by_i.get(i)
            if not o:  # model skipped this one — fall back for this row
                out.append(self._fallback.rerank(profile, [c])[0])
                continue
            fit = max(1, min(100, int(o.get("fit", 0))))
            out.append(
                Scored(
                    job=c.job,
                    recall_score=c.recall_score,
                    fit_score=fit,
                    matched_skills=[str(x) for x in o.get("matched", [])][:12],
                    skill_gaps=[str(x) for x in o.get("gaps", [])][:12],
                    reasons=str(o.get("reason", "")),
                    model=self.name,
                )
            )
        out.sort(key=lambda x: x.fit_score, reverse=True)
        return out


def _resume_context(profile: Profile) -> str:
    prefs = profile.preferences or {}
    parts = [
        f"Name: {profile.full_name or ''}",
        f"Headline: {profile.headline or ''}",
        f"Skills: {', '.join(profile.skills or [])}",
        f"Target roles: {', '.join(prefs.get('roles', []))}",
        f"Summary: {profile.summary or ''}",
    ]
    if profile.raw_text:
        parts.append(f"Resume text:\n{profile.raw_text[:4000]}")
    return "\n".join(parts)


def _parse_json_array(text: str) -> list[dict]:
    import json

    m = re.search(r"\[.*\]", text, re.DOTALL)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def get_reranker(db: Session):
    if ClaudeReranker.is_enabled() and budget.can_spend(db):
        return ClaudeReranker()
    return HeuristicReranker()
