"""Getting a recording onto disk and pulling audio / frames out of it with ffmpeg."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import requests

SAMPLE_RATE = 16_000


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


def download(url: str, dest_dir: str) -> str:
    """Download a recording from a direct URL or a Google Drive share link."""
    url = url.strip()
    if "drive.google.com" in url or "docs.google.com" in url:
        import gdown

        m = re.search(r"/d/([\w-]+)", url) or re.search(r"id=([\w-]+)", url)
        if not m:
            raise ValueError("Could not find a file id in that Google Drive link.")
        out = os.path.join(dest_dir, "input_video")
        path = gdown.download(id=m.group(1), output=out, quiet=True)
        if not path:
            raise ValueError("Google Drive download failed - is the file shared as 'anyone with the link'?")
        return path

    out = os.path.join(dest_dir, "input_video")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(out, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return out


def probe(path: str) -> dict:
    out = _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    info = json.loads(out.stdout)
    fmt = info.get("format", {})
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "duration_s": float(fmt.get("duration", 0) or 0),
        "has_video": v is not None,
        "has_audio": a is not None,
        "width": int(v["width"]) if v else None,
        "height": int(v["height"]) if v else None,
    }


def extract_audio(path: str) -> np.ndarray:
    """Return mono 16 kHz float32 samples in [-1, 1]."""
    out = _run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE),
                "-f", "s16le", "-"])
    return np.frombuffer(out.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def extract_frames(path: str, workdir: str, every_s: float = 2.0, width: int = 480) -> list[tuple[float, str]]:
    """Sample one frame every `every_s` seconds. Returns (timestamp, jpg path)."""
    fdir = Path(workdir) / "frames"
    fdir.mkdir(exist_ok=True)
    _run([
        "ffmpeg", "-y", "-i", path, "-vf", f"fps=1/{every_s},scale={width}:-2",
        "-q:v", "4", str(fdir / "f_%06d.jpg"),
    ])
    files = sorted(fdir.glob("f_*.jpg"))
    return [(i * every_s, str(p)) for i, p in enumerate(files)]


def new_workdir() -> str:
    return tempfile.mkdtemp(prefix="classq_")
