from datetime import date

from src.merge import STATUS_ENDED, STATUS_FUTURE, STATUS_VALID, compute_status, merge
from src.models import TYPE_UV, CostCarrier

DAY = date(2026, 12, 11)


def test_merge_fills_empty_fields_and_keeps_precedence():
    a = CostCarrier(ik="1", name="Lokal", quelle="LOKAL:a")
    b = CostCarrier(ik="1", name="KBV", plz="12345", quelle="KBV")
    (row,) = merge([a, b], DAY)
    assert (row.name, row.plz, row.quelle) == ("Lokal", "12345", "LOKAL:a | KBV")


def test_merge_keeps_kbv_history_rows_separate():
    rows = merge(
        [
            CostCarrier(ik="1", vknr="11111", name="Alt"),
            CostCarrier(ik="1", vknr="22222", name="Neu"),
            CostCarrier(ik="1", name="GKV", strasse="Weg 1"),
        ],
        DAY,
    )
    assert sorted(r.vknr for r in rows) == ["11111", "22222"]
    assert all(r.strasse == "Weg 1" for r in rows)


def test_merge_attaches_dguv_by_name():
    kbv = CostCarrier(ik="120000000", name="Unfallkasse Hessen", traegertyp=TYPE_UV)
    dguv = CostCarrier(name="Unfallkasse Hessen", traegertyp=TYPE_UV, website="http://ukh")
    (row,) = merge([kbv, dguv], DAY)
    assert row.website == "http://ukh"


def test_status_and_date_normalisation():
    (row,) = merge([CostCarrier(ik="1", gueltig_ab="20100101", gueltig_bis="20201231")], DAY)
    assert (row.gueltig_ab, row.status) == ("2010-01-01", STATUS_ENDED)
    assert compute_status(CostCarrier(gueltig_ab="2027-01-01"), DAY) == STATUS_FUTURE
    assert compute_status(CostCarrier(letztes_quartal="20263"), DAY) == STATUS_ENDED
    assert compute_status(CostCarrier(letztes_quartal="20264"), DAY) == STATUS_VALID
