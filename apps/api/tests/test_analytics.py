"""Analytics + interview-prep API tests (offline via conftest key-neutralization)."""
import itertools

_ext = itertools.count(1)


def _seed_job(client) -> int:
    from app.database import SessionLocal
    from app.models import Job

    n = next(_ext)
    db = SessionLocal()
    try:
        job = Job(
            source="test",
            external_id=f"a{n}",
            dedup_hash=f"ah{n}",
            title="Backend Engineer",
            company_name="Acme",
            description="We want Python, FastAPI, Kubernetes and PostgreSQL experience.",
            url="http://example.com/job",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job.id
    finally:
        db.close()


def _card(client, status="saved") -> int:
    jid = _seed_job(client)
    aid = client.post("/applications", json={"job_id": jid}).json()["id"]
    if status != "saved":
        client.patch(f"/applications/{aid}", json={"status": status})
    return aid


def test_empty_funnel(client):
    f = client.get("/analytics/funnel").json()
    assert f["total"] == 0
    assert f["response_rate"] == 0.0
    assert f["by_status"]["saved"] == 0


def test_funnel_rates_computed_over_submitted(client):
    # 1 saved (not submitted), 2 applied, 1 interviewing, 1 offer, 1 rejected.
    _card(client, "saved")
    _card(client, "applied")
    _card(client, "applied")
    _card(client, "interviewing")
    _card(client, "offer")
    _card(client, "rejected")

    f = client.get("/analytics/funnel").json()
    assert f["total"] == 6
    assert f["submitted"] == 5  # everything except the lone "saved"
    # responses = interviewing + offer + rejected = 3
    assert f["responses"] == 3
    assert f["response_rate"] == round(100 * 3 / 5, 1)
    # interviews (positive) = interviewing + offer = 2
    assert f["interview_rate"] == round(100 * 2 / 5, 1)
    assert f["offers"] == 1
    assert f["offer_rate"] == round(100 * 1 / 5, 1)


def test_prep_generation_via_docs_endpoint(client):
    client.patch("/profile", json={"skills": ["Python", "FastAPI", "Docker"]})
    aid = _card(client, "interviewing")

    for kind in ("company_brief", "interview_questions"):
        res = client.post(f"/applications/{aid}/docs", json={"kind": kind})
        assert res.status_code == 201, kind
        doc = res.json()
        assert doc["kind"] == kind
        assert doc["content"].strip()
        assert doc["ats_score"] is None  # prep has no ATS score
        assert doc["model"] == "template-v1"

    # Both prep docs count toward docs_generated in analytics.
    assert client.get("/analytics/funnel").json()["docs_generated"] == 2

    # Invalid kind still rejected.
    assert client.post(f"/applications/{aid}/docs", json={"kind": "nope"}).status_code == 422
