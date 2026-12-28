# Measure and judge: compare with a master, get mm and a verdict

[日本語](size.md)

Measures holes, widths and distances in photos and answers OK, NG or unknown. It works by **comparison with a master**, a part whose sizes are known. What the lamp and the chamfer do to an edge is in both photos, so it cancels in the difference.

Try it first on the drawn sample. The true answers are 8.10 mm for hole A (bad) and 5.00 mm for hole B (good).

```
pip install fullseye
fullseye size --lang en
```

> **Decide first.** Sizes longer than 25 mm with a tolerance of ±0.1 mm or less **need 4 round marks on the fixture** (section 4). Without them a slight move of the camera cannot be told from another size, and most answers are "unknown".

## 1. Take the photos

- **Fix** the camera, the lamp and the table. Do not move them in between.
- The master has the same material, surface and **chamfer** as the parts, and calibrated sizes.
- Take **at least 5 photos of the master, laid down again each time**. Then take the parts.
- Lay the part **in the same place and the same way round as the master**; a stop helps. Farther away than 5 % of the longer side of the photo, or 15 degrees, nothing is judged (see "The lens").
- Wipe the edges. With dirt or a chip nothing is judged.
- Take the master again at the start and the end of a shift, and see that the answer is the same.

## 2. Say what to measure

Places are rough, in pixels of the first photo of the master. They are followed when the part is shifted or turned a little.

```json
[{"name": "hole A", "circle": [300, 350, 40], "master": 8.002, "u_master": 0.001, "nominal": 8.0, "tol": 0.05},
 {"name": "hole B", "circle": [700, 350, 25], "master": 5.001, "u_master": 0.001, "nominal": 5.0, "tol": 0.05},
 {"name": "width", "across": [500, 100, 500, 600], "master": 50.010, "u_master": 0.002, "nominal": 50.0, "tol": 0.1},
 {"name": "pitch", "between": ["hole A", "hole B"], "master": 40.0, "u_master": 0.002, "nominal": 40.0, "tol": 0.05}]
```

`circle` is centre and radius, `across` goes from edge to edge, `between` joins two holes. `master` is the calibrated size, `u_master` its standard uncertainty (half of the U on the certificate).

```
fullseye size part.png --master m1.png m2.png m3.png m4.png m5.png --items items.json --edge-tol 0.02 --height-tol 0.1 --distance 300 --lang en
```

The first line says "1 px = about 0.1 mm, the photo shows about 100 x 70 mm". See that this is true: when every number is in cm or inches, nothing else will tell. When only one item has the wrong unit, it is named and refused.

The file may be UTF-8, UTF-16 or Shift-JIS. Unknown words in an item are refused.

A single place needs no file:

```
fullseye size part.png --master m1.png m2.png m3.png m4.png m5.png --circle 300,350,40 --master-size 8.002 --u-master 0.001 --nominal 8 --tol 0.05
```

## 3. Give the tolerances of the chamfer and the thickness

A chamfer or rounding that differs between master and part looks like another size, and a photo cannot tell the two apart. Give the tolerance from the drawing with `--edge-tol` (mm): it becomes part of U.

A part thicker than the master has its edges nearer to the camera and looks larger. Give the tolerance of the thickness with `--height-tol` (mm) and the distance from the camera to the part with `--distance` (mm); both are needed. Size × tolerance / (distance − tolerance) is added to U in full. It is not averaged as a root of squares like the other parts, because all parts of a lot may be thicker together.

Without them every verdict carries "(differences in chamfer and thickness were not looked at)"; with one of the two, the other is named. Use such an OK only when the part has been checked in another way.

## 4. Put marks on the fixture (required above 25 mm with ±0.1 mm or less)

When the camera moves a little, a photo alone cannot tell a nearer camera from a larger part, and more answers are unknown. Put at least 4 round marks on the fixture, around the part, and give their places. They must lie at the height of the edges that are measured (see below for the error when they do not).

