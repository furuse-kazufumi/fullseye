---
op: tb_local_std
dim: 2d
category: typed
in: signal
out: signal
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# tb_local_std — 2D `typed` op

- **データ種**: `signal` → `signal`
- **呼び出し**: `fullseye.apply(img, "tb_local_std", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

![tb_local_std: input → output](../../_fig/tb_local_std.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![tb_local_std: knob a sweep](../../_fig/tb_local_std.a.jpg)

*つまみ b は 4 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![tb_local_std: stages](../../_fig/tb_local_std.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![tb_local_std: other inputs](../../_fig/tb_local_std.inputs.jpg)

## 使い方

Rolling standard deviation with reflected edge windows.

The integer window length ``n`` is rounded up to an odd number for centring.
The estimate uses sample variance (``ddof=1``) and divides the sample
standard deviation by ``c4(n)``. For independent Gaussian samples of
the same positive variance in a complete window, this estimates sigma without bias.
The exact relative standard error there is ``sqrt(1/c4(n)**2 - 1)``;
``1/sqrt(2*(n-1))`` is an approximation, not a bound.
Reflection repeats observations in the first and last ``n//2`` windows,
where neither the unbiasedness nor the stated error applies.

Returns an array the same length as ``x``. With ``return_mask=True``,
returns ``(values, reflected)``, with a Boolean mask true at every
reflected window. A window shorter than three samples or longer than
the signal after centring raises ``ValueError``.

移動窓は次の奇数長に切り上げ、端では反射する。独立で同じ分散の正規標本がそろう
窓では ``c4(n)`` 補正後の標準偏差推定量は不偏。反射窓では標本を重複して使うため、
不偏性や上記の相対標準誤差は適用できない。``return_mask=True`` で反射窓の位置も返す。

2-D 進化レジストリへ橋渡しした 1d の op ``local_std``。実装は同じで、呼び出し規約だけ ``op(v, a, b)`` に合わせてある。``a`` が ``window``(既定 9)を振る。``b`` は未使用。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
img_to_signal 0.50 0.50
tb_local_std 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

次の例は元の台帳 op `local_std` を呼ぶもの。この橋渡し op は同じ実装を `fn(v, a, b)` 規約に合わせただけなので、挙動はそのまま当てはまる(呼び出し形だけ違う)。
- [gallery2d_texture_freq](../../../../examples/gallery2d_texture_freq.py) — `py -3.11 examples/gallery2d_texture_freq.py`

## 型が繋がる次の op(`signal` を入力に取れる)

[identity](../misc/identity.md) · [tb_create_funct_1d_array](tb_create_funct_1d_array.md) · [tb_smooth_funct_1d_gauss](tb_smooth_funct_1d_gauss.md) · [tb_smooth_funct_1d_mean](tb_smooth_funct_1d_mean.md) · [tb_derivate_funct_1d](tb_derivate_funct_1d.md) · [tb_integrate_funct_1d](tb_integrate_funct_1d.md) · [tb_zero_crossings_funct_1d](tb_zero_crossings_funct_1d.md) · [tb_abs_funct_1d](tb_abs_funct_1d.md)

## 同カテゴリ(`typed`)

[tb_points_to_voxel](tb_points_to_voxel.md) · [tb_estimate_point_normals](tb_estimate_point_normals.md) · [tb_iss_keypoints](tb_iss_keypoints.md) · [tb_project_points](tb_project_points.md) · [tb_render_point_depth](tb_render_point_depth.md) · [tb_points_render](tb_points_render.md) · [tb_statistical_outlier_removal](tb_statistical_outlier_removal.md) · [tb_radius_outlier_removal](tb_radius_outlier_removal.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
