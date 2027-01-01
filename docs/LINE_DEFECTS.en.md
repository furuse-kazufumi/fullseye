<!-- i18n-source-sha: 2fbbe18a37ef -->
# Finding scratches: line_defects and scratch_regions

[日本語](LINE_DEFECTS.md) · **English**

`line_defects` measures scratches, cracks and fibres one by one; `scratch_regions` returns them as regions. They look at different sides by default:
`line_defects` at both, `scratch_regions` at **dark scratches only**. The answer of either says which in `polarity`.

```python
import fullseye as fs
r = fs.ledger.line_defects(image)                    # with good images: reference=[good, good, good, ...]
r = fs.ledger.line_defects(image, search="thorough") # misses less (read the limits below first)
for line in r["lines"]:
    print(line["ends_rc_px"], line["length_px"], line["width_px"], line["contrast"], line["note"])
print(r["unexamined"], r["detectable"], r["notes"])  # places not examined, how faint a scratch would have been seen
```

## Two ways to search

- The default (`search="normal"`) gives the answers of 1.4.2. Without good images a scratch of the other brightness or the edge of a part lifts the threshold,
  and clear scratches are missed. `unexamined` is the number of places that stand well out of the noise but stay under the threshold; when it is not 0 a note says so.
  The note is no sign of a scratch: without any scratch it came on all of 150 pictures with edges or letters, and on 2 of 180 others (drawn pictures). On photographs of real surfaces without a scratch it came on about half.
- `search="thorough"` examines such places too, and every scratch that the default finds is in its answer. On drawn pictures it misses far fewer scratches, on photographs of real surfaces only a few less (found of 369: default 19, `thorough` 36). It gives edges and letters as scratches more often.
- **For one kind of part with letters or marks on it, compare with good images** (`reference=` with 3 or more good parts in the same position).
  On 24 drawn pictures with letters (8 good images, up to 0.4 px out of place) the pictures with a false line went from 24 to 0, and 21 of 24 scratches were found.
- **On plates with rows of holes, comparing with good images misses more.** Under the same conditions 5 of 24 scratches were found with good images, 8 with the default and
  16 with `thorough`. Use `thorough` there, and leave the holes out with `region=` if you can. Scratches are still missed.

## Reading the answer

- `detectable["contrast"]` (only with `search="thorough"`, else None): a straight scratch 30 px long and 2 px wide is found in about 9 of 10 cases from this many gray levels;
  `contrast_worst` is the value in the hardest direction. With such scratches put into 144 drawn pictures 137 (95 %) were found; another check gave 86 % (89 % without JPEG).
  Take it as about 9 in 10, no closer. In a picture with many scratches the others lift the threshold and this value (about 2 times with 16 on 300 x 300 px, 2 to 3 times with 30). It is None for a picture without noise (one colour). No line does not mean no scratch: it means none stronger than this was seen.
- `contrast`: the contrast of the scratch. The averaging of a pixel makes it read about 35 % low at a width of 1 px and 8 % at 2 px. `search="thorough"` puts that back; `contrast_peak` is the value before.
- `contrast_resolved` is False (only `thorough`): under 2 px, or with much blur, width and contrast cannot be told apart safely. `width_est_px` is an estimate of the width. `depth_px` (contrast x width) stays good.
- `other_regions`: places above the threshold that are not reported as scratches, with the `reason` (the edge of a part, a band between two edges, lines that look like letters or a pattern, ...).
  With `thorough` and no good images, real scratches can end there too: when a note says "many edges, letters or patterns", look at them.

## Limits

**On photographs of real surfaces both ways to search miss most scratches.** Measured with `line_defects` on public photographs (`scratch_regions` with `thorough` was not tried on photographs).
A scratch counts as found when the answer covers 50 % or more of the marked line. Try it on your own photographs before you use it on real parts.

