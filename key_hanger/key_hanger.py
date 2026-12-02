"""Wall key hanger with a shelf above the hooks, mm. Parametric CadQuery model.

Usage: python key_hanger.py [--width 170] [--hooks 5] [-o NAME] ...
       python key_hanger.py --help   lists every parameter.

Printed on its back: the back plate lies on the bed and everything else rises
from it. The shelf floor and the hook stems are then upright walls, the shelf's
lip stands at 60 degrees to the bed and the hook tips at 45, so nothing needs
supports. The defaults fit a Prusa MINI (180 x 180 x 180 mm).
Organic skeleton: the plate and the shelf floor are pierced by rounded
Voronoi cells, small near the edges and large in open areas, mirrored about the
middle. Hooks and screws sit on solid nodes the cells flow around. The floor's
cells end in a point at the lip angle towards the lip, as that end is a roof
as printed. The shelf's ends sweep up the plate in a curve.
Axes in the model: X along the wall, Y out of the wall, Z up. The back of the
plate is at Y=0, its bottom edge at Z=0. The exported STL and STEP are turned
onto the back, ready to print: the model's Y is up.
"""

import argparse
import itertools
import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field, fields
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.Standard import Standard_Failure
from OCP.StdFail import StdFail_NotDone
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape

OCC_FAILURES = (StdFail_NotDone, Standard_Failure)

BED = 180.0  # Prusa MINI build volume, each way


def p(default, doc):
    return field(default=default, metadata={"help": doc})


@dataclass(frozen=True)
class Hanger:
    width: float = p(170.0, "width along the wall; the print bed is 180")
    plate: float = p(3.0, "back plate thickness")
    hooks: int = p(5, "number of hooks, spread evenly across the width")
    hook_width: float = p(8.0, "hook width along the wall")
    hook_thick: float = p(6.0, "thickness of the hook's stem and tip")
    hook_reach: float = p(14.0, "length of the hook's flat floor, from the plate")
    hook_rise: float = p(8.0, "how far the tip rises above the hook's floor")
    hook_angle: float = p(
        45.0,
        "angle between the tip and the plate, so to the bed as printed;"
        " the tip rises at 90 minus this above the stem",
    )
    hook_base: float = p(6.0, "plate left below the hooks")
    gap: float = p(20.0, "from the hook tips up to the shelf's underside")
    depth: float = p(45.0, "shelf floor depth, from the plate to the lip, inside")
    shelf: float = p(2.5, "shelf floor thickness")
    lip: float = p(10.0, "lip height above the shelf floor, inside")
    lip_angle: float = p(
        60.0,
        "angle between the lip and the plate, so to the bed as printed;"
        " the lip rises at 90 minus this above the floor",
    )
    wall: float = p(2.5, "thickness of the lip and the shelf's ends")
    back: float = p(30.0, "back plate above the shelf floor")
    screw: float = p(
        4.4, "screw hole diameter, on the outermost hooks' posts; 0: no holes"
    )
    head: float = p(8.4, "countersink diameter at the front face")
    screw_drop: float = p(7.0, "screw hole centres below the top edge")
    frame: float = p(4.0, "plate kept along its outline; 0: a solid plate")
    rim: float = p(
        2.0,
        "plate kept around the hooks and the screw heads, and beside the shelf's roots",
    )
    web: float = p(3.0, "narrowest web between the holes")
    cell: float = p(12.0, "largest hole spacing in the plate; 0: no holes")
    floor_cell: float = p(10.0, "largest hole spacing in the shelf floor; 0: no holes")
    floor_hole: float = p(
        12.0,
        "largest circle that fits in a hole in the shelf floor: what is wider"
        " stays on the shelf",
    )
    roundness: float = p(0.75, "how round the holes are, 0 to 1: 1 rounds them fully")
    seed: int = p(3, "random seed of the hole layout; change it for another")
    relax: int = p(
        2, "rounds of Lloyd relaxation: 0 keeps the holes random, more evens them"
    )
    hole_roof: float = p(
        45.0,
        "angle to the bed of the floor holes' pointed far ends, their roofs as printed",
    )
    r_tip: float = p(
        1.0, "radius of the floor holes' points, towards the lip: their roofs"
    )
    gusset: float = p(18.0, "how far the shelf's ends sweep up the plate")
    arch: float = p(12.0, "how far the plate's bottom arches up between the hooks")
    dip: float = p(8.0, "how far the plate's top dips in the middle")
    r_corner: float = p(8.0, "radius of the plate's corners")
    r_root: float = p(6.0, "radius under the shelf, where it meets the plate")
    r_inner: float = p(3.0, "radius of the inside corners of the shelf")
    soft: float = p(1.0, "radius of the rounded edges; 0: chamfer them all")
    chamfer: float = p(
        0.5, "chamfer on the bed's edges, against elephant's foot, and the hooks'"
    )

    @property
    def crook(self):
        """Height of the hooks' floor."""
        return self.hook_base + self.hook_thick

    def hook_dir(self):
        a = math.radians(90 - self.hook_angle)
        return (math.cos(a), math.sin(a))

    @property
    def tip_top(self):
        return self.crook + self.hook_rise

    @property
    def underside(self):
        return self.tip_top + self.gap

    @property
    def floor(self):
        """Top of the shelf floor."""
        return self.underside + self.shelf

    @property
    def height(self):
        return self.floor + self.back

    def lip_dir(self):
        a = math.radians(90 - self.lip_angle)
        return (math.cos(a), math.sin(a))

    def lip_out(self):
        """Unit normal of the lip's outer (lower) face."""
        d = self.lip_dir()
        return (d[1], -d[0])

    def lip_ends(self):
        """Inner and outer corners of the lip's end, which is square to it."""
        (dy, dz), (ny, nz) = self.lip_dir(), self.lip_out()
        s = self.lip / dz
        inner = (self.plate + self.depth + s * dy, self.floor + s * dz)
        return inner, (inner[0] + self.wall * ny, inner[1] + self.wall * nz)


