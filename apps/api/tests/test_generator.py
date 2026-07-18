from app.ai.generator import HeuristicGenerator, ats_score
from app.models import Job, Profile


def _job() -> Job:
    return Job(
        id=1,
        title="Backend Engineer",
        company_name="Acme",
        description="We want Python, FastAPI, Kubernetes and PostgreSQL experience.",
        url="http://x",
        source="mock",
        external_id="1",
        dedup_hash="h",
    )


def _profile() -> Profile:
    return Profile(
        full_name="Ada Lovelace",
        headline="Backend engineer",
        summary="Ten years building APIs.",
        skills=["Python", "FastAPI", "Docker"],
    )


def test_ats_score_reflects_keyword_coverage():
    job = _job()  # JD skills: python, fastapi, kubernetes, postgresql
    assert ats_score(job, "python fastapi kubernetes postgresql") == 100
    assert ats_score(job, "python fastapi") == 50
    assert ats_score(job, "nothing relevant here") == 0


def test_heuristic_resume_is_truthful_and_jd_ordered():
    gen = HeuristicGenerator()
    out = gen.generate(_profile(), _job(), "resume")

    assert out.model == "template-v1"
    # Only real skills appear — never a skill the profile lacks (e.g. kubernetes).
    assert "Kubernetes" not in out.content and "kubernetes" not in out.content.lower()
    # JD-relevant skills lead the Skills line (reframing, not invention).
    skills_line = next(l for l in out.content.splitlines() if l.startswith("Python"))
    assert skills_line.index("Python") < skills_line.index("Docker")
    assert 0 <= out.ats_score <= 100


def test_heuristic_cover_letter_mentions_role_company_and_overlap():
    gen = HeuristicGenerator()
    out = gen.generate(_profile(), _job(), "cover_letter")
    assert "Backend Engineer" in out.content
    assert "Acme" in out.content
    assert "Python" in out.content or "FastAPI" in out.content
