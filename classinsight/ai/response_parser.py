"""Parse and validate the AI's JSON, then ground every evidence item in the real recording.

Grounding rules:
- S<n> must be a real transcript segment, F<n> a frame that was actually shown to the model,
  M:<group>.<key> a metric that was actually provided. Anything else is removed and counted.
- Timestamps are always taken from the cited segment/frame - never from the model.
- A transcript quote that cannot be found in the cited segment (or its neighbours) is kept but
  downgraded to basis="inferred" with quote_verified=False.
- A dimension the model scored but could not ground in any verifiable evidence is excluded
  from scoring, with a limitation explaining why.
"""

from __future__ import annotations

import json
import re

from pydantic import ValidationError as PydanticValidationError

from classinsight.ai.prompts import metrics_payload
from classinsight.core.constants import DIMENSION_LABELS, Dimension
from classinsight.core.exceptions import AIResponseError
from classinsight.models.assessment import AIAssessmentOutput, AIDimension, DimensionResult, Evidence
from classinsight.models.media import EvidencePack

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)
_METRIC_TYPE = {"audio": "audio_metric", "video": "video_metric", "teaching": "teaching_signal"}


def extract_json(text: str) -> dict:
    if not text or not text.strip():
        raise AIResponseError("The AI returned an empty response.", detail="empty")
    cleaned = _FENCE.sub("", text.strip())
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise AIResponseError(detail="no JSON object found") from None
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as e:
            raise AIResponseError(detail=f"invalid JSON: {e.msg} at {e.pos}") from e
    if not isinstance(data, dict):
        raise AIResponseError(detail="top-level JSON is not an object")
    return data


def parse_output(text: str) -> AIAssessmentOutput:
    data = extract_json(text)
    try:
        return AIAssessmentOutput.model_validate(data)
    except PydanticValidationError as e:
        errs = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:15])
        raise AIResponseError(detail=errs) from e


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", s.lower()).split())


def _quote_found(quote: str, pack: EvidencePack, seg_id: str) -> bool:
    segs = pack.transcript.segments
    idx = next((i for i, s in enumerate(segs) if s.id == seg_id), None)
    if idx is None:
        return False
    window = " ".join(s.text for s in segs[max(idx - 1, 0) : idx + 2])
    q = _norm(quote)
    return bool(q) and q in _norm(window)


def ground_evidence(dim: AIDimension, pack: EvidencePack, metrics: dict) -> tuple[list[Evidence], int]:
    kept: list[Evidence] = []
    removed = 0
    for ev in dim.evidence:
        sid = ev.source_id.strip()
        if re.fullmatch(r"S\d+", sid) and (seg := pack.transcript.segment(sid)):
            verified = None
            basis = ev.basis
            if ev.quote:
                verified = _quote_found(ev.quote, pack, sid)
                if not verified:
                    basis = "inferred"
            kept.append(
                Evidence(
                    source_id=sid,
                    evidence_type="transcript",
                    basis=basis,
                    timestamp_s=seg.start_s,
                    observation=ev.observation,
                    quote=ev.quote,
                    quote_verified=verified,
                    confidence=ev.confidence,
                )
            )
        elif re.fullmatch(r"F\d+", sid) and (fr := pack.frame(sid)):
            kept.append(
                Evidence(
                    source_id=sid,
                    evidence_type="frame",
                    basis=ev.basis,
                    timestamp_s=fr.timestamp_s,
                    observation=ev.observation,
                    confidence=ev.confidence,
                )
            )
        elif (m := re.fullmatch(r"M:(audio|video|teaching)\.(\w+)", sid)) and m.group(2) in metrics.get(m.group(1), {}):
            kept.append(
                Evidence(
                    source_id=sid,
                    evidence_type=_METRIC_TYPE[m.group(1)],
                    basis=ev.basis,
                    timestamp_s=None,
                    observation=ev.observation,
                    confidence=ev.confidence,
                )
            )
        else:
            removed += 1
    return kept, removed


def ground(
    output: AIAssessmentOutput, pack: EvidencePack, weights: dict[str, float]
) -> tuple[list[DimensionResult], int]:
    """Turn raw AI dimensions into validated DimensionResults (one per known dimension)."""
    metrics = metrics_payload(pack)
    by_dim = {d.dimension: d for d in output.dimensions}
    results: list[DimensionResult] = []
    total_removed = 0
    for dim in Dimension:
        label = DIMENSION_LABELS[dim]
        weight = float(weights.get(dim.value, 0.0))
        ai = by_dim.get(dim)
        if ai is None:
            results.append(
                DimensionResult(
                    dimension=dim,
                    label=label,
                    weight=weight,
                    assessed=False,
                    score=None,
                    confidence=0.0,
                    summary="Not assessed by the AI.",
                    limitations=["The AI did not return this dimension."],
                )
            )
            continue
        evidence, removed = ground_evidence(ai, pack, metrics)
        total_removed += removed
        limitations = list(ai.limitations)
        if removed:
            limitations.append(f"{removed} evidence item(s) cited sources that do not exist and were removed.")
        assessed = ai.assessable
        if assessed and not evidence:
            assessed = False
            limitations.append("Score withheld: none of the cited evidence could be verified against the recording.")
        results.append(
            DimensionResult(
                dimension=dim,
                label=label,
                weight=weight,
                assessed=assessed,
                score=ai.score if assessed else None,
                confidence=ai.confidence if assessed else 0.0,
                summary=ai.summary,
                strengths=ai.strengths,
                improvements=ai.improvements,
                evidence=sorted(evidence, key=lambda e: (e.timestamp_s is None, e.timestamp_s or 0)),
                limitations=limitations,
            )
        )
    return results, total_removed
