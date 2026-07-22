"""Adzuna connector — a free multi-country job aggregator.

Get free credentials at https://developer.adzuna.com/ and set ADZUNA_APP_ID /
ADZUNA_APP_KEY. Country is chosen from the query's location (geography is
user-driven), falling back to DEFAULT_COUNTRY.
"""
from __future__ import annotations

from datetime import datetime

import httpx

from app.config import get_settings
from app.connectors.base import JobConnector, JobQuery, RawJob

# Countries Adzuna supports, keyed by lowercase name / common cities.
_COUNTRY_CODES = {
    "gb", "us", "at", "au", "be", "br", "ca", "ch", "de", "es",
    "fr", "in", "it", "mx", "nl", "nz", "pl", "sg", "za",
}
_LOCATION_HINTS = {
    "india": "in", "bangalore": "in", "bengaluru": "in", "mumbai": "in", "delhi": "in",
    "hyderabad": "in", "pune": "in", "chennai": "in", "gurgaon": "in", "noida": "in",
    "united states": "us", "usa": "us", "new york": "us", "san francisco": "us", "seattle": "us",
    "united kingdom": "gb", "uk": "gb", "london": "gb",
    "canada": "ca", "toronto": "ca", "australia": "au", "sydney": "au",
    "germany": "de", "berlin": "de", "france": "fr", "paris": "fr",
    "singapore": "sg", "netherlands": "nl", "amsterdam": "nl",
}
_BASE = "https://api.adzuna.com/v1/api/jobs"

# "Remote" is a working arrangement, not a place. Adzuna's `where` is a strict
# geographic filter, so passing these through matches no location and returns
# nothing — they become a keyword instead.
_NON_GEOGRAPHIC = {"remote", "anywhere", "work from home", "wfh", "worldwide"}


def resolve_country(location: str, default: str) -> str:
    low = (location or "").lower()
    for hint, code in _LOCATION_HINTS.items():
        if hint in low:
            return code
    # explicit 2-letter code at the end, e.g. "Remote, US"
    tail = low.replace(",", " ").split()
    for tok in tail:
        if tok in _COUNTRY_CODES:
            return tok
    return default if default in _COUNTRY_CODES else "us"


class AdzunaConnector(JobConnector):
    name = "adzuna"

    def is_available(self) -> bool:
        s = get_settings()
        return bool(s.adzuna_app_id and s.adzuna_app_key)

    def search(self, query: JobQuery) -> list[RawJob]:
        s = get_settings()
        country = resolve_country(query.location, s.default_country)

        location = (query.location or "").strip()
        wants_remote = query.remote or location.lower() in _NON_GEOGRAPHIC

        keywords = query.keywords.strip()
        if wants_remote and "remote" not in keywords.lower():
            keywords = f"{keywords} remote".strip()

        params = {
            "app_id": s.adzuna_app_id,
            "app_key": s.adzuna_app_key,
            "results_per_page": min(query.limit, 50),
            "what": keywords,
            "content-type": "application/json",
        }
        if location and location.lower() not in _NON_GEOGRAPHIC:
            params["where"] = location
        if query.max_days_old:
            params["max_days_old"] = query.max_days_old

        url = f"{_BASE}/{country}/search/1"
        with httpx.Client(timeout=20) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        return [self._to_raw(item, query) for item in data.get("results", [])]

    def _to_raw(self, item: dict, query: JobQuery) -> RawJob:
        loc = (item.get("location") or {}).get("display_name")
        remote = query.remote or "remote" in (item.get("title", "") + (loc or "")).lower()
        return RawJob(
            source=self.name,
            external_id=str(item.get("id")),
            title=item.get("title", "Untitled").strip(),
            company=(item.get("company") or {}).get("display_name"),
            location=loc,
            remote=remote,
            description=item.get("description"),
            url=item.get("redirect_url", ""),
            salary_min=item.get("salary_min"),
            salary_max=item.get("salary_max"),
            salary_currency=item.get("salary_currency") or None,
            posted_at=_parse_dt(item.get("created")),
            raw={"category": (item.get("category") or {}).get("label")},
        )


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
