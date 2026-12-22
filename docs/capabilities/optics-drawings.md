---
id: optics-drawings
title: 光学系の図面(レンズ断面図・撮像系の設置図・単レンズの製作図を SVG / DXF で)
title_en: Optical drawings (lens layouts, vision-setup drawings and ISO 10110 element drawings as SVG / DXF)
category: 描く
ops: [lens_section_drawing, vision_setup_drawing, lens_element_drawing, drawing_svg, drawing_dxf, drawing_raster, svg_entities, dxf_entities]
examples: [poc_optics_drawings]
version: 0.6.2
inputs: [table]
pipeline: [lens_section_drawing, drawing_svg, svg_entities]
alternatives: [drawing_dxf, dxf_entities, vision_setup_drawing, lens_element_drawing, drawing_raster, paraxial_trace, tolerance_analysis]
limits: 鏡・傾き・偏心のある処方と `raytrace3d.noncoaxial_system` の系は `lens_section_drawing` が `noncoaxial_drawing`(投影した断面図)へ回す。製作図は単レンズ・接合レンズ群(組図)・非球面(円錐 `k` + 偶数次 `asph`。ISO 10110-12 の sag の表)まで。`a2`・`odd` の項のある面の製作図は ValueError(描けるようにするのは後のパッチ版)。縁の厚さが負になる(作れない)処方は ValueError —— 断面図は有効径で、製作図は外径で、投影図(`noncoaxial_drawing`)は有効径の縁(方位 72 本の最小)で 0 以下を断る。円錐が有効径まで届かない面は製作図で ValueError。製作図の ISO 10110 の表記は公開の解説で確かめた範囲。
calibration: 図は計算値そのものを実寸の mm で描くので、尺度の校正は要らない。SVG は紙の大きさ = 図 × 縮尺(100 % 表示・印刷で縮尺どおり)、DXF はモデル空間の 1 単位 = 1 mm。
---

# 光学系の図面(レンズ断面図・撮像系の設置図・単レンズの製作図を SVG / DXF で)

## できること

`raytrace` の処方(`lens_system` の table)と `optscene.vision_layout` の撮像系から、打ち合わせと製作に使う図を出します。`lens_section_drawing` はレンズの子午断面図で、面は処方の円錐 + 非球面の sag、コバと平らな座、絞り、像面、視野ごとに色を分けた実光線(絞りを狙って追跡するので、入射瞳が無限遠のテレセンでも描けます)、EFL・BFL・全長・像高の寸法線、処方表を描きます。`vision_setup_drawing` は側面図と上面図で、カメラ・視野の錐・作動距離・被写界深度の帯と、照明 5 種(リング・ドーム・バー・同軸・バックライト)の位置を寸法つきで描きます(仰角の寸法はリングとバー)。`lens_element_drawing` は単レンズの製作図で、ISO 10110 の 3 分割の表(左の面・材料・右の面)に R・有効径・3/ 4/ 5/、n_d・ν_d と 0/ 1/ 2/ を書き、公差は `tolerance_analysis` の公差の辞書から写して EFL の Monte-Carlo の幅を注記に残します。

`drawing_svg` は stdlib だけで SVG を書き、紙の大きさが図 × 縮尺なので 100 % 表示・印刷で縮尺どおりです。`drawing_dxf` は DXF R12(AC1009)の ASCII を書き、層・線種(一点鎖線・破線)つきで CAD に持ち込めます。`svg_entities` / `dxf_entities` は書いた図から座標と文字を読み戻し、`drawing_raster` は matplotlib(基本の依存)で画像にします。

PoC `poc_optics_drawings` は、図を書いたファイルから読み戻した面の座標・光線の折れ点・寸法の数字を、球面の sag の閉形式・`raytrace.chief_ray`・`paraxial_trace`・教科書の Cooke triplet の公表 EFL と突き合わせ、壊した図で門が赤になることも確かめます。

## What it does

Eight ops in `optdraw` (category `drawing` of `opsoptics`) that draw what the optics ops compute: a meridional lens layout from a `raytrace` prescription (conic + aspheric sags, edges, stop, image plane, real rays aimed at the stop and coloured by field, EFL / BFL / track / image-height dimensions, a prescription table), a side + top view of a machine-vision setup from `vision_layout` (field-of-view cone, working distance, depth-of-field band, five light families with their positions, and elevation angles for the ring and bar lights), and an ISO 10110-style element drawing whose tolerances come from the `tolerance_analysis` dictionary (single lenses, cemented groups as one assembly drawing, and conic or even aspheres with an ISO 10110-12 sag table — a surface with an `a2` or `odd` term is refused; prescriptions with mirrors, tilts or decentres, and `raytrace3d` systems, are handed to `noncoaxial_drawing`, whose projected sections refuse an edge thickness of zero or less at the clear aperture). Writers for SVG and DXF R12 use only the standard library; readers bring coordinates and text back so the gates score the written file, not the picture.

## 向くところ / 向かないところ

**向く**: 光学系の打ち合わせ資料、検査装置の設置図(作動距離・視野・照明の角度)のたたき台、レンズの製作の見積りに出す単レンズの図、CAD(DXF)への持ち込み、計算結果と図の数字を一致させたままの資料づくり。

