# The drawing format, version 1

A drawing is one JSON object (UTF-8), or the same as `Drawing` in `fullseye_diagram_format.py` (standard library only). A drawing function decides where
everything goes; whoever shows it only draws. `Drawing.to_json()`, `Drawing.from_json()`, `Drawing.to_svg("light" | "dark")`; `check(drawing)` is the
referee and raises `DrawingError` with one sentence.

```json
{"format": "fullseye-diagram", "version": 1, "kind": "sequence", "title": "Login",
 "elements": [
  {"type": "shape", "id": "web", "x": 0, "y": 0, "w": 90, "h": 40, "form": "round", "role": "accent"},
  {"type": "text", "id": "web.name", "x": 45, "y": 20, "text": "web", "role": "accent", "of": "web"},
  {"type": "shape", "id": "db", "x": 200, "y": 0, "w": 90, "h": 40, "form": "cylinder"},
  {"type": "line", "id": "m1", "points": [[90, 20], [200, 20]], "source": "web", "target": "db", "head": "arrow"}],
 "steps": [{"ids": ["m1"], "text": "web asks db"}]}
```

Units are pixels at 100 %; y goes down. Elements are drawn in their order, the first at the bottom. Fields with their usual value may be left out.
**Every element has an `id`** (text, 1 to 200 characters, used once). Give the same thing the same `id` when the text changes: then it glides to its new
place and keeps its marks. `of` names the element that this one is a part of; a click on a part means the whole.

| Object | Fields (usual value) |
|---|---|
| drawing | `kind` flow, sequence, state, timing, block, other · `title` · `elements` · `steps` · `axis` · `signals` |
| shape | `x y w h` · `form` rect, round, pill, ellipse, diamond, hexagon, cylinder, polygon (rect) · `points` for polygon only · `role` (node) · `fill` `stroke` (by role) · `width` (1.5) · `dash` solid, dash, dot · `alpha` of the fill, 0 to 1 (1) · `image` = a PNG file as base64 text, for the form rect · `of` |
| line | `points` [[x, y], ...], two or more · `source` `target` ids · `head` `tail` none, arrow, open, triangle, dot, circle, cross (none) · `curve` straight, smooth · `role` (plain) · `stroke` · `width` (1.5) · `dash` · `alpha` (1) · `of` |
| text | `x y` (y = middle of the height) · `text`, `\n` breaks the line · `size` (14) · `anchor` start, middle, end (middle) · `bold` `mono` (false) · `width` = most that it may take, a longer text gets smaller (0 = no limit) · `back` = paper behind it, for words on a line (false) · `turn` = read upwards (false) · `role` · `color` · `of` |
| step | `ids` · `text` |
| axis | time `t0`..`t1` at `x0`..`x1`; the cursor runs from `y0` to `y1` · `unit` |
| signal | `id` of the element that draws it · `name` · `times` (never going back) · `levels`, as many: number, text or null = not known. `levels[i]` holds from `times[i]` on |

Roles give the colours for light and dark: node, group, accent, ok, warn, error, note, muted, plain. A colour of your own is `"#rrggbb"` or `"none"` and
is the same in both. Steps: elements of later steps are grey, those of the present step marked, elements in no step stay (a line in no step waits for its ends).

Limits: 50,000 elements, numbers within ±10,000,000 and finite, a text up to 4,000 characters. Unknown fields are an error, so that a wrong name is
noticed; a field of your own begins with `x-`. Such fields may stand in the drawing itself, in an element, a step, the axis and a signal; they are kept
(`extra` in Python) and written again. A reader refuses another `version`.

`text_width(text, size, bold, mono)` estimates a width without a font, for layouts.

One type for the whole package: `as_drawing(value)` turns into it a `Drawing`, its dict or JSON, any object with a method `to_drawing()`, and the
lens and set-up drawings of `optdraw`. `fullseye.show` asks it for every value, so a function that returns one of these has a window, PNG, SVG, PDF, search
and marks without further work. A chart saves itself as `.json` in this format, too.
