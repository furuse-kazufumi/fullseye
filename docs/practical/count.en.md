# Count and sort: from one photo to the count, the sizes, good or bad, and a report

[日本語](count.md)

Tablets, screws, parts, cells, grains. Give one photo of things laid out side by side. Fullseye counts them, measures each one, sorts good from bad and writes a report. It chooses the settings from the photo and tells you each value and the reason.

## 1. Take the photo

- Use a plain table without scratches or paint, which can be counted as objects. It should clearly differ from the objects in brightness or colour.
- Do not let objects lie on each other. Round ones may touch. Squares and bars that lie face to face are counted as one, so keep them apart.
- Shoot from straight above. An oblique view mixes in side faces and objects behind.
- Make the radius of one object at least 12 pixels.
- Focus, and avoid shadows and strong reflections.

## 2. Type one command

```
pip install fullseye
fullseye count                      # try it on a drawn sample with a known answer
fullseye count photo.jpg --out result
```

To sort, write the rule for a good one.

```
fullseye count photo.jpg --accept "area > 900 and circularity > 0.85"
fullseye count photo.jpg --frame 40,30,300,250
```

`--frame` is left, top, width, height: an object is good when at least half of its area lies in the frame. Without a rule, an object whose area is far from the others is bad. With four objects or fewer, or when all areas are nearly equal, no outlier can be told: the verdict is "not judged", never "good".

If the photo shows parts of one kind only, give a rectangle around one of them. Parts with a waist are then kept whole, and objects that differ in size from the one shown (several together, for example) are named. It is not reliable yet for parts with light and dark faces or on a scratched or stained table (section 5).

```
fullseye count photo.jpg --one 120,80,60,40
```

From Python:

```python
from fullseye.practical import count
r = count.run("photo.jpg", accept="circularity > 0.85", out="result")
print(r["count"], r["good"], r["bad"], r["cut"], [w["code"] for w in r["warnings"]])
```

For an AI, pass the stages in `pipeline.json` to the MCP tool `fullseye_pipeline`. It gets the same regions. The step that sorts good from bad is included only where that step alone gives the answer of `run` (`"judged": true`; what was "not judged" stands in `notes`). With a condition on holes, and where the second look (uneven light, a filled hole, objects that may be several) changed the answer for any object, the file says `"judged": false` and the stages end with counting and measuring: the `labels` of the last stage are all objects, not the good ones. Take good and bad from `verdict` in the same file or from the report. The values were measured in this photo; for another one run `fullseye count` again. Only the `--frame` rule cannot be passed through MCP yet.

## 3. Read the result

| File | Content |
|---|---|
| `report.html` | pictures, count, warnings, settings with reasons, table, all in one file |
| `report.xlsx`, `table.csv` | one row per object |
| `answer.png` | outlines and numbers on the photo |
| `steps.png` | the steps in between, to see where it went wrong |
| `pipeline.json` | the ops and values that were used |

Look at `answer.png` first and check that the outlines lie on the objects. Objects cut by the edge of the photo are counted but not judged. The ±% beside each area says how much the area changes when the threshold moves a little.

Lengths are in pixels. Give the size of one pixel, such as `--spacing 0.05 --unit mm`, to get real units.

## 4. If there is a warning

| Warning | Meaning | What to do |
|---|---|---|
| `background` `contrast` | objects and background are hard to tell apart | plain background, better light |
| `blur` `small` | out of focus, too small | focus, move closer |
| `size` | the place of the outline is unclear, so the area is, too | do not use the area; look in `answer.png` whether one object was cut apart |
| `multiple` | some are more than 1.7 times as large as usual | if they are joined face to face, the count is too low; spread them |
| `slit` | pairs face each other across a narrow gap | if a line or scratch cuts one object in two, the count is too high |
| `left_out` | dimmer places as large as an object were not counted | if they are objects, change `--set level` or even out the light |
| `not_judged` | too little to compare with, so no verdict | write a condition with `--accept` |
| `one` | the rectangle of `--one` holds more than one | draw it around a single one |
| `touching` `crowded` | pieces were cut at necks, and the count depends on it | spread the objects; `--set split=0` if one object has a waist |
| `mixed` | shapes or sizes differ, so the count cannot be confirmed | count by eye in `answer.png`; avoid overlap |
| `unlike` | differs in size from the one shown with `--one` | several together or another thing: look at these numbers |
| `holes` | holes in objects and gaps between them are mixed | `--set holes=fill` or `keep` |
| `filled` | an object has a hole or dark place that the others have not, and was measured with it filled | to look at holes, `--set holes=keep`, or ask for `holes == 0` |
| `dropped` | small ones were taken for dirt | lower `--set min_area` if they are objects |
| `cut` | an object is cut by the edge | get everything in the photo |

Any setting can be fixed with `--set name=value`.

## 5. How far to trust it

Measured on photos with known answers (2026-12-27). "Silent" is the number of photos with a wrong count and no warning.

