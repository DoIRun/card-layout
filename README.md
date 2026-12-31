# Card Layout

Turn a single JPEG or PNG into an overhead view, individual straightened cards and a map of where everything was. Import it from [Python](#python) or [Node.js](#nodejs), or use the [command line](#try-the-real-photo). Processing runs locally. Any camera or snapshot service can supply the bytes.

![Four green calibration tiles and one amber player token detected in a real oblique photo of twenty playing cards](examples/markers.png)

The [original example crop](examples/table.png) is a **1408 × 792** camera image with glare, tilted cards and a wide viewing angle. On this photo the default detector finds **20 cards**, five on each side, calibration tiles **21–24** and player token **42**. The faint card near the upper left is marked for review. The [test expectations](examples/expected.json) are used only by the tests.

To inspect the default output without installing anything, open the [placement map](examples/placements.json) and [calibration data](examples/layout.json). The crop paths in the map are relative to the output directory generated below. Coordinates can vary slightly across OpenCV versions. The later board debugging example uses a separate lens profile and scale.

## Try the real photo

Use Python 3.11 or newer in a virtual environment. From a terminal with Git installed, run

```sh
git clone https://github.com/DoIRun/card-layout.git
cd card-layout
python -m pip install .
card-layout analyze examples/table.png --report --output result
```

Open **`result/index.html`** locally. Select a card on the corrected board or in the list to inspect its crop. Use the arrow keys to move between cards or **Review flagged** to visit only the uncertain ones.

| Output | Contents |
| --- | --- |
| `board.png` | Rectified playing surface, framed around the detected pieces |
| `cards/*.png` | One perspective-corrected crop per card, 125 × 175 px with the default card dimensions |
| `placements.json` | Card and marker coordinates, seat estimates, review queue and warnings |
| `layout.json` | Lens model, board dimensions, scale, transformation matrices and correction measurements |
| `index.html` | Self-contained viewer with the images embedded, created by `--report` |

Use a new output directory for each run. The reports contain the photographed scene. Treat them as private when working with private photos.

## Set up your own table

The [eight-player print plate](kit/README.md#player-plaques) adds one numbered ArUco marker per seat. Each plaque is independently printable. Use `markers(photo)` to get the plaque IDs, positions and orientation in the original photo. Your application can use these as seat references.

1. [Print the four tiles and optional player token](kit/README.md) on paper or a 3D printer. Keep the **black square** on each marker 48 mm wide or pass its measured size with `--tag-mm`.
2. Lay the tiles flat, spread around the cards. Their rotation and placement are free. One tile can establish a plane, but a small area gives a weak estimate farther away. Use all four for wide-angle photos. The round player token moves freely and is excluded from calibration.
3. Separate the cards enough to see their edges. The default size is 63.5 × 88.9 mm. For a different deck, pass `--card-mm WIDTH HEIGHT` with the short edge first. Set `--expected-count 20` if you want a count warning after detection.

## Python

For an application that only needs the library and CLI, install the tagged version directly from GitHub.

```sh
python -m pip install "git+https://github.com/DoIRun/card-layout.git@v0.2.0"
```

```python
from pathlib import Path
from card_layout import analyze, markers

photo = Path("examples/table.png").read_bytes()
result = analyze(photo)

print([m["id"] for m in result.board_markers])
if result.player_marker:
    print(result.player_marker["center_px"])  # approximately [639.52, 442.73]
for card in result.cards:
    crop = result.crops[card["id"]]
    print(card["id"], card["center_mm"], crop.shape)

print(result.placements["review_queue"])
print(result.layout["calibration"]["correction"])
```

`result.board` and `result.crops` use OpenCV BGR arrays. Call `result.save("another-run", report=True)` to write the files. To just decode markers, call `markers(photo)`. This works even if the photo contains only the player token.

## Node.js

Use Node 20+ on the server. The ESM package includes TypeScript definitions and the same Python engine. Each call launches a local Python process. Install NumPy and OpenCV in the interpreter it will use. If they are already installed in your Python environment, skip the second command.

```sh
npm install "git+https://github.com/DoIRun/card-layout.git#v0.2.0"
python -m pip install "numpy>=2.1,<3" "opencv-python-headless>=4.10,<5"
```

```js
import { readFile } from 'node:fs/promises';
import { analyze } from '@doirun/card-layout';

const photo = await readFile('examples/table.png');
const result = await analyze(photo);
console.log(result.playerMarker?.center_px, result.boardMarkers.map(m => m.id));
for (const card of result.cards) {
  const png = result.crops[card.id];
  console.log(card.id, card.board_center_px, png.length);
}
```

`board` and `crops` contain PNG buffers. Use `analyze(photo, { images: false })` for the map alone. The `markers(photo)` export returns the raw detections. Set `CARD_LAYOUT_PYTHON` or the `python` option to your interpreter path if needed. See the [types](node/index.d.ts) for options and return values. The two install commands use GitHub directly for Card Layout. A GitHub login is unnecessary.

## Debug the board

### Which markers did it find?

```sh
card-layout debug markers examples/table.png --rejected --output debug/markers
```

Open `markers.png` and `markers.json`. OpenCV decodes `DICT_4X4_50` with subpixel corner refinement. Green outlines identify calibration tiles, amber identifies the player token, and gray identifies other decoded IDs. The dot marks decoded corner zero and the cross marks the intersection of the diagonals. `--rejected` also shows undecoded quadrilaterals and saves their corners. These can include details on the cards.

### How did the view change?

```sh
card-layout debug board examples/table.png --lens examples/lens.json --align 21 24 --pixels-per-mm 1 --output debug/board
```

Open **`debug/board/index.html`** to switch between marker detection, lens correction, the grid projected onto the scene, the corrected grid and the clean board. The grid spacing is 100 mm. Gold lines mark 500 mm intervals. `board.json` contains the marker measurements, grid spacing, display transform and calibration. Both debug commands focus on markers and board geometry.

![Overhead view from the example lens profile with the reference tiles aligned and a 100 mm grid](examples/board-grid.png)

| Measurement | Meaning | Example above |
| --- | --- | ---: |
| Tilt | Estimated angle between the camera axis and the surface normal | 31.86° |
| Skew | Angle between the corrected image axes at the center, minus 90° | −2.55° |
| Rotation | Clockwise turn of the image's horizontal axis at the center | +0.54° |
| Zoom X / Y | Output pixels per undistorted input pixel at the center | 0.88× / 0.96× |

These are local measurements of a perspective transform. Zoom varies across the picture. `--align 21 24` directs the line from tile 21 to tile 24 toward the right. Omit it to keep image-right at the center. Add `--rotate 90` for a further clockwise quarter turn. `--pixels-per-mm` sets output resolution.

The default tries a centered radial lens estimate when four well-spaced tiles fit poorly. `--no-lens` disables that estimate. Tilt is unknown without camera intrinsics. The [example lens profile](examples/lens.json) is an approximate model adjusted for this particular crop. For measurements on your own camera, provide its calibrated OpenCV `matrix`, `distortion` coefficients and `size` in pixels, adjusted for any cropping or resizing. Check accuracy against a separate known length on the surface.

## Reading the map

All points are `[x, y]`, with X increasing right and Y increasing down. Angles increase clockwise.

| Field | Coordinate system |
| --- | --- |
| `center_px`, `corners_px` | Original decoded photo, measured from the upper left |
| `center_uv` | Original center divided by `[width - 1, height - 1]` |
| `board_center_px`, `board_corners_px` | Corrected `board.png`, measured from its upper left |
| `center_mm` | Millimeters from the corrected board's upper left. Framing can change as pieces move |
| `table_xy_mm` | Millimeters from the center of the undistorted image projected onto the surface, independent of output framing |
| `clockwise_deg` | Heading of the first edge on the corrected board |

Card corners follow the crop's top left, top right, bottom right and bottom left. Marker corners follow the decoded pattern's orientation. To project additional points, first undistort them using `layout.lens` if present, then apply `calibration.image_to_board_px` or `calibration.image_to_mm` and divide by the homogeneous third coordinate.

The single `player_marker` is null if token 42 is missing or duplicated. All recognized tiles and tokens remain in `markers`. A duplicate token raises `multiple_player_markers`. The application assigns a player to the token's position.

## Detection and review

The engine fits a plane to the sides and diagonals of the printed squares. It traces image edges, fits lines away from rounded corners, checks physical dimensions and angles, and merges duplicate outlines. It estimates each card's facing from the card's long axis and the center of the tiles. Side labels are estimates. Cards are numbered in increasing X along the top and bottom, and increasing Y along the sides. A label such as `left-01` is a position in this photo. It can change when cards move.

Glare, occlusion and touching edges can hide cards. An expected count only checks the result. Inspect the full image if the count differs. The library does not read rank, suit or printed text.

Low contrast or an uncertain outline sets `needs_ai` and adds the crop ID to `review_queue`. No network call or AI model runs automatically. An application can pass a human or AI reviewer to `result.review_with(reviewer)`. It receives only flagged crops as `(id, png_bytes, reasons)` and returns a value per ID. In Node, iterate over `result.placements.review_queue` and use `result.crops[id]`.

## Tests and license

```sh
python -m unittest discover -s tests -v
node --test tests/node.test.mjs
```

The tests check the real photo, synthetic layouts, marker ambiguity, coordinate transforms, board diagnostics and printable assets. The [MIT license](LICENSE) covers the original software and printable designs. The cropped photograph and derived illustrations are included with permission for examples and regression tests. Third-party software, presets and artwork retain their respective licenses.
