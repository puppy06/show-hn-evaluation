"""Command-line entry point: python -m showhn.cli <step>."""
from __future__ import annotations

import argparse
import json

from . import config as C
from .dedupe import dedupe_by_repo
from .hn import extract_github_posts, fetch_window


def cmd_fetch_hn(_: argparse.Namespace) -> None:
    C.RAW.mkdir(parents=True, exist_ok=True)
    data = fetch_window()
    (C.RAW / "hn_posts.json").write_text(json.dumps(data, indent=1))
    linked, excluded = extract_github_posts(data["posts"])
    repos = dedupe_by_repo(linked)
    (C.DATA / "window_repos.json").write_text(json.dumps(repos, indent=1))
    (C.DATA / "excluded_github_like.json").write_text(json.dumps(excluded, indent=1))
    mismatched = [p for p in linked if not p["title_is_show_hn"]]
    print(f"show_hn posts: {len(data['posts'])} | github-linked posts: {len(linked)} | "
          f"unique repos: {len(repos)} | excluded github-like: {len(excluded)} | "
          f"title mismatches: {len(mismatched)}")


def _todo(name: str):
    def run(_: argparse.Namespace) -> None:
        raise SystemExit(f"`{name}` not implemented yet — see NEXT_STEPS.md")
    return run


def main() -> None:
    ap = argparse.ArgumentParser(prog="showhn")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch-hn").set_defaults(fn=cmd_fetch_hn)
    for name in ("fetch-github", "signals", "score", "judge", "report", "all"):
        sub.add_parser(name).set_defaults(fn=_todo(name))
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
