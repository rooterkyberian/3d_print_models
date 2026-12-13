"""Ramka do gniazdka – mniejszy zamiennik Polmark Rosa (CadQuery).

Lico jest zaokrąglone na całej szerokości: najwyższa jest tylko krawędź
przy wnęce na pokrywę gniazda, dalej profil opada łukiem (ćwiartka elipsy)
do zewnętrznego brzegu. Narożniki są ścięte "na ukos" jak w ramce obrazu.

Układ: z = 0 to ściana, z rośnie w stronę patrzącego. Wymiary w mm.
Uruchomienie:  python polmark_rosa_socket_frame.py   -> polmark_rosa_socket_frame.step + .stl
W CQ-editor model wyświetli się automatycznie (show_object).
"""

from dataclasses import dataclass
from math import cos, pi, sin

import cadquery as cq


@dataclass
class Params:
    # --- wymiary zmierzone ---
    outer: float = 67.8  # zewnętrzny bok ramki
    hole: float = 52.0  # otwór przelotowy (wewnętrzny kwadrat)
    lip_w: float = 1.1  # szerokość półki pod pokrywę gniazda
    lip_z: float = 6.0  # wysokość górnej powierzchni półki
    h_top: float = 9.0  # wysokość krawędzi przy gnieździe (najwyższy punkt)
    # --- kształt ---
    edge_h: float = 2.0  # wysokość ramki na zewnętrznym brzegu
    shell_t: float = 1.8  # grubość skorupy (lico + boczna ścianka)
    outer_r: float = 1.0  # promień pionowych narożników zewnętrznych
    recess_r: float = 2.0  # promień narożników wnęki na pokrywę
    hole_r: float = 1.0  # promień narożników otworu przelotowego
    # --- druk / pasowanie ---
    clearance: float = 0.2  # luz dodany do otworów (FDM drukuje otwory za małe)
    collar_w: float = 2.0  # grubość wewnętrznego kołnierza pod półką
    collar_z0: float = 3.0  # dolna krawędź kołnierza (0 = do ściany, druk bez podpór)


def rbox(size: float, r: float, z0: float, z1: float) -> cq.Workplane:
    """Kwadratowy prostopadłościan z zaokrąglonymi pionowymi krawędziami."""
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .rect(size, size)
        .extrude(z1 - z0)
        .edges("|Z")
        .fillet(r)
    )


def arc_pts(x0, z_edge, a, b, n=10):
    """Ćwiartka elipsy od zewnętrznego brzegu (pion) do krawędzi przy gnieździe (poziom)."""
    return [
        (x0 + a * sin(t), z_edge + b * cos(t))
        for t in (pi / 2 * (1 - i / n) for i in range(n + 1))
    ]


def domed_prism(half_w, r_in, z_bot, z_edge, z_top, length):
    """Pryzmat o przekroju: płaski spód, pionowe boki do z_edge, łuki do z_top, płaski środek."""
    a, b = half_w - r_in, z_top - z_edge
    right = arc_pts(r_in, z_edge, a, b)  # (half_w, z_edge) -> (r_in, z_top)
    left = [(-x, z) for x, z in reversed(right)]  # (-r_in, z_top) -> (-half_w, z_edge)
    return (
        cq.Workplane("XZ")
        .moveTo(-half_w, z_bot)
        .lineTo(half_w, z_bot)
        .lineTo(half_w, z_edge)
        .spline(right[1:], tangents=[(0, 1), (-1, 0)], includeCurrent=True)
        .lineTo(-r_in, z_top)
        .spline(left[1:], tangents=[(-1, 0), (0, -1)], includeCurrent=True)
        .close()
        .extrude(length / 2, both=True)
    )


def mitred(half_w, r_in, z_bot, z_edge, z_top, corner_r):
    """Przecięcie dwóch prostopadłych pryzmatów = profil na 4 bokach, narożniki na ukos."""
    L = 2 * half_w + 4
    px = domed_prism(half_w, r_in, z_bot, z_edge, z_top, L)
    py = px.rotate((0, 0, 0), (0, 0, 1), 90)
    return px.intersect(py).intersect(rbox(2 * half_w, corner_r, z_bot - 1, z_top + 1))


def make_frame(p: Params | None = None) -> cq.Workplane:
    p = p or Params()
    hole_c = p.hole + p.clearance
    recess_c = p.hole + 2 * p.lip_w + p.clearance
    collar_outer = recess_c + 2 * p.collar_w
    r_in = recess_c / 2  # tu jest najwyższa krawędź
    half = p.outer / 2
    t = p.shell_t

    body = mitred(half, r_in, 0, p.edge_h, p.h_top, p.outer_r)
    # wnętrze skorupy: ten sam profil przesunięty o grubość ścianki
    cavity = mitred(
        half - t, r_in, -1, p.edge_h, p.h_top - t, max(p.outer_r - t, 0.3)
    ).cut(rbox(collar_outer, p.recess_r + p.collar_w, p.collar_z0, p.h_top + 1))

    return (
        body.cut(rbox(hole_c, p.hole_r, -1, p.h_top + 1))  # otwór przelotowy
        .cut(rbox(recess_c, p.recess_r, p.lip_z, p.h_top + 1))  # wnęka nad półką
        .cut(cavity)
    )


params = Params()
frame = make_frame(params)

if "show_object" in globals():  # CQ-editor
    show_object(frame, name="ramka")  # noqa: F821
elif __name__ == "__main__":
    cq.exporters.export(frame, "polmark_rosa_socket_frame.step")
    # druk: tyłem (stroną ścienną) do stołu – zaokrąglone lico do góry
    cq.exporters.export(
        frame, "polmark_rosa_socket_frame.stl", tolerance=0.01, angularTolerance=0.1
    )
    bb = frame.val().BoundingBox()
    print(
        f"bbox: {bb.xlen:.2f} x {bb.ylen:.2f} x {bb.zlen:.2f} mm, "
        f"objętość: {frame.val().Volume() / 1000:.2f} cm³, valid: {frame.val().isValid()}"
    )
