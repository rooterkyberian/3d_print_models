"""Ramka do gniazdka – mniejszy zamiennik Polmark Rosa (CadQuery).

Zewnętrzny brzeg jest okrągły. Lico ma wklęsły profil "wulkanu": od brzegu
wznosi się łagodnie, a przy wnęce na pokrywę gniazda coraz stromiej, kończąc
się wąskim płaskim grzbietem. Wnętrze jest puste tylko tam, gdzie da się je
zamknąć ściankami 45°, więc ramka drukuje się tyłem do stołu bez podpór.

Układ: z = 0 to ściana, z rośnie w stronę patrzącego. Wymiary w mm.
Uruchomienie:  python polmark_rosa_socket_frame.py   -> polmark_rosa_socket_frame.step + .stl
W CQ-editor model wyświetli się automatycznie (show_object).
"""

from dataclasses import dataclass
from math import acos, copysign, cos, degrees, hypot, pi, radians, sin, sqrt, tan

import cadquery as cq


@dataclass
class Params:
    # --- wymiary zmierzone ---
    outer: float = 67.8  # bok poprzedniej, kwadratowej ramki (odniesienie dla rim_r)
    hole: float = 52.0  # otwór przelotowy (wewnętrzny kwadrat)
    lip_w: float = 1.1  # szerokość półki pod pokrywę gniazda
    lip_z: float = 6.0  # wysokość górnej powierzchni półki
    h_top: float = 9.0  # wysokość krawędzi przy gnieździe (najwyższy punkt)
    # --- kształt ---
    edge_h: float = 0.0  # wysokość pionowego brzegu (0 = lico schodzi do ściany)
    shell_t: float = 1.8  # grubość skorupy (lico + boczna ścianka)
    rim_extra: float = 0.0  # o ile okrąg jest większy od okręgu opisanego na kwadracie
    recess_r: float = 2.0  # promień narożników wnęki na pokrywę
    hole_r: float = 1.0  # promień narożników otworu przelotowego
    # --- druk / pasowanie ---
    clearance: float = 0.2  # luz dodany do otworów (FDM drukuje otwory za małe)
    top_w: float = (
        1.2  # szerokość płaskiego grzbietu wokół wnęki (krawędź nie jest nożem)
    )
    flare: float = 0.6  # profil "wulkan": 0..1, im mniej, tym łagodniej przy brzegu
    undercut: float = 5.0  # wysokość podcięcia 45° od strony ściany wokół otworu
    # (0 = bez podcięcia, za to z pustym wnętrzem pod licem)
    outer_inset: float = 12.0  # o ile zewnętrzny skos wnętrza jest odsunięty od brzegu
    # (płaskie lico przy brzegu nie może być sufitem - pod nim jest pełny materiał)
    wall_angle: float = 45.0  # nachylenie ścian wnętrza od pionu (druk bez podpór)
    ribs: int = 16  # promieniowe żebra (wielokrotność 4), tylko tam, gdzie jest mostek
    rib_w: float = 1.2  # grubość żebra (ok. 3 linie dyszy 0.4)

    @property
    def rim_r(self) -> float:
        """Promień okrągłego brzegu: okrąg opisany na kwadracie outer x outer + rim_extra."""
        return self.outer / 2 * sqrt(2) + self.rim_extra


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


def square_ray(half: float, r: float, theta: float) -> tuple[float, float]:
    """Punkt na kwadracie o boku 2*half (narożniki R=r) wzdłuż promienia pod kątem theta."""
    c, s = cos(theta), sin(theta)
    d = half / max(abs(c), abs(s))  # przecięcie z ostrym kwadratem
    x, y = d * c, d * s
    k = half - r  # środek łuku narożnika
    if abs(x) > k and abs(y) > k:  # promień trafia w zaokrąglony narożnik
        cx, cy = copysign(k, c), copysign(k, s)
        b = c * cx + s * cy  # rozwiązanie |t*u - C| = r
        d = b + sqrt(b * b - (cx * cx + cy * cy - r * r))
        x, y = d * c, d * s
    return x, y