def fillets(points, radii):
    """Corners of the closed polygon through points, each rounded with its radius
    (0: sharp), as (start, mid, end) of its arc. Works for convex and concave
    corners alike. Same as door_hook's."""
    n = len(points)
    for i in range(n):
        if math.dist(points[i - 1], points[i]) < 1e-6:
            raise ValueError(f"zero-length side at {points[i]}, check the parameters")

    def unit(q, o):
        d = math.dist(q, o)
        return ((q[0] - o[0]) / d, (q[1] - o[1]) / d)

    def at(o, d, s):
        return (o[0] + d[0] * s, o[1] + d[1] * s)

    corners, cuts = [], []
    for i, (pt, r) in enumerate(zip(points, radii)):
        a, b = unit(points[i - 1], pt), unit(points[(i + 1) % n], pt)
        half = math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))) / 2
        t = r / math.tan(half)
        bis = unit((a[0] + b[0], a[1] + b[1]), (0, 0))
        centre = at(pt, bis, r / math.sin(half))
        corners.append((at(pt, a, t), at(centre, bis, -r), at(pt, b, t)))
        cuts.append(t)
    for i in range(n):
        j = (i + 1) % n
        if cuts[i] + cuts[j] > math.dist(points[i], points[j]) + 1e-6:
            raise ValueError(f"corner radii at {points[i]} and {points[j]} do not fit")
    return corners


def yz(q):
    return cq.Vector(0, *q)


def rounded(outline, v=yz):
    """Closed wire through (point, radius) pairs, the points mapped to 3D by v
    (default: the YZ plane)."""
    points, radii = zip(*outline)

    corners = fillets(points, radii)
    edges = []
    for i, (start, mid, end) in enumerate(corners):
        if math.dist(start, end) > 1e-6:
            edges.append(cq.Edge.makeThreePointArc(v(start), v(mid), v(end)))
        nxt = corners[(i + 1) % len(corners)][0]
        if math.dist(end, nxt) > 1e-6:
            edges.append(cq.Edge.makeLine(v(end), v(nxt)))
    return cq.Wire.assembleEdges(edges)


def prism(outline, x0, length):
    face = cq.Face.makeFromWires(rounded(outline))
    solid = cq.Solid.extrudeLinear(face, cq.Vector(length, 0, 0))
    return solid.translate(cq.Vector(x0, 0, 0))


def on_line(point, direction, z):
    """Point of the line through point along direction, at height z."""
    return (point[0] + (z - point[1]) * direction[0] / direction[1], z)


def section(h):
    """Side profile of the shelf, between its ends, with the strip of plate
    behind its root: the plate itself is plate_solid."""
    t, half = h.plate, h.wall / 2
    d, n = h.lip_dir(), h.lip_out()
    foot = (t + h.depth, h.floor)  # where the lip's inner face meets the floor
    outer = (foot[0] + h.wall * n[0], foot[1] + h.wall * n[1])
    knee = on_line(outer, d, h.underside)
    inner_end, outer_end = h.lip_ends()
    z0, z1 = h.underside - h.r_root - 1, h.floor + h.r_inner + 1
    return [
        ((0, z0), 0),
        ((t, z0), 0),
        ((t, h.underside), h.r_root),
        (knee, h.r_inner),
        (outer_end, half),
        (inner_end, half),
        (foot, h.r_inner),
        ((t, h.floor), h.r_inner),
        ((t, z1), 0),
        ((0, z1), 0),
    ]


def end_wall(h, x0):
    """A shelf end, x0 to x0 + wall: the space between the plate, the floor and
    the lip, reaching into each to overlap them, under a concave curve that
    sweeps from gusset up the plate down to the lip's end. As printed, the curve
    only ever recedes, so it needs no support."""
    t = h.plate
    d, n = h.lip_dir(), h.lip_out()
    foot = (t + h.depth, h.floor)
    mid = (foot[0] + h.wall / 2 * n[0], foot[1] + h.wall / 2 * n[1])
    inner_end, _ = h.lip_ends()
    end = on_line(mid, d, inner_end[1] + h.wall / 2 * n[1])
    low = h.floor - h.shelf / 2
    top = (t - 1, max(h.floor + h.gusset, end[1] + 1))
    bend = (t + 0.25 * (end[0] - t), end[1])

    def v(q):
        return cq.Vector(x0, *q)

    pts = [top, (t - 1, low), on_line(mid, d, low), end]
    edges = [cq.Edge.makeLine(v(a), v(b)) for a, b in itertools.pairwise(pts)]
    edges.append(cq.Edge.makeBezier([v(end), v(bend), v(top)]))
    face = cq.Face.makeFromWires(cq.Wire.assembleEdges(edges))
    return cq.Solid.extrudeLinear(face, cq.Vector(h.wall, 0, 0))


