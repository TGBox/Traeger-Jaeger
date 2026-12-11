from src.sources.dguv import child_pages, parse_insurers

PAGE = """<main><div class="content-col"><h1>BG</h1>
<p><b>Verwaltungs-Berufsgenossenschaft (VBG)<br></b>Massaquoipassage 1<br>22305 Hamburg<br>
Telefon: 040 5146-0<br><a href="http://www.vbg.de">www.vbg.de</a><br>
<a class="email" href="mailto:kundendialog@vbg.de">kundendialog@vbg.de</a></p>
<table><tr><td><b>Unfallversicherung Bund und Bahn (UVB)</b></td></tr>
<tr><td>Zentrale Postadresse:<br>26380 Wilhelmshaven<br>Telefon: 04421 407-4007<br>
<a href="mailto:info@uv-bund-bahn.de">E-Mail</a></td></tr></table>
<p><b>Unfallkasse Nord</b></p><p>Standort Hamburg:<br> Spohrstraße 2<br> 22083 Hamburg</p>
<p><a href="bayern/index.jsp">Bayern</a> <a href="../other/index.jsp">x</a></p>
</div></main>"""
URL = "https://www.dguv.de/de/bg-uk-lv/unfallkassen/index.jsp"


def test_parse_insurers():
    vbg, uvb, ukn = parse_insurers(PAGE, URL)
    assert (vbg.kurzname, vbg.strasse, vbg.plz, vbg.ort) == (
        "VBG",
        "Massaquoipassage 1",
        "22305",
        "Hamburg",
    )
    assert (vbg.telefon, vbg.email, vbg.website) == (
        "040 5146-0",
        "kundendialog@vbg.de",
        "http://www.vbg.de",
    )
    assert (uvb.strasse, uvb.plz, uvb.email) == ("", "26380", "info@uv-bund-bahn.de")
    assert (ukn.strasse, ukn.ort) == ("Spohrstraße 2", "Hamburg")


def test_child_pages_stay_below_index():
    assert child_pages(PAGE, URL) == [
        "https://www.dguv.de/de/bg-uk-lv/unfallkassen/bayern/index.jsp"
    ]
