import os
import re

from showhn import env
from showhn.hn import extract_github_posts, fetch_window


def _post(i, url=None, text=None, t=1):
    return {"objectID": str(i), "title": "Show HN: x", "url": url, "story_text": text, "created_at_i": t}


def test_inclusion_rule():
    posts = [
        _post(1, url="https://github.com/a/b"),
        _post(2, text="source at https://github.com/c/d"),
        _post(3, url="https://example.com", text="source at https://github.com/e/f"),
        _post(4, url="https://x.github.io/y"),
    ]
    linked, excluded = extract_github_posts(posts)
    assert [(p["hn_id"], p["link_source"]) for p in linked] == [(1, "url"), (2, "story_text")]
    assert [e["hn_id"] for e in excluded] == [3, 4]


class CappedClient:
    """Fake Algolia: one post per 60 seconds, capped like the real API."""

    def get(self, url, params=None):
        lo, hi = (int(re.sub(r"\D", "", f.split("_i")[-1])) for f in params["numericFilters"].split(","))
        ids = range((lo + 59) // 60, (hi + 59) // 60)
        hits = [{"objectID": str(i), "created_at_i": i * 60} for i in ids]
        data = {"nbHits": len(hits), "nbPages": 1, "hits": hits[:1000]}
        return {"fetched_at": "t", "data": data}


def test_slices_split_below_cap(monkeypatch):
    monkeypatch.setattr("showhn.config.ALGOLIA_MAX_HITS", 100)
    data = fetch_window(CappedClient())
    assert len(data["posts"]) == 7 * 24 * 60
    assert max(s["nbHits"] for s in data["slices"]) < 100


def test_dotenv_fills_placeholders_but_keeps_real_values(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("GITHUB_TOKEN=from-file\nANTHROPIC_API_KEY=from-file\nANTHROPIC_MODEL=\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "...")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-shell")
    env.load_dotenv(f)
    assert os.environ["GITHUB_TOKEN"] == "from-file"
    assert os.environ["ANTHROPIC_API_KEY"] == "from-shell"
