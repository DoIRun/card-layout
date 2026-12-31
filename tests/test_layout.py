import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from card_layout import analyze, markers
from card_layout.geometry import DICTIONARY
from card_layout.imaging import load_photo, png


FIXTURE = Path(__file__).resolve().parents[1]/"examples"


def scene(cards=True, tiles=True):
    frame = np.full((600, 900, 3), 106, np.uint8)
    tags = [(42, 450, 300)]
    if tiles:
        tags += [(21, 75, 75), (22, 825, 75), (23, 825, 525), (24, 75, 525)]
    for n, x, y in tags:
        frame[y-32:y+32, x-32:x+32] = 255
        frame[y-24:y+24, x-24:x+24] = cv2.aruco.generateImageMarker(DICTIONARY, n, 48)[:, :, None]
    if cards:
        for x, y, width, height in [(450, 111, 64, 90), (450, 490, 64, 90),
                                    (180, 300, 90, 64), (710, 300, 90, 64)]:
            frame[y-height//2:y+height//2, x-width//2:x+width//2] = 232
            if x != 180:
                cv2.circle(frame, (x, y), 12, (5, 5, 5), -1)
    return png(frame)


class CardLayoutTests(unittest.TestCase):
    def test_extract_order_and_selective_review(self):
        photo = scene()
        result = analyze(photo)
        self.assertEqual(list(result.crops), ["top-01", "right-01", "bottom-01", "left-01"])
        self.assertEqual(result.placements["review_queue"], ["left-01"])
        self.assertEqual(result.layout["calibration"]["lens_source"], "none")
        seen = []

        def reviewer(name, crop, reasons):
            self.assertEqual(load_photo(crop).shape, (175, 125, 3))
            seen.append((name, reasons))
            return "unclear"

        self.assertEqual(result.review_with(reviewer), {"left-01": "unclear"})
        self.assertEqual(seen, [("left-01", ("low_ink_contrast",))])
        self.assertEqual(result.placements, analyze(photo).placements)
        wrong_count = analyze(photo, expected_count=5).placements
        self.assertIn("card_count_mismatch", wrong_count["warnings"])
        self.assertEqual(wrong_count["cards"], result.placements["cards"])

    def test_empty_surface_and_no_external_fallback(self):
        result = analyze(scene(cards=False), expected_count=0)
        self.assertFalse(result.crops)
        self.assertFalse(result.placements["warnings"])
        self.assertEqual(result.review_with(lambda *_: self.fail("Unrequested review")), {})
        with self.assertRaisesRegex(ValueError, "No calibration tile"):
            analyze(scene(tiles=False))
        with self.assertRaisesRegex(ValueError, "resolution"):
            analyze(scene(), lens={"size":[1, 1], "matrix": [], "distortion": []})
        with self.assertRaises(ValueError):
            analyze(b"invalid")

    def test_save_fresh_directory_and_local_preview(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/"sample"
            result = analyze(scene())
            result.save(dest, report=True)
            self.assertEqual(json.loads((dest/"placements.json").read_text()), result.placements)
            self.assertEqual(len(list((dest/"cards").glob("*.png"))), 4)
            html = (dest/"index.html").read_text(encoding="utf-8")
            self.assertNotIn("__DATA__", html)
            self.assertIn("data:image/png", html)
            self.assertNotIn("https://", html)
            with self.assertRaises(FileExistsError):
                result.save(dest)

    def test_oblique_deck_without_supplying_positions(self):
        data = (FIXTURE/"table.png").read_bytes()
        result = analyze(data)
        expected = json.loads((FIXTURE/"expected.json").read_text())
        actual = result.placements
        self.assertEqual(actual["sha256"], expected["sha256"])
        self.assertEqual(actual["image_size"], expected["size"])
        sample = json.loads((FIXTURE/"placements.json").read_text())
        layout = json.loads((FIXTURE/"layout.json").read_text())
        self.assertEqual(sample["sha256"], actual["sha256"])
        self.assertEqual(sample["board_size"], layout["size"])
        self.assertEqual(layout["calibration"]["source_size"], expected["size"])
        self.assertEqual(sample["player_marker"]["id"], expected["token_id"])
        for key in ("markers", "cards"):
            self.assertEqual([p["id"] for p in actual[key]], [p["id"] for p in sample[key]])
            for observed, reference in zip(actual[key], sample[key]):
                np.testing.assert_allclose(observed["center_px"], reference["center_px"],
                                           atol=expected["tolerance_px"])
        self.assertEqual(result.layout["calibration"]["ids"], expected["tile_ids"])
        self.assertEqual(result.layout["calibration"]["lens_source"], "estimated")
        self.assertLess(result.layout["calibration"]["max_scale_disagreement"], .06)
        tokens = [m for m in actual["markers"] if m["role"] == "token"]
        self.assertEqual([m["id"] for m in tokens], [expected["token_id"]])
        # The round token was withheld from the plane and lens fit.
        p = np.asarray(tokens[0]["board_corners_px"])
        sizes = np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1) / actual["pixels_per_mm"]
        np.testing.assert_allclose(sizes, 48., atol=3.)
        self.assertEqual(len(result.crops), expected["card_count"])
        self.assertEqual(actual["review_queue"], expected["contrast_review"])
        for side, centers in expected["approximate_centers_px"].items():
            row = [c for c in actual["cards"] if c["side"] == side]
            self.assertEqual(len(row), len(centers))
            for card, target in zip(row, centers):
                self.assertLess(np.linalg.norm(np.subtract(card["center_px"], target)),
                                expected["tolerance_px"])
                self.assertEqual(result.crops[card["id"]].shape, (175, 125, 3))
                quad = np.float32(card["corners_px"])
                self.assertTrue(cv2.isContourConvex(quad))
                self.assertGreater(cv2.pointPolygonTest(quad, tuple(target), True), 0)
                self.assertGreater(cv2.contourArea(quad, oriented=True), 0)

    def test_marker_centers_and_ambiguous_player(self):
        photo = scene()
        result = analyze(photo)
        self.assertEqual([m["id"] for m in result.board_markers], [21, 22, 23, 24])
        np.testing.assert_allclose(result.player_marker["center_px"], [449.5, 299.5], atol=.6)
        np.testing.assert_allclose(result.player_marker["center_uv"], [.5, .5], atol=.002)
        img = load_photo(photo)
        img[268:332, 530:594] = img[268:332, 418:482]
        both = analyze(png(img))
        self.assertIsNone(both.player_marker)
        self.assertIn("multiple_player_markers", both.placements["warnings"])
        img[268:332, 418:594] = 106
        self.assertIsNone(analyze(png(img)).player_marker)
        self.assertEqual([m["id"] for m in markers(scene(tiles=False))["markers"]], [42])

    def test_alignment_rotation_zoom_and_missing_intrinsics(self):
        photo = scene()
        result = analyze(photo, align=(21, 22), pixels_per_mm=1, rotate=90)
        fit = result.layout["calibration"]["correction"]
        self.assertIsNone(fit["tilt_from_perpendicular_deg"])
        self.assertAlmostEqual(fit["rotation_clockwise_deg"], 90., places=2)
        self.assertAlmostEqual(fit["skew_deg"], 0., places=2)
        np.testing.assert_allclose(fit["zoom_xy"], [1., 1.], atol=.05)
        a, b = [x["board_center_px"] for x in result.board_markers[:2]]
        self.assertAlmostEqual(a[0], b[0], places=1)
        self.assertLess(a[1], b[1])
        for options in (dict(align=(21, 42)), dict(rotate=float("nan")), dict(pixels_per_mm=0)):
            with self.assertRaises(ValueError):
                analyze(photo, **options)

    def test_corrected_edges_survive_off_center_lens(self):
        lens = json.loads((FIXTURE/"lens.json").read_text())
        result = analyze((FIXTURE/"table.png").read_bytes(), lens=lens, align=(21, 24),
                         pixels_per_mm=1)
        self.assertEqual(len(result.cards), 20)
        self.assertEqual(result.layout["calibration"]["lens_source"], "supplied")
        self.assertAlmostEqual(result.layout["calibration"]["correction"]["tilt_from_perpendicular_deg"],
                               32, delta=2)
        reference = {m["id"]: m["board_center_px"] for m in result.placements["markers"]}
        self.assertAlmostEqual(reference[21][1], reference[24][1], places=1)
        decoded = markers(png(result.board))["markers"]
        self.assertEqual(set(reference), {m["id"] for m in decoded})
        for m in decoded:
            np.testing.assert_allclose(m["center_px"], reference[m["id"]], atol=2.)


if __name__ == "__main__":
    unittest.main()
