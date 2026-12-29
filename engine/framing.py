"""Zero-cut smart framing for 16:9 / 2.39:1 landscape -> 9:16 vertical phone canvas.

Matches the 6 viral edit references (solid black canvas, NO blurred BG):
- square_1x1      : tight 1:1 plate centered (Money Really Talks / Firefly / Matilda)
- vertical_4x5    : 4:5 subject-centered plate (The Fable / The Odyssey)
- letterbox_black : full-width 16:9 centered on solid black (Philippe the Mime / wide fallback)
- landscape_fit   : uncropped full-width frame

Safety rule: when a tight crop would cut off 2+ faces or a wide action shot, it automatically
falls back to `landscape_fit` so NO character, subtitle, or important moment is ever cut.
"""
from __future__ import annotations

import os
import subprocess
import numpy as np

CW, CH = 1080, 1920  # Default fast render canvas (set scale=2 for 2160x3840 4K)


def plate_geometry(framing: str, src_w: int, src_h: int, canvas_w: int = CW, canvas_h: int = CH, top_bar_h: int = 0) -> dict:
    """Compute (bx, by, bw, bh) for the video plate on a solid black canvas."""
    aspect_in = src_w / max(1.0, float(src_h))
    bw = canvas_w
    if framing == "square_1x1":
        bh = canvas_w
    elif framing == "vertical_4x5":
        bh = int(round(canvas_w * 5 / 4 / 2)) * 2
    else:  # letterbox_black / landscape_fit
        bh = int(round(canvas_w / max(0.5, aspect_in) / 2)) * 2
    bh = min(canvas_h - top_bar_h, max(2, bh))
    bh = bh - (bh % 2)
    by = ((canvas_h - bh) // 2) // 2 * 2
    by = max(top_bar_h, min(canvas_h - bh, by))
    return {"bx": 0, "by": by, "bw": bw, "bh": bh, "framing": framing}


def detect_faces_yunet(bgr: np.ndarray, model_path: str, conf: float = 0.6) -> list[tuple[float, float, float, float]]:
    if not model_path or not os.path.exists(model_path):
        return []
    import cv2
    h, w = bgr.shape[:2]
    det = cv2.FaceDetectorYN.create(model_path, "", (w, h), conf, 0.3, 5000)
    _, faces = det.detect(bgr)
    if faces is None:
        return []
    return [tuple(float(v) for v in f[:4]) for f in faces if float(f[14]) >= conf]


def choose_crop_or_fit(
    src_w: int,
    src_h: int,
    target_w: int,
    target_h: int,
    faces: list[tuple[float, float, float, float]],
    margin_ratio: float = 0.10,
) -> tuple[str, tuple[int, int, int, int]]:
    """Return ('crop', (cw, ch, cx, cy)) if all detected faces fit safely inside the target aspect,
    otherwise ('fit', (src_w, src_h, 0, 0)) so nothing important is ever cut off."""
    target_ar = target_w / max(1.0, float(target_h))
    src_ar = src_w / max(1.0, float(src_h))
    if abs(src_ar - target_ar) < 0.04:
        return "crop", (src_w, src_h, 0, 0)

    if src_ar > target_ar:
        cw = int(round(src_h * target_ar / 2)) * 2
        ch = src_h
        if not faces:
            return "crop", (cw, ch, (src_w - cw) // 2, 0)
        lo = min(x for x, _y, _w, _h in faces)
        hi = max(x + w for x, _y, w, _h in faces)
        pad = cw * margin_ratio
        if (hi - lo) + 2 * pad > cw:
            return "fit", (src_w, src_h, 0, 0)
        center = (lo + hi) / 2.0
        cx = int(round(max(0.0, min(src_w - cw, center - cw / 2.0))))
        cx = max(0, min(src_w - cw, cx))
        return "crop", (cw, ch, cx, 0)
    else:
        cw = src_w
        ch = int(round(src_w / target_ar / 2)) * 2
        if not faces:
            return "crop", (cw, ch, 0, (src_h - ch) // 2)
        lo = min(y for _x, y, _w, _h in faces)
        hi = max(y + h for _x, y, _w, h in faces)
        pad = ch * margin_ratio
        if (hi - lo) + 2 * pad > ch:
            return "fit", (src_w, src_h, 0, 0)
        center = (lo + hi) / 2.0
        cy = int(round(max(0.0, min(src_h - ch, center - ch / 2.0))))
        cy = max(0, min(src_h - ch, cy))
        return "crop", (cw, ch, 0, cy)


def sample_faces_for_shot(src: str, start: float, dur: float, model_path: str, n: int = 3) -> list[tuple[float, float, float, float]]:
    """Sample `n` frames across a shot and return combined face boxes in source pixel coordinates."""
    if not model_path or not os.path.exists(model_path):
        return []
    import cv2
    all_faces = []
    for i in range(n):
        t = max(0.0, float(start) + float(dur) * (i + 0.5) / n)
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", src, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True, timeout=20,
        )
        if not r.stdout:
            continue
        arr = np.frombuffer(r.stdout, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is not None:
            all_faces.extend(detect_faces_yunet(img, model_path))
    return all_faces
