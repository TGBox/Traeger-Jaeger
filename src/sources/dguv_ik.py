"""IK list of the statutory accident insurers (DGUV PDF).

"Übersichtsliste der Institutionskennzeichen (IK) der Unfallversicherungsträger":
one line per IK (``<IK> <name>``), grouped by indented section headings.
Long names may wrap onto the next line.
"""

from __future__ import annotations

import io
import re
from datetime import date

import requests
from pypdf import PdfReader

from src import net
from src.models import TYPE_AUSLAND, TYPE_SONSTIGE, TYPE_UV, CostCarrier, SourceResult
from src.sources.base import Log

PDF_URL = (
    "https://dguv.de/medien/inhalt/reha_leistung/leistungserbringer/"
    "uebersichtsliste-der-institutionskennzeichen.pdf"
)
ENTRY = re.compile(r"^(\d{9})\s+(.+)$")
BOILERPLATE = re.compile(r"^(Referat|Hauptabteilung|\d+\s*/\s*\d+$)")
START_MARKER = "IK Name"


def _type_for_group(group: str) -> str:
    low = group.lower()
    if "verbindungsstelle" in low:
        return TYPE_AUSLAND
    if "entschädigung" in low:
        return TYPE_SONSTIGE
    return TYPE_UV


def parse_ik_list(text: str, source: str) -> list[CostCarrier]:
    carriers: list[CostCarrier] = []
    group = ""
    started = False
    last: CostCarrier | None = None
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not started:
            started = line.startswith(START_MARKER)
            continue
        if not line or BOILERPLATE.match(line):
            last = None
            continue
        match = ENTRY.match(line)
        if match:
            last = CostCarrier(
                ik=match.group(1),
                name=match.group(2),
                traegertyp=_type_for_group(group),
                traegergruppe=group,
                quelle=f"DGUV-IK:{source}",
            )
            carriers.append(last)
        elif raw[:1].isspace() or last is None:
            group = line
            last = None
        else:
            last.name = f"{last.name} {line}"
    return carriers


class DguvIkSource:
    label = "IK-Liste der Unfallversicherungsträger (DGUV-PDF)"

    def __init__(self, pdf_url: str = PDF_URL) -> None:
        self.pdf_url = pdf_url

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        log(f"DGUV-IK: Lade {self.pdf_url}")
        reader = PdfReader(io.BytesIO(net.get(session, self.pdf_url).content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        carriers = parse_ik_list(text, self.pdf_url.rsplit("/", 1)[-1])
        result = SourceResult(carriers=carriers)
        if not carriers:
            result.warnings.append("DGUV-IK: Keine IKs im PDF erkannt, evtl. geändertes Layout.")
        log(f"DGUV-IK: {len(carriers)} IKs gelesen")
        return result
