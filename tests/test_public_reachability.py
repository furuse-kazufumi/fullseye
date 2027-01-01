# -*- coding: utf-8 -*-
"""配布しているのに**公開経路のどこからも呼べない**モジュールを数える門。

2026-09-06 に見つかった穴がこの門の理由です。`fourierdesc`(楕円フーリエ
記述子 7 本)・`imagemorph`(TPS/区分アフィンのワープ 6 本)・`measuring1d`
(1-D 測定のサブピクセルエッジ 6 本)・`scale`(大画像のタイル処理 6 本)は、

* wheel に同梱されていて(`pyproject.toml` の ``py-modules``)、
* 専用テストがあって **7/7・6/6・6/6・6/6 が実際に呼ばれていて**、
* それでも ``fullseye.<名前>`` にも ``fullseye.ledger.<名前>`` にも
  ``fullseye.op.<名前>`` にも一つも出ていませんでした。

つまり「実装した・テストも書いた」で終わっていて、**利用者から見ると存在
しない**。ギャラリー生成器と tests だけが呼んでいたので、どの検査も緑のまま
気づけませんでした。これは
``docs/ops`` の drift 検査でも op→example のカバレッジでも捕まりません ——
それらは**すでに登録された op** を数える門で、登録されなかったものは
最初から母集団に入らないからです。

## この門が言うこと

1. 下の台帳に**載っていない**モジュールが不可視になったら落ちる(新規の
   取りこぼしを止める)。
2. 台帳に載っているのに**実は届くようになっていた**ら落ちる(直したら
   台帳から消す、を強制する。台帳が古い言い訳の置き場にならないように)。
3. 台帳に載っているモジュールの**不可視な関数が増えた**ら落ちる。既に
   隠れている場所へ新しい関数を足すのが、いちばん起きやすい事故なので。

## 台帳の読み方

数字は「そのモジュールで公開経路から呼べない関数の本数」です。0 にする
必要はありません —— **内部専用だと宣言したもの**(GUI・生成器・ベンチ・
backend の実装側)はそのまま置いておきます。**利用者に出すべきなのに
出ていないもの**は `_PENDING_EXPOSURE` に分けてあり、こちらは減らして
いく側です。隠さず並べて、埋まった順に外します。
"""
from __future__ import annotations

import importlib
import io
import os
import re
import types
import warnings

import pytest

from conftest import requires_full_registry

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


