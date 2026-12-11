from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE_URL = (
    "https://www.gkv-datenaustausch.de/leistungserbringer/"
    "sonstige_leistungserbringer/kostentraegerdateien_sle/"
    "kostentraegerdateien_sle.jsp"
)
CUSTOM_SOURCES_DIR = Path("sonstige_kostentraeger")  # Hier CSV/SDKT-XML ablegen
OUTPUT_DIR = Path("kostentraeger_export")
TIMEOUT = 20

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


def classify_ik_prefix(ik: str, fallback: str = "SONSTIGE") -> str:
    """Ordnet anhand der ersten 2 Ziffern der 9-stelligen IK den Trägertyp zu."""
    clean = ik.strip()
    if len(clean) != 9 or not clean.isdigit():
        return fallback
    prefix = clean[:2]
    mapping = {
        "10": "GKV",
        "12": "BG",
        "13": "RENTENVERSICHERUNG",
        "14": "HEILFUERSORGE",
        "15": "HEILFUERSORGE",
        "16": "BEIHILFE",
        "17": "SOZIALAMT",
        "18": "PFLEGEKASSE",
    }
    return mapping.get(prefix, fallback)


def fetch_ke_urls(index_url: str) -> list[str]:
    resp = requests.get(index_url, timeout=TIMEOUT)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    urls: list[str] = []
    for link in soup.find_all("a", href=True):
        href: str = link["href"]
        if re.search(r"\.ke\d+$", href, re.IGNORECASE):
            full_url = urljoin(index_url, href)
            if full_url not in urls:
                urls.append(full_url)
    return urls


def split_edifact_segments(raw_text: str) -> list[list[str]]:
    cleaned = raw_text.replace("\r", "").replace("\n", "")
    raw_segments = re.split(r"(?<!\?)'", cleaned)
    parsed: list[list[str]] = []
    for seg in raw_segments:
        if not seg.strip():
            continue
        elements = [
            el.replace("?+", "+").replace("?'", "'").replace("??", "?")
            for el in re.split(r"(?<!\?)\+", seg)
        ]
        parsed.append(elements)
    return parsed


