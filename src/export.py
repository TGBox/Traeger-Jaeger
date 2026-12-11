"""CSV export (UTF-8 with BOM, ``;`` separated, opens directly in Excel)."""

from __future__ import annotations

import csv
from dataclasses import asdict
from pathlib import Path

from src.models import CARRIER_FIELDS, LINK_FIELDS, CarrierLink, CostCarrier


def write_carriers(path: Path, carriers: list[CostCarrier]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CARRIER_FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(asdict(c) for c in carriers)


def write_links(path: Path, links: list[CarrierLink]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=LINK_FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(asdict(link) for link in links)
