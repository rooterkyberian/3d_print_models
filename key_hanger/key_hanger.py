"""Wall key hanger with a shelf above the hooks, mm. Parametric CadQuery model.

Usage: python key_hanger.py [--width 170] [--hooks 5] [-o NAME] ...
       python key_hanger.py --help   lists every parameter.

Printed on its back: the back plate lies on the bed and everything else rises
from it. The shelf floor and the hook stems are then upright walls, the shelf's
lip stands at 60 degrees to the bed and the hook tips at 45, so nothing needs
supports. The defaults fit a Prusa MINI (180 x 180 x 180 mm).
Skeletonized: the plate is a frame of posts under the hooks and a rail behind
the shelf, with windows between them, and the shelf floor has lens-shaped
slots. Their ends are roofs as printed, so they rise at least as steeply as the
lip, up to a small round at the tip.
Axes in the model: X along the wall, Y out of the wall, Z up. The back of the
plate is at Y=0, its bottom edge at Z=0. The exported STL and STEP are turned
onto the back, ready to print: the model's Y is up.
"""

import argparse
import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field, fields
from pathlib import Path

import cadquery as cq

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
    frame: float = p(4.0, "width of the plate's outer frame; 0: a solid plate")
    rim: float = p(
        2.0,
        "plate kept around the hooks and the screw heads, and above and below"
        " the shelf's roots",
    )
    r_window: float = p(4.0, "corner radius of the plate's windows")
    slot: float = p(
        8.0, "width of the lens-shaped slots in the shelf floor; 0: no slots"
    )
    slat: float = p(6.0, "width of the floor between the slots, at the narrowest")
    r_slot: float = p(1.5, "radius of the slots' tips")
    r_corner: float = p(4.0, "radius of the plate's top corners")
    r_root: float = p(6.0, "radius under the shelf, where it meets the plate")
    r_inner: float = p(3.0, "radius of the inside corners of the shelf")
    chamfer: float = p(0.5, "chamfer on the sharp edges")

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
    """Side profile of the plate and the shelf, between the shelf's ends."""
    t, half = h.plate, h.wall / 2
    d, n = h.lip_dir(), h.lip_out()
    foot = (t + h.depth, h.floor)  # where the lip's inner face meets the floor
    outer = (foot[0] + h.wall * n[0], foot[1] + h.wall * n[1])
    knee = on_line(outer, d, h.underside)
    inner_end, outer_end = h.lip_ends()
    return [
        ((0, 0), 0),
        ((t, 0), 0),
        ((t, h.underside), h.r_root),
        (knee, h.r_inner),
        (outer_end, half),
        (inner_end, half),
        (foot, h.r_inner),
        ((t, h.floor), h.r_inner),
        ((t, h.height), 0),
        ((0, h.height), 0),
    ]


def end_wall(h):
    """Side profile of a shelf end: the space between the plate, the floor and
    the lip, reaching into each to overlap them. It follows the lip's middle up
    to its end and stays inside the lip's rounded end."""
    t = h.plate
    d, n = h.lip_dir(), h.lip_out()
    foot = (t + h.depth, h.floor)
    mid = (foot[0] + h.wall / 2 * n[0], foot[1] + h.wall / 2 * n[1])
    inner_end, _ = h.lip_ends()
    top = inner_end[1] + h.wall / 2 * n[1]
    low = h.floor - h.shelf / 2
    return [
        ((t - 1, low), 0),
        (on_line(mid, d, low), 0),
        (on_line(mid, d, top), 0),
        ((t - 1, top), 0),
    ]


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
    z = h.height - h.screw_drop
    sink = (h.head - h.screw) / 2
    out = []
    xs = hook_xs(h)
    for x in (xs[0], xs[-1]):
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


def window(x0, x1, z0, z1, r):
    """Rounded rectangle through the plate, or None when too small to bother."""
    w, t = x1 - x0, z1 - z0
    if min(w, t) < 8:
        return None
    r = min(r, w / 2 - 0.5, t / 2 - 0.5)
    pts = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    face = cq.Face.makeFromWires(
        rounded([(q, r) for q in pts], lambda q: cq.Vector(q[0], -1, q[1]))
    )
    return cq.Solid.extrudeLinear(face, cq.Vector(0, 50, 0))


def windows(h):
    """The plate's windows: between the posts under the hooks, below the
    shelf's root and above it, inside the frame. The posts are wide enough
    for the hooks and the screw heads, with rim to spare."""
    post = max(h.hook_width, h.head if h.screw else 0) + 2 * h.rim
    edges = [h.frame]
    for x in hook_xs(h):
        edges += [x - post / 2, x + post / 2]
    edges.append(h.width - h.frame)
    bands = [
        (h.frame, h.underside - h.r_root - h.rim),
        (h.floor + h.r_inner + h.rim, h.height - h.frame),
    ]
    out = []
    for x0, x1 in zip(edges[::2], edges[1::2]):
        for z0, z1 in bands:
            w = window(x0, x1, z0, z1, h.r_window)
            if w:
                out.append(w)
    return out


