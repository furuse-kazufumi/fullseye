# thick_lens — 厚レンズの焦点距離と主点(閉形式) / Thick lens in air: focal lengths and principal points (closed form)

op: `raytrace.thick_lens` · 例 3 本 / 3 examples

`thick_lens(R1, R2, thickness, index)` は空気中の単レンズの EFL・BFL・FFL・主点を閉形式で返す。曲率半径は光の進む向き(+z)に中心があれば正。主点 `pp_rear` は後ろの頂点から、`pp_front` は前の頂点から測る。/ Radii are positive when the centre lies toward +z; `pp_rear` is measured from the rear vertex, `pp_front` from the front vertex.

## 両凸レンズの焦点距離を厚レンズの公式で確かめる / Check an equiconvex lens against the thick-lens lensmaker equation

やりたいこと: R1 = 50, R2 = -50, 厚さ 5 mm, n = 1.5168 のレンズの焦点距離と主点を求め、教科書の式と突き合わせる。
Task: Focal length and principal points of R1 = 50, R2 = -50, t = 5 mm, n = 1.5168, checked against the textbook formulas.

```python
import raytrace as RT

R1, R2, t, n = 50.0, -50.0, 5.0, 1.5168
r = RT.thick_lens(R1, R2, t, n)
# 真値: 厚レンズの公式 1/f = (n-1)[1/R1 - 1/R2 + (n-1) t / (n R1 R2)] / ground truth: thick-lens lensmaker
f = 1.0 / ((n - 1.0) * (1.0 / R1 - 1.0 / R2 + (n - 1.0) * t / (n * R1 * R2)))
pp_rear = -f * (n - 1.0) * t / (n * R1)            # 後側主点(後ろの頂点から)/ rear principal point
print(r["efl"], f, r["bfl"])                       # 約 49.2 mm / about 49.2 mm
assert abs(r["efl"] - f) < 1e-9
assert abs(r["pp_rear"] - pp_rear) < 1e-9
assert abs(r["bfl"] - (f + pp_rear)) < 1e-9          # BFL = f + 後側主点 / back focal length
assert abs(r["power_dpt"] - 1000.0 / f) < 1e-9       # 屈折力(ディオプタ)/ power in dioptres
```

## 近軸光線追跡と同じ値になる / Same numbers as the paraxial ray trace

やりたいこと: 同じレンズを処方で組んで近軸追跡し、厚レンズの閉形式と EFL・BFL・主点が一致する事を確かめる(2 つの計算経路)。
Task: Trace the same lens paraxially and check EFL, BFL and principal planes against the closed form (two computation paths).

```python
import raytrace as RT

R1, R2, t, n = 51.68, float("inf"), 5.0, 1.5168        # 平凸 / plano-convex
closed = RT.thick_lens(R1, R2, t, n)                   # 経路 1: 閉形式 / path 1: closed form
system = RT.lens_system([{"R": R1, "t": t, "n": n, "ap": 12.5},
                         {"R": R2, "t": None, "n": 1.0}], stop=0)
trace = RT.paraxial_trace(system)                      # 経路 2: 近軸追跡 / path 2: paraxial trace
print(closed["efl"], trace["efl"])                     # 100.0 mm
for key in ("efl", "bfl", "ffl", "pp_rear"):
    assert abs(closed[key] - trace[key]) < 1e-9, key
assert abs(closed["efl"] - R1 / (n - 1.0)) < 1e-9       # 平凸の真値 f = R1/(n-1) / plano-convex ground truth
```

## 厚さ 0 では薄レンズの式になる / Zero thickness gives the thin-lens formula

やりたいこと: 厚さを 0 にすると、主点がレンズの位置に重なり、焦点距離が薄レンズの (n-1)(1/R1 - 1/R2) に戻る事を確かめる。
Task: With zero thickness the principal planes collapse onto the lens and the focal length is the thin-lens (n-1)(1/R1 - 1/R2).

```python
import raytrace as RT

R1, R2, n = 80.0, -120.0, 1.6
r = RT.thick_lens(R1, R2, 0.0, n)
f_thin = 1.0 / ((n - 1.0) * (1.0 / R1 - 1.0 / R2))   # 薄レンズの真値 / thin-lens ground truth = 80 mm
print(r["efl"], f_thin)
assert abs(r["efl"] - f_thin) < 1e-9
assert abs(r["pp_front"]) < 1e-12 and abs(r["pp_rear"]) < 1e-12
assert abs(r["bfl"] - f_thin) < 1e-9 and abs(r["ffl"] + f_thin) < 1e-9
```

## 関連 / Related

- [thin_lens](thin_lens.md)
- [paraxial_trace](paraxial_trace.md)
- [lens_system](lens_system.md)
