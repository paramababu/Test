"""Shared fixtures. Test media is generated on the fly with ffmpeg (never committed)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from classinsight.config.settings import Settings


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True)


@pytest.fixture
def settings(tmp_path) -> Settings:
    work = tmp_path / "work"
    work.mkdir()
    return Settings(
        tmp_dir=str(work),
        frame_interval_s=2.0,
        max_frames_to_ai=4,
        min_duration_s=1.0,
        max_upload_mb=50,
        max_duration_s=600,
        _env_file=None,
    )


@pytest.fixture(scope="session")
def media_dir(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("media")
    # 12 s test pattern + audio: 3 s tone, 9 s silence (-> one long pause), at 220 Hz.
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x180:rate=10",
        "-f",
        "lavfi",
        "-i",
        "aevalsrc='if(lt(t,3),0.5*sin(2*PI*220*t),0)':s=16000:d=12",
        "-t",
        "12",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(d / "class.mp4"),
    )
    # video without audio
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x180:rate=10",
        "-t",
        "6",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(d / "noaudio.mp4"),
    )
    # audio-only MP4
    ffmpeg(
        "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=16000:duration=6", "-c:a", "aac", str(d / "audioonly.mp4")
    )
    # corrupted: valid MP4 signature followed by garbage
    (d / "corrupt.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00garbage" * 2000)
    return d


@dataclass
class Seg:
    start: float
    end: float
    text: str


class FakeTranscriber:
    name = "fake-transcriber"

    def __init__(self, segments=None, language="en", prob=0.99, exc: Exception | None = None):
        self.segments = (
            segments
            if segments is not None
            else [
                Seg(0.0, 1.5, "Good morning everyone, today we learn about fractions."),
                Seg(1.6, 2.9, "What is half of eight?"),
                Seg(3.0, 3.4, "Four!"),
                Seg(3.5, 5.0, "Well done. Does that make sense?"),
            ]
        )
        self.language, self.prob, self.exc = language, prob, exc
        self.calls = 0

    def transcribe(self, audio, language):
        self.calls += 1
        if self.exc:
            raise self.exc
        return list(self.segments), self.language, self.prob


def dim(name, score=75, evidence=None, assessable=True, confidence=0.8):
    return {
        "dimension": name,
        "assessable": assessable,
        "score": score if assessable else None,
        "confidence": confidence,
        "summary": f"{name} summary",
        "strengths": ["s"],
        "improvements": ["i"],
        "evidence": evidence
        if evidence is not None
        else [
            {
                "source_id": "S1",
                "evidence_type": "transcript",
                "basis": "observed",
                "observation": "Opens the lesson clearly.",
                "quote": "today we learn about fractions",
                "confidence": 0.9,
            }
        ],
        "limitations": [],
    }


ALL_DIMS = [
    "explanation_clarity",
    "engagement_delivery",
    "interaction_participation",
    "pace_flow",
    "audio_delivery",
    "visual_support",
]


def ai_json(scores: dict[str, int] | None = None, **overrides) -> str:
    scores = scores or dict.fromkeys(ALL_DIMS, 75)
    data = {
        "summary": "A clear and interactive short lesson on fractions.",
        "dimensions": [dim(k, v) for k, v in scores.items()],
        "strengths": ["Clear opening"],
        "improvements": ["More practice"],
        "unknowns": [],
        "limitations": [],
    }
    data.update(overrides)
    return json.dumps(data)


class FakeLLM:
    name = "fake-llm"
    model = "fake-model-1"

    def __init__(self, responses: list[str] | None = None, exc: Exception | None = None):
        self.responses = list(responses or [ai_json()])
        self.exc = exc
        self.calls: list[list] = []

    def generate_json(self, system, content):
        self.calls.append(content)
        if self.exc:
            raise self.exc
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
