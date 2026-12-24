# Slot-together poinsettia

Potted poinsettia with three blooms, parametric in CadQuery. It is a kit: 56 flat pieces from 15 outlines, all from one 3 mm sheet, that press together without glue. The same outlines are either printed flat in four colours on a Prusa MINI, without supports, or laser-cut from plywood. Assembled it is 201 mm wide, 162 mm deep and 223 mm tall.

![preview](poinsettia.webp)

> **Nobody has built this yet.** The outlines were checked for clashes, but how firmly the joints grip is only calculated. Make one bloom rib B and one bract first, see [Fit](#fit).

## Building

```bash
python poinsettia.py                     # everything below, into build/
python poinsettia.py --t 2.8             # for a sheet that measures 2.8 mm
python poinsettia.py --play 0.25         # looser slots
python poinsettia.py --kerf 0.2 --sheet 600 400 --no-print
python poinsettia.py --help              # every parameter
python instructions.py                   # the pictures on this page
```

It needs CadQuery and NumPy, and Pillow for the pictures, and takes about 20 s. It writes:

- `print_<colour>_<n>.stl`: the parts laid out on 180 mm beds, one colour each, engraved side up.
- `cut_<n>.svg` and `.dxf`: the parts laid out on plywood sheets, two A3 ones by default.
- `poinsettia.step`: the assembled plant.

The script also opens in CQ-editor with the defaults.

## Parameters

| Parameter      | Default | Description                                                      |
| -------------- | ------- | ---------------------------------------------------------------- |
| `--t`          | 3       | Sheet thickness, 2.7 to 3.3. Every slot follows                  |
| `--play`       | 0.2     | How much wider the slots are than the sheet, 0.1 to 0.3          |
| `--grip`       | 0.25    | How far the spring bumps squeeze the sheet, 0 to 0.35            |
| `--ribs`       | 16      | Pot ribs, 12 to 18                                               |
| `--saucer`     | 66      | Saucer radius. A smaller one tips more easily                    |
| `--collar`     | 70      | Reach of the leaves on the pot                                   |
| `--tilt`       | 28      | Tilt of the single bracts, 22 to 34 degrees                      |
| `--short-rise` | 66      | Height of the short stems                                        |
| `--short-out`  | 40      | How far the short stems curve out                                |
| `--short-lean` | 40      | Lean of the short stems' blooms                                  |
| `--tall-rise`  | 105     | Height of the tall stem                                          |
| `--tall-out`   | 7       | How far the tall stem ends from its foot, outwards               |
| `--tall-lean`  | -18     | Lean of the tall stem's bloom, below 0 inwards                   |
| `--kerf`       | 0.15    | Width the laser burns away. 0 if its software already offsets it |
| `--sheet W H`  | 420 297 | Plywood sheet                                                    |
| `--bed`        | 180     | Print bed, each way                                              |

The assembly has no clashes beyond the springs' squeeze at 2.7, 3 and 3.3 mm, at both ends of `--play` and `--grip`, and with 12, 16 and 18 ribs. Other shapes of stem and bloom are not checked.

## Fit

Every slot is `--play` wider than the sheet. Beside it a thin strip carries a small bump that stands into the slot, so the strip bends and holds the part. Make **one bloom rib B and one bract** before the rest. The bract should slide on by hand and stay on when you shake it.

- Too tight: raise `--play` by 0.05.
- Too loose: raise `--grip` by 0.05 for a print, or lower `--play` by 0.05 for plywood.

## Printing

PLA, 0.4 mm nozzle, 3 walls, 40 % infill, no supports. That should take about 260 g: 1 plate of yellow and 2 or 3 of each other colour, so one spool at a time is enough.

Keep elephant foot compensation on (about 0.2 mm), or the first layer closes up the slots. Trim strings out of the thin slits, since the springs need them open: lay the part flat on a mat and cut away from your fingers.

## Cutting from plywood

1. Measure the sheet with calipers in a few places. What is sold as 3 mm is often 2.7 to 3.2 mm. Give that as `--t`.
2. In the SVG, cut the blue holes first, then the red outlines, and engrave what is black, about 0.5 mm deep. The DXF has the layers `CUT` and `ENGRAVE`. The paths already allow for the kerf, so leave kerf offset off in the laser's software, or export with `--kerf 0`.
3. Use an enclosed laser, or glasses rated for its wavelength for everyone in the room. Run the extraction, stay with it while it cuts, and keep an extinguisher within reach.
4. Sand off soot and splinters. Paint with water-based acrylic paint or water-based wood stain, but not in the slots or on what goes into them: even a thin coat makes them tight.

Plywood springs are closer to their limit than printed ones, so bend them gently.

## Assembly

Besides the parts you need about 150 g of coins or metal nuts, or as much sand as fits (about 115 g), in a small bag taped shut.

![parts](steps/00_parts.webp)

### 1. Slide the ribs onto the shelf

_1 pot shelf, 16 pot ribs._ Hold the shelf level. Push each rib straight in from the edge, stepped end up, until it stops. The shelf goes in the slot halfway up the rib's inner side. Work back and forth across the circle.

![step 1](steps/01_ribs.webp)

### 2. Put in the weight and press on the saucer

_1 saucer, the bag._ Turn the pot upside down and lay the bag flat on the shelf, inside the ribs: at most 55 mm across and 30 mm high. Lay the saucer on top, engraved side down. Start the tabs one by one, then press all round until it sits flat. Do not skip the weight, or the plant tips much more easily.

![step 2](steps/02_saucer.webp)

### 3. Press on the rim

_1 pot rim._ Turn the pot the right way up. Start all 16 tabs in the slots, then press down all round. The ribs are now held at both ends.

![step 3](steps/03_rim.webp)

### 4. Lay the leaf collar on the rim

_1 leaf collar._ Engraved side up. Turn it until its 3 slots are right above the 3 slots in the shelf.

![step 4](steps/04_collar.webp)

### 5. Click in the stems

_1 tall stem, 2 short stems._ Pinch a stem's two legs together and feed them through the collar, then through the shelf below. The short stems curve outward, and the tall one leans back over the pot. Push down at the foot until the hooks click under the shelf. To take one out, reach between the ribs, pinch the hooks and lift.

![step 5](steps/05_stems.webp)

### 6. Push a leaf onto each stem

_3 stem leaves._ Slide the slit in the leaf into the forked side shoot, engraved side up. Hold the shoot with your other hand and push near the base of the leaf.

![step 6](steps/06_stem_leaves.webp)

### 7. Cross the two bloom ribs

_1 bloom rib A, 1 bloom rib B._ B is the one with the two long legs. Hold it legs down and drop A onto it, slot down, until the arms are level.

![step 7](steps/07_bloom_ribs.webp)

### 8. Slide on the two big stars

_1 large star, 1 leaf star._ From below, slide the red star over the legs and up against the arms, engraved side up. Slide the green star up against it. They stay loose until the bloom is on its stem, so keep a finger under them.

![step 8](steps/08_stars.webp)

### 9. Add the small star and the centre

_1 small star, 1 centre._ Lay the small star over the top, engraved side up. Pinch the two red tips together and press the yellow centre on until it touches the star.

![step 9](steps/09_centre.webp)

### 10. Push on the bracts

_4 bracts._ Slide the slit in each bract into a forked arm, engraved side up, until it stops. Push near the base, not at the tip.

![step 10](steps/10_bracts.webp)

### 11. Build the other two blooms

Repeat steps 7 to 10 twice. All three blooms are the same.

### 12. Click the blooms onto the stems

The legs go either side of the stem, and the stem's head goes up into the slot between them. Push down on the yellow centre and up on the stem just below the bloom, until it clicks. Do the tall stem first, then the two short ones. If two blooms touch, take one off and turn it half round.

![step 12](steps/12_blooms.webp)

## Using it

- Decoration only. Keep it at least 30 cm from candles and any flame, as the blooms reach out well past the saucer and both PLA and plywood burn. Use only LED lights on it.
- It is not a toy: it has small parts, so keep it away from children under 3.
- Lift it by the pot, not by the blooms. By calculation it tips at about 31° empty and 42° with 150 g in the pot.
