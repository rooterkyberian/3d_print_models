"""Slot-together potted poinsettia, mm. Parametric CadQuery model.

Usage: python poinsettia.py [--t 3] [--play 0.2] [--grip 0.25] [--kerf 0.15] ...
       python poinsettia.py --help   lists every parameter.

56 pieces from 15 outlines, all cut from one thickness of flat sheet and pressed
together without glue. The same outlines are either printed flat (one colour
per plate, no supports, Prusa MINI bed) or cut from plywood on a laser.
Joints: every slot is `play` wider than the sheet. A thin strip beside the slot
or a pair of prongs carries a bump that stands `grip` into the sheet, so the
strip bends and holds the part.
Flat parts are drawn in XY and rise from Z=0 to Z=t, engraving on top. In the
assembly Z is up and Z=0 is the table; `pieces()` holds every placement.
"""

import argparse
import math
from collections import Counter
from dataclasses import dataclass, field, fields
from functools import cached_property
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.gp import gp_Ax3, gp_Pln
from OCP.TopAbs import TopAbs_REVERSED

RED, GREEN, TERRACOTTA, YELLOW = "red", "green", "terracotta", "yellow"
COLOURS = {
    RED: "#c4202e",
    GREEN: "#2f6e3b",
    TERRACOTTA: "#b9623f",
    YELLOW: "#f0b92a",
}
ENGRAVE = 0.5  # depth of the veins and rings
RIB_REACH = 8.2  # length of the slots the pot ribs' tabs go through
STEMS = 3


def p(default, doc):
    return field(default=default, metadata={"help": doc})


# --- 2D outlines, as CadQuery faces in the XY plane -------------------------


def vec(x, y):
    return cq.Vector(x, y, 0)


def face(edges):
    """Always facing +Z: faces that look opposite ways would not merge."""
    wire = cq.Wire.assembleEdges(edges)
    return cq.Face(BRepBuilderAPI_MakeFace(gp_Pln(gp_Ax3()), wire.wrapped).Face())


def polygon(points, corner=0.0):
    """Closed polygon. `corner` is one radius, or one for each point."""
    n = len(points)
    radii = corner if isinstance(corner, (list, tuple)) else [corner] * n
    # Each corner becomes where its rounding starts, its middle, where it ends.
    corners = []
    for i, r in enumerate(radii):
        at = vec(*points[i])
        if not r:
            corners.append((at, None, at))
            continue
        a = (vec(*points[i - 1]) - at).normalized()
        b = (vec(*points[(i + 1) % n]) - at).normalized()
        half = a.getAngle(b) / 2
        run = r / math.tan(half)
        middle = at + (a + b).normalized() * (r / math.sin(half) - r)
        corners.append((at + a * run, middle, at + b * run))
    edges = []
    for i, (start, middle, end) in enumerate(corners):
        if middle:
            edges.append(cq.Edge.makeThreePointArc(start, middle, end))
        following = corners[(i + 1) % n][0]
        if (following - end).Length > 1e-6:
            edges.append(cq.Edge.makeLine(end, following))
    return face(edges)


def rect(w, h, center=(0.0, 0.0), corner=0.0):
    x, y = center
    return polygon(
        [
            (x - w / 2, y - h / 2),
            (x + w / 2, y - h / 2),
            (x + w / 2, y + h / 2),
            (x - w / 2, y + h / 2),
        ],
        corner,
    )


def circle(r, center=(0.0, 0.0)):
    return face([cq.Edge.makeCircle(r, vec(*center))])


def stroke(points, width):
    """A polyline with a width, square ends and mitred corners."""
    pts = [np.array(q, float) for q in points]
    sides = []
    for i, q in enumerate(pts):
        normals = []
        for a, b in zip(pts[max(i - 1, 0) : i + 1], pts[max(i, 1) : i + 2]):
            d = (b - a) / np.linalg.norm(b - a)
            normals.append(np.array([-d[1], d[0]]))
        m = sum(normals) / len(normals)
        sides.append((q, m / (m @ m) * width / 2))
    left = [tuple(q + m) for q, m in sides]
    right = [tuple(q - m) for q, m in sides]
    return polygon(left + right[::-1])


def union(*faces):
    return faces[0] if len(faces) == 1 else faces[0].fuse(*faces[1:]).clean()


def turn(f, degrees):
    return f.rotate(cq.Vector(), cq.Vector(0, 0, 1), degrees)


def move(f, x, y):
    return f.translate(vec(x, y))


def mirror(f):
    """Left to right, for a face without holes."""
    return face(f.mirror("YZ").Edges())


def spin(f, count):
    return [turn(f, 360 * i / count) for i in range(count)]


def cos(degrees):
    return math.cos(math.radians(degrees))


