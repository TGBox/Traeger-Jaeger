from datetime import date

from src.models import ROLE_CARRIER, ROLE_RECEIVER, TYPE_PFLEGE
from src.sources.gkv_ke import parse_filename, parse_ke, select_current, split_segments

SAMPLE = (
    "UNA:+,? 'UNB+UNOC:3+104027544+999999999+260916:1100+00250++BK05Q426KE0'"
    "UNH+00001+KOTR:02:001:KV'IDK+101320032+99+SECURVITA BKK'VDT+20100701'FKT+01'"
    "VKG+01+101320032+5++++++00'VKG+03+107436557+5++07++++00'"
    "NAM+01+SECURVITA+Betriebskrankenkasse'ANS+1+20099+Hamburg+Lübeckertordamm 1-3'"
    "ANS+2+20039+Hamburg+105829'UNT+000012+00001'"
    "UNH+00002+KOTR:02:001:KV'IDK+107436557+99+DAV Test'VDT+20100101+20301231'FKT+01'"
    "NAM+01+Annahme?+Stelle'ANS+1+12345+Ort'UNT+000006+00002'UNZ+000002+00250'"
)


def test_split_segments_handles_escapes():
    segs = split_segments("NAM+01+A?+B'")
    assert segs == [["NAM", "01", "A+B"]]


def test_parse_ke_fields_and_roles():
    result = parse_ke(SAMPLE, "BK05Q426.ke0", "05")
    kasse, dav = result.carriers
    assert kasse.ik == "101320032"
    assert kasse.name == "SECURVITA Betriebskrankenkasse"  # running number not included
    assert (kasse.strasse, kasse.plz, kasse.ort) == ("Lübeckertordamm 1-3", "20099", "Hamburg")
    assert (kasse.postfach, kasse.postfach_plz) == ("105829", "20039")
    assert kasse.gueltig_ab == "20100701"
    assert kasse.rolle == ROLE_CARRIER
    assert dav.rolle == ROLE_RECEIVER
    assert dav.name == "Annahme+Stelle"
    assert dav.gueltig_bis == "20301231"
    link = result.links[1]
    assert (link.verknuepfungsart, link.ziel_ik, link.le_gruppe, link.datenlieferungsart) == (
        "03",
        "107436557",
        "5",
        "07",
    )
    assert link.abrechnungscode == "00"


def test_pflege_procedure_sets_type():
    result = parse_ke(SAMPLE, "BK06Q426.ke0", "06")
    assert result.carriers[0].traegertyp == TYPE_PFLEGE


def test_parse_filename_variants():
    f = parse_filename("https://x/y/BK4aQ127.ke1")
    assert (f.kassenart, f.verfahren, f.valid_from, f.version) == ("BK", "4A", date(2027, 1, 1), 1)
    assert parse_filename("BN050526.ke0").valid_from == date(2026, 5, 1)
    assert parse_filename("readme.pdf") is None


def test_select_current_picks_valid_file_and_latest_supplement():
    files = [
        parse_filename(n) for n in ("AO05Q127.ke1", "AO05Q426.ke2", "AO05Q426.ke3", "LK05Q127.ke0")
    ]
    chosen = {f.filename for f in select_current(files, date(2026, 12, 11))}
    assert chosen == {"AO05Q426.ke3", "LK05Q127.ke0"}
    chosen = {f.filename for f in select_current(files, date(2027, 1, 1))}
    assert "AO05Q127.ke1" in chosen
