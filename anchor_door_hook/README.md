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
| `--thin`  | 12      | How far down the front the strap stays that thin          |
| `--leg`   | 5       | Strap thickness in front, below that                      |
| `--lip`   | 18      | How far the strap reaches down behind the door            |
| `--gap`   | 14      | Room between the door and the arms, for loops and collars |
| `--plate` | 6       | Anchor thickness                                          |
| `--fit`   | 0.3     | Clearance around the fingers, each side                   |

## Printing

Print both as exported, without supports. The strap lies on its side, so the layers follow its bends and the load never pulls them apart. The anchor lies face down; the only overhangs are the two socket roofs, 18.6 mm bridges.

By beam formulas, two 3 kg jackets bend the strap to under 10 MPa, and PLA takes around 50. No load test has been done.
