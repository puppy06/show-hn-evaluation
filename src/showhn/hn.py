"""Enumerate Show HN posts in the window via the Algolia HN Search API (deterministic)."""
from __future__ import annotations

from datetime import datetime

from . import config as C
from .http_cache import CachedJSON
from .repo_urls import (
    classify_github_url,
    github_links_in_text,
    is_github_like,
    parse_github_repo,
)

SLICE_SECONDS = 6 * 3600


def _fetch_slice(client: CachedJSON, t0: int, t1: int) -> list[dict]:
    """Leaf slices covering [t0, t1). Splits recursively while a query reaches the 1000-hit cap.

    Each leaf is {'t0', 't1', 'nbHits', 'fetched_at', 'hits'}.
    """
    params = {
        "tags": "show_hn",
        "numericFilters": f"created_at_i>={t0},created_at_i<{t1}",
        "hitsPerPage": C.ALGOLIA_MAX_HITS,
        "page": 0,
    }
    rec = client.get(C.ALGOLIA_URL, params)
    first = rec["data"]
    if first["nbHits"] >= C.ALGOLIA_MAX_HITS:
        if t1 - t0 <= 1:
            raise RuntimeError(f"cannot split slice at {t0}: still at the hit cap")
        mid = (t0 + t1) // 2
        return _fetch_slice(client, t0, mid) + _fetch_slice(client, mid, t1)
    hits = list(first["hits"])
    for page in range(1, first.get("nbPages", 1)):
        hits += client.get(C.ALGOLIA_URL, {**params, "page": page})["data"]["hits"]
    if len(hits) != first["nbHits"]:
        raise RuntimeError(f"slice [{t0}, {t1}) returned {len(hits)} hits but nbHits={first['nbHits']}")
    return [{"t0": t0, "t1": t1, "nbHits": first["nbHits"], "fetched_at": rec["fetched_at"], "hits": hits}]


def fetch_window(client: CachedJSON, start: datetime = C.WINDOW_START,
                 end: datetime = C.WINDOW_END_EXCLUSIVE) -> dict:
    """All unique Show HN stories in the window, sorted by time, plus the slice audit."""
    t, t_end = int(start.timestamp()), int(end.timestamp())
    leaves: list[dict] = []
    while t < t_end:
        leaves += _fetch_slice(client, t, min(t + SLICE_SECONDS, t_end))
        t += SLICE_SECONDS
    posts = {h["objectID"]: h for leaf in leaves for h in leaf["hits"]}
    total = sum(len(leaf["hits"]) for leaf in leaves)
    if len(posts) != total:
        raise RuntimeError(f"duplicate objectIDs across slices: {total} hits, {len(posts)} unique")
    ordered = sorted(posts.values(), key=lambda h: (h["created_at_i"], h["objectID"]))
    return {
        "queried_at_first": min(leaf["fetched_at"] for leaf in leaves),
        "queried_at": max(leaf["fetched_at"] for leaf in leaves),
        "slices": [{k: leaf[k] for k in ("t0", "t1", "nbHits")} for leaf in leaves],
        "posts": ordered,
    }


def title_is_show_hn(title: str | None) -> bool:
    return (title or "").lower().startswith("show hn")


def _linked_record(h: dict, owner: str, repo: str, source: str, other_repos: list[str]) -> dict:
    return {
        "hn_id": int(h["objectID"]),
        "title": h.get("title"),
        "created_at_i": h["created_at_i"],
        "points": h.get("points"),
        "num_comments": h.get("num_comments"),
        "author": h.get("author"),
        "url": h.get("url"),
        "owner": owner,
        "repo": repo,
        "link_source": source,
        "other_repo_links": other_repos,
        "title_is_show_hn": title_is_show_hn(h.get("title")),
    }


def extract_github_posts(posts: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split posts into (github_linked, excluded GitHub links with an auditable reason).

    Inclusion rule: the `url` field is a repo URL; or `url` is empty and `story_text` links a repo
    (first one wins). A text link on a post whose `url` points elsewhere does not qualify.
    """
    linked, excluded = [], []

    def exclude(h: dict, url: str, field: str, reason: str) -> None:
        excluded.append({"hn_id": int(h["objectID"]), "title": h.get("title"),
                         "field": field, "url": url, "reason": reason})

    for h in posts:
        url = h.get("url")
        if url:
            parsed = parse_github_repo(url)
            if parsed:
                linked.append(_linked_record(h, *parsed, "url", []))
                continue
            if is_github_like(url):
                exclude(h, url, "url", classify_github_url(url)[1])
            for link in github_links_in_text(h.get("story_text")):
                if parse_github_repo(link):
                    exclude(h, link, "story_text", "repo link in text, but the post's url points elsewhere")
            continue
        repos: list[tuple[str, str]] = []
        for link in github_links_in_text(h.get("story_text")):
            parsed, reason = classify_github_url(link)
            if parsed:
                if parsed not in repos:
                    repos.append(parsed)
            else:
                exclude(h, link, "story_text", reason)
        if repos:
            others = [f"{o}/{r}" for o, r in repos[1:]]
            linked.append(_linked_record(h, *repos[0], "story_text", others))
    return linked, excluded


def crosscheck_sample(linked: list[dict], n: int = 20) -> list[dict]:
    """Deterministic, evenly spaced sample of posts to verify against Firebase."""
    if len(linked) <= n:
        return linked
    return [linked[i * len(linked) // n] for i in range(n)]


def crosscheck_firebase(client: CachedJSON, algolia_posts: list[dict]) -> list[dict]:
    """Compare url, time and score with the official HN item API."""
    rows = []
    for p in algolia_posts:
        rec = client.get(C.HN_FIREBASE_ITEM.format(id=p["hn_id"]))
        item = rec["data"] or {}
        problems = []
        if not item or item.get("_status"):
            problems.append("missing in Firebase")
        else:
            if item.get("dead") or item.get("deleted"):
                problems.append("dead or deleted in Firebase")
            if (item.get("url") or None) != (p.get("url") or None):
                problems.append("url differs")
            if item.get("time") != p["created_at_i"]:
                problems.append("time differs")
        rows.append({
            "hn_id": p["hn_id"],
            "algolia_points": p.get("points"),
            "firebase_score": item.get("score"),
            "score_diff": (item["score"] - p["points"]) if item.get("score") is not None
            and p.get("points") is not None else None,
            "problems": problems,
        })
    return rows
