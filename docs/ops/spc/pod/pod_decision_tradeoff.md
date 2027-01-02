---
op: pod_decision_tradeoff
dim: spc
category: pod
in: table × signal
out: table
gpu: なし
examples: [poc_pod_lighting]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# pod_decision_tradeoff — SPC `pod` op

- **データ種**: `table × signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.pod_decision_tradeoff(fit, noise, a_dec_grid=None, n_grid=25, level=0.95)` (実装を直接呼ぶなら `import pod; pod.pod_decision_tradeoff(fit, noise, a_dec_grid=None, n_grid=25, level=0.95)`、台帳から引くなら `opsspc.get("pod_decision_tradeoff")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

判定閾値 ``a_dec`` を振ったときの (a50, a90, a90/95, 誤検出確率) の取引表(``table``)。

MIL-HDBK-1823A G.3.6.2.4.1(図 G-28)の数表版。閾値を上げれば誤検出は減り、
同じ回帰から出る a90/95 は大きくなる —— 「どこに閾値を置くか」は統計ではなく
運用の判断で、この表はその判断の材料を並べるだけ(最適点は選ばない)。

*fit* は ``pod_ahat_fit`` の表、*noise* は無欠陥部位の応答(元の â の単位、
座標は *fit* の ``log_response`` に従う)。*a_dec_grid* を省略すると、雑音の
中央値から「雑音の平均 + 6 標準偏差」までを ``n_grid`` 点(対数座標なら等比)。
各行は ``pod_from_ahat`` と ``pod_false_call`` を同じ閾値で呼んだものと一致する。

★``a90_95`` は ``pod_from_ahat`` と同じ Wald の上限で、点が少ないと名目の 95 % に届かない。真の a90 が
既知の合成(正規の誤差、各 400 回)で、上限が真の a90 以上だった割合は 12 点で 82.5 %、128 点で 90.8 %。
With few parts ``a90_95`` covers the true a90 less often than its nominal 95%: 82.5% of 400
simulated fits with 12 parts, 90.8% with 128. ``pod_from_ahat`` also gives ``a90_95_lr``.

返り: 列 ``a_dec`` ``a50`` ``a90`` ``a90_95`` ``pfp_normal`` ``pfp_empirical``
``pfp50`` ``pfp95`` ``a_dec_below_floor``(すべて長さ ``n_grid`` か ``len(a_dec_grid)``)。
``a_dec_below_floor`` が True の行は、閾値が ``fit`` の ``censor_low`` より下で POD が外挿
(``pod_from_ahat`` の同名の旗と同じ)。

空の入力(``fit`` が空の dict)は ValueError。
拒否(``ValueError``): ``pod_ahat_fit`` の表でない・``β1`` が 0 と区別できない、雑音が空・定数・
非有限、閾値が非有限(対数座標で 0 以下)。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_pod_lighting](../../../../examples/poc_pod_lighting.py) — `py -3.11 examples/poc_pod_lighting.py`

## 型が繋がる次の op(`table` を入力に取れる)

[mt_space](../mt/mt_space.md) · [mt_distance](../mt/mt_distance.md) · [mt_items](../mt/mt_items.md) · [mt_limit](../mt/mt_limit.md) · [mt_ranges](../mt/mt_ranges.md) · [mt_optimize](../mt/mt_optimize.md) · [object_learn](../learn/object_learn.md) · [object_judge](../learn/object_judge.md)

## 同カテゴリ(`pod`)

[proportion_interval](proportion_interval.md) · [trials_for_all_success](trials_for_all_success.md) · [pod_ahat_fit](pod_ahat_fit.md) · [pod_from_ahat](pod_from_ahat.md) · [pod_hitmiss_fit](pod_hitmiss_fit.md) · [pod_false_call](pod_false_call.md)

---
*Provenance: pod.py — SPC operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
