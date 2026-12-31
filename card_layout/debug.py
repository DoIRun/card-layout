"""Board-only diagnostics. No per-card debug data or calls to a reviewer."""
import json
from pathlib import Path

import cv2
import numpy as np

from .analysis import analyze
from .geometry import FAMILY, find_markers, undistort
from .imaging import load_photo, png, warp
from .metrics import describe_marker

INK = (37, 30, 16)
COLORS = {"tile": (185, 245, 52), "token": (46, 191, 255), "ignored": (200, 200, 200)}


def _write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _overlay(image, markers, *, board=False, rejected=()):
    out = image.copy()
    h, w = out.shape[:2]
    scale = float(np.clip(w / 2300, .42, 1.05))
    stroke = max(1, round(scale * 3))
    for polygon in rejected:
        cv2.polylines(out, [np.rint(polygon).astype(np.int32)], True, (135, 105, 228), 1, cv2.LINE_AA)
    prefix = "board_" if board else ""
    for marker in markers:
        color = COLORS[marker["role"]]
        corners = np.rint(marker[prefix+"corners_px"]).astype(np.int32)
        center = tuple(np.rint(marker[prefix+"center_px"]).astype(int))
        for shade, width in ((INK, stroke+2), (color, stroke)):
            cv2.polylines(out, [corners], True, shade, width, cv2.LINE_AA)
            cv2.drawMarker(out, center, shade, cv2.MARKER_CROSS, 8*stroke+1, width, cv2.LINE_AA)
        cv2.circle(out, tuple(corners[0]), stroke*3, INK, -1, cv2.LINE_AA)
        cv2.circle(out, tuple(corners[0]), stroke*2, color, -1, cv2.LINE_AA)
        label = f"{marker['role'].upper()} {marker['id']}"
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, stroke)
        x = max(5, min(w-tw-6, center[0]-tw//2))
        y = int(corners[:, 1].min()) - baseline - 12
        if y < th+5:
            y = int(corners[:, 1].max()) + th + 12
        y = min(h-baseline-6, y)
        cv2.rectangle(out, (x-5, y-th-5), (x+tw+5, y+baseline+3), INK, -1)
        cv2.putText(out, label, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, stroke, cv2.LINE_AA)
    return out


def debug_markers(data, output, *, rejected=False):
    """Inspect dictionary matches, even when a board cannot be fitted."""
    image = load_photo(data)
    size = list(image.shape[1::-1])
    tags, candidates = find_markers(image)
    records = [describe_marker(i, raw, size) for i, raw in tags]
    result = dict(dictionary=FAMILY, image_size=size, corner_refinement="subpixel",
                  markers=records, rejected_count=len(candidates),
                  legend="Green tile, amber token, gray unused ID. Dot marks decoded corner 0. Cross marks center.")
    if rejected:
        result["rejected_corners_px"] = [p.reshape(4, 2).tolist() for p in candidates]
    dest = Path(output)
    dest.mkdir(parents=True, exist_ok=False)
    overlay = _overlay(image, records, rejected=candidates if rejected else ())
    (dest / "markers.png").write_bytes(png(overlay))
    _write_json(dest / "markers.json", result)
    return result


def _lens_view(source, lens):
    if lens is None:
        return source, np.eye(3)
    # Fit the corrected lens view to the original display size. The board
    # homography still refers to undistorted pixels before this display fit.
    h, w = source.shape[:2]
    extent = np.array([w - 1., h - 1.])
    edges = np.array([[0., 0.], [1., 0.], [1., 1.], [0., 1.], [0., 0.]]) * extent
    points = undistort(np.linspace(edges[:-1], edges[1:], 33).reshape(-1, 2), lens)
    scale = np.min(extent / np.ptp(points, axis=0))
    view = np.diag([scale, scale, 1.])
    view[:2, 2] = (extent - scale * (points.min(axis=0) + points.max(axis=0))) / 2
    return warp(source, lens, view, (w, h)), view


def _grids(board, undistorted, layout, view):
    cal = layout["calibration"]
    matrix = np.asarray(cal["image_to_board_px"])
    inverse = view @ np.linalg.inv(matrix)
    step = 100 * cal["pixels_per_mm"]
    if step < 10:
        raise ValueError("Use at least 0.1 pixels per mm for a visible 100 mm debug grid.")
    flat, projected = board.copy(), undistorted.copy()
    h, w = flat.shape[:2]
    for axis, length in enumerate((w, h)):
        for k in range(int(length/step) + 1):
            value = k*step
            segment = np.array([[value, 0], [value, h-1]] if axis == 0 else
                               [[0, value], [w-1, value]], dtype=float)
            color = (210, 230, 110) if k % 5 else (107, 219, 255)
            for target, points in ((flat, segment), (projected, segment @ inverse[:2, :2].T + inverse[:2, 2])):
                if target is projected:
                    z = segment @ inverse[2, :2] + inverse[2, 2]
                    if np.min(z) <= 1e-6:
                        continue
                    points = points / z[:, None]
                a, b = np.rint(np.clip(points, -1e6, 1e6)).astype(np.int32)
                cv2.line(target, tuple(a), tuple(b), color, 2 if k % 5 == 0 else 1, cv2.LINE_AA)
    return cv2.addWeighted(board, .35, flat, .65, 0), cv2.addWeighted(undistorted, .35, projected, .65, 0)


def _page(result):
    cal = result.layout["calibration"]
    correction = cal["correction"]
    tilt = correction["tilt_from_perpendicular_deg"]
    zoom = correction["zoom_xy"]
    values = [
        ("Camera tilt", f"{tilt:.2f}°" if tilt is not None else "Unknown"),
        ("Axis skew", f"{correction['skew_deg']:+.2f}°"),
        ("Clockwise rotation", f"{correction['rotation_clockwise_deg']:+.2f}°"),
        ("Center zoom X / Y", f"{zoom[0]:.2f}× / {zoom[1]:.2f}×"),
        ("Output scale", f"{cal['pixels_per_mm']:g} px/mm"),
        ("Max tile error", f"{cal['max_scale_disagreement']:.1%}"),
    ]
    tiles = "".join(f"<div>{k}<strong>{v}</strong></div>" for k, v in values)
    steps = [("markers", "Markers"), ("undistorted", "Lens correction"),
             ("projected-grid", "Perspective"), ("board-grid", "Board grid"), ("board", "Clean board")]
    tabs = "".join(f'<button data-src="{key}.png">{label}</button>' for key, label in steps)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Board correction</title>
<style>
body{{background:#10201f;color:#f2f7ef;margin:3vw auto;padding:0 3vw;max-width:1440px;font:15px system-ui}}
h1{{margin:0 0 .3em;letter-spacing:-.04em}}p,div{{color:#b5cdc5;line-height:1.55}}
section,nav{{display:flex;flex-wrap:wrap;gap:10px;margin:1.3em 0}}
div{{flex:auto;background:#1c3330;padding:14px;border-radius:8px;font-size:13px}}
strong{{display:block;color:#fff;font-size:21px;font-weight:550}}
button{{color:#dcf8ec;background:#25453e;border:0;border-radius:6px;padding:.7em 1em;font:inherit;cursor:pointer}}
button[aria-pressed=true]{{color:#142920;background:#8cf0c2}}img{{width:100%;max-height:65vh;object-fit:contain}}
</style>
<h1>Board correction</h1><p>{len(result.board_markers)} board tiles · Lens model {cal['lens_source']} ·
Tilt is estimated from the lens model when available. Skew and zoom are measured at the image center.</p>
<section>{tiles}</section><nav>{tabs}</nav>
<img alt="Board correction stage" src="markers.png">
<p>Green outlines identify board tiles. Amber marks the player token. Dots show the first decoded corner.
Grid lines are 100 mm apart on the playing surface. Gold lines mark every 500 mm.</p>
<script>
const tabs=document.querySelectorAll('button');
for(const tab of tabs) tab.onclick=()=>{{
 for(const item of tabs)item.setAttribute('aria-pressed',item===tab);
 const image=document.querySelector('img');image.src=tab.dataset.src;image.alt=tab.textContent;
}};
tabs[0].click();
</script></html>"""


def debug_board(data, output, **options):
    """Render intermediate views using the same coordinate system as analyze()."""
    result = analyze(data, **options)
    source = load_photo(data)
    undistorted, view = _lens_view(source, result.layout["lens"])
    grid, perspective = _grids(result.board, undistorted, result.layout, view)
    markers = result.placements["markers"]
    dest = Path(output)
    dest.mkdir(parents=True, exist_ok=False)
    for name, image in (("markers", _overlay(source, markers)),
                        ("undistorted", undistorted), ("projected-grid", perspective),
                        ("board-grid", _overlay(grid, markers, board=True)), ("board", result.board)):
        (dest / (name + ".png")).write_bytes(png(image))
    report = dict(layout=result.layout, dictionary=FAMILY, markers=markers, lens_view_matrix=view.tolist(),
                  grid_mm=100, warnings=result.placements["warnings"])
    _write_json(dest / "board.json", report)
    (dest / "index.html").write_text(_page(result), encoding="utf-8")
    return report