def hook_outline(h):
    """Side profile of a hook: a flat stem out of the plate, then the tip at
    hook_angle to the plate. It reaches 1 mm into the plate and runs a little
    along its face, so the rounds at its root blend into the plate."""
    t, s = h.plate, h.hook_thick
    base, crook = h.hook_base, h.crook
    d = h.hook_dir()
    bend = t + h.hook_reach  # inner bend, on the stem's top
    a = math.radians(90 - h.hook_angle)
    # The outer bend sits further out, so the tip is as thick as the stem.
    outer_bend = bend + s * math.tan(a / 2)
    inner_end = on_line((bend, crook), d, crook + h.hook_rise)
    outer_end = (inner_end[0] + s * d[1], inner_end[1] - s * d[0])
    return [
        ((t - 1, base - 4), 0),
        ((t, base - 4), 0),
        ((t, base), 3),
        ((outer_bend, base), 3),
        (outer_end, s / 2),
        (inner_end, s / 2),
        ((bend, crook), 2),
        ((t, crook), 2),
        ((t, crook + 3), 0),
        ((t - 1, crook + 3), 0),
    ]


def hook_xs(h):
    pitch = h.width / h.hooks
    return [pitch * (i + 0.5) for i in range(h.hooks)]


def screw_holes(h):
    """Countersunk from the front, in the plate above the shelf, on the posts
    of the outermost hooks."""
    sink = (h.head - h.screw) / 2
    out = []
    for x, z in screw_xz(h):
        out.append(
            cq.Solid.makeCylinder(
                h.screw / 2, h.plate + 2, cq.Vector(x, -1, z), cq.Vector(0, 1, 0)
            )
        )
        out.append(
            cq.Solid.makeCone(
                h.head / 2,
                h.screw / 2,
                sink,
                cq.Vector(x, h.plate, z),
                cq.Vector(0, -1, 0),
            )
        )
        out.append(
            cq.Solid.makeCylinder(
                h.head / 2, 1, cq.Vector(x, h.plate, z), cq.Vector(0, 1, 0)
            )
        )
    return out


# Organic holes. Each hole is a cell of a power diagram (a Voronoi diagram in
# which solid nodes push the cell walls away by their radius), kept as the
# half-planes n . q <= c that bound it, so shrinking it by t is c - t. Cells
# are shrunk by half the web, then rounded: shrunk by r and grown back by r,
# which leaves thin webs between cells and thick ones where they meet.


def clip(poly, n, c):
    """Part of the convex polygon poly where n . q <= c."""
    out = []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        da = n[0] * a[0] + n[1] * a[1] - c
        db = n[0] * b[0] + n[1] * b[1] - c
        if da <= 0:
            out.append(a)
        if da * db < 0:
            k = da / (da - db)
            out.append((a[0] + k * (b[0] - a[0]), a[1] + k * (b[1] - a[1])))
    return out


def area(poly):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def region(planes, shrink=0.0):
    """The convex polygon bounded by planes, each moved in by shrink; [] when
    nothing is left."""
    poly = [(-1e4, -1e4), (1e4, -1e4), (1e4, 1e4), (-1e4, 1e4)]
    for n, c in planes:
        poly = clip(poly, n, c - shrink)
        if len(poly) < 3:
            return []
    return poly if area(poly) > 1e-6 else []


def inradius(planes):
    lo, hi = 0.0, 100.0
    if not region(planes):
        return 0.0
    for _ in range(40):
        if region(planes, (lo + hi) / 2):
            lo = (lo + hi) / 2
        else:
            hi = (lo + hi) / 2
    return lo


