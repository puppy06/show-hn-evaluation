# Show HN Momentum Evaluation

Assesses every Show HN post from **23–29 Nov 2026 (UTC, inclusive)** that links to a GitHub repository and ranks the
repositories by evidence of genuine, durable momentum vs. inflated or short-lived attention.

> Status: scaffold. Sections marked _TODO_ are filled in as the pipeline is completed. See `NEXT_STEPS.md`.

## Quickstart

Requires Python 3.10+, a GitHub token (read access to public repos is enough) and, for the `judge` step only, an Anthropic API key.

**macOS / Linux (bash/zsh)**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
export GITHUB_TOKEN=...
export ANTHROPIC_API_KEY=...
export ANTHROPIC_MODEL=claude-sonnet-5-5   # optional override
pytest -q
python -m showhn.cli all
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -e ".[dev]"
$env:GITHUB_TOKEN = "..."
$env:ANTHROPIC_API_KEY = "..."
$env:ANTHROPIC_MODEL = "claude-sonnet-5-5"   # optional override
pytest -q
python -m showhn.cli all
```

Environment variables last only for the current terminal session. Run steps individually with
`python -m showhn.cli <fetch-hn|fetch-github|signals|score|judge|report>`.

Offline reproduction from the committed raw snapshot: `python -m showhn.cli all --offline` _(TODO)_.

## Pipeline: deterministic code vs LLM

| Step                                                                 | Tool     | Why                                          |
| -------------------------------------------------------------------- | -------- | -------------------------------------------- |
| Enumerate Show HN posts in window (Algolia, time-sliced)             | **Code** | Must be exact and complete                   |
| Identify GitHub links, normalize, de-duplicate, match repo ↔ HN post | **Code** | Exact matching; no estimates                 |
| GitHub metadata, commits, contributors, stargazer timeline           | **Code** | API facts                                    |
| Signals (spike share, retention, outside contributors, …) and score  | **Code** | Reproducible, auditable numbers              |
| Characterize what a project is and the problem it solves             | **LLM**  | Unstructured README/HN text                  |
| Judge whether attention looks like adoption; write rationale         | **LLM**  | Interpretation, given code-computed evidence |
| Numeric validation of LLM output                                     | **Code** | LLM may not introduce numbers                |

## Assumptions

_TODO — mirror the list in CLAUDE.md once confirmed (window in UTC, link rule, dedupe key, snapshot timestamp, star sampling)._

## Funnel

_TODO — total Show HN → GitHub-linked → de-duplicated → assessed._

## Method

_TODO — signals, scoring, sensitivity, LLM adjustment, confidence._

## Limitations

_TODO_

## Outputs

- `outputs/ranked_assessment.md` / `.csv` — ranked assessment
- `outputs/memo.md` — one-page analysis
- `outputs/run_manifest.json` — snapshot time, versions, counts
