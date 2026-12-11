"""IKs of the German pension insurance carriers (Deutsche Rentenversicherung).

The DRV page on the § 301 reha procedure lists every carrier with its IK in a
simple two column HTML table.
"""

from __future__ import annotations

import re
from datetime import date

import requests
from bs4 import BeautifulSoup

from src import net
from src.models import TYPE_RV, CostCarrier, SourceResult
from src.sources.base import Log

PAGE_URL = (
    "https://www.deutsche-rentenversicherung.de/DRV/DE/Experten/Infos-fuer-Reha-Einrichtungen/"
    "Klassifikationen-und-Dokumentationshilfen/reha_301_xml.html"
)
IK = re.compile(r"^\d{9}$")


def parse_drv_table(html: str, source: str) -> list[CostCarrier]:
    carriers: list[CostCarrier] = []
    for row in BeautifulSoup(html, "html.parser").find_all("tr"):
        cells = [" ".join(c.get_text(" ", strip=True).split()) for c in row.find_all("td")]
        if len(cells) >= 2 and IK.match(cells[1]):
            carriers.append(
                CostCarrier(
                    ik=cells[1],
                    name=cells[0],
                    traegertyp=TYPE_RV,
                    quelle=f"DRV:{source}",
                )
            )
    return carriers


class DrvSource:
    label = "Deutsche Rentenversicherung (IK-Liste)"

    def __init__(self, page_url: str = PAGE_URL) -> None:
        self.page_url = page_url

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        log(f"DRV: Lese {self.page_url}")
        carriers = parse_drv_table(net.get(session, self.page_url).text, "reha_301_xml")
        result = SourceResult(carriers=carriers)
        if not carriers:
            result.warnings.append(
                "DRV: Keine IK-Tabelle gefunden, evtl. wurde die Seite umgebaut."
            )
        log(f"DRV: {len(carriers)} Rentenversicherungsträger gelesen")
        return result
