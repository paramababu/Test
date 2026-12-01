"""Build references.json from labelled sample recordings.

Usage:
    python -m classq.calibrate DATASET_DIR [--judge]

DATASET_DIR contains one sub-folder per quality level; folder names are mapped to a
label by keyword (e.g. "excellent", "good", "average", "poor" / "quality issue").
Only numeric features are saved - no media, transcripts or frames - so references.json
is safe to commit. With --judge, each sample is also run through the full assessment
and the predicted vs. true labels are printed (a leave-one-out style sanity check).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import pipeline, references

VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".m4a", ".mp3", ".wav", ".avi"}
KEYWORDS = [("excellent", "Excellent"), ("good", "Good"), ("average", "Average"),
            ("poor", "Poor"), ("quality issue", "Poor"), ("bad", "Poor")]


def label_for(folder: str) -> str | None:
    name = folder.lower()
    for kw, lab in KEYWORDS:
        if kw in name:
            return lab
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset_dir")
    ap.add_argument("--judge", action="store_true", help="also run the LLM judge on each sample")
    args = ap.parse_args()

    refs = []
    for f in sorted(Path(args.dataset_dir).rglob("*")):
        if f.suffix.lower() not in VIDEO_EXT:
            continue
        lab = label_for(f.parent.name)
        if not lab:
            print(f"skip (no label from folder name): {f}", file=sys.stderr)
            continue
        print(f"[{lab}] {f.name} ...", file=sys.stderr)
        res = pipeline.analyse(str(f))
        refs.append({"name": f.stem, "label": lab, "duration_s": res["duration_s"], "features": res["features"]})
        if args.judge:
            from . import judge
            others = [r for r in references.load() if r["name"] != f.stem]
            out = judge.assess(res, others)
            print(f"    true={lab}  predicted={out['rating']}  ({out.get('confidence')})", file=sys.stderr)

    references.REF_PATH.write_text(json.dumps(refs, indent=2))
    print(f"wrote {len(refs)} references to {references.REF_PATH}", file=sys.stderr)
    print(json.dumps(references.label_profiles(refs), indent=2))


if __name__ == "__main__":
    main()
