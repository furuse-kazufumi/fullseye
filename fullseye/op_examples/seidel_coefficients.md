# seidel_coefficients — 3 次(Seidel)収差の和 / Third-order (Seidel) aberration sums

op: `raytrace.seidel_coefficients` · 例 4 本 / 4 examples

近軸のマージナル光線(絞りの縁)と主光線(絞りの中心)から Welford の形で求める。`total` に `S_I`(球面)・`S_II`(コマ)・`S_III`(非点)・`S_IV`(ペッツバール)・`S_V`(歪曲)・`C_L` / `C_T`(軸上 / 倍率の色収差)、`per_surface` に面ごとの値、`waves` に波長単位の値、`lagrange`(H)と `petzval_radius`。瞳の縁の波面は `W040 = S_I/8` など。/ Welford's form; pupil-edge wavefront `W040 = S_I/8`, `W131 = S_II/2`, `W222 = S_III/2`.

## 薄い平凸レンズの球面収差を閉形式と突き合わせる / Spherical aberration of a thin plano-convex lens against the closed form

やりたいこと: 曲面を物体側に向けた平凸レンズ(f = 100 mm、半径 12.5 mm の絞りがレンズの位置)の S_I を、薄レンズの形状因子 B と共役因子 C の閉形式(Welford)と突き合わせる。
Task: S_I of a plano-convex lens (curved side to the object, f = 100 mm, 12.5 mm stop at the lens) against Welford's thin-lens formula in the shape factor B and conjugate factor C.

```python
import raytrace as RT

n, f, y = 1.5168, 100.0, 12.5
system = RT.lens_system([{"R": (n - 1.0) * f, "t": 0.5, "n": n, "ap": y},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
s1 = RT.seidel_coefficients(system)["total"]["S_I"]
# 真値(薄レンズ、絞りはレンズ): S_I = y^4 K^3 / 4 [ (n/(n-1))^2 + (n+2)/(n(n-1)^2) (B + 2(n^2-1)/(n+2) C)^2 - n/(n+2) C^2 ]
K, B, C = 1.0 / f, 1.0, -1.0                         # 平凸(曲面が前)B = 1、無限遠の物体 C = -1 / plano-convex, object at infinity
closed = y ** 4 * K ** 3 / 4.0 * ((n / (n - 1.0)) ** 2
                                  + (n + 2.0) / (n * (n - 1.0) ** 2) * (B + 2.0 * (n * n - 1.0) / (n + 2.0) * C) ** 2
                                  - n / (n + 2.0) * C ** 2)
print(s1, closed)                                    # 約 0.0535 mm
assert abs(s1 - closed) / closed < 0.002             # 厚さ 0.5 mm の分だけ違う / differs by the 0.5 mm thickness
```

## 球面鏡の球面収差は放物面との差の 2 倍 / A spherical mirror's spherical aberration is twice its sag error

やりたいこと: 半径 200 mm の球面鏡(半径 25 mm)の W040 = S_I/8 が、球面と放物面の面の高さの差 y⁴/(8R³) の 2 倍(反射なので)= y⁴/(4R³) になり、放物面鏡では 0 になる事を確かめる。
Task: For a 200 mm radius spherical mirror (25 mm semi-aperture), W040 = S_I/8 equals twice the sphere-paraboloid sag difference, y⁴/(4R³); for the paraboloid it is zero.

```python
import raytrace as RT

R, y = 200.0, 25.0
sphere = RT.lens_system([{"R": -R, "t": None, "n": 1.0, "k": 0.0, "ap": y, "mirror": True}], stop=0)
parab = RT.lens_system([{"R": -R, "t": None, "n": 1.0, "k": -1.0, "ap": y, "mirror": True}], stop=0)
w040 = RT.seidel_coefficients(sphere)["total"]["S_I"] / 8.0
print(w040, y ** 4 / (4.0 * R ** 3))                 # 0.0122 mm(約 21 波 / about 21 waves)
assert abs(w040 - y ** 4 / (4.0 * R ** 3)) < 1e-12  # 真値: 面の高さの差 y^4/(8R^3) × 2 / ground truth
assert abs(RT.seidel_coefficients(parab)["total"]["S_I"]) < 1e-12   # 放物面は 0 / paraboloid is zero
```

## 絞りがレンズにある薄レンズの非点・ペッツバール・歪曲 / Astigmatism, Petzval and distortion of a thin lens with the stop at the lens

やりたいこと: 絞りがレンズの位置にある薄いレンズで、S_III = H²K、S_IV = H²K/n、S_V = 0、ペッツバール半径 = −n·f の閉形式を確かめる(H はラグランジュ不変量)。
Task: For a thin lens with the stop at the lens check S_III = H²K, S_IV = H²K/n, S_V = 0 and Petzval radius −n·f (H the Lagrange invariant).

```python
import raytrace as RT

n = 1.5168
system = RT.lens_system([{"R": 51.68, "t": 0.001, "n": n, "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=10.0)
sd = RT.seidel_coefficients(system)
H, f = sd["lagrange"], RT.paraxial_trace(system)["efl"]
t = sd["total"]
print(t["S_III"], H * H / f, t["S_IV"], H * H / (n * f), sd["petzval_radius"])
assert abs(t["S_III"] - H * H / f) / t["S_III"] < 1e-4
assert abs(t["S_IV"] - H * H / (n * f)) / t["S_IV"] < 1e-4
assert abs(t["S_V"]) < 1e-5 * t["S_III"]             # 絞りがレンズにあると歪曲は 0 / no distortion
assert abs(sd["petzval_radius"] - (-n * f)) < 1e-3
```

## 3 次の横収差と実光線の光線収差図が一致する / Third-order transverse aberration agrees with the real-ray fan

やりたいこと: 絞りを半径 2 mm にしたレンズで、Seidel の S_I から出した横収差 −S_I/(2u') と、実光線の光線収差図(ray_fan)の縁の値が一致する事を確かめる(2 つの計算経路)。
Task: For a lens stopped to 2 mm, compare −S_I/(2u') from the Seidel sum with the edge of the real-ray fan (two computation paths).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 2.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
s1 = RT.seidel_coefficients(system)["total"]["S_I"]          # 経路 1: 近軸光線の和 / path 1: paraxial sums
u = RT.paraxial_trace(system)["na_image"]
fan = RT.ray_fan(system, field=0.0, n=11)                    # 経路 2: 実光線 / path 2: real rays
print(-s1 / (2 * u), fan[-1, 1])
assert fan.shape == (11, 2)
assert abs(fan[-1, 1] - (-s1 / (2 * u))) / abs(s1 / (2 * u)) < 0.005
```

## 関連 / Related

- [ray_fan](ray_fan.md)
- [opd_map](opd_map.md)
- [chromatic_shift](chromatic_shift.md)
- [distortion_map](distortion_map.md)
