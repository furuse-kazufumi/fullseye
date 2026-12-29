# CONV0 W0a 検証報告

作業枝は `conv0/w0a-shared-helpers`、基準は `cd0e875026`（1.2.11）。指定の Python 3.11 を `-P -B` で起動し、`FULLSEYE_NO_SHORTCUTS=1`、`OMP_NUM_THREADS=1`、対象の木を指す `PYTHONPATH` を使用した。GitHub Actions の起動は 0 回。

## 項目別の結果

| 項目 | 実装と試験 |
|---|---|
| 1. kind | D1 の正本名・恒久別名・廃止予定別名を登録。旧 `labels` は次元ごと、旧入力 `voxel` は二つの候補に解決する。1.x で段間 clip を外す綴りの集合は `ops._UNCLIPPED_SORTS` と一致した。将来の clip 方針は `clip_between_stages_2_0` に記録した。試験 `test_data_kind_names_and_legacy_clipping`。 |
| 2. 境界 | 各ライブラリの語彙と SciPy 補間用の `grid-wrap` / `grid-constant` を用意。つまみの 1,001 点と境目の直前・直後を `ops._border` と照合した。試験 `test_border_translation_and_legacy_knob`。 |
| 3. 角度・座標 | 画面の反時計回りの符号、偶数寸法の半画素中心、`axes` と `angle_ref` を検査した。1.x の `angle_1x` は同一の値を返した。テストの符号反転を伴う deg → rad → deg の最大絶対差は **2.8421709430404007 × 10⁻¹⁴ 度**。2.x 側の旧単位・旧符号は移行側の呼び出し元が指定する。試験 `test_geometry_signed_angles_and_roundtrip`。 |
| 4. 結果 | `MatchResult` の名前付き欄、空の NaN、明示変換を検査。旧タプルは同一オブジェクトを返した。試験 `test_named_results_and_legacy_tuple_identity`。 |
| 5. 引数 | 単位接尾辞、旧名の警告、両名の指定、未知キーワード、整数の 4/8 近傍を検査。試験 `test_parameter_contract`。 |
| 6. 例外 | `KindError` の継承と内部例外の原因を検査。`ValueError` と `numpy.linalg.LinAlgError` は元の型でも捕捉でき、`OSError` はオブジェクトを保って注記された。試験 `test_wrapped_error_preserves_catch_and_cause`、`test_exception_layout_conflict_uses_note`。 |
| 7. dtype | 整数・bool・実数、float64 の既定と明示の float32、`source_type` を検査。試験 `test_dtype_storage_and_source_type`。 |
| 8. 乱数 | `0`、`np.int64(7)`、`2**128 + 7` を受け、既存の NumPy 生成器と同じ値になった。無効な種の検査と警告用の理由を確認。試験 `test_legacy_seed_range_and_warning_predicate`。 |
| 9. つまみ | 空の既定表、JSON の読込、線形変換・丸め・範囲拒否を検査。試験 `test_knob_table_maps_and_checks_input`。 |
| 10. 宣言 | `@conv` は関数の同一性と署名を保ち、宣言を属性として保持する。ID の接頭辞を検査。試験 `test_declaration_preserves_identity_and_records_policy`。 |
| 11. 警告 | 変更予定と適用済みの台帳はともに 0 行。壊れた JSON、未知の鍵、重複を拒否し、同一 op の複数規則を一つの `FutureWarning` に載せる。試験 `test_warn_aggregates_rules_and_deduplicates`、`test_changes_fail_closed`。 |
| 12. 母集団 | 五つの出荷表を直接列挙。床割れ、呼べない登録、未知の免除 ID を検査。引数を作れなかった 72 行と `write_wav` の種レシピで失敗した 2 行は [conv_unbuildable.txt](tools/conv_unbuildable.txt) に掲載。試験 `test_gate_population_floor_and_exemptions`、`test_gate_compares_value_status_and_not_elapsed_time`。 |
| 13. pytest | `conv_change(op_id, rule)` を登録。適用済み台帳と一致した行だけ `strict=True` の xfail を付ける。試験 `test_pytest_marker_applies_only_recorded_rows`。 |
| 14. 担当 | AST で比較を 46 ファイル 168 か所列挙した。担当あり 72、道具の理由付き免除 75、`ops._candidates` の対象外 2、計画に担当がない 19。出力の `file`・`line`・`column` から個々の位置を特定できる。試験 `test_ownership_intersections_imports_and_site_assignments`。 |
| 15. CI | `conv-gate` に母集団・担当・pytest の実行を追加。既存の PR ラベル取得処理から regen 免除を伝える。`integ/2.0.0` 宛ての PR に `conv-integ` があるときだけ免除を出力する。試験 `test_workflow_wires_gate_and_limits_regen_exemption` でラベル取得部分を差し替えて統合先・master 宛て・別のラベル・API エラーを実行した。 |

