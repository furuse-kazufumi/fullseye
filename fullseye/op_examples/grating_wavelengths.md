# grating_wavelengths — 回折格子の式を波長について解く(CD・DVD の虹色) / Solve the grating equation for the wavelength (CD and DVD colours)

op: `matappear.grating_wavelengths` · 例 2 本 / 2 examples

d(sin θ_out − sin θ_in) = mλ を λ [nm] について解く。`pitch_um` は溝の間隔 d [µm](CD 1.6、DVD 0.74 は公開の規格値)。返り値の形は `(..., len(orders))`。可視の外の解もそのまま返す。
Solves d (sin theta_out - sin theta_in) = m lambda for lambda [nm]. `pitch_um` is the groove spacing d [um] (CD 1.6, DVD 0.74 are the published format values). Output shape `(..., len(orders))`; solutions outside the visible are returned as is.

## CD を見る方向ごとの色(1 次と 2 次) / The colour a CD shows in each direction (first and second order)

やりたいこと: 白い光を垂直に当てた CD を sin θ_out = 0.3 と 0.5 の向きから見たとき、1 次と 2 次で届く波長を出し、λ = d sin θ_out / m と比べる。
Task: A CD lit normally with white light, viewed at sin theta_out = 0.3 and 0.5: the wavelengths arriving in first and second order, compared with lambda = d sin theta_out / m.

```python
import numpy as np
import matappear

lam = matappear.grating_wavelengths(pitch_um=1.6, sin_in=0.0, sin_out=np.array([0.3, 0.5]), orders=(1, 2))
print(lam)                                  # [[480. 240.] [800. 400.]]
truth = np.array([[1600 * 0.3 / 1, 1600 * 0.3 / 2], [1600 * 0.5 / 1, 1600 * 0.5 / 2]])
assert lam.shape == (2, 2)
assert np.allclose(lam, truth, rtol=0, atol=1e-9)
```

## DVD は溝が細かいので同じ向きでも波長が短い / A DVD's finer pitch gives shorter wavelengths in the same direction

やりたいこと: 同じ向き(sin θ_in = −0.2、sin θ_out = 0.6)で、DVD(0.74 µm)の 1 次の波長は CD(1.6 µm)の 0.74/1.6 倍になることを確かめる。
Task: In the same geometry (sin theta_in = -0.2, sin theta_out = 0.6) the DVD (0.74 um) first-order wavelength is 0.74/1.6 times the CD's (1.6 um).

```python
import matappear

cd = matappear.grating_wavelengths(1.6, -0.2, 0.6, orders=(1,))[0]
dvd = matappear.grating_wavelengths(0.74, -0.2, 0.6, orders=(1,))[0]
print(round(float(cd), 3), round(float(dvd), 3))      # 1280.0 592.0
assert abs(cd - 1600 * (0.6 + 0.2)) < 1e-9             # 真値 λ = d (sin_out - sin_in) / m
assert abs(dvd / cd - 0.74 / 1.6) < 1e-12
```

## 関連 / Related

- [wave_grating_orders](wave_grating_orders.md)
- [thin_film_reflectance](thin_film_reflectance.md)
