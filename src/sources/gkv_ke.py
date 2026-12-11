"""GKV cost carrier files (Kostenträgerdateien, EDIFACT) from gkv-datenaustausch.de.

Structure and file names follow Anhang 3 zur Technischen Anlage 1 (§ 302 SGB V).
The index pages are discovered by crawling the "Leistungserbringer" overview,
so moved pages are found again without code changes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urljoin, urlparse

import requests

from src import net
from src.models import (
    ROLE_CARRIER,
    ROLE_RECEIVER,
    TYPE_GKV,
    TYPE_PFLEGE,
    CarrierLink,
    CostCarrier,
    SourceResult,
)
from src.sources.base import Log

BASE_URL = "https://www.gkv-datenaustausch.de"
OVERVIEW_URL = f"{BASE_URL}/leistungserbringer/leistungserbringer.jsp"

#: "Verfahren" (positions 3-4 of the file name) -> label shown in the GUI.
PROCEDURES = {
    "05": "Sonstige Leistungserbringer (§ 302 SGB V)",
    "06": "Pflege (§ 105 SGB XI)",
    "4A": "Krankenhäuser (§ 301 SGB V)",
    "03": "Apotheken (§ 300 SGB V)",
}
DEFAULT_PROCEDURES = ("05", "06")

FILE_PATTERN = re.compile(
    r"(?P<kassenart>[A-Z]{2})(?P<verfahren>[0-9A-Z]{2})(?P<periode>Q[1-4]|0[1-9]|1[0-2])"
    r"(?P<jahr>\d{2})\.ke(?P<version>\d)$",
    re.IGNORECASE,
)
HREF_PATTERN = re.compile(r'href="([^"]+)"')


@dataclass(frozen=True)
class KeFile:
    url: str
    kassenart: str
    verfahren: str
    valid_from: date
    version: int

    @property
    def filename(self) -> str:
        return self.url.rsplit("/", 1)[-1]


def parse_filename(url: str) -> KeFile | None:
    match = FILE_PATTERN.search(url.rsplit("/", 1)[-1])
    if not match:
        return None
    period = match.group("periode").upper()
    month = (int(period[1]) - 1) * 3 + 1 if period.startswith("Q") else int(period)
    return KeFile(
        url=url,
        kassenart=match.group("kassenart").upper(),
        verfahren=match.group("verfahren").upper(),
        valid_from=date(2000 + int(match.group("jahr")), month, 1),
        version=int(match.group("version")),
    )


def select_current(files: list[KeFile], stichtag: date) -> list[KeFile]:
    """Per Kassenart and Verfahren pick the file valid on ``stichtag`` (latest Nachtrag).

    If all files of a group start after the key date, the earliest one is used.
    """
    groups: dict[tuple[str, str], list[KeFile]] = {}
    for f in files:
        groups.setdefault((f.kassenart, f.verfahren), []).append(f)
    selected: list[KeFile] = []
    for group in groups.values():
        valid = [f for f in group if f.valid_from <= stichtag]
        if valid:
            selected.append(max(valid, key=lambda f: (f.valid_from, f.version)))
        else:
            first = min(f.valid_from for f in group)
            selected.append(
                max((f for f in group if f.valid_from == first), key=lambda f: f.version)
            )
    return sorted(selected, key=lambda f: (f.verfahren, f.kassenart))


def split_segments(raw_text: str) -> list[list[str]]:
    """Split EDIFACT text into segments and data elements (handles ``?`` escapes)."""
    cleaned = raw_text.replace("\r", "").replace("\n", "")
    segments: list[list[str]] = []
    for seg in re.split(r"(?<!\?)'", cleaned):
        if not seg.strip():
            continue
        elements = [
            el.replace("?+", "+").replace("?:", ":").replace("?'", "'").replace("??", "?")
            for el in re.split(r"(?<!\?)\+", seg)
        ]
        segments.append(elements)
    return segments


def _el(elements: list[str], index: int) -> str:
    return elements[index].strip() if len(elements) > index else ""


def parse_ke(content: str, source_file: str, verfahren: str = "") -> SourceResult:
    """Parse one Kostenträgerdatei into carriers and VKG links."""
    result = SourceResult()
    quelle = f"GKV:{source_file}"
    current: CostCarrier | None = None
    has_carrier_link = False

    def finish() -> None:
        if current is not None:
            current.rolle = ROLE_CARRIER if has_carrier_link else ROLE_RECEIVER
            result.carriers.append(current)

    for el in split_segments(content):
        tag = el[0]
        if tag == "IDK":
            finish()
            current = CostCarrier(
                ik=_el(el, 1),
                kurzname=_el(el, 3),
                vknr=_el(el, 4),
                traegertyp=TYPE_PFLEGE if verfahren == "06" else TYPE_GKV,
                quelle=quelle,
            )
            has_carrier_link = False
        elif current is None:
            continue
        elif tag == "VDT" and not current.gueltig_ab:
            current.gueltig_ab = _el(el, 1)
            current.gueltig_bis = _el(el, 2)
        elif tag == "NAM":
            # NAM+<laufende Nr>+Name-1+Name-2+Name-3+Name-4
            current.name = " ".join(p.strip() for p in el[2:6] if p.strip())
        elif tag == "ANS":
            kind = _el(el, 1)
            if kind == "2":
                current.postfach_plz = _el(el, 2)
                current.postfach_ort = _el(el, 3)
                current.postfach = _el(el, 4)
            elif kind == "1" or not current.plz:
                current.plz = _el(el, 2)
                current.ort = _el(el, 3)
                current.strasse = _el(el, 4)
        elif tag == "ASP" and not current.telefon:
            current.telefon = _el(el, 2)
        elif tag == "VKG":
            if _el(el, 1) == "01":
                has_carrier_link = True
            result.links.append(
                CarrierLink(
                    quell_ik=current.ik,
                    verknuepfungsart=_el(el, 1),
                    ziel_ik=_el(el, 2),
                    le_gruppe=_el(el, 3),
                    abrechnungsstelle_ik=_el(el, 4),
                    datenlieferungsart=_el(el, 5),
                    uebermittlungsmedium=_el(el, 6),
                    bundesland=_el(el, 7),
                    kv_bezirk=_el(el, 8),
                    abrechnungscode=_el(el, 9),
                    tarifkennzeichen=_el(el, 10),
                    unterverfahren=_el(el, 11),
                    quelle=quelle,
                )
            )
    finish()
    if current is None:
        result.warnings.append(f"GKV: {source_file} enthält keine IDK-Segmente.")
    for carrier in result.carriers:
        if carrier.traegertyp == TYPE_GKV and "pflegekasse" in carrier.name.lower():
            carrier.traegertyp = TYPE_PFLEGE
    return result


def _links(html: str, page_url: str) -> list[str]:
    return [urljoin(page_url, h) for h in HREF_PATTERN.findall(html)]


def discover_ke_files(session: requests.Session, log: Log) -> list[KeFile]:
    """Crawl overview -> section pages -> cost carrier index pages -> .ke files."""
    overview = net.get(session, OVERVIEW_URL).text
    sections = {
        u
        for u in _links(overview, OVERVIEW_URL)
        if urlparse(u).netloc == urlparse(BASE_URL).netloc
        and re.search(r"/leistungserbringer/[^/]+/[^/]+\.jsp$", urlparse(u).path)
    }
    index_pages: set[str] = set()
    for section in sorted(sections):
        try:
            html = net.get(session, section).text
        except requests.RequestException as exc:
            log(f"GKV: Seite nicht erreichbar ({section}): {exc}")
            continue
        for u in _links(html, section):
            path = urlparse(u).path.lower()
            if "kostentraegerdateien" in path and path.endswith(".jsp") and "archiv" not in path:
                index_pages.add(u)

    files: dict[str, KeFile] = {}
    for page in sorted(index_pages):
        log(f"GKV: Lese {page}")
        try:
            html = net.get(session, page).text
        except requests.RequestException as exc:
            log(f"GKV: Seite nicht erreichbar ({page}): {exc}")
            continue
        for u in _links(html, page):
            ke = parse_filename(u)
            if ke:
                files[ke.url] = ke
    return list(files.values())


class GkvKeSource:
    label = "GKV-Kostenträgerdateien (gkv-datenaustausch.de)"

    def __init__(self, procedures: tuple[str, ...] = DEFAULT_PROCEDURES) -> None:
        self.procedures = tuple(p.upper() for p in procedures)

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        result = SourceResult()
        all_files = discover_ke_files(session, log)
        wanted = [f for f in all_files if f.verfahren in self.procedures]
        if not wanted:
            result.warnings.append("GKV: Keine passenden Kostenträgerdateien gefunden.")
            return result
        for ke in select_current(wanted, stichtag):
            log(f"GKV: Lade {ke.filename} (gültig ab {ke.valid_from:%d.%m.%Y})")
            response = net.get(session, ke.url)
            # UNOC = ISO 8859-1 according to the UNB segment
            text = response.content.decode("iso-8859-1", errors="replace")
            result.extend(parse_ke(text, ke.filename, ke.verfahren))
        log(f"GKV: {len(result.carriers)} Einträge, {len(result.links)} Verknüpfungen")
        return result
