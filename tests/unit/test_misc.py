import os

import pytest

from classinsight.config.settings import Settings
from classinsight.core.exceptions import ClassInsightError, ValidationError
from classinsight.ui.components import html_parts as widgets
from classinsight.utils.cleanup import temp_workspace


def test_temp_workspace_removed_after_success(tmp_path):
    with temp_workspace(str(tmp_path)) as d:
        open(os.path.join(d, "x.mp4"), "wb").write(b"1")
        assert oct(os.stat(d).st_mode)[-3:] == "700"
    assert not os.path.exists(d) and os.listdir(tmp_path) == []


def test_temp_workspace_removed_after_failure(tmp_path):
    with pytest.raises(RuntimeError), temp_workspace(str(tmp_path)) as d:
        os.makedirs(os.path.join(d, "frames"))
        raise RuntimeError("boom")
    assert os.listdir(tmp_path) == []


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("CLASSINSIGHT_ALLOWED_EXTENSIONS", "mp4, MOV")
    monkeypatch.setenv("CLASSINSIGHT_DIMENSION_WEIGHTS", '{"pace_flow": 2, "audio_delivery": 1}')
    monkeypatch.setenv("CLASSINSIGHT_MAX_UPLOAD_MB", "10")
    s = Settings(_env_file=None)
    assert s.allowed_extensions == (".mp4", ".mov")
    assert s.dimension_weights == {"pace_flow": 2, "audio_delivery": 1}
    assert s.max_upload_bytes == 10 * 1024 * 1024
    assert s.allow_url_input is False  # off unless explicitly enabled


def test_errors_have_safe_messages():
    e = ValidationError(detail="/secret/path")
    assert "/secret" not in e.user_message and e.detail == "/secret/path"
    assert ClassInsightError("custom").user_message == "custom"


def test_widgets_escape_html():
    assert "<script>" not in widgets.bullet_list(["<script>alert(1)</script>"])
    assert "&lt;b&gt;" in widgets.card("<b>", "")
    assert widgets.mmss(3725) == "1:02:05" and widgets.mmss(65) == "01:05" and widgets.mmss(None) == "—"
    assert widgets.human_size(2048) == "2.0 KB" and widgets.human_size(10) == "10 B"
    assert "79.8" in widgets.score_ring(79.84, "Good")
    t = {"Excellent": 80, "Good": 60, "Average": 40, "Poor": 0}
    assert widgets.band_color(85, t) == widgets.CATEGORY_COLOR["Excellent"]
    assert widgets.band_color(10, t) == widgets.CATEGORY_COLOR["Poor"]
