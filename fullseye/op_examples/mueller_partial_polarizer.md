# mueller_partial_polarizer — 消光比が有限の偏光板 / Linear polariser with a finite extinction ratio

op: `optics.mueller_partial_polarizer` · 例 3 本 / 3 examples

軸方向の透過率 `T1 = transmission`、直交方向 `T2 = T1 / extinction_ratio` の直線二色性素子(diattenuator)の Mueller 行列。実物の偏光板(消光比 100〜10⁵)の漏れを入れて計算するときに使う。
Mueller matrix of a linear diattenuator with transmittance `T1 = transmission` along the axis and `T2 = T1 / extinction_ratio` across it: a real polariser (extinction ratio 10² to 10⁵) with its leak.

## 自然光を通したときの強度と偏光度 / Intensity and degree of polarisation of transmitted unpolarised light

やりたいこと: 消光比 100、透過率 0.9 の偏光板に自然光を通すと、強度 (T1+T2)/2、偏光度 (ER−1)/(ER+1) になることを `stokes_analyze` で確かめる。
Task: Send unpolarised light through a polariser with extinction ratio 100 and transmission 0.9 and check, with `stokes_analyze`, intensity (T1+T2)/2 and degree of polarisation (ER−1)/(ER+1).

```python
import optics as O

er, t1 = 100.0, 0.9
out = O.mueller_apply(O.mueller_partial_polarizer(0.0, extinction_ratio=er, transmission=t1), [1.0, 0.0, 0.0, 0.0])
r = O.stokes_analyze(out)
print(r["intensity"], r["dop"])
# 真値(閉形式): I = (T1 + T2)/2、DoP = (ER − 1)/(ER + 1) / Ground truth (closed form)
t2 = t1 / er
assert abs(r["intensity"] - (t1 + t2) / 2) < 1e-15
assert abs(r["dop"] - (er - 1) / (er + 1)) < 1e-14
```

## 2 枚を平行・直交にしたときの消光比 / Extinction ratio of a parallel vs crossed pair

やりたいこと: 消光比 ER の偏光板 2 枚の「平行の強度 ÷ 直交の強度」が ER ではなく (ER² + 1)/(2 ER) になることを確かめる(測った消光比を読み違えないため)。
Task: Check that the parallel-over-crossed intensity ratio of two polarisers of extinction ratio ER is (ER² + 1)/(2 ER), not ER — so a measured pair ratio is not misread.

```python
import optics as O

er = 500.0
unpol = [1.0, 0.0, 0.0, 0.0]
P = lambda a: O.mueller_partial_polarizer(a, extinction_ratio=er, transmission=1.0)
par = O.mueller_apply(P(0.0) @ P(0.0), unpol)[0]
cross = O.mueller_apply(P(90.0) @ P(0.0), unpol)[0]
print(par / cross)                                    # 250.001
# 真値(閉形式): (T1² + T2²)/2 ÷ T1 T2 = (ER² + 1)/(2 ER) / Ground truth (closed form)
assert abs(par / cross - (er ** 2 + 1) / (2 * er)) < 1e-9
```

## 漏れのあるマリュスの法則 / Malus's law with a leak

やりたいこと: 水平の完全偏光を角度 θ の偏光板(消光比 50)に通した強度が T2 + (T1 − T2)cos²θ になることを確かめる。90° でも 0 にならない。
Task: Check that horizontal polarised light through a polariser at θ (extinction ratio 50) gives T2 + (T1 − T2)cos²θ — not zero at 90°.

```python
import numpy as np
import optics as O

er, t1 = 50.0, 1.0
t2 = t1 / er
angles = np.arange(0.0, 91.0, 10.0)
inten = np.array([O.mueller_apply(O.mueller_partial_polarizer(a, er, t1), [1.0, 1.0, 0.0, 0.0])[0] for a in angles])
print(np.round(inten, 5))                             # 90° で 0.02 / 0.02 at 90°
# 真値(閉形式) / Ground truth (closed form)
assert len(inten) == 10
assert np.abs(inten - (t2 + (t1 - t2) * np.cos(np.radians(angles)) ** 2)).max() < 1e-15
```

## 関連 / Related

- [mueller_element](mueller_element.md)
- [stokes_analyze](stokes_analyze.md)
