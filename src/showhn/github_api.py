"""Cached, rate-limit-aware GitHub REST client (deterministic)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

from . import config as C
from .http_cache import OfflineMiss, now_iso, read_json, write_json
from .sanitize import redact, slim

RAW_ACCEPT = "application/vnd.github.raw+json"
README_STORE_CHARS = 6000
ATTEMPTS = 6


class GitHubClient:
    def __init__(self, token: str | None = None, cache_dir: Path = C.RAW / "gh", offline: bool = False):
        self.cache_dir = cache_dir
        self.offline = offline
        self.s = requests.Session()
        self.s.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        token = token or os.environ.get("GITHUB_TOKEN")
        if token and not offline:
            self.s.headers["Authorization"] = f"Bearer {token}"

    def _cache_path(self, kind: str, path: str, params: dict | None) -> Path:
        h = hashlib.sha256(json.dumps([kind, path, params], sort_keys=True).encode()).hexdigest()[:24]
        return self.cache_dir / f"{h}.json"

    def _cached(self, kind: str, path: str, params: dict | None, parse):
        """Serve from disk, else request with retries and store parse(response)."""
        cp = self._cache_path(kind, path, params)
        if cp.exists():
            return read_json(cp)["data"]
        if self.offline:
            raise OfflineMiss(f"offline and not cached: {path} {params}")
        data = self._request(kind, path, params, parse)
        write_json(cp, {"path": path, "params": params, "kind": kind,
                        "fetched_at": now_iso(), "data": data}, indent=None)
        return data

    def _request(self, kind: str, path: str, params: dict | None, parse):
        accept = RAW_ACCEPT if kind == "readme" else None
        headers = {"Accept": accept} if accept else {}
        status = 0
        for attempt in range(ATTEMPTS):
            try:
                r = self.s.get(C.GITHUB_API + path, params=params, headers=headers, timeout=45)
            except requests.RequestException:
                time.sleep(2 ** attempt)
                continue
            status = r.status_code
            if status == 200:
                self._respect_rate_limit(r)
                return parse(r)
            if status == 204:  # e.g. contributors of an empty repository
                return []
            if status == 401:
                raise SystemExit("GITHUB_TOKEN is invalid or expired (HTTP 401)")
            if status in (403, 429) and self._is_rate_limit(r):
                self._wait_for_limit(r, attempt)
                continue
            if status == 202 or status >= 500:
                time.sleep(2 + 2 * attempt)
                continue
            return {"_status": status}  # 404, 409 (empty), 451, non-rate-limit 403, 422
        return {"_status": status or 599}

    @staticmethod
    def _is_rate_limit(r: requests.Response) -> bool:
        return (r.status_code == 429 or "Retry-After" in r.headers
                or r.headers.get("X-RateLimit-Remaining") == "0" or "rate limit" in r.text.lower())

    @staticmethod
    def _wait_for_limit(r: requests.Response, attempt: int) -> None:
        if "Retry-After" in r.headers:
            time.sleep(int(r.headers["Retry-After"]) + 1)
        elif r.headers.get("X-RateLimit-Remaining") == "0":
            time.sleep(max(0, int(r.headers.get("X-RateLimit-Reset", "0")) - time.time()) + 2)
        else:  # secondary limit
            time.sleep(60 * (attempt + 1))

    @staticmethod
    def _respect_rate_limit(r: requests.Response) -> None:
        if int(r.headers.get("X-RateLimit-Remaining", "1000")) < 20:
            time.sleep(max(0, int(r.headers.get("X-RateLimit-Reset", "0")) - time.time()) + 2)

    def get(self, path: str, params: dict | None = None, kind: str = "json"):
        """Parsed JSON, or {'_status': code} when the resource cannot be served."""
        return self._cached(kind, path, params, lambda r: slim(r.json()))

    def paginate(self, path: str, params: dict | None = None, max_pages: int = 10) -> list | dict:
        """All items across pages; {'_status': code} if the first page cannot be served."""
        out: list = []
        for page in range(1, max_pages + 1):
            data = self.get(path, {**(params or {}), "per_page": 100, "page": page})
            if isinstance(data, dict):
                return out if page > 1 else data
            out += data
            if len(data) < 100:
                break
        return out

    def count(self, path: str, params: dict | None = None) -> int | None:
        """Exact number of items in a list endpoint, read from the Link header with per_page=1."""

        def parse(r: requests.Response):
            last = r.links.get("last", {}).get("url")
            if last:
                return {"count": int(parse_qs(urlparse(last).query)["page"][0])}
            return {"count": len(r.json())}

        data = self._cached("count", path, {**(params or {}), "per_page": 1}, parse)
        if isinstance(data, dict) and data.get("_status") == 409:  # empty repository
            return 0
        return data.get("count") if isinstance(data, dict) else 0

    def readme(self, full_name: str) -> dict:
        """{'chars': full length, 'badges': n, 'excerpt': first 6000 chars} or {'_status': code}."""

        def parse(r: requests.Response):
            text = r.content.decode("utf-8", errors="replace")
            return {"chars": len(text),
                    "images": len(re.findall(r"!\[|<img ", text)),
                    "excerpt": redact(text[:README_STORE_CHARS])}

        return self._cached("readme", f"/repos/{full_name}/readme", None, parse)

    def events_page(self, full_name: str, page: int) -> list | dict:
        """One page of repository events; only type and time are stored."""
        return self._cached("events", f"/repos/{full_name}/events", {"per_page": 100, "page": page},
                            lambda r: [{"type": e["type"], "created_at": e["created_at"]} for e in r.json()])
