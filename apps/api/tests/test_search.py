from app.connectors.adzuna import resolve_country
from app.connectors.base import JobQuery, RawJob
from app.connectors.mock import MockConnector
from app.services.search import _dedup


def test_mock_connector_is_available_and_returns_jobs():
    conn = MockConnector()
    assert conn.is_available()
    jobs = conn.search(JobQuery(keywords="Backend Engineer", location="Remote", remote=True, limit=10))
    assert len(jobs) > 0
    assert all(j.source == "mock" for j in jobs)
    assert all(j.url.startswith("http") for j in jobs)


def test_dedup_collapses_same_role_across_sources():
    a = RawJob(source="mock", external_id="1", title="Backend Engineer", company="Acme", url="http://a")
    b = RawJob(source="adzuna", external_id="9", title="Backend  Engineer!", company="acme", url="http://b")
    c = RawJob(source="mock", external_id="2", title="Frontend Engineer", company="Acme", url="http://c")
    out = _dedup([a, b, c])
    assert len(out) == 2  # a and b collapse; c distinct
    assert out[0].external_id == "1"  # first wins


def test_resolve_country_from_location():
    assert resolve_country("Bengaluru, India", "us") == "in"
    assert resolve_country("London", "us") == "gb"
    assert resolve_country("Remote, US", "in") == "us"
    assert resolve_country("somewhere unknown", "in") == "in"  # falls back to default
