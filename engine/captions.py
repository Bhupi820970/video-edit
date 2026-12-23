"""2-Tier Mixed Typography + Multi-Color Neon Glow ASS Caption Engine.

Directly implements the visual styles from the 6 viral edit references & 10 screenshots:
- two_tier_neon : small tracked white sans-serif top line + BIG bold/italic serif hero line with neon outer glow
- cinzel_glow   : Cinzel/Trajan serif with dramatic ice-blue / warm gold / red / green glow
- single_neon   : minimal single-line glowing sans-serif ('Wait.. Agamemnon is here?')
Fixes Skywalker's ass_c() missing trailing '&' bug and dynamic height over-padding.
"""
from __future__ import annotations

import os
import re

DEFAULT_GLOW = ["#FF45B5", "#5CE1FF", "#FF3B3B", "#52FF7E", "#FF9A2E"]


def ass_color(hexrgb: str, alpha: int = 0) -> str:
    """Return valid ASS BBGGRR color tag WITH trailing '&' (fixes Skywalker bug)."""
    h = str(hexrgb or "#FFFFFF").lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    return f"&H{alpha:02X}{h[4:6]}{h[2:4]}{h[0:2]}&"


def ass_ts(t: float) -> str:
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60.0
    return f"{h}:{m:02d}:{s:05.2f}"


def esc(text: str) -> str:
    return str(text or "").replace("{", "(").replace("}", ")").replace("\\", "")


