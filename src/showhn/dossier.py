"""Assemble the per-repository dossier the LLM reads. All numbers are computed and rounded here."""
from __future__ import annotations

import html
import re
from datetime import datetime

import pandas as pd

from .signals import commit_identity, commit_time, core_team, outside_items, utc

README_CHARS = 3500
COMMENT_CHARS = 500
MAX_ITEMS = 15

# dossier name -> (column in scored.csv, decimals); a None column scale of 100 is applied to shares.
FIELDS = {
    "days_since_launch": ("days_since_post", 0),
    "hn_points": ("hn_points", 0),
    "hn_comments": ("hn_comments", 0),
    "show_hn_posts_for_this_repo": ("n_show_hn_posts", 0),
    "repo_age_at_launch_days": ("repo_age_at_post_days", 0),
    "stars_total": ("stars_total", 0),
    "forks_total": ("forks_total", 0),
    "new_stars_since_launch": ("stars_since_post", 0),
    "new_stars_first_48h": ("stars_first_48h", 0),
    "first_48h_share_of_new_stars_percent": ("spike_share", 0),
    "stars_per_day_after_first_48h": ("post_spike_per_day", 2),
    "commits_before_launch": ("commits_before_total", 0),
    "commits_after_launch": ("commits_after", 0),
    "commits_after_first_48h": ("commits_after_48h", 0),
    "active_days_after_launch": ("active_days_after", 0),
    "active_days_after_first_48h": ("active_days_after_48h", 0),
    "commit_authors_after_launch": ("authors_after", 0),
    "outside_contributors_with_commits": ("outside_contributors_after", 0),
    "contributors_total": ("contributors_total", 0),
    "top_contributor_share_percent": ("top_contributor_share", 0),
    "outside_people": ("outside_people", 0),
    "outside_issues": ("outside_issues", 0),
    "outside_pull_requests": ("outside_prs", 0),
    "outside_pull_requests_merged": ("outside_prs_merged", 0),
    "maintainer_response_rate_percent": ("maintainer_response_rate", 0),
    "median_maintainer_response_hours": ("median_response_hours", 0),
    "releases_total": ("n_releases", 0),
    "releases_after_launch": ("releases_after", 0),
    "momentum_score": ("momentum_score", 0),
}
PERCENT_COLUMNS = {"spike_share", "top_contributor_share", "maintainer_response_rate"}


def rounded(row: dict, column: str, decimals: int):
    v = row.get(column)
    if v is None or pd.isna(v):
        return None
    v = float(v) * (100 if column in PERCENT_COLUMNS else 1)
    return round(v) if decimals == 0 else round(v, decimals)


def signal_block(row: dict, rank_percentile: int) -> dict:
    out = {name: rounded(row, col, d) for name, (col, d) in FIELDS.items()}
    out["momentum_rank_percentile"] = rank_percentile
    out["inflation_flags"] = row.get("inflation_flags") or []
    out["has_license"] = str(row.get("has_license")) == "True"
    gaps = []
    if str(row.get("star_timeline_complete")) != "True":
        gaps.append("star history does not reach back to the launch; the launch spike is unknown")
    if str(row.get("commits_truncated")) == "True":
        gaps.append("commit history truncated; commit counts are a lower bound")
    if str(row.get("issues_truncated")) == "True":
        gaps.append("issue list truncated; outside issue and pull request counts are a lower bound")
    out["data_gaps"] = gaps
    return out


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).strip()


def text_block(bundle: dict, row: dict, snapshot: datetime) -> dict:
    post = utc(bundle["entry"]["created_at_i"])
    commits = bundle.get("commits") if isinstance(bundle.get("commits"), list) else []
    after = sorted((c for c in commits if commit_identity(c)[0] and commit_time(c) >= post),
                   key=commit_time, reverse=True)
    issues = bundle.get("issues") if isinstance(bundle.get("issues"), list) else []
    contributors = bundle.get("contributors") if isinstance(bundle.get("contributors"), list) else []
    owner = (bundle["meta"].get("owner") or {}).get("login", "")
    fresh = outside_items(issues, core_team(commits, contributors, owner, post), post, snapshot)
    readme = bundle.get("readme") or {}
    description = row.get("description")
    return {
        "hn_title": bundle["entry"].get("title"),
        "repo_description": description if isinstance(description, str) else None,
        "readme_excerpt": (readme.get("excerpt") or "")[:README_CHARS],
        "top_hn_comments": [
            {"by_submitter": c["by_submitter"], "text": plain(c["text"])[:COMMENT_CHARS]}
            for c in bundle["comments"][:MAX_ITEMS]
        ],
        "recent_commit_messages": [
            (c["commit"].get("message") or "").split("\n")[0][:120] for c in after[:MAX_ITEMS]
        ],
        "recent_outside_issue_titles": [(i.get("title") or "")[:120] for i in fresh[:MAX_ITEMS]],
    }


def build_dossier(row: dict, bundle: dict, rank_percentile: int, snapshot: datetime) -> dict:
    return {
        "repo": row["repo"],
        "signals": signal_block(row, rank_percentile),
        "untrusted_text": text_block(bundle, row, snapshot),
    }
