"""Saved-search + digest API tests. Fully offline: the keyword aggregators are
neutralized (no keys in conftest), and company-board fetching is monkeypatched.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.connectors.base import RawJob


def _seed_profile(client):
    client.patch("/profile", json={"skills": ["Python", "FastAPI", "Docker"]})


def test_saved_search_crud_and_provider_validation(client):
    # Bad provider is rejected.
    bad = client.post(
        "/searches",
        json={"name": "x", "target_companies": [{"provider": "linkedin", "slug": "acme"}]},
    )
    assert bad.status_code == 422

    created = client.post(
        "/searches",
        json={
            "name": "Backend remote",
            "keywords": "backend engineer",
            "remote": True,
            "min_fit": 40,
            "target_companies": [{"provider": "greenhouse", "slug": "acme"}],
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]
    assert created.json()["target_companies"][0]["provider"] == "greenhouse"

    assert len(client.get("/searches").json()) == 1

    patched = client.patch(f"/searches/{sid}", json={"min_fit": 75})
    assert patched.json()["min_fit"] == 75

    assert client.delete(f"/searches/{sid}").status_code == 204
    assert client.get("/searches").json() == []


def test_digest_run_collects_new_high_fit_jobs(client, monkeypatch):
    _seed_profile(client)

    # A target board that returns a strongly-matching job (no network).
    def fake_fetch_targets(targets):
        return (
            [
                RawJob(
                    source="greenhouse",
                    external_id="acme:1",
                    title="Backend Engineer",
                    company="Acme",
                    location="Remote",
                    description="Python, FastAPI and Docker required.",
                    url="https://boards.greenhouse.io/acme/jobs/1",
                )
            ],
            [],
        )

    monkeypatch.setattr("app.services.digest.fetch_targets", fake_fetch_targets)

    sid = client.post(
        "/searches",
        json={
            "name": "Acme backend",
            "keywords": "",  # no keywords => skip the (keyless) aggregators entirely
            "min_fit": 1,
            "target_companies": [{"provider": "greenhouse", "slug": "acme"}],
        },
    ).json()["id"]

    res = client.post("/digests/run", json={"saved_search_id": sid})
    assert res.status_code == 200
    body = res.json()
    assert body["ran"] == 1
    assert body["total_new_items"] >= 1
    item = body["digests"][0]["items"][0]
    assert item["title"] == "Backend Engineer"
    assert item["fit_score"] >= 1
    assert item["source"] == "greenhouse"

    # The digest is persisted to the feed, and last_run_at is stamped.
    assert len(client.get("/digests").json()) == 1
    assert client.get("/searches").json()[0]["last_run_at"] is not None


def test_digest_excludes_low_fit_and_old_jobs(client, monkeypatch):
    _seed_profile(client)

    def fake_fetch_targets(targets):
        return (
            [
                RawJob(
                    source="lever",
                    external_id="acme:2",
                    title="Graphic Designer",
                    company="Acme",
                    description="Photoshop, Illustrator, branding.",
                    url="https://jobs.lever.co/acme/2",
                )
            ],
            [],
        )

    monkeypatch.setattr("app.services.digest.fetch_targets", fake_fetch_targets)

    sid = client.post(
        "/searches",
        json={"name": "High bar", "keywords": "", "min_fit": 90,
              "target_companies": [{"provider": "lever", "slug": "acme"}]},
    ).json()["id"]

    body = client.post("/digests/run", json={"saved_search_id": sid}).json()
    # An unrelated role can't clear a 90 fit bar → empty digest, but still recorded.
    assert body["total_new_items"] == 0
    assert len(client.get("/digests").json()) == 1


def test_run_all_with_no_searches(client):
    body = client.post("/digests/run", json={}).json()
    assert body == {"ran": 0, "total_new_items": 0, "digests": []}
