"""Studio-grade audio mixing: true beat-drop offset sync, clean dialogue clearance, EBU R128 -14 LUFS."""
from __future__ import annotations

import json
import subprocess
import numpy as np

SR = 48000
SPEECH_OVER_MUSIC_DB = 11.0  # Fixed: Skywalker used 5.0 while claiming >= 12 dB
RISE_SEC = 1.4


def decode_stereo(path: str, start_sec: float, dur_sec: float, sr: int = SR) -> np.ndarray:
    """Decode stereo f32le audio from [start_sec, start_sec + dur_sec]."""
    cmd = ["ffmpeg", "-v", "error"]
    if start_sec > 0.0:
        cmd += ["-ss", f"{start_sec:.3f}"]
    cmd += [
        "-i", path, "-t", f"{max(0.1, dur_sec):.3f}",
        "-vn", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-",
    ]
    raw = subprocess.run(cmd, capture_output=True, timeout=120).stdout
    if not raw:
        return np.zeros((0, 2), np.float32)
    arr = np.frombuffer(raw[: (len(raw) // 8) * 8], np.float32)
    return arr.reshape(-1, 2)


def song_audio_slice(song_path: str, song_offset: float, total_sec: float, sr: int = SR) -> np.ndarray:
    """Extract music bed aligned with the EXACT `song_offset` used by `beat_engine.build_montage_grid`.

    - If `song_offset >= 0`: starts reading the song at `song_offset`.
    - If `song_offset < 0`: pads leading silence of `-song_offset` so the beat drop still hits at `montage_start_sec`.
    """
    n_total = int(round(total_sec * sr))
    if song_offset >= 0:
        mus = decode_stereo(song_path, song_offset, total_sec + 1.0, sr=sr)
        out = mus[:n_total]
    else:
        pad = int(round(-song_offset * sr))
        mus = decode_stereo(song_path, 0.0, max(0.5, total_sec + song_offset + 1.0), sr=sr)
        out = np.concatenate([np.zeros((min(pad, n_total), 2), np.float32), mus], axis=0)[:n_total]
    if len(out) < n_total:
        out = np.concatenate([out, np.zeros((n_total - len(out), 2), np.float32)], axis=0)
    return out.astype(np.float32)


def _smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return (x * x * (3.0 - 2.0 * x)).astype(np.float32)


def mix_dialogue_and_music(
    dialogue: np.ndarray,
    music: np.ndarray,
    montage_start_sec: float | None,
    dialogue_db: float = -14.0,
    montage_db: float = -2.0,
    sr: int = SR,
    speech_over_music_db: float = SPEECH_OVER_MUSIC_DB,
) -> tuple[np.ndarray, dict]:
    """Mix dialogue stem + music bed with smooth rise into the beat drop & guaranteed voice clarity."""
    n = len(music)
    dlg = dialogue[:n]
    if len(dlg) < n:
        dlg = np.concatenate([dlg, np.zeros((n - len(dlg), 2), np.float32)], axis=0)

    t = np.arange(n, dtype=np.float32) / float(sr)
    total = n / float(sr)

    if montage_start_sec is None or montage_start_sec <= 0.1:
        wgt = np.zeros(n, np.float32)  # Pure montage: full music energy
    else:
        wgt = _smoothstep((montage_start_sec + 0.05 - t) / RISE_SEC)

    gdb = montage_db + (dialogue_db - montage_db) * wgt
    env = (10.0 ** (gdb / 20.0)).astype(np.float32)
    env *= np.clip(t / 0.35, 0.0, 1.0) * np.clip((total - t) / 1.0, 0.0, 1.0)

    # Guarantee active dialogue stays at least `speech_over_music_db` above the music bed
    extra_db = 0.0
    dlg_mask = wgt >= 0.99
    if dlg_mask.any():
        sp = dlg[dlg_mask]
        if len(sp) >= 480:
            fr = sp[: len(sp) // 480 * 480].reshape(-1, 480, 2)
            rms = np.sqrt((fr ** 2).mean(axis=(1, 2)))
            act = rms[rms > 10.0 ** (-45.0 / 20.0)]
            if len(act):
                d_db = float(20.0 * np.log10(np.sqrt((act ** 2).mean()) + 1e-9))
                m_db = float(20.0 * np.log10(np.sqrt(((music[dlg_mask] * env[dlg_mask, None]) ** 2).mean()) + 1e-9))
                extra_db = min(0.0, (d_db - speech_over_music_db) - m_db)
                env *= (10.0 ** (extra_db * wgt / 20.0)).astype(np.float32)

    mixed = dlg + music * env[:, None]
    peak = float(np.max(np.abs(mixed))) if len(mixed) else 0.0
    if peak > 0.98:
        mixed *= (0.98 / peak)
    return mixed.astype(np.float32), {"extra_duck_db": round(extra_db, 1), "speech_over_music_db": speech_over_music_db}


def loudnorm_filter(f32_path: str, sr: int = SR) -> str:
    """Two-pass EBU R128 loudnorm filter targeting -14 LUFS, -1 dBTP."""
    base = "loudnorm=I=-14:TP=-1:LRA=11"
    tail = ",aresample=48000,alimiter=limit=0.89:attack=3:release=60:level=false"
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(sr), "-ac", "2",
             "-i", f32_path, "-af", base + ":print_format=json", "-f", "null", "-"],
            capture_output=True, text=True, timeout=180,
        )
        s = r.stderr
        j = json.loads(s[s.rfind("{"): s.rfind("}") + 1])
        mi, mtp, mlra, mth, off = (float(j[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"))
        if not all(np.isfinite([mi, mtp, mlra, mth, off])) or mi < -70:
            raise ValueError("silent")
        return (
            f"{base}:measured_I={mi:.2f}:measured_TP={mtp:.2f}:measured_LRA={mlra:.2f}"
            f":measured_thresh={mth:.2f}:offset={off:.2f}:linear=true" + tail
        )
    except Exception:
        return base + tail
