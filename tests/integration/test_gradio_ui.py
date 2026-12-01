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
        lambda s, use_llm=True: AssessmentOrchestrator(
            s, transcriber=FakeTranscriber(), llm=FakeLLM(), use_llm=use_llm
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