| Photos | Number | Objects found correctly | Photos with the right count | Silent |
|---|---|---|---|---|
| electrical parts, black cloth, nearly from above (T-LESS) | 108 | 86.5 % | 50 | 0 |
| electrical parts, black cloth, oblique (T-LESS) | 36 | 31 % | 2 | 0 |
| electrical parts, wooden board and others (T-LESS) | 33 | 42 % | 2 | 0 |
| cell nuclei, dense (BBBC039) | 40 | 85 % | 0 | 0 |
| one tablet on a printed surface (pills) | 45 | 26 % | 13 | 0 |

On black cloth 72 objects stayed joined to another, there were 21 pieces too many, 1 piece of dirt was counted, and nothing was missed. Parts lying on a box or on each other cannot be separated by this method, which sees only the outline.

Photos of mixed shapes always get the `mixed` warning: 82 of the black cloth photos, of which 38 had the right count. We looked for a signal that tells right photos from wrong ones and found none that is good enough. For such photos, count by eye in `answer.png`.

`--one` was checked on 54 drawn pictures of 20 equal parts with a waist. With the parts apart, the error of the count is 0 % (67 to 100 % without it). Parts joined by a contact as thick as the waist are not cut, but always named by `unlike`.

On real photos it helps far less. Of 27 photos with two or more equal industrial parts (ITODD), 7 had the right count without `--one` and 13 with it. Every wrong photo had some warning. With `--one`, anything below 35 % of the object shown is left out as a scratch or dirt (10 % otherwise). Most of the mistakes that remain are parts cut at the light and dark of their surface.

When all parts lie face to face in pairs, the sizes cannot show it and there is no warning. Keep them apart, or show a single one with `--one`.

Do not use it on oblique views, patterned backgrounds or objects lying on prints.

Drawn discs (radius 20 pixels, 40 discs, 6 pictures each):

| Condition | Error of the count | Area ratio (median) |
|---|---|---|
| none touching, up to all touching in pairs | 0 % | 1.04 |
| overlap up to 30 % of the radius sum | 0 % | 1.03 to 1.04 |
| overlap of 40 %, 50 % | 2.9 %, 42 % (with a warning) | 1.22, 1.66 |
| uneven light, up to 2 times the step to the objects | 0 % | 1.02 |
| noise, standard deviation up to 0.20 | 0 % | 0.99 to 1.04 |
| radius of 12, 7, 4 pixels | 0 % | 1.07, 1.09, 1.12 |
| blur, sigma 2, 4, 8 pixels | 0 % | 1.04, 1.01, 0.88 (with a warning at 8) |
| sizes vary by ±40 %, some touching | 12 % (with a warning) | 1.04 |

The outline lies 0.2 to 0.4 pixels outside the middle of the edge. So diameters come out about 0.6 to 0.8 pixels too large, and areas 4 % too large at a radius of 20 pixels and 9 % at 7 pixels. That is fine for comparing and sorting, but not for dimensional inspection: use the ops that start with `measure_` for that.

### Bad parts with a hole, and uneven light

With `holes`, `area_holes` or `euler_number` in the condition, or with `--set holes=keep`, no hole is filled before the measurement. An object with a dark place that may be a small hole, or one close to the edge, is "unclear" when the number cannot be told. When the condition does not ask for holes, an object that passes only with a hole filled that the others have not is "unclear". In uneven light every object is also measured at the brightness of its own surroundings; where the two answers differ it is "unclear", or, when only the size is judged, the second answer counts. With a condition on holes, or where the second look changed an answer, `pipeline.json` has no step that sorts good from bad.

Drawn round parts (radius 16 to 24 px, blur sigma 0.4 to 1.1, noise 0 to 0.03); "before" is the version before the review of 1.3.8.

| kind of fault | bad parts that passed (before → now) | good parts called bad or unclear (before → now) |
|---|---|---|
| hole of radius 1.5 to 3.5 px, condition `holes == 0` | 162/162 → 0/162 | 0/212 → 0/212 |
| hole of radius 4 to 12 px, same condition | 87/144 → 0/144 | 0/244 → 0/244 |
| hole with 0.7 to 2.5 px of wall to the edge, same condition | 313/313 → 2/309 | 0/583 → 0/568 |
| washer without its hole, condition `holes == 1` | 0/130 → 0/130 | 122/247 → 0/247 |
| size off by 6 to 15 %, no condition, even light | 3/35 → 3/35 | 4/370 → 4/370 |
| the same, uneven light | 5/46 → 0/46 | 5/335 → 6/335 (5 of them unclear) |

A hole with a wall of 1 px or less can look like a chip in the edge (blur sigma 1: 9 of 24 still passed with 0.7 px of wall, 2 of 24 with 1 px). Holes of a radius below 1.5 px were not tried. To look for small holes, take the parts larger in the photo.

## 6. How it works

Smooth, flatten the background (only if that helps), threshold, fill holes, cut at necks, measure, judge. All of these are existing Fullseye ops; there is no new algorithm. The threshold is the level whose outline lies on the steepest edges. The depth of the cuts is the one that makes the objects most alike in size; if they are not alike, only clear necks are cut.

For photos above 2 megapixels the settings are chosen on a reduced copy and the measurement is made at full size. A 12 megapixel photo takes about 40 seconds, report included.

The studies behind it are `examples/poc_cell_counting.py` and `examples/poc_particle_sizing.py`.