def inside_polygon(q, poly):
    """Whether q lies inside the closed polygon poly (an (n, 2) array)."""
    x, y = poly[:, 0], poly[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    crosses = (y > q[1]) != (y2 > q[1])
    with np.errstate(divide="ignore", invalid="ignore"):
        at = x + (q[1] - y) * (x2 - x) / (y2 - y)
    return bool(np.count_nonzero(crosses & (q[0] < at)) % 2)


@dataclass
class Zone:
    """Where holes may go: inside the box (x0, x1, y0, y1) and the polygon
    `inside` (an (n, 2) array, or None), clear of solid nodes: circles
    (x, y, radius), an (m, 3) array. A chain of nodes along an outline keeps
    the holes a node's radius inside it."""

    box: tuple
    nodes: np.ndarray
    inside: np.ndarray = None

    def contains(self, q):
        x0, x1, y0, y1 = self.box
        if not (x0 < q[0] < x1 and y0 < q[1] < y1):
            return False
        return self.inside is None or inside_polygon(q, self.inside)

    def clearance(self, q):
        x0, x1, y0, y1 = self.box
        c = min(q[0] - x0, x1 - q[0], q[1] - y0, y1 - q[1])
        if len(self.nodes):
            n = self.nodes
            c = min(
                c, float(np.min(np.hypot(n[:, 0] - q[0], n[:, 1] - q[1]) - n[:, 2]))
            )
        return c


def mirrored(left, axis):
    """The seeds left of the axis and on it, with their mirror images."""
    return left + [(2 * axis - q[0], q[1]) for q in left if q[0] < axis]


def seeds(zone, spacing, axis, rng, small=0.55, stretch=1.0):
    """Hole centres left of x = axis and on it, to be mirrored: a Poisson
    disk sampling whose spacing grows from small x spacing at the zone's edges
    to spacing a cell away from them, stretch times longer along y. Random
    darts first, then a sweep over a fine grid fills the gaps they left. Seeds
    close to the axis go on it."""
    x0, _, y0, y1 = zone.box

    def gap(q):
        k = min(1.0, max(0.0, zone.clearance(q) / spacing))
        return spacing * (small + (1 - small) * k)

    pts, gaps = [], []

    def try_add(q):
        if not zone.contains(q):
            return
        g = gap(q)
        if zone.clearance(q) < 0.4 * g:
            return
        if axis - q[0] < g / 2:
            q = (axis, q[1])
        if pts:
            a = np.array(pts)
            others = np.vstack([a, np.column_stack([2 * axis - a[:, 0], a[:, 1]])])
            og = np.array(gaps + gaps)
            d = np.hypot(others[:, 0] - q[0], (others[:, 1] - q[1]) / stretch)
            if np.any(d < (g + og) / 2):
                return
        if q[0] < axis and 2 * (axis - q[0]) < g:
            return
        pts.append(q)
        gaps.append(g)

    for _ in range(3000):
        try_add((rng.uniform(x0, axis), rng.uniform(y0, y1)))
    step = spacing / 5
    grid = [
        (x, y)
        for x in np.arange(x0 + step / 2, axis + step / 2, step)
        for y in np.arange(y0 + step / 2, y1, step)
    ]
    for i in rng.permutation(len(grid)):
        try_add(grid[i])
    return pts


def cell_planes(zone, q, others, web, stretch=1.0):
    """Half-planes bounding the cell of seed q among the other seeds, each
    moved in by web / 2: the box, the bisectors with the other seeds (in a
    space squeezed along y by stretch, so cells come out stretched along y),
    and for each solid node that reaches the cell, the tangent to its circle
    grown by web / 2 that faces q."""
    x0, x1, y0, y1 = zone.box
    planes = [((-1, 0), -x0), ((1, 0), x1), ((0, -1), -y0), ((0, 1), y1)]
    for o in others:
        a, b = (q[0], q[1] / stretch), (o[0], o[1] / stretch)
        dx, dy = b[0] - a[0], b[1] - a[1]
        c = (b[0] ** 2 + b[1] ** 2 - a[0] ** 2 - a[1] ** 2) / 2
        n = (dx, dy / stretch)
        norm = math.hypot(*n)
        planes.append(((n[0] / norm, n[1] / norm), c / norm - web / 2))
    if len(zone.nodes):
        poly = region(planes)
        reach = max((math.dist(q, v) for v in poly), default=0.0)
        n = zone.nodes
        dist = np.hypot(n[:, 0] - q[0], n[:, 1] - q[1])
        for (x, y, r), d in zip(n, dist):
            if d - r < reach and d > 1e-9:
                u = ((q[0] - x) / d, (q[1] - y) / d)
                planes.append(((-u[0], -u[1]), -(u[0] * x + u[1] * y) - r - web / 2))
    return planes


def centroid(poly):
    a = area(poly)
    cx = cy = 0.0
    for p0, p1 in zip(poly, poly[1:] + poly[:1]):
        f = p0[0] * p1[1] - p1[0] * p0[1]
        cx += (p0[0] + p1[0]) * f
        cy += (p0[1] + p1[1]) * f
    return (cx / (6 * a), cy / (6 * a))


def relax(zone, left, axis, rounds=3, stretch=1.0):
    """Lloyd relaxation, keeping the mirror symmetry: each seed left of the
    axis moves to the centroid of its cell, and those on it stay on it. It
    evens out the cells, so no spot is left without a hole."""
    for _ in range(rounds):
        full = mirrored(left, axis)
        moved = []
        for i, q in enumerate(left):
            others = [o for j, o in enumerate(full) if j != i]
            poly = region(cell_planes(zone, q, others, 0.0, stretch))
            if not poly:
                moved.append(q)
                continue
            c = centroid(poly)
            if q[0] >= axis:
                c = (axis, c[1])
            elif c[0] > axis - 1:
                c = (axis - 1, c[1])
            moved.append(c)
        left = moved
    return mirrored(left, axis)


def cells(
    zone, pts, web, roundness, roof=None, smallest=4.0, largest=None, stretch=1.0
):
    """For each seed, its hole as (polygon, radius): the hole is the polygon
    grown by the radius. With roof (degrees from the X axis), each hole's top
    is cut to a point at that angle: see outline's roof. Holes are left out
    when the largest circle that fits in them would be under smallest across;
    with largest, bigger ones are shrunk to it, which thickens the web around
    them instead."""
    out = []
    for i, q in enumerate(pts):
        others = [o for j, o in enumerate(pts) if j != i]
        planes = cell_planes(zone, q, others, web, stretch)
        if roof:
            poly = region(planes)
            if not poly:
                continue
            # The point goes mid-way along a flat top, so that mirrored cells
            # stay mirrored.
            ty = max(v[1] for v in poly)
            tied = [v[0] for v in poly if v[1] > ty - 1e-6]
            tx = (min(tied) + max(tied)) / 2
            k = math.tan(math.radians(roof))
            norm = math.hypot(k, 1)
            planes.append(((k / norm, 1 / norm), (ty + tx * k) / norm))
            planes.append(((-k / norm, 1 / norm), (ty - tx * k) / norm))
        rho = inradius(planes)
        if 2 * rho < smallest:
            continue
        if largest and 2 * rho > largest:
            extra = rho - largest / 2
            planes = [(n, c - extra) for n, c in planes]
            rho = largest / 2
        r = roundness * rho
        out.append((region(planes, r), r))
    return out


def simplified(poly, shortest=0.3, sharpest=3.0, keep=None):
    """The convex CCW polygon poly without vertices that leave a side shorter
    than shortest or turn by less than sharpest degrees: such slivers of lines
    and arcs make OCCT fail to round the hole's edges. Dropping a vertex of a
    convex polygon only trims a corner off it. The vertex keep stays: dropping
    a hole's pointed top would join its two roofs into one flatter than
    either."""
    pts = list(poly)
    while len(pts) > 3:
        # Of the vertices that qualify, drop the one that turns least, so that
        # mirrored polygons, listed the other way round, lose mirrored ones.
        best = None
        for i, b in enumerate(pts):
            if b == keep:
                continue
            a, c = pts[i - 1], pts[(i + 1) % len(pts)]
            ab, bc = math.dist(a, b), math.dist(b, c)
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            turn = cross / max(ab * bc, 1e-12)
            if min(ab, bc) < shortest or turn < math.sin(math.radians(sharpest)):
                score = (round(turn, 9), round(min(ab, bc), 9))
                if best is None or score < best[0]:
                    best = (score, i)
        if best is None:
            break
        del pts[best[1]]
    return pts


def outline(poly, r, v, roof=None, tip=1.0):
    """Wire of the convex polygon poly grown by r, points mapped by v. With
    roof (degrees from the X axis), the round on the topmost corner becomes a
    teardrop: its circle is capped by two lines at roof that meet r / cos(roof)
    above the circle's centre, rounded there by tip, so that no part of the
    outline's top is flatter than roof except that small round. When both
    sides of that corner already slope at roof, this is the corner itself."""
    if area(poly) < 0:
        poly = poly[::-1]
    apex = max(poly, key=lambda q: q[1]) if roof else None
    pts = simplified(poly, keep=apex)
    k = len(pts)
    normals = []
    for i, a in enumerate(pts):
        b = pts[(i + 1) % k]
        dl = math.dist(a, b)
        normals.append(((b[1] - a[1]) / dl, (a[0] - b[0]) / dl))
    top = pts.index(apex) if roof else None

    def at(q, ang, rad):
        return (q[0] + rad * math.cos(ang), q[1] + rad * math.sin(ang))

    # Arcs (start, mid, end) and lines (start, end), in order round the hole.
    pieces = []
    for i, q in enumerate(pts):
        a0 = math.atan2(normals[i - 1][1], normals[i - 1][0])
        a1 = math.atan2(normals[i][1], normals[i][0])
        if a1 < a0:
            a1 += 2 * math.pi
        if i != top:
            pieces.append((at(q, a0, r), at(q, (a0 + a1) / 2, r), at(q, a1, r)))
            continue
        th = math.radians(roof)
        right, left = math.pi / 2 - th, math.pi / 2 + th
        a0, a1 = min(a0, right), max(a1, left)
        apex = (q[0], q[1] + r / math.cos(th))
        rt = min(tip, 0.9 * r)
        cut = rt * math.tan(th)  # from the apex along each line to its round
        s0 = (apex[0] + math.cos(th) * cut, apex[1] - math.sin(th) * cut)
        s1 = (apex[0] - math.cos(th) * cut, apex[1] - math.sin(th) * cut)
        cy = apex[1] - rt / math.cos(th)  # the apex round's centre
        if a0 < right - 1e-9:
            pieces.append((at(q, a0, r), at(q, (a0 + right) / 2, r), at(q, right, r)))
        pieces.append((at(q, right, r), s0))
        pieces.append((s0, (apex[0], cy + rt), s1))
        pieces.append((s1, at(q, left, r)))
        if a1 > left + 1e-9:
            pieces.append((at(q, left, r), at(q, (left + a1) / 2, r), at(q, a1, r)))

    edges = []
    for i, piece in enumerate(pieces):
        if len(piece) == 3:
            edges.append(cq.Edge.makeThreePointArc(*(v(q) for q in piece)))
        elif math.dist(*piece) > 1e-6:
            edges.append(cq.Edge.makeLine(v(piece[0]), v(piece[1])))
        nxt = pieces[(i + 1) % len(pieces)][0]
        if math.dist(piece[-1], nxt) > 1e-6:
            edges.append(cq.Edge.makeLine(v(piece[-1]), v(nxt)))
    return cq.Wire.assembleEdges(edges)


def hook_node(h):
    """Centre height and radius of the solid round node under each hook's
    root, with rim to spare."""
    lo, hi = h.hook_base - 4, h.crook + 3
    return (lo + hi) / 2, math.hypot(h.hook_width / 2, (hi - lo) / 2) + h.rim


def screw_xz(h):
    xs = hook_xs(h)
    return [(x, h.height - h.screw_drop) for x in (xs[0], xs[-1])]


def along(pts, step):
    """The open polyline pts resampled evenly every step or so along it,
    keeping its ends."""
    a = np.array(pts)
    t = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(a, axis=0).T))])
    u = np.linspace(0.0, t[-1], max(2, int(t[-1] / step) + 1))
    return list(zip(np.interp(u, t, a[:, 0]), np.interp(u, t, a[:, 1])))


