# Score weight sensitivity

Each component weight is moved by -50% and +50% (others unchanged, then renormalised) and the 199 available repositories are re-ranked.

| Component | Base weight | Change | Spearman vs base | Top-10 overlap |
|---|---|---|---|---|
| sustained_activity | 0.30 | -50% | 0.985 | 10/10 |
| sustained_activity | 0.30 | +50% | 0.994 | 10/10 |
| contributor_breadth | 0.25 | -50% | 0.996 | 10/10 |
| contributor_breadth | 0.25 | +50% | 0.998 | 10/10 |
| outside_engagement | 0.20 | -50% | 0.993 | 10/10 |
| outside_engagement | 0.20 | +50% | 0.995 | 10/10 |
| star_retention | 0.15 | -50% | 0.995 | 10/10 |
| star_retention | 0.15 | +50% | 0.997 | 10/10 |
| hygiene | 0.10 | -50% | 1.000 | 10/10 |
| hygiene | 0.10 | +50% | 1.000 | 10/10 |

Lowest rank correlation: **0.985**. Smallest top-10 overlap: **10/10**.

This tests the weights only. It does not test the choice of signals or thresholds.
