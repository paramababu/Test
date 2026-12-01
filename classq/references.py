"""Calibration against the labelled sample recordings.

`python -m classq.calibrate <dataset_dir>` writes references.json (features of each
labelled sample, no transcripts or media). At assessment time we report which labelled
samples the new class is closest to, and feed that to the judge as an anchor.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .pipeline import KEY_FEATURES

REF_PATH = Path(__file__).resolve().parent.parent / "references.json"
LABELS = ["Poor", "Average", "Good", "Excellent"]


def load() -> list[dict]:
    if REF_PATH.exists():
        return json.loads(REF_PATH.read_text())
    return []


def nearest(features: dict, refs: list[dict], k: int = 3) -> list[dict]:
    if not refs:
        return []
    keys = [f for f in KEY_FEATURES if features.get(f) is not None
            and all(r["features"].get(f) is not None for r in refs)]
    if not keys:
        return []
    M = np.array([[r["features"][f] for f in keys] for r in refs], dtype=float)
    mu, sd = M.mean(0), M.std(0) + 1e-6
    v = (np.array([features[f] for f in keys], dtype=float) - mu) / sd
    d = np.sqrt((((M - mu) / sd - v) ** 2).sum(1))
    order = np.argsort(d)[:k]
    return [{"name": refs[i]["name"], "label": refs[i]["label"], "distance": round(float(d[i]), 2)} for i in order]


def label_profiles(refs: list[dict]) -> dict:
    """Median of each key feature per label - a compact description of what each level looks like."""
    out = {}
    for lab in LABELS:
        rs = [r for r in refs if r["label"] == lab]
        if not rs:
            continue
        out[lab] = {"n_samples": len(rs)}
        for f in KEY_FEATURES:
            vals = [r["features"].get(f) for r in rs if r["features"].get(f) is not None]
            if vals:
                out[lab][f] = round(float(np.median(vals)), 2)
    return out
