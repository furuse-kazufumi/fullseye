# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""opdocs — single-source-of-truth operator documentation (Markdown) + derived help.

The Markdown under ``docs/ops/`` is the **source of truth** for operator docs: one
note per operator (``docs/ops/<dim>/<category>/<op>.md``), a hand/agent-authored
family usage guide per op-family (``docs/ops/2d/guides/<family>.md``, math は
``docs/ops/math/guides/``), and an **auto-generated** table of contents that simply
walks the folder hierarchy. Studio's per-op HTML help (``studio_assets/op_help/``)
is produced by **bulk-converting** that Markdown — never authored twice. The same
Markdown tree is shaped as an AI-usage corpus (file-per-note) so an assistant can
grasp *how to use* each op.

Dimensions: ``2d`` (ops.REGISTRY), ``3d`` (ops3d.OPS3D), ``math`` (opsmath.OPSMATH)
and ``optics`` (opsoptics.OPSOPTICS). The two *ledger* dimensions share one code
path (:data:`LEDGER_DIMS`): notes land in ``docs/ops/<dim>/<category>/<op>.md``
and help pages in ``op_help/<dim>/``, namespaced like 3-D.

Subcommands (all idempotent; safe to re-run)::

    py -3.11 tools/opdocs.py md      # (re)write per-op Markdown notes (deterministic)
    py -3.11 tools/opdocs.py toc     # (re)write INDEX.md files by walking the tree
    py -3.11 tools/opdocs.py html    # bulk-convert 2-D Markdown -> Studio HTML help
    py -3.11 tools/opdocs.py coverage  # docs/i18n/help_coverage.json (ratchet; refuses to regress)
    py -3.11 tools/opdocs.py all     # md + toc + html + coverage

Per-op notes and every INDEX.md are **generated** — do not hand-edit (a drift test
regenerates and diffs). The guides under ``docs/ops/<dim>/guides/`` are authored and
are NOT overwritten by ``md``. They come in two kinds (see :func:`knowledge_guides`):

* **family guide** — filename equals the family name; linked from every op note of
  that family.
* **knowledge guide** — cross-cutting background (colorimetry, depth sensors,
  measurement uncertainty, dataset conventions …); linked from the op notes named by
  its ``applies_to`` frontmatter (``<dim>`` or ``<dim>/<category>``).
