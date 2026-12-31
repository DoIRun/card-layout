"""Detect freely rotated card outlines, then measure them in the calibrated plane."""
import cv2
import numpy as np

from .plane import fit_plane, transform


IDS = (21, 22, 23, 24)
TOKEN = 42
FAMILY = "DICT_4X4_50"
DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
SIDES = ("top", "right", "bottom", "left")


def undistort(points, lens):
    if lens is None:
        return points
    k = np.asarray(lens["matrix"], dtype=float)
    d = np.asarray(lens["distortion"], dtype=float)
    return cv2.undistortPoints(points.reshape(-1, 1, 2).astype(float), k, d, P=k).reshape(points.shape)


def _estimate_lens(squares, size, tag_mm):
    """Fit a centered, one-term radial model using only the tile edges and diagonals."""
    w, h = size
    if len(squares) < 4 or (np.ptp(squares.mean(axis=1), axis=0) < np.array(size) * .25).any():
        return None
    try:
        _, baseline = fit_plane(squares, size, tag_mm)
        if baseline.max() < .06:
            return None
        limit = np.mean(baseline**2) * .5
    except ValueError:
        limit = .04**2
    # Use image width as the unit for focal length and radial distance. A
    # coarse grid followed by local refinement is deterministic across runs.
    best = None
    for step in (.1, .025):
        if best is None:
            grid = ((f/10, d/5) for f in range(3, 9) for d in range(1, 6))
        else:
            _, f0, d0, _ = best
            grid = ((f0+i*step, d0+2*j*step) for i in range(-2, 3) for j in range(-2, 3))
        for f, d in grid:
            k = [[w*f, 0., (w-1)/2], [0., w*f, (h-1)/2], [0., 0., 1.]]
            trial = dict(size=list(size), matrix=k, distortion=[0., 0., 0., 0., 0., d*f*f, 0., 0.])
            try:
                _, err = fit_plane(undistort(squares, trial), size, tag_mm, np.asarray(k))
            except ValueError:
                continue
            score = np.mean(err**2)
            if score < limit and err.max() < .06:
                best = score, f, d, trial
                limit = score
        if best is None:
            break
    return best[-1] if best else None


def find_markers(image):
    """Return decoded tags in canonical corner order plus undecoded candidates."""
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    polygons, ids, rejected = cv2.aruco.ArucoDetector(DICTIONARY, params).detectMarkers(image)
    tags = [] if ids is None else [
        (int(i), q.reshape(4, 2).astype(float)) for i, q in zip(ids.ravel(), polygons)]
    return sorted(tags, key=lambda t: (t[0], *t[1].mean(axis=0))), rejected


def calibrate(image, lens, tag_mm, *, align=None, rotate=0.):
    h, w = image.shape[:2]
    matrix = None
    if lens is not None and lens != "auto":
        if not isinstance(lens, dict) or not {"matrix", "distortion", "size"} <= lens.keys():
            raise ValueError("Supply a camera model with matrix, distortion and size.")
        if lens["size"] != [w, h]:
            raise ValueError("Use a lens model matching the input resolution.")
        matrix = np.asarray(lens["matrix"], dtype=float)
        d = np.asarray(lens["distortion"], dtype=float)
        if (matrix.shape != (3, 3) or d.ndim != 1 or d.size not in (4, 5, 8, 12, 14)
                or not np.isfinite(matrix).all() or not np.isfinite(d).all()
                or min(matrix[0, 0], matrix[1, 1]) <= 0 or np.linalg.matrix_rank(matrix) < 3):
            raise ValueError("Invalid lens parameters.")
    detected, _ = find_markers(image)
    tags = [(i, q) for i, q in detected if i in (*IDS, TOKEN)]
    squares = [q for i, q in tags if i in IDS]
    if not squares:
        raise ValueError("No calibration tile found. Check visibility of IDs 21–24.")
    squares = np.stack(squares)
    if lens == "auto":
        lens = _estimate_lens(squares, (w, h), tag_mm)
        if lens is not None:
            matrix = np.asarray(lens["matrix"])
    plane, error = fit_plane(undistort(squares, lens), (w, h), tag_mm, matrix)
    if align is not None:
        if len(align) != 2 or align[0] == align[1] or any(i not in IDS for i in align):
            raise ValueError("Alignment requires two distinct board marker IDs.")
        centers = []
        for n in align:
            matches = [q for i, q in tags if i == n]
            if len(matches) != 1:
                raise ValueError(f"Alignment requires exactly one marker with ID {n}.")
            points = transform(undistort(matches[0], lens), plane)
            centers.append(diagonal_center(points))
        dx, dy = centers[1] - centers[0]
        if np.hypot(dx, dy) < 1e-6:
            raise ValueError("Alignment markers have coincident centers.")
        rotate -= float(np.degrees(np.arctan2(dy, dx)))
    if rotate:
        c, s = np.cos(np.radians(rotate)), np.sin(np.radians(rotate))
        plane = np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]]) @ plane
    markers = [(i, q, transform(undistort(q, lens), plane)) for i, q in tags]
    return plane, markers, float(error.max()), lens


