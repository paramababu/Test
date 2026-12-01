"""Signal-level audio analysis: loudness, silence, noise, clipping and voice pitch.

Everything here runs locally on numpy - no audio leaves the server at this stage.
"""
from __future__ import annotations

import numpy as np

from .media import SAMPLE_RATE

FRAME = int(0.03 * SAMPLE_RATE)  # 30 ms


def _frame_db(x: np.ndarray) -> np.ndarray:
    n = len(x) // FRAME
    if n == 0:
        return np.array([-120.0])
    fr = x[: n * FRAME].reshape(n, FRAME)
    rms = np.sqrt(np.mean(fr**2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-12)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Start/end indices of consecutive True runs."""
    if not mask.any():
        return []
    d = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def signal_metrics(x: np.ndarray) -> dict:
    db = _frame_db(x)
    sec_per_frame = FRAME / SAMPLE_RATE
    noise_floor = max(float(np.percentile(db, 10)), -90.0)  # digital silence would inflate SNR
    speech_level = float(np.percentile(db, 90))
    thresh = max(noise_floor + 10, -55)
    active = db > thresh
    # Smooth: treat gaps shorter than 0.5 s as speech pauses, not silence.
    silent_runs = [(s, e) for s, e in _runs(~active) if (e - s) * sec_per_frame >= 0.5]
    long_silences = [(s * sec_per_frame, (e - s) * sec_per_frame) for s, e in silent_runs
                     if (e - s) * sec_per_frame >= 8]
    return {
        "speech_activity_ratio": round(float(active.mean()), 3),
        "noise_floor_db": round(noise_floor, 1),
        "speech_level_db": round(speech_level, 1),
        "snr_estimate_db": round(speech_level - noise_floor, 1),
        "clipping_ratio": round(float(np.mean(np.abs(x) > 0.99)), 5),
        "loudness_variation_db": round(float(np.std(db[active])) if active.any() else 0.0, 1),
        "long_silences": [{"start_s": round(s, 1), "length_s": round(l, 1)} for s, l in long_silences[:20]],
        "n_long_silences": len(long_silences),
        "longest_silence_s": round(max((l for _, l in long_silences), default=0.0), 1),
    }


def pitch_hz(x: np.ndarray, fmin: float = 70, fmax: float = 500) -> float | None:
    """Median F0 of the voiced frames in a clip, by autocorrelation. None if unvoiced."""
    win = int(0.04 * SAMPLE_RATE)
    hop = win
    lag_min, lag_max = int(SAMPLE_RATE / fmax), int(SAMPLE_RATE / fmin)
    f0s = []
    starts = range(0, max(len(x) - win, 0), hop)
    # Cap work per clip: look at at most 80 evenly spaced frames.
    starts = list(starts)[:: max(1, len(starts) // 80)] if starts else []
    for s in starts:
        fr = x[s: s + win]
        if np.sqrt(np.mean(fr**2)) < 0.01:
            continue
        fr = fr - fr.mean()
        ac = np.correlate(fr, fr, mode="full")[win - 1:]
        if ac[0] <= 0:
            continue
        seg = ac[lag_min:lag_max]
        if len(seg) == 0:
            continue
        lag = int(np.argmax(seg)) + lag_min
        if ac[lag] / ac[0] > 0.45:  # clearly periodic -> voiced
            f0s.append(SAMPLE_RATE / lag)
    return float(np.median(f0s)) if len(f0s) >= 3 else None