"""
from __future__ import annotations

import functools
import glob
import hashlib
import html as _html
import inspect
import json
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "tools"))


DOCS = os.path.join(_ROOT, "docs", "ops")
HELP_ROOT = os.path.join(_ROOT, "studio_assets", "op_help")
_GEN_MARK = "<!-- opdocs:generated — do not edit; source of truth is docs/ops/*.md (tools/opdocs.py html) -->"

_AMBER = "#f5a524"
_TEAL = "#17b8a6"
_MUTE = "#8b91a0"
_CODE = "#22d3bf"

#: Ledger dimensions — registries that describe their ops with a typed catalog
#: instead of a 2-D/3-D op table. They share one notes/TOC/HTML code path; each
#: gets its own ``docs/ops/<dim>/`` tree, ``op_help/<dim>/`` help dir, anchor
#: namespace (``op<dim>:`` / ``guide<dim>:``) and one authored family guide.
LEDGER_DIMS = {
    "fit": {"registry": "opsfit", "table": "OPSFIT",
            "module": "measure", "family": "geometric_fitting"},
    "math": {"registry": "opsmath", "table": "OPSMATH", "module": "mathops",
             "family": "math_metrology"},
    "optics": {"registry": "opsoptics", "table": "OPSOPTICS", "module": "optics",
               "family": "optics_imaging"},
    "lightfield": {"registry": "opslightfield", "table": "OPSLIGHTFIELD",
                   "module": "lightfield", "family": "lightfield_depth"},
    "photon": {"registry": "opsphoton", "table": "OPSPHOTON",
               "module": "photoncount", "family": "photon_timeresolved"},
    "specular": {"registry": "opsspecular", "table": "OPSSPECULAR",
                 "module": "specularity", "family": "specular_photometric"},
    "motionmag": {"registry": "opsmotionmag", "table": "OPSMOTIONMAG",
                  "module": "motionmag", "family": "motion_magnification"},
    "quat": {"registry": "opsquat", "table": "OPSQUAT",
             "module": "quatimage", "family": "quaternion_monogenic"},
    "rangedoppler": {"registry": "opsrangedoppler", "table": "OPSRANGEDOPPLER",
                     "module": "rangedoppler", "family": "fmcw_range_doppler"},
    "acoustics": {"registry": "opsacoustics", "table": "OPSACOUSTICS",
                  "module": "acoustics", "family": "acoustic_condition_monitoring"},
    "interferometry": {"registry": "opsinterferometry", "table": "OPSINTERFEROMETRY",
                       "module": "interferometry", "family": "coherence_scanning"},
    "flyvision": {"registry": "opsflyvision", "table": "OPSFLYVISION",
                  "module": "flyvision", "family": "fly_vision"},
    "spc": {"registry": "opsspc", "table": "OPSSPC",
            "module": "spc", "family": "statistical_process_control"},
    "pharma": {"registry": "opspharma", "table": "OPSPHARMA",
               "module": "vialops", "family": "pharmaceutical_vial_inspection"},
    "graph": {"registry": "opsgraph", "table": "OPSGRAPH",
              "module": "graphinv", "family": "graph_invariants"},
    "text": {"registry": "opstext", "table": "OPSTEXT",
             "module": "textregion", "family": "text_region"},
    "residue": {"registry": "opsresidue", "table": "OPSRESIDUE",
                "module": "residue", "family": "residue_crt"},
    "vx": {"registry": "opsvx", "table": "OPSVX",
           "module": "vxcore", "family": "openvx_ports"},
    "drive": {"registry": "opsdrive", "table": "OPSDRIVE",
              "module": "drivecourse", "family": "driving_school"},
    # --- 2026-09-02 に登録した族。ここに載っていなかったあいだ、これらの op は
    #     docs/ops に 1 枚もノートを持っていなかった(RAG コーパスから丸ごと
    #     欠けていた)。ガイドは未執筆で、リンクは実在するときだけ張られる。
    "tomography": {"registry": "opstomography", "table": "OPSTOMOGRAPHY",
                   "module": "tomography", "family": "computed_tomography"},
    "volcolor": {"registry": "opsvolcolor", "table": "OPSVOLCOLOR",
                 "module": "volcolor", "family": "volume_labelling"},
    "reprconv": {"registry": "opsreprconv", "table": "OPSREPRCONV",
                 "module": "reprconv", "family": "representation_conversion"},
    "fileio": {"registry": "opsfileio", "table": "OPSFILEIO",
               "module": "fileio", "family": "file_formats"},
    # 2026-12-25: 画面の窓に見せる op(show_image)。窓を持つのは fullseye_view*。
    "display": {"registry": "opsdisplay", "table": "OPSDISPLAY",
                "module": "fullseye_view", "family": "picture_window"},
    "cadmap": {"registry": "opscadmap", "table": "OPSCADMAP",
               "module": "cadmap", "family": "cad_surface_mapping"},
    # 2026-12-27: カメラの目で見た 2-D と 3-D の往復(名前は仮、opscamview.PROVISIONAL)。
    "camview": {"registry": "opscamview", "table": "OPSCAMVIEW",
                "module": "camview", "family": "camera_view"},
    "planeconv": {"registry": "opsplaneconv", "table": "OPSPLANECONV",
                  "module": "planeconv", "family": "plane_conversion"},
    "solidconv": {"registry": "opssolidconv", "table": "OPSSOLIDCONV",
                  "module": "solidconv", "family": "solid_conversion"},
    # 2026-12-27: 名前のある座標の間の姿勢(名前は仮、opsposetree.PROVISIONAL)。
    "posetree": {"registry": "opsposetree", "table": "OPSPOSETREE",
                 "module": "posetree", "family": "pose_frames"},
    "annotate": {"registry": "opsannotate", "table": "OPSANNOTATE",
                 "module": "annotate", "family": "figure_annotation"},
    "gfx2d": {"registry": "opsgfx2d", "table": "OPSGFX2D",
              "module": "gfx2d", "family": "game_graphics_2d"},
    # 2 モジュール台帳(illusion + perpetual)。ここの "module" は既定値で、
    # op ごとの module は台帳の info が持つ(ops1d が "dsp" を既定にするのと同じ)。
    "multivar": {"registry": "opsmultivar", "table": "OPSMULTIVAR",
                 "module": "doe", "family": "design_of_experiments"},
    "simcal": {"registry": "opssimcal", "table": "OPSSIMCAL",
               "module": "simcal", "family": "sim_to_real_calibration"},
    "converge": {"registry": "opsconverge", "table": "OPSCONVERGE",
                 "module": "converge", "family": "convergent_computation"},
    "codematch": {"registry": "opscodematch", "table": "OPSCODEMATCH",
                  "module": "codematch", "family": "robust_code_matching"},
    # 2026-10-23(実装は 2026-09-15): AOI の前段(照明の落ちを戻す / 基準画像へ合わせる /
    # タイルごとの量を地図にする)。新しい型語彙は 1 つも作らない(既存の image2d と table)。
    "aoi": {"registry": "opsaoi", "table": "OPSAOI",
            "module": "aoi", "family": "aoi_frontend"},
    # 2026-11-03: 照合と位置合わせ。2 モジュール台帳(featmatch + intensityreg)、"module" は既定値で
    # op ごとの module は台帳の info が持つ。新しい型語彙は作らない(image2d / table / flow2d)。
    "matchreg": {"registry": "opsmatchreg", "table": "OPSMATCHREG",
                 "module": "featmatch", "family": "matching_registration"},
    # 2026-10-23: カメラ校正・平面写像・対応点からの変換推定。実装(calib / caltab /
    # fit_transform)は 2026-08 から在り tests も 30 本超あったのに、**台帳が無いので
    # docs/ops にノートが 1 枚も無く**、RAG コーパスからも op_find からも欠けていた。
    # 新しい型語彙は作らない(points / pose / matrix / table / contour / image2d)。
    "calib": {"registry": "opscalib", "table": "OPSCALIB",
              "module": "calib", "family": "camera_calibration"},
    # 2026-11-03: 光学式 3D センサの(仮想)受入試験。比較相手の誰も op を持たない手順を、実機の点群にも
    # シミュレーションのセンサにも同じ評価 op で掛ける。新しい型語彙は作らない(points / table)。
    "acceptance": {"registry": "opsacceptance", "table": "OPSACCEPTANCE",
                   "module": "acceptance3d", "family": "optical_3d_acceptance"},
    # 2026-11-03: 記号の読み取り。1-D は decode_barcode が棒を数えるだけ、2-D コードと
    # 印字品質の等級は全層ゼロ、OCR は文字領域だけだった(監査 completeness_audit_2026_11_03)。
    # 新しい型語彙は作らない(table / image2d / signal / matrix / scalar)。
    "symbol": {"registry": "opssymbol", "table": "OPSSYMBOL",
               "module": "barcode1d", "family": "symbol_reading"},
    # 2026-11-02: 工業用ビジョンの定番の演算。新語なし。
    "mv": {"registry": "opsmv", "table": "OPSMV",
           "module": "mvimage", "family": "machine_vision_classics"},
    "generative": {"registry": "opsgenerative", "table": "OPSGENERATIVE",
                   "module": "perpetual", "family": "generative_art"},
    "imgmetrics": {"registry": "opsimgmetrics", "table": "OPSIMGMETRICS",
                   "module": "imgmetrics", "family": "image_difference_metrics"},
    # ★2026-09-08: ops1d(dsp 16 + funct1d 23)は登録済みなのに **docs/ops に
    #   1 枚もノートを持っていなかった** —— OP_CATALOG には出るのに、op ごとの
    #   ノート(型契約・罠・関連 op)が無いので RAG コーパスから丸ごと欠けていた。
    #   `poc_web_roll_periodicity` が dsp に 2 本足したときに気づいた。
    "oned": {"registry": "ops1d", "table": "OPS1D", "module": "dsp",
             "family": "signal_1d"},
    "colortransport": {"registry": "opscolortransport", "table": "OPSCOLORTRANSPORT",
                       "module": "colortransport", "family": "optimal_transport"},
    "imgforensics": {"registry": "opsimgforensics", "table": "OPSIMGFORENSICS",
                     "module": "imgforensics", "family": "image_forensics"},
    "astrostack": {"registry": "opsastrostack", "table": "OPSASTROSTACK",
                   "module": "astrostack", "family": "astro_stacking"},
    # 2026-09-03: ストリーミング動画処理(リング/状態つき op/パイプライン)
    "videostream": {"registry": "opsvideostream", "table": "OPSVIDEOSTREAM",
                    "module": "videostream", "family": "video_streaming"},
    # 2026-09-06: 断面形状(profile)の計測。輪郭 op は 97 個あったが、
    # 「断面として測る」層(厚み分布・キャンバー・前縁半径・輪郭同士の偏差)が
    # 空いていた。新しい型語彙は 1 つも作らない(既存の pairs)。
    "profile": {"registry": "opsprofile", "table": "OPSPROFILE",
                "module": "profileops", "family": "profile_metrology"},
    # 2026-09-06: 形態統計。形を**群**で比べる層(Procrustes / GPA / 形態 PCA /
    # 左右対称性 / 符号つき面距離)が空いていた。新語は shapeset と shapemodel。
    "shapestat": {"registry": "opsshapestat", "table": "OPSSHAPESTAT",
                  "module": "shapestats", "family": "shape_statistics"},
    # 2026-09-06: 測定線・測定モデルによるサブピクセル計測。**実装も動作も
    # 問題なかったのに公開経路 0/14 だった 2 モジュール**を、PoC で実地評価
    # (14/14 動作・ゼロ点比 41 倍)してから載せた。新語は measurehandle と
    # metrologymodel の 2 つ。
    "measure1d": {"registry": "opsmeasure1d", "table": "OPSMEASURE1D",
                  "module": "measuring1d", "family": "subpixel_measuring"},
    # 2026-09-06: 表面粗さ。PoC が「粗さパラメータの op が 1 つも無い」と実測つきで
    # 報告して新設。新語は 1 つも作らない(高さ場は既存の depth)。
    "roughness": {"registry": "opsroughness", "table": "OPSROUGHNESS",
                  "module": "roughness", "family": "surface_roughness"},
    # 2026-09-06: 2-D の形を記述して写す(EFD + ランドマークワープ)。**実装も
    # テストも揃っていたのに公開経路のどこからも届いていなかった 2 モジュール**を
    # 台帳に載せた回。新語は efdmodel の 1 つだけ。
    "shape2d": {"registry": "opsshape2d", "table": "OPSSHAPE2D",
                "module": "fourierdesc", "family": "shape_description_2d"},
    # 2026-09-06: PIV(画像対 → 密な変位)。新語 flow2d を 1 つだけ持ち込む。
    "piv": {"registry": "opspiv", "table": "OPSPIV",
            "module": "pivops", "family": "piv_displacement"},
    "blob": {"registry": "opsblob", "table": "OPSBLOB",
             "module": "blob2d", "family": "blob_analysis"},
    # 2026-09-06: 数値標高モデルの解析。DEM は深度画像そのものなので新しい
    # 依存は無く、入力は既存の `depth` 種をそのまま使う。
    "dem": {"registry": "opsdem", "table": "OPSDEM",
            "module": "demops", "family": "dem_terrain_analysis"},
    # 2026-09-20: 結合グラフ(connectome)解析。閉形式のグラフ統計 + 次数保存の
    # 帰無モデル + reservoir 計算 + Studio で見られる出口。新語は conn_graph と
    # synapse_table の 2 つ(理由は opsconngraph.py の docstring)。
    "conngraph": {"registry": "opsconngraph", "table": "OPSCONNGRAPH",
                  "module": "conngraph", "family": "conngraph"},
    # 2026-09-21: EM 連結体校正の古典 CV セカンドオピニオン(融合 = 内部の膜の弦、分断 = 膜の無い
    # 境界、人工誤りとホールドアウト評価)。新語は無し(labels2d / image2d / table / signal)。
    "emproof": {"registry": "opsemproof", "table": "OPSEMPROOF",
                "module": "emproof", "family": "emproof"},
    # 2026-09-21: 動画を空間×時間の立方体として見る(Video Summagator、CHI 2012 の再実装)。新語なし。
    "videocube": {"registry": "opsvideocube", "table": "OPSVIDEOCUBE",
                  "module": "videocube", "family": "videocube"},
    # 2026-09-21: 生きている組織の 3D+t を古典手法だけで短い 3D 動画像に。新語 volseq (T, Z, Y, X)。
    "live4d": {"registry": "opslive4d", "table": "OPSLIVE4D",
               "module": "live4d", "family": "live4d"},
    # 2026-09-21: 3D プリンタのデータ(G-code / 3MF / スライス / 層画像の検査)。新語なし。
    "printpath": {"registry": "opsprintpath", "table": "OPSPRINTPATH",
                  "module": "printpath", "family": "printpath"},
    # 2026-09-21: 位置既知の固定カメラの向きを写真から(太陽位置の閉形式 + DEM スカイライン照合)。
    # 新語なし(signal / depth / image2d / keypoints / table)。
    "geocam": {"registry": "opsgeocam", "table": "OPSGEOCAM",
               "module": "geocam", "family": "geocam"},
    # 2026-09-24: LLM に至る系譜の芯。恒等式が立つものだけ(注意の 3 段 / タイル /
    # 線形 / GQA / RoPE / RMSNorm / KV Cache)。新語 tokens (T,d) と attnmap (T,S)。
    "llmcore": {"registry": "opsllmcore", "table": "OPSLLMCORE",
                "module": "llmcore", "family": "llmcore"},
    # 2026-10-02: HALCON Segmentation 章の 9 op(segmentation.py)。facade からは届いて
    #   いたが台帳に無く、ノート 0 枚・連鎖ファザー未到達・op_run 不可だった。
    #   新語なし(image2d / images / mask / labels2d / matrix / table / signal)。
    "segmentation": {"registry": "opssegmentation", "table": "OPSSEGMENTATION",
                     "module": "segmentation", "family": "halcon_segmentation"},
}


def families_without_a_guide(recs):
    """ガイドが未執筆の族を数える —— **黙って消えないように**生成時に報告する。

    ノートのガイド節は実在するときだけ張るので、未執筆でもリンク切れは出ない。
    その代わり「書かれていない」ことが見えなくなるので、ここで数えて出す。
    """
    missing = {}
    for r in recs:
        fam = r.get("family")
        if not fam:
            continue
        dim = r["dim"]
        gp = os.path.join(DOCS, dim if dim in LEDGER_DIMS else "2d", "guides", fam + ".md")
        if not os.path.exists(gp):
            missing.setdefault(fam, 0)
            missing[fam] += 1
    return dict(sorted(missing.items()))

#: ガイドは二種ある。**族ガイド**はファイル名が族名と一致し(:data:`LEDGER_DIMS`
#: の ``family`` / 2-D は ``gallery2d_*``)、その族の全 op ノートから自動でリンク
#: される。**背景知識ガイド**は族に属さない横断的な教材(測色、深度センサ、計測の
#: 不確かさ、データセット規約 …)で、frontmatter の ``applies_to`` に書いた
#: ``<dim>`` または ``<dim>/<category>`` の op ノートからリンクされる。
#:
#: 置き場所(どの ``<dim>/guides/`` に置くか)は**分類であって配線ではない** ――
#: 例えばデータセット規約は ``annotate/guides/`` に置きつつ、生成側の op がいる
#: ``optics/scene`` からも辿れる。この分離が無かったあいだ、知識ガイドは INDEX に
#: しか出ず、**op から辿る経路が一本も無かった**(2026-09-05 に発見)。
_KNOWLEDGE_GUIDES = None

#: 訳のファイル ``<name>.<lang>.md`` の接尾辞(:data:`LANGS` と同じ言語コード)。
#: ★2026-11-06(1.0.0 の文書の門): 知識ガイドの訳を原文の横に置くと、``*/guides/*.md`` の
#: glob が訳を**別のガイドとして**数えていた(17 本 → 51 本。訳は front matter に原文の
#: ``guide:`` / ``applies_to`` を写すので、op の頁に同じガイドが 3 回並ぶ)。訳は原文に紐付けて扱う。
_TRANSLATION_STEM = re.compile(r"\.(ja|en|zh|tw|ko|de|hi)$")


def translation_lang(path):
    """``<name>.<lang>.md`` なら ``lang``、原文(``<name>.md``)なら ``None``。"""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = _TRANSLATION_STEM.search(stem)
    return m.group(1) if m else None


def guide_translations(path):
    """原文ガイド ``path`` の横に**実在する**訳 ``{lang: path}``(:data:`LANGS` の順、``ja`` は除く)。"""
    base = os.path.splitext(path)[0]
    return {c: base + ".%s.md" % c for c in LANGS
            if c != "ja" and os.path.exists(base + ".%s.md" % c)}


def _lf_sha256(path):
    """改行を LF に正規化した UTF-8 のバイト列の SHA-256(訳の ``source_sha256`` と同じ作り方)。"""
    with open(path, "rb") as f:
        data = f.read().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()


def fresh_guide_translation(path, lang):
    """原文ガイド ``path`` の ``lang`` 訳の本文。無い・``lang`` が違う・``source_sha256`` が原文の
    今の中身と合わない(= 原文が直されて訳が古い)ときは ``None``(古い訳は出さない ——
    :func:`op_summary` の指紋と同じ規約)。構造の照合は ``tools/i18n_guide_check.py`` が門で見る。"""
    tp = guide_translations(path).get(lang)
    if not tp:
        return None
    front = _guide_front(tp)
    if front.get("lang") != lang or front.get("source_sha256") != _lf_sha256(path):
        return None
    with open(tp, encoding="utf-8") as f:
        return f.read()


def _guide_files(pattern):
    """``glob(pattern)`` から訳のファイルを除いた原文のガイドだけ。"""
    return [g for g in glob.glob(pattern) if not translation_lang(g)]


def _guide_front(path):
    """ガイド md の frontmatter を最小限だけ読む(YAML 依存を持たない)。"""
    front = {}
    try:
        with open(path, encoding="utf-8") as f:
            if f.readline().strip() != "---":
                return front
            for line in f:
                if line.strip() == "---":
                    break
                if ":" in line:
                    k, v = line.split(":", 1)
                    front[k.strip()] = v.strip()
    except OSError:
        pass
    return front


def _family_guide_stems():
    """族ガイドのファイル名(拡張子なし)の集合。"""
    stems = {m["family"] for m in LEDGER_DIMS.values()}
    stems |= {os.path.splitext(os.path.basename(p))[0]
              for p in _guide_files(os.path.join(DOCS, "2d", "guides", "gallery2d_*.md"))}
    return stems


def knowledge_guides():
    """背景知識ガイド一覧(族ガイドを除く全ガイド)。1 回だけ走査してキャッシュ。"""
    global _KNOWLEDGE_GUIDES
    if _KNOWLEDGE_GUIDES is None:
        fams = _family_guide_stems()
        out = []
        for g in sorted(_guide_files(os.path.join(DOCS, "*", "guides", "*.md")),
                       key=lambda q: q.replace(os.sep, "/")):  # OS で順が変わらない(scan_notes と同じ)
            stem = os.path.splitext(os.path.basename(g))[0]
            if stem in fams:
                continue
            front = _guide_front(g)
            spec = front.get("applies_to", "").strip()
            targets = () if spec == "none" else tuple(
                t.strip() for t in spec.split(",") if t.strip())
            # 題名の訳は frontmatter の ``title_<lang>``(本文は人の散文なので訳さない
            # が、op 頁の「背景知識ガイド」の一覧に並ぶ題名だけは読み手の言語で出す)。
            titles = {c: front["title_" + c] for c in LANGS
                      if c != "ja" and front.get("title_" + c)}
            out.append({"path": g, "stem": stem, "title": _md_title(g),
                        "titles": titles, "spec": spec, "applies_to": targets})
        _KNOWLEDGE_GUIDES = out
    return _KNOWLEDGE_GUIDES


def guide_title(g, lang="ja"):
    """知識ガイドの題名を ``lang`` で(訳が無ければ原文 —— :func:`T` と同じ規約)。"""
    return (g.get("titles") or {}).get(lang) or g["title"]


def guides_without_title_translation():
    """``title_<lang>`` が欠けている知識ガイド ``{stem: [lang, …]}``(生成時に報告)。"""
    out = {}
    for g in knowledge_guides():
        miss = [c for c in LANGS if c != "ja" and c not in (g.get("titles") or {})]
        if miss:
            out[g["stem"]] = miss
    return out


def _localize_guide_md(md, lang):
    """ガイド md の最初の ``# 題名`` を frontmatter の ``title_<lang>`` に差し替える。

    frontmatter に訳が無い言語・``ja`` は原文のまま返す。
    """
    if lang == "ja" or not md.lstrip().startswith("---"):
        return md
    head = md.lstrip().split("\n---", 1)[0]
    m = re.search(r"^title_%s:\s*(.+?)\s*$" % re.escape(lang), head, re.M)
    if not m:
        return md
    return re.sub(r"^# .*$", lambda _m: "# " + m.group(1), md, count=1, flags=re.M)


def guides_for(dim, category):
    """``(dim, category)`` の op ノートから張るべき背景知識ガイド。"""
    return [g for g in knowledge_guides()
            if dim in g["applies_to"] or f"{dim}/{category}" in g["applies_to"]]


def guides_not_wired():
    """``applies_to`` を書き忘れた = **どの op からも辿れない**知識ガイド。

    リンク切れは出ないが「書いたのに繋がっていない」は見えなくなるので、
    :func:`families_without_a_guide` と同じ理由でここで数えて生成時に出す。

    ``applies_to: none`` は**意図的に配線しない**宣言(op 台帳に載っていない
    ファサード専用のガイドなど、繋ぐ先がそもそも無いもの)で、報告しない。
    書き忘れと区別できるように、空欄ではなく明示させている。
    """
    return [g["stem"] for g in knowledge_guides() if not g["applies_to"] and g["spec"] != "none"]


def guides_with_unknown_targets():
    """``applies_to`` が実在しない ``<dim>`` / ``<dim>/<category>`` を指しているもの。

    綴り違いを黙って無視すると「配線したつもり」で終わるので、報告して落とす
    材料にする。
    """
    dims = {d for d in ("2d", "3d", *LEDGER_DIMS) if os.path.isdir(os.path.join(DOCS, d))}
    known = set(dims)
    for d in dims:
        known |= {f"{d}/{c}" for c in _walk_ops(d)}
    bad = {}
    for g in knowledge_guides():
        miss = [t for t in g["applies_to"] if t not in known]
        if miss:
            bad[g["stem"]] = miss
    return bad


_AUTHOR = "Kazufumi Furuse"
_LICENSE = "Apache-2.0"
_COPYRIGHT = f"© 2026 {_AUTHOR} — Fullseye operator documentation. Licensed under {_LICENSE}."


# ------------------------------------------------------------------ #
# i18n —— ヘルプの「枠」の対訳
# ------------------------------------------------------------------ #
#: 出力する言語。``ja`` が**原文**(ベース言語)で、残りは対訳表からの差し替え。
#: 半導体サプライチェーンの主要国を見て選んだ: 台湾(繁体字)・韓国・ドイツ。
#: 追加は :data:`I18N_PATH` に 1 列足すだけ ―― 生成器のコード変更は要らない。
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi")

#: 言語コード -> 自称表記(切替リンクに出す。英語名ではなく**その言語での名前**)。
LANG_NAMES = {"ja": "日本語", "en": "English", "zh": "简体中文",
              "tw": "繁體中文", "ko": "한국어", "de": "Deutsch"}

#: 標準の言語タグ(BCP 47)-> 上のコード。ファイル名を 2 文字でそろえたいので
#: 台湾は ``tw`` にしてあるが、``tw`` は本来 ISO 639-1 で Twi 語の記号なので、
#: OS/ブラウザのロケールから引くときはこの表を通す(``zh-Hant`` も同じ行き先)。
LANG_ALIASES = {"zh-tw": "tw", "zh-hant": "tw", "zh-hant-tw": "tw", "zh-hk": "tw",
                "zh-cn": "zh", "zh-hans": "zh", "ja-jp": "ja", "en-us": "en",
                "en-gb": "en", "ko-kr": "ko", "de-de": "de", "de-at": "de",
                "de-ch": "de"}


def normalize_lang(tag):
    """``zh-TW`` / ``zh-Hant`` のような標準タグを :data:`LANGS` のコードへ。

    未知のタグは主部分(``de-LU`` -> ``de``)で引き直し、それも無ければ ``en``。
    """
    t = (tag or "").strip().replace("_", "-").lower()
    if t in LANG_ALIASES:
        return LANG_ALIASES[t]
    if t in LANGS:
        return t
    head = t.split("-")[0]
    return head if head in LANGS else "en"

#: 枠の対訳表。**原文(日本語)がキー**で、値が言語コード -> 訳。studio.py の
#: :func:`tr` と同じ規約(ベース言語をキーにする)なので、翻訳者はキーを発明せずに
#: 済み、原文を変えれば「訳が古い」ことが未訳として即座に見える。
I18N_PATH = os.path.join(_ROOT, "docs", "i18n", "opdocs.json")

#: op 要約(docstring 1 行目)の対訳表。こちらは原文が長く数も多いので
#: ``<dim>/<op>`` をキーにし、原文の指紋 ``fp`` を併記する。**指紋が合わない訳は
#: 出さない**(原文が変わったのに訳が古いまま、が一番たちが悪い ――
#: :func:`op_summary_stale` が数える)。
SUMMARY_I18N_PATH = os.path.join(_ROOT, "docs", "i18n", "op_summary.json")
#: op の詳細説明(要約の後の段落)の対訳表。要約と同じく原文の指紋つきで、原文が変わった訳は出さない(2026-10-07)。
REST_I18N_PATH = os.path.join(_ROOT, "docs", "i18n", "op_rest.json")

_I18N = None
_SUMMARY_I18N = None
_REST_I18N = None

#: :func:`T` が実際に引いた原文。対訳表の**過不足**をテストで突き合わせるための実測。
SEEN_STRINGS = set()


def _load_json(path, key):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get(key, {}) or {}
    except Exception:                                    # noqa: BLE001 — 訳が無くても原文で出す
        return {}


def _i18n():
    global _I18N
    if _I18N is None:
        _I18N = _load_json(I18N_PATH, "strings")
    return _I18N


def summary_i18n():
    global _SUMMARY_I18N
    if _SUMMARY_I18N is None:
        _SUMMARY_I18N = _load_json(SUMMARY_I18N_PATH, "summaries")
    return _SUMMARY_I18N


def rest_i18n():
    global _REST_I18N
    if _REST_I18N is None:
        _REST_I18N = _load_json(REST_I18N_PATH, "bodies")
    return _REST_I18N


def T(s, lang="ja"):
    """生成文書の固定文言を ``lang`` へ。**原文(日本語)がキー**。

    未訳・未知の言語は**原文のまま**返す(壊れた訳より原文 —— studio.py の
    :func:`tr` と同じ規約)。黙って原文に落ちると「訳したつもり」になるので、
    引いた原文は :data:`SEEN_STRINGS` に記録し、テストが表と突き合わせる。
    """
    SEEN_STRINGS.add(s)
    if lang == "ja" or not s:
        return s
    return (_i18n().get(s) or {}).get(lang) or s


def fingerprint(text: str) -> str:
    """原文の指紋(先頭 12 桁)。訳が原文に追随しているかの判定にだけ使う。"""
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:12]


_CJK = re.compile(r"[぀-ヿ㐀-鿿＀-￯]")


def has_japanese(text) -> bool:
    """かな・漢字・全角記号を含むか(= 英語話者がそのままでは読めない散文か)。"""
    return bool(_CJK.search(text or ""))


def summary_and_rest(doc):
    """docstring を **先頭段落** と残りに割る。``(summary, rest)``。

    以前は「先頭の 1 行」を要約にしていたが、折り返した docstring では
    935 本のうち **35 本が文の途中で切れていた**(``…enclosed by a contour, from``)。
    切れた断片は訳しようがなく、訳してもそこだけ意味が通らない。段落で切っても
    総量はほぼ変わらない(実測 51,975 → 52,577 字)ので、段落を単位にする。
    """
    doc = (doc or "").strip()
    if not doc:
        return "", ""
    head, _, tail = doc.partition("\n\n")
    return " ".join(l.strip() for l in head.strip().split("\n")), tail.strip()


def not_in_language(text, lang) -> bool:
    """``text`` が読み手の言語で書かれて**いない**か(断り書きを出すかの判定)。

    原文は日本語か英語のどちらかしかないので、``zh`` / ``tw`` / ``ko`` / ``de``
    の読者にとっては常に別言語。``ja`` と ``en`` だけ中身を見て決める。
    """
    if lang == "ja":
        return not has_japanese(text)
    if lang == "en":
        return has_japanese(text)
    return True


def op_summary(rec, lang):
    """op 要約(先頭段落)の訳。``(text, in_readers_language)``。

    docstring は**もともと英語のものが混じっている**(要約 935 本のうち **349 本**)。
    それを英語の読者に出すとき「まだ訳がありません」と断るのは嘘なので、日本語を
    含まない原文は英語版では**訳済みとして扱う**(英語がこのリポジトリのベース言語)。

    ★逆向きも同じで、**``ja`` も翻訳先の 1 つ**である。原文が英語の 349 本は、
    日本語のヘルプを開いても英語のままだった —— 「原文だから ja は常に OK」と
    数えていたのが誤りで、実測の内訳は ja 586 / en 373 / 他 各 50(2026-09-05)。
    原文が日本語のときだけ ``ja`` は素通しにする。
    """
    src = summary_and_rest(rec.get("doc"))[0]
    if not src:
        return src, True
    if lang == "ja" and has_japanese(src):
        return src, True                                 # もともと日本語 —— 訳す物が無い
    if lang == "en" and not has_japanese(src):
        return src, True                                 # もともと英語 —— 訳す物が無い
    ent = summary_i18n().get("%s/%s" % (rec["dim"], rec["name"])) or {}
    if ent.get("fp") != fingerprint(src):
        return src, False                                # 原文が変わった → 古い訳は出さない
    tr = (ent.get(lang) or "").strip()
    return (tr, True) if tr else (src, False)


def op_rest(rec, lang):
    """op の詳細説明(要約の後の段落)の訳。``(text, in_readers_language)``。

    規約は :func:`op_summary` と同じ: 読み手の言語で書かれた原文は素通し、表は原文の指紋が
    一致するときだけ使う(原文が変わった古い訳は出さず、原文と「原文のままです」の断りに戻る)。
    """
    src = summary_and_rest(rec.get("doc"))[1]
    if not src:
        return src, True
    if not not_in_language(src, lang):
        return src, True
    ent = rest_i18n().get("%s/%s" % (rec["dim"], rec["name"])) or {}
    if ent.get("fp") != fingerprint(src):
        return src, False
    tr = (ent.get(lang) or "").strip()
    return (tr, True) if tr else (src, False)


def op_summary_stale():
    """指紋が現行の原文と合わない要約訳のキー(= 出せない訳)を列挙する。"""
    recs, _, _, _ = _records()
    live = {"%s/%s" % (r["dim"], r["name"]):
            fingerprint(summary_and_rest(r.get("doc"))[0])
            for r in recs if (r.get("doc") or "").strip()}
    bad = []
    for k, ent in summary_i18n().items():
        if live.get(k) != ent.get("fp"):
            bad.append(k)
    return sorted(bad)

def op_rest_stale():
    """指紋が現行の詳細説明と合わない本文訳のキー(= 出せない訳)を列挙する。"""
    recs, _, _, _ = _records()
    live = {"%s/%s" % (r["dim"], r["name"]):
            fingerprint(summary_and_rest(r.get("doc"))[1])
            for r in recs if summary_and_rest(r.get("doc"))[1]}
    return sorted(k for k, ent in rest_i18n().items() if live.get(k) != ent.get("fp"))

# ------------------------------------------------------------------ #
# registry access
# ------------------------------------------------------------------ #

def _lib_version() -> str:
    try:
        import fullseye
        return getattr(fullseye, "__version__", "0")
    except Exception:
        return "0"


_VERSION = _lib_version()


def _registry_fingerprint(recs) -> str:
    """Deterministic sha256 over op metadata — connects docs to the exact op set."""
    import hashlib
    payload = "\n".join(
        f"{r['dim']}|{r['name']}|{r['category']}|{r['in']}|{r['out']}|{r['halcon']}"
        for r in sorted(recs, key=lambda r: (r["dim"], r["name"])))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _catslug(cat: str) -> str:
    """Filesystem-safe category folder name (categories may contain '/' or '-')."""
    return re.sub(r"[^0-9a-zA-Z]+", "_", cat).strip("_").lower() or "misc"


def _family_map(idx2d):
    """2-D op -> primary family (a gallery2d_* example id), and family -> [ops].

    Families are the coverage galleries (``examples/gallery2d_*.py``); each op is
    assigned to the gallery that exercises it (deterministic tie-break: the gallery
    covering the fewest ops, i.e. the most specific, then lexicographic)."""
    fam_ops = {}
    for op, exs in idx2d.items():
        for e in exs:
            if e.startswith("gallery2d_"):
                fam_ops.setdefault(e, set()).add(op)
    size = {f: len(o) for f, o in fam_ops.items()}
    op_fam = {}
    for op, exs in idx2d.items():
        fams = sorted((e for e in exs if e.startswith("gallery2d_")),
                      key=lambda e: (size.get(e, 1 << 30), e))
        if fams:
            op_fam[op] = fams[0]
    return op_fam, fam_ops


#: 台帳経由(``fs.ledger.<名>`` / ``<族>.call``)は**宣言 out 型の値だけ**を返す。
#: 本体が ``(labels, n)`` のような補助情報つきタプルを返す op では、2 番目以降が
#: 落ちる —— 落ちること自体は設計(型忠実な連鎖のため。``fullseye._LedgerNamespace``
#: に ``.raw`` の逃げ道がある)だが、**op ごとのノートには一度も書かれていなかった**。
#: 2026-09-07 の 3-D PoC バッチで ``gicp`` / ``grid_coords`` / ``voxel_to_mesh`` の
#: 3 本を「台帳が値を落とすバグ」として別々に報告してきたのが発端 —— 3 人が独立に
#: 同じ石につまずいたのは、道具ではなく**説明が無いこと**のほうの問題。85 op(12 族)。
_ADAPTER_ENTRY = re.compile(r'^\s*"(?P<name>\w+)"\s*:(?P<body>.*)$')


def result_adapter_hints():
    """``op 名 -> (族モジュール名, 表に書かれている一言 or "")``。

    一言は ``RESULT_ADAPTERS`` の同じ行に付いている行末コメント(``# (labels, n)``
    のような「本体が何を返すか」の実測メモ)。**推測はしない** —— コメントが無ければ
    空文字にして、ノートには型だけの一般形を出す。
    """
    import importlib
    import inspect as _inspect

    import opassist
    hints = {}
    mods = [("ops3d", "OPS3D")] + list(opassist._LEDGERS)
    for mod_name, _table in mods:
        try:
            mod = importlib.import_module(mod_name)
        except Exception:                                # noqa: BLE001 — 任意依存の族
            continue
        adapters = getattr(mod, "RESULT_ADAPTERS", None)
        if not adapters:
            continue
        try:
            src = _inspect.getsource(mod).splitlines()
        except (OSError, TypeError):
            src = []
        note = {}
        for line in src:
            m = _ADAPTER_ENTRY.match(line)
            if m and m.group("name") in adapters and m.group("name") not in note:
                body = m.group("body")
                _c = body.split("#", 1)[1].strip() if "#" in body else ""
                note[m.group("name")] = " ".join(_c.split())
        for name in adapters:
            # キーは (台帳の registry モジュール, op 名)。名前だけを鍵にすると
            # 族をまたぐ同名(``gaussians_to_voxel`` が ops3d と opsreprconv に
            # ある)で取り違える。
            hints[(mod_name, name)] = note.get(name, "")
    return hints


_PSEUDOLINK = re.compile(r"\]\((?P<t>[^)\n]*)\)")


#: 端の規約の**実測結果**(`tools/impl2/border_probe.py` の出力)。
#: 近傍窓を使う op の 93% がこの規約を書いていなかった —— そして端の規約は答えを
#: 値域の 2 割動かす(`impl2/FINDINGS.md`)。**推測では書かない**ので、測って
#: 確定したものだけをここから差し込む。判定できなかった op には何も足さない。
#: image->image と region->region の 2 本。region 側は入力が二値マスクなので探針が違う。
#: **型ごとに 3 本**。image->region(しきい値・領域抽出)の 83 本は 2026-09-16 まで
#: 測っていなかった —— 台帳を足しても**ここに繋がなければノートには出ない**。
_BORDER_JSONS = (os.path.join(_ROOT, "docs", "op_border.json"),
                 os.path.join(_ROOT, "docs", "op_border_region.json"),
                 os.path.join(_ROOT, "docs", "op_border_region_out.json"))
_BORDER_JSON = _BORDER_JSONS[0]
_BORDER_JA = {
    "constant0": "画像の外側は背景(0)とみなす",
    "edge": "端の画素を複製する(最近傍)",
    "reflect": "端画素を重複させずに折り返す (d c b | a b c d、OpenCV の ``BORDER_REFLECT_101``)",
    "symmetric": "端画素を重複させて折り返す (d c b a | a b c d、scipy の既定 ``reflect``)",
    "wrap": "反対側へ巻き付ける(周期)",
}
_BORDER_CACHE = None


def _border_map() -> dict:
    global _BORDER_CACHE
    if _BORDER_CACHE is None:
        _BORDER_CACHE = {}
        for _path in _BORDER_JSONS:
            if not os.path.exists(_path):
                continue
            with open(_path, encoding="utf-8") as _f:
                _rows = json.load(_f)
            for r in _rows:
                if r.get("status") == "determined" and r.get("border") in _BORDER_JA:
                    _BORDER_CACHE[r["op"]] = r["border"]
    return _BORDER_CACHE


#: つまみの**実測結果**(`tools/impl2/knob_probe.py` の出力)。
#: 「``a`` が窓を 3,5,7,9 に振る」と書いてあっても**どこで切り替わるか**は書かれて
#: いないことが多く、``a`` が実測で効かないのにそう書いていない op もあった。
#: 測った事実だけを、**ノートが黙っている場合に限って**差し込む。
#: **画像ごとの正規化**の実測(`tools/impl2/norm_probe.py`)。
#: 出力の最大が常にちょうど 1.0 で、かつ入力を定数倍しても出力が変わらない op は、
#: その画像の最大値で割っている。**値が画像間で比較できない**という、測る道具に
#: とって致命的になりうる性質なのに、実測した 89 本のうち **1 本も書いていなかった**。
_NORM_JSON = os.path.join(_ROOT, "docs", "op_normalisation.json")
_NORM_CACHE = None
_SAYS_PER_IMAGE = re.compile(r"画像ごと|各画像|最大値で割|max で割|フレームごと|画像内の最大")


def _norm_set() -> set:
    global _NORM_CACHE
    if _NORM_CACHE is None:
        _NORM_CACHE = set()
        if os.path.exists(_NORM_JSON):
            with open(_NORM_JSON, encoding="utf-8") as _f:
                for r in json.load(_f):
                    if r.get("per_image_normalised"):
                        _NORM_CACHE.add(r["op"])
    return _NORM_CACHE


def _fact_normalisation(name: str, doc: str):
    """画像ごとの正規化。**測る道具では、これを黙っていると誤用される**。"""
    if name not in _norm_set() or (doc and _SAYS_PER_IMAGE.search(doc)):
        return None
    return ("**値の比較可能性(実測)**: 出力を**その画像の最大値で正規化**している"
            "(出力の最大が常に 1.0、入力を定数倍しても出力が変わらない)。したがって"
            "**画像をまたいで値を比較できない** —— 同じ強さの特徴でも、その画像の中で"
            "最も強い特徴が何かによって値が変わる。弱い特徴しか無い画像では雑音が 1.0 まで"
            "持ち上がる。画像間で比べたいときは、共通の基準で割り直すこと。", {})


#: **内部で 8 bit に落としている op** の実測(`tools/impl2/quant_probe.py`)。
#: 出力が k/255 の格子にぴったり載り、かつその格子を 20 段以上使っている op は、
#: 途中で uint8 に量子化している。利用者は float64 の画像を渡すので**渡した精度が
#: そのまま出てくると思う**が、実際には 255 段に潰れる —— 16-bit カメラの階調は
#: 意味を失い、1/255 より小さい差しか無い欠陥は消える。実測した 29 本のうち
#: **21 本(72%)が黙っていた**。
#: **何も写っていないフレームを入れたときの答え**の実測(`tools/impl2/blank_probe.py`)。
#: 一様な画像は、検査の現場では日常的に来る(照明が飛んだ・遮られた・被写体が無い)。
#: そこで op が何を返すかは書かれていないことが多く、実測すると**族の中で割れていた**
#: —— `auto_threshold` は「全部背景」、`cv_otsu` は「全部前景」を返す。461 本を測って
#: 一定の答えを返す 168 本のうち **166 本(99%)が黙っていた**。
#: 全部前景になる op は「空フレーム = 欠陥 100%」と読まれるので、特に強く書く。
_BLANK_JSON = os.path.join(_ROOT, "docs", "op_blank_frame.json")
_BLANK_CACHE = None
_SAYS_BLANK = re.compile(r"一様な画像|定数画像|何も写っていない|空フレーム|全体が平坦")


def _blank_map() -> dict:
    global _BLANK_CACHE
    if _BLANK_CACHE is None:
        _BLANK_CACHE = {}
        if os.path.exists(_BLANK_JSON):
            with open(_BLANK_JSON, encoding="utf-8") as _f:
                for r in json.load(_f):
                    # Publish only uniform binary runs confirmed at both sizes.
                    # 両方の画像寸法で確認した一様な二値出力の区間だけ載せる。
                    if r.get("binary_runs"):
                        _BLANK_CACHE[r["op"]] = r
    return _BLANK_CACHE


def _fact_blank_frame(name: str, doc: str):
    """何も写っていないフレームでの答え。**現場で必ず来る入力**である。"""
    row = _blank_map().get(name)
    if row is None or (doc and _SAYS_BLANK.search(doc)):
        return None
    runs = [f"`{lo:g}{f'–{hi:g}' if hi != lo else ''}` → `{value:g}`" for lo, hi, value in row["binary_runs"]]
    params = {"a0": ", ".join(runs), "a1": ", ".join(f"{h}×{w}" for h, w in row["shapes"]),
              "a2": f"{1 / (row['steps'] - 1):g}"}
    if row.get("out_sort") == "region":
        return ("**一様な画像(実測)**: 既定のつまみでの入力輝度 → 全画素の値(0 は背景、1 は前景)は {a0}。"
                "測定寸法は {a1}、輝度の刻みは {a2}。", params)
    return ("**一様な画像(実測)**: 既定のつまみでの入力輝度 → 全画素の出力値は {a0}。"
            "測定寸法は {a1}、輝度の刻みは {a2}。", params)


#: **同じ処理の別実装との突き合わせ**の実測(`tools/impl_differential.py --measure`、2026-11-03)。
#: 語幹が同じで接頭辞だけ違う op(``gaussian`` / ``cv_gaussian`` / ``xkor_gaussian`` …)を同じ入力・
#: 同じ a, b で走らせた内部差。**どれと一致し、どれと食い違うか**は利用者が実装を選ぶときの事実なので、
#: 測った組の両側のノートへ差し込む。食い違いの原因(つまみの写し方・窓・端・量子化・別の処理)は
#: 表 `docs/IMPL_DIFFERENTIAL.md` にある。引数には op 名と数値だけを入れる(どの言語でも読める)。
_IMPL_JSON = os.path.join(_ROOT, "docs", "impl_differential.json")
_IMPL_CACHE = None


def _impl_map() -> dict:
    """op 名 → ``[(相手, 分類, 内部差)]``(名前順)。"""
    global _IMPL_CACHE
    if _IMPL_CACHE is None:
        _IMPL_CACHE = {}
        if os.path.exists(_IMPL_JSON):
            with open(_IMPL_JSON, encoding="utf-8") as _f:
                for r in json.load(_f).get("pairs", []):
                    for me, other in ((r["a"], r["b"]), (r["b"], r["a"])):
                        _IMPL_CACHE.setdefault(me, []).append((other, r.get("class"), r.get("worst")))
            for v in _IMPL_CACHE.values():
                v.sort()
    return _IMPL_CACHE


def _impl_num(x) -> str:
    if x is None or x == "inf":
        return "inf"
    x = float(x)
    return "0" if x == 0.0 else ("%.2g" % x)


def _fact_impl_twins(name: str, doc: str):
    """同じ語幹の別実装との内部差(実測)。比較できない相手(入出力の型が違う)は別の文にする。"""
    rows = _impl_map().get(name)
    if not rows:
        return None
    comparable = [(o, w) for o, c, w in rows if c not in ("比較不能", "未検証")]
    if comparable:
        return ("**同じ処理の別実装(実測、`docs/IMPL_DIFFERENTIAL.md`)**: 同じ入力・同じ a, b での"
                "内部の差(振れ幅に対する比。5e-3 未満が一致)は {a0}。食い違う理由(つまみの写し方・窓・端・"
                "量子化・定義の違い)は表に書いてある。",
                {"a0": ", ".join("`%s` %s" % (o, _impl_num(w)) for o, w in comparable)})
    return ("**同じ語幹の別の op**: {a0} は入出力の型が違う別の処理で、名前が似ているだけ"
            "(`docs/IMPL_DIFFERENTIAL.md`)。",
            {"a0": ", ".join("`%s`" % o for o, _c, _w in rows)})


#: 実測で確定した事実は、**op 本来の docstring とは別に持つ**。
#: 連結すると「docstring が読み手の言語で書かれているか」の判定に巻き込まれ、もともと
#: 本文が無かった op が「訳が届いていないページ」に落ちる(2026-09-16 実測: 23 ページ)。
#: 生成された定型句なので :func:`T` を通して読み手の言語で出す。
def measured_facts(name: str, doc: str) -> list:
    out = []
    for f in (_fact_border, _fact_knob, _fact_normalisation,
              _fact_quantisation, _fact_blank_frame, _fact_impl_twins):
        r = f(name, doc)
        if r:
            out.append(r)
    return out


def render_facts(facts, lang) -> list:
    """事実の行を読み手の言語で組み立てる。引数も訳が要るものは ``("__border__", key)``。"""
    lines = []
    for tpl, params in facts or ():
        kw = {}
        for k, v in params.items():
            kw[k] = T(_BORDER_JA[v[1]], lang) if isinstance(v, tuple) else v
        lines.append(T(tpl, lang).format(**kw) if kw else T(tpl, lang))
    return lines


_QUANT_JSON = os.path.join(_ROOT, "docs", "op_quantisation.json")
_QUANT_CACHE = None
_SAYS_8BIT = re.compile(r"uint8|8 ?bit|8-bit|256 段|1/255|量子化")


def _quant_set() -> set:
    global _QUANT_CACHE
    if _QUANT_CACHE is None:
        _QUANT_CACHE = set()
        if os.path.exists(_QUANT_JSON):
            with open(_QUANT_JSON, encoding="utf-8") as _f:
                for r in json.load(_f):
                    if r.get("quantises_to_8bit"):
                        _QUANT_CACHE.add(r["op"])
    return _QUANT_CACHE


def _fact_quantisation(name: str, doc: str):
    """8 bit への量子化。**測る道具では、精度の黙った目減りは誤用を生む**。"""
    if name not in _quant_set() or (doc and _SAYS_8BIT.search(doc)):
        return None
    return ("**精度(実測)**: 内部で **8 bit(256 段)に量子化**している"
            "(出力が k/255 の格子にちょうど載る)。float64 で渡しても"
            "**その精度は保たれない** —— 16-bit カメラの階調(約 1.5e-5)は 1/255 ="
            "約 3.9e-3 に丸められ、1/255 より小さい差しか無い 2 枚は同じ答えを返す。"
            "微小な濃淡差を測る用途や、出力をさらに微分・回帰に渡す用途では"
            "量子化の段差が出るので、8 bit を経由しない op を選ぶこと。", {})


_KNOB_JSON = os.path.join(_ROOT, "docs", "op_knob.json")
_KNOB_CACHE = None
_SAYS_STEPS = re.compile(r"int\(|floor|round|丸め|切り捨て|段階|閾値|以上|未満")


def _knob_map() -> dict:
    global _KNOB_CACHE
    if _KNOB_CACHE is None:
        _KNOB_CACHE = {}
        if os.path.exists(_KNOB_JSON):
            with open(_KNOB_JSON, encoding="utf-8") as _f:
                for r in json.load(_f):
                    if r.get("status") == "determined" or r.get("help_sweep"):
                        _KNOB_CACHE[r["op"]] = r
    return _KNOB_CACHE


def _fact_knob(name: str, doc: str):
    """実測したつまみの挙動。**ノートが既に言っていることは繰り返さない**。"""
    r = _knob_map().get(name)
    if not r:
        return None
    if r.get("a_kind") == "discrete" and r.get("breakpoints") and not _SAYS_STEPS.search(doc or ""):
        return ("**つまみ(実測)**: ``a`` は**段階的**に効き、切り替わるのは a ≈ {a0}"
                "(実測。刻み {a1} の掃きで測った位置)。",
                {"a0": "、".join("%.2f" % x for x in r["breakpoints"]),
                 "a1": "%.2f" % r.get("breakpoint_resolution", 0.02)})
    return None


_BORDER_ALREADY = re.compile(r"境界|端の扱い|端は|BORDER_|パディング")


def _fact_border(name: str, doc: str):
    """実測した端の規約。**既に書いてある op には触らない**。"""
    mode = _border_map().get(name)
    if not mode or (doc and _BORDER_ALREADY.search(doc)):
        return None
    return ("**端の扱い**: {a0}(実測。`tools/impl2/border_probe.py`)。",
            {"a0": ("__border__", mode)})


def _defuse_pseudolinks(doc: str) -> str:
    """docstring 内の「リンクに見える括弧」を無害化する(2026-09-07、3-D 12 本で実測)。

    ``[3,3](利得 1)`` のような書き方は Markdown リンクに読まれ、ノートの「壊れたリンク」
    門に掛かる。行き先が URL / パスの形(`/`, `.md`, `.py`, `:`, `#`)でなければ
    ``[3,3] (利得 1)`` に離す。本物のリンクは触らない。
    """
    def _fix(m):
        t = m.group("t")
        if "/" in t or ".md" in t or ".py" in t or ":" in t or t.startswith("#"):
            return m.group(0)
        return "] (" + t + ")"
    return _PSEUDOLINK.sub(_fix, doc) if doc else doc


#: `_records()` の記憶。**同じプロセスの中では同じ答え**なので 1 回だけ組む。
#:
#: ★2026-09-23 の実測: 1 回 7〜11 秒かかるこの関数を、`gen_docs_index_ops` が
#: 6 言語 x 3 ブロックで 18 回呼んでおり、`test_the_generated_blocks_are_current`
#: だけで **129 秒**使っていた(スイート 2,301 秒の 5.6 %)。答えは
#: `ops.REGISTRY` と `docs/` から決まり、1 プロセスの中で動かない。
#:
#: 前提は「同じプロセスの中では台帳とノートが変わらない」。生成器は
#: `regen_all.py` が**別プロセスで**呼ぶので跨がない。プロセス内でノートを
#: 書き換えてから読み直す側は `_records_cache_clear()` を呼ぶこと
#: (呼ばないと古い答えが返る —— 黙って古い値を返すのが一番たちが悪いので、
#:  ここに明記しておく)。
_RECORDS_CACHE = None


_HALCON_LEDGER_CACHE = {}


def _halcon_ledger():
    """台帳 op の ``halcon`` 欄の正本(``opassist.ledger_halcon_map``)を 1 度だけ読む。"""
    if not _HALCON_LEDGER_CACHE:
        import opassist
        _HALCON_LEDGER_CACHE.update(opassist.ledger_halcon_map())
    return _HALCON_LEDGER_CACHE


def _records_cache_clear():
    """`_records()` の記憶を捨てる(ノートを書き換えた後に呼ぶ)。"""
    global _RECORDS_CACHE
    _RECORDS_CACHE = None


def _records():
    """Uniform per-op records for both dims. Returns (list, idx2d, op_fam, fam_ops)."""
    global _RECORDS_CACHE
    if _RECORDS_CACHE is not None:
        return _RECORDS_CACHE
    _RECORDS_CACHE = _records_uncached()
    return _RECORDS_CACHE


def _records_uncached():
    """記憶を使わずに組み直す(`_records` の実体)。"""
    import ops
    from op_example_index import build_index

    idx3d, idx2d = build_index(split=True)
    op_fam, fam_ops = _family_map(idx2d)

    recs = []
    for o in ops.REGISTRY:
        fn = o.fn
        try:
            sig = __import__("signature_text").format_signature(fn)
        except (TypeError, ValueError):
            sig = "(v, a, b)"
        recs.append({
            "dim": "2d", "name": o.name, "category": o.category,
            "in": o.in_kind, "out": o.out_kind,
            "halcon": (o.halcon or "").strip(),
            # ``Op.doc``(登録時に op 名で指定したもの)が第一で、無ければ実装の
            # docstring。逆にすると、汎用ファクトリが返す**共有の関数オブジェクト**
            # の docstring が勝ってしまう(backends_r3 の 56 op は fn が同一)。
            # cleandoc: 関数 docstring の 2 行目以降には定義位置ぶんの字下げが
            # 付いていて、そのまま出すと Markdown が**コードブロックと読む**
            # (3-D / ledger 側は最初からこれを通していた)。
            "doc": _defuse_pseudolinks(
                inspect.cleandoc(getattr(o, "doc", "") or fn.__doc__ or "").strip()),
            "module": "ops", "sig": sig,
            "examples": sorted(idx2d.get(o.name, [])),
            "family": op_fam.get(o.name),
        })
        recs[-1]["measured"] = measured_facts(o.name, recs[-1]["doc"])
    # ★n-ary(多入力)層。2026-09-09 まで **17 op がノートを 1 枚も持っていなかった**
    # (`add_image` `sub_image` `bit_and` `reduce_domain` `union2` …)。`OP_INDEX.json`
    # には tier=`nary` で載るのに `docs/ops/` に無いので、**RAG コーパスからは
    # 永久に引けない**状態だった。見落とした理由もはっきりしている: ここが
    # `ops.REGISTRY` だけを歩いていて、`ops.REGISTRY`(899)と 2-D ノート(899)は
    # 一致するので「欠落ゼロ」に見えた。層をまたいで数えて初めて出る
    # (memory: feedback_search_all_tiers_before_declaring_a_gap)。
    #
    # 握り潰さない —— `imgops_nary` は numpy/scipy しか要らない一次モジュールで、
    # import に失敗するのは「壊れた checkout」であって「その環境に無い機能」ではない
    # (`imgevolve._all_ops` が同じ理由で except を外している)。
    import imgops_nary as _NA
    _nary = _NA.build_nary()
    assert _nary, "nary 層が空(build_nary が何も返さない)"
    for o in _nary:
        try:
            sig = __import__("signature_text").format_signature(o.fn)
        except (TypeError, ValueError):
            sig = "(inputs, a, b)"
        recs.append({
            "dim": "2d", "name": o.name, "category": "nary",
            # 入力が複数あることを型で見せる —— 連鎖を組む側はここだけを見る。
            "in": " × ".join(o.in_kinds), "out": o.out_kind,
            "halcon": (o.halcon or "").strip(),
            "doc": _defuse_pseudolinks(
                inspect.cleandoc(o.desc or o.fn.__doc__ or "").strip()),
            "module": "imgops_nary", "sig": sig,
            "examples": sorted(idx2d.get(o.name, [])),
            "family": op_fam.get(o.name),
            "arity": o.arity,
        })

    try:
        import ops3d
        for name, info in ops3d.OPS3D.items():
            fn = info.get("func")
            try:
                sig = __import__("signature_text").format_signature(fn) if fn is not None else "(...)"
            except (TypeError, ValueError):
                sig = "(...)"
            ins = info["in"]
            ins = " × ".join(ins) if isinstance(ins, (list, tuple)) else str(ins)
            # ★2026-09-07: ``OPS3D[...]["doc"]`` は登録時に **docstring の 1 行目だけ**
            # を切り出したもの(ops3d._build)。ノートの「使い方」にそれを使うと、
            # 実装が何段落書いていても 1 行に化ける —— 「使い方が 1 行の op 494 本」
            # の 3-D ぶんはこの切り詰めが原因だった(docstring 自体は長い op が多数)。
            # 台帳 dim と同じく関数の docstring を丸ごと読む。
            _fdoc = getattr(fn, "__doc__", None) or ""
            _fdoc = inspect.cleandoc(_fdoc).strip() if _fdoc else ""
            # 要約は**必ず 1 行目だけ**にする(要約の対訳表は 1 行目の指紋がキー。
            # 段落が 2 行以上続く docstring をそのまま渡すと要約が伸びて指紋が外れ、
            # 6 言語の訳が「古い訳」扱いで捨てられる —— 2026-09-07 実測 12 op)。
            _fl = _fdoc.splitlines()
            if len(_fl) > 1:
                _fdoc = _fl[0].strip() + chr(10) + chr(10) + chr(10).join(_fl[1:]).strip()
            recs.append({
                "dim": "3d", "name": name, "category": info["category"],
                "in": ins, "out": info["out"],
                "halcon": _halcon_ledger().get(name, ""),
                "doc": _defuse_pseudolinks(_fdoc or (info.get("doc") or "").strip()),
                "module": info.get("module", "ops3d"), "sig": sig,
                "examples": sorted(idx3d.get(name, [])),
                "family": None, "gpu": bool(info.get("gpu")),
            })
    except Exception as e:  # ops3d needs torch-soft deps; corpus still builds for 2-D
        print(f"  (3-D registry unavailable: {e})", file=sys.stderr)
    # ★橋渡し op(``tb_<name>``)は台帳の ``<name>`` と実装が同一で、例は台帳名で
    # 書かれる。2026-09-06 まで 147 本が「例ゼロ」だったが、それは**同じ実装を
    # 呼ぶ例が別名で存在する**のを数えていなかっただけ。台帳側の例を継承し、
    # ノートには「元 op の例」と明記する(嘘にならないように)。
    _inherit = []
    for _r in recs:
        if _r["dim"] == "2d" and _r["category"] == "typed" and not _r["examples"]:
            _inherit.append(_r)
    _base_examples = {}
    for _dim, _meta in LEDGER_DIMS.items():
        try:
            ledger = getattr(__import__(_meta["registry"]), _meta["table"])
            from op_example_index import _index_for
            # ledger ops are demonstrated by scripts under examples/ (same dir as
            # 2-D); index them with the same call-detection used for the other dims.
            idx = _index_for(sorted(ledger), "examples")
            for name, info in ledger.items():
                fn = info.get("func")
                try:
                    sig = __import__("signature_text").format_signature(fn) if fn is not None else "(...)"
                except (TypeError, ValueError):
                    sig = "(...)"
                ins = info["in"]
                ins = " × ".join(ins) if isinstance(ins, (list, tuple)) else str(ins)
                doc = getattr(fn, "__doc__", None) or ""
                _base_examples.setdefault(name, sorted(idx.get(name, [])))
                recs.append({
                    "dim": _dim, "name": name, "category": info["category"],
                    "in": ins, "out": info["out"],
                    # cleandoc: function docstrings carry the 4-space continuation
                    # indent, which Markdown would misread as a code block.
                    "halcon": _halcon_ledger().get(name, ""),
                    "doc": _defuse_pseudolinks(inspect.cleandoc(doc).strip() if doc else ""),
                    "module": info.get("module", _meta["module"]), "sig": sig,
                    "examples": sorted(idx.get(name, [])),
                    # one usage guide per ledger family, named after the coverage
                    # example that exercises its ops (2-D の gallery 命名と同型)
                    "family": _meta["family"],
                })
        except Exception as e:  # corpus still builds without a ledger
            print(f"  ({_dim} registry unavailable: {e})", file=sys.stderr)
    # mark ops whose name is registered more than once in their dim: a backend override
    # (e.g. backends_auto's _safe wrapper) shadows a core fallback of the same op. The note
    # for such a name describes the winner; flag it so the override is stated, not hidden.
    from collections import Counter
    for dim in ("2d", "3d"):
        cnt = Counter(r["name"] for r in recs if r["dim"] == dim)
        for r in recs:
            if r["dim"] == dim and cnt[r["name"]] > 1:
                r["override"] = True
    # 橋渡し op の例の継承(上のコメント参照)。``examples`` 自体は触らない ——
    # frontmatter と例索引の一致は別の門が見る。継承分は ``examples_inherited`` に
    # ``(examples dir, example id, 元 op 名)`` で持ち、ノートは「元 op の例」と明記する。
    for _r in _inherit:
        _base = _r["name"][3:]
        _ex3d = sorted(idx3d.get(_base, [])) if idx3d else []
        _exl = _base_examples.get(_base, [])
        _r["examples_inherited"] = ([("examples_3d", e, _base) for e in _ex3d]
                                    + [("examples", e, _base) for e in _exl])
    # ★2026-10-12: 2-D の例索引(``op_example_index._op_names_2d``)は ``ops.REGISTRY`` から identity と
    # 橋渡し op(category ``typed``)を外し、n-ary 層(``imgops_nary``)はそもそも数えない。そのため
    # この 3 種のノートは、examples/ に ``fullseye.apply([x1, x2], "add_image")`` や
    # ``fullseye.apply(F, "tb_cx_ifft")`` と**名指しで呼ぶ例があっても**「(まだありません)」のままだった
    # (n-ary 17 本・identity・元 op の例を継承できない tb_cx_* 7 本)。カバレッジの門の母集団は変えず、
    # ノートの案内だけ同じ呼び出し検出(``_index_for``)で名前を直接引く。
    _direct = sorted({_r["name"] for _r in recs
                      if _r["dim"] == "2d" and not _r["examples"] and not _r.get("examples_inherited")
                      and (_r["category"] in ("nary", "typed") or _r["name"] == "identity")})
    if _direct:
        from op_example_index import _index_for
        _didx = _index_for(_direct, "examples")
        for _r in recs:
            if (_r["dim"] == "2d" and _r["name"] in _didx and not _r["examples"]
                    and not _r.get("examples_inherited")):
                _r["examples"] = sorted(_didx[_r["name"]])
    # 台帳経由(``fs.ledger.<名>``)が**宣言 out 型の値だけ**を返す op には、その旨を
    # レコードに持たせる(ノートに 1 行出す)。判定は :data:`RESULT_ADAPTERS` の実測で、
    # 推測はしない。
    _hints = result_adapter_hints()
    for r in recs:
        _reg = ("ops3d" if r["dim"] == "3d"
                else LEDGER_DIMS[r["dim"]]["registry"] if r["dim"] in LEDGER_DIMS else None)
        if _reg is not None and (_reg, r["name"]) in _hints:
            r["adapter"] = _hints[(_reg, r["name"])]
    # GPU 可否は実行台帳そのものから導く。手書きのフラグは drift するので使わない。
    import accel
    import accel_match
    import accel_typed
    import accel_vol
    gpu_names = {core: name for name, (_fn, core, _hal) in accel.ACCEL.items()}
    gpu_names.update({core: name for name, (_fn, core) in accel_vol.VOL_ACCEL.items()})
    gpu_names.update({core: name for core, name in accel_match.MATCH_ACCEL.items()})
    gpu_names.update({core: core for core in accel.NARY_ACCEL})
    gpu_names.update(accel_typed.TYPED_ACCEL)
    gpu_seen = set()
    route_seen = set()
    for rec in recs:
        accel_name = gpu_names.get(rec["name"])
        # 同名の上書き登録や別族の同名 op は1本の実装経路を重複計上しない。
        rec["gpu_accel"] = accel_name if accel_name and rec["name"] not in gpu_seen else None
        if rec["gpu_accel"]:
            gpu_seen.add(rec["name"])
        # 経路の種類と場面は gpu_route(apply / run_pipeline / MCP が使う唯一の選び手)から引く。
        # 2026-11-03: 鎖の中だけの手書き経路(領域の解析の族)まで「device="cuda" で高速経路」と書いていた。
        first = rec["name"] not in route_seen
        route_seen.add(rec["name"])
        rec["gpu_route"] = gpu_route_of(rec["name"]) if first else None
        rec["gpu_status"] = gpu_status_text(rec["gpu_route"])
    return recs, idx2d, op_fam, fam_ops


def gpu_route_of(name: str):
    """*name* の GPU 経路の要約 ``{kind, use, accel, ratio, min_elements}``(``gpu_route`` と同じ選び方)。無ければ ``None``。

    ``use`` は ``single``(単独の呼び出しでも GPU)/ ``pipeline``(鎖の中だけ: 隣も GPU の段のとき)/
    ``resident``(許可リストの常駐の鎖の中だけ)。native は op 自身の ``device=`` 引数の経路で、apply からは走らない。
    """
    import gpu_route
    single = gpu_route.route(name, "single")
    r = single or gpu_route.route(name, "pipeline")
    if r is None:
        return None
    accel = None
    if r.kind == "accel":
        import accel as _accel
        import accel_match
        import accel_vol
        accel = ({c: k for k, (_f, c, _h) in _accel.ACCEL.items()}.get(name)
                 or {c: k for k, (_f, c) in accel_vol.VOL_ACCEL.items()}.get(name)
                 or dict(accel_match.MATCH_ACCEL).get(name))
    # ``Route.use`` records the measured ledger contract.  A parity-demoted
    # operator such as ``otsu`` can retain ``use="single"`` in that ledger
    # while only being reachable from the resident pipeline context here.
    # Public notes must describe the context that selected the route, not the
    # ledger's single-call measurement label.
    return {"kind": r.kind, "use": "single" if single is not None else "pipeline", "accel": accel,
            "ratio": r.ratio, "min_elements": r.min_elements}


def gpu_status_text(info) -> str:
    """frontmatter の ``gpu:`` と OP_INDEX の ``gpu`` 欄(日本語の短い語。種類と場面を書き分ける)。"""
    if not info:
        return "なし"
    chain = info["use"] != "single"
    if info["kind"] == "accel":
        return ("鎖の中だけ(%s)" if chain else "あり(%s)") % info["accel"]
    if info["kind"] == "shadow":
        return "鎖の中だけ(許可リスト)" if chain else "あり(許可リスト)"
    return "native(device 引数、鎖の中だけ)" if chain else "native(device 引数)"


#: ノートの GPU の行(原文が対訳表 docs/i18n/opdocs.json のキー)。
GPU_LINES = {
    ("accel", "single"): "- **GPU**: あり(`{a0}`、`device=\"cuda\"` で高速経路)",
    ("accel", "chain"): ("- **GPU**: 鎖の中だけ(`{a0}`)。隣の段も GPU のパイプラインでは GPU に載せたまま走る。"
                         "単独の呼び出しは `device=\"cuda\"` でも CPU(単独では CPU に勝たないと実測した)"),
    ("shadow", "single"): ("- **GPU**: あり(許可リストの機械的 GPU 経路、CuPy)。`device=\"auto\"` は測った大きさ"
                           "({a0} 画素)以上で GPU を選ぶ"),
    ("shadow", "chain"): ("- **GPU**: 鎖の中だけ(許可リストの機械的 GPU 経路、CuPy)。隣の段も許可リストのときだけ"
                          "GPU に載せたまま走る。単独の呼び出しは CPU"),
    ("native", "single"): ("- **GPU**: op 自身の `device=` 引数(native、実測 {a0} 倍)。`fullseye.apply` / "
                           "`run_pipeline` からはまだ GPU に送らない —— 実装を直接 `device=\"cuda\"` で呼ぶ"),
    ("native", "chain"): ("- **GPU**: op 自身の `device=` 引数(native、実測 {a0} 倍で単独の門 5 倍に届かない)。"
                          "`fullseye.apply` / `run_pipeline` からは GPU に送らない —— 実装を直接 `device=\"cuda\"` で呼ぶ"),
}


def gpu_line(info) -> tuple:
    """``(原文, 差し込む値)``。経路が無ければ ``None``。"""
    if not info:
        return None
    key = (info["kind"], "single" if info["use"] == "single" else "chain")
    if info["kind"] == "accel":
        value = info["accel"]
    elif info["kind"] == "shadow":
        value = "{:,}".format(info["min_elements"]) if info.get("min_elements") else "—"
    else:
        value = "%g" % info["ratio"] if info.get("ratio") is not None else "—"
    return GPU_LINES[key], value


# ------------------------------------------------------------------ #
# per-op Markdown notes  (deterministic; source of truth)
# ------------------------------------------------------------------ #

def _rel(from_file: str, to_file: str) -> str:
    r = os.path.relpath(to_file, os.path.dirname(from_file)).replace(os.sep, "/")
    return r


FIG_DIR = os.path.join(DOCS, "_fig")
_FIG_MANIFEST = None


def fig_manifest() -> dict:
    """`tools/gen_op_figures.py` の結果(op 名 → status/fig/program/reason)。無ければ空。"""
    global _FIG_MANIFEST
    if _FIG_MANIFEST is None:
        p = os.path.join(FIG_DIR, "figures.json")
        _FIG_MANIFEST = {}
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                _FIG_MANIFEST = json.load(f).get("ops", {})
    return _FIG_MANIFEST


def _figure_lines(rec, path, lang):
    """op の「入力 → 出力」の図と、Studio でそのまま走るプログラム。

    2026-09-06、ヘルプ 11,854 ページに画像が 1 枚も無いことが分かって足した。
    図は `tools/gen_op_figures.py` が**実際に走らせて**作ったものだけ(fail-soft
    で恒等に落ちたものは「動いた」と数えない)。型が画像から届かない op は
    **理由を書く**(黙って図無しにしない)。
    """
    if rec["dim"] != "2d":
        return []
    m = fig_manifest().get(rec["name"])
    if not m:
        return []
    out = []
    if m["status"] == "ok":
        rel = _rel(path, os.path.join(FIG_DIR, m["fig"]))
        # alt は英語のみ(図の中の文字と同じ規則。6 言語のページで 1 つの図を共有する)。
        out.append("![%s: input → output](%s)" % (rec["name"], rel))
        out.append("")
        out.append(T("*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*", lang))
        if m.get("pseudocolor"):
            out.append("")
            out.append(T("*出力は viridis 風の疑似カラー(暗い紫 = 小、黄 = 大)。距離・位相・向き・深度のような「量の場」を読むため。*", lang))
        extra = m.get("extra") or {}
        dead = m.get("knob_dead") or []
        sweep = _knob_map().get(rec["name"], {}).get("help_sweep", {})
        for knob in ("a", "b"):
            out.append("")
            if knob in extra:
                out.append(T("**つまみ %s を振る**(0.1 / 0.5 / 0.9、もう一方は既定):", lang) % knob)
                out.append("")
                out.append("![%s: knob %s sweep](%s)" % (rec["name"], knob, _rel(path, os.path.join(FIG_DIR, extra[knob]))))
            elif knob in dead and sweep.get("controls", {}).get(knob) == "same":
                out.append(T("*つまみ %s は %d 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*", lang)
                           % (knob, sweep["tested"]))
        if "chain" in extra:
            out.append("")
            out.append(T("**段階**(前置きの op → この op。左から順):", lang))
            out.append("")
            out.append("![%s: stages](%s)" % (rec["name"], _rel(path, os.path.join(FIG_DIR, extra["chain"]))))
        if "inputs" in extra:
            out.append("")
            out.append(T("**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):", lang))
            out.append("")
            out.append("![%s: other inputs](%s)" % (rec["name"], _rel(path, os.path.join(FIG_DIR, extra["inputs"]))))
            from backends_extra import OPENCV_GRAYSCALE_ONLY

            if rec["name"] == "cv_adaptive_mean":
                out.append("")
                out.append(T("*グレースケール入力。RGB 画像は `rgb1_to_gray` で変換してから渡す。*", lang))
            # These figures have no colour panel. / これらの既存図にはカラーの列がない。
            elif rec["name"] not in OPENCV_GRAYSCALE_ONLY | {"cv_corner_harris"} and m.get("color_ok"):
                out.append("")
                out.append(T("*4 列目はカラー (H,W,3) の入力。この op は色を跨がずに扱える(色チャネルを 3 本目の空間軸として畳み込まない)。*", lang))
            elif not m.get("color_ok") and (m.get("in_sort") in ("image", "any") or rec.get("in") in ("image", "any")):
                out.append("")
                out.append(T("*カラー (H,W,3) の入力は載せていない: この op は色チャネルを 3 本目の空間軸として扱う(色を跨ぐ)ため。チャネルごとに分けて呼ぶこと。*", lang))
        if "gif" in extra:
            out.append("")
            out.append(T("**動き**(GIF: フレーム / 視点 / スライスを順に。静止の図が完成形で、GIF は補助):", lang))
            out.append("")
            out.append("![%s: animation](%s)" % (rec["name"], _rel(path, os.path.join(FIG_DIR, extra["gif"]))))
    elif m["status"] == "unreachable":
        out.append(T("*図なし: この op は `%s` を入力に取る。画像から始まる Studio のプログラムでは型が届かないので、下の「実行できる例」で使い方を見ること。*", lang) % m["in_sort"])
    elif m["status"] == "domain":
        out.append(T("*図なし: 型は届くが、汎用の合成入力では定義域が合わない —— %s。下の「実行できる例」で使い方を見ること。*", lang) % T(m.get("reason", ""), lang))
    elif m["status"] == "empty":
        out.append(T("*図なし: 走ったが返り値が空だった(合成入力ではこの op の答えが無い —— 零交差や外れ値が無い、など)。空を図にはしない。下の「Studio で試す」のプログラムは走るので、自分の画像で試すこと。*", lang))
    else:
        out.append(T("*図なし: 走らせたが落ちた —— %s*", lang) % m.get("reason", ""))
    out.append("")
    return out


@functools.lru_cache(maxsize=None)
def _verified_studio_program(program):
    """Verify shipped program text for all translations / 全訳共通で、同梱するプログラム本文を検証する。"""
    import warnings

    from tools.gen_op_figures import canonical_image, verify_program

    # The archived figures used a threshold in a separate call. Spell the same binary
    # image as an image-valued stage when putting it in a single Studio pipeline.
    # 保存済みの図と同じ二値画像を、連続実行できる画像出力の段で作る。
    old_prefix = "threshold 0.50 0.50\nsk_find_contours "
    if program.startswith(old_prefix):
        program = "it_region_to_bin 0.50 1.00\nsk_find_contours " + program[len(old_prefix):]
    try:
        with warnings.catch_warnings(record=True):
            verify_program(program, canonical_image())
    except Exception as exc:
        print("Studio sample refused %r: %s" % (program, exc), file=sys.stderr)
        return None
    return program


def _studio_lines(rec, lang):
    """`## Studio で試す` —— ヘルプでは「読み込む / 読み込んで実行」のボタンになる。"""
    if rec["dim"] != "2d":
        return []
    m = fig_manifest().get(rec["name"])
    if not m or m["status"] != "ok" or not (program := _verified_studio_program(m["program"])):
        return []
    return [T("## Studio で試す", lang), "",
            T("下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。", lang),
            "", "```program", program, "```", ""]


# 選択肢の名前は呼び出し元と共有する。 / Share option names with the callers.
_OPTION_HELP = {
    "ja": ("名前付き選択肢", "実行記録には使用した濃淡変換式と境界規則を表示する。",
           "格納画素値の上限を指定する。部品ごとの平均と合計は object_table で測る。",
           "対角の接触で個数が変わる場合に両方の個数を知らせる。"),
    "en": ("Named choices", "Execution records show the grey formula and border rule used.",
           "Set the white level in stored sample units. Use object_table for per-part means and sums.",
           "Report both counts when corner contacts change them."),
    "zh": ("命名选项", "执行记录显示实际使用的灰度公式和边界规则。",
           "指定存储像素值的上限。用 object_table 测量各部件的均值和总和。",
           "角接触改变数量时报告两种计数。"),
    "tw": ("命名選項", "執行記錄顯示實際使用的灰階公式和邊界規則。",
           "指定儲存像素值的上限。用 object_table 量測各零件的平均與總和。",
           "角接觸改變數量時報告兩種計數。"),
    "ko": ("이름 있는 선택 항목", "실행 기록에 사용된 회색조 변환식과 경계 규칙이 표시된다.",
           "저장된 화소 단위의 상한을 지정한다. 부품별 평균과 합계는 object_table을 사용한다.",
           "모서리 접촉으로 개수가 달라질 때 두 결과를 보고한다."),
    "de": ("Benannte Optionen", "Das Ausführungsprotokoll zeigt die Grauwertformel und die Randregel.",
           "Gibt den Weißpegel in gespeicherten Einheiten an. object_table misst Mittelwert und Summe pro Teil.",
           "Meldet beide Anzahlen, wenn Eckkontakte sie verändern."),
    "hi": ("नामित विकल्प", "रन रिकॉर्ड ग्रेस्केल सूत्र और सीमा नियम दिखाता है।",
           "संग्रहित नमूनों की सफ़ेद सीमा तय करें। हर भाग का माध्य और योग object_table से मापें।",
           "कोनों के संपर्क से गिनती बदले तो दोनों गिनतियाँ बताता है।"),
}


def _public_option_lines(name, lang):
    from operator_options import schema

    params = schema(name)
    if not params:
        return []
    title, recorded, saturation, connectivity = _OPTION_HELP[lang]
    details = saturation if "full_scale" in params else connectivity if "check_connectivity" in params else recorded
    labels = []
    for key, row in params.items():
        choices = " (" + ", ".join(str(x) for x in row["choices"]) + ")" if "choices" in row else ""
        labels.append(f"`{key}`{choices}")
    return [f"- **{title}**  " + ", ".join(labels) + ". " + details,
            f'  `fullseye.apply(image, "{name}", params={{...}})` · '
            f'`{{"op": "{name}", "params": {{...}}}}` · `--params`']


def _op_md(rec, path, by_name, lang="ja", verbatim_doc=None):
    """1 op 分のノート(Markdown)。``lang`` は**枠**の言語。

    枠(見出し・ラベル・契約の説明)は :func:`T` の対訳表で差し替わる。本文の散文
    (op の docstring)は原文が日本語で、要約 1 行だけ :func:`op_summary` の表を持つ
    —— 訳が無い部分は**訳したふりをせず**、その旨を明示した 1 行を添えて原文を出す。

    ``verbatim_doc`` は「docstring を 1 文字も動かさずに写すか」。既定は ``lang == "ja"``
    ―― ``docs/ops/**`` のノートは docstring の**単一真実源としての写し**なので、
    段落を詰め直すことも要約を差し替えることもしない(drift テストが写しを固定する)。
    ``ja`` のヘルプ頁だけは ``False`` で呼び、原文が英語の 349 本に日本語の要約を出す。
    """
    dim, name, cat = rec["dim"], rec["name"], rec["category"]
    ins, out = rec["in"], rec["out"]
    if verbatim_doc is None:
        verbatim_doc = (lang == "ja")
    lines = []
    # frontmatter: machine-readable, stable field order
    fm = [
        f"op: {name}", f"dim: {dim}", f"category: {cat}",
        f"in: {ins}", f"out: {out}",
    ]
    if rec["halcon"]:
        fm.append(f"halcon: {rec['halcon']}")
    fm.append("gpu: " + rec.get("gpu_status", "なし"))
    fm.append("examples: [" + ", ".join(rec["examples"]) + "]")
    fm.append(f"author: {_AUTHOR}")
    fm.append(f"license: {_LICENSE}")
    fm.append(f"version: {_VERSION}  # fullseye lib version this note was generated for")
    lines.append("---")
    lines.extend(fm)
    lines.append("---")
    lines.append("")
    from fullseye._name_upgrades import canonical, note_rows, notes as upgrade_notes, source_name

    shown = canonical(name) if dim == "2d" else name
    lines.append(f"# {shown} — {dim.upper()} `{cat}` op")
    lines.append("")

    if dim == "2d" and (migrations := upgrade_notes(name, lang)):
        # 統合先の頁から旧名の頁へ辿れるようにする。 / Link the page of each old name, so no page is orphaned.
        for i, (old, _route) in enumerate(note_rows(name)):
            page = by_name.get((dim, old))
            if old != name and page is not None:
                href = os.path.relpath(_op_path(page), os.path.dirname(path)).replace(os.sep, "/")
                migrations[i] = migrations[i].replace(f"`{old}`", f"[`{old}`]({href})", 1)
        lines.extend([*(f"- {line}" for line in migrations), ""])
    # 旧リンクは互換案内にする。 / Keep old links as pointers to the shared help page.
    if shown != name and source_name(shown) != name:
        target = by_name.get((dim, source_name(shown)))
        if target is not None:
            link = os.path.relpath(_op_path(target), os.path.dirname(path)).replace(os.sep, "/")
            lines.extend([f"[`{shown}`]({link})", ""])
            summary = summary_and_rest(rec.get("doc"))[0] if verbatim_doc else op_summary(rec, lang)[0]
            if summary:
                lines.extend([T("## 使い方", lang), "", summary, ""])
            return "\n".join(lines)
    # 入力のデータ種が空の op が 82 個ある —— **引数だけで動く** op(`thin_lens(focal_mm=…)`
    # のように画像やデータを取らない)。空のまま流すと `` → `table` という中身の無い
    # コードスパンになり、「型が抜けている」のか「入力が無い」のかが読み手に区別
    # できない(2026-09-05 に 5 言語へ複製する直前に発見)。名指しで書く。
    if str(ins).strip():
        lines.append(T('- **データ種**: `{a0}` → `{a1}`', lang).format(a0=ins, a1=out))
    else:
        lines.append(T('- **データ種**: `{a0}` → `{a1}`(引数だけで決まる op —— '
                       '画像やデータの入力を取らない)', lang)
                     .format(a0=T("なし", lang), a1=out))
    if dim == "2d" and rec.get("arity"):
        # 多入力はリストで渡す。 / Pass n-ary inputs as a list.
        _n = int(rec["arity"])
        _ins = ", ".join('"$in%d"' % (i + 1) for i in range(_n))
        _bind = ", ".join('"$in%d": img%d' % (i + 1, i + 1) for i in range(_n))
        _args = "image, kernel" if name == "convol_image" else ", ".join(f"img{i + 1}" for i in range(_n))
        lines.append(T('- **呼び出し**: 入力 {a1} 個をリストで渡す。'
                       '`fullseye.apply([{a4}], "{a0}")`。グラフでは '
                       '`g = fullseye.FullseyeGraph(); g.add("out", "{a0}", [{a2}], '
                       'a=0.5, b=0.5); g.run({{{a3}}}, terminal="out")` '
                       '(`$` 始まりが外から渡す入力)',
                       lang).format(a0=name, a1=_n, a2=_ins, a3=_bind, a4=_args))
    elif dim == "2d":
        lines.append(T('- **呼び出し**: `fullseye.apply(img, "{a0}", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)', lang).format(a0=shown))
    else:
        reg_mod = ({"3d": "ops3d"}.get(dim)
                   or (LEDGER_DIMS[dim]["registry"] if dim in LEDGER_DIMS
                       else rec["module"]))
        # ★2026-09-07: **公開経路を先に書く**。ここは実装モジュールの直 import しか
        # 書いておらず、利用者が実際に使う `fullseye.ledger.<名>` が出ていなかった
        # (2-D 以外の 1,244 op すべて)。PoC が繰り返し「fs.<名> に無い」と報告して
        # いたのは、名前が無いことではなく**入口が書かれていないこと**の問題だった。
        lines.append(T('- **呼び出し**: `import fullseye as fs; fs.ledger.{a0}{a1}` '
                       '(実装を直接呼ぶなら `import {a2}; {a3}.{a4}{a5}`、'
                       '台帳から引くなら `{a6}.get("{a7}")`)', lang)
                     .format(a0=name, a1=rec['sig'], a2=rec['module'], a3=rec['module'],
                             a4=name, a5=rec['sig'], a6=reg_mod, a7=name))
    lines.extend(_public_option_lines(name, lang))
    if rec.get("adapter") is not None:
        _base = T('- **台帳経由の戻り値**: `fullseye.ledger.{a0}(...)` は**宣言 out 型 '
                  '`{a1}` の値だけ**を返す(本体は補助情報も返す)。捨てられた側が'
                  '要るときは `fullseye.ledger.{a2}.raw(...)`、または `{a3}.{a4}` を直接呼ぶ。', lang)
        lines.append(_base.format(a0=name, a1=out, a2=name, a3=rec["module"], a4=name))
        if rec["adapter"]:
            lines.append(T('  - 本体の返り: `{a0}`', lang).format(a0=rec["adapter"]))
    if dim == "2d" and name == "decode_barcode":
        lines.append(T('- **互換の別名**: `find_bar_code` は暗いバーの本数を数える。文字列を読むには `fullseye.ledger.decode_barcode_profile` を使う。', lang))
    elif rec["halcon"]:
        lines.append(T('- **HALCON 相当**: `{a0}`(意味・パラメータは HALCON リファレンスが参考になる)', lang).format(a0=rec['halcon']))
    # 枠の文は 2 本とも対訳表に載せる(値だけ差し込むと「あり/なし」が全言語で日本語になる)
    gl = gpu_line(rec.get("gpu_route"))
    if gl is not None:
        lines.append(T(gl[0], lang).format(a0=gl[1]))
    else:
        lines.append(T("- **GPU**: なし(CPU 参照実装のみ)", lang))
    if rec.get("override"):
        lines.append(T('- **上書き登録**: この名前は 2 回登録されている(core 実装 + backend の安全ラッパ)。`apply` が実行するのは**後勝ちの安全版**(fail-closed ラッパ)。core 版は backend 不在時のフォールバックとして残る(登録順=Wave0 stable slot は不変、`tests/test_opdocs.py` が上書き集合を pin)。', lang))
    lines.append("")
    # usage / behaviour — honest: docstring if present, else typed contract only
    lines.extend(_figure_lines(rec, path, lang))
    lines.append(T("## 使い方", lang))
    lines.append("")
    if rec["doc"]:
        # 散文は原文が日本語。要約 1 行だけ対訳表を持ち、残りは**訳したふりをせず**
        # 原文を出したうえで「ここは原文だ」と明示する(黙って日本語が出てくると、
        # 訳が抜けているのか原文がそうなのかを読者が区別できない)。
        _src_summary, rest = summary_and_rest(rec["doc"])
        summ, translated = op_summary(rec, lang)
        if verbatim_doc:
            lines.append(rec["doc"])
        # 断り書きを出すかは「読み手の言語で書かれているか」で決める —— 表を引けたかでは
        # ない。原文が英語の op を英語の読者に出すとき「未訳です」と断るのは嘘になる。
        elif translated:
            lines.append(summ)
            if rest:
                lines.append("")
                rest_out, rest_ok = op_rest(rec, lang)
                if not rest_ok:
                    lines.append(T("> 以下の詳細説明は原文のままです —— 要約と見出しは訳出済み。", lang))
                    lines.append("")
                lines.append(rest_out)
        else:
            lines.append(T("> この op の説明はまだ訳がありません。原文をそのまま載せます。", lang))
            lines.append("")
            lines.append(rec["doc"])
        import formula_ops
        if name in formula_ops.OP_FORMULAS:                    # 式の表を持つ op: 組んだ式と、記号がどの引数か
            found = formula_ops.op_formula(name)

            def _symbols(table):
                return " · ".join("%s = `%s`%s" % (v["plain"], v["is"], " [%s]" % v["unit"] if v["unit"] else "") for v in table.values())
            words = []
            for one in [found, *found["more"]]:
                lines += ["", "$$" + one["formula"] + "$$", ""]
                if one["when"]:                                # 引数で計算が変わる op: 成り立つ条件を式のすぐ下に
                    lines += [T("この式が成り立つのは次の時だけ:", lang) + " `" + one["when"] + "`", ""]
                if one["note"]:
                    lines += [T(formula_ops.NOTES[one["note"]], lang), ""]
                lines += [_symbols(one["symbols"]), ""]
                words += [w for v in [*one["symbols"].values(), {"is": one["when"]}] for w in formula_ops._words_in(v["is"])]
            if found["textbook"]:                              # 教科書の式と違う計算をする op は、違いを並べて見せる
                lines += [T("教科書の形(この op の計算とは違う):", lang), "", "$$" + found["textbook"] + "$$", ""]
                if found["textbook_symbols"]:
                    lines += [_symbols(found["textbook_symbols"]), ""]
                    words += [w for v in found["textbook_symbols"].values() for w in formula_ops._words_in(v["is"])]
            lines += ["- `%s`: %s" % (w, T(formula_ops.WORDS[w][1], lang)) for w in dict.fromkeys(words)]
        # **実測で確定した事実**は docstring と別枠で、読み手の言語で出す。
        # docstring に混ぜると「原文のままです」の断りに巻き込まれる。
        for _fl in render_facts(rec.get("measured"), lang):
            lines.append("")
            lines.append(_fl)
    else:
        lines.append(T('型契約は `{a0} → {a1}`。挙動の言語説明は下記のファミリ使い方ガイドと実行可能サンプルを参照(ここでは推測を書かない)。', lang).format(a0=ins, a1=out))
    lines.append("")
    if dim == "optics":
        # family-wide fail-closed input contract for the optics ledger (grounded in
        # optics._finite_scalar / _require_image / _require_vec / the size caps —
        # every item below is a bug the 2026-09-01 adversarial pass actually found,
        # or a trap it was written to close).
        lines.append(T("## ファミリ共通の入力契約(fail-closed)", lang))
        lines.append("")
        lines.append(T("optics の全 op は入力を検証してから計算する(黙って通さない):", lang))
        lines.append("")
        lines.append(T("- **単位は引数名に埋め込む** — `_mm` / `_um` / `_deg` / `_mrad`。"
                     "mm と µm の取り違えは crash ではなく「もっともらしく間違った答え」"
                     "なので、名前で防ぐ。大きさから単位を推測する処理は一切しない。", lang))
        lines.append(T("- **文字列は `ValueError`** — `float('50')` は成功してしまうため、"
                     "未パースの設定値が長さとして通り抜ける(実測: `thin_lens('50', '200')` が"
                     "もっともらしい 66.667 mm を返していた)。bool も `True == 1` の"
                     "暗黙昇格として拒否。", lang))
        lines.append(T("- **complex / masked array は `ValueError`**(実数枠のみ。虚部の"
                     "無言切り捨て・マスク剥がしを拒否)。**NaN/Inf は全入力で `ValueError`**。ただし宣言された欠測を除く: `bottle_fit_from_pattern` の `u_map` は測れなかった画素を NaN で受け取る(∞ は拒否)。", lang))
        lines.append(T("- **0 除算とその親戚を名指しで拒否**: 焦点距離 0・曲率半径 0・"
                     "屈折率 <= 0・不透明な開口(全 0 なので正規化が 0/0)・総和 <= 0 の PSF・"
                     "S0 = 0 の Stokes ベクトル・物体が前側焦点にある(像が無限遠)。", lang))
        lines.append(T("- **非有限を返すのは 2 op だけ、しかも契約として明記**: "
                     "`depth_of_field` の過焦点距離以遠の `far_mm = inf`(それが過焦点距離の"
                     "定義)と `gaussian_beam` のウエストでの `wavefront_radius_mm = inf`"
                     "(平面波面の曲率半径)。どちらも有限の相棒(`far_is_infinite` / "
                     "`curvature_per_mm`)を併せて返す。**それ以外の無言 NaN/Inf は内部で"
                     "検出して `ValueError`** —「float64 が溢れた」と「答えが無限大」は"
                     "別の主張なので、後者の顔で前者を返さない。ただし宣言された欠測を除く: `bottle_background_map` は光線が使えない画素(全反射など)の `u_mm` を NaN で返し、`valid` マスクと本数を併せて返す。", lang))
        lines.append(T("- **サイズ上限**: 生成格子は `optics.MAX_GRID`(4096)、供給された"
                     "場/PSF/開口は `optics.MAX_FIELD_ELEMENTS`(2^24)、ABCD 素子列は "
                     "`optics.MAX_SYSTEM_ELEMENTS`(1024)、Zernike は "
                     "`MAX_ZERNIKE_TERMS`(512)/ `MAX_ZERNIKE_ORDER`(40)/ "
                     "`MAX_ZERNIKE_BASIS`(2^25)。小さな引数から巨大な内部確保が起きる経路"
                     "(実測: n_max=40 × 4096² で 108 GB)を fail-closed で塞ぐ。", lang))
        lines.append(T("- **物理的に不可能な状態も拒否**: 偏光度 > 1 の Stokes ベクトル、"
                     "負の透過率、負の強度、n-|m| が奇数などの不正な Zernike 添字。", lang))
        lines.append("")
    if dim == "math":
        # family-wide fail-closed input contract, stated once per note (grounded in
        # mathops._as_float64 / _require_* / _check_elements — the 2026-08 adversarial
        # audits' confirmed bug families, refused explicitly instead of silently).
        lines.append(T("## ファミリ共通の入力契約(fail-closed)", lang))
        lines.append("")
        lines.append(T("mathops の全 op は入力を検証してから計算する(黙って通さない):", lang))
        lines.append("")
        lines.append(T("- **complex 入力は `ValueError`** — float64 への強制変換は虚部を黙って捨てる"
                     "(numpy は ComplexWarning だけ出して「もっともらしく間違った」実数を返す)。"
                     "`.real`/`.imag`/`abs()` を明示するか、複素対応の complexops を使う。", lang))
        lines.append(T("- **masked array(masked 要素あり)は `ValueError`** — マスクを剥がして"
                     "下の生値を使う暗黙変換を拒否。埋める/落とすを明示する。", lang))
        lines.append(T("- **NaN/Inf は全入力で `ValueError`**(件数を明示して拒否 — 結果全体に伝播するため)。", lang))
        lines.append(T("- **形状は厳格**: 1-D と 2-D を暗黙昇格・ブロードキャストしない"
                     "(vector 枠に matrix、matrix 枠に vector は `ValueError`。reshape を明示する)。", lang))
        lines.append(T("- **サイズ上限**: 行列を取る op と `stat_histogram` の bins は "
                     "`mathops.MAX_ELEMENTS`(2^26 ≈ 6700 万要素)超で `ValueError`。", lang))
        lines.append("")
    # family guide —— **実在するときだけリンクする**。
    #
    # 以前は無条件に出していた。族が 10 増えた時点(2026-09-02)で、ガイドを
    # 書いていない族のノート 196 枚が**存在しないファイルへのリンク**を持つ
    # ことになると分かったので、条件つきにした。リンク切れは「あるはずの物が
    # 見つからない」で、無い節より悪い。書かれていない族は
    # :func:`families_without_a_guide` が数えて生成時に報告する(黙って
    # 消えないように)。
    if rec.get("family"):
        gp = os.path.join(DOCS, dim if dim in LEDGER_DIMS else "2d",
                          "guides", rec["family"] + ".md")
        if os.path.exists(gp):
            lines.append(T("## 詳しい使い方ガイド", lang))
            lines.append("")
            lines.append(T('- [{a0} ファミリ ガイド]({a1})', lang).format(a0=rec['family'], a1=_rel(path, gp)))
            lines.append("")
    # 背景知識ガイド(族に属さない横断的な教材)。frontmatter の ``applies_to`` が
    # この op の dim / dim+category を挙げているものだけを張る。配線し忘れは
    # :func:`guides_not_wired` が数えて生成時に報告する。
    kg = guides_for(dim, rec["category"])
    if kg:
        lines.append(T("## 背景知識ガイド(この op の手前にある物理・規約)", lang))
        lines.append("")
        for g in kg:
            lines.append(f"- [{g['stem']}]({_rel(path, g['path'])}) — {guide_title(g, lang)}")
        lines.append("")
    # sample data + references (honest pointers to the curated catalogs)
    sp = os.path.join(DOCS, "SAMPLES.md")
    rp = os.path.join(_ROOT, "docs", "REFERENCES.md")
    lines.append(T("## 参考(サンプルデータ・文献)", lang))
    lines.append("")
    lines.append(T('- [サンプルデータ カタログ(DL URL / ライセンス)]({a0}) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。', lang).format(a0=_rel(path, sp)))
    lines.append(T('- [演算子の来歴・参考文献]({a0}) — この op 族の元になった研究/手法の出典。', lang).format(a0=_rel(path, rp)))
    if rec.get("family"):
        lines.append(T("- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。", lang))
    lines.append("")
    lines.extend(_studio_lines(rec, lang))
    # worked examples
    lines.append(T("## 実行できる例(この op を実際に呼ぶ検証済みサンプル)", lang))
    lines.append("")
    if rec["examples"]:
        exdir = "examples_3d" if dim == "3d" else "examples"
        for e in rec["examples"]:
            ep = os.path.join(_ROOT, exdir, e + ".py")
            lines.append(f"- [{e}]({_rel(path, ep)}) — `py -3.11 {exdir}/{e}.py`")
    elif rec.get("examples_inherited"):
        _base = rec["examples_inherited"][0][2]
        lines.append(T("次の例は元の台帳 op `%s` を呼ぶもの。この橋渡し op は同じ実装を `fn(v, a, b)` 規約に合わせただけなので、挙動はそのまま当てはまる(呼び出し形だけ違う)。", lang) % _base)
        for exdir, e, _b in rec["examples_inherited"]:
            ep = os.path.join(_ROOT, exdir, e + ".py")
            lines.append(f"- [{e}]({_rel(path, ep)}) — `py -3.11 {exdir}/{e}.py`")
    else:
        lines.append(T("- (まだありません)", lang))
    lines.append("")
    # related ops: type-compatible successors + same-category siblings
    succ, sib = [], []
    for r2 in by_name.values():
        if r2["dim"] != dim or r2["name"] == name:
            continue
        if r2["category"] == cat and len(sib) < 8:
            sib.append(r2)
        r2in = r2["in"]
        if (out in (r2in.split(" × ") if isinstance(r2in, str) else [r2in])
                or r2in == "any" or out == "any") and len(succ) < 8:
            succ.append(r2)

    def _links(rs):
        return " · ".join(f"[{r['name']}]({_rel(path, _op_path(r))})" for r in rs) or "—"

    lines.append(T('## 型が繋がる次の op(`{a0}` を入力に取れる)', lang).format(a0=out))
    lines.append("")
    lines.append(_links(succ))
    lines.append("")
    lines.append(T('## 同カテゴリ(`{a0}`)', lang).format(a0=cat))
    lines.append("")
    lines.append(_links(sib))
    lines.append("")
    lines.append(f"---")
    lines.append(T('*Provenance: {a0}.py — {a1} operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*', lang).format(a0=rec['module'], a1=dim.upper()))
    lines.append("")
    lines.append(_COPYRIGHT)
    lines.append("")
    return "\n".join(lines)


def _op_path(rec) -> str:
    return os.path.join(DOCS, rec["dim"], _catslug(rec["category"]), rec["name"] + ".md")


#: 生成したノートだけが持つ印(frontmatter の version 行の注記)。消してよいかはこれで決める。
_GENERATED_MARK = "# fullseye lib version this note was generated for"


def prune_stale_notes(docs_root: str, written) -> list:
    """今回書かなかった生成ノートを消し、消したパスを返す。

    ★2026-10-02: op が層を移る(型を ``[]`` → ``any`` に変えて typed 層から外れる等)と、
    前の層のノート ``<dim>/<旧カテゴリ>/<name>.md`` が残り、「台帳に無いノート」
    「呼べる層に無いノート」の 2 つの門が全体スイートで初めて落ちた
    (``tb_crossing_lamp_signal``)。生成器が自分の出力の後始末をする。

    消すのは ``<docs_root>/<dim>/<cat>/<name>.md`` のうち、``guides`` 以外にあり、
    先頭 600 文字に生成の印を持ち、``written`` に無いものだけ。手書きの文書は消さない。
    """
    gone = []
    for q in sorted(glob.glob(os.path.join(docs_root, "*", "*", "*.md")),
                   key=lambda q: q.replace(os.sep, "/")):
        if os.path.basename(os.path.dirname(q)) == "guides":
            continue
        if os.path.normcase(os.path.abspath(q)) in written:
            continue
        try:
            with open(q, encoding="utf-8") as f:
                head = f.read(600)
        except OSError:
            continue
        if head.startswith("---") and _GENERATED_MARK in head:
            os.remove(q)
            gone.append(q)
    return gone


def cmd_md():
    recs, idx2d, op_fam, fam_ops = _records()
    by_name = {(r["dim"], r["name"]): r for r in recs}
    n = 0
    written = set()
    for rec in recs:
        p = _op_path(rec)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(_op_md(rec, p, by_name))
        written.add(os.path.normcase(os.path.abspath(p)))
        n += 1
    for gone in prune_stale_notes(DOCS, written):
        print(f"opdocs md: removed stale note {os.path.relpath(gone, DOCS)}")
    # ensure guides dirs exist (authored separately)
    os.makedirs(os.path.join(DOCS, "2d", "guides"), exist_ok=True)
    for _d in LEDGER_DIMS:
        os.makedirs(os.path.join(DOCS, _d, "guides"), exist_ok=True)
    print(f"opdocs md: wrote {n} per-op notes under {DOCS}")
    unwired = guides_not_wired()
    if unwired:
        print("  (背景知識ガイドに applies_to が無く、どの op からも辿れない: "
              + ", ".join(unwired) + ")", file=sys.stderr)
    bad = guides_with_unknown_targets()
    for stem, miss in bad.items():
        print(f"  (背景知識ガイド {stem} の applies_to が実在しない対象を指している: "
              + ", ".join(miss) + ")", file=sys.stderr)
    return recs


# ------------------------------------------------------------------ #
# sample-data catalog  (real download URLs / licences)
# ------------------------------------------------------------------ #

# ---- サンプルデータの利用条件(台帳 `sample_data.MANIFEST` の値を出すだけ) ----
#: 空欄・不明は「制限なし」ではなく「**調べていない**」。可と書くより強い害があるので
#: 明示的な値として持つ。
_TERMS_UNKNOWN = "要確認"

#: 商用利用。``check`` は「未確認」であって「可」ではない。
_COMMERCIAL_JA = {"yes": "可", "no": "**不可**(非商用のみ)", "check": _TERMS_UNKNOWN}

#: 成果公開(派生画像・モデルを外に出してよいか)は商用可否と**別の軸**。台帳には
#: 持たせず、**ライセンス本文が言い切っている場合だけ**ここで導出する。
_PUBLISH_FREE = ("cc0", "public domain", "u.s. government work", "unlicense")
_PUBLISH_ATTRIB = ("cc-by-4.0", "cc by 4.0")


def _publish_verdict(e: dict) -> str:
    """派生成果を公開してよいか。既定は ``要確認``。

    ★商用可否が未確認の源で公開だけ「可」になることはない —— 同じライセンス本文から
    読むのだから、公開の確かさが商用の確かさを越えられない。この歯止めが無いと
    ``empiar`` の ``"per-entry (mostly CC0/CC-BY; see entry)"`` が ``cc0`` の部分一致で
    「可」に化ける(2026-09-16 に実測)。**濁した文を確定値にしない。**
    """
    com = e.get("commercial")
    if com == "no":
        return "非商用に限る"
    if com != "yes":
        return _TERMS_UNKNOWN
    lic = (e.get("license") or "").lower()
    if any(k in lic for k in _PUBLISH_FREE):
        return "可"
    if any(k in lic for k in _PUBLISH_ATTRIB) and "-nc" not in lic:
        return "可(要表示)"
    return _TERMS_UNKNOWN


def samples_md() -> str:
    """``docs/ops/SAMPLES.md`` の中身を**書かずに**組み立てて返す。

    ★書き出しと分けてある理由(2026-09-09): 分けていないと「コミット済み ==
    生成物」の drift 検査が書けない。実際 ``tests/test_opdocs.py`` は SAMPLES.md
    について**存在と著作権行しか見ておらず**、中身が古びても素通りしていた ——
    すぐ下の fingerprint と同じ「主張だけあって実装が無い検査」の形。
    """
    out = ["# Fullseye サンプルデータ カタログ", "",
           "op の動作確認・デバッグに使える**実在**のサンプルデータ源(DL URL / ライセンス / 取得法)。"
           "同梱はせず**ユーザー DL 方式**(`fullseye` の `sample_data` / `sample_images`)。fail-closed"
           "(未取得なら明示エラー、捏造しない)。", ""]
    # 3-D / volume: real download URLs from sample_data.MANIFEST
    try:
        import sample_data as sd
        out.append("## 3-D / ボリューム(実 DL URL)")
        out.append("")
        out.append("| id | 種別 | ライセンス | 商用利用 | 成果公開 | アクセス | 出典 / DL URL |")
        out.append("|----|------|-----------|---------|---------|----------|----------------|")
        for e in sd.catalog():
            url = e.get("url") or e.get("source_page") or ""
            out.append(f"| `{e.get('id','')}` | {e.get('category','')} "
                       f"| {e.get('license') or _TERMS_UNKNOWN} "
                       f"| {_COMMERCIAL_JA.get(e.get('commercial',''), _TERMS_UNKNOWN)} "
                       f"| {_publish_verdict(e)} "
                       f"| {e.get('access','')} | <{url}> |")
        out.append("")
        out.append("**3 つの軸は別もの**: 「手元で使う」(アクセス)・「商用に使う」"
                   "(商用利用)・「派生画像やモデルを外に出す」(成果公開)。"
                   f"**{_TERMS_UNKNOWN}** は「制限が無い」ではなく"
                   "**こちらで条件を確認していない**という意味 —— 出典ページの規約を"
                   "読んでから使ってください。成果公開はライセンス本文が言い切っている"
                   "ものだけ「可」にしてあり、それ以外は既定で要確認です。")
        out.append("")
        out.append("取得: `py -3.11 -c \"import sample_data; sample_data.download('bunny', yes=True)\"` "
                   "(`access=direct` のみ自動 DL、`gated`/`info` は出典ページから手動)。", )
        out.append("")
    except Exception as e:
        out.append(f"(sample_data 利用不可: {e})\n")
    # 2-D images: skimage.data (BSD/public) + synthetic own-work
    try:
        import sample_images as si
        entries = si.entries() if hasattr(si, "entries") else [{"name": n} for n in si.names()]
        out.append("## 2-D 画像(skimage.data(BSD/public)+ 合成)")
        out.append("")
        out.append("| name | 出典 | ライセンス |")
        out.append("|------|------|-----------|")
        for e in entries:
            out.append(f"| `{e.get('name','')}` | {e.get('source','')} | {e.get('licence', e.get('license',''))} |")
        out.append("")
        out.append("2-D は外部 DL 不要(`skimage.data` は pip 導入済、合成は自作)。"
                   "`import sample_images; sample_images.load('<name>')` で取得。", )
        out.append("")
    except Exception as e:
        out.append(f"(sample_images 利用不可: {e})\n")
    out.append("---")
    out.append(_COPYRIGHT)
    out.append("")
    return "\n".join(out)


def cmd_samples():
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "SAMPLES.md"), "w", encoding="utf-8") as f:
        f.write(samples_md())
    print(f"opdocs samples: wrote {os.path.join(DOCS, 'SAMPLES.md')}")


# ------------------------------------------------------------------ #
# auto TOC  (walks the folder hierarchy)
# ------------------------------------------------------------------ #

def _md_title(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("# "):
                    return line[2:].strip()
    except OSError:
        pass
    return os.path.splitext(os.path.basename(path))[0]


def _walk_ops(dim: str):
    """category -> sorted [op names] for a dimension, from the folder tree."""
    base = os.path.join(DOCS, dim)
    cats = {}
    if not os.path.isdir(base):
        return cats
    for cat in sorted(os.listdir(base)):
        cdir = os.path.join(base, cat)
        if not os.path.isdir(cdir) or cat == "guides":
            continue
        ops_ = sorted(os.path.splitext(f)[0] for f in os.listdir(cdir) if f.endswith(".md"))
        if ops_:
            cats[cat] = ops_
    return cats


def cmd_toc():
    from fullseye._name_upgrades import discovery_rows, source_name

    written = 0
    dims = [d for d in ("2d", "3d", *LEDGER_DIMS)
            if os.path.isdir(os.path.join(DOCS, d))]
    # per-dimension INDEX
    dim_counts = {}
    dim_cats = {}
    for dim in dims:
        cats = _walk_ops(dim)
        cats = {cat: [r["name"] for r in discovery_rows({"name": op, "dim": dim} for op in names)]
                for cat, names in cats.items()}
        cats = {cat: names for cat, names in cats.items() if names}
        total = sum(len(v) for v in cats.values())
        dim_counts[dim] = (len(cats), total)
        dim_cats[dim] = {c: len(v) for c, v in cats.items()}
        out = [f"# {dim.upper()} operator help — {total} ops in {len(cats)} categories", "",
               "自動生成(`tools/opdocs.py toc`)。フォルダ階層 `docs/ops/" + dim + "/<category>/<op>.md` を走査。", ""]
        guides = sorted(_guide_files(os.path.join(DOCS, dim, "guides", "*.md")))
        kstems = {g["stem"] for g in knowledge_guides()}
        for _head, _sel in (("## ファミリ使い方ガイド(用途→op の教材)", False),
                            ("## 背景知識ガイド(op の手前にある物理・規約)", True)):
            group = [g for g in guides
                     if (os.path.splitext(os.path.basename(g))[0] in kstems) is _sel]
            if not group:
                continue
            out.append(_head)
            out.append("")
            for g in group:
                stem = os.path.splitext(os.path.basename(g))[0]
                # 実在する訳だけを言語リンクで添える(docs/I18N.md「その頁に実在する言語だけ」)
                langs = "".join(" · [%s](guides/%s.%s.md)" % (LANG_NAMES.get(c, c), stem, c)
                                for c in guide_translations(g))
                out.append(f"- [{stem}](guides/{stem}.md) — {_md_title(g)}{langs}")
            out.append("")
        out.append("## カテゴリ")
        out.append("")
        for cat in sorted(cats):
            out.append(f"### {cat} ({len(cats[cat])})")
            out.append("")
            out.append(" · ".join(f"[{op}]({cat}/{source_name(op)}.md)" for op in sorted(cats[cat])))
            out.append("")
        out.append("---")
        out.append(_COPYRIGHT)
        out.append("")
        with open(os.path.join(DOCS, dim, "INDEX.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(out))
        written += 1
    # top INDEX
    try:
        recs, *_ = _records()
        fp = _registry_fingerprint(recs)
    except Exception:
        fp = "?"
    # ★入口は 6 言語で出す(2026-09-09)。葉(Studio の op ヘルプ)は 6 言語
    #   10,191 ページあるのに、**そこへ導く索引が日本語だけ**だった —— 訳は
    #   在るのに辿り着けない、という形の欠落。枠の文言は `T()` に載せるので、
    #   対訳の穴は既存の門(test_chrome_translation_table_has_no_holes)が見る。
    for lang in LANGS:
        top = _top_index_lines(lang, fp, dims, dim_counts, dim_cats)
        name = "INDEX.md" if lang == "ja" else f"INDEX.{lang}.md"
        with open(os.path.join(DOCS, name), "w", encoding="utf-8") as f:
            f.write("\n".join(top))
        written += 1
    print(f"opdocs toc: wrote {written} INDEX.md ({', '.join(f'{d}:{dim_counts[d][1]}ops' for d in dims)}) "
          f"fp={fp}")


def _lang_nav(current: str) -> str:
    """言語の切り替え行。**どの言語版にも同じ行を置く**ので、どこからでも移れる。"""
    out = []
    for code in LANGS:
        label = LANG_NAMES.get(code, code)
        if code == current:
            out.append(f"**{label}**")
        else:
            out.append(f"[{label}](./{'INDEX.md' if code == 'ja' else 'INDEX.%s.md' % code})")
    return " · ".join(out)


def _top_index_lines(lang, fp, dims, dim_counts, dim_cats=None):
    top = [f"<!-- fullseye {_VERSION} · op-registry fingerprint {fp} · generated by tools/opdocs.py -->",
           "<!-- md(このコーパス)と code(op レジストリ)の版接続: この fingerprint が live レジストリと -->",
           "<!-- 一致することを CI drift テストが強制する(再生成==commit 済み)。手編集しないこと。 -->",
           T("# Fullseye Operator Docs — AI 使い方コーパス", lang), "",
           _lang_nav(lang), "",
           T("**fullseye {a0}** の op ドキュメント。op ごとの使い方を Markdown で1件1ファイル"
             "(RAD コーパス形状)に持ち、Studio の HTML ヘルプはここから一括変換で生成する"
             "(`tools/opdocs.py html`)。この目次はフォルダ階層から自動生成。",
             lang).format(a0=_VERSION), ""]
    for dim in dims:
        nc, nt = dim_counts[dim]
        top.append(T("- [{a0} operators](./{a1}/INDEX.md) — {a2} ops / {a3} categories", lang)
                   .format(a0=dim.upper(), a1=dim, a2=nt, a3=nc))
        # ★2026-10-15: 族の名前だけでは中身が分からない。`drive`(694)は研磨(polish)・粉末 X 線回折
        #   (pxrd)・触覚(tac*)・peg-in-hole を抱え、`optics` は材料表(matprop)・ファイバ(fiber)・
        #   センサーの特性(sensorchar)を抱える —— 族名で選ぶ読み手は、それらを開かずに「無い」と言う。
        #   入口でカテゴリ名を全部見せる(名前は識別子なので訳さない。各カテゴリはその族の INDEX の節)。
        if dim_cats and dim_cats.get(dim):
            top.append("  - " + " · ".join(
                "[`%s`](./%s/INDEX.md#%s) %d" % (c, dim, re.sub(r"[^\w\- ]", "", ("%s (%d)" % (c, n)).lower())
                                                    .replace(" ", "-"), n)
                for c, n in sorted(dim_cats[dim].items())))
    top.append(T("- [サンプルデータ カタログ(DL URL / ライセンス)](./SAMPLES.md)", lang))
    top.append(T("- [演算子の来歴・参考文献](../REFERENCES.md)", lang))
    # ★2026-09-15: 用途から引く索引(docs/CAPABILITIES.md)へ**ここから**送る。文書だけを
    #   渡した AI が 1 回目に見つけられなかったのは、この目次にも AI_RAG_GUIDE にも
    #   導線が無かったから。
    top.append(T("- [用途から引く(推奨パイプライン / 代替 / 限界 / 実寸校正)](../CAPABILITIES.md)", lang))
    top.append("")
    top.append(T("## 使い方(assistant 向け)", lang))
    top.append("")
    top.append(T("0. 用途が決まっているなら、先に [CAPABILITIES.md](../CAPABILITIES.md) で"
                 "課題 → op 連鎖(型が繋がることを検査済み)を引く。", lang))
    # ★ここは長く `2d/guides/` だけを指していて、光学・PIV・トモグラフィ等
    #   30 ファミリのガイドへ読み手を一度も送っていなかった(2026-09-09 修正)。
    top.append(T("1. まず上の一覧で**ファミリ**を選ぶ(`2d`/`3d` だけでなく、光学・PIV・"
                 "トモグラフィ等の計測ファミリにそれぞれ固有の op がある)。", lang))
    top.append(T("2. そのファミリの**使い方ガイド**(`<family>/guides/`)を読む。", lang))
    top.append(T("3. 各 op ノートの**データ種 `in → out`** が繋がるように連鎖を組む。", lang))
    top.append(T("4. 挙動が不確かなら、そのノートの**実行できる例**を走らせて GT 出力で確かめる。", lang))
    top.append("")
    top.append("---")
    top.append(_COPYRIGHT)
    top.append("")
    return top


# ------------------------------------------------------------------ #
# RAG skill corpus map  (generated — the skill must not describe itself
# from memory; it did, and was wrong by half)
# ------------------------------------------------------------------ #
#
# ``skills/fullseye-ops/SKILL.md`` is the retrieval skill an assistant loads to
# use this repo as its knowledge base. On 2026-09-09 it claimed "~1000 operators
# (2-D: 731, 3-D: 265)" and listed exactly two corpus directories — while the
# corpus held 1912 notes in 32 families. An assistant following it would never
# open ``optics/``, ``piv/``, ``tomography/`` or ``interferometry/``: the
# families that are the reason this library exists. Nothing counted, so nothing
# noticed. The map below is therefore **walked off the shipped corpus**, and a
# test refuses any drift between the two.

_SKILL_BEGIN = ("<!-- opdocs:corpus-map begin — generated by `tools/opdocs.py skill`; "
                "do not edit by hand -->")
_SKILL_END = "<!-- opdocs:corpus-map end -->"
_SKILL_MD = os.path.join(_ROOT, "skills", "fullseye-ops", "SKILL.md")
_SKILL_TEMPLATE_MD = os.path.join(_ROOT, "fullseye", "skill_template", "SKILL.md")

#: Families whose subject is *physical measurement* rather than generic image
#: manipulation — the reason to reach for this library instead of OpenCV.
#: Authored on purpose: size cannot tell you what a family is *about* (ranking by
#: note count nominates `annotate` and `gfx2d`, which are drawing utilities).
#: ``cmd_skill`` fails closed if one of these names is no longer in the corpus,
#: so a rename cannot leave the claim standing over an empty directory.
_MEASUREMENT_FAMILIES = ("optics", "piv", "tomography", "interferometry",
                         "lightfield", "photon", "rangedoppler", "acoustics",
                         "specular", "dem", "astrostack", "motionmag",
                         "imgforensics", "roughness", "quat")


def corpus_families():
    """Walk ``docs/ops/`` → ``[(family, ops, categories, guides), ...]``.

    Deliberately filesystem-only: no registry import. The question this answers
    is "what does the corpus a reader actually receives contain", which is not
    the same question as "what is registered" — the two have already disagreed
    (see ``feedback_registered_only_gates_miss_unregistered``).
    """
    fams = []
    for dim in [d for d in ("2d", "3d", *LEDGER_DIMS)
                if os.path.isdir(os.path.join(DOCS, d))]:
        cats = _walk_ops(dim)
        fams.append((dim, sum(len(v) for v in cats.values()), len(cats),
                     len(_guide_files(os.path.join(DOCS, dim, "guides", "*.md")))))
    return fams


def skill_corpus_map() -> str:
    """The generated block that tells the skill how big its corpus is."""
    fams = corpus_families()
    total = sum(f[1] for f in fams)
    guides = sum(f[3] for f in fams)
    core = [f for f in fams if f[0] in ("2d", "3d")]
    spec = sorted((f for f in fams if f[0] not in ("2d", "3d")),
                  key=lambda f: (-f[1], f[0]))
    core_n = sum(f[1] for f in core)
    listing = " · ".join("**%s** %d" % (f[0], f[1]) for f in core + spec)
    sizes = {f[0]: f[1] for f in fams}
    missing = [n for n in _MEASUREMENT_FAMILIES if n not in sizes]
    if missing:
        raise SystemExit(
            "corpus map names families that are not in docs/ops: %s — a family was "
            "renamed or removed; update _MEASUREMENT_FAMILIES (fail-closed: refusing "
            "to describe a corpus that is not there)" % ", ".join(missing))
    headline = sorted(_MEASUREMENT_FAMILIES, key=lambda n: (-sizes[n], n))
    headline_n = sum(sizes[n] for n in headline)
    return "\n".join([
        _SKILL_BEGIN,
        "",
        f"Fullseye ships **{total} operator notes** in **{len(fams)} families** — one "
        f"generated Markdown note per registered operator — plus **{guides} family "
        "guides**. **The notes are the knowledge base**: retrieve first, then write code.",
        "",
        "| What | Where |",
        "|---|---|",
        "| Per-op note (contract, call form, HALCON alias, references, related ops) | "
        "`docs/ops/<family>/<category>/<op>.md` |",
        "| Table of contents, per family | `docs/ops/<family>/INDEX.md` |",
        "| Top-level table of contents (all families, with counts) | `docs/ops/INDEX.md` |",
        "| **Task → op chain** (recommended pipeline with type-checked chaining, alternatives, "
        "limits, real-world calibration) — start here when the task is known | "
        "`docs/CAPABILITIES.md`, one file per task under `docs/capabilities/` |",
        "| Op discovery API (search / chain / inputs): `fs.op_find`, `fs.op_assist`, `fs.op_path`, "
        "`fs.op_producers`, `fs.op_accepts`; CLI `fullseye has <op>` | `fullseye` facade |",
        "| Family how-to guides (math + mermaid + citations) | "
        "`docs/ops/<family>/guides/<name>.md` |",
        "| Sample-data catalog (real download URLs, licences) | `docs/ops/SAMPLES.md` |",
        "| Machine index of the registry | `docs/OP_INDEX.json` |",
        "| Maturity ledger (how far each capability is actually validated) | "
        "`docs/MATURITY.md`, `docs/maturity.json` |",
        "| Ground-truth-checked runnable examples | `examples/*.py`, `examples_3d/*.py` |",
        "",
        f"**The {len(fams)} families, by size:**",
        "",
        listing + ".",
        "",
        f"★ `2d` and `3d` hold {core_n} of the {total} notes, so **grepping only those "
        f"two directories misses {total - core_n}**. Among what it misses are the "
        f"{len(headline)} physical-measurement families ({headline_n} notes) that are "
        "the reason to reach for this library instead of a general-purpose CV package: "
        + ", ".join("`%s` (%d)" % (n, sizes[n]) for n in headline)
        + ". Start at `docs/ops/INDEX.md`, which lists every family with its size.",
        "",
        _SKILL_END,
    ])


def cmd_skill():
    """Rewrite the generated corpus map inside the RAG skill (and its wheel template)."""
    block = skill_corpus_map()
    fams = corpus_families()
    total = sum(f[1] for f in fams)
    with open(_SKILL_MD, encoding="utf-8") as f:
        md = f.read()
    if _SKILL_BEGIN not in md or _SKILL_END not in md:
        raise SystemExit(
            "%s has no opdocs:corpus-map markers — add them around the corpus map "
            "(fail-closed: refusing to guess where the generated block belongs)" % _SKILL_MD)
    head, rest = md.split(_SKILL_BEGIN, 1)
    _old, tail = rest.split(_SKILL_END, 1)
    out = head + block + tail
    out, replacements = re.subn(
        r"(?<=with )\d+(?= notes the\n  thing you need usually exists\.)",
        str(total), out,
    )
    if replacements != 1:
        raise SystemExit(
            "skill corpus summary count was not found exactly once "
            "(fail-closed: refusing to leave a hand-written count stale)"
        )
    for path in (_SKILL_MD, _SKILL_TEMPLATE_MD):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(out)
    print("opdocs skill: wrote corpus map (%d notes / %d families) to skill + wheel template"
          % (total, len(fams)))


# ------------------------------------------------------------------ #
# bulk Markdown -> Studio HTML  (derived; never authored twice)
# ------------------------------------------------------------------ #

_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
#: コードスパン。★``…``(RST / docstring の二重バッククォート)を `…` より**先に**試す。
#: 2026-10-07 まで `([^`]+)` だけで、``p`` measures … ``p`` が「`` の 2 文字目と次の ``
#: の 1 文字目」で組まれ、コードと散文が**反転して**表示されていた(英語版 3,153 枚中
#: 約 2,800 枚)。前に付いた RST ロール(:func:`x` など)は飲み込み、対象名だけをコードで出す
#: (733 枚で ``:func:`` が生で見えていた)。
_ROLE_NAMES = ("func|class|mod|meth|data|attr|exc|obj|const|ref|doc|term|math|file|envvar|"
               "option|kbd|samp|abbr|any|attribute|method|function|module|py:[a-z]+")
_ICODE = re.compile(r"(?P<role>:(?:%s):)?(?:``(?P<dbl>.+?)``|`(?P<sgl>[^`]+)`)" % _ROLE_NAMES)
#: 太字。中身にコードスパンを含められるよう、コードは**先に**置き換え記号へ退避してから当てる
#: (以前は `([^*]+)` をコードで割った断片に当てていたので、``**complex input raises
#: `ValueError`**`` が ``**`` ごと生で出ていた)。前後が英数字の ``**`` は冪乗(``x**2``)。
#: 閉じ側は「直前も直後も英数字」だけを拒む —— ``強調する**S字`` は太字の閉じ。
#: ``*slopes***`` のように星が続くときは最後の 2 つで閉じる。
_BOLD = re.compile(r"(?<![A-Za-z0-9_*])\*\*(?![\s*])(.+?)(?<!\s)\*\*(?!\*)"
                   r"(?:(?<![A-Za-z0-9_]\*\*)|(?![A-Za-z0-9_]))")
#: 散文中の冪乗 ``x**2`` / ``(1 - lam) ** (2 i)``、引数説明の ``**kwargs:``。太字の記号ではない。
_POWER = re.compile(r"[A-Za-z0-9_)\]]\*\*[A-Za-z0-9_(]|\s\*\*\s|\*\*(?=[A-Za-z_]\w*:\s)")
#: 退避記号(私用領域)。コード = U+E000 n U+E001、リンク = U+E002 n U+E003。
_PH_CODE = re.compile("\ue000(\\d+)\ue001")
_PH_LINK = re.compile("\ue002(\\d+)\ue003")
_PH_ANY = re.compile("[\ue000-\ue004]")
#: Markdown のエスケープ ``\*``(太字の中の * など)。U+E004 に退避して最後に ``*`` へ戻す。
_PH_STAR = "\ue004"


def _rewrite_link(text: str, target: str) -> str:
    """Map a Markdown link target to a Studio QTextBrowser scheme.

    Corpus-navigation docs (SAMPLES/REFERENCES/INDEX) have no Studio handler and would
    mis-route to a bogus op card, so they render as plain text (their working relative
    links live on in the Markdown corpus for GitHub/Obsidian/RAD)."""
    t = target
    stem = os.path.splitext(os.path.basename(t))[0]
    if t.endswith(".md") and stem in ("SAMPLES", "REFERENCES", "INDEX"):
        return _spans(text)          # 飛べないが、`code` の見た目は保つ
    if t.endswith(".py") and "examples_3d/" in t:
        href = "example3d:" + stem
    elif t.endswith(".py") and "examples/" in t:
        href = "example2d:" + stem
    elif t.endswith(".md") and "/guides/" in t:
        href = "guide2d:" + stem
    elif t.endswith(".md"):                     # sibling op note
        href = "op:" + stem
    else:
        href = t
    return (f'<a style="color:{_CODE}" href="{_html.escape(href, quote=True)}">'
            f'{_spans(text)}</a>')


def _role_target(t: str) -> str:
    """RST ロールの中身 → 表示する名前。

    ``~pkg.mod.fn`` は末尾の ``fn``、``表示 <target>`` は ``表示``、先頭の ``!`` / ``.``
    は落とす(Sphinx と同じ見え方)。
    """
    t = t.strip()
    m = re.match(r"^(.*?)\s*<([^<>]+)>$", t)
    if m and m.group(1):
        return m.group(1)
    if t.startswith("~"):
        return t[1:].rsplit(".", 1)[-1]
    return t.lstrip("!.") or t


def _spans(s: str) -> str:
    """Code spans (``…`` / `…` / :role:`…`) + bold, on text whose links are already cut.

    コードを先に退避記号へ置き換えてから太字を当て、最後に戻す —— 太字の中のコード
    (``**raises `ValueError`**``)も、コードの中の ``**``(``a**2``)も壊れない。
    """
    codes = []

    def _cut(m):
        dbl = m.group("dbl")
        body = dbl if dbl is not None else m.group("sgl")
        if dbl is not None and len(body) > 2 and body[0] == " " and body[-1] == " ":
            body = body[1:-1]                      # CommonMark: `` `x` `` の両端 1 空白
        if m.group("role"):
            body = _role_target(body)
        codes.append(f'<code style="color:{_CODE}">{_html.escape(body)}</code>')
        return "\ue000%d\ue001" % (len(codes) - 1)

    t = _ICODE.sub(_cut, s.replace("\ue000", "").replace("\ue001", ""))
    t = t.replace("\\*", _PH_STAR)
    out, pos = [], 0
    for m in _BOLD.finditer(t):
        out.append(_html.escape(t[pos:m.start()]))
        out.append("<b>" + _html.escape(m.group(1)) + "</b>")
        pos = m.end()
    out.append(_html.escape(t[pos:]))
    return _PH_CODE.sub(lambda m: codes[int(m.group(1))], "".join(out)).replace(_PH_STAR, "*")


def _inline(s: str) -> str:
    """★リンクを**先に**切る。

    2026-09-06 まで逆で、コードスパンを先に切っていた。すると
    ``[`../../SAMPLES.md`](../../SAMPLES.md)`` は ``[`` / コード / ``](...)`` の
    3 つに割れ、リンクの正規表現がどの断片にも当たらない。結果、Studio の
    ヘルプに **Markdown が生のまま** ``[…](…)`` と表示されていた(60 ページ)。
    リンクを先に取り出し、その**表示文字列の中で**コードスパンと太字を処理する。

    取り出したリンクは退避記号で残すので、``**[x](y) を見よ**`` のように太字が
    リンクをまたいでも太字の組が割れない(2026-10-07)。
    """
    links = []

    def _cut(m):
        links.append(_rewrite_link(m.group(1), m.group(2)))
        return "\ue002%d\ue003" % (len(links) - 1)

    t = _LINK.sub(_cut, _PH_ANY.sub("", s))
    return _PH_LINK.sub(lambda m: links[int(m.group(1))], _spans(t))


def _bold_escape(s: str) -> str:
    pos = 0
    buf = []
    for m in _BOLD.finditer(s):
        buf.append(_html.escape(s[pos:m.start()]))
        buf.append(f"<b>{_html.escape(m.group(1))}</b>")
        pos = m.end()
    buf.append(_html.escape(s[pos:]))
    return "".join(buf)


#: 段落の行をつなぐときに空白を入れない文字(かな・漢字・ハングル・全角記号)。
_WIDE = re.compile(r"[　-〿぀-ヿ㐀-鿿가-힯＀-￯]")
#: numpy 流の欄見出し ``name : type``(散文の行に「 : 」はまず現れない)。
_FIELD_LINE = re.compile(r"^[\w.*\[\], ]{1,60} : \S")
#: 「注意: …」「Note: …」のような短い見出し語で始まる行 —— 新しい段落を始める。
_LABEL_LINE = re.compile(r"^(?:[^\s:：`*\[(]{1,16}|\*\*[^*]{1,40}\*\*)\s?[:：]")
#: 箇条書き(記号・番号)。
_ITEM_LINE = re.compile(r"^(?:[-*•]|\d{1,3}[.)]|\(\d{1,3}\))\s")
#: RST の見出し下線(``Parameters`` / ``----------``)。``---`` 単独は水平線として先に処理済み。
_UNDERLINE = re.compile(r"^[-=~^]{3,}$")
#: 揃えのための連続空白(表・数式の桁揃え)。こういう行は 1 行ずつ残す。
_ALIGNED = re.compile(r"\S {3,}\S")
_HEADING = re.compile(r"^#{1,6} ")

#: 図(JPEG = docs サイトに置く段階図・複数入力)の alt は英語で 1 つ(6 言語で図を共有する)。
#: リンクの**表示文字列**としては読み手の言語で出す。キーは原文(日本語)。
_FIG_KIND_JA = {
    "knob a sweep": "つまみ a を振った図",
    "knob b sweep": "つまみ b を振った図",
    "stages": "段階の図",
    "other inputs": "別の画像での出力",
    "animation": "動き(GIF)",
}


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _unbalanced(text: str) -> bool:
    """行末で ``…`` / `…` / ``**`` が閉じていないか(= 次の行へまたいでいる)。

    docstring は字下げの深い行(引数説明)の中でもコードや太字を折り返す
    (``dict: ``{"center": (3,),`` ↵ ``"r": float}````)。閉じていない行は、字下げの
    規則より優先して次の行とつなぐ —— 割ると両方の断片でバッククォートが生で出る。
    """
    if text.count("``") % 2:
        return True
    if text.replace("``", "").count("`") % 2:
        return True
    # 組になった太字を先に外し、残った ``**`` から冪乗(``x**2``)を除いて数える
    # (``0.5095**(相対`` のように閉じ記号の直後が ASCII 括弧の日本語もあるので、
    # 冪乗の判定は組を外した**後**の残りにだけ当てる)。
    # ★置き換えは描画時と同じ退避記号で(空白にすると ``**raises `ValueError`**`` の閉じの
    #   直前が空白になって太字の組が外れず、英字にすると ``**name**`(a)``` の閉じの直後が
    #   英字になって外れない —— どちらも「閉じていない」と誤判定して次の箇条書きを飲み込んだ)。
    rest = _BOLD.sub("\ue000", _ICODE.sub("\ue000", text.replace("\\*", "\ue000")))
    stars = rest.count("**") - len(_POWER.findall(rest))
    return stars % 2 == 1


def _join(a: str, b: str) -> str:
    """段落の 2 行をつなぐ。日本語どうし・全角記号の前後は空白を入れない。"""
    if not a or not b:
        return a or b
    if _WIDE.match(a[-1]) and (_WIDE.match(b[0]) or b[0] in "(「"):
        return a + b
    if a[-1] in "、。，．」』）】" or b[0] in "、。，．」』）】":
        return a + b
    return a + " " + b


def _prose_margins(lines):
    """各行の「散文の左端」(節ごと)。

    docstring は ``__doc__`` のまま貼られているものが多く、1 行目だけが左端 0・
    残りが 4 字下げ、という形をしている(``inspect.cleandoc`` が 1 行目を除いて
    字下げを測るのと同じ事情)。そこで節(見出し・水平線・コード塊で区切る)ごとに、
    **2 行以上ある段落の 2 行目以降**の最小字下げを左端とする。これより深い行は
    数式や引数説明の字下げなので段落にはつながない。
    """
    marg = [0] * len(lines)
    sec = []

    def close():
        runs, cur = [], []
        for i in sec:
            if lines[i].strip():
                cur.append(i)
            elif cur:
                runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        cands = [min(_indent(lines[i]) for i in r[1:]) for r in runs if len(r) > 1]
        m = min(cands) if cands else 0
        for i in sec:
            marg[i] = m
        sec.clear()

    in_code = False
    for i, line in enumerate(lines):
        st = line.strip()
        if st.startswith("```"):
            if not in_code:
                close()
            in_code = not in_code
            continue
        if in_code:
            continue
        if _HEADING.match(st) or st == "---":
            close()
            continue
        sec.append(i)
    close()
    return marg


def _math_html(source: str, math: str, lang: str) -> str:
    """数式の段落。組めない式は原文を枠に入れる。"""
    import formula_ops
    found = formula_ops.formula_html(source, math)
    return "<p>%s</p>" % found if found else _math_source(source, lang)


def _math_source(source: str, lang: str) -> str:
    """組めない式: 原文を見出しつきの枠で出す。"""
    return (f'<p style="color:{_MUTE};font-size:11px;margin:6px 0 0 0">{_html.escape(T("数式(LaTeX)(ソース):", lang))}</p>'
            f'<pre style="background:#12141b;border:1px solid #2c313f;padding:6px;color:{_CODE}">' + _html.escape(source) + "</pre>")


def md_to_html(md: str, lang: str = "ja", math: str = "latex") -> str:
    """Convert the controlled Markdown subset we emit into Studio's inline-styled HTML.

    ``lang`` は**枠の文言**(図の種類・ボタン・Mermaid/数式のラベル)の言語。本文は
    呼び出し側が ``lang`` で組み立てた Markdown をそのまま使う。

    ``math`` は ``$$...$$`` と ```` ```math ```` の出し方: ``"latex"``(LaTeX のまま。Studio が頁を開く時に
    ``formula_ops.typeset_page`` で組む。書庫が 7 言語ぶん太らない)、``"svg"``(線の絵)、``"mathml"``(ブラウザだけ)。組めない式と日本語の字を含む式は、今まで通り原文を枠に入れて出す。

    ★段落: Markdown と同じく**空行が段落の区切り**で、段落内の改行は 1 つの ``<p>``
    につなぐ(2026-10-07 まで docstring の折り返し 1 行ごとに ``<p>`` を出しており、
    文の途中で段落が切れていた)。箇条書き・表・doctest・桁揃えの行・字下げの深い行
    (数式・引数説明)は今まで通り 1 行ずつ出す。
    """
    lines = md.split("\n")
    # strip frontmatter -> render as a muted meta line
    meta = {}
    if lines and lines[0].strip() == "---":
        j = 1
        while j < len(lines) and lines[j].strip() != "---":
            if ":" in lines[j]:
                k, v = lines[j].split(":", 1)
                meta[k.strip()] = v.strip()
            j += 1
        lines = lines[j + 1:]
    margins = _prose_margins(lines)
    out = []
    in_code = False
    code_lang = ""
    code_buf = []
    # 段落のバッファ: 種類("p" / "item")、行の字下げ、つなげてよいか
    para = {"kind": None, "text": "", "indent": 0, "open": False, "lines": 0}

    def flush():
        k, t = para["kind"], para["text"]
        if k in ("p", "quote"):
            out.append(f"<p>{_inline(t)}</p>")
        elif k == "item":
            if t.startswith("- ") or t.startswith("* ") or t.startswith("• "):
                out.append(f'<p style="margin:2px 0 2px 12px">• {_inline(t[2:])}</p>')
            else:
                out.append(f'<p style="margin:2px 0 2px 12px">{_inline(t)}</p>')
        para.update(kind=None, text="", indent=0, open=False, lines=0)

    def start(kind, text, indent, open_=True):
        flush()
        para.update(kind=kind, text=text, indent=indent, open=open_, lines=1)

    dollars = None                                       # $$ の中にいる間は、式の行の並び
    for idx, line in enumerate(lines):
        st = line.strip()
        if not in_code and (dollars is not None or st.startswith("$$")):
            if dollars is None:
                flush()
                dollars, st = [], st[2:]
            ends = st.endswith("$$")
            dollars.append(st[:-2] if ends else st)
            if ends or idx == len(lines) - 1:
                source, dollars = "\n".join(dollars).strip(), None
                out.append(_math_html(source, math, lang))
            continue
        if st.startswith("```"):
            flush()
            if in_code:
                # mermaid / math: QTextBrowser can't render these, so we keep the source
                # in a labelled block (Markdown-native viewers — GitHub/Obsidian/RAD — do render).
                label = ""
                if code_lang == "program":
                    # Studio でそのまま走るプログラム。手書きヘルプ(gaussian 等)と
                    # 同じ `sample:` / `run:` スキームでボタンにする。
                    import urllib.parse as _up
                    prog = chr(10).join(code_buf)   # ← パッチ時の \n 事故の再発防止で chr(10)
                    enc = _up.quote(prog, safe="")
                    out.append(f'<pre style="background:#12141b;border:1px solid #2c313f;'
                               f'padding:6px;color:{_CODE}">' + _html.escape(prog) + "</pre>"
                               # ボタンの文言は読み手の言語で(2026-10-07 まで英語固定で、
                               # 中・韓・独の頁にも英語のボタンが出ていた)。
                               f'<p><a style="color:{_AMBER}" href="sample:{enc}">'
                               + _html.escape(T("▸ このパイプラインを読み込む", lang)) + "</a>"
                               f' &nbsp;·&nbsp; <a style="color:{_AMBER}" href="run:{enc}">'
                               + _html.escape(T("読み込んで実行", lang)) + "</a></p>")
                    code_buf = []
                    in_code = False
                    code_lang = ""
                    continue
                if code_lang == "math":
                    source = "\n".join(code_buf)
                    out.append(_math_html(source, math, lang))
                    code_buf, in_code, code_lang = [], False, ""
                    continue
                if code_lang == "mermaid":
                    kind = T("Mermaid 図(ソース):", lang)
                    label = (f'<p style="color:{_MUTE};font-size:11px;margin:6px 0 0 0">'
                             f'{_html.escape(kind)}</p>')
                out.append(label + f'<pre style="background:#12141b;border:1px solid #2c313f;'
                           f'padding:6px;color:{_CODE}">' + _html.escape("\n".join(code_buf)) + "</pre>")
                code_buf = []
                in_code = False
                code_lang = ""
            else:
                in_code = True
                code_lang = st[3:].strip().lower()
            continue
        if in_code:
            code_buf.append(line)
            continue
        if not st:
            flush()
            continue
        if st.startswith("![") and "](" in st:
            flush()
            # 図。生成物は docs/ 相対のまま、ヘルプでは op_help/fig/<file> を指す
            # (studio.py が表示時に絶対 file:// へ直す)。
            alt = st[2:st.index("](")]
            src = st[st.index("](") + 2:].rstrip(")")
            base_ = os.path.basename(src)
            if base_.endswith(".jpg"):
                # 段階図・複数入力(JPEG)は wheel に同梱しない(全 op ぶんで PyPI の
                # 上限 100 MB を超える)。docs サイトへのリンクにする。
                url = "https://furuse.work/ops/_fig/" + base_
                opn, _, kind_en = alt.partition(": ")
                label = alt
                if kind_en in _FIG_KIND_JA:
                    label = "%s: %s" % (opn, T(_FIG_KIND_JA[kind_en], lang))
                out.append(f'<p>▸ <a style="color:{_TEAL}" href="{url}">{_html.escape(label)}</a> '
                           f'<span style="color:#8b91a0;font-size:11px">'
                           f'{_html.escape(T("(docs サイト)", lang))}</span></p>')
                continue
            out.append(f'<p><img src="fig/{_html.escape(base_, quote=True)}" '
                       f'alt="{_html.escape(alt, quote=True)}"></p>')
            continue
        if st == "---":
            flush()
            out.append('<hr style="border:0;border-top:1px solid #2c313f">')
            continue
        if st.startswith("#### "):
            flush()
            out.append(f'<h4 style="color:{_TEAL};margin:6px 0 2px 0">{_inline(st[5:])}</h4>')
            continue
        if st.startswith("### "):
            flush()
            out.append(f'<h3 style="color:{_TEAL};margin:8px 0 2px 0">{_inline(st[4:])}</h3>')
            continue
        if st.startswith("## "):
            flush()
            out.append(f'<h3 style="color:{_TEAL};margin:10px 0 2px 0">{_inline(st[3:])}</h3>')
            continue
        if st.startswith("# "):
            flush()
            out.append(f'<h2 style="color:{_AMBER};margin:0 0 4px 0">{_inline(st[2:])}</h2>')
            continue
        ind = _indent(line)
        eff = max(0, ind - margins[idx])
        if para["kind"] and _unbalanced(para["text"]):
            # コード・太字が行をまたいでいる —— 字下げに関係なくつなぐ
            para["text"] = _join(para["text"], st)
            para["lines"] += 1
            continue
        if st.startswith(">") and not st.startswith(">>>"):
            # 引用(ガイドの > 行・訳の断り書き)。続く > 行は 1 つの引用段落につなぐ。
            if para["kind"] == "quote" and para["open"]:
                para["text"] = _join(para["text"], st[1:].strip())
                para["lines"] += 1
            else:
                start("quote", st, ind)
            continue
        if _UNDERLINE.match(st):
            # RST の見出し下線: 直前の 1 行段落を小見出しにし、下線そのものは出さない。
            if para["kind"] == "p" and para["lines"] == 1:
                t = para["text"]
                para.update(kind=None, text="", indent=0, open=False, lines=0)
                out.append(f'<h4 style="color:{_TEAL};margin:6px 0 2px 0">{_inline(t)}</h4>')
            else:
                flush()
            continue
        if _ITEM_LINE.match(st):
            start("item", st, ind)
            continue
        verbatim = (st.startswith(">>>") or st.startswith("...") or _ALIGNED.search(st)
                    or (st.startswith("|") and st.endswith("|") and st.count("|") >= 3)
                    or _FIELD_LINE.match(st))
        if verbatim:
            start("p", st, ind, open_=False)
            continue
        joinable = para["open"] and not _LABEL_LINE.match(st)
        if joinable and para["kind"] == "item" and ind > para["indent"]:
            pass                                   # 箇条書きの折り返し
        elif joinable and para["kind"] == "p" and eff == 0:
            pass                                   # 段落の折り返し
        else:
            # 新しい段落。字下げの深い行(数式・引数説明)は 1 行で閉じる。
            start("p", st, ind, open_=(eff == 0 and not st.endswith(":")))
            continue
        para["text"] = _join(para["text"], st)
        para["lines"] += 1
        if st.endswith(":"):
            para["open"] = False
    flush()
    if in_code and code_buf:
        out.append(f'<pre style="background:#12141b;border:1px solid #2c313f;padding:6px;color:{_CODE}">'
                   + _html.escape("\n".join(code_buf)) + "</pre>")
    return "\n".join(out) + "\n"


def _write_generated(path: str, body: str) -> bool:
    """Write a generated help page, but never clobber a hand-authored override.

    Studio's ``op_help_html`` reads ``op_help/<name>.html`` from the root, so the
    generated 2-D pages must live there too. A file counts as hand-authored (and is
    preserved) unless it carries the generated marker. This lets the 3 rich hand-written
    pages (gaussian/otsu/sobel_mag) win while every other op still gets a linked card."""
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                head = f.read(len(_GEN_MARK) + 4)
        except OSError:
            head = ""
        if _GEN_MARK not in head:
            return False  # hand-authored override — leave it
    with open(path, "w", encoding="utf-8") as f:
        f.write(_GEN_MARK + "\n" + body)
    return True


def _anchor_rewrite(html: str, dim: str) -> str:
    """生成 HTML のアンカーを次元ごとの名前空間へ。

    op 名は登録簿をまたいで衝突する(``fill_holes`` は 2-D にも 3-D にもある)ので、
    兄弟 op / 次の op / 族ガイドへのリンクは開くべき登録簿を接頭辞で持つ。
    """
    if dim == "2d":
        return html
    if dim == "3d":
        return html.replace('href="op:', 'href="op3d:')
    return (html.replace('href="op:', 'href="op%s:' % dim)
                .replace('href="guide2d:', 'href="guide%s:' % dim))


def _help_pages_for_dim(dim, recs_by_name, langs):
    """1 次元ぶんの op ヘルプを書き出す。``(written, skipped, translated)``。

    ``ja`` は**コミット済みの Markdown ノートから**変換する(ノート自体が単一真実源で、
    drift テストがノートと生成器の一致を担保しているため、ここで作り直さない)。
    それ以外の言語はノートを持たない —— レコードから ``lang`` 付きで組み立てて
    ``<op>.<lang>.html`` にだけ落とす。docs/ops を言語ぶん複製しないのは、あの木が
    RAG コーパス(読み手は LLM で、日本語で困らない)だからで、人が読むのはヘルプ側。
    """
    src = os.path.join(DOCS, dim)
    out = HELP_ROOT if dim == "2d" else os.path.join(HELP_ROOT, dim)
    if not os.path.isdir(src):
        return 0, 0, 0
    os.makedirs(out, exist_ok=True)
    n = skipped = tr = 0
    for cat in sorted(os.listdir(src)):
        cdir = os.path.join(src, cat)
        if not os.path.isdir(cdir) or cat == "guides":
            continue
        for f in sorted(os.listdir(cdir)):
            if not f.endswith(".md"):
                continue
            op = f[:-3]
            with open(os.path.join(cdir, f), encoding="utf-8") as fh:
                md = fh.read()
            if _write_generated(os.path.join(out, op + ".html"),
                                _anchor_rewrite(md_to_html(md), dim)):
                n += 1
            else:
                # 手書きの上書きページ(gaussian / otsu / sobel_mag)。**言語版も作らない** ――
                # これらは英語で書かれていて `sample:` で実行可能なパイプラインまで載せて
                # おり、生成訳を横に置くと言語を選んだ瞬間に**中身の薄いほうへ差し替わる**
                # (2026-09-05 実測: 英語を選ぶと sample リンクが消えた)。訳が本家より
                # 貧しくなるなら、訳を出さないほうが親切。
                skipped += 1
                continue
            rec = recs_by_name.get((dim, op))
            if rec is None:
                continue
            npath = os.path.join(cdir, f)
            for lang in langs:
                body = md_to_html(_op_md(rec, npath, recs_by_name, lang=lang), lang=lang)
                if _write_generated(os.path.join(out, "%s.%s.html" % (op, lang)),
                                    _anchor_rewrite(body, dim)):
                    tr += 1
            # **日本語も翻訳先**。原文が英語の 349 本は、日本語のヘルプを開いても
            # 英語のままだった(「原文だから ja は常に OK」と数えていたのが誤り)。
            # 訳があるものだけ ``<op>.ja.html`` を生やす —— 原文が日本語の op に
            # ノートと同じ中身の兄弟を並べても情報は増えず、枚数だけ増える。
            if _ja_help_differs(rec):
                body = md_to_html(_op_md(rec, npath, recs_by_name,
                                         lang="ja", verbatim_doc=False))
                if _write_generated(os.path.join(out, "%s.ja.html" % op),
                                    _anchor_rewrite(body, dim)):
                    tr += 1
    return n, skipped, tr


def prune_orphan_help_pages() -> list:
    """ノートの無い op の**生成**ヘルプ頁を消し、消したパスを返す。

    ヘルプは ``docs/ops/<dim>/<cat>/<op>.md`` から作るので、ノートが消えた(op が
    改名・撤去された)頁は二度と書き直されず、古い生成器の出力のまま同梱され続けて
    いた(2026-10-07 実測: 11 op・26 頁 + 改名されたガイド 6 頁。直したはずの描画欠陥が
    そこにだけ残る)。
    手書き頁(生成印なし)とガイド頁には触らない。
    """
    removed = []
    stems = {os.path.splitext(os.path.basename(g))[0]
             for g in glob.glob(os.path.join(DOCS, "*", "guides", "*.md"))}
    if stems:
        # ガイドも同じ: 改名で元の名前の頁が残る(2026-10-07: flyvision → fly_vision の 6 頁)
        for f in sorted(os.listdir(HELP_ROOT)):
            if not (f.startswith("guide_") and f.endswith(".html")):
                continue
            if f[len("guide_"):-len(".html")].split(".")[0] in stems:
                continue
            p = os.path.join(HELP_ROOT, f)
            with open(p, encoding="utf-8") as fh:
                head = fh.read(len(_GEN_MARK) + 4)
            if _GEN_MARK in head:
                os.remove(p)
                removed.append(p)
    for dim in sorted(os.listdir(DOCS)):
        ddir = os.path.join(DOCS, dim)
        if not os.path.isdir(ddir) or dim.startswith("_"):
            continue
        notes = set()
        for cat in os.listdir(ddir):
            cdir = os.path.join(ddir, cat)
            if os.path.isdir(cdir) and cat != "guides":
                notes |= {f[:-3] for f in os.listdir(cdir) if f.endswith(".md")}
        hdir = HELP_ROOT if dim == "2d" else os.path.join(HELP_ROOT, dim)
        if not notes or not os.path.isdir(hdir):
            continue                       # ノートが 1 本も無い次元は判断しない(消しすぎない)
        for f in sorted(os.listdir(hdir)):
            if not f.endswith(".html") or f.startswith("guide_"):
                continue
            if f.split(".")[0] in notes:
                continue
            p = os.path.join(hdir, f)
            try:
                with open(p, encoding="utf-8") as fh:
                    head = fh.read(len(_GEN_MARK) + 4)
            except OSError:
                continue
            if _GEN_MARK in head:
                os.remove(p)
                removed.append(p)
    return removed


def _ja_help_differs(rec) -> bool:
    """``<op>.ja.html`` を出す価値があるか(= 原文が英語で、日本語の要約が在る)。"""
    src = summary_and_rest(rec.get("doc"))[0]
    if not src or has_japanese(src):
        return False
    return op_summary(rec, "ja")[1]


def _copy_figures() -> int:
    """`docs/ops/_fig/*.png` → `studio_assets/op_help/fig/`(wheel に同梱する側)。"""
    import shutil
    dst = os.path.join(HELP_ROOT, "fig")
    if not os.path.isdir(FIG_DIR):
        return 0
    os.makedirs(dst, exist_ok=True)
    n = 0
    want = {f for f in os.listdir(FIG_DIR) if f.endswith((".png", ".gif"))}   # JPEG は docs だけ
    for f in sorted(want):
        shutil.copyfile(os.path.join(FIG_DIR, f), os.path.join(dst, f))
        n += 1
    for f in os.listdir(dst):                      # 元に無い残骸(旧形式・消えた op)は消す
        if f not in want and os.path.isfile(os.path.join(dst, f)):
            os.remove(os.path.join(dst, f))
    return n


def cmd_html():
    os.makedirs(HELP_ROOT, exist_ok=True)
    recs, _idx, _of, _fo = _records()
    by_name = {(r["dim"], r["name"]): r for r in recs}
    langs = [c for c in LANGS if c != "ja"]
    n, skipped, tr = _help_pages_for_dim("2d", by_name, langs)
    n3, _s3, tr3 = _help_pages_for_dim("3d", by_name, langs)
    nm = trm = 0
    for ldim in LEDGER_DIMS:
        a, _b, c = _help_pages_for_dim(ldim, by_name, langs)
        nm += a
        trm += c
    # guides -> guide_<stem>.html (always generated from guide md; every dim's
    # guides share the flat guide_ namespace — stems are distinct by construction:
    # gallery2d_* / family names / knowledge-guide stems).
    #
    # ガイドは**人が書いた散文**なので機械的な差し替えができない。訳を持たない以上、
    # 訳したふりはせず日本語 1 枚だけを出し、その事実を冒頭に多言語で 1 行書く
    # (英語表示のユーザーが日本語のページに落ちた理由が分かるように)。
    #
    # ``3d`` がこのループから抜けていたため、``docs/ops/3d/guides/`` のガイドは
    # Studio ヘルプに 1 枚も出ていなかった(2026-09-05 に depth_sensors を書いて発覚)。
    g = 0
    for gdim in ("2d", "3d", *LEDGER_DIMS):
        gdir = os.path.join(DOCS, gdim, "guides")
        if not os.path.isdir(gdir):
            continue
        for f in sorted(os.listdir(gdir)):
            if not f.endswith(".md") or translation_lang(f):
                continue                     # 訳は原文の頁の言語版として下で使う(別のガイドにしない)
            with open(os.path.join(gdir, f), encoding="utf-8") as fh:
                md = fh.read()
            body = md_to_html(md)
            _write_generated(os.path.join(HELP_ROOT, "guide_" + f[:-3] + ".html"), body)
            g += 1
            for lang in langs:
                # 人が訳した版(原文の指紋が合うものだけ)があれば、断り書きなしでそれを出す。
                tr_md = fresh_guide_translation(os.path.join(gdir, f), lang)
                if tr_md is not None:
                    _write_generated(os.path.join(HELP_ROOT, "guide_%s.%s.html" % (f[:-3], lang)),
                                     md_to_html(tr_md, lang=lang))
                    continue
                banner = ('<p style="color:%s;font-size:11px;margin:0 0 8px 0">%s</p>\n'
                          % (_AMBER, _html.escape(
                              T("このガイドは日本語のみです(人が書いた散文なので機械的な差し替えをしていません)。", lang))))
                # 本文は訳さないが、題名(``title_<lang>``)と枠の文言は読み手の言語で。
                _write_generated(
                    os.path.join(HELP_ROOT, "guide_%s.%s.html" % (f[:-3], lang)),
                    banner + md_to_html(_localize_guide_md(md, lang), lang=lang))
    pruned = prune_orphan_help_pages()
    if pruned:
        print("  pruned %d orphan help pages (no source note): %s"
              % (len(pruned), ", ".join(sorted({os.path.basename(q).split(".")[0] for q in pruned})[:12])))
    nf = _copy_figures()
    print(f"opdocs html: wrote {n} 2-D op pages ({skipped} hand-authored preserved) "
          f"+ {n3} 3-D op pages + {nm} ledger op pages ({'/'.join(LEDGER_DIMS)}) "
          f"+ {g} guides + {nf} figures to {HELP_ROOT}")
    # 日本語も翻訳先(原文が英語の 349 本)。数だけ出して「5 言語」と書くと、
    # ja 版が出ていることが報告から消える。
    ja_pages = sum(1 for r in recs if _ja_help_differs(r))
    print(f"  translated op pages: {tr + tr3 + trm} "
          f"({len(langs) + 1} languages: ja, {', '.join(langs)}"
          f" — ja は原文が英語の {ja_pages} 本にだけ出る)")
    missing = untranslated_strings()
    for lang, miss in sorted(missing.items()):
        print(f"  ({lang}: 枠の対訳が {len(miss)} 件未訳 — 原文のまま出ます)", file=sys.stderr)


def untranslated_strings():
    """枠の対訳表に**穴**がある言語と、その原文。生成のたびに報告する。

    :data:`SEEN_STRINGS` は生成中に :func:`T` が実際に引いた原文なので、「表には
    あるが誰も引かない古い行」と「引かれたのに訳が無い行」を区別できる。
    """
    tbl = _i18n()
    out = {}
    for lang in LANGS:
        if lang == "ja":
            continue
        miss = sorted(s for s in SEEN_STRINGS if not (tbl.get(s) or {}).get(lang))
        if miss:
            out[lang] = miss
    return out


# ------------------------------------------------------------------ #
# ヘルプの多言語被覆 —— 枠(対訳表)と中身(本文)を分けて数え、後退を止める
# ------------------------------------------------------------------ #
#: 被覆の台帳。``tools/opdocs.py coverage``(``all`` にも含む)が書き、
#: ``tests/test_help_rendering.py`` が**後退**(訳済み比率が下がる・未訳が増える)を落とす。
HELP_COVERAGE_PATH = os.path.join(_ROOT, "docs", "i18n", "help_coverage.json")
#: かな(中黒 U+30FB「・」は中国語の訳文でも使うので除く)。
_KANA = re.compile(r"[぀-ヺー-ヿ]")
_TAG = re.compile(r"<[^>]+>")
_CODE_EL = re.compile(r"<code[^>]*>.*?</code>", re.S)
_PRE_EL = re.compile(r"<pre[^>]*>.*?</pre>", re.S)
#: 後退を許さない指標(言語ごと)。``(名前, 向き)``、向き +1 = 大きいほど良い。
_COVERAGE_GATED = (("summaries_untranslated", -1), ("summary_translated_share", +1))


def _help_page_files():
    """生成されたヘルプ頁を ``{lang: [path, …]}`` で(ガイド・手書き頁は除く)。

    ``ja`` は日本語の読み手が実際に開く頁(``<op>.ja.html`` があればそれ、無ければ
    原文の ``<op>.html``)。
    """
    by = {c: [] for c in LANGS}
    for dp, _dn, fn in os.walk(HELP_ROOT):
        if os.path.basename(dp) == "fig":
            continue
        names = set(fn)
        for f in sorted(fn):
            if not f.endswith(".html") or f.startswith("guide_"):
                continue
            parts = f[:-5].split(".")
            p = os.path.join(dp, f)
            if len(parts) == 1:
                if parts[0] + ".ja.html" not in names:
                    by["ja"].append(p)
            elif len(parts) == 2 and parts[1] in by:
                by[parts[1]].append(p)
    return by


def _body_text(html: str) -> str:
    """散文だけ(``<pre>`` と ``<code>`` を除き、タグを外して実体参照を戻す)。"""
    return _html.unescape(_TAG.sub(" ", _CODE_EL.sub(" ", _PRE_EL.sub(" ", html))))


def help_coverage() -> dict:
    """同梱のヘルプ頁から言語ごとの被覆を数える(レジストリを読まない = 環境に依らない)。

    * ``pages`` —— op ヘルプ頁の枚数
    * ``pages_with_kana`` —— 本文(コード以外)にかなが残る頁(``ja`` 以外では未訳の散文)
    * ``summaries_untranslated`` —— 要約すら訳が無く「まだ訳がありません」と断る頁
    * ``pages_with_example`` —— 実行できる例(``py -3.11 examples…``)を載せる頁
    * ``summary_translated_share`` / ``kana_free_share`` —— 上の比率
    """
    files = _help_page_files()
    notice = "この op の説明はまだ訳がありません。原文をそのまま載せます。"
    langs = {}
    for lang in LANGS:
        n = kana = untr = ex = 0
        mark = _html.escape(T("> " + notice, lang)[2:]) if lang != "ja" else None
        for p in files[lang]:
            with open(p, encoding="utf-8") as fh:
                raw = fh.read()
            if _GEN_MARK not in raw[:len(_GEN_MARK) + 4]:
                continue
            n += 1
            if lang != "ja" and _KANA.search(_body_text(raw)):
                kana += 1
            if mark and mark in raw:
                untr += 1
            if "py -3.11 examples" in raw:
                ex += 1
        row = {"pages": n, "pages_with_example": ex}
        if lang != "ja":
            row.update(pages_with_kana=kana, summaries_untranslated=untr,
                       summary_translated_share=round(1 - untr / n, 4) if n else 0.0,
                       kana_free_share=round(1 - kana / n, 4) if n else 0.0)
        else:
            row["pages_ja_summary_of_english_source"] = sum(
                1 for p in files["ja"] if p.endswith(".ja.html"))
        langs[lang] = row
    tbl = _i18n()
    frame = {"keys": len(tbl)}
    for lang in LANGS:
        if lang != "ja":
            frame[lang] = sum(1 for v in tbl.values() if (v or {}).get(lang))
    kg = knowledge_guides()
    titles = {"guides": len(kg)}
    for lang in LANGS:
        if lang != "ja":
            titles[lang] = sum(1 for g in kg if lang in (g.get("titles") or {}))
    return {"languages": langs, "frame_strings": frame, "knowledge_guide_titles": titles}


def coverage_regressions(committed: dict, current: dict) -> list:
    """``current`` が ``committed`` より**悪い**指標を文で返す(空 = 後退なし)。"""
    bad = []
    for lang, row in (committed.get("languages") or {}).items():
        now = (current.get("languages") or {}).get(lang)
        if now is None:
            bad.append("%s: 言語ごと消えた" % lang)
            continue
        for key, sign in _COVERAGE_GATED:
            if key not in row:
                continue
            if key not in now:
                bad.append("%s.%s: 指標が消えた" % (lang, key))
            elif (now[key] - row[key]) * sign < -1e-9:
                bad.append("%s.%s: %s → %s" % (lang, key, row[key], now[key]))
    for sec in ("frame_strings", "knowledge_guide_titles"):
        old, new = committed.get(sec) or {}, current.get(sec) or {}
        for lang in LANGS:
            if lang == "ja" or lang not in old:
                continue
            o = old[lang] / max(1, old.get("keys", old.get("guides", 1)))
            n = new.get(lang, 0) / max(1, new.get("keys", new.get("guides", 1)))
            if n < o - 1e-9:
                bad.append("%s.%s: %.4f → %.4f" % (sec, lang, o, n))
    return bad


def cmd_coverage(accept_regression=False):
    """被覆の台帳を書く。**後退していたら書かない**(ラチェット)。

    ``--accept-regression`` は意図した後退(op を大量に足して訳が追いつかない等)を
    人が明示して受け入れるときだけ使う。黙って数字を下げる経路は作らない。
    """
    cur = help_coverage()
    old = None
    if os.path.exists(HELP_COVERAGE_PATH):
        with open(HELP_COVERAGE_PATH, encoding="utf-8") as f:
            old = json.load(f)
    if old is not None and not accept_regression:
        bad = coverage_regressions(old, cur)
        if bad:
            print("opdocs coverage: 後退があるので %s を書き換えない(--accept-regression で明示受け入れ): %s"
                  % (os.path.relpath(HELP_COVERAGE_PATH, _ROOT), "; ".join(bad[:10])), file=sys.stderr)
            return 1
    doc = {"_": ("Studio op ヘルプの多言語被覆(生成物 —— tools/opdocs.py coverage が書く)。"
                 "frame_strings = 枠の対訳表の訳済み件数(枠は全言語そろっている)、"
                 "languages.* = 本文側の実測(要約が訳されているか・かなの残る頁)。"
                 "tests/test_help_rendering.py が後退(訳済み比率の低下・未訳の増加)を落とす。")}
    doc.update(cur)
    body = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    os.makedirs(os.path.dirname(HELP_COVERAGE_PATH), exist_ok=True)
    with open(HELP_COVERAGE_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    en = cur["languages"].get("en", {})
    print("opdocs coverage: en 要約訳 %.1f%% / かなの無い頁 %.1f%% (%d 頁) -> %s"
          % (100 * en.get("summary_translated_share", 0), 100 * en.get("kana_free_share", 0),
             en.get("pages", 0), os.path.relpath(HELP_COVERAGE_PATH, _ROOT)))
    return 0


#: Studio ヘルプの描画欠陥の型。(名前, 正規表現 —— 散文側に当てる)
_RENDER_ARTIFACTS = (
    ("rst_role_leak", re.compile(r":(?:py:)?(?:func|class|mod|meth|data|attr|exc|obj|const|ref):")),
    ("literal_double_star", re.compile(r"\*\*")),
    ("stray_backtick", re.compile(r"`")),
)


def render_artifacts(html: str) -> dict:
    """1 頁の描画欠陥を数える(``<pre>`` の中は対象外 —— プログラムや doctest)。

    * ``rst_role_leak`` —— ``:func:`` などの RST ロールが生で見える
    * ``literal_double_star`` —— 太字にならなかった ``**``(冪乗 ``x**2`` は数えない)
    * ``stray_backtick`` —— 散文に残ったバッククォート(``…`` の組み違えの痕)
    * ``split_code`` —— ``</code><code`` の連続(``…`` を `…` 2 組と読んだ痕)
    """
    no_pre = _PRE_EL.sub(" ", html)
    prose = _body_text(no_pre)
    out = {name: len(rx.findall(prose)) for name, rx in _RENDER_ARTIFACTS}
    out["literal_double_star"] -= len(_POWER.findall(prose))
    out["split_code"] = no_pre.count("</code><code")
    return out


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "all"
    if cmd in ("md", "all"):
        cmd_md()
    if cmd in ("samples", "all"):
        cmd_samples()
    if cmd in ("toc", "all"):
        cmd_toc()
    if cmd in ("skill", "all"):
        cmd_skill()
    if cmd in ("html", "all"):
        cmd_html()
    rc = 0
    if cmd in ("coverage", "all"):
        # html の**後**(同梱頁を数える)。後退していたら書かずに非 0 で返す。
        rc = cmd_coverage(accept_regression="--accept-regression" in argv)
    if cmd not in ("md", "samples", "toc", "skill", "html", "coverage", "all"):
        print(__doc__)
        return 2
    return rc


if __name__ == "__main__":
    # ★2026-09-20: 生成を終えたあと、インタプリタの終了処理(fullseye が引き込む mediapipe の
    #   shutdown dispatcher)で 30〜60 分固まり、regen_all の連鎖がその間止まった(2 度実測、CPU 0)。
    #   出力は全部書き終えているので、flush してから os._exit で確定させる。
    _rc = main(sys.argv)
    sys.stdout.flush(); sys.stderr.flush()
    os._exit(int(_rc or 0))
