# Measure and judge: compare with a master, get mm and a verdict

[日本語](size.md)

Measures holes, widths and distances in photos and answers OK, NG or unknown. It works by **comparison with a master**, a part whose sizes are known. What the lamp and the chamfer do to an edge is in both photos, so it cancels in the difference.

Try it first on the drawn sample. The true answers are 8.10 mm for hole A (bad) and 5.00 mm for hole B (good).

```
pip install fullseye
fullseye size --lang en
```

## 1. Take the photos

- **Fix** the camera, the lamp and the table. Do not move them in between.
- The master has the same material, surface and **chamfer** as the parts, and calibrated sizes.
- Take **at least 5 photos of the master, laid down again each time**. Then take the parts.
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

A single place needs no file:

```
fullseye size part.png --master m1.png m2.png m3.png m4.png m5.png --circle 300,350,40 --master-size 8.002 --u-master 0.001 --nominal 8 --tol 0.05
```

## 3. Give the tolerances of the chamfer and the thickness

A chamfer or rounding that differs between master and part looks like another size, and a photo cannot tell the two apart. Give the tolerance from the drawing with `--edge-tol` (mm): it becomes part of U.

A part thicker than the master has its edges nearer to the camera and looks larger. Give the tolerance of the thickness with `--height-tol` (mm) and the distance from the camera to the part with `--distance` (mm); both are needed. Size × tolerance / (distance − tolerance) is added to U in full. It is not averaged as a root of squares like the other parts, because all parts of a lot may be thicker together.

Without them every verdict carries "(differences in chamfer and thickness were not looked at)"; with one of the two, the other is named. Use such an OK only when the part has been checked in another way.

## 4. Put marks on the fixture (recommended)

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

Two marks do not show a tilt, so fewer than 4 are refused. Without marks, fix the camera and the table firmly.

## 5. Read the answer

| Verdict | Meaning |
|---|---|
| OK | all of value ± U lies inside of the tolerance |
| NG | all of value ± U lies outside |
| unknown | a limit lies inside of U, the tolerance is narrower than U, or the photo was not taken like the master; the reason stands beside it |

U covers 95 %. The table names its largest part:

| Part | What it is | How to make it smaller |
|---|---|---|
| `repetition` | scatter of the master laid down again | more photos of the master, a fixed table, a nearer camera |
| `master` | calibration of the master | a better calibration |
| `scale` | mm in a pixel | a master of nearly the size of the part |
| `sight` | the edges look different | the same light |
| `view` | the camera moved; a part that is larger as a whole looks the same | fix camera and table, put marks on the fixture |
| `edge form` | from `--edge-tol` | a narrower tolerance of the chamfer |
| `height` | from `--height-tol`, added to U in full | a camera farther away, a telecentric lens |

How far brightness, focus and tilt (roundness) are from the master is given in numbers beside their limits (a table in the report, `checks` in `result.json`). Above a limit nothing is judged, nor with a single photo of the master.

`size_out` holds the report (`report.html`, `report.xlsx`), the table (`table.csv`), the answer for programs (`result.json`), the measured edges (`answer.png`) and a chart with the tolerance as a band and U as a bar (`chart.png`).

Without a master, `--mm-per-px 0.1` gives three digits only, such as "about 8.31 mm". How far off it is is not known, so there is no U and never OK or NG.

An AI gets the same answer from the MCP tool `fullseye_measure_size`.

## 6. How far to trust it

Measured on 2026-12-27. Drawn plates (holes 8, 5, 3 mm, width 50 mm, pitch 40 mm, 0.1 mm per pixel, tolerance ±0.05 mm), against the true sizes:

| Condition | Largest error without a master | Largest error with a master | Wrong verdicts |
|---|---|---|---|
| taken like the master (chamfer 0 to 0.4 mm) | 0.009 to 0.438 mm | 0.003 to 0.016 mm | 0 |
| other light or blur for the part | 0.22 mm | 0.013 mm | 0 |
| camera moved for the part | 0.40 mm | 0.50 mm | 0 (mostly unknown) |
| chamfer of the part differs by 0.1 mm, no `--edge-tol` | 0.11 to 0.32 mm | 0.11 mm | **10 of 30** |
| the same with `--edge-tol 0.1` | 0.11 to 0.32 mm | 0.11 mm (median U 0.23 mm) | 0; at ±0.05 mm all are unknown, at ±0.4 mm 11 of 30 are judged |

With 4 marks on the fixture (`--anchor`), 30 items each, no wrong verdict:

| Camera | No marks: largest error / unknown | With marks: largest error / unknown |
|---|---|---|
| not moved | 0.010 mm / 10 | 0.010 mm / 1 |
| 0.3 % nearer | 0.161 mm / 17 | 0.011 mm / 2 |
| 1 % nearer | 0.502 mm / 28 | 0.009 mm / 0 |
| tilted by 2 degrees | 0.061 mm / 18 | 0.010 mm / 1 |

With marks the true size lay outside of U for 1 or 2 of 30 (U covers 95 %). The marks were drawn at the height of the measured edges; this has not been checked on a real fixture yet.

Parts of another thickness than the master (camera at 300 mm). Each row has 84 cases, half at ±0.05 mm and half at ±0.4 mm, most of them placed only 0.02 mm from a limit.

| Thickness | Size | Marks | Not given: wrong / judged | Given: wrong / judged |
|---|---|---|---|---|
| +0.1 mm | 8 mm | no | 0 / 68 | 0 / 68 |
| +0.1 mm | 8 mm | yes | 0 / 68 | 0 / 68 |
| +0.1 mm | 50 mm | no | 0 / 27 | 0 / 25 |
| +0.1 mm | 50 mm | yes | 0 / 60 | 0 / 49 |
| -0.1 mm | 8 mm | no | 0 / 68 | 0 / 68 |
| -0.1 mm | 8 mm | yes | 0 / 80 | 0 / 80 |
| -0.1 mm | 50 mm | no | 0 / 25 | 0 / 25 |
| -0.1 mm | 50 mm | yes | 0 / 60 | 0 / 43 |
| +1.0 mm | 8 mm | no | 0 / 50 | 0 / 20 |
| +1.0 mm | 8 mm | yes | 24 / 60 | 0 / 54 |
| +1.0 mm | 50 mm | no | 2 / 16 | 0 / 3 |
| +1.0 mm | 50 mm | yes | 30 / 54 | 0 / 18 |
| -1.0 mm | 8 mm | no | 0 / 54 | 0 / 18 |
| -1.0 mm | 8 mm | yes | 16 / 60 | 0 / 54 |
| -1.0 mm | 50 mm | no | 0 / 16 | 0 / 3 |
| -1.0 mm | 50 mm | yes | 30 / 54 | 0 / 16 |

Real photos: circuit boards of one kind under a fixed camera (VisA). Their sizes are not known, so the check is that equal parts differ by less than U. On a board first seen after the rules were fixed, about 97 % of 2380 comparisons did. The worst, a small hole 34 pixels wide, reached 89 %.
