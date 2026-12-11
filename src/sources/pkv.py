"""Member companies of the PKV-Verband (private health insurers).

The member page shows one card per company (``li.membercard``) with the brand
name as headline and a paragraph with legal form, address, phone and fax.
No IKs are published there.
"""

from __future__ import annotations

import re
from datetime import date

import requests
from bs4 import BeautifulSoup

from src import net
from src.models import TYPE_PKV, CostCarrier, SourceResult
from src.sources.base import Log

PAGE_URL = "https://www.pkv.de/verband/ueber-uns/mitglieder-pkv-verband/"
ZIP_CITY = re.compile(r"^(\d{5})\s+(.+)$")
POSTFACH = re.compile(r"^Postfach\s+(.+)$", re.IGNORECASE)


def parse_members(html: str, source: str) -> list[CostCarrier]:
    carriers: list[CostCarrier] = []
    for card in BeautifulSoup(html, "html.parser").select("li.membercard"):
        headline = card.select_one(".membercard__headline")
        if headline is None:
            continue
        brand = " ".join(headline.get_text(" ", strip=True).split())
        para = card.select_one(".membercard__content p")
        lines = [" ".join(t.split()) for t in para.get_text("\n").splitlines()] if para else []
        lines = [line for line in lines if line]
        carrier = CostCarrier(kurzname=brand, traegertyp=TYPE_PKV, quelle=f"PKV:{source}")
        name_parts = [brand]
        address_seen = False
        for line in lines:
            if line.startswith("Tel."):
                carrier.telefon = line.removeprefix("Tel.").strip()
            elif line.startswith("Fax"):
                continue
            elif match := ZIP_CITY.match(line):
                address_seen = True
                if carrier.postfach:
                    carrier.postfach_plz, carrier.postfach_ort = match.group(1), match.group(2)
                else:
                    carrier.plz, carrier.ort = match.group(1), match.group(2)
            elif match := POSTFACH.match(line):
                carrier.postfach = match.group(1)
            elif not address_seen and not re.search(r"\d", line):
                name_parts.append(line)
            else:
                carrier.strasse = line
        carrier.name = " ".join(name_parts)
        link = card.select_one("a.membercard__link")
        if link is not None:
            carrier.website = link.get("href", "")
        carriers.append(carrier)
    return carriers


class PkvSource:
    label = "Private Krankenversicherungen (PKV-Verband, ohne IK)"

    def __init__(self, page_url: str = PAGE_URL) -> None:
        self.page_url = page_url

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        log(f"PKV: Lese {self.page_url}")
        carriers = parse_members(net.get(session, self.page_url).text, "mitglieder-pkv-verband")
        result = SourceResult(carriers=carriers)
        if not carriers:
            result.warnings.append("PKV: Keine Mitglieder erkannt, evtl. wurde die Seite umgebaut.")
        log(f"PKV: {len(carriers)} Unternehmen gelesen")
        return result
