import math

import pytest

from classinsight.config.settings import DEFAULT_THRESHOLDS, DEFAULT_WEIGHTS
from classinsight.core.constants import DIMENSION_LABELS, Category, Dimension
from classinsight.core.exceptions import ScoringError
from classinsight.models.assessment import DimensionResult
from classinsight.services import scoring_service as sc


def result(dim, score, assessed=True, confidence=0.8):
    return DimensionResult(
        dimension=dim,
        label=DIMENSION_LABELS[dim],
        weight=DEFAULT_WEIGHTS[dim.value],
        assessed=assessed,
        score=score if assessed else None,
        confidence=confidence,
        summary="",
    )


def all_dims(score=70, **overrides):
    return [result(d, overrides.get(d.value, score)) for d in Dimension]


def test_weighted_score():
    dims = all_dims(
        explanation_clarity=90,
        engagement_delivery=80,
        interaction_participation=70,
        pace_flow=60,
        audio_delivery=50,
        visual_support=40,
    )
    r = sc.compute(dims, DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)
    # 90*.25 + 80*.2 + 70*.2 + 60*.15 + 50*.1 + 40*.1 = 70.5
    assert r.overall_score == 70.5
    assert r.category == Category.GOOD
    assert r.evidence_coverage == 1.0
    assert r.confidence == 0.8


@pytest.mark.parametrize(
    "score,cat",
    [
        (0, "Poor"),
        (39.9, "Poor"),
        (40, "Average"),
        (59.9, "Average"),
        (60, "Good"),
        (79.9, "Good"),
        (80, "Excellent"),
        (100, "Excellent"),
    ],
)
def test_threshold_boundaries(score, cat):
    assert sc.categorise(score, DEFAULT_THRESHOLDS) == cat


@pytest.mark.parametrize("bad", [-0.1, 100.1, math.nan, math.inf])
def test_categorise_rejects_out_of_range(bad):
    with pytest.raises(ScoringError):
        sc.categorise(bad, DEFAULT_THRESHOLDS)


def test_missing_dimensions_are_renormalised_not_penalised():
    dims = all_dims(80)
    dims[-1] = result(Dimension.VISUAL_SUPPORT, None, assessed=False)  # e.g. no visuals used
    r = sc.compute(dims, DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)
    assert r.overall_score == 80.0  # not dragged down by the unassessable dimension
    assert r.evidence_coverage == 0.9
    assert Dimension.VISUAL_SUPPORT.value not in r.effective_weights
    assert sum(r.effective_weights.values()) == pytest.approx(1.0, abs=1e-3)
    assert r.confidence == pytest.approx(0.8 * (0.5 + 0.5 * 0.9), abs=0.01)


def test_dimension_absent_from_list():
    dims = [result(Dimension.EXPLANATION_CLARITY, 50), result(Dimension.PACE_FLOW, 90)]
    r = sc.compute(dims, DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)
    assert r.overall_score == round((50 * 0.25 + 90 * 0.15) / 0.4, 1)
    assert r.evidence_coverage == 0.4


def test_weight_normalisation():
    w = {k: v * 7 for k, v in DEFAULT_WEIGHTS.items()}
    a = sc.compute(all_dims(66, pace_flow=10), w, DEFAULT_THRESHOLDS)
    b = sc.compute(all_dims(66, pace_flow=10), DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)
    assert a == b
    assert sum(sc.validate_weights({"pace_flow": 3, "audio_delivery": 1}).values()) == 1.0


@pytest.mark.parametrize(
    "weights,msg",
    [
        ({"pace_flow": -1}, "non-negative"),
        ({"pace_flow": math.nan}, "non-negative"),
        ({"pace_flow": True}, "non-negative"),
        ({"pace_flow": "0.5"}, "non-negative"),
        ({"made_up": 1}, "Unknown"),
        ({"pace_flow": 0, "audio_delivery": 0}, "more than zero"),
    ],
)
def test_invalid_weights(weights, msg):
    with pytest.raises(ScoringError, match=msg):
        sc.validate_weights(weights)


def test_zero_weight_dimension_ignored():
    w = dict(DEFAULT_WEIGHTS, visual_support=0)
    r = sc.compute(all_dims(50, visual_support=100), w, DEFAULT_THRESHOLDS)
    assert r.overall_score == 50.0


@pytest.mark.parametrize("score", [101, -1])
def test_invalid_scores(score):
    d = result(Dimension.PACE_FLOW, 50).model_copy(update={"score": score})
    with pytest.raises(ScoringError, match="Invalid score"):
        sc.compute([d], DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)


def test_invalid_confidence():
    d = result(Dimension.PACE_FLOW, 50).model_copy(update={"confidence": 1.5})
    with pytest.raises(ScoringError, match="confidence"):
        sc.compute([d], DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)


def test_assessed_without_score_rejected():
    d = result(Dimension.PACE_FLOW, 50).model_copy(update={"score": None})
    with pytest.raises(ScoringError):
        sc.compute([d], DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)


def test_nothing_assessed():
    with pytest.raises(ScoringError, match="No dimension"):
        sc.compute([result(d, None, assessed=False) for d in Dimension], DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS)


@pytest.mark.parametrize(
    "thresholds,msg",
    [
        ({"Excellent": 80, "Good": 60, "Average": 40}, "Missing"),
        ({"Excellent": 60, "Good": 80, "Average": 40, "Poor": 0}, "decreasing"),
        ({"Excellent": 80, "Good": 60, "Average": 60, "Poor": 0}, "decreasing"),
        ({"Excellent": 80, "Good": 60, "Average": 40, "Poor": 10}, "Poor threshold"),
        ({"Excellent": 120, "Good": 60, "Average": 40, "Poor": 0}, "between 0 and 100"),
    ],
)
def test_invalid_thresholds(thresholds, msg):
    with pytest.raises(ScoringError, match=msg):
        sc.validate_thresholds(thresholds)


def test_custom_thresholds():
    t = {"Excellent": 90, "Good": 70, "Average": 50, "Poor": 0}
    assert sc.categorise(85, t) == Category.GOOD


def test_deterministic():
    dims = all_dims(explanation_clarity=83, interaction_participation=47)
    results = {sc.compute(dims, DEFAULT_WEIGHTS, DEFAULT_THRESHOLDS).model_dump_json() for _ in range(20)}
    assert len(results) == 1
