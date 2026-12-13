"""Deterministic GitHub repo URL parsing. Pure functions, fully unit-tested."""
from __future__ import annotations

import html
import re
from urllib.parse import urlparse

GITHUB_HOSTS = {"github.com", "www.github.com"}

# First path segments on github.com that are NOT user/org names.
RESERVED_OWNERS = {
    "sponsors", "orgs", "topics", "features", "marketplace", "settings", "about", "pricing",
    "enterprise", "collections", "trending", "explore", "apps", "login", "join", "security",
    "notifications", "issues", "pulls", "search", "events", "readme", "customer-stories",
    "new", "codespaces", "contact", "site", "resources", "solutions", "why-github",
    "user-attachments",
}

_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_LINK = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_BARE_LINK = re.compile(r"(?<![A-Za-z0-9])(?:www\.)?github\.com/[^\s\"'<>]+", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?)]}*_`"
# HN shortens long link text with "...", so keep the href and drop the anchor text.
_ANCHOR = re.compile(r"<a\s[^>]*?href=\"([^\"]*)\"[^>]*>.*?</a>", re.IGNORECASE | re.DOTALL)


def _host(url: str) -> str:
    try:
        return (urlparse(url.strip()).hostname or "").lower()
    except ValueError:
        return ""


def is_github_like(url: str | None) -> bool:
    """True for any GitHub-owned host (repo pages, gists, Pages sites, raw files)."""
    h = _host(url or "")
    return h in GITHUB_HOSTS or h.endswith((".github.com", ".github.io", ".githubusercontent.com")) or h == "github.io"


def classify_github_url(url: str | None) -> tuple[tuple[str, str] | None, str | None]:
    """Return ((owner, repo), None) for a repo URL, else (None, reason it is rejected)."""
    if not url:
        return None, "empty url"
    host = _host(url)
    if host == "gist.github.com":
        return None, "gist"
    if host == "github.io" or host.endswith(".github.io"):
        return None, "github.io page"
    if host not in GITHUB_HOSTS:
        return None, "not github.com"
    parts = [s for s in urlparse(url.strip()).path.split("/") if s]
    if not parts:
        return None, "github.com home page"
    owner = parts[0]
    if owner.lower() in RESERVED_OWNERS:
        return None, f"reserved path /{owner.lower()}"
    if len(parts) < 2:
        return None, "user or organisation page, no repository"
    repo = parts[1]
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if repo in ("", ".", "..") or not _NAME.match(owner) or not _NAME.match(repo):
        return None, "invalid owner or repository name"
    return (owner, repo), None


def parse_github_repo(url: str | None) -> tuple[str, str] | None:
    """Return (owner, repo) for a URL that points at (or inside) a GitHub repo, else None.

    Accepts subpaths (/tree/main, /blob/..., /releases, /issues) and a trailing .git.
    Rejects gists, github.io, org/user-only URLs, and reserved paths.
    """
    return classify_github_url(url)[0]


def repo_key(owner: str, repo: str) -> str:
    """Case-insensitive key; canonical identity is later resolved via the GitHub numeric repo id."""
    return f"{owner}/{repo}".lower()


def github_links_in_text(text: str | None) -> list[str]:
    """All GitHub-owned links in HN story_text (which is HTML with escaped slashes), in order, unique."""
    if not text:
        return []
    out: list[str] = []
    plain = _ANCHOR.sub(r" \1 ", text)
    plain = html.unescape(plain)
    matches = [(m.start(), m.group(0), False) for m in _LINK.finditer(plain)]
    matches += [(m.start(), m.group(0), True) for m in _BARE_LINK.finditer(plain)]
    for _, raw, bare in sorted(matches, key=lambda item: item[0]):
        url = raw.rstrip(_TRAILING_PUNCT)
        if bare:
            url = "https://" + url
        if is_github_like(url) and url not in out:
            out.append(url)
    return out


def find_repo_in_text(text: str | None) -> tuple[str, str] | None:
    """Secondary source: first GitHub repo link inside a post's story_text (flag link_source='story_text')."""
    for url in github_links_in_text(text):
        parsed = parse_github_repo(url)
        if parsed:
            return parsed
    return None
