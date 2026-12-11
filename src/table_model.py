"""Qt table model and filter proxy for the carrier list."""

from __future__ import annotations

from dataclasses import astuple

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt

from src.models import CARRIER_FIELDS, CostCarrier

HEADERS = {
    "ik": "IK",
    "vknr": "VKNR",
    "name": "Name",
    "kurzname": "Kurzname",
    "traegertyp": "Trägertyp",
    "traegergruppe": "Trägergruppe (KBV)",
    "rolle": "Rolle",
    "weitere_iks": "Weitere IKs",
    "gueltig_ab": "Gültig ab",
    "gueltig_bis": "Gültig bis",
    "strasse": "Straße",
    "plz": "PLZ",
    "ort": "Ort",
    "postfach": "Postfach",
    "postfach_plz": "PLZ Postfach",
    "postfach_ort": "Ort Postfach",
    "kv_bezirk": "KV",
    "nachfolger": "Nachfolger (VKNR)",
    "letztes_quartal": "Letztes Quartal",
    "telefon": "Telefon",
    "email": "E-Mail",
    "website": "Website",
    "status": "Status",
    "quelle": "Quelle",
}
SEARCH_COLUMNS = [CARRIER_FIELDS.index(n) for n in ("ik", "vknr", "name", "kurzname", "ort", "plz")]


class CarrierTableModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self._rows: list[tuple[str, ...]] = []
        self.carriers: list[CostCarrier] = []

    def set_carriers(self, carriers: list[CostCarrier]) -> None:
        self.beginResetModel()
        self.carriers = carriers
        self._rows = [astuple(c) for c in carriers]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(CARRIER_FIELDS)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self._rows[index.row()][index.column()]
        return None

    def headerData(self, section: int, orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return HEADERS.get(CARRIER_FIELDS[section], CARRIER_FIELDS[section])
        return super().headerData(section, orientation, role)


class CarrierFilterProxy(QSortFilterProxyModel):
    """Free-text search plus exact filters on type, status and role."""

    def __init__(self) -> None:
        super().__init__()
        self.search = ""
        self.exact: dict[int, str] = {}

    def set_search(self, text: str) -> None:
        self.search = text.strip().lower()
        self.invalidateFilter()

    def set_exact(self, field_name: str, value: str) -> None:
        column = CARRIER_FIELDS.index(field_name)
        if value:
            self.exact[column] = value
        else:
            self.exact.pop(column, None)
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        for column, value in self.exact.items():
            if model.index(source_row, column, source_parent).data() != value:
                return False
        if not self.search:
            return True
        return any(
            self.search in (model.index(source_row, c, source_parent).data() or "").lower()
            for c in SEARCH_COLUMNS
        )

    def visible_carriers(self) -> list[CostCarrier]:
        model: CarrierTableModel = self.sourceModel()
        return [
            model.carriers[self.mapToSource(self.index(r, 0)).row()] for r in range(self.rowCount())
        ]
