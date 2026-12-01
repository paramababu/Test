"""Runs the LLM assessment: build the prompt, call the provider, validate, retry once."""

from __future__ import annotations

from classinsight.ai.llm_provider import ContentPart, LLMProvider
from classinsight.ai.prompts import CORRECTIVE_PROMPT, SYSTEM_PROMPT, build_user_text
from classinsight.ai.response_parser import ground, parse_output
from classinsight.config.settings import Settings
from classinsight.core.exceptions import AIResponseError
from classinsight.core.logging import get_logger
from classinsight.models.assessment import AIAssessmentOutput, DimensionResult
from classinsight.models.media import EvidencePack
from classinsight.services.vision_analysis_service import encode_for_ai

log = get_logger(__name__)


def build_content(pack: EvidencePack, limitations: list[str], settings: Settings) -> list[ContentPart]:
    parts: list[ContentPart] = []
    if settings.send_frames_to_llm:
        for f in pack.frames:
            parts.append(
                ContentPart(
                    kind="text", text=f"Frame {f.id} at {int(f.timestamp_s) // 60:02d}:{int(f.timestamp_s) % 60:02d}"
                )
            )
            parts.append(ContentPart(kind="image", image_b64=encode_for_ai(f, settings.blur_faces)))
    parts.append(ContentPart(kind="text", text=build_user_text(pack, limitations, settings.max_transcript_chars)))
    return parts


def assess(
    pack: EvidencePack, limitations: list[str], provider: LLMProvider, settings: Settings
) -> tuple[AIAssessmentOutput, list[DimensionResult], int]:
    if not settings.send_frames_to_llm:
        pack = pack.model_copy(update={"frames": []})
    content = build_content(pack, limitations, settings)
    raw = provider.generate_json(SYSTEM_PROMPT, content)
    try:
        output = parse_output(raw)
    except AIResponseError as first:
        log.info("AI output failed validation; retrying once with corrective prompt")
        fix = CORRECTIVE_PROMPT.format(errors=first.detail or "invalid output")
        retry = [*content, ContentPart(kind="text", text=fix)]
        raw = provider.generate_json(SYSTEM_PROMPT, retry)
        try:
            output = parse_output(raw)
        except AIResponseError as second:
            raise AIResponseError(detail=f"after retry: {second.detail}") from second
    dims, removed = ground(output, pack, settings.dimension_weights)
    return output, dims, removed
