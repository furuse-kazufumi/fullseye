# depth_of_field — 被写界深度 / Depth of field

op: `optics.depth_of_field` · 例 2 本 / 2 examples

`coc_mm` は像の側で許す錯乱円の直径(35 mm 判の慣例は 0.03 mm、マシンビジョンでは画素の 1〜2 個分)。`far_mm` は過焦点距離より遠くに合わせると `inf` になる。

## マシンビジョンのレンズの被写界深度 / Depth of field of a machine-vision lens

やりたいこと: マシンビジョンのレンズの被写界深度。`depth_of_field` を使う走る例(コピーしてそのまま動く)。
Task: Depth of field of a machine-vision lens with `depth_of_field` (runnable as is).

```python
import optics as O

f, N, s, c = 25.0, 4.0, 500.0, 2 * 0.00345      # 錯乱円 = 3.45 um の画素 2 個分
r = O.depth_of_field(focal_mm=f, f_number=N, subject_mm=s, coc_mm=c)
# 真値: 過焦点距離 H = f^2/(N c) + f と、近点 s(H-f)/(H+s-2f)・遠点 s(H-f)/(H-s)
H = f * f / (N * c) + f
near = s * (H - f) / (H + s - 2 * f)
far = s * (H - f) / (H - s)
print(round(r["near_mm"], 2), round(r["far_mm"], 2))
assert abs(r["hyperfocal_mm"] - H) < 1e-9 and abs(r["near_mm"] - near) < 1e-9 and abs(r["far_mm"] - far) < 1e-9
```

## 過焦点距離に合わせると、その半分から無限遠まで / Focus at the hyperfocal distance: sharp from half of it to infinity

やりたいこと: 過焦点距離に合わせると、その半分から無限遠まで。`depth_of_field` を使う走る例(コピーしてそのまま動く)。
Task: Focus at the hyperfocal distance: sharp from half of it to infinity with `depth_of_field` (runnable as is).

```python
import optics as O

H = 50.0 ** 2 / (8.0 * 0.03) + 50.0                 # 真値: f = 50 mm、F8、錯乱円 0.03 mm
r = O.depth_of_field(focal_mm=50.0, f_number=8.0, subject_mm=H, coc_mm=0.03)
assert r["far_is_infinite"] and r["far_mm"] == float("inf")
assert abs(r["near_mm"] - H / 2) < 1e-6
```

## 関連 / Related

- [thin_lens](thin_lens.md)
- [mtf_diffraction](mtf_diffraction.md)