#: **内部専用**。利用者に出すつもりが無いモジュール。GUI(`studio`)、
#: コード生成器・スクレイパ・ベンチ、`backends_*` の実装側(op 名と関数名が
#: 違うので名前照合では届かないが、op 経由では毎回走っている)、例の登録簿。
#: 数字は不可視な関数の本数で、増減しても意図的なら書き換えてよい。
_INTERNAL = {
    # 1.4.3: the choices of grey, border and connectivity; the public entrances are apply and read_image. / 公開の入口は apply と read_image。
    "operator_options": 9,
    # 2026-12-27 領域の特徴量の表(公開の入口は object_table / object_select / object_items / object_suggest)の内側の 2 層:
    # objruns = 領域を行ごとの区間で持つ、objitems = 項目の辞書(object_items がそのまま返す)。
    "objruns": 2, "objitems": 2,
    "accel_bridge": 9, "accel_vol": 3,
    # 2026-12-07 1.2.6: geometry_validation (5), accel_reflect (2), and
    # jacobian_stats (1), plus accel.prepare_host_input and
    # gpu_route.cpu_fallback_reason, are implementation-only helpers.
    "accel_reflect": 2, "geometry_validation": 5, "jacobian_stats": 1,
    # 1.3.5: 中身が同じだった内部の補助 88 個を 35 個にまとめた 2 本(引数の検査・配列の補助)。op ではない。
    # 1.3.6: refuse_masked and no_masked, the check for masked values that the point and camera functions share.
    # 1.3.9: distant_origin, the local origin that the calibration, pose and ICP functions share.
    # 1.4.1: byte_table (a table over all byte values) and foreground_box (the box around a mask), shared by the operators of ops and imgmetrics.
    # 1.4.4: 30 -> 44 and tilestat 13 -> 18. 33 private helpers that existed in several files were merged into one copy each; the shared copies have
    # no underscore because other modules import them. They check arguments and scale arrays, and are not operators.
    "argcheck": 44, "arrayform": 20,
    # 1.4.1: the built-in reader of STEP files and its splines. Users reach it through read_mesh and the operator cad_read_step.
    # 1.4.1: STEP を読む内側の 2 層。利用者は read_mesh・cad_read_step から使う。
    "stepmesh": 7, "_stepmesh_spline": 5,
    # 1.3.5: tilestat は op が画像全体の数(最大・平均・ヒストグラム)を run_tiled に聞くための内部層。
    "tilestat": 18,
    # 2026-11-25: arrayguard は op 入力の検査だけを担う内部層 3 本。
    "arrayguard": 3,
    # 2026-11-12 safe_xml(fix/safe-xml-parse-2026-11-12): XML を DOCTYPE・実体の増幅なしで読む内部の層 4 本。
    # 利用者は各形式の読み込み(CommonRoad・OSM・OME-TIFF・SVG・3MF …)から使う。公開するかは担当の判断。
    # 2026-11-03 device="auto" の判断(損益分岐の表・空き VRAM・段ごとの経路)。利用者の入口は
    # fullseye.explain_device / resolve_device で、この部品は api の内側からだけ呼ぶ。
    "device_policy": 6,
    # 2026-11-25: numpy_compat.trapezoid は NumPy 1/2 の積分関数名の違いを吸収する
    # 配布済みの内部互換部品。公開 API ではなく、実測でも 1 本の不可視関数として残る。
    # numpy_compat.trapezoid is a shipped internal compatibility shim for the
    # NumPy 1/2 integration-name change; it is not a public API and remains one hidden function.
    "numpy_compat": 1,
    # 2026-12-15 1.3.0: optional Rust routing infrastructure. Applications use
    # the stable feature/filter facade; these functions validate and query the
    # measured route ledger or dispatch an already-selected native candidate.
    # optional Rust 経路の内部基盤。利用者の入口は facade であり、ここは実測台帳の
    # 検証・照会と選択済み native candidate の dispatch だけを担う。
    "native_gate": 6,
    # 2026-12-27: native_kernels runs single functions in Rust from inside the Python functions;
    # the applications call those functions, not this module.
    "native_kernels": 16,   # 2026-12-28: asked_for, histogram
    # 2026-12-09 1.2.10: lazy_optional の 5 本は optional dependency を遅延 import
    # する起動用の内部部品であり、利用者向け API ではない。
    # The five lazy_optional callables are startup infrastructure for optional imports,
    # not user-facing operators.
    "lazy_optional": 6,
    # 2026-12-04(1.2.2): gpu_tier_rules は wheel の `fullseye index` が checkout の tools 無しで GPU tier を
    # 付けるための依存なしの写し(正本は tools/gpu_tier_rules.py)。json_safety.reject_duplicate_keys は MCP の
    # import_json が埋め込み JSON の重複キーを断るための object_pairs_hook。どちらも内部の部品で、利用者の入口ではない。
    "gpu_tier_rules": 5, "json_safety": 3,  # 2026-12-06 1.2.4: サロゲートの逃がしと検査の内部補助 2 本(sf1)
    "algo_codegen": 4, "algo_difftest": 8, "backends": 5, "backends_auto": 2,
    "backends_color": 3, "backends_cv2b": 1, "backends_dl": 3, "backends_extra": 1,
    "backends_halcon_ext": 1, "backends_kornia": 1, "backends_macro": 1,
    "backends_pil": 1, "backends_r3": 1, "backends_scipy": 1, "backends_ski2": 1,
    "backends_typed": 1, "baseline": 5, "bench": 1, "catalog": 2, "codegen": 2,
    "difftest": 1, "dispositions": 3, "evolve": 2,
    "examples2d": 11, "examples3d": 11, "fast": 31,
    "fscript": 29, "fsruntime": 8,
    "gi_render": 2, "graph": 3, "graph_seed": 2, "halcon_coverage": 10,
    "halcon_scrape": 9, "honest_summary": 1, "imgevolve": 15, "lib_coverage": 3,
    # 2026-11-12 safe_xml(1.1.1): XML を DOCTYPE・実体の増幅なしで読む内部の層 4 本(UnsafeXMLError /
    # safe_xml_parse / safe_xml_parse_zip_member / safe_xml_iterparse)。利用者は各形式の読み込み(CommonRoad・OSM・
    # OME-TIFF・SVG・3MF・CityGML …)から使う。公開の op にするかは 1.2.0 の定義ファイルの層で決める。
    "safe_xml": 6,
    # 2026-11-22 Studio adversarial review: 利用者が選んだ JSON と QSettings の内部安全層。
    # 公開 op ではなく、Studio / defs_io / ParamBundle の既存入口から使う(不可視関数は各 3 本、実測)。
    "json_strict": 3, "studio_settings": 3,
    "param_specs": 11, "parity": 2, "problems": 2, "recipes": 4, "references": 2,
    "report": 1, "robust": 3, "samples": 2, "shapematch_gpu": 3,
    # GPU 第 4 便: 一括経路。op でなく、raytrace / optics と同じ定義を (M, W, R) で計算する下回りの部品。
    "polar_gpu": 13,   # 2026-11-04 統合 GPU: 第 4 便の後半の commit で 12 → 13(実測)
    # studio 2026-10-03 +10: 結果プレビュー・台帳 op の実行窓・エディタへ繋ぐ部品(GUI の内側)
    # studio 2026-10-19 +4: 妥当性の判定 assess_validity と入力参照 input_reference / resolve_input_ref / file_sha256(GUI の内側の部品。テストが直接呼ぶ)
    # studio_search / studio_errors 2026-10-20: Studio の論理層(Qt 非依存)。UI への配線は次の片。
    #   search 6 本(current_sort_of / search_grouped / search_zero_results_help / canonical_sort / clear_caches / nearest_op_names)
    #   errors 3 本(explain_failure / format_failure / localize)。studio と同じ「GUI の内側の部品」で、テストが直接呼ぶ。
    # studio_theme 2026-11-12(feat/studio-console-theme): 配色・密度の表と QSS を組む関数 19 本(Qt 非依存)。
    #   Studio の見た目の内側の部品で op ではない。studio +1 は dock_layout_usable(保存した配置の検査)。
    # studio_theme 2026-11-13(第 2 段): +21 = コードの書体(候補の表から選ぶ・部品へ当てる・後から出来た窓を見張る・設定の一覧)、
    #   怪しい文字の検出と印(suspicious_chars / mark_code)、色の見分けの門(lab / delta_e / simulate_cvd / distinct_report)。
    # studio_theme +2 2026-11-13(要件 7): コードの色の表(code_colour_table)と下地の見分けの門(ground_report)。
    # studio_theme +1 2026-11-15: 左上の終わり方と絵の印の便(D99 D130): studio_panels.end_state・studio_theme.ui_families。Studio の窓の内側の部品で op ではない
    # studio_theme +1 2026-11-15: 見た目の便(D17 D120 D121 D122): studio_panels.theme_mdi・studio_theme.mark_prose。Studio の窓の内側の部品で op ではない
    # studio_theme +6 2026-11-23: 配置の項目を wrapper を残さずに読む口(is_python_layout / release_layout_item /
    #   layout_entries / layout_widgets / release_layout_item_wrappers と LayoutEntry)。native crash の直し。Studio の窓の内側の部品で op ではない
    # studio_theme +1 2026-11-23: is_code_pitch(コードの字の幅を実測で判定する。Linux の Noto Sans Mono CJK JP は
    #   Qt の申告では fixedPitch でない)。Studio の窓の内側の部品で op ではない
    "studio_theme": 51,
    # studio_panels 2026-11-13(第 2 段): パネルの帯・dock ⇔ 別ウィンドウ・配置の保存と復元・横長のパネルで
    #   道具とタブを左へ・題の帯へ状態と ≡ を登録する口・左上の進捗の表示 25 本。Studio の窓の内側の部品で op ではない(studio.py からは短い呼び出しだけ。試験が直接呼ぶ)。
    # studio_panels +3 2026-11-13(要件 5): パネルのボタンの QAction(button_action / sync_button_actions)と、
    #   ツールチップからメニューの項目名を切る short_name。
    # studio_panels +5 2026-11-13(要件 8): 処理中のアイコンのコマ送り(icon_frames)、動きを減らす設定
    #   (system_reduces_motion / reduce_motion / reduce_motion_action)、同期の仕事を左上に出す brand_wrap。
    # studio_panels +16 2026-11-15: A1〜A3・D104 の便(11 本: show_principal / normalise_overflow_mode / scroll_arrow / flow_plan / scroll_reach / flow_classes / declare_strip / adopt_image_strip / panel_ledger / set_overflow_mode / all_strips。その便で台帳を上げていなかった)と D01〜D03 の上の帯(5 本: tool_tip / mode_switch / compose_top_tips / glyph_action / fix_hand)。Studio の窓の内側の部品で op ではない
    # studio_panels +3 2026-11-15: 題の帯とメニューの便(D14 D59 D98 D100 D111): label_text / plain_text / drop_repeated_titles。Studio の窓の内側の部品で op ではない
    # studio_panels +1 2026-11-15: パネルの一覧の便(D20 D21 D60): panel_order。Studio の窓の内側の部品で op ではない
    # studio_panels +1 2026-11-15: 左上の終わり方と絵の印の便(D99 D130): studio_panels.end_state・studio_theme.ui_families。Studio の窓の内側の部品で op ではない
    # studio_panels +1 2026-11-15: 見た目の便(D17 D120 D121 D122): studio_panels.theme_mdi・studio_theme.mark_prose。Studio の窓の内側の部品で op ではない
    # studio_panels +3 2026-11-15: 作業モードの「*」の便(D128): mode_differs / mode_watch / mode_chosen。Studio の窓の内側の部品で op ではない
    "studio_panels": 59,  # 2026-12-06 1.2.4: Find panel の破棄の補助 1 本(su1)
    # studio / studio_search 2026-11-13(初回起動の点検の直し、fix/studio-firstrun-2026-11-13): studio +13(op_insertable /
    #   not_insertable_text / starter_ops / entry_sort_of / op_is_ledger / sample_menu_order / format_pixel_readout /
    #   knob_dead_measured / knob_use / knob_role_text / help_plain_markup / plain_summary / help_query_target)、
    #   studio_search +1(samples_for)。どれも GUI の内側の部品で、試験が直接呼ぶ。
    # studio 107 → 111 2026-11-30(Program 欄の行の右側のエラー文、f37e500dc6 / feb510d526): fit_inline_text(幅に収める)・
    #   inline_error_text / inline_error_line(右側に出す 1 行)・shift_error_lines(行の増減でエラーの行番号をずらす)。
    #   どれも ProgramEditor の内側の部品で、試験が直接呼ぶ。その 2 便は台帳を上げていなかった(門が赤のままだった)。
    # studio 111 → 115 2026-12-09 (1.2.10): report_snapshot / report_html /
    # report_png_bytes / report_mime_data are Studio's report-export internals;
    # Studio のレポート出力から使う GUI 内部部品であり、op ではない。
    "studio": 100, "studio_errors": 3, "studio_search": 9, "studio_roundtrip": 5, "studio_batch": 7, "studio_display": 8, "studio_layout": 6, "sweep": 1, "typed_catalog": 1, "verify_auto": 2,
    # Studio から移した 3-D のカメラと描画。 / Internal camera and rendering functions moved from Studio.
    "_studio_viewer3d": 15,
    # ★2026-09-14: この 13 本は 2026-09-05 から wheel に**入っていなかった**もので、
    #   py-modules へ足した結果ここに現れた。演算子としては `unified._3DGS_OPS` が
    #   `_lazy_call(モジュール名, 関数名)` で**文字列から**登録しているので、利用者には
    #   `fullseye.vision.gsplat.<名前>` 経由で届く(2026-10-02 訂正: `fullseye.op.<名前>` は存在しない。
    #   unified registry を公開経路として数えたら 17 モジュールが島でなくなり行を消した)。
    #   ここに残る 1〜6 本は各モジュールのデモ入口(`render_*_gif` など)で、op ではなく**絵を作る側**。だから内部専用に置く。
    #   —— 「配布から消えていた」を直すと「公開経路から見えない」が現れる、という
    #   二段構えだった([[feedback_registered_only_gates_miss_unregistered]])。
    "fullseye_3dgs": 3, "gaits": 2,
    # ★2026-10-02: py-modules の数え漏れ(68 → 408 本)と facade 経路の数え忘れを直して初めて見えた 9 本。
    #   内部の道具(CLI・ヘルプ書庫・n-ary の組立て・Studio の索引・標本データの取得・大画像の実行補助)、
    #   api が別名で包むもの(mesh_decimate → mesh_decimate_preserving)、fs.<module>.<fn> でだけ届くもの
    #   (pipeline3d の合成 op 6 本 —— 2026-10-02 に fs.<名前> から出して行を消した)。
    #   (watershed3d の 3 本は 2026-10-02 に台帳 opssegmentation の watershed3d へ載せて行を消した。)
    "gsplat_cli": 2, "helpstore": 4, "imgops_nary": 4, "mesh_decimate": 1, "opsearch": 2,
    "sample_data": 7, "scale": 6,
    # ★2026-11-03: Reed-Solomon(GF(256) の表・符号化・復号)は記号の読み取りの族の内部部品。
    #   利用者は qr_* / dm_* / grade_datacode2d の返す訂正語数として使う(体そのものは op にしない)。
    "symrs": 5,
    # ★2026-11-04(統合 GPU): GPU 第 2・3 便(#240)の計算核の継ぎ目。accel_seam は contextvars で核だけを差し替える
    #   部品(kernel / use)、accel_typed は型付き op の GPU 経路の入口 call / call_candidate と torch の核 k_*(実測で計 14 本)。
    #   利用者は各 op の device 引数(既定 cpu)から使い、核そのものは op にしない。第 2・3 便のブランチは
    #   ここに書いていなかった(統合で門が赤になって分かった)。
    "accel_seam": 2, "accel_typed": 14,
    # ★2026-11-04(統合 GPU): 第 5 便の accel_label(連結成分のラベル付けと領域ごとの集計の torch 経路、label / table)。
    #   accel が import する核で、利用者は領域解析の op の device 引数から使う。
    "accel_label": 2,
    # ★2026-11-13(integrate/studio-1-2-0、Python のモードを Studio に繋いだ便): Studio の GUI の内側の部品。どれも
    #   studio.py が import する画面の部品で、利用者の入口は Studio の窓(fullseye-studio)。op にも facade にも出さない。
    #   実測(この枝): studio_project 23(Project のパネル。種類の表・木・開く先)・studio_pymode 19(Program 欄の
    #   Python のモード: モードの状態・実行の橋・出力の欄・信頼の確認・ファイルの開閉・行の基準の変換)・
    #   studio_pyedit_syntax 22(色分けの字句・括弧の対応)・studio_pyedit_complete 35(補完・シグネチャ・ホバーの
    #   供給元)・studio_pyedit_values 29→30(値の要約・ウォッチの評価。統合後の実測は 30)・studio_pyedit_i18n 5(部品の対訳)・
    #   studio_pyedit_qt 9(PyEditAssist ほか Qt の部品)・studio_pyedit_vars_qt 14(変数・ウォッチ・浮いた窓)。
    #   2026-11-13 2 便目(続行は止まった所から・文の言語・独立レビューの直し): studio_pymode 19 → 20(PauseGate の
    #   受け渡しに使う部品)。studio_program_i18n 4(実行系・検査の英語の文を UI の言語へ: placeholders / line_label /
    #   localize / line_number_of。画面に出す所だけが使う)。studio_pyedit_safe 9(実行後の値を利用者のコードを
    #   走らせずに調べる: 型だけの判定・ライブラリの型か・静的な名前。補完と変数の欄の内側)。
    #   2026-11-13 3 便目(第 2 回レビューの直し): studio_pyedit_safe 9 → 15(型の記述子で読む class_dict / mro_of /
    #   name_of、同一性の tin、実体で決める is_library_class、利用者のコードを呼ばない exception_text)、
    #   studio_pyedit_values 30 → 31(stray_threads: 残った __repr__ 用のスレッドの一覧)。
    "studio_project": 23, "studio_pymode": 22, "studio_pyedit_syntax": 22, "studio_pyedit_complete": 35,
    # 2026-12-10 FIXBH14: opaque dict-key inspection added 2 internal helpers, 31 -> 33.
    # 2026-12-10 FIXBH14: opaque dict key の調査に内部 helper 2 本を追加、31 -> 33。
    "studio_pyedit_values": 33, "studio_pyedit_i18n": 5, "studio_pyedit_qt": 9, "studio_pyedit_vars_qt": 14,
    # studio_program_i18n 4 → 5 2026-11-30(同じ便): line_label_forms(「line N: 」の UI の全言語の言い方。右側の 1 行から
    #   その行自身を指す前置きを落とすのに使う)。
    # 2026-12-10 FIXBH14: safe base-item lookup added 1 internal helper, 20 -> 21.
    # 2026-12-10 FIXBH14: safe な base-item 取得に内部 helper 1 本を追加、20 -> 21。
    "studio_program_i18n": 5, "studio_pyedit_safe": 21,  # 2026-12-06 1.2.4: 静的な説明の取り出し 3 本(sp2)
    # ★2026-11-13(feat/studio-blockselect): コードエディタの矩形選択・複数カーソル・行の操作。Studio の GUI の内側の
    #   部品で、利用者の入口は Studio のエディタ(キー・右クリックのメニュー)。op にも facade にも出さない。
    #   studio_editops 43(Qt なし: 見た目の桁 ↔ 文字の位置・箱 → 行ごとの選択・編集の計画・括弧・キーの表・対訳)、
    #   studio_editops_qt 7(EditOps / install / uninstall / get と、キーの当たりの検査 3 本)。
    #   2026-11-13 feat/studio-keymap: studio_editops_qt 7 → 8(apply_bindings: キーの登録簿から今のキーを全部の
    #   エディタへ配る入口)。
    # ★2026-11-13(feat/studio-keymap): 利用者が決められるショートカットキー。Studio の GUI の内側の部品で、利用者の
    #   入口は Studio の Tools ▸ キーボードのショートカットの設定…(とキーそのもの)。op にも facade にも出さない。
    #   studio_keymap 25(Qt なし: 登録簿・範囲・正規化・型・Keymap・当たりの判定・保存の形・読み込みの検査・文の書き換え・
    #   一覧と検索・対訳)、studio_keymap_qt 8(install / apply_keymap / get / 設定の窓と記録の欄 / 制御役 /
    #   窓の組み込みのキーを集める collect_fixed / キーの出来事の読み方 event_keys)。
    #   2026-12-01 fix/studio-qt-crash: studio_editops_qt 9 → 11(selections_unsafe_now / defer_selection_refresh:
    #   文書が空の間 = QTextDocument の clear() の途中かもしれない間は ExtraSelection を作りも差し替えもせず、
    #   描き直しを次の一回りへ遅らせる。clear() の中で差し替えると解放済みのカーソルが文書の一覧に戻り、中で作ると
    #   文書の一覧から消えたカーソルが文書より長生きする。CI の分割 5/6 の native crash の原因。最初の直しの
    #   retire_selection_cursors(9 → 10)は、中で作られたカーソルまで延命して新しい落ち方を作ったので外した)。
    "studio_editops": 43, "studio_editops_qt": 11,
    "studio_keymap": 29, "studio_keymap_qt": 8,
    # ★2026-11-13(feat/studio-params): パラメータの束を並べて見る・直す窓(受け入れ表 D3)。Studio の GUI の内側の部品で、
    #   利用者の入口は窓(python -m studio_params_qt / Studio のメニュー)。束そのものの入口は fullseye.load_params ほか
    #   (fullseye.parambundle)で、こちらは op にも facade にも出さない。実測: studio_params_model 17(ParamsModel・
    #   Outcome・列 / 行 / 木の型・読む read_bundle・原子的に書く write_bundle_atomic・編集の解釈 parse_edit・対訳 make_tr ほか)、
    #   studio_params_qt 5(ParamsPanel・ParamsWindow・ParamsTreeModel・show_params_window・main)。
    "studio_params_model": 17, "studio_params_qt": 5,
    # ★2026-11-30(feat/studio-ask): Studio の「?」(AI に聞く)。Studio の GUI の内側の部品で、利用者の入口は Studio の窓
    #   (Help ▸ AI に聞く…・上の帯の「?」・右クリック)。op にも facade にも出さない。studio_ask 9(Qt なし: 相談文
    #   build_prompt・既定の質問 default_question・手元のパスを落とす hide_local_paths・質問つきの URL ask_url・その
    #   長さの上限 url_max・「開く」で開く URL link_for・ヘルプの HTML を貼る文にする plain_help・型 Prompt / AskError)、
    #   studio_ask_qt 2(窓 AskDialog と、開く入口 open_dialog)。
    #   7 → 9 は同じ日の、公開前の独立レビューの直し: url_text(切って載せる)を外し、hide_local_paths・url_max・
    #   link_for を足した。
    "studio_ask": 9, "studio_ask_qt": 2,
    # ★2026-12-25(feat/show-results): 結果を人の画面の窓に出す。利用者の入口は fullseye.show / fullseye.windows /
    #   fullseye.show_image(op)・`fullseye show`・`fullseye windows`・MCP の fullseye_show と fullseye_windows で、
    #   下の 7 つはその内側の部品(op ではない): 誰の会話か(owner)・窓の場所の計算(place)・人が打つ窓を探す(terminal)・
    #   窓を持つプロセス(service)・絵の読み取り(source)・絵を描く部分(widget)・検索の言葉(words)。
    "fullseye_view_owner": 13, "fullseye_view_place": 17, "fullseye_view_service": 10, "fullseye_view_source": 9,
    "fullseye_view_terminal": 1, "fullseye_view_widget": 10, "fullseye_view_words": 3,
    # ★2026-12-27(feat/windows-135): 窓の種類(表・文字・数・グラフ、3-D の立方体、図、特徴量、分布、レンズ、動画、処理時間、色の帯)。
    #   利用者の入口は fullseye.show / windows / Drawing / as_drawing / Cycles と `fullseye show`・`windows`・`chart`。下はその内側の部品。
    "fullseye_view_text": 54, "fullseye_view_tools": 6, "fullseye_view_nook": 2, "fullseye_view_overlays": 2, "fullseye_view_kinds": 5, "fullseye_diagram_model": 9, "fullseye_diagram_pane": 4,
    "fullseye_view_choice": 4, "fullseye_view_levels": 3, "fullseye_view_select": 2, "fullseye_view_conditions": 36, "fullseye_view_features_board": 2, "fullseye_view_spoken": 5, "fullseye_view_pattern": 4, "fullseye_view_mt": 6, "fullseye_view_features_measure": 11, "fullseye_view_features_model": 11, "fullseye_view_features_pane": 2,
    "fullseye_view_features_words": 2, "fullseye_view_chart_pane": 3, "fullseye_view_chart_words": 4, "fullseye_view_lens_model": 3,
    "fullseye_view_lens_pane": 3, "fullseye_view_lens_result": 3, "fullseye_view_lens_trace": 8, "fullseye_view_lens_words": 2,
    "fullseye_view_video_engine": 2, "fullseye_view_video_model": 4, "fullseye_view_video_pane": 2, "fullseye_view_video_sheet": 3,
    "fullseye_view_video_words": 2, "fullseye_view_video_work": 11, "fullseye_time_cli": 5, "fullseye_time_widget": 6,
    "fullseye_time_words": 1, "fullseye_view_cube": 4,
    # ★2026-12-27(feat/formula): 数式を組む部品。利用者の入口は台帳の formula_* / annotate_formula / result_latex / op_formula、
    #   `import formula` の write_formula_docx など、fullseye.show(kind="formula")。下はその内側(読む・組む・値を入れる・書く・窓)。
    "formula_fill": 7, "formula_report": 5, "formula_results": 1, "formula_set": 13, "formula_tree": 17, "formula_units": 4,
    "fullseye_view_formula_model": 11, "fullseye_view_formula_pane": 1,
    # ★2026-12-28(feat/charts): 測った値のグラフの内側(描く・窓・Office・画面の字)。利用者の入口は fullseye.plot と show(kind="plot")。
    # 2026-12-28 1.3.11 小窓(画像の窓の中の窓)の内部の部品。入口は fullseye.show で、op ではない。
    "fullseye_view_insets": 1, "fullseye_view_insets_files": 13, "fullseye_view_insets_plot": 3, "fullseye_view_insets_report": 2, "fullseye_view_insets_words": 1,
    # 2026-12-28 1.3.11 「できること」の一覧と、切れた字・操作のヒントの内部の部品。
    "fullseye_view_tips": 14, "fullseye_view_guide": 12,
    # 2026-12-29 1.3.12 窓の案内(順に指して見せる)と「AI に聞く」の内部の部品。入口は窓の道具で、op ではない。
    "fullseye_view_ask": 3, "fullseye_view_tour": 7,
    "fullseye_plot_draw": 5, "fullseye_plot_groups": 10, "fullseye_plot_more": 8, "fullseye_plot_office": 1, "fullseye_plot_pane": 2, "fullseye_plot_words": 1,
}

