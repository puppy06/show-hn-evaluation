"""Command-line entry point: python -m showhn.cli <step>."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import anthropic
import pandas as pd

from . import config as C
from . import env
from .collect import collect_repo, fetch_metadata
from .dedupe import dedupe_by_repo
from .dossier import build_dossier
from .github_api import GitHubClient
from .hn import (
    crosscheck_firebase,
    crosscheck_sample,
    extract_github_posts,
    fetch_window,
)
from .http_cache import CachedJSON, now_iso, read_json, write_json
from .judge import judge_repo
from .memo import check, render, word_count
from .rank import rank
from .report import write_outputs
from .score import score, sensitivity, sensitivity_markdown
from .screen import initial_screen, merge_by_repo_id
from .signals import compute_repo_signals
from .stars import parse_ts
from .tables import read_table, write_table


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


def snapshot_ts(offline: bool) -> str:
    """One timestamp for all GitHub data, written on the first fetch and reused afterwards."""
    path = C.RAW / "snapshot.json"
    if not path.exists():
        if offline:
            raise SystemExit("offline: data/raw/snapshot.json is missing")
        write_json(path, {"snapshot_ts": now_iso()})
    return read_json(path)["snapshot_ts"]


def cmd_fetch_github(args: argparse.Namespace) -> None:
    if not args.offline:
        env.startup_check(github=True)
    snap = snapshot_ts(args.offline)
    gh = GitHubClient(offline=args.offline)
    hn = CachedJSON(C.RAW / "hn", offline=args.offline)
    entries = read_json(C.DATA / "window_repos.json")
    with ThreadPoolExecutor(C.FETCH_WORKERS) as pool:
        metas = list(pool.map(lambda e: fetch_metadata(gh, e), entries))
    merged = merge_by_repo_id(entries, metas)
    kept, dropped = initial_screen(merged)
    print(f"snapshot {snap} | repos by name: {len(entries)} -> by id: {len(merged)} | "
          f"assessed: {len(kept)} | screened out: {len(dropped)}", flush=True)
    with ThreadPoolExecutor(C.FETCH_WORKERS) as pool:
        bundles = list(pool.map(lambda e: collect_repo(gh, hn, e), kept))
    failures = []
    for b in bundles:
        bad = {k: v["_status"] for k, v in b.items() if isinstance(v, dict) and "_status" in v}
        if bad:
            failures.append({"repo": b["entry"]["full_name"], "http_status": bad})
    write_json(C.DATA / "repos.json", kept)
    write_json(C.DATA / "screened_out.json", dropped)
    write_json(C.DATA / "fetch_failures.json", failures)
    funnel = read_json(C.DATA / "funnel.json")
    funnel.update({
        "unique_repos_by_id": len(merged),
        "assessed_repos": len(kept),
        "screened_out_repos": len(dropped),
        "unavailable_repos": sum(e["status"] != "ok" for e in kept),
    })
    write_json(C.DATA / "funnel.json", funnel)
    print(f"unavailable: {funnel['unavailable_repos']} | repos with a failed endpoint: {len(failures)}")


def cmd_signals(args: argparse.Namespace) -> None:
    snap = parse_ts(snapshot_ts(offline=True))
    gh = GitHubClient(offline=True)
    hn = CachedJSON(C.RAW / "hn", offline=True)
    entries = read_json(C.DATA / "repos.json")
    rows = [compute_repo_signals(collect_repo(gh, hn, e), snap) for e in entries]
    write_table(pd.DataFrame(rows), C.DATA / "signals.csv")
    complete = sum(bool(r.get("star_timeline_complete")) for r in rows)
    print(f"signals for {len(rows)} repos | complete star timeline: {complete}")


def cmd_score(_: argparse.Namespace) -> None:
    signals = read_table(C.DATA / "signals.csv")
    scored = score(signals)
    write_table(scored, C.DATA / "scored.csv")
    table = sensitivity(signals)
    C.OUT.mkdir(exist_ok=True)
    n = int((signals["status"] != "unavailable").sum())
    (C.OUT / "sensitivity.md").write_text(sensitivity_markdown(table, n), encoding="utf-8", newline="\n")
    flags = Counter(f for fs in scored["inflation_flags"] for f in fs)
    print(f"scored {len(scored)} repos | confidence: {dict(Counter(scored['confidence']))}")
    print(f"flags: {dict(flags.most_common())}")
    print(f"sensitivity: min spearman {table['spearman'].min():.3f}, "
          f"min top-10 overlap {table['top10_overlap'].min()}/10")


def build_dossiers() -> list[dict]:
    gh = GitHubClient(offline=True)
    hn = CachedJSON(C.RAW / "hn", offline=True)
    entries = {e["hn_id"]: e for e in read_json(C.DATA / "repos.json")}
    scored = read_table(C.DATA / "scored.csv")
    rows = scored.to_dict("records")  # already sorted by momentum_score
    snap = parse_ts(snapshot_ts(offline=True))
    out = []
    for position, row in enumerate(rows):
        if row["status"] != "ok":
            continue
        percentile = round(100 * (len(rows) - 1 - position) / (len(rows) - 1))
        out.append(build_dossier(row, collect_repo(gh, hn, entries[row["hn_id"]]), percentile, snap))
    return out


def cmd_judge(args: argparse.Namespace) -> None:
    client, model = None, None
    if args.offline:
        model = read_json(C.DATA / "llm_meta.json")["model"]  # the model the cache was built with
    else:
        env.startup_check(anthropic=True)
        client = anthropic.Anthropic(max_retries=8, timeout=120)
        model = env.model_name()
    dossiers = build_dossiers()
    if args.limit:
        dossiers = dossiers[: args.limit]
    with ThreadPoolExecutor(C.LLM_WORKERS) as pool:
        records = list(pool.map(lambda d: judge_repo(d, client, model, offline=args.offline), dossiers))
    judgments = {
        r["repo"]: {**r["result"], "number_check": r["number_check"], "model": r["model"]}
        for r in records if r["result"]
    }
    write_json(C.DATA / "judgments.json", dict(sorted(judgments.items())))
    write_json(C.DATA / "llm_meta.json", {"model": model})
    failed = [r["repo"] for r in records if not r["result"]]
    usage = [a["usage"] for r in records for a in r["attempts"]]
    print(f"judged {len(judgments)} of {len(records)} | no verdict from model: {failed}")
    print(f"verdicts: {dict(Counter(j['verdict'] for j in judgments.values()))}")
    print(f"number check: {dict(Counter(r['number_check'] for r in records))}")
    print(f"calls recorded in cache: {len(usage)} | input tokens: {sum(u['input_tokens'] for u in usage)} | "
          f"output tokens: {sum(u['output_tokens'] for u in usage)}")


def cmd_report(_: argparse.Namespace) -> None:
    signals = read_table(C.DATA / "signals.csv")
    scored = read_table(C.DATA / "scored.csv")
    ranked = rank(scored, read_json(C.DATA / "judgments.json"))
    write_outputs(ranked, read_json(C.DATA / "funnel.json"), snapshot_ts(offline=True),
                  read_json(C.DATA / "llm_meta.json")["model"])
    memo = render(signals, scored)
    (C.OUT / "memo.md").write_text(memo, encoding="utf-8", newline="\n")
    problems = check(memo, signals, scored)
    if problems:
        raise SystemExit("memo check failed: " + "; ".join(problems))
    print(f"ranked {len(ranked)} repos | verdicts: {dict(Counter(ranked['verdict']))}")
    print(f"memo ok ({word_count(memo)} words)")


def cmd_all(args: argparse.Namespace) -> None:
    """Run every step. Cached responses are reused, so a rerun only fetches what is missing."""
    if not args.offline:
        env.startup_check(github=True, anthropic=True)
    args.limit = None
    for step in (cmd_fetch_hn, cmd_fetch_github, cmd_signals, cmd_score, cmd_judge, cmd_report):
        print(f"== {step.__name__.removeprefix('cmd_').replace('_', '-')}", flush=True)
        step(args)


def main() -> None:
    ap = argparse.ArgumentParser(prog="showhn")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--offline", action="store_true", help="use only cached responses under data/")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch-hn", parents=[common]).set_defaults(fn=cmd_fetch_hn)
    sub.add_parser("fetch-github", parents=[common]).set_defaults(fn=cmd_fetch_github)
    sub.add_parser("signals", parents=[common]).set_defaults(fn=cmd_signals)
    sub.add_parser("score", parents=[common]).set_defaults(fn=cmd_score)
    judge = sub.add_parser("judge", parents=[common])
    judge.add_argument("--limit", type=int, help="judge only the first N repos (for testing)")
    judge.set_defaults(fn=cmd_judge)
    sub.add_parser("report", parents=[common]).set_defaults(fn=cmd_report)
    sub.add_parser("all", parents=[common]).set_defaults(fn=cmd_all)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