def sin(degrees):
    return math.sin(math.radians(degrees))


# --- leaf shapes, `long` from the middle and `h` half as wide -----------------------------


def petal(long, h):
    half = [(5, 0.3 * h), (0.24 * long, 0.55 * h), (0.52 * long, h)]
    half += [(0.76 * long, 0.66 * h), (0.9 * long, 0.26 * h), (long, 0)]
    upper = [vec(x, y) for x, y in half]
    lower = [vec(x, -y) for x, y in half]
    return face(
        [
            cq.Edge.makeSpline(lower),
            cq.Edge.makeSpline(upper[::-1]),
            cq.Edge.makeLine(upper[0], lower[0]),
        ]
    )


def petal_veins(long, h, start):
    pairs = [(0.5, 0.74, 0.36), (0.66, 0.64, 0.5), (0.8, 0.4, 0.66)]
    return veins(long, h, start, pairs)


def lobed(long, h):
    half = [(4, 0.3), (0.24 * long, 0.4), (0.36 * long, 0.95), (0.47 * long, 0.72)]
    half += [(0.6 * long, 1), (0.71 * long, 0.58), (0.85 * long, 0.36)]
    radii = [0, 4, 1.5, 4, 1.5, 4, 6]
    lower = [(x, -y * h) for x, y in half]
    upper = [(x, y * h) for x, y in half]
    return polygon([*lower, (long, 0), *upper[::-1]], [*radii, 0.8, *radii[::-1]])


def lobed_veins(long, h, start):
    pairs = [(0.37, 0.68, 0.27), (0.59, 0.78, 0.46), (0.79, 0.34, 0.68)]
    return veins(long, h, start, pairs)


def veins(long, h, start, pairs):
    """A midrib from `start`, and pairs of side veins that meet on it."""
    side = [
        stroke([(x * long, -y * h), (root * long, 0), (x * long, y * h)], 0.8)
        for x, y, root in pairs
    ]
    return union(stroke([(start, 0), (0.93 * long, 0)], 0.9), *side)


# --- the kit ----------------------------------------------------------------


@dataclass(frozen=True)
class Flat:
    """One flat part: what to cut, what to engrave, and how many."""

    name: str
    colour: str
    count: int
    outline: cq.Shape
    engraving: cq.Shape | None = None

    @cached_property
    def marks(self):
        """The engraving, where there is a part to engrave."""
        if self.engraving is None:
            return None
        return cq.Compound.makeCompound(
            [q for f in self.engraving.Faces() for q in f.intersect(self.outline)]
        )

    def solid(self, t):
        body = extrude(self.outline, t)
        if self.engraving is None:
            return body
        groove = extrude(self.marks, ENGRAVE + 1).translate(
            cq.Vector(0, 0, t - ENGRAVE)
        )
        return body.cut(groove)


def extrude(shape, height):
    solids = [cq.Solid.extrudeLinear(f, cq.Vector(0, 0, height)) for f in shape.Faces()]
    return solids[0] if len(solids) == 1 else cq.Compound.makeCompound(solids)


