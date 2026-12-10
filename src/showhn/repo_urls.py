"""Deterministic GitHub repo URL parsing. Pure functions, fully unit-tested."""
from __future__ import annotations

import re
from urllib.parse import urlparse

GITHUB_HOSTS = {"github.com", "www.github.com"}

# First path segments on github.com that are NOT user/org names.
RESERVED_OWNERS = {
    "sponsors", "orgs", "topics", "features", "marketplace", "settings", "about", "pricing",
    "enterprise", "collections", "trending", "explore", "apps", "login", "join", "security",
    "notifications", "issues", "pulls", "search", "events", "readme", "customer-stories",
    "new", "codespaces", "contact", "site", "login", "resources", "solutions", "why-github",
}

_REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_STORY_TEXT_LINK = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", re.I)


def parse_github_repo(url: str | None) -> tuple[str, str] | None:
    """Return (owner, repo) for a URL that points at (or inside) a GitHub repo, else None.

    Accepts subpaths (/tree/main, /blob/..., /releases, /issues) and a trailing .git.
    Rejects gists, github.io, org/user-only URLs, and reserved paths.
    """
    if not url:
        return None
    try:
        p = urlparse(url.strip())
    except ValueError:
        return None
    if (p.hostname or "").lower() not in GITHUB_HOSTS:
        return None
    parts = [s for s in p.path.split("/") if s]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1]
    if owner.lower() in RESERVED_OWNERS:
        return None
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not repo or not _REPO_NAME.match(owner) or not _REPO_NAME.match(repo):
        return None
    return owner, repo


def repo_key(owner: str, repo: str) -> str:
    """Case-insensitive key; canonical identity is later resolved via the GitHub numeric repo id."""
    return f"{owner}/{repo}".lower()


def find_repo_in_text(text: str | None) -> tuple[str, str] | None:
    """Secondary source: first GitHub repo link inside a post's story_text (flag link_source='story_text')."""
    if not text:
        return None
    for m in _STORY_TEXT_LINK.finditer(text):
        parsed = parse_github_repo(m.group(0))
        if parsed:
            return parsed
    return None
