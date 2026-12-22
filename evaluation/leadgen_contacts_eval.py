#!/usr/bin/env python3
"""Evaluate Day 2 contact discovery against a hand-labeled JSON fixture.

Fixture format (JSON array):
[
  {
    "company_id": 1,
    "company_name": "Acme Precision",
    "selected_name": "Ravi Kumar",
    "right_company": true,
    "right_role": true,
    "contact_type": "person",
    "source_kind": "website",
    "failure_note": ""
  }
]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def compute_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    if total == 0:
        return {"total": 0}

    named = [r for r in rows if r.get("contact_type") == "person" and r.get("selected_name")]
    fallback = [r for r in rows if r.get("contact_type") == "company"]
    right_company = [r for r in named if r.get("right_company") is True]
    right_role = [r for r in named if r.get("right_role") is True]

    by_source: dict[str, int] = {}
    for r in named:
        src = str(r.get("source_kind") or "unknown")
        by_source[src] = by_source.get(src, 0) + 1

    failures = [
        {"company": r.get("company_name"), "note": r.get("failure_note")}
        for r in rows
        if r.get("failure_note")
    ]

    return {
        "total_companies": total,
        "coverage_named_person": round(len(named) / total, 4),
        "coverage_fallback_only": round(len(fallback) / total, 4),
        "precision_right_company": round(len(right_company) / len(named), 4) if named else 0.0,
        "precision_right_role": round(len(right_role) / len(named), 4) if named else 0.0,
        "yield_by_source": by_source,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Score Day 2 contact discovery eval fixture.")
    parser.add_argument("fixture", help="Path to hand-labeled JSON fixture")
    args = parser.parse_args()
    data = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
    print(json.dumps(compute_metrics(data), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
