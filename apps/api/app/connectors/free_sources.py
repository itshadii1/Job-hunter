"""Free, key-less job sources: Remotive, Jobicy, Arbeitnow.

These public JSON APIs need no credentials, so a fresh deploy fetches real
postings out of the box — Adzuna (keyed) remains the richest source when
configured. All three are remote-first boards; every job links back to the
original posting per each API's terms.

Each connector parses defensively: a missing field never raises, and the
orchestrator already isolates a failing source from the rest of the run.
"""
from __future__ import annotations

from datetime import datetime

import httpx

from app.config import get_settings
from app.connectors.base import JobConnector, JobQuery, RawJob
from app.connectors.company_boards import _strip_html

_HEADERS = {"User-Agent": "JobHunterAI/1.0 (job search aggregator)"}
_TIMEOUT = 15.0


def _get_json(url: str, params: dict | None = None) -> dict | list:
    with httpx.Client(timeout=_TIMEOUT, headers=_HEADERS, follow_redirects=True) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _keyword_match(keywords: str, *fields: str | None) -> bool:
    """True when any keyword token appears in any of the fields."""
    tokens = [t for t in keywords.lower().split() if len(t) > 1]
    if not tokens:
        return True
    haystack = " ".join(f.lower() for f in fields if f)
    return any(t in haystack for t in tokens)


class _FreeSource(JobConnector):
    """Shared availability switch for the key-less sources."""

    def is_available(self) -> bool:
        return get_settings().enable_free_sources


class RemotiveConnector(_FreeSource):
    """https://remotive.com/api/remote-jobs — remote jobs worldwide, no key."""

    name = "remotive"

    def search(self, query: JobQuery) -> list[RawJob]:
        data = _get_json(
            "https://remotive.com/api/remote-jobs",
            {"search": query.keywords, "limit": min(query.limit, 50)},
        )
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
        # Remotive's search is loose and it ignores `limit`, so re-filter
        # against the keywords and clamp locally.
        out = [
            self._to_raw(j) for j in jobs
            if j.get("url") and _keyword_match(query.keywords, j.get("title"),
                                              j.get("category"), " ".join(j.get("tags") or []))
        ]
        return out[: query.limit]

    def _to_raw(self, j: dict) -> RawJob:
        return RawJob(
            source=self.name,
            external_id=str(j.get("id", "")),
            title=(j.get("title") or "Untitled").strip(),
            company=j.get("company_name"),
            location=j.get("candidate_required_location") or "Remote",
            remote=True,
            description=_strip_html(j.get("description")),
            url=j.get("url", ""),
            posted_at=_parse_iso(j.get("publication_date")),
            raw={
                "category": j.get("category"),
                "job_type": j.get("job_type"),
                "salary_text": j.get("salary") or None,
            },
        )


class JobicyConnector(_FreeSource):
    """https://jobicy.com/api/v2/remote-jobs — remote jobs with salary data, no key."""

    name = "jobicy"

    # Map common location hints to Jobicy geo filters.
    _GEO_HINTS = {
        "india": "india", "usa": "usa", "united states": "usa", "canada": "canada",
        "uk": "uk", "united kingdom": "uk", "europe": "europe", "germany": "germany",
        "australia": "australia", "singapore": "singapore", "france": "france",
    }

    def search(self, query: JobQuery) -> list[RawJob]:
        params: dict = {"count": min(query.limit, 50)}
        # Jobicy's tag filter works best with a single term; use the first
        # meaningful keyword and let dedup/matching refine the rest.
        tokens = [t for t in query.keywords.split() if len(t) > 2]
        if tokens:
            params["tag"] = tokens[0]
        low = (query.location or "").lower()
        for hint, geo in self._GEO_HINTS.items():
            if hint in low:
                params["geo"] = geo
                break
        data = _get_json("https://jobicy.com/api/v2/remote-jobs", params)
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
        return [
            self._to_raw(j) for j in jobs
            if j.get("url") and _keyword_match(query.keywords, j.get("jobTitle"),
                                              j.get("jobExcerpt"), " ".join(j.get("jobIndustry") or []))
        ]

    def _to_raw(self, j: dict) -> RawJob:
        def _num(v) -> float | None:
            try:
                return float(v) if v else None
            except (TypeError, ValueError):
                return None

        return RawJob(
            source=self.name,
            external_id=str(j.get("id", "")),
            title=(j.get("jobTitle") or "Untitled").strip(),
            company=j.get("companyName"),
            location=j.get("jobGeo") or "Remote",
            remote=True,
            description=_strip_html(j.get("jobDescription") or j.get("jobExcerpt")),
            url=j.get("url", ""),
            salary_min=_num(j.get("annualSalaryMin")),
            salary_max=_num(j.get("annualSalaryMax")),
            salary_currency=j.get("salaryCurrency") or None,
            posted_at=_parse_iso(j.get("pubDate")),
            raw={"level": j.get("jobLevel"), "industry": j.get("jobIndustry")},
        )


class ArbeitnowConnector(_FreeSource):
    """https://www.arbeitnow.com/api/job-board-api — Europe-leaning board, no key.

    The API has no server-side keyword search, so results are filtered locally
    against the query's keywords.
    """

    name = "arbeitnow"

    def search(self, query: JobQuery) -> list[RawJob]:
        data = _get_json("https://www.arbeitnow.com/api/job-board-api")
        jobs = data.get("data", []) if isinstance(data, dict) else []
        out: list[RawJob] = []
        for j in jobs:
            if not j.get("url"):
                continue
            if query.remote and not j.get("remote"):
                continue
            if not _keyword_match(query.keywords, j.get("title"),
                                  " ".join(j.get("tags") or []), j.get("description")):
                continue
            out.append(self._to_raw(j))
            if len(out) >= query.limit:
                break
        return out

    def _to_raw(self, j: dict) -> RawJob:
        posted = None
        try:
            if j.get("created_at"):
                posted = datetime.fromtimestamp(int(j["created_at"]))
        except (TypeError, ValueError, OSError):
            posted = None
        return RawJob(
            source=self.name,
            external_id=str(j.get("slug", "")),
            title=(j.get("title") or "Untitled").strip(),
            company=j.get("company_name"),
            location=j.get("location") or None,
            remote=bool(j.get("remote")),
            description=_strip_html(j.get("description")),
            url=j.get("url", ""),
            posted_at=posted,
            raw={"tags": j.get("tags"), "job_types": j.get("job_types")},
        )
