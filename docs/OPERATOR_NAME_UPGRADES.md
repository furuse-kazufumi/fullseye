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

## Maintainers / 保守担当者

`fullseye/data/OP_NAME_UPGRADES.json` is the source of truth. A row gives `old`,
`keep`, `same_answer`, `arguments`, `since`, and `status`. Use `proposed` until
the name and result parity are confirmed. `approved` activates compatibility,
discovery and migration help. Chains must end at a current operator and may
only pass through approved rows. Equivalent names are permanent, silent aliases.
Existing registered names keep their execution paths and saved identifiers.
Set `source` when a newly exposed spelling uses an existing implementation.
This leaves the existing spelling and its registry entry available.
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
distinguishable values, including defaults. The answers, refusals and notices
must agree on the supported execution routes with and without OpenCV.
Regenerate with `tools/regen_all.py` and run the name-upgrade gate.

正本は `fullseye/data/OP_NAME_UPGRADES.json` です。各行には旧名、残す名、結果の
同一性、引数変換、適用開始版、状態を記載します。採否の確定までは `proposed`、
利用者向けの互換入口と案内を有効にするには `approved` を使います。連鎖には承認
済みの行だけを使います。同じ結果の互換別名は恒久的に使え、警告は出ません。
登録済みの名前での実行経路と保存 ID は維持します。新しい推奨名を追加する場合は、
実装元の行に `source` を設定します。既存の名前と登録項目も維持します。
`rewrite: false` は手動確認を指定します。`future` は名前どおりの処理に変わる 2.0.0 の予告です。
1.4 系では現在の処理を維持し、プロセス内の初回呼び出しで予告します。現在の結果を
保つ別名が確認できない場合は `keep: null` とし、手動で確認します。
`swap_ab` はつまみを交換します。承認には、対応する実行経路について OpenCV の
有無の両方で、結果・拒否・通知が一致することを確認します。

## Open pairs / 保留中の組

The compatibility review found differences for every reviewed pair, including
differences in the spelling used in diagnostic text. The release approves no
pairwise merges. See the proposed rows in the [name table](../fullseye/data/OP_NAME_UPGRADES.json).
The earlier input-profile review also found the differences below.

互換性の調査では、診断文中の名前表記の違いも含め、調査したすべての組で違いが
見つかりました。このリリースで統合を承認した組はありません。候補は移行表に記録
しています。前回の入力プロファイルの比較でも次の差が見つかりました。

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