**向かない**: 縁の厚さが負になる(作れない)処方は描きません(ValueError。断面図は有効径で、製作図は外径で、投影図は有効径の縁で 0 以下を断る)。鏡・傾き・偏心のある処方は 2-D の子午断面に載らないので、`lens_section_drawing` が `noncoaxial_drawing`(系の配置を面へ投影した断面図)へ回します(`raytrace3d.noncoaxial_system` の系は、傾き・偏心が 0 でも投影図になります)。接合レンズ群は `lens_element_drawing` が 1 枚の組図に、非球面(円錐 `k` + 偶数次 `asph`)は製作図に ISO 10110-12 の sag の表を付けます。`a2`・`odd` の項のある面の製作図は断ります(ValueError、描けるようにするのは後のパッチ版)。製作図の表記は公開の解説で確かめた範囲で、規格の全項目(6/ のレーザー損傷、コーティング)は欄だけです。設置図の鏡筒とカメラ本体の大きさは `lens_spec` に無いので仮の寸法、作動距離は薄肉の模型どおり物体から主点までです。

## 推奨パイプライン

`lens_section_drawing` → `drawing_svg` → `svg_entities`

`raytrace.lens_system` の処方から `lens_section_drawing` で断面図の dict を組み → `drawing_svg` で打ち合わせ用の SVG の文字列 → `svg_entities` でその SVG を読み戻し、面の座標と寸法の数字を計算値に突き合わせる(図を配る前の検査)。CAD に持ち込む DXF は同じ dict からの枝: `drawing_dxf(d)` → `dxf_entities`。書き手(`drawing_svg` / `drawing_dxf` / `drawing_raster`)はどれも図の dict を受け、読み手は書き手の書いた文字列を受ける。`drawing_dxf(drawing_svg(d))` のように書き手を重ねると ValueError(書き手の出力は次の書き手の入力にならない)。

Build the drawing dict, write it with `drawing_svg`, read the file back with `svg_entities`. DXF is a branch from the same dict: `drawing_dxf(d)` → `dxf_entities`. Writers take the dict, readers take the text a writer wrote; `drawing_dxf(drawing_svg(d))` raises `ValueError`.

## 代替

装置の設置図は `vision_setup_drawing`(`optscene.vision_layout` から)、単レンズの製作図は `lens_element_drawing`(公差は `tolerance_analysis` の辞書)。画像が要るなら `drawing_raster`(matplotlib)。数だけでよいなら `paraxial_trace` と `tolerance_analysis`。

## 限界

- 鏡・傾き・偏心のある処方は子午断面の 2-D 図に正しく載らないので、`noncoaxial_drawing` の投影図になる(投影面から大きく外れる配置は `view` で面を選ぶ)。
- 製作図は単レンズ(球面・平面・非球面)と接合レンズ群の組図。非球面の sag の表は有効半径までの等間隔 11 行。`element` は接合の群を 1 つと数える(群の一覧は `lens_section_drawing(system)["meta"]["groups"]` だが、系全体の断面図が描けない処方では得られない。`element` の範囲は、範囲外の番号を渡した時の ValueError の文に `[0, n]` で出る。途中の群が作れない処方でも、その先の群は描ける)。
- ★製作図の非球面は円錐 `k` と偶数次 `asph` だけ。`a2`・冪級数 `odd` の項のある面は ValueError(1.3.0 までは、こうした面を処方と食い違う形で描いていた。例えば、球面や平面として描いて sag の表を空にしたり、外形と sag の表には項を含めても印字した式と係数からは落としたりした。描けるようにするのは後のパッチ版)。平面ベースの非球面の CX / CC は、有効径の縁の sag の向きで書く(1.3.1 までは R = ∞ の符号で決めていて、凹の面に CX と書くことがあった)。円錐が有効径まで届かない面(k > −1 で (1+k)(h/R)^2 ≥ 1)と、R の公差で動かした面が有効径に届かない場合(と `radius_pct` ≥ 100)も ValueError(単レンズと接合群の組図の両方。1.3.1 までは接合群の組図がこの範囲を確かめなかった)。EFL の Monte-Carlo は円錐と偶数次の項を保ったまま R・厚さ・屈折率・傾きを振り、失敗した試行(処方が組めない・光線が像面に届かない)の数を注記に書く(全部失敗なら `ALL FAILED`)。
- ★投影図(`noncoaxial_drawing`。鏡・傾き・偏心のどれか 1 つでもある処方、`raytrace3d.noncoaxial_system` の系は傾き・偏心が 0 でも)の縁の厚さは、ガラスの群の隣り合う面の有効径の縁の点の差を素子の軸へ射影した長さで、方位 72 本の最小。0 以下は ValueError(1.3.1 までは確かめず、作れない処方でも外形が交差したまま描いた)。傾き・偏心の無い系では断面図の有効径での縁の厚さと同じ数になる。傾いた面では方位ごとの縁の点の組での近似(くさびの薄い側を見る検査)。断面図(同軸の道)も 0 以下を断る(1.3.1 まではちょうど 0 を通した)。重ねる系(`overlays`)は光線だけなので検査しない。
- DXF の文字は ASCII と ⌀ ° ± だけ(それ以外の文字は ValueError、∞ は INF と書く)。

## 実寸校正

図は実寸の mm で描くので校正は要らない。SVG は `width` / `height` が紙の mm(図 × 縮尺)、DXF はモデル空間の 1 単位が 1 mm。

## 最初の 1 本

```python
import optdraw as OD
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0, field=5.0)
d = OD.lens_section_drawing(system)                  # 子午断面図(図の dict)
open("singlet.svg", "w", encoding="utf-8").write(OD.drawing_svg(d))
open("singlet.dxf", "w", encoding="ascii", newline="").write(OD.drawing_dxf(d))
print(round(d["values"]["efl"], 2))                  # 100.0
```
