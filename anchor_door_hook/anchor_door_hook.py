"""Over-the-door hook shaped like an anchor, mm. Parametric CadQuery model.

Usage: python anchor_door_hook.py [--door 14] [--strap 2.5] ...
       python anchor_door_hook.py --help   lists every parameter.

Two parts, no glue or screws. The strap goes over the door, and only its thin
part passes between the door and the frame. The anchor drops onto two upturned
fingers on the strap; its arms are the two prongs. Each part prints flat
without supports: the strap on its side, so its layers follow the bend, and the
anchor face down.
Axes in the model: X along the door, Y into the door, Z up. The door's front
face is at Y=0 and its top edge at Z=0, so the anchor is at negative Y.
"""

import argparse
from dataclasses import dataclass, field, fields
from math import cos, hypot, radians, sin
from pathlib import Path

import cadquery as cq


def p(default, doc):
    return field(default=default, metadata={"help": doc})


@dataclass(frozen=True)
class Hook:
    door: float = p(14.0, "door thickness where the strap goes over it")
    door_play: float = p(0.5, "extra room for the door")
    strap: float = p(2.5, "strap thickness over and behind the door")
    lip: float = p(18.0, "how far the strap reaches down behind the door")
    width: float = p(22.0, "strap width along the door")
    leg: float = p(6.0, "strap thickness in front of the door")
    relief: float = p(1.6, "radius cut into the strap's inner corner, against cracking")
    drop: float = p(14.0, "door top down to the top of the anchor's ring")
    plate: float = p(8.0, "anchor thickness")
    gap: float = p(15.0, "room between the door and the anchor's arms")
    finger: float = p(3.5, "thickness of the fingers that carry the anchor")
    engage: float = p(10.0, "height of the fingers")
    wall: float = p(4.0, "wall around the anchor's sockets")
    soft: float = p(1.5, "how far the anchor's edges are rounded off")
    fit: float = p(0.3, "clearance around the fingers, each side")


# Anchor outline: X across, Z up from the bottom of the crown.
HEIGHT = 136.0  # to the top of the ring
SEATS = (5.0, 84.0)  # where the anchor rests on the fingers
RING, RING_HOLE = 14.0, 7.5  # radii
STOCK_Z, STOCK_HALF, STOCK_R = 91.0, 33.0, 5.5
ARM_OUT, ARM_IN, CROWN = 60.0, 52.0, 14.0  # arc radii, thickness at the middle
ROOT = 1.2  # rounds at the roots of the fingers, against cracking
ARM_ANGLE = 68.0  # how far the arms sweep up from the bottom


def slab(points, thick):
    """Outline in XZ, extruded from Y=0 towards the viewer (-Y)."""
    return cq.Workplane("XZ").polyline(points).close().extrude(thick)


def disc(x, z, r, thick):
    return cq.Workplane("XZ").center(x, z).circle(r).extrude(thick)


def arms(t):
    crescent = disc(0, ARM_OUT, ARM_OUT, t).cut(disc(0, CROWN + ARM_IN, ARM_IN, t))
    a, far = radians(ARM_ANGLE), 3 * ARM_OUT
    side = (far * sin(a), ARM_OUT - far * cos(a))
    wedge = slab(
        [(0, ARM_OUT), side, (side[0], -far), (-side[0], -far), (-side[0], side[1])], t
    )
    return crescent.intersect(wedge)


def fluke(t, side):
    """Arrowhead on the end of an arm, pointing along it."""
    a = radians(ARM_ANGLE)
    r = ARM_OUT - 3.0
    x, z = r * sin(a), ARM_OUT - r * cos(a)
    along, out = (cos(a), sin(a)), (sin(a), -cos(a))
    shape = [(-8, -12), (18, 0), (-8, 10), (-5, 0)]
    points = [
        (side * (x + u * along[0] + v * out[0]), z + u * along[1] + v * out[1])
        for u, v in shape
    ]
    return slab(points, t).edges("|Y").fillet(2.5)


def round_corners(body, r):
    """Fillet the outline's sharp corners; smooth joints are left alone, as
    edge rounds only run cleanly along an outline without sharp corners."""
    sharp = []
    for e in body.edges("|Y").vals():
        at = e.Center()
        faces = [f for f in body.faces().vals() if any(e.isSame(x) for x in f.Edges())]
        n = [f.normalAt(at) for f in faces]  # one only on the ring hole's seam
        if len(n) == 2 and abs(n[0].dot(n[1])) < 0.99:
            sharp.append(e)
    return body.newObject(sharp).fillet(r).clean()


