"""Deterministic scoring: the overall score and category are computed here, not by the LLM.

overall = sum(w_i * s_i) / sum(w_i) over the dimensions that could be assessed.
Dimensions that could not be assessed are left out and the remaining weights renormalised,
so missing evidence neither drags the score down nor inflates it. How much of the rubric was
covered is reported separately as `evidence_coverage` and reduces `confidence`.
"""

from __future__ import annotations

import math

from classinsight.core.constants import Category, Dimension
from classinsight.core.exceptions import ScoringError
from classinsight.models.assessment import DimensionResult, ScoreResult

CATEGORY_ORDER = [Category.EXCELLENT, Category.GOOD, Category.AVERAGE, Category.POOR]


def validate_weights(weights: dict[str, float]) -> dict[str, float]:
    known = {d.value for d in Dimension}
    unknown = set(weights) - known
    if unknown:
        raise ScoringError(f"Unknown dimension weight(s): {', '.join(sorted(unknown))}.")
    for k, w in weights.items():
        if not isinstance(w, int | float) or isinstance(w, bool) or not math.isfinite(w) or w < 0:
            raise ScoringError(f"Invalid weight for {k}: must be a non-negative number.")
    total = sum(weights.values())
    if total <= 0:
        raise ScoringError("Dimension weights must sum to more than zero.")
    return {k: w / total for k, w in weights.items()}


def validate_thresholds(thresholds: dict[str, float]) -> list[tuple[Category, float]]:
    try:
        pairs = [(c, float(thresholds[c.value])) for c in CATEGORY_ORDER]
    except KeyError as e:
        raise ScoringError(f"Missing threshold for category {e.args[0]}.") from e
    values = [v for _, v in pairs]
    if any(not math.isfinite(v) or v < 0 or v > 100 for v in values):
        raise ScoringError("Category thresholds must be between 0 and 100.")
    if values != sorted(values, reverse=True) or len(set(values)) != len(values):
        raise ScoringError("Category thresholds must be strictly decreasing from Excellent to Poor.")
    if values[-1] != 0:
        raise ScoringError("The Poor threshold must be 0 so every score maps to a category.")
    return pairs


def categorise(score: float, thresholds: dict[str, float]) -> Category:
    if not math.isfinite(score) or score < 0 or score > 100:
        raise ScoringError(f"Score {score} is outside 0-100.")
    for cat, lower in validate_thresholds(thresholds):
        if score >= lower:
            return cat
    return Category.POOR  # pragma: no cover - unreachable because Poor threshold is 0


def compute(dimensions: list[DimensionResult], weights: dict[str, float], thresholds: dict[str, float]) -> ScoreResult:
    norm = validate_weights(weights)
    assessed = []
    for d in dimensions:
        if not d.assessed:
            continue
        if d.score is None or not 0 <= d.score <= 100:
            raise ScoringError(f"Invalid score for {d.dimension.value}: {d.score}.")
        if not 0 <= d.confidence <= 1:
            raise ScoringError(f"Invalid confidence for {d.dimension.value}: {d.confidence}.")
        assessed.append(d)
    used = [(d, norm.get(d.dimension.value, 0.0)) for d in assessed]
    used = [(d, w) for d, w in used if w > 0]
    covered = sum(w for _, w in used)
    if covered <= 0:
        raise ScoringError("No dimension could be assessed with verifiable evidence, so no score can be given.")
    overall = round(sum(d.score * w for d, w in used) / covered, 1)
    mean_conf = sum(d.confidence * w for d, w in used) / covered
    confidence = round(mean_conf * (0.5 + 0.5 * covered), 2)
    return ScoreResult(
        overall_score=overall,
        category=categorise(overall, thresholds),
        evidence_coverage=round(covered, 2),
        confidence=confidence,
        effective_weights={d.dimension.value: round(w / covered, 4) for d, w in used},
    )