#: **出すべきなのに出ていない**。ここは減らしていく側の台帳です。
#: 「実装はある・動く・テストもある、しかし利用者からは存在しない」もの。
#: 直したらこの表から**行を消す**こと(消し忘れは 2 番目の検査が落とします)。
_PENDING_EXPOSURE: dict[str, int] = {
    # ★2026-09-15: 33 行すべてが公開経路(fullseye.<名前> / .ledger / .op)に届くように
    #   なっており、2 番目の検査が「この表から行を消すこと」と 33 件を挙げた。
    #   消した 33: transforms / mosaic / fit_transform / tools_geom / matrix / shapematch /
    #   objmodel3d / matching3d / matching / calib / caltab / calibration3d / contours_xld /
    #   contours_xld2 / image_channels / filters_freq / filters_flow / regions_setops /
    #   regions_gen / region_morph / morph_minkowski / segmentation / image_gen /
    #   image_paint / misc_vision / imgops_nary / scattered / inspection / pipeline3d /
    #   watershed3d / mesh_decimate / sample_data / scale。
    #   表は空でも残す —— 「出すべきなのに出ていない」ものが次に現れたときの器。
}

_LEDGER = dict(_INTERNAL)
_LEDGER.update(_PENDING_EXPOSURE)


def _shipped_modules():
    """``pyproject.toml`` の ``py-modules`` —— **配布されるもの**だけを数える。

    リポジトリの `*.py` を走査すると spikes/ や tools/ まで拾ってしまう。
    門は「利用者の手元に届くもの」の上に立てる。
    """
    src = io.open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
    # ★2026-10-02: コメント行の ``[[feedback_...]]`` で非貪欲の ``\]`` が止まり、py-modules 407 本のうち
    #   68 本しか数えていなかった(339 本が門に映らない)。コメントを剥いでから囲みを取る。
    src = re.sub(r"#.*", "", src)
    body = re.search(r"py-modules\s*=\s*\[(.*?)\]", src, re.S)
    assert body, "pyproject.toml に py-modules が無い"
    names = re.findall(r'"([A-Za-z_][A-Za-z0-9_]*)"', body.group(1))
    assert len(names) > 300, "py-modules を途中で切っている: %d 本" % len(names)
    return names


