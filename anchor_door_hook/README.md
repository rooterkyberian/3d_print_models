# Anchor door hook

Over-the-door hook sculpted like a cast-iron anchor. The anchor's two arms are the hooks, one jacket on each. Made for a 14 mm door edge with 2.5 mm to spare between door and frame.

It is two parts, with no glue or screws. The strap goes over the door and the anchor drops onto two upturned fingers on it, so the strap is hidden in the back of the shank. To take the anchor off, lift it 14 mm and pull. The ring stands above the door and is open, for a real rope of up to about 15 mm.

## Building

```bash
uv run anchor_door_hook.py              # both .stl files, and .step for the strap
uv run anchor_door_hook.py --door 40    # a thicker door; only the strap changes
uv run anchor_door_hook.py --grid 0.8   # a quick, coarse draft of the anchor
uv run anchor_door_hook.py --help       # every parameter
```

The strap is a CadQuery solid. The anchor is a distance field meshed with marching cubes, so it has no STEP file. It takes about half a minute and up to a few GB of memory.

| Parameter     | Default | Description                                    |
| ------------- | ------- | ---------------------------------------------- |
| `--door`      | 14      | Door thickness where the strap goes over it    |
| `--door-play` | 0.5     | Extra room for the door                        |
| `--strap`     | 2.5     | Strap thickness over and behind the door       |
| `--lip`       | 15      | How far the strap reaches down behind the door |
| `--width`     | 20      | Strap width; the shank follows it              |
| `--fit`       | 0.3     | Clearance around the strap, each side          |
| `--grid`      | 0.4     | Grid size of the anchor's mesh                 |

The anchor is 173.5 mm tall, which just fits the Prusa MINI's bed.

## Printing

Print both as exported, without supports, in PETG with 5 walls and 100% infill. The strap lies on its side, so the layers follow its bends. The anchor lies on its back and the arms rise from the bed at about 45°. The only flat overhangs are inside the strap's channel, 20.6 mm bridges.

PETG matters because the load stays on: PLA creeps. Simulated for 10 years at room temperature, with a target safety factor of 2:

| Load                                                  | Safety factor               |
| ----------------------------------------------------- | --------------------------- |
| Strap, a 3 kg jacket on each arm, 35 mm from the door | 2.0                         |
| Anchor, 3 kg near the end of one arm                  | about 2.0, a rough estimate |

No load test has been done on a real print.
