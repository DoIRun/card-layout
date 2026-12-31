"""Metric rectification from equal squares at unknown positions and angles."""
import cv2
import numpy as np


# Four sides and both diagonals. Equal sides alone also admit rhombuses.
_START, _END = [0, 1, 2, 3, 0, 1], [1, 2, 3, 0, 2, 3]
_LENGTH2 = np.array([1, 1, 1, 1, 2, 2], float)


def transform(points, homography):
    points = np.asarray(points, np.float64)
    z = points @ homography[2, :2] + homography[2, 2]
    if np.any(z <= 1e-6):
        raise ValueError("The view reaches the horizon. Select a smaller area or raise the camera.")
    return (points @ homography[:2, :2].T + homography[:2, 2]) / z[..., None]


def fit_plane(tags, source_size, tag_mm, matrix=None):
    """Return image -> millimeters, with image-right at the frame center as the X axis.

    After centering the pixels, a plane homography up to translation and rotation
    is H(x) = U x / (1 + p.x), where U is upper triangular. For each trial p
    (the vanishing line), all six distances on every tag are known. Squared
    distances are linear in the three entries of the metric G = U.T U.
    This eliminates all but two unknowns without ever fitting a marker layout.
    """
    source = np.array(source_size, float)
    scale = max(source)
    center = (source - 1) * .5
    normalizer = np.array([[1, 0, -center[0]], [0, 1, -center[1]], [0, 0, scale]]) / scale
    xy = (np.asarray(tags, dtype=np.float64) - center) / scale
    if xy.ndim != 3 or xy.shape[1:] != (4, 2) or not len(xy) or not np.isfinite(xy).all():
        raise ValueError("Expected one or more visible square markers.")
    sides = np.linalg.norm(xy - np.roll(xy, 1, axis=1), axis=2) * scale
    if sides.min() < 8:
        raise ValueError("A marker is too small or foreshortened. Move closer or increase resolution.")
    # Longer edges have lower relative corner uncertainty at the same pixel noise.
    weights = np.sqrt((sides**2).mean(axis=1, keepdims=True))
    weights /= weights.mean()
    rays = None if matrix is None else np.linalg.solve(matrix, np.linalg.inv(normalizer))

    def evaluate(p):
        denominator = 1 + xy @ p
        if denominator.min() <= 1e-5:
            return None
        points = xy / denominator[..., None]
        edges = (points[:, _END] - points[:, _START]) / np.sqrt(_LENGTH2)[None, :, None]
        x, y = edges[..., 0], edges[..., 1]
        if rays is None:
            system = np.stack((x*x, 2*x*y, y*y), axis=2)
            lhs = (system * weights[..., None]).reshape(-1, 3)
            rhs = np.broadcast_to(weights, x.shape).reshape(-1)
            g, _, rank, _ = np.linalg.lstsq(lhs, rhs, rcond=None)
            if rank < 3:
                return None
            metric = np.array([[g[0], g[1]], [g[1], g[2]]])
        else:
            # Known intrinsics constrain the metric to the actual 3-D ray
            # intersections of this plane, leaving only overall scale unknown.
            basis = rays[:, :2] - np.outer(rays[:, 2], p)
            metric = basis.T @ basis
            squared = ((edges @ metric) * edges).sum(axis=2)
            metric *= (squared * weights**2).sum() / ((squared * weights)**2).sum()
        lengths2 = ((edges @ metric) * edges).sum(axis=2)
        return ((lengths2 - 1) * weights).ravel(), metric, lengths2

    def refine(start):
        p = start.copy()
        fit = evaluate(p)
        if fit is None:
            return None
        # Two-variable Gauss-Newton with a backtracking line search. The
        # least-squares metric is solved again for every candidate vanishing line.
        for _ in range(25):
            residual = fit[0]
            if residual @ residual < 1e-20:
                break
            step = 1e-6
            neighbors = [evaluate(p + v) for v in np.eye(2)*step]
            if any(trial is None for trial in neighbors):
                break
            jac = np.column_stack([(trial[0] - residual)/step for trial in neighbors])
            update = np.linalg.lstsq(jac, -residual, rcond=None)[0]
            if np.linalg.norm(update) < 1e-9:
                break
            for _ in range(14):
                trial = evaluate(p + update)
                if trial is not None and trial[0] @ trial[0] < residual @ residual:
                    p, fit = p + update, trial
                    break
                update *= .5
            else:
                break
        return p, fit

    # The denominator of each individual square's inverse homography is
    # independent of its rotation and translation on the tabletop.
    canonical = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    initial = [cv2.getPerspectiveTransform(quad.astype(np.float32), canonical)[2, :2] for quad in xy]
    candidates = [refine(np.median(initial, axis=0)), refine(np.zeros(2))]
    solutions = [s for s in candidates if s is not None and np.linalg.eigvalsh(s[1][1]).min() > 0]
    if not solutions:
        raise ValueError("Could not recover a physical table plane from these markers.")
    p, (_, metric, lengths2) = min(solutions, key=lambda s: np.linalg.norm(s[1][0]))
    error = np.abs(np.sqrt(lengths2) - 1)
    if error.max() > .12:
        raise ValueError("Inconsistent square sizes. Check the print scale, plane, focus and lens distortion.")
    model = np.eye(3)
    model[:2, :2] = np.linalg.cholesky(metric).T * tag_mm
    model[2, :2] = p
    return model @ normalizer, error
