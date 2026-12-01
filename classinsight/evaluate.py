"""Evaluate the assessor on labelled sample recordings.

    python -m classinsight.evaluate DATASET_DIR [--out results.json]

DATASET_DIR holds one sub-folder per expected category; folder names are matched by keyword
("excellent", "good", "average", "poor" / "quality issue"). Each recording runs through the
real pipeline and the predicted vs. expected category is printed with a confusion summary.
Only scores and categories are written to --out: no media, frames or transcripts.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

from classinsight.config.settings import get_settings
from classinsight.services.assessment_orchestrator import AssessmentOrchestrator, run_safely

KEYWORDS = [
    ("excellent", "Excellent"),
    ("good", "Good"),
    ("average", "Average"),
    ("poor", "Poor"),
    ("quality issue", "Poor"),
    ("bad", "Poor"),
]


def label_for(folder: str) -> str | None:
    name = folder.lower()
    return next((lab for kw, lab in KEYWORDS if kw in name), None)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset_dir")
    ap.add_argument("--out", help="write per-file scores/categories (no media or transcripts) to this JSON file")
    args = ap.parse_args(argv)

    settings = get_settings()
    orch = AssessmentOrchestrator(settings)
    rows, pairs = [], Counter()
    for f in sorted(Path(args.dataset_dir).rglob("*")):
        if f.suffix.lower() not in settings.allowed_extensions:
            continue
        expected = label_for(f.parent.name)
        with open(f, "rb") as fh:
            report, err = run_safely(lambda fh=fh, f=f: orch.run_upload(fh, f.name, os.path.getsize(f)))
        a = report.assessment if report else None
        predicted = a.category.value if a else None
        pairs[(expected, predicted)] += 1
        rows.append(
            {
                "file": f.name,
                "expected": expected,
                "predicted": predicted,
                "score": a.overall_score if a else None,
                "coverage": a.evidence_coverage if a else None,
                "error": err or (None if a else report.ai_status),
            }
        )
        print(
            f"{f.name:40s} expected={expected!s:9s} predicted={predicted!s:9s} "
            f"score={rows[-1]['score']!s:5s} {rows[-1]['error'] or ''}",
            file=sys.stderr,
        )

    labelled = [r for r in rows if r["expected"] and r["predicted"]]
    if labelled:
        acc = sum(r["expected"] == r["predicted"] for r in labelled) / len(labelled)
        print(f"\nexact-category agreement: {acc:.0%} on {len(labelled)} labelled recordings", file=sys.stderr)
    for (exp, pred), n in sorted(pairs.items(), key=str):
        print(f"  expected {exp!s:9s} -> predicted {pred!s:9s}: {n}", file=sys.stderr)
    if args.out:
        Path(args.out).write_text(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
