# laser_line_center_steger — Hessian による線の中心(Steger 法) / Sub-pixel line centre by Steger's Hessian method

op: `lightsection.laser_line_center_steger` · 例 2 本 / 2 examples

ガウスの微分(σ = `sigma`)で Hessian を作り、絶対値が最大の固有値に対応する固有ベクトルを線の法線として、2 次の Taylor 展開の極値を中心にする(Steger 1998)。中心は 2-D の点(`col` も実数)で、法線 `nx`・`ny` も返す。明るいガウス光条の中心では、接線の曲率は 0、法線の曲率は −I_peak/(σ_line² + σ_filter²)。画像の縁から `3·sigma` 以内の点は `valid=False`。
Builds the Hessian with Gaussian-derivative filters (sigma = `sigma`); the eigenvector of the largest-magnitude eigenvalue is the line normal and the extremum of the second-order Taylor polynomial is the centre (Steger 1998). The point is 2-D (`col` is sub-pixel too) and the normal `nx`, `ny` is returned. At the centre of a bright Gaussian line the tangential curvature is zero and the normal curvature is −I_peak/(σ_line² + σ_filter²). Points within `3·sigma` of a border are `valid=False`.

## 1 歩の Newton の偏りは閉形式どおり / The one-step Newton bias follows its closed form

やりたいこと: ガウスの光条(σ_line = 1.7)を `sigma=1.5` で読むと、出発の画素の中心からのずれ δ に対して誤差は −δ³/(σ² − δ²)(σ² = σ_line² + sigma²)。この閉形式で検算する。
Task: Reading a Gaussian line (sigma_line = 1.7) with `sigma=1.5`, the error for a start-pixel offset delta is -delta^3/(S^2 - delta^2) with S^2 = sigma_line^2 + sigma^2; check it against that closed form.

```python
import numpy as np
import lightsection

ny, nx, s_line, s = 96, 400, 1.7, 1.5
true_rows = np.linspace(39.5, 40.5, nx, endpoint=False)
y = np.arange(ny, dtype=float)[:, None]
image = np.exp(-0.5 * ((y - true_rows) / s_line) ** 2)

r = lightsection.laser_line_center_steger(image, sigma=s)
assert r["row"].shape == r["valid"].shape == (nx,)
S2 = s_line ** 2 + s ** 2
delta = np.round(true_rows) - true_rows
predicted = true_rows - delta ** 3 / (S2 - delta ** 2)       # 閉形式 / closed form
m = (np.abs(delta) <= 0.4) & r["valid"]
print(int(m.sum()), float(np.max(np.abs(r["row"][m] - predicted[m]))))
assert m.sum() > 200
assert np.max(np.abs(r["row"][m] - predicted[m])) < 2e-5
```

## 傾いた光条でも法線に沿って中心を取る / A tilted line: centres along its normal

やりたいこと: 行 = 0.3·列 + 30 の傾いた光条で、中心がその直線から 0.02 画素以内、法線の y 成分の絶対値が 1/√(1 + 0.3²) になることを確かめる。
Task: On the tilted line row = 0.3·col + 30 the centres lie within 0.02 px of the line and the normal's absolute y component is 1/sqrt(1 + 0.3^2).

```python
import math
import numpy as np
import lightsection

ny, nx, a, b = 120, 160, 0.3, 30.0
yy, xx = np.mgrid[0:ny, 0:nx].astype(float)
dist = (yy - (a * xx + b)) / math.hypot(1.0, a)               # 直線からの符号つき距離 / signed distance
image = np.exp(-0.5 * (dist / 2.0) ** 2)

r = lightsection.laser_line_center_steger(image, sigma=2.0)
assert r["row"].shape == r["col"].shape == r["nx"].shape == r["ny"].shape == r["valid"].shape == (nx,)
v = r["valid"] & (r["col"] > 10) & (r["col"] < nx - 10)
off = (r["row"][v] - (a * r["col"][v] + b)) / math.hypot(1.0, a)
assert v.sum() > 100
print(int(v.sum()), float(np.max(np.abs(off))))
assert np.max(np.abs(off)) < 0.02
# 固有ベクトルの符号は任意。y 成分が正になる向きにそろえる / Orient the eigenvector to point toward +y.
normals = np.column_stack([r["nx"][v], r["ny"][v]])
normals *= np.sign(normals[:, 1:2])
assert np.allclose(normals, np.array([-a, 1.0]) / math.hypot(1.0, a), rtol=0, atol=1e-3)
```

## 関連 / Related

- [laser_line_center_gauss](laser_line_center_gauss.md)
- [laser_line_center_centroid](laser_line_center_centroid.md)
