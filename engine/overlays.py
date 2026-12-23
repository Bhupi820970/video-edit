"""Pre-rendered crisp RGBA overlays: top white hook bar, feathered black vignette masks, watermark, emoji pop."""
from __future__ import annotations

import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def make_hook_bar(
    text: str,
    canvas_w: int,
    out_png: str,
    fonts_dir: str,
    style: str = "white_bar_black_text",
) -> tuple[str, int]:
    """Render a crisp solid white top hook bar (with bold black text + subtle bottom shadow)."""
    scale = canvas_w / 1080.0
    font_path = os.path.join(fonts_dir, "Montserrat-ExtraBold.ttf")
    padx = int(round(42 * scale))
    pady = int(round(20 * scale))
    max_w = canvas_w - 2 * padx

    lines = []
    size = int(round(46 * scale))
    for sz in (48, 44, 40, 36, 32):
        size = int(round(sz * scale))
        f = ImageFont.truetype(font_path, size)
        cur, tmp = "", []
        for w in str(text).strip().split():
            cand = (cur + " " + w).strip()
            if f.getlength(cand) > max_w and cur:
                tmp.append(cur)
                cur = w
            else:
                cur = cand
        if cur:
            tmp.append(cur)
        lines = tmp
        if len(lines) <= 2:
            break
    lines = lines[:2]
    f = ImageFont.truetype(font_path, size)
    line_h = int(round(size * 1.24))
    bar_h = len(lines) * line_h + 2 * pady
    bar_h += bar_h % 2

    dark = style == "black_bar_white_text"
    bg = (0, 0, 0, 255) if dark else (255, 255, 255, 255)
    fg = (255, 255, 255, 255) if dark else (12, 12, 12, 255)

    img = Image.new("RGBA", (canvas_w, bar_h), bg)
    d = ImageDraw.Draw(img)
    y = pady
    for ln in lines:
        tw = f.getlength(ln)
        d.text(((canvas_w - tw) / 2.0, y), ln, font=f, fill=fg)
        y += line_h
    img.save(out_png)
    return out_png, bar_h


def make_feather_mask(
    plate_w: int,
    plate_h: int,
    out_png: str,
    mode: str = "vignette",
    feather_px: int = 44,
) -> str | None:
    """Create a black RGBA overlay mask that softly melts the plate edges into pure black #000000.

    - vignette   : all 4 edges feather smoothly (matches 'Money Really Talks' 1:1 look)
    - edge       : subtle all-around soft edge
    - top_bottom : deep top & bottom fade into black (matches 'Red Wedding / SilenceEdits' look)
    - none       : returns None
    """
    if mode == "none" or feather_px <= 0:
        return None
    f = float(max(8, feather_px))
    yy = np.arange(plate_h, dtype=np.float32)[:, None]
    xx = np.arange(plate_w, dtype=np.float32)[None, :]

    if mode == "top_bottom":
        dist_y = np.minimum(yy, (plate_h - 1) - yy)
        alpha = np.clip(1.0 - dist_y / f, 0.0, 1.0)
        alpha = alpha * alpha * (3.0 - 2.0 * alpha)
        alpha_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        alpha_u8 = np.broadcast_to(alpha_u8, (plate_h, plate_w))
    else:
        dist_y = np.minimum(yy, (plate_h - 1) - yy)
        dist_x = np.minimum(xx, (plate_w - 1) - xx)
        ay = np.clip(1.0 - dist_y / f, 0.0, 1.0)
        ax = np.clip(1.0 - dist_x / (f * (0.85 if mode == "edge" else 1.0)), 0.0, 1.0)
        a = np.maximum(ay, ax)
        a = a * a * (3.0 - 2.0 * a)
        alpha_u8 = np.clip(a * 255.0, 0, 255).astype(np.uint8)

    rgba = np.zeros((plate_h, plate_w, 4), dtype=np.uint8)
    rgba[..., 3] = alpha_u8
    Image.fromarray(rgba, mode="RGBA").save(out_png)
    return out_png


def make_watermark(
    text: str,
    canvas_w: int,
    fonts_dir: str,
    out_png: str,
    style: str = "script_glow",
) -> tuple[str, int, int]:
    """Render a subtle glowing watermark PNG (Cinzel / Serif Italic / Clean) for bottom-center."""
    scale = canvas_w / 1080.0
    if style == "cinzel_glow":
        fp = os.path.join(fonts_dir, "Cinzel-Bold.ttf")
        sz = int(round(28 * scale))
    elif style == "minimal_clean":
        fp = os.path.join(fonts_dir, "Montserrat-ExtraBold.ttf")
        sz = int(round(24 * scale))
    else:  # script_glow -> Playfair Display Italic gives an elegant glowing signature look
        fp = os.path.join(fonts_dir, "PlayfairDisplay-Italic-VF.ttf")
        sz = int(round(32 * scale))
    if not os.path.exists(fp):
        fp = os.path.join(fonts_dir, "Montserrat-ExtraBold.ttf")
    f = ImageFont.truetype(fp, sz)
    pad = int(round(22 * scale))
    bb = f.getbbox(text)
    tw, th = max(1, bb[2] - bb[0]), max(1, bb[3] - bb[1])
    w, h = tw + 2 * pad, th + 2 * pad

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((pad - bb[0], pad - bb[1]), text, font=f, fill=(255, 255, 255, 195))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=6.0 * scale))

    txt = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(txt).text((pad - bb[0], pad - bb[1]), text, font=f, fill=(255, 255, 255, 215))

    out = Image.alpha_composite(glow, txt)
    out.save(out_png)
    return out_png, w, h


def make_emoji_pop(emoji: str, canvas_w: int, fonts_dir: str, out_png: str) -> tuple[str, int, int] | None:
    """Render a crisp color emoji PNG for beat-drop pop (Philippe the Mime style)."""
    fp = os.path.join(fonts_dir, "NotoColorEmoji.ttf")
    if not os.path.exists(fp):
        return None
    try:
        ef = ImageFont.truetype(fp, 109)
        im = Image.new("RGBA", (180, 180), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((16, 16), emoji, font=ef, embedded_color=True)
        bb = im.getbbox()
        if not bb:
            return None
        im = im.crop(bb)
        target = int(round(130 * (canvas_w / 1080.0)))
        im = im.resize((int(target * im.width / max(1, im.height)), target), Image.LANCZOS)
        im.save(out_png)
        return out_png, im.width, im.height
    except Exception:
        return None
