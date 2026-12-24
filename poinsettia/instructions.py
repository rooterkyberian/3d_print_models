"""Pictures for the README: the parts, every assembly step and the finished plant.

Usage: python instructions.py [the sizes poinsettia.py takes] [-o steps]

Rendered off screen with VTK, which comes with CadQuery, and saved with Pillow. In a step's picture the
parts it adds are in colour and pulled out along the way they go in, with a line
to where they end up. What is already built is pale.
"""

import argparse
import math
from functools import cache
from pathlib import Path

import numpy as np
import vtk
from PIL import Image
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

from poinsettia import COLOURS, add_args, from_args, loops

SIZE = (1100, 900)
# Where the line to a part's place starts: its joint, in the flat part's own XY
JOINTS = {"pot_rib": (33, 35), "bract": (12, 0), "stem_leaf": (12, 0)}
INK = (0.13, 0.13, 0.13)
UP = np.array([0.0, 0.0, 1.0])


def rgb(colour, pale=0.0):
    c = np.array([int(COLOURS[colour][i : i + 2], 16) for i in (1, 3, 5)]) / 255
    return tuple(c + (1 - c) * pale)


def matrix(loc):
    trsf = loc.wrapped.Transformation()
    return np.array([[trsf.Value(r, c) for c in range(1, 5)] for r in range(1, 4)])


