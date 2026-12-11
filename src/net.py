"""Shared HTTP session with sane timeouts and retries."""

from __future__ import annotations

import os
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src import __version__

TIMEOUT = 30


def create_session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = f"Traeger-Jaeger/{__version__}"
    retry = Retry(total=3, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504))
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def get(session: requests.Session, url: str) -> requests.Response:
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return response


def cache_dir() -> Path:
    """Per-user cache folder for large downloads."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
    folder = (Path(base) if base else Path.home() / ".cache") / "Traeger-Jaeger"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def download_cached(session: requests.Session, url: str) -> Path:
    """Download ``url`` into the cache once; reuse it while the server size is unchanged."""
    target = cache_dir() / url.rsplit("/", 1)[-1]
    head = session.head(url, timeout=TIMEOUT, allow_redirects=True)
    size = int(head.headers.get("Content-Length", "0") or 0)
    if target.exists() and size and target.stat().st_size == size:
        return target
    partial = target.with_suffix(target.suffix + ".part")
    with session.get(url, timeout=TIMEOUT, stream=True) as response:
        response.raise_for_status()
        with partial.open("wb") as f:
            for chunk in response.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    partial.replace(target)
    return target