#: ★2026-10-07: optional 依存が無いと import できない出荷モジュール ``{module: 許す欠落依存}``。
#: 以前は ``except Exception: continue`` で**どんな import 失敗も**母数から黙って外していた ——
#: 壊れたモジュールは「不可視の関数」の数にも島の検査にも入らず、ラチェットはむしろ緑に寄る。
#: ここに無いモジュールの import 失敗、ここにあっても別の理由の失敗は赤。
OPTIONAL_IMPORT_MODULES = {
    "gsplat_train_native": frozenset({"gsplat", "torch", "PIL"}),
    "gsplat_animate": frozenset({"gsplat", "torch", "PIL", "mujoco"}),
}


def _import_shipped(name):
    """出荷モジュールを import する。許された optional 依存の欠落だけ ``None``、他は赤。"""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        missing = (e.name or "").split(".")[0]
        if missing in OPTIONAL_IMPORT_MODULES.get(name, ()):
            return None
        raise AssertionError(
            "出荷モジュール %r が import できない(%s)。optional 依存なら "
            "OPTIONAL_IMPORT_MODULES に理由つきで足す" % (name, e)) from e
    except Exception as e:                                       # noqa: BLE001
        raise AssertionError("出荷モジュール %r の import が失敗した: %s: %s"
                             % (name, type(e).__name__, e)) from e


def _public_attribute_names(namespace):
    """*namespace* の公開の属性名(``_`` 始まりと、import 済みの下位モジュールを除く)。"""
    return {n for n in dir(namespace)
            if not n.startswith("_") and not isinstance(getattr(namespace, n, None), types.ModuleType)}


def test_public_names_do_not_depend_on_which_submodules_were_imported():
    """下位モジュールを import しても公開の名前は増えない(試験の順で門の答えが変わらない)。"""
    importlib.import_module("fullseye")
    before = _public_names()
    importlib.import_module("fullseye.uninstall")
    importlib.import_module("fullseye.setup_cmd")
    assert _public_names() == before


def _public_names():
    """公開経路 3 つの名前を集める(facade / 型つき台帳 / 進化する 2-D op)。"""
    import fullseye as fs
    import ops

    # ★2026-11-23: 下位モジュールは数えない。dir(fullseye) には「その時までに import された」下位モジュールも
    #   並ぶ(fullseye.uninstall を import する試験が先に集められると "uninstall" が公開の名前に見え、
    #   studio_editops_qt.uninstall が届くことになった。Linux CI の gates でだけ赤だった理由)。モジュールは
    #   呼べる関数ではない。除いても他の行の数は変わらない(この機械の実測、モジュール 129 本)。
    names = _public_attribute_names(fs)
    names |= _public_attribute_names(fs.ledger)
    names |= {o.name for o in ops.REGISTRY}
    # ★2026-10-02: 4 つ目の公開経路 = 知覚 facade(fullseye.vision.<群>.<関数>、halcon_facade_map.json の
    #   "module.func" が実体)。HALCON 章の実装(segmentation.py 等)はここからだけ届いていた。
    #   py-modules の数え漏れ(68 → 408 本)を直した途端に 35 モジュールが「見えない」と出たが、
    #   その多くは facade 経由で届く。利用者が呼べる経路は全部数える。
    import json
    with io.open(os.path.join(ROOT, "fullseye", "data", "halcon_facade_map.json"), encoding="utf-8") as f:
        fmap = json.load(f)
    names |= {v.rpartition(".")[2] for k, v in fmap.items() if not k.startswith("_") and isinstance(v, str)}
    # ★2026-10-02: 5 つ目の公開経路 = unified registry(``fs.vision.<名前空間>.<op>``)。3DGS などの op は
    #   文字列 "module.func" から ``_lazy_call`` で登録され、facade map にも台帳にも名前が出ない
    #   (sugar_mesh・tsdf_mesh・route_planning 等)。"module.func" 形の ``module`` 欄だけを数える
    #   (``fs.apply('x')`` のような呼び出し式は関数名ではない)。
    reg = fs.vision._ensure()
    uops = reg._ops.values() if isinstance(reg._ops, dict) else reg._ops
    unified = {u.module.rpartition(".")[2] for u in uops
               if isinstance(u.module, str) and re.fullmatch(r"[A-Za-z_][\w.]*", u.module)}
    assert len(unified) > 100, "unified registry を数え損ねている: %d" % len(unified)
    names |= unified
    return names


def _invisible_counts():
    """モジュール名 -> 公開経路から呼べない関数の本数(1 本以上のものだけ)。"""
    public = _public_names()
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for name in _shipped_modules():
            mod = _import_shipped(name)
            if mod is None:
                continue                      # 許された optional 依存の欠落だけ数えない
            fns = [n for n in dir(mod)
                   if not n.startswith("_")
                   and callable(getattr(mod, n))
                   and getattr(getattr(mod, n), "__module__", "") == name]
            if not fns:
                continue
            hidden = [n for n in fns if n not in public]
            if len(hidden) == len(fns):       # 1 本も届かないモジュールだけを問題にする
                out[name] = len(hidden)
    return out


def test_no_new_module_becomes_invisible():
    """台帳に無いモジュールが丸ごと不可視になっていないこと。"""
    requires_full_registry()
    unlisted = sorted(set(_invisible_counts()) - set(_LEDGER))
    assert not unlisted, (
        "公開経路(fullseye.<名前> / .ledger / .op)のどこからも呼べないモジュールが "
        "増えた: " + ", ".join(unlisted) + "\n"
        "  利用者に出すなら台帳(ledger)へ登録する。内部専用なら "
        "tests/test_public_reachability.py の _INTERNAL に理由つきで足す。"
    )


def test_pending_exposure_shrinks_when_fixed():
    """出せたモジュールは台帳から消えていること(言い訳の置き場にしない)。"""
    requires_full_registry()
    now = _invisible_counts()
    fixed = sorted(n for n in _PENDING_EXPOSURE if n not in now)
    assert not fixed, (
        "公開経路から届くようになったのに _PENDING_EXPOSURE に残っている: "
        + ", ".join(fixed) + "  —— この表から行を消すこと。"
    )


