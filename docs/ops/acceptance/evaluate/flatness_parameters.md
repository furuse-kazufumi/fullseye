---
op: flatness_parameters
dim: acceptance
category: evaluate
in: points
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# flatness_parameters — ACCEPTANCE `evaluate` op

- **データ種**: `points` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.flatness_parameters(points, outward=None)` (実装を直接呼ぶなら `import acceptance3d; acceptance3d.flatness_parameters(points, outward=None)`、台帳から引くなら `opsacceptance.get("flatness_parameters")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

平面の点群の平面度のパラメータを ISO 12781 の名前で返す(``table``)。基準は最小二乗の平面 LSPL。

``FLTt``(基準面から最も高い山と最も深い谷までの距離の和)と ``FLTq``(基準面からの距離の二乗平均平方根)を返す。
``FLTp``(基準面から最も高い山まで)と ``FLTv``(基準面から最も深い谷まで、正の大きさ)は、どちらが材料の側かで
入れ替わるので、*outward*(材料の外を向く向き、長さは問わない 3 成分)を渡した時だけ返す。局所の偏差は基準面に
垂直に測り、材料の側を負とする(ISO 12781-1 の約束)。``FLTt = FLTp + FLTv``。

``plane_flatness_error``(VDI/VDE 2634 の F、最大偏差の点を除いて当て直す)と違い、点を除かない(全点で評価する)。
最小領域の平面 MZPL は求めない(``FLTt`` は MZPL で測った値以上になる)。

返す ``dict``: ``FLTt``・``FLTq``・(*outward* があれば)``FLTp``・``FLTv``、``reference`` = ``"LSPL"``、
``normal``(*outward* があればその側を向く)、``center``、``n_points``、``labels``(``"FLTt 0.012 (LSPL)"`` の形の
文字列の dict、数は有効数字 6 桁)。

**Raises** ``ValueError``: 点が (N, 3) でない・10 点未満・非有限、共線、*outward* が 3 成分の有限で 0 でない
ベクトルでない、*outward* が基準面とほぼ平行(どちらの側か決まらない)。

## 詳しい使い方ガイド

- [optical_3d_acceptance ファミリ ガイド](../guides/optical_3d_acceptance.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[acceptance_verdict](acceptance_verdict.md) · [acceptance_scan](../simulate/acceptance_scan.md) · [virtual_acceptance_test](../simulate/virtual_acceptance_test.md) · [acceptance_error_budget](../budget/acceptance_error_budget.md)

## 同カテゴリ(`evaluate`)

[sphere_probing_error](sphere_probing_error.md) · [sphere_spacing_error](sphere_spacing_error.md) · [plane_flatness_error](plane_flatness_error.md) · [acceptance_verdict](acceptance_verdict.md)

---
*Provenance: acceptance3d.py — ACCEPTANCE operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
