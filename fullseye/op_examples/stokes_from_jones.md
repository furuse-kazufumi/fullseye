# stokes_from_jones — ジョーンズベクトルからストークスベクトル / Stokes vector from a Jones vector

op: `optics.stokes_from_jones` · 例 2 本 / 2 examples

`S0 = |Ex|²+|Ey|²`・`S1 = |Ex|²-|Ey|²`・`S2 = 2 Re(Ex Ey*)`・`S3 = 2 Im(Ex Ey*)`。この慣例では `[1, -i]/√2` が `S3 = +1`(右回り)。右回りは y が上向きの座標での呼び名で、画像(+y が下向き)に表示すると、受け手のカメラから見て反時計回りに回る(docstring の「What the sign means on an image」)。

## 45° の直線偏光 / Linear polarization at 45 degrees

やりたいこと: 45° の直線偏光。`stokes_from_jones` を使う走る例(コピーしてそのまま動く)。
Task: Linear polarization at 45 degrees with `stokes_from_jones` (runnable as is).

```python
import numpy as np
import optics as O

S = O.stokes_from_jones(np.array([1.0, 1.0], complex) / np.sqrt(2.0))
assert np.allclose(S, [1.0, 0.0, 1.0, 0.0], rtol=0, atol=1e-12)   # 真値: 定義の式に入れた値
```

## 円偏光と、1/4 波長板で作る円偏光 / Circular polarization, and making it with a quarter-wave plate

やりたいこと: 円偏光と、1/4 波長板で作る円偏光。`stokes_from_jones` を使う走る例(コピーしてそのまま動く)。
Task: Circular polarization, and making it with a quarter-wave plate with `stokes_from_jones` (runnable as is).

```python
import numpy as np
import optics as O

Ex, Ey = 1.0 / np.sqrt(2.0), -1j / np.sqrt(2.0)
S3 = 2.0 * (Ex * np.conj(Ey)).imag                   # 真値: 定義の式で +1
assert np.allclose(O.stokes_from_jones(np.array([Ex, Ey])), [1.0, 0.0, 0.0, S3], rtol=0, atol=1e-12)
# 45° の直線偏光を、速い軸 0° の 1/4 波長板に通すと円偏光(|S3| = S0、直線の成分 0)
lin45 = np.array([1.0, 1.0], complex) / np.sqrt(2.0)
S = O.stokes_from_jones(O.jones_apply(O.jones_element("quarter_wave", 0.0), lin45))
assert abs(abs(S[3]) - S[0]) < 1e-12 and abs(S[1]) < 1e-12 and abs(S[2]) < 1e-12
```

## 関連 / Related

- [jones_element](jones_element.md)
- [stokes_analyze](stokes_analyze.md)
