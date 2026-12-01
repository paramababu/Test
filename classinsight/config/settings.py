"""Application settings, read from environment variables (and an optional .env file).

Every limit and weight lives here so it can be tuned without touching code.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_WEIGHTS: dict[str, float] = {
    "explanation_clarity": 0.25,
    "engagement_delivery": 0.20,
    "interaction_participation": 0.20,
    "pace_flow": 0.15,
    "audio_delivery": 0.10,
    "visual_support": 0.10,
}

# Lower bound (inclusive) of each category, checked from the top down.
DEFAULT_THRESHOLDS: dict[str, float] = {"Excellent": 80, "Good": 60, "Average": 40, "Poor": 0}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLASSINSIGHT_", env_file=".env", extra="ignore")

    # --- input limits -----------------------------------------------------------------
    max_upload_mb: int = Field(1024, gt=0)
    max_duration_s: int = Field(2 * 60 * 60, gt=0)
    min_duration_s: float = Field(5.0, ge=0)
    allowed_extensions: Annotated[tuple[str, ...], NoDecode] = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
    allow_url_input: bool = False  # remote URLs are off by default (privacy + SSRF)
    url_download_timeout_s: int = 120

    # --- media processing -------------------------------------------------------------
    frame_interval_s: float = Field(5.0, gt=0)
    max_frames_scanned: int = Field(720, gt=0)  # frames analysed locally
    max_frames_to_ai: int = Field(8, ge=0)  # key frames sent to the LLM
    frame_width: int = 640
    near_duplicate_threshold: float = 1.5  # mean abs grey diff (0-255) on 128x72 thumbnails
    blur_faces: bool = True
    ffmpeg_timeout_s: int = 900
    tmp_dir: str | None = None

    # --- transcription ----------------------------------------------------------------
    transcription_provider: str = "local_whisper"  # local_whisper | none
    whisper_model: str = "base"
    whisper_language: str | None = None  # None = auto-detect

    # --- AI assessment ----------------------------------------------------------------
    llm_provider: str = "auto"  # auto | anthropic | gemini | none  (auto = whichever API key is set)
    anthropic_model: str = "claude-opus-5-5"
    gemini_model: str = "gemini-2.5-flash"
    gemini_max_output_tokens: int = 32768
    llm_effort: str = "high"
    llm_timeout_s: float = 600.0
    llm_max_tokens: int = 32000
    send_frames_to_llm: bool = True
    max_transcript_chars: int = 300_000

    # --- scoring ----------------------------------------------------------------------
    dimension_weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    category_thresholds: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_THRESHOLDS))

    @field_validator("allowed_extensions", mode="before")
    @classmethod
    def _split_ext(cls, v):
        if isinstance(v, str):
            v = [e.strip() for e in v.split(",") if e.strip()]
        return tuple(e.lower() if e.startswith(".") else f".{e.lower()}" for e in v)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
