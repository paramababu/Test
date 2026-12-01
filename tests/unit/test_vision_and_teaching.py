import base64

import cv2
import numpy as np
import pytest

from classinsight.core.constants import AUDIO_SAMPLE_RATE as SR
from classinsight.models.media import FrameSample, Transcript, TranscriptSegment
from classinsight.services import teaching_analysis_service as ta
from classinsight.services import vision_analysis_service as va


def slide(path, text, bg=245):
    img = np.full((360, 640, 3), bg, np.uint8)
    cv2.putText(img, text, (40, 180), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (20, 20, 20), 3)
    cv2.imwrite(str(path), img)


def noisy(path, seed):
    rng = np.random.default_rng(seed)
    cv2.imwrite(str(path), rng.integers(0, 255, (360, 640, 3), dtype=np.uint8))


def frames_from(tmp_path, kinds):
    frames = []
    for i, (kind, arg) in enumerate(kinds):
        p = tmp_path / f"f{i}.jpg"
        if kind == "slide":
            slide(p, arg)
        elif kind == "dark":
            cv2.imwrite(str(p), np.zeros((360, 640, 3), np.uint8))
        else:
            noisy(p, arg)
        frames.append(FrameSample(id=f"F{i + 1}", timestamp_s=i * 5.0 + 2.5, path=str(p)))
    return frames


def test_visual_metrics(tmp_path):
    frames = frames_from(
        tmp_path, [("slide", "Fractions"), ("slide", "Fractions"), ("slide", "Fractions"), ("noise", 1), ("dark", None)]
    )
    m, thumbs = va.analyse_frames(frames, 5.0)
    assert m.frames_scanned == 5
    assert m.content_on_screen_ratio == 0.6  # three slides; noise and black are not content
    assert m.dark_ratio == 0.2
    assert m.longest_static_s == 10.0  # slide repeated across 3 samples
    assert frames[1].change_from_previous == 0.0
    assert set(thumbs) == {f.id for f in frames}


def test_unreadable_frames(tmp_path):
    m, _ = va.analyse_frames([FrameSample(id="F1", timestamp_s=1, path=str(tmp_path / "missing.jpg"))], 5)
    assert not m.available


def test_key_frames_dedup_and_anchors(tmp_path):
    kinds = [("slide", "Intro")] * 4 + [("slide", "Halves")] * 4 + [("slide", "Quarters")] * 4 + [("dark", None)]
    frames = frames_from(tmp_path, kinds)
    _, thumbs = va.analyse_frames(frames, 5.0)
    keys = va.select_key_frames(frames, thumbs, k=6, dup_threshold=1.5)
    # one frame per distinct slide, dark frame excluded, chronological
    assert len(keys) == 3
    assert [k.timestamp_s for k in keys] == sorted(k.timestamp_s for k in keys)
    assert all(k.selected_for_ai for k in keys)
    assert frames[-1] not in keys


def test_key_frames_limit_and_empty(tmp_path):
    frames = frames_from(tmp_path, [("noise", i) for i in range(10)])
    _, thumbs = va.analyse_frames(frames, 5.0)
    assert len(va.select_key_frames(frames, thumbs, k=4, dup_threshold=1.5)) == 4
    assert va.select_key_frames(frames, thumbs, k=0, dup_threshold=1.5) == []
    assert va.select_key_frames([], {}, k=4, dup_threshold=1.5) == []


def test_encode_for_ai(tmp_path):
    f = frames_from(tmp_path, [("slide", "Hello")])[0]
    data = base64.b64decode(va.encode_for_ai(f, blur_faces=True))
    assert data[:2] == b"\xff\xd8"  # JPEG
    with pytest.raises(ValueError):
        va.encode_for_ai(FrameSample(id="F9", timestamp_s=0, path=str(tmp_path / "nope.jpg")), True)


def test_flat_background_ratio():
    assert va.flat_background_ratio(np.full((10, 10), 200, np.uint8)) == 1.0
    rng = np.random.default_rng(0)
    assert va.flat_background_ratio(rng.integers(0, 255, (100, 100), dtype=np.uint8)) < 0.15


# ---------------------------------------------------------------- teaching signals


def tone(sec, f):
    t = np.arange(int(sec * SR)) / SR
    return (0.5 * np.sin(2 * np.pi * f * t)).astype(np.float32)


def transcript(texts_and_times):
    segs = [
        TranscriptSegment(id=f"S{i + 1}", start_s=s, end_s=e, text=t) for i, (s, e, t) in enumerate(texts_and_times)
    ]
    return Transcript(available=True, provider="t", segments=segs)


def test_speaker_tagging_by_pitch():
    audio = np.concatenate([tone(4, 120), tone(1, 300), tone(4, 125), tone(1, 310), tone(2, 118)])
    tr = transcript([(0, 4, "Teacher explains"), (4, 5, "Four"), (5, 9, "Well done"), (9, 10, "Yes"), (10, 12, "Okay")])
    assert ta.tag_speakers(tr, audio) is True
    assert [s.speaker_guess for s in tr.segments] == ["teacher", "other", "teacher", "other", "teacher"]


def test_speaker_tagging_unreliable_without_audio():
    tr = transcript([(0, 1, "hi")])
    assert ta.tag_speakers(tr, None) is False
    assert ta.tag_speakers(tr, np.zeros(SR, dtype=np.float32)) is False


def test_compute_signals():
    tr = transcript(
        [
            (0, 10, "Today we learn fractions. What is half of eight?"),
            (10, 11, "Four!"),
            (11, 15, "Well done! Does that make sense?"),
            (15, 16, "Yes"),
            (16, 30, "Great job everyone."),
        ]
    )
    for s, who in zip(tr.segments, ["teacher", "other", "teacher", "other", "teacher"], strict=True):
        s.speaker_guess = who
    sig = ta.compute_signals(tr, 60.0, tagging_reliable=True)
    assert sig.teacher_questions == 2
    assert sig.teacher_questions_per_10min == 20.0
    assert sig.other_voice_segments == 2
    assert sig.other_voice_talk_ratio == pytest.approx(2 / 30, abs=0.01)
    assert sig.praise_phrases == 2
    assert sig.comprehension_checks == 1
    assert sig.speaker_switches_per_10min == 40.0
    assert sig.longest_teacher_stretch_s == 14.0
    assert sig.notes == []


def test_signals_without_transcript_or_second_voice():
    assert "No transcript" in ta.compute_signals(Transcript(available=False, provider="x"), 60, False).notes[0]
    tr = transcript([(0, 3, "Hello class")])
    sig = ta.compute_signals(tr, 60, False)
    assert any("unreliable" in n for n in sig.notes) and any("No second voice" in n for n in sig.notes)
