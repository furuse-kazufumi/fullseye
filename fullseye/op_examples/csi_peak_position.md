# csi_peak_position — 白色干渉の包絡線の頂点から高さ / Height from the coherence envelope peak (white-light interferometry)

op: `interferometry.csi_peak_position` · 例 3 本 / 3 examples

z 走査の干渉信号の包絡線(コヒーレンス)が最大になる位置が面の高さ。位相と違い周期が無いので、縞の次数を間違えることもアンラップも無い。`mode` は `"gaussian"`(既定、雑音の無い信号で最も正確)・`"centroid"`(雑音に強いが、走査の中央へ引っぱられる)・`"parabolic"`・`"peak"`。走査の刻みは λ/4 より細かくする。入力の信号は `interferometry.csi_signal_simulate` で作れる(往復なので縞 1 本は高さで λ/2)。
The surface height is where the envelope (coherence) of the z-scan interferogram peaks. Unlike a phase it has no period, so no fringe order to get wrong and no unwrapping. `mode` is `"gaussian"` (default, most exact on clean data), `"centroid"` (robust to noise but pulled toward the scan centre), `"parabolic"` or `"peak"`. The scan step must be finer than λ/4. `interferometry.csi_signal_simulate` makes the input (double pass: one fringe is λ/2 of height).

## 走査の刻みより細かく高さを読む / Read the height finer than the scan step

やりたいこと: 刻み 0.05 µm の走査で、面の高さ 6.0123 µm と 5.98 µm(刻みの間)が読めることを確かめる。
Task: With a 0.05 µm scan step, check that surface heights of 6.0123 µm and 5.98 µm (between scan planes) are read back.

```python
import interferometry as IF

for surface in (6.0123, 5.98):
    sig = IF.csi_signal_simulate(surface_um=surface, z_step_um=0.05, n_planes=241, wavelength_um=0.6)
    z = IF.csi_peak_position(sig, z_step_um=0.05, wavelength_um=0.6)
    print(surface, round(z, 7))
    # 真値: 信号を作った高さ / Ground truth: the height the scan was simulated at
    assert abs(z - surface) < 1e-6
```

## λ/2 より大きな段差も一度で測る / A step larger than λ/2 in one go

やりたいこと: 2 つの画素の高さが 3.7 µm 違う(縞 12 本分を超える段差)とき、位相なら次数が分からないが、包絡線では差がそのまま読めることを確かめる。
Task: Two pixels 3.7 µm apart in height (over 12 fringes) — ambiguous for a phase method — and check the envelope reads the difference directly.

```python
import interferometry as IF

kw = dict(z_step_um=0.05, n_planes=241, wavelength_um=0.6)
low = IF.csi_peak_position(IF.csi_signal_simulate(surface_um=4.1, **kw), z_step_um=0.05, wavelength_um=0.6)
high = IF.csi_peak_position(IF.csi_signal_simulate(surface_um=7.8, **kw), z_step_um=0.05, wavelength_um=0.6)
print(round(low - 4.1, 6), round(high - 7.8, 6), round(high - low, 6), "um")   # 3.699989 um = 12.3 fringes
# 真値: 作った高さ 4.1・7.8 µm と段差 3.7 µm。走査の中央(6 µm)から外れると Hilbert 包絡線の偏りで
# 約 −1.3e-4 µm ずれる(中央なら 1e-7 µm 未満)
# Ground truth: the simulated 4.1 and 7.8 µm and the 3.7 µm step; off the scan centre the Hilbert envelope
# biases each height by about −1.3e-4 µm (below 1e-7 µm at the centre)
assert abs(low - 4.1) < 5e-4 and abs(high - 7.8) < 5e-4
assert abs((high - low) - 3.7) < 1e-4
```

## 雑音があるときの推定法の違い / Estimators under noise

やりたいこと: 1 % の雑音を足した 50 回の走査で、`"centroid"`(面が走査の中央)が `"gaussian"` より誤差が小さいことを確かめる。
Task: Over 50 scans with 1 % noise, check that `"centroid"` (surface at the scan centre) beats `"gaussian"`.

```python
import numpy as np
import interferometry as IF

errs = {"centroid": [], "gaussian": []}
for seed in range(50):
    sig = IF.csi_signal_simulate(surface_um=6.0, z_step_um=0.05, n_planes=241, noise=0.01, seed=seed)
    for mode in errs:
        errs[mode].append(IF.csi_peak_position(sig, z_step_um=0.05, mode=mode) - 6.0)
rms = {m: float(np.sqrt(np.mean(np.square(e)))) for m, e in errs.items()}
print({m: round(v, 4) for m, v in rms.items()})
# 真値: 面の高さ 6.0 µm に対する誤差。中央の面では centroid が数倍よい(docstring の実測: 0.022 対 0.140 µm)
# Ground truth: error against the true 6.0 µm; centred, centroid is several times better
assert len(errs["centroid"]) == 50
assert rms["centroid"] < 0.05 and rms["centroid"] < rms["gaussian"] / 2
```

## 関連 / Related

- [wrapped_phase](wrapped_phase.md)
