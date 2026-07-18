"""End-to-end tracker tests against a real (SQLite) app via TestClient.

Runs with zero keys and no network: jobs are seeded straight into the DB and
doc generation uses the truthful heuristic generator.
"""
import itertools

_ext = itertools.count(1)


def _seed_job(client) -> int:
    """Insert a job directly (network-free) and return its id."""
    from app.database import SessionLocal
    from app.models import Job

    n = next(_ext)
    db = SessionLocal()
    try:
        job = Job(
            source="test",
            external_id=f"t{n}",
            dedup_hash=f"h{n}",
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


def test_save_is_idempotent_and_logs_creation(client):
    job_id = _seed_job(client)

    r1 = client.post("/applications", json={"job_id": job_id})
    assert r1.status_code == 201
    card = r1.json()
    assert card["status"] == "saved"
    assert any(e["kind"] == "created" for e in card["events"])

    # Saving the same job again returns the same card, not a duplicate.
    r2 = client.post("/applications", json={"job_id": job_id})
    assert r2.json()["id"] == card["id"]
    assert len(client.get("/applications").json()) == 1


def test_status_change_and_notes_append_timeline(client):
    job_id = _seed_job(client)
    app_id = client.post("/applications", json={"job_id": job_id}).json()["id"]

    moved = client.patch(f"/applications/{app_id}", json={"status": "applied"}).json()
    assert moved["status"] == "applied"
    assert any(e["kind"] == "status_change" and "→ applied" in (e["detail"] or "") for e in moved["events"])

    noted = client.patch(f"/applications/{app_id}", json={"notes": "Referred by a friend"}).json()
    assert noted["notes"] == "Referred by a friend"
    assert any(e["kind"] == "note" for e in noted["events"])


def test_invalid_status_rejected(client):
    job_id = _seed_job(client)
    app_id = client.post("/applications", json={"job_id": job_id}).json()["id"]
    assert client.patch(f"/applications/{app_id}", json={"status": "bogus"}).status_code == 422


def test_board_groups_by_status_in_order(client):
    job_id = _seed_job(client)
    app_id = client.post("/applications", json={"job_id": job_id}).json()["id"]
    client.patch(f"/applications/{app_id}", json={"status": "interviewing"})

    board = client.get("/applications/board").json()
    statuses = [c["status"] for c in board["columns"]]
    assert statuses == ["saved", "applied", "interviewing", "offer", "rejected", "closed"]
    interviewing = next(c for c in board["columns"] if c["status"] == "interviewing")
    assert len(interviewing["applications"]) == 1


def test_generate_doc_produces_content_and_logs(client):
    job_id = _seed_job(client)
    app_id = client.post("/applications", json={"job_id": job_id}).json()["id"]

    res = client.post(f"/applications/{app_id}/docs", json={"kind": "cover_letter"})
    assert res.status_code == 201
    doc = res.json()
    assert doc["kind"] == "cover_letter"
    assert doc["content"].strip()
    assert doc["model"] == "template-v1"  # heuristic path (no key)
    assert 0 <= doc["ats_score"] <= 100

    card = client.get(f"/applications/{app_id}").json()
    assert len(card["docs"]) == 1
    assert any(e["kind"] == "doc_generated" for e in card["events"])


def test_delete_removes_card(client):
    job_id = _seed_job(client)
    app_id = client.post("/applications", json={"job_id": job_id}).json()["id"]
    assert client.delete(f"/applications/{app_id}").status_code == 204
    assert client.get(f"/applications/{app_id}").status_code == 404
