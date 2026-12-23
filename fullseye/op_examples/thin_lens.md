# thin_lens — 薄レンズの結像 / Thin-lens imaging

op: `optics.thin_lens` · 例 2 本 / 2 examples

`focal_mm` は焦点距離、`object_mm` はレンズから物体までの距離(どちらも mm)。返り値は像の距離 `image_mm`・倍率 `magnification`(倒立は負)など。

## 物体 200 mm・焦点距離 50 mm の像の位置 / Image of an object 200 mm from a 50 mm lens

やりたいこと: 物体 200 mm・焦点距離 50 mm の像の位置。`thin_lens` を使う走る例(コピーしてそのまま動く)。
Task: Image of an object 200 mm from a 50 mm lens with `thin_lens` (runnable as is).

```python
import optics as O

r = O.thin_lens(focal_mm=50.0, object_mm=200.0)
# 真値: レンズの式 1/f = 1/a + 1/b と倍率 m = -b/a(op を使わずに計算)
b = 1.0 / (1.0 / 50.0 - 1.0 / 200.0)
print(round(r["image_mm"], 3), round(r["magnification"], 4))   # 66.667 -0.3333
assert abs(r["image_mm"] - b) < 1e-9
assert abs(r["magnification"] - (-b / 200.0)) < 1e-12
```

## 焦点距離の 2 倍の所に置くと等倍 / Unit magnification at twice the focal length

やりたいこと: 焦点距離の 2 倍の所に置くと等倍。`thin_lens` を使う走る例(コピーしてそのまま動く)。
Task: Unit magnification at twice the focal length with `thin_lens` (runnable as is).

```python
import optics as O

r = O.thin_lens(focal_mm=35.0, object_mm=70.0)
# 真値: a = 2f なら b = 2f、倍率 -1(倒立の等倍)、物体から像までは 4f
assert abs(r["image_mm"] - 70.0) < 1e-9
assert abs(r["magnification"] + 1.0) < 1e-12
assert abs(r["working_distance_mm"] - 4 * 35.0) < 1e-9
```

## 関連 / Related

- [depth_of_field](depth_of_field.md)
- [abcd_matrix](abcd_matrix.md)
