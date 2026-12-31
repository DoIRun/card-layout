"""Deterministic photo analysis. Only explicitly flagged crops can reach a reviewer."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from .geometry import TOKEN, calibrate, detect, diagonal_center, orient
from .imaging import crop_card, load_photo, png, rectify
from .metrics import board_metrics, describe_marker


@dataclass
class Analysis:
    placements: dict
    layout: dict
    board: np.ndarray
    crops: dict[str, np.ndarray]

    @property
    def player_marker(self):
        """The unique token, or None when no unambiguous token is visible."""
        return self.placements["player_marker"]

    @property
    def board_markers(self):
        return self.placements["board_markers"]

    @property
    def cards(self):
        return self.placements["cards"]

    def review_with(self, reviewer):
        """Call reviewer(id, png_bytes, reasons) once per flag. Keep interpretations separate."""
        return {card["id"]: reviewer(card["id"], png(self.crops[card["id"]]), tuple(card["reasons"]))
                for card in self.placements["cards"] if card["needs_ai"]}

    def save(self, directory, *, report=False):
        """Save to a fresh directory. A previous capture is never overwritten."""
        dest = Path(directory)
        dest.mkdir(parents=True, exist_ok=False)
        (dest / "cards").mkdir()
        (dest / "board.png").write_bytes(png(self.board))
        for name, crop in self.crops.items():
            (dest / "cards" / f"{name}.png").write_bytes(png(crop))
        for name, obj in (("placements", self.placements), ("layout", self.layout)):
            (dest / f"{name}.json").write_text(
                json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        if report:
            from .viewer import render
            (dest / "index.html").write_text(render(self), encoding="utf-8")
        return dest


def _layout(image, tags, cards, plane, error, tag_mm, lens, ppm):
    # Frame the detected content. Coordinates relative to the image center stay
    # independent of this crop, even when a hand changes the bounds.
    points = np.concatenate([*(q for _, _, q in tags), *(c["flat"] for c in cards)])
    offset = points.min(axis=0) - 56.
    extent = points.max(axis=0) - offset + 56.
    position = np.eye(3)
    position[:2, 2] = -offset
    if not np.isfinite(extent * ppm).all() or max(extent * ppm) > 8192:
        raise ValueError("Board too large. Check tile scale or reduce pixels_per_mm.")
    size = np.ceil(extent * ppm).astype(int).tolist()
    image_to_mm = position @ plane
    layout = dict(size=size, regions={"play": [0, 0, 1, 1]}, lens=lens,
                  calibration=dict(ids=[i for i, _, _ in tags if i != TOKEN],
                                   tag_mm=tag_mm, source_size=list(image.shape[1::-1]),
                                   pixels_per_mm=ppm, span_mm=extent.tolist(),
                                   max_scale_disagreement=error,
                                   image_to_mm=image_to_mm.tolist(),
                                   image_to_board_px=(np.diag([ppm, ppm, 1.]) @ image_to_mm).tolist()))
    return layout, offset


def _extract(c, board, offset, ppm, ratio, image_size):
    rect = (c["flat"] - offset) * ppm
    tile = crop_card(board, rect, ratio)
    core = cv2.cvtColor(tile[7:-7, 5:-5], cv2.COLOR_BGR2GRAY)
    low, high = np.percentile(core, [1, 95])
    reasons = []
    if high - low < 80:
        reasons.append("low_ink_contrast")
    if c["skew"] > .12 or abs(c["fill"] - 1) > .06:
        reasons.append("uncertain_boundary")
    edge = rect[1] - rect[0]
    point = diagonal_center(c["raw"])
    record = dict(id=c["id"], side=c["side"], crop=f"cards/{c['id']}.png",
                  center_px=point.round(2).tolist(),
                  center_uv=(point / (np.array(image_size) - 1)).round(6).tolist(),
                  corners_px=c["raw"].round(2).tolist(),
                  board_center_px=((c["center"] - offset) * ppm).round(2).tolist(),
                  board_corners_px=rect.round(2).tolist(),
                  center_mm=(c["center"] - offset).round(2).tolist(),
                  table_xy_mm=c["center"].round(2).tolist(),
                  clockwise_deg=round(float(np.degrees(np.arctan2(edge[1], edge[0]))), 2),
                  ink_contrast=round(float(high-low), 1),
                  needs_ai=bool(reasons), reasons=reasons)
    return record, tile


def analyze(data: bytes, *, lens="auto", tag_mm=48., card_mm=(63.5, 88.9), expected_count=None,
            align=None, rotate=0., pixels_per_mm=None):
    """Analyze JPEG or PNG bytes. An expected count only checks the result."""
    if not np.isfinite(tag_mm) or tag_mm <= 0:
        raise ValueError("tag_mm must be the positive side length of the printed black square.")
    if (len(card_mm) != 2 or not np.isfinite(card_mm).all() or not 0 < card_mm[0] < card_mm[1]
            or card_mm[0]/card_mm[1] < .35):
        raise ValueError("Supply the shorter and longer sides of a rectangular card in mm.")
    if expected_count is not None and (type(expected_count) is not int or expected_count < 0):
        raise ValueError("Expected count must be a nonnegative integer.")
    if not np.isfinite(rotate):
        raise ValueError("Use a finite clockwise rotation in degrees.")
    if pixels_per_mm is not None and (not np.isfinite(pixels_per_mm) or pixels_per_mm <= 0):
        raise ValueError("pixels_per_mm must be positive and finite.")
    image = load_photo(data)
    h, w = image.shape[:2]
    auto = lens == "auto"
    plane, tags, error, lens = calibrate(image, lens, tag_mm, align=align, rotate=rotate)
    cards = detect(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), plane, tags, lens, card_mm)
    origin = np.mean([q for i, _, q in tags if i != TOKEN], axis=(0, 1))
    cards = orient(cards, origin)
    ppm = pixels_per_mm if pixels_per_mm is not None else max(2, int(np.ceil(80 / card_mm[0])))
    layout, offset = _layout(image, tags, cards, plane, error, tag_mm, lens, ppm)
    layout["calibration"]["lens_source"] = "none" if lens is None else "estimated" if auto else "supplied"
    layout["calibration"]["correction"] = board_metrics(plane, (w, h), lens, ppm, align, rotate)
    board = rectify(image, layout)
    records, crops = [], {}
    for card in cards:
        record, tile = _extract(card, board, offset, ppm, card_mm[0]/card_mm[1], (w, h))
        records.append(record)
        crops[record["id"]] = tile
    markers = [describe_marker(i, raw, (w, h), flat, offset, ppm) for i, raw, flat in tags]
    tiles = [item for item in markers if item["role"] == "tile"]
    tokens = [item for item in markers if item["role"] == "token"]
    warnings = []
    if len(tokens) > 1:
        warnings.append("multiple_player_markers")
    if len(layout["calibration"]["ids"]) < 3:
        warnings.append("limited_calibration_coverage")
    if error > .08:
        warnings.append("check_lens_or_tile_scale")
    if expected_count is not None and len(records) != expected_count:
        warnings.append("card_count_mismatch")
    placements = dict(sha256=hashlib.sha256(data).hexdigest(), image_size=[w, h],
                      board_size=layout["size"], pixels_per_mm=ppm,
                      coordinates="x right, y down from top left. Card corners in crop order TL TR BR BL. Marker corners in decoded order.",
                      metric="center_mm from board top left. table_xy_mm from the source frame center on the plane.",
                      orientation="Card bottom faces estimated seat. Clockwise angle in the board plane.",
                      markers=markers, board_markers=tiles,
                      player_marker=tokens[0] if len(tokens) == 1 else None,
                      cards=records, warnings=warnings, expected_count=expected_count,
                      review_queue=[c["id"] for c in records if c["needs_ai"]])
    return Analysis(placements, layout, board, crops)
