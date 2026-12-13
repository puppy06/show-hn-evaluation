import pytest

from showhn.repo_urls import (
    classify_github_url,
    find_repo_in_text,
    github_links_in_text,
    parse_github_repo,
)


@pytest.mark.parametrize("url,expected", [
    ("https://github.com/foo/bar", ("foo", "bar")),
    ("https://github.com/foo/bar/", ("foo", "bar")),
    ("https://www.github.com/Foo/Bar.git", ("Foo", "Bar")),
    ("https://github.com/foo/bar/tree/main/docs", ("foo", "bar")),
    ("http://github.com/foo/bar/releases/tag/v1", ("foo", "bar")),
    ("https://github.com/foo/bar?tab=readme-ov-file", ("foo", "bar")),
    ("https://github.com/foo/bar.js", ("foo", "bar.js")),
])
def test_valid(url, expected):
    assert parse_github_repo(url) == expected


@pytest.mark.parametrize("url", [
    None, "", "https://github.com/foo", "https://github.com/",
    "https://gist.github.com/foo/abc123", "https://foo.github.io/bar",
    "https://github.com/sponsors/foo", "https://github.com/orgs/foo/projects",
    "https://github.com/topics/llm", "https://gitlab.com/foo/bar", "https://example.com/github.com/foo/bar",
])
def test_invalid(url):
    assert parse_github_repo(url) is None


def test_story_text():
    assert find_repo_in_text("Check out github.com/a/b for code") == ("a", "b")
    assert find_repo_in_text("Check out https://github.com/a/b for code") == ("a", "b")
    assert find_repo_in_text("see https://github.com/sponsors/x then https://github.com/c/d") == ("c", "d")
    assert find_repo_in_text(None) is None


def test_story_text_html_escaped_and_truncated_anchor():
    text = ('<p>Code: <a href="https:&#x2F;&#x2F;github.com&#x2F;acme&#x2F;very-long-name" rel="nofollow">'
            'https:&#x2F;&#x2F;github.com&#x2F;acme&#x2F;very-long-...</a>')
    assert github_links_in_text(text) == ["https://github.com/acme/very-long-name"]


def test_story_text_trailing_punctuation():
    assert find_repo_in_text("(see https://github.com/a/b).") == ("a", "b")


@pytest.mark.parametrize("url,reason", [
    ("https://gist.github.com/foo/abc123", "gist"),
    ("https://foo.github.io/bar", "github.io page"),
    ("https://github.com/foo", "user or organisation page, no repository"),
    ("https://github.com/user-attachments/assets/abc", "reserved path /user-attachments"),
])
def test_exclusion_reasons(url, reason):
    assert classify_github_url(url) == (None, reason)
