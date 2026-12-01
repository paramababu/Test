"""End-to-end pipeline tests: real ffmpeg/OpenCV/numpy processing on generated media,
with only the external AI and the (heavy) speech model replaced by fakes."""

from __future__ import annotations

import errno
import io
import json
import os

import pytest

from classinsight.core.constants import STAGES, Category, Stage
from classinsight.core.exceptions import AIProviderError, ValidationError
from classinsight.services import scoring_service
from classinsight.services.assessment_orchestrator import AssessmentOrchestrator, run_safely
from tests.conftest import ALL_DIMS, FakeLLM, FakeTranscriber, ai_json, dim


def upload(orch, path, name="lesson.mp4", stages=None):
    data = open(path, "rb").read()

    def cb(stage, state, detail):
        if stages is not None:
            stages.append((stage, state))

    return orch.run_upload(io.BytesIO(data), name, len(data), "video/mp4", on_stage=cb)


def workdir_empty(settings):
    return os.listdir(settings.tmp_dir) == []


def test_full_pipeline(media_dir, settings):
    scores = dict(zip(ALL_DIMS, [90, 80, 70, 60, 50, 40], strict=True))
    llm = FakeLLM([ai_json(scores)])
    transcriber = FakeTranscriber()
    stages = []
    report = upload(
        AssessmentOrchestrator(settings, transcriber=transcriber, llm=llm), media_dir / "class.mp4", stages=stages
    )

    # media processing really happened
    assert report.metadata.width == 320 and report.metadata.has_audio
    assert report.audio.available and report.audio.long_pause_count == 1  # 9 s of silence in the fixture
    assert report.visual.frames_scanned >= 5 and 1 <= len(report.key_frames) <= settings.max_frames_to_ai
    assert transcriber.calls == 1 and report.transcript.segments[0].id == "S1"
    assert report.teaching.teacher_questions >= 1

    # the AI saw the real evidence: frames + transcript + metrics
    content = llm.calls[0]
    assert sum(c.kind == "image" for c in content) == len(report.key_frames)
    assert "What is half of eight?" in content[-1].text and '"long_pause_count": 1' in content[-1].text

    # deterministic scoring in Python
    a = report.assessment
    assert a is not None and a.overall_score == 70.5 and a.category == Category.GOOD
    assert a.evidence_coverage == 1.0 and a.provider == "fake-llm" and a.model == "fake-model-1"
    again = scoring_service.compute(a.dimensions, settings.dimension_weights, settings.category_thresholds)
    assert again.overall_score == a.overall_score
    assert a.dimensions[0].evidence[0].timestamp_s == 0.0
    assert a.technical_quality["audio"]["long_pause_count"] == 1

    # every stage reported, in order, and finished
    done = [s for s, st in stages if st in ("done", "skipped")]
    assert done == STAGES
    assert workdir_empty(settings)
    json.dumps(report.model_dump(), default=str)  # report is serialisable


def test_ai_not_configured_still_returns_technical_report(media_dir, settings, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    stages = []
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber()), media_dir / "class.mp4", stages=stages
    )
    assert report.assessment is None
    assert "ANTHROPIC_API_KEY" in report.ai_status
    assert (Stage.AI, "skipped") in stages and report.audio.available
    assert workdir_empty(settings)


def test_ai_failure_gives_no_fabricated_result(media_dir, settings):
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM(exc=AIProviderError("down"))),
        media_dir / "class.mp4",
    )
    assert report.assessment is None and report.ai_status == "down"


def test_invalid_ai_output_twice_gives_no_result(media_dir, settings):
    llm = FakeLLM(["garbage", "more garbage"])
    report = upload(AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=llm), media_dir / "class.mp4")
    assert report.assessment is None and "failed validation" in report.ai_status and len(llm.calls) == 2


def test_ai_with_no_verifiable_evidence_gives_no_score(media_dir, settings):
    bogus = [
        {
            "source_id": "S404",
            "evidence_type": "transcript",
            "basis": "observed",
            "observation": "invented",
            "quote": None,
            "confidence": 0.9,
        }
    ]
    data = json.loads(ai_json())
    data["dimensions"] = [dim(k, 95, evidence=bogus) for k in ALL_DIMS]
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM([json.dumps(data)])),
        media_dir / "class.mp4",
    )
    assert report.assessment is None and "No dimension" in report.ai_status


def test_partial_assessment_flags_coverage(media_dir, settings):
    data = json.loads(ai_json())
    data["dimensions"][-1] = dim("visual_support", None, assessable=False, evidence=[])
    data["dimensions"][-2] = dim("audio_delivery", None, assessable=False, evidence=[])
    data["dimensions"][-3] = dim("pace_flow", None, assessable=False, evidence=[])
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM([json.dumps(data)])),
        media_dir / "class.mp4",
    )
    a = report.assessment
    assert a.overall_score == 75.0 and a.evidence_coverage == 0.65
    assert any("65%" in lim for lim in a.limitations)


