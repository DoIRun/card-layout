# Printable calibration kit

Four square tiles establish the playing surface. The round token can move between players. The library decodes ArUco `DICT_4X4_50` IDs 21, 22, 23 and 24 for calibration and 42 for the token. Each of these five pieces has a **48 × 48 mm** code, including the black border. Leave the white margin clear. The optional [player plaques](#player-plaques) use smaller codes.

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

## Player plaques

[Open the eight-player MK4 project](print/player-markers-8up-MK4.3mf) · [Combined STL](stl/players/player-markers-8up.stl) · [Individual STLs](stl/players/)

![Eight separate plaques with an ArUco code at the left and white PLAYER lettering and a large seat number at the right](print/player-markers-8up.png)

Each plaque measures **4 × 1½ in** (101.6 × 38.1 × 1.6 mm). The project has eight independent objects in two columns with 8 mm gaps. Open the 3MF as a project to keep the placement, MK4 Input Shaper 0.4 mm profile, PLA settings and color change.

1. To try one, turn off printing for `PLAYER 2` through `PLAYER 8` in the object list. Confirm that only `PLAYER 1` appears in the sliced preview.
2. Start with **black**. Use 0.20 mm layers, including the first, and print by layer. Swap to **white** when prompted at the start of layer 7 (Z = 1.4 mm). The white code details and lettering finish on layer 8. If you import STLs, add this change manually.
3. Place each plaque at the upper left of its player's space as seen from that seat, with the lettering facing the player. Keep the entire white margin and some surrounding surface visible to the camera.

The eight IDs match the player numbers. The black-bordered square is 28.575 mm across, surrounded by one white cell. Keep the board calibration setting at 48 mm for the original tiles. The plaques are separate references and never enter the plane fit.

To test a print, run `card-layout debug markers photo.jpg --output debug/players` and check the IDs in `markers.json`. The current detector reports these IDs with role `ignored` because they do not contribute to calibration or token tracking. The raw `markers(photo)` API returns their centers, corners and directions. The application decides which cards and turns belong to each seat.

## Modify or rebuild

Run these from the repository root. Each script writes into `kit/` and replaces the corresponding generated files.

```sh
python kit/generators/make_tiles.py
python -m pip install ".[print]"
python kit/generators/make_sheet.py
python kit/generators/make_turn_sheet.py
python kit/generators/make_players.py
```

[make_tiles.py](generators/make_tiles.py) contains the bit patterns, dimensions, plate arrangement, and mesh construction. It only uses the Python standard library. Both paper generators import its cell patterns. If you change a code or dimension, update the corresponding detector settings and check the paper and slicer output.

[make_players.py](generators/make_players.py) uses Shapely and the [editable letter and number outlines](generators/player_art.py). It reuses the included five-piece 3MF's print profile and color change. The generator checks the marker and orientation on each plaque in the preview. No system fonts are needed.

For example, generate players 9 through 20 on two more plates with

```sh
python kit/generators/make_players.py --start 9 --count 12 --output dist/players
```

Player numbers run from 1 to 45. The generator uses IDs 1–20, then 25–41, 43–49 and finally 0. It prints the mapping for each plate, leaving 21–24 and 42 free.

To regenerate the 3MF and PNG preview, install PrusaSlicer and supply the CLI executable and its stock `PrusaResearch.ini` vendor bundle. The bundle must include the profiles listed in [make_plate_project.py](generators/make_plate_project.py).

```sh
python kit/generators/make_plate_project.py "/path/to/prusa-slicer" "/path/to/PrusaResearch.ini"
```

The generator uses a temporary profile directory, checks that the mesh preview decodes as all five IDs, and slices the saved project again to verify a single `M600` at Z = 1.4 mm and a final height of 4 mm. The verification G-code stays in the temporary directory.

After printing, spread the pieces on the surface, take a photo and run `card-layout debug markers photo.jpg --output debug/print-check`. All five IDs should appear in `markers.json`. See the [board diagnostics](../README.md#debug-the-board) for alignment and scaling.

The original designs and generators use the [MIT license](../LICENSE).
