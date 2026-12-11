"""Merge records from several sources into one list."""

from __future__ import annotations

import re
from dataclasses import fields, replace
from datetime import date, timedelta

from src.models import TYPE_UV, CostCarrier

STATUS_VALID = "gültig"
STATUS_ENDED = "beendet"
STATUS_FUTURE = "zukünftig"

_FILL_FIELDS = [f.name for f in fields(CostCarrier) if f.name not in ("quelle", "status")]


def to_iso(value: str) -> str:
    """Normalize ``YYYYMMDD`` or ``YYYY-MM-DD`` to ``YYYY-MM-DD``; leave others unchanged."""
    v = value.strip()
    if len(v) == 8 and v.isdigit():
        return f"{v[:4]}-{v[4:6]}-{v[6:]}"
    return v


def _quarter_end(quarter: str) -> date | None:
    """SDKT 'letztes_quartal' is 'YYYYQ' (e.g. 20173)."""
    if len(quarter) != 5 or not quarter.isdigit() or quarter[4] not in "1234":
        return None
    year, q = int(quarter[:4]), int(quarter[4])
    if q == 4:
        return date(year, 12, 31)
    return date(year, q * 3 + 1, 1) - timedelta(days=1)


def compute_status(carrier: CostCarrier, stichtag: date) -> str:
    def parse(v: str) -> date | None:
        try:
            return date.fromisoformat(v)
        except ValueError:
            return None

    start, end = parse(carrier.gueltig_ab), parse(carrier.gueltig_bis)
    quarter_end = _quarter_end(carrier.letztes_quartal)
    if start and start > stichtag:
        return STATUS_FUTURE
    if (end and end < stichtag) or (quarter_end and quarter_end < stichtag):
        return STATUS_ENDED
    return STATUS_VALID


def _fill(target: CostCarrier, other: CostCarrier) -> None:
    for name in _FILL_FIELDS:
        if not getattr(target, name) and getattr(other, name):
            setattr(target, name, getattr(other, name))
    sources = target.quelle.split(" | ") if target.quelle else []
    for src in other.quelle.split(" | "):
        if src and src not in sources:
            sources.append(src)
    target.quelle = " | ".join(sources)


def _tokens(name: str) -> tuple[str, ...]:
    """Word tokens for insurer matching: no parentheses, umlauts folded, BG abbreviated."""
    name = re.sub(r"\([^)]*\)", " ", name).lower()
    name = name.translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    words = re.findall(r"[a-z0-9]+", name.replace("berufsgenossenschaft", "bg"))
    return tuple(w for w in words if w not in ("der", "die", "des", "und", "fuer"))


def _contains(haystack: tuple[str, ...], needle: tuple[str, ...]) -> bool:
    n = len(needle)
    return any(haystack[i : i + n] == needle for i in range(len(haystack) - n + 1))


def _match_by_name(carrier: CostCarrier, candidates: list[CostCarrier]) -> CostCarrier | None:
    """Find the accident insurer with an IK that best matches the name.

    Exact matches win; otherwise candidates whose words contain the full or short
    name as a word sequence, preferring the head office ("Hauptverwaltung") and
    then the shortest name.
    """
    keys = [k for k in (_tokens(carrier.name), _tokens(carrier.kurzname)) if len(k) >= 2]
    if not keys:
        return None
    exact = [c for c in candidates if _tokens(c.name) in keys]
    if exact:
        return exact[0]
    containing = [c for c in candidates if any(_contains(_tokens(c.name), k) for k in keys)]
    if not containing:
        return None
    return min(
        containing,
        key=lambda c: ("hauptverwaltung" not in c.name.lower(), len(c.name)),
    )


def merge(carriers: list[CostCarrier], stichtag: date) -> list[CostCarrier]:
    """Merge by IK. Earlier records win; later ones only fill empty fields.

    Records with an IK but different VKNR (KBV history) stay separate rows.
    Records without IK (e.g. DGUV) are matched by name to accident insurers.
    """
    groups: dict[str, list[CostCarrier]] = {}
    for c in carriers:
        c = replace(c, gueltig_ab=to_iso(c.gueltig_ab), gueltig_bis=to_iso(c.gueltig_bis))
        groups.setdefault(c.key, []).append(c)

    merged: list[CostCarrier] = []
    for group in groups.values():
        with_vknr: dict[str, CostCarrier] = {}
        without_vknr: list[CostCarrier] = []
        for c in group:
            if c.vknr and c.ik:
                with_vknr.setdefault(c.vknr, c)
            else:
                without_vknr.append(c)
        primaries = list(with_vknr.values()) or [without_vknr.pop(0)]
        for primary in primaries:
            for other in without_vknr:
                _fill(primary, other)
        merged.extend(primaries)

    # Attach IK-less records (DGUV) to known accident insurers by name.
    uv_with_ik = [c for c in merged if c.ik and c.traegertyp == TYPE_UV]
    result: list[CostCarrier] = []
    for c in merged:
        if not c.ik and c.traegertyp == TYPE_UV:
            match = _match_by_name(c, uv_with_ik)
            if match:
                _fill(match, c)
                continue
        result.append(c)

    for c in result:
        c.status = compute_status(c, stichtag)
    result.sort(key=lambda c: (c.traegertyp, c.name.lower(), c.ik, c.vknr))
    return result
