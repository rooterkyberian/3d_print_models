#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["cadquery", "manifold3d", "numpy", "scikit-image", "scipy", "trimesh"]
# ///
"""Over-the-door hook sculpted like a cast-iron anchor, mm.

Usage: uv run anchor_door_hook.py [--door 14] [--strap 2.5] ...
       uv run anchor_door_hook.py --help   lists every parameter.

Two parts, no glue or screws. The strap goes over the door; the anchor drops
onto two upturned fingers on it, which hides the strap in the back of the shank.
The anchor's arms are the two hooks. Both parts print without supports: the
strap on its side, the anchor on its back, with the arms rising at 45 degrees.
The anchor is organic, so it is a distance field turned into a mesh; the strap
is a CadQuery solid.
Axes in the model: X along the door, Y out of the door, Z up. The door's front
face is at Y=0 and its top edge at Z=0.
"""

import argparse
from dataclasses import dataclass, field, fields
from math import radians
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
from manifold3d import Manifold, Mesh
from scipy.ndimage import gaussian_filter
from skimage.measure import marching_cubes


def p(default, doc):
    return field(default=default, metadata={"help": doc})


@dataclass(frozen=True)
class Hook:
    door: float = p(14.0, "door thickness where the strap goes over it")
    door_play: float = p(0.5, "extra room for the door")
    strap: float = p(2.5, "strap thickness over and behind the door")
    lip: float = p(15.0, "how far the strap reaches down behind the door")
    width: float = p(20.0, "strap width along the door; the shank follows it")
    fit: float = p(0.3, "clearance around the strap, each side")
    grid: float = p(0.4, "grid size of the anchor's mesh; 0.8 is a quick draft")


LEG = 5.0  # strap thickness in front of the door
TONGUE = 4.0  # thickness of the anchor's tongues behind the fingers
FINGER = 3.0
ENGAGE = 13.0  # height of the fingers
SEATS = (-30.0, -90.0)  # where the anchor's tongues rest on the strap
RELIEF = 1.6  # radius in the strap's inner corner, against cracking
ROOT = 1.0  # rounds at the roots of the fingers, against cracking

CROWN = -115.0  # middle of the crown
SHANK_DEPTH = 18.0
ARM_R, ARM_FROM, ARM_TO = 47.0, 8.0, 74.0  # the arms' arc, seen from the front
RING_Z, RING_R, RING_T = 18.0, 13.7, 4.35  # centre, radius, half thickness
STOCK_Z, STOCK_HALF = -19.0, 37.0


