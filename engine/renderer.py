"""End-to-end 9:16 renderer for all 6 viral edit templates."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import numpy as np

from .audio_mix import SR, loudnorm_filter, mix_dialogue_and_music, song_audio_slice
from .beat_engine import build_montage_grid, compute_song_offset, detect_beats_and_drop
from .captions import build_two_tier_ass
from .framing import choose_crop_or_fit, plate_geometry, sample_faces_for_shot
from .grades import dark_lift_filter, grade_filter, measure_luma
from .overlays import make_emoji_pop, make_feather_mask, make_hook_bar, make_watermark
from .source_guard import filename_has_hardsub, pick_clean_start

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESETS_PATH = os.path.join(ROOT, "templates", "presets.json")
FONTS_DIR = os.path.join(ROOT, "assets", "fonts")
MODELS_DIR = os.path.join(ROOT, "assets", "models")


def load_presets() -> dict:
    with open(PRESETS_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def probe_video(path: str) -> tuple[int, int, float]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:format=duration", "-of", "json", path],
        text=True, timeout=30,
    )
    j = json.loads(out)
    st = (j.get("streams") or [{}])[0]
    w, h = int(st.get("width") or 1920), int(st.get("height") or 1080)
    dur = float((j.get("format") or {}).get("duration") or 0.0)
    return w, h, dur


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({r.returncode}): {r.stderr[-600:]}")


def _cut_segment(
    src: str,
    start: float,
    dur: float,
    out_path: str,
    plate: dict,
    grade_str: str,
    fps: int,
    yunet_path: str,
    flash: bool = False,
    shake: bool = False,
    zoom_punch: bool = False,
) -> None:
    sw, sh, _ = probe_video(src)
    bw, bh = plate["bw"], plate["bh"]
    faces = sample_faces_for_shot(src, start, dur, yunet_path, n=2) if plate["framing"] != "letterbox_black" else []
    mode, (cw, ch, cx, cy) = choose_crop_or_fit(sw, sh, bw, bh, faces)

    vf_parts = []
    if mode == "crop" and (cw != sw or ch != sh):
        vf_parts.append(f"crop={cw}:{ch}:{cx}:{cy}")
        vf_parts.append(f"scale={bw}:{bh}:flags=lanczos")
    else:
        vf_parts.append(f"scale={bw}:{bh}:flags=lanczos:force_original_aspect_ratio=decrease")
        vf_parts.append(f"pad={bw}:{bh}:(ow-iw)/2:(oh-ih)/2:black")
    vf_parts.append("setsar=1")

    luma = measure_luma(src, start, dur)
    lift = dark_lift_filter(luma)
    if lift:
        vf_parts.append(lift)
    if grade_str:
        vf_parts.append(grade_str)
    if zoom_punch:
        vf_parts.append(f"scale=w='trunc(iw*(1+0.05*sin(PI*min(t,0.22)/0.22))/2)*2':h='trunc(ih*(1+0.05*sin(PI*min(t,0.22)/0.22))/2)*2':eval=frame,crop={bw}:{bh}")
    if shake:
        vf_parts.append(f"crop=iw-16:ih-16:8+6*sin(45*t)*exp(-6*t):8+6*cos(40*t)*exp(-6*t),scale={bw}:{bh}")
    if flash:
        vf_parts.append("fade=t=in:st=0:d=0.14:color=white")
    vf_parts.append(f"fps={fps},format=yuv420p")

    _run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{max(0.0, start):.3f}", "-i", src, "-t", f"{max(0.2, dur):.3f}",
        "-vf", ",".join(vf_parts), "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", out_path,
    ])


def render_edit(plan: dict, out_path: str, canvas_w: int = 1080, canvas_h: int = 1920, fps: int = 30) -> dict:
    """Render a complete vertical 9:16 edit from a plan dict."""
    presets = load_presets()
    tpl_name = str(plan.get("template") or "mr_mrs_smith")
    preset = presets.get(tpl_name, presets["mr_mrs_smith"])
    work = tempfile.mkdtemp(prefix="ve_")
    try:
        song_path = plan["song"]
        beat_info = detect_beats_and_drop(song_path)
        drop_sec = float(plan["beat_drop_sec"]) if plan.get("beat_drop_sec") is not None else beat_info["drop_sec"]

        dialogue_clips = list(plan.get("dialogue_clips") or [])
        montage_clips = list(plan.get("montage_clips") or [])
        montage_dur = float(plan.get("montage_duration_sec") or (len(montage_clips) * 0.7 if montage_clips else 0.0))

        # 1. Hook bar (optional, flush on top, auto-hide after duration_sec)
        hook_cfg = plan.get("hook_bar") or preset.get("hook_bar") or {}
        hook_png, hook_h = None, 0
        hook_text = str(hook_cfg.get("text") or plan.get("hook_text") or "").strip()
        if hook_cfg.get("enabled", bool(hook_text)) and hook_text:
            hook_png, hook_h = make_hook_bar(
                hook_text, canvas_w, os.path.join(work, "hook.png"), FONTS_DIR,
                style=str(hook_cfg.get("style") or "white_bar_black_text"),
            )
        hook_dur = hook_cfg.get("duration_sec", preset.get("hook_bar", {}).get("duration_sec"))

        # 2. Plate geometry on pure solid black 9:16 canvas
        first_src = (dialogue_clips[0]["src"] if dialogue_clips else montage_clips[0]["src"])
        sw0, sh0, _ = probe_video(first_src)
        framing = str(plan.get("framing") or preset.get("framing") or "square_1x1")
        plate = plate_geometry(framing, sw0, sh0, canvas_w, canvas_h, top_bar_h=0)
        grade_name = str(plan.get("color_grade") or preset.get("color_grade") or "hdr_cool_teal")
        sharpen = float(plan.get("sharpen") if plan.get("sharpen") is not None else preset.get("sharpen", 0.75))
        g_str = grade_filter(grade_name, sharpen)
        yunet_path = os.path.join(MODELS_DIR, "face_detection_yunet_2023mar.onnx")

        # 3. Cut dialogue clips & compute exact timeline start of montage
        seg_paths: list[str] = []
        tpos = 0.0
        for i, dc in enumerate(dialogue_clips):
            dur = float(dc["end"]) - float(dc["start"])
            sp = os.path.join(work, f"d_{i}.mp4")
            _cut_segment(dc["src"], float(dc["start"]), dur, sp, plate, g_str, fps, yunet_path)
            seg_paths.append(sp)
            tpos += dur

        montage_start = tpos if montage_clips else None
        # Unified song_offset for BOTH beat grid AND audio slice (fixes Skywalker bug!)
        explicit_start = plan.get("song_start_sec")
        song_offset = compute_song_offset(
            drop_sec,
            montage_start if montage_start is not None else 0.0,
            explicit_start_sec=float(explicit_start) if explicit_start is not None else None,
        )

        # Validate no hardsub-tagged source files
        for clip in dialogue_clips + montage_clips:
            if filename_has_hardsub(os.path.basename(str(clip.get("src") or ""))):
                raise RuntimeError(f"Rejected hardsub-tagged source: {clip.get('src')}")

        # 4. Beat-synced montage cuts (auto-skip black/credit frames via source_guard)
        pacing = preset.get("pacing") or {}
        drop_range = pacing.get("drop_cut_sec") or [0.45, 0.75]
        src_durs: dict[str, float] = {}
        if montage_clips and montage_dur > 0:
            grid = build_montage_grid(
                tpos, tpos + montage_dur, beat_info["beats"], song_offset,
                min_cut=float(drop_range[0]), max_cut=float(drop_range[1]),
            )
            for j, (g0, g1) in enumerate(grid):
                mc = montage_clips[j % len(montage_clips)]
                d = g1 - g0
                m_src = mc["src"]
                if m_src not in src_durs:
                    src_durs[m_src] = probe_video(m_src)[2]
                m_start = pick_clean_start(m_src, float(mc["start"]), d, src_durs[m_src])
                sp = os.path.join(work, f"m_{j}.mp4")
                is_drop_hit = (j == 0 and bool(dialogue_clips))
                _cut_segment(
                    m_src, m_start, d, sp, plate, g_str, fps, yunet_path,
                    flash=is_drop_hit,
                    shake=bool(pacing.get("drop_shake")) and j < 4,
                    zoom_punch=j < 6,
                )
                seg_paths.append(sp)
                tpos += d

        total_sec = tpos
        lst = os.path.join(work, "list.txt")
        with open(lst, "w", encoding="utf-8") as fh:
            for p in seg_paths:
                fh.write(f"file '{p}'\n")
        tl_mp4 = os.path.join(work, "tl.mp4")
        _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", tl_mp4])

        # 5. Audio mix (true beat-drop sync + 11 dB dialogue clearance + -14 LUFS)
        dlg_audio = np.zeros((int(round(total_sec * SR)) + SR, 2), np.float32)
        if dialogue_clips:
            cursor = 0
            for dc in dialogue_clips:
                dur = float(dc["end"]) - float(dc["start"])
                if not dc.get("mute", False):
                    from .audio_mix import decode_stereo
                    seg_a = decode_stereo(dc["src"], float(dc["start"]), dur, SR)
                    n_s = min(len(seg_a), len(dlg_audio) - cursor)
                    if n_s > 0:
                        dlg_audio[cursor: cursor + n_s] += seg_a[:n_s]
                cursor += int(round(dur * SR))
        mus_audio = song_audio_slice(song_path, song_offset, total_sec, SR)
        mixed, mix_info = mix_dialogue_and_music(
            dlg_audio, mus_audio, montage_start_sec=montage_start,
            dialogue_db=float(plan.get("dialogue_music_db", -14.0)),
            montage_db=float(plan.get("montage_music_db", -1.5)),
        )
        raw_f32 = os.path.join(work, "mix.f32")
        mixed.tofile(raw_f32)
        af_norm = loudnorm_filter(raw_f32, SR)

        # 6. Optional feather mask (default: none = zero side black shades), captions, watermark, emoji pop
        mask_png = make_feather_mask(
            plate["bw"], plate["bh"], os.path.join(work, "mask.png"),
            mode=str(plan.get("feather_mode") or preset.get("feather_mode") or "none"),
            feather_px=int(plan.get("feather_px") if plan.get("feather_px") is not None else preset.get("feather_px", 0)),
        )
        cap_cfg = preset.get("captions") or {}
        cues = list(plan.get("captions") or [])
        ass_path = None
        if cues and cap_cfg.get("enabled", True):
            ass_path = os.path.join(work, "caps.ass")
            cap_style = str(plan.get("caption_style") or cap_cfg.get("style") or "two_tier_clean")
            hero_font_name = "Cinzel Bold" if "cinzel" in cap_style else ("Playfair Display" if "Playfair" in str(cap_cfg.get("hero_font", "")) else "Barlow Condensed")
            y_pos = int(plan.get("caption_y") or (plate["by"] + plate["bh"] * 0.72))
            build_two_tier_ass(
                cues, ass_path, canvas_w=canvas_w, canvas_h=canvas_h,
                y_center=y_pos, style=cap_style,
                hero_font=hero_font_name,
                hero_italic=("Italic" in str(cap_cfg.get("hero_font", "Italic"))),
                palette=cap_cfg.get("glow_palette"),
            )

        wm_text = str(plan.get("watermark") or "").strip()
        wm_png, wm_w, wm_h = (None, 0, 0)
        if wm_text:
            wm_png, wm_w, wm_h = make_watermark(
                wm_text, canvas_w, FONTS_DIR, os.path.join(work, "wm.png"),
                style=str((preset.get("watermark") or {}).get("style") or "script_glow"),
            )

        emoji_png, em_w, em_h = (None, 0, 0)
        drop_emoji = plan.get("drop_emoji") or cap_cfg.get("drop_emoji")
        if drop_emoji and montage_start is not None:
            res = make_emoji_pop(str(drop_emoji), canvas_w, FONTS_DIR, os.path.join(work, "em.png"))
            if res:
                emoji_png, em_w, em_h = res

        # 7. Final composite on pure solid BLACK 9:16 canvas
        inputs = ["-i", tl_mp4, "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw_f32]
        fc_parts = [
            f"color=c=black:s={canvas_w}x{canvas_h}:r={fps}:d={total_sec:.3f}[bg]",
            f"[bg][0:v]overlay={plate['bx']}:{plate['by']}:shortest=1[v0]",
        ]
        cur = "v0"
        idx = 2
        if mask_png:
            inputs += ["-loop", "1", "-i", mask_png]
            fc_parts.append(f"[{cur}][{idx}:v]overlay={plate['bx']}:{plate['by']}:shortest=1[v{idx}]")
            cur = f"v{idx}"; idx += 1
        if hook_png:
            hy = max(0, plate["by"] - hook_h)
            en = f":enable='between(t,0,{float(hook_dur):.2f})'" if hook_dur else ""
            inputs += ["-loop", "1", "-i", hook_png]
            fc_parts.append(f"[{cur}][{idx}:v]overlay=0:{hy}{en}:shortest=1[v{idx}]")
            cur = f"v{idx}"; idx += 1
        if wm_png:
            wx = (canvas_w - wm_w) // 2
            wy = min(canvas_h - wm_h - 12, plate["by"] + plate["bh"] - wm_h - int(round(12 * canvas_w / 1080.0)))
            inputs += ["-loop", "1", "-i", wm_png]
            fc_parts.append(f"[{cur}][{idx}:v]overlay={wx}:{wy}:shortest=1[v{idx}]")
            cur = f"v{idx}"; idx += 1
        if emoji_png and montage_start is not None:
            ex = (canvas_w - em_w) // 2
            ey = plate["by"] + (plate["bh"] - em_h) // 2
            inputs += ["-loop", "1", "-i", emoji_png]
            fc_parts.append(f"[{cur}][{idx}:v]overlay={ex}:{ey}:enable='between(t,{montage_start:.2f},{montage_start + 1.2:.2f})':shortest=1[v{idx}]")
            cur = f"v{idx}"; idx += 1
        if ass_path:
            fc_parts.append(f"[{cur}]ass={ass_path}:fontsdir={FONTS_DIR}[vsub]")
            cur = "vsub"
        fc_parts.append(f"[{cur}]setsar=1,setdar=9/16,format=yuv420p[vout]")
        fc_parts.append(f"[1:a]{af_norm}[aout]")

        is_4k = canvas_w >= 2160 or canvas_h >= 3840
        bv, maxr, bufs = ("32M", "40M", "64M") if is_4k else ("12M", "16M", "24M")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        _run([
            "ffmpeg", "-y", "-v", "error", *inputs,
            "-filter_complex", ";".join(fc_parts),
            "-map", "[vout]", "-map", "[aout]", "-t", f"{total_sec:.3f}",
            "-c:v", "libx264", "-preset", "fast", "-profile:v", "high",
            "-b:v", bv, "-maxrate", maxr, "-bufsize", bufs,
            "-c:a", "aac", "-b:a", "320k" if is_4k else "256k", "-movflags", "+faststart", out_path,
        ])
        return {
            "template": tpl_name,
            "output": out_path,
            "duration_sec": round(total_sec, 2),
            "bpm": beat_info["bpm"],
            "beat_drop_sec": drop_sec,
            "song_offset_sec": round(song_offset, 3),
            "montage_start_sec": montage_start,
            "mix": mix_info,
            "plate": plate,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