```
fullseye size part.png --master m1.png m2.png m3.png m4.png m5.png --items items.json --anchor 40,40,16 960,40,16 40,660,16 960,660,16
```

The error from a different height follows from these formulas. D is the distance from the camera to the measured edges.

- marks higher than the edges by h: error = size × (share by which the camera came nearer) × h / D
- a part thicker than the master by h, its edges nearer to the camera: error = size × h / D

Examples for D = 300 mm (pinhole camera, checked by projection as well as by the formula):

| Size | marks 1 mm higher, camera 1 % nearer | part 1 mm thicker | part 0.1 mm thicker |
|---|---|---|---|
| 8 mm | 0.3 µm | 27 µm | 2.7 µm |
| 50 mm | 1.7 µm | 167 µm | 17 µm |

**Mind the thickness of the part more than the height of the marks.** Marks cannot tell another thickness from a larger part, either: give `--height-tol` and `--distance`. If U becomes too large, move the camera away or use a telecentric lens.

**Look whether the part lies flat.** The marks show what the camera did, not a chip under one side of the part. A part that leans is nearer on one side and looks shorter as a whole: at 300 mm and 2 degrees a distance of 18 mm is wrong by about 0.03 mm. This is seen in how the part narrows to one side and in its holes, which become oval, and is added to U (`tilt` in the table). From about 1 degree on a note says so:

```
note: pitch: the part seems to lean against the fixture, U was made larger for it: look whether something lies under the part
```

Take the part up, wipe the fixture and take the photo again. With widths only, the tilt is taken from the outline, and a part that is longer by just what the tilt hides is not seen: put a hole into the list as well, even without a tolerance. How far the whole part is lifted without leaning is not seen; that belongs to `--height-tol`.

Two marks do not show a tilt, so fewer than 4 are refused. Without marks, fix the camera and the table firmly.

## 5. The lens

A lens draws the middle and the corners of a photo in slightly different sizes. When the part lies where the master lay, both are drawn alike and it cancels. When it lies elsewhere, a part of it stays. Marks on the fixture do not move, so they do not show this.

Examples of the error for a photo of 100 x 70 mm and 1 % distortion at the corner; 3 % gives about three times as much:

| Size | Place | 1 mm away | 5 mm away |
|---|---|---|---|
| 8 mm | a third from the left | -2.5 µm | -11 µm |
| 8 mm | near the corner | 5 µm | 27 µm |
| 40 mm (pitch) | middle | 0.3 µm | 8 µm |
| 50 mm | 10 mm from the middle | 3 µm | 17 µm |

How far the part lies away and how far it is turned is measured in the photo, and the effect of the lens is added to U (`lens` in the table). When it is not given, 3 % at the corner is allowed for. Give the number from the data sheet, such as `--lens 0.5`. With a lens that bends more than this, U is too small.

## 6. Read the answer

| Verdict | Meaning |
|---|---|
| OK | all of value ± U lies inside of the tolerance |
| NG | all of value ± U lies outside, also when U is wider than the tolerance |
| unknown | a limit lies inside of U, the tolerance is narrower than U, or the photo was not taken like the master; the reason stands beside it |

U covers 95 %. The table names its largest part:

| Part | What it is | How to make it smaller |
|---|---|---|
| `repetition` | scatter of the master laid down again | more photos of the master, a fixed table, a nearer camera |
| `master` | calibration of the master | a better calibration |
| `scale` | mm in a pixel | a master of nearly the size of the part |
| `sight` | the edges look different | the same light |
| `view` | the camera moved: the largest stretch seen anywhere in the photo; a little is added even when none is seen | fix camera and table, put marks on the fixture |
| `edge form` | from `--edge-tol` | a narrower tolerance of the chamfer |
| `lens` | distortion of the lens and another place | the same place as the master, `--lens` |
| `height` | from `--height-tol`, added to U in full | a camera farther away, a telecentric lens |
| `tilt` | with marks: the part leans against the fixture; a little is always there | nothing under the part |

