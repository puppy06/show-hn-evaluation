"""Enumerate Show HN posts in the window via the Algolia HN Search API (deterministic)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import requests

from . import config as C
from .repo_urls import find_repo_in_text, parse_github_repo


def _get(url: str, params: dict | None = None, retries: int = 5) -> dict:
    for i in range(retries):
        r = requests.get(url, params=params, timeout=30)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** i)
            continue
        r.raise_for_status()
    raise RuntimeError(f"GET {url} failed after {retries} retries")


def _fetch_slice(t0: int, t1: int) -> list[dict]:
    """All show_hn stories with t0 <= created_at_i < t1. Splits recursively if the 1000-hit cap is reached."""
    params = {
        "tags": "show_hn",
        "numericFilters": f"created_at_i>={t0},created_at_i<{t1}",
        "hitsPerPage": 1000,
        "page": 0,
    }
    first = _get(C.ALGOLIA_URL, params)
    if first["nbHits"] >= C.ALGOLIA_MAX_HITS and t1 - t0 > 1:
        mid = (t0 + t1) // 2
        return _fetch_slice(t0, mid) + _fetch_slice(mid, t1)
    hits = list(first["hits"])
    for page in range(1, first.get("nbPages", 1)):
        hits += _get(C.ALGOLIA_URL, {**params, "page": page})["hits"]
    return hits


def fetch_window(start: datetime = C.WINDOW_START, end: datetime = C.WINDOW_END_EXCLUSIVE) -> dict:
    """Return {'queried_at': iso, 'posts': [...]} of unique Show HN stories, sorted by time."""
    day = 6 * 3600
    t, posts = int(start.timestamp()), {}
    t_end = int(end.timestamp())
    while t < t_end:
        for h in _fetch_slice(t, min(t + day, t_end)):
            posts[h["objectID"]] = h
        t += day
    ordered = sorted(posts.values(), key=lambda h: h["created_at_i"])
    return {"queried_at": datetime.now(timezone.utc).isoformat(), "posts": ordered}


def extract_github_posts(posts: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split posts into (github_linked, excluded_github_like) with an auditable reason."""
    linked, excluded = [], []
    for h in posts:
        parsed = parse_github_repo(h.get("url"))
        source = "url"
        if not parsed:
            parsed = find_repo_in_text(h.get("story_text"))
            source = "story_text"
        if parsed:
            linked.append({
                "hn_id": int(h["objectID"]),
                "title": h.get("title"),
                "created_at_i": h["created_at_i"],
                "points": h.get("points"),
                "num_comments": h.get("num_comments"),
                "author": h.get("author"),
                "url": h.get("url"),
                "owner": parsed[0],
                "repo": parsed[1],
                "link_source": source,
                "title_is_show_hn": (h.get("title") or "").lower().startswith("show hn"),
            })
        elif "github" in (h.get("url") or "").lower():
            excluded.append({"hn_id": h["objectID"], "url": h.get("url"), "reason": "github-like but not a repo URL"})
    return linked, excluded


if __name__ == "__main__":
    data = fetch_window()
    print(json.dumps({"n": len(data["posts"])}))
