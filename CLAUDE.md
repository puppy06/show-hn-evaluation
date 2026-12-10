# CLAUDE.md — Show HN Momentum Screen

## What this project is
A pipeline that takes every "Show HN" post submitted to Hacker News between **23–29 November 2026 inclusive**
that links to a GitHub repository, de-duplicates by repository, and judges which repos show *genuine,
durable momentum* versus *inflated or short-lived attention*. Typically ~40–90 repos. If the window is
unusually large, narrow to the top ~200 by an initial screen and document how and why.

## Outputs
1. **Code** — retrieves the window, identifies and de-duplicates GitHub-linked Show HN posts, computes momentum/quality signals per repo.
2. **Ranked assessment** (`outputs/ranked_assessment.md` + `.csv`) — every repo ranked, each with: concise description,
   signals measured, verdict (genuine vs inflated) with rationale, and a confidence level.
3. **Memo** (`outputs/memo.md`, **one page max**) — (a) the launch whose attention is *most misleading* as a momentum
   indicator and why; (b) how the method separates signal from noise.
4. **README.md** — how to run, assumptions, and an explicit table of where an LLM is used vs deterministic code, and why.

## Design principles (the quality bar)
1. **Public APIs, used properly.** HN Algolia (and Firebase for cross-checks) plus the GitHub REST API; cached, rate-limit aware, paginated, with graceful handling of missing/removed repos.
2. **Structure the unstructured.** READMEs, HN titles and comments, and commit messages become structured, schema-validated records. The pipeline must handle the whole window's volume without manual steps.
3. **LLMs for interpretation only.** Use a model to characterize what a project is, what problem it solves, and whether its attention looks like adoption. Never for anything that must be exact.
4. **Deterministic code for anything that must be exact.** API calls, window enumeration, URL parsing, de-duplication, repo↔post matching, and every computed number.
5. **Judgment is the point.** The hardest and most valuable part is separating durable signal from launch-day noise. Every verdict needs a substantiated rationale built on measured evidence, counter-evidence considered, and honest confidence.
6. **Clear and reproducible.** Anyone should be able to rerun the pipeline from the committed raw snapshot and get the same outputs; assumptions are stated, not implied.

## THE core rule: deterministic code vs LLM
- **Deterministic code (never an LLM estimate):** API calls, enumerating the window, URL parsing, de-duplication,
  matching a repo to its HN post, every number (stars, forks, contributors, commit counts, ages, velocities, ratios, scores, ranks).
- **LLM (interpretation only):** characterizing what a project is and what problem it solves, reading README/HN comments,
  judging whether attention reflects real adoption, writing rationale text. The LLM receives numbers as *input*, and must
  never output or alter a number. Validate LLM output against a JSON schema; reject/retry on malformed output.
- If you are about to have a model produce a figure, stop and compute it in code instead.
- Every LLM call is cached on disk (`data/llm_cache/`) and logged so results are reproducible and auditable.

## Assumptions to follow (state them in README)
- Window = `2026-11-23T00:00:00Z` ≤ created_at < `2026-11-30T00:00:00Z` (UTC). Constants live in `src/showhn/config.py`.
- "Links to a GitHub repository" = the post's `url` field points to `github.com/<owner>/<repo>` (incl. subpaths like /tree, /blob, /releases, `.git`).
  Posts whose `url` is null but whose `story_text` contains a repo link are a *secondary* source: include but flag `link_source="story_text"`.
  Exclude gists, github.io pages, orgs/users with no repo, `/sponsors`, `/topics`, etc.
- Dedupe key = GitHub repo **numeric id** (resolves renames/transfers/case); fall back to lowercase `owner/repo`. Keep the earliest post as primary,
  retain all post ids, use the primary post for launch-time comparisons.
- All GitHub data is a **snapshot** taken at one timestamp (`SNAPSHOT_TS`, recorded in outputs). Raw API responses are committed under `data/raw/`
  so results reproduce even though live numbers drift.
