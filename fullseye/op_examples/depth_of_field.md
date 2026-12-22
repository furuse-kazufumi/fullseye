# depth_of_field — 被写界深度(近点・遠点・過焦点距離) / Depth of field: near limit, far limit, hyperfocal distance

op: `optics.depth_of_field` · 例 3 本 / 3 examples

錯乱円のモデル。過焦点距離 `H = f²/(N c) + f`、ピントの距離 `s` で `near = s(H − f)/(H + s − 2f)`、`far = s(H − f)/(H − s)`。`s ≥ H` で `far_mm` は `inf`(`far_is_infinite` が True)。`coc_mm` は像面の許容錯乱円で、35 mm 判の慣習は 0.03 mm、マシンビジョンでは画素ピッチの 1〜2 倍が目安。回折は入っていない(小さな絞りでは回折が先に効く)。距離はすべて mm(薄肉レンズからの距離)。
Circle-of-confusion model. Hyperfocal distance `H = f²/(N c) + f`; focused at `s`: `near = s(H − f)/(H + s − 2f)`, `far = s(H − f)/(H − s)`. For `s ≥ H`, `far_mm` is `inf` (`far_is_infinite` True). `coc_mm` is the acceptable blur circle in the image plane: 0.03 mm by the 35 mm convention, 1–2 pixel pitches in machine vision. Diffraction is not included (it dominates at small apertures). All distances in mm from the (thin) lens.

## 教科書の別の形の式と比べる / Compare with the textbook's other form

やりたいこと: 50 mm f/8、2 m にピント、錯乱円 0.03 mm の近点・遠点を、教科書のもう 1 つの形 `s f² / (f² ± N c (s − f))` と比べる。
Task: For 50 mm f/8 focused at 2 m with a 0.03 mm circle of confusion, compare the near and far limits with the textbook's other form `s f² / (f² ± N c (s − f))`.

```python
import optics as O

f, N, s, c = 50.0, 8.0, 2000.0, 0.03
d = O.depth_of_field(focal_mm=f, f_number=N, subject_mm=s, coc_mm=c)
near_ref = s * f ** 2 / (f ** 2 + N * c * (s - f))
far_ref = s * f ** 2 / (f ** 2 - N * c * (s - f))
print({k: round(v, 2) if isinstance(v, float) else v for k, v in d.items()})
# 真値: 同じ錯乱円モデルを別の形で書いた閉形式 / Ground truth: the same model written in another closed form
assert abs(d["near_mm"] - near_ref) < 1e-9 and abs(d["far_mm"] - far_ref) < 1e-9
assert abs(d["depth_mm"] - (far_ref - near_ref)) < 1e-9 and d["near_mm"] < s < d["far_mm"]
```

## 過焦点距離にピントを合わせる / Focus at the hyperfocal distance

やりたいこと: 過焦点距離 H = 10 466.67 mm にピントを合わせると、近点がちょうど H/2 になり遠点が無限遠になることを確かめる。
Task: Focus at the hyperfocal distance H = 10 466.67 mm and check the near limit is exactly H/2 and the far limit is infinity.

```python
import math
import optics as O

H = 50.0 ** 2 / (8.0 * 0.03) + 50.0                    # 10466.67 mm
d = O.depth_of_field(focal_mm=50.0, f_number=8.0, subject_mm=H, coc_mm=0.03)
print(round(d["hyperfocal_mm"], 2), round(d["near_mm"], 2), d["far_mm"], d["far_is_infinite"])
# 真値: 過焦点距離の定義 → 近点 = H/2、遠点 = ∞ / Ground truth: by definition of the hyperfocal distance
assert abs(d["hyperfocal_mm"] - H) < 1e-9
assert abs(d["near_mm"] - H / 2) < 1e-9
assert math.isinf(d["far_mm"]) and d["far_is_infinite"] is True
```

## マシンビジョンのレンズで画素ピッチを錯乱円にする / Machine-vision lens with the pixel pitch as the blur circle

やりたいこと: 25 mm f/4 のレンズで 300 mm 先を撮り、錯乱円を画素 2 個分(3.45 µm × 2)にしたときの被写界深度を求め、絞りを f/8 にすると深度がほぼ 2 倍になることを確かめる。
Task: A 25 mm f/4 lens at 300 mm with the blur circle set to two 3.45 µm pixels: find the depth of field and check that stopping down to f/8 roughly doubles it.

```python
import optics as O

c = 2 * 3.45e-3                                        # mm
d4 = O.depth_of_field(focal_mm=25.0, f_number=4.0, subject_mm=300.0, coc_mm=c)
d8 = O.depth_of_field(focal_mm=25.0, f_number=8.0, subject_mm=300.0, coc_mm=c)
print(round(d4["depth_mm"], 3), round(d8["depth_mm"], 3), round(d8["depth_mm"] / d4["depth_mm"], 4))
# 真値: 深度 = 2 N c s(s − f) f² / (f⁴ − N² c² (s − f)²)(上の 2 つの式の差)
# Ground truth: depth = 2 N c s(s − f) f² / (f⁴ − N² c² (s − f)²), the difference of the two limits above
f, s = 25.0, 300.0
ref = lambda N: 2 * N * c * s * (s - f) * f ** 2 / (f ** 4 - (N * c * (s - f)) ** 2)
assert abs(d4["depth_mm"] - ref(4.0)) < 1e-9 and abs(d8["depth_mm"] - ref(8.0)) < 1e-9
assert 2.0 < d8["depth_mm"] / d4["depth_mm"] < 2.01
```

## 関連 / Related

- [project_points](project_points.md)