@dataclass(frozen=True)
class Poinsettia:
    t: float = p(3.0, "sheet thickness; measure your plywood, 2.7 to 3.3")
    play: float = p(0.2, "slots are this much wider than the sheet, 0.1 to 0.3")
    grip: float = p(0.25, "how far the spring bumps squeeze the sheet, 0 to 0.35")
    ribs: int = p(16, "pot ribs, 12 to 18")
    saucer: float = p(66.0, "saucer radius; a smaller one tips more easily")
    collar: float = p(70.0, "reach of the leaves on the pot")
    tilt: float = p(28.0, "tilt of the single bracts, 22 to 34 degrees")
    short_rise: float = p(66.0, "height of the short stems")
    short_out: float = p(40.0, "how far the short stems curve out")
    short_lean: float = p(40.0, "lean of the short stems' blooms, degrees")
    tall_rise: float = p(105.0, "height of the tall stem")
    tall_out: float = p(7.0, "how far the tall stem ends from its foot, outwards")
    tall_lean: float = p(-18.0, "lean of the tall stem's bloom; below 0: inwards")

    # Pot: levels above the saucer's top, and radii
    shelf_z = 33.0
    rim_z = 63.0
    stem_r = 18.0

    @property
    def slot(self):
        return self.t + self.play

    @cached_property
    def parts(self):
        """Every flat part by name. Outlines are cached, as they take a while."""
        made = [
            self.pot_rib(),
            self.pot_shelf(),
            self.pot_saucer(),
            self.pot_rim(),
            self.leaf_collar(),
            self.stem(
                "stem_short",
                2,
                self.short_rise,
                self.short_out,
                self.short_lean,
                (1, 22),
                8,
                1,
            ),
            self.stem(
                "stem_tall",
                1,
                self.tall_rise,
                self.tall_out,
                self.tall_lean,
                (6, 38),
                24,
                -1,
            ),
            self.stem_leaf(),
            self.leaf_star(),
            self.bloom_rib_a(),
            self.bloom_rib_b(),
            self.large_star(),
            self.small_star(),
            self.bract(),
            self.centre(),
        ]
        return {part.name: part for part in made}

    # Pot

    def pot_rib(self):
        """Side view of the pot's wall: x from the pot's axis, y above the saucer."""
        t, g, sw, z, top = self.t, self.grip, self.slot, self.shelf_z, self.rim_z
        wall = polygon(
            [
                (29, 0),
                (40, 0),
                (46.6, 48),
                (50.4, 52),
                (51.4, top),
                (37, top),
                (37, 51),
                (29, 43),
            ],
            [0, 1, 2, 2, 1.5, 0, 6, 3],
        )

        def tab(x, y, up):
            """Tab with a sprung inner edge; `up` is 1 at the rim, -1 at the foot."""
            ends = [(0, -1), (0, t - 1.4), (1, t - 0.2), (7, t - 0.2), (8, t - 1.4)]
            ends.append((8, -1))
            bump = [(0.6, -0.6), (0, -0.6), (-0.2 - g, 0.3 * t), (-0.2 - g, 0.6 * t)]
            bump += [(0, t - 1), (0.6, t - 1)]
            return [polygon([(x + a, y + up * b) for a, b in q]) for q in (ends, bump)]

        def slit(x, y):
            return rect(1, 14 + t, (x + 2.4, y), 0.45)

        mouth = polygon(
            [
                (28, z - 1),
                (30, z),
                (36, z),
                (36, z + sw),
                (30, z + sw),
                (28, z + sw + 1),
            ]
        )
        outline = union(wall, *tab(29, 0, -1), *tab(37, top, 1)).cut(
            slit(29, 5 - t / 2), slit(37, top - 5 + t / 2), mouth
        )
        return Flat("pot_rib", TERRACOTTA, self.ribs, outline)

    def stem_slots(self):
        return [turn(f, 90) for f in spin(rect(11.4, self.slot, (18, 0)), STEMS)]

    def pot_shelf(self):
        """Each notch holds a rib between a wall and a strip with a bump."""
        h, squeeze = self.slot / 2, self.play + self.grip
        notch = polygon(
            [
                (45, -h - 1.2),
                (42, -h),
                (36, -h),
                (36, h - 1),
                (29.5, h - 1),
                (29.5, h),
                (42, h),
                (45, h + 1.2),
            ]
        )
        slit = rect(15, 1, (37, h + 2.9))
        bump = polygon(
            [
                (42, h + 0.5),
                (42, h),
                (40.8, h - squeeze),
                (40, h - squeeze),
                (38, h),
                (38, h + 0.5),
            ]
        )
        opening = union(notch.cut(bump), slit)
        outline = circle(43).cut(*spin(opening, self.ribs), *self.stem_slots())
        return Flat("pot_shelf", TERRACOTTA, 1, outline)

    def scallops(self, r, centre, core):
        return union(circle(core), *spin(circle(r, (centre, 0)), self.ribs))

    def pot_saucer(self):
        size = self.saucer
        slots = spin(rect(RIB_REACH, self.slot, (32.92, 0)), self.ribs)
        return Flat(
            "saucer",
            TERRACOTTA,
            1,
            self.scallops(20, size - 20, size - 8).cut(*slots),
            circle(size - 10).cut(circle(size - 11)),
        )

    def pot_rim(self):
        slots = spin(rect(RIB_REACH, self.slot, (40.92, 0)), self.ribs)
        outline = self.scallops(14, 40, 46).cut(circle(33), *slots)
        return Flat("pot_rim", TERRACOTTA, 1, outline)

    # Leaves and stems

    def leaf_collar(self):
        """Six leaves in one piece, lying on the rim."""
        reach, count = self.collar, 6
        leaves = [turn(f, 30) for f in spin(lobed(reach, 14.5), count)]
        # Only on the leaves: the middle has the stems' slots
        line = lobed_veins(reach, 14.5, 34).intersect(rect(60, 60, (64, 0)))
        lines = [turn(f, 30) for f in spin(line, count)]
        return Flat(
            "leaf_collar",
            GREEN,
            1,
            union(circle(38), *leaves).cut(*self.stem_slots()),
            cq.Compound.makeCompound(lines),
        )

    def fork(self, side=1):
        """The arm a bract or leaf pushes onto, along +x, and the gap in it."""
        h, squeeze = self.slot / 2, self.play + self.grip
        arm = [(0, -5.6), (17, -5.4), (25, -4.2), (25, h + 1.7), (10, h + 4.2)]
        arm.append((0, h + 4.2))
        gap = [
            (9, h - 1),
            (16, h - 1),
            (16, -h),
            (23.5, -h),
            (26, -h - 1.2),
            (26, h + 0.6),
            (25, h),
            (22.8, h - squeeze),
            (22, h - squeeze),
            (20, h),
            (9, h),
        ]
        shapes = polygon(arm, [0, 0, 1, 0.8, 4, 0]), polygon(gap)
        return shapes if side > 0 else tuple(mirror(s) for s in shapes)

    def stem(self, name, count, rise, out, lean, leaf_at, leaf_tilt, side):
        """Stem with its foot at the origin and its bloom's seat at (out, rise)."""
        h, squeeze = self.slot / 2, self.play + 0.4
        wide, down = 9.0, 30 + 2 * self.t
        end = np.array([out - 24 * sin(lean), rise - 24 * cos(lean)])
        pull = 0.3 * rise
        along = np.array([sin(lean), cos(lean)])
        bezier = [np.array([0, 10]), np.array([0, 10 + pull]), end - pull * along, end]
        ribbon = [[], []]
        for u in np.linspace(0, 1, 17):
            v = 1 - u
            weights = (v**3, 3 * v * v * u, 3 * v * u * u, u**3)
            at = sum(w * q for w, q in zip(weights, bezier))
            weights = (v * v, 2 * v * u, u * u)
            d = sum(w * (b - a) for w, a, b in zip(weights, bezier, bezier[1:]))
            normal = np.array([-d[1], d[0]]) / np.linalg.norm(d)
            for edge, way in zip(ribbon, (1, -1)):
                edge.append(vec(*(at + way * wide / 2 * normal)))
        left, right = ribbon
        curve = face(
            [
                cq.Edge.makeSpline(right),
                cq.Edge.makeLine(right[-1], left[-1]),
                cq.Edge.makeSpline(left[::-1]),
                cq.Edge.makeLine(left[0], right[0]),
            ]
        )
        neck = stroke([tuple(end), (out, rise)], wide)
        root = polygon([(-10, 0), (10, 0), (4.5, 10), (-4.5, 10)], [1, 1, 0, 0])
        # Two long springy legs with hooks that click under the pot's shelf
        leg = polygon(
            [
                (-5.6, 1),
                (-5.6, 0.5 - down),
                (-6.6, -down - 0.5),
                (-6.6, -down - 2),
                (-4.6, -down - 5),
                (-2.6, -down - 5),
                (-2, -down - 4),
                (-2, -1),
                (0, 1),
            ]
        )
        # Head: a stiff cheek and a springy one, whose bump clicks into rib B
        head = polygon(
            [(-7.5, 0), (-7.5, -5), (-4.5, -24), (4.5, -24), (h + 2.7, -20)]
            + [(h + 2.7, 0)],
            [1, 4, 0, 0, 1, 0.8],
        )
        gap = polygon(
            [
                (-h - 0.8, 1),
                (-h, -1),
                (-h, -8.2),
                (h - 1, -8.2),
                (h - 1, -20),
                (h, -20),
                (h, -5.4),
                (h - squeeze, -4.6),
                (h - squeeze, -3.6),
                (h, -1.6),
                (h + 1, 1),
            ]
        )
        shoot, shoot_gap = (
            move(turn(f, side * leaf_tilt), *leaf_at) for f in self.fork(side)
        )
        head, gap = (move(turn(f, -lean), out, rise) for f in (head, gap))
        outline = union(curve, neck, root, leg, mirror(leg), shoot, head)
        return Flat(name, GREEN, count, outline.cut(gap, shoot_gap))

    def root_slit(self):
        """The slit in a bract or leaf that slides over an arm's web."""
        h = self.slot / 2
        half = [(7, h + 1.2), (9.5, h), (16.2, h)]
        return polygon([(x, -y) for x, y in half] + half[::-1])

    def blade(self, shape, root):
        trimmed = union(shape, polygon(root)).intersect(rect(100, 60, (58, 0)))
        return trimmed.cut(self.root_slit())

    def stem_leaf(self):
        root = [(8, -5.6), (18, -7), (22, -5), (22, 5), (18, 7), (8, 5.6)]
        outline = self.blade(lobed(54, 13.5), root)
        return Flat("stem_leaf", GREEN, STEMS, outline, lobed_veins(54, 13.5, 25.5))

    def star(self, name, colour, core, cross, blade, lines, blades):
        """Blades in one piece round a cross-shaped hole. Each is (l, h, degrees)."""
        hole = union(rect(cross, self.slot), rect(self.slot, cross))
        return Flat(
            name,
            colour,
            STEMS,
            union(circle(core), *(turn(blade(b, h), a) for b, h, a in blades)).cut(
                hole
            ),
            cq.Compound.makeCompound(
                [
                    turn(lines(b, h, core + 2 if core > 9 else 9), a)
                    for b, h, a in blades
                ]
            ),
        )

    def leaf_star(self):
        blades = [(63, 13, 22), (0.95 * 63, 13, 94), (63, 13, 267)]
        star = self.star("leaf_star", GREEN, 11, 12.3, lobed, lobed_veins, blades)
        return star

    # Blooms: heights are above the underside of the leaf star

    @property
    def base(self):
        """Top of the two big stars, where the bracts' planes cross the axis."""
        return 2 * self.t

    @property
    def cap(self):
        """Underside of the small star."""
        return self.base + 13

    @property
    def half_way(self):
        """Where the two crossed ribs meet."""
        return self.base + 5

    def bloom_arms(self):
        """A rib's body with an arm each side, and the gaps to cut in it."""
        base, cap = self.base, self.cap
        arm, gap = (move(turn(f, self.tilt), 0, base) for f in self.fork())
        hub = rect(15, cap - base, (0, (cap + base) / 2), 1)
        body = union(arm, mirror(arm), hub).intersect(rect(80, 60, (0, base + 30)))
        return body, [gap, mirror(gap)]

    def bloom_rib_a(self):
        """Open below, so it drops over rib B."""
        t, base, cap = self.t, self.base, self.cap
        body, gaps = self.bloom_arms()
        post = rect(12, base + 1, (0, base / 2 + 0.6))
        tip = rect(8.8, t + 1, (0, cap + t / 2 - 0.6))
        cross = rect(self.slot, self.half_way + 2, (0, self.half_way / 2 - 0.9))
        outline = union(body, post, tip).cut(*gaps, cross)
        return Flat("bloom_rib_a", RED, STEMS, outline)

    def bloom_rib_b(self):
        """Carries the bloom: legs astride the stem, tips that grip the centre."""
        t, g, h, cap = self.t, self.grip, self.slot / 2, self.cap
        body, gaps = self.bloom_arms()
        post = rect(12, self.base + 1, (0, self.base / 2 + 0.5))
        half = [(4.4, cap - 1), (4.4, cap + t), (4.5 + g, cap + 1.5 * t)]
        half += [(4.4, cap + 2 * t), (3.4, cap + 2 * t + 1.6)]
        tips = polygon([*half, *((-x, y) for x, y in half[::-1])])
        half = [(5, 1), (5, -16), (4, -17)]
        legs = polygon([*half, *((-x, y) for x, y in half[::-1])])
        cross = rect(self.slot, 60, (0, self.half_way + 30))
        relief = rect(4, 40, (0, self.base + 26), 0.8)
        half = [(h, -8), (h, -15.5), (h + 1, -18)]
        fork = polygon([*half, *((-x, y) for x, y in half[::-1])])
        window = rect(3.4, 3, (0, -4), 0.6)
        outline = union(body, post, tips, legs).cut(*gaps, cross, relief, fork, window)
        return Flat("bloom_rib_b", RED, STEMS, outline)

    def large_star(self):
        blades = [(55, 15.5, 43), (0.95 * 55, 15, 137)]
        blades += [(55, 15.5, 222), (0.93 * 55, 15, 316)]
        return self.star("large_star", RED, 12, 12.3, petal, petal_veins, blades)

    def small_star(self):
        blades = [(28, 8.5, 47), (0.92 * 28, 8, 133)]
        blades += [(28, 8.5, 227), (0.95 * 28, 8, 314)]
        return self.star("small_star", RED, 8.6, 9.1, petal, petal_veins, blades)

    def bract(self):
        root = [(8, -5.6), (20, -9.5), (20, 9.5), (8, 5.6)]
        outline = self.blade(petal(54, 15), root)
        return Flat("bract", RED, 4 * STEMS, outline, petal_veins(54, 15, 25.5))

    def centre(self):
        buds = union(circle(6), *spin(circle(3.9, (7.2, 0)), 7))
        rings = spin(circle(2, (7.9, 0)).cut(circle(1.2, (7.9, 0))), 7)
        return Flat(
            "centre",
            YELLOW,
            STEMS,
            buds.cut(rect(9, self.slot)),
            cq.Compound.makeCompound(rings),
        )

    # Assembly

    def pieces(self):
        """(name, part, location) of all the pieces, in the order they go in."""
        t = self.t

        def at(x=0.0, y=0.0, z=0.0, x_dir=(1, 0, 0), normal=(0, 0, 1)):
            return cq.Location(cq.Plane((x, y, z), x_dir, normal))

        def about_z(degrees):
            return cq.Location(cq.Vector(), cq.Vector(0, 0, 1), degrees)

        # A part drawn as a side view: its y up, its middle on the XZ plane
        upright = at(y=t / 2, normal=(0, -1, 0))

        def blade_on(tilt, x=0.0, z=0.0):
            """A bract or leaf on an arm along +x, its middle in the arm's plane."""
            seat = at(x, 0, z, (cos(tilt), 0, sin(tilt)), (-sin(tilt), 0, cos(tilt)))
            return seat * at(z=-t / 2)

        out = [
            (f"rib_{i}", "pot_rib", about_z(360 * i / self.ribs) * at(z=t) * upright)
            for i in range(self.ribs)
        ]
        out += [
            ("shelf", "pot_shelf", at(z=t + self.shelf_z)),
            ("saucer", "saucer", at()),
            ("rim", "pot_rim", at(z=t + self.rim_z)),
            ("collar", "leaf_collar", at(z=2 * t + self.rim_z)),
        ]
        short = (
            "stem_short",
            self.short_rise,
            self.short_out,
            self.short_lean,
            (1, 22),
            8,
            0,
        )
        tall = "stem_tall", self.tall_rise, self.tall_out, self.tall_lean, (6, 38)
        stems = {"back": (90, *tall, 24, 180), "left": (210, *short)}
        stems["right"] = (330, *short)
        for name, (
            angle,
            part,
            rise,
            reach,
            lean,
            leaf,
            leaf_tilt,
            side,
        ) in stems.items():
            foot = about_z(angle) * at(self.stem_r, 0, 3 * t + self.rim_z)
            out.append((f"{name}_stem", part, foot * upright))
            leaf_seat = at(leaf[0], 0, leaf[1]) * about_z(side) * blade_on(leaf_tilt)
            out.append((f"{name}_leaf", "stem_leaf", foot * leaf_seat))
        for name, (angle, _, rise, reach, lean, *_) in stems.items():
            # Rib B's plane is square to the stem's
            seat = at(
                reach, 0, rise, (cos(lean), 0, -sin(lean)), (sin(lean), 0, cos(lean))
            )
            bloom = about_z(angle) * at(self.stem_r, 0, 3 * t + self.rim_z) * seat
            quarter = about_z(90)
            placed = [
                ("rib_b", "bloom_rib_b", quarter * upright),
                ("rib_a", "bloom_rib_a", upright),
                ("large_star", "large_star", at(z=t)),
                ("leaf_star", "leaf_star", at()),
                ("small_star", "small_star", at(z=self.cap)),
                ("centre", "centre", at(z=self.cap + t) * quarter),
            ]
            placed += [
                (
                    f"bract_{i}",
                    "bract",
                    about_z(90 * i) * blade_on(self.tilt, 0, self.base),
                )
                for i in range(4)
            ]
            out += [(f"{name}_{n}", part, bloom * loc) for n, part, loc in placed]
        return out

    def assembly(self):
        solids = {n: part.solid(self.t) for n, part in self.parts.items()}
        whole = cq.Assembly(name="poinsettia")
        for name, part, loc in self.pieces():
            colour = cq.Color(COLOURS[self.parts[part].colour])
            whole.add(solids[part], name=name, loc=loc, color=colour)
        return whole


