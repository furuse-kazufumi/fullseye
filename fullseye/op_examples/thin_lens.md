# thin_lens — 薄レンズの結像(像の位置と倍率) / Thin-lens imaging: image distance and magnification

op: `optics.thin_lens` · 例 4 本 / 4 examples

`object_mm`(レンズから物体まで、正)と `focal_mm` から `1/f = 1/s_o + 1/s_i` を解く。`image_mm` は実像なら正、虚像なら負。`magnification = -s_i/s_o`(負 = 倒立)。物体が前側焦点にある(`object_mm == focal_mm`)と像は無限遠なので ValueError。/ Solves `1/f = 1/s_o + 1/s_i` (real is positive); `image_mm < 0` is a virtual image; an object at the front focal point raises ValueError.

## 物体 200 mm・焦点距離 50 mm の像の位置 / Image of an object at 200 mm through a 50 mm lens

やりたいこと: 焦点距離 50 mm のレンズで、200 mm 先の物体の像がどこにできて何倍になるかを知る。
Task: Find where a 50 mm lens images an object 200 mm away, and the magnification.

```python
import optics

r = optics.thin_lens(focal_mm=50.0, object_mm=200.0)
print(r["image_mm"], r["magnification"])           # 66.667 mm, -0.333(倒立 / inverted)
# 真値: 1/s_i = 1/f - 1/s_o = 1/50 - 1/200 → s_i = 200/3 / ground truth from the Gaussian lens equation
assert abs(r["image_mm"] - 200.0 / 3.0) < 1e-9
assert abs(r["magnification"] - (-1.0 / 3.0)) < 1e-12
assert abs(1.0 / 50.0 - 1.0 / 200.0 - 1.0 / r["image_mm"]) < 1e-15
assert abs(r["working_distance_mm"] - (200.0 + 200.0 / 3.0)) < 1e-9   # 物体〜像の間隔 / object-to-image span
```

## 等倍(2f-2f)の共役 / The 1:1 conjugate at 2f

やりたいこと: 物体を焦点距離の 2 倍に置くと、像も 2 倍の位置に等倍・倒立でできる事を確かめる。
Task: Check that an object at 2f images at 2f with magnification -1.

```python
import optics

f = 35.0
r = optics.thin_lens(focal_mm=f, object_mm=2.0 * f)
print(r["image_mm"], r["magnification"])           # 70.0, -1.0
# 真値: s_o = 2f なら s_i = 2f, m = -1 / ground truth: the symmetric conjugate
assert abs(r["image_mm"] - 2.0 * f) < 1e-9
assert abs(r["magnification"] + 1.0) < 1e-12
assert abs(r["working_distance_mm"] - 4.0 * f) < 1e-9   # 4f が物体〜像の最短距離 / 4f is the shortest object-image span
```

## 凹レンズは虚像(正立・縮小) / A diverging lens gives a virtual, upright, reduced image

やりたいこと: 焦点距離 -50 mm の凹レンズで、100 mm 先の物体の像(虚像)の位置と倍率を知る。
Task: Image of an object at 100 mm through a -50 mm diverging lens (a virtual image).

```python
import optics

r = optics.thin_lens(focal_mm=-50.0, object_mm=100.0)
print(r["image_mm"], r["magnification"])           # -33.33 mm(物体側の虚像 / virtual), +0.333(正立 / upright)
s_i = 1.0 / (1.0 / -50.0 - 1.0 / 100.0)            # 手計算の真値 / hand-computed ground truth = -100/3
assert abs(r["image_mm"] - s_i) < 1e-9 and r["image_mm"] < 0
assert abs(r["magnification"] - 1.0 / 3.0) < 1e-12 and r["magnification"] > 0
```

## 厚さのほぼ無い実レンズの近軸追跡と一致する / Agrees with the paraxial trace of a nearly thin real lens

やりたいこと: 同じ焦点距離の両凸レンズ(厚さ 1 µm)を処方で組み、近軸追跡の像の位置・倍率と薄レンズの式が一致する事を確かめる(2 つの計算経路)。
Task: Build an equiconvex lens 1 µm thick and check that the paraxial trace and the thin-lens formula agree (two computation paths).

```python
import optics
import raytrace as RT

n, f = 1.5168, 100.0
R = 2.0 * (n - 1.0) * f                            # 両凸の薄レンズの曲率半径 / lensmaker for an equiconvex thin lens
system = RT.lens_system([{"R": R, "t": 0.001, "n": n, "ap": 10.0},
                         {"R": -R, "t": None, "n": 1.0}], stop=0, object_mm=300.0)
p = RT.paraxial_trace(system)                      # 経路 1: 近軸光線追跡 / path 1: paraxial ray trace
r = optics.thin_lens(focal_mm=p["efl"], object_mm=300.0)   # 経路 2: 薄レンズの式 / path 2: thin-lens formula
print(p["image_mm"], r["image_mm"])                # 両方とも約 150 mm / both about 150 mm
assert abs(p["efl"] - f) < 1e-3
assert abs(p["image_mm"] - r["image_mm"]) / r["image_mm"] < 1e-5
assert abs(p["magnification"] - r["magnification"]) < 1e-5
```

## 関連 / Related

- [thick_lens](thick_lens.md)
- [paraxial_trace](paraxial_trace.md)
