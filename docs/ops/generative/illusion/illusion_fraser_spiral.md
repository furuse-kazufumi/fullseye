---
op: illusion_fraser_spiral
dim: generative
category: illusion
in: 
out: rgb
gpu: なし
examples: [gallery_illusion_invariants]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# illusion_fraser_spiral — GENERATIVE `illusion` op

- **データ種**: `なし` → `rgb`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.illusion_fraser_spiral(rings: 'int' = 7, tilt_deg: 'float' = 22.0, size: 'int' = 520) -> 'np.ndarray'` (実装を直接呼ぶなら `import illusion; illusion.illusion_fraser_spiral(rings: 'int' = 7, tilt_deg: 'float' = 22.0, size: 'int' = 520) -> 'np.ndarray'`、台帳から引くなら `opsgenerative.get("illusion_fraser_spiral")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

フレーザー錯視。**渦に見えるが、実体は同心円**。

不変量: どの環も半径が一定(渦なら半径は角度とともに増える)。

## 詳しい使い方ガイド

- [generative_art ファミリ ガイド](../guides/generative_art.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery_illusion_invariants](../../../../examples/gallery_illusion_invariants.py) — `py -3.11 examples/gallery_illusion_invariants.py`

## 型が繋がる次の op(`rgb` を入力に取れる)

—

## 同カテゴリ(`illusion`)

[illusion_cafe_wall](illusion_cafe_wall.md) · [illusion_muller_lyer](illusion_muller_lyer.md) · [illusion_ponzo](illusion_ponzo.md) · [illusion_zollner](illusion_zollner.md) · [illusion_poggendorff](illusion_poggendorff.md) · [illusion_ebbinghaus](illusion_ebbinghaus.md) · [illusion_kanizsa](illusion_kanizsa.md) · [illusion_checker_shadow](illusion_checker_shadow.md)

---
*Provenance: illusion.py — GENERATIVE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
