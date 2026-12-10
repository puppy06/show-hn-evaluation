"""Write outputs/ranked_assessment.{md,csv} and run_manifest.json (deterministic)."""
from __future__ import annotations

import platform
import subprocess
from collections import Counter
from importlib.metadata import version

import pandas as pd

from . import config as C
from .http_cache import write_json
from .tables import write_table

HN_ITEM = "https://news.ycombinator.com/item?id={}"


def cell(text: str) -> str:
    """Make free text safe inside a Markdown table cell."""
    return " ".join(str(text).split()).replace("|", "\\|").replace("<", "&lt;")


def _int(row: dict, key: str) -> str:
    v = row.get(key)
    return "?" if v is None or pd.isna(v) else str(round(float(v)))


def key_signals(row: dict) -> str:
    if row["status"] != "ok":
        return f"HN {_int(row, 'hn_points')} pts; repo unavailable"
    parts = [f"HN {_int(row, 'hn_points')} pts"]
    if not pd.isna(row.get("stars_since_post")):
        stars = f"+{_int(row, 'stars_since_post')} stars"
        if not pd.isna(row.get("spike_share")):
            stars += f" ({round(100 * row['spike_share'])}% in 48h)"
        parts.append(stars)
    elif not pd.isna(row.get("post_spike_per_day")):
        parts.append(f"{row['post_spike_per_day']:.1f} stars/day recently")
    parts.append(f"{_int(row, 'commits_after_48h')} commits after 48h")
    parts.append(f"{_int(row, 'outside_people')} outsiders")
    if row["inflation_flags"]:
        parts.append("flags: " + ", ".join(row["inflation_flags"]))
    return "; ".join(parts)


def markdown(ranked: pd.DataFrame, funnel: dict, snapshot: str) -> str:
    counts = Counter(ranked["verdict"])
    summary = ", ".join(f"{counts[v]} {v}" for v in ("genuine", "mixed", "inflated", "unverifiable") if counts[v])
    lines = [
        "# Show HN momentum: ranked assessment",
        "",
        (f"Show HN posts of 23-29 November 2026 (UTC) that link to a GitHub repository. "
         f"GitHub snapshot: `{snapshot}`."),
        "",
        (f"{funnel['show_hn_posts']} Show HN posts, {funnel['github_linked_posts']} linking to GitHub, "
         f"{funnel['unique_repos_by_id']} unique repositories, {funnel['assessed_repos']} assessed "
         f"({funnel['screened_out_repos']} cut by the initial screen, listed in `data/screened_out.json`)."),
        "",
        f"Verdicts: {summary}.",
        "",
        "How to read the table:",
        "",
        ("- **Rank** uses the momentum score (follow-through only) adjusted by at most "
        f"{C.MAX_ADJUSTMENT} points for the model's verdict."),
        "- **Outsiders** are people outside the core team who opened an issue or pull request after the post.",
        "- **Confidence** reflects how much there was to judge from. About two weeks of history is short.",
        "- Star figures are missing where GitHub's event history no longer reaches the post.",
        "- Descriptions and rationales are model-written; every number is computed by code.",
        "",
        "| # | Repository | What it is | Key signals | Verdict | Rationale | Confidence |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in ranked.to_dict("records"):
        links = f"[{cell(r['repo'])}](https://github.com/{r['repo']}) ([HN]({HN_ITEM.format(r['hn_id'])}))"
        lines.append(
            f"| {r['rank']} | {links} | {cell(r['what_it_is'])} | {cell(key_signals(r))} | "
            f"**{r['verdict']}** | {cell(r['rationale'])} | {r['confidence']} |"
        )
    return "\n".join(lines) + "\n"


def git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=C.ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def manifest(ranked: pd.DataFrame, funnel: dict, snapshot: str, model: str) -> dict:
    return {
        "window_start": C.WINDOW_START.isoformat(),
        "window_end_exclusive": C.WINDOW_END_EXCLUSIVE.isoformat(),
        "github_snapshot_ts": snapshot,
        "hn_query_ts": funnel["queried_at"],
        "llm_model": model,
        "python": platform.python_version(),
        "packages": {p: version(p) for p in ("requests", "pandas", "anthropic", "jsonschema")},
        "code_git_sha": git_sha(),
        "counts": {k: v for k, v in funnel.items() if isinstance(v, int)},
        "verdicts": dict(sorted(Counter(ranked["verdict"]).items())),
    }


def write_outputs(ranked: pd.DataFrame, funnel: dict, snapshot: str, model: str) -> None:
    C.OUT.mkdir(exist_ok=True)
    lead = ["rank", "repo", "final_score", "momentum_score", "llm_adjustment", "verdict", "confidence",
            "what_it_is", "rationale"]
    write_table(ranked[lead + [c for c in ranked.columns if c not in lead]], C.OUT / "ranked_assessment.csv")
    (C.OUT / "ranked_assessment.md").write_text(markdown(ranked, funnel, snapshot),
                                                encoding="utf-8", newline="\n")
    write_json(C.OUT / "run_manifest.json", manifest(ranked, funnel, snapshot, model), indent=2)
