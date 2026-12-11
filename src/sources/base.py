"""Common interface for all sources."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Protocol

import requests

from src.models import SourceResult

Log = Callable[[str], None]


class Source(Protocol):
    #: Label shown in the GUI.
    label: str

    def fetch(self, session: requests.Session, log: Log, stichtag: date) -> SourceResult: ...
