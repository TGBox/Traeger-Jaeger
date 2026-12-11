"""Data models shared by all sources."""

from __future__ import annotations

from dataclasses import dataclass, field, fields

# Coarse carrier categories used across all sources.
TYPE_GKV = "GKV"
TYPE_PFLEGE = "PFLEGE"
TYPE_UV = "UNFALLVERSICHERUNG"
TYPE_SOZIALHILFE = "SOZIALHILFE"
TYPE_HEILFUERSORGE = "HEILFUERSORGE"
TYPE_AUSLAND = "AUSLAND"
TYPE_RV = "RENTENVERSICHERUNG"
TYPE_PKV = "PKV"
TYPE_SONSTIGE = "SONSTIGE"

ROLE_CARRIER = "Kostenträger"
ROLE_RECEIVER = "Annahmestelle/Dienstleister"


@dataclass
class CostCarrier:
    """One cost carrier (or related institution) as delivered by a source."""

    ik: str = ""
    vknr: str = ""
    name: str = ""
    kurzname: str = ""
    traegertyp: str = TYPE_SONSTIGE
    traegergruppe: str = ""
    rolle: str = ROLE_CARRIER
    weitere_iks: str = ""
    gueltig_ab: str = ""
    gueltig_bis: str = ""
    strasse: str = ""
    plz: str = ""
    ort: str = ""
    postfach: str = ""
    postfach_plz: str = ""
    postfach_ort: str = ""
    kv_bezirk: str = ""
    nachfolger: str = ""
    letztes_quartal: str = ""
    telefon: str = ""
    email: str = ""
    website: str = ""
    status: str = ""
    quelle: str = ""

    @property
    def key(self) -> str:
        """Merge key: the IK if present, otherwise VKNR or name."""
        if self.ik:
            return f"IK:{self.ik}"
        if self.vknr:
            return f"VKNR:{self.vknr}"
        return f"NAME:{normalize_name(self.name)}"


@dataclass
class CarrierLink:
    """A VKG link from a GKV cost carrier file (Anhang 3 zur TA 1, § 302 SGB V)."""

    quell_ik: str = ""
    verknuepfungsart: str = ""
    ziel_ik: str = ""
    le_gruppe: str = ""
    abrechnungsstelle_ik: str = ""
    datenlieferungsart: str = ""
    uebermittlungsmedium: str = ""
    bundesland: str = ""
    kv_bezirk: str = ""
    abrechnungscode: str = ""
    tarifkennzeichen: str = ""
    unterverfahren: str = ""
    quelle: str = ""


@dataclass
class SourceResult:
    carriers: list[CostCarrier] = field(default_factory=list)
    links: list[CarrierLink] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def extend(self, other: SourceResult) -> None:
        self.carriers.extend(other.carriers)
        self.links.extend(other.links)
        self.warnings.extend(other.warnings)


CARRIER_FIELDS = [f.name for f in fields(CostCarrier)]
LINK_FIELDS = [f.name for f in fields(CarrierLink)]


def normalize_name(name: str) -> str:
    """Lower-case, umlaut-folded, alphanumeric-only name for fuzzy matching."""
    table = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
    folded = name.lower().translate(table)
    return "".join(ch for ch in folded if ch.isalnum())
