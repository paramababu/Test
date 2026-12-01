"""ffprobe / ffmpeg wrappers: metadata, media validation and decodability checks."""

from __future__ import annotations

import json
import os
import shutil
import subprocess

from classinsight.config.settings import Settings
from classinsight.core.exceptions import MediaProcessingError, ValidationError
from classinsight.core.logging import get_logger
from classinsight.models.media import VideoMetadata

log = get_logger(__name__)


def require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise MediaProcessingError(f"{tool} is not installed on the server.")


def run_tool(cmd: list[str], timeout: float, error: str) -> subprocess.CompletedProcess:
    """Run ffmpeg/ffprobe with a timeout. Raises MediaProcessingError with a safe message."""
    try:
        return subprocess.run(cmd, check=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise MediaProcessingError(f"{error} (timed out).", detail=str(e)) from e
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")[-500:] if e.stderr else ""
        raise MediaProcessingError(error, detail=stderr) from e
    except FileNotFoundError as e:
        raise MediaProcessingError(f"{cmd[0]} is not installed on the server.") from e


def _float(v) -> float | None:
    try:
        f = float(v)
        return f if f == f and f >= 0 else None  # drop NaN / negatives
    except (TypeError, ValueError):
        return None


def _fps(rate: str | None) -> float | None:
    if not rate or rate in ("0/0", "0"):
        return None
    try:
        num, _, den = rate.partition("/")
        return round(float(num) / float(den or 1), 2)
    except (ValueError, ZeroDivisionError):
        return None


def probe(path: str, settings: Settings) -> VideoMetadata:
    out = run_tool(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        timeout=60,
        error="The file could not be read as a video. It may be corrupted.",
    )
    try:
        info = json.loads(out.stdout or b"{}")
    except json.JSONDecodeError as e:
        raise MediaProcessingError("The file's metadata could not be read.") from e
    return parse_probe(info, os.path.getsize(path))


def parse_probe(info: dict, size: int) -> VideoMetadata:
    fmt = info.get("format") or {}
    streams = info.get("streams") or []
    v = next(
        (s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")),
        None,
    )
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = (
        _float(fmt.get("duration")) or _float((v or {}).get("duration")) or _float((a or {}).get("duration")) or 0.0
    )
    return VideoMetadata(
        file_size_bytes=size,
        duration_s=round(duration, 2),
        container=fmt.get("format_name"),
        has_video=v is not None,
        has_audio=a is not None,
        width=v.get("width") if v else None,
        height=v.get("height") if v else None,
        fps=_fps(v.get("avg_frame_rate") or v.get("r_frame_rate")) if v else None,
        video_codec=v.get("codec_name") if v else None,
        audio_codec=a.get("codec_name") if a else None,
        audio_sample_rate=int(a["sample_rate"]) if a and str(a.get("sample_rate", "")).isdigit() else None,
        audio_channels=a.get("channels") if a else None,
        audio_duration_s=_float(a.get("duration")) if a else None,
    )


def validate_media(meta: VideoMetadata, settings: Settings) -> list[str]:
    """Enforce hard limits. Returns soft warnings (shown as limitations)."""
    if not meta.has_video and not meta.has_audio:
        raise ValidationError("The file contains no audio or video stream.")
    if meta.duration_s <= 0:
        raise ValidationError("The recording's duration could not be determined. It may be corrupted.")
    if meta.duration_s < settings.min_duration_s:
        raise ValidationError(f"The recording is shorter than {settings.min_duration_s:.0f} seconds.")
    if meta.duration_s > settings.max_duration_s:
        raise ValidationError(f"The recording is longer than the {settings.max_duration_s // 60} minute limit.")
    warnings = []
    if not meta.has_audio:
        warnings.append("The recording has no audio track: speech, interaction and audio quality cannot be assessed.")
    if not meta.has_video:
        warnings.append("The recording has no video track: visual learning support cannot be assessed.")
    return warnings


def check_decodable(path: str, meta: VideoMetadata, settings: Settings) -> None:
    """Decode a couple of seconds of each stream to catch corrupt files early."""
    if meta.has_video:
        out = run_tool(
            ["ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-frames:v", "3", "-f", "null", "-"],
            timeout=60,
            error="The video frames could not be decoded (unsupported codec or corrupted file).",
        )
        if b"Invalid" in (out.stderr or b"") or b"corrupt" in (out.stderr or b"").lower():
            raise MediaProcessingError("The video stream appears to be corrupted.")
    if meta.has_audio:
        run_tool(
            ["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-t", "2", "-f", "null", "-"],
            timeout=60,
            error="The audio could not be decoded (unsupported codec or corrupted file).",
        )
