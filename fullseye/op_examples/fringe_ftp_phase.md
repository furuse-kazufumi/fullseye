# fringe_ftp_phase — 縞 1 枚から高さ(フーリエ変換法) / Height from a single fringe image (Fourier-transform profilometry)

op: `fringe.fringe_ftp_phase` · 例 2 本 / 2 examples

Takeda の方法: 2-D FFT で搬送波の片側のスペクトルを窓で抜き、位相を戻して搬送波の傾きを除く。1 枚で済むが、対象の位相の帯域が搬送波と直流の間に収まる必要がある(急な高さ・段差では誤る)。返る位相は平均を 0 にしてある(全体の定数は決まらない)。縞の無い一定の画像は断る。
Takeda's method: window one carrier sideband of the 2-D FFT, return to a complex signal and remove the carrier ramp. One image suffices, but the object's phase band must fit between the carrier and DC (steep heights and steps fail). The returned phase has zero mean (the global constant is not determined). A constant image with no fringes is refused.

## 1 枚の縞からなめらかな山を測る / Measure a smooth bump from one fringe image

やりたいこと: ガウス形の山(高さ 2 rad)を周期 8 画素の縦縞 1 枚にし、復元した位相と真の位相(どちらも平均 0)を比べる。精度は位相シフト法より落ちるので、その差も数で見る。
Task: Put a Gaussian bump (2 rad high) on one image of 8-pixel vertical fringes and compare the recovered phase with the truth (both mean-free). Accuracy is lower than phase shifting; the example measures how much.

```python
import numpy as np
import fringe as F

H, W = 96, 128
y, x = np.mgrid[0:H, 0:W]
truth = 2.0 * np.exp(-((x - 64) ** 2 + (y - 48) ** 2) / (2 * 15.0 ** 2))        # rad
image = F.synthesize_fringes(truth, n_steps=3, freq=W / 8.0)[0]                  # 1 枚だけ / one frame
z, info = F.fringe_ftp_phase(image, carrier_axis="x", return_info=True)
err = z - (truth - truth.mean())                                                   # 平均を揃える / match the means
rms, worst = float(np.sqrt(np.mean(err ** 2))), float(np.abs(err).max())
print(info["carrier_period"], round(rms, 4), round(worst, 4))                     # 8.0 0.0189 0.1107
# 真値: 縞を作った位相(平均 0 にしたもの)。RMS 0.03 rad・最大 0.15 rad 以内(山の高さの 1.5 %・7.5 %)
# Ground truth: the phase the fringes were made from (mean-free); RMS within 0.03 rad, worst within 0.15 rad
assert abs(info["carrier_period"] - 8.0) < 1e-9
assert rms < 0.03 and worst < 0.15
```

## 縞の無い画像は断る / An image without fringes is refused

やりたいこと: 一定の明るさの画像を渡すと、丸め誤差から位相を作らずに断ることを確かめる。同じ大きさの縞のある画像は通る。
Task: Check that a constant image is refused instead of producing a phase from rounding noise, while a fringe image of the same size passes.

```python
import numpy as np
import fringe as F

flat = np.full((64, 64), 0.5)
try:
    F.fringe_ftp_phase(flat)
    msg = ""
except ValueError as e:
    msg = str(e)
print(msg)
x = np.arange(64)
fringes = np.broadcast_to(0.5 + 0.4 * np.cos(2 * np.pi * x / 8.0), (64, 64))
z = F.fringe_ftp_phase(fringes, carrier_axis="x")
# 真値: 縞が無ければ位相は無い / 傾きの無いまっすぐな縞の位相は平らで 0
# Ground truth: no fringes, no phase; straight untilted fringes give a flat zero phase
assert "constant" in msg
assert np.abs(z).max() < 1e-6                         # 実測 8e-8 rad / measured 8e-8 rad
```

## 関連 / Related

- [decode_fringe](decode_fringe.md)
- [wrapped_phase](wrapped_phase.md)