def face_profile(f_flare: float, i: float) -> tuple[float, float]:
    """Wklęsły profil lica ("wulkan"): i = 0 przy gnieździe, 1 przy brzegu.
    Zwraca (udział drogi poziomej, udział wysokości). Ćwiartka elipsy przycięta
    tak, że przy gnieździe ściana jest pionowa, a przy brzegu łagodna, ale nie
    płaska (cos kąta końcowego = f_flare), żeby brzeg nie był nożem."""
    phi_e = acos(f_flare)
    phi = phi_e * i
    return (1 - cos(phi)) / (1 - f_flare), 1 - sin(phi) / sin(phi_e)


def face_height(f_flare: float, frac: float) -> float:
    """Odwrotność face_profile: udział wysokości dla udziału drogi poziomej."""
    phi = acos(1 - min(max(frac, 0), 1) * (1 - f_flare))
    return 1 - sin(phi) / sin(acos(f_flare))


def domed_ring(
    sq_half,
    sq_r,
    rim_r,
    z_bot,
    z_edge,
    z_top,
    flare=0.6,
    top_w=1.2,
    n_sec=16,
    n_pts=180,
):
    """Bryła: walec do z_edge, wyżej wklęsłe lico ("wulkan") od kwadratu przy
    gnieździe (z_top) do okrągłego brzegu (z_edge). Lico zaczyna się top_w od
    brzegu wnęki: płaski grzbiet daje krawędzi grubość i oddziela lico od
    ścian wnęki wycinanej później."""
    b = z_top - z_edge
    thetas = [2 * pi * j / n_pts for j in range(n_pts)]
    sq = [square_ray(sq_half + top_w, sq_r + top_w, th) for th in thetas]

    def wire(pts):
        return cq.Wire.assembleEdges([cq.Edge.makeSpline(pts, periodic=True)])

    wires = []
    for i in range(n_sec + 1):
        f, h = face_profile(flare, i / n_sec)
        z = z_edge + b * h
        pts = [
            cq.Vector(x + (rim_r * cos(th) - x) * f, y + (rim_r * sin(th) - y) * f, z)
            for (x, y), th in zip(sq, thetas)
        ]
        wires.append(wire(pts))
    dome = cq.Workplane("XY").add(cq.Solid.makeLoft(wires, ruled=False))
    if z_edge <= z_bot:  # lico schodzi do samego spodu - bez walca
        return dome
    base = (
        cq.Workplane("XY").workplane(offset=z_bot).circle(rim_r).extrude(z_edge - z_bot)
    )
    return base.union(dome)


def bridge_span(p: Params, theta, sq_half, inner_half, rim_in, n=400):
    """Zakres promieni na kierunku theta, gdzie sufit wnętrza to lico (mostek),
    a nie któraś ze ścian 45°. None, gdy obie ściany schodzą się pod licem."""
    tan_a = tan(radians(p.wall_angle))
    c, s_ = abs(cos(theta)), abs(sin(theta))
    s = hypot(*square_ray(sq_half + p.top_w, p.recess_r + p.top_w, theta))
    b = p.h_top - p.shell_t - p.edge_h
    hits = []
    for i in range(n + 1):
        r = s + (rim_in - s) * i / n
        z_dome = p.edge_h + b * face_height(p.flare, (r - s) / (rim_in - s))
        z_in = (r * max(c, s_) - inner_half) / tan_a  # ostrosłup przy otworze
        z_out = (rim_in - p.outer_inset - r) / tan_a  # stożek przy brzegu
        if z_dome < min(z_in, z_out):
            hits.append(r)
    return (hits[0], hits[-1]) if hits else None


