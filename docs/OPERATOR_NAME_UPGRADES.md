# 演算子名の移行 / Operator-name upgrades

Run `fullseye upgrade PATH` to preview changes in Python, Jupyter notebooks and
Fullseye JSON recipes or pipelines. A directory is scanned recursively.
`fullseye upgrade PATH --write` applies the displayed edits and saves each original
as a sibling `.bak`. An existing backup blocks the write for that file.

`fullseye upgrade PATH` は Python、Jupyter Notebook、Fullseye の JSON レシピや
パイプラインを調べて差分を表示します。ディレクトリ内は再帰的に調べます。
`--write` を指定すると変更を書き込み、元のファイルを同じ場所に `.bak` として
残します。同名のバックアップがある場合は、そのファイルの書き込みを中止します。

The preview gives file and line for calls that need review, including result
changes, dynamic lookups and ambiguous imports. The rewriter follows direct
module-level imports and checks notebook cells individually. The operator name
in `fullseye.apply(image, name)` is the second positional argument or `name=`.
It can also read literal stages passed to `fullseye.run_pipeline` and the
`stages` and `nodes` fields of saved Fullseye programs.

結果の変わる呼び出し、動的な名前解決、曖昧な import はファイル名と行番号を
表示して確認を求めます。モジュール直下の import を追跡し、Notebook はセル単位で
確認します。`apply` の演算子名は第 2 位置引数または `name=` です。
`run_pipeline` のリテラルの段や保存データの `stages` / `nodes` も確認します。

## Maintainers / 保守担当者

`fullseye/data/OP_NAME_UPGRADES.json` is the source of truth. A row gives `old`,
`keep`, `same_answer`, `arguments`, `since`, and `status`. Use `proposed` until
the name and result parity are confirmed. `approved` activates compatibility,
discovery and migration help. Chains must end at a current operator and may
only pass through approved rows. A result-changing row retains the old
implementation and requires manual review.

`arguments` accepts `identity` or `swap_ab`. The latter exchanges the normalized
pipeline knobs `a` and `b`. For a direct facade call it requires the signature
`(input, a=0.5, b=0.5)` on both sides so omitted arguments retain their meaning.
Approve a row only after checking the old and new calls with signed or otherwise
distinguishable values, including defaults. Regenerate with `tools/regen_all.py`
and run the name-upgrade gate.

正本は `fullseye/data/OP_NAME_UPGRADES.json` です。各行には旧名、残す名、結果の
同一性、引数変換、適用開始版、状態を記載します。採否の確定までは `proposed`、
利用者向けの互換入口と案内を有効にするには `approved` を使います。連鎖には承認
済みの行だけを使い、現役の演算子名で終えてください。結果が変わる場合は旧実装を
維持し、移行は手動で確認してください。`swap_ab` はつまみを交換します。
