"""Local speech-to-text with faster-whisper, plus an approximate teacher/student split.

Speaker split heuristic: the teacher is assumed to be the dominant voice. We take the
talk-time-weighted median pitch of all segments as the teacher's pitch; segments whose
pitch differs by more than ~22% are tagged as "other voice" (usually a student - children
speak noticeably higher). It is approximate and the UI says so.
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

from .audio import pitch_hz
from .media import SAMPLE_RATE


@lru_cache(maxsize=1)
def _model(size: str):
    from faster_whisper import WhisperModel

    return WhisperModel(size, device="cpu", compute_type="int8")


def transcribe(x: np.ndarray, model_size: str | None = None) -> dict:
    size = model_size or os.environ.get("WHISPER_MODEL", "base")
    segments, info = _model(size).transcribe(x, vad_filter=True, beam_size=1)
    segs = []
    for s in segments:
        text = s.text.strip()
        if not text:
            continue
        clip = x[int(s.start * SAMPLE_RATE): int(s.end * SAMPLE_RATE)]
        segs.append({
            "start": round(s.start, 1), "end": round(s.end, 1), "text": text,
            "f0": pitch_hz(clip), "no_speech_prob": round(s.no_speech_prob, 2),
        })
    _tag_speakers(segs)
    return {"language": info.language, "language_prob": round(info.language_probability, 2), "segments": segs}


def _tag_speakers(segs: list[dict]) -> None:
    voiced = [(s["f0"], s["end"] - s["start"]) for s in segs if s["f0"]]
    if not voiced:
        for s in segs:
            s["speaker"] = "T?"
        return
    f0, w = np.array([v[0] for v in voiced]), np.array([v[1] for v in voiced])
    order = np.argsort(f0)
    cum = np.cumsum(w[order])
    teacher_f0 = float(f0[order][np.searchsorted(cum, cum[-1] / 2)])
    for s in segs:
        if s["f0"] is None:
            s["speaker"] = "T?"
        elif abs(s["f0"] - teacher_f0) / teacher_f0 > 0.22:
            s["speaker"] = "S"  # other voice, most likely a student
        else:
            s["speaker"] = "T"
    segs[0]["teacher_f0"] = round(teacher_f0)


def transcript_metrics(tr: dict, duration_s: float) -> dict:
    segs = tr["segments"]
    if not segs:
        return {"words_total": 0, "note": "no intelligible speech detected"}
    t_time = sum(s["end"] - s["start"] for s in segs if s["speaker"] != "S")
    s_time = sum(s["end"] - s["start"] for s in segs if s["speaker"] == "S")
    words = sum(len(s["text"].split()) for s in segs)
    t_words = sum(len(s["text"].split()) for s in segs if s["speaker"] != "S")
    questions = [s for s in segs if s["speaker"] != "S" and "?" in s["text"]]
    turns = sum(1 for a, b in zip(segs, segs[1:]) if (a["speaker"] == "S") != (b["speaker"] == "S"))
    # Longest stretch of uninterrupted teacher talk (monologue).
    longest, cur_start = 0.0, None
    for s in segs:
        if s["speaker"] != "S":
            cur_start = s["start"] if cur_start is None else cur_start
            longest = max(longest, s["end"] - cur_start)
        else:
            cur_start = None
    mins = max(duration_s / 60, 1e-6)
    return {
        "words_total": words,
        "teacher_talk_ratio": round(t_time / max(t_time + s_time, 1e-6), 2),
        "student_talk_ratio": round(s_time / max(t_time + s_time, 1e-6), 2),
        "teacher_words_per_min_speaking": round(t_words / max(t_time / 60, 1e-6)),
        "teacher_questions": len(questions),
        "teacher_questions_per_10min": round(len(questions) / mins * 10, 1),
        "speaker_turns_per_10min": round(turns / mins * 10, 1),
        "longest_teacher_monologue_s": round(longest),
        "teacher_f0_hz": segs[0].get("teacher_f0"),
        "language": tr["language"],
    }


def format_transcript(tr: dict, max_chars: int = 400_000) -> str:
    lines = [f"[{_ts(s['start'])}] {s['speaker']}: {s['text']}" for s in tr["segments"]]
    out = "\n".join(lines)
    return out if len(out) <= max_chars else out[:max_chars] + "\n[... transcript truncated ...]"


def _ts(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60:02d}:{sec % 60:02d}"
