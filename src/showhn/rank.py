"""Final ranking: the deterministic score plus a small, bounded adjustment from the LLM verdict."""
from __future__ import annotations

import pandas as pd

from . import config as C
from .score import pct_rank

LEVEL_ORDER = {"low": 0, "medium": 1, "high": 2}


def adjustment(verdict: str | None, llm_confidence: str | None, hard_flag: bool) -> float:
    """Between -MAX_ADJUSTMENT and +MAX_ADJUSTMENT. A hard inflation flag removes any upward move."""
    if verdict is None:
        return 0.0
    direction = {"genuine": 1, "mixed": 0, "inflated": -1}[verdict]
    value = float(C.MAX_ADJUSTMENT * direction * C.CONFIDENCE_WEIGHT[llm_confidence])
    return min(value, 0.0) if hard_flag else value


def final_verdict(row: dict, judgment: dict | None) -> tuple[str, str]:
    """(verdict, source). Rules take precedence over the model."""
    if row["status"] == "unavailable":
        return "unverifiable", "rule: repository unavailable"
    if row["hard_flag"]:
        return "inflated", "rule: hard inflation flag"
    if judgment is None:
        weak = row["momentum_score"] < C.NO_LLM_INFLATED_BELOW
        return ("inflated" if weak else "mixed"), "rule: model declined to assess"
    return judgment["verdict"], "model"


def final_confidence(measured: str, judgment: dict | None) -> str:
    if judgment is None:
        return "low"
    return min(measured, judgment["llm_confidence"], key=LEVEL_ORDER.__getitem__)


def rationale_for(row: dict, judgment: dict | None, source: str) -> str:
    flags = ", ".join(row["inflation_flags"])
    if source == "rule: repository unavailable":
        return "The repository was deleted or private at snapshot time, so nothing after launch can be checked."
    if source == "rule: hard inflation flag":
        text = f"Rule flag ({flags}) sets this to inflated."
        if judgment and judgment["verdict"] != "inflated":
            text += f" The model leaned {judgment['verdict']}: {judgment['rationale']}"
        elif judgment:
            text += f" {judgment['rationale']}"
        return text
    if judgment is None:
        return "The language model declined to assess this repository; verdict rests on measured signals only."
    return judgment["rationale"]


def rank(scored: pd.DataFrame, judgments: dict[str, dict]) -> pd.DataFrame:
    rows = []
    for row in scored.to_dict("records"):
        j = judgments.get(row["repo"]) if row["status"] == "ok" else None
        verdict, source = final_verdict(row, j)
        adj = adjustment(j["verdict"] if j else None, j["llm_confidence"] if j else None, row["hard_flag"])
        description = row.get("description")
        rows.append({
            **row,
            "llm_adjustment": adj,
            "final_score": min(100.0, max(0.0, row["momentum_score"] + adj)),
            "verdict": verdict,
            "verdict_source": source,
            "confidence": final_confidence(row["confidence"], j),
            "measured_confidence": row["confidence"],
            "rationale": rationale_for(row, j, source),
            "what_it_is": j["what_it_is"] if j else (description if isinstance(description, str) else ""),
            "problem_solved": j["problem_solved"] if j else "",
            "category": j["category"] if j else "",
            "llm_verdict": j["verdict"] if j else "",
            "llm_confidence": j["llm_confidence"] if j else "",
            "durability_argument": j["durability_argument"] if j else "",
            "key_risks": j["key_risks"] if j else [],
            "disagrees_with_score": j["disagrees_with_score"] if j else "",
            "disagreement_reason": j["disagreement_reason"] if j else "",
        })
    # The momentum score breaks ties, which occur where the 0-100 clamp binds.
    out = pd.DataFrame(rows).sort_values(["final_score", "momentum_score", "hn_id"],
                                         ascending=[False, False, True])
    out.insert(0, "rank", range(1, len(out) + 1))
    return out.reset_index(drop=True)


def attention_gap(signals: pd.DataFrame, momentum: pd.DataFrame) -> pd.DataFrame:
    """Loud launches, ordered by how far attention outran follow-through.

    gap = mean percentile of HN points and new stars, minus the percentile of momentum_score.
    """
    df = signals[signals["status"] == "ok"].copy()
    scores = momentum.set_index("repo")["momentum_score"]
    attention = (pct_rank(df["hn_points"]) + pct_rank(df["stars_since_post"]).fillna(0)) / 2
    df["attention_gap"] = attention - pct_rank(df["repo"].map(scores))
    loud = (df["hn_points"] >= C.ATTENTION_POINTS) | (df["stars_since_post"] >= C.ATTENTION_STARS)
    return df[loud].sort_values(["attention_gap", "hn_id"], ascending=[False, True])
