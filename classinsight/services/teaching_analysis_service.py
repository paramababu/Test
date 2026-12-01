"""Deterministic teaching signals from the transcript (no AI).

Speaker tagging is a pitch heuristic: the dominant voice (by talk time) is taken as the
teacher; segments whose median pitch differs by more than PITCH_TOLERANCE are tagged
"other" (usually a student - children's voices are markedly higher). It is approximate,
so the result carries a reliability flag and the AI is told it is a guess.
"""

from __future__ import annotations

import itertools
import re

import numpy as np

from classinsight.core.constants import AUDIO_SAMPLE_RATE
from classinsight.models.media import TeachingSignals, Transcript
from classinsight.services.audio_service import pitch_hz

PITCH_TOLERANCE = 0.22

PRAISE = re.compile(
    r"\b(well done|good job|great job|excellent|awesome|brilliant|very good|good work|nice work|"
    r"perfect|fantastic|great answer|that's right|that is right|correct|super)\b",
    re.I,
)
CHECKS = re.compile(
    r"(does (that|this|it) make sense|do you understand|any questions|is (that|this|it) clear|"
    r"can you (tell|explain|show|try)|what do you think|why do you think|how did you|"
    r"are you with me|got it\?|ok(ay)?\?|right\?)",
    re.I,
)


def tag_speakers(transcript: Transcript, audio: np.ndarray | None) -> bool:
    """Assign speaker_guess per segment. Returns whether the tagging is considered reliable."""
    segs = transcript.segments
    if not segs or audio is None or audio.size == 0:
        return False
    for s in segs:
        clip = audio[int(s.start_s * AUDIO_SAMPLE_RATE) : int(s.end_s * AUDIO_SAMPLE_RATE)]
        s.pitch_hz = round(p, 1) if (p := pitch_hz(clip)) else None
    voiced = [(s.pitch_hz, s.end_s - s.start_s) for s in segs if s.pitch_hz]
    if len(voiced) < 3:
        return False
    f0 = np.array([v[0] for v in voiced])
    w = np.array([v[1] for v in voiced])
    order = np.argsort(f0)
    cum = np.cumsum(w[order])
    teacher_f0 = float(f0[order][np.searchsorted(cum, cum[-1] / 2)])
    for s in segs:
        if s.pitch_hz is None:
            s.speaker_guess = "unknown"
        elif abs(s.pitch_hz - teacher_f0) / teacher_f0 > PITCH_TOLERANCE:
            s.speaker_guess = "other"
        else:
            s.speaker_guess = "teacher"
    return sum(s.pitch_hz is not None for s in segs) / len(segs) >= 0.6


def compute_signals(transcript: Transcript, duration_s: float, tagging_reliable: bool) -> TeachingSignals:
    segs = transcript.segments
    if not segs:
        return TeachingSignals(notes=["No transcript available: interaction signals could not be computed."])
    mins = max(duration_s / 60, 1e-6)
    teacher = [s for s in segs if s.speaker_guess != "other"]
    other = [s for s in segs if s.speaker_guess == "other"]
    t_time = sum(s.end_s - s.start_s for s in teacher)
    o_time = sum(s.end_s - s.start_s for s in other)
    t_words = sum(len(s.text.split()) for s in teacher)
    questions = sum(s.text.count("?") for s in teacher)
    switches = sum(
        1 for a, b in itertools.pairwise(segs) if (a.speaker_guess == "other") != (b.speaker_guess == "other")
    )
    longest = 0.0
    start = None
    for s in segs:
        if s.speaker_guess == "other":
            start = None
            continue
        start = s.start_s if start is None else start
        longest = max(longest, s.end_s - start)
    notes = []
    if not tagging_reliable:
        notes.append("Speaker tagging unreliable (too few voiced segments); teacher/student split is not meaningful.")
    if not other:
        notes.append("No second voice detected - students may be muted, inaudible or on a separate audio channel.")
    return TeachingSignals(
        words_total=transcript.word_count,
        teacher_words_per_min=round(t_words / (t_time / 60), 1) if t_time > 5 else None,
        teacher_questions=questions,
        teacher_questions_per_10min=round(questions / mins * 10, 1),
        other_voice_segments=len(other),
        other_voice_talk_ratio=round(o_time / max(t_time + o_time, 1e-6), 2),
        speaker_switches_per_10min=round(switches / mins * 10, 1),
        praise_phrases=sum(len(PRAISE.findall(s.text)) for s in segs),
        comprehension_checks=sum(len(CHECKS.findall(s.text)) for s in teacher),
        longest_teacher_stretch_s=round(longest, 1),
        speaker_tagging_reliable=tagging_reliable,
        notes=notes,
    )
