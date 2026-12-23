"""Unit tests for video-edit core engine (all 6 templates, beat sync, framing, captions, queue)."""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.audio_mix import SPEECH_OVER_MUSIC_DB, mix_dialogue_and_music
from engine.beat_engine import build_montage_grid, compute_song_offset
from engine.captions import ass_color, build_two_tier_ass
from engine.framing import choose_crop_or_fit, plate_geometry
from engine.grades import dark_lift_filter, grade_filter
from engine.queue_state import mark_provider_dead, provider_available, record_failure, should_process


def test_all_six_templates_present():
    with open("templates/presets.json", "r", encoding="utf-8") as fh:
        p = json.load(fh)
    expected = {
        "firefly_wedding",
        "the_fable",
        "philippe_mime",
        "mr_mrs_smith",
        "matilda",
        "the_odyssey",
    }
    assert expected.issubset(p.keys())
    for name in expected:
        assert p[name]["background"] == "black"


def test_song_offset_single_source_of_truth():
    off = compute_song_offset(beat_drop_sec=28.5, montage_start_sec=10.0)
    assert off == 18.5
    beats = [18.5, 19.1, 19.7, 20.3, 20.9, 21.5, 22.1]
    grid = build_montage_grid(10.0, 14.0, beats, off, min_cut=0.45, max_cut=0.85)
    assert len(grid) >= 4
    assert abs(grid[0][0] - 10.0) < 0.01
    assert abs(grid[-1][1] - 14.0) < 0.01


def test_zero_cut_framing_fallback_on_two_faces():
    # Single face centered -> crop allowed
    mode1, box1 = choose_crop_or_fit(1920, 1080, 1080, 1080, [(860, 260, 200, 240)])
    assert mode1 == "crop" and box1[0] == 1080
    # Two faces far apart -> auto fallback to full landscape fit (zero cut!)
    mode2, box2 = choose_crop_or_fit(1920, 1080, 1080, 1080, [(120, 250, 200, 240), (1560, 250, 200, 240)])
    assert mode2 == "fit" and box2 == (1920, 1080, 0, 0)


def test_plate_geometry_modes():
    sq = plate_geometry("square_1x1", 1920, 1080, 1080, 1920)
    assert sq["bw"] == 1080 and sq["bh"] == 1080
    v45 = plate_geometry("vertical_4x5", 1920, 1080, 1080, 1920)
    assert v45["bw"] == 1080 and v45["bh"] == 1350
    lb = plate_geometry("letterbox_black", 1920, 1080, 1080, 1920)
    assert lb["bw"] == 1080 and lb["bh"] == 608


def test_ass_color_has_trailing_ampersand():
    assert ass_color("#FF45B5", 0x45) == "&H45B545FF&"
    assert ass_color("#5CE1FF", 0x00).endswith("&")


def test_build_two_tier_ass_writes_events(tmp_path):
    out = tmp_path / "c.ass"
    build_two_tier_ass(
        [{"t0": 0.0, "t1": 2.0, "text": "I UNDERESTIMATED YOU", "color": "#FF45B5", "note": "cold silence"}],
        str(out),
    )
    txt = out.read_text(encoding="utf-8")
    assert "HeroGlow" in txt and "Top" in txt and "Note" in txt and "&H45B545FF&" in txt


def test_grades_and_auto_light():
    assert "colorbalance" in grade_filter("cool_blue_crimson", 0.7)
    assert "unsharp" in grade_filter("hdr_cool_teal", 0.8)
    assert dark_lift_filter(30.0).startswith("eq=gamma=")
    assert dark_lift_filter(140.0) == ""


def test_audio_mix_clearance():
    assert SPEECH_OVER_MUSIC_DB >= 10.0
    sr = 48000
    n = sr * 6
    dlg = np.full((n, 2), 0.12, np.float32)
    mus = np.full((n, 2), 0.45, np.float32)
    mixed, info = mix_dialogue_and_music(dlg, mus, montage_start_sec=4.0, sr=sr)
    assert mixed.shape == (n, 2)
    assert info["extra_duck_db"] < 0.0


def test_queue_prevents_infinite_cap_loop():
    e = None
    for _ in range(3):
        e = record_failure(e, "dlg", cap_hit=True, now=1000.0)
    assert e["status"] == "failed" and e["attempts"] == 3
    assert should_process(e, now=999999.0) is False

    st = {}
    assert provider_available(st, "bot1", now=100.0) is True
    mark_provider_dead(st, "bot1", cooldown_sec=600.0, now=100.0)
    assert provider_available(st, "bot1", now=200.0) is False
    assert provider_available(st, "bot1", now=800.0) is True
