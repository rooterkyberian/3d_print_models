# Key hanger

Wall key hanger with a shelf above a row of hooks, parametric in CadQuery. It is a plain take on the common "HOME" key shelf, without the text, sized to print on a Prusa MINI and skeletonized to save plastic.

![preview](key_hanger.png)

## Building

```bash
python key_hanger.py                         # key_hanger.stl/.step/.png
python key_hanger.py --width 150 --hooks 4 -o key_hanger_150
python key_hanger.py --screw 0               # no screw holes, for tape
python key_hanger.py --frame 0 --slot 0      # solid plate and shelf floor
python key_hanger.py --help                  # every parameter
```

The PNG preview is rendered with OpenSCAD, which needs a display; `--no-png` skips it. The script also opens in CQ-editor with the defaults. It warns when the part would not fit the MINI's 180 mm build volume.

## Parameters

| Parameter      | Default | Description                                                           |
| -------------- | ------- | --------------------------------------------------------------------- |
| `--width`      | 170     | Width along the wall                                                  |
| `--depth`      | 45      | Shelf floor depth, from the plate to the lip, inside                  |
| `--shelf`      | 2.5     | Shelf floor thickness                                                 |
| `--lip`        | 10      | Lip height above the shelf floor, inside                              |
| `--lip-angle`  | 60      | Lip angle to the plate, so to the bed: it rises 30° above the floor   |
| `--back`       | 30      | Back plate above the shelf floor                                      |
| `--plate`      | 3       | Back plate thickness                                                  |
| `--hooks`      | 5       | Number of hooks, spread evenly (34 mm apart by default)               |
| `--hook-width` | 8       | Hook width along the wall                                             |
| `--hook-thick` | 6       | Thickness of the hook's stem and tip                                  |
| `--hook-reach` | 14      | Length of the hook's flat floor, from the plate                       |
| `--hook-rise`  | 8       | How far the tip rises above the hook's floor                          |
| `--hook-angle` | 45      | Tip angle to the plate, so to the bed: it rises 45° above the stem    |
| `--gap`        | 20      | From the hook tips up to the shelf's underside                        |
| `--frame`      | 4       | Width of the plate's outer frame; 0: a solid plate                    |
| `--rim`        | 2       | Plate kept around hooks and screw heads, and beside the shelf's roots |
| `--r-window`   | 4       | Corner radius of the plate's windows                                  |
| `--slot`       | 8       | Width of the lens-shaped slots in the shelf floor; 0: no slots        |
| `--slat`       | 6       | Width of the floor between the slots, at the narrowest                |
| `--r-slot`     | 1.5     | Radius of the slots' tips                                             |
| `--screw`      | 4.4     | Screw hole diameter, for 4 mm countersunk screws; 0: no holes         |
| `--head`       | 8.4     | Countersink diameter                                                  |
| `--screw-drop` | 7       | Screw hole centres below the top edge                                 |

`--wall` (lip and shelf ends, 2.5), `--hook-base`, the other radii (`--r-corner`, `--r-root`, `--r-inner`) and the 0.5 mm edge chamfer (`--chamfer`) can be changed too.

With the defaults the hanger is 170 mm wide, 73 mm tall and 66 mm deep. The shelf floor is 45 mm deep, and the lip's inner edge is 62 mm from the plate.

## Skeleton

The plate is a frame:

- a post under each hook, wide enough for the hook and a screw head, with `--rim` to spare
- a rail behind the shelf, which takes the shelf's rounded roots
- a 4 mm border all round

Rounded windows fill the space between the posts, below the shelf and above it. A gap at the ends too narrow for a window stays solid, so at the default width the ends look like two more posts.

The shelf floor has lens-shaped slots running front to back, clear of the rounds at its root and at the lip. Each slot is two circular arcs bulging 4 mm to either side, with R1.5 rounds at the tips, and is symmetric both ways. As printed, the far end of each slot is a roof. Its arcs rise at 70° where they meet the tip round, steeper than the lip's 60°, so only the 3 mm round at the very tip bridges. The script refuses slots too wide for their length to stay that steep. The 8 mm slots keep coins and keys on the shelf.

The volume is 57 cm³, against 75 cm³ with `--frame 0 --slot 0` and 91 cm³ for the previous solid version with a 4 mm plate and a 3 mm floor. That is at most 70 g of PLA: the walls are 2.5 to 3 mm, so they print nearly solid whatever the infill.

## Print orientation

Print it on its back, as exported: the back plate lies on the bed, 170 x 73 mm, and the shelf and hooks rise from it. The shelf floor and the hook stems are then upright walls, the lip at 60° to the bed, the slot ends at 70° and over, the hook tips at 45°. The plate's windows are just holes in the bed layer. No supports are needed.

The shelf and the hooks bend across the layers this way, at their roots on the plate. That is the weak direction, but it is fine for keys and small things. The rounds at the roots (R6 under the shelf, R2 and R3 at the hooks) spread the load over more layers, and the floor stays solid for its first 8 mm out from the plate.

## Mounting

Use two 4 mm countersunk screws through the posts of the outermost hooks, 136 mm apart and 7 mm below the top edge. They sit 9 mm above the lip, so a screwdriver reaches them straight on. For a door, as in the inspiration photo, use `--screw 0` and double-sided mounting tape on the frame instead. The tape then has less area to grip, so use `--frame 0` for a solid plate if it does not hold.

No load test has been done.
