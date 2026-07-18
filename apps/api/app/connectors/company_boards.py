"""Tier-2 sources: public company job boards (Greenhouse, Lever, Ashby).

These expose free, public JSON per company board — the freshest, cleanest data
with zero ToS risk (unlike scraping login-walled sites). They're keyed by a
*company slug* rather than a keyword query, so they live alongside the keyword
aggregators rather than in the keyword `active_connectors` path.

Each provider is split into a **pure parser** (`parse_*`, offline-testable) and
a thin **fetcher** that does the HTTP then parses. Fetchers fail soft: a bad
board or a network blip returns `[]` (and a logged warning), never an exception
that kills a digest run.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime

import httpx

from app.config import get_settings
from app.connectors.base import RawJob

logger = logging.getLogger(__name__)

PROVIDERS = ("greenhouse", "lever", "ashby")

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str | None) -> str | None:
    if not text:
        return None
    # Cheap de-HTML for descriptions coming back as HTML (Greenhouse/Ashby).
    # Unescape entities FIRST (Greenhouse double-encodes), then drop tags.
    import html

    unescaped = html.unescape(text)
    cleaned = _TAG_RE.sub(" ", unescaped)
    return re.sub(r"\s+", " ", cleaned).strip() or None


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


# --- Greenhouse -------------------------------------------------------------
# GET https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true

def parse_greenhouse(slug: str, data: dict) -> list[RawJob]:
    company = slug.replace("-", " ").title()
    out: list[RawJob] = []
    for j in data.get("jobs", []) or []:
        jid = j.get("id")
        if jid is None:
            continue
        loc = (j.get("location") or {}).get("name")
        out.append(
            RawJob(
                source="greenhouse",
                external_id=f"{slug}:{jid}",
                title=(j.get("title") or "Untitled").strip(),
                company=company,
                location=loc,
                remote=bool(loc and "remote" in loc.lower()),
                description=_strip_html(j.get("content")),
                url=j.get("absolute_url", ""),
                posted_at=_parse_dt(j.get("updated_at") or j.get("first_published")),
                raw={"provider": "greenhouse", "slug": slug},
            )
        )
    return out


# --- Lever ------------------------------------------------------------------
# GET https://api.lever.co/v0/postings/{slug}?mode=json  -> list[posting]

def parse_lever(slug: str, data: list) -> list[RawJob]:
    company = slug.replace("-", " ").title()
    out: list[RawJob] = []
    for j in data or []:
        jid = j.get("id")
        if not jid:
            continue
        cats = j.get("categories") or {}
        loc = cats.get("location")
        posted = j.get("createdAt")
        # Lever createdAt is epoch millis.
        posted_dt = (
            datetime.fromtimestamp(posted / 1000) if isinstance(posted, (int, float)) else None
        )
        out.append(
            RawJob(
                source="lever",
                external_id=f"{slug}:{jid}",
                title=(j.get("text") or "Untitled").strip(),
                company=company,
                location=loc,
                remote=bool(
                    (cats.get("commitment") and "remote" in cats["commitment"].lower())
                    or (loc and "remote" in loc.lower())
                ),
                description=j.get("descriptionPlain") or _strip_html(j.get("description")),
                url=j.get("hostedUrl") or j.get("applyUrl", ""),
                posted_at=posted_dt,
                raw={"provider": "lever", "slug": slug, "team": cats.get("team")},
            )
        )
    return out


# --- Ashby ------------------------------------------------------------------
# GET https://api.ashbyhq.com/posting-api/job-board/{slug}  -> {"jobs": [...]}

def parse_ashby(slug: str, data: dict) -> list[RawJob]:
    company = slug.replace("-", " ").title()
    out: list[RawJob] = []
    for j in data.get("jobs", []) or []:
        jid = j.get("id") or j.get("jobId")
        if not jid:
            continue
        loc = j.get("location")
        out.append(
            RawJob(
                source="ashby",
                external_id=f"{slug}:{jid}",
                title=(j.get("title") or "Untitled").strip(),
                company=company,
                location=loc,
                remote=bool(j.get("isRemote") or (loc and "remote" in loc.lower())),
                description=j.get("descriptionPlain") or _strip_html(j.get("descriptionHtml")),
                url=j.get("jobUrl") or j.get("applyUrl", ""),
                posted_at=_parse_dt(j.get("publishedAt") or j.get("publishedDate")),
                raw={"provider": "ashby", "slug": slug, "department": j.get("department")},
            )
        )
    return out


_ENDPOINTS = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true", parse_greenhouse),
    "lever": ("https://api.lever.co/v0/postings/{slug}?mode=json", parse_lever),
    "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{slug}", parse_ashby),
}


def fetch_board(provider: str, slug: str) -> list[RawJob]:
    """Fetch one company board. Fails soft: returns [] on any error."""
    provider = provider.lower().strip()
    slug = slug.strip()
    if provider not in _ENDPOINTS or not slug:
        logger.warning("unknown board provider/slug: %s/%s", provider, slug)
        return []
    url_tmpl, parser = _ENDPOINTS[provider]
    url = url_tmpl.format(slug=slug)
    try:
        with httpx.Client(timeout=get_settings().board_http_timeout) as client:
            resp = client.get(url, headers={"User-Agent": "JobHunterAI/0.1"})
            resp.raise_for_status()
            return parser(slug, resp.json())
    except Exception as exc:  # noqa: BLE001 - one bad board must not kill the run
        logger.warning("board fetch failed %s/%s: %s", provider, slug, exc)
        return []


def fetch_targets(targets: list[dict]) -> tuple[list[RawJob], list[str]]:
    """Fetch a list of {"provider","slug"} targets. Returns (jobs, errors)."""
    jobs: list[RawJob] = []
    errors: list[str] = []
    for t in targets or []:
        provider = str(t.get("provider", "")).lower()
        slug = str(t.get("slug", ""))
        got = fetch_board(provider, slug)
        if got:
            jobs.extend(got)
        else:
            errors.append(f"{provider}:{slug}")
    return jobs, errors