# --- laying the parts out on print beds and plywood sheets ------------------


def loops(shape):
    """The closed outlines of a flat shape, as arrays of points."""
    out = []
    for f in shape.Faces():
        for wire in [f.outerWire(), *f.innerWires()]:
            points = []
            for edge in wire:
                curved = edge.geomType() != "LINE"
                n = max(3, math.ceil(edge.Length() / 0.7)) if curved else 1
                steps = np.arange(n) / n
                if edge.wrapped.Orientation() == TopAbs_REVERSED:
                    steps = 1 - steps
                points += [q.toTuple()[:2] for q in edge.positions(steps)]
            out.append(np.array(points))
    return out


def footprint(shape, gap):
    """Cells of a 1 mm grid within `gap` of the shape, and the grid's corner.
    Holes count as full: what lies in one would drop out with it when it is cut."""
    pts = loops(shape)[0]
    low = np.floor(pts.min(axis=0)) - math.ceil(gap)
    size = (np.ceil(pts.max(axis=0)) - low + math.ceil(gap)).astype(int)
    cells = np.zeros(size, bool)
    middles = [np.arange(n) + 0.5 for n in size]
    for (x0, y0), (x1, y1) in zip(pts - low, np.roll(pts, -1, axis=0) - low):
        if x0 == x1:
            continue
        columns = (middles[0] >= min(x0, x1)) & (middles[0] < max(x0, x1))
        y = y0 + (middles[0][columns] - x0) * (y1 - y0) / (x1 - x0)
        cells[columns] ^= middles[1][None, :] < y[:, None]  # even-odd fill
    for x, y in np.unique(np.floor(pts - low).astype(int), axis=0):
        cells[x, y] = True
    n = math.ceil(gap)
    padded = np.pad(cells, n)
    grown = np.zeros_like(cells)
    for dx in range(-n, n + 1):
        for dy in range(-n, n + 1):
            if math.hypot(dx, dy) <= gap + 0.5:
                grown |= padded[
                    n + dx : n + dx + size[0],
                    n + dy : n + dy + size[1],
                ]
    return grown, low