def test_transcription_failure_continues_with_limitation(media_dir, settings):
    llm = FakeLLM([ai_json()])
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber(exc=RuntimeError("model crash")), llm=llm),
        media_dir / "class.mp4",
    )
    assert not report.transcript.available
    assert any("Transcript" in lim for lim in report.limitations)
    # AI still ran on frames + metrics, but transcript citations cannot be grounded -> no score
    assert "UNAVAILABLE" in llm.calls[0][-1].text
    assert report.assessment is None


def test_video_without_audio(media_dir, settings):
    stages = []
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM()),
        media_dir / "noaudio.mp4",
        stages=stages,
    )
    assert not report.audio.available and not report.transcript.available
    assert (Stage.AUDIO, "skipped") in stages and (Stage.TRANSCRIPTION, "skipped") in stages
    assert any("no audio track" in lim for lim in report.limitations)


def test_audio_only_file(media_dir, settings):
    stages = []
    report = upload(
        AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), use_llm=False),
        media_dir / "audioonly.mp4",
        stages=stages,
    )
    assert not report.visual.available and report.key_frames == []
    assert (Stage.FRAMES, "skipped") in stages and report.ai_status.startswith("AI analysis was turned off")


def test_corrupted_upload_fails_cleanly(media_dir, settings):
    orch = AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM())
    report, err = run_safely(lambda: upload(orch, media_dir / "corrupt.mp4"))
    assert report is None and "corrupted" in err
    assert workdir_empty(settings)


def test_rejected_before_writing(settings):
    orch = AssessmentOrchestrator(settings)
    with pytest.raises(ValidationError):
        orch.run_upload(io.BytesIO(b"MZ" + b"\x00" * 100), "evil.mp4", 102)
    assert workdir_empty(settings)


def test_duration_limit_enforced(media_dir, settings):
    settings.max_duration_s = 5
    report, err = run_safely(lambda: upload(AssessmentOrchestrator(settings), media_dir / "class.mp4"))
    assert report is None and "longer than" in err and workdir_empty(settings)


def test_disk_full_message(media_dir, settings, monkeypatch):
    from classinsight.utils import file_validation

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(file_validation, "save_stream", full)
    report, err = run_safely(lambda: upload(AssessmentOrchestrator(settings), media_dir / "class.mp4"))
    assert report is None and "disk space" in err and workdir_empty(settings)


def test_url_input_disabled(settings):
    report, err = run_safely(lambda: AssessmentOrchestrator(settings).run_url("https://example.com/a.mp4"))
    assert report is None and "disabled" in err


def test_url_input_end_to_end(media_dir, settings, monkeypatch):
    from classinsight.utils import file_validation

    settings.allow_url_input = True

    def fake_download(url, dest_dir, s):
        dest = os.path.join(dest_dir, "input.video")
        open(dest, "wb").write(open(media_dir / "class.mp4", "rb").read())
        return dest

    monkeypatch.setattr(file_validation, "download_url", fake_download)
    report = AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM()).run_url("https://x.org/a")
    assert report.filename == "linked video" and report.assessment is not None
    assert workdir_empty(settings)


def test_evaluate_cli(media_dir, settings, tmp_path, monkeypatch):
    import shutil

    from classinsight import evaluate

    ds = tmp_path / "dataset"
    (ds / "Good classes").mkdir(parents=True)
    (ds / "quality issue").mkdir()
    shutil.copy(media_dir / "class.mp4", ds / "Good classes" / "a.mp4")
    shutil.copy(media_dir / "corrupt.mp4", ds / "quality issue" / "b.mp4")
    (ds / "notes.txt").write_text("ignored")
    monkeypatch.setattr(evaluate, "get_settings", lambda: settings)
    monkeypatch.setattr(
        evaluate,
        "AssessmentOrchestrator",
        lambda s: AssessmentOrchestrator(s, transcriber=FakeTranscriber(), llm=FakeLLM()),
    )
    out = tmp_path / "res.json"
    assert evaluate.main([str(ds), "--out", str(out)]) == 0
    rows = json.loads(out.read_text())
    assert [(r["file"], r["expected"], r["predicted"]) for r in rows] == [
        ("a.mp4", "Good", "Good"),
        ("b.mp4", "Poor", None),
    ]
    assert "corrupted" in rows[1]["error"]
    assert evaluate.label_for("Average ") == "Average" and evaluate.label_for("misc") is None