#: 「1 本も届かない島」ではなく**部分的に隠れている**分の総数。2026-09-06 の実測で
#: 配布関数 2865 本のうち 1229 本(42.9%)が公開経路のどこからも呼べず、うち 425 本は
#: 「一部だけ出ている」モジュールの中に埋もれていた(`reconstruction` 28/29、
#: `geometry2d` 21/22、`filters_arith` 16/20 —— 名前が 1 つ出ているせいで
#: 島の検査には掛からない)。この総数が増えないことだけを見張り、減らす作業は
#: 上の `_PENDING_EXPOSURE` と一緒に進める。
#: 2026-09-13: 1229 -> 1231。opsflyvision 台帳の内部 API(get/call/info/missing)を
#: 足したぶん(既存の各 ops<族> 台帳と同じ機構で、`fs.ledger` から op 自体は引ける)。
#: 2026-09-14: 1231 -> 1235。opsspc 台帳の内部 API(_build/list_ops/categories/get/call/
#: info/missing の非公開分)と spc.py の入力バリデータ(_as_float_array/_as_1d)。op 自身
#: (spc_xbar_r/spc_cusum/spc_capability/spc_hotelling_t2)は typed_catalog と api から引ける。

# 2026-10-22 Studio 第8片: studio_batch のQt非依存部品6本で実測 892 → 898。
# 2026-10-22 Studio 第9片: studio_display のQt非依存部品6本を内部部品として登録。実測 898 → 904。
# 2026-10-22 Studio 第9片修正: range_info / mark_nonfinite の2本を追加。実測 904 → 906。
# 2026-10-23 opsaoi 台帳(AOI の前段 3 op): 台帳の内部 API(list_ops/categories/get/call/info/missing
#   のうち公開経路に出ない分)で実測 912 → 916。op 自身は fs.ledger と typed_catalog から引ける。
# 2026-10-23 opscalib 台帳(カメラ校正 21 op): 台帳の内部 API 4 本で実測 916 → 920。21 op 自身は
#   fs.ledger から引けるようになった(以前は fs.<名前> の camera_calibration 1 本だけ)。
# 2026-10-25 fail-soft 監査: backend_safe.missing_dependency / require_dependency(各 backend が使う fail-closed の
#   入口 2 本)、backends_tomo.sart_np(skimage 無しの近似を**別名で**残したもの、登録 op の答えにはしない)、
#   numpy_twins の 19 本(scikit-image と bit 一致する双子。利用者は op 経由で使う —— 双子そのものは公開経路に
#   載せない。正本は scikit-image で、同名で出すと「fullseye の API」に見える)。実測 920 → 942。
# 2026-10-23 フーリエ・タイコグラフィの例外の型 fourierptycho.FPNotConvergedError(converge の NotConvergedError と同じ形、
#   6 op 本体は fs.ledger に載る)。実測 942 → 943。
# 2026-10-23 組紐の例外の型 braidpath.TriplePointError(射影の三重点で組紐語が決まらない —— ValueError の子、
#   12 op 本体は fs.ledger に載る)。実測 943 → 944。
# 2026-10-31 opsfileio 台帳(メモリ内 file I/O 14 op): 台帳の内部 API 4 本で実測 944 → 948。
#   op 自身は fs.ledger から引ける。
# 2026-11-03 opsacceptance 台帳(光学式 3D センサの仮想受入試験 8 op): 台帳の内部 API 4 本で実測 948 → 952。
#   op 自身は fs.ledger から引ける。
# 2026-11-03 opsmatchreg 台帳(照合と位置合わせ 12 op): 台帳の内部 API 4 本で実測 948 → 952。12 op 自身は
#   fs.ledger から、合成の道具 7 本(synthetic_scene / warp_homography / corner_error / condition_homography /
#   warp_parametric / synthesize_moving / smooth_test_field)は fs.<名前> から引ける。
# 2026-11-03 opssymbol 台帳(記号の読み取り 33 op): 台帳の内部 API 4 本、例外の型 3 本
#   (Barcode1DError / QRDecodeError / DMDecodeError、どれも ValueError の子)、symrs の 5 本(内部部品、
#   _INTERNAL)、symbol_scene(render_symbol の中身)・grade_letter(等級 → 文字)・zxing_available。
#   実測 948 → 963。33 op 自身は fs.ledger から引ける。
# 2026-11-04 統合(integrate/2026-11-04-families): 上の 3 台帳はどれも 948 から測っていたので、重ねると
#   948 + 4(opsacceptance)+ 4(opsmatchreg)+ 15(opssymbol)= 971。実測も 971(各ブランチで認めた増分の和で、新しい増分はない)。
# 2026-11-03 opsfit に台帳の内部 API 4 本(call / get / info / missing。f9743b1301)を足した: 実測 948 → 952。
#   fs.ledger.fit_circle_geometric / phase_correlation_shift が AttributeError で落ちていた修正で、他の台帳
#   (opscalib / opsfileio / opsmath / opsshape2d …)も同じ 4 本を公開経路に載せていない。op 自身は fs.ledger から引ける。
# 2026-11-04 統合に W2(opsfit の 4 本)を重ねた: 948 + 4(opsacceptance)+ 4(opsmatchreg)+ 15(opssymbol)
#   + 4(opsfit)= 975。実測も 975(各ブランチで認めた増分の和で、新しい増分はない)。
# 2026-11-02 CT の共通の核 tomography_gpu の内部部品 7 本(forward_project / adjoint_project / voxel_backproject /
#   filter_rows / parallel_slice_geometry / gpu_memory_peak_bytes / reset_gpu_memory_peak)で実測 948 → 955。利用者は
#   ctscan の 11 op と tomography の device 引数から使う(核そのものは公開経路に載せない)。
# 2026-11-04 統合 GPU(integrate/2026-11-04-gpu): 975(上の 4 台帳まで)+ 7(tomography_gpu、CT の第 8 便)
#   + 17(GPU 第 2・3 便 #240 の内部の核: accel.run_nary、accel_seam.kernel / use、accel_typed.call / call_candidate
#   と k_* 計 14 本。利用者は device 引数から使う。★第 2・3 便のブランチはこの上限を書き換えていなかった)= 999。実測も 999。
# 2026-11-02 GPU 第 4 便: 一括経路 lens_gpu / polar_gpu の下回りの部品(op でなく、raytrace / optics と同じ定義を
#   (M, W, R) で計算する)。実測 948 → 977。公開 op として載せる判断は次の便。
# 2026-11-04 統合 GPU: 999 + 35(第 4 便 lens_gpu 22・polar_gpu 13。ブランチの注記は 29 だが、その後の commit
#   21ba71f0bf / 959c474b26 で増えた分が数え直されていなかった)= 1034。実測も 1034。
# 2026-11-02 opsmv 台帳(工業用ビジョンの定番 47 op): 台帳の内部 API 4 本、除算モデルの 2 本
#   (distort_division / undistort_division、op の部品)、opassist.ledger_halcon_map。実測 948 → 955。
# 2026-11-04 統合 GPU: 1034 + 7(opsmv)= 1041。実測も 1041。
# 2026-11-02 gpu_shadow(機械的 GPU の影の層 10 本)。CuPy は任意依存で、入口は gpu_shadow.apply / run_allowed。実測 948 → 958。
# 2026-11-04 統合 GPU: 1041 + 11(gpu_shadow。ブランチの注記は 10 本、実測は 11 本 = GpuAutoError / ShadowImporter / Stats /
#   allowed_ops / available / get_shadow / resident_ops / run_allowed / shadow_fn / to_cpu / to_gpu)= 1052。実測も 1052。
# 2026-11-03 GPU 第 5 便: device_policy(auto の判断 6 本)・gpu_route(GPU 経路を決める唯一の関数と Route 型、
#   実行の入口の 9 本)・gpu_shadow の鎖の 2 本(pipeline_ops / run_chain)。利用者の入口は fullseye.explain_device
#   と fullseye_describe の gpu_paths で、部品そのものは公開経路に載せない。実測 958 → 975。
# 2026-11-04 統合 GPU: 1052 + 19(第 5 便 device_policy 6・gpu_route 9・gpu_shadow の鎖 2・accel_label 2。
#   ブランチの注記は 17、accel_label の 2 本が数えられていなかった)= 1071。実測も 1071。
# 2026-11-05 敵対的検証の統合(integrate/redteam-2026-11-05、claims D6/D7): 1071 + 2。
#   halcon_coverage.source_breakdown_text(成熟度の文面を出所別に組む補助。呼ぶのは honest_summary だけ)と
#   realdata.mark_read(PoC が「実データを読んだ」印を記録に足す補助。呼ぶのは data: real の例だけで、op ではない)。
#   同じ便の source_of / covered_by_source はモジュールの中でしか使わないので _ を付けて内部にした(数えない)。
# 2026-11-12 1.1.1(fix/studio-p-items-2026-11-12): 1073 + 11 = 1084。safe_xml 4(上の注記)・
#   param_specs.half_then_thirds_index 1(端の扱い・構造要素の形のつまみの対応。Studio と MCP の内側の部品)・
#   studio_search.staples_for 1(検索の「定番」の群。Studio の内側)・studio 3(lang_from_locale ほか、GUI の内側)・
#   backend_safe.which_outside_cwd 1・engine.check_pipeline_header 1。どれも GUI・読み込み・外部コマンド探しの内側の部品で、op ではない。実測 1084。
#   (統合前の値) _HIDDEN_FUNCTIONS_TODAY = 1084
# 2026-11-12 Studio の Python のモード(feat/studio-program-vars-2026-11-12): 分岐元 f54982b9f9 の実測が既に
#   1077(この行の 1073 より 4 多い。前の便で数え直されていなかった)。そこへ + 46 = 1123。
#   studio_program(Program 欄の実行系・記録・メモ化・助言・記法の変換。Studio と前置き
#   fullseye.studio_prelude が使う「GUI の内側の部品」で、studio_search と同じ扱い。書いている最中の指摘・補完・ホバー・ファイルの実行・対話の評価・止められなかった実行の一覧の入口を含む)の 37 本と、
#   defs_io(定義ファイルの種類に依らない層: 印・版の移行・原子的な書き込み・配列の別ファイル参照の検査)
#   の 9 本。defs_io の利用者の入口は fullseye.read_def / write_def / load_pipeline で、種類を足す側の
#   部品(register_kind など)は公開経路に載せない。実測 1077 → 1123。
# 2026-11-12 1.1.1 の枝(653de27616)を merge: + 6 = 1129(safe_xml 4・param_specs 1・studio_search 1。
#   その枝そのものでもこの機械の実測は 1083 で、行の数字 1073 は数え直されていなかった)。
#   (統合前の値) _HIDDEN_FUNCTIONS_TODAY = 1129
# 2026-11-13 統合の枝 integrate/studio-1-2-0-2026-11-13: 1129 → 1288(+159、この機械の実測)。内訳: 上の _INTERNAL に
#   足した GUI の内側の 8 モジュール 157 本(studio_project 23・studio_pymode 19・pyedit の 6 本 115)、
#   studio_program.params_search_dirs 1(load_params の相対パスを探す順。GUI の内側)、
#   統合の merge で既に 1 本増えていた分 1(1129 → 1153 の報告のうち studio_project を除いた残り。studio は 90 → 89)。
#   (統合前の値) _HIDDEN_FUNCTIONS_TODAY = 1288
# 2026-11-13 master(1.1.1 の最終 d62109bb65)を merge: + 2 = 1290(safe_xml 4 → 6: xml_limits と上限の部品)。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1290
# 2026-11-13 同じ枝の 2 便目: 1290 → 1305(+15、この機械の実測)。内訳: 上の _INTERNAL の studio_program_i18n 4・
#   studio_pyedit_safe 9・studio_pymode + 1、studio_program.starter_program 1(例の文面を UI の言語で返す。GUI の内側)。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1305
# 2026-11-13 同じ枝の 3 便目(第 2 回レビューの直し): 1305 → 1313(+8、この機械の実測)。内訳: studio_pyedit_safe 6・
#   studio_pyedit_values 1・studio_program.program_threads 1(プログラムが残したスレッドの一覧。GUI の内側)。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1313
# 2026-11-13 同じ枝の 4 便目(確認の窓・Undo・自動保存): 1313 → 1317(+4)。studio.CONFIRM_ACTION_HOOK(差し替え口。既定の窓の関数を指す)・studio.confirm_action(やり直しの効かない
#   操作の前に聞く入口)・studio.studio_pymode_autosave_range(設定の画面の範囲)・studio_batch.existing_outputs
#   (一括処理が上書きする既存のファイルの数。確認の文に使う)。どれも GUI の内側。
# 2026-11-15 同じ枝(第 3 回レビューの直しの確かめ): 1319 → 1321(+2)。studio_pyedit_safe 15 → 17: static_getattr
#   (型の記述子だけで属性を引く。補完・ホバーがメタクラスの __getattribute__ を呼ばない)・static_parameters
#   (利用者の関数の引数の並びを __code__ から。既定値を文字にしない)。どちらも補完と変数の欄の内側。
#   (統合前の値) _HIDDEN_FUNCTIONS_TODAY = 1321
# 2026-11-12 見た目の第 1 段(feat/studio-console-theme-2026-11-12): 1084 + 20 = 1104。studio_theme 19
#   (配色・密度・コントラストの表と QSS。Studio の内側)・studio.dock_layout_usable 1。実測 1104。
# 2026-11-13 origin/master(1086 = 1084 + 2)を merge: 1104 + 2 = 1106。実測 1106。
# 2026-11-13 見た目の第 2 段: 1106 + 46 = 1152。studio_panels 25・studio_theme 21(コードの書体・怪しい文字・色の門)。実測 1152。
# 2026-11-13 要件 5(≡ の項目): 1152 + 3 = 1155。studio_panels の button_action / sync_button_actions / short_name。
# 2026-11-13 要件 8(左上のコマ送り): 1155 + 5 = 1160。studio_panels の icon_frames / system_reduces_motion /
#   reduce_motion / reduce_motion_action / brand_wrap。
# 2026-11-13 要件 7(コードの色の表): 1160 + 2 = 1162。studio_theme の code_colour_table / ground_report。
# 2026-11-15 A1〜A3・D104 の便(11 本: show_principal / normalise_overflow_mode / scroll_arrow / flow_plan / scroll_reach / flow_classes / declare_strip / adopt_image_strip / panel_ledger / set_overflow_mode / all_strips。その便で台帳を上げていなかった)と D01〜D03 の上の帯(5 本: tool_tip / mode_switch / compose_top_tips / glyph_action / fix_hand)。Studio の窓の内側の部品で op ではない: 1162 + 16 = 1178。実測 1178。
# 2026-11-15 題の帯とメニューの便(D14 D59 D98 D100 D111): label_text / plain_text / drop_repeated_titles。Studio の窓の内側の部品で op ではない: 1178 + 3 = 1181。実測 1181。
# 2026-11-15 パネルの一覧の便(D20 D21 D60): panel_order。Studio の窓の内側の部品で op ではない: 1181 + 1 = 1182。実測 1182。
# 2026-11-15 左上の終わり方と絵の印の便(D99 D130): studio_panels.end_state・studio_theme.ui_families。Studio の窓の内側の部品で op ではない: 1182 + 2 = 1184。実測 1184。
# 2026-11-15 見た目の便(D17 D120 D121 D122): studio_panels.theme_mdi・studio_theme.mark_prose。Studio の窓の内側の部品で op ではない: 1184 + 2 = 1186。実測 1186。
# 2026-11-15 作業モードの「*」の便(D128): mode_differs / mode_watch / mode_chosen。Studio の窓の内側の部品で op ではない: 1186 + 3 = 1189。実測 1189。
#   (見た目の枝の値) _HIDDEN_FUNCTIONS_TODAY = 1189
# 2026-11-15 統合の枝に見た目の枝(feat/studio-console-theme-2026-11-12、1a3f70d772)を merge: 合わせ目 1086 から
#   統合 +235・見た目 +103 = 1424(同じ名前の足し合いは無い。数は合わせた木の実測で確かめる)。
#   (初回の枝を合わせる前の値) _HIDDEN_FUNCTIONS_TODAY = 1424
# 2026-11-13(Studio の初回起動の点検の直し): 1086 + 15 = 1101。studio 13・studio_search 1(上の _INTERNAL の注記)と、
#   studio.CLOSE_CONFIRM_HOOK 1(M10 の終了の確認の差し替え口。関数を指す名前なので総数に入る)。どれも GUI の内側の部品で、op ではない。
#   (初回の枝の値) _HIDDEN_FUNCTIONS_TODAY = 1101
# 2026-11-15 統合の枝に初回の枝(fix/studio-firstrun-2026-11-13、288feeec4e)を merge: 1424 + 15 = 1439
#   (初回の枝が合わせ目 1086 から足した studio 13・studio_search 1・CLOSE_CONFIRM_HOOK 1)。
#   (キーの枝を合わせる前の値) _HIDDEN_FUNCTIONS_TODAY = 1439
# キーの枝(feat/studio-keymap-2026-11-13、分岐元 1924e8b955 = 1305)の便:
# 2026-11-13 feat/studio-blockselect: 1305 → 1355(+50、この機械の実測)。上の _INTERNAL の studio_editops 43・
#   studio_editops_qt 7 のうち、公開経路の名前と重ならない分。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1355
# 2026-11-13 feat/studio-keymap: 1355 → 1389(+34、この機械の実測)。上の _INTERNAL の studio_keymap 25・
#   studio_keymap_qt 8 と studio_editops_qt + 1 のうち、公開経路の名前と重ならない分。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1389
# 2026-11-13 feat/studio-keymap レビュー 1 回目の直し C1(dropped_commands: 起動で捨てた上書きを数える): 1389 → 1390(+1、この機械の実測)。studio_keymap 25 → 26・studio_keymap_qt 8 → 8。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1390
# 2026-11-13 feat/studio-keymap B5 1.2-B(family / same_key_different_family: 同じキー・違う意味を数える G13(b')): 1390 → 1392(+2、この機械の実測)。studio_keymap 26 → 28・studio_keymap_qt 8 → 8。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1392
# 2026-11-15 キーの設定(D123: tooltip_text): 1392 → 1393(+1、この機械の実測)。studio_keymap 28 → 29・studio_keymap_qt 8 → 8。
#   (その時の値) _HIDDEN_FUNCTIONS_TODAY = 1393
# 2026-11-15 矩形選択の部品(D95: retranslate_all = 言語の切り替えの後に文を付け直す): 1393 → 1394(+1、この機械の実測)。studio_editops_qt 8 → 9。
#   (キーの枝の値) _HIDDEN_FUNCTIONS_TODAY = 1394
# 2026-11-15 統合の枝にキーの枝を merge: 1439 + (1394 - 1305 = 89: studio_editops 43・studio_editops_qt 9・
#   studio_keymap 29・studio_keymap_qt 8 の公開経路と重ならない分) = 1528。
#   2026-11-15 実測で studio は 107(統合 93 と初回 103 の和集合。片方が消した名前を他方が持っていた)。
#   (束の枝を合わせる前の値) _HIDDEN_FUNCTIONS_TODAY = 1529
# 2026-11-13 feat/studio-params(パラメータの窓): 1305 → 1327(+22、この機械の実測)。内訳: 上の _INTERNAL の
#   studio_params_model 17・studio_params_qt 5。
#   (束の枝の値) _HIDDEN_FUNCTIONS_TODAY = 1327
# 2026-11-15 統合の枝に束の枝を merge: 1529 + (1327 - 1305 = 22: studio_params_model 17・studio_params_qt 5) = 1551。
# 2026-11-22 Studio adversarial review: strict JSON / checked settings の内部 2 層を追加し、1551 → 1556(実測)。
# 2026-11-23 配置の項目の wrapper を残さない直し: studio_theme +6(LayoutEntry と読む口 5 本)で 1556 → 1562(この機械の実測)。
# 2026-11-23 Linux のコードの字の直し: studio_theme +1(is_code_pitch)で 1562 → 1563(この機械の実測)。
# 2026-11-23 下位モジュールの名前を公開の名前に数えない直し: 1563 → 1568(+5、この機械の実測)。名前が
#   fullseye の下位モジュールと同じだっただけで届く事にされていた scene_registry.motion と
#   oss_adapter.camera / features / flow / stereo。届いていなかった物を正直に数え直した(増えたのではない)。
# 2026-11-23 Studio の外部 tracer の知らせ: studio_program.external_tracer 1 本(Studio の GUI の内側。
#   呼び出し元の sys.settrace / threading.settrace / sys.monitoring を検出する)で 1568 → 1569(この機械の実測)。
# 2026-11-25 origin/master を統合後に実測: arrayguard の 3 本も、op の内側で入力を拒む部品なので
# _INTERNAL に入れる。1569 → 1572。
#   (master 統合前の値) _HIDDEN_FUNCTIONS_TODAY = 1572
# 2026-11-25 origin/master(#347 の numpy_compat.trapezoid +1、上の _INTERNAL)を merge: 1572 + 1 = 1573。
#   (master 統合前の値) _HIDDEN_FUNCTIONS_TODAY = 1573
# 2026-11-26 origin/master(#373: PR #355 の opspharma.get / call / info +3)を merge: 1573 + 3 = 1576。
#   (行の右側のエラー文の便を数える前の値) _HIDDEN_FUNCTIONS_TODAY = 1576
# 2026-11-30 Program 欄の行の右側のエラー文(f37e500dc6 / feb510d526)の 5 本(studio 4・studio_program_i18n 1、上の
#   _INTERNAL の注記)。その 2 便はこの上限を上げていなかった: 1576 + 5 = 1581。この機械(Windows の fullseye の venv)の
#   実測は 1573(1576 の時点で既に実測の方が 3 少なかった。理由は調べていない。上限は増えた本数だけ上げる)。
#   (「?」の便の前の値) _HIDDEN_FUNCTIONS_TODAY = 1581
# 2026-11-30 Studio の「?」(AI に聞く、feat/studio-ask): 上の _INTERNAL の studio_ask 7・studio_ask_qt 2 で
#   1581 + 9 = 1590(この機械の実測は 1573 → 1582)。
#   (独立レビューの直しの前の値) _HIDDEN_FUNCTIONS_TODAY = 1590
# 2026-11-30 同じ便の、公開前の独立レビューの直し: studio_ask 7 → 9(上の _INTERNAL の注記)で 1590 + 2 = 1592
#   (この機械の実測は 1582 → 1584。studio.py に足した _next_error_seq は _ で始まる内側の部品で、数えない)。
# 2026-12-01 Studio の native crash の直し: studio_editops_qt.selections_unsafe_now と defer_selection_refresh の
#   2 本(上の _INTERNAL の注記)で 1592 + 2 = 1594(同じ便の最初の直しで足した retire_selection_cursors は外した)。
# 2026-12-04 1.2.2(不具合探し 2 巡目の直しの統合): 1594 + 10 = 1604(この機械の実測は 1586 → 1596)。足した 10 本は
#   backend_safe.require_int_param / require_positive_finite(op 入力の共通の検査)、defs_io.atomic_write /
#   atomic_write_pair(書き込みの原子性)、gpu_tier_rules の 5 本と json_safety.reject_duplicate_keys(上の _INTERNAL)。
# 2026-12-06 1.2.5 の統合: defs_io と MCP の内部補助 5 本が増え、実測 1609 になった。
# 2026-12-07 1.2.6 の統合: geometry_validation 5、accel_reflect 2、
#   jacobian_stats 1、accel.prepare_host_input 1、gpu_route.cpu_fallback_reason 1。
#   geometry_validation は public reachability の重複登録を除き、今回の実測は 1619 になった。
# Measured on 2026-12-08 after merging 1.2.7 into 1.2.8: 1621 (base 1609, +2 from 1.2.8, +10 from 1.2.7).
# 2026-12-08 1.2.7 を 1.2.8 に取り込んだ後の実測: 1621(基点 1609、1.2.8 側 +2、1.2.7 側 +10)。
# 2026-12-09 1.2.9 を 1.2.10 に取り込んだ後の _hidden_total() 実測は 1630。
# 2026-12-10 FIXBH3/11 の入力検査で baseline.validate_cfg と
# fslib.check_nonnegative_count の内部補助 2 本を追加した後の実測は 1632。
# 2026-12-10 FIXBH14 の Value Inspector の内部補助 3 本を追加した後の実測は 1635。
# 2026-12-15 1.3.0: native_gate の台帳検証・照会 6 本を上の _INTERNAL に分類し、
# native_filters の dispatch は private 名にした後、この checkout で _hidden_total() を実測して 1641。
# 2026-12-25 feat/show-results(結果を窓に見せる): 1641 → 1732(+91、分岐元 fc4787a3a5 と並べた実測)。内訳: 上の
#   _INTERNAL に足した fullseye_view_* の 7 モジュール 55、fullseye_view 32(返事の型と文・送り方・コマンド行の部品。
#   公開は show / show_image / windows)、opsdisplay 4(台帳の決まりの名前 call / get / info / missing)。
# 2026-12-25 同じ枝の審査の直し: 1732 → 1748(+16)。窓のプロセスを確かめる・落ちた後を言う・窓を入力にするための内側の部品で、
#   owner 2、service 1、source 2、widget 1、fullseye_view 10(公開の入口は show / show_image / windows のまま)。
# 2026-12-25 再検査の直し: 1748 → 1749(+1)。owner の without_copies(Git Bash が作る自分の写しを端末と数えない内側の部品)。
# 1.3.5 run_tiled: 1749 → 1762(+13)。内部層 tilestat(公開の入口は run_tiled / tile_info / TilingError)。
#   (窓の種類の枝の前の値) _HIDDEN_FUNCTIONS_TODAY = 1762
# 2026-12-27 feat/windows-135(窓の種類と図の型): 1749 → 2088(+339、この機械の実測)。上の _INTERNAL に足した 25 モジュールと、
#   fullseye_diagram_format・fullseye_time・fullseye_view_chart_*・fullseye_view_colours・fullseye_view_video_source などの内側の
#   部品(型・読み書き・描画)。op ではない。公開に足したのは Drawing / as_drawing / Cycles。
#   両方を入れた木: 1762 + 339 = 2101。
# 2026-12-27 feat/windows-135 の続き(段の揃ったヒストグラム・項目を選ぶ一覧): +8。
#   (窓の続きの前の値) _HIDDEN_FUNCTIONS_TODAY = 2109
#   (補助を集める枝の前の値) _HIDDEN_FUNCTIONS_TODAY = 2101
# 2026-12-27: 2101 → 2136(+35)。各モジュールの中で _ 始まりだった補助を argcheck・arrayform に集めた分。
#   (条件の部品の枝の前の値) _HIDDEN_FUNCTIONS_TODAY = 2137
# 1.3.5 selectcond(行に番号のある表と条件): 2137 → 2148(+11)。条件を文字でなく呼び出しで組む部品 in_range / outside / top /
#   bottom / near / like / nearest / outlier / condition(top や near は facade に出すには一般的すぎる名前なので fs.selectcond.… で呼ぶ)と
#   条件の組み立ての部品。公開の入口は select_rows / condition_names / ConditionError。
# 2026-12-27: 2148 → 2150(+2)。内側の部品 backend_safe.is_plain(平らな画像の判定)と video.gif_delay_ms(GIF の 1 コマの時間)。
# 2026-12-27 窓の追い(項目を選ぶ・領域の道具): 2150 → 2158(+8)。内側の部品。
# 2026-12-27 領域の特徴量の表: 2158 → 2162(+4)。objruns の RegionRuns / regions_as_runs、objitems の Item / item_text(内側の層)。
# 2026-12-27 カメラの見え方・平面・立体: 2162 → 2177(+15)。
#   2026-12-27 opscamview 5(台帳の決まりの名前 call / get / info / missing と、facade が名前を 1 か所から読む public)。
#   2026-12-27 opsplaneconv 5(同じ 5 つ)。
#   2026-12-27 opssolidconv 5(同じ 5 つ)。
# 2026-12-27 窓のボタンの列(feat/window-tool-side): 2177 → 2182(+5)。fullseye_view_tools(列の側の決まりと windows.json)。内側の部品。
# 2026-12-27 立方体を隅へ・隠す: 2182 → 2184(+2)。fullseye_view_nook(隅に隠れる小さな物)。内側の部品。
# 2026-12-27 重ねて出す物: 2184 → 2186(+2)。fullseye_view_overlays(read と Overlays)。入口は show(overlays=…) と windows("overlays")。内側の部品。
# 2026-12-27 領域の表の条件を組み立てる板・名前の一覧・ヒストグラムのつまみ: 2186 → 2228(+42)。fullseye_view_conditions(窓なし)、fullseye_view_spoken(普段の言葉)と
#   fullseye_view_features_board(描く側)。入口は show と windows("do", ..., what="where …" / "names")。内側の部品。
#   2026-12-27 opsposetree 5(台帳の決まりの名前 call / get / info / missing と、facade が名前を 1 か所から読む public): 2228 → 2233。
# 2026-12-27 領域の表の窓の「重なりで選ぶ」: 2228 → 2232(+4)。fullseye_view_pattern(窓なし)。同じ日に表示の割合の書き方 percent で 2233。見本から範囲を決める(fullseye_view_mt 6、judged 1)で 2240。入口は show(pattern=…) と windows("do", …, what="pattern …")。
# 2026-12-27 1.3.7 の枝を合わせた木で数え直した値: 2244(窓の枝の 2240 と、posetree の 5 のうち重なりを除いた分)。
# 2026-12-28 1.3.6 の最終を合わせた値: 2246(`arrayform` の内部の補助 `refuse_masked`・`no_masked` の 2。穴のある配列を断る印で、op ではない)。
#   (数式の枝の前の値) _HIDDEN_FUNCTIONS_TODAY = 2158
# 2026-12-27 feat/formula(数式を組む・値を入れる・窓、この機械の実測): 2158 → 2212(+54)。上の _INTERNAL に足した 7 モジュールの 50、
#   formula の write_formula_docx / pptx / html(ファイルを書くので台帳に載せず import formula で呼ぶ)の 3、formula_ops.formula_html の 1。
#   (独立の点検の直しの前の値) _HIDDEN_FUNCTIONS_TODAY = 2212
# 2026-12-27 数式の点検の直し: +6。formula_units の 4(単位の換算の内側)、formula_ops の typeset_page(頁を開く時に組む)と plain_symbol。
# 2026-12-27 native_kernels.try_*(関数の中から呼ぶ Rust 経路 10 本): 2158 → 2168(+10)。
# 2026-12-28 1.3.8 の枝を合わせた木で数え直した値: 2330。数式の組み立て・Rust の核の呼び口・新しいモジュールの内側の部品で、op は台帳に載せて数から外した。
#   formula_tree は 12 → 17(関数の引数の範囲・並んだ数の決まり。値・MathML・Office が同じ 1 つを使う内側の部品)。
# 2026-12-28 1.3.9 の枝を合わせた木で数え直した値: 2334(+4)。arrayform.distant_origin と、labelflatten の rim_circle_pose・
#   cylinder_flatten_uncalibrated・cylinder_label_render(import labelflatten で呼ぶ補助。op は台帳に載せて数から外した)。
# 2026-12-28 feat/charts: 2334 → 2357(+23)。上の _INTERNAL の 5 モジュールの 18 と、fullseye_plot の入口以外の 5(Plot・pack・from_item・reasons_of・run_rules)。
# 2026-12-28 1.3.10: 2338(+4)。保存した FPFH の決まりの印と検査(arrayform の canonical_theta・fpfh_zero_bin・mark_fpfh・
# check_fpfh_conventions)。点群の計算の内部の補助で、op ではない。
# 2026-12-28 1.3.11 を合わせた木で数え直した値: 2404。小窓の部品・グラフの部品・CSV の読み方の部品と、1.3.10 の 4。
# 2026-12-28 「できること」とヒントを足した木で数え直した値: 2427(窓の部品だけ)。
# 2026-12-29 案内の関数 1(REV1311 の直し)を足した木で数え直した値: 2428。
# 2026-12-28 feat/charts-more: 2427 → 2435(+8)。fullseye_plot_more の入口で、窓と描画のモジュールが呼ぶ(build・again・possible・draw・at・rows_in・draw_selection・tell)。
# 2026-12-29 1.3.12 を合わせた木で数え直した値: 2428 → 2450(+22)。窓の部品だけで、fullseye_plot_more 8・fullseye_view_tour 7・
#   fullseye_view_ask 3・fullseye_view_guide 3(sentence・table・title)・fullseye_view_chart_draw 1(axis_fraction)。
# 2026-12-30 1.4.0: 2450 → 2451(+1)。examplefig.WorkLimit(例の計算量の上限。例が import examplefig で使う道具で、op ではない)。
# 2026-12-30 1.4.1: 2451 → 2465(+14)。STEP を読む内側の層 stepmesh 7・_stepmesh_spline 5 と、arrayform の byte_table・foreground_box。どれも op ではない。
# 2026-12-30 1.4.2: 2465 → 2470(+5)。command の fullseye search 1(cmd_search)と、窓の長い行を分ける部品 4(in_pieces・html_in_pieces・html_whole・mark_for)。どれも op ではない。
#   (1.4.3 の前の値) _HIDDEN_FUNCTIONS_TODAY = 2470
# 2026-12-31 1.4.3: 2470 → 2498(+28)。_studio_viewer3d の 15 本は studio からの移動(増減なし)。増えたのは内側の部品だけ:
#   operator_options 9(灰色・端・連結性の選択肢の検査)、backend_safe 7(注意の一覧と OpenCV 無しの道)、argcheck 5(断りの文)、
#   rank_window 5(中央値の速い核)、backends 1・lazy_optional 1(無い package の案内)。
#   使う人が警告を選ぶのに要る ImageSaveWarning は公開した(fullseye.ImageSaveWarning)。
#   (1.4.3 の値) _HIDDEN_FUNCTIONS_TODAY = 2498
# 1.4.4: 2498 → 2518(+20)。同じ中身の内側の補助 33 個を 1 つずつにまとめた分(074b84f24e): argcheck 14(引数の検査)、tilestat 5(画像の正規化など)、
#   backend_safe 1(shift_edge)。ほかの module が読むので _ が無い。どれも op ではない。1.4.4 の不具合直しで足した部品は全部 _ 始まり。
# 1.4.5: 2518 → 2520(+2)。Studio の検索と、領域の表の向きの欄が使う内側の補助 1 つずつ。
_HIDDEN_FUNCTIONS_TODAY = 2520


