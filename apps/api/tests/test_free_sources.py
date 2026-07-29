from app.connectors.base import JobQuery
from app.connectors.free_sources import (
    ArbeitnowConnector,
    JobicyConnector,
    RemotiveConnector,
    _keyword_match,
)


def test_keyword_match_any_token():
    assert _keyword_match("backend engineer", "Senior Backend Developer")
    assert _keyword_match("backend engineer", None, "Platform Engineer role")
    assert not _keyword_match("backend engineer", "Sales Manager", "retail")
    assert _keyword_match("", "anything")  # no keywords => everything passes


def test_remotive_parse_and_filter(monkeypatch):
    payload = {
        "jobs": [
            {
                "id": 1, "url": "https://remotive.com/j/1", "title": "Backend Engineer",
                "company_name": "Acme", "candidate_required_location": "Worldwide",
                "description": "<p>Build <b>APIs</b></p>", "category": "Software Development",
                "tags": ["python"], "publication_date": "2026-07-01T10:00:00",
                "salary": "$100k", "job_type": "full_time",
            },
            {
                "id": 2, "url": "https://remotive.com/j/2", "title": "Sales Rep",
                "company_name": "Other", "category": "Sales", "tags": [],
            },
        ]
    }
    monkeypatch.setattr("app.connectors.free_sources._get_json", lambda *a, **k: payload)
    jobs = RemotiveConnector().search(JobQuery(keywords="backend engineer", remote=True))
    assert len(jobs) == 1
    j = jobs[0]
    assert j.source == "remotive" and j.remote is True
    assert j.company == "Acme"
    assert "<" not in (j.description or "") and "APIs" in j.description
    assert j.posted_at is not None
    assert j.raw["salary_text"] == "$100k"


def test_jobicy_parse_salary_and_geo(monkeypatch):
    captured = {}

    def fake_get(url, params=None):
        captured.update(params or {})
        return {
            "jobs": [
                {
                    "id": 9, "url": "https://jobicy.com/j/9", "jobTitle": "Backend Developer",
                    "companyName": "Beta", "jobGeo": "USA", "jobExcerpt": "APIs in Python",
                    "annualSalaryMin": "90000", "annualSalaryMax": "120000",
                    "salaryCurrency": "USD", "pubDate": "2026-07-02 08:00:00",
                    "jobLevel": "Senior", "jobIndustry": ["Engineering"],
                }
            ]
        }

    monkeypatch.setattr("app.connectors.free_sources._get_json", fake_get)
    jobs = JobicyConnector().search(JobQuery(keywords="backend", location="USA", limit=5))
    assert captured.get("geo") == "usa"
    assert captured.get("tag") == "backend"
    assert len(jobs) == 1
    j = jobs[0]
    assert j.salary_min == 90000 and j.salary_max == 120000 and j.salary_currency == "USD"


def test_arbeitnow_local_filtering(monkeypatch):
    payload = {
        "data": [
            {"slug": "a", "url": "https://arbeitnow.com/a", "title": "Backend Engineer",
             "company_name": "Gamma", "remote": True, "tags": ["python"],
             "location": "Berlin", "description": "APIs", "created_at": 1751364000},
            {"slug": "b", "url": "https://arbeitnow.com/b", "title": "Backend Engineer (onsite)",
             "company_name": "Delta", "remote": False, "tags": [], "description": "x"},
            {"slug": "c", "url": "https://arbeitnow.com/c", "title": "Chef",
             "company_name": "Resto", "remote": True, "tags": [], "description": "cooking"},
        ]
    }
    monkeypatch.setattr("app.connectors.free_sources._get_json", lambda *a, **k: payload)
    jobs = ArbeitnowConnector().search(JobQuery(keywords="backend", remote=True, limit=10))
    assert [j.external_id for j in jobs] == ["a"]  # onsite + non-matching filtered out
    assert jobs[0].posted_at is not None


def test_free_sources_respect_kill_switch(monkeypatch):
    from app import config

    monkeypatch.setenv("ENABLE_FREE_SOURCES", "false")
    config.get_settings.cache_clear()
    try:
        assert not RemotiveConnector().is_available()
        assert not JobicyConnector().is_available()
        assert not ArbeitnowConnector().is_available()
    finally:
        config.get_settings.cache_clear()
