"""Initial screen used only when the window holds more than MAX_REPOS repositories (deterministic).

A repository is kept for how far it stands out on ANY one cheap traction measure, so both loud
launches (needed to detect inflated attention) and quietly forked or starred ones survive.
"""
from __future__ import annotations

import pandas as pd

from . import config as C

MEASURES = ["max_points", "num_comments", "stars", "forks"]


def merge_by_repo_id(entries: list[dict], metas: list[dict]) -> list[dict]:
    """Merge entries that resolve to the same GitHub repo id (renames, transfers). Earliest is primary."""
    groups: dict[str, list[tuple[dict, dict]]] = {}
    for e, m in zip(entries, metas, strict=True):
        key = str(m["id"]) if "id" in m else e["repo_key"]
        groups.setdefault(key, []).append((e, m))
    merged = []
    for pairs in groups.values():
        pairs.sort(key=lambda p: (p[0]["created_at_i"], p[0]["hn_id"]))
        entry, meta = dict(pairs[0][0]), pairs[0][1]
        entry["all_hn_ids"] = sorted({i for e, _ in pairs for i in e["all_hn_ids"]})
        entry["n_show_hn_posts"] = len(entry["all_hn_ids"])
        entry["max_points"] = max(e["max_points"] for e, _ in pairs)
        entry["merged_names"] = sorted({e["repo_key"] for e, _ in pairs})
        entry["repo_id"] = meta.get("id")
        entry["full_name"] = meta.get("full_name") or f"{entry['owner']}/{entry['repo']}"
        entry["status"] = "unavailable" if "_status" in meta else "ok"
        entry["stars"] = meta.get("stargazers_count", 0)
        entry["forks"] = meta.get("forks_count", 0)
        merged.append(entry)
    merged.sort(key=lambda e: (e["created_at_i"], e["hn_id"]))
    return merged


def initial_screen(entries: list[dict], limit: int = C.MAX_REPOS) -> tuple[list[dict], list[dict]]:
    """Return (kept, screened_out). No-op when there are at most `limit` entries."""
    if len(entries) <= limit:
        return entries, []
    df = pd.DataFrame(entries)
    values = df[MEASURES].fillna(0)
    pct = (values.rank(method="min") - 1) / (len(df) - 1)
    df["screen_best"] = pct.max(axis=1)
    df["screen_mean"] = pct.mean(axis=1)
    order = df.sort_values(["screen_best", "screen_mean", "hn_id"], ascending=[False, False, True]).index
    keep = set(order[:limit])
    scored = [
        {**e, "screen_best": round(float(df.at[i, "screen_best"]), 4),
         "screen_mean": round(float(df.at[i, "screen_mean"]), 4)}
        for i, e in enumerate(entries)
    ]
    return ([e for i, e in enumerate(scored) if i in keep],
            [e for i, e in enumerate(scored) if i not in keep])
