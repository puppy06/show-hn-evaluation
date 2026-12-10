"""Single source of truth for the window, paths and tunables."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
OUT = ROOT / "outputs"
LLM_CACHE = DATA / "llm_cache"

# Window: 23-29 Nov 2026 inclusive, interpreted in UTC (ASSUMPTION: state in README).
WINDOW_START = datetime(2026, 11, 23, 0, 0, 0, tzinfo=timezone.utc)
WINDOW_END_EXCLUSIVE = datetime(2026, 11, 30, 0, 0, 0, tzinfo=timezone.utc)

ALGOLIA_URL = "https://hn.algolia.com/api/v1/search_by_date"
ALGOLIA_ITEM_URL = "https://hn.algolia.com/api/v1/items/{id}"
HN_FIREBASE_ITEM = "https://hacker-news.firebaseio.com/v0/item/{id}.json"
ALGOLIA_MAX_HITS = 1000  # hard cap per query; slice below this

GITHUB_API = "https://api.github.com"

# Narrowing rule if the window is unusually large (task says "top ~200 by initial screen").
MAX_REPOS = 200

# Commit history is read in full from this many days before the post; older commits are only counted.
PRE_LAUNCH_DAYS = 7
MAX_COMMIT_PAGES = 20
FETCH_WORKERS = 6

# Score weights (placeholder; finalize in Phase 4 and justify in README).
WEIGHTS = {
    "sustained_activity": 0.30,
    "contributor_breadth": 0.25,
    "outside_engagement": 0.20,
    "star_retention": 0.15,
    "hygiene": 0.10,
}

BOT_SUFFIXES = ("[bot]",)
BOT_LOGINS = {"dependabot", "renovate", "github-actions", "copilot", "claude"}
