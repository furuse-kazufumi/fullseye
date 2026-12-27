# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""opsshape2d —— 2-D の形を**記述して写す** op の統一レジストリ。

実体は 7 モジュール(5 カテゴリ):

* ``fourierdesc.py`` —— 閉輪郭の楕円フーリエ記述子(EFD)。形を有限個の係数に
  畳んで、回転・平行移動・始点・(任意で)大きさに不変な形で比べる。
* ``imagemorph.py`` —— 対応点(ランドマーク)で駆動する 2-D ワープとモーフ。
  薄板スプラインと区分アフィン。
* ``shapefeat.py`` / ``shapedraw.py`` —— 画像から形(円・長方形・長穴・直線・円弧…)と
  その関係を読んで 1 つの表(``shapetable``)にし、その表だけから画像・文字・寸法つきの
  注記・図面を描く(2026-12-24)。
* ``contourfeat.py`` / ``selectcond.py`` —— 輪郭と線分を 1 本ごとに測り、条件の文で選ぶ。
* ``grouping.py`` —— 表の行(点・領域・画素)を自動で組に分ける。名前は仮(provisional)。

## なぜ台帳を足したか(2026-09-06)

この 2 モジュールは**実装も専用テストも揃っていた**(``tests/test_fourierdesc.py``
と ``tests/test_fix_op_name_and_range_2026_09_02.py`` で 7/7・6/6 が実際に
呼ばれていた)のに、``fullseye.<名前>`` にも ``fullseye.ledger.<名前>`` にも
``fullseye.op.<名前>`` にも**一つも出ていませんでした**。呼んでいたのは
``tools/gen_*_gallery.py`` と tests だけ。つまり利用者から見ると存在しない。

``docs/ops`` の drift 検査も op→example のカバレッジも、**すでに登録された op**
を数える門なので、登録されなかったものは母集団にすら入らず、全部緑のまま
気づけませんでした。同じ形の穴を数える門を
``tests/test_public_reachability.py`` に立ててあります。