ローカルの `tools.conv_gate` が数えた出荷表の内訳は registry 947、nary 17、ledger 2,895、algo 39、fslib 4、合計 **3,902**。facade の公開 callable はクラス込み **1,490**、非クラス **1,421**。

`examples/` は 508 ファイル、出荷演算の実装モジュール 334 個を対象に AST で調べると直接 import が 322 ファイルにあった。監査の行頭正規表現も作業木で再実行し、320 ファイルを再現した。差の 2 ファイルは `poc_mueller_dofp_observability.py:14` と `poc_slanted_edge_sfr_limits.py:17` で、同じ行の別の文の後に `import optics as fs` がある。

## 黙った変化の比較

`git archive cd0e875026` から別ディレクトリに基準を展開し、基準・作業木用にコピーしたハーネスをそれぞれの木に向けた。両側で `enum` を実行した。op ID と順序は 3,902 行で一致した。署名 32 行の関数表現に含まれるプロセス固有のメモリアドレスを除くと、各行の列挙情報も一致した。

基準を先に 2 回実行した。各回は通常変種と `threads4` を別々に最大 2 ワーカーで実行してから `merge full` と `summarize.py` を実行した。基準の指紋の揺れと timeout から免除表を確定し、同じ手順で作業木を実行した。ハーネスでは Studio / Qt の op が該当した場合に「この機械で access violation」を理由にスキップする。今回は該当行 0。

[conv_nondeterministic.txt](tools/conv_nondeterministic.txt) の免除は 7 行。

| op ID | 基準で観測した理由 |
|---|---|
| `ledger:opsdrive:carla_scene_load` | 読み込んだ一時 NPZ のパスが出力に含まれる。 |
| `ledger:opsdrive:carla_scene_save` | 返す NPZ のパスに入力組立器が毎回作る一時ディレクトリ名が入る。 |
| `ledger:opsfileio:archive_extract` | `repeat` の既存ファイル例外に一時パスが入る。 |
| `ledger:opsgenerative:sem_charging_series` | 基準の `int_dtype` で timeout。 |
| `ledger:opsgenerative:sem_image` | 基準の `int_dtype` で timeout。 |
| `ledger:opsimgmetrics:tid2013_evaluate` | 出力の `seconds` が実測時刻に依存する。 |
| `ledger:opsvideocube:video_write_gif` | 返す GIF のパスにワーカーの PID が入る。 |

免除の外は **3,895 行 × 8 変種、指紋差 0 行**。状態、成功時のダイジェスト、例外の型と文、スキップ理由、入力の変更有無を照合した。両側の状態別の数も一致した。

| 変種 | ok | exception | skipped |
|---|---:|---:|---:|
| base | 3,484 | 337 | 74 |
| repeat | 3,484 | 337 | 74 |
| nan | 1,246 | 1,385 | 1,264 |
| out_of_range | 913 | 132 | 2,850 |
| empty | 1,087 | 1,648 | 1,160 |
| color | 660 | 317 | 2,918 |
| int_dtype | 960 | 112 | 2,823 |
| threads4 | 3,484 | 337 | 74 |

