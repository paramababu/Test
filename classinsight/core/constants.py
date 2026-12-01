"""Shared constants."""

from __future__ import annotations

from enum import StrEnum

PROMPT_VERSION = "2026-12-01.1"
AUDIO_SAMPLE_RATE = 16_000


class Category(StrEnum):
    POOR = "Poor"
    AVERAGE = "Average"
    GOOD = "Good"
    EXCELLENT = "Excellent"


class Dimension(StrEnum):
    EXPLANATION_CLARITY = "explanation_clarity"
    ENGAGEMENT_DELIVERY = "engagement_delivery"
    INTERACTION_PARTICIPATION = "interaction_participation"
    PACE_FLOW = "pace_flow"
    AUDIO_DELIVERY = "audio_delivery"
    VISUAL_SUPPORT = "visual_support"


DIMENSION_LABELS: dict[str, str] = {
    Dimension.EXPLANATION_CLARITY: "Explanation & clarity",
    Dimension.ENGAGEMENT_DELIVERY: "Engagement & delivery",
    Dimension.INTERACTION_PARTICIPATION: "Interaction & participation",
    Dimension.PACE_FLOW: "Pace & lesson flow",
    Dimension.AUDIO_DELIVERY: "Audio delivery",
    Dimension.VISUAL_SUPPORT: "Visual learning support",
}


class Stage(StrEnum):
    VALIDATION = "Upload validation"
    METADATA = "Video metadata extraction"
    AUDIO = "Audio extraction & analysis"
    TRANSCRIPTION = "Transcription"
    FRAMES = "Frame sampling & visual analysis"
    AI = "AI analysis"
    SCORING = "Scoring"
    REPORT = "Report generation"


STAGES: list[Stage] = list(Stage)
