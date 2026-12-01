import subprocess

import pytest

from classinsight.core.exceptions import MediaProcessingError, ValidationError
from classinsight.models.media import VideoMetadata
from classinsight.services import frame_extraction_service, video_service


def test_probe_real_video(media_dir, settings):
    m = video_service.probe(str(media_dir / "class.mp4"), settings)
    assert m.has_video and m.has_audio
    assert (m.width, m.height) == (320, 180)
    assert 11.5 <= m.duration_s <= 12.5
    assert m.fps == 10
    assert m.video_codec == "h264" and m.audio_codec == "aac"
    assert m.resolution == "320x180"


def test_probe_missing_audio_and_video(media_dir, settings):
    assert not video_service.probe(str(media_dir / "noaudio.mp4"), settings).has_audio
    a = video_service.probe(str(media_dir / "audioonly.mp4"), settings)
    assert a.has_audio and not a.has_video and a.resolution == "n/a"


def test_probe_corrupted(media_dir, settings):
    with pytest.raises(MediaProcessingError):
        video_service.probe(str(media_dir / "corrupt.mp4"), settings)


def test_parse_probe_edge_cases():
    info = {
        "format": {"duration": "nan"},
        "streams": [
            {"codec_type": "video", "disposition": {"attached_pic": 1}},  # cover art is not a video
            {"codec_type": "audio", "duration": "7.5", "sample_rate": "44100", "channels": 2, "codec_name": "aac"},
        ],
    }
    m = video_service.parse_probe(info, 100)
    assert not m.has_video and m.has_audio
    assert m.duration_s == 7.5 and m.audio_sample_rate == 44100


@pytest.mark.parametrize(
    "rate,expected", [("30/1", 30.0), ("30000/1001", 29.97), ("0/0", None), ("x", None), (None, None)]
)
def test_fps_parsing(rate, expected):
    assert video_service._fps(rate) == expected


def meta(**kw):
    base = dict(file_size_bytes=1, duration_s=60, has_video=True, has_audio=True)
    base.update(kw)
    return VideoMetadata(**base)


def test_validate_media_limits(settings):
    assert video_service.validate_media(meta(), settings) == []
    with pytest.raises(ValidationError, match="no audio or video"):
        video_service.validate_media(meta(has_video=False, has_audio=False), settings)
    with pytest.raises(ValidationError, match="duration"):
        video_service.validate_media(meta(duration_s=0), settings)
    with pytest.raises(ValidationError, match="shorter"):
        video_service.validate_media(meta(duration_s=0.5), settings)
    with pytest.raises(ValidationError, match="longer"):
        video_service.validate_media(meta(duration_s=settings.max_duration_s + 1), settings)


def test_validate_media_warnings(settings):
    w = video_service.validate_media(meta(has_audio=False), settings)
    assert "no audio track" in w[0]
    w = video_service.validate_media(meta(has_video=False), settings)
    assert "no video track" in w[0]


def test_check_decodable(media_dir, settings):
    path = str(media_dir / "class.mp4")
    video_service.check_decodable(path, video_service.probe(path, settings), settings)  # no error
    with pytest.raises(MediaProcessingError):
        video_service.check_decodable(str(media_dir / "corrupt.mp4"), meta(), settings)


def test_run_tool_timeout(monkeypatch):
    def boom(*a, **k):
        raise subprocess.TimeoutExpired("ffmpeg", 1)

    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(MediaProcessingError, match="timed out"):
        video_service.run_tool(["ffmpeg"], 1, "Failed")


def test_run_tool_missing_binary():
    with pytest.raises(MediaProcessingError, match="not installed"):
        video_service.run_tool(["definitely-not-a-real-binary-xyz"], 1, "Failed")


def test_require_tools_missing(monkeypatch):
    monkeypatch.setattr(video_service.shutil, "which", lambda t: None)
    with pytest.raises(MediaProcessingError, match="not installed"):
        video_service.require_tools()


def test_frame_extraction(media_dir, settings, tmp_path):
    frames = frame_extraction_service.extract_frames(str(media_dir / "class.mp4"), 12.0, str(tmp_path), settings)
    assert 5 <= len(frames) <= 6
    ts = [f.timestamp_s for f in frames]
    assert ts == sorted(ts) and ts[0] == 1.0 and all(t <= 12 for t in ts)
    assert [f.id for f in frames][:2] == ["F1", "F2"]


def test_frame_interval_widens_for_long_videos(settings):
    settings.max_frames_scanned = 100
    assert frame_extraction_service.effective_interval(3600, settings) == 36
    assert frame_extraction_service.effective_interval(10, settings) == settings.frame_interval_s


def test_frame_extraction_without_video(media_dir, settings, tmp_path):
    with pytest.raises(MediaProcessingError):
        frame_extraction_service.extract_frames(str(media_dir / "audioonly.mp4"), 6.0, str(tmp_path), settings)
