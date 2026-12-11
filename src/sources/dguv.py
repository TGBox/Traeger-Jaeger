"""Statutory accident insurers (Berufsgenossenschaften, Unfallkassen) from dguv.de.

The DGUV pages list each insurer as ``<p><b>Name</b><br>Straße<br>PLZ Ort<br>...``.
State sub pages (e.g. Unfallkassen per Bundesland) are followed one level deep.
DGUV does not publish IKs; they are filled in later from other sources by name.
"""

from __future__ import annotations

import re
import time
from datetime import date
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

from src import net
from src.models import TYPE_UV, CostCarrier, SourceResult
from src.sources.base import Log

INDEX_URLS = (
    "https://www.dguv.de/de/bg-uk-lv/bgen/index.jsp",
    "https://www.dguv.de/de/bg-uk-lv/unfallkassen/index.jsp",
)
REQUEST_DELAY_SEC = 0.3
ZIP_CITY = re.compile(r"^(?:D-)?(\d{5})\s+(.+)$")
SHORT_NAME = re.compile(r"\(([^()]{2,20})\)\s*$")


def _content(soup: BeautifulSoup) -> Tag:
    return soup.select_one(".content-col") or soup.find("main") or soup


INSURER_WORDS = ("unfall", "berufsgenossenschaft", "versicherung")
MARKER = "@@NAME@@"


def parse_insurers(html: str, page_url: str) -> list[CostCarrier]:
    """Each bold insurer name starts a block; the lines after it hold the address."""
    content = _content(BeautifulSoup(html, "html.parser"))
    for a in content.find_all("a", href=True):
        href = a["href"]
        if href.startswith("mailto:"):
            a.replace_with(href.removeprefix("mailto:"))
        elif href.startswith("http"):
            a.replace_with(href)
    for bold in content.find_all("b"):
        bold.replace_with(f"\n{MARKER}{' '.join(bold.get_text(' ', strip=True).split())}\n")

    blocks: list[list[str]] = []
    for raw in content.get_text("\n").splitlines():
        line = " ".join(raw.split())
        if line.startswith(MARKER):
            blocks.append([line.removeprefix(MARKER)])
        elif line and blocks:
            blocks[-1].append(line)

    carriers: list[CostCarrier] = []
    for name, *lines in blocks:
        if not any(word in name.lower() for word in INSURER_WORDS):
            continue
        carrier = CostCarrier(name=name, traegertyp=TYPE_UV, quelle=f"DGUV:{page_url}")
        short = SHORT_NAME.search(name)
        carrier.kurzname = short.group(1) if short else ""
        for i, line in enumerate(lines):
            match = ZIP_CITY.match(line)
            if match:
                carrier.plz, carrier.ort = match.group(1), match.group(2)
                prev = lines[i - 1] if i > 0 else ""
                carrier.strasse = prev if re.search(r"\d", prev) and not prev.endswith(":") else ""
                break
        for line in lines:
            low = line.lower()
            if not carrier.telefon and re.match(r"^(telefon|tel\.)", low):
                carrier.telefon = line.split(":", 1)[-1].strip()
            elif not carrier.email and re.fullmatch(r"[^\s@]+@[^\s@]+\.[a-z]+", low):
                carrier.email = line
            elif not carrier.website and low.startswith(("http", "www.")):
                carrier.website = line
        carriers.append(carrier)
    return carriers


def child_pages(html: str, page_url: str) -> list[str]:
    """Sub pages below the index page's directory (e.g. .../unfallkassen/bayern/index.jsp)."""
    base_dir = page_url.rsplit("/", 1)[0] + "/"
    found: list[str] = []
    for a in _content(BeautifulSoup(html, "html.parser")).find_all("a", href=True):
        url = urljoin(page_url, a["href"])
        is_child = url.startswith(base_dir) and url != page_url
        if is_child and urlparse(url).path.endswith(".jsp") and url not in found:
            found.append(url)
    return found


class DguvSource:
    label = "Berufsgenossenschaften und Unfallkassen (dguv.de)"

    def __init__(self, index_urls: tuple[str, ...] = INDEX_URLS) -> None:
        self.index_urls = index_urls

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        result = SourceResult()
        for index_url in self.index_urls:
            log(f"DGUV: Lese {index_url}")
            html = net.get(session, index_url).text
            result.carriers.extend(parse_insurers(html, index_url))
            for page in child_pages(html, index_url):
                time.sleep(REQUEST_DELAY_SEC)
                try:
                    result.carriers.extend(parse_insurers(net.get(session, page).text, page))
                except requests.RequestException as exc:
                    result.warnings.append(f"DGUV: {page} nicht erreichbar: {exc}")
        if not result.carriers:
            result.warnings.append("DGUV: Keine Einträge erkannt, evtl. wurde die Seite umgebaut.")
        log(f"DGUV: {len(result.carriers)} Unfallversicherungsträger gelesen")
        return result
