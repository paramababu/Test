"""Data extracted from a recording, before any AI is involved."""

from __future__ import annotations

from pydantic import BaseModel, Field


class VideoMetadata(BaseModel):
    file_size_bytes: int
    duration_s: float
    container: str | None = None
    has_video: bool
    has_audio: bool
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    audio_sample_rate: int | None = None
    audio_channels: int | None = None
    audio_duration_s: float | None = None

    @property
    def resolution(self) -> str:
        return f"{self.width}x{self.height}" if self.width and self.height else "n/a"


class SilenceSpan(BaseModel):
    start_s: float
    duration_s: float


class AudioMetrics(BaseModel):
    """Technical audio measurements. These describe the recording, not the teaching."""

    available: bool = True
    duration_s: float = 0.0
    speech_activity_ratio: float = 0.0  # share of 30 ms frames above the noise floor + margin
    noise_floor_dbfs: float = -90.0
    speech_level_dbfs: float = -90.0
    snr_db: float = 0.0
    loudness_std_db: float = 0.0  # volume consistency while speaking (lower = steadier)
    clipping_ratio: float = 0.0
    long_pauses: list[SilenceSpan] = Field(default_factory=list)  # >= long_pause_s
    long_pause_count: int = 0
    longest_pause_s: float = 0.0
    total_silence_s: float = 0.0
    clarity: str = "unknown"  # good | fair | poor | unknown (from SNR + clipping)
    notes: list[str] = Field(default_factory=list)


class TranscriptSegment(BaseModel):
    id: str  # "S1", "S2", ... - referenced by the AI as evidence
    start_s: float
    end_s: float
    text: str
    speaker_guess: str = "unknown"  # teacher | other | unknown (pitch-based, approximate)
    pitch_hz: float | None = None


class Transcript(BaseModel):
    available: bool
    provider: str
    language: str | None = None
    language_probability: float | None = None
    segments: list[TranscriptSegment] = Field(default_factory=list)
    limitation: str | None = None

    @property
    def word_count(self) -> int:
        return sum(len(s.text.split()) for s in self.segments)

    def segment(self, seg_id: str) -> TranscriptSegment | None:
        return next((s for s in self.segments if s.id == seg_id), None)


class FrameSample(BaseModel):
    id: str  # "F1", "F2", ...
    timestamp_s: float
    path: str
    brightness: float = 0.0
    sharpness: float = 0.0
    edge_density: float = 0.0  # share of edge pixels (strokes, text, detail)
    flat_background: float = 0.0  # share of pixels near the dominant grey level
    change_from_previous: float | None = None
    faces_detected: int = 0
    selected_for_ai: bool = False


class VisualMetrics(BaseModel):
    available: bool = True
    frames_scanned: int = 0
    sample_interval_s: float = 0.0
    content_on_screen_ratio: float = 0.0  # frames with dense edges (slides/board/text)
    camera_face_ratio: float = 0.0  # frames where a face is detected (camera on)
    static_ratio: float = 0.0
    longest_static_s: float = 0.0
    dark_ratio: float = 0.0
    blurry_ratio: float = 0.0
    notes: list[str] = Field(default_factory=list)


class TeachingSignals(BaseModel):
    """Deterministic signals from the transcript. Context for the AI, not a verdict."""

    words_total: int = 0
    teacher_words_per_min: float | None = None
    teacher_questions: int = 0
    teacher_questions_per_10min: float = 0.0
    other_voice_segments: int = 0
    other_voice_talk_ratio: float = 0.0
    speaker_switches_per_10min: float = 0.0
    praise_phrases: int = 0
    comprehension_checks: int = 0
    longest_teacher_stretch_s: float = 0.0
    speaker_tagging_reliable: bool = False
    notes: list[str] = Field(default_factory=list)


class EvidencePack(BaseModel):
    """Everything the AI is allowed to see and cite."""

    metadata: VideoMetadata
    audio: AudioMetrics
    transcript: Transcript
    frames: list[FrameSample] = Field(default_factory=list)  # selected key frames only
    visual: VisualMetrics
    teaching: TeachingSignals

    def frame(self, frame_id: str) -> FrameSample | None:
        return next((f for f in self.frames if f.id == frame_id), None)