def plate_curves(h, step=0.8):
    """The plate's bottom edge, left to right, and its top edge, right to
    left, as points spaced step apart along them; straight sides join them at
    x = 0 and x = width.

    The bottom arches up by arch between the hooks, and each hook stands on a
    round lobe that sticks out below. The top dips by dip in the middle and
    bulges round the screws. Each edge is the zero line of a distance field,
    the smooth union of the arch (or dip) with the lobes, blended over 6 mm:
    so the lobes run into the arches in concave curves. r_corner rounds turn
    both edges into the sides."""
    xs, pitch, k = hook_xs(h), h.width / h.hooks, 6.0
    zh, rh = hook_node(h)
    lobe = rh + 1
    rs = h.head / 2 + h.rim + h.frame
    x = np.linspace(0.0, h.width, int(h.width * 50) + 1)

    def smooth_min(a, b):
        g = np.maximum(k - np.abs(a - b), 0.0) / k
        return np.minimum(a, b) - g * g * k / 4

    def edge(field, below, above):
        """Per x, where field (negative inside the plate) crosses zero,
        between z = below (outside) and z = above (inside)."""
        lo, hi = np.full_like(x, below), np.full_like(x, above)
        for _ in range(50):
            mid = (lo + hi) / 2
            out = field(mid) > 0
            lo, hi = np.where(out, mid, lo), np.where(out, hi, mid)
        return (lo + hi) / 2

    def bottom_field(z):
        f = h.arch * (1 - np.cos(2 * np.pi * (x - xs[0]) / pitch)) / 2 - z
        for xh in xs:
            f = smooth_min(f, np.hypot(x - xh, z - zh) - lobe)
        return f

    def top_field(z):
        f = z - (h.height - h.dip * (1 - np.cos(2 * np.pi * x / h.width)) / 2)
        for sx, sz in screw_xz(h) if h.screw else []:
            f = smooth_min(f, np.hypot(x - sx, z - sz) - rs)
        return f

    bottom = edge(bottom_field, zh - lobe - k, h.floor)
    top = edge(top_field, h.height + rs + k, h.floor)
    c = h.r_corner
    e = np.minimum(x, h.width - x)
    corner = np.where(e < c, c - np.sqrt(np.maximum(0.0, c * c - (c - e) ** 2)), 0.0)
    lower = along(list(zip(x, bottom + corner)), step)
    upper = along(list(zip(x[::-1], (top - corner)[::-1])), step)
    return lower, upper


