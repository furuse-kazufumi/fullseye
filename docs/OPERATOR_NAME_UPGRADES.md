# 演算子名の移行 / Operator-name upgrades

Run `fullseye upgrade PATH` to preview changes in Python, Jupyter notebooks and
Fullseye JSON graphs, recipes or pipelines. A directory is scanned recursively.
`fullseye upgrade PATH --write` applies the displayed edits and saves each original
as a sibling `.bak`. An existing backup blocks the write for that file.

`fullseye upgrade PATH` は Python、Jupyter Notebook、Fullseye の JSON グラフ、レシピ、
パイプラインを調べて差分を表示します。ディレクトリ内は再帰的に調べます。
`--write` を指定すると変更を書き込み、元のファイルを同じ場所に `.bak` として
残します。同名のバックアップがある場合は、そのファイルの書き込みを中止します。

The preview reports other occurrences with file and line numbers. In Python, the
only automatic edits are literal operator names passed directly to a stable
`fullseye.apply(image, name)` binding. The file is compiled before and after a
write. Notebook edits require a single code cell and successful compilation.
Saved JSON requires a Fullseye format marker and validation before and after the
edit. Unmarked JSON receives review findings only.

Python で自動編集するのは、再束縛されていない `fullseye.apply(image, name)`
に直接渡す名前リテラルです。書き込みの前後でコンパイルします。
Notebook はコードセルが一つでコンパイルできる場合、保存 JSON は Fullseye の
形式マーカーがあり編集の前後で検証できる場合に編集します。それ以外の出現箇所は
ファイル名と行番号を表示します。

## Maintainers / 保守担当者

`fullseye/data/OP_NAME_UPGRADES.json` is the source of truth. A row gives `old`,
`keep`, `same_answer`, `arguments`, `since`, and `status`. Use `proposed` until
the name and result parity are confirmed. `approved` activates compatibility,
discovery and migration help. Chains must end at a current operator and may
only pass through approved rows. Equivalent names are permanent, silent aliases.
Existing registered names keep their execution paths and saved identifiers.
Set `source` on the row providing the implementation when the preferred name
is new. Use `rewrite: false` when equivalence depends on the input or execution
route, since the source rewriter cannot check those conditions.

A `future` row announces an operator whose behavior will follow its name in
2.0.0. It has its own discovery entry and uses its current implementation in the
1.4 series. The first call in each process emits a notice. When no verified
preserving name is available, use `keep: null` and leave the call for manual
review. Every shipped notice has an entry in [the 2.0.0 ledger](changes_2_0.json).

`arguments` accepts `identity` or `swap_ab`. The latter exchanges the normalized
pipeline knobs `a` and `b`. For a direct facade call it requires the signature
`(input, a=0.5, b=0.5)` on both sides so omitted arguments retain their meaning.
Approve a row only after checking the old and new calls with signed or otherwise
distinguishable values, including defaults. Regenerate with `tools/regen_all.py`
and run the name-upgrade gate.

正本は `fullseye/data/OP_NAME_UPGRADES.json` です。各行には旧名、残す名、結果の
同一性、引数変換、適用開始版、状態を記載します。採否の確定までは `proposed`、
利用者向けの互換入口と案内を有効にするには `approved` を使います。連鎖には承認
済みの行だけを使います。同じ結果の互換別名は恒久的に使え、警告は出ません。
登録済みの名前での実行経路と保存 ID は維持します。新しい推奨名を追加する場合は、
実装元の行に `source` を設定します。入力や実行経路に依存する行では
`rewrite: false` を使います。`future` は名前どおりの処理に変わる 2.0.0 の予告です。
1.4 系では現在の処理を維持し、プロセス内の初回呼び出しで予告します。現在の結果を
保つ別名が確認できない場合は `keep: null` とし、手動で確認します。
`swap_ab` はつまみを交換します。

## Open pairs / 保留中の組

The original names remain available. The 36-profile review found the following differences.
旧名は引き続き使用できます。入力プロファイルの比較で次の差が見つかりました。

| Old name | Candidate | Reason |
| --- | --- | --- |
| `adaptive_gauss_thresh` | `local_threshold` | Signed and stored integer inputs change values; longdouble acceptance differs. |
| `affine_warp` | `affine_trans_image` | Longdouble acceptance differs. |
| `bothat` | `gray_bothat` | RGB fallback and longdouble acceptance differ. |
| `dog` | `diff_of_gauss` | Longdouble acceptance differs. |
| `equalize` | `equ_histo_image` | Signed and stored integer inputs change values. |
| `gen_gabor` | `gabor` | Signed and stored integer inputs change values; longdouble acceptance differs. |
| `grad_dir` | `sobel_dir` | Longdouble acceptance differs. |
| `gray_dilation` | `gray_dilation_rect` | RGB fallback changes values. |
| `gray_erosion` | `gray_erosion_rect` | RGB acceptance and fallback differ. |
| `invert` | `invert_image` | PrecisionUnion inputs change return values or representation. |
| `max_filter` | `gray_dilation_rect` | Longdouble acceptance differs. |
| `min_filter` | `gray_erosion_rect` | Longdouble acceptance differs. |
| `morph_grad` | `gray_range_rect` | Longdouble acceptance differs. |
| `percentile` | `rank_image` | Longdouble acceptance differs. |
| `prewitt_mag` | `prewitt_amp` | Longdouble acceptance differs. |
| `r2_smallest_rectangle1` | `smallest_rectangle1` | RGB acceptance and fallback differ. |
| `rotate_img` | `rotate_image` | Longdouble acceptance differs. |
| `scale_clip` | `scale_image` | Signed and PrecisionUnion inputs change values. |
| `sk_canny` | `edges_image` | Signed input changes edge values; longdouble acceptance differs. |
| `sk_entropy` | `entropy_image` | Signed and stored integer inputs change values. |
| `sk_euler` | `euler_number` | RGB acceptance and fallback differ. |
| `sobel_mag` | `sobel_amp` | Longdouble acceptance differs. |
| `tophat` | `gray_tophat` | RGB and longdouble acceptance differ. |
| `xsk_meijering` | `meijering` | Signed and stored integer inputs change values. |
| `xsp_gauss_grad_mag` | `derivate_gauss` | RGB, signed and stored integer values differ; longdouble acceptance differs. |
