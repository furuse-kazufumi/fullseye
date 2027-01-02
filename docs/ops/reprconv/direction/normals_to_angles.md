---
op: normals_to_angles
dim: reprconv
category: direction
in: normals
out: pairs
gpu: なし
examples: [poc_bga_ball_type_roundtrip, poc_tacscalib_sphere_lut, representation_roundtrip, type_connectivity_tour]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# normals_to_angles — REPRCONV `direction` op

- **データ種**: `normals` → `pairs`
- **呼び出し**: `import fullseye as fs; fs.ledger.normals_to_angles(normals)` (実装を直接呼ぶなら `import reprconv; reprconv.normals_to_angles(normals)`、台帳から引くなら `opsreprconv.get("normals_to_angles")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

法線 ``(N,3)`` → 方位・仰角の対 ``(N,2)`` **[度]**。``normals`` の出口。

``az = atan2(c1, c0)`` を軸0-軸1 平面内の方位、``el = asin(c2/|v|)`` を
軸2 からの仰角とする。**x/y/z でなく「軸0/1/2」で定義する**のは、この repo に
(z,y,x) 順の点群と (x,y,z) 順の点群が両方いるため —— 名前で書くと、渡された
配列がどちらの流儀かに依存して意味が変わってしまう。

可逆: :func:`angles_to_normals` と往復して **方向は厳密に戻る**(実測
max|Δ| = 6.1e-16、``selftest`` が毎回測る)。**戻らないのは長さだけ** ——
法線は向きなので、非単位ベクトルを渡すと往復で単位ベクトルになる。

Args:
    normals: (N, 3) 実配列。零ベクトルは拒否(方位が定義できない)。
Returns:
    (N, 2) float64。列 0 = 方位 [-180, 180]、列 1 = 仰角 [-90, 90]。
    Signed zero in the second component can select either azimuth endpoint.
    第 2 成分のゼロの符号によって方位角の端点が決まる。
Raises:
    ValueError: 形状が (N,3) でない / 非有限 / 長さ 0 のベクトルを含む。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_bga_ball_type_roundtrip](../../../../examples/poc_bga_ball_type_roundtrip.py) — `py -3.11 examples/poc_bga_ball_type_roundtrip.py`
- [poc_tacscalib_sphere_lut](../../../../examples/poc_tacscalib_sphere_lut.py) — `py -3.11 examples/poc_tacscalib_sphere_lut.py`
- [representation_roundtrip](../../../../examples/representation_roundtrip.py) — `py -3.11 examples/representation_roundtrip.py`
- [type_connectivity_tour](../../../../examples/type_connectivity_tour.py) — `py -3.11 examples/type_connectivity_tour.py`

## 型が繋がる次の op(`pairs` を入力に取れる)

[angles_to_normals](angles_to_normals.md) · [shape_index_to_curvature](../curvature/shape_index_to_curvature.md) · [pairs_to_signal](../pairs/pairs_to_signal.md) · [pairs_to_image2d](../pairs/pairs_to_image2d.md) · [pairs_to_table](../pairs/pairs_to_table.md) · [polar_to_cscalar](../algebra/polar_to_cscalar.md) · [pairs_peak_x](../exit/pairs_peak_x.md)

## 同カテゴリ(`direction`)

[angles_to_normals](angles_to_normals.md) · [normals_to_egi](normals_to_egi.md)

---
*Provenance: reprconv.py — REPRCONV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
