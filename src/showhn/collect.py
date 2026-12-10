"""Gather every raw input for one repository. All network access goes through the cached clients,
so calling this again with offline clients rebuilds the same bundle from data/raw/.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import config as C
from .stars import fetch_events

MAINTAINER_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}


def iso_z(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def post_time(entry: dict) -> datetime:
    return datetime.fromtimestamp(entry["created_at_i"], tz=timezone.utc)


def fetch_metadata(gh, entry: dict) -> dict:
    return gh.get(f"/repos/{entry['owner']}/{entry['repo']}")


def top_comments(item: dict, op: str | None, n: int = 15) -> list[dict]:
    """Top-level comments with the most replies (the Algolia API exposes no comment scores)."""

    def size(c: dict) -> int:
        return 1 + sum(size(k) for k in c.get("children") or [])

    live = [c for c in item.get("children") or [] if c.get("text")]
    live.sort(key=lambda c: (-size(c), c.get("created_at_i") or 0, c.get("id") or 0))
    return [{"by_submitter": c.get("author") == op, "replies": size(c) - 1, "text": c["text"][:800]}
            for c in live[:n]]


def collect_repo(gh, hn_client, entry: dict) -> dict:
    t = post_time(entry)
    meta = fetch_metadata(gh, entry)
    item = hn_client.get(C.ALGOLIA_ITEM_URL.format(id=entry["hn_id"]))["data"]
    bundle = {"entry": entry, "meta": meta, "comments": top_comments(item, entry.get("author")),
              "hn_item_ok": "_status" not in item}
    if "_status" in meta:
        return bundle
    name = meta["full_name"]
    base = f"/repos/{name}"
    commits_since = iso_z(t - timedelta(days=C.PRE_LAUNCH_DAYS))
    bundle["commits"] = gh.paginate(f"{base}/commits", {"since": commits_since}, max_pages=C.MAX_COMMIT_PAGES)
    bundle["commits_before_total"] = gh.count(f"{base}/commits", {"until": iso_z(t)})
    bundle["contributors"] = gh.paginate(f"{base}/contributors", max_pages=3)
    bundle["events"] = fetch_events(gh, name)
    issues = gh.paginate(f"{base}/issues", {"state": "all", "since": iso_z(t)}, max_pages=5)
    bundle["issues"] = issues
    has_outside = isinstance(issues, list) and any(
        i.get("author_association") not in MAINTAINER_ASSOCIATIONS and i["created_at"] >= iso_z(t)
        for i in issues
    )
    bundle["issue_comments"] = (
        gh.paginate(f"{base}/issues/comments", {"since": iso_z(t)}, max_pages=5) if has_outside else []
    )
    bundle["releases"] = gh.paginate(f"{base}/releases", max_pages=1)
    bundle["tags"] = gh.paginate(f"{base}/tags", max_pages=1)
    bundle["readme"] = gh.readme(name)
    return bundle
