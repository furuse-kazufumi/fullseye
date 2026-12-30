# 演算子名の移行 / Operator-name upgrades

Run `fullseye upgrade PATH` to scan Python, Jupyter notebooks and Fullseye JSON
graphs, recipes or pipelines. The command reads files and prints the file, line,
old name, suggested name and confidence. A directory is scanned recursively.

`fullseye upgrade PATH` は Python、Jupyter Notebook、Fullseye の JSON グラフ、レシピ、
パイプラインを読み取り、ファイル名、行番号、旧名、候補名、確度を表示します。
ディレクトリ内は再帰的に調べます。

The label `sure` is reserved for an approved equivalent spelling supplied as an
exact literal to a stable Python `fullseye.apply` binding. The label `look yourself`
covers proposals, normalized spellings, overrides, missing-value handling,
notebooks and saved JSON. A dash marks a missing suggested name.

`sure` は、再束縛されていない Python の `fullseye.apply` に、承認済みの同等な
演算子名を正確なリテラルで渡す場合に限ります。候補、正規化した名前、上書き、
欠損値処理、Notebook、保存 JSON は `look yourself` と表示します。候補名が
ない場合はダッシュを表示します。

## Merged names / 統合した名前

The arrows point from permanent aliases to the preferred names. Use
`fullseye has otsu --history` to see the decisions, reasons and evidence for
one name. The dates and version numbers are recorded in the
[operator-name history](../fullseye/data/OP_NAME_UPGRADE_HISTORY.json).

矢印は恒久的な互換別名から推奨名を指します。`fullseye has otsu --history` で
指定した名前の判断、理由、根拠を確認できます。版と日付は
[演算子名の履歴](../fullseye/data/OP_NAME_UPGRADE_HISTORY.json)に記録しています。

<!-- op-names-merge:start -->

```mermaid
flowchart LR
    %% 1.4.4
    add_noise_distribution --> add_gaussian_noise
    add_noise_white --> add_gaussian_noise
    affine_trans_image_size --> affine_trans_image
    affine_trans_polygon_xld --> affine_trans_contour_xld
    auto_threshold --> otsu
    bin_threshold --> otsu
    binary_threshold --> otsu
    bit_not --> invert_image
    closing_golay --> closing_circle
    connect_and_holes --> count_obj
    dots_image --> laplace_of_gauss
    dual_rank --> rank_image
    erosion_golay --> erosion_circle
    fast_threshold --> band_threshold
    fft_generic --> fft_log_magnitude
    fft_image --> fft_log_magnitude
    fill_holes --> fill_up
    gen_region_polygon_xld --> gen_region_contour_xld
    get_region_contour --> boundary
    get_region_convex --> convex_fill_mask
    guided_filter --> bilateral_filter
    h_threshold --> band_threshold
    lines_facet --> lines_gauss
    mean_sp --> percentile_midpoint
    morph_skeleton --> skeleton
    nonmax_suppression_amp --> local_max
    opening_golay --> opening_circle
    phase_deg --> fft_phase_display
    phase_rad --> fft_phase_display
    polar_trans_image_ext --> polar_trans_image
    pouring --> watersheds
    power_byte --> fft_log_magnitude
    power_ln --> fft_log_magnitude
    power_real --> fft_real_magnitude
    projective_trans_image_size --> projective_trans_image
    rank_rect --> rank_image
    reg_dilate --> dilation_seq
    reg_erode --> erosion_seq
    region_boundary --> boundary
    regiongrowing_mean --> regiongrowing
    remove_noise_region --> opening_circle
    rft_generic --> fft_real_magnitude
    rgb3_to_gray --> rgb1_to_gray
    shape_trans --> convex_fill_mask
    sk_convex --> convex_fill_mask
    sk_find_contours --> threshold_sub_pix
    sk_hysteresis --> hysteresis_threshold
    sk_meijering --> meijering
    sk_skeleton --> skeleton
    sk_thin --> thinning
    thinning_golay --> thinning
    thinning_seq --> thinning
    trimmed_mean --> percentile_midpoint
    watersheds_threshold --> watersheds
```

<!-- op-names-merge:end -->

## Maintainers / 保守担当者

`fullseye/data/OP_NAME_UPGRADES.json` is the source of truth. A row gives `old`,
`keep`, `same_answer`, `arguments`, `since`, and `status`. Use `proposed` until
the name and result parity are confirmed. `approved` activates compatibility,
discovery and migration help. Chains must end at a current operator and may
only pass through approved rows. Equivalent names are permanent aliases and
share an implementation. Search, lists and help use the kept name. Saved
identifiers and legacy diagnostics still work under the original spelling.
Set `source` when a newly exposed spelling uses an existing registry slot.
Use `rewrite: false` to require manual review of a candidate.

A `future` row announces an operator whose behavior will follow its name in
2.0.0. It has its own discovery entry and uses its current implementation in the
1.4 series. The first call in each process emits a notice. When no verified
preserving name is available, use `keep: null` and leave the call for manual
review. Every shipped notice has an entry in [the 2.0.0 ledger](changes_2_0.json).

`arguments` accepts `identity` or `swap_ab`. The latter exchanges the normalized
pipeline knobs `a` and `b`. For a direct facade call it requires the signature
`(input, a=0.5, b=0.5)` on both sides so omitted arguments retain their meaning.
Approve a row only after checking the old and new calls with signed or otherwise
distinguishable values, including defaults. Check the stored bits, dtype, shape,
exception type and diagnostic text on the supported routes with and without
OpenCV. In the text comparison, substitute placeholders for the operator's own
name and its suggestion list.
Regenerate with `tools/regen_all.py` and run the name-upgrade gate.

正本は `fullseye/data/OP_NAME_UPGRADES.json` です。各行には旧名、残す名、結果の
同一性、引数変換、適用開始版、状態を記載します。採否の確定までは `proposed`、
利用者向けの互換入口と案内を有効にするには `approved` を使います。連鎖には承認
済みの行だけを使います。同じ結果の互換別名は実装を共有し、恒久的に使えます。
検索・一覧・ヘルプは残す名前を表示します。保存 ID と既存の診断は元の綴りで維持します。
新しい推奨名が既存の登録枠を使う場合は、実装元の行に `source` を設定します。
`rewrite: false` は手動確認を指定します。`future` は名前どおりの処理に変わる 2.0.0 の予告です。
1.4 系では現在の処理を維持し、プロセス内の初回呼び出しで予告します。現在の結果を
保つ別名が確認できない場合は `keep: null` とし、手動で確認します。
`swap_ab` はつまみを交換します。承認には、対応する実行経路について OpenCV の
有無の両方で、値のビット列・データ型・形状・例外型・診断文の一致を確認します。
診断文の比較では演算子自身の名前と候補一覧を置き換えます。

Append each decision to the history with its version, date, event, pair, reason
and evidence. Use `merged`, `kept apart`, `split again` or `renamed`. Preserve
the published entries in order. A later decision gets its own row. Operators
still kept apart are deferred to 2.0.0 for review.

判断ごとに版、日付、事象、名前の組、理由、根拠を履歴へ追記します。事象は
`merged`、`kept apart`、`split again`、`renamed` のいずれかです。公開済みの
記録は順序ごと保存し、後の判断は別の行に追記します。保留中の組は 2.0.0 で再検討します。
