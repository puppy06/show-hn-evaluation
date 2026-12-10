"""Deterministic signal computation. Pure functions of cached raw data (no network, no LLM).

Phase 3 builds `compute_repo_signals` on top of these helpers.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import config as C


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def is_bot(login: str | None) -> bool:
    if not login:
        return True
    l = login.lower()
    return l.endswith(C.BOT_SUFFIXES) or l in C.BOT_LOGINS


def star_buckets(starred_at: list[str], post_ts: datetime) -> dict:
    """Bucket star timestamps relative to the HN post time T.

    Returns counts: pre (before T), d0_2 (first 48h), d3_14 (days 3-14), later, total_since_T,
    spike_share = d0_2 / total_since_T (None if no stars since T), post_spike_per_day.
    """
    pre = d0_2 = d3_14 = later = 0
    for s in starred_at:
        dt = (parse_ts(s) - post_ts) / timedelta(days=1)
        if dt < 0:
            pre += 1
        elif dt < 2:
            d0_2 += 1
        elif dt < 14:
            d3_14 += 1
        else:
            later += 1
    total_since = d0_2 + d3_14 + later
    return {
        "stars_pre": pre,
        "stars_d0_2": d0_2,
        "stars_d3_14": d3_14,
        "stars_later": later,
        "stars_since_post": total_since,
        "spike_share": (d0_2 / total_since) if total_since else None,
        "post_spike_per_day": (d3_14 + later) / 12 if total_since else 0.0,  # nominal; Phase 3 should use actual days elapsed
    }


def split_commits(commits: list[dict], post_ts: datetime) -> dict:
    """Commit counts / distinct non-bot authors before and after T (expects GitHub commit objects)."""
    before = after = 0
    authors_after: set[str] = set()
    days_after: set[str] = set()
    for c in commits:
        ts = parse_ts(c["commit"]["author"]["date"])
        login = (c.get("author") or {}).get("login")
        if is_bot(login):
            continue
        if ts < post_ts:
            before += 1
        else:
            after += 1
            authors_after.add(login)
            days_after.add(ts.date().isoformat())
    return {
        "commits_before": before,
        "commits_after": after,
        "authors_after": len(authors_after),
        "active_days_after": len(days_after),
    }


def repo_age_at_post_days(created_at: str, post_ts: datetime) -> float:
    return (post_ts - parse_ts(created_at)) / timedelta(days=1)


def utc(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)
