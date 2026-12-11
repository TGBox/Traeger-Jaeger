from __future__ import annotations

import csv
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

DGUV_INDEX_URLS = [
    "https://www.dguv.de/de/bg-uk-lv/bgen/index.jsp",
    "https://www.dguv.de/de/bg-uk-lv/unfallkassen/index.jsp",
]
OUTPUT_CSV = Path("sonstige_kostentraeger/dguv_mitglieder.csv")
TIMEOUT = 20
REQUEST_DELAY_SEC = 0.4

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Stammdaten-Sync/1.0; +internal-tool)"
}

KT_FIELDS = [
    "ik",
    "traegertyp",
    "ik_art",
    "kurzname",
    "name",
    "gueltig_ab",
    "gueltig_bis",
    "plz",
    "ort",
    "strasse",
    "quelle",
]

# Erkennt typische deutsche Adressblöcke: "Musterstraße 12, 12345 Musterstadt" oder mehrzeilig
ADDRESS_PATTERN = re.compile(
    r"(?P<strasse>[A-ZÄÖÜ][A-Za-zÄÖÜäöüß0-9.\-\s/]+?\s+\d+[a-zA-Z]?(?:\s*[-–]\s*\d+[a-zA-Z]?)?)"
    r"[\s,;|\n\r]+"
    r"(?:D-)?(?P<plz>\d{5})\s+(?P<ort>[A-ZÄÖÜ][A-Za-zÄÖÜäöüß.\-\s()]+)"
)


def fetch_soup(url: str) -> BeautifulSoup:
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def collect_member_links(index_url: str) -> list[str]:
    """Sammelt Detail-Links zu einzelnen BGs / Unfallkassen von der Übersichtsseite."""
    soup = fetch_soup(index_url)
    base_domain = urlparse(index_url).netloc
    links: list[str] = []

    main_area = soup.find("main") or soup
    for a_tag in main_area.find_all("a", href=True):
        href = a_tag["href"].strip()
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full_url = urljoin(index_url, href)
        parsed = urlparse(full_url)

        # Nur interne DGUV-Detailseiten unterhalb von /bg-uk-lv/ berücksichtigen
        if (
            parsed.netloc == base_domain
            and "/bg-uk-lv/" in parsed.path
            and full_url != index_url
            and not parsed.path.endswith("/index.jsp")
            and full_url not in links
        ):
            links.append(full_url)

    return links


def extract_member_details(url: str) -> dict[str, str] | None:
    """Extrahiert Name, Kurzname und Anschrift von einer DGUV-Mitgliedsseite."""
    soup = fetch_soup(url)
    main_area = soup.find("main") or soup

    h1 = main_area.find("h1")
    if not h1:
        return None
    full_name = " ".join(h1.get_text(" ", strip=True).split())
    if not full_name or len(full_name) < 4:
        return None

    # Kurzname oft in Klammern am Ende, z. B. "Berufsgenossenschaft Handel und Warenlogistik (BGHW)"
    short_match = re.search(r"\(([A-ZÄÖÜ0-9\-]{2,15})\)\s*$", full_name)
    kurzname = short_match.group(1) if short_match else full_name[:30]

    # Text aus Hauptbereich für Adresssuche normalisieren
    text_block = "\n".join(
        line.strip()
        for line in main_area.get_text("\n").splitlines()
        if line.strip()
    )

    strasse = ""
    plz = ""
    ort = ""
    addr_match = ADDRESS_PATTERN.search(text_block)
    if addr_match:
        strasse = " ".join(addr_match.group("strasse").split())
        plz = addr_match.group("plz").strip()
        # Ort nach erstem Zeilenumbruch abschneiden, falls Telefon/Fax direkt folgt
        raw_ort = addr_match.group("ort").splitlines()[0]
        ort = re.split(r"\b(?:Tel|Telefon|Fax|E-Mail|Internet|Web)\b", raw_ort)[0].strip(" ,;-")

    return {
        "ik": "",  # Muss einmalig manuell oder aus Bestand ergänzt werden
        "traegertyp": "BG",
        "ik_art": "",
        "kurzname": kurzname,
        "name": full_name,
        "gueltig_ab": "",
        "gueltig_bis": "",
        "plz": plz,
        "ort": ort,
        "strasse": strasse,
        "quelle": f"DGUV-SCRAPE:{url}",
    }


def load_existing_by_name(path: Path) -> dict[str, dict[str, str]]:
    """Lädt bereits gepflegte Zeilen, damit manuell ergänzte IKs erhalten bleiben."""
    if not path.exists():
        return {}
    existing: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            key = (row.get("name") or "").strip().lower()
            if key:
                existing[key] = row
    return existing


def main() -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    existing_rows = load_existing_by_name(OUTPUT_CSV)

    detail_urls: list[str] = []
    for index_url in DGUV_INDEX_URLS:
        try:
            found = collect_member_links(index_url)
            print(f"{index_url}: {len(found)} Unterseiten gefunden.")
            for u in found:
                if u not in detail_urls:
                    detail_urls.append(u)
        except requests.RequestException as exc:
            print(f"Warnung beim Abruf von {index_url}: {exc}")

    results: list[dict[str, str]] = []
    for url in detail_urls:
        time.sleep(REQUEST_DELAY_SEC)
        try:
            entry = extract_member_details(url)
        except requests.RequestException as exc:
            print(f"Fehler bei {url}: {exc}")
            continue

        if not entry:
            continue

        # Bereits manuell gepflegte IK und Gültigkeitsdaten übernehmen
        prev = existing_rows.get(entry["name"].lower())
        if prev:
            entry["ik"] = prev.get("ik", "").strip()
            entry["ik_art"] = prev.get("ik_art", "").strip()
            entry["gueltig_ab"] = prev.get("gueltig_ab", "").strip()
            entry["gueltig_bis"] = prev.get("gueltig_bis", "").strip()

        results.append(entry)

    # Nach Name sortieren und schreiben
    results.sort(key=lambda r: r["name"])
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=KT_FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(results)

    with_addr = sum(1 for r in results if r["plz"] and r["ort"])
    print(f"Fertig: {len(results)} DGUV-Träger gespeichert ({with_addr} mit erkannter Adresse) -> {OUTPUT_CSV}")


if __name__ == "__main__":
    main()