**登録面は 6 つ**: この台帳 / ``tools/opdocs.LEDGER_DIMS`` / ``typed_catalog``
(RESULT_ADAPTERS と PARAM_HINTS)/ ``chain_fuzz.TYPE_CHECKS`` の述語 /
``opassist._LEDGERS`` / ``pyproject`` の py-modules。どれか 1 つ落とすと
静かな穴になる —— この族はまさにそれで消えていた。
"""
import contourfeat
import fourierdesc
import grouping
import imagemorph
import selectcond
import shapedraw
import shapefeat

_MOD = {"contourfeat": contourfeat, "selectcond": selectcond, "grouping": grouping,
        "fourierdesc": fourierdesc, "imagemorph": imagemorph, "shapefeat": shapefeat, "shapedraw": shapedraw}

# --------------------------------------------------------------------------- #
# 型語彙: 新語は 2 つ(``efdmodel``、``shapetable``)。その判断の記録。
# --------------------------------------------------------------------------- #
# 基準はこの repo 共通の 1 つ ——「混ぜたときに例外ではなく、もっともらしく
# 間違った数値が出るか」。加えて**生産者と消費者が族の中に両方いるか**。
#
#   * ``efdmodel`` = ``elliptic_fourier`` の返す辞書
#     ``{"a0", "c0", "coeffs", "n_harmonics"}``。既存の ``table``(list か dict)
#     の述語には当たってしまうが、``table`` プールには Zernike 係数表などが
#     入る。それを ``reconstruct`` に渡すと KeyError で**うるさく落ちる**ので
#     「静かに間違う」条件は満たさない —— が、そうなると族の 4 op が例外で
#     終わり、ファザーの検査面としては死ぬ。**型を分ける理由は「嘘を防ぐ」
#     だけでなく「実際に走らせる」でもある**(``shapemodel`` と同じ理由)。
#     生産者 ``elliptic_fourier``、消費者 ``reconstruct`` / ``invariants`` /
#     ``normalize`` / ``descriptor_distance`` が族内に揃っている。
#
#   * ``shapetable``(2026-12-24)= ``detect_shapes`` の返す辞書
#     ``{"kind": "shapetable", "shapes", "relations", …}``。描く側の 5 op はこの表だけを
#     読む。``table`` のままだと Zernike の係数表などが来て毎回 ValueError で終わり、
#     描く側が一度も走らない(``efdmodel`` と同じ理由)。
#
#   * 輪郭とランドマークは ``pairs``((N,2))で足りる。**わざと分けていない**:
#     この族では輪郭点とランドマーク点を混ぜて渡しても、それは「別の点の
#     並びでワープした」だけで嘘にはならない(``warp_tps_image`` は対応が
#     取れてさえいれば正しく動く)。分ける理由が無い型は作らない。
#
#   * 画像は ``image2d``、モーフ列は ``images``、距離は ``measurement``、
#     正準化した係数 (H,4) は ``matrix``。
#
# カテゴリ → [(op 名, module, [入力種別], 出力種別)]
_CATALOG = {
    # 記述 —— 閉輪郭を係数へ畳み、形として比べる。
    "descriptor": [
        ("elliptic_fourier", "fourierdesc", ["pairs"], "efdmodel"),
        ("reconstruct", "fourierdesc", ["efdmodel"], "pairs"),
        ("invariants", "fourierdesc", ["efdmodel"], "pairs"),
        ("normalize", "fourierdesc", ["efdmodel"], "matrix"),
        ("descriptor_distance", "fourierdesc", ["efdmodel", "efdmodel"], "measurement"),
        ("fourier_smooth", "fourierdesc", ["pairs"], "pairs"),
        ("from_xld", "fourierdesc", ["table"], "pairs"),
        # 輪郭 1 本ごとの円の当てはめ(2026-11-03)。HALCON fit_circle_contour_xld の Row/Column/Radius。
        # 進化 op hx_fit_circle_contour は残差しか返さず、輪郭から位置と半径を読む口が無かった
        # (recipebook book_2d の MISSING_OPS)。入力は 2-D 登録 op の ``contour``(XLD dict)そのもの
        # —— threshold_sub_pix / edges_sub_pix / gen_contour_region_xld の出口に型で繋がる。
        ("fit_circle_xld", "fourierdesc", ["contour"], "table"),
        # 回る振り子の連鎖(2026-09-22)。複素係数は (2K+1, 3) の実行列 = matrix、
        # 連鎖の頂点は pairs、打ち切り誤差の予言は table。新しい sort は作らない。
        ("contour_fourier_complex", "fourierdesc", ["pairs"], "matrix"),
        ("contour_epicycle_chain", "fourierdesc", ["matrix"], "pairs"),
        ("contour_fourier_truncation_energy", "fourierdesc", ["matrix"], "table"),
    ],
    # 測って選ぶ(2026-12-27)—— 輪郭・線分を 1 本ごとに測り、同じ書き方の条件で選ぶ。線分の一覧は (N, 4) の
    # (row1, col1, row2, col2) = matrix。select_rows は番号のある表なら何でも(領域・点・粒も)。
    "select": [
        ("contour_features", "contourfeat", ["contour"], "table"),
        ("contour_select", "contourfeat", ["contour"], "contour"),
        ("line_features", "contourfeat", ["matrix"], "table"),
        ("line_select", "contourfeat", ["matrix"], "table"),
        ("line_parallel_pairs", "contourfeat", ["matrix"], "table"),
        ("select_rows", "selectcond", ["table"], "table"),
    ],
    # 組に分ける(2026-12-27、名前は仮)—— 行に番号のある表なら何でも(点の座標・領域の特徴量・色)。答えは行ごとの番号の入った
    # 表なので select_rows へそのまま渡る。番号は 1 から、0 = どの組でもない。点群の流儀(-1 が無し)とは group_label_convert で行き来。
    "group": [
        ("group_kmeans", "grouping", ["table"], "table"),
        ("group_density", "grouping", ["table"], "table"),
        ("group_mixture", "grouping", ["table"], "table"),
        ("group_count", "grouping", ["table"], "table"),
        ("group_assign", "grouping", ["table", "table"], "table"),
        ("group_pixels", "grouping", ["rgbimage"], "labels2d"),
        ("group_labelimage", "grouping", ["labels2d", "labels"], "labels2d"),
        ("group_label_convert", "grouping", ["labels"], "labels"),
    ],
    # 変形 —— 対応点で画像を写す。
    "morph": [
        ("add_frame_corners", "imagemorph", ["pairs"], "pairs"),
        ("warp_tps_image", "imagemorph", ["image2d", "pairs", "pairs"], "image2d"),
        ("warp_piecewise_affine", "imagemorph", ["image2d", "pairs", "pairs"], "image2d"),
        ("blend", "imagemorph", ["image2d", "image2d"], "image2d"),
        ("morph", "imagemorph", ["image2d", "image2d", "pairs", "pairs"], "image2d"),
        ("morph_sequence", "imagemorph", ["image2d", "image2d", "pairs", "pairs"], "images"),
    ],
    # 認識と作図(2026-12-24) —— 画像 → 形の表 → 画像・文字・注記・図面。図面の dict は
    # opsoptics の drawing_svg / drawing_dxf / drawing_raster がそのまま受け取る。
    "recognition": [
        ("detect_shapes", "shapefeat", ["image2d"], "shapetable"),
        ("shapes_relations", "shapefeat", ["shapetable"], "shapetable"),
        ("shapes_image", "shapedraw", ["shapetable"], "image2d"),
        ("shapes_text", "shapedraw", ["shapetable"], "text"),
        ("annotate_shapes_layout", "shapedraw", ["shapetable"], "table"),
        ("annotate_shapes", "shapedraw", ["image2d", "shapetable"], "rgbimage"),
        ("shapes_drawing", "shapedraw", ["shapetable"], "table"),
    ],
}


def _build():
    reg = {}
    for cat, entries in _CATALOG.items():
        for name, mod, ins, out in entries:
            fn = getattr(_MOD[mod], name, None)
            doc = ""
            if fn is not None and fn.__doc__:
                doc = fn.__doc__.strip().splitlines()[0]
            reg[name] = {"category": cat, "module": mod, "in": ins, "out": out,
                         "func": fn, "doc": doc}
    return reg


OPSSHAPE2D = _build()

#: 宣言 out 型と素の返りの橋渡し。select_rows だけが型の違う物(Selection)を返すので、台帳からは同じ中身の dict にする。
#: 他の op は宣言どおりの値を 1 つだけ返す(2026-09-06 実測)。
RESULT_ADAPTERS = {"select_rows": lambda s: s.to_dict()}


def list_ops(category=None):
    """op 名の一覧(category 指定で絞る)。"""
    return [n for n, m in OPSSHAPE2D.items()
            if category is None or m["category"] == category]


def categories():
    """カテゴリ一覧。"""
    return list(_CATALOG.keys())


def get(name):
    """op 名 → 実体(callable、素の返り型)。"""
    return OPSSHAPE2D[name]["func"]


def call(name, *args, **kwargs):
    """op を実行し、**台帳の宣言 out 型どおりの値**を返す(adapter 適用)。"""
    result = OPSSHAPE2D[name]["func"](*args, **kwargs)
    ad = RESULT_ADAPTERS.get(name)
    return result if ad is None else ad(result)


def info(name):
    """op のメタ情報。"""
    return OPSSHAPE2D[name]


def missing():
    """レジストリに載っているが実体が見つからない op(健全性チェック)。"""
    return [n for n, m in OPSSHAPE2D.items() if m["func"] is None]


if __name__ == "__main__":
    print("opsshape2d: %d ops / %d categories"
          % (len(OPSSHAPE2D), len(categories())))
    miss = missing()
    print("missing:", miss if miss else "なし(全 op 実体あり)")
    for cat in categories():
        print("  %-11s %s" % (cat, ", ".join(list_ops(cat))))
