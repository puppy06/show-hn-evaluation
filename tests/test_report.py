from showhn import config as C
from showhn.memo import check
from showhn.rank import adjustment, final_confidence, final_verdict
from showhn.report import cell
from showhn.tables import read_table


def judgment(verdict="genuine", conf="high"):
    return {"verdict": verdict, "llm_confidence": conf, "rationale": "r"}


def test_adjustment_is_bounded_and_never_lifts_a_hard_flagged_repo():
    assert adjustment("genuine", "high", False) == C.MAX_ADJUSTMENT
    assert adjustment("inflated", "high", False) == -C.MAX_ADJUSTMENT
    assert adjustment("genuine", "high", True) == 0
    assert adjustment("inflated", "low", True) < 0
    assert adjustment(None, None, False) == 0


def test_rules_override_the_model():
    row = {"status": "ok", "hard_flag": True, "momentum_score": 80}
    assert final_verdict(row, judgment())[0] == "inflated"
    assert final_verdict({**row, "status": "unavailable"}, None)[0] == "unverifiable"
    assert final_verdict({**row, "hard_flag": False}, None)[0] == "mixed"


def test_confidence_is_the_weaker_of_the_two():
    assert final_confidence("high", judgment(conf="low")) == "low"
    assert final_confidence("medium", judgment(conf="high")) == "medium"


def test_table_cells_cannot_break_the_table():
    assert cell("a | b\n<img>") == "a \\| b &lt;img>"


def test_published_memo_matches_the_data():
    signals, scored = read_table(C.DATA / "signals.csv"), read_table(C.DATA / "scored.csv")
    memo = (C.OUT / "memo.md").read_text(encoding="utf-8")
    assert check(memo, signals, scored) == []
    assert check(memo.replace("**35 HN points", "**350 HN points"), signals, scored)
