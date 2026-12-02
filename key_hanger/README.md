# Key hanger

Wall key hanger with a shelf above a row of hooks, parametric in CadQuery. It is a plain take on the common "HOME" key shelf, without the text, sized to print on a Prusa MINI. It is organic throughout: the plate's edges arch and bulge round the hooks and screws, and the plate and the shelf floor are a bone-like web of rounded cells, mirrored about the middle.

![preview](key_hanger.png)

## Building

```bash
python key_hanger.py                         # key_hanger.stl/.step/.png
python key_hanger.py --seed 7                # another hole layout
python key_hanger.py --width 150 --hooks 4 -o key_hanger_150
python key_hanger.py --screw 0               # no screw holes, for tape
python key_hanger.py --cell 0 --floor-cell 0 # solid plate and shelf floor
python key_hanger.py --help                  # every parameter
```

It needs CadQuery and NumPy, and takes about 35 s. The PNG preview is rendered with OpenSCAD, which needs a display; `--no-png` skips it. The script also opens in CQ-editor with the defaults. It warns when the part would not fit the MINI's 180 mm build volume.

## Parameters

| Parameter      | Default | Description                                                         |
| -------------- | ------- | ------------------------------------------------------------------- |
| `--width`      | 170     | Width along the wall                                                |
| `--depth`      | 45      | Shelf floor depth, from the plate to the lip, inside                |
| `--shelf`      | 2.5     | Shelf floor thickness                                               |
| `--lip`        | 10      | Lip height above the shelf floor, inside                            |
| `--lip-angle`  | 60      | Lip angle to the plate, so to the bed: it rises 30° above the floor |
| `--back`       | 30      | Back plate above the shelf floor, at its ends                       |
| `--gusset`     | 18      | How far the shelf's ends sweep up the plate                         |
| `--arch`       | 12      | How far the plate's bottom arches up between the hooks              |
| `--dip`        | 8       | How far the plate's top dips in the middle                          |
| `--plate`      | 3       | Back plate thickness                                                |
| `--hooks`      | 5       | Number of hooks, spread evenly (34 mm apart by default)             |
| `--hook-width` | 8       | Hook width along the wall                                           |
| `--hook-thick` | 6       | Thickness of the hook's stem and tip                                |
| `--hook-reach` | 14      | Length of the hook's flat floor, from the plate                     |
| `--hook-rise`  | 8       | How far the tip rises above the hook's floor                        |
| `--hook-angle` | 45      | Tip angle to the plate, so to the bed: it rises 45° above the stem  |
| `--gap`        | 20      | From the hook tips up to the shelf's underside                      |
| `--cell`       | 12      | Largest hole spacing in the plate; 0: no holes                      |
| `--floor-cell` | 10      | Largest hole spacing in the shelf floor; 0: no holes                |
| `--floor-hole` | 12      | Largest circle that fits in a floor hole: what is wider stays put   |
| `--web`        | 3       | Narrowest web between the holes                                     |
| `--roundness`  | 0.75    | How round the holes are, 0 to 1                                     |
| `--seed`       | 3       | Random seed of the hole layout                                      |
| `--relax`      | 2       | Rounds of Lloyd relaxation: 0 keeps the holes random                |
| `--hole-roof`  | 45      | Angle to the bed of the floor holes' points, their roofs as printed |
| `--frame`      | 4       | Plate kept along its outline; 0: a solid plate                      |
| `--rim`        | 2       | Plate kept around hooks and screw heads, and beside the shelf root  |
| `--soft`       | 1       | Radius of the rounded edges; 0: chamfer them all                    |
| `--screw`      | 4.4     | Screw hole diameter, for 4 mm countersunk screws; 0: no holes       |
| `--head`       | 8.4     | Countersink diameter                                                |
| `--screw-drop` | 7       | Screw hole centres below `--back`                                   |

