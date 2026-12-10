"""Credentials: read from environment variables, optionally filled in from a gitignored .env file.

Nothing here ever prints, logs or caches a secret value.
"""
from __future__ import annotations

import os
from pathlib import Path

import requests

from . import config as C

PLACEHOLDERS = {"", "..."}
DEFAULT_MODEL = "claude-sonnet-5-5"


class CredentialError(SystemExit):
    pass


def _usable(value: str | None) -> bool:
    v = (value or "").strip()
    return v not in PLACEHOLDERS and not v.startswith("paste-")


def load_dotenv(path: Path = C.ROOT / ".env") -> None:
    """Copy KEY=VALUE lines into os.environ. A real environment variable wins over the file."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip("\"'")
        if _usable(value) and not _usable(os.environ.get(key)):
            os.environ[key] = value


def model_name() -> str:
    return os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL


def require(name: str) -> str:
    value = os.environ.get(name)
    if not _usable(value):
        raise CredentialError(f"{name} is missing. Set it as an environment variable or add it to .env")
    return value.strip()


def check_github() -> int:
    """Verify GITHUB_TOKEN with GET /rate_limit; return remaining core requests."""
    token = require("GITHUB_TOKEN")
    r = requests.get(f"{C.GITHUB_API}/rate_limit", headers={"Authorization": f"Bearer {token}"}, timeout=30)
    if r.status_code != 200:
        raise CredentialError(f"GITHUB_TOKEN is invalid (GitHub returned HTTP {r.status_code})")
    return r.json()["resources"]["core"]["remaining"]


def check_anthropic() -> str:
    """Verify ANTHROPIC_API_KEY with one tiny call; return the model name used."""
    require("ANTHROPIC_API_KEY")
    import anthropic

    model = model_name()
    try:
        anthropic.Anthropic().messages.create(
            model=model, max_tokens=1, messages=[{"role": "user", "content": "ok"}]
        )
    except anthropic.AnthropicError as e:
        # Report the error class and status only, never request headers.
        status = getattr(e, "status_code", "")
        raise CredentialError(f"ANTHROPIC_API_KEY check failed: {type(e).__name__} {status} (model {model})") from None
    return model


def startup_check(github: bool = False, anthropic: bool = False) -> None:
    """Fail fast, naming the exact credential that is missing or invalid."""
    load_dotenv()
    if github:
        print(f"GITHUB_TOKEN ok ({check_github()} core requests remaining)")
    if anthropic:
        print(f"ANTHROPIC_API_KEY ok (model {check_anthropic()})")
