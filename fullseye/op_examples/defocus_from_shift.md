# defocus_from_shift — 焦点のずれ(µm)を焦点ずれの波面収差(波)に換算 / Axial focus shift to defocus wavefront error in waves

op: `optics.defocus_from_shift` · 例 2 本 / 2 examples

`f/N` の光束で検出器を `shift_um` 動かした時の瞳の縁の焦点ずれ `W020 = shift/(8λN²)`(波)。符号は `shift_um` の符号(正 = 検出器が焦点より遠い)。`pupil_psf` の `defocus_waves` にそのまま渡せる。近軸の値なので、F 値が小さいと厳密な値から少しずれる。/ Paraxial Seidel defocus at the pupil edge; feeds `pupil_psf`'s `defocus_waves`.

## 8λN² のずれがちょうど 1 波 / A shift of 8λN² is exactly one wave

やりたいこと: λ = 0.55 µm・F5.6 で 8λN² µm(約 138 µm)ずらすと 1 波、量が線形で符号を保つ事を確かめる。
Task: At λ = 0.55 µm, f/5.6 a shift of 8λN² µm (about 138 µm) is one wave; the result is linear and keeps the sign.

```python
import optics

lam, N = 0.55, 5.6
one = 8.0 * lam * N ** 2                             # 137.98 µm
w = optics.defocus_from_shift(shift_um=one, wavelength_um=lam, f_number=N)
print(one, w)
assert abs(w - 1.0) < 1e-12                          # 真値 W020 = δ/(8λN²) / ground truth
assert abs(optics.defocus_from_shift(-one / 4, lam, N) + 0.25) < 1e-12   # 線形・符号 / linear, signed
assert abs(optics.defocus_from_shift(one, lam, 2 * N) - 0.25) < 1e-12    # N² に反比例 / inverse in N²
```

## 光線追跡の OPD と同じ値になる / Agrees with the ray-traced OPD

やりたいこと: F5 の放物面鏡で像面を 10 µm 遠ざけた時の光線追跡の OPD(瞳の縁)と、この op の値を突き合わせる(2 つの計算経路)。
Task: Move the image plane of an f/5 paraboloid by 10 µm and compare the ray-traced OPD at the pupil edge with this op (two computation paths).

```python
import numpy as np
import optics
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 10.0, "mirror": True}], stop=0)
p = RT.paraxial_trace(mirror)
w_op = optics.defocus_from_shift(10.0, mirror["wavelength_um"], p["fno"])           # 経路 1 / path 1
opd = RT.opd_map(mirror, field=0.0, size=65, image_mm=p["image_mm"] + 0.010, fill=np.nan)
w_trace = opd[32, 64]                                                               # 経路 2: 縁 / path 2: edge
print(w_op, w_trace)                                 # 0.0851 と 0.0849 波
assert abs(w_op - w_trace) / w_op < 0.005            # 差は近軸近似(F5 で 0.3 % 程度)/ the paraxial approximation
```

## 関連 / Related

- [pupil_psf](pupil_psf.md)
- [opd_map](opd_map.md)
- [through_focus_mtf](through_focus_mtf.md)