def resampled(poly, step):
    """Points every step or so along the closed polygon poly."""
    out = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        m = max(1, int(math.dist(a, b) / step))
        out += [
            (a[0] + (b[0] - a[0]) * i / m, a[1] + (b[1] - a[1]) * i / m)
            for i in range(m)
        ]
    return out


def plate_solid(h):
    lower, upper = plate_curves(h)

    def v(q):
        return cq.Vector(q[0], 0, q[1])

    # No end tangents: forced vertical, the splines overshoot the corners and
    # OCCT can then neither chamfer nor round the outline. The corner rounds'
    # dense points start them off nearly vertical anyway.
    def spline(pts):
        return cq.Edge.makeSpline([v(q) for q in pts])

    edges = [
        spline(lower),
        cq.Edge.makeLine(v(lower[-1]), v(upper[0])),
        spline(upper),
        cq.Edge.makeLine(v(upper[-1]), v(lower[0])),
    ]
    face = cq.Face.makeFromWires(cq.Wire.assembleEdges(edges))
    return cq.Solid.extrudeLinear(face, cq.Vector(0, h.plate, 0))


def plate_zones(h):
    """The plate's two hole zones, below the shelf's root and above it. A
    chain of nodes of radius frame along the outline keeps the holes that far
    inside it; the hooks' roots and the screw heads are solid nodes too."""
    lower, upper = plate_curves(h)
    outline_pts = np.array(resampled(lower + upper, 1.5))
    rim = np.column_stack([outline_pts, np.full(len(outline_pts), h.frame)])
    zh, rh = hook_node(h)
    hooks = np.array([(x, zh, rh) for x in hook_xs(h)])
    screws = np.array(
        [(x, z, h.head / 2 + h.rim) for x, z in screw_xz(h)] if h.screw else []
    ).reshape(-1, 3)
    lo, hi = float(outline_pts[:, 1].min()), float(outline_pts[:, 1].max())
    x0, x1 = -1.0, h.width + 1
    below = (x0, x1, lo - 1, h.underside - h.r_root - h.rim)
    above = (x0, x1, h.floor + h.r_inner + h.rim, hi + 1)
    return [
        Zone(below, np.vstack([hooks, rim]), outline_pts),
        Zone(above, np.vstack([screws, rim]), outline_pts),
    ]


