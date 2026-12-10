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
LLM_WORKERS = 4

# Score weights. Development that continues after launch week and the number of people doing it are
# the hardest things to fake, so they weigh most; stars are easy to spike and weigh less.
WEIGHTS = {
    "sustained_activity": 0.30,
    "contributor_breadth": 0.25,
    "outside_engagement": 0.20,
    "star_retention": 0.15,
    "hygiene": 0.10,
}

# Flag thresholds.
ATTENTION_POINTS = 50          # HN points that count as a loud launch
ATTENTION_STARS = 50           # stars since the post that count as a loud launch
MIN_STARS_FOR_SPIKE_SHARE = 10  # below this the 48h share is noise
MIN_STARS_FOR_SPIKE_FLAG = 20
# Flags that the LLM verdict can never override.
HARD_FLAGS = {
    "unavailable", "spike_then_silence", "attention_without_adoption", "single_commit_dump",
    "old_repo_no_new_activity", "fork_or_archived",
}

# Final rank = momentum_score + MAX_ADJUSTMENT x (+1 genuine, 0 mixed, -1 inflated) x confidence weight.
MAX_ADJUSTMENT = 10
CONFIDENCE_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.4}
# Used only if the model declines a repository: below this score the verdict is "inflated", else "mixed".
NO_LLM_INFLATED_BELOW = 25

BOT_SUFFIXES = ("[bot]",)
BOT_LOGINS = {"dependabot", "renovate", "github-actions", "copilot", "claude"}
