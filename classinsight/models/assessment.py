"""Assessment models: what the AI must return, and the final validated report."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from classinsight.core.constants import Category, Dimension
from classinsight.models.media import AudioMetrics, TeachingSignals, Transcript, VideoMetadata, VisualMetrics

EvidenceType = Literal["transcript", "frame", "audio_metric", "video_metric", "teaching_signal"]
Basis = Literal["observed", "inferred"]


# ------------------------------------------------------------------ raw AI output


class AIEvidence(BaseModel):
    source_id: str = Field(description="S<n> transcript segment, F<n> frame, or M:<metric_key>")
    evidence_type: EvidenceType
    basis: Basis
    observation: str = Field(min_length=3)
    quote: str | None = Field(None, description="verbatim words from the cited segment, if any")
    confidence: float = Field(ge=0, le=1)


class AIDimension(BaseModel):
    dimension: Dimension
    assessable: bool
    score: int | None = Field(None, ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    summary: str
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    evidence: list[AIEvidence] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _score_matches_assessable(self):
        if self.assessable and self.score is None:
            raise ValueError(f"{self.dimension}: assessable dimension needs a score")
        if not self.assessable:
            self.score = None
        return self


class AIAssessmentOutput(BaseModel):
    summary: str = Field(min_length=10)
    dimensions: list[AIDimension]
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_dimensions(self):
        seen = [d.dimension for d in self.dimensions]
        if len(seen) != len(set(seen)):
            raise ValueError("each dimension may appear only once")
        return self


# ------------------------------------------------------------------ validated report


class Evidence(BaseModel):
    source_id: str
    evidence_type: EvidenceType
    basis: Literal["observed", "inferred"]
    timestamp_s: float | None  # always taken from the real segment/frame, never from the AI
    observation: str
    quote: str | None = None
    quote_verified: bool | None = None
    confidence: float


class DimensionResult(BaseModel):
    dimension: Dimension
    label: str
    weight: float
    assessed: bool
    score: int | None
    confidence: float
    summary: str
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ScoreResult(BaseModel):
    overall_score: float
    category: Category
    evidence_coverage: float  # share of total weight that could be assessed
    confidence: float
    effective_weights: dict[str, float]


class Assessment(BaseModel):
    overall_score: float
    category: Category
    confidence: float
    evidence_coverage: float
    summary: str
    dimensions: list[DimensionResult]
    strengths: list[str]
    improvements: list[str]
    unknowns: list[str] = Field(default_factory=list)
    limitations: list[str]
    technical_quality: dict[str, dict]
    unsupported_claims_removed: int = 0
    provider: str
    model: str
    prompt_version: str
    processing_seconds: float | None = None


class KeyFrame(BaseModel):
    id: str
    timestamp_s: float
    image_b64: str  # face-blurred JPEG, held in memory for the results page only


class AnalysisReport(BaseModel):
    """Everything the results page shows. `assessment` is None when AI analysis was not
    available - the technical analysis is still reported, never a made-up rating."""

    filename: str
    metadata: VideoMetadata
    audio: AudioMetrics
    visual: VisualMetrics
    teaching: TeachingSignals
    transcript: Transcript
    key_frames: list[KeyFrame] = Field(default_factory=list)
    assessment: Assessment | None = None
    ai_status: str = ""
    limitations: list[str] = Field(default_factory=list)
    processing_seconds: float = 0.0
