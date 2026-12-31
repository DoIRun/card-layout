from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from card_layout.__main__ import main
from card_layout.imaging import load_photo
from test_layout import FIXTURE, scene


def run(*args):
    output = StringIO()
    with redirect_stdout(output):
        main([str(arg) for arg in args])
    return json.loads(output.getvalue())


class DebugTests(unittest.TestCase):
    def test_marker_diagnostics_without_board(self):
        with TemporaryDirectory() as directory:
            image = Path(directory) / "token.png"
            image.write_bytes(scene(tiles=False))
            target = Path(directory) / "markers"
            summary = run("debug", "markers", image, "--output", target, "--rejected")
            self.assertEqual(summary["ids"], [42])
            info = json.loads((target / "markers.json").read_text())
            self.assertEqual(summary["rejected"], len(info["rejected_corners_px"]))
            self.assertEqual(info["dictionary"], "DICT_4X4_50")
            self.assertEqual(load_photo((target / "markers.png").read_bytes()).shape, (600, 900, 3))

    def test_board_report_uses_marker_geometry_without_card_diagnostics(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "board"
            summary = run("debug", "board", FIXTURE / "table.png", "--output", target,
                          "--lens", FIXTURE / "lens.json", "--align", 21, 24, "--pixels-per-mm", 1)
            self.assertEqual(summary["ids"], [21, 22, 23, 24])
            self.assertEqual(summary["lens"], "supplied")
            report = json.loads((target / "board.json").read_text())
            self.assertEqual(len(report["markers"]), 5)
            self.assertNotIn("cards", report)
            self.assertFalse((target / "cards").exists())
            metrics = report["layout"]["calibration"]["correction"]
            for key in ("skew_deg", "rotation_clockwise_deg", "tilt_from_perpendicular_deg", "zoom_xy"):
                self.assertEqual(summary[key], metrics[key])
            np.testing.assert_allclose(metrics["zoom_xy"], [.88, .96], atol=.05)
            html = (target / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("https://", html)
            for name in ("markers", "undistorted", "projected-grid", "board-grid", "board"):
                self.assertIn(name + ".png", html)
                view = load_photo((target / (name + ".png")).read_bytes())
                if name in ("board-grid", "board"):
                    self.assertEqual(list(view.shape[1::-1]), report["layout"]["size"])
                else:
                    self.assertEqual(view.shape, (792, 1408, 3))
