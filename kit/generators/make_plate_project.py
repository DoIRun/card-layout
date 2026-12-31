"""Build and check the prearranged MK4 plate from the generated five-part STL."""
import argparse
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import cv2
import numpy as np
from make_tiles import OUTPUT

STL = OUTPUT / "stl/table-markers-5up.stl"
PRESETS = ["--printer-profile", "Original Prusa MK4 Input Shaper 0.4 nozzle",
           "--print-profile", "0.20mm STRUCTURAL @MK4IS 0.4",
           "--material-profile", "Generic PLA @PGIS"]
CHANGE = """<?xml version="1.0" encoding="UTF-8"?>
<custom_gcodes_per_print_z>
  <code print_z="1.4" type="0" extruder="1" color="#FFFFFF" extra="" gcode="M600"/>
  <mode value="SingleExtruder"/>
</custom_gcodes_per_print_z>
"""


def preview():
    """Render the horizontal faces of the actual STL and check the color boundary."""
    scale = 8
    heights = np.zeros((156*scale, 249*scale), np.uint8)
    for _, _, nz, *coords in struct.iter_unpack("<12fH", STL.read_bytes()[84:]):
        if nz == 1:
            xyz = np.asarray(coords[:-1]).reshape(3, 3)
            points = (xyz[:, :2]*[1, -1] + [10, 146])*scale
            cv2.fillConvexPoly(heights, np.rint(points).astype(np.int32), round(xyz[0, 2]*10))
    image = np.full((*heights.shape, 3), (66, 60, 55), np.uint8)
    spacing = scale*10
    image[::spacing] = (81, 74, 69)
    image[:, ::spacing] = (81, 74, 69)
    image[heights == 12] = (23, 21, 20)
    image[heights == 16] = (247, 248, 249)
    image[heights == 40] = (255, 255, 255)
    ring = (heights == 40).astype(np.uint8)
    edge = cv2.dilate(ring, np.ones((7, 7), np.uint8)) > ring
    image[edge & (heights == 16)] = (204, 207, 204)
    image = cv2.resize(image, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    family = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    _, ids, _ = cv2.aruco.ArucoDetector(family).detectMarkers(image)
    if ids is None or sorted(ids.flatten()) != [21, 22, 23, 24, 42]:
        raise ValueError("Could not decode all five markers in the plate preview.")
    return cv2.imencode(".png", image)[1].tobytes()


def make_project(slicer, vendor, root):
    # Load just the manufacturer presets in a disposable directory.
    (root/"vendor").mkdir()
    shutil.copyfile(vendor, root/"vendor/PrusaResearch.ini")
    (root/"PrusaSlicer.ini").write_text("[vendor:PrusaResearch]\nmodel:MK4IS = 0.4\n", encoding="ascii")
    command = [slicer, "--datadir", root]
    ini = root/"mk4.ini"
    subprocess.run([*command, *PRESETS, "--save", ini], check=True)
    source = root/"table-markers-5up.3mf"
    subprocess.run([*command, "--load", ini, "--center", "125,105", "--export-3mf",
                    "--output", source, STL], check=True)
    config = []
    for line in ini.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition(" = ")
        if key.startswith(("print_host", "physical_printer", "printhost", "post_process",
                           "host_type", "gcode_substitutions")):
            continue
        if key == "filament_colour":
            value = "#111111"
        if key == "support_material":
            value = "0"
        if sep:
            config.append("; "+key+sep+value)
        elif line.startswith("#"):
            config.append(";"+line[1:])

    target = root/"table-markers-5up-MK4.3mf"
    thumbnail = preview()
    with ZipFile(source) as model, ZipFile(target, "w", ZIP_DEFLATED) as project:
        for path in model.namelist():
            if path in {"Metadata/thumbnail.png", "Metadata/Slic3r_PE.config",
                        "Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml"}:
                continue
            project.writestr(path, model.read(path))
        project.writestr("Metadata/thumbnail.png", thumbnail)
        project.writestr("Metadata/Slic3r_PE.config", "\n".join(config)+"\n")
        project.writestr("Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml", CHANGE)

    # Reopen the finished project without supplying any external print presets.
    check = root/"verification.gcode"
    subprocess.run([*command, "--no-binary-gcode", "--export-gcode", "--output", check, target], check=True)
    code = check.read_text(encoding="utf-8")
    z, changes = None, []
    for line in code.splitlines():
        if line.startswith(";Z:"):
            z = float(line[3:])
        if line.strip() == "M600":
            changes.append(z)
    if changes != [1.4] or z != 4.0 or "; complete_objects = 0" not in code:
        raise ValueError(f"Check filament changes and print heights: {changes}, {z}.")
    for line in re.findall(r"^; (?:estimated printing time \(normal mode\)|filament used \[g\]) = .+$",
                           code, flags=re.M):
        print(line)
    print(f"Verified one change at {changes[0]} mm, final height {z} mm and five readable codes.")
    (OUTPUT/"print").mkdir(exist_ok=True)
    shutil.copyfile(target, OUTPUT/"print"/target.name)
    (OUTPUT/"print/table-markers-5up.png").write_bytes(thumbnail)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slicer", type=Path, help="PrusaSlicer command-line executable")
    parser.add_argument("vendor", type=Path, help="Official PrusaResearch.ini vendor bundle")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        make_project(args.slicer, args.vendor, Path(directory))
