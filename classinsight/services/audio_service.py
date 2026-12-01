"""Audio extraction and technical audio metrics (local, numpy only).

These metrics describe the *recording*. Pauses, quiet speech or slow speech are not, on their
own, evidence of poor teaching - the AI prompt is told to interpret them in context.
"""

from __future__ import annotations

import numpy as np

from classinsight.config.settings import Settings
from classinsight.core.constants import AUDIO_SAMPLE_RATE
from classinsight.core.exceptions import AudioProcessingError
from classinsight.models.media import AudioMetrics, SilenceSpan
from classinsight.services.video_service import run_tool

FRAME = int(0.03 * AUDIO_SAMPLE_RATE)  # 30 ms analysis frames
LONG_PAUSE_S = 8.0
MIN_GAP_S = 0.5


def extract_audio(path: str, settings: Settings) -> np.ndarray:
    """Decode the first audio stream to mono 16 kHz float32."""
    out = run_tool(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(AUDIO_SAMPLE_RATE),
            "-f",
            "s16le",
            "-",
        ],
        timeout=settings.ffmpeg_timeout_s,
        error="The audio track could not be extracted.",
    )
    if not out.stdout:
        raise AudioProcessingError("The audio track is empty.")
    return np.frombuffer(out.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def frame_dbfs(x: np.ndarray) -> np.ndarray:
    n = len(x) // FRAME
    if n == 0:
        return np.array([], dtype=np.float64)
    fr = x[: n * FRAME].reshape(n, FRAME).astype(np.float64)
    rms = np.sqrt(np.mean(fr**2, axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-9))


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    if mask.size == 0 or not mask.any():
        return []
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist(), strict=True))


def analyse_audio(x: np.ndarray) -> AudioMetrics:
    if x is None or x.size == 0:
        raise AudioProcessingError("The audio track is empty.")
    if not np.all(np.isfinite(x)):
        raise AudioProcessingError("The audio track contains invalid samples.")
    db = frame_dbfs(x)
    duration = len(x) / AUDIO_SAMPLE_RATE
    if db.size == 0:
        return AudioMetrics(duration_s=duration, notes=["Audio too short to analyse."])

    sec = FRAME / AUDIO_SAMPLE_RATE
    noise = max(float(np.percentile(db, 10)), -90.0)  # clamp: digital silence would inflate SNR
    speech = float(np.percentile(db, 90))
    thresh = max(noise + 10.0, -55.0)
    active = db > thresh
    gaps = [(s, e) for s, e in _runs(~active) if (e - s) * sec >= MIN_GAP_S]
    long_pauses = [
        SilenceSpan(start_s=round(s * sec, 1), duration_s=round((e - s) * sec, 1))
        for s, e in gaps
        if (e - s) * sec >= LONG_PAUSE_S
    ]
    snr = round(speech - noise, 1)
    clipping = float(np.mean(np.abs(x) >= 0.999))
    notes = []
    if speech < -60:
        notes.append("Recording is almost silent.")
    if clipping > 0.001:
        notes.append("Audio clipping detected (distortion on loud passages).")
    if speech < -60:
        clarity = "unknown"  # nothing audible to judge
    elif snr >= 25 and clipping < 0.001:
        clarity = "good"
    elif snr >= 15:
        clarity = "fair"
    else:
        clarity = "poor"  # speech barely separable from background noise
    return AudioMetrics(
        duration_s=round(duration, 1),
        speech_activity_ratio=round(float(active.mean()), 3),
        noise_floor_dbfs=round(noise, 1),
        speech_level_dbfs=round(speech, 1),
        snr_db=snr,
        loudness_std_db=round(float(np.std(db[active])) if active.any() else 0.0, 1),
        clipping_ratio=round(clipping, 5),
        long_pauses=long_pauses[:25],
        long_pause_count=len(long_pauses),
        longest_pause_s=max((p.duration_s for p in long_pauses), default=0.0),
        total_silence_s=round(sum((e - s) * sec for s, e in gaps), 1),
        clarity=clarity,
        notes=notes,
    )


def pitch_hz(x: np.ndarray, fmin: float = 70, fmax: float = 500) -> float | None:
    """Median F0 of voiced frames (autocorrelation). None when the clip is not clearly voiced."""
    win = int(0.04 * AUDIO_SAMPLE_RATE)
    lag_min, lag_max = int(AUDIO_SAMPLE_RATE / fmax), int(AUDIO_SAMPLE_RATE / fmin)
    starts = list(range(0, max(len(x) - win, 0), win))
    if not starts:
        return None
    starts = starts[:: max(1, len(starts) // 80)]
    f0s = []
    for s in starts:
        fr = x[s : s + win].astype(np.float64)
        if np.sqrt(np.mean(fr**2)) < 0.01:
            continue
        fr -= fr.mean()
        ac = np.correlate(fr, fr, mode="full")[win - 1 :]
        if ac[0] <= 0:
            continue
        lag = int(np.argmax(ac[lag_min:lag_max])) + lag_min
        if ac[lag] / ac[0] > 0.45:
            f0s.append(AUDIO_SAMPLE_RATE / lag)
    return float(np.median(f0s)) if len(f0s) >= 3 else None
