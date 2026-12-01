"""End-to-end feature extraction for one recording."""
from __future__ import annotations

import shutil
import time
from typing import Callable

from . import audio, media, transcribe, visual

# Compact numeric features used for calibration / nearest-reference comparison.
KEY_FEATURES = [
    "speech_activity_ratio", "snr_estimate_db", "longest_silence_s", "n_long_silences_per_10min",
    "teacher_talk_ratio", "student_talk_ratio", "teacher_questions_per_10min",
    "speaker_turns_per_10min", "longest_teacher_monologue_s", "teacher_words_per_min_speaking",
    "face_visible_ratio", "content_on_screen_ratio", "static_screen_ratio", "scene_changes_per_10min",
]


def analyse(path: str, progress: Callable[[str, float], None] | None = None,
            whisper_model: str | None = None, frame_every_s: float = 2.0) -> dict:
    progress = progress or (lambda msg, frac: None)
    work = media.new_workdir()
    t0 = time.time()
    try:
        progress("Reading file", 0.02)
        info = media.probe(path)
        if not info["has_audio"] and not info["has_video"]:
            raise ValueError("The file has no audio or video stream.")
        dur = info["duration_s"]

        sig, tr, tm = {}, {"segments": [], "language": None}, {}
        if info["has_audio"]:
            progress("Extracting audio", 0.05)
            x = media.extract_audio(path)
            dur = dur or len(x) / media.SAMPLE_RATE
            sig = audio.signal_metrics(x)
            sig["n_long_silences_per_10min"] = round(sig["n_long_silences"] / max(dur / 600, 1e-6), 2)
            progress("Transcribing speech (the slowest step)", 0.12)
            tr = transcribe.transcribe(x, whisper_model)
            tm = transcribe.transcript_metrics(tr, dur)

        vis, tl = {}, []
        if info["has_video"]:
            progress("Analysing what is on screen", 0.75)
            frames = media.extract_frames(path, work, every_s=frame_every_s)
            vis = visual.analyse_frames(frames)
            tl = visual.timeline(vis)
            kf = visual.key_frames(vis)
        else:
            kf = []

        progress("Features ready", 0.85)
        flat = {**sig, **tm, **{k: v for k, v in vis.items() if not k.startswith("_")}}
        return {
            "info": info,
            "duration_s": round(dur, 1),
            "audio": sig,
            "speech": tm,
            "visual": {k: v for k, v in vis.items() if not k.startswith("_")},
            "screen_timeline": tl,
            "transcript": tr,
            "transcript_text": transcribe.format_transcript(tr),
            "key_frames": kf,
            "features": {k: flat.get(k) for k in KEY_FEATURES},
            "processing_s": round(time.time() - t0, 1),
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