**When it says "the edge does not look like that of the master".** The brightness across the edge is compared with the master. When only the chamfer is brighter, one side shines, or the finish differs, the edge seems to lie elsewhere even though the photo as a whole is as bright as before. A small difference is added to U; above the limit nothing is judged. Then:

1. Put the lamp back to where it was for the master, and take master and part again one after the other.
2. Focus as for the master.
3. When finish or chamfer of the part differ, use a master with the finish of the part. When only the width of the chamfer differs, give its tolerance with `--edge-tol`.

**When it says "the edge is blunter (sharper) than that of the master".** A chamfer 0.05 mm wider makes the edge a little blunter and the size wrong by about 0.05 mm. A focus that is a little off, or a movement, makes the edge blunter in the same way, and the photo cannot tell which it was. So U is made larger by what another chamfer would do. When that U still fits the tolerance, the part is judged and a note is added; otherwise the answer is unknown.

```
note: A, B: the edge is blunter than that of the master, U was made larger for it. Chamfer, focus or movement may be the cause: look at the part
```

1. Look at the chamfer of the part beside the master. When it differs, use a master with the same chamfer, or give its tolerance with `--edge-tol`.
2. When it is the same, check the focus and the table, and take the photo again.
3. Take 5 photos of the master, laid down again each time. A change smaller than the masters show among themselves does not count.

Some differences are still not found: at 0.1 mm per pixel, up to about 0.04 mm in the width of the chamfer, and up to about 0.06 mm when the master has no chamfer. With a dark chamfer (as dark as the hole), or when a flat chamfer became a rounded edge, larger ones (0.09 mm) were missed too (section 7). Give them with `--edge-tol`.

How far brightness, focus, tilt (roundness), place, turn and the bumps of the edge are from the master is given in numbers beside their limits (a table in the report, `checks` in `result.json`). Only for a blunter or sharper edge (`blunt`) U is made larger instead. Above any other limit nothing is judged, nor with a single photo of the master.

`size_out` holds the report (`report.html`, `report.xlsx`), the table (`table.csv`), the answer for programs (`result.json`), the measured edges (`answer.png`) and a chart with the tolerance as a band and U as a bar (`chart.png`).

Without a master, `--mm-per-px 0.1` gives three digits only, such as "about 8.31 mm". How far off it is is not known, so there is no U and never OK or NG.

An AI gets the same answer from the MCP tool `fullseye_measure_size`.

## 7. How far to trust it

Measured on 2026-12-27. Drawn plates (holes 8, 5, 3 mm, width 50 mm, pitch 40 mm, 0.1 mm per pixel, tolerance ±0.05 mm), against the true sizes:

| Condition | Largest error without a master | Largest error with a master | Wrong verdicts |
|---|---|---|---|
| taken like the master (chamfer 0 to 0.4 mm) | 0.009 to 0.438 mm | 0.003 to 0.016 mm | 0 |
| other light or blur for the part | 0.22 mm | 0.013 mm | 0 |
| camera moved for the part | 0.40 mm | 0.50 mm | 0 (mostly unknown) |
| chamfer of the part differs by 0.1 mm, no `--edge-tol` | 0.11 to 0.32 mm | 0.11 mm | **7 to 8 of 30** |
| the same with `--edge-tol 0.1` | 0.11 to 0.32 mm | 0.11 mm (median U 0.23 mm) | 0; at ±0.05 mm all are unknown, at ±0.4 mm 8 to 11 of 30 are judged |

With 4 marks on the fixture (`--anchor`), 30 items each, no wrong verdict:

| Camera | No marks: largest error / unknown | With marks: largest error / unknown |
|---|---|---|
| not moved | 0.010 mm / 16 | 0.010 mm / 3 |
| 0.3 % nearer | 0.161 mm / 18 | 0.011 mm / 2 |
| 1 % nearer | 0.502 mm / 28 | 0.009 mm / 0 |
| tilted by 2 degrees | 0.061 mm / 22 | 0.010 mm / 1 |

