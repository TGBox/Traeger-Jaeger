"""KBV Kostenträgerstammdatei (SDKT) from update.kbv.de.

Primary source: the quarterly KBV master data installer
(``Stammdateien/KBV_Stammdateien/kbv_stammdateien.<version>.jar``, an IzPack
installer). Its pack file contains the production ``kts_*.xml`` as a plain
zip entry, which we locate by its local file header.

Fallback: the newest ``SDKT_V<major>.<minor>.zip`` in ``Stammdateien/SDKT/``.
That archive only contains a test file (``..._ztest.xml``).

Directory listings are parsed, so new releases are picked up without code changes.
"""

from __future__ import annotations

import io
import mmap
import re
import shutil
import struct
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import requests

from src import net
from src.models import (
    TYPE_AUSLAND,
    TYPE_GKV,
    TYPE_HEILFUERSORGE,
    TYPE_SONSTIGE,
    TYPE_SOZIALHILFE,
    TYPE_UV,
    CostCarrier,
    SourceResult,
)
from src.sources.base import Log

INDEX_URL = "https://update.kbv.de/ita-update/Stammdateien/SDKT/"
INSTALLER_INDEX_URL = "https://update.kbv.de/ita-update/Stammdateien/KBV_Stammdateien/"
ZIP_PATTERN = re.compile(r"SDKT_V(\d+)\.(\d+)\.zip$", re.IGNORECASE)
JAR_PATTERN = re.compile(r"kbv_stammdateien\.(\d+)\.(\d+)\.(\d+)\.jar$", re.IGNORECASE)
KTS_NAME = re.compile(rb"kts_[^/\\]*?tf\+?(\d{4})q([1-4])[^/\\]*?\.xml$", re.IGNORECASE)
LOCAL_HEADER = b"PK\x03\x04"

NS = {"ehd": "urn:ehd/001", "k": "urn:ehd/kts/001"}
GROUP_OID = "1.2.276.0.76.5.240"

# Coarse category per "Kostenträgergruppe" key (OID 1.2.276.0.76.5.240).
# The human readable group name is taken from the key table inside the file.
GROUP_TYPES = {
    **{code: TYPE_GKV for code in ("01", "02", "03", "04", "05", "06", "11", "12")},
    "35": TYPE_AUSLAND,
    "59": TYPE_SOZIALHILFE,
    "71": TYPE_HEILFUERSORGE,
    "73": TYPE_HEILFUERSORGE,
    "75": TYPE_HEILFUERSORGE,
    "88": TYPE_UV,
}


def find_latest_zip(listing_html: str, base_url: str = INDEX_URL) -> str | None:
    """Return the URL of the newest SDKT zip in an Apache directory listing."""
    best: tuple[tuple[int, int], str] | None = None
    for href in re.findall(r'href="([^"]+)"', listing_html):
        match = ZIP_PATTERN.search(href)
        if not match:
            continue
        version = (int(match.group(1)), int(match.group(2)))
        if best is None or version > best[0]:
            best = (version, urljoin(base_url, href))
    return best[1] if best else None


def find_latest_installer(listing_html: str, base_url: str = INSTALLER_INDEX_URL) -> str | None:
    """Return the URL of the newest ``kbv_stammdateien.<a>.<b>.<c>.jar``."""
    best: tuple[tuple[int, ...], str] | None = None
    for href in re.findall(r'href="([^"]+)"', listing_html):
        match = JAR_PATTERN.search(href)
        if match:
            version = tuple(int(g) for g in match.groups())
            if best is None or version > best[0]:
                best = (version, urljoin(base_url, href))
    return best[1] if best else None


