"""Generate the printable kit. The STL generator needs only Python's standard library."""
from collections import Counter
from pathlib import Path
import math
import struct

# White data cells in OpenCV's DICT_4X4_50. The outer 6x6 square includes the black border.
# These patterns have no diagonal-only contacts at the color boundary.
BITS = {
    21: ("1011", "0000", "0010", "1011"),
    22: ("1100", "1100", "1101", "0101"),
    23: ("1101", "1101", "1000", "0010"),
    24: ("1111", "1110", "0100", "0111"),
    42: ("0011", "0010", "1000", "1100"),
}
PLATE = [(21, 0, 72), (22, 72, 72), (24, 0, 0), (23, 72, 0)]
BASE, RAISED, CELL = 1.2, 1.6, 8
RADIUS, RIM_WIDTH, RIM_HEIGHT = 42.5, 3.0, 4.0
OUTPUT = Path(__file__).resolve().parents[1]


def white(tag, x, row):
    if x in (0, 7) or row in (0, 7):
        return True  # white quiet zone
    if x in (1, 6) or row in (1, 6):
        return False  # black finder border
    return BITS[tag][row-2][x-2] == "1"


def tile(tag, ox, oy, *, token=False, grip=False):
    """Emit only the outside boundary of a continuous stepped height field."""
    faces = []
    base, raised = (3.6, 4.0) if token and not grip else (BASE, RAISED)
    radius = RADIUS - RIM_WIDTH if grip else RADIUS

    def quad(a, b, c, d):
        faces.extend([(a, b, c), (a, c, d)])

    def height(i, j):
        if not (0 <= i < 8 and 0 <= j < 8):
            return 0
        return raised if white(tag, i, 7-j) else base

    def corner(i, j):
        if token and (i in (0, 8) or j in (0, 8)):
            # Round just the white perimeter. Keep the encoded 48 mm square exact.
            scale = radius / math.hypot(i-4, j-4)
            return (ox+RADIUS+(i-4)*scale, oy+RADIUS+(j-4)*scale)
        offset = RADIUS-4*CELL if token else 0
        return ox+offset+i*CELL, oy+offset+j*CELL

    def outside(point):
        x, y = point[0]-ox-RADIUS, point[1]-oy-RADIUS
        return (ox+RADIUS+x*RADIUS/radius, oy+RADIUS+y*RADIUS/radius)

    def round_edge(a, b):
        # Six segments per outer grid edge keep the rim within 0.01 mm of a circle.
        arc = [a]
        for i in range(1, 6):
            x = a[0] + (b[0]-a[0])*i/6 - ox - RADIUS
            y = a[1] + (b[1]-a[1])*i/6 - oy - RADIUS
            k = radius / math.hypot(x, y)
            arc.append((ox+RADIUS+x*k, oy+RADIUS+y*k))
        arc.append(b)
        for p, q in zip(arc, arc[1:]):
            if grip:
                # The white rim is the only part taller than the four flat tiles.
                u, v = outside(p), outside(q)
                quad((*p, 0), (*q, 0), (*v, 0), (*u, 0))
                quad((*u, 0), (*v, 0), (*v, RIM_HEIGHT), (*u, RIM_HEIGHT))
                quad((*p, RIM_HEIGHT), (*u, RIM_HEIGHT), (*v, RIM_HEIGHT), (*q, RIM_HEIGHT))
                quad((*q, raised), (*p, raised), (*p, RIM_HEIGHT), (*q, RIM_HEIGHT))
            else:
                quad((*p, 0), (*q, 0), (*q, raised), (*p, raised))
            if p != a:
                faces.append([(*a, raised), (*p, raised), (*q, raised)])
                faces.append([(*a, 0), (*q, 0), (*p, 0)])

    for i in range(8):
        for j in range(8):
            z = height(i, j)
            xy = [corner(i, j), corner(i+1, j), corner(i+1, j+1), corner(i, j+1)]
            quad(*[(a, b, z) for a, b in xy])
            quad(*[(a, b, 0) for a, b in xy[::-1]])
            for side, (dx, dy) in enumerate([(0, -1), (1, 0), (0, 1), (-1, 0)]):
                low = height(i+dx, j+dy)
                if low < z:
                    a, b = xy[side], xy[(side+1) % 4]
                    if token and not low:
                        round_edge(a, b)
                    else:
                        quad((*a, low), (*b, low), (*b, z), (*a, z))
    return faces


def normal(a, b, c):
    u, v = [[p-q for p, q in zip(t, a)] for t in (b, c)]
    n = [u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3)]
    length = math.hypot(*n)
    return [s/length for s in n]


def stl(path, triangles, *, token=False):
    edges = Counter((a, b) for t in triangles for a, b in zip(t, t[1:]+t[:1]))
    assert all(count == 1 and edges[(b, a)] == 1 for (a, b), count in edges.items())
    header = b"Board capture | mm | black 0-1.2, white 1.2-1.6 | print by layer"
    if token:
        header = b"Turn token 42 | mm | black 0-3.6, white 3.6-4.0 | print separately"
    with path.open("wb") as f:
        f.write(struct.pack("<80sI", header, len(triangles)))
        for a, b, c in triangles:
            f.write(struct.pack("<12fH", *normal(a, b, c), *a, *b, *c, 0))


if __name__ == "__main__":
    out = OUTPUT / "stl"
    out.mkdir(parents=True, exist_ok=True)
    all_tiles = []
    for tag, x, y in PLATE:
        stl(out / f"marker-{tag}.stl", tile(tag, 0, 0))
        all_tiles.extend(tile(tag, x, y))
    stl(out / "board-markers-4up.stl", all_tiles)
    stl(out / "turn-token-42.stl", tile(42, 0, 0, token=True), token=True)
    # Same 8 mm clearance between pieces as the four-up plate.
    grip_token = tile(42, 144, 25.5, token=True, grip=True)
    stl(out / "table-markers-5up.stl", all_tiles + grip_token)