def anchor(h: Hook):
    """The anchor, its back face at Y=0 and its crown at Z=0."""
    t = h.plate
    top, foot = h.width / 2 - 0.5, h.width / 2 + 5.5  # hides the strap behind it
    neck = HEIGHT - RING
    shank = slab([(-foot, 6), (foot, 6), (top, neck), (-top, neck)], t)
    body = arms(t).union(shank)
    # rounds where the arms meet the shank: loops settle there
    body = body.edges("|Y")
    body = body.edges(
        cq.selectors.BoxSelector((-foot - 5, -99, 10), (foot + 5, 99, 20))
    ).fillet(5)
    for side in (-1, 1):
        body = body.union(fluke(t, side))
        body = body.union(disc(side * STOCK_HALF, STOCK_Z, STOCK_R + 2, t))
    stock = cq.Workplane("XZ").center(0, STOCK_Z)
    body = body.union(stock.rect(2 * STOCK_HALF, 2 * STOCK_R).extrude(t))
    # a hub wide enough that nothing of the socket behind it overhangs
    hub = hypot(h.width / 2 + h.fit + h.wall, (h.engage + 1 + h.wall) / 2) + 1.5
    body = body.union(disc(0, STOCK_Z, hub, t))
    body = body.union(disc(0, HEIGHT - RING, RING, t))
    body = body.cut(disc(0, HEIGHT - RING, RING_HOLE, t))
    body = round_corners(body.clean(), 3.0)
    # soft edges for fabric: chamfered on the bed side, rounded on the other
    body = body.faces("<Y").chamfer(h.soft).faces(">Y").edges().fillet(h.soft)

    depth = h.gap - h.leg - h.fit  # from the anchor's back to the strap
    half = h.width / 2 + h.fit
    for z in SEATS:
        block = (
            cq.Workplane("XY", origin=(0, 0, z))
            .rect(2 * (half + h.wall), 2 * depth)
            .extrude(h.engage + 1 + h.wall)
            .intersect(cq.Workplane("XY").box(99, depth, 999, (True, False, True)))
            .edges("|Y")
            .fillet(1.5)
        )
        slot = cq.Workplane("XY", origin=(0, depth - h.wall, z - 1)).rect(
            2 * half, 2 * (h.finger + 2 * h.fit)
        )
        slot = slot.extrude(h.engage + 2).intersect(
            cq.Workplane("XY").box(99, depth - h.wall, 999, (True, False, True))
        )
        block = block.cut(slot)
        for y in (depth, depth - h.wall):  # clears the rounds beside the fingers
            edge = cq.selectors.NearestToPointSelector((0, y, z))
            block = block.edges("|X").edges(edge).chamfer(ROOT + 0.2)
        body = body.union(block)
    return body


def strap(h: Hook):
    """Profile (distance in front of the door, Z), extruded along the door."""
    back = -(h.door + h.door_play)
    crown = -(h.drop + HEIGHT)
    s, f = h.strap, h.leg
    out = f + h.fit + h.wall + h.fit  # inner face of a finger
    front = [(f, s)]
    for z in sorted(SEATS, reverse=True):
        z += crown
        front += [
            (f, z),
            (out, z),
            (out, z + h.engage),
            (out + h.finger, z + h.engage),
            (out + h.finger, z - h.finger),
            (f, z - h.finger),
        ]
    end = crown + SEATS[0] - h.finger
    outline = [(back - s, -h.lip), (back - s, s), *front, (0, end), (0, 0)]
    outline += [(back, 0), (back, -h.lip)]
    body = slab_yz(outline, h.width)

    def edge(d, z):
        return cq.selectors.NearestToPointSelector((0, -d, z))

    body = body.edges("|X").edges(edge(f, s)).fillet(2.0)
    body = body.edges("|X").edges(edge(back - s, s)).fillet(1.5)
    for z in SEATS:
        z += crown
        for point, r in (
            ((out + h.finger, z - h.finger), 2.0),
            ((out, z + h.engage), 1.0),
            ((out + h.finger, z + h.engage), 1.0),
            ((f, z), ROOT),
            ((out, z), ROOT),
            # the lower finger is flush with the strap's end
            *([((f, z - h.finger), 3.0)] if z - h.finger > end + 1 else []),
        ):
            body = body.edges("|X").edges(edge(*point)).fillet(r)
    # The inner corner carries the most stress, so it is round, not sharp: the
    # cut meets the strap's underside smoothly and clears the door's edge.
    relief = cq.Workplane("YZ").center(0, -h.relief).circle(h.relief)
    body = body.cut(relief.extrude(h.width, both=True))
    return body


def slab_yz(points, width):
    points = [(-d, z) for d, z in points]
    return cq.Workplane("YZ").polyline(points).close().extrude(width / 2, both=True)


def assembled(h: Hook):
    """Both parts where they sit on the door."""
    return strap(h), anchor(h).translate((0, -h.gap, -(h.drop + HEIGHT)))


def as_printed(h: Hook):
    """Strap on its side, anchor face down, both on Z=0."""
    s = strap(h).rotate((0, 0, 0), (0, 1, 0), 90).translate((0, 0, h.width / 2))
    a = anchor(h).rotate((0, 0, 0), (1, 0, 0), 90).translate((0, 0, h.plate))
    return s, a


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for f in fields(Hook):
        parser.add_argument(
            "--" + f.name.replace("_", "-"),
            type=float,
            default=f.default,
            help=f"{f.metadata['help']} (default {f.default:g})",
        )
    h = Hook(**vars(parser.parse_args()))
    need = h.leg + h.wall + h.finger + 3 * h.fit
    if h.gap < need:
        parser.error(f"--gap must be at least {need:g}, or the fingers hit the anchor")
    out = Path(__file__).parent
    for name, part in zip(("strap", "anchor"), as_printed(h)):
        path = str(out / f"anchor_door_hook_{name}")
        cq.exporters.export(part, path + ".step")
        cq.exporters.export(part, path + ".stl", tolerance=0.02, angularTolerance=0.1)
        b, solid = part.val().BoundingBox(), part.val()
        print(
            f"{name}: {b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm as printed,"
            f" {solid.Volume() / 1000:.1f} cm3, valid={solid.isValid()},"
            f" solids={part.solids().size()}, bed z={b.zmin:.2f}"
        )


if __name__ == "__main__":
    main()
elif "show_object" in globals():  # CQ-editor
    for solid in assembled(Hook()):
        show_object(solid)  # noqa: F821
