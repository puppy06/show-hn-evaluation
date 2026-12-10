"""Deterministic signal computation. Pure functions of cached raw data (no network, no LLM).

T is the primary Show HN post time. Every rate uses the actual time elapsed up to the snapshot.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import ceil
from statistics import median

from . import config as C
from .collect import MAINTAINER_ASSOCIATIONS
from .stars import parse_ts, timeline

DAY = timedelta(days=1)
SPIKE = timedelta(days=2)
# Below this, a star retention rate is too noisy to mean anything.
MIN_OBSERVED_DAYS = 1.0


def utc(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def is_bot(login: str | None) -> bool:
    if not login:
        return True
    name = login.lower()
    return name.endswith(C.BOT_SUFFIXES) or name in C.BOT_LOGINS


def ratio(a, b):
    return None if a is None or not b else a / b


def star_buckets(stars: list[datetime], post: datetime, snapshot: datetime,
                 coverage_start: datetime | None, total: int) -> dict:
    """Star counts relative to T.

    Complete coverage (events reach back to T) gives every field. Partial coverage gives only the
    daily rate over the observed stretch after the first 48h; launch-window counts stay None.
    """
    out = {"stars_since_post": None, "stars_pre": None, "stars_first_48h": None, "stars_d3_14": None,
           "stars_after_48h": None, "spike_share": None, "post_spike_per_day": None,
           "star_observed_days": None}
    if coverage_start is None:
        return out
    spike_end = post + SPIKE
    rate_start = max(coverage_start, spike_end)
    observed = (snapshot - rate_start) / DAY
    if observed >= MIN_OBSERVED_DAYS:
        out["post_spike_per_day"] = sum(rate_start <= s <= snapshot for s in stars) / observed
        out["star_observed_days"] = observed
    if coverage_start <= post:
        since = [s for s in stars if post <= s <= snapshot]
        first = sum(s < spike_end for s in since)
        out.update({
            "stars_since_post": len(since),
            "stars_pre": max(0, total - len(since)),
            "stars_first_48h": first,
            "stars_d3_14": sum(spike_end <= s < post + 14 * DAY for s in since),
            "stars_after_48h": len(since) - first,
            "spike_share": ratio(first, len(since)),
        })
    return out


def commit_identity(c: dict) -> tuple[str | None, str | None]:
    """(identity, github_login). Identity is None for bots. Commits whose e-mail is not linked to a
    GitHub account still count as activity, identified by the author name."""
    login = (c.get("author") or {}).get("login")
    if login:
        return (None, None) if is_bot(login) else (login.lower(), login.lower())
    name = ((c.get("commit") or {}).get("author") or {}).get("name", "").strip().lower()
    if not name or is_bot(name):
        return None, None
    return f"name:{name}", None


def commit_time(c: dict) -> datetime:
    info = c["commit"]
    return parse_ts((info.get("committer") or info.get("author"))["date"])


def human_commits(commits: list[dict], snapshot: datetime | None = None) -> list[tuple]:
    """(time, identity, login) for non-bot commits up to the snapshot."""
    out = []
    for c in commits:
        identity, login = commit_identity(c)
        if identity and (snapshot is None or commit_time(c) <= snapshot):
            out.append((commit_time(c), identity, login))
    return out


def split_commits(commits: list[dict], post: datetime, snapshot: datetime | None = None) -> dict:
    """Commit counts / distinct non-bot authors before and after T (expects GitHub commit objects)."""
    rows = human_commits(commits, snapshot)
    after = [r for r in rows if r[0] >= post]
    return {
        "commits_before": len(rows) - len(after),
        "commits_after": len(after),
        "authors_after": len({identity for _, identity, _ in after}),
        "active_days_after": len({t.date() for t, _, _ in after}),
    }


def retention_commits(commits: list[dict], post: datetime, snapshot: datetime) -> dict:
    """Activity that continued after the 48h launch window."""
    late = [r for r in human_commits(commits, snapshot) if r[0] >= post + SPIKE]
    return {"commits_after_48h": len(late), "active_days_after_48h": len({t.date() for t, _, _ in late})}


def core_team(commits: list[dict], contributors: list[dict], owner: str, post: datetime) -> set[str]:
    """Logins that are not 'outsiders': the owner, the top contributor and anyone who committed in the
    days before the post. This also works for organisation-owned repositories."""
    team = {owner.lower()}
    humans = [c for c in contributors if not is_bot(c.get("login")) and c.get("type") != "Bot"]
    if humans:
        team.add(humans[0]["login"].lower())
    team |= {login for t, _, login in human_commits(commits) if login and t < post}
    return team


def contributor_signals(commits: list[dict], contributors: list[dict], owner: str,
                        post: datetime, snapshot: datetime) -> dict:
    team = core_team(commits, contributors, owner, post)
    after = {login for t, _, login in human_commits(commits, snapshot) if login and t >= post}
    humans = [c for c in contributors if not is_bot(c.get("login")) and c.get("type") != "Bot"]
    total = sum(c["contributions"] for c in humans)
    return {
        "contributors_total": len(humans),
        "non_owner_authors_after": len(after - {owner.lower()}),
        "outside_contributors_after": len(after - team),
        "top_contributor_share": ratio(max((c["contributions"] for c in humans), default=0), total),
    }


def user_login(x: dict) -> str:
    return ((x.get("user") or {}).get("login") or "").lower()


def is_maintainer(x: dict, team: set[str]) -> bool:
    return x.get("author_association") in MAINTAINER_ASSOCIATIONS or user_login(x) in team


def outside_items(issues: list[dict], team: set[str], post: datetime, snapshot: datetime) -> list[dict]:
    """Issues and PRs opened after T by people outside the team (no maintainers, no bots)."""
    return [
        i for i in issues
        if post <= parse_ts(i["created_at"]) <= snapshot
        and not is_maintainer(i, team)
        and not is_bot(user_login(i))
        and (i.get("user") or {}).get("type") != "Bot"
    ]


def issue_signals(issues: list[dict], comments: list[dict], team: set[str],
                  post: datetime, snapshot: datetime) -> dict:
    """Outside issues and PRs after T, and whether maintainers answered."""
    outside = outside_items(issues, team, post, snapshot)
    replies: dict[int, list[datetime]] = {}
    for c in comments:
        if is_maintainer(c, team) and parse_ts(c["created_at"]) <= snapshot and c.get("issue_url"):
            replies.setdefault(int(c["issue_url"].rsplit("/", 1)[1]), []).append(parse_ts(c["created_at"]))
    responded, latencies = 0, []
    for i in outside:
        opened = parse_ts(i["created_at"])
        answers = [t for t in replies.get(i["number"], []) if t >= opened]
        merged = (i.get("pull_request") or {}).get("merged_at")
        if merged:
            answers.append(parse_ts(merged))
        if answers:
            responded += 1
            latencies.append((min(answers) - opened) / timedelta(hours=1))
    prs = [i for i in outside if "pull_request" in i]
    return {
        "outside_issues": len(outside) - len(prs),
        "outside_prs": len(prs),
        "outside_prs_merged": sum(bool(i["pull_request"].get("merged_at")) for i in prs),
        "outside_people": len({user_login(i) for i in outside}),
        "maintainer_response_rate": ratio(responded, len(outside)),
        "median_response_hours": median(latencies) if latencies else None,
    }


def repo_age_at_post_days(created_at: str, post: datetime) -> float:
    return (post - parse_ts(created_at)) / DAY


def is_curated_list(meta: dict) -> bool:
    text = " ".join([meta.get("name") or "", meta.get("description") or "", *(meta.get("topics") or [])])
    text = text.lower()
    return "awesome-" in text or "curated list" in text or "awesome list" in text


def hygiene(meta: dict, readme_chars: int, n_releases: int, n_tags: int) -> dict:
    has_license = bool(meta.get("license"))
    n_topics = len(meta.get("topics") or [])
    points = sum([has_license, readme_chars >= 1000, bool(n_releases or n_tags), n_topics > 0,
                  bool(meta.get("description"))])
    return {"has_license": has_license, "n_topics": n_topics, "hygiene_points": points}


def _ok(value) -> bool:
    return value is not None and not (isinstance(value, dict) and "_status" in value)


def _list(value) -> list:
    return value if isinstance(value, list) else []


def data_completeness(bundle: dict, star_complete: bool, star_rate_known: bool) -> float:
    """Share of the eight data sources that were retrieved (a partial star timeline counts half)."""
    if "_status" in bundle["meta"]:
        return (1 if bundle["hn_item_ok"] else 0) / 8
    got = 1 + int(bundle["hn_item_ok"])
    got += sum(_ok(bundle.get(k)) for k in ("commits", "contributors", "issues", "releases"))
    readme = bundle.get("readme")
    got += _ok(readme) or (isinstance(readme, dict) and readme.get("_status") == 404)
    got += 1 if star_complete else 0.5 if star_rate_known else 0
    return got / 8


def compute_repo_signals(bundle: dict, snapshot: datetime) -> dict:
    entry, meta = bundle["entry"], bundle["meta"]
    post = utc(entry["created_at_i"])
    points, n_comments = entry.get("points") or 0, entry.get("num_comments") or 0
    days = (snapshot - post) / DAY
    row = {
        "repo": entry["full_name"],
        "repo_id": entry.get("repo_id"),
        "status": entry["status"],
        "hn_id": entry["hn_id"],
        "all_hn_ids": entry["all_hn_ids"],
        "hn_title": entry.get("title"),
        "link_source": entry["link_source"],
        "post_time": post.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days_since_post": days,
        "hn_points": points,
        "hn_comments": n_comments,
        "comments_per_point": ratio(n_comments, points),
        "post_hour_utc": post.hour,
        "n_show_hn_posts": entry["n_show_hn_posts"],
    }
    if "_status" in meta:
        row["data_completeness"] = data_completeness(bundle, False, False)
        return row
    owner = meta["owner"]["login"]
    commits, contributors = _list(bundle.get("commits")), _list(bundle.get("contributors"))
    events = timeline(bundle.get("events"), post, snapshot)
    stars_total, forks_total = meta.get("stargazers_count", 0), meta.get("forks_count", 0)
    buckets = star_buckets(events["stars"], post, snapshot, events["coverage_start"], stars_total)
    activity = split_commits(commits, post, snapshot)
    before_total = bundle.get("commits_before_total")
    releases, tags = _list(bundle.get("releases")), _list(bundle.get("tags"))
    readme = bundle.get("readme") or {}
    readme_chars = readme.get("chars", 0)
    fork_start = max(events["coverage_start"], post) if events["coverage_start"] else None
    fork_days = (snapshot - fork_start) / DAY if fork_start else 0
    row.update({
        "description": meta.get("description"),
        "language": meta.get("language"),
        "license": (meta.get("license") or {}).get("spdx_id"),
        "is_fork": meta.get("fork", False),
        "archived": meta.get("archived", False),
        "is_mirror": bool(meta.get("mirror_url")),
        "is_curated_list": is_curated_list(meta),
        "repo_age_at_post_days": repo_age_at_post_days(meta["created_at"], post),
        "stars_total": stars_total,
        "forks_total": forks_total,
        **buckets,
        "star_timeline_complete": events["complete"],
        "stars_per_hn_point": ratio(buckets["stars_since_post"], points),
        "forks_per_day": ratio(sum(f >= post for f in events["forks"]), fork_days)
        if fork_days >= MIN_OBSERVED_DAYS else None,
        "commits_before_total": before_total,
        **activity,
        **retention_commits(commits, post, snapshot),
        "commits_truncated": len(commits) >= 100 * C.MAX_COMMIT_PAGES,
        "active_day_share": min(1.0, activity["active_days_after"] / ceil(days)),
        "single_commit_dump": before_total is not None
        and before_total <= 1 and activity["commits_after"] <= 1,
        **contributor_signals(commits, contributors, owner, post, snapshot),
        **issue_signals(_list(bundle.get("issues")), _list(bundle.get("issue_comments")),
                        core_team(commits, contributors, owner, post), post, snapshot),
        "issues_truncated": len(_list(bundle.get("issues"))) >= 500,
        "n_releases": len(releases),
        "releases_after": sum(
            bool(r.get("published_at")) and post <= parse_ts(r["published_at"]) <= snapshot for r in releases
        ),
        "n_tags": len(tags),
        "readme_chars": readme_chars,
        **hygiene(meta, readme_chars, len(releases), len(tags)),
        "stars_per_fork": ratio(stars_total, forks_total),
        "stars_per_contributor": ratio(stars_total, len(contributors)),
        "hn_points_per_post_commit": points / (activity["commits_after"] + 1),
    })
    row["data_completeness"] = data_completeness(
        bundle, events["complete"], buckets["post_spike_per_day"] is not None
    )
    return row
