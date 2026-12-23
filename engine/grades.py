"""Color grading presets (from the 6 viral edit references + 10 screenshots) + safe auto_light."""
from __future__ import annotations

import subprocess
import numpy as np

GRADES: dict[str, str] = {
    "cool_blue_crimson": (
        "eq=contrast=1.14:saturation=1.18:gamma=0.95,"
        "curves=master='0/0 0.10/0.05 0.5/0.47 0.92/0.95 1/0.99',"
        "colorbalance=rs=-0.06:gs=-0.02:bs=0.14:rm=-0.06:gm=-0.03:bm=0.12:rh=0.04:gh=-0.01:bh=0.05,"
        "vibrance=intensity=0.22:rbal=1.6"
    ),
    "clean_warm_hdr": (
        "eq=contrast=1.10:saturation=1.12:gamma=1.02,"
        "curves=master='0/0 0.08/0.06 0.5/0.51 0.92/0.96 1/1',"
        "colorbalance=rs=0.03:bs=-0.03:rm=0.03:bm=-0.02:rh=0.04:gh=0.01:bh=-0.02,"
        "vibrance=intensity=0.12"
    ),
    "hyper_vibrant_hdr": (
        "eq=contrast=1.20:saturation=1.34:gamma=0.98,"
        "curves=master='0/0 0.08/0.04 0.5/0.50 0.90/0.96 1/1',"
        "vibrance=intensity=0.26"
    ),
    "hdr_cool_teal": (
        "eq=contrast=1.12:saturation=1.08:gamma=1.01,"
        "curves=master='0/0 0.08/0.05 0.5/0.50 0.92/0.96 1/1',"
        "colorbalance=rs=-0.05:gs=0.01:bs=0.07:rm=-0.02:gm=0.01:bm=0.04:rh=0.02:bh=0.02,"
        "vibrance=intensity=0.14"
    ),
    "hdr_warm_amber": (
        "eq=contrast=1.13:saturation=1.14:gamma=0.99,"
        "curves=master='0/0 0.08/0.05 0.5/0.50 0.92/0.96 1/1',"
        "colorbalance=rs=0.06:gs=0.02:bs=-0.06:rm=0.05:gm=0.01:bm=-0.04:rh=0.06:gh=0.02:bh=-0.05,"
        "vibrance=intensity=0.14"
    ),
    "sharp_contrast_hdr": (
        "eq=contrast=1.13:saturation=1.10:gamma=1.00,"
        "curves=master='0/0 0.09/0.05 0.5/0.50 0.92/0.96 1/1',"
        "colorbalance=rs=-0.03:bs=0.04:rh=0.02:bh=0.01,"
        "vibrance=intensity=0.12"
    ),
    "dark_firelight_amber": (
        "eq=contrast=1.16:saturation=1.10:gamma=0.93,"
        "curves=master='0/0 0.12/0.04 0.5/0.46 0.90/0.95 1/0.99',"
        "colorbalance=rs=0.07:gs=0.01:bs=-0.08:rm=0.05:gm=0.00:bm=-0.05:rh=0.09:gh=0.03:bh=-0.08,"
        "vibrance=intensity=0.16"
    ),
    "teal_orange_moody": (
        "eq=contrast=1.15:saturation=1.14:gamma=0.96,"
        "curves=master='0/0 0.10/0.05 0.5/0.48 0.92/0.96 1/1',"
        "colorbalance=rs=-0.08:gs=0.01:bs=0.10:rm=-0.04:gm=0.00:bm=0.05:rh=0.09:gh=0.03:bh=-0.06,"
        "vibrance=intensity=0.18"
    ),
    "none": "",
}

DARK_Y = 62.0
DEEP_Y = 18.0


def grade_filter(name: str, sharpen: float = 0.7) -> str:
    """Return comma-prefixed ffmpeg filter chain for a preset name + crisp HDR unsharp."""
    base = GRADES.get(str(name or "hdr_cool_teal"), GRADES["hdr_cool_teal"])
    s = max(0.0, min(1.5, float(sharpen or 0.0)))
    parts = [p for p in (base, f"unsharp=5:5:{s:.2f}:5:5:0.0" if s > 0 else "") if p]
    return ",".join(parts)


def dark_lift_filter(mean_y: float | None) -> str:
    """Smoothly lift genuinely dark shots without washing out bright shots or crushing blacks."""
    if mean_y is None:
        return ""
    try:
        y = float(mean_y)
    except (TypeError, ValueError):
        return ""
    if not (y == y) or y >= DARK_Y:
        return ""
    k = min(1.0, max(0.0, (DARK_Y - y) / (DARK_Y - DEEP_Y)))
    gamma = 1.12 + 0.18 * k
    lift = 0.02 + 0.04 * k
    return f"eq=gamma={gamma:.3f}:contrast=1.03,curves=all='0/{lift:.3f} 1/1'"


def measure_luma(src: str, start: float, dur: float, samples: int = 3) -> float | None:
    """Sample median luma (0..255) of a video span via ffmpeg."""
    vals = []
    for i in range(samples):
        t = max(0.0, float(start) + float(dur) * (i + 0.5) / samples)
        r = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", src,
             "-frames:v", "1", "-vf", "scale=240:-2,format=gray", "-f", "rawvideo", "-"],
            capture_output=True, timeout=30,
        )
        if r.stdout:
            vals.append(float(np.frombuffer(r.stdout, np.uint8).mean()))
    return float(np.median(vals)) if vals else None