With marks the true size lay outside of U for 1 or 2 of 30 (U covers 95 %). These numbers and those for the thickness below are from before the tilt of the part was put into U; with marks more answers are unknown now (last tables of this section). The marks were drawn at the height of the measured edges; this has not been checked on a real fixture yet.

Parts of another thickness than the master (camera at 300 mm). Each row has 84 cases, half at ±0.05 mm and half at ±0.4 mm, most of them placed only 0.02 mm from a limit.

| Thickness | Size | Marks | Not given: wrong / judged | Given: wrong / judged |
|---|---|---|---|---|
| +0.1 mm | 8 mm | no | 0 / 68 | 0 / 68 |
| +0.1 mm | 8 mm | yes | 0 / 80 | 0 / 68 |
| +0.1 mm | 50 mm | no | 0 / 25 | 0 / 20 |
| +0.1 mm | 50 mm | yes | 0 / 60 | 0 / 39 |
| -0.1 mm | 8 mm | no | 0 / 68 | 0 / 64 |
| -0.1 mm | 8 mm | yes | 0 / 80 | 0 / 80 |
| -0.1 mm | 50 mm | no | 0 / 20 | 0 / 18 |
| -0.1 mm | 50 mm | yes | 0 / 60 | 0 / 35 |
| +1.0 mm | 8 mm | no | 0 / 48 | 0 / 18 |
| +1.0 mm | 8 mm | yes | 12 / 60 | 0 / 54 |
| +1.0 mm | 50 mm | no | 0 / 10 | 0 / 2 |
| +1.0 mm | 50 mm | yes | 30 / 54 | 0 / 14 |
| -1.0 mm | 8 mm | no | 0 / 54 | 0 / 18 |
| -1.0 mm | 8 mm | yes | 16 / 60 | 0 / 54 |
| -1.0 mm | 50 mm | no | 0 / 10 | 0 / 1 |
| -1.0 mm | 50 mm | yes | 30 / 54 | 0 / 16 |

Measured again on parts and conditions drawn up separately by a reviewer, tolerance ±0.05 mm, sizes 0 to 0.05 mm from a limit:

| Photo of the part | wrong / judged / all | true size within U |
|---|---|---|
| like the master | 0 / 40 / 60 | 100 % |
| light uneven by 30 % | 0 / 16 / 60 | 100 % |
| twice the blur | 0 / 5 / 60 | 100 % |
| camera 0.3 % nearer | 0 / 24 / 60 | 100 % |
| camera tilted by 2 degrees | 0 / 10 / 60 | 100 % |
| 0.3 % nearer, with marks | 0 / 40 / 60 (47) | 100 % |
| tilted by 2 degrees, with marks | 0 / 36 / 60 (45) | 100 % |
| tilted by 5 degrees, with marks | 0 / 32 / 60 (43) | 100 % (80 %) |
| part 3.6 mm away | 0 / 27 / 60 | 100 % |
| part 7 mm away | 0 / 0 / 60 | 100 % |
| lens 3 %, 3.6 mm away, with marks | 0 / 32 / 50 | 100 % |
| dirt of 0.6 mm on the edges | 0 / 8 / 60 | 100 % |
| dirt of 1.6 mm on the edges | 0 / 2 / 60 | 80 % |

The three rows with marks near the top were measured again on 2026-12-28, after the tilt of the part was put into U; the numbers before stand in brackets.

Before and after U was made larger for blunter and sharper edges: 1221 new photos, drawn with other lamps, plates, random numbers and chamfers than those that set the limits, with `--edge-tol 0.01`; 3 items each, tolerance ±0.05 mm, sizes up to twice the tolerance away. All tables above were measured before it was added.