`--wall` (lip and shelf ends, 2.5), `--hook-base`, `--r-tip` (1, the floor holes' points), the other radii (`--r-corner`, `--r-root`, `--r-inner`) and the 0.5 mm chamfer (`--chamfer`) can be changed too.

With the defaults the hanger is 170 mm wide, 79 mm tall and 66 mm deep. The shelf floor is 45 mm deep, and the lip's inner edge is 62 mm from the plate. Its volume is 56 cm³, at most 70 g of PLA: the walls are 2.5 to 3 mm, so they print nearly solid whatever the infill. With `--cell 0 --floor-cell 0` it is 72 cm³.

## Organic design

**Outline.** Each hook stands on a round lobe that sticks out below the plate, and the bottom edge arches up 12 mm between them. The top edge dips 8 mm in the middle and bulges round the two screws. Each edge is the zero line of a distance field: the smooth union of the arch (or the dip) with the lobes, blended over 6 mm, so the lobes run into the arches in concave curves rather than corners. Only the sides are straight, where the shelf's ends meet them, and 8 mm rounds turn the edges into them. The shelf's ends sweep from 18 mm up the plate down to the lip's end in a concave curve.

**Holes.** The holes are the cells of a Voronoi diagram, shrunk by half the web and then rounded: shrunk further by three quarters of their inner radius (`--roundness`) and grown back by as much. That leaves webs of an even 3 mm along the cells, thickening where three cells meet, as in bone.

- The cell centres are a Poisson disk sampling of the left half, mirrored onto the right. Random darts first, then a sweep over a fine grid fills the gaps they leave. Two rounds of Lloyd relaxation then move each centre to the middle of its cell, so no spot is left without a hole. Their spacing grows from 0.55 of `--cell` at the edges of a zone to the full `--cell` a cell's width away. `--seed` picks another layout.
- The plate has two zones, below the shelf and above it. The shelf's root runs between them on a solid rail, as it takes the shelf's load.
- Solid round nodes keep the holes off what needs plate. One is under each hook's root, reaching `--rim` past it, and one round each screw head. A chain of nodes of radius `--frame` runs along the outline. Each cell is cut by the tangent of each node's circle that faces it, so the holes hug the nodes: they keep 1.5 mm (half a web) clear of them, and so 5.5 mm clear of the outline.
- The shelf floor's cells are stretched 1.6 times towards the lip, and their spacing varies less (0.8 to 1 of `--floor-cell`). A hole that would fit a circle wider than `--floor-hole` (12 mm) is shrunk to it, which thickens the web around it instead. Coins and keys stay on the shelf.
- Holes too small to bother with, under 4 mm across, are left out.

**Edges.** Every edge is rounded by 1 mm (`--soft`), except on the bed, where a 0.5 mm chamfer prevents elephant's foot, and on the hooks, which are chamfered. The holes are cut with tools that flare out at the faces, in a quarter round of three steps or a 45° chamfer, so the cut leaves their edges rounded. Filleting the edges of 70 holes at once is beyond OCCT. The rest is filleted after the cut, and the hooks are chamfered before they go on: OCCT cannot round them where their roots meet the plate face tangentially.

## Print orientation

Print it on its back, as exported: the back plate lies on the bed, 170 x 79 mm, and the shelf and hooks rise from it. The plate's holes and outline are then only shapes in its first layers. The shelf floor and the hook stems are upright walls, the lip stands at 60° to the bed and the hook tips at 45°.

The floor's holes are the only ones that need care, as their far ends, towards the lip, are roofs as printed. So each floor cell is first cut to a point at 45° (`--hole-roof`), and its top corner is rounded as a teardrop: its round is capped by two lines at 45°, meeting above it in a 1 mm round. Measured on the exported STL, the only down-facing surfaces flatter than 45° are those 1 mm rounds at the points, under 1.5 mm² each. The hook tips and the floor holes' points are at exactly 45°. No supports are needed.

The shelf and the hooks bend across the layers this way, at their roots on the plate. That is the weak direction, but it is fine for keys and small things. The rounds at the roots (R6 under the shelf, R2 and R3 at the hooks) spread the load over more layers, and the floor stays solid for its first 8 mm out from the plate.

## Mounting

Use two 4 mm countersunk screws through the bulges above the outermost hooks, 136 mm apart. They sit 9 mm above the lip, so a screwdriver reaches them straight on. For a door, as in the inspiration photo, use `--screw 0` and double-sided mounting tape on the back instead. The tape then has less area to grip, so use `--cell 0` for a solid plate if it does not hold.

No load test has been done.
