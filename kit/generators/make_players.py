"""Generate eight individually selectable player plaques per MK4 plate."""
import argparse
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import cv2
import numpy as np
import shapely as geo
from shapely.affinity import scale, translate

from make_tiles import BASE, RAISED, OUTPUT, stl
from player_art import label


WIDTH, HEIGHT, GAP = 101.6, 38.1, 8.
CELL, RADIUS = HEIGHT / 8, 3.2
BED = (250, 210)
FAMILY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
# Use the printed number as the ID for 1–20. Skip the calibration and turn IDs.
IDS = [n for n in range(1, 50) if n not in (21, 22, 23, 24, 42)] + [0]
TEMPLATE = OUTPUT / "print/table-markers-5up-MK4.3mf"


def code_panel(panel, marker_id):
    """Cut the black marker into a white panel, keeping one white cell around it."""
    cells = cv2.aruco.generateImageMarker(FAMILY, marker_id, 6) > 0
    white = geo.union_all([geo.box(x+1, y+1, x+2, y+2) for y, x in zip(*np.where(cells))])
    # A mathematical point between two diagonally touching white cells would be a
    # non-manifold edge in 3D. Clear only those intersections with a tiny chamfer.
    for y in range(1, 6):
        for x in range(1, 6):
            a, b, c, d = cells[y-1:y+1, x-1:x+1].ravel()
            if a == d and b == c and a != b:
                white -= geo.Point(x+1, y+1).buffer(.35 / CELL, quad_segs=1)
    symbol = geo.box(1, 1, 7, 7) - white
    return panel - scale(symbol, CELL, CELL, origin=(0, 0))


def plaque(number):
    """Return the outward oriented triangles of a single closed, stepped solid."""
    body = geo.box(RADIUS, RADIUS, WIDTH-RADIUS, HEIGHT-RADIUS).buffer(RADIUS, quad_segs=10)
    panel = body & geo.box(0, 0, HEIGHT, HEIGHT)
    right = body - panel
    text = translate(label(number, WIDTH-HEIGHT, HEIGHT), HEIGHT)
    detail = code_panel(panel, IDS[number-1]) | text
    # The artwork is drawn from the top-left. Mesh axes point right and up.
    def xy(shape):
        return geo.orient_polygons(geo.set_precision(
            scale(shape, 1, -1, origin=(0, HEIGHT/2)), .0001))

    # Keep the split on the top and bottom edges where the white panel ends.
    outline = xy(panel | right)
    top = xy(detail)
    black = geo.orient_polygons(outline - top)
    faces = []

    def surface(shape, z, reverse=False):
        tris = geo.orient_polygons(geo.constrained_delaunay_triangles(shape))
        for triangle in tris.geoms:
            points = [(*p, z) for p in list(triangle.exterior.coords)[:-1]]
            faces.append(points[::-1] if reverse else points)

    def walls(shape, low, high):
        for part in geo.get_parts(shape):
            for ring in [part.exterior, *part.interiors]:
                for a, b in zip(ring.coords, list(ring.coords)[1:]):
                    faces.extend([[(*a, low), (*b, low), (*b, high)],
                                  [(*a, low), (*b, high), (*a, high)]])

    surface(outline, 0, reverse=True)
    walls(outline, 0, BASE)
    surface(black, BASE)
    walls(top, BASE, RAISED)
    surface(top, RAISED)
    edges = Counter((a, b) for face in faces for a, b in zip(face, face[1:]+face[:1]))
    if any(count != 1 or edges[b, a] != 1 for (a, b), count in edges.items()):
        raise ValueError(f"Open or non-manifold edge on player {number}")
    return faces


