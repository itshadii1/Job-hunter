"""Interview prep generation (Phase 6).

Two artefacts per job, produced when a candidate reaches the interview stage:
  - **company_brief**   — a role/company brief grounded in the job posting.
  - **interview_questions** — likely questions from the JD, each paired with a
    talking point drawn from the candidate's *real* overlapping experience.

Same philosophy as the doc generator: free + truthful heuristic by default,
Claude (budget-guarded, resume-cached) when a key is available. Prep artefacts
carry no ATS score (`ats_score=None`).

Truthfulness: the brief reasons only from the posting text — it never invents
external facts about the company (funding, headcount, etc.). Talking points only
reference skills the candidate actually lists.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.ai import budget
from app.ai.generator import Generated, _overlap_skills
from app.ai.reranker import _job_skills, _resume_context
from app.config import get_settings
from app.models import Job, Profile

PREP_KINDS = ("company_brief", "interview_questions")


class HeuristicPrep:
    """Zero-cost prep from the posting + the candidate's real skills."""

    name = "template-v1"

    def generate(self, profile: Profile, job: Job, kind: str) -> Generated:
        if kind == "company_brief":
            content = self._brief(profile, job)
        else:
            content = self._questions(profile, job)
        return Generated(content=content, model=self.name, ats_score=None)

    def _brief(self, profile: Profile, job: Job) -> str:
        company = job.company_name or "the company"
        jd_skills = sorted(_job_skills(job))
        overlap = _overlap_skills(profile, job)
        lines = [
            f"# Interview brief — {job.title} at {company}",
            "",
            "> Grounded in the job posting. Verify company specifics (funding, team, "
            "product) from official sources before the interview.",
            "",
            "## The role",
            f"- Title: **{job.title}**"
            + (f" · {job.location}" if job.location else "")
            + (" · remote" if job.remote else ""),
        ]
        if jd_skills:
            lines.append(f"- Emphasised in the posting: {', '.join(jd_skills[:10])}.")
        lines += ["", "## Where you line up"]
        if overlap:
            lines.append(f"- Direct overlap: {', '.join(overlap)} — lead with these.")
        else:
            lines.append("- No direct keyword overlap; frame transferable experience.")
        gaps = [s for s in jd_skills if s not in {o.lower() for o in overlap}]
        if gaps:
            lines.append(f"- Be ready to address: {', '.join(gaps[:6])}.")
        lines += [
            "",
            "## Smart questions to ask them",
            "- What does success in this role look like at 3 and 6 months?",
            "- How is the team structured, and how are decisions made?",
            "- What are the biggest technical challenges on the roadmap?",
        ]
        return "\n".join(lines)

    def _questions(self, profile: Profile, job: Job) -> str:
        overlap = _overlap_skills(profile, job)
        jd_skills = sorted(_job_skills(job))
        company = job.company_name or "the company"
        lines = [f"# Likely questions — {job.title} at {company}", ""]

        lines += ["## Behavioural", ""]
        lines += [
            "- **Tell me about yourself.** → "
            + (f"Anchor on {profile.headline}." if profile.headline else "Lead with your strongest recent role."),
            "- **Why this role / company?** → Tie your goals to what the posting emphasises.",
            "- **A hard problem you solved?** → Pick one that used "
            + (", ".join(overlap[:3]) if overlap else "your core skills") + ".",
        ]

        lines += ["", "## Technical (from the posting)", ""]
        prof_lower = {s.lower() for s in (profile.skills or [])}
        for skill in (jd_skills[:6] or ["the core stack"]):
            has = skill in prof_lower
            tag = "✅ you list this — give a concrete example" if has else "⚠️ gap — prepare an honest, transferable answer"
            lines.append(f"- Expect **{skill}** questions. ({tag})")

        lines += [
            "",
            "## Talking points (your real experience)",
        ]
        if overlap:
            lines += [f"- **{s}**: have a specific, quantified story ready." for s in overlap[:6]]
        else:
            lines.append("- Map your strongest projects to the posting's language.")
        return "\n".join(lines)


class ClaudePrep:
    """Claude prep with resume prompt-caching and the shared budget guard."""

    def __init__(self) -> None:
        self.name = get_settings().generation_model
        self._fallback = HeuristicPrep()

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
        if kind == "company_brief":
            task = (
                "Write a concise interview-prep brief in markdown: the role's focus, where this "
                "candidate lines up vs. gaps to address, and 3 sharp questions to ask the "
                "interviewer. Reason ONLY from the posting — do not invent company facts."
            )
        else:
            task = (
                "List the most likely interview questions for this job (behavioural + technical "
                "from the posting), and for each, a one-line talking point drawn strictly from the "
                "candidate's real experience. Markdown, grouped by section."
            )

        system = [
            {
                "type": "text",
                "text": (
                    "You are a sharp interview coach. Ground everything in the candidate's real "
                    "resume and the job posting; never fabricate company facts or candidate "
                    "experience. Output only the markdown document."
                ),
            },
            {
                "type": "text",
                "text": f"CANDIDATE RESUME:\n{resume_context}",
                "cache_control": {"type": "ephemeral"},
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
        if not content:
            return self._fallback.generate(profile, job, kind)
        return Generated(content=content, model=self.name, ats_score=None)


def generate_prep(db: Session, profile: Profile, job: Job, kind: str) -> Generated:
    if kind not in PREP_KINDS:
        raise ValueError(f"unknown prep kind: {kind!r}")
    if ClaudePrep.is_enabled() and budget.can_spend(db):
        return ClaudePrep().generate(profile, job, kind, db)
    return HeuristicPrep().generate(profile, job, kind)
