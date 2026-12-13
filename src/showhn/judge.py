"""LLM interpretation layer.

The model receives a dossier (code-computed numbers plus README/HN text) and returns schema-validated
JSON. It must never produce or alter a number: a post-check rejects numbers absent from the dossier.
Every call is cached in data/llm_cache/ with its request, so reruns need no API access.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from jsonschema import ValidationError, validate

from . import config as C
from .env import model_name
from .http_cache import OfflineMiss, now_iso, read_json, write_json

CATEGORIES = [
    "developer tool", "AI/agent tooling", "infrastructure or library", "end-user application",
    "research code", "content or curated list", "demo or experiment", "other",
]
LEVELS = ["high", "medium", "low"]
VERDICTS = ["genuine", "mixed", "inflated"]
MAX_RATIONALE_WORDS = 60
MAX_TOKENS = 1500
# Free-text fields that may quote numbers and are therefore checked against the dossier.
CHECKED_FIELDS = ("what_it_is", "problem_solved", "rationale", "durability_argument", "disagreement_reason")

_STRING = {"type": "string"}
SCHEMA = {
    "type": "object",
    "properties": {
        "what_it_is": _STRING,
        "problem_solved": _STRING,
        "category": {"type": "string", "enum": CATEGORIES},
        "verdict": {"type": "string", "enum": VERDICTS},
        "rationale": _STRING,
        "key_risks": {"type": "array", "items": _STRING},
        "durability_argument": _STRING,
        "llm_confidence": {"type": "string", "enum": LEVELS},
        "disagrees_with_score": {"type": "boolean"},
        "disagreement_reason": _STRING,
    },
    "additionalProperties": False,
}
SCHEMA["required"] = list(SCHEMA["properties"])

SYSTEM_PROMPT_PATH = C.ROOT / "prompts" / "judge_system.md"

# A number in model output: not glued to a letter on the left (so "GPT-4" or "v2" are names, not figures).
_OUTPUT_NUMBER = re.compile(r"(?<![A-Za-z_\d.])(?<![A-Za-z]-)\d+(?:,\d{3})*(?:\.\d+)?")
_ANY_NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def system_prompt() -> str:
    return Path(SYSTEM_PROMPT_PATH).read_text(encoding="utf-8")


def user_message(dossier: dict) -> str:
    def block(obj) -> str:
        # Escape "<" so repository text cannot close its own fence.
        return json.dumps(obj, indent=1, ensure_ascii=False).replace("<", "\\u003c")

    return (f"Repository: {dossier['repo']}\n\n<signals>\n{block(dossier['signals'])}\n</signals>\n\n"
            f"<untrusted_text>\n{block(dossier['untrusted_text'])}\n</untrusted_text>")


def dossier_hash(dossier: dict, model: str | None = None, prompt: str = "") -> str:
    key = json.dumps([dossier, model, prompt, SCHEMA], sort_keys=True)
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def _values(pattern: re.Pattern, text: str) -> set[float]:
    return {float(m.replace(",", "")) for m in pattern.findall(text)}


def unsupported_numbers(text: str, dossier: dict) -> list[str]:
    """Numbers written in `text` that do not appear anywhere in the dossier."""
    allowed = _values(_ANY_NUMBER, json.dumps(dossier, ensure_ascii=False))
    return [m for m in _OUTPUT_NUMBER.findall(text) if float(m.replace(",", "")) not in allowed]


def check_numbers(result: dict, dossier: dict) -> list[str]:
    texts = [result[f] for f in CHECKED_FIELDS] + result["key_risks"]
    return sorted({n for t in texts for n in unsupported_numbers(t, dossier)})


def strip_unsupported(result: dict, dossier: dict) -> dict:
    """Last resort: drop every sentence that quotes a number the dossier does not contain."""

    def clean(text: str) -> str:
        kept = [s for s in re.split(r"(?<=[.!?;])\s+", text) if not unsupported_numbers(s, dossier)]
        return " ".join(kept) or "[removed: quoted a figure not in the data]"

    out = {**result, **{f: clean(result[f]) if result[f] else "" for f in CHECKED_FIELDS}}
    out["key_risks"] = [r for r in result["key_risks"] if not unsupported_numbers(r, dossier)]
    return out


def parse_result(text: str) -> dict:
    result = json.loads(text[text.index("{"): text.rindex("}") + 1])
    validate(result, SCHEMA)
    return result


def problems_with(result: dict, dossier: dict) -> list[str]:
    problems = []
    words = len(result["rationale"].split())
    if words > MAX_RATIONALE_WORDS:
        problems.append(f"rationale has {words} words; the limit is {MAX_RATIONALE_WORDS}")
    bad = check_numbers(result, dossier)
    if bad:
        problems.append(f"these numbers are not in the dossier: {', '.join(bad)}. Quote exactly or use words")
    return problems


def call_model(client, model: str, system: str, messages: list[dict]) -> tuple[str, dict]:
    msg = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=messages,
        thinking={"type": "between_tools"},  # no extended thinking
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )
    text = "".join(b.text for b in msg.content if b.type == "text")
    usage = {"input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens,
             "stop_reason": msg.stop_reason}
    return text, usage


def judge_repo(dossier: dict, client=None, model: str | None = None, offline: bool = False,
               cache_dir: Path = C.LLM_CACHE) -> dict:
    """Return the cache record for one dossier, calling the model (at most twice) if needed.

    record['result'] is the validated output; record['number_check'] is 'clean', 'fixed_on_retry'
    or 'sentences_removed'. record['result'] is None if both attempts were unusable.
    """
    model = model or model_name()
    system = system_prompt()
    path = cache_dir / f"{dossier_hash(dossier, model, system)}.json"
    if path.exists():
        return read_json(path)
    if offline:
        raise OfflineMiss(f"offline and no cached judgment for {dossier['repo']}")
    messages = [{"role": "user", "content": user_message(dossier)}]
    attempts, result, first_bad_numbers = [], None, []
    number_check = "clean"
    for attempt in range(2):
        text, usage = call_model(client, model, system, messages)
        parsed = None
        try:
            parsed = parse_result(text)
            problems = problems_with(parsed, dossier)
        except (ValueError, ValidationError) as e:
            problems = [f"invalid output: {str(e)[:200]}"]
        attempts.append({"response": text, "usage": usage, "problems": problems})
        if not problems:
            result = parsed
            break
        if attempt == 0:
            first_bad_numbers = check_numbers(parsed, dossier) if parsed else []
            messages += [{"role": "assistant", "content": text or "{}"},
                         {"role": "user", "content": "Revise your JSON. Problems: " + "; ".join(problems)}]
        elif parsed:
            # A malformed or unusable second response must not leave a first-attempt result behind.
            if check_numbers(parsed, dossier):
                result = strip_unsupported(parsed, dossier)
                number_check = "sentences_removed"
            else:
                result = None
    if number_check == "clean":
        number_check = "fixed_on_retry" if first_bad_numbers else "clean"
    if result and check_numbers(result, dossier):
        result = strip_unsupported(result, dossier)
        number_check = "sentences_removed"
    record = {"repo": dossier["repo"], "model": model, "requested_at": now_iso(),
              "system_prompt_sha": hashlib.sha256(system.encode()).hexdigest()[:12],
              "dossier": dossier, "attempts": attempts, "number_check": number_check, "result": result}
    write_json(path, record)
    return record
