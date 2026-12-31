"""Locate cards and diagnose marker or board geometry from a local photo."""
import argparse
import json
from pathlib import Path
import sys

import cv2

from .analysis import analyze
from .debug import debug_board, debug_markers


def _arguments(parser, *, board=True):
    parser.add_argument("image", type=Path, help="JPEG or PNG")
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    if not board:
        parser.add_argument("--rejected", action="store_true", help="Show undecoded candidate outlines")
        return
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--lens", type=Path, help="Camera matrix and distortion JSON")
    group.add_argument("--no-lens", action="store_true", help="Disable lens estimation")
    parser.add_argument("--tag-mm", type=float, default=48., help="Side of the black square")
    parser.add_argument("--card-mm", type=float, nargs=2, default=(63.5, 88.9), metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--align", type=int, nargs=2, metavar=("LEFT_ID", "RIGHT_ID"),
                        help="Make the directed line between two tile centers horizontal")
    parser.add_argument("--rotate", type=float, default=0., help="Additional clockwise degrees")
    parser.add_argument("--pixels-per-mm", type=float, help="Zoom of the corrected board")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] not in ("analyze", "debug", "-h", "--help"):
        args.insert(0, "analyze")  # retain the original card-layout IMAGE syntax
    parser = argparse.ArgumentParser(prog="card-layout", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    analysis = commands.add_parser("analyze", help="Save crops, placement map and corrected board")
    _arguments(analysis)
    analysis.add_argument("--expected-count", type=int, help="Warn after detection if count differs")
    analysis.add_argument("--report", action="store_true", help="Include a standalone card viewer")
    debug = commands.add_parser("debug", help="Inspect marker detection or board corrections")
    stages = debug.add_subparsers(dest="stage", required=True)
    _arguments(stages.add_parser("markers", help="Label detected IDs, centers and orientation"), board=False)
    _arguments(stages.add_parser("board", help="Inspect lens, perspective, rotation and scale"))
    args = parser.parse_args(args)
    try:
        photo = args.image.read_bytes()
        if getattr(args, "stage", None) == "markers":
            found = debug_markers(photo, args.output, rejected=args.rejected)
            summary = dict(ids=[m["id"] for m in found["markers"]], rejected=found["rejected_count"])
        else:
            lens = None if args.no_lens else "auto"
            if args.lens:
                lens = json.loads(args.lens.read_text(encoding="utf-8-sig"))
            options = dict(lens=lens, tag_mm=args.tag_mm, card_mm=args.card_mm,
                           align=args.align, rotate=args.rotate, pixels_per_mm=args.pixels_per_mm)
            if args.command == "debug":
                report = debug_board(photo, args.output, **options)
                calibration = report["layout"]["calibration"]
                summary = dict(ids=calibration["ids"], lens=calibration["lens_source"],
                               warnings=report["warnings"], **calibration["correction"])
            else:
                result = analyze(photo, expected_count=args.expected_count, **options)
                result.save(args.output, report=args.report)
                summary = dict(cards=len(result.cards), review_queue=result.placements["review_queue"],
                               warnings=result.placements["warnings"])
    except (ValueError, OSError, TypeError, KeyError, cv2.error) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(output=str(args.output), **summary), allow_nan=False))


if __name__ == "__main__":
    main()