def lens(x, lo, hi, width, r):
    """Outline of a lens from lo to hi along Y, centred on x: two circular
    arcs bulging width/2 to either side, their tips rounded by r. Returns the
    outline as (start, mid, end) arcs, and the side arcs' slope where they
    meet the tip rounds, in degrees from the X axis."""
    a, half, y = width / 2, (hi - lo) / 2, (lo + hi) / 2
    if not 0 < r < a:
        raise ValueError("the slots' tip radius must be under half their width")
    # Side arc radius for tips that, once rounded, end exactly at lo and hi.
    big = ((half - r) ** 2 + a * a - r * r) / (2 * (a - r))
    d = big - a  # each side arc's centre lies d off the axis, opposite it
    f = half - r  # the tip rounds' centres lie f off the middle

    def touch(side, tip):
        """Where the side arc (+1 right, -1 left) meets the tip round
        (+1 top, -1 bottom)."""
        c = (x - side * d, y)
        k = big / (big - r)
        return (c[0] + (x - c[0]) * k, c[1] + tip * f * k)

    arcs = [
        (touch(1, -1), (x + a, y), touch(1, 1)),
        (touch(1, 1), (x, hi), touch(-1, 1)),
        (touch(-1, 1), (x - a, y), touch(-1, -1)),
        (touch(-1, -1), (x, lo), touch(1, -1)),
    ]
    return arcs, math.degrees(math.atan2(d, f))


def slots(h):
    """Lens-shaped slots through the shelf floor, front to back, clear of the
    rounds at its root and at the lip. As printed, the far end of each is a
    roof: its arcs must be at least as steep as the lip, which leaves only the
    small tip round to bridge."""
    lo = h.plate + h.r_root + h.rim
    hi = h.plate + h.depth - h.r_inner - h.rim
    span = h.width - 2 * (h.wall + h.rim)
    pitch = h.slot + h.slat
    n = int((span + h.slat) // pitch)
    x0 = (h.width - (n * pitch - h.slat)) / 2 + h.slot / 2
    z = h.underside - 1
    out = []
    for i in range(n):
        arcs, slope = lens(x0 + i * pitch, lo, hi, h.slot, h.r_slot)
        if slope < h.lip_angle:
            raise ValueError(
                f"the slots' ends rise at {slope:.0f} deg, less than the lip:"
                " make them narrower or the shelf deeper"
            )
        wire = cq.Wire.assembleEdges(
            [
                cq.Edge.makeThreePointArc(*(cq.Vector(*q, z) for q in arc))
                for arc in arcs
            ]
        )
        face = cq.Face.makeFromWires(wire)
        out.append(cq.Solid.extrudeLinear(face, cq.Vector(0, 0, h.shelf + 2)))
    return out


def convex_creases(solid):
    """Sharp convex edges of solid. Seams where a round meets a flat are
    smooth, and concave edges would gain material, so both are left out."""
    out = []
    for e in solid.Edges():
        mid = e.positionAt(0.5)
        faces = e.ancestors(solid, "Face").Faces()
        if len(faces) != 2:  # a seam within one face, as on a cylinder
            continue
        na, nb = (f.normalAt(mid) for f in faces)
        if na.dot(nb) > 1 - 1e-6:
            continue
        if not solid.isInside(mid + (na - nb) * 0.05, 1e-4):
            out.append(e)
    return out


def chamfered(solid, c, y_min=None):
    """solid with its convex creases chamfered by c; with y_min, only those
    reaching in front of it."""
    edges = convex_creases(solid)
    if y_min is not None:
        edges = [e for e in edges if e.BoundingBox().ymax > y_min + 1e-3]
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
    body = prism(section(h), 0, h.width)
    for x in (0, h.width - h.wall):
        body = body.fuse(prism(end_wall(h), x, h.wall))
    body = body.clean()
    if h.r_corner:
        body = cq.Workplane().add(body).edges("|Y").edges(">Z").fillet(h.r_corner)
        body = body.val()
    tools = windows(h) if h.frame else []
    if h.slot:
        tools += slots(h)
    if tools:
        body = body.cut(*tools)
    body = chamfered(body.clean(), h.chamfer)
    if h.screw:
        # After the chamfer: the countersink is a chamfer already, and in a
        # 3 mm plate the bore under it is too short for one at each end.
        body = body.cut(*screw_holes(h))
    for x in hook_xs(h):
        # Edges in the plate face or inside it stay sharp: they disappear in
        # the plate.
        hook = prism(hook_outline(h), x - h.hook_width / 2, h.hook_width)
        hook = chamfered(hook, h.chamfer, y_min=h.plate)
        body = body.fuse(hook)
    return cq.Workplane().add(body.clean())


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
            "--camera=0,0,0,60,0,215,0",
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
    bb = body.val().BoundingBox()
    size = (bb.xlen, bb.ylen, bb.zlen)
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
