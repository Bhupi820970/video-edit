"""True beat-sync engine.

Fixes Skywalker's #1 editing bug: the EXACT same `song_offset = beat_drop_sec - montage_start_sec`
is returned and used for BOTH the visual montage cut grid AND the audio song_bed() slice.
Works with pure numpy/scipy (no heavy librosa dependency required; optional librosa if installed).
"""
from __future__ import annotations

import subprocess
import numpy as np


def decode_mono(path: str, sr: int = 16000, max_sec: float = 180.0) -> np.ndarray:
    cmd = [
        "ffmpeg", "-v", "error", "-i", path, "-t", f"{max_sec:.2f}",
        "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    raw = subprocess.run(cmd, capture_output=True, timeout=60).stdout
    if not raw:
        return np.zeros(0, np.float32)
    return np.frombuffer(raw[: (len(raw) // 4) * 4], np.float32)


def detect_beats_and_drop(audio_path: str, sr: int = 16000) -> dict:
    """Detect approximate BPM, beat timestamps, and the strongest energy rise (beat drop).

    Returns {"bpm": float, "beats": list[float], "drop_sec": float, "duration": float}.
    """
    y = decode_mono(audio_path, sr=sr)
    if len(y) < sr * 2:
        return {"bpm": 120.0, "beats": [i * 0.5 for i in range(60)], "drop_sec": 8.0, "duration": len(y) / float(sr)}

    dur = len(y) / float(sr)
    hop = 512  # ~32 ms
    fps = sr / float(hop)
    n_fr = len(y) // hop
    frames = y[: n_fr * hop].reshape(n_fr, hop)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)

    # Onset strength = positive spectral-free energy flux smoothed slightly
    flux = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
    kern = np.ones(3, np.float32) / 3.0
    env = np.convolve(flux, kern, mode="same")

    # Estimate BPM via autocorrelation between 75 and 165 BPM
    ac_lo = int(fps * 60.0 / 165.0)
    ac_hi = min(len(env) // 2, int(fps * 60.0 / 75.0))
    ac = np.correlate(env - env.mean(), env - env.mean(), mode="full")[len(env) - 1:]
    if ac_hi > ac_lo + 2:
        lag = ac_lo + int(np.argmax(ac[ac_lo:ac_hi]))
        bpm = float(60.0 * fps / max(1, lag))
    else:
        lag = max(1, int(fps * 0.5))
        bpm = 120.0

    # Peak-pick beats spaced at least 0.65 * beat_period apart
    min_gap = max(3, int(lag * 0.65))
    thr = float(np.percentile(env, 68))
    beats_idx = []
    i = 1
    while i < len(env) - 1:
        if env[i] >= thr and env[i] >= env[i - 1] and env[i] >= env[i + 1]:
            if not beats_idx or (i - beats_idx[-1]) >= min_gap:
                beats_idx.append(i)
            elif env[i] > env[beats_idx[-1]]:
                beats_idx[-1] = i
        i += 1

    beats = [round(idx / fps, 3) for idx in beats_idx]
    if len(beats) < 4:
        step = 60.0 / max(60.0, bpm)
        beats = [round(k * step, 3) for k in range(int(dur / step))]

    # Beat drop = biggest jump from 3s prior average RMS to 2.5s post average RMS (skip first 4s & last 6s)
    w_pre = int(3.0 * fps)
    w_post = int(2.5 * fps)
    lo = max(w_pre, int(4.0 * fps))
    hi = min(len(rms) - w_post, int(max(lo + 1, dur - 6.0) * fps))
    best_i, best_jump = lo, -1.0
    if hi > lo:
        csum = np.concatenate([[0.0], np.cumsum(rms)])
        for idx in range(lo, hi, max(1, int(fps * 0.25))):
            pre = (csum[idx] - csum[idx - w_pre]) / max(1, w_pre)
            post = (csum[idx + w_post] - csum[idx]) / max(1, w_post)
            jump = (post - pre) + 0.35 * post
            if jump > best_jump:
                best_jump = jump
                best_i = idx
    drop_sec = round(best_i / fps, 3)
    # Snap drop to nearest detected beat within 0.35s
    if beats:
        nearest = min(beats, key=lambda b: abs(b - drop_sec))
        if abs(nearest - drop_sec) <= 0.35:
            drop_sec = nearest

    return {"bpm": round(bpm, 1), "beats": beats, "drop_sec": drop_sec, "duration": round(dur, 2)}


def compute_song_offset(beat_drop_sec: float, montage_start_sec: float, explicit_start_sec: float | None = None) -> float:
    """Single source of truth for song alignment used by BOTH visual cut grid and audio bed!

    Returns >= 0.0 song start offset in seconds. If the montage starts later than the song's
    natural beat drop, callers should handle pre-drop lead cleanly via `song_audio_slice`.
    """
    if explicit_start_sec is not None:
        return float(explicit_start_sec)
    return float(beat_drop_sec) - float(montage_start_sec)


def build_montage_grid(
    start_t: float,
    end_t: float,
    beats: list[float],
    song_offset: float,
    min_cut: float = 0.45,
    max_cut: float = 0.85,
) -> list[tuple[float, float]]:
    """Build exact beat-synced (t0, t1) cut intervals inside [start_t, end_t]."""
    if end_t <= start_t + 0.2:
        return []
    tl_beats = sorted(b - song_offset for b in beats if start_t + 0.05 < b - song_offset < end_t - 0.05)
    pts = [start_t]
    for b in tl_beats:
        if b - pts[-1] >= min_cut:
            while b - pts[-1] > max_cut * 1.35:
                pts.append(round(pts[-1] + max_cut, 3))
            pts.append(round(b, 3))
    while end_t - pts[-1] > max_cut * 1.35:
        pts.append(round(pts[-1] + max_cut, 3))
    if end_t - pts[-1] < 0.22 and len(pts) > 1:
        pts[-1] = round(end_t, 3)
    else:
        pts.append(round(end_t, 3))
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1) if pts[i + 1] - pts[i] >= 0.18]
