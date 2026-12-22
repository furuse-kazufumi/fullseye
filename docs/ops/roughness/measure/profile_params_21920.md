---
op: profile_params_21920
dim: roughness
category: measure
in: signal
out: table
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.1  # fullseye lib version this note was generated for
---

# profile_params_21920 — ROUGHNESS `measure` op

- **データ種**: `signal` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.profile_params_21920(p, dx, nic, nsc=5, nis=None)` (実装を直接呼ぶなら `import roughness; roughness.profile_params_21920(p, dx, nic, nsc=5, nis=None)`、台帳から引くなら `opsroughness.get("profile_params_21920")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

断面の粗さパラメータを ISO 21920-2 の数え方で(``table``)。長さはすべて mm。

ISO 21920(2021、ISO 4287・4288・1302 を置き換え)では、多くのパラメータを**評価長さ全体で 1 つ**求め、
Rp・Rv・Rz だけを長さ *nic*(L フィルタの入れ子の指数 Nic = 区間の長さ lsc)の区間ごとに求めて平均する。
ここは帯域処理済みの断面 *p*(標本間隔 *dx*)の先頭 ``nsc`` 区間 = 評価長さ ``le = nsc × nic`` を使い:

* 評価長さ全体: ``Ra``・``Rq``・``Rsk``・``Rku``・``Rt``(平均線は評価長さの平均)。
* 区間の平均: ``Rp``(区間で最も高い山)・``Rv``(区間で最も深い谷、正の大きさ)・``Rz``(区間の最大高さ)。
  ``Rz = Rp + Rv``。

返り値には ``settings``(``Nis``・``Nic``・``lsc``・``nsc``・``le``・``dx``・``standard`` = ``"ISO 21920-2"``)と、
*nic* と *nis* が ISO 21920-3 の設定クラスの組と一致すれば ``setting_class``、*dx* がそのクラスの最大の標本間隔を
超えていれば ``dx_exceeds_class_max`` = True を添える。*nis* は記録のためだけ(フィルタは掛けない)。
断面の帯域処理(S フィルタ・形の除去・L フィルタ)は ``surface_filter`` などで先に済ませておくこと。

既存の ``profile_params``(ISO 4287 の基準長さの数え方、Rp・Rv は評価長さ全体)とは Rp・Rv・Rz の値が違い得る。
そちらの値は変えない。

fail-closed: 1 次元でない・非有限、*dx*・*nic* が正の有限でない、*nsc* が 1 未満、断面が評価長さより短い、
区間が 4 点未満、断面が完全に平坦。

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

[surface_params](surface_params.md) · [profile_params](profile_params.md) · [roughness_setting_class](roughness_setting_class.md) · [surface_psd](surface_psd.md)

---
*Provenance: roughness.py — ROUGHNESS operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
