"""Deterministic momentum score, inflation flags, confidence and weight sensitivity.

The score deliberately ignores HN points, HN comments and total stars: those measure attention, and
the question is what happened afterwards.
"""
from __future__ import annotations

import pandas as pd

from . import config as C


def pct_rank(s: pd.Series) -> pd.Series:
    """Share of the cohort strictly below each value, in [0,1]. The minimum (usually zero activity)
    scores 0, and missing values stay missing."""
    s = pd.to_numeric(s, errors="coerce")
    n = s.notna().sum()
    return (s.rank(method="min") - 1) / max(n - 1, 1)


def _mean_available(*parts: pd.Series) -> pd.Series:
    """Average of the sub-measures that exist for each repo; 0 when none exist."""
    return pd.concat(parts, axis=1).mean(axis=1, skipna=True).fillna(0.0)


def components(df: pd.DataFrame) -> pd.DataFrame:
    """Five cohort-relative components in [0,1]."""
    stars_since = pd.to_numeric(df["stars_since_post"], errors="coerce")
    retained = 1 - pd.to_numeric(df["spike_share"], errors="coerce")
    retained = retained.where(stars_since >= C.MIN_STARS_FOR_SPIKE_SHARE)
    return pd.DataFrame({
        "sustained_activity": _mean_available(pct_rank(df["commits_after_48h"]),
                                              pct_rank(df["active_days_after_48h"])),
        "contributor_breadth": _mean_available(pct_rank(df["authors_after"]),
                                               pct_rank(df["outside_contributors_after"])),
        "outside_engagement": _mean_available(pct_rank(df["outside_people"]),
                                              pct_rank(df["forks_per_day"])),
        "star_retention": _mean_available(pct_rank(df["post_spike_per_day"]), pct_rank(retained)),
        "hygiene": _mean_available(pct_rank(df["hygiene_points"])),
    }, index=df.index)


def weighted_score(comp: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    total = sum(weights.values())
    return 100 * sum(comp[k] * w for k, w in weights.items()) / total


def _num(row, key) -> float | None:
    v = row.get(key)
    return None if v is None or pd.isna(v) else float(v)


def _true(row, key) -> bool:
    v = row.get(key)
    return v is True or str(v) == "True"


def inflation_flags(row) -> list[str]:
    """Rule-based warnings. Missing data never triggers a flag."""
    if row.get("status") == "unavailable":
        return ["unavailable"]
    points = _num(row, "hn_points") or 0
    stars = _num(row, "stars_since_post")
    spike = _num(row, "spike_share")
    after, late = _num(row, "commits_after"), _num(row, "commits_after_48h")
    outsiders = _num(row, "outside_people")
    age = _num(row, "repo_age_at_post_days")
    attention = points >= C.ATTENTION_POINTS or (stars or 0) >= C.ATTENTION_STARS
    flags = []
    if spike is not None and (stars or 0) >= C.MIN_STARS_FOR_SPIKE_FLAG and spike > 0.8 and late == 0:
        flags.append("spike_then_silence")
    if attention and outsiders == 0 and late == 0:
        flags.append("attention_without_adoption")
    if _true(row, "single_commit_dump"):
        flags.append("single_commit_dump")
    if age is not None and age > 730 and after == 0:
        flags.append("old_repo_no_new_activity")
    if _true(row, "is_fork") or _true(row, "archived"):
        flags.append("fork_or_archived")
    if after == 0:
        flags.append("no_post_launch_commits")
    forks_ratio = _num(row, "stars_per_fork")
    if (stars or 0) >= C.ATTENTION_STARS and outsiders == 0 and (forks_ratio is None or forks_ratio > 40):
        flags.append("stars_without_forks_or_users")
    if age is not None and age > 365:
        flags.append("old_project_repost")
    if _true(row, "is_curated_list"):
        flags.append("curated_list")
    return flags


def is_hard_flagged(flags: list[str]) -> bool:
    return bool(set(flags) & C.HARD_FLAGS)


def confidence(row) -> str:
    """How much there is to judge from: data completeness, elapsed time and observable activity."""
    complete = _num(row, "data_completeness") or 0
    days = _num(row, "days_since_post") or 0
    commits = _num(row, "commits_after") or 0
    outsiders = _num(row, "outside_people") or 0
    stars = _num(row, "stars_since_post")
    rate = _num(row, "post_spike_per_day") or 0
    quiet = commits < 3 and outsiders == 0 and (stars or 0) < 5 and rate < 0.5
    if row.get("status") == "unavailable" or complete < 0.75 or quiet:
        return "low"
    busy = (commits >= 5) + (outsiders >= 2) + ((stars or 0) >= 20 or rate >= 1)
    if complete >= 0.99 and days >= 10 and busy >= 2:
        return "high"
    return "medium"


def score(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    comp = components(df)
    for name in comp:
        df[f"c_{name}"] = comp[name]
    df["momentum_score"] = weighted_score(comp, C.WEIGHTS)
    df.loc[df["status"] == "unavailable", "momentum_score"] = 0.0
    records = df.to_dict("records")
    df["inflation_flags"] = [inflation_flags(r) for r in records]
    df["hard_flag"] = [is_hard_flagged(f) for f in df["inflation_flags"]]
    df["confidence"] = [confidence(r) for r in records]
    return df.sort_values(["momentum_score", "hn_id"], ascending=[False, True]).reset_index(drop=True)


def sensitivity(df: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    """Re-rank with each weight at -50% and +50% (renormalised) and compare with the base ranking."""
    comp = components(df)
    ok = df["status"] != "unavailable"
    comp, ids = comp[ok], df.loc[ok, "repo"]
    base = weighted_score(comp, C.WEIGHTS)
    base_top = set(ids[base.sort_values(ascending=False, kind="stable").index[:top_n]])
    rows = []
    for name in C.WEIGHTS:
        for factor in (0.5, 1.5):
            alt = weighted_score(comp, {**C.WEIGHTS, name: C.WEIGHTS[name] * factor})
            top = set(ids[alt.sort_values(ascending=False, kind="stable").index[:top_n]])
            rows.append({
                "component": name,
                "weight_change": f"{factor - 1:+.0%}",
                "spearman": base.rank().corr(alt.rank()),
                "top10_overlap": len(base_top & top),
            })
    return pd.DataFrame(rows)


def sensitivity_markdown(table: pd.DataFrame, n_repos: int) -> str:
    lines = [
        "# Score weight sensitivity",
        "",
        (f"Each component weight is moved by -50% and +50% (others unchanged, then renormalised) and the "
        f"{n_repos} available repositories are re-ranked."),
        "",
        "| Component | Base weight | Change | Spearman vs base | Top-10 overlap |",
        "|---|---|---|---|---|",
    ]
    for r in table.to_dict("records"):
        lines.append(f"| {r['component']} | {C.WEIGHTS[r['component']]:.2f} | {r['weight_change']} | "
                     f"{r['spearman']:.3f} | {r['top10_overlap']}/10 |")
    lines += [
        "",
        (f"Lowest rank correlation: **{table['spearman'].min():.3f}**. "
        f"Smallest top-10 overlap: **{table['top10_overlap'].min()}/10**."),
        "",
        "This tests the weights only. It does not test the choice of signals or thresholds.",
        "",
    ]
    return "\n".join(lines)
