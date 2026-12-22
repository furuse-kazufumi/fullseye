---
op: gum_report
dim: spc
category: uncertainty
in: table
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# gum_report — SPC `uncertainty` op

- **データ種**: `table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.gum_report(expanded, estimate=None, unit='', name='Y', digits=2, round_up=False)` (実装を直接呼ぶなら `import spc; spc.gum_report(expanded, estimate=None, unit='', name='Y', digits=2, round_up=False)`、台帳から引くなら `opsspc.get("gum_report")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

``gum_expanded`` の結果を GUM(JCGM 100)7.2 の形の報告にする(``table``)。

返り値: ``text``(``Y = (y ± U) unit`` と、U = k·u_c、u_c、k、その決め方(t 分布と有効自由度、または正規分布)、
区間の信頼の水準を 1 文で)、``concise``(7.2.2 の括弧の形 ``Y = y(u_c) unit``、括弧の数は y の最後の桁の単位で
数えた u_c)、``y`` / ``U`` / ``u_c``(丸めた文字列)、``k``(小数 2 桁の文字列)、``level_percent``、
``distribution``(``t`` か ``normal``)、``dof``(使った自由度、正規なら ``inf``)。

丸め(7.2.6): U と u_c は有効数字 *digits* 桁(既定 2、1〜3)、y は U と同じ桁(``concise`` の y は u_c と同じ桁)。
丸めは四捨五入で、*round_up* = True なら U と u_c を切り上げる(7.2.6 が「切り上げた方がよい時がある」とする場合)。
推定値は *estimate* か、*expanded* に ``low`` / ``high`` があればその中点。どちらも無ければ ValueError。
*unit* は単位の文字列(空でもよい)、*name* は量の記号。計算はしない(``gum_expanded`` の数をそのまま使う)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[msa_anova_table](../msa/msa_anova_table.md) · [msa_gauge_rr](../msa/msa_gauge_rr.md) · [msa_bias_linearity](../msa/msa_bias_linearity.md) · [msa_attribute_agreement](../msa/msa_attribute_agreement.md) · [gum_standard_uncertainty](gum_standard_uncertainty.md) · [gum_propagate](gum_propagate.md) · [gum_expanded](gum_expanded.md) · [gum_monte_carlo](gum_monte_carlo.md)

## 同カテゴリ(`uncertainty`)

[gum_standard_uncertainty](gum_standard_uncertainty.md) · [gum_propagate](gum_propagate.md) · [gum_expanded](gum_expanded.md) · [gum_monte_carlo](gum_monte_carlo.md) · [gum_validate](gum_validate.md)

---
*Provenance: spc.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