def nest(items, width, height, gap, turns=(0, 90, 45, 135, 180, 270)):
    """Put the parts on as few sheets as it can: biggest first, each on the first
    sheet with room, as near its corner as it goes, and `gap` clear all round.
    `items` are (part, outline).
    Returns a list of sheets, each a list of (part, degrees, x, y)."""
    sheets, free = [], []
    masks = {}
    order = sorted(items, key=lambda item: -item[1].BoundingBox().DiagonalLength)
    for part, outline in order:
        if part.name not in masks:
            options = []
            for a in turns:
                cells, low = footprint(turn(outline, a), gap)
                if cells.shape[0] <= width and cells.shape[1] <= height:
                    options.append((a, cells, low))
            if not options:
                raise SystemExit(f"{part.name} does not fit {width:g} x {height:g} mm")
            masks[part.name] = options
        for i in range(len(sheets) + 1):
            if i == len(sheets):
                sheets.append([])
                free.append(np.zeros((int(width), int(height)), bool))
            taken, best = free[i], None
            spectrum = np.fft.rfft2(taken.astype(float))
            for a, cells, low in masks[part.name]:
                w, h = np.array(taken.shape) - cells.shape + 1
                if w < 1 or h < 1:
                    continue
                pad = np.zeros(taken.shape)
                pad[: cells.shape[0], : cells.shape[1]] = cells
                hits = np.fft.irfft2(
                    spectrum * np.conj(np.fft.rfft2(pad)), s=taken.shape
                )
                spots = np.argwhere(hits[:w, :h] < 0.5)
                if not len(spots):
                    continue
                far = (spots + cells.shape) @ (1, 1.001)
                k = far.argmin()
                if best is None or far[k] < best[0]:
                    best = far[k], a, cells, low, spots[k]
            if best:
                _, a, cells, low, (x, y) = best
                taken[x : x + cells.shape[0], y : y + cells.shape[1]] |= cells
                shift = np.array([x, y]) - low
                sheets[i].append((part, a, *map(float, shift)))
                break
    return sheets


