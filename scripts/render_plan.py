#!/usr/bin/env python3
"""CLI runner: render any JSON plan into a vertical 9:16 edit.

Usage:
  python3 scripts/render_plan.py plans/example_money_talks.json -o output/demo.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.renderer import render_edit


def main() -> int:
    ap = argparse.ArgumentParser(description="Render a 9:16 viral edit from a JSON plan.")
    ap.add_argument("plan", help="Path to plan JSON file")
    ap.add_argument("-o", "--output", default="output/final.mp4", help="Output MP4 path")
    ap.add_argument("--4k", dest="four_k", action="store_true", help="Render at 2160x3840 4K60")
    ap.add_argument("--fps", type=int, default=30, help="Frame rate (default: 30, 60 for --4k)")
    args = ap.parse_args()

    with open(args.plan, "r", encoding="utf-8") as fh:
        plan = json.load(fh)
    cw, ch = (2160, 3840) if args.four_k else (1080, 1920)
    fps = 60 if args.four_k and args.fps == 30 else args.fps
    info = render_edit(plan, args.output, canvas_w=cw, canvas_h=ch, fps=fps)
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
