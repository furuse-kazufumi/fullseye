# stokes_analyze — Stokes ベクトルを読む(偏光度・向き・楕円率) / Read a Stokes vector

op: `optics.stokes_analyze` · 例 3 本 / 3 examples

返り値は dict: `intensity`・`dop`(偏光度)・`dolp`(直線偏光度)・`docp`(円偏光度)・`azimuth_deg`(0〜180°)・`ellipticity_deg`(−45〜45°)・`handedness`。向きが定まらないとき(円偏光・無偏光)は `azimuth_deg` が `None`。0 を作り話で返さない。
Returns a dict: `intensity`, `dop`, `dolp`, `docp`, `azimuth_deg` (0–180°), `ellipticity_deg` (−45 to 45°) and `handedness`. When the orientation is undefined (circular or unpolarised light) `azimuth_deg` is `None` rather than a made-up 0.

## 部分偏光の偏光度 / Degree of polarisation of partially polarised light

やりたいこと: 強度 2 のうち 1 が水平偏光の光 `[2, 1, 0, 0]` の偏光度が 0.5 になることを確かめる(Jones では表せない状態)。
Task: Check that `[2, 1, 0, 0]` — intensity 2, of which 1 is horizontally polarised — has a degree of polarisation of 0.5 (a state Jones cannot express).

```python
import optics as O

r = O.stokes_analyze([2.0, 1.0, 0.0, 0.0])
print(r)
# 真値: DoP = sqrt(S1²+S2²+S3²)/S0 = 1/2、向き 0°、直線 / Ground truth
assert abs(r["dop"] - 0.5) < 1e-15 and abs(r["dolp"] - 0.5) < 1e-15
assert r["azimuth_deg"] == 0.0 and r["handedness"] == "linear"
```

## 直線偏光の向きを読む / Read the azimuth of linear light

やりたいこと: 向き a の直線偏光 `[1, cos 2a, sin 2a, 0]` から a が読めることを 0〜170° で確かめる。
Task: Check that the azimuth a is read back from linear light `[1, cos 2a, sin 2a, 0]` over 0–170°.

```python
import numpy as np
import optics as O

angles = np.arange(0.0, 180.0, 10.0)
got = [O.stokes_analyze([1.0, np.cos(np.radians(2 * a)), np.sin(np.radians(2 * a)), 0.0])["azimuth_deg"]
       for a in angles]
print(np.round(got, 9))
# 真値: 作った向き a そのもの / Ground truth: the azimuth the state was built with
assert len(got) == 18
assert np.abs(np.array(got) - angles).max() < 1e-12
```

## 円偏光と無偏光では向きが無い / Circular and unpolarised light have no azimuth

やりたいこと: 45° の 1/4 波長板で作った円偏光は円偏光度 1・楕円率 ±45°・向き `None`、自然光は偏光度 0・向きも楕円率も `None` になることを確かめる。
Task: Check that circular light made by a quarter-wave plate at 45° reads docp 1, ellipticity ±45° and azimuth `None`, and that unpolarised light reads dop 0 with both angles `None`.

```python
import optics as O

circ = O.stokes_analyze(O.mueller_apply(O.mueller_element("quarter_wave", 45.0), [1.0, 1.0, 0.0, 0.0]))
unpol = O.stokes_analyze([1.0, 0.0, 0.0, 0.0])
print(circ)
print(unpol)
# 真値: 円偏光は |S3| = S0 で向きが定まらない、自然光は偏光していない
# Ground truth: circular light has |S3| = S0 and no orientation; unpolarised light is not polarised
assert abs(circ["docp"] - 1.0) < 1e-15 and abs(abs(circ["ellipticity_deg"]) - 45.0) < 1e-9
assert circ["azimuth_deg"] is None and circ["handedness"] in ("right", "left")
assert unpol["dop"] == 0.0 and unpol["azimuth_deg"] is None and unpol["ellipticity_deg"] is None
```

## 関連 / Related

- [stokes_from_jones](stokes_from_jones.md)
- [mueller_apply](mueller_apply.md)