def _hidden_total():
    public = _public_names()
    total = 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for name in _shipped_modules():
            mod = _import_shipped(name)
            if mod is None:
                continue
            total += sum(1 for n in dir(mod)
                         if not n.startswith("_")
                         and callable(getattr(mod, n))
                         and getattr(getattr(mod, n), "__module__", "") == name
                         and n not in public)
    return total


def test_hidden_function_total_does_not_grow():
    """半分だけ見えているモジュールも含めた総数のラチェット。

    島の検査(上の 3 本)は「1 本も届かない」モジュールしか見ない。名前が
    1 つでも出ていると素通しになるので、総数でも押さえる。
    """
    requires_full_registry()
    now = _hidden_total()
    assert now <= _HIDDEN_FUNCTIONS_TODAY, (
        "公開経路から呼べない関数が %d -> %d に増えた。新しく足した関数は "
        "facade / 型つき台帳 / 2-D op のどれかに載せること。"
        % (_HIDDEN_FUNCTIONS_TODAY, now)
    )


def _why_not_an_island(name):
    """*name* が島でなくなった理由(どの関数が、どの公開経路の名前と重なったか・関数が無いか)を 1 行にする。"""
    mod = _import_shipped(name)
    if mod is None:
        return "%s: optional dependency missing" % name
    fns = sorted(n for n in dir(mod) if not n.startswith("_") and callable(getattr(mod, n))
                 and getattr(getattr(mod, n), "__module__", "") == name)
    if not fns:
        foreign = sorted((n, getattr(getattr(mod, n), "__module__", "")) for n in dir(mod)
                         if not n.startswith("_") and callable(getattr(mod, n)))
        return "%s: no function of its own (file %s; callables %s)" % (name, getattr(mod, "__file__", "?"), foreign[:20])
    import fullseye as fs
    import ops
    routes = {
        "fullseye": {n for n in dir(fs) if not n.startswith("_")},
        "fullseye.ledger": {n for n in dir(fs.ledger) if not n.startswith("_")},
        "ops.REGISTRY": {o.name for o in ops.REGISTRY},
    }
    reg = fs.vision._ensure()
    uops = reg._ops.values() if isinstance(reg._ops, dict) else reg._ops
    unified = {}
    for u in uops:
        if isinstance(u.module, str):
            unified.setdefault(u.module.rpartition(".")[2], []).append(u.module)
    hits = []
    for f in fns:
        where = [r for r, names in routes.items() if f in names]
        if f in unified:
            where.append("vision registry %s" % unified[f][:3])
        if where:
            hits.append("%s via %s" % (f, ", ".join(where)))
    return "%s: %s" % (name, "; ".join(hits) or "functions %s (route not found here)" % fns)


