# 「選ぶ」op の棚卸し(HALCON 25.05 の `select_…` 27 個)

公開の説明書の名前の索引(https://www.mvtec.com/doc/halcon/2505/en/index_by_name.html)にある `select_` で始まる演算子の全部を、うちの同じ役目の物と並べた。名前と働きだけを自分の言葉で書き、文章は写していない。性能の比較ではない。確かめた日は 2026-12-27、うちの側は 1.3.4 の実装を読んだ結果。

| 判定 | 件数 | 意味 |
|---|---:|---|
| 同じ | 3 | 同じ役目を今の Fullseye か Python の書き方で果たせる |
| 近似 | 11 | 同じ役目の物はあるが、できることが少ない |
| 無い | 8 | 役目を果たす物が無い(名前だけ同じ物を含む) |
| 対象外 | 5 | 専用のファイル形式の op |

「頁」の欄は、個別の頁まで読んだ物がリンク、索引の 1 行だけで判定した物が「索引」。

| HALCON | 働き | 判定 | うちの物 | 足りない所・扱い | 頁 |
|---|---|---|---|---|---|
| `select_shape` | 領域を形の特徴の範囲で選ぶ(約 60 項目、and / or) | 近似 | op `select_shape`・`remove_small`(面積の下限だけ)、`blob_select`(19 項目、1 項目ずつ)、`fslib.select_shape`(面積・行・列) | 複数の項目の and / or、穴・モーメント・内接円などの項目。領域の側の担当で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_shape.html) |
| `select_shape_std` | 最大の領域、または外接の四角に近い領域を選ぶ | 近似 | op `select_largest`・`select_shape_std`、`blob_select_largest`(上位 n 個) | 四角らしさ(軸に平行・傾き付き)での選択。領域の側の担当 | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_shape_std.html) |
| `select_shape_proto` | 見本の領域との関係で選ぶ(距離・重なり・はまるか) | 近似 | `misc_vision.select_shape_proto` | うちは面積とコンパクトさの近さだけ。距離・重なり・はまるかが無い。領域の側の担当 | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_shape_proto.html) |
| `select_region_spatial` | 領域どうしの左右上下の関係を番号の組で返す | 近似 | `regions_setops.select_region_spatial` | うちは基準が 1 つで、重心の行・列を比べるだけ。HALCON は中心を結ぶ線の角度が軸から 45 度以内かで決め、番号の組を返す。領域の側の担当 | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_region_spatial.html) |
| `select_region_point` | ある画素を含む領域を選ぶ | 近似 | op `r3_select_region_point` | 入力が二値画像と画面内の比で表した点で、領域の一覧を受けない。領域の側の担当 | 索引 |
| `select_gray` | 領域を濃淡の特徴で選ぶ(約 20 項目、and / or) | 近似 | `image_gray.select_gray` | 1 項目ずつ。and / or、当てはめた平面・エントロピーなどの項目。領域の側の担当 | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_gray.html) |
| `select_shape_xld` | 輪郭を形の特徴で選ぶ(約 40 項目、and / or) | 近似 | op `select_shape_xld` | うちは点数だけ。項目と条件が丸ごと無い。段 3 で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_shape_xld.html) |
| `select_contours_xld` | 輪郭を長さ・広がり・向き・直線からのずれ・閉じているかで選ぶ | 近似 | op `select_contours`・`select_contours_xld` | うちは点数だけ。5 つの基準がすべて無い。段 3 で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_contours_xld.html) |
| `select_xld_point` | ある点を含む輪郭を選ぶ | 近似 | op `hx_select_xld_point` | うちは外接の四角で決める。点の内外の判定が無い。領域の側の担当 | 索引 |
| `select_lines` | 線分を長さ・行・列・向きの範囲で選ぶ(and / or、旧式) | 無い | — | 段 3 で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_lines.html) |
| `select_lines_longest` | 最も長い線分を n 本選ぶ(旧式) | 無い | — | 段 3 で足す(条件 `top(length, n)`) | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_lines_longest.html) |
| `select_matching_lines` | ハフの直線(角度と距離)の候補から、領域に最もよく重なる線を順に選ぶ | 無い | — | `mosaic.select_matching_lines` は同じ名前だが別の仕事(2 組の線分から近い対を探す)。段 4 で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_matching_lines.html) |
| `select_characters` | 文字の行から文字らしい塊を選ぶ(点字印字・接触の分割・かけらの連結まで 4 段) | 近似 | `select_characters`(mvtext) | うちは高さと幅を中央値と比べて落とすだけ。大きさの指定、句読点・アクセント記号、かけらの連結、接触した字の分割、小さい汚れの上限が無い | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_characters.html) |
| `select_points_object_model_3d` | 点群の点を座標・法線・近傍の数などの範囲で選ぶ | 近似 | `objmodel3d.select_points_object_model_3d`、`select_points` | うちは座標の 1 軸だけ。複数の項目、法線、近傍の距離と数、点ごとの任意の値が無い。段 4 で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_points_object_model_3d.html) |
| `select_object_model_3d` | 3-D モデルの一覧から、点数・体積・外接の箱などでモデルを選ぶ | 無い | — | `objmodel3d.select_object_model_3d` は同じ名前だが、1 つの点群の点を選ぶ別の仕事。段 4 で足す | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_object_model_3d.html) |
| `select_grayvalues_from_channels` | 番号の画像に従って画素ごとにチャンネルを選ぶ | 同じ | `reconstruction.select_grayvalues_from_channels` | 範囲の外の番号は端に丸める | 索引 |
| `select_obj` | 物の組から番号で選ぶ | 同じ | Python の添字(`items[i]`)、fscript の `select_obj` | op にはしない | 索引 |
| `select_feature_set_knn` | 分類がよく当たる特徴の組を選ぶ(k 近傍) | 無い | — | 段 4 で足す(前進選択、振動つき) | [頁](https://www.mvtec.com/doc/halcon/2505/en/select_feature_set_knn.html) |
| `select_feature_set_gmm` | 同じ(混合ガウス) | 無い | — | 同上 | 索引 |
| `select_feature_set_svm` | 同じ(SVM) | 無い | — | 同上 | 索引 |
| `select_feature_set_mlp` | 同じ(多層パーセプトロン) | 無い | — | 同上 | 索引 |
| `select_feature_set_trainf_knn` | 文字の学習ファイルから特徴の組を選ぶ | 対象外 | — | HALCON 専用の学習ファイルを読む op。特徴の表を渡す `select_feature_set` の役目で足りる | 索引 |
| `select_feature_set_trainf_mlp` | 文字の学習ファイルから特徴の組を選ぶ | 対象外 | — | HALCON 専用の学習ファイルを読む op。特徴の表を渡す `select_feature_set` の役目で足りる | 索引 |
| `select_feature_set_trainf_svm` | 文字の学習ファイルから特徴の組を選ぶ | 対象外 | — | HALCON 専用の学習ファイルを読む op。特徴の表を渡す `select_feature_set` の役目で足りる | 索引 |
| `select_feature_set_trainf_mlp_protected` | 文字の学習ファイルから特徴の組を選ぶ | 対象外 | — | HALCON 専用の学習ファイルを読む op。特徴の表を渡す `select_feature_set` の役目で足りる | 索引 |
| `select_feature_set_trainf_svm_protected` | 文字の学習ファイルから特徴の組を選ぶ | 対象外 | — | HALCON 専用の学習ファイルを読む op。特徴の表を渡す `select_feature_set` の役目で足りる | 索引 |
| `select_sub_feature_class_train_data` | 学習データから一部の特徴だけを抜く | 同じ | NumPy の列の添字(`x[:, columns]`) | op にはしない | 索引 |

## 前の台帳との違い

`docs/halcon_gap_2026-11-02.json` は名前が一致する関数の有無だけを見ていて、`select_matching_lines` と `select_object_model_3d` を「対応あり」にしている。実装を読むと 2 つとも役目が違うので、この表では「無い」とした。

## うちにだけある「選ぶ」op

`lucky_select`(良いコマ)、`mesh_select_lod`(メッシュの細かさ)、`heap_spheres_select`(粒の山)、`vol_select_labels`(3-D のラベル)、`filter_by_volume`(3-D の塊の体積)、`spec_band_selection_fisher`(分光の帯)。`scale_select_std` は名前に select を含むが、選別ではなく画像のフィルタ。
