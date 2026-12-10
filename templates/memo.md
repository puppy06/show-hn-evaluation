# Which Show HN attention misleads, and how to tell

{n_assessed} GitHub-linked Show HN launches from 23–29 November 2026, measured about two weeks later.

## (a) The most misleading launch: Brickie (`hatchet-dev/brickie`)

By attention, Brickie looks like a breakout. Its post drew **{pick_points} HN points and {pick_comments} comments**; the median launch here got {median_points} points, and only {n_louder} repositories got more. It then gained {pick_stars} stars, {pick_stars_48h} of them ({pick_spike_pct}%) in the first 48 hours. It comes from an established team and arrived with {pick_commits_before} commits and {pick_releases} releases behind it.

Then very little happened. In the {pick_days} days after the post:

- commits: **{pick_commits_after}** (a README rewrite), against a median of {median_commits} across all launches
- commits after the first 48 hours: **{pick_commits_48h}**
- people outside the team opening an issue or pull request: **{pick_outside}**
- new releases: **{pick_releases_after}**

Anyone screening on points or stars would shortlist it, yet nothing public shows that anyone has started using it.

**How strong is this? Moderate.** Stars still arrive at about {pick_rate} a day, commenters asked serious questions, infrastructure is adopted slowly, and work may be happening somewhere the default branch does not show. The claim is that its launch attention does not indicate momentum, not that the project is bad. The runner-up, `lip-dictation`, has the same shape: {second_stars} new stars, {second_outside} outsiders, {second_commits_48h} commits after 48 hours.

## (b) How the method separates signal from noise

1. **Measure what happens after the launch.** HN points, comments and total stars are left out of the score entirely.
2. **Split spike from retention.** The first 48 hours are separated from what continued afterwards.
3. **Require independent kinds of evidence.** Continuing development, multiple authors, outside issues and pull requests, and stars that keep arriving are scored separately, so one big number cannot carry a repository. Bots and the core team never count as outsiders.
4. **Apply hard rules to clear cases.** A loud launch with no outsiders and no later commits is marked inflated, whatever a model thinks.
5. **Use a language model only to interpret.** It reads what the code cannot, such as that a tutorial repository's flood of pull requests is the exercise itself rather than adoption. It computes nothing and can move a score only slightly.

The test cuts both ways. The loudest launch, `f-ck_data_brokers` ({loud_points} points), holds up: {loud_outside} outsiders opened issues or pull requests. Rusty Teams drew only {quiet_points} points, yet {quiet_outside} outsiders engaged and {quiet_merged} of their pull requests were merged.

**Limits:** two weeks is short; an initial screen favours visible projects; and the busiest repositories have no launch-day star data.
