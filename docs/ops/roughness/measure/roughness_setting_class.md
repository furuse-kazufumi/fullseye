---
op: roughness_setting_class
dim: roughness
category: measure
in: 
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# roughness_setting_class — ROUGHNESS `measure` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.roughness_setting_class(Ra=None, Rz=None)` (実装を直接呼ぶなら `import roughness; roughness.roughness_setting_class(Ra=None, Rz=None)`、台帳から引くなら `opsroughness.get("roughness_setting_class")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

見込みの Ra か Rz [mm] から ISO 21920-3 の既定の設定クラス(Sc1〜Sc5)を選ぶ(``table``)。

返り値は ``class``(``"Sc3"`` など)と ``Nis``・``Nic``・``lsc``・``nsc``・``le``(評価長さ = nsc × lsc)・
``dx_max``(すべて mm)。Ra と Rz の両方を渡すと、細かい方(番号の小さい方)ではなく**粗い方**を選ぶ(両方の値を
収める組)。値は表の上限以下で判定する(Sc1 は Ra ≤ 0.02 µm、Sc3 は Ra ≤ 2 µm …)。

## 詳しい使い方ガイド

- [surface_roughness ファミリ ガイド](../guides/surface_roughness.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`measure`)

[surface_params](surface_params.md) · [profile_params](profile_params.md) · [profile_params_21920](profile_params_21920.md) · [surface_psd](surface_psd.md)

---
*Provenance: roughness.py — ROUGHNESS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