def extract_kts_from_pack(data: bytes | mmap.mmap) -> tuple[str, bytes] | None:
    """Find the newest production ``kts_*.xml`` zip entry inside an IzPack pack blob."""
    best: tuple[tuple[int, int], str, int] | None = None
    pos = data.find(LOCAL_HEADER)
    while pos != -1:
        name_len, extra_len = struct.unpack("<HH", data[pos + 26 : pos + 30])
        name = bytes(data[pos + 30 : pos + 30 + name_len])
        match = KTS_NAME.search(name)
        if match and b"test" not in name.lower():
            quarter = (int(match.group(1)), int(match.group(2)))
            if best is None or quarter > best[0]:
                best = (quarter, name.decode("latin-1"), pos)
        pos = data.find(LOCAL_HEADER, pos + 4)
    if best is None:
        return None
    _, name, pos = best
    flags, method = struct.unpack("<HH", data[pos + 6 : pos + 10])
    comp_size = struct.unpack("<I", data[pos + 18 : pos + 22])[0]
    name_len, extra_len = struct.unpack("<HH", data[pos + 26 : pos + 30])
    start = pos + 30 + name_len + extra_len
    if method == 0:
        return name, bytes(data[start : start + comp_size])
    if method != 8:
        raise ValueError(f"Unbekannte Kompression {method} für {name}")
    # With a data descriptor (flag bit 3) the size is unknown: inflate until the stream ends.
    end = start + comp_size if comp_size and not flags & 0x08 else len(data)
    inflater = zlib.decompressobj(-zlib.MAX_WBITS)
    out = io.BytesIO()
    for offset in range(start, end, 1 << 20):
        out.write(inflater.decompress(data[offset : min(offset + (1 << 20), end)]))
        if inflater.eof:
            break
    return name, out.getvalue()


def extract_kts_from_installer(jar_path: Path) -> tuple[str, bytes] | None:
    with zipfile.ZipFile(jar_path) as jar:
        for member in jar.namelist():
            if not member.startswith("resources/packs/"):
                continue
            with tempfile.TemporaryFile() as tmp:
                with jar.open(member) as src:
                    shutil.copyfileobj(src, tmp, 1 << 20)
                tmp.flush()
                if tmp.tell() == 0:
                    continue
                with mmap.mmap(tmp.fileno(), 0, access=mmap.ACCESS_READ) as blob:
                    found = extract_kts_from_pack(blob)
                if found:
                    return found
    return None


def _attr(elem: ET.Element | None, path: str, attr: str = "V") -> str:
    if elem is None:
        return ""
    found = elem.find(path, NS)
    return (found.get(attr) or "").strip() if found is not None else ""


def _validity(value: str) -> tuple[str, str]:
    start, _, end = value.partition("..")
    return start, end


def parse_sdkt_xml(data: bytes, source_name: str) -> tuple[list[CostCarrier], dict[str, str]]:
    """Parse one SDKT XML document. Returns carriers and header info."""
    root = ET.fromstring(data)
    group_names = {
        key.get("V", ""): key.get("DN", "")
        for key in root.iter(f"{{{NS['ehd']}}}key")
        if key.get("S") == GROUP_OID
    }
    header = {
        "zeitraum": _attr(root, "ehd:header/ehd:service_tmr"),
        "erstellt": _attr(root, "ehd:header/ehd:origination_dttm"),
    }

    carriers: list[CostCarrier] = []
    for kt in root.iter(f"{{{NS['k']}}}kostentraeger"):
        group = _attr(kt, "k:kostentraegergruppe")
        iks = kt.findall("k:ik_liste/k:ik", NS)
        billing = [i.get("V", "") for i in iks if i.get("R") == "abrechnungs_ik"]
        all_iks = [i.get("V", "") for i in iks if i.get("V")]
        main_ik = billing[0] if billing else (all_iks[0] if all_iks else "")
        start, end = _validity(_attr(kt, "k:gueltigkeit"))

        carrier = CostCarrier(
            ik=main_ik,
            vknr=kt.get("V", ""),
            name=_attr(kt, "k:bezeichnung/k:name"),
            kurzname=_attr(kt, "k:bezeichnung/k:kurzname"),
            traegertyp=GROUP_TYPES.get(group, TYPE_SONSTIGE),
            traegergruppe=f"{group} {group_names.get(group, '')}".strip(),
            weitere_iks=" ".join(i for i in all_iks if i != main_ik),
            gueltig_ab=start,
            gueltig_bis=end,
            kv_bezirk=_attr(kt, "k:vertrags_kv"),
            nachfolger=_attr(kt, "k:existenzbeendigung/k:aufnehmender_kostentraeger"),
            letztes_quartal=_attr(kt, "k:existenzbeendigung/k:letztes_quartal"),
            quelle=f"KBV-SDKT:{source_name}",
        )
        for addr in kt.findall("k:adresse_liste/k:adresse", NS):
            if addr.get("R") == "postfach":
                carrier.postfach = _attr(addr, "k:POB")
                carrier.postfach_plz = _attr(addr, "k:ZIP")
                carrier.postfach_ort = _attr(addr, "k:CTY")
            elif not carrier.plz:
                carrier.strasse = _attr(addr, "k:STR")
                carrier.plz = _attr(addr, "k:ZIP")
                carrier.ort = _attr(addr, "k:CTY")
        carriers.append(carrier)
    return carriers, header


