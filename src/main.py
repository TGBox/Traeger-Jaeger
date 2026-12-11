"""Traeger-Jaeger main window."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QSettings, Qt, QThread
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from src import __version__, export
from src.merge import STATUS_ENDED, STATUS_FUTURE, STATUS_VALID
from src.models import (
    ROLE_CARRIER,
    ROLE_RECEIVER,
    TYPE_AUSLAND,
    TYPE_GKV,
    TYPE_HEILFUERSORGE,
    TYPE_PFLEGE,
    TYPE_PKV,
    TYPE_RV,
    TYPE_SONSTIGE,
    TYPE_SOZIALHILFE,
    TYPE_UV,
)
from src.pipeline import RunResult
from src.sources.base import Source
from src.sources.dguv import DguvSource
from src.sources.dguv_ik import DguvIkSource
from src.sources.drv import DrvSource
from src.sources.gkv_ke import DEFAULT_PROCEDURES, PROCEDURES, GkvKeSource
from src.sources.kbv_sdkt import KbvSdktSource
from src.sources.local_csv import LocalCsvSource
from src.sources.pkv import PkvSource
from src.table_model import CarrierFilterProxy, CarrierTableModel
from src.theme import THEME_DARK, THEME_LIGHT, apply_theme
from src.worker import FetchWorker

ALL = "Alle"
DEFAULT_LOCAL_DIR = Path.home() / "Traeger-Jaeger" / "lokale_quellen"


def _icon_path() -> Path:
    """Icon location in the source tree and in a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / "TrägerJäger.ico"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"Traeger-Jaeger {__version__} – Kostenträger-Stammdaten")
        self.resize(1400, 850)
        self.settings = QSettings("Traeger-Jaeger", "Traeger-Jaeger")
        self.result = RunResult()
        self._thread: QThread | None = None
        self._worker: FetchWorker | None = None

        self.model = CarrierTableModel()
        self.proxy = CarrierFilterProxy()
        self.proxy.setSourceModel(self.model)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_source_panel())
        splitter.addWidget(self._build_result_panel())
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 1060])
        self.setCentralWidget(splitter)

        QShortcut(QKeySequence(Qt.Key.Key_F11), self, self.toggle_fullscreen)
        self._build_menu()
        if _icon_path().exists():
            self.setWindowIcon(QIcon(str(_icon_path())))
        geometry = self.settings.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        self.statusBar().showMessage("Bereit. F11 schaltet den Vollbildmodus um.")

    def _build_menu(self) -> None:
        view = self.menuBar().addMenu("Ansicht")
        fullscreen = QAction("Vollbild", self)
        fullscreen.setShortcut(QKeySequence(Qt.Key.Key_F11))
        fullscreen.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        fullscreen.triggered.connect(self.toggle_fullscreen)
        view.addAction(fullscreen)
        view.addSeparator()
        group = QActionGroup(self)
        current = self.settings.value("theme", THEME_LIGHT)
        for theme, label in ((THEME_LIGHT, "Helles Design"), (THEME_DARK, "Dunkles Design")):
            action = QAction(label, self, checkable=True)
            action.setChecked(theme == current)
            action.triggered.connect(lambda _checked, t=theme: self.set_theme(t))
            group.addAction(action)
            view.addAction(action)

    def set_theme(self, theme: str) -> None:
        self.settings.setValue("theme", theme)
        apply_theme(QApplication.instance(), theme)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)

    # --- UI construction -------------------------------------------------------------
    def _build_source_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        sources_box = QGroupBox("Datenquellen")
        sources_layout = QVBoxLayout(sources_box)
        self.cb_kbv = QCheckBox(KbvSdktSource.label)
        self.cb_gkv = QCheckBox(GkvKeSource.label)
        self.cb_dguv = QCheckBox(DguvSource.label)
        self.cb_dguv_ik = QCheckBox(DguvIkSource.label)
        self.cb_drv = QCheckBox(DrvSource.label)
        self.cb_pkv = QCheckBox(PkvSource.label)
        self.cb_local = QCheckBox(LocalCsvSource.label)
        for cb in (
            self.cb_kbv,
            self.cb_gkv,
            self.cb_dguv,
            self.cb_dguv_ik,
            self.cb_drv,
            self.cb_pkv,
        ):
            cb.setChecked(True)
        sources_layout.addWidget(self.cb_kbv)
        sources_layout.addWidget(self.cb_gkv)

        self.procedure_boxes: dict[str, QCheckBox] = {}
        for code, label in PROCEDURES.items():
            cb = QCheckBox(label)
            cb.setChecked(code in DEFAULT_PROCEDURES)
            cb.setStyleSheet("margin-left: 20px;")
            self.cb_gkv.toggled.connect(cb.setEnabled)
            self.procedure_boxes[code] = cb
            sources_layout.addWidget(cb)

        for cb in (self.cb_dguv_ik, self.cb_dguv, self.cb_drv, self.cb_pkv, self.cb_local):
            sources_layout.addWidget(cb)
        local_row = QHBoxLayout()
        self.local_dir = QLineEdit(str(self.settings.value("local_dir", DEFAULT_LOCAL_DIR)))
        browse = QPushButton("Wählen …")
        browse.clicked.connect(self.choose_local_dir)
        local_row.addWidget(self.local_dir)
        local_row.addWidget(browse)
        sources_layout.addLayout(local_row)
        self.cb_local.setChecked(self.settings.value("use_local", False, type=bool))
        layout.addWidget(sources_box)

        options = QFormLayout()
        self.stichtag = QDateEdit(QDate.currentDate())
        self.stichtag.setCalendarPopup(True)
        self.stichtag.setDisplayFormat("dd.MM.yyyy")
        self.stichtag.setToolTip(
            "Bestimmt, welche GKV-Datei verwendet wird und welcher Eintrag als gültig gilt."
        )
        options.addRow("Stichtag:", self.stichtag)
        layout.addLayout(options)

        self.btn_fetch = QPushButton("Daten abrufen")
        self.btn_fetch.setObjectName("primary")
        self.btn_fetch.clicked.connect(self.start_fetch)
        layout.addWidget(self.btn_fetch)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)

        layout.addWidget(QLabel("Protokoll:"))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        layout.addWidget(self.log_view, 1)
        return panel

    def _build_result_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Suche nach IK, VKNR, Name, Ort, PLZ …")
        self.search.textChanged.connect(self.proxy.set_search)
        filters.addWidget(self.search, 2)

        self.filter_type = self._combo(
            "traegertyp",
            [
                TYPE_GKV,
                TYPE_PFLEGE,
                TYPE_UV,
                TYPE_RV,
                TYPE_PKV,
                TYPE_SOZIALHILFE,
                TYPE_HEILFUERSORGE,
                TYPE_AUSLAND,
                TYPE_SONSTIGE,
            ],
        )
        self.filter_status = self._combo("status", [STATUS_VALID, STATUS_ENDED, STATUS_FUTURE])
        self.filter_role = self._combo("rolle", [ROLE_CARRIER, ROLE_RECEIVER])
        for label, combo in (
            ("Typ:", self.filter_type),
            ("Status:", self.filter_status),
            ("Rolle:", self.filter_role),
        ):
            filters.addWidget(QLabel(label))
            filters.addWidget(combo)
        layout.addLayout(filters)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.count_label = QLabel("Keine Daten geladen.")
        bottom.addWidget(self.count_label, 1)
        self.btn_export = QPushButton("Angezeigte Liste als CSV exportieren …")
        self.btn_export.clicked.connect(self.export_carriers)
        self.btn_export_links = QPushButton("GKV-Verknüpfungen als CSV exportieren …")
        self.btn_export_links.clicked.connect(self.export_links)
        for btn in (self.btn_export, self.btn_export_links):
            btn.setEnabled(False)
            bottom.addWidget(btn)
        layout.addLayout(bottom)

        self.proxy.rowsInserted.connect(self.update_count)
        self.proxy.rowsRemoved.connect(self.update_count)
        self.proxy.modelReset.connect(self.update_count)
        self.proxy.layoutChanged.connect(self.update_count)
        return panel

    def _combo(self, field_name: str, values: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.addItems([ALL, *values])

        def changed(text: str) -> None:
            self.proxy.set_exact(field_name, "" if text == ALL else text)
            self.update_count()

        combo.currentTextChanged.connect(changed)
        return combo

    # --- actions ---------------------------------------------------------------------
    def toggle_fullscreen(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def choose_local_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Ordner mit lokalen CSV-Dateien", self.local_dir.text()
        )
        if folder:
            self.local_dir.setText(folder)

    def selected_sources(self) -> list[Source]:
        # Order defines precedence when merging: local corrections first.
        sources: list[Source] = []
        if self.cb_local.isChecked():
            sources.append(LocalCsvSource(Path(self.local_dir.text())))
        if self.cb_kbv.isChecked():
            sources.append(KbvSdktSource())
        if self.cb_drv.isChecked():
            sources.append(DrvSource())
        if self.cb_dguv_ik.isChecked():
            sources.append(DguvIkSource())
        if self.cb_gkv.isChecked():
            codes = tuple(c for c, cb in self.procedure_boxes.items() if cb.isChecked())
            if codes:
                sources.append(GkvKeSource(codes))
        if self.cb_dguv.isChecked():
            sources.append(DguvSource())
        if self.cb_pkv.isChecked():
            sources.append(PkvSource())
        return sources

    def start_fetch(self) -> None:
        sources = self.selected_sources()
        if not sources:
            QMessageBox.information(
                self, "Keine Quelle", "Bitte mindestens eine Datenquelle wählen."
            )
            return
        self.settings.setValue("local_dir", self.local_dir.text())
        self.settings.setValue("use_local", self.cb_local.isChecked())

        self.log_view.clear()
        self.btn_fetch.setEnabled(False)
        self.progress.show()
        stichtag = self.stichtag.date().toPython()
        assert isinstance(stichtag, date)

        self._thread = QThread(self)
        self._worker = FetchWorker(sources, stichtag)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.log)
        self._worker.finished.connect(self.on_finished)
        self._worker.failed.connect(self.on_failed)
        self._worker.finished.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.start()

    def log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def on_finished(self, result: RunResult) -> None:
        self.result = result
        self.model.set_carriers(result.carriers)
        self.table.resizeColumnsToContents()
        self._fetch_done()
        for warning in result.warnings:
            self.log(f"HINWEIS: {warning}")
        if result.errors:
            QMessageBox.warning(
                self,
                "Nicht alle Quellen geladen",
                "Folgende Quellen konnten nicht geladen werden:\n\n" + "\n".join(result.errors),
            )
        self.btn_export.setEnabled(bool(result.carriers))
        self.btn_export_links.setEnabled(bool(result.links))

    def on_failed(self, message: str) -> None:
        self._fetch_done()
        QMessageBox.critical(self, "Fehler", message)

    def _fetch_done(self) -> None:
        self.progress.hide()
        self.btn_fetch.setEnabled(True)
        self.update_count()

    def update_count(self, *_args) -> None:
        total = self.model.rowCount()
        shown = self.proxy.rowCount()
        self.count_label.setText(f"{shown} von {total} Einträgen angezeigt")

    def _save_path(self, title: str, default_name: str) -> Path | None:
        start = str(Path(self.settings.value("export_dir", str(Path.home()))) / default_name)
        path, _ = QFileDialog.getSaveFileName(self, title, start, "CSV-Dateien (*.csv)")
        if not path:
            return None
        self.settings.setValue("export_dir", str(Path(path).parent))
        return Path(path)

    def export_carriers(self) -> None:
        carriers = self.proxy.visible_carriers()
        path = self._save_path(
            "Kostenträger exportieren", f"kostentraeger_{date.today():%Y%m%d}.csv"
        )
        if path:
            export.write_carriers(path, carriers)
            self.statusBar().showMessage(f"{len(carriers)} Einträge exportiert nach {path}")

    def export_links(self) -> None:
        path = self._save_path(
            "Verknüpfungen exportieren", f"verknuepfungen_{date.today():%Y%m%d}.csv"
        )
        if path:
            export.write_links(path, self.result.links)
            self.statusBar().showMessage(
                f"{len(self.result.links)} Verknüpfungen exportiert nach {path}"
            )


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_theme(app, QSettings("Traeger-Jaeger", "Traeger-Jaeger").value("theme", THEME_LIGHT))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
