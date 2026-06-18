#!/usr/bin/env python3
"""Keyword list helper.

This placeholder keeps the project structure ready for future keyword research
automation. For now it validates that keywords.csv exists and prints the
current keyword queue.
"""

from __future__ import annotations

import csv
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
KEYWORDS_CSV = PROJECT_ROOT / "keywords.csv"


def main() -> None:
    if not KEYWORDS_CSV.exists():
        raise SystemExit(f"Missing keyword file: {KEYWORDS_CSV}")

    with KEYWORDS_CSV.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        keywords = [row["keyword"].strip() for row in reader if row.get("keyword", "").strip()]

    print(f"Keyword queue: {len(keywords)}")
    for keyword in keywords:
        print(f"- {keyword}")


if __name__ == "__main__":
    main()

