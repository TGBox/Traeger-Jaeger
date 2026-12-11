"""Background worker that runs the pipeline outside the GUI thread."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QObject, Signal, Slot

from src import pipeline
from src.sources.base import Source


class FetchWorker(QObject):
    progress = Signal(str)
    finished = Signal(object)  # pipeline.RunResult
    failed = Signal(str)

    def __init__(self, sources: list[Source], stichtag: date) -> None:
        super().__init__()
        self.sources = sources
        self.stichtag = stichtag

    @Slot()
    def run(self) -> None:
        try:
            result = pipeline.run(self.sources, self.stichtag, self.progress.emit)
        except Exception as exc:  # noqa: BLE001 - surface any error in the GUI
            self.failed.emit(str(exc))
        else:
            self.finished.emit(result)