| real photographs, no good images | found, default | found, `thorough` | line on a picture without a scratch, default | same, `thorough` | source |
|---|---|---|---|---|---|
| Aluminium plates with a hairline finish | 0 / 60 | 5 / 60 | 15 / 40 | 24 / 40 | [Fordatis 412](https://fordatis.fraunhofer.de/handle/fordatis/412) (MIT) |
| Cracks in concrete railway sleepers | 1 / 222 | 3 / 222 | 13 / 30 | 20 / 30 | [Zenodo 23353400](https://zenodo.org/records/23353400) (CC BY 4.0) |
| Cracks in plaster walls | 9 / 54 | 18 / 54 | - | - | [Zenodo 23735697](https://zenodo.org/records/23735697) (CC BY 4.0) |
| Cracks in sawn wood | 9 / 33 | 10 / 33 | 4 / 17 | 14 / 17 | [Zenodo 4694695](https://zenodo.org/records/4694695) (CC BY 4.0) |
| **together** | **19 / 369** | **36 / 369** | **32 / 87** | **58 / 87** | |

- In the sleeper pictures one crack is marked in many short pieces: 222 of the 369 lines. Without them the default found 18 of 147 and `thorough` 33.
- `scratch_regions` with its defaults (dark lines only) found 11 of 315 lines (the walls were not tried) and gave a region on 5 of the 87 pictures without a scratch.
- On woollen fabric ([Zenodo 22150068](https://zenodo.org/records/22150068), CC BY 4.0; counted apart because only boxes are marked) the default found 6 of 37 and `thorough` 7.
- On 20 and 20 of the metal pictures, comparing with 4 good images (`reference=`) cut the pictures without a scratch that got a line from 7 to 1 of 20, but only 3 of 31 scratches were found (default 0, `thorough` 5).
- `unexamined` is no sign of a missed scratch: of 127 photographs without one it was above 0 on 61 with the default and on 54 with `thorough`.
- `thorough` took up to 161 seconds on a metal picture.

The next tables are from **drawn pictures**: 600 without good images (180 x 200 px, 626 scratches 0.5 to 6 px wide, 3 to 15 times as strong as the spread of the ground).
A scratch counts as found when the answer's region, 2 px wider, covers 30 % or more of its true centre line.

| | default (as 1.4.2) | `thorough` |
|---|---|---|
| missed | 316 / 626 | 57 / 626 |
| of these 0.5 px wide | 72 / 94 | 36 / 94 |
| of these with a round edge in the picture | 94 / 102 | 26 / 102 |

Pictures with edges or holes were measured on another set too (1 to 3 scratches in each).

| missed | default (as 1.4.2) | `thorough` |
|---|---|---|
| disc, ring, two discs, polygon | 109 / 116 | 30 / 116 |
| plate with rows of holes | 22 / 29 | **16 / 29** |

Pictures without a scratch were measured on another 360 (12 kinds, 30 each). The numbers are pictures with one false line or more.

| no scratch in the picture | default (as 1.4.2) | `thorough` |
|---|---|---|
| plain, slope, weave, streaks (120) | 3 | 3 |
| grain (30) | 2 | 2 |
| disc, ring, two discs, polygon (120) | 8 | 15 |
| plate with rows of holes (30) | 6 | 6 |
| JPEG of low quality (30) | 2 | 4 |
| letters (30) | 0 | **11** |

Together 21 of 360 pictures with the default and 41 with `thorough`. The points below are about `thorough`.

- **Do not use it on pictures with letters.** Letters were given as scratches on 11 of 30 pictures without one, and 19 of 24 scratches among letters were missed.
  Give 3 or more good images as `reference=`, or keep to a part without letters with `region=`.
- On parts with many corners, edges or holes it still misses scratches and gives false ones. Do not take an answer without a line as proof of a good part.
- Of a net of cracks or a bundle of parallel scratches, only what the default finds is sure to be given as scratches; the rest can be taken for letters or a pattern and end in
  `other_regions` (of bundles of 8 or more at 9 px neither way gave one). The first note then tells how many were set apart and says "look at other_regions".
- In a strongly compressed JPEG a faint scratch cannot be told from the blocks. Save pictures for inspection without compression.
- A scratch on an edge or a few px from it can be missed. `detectable` does not hold there.
- The `contrast` of a scratch under 1 px wide is that of one 1 px wide: about half the true one at 0.5 px.
- The blur of the lens is not known and not put back: the `contrast` of a thin scratch in a blurred picture reads low.
- More than 12 equally strong lines per 180 x 200 px in the ground are taken for its texture, and the threshold stays high.
- Scratches up to about 10 px wide are found without changing `widths_px`. For wider ones let `widths_px` reach their width.
- The waiting time is about 1.9 times that of the default on pictures with edges or letters (median of 210, 4.0 at most) and 1.1 times on others (2.6 at most).
- In a picture without noise (a drawing) one scratch can be given more than once, and a picture that is only a gentle ramp of light can give many lines. The second holds for the default too.
- The numbers of this section from the second table on are from drawn pictures.
