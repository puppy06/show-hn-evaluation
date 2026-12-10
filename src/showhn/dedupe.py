"""De-duplicate GitHub-linked posts by repository."""
from __future__ import annotations

from collections import defaultdict

from .repo_urls import repo_key


def dedupe_by_repo(linked: list[dict]) -> list[dict]:
    """Group posts by case-insensitive owner/repo. Primary = earliest post; keep all post ids.

    Phase 2 must additionally merge groups whose GitHub numeric repo id matches (renames/transfers).
    """
    groups: dict[str, list[dict]] = defaultdict(list)
    for p in linked:
        groups[repo_key(p["owner"], p["repo"])].append(p)
    out = []
    for key, posts in groups.items():
        posts.sort(key=lambda p: p["created_at_i"])
        primary = dict(posts[0])
        primary["repo_key"] = key
        primary["all_hn_ids"] = [p["hn_id"] for p in posts]
        primary["n_show_hn_posts"] = len(posts)
        primary["max_points"] = max((p.get("points") or 0) for p in posts)
        out.append(primary)
    out.sort(key=lambda p: p["created_at_i"])
    return out
