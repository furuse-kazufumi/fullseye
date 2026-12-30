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
version: 1.4.1  # fullseye lib version this note was generated for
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
点推定は ``pod_from_ahat``、誤検出率は ``pod_false_call`` と一致する。
打ち切りのない正規回帰では、応答の第 10 百分位点の片側下限を閾値で反転する。
回帰平均の Student t 下限と誤差標準偏差のカイ二乗上限を Bonferroni で結合するので、
各固定閾値の a90 上限は有限標本でも指定の被覆率を満たす。傾きの下限が正でない場合は
``inf``（有限の上限なし）。打ち切りありや元の当てはめデータのない表では近似の Wald 上限。

For uncensored Gaussian regression the bound is pointwise at each fixed threshold.
It inverts a lower response-quantile bound using Student's t and a chi-square scale
bound with a Bonferroni split. With censoring or without the original design data,
the Wald bound is approximate. ``a90_bound_method`` identifies the method.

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