def smooth_min(a, b, k):
    """Union of two distance fields, blended over about k."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def round_cone(at, a, b, ra, rb):
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    t = np.clip(sum((q - o) * e for q, o, e in zip(at, a, d)) / d.dot(d), 0, 1)
    gap = sum((q - o - t * e) ** 2 for q, o, e in zip(at, a, d))
    return np.sqrt(gap) - (ra + (rb - ra) * t)


def arm_and_fluke(at):
    x, y, z = at
    s = np.linspace(0, 1, 34)
    angle = np.radians(ARM_FROM + (ARM_TO - ARM_FROM) * s)
    run = ARM_R * (angle - angle[0])
    r = 9.5 - 3.3 * s
    # The root rests on the door, then the arm eases into a 45 degree climb.
    climb = np.maximum(0, run - 13)
    climb = np.where(climb < 8, climb**2 / 16, climb - 4)
    path = np.c_[
        ARM_R * np.sin(angle), climb + r, CROWN + 4 + ARM_R * (1 - np.cos(angle))
    ]
    arm = np.full_like(x, 99)
    for i in range(len(s) - 1):
        arm = np.minimum(arm, round_cone(at, path[i], path[i + 1], r[i], r[i + 1]))
    root = np.full_like(x, 99)  # solid down to the door
    for (px, py, pz), pr in zip(path[:14], r):
        post = np.sqrt((x - px) ** 2 + (z - pz) ** 2) - 0.78 * pr
        root = np.minimum(root, np.maximum(post, y - py))
    arm = smooth_min(arm, root, 2.5)

    # Fluke: a flat spearhead along the arm, with a ridge and a blunt tip.
    along = path[-1] - path[-2]
    along /= np.linalg.norm(along)
    side = np.cross(along, [0, 1, 0])
    side /= np.linalg.norm(side)
    t, u, v = (
        sum((q - o) * e for q, o, e in zip(at, path[-1], axis))
        for axis in (along, side, np.cross(side, along))
    )
    wide = np.interp(t, [-7, -1, 4, 12, 20, 27], [4.5, 9, 11, 9.2, 6.2, 3.4])
    thick = np.interp(t, [-7, 0, 8, 20, 27], [4.6, 6.2, 6, 4.8, 3.4])
    a, b, least = np.abs(u) / wide, np.abs(v) / thick, np.minimum(wide, thick)
    fluke = (0.36 * (np.hypot(a, b) - 1) + 0.385 * (a + b - 1)) * least
    fluke = np.maximum(fluke, np.maximum(-7 - t, t - 27))
    tip = np.sqrt((t - 25) ** 2 + u * u + v * v) - 3
    return arm, smooth_min(fluke, tip, 1.5)


def barrel(at, r, start, end):
    """Round bar along the door, with a foot under it so it prints on the bed."""
    x, y, z = at
    dz = np.abs(z - STOCK_Z)
    bar = np.hypot(y - 7, dz) - r
    foot = np.maximum(dz - 0.68 * r, y - 7)
    return np.maximum(np.minimum(bar, foot), np.maximum(start - x, x - end))


def sculpture(h: Hook, at):
    """The anchor's outside, for x >= 0."""
    x, y, z = at
    half = h.width / 2 + 2.3 + 1.6 * np.clip((-z - 10) / 100, 0, 1)
    bevel = (x + y - half - 12.5) / 1.414
    ends = np.maximum(z - 4.5, CROWN + 8 - z)
    shank = np.maximum.reduce([x - half, y - SHANK_DEPTH, bevel, ends])
    arm, fluke = arm_and_fluke(at)

    tip = np.minimum(
        round_cone(at, (0, 8.5, CROWN + 8), (0, 6.5, CROWN - 8), 14.5, 8),
        round_cone(at, (0, 6.5, CROWN - 8), (0, 3.2, CROWN - 20), 8, 2.6),
    )
    levels = [CROWN - 20, CROWN - 8, CROWN + 8]
    foot = np.maximum(
        x - np.interp(z, levels, [2, 6.6, 12]), y - np.interp(z, levels[:2], [3, 6.5])
    )
    foot = np.maximum(foot, np.maximum(levels[0] - z, z - levels[2]))
    body = smooth_min(shank, arm, 7)
    body = smooth_min(body, np.minimum(tip, foot), 9)
    body = smooth_min(body, fluke, 1.5)

    stock = barrel(at, 7.6 - 1.3 * np.clip(x / 36, 0, 1), 0, STOCK_HALF)
    stock = np.minimum(stock, barrel(at, 8.6, 25, 30.5))
    body = smooth_min(body, stock, 2)

    rim = np.hypot(x, z - RING_Z) - RING_R
    ring = np.hypot(rim, np.maximum(y - 8, 0)) - RING_T
    head = np.sqrt(x**2 + (z - 0.5) ** 2 + (1.1 * np.maximum(y - 9, 0)) ** 2) - 10.5
    return smooth_min(body, smooth_min(ring, head, 2.5), 2)


def box(at, half, y0, y1, z0, z1):
    x, y, z = at
    return np.maximum.reduce([x - half, y0 - y, y - y1, z0 - z, z - z1])


