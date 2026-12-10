"""Fail if any number in outputs/memo.md does not match data/signals.csv.

Usage: python scripts/check_memo.py
"""
import sys

from showhn import config as C
from showhn.memo import check, word_count
from showhn.tables import read_table


def main() -> int:
    memo = (C.OUT / "memo.md").read_text(encoding="utf-8")
    problems = check(memo, read_table(C.DATA / "signals.csv"), read_table(C.DATA / "scored.csv"))
    for p in problems:
        print(f"FAIL: {p}")
    if not problems:
        print(f"memo ok: all figures match signals.csv ({word_count(memo)} words)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