def parse_ke_content(
    content: str, source_file: str
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    kt_rows: list[dict[str, str]] = []
    vkg_rows: list[dict[str, str]] = []
    current: dict[str, str] | None = None

    for el in split_edifact_segments(content):
        tag = el[0]
        if tag == "IDK":
            if current:
                kt_rows.append(current)
            ik = el[1] if len(el) > 1 else ""
            current = {
                "ik": ik,
                "traegertyp": classify_ik_prefix(ik, fallback="GKV"),
                "ik_art": el[2] if len(el) > 2 else "",
                "kurzname": el[3] if len(el) > 3 else "",
                "name": "",
                "gueltig_ab": "",
                "gueltig_bis": "",
                "plz": "",
                "ort": "",
                "strasse": "",
                "quelle": f"GKV:{source_file}",
            }
        elif tag == "VDT" and current:
            current["gueltig_ab"] = el[1] if len(el) > 1 else ""
            current["gueltig_bis"] = el[2] if len(el) > 2 else ""
        elif tag == "NAM" and current:
            current["name"] = " ".join(p.strip() for p in el[1:5] if p.strip())
        elif tag == "ANS" and current:
            ans_art = el[1] if len(el) > 1 else ""
            if ans_art == "1" or not current["plz"]:
                current["plz"] = el[2] if len(el) > 2 else ""
                current["ort"] = el[3] if len(el) > 3 else ""
                current["strasse"] = el[4] if len(el) > 4 else ""
        elif tag == "VKG" and current:
            vkg_rows.append(
                {
                    "quell_ik": current["ik"],
                    "verknuepfungsart": el[1] if len(el) > 1 else "",
                    "ziel_ik": el[2] if len(el) > 2 else "",
                    "le_gruppe": el[3] if len(el) > 3 else "",
                    "abrechnungscode": el[4] if len(el) > 4 else "",
                    "tarifkennzeichen": el[5] if len(el) > 5 else "",
                    "datenlieferungsart": el[6] if len(el) > 6 else "",
                    "uebermittlungsmedium": el[7] if len(el) > 7 else "",
                    "quelle": f"GKV:{source_file}",
                }
            )

    if current:
        kt_rows.append(current)
    return kt_rows, vkg_rows


def load_custom_csv_sources(folder: Path) -> list[dict[str, str]]:
    """Liest lokal gepflegte CSVs für BG, Sozialämter, Heilfürsorge & Beihilfe ein."""
    rows: list[dict[str, str]] = []
    if not folder.exists():
        return rows

    for csv_file in sorted(folder.glob("*.csv")):
        with csv_file.open("r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=";")
            for raw in reader:
                ik = (raw.get("ik") or "").strip()
                if not ik:
                    continue
                explicit_type = (raw.get("traegertyp") or "").strip().upper()
                rows.append(
                    {
                        "ik": ik,
                        "traegertyp": explicit_type
                        or classify_ik_prefix(ik, fallback="SONSTIGE"),
                        "ik_art": (raw.get("ik_art") or "").strip(),
                        "kurzname": (raw.get("kurzname") or "").strip(),
                        "name": (raw.get("name") or "").strip(),
                        "gueltig_ab": (raw.get("gueltig_ab") or "").strip(),
                        "gueltig_bis": (raw.get("gueltig_bis") or "").strip(),
                        "plz": (raw.get("plz") or "").strip(),
                        "ort": (raw.get("ort") or "").strip(),
                        "strasse": (raw.get("strasse") or "").strip(),
                        "quelle": f"LOKAL:{csv_file.name}",
                    }
                )
    return rows


def load_kbv_sdkt_xml(folder: Path) -> list[dict[str, str]]:
    """Optionaler Parser für KBV-SDKT-XML-Dateien (enthält auch Sonstige Kostenträger)."""
    rows: list[dict[str, str]] = []
    if not folder.exists():
        return rows

    for xml_file in sorted(folder.glob("*SDKT*.xml")):
        tree = ET.parse(xml_file)
        root = tree.getroot()
        for kt in root.iter():
            if kt.tag.endswith("kostentraeger"):
                ik = kt.attrib.get("ik", "").strip()
                name = kt.attrib.get("name", "").strip()
                if not ik:
                    continue
                rows.append(
                    {
                        "ik": ik,
                        "traegertyp": classify_ik_prefix(ik, fallback="SONSTIGE"),
                        "ik_art": "",
                        "kurzname": name[:30],
                        "name": name,
                        "gueltig_ab": kt.attrib.get("gueltig_ab", ""),
                        "gueltig_bis": kt.attrib.get("gueltig_bis", ""),
                        "plz": "",
                        "ort": "",
                        "strasse": "",
                        "quelle": f"KBV-SDKT:{xml_file.name}",
                    }
                )
    return rows


def ensure_template_csv(folder: Path) -> None:
    """Legt beim ersten Lauf eine Vorlage für BG/Sozialämter/Heilfürsorge an."""
    folder.mkdir(parents=True, exist_ok=True)
    template = folder / "vorlage_sonstige.csv"
    if not template.exists():
        with template.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=KT_FIELDS, delimiter=";")
            writer.writeheader()


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ensure_template_csv(CUSTOM_SOURCES_DIR)

    all_kt: list[dict[str, str]] = []
    all_vkg: list[dict[str, str]] = []

    # 1. Online-Abruf GKV
    for url in fetch_ke_urls(BASE_URL):
        filename = url.rsplit("/", 1)[-1]
        resp = requests.get(url, timeout=TIMEOUT)
        resp.raise_for_status()
        text = resp.content.decode("iso-8859-1", errors="replace")
        kt, vkg = parse_ke_content(text, filename)
        all_kt.extend(kt)
        all_vkg.extend(vkg)

    # 2. Lokale Zusatzquellen (BG, Sozialämter, Heilfürsorge, Beihilfe, KBV-SDKT)
    all_kt.extend(load_kbv_sdkt_xml(CUSTOM_SOURCES_DIR))
    all_kt.extend(load_custom_csv_sources(CUSTOM_SOURCES_DIR))

    # 3. Deduplizierung nach (ik, gueltig_ab) – lokale Korrekturen überschreiben GKV-Einträge
    merged: dict[tuple[str, str], dict[str, str]] = {}
    for row in all_kt:
        key = (row["ik"], row["gueltig_ab"])
        merged[key] = row

    write_csv(OUTPUT_DIR / "kostentraeger_gesamt.csv", list(merged.values()), KT_FIELDS)
    if all_vkg:
        write_csv(
            OUTPUT_DIR / "verknuepfungen_vkg.csv",
            all_vkg,
            list(all_vkg[0].keys()),
        )

    print(f"Exportiert: {len(merged)} Kostenträger, {len(all_vkg)} VKG-Einträge.")


if __name__ == "__main__":
    main()