# synthesize_fringes — 既知の高さから位相シフト縞を作る / Synthesise phase-shifted fringes from a known height

op: `fringe.synthesize_fringes` · 例 2 本 / 2 examples

総位相 `φ = 2π·freq·x/W + phase_gain·height`(搬送波は視野を `freq` 周期で横切る)、各フレーム `I_n = bias + amplitude·cos(φ − 2πn/N)`。値は [0, 1] に切る。`return_phase=True` で真の総位相も返す。試験や検算用の入力を作る op。
Total phase `φ = 2π·freq·x/W + phase_gain·height` (the carrier crosses the field `freq` times); frame `I_n = bias + amplitude·cos(φ − 2πn/N)`, clipped to [0, 1]. `return_phase=True` also returns the true total phase. It makes test and check inputs.

## 4 ステップの縞の値を式と比べる / Compare 4-step fringe values with the formula

やりたいこと: 高さ 0 の面に 4 周期の搬送波で 4 枚の縞を作り、各画素の値が bias + amplitude·cos(2π·4·x/W − nπ/2) になることを確かめる。
Task: Make four frames with a 4-period carrier on a flat (zero-height) surface and check every pixel is bias + amplitude·cos(2π·4·x/W − nπ/2).

```python
import numpy as np
import fringe as F

H, W = 8, 64
imgs = F.synthesize_fringes(np.zeros((H, W)), n_steps=4, freq=4.0, bias=0.5, amplitude=0.4)
x = np.arange(W)
ref = np.stack([np.broadcast_to(0.5 + 0.4 * np.cos(2 * np.pi * 4 * x / W - n * np.pi / 2), (H, W)) for n in range(4)])
print(imgs.shape, np.round(imgs[:, 0, 0], 3))          # 0.9, 0.5, 0.1, 0.5
# 真値: 位相シフト縞の式 / Ground truth: the phase-shift fringe formula
assert imgs.shape == (4, H, W)
assert np.abs(imgs - ref).max() < 1e-15
```

## 高さが位相になる / Height becomes phase

やりたいこと: `return_phase=True` で真の総位相を受け取り、それが搬送波 + phase_gain·高さ になっていること、1 枚目の縞が cos(総位相) から作られていることを確かめる。
Task: Get the true total phase with `return_phase=True` and check it is carrier + phase_gain·height and that frame 0 is built from cos(total phase).

```python
import numpy as np
import fringe as F

H, W = 32, 48
y, x = np.mgrid[0:H, 0:W]
height = 0.02 * (x - W / 2) ** 2 / W                    # 放物面の高さ / a parabolic height
imgs, phase = F.synthesize_fringes(height, n_steps=3, freq=2.0, phase_gain=5.0, return_phase=True)
carrier = 2 * np.pi * 2.0 * x / W
print(round(float(phase.max()), 4))
# 真値: φ = 搬送波 + gain·h、I_0 = 0.5 + 0.5 cos φ / Ground truth
assert np.abs(phase - (carrier + 5.0 * height)).max() < 1e-12
assert np.abs(imgs[0] - (0.5 + 0.5 * np.cos(phase))).max() < 1e-15
```

## 関連 / Related

- [wrapped_phase](wrapped_phase.md)
- [decode_fringe](decode_fringe.md)
- [fringe_ftp_phase](fringe_ftp_phase.md)
