"""Local visual analysis of sampled frames and selection of key frames for the AI.

Only instructional / technical signals are measured: is there content on screen (text,
diagrams), does the screen change, is it dark/blurred/frozen, is a camera feed present.
Face detection is used solely to (a) note whether a camera feed is on and (b) blur faces
before frames are sent to an external AI. Appearance is never analysed.
"""

from __future__ import annotations

import base64

import cv2
import numpy as np

from classinsight.config.settings import Settings
from classinsight.models.media import FrameSample, VisualMetrics

_FACE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
# "Teaching content" (slides, whiteboard, worksheet, shared document): fine strokes on a flat
# background. Camera feeds rarely have 35%+ of pixels in one narrow intensity band.
CONTENT_MIN_EDGES = 0.004
CONTENT_MIN_FLAT = 0.35
STATIC_DIFF = 1.0
DARK_BRIGHTNESS = 20
BLURRY_SHARPNESS = 40


def _faces(gray: np.ndarray):
    return _FACE.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(24, 24))


def _thumb(img: np.ndarray) -> np.ndarray:
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (128, 72), interpolation=cv2.INTER_AREA).astype(np.float32)


def flat_background_ratio(gray: np.ndarray) -> float:
    """Share of pixels within +/-8 grey levels of the most common grey level."""
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    mode = int(np.argmax(hist))
    return float(hist[max(mode - 8, 0) : mode + 9].sum() / max(hist.sum(), 1))


def is_content_frame(f: FrameSample) -> bool:
    return f.edge_density >= CONTENT_MIN_EDGES and f.flat_background >= CONTENT_MIN_FLAT


def analyse_frames(frames: list[FrameSample], interval_s: float) -> tuple[VisualMetrics, dict[str, np.ndarray]]:
    """Fill per-frame metrics in place; return aggregate metrics and thumbnails for dedup."""
    thumbs: dict[str, np.ndarray] = {}
    prev = None
    usable = []
    for f in frames:
        img = cv2.imread(f.path)
        if img is None:
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        th = _thumb(img)
        f.brightness = round(float(gray.mean()), 1)
        f.sharpness = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1)
        f.edge_density = round(float((cv2.Canny(gray, 80, 160) > 0).mean()), 4)
        f.flat_background = round(flat_background_ratio(gray), 3)
        f.faces_detected = len(_faces(gray))
        f.change_from_previous = round(float(np.mean(np.abs(th - prev))), 2) if prev is not None else None
        prev = th
        thumbs[f.id] = th
        usable.append(f)

    if not usable:
        return VisualMetrics(available=False, notes=["No decodable frames."]), thumbs
    n = len(usable)
    diffs = [f.change_from_previous for f in usable[1:]]
    longest = run = 0
    for d in diffs:
        run = run + 1 if d is not None and d < STATIC_DIFF else 0
        longest = max(longest, run)
    metrics = VisualMetrics(
        frames_scanned=n,
        sample_interval_s=round(interval_s, 2),
        content_on_screen_ratio=round(sum(is_content_frame(f) for f in usable) / n, 2),
        camera_face_ratio=round(sum(f.faces_detected > 0 for f in usable) / n, 2),
        static_ratio=round(sum(d is not None and d < STATIC_DIFF for d in diffs) / max(len(diffs), 1), 2),
        longest_static_s=round(longest * interval_s, 1),
        dark_ratio=round(sum(f.brightness < DARK_BRIGHTNESS for f in usable) / n, 2),
        blurry_ratio=round(sum(f.sharpness < BLURRY_SHARPNESS for f in usable) / n, 2),
    )
    if metrics.dark_ratio > 0.2:
        metrics.notes.append(f"The screen is dark/black in {metrics.dark_ratio:.0%} of sampled frames.")
    if metrics.longest_static_s >= 300:
        metrics.notes.append(
            f"The screen does not change for {metrics.longest_static_s / 60:.0f} min at a stretch "
            "(may be fine during discussion, or a frozen stream)."
        )
    return metrics, thumbs


def select_key_frames(
    frames: list[FrameSample], thumbs: dict[str, np.ndarray], k: int, dup_threshold: float
) -> list[FrameSample]:
    """Pick up to k informative, mutually distinct frames spread over the lesson,
    always trying to include the beginning, middle and end."""
    cands = [f for f in frames if f.id in thumbs and f.brightness >= DARK_BRIGHTNESS]
    if not cands or k <= 0:
        return []
    chosen: list[FrameSample] = []

    def distinct(f: FrameSample) -> bool:
        return all(np.mean(np.abs(thumbs[f.id] - thumbs[c.id])) >= dup_threshold for c in chosen)

    def info(f: FrameSample) -> float:
        return (2.0 if is_content_frame(f) else 0.0) + f.edge_density * 50 + (f.change_from_previous or 0) / 10

    # 1) anchors: beginning, middle, end
    for anchor in (cands[0], cands[len(cands) // 2], cands[-1]):
        if len(chosen) < k and anchor not in chosen and distinct(anchor):
            chosen.append(anchor)
    # 2) best distinct frame from each time bucket
    for bucket in np.array_split(np.arange(len(cands)), k):
        if len(chosen) >= k:
            break
        for f in sorted((cands[i] for i in bucket), key=info, reverse=True):
            if f not in chosen and distinct(f):
                chosen.append(f)
                break
    chosen.sort(key=lambda f: f.timestamp_s)
    for f in chosen:
        f.selected_for_ai = True
    return chosen


def encode_for_ai(frame: FrameSample, blur_faces: bool) -> str:
    """Base64 JPEG of a frame, with detected faces blurred."""
    img = cv2.imread(frame.path)
    if img is None:
        raise ValueError("frame unreadable")
    if blur_faces:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        for x, y, w, h in _faces(gray):
            pad = int(0.3 * w)
            x0, y0 = max(x - pad, 0), max(y - pad, 0)
            x1, y1 = min(x + w + pad, img.shape[1]), min(y + h + pad, img.shape[0])
            img[y0:y1, x0:x1] = cv2.GaussianBlur(img[y0:y1, x0:x1], (0, 0), sigmaX=25)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])
    if not ok:
        raise ValueError("frame could not be encoded")
    return base64.standard_b64encode(buf.tobytes()).decode()


def run(frames: list[FrameSample], interval_s: float, settings: Settings) -> tuple[VisualMetrics, list[FrameSample]]:
    metrics, thumbs = analyse_frames(frames, interval_s)
    keys = select_key_frames(frames, thumbs, settings.max_frames_to_ai, settings.near_duplicate_threshold)
    return metrics, keys
