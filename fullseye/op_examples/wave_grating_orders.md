# wave_grating_orders — 回折格子が各次数を送る角度(伝わらない次数の印つき) / Where a grating sends each order, with evanescent orders marked

op: `mathops.wave_grating_orders` · 例 3 本 / 3 examples

d(sin θ_out − sin θ_in) = mλ を角度について解く。|sin θ_out| > 1 の次数は伝わらない(`propagates=False`、`angle_deg` は NaN)。逆に波長を解くのは `grating_wavelengths`。
Solves d (sin theta_out - sin theta_in) = m lambda for the angle. Orders with |sin theta_out| > 1 do not propagate (`propagates=False`, `angle_deg` NaN). The inverse (solving for lambda) is `grating_wavelengths`.

## CD(溝の間隔 1.6 µm)の緑の各次数 / Orders of green light on a CD (1.6 um pitch)

やりたいこと: 垂直に入った 550 nm の光の ±1・±2・±3 次の角度を出し、sin θ = mλ/d と比べる。±3 次は |sin| = 1.031 > 1 なので伝わらない。
Task: Angles of the ±1, ±2, ±3 orders of 550 nm light at normal incidence, compared with sin theta = m lambda/d; ±3 has |sin| = 1.031 > 1 and does not propagate.

```python
import numpy as np
import mathops

t = mathops.wave_grating_orders(pitch_um=1.6, wavelength_nm=550.0, sin_in=0.0, orders=(-3, -2, -1, 1, 2, 3))
print(t["order"], np.round(t["angle_deg"], 4), t["propagates"])
orders = np.array([-3, -2, -1, 1, 2, 3])
for key in ("order", "angle_deg", "sin_out", "propagates"):
    assert np.shape(t[key]) == (6,), key
assert np.array_equal(t["order"], orders)
s = orders * 0.550 / 1.6
propagates = np.abs(s) <= 1
angles = np.asarray(t["angle_deg"])
assert np.allclose(t["sin_out"], s, rtol=0, atol=1e-12)
assert np.array_equal(t["propagates"], propagates)
assert np.allclose(angles[propagates], np.degrees(np.arcsin(s[propagates])), rtol=0, atol=1e-9)
assert np.isnan(angles[~propagates]).all()
```

## 斜めに入ると次数が消える(DVD、溝 0.74 µm) / Oblique incidence removes orders (DVD, 0.74 um pitch)

やりたいこと: DVD に赤(650 nm)を sin θ_in = 0.2 で入れると、+1 次は sin = 0.878 + 0.2 > 1 で伝わらず、−1 次は伝わる。
Task: Red light (650 nm) on a DVD at sin theta_in = 0.2: the +1 order has sin = 0.878 + 0.2 > 1 and is evanescent, the -1 order propagates.

```python
import math
import mathops

t = mathops.wave_grating_orders(pitch_um=0.74, wavelength_nm=650.0, sin_in=0.2, orders=(-1, 1))
print(t["sin_out"], t["propagates"])
assert abs(t["sin_out"][1] - (0.650 / 0.74 + 0.2)) < 1e-12 and not t["propagates"][1]
assert abs(t["sin_out"][0] - (-0.650 / 0.74 + 0.2)) < 1e-12 and t["propagates"][0]
assert abs(t["angle_deg"][0] - math.degrees(math.asin(0.2 - 0.650 / 0.74))) < 1e-9
```

## grating_wavelengths との往復で波長が戻る / A round trip with grating_wavelengths returns the wavelength

やりたいこと: まず出射角を格子の式で別に検算する。この op で出した角度を `grating_wavelengths` に渡して波長を解き直すと、出発の 532 nm に戻ることを確かめる(2 つの op は互いの逆)。
Task: First check the output angles against the grating equation. Feed the angle sines from this op back to `grating_wavelengths`; solving for lambda returns the starting 532 nm (the two ops invert each other).

```python
import numpy as np
import matappear
import mathops

lam, d, s_in = 532.0, 1.6, 0.1
t = mathops.wave_grating_orders(pitch_um=d, wavelength_nm=lam, sin_in=s_in, orders=(1, 2))
orders = np.array([1, 2])
for key in ("order", "angle_deg", "sin_out", "propagates"):
    assert np.shape(t[key]) == (2,), key
assert np.array_equal(t["order"], orders)
expected_sin = s_in + orders * (lam / 1000.0) / d
assert np.array_equal(t["propagates"], [True, True])
assert np.allclose(t["sin_out"], expected_sin, rtol=0, atol=1e-12)
assert np.allclose(t["angle_deg"], np.degrees(np.arcsin(expected_sin)), rtol=0, atol=1e-9)
back = np.array([matappear.grating_wavelengths(d, s_in, s_out, orders=(m,))[0]
                 for m, s_out in zip(orders, t["sin_out"], strict=True)])
assert back.shape == (2,)
print(np.round(back, 9))                    # [532. 532.]
assert np.allclose(back, lam, rtol=0, atol=1e-9)
```

## 関連 / Related

- [grating_wavelengths](grating_wavelengths.md)
- [grating_dispersion](grating_dispersion.md)
