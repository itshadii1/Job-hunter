"""Connector contract shared by every job source.

Adding a source = implement one `JobConnector`. The rest of the system
(search orchestrator, dedup, storage, UI) never changes.
"""
from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class JobQuery:
    keywords: str
    location: str = ""
    remote: bool = False
    limit: int = 25
    max_days_old: int | None = None


@dataclass
class RawJob:
    """A posting as returned by a connector, before it's stored."""
    source: str
    external_id: str
    title: str
    url: str
    company: str | None = None
    location: str | None = None
    remote: bool = False
    description: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    posted_at: datetime | None = None
    raw: dict = field(default_factory=dict)

    def dedup_hash(self) -> str:
        """Same role at the same company collapses, regardless of source."""
        norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
        key = f"{norm(self.title)}|{norm(self.company)}"
        return hashlib.sha1(key.encode()).hexdigest()


class JobConnector(ABC):
    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """True when the connector has whatever it needs (e.g. API keys)."""

    def supports_location(self, location: str) -> bool:  # noqa: ARG002
        """Override for region-specific sources. Global sources return True."""
        return True

    @abstractmethod
    def search(self, query: JobQuery) -> list[RawJob]:
        ...
