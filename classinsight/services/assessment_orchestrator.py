"""Runs the whole pipeline for one recording and reports real stage progress.

upload -> validation -> metadata -> audio -> transcription -> frames/vision -> AI -> scoring -> report

Critical failures (invalid/corrupt file, ffmpeg missing) raise a ClassInsightError.
Non-critical failures (no audio, transcription failed, AI not configured/unavailable) are
recorded as limitations; the technical report is still returned, but no rating is invented.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import BinaryIO, Literal

import numpy as np

from classinsight.ai import provider_factory
from classinsight.ai.llm_provider import LLMProvider
from classinsight.config.settings import Settings
from classinsight.core.constants import PROMPT_VERSION, Stage
from classinsight.core.exceptions import (
    AIProviderError,
    AIResponseError,
    ClassInsightError,
    MediaProcessingError,
    ProviderNotConfiguredError,
    ScoringError,
    TranscriptionError,
)
from classinsight.core.logging import get_logger
from classinsight.models.assessment import AnalysisReport, Assessment, KeyFrame
from classinsight.models.media import AudioMetrics, EvidencePack, Transcript, VisualMetrics
from classinsight.services import (
    ai_assessment_service,
    audio_service,
    frame_extraction_service,
    scoring_service,
    teaching_analysis_service,
    transcription_service,
    video_service,
    vision_analysis_service,
)
from classinsight.services.transcription_service import TranscriptionProvider
from classinsight.utils import file_validation
from classinsight.utils.cleanup import temp_workspace

log = get_logger(__name__)

StageState = Literal["running", "done", "skipped", "failed"]
StageCallback = Callable[[Stage, StageState, str], None]


def _noop(stage: Stage, state: StageState, detail: str) -> None:
    return None


class AssessmentOrchestrator:
    def __init__(
        self,
        settings: Settings,
        transcriber: TranscriptionProvider | None = None,
        llm: LLMProvider | None = None,
        use_llm: bool = True,
    ):
        self.settings = settings
        self._transcriber = transcriber
        self._llm = llm
        self.use_llm = use_llm

    # ----------------------------------------------------------------- entry points

    def run_upload(
        self,
        stream: BinaryIO,
        filename: str | None,
        size: int,
        declared_mime: str | None = None,
        on_stage: StageCallback = _noop,
    ) -> AnalysisReport:
        on_stage(Stage.VALIDATION, "running", "Checking name, size and file signature")
        head = stream.read(16)
        stream.seek(0)
        safe_name = file_validation.validate_upload(filename, size, head, self.settings, declared_mime)
        with temp_workspace(self.settings.tmp_dir) as work:
            path = file_validation.save_stream(stream, work, self.settings)
            return self._run(path, safe_name, work, on_stage)

    def run_url(self, url: str, on_stage: StageCallback = _noop) -> AnalysisReport:
        on_stage(Stage.VALIDATION, "running", "Checking and downloading the link")
        with temp_workspace(self.settings.tmp_dir) as work:
            path = file_validation.download_url(url, work, self.settings)
            with open(path, "rb") as f:
                head = f.read(16)
            if file_validation.sniff_container(head) is None:
                raise file_validation.ValidationError("The linked file is not a recognised video container.")
            return self._run(path, "linked video", work, on_stage)

    # ----------------------------------------------------------------- pipeline

    def _run(self, path: str, name: str, work: str, on_stage: StageCallback) -> AnalysisReport:
        s = self.settings
        t0 = time.monotonic()
        limitations: list[str] = []
        video_service.require_tools()

        meta = video_service.probe(path, s)
        limitations += video_service.validate_media(meta, s)
        video_service.check_decodable(path, meta, s)
        on_stage(Stage.VALIDATION, "done", "File accepted")
        on_stage(Stage.METADATA, "done", f"{meta.duration_s / 60:.1f} min · {meta.resolution}")

        # audio
        audio: np.ndarray | None = None
        audio_metrics = AudioMetrics(available=False)
        if meta.has_audio:
            on_stage(Stage.AUDIO, "running", "Decoding audio and measuring signal quality")
            try:
                audio = audio_service.extract_audio(path, s)
                audio_metrics = audio_service.analyse_audio(audio)
                on_stage(Stage.AUDIO, "done", f"clarity: {audio_metrics.clarity}")
            except MediaProcessingError as e:
                limitations.append(f"Audio analysis failed: {e.user_message}")
                on_stage(Stage.AUDIO, "failed", e.user_message)
        else:
            on_stage(Stage.AUDIO, "skipped", "No audio track")

        # transcription
        transcript = Transcript(available=False, provider="none", limitation="No audio track.")
        if audio is not None:
            on_stage(Stage.TRANSCRIPTION, "running", "Transcribing speech on this server")
            try:
                transcript = transcription_service.transcribe(audio, meta.duration_s, s, provider=self._transcriber)
                on_stage(
                    Stage.TRANSCRIPTION,
                    "done" if transcript.available else "failed",
                    f"{len(transcript.segments)} segments"
                    if transcript.available
                    else (transcript.limitation or "no speech"),
                )
            except TranscriptionError as e:
                transcript = Transcript(available=False, provider="error", limitation=e.user_message)
                on_stage(Stage.TRANSCRIPTION, "failed", e.user_message)
            if transcript.limitation:
                limitations.append(f"Transcript: {transcript.limitation}")
        else:
            on_stage(Stage.TRANSCRIPTION, "skipped", "No audio to transcribe")
        reliable = teaching_analysis_service.tag_speakers(transcript, audio)
        teaching = teaching_analysis_service.compute_signals(transcript, meta.duration_s, reliable)
        del audio  # free memory before frame work

        # frames
        visual = VisualMetrics(available=False)
        key_frames = []
        if meta.has_video:
            on_stage(Stage.FRAMES, "running", "Sampling frames and measuring screen content")
            try:
                frames = frame_extraction_service.extract_frames(path, meta.duration_s, work, s)
                interval = frame_extraction_service.effective_interval(meta.duration_s, s)
                visual, key_frames = vision_analysis_service.run(frames, interval, s)
                on_stage(Stage.FRAMES, "done", f"{visual.frames_scanned} frames scanned, {len(key_frames)} key frames")
            except MediaProcessingError as e:
                limitations.append(f"Frame analysis failed: {e.user_message}")
                on_stage(Stage.FRAMES, "failed", e.user_message)
        else:
            on_stage(Stage.FRAMES, "skipped", "No video track")

        pack = EvidencePack(
            metadata=meta,
            audio=audio_metrics,
            transcript=transcript,
            frames=key_frames,
            visual=visual,
            teaching=teaching,
        )
        thumbs = []
        for f in key_frames:
            try:
                thumbs.append(
                    KeyFrame(
                        id=f.id,
                        timestamp_s=f.timestamp_s,
                        image_b64=vision_analysis_service.encode_for_ai(f, s.blur_faces),
                    )
                )
            except ValueError:
                continue

        assessment, ai_status = self._assess(pack, limitations, on_stage)
        on_stage(Stage.REPORT, "running", "Building report")
        elapsed = round(time.monotonic() - t0, 1)
        if assessment:
            assessment.processing_seconds = elapsed
        report = AnalysisReport(
            filename=name,
            metadata=meta,
            audio=audio_metrics,
            visual=visual,
            teaching=teaching,
            transcript=transcript,
            key_frames=thumbs,
            assessment=assessment,
            ai_status=ai_status,
            limitations=limitations,
            processing_seconds=elapsed,
        )
        on_stage(Stage.REPORT, "done", f"Finished in {elapsed:.0f}s")
        log.info("analysis finished in %.1fs (ai=%s)", elapsed, bool(assessment))
        return report

    def _assess(
        self, pack: EvidencePack, limitations: list[str], on_stage: StageCallback
    ) -> tuple[Assessment | None, str]:
        s = self.settings
        if not self.use_llm:
            on_stage(Stage.AI, "skipped", "AI analysis turned off")
            on_stage(Stage.SCORING, "skipped", "No AI dimension scores")
            return None, "AI analysis was turned off for this run."
        if not pack.transcript.available and not pack.frames:
            msg = "Not enough evidence for an AI assessment (no transcript and no usable frames)."
            on_stage(Stage.AI, "skipped", msg)
            on_stage(Stage.SCORING, "skipped", "Nothing to score")
            return None, msg
        try:
            llm = self._llm or provider_factory.get_provider(s)
        except ProviderNotConfiguredError as e:
            on_stage(Stage.AI, "skipped", e.user_message)
            on_stage(Stage.SCORING, "skipped", "No AI dimension scores")
            return None, e.user_message

        on_stage(Stage.AI, "running", f"{llm.name} is reviewing transcript, metrics and key frames")
        try:
            output, dims, removed = ai_assessment_service.assess(pack, limitations, llm, s)
        except (AIProviderError, AIResponseError, ProviderNotConfiguredError) as e:
            log.warning("AI assessment failed: %s", type(e).__name__)
            on_stage(Stage.AI, "failed", e.user_message)
            on_stage(Stage.SCORING, "skipped", "No validated AI output")
            return None, e.user_message
        on_stage(Stage.AI, "done", f"{sum(d.assessed for d in dims)}/6 dimensions grounded in evidence")

        on_stage(Stage.SCORING, "running", "Applying weights and thresholds")
        try:
            score = scoring_service.compute(dims, s.dimension_weights, s.category_thresholds)
        except ScoringError as e:
            on_stage(Stage.SCORING, "failed", e.user_message)
            return None, e.user_message
        on_stage(Stage.SCORING, "done", f"{score.overall_score:.0f}/100 → {score.category}")

        all_limits = list(dict.fromkeys(limitations + output.limitations))
        if score.evidence_coverage < 0.7:
            all_limits.append(
                f"Only {score.evidence_coverage:.0%} of the rubric weight could be assessed; "
                "the overall score rests on fewer dimensions."
            )
        if removed:
            all_limits.append(f"{removed} unsupported evidence citation(s) from the AI were removed.")
        return Assessment(
            overall_score=score.overall_score,
            category=score.category,
            confidence=score.confidence,
            evidence_coverage=score.evidence_coverage,
            summary=output.summary,
            dimensions=dims,
            strengths=output.strengths,
            improvements=output.improvements,
            unknowns=output.unknowns,
            limitations=all_limits,
            technical_quality={"audio": pack.audio.model_dump(), "video": pack.visual.model_dump()},
            unsupported_claims_removed=removed,
            provider=llm.name,
            model=llm.model,
            prompt_version=PROMPT_VERSION,
        ), f"Assessed by {llm.name} ({llm.model})"


def run_safely(fn: Callable[[], AnalysisReport]) -> tuple[AnalysisReport | None, str | None]:
    """Run a pipeline call and convert any failure into a user-safe message."""
    try:
        return fn(), None
    except ClassInsightError as e:
        log.warning("analysis failed: %s (%s)", type(e).__name__, (e.detail or "")[:200])
        return None, e.user_message
    except OSError as e:
        log.exception("filesystem error")
        msg = "The server ran out of temporary disk space." if e.errno == 28 else "A server file error occurred."
        return None, msg
    except Exception:  # pragma: no cover - last-resort guard for the UI
        log.exception("unexpected failure")
        return None, "An unexpected error occurred while analysing the recording."
