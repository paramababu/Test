"""Screen-level analysis of sampled frames with OpenCV (runs locally).

Signals: is the camera on / are faces visible, is there shared content (slides,
whiteboard), how much does the screen change, frozen or black stretches, blur.
Also picks a handful of representative key frames - with faces blurred - that can be
shown to the vision model.
"""
from __future__ import annotations

import base64

import cv2
import numpy as np

_FACE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


def _faces(gray: np.ndarray):
    return _FACE.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(24, 24))


def analyse_frames(frames: list[tuple[float, str]]) -> dict:
    if not frames:
        return {"note": "no video stream"}
    rows, prev = [], None
    for t, p in frames:
        img = cv2.imread(p)
        if img is None:
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (160, 90))
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        edges = cv2.Canny(gray, 80, 160)
        diff = float(np.mean(cv2.absdiff(small, prev))) if prev is not None else None
        prev = small
        rows.append({
            "t": t,
            "brightness": float(gray.mean()),
            "blur": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
            "faces": len(_faces(gray)),
            "edge_density": float((edges > 0).mean()),
            "saturation": float(hsv[..., 1].mean()),
            "diff": diff,
            "path": p,
        })
    n = len(rows)
    diffs = np.array([r["diff"] for r in rows[1:]] or [0.0])
    step = rows[1]["t"] - rows[0]["t"] if n > 1 else 2.0
    frozen = diffs < 0.6
    # Longest frozen stretch (screen identical across consecutive samples).
    longest = run = 0
    for f in frozen:
        run = run + 1 if f else 0
        longest = max(longest, run)
    # "Content" frames: lots of sharp edges (text/drawings) - slides, whiteboard, worksheets.
    content = [r for r in rows if r["edge_density"] > 0.06]
    scene_changes = [r["t"] for r in rows[1:] if r["diff"] and r["diff"] > 18]
    face_frames = [r for r in rows if r["faces"] > 0]
    return {
        "frames_sampled": n,
        "sample_every_s": step,
        "face_visible_ratio": round(len(face_frames) / n, 2),
        "avg_faces_when_visible": round(float(np.mean([r["faces"] for r in face_frames])), 1) if face_frames else 0,
        "content_on_screen_ratio": round(len(content) / n, 2),
        "static_screen_ratio": round(float(frozen.mean()), 2),
        "longest_static_stretch_s": round(longest * step),
        "scene_changes_per_10min": round(len(scene_changes) / max(n * step / 600, 1e-6), 1),
        "black_or_dark_ratio": round(sum(r["brightness"] < 20 for r in rows) / n, 2),
        "blurry_ratio": round(sum(r["blur"] < 40 for r in rows) / n, 2),
        "mean_brightness": round(float(np.mean([r["brightness"] for r in rows]))),
        "_rows": rows,
    }


def timeline(vis: dict, buckets: int = 12) -> list[dict]:
    """Coarse per-segment view of the screen so the model can see how the class evolved."""
    rows = vis.get("_rows") or []
    if not rows:
        return []
    out = []
    for chunk in np.array_split(np.arange(len(rows)), min(buckets, len(rows))):
        rs = [rows[i] for i in chunk]
        diffs = [r["diff"] for r in rs if r["diff"] is not None]
        out.append({
            "from_s": round(rs[0]["t"]), "to_s": round(rs[-1]["t"]),
            "face_visible": round(sum(r["faces"] > 0 for r in rs) / len(rs), 2),
            "content_on_screen": round(sum(r["edge_density"] > 0.06 for r in rs) / len(rs), 2),
            "screen_change": round(float(np.mean(diffs)), 1) if diffs else 0,
        })
    return out


def key_frames(vis: dict, k: int = 8, blur_faces: bool = True) -> list[tuple[float, str]]:
    """Pick k frames spread over the class (preferring visually distinct ones).
    Returns (timestamp, base64 jpeg). Faces are blurred for privacy."""
    rows = vis.get("_rows") or []
    if not rows:
        return []
    picks = []
    for chunk in np.array_split(np.arange(len(rows)), min(k, len(rows))):
        rs = [rows[i] for i in chunk]
        picks.append(max(rs, key=lambda r: (r["diff"] or 0) + r["edge_density"] * 100))
    out = []
    for r in picks:
        img = cv2.imread(r["path"])
        if blur_faces:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            for (x, y, w, h) in _faces(gray):
                pad = int(0.25 * w)
                x0, y0 = max(x - pad, 0), max(y - pad, 0)
                roi = img[y0:y + h + pad, x0:x + w + pad]
                if roi.size:
                    img[y0:y + h + pad, x0:x + w + pad] = cv2.GaussianBlur(roi, (51, 51), 30)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            out.append((r["t"], base64.standard_b64encode(buf.tobytes()).decode()))
    return out