def parse_sdkt_zip(data: bytes) -> SourceResult:
    result = SourceResult()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        xml_names = [
            n
            for n in archive.namelist()
            if n.lower().endswith(".xml") and "schema" not in n.lower()
        ]
        if not xml_names:
            result.warnings.append("KBV-SDKT: Im ZIP wurde keine XML-Datei gefunden.")
        for name in xml_names:
            short = name.rsplit("/", 1)[-1]
            carriers, header = parse_sdkt_xml(archive.read(name), short)
            result.carriers.extend(carriers)
            if "test" in short.lower():
                result.warnings.append(
                    f"KBV-SDKT: '{short}' ist laut Dateiname eine Testdatei "
                    f"(Zeitraum {header['zeitraum'] or 'unbekannt'}). Die Daten sind evtl. "
                    "nicht aktuell."
                )
    return result


class KbvSdktSource:
    label = "KBV-Stammdatei Kostenträger (SDKT)"

    def __init__(
        self, index_url: str = INDEX_URL, installer_index_url: str = INSTALLER_INDEX_URL
    ) -> None:
        self.index_url = index_url
        self.installer_index_url = installer_index_url

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        try:
            result = self._fetch_installer(session, log)
        except (requests.RequestException, zipfile.BadZipFile, ValueError, OSError) as exc:
            log(f"KBV: Installer nicht nutzbar ({exc}), nutze SDKT-Verzeichnis")
            result = None
        if result is None:
            result = self._fetch_sdkt_zip(session, log)
        log(f"KBV: {len(result.carriers)} Kostenträger gelesen")
        return result

    def _fetch_installer(self, session: requests.Session, log: Log) -> SourceResult | None:
        log(f"KBV: Lese Verzeichnis {self.installer_index_url}")
        jar_url = find_latest_installer(net.get(session, self.installer_index_url).text)
        if not jar_url:
            log("KBV: Kein Stammdateien-Installer gefunden")
            return None
        log(f"KBV: Lade {jar_url.rsplit('/', 1)[-1]} (ca. 200 MB, wird zwischengespeichert)")
        jar_path = net.download_cached(session, jar_url)
        found = extract_kts_from_installer(jar_path)
        if not found:
            log("KBV: Keine kts_*.xml im Installer gefunden")
            return None
        name, data = found
        log(f"KBV: Verwende {name}")
        carriers, _header = parse_sdkt_xml(data, name)
        return SourceResult(carriers=carriers)

    def _fetch_sdkt_zip(self, session: requests.Session, log: Log) -> SourceResult:
        log(f"KBV: Lese Verzeichnis {self.index_url}")
        listing = net.get(session, self.index_url).text
        zip_url = find_latest_zip(listing, self.index_url)
        if not zip_url:
            return SourceResult(warnings=["KBV-SDKT: Keine SDKT_V*.zip im Verzeichnis gefunden."])
        log(f"KBV: Lade {zip_url.rsplit('/', 1)[-1]}")
        return parse_sdkt_zip(net.get(session, zip_url).content)
