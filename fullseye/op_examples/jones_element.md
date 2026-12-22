# jones_element — 偏光素子の Jones 行列 / Jones matrix of a polarisation element

op: `optics.jones_element` · 例 3 本 / 3 examples

`kind` は `polarizer`(透過軸が `angle_deg`)・`retarder`(進相軸が `angle_deg`、位相差 `retardance_deg`)・`quarter_wave`・`half_wave`・`rotator`。角度は +x(行に沿う)から +y(行を下る)向き、表示した画像では時計回り。素子の列は `J = J_last @ ... @ J_first`。完全偏光しか扱えないので、部分偏光は `mueller_element` へ。
`kind` is `polarizer` (transmission axis at `angle_deg`), `retarder` (fast axis at `angle_deg`, retardance `retardance_deg`), `quarter_wave`, `half_wave` or `rotator`. Angles run from +x (along a row) toward +y (down the rows): clockwise on a displayed image. Compose a train as `J = J_last @ ... @ J_first`. Jones carries fully polarised light only; for partial polarisation use `mueller_element`.

## 直交した 2 枚の偏光板は光を通さない / Crossed polarisers block everything

やりたいこと: 0° と 90° の偏光板を重ねた行列が零になること、偏光板を 2 回通しても 1 回と同じこと(冪等)を確かめる。
Task: Check that polarisers at 0° and 90° multiply to the zero matrix and that a polariser is idempotent.

```python
import numpy as np
import optics as O

p0 = O.jones_element("polarizer", angle_deg=0.0)     # 透過軸 0° / axis at 0°
p90 = O.jones_element("polarizer", angle_deg=90.0)   # 透過軸 90° / axis at 90°
crossed = p90 @ p0                                    # 光は p0 → p90 の順 / light meets p0 first
print(np.round(crossed, 12))
# 真値(教科書): 直交偏光板の積は零行列、偏光板は射影なので P @ P = P
# Ground truth (textbook): crossed polarisers give the zero matrix; a polariser is a projector, P @ P = P
assert np.abs(crossed).max() < 1e-15
p30 = O.jones_element("polarizer", angle_deg=30.0)
assert np.abs(p30 @ p30 - p30).max() < 1e-15
```

## 45° の 1/4 波長板で直線偏光を円偏光に / A quarter-wave plate at 45° turns linear into circular

やりたいこと: 水平の直線偏光を、進相軸 45° の 1/4 波長板に通して円偏光(|S3| = S0)になることを、別の op(`stokes_from_jones`)で確かめる。
Task: Send horizontal linear light through a quarter-wave plate at 45° and confirm, with another op (`stokes_from_jones`), that it comes out circular (|S3| = S0).

```python
import numpy as np
import optics as O

qwp = O.jones_element("quarter_wave", angle_deg=45.0)
out = O.jones_apply(qwp, [1.0, 0.0])                  # 水平の直線偏光 / horizontal linear light
s = O.stokes_from_jones(out)
print(np.round(s, 12))                               # [1, 0, 0, ±1]
# 真値: 45° の λ/4 板は直線偏光を円偏光にする → S1 = S2 = 0、|S3| = S0 = 1
# Ground truth: a λ/4 plate at 45° makes circular light → S1 = S2 = 0, |S3| = S0 = 1
assert abs(s[0] - 1.0) < 1e-15 and abs(s[1]) < 1e-15 and abs(s[2]) < 1e-15
assert abs(abs(s[3]) - 1.0) < 1e-15
```

## 22.5° の 1/2 波長板で偏光の向きを 45° 回す / A half-wave plate at 22.5° rotates the polarisation by 45°

やりたいこと: 進相軸 θ の 1/2 波長板は直線偏光の向きを 2θ 回す。θ = 22.5° で水平偏光が 45° 偏光になることを確かめる。
Task: A half-wave plate with its fast axis at θ rotates linear polarisation by 2θ; check that θ = 22.5° turns horizontal light into 45° light.

```python
import numpy as np
import optics as O

hwp = O.jones_element("half_wave", angle_deg=22.5)
out = O.jones_apply(hwp, [1.0, 0.0])
# 全体の位相は観測できないので、振幅の比と相対位相で比べる / compare amplitudes and relative phase (global phase is unobservable)
ratio = out[1] / out[0]
print(np.round(out, 12), np.round(ratio, 12))
# 真値: 45° の直線偏光は Ey/Ex = 1(同位相・同振幅)、強度は保存して |Ex|² + |Ey|² = 1
# Ground truth: 45° linear light has Ey/Ex = 1 (equal amplitude, in phase); intensity is conserved
assert abs(ratio - 1.0) < 1e-12
assert abs(np.sum(np.abs(out) ** 2) - 1.0) < 1e-15
```

## 関連 / Related

- [jones_apply](jones_apply.md)
- [stokes_from_jones](stokes_from_jones.md)
- [mueller_element](mueller_element.md)
