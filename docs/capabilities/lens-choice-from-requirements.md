---
id: lens-choice-from-requirements
title: 要求からレンズを決める(設計が要るか、市販で足りるか)
title_en: From requirements to a lens (is a design needed, or will an ordinary lens do?)
category: 測る
ops: [lens_design_start]
examples: [lens_design_start]
version: 1.3.3
inputs: [table]
pipeline: [lens_design_start, optical_budget, illumination_design]
alternatives: [thin_lens, depth_of_field, optical_budget, lens_spec, covers_sensor, telecentric_lens]
limits: 薄肉レンズの近似で、収差・歪曲・特定の製品の性能は扱わない。設計形式の選択と初期処方は作らない。
calibration: 長さは引数名の単位(mm / µm / nm)。画素数と画素ピッチを渡すと物体側の分解能まで出る。
---

# 要求からレンズを決める(設計が要るか、市販で足りるか)

## できること

カメラ(センサの寸法、または画素数と画素ピッチ、または 2/3 型などの形式名)・視野・作動距離・見たい最小の細部を渡すと、倍率・焦点距離・画角・イメージサークル・F 値・回折の広がり・被写界深度を計算し、**普通のマシンビジョン用レンズで足りるのか、専用の種類(マクロ・テレセントリック・赤外・大型センサ)が要るのか、設計が要りそうか、どのレンズでも無理なのか**を、理由の数値つきで返します。分からないこと(その製品の MTF・歪曲・最短撮影距離)は `cannot_tell` に書きます。

## What it does

Give the camera, the field, the working distance and the smallest detail. `lens_design_start` returns the paraxial numbers (magnification, focal length, angles, image circle, f-number, diffraction spot, depth of field) and a verdict: an ordinary machine-vision lens is enough, a special class is needed, a design is likely, or no lens can do it. Each verdict has reasons with numbers, and `cannot_tell` lists what only a data sheet can answer.

## 向くところ / 向かないところ

**向く**: 光学を始める所が分からないとき、レンズを買う前の確認、AI との相談の最初の 1 回。

**向かない**: 処方の設計そのもの(処方があるなら `optimize_lens`・`lens_global_search`)、製品どうしの比較(データシートを見る)。

## 最初の 1 本

```python
import fullseye as fs

r = fs.ledger.lens_design_start(sensor_format="2/3", sensor_px=(2448, 2048), field_mm=100.0,
                                working_distance_mm=300.0, detail_mm=0.1)
print(r["verdict"], round(r["paraxial"]["focal_mm"], 1))     # stock_lens_other_distance 23.3
print(r["summary"])                                          # 25 mm のレンズを 321 mm に置く
for q in r["reasons"]:
    print(q["status"], q["text"])
```

走らせて見るなら `py -3.11 examples/lens_design_start.py`(5 つの相談と、2 枚玉の光線追跡による検算)。

## 推奨パイプライン

`lens_design_start` → `optical_budget` → `illumination_design`

`lens_design_start` で焦点距離と F 値を決め、返り値の `next_steps` にある引数で `optical_budget` を呼んで F 値を変えながら深度と分解能を見比べ、`illumination_design` で照明を選ぶ。

## 代替

1 つの数だけ要るなら `thin_lens`(倍率と像距離)、`depth_of_field`(被写界深度)、`optical_budget`(分解能と深度)。製品の諸元があるなら `lens_spec` と `covers_sensor`。寸法測定で倍率を距離によらず一定にしたいなら `telecentric_lens`。

## 限界

- 薄肉レンズ・瞳倍率 1・収差なし・歪曲なし。
- 作動距離はレンズの前端から測るのが普通だが、式は主点から数える。両者を同じとして計算し、主点が前端から 30 mm(または焦点距離)まで奥にある場合の幅を `focal_range_mm` に出す。
- 「普通のレンズ」の範囲(焦点距離 4〜100 mm、f/1.4〜f/16、C マウントは 1.1 型まで)はメーカーの公開の手引きの一般的な値で、特定の製品の在庫や性能を示さない。
- 深度と細部の両立は、無収差レンズのぼけた瞳の MTF(深度の両端、コントラスト 0.1 を下限)で判定する。

## 実寸校正

長さは引数名の単位のとおり(mm / µm / nm)。形式名(2/3 型など)は呼び名で実寸ではないので、データシートの寸法があればそれを渡す。
