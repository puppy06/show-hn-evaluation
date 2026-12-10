"""Deterministic momentum score + inflation flags. SKELETON — completed in Phase 4 (see NEXT_STEPS.md)."""
from __future__ import annotations

import pandas as pd

from . import config as C


def pct_rank(s: pd.Series) -> pd.Series:
    """Cohort-relative percentile rank in [0,1]; NaN -> 0 (missing evidence is not credit)."""
    return s.rank(pct=True, na_option="bottom").fillna(0.0)


def inflation_flags(row: pd.Series) -> list[str]:
    flags = []
    if row.get("spike_share") is not None and row.get("spike_share", 0) > 0.8 and row.get("commits_after", 0) <= 1:
        flags.append("spike_then_silence")
    if row.get("commits_before", 0) <= 1 and row.get("repo_age_at_post_days", 999) < 1:
        flags.append("single_commit_dump")
    if row.get("repo_age_at_post_days", 0) > 730 and row.get("commits_after", 0) == 0:
        flags.append("old_repo_no_new_activity")
    if row.get("is_fork") or row.get("archived"):
        flags.append("fork_or_archived")
    return flags


def score(df: pd.DataFrame) -> pd.DataFrame:
    """TODO(Phase 4): finalize components, weights, sensitivity analysis and confidence."""
    df = df.copy()
    comp = {
        "sustained_activity": pct_rank(df["commits_after"]) * 0.5 + pct_rank(df["active_days_after"]) * 0.5,
        "contributor_breadth": pct_rank(df["authors_after"]),
        "outside_engagement": pct_rank(df.get("outside_issues_prs", pd.Series(0, index=df.index))),
        "star_retention": pct_rank(df["post_spike_per_day"]),
        "hygiene": pct_rank(df.get("hygiene_points", pd.Series(0, index=df.index))),
    }
    df["momentum_score"] = 100 * sum(C.WEIGHTS[k] * v for k, v in comp.items())
    df["inflation_flags"] = df.apply(inflation_flags, axis=1)
    return df.sort_values("momentum_score", ascending=False).reset_index(drop=True)
