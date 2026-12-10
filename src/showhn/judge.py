"""LLM interpretation layer. SKELETON — completed in Phase 5.

The LLM receives a dossier (code-computed numbers + README/HN text) and returns schema-validated JSON.
It must never produce or alter numbers.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from . import config as C

SCHEMA = {
    "type": "object",
    "required": ["what_it_is", "problem_solved", "category", "verdict", "rationale",
                 "key_risks", "durability_argument", "llm_confidence"],
    "properties": {
        "what_it_is": {"type": "string", "maxLength": 200},
        "problem_solved": {"type": "string"},
        "category": {"type": "string"},
        "verdict": {"enum": ["genuine", "mixed", "inflated"]},
        "rationale": {"type": "string", "maxLength": 500},
        "key_risks": {"type": "array", "items": {"type": "string"}},
        "durability_argument": {"type": "string"},
        "llm_confidence": {"enum": ["high", "medium", "low"]},
        "disagrees_with_score": {"type": "boolean"},
        "disagreement_reason": {"type": "string"},
    },
    "additionalProperties": False,
}

SYSTEM_PROMPT_PATH = C.ROOT / "prompts" / "judge_system.md"


def dossier_hash(dossier: dict) -> str:
    return hashlib.sha256(json.dumps(dossier, sort_keys=True).encode()).hexdigest()[:20]


def judge_repo(dossier: dict, model: str | None = None) -> dict:
    """TODO(Phase 5): call Anthropic API (temperature 0), validate with jsonschema, retry once, cache by hash,
    then run the numbers-must-appear-in-dossier post-check."""
    import anthropic  # lazy import so offline tests don't need a key
    from jsonschema import validate

    C.LLM_CACHE.mkdir(parents=True, exist_ok=True)
    cache = C.LLM_CACHE / f"{dossier_hash(dossier)}.json"
    if cache.exists():
        return json.loads(cache.read_text())

    client = anthropic.Anthropic()
    model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    msg = client.messages.create(
        model=model,
        max_tokens=800,
        temperature=0,
        system=Path(SYSTEM_PROMPT_PATH).read_text(),
        messages=[{"role": "user", "content": json.dumps(dossier, indent=2)}],
    )
    text = "".join(b.text for b in msg.content if b.type == "text")
    result = json.loads(text[text.index("{"): text.rindex("}") + 1])
    validate(result, SCHEMA)
    cache.write_text(json.dumps(result, indent=2))
    return result
