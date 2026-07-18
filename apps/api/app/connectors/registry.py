"""Picks which connectors run for a given search.

A connector participates when it's `is_available()` (has its keys) AND
`supports_location()` for the query. The mock connector is always available,
so the pipeline never returns empty just because no API keys are set yet.
"""
from __future__ import annotations

from app.connectors.adzuna import AdzunaConnector
from app.connectors.base import JobConnector
from app.connectors.mock import MockConnector

# Order matters only for tie-breaking during dedup (earlier wins).
ALL_CONNECTORS: list[JobConnector] = [
    AdzunaConnector(),
    MockConnector(),
]


def active_connectors(location: str) -> list[JobConnector]:
    real = [c for c in ALL_CONNECTORS if c.name != "mock" and c.is_available() and c.supports_location(location)]
    if real:
        return real
    # No real source configured yet — fall back to mock so dev/demo still works.
    return [c for c in ALL_CONNECTORS if c.name == "mock"]
