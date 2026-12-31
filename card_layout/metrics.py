"""Marker measurements and diagnostics for a projective board correction."""
import math

import numpy as np

from .geometry import IDS, TOKEN, diagonal_center


def direction(edge):
    return math.degrees(math.atan2(edge[1], edge[0]))


def describe_marker(i, raw, size, flat=None, offset=None, ppm=None):
    center = diagonal_center(raw)
    role = "token" if i == TOKEN else "tile" if i in IDS else "ignored"
    result = dict(id=i, role=role, corners_px=raw.round(2).tolist(),
                  center_px=center.round(2).tolist(),
                  center_uv=(center/(np.array(size)-1)).round(6).tolist(),
                  source_clockwise_deg=round(direction(raw[1] - raw[0]), 3))
    if flat is not None:
        mm = diagonal_center(flat)
        result.update(table_xy_mm=mm.round(2).tolist(), center_mm=(mm-offset).round(2).tolist(),
                      board_center_px=((mm-offset)*ppm).round(2).tolist(),
                      board_corners_px=((flat-offset)*ppm).round(2).tolist(),
                      edge_lengths_mm=np.linalg.norm(np.roll(flat, -1, axis=0)-flat,
                                                     axis=1).round(3).tolist(),
                      clockwise_deg=round(direction(flat[1] - flat[0]), 3))
    return result


def board_metrics(plane, size, lens, ppm, align, rotate):
    """Describe the correction at the undistorted image center, before translation."""
    center = (np.asarray(size) - 1) / 2
    z = plane[2] @ np.r_[center, 1.]
    # fit_plane maps the image center to (0, 0). Its Jacobian there is A/z.
    jac = plane[:2, :2] / z
    a, b = jac.T
    scales = np.linalg.norm(jac, axis=0)
    angle = math.degrees(math.atan2(float(np.linalg.det(jac)), float(a @ b)))
    tilt = None
    if lens is not None:
        # Inverse homography columns describe the two axes of the physical
        # plane in camera space. Their cross product is its surface normal.
        axes = np.linalg.solve(np.asarray(lens["matrix"]), np.linalg.inv(plane))[:, :2]
        normal = np.cross(axes[:, 0], axes[:, 1])
        tilt = math.degrees(math.atan2(np.hypot(*normal[:2]), abs(normal[2])))
    return dict(tilt_from_perpendicular_deg=None if tilt is None else round(tilt, 4),
                skew_deg=round(angle - 90., 4),
                rotation_clockwise_deg=round(direction(a), 4),
                manual_rotation_deg=rotate,
                alignment_ids=list(align) if align is not None else None,
                zoom_xy=(scales*ppm).round(6).tolist(),
                local_mm_per_pixel_xy=scales.round(6).tolist(),
                projective_terms_per_px=(plane[2, :2]/z).tolist(),
                reference_center_px=center.tolist())
