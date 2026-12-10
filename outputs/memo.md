# Which Show HN attention misleads, and how to tell

200 GitHub-linked Show HN launches from 23–29 November 2026, measured about two weeks later.

## (a) The most misleading launch: Brickie (`hatchet-dev/brickie`)

By attention, Brickie looks like a breakout. Its post drew **35 HN points and 13 comments**; the median launch here got 2 points, and only 6 repositories got more. It then gained 68 stars, 53 of them (78%) in the first 48 hours. It comes from an established team and arrived with 67 commits and 10 releases behind it.

Then very little happened. In the 16 days after the post:

- commits: **1** (a README rewrite), against a median of 10 across all launches
- commits after the first 48 hours: **0**
- people outside the team opening an issue or pull request: **0**
- new releases: **0**

Anyone screening on points or stars would shortlist it, yet nothing public shows that anyone has started using it.

**How strong is this? Moderate.** Stars still arrive at about 1.1 a day, commenters asked serious questions, infrastructure is adopted slowly, and work may be happening somewhere the default branch does not show. The claim is that its launch attention does not indicate momentum, not that the project is bad. The runner-up, `lip-dictation`, has the same shape: 50 new stars, 0 outsiders, 0 commits after 48 hours.

## (b) How the method separates signal from noise

1. **Measure what happens after the launch.** HN points, comments and total stars are left out of the score entirely.
2. **Split spike from retention.** The first 48 hours are separated from what continued afterwards.
3. **Require independent kinds of evidence.** Continuing development, multiple authors, outside issues and pull requests, and stars that keep arriving are scored separately, so one big number cannot carry a repository. Bots and the core team never count as outsiders.
4. **Apply hard rules to clear cases.** A loud launch with no outsiders and no later commits is marked inflated, whatever a model thinks.
5. **Use a language model only to interpret.** It reads what the code cannot, such as that a tutorial repository's flood of pull requests is the exercise itself rather than adoption. It computes nothing and can move a score only slightly.

The test cuts both ways. The loudest launch, `f-ck_data_brokers` (262 points), holds up: 47 outsiders opened issues or pull requests. Rusty Teams drew only 8 points, yet 60 outsiders engaged and 119 of their pull requests were merged.

**Limits:** two weeks is short; an initial screen favours visible projects; and the busiest repositories have no launch-day star data.
