# paraxial_trace — 処方の近軸の量(焦点距離・主点・瞳・F 値) / First-order properties: focal lengths, principal planes, pupils, f-number

op: `raytrace.paraxial_trace` · 例 4 本 / 4 examples

返り値の dict: `efl`・`bfl`(最後の頂点から焦点)・`ffl`・`pp_front` / `pp_rear`(主点)・`image_mm`(最後の頂点から像)・`magnification`・`ep_position` / `ep_radius`(入射瞳)・`xp_position` / `xp_radius`(射出瞳)・`fno`・`na_image`・`lagrange`。/ Returns a dict of first-order quantities measured from the first or last vertex.

## 1 つの屈折面の結像 / Imaging by a single refracting surface

やりたいこと: 空気からガラス(n = 1.5)への 1 面(R = 20 mm)で、無限遠と 100 mm 先の物体の像の位置を求め、1 面の結像式と突き合わせる。
Task: Image positions of a single air-to-glass surface (R = 20 mm, n = 1.5) for objects at infinity and at 100 mm, against the refraction equation.

```python
import raytrace as RT

R, n2 = 20.0, 1.5
inf_obj = RT.paraxial_trace(RT.lens_system([{"R": R, "t": None, "n": n2, "ap": 5.0}], stop=0))
near = RT.paraxial_trace(RT.lens_system([{"R": R, "t": None, "n": n2, "ap": 5.0}], stop=0, object_mm=100.0))
# 真値: n'/s' = n/s + (n'-n)/R(物体距離 s は面の前、正)/ ground truth: n'/s' - n/s = (n' - n)/R
s_inf = n2 * R / (n2 - 1.0)                          # 60 mm
s_near = n2 / ((n2 - 1.0) / R - 1.0 / 100.0)         # 100 mm
print(inf_obj["image_mm"], near["image_mm"])
assert abs(inf_obj["image_mm"] - s_inf) < 1e-9
assert abs(near["image_mm"] - s_near) < 1e-9
```

## 凹面鏡の焦点距離は R/2 / A concave mirror focuses at R/2

やりたいこと: 曲率半径 200 mm の凹面鏡(放物面)の焦点距離と F 値を求め、f = |R|/2 と F = f/D に合う事を確かめる。
Task: Focal length and f-number of a 200 mm radius concave mirror, against f = |R|/2 and N = f/D.

```python
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 25.0, "mirror": True}], stop=0)
p = RT.paraxial_trace(mirror)
print(p["efl"], p["fno"])                            # 100 mm, f/2
assert abs(p["efl"] - 200.0 / 2.0) < 1e-9            # 真値 f = |R|/2 / ground truth
assert abs(p["fno"] - 100.0 / (2 * 25.0)) < 1e-9      # 真値 N = f / D(D = 50 mm)/ ground truth
assert abs(p["na_image"] - 1.0 / (2 * p["fno"])) < 1e-12
```

## 絞りが第 1 面なら入射瞳は絞りそのもの / With the stop on the first surface the entrance pupil is the stop

やりたいこと: 平凸レンズで絞りを第 1 面(半径 12.5 mm)に置き、入射瞳の位置と半径、F 値を確かめる。
Task: Plano-convex lens with the stop on its first surface (radius 12.5 mm): entrance pupil, f-number.

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
p = RT.paraxial_trace(system)
print(p["ep_position"], p["ep_radius"], p["fno"])    # 0.0, 12.5, f/4
assert p["ep_position"] == 0.0 and abs(p["ep_radius"] - 12.5) < 1e-12   # 絞りの前にレンズが無い / nothing before the stop
assert abs(p["efl"] - 51.68 / 0.5168) < 1e-9          # 平凸 f = R/(n-1) / plano-convex ground truth
assert abs(p["fno"] - p["efl"] / (2 * 12.5)) < 1e-9
assert abs(p["bfl"] - (p["efl"] - 5.0 / 1.5168)) < 1e-9   # 平凸: BFL = f - t/n / plano-convex: BFL = f - t/n
```

## 有限の物体の倍率は主点から測った薄レンズの式 / Finite-object magnification follows the lens equation from the principal planes

やりたいこと: 厚いレンズで 300 mm 先の物体の像の位置と倍率を求め、主点から測った 1/f = 1/s + 1/s' と m = -s'/s に合う事を確かめる。
Task: Image and magnification of an object 300 mm in front of a thick lens, against the lens equation measured from the principal planes.

```python
import raytrace as RT

R1, R2, t, n = 40.0, -60.0, 8.0, 1.62
surfaces = [{"R": R1, "t": t, "n": n, "ap": 10.0}, {"R": R2, "t": None, "n": 1.0}]
p = RT.paraxial_trace(RT.lens_system(surfaces, stop=0, object_mm=300.0))
# 真値: 厚レンズの公式で f と主点(頂点から)を別に出す / ground truth: f and principal planes from the thick-lens formulas
f = 1.0 / ((n - 1.0) * (1.0 / R1 - 1.0 / R2 + (n - 1.0) * t / (n * R1 * R2)))
pp_front = -f * (n - 1.0) * t / (n * R2)             # 前側主点(前の頂点から、+z 向き正)/ front principal plane
pp_rear = -f * (n - 1.0) * t / (n * R1)              # 後側主点(後ろの頂点から)/ rear principal plane
s = 300.0 + pp_front                                 # 前側主点から物体まで / object distance from the front principal plane
s_img = 1.0 / (1.0 / f - 1.0 / s)                    # 後側主点から像まで / image distance from the rear principal plane
print(p["image_mm"], s_img + pp_rear, p["magnification"])
assert abs(p["efl"] - f) < 1e-9
assert abs(p["image_mm"] - (s_img + pp_rear)) < 1e-9
assert abs(p["magnification"] - (-s_img / s)) < 1e-12
```

## 関連 / Related

- [thick_lens](thick_lens.md)
- [thin_lens](thin_lens.md)
- [seidel_coefficients](seidel_coefficients.md)
- [lens_system](lens_system.md)
