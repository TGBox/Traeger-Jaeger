import io
import zipfile

from src.models import TYPE_GKV, TYPE_SOZIALHILFE
from src.sources.kbv_sdkt import find_latest_zip, parse_sdkt_xml, parse_sdkt_zip

XML = """<?xml version="1.0" encoding="ISO-8859-1"?>
<ehd:ehd xmlns:ehd="urn:ehd/001" xmlns="urn:ehd/kts/001">
 <ehd:header><ehd:service_tmr V="2025-01-01..2025-03-31"/>
  <ehd:keytabs><ehd:keytab>
   <ehd:key V="01" S="1.2.276.0.76.5.240" DN="Primärkasse AOK"/>
   <ehd:key V="59" S="1.2.276.0.76.5.240" DN="Sonstige Kostenträger SHT"/>
  </ehd:keytab></ehd:keytabs></ehd:header>
 <ehd:body><kostentraeger_liste>
  <kostentraeger V="01101">
   <gueltigkeit V="1994-01-01..2017-09-30"/>
   <vertrags_kv V="01"/>
   <bezeichnung><name V="AOK Test"/><kurzname V="AOK T"/></bezeichnung>
   <kostentraegergruppe V="01"/>
   <ik_liste><ik V="109999999"/><ik R="abrechnungs_ik" V="101317004"/></ik_liste>
   <existenzbeendigung V="F"><letztes_quartal V="20173"/>
    <aufnehmender_kostentraeger V="18111"/></existenzbeendigung>
   <adresse_liste>
    <adresse R="anschrift"><STR V="Edisonstr. 70"/><ZIP V="24145"/><CTY V="Kiel"/></adresse>
    <adresse R="postfach"><POB V="7030"/><ZIP V="24170"/><CTY V="Kiel"/></adresse>
   </adresse_liste>
  </kostentraeger>
  <kostentraeger V="12345">
   <gueltigkeit V="2020-01-01.."/>
   <bezeichnung><name V="Sozialamt X"/></bezeichnung>
   <kostentraegergruppe V="59"/>
  </kostentraeger>
 </kostentraeger_liste></ehd:body></ehd:ehd>""".encode("iso-8859-1")


def test_parse_sdkt_xml():
    carriers, header = parse_sdkt_xml(XML, "test.xml")
    aok, sozial = carriers
    assert header["zeitraum"] == "2025-01-01..2025-03-31"
    assert (aok.vknr, aok.ik, aok.weitere_iks) == ("01101", "101317004", "109999999")
    assert aok.traegertyp == TYPE_GKV
    assert aok.traegergruppe == "01 Primärkasse AOK"
    assert (aok.gueltig_ab, aok.gueltig_bis) == ("1994-01-01", "2017-09-30")
    assert (aok.strasse, aok.plz, aok.postfach) == ("Edisonstr. 70", "24145", "7030")
    assert (aok.nachfolger, aok.letztes_quartal) == ("18111", "20173")
    assert sozial.traegertyp == TYPE_SOZIALHILFE
    assert sozial.ik == ""


def test_parse_zip_warns_on_test_file():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("XML/kts_ztest.xml", XML)
        z.writestr("Schema/kts.xsd", "<xs/>")
    result = parse_sdkt_zip(buf.getvalue())
    assert len(result.carriers) == 2
    assert any("Testdatei" in w for w in result.warnings)


def test_find_latest_zip():
    html = '<a href="SDKT_V1.05.zip">x</a><a href="SDKT_V1.10.zip">y</a><a href="SDKT_V1.9.zip">'
    assert find_latest_zip(html, "https://h/SDKT/") == "https://h/SDKT/SDKT_V1.10.zip"
    assert find_latest_zip("<html></html>") is None
