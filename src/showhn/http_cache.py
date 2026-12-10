"""Disk-cached JSON GET for the public HN APIs. Every response is stored with its fetch time."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests


class OfflineMiss(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, data, indent: int | None = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=indent, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class CachedJSON:
    def __init__(self, cache_dir: Path, offline: bool = False):
        self.cache_dir = cache_dir
        self.offline = offline
        self.session = requests.Session()

    def get(self, url: str, params: dict | None = None, retries: int = 5) -> dict:
        """Return {'url', 'params', 'fetched_at', 'data'}; served from disk when present."""
        key = hashlib.sha256(json.dumps([url, params], sort_keys=True).encode()).hexdigest()[:24]
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            return read_json(path)
        if self.offline:
            raise OfflineMiss(f"offline and not cached: {url} {params}")
        for attempt in range(retries):
            try:
                r = self.session.get(url, params=params, timeout=30)
            except requests.RequestException:
                time.sleep(2 ** attempt)
                continue
            if r.status_code in (200, 404):
                record = {
                    "url": url,
                    "params": params,
                    "fetched_at": now_iso(),
                    "data": r.json() if r.status_code == 200 else {"_status": 404},
                }
                write_json(path, record, indent=None)
                return record
            if r.status_code != 429 and r.status_code < 500:
                r.raise_for_status()
            time.sleep(2 ** attempt)
        raise RuntimeError(f"GET {url} failed after {retries} attempts")