def ribs(p: Params, sq_half, inner_half, rim_in) -> cq.Workplane | None:
    """Promieniowe żebra od ściany przy otworze do zewnętrznej ściany, tylko na
    kierunkach, gdzie pod licem jest mostek (w narożnikach same skosy 45°).
    Rozstawione symetrycznie względem boków (przesunięte o pół podziałki)."""
    out = None
    step = 2 * pi / p.ribs
    for i in range(p.ribs):
        theta = step * (i + 0.5)
        if not bridge_span(p, theta, sq_half, inner_half, rim_in):
            continue
        rib = (
            cq.Workplane("XY")
            .center((p.rim_r + 2) / 2, 0)
            .rect(p.rim_r + 2, p.rib_w)  # przycina je wnętrze skorupy
            .extrude(p.h_top + 4)
            .translate((0, 0, -2))
            .rotate((0, 0, 0), (0, 0, 1), degrees(theta))
        )
        out = rib if out is None else out.union(rib)
    return out


def make_frame(p: Params | None = None) -> cq.Workplane:
    p = p or Params()
    hole_c = p.hole + p.clearance
    recess_c = p.hole + 2 * p.lip_w + p.clearance
    sq_half = recess_c / 2  # najwyższa krawędź = brzeg wnęki
    t = p.shell_t

    body = domed_ring(
        sq_half, p.recess_r, p.rim_r, 0, p.edge_h, p.h_top, p.flare, p.top_w
    )
    # wnętrze skorupy: profil lica przesunięty o grubość ścianki, ale ścianki
    # przy otworze i przy brzegu rozchodzą się pod kątem wall_angle od pionu,
    # więc wnętrze drukuje się tyłem do stołu bez podpór (zostaje tylko
    # krótki mostek pod licem tam, gdzie oba skosy spotykają lico)
    h = p.h_top + 2
    taper = p.wall_angle
    inner_wall = (  # ostrosłup rozszerzający się do góry wokół otworu
        cq.Workplane("XY")
        .workplane(offset=-1)
        .rect(hole_c + 2 * t - 2, hole_c + 2 * t - 2)
        .extrude(h, taper=-taper)
    )
    outer_wall = (  # stożek zwężający się do góry wewnątrz okrągłego brzegu
        cq.Workplane("XY")
        .workplane(offset=-1)
        .circle(p.rim_r - t - p.outer_inset + 1)
        .extrude(h, taper=taper)
    )
    cavity = (
        domed_ring(
            sq_half,
            p.recess_r,
            p.rim_r - t,
            -1,
            p.edge_h,
            p.h_top - t,
            p.flare,
            p.top_w,
        )
        .intersect(outer_wall)
        .cut(inner_wall)
    )
    rib_set = ribs(p, sq_half, hole_c / 2 + t, p.rim_r - t) if p.ribs else None
    if rib_set is not None:
        cavity = cavity.cut(rib_set)

    frame = body.cut(rbox(hole_c, p.hole_r, -1, p.h_top + 1)).cut(  # otwór
        rbox(recess_c, p.recess_r, p.lip_z, p.h_top + 1)  # wnęka nad półką
    )
    if p.undercut <= 0:
        return frame.cut(cavity)
    # podcięcie: obrys otworu odsunięty o (undercut - z), czyli ściany i
    # zaokrąglone (stożkowe) narożniki wszędzie pod 45° - także na przekątnej,
    # więc drukuje się bez podpór; sięga ściany otworu na wysokości undercut
    u = p.undercut + 1

    def outline(off, z):
        return (
            cq.Sketch()
            .rect(hole_c + 2 * off, hole_c + 2 * off)
            .vertices()
            .fillet(p.hole_r + off)
            .moved(cq.Location(cq.Vector(0, 0, z)))
        )

    cone = (
        cq.Workplane("XY")
        .placeSketch(outline(u, -1), outline(0, p.undercut))
        .loft(ruled=True)
    )
    return frame.cut(cone)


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
    # BoundingBox() jest luźny dla powierzchni B-spline - liczymy z siatki
    verts = frame.val().tessellate(0.05)[0]
    size = [
        max(getattr(v, a) for v in verts) - min(getattr(v, a) for v in verts)
        for a in "xyz"
    ]
    print(
        f"bbox: {size[0]:.2f} x {size[1]:.2f} x {size[2]:.2f} mm, "
        f"objętość: {frame.val().Volume() / 1000:.2f} cm³, valid: {frame.val().isValid()}"
    )