def print_plates(kit, bed, gap=1.0):
    """{(colour, number): solids laid out on that plate}"""
    out = {}
    for colour in COLOURS:
        chosen = [part for part in kit.parts.values() if part.colour == colour]
        items = [(part, part.outline) for part in chosen for _ in range(part.count)]
        solids = {part.name: part.solid(kit.t) for part in chosen}
        for i, plate in enumerate(nest(items, bed, bed, gap), 1):
            out[colour, i] = cq.Compound.makeCompound(
                [move(turn(solids[q.name], a), x, y) for q, a, x, y in plate]
            )
    return out


def widened(outline, kerf):
    """The path for the middle of the beam, so the part comes out true to size."""
    if not kerf:
        return outline
    out = []
    for f in outline.Faces():
        outer = f.outerWire().offset2D(kerf / 2)
        inner = [w for hole in f.innerWires() for w in hole.offset2D(-kerf / 2)]
        out.append(cq.Face.makeFromWires(outer[0], inner))
    return cq.Compound.makeCompound(out)


def cut_sheets(kit, width, height, kerf, gap=2.0):
    """For each sheet: the paths to cut and the areas to engrave."""
    paths = {n: widened(part.outline, kerf) for n, part in kit.parts.items()}
    items = [(q, paths[q.name]) for q in kit.parts.values() for _ in range(q.count)]
    out = []
    for sheet in nest(items, width, height, gap):
        cut, engraved = [], []
        for part, a, x, y in sheet:
            cut.append(move(turn(paths[part.name], a), x, y))
            if part.engraving is not None:
                engraved.append(move(turn(part.marks, a), x, y))
        out.append((cut, engraved))
    return out


