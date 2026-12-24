# laser_line_center_gauss — 光条の中心を列ごとにガウスの当てはめで / Sub-pixel laser-line centre per column by a Gaussian fit

op: `lightsection.laser_line_center_gauss` · 例 2 本 / 2 examples

列ごとに最大の行のまわり `2·half_window + 1` 点で ln I に放物線を重み I² で当てる(Guo 2011)。返り値は `col`・`row`(サブ画素、NaN = 無効)・`valid`・`sigma_px`・`n_valid` など。画素の中心の約束: 行 r の座標は v = r。
Fits a parabola to ln I with weights I² on `2·half_window + 1` rows around each column's peak (Guo 2011). Returns `col`, `row` (sub-pixel, NaN = invalid), `valid`, `sigma_px`, `n_valid` and more. Pixel-centre convention: row r is the coordinate v = r.

## 点で標本化したガウスの光条は厳密に戻る / A point-sampled Gaussian line comes back exactly

やりたいこと: 中心が列ごとに 40.0 → 41.0 行へ少しずつずれる σ = 1.7 画素の光条を作り、サブ画素の中心と σ が 1e-9 画素まで戻ることを確かめる(ガウスの対数は 2 次式なので厳密に当たる)。
Task: Draw a sigma = 1.7 px line whose centre drifts from row 40.0 to 41.0 across the columns; the sub-pixel centres and sigma come back to 1e-9 px (the log of a Gaussian is a quadratic, so the fit is exact).

```python
import numpy as np
import lightsection

ny, nx, sigma = 96, 200, 1.7
true_rows = np.linspace(40.0, 41.0, nx, endpoint=False)        # 真値 / ground truth
y = np.arange(ny, dtype=float)[:, None]
image = np.exp(-0.5 * ((y - true_rows) / sigma) ** 2)

r = lightsection.laser_line_center_gauss(image, half_window=2)
assert r["row"].shape == r["sigma_px"].shape == r["valid"].shape == r["col"].shape == (nx,)
assert r["n_valid"] == nx and r["valid"].all()
assert np.array_equal(r["col"], np.arange(nx))
assert np.allclose(r["row"], true_rows, rtol=0, atol=1e-9)
assert np.all(r["sigma_px"] > 0)
assert np.allclose(r["sigma_px"], sigma, rtol=0, atol=1e-9)
print(r["n_valid"], float(np.max(np.abs(r["row"] - true_rows))))
```

## 光の無い列は推測せず無効にする / Dark columns are marked invalid, not guessed

やりたいこと: 光条の一部が欠けた(影・穴)列は `valid=False`・`row=NaN` になり、残りの列は正しい中心を返すことを確かめる。
Task: Columns where the line is missing (a shadow or a hole) come back `valid=False` with `row=NaN`; the other columns keep the correct centre.

```python
import numpy as np
import lightsection

ny, nx = 96, 120
true_rows = np.linspace(30.0, 50.0, nx)
y = np.arange(ny, dtype=float)[:, None]
image = np.exp(-0.5 * ((y - true_rows) / 2.0) ** 2)
image[:, 50:60] = 0.0                                          # 欠けた 10 列 / 10 dark columns

r = lightsection.laser_line_center_gauss(image)
ok = np.ones(nx, bool)
ok[50:60] = False
assert not r["valid"][50:60].any() and np.isnan(r["row"][50:60]).all()
assert r["valid"][ok].all()
assert np.max(np.abs(r["row"][ok] - true_rows[ok])) < 1e-9
```

## 関連 / Related

- [laser_line_center_centroid](laser_line_center_centroid.md)
- [laser_line_center_steger](laser_line_center_steger.md)
- [light_section_profile](light_section_profile.md)
- PoC: `examples/poc_light_section_step_weld_floor.py`
