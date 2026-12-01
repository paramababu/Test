"""Shared constants."""

from __future__ import annotations

import sys
from enum import Enum

if sys.version_info >= (3, 11):
    from enum import StrEnum
else:  # pragma: no cover - Python 3.10 (e.g. Hugging Face ZeroGPU Spaces)

    class StrEnum(str, Enum):
        """Minimal backport: members behave as their string values."""

        def __str__(self) -> str:
            return str(self.value)

        def __format__(self, spec: str) -> str:
            return format(self.value, spec)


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
