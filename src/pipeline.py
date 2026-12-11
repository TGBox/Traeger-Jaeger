"""Run the selected sources and merge their results (GUI independent)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import requests

from src.merge import merge
from src.models import CarrierLink, CostCarrier, SourceResult
from src.net import create_session
from src.sources.base import Log, Source


@dataclass
class RunResult:
    carriers: list[CostCarrier] = field(default_factory=list)
    links: list[CarrierLink] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def run(
    sources: list[Source],
    stichtag: date,
    log: Log,
    session: requests.Session | None = None,
) -> RunResult:
    """Fetch all sources in order. Earlier sources take precedence when merging.

    A failing source is reported in ``errors`` and does not stop the others.
    """
    session = session or create_session()
    combined = SourceResult()
    result = RunResult()
    for source in sources:
        try:
            combined.extend(source.fetch(session, log, stichtag))
        except Exception as exc:  # noqa: BLE001 - report and continue with other sources
            result.errors.append(f"{source.label}: {exc}")
            log(f"FEHLER bei {source.label}: {exc}")
    result.carriers = merge(combined.carriers, stichtag)
    result.links = combined.links
    result.warnings = combined.warnings
    log(f"Fertig: {len(result.carriers)} Einträge nach Zusammenführung")
    return result
