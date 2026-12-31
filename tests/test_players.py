"""Check the published player plate independently of its generator and thumbnail."""
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import cv2
import numpy as np

from card_layout import markers
from card_layout.imaging import png


KIT = Path(__file__).resolve().parents[1] / "kit"
PLATE = "player-markers-8up"
TRIANGLE = np.dtype([("normal", "<f4", 3), ("points", "<f4", (3, 3)), ("attribute", "<u2")])


def read_stl(name):
    return np.frombuffer((KIT / "stl/players" / name).read_bytes(), TRIANGLE, offset=84)["points"]


class PlayerPlateTests(unittest.TestCase):
    def test_independent_meshes_and_labels(self):
        with ZipFile(KIT / "print" / (PLATE + "-MK4.3mf")) as project:
            model = ET.fromstring(project.read("3D/3dmodel.model"))
            config = ET.fromstring(project.read("Metadata/Slic3r_PE_model.config"))
            settings = project.read("Metadata/Slic3r_PE.config").decode()
            self.assertIn("; complete_objects = 0\n", settings)
            self.assertIn("; layer_height = 0.2\n", settings)
            self.assertIn("; first_layer_height = 0.2\n", settings)
            changes = ET.fromstring(project.read("Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml"))
            self.assertEqual([(c.get("gcode"), c.get("print_z")) for c in changes.findall("code")],
                             [("M600", "1.4")])
            self.assertEqual(project.read("Metadata/thumbnail.png"), (KIT / "print" / (PLATE + ".png")).read_bytes())

        ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
        objects = {o.get("id"): o for o in model.findall("m:resources/m:object", ns)}
        items = model.findall("m:build/m:item", ns)
        self.assertEqual(len(objects), 8)
        self.assertEqual(len(items), 8)
        assembled = []
        for number, item in enumerate(items, 1):
            key = item.get("objectid")
            self.assertEqual(item.get("printable"), "1")
            obj = objects[key]
            name = f"PLAYER {number}"
            self.assertEqual(obj.get("name"), name)
            metadata = config.find(f"object[@id='{key}']/metadata[@key='name']")
            self.assertEqual(metadata.get("value"), name)
            vertices = np.array([[float(v.get(k)) for k in "xyz"]
                                 for v in obj.findall("m:mesh/m:vertices/m:vertex", ns)])
            triangles = np.array([[int(t.get(k)) for k in ("v1", "v2", "v3")]
                                  for t in obj.findall("m:mesh/m:triangles/m:triangle", ns)])
            faces = vertices[triangles]
            np.testing.assert_allclose(vertices.min(axis=0), 0)
            np.testing.assert_allclose(vertices.max(axis=0), [101.6, 38.1, 1.6])
            np.testing.assert_allclose(np.unique(vertices[:, 2]), [0, 1.2, 1.6])
            np.testing.assert_allclose(faces, read_stl(f"player-{number:02}.stl"), atol=.0001)
            transform = np.fromstring(item.get("transform"), sep=" ").reshape(4, 3)
            np.testing.assert_allclose(transform[:3], np.eye(3))
            np.testing.assert_allclose(transform[3], [19.4 + 109.6*((number-1)%2),
                                                      155.1 - 46.1*((number-1)//2), 0])
            assembled.append(faces + transform[3])

            # Decode the raised cells as seen from above, including orientation.
            # Include 10 mm of table on all sides, as in a wide camera frame.
            image = np.full((581, 1216, 3), 20, np.uint8)
            for tri in faces[(faces[:, :, 2] == 1.6).all(axis=1)]:
                points = np.rint(tri[:, :2]*[10, -10] + [100, 481]).astype(np.int32)
                cv2.fillConvexPoly(image, points, (255, 255, 255))
            decoded = markers(png(image))["markers"]
            self.assertEqual([m["id"] for m in decoded], [number])
            self.assertAlmostEqual(decoded[0]["source_clockwise_deg"], 0, delta=1)
        np.testing.assert_allclose(np.concatenate(assembled), read_stl(PLATE + ".stl"), atol=.0001)

    @unittest.skipUnless(find_spec("shapely"), "Install the print extra to regenerate the player plates")
    def test_generator_paginates_and_skips_reserved_ids(self):
        with TemporaryDirectory() as directory:
            subprocess.run([sys.executable, str(KIT / "generators/make_players.py"),
                            "--output", directory, "--start", "19", "--count", "9"],
                           stdout=subprocess.PIPE, check=True)
            pages = sorted((Path(directory) / "print").glob("*.png"))
            found = [[m["id"] for m in markers(p.read_bytes())["markers"]] for p in pages]
            self.assertEqual(found, [[19, 20, 25, 26, 27, 28, 29, 30], [31]])
