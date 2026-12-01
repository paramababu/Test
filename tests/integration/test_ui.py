"""Streamlit smoke tests using the official AppTest harness (no browser)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from classinsight.services.assessment_orchestrator import AssessmentOrchestrator
from tests.conftest import FakeLLM, FakeTranscriber

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest  # Streamlit needs Python 3.11+

APP = str(Path(__file__).resolve().parents[2] / "app.py")


def test_upload_page_renders(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "ClassInsight AI" in html and "AI assessment is not configured" in html
    assert at.button[0].label == "Analyze class" and at.button[0].disabled


def test_results_page_renders(media_dir, settings):
    data = open(media_dir / "class.mp4", "rb").read()
    report = AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), llm=FakeLLM()).run_upload(
        io.BytesIO(data), "lesson.mp4", len(data)
    )
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["view"] = "results"
    at.session_state["report"] = report
    at.run()
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "lesson.mp4" in html and "ci-badge ci-Average" not in html and "Good" in html
    assert "Dimension breakdown" in html and "Technical quality" in html
    assert any("Evidence & details" in e.label for e in at.expander)


def test_results_page_without_ai(media_dir, settings):
    data = open(media_dir / "class.mp4", "rb").read()
    report = AssessmentOrchestrator(settings, transcriber=FakeTranscriber(), use_llm=False).run_upload(
        io.BytesIO(data), "lesson.mp4", len(data)
    )
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["view"] = "results"
    at.session_state["report"] = report
    at.run()
    assert not at.exception
    assert "No quality rating was produced" in " ".join(m.value for m in at.markdown)
