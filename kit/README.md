# Printable calibration kit

Four square tiles establish the playing surface. The round token marks a player's position. The library decodes ArUco `DICT_4X4_50` IDs 21, 22, 23 and 24 for calibration and 42 for the token. Each black square measures **48 × 48 mm**, including its black border. Leave the white margin clear.

![Print preview with four square tiles and a round token](print/table-markers-5up.png)

## Paper

Print the [board markers](pdf/board-markers.pdf) and [player token](pdf/turn-token.pdf) on US Letter paper at 100% or actual size. Disable fit-to-page scaling. Measure a black square after printing and mount each cutout on a flat backing. If the square measures a different size, set `--tag-mm` to that measurement in millimeters.

## 3D printing

Use the [PrusaSlicer project for the MK4](print/table-markers-5up-MK4.3mf) for the complete plate. It uses the MK4 Input Shaper profile with a 0.4 mm nozzle, Generic PLA and 0.20 mm layers. Check the machine profile and sliced preview for your printer. The [combined STL](stl/table-markers-5up.stl) works with other slicers. An STL contains geometry only, so add the color change yourself.

Print flat, face up, black first, by layer. Use 0.20 mm for **every layer including the first** for these layer numbers.

| File | Shape | First white layer |
| --- | --- | --- |
| [Five pieces](stl/table-markers-5up.stl) | Four 64 mm tiles and an 85 mm rimmed token | 7 at Z = 1.4 mm |
| [Four tiles](stl/board-markers-4up.stl) or individual [21](stl/marker-21.stl), [22](stl/marker-22.stl), [23](stl/marker-23.stl), [24](stl/marker-24.stl) | Flat squares, 1.6 mm thick | 7 at Z = 1.4 mm |
| [Separate token](stl/turn-token-42.stl) | Solid 85 mm disc, 4 mm thick | 19 at Z = 3.8 mm |

The five-piece plate shares a single color change after the 1.2 mm black base. Only the white grip rim continues above 1.6 mm. The separate token has a thicker black base and should be printed on its own. Keep a matte finish and avoid reflections on the codes.

## Modify or rebuild

Run these from the repository root. Each script writes into `kit/` and replaces the corresponding generated files.

```sh
python kit/generators/make_tiles.py
python -m pip install ".[print]"
python kit/generators/make_sheet.py
python kit/generators/make_turn_sheet.py
```

[make_tiles.py](generators/make_tiles.py) contains the bit patterns, dimensions, plate arrangement, and mesh construction. It only uses the Python standard library. Both paper generators import its cell patterns. If you change a code or dimension, update the corresponding detector settings and check the paper and slicer output.

To regenerate the 3MF and PNG preview, install PrusaSlicer and supply the CLI executable and its stock `PrusaResearch.ini` vendor bundle. The bundle must include the profiles listed in [make_plate_project.py](generators/make_plate_project.py).

```sh
python kit/generators/make_plate_project.py "/path/to/prusa-slicer" "/path/to/PrusaResearch.ini"
```

The generator uses a temporary profile directory, checks that the mesh preview decodes as all five IDs, and slices the saved project again to verify a single `M600` at Z = 1.4 mm and a final height of 4 mm. The verification G-code stays in the temporary directory.

After printing, spread the pieces on the surface, take a photo and run `card-layout debug markers photo.jpg --output debug/print-check`. All five IDs should appear in `markers.json`. See the [board diagnostics](../README.md#debug-the-board) for alignment and scaling.

The original designs and generators use the [MIT license](../LICENSE).
