from datetime import datetime, timedelta, timezone

from showhn.sanitize import slim
from showhn.screen import initial_screen, merge_by_repo_id
from showhn.stars import fetch_events, timeline

POST = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)
SNAP = POST + timedelta(days=12)


def _ev(kind, days):
    return {"type": kind, "created_at": (POST + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def test_short_feed_is_complete():
    t = timeline([_ev("WatchEvent", 3), _ev("ForkEvent", 1), _ev("PushEvent", 0.5)], POST, SNAP)
    assert t["complete"] and len(t["stars"]) == 1 and len(t["forks"]) == 1


def test_capped_feed_that_misses_the_post_is_partial():
    events = [_ev("WatchEvent", 11 - i / 100) for i in range(300)]
    t = timeline(events, POST, SNAP)
    assert not t["complete"] and t["coverage_start"] > POST


def test_capped_feed_reaching_the_post_is_complete():
    events = [_ev("WatchEvent", 5)] * 299 + [_ev("PushEvent", -1)]
    assert timeline(events, POST, SNAP)["complete"]


def test_unavailable_feed():
    assert timeline({"_status": 403}, POST, SNAP)["coverage_start"] is None


def _entry(name, hn_id, t, points=1, comments=0):
    owner, repo = name.split("/")
    return {"owner": owner, "repo": repo, "repo_key": name, "hn_id": hn_id, "created_at_i": t,
            "all_hn_ids": [hn_id], "max_points": points, "num_comments": comments}


def test_merge_renamed_repo_by_id():
    entries = [_entry("old/name", 2, 200, points=9), _entry("new/name", 1, 100, points=3)]
    meta = {"id": 7, "full_name": "new/name", "stargazers_count": 4, "forks_count": 0}
    [m] = merge_by_repo_id(entries, [meta, meta])
    assert m["hn_id"] == 1 and m["all_hn_ids"] == [1, 2] and m["max_points"] == 9


def test_screen_keeps_standouts_on_any_measure():
    base = [{**_entry(f"a/{i}", i, i), "stars": 0, "forks": 0} for i in range(10)]
    base[7]["forks"] = 50
    base[8]["max_points"] = 500
    kept, dropped = initial_screen(base, limit=2)
    assert {e["hn_id"] for e in kept} == {7, 8} and len(dropped) == 8


def test_sanitize_drops_emails_and_secrets():
    out = slim({"email": "a@b.com", "url": "x", "html_url": "y",
                "message": "token ghp_" + "a" * 30 + " from a@b.com"})
    assert out == {"html_url": "y", "message": "token [redacted] from [email]"}


def test_truncated_feed_well_short_of_300_is_still_partial():
    events = [_ev("WatchEvent", 11 - i / 100) for i in range(197)]
    assert not timeline(events, POST, SNAP)["complete"]


def test_short_pages_do_not_stop_pagination():
    class Client:
        def events_page(self, name, page):
            return [_ev("PushEvent", page)] * {1: 100, 2: 97, 3: 95}[page]

    assert len(fetch_events(Client(), "a/b")) == 292
