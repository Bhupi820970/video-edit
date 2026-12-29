"""Clean colorful 2-tier mixed typography ASS caption engine.

Per user feedback:
- Colorful WORDS themselves (NOT blinding neon background glow/bloom!)
- Crisp thin dark outline + subtle drop shadow for sharp readability on any scene
- Top line: clean crisp white sans-serif
- Hero line: bold serif/display font in vivid clean accent color
"""
from __future__ import annotations

DEFAULT_COLORS = ["#FF4D94", "#38BDF8", "#FF4B4B", "#4ADE80", "#FBBF24"]


def ass_color(hexrgb: str, alpha: int = 0) -> str:
    """Return valid ASS BBGGRR color tag WITH trailing '&'."""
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
    style: str = "two_tier_clean",
    top_font: str = "Montserrat ExtraBold",
    hero_font: str = "Playfair Display",
    hero_italic: bool = True,
    palette: list[str] | None = None,
) -> str:
    """Generate crisp colorful captions with NO heavy background glow halo."""
    pal = list(palette or DEFAULT_COLORS)
    sc = canvas_w / 1080.0
    yc = int(y_center if y_center is not None else round(canvas_h * 0.56))
    fs_top = int(round(36 * sc))
    fs_hero = int(round((58 if style == "cinzel_clean" else 64) * sc))
    fs_note = int(round(30 * sc))
    margin_lr = int(round(60 * sc))
    gap_y = int(round(40 * sc))
    bord_top = max(2, int(round(2.5 * sc)))
    bord_hero = max(2, int(round(3.0 * sc)))
    shad = max(2, int(round(2.5 * sc)))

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
        f"Style: Top,{top_font},{fs_top},&H00FFFFFF&,&H00FFFFFF&,&H00080808&,&H90000000&,1,0,0,0,100,100,2.5,0,1,{bord_top},{shad},5,{margin_lr},{margin_lr},0,1\n"
        f"Style: Hero,{hero_font},{fs_hero},&H00FFFFFF&,&H00FFFFFF&,&H00080808&,&H90000000&,1,{-1 if hero_italic else 0},0,0,100,100,1.5,0,1,{bord_hero},{shad},5,{margin_lr},{margin_lr},0,1\n"
        f"Style: Note,{top_font},{fs_note},&H00EAEAEA&,&H00EAEAEA&,&H00080808&,&H90000000&,0,-1,0,0,100,100,1,0,1,{max(1, bord_top - 1)},1,5,{margin_lr},{margin_lr},0,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    ev: list[str] = []
    for idx, c in enumerate(cues or []):
        t0, t1 = float(c["t0"]), float(c["t1"])
        if t1 <= t0 + 0.05:
            continue
        col = str(c.get("color") or pal[idx % len(pal)])
        word_c = ass_color(col, alpha=0x00)
        outline_c = ass_color("#0A0A0A", alpha=0x10)
        # Clean subtle pop without blinding blur/glow blob
        anim = r"{\fad(60,80)\fscx96\fscy96\t(0,95,\fscx100\fscy100)}"

        if style in ("single_clean", "single_neon"):
            txt = esc(c.get("text") or "")
            pos = rf"{{\an5\pos({canvas_w // 2},{yc})}}"
            ev.append(f"Dialogue: 1,{ass_ts(t0)},{ass_ts(t1)},Hero,,0,0,0,,{pos}{anim}{{\\1c{word_c}\\3c{outline_c}}}{txt}")
            continue

        top_txt = c.get("top")
        hero_txt = c.get("hero")
        if top_txt is None and hero_txt is None:
            top_txt, hero_txt = _split_two_tier(c.get("text") or "")
        top_txt = esc(str(top_txt or "").upper())
        hero_txt = esc(str(hero_txt or "").upper())

        if top_txt:
            yt = yc - gap_y // 2
            yh = yc + gap_y // 2 + int(round(10 * sc))
            pt = rf"{{\an5\pos({canvas_w // 2},{yt})}}"
            ev.append(f"Dialogue: 1,{ass_ts(t0)},{ass_ts(t1)},Top,,0,0,0,,{pt}{{\\fad(60,80)}}{top_txt}")
        else:
            yh = yc

        if hero_txt:
            ph = rf"{{\an5\pos({canvas_w // 2},{yh})}}"
            # Pure colorful word text with crisp dark outline — NO glowing background blob
            ev.append(f"Dialogue: 2,{ass_ts(t0)},{ass_ts(t1)},Hero,,0,0,0,,{ph}{anim}{{\\1c{word_c}\\3c{outline_c}}}{hero_txt}")

        if c.get("note"):
            nt = esc(f"({str(c['note']).strip('()')})")
            yn = yc - int(round(98 * sc))
            pn = rf"{{\an5\pos({canvas_w // 2},{yn})}}"
            ev.append(f"Dialogue: 2,{ass_ts(t0)},{ass_ts(t1)},Note,,0,0,0,,{pn}{{\\fad(70,90)}}{nt}")

    with open(out_ass, "w", encoding="utf-8") as fh:
        fh.write(head + "\n".join(ev) + "\n")
    return out_ass