def write_svg(path, cut, engraved, width, height):
    """Red: cut the outlines. Blue: cut the holes, first. Black: engrave."""

    def d(points):
        moves = " L".join(f"{x:.3f} {height - y:.3f}" for x, y in points)
        return f"M{moves} Z"

    def line(points, colour):
        style = f'fill="none" stroke="{colour}" stroke-width="0.1"'
        return f'<path {style} d="{d(points)}"/>'

    fills = [
        f'<path fill="#000000" fill-rule="evenodd" d="{" ".join(map(d, loops(s)))}"/>'
        for s in engraved
    ]
    holes, outlines = [], []
    for s in cut:
        outer, *inner = loops(s)
        outlines.append(line(outer, "#ff0000"))
        holes += [line(q, "#0000ff") for q in inner]
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:g}mm"'
        f' height="{height:g}mm" viewBox="0 0 {width:g} {height:g}">\n'
        + "\n".join(
            f'<g id="{name}">\n' + "\n".join(group) + "\n</g>"
            for name, group in (
                ("engrave", fills),
                ("holes", holes),
                ("outlines", outlines),
            )
        )
        + "\n</svg>\n"
    )


def write_dxf(path, cut, engraved):
    """Lines and arcs, within 0.01 mm, on the layers CUT and ENGRAVE."""
    dxf = cq.exporters.DxfDocument(approx="arc", tolerance=0.01)
    for name, colour, shapes in (("CUT", 1, cut), ("ENGRAVE", 5, engraved)):
        dxf.add_layer(name, color=colour)
        dxf.add_shape(cq.Workplane().newObject(shapes), layer=name)
    dxf.document.saveas(path)