- Momentum is judged from *post-launch* behavior (days since launch), not long-run popularity — the window is only ~11–17 days old at snapshot.

## Pitfalls to remember
- Algolia returns max 1000 hits per query → slice the window by time and split recursively when `nbHits >= 1000`.
- Algolia `url` can be null for text posts; `points`/`num_comments` are as of the *query* time, so record query time.
- Use the Algolia `tags=show_hn` filter AND sanity-check that titles start with "Show HN" (log mismatches, don't silently drop).
- GitHub REST: authenticated = 5000 req/hr; unauthenticated = 60 → require `GITHUB_TOKEN`. Respect `X-RateLimit-Remaining/Reset`, retry on 403/429/5xx with backoff.
  `/stats/*` endpoints return 202 while computing — retry. Prefer `GET /repos/{o}/{r}/commits?since=` over stats endpoints where possible.
- Star timeline: `Accept: application/vnd.github.star+json` returns `starred_at`. Pagination is 100/page; for repos with >~3000 stars sample pages
  (first, last, evenly spaced) and document the approximation — everything else stays exact.
- Repos can be deleted/private/archived by snapshot time → record `status="unavailable"`, keep in ranking as low-confidence, never crash.
- Forks, mirrors, awesome-lists, and org-page links are common false positives — flag them.
- A repo created long before the post (old project reposted) is different from a fresh launch; compute and surface `repo_age_at_post_days`.
- Bots (dependabot, github-actions, `[bot]` suffix) must be excluded from contributor/commit-author counts.

## Signals to compute (all deterministic, per repo, relative to primary HN post time T)
- HN: points, comments, comments/points, post hour, number of Show HN posts for the same repo.
- Stars: total, stars in first 48h after T, stars days 3–14, **spike share** = first-48h / total-since-T, post-spike daily rate, stars/HN-point.
- Commits: count + distinct non-bot authors in [T, snapshot], active days, commits before T (pre-launch history depth), single-commit-dump flag.
- Contributors: total, **outside** contributors (non-owner) with commits after T, top-contributor share (bus factor).
- Issues/PRs from non-owners after T; maintainer response rate/latency (if cheap).
- Hygiene: license, README length, releases/tags, topics, language, archived/fork flags, repo age at T.
- Inflation ratios: stars-to-forks, stars-to-contributors, HN points vs post-launch commits.

## Repo layout
```
src/showhn/   config.py hn.py repo_urls.py dedupe.py github_api.py signals.py score.py judge.py report.py cli.py
prompts/      judge_system.md          # LLM system prompt + output schema
tests/        pytest, must pass offline (fixtures, no network)
data/raw/     cached API responses (committed for reproducibility)
data/llm_cache/  cached LLM calls
outputs/      ranked_assessment.{md,csv}, memo.md, run_manifest.json
```

## Commands
```
pip install -e ".[dev]"
export GITHUB_TOKEN=...  ANTHROPIC_API_KEY=...
python -m showhn.cli fetch-hn        # window -> data/raw/hn_posts.json, data/window_repos.json
python -m showhn.cli fetch-github    # per-repo snapshots -> data/raw/gh/
python -m showhn.cli signals         # -> data/signals.csv
python -m showhn.cli score           # -> data/scored.csv
python -m showhn.cli judge           # LLM verdicts -> data/judgments.json
python -m showhn.cli report          # -> outputs/*
pytest -q
```

## Working style for Claude in this repo
- Plan first, then implement one phase at a time. Run `pytest` after each phase; commit after each green phase.
- Keep functions small and pure where possible; I/O at the edges; every network call goes through the cached client.
- Never hardcode a number into outputs. Never edit files in `data/raw/` by hand.
- Write for a reader with ten minutes: concise README, clear tables, honest limitations section.
- Be honest about uncertainty; low confidence is an acceptable answer, fabricated confidence is not.
- Do not commit tokens. `.env` is gitignored.
- Do not push, email, or publish anything without my explicit say-so.
