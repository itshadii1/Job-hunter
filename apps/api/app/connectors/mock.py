"""A deterministic, keyless connector so the whole pipeline runs out of the box.

Generates plausible-looking postings from the query. Always available; great for
local dev, tests, and demos before real API keys are added.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from app.connectors.base import JobConnector, JobQuery, RawJob

_COMPANIES = ["Northwind Labs", "Acme Cloud", "Vertex Systems", "BlueOrbit", "Cobalt AI",
              "Pinemark", "Helio Software", "Quanta Works", "Riverstone", "Nimbus Data"]
_MODIFIERS = ["", "Senior ", "Staff ", "Junior ", "Lead "]


class MockConnector(JobConnector):
    name = "mock"

    def is_available(self) -> bool:
        return True

    def search(self, query: JobQuery) -> list[RawJob]:
        role = query.keywords.strip() or "Software Engineer"
        loc = query.location.strip() or ("Remote" if query.remote else "Anywhere")
        jobs: list[RawJob] = []
        for i in range(min(query.limit, 12)):
            company = _COMPANIES[i % len(_COMPANIES)]
            title = f"{_MODIFIERS[i % len(_MODIFIERS)]}{role}"
            eid = hashlib.sha1(f"{title}|{company}|{i}".encode()).hexdigest()[:12]
            base = 80_000 + (i % 5) * 15_000
            jobs.append(
                RawJob(
                    source=self.name,
                    external_id=eid,
                    title=title,
                    company=company,
                    location="Remote" if query.remote else loc,
                    remote=query.remote,
                    description=f"{company} is hiring a {title}. Work on meaningful problems with a great team.",
                    url=f"https://example.com/jobs/{eid}",
                    salary_min=float(base),
                    salary_max=float(base + 40_000),
                    salary_currency="USD",
                    posted_at=datetime.now(timezone.utc) - timedelta(days=i),
                    raw={"mock": True, "index": i},
                )
            )
        return jobs
