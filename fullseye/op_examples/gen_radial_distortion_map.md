# gen_radial_distortion_map — 半径方向の歪みの逆マップ / Inverse map of radial distortion

op: `calib.gen_radial_distortion_map` · 例 2 本 / 2 examples

出力の画素 `(row, col)` → 入力の座標。主点からの `(x, y)`、`r² = x² + y²` に対して `入力 = 主点 + (x, y)·(1 + κ r²)`(κ の単位は 1/画素²、`cam_par` の fx・fy は使わない)。返り値は `{"row_map", "col_map"}`。除算モデル(`mvimage` の `distort_division`)の厳密な逆ではない(一次近似)ので、同じ κ を混ぜて使わない。
Output pixel `(row, col)` → input coordinate. With `(x, y)` from the principal point and `r² = x² + y²`: `input = principal point + (x, y)·(1 + κ r²)` (κ in 1/pixel²; fx and fy of `cam_par` are unused). Returns `{"row_map", "col_map"}`. It is a first-order approximation, not the exact inverse of the division model (`mvimage.distort_division`), so do not mix κ between them.

## 主点は動かず、外ほど大きくずれる / The principal point stays, the edge moves most

やりたいこと: 640 × 480、主点 (320, 240)、κ = −5 × 10⁻⁷ のマップで、主点は動かないこと、隅の点の半径が r(1 + κ r²) になること(たる型で内側へ)を確かめる。
Task: For 640 × 480, principal point (320, 240), κ = −5 × 10⁻⁷: check that the principal point does not move and that a corner's radius becomes r(1 + κ r²) (barrel: inward).

```python
import numpy as np
import calib as C

cam = {"fx": 800.0, "fy": 800.0, "cx": 320.0, "cy": 240.0}
kappa = -5e-7
m = C.gen_radial_distortion_map(cam, kappa, (480, 640))
r0, c0 = m["row_map"][240, 320], m["col_map"][240, 320]
x, y = 0 - 320.0, 0 - 240.0                              # 左上の隅の画素 / top-left corner pixel
r = np.hypot(x, y)                                     # 400 px
r_in = np.hypot(m["col_map"][0, 0] - 320.0, m["row_map"][0, 0] - 240.0)
print(r0, c0, r, round(r_in, 4))                       # 240 320 400 368.0
# 真値: r_in = r(1 + κ r²) = 400·(1 − 0.08) = 368 / Ground truth
assert (r0, c0) == (240.0, 320.0)
assert abs(r_in - r * (1 + kappa * r * r)) < 1e-9 and abs(r_in - 368.0) < 1e-9
```

## マップで画像を引き直す / Resample an image through the map

やりたいこと: 出力の真っすぐな行(行 100)が入力では曲線を引くこと、そして解析的な画像を `scipy.ndimage.map_coordinates` でマップどおりに引き直すと、その曲線上の値が戻ることを確かめる。
Task: Check that a straight output row (row 100) samples a curved line in the input, and that sampling a synthetic image through the map with `scipy.ndimage.map_coordinates` reproduces the analytic values on that curve.

```python
import numpy as np
from scipy import ndimage
import calib as C

cam = {"fx": 800.0, "fy": 800.0, "cx": 320.0, "cy": 240.0}
kappa = 8e-7                                           # 糸巻き型 / pincushion
m = C.gen_radial_distortion_map(cam, kappa, (480, 640))
rows_in = m["row_map"][100]                            # 出力の行 100 が引く入力の行 / input rows used by output row 100
print(round(float(rows_in.min()), 3), round(float(rows_in.max()), 3))
img = np.fromfunction(lambda r, c: 0.001 * r * r + 0.5 * c, (480, 640))     # 解析的な画像 / analytic image
out = ndimage.map_coordinates(img, [m["row_map"], m["col_map"]], order=1)
# 真値: 入力の行は 240 + (100 − 240)(1 + κ r²) の曲線。主点の列(320)だけは 240 − 140(1 + κ·140²)
# Ground truth: the input row follows 240 + (100 − 240)(1 + κ r²); at the principal column it is 240 − 140(1 + κ·140²)
assert abs(rows_in[320] - (240 - 140 * (1 + kappa * 140 ** 2))) < 1e-9
assert rows_in.max() - rows_in.min() > 5.0                                 # 曲がっている / curved
inner = (m["row_map"] > 1) & (m["row_map"] < 478) & (m["col_map"] > 1) & (m["col_map"] < 638)
ref = 0.001 * m["row_map"] ** 2 + 0.5 * m["col_map"]
assert inner.sum() > 200000 and np.abs(out[inner] - ref[inner]).max() < 1e-3
```

## 関連 / Related

- [project_points](project_points.md)
