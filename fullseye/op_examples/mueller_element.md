# mueller_element — 偏光素子の Mueller 行列 / Mueller matrix of a polarisation element

op: `optics.mueller_element` · 例 3 本 / 3 examples

4×4 の実行列。`kind` は `jones_element` の 5 種に `depolarizer` を足したもの。Stokes ベクトル `[S0, S1, S2, S3]` に掛けるので、自然光(無偏光)や部分偏光も扱える。角度の向きは `jones_element` と同じ。
A real 4×4 matrix. `kind` is one of the five `jones_element` kinds plus `depolarizer`. It acts on Stokes vectors `[S0, S1, S2, S3]`, so unpolarised and partially polarised light are covered. Angles follow the same convention as `jones_element`.

## 自然光でのマリュスの法則 / Malus's law with unpolarised light

やりたいこと: 自然光(強度 1)を 2 枚の偏光板(相対角 θ)に通し、透過強度が ½cos²θ になることを確かめる。
Task: Send unpolarised light of intensity 1 through two polarisers at relative angle θ and check the transmitted intensity is ½cos²θ.

```python
import numpy as np
import optics as O

unpol = np.array([1.0, 0.0, 0.0, 0.0])                 # 自然光 / unpolarised light
angles = np.arange(0.0, 91.0, 15.0)
out = [(O.mueller_element("polarizer", a) @ O.mueller_element("polarizer", 0.0) @ unpol)[0] for a in angles]
print(np.round(out, 6))                               # 0.5, 0.4665, 0.375, 0.25, 0.125, 0.0335, 0
# 真値: 1 枚目で半分、2 枚目でマリュス → I = ½ cos²θ / Ground truth: half at the first, Malus at the second
assert len(out) == 7
assert np.abs(np.array(out) - 0.5 * np.cos(np.radians(angles)) ** 2).max() < 1e-15
```

## Jones の計算と同じ答えになる / Agrees with the Jones calculation

やりたいこと: 進相軸 30° の 1/4 波長板に 10° の直線偏光を通した結果を、Mueller の経路と Jones の経路(`jones_element` → `jones_apply` → `stokes_from_jones`)の 2 通りで求めて比べる。
Task: Pass 10° linear light through a quarter-wave plate at 30° by the Mueller route and by the Jones route (`jones_element` → `jones_apply` → `stokes_from_jones`) and compare.

```python
import numpy as np
import optics as O

a = np.radians(10.0)
jones_in = [np.cos(a), np.sin(a)]                      # 10° の直線偏光 / linear light at 10°
stokes_in = O.stokes_from_jones(jones_in)
by_mueller = O.mueller_element("quarter_wave", 30.0) @ stokes_in
by_jones = O.stokes_from_jones(O.jones_apply(O.jones_element("quarter_wave", 30.0), jones_in))
print(np.round(by_mueller, 12))
print(np.round(by_jones, 12))
# 真値: 別の経路(Jones の op の結果)/ Ground truth: an independent route through the Jones ops
assert np.abs(by_mueller - by_jones).max() < 1e-14
assert abs(by_mueller[3]) > 0.5                       # 円偏光の成分が出ている / a circular part appears
```

## 位相差の場(画素ごとの素子)で暗視野円偏光器 / Dark-field circular polariscope with a retardance field

やりたいこと: `retardance_deg` に配列を渡して画素ごとの位相子を作り、暗視野の円偏光器(偏光板 0° → λ/4 45° → 試料 → λ/4 −45° → 偏光板 90°)の明るさが ½sin²(δ/2) になることを確かめる(光弾性の基本式)。
Task: Pass an array as `retardance_deg` to build one retarder per pixel and check that a dark-field circular polariscope (polariser 0° → λ/4 at 45° → sample → λ/4 at −45° → polariser 90°) gives ½sin²(δ/2), the photoelastic fringe law.

```python
import numpy as np
import optics as O

delta = np.linspace(0.0, 720.0, 25).reshape(5, 5)      # 位相差の場 [deg] / retardance field
sample = O.mueller_element("retarder", 30.0, delta)      # (5, 5, 4, 4)、主応力の向き 30° / fast axis 30°
train = (O.mueller_element("polarizer", 90.0) @ O.mueller_element("quarter_wave", -45.0) @ sample
         @ O.mueller_element("quarter_wave", 45.0) @ O.mueller_element("polarizer", 0.0))
image = O.mueller_apply(train, [1.0, 0.0, 0.0, 0.0])[..., 0]
print(sample.shape, np.round(image[0], 4))
# 真値: 暗視野円偏光器 I = ½ sin²(δ/2)、主応力の向きに依らない / Ground truth: independent of the fast-axis angle
assert image.shape == (5, 5)
assert np.abs(image - 0.5 * np.sin(np.radians(delta) / 2) ** 2).max() < 1e-14
```

## 関連 / Related

- [mueller_apply](mueller_apply.md)
- [mueller_partial_polarizer](mueller_partial_polarizer.md)
- [jones_element](jones_element.md)
