"""Minimise API responses before they are cached and committed.

Drops personal e-mail addresses and bulky link fields, and redacts anything shaped like a credential
that a third party may have pasted into a README, issue or commit message.
"""
from __future__ import annotations

import re

DROP_KEYS = {"email", "gravatar_id", "node_id", "url", "_links", "permissions", "temp_clone_token"}
KEEP_URL_KEYS = {"html_url", "issue_url", "mirror_url"}
LONG_TEXT_KEYS = {"body": 600, "message": 600}

_SECRET = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{20,}|sk-ant-[A-Za-z0-9_-]{10,}"
    r"|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"
)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def redact(text: str) -> str:
    return _EMAIL.sub("[email]", _SECRET.sub("[redacted]", text))


def slim(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in DROP_KEYS or (k.endswith("_url") and k not in KEEP_URL_KEYS):
                continue
            if k in LONG_TEXT_KEYS and isinstance(v, str):
                v = v[: LONG_TEXT_KEYS[k]]
            out[k] = slim(v)
        return out
    if isinstance(obj, list):
        return [slim(v) for v in obj]
    if isinstance(obj, str):
        return redact(obj)
    return obj
