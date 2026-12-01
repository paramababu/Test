"""Sample frames at a fixed interval with ffmpeg (never decodes into Python memory in bulk)."""

from __future__ import annotations

import os
from pathlib import Path

from classinsight.config.settings import Settings
from classinsight.core.exceptions import MediaProcessingError
from classinsight.models.media import FrameSample
from classinsight.services.video_service import run_tool


def effective_interval(duration_s: float, settings: Settings) -> float:
    """Widen the interval for long videos so at most max_frames_scanned frames are produced."""
    return max(settings.frame_interval_s, duration_s / settings.max_frames_scanned)


def extract_frames(path: str, duration_s: float, workdir: str, settings: Settings) -> list[FrameSample]:
    interval = effective_interval(duration_s, settings)
    fdir = Path(workdir) / "frames"
    fdir.mkdir(exist_ok=True)
    # Offset by half an interval so the first sample is not the (often black) first frame;
    # each output frame k then represents time (k + 0.5) * interval.
    run_tool(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{min(interval / 2, duration_s / 2):.2f}",
            "-i",
            path,
            "-map",
            "0:v:0",
            "-vf",
            f"fps=1/{interval:.3f},scale={settings.frame_width}:-2",
            "-frames:v",
            str(settings.max_frames_scanned),
            "-q:v",
            "4",
            str(fdir / "f_%05d.jpg"),
        ],
        timeout=settings.ffmpeg_timeout_s,
        error="Frames could not be extracted from the video.",
    )
    files = sorted(fdir.glob("f_*.jpg"))
    if not files:
        raise MediaProcessingError("No frames could be extracted from the video.")
    offset = min(interval / 2, duration_s / 2)
    frames = []
    for i, f in enumerate(files):
        t = offset + i * interval
        if t > duration_s:
            os.remove(f)
            continue
        frames.append(FrameSample(id=f"F{i + 1}", timestamp_s=round(t, 1), path=str(f)))
    return frames