| Part | Items | Judged: before → after | Judged and wrong (outside U, or OK and NG swapped): before → after | Upper limit of the rate after (95 %) |
|---|---|---|---|---|
| like the master (light, place, turn, noise; chamfer within ±0.01 mm) | 1260 | 365 → 359 | 0 → 0 | 0.2 % |
| light uneven by 8 to 25 % | 288 | 26 → 26 | 0 → 0 | 1.0 % |
| 0.1 to 0.6 px more blur (four forms) | 720 | 185 → 106 | 0 → 0 | 0.4 % |
| chamfer differs by 0.03 to 0.15 mm | 975 | 102 → 1 | 93 → 0 | 0.3 % |
| the same, the edge of the part is rounded (0.055 to 0.09 mm) | 225 | 34 → 7 | 33 → 7 | 5.8 % |
| master without a chamfer, part with 0.03 to 0.15 mm | 150 | 47 → 8 | 36 → 2 | 4.1 % |

Of the 450 photos with another chamfer, 126 had a wrong verdict before and 8 after (upper limit 3.2 %); 7 of the 8 were not called blunter or sharper either. OK and NG were swapped in 58 photos before and 5 after. The price: blurred photos are more often unknown although they were measured correctly. With ±0.2 mm 443 of the 720 blurred items are judged (669 before).

The table counts verdicts. Values outside of U, judged or not: 259 of 975 before and 10 after with a flat chamfer (by up to 0.015 mm), 68 of 225 before and 20 after with a rounded edge (by up to 0.05 mm). All 10 are widths under a lamp from the side, where one chamfer is as dark as the ground.

On a steady table 3 photos of the master do nearly as well as 5. When the focus wanders from photo to photo, 2 photos left 22 of 153 items silently wrong, 3 left 12, 4 left 4, and 5 left 2: take 5.

A part or a camera that is tilted by 0 to 8 degrees, before and after the tilt of the part was put into U: 264 new photos drawn through a pinhole camera at 60, 150, 300 and 1000 mm (a plate of 28 × 23 mm resting on its lowest corner, other sizes and noise than those the rule was made with), five items each, tolerance ±0.05 mm. In a third of them the part is larger by just what the tilt hides.

| Tilted | Marks | True size within U: before → after | Judged: before → after | Wrong: before → after |
|---|---|---|---|---|
| nothing | yes | 100 % → 100 % | 42 → 36 of 60 | 0 → 0 |
| the camera | yes | 98.8 % → 100 % | 236 → 203 of 410 | 0 → 0 |
| the part | yes | 37.9 % → 100 % | 213 → 37 of 420 | 85 → 0 |
| both | yes | 34.6 % → 100 % | 211 → 26 of 410 | 100 → 0 |
| any | no | 98.9 % → 99.7 % | 170 → 166 of 1320 | 0 → 1 |

| Angle, with marks | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 8 |
|---|---|---|---|---|---|---|---|---|
| within U before | 100 % | 73 % | 65 % | 57 % | 53 % | 52 % | 50 % | 48 % |
| within U after | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |

With marks 0 of 302 verdicts were wrong after (upper limit 1.0 %). In other photos, with part and camera leaning in different directions (720 values), 9 lay outside of U before and 1 after (by 1.08 times U); no verdict was wrong before or after. When the camera and the part both lean, the higher side of the part also moves sideways in the photo, and a length can look longer. This goes into U too, and what a part leans by more than the photos of the master show is added in full, not as a sum of squares. The price: a part that leans is nearly always unknown, and also for a part that lies flat U is larger, for a distance of 17 mm 0.015 → 0.019 mm (median). When a part leans by 2 degrees or more, do not rely on U: lay it down again and take the photo again.

From 60 mm away, with a tilt of 5 degrees or more, the marks or a hole may not be found, and the check is refused.

Dirt and chips are looked for in 24 pieces of the edge. What is narrower than half a piece is not found (at a hole of 8 mm a chip 0.4 mm wide was missed, one of 0.8 mm was found). Its effect on the size is small, but this is no test for chips. Rounded corners cannot be measured. When the master itself has other sizes than its certificate says, no photo shows it.

Real photos: circuit boards of one kind under a fixed camera (VisA). Their sizes are not known, so the check is that equal parts differ by less than U. On a board first seen after the rules were fixed, about 97 % of 2223 comparisons did. The worst, a small hole 34 pixels wide, reached 89 %.