def test_internal_rows_are_still_islands():
    """_INTERNAL の行は「1 本も届かない島」であり続けること(届くようになったら行を消す)。

    2026-10-02: unified registry を公開経路に数えたら 17 行が島でなくなったが、下の検査は
    skip するだけで誰も掃除を要求していなかった(skip の文言は存在しない検査を指していた)。
    """
    requires_full_registry()
    now = _invisible_counts()
    stale = sorted(n for n in _INTERNAL if n not in now)
    assert not stale, (
        "公開経路から届くようになったのに _INTERNAL に残っている: " + ", ".join(stale)
        + "  —— この表から行を消すこと。\n  " + "\n  ".join(_why_not_an_island(n) for n in stale)
    )


@pytest.mark.parametrize("name", sorted(_LEDGER))
def test_invisible_function_count_does_not_grow(name):
    """既に隠れている場所へ関数を足さないこと —— いちばん起きやすい事故。"""
    requires_full_registry()
    now = _invisible_counts().get(name)
    if now is None:
        pytest.skip("%s は届くようになった(別の検査が台帳の掃除を要求する)" % name)
    assert now <= _LEDGER[name], (
        "%s の不可視な関数が %d -> %d に増えた。公開経路に出すか、"
        "意図して内部に置くなら台帳の数字を更新すること。" % (name, _LEDGER[name], now)
    )
