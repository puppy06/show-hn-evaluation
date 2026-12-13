# Show HN Momentum Evaluation

Assesses the Show HN posts of **23–29 November 2026 (UTC, inclusive)** that link to a GitHub repository, and ranks the
repositories by evidence of genuine, durable momentum versus inflated or short-lived attention.

**Start here:** [one-page memo](outputs/memo.md) · [ranked assessment](outputs/ranked_assessment.md)
([CSV](outputs/ranked_assessment.csv)) · [weight sensitivity](outputs/sensitivity.md) ·
[run manifest](outputs/run_manifest.json)

## Funnel

| Stage | Count |
|---|---|
| Show HN posts in the window | 1,028 |
| Posts linking to a GitHub repository (323 via `url`, 4 via post text) | 327 |
| Unique repositories (de-duplicated by GitHub repository id) | 325 |
| Assessed after the initial screen | 200 |
| …of which deleted or private by the snapshot | 1 |

Result: **27 genuine, 112 mixed, 60 inflated, 1 unverifiable.** Confidence is mostly medium (170), with 29 low and
only 1 high: about two weeks of history does not support more.

## Quickstart

Requires Python 3.10+.

**Reproduce the committed results offline (no keys, no network):**

```bash
pip install -e ".[dev]"
python -m showhn.cli all --offline
python scripts/check_memo.py
pytest -q
```

This rebuilds every file in `data/` and `outputs/` from the cached API responses in `data/raw/` and the cached model
calls in `data/llm_cache/`. Only `run_manifest.json` should differ (it records your Python, package versions and
commit).

**Run against the live APIs** needs a GitHub token (read access to public repositories is enough) and an Anthropic API
key. Cached responses are reused, so delete `data/raw/` and `data/llm_cache/` for a completely fresh snapshot.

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

The keys can also go in a `.env` file (gitignored; see `.env.example`). Environment variables take precedence.
Steps can be run one at a time: `python -m showhn.cli <fetch-hn|fetch-github|signals|score|judge|report>`.

## Deterministic code vs LLM

Anything that must be exact is code. The model only interprets text, receives numbers as input, and may not produce
one.

| Pipeline step | Kind | Why |
|---|---|---|
| Enumerate Show HN posts (Algolia, 6-hour slices, split at the 1,000-hit cap) | DETERMINISTIC | Must be complete and exact |
| Cross-check 20 posts against the official HN API | DETERMINISTIC | Independent verification |
| Parse GitHub URLs, apply the inclusion rule, log every exclusion | DETERMINISTIC | A fixed rule, auditable |
| De-duplicate and match repository ↔ HN post | DETERMINISTIC | Identity is a lookup, not a judgment |
| Fetch metadata, commits, contributors, events, issues, releases, README | DETERMINISTIC | API facts |
| Initial screen to 200 | DETERMINISTIC | Reproducible cut |
| Signals (spike share, retention, outsiders, …) | DETERMINISTIC | Numbers must be reproducible |
| Momentum score, inflation flags, confidence, sensitivity | DETERMINISTIC | Numbers must be reproducible |
| Assemble and round the per-repository dossier | DETERMINISTIC | The model sees only computed figures |
| Say what each project is, what problem it solves, its category | LLM | Needs reading unstructured text |
| Judge whether activity reflects adoption; write rationale and risks | LLM | Interpretation, e.g. spotting that pull requests are a tutorial exercise |
| Validate model output (JSON schema, word limit, every number present in the dossier) | DETERMINISTIC | The model is not trusted with figures |
| Final verdict precedence, bounded adjustment, ranking | DETERMINISTIC | The model cannot override hard rules |
| Fill the memo's figures and verify them | DETERMINISTIC | No hand-typed numbers |
| Memo prose | Written once, as a template | Argument is authored; figures are injected by code |

