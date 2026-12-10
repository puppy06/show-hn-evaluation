from datetime import datetime, timedelta, timezone

from showhn import config as C
from showhn.dedupe import dedupe_by_repo
from showhn.signals import is_bot, split_commits, star_buckets

T = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)


def test_window_constants():
    assert C.WINDOW_START.isoformat() == "2026-11-23T00:00:00+00:00"
    assert C.WINDOW_END_EXCLUSIVE.isoformat() == "2026-11-30T00:00:00+00:00"


def test_dedupe_keeps_earliest_and_all_ids():
    posts = [
        {"hn_id": 2, "owner": "Foo", "repo": "Bar", "created_at_i": 200, "points": 50},
        {"hn_id": 1, "owner": "foo", "repo": "bar", "created_at_i": 100, "points": 10},
        {"hn_id": 3, "owner": "x", "repo": "y", "created_at_i": 150, "points": 5},
    ]
    out = dedupe_by_repo(posts)
    assert len(out) == 2
    foo = next(p for p in out if p["repo_key"] == "foo/bar")
    assert foo["hn_id"] == 1 and foo["all_hn_ids"] == [1, 2]
    assert foo["max_points"] == 50 and foo["n_show_hn_posts"] == 2


def test_star_buckets_spike():
    stars = [T + timedelta(hours=1)] * 9 + [T + timedelta(days=5)]
    b = star_buckets(stars, T, T + timedelta(days=12), T, total=11)
    assert b["stars_pre"] == 1 and b["stars_first_48h"] == 9 and b["stars_d3_14"] == 1
    assert abs(b["post_spike_per_day"] - 0.1) < 1e-9  # one star over the 10 days after the spike
    assert abs(b["spike_share"] - 0.9) < 1e-9


def test_bots_excluded():
    assert is_bot("dependabot[bot]") and is_bot("github-actions") and is_bot(None)
    assert not is_bot("alice")
    commits = [
        {"commit": {"author": {"date": "2026-11-25T00:00:00Z"}}, "author": {"login": "alice"}},
        {"commit": {"author": {"date": "2026-11-26T00:00:00Z"}}, "author": {"login": "dependabot[bot]"}},
        {"commit": {"author": {"date": "2026-11-20T00:00:00Z"}}, "author": {"login": "alice"}},
    ]
    r = split_commits(commits, T)
    assert r == {"commits_before": 1, "commits_after": 1, "authors_after": 1, "active_days_after": 1}