def _split_two_tier(text: str) -> tuple[str, str]:
    """Split a phrase into (small_setup_line, BIG_HERO_LINE)."""
    words = str(text or "").strip().split()
    if len(words) <= 2:
        return "", " ".join(words)
    if len(words) == 3:
        return words[0], " ".join(words[1:])
    cut = max(1, (len(words) * 45) // 100)
    return " ".join(words[:cut]), " ".join(words[cut:])


def build_two_tier_ass(
    cues: list[dict],
    out_ass: str,
    canvas_w: int = 1080,
    canvas_h: int = 1920,
    y_center: int | None = None,
    style: str = "two_tier_neon",
    top_font: str = "Montserrat ExtraBold",
    hero_font: str = "Playfair Display",
    hero_italic: bool = True,
    palette: list[str] | None = None,
) -> str:
    """Generate crisp multi-layer neon glow ASS subtitles.

    Each cue dict: {"t0": float, "t1": float, "text": str, "color": optional hex, "hero": optional str, "top": optional str, "note": optional str}.
    """
    pal = list(palette or DEFAULT_GLOW)
    sc = canvas_w / 1080.0
    yc = int(y_center if y_center is not None else round(canvas_h * 0.56))
    fs_top = int(round(36 * sc))
    fs_hero = int(round((58 if style == "cinzel_glow" else 64) * sc))
    fs_note = int(round(30 * sc))
    margin_lr = int(round(60 * sc))
    gap_y = int(round(38 * sc))

    head = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {canvas_w}\n"
        f"PlayResY: {canvas_h}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Top,{top_font},{fs_top},&H00FFFFFF&,&H00FFFFFF&,&H00000000&,&H80000000&,1,0,0,0,100,100,3,0,1,2,2,5,{margin_lr},{margin_lr},0,1\n"
        f"Style: TopGlow,{top_font},{fs_top},&H00FFFFFF&,&H00FFFFFF&,&H60FFFFFF&,&H00000000&,1,0,0,0,100,100,3,0,1,6,0,5,{margin_lr},{margin_lr},0,1\n"
        f"Style: Hero,{hero_font},{fs_hero},&H00FFFFFF&,&H00FFFFFF&,&H00000000&,&H90000000&,1,{-1 if hero_italic else 0},0,0,100,100,2,0,1,2,2,5,{margin_lr},{margin_lr},0,1\n"
        f"Style: HeroGlow,{hero_font},{fs_hero},&H00FFFFFF&,&H00FFFFFF&,&H00FFFFFF&,&H00000000&,1,{-1 if hero_italic else 0},0,0,100,100,2,0,1,9,0,5,{margin_lr},{margin_lr},0,1\n"
        f"Style: Note,{top_font},{fs_note},&H00E8E8E8&,&H00E8E8E8&,&H00000000&,&H80000000&,0,-1,0,0,100,100,1,0,1,2,1,5,{margin_lr},{margin_lr},0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    ev: list[str] = []
    for idx, c in enumerate(cues or []):
        t0, t1 = float(c["t0"]), float(c["t1"])
        if t1 <= t0 + 0.05:
            continue
        col = str(c.get("color") or pal[idx % len(pal)])
        glow_c = ass_color(col, alpha=0x45)
        core_c = ass_color("#FFFFFF", alpha=0x00)
        tint_c = ass_color(col, alpha=0x00)
        # Subtle blur-reveal + crisp pop
        anim = r"{\fad(90,110)\blur3\t(0,130,\blur0)\fscx95\fscy95\t(0,130,\fscx100\fscy100)}"
        glow_anim = r"{\fad(90,110)\blur12\t(0,130,\blur9)}"

        if style == "single_neon":
            txt = esc(c.get("text") or "")
            pos = rf"{{\an5\pos({canvas_w // 2},{yc})}}"
            ev.append(f"Dialogue: 0,{ass_ts(t0)},{ass_ts(t1)},HeroGlow,,0,0,0,,{pos}{glow_anim}{{\\3c{glow_c}\\1c{tint_c}}}{txt}")
            ev.append(f"Dialogue: 1,{ass_ts(t0)},{ass_ts(t1)},Hero,,0,0,0,,{pos}{anim}{{\\1c{core_c}\\3c{tint_c}}}{txt}")
            continue

        top_txt = c.get("top")
        hero_txt = c.get("hero")
        if top_txt is None and hero_txt is None:
            top_txt, hero_txt = _split_two_tier(c.get("text") or "")
        top_txt = esc(str(top_txt or "").upper())
        hero_txt = esc(str(hero_txt or "").upper())

        if top_txt:
            yt = yc - gap_y // 2
            yh = yc + gap_y // 2 + int(round(8 * sc))
            pt = rf"{{\an5\pos({canvas_w // 2},{yt})}}"
            ev.append(f"Dialogue: 0,{ass_ts(t0)},{ass_ts(t1)},TopGlow,,0,0,0,,{pt}{{\\fad(80,100)\\blur8}}{top_txt}")
            ev.append(f"Dialogue: 1,{ass_ts(t0)},{ass_ts(t1)},Top,,0,0,0,,{pt}{{\\fad(80,100)}}{top_txt}")
        else:
            yh = yc

        if hero_txt:
            ph = rf"{{\an5\pos({canvas_w // 2},{yh})}}"
            # Neon outer glow layer + crisp tinted-edge core layer
            ev.append(f"Dialogue: 0,{ass_ts(t0)},{ass_ts(t1)},HeroGlow,,0,0,0,,{ph}{glow_anim}{{\\1c{tint_c}\\3c{glow_c}}}{hero_txt}")
            ev.append(f"Dialogue: 1,{ass_ts(t0)},{ass_ts(t1)},Hero,,0,0,0,,{ph}{anim}{{\\1c{core_c}\\3c{tint_c}}}{hero_txt}")

        if c.get("note"):
            nt = esc(f"({str(c['note']).strip('()')})")
            yn = yc - int(round(110 * sc))
            pn = rf"{{\an5\pos({canvas_w // 2},{yn})}}"
            ev.append(f"Dialogue: 2,{ass_ts(t0)},{ass_ts(t1)},Note,,0,0,0,,{pn}{{\\fad(100,120)}}{nt}")

    with open(out_ass, "w", encoding="utf-8") as fh:
        fh.write(head + "\n".join(ev) + "\n")
    return out_ass
