"""Batch-load the government ISBN CSV with publisher/category filters.

Usage:
    uv run python scripts/load_gov_csv.py [--resolve] [path/to/isbn.csv]

Default CSV path: data/202603_isbn.csv
--resolve: run the live resolver on each loaded edition (slow; hits external APIs)
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlmodel import Session

from app.core.database import engine
from app.services.loader import load_isbn_csv

DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "202603_isbn.csv"

# Publishers confirmed present in 202603_isbn.csv (substring match against 出版機構).
PUBLISHERS: set[str] = {
    "天下",      # 遠見天下文化
    "時報",      # 時報文化
    "采實",      # 采實文化
    "遠流",
    "三采",      # 三采文化
    "商周",
    "高寶",      # 高寶國際
    "大是",      # 大是文化
    "野人",      # 野人文化
    "大牌",
    "聯經",
    "圓神",
    "先覺",
    "大塊",
    "方智",
    "究竟",
    "平安",      # 平安文化
    "親子天下",
}

# Categories confirmed present in 202603_isbn.csv (substring match against 建議上架分類).
# Note: CSV uses "商業與管理", not "商業理財".
CATEGORIES: set[str] = {
    "商業",      # 商業與管理
    "心理勵志",
    "社會科學",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Load government ISBN CSV with filters.")
    parser.add_argument("csv_path", nargs="?", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--resolve", action="store_true", help="Run live resolver on each edition")
    args = parser.parse_args()

    if not args.csv_path.exists():
        print(f"CSV not found: {args.csv_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Loading: {args.csv_path}")
    print(f"Publishers filter: {sorted(PUBLISHERS)}")
    print(f"Categories filter: {sorted(CATEGORIES)}")
    print(f"Resolve: {args.resolve}")
    print()

    with Session(engine) as session:
        counts = load_isbn_csv(
            session,
            str(args.csv_path),
            publishers=PUBLISHERS,
            categories=CATEGORIES,
            resolve=args.resolve,
            delay=1.0 if args.resolve else 0.0,
        )

    print("Done.")
    print(f"  loaded:      {counts['loaded']}")
    print(f"  resolved:    {counts['resolved']}")
    print(f"  no_match:    {counts['no_match']}")
    print(f"  skipped_dup: {counts['skipped_dup']}")
    print(f"  errors:      {counts['errors']}")


if __name__ == "__main__":
    main()
