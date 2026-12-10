import pandas as pd

from showhn.score import confidence, inflation_flags, pct_rank, score, sensitivity


def row(**kw):
    base = {"repo": "a/b", "hn_id": 1, "status": "ok", "hn_points": 2, "stars_since_post": 0,
            "spike_share": None, "commits_after": 0, "commits_after_48h": 0, "active_days_after_48h": 0,
            "authors_after": 0, "outside_contributors_after": 0, "outside_people": 0, "forks_per_day": 0.0,
            "post_spike_per_day": 0.0, "hygiene_points": 1, "repo_age_at_post_days": 5.0,
            "data_completeness": 1.0, "days_since_post": 14.0, "stars_per_fork": None}
    return {**base, **kw}


def test_zero_activity_earns_nothing():
    assert pct_rank(pd.Series([0, 0, 0, 5])).tolist() == [0, 0, 0, 1]


def test_loud_but_dead_launch_is_flagged_and_ranked_below_quiet_builder():
    loud = row(repo="loud/x", hn_id=1, hn_points=300, stars_since_post=200, spike_share=0.97,
               post_spike_per_day=0.4)
    quiet = row(repo="quiet/y", hn_id=2, commits_after=40, commits_after_48h=30, active_days_after_48h=10,
                authors_after=3, outside_contributors_after=2, outside_people=4, stars_since_post=15,
                spike_share=0.3, post_spike_per_day=0.8, forks_per_day=0.2, hygiene_points=4)
    out = score(pd.DataFrame([loud, quiet]))
    assert out["repo"].tolist() == ["quiet/y", "loud/x"]
    flags = out.set_index("repo").at["loud/x", "inflation_flags"]
    assert {"spike_then_silence", "attention_without_adoption"} <= set(flags)
    assert out.set_index("repo").at["loud/x", "hard_flag"]


def test_missing_data_triggers_no_flag_and_low_confidence():
    unknown = row(stars_since_post=None, commits_after=None, commits_after_48h=None, outside_people=None)
    assert inflation_flags(unknown) == []
    assert confidence(row(status="unavailable")) == "low"
    assert confidence(row()) == "low"
    assert confidence(row(commits_after=20, outside_people=3, stars_since_post=40)) == "high"


def test_sensitivity_has_two_rows_per_weight():
    df = pd.DataFrame([row(repo=f"a/{i}", hn_id=i, commits_after_48h=i, authors_after=i % 3)
                       for i in range(15)])
    t = sensitivity(df)
    assert len(t) == 10 and t["spearman"].between(-1, 1).all()
