"""Source quality & cleanliness guard: rejects burned-in subtitles, credit cards, title cards, and black gaps."""
from __future__ import annotations

import re
import subprocess
import numpy as np

HARDSUB_RE = re.compile(
    r"(?<![a-z0-9])(hard[\s._-]*sub(?:s|bed)?|h[\s._-]*sub(?:s)?|hard[\s._-]*coded|hc|"
    r"kor[\s._-]*subs?|farsi|persian|zirnevis|arabic[\s._-]*subs?|urdu[\s._-]*subs?|"
    r"chinese[\s._-]*subs?|burn(?:ed|t)?[\s._-]*(?:in)?[\s._-]*subs?)(?![a-z0-9])",
    re.I,
)


def filename_has_hardsub(name: str) -> bool:
    return bool(HARDSUB_RE.search(str(name or "")))


def is_bad_frame_rgb(rgb: np.ndarray) -> bool:
    """True for black/blank screens, title cards, and flat/colourless end-credit frames."""
    if rgb is None or rgb.ndim != 3 or rgb.size == 0:
        return True
    a = rgb.astype(np.float32)
    gray = a.mean(axis=2)
    mean_l = float(gray.mean())
    std_l = float(gray.std())
    if mean_l < 16.0 or std_l < 6.0:
        return True
    # White credit text on pure black background
    dark_frac = float((gray < 28.0).mean())
    bright_rows = int(((gray > 190.0).mean(axis=1) > 0.02).sum())
    if dark_frac > 0.78 and 0 < bright_rows < int(a.shape[0] * 0.45):
        return True
    # Flat colourless credit drawing / title card
    sat = a.max(axis=2) - a.min(axis=2)
    if float(sat.mean()) < 7.5 and float((sat > 30.0).mean()) < 0.01:
        return True
    return False


def shot_is_clean(src: str, start: float, dur: float, samples: int = 3) -> bool:
    """Return False if any sampled frame of [start, start+dur] looks black, blank, or like a credit/title card."""
    d = max(0.2, float(dur))
    for i in range(samples):
        t = max(0.0, float(start) + d * (i + 0.5) / samples)
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", src,
             "-frames:v", "1", "-vf", "scale=160:90", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, timeout=20,
        )
        raw = r.stdout
        if len(raw) < 160 * 90 * 3:
            return False
        rgb = np.frombuffer(raw[: 160 * 90 * 3], np.uint8).reshape(90, 160, 3)
        if is_bad_frame_rgb(rgb):
            return False
    return True


def pick_clean_start(src: str, hint_start: float, dur: float, src_dur: float, max_tries: int = 8) -> float:
    """Keep hint_start if clean; otherwise step nearby (within safe 8%..82% film range) to avoid credits/black."""
    lo = min(src_dur * 0.08, 40.0) if src_dur > 60 else 0.0
    hi = max(lo + dur, src_dur * 0.82 - dur) if src_dur > 60 else max(0.0, src_dur - dur)
    for k in range(max_tries):
        off = 0.0 if k == 0 else ((-1) ** k) * ((k + 1) // 2) * 3.5
        t = min(max(lo, float(hint_start) + off), hi)
        if shot_is_clean(src, t, dur, samples=2):
            return round(t, 3)
    return round(min(max(lo, float(hint_start)), hi), 3)
