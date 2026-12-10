"""CSV read/write with stable formatting, so reruns produce byte-identical files."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

LIST_COLUMNS = ("all_hn_ids", "inflation_flags", "key_risks")


def write_table(df: pd.DataFrame, path: Path) -> None:
    out = df.copy()
    for col in LIST_COLUMNS:
        if col in out:
            out[col] = out[col].map(lambda v: ";".join(map(str, v)) if isinstance(v, list) else v)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False, float_format="%.4f", lineterminator="\n", encoding="utf-8")


def read_table(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    for col in LIST_COLUMNS:
        if col in df:
            df[col] = df[col].map(lambda v: str(v).split(";") if isinstance(v, str) and v else [])
    return df