照合の生データと集計は隣接の `fs_conv0_harness_base` と `fs_conv0_harness_head` に保存した。

## pytest と regen

最終差分の集中試験は **62 passed、2 failed**。`tests/conv/w0/test_conv_w0a.py` 22 件、`tests/test_packaging_subpackages.py` 2 件、`tests/test_regen_all.py` 23 件、`tests/test_ci_pip_floor_2026_10_24.py` 1 件、`tests/test_wheel_package_data_2026_11_13.py` 12 件はすべて通過。全体走行で失敗した CI 選択試験 4 件の再実行は 2 件通過、2 件失敗。ログは `fs_conv0_harness_head/final_layout_pytest.log` にある。適用済み台帳に試験用の一行を置いた別走行では、意図した失敗 1 件が xfail、意図した成功 1 件が `XPASS(strict)` になった。

`torch`・`kornia`・`mahotas` を import 不能にした探針では出荷表が 3,888 行だった。通常の指定環境では 3,902 行だったため、`conv-gate` に既存の regen job と同じ任意バックエンドの導入手順を追加した。

空の `_entry.json`、`_paths.json` と適用済み台帳の雛形は `tests/conv/w0/fixtures/` に置いた。実行時ローダーは将来の行を `fullseye/conventions/changes_2_0/` と `fullseye/conventions/applied_2_0/` から読む。空の雛形を試験の資料とすることで、`pyproject.toml` の変更を packages の一行に収めた。

最初の regen では、トップレベルに置いた新規試験のフィクスチャの拡張子がファイル形式索引に拾われた。試験を便の計画の `tests/conv/w0/` に移した後、隔離作業木で `regen_all.py --check` は終了コード 0。その後、`tests/conftest.py` の新規フックの配置を変えたため、設計ノート 6 ファイルに載る既存コメントの行番号が 820 から 845 にずれ、再検査が失敗した。新規フックをファイル末尾に移し、既存コードとコメントの位置を基準のままにした。**最終差分の隔離作業木で `regen_all.py --check` は終了コード 0**。ログは `fs_conv0_harness_head/regen_final_layout.log` にある。

既存試験の直列走行 `pytest -p no:randomly --continue-on-collection-errors -ra` は 35,086 項目を収集した。87% 表示までに記録された結果は 30,816 件で、30,353 passed、421 skipped、9 xfailed、18 failed、15 errors。続く `tests/test_studio_integrate_1_2_0_2026_11_15.py::test_enter_in_the_search_on_an_op_that_cannot_be_a_stage_says_why_and_raises_nothing` は Qt の `app.setStyle("Fusion")` で timeout し、その後 Windows の access violation で Python が終了した。JUnit は書き出されなかった。生ログは `fs_conv0_harness_head/full_pytest.log` にある。

未到達範囲の再開は「この機械で access violation」のため Qt の起動を止め、作業木の外側の設定を使った。再開の本体は **1,058 passed、427 skipped、1 deselected**。最初に外した Qt 関連ファイルの追加走行は **35 skipped、5 deselected**。外したファイルとケースは `recovery_excluded_qt_files.txt` と `qt_followup_excluded_cases.txt` に記録した。終盤 123 ファイルの別走行は **2,147 passed、19 skipped**。中盤 440 ファイルの別走行は **15,571 passed、63 skipped、8 xfailed、14 failed、12 errors**。範囲が重なるためこれらの走行は合算しない。Qt を起動する残りの試験は未検証。

### 基準では通過した試験

