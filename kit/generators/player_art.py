"""Original outlines for the player labels. Coordinates run down from cap height."""
from shapely import Point, Polygon, box, union_all
from shapely.affinity import rotate, scale, translate


def outline(start, *commands):
    """Join straight segments (end) and cubic curves (two control points, end)."""
    points = [start]
    for segment in commands:
        if len(segment) == 2:
            points.append(segment)
            continue
        a, b = points[-1]
        c, d, e, f, g, h = segment
        for i in range(1, 9):
            t = i / 8
            u = 1 - t
            points.append((a*u**3 + 3*c*u*u*t + 3*e*u*t*t + g*t**3,
                           b*u**3 + 3*d*u*u*t + 3*f*u*t*t + h*t**3))
    return Polygon(points)


def word():
    # Cap height 10. Leave at least one full stroke between the word and number.
    p = outline((0, 10), (0, 0), (3.85, 0), (8.75, 0, 8.75, 6.68, 3.85, 6.68),
                (2.13, 6.68), (2.13, 10))
    p -= outline((2.13, 1.88), (3.63, 1.88), (5.95, 1.88, 5.95, 4.8, 3.63, 4.8),
                 (2.13, 4.8))
    l = outline((0, 0), (2.13, 0), (2.13, 8.04), (6.28, 8.04), (6.28, 10), (0, 10))
    a = outline((0, 10), (3.57, 0), (6.1, 0), (9.67, 10), (7.37, 10),
                (6.65, 7.8), (3.02, 7.8), (2.3, 10))
    a -= outline((3.61, 5.94), (4.835, 2.17), (6.06, 5.94))
    y = outline((0, 0), (2.46, 0), (4.6, 4.16), (6.74, 0), (9.2, 0), (5.67, 6.24),
                (5.67, 10), (3.53, 10), (3.53, 6.24))
    e = outline((0, 0), (6.74, 0), (6.74, 1.87), (2.13, 1.87), (2.13, 4.05),
                (6.17, 4.05), (6.17, 5.88), (2.13, 5.88), (2.13, 8.13), (6.86, 8.13),
                (6.86, 10), (0, 10))
    r = p | outline((3.05, 6), (5.39, 6), (7.8, 10), (5.31, 10))
    return union_all([translate(letter, x) for letter, x in
                      zip((p, l, a, y, e, r), (0, 8.78, 15.85, 24.45, 34.67, 43.07))])


def oval(x, y, width, height):
    return scale(Point(x, y).buffer(1, quad_segs=12), width/2, height/2)


def digit(n):
    if n == "0":
        return (box(3.2, 3.2, 3.8, 6.8).buffer(3.2)
                - box(3.2, 3.2, 3.8, 6.8).buffer(1.19))
    if n == "1":
        return outline((0, 2.24), (3, 0), (4.76, 0), (4.76, 8.19), (6.75, 8.19),
                       (6.75, 10), (.47, 10), (.47, 8.19), (2.62, 8.19), (2.62, 2.69),
                       (1.04, 3.85))
    if n == "2":
        return outline((.11, 2.37), (.97, -.46, 5.17, -.83, 6.55, 1.42),
                       (7.81, 3.47, 6.11, 5.21, 4.8, 6.43), (2.99, 8.1), (7.02, 8.1),
                       (7.02, 10), (0, 10), (0, 8.26), (3.52, 4.98),
                       (4.5, 4.08, 5.37, 3.05, 4.48, 2.23), (3.76, 1.56, 2.35, 1.84, 1.96, 3.13))
    if n == "3":
        return outline((.36, 0), (6.66, 0), (6.66, 1.68), (4.44, 4.01),
                       (8.5, 4.65, 7.55, 10, 3.51, 10), (1.83, 10, .62, 9.32, 0, 8.01),
                       (1.78, 7.04), (2.44, 8.59, 4.95, 8.45, 4.95, 6.88),
                       (4.95, 5.81, 3.94, 5.37, 2.37, 5.67), (1.63, 4.49),
                       (4.07, 1.82), (.36, 1.82))
    if n == "4":
        return outline((0, 6.38), (4.05, 0), (6.39, 0), (6.39, 6.1), (7.6, 6.1),
                       (7.6, 7.92), (6.39, 7.92), (6.39, 10), (4.35, 10),
                       (4.35, 7.92), (0, 7.92)) - outline((2.14, 6.1), (4.35, 2.54), (4.35, 6.1))
    if n == "5":
        return outline((.88, 0), (6.59, 0), (6.59, 1.87), (2.59, 1.87), (2.4, 3.65),
                       (4.88, 2.81, 7.05, 4.09, 7.05, 6.58), (7.05, 10.5, 1.8, 11.28, 0, 8.13),
                       (1.72, 7.15), (2.66, 8.72, 4.98, 8.38, 4.98, 6.63),
                       (4.98, 5.03, 3.14, 4.65, 2.04, 5.69), (.42, 5.1))
    if n in "69":
        six = (oval(3.5, 6.66, 7, 6.68) - oval(3.5, 6.66, 2.97, 2.96))
        six |= outline((0, 6.66), (0, 4.94, .7, 3.89, 1.42, 2.86), (3.46, 0),
                       (5.98, 0), (3.21, 3.82), (1.26, 6.66))
        six -= oval(3.5, 6.66, 2.97, 2.96)
        return six if n == "6" else rotate(six, 180)
    if n == "7":
        return outline((0, 0), (7.09, 0), (7.09, 1.65), (3.12, 10),
                       (.73, 10), (4.68, 1.94), (0, 1.94))
    if n == "8":
        return ((oval(3.5, 2.8, 6.46, 5.6) | oval(3.5, 7.04, 7, 5.92))
                - oval(3.5, 2.91, 2.47, 2.29) - oval(3.5, 6.98, 2.91, 2.51))
    raise ValueError("Expected a decimal digit.")


def label(number, width, height):
    """Center a large seat number to the right of a smaller uppercase word."""
    letters = scale(word(), .736, .736, origin=(0, 0))
    figures = union_all([translate(digit(n), 8.44 * i) for i, n in enumerate(str(number))])
    x0, y0, x1, y1 = figures.bounds
    factor = min(1.84, 14.85 / (x1 - x0))
    figures = scale(figures, factor, factor, origin=(0, 0))
    return (translate(letters, 3.9, height/2 - 3.68)
            | translate(figures, width - 11.33 - (x0+x1)*factor/2, (height - (y0+y1)*factor)/2))