**Which launches the memo discusses is an authored judgment, not computed.** The repositories named in
`src/showhn/memo.py` (the "most misleading" launch, the runner-up and the two counterexamples) were chosen when the
memo was written. Code verifies them but does not choose them: `report` fails unless `attention_gap()` still ranks
the two main picks first and second, and unless the loudest launch is still the named counterexample. If the data
stopped supporting the choice, the memo would not be published. Running on a different window means rewriting
`templates/memo.md`.

## Assumptions

- **Window:** `2026-11-23T00:00:00Z <= created_at < 2026-11-30T00:00:00Z`.
- **Show HN:** posts carrying Algolia's `show_hn` tag. Every one had a title starting "Show HN".
- **GitHub link:** the post's `url` is `github.com/<owner>/<repo>`, including subpaths and `.git`. If `url` is empty,
  the first repository link in the post text counts and is marked `link_source="story_text"`. A text link on a post
  whose `url` points elsewhere does not count. Gists, `github.io` pages and user or organisation pages are excluded.
  All 78 excluded links are listed with reasons in `data/excluded_github_like.json`.
- **Duplicates:** merged by GitHub numeric id. The earliest post is primary and sets launch time.
- **Snapshot:** all GitHub data is as of `2026-12-10T16:53:24Z`, 11–18 days after each post. HN points and comments
  are as of `2026-12-10T16:47:21Z`.
- **Bots** (`[bot]` accounts and known automation logins) never count as authors or outsiders.
- **Outsider:** not the repository owner, not the top contributor, not anyone who committed in the 7 days before the
  post, and not marked owner, member or collaborator by GitHub.

## Method

### Initial screen

325 repositories exceed the 200 limit. Each is ranked by percentile on four cheap measures (HN points, HN comments,
stars, forks) and kept for its **best** one, so that loud launches (needed to find inflated attention) and quietly
forked or starred projects both survive. The 125 cut are in `data/screened_out.json`.

### Signals

Measured from the post time T, using actual elapsed days:

- **Attention:** HN points, comments, comments per point, post hour, number of Show HN posts.
- **Stars:** new since T, first 48 hours, days 3–14, share in the first 48 hours, daily rate afterwards.
- **Development:** commits and distinct authors after T, commits and active days after the first 48 hours, commits
  before T, single-commit-dump flag.
- **People:** contributors, outsiders with commits, outsiders opening issues or pull requests, merged outsider pull
  requests, maintainer response rate and time, top-contributor share.
- **Hygiene and context:** licence, README length, releases, tags, topics, language, fork or archived, repository age
  at T, stars per fork and per contributor.

### Momentum score (0–100)

Each component is a percentile within the cohort; zero activity scores zero. Attention (HN points, comments, total
stars) is deliberately left out.

| Component | Weight | Built from |
|---|---|---|
| Sustained activity | 0.30 | commits and active days after the first 48 hours |
| Contributor breadth | 0.25 | commit authors and outside committers after T |
| Outside engagement | 0.20 | outsiders opening issues or pull requests; new forks per day |
| Star retention | 0.15 | stars per day after 48 hours; share of stars *not* in the spike (needs 10+ stars) |
| Hygiene | 0.10 | licence, README, releases or tags, topics, description |

Moving any weight by ±50% keeps the rank correlation at or above 0.985 and leaves the top 10 unchanged
([details](outputs/sensitivity.md)).

### Inflation flags

**Hard flags** force the verdict to "inflated": `spike_then_silence` (20+ new stars, over 80% in 48 hours, no later
commits), `attention_without_adoption` (50+ HN points or new stars, no outsiders, no later commits),
`single_commit_dump`, `old_repo_no_new_activity`, `fork_or_archived`. An unavailable repository is "unverifiable".
Informational flags: `no_post_launch_commits`, `stars_without_forks_or_users`, `old_project_repost`, `curated_list`.
Thresholds are in `src/showhn/config.py`.

### LLM judgment

