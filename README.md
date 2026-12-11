# Traeger-Jaeger

Desktop-Anwendung (PySide6), die Kostenträger-Stammdaten aus öffentlichen Quellen
lädt, zusammenführt und als CSV exportiert, als Grundlage für die PVS-Entwicklung.

## Voraussetzungen

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Setup & Ausführung

```bash
uv sync
uv run main        # GUI starten
uv run test        # Tests
uv run lint        # Ruff
uv run build       # Standalone-Exe mit PyInstaller (dist/Traeger-Jaeger)
```

## Datenquellen

| Quelle | Inhalt | Ermittlung |
| --- | --- | --- |
| KBV-SDKT (`update.kbv.de/ita-update/Stammdateien/`) | Kostenträger mit VKNR, IK, Trägergruppe, Gültigkeit, Nachfolger (inkl. Sozialämter, Heilfürsorge, Ausland, UV) | produktive `kts_*.xml` aus dem neuesten Installer `KBV_Stammdateien/kbv_stammdateien.*.jar` (ca. 200 MB, wird im Benutzer-Cache zwischengespeichert); Rückfall: `SDKT/SDKT_V*.zip` (nur Testdatei) |
| DGUV-IK-Liste (PDF) | IKs aller UV-Träger inkl. Bezirksverwaltungen, Verbindungsstellen, SER/SEG | `uebersichtsliste-der-institutionskennzeichen.pdf` |
| DRV (`deutsche-rentenversicherung.de`) | IKs aller Rentenversicherungsträger | HTML-Tabelle auf der Seite zu Reha § 301 |
| PKV-Verband (`pkv.de`) | Mitgliedsunternehmen mit Anschrift, **ohne IK** | Mitgliederseite |
| GKV-Kostenträgerdateien (`gkv-datenaustausch.de`) | IK, Anschrift, Verknüpfungen (VKG) für Sonstige LE, Pflege, optional KH und Apotheken | Seiten werden über die Leistungserbringer-Übersicht gefunden; je Kassenart die zum Stichtag gültige Datei mit dem höchsten Nachtrag |
| DGUV (`dguv.de`) | Berufsgenossenschaften und Unfallkassen mit Anschrift (ohne IK) | BG-Seite und Unfallkassen-Seiten je Bundesland |
| Lokale CSV-Dateien | Eigene Ergänzungen (z. B. PKV, Beihilfe, fehlende IKs) | alle `*.csv` im gewählten Ordner, Spalten wie im Export |

Zusammenführung: nach IK. Frühere Quellen haben Vorrang (Lokal, KBV, DRV, DGUV-IK, GKV, DGUV, PKV);
spätere füllen nur leere Felder. KBV-Einträge mit gleicher IK, aber unterschiedlicher
VKNR bleiben getrennt. DGUV-Einträge werden per Name an UV-Träger mit IK angehängt.

Hinweise:

- Für die KBV-Stammdateien gilt die KBV-Lizenzvereinbarung Stammdateien.
- Beihilfestellen haben keine öffentliche Quelle und werden über lokale CSV-Dateien gepflegt.

## Projektstruktur

```text
src/
├── main.py          # Hauptfenster
├── worker.py        # QThread-Worker
├── table_model.py   # Tabellenmodell + Filter
├── pipeline.py      # Quellen abrufen + zusammenführen (ohne GUI)
├── merge.py         # Zusammenführung, Status zum Stichtag
├── export.py        # CSV-Export
├── models.py        # Datenklassen
├── net.py           # HTTP-Session (Timeout, Retries)
└── sources/         # kbv_sdkt, gkv_ke, dguv, dguv_ik, drv, pkv, local_csv
```