def position(index, count):
    """Place up to two columns in reading order, centered on the bed."""
    rows, columns = (count + 1)//2, min(count, 2)
    x = (BED[0] - WIDTH)/2 + (index%2 - (columns-1)/2)*(WIDTH+GAP)
    y = (BED[1] - HEIGHT)/2 + ((rows-1)/2 - index//2)*(HEIGHT+GAP)
    return round(x, 3), round(y, 3)


def preview(triangles, players):
    """Render the two exposed levels of the bed and check each code in its slot."""
    factor = 10
    heights = np.zeros((BED[1]*factor, BED[0]*factor), np.uint8)
    for face in triangles:
        z = face[0][2]
        if z > 0 and all(v[2] == z for v in face):
            xy = np.array([(x, BED[1]-y) for x, y, _ in face])
            cv2.fillConvexPoly(heights, np.rint(xy*factor).astype(np.int32), round(z*10))
    pixels = np.full((*heights.shape, 3), (64, 57, 53), np.uint8)
    pixels[::10*factor] = pixels[:, ::10*factor] = (85, 78, 71)
    pixels[heights == round(BASE*10)] = (27, 23, 21)
    pixels[heights == round(RAISED*10)] = (247, 249, 249)
    pixels = cv2.resize(pixels, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    quads, ids, _ = cv2.aruco.ArucoDetector(FAMILY).detectMarkers(pixels)
    if ids is None or len(ids) != len(players):
        raise ValueError("Expected one readable marker per plaque.")
    found = {i: q.reshape(4, 2) for i, q in zip(ids.ravel(), quads)}
    for j, number in enumerate(players):
        x, y = position(j, len(players))
        expected = np.array([x+CELL, BED[1]-y-HEIGHT+CELL]) * factor/2
        code = found.get(IDS[number-1])
        if code is None or np.linalg.norm(code[0] - expected) > 2:
            raise ValueError(f"Check ID or rotation of player {number}")
    return cv2.imencode(".png", pixels)[1].tobytes()


def project(path, objects, thumbnail):
    """Reuse the published kit profile and change height. Build each plaque separately."""
    model = ET.Element("model", {
        "unit": "millimeter", "xml:lang": "en-US",
        "xmlns": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
        "xmlns:slic3rpe": "http://schemas.slic3r.org/3mf/2017/06",
    })
    for name, value in [("slic3rpe:Version3mf", "1"), ("Title", "Card Layout player markers"),
                        ("Designer", "DoIRun"), ("LicenseTerms", "MIT")]:
        ET.SubElement(model, "metadata", name=name).text = value
    resources = ET.SubElement(model, "resources")
    build = ET.SubElement(model, "build")
    config = ET.Element("config")
    for j, (number, faces) in enumerate(objects.items()):
        key, name = str(j+1), f"PLAYER {number}"
        obj = ET.SubElement(resources, "object", id=key, type="model", name=name)
        mesh = ET.SubElement(obj, "mesh")
        points = ET.SubElement(mesh, "vertices")
        indices = {}
        triangles = ET.SubElement(mesh, "triangles")
        for face in faces:
            for point in face:
                if point not in indices:
                    indices[point] = str(len(indices))
                    x, y, z = point
                    ET.SubElement(points, "vertex", x=f"{x:.4f}", y=f"{y:.4f}", z=f"{z:.2f}")
            a, b, c = [indices[p] for p in face]
            ET.SubElement(triangles, "triangle", v1=a, v2=b, v3=c)
        x, y = position(j, len(objects))
        ET.SubElement(build, "item", objectid=key, printable="1",
                      transform=f"1 0 0 0 1 0 0 0 1 {x} {y} 0")
        record = ET.SubElement(config, "object", id=key, instances_count="1")
        ET.SubElement(record, "metadata", type="object", key="name", value=name)
        volume = ET.SubElement(record, "volume", firstid="0", lastid=str(len(faces)-1))
        offsets = (WIDTH/2, HEIGHT/2, RAISED/2)
        attrs = dict(name=name, volume_type="ModelPart", source_file=f"player-{number:02}.stl",
                     source_object_id="0", source_volume_id="0",
                     matrix=f"1 0 0 {offsets[0]} 0 1 0 {offsets[1]} 0 0 1 {offsets[2]} 0 0 0 1")
        for axis, value in zip("xyz", offsets):
            attrs["source_offset_"+axis] = str(value)
        for attr, value in attrs.items():
            ET.SubElement(volume, "metadata", type="volume", key=attr, value=value)
        ET.SubElement(volume, "mesh", edges_fixed="0", degenerate_facets="0", facets_removed="0",
                      facets_reversed="0", backwards_edges="0")

    def xml(element):
        return ET.tostring(element, encoding="utf-8", xml_declaration=True)

    with ZipFile(TEMPLATE) as template, ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for item in ("[Content_Types].xml", "_rels/.rels", "Metadata/Slic3r_PE.config",
                     "Metadata/Prusa_Slicer_custom_gcode_per_print_z.xml"):
            archive.writestr(item, template.read(item))
        archive.writestr("3D/3dmodel.model", xml(model))
        archive.writestr("Metadata/Slic3r_PE_model.config", xml(config))
        archive.writestr("Metadata/thumbnail.png", thumbnail)


def generate(root, start=1, count=8):
    if start < 1 or count < 1 or start+count-1 > len(IDS):
        raise ValueError(f"Choose player numbers between 1 and {len(IDS)}.")
    meshes = root / "stl/players"
    plates = root / "print"
    for directory in (meshes, plates):
        directory.mkdir(parents=True, exist_ok=True)
    for first in range(start, start+count, 8):
        players = range(first, min(first+8, start+count))
        objects = {n: plaque(n) for n in players}
        name = "8up" if players == range(1, 9) else f"{first:02}-{players[-1]:02}"
        stem = "player-markers-" + name
        bed = []
        for j, (number, faces) in enumerate(objects.items()):
            stl(meshes / f"player-{number:02}.stl", faces)
            dx, dy = position(j, len(players))
            bed.extend([[(x+dx, y+dy, z) for x, y, z in face] for face in faces])
        thumbnail = preview(bed, players)
        (plates / f"{stem}.png").write_bytes(thumbnail)
        stl(meshes / f"{stem}.stl", bed)
        target = plates / f"{stem}-MK4.3mf"
        project(target, objects, thumbnail)
        print(target)
        print("Player to ArUco ID:", {n: IDS[n-1] for n in players})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=1, help="First player number")
    parser.add_argument("--count", type=int, default=8, help="Number of players, up to eight per plate")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Root for print/ and stl/players/")
    args = parser.parse_args()
    generate(args.output, args.start, args.count)
