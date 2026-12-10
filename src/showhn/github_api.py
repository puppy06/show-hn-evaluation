"""Cached, rate-limit-aware GitHub REST client (deterministic)."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import requests

from . import config as C

STAR_ACCEPT = "application/vnd.github.star+json"


class GitHubClient:
    def __init__(self, token: str | None = None, cache_dir: Path = C.RAW / "gh_http", offline: bool = False):
        self.token = token or os.environ.get("GITHUB_TOKEN")
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self.s = requests.Session()
        self.s.headers.update({"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
        if self.token:
            self.s.headers["Authorization"] = f"Bearer {self.token}"

    def _cache_path(self, url: str, params: dict | None, accept: str | None) -> Path:
        h = hashlib.sha256(json.dumps([url, params, accept], sort_keys=True).encode()).hexdigest()[:24]
        return self.cache_dir / f"{h}.json"

    def get(self, path: str, params: dict | None = None, accept: str | None = None):
        """GET with disk cache. Returns parsed JSON, or {'_status': code} for 404/451/409 etc."""
        url = path if path.startswith("http") else C.GITHUB_API + path
        cp = self._cache_path(url, params, accept)
        if cp.exists():
            return json.loads(cp.read_text())
        if self.offline:
            raise FileNotFoundError(f"offline and not cached: {url} {params}")
        headers = {"Accept": accept} if accept else {}
        for attempt in range(6):
            r = self.s.get(url, params=params, headers=headers, timeout=30)
            self._respect_rate_limit(r)
            if r.status_code == 200:
                data = r.json()
                cp.write_text(json.dumps(data))
                return data
            if r.status_code == 202:  # stats endpoints still computing
                time.sleep(2 + attempt * 2)
                continue
            if r.status_code in (404, 409, 451):
                data = {"_status": r.status_code}
                cp.write_text(json.dumps(data))
                return data
            if r.status_code in (403, 429) or r.status_code >= 500:
                time.sleep(min(60, 2 ** attempt))
                continue
            r.raise_for_status()
        raise RuntimeError(f"GitHub GET failed: {url}")

    def paginate(self, path: str, params: dict | None = None, accept: str | None = None,
                 max_pages: int = 50, per_page: int = 100) -> list:
        out: list = []
        for page in range(1, max_pages + 1):
            data = self.get(path, {**(params or {}), "per_page": per_page, "page": page}, accept)
            if isinstance(data, dict) and "_status" in data:
                break
            out += data
            if len(data) < per_page:
                break
        return out

    def _respect_rate_limit(self, r: requests.Response) -> None:
        remaining = int(r.headers.get("X-RateLimit-Remaining", "1000"))
        if remaining < 5:
            reset = int(r.headers.get("X-RateLimit-Reset", "0"))
            time.sleep(max(0, reset - time.time()) + 2)

    def rate_limit(self) -> dict:
        return self.s.get(C.GITHUB_API + "/rate_limit", timeout=30).json()

    # Convenience wrappers ------------------------------------------------------
    def repo(self, owner: str, repo: str):
        return self.get(f"/repos/{owner}/{repo}")

    def commits(self, owner: str, repo: str, since_iso: str):
        return self.paginate(f"/repos/{owner}/{repo}/commits", {"since": since_iso}, max_pages=20)

    def contributors(self, owner: str, repo: str):
        return self.paginate(f"/repos/{owner}/{repo}/contributors", {"anon": "false"}, max_pages=5)

    def stargazers(self, owner: str, repo: str, max_pages: int = 30):
        return self.paginate(f"/repos/{owner}/{repo}/stargazers", accept=STAR_ACCEPT, max_pages=max_pages)

    def readme(self, owner: str, repo: str):
        return self.get(f"/repos/{owner}/{repo}/readme", accept="application/vnd.github.raw+json")
