# laser_line_center_centroid — 光条の中心を列ごとに輝度の重心で / Sub-pixel laser-line centre per column by the intensity centroid

op: `lightsection.laser_line_center_centroid` · 例 2 本 / 2 examples

列ごとに最大の行 p を探し、`[p − half_window, p + half_window]`(`None` = 列全体)の `max(I − background, 0)` の重心を返す。背景を引かないと重心は列の中央へ引かれる。
For each column, the centroid of `max(I - background, 0)` over `[p - half_window, p + half_window]` (`None` = the whole column) around the peak row p. A background left in the weights pulls the centroid toward the middle of the column.

## 対称な光条の重心は中心 / The centroid of a symmetric line is its centre

やりたいこと: 中心が 40.0 → 41.0 行へずれる σ = 3 画素のガウスの光条で、重心が 1e-9 画素まで真の中心に一致することを確かめる。
Task: On a sigma = 3 px Gaussian line drifting from row 40.0 to 41.0, the centroid equals the true centre to 1e-9 px.

```python
import numpy as np
import lightsection

ny, nx = 96, 200
true_rows = np.linspace(40.0, 41.0, nx, endpoint=False)
y = np.arange(ny, dtype=float)[:, None]
image = np.exp(-0.5 * ((y - true_rows) / 3.0) ** 2)

r = lightsection.laser_line_center_centroid(image)
print(r["n_valid"], float(np.max(np.abs(r["row"] - true_rows))))
assert r["n_valid"] == nx
assert np.max(np.abs(r["row"] - true_rows)) < 1e-9          # 真値: 対称な断面の重心 = 中心
```

## 一定の背景は `background` で引く / Subtract a constant background with `background`

やりたいこと: 0.2 の一定の背景(迷光・暗電流)が乗ると、背景を引かない重心は列の中央(47.5 行)へ数画素引かれる。`background=0.2` を渡すと真の中心に戻る。
Task: A constant 0.2 background (stray light, dark current) pulls the plain centroid several pixels toward the column middle (row 47.5); passing `background=0.2` restores the true centre.

```python
import numpy as np
import lightsection

ny, nx = 96, 200
true_rows = np.linspace(40.0, 41.0, nx, endpoint=False)
y = np.arange(ny, dtype=float)[:, None]
image = np.exp(-0.5 * ((y - true_rows) / 3.0) ** 2) + 0.2

plain = lightsection.laser_line_center_centroid(image)
fixed = lightsection.laser_line_center_centroid(image, background=0.2)
err_plain = np.max(np.abs(plain["row"] - true_rows))
err_fixed = np.max(np.abs(fixed["row"] - true_rows))
print(round(float(err_plain), 3), float(err_fixed))          # 5.389 px and about 1e-14 px
assert err_plain > 1.0                                        # 背景が中央へ引く / the background biases it
assert err_fixed < 1e-9                                       # 引けば真値 / subtracted: the true centre
```

## 関連 / Related

- [laser_line_center_gauss](laser_line_center_gauss.md)
- [laser_line_center_steger](laser_line_center_steger.md)
- [light_section_profile](light_section_profile.md)
