"""One-page memo: prose lives in templates/memo.md, every figure is filled in from signals.csv.

`check` proves the published memo contains no number that did not come from the data.
"""
from __future__ import annotations

import re

import pandas as pd

from . import config as C
from .rank import attention_gap

TEMPLATE = C.ROOT / "templates" / "memo.md"
# The prose is about these repositories; rendering fails if the data stops supporting that choice.
PICK = "hatchet-dev/brickie"
RUNNER_UP = "batanus/lip-dictation"
LOUD_COUNTEREXAMPLE = "gary23w/f-ck_data_brokers"
QUIET_COUNTEREXAMPLE = "danieldaeschle/rusty-teams"
# Numbers that may be typed into the template: the window dates and the 48-hour spike definition.
ALLOWED_LITERALS = {"23", "29", "2026", "48"}
WORD_RANGE = (350, 450)


def facts(signals: pd.DataFrame) -> dict[str, str]:
    by_repo = signals.set_index("repo")
    ok = signals[signals["status"] == "ok"]
    pick, second = by_repo.loc[PICK], by_repo.loc[RUNNER_UP]
    loud, quiet = by_repo.loc[LOUD_COUNTEREXAMPLE], by_repo.loc[QUIET_COUNTEREXAMPLE]
    if loud["hn_points"] != ok["hn_points"].max():
        raise ValueError(f"{LOUD_COUNTEREXAMPLE} is no longer the loudest launch; revise the memo")

    def n(value) -> str:
        return str(round(float(value)))

    return {
        "n_assessed": n(len(signals)),
        "pick_points": n(pick["hn_points"]),
        "pick_comments": n(pick["hn_comments"]),
        "median_points": n(ok["hn_points"].median()),
        "n_louder": n((ok["hn_points"] > pick["hn_points"]).sum()),
        "pick_stars": n(pick["stars_since_post"]),
        "pick_stars_48h": n(pick["stars_first_48h"]),
        "pick_spike_pct": n(100 * pick["spike_share"]),
        "pick_commits_before": n(pick["commits_before_total"]),
        "pick_releases": n(pick["n_releases"]),
        "pick_days": n(pick["days_since_post"]),
        "pick_commits_after": n(pick["commits_after"]),
        "median_commits": n(ok["commits_after"].median()),
        "pick_commits_48h": n(pick["commits_after_48h"]),
        "pick_outside": n(pick["outside_people"]),
        "pick_releases_after": n(pick["releases_after"]),
        "pick_rate": f"{pick['post_spike_per_day']:.1f}",
        "second_stars": n(second["stars_since_post"]),
        "second_outside": n(second["outside_people"]),
        "second_commits_48h": n(second["commits_after_48h"]),
        "loud_points": n(loud["hn_points"]),
        "loud_outside": n(loud["outside_people"]),
        "quiet_points": n(quiet["hn_points"]),
        "quiet_outside": n(quiet["outside_people"]),
        "quiet_merged": n(quiet["outside_prs_merged"]),
    }


def render(signals: pd.DataFrame, scored: pd.DataFrame) -> str:
    top_two = attention_gap(signals, scored)["repo"].head(2).tolist()
    if top_two != [PICK, RUNNER_UP]:
        raise ValueError(f"attention-gap ranking is now {top_two}; revise templates/memo.md")
    return TEMPLATE.read_text(encoding="utf-8").format_map(facts(signals))


def word_count(text: str) -> int:
    return sum(any(ch.isalnum() for ch in token) for token in text.split())


def check(memo: str, signals: pd.DataFrame, scored: pd.DataFrame) -> list[str]:
    """Problems with the published memo; empty when every figure matches the data."""
    problems = []
    template = TEMPLATE.read_text(encoding="utf-8")
    prose = re.sub(r"\{\w+\}", " ", template)
    prose = re.sub(r"(?m)^\d+\. ", "", prose)  # list numbering
    typed = sorted(set(re.findall(r"\d+", prose)) - ALLOWED_LITERALS)
    if typed:
        problems.append(f"numbers typed into the template instead of computed: {typed}")
    expected = render(signals, scored)
    if memo != expected:
        got, want = memo.splitlines(), expected.splitlines()
        diff = [f"line {i + 1}" for i, (a, b) in enumerate(zip(got, want, strict=False)) if a != b]
        problems.append(f"memo does not match signals.csv ({', '.join(diff) or 'length differs'})")
    words = word_count(memo)
    if not WORD_RANGE[0] <= words <= WORD_RANGE[1]:
        problems.append(f"memo has {words} words; expected {WORD_RANGE[0]}-{WORD_RANGE[1]}")
    return problems
