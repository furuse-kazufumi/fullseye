# 速度条件ガイド

**日本語** · [English](SPEED_GUIDE.en.md)

このページは、`fullseye/data/SPEED_RULES.json` の実測台帳を人間向けに読むための案内です。速度の数値は 2026-12-08 の実測資料から生成され、台帳の `source_report` と `source_commit` で追跡できます。未計測の条件は推測しません。

## まず選ぶ条件

native の自動切替は、出力の parity が通り、native / Python の中央値比が `0.9` 未満の shape bucket にだけ許可されます。`ratio < 0.9` だけでは不十分です。台帳の `python_buckets` は、native が parity を満たしていても Python を使う条件です。

| 経路 | 自動または明示 | 実測した利用条件 | 台帳での parity / 比率 |
|---|---|---|---|
| `median` | 自動 | 128x128、256x256、512x512、1024x1024、2048x2048、64x4096、4096x64。64x64 は Python | exact、中央値 0.099x、最悪 1.297x |
| `bilateral` | 自動 | 256x256 以上と 64x4096 / 4096x64。64x64、128x128 は Python | exact、中央値 0.079x、最悪 2.563x |
| `features_sift` | 自動 | 8 bucket 全て。synthetic 2-D scene、float64 detector gate | signed tolerance、中央値 0.254x、最悪 0.695x |
| `features_orb` | 自動 | 128x128 以上と長辺形状。64x64 は Python | signed tolerance、中央値 0.508x、最悪 3.883x |
| `bothat` / `gray_tophat` | 自動 | 1024x1024 / 2048x2048 のみ。その他は Python | exact、各中央値 1.652x / 1.675x。bucket ごとの判定を優先 |
| RLE `area_center` / `smallest_rectangle1` / `r2_runlength_features` | 明示候補 | bool 2-D、256x256 / 1024x1024、fill 1% / 20% / 70%。公開 API の既定経路ではない | exact、RLE candidate の中央値は各 0.220x / 0.258x / 0.073x |

「1024²なら常に速い」という意味ではありません。台帳の `ratios.by_bucket` と `usable_when` を、形状・dtype・入力の作り方が実測条件と一致するときだけ使ってください。fill、channel 数、別スレッド設定、4,096x4,096 square はこの gate では未計測です。

## native の導入

`fullseye[native]` は optional backend です。インストールされていない場合は Python 経路になり、台帳の速度比を適用してはいけません。インストール後も、デフォルトは native gate が `native` とした bucket に限られます。`features_match` は出力の signed parity が壊れるため、速度比が 0.623x などでも Python のままです。

## 明示候補と不採用

完全な一覧は台帳の 32 行にあります。分類は `default_auto` 10 行、`explicit` 14 行、`not_adopted` 8 行です。

明示候補には、`gaussian -> otsu` (256² / 1024² は 0.903x / 0.889x)、`otsu -> fill_up` (0.847x / 0.803x)、`otsu -> count_obj` (0.766x / 0.718x) が含まれます。これらは exact でしたが、公開 default route には採用していません。RLE の `union2`、`intersection`、`difference` は候補 gate の比率だけを見ると速く見えますが、SPD9 の fair check では dense 入力から RLE 化して戻す全経路を含めると 3.8〜6.8x 遅く、default にはしません。

不採用には、`scale_clip -> gamma -> invert` (1024² は 0.938x)、`gaussian -> sobel_amp` (exact でなく 65,192 / 1,045,499 要素差)、OpenCV の `median` / `bilateral` (SPD4 は 76 ケース中 exact 0)、coarse-to-fine の `ncc_locate` / `shape_locate` (silent wrong 12.33% / 16.67%) が含まれます。速いという一つの数字だけで経路を採用しません。

## 比率の落とし穴

- baseline には entry overhead を含めます。呼び出しの入口を片側から落とすと、実運用の比率になりません。
- return time を省略しません。GPU の single-call と resident の比較にも同じ注意が必要です。
- 複合経路は encode / decode や dense 化を含めます。SPD9 の fair check は、RLE の内部 kernel だけを測った比率を採用判断に使わないことを示しました。
- import の速さは処理 kernel の速さではありません。SPD8 は lazy optional-backend import の process startup を 1,498,212 µs から 774,299 µs、比率 0.517x にしました。

検索と MCP の `fullseye_find_ops` / `fullseye_op_cards` は、候補の説明と一緒にこの台帳の `speed_conditions` を返します。速度条件を返せない op は、速度を測ったと主張しません。
