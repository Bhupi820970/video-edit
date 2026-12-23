# video-edit

Next-gen automated 9:16 vertical edit engine built with Python, FFmpeg, YuNet face detection, and multi-layer ASS neon-glow typography.

## All 6 Built-In Templates (`templates/presets.json`)

1. **`firefly_wedding`** *(KEYDEN IX style)* — 1:1 tight square crop on pure black, cool blue/teal + crimson pop, pure music montage with beat drop, no hook/captions, glowing bottom watermark.
2. **`the_fable`** *(SAITAMEDITS style)* — 4:5 tight subject crop on pure black, auto-hiding top white hook bar (3.5s), 2-tier neon glow captions + italic `(context)` notes, clean warm HDR, dialogue → fast burst → beat-drop outro.
3. **`philippe_mime`** *(IMRAN EDIT 90 style)* — Solid black letterbox bars, hyper-vibrant HDR, short heavy-bass drop + shake + center emoji pop (`💀`).
4. **`mr_mrs_smith`** *(yymovie / "Money Really Talks" style)* — 1:1 feathered vignette plate on pure black, top white hook bar (3s), 2-tier mixed font (clean white sans + bold italic serif) with mood-colored neon outer glow, cool teal / warm amber HDR.
5. **`matilda`** *(yymovie style)* — 1:1 feathered vignette plate, 2s top white hook bar, sharp contrast HDR, blur-reveal captions, fast flash outro.
6. **`the_odyssey`** *(Lone King Edits + Red Wedding / SilenceEdits style)* — 4:5 vertical plate with deep top/bottom feathered fade into pure black, Cinzel serif neon glow, dark firelight amber / teal-orange moody grade, subtle drop shake.

## Key Upgrades Over `skywalker-shorts`

- **True Beat-Drop Sync:** `engine/beat_engine.py` uses one shared `song_offset = beat_drop_sec - montage_start_sec` for **both** the montage cut grid and `song_audio_slice()`.
- **Zero-Cut Smart Framing:** `engine/framing.py` uses YuNet face detection — single character gets tight `1:1` / `4:5` crop; 2+ faces or wide shots automatically fall back to full-width fit so nothing is ever cut.
- **Solid Black Feathered Canvas:** Pure `#000000` background with soft pre-rendered vignette/edge alpha masks (zero muddy blurred BG).
- **Fixed Dialogue-Over-Music Mix:** `SPEECH_OVER_MUSIC_DB = 11.0` with smooth glide rise into the beat drop and two-pass EBU R128 `-14 LUFS` loudnorm.
- **Bulletproof Queue State:** `engine/queue_state.py` prevents infinite `cap` retry loops and adds a circuit-breaker for dead sources/bots.
- **Clean Repo:** No `state` commits spamming GitHub Pages.

## Quick Start

```bash
pip install -r requirements.txt
pytest -q
python3 scripts/render_plan.py plans/your_plan.json -o output/final.mp4
```

Use `--4k` for `2160x3840` 60fps output.
