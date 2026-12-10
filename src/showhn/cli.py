"""Command-line entry point: python -m showhn.cli <step>."""
from __future__ import annotations

import argparse
from collections import Counter

from . import config as C
from .dedupe import dedupe_by_repo
from .hn import (
    crosscheck_firebase,
    crosscheck_sample,
    extract_github_posts,
    fetch_window,
)
from .http_cache import CachedJSON, write_json


def cmd_fetch_hn(args: argparse.Namespace) -> None:
    client = CachedJSON(C.RAW / "hn", offline=args.offline)
    data = fetch_window(client)
    write_json(C.RAW / "hn_posts.json", data)
    posts = data["posts"]
    linked, excluded = extract_github_posts(posts)
    repos = dedupe_by_repo(linked)
    checks = crosscheck_firebase(client, crosscheck_sample(linked))
    funnel = {
        "queried_at": data["queried_at"],
        "n_slices": len(data["slices"]),
        "max_slice_hits": max(s["nbHits"] for s in data["slices"]),
        "show_hn_posts": len(posts),
        "posts_with_null_url": sum(not p.get("url") for p in posts),
        "titles_not_starting_show_hn": [
            {"hn_id": int(p["objectID"]), "title": p.get("title")}
            for p in posts if not (p.get("title") or "").lower().startswith("show hn")
        ],
        "github_linked_posts": len(linked),
        "linked_via_url": sum(p["link_source"] == "url" for p in linked),
        "linked_via_story_text": sum(p["link_source"] == "story_text" for p in linked),
        "unique_repos_by_name": len(repos),
        "excluded_links": len(excluded),
        "excluded_by_reason": dict(Counter(e["reason"] for e in excluded).most_common()),
        "firebase_checked": len(checks),
        "firebase_with_problems": sum(bool(c["problems"]) for c in checks),
    }
    write_json(C.DATA / "window_repos.json", repos)
    write_json(C.DATA / "excluded_github_like.json", excluded)
    write_json(C.DATA / "hn_crosscheck.json", checks)
    write_json(C.DATA / "funnel.json", funnel)
    print(f"slices: {funnel['n_slices']} (largest {funnel['max_slice_hits']} hits) | "
          f"show_hn posts: {len(posts)} (null url: {funnel['posts_with_null_url']}, "
          f"title mismatches: {len(funnel['titles_not_starting_show_hn'])})")
    print(f"github-linked posts: {len(linked)} ({funnel['linked_via_story_text']} via story_text) | "
          f"unique repos: {len(repos)} | excluded links: {len(excluded)}")
    print(f"firebase cross-check: {funnel['firebase_with_problems']} of {len(checks)} with problems")


def _todo(name: str):
    def run(_: argparse.Namespace) -> None:
        raise SystemExit(f"`{name}` not implemented yet")
    return run


def main() -> None:
    ap = argparse.ArgumentParser(prog="showhn")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--offline", action="store_true", help="use only cached responses under data/")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch-hn", parents=[common]).set_defaults(fn=cmd_fetch_hn)
    for name in ("fetch-github", "signals", "score", "judge", "report", "all"):
        sub.add_parser(name, parents=[common]).set_defaults(fn=_todo(name))
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
