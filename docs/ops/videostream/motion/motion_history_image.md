---
op: motion_history_image
dim: videostream
category: motion
in: video
out: video
gpu: なし
examples: [video_streaming]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# motion_history_image — VIDEOSTREAM `motion` op

- **データ種**: `video` → `video`
- **呼び出し**: `import fullseye as fs; fs.ledger.motion_history_image(video, tau: 'int' = 15, threshold: 'float' = 0.1) -> 'np.ndarray'` (実装を直接呼ぶなら `import videostream; videostream.motion_history_image(video, tau: 'int' = 15, threshold: 'float' = 0.1) -> 'np.ndarray'`、台帳から引くなら `opsvideostream.get("motion_history_image")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Bobick–Davis Motion History Image per frame → ``(T, H, W)`` in ``[0, 1]`` (``video``).

Frame ``t`` is the MHI of frames ``0..t``: 1 where motion is happening,
decaying by ``1/tau`` per frame elsewhere. The last frame is the classic
single-image temporal template of the whole clip's motion.

## 詳しい使い方ガイド

- [video_streaming ファミリ ガイド](../guides/video_streaming.md)

## 背景知識ガイド(この op の手前にある物理・規約)

- [mv_cables](../../optics/guides/mv_cables.md) — ケーブル（規格・速度・給電・ロボットケーブル）
- [mv_frame_grabbers](../../optics/guides/mv_frame_grabbers.md) — フレームグラバーボード（光学系ではないが、撮れるかを決める）
- [mv_standards](../../optics/guides/mv_standards.md) — カメラインターフェースの規格と団体

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [video_streaming](../../../../examples/video_streaming.py) — `py -3.11 examples/video_streaming.py`

## 型が繋がる次の op(`video` を入力に取れる)

[temporal_median_window](../window/temporal_median_window.md) · [moving_average_window](../window/moving_average_window.md) · [background_subtraction_window](../window/background_subtraction_window.md) · [frame_difference_causal](../recursive/frame_difference_causal.md) · [exponential_background](../recursive/exponential_background.md) · [exponential_foreground](../recursive/exponential_foreground.md) · [running_mean_std](../recursive/running_mean_std.md) · [optical_flow_magnitude_stream](../flow/optical_flow_magnitude_stream.md)

## 同カテゴリ(`motion`)

[motion_energy_image](motion_energy_image.md) · [three_frame_difference](three_frame_difference.md)

---
*Provenance: videostream.py — VIDEOSTREAM operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
