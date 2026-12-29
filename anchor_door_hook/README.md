# Anchor door hook

Over-the-door hook shaped like an anchor, parametric in CadQuery. The anchor's two arms are the prongs, one jacket on each. Made for a 14 mm door edge with 2.5 mm to spare between door and frame.

It is two parts, with no glue or screws. The strap goes over the door and the anchor drops onto two upturned fingers on it, hidden behind the crossbar and the crown. To take the anchor off, lift it 10 mm and pull.

## Building

```bash
python anchor_door_hook.py              # both parts, .stl and .step
python anchor_door_hook.py --door 40    # a thicker door; only the strap changes
python anchor_door_hook.py --help       # every parameter
```

It needs CadQuery. The script also opens in CQ-editor, with both parts in place.

| Parameter | Default | Description                                               |
| --------- | ------- | --------------------------------------------------------- |
| `--door`  | 14      | Door thickness where the strap goes over it               |
| `--strap` | 2.5     | Strap thickness over and behind the door                  |
| `--leg`   | 6       | Strap thickness in front of the door                      |
| `--width` | 22      | Strap width; the anchor's shank follows it                |
| `--lip`   | 18      | How far the strap reaches down behind the door            |
| `--gap`   | 15      | Room between the door and the arms, for loops and collars |
| `--plate` | 8       | Anchor thickness                                          |
| `--fit`   | 0.3     | Clearance around the fingers, each side                   |

## Printing

Print both as exported, without supports, in PETG with 5 walls and 100% infill. The strap lies on its side, so the layers follow its bends. The anchor lies face down; its only overhangs are the two socket roofs, 22.6 mm bridges.

PETG matters because the load stays on: PLA creeps. Simulated with a 3 kg jacket on each arm for 10 years at room temperature, the strap keeps a safety factor of about 2.3 in PETG. One jacket on one arm gives a rough 2.7 in the anchor. A slightly narrower version (18 mm strap) reached only about 1.4 in PLA. No load test has been done on a real print.