class Scene:
    def __init__(self, kit):
        self.kit = kit
        self.places = {name: (part, matrix(loc)) for name, part, loc in kit.pieces()}
        self.mesh = cache(self.mesh)
        self.clear()

    def clear(self):
        self.renderer = vtk.vtkRenderer()
        self.renderer.SetBackground(1, 1, 1)

    def mesh(self, part):
        """Corners and triangles of a part, and the lines drawn on it."""
        flat, t = self.kit.parts[part], self.kit.t
        corners, triangles = flat.solid(t).tessellate(0.03, 0.2)
        lines = []
        for loop in loops(flat.outline):
            closed = np.vstack([loop, loop[:1]])
            lines += [
                np.column_stack([closed, np.full(len(closed), z)]) for z in (0, t)
            ]
            # Upright edges, only at real corners
            d = np.diff(np.vstack([loop[-1:], closed]), axis=0)
            angle = np.arctan2(d[:, 1], d[:, 0])
            bend = np.abs((np.diff(angle) + math.pi) % (2 * math.pi) - math.pi)
            for x, y in loop[bend > 0.45]:
                lines.append(np.array([(x, y, 0), (x, y, t)]))
        if flat.engraving is not None:
            for loop in loops(flat.marks):
                closed = np.vstack([loop, loop[:1]])
                z = np.full(len(closed), t)
                lines.append(np.column_stack([closed, z]))
        return np.array([v.toTuple() for v in corners]), np.array(triangles), lines

    def add(self, part, m, colour, shift=(0, 0, 0), pale=False):
        corners, triangles, lines = self.mesh(part)

        def placed(q):
            return q @ m[:, :3].T + m[:, 3] + np.array(shift)

        cells = np.hstack([np.full((len(triangles), 1), 3), triangles])
        body = self.actor(placed(corners), cells, "SetPolys")
        look = body.GetProperty()
        look.SetColor(*colour)
        look.SetInterpolationToFlat()
        look.SetAmbient(0.68 if pale else 0.5)
        look.SetDiffuse(0.32 if pale else 0.55)
        # Push the faces back a little, so the lines on them show
        mapper = body.GetMapper()
        mapper.SetResolveCoincidentTopologyToPolygonOffset()
        mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(1, 1)
        ink, width = ((0.6, 0.6, 0.6), 1.0) if pale else (INK, 1.6)
        self.lines([placed(q) for q in lines], ink, width)

    def actor(self, points, cells, kind):
        data = vtk.vtkPolyData()
        pts = vtk.vtkPoints()
        pts.SetData(numpy_to_vtk(np.ascontiguousarray(points), deep=True))
        data.SetPoints(pts)
        array = vtk.vtkCellArray()
        flat = np.ascontiguousarray(np.concatenate([np.ravel(c) for c in cells]))
        array.ImportLegacyFormat(numpy_to_vtkIdTypeArray(flat.astype(np.int64), deep=1))
        getattr(data, kind)(array)
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(data)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        self.renderer.AddActor(actor)
        return actor

    def lines(self, polylines, colour=INK, width=1.4):
        cells, start = [], 0
        for q in polylines:
            cells.append(np.array([len(q), *range(start, start + len(q))]))
            start += len(q)
        actor = self.actor(np.vstack(polylines), cells, "SetLines")
        actor.GetProperty().SetColor(*colour)
        actor.GetProperty().SetLineWidth(width)
        actor.GetProperty().SetLighting(False)

    def piece(self, name, pull=None, pale=False, base=None):
        """A piece where it belongs, or pulled out by `pull`. `base` undoes a
        placement, to show a bloom upright by itself."""
        part, m = self.places[name]
        if base is not None:
            full, b = np.eye(4), np.eye(4)
            full[:3], b[:3] = m, base
            m = (np.linalg.inv(b) @ full)[:3]
        colour = rgb(self.kit.parts[part].colour, 0.72 if pale else 0)
        shift = np.zeros(3) if pull is None else np.array(pull, float)
        self.add(part, m, colour, shift, pale)
        if pull is not None:
            joint = np.array([*JOINTS.get(part, (0, 0)), self.kit.t / 2])
            home = m[:, :3] @ joint + m[:, 3]
            self.lines([np.array([home, home + shift])], (0.2, 0.45, 0.85), 2.2)

    def label(self, text, at, size=26):
        actor = vtk.vtkBillboardTextActor3D()
        actor.SetInput(text)
        actor.SetPosition(*at)
        style = actor.GetTextProperty()
        style.SetFontSize(size)
        style.SetColor(*INK)
        style.SetJustificationToCentered()
        style.SetVerticalJustificationToTop()
        style.SetLineSpacing(1.1)
        self.renderer.AddActor(actor)

    def save(self, path, view, up=UP, zoom=1.0, flat=False, size=SIZE):
        """`view` points from the plant to the camera."""
        camera = self.renderer.GetActiveCamera()
        camera.SetFocalPoint(0, 0, 0)
        camera.SetPosition(*view)
        camera.SetViewUp(*up)
        camera.SetViewAngle(18)
        camera.SetParallelProjection(flat)
        window = vtk.vtkRenderWindow()
        window.SetOffScreenRendering(True)
        window.SetMultiSamples(8)
        window.SetSize(*size)
        window.AddRenderer(self.renderer)
        window.Render()  # the fit to the screen needs its size
        self.renderer.ResetCameraScreenSpace(0.94)
        camera.Zoom(zoom)
        self.renderer.ResetCameraClippingRange()
        window.Render()
        grab = vtk.vtkWindowToImageFilter()
        grab.SetInput(window)
        grab.ReadFrontBufferOff()
        grab.Update()
        image = grab.GetOutput()
        pixels = vtk_to_numpy(image.GetPointData().GetScalars())
        width, height, _ = image.GetDimensions()
        pixels = pixels.reshape(height, width, -1)[::-1]
        Image.fromarray(pixels).save(path, quality=85, method=6)
        print(path)
        self.clear()


def parts_chart(scene, path):
    """Every part face up, with its name and how many there are."""
    kit = scene.kit
    rows = [
        ["saucer", "pot_rim", "pot_shelf", "pot_rib"],
        ["leaf_collar", "leaf_star", "stem_leaf", "stem_tall", "stem_short"],
        ["large_star", "small_star", "centre", "bract", "bloom_rib_a", "bloom_rib_b"],
    ]
    wide, y = 520.0, 0.0
    for row in rows:
        boxes = [kit.parts[n].outline.BoundingBox() for n in row]
        gap = (wide - sum(b.xlen for b in boxes)) / len(row)
        tall, x = max(b.ylen for b in boxes), gap / 2
        for name, b in zip(row, boxes):
            part = kit.parts[name]
            dx, dy = x - b.xmin, y - tall / 2 - (b.ymin + b.ymax) / 2
            m = np.column_stack([np.eye(3), [dx, dy, 0]])
            scene.add(name, m, rgb(part.colour))
            title = f"{name.replace('_', ' ')}\n{part.count} x"
            scene.label(title, (x + b.xlen / 2, y - tall - 4, 0))
            x += b.xlen + gap
        y -= tall + 34
    # The last row's names are not part of what the camera fits in
    scene.lines([np.array([(0, y + 6, 0), (1, y + 6, 0)])], (1, 1, 1))
    scene.save(path, (0, 0, 1), (0, 1, 0), flat=True, size=(1400, 1080))


