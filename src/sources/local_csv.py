"""Locally maintained CSV files for carriers without a public source.

Use this for PKV, Beihilfe, missing IKs of BG/UK etc. Every ``*.csv`` in the
folder is read (UTF-8, ``;`` separated). Column names are the export columns;
unknown columns are ignored and missing ones stay empty.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import requests

from src.models import CARRIER_FIELDS, TYPE_SONSTIGE, CostCarrier, SourceResult
from src.sources.base import Log

TEMPLATE_NAME = "vorlage_kostentraeger.csv"


def write_template(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    template = folder / TEMPLATE_NAME
    if not template.exists():
        with template.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerow(CARRIER_FIELDS)
    return template


def read_folder(folder: Path) -> SourceResult:
    result = SourceResult()
    for csv_file in sorted(folder.glob("*.csv")):
        with csv_file.open(newline="", encoding="utf-8-sig") as f:
            for raw in csv.DictReader(f, delimiter=";"):
                values = {k: (raw.get(k) or "").strip() for k in CARRIER_FIELDS}
                if not (values["ik"] or values["name"]):
                    continue
                values["traegertyp"] = values["traegertyp"].upper() or TYPE_SONSTIGE
                values["quelle"] = f"LOKAL:{csv_file.name}"
                result.carriers.append(CostCarrier(**values))
    return result


class LocalCsvSource:
    label = "Lokale Ergänzungen (CSV-Ordner)"

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult:
        if not self.folder.exists():
            write_template(self.folder)
            log(f"Lokal: Ordner angelegt, Vorlage unter {self.folder / TEMPLATE_NAME}")
        result = read_folder(self.folder)
        log(f"Lokal: {len(result.carriers)} Einträge aus {self.folder}")
        return result