def anchor(h: Hook):
    """The anchor where it hangs on the door, as a mesh."""
    g = h.grid
    axes = (
        np.arange(g / 2, 62, g),
        np.arange(-2.3 * g, 70, g),
        np.arange(CROWN - 26, RING_Z + 22, g),
    )
    at = np.meshgrid(*(a.astype(np.float32) for a in axes), indexing="ij")
    body = sculpture(h, at)
    # Softens the edges like a casting; mirrored, so the middle stays smooth.
    body = np.concatenate([body[::-1], body])
    body = gaussian_filter(body, 0.5 / g)[len(axes[0]) :]

    half = h.width / 2 + h.fit
    channel = LEG + h.fit
    pocket = channel + TONGUE
    deep = pocket + FINGER + 2 * h.fit
    cuts = [box(at, half, -9, channel, SEATS[1] - FINGER - ENGAGE - 2, h.strap + h.fit)]
    for z in SEATS:
        # A window the finger enters by, and above it a pocket behind a tongue.
        cuts.append(box(at, half, -9, deep, z - FINGER - ENGAGE - 4, z))
        cuts.append(box(at, half, pocket, deep, z - 1, z + ENGAGE + 0.7))
        # The tongue's lower edges clear the rounds beside the finger.
        edge = np.minimum(at[1] - channel, pocket - at[1]) + at[2] - z - ROOT - 0.3
        around = box(at, half, channel - 1, pocket + 1, z - 1, z + TONGUE)
        cuts.append(np.maximum(edge / 1.414, around))
    for cut in cuts:
        body = np.maximum(body, -cut)
    body = np.maximum(body, -at[1])  # flat against the door

    body = np.concatenate([body[::-1], body])
    # No surface exactly through a grid point: that would make empty triangles.
    body = np.where(np.abs(body) < 0.02 * g, 0.02 * g, body)
    v, f, _, _ = marching_cubes(body, 0, spacing=(g, g, g))
    v += [-axes[0][-1], axes[1][0], axes[2][0]]
    # Merge the flat areas' triangles; unlike decimation this stays watertight.
    solid = Manifold(Mesh(v.astype(np.float32), f.astype(np.uint32)))
    if solid.volume() <= 0:
        raise ValueError(f"the anchor's mesh is not a solid: {solid.status()}")
    mesh = solid.simplify(0.01).to_mesh()
    return trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts)


def strap(h: Hook):
    """The strap where it hangs on the door, as a solid."""
    back = -(h.door + h.door_play)
    s = h.strap
    out = LEG + 2 * h.fit + TONGUE  # inner face of a finger
    outline = [(back - s, -h.lip), (back - s, s), (LEG, s)]
    for z in SEATS:
        outline += [
            (LEG, z),
            (out, z),
            (out, z + ENGAGE),
            (out + FINGER, z + ENGAGE),
            (out + FINGER, z - FINGER),
            (LEG, z - FINGER),
        ]
    outline[-1] = (0, SEATS[-1] - FINGER)  # the leg ends flush with the last finger
    outline += [(0, 0), (back, 0), (back, -h.lip)]
    body = cq.Workplane("YZ").polyline(outline).close().extrude(h.width / 2, both=True)
    rounds = [((LEG, s), 2), ((back - s, s), 1.5), ((LEG, SEATS[0] - FINGER), 2.5)]
    for z in SEATS:
        rounds += [
            ((out + FINGER, z - FINGER), 2),
            ((out, z + ENGAGE), 0.8),
            ((out + FINGER, z + ENGAGE), 0.8),
            ((LEG, z), ROOT),
            ((out, z), ROOT),
        ]
    for (y, z), r in rounds:
        edge = cq.selectors.NearestToPointSelector((0, y, z))
        body = body.edges("|X").edges(edge).fillet(r)
    # The inner corner carries the most stress, so it is round, not sharp: the
    # cut meets the strap's underside smoothly and clears the door's edge.
    relief = cq.Workplane("YZ").center(0, -RELIEF).circle(RELIEF)
    return body.cut(relief.extrude(h.width, both=True))


def as_printed(h: Hook):
    """Strap on its side, anchor on its back, both on Z=0."""
    s = strap(h).rotate((0, 0, 0), (0, 1, 0), 90).translate((0, 0, h.width / 2))
    a = anchor(h)
    a.apply_transform(trimesh.transformations.rotation_matrix(radians(90), [1, 0, 0]))
    a.apply_translation([0, 0, -a.bounds[0][2]])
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
    out = Path(__file__).parent
    s, a = as_printed(h)
    path = str(out / "anchor_door_hook_strap")
    cq.exporters.export(s, path + ".step")
    cq.exporters.export(s, path + ".stl", tolerance=0.02, angularTolerance=0.1)
    a.export(out / "anchor_door_hook_anchor.stl")
    b = s.val().BoundingBox()
    print(
        f"strap: {b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm as printed,"
        f" {s.val().Volume() / 1000:.1f} cm3, valid={s.val().isValid()}"
    )
    print(
        "anchor: {:.1f} x {:.1f} x {:.1f} mm as printed,".format(*a.extents),
        f"{a.volume / 1000:.1f} cm3, watertight={a.is_watertight},"
        f" pieces={a.body_count}, faces={len(a.faces)}",
    )


if __name__ == "__main__":
    main()
