"""Picks which connectors run for a given search.

A connector participates when it's `is_available()` (has its keys) AND
`supports_location()` for the query.

The mock connector produces fabricated postings with fake apply links, so it is
NOT a silent fallback: it runs only when `ENABLE_MOCK_JOBS` is explicitly set.
With no real source configured a search returns nothing, which is honest and
tells the user to add keys — far better than fake listings that look real.
"""
from __future__ import annotations

from app.config import get_settings
from app.connectors.adzuna import AdzunaConnector
from app.connectors.base import JobConnector
from app.connectors.free_sources import (
    ArbeitnowConnector,
    JobicyConnector,
    RemotiveConnector,
)
from app.connectors.mock import MockConnector

# Order matters only for tie-breaking during dedup (earlier wins). Adzuna first
# (richest metadata when keys exist), then the free key-less sources.
ALL_CONNECTORS: list[JobConnector] = [
    AdzunaConnector(),
    RemotiveConnector(),
    JobicyConnector(),
    ArbeitnowConnector(),
    MockConnector(),
]


def active_connectors(location: str) -> list[JobConnector]:
    real = [c for c in ALL_CONNECTORS if c.name != "mock" and c.is_available() and c.supports_location(location)]
    if real:
        return real
    if get_settings().enable_mock_jobs:
        return [c for c in ALL_CONNECTORS if c.name == "mock"]
    return []
