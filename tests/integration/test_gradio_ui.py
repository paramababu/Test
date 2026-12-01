"""Tests for the Gradio front end and the shared HTML report renderer."""

from __future__ import annotations

import io
import json
import os
import shutil

import pytest

from classinsight.core.constants import Stage
from classinsight.services.assessment_orchestrator import AssessmentOrchestrator
from classinsight.ui.report_html import error_html, report_html, stages_html
from tests.conftest import FakeLLM, FakeTranscriber

gradio_app = pytest.importorskip("gradio_app")


def run(media_dir, settings, **kw):
    data = open(media_dir / "class.mp4", "rb").read()
    return AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), **kw).run_upload(
        io.BytesIO(data), "lesson.mp4", len(data)
    )


def test_report_html_with_assessment(media_dir, settings):
    html = report_html(run(media_dir, settings, llm=FakeLLM()), settings.category_thresholds)
    assert "lesson.mp4" in html and "ci-badge ci-Good" in html and "Dimension breakdown" in html
    assert "Evidence &amp; details" in html and "Technical quality" in html and "Show transcript" in html


def test_report_html_without_ai_and_escaping(media_dir, settings):
    report = run(media_dir, settings, use_llm=False)
    report.filename = "<script>x</script>.mp4"
    html = report_html(report, settings.category_thresholds)
    assert "No quality rating was produced" in html and "<script>" not in html


def test_stage_and_error_html():
    html = stages_html({Stage.VALIDATION: ("done", "ok <b>")})
    assert "Done · ok &lt;b&gt;" in html and html.count("Waiting") == 7
    assert "&lt;x&gt;" in error_html("<x>")


@pytest.fixture
def patched(monkeypatch, settings):
    monkeypatch.setattr(gradio_app, "get_settings", lambda: settings)
    monkeypatch.setattr(
        gradio_app,
        "AssessmentOrchestrator",
        lambda s, llm=None, use_llm=True: AssessmentOrchestrator(
            s, transcriber=FakeTranscriber(), llm=llm or FakeLLM(), use_llm=use_llm
        ),
    )
    return settings


def test_analyse_streams_stages_and_returns_report(media_dir, patched, tmp_path):
    upload = tmp_path / "lesson.mp4"
    shutil.copy(media_dir / "class.mp4", upload)
    outputs = list(gradio_app.analyse(str(upload), True))
    assert len(outputs) > 3  # progress was streamed while work ran
    stages, report, download = outputs[-1]
    assert "Analysis complete" in stages and "Dimension breakdown" in report
    exported = json.load(open(download["value"]))
    assert "transcript" not in exported and exported["assessment"]["category"] == "Good"
    assert not upload.exists()  # Gradio's copy of the upload is deleted after analysis


def test_analyse_errors(media_dir, patched, tmp_path):
    assert "choose a recording" in list(gradio_app.analyse(None, True))[-1][0]
    bad = tmp_path / "corrupt.mp4"
    shutil.copy(media_dir / "corrupt.mp4", bad)
    stages, report, _ = list(gradio_app.analyse(str(bad), True))[-1]
    assert "Analysis stopped" in stages and "corrupted" in report and not bad.exists()


def test_old_reports_purged(tmp_path, monkeypatch):
    monkeypatch.setattr(gradio_app, "REPORT_DIR", str(tmp_path / "r"))
    gradio_app._purge_old_reports()
    old = tmp_path / "r" / "old.json"
    old.write_text("{}")
    os.utime(old, (0, 0))
    gradio_app._purge_old_reports()
    assert not old.exists()


def test_build_ui(patched):
    demo = gradio_app.build()
    assert demo.title == "ClassInsight AI"


def test_zerogpu_placeholder_registered_when_spaces_available(monkeypatch):
    import importlib
    import sys
    import types

    registered = []
    fake = types.ModuleType("spaces")

    def gpu(**kwargs):
        def deco(fn):
            registered.append((fn.__name__, kwargs))
            return fn

        return deco

    fake.GPU = gpu
    monkeypatch.setitem(sys.modules, "spaces", fake)
    mod = importlib.reload(gradio_app)
    assert registered == [("_zerogpu_startup_check", {"duration": 5})]
    assert mod._zerogpu_startup_check() is None
    monkeypatch.delitem(sys.modules, "spaces")
    importlib.reload(gradio_app)


def test_provider_controls(patched, monkeypatch):
    from classinsight.ai import provider_factory

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    choices = gradio_app.provider_choices(patched)
    assert [v for _, v in choices] == ["anthropic", "gemini"]  # no server key -> users bring their own
    monkeypatch.setenv("GEMINI_API_KEY", "server-key")
    assert [v for _, v in gradio_app.provider_choices(patched)] == ["server", "anthropic", "gemini"]
    monkeypatch.delenv("GEMINI_API_KEY")
    update, status = gradio_app.on_provider_change("gemini")
    assert update["visible"] is True and update["value"] == "" and status == ""
    assert gradio_app.on_provider_change("server")[0]["visible"] is False
    monkeypatch.setattr(provider_factory, "check_provider", lambda s, c, k: (True, "Key works · <x>"))
    monkeypatch.setattr(gradio_app, "check_provider", provider_factory.check_provider)
    html = gradio_app.test_key("gemini", "k")
    assert "✓" in html and "&lt;x&gt;" in html


def test_analyse_with_user_key_uses_selected_provider(media_dir, patched, tmp_path, monkeypatch):
    seen = {}

    def fake_build(settings, choice, key):
        seen["args"] = (choice, key)
        return FakeLLM()

    monkeypatch.setattr(gradio_app, "build_provider", fake_build)
    monkeypatch.setattr(
        gradio_app,
        "AssessmentOrchestrator",
        lambda s, llm=None, use_llm=True: AssessmentOrchestrator(
            s, transcriber=FakeTranscriber(), llm=llm, use_llm=use_llm
        ),
    )
    upload = tmp_path / "lesson.mp4"
    shutil.copy(media_dir / "class.mp4", upload)
    stages, report, _ = list(gradio_app.analyse(str(upload), True, "gemini", "user-key"))[-1]
    assert seen["args"] == ("gemini", "user-key") and "Dimension breakdown" in report
    assert "user-key" not in report and "user-key" not in stages


def test_analyse_missing_key_fails_fast(media_dir, patched, tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    upload = tmp_path / "lesson.mp4"
    shutil.copy(media_dir / "class.mp4", upload)
    out = list(gradio_app.analyse(str(upload), True, "gemini", ""))
    assert len(out) == 1 and "Enter a Google Gemini API key" in out[0][0] and not upload.exists()


def test_analyse_worker_crash_is_reported(media_dir, patched, tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bug")

    monkeypatch.setattr(gradio_app, "AssessmentOrchestrator", boom)
    upload = tmp_path / "lesson.mp4"
    shutil.copy(media_dir / "class.mp4", upload)
    stages, report, _ = list(gradio_app.analyse(str(upload), False))[-1]
    assert "unexpected error" in report and not upload.exists()
