"""Synthetic repositories covering the cases the analysis has to tell apart."""
from datetime import datetime, timedelta, timezone

from showhn.dossier import build_dossier
from showhn.signals import compute_repo_signals

POST = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)
SNAP = POST + timedelta(days=14)


def iso(days: float) -> str:
    return (POST + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def commit(days, login="owner"):
    return {"commit": {"committer": {"date": iso(days)}, "author": {"date": iso(days), "name": login}},
            "author": {"login": login}}


def star(days):
    return {"type": "WatchEvent", "created_at": iso(days)}


def issue(n, days, login, assoc="NONE"):
    return {"number": n, "created_at": iso(days), "user": {"login": login, "type": "User"},
            "author_association": assoc}


def make(commits=(), events=(), issues=(), created=-5, contributors=("owner",), before_total=10,
         stars=0, comments=()):
    return {
        "entry": {"full_name": "owner/x", "repo_id": 1, "status": "ok", "hn_id": 1, "all_hn_ids": [1],
                  "title": "Show HN: x", "link_source": "url", "created_at_i": int(POST.timestamp()),
                  "points": 100, "num_comments": 20, "n_show_hn_posts": 1},
        "meta": {"full_name": "owner/x", "name": "x", "owner": {"login": "owner"}, "created_at": iso(created),
                 "stargazers_count": stars, "forks_count": 1},
        "comments": [], "hn_item_ok": True,
        "commits": list(commits), "commits_before_total": before_total,
        "contributors": [{"login": c, "contributions": 5, "type": "User"} for c in contributors],
        "events": list(events), "issues": list(issues), "issue_comments": list(comments),
        "releases": [], "tags": [], "readme": {"chars": 2000, "excerpt": "hi"},
    }


def test_spike_then_dead():
    s = compute_repo_signals(make(events=[star(0.1)] * 80 + [star(6)], stars=81), SNAP)
    assert s["spike_share"] > 0.98 and s["commits_after"] == 0
    assert abs(s["post_spike_per_day"] - 1 / 12) < 1e-9  # actual elapsed days after the 48h window


def test_steady_growth():
    b = make(
        events=[star(d + 0.5) for d in range(14)] * 3, stars=42,
        commits=[commit(d + 0.2) for d in range(14)] + [commit(9, "stranger")],
        issues=[issue(1, 4, "user1"), issue(2, 8, "user2")],
        comments=[{"issue_url": "https://api.github.com/repos/owner/x/issues/1", "created_at": iso(4.5),
                   "user": {"login": "owner"}, "author_association": "OWNER"}],
    )
    s = compute_repo_signals(b, SNAP)
    assert s["spike_share"] < 0.2 and s["active_days_after"] == 14
    assert s["outside_contributors_after"] == 1 and s["outside_people"] == 2
    assert s["maintainer_response_rate"] == 0.5 and abs(s["median_response_hours"] - 12) < 1e-9
    assert s["data_completeness"] == 1


def test_single_commit_dump():
    s = compute_repo_signals(make(commits=[commit(-0.1)], before_total=1, created=-0.2), SNAP)
    assert s["single_commit_dump"] and s["commits_after"] == 0 and s["repo_age_at_post_days"] < 1


def test_bot_only_activity():
    bots = [commit(d, "dependabot[bot]") for d in range(1, 10)]
    s = compute_repo_signals(make(commits=bots, issues=[issue(1, 3, "renovate[bot]")]), SNAP)
    assert s["commits_after"] == 0 and s["authors_after"] == 0 and s["outside_people"] == 0


def test_old_repo_reposted():
    old = [star(-3)] * 5
    s = compute_repo_signals(make(created=-900, events=old, stars=500), SNAP)
    assert s["repo_age_at_post_days"] > 730 and s["stars_pre"] == 500 and s["stars_since_post"] == 0
    assert s["spike_share"] is None


def test_org_team_member_is_not_an_outsider():
    b = make(commits=[commit(-1, "alice"), commit(3, "alice"), commit(4, "bob")], contributors=("alice",))
    b["meta"]["owner"]["login"] = "some-org"
    assert compute_repo_signals(b, SNAP)["outside_contributors_after"] == 1


def test_unavailable_repo():
    b = make()
    b["meta"] = {"_status": 404}
    s = compute_repo_signals(b, SNAP)
    assert s["data_completeness"] < 0.2 and "stars_total" not in s


def test_dossier_issue_titles_exclude_bots_and_team():
    mine = {**issue(1, 2, "alice", "CONTRIBUTOR"), "title": "my own PR"}
    bot = {**issue(2, 2, "dependabot[bot]"), "title": "Bump deps"}
    user = {**issue(3, 2, "stranger"), "title": "Crash on start"}
    b = make(commits=[commit(-1, "alice")], issues=[mine, bot, user])
    d = build_dossier({"repo": "owner/x", **compute_repo_signals(b, SNAP), "momentum_score": 1.0}, b, 50, SNAP)
    assert d["untrusted_text"]["recent_outside_issue_titles"] == ["Crash on start"]
