from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np

from card_layout import markers


KIT = Path(__file__).resolve().parents[1] / "kit"


class KitTests(unittest.TestCase):
    def test_stl_generator_reproduces_meshes(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "generators" / "make_tiles.py"
            path.parent.mkdir()
            shutil.copyfile(KIT / "generators" / path.name, path)
            runpy.run_path(str(path), run_name="__main__")
            regenerated = path.parent.parent / "stl"
            names = {f.name for f in regenerated.glob("*.stl")}
            self.assertEqual(names, {f.name for f in (KIT / "stl").glob("*.stl")})
            self.assertEqual(len(names), 7)
            for name in names:
                original = (KIT / "stl" / name).read_bytes()
                rebuilt = (regenerated / name).read_bytes()
                self.assertEqual(original[:84], rebuilt[:84])
                # Allow small differences in platform math for curved edges.
                triangles = np.dtype([("xyz", "<f4", 12), ("attribute", "<u2")])
                np.testing.assert_allclose(np.frombuffer(original, triangles, offset=84)["xyz"],
                                           np.frombuffer(rebuilt, triangles, offset=84)["xyz"], atol=1e-5)

    def test_plate_preview_and_filament_change(self):
        preview = (KIT / "print" / "table-markers-5up.png").read_bytes()
        self.assertEqual([m["id"] for m in markers(preview)["markers"]], [21, 22, 23, 24, 42])
        with ZipFile(KIT / "print" / "table-markers-5up-MK4.3mf") as project:
            self.assertEqual(project.read("Metadata/thumbnail.png"), preview)
            changes = ElementTree.fromstring(project.read("Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml"))
            self.assertEqual([(c.get("gcode"), c.get("print_z")) for c in changes.findall("code")],
                             [("M600", "1.4")])