def corners(contour):
    approx = cv2.approxPolyDP(contour, cv2.arcLength(contour, True) * .025, True)
    if len(approx) != 4 or not cv2.isContourConvex(approx):
        return None
    pts = contour.reshape(-1, 2).astype(float)
    quad = approx.reshape(-1, 2).astype(float)
    if cv2.contourArea(approx, oriented=True) < 0:
        quad = quad[::-1]
    # Fit long straight sections, avoiding the four rounded corners.
    lines = []
    for a, b in zip(quad, np.roll(quad, -1, axis=0)):
        d = b - a
        size = np.linalg.norm(d)
        if size < 16:
            return None
        t = (pts - a) @ d / (size * size)
        distance = np.abs((pts - a) @ [-d[1], d[0]]) / size
        good = pts[(t > .14) & (t < .86) & (distance < 4)]
        if len(good) < .35 * size:
            return None
        vx, vy, x, y = cv2.fitLine(good, cv2.DIST_L1, 0, .01, .01).ravel().astype(float)
        lines.append([-vy, vx, vy*x - vx*y])
    cross = np.cross(np.roll(lines, 1, axis=0), lines)
    if np.min(np.abs(cross[:, 2])) < .35:
        return None
    result = cross[:, :2] / cross[:, 2, None]
    if np.max(np.linalg.norm(result - quad, axis=1)) > 8:
        return None
    return result


def diagonal_center(q):
    p = np.column_stack((q, np.ones(4)))
    c = np.cross(np.cross(p[0], p[2]), np.cross(p[1], p[3]))
    return c[:2] / c[2]


def detect(gray, plane, markers, lens, card_mm):
    # Thresholds are based on physical dimensions, never on a fixed hand or card count.
    edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), 10, 30)
    contours = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)[0]
    found = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(contour)
        if area < 256:
            break
        q = corners(contour)
        if q is None or not cv2.isContourConvex(q.astype(np.float32)):
            continue
        if (q < 0).any() or (q >= gray.shape[::-1]).any():
            continue
        corrected = undistort(q, lens)
        if not np.isfinite(corrected).all() or (corrected @ plane[2, :2] + plane[2, 2]).min() <= 1e-6:
            continue
        flat = transform(corrected, plane)
        center = flat.mean(axis=0)
        # Exclude both the white margin and the black square of each ArUco tag.
        if any(cv2.pointPolygonTest(m.astype(np.float32), tuple(center), False) >= 0
               for _, _, m in markers):
            continue
        lengths = np.linalg.norm(np.roll(flat, -1, axis=0) - flat, axis=1)
        width, height = lengths.reshape(2, 2).mean(axis=0)
        if width > height:
            q, flat = np.roll(q, -1, axis=0), np.roll(flat, -1, axis=0)
            width, height = height, width
        if (abs(width/card_mm[0] - 1) > .20 or abs(height/card_mm[1] - 1) > .16
                or abs(width * card_mm[1] / (height * card_mm[0]) - 1) > .18):
            continue
        directions = np.roll(flat, -1, axis=0) - flat
        directions /= np.linalg.norm(directions, axis=1)[:, None]
        skew = np.max(np.abs((directions * np.roll(directions, 1, axis=0)).sum(axis=1)))
        fill = area / cv2.contourArea(q.astype(np.float32))
        if skew > .22 or not .88 <= fill <= 1.08:
            continue
        # Canny can produce inner and outer outlines of the same edge.
        if any(np.linalg.norm(other["center"] - center) < .2 * card_mm[0] for other in found):
            continue
        found.append(dict(center=center, raw=q, flat=flat, skew=skew, fill=fill))
    return found


def orient(cards, origin):
    for card in cards:
        flat = card["flat"]
        down = flat[2:].mean(axis=0) - flat[:2].mean(axis=0)
        axis = int(abs(down[1]) > abs(down[0]))
        outward = card["center"][axis] - origin[axis]
        card["side"] = ("top" if outward < 0 else "bottom") if axis else (
            "left" if outward < 0 else "right")
        if down[axis] * outward < 0:
            for key in ("raw", "flat"):
                card[key] = np.roll(card[key], 2, axis=0)
    ordered = []
    for side in SIDES:
        index = 1 if side in ("left", "right") else 0
        row = sorted((c for c in cards if c["side"] == side), key=lambda c: c["center"][index])
        for i, card in enumerate(row, start=1):
            card["id"] = f"{side}-{i:02d}"
            ordered.append(card)
    return ordered