- 次の 2 件は基準で通過し、今回の差分では失敗する。既存の表明は `regen.if` と `test.if` が完全に一致することを求める。項目 15 は `regen` だけに統合 PR の免除を求める。該当する試験ファイルは依頼の既存ファイル変更許可表の外にある。
  - `tests/test_ci_select_tests_2026_11_10.py::test_the_gates_job_does_not_wait_for_the_shards_and_reads_its_list_from_the_tool`
  - `tests/test_ci_select_tests_2026_11_10.py::test_the_blocking_jobs_cannot_turn_green_without_running_their_gates`
- 同ファイルの `test_ci_yml_does_not_cancel_full_runs_and_never_starts_on_a_label` と `test_the_shards_still_run_everything_the_gates_job_runs` は基準で通過した。既存の API 取得と変更分類にラベル判定をまとめた後、作業木でも通過した。
- `test_ci_pip_floor_2026_10_24.py` は追加した CI job の準備段階を検出した。既存 job と同じ pip / certifi の更新を足し、作業木と基準で通過を確認した。
- 直列走行では移動前に収集した新規の `test_conv_w0a.py` で担当一覧の比較 1 件が失敗した。実行までの間に追加した `location` 欄を最終の試験で照合し、通過した。この試験は基準に存在しない。
- Itokawa の 3 件は直列走行でエラーになった。基準と作業木の単独走行はいずれも 3 件通過。全体走行が作業木を照合する間に今回の編集が重なり、詳しい例外は全体走行の中断で記録されなかった。
- `poc_ct_casting_sparse_views.py` は直列の PoC バッチで失敗した。中盤の別走行と基準での単独走行では通過した。
- `test_pocviewer_relief_2026_10_31.py::test_browser_gate_x0_has_zero_pixel_difference_and_x2_stays_within_half_radius` は中盤の別走行で Chrome の `DevToolsActivePort` を開く際に Windows の `PermissionError`。基準の再試験と作業木の直列走行では通過した。

### 基準でも失敗した試験

- MCP の起動失敗は基準でも再現。指定 venv の Fullseye 1.2.1 の登録と 1.2.11 の checkout が一致せず、サーバーは選んだ checkout を拒否する。隔離した editable install を使った 20 件の再試験は両側とも 4 passed、4 failed、12 errors。失敗した試験は独自の `PYTHONPATH` を持つ子プロセスで起動する。別の `test_mcp_help_exits_without_starting_the_stdio_server` も同じ理由で両側で失敗した。
- `test_physarum_search.py::test_sparse_is_faster_than_dense_at_scale` は作業木と基準の単独走行で同じ表明に失敗した。
- 中盤の PoC 4 件は基準で再現した。`poc_eye_to_brain.py` はキャッシュが無い場合の合成データで 8 ビット近似の表明に失敗し、`poc_structure_4d_deterioration.py`、`poc_symmetry_restoration.py`、`poc_virtual_sem_kv_cd_bse.py` は基準でも timeout だった。

## 基準からの差分

`git diff --name-only cd0e875026` の結果。

```text
.github/workflows/ci.yml
pyproject.toml
tests/conftest.py
```

`git diff cd0e875026 -- pyproject.toml` では `[tool.setuptools]` の `packages` に `fullseye.conventions` を追加した 1 行だけが差分に出た。`git ls-files --others --exclude-standard` は、新規の規約モジュール・台帳、門と担当表、試験および本報告を列挙した。

`git diff --check` は差分の空白エラー 0 件。

## Unknown

- 基準入力を組めなかった 74 行は挙動が未観測。例外になった行には代表入力が op の契約と合わない例が含まれる。
- 便の割当先がまだ計画にない 19 比較は `algo_difftest.py`、`catalog.py`、`fullseye/mcp/diagnose.py`、`fullseye/opsearch.py`、`fullseye/recipesearch.py`、`parity.py` にある。位置は `fs_conv0_harness_head/final_owners.json` に記録した。
- Qt の障害で直列走行を完走できず、既存の CI 選択試験 2 件と項目 15 の条件も両立していない。全項目の実装と演算子の指紋比較は実施済みで、全体の試験門は未通過。
