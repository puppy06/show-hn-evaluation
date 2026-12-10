"""Post-launch star and fork timeline from the repository events API.

GitHub no longer serves the stargazer list to anyone but a repository's own collaborators (HTTP 403),
so star times come from WatchEvent entries. The API keeps at most 300 events and about 30 days, so a
busy repository's history may not reach back to its Show HN post; `coverage_start` records how far it
does reach and nothing before that is estimated.
"""
from __future__ import annotations

from datetime import datetime, timedelta

MAX_PAGES = 3
# GitHub filters events out of pages, so a truncated feed can be well short of 300 and any page can be
# short of 100. A feed that does not reach back to the post is only trusted as whole when it is this small.
CAP_THRESHOLD = 90
RETENTION_DAYS = 30


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def fetch_events(gh, full_name: str) -> list | dict:
    """[{'type', 'created_at'}] newest first, or {'_status': code}."""
    out: list = []
    for page in range(1, MAX_PAGES + 1):
        data = gh.events_page(full_name, page)
        if isinstance(data, dict):
            return out if page > 1 else data
        if not data:
            break
        out += data
    return out


def timeline(events: list | dict, post: datetime, snapshot: datetime) -> dict:
    """{'coverage_start', 'complete', 'stars', 'forks'}; star/fork times up to the snapshot.

    complete=True means every event since the post is present.
    """
    if isinstance(events, dict):
        return {"coverage_start": None, "complete": False, "stars": [], "forks": []}
    times = [(e["type"], parse_ts(e["created_at"])) for e in events]
    oldest = min((t for _, t in times), default=None)
    if len(times) >= CAP_THRESHOLD and oldest > post:
        start = oldest
    else:
        start = min(post, snapshot - timedelta(days=RETENTION_DAYS))
    return {
        "coverage_start": start,
        "complete": start <= post,
        "stars": sorted(t for kind, t in times if kind == "WatchEvent" and t <= snapshot),
        "forks": sorted(t for kind, t in times if kind == "ForkEvent" and t <= snapshot),
    }
