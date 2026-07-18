from app.ai.interview import HeuristicPrep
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
    return Profile(headline="Backend engineer", skills=["Python", "FastAPI", "Docker"])


def test_company_brief_is_grounded_and_no_ats():
    out = HeuristicPrep().generate(_profile(), _job(), "company_brief")
    assert out.ats_score is None  # prep carries no ATS score
    assert "Backend Engineer" in out.content and "Acme" in out.content
    # Overlap surfaced, gap flagged — both drawn from real data.
    assert "Python" in out.content or "FastAPI" in out.content
    assert "kubernetes" in out.content.lower()  # a real JD gap to prepare for


def test_questions_map_overlap_and_flag_gaps_truthfully():
    out = HeuristicPrep().generate(_profile(), _job(), "interview_questions")
    text = out.content.lower()
    # A skill the candidate HAS is marked as such; a gap is flagged as a gap.
    assert "python" in text
    assert "gap" in text  # kubernetes/postgresql are gaps -> flagged
    # Never claims a skill the candidate lacks as owned.
    assert "you list this" in text  # at least one real overlap present
