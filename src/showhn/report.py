"""Write outputs/ranked_assessment.{md,csv} and run_manifest.json. SKELETON — completed in Phase 6/7."""
from __future__ import annotations

import pandas as pd

from . import config as C


def write_csv(df: pd.DataFrame) -> None:
    C.OUT.mkdir(exist_ok=True)
    df.to_csv(C.OUT / "ranked_assessment.csv", index=False)


# TODO(Phase 6): markdown table (rank, repo+HN links, description, key signals, verdict, rationale, confidence),
# memo number verification script, run_manifest.json.
