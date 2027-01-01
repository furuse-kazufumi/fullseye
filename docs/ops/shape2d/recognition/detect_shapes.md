---
op: detect_shapes
dim: shape2d
category: recognition
in: image2d
out: shapetable
gpu: なし
examples: [shape_recognition_redraw]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.4  # fullseye lib version this note was generated for
---

# detect_shapes — SHAPE2D `recognition` op

- **データ種**: `image2d` → `shapetable`
- **呼び出し**: `import fullseye as fs; fs.ledger.detect_shapes(img, units_per_pixel=None, unit='mm', tol_px=0.5, min_size_px=10.0, min_contrast=0.1, sigma=None, max_shapes=200)` (実装を直接呼ぶなら `import shapefeat; shapefeat.detect_shapes(img, units_per_pixel=None, unit='mm', tol_px=0.5, min_size_px=10.0, min_contrast=0.1, sigma=None, max_shapes=200)`、台帳から引くなら `opsshape2d.get("detect_shapes")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像から円・楕円・長方形・長穴・多角形・直線・円弧を見つけ、寸法と関係の表(shapetable)を返す。

Find circles, ellipses, rectangles, slots, polygons, lines and arcs in one image and return a JSON-ready table
with their sizes and relations. 引数なしで動く: ``detect_shapes(img)``。返る表はそのまま
``annotate_shapes(img, table)``(画像の上の寸法)と ``shapes_drawing(table)``(図面)に渡せる。

Parameters
----------
img : (H, W) か (H, W, 3)。値の範囲は問わない(明暗の差は画像の幅に対する割合で見る)。
units_per_pixel, unit : 1 画素の実寸とその単位。**None(既定)なら寸法は画素のまま**で ``unit`` は ``"px"`` になる。
    縮尺を画像から推測することはしない。
tol_px : 形からのずれの許容差 [px]。これに収まる、いちばん単純な形を採る。関係の許容差にも使う。
min_size_px : これより小さい閉じた形と、この 2 倍より短い直線・円弧は表に入れない。
min_contrast : 端の明暗の差の下限(画像の明暗の幅(軽くならした画像の 0.5–99.5 %)に対する割合)。
sigma : 端を探すガウス微分の σ [px] (0.5–10)。None なら 1.2 で、雑音の標準偏差が明暗の幅の 1/4 を超える時だけ、
    それに比例して 3 まで広げる。使った値は ``sigma_px``。
max_shapes : 表に入れる数の上限(大きい順)。入れなかった数は ``dropped`` に書く。

Returns
-------
dict(そのまま ``json.dumps`` できる): ``kind`` = ``"shapetable"``、``image_shape``、``coordinates``(座標と角度の
約束を文で)、``unit``、``units_per_pixel``、``background``(下地の明るさ)、``edge_noise_px``(端の点の位置の雑音の
見積もり)、``shapes``、``relations``(:func:`shapes_relations`)、``edges_explained``(見つけた端のうち表のどれかの
線に乗った割合。端の幅が画像の短辺の 1/8(と 8 px)を超えて形にしなかった閉じた鎖、つまりぼけすぎた物の輪郭も
分母に入る)、``missed``(どの線にも乗らなかった端のまとまりの位置。そういう輪郭も入る)、``dropped``。
**この表だけで同じ図が描ける**(:func:`shapedraw.shapes_image`、:func:`shapedraw.shapes_drawing`)。
``shapes`` の 1 行:
  ``id``(C1, R1, S1, …)・``type``・位置と形(**画素**、画素中心 = 整数、角度は画面で時計回り):
  circle ``cx cy r`` / ellipse ``cx cy ra rb angle_deg`` / rectangle・rounded_rectangle・slot
  ``cx cy l1 l2 angle_deg``(半分の長さ、l1 ≥ l2)+ ``corner_r`` / polygon ``vertices`` / profile ``segments``
  / line ``p0 p1 angle_deg`` / arc ``cx cy r p0 p1 start_deg end_deg sweep_deg``。
  ``closed`` と ``segments``: 描く順に並んだ線分(``p0 p1``)・円弧(``p0 p1 cx cy r start_deg end_deg
  clockwise``)・折れ線(``p0 p1 points``)。前の終点が次の始点で、閉じた形は最後の終点が最初の始点に戻る。
  ``size``(**unit の単位**: diameter、length、width、center_distance、corner_radius、radius、across_flats、
  extent_x …)と ``size_sd``(雑音だけから出した標準偏差。系統誤差は含まない。出せない時は None)
  ``rms_px``・``max_dev_px``(この行だけで描き直した線から、実際の端の点までの最大のずれ)・``coverage``(輪郭のうち実際に見えて形に乗った割合 0–1)・``fill`` と ``around``(中と周りの明るさ。差が明暗の差)・
  ``inside``("dark" = 中が暗い / "bright" / 直線と円弧は None)・``within``(すぐ外側の形の id か None)
  ``certainty``("high" / "low")と ``reasons``(low の理由): ``gap_bridged``(切れ目をつないだ)、
  ``part_of_outline_off_the_shape``(輪郭の 3 % 超が形から外れる)、``could_be_<型>``(別の形とも区別が
  つかない)、``part_kept_as_polyline``(直線にも円弧にも乗らない所を折れ線で残した)、``outline_incomplete``、``touches_image_border``、
  ``short_arc_radius_uncertain``(40° 未満の円弧)、``detail_lost``(描き直した線から外れる細かい形がある)、
  ``thin_line_ends_blurred``(細い線の両端はぼけで少しずつ外へ出る)、``narrow_length_blurred``(幅の狭い長穴・棒の
  長さはぼけで少し長く出る。4〜5 px の棒で 0.7 px)、``thin_line_or_thin_ring``(両側の端の間隔が 3.5 px 未満で、
  線で描いた形か本物の細い輪かを見分けられない。線の中心の 1 つの形にした)。
  線で描いた形と線は ``line_drawing`` = True で、位置と寸法は**線の中心**、``stroke`` は線の明るさ、``line_edges_px``
  は線の両側の端の間隔(細い線では、ぼけで実際の線の幅より広い。1 px の線で約 3 px)。

限界 / Limits:
  - 端は明暗の段として測る。線の両側の端の間隔が 3.5 px 未満か、端のぼけの 3.15 倍未満(ぼけが線の幅より大きく、
    間隔が線の幅でなくぼけで決まる)の時は、両側の端の平均で線の中心の 1 つの形にし、certainty を low にする
    (``thin_line_or_thin_ring``。1〜2 px の線の 200 × 120 の長方形で 0.001 px、直径 59 の円で 0.06 px。ぼけ 1.5 の
    1 px の線も 1 つの形)。間隔がぼけの 3.15〜3.4 倍の時は両側の端を返すが、ぼけた細い線かもしれないので low に
    する。それより広い細い輪・穴の中のピン・溝の中のキーと、線で描いた太い線は、両側が別々の形になる(同心の関係が
    付く)。細い線で描いた直線は ``line`` になる(ぼけていても。長さが自分の端の点の 2 倍を超える楕円などにはしない)。
    ぼけはその 2 本の端そのもののぼけで見る(画像の中ほかの形のぼけではない)。円・楕円・箱(正方形は 90 度回った
    当てはめも)のほか、多角形(三角形・六角形・L 形など、辺の数が同じで、どの辺も平行に同じ間隔)の 2 本の端も
    1 つの形にする。角の短い辺(線の太さで欠けた角)は、隣の辺の交わる角として見る。円弧の混じる輪郭(D の形など)
    と、辺が 1 対 1 に対応しない多角形(先の鋭い星)も、内側の端がどこでも外側から同じ距離なら、外側の端を半分の
    間隔だけ内へ移した線の中心の 1 つの形にする。内側の端が線の太さの内に収まるが同じ距離でない時は、両側を返して
    low にする。棒などが細い線かどうかも、その形自身の端のぼけで見る。
  - 切れ目は、同じ直線・同じ円の続きで、隙間が両側の長さの和の半分以下の時だけつなぐ。雑音とぼけで切れた鎖は、
    順につなぐと輪になり(切れ目の合計が周の 1/4 以下)、円・楕円・箱に乗る時だけ 1 つの形にする(``gap_bridged``)。
    閉じた形の線に沿う開いた線の切れ端は ``along_outline_of_<id>`` で low にする。角が欠けた長方形は
    直線 4 本のまま返す。重なった形・影でつながった形は ``profile`` になる。
  - レンズのひずみと傾いた視点は直さない(先に補正する)。傾きがあれば円は楕円になる。
  - 角の丸みがぼけの幅(σ と画像のぼけ)の 3 倍より小さいと、丸みは測れず rectangle になる。
  - 雑音・ぼけ・傾きで外れ始める所(合成画像の 10 個の形、実測 2026-12-24)。雑音の標準偏差 ÷ 明暗の差:
0.3 まで全部、0.4 で 97 %、0.5–0.75 で約 9 割。中心のずれの最大は 0.1 で 0.14 px、0.3 で 0.40 px、0.75 で
1.1 px。画像のぼけ σ: 2 px まで全部、3–4 px で 96–98 %、5 px で 70 %(寸法のずれは σ 2 で 0.08 px、4 で 1.1 px)。
視点の傾き: 1° は全部同じ型、3–5° で角丸の外形が ``profile`` になり、10° で 7 個、20° で 3 個だけが元の型。
  - 時間は端の点の数で決まる。部品の画像は 640×260 で 0.3 秒、300 万画素に穴 96 個で 1.3 秒。ものの多い写真は遅く、
    636×472 の実写で約 6 秒(2026-12-24、4 コアの計算機)。

Raises: ValueError(2-D でない、16 画素未満、NaN・無限大、引数が範囲の外)。明暗の幅が値の大きさの 1e-9 以下か 1e-15 以下の画像は、丸め屑とみなして一様(形は無い)とする。

来歴: Canny (1986) の非極大の抑制 / Devernay (1995) のサブピクセルの端とつなぎ方 / 区間の当てはめの費用を最小に
する分割は Bellman の動的計画法 / Halir & Flusser (1998) の楕円の初期値 / Immerkær (1996) の雑音の見積もり。

## 詳しい使い方ガイド

- [shape_description_2d ファミリ ガイド](../guides/shape_description_2d.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_recognition_redraw](../../../../examples/shape_recognition_redraw.py) — `py -3.11 examples/shape_recognition_redraw.py`

## 型が繋がる次の op(`shapetable` を入力に取れる)

[shapes_relations](shapes_relations.md) · [shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

## 同カテゴリ(`recognition`)

[shapes_relations](shapes_relations.md) · [shapes_image](shapes_image.md) · [shapes_text](shapes_text.md) · [annotate_shapes_layout](annotate_shapes_layout.md) · [annotate_shapes](annotate_shapes.md) · [shapes_drawing](shapes_drawing.md)

---
*Provenance: shapefeat.py — SHAPE2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