def floor_zone(h):
    """The shelf floor clear of its ends and of the rounds at its root and at
    the lip, in X and Y."""
    return Zone(
        (
            h.wall + h.rim,
            h.width - h.wall - h.rim,
            h.plate + h.r_root + h.rim,
            h.plate + h.depth - h.r_inner - h.rim,
        ),
        np.zeros((0, 3)),
    )


def flare(face, inward, r, c):
    """Where a hole's cutting tool widens next to a face at position face,
    the solid lying inward (+1 or -1) of it: (position, how far the outline is
    grown there) for a quarter round of radius r, or with r = 0 a 45 degree
    chamfer of c, carried on 0.5 past the face."""
    if r:
        out = [
            (face + inward * r * (1 - math.sin(a)), r * (1 - math.cos(a)))
            for a in (0.0, math.pi / 6, math.pi / 3, math.pi / 2)
        ]
    elif c:
        out = [(face + inward * c, 0.0), (face, c)]
    else:
        out = [(face, 0.0)]
    out.append((face - inward * 0.5, out[-1][1] + (0.5 if r or c else 0.0)))
    return out


def flared(base, axis, sections):
    """The hole's cutting tool: its outline, the wire base, carried along
    axis (a unit vector) and grown at each section (position along axis, by
    how much): a ruled loft. Cutting with it leaves the hole's edges rounded
    or chamfered, which OCCT does far more reliably than filleting dozens of
    holes' edges at once."""
    wires = []
    for pos, grow in sorted(sections):
        w = base if grow < 1e-9 else base.offset2D(grow, "arc")[0]
        wires.append(w.translate(axis * pos))
    return cq.Solid.makeLoft(wires, True)


def organic_holes(h):
    """Cutting tools for the holes in the plate and in the shelf floor, their
    edges rounded by soft except on the bed, where they are chamfered."""
    rng = np.random.default_rng(h.seed)
    axis = h.width / 2
    tools = []
    if h.cell and h.frame:
        sections = flare(0.0, 1, 0.0, h.chamfer) + flare(h.plate, -1, h.soft, h.chamfer)
        for zone in plate_zones(h):
            pts = relax(zone, seeds(zone, h.cell, axis, rng), axis, h.relax)
            for poly, r in cells(zone, pts, h.web, h.roundness):
                base = outline(poly, r, lambda q: cq.Vector(q[0], 0, q[1]))
                tools.append(flared(base, cq.Vector(0, 1, 0), sections))
    if h.floor_cell:
        zone = floor_zone(h)
        # Stretched towards the lip, the cells lose less to their pointed
        # roofs.
        left = seeds(zone, h.floor_cell, axis, rng, small=0.8, stretch=1.6)
        pts = relax(zone, left, axis, h.relax, stretch=1.6)
        sections = flare(h.underside, 1, h.soft, h.chamfer) + flare(
            h.floor, -1, h.soft, h.chamfer
        )
        for poly, r in cells(
            zone,
            pts,
            h.web,
            h.roundness,
            roof=h.hole_roof,
            largest=h.floor_hole,
            stretch=1.6,
        ):
            base = outline(
                poly, r, lambda q: cq.Vector(q[0], q[1], 0), h.hole_roof, h.r_tip
            )
            tools.append(flared(base, cq.Vector(0, 0, 1), sections))
    return tools


def convex_creases(solid, sharpest=50.0):
    """Sharp convex edges of solid, where the faces turn by more than
    sharpest degrees. Seams where a round meets a flat are smooth, the shallow
    creases between the steps of a hole's rounded edge are left alone, and
    concave edges would gain material, so all of those are left out."""
    flat = math.cos(math.radians(sharpest))
    # One map of every edge's faces: asking each edge for them is slow with
    # thousands of edges.
    faces_of = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(solid.wrapped, TopAbs_EDGE, TopAbs_FACE, faces_of)
    out = []
    for i in range(1, faces_of.Extent() + 1):
        faces = list(faces_of.FindFromIndex(i))
        if len(faces) != 2 or faces[0].IsSame(faces[1]):
            continue  # a seam within one face, as on a cylinder
        e = cq.Edge(faces_of.FindKey(i))
        mid = e.positionAt(0.5)
        na, nb = (cq.Face(f).normalAt(mid) for f in faces)
        if na.dot(nb) > flat:
            continue
        if not solid.isInside(mid + (na - nb) * 0.05, 1e-4):
            out.append(e)
    return out


def on_bed(e):
    return e.BoundingBox().ymax < 1e-2


def softened(solid, r, c):
    """solid with its convex creases on the bed (the plate's back) chamfered
    by c, as a round there would curl under the first layer, and all the others
    rounded by r. Where OCCT cannot, the bed's are left sharp and the others
    chamfered instead, with a note."""
    if c:
        bed = [e for e in convex_creases(solid) if on_bed(e)]
        try:
            solid = solid.chamfer(c, None, bed) if bed else solid
        except OCC_FAILURES:
            print("could not chamfer the edges on the bed, leaving them sharp")
    # Not the edges of the bed's chamfers.
    rest = [e for e in convex_creases(solid) if e.BoundingBox().ymax > c + 0.05]
    if r and rest:
        try:
            return solid.fillet(r, rest)
        except OCC_FAILURES:
            print(f"could not round the edges by {r:g}, chamfering them")
    return solid.chamfer(c, None, rest) if c and rest else solid