def steps(scene, out):
    kit = scene.kit
    ribs = [f"rib_{i}" for i in range(kit.ribs)]
    pot = [*ribs, "shelf", "saucer", "rim"]
    names = ("back", "left", "right")
    stems = [f"{n}_stem" for n in names]
    leaves = [f"{n}_leaf" for n in names]
    front, high, low = (0.35, -1, 0.55), (0.35, -1, 0.95), (0.35, -1, -0.6)

    def show(built, added, path, view, up=UP, base=None, zoom=1.0):
        """`added` is {piece: way out}."""
        for name in built:
            scene.piece(name, pale=True, base=base)
        for name, pull in added.items():
            scene.piece(name, pull, base=base)
        scene.save(out / path, view, up, zoom)

    def outward(name, distance):
        """Away from the middle, along the part's own long axis."""
        return scene.places[name][1][:, 0] * distance

    # The last ribs are still on their way in
    waiting = [r for i, r in enumerate(ribs) if i % 2]
    added = {"shelf": None, **{r: None for r in ribs if r not in waiting}}
    added |= {r: outward(r, 34) for r in waiting}
    show([], added, "01_ribs.webp", high)
    show([*ribs, "shelf"], {"saucer": -45 * UP}, "02_saucer.webp", low, -UP)
    show([*ribs, "shelf", "saucer"], {"rim": 40 * UP}, "03_rim.webp", front)
    show(pot, {"collar": 45 * UP}, "04_collar.webp", high)
    show([*pot, "collar"], {s: 62 * UP for s in stems}, "05_stems.webp", front)
    added = {n: outward(n, 30) for n in leaves}
    show([*pot, "collar", *stems], added, "06_stem_leaves.webp", front)

    # One bloom by itself, upright
    base = scene.places["left_leaf_star"][1]
    bloom = [n for n in scene.places if n.startswith("left_")][2:]

    def only(*kinds):
        return ["left_" + k for k in kinds]

    b, a, large, green, small, centre = only(
        "rib_b", "rib_a", "large_star", "leaf_star", "small_star", "centre"
    )
    show([], {b: None, a: 34 * UP}, "07_bloom_ribs.webp", front, base=base)
    added = {large: -30 * UP, green: -52 * UP}
    show([b, a], added, "08_stars.webp", (0.35, -1, 0.35), base=base)
    added = {small: 24 * UP, centre: 40 * UP}
    show([b, a, large, green], added, "09_centre.webp", front, base=base)
    added = {}
    for i in range(4):
        q = f"left_bract_{i}"
        full, inverse = np.eye(4), np.eye(4)
        full[:3], inverse[:3] = scene.places[q][1], base
        added[q] = (np.linalg.inv(inverse) @ full)[:3, 0] * 30
    built = [n for n in bloom if n not in added]
    show(built, added, "10_bracts.webp", high, base=base)

    built = [*pot, "collar", *stems, *leaves]
    added = {}
    for n in names:
        axis = scene.places[f"{n}_leaf_star"][1][:, 2]
        for q in scene.places:
            if q.startswith(n) and q not in built:
                added[q] = axis * 45
    for name in built:
        scene.piece(name, pale=True)
    for name, pull in added.items():
        part, m = scene.places[name]
        scene.add(part, m, rgb(kit.parts[part].colour), pull)
    for n in names:
        foot = scene.places[f"{n}_leaf_star"][1]
        scene.lines(
            [np.array([foot[:, 3], foot[:, 3] + foot[:, 2] * 45])],
            (0.2, 0.45, 0.85),
            2.2,
        )
    scene.save(out / "12_blooms.webp", front)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_args(parser)
    parser.add_argument(
        "-o", "--out", default="steps", help="folder for the steps (default steps)"
    )
    args = parser.parse_args()
    here = Path(__file__).parent
    out = here / args.out
    out.mkdir(parents=True, exist_ok=True)
    scene = Scene(from_args(args))
    for name in scene.places:
        scene.piece(name)
    scene.save(here / "poinsettia.webp", (0.3, -1, 0.5))
    parts_chart(scene, out / "00_parts.webp")
    steps(scene, out)


if __name__ == "__main__":
    main()