# --- command line -----------------------------------------------------------


def add_args(parser):
    """One --option per Poinsettia field."""
    for f in fields(Poinsettia):
        parser.add_argument(
            "--" + f.name.replace("_", "-"),
            type=type(f.default),
            default=f.default,
            help=f"{f.metadata['help']} (default {f.default:g})",
        )


def from_args(args):
    return Poinsettia(**{f.name: getattr(args, f.name) for f in fields(Poinsettia)})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_args(parser)
    parser.add_argument(
        "--bed", type=float, default=180.0, help="print bed, each way (default 180)"
    )
    parser.add_argument(
        "--sheet",
        type=float,
        nargs=2,
        default=(420.0, 297.0),
        metavar=("WIDTH", "HEIGHT"),
        help="plywood sheet (default 420 297, A3)",
    )
    parser.add_argument(
        "--kerf",
        type=float,
        default=0.15,
        help="width the laser burns away; 0 if its software offsets it (default 0.15)",
    )
    parser.add_argument(
        "-o", "--out", default="build", help="output folder (default build)"
    )
    parser.add_argument("--no-print", action="store_true", help="skip the STL plates")
    parser.add_argument("--no-cut", action="store_true", help="skip the cut sheets")
    args = parser.parse_args()
    kit = from_args(args)
    out = Path(__file__).parent / args.out
    out.mkdir(parents=True, exist_ok=True)

    whole = kit.assembly()
    whole.export(str(out / "poinsettia.step"))
    bb = whole.toCompound().BoundingBox()
    counts = Counter(part for _, part, _ in kit.pieces())
    print(
        f"{sum(counts.values())} pieces from {len(counts)} outlines, assembled"
        f" {bb.xlen:.0f} x {bb.ylen:.0f} x {bb.zlen:.0f} mm"
    )
    for name, part in kit.parts.items():
        assert counts[name] == part.count, name
        faces = part.outline.Faces()
        if len(faces) != 1 or not part.outline.isValid():
            print(f"warning: {name} is not one sound piece: {len(faces)} faces")
    volume = sum(q.count * q.solid(kit.t).Volume() for q in kit.parts.values())
    print(f"{volume / 1000:.0f} cm3 of sheet, {volume * 1.24e-3:.0f} g if solid PLA")

    if not args.no_print:
        for (colour, i), plate in print_plates(kit, args.bed).items():
            stl = out / f"print_{colour}_{i}.stl"
            cq.exporters.export(
                cq.Workplane(plate), str(stl), tolerance=0.02, angularTolerance=0.1
            )
            print(f"{stl.name}: {len(plate.Solids())} pieces")
    if not args.no_cut:
        for i, (cut, engraved) in enumerate(cut_sheets(kit, *args.sheet, args.kerf), 1):
            write_svg(out / f"cut_{i}.svg", cut, engraved, *args.sheet)
            write_dxf(out / f"cut_{i}.dxf", cut, engraved)
            print(f"cut_{i}.svg/.dxf: {len(cut)} pieces")


if __name__ == "__main__":
    main()
elif "show_object" in globals():  # CQ-editor
    show_object(Poinsettia().assembly())  # noqa: F821
