"""Speech-to-text behind a provider interface.

The default provider is faster-whisper running locally, so raw audio never leaves the server.
Segment timestamps come straight from the model and are validated; nothing is invented.
"""

from __future__ import annotations

import concurrent.futures
from functools import lru_cache
from typing import Protocol

import numpy as np

from classinsight.config.settings import Settings
from classinsight.core.exceptions import TranscriptionError
from classinsight.core.logging import get_logger
from classinsight.models.media import Transcript, TranscriptSegment

log = get_logger(__name__)


class RawSegment(Protocol):
    start: float
    end: float
    text: str


class TranscriptionProvider(Protocol):
    name: str

    def transcribe(self, audio: np.ndarray, language: str | None) -> tuple[list, str | None, float | None]:
        """Return (segments with .start/.end/.text, language, language_probability)."""


class LocalWhisperProvider:
    name = "faster-whisper (local)"

    def __init__(self, model_size: str):
        self.model_size = model_size

    def transcribe(self, audio, language):
        model = _load_whisper(self.model_size)
        segments, info = model.transcribe(audio, language=language, vad_filter=True, beam_size=1)
        return list(segments), info.language, info.language_probability


@lru_cache(maxsize=2)
def _load_whisper(size: str):  # pragma: no cover - heavy model load, exercised manually
    from faster_whisper import WhisperModel

    return WhisperModel(size, device="cpu", compute_type="int8")


def get_transcriber(settings: Settings) -> TranscriptionProvider | None:
    if settings.transcription_provider == "none":
        return None
    if settings.transcription_provider == "local_whisper":
        return LocalWhisperProvider(settings.whisper_model)
    raise TranscriptionError(f"Unknown transcription provider '{settings.transcription_provider}'.")


def validate_segments(raw: list, duration_s: float) -> tuple[list[TranscriptSegment], int]:
    """Keep only well-formed segments with plausible, ordered timestamps. Returns (segments, dropped)."""
    out: list[TranscriptSegment] = []
    dropped = 0
    last_start = -1.0
    for r in raw:
        try:
            start, end, text = float(r.start), float(r.end), str(r.text).strip()
        except (AttributeError, TypeError, ValueError):
            dropped += 1
            continue
        if (
            not text
            or start < 0
            or end < start
            or start > duration_s + 1.0
            or start + 0.01 < last_start
            or start != start
            or end != end
        ):
            dropped += 1
            continue
        last_start = start
        out.append(
            TranscriptSegment(
                id=f"S{len(out) + 1}", start_s=round(start, 2), end_s=round(min(end, duration_s + 1.0), 2), text=text
            )
        )
    return out, dropped


def transcribe(
    audio: np.ndarray | None,
    duration_s: float,
    settings: Settings,
    provider: TranscriptionProvider | None = None,
    timeout_s: float | None = None,
) -> Transcript:
    provider = provider if provider is not None else get_transcriber(settings)
    if provider is None:
        return Transcript(
            available=False, provider="none", limitation="Transcription is disabled in the server configuration."
        )
    if audio is None or audio.size == 0:
        return Transcript(available=False, provider=provider.name, limitation="No audio to transcribe.")
    timeout_s = timeout_s or max(300.0, duration_s * 2)
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        raw, lang, prob = pool.submit(provider.transcribe, audio, settings.whisper_language).result(timeout=timeout_s)
    except concurrent.futures.TimeoutError as e:
        raise TranscriptionError("Transcription timed out.") from e
    except TranscriptionError:
        raise
    except Exception as e:  # provider-specific failures
        log.warning("transcription provider failed: %s", type(e).__name__)
        raise TranscriptionError("Speech transcription failed.", detail=repr(e)) from e
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    if not isinstance(raw, list):
        raise TranscriptionError("The transcription provider returned an invalid response.")
    segments, dropped = validate_segments(raw, duration_s)
    limitation = None
    if not segments:
        limitation = "No intelligible speech was transcribed."
    elif dropped:
        limitation = f"{dropped} transcript segment(s) had invalid timestamps and were discarded."
    if segments and prob is not None and prob < 0.5:
        limitation = ((limitation + " ") if limitation else "") + (
            f"Language detection was uncertain ({lang}, p={prob:.2f}); the transcript may be unreliable."
        )
    return Transcript(
        available=bool(segments),
        provider=provider.name,
        language=lang,
        language_probability=round(prob, 2) if prob is not None else None,
        segments=segments,
        limitation=limitation,
    )
