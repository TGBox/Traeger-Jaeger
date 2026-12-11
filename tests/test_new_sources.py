import io
import zipfile

from src.merge import merge
from src.models import TYPE_AUSLAND, TYPE_PKV, TYPE_RV, TYPE_SONSTIGE, TYPE_UV, CostCarrier
from src.sources.dguv_ik import parse_ik_list
from src.sources.drv import parse_drv_table
from src.sources.kbv_sdkt import extract_kts_from_pack, find_latest_installer
from src.sources.pkv import parse_members

PDF_TEXT = """ Referat Vertragswesen
Übersichtsliste der Institutionskennzeichen
IK Name UV-Träger
  Gewerbliche Berufsgenossenschaften
120790335 BG Holz und Metall Hauptverwaltung
120792235 BG Holz und Metall BV Mitte
120390810 BG Nahrungsmittel und Gastgewerbe Regionaldirektion Nord-Ost
Hannover
 Referat Vertragswesen und Rechtsangelegenheiten
2 / 3
120291182 Verwaltungs-Berufsgenossenschaft Hauptverwaltung
  Verbindungsstellen
121192399 Verbindungsstelle (DVUA) EE,FI
  Soziales Entschädigungsrecht
120892599 SER - Unfallkasse Baden-Württemberg
"""


def test_parse_ik_list_groups_and_wrapped_names():
    rows = parse_ik_list(PDF_TEXT, "x.pdf")
    assert [r.ik for r in rows] == [
        "120790335",
        "120792235",
        "120390810",
        "120291182",
        "121192399",
        "120892599",
    ]
    assert rows[2].name.endswith("Nord-Ost Hannover")
    assert rows[0].traegergruppe == "Gewerbliche Berufsgenossenschaften"
    assert [r.traegertyp for r in rows[3:]] == [TYPE_UV, TYPE_AUSLAND, TYPE_SONSTIGE]


def test_dguv_address_rows_attach_to_head_office():
    ik_rows = parse_ik_list(PDF_TEXT, "x.pdf")
    addresses = [
        CostCarrier(name="Berufsgenossenschaft Holz und Metall", traegertyp=TYPE_UV, plz="55124"),
        CostCarrier(name="Verwaltungs-Berufsgenossenschaft (VBG)", traegertyp=TYPE_UV, plz="22305"),
        CostCarrier(name="Unfallkasse Nord", traegertyp=TYPE_UV, plz="22083"),
    ]
    rows = {
        r.name: r for r in merge(ik_rows + addresses, __import__("datetime").date(2026, 12, 11))
    }
    assert rows["BG Holz und Metall Hauptverwaltung"].plz == "55124"
    assert rows["BG Holz und Metall BV Mitte"].plz == ""
    assert rows["Verwaltungs-Berufsgenossenschaft Hauptverwaltung"].plz == "22305"
    assert "Unfallkasse Nord" in rows  # no IK match, stays separate


def test_parse_drv_table():
    html = (
        "<table><tr><th>Träger</th><th>IK</th></tr>"
        "<tr><td><p>Deutsche Rentenversicherung Bund</p></td><td><p>111170019</p></td></tr>"
        "<tr><td>Fußnote</td><td>siehe oben</td></tr></table>"
    )
    (row,) = parse_drv_table(html, "x")
    assert (row.ik, row.name, row.traegertyp) == (
        "111170019",
        "Deutsche Rentenversicherung Bund",
        TYPE_RV,
    )


def test_parse_pkv_members():
    html = """<ul><li class="membercard"><h3 class="membercard__headline">Allianz</h3>
    <div class="membercard__content"><p>Private Krankenversicherungs-AG<br> Postfach 11 30<br>
    85765 Unterföhring<br> Tel. +49 89 3800-1000<br> Fax +49 800 4400103</p>
    <a href="https://www.allianz.de" class="membercard__link">Allianz</a></div></li>
    <li class="membercard"><h3 class="membercard__headline">PBeaKK</h3>
    <div class="membercard__content"><p>Postbeamtenkrankenkasse<br>Nauheimer Straße 98<br>
    70372 Stuttgart</p></div></li></ul>"""
    allianz, pbeakk = parse_members(html, "x")
    assert allianz.name == "Allianz Private Krankenversicherungs-AG"
    assert (allianz.postfach, allianz.postfach_plz, allianz.postfach_ort) == (
        "11 30",
        "85765",
        "Unterföhring",
    )
    assert (allianz.telefon, allianz.website, allianz.traegertyp) == (
        "+49 89 3800-1000",
        "https://www.allianz.de",
        TYPE_PKV,
    )
    assert (pbeakk.strasse, pbeakk.plz, pbeakk.ort) == ("Nauheimer Straße 98", "70372", "Stuttgart")


def test_find_latest_installer():
    html = (
        '<a href="kbv_stammdateien.2026.4.9.jar">a</a><a href="kbv_stammdateien.2027.1.3.jar">b</a>'
    )
    assert find_latest_installer(html, "https://h/").endswith("2027.1.3.jar")


def test_extract_kts_from_pack_skips_tests_and_picks_newest():
    blob = io.BytesIO()
    blob.write(b"%PDF-1.7 some other installer content ")
    for name, content in (
        ("kts_1.05_kbv_tf+2026q4_1.xml", b"<old/>"),
        ("kts_1.05_kbv_tf+2027q1_1_ztest.xml", b"<test/>"),
        ("kts_1.05_kbv_tf+2027q1_1.xml", b"<current/>" * 50),
    ):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(name, content)
        blob.write(buf.getvalue())
    name, data = extract_kts_from_pack(blob.getvalue())
    assert name == "kts_1.05_kbv_tf+2027q1_1.xml"
    assert data == b"<current/>" * 50
