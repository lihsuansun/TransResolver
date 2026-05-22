#!/usr/bin/env python
"""Run the accuracy harness against the hand-curated test_set.

Usage:
    uv run python scripts/run_harness.py
    uv run python scripts/run_harness.py --test-set path/to/test_set.csv
    uv run python scripts/run_harness.py --threshold 0.4

Calls the real OpenLibrary API — requires internet. Prints per-row results
and a summary table so you can see where the resolver is right or wrong.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.harness import run_harness


def main() -> None:
    parser = argparse.ArgumentParser(description="Run resolver accuracy harness")
    parser.add_argument(
        "--test-set",
        default="data/test_set.csv",
        help="Path to the curated test_set CSV (default: data/test_set.csv)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.5,
        help="Confidence threshold for resolver (default: 0.5)",
    )
    args = parser.parse_args()

    print(f"Running harness on: {args.test_set}")
    print(f"Confidence threshold: {args.threshold}\n")

    result = run_harness(args.test_set, confidence_threshold=args.threshold)

    # Per-row detail
    for row in result.rows:
        icon = "✓" if row.matched else ("✗" if row.best_title else "—")
        conf = f"{row.best_confidence:.2f}" if row.best_confidence is not None else " n/a"
        got = row.best_title or "(no match)"
        print(f"  [{icon}] {row.zh_title}")
        print(f"       expected : {row.expected_title}")
        print(f"       got      : {got}  (conf={conf})")
        print()

    print("─" * 60)
    print(result.summary())


if __name__ == "__main__":
    main()