For each repository the model (`claude-sonnet-5-5`) gets the computed signals plus, fenced off as untrusted data, the
README excerpt, up to 15 HN comments, recent commit messages and outside issue titles. It returns schema-validated
JSON: what it is, problem solved, category, verdict, rationale (60 words at most), risks, durability, confidence and
whether it disagrees with the score ([prompt](prompts/judge_system.md)).

- Any number in its text must appear in the dossier. Five answers failed this on the first try and passed on retry.
- The model declined one repository (a script obfuscator). Its verdict comes from the signals alone, at low
  confidence.
- This model does not accept a temperature setting, so live reruns can word things differently. The cache in
  `data/llm_cache/` is what makes results reproducible; each entry holds the full request and response.

### Final rank

```
final_score = momentum_score + 10 × direction × weight          (clamped to 0–100)
direction   = +1 genuine, 0 mixed, -1 inflated
weight      = 1.0 high, 0.7 medium, 0.4 low model confidence
```

A hard-flagged repository can only be moved down, and its verdict is "inflated" whatever the model said. Published
confidence is the lower of the model's and the measured one.

### Where the model and the score disagreed

They broadly agree: no repository the model called inflated scores above 32, and none it called genuine scores below
58. The notable gaps:

| Case | Who is right, and what changed |
|---|---|
| `firstcontributions/first-contributions`: score 87, model "mixed" | **Model.** Hundreds of outside pull requests are the tutorial exercise itself. No score change; code cannot know this. |
| `Stellenbosch-Technologies/rhebok`: model claimed its outsiders were bots | **Score.** The outsiders are real. The claim came from a defect: the issue titles shown to the model included bot and maintainer items. Fixed; the verdict became "genuine". |
| High scorers with one outsider and heavy solo commits (e.g. `MacroMag-os`, `Satwik-P28/Atlas`) | **Mostly the model.** Because most repositories have no outsiders, a single one earns a large percentile jump. Left as is and listed below as a limitation. |
| Near-zero scorers called "mixed" (`gwf/x2c`, `francescor/oscura-atti`) | **Both.** No momentum, but no inflated attention either; they stay near the bottom. |

## Limitations

- **Star timing is partial.** GitHub no longer lets anyone but collaborators list a repository's stargazers (HTTP 403),
  so star times come from the repository events feed, which holds at most 300 events and about 30 days. 170
  repositories have complete post-launch history; for 29 busy ones only the recent daily rate is known and the launch
  spike is left blank. Unstars are not visible.
- **Snapshot drift.** Live numbers have moved since the snapshot; the committed raw data is the reference.
- **Short window.** 11–18 days cannot show durability, only early follow-through.
- **Screen bias.** The initial screen uses attention and popularity, so a quietly active repository with no stars,
  forks or discussion could be among the 125 cut.
- **Algolia coverage.** Posts missing the `show_hn` tag, removed, or not indexed are not seen.
- **Link rule.** Projects that posted a homepage and mentioned GitHub only in text are excluded (listed in the audit).
- **Default branch only.** Work on other branches or private forks is invisible. One repository's commit list and four
  issue lists hit the page cap, so those counts are lower bounds.
- **The score is gameable at small numbers.** One outsider moves a repository far up, and heavy solo (possibly
  automated) committing counts as sustained activity.
- **Heuristic core team.** An organisation member with private membership who first commits after launch looks like an
  outsider.
- **Model judgment** is a reading of README and comments, which authors control.

## Layout

```
src/showhn/       hn, repo_urls, dedupe, github_api, collect, stars, screen, signals, score,
                  dossier, judge, rank, report, memo, cli
prompts/          model instructions
templates/        memo prose (figures are placeholders)
scripts/          check_memo.py
data/raw/         cached API responses (author e-mails stripped, secret-shaped strings redacted)
data/llm_cache/   cached model calls
data/             funnel.json, window_repos.json, repos.json, signals.csv, scored.csv, judgments.json
outputs/          the deliverables
tests/            offline pytest suite
```
