# stokes_analyze — ストークスベクトルを読む(偏光度・方位・楕円率) / Read a Stokes vector: degree of polarization, azimuth, ellipticity

op: `optics.stokes_analyze` · 例 2 本 / 2 examples

返り値は `intensity`・`dop`(偏光度)・`dolp`(直線の偏光度)・`docp`(円の偏光度)・`azimuth_deg`・`ellipticity_deg`・`handedness`。決まらない量(円偏光の方位など)は `None`。

## 自然光が混ざった直線偏光 / Linear polarization mixed with unpolarized light

やりたいこと: 自然光が混ざった直線偏光。`stokes_analyze` を使う走る例(コピーしてそのまま動く)。
Task: Linear polarization mixed with unpolarized light with `stokes_analyze` (runnable as is).

```python
import numpy as np
import optics as O

# 横の直線偏光 0.6 と自然光 0.4 を足す: S = 0.6 [1, 1, 0, 0] + 0.4 [1, 0, 0, 0]
S = 0.6 * np.array([1.0, 1.0, 0.0, 0.0]) + 0.4 * np.array([1.0, 0.0, 0.0, 0.0])
r = O.stokes_analyze(S)
assert abs(r["dop"] - 0.6) < 1e-12 and abs(r["dolp"] - 0.6) < 1e-12 and r["docp"] == 0.0
assert r["azimuth_deg"] == 0.0 and r["handedness"] == "linear"
```

## 円偏光には方位が無い / Circular light has no azimuth

やりたいこと: 円偏光には方位が無い。`stokes_analyze` を使う走る例(コピーしてそのまま動く)。
Task: Circular light has no azimuth with `stokes_analyze` (runnable as is).

```python
import numpy as np
import optics as O

r = O.stokes_analyze(np.array([2.0, 0.0, 0.0, -2.0]))
assert r["azimuth_deg"] is None                      # 直線の成分が 0 なので方位は決まらない
assert abs(r["ellipticity_deg"] + 45.0) < 1e-12 and r["handedness"] == "left"
assert abs(r["dop"] - 1.0) < 1e-12 and abs(r["docp"] - 1.0) < 1e-12
```

## 関連 / Related

- [mueller_apply](mueller_apply.md)
- [stokes_from_jones](stokes_from_jones.md)
