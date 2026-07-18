"""Document generation — tailored resume + cover letter per job.

Mirrors the reranker's philosophy: works with **zero keys** via a truthful,
template-based heuristic generator, and transparently upgrades to **Claude
Sonnet** (with prompt caching on the resume + the daily budget guard) when a
key is configured and budget remains.

Product-integrity rule (enforced in the prompt AND structurally in the
heuristic path): tailoring only reframes real profile facts to match a JD's
language. It never invents employers, titles, dates, or skills.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai import budget
from app.ai.reranker import _job_skills, _resume_context
from app.config import get_settings
from app.models import Job, Profile

# Document kinds we can generate.
DOC_KINDS = ("resume", "cover_letter")


@dataclass
class Generated:
    content: str  # markdown
    model: str
    ats_score: int | None  # 0..100 keyword-coverage estimate; None for non-tailoring docs


def ats_score(job: Job, doc_text: str) -> int:
    """Deterministic, free 0..100 estimate of how well `doc_text` echoes the
    job's must-have skills. This is the same skill extraction the matcher uses,
    so the score is consistent with the fit analysis the user already saw."""
    jd_skills = _job_skills(job)
    if not jd_skills:
        return 100  # nothing to cover
    text = doc_text.lower()
    covered = sum(1 for s in jd_skills if s in text)
    return round(100 * covered / len(jd_skills))


def _overlap_skills(profile: Profile, job: Job) -> list[str]:
    """Profile skills the JD asks for, in the profile's original casing."""
    jd_skills = _job_skills(job)  # lowercased lexicon hits
    return [s for s in (profile.skills or []) if s.lower() in jd_skills]


class HeuristicGenerator:
    """Zero-cost, truthful generator. Assembles documents purely from profile
    facts, surfacing the skills the candidate *actually has* that the JD wants."""

    name = "template-v1"

    def generate(self, profile: Profile, job: Job, kind: str) -> Generated:
        overlap = _overlap_skills(profile, job)
        company = job.company_name or "the company"
        name = profile.full_name or "Candidate"

        if kind == "cover_letter":
            content = self._cover_letter(profile, job, name, company, overlap)
        else:
            content = self._resume(profile, job, name, overlap)

        return Generated(content=content, model=self.name, ats_score=ats_score(job, content))

    def _cover_letter(
        self, profile: Profile, job: Job, name: str, company: str, overlap: list[str]
    ) -> str:
        strengths = ", ".join(overlap[:6]) if overlap else "the skills in my background"
        headline = profile.headline or "an engineer"
        lines = [
            "Dear Hiring Manager,",
            "",
            f"I'm excited to apply for the {job.title} role at {company}. As {headline}, "
            f"I bring hands-on experience with {strengths}, which map directly to what this "
            "role calls for.",
            "",
        ]
        if profile.summary:
            lines += [profile.summary.strip(), ""]
        if overlap:
            lines += [
                "A few points of direct relevance:",
                *[f"- Practical experience with **{s}**." for s in overlap[:5]],
                "",
            ]
        lines += [
            f"I'd welcome the chance to discuss how my background fits {company}'s needs.",
            "",
            "Best regards,",
            name,
        ]
        return "\n".join(lines)

    def _resume(self, profile: Profile, job: Job, name: str, overlap: list[str]) -> str:
        prof_skills = self._ordered_skills(profile, overlap)
        parts = [f"# {name}"]
        if profile.headline:
            parts.append(f"_{profile.headline}_")
        contact = " · ".join(
            x for x in [profile.email, profile.phone, profile.location] if x
        )
        if contact:
            parts.append(contact)
        parts.append("")
        if profile.summary:
            parts += ["## Summary", profile.summary.strip(), ""]
        if prof_skills:
            # Skills reordered so JD-relevant ones lead — reframing, not invention.
            parts += ["## Skills", ", ".join(prof_skills), ""]
        parts += [
            f"> Tailored for **{job.title}**"
            + (f" at {job.company_name}" if job.company_name else "")
            + ". Built from your profile — facts unchanged.",
        ]
        return "\n".join(parts)

    @staticmethod
    def _ordered_skills(profile: Profile, overlap: list[str]) -> list[str]:
        """JD-relevant skills first (in the profile's real casing), rest after."""
        overlap_set = {s.lower() for s in overlap}
        lead, rest = [], []
        for s in profile.skills or []:
            (lead if s.lower() in overlap_set else rest).append(s)
        return lead + rest


class ClaudeGenerator:
    """Sonnet generation with resume prompt-caching and the shared budget guard.

    Constructed only when a key is present; `generate` re-checks the budget and
    falls back to the heuristic generator if the daily cap is already hit."""

    def __init__(self) -> None:
        self.name = get_settings().generation_model
        self._fallback = HeuristicGenerator()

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

    def generate(self, profile: Profile, job: Job, kind: str, db: Session) -> Generated:
        if not budget.can_spend(db):
            return self._fallback.generate(profile, job, kind)

        import anthropic  # lazy: optional dep

        s = get_settings()
        client = anthropic.Anthropic(api_key=s.anthropic_api_key)

        resume_context = _resume_context(profile)
        jd = (
            f"{job.title} @ {job.company_name or 'N/A'}"
            f"{' · ' + job.location if job.location else ''}\n\n{(job.description or '')[:3000]}"
        )
        if kind == "cover_letter":
            task = (
                "Write a concise, specific cover letter (3-4 short paragraphs) for this job, "
                "in the candidate's voice. Ground every claim in the resume."
            )
        else:
            task = (
                "Produce an ATS-friendly, JD-tailored resume in clean markdown. Reorder and "
                "reword the candidate's REAL experience to echo the job's language and keywords. "
                "Use standard sections (Summary, Skills, Experience, Education)."
            )

        system = [
            {
                "type": "text",
                "text": (
                    "You are an expert resume writer and career coach. CRITICAL RULE: you may "
                    "only reframe facts already present in the candidate's resume. Never invent "
                    "employers, titles, dates, degrees, or skills the candidate does not have. "
                    "Output only the document in markdown — no preamble, no commentary."
                ),
            },
            {
                "type": "text",
                "text": f"CANDIDATE RESUME:\n{resume_context}",
                "cache_control": {"type": "ephemeral"},  # cache the resume across doc requests
            },
        ]
        user = f"JOB POSTING:\n{jd}\n\nTASK: {task}"

        msg = client.messages.create(
            model=s.generation_model,
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": user}],
        )

        in_tok = msg.usage.input_tokens
        out_tok = msg.usage.output_tokens
        cost = budget.estimate_cost(
            s.sonnet_input_usd_per_mtok, s.sonnet_output_usd_per_mtok, in_tok, out_tok
        )
        budget.log_usage(db, s.generation_model, in_tok, out_tok, cost)

        content = "".join(b.text for b in msg.content if b.type == "text").strip()
        if not content:  # empty completion — don't hand back a blank doc
            return self._fallback.generate(profile, job, kind)
        return Generated(content=content, model=self.name, ats_score=ats_score(job, content))


def generate_doc(db: Session, profile: Profile, job: Job, kind: str) -> Generated:
    """Generate one document, choosing Sonnet when available + in budget, else the
    truthful template generator. Both paths return the same `Generated` shape."""
    if kind not in DOC_KINDS:
        raise ValueError(f"unknown doc kind: {kind!r}")
    if ClaudeGenerator.is_enabled() and budget.can_spend(db):
        return ClaudeGenerator().generate(profile, job, kind, db)
    return HeuristicGenerator().generate(profile, job, kind)
