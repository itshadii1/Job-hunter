from app.connectors.company_boards import (
    fetch_board,
    parse_ashby,
    parse_greenhouse,
    parse_lever,
)


def test_parse_greenhouse_normalizes_and_strips_html():
    data = {
        "jobs": [
            {
                "id": 123,
                "title": "  Backend Engineer  ",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                "location": {"name": "Remote - US"},
                "content": "&lt;p&gt;Build <b>APIs</b> with Python&lt;/p&gt;",
                "updated_at": "2026-07-01T10:00:00Z",
            }
        ]
    }
    jobs = parse_greenhouse("acme", data)
    assert len(jobs) == 1
    j = jobs[0]
    assert j.source == "greenhouse"
    assert j.external_id == "acme:123"
    assert j.title == "Backend Engineer"
    assert j.company == "Acme"
    assert j.remote is True
    assert "<" not in (j.description or "")  # HTML stripped
    assert "Python" in j.description
    assert j.posted_at is not None


def test_parse_lever_uses_epoch_and_categories():
    data = [
        {
            "id": "abc",
            "text": "Staff Engineer",
            "hostedUrl": "https://jobs.lever.co/acme/abc",
            "categories": {"location": "Berlin", "commitment": "Full-time", "team": "Platform"},
            "descriptionPlain": "Work on platform.",
            "createdAt": 1_700_000_000_000,
        }
    ]
    jobs = parse_lever("acme", data)
    assert jobs[0].external_id == "acme:abc"
    assert jobs[0].location == "Berlin"
    assert jobs[0].posted_at is not None
    assert jobs[0].raw["team"] == "Platform"


def test_parse_ashby_handles_remote_flag():
    data = {
        "jobs": [
            {
                "id": "xyz",
                "title": "ML Engineer",
                "location": "San Francisco",
                "isRemote": True,
                "jobUrl": "https://jobs.ashbyhq.com/acme/xyz",
                "descriptionPlain": "Do ML.",
                "publishedAt": "2026-06-15T00:00:00Z",
            }
        ]
    }
    jobs = parse_ashby("acme", data)
    assert jobs[0].source == "ashby"
    assert jobs[0].remote is True
    assert jobs[0].url.endswith("/xyz")


def test_parse_skips_entries_without_id():
    assert parse_greenhouse("acme", {"jobs": [{"title": "No id"}]}) == []
    assert parse_lever("acme", [{"text": "No id"}]) == []
    assert parse_ashby("acme", {"jobs": [{"title": "No id"}]}) == []


def test_fetch_board_unknown_provider_is_soft():
    assert fetch_board("bogus", "acme") == []
    assert fetch_board("greenhouse", "") == []
