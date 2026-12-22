# jones_apply — Jones ベクトルを素子に通す / Push a Jones vector through an element

op: `optics.jones_apply` · 例 2 本 / 2 examples

`[Ex', Ey'] = J @ [Ex, Ey]`。`J` は `jones_element` の 2×2 行列(積でもよい)、状態は複素振幅の 2 要素。強度は `|Ex|² + |Ey|²`。直交偏光板で零ベクトルが返るのは正しい結果で、エラーではない。
`[Ex', Ey'] = J @ [Ex, Ey]`. `J` is a 2×2 matrix from `jones_element` (or a product of them), the state a 2-vector of complex amplitudes; intensity is `|Ex|² + |Ey|²`. The zero vector behind crossed polarisers is a legal result, not an error.

## マリュスの法則 cos²θ / Malus's law cos²θ

やりたいこと: 水平の直線偏光を角度 θ の偏光板に通し、透過強度が cos²θ になることを 0〜180° で確かめる。
Task: Send horizontal linear light through a polariser at θ and check the transmitted intensity is cos²θ over 0–180°.

```python
import numpy as np
import optics as O

angles = np.arange(0.0, 181.0, 5.0)
inten = []
for a in angles:
    out = O.jones_apply(O.jones_element("polarizer", angle_deg=a), [1.0, 0.0])
    inten.append(float(np.sum(np.abs(out) ** 2)))    # 強度 = |Ex|² + |Ey|² / intensity
inten = np.array(inten)
print(np.round(inten[[0, 6, 9, 12, 18]], 6))        # 0°, 30°, 45°, 60°, 90° → 1, 0.75, 0.5, 0.25, 0
# 真値: マリュスの法則 I = I0 cos²θ / Ground truth: Malus's law
assert len(angles) == 37
assert np.abs(inten - np.cos(np.radians(angles)) ** 2).max() < 1e-15
```

## 0°・45°・90° の 3 枚の偏光板 / Three polarisers at 0°, 45° and 90°

やりたいこと: 直交した 2 枚の間に 45° の偏光板を入れると光が通る(1/4)ことを確かめる。2 枚だけなら 0。
Task: Show that a 45° polariser between two crossed ones lets light through (1/4 of it), while the crossed pair alone passes nothing.

```python
import numpy as np
import optics as O

P = lambda a: O.jones_element("polarizer", angle_deg=a)
state = [1.0, 0.0]                                    # 水平の直線偏光、強度 1 / horizontal, intensity 1
two = O.jones_apply(P(90) @ P(0), state)
three = O.jones_apply(P(90) @ P(45) @ P(0), state)
i2, i3 = float(np.sum(np.abs(two) ** 2)), float(np.sum(np.abs(three) ** 2))
print(round(i2, 12), round(i3, 12))                  # 0.0 0.25
# 真値: マリュスを 2 回 cos²45°·cos²45° = 1/4、直交 2 枚は 0
# Ground truth: Malus twice, cos²45°·cos²45° = 1/4; the crossed pair gives 0
assert i2 < 1e-30                                     # cos 90° の丸め誤差だけ / rounding of cos 90° only
assert abs(i3 - 0.25) < 1e-15
```

## 関連 / Related

- [jones_element](jones_element.md)
- [stokes_from_jones](stokes_from_jones.md)
- [mueller_apply](mueller_apply.md)
