---
op: line_reference
dim: spc
category: line_defect
in: video
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# line_reference — SPC `line_defect` op

- **データ種**: `video` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.line_reference(images, *, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None)` (実装を直接呼ぶなら `import linedefects; linedefects.line_reference(images, *, widths_px=(1.0, 3.0), lengths_px=(16, 32, 64), background_px=8.0, n_directions=None, segments=4, kth=None)`、台帳から引くなら `opsspc.get("line_reference")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Learn from good images what the surface looks like, as the ``reference`` of ``line_defects``.

``images``: 3 or more good images (a list or an array (N, H, W); 16 is a good number), of one size and setup.
Keeps the patch distribution (``patchdist_fit(pool="global", stride=2)``, the step doubled until the images fit
its memory guard), the whitening gain of the line score, the tail of each map and the count of the joined map,
all from good images left out (4 folds for the patch map, one image at a time for the whitening). The settings
of the line score are kept with it; ``line_defects`` refuses other ones.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`line_defect`)

[scratch_reference](scratch_reference.md) · [scratch_regions](scratch_regions.md) · [line_defects](line_defects.md)

---
*Provenance: linedefects.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
