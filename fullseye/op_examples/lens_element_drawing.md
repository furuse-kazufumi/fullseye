# lens_element_drawing — レンズの製作図(ISO 10110) / Lens manufacturing drawing (ISO 10110)

op: `optdraw.lens_element_drawing` · 例 5 本 / 5 examples

表記は ISO 10110 の公開の解説で確かめた範囲(規格の本文は写していない)。

## 単レンズの製作図 / Drawing of a single lens

やりたいこと: 単レンズの製作図。`lens_element_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Drawing of a single lens with `lens_element_drawing` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

d = OD.lens_element_drawing(system)
open("singlet_element.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
print(d["values"]["surfaces"])                       # [0, 1]
assert d["values"]["surfaces"] == [0, 1]
```

## 複数枚のレンズを 1 枚ずつ製作図に / One drawing per element of a multi-element lens

やりたいこと: 複数枚のレンズを 1 枚ずつ製作図に。`lens_element_drawing` を使う走る例(コピーしてそのまま動く)。
Task: One drawing per element of a multi-element lens with `lens_element_drawing` (runnable as is).

```python
import raytrace as RT

# Cooke triplet (SK16 / F2 / SK16): R, thickness to the next surface, medium after the surface, clear semi-aperture
system = RT.lens_system([
    {"R": 21.48, "t": 2.0, "n": "SK16", "ap": 6.5}, {"R": -124.1, "t": 5.26, "n": 1.0, "ap": 6.5},
    {"R": -19.1, "t": 1.25, "n": "F2", "ap": 5.0}, {"R": 22.0, "t": 4.69, "n": 1.0, "ap": 5.0},
    {"R": 328.9, "t": 2.25, "n": "SK16", "ap": 6.0}, {"R": -16.7, "t": None, "n": 1.0, "ap": 6.0},
], stop=3, field=10.0)
import optdraw as OD

groups = OD.lens_section_drawing(system)["meta"]["groups"]   # レンズ(接合は 1 群)ごとの面 / surfaces per element
for element, surfaces in enumerate(groups):
    d = OD.lens_element_drawing(system, element=element)       # errors are not swallowed / 失敗は握りつぶさない
    assert d["values"]["surfaces"] == surfaces
    open("triplet_element_%d.svg" % element, "w", encoding="utf-8").write(OD.drawing_svg(d))
print(groups)                                        # [[0, 1], [2, 3], [4, 5]]
assert len(groups) == 3
```

## 接合レンズの組図 / Assembly drawing of a cemented doublet

やりたいこと: 接合レンズの組図。`lens_element_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Assembly drawing of a cemented doublet with `lens_element_drawing` (runnable as is).

```python
import raytrace as RT

# cemented doublet (接合レンズ): BK7 then F2 glued at R = -44.64 (no air gap = one cemented group)
system = RT.lens_system([{"R": 61.47, "t": 6.0, "n": "BK7", "ap": 12.5},
                         {"R": -44.64, "t": 2.5, "n": "F2", "ap": 12.5},
                         {"R": -129.0, "t": None, "n": 1.0, "ap": 12.5}], stop=0, field=2.0)
import optdraw as OD

d = OD.lens_element_drawing(system, element=0)       # the cemented group is one element
open("doublet_assembly.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert d["values"]["cemented"] is True and d["values"]["surfaces"] == [0, 1, 2]
```

## 非球面レンズの製作図(sag の表つき) / Aspheric lens with an ISO 10110-12 sag table

やりたいこと: 非球面レンズの製作図(sag の表つき)。`lens_element_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Aspheric lens with an ISO 10110-12 sag table with `lens_element_drawing` (runnable as is).

```python
import raytrace as RT

# first surface: conic k = -0.6 plus even terms A4, A6, A8 ("asph" starts at the r^4 term)
system = RT.lens_system([{"R": 30.0, "t": 6.0, "n": "BK7", "ap": 10.0, "k": -0.6, "asph": [0.0, -2e-6, 1e-9]},
                         {"R": -200.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0, field=3.0)
import optdraw as OD

d = OD.lens_element_drawing(system)
table = d["values"]["sag_tables"][1]                 # surface number 1 (ISO numbering starts at 1)
print(table[5])                                      # [height mm, sag mm]
open("asphere_element.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
assert len(table) == 11 and abs(table[5][1] - 0.38697) < 1e-4
```

## 公差を付けた製作図 / Drawing with tolerances

やりたいこと: 公差を付けた製作図。`lens_element_drawing` を使う走る例(コピーしてそのまま動く)。
Task: Drawing with tolerances with `lens_element_drawing` (runnable as is).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
import optdraw as OD

tol = {"radius_pct": 0.2, "thickness_mm": 0.05, "index": 0.0005, "tilt_deg": 0.05}   # keys of tolerance_analysis
d = OD.lens_element_drawing(system, tolerances=tol, trials=100, seed=1)
print(round(d["values"]["efl_p5"], 2), round(d["values"]["efl_p95"], 2))   # EFL spread of the Monte-Carlo
assert d["values"]["efl_p5"] <= d["values"]["efl"] <= d["values"]["efl_p95"]
```

## 関連 / Related

- [lens_system](lens_system.md)
- [lens_section_drawing](lens_section_drawing.md)
- [drawing_svg](drawing_svg.md)
- [drawing_dxf](drawing_dxf.md)
- https://github.com/furuse-kazufumi/fullseye/blob/master/docs/capabilities/optics-drawings.md
- https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py