def chamfered(solid, c, y_min):
    """solid with its convex creases reaching in front of y_min chamfered."""
    edges = [e for e in convex_creases(solid) if e.BoundingBox().ymax > y_min + 1e-3]
    return solid.chamfer(c, None, edges) if c and edges else solid


def check(h):
    if h.screw:
        if h.head / 2 > h.screw_drop - 1:
            raise ValueError("the countersink does not fit below the top edge")
        if (h.head - h.screw) / 2 >= h.plate:
            raise ValueError("the countersink is deeper than the plate")
        # A screwdriver goes in straight, over the lip.
        if h.height - h.screw_drop - h.head / 2 < h.lip_ends()[0][1] + 1:
            raise ValueError("the lip is in the way of the screw holes")
    if h.screw and h.hooks < 2:
        raise ValueError("the screws go on the outer hooks' posts: 2 hooks or more")
    if h.hooks * h.hook_width > h.width:
        raise ValueError("the hooks do not fit across the width")


def build(h):
    check(h)
    body = plate_solid(h).fuse(prism(section(h), 0, h.width))
    for x in (0, h.width - h.wall):
        body = body.fuse(end_wall(h, x))
    body = body.clean()
    tools = organic_holes(h)
    if tools:
        body = body.cut(*tools)
    # No clean() from here on: it merges the hole tools' conical steps into
    # invalid faces.
    body = softened(body, h.soft, h.chamfer)
    if h.screw:
        # Last: the countersink is a chamfer already, and in a 3 mm plate the
        # bore under it is too short for one at each end.
        body = body.cut(*screw_holes(h))
    for x in hook_xs(h):
        # Chamfered, not rounded: OCCT cannot round the hooks' sides where
        # their roots meet the plate face tangentially. Edges in the plate
        # face or inside it stay sharp: they disappear in the plate.
        hook = prism(hook_outline(h), x - h.hook_width / 2, h.hook_width)
        hook = chamfered(hook, h.chamfer, y_min=h.plate)
        body = body.fuse(hook)
    return cq.Workplane().add(body)


def as_printed(body):
    """Turned onto its back on the bed: the model's Y up, its top towards -Y."""
    bb = body.val().BoundingBox()
    return body.rotate((0, 0, 0), (1, 0, 0), 90).translate((0, bb.zmax, 0))


def render_png(stl, png):
    """Preview in OpenSCAD's default look, like the repo's other models,
    turned back upright."""
    openscad = shutil.which("openscad-nightly") or shutil.which("openscad")
    if not openscad:
        print("openscad not found, skipping", png.name)
        return
    with tempfile.TemporaryDirectory() as tmp:
        scad = Path(tmp) / "preview.scad"
        scad.write_text(f'rotate([-90, 0, 0]) import("{stl.resolve()}");\n')
        cmd = [
            openscad,
            "-o",
            str(png),
            "--autocenter",
            "--viewall",
            "--camera=0,0,0,70,0,200,0",
            "--imgsize=800,800",
            str(scad),
        ]
        run = subprocess.run(cmd, check=False, capture_output=True)
    if run.returncode or not png.exists() or not png.stat().st_size:
        # Headless OpenSCAD needs a display for OpenGL.
        print("openscad could not render", png.name, run.stderr.decode()[-200:])


def add_args(parser):
    """One --option per Hanger field."""
    for f in fields(Hanger):
        parser.add_argument(
            "--" + f.name.replace("_", "-"),
            type=type(f.default),
            default=f.default,
            help=f"{f.metadata['help']} (default {f.default:g})",
        )


def from_args(args):
    return Hanger(**{f.name: getattr(args, f.name) for f in fields(Hanger)})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_args(parser)
    parser.add_argument(
        "-o", "--out", default="key_hanger", help="output name, no extension"
    )
    parser.add_argument(
        "--no-png", action="store_true", help="skip the OpenSCAD preview"
    )
    args = parser.parse_args()
    out = Path(__file__).parent / args.out
    h = from_args(args)
    body = as_printed(build(h))
    cq.exporters.export(
        body, str(out.with_suffix(".stl")), tolerance=0.01, angularTolerance=0.1
    )
    cq.exporters.export(body, str(out.with_suffix(".step")))
    # The STL's extent: OCCT's bounding box is loose around curved faces.
    raw = out.with_suffix(".stl").read_bytes()
    if raw[:5] == b"solid":
        v = np.array(
            [ln.split()[1:] for ln in raw.splitlines() if b"vertex" in ln], float
        )
    else:
        rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        v = np.frombuffer(raw, rec, offset=84)["v"].reshape(-1, 3)
    size = tuple(v.max(axis=0) - v.min(axis=0))
    print(
        f"{out.name}: {' x '.join(f'{s:.1f}' for s in size)} mm as printed,"
        f" {body.val().Volume() / 1000:.1f} cm3, valid={body.val().isValid()}"
    )
    if max(size) > BED:
        print(f"warning: larger than the {BED:g} mm Prusa MINI bed")
    if not args.no_png:
        render_png(out.with_suffix(".stl"), out.with_suffix(".png"))


if __name__ == "__main__":
    main()
elif "show_object" in globals():  # CQ-editor
    show_object(build(Hanger()))  # noqa: F821
