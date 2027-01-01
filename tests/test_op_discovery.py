# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""op に**たどり着けるか**の門。

2026-09-06 に PoC が出した穴が発端。fullseye には入口が 2 系統ある:

  * **台帳の op**  —— `fullseye.<名前>(...)` / `op_run` / `op_assist` / `op_find`。
  * **2-D レジストリの 882 op** —— `fullseye.apply(image, 名前)` だけ。

このとき実測で判ったこと: `dir(fullseye)` の 1092 名前と 882 op は **3 つしか
重ならず**、しかもその 3 つは別物だった。つまり補完でも `op_find` でも
「erosion」に一件も当たらず、**動くのに一生見つからない op** が 882 個あった。
「発見ゼロ」が頑健さではなく未実行だった 2026-09-02 の件と同じ形である。

ここで守るのは 3 つ:

1. 新しい族を足したら **opassist の台帳表にも載る**(登録面がまた 1 つ増えた
   ことを門で固定する。載せ忘れると `op_run` からだけ消える)。
2. `fullseye.op.<名前>` で 882 op すべてに届き、`apply` と**同じ値**を返す。
3. `op_find` は台帳と 2-D レジストリの**両方**を返し、呼び方の違いを `call` で
   明かす(検索に出るのに `run` で動かない、を隠さない)。
"""
import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

import fullseye as fs
import opassist as A
import ops
from fullseye._name_upgrades import canonical

_TOOLS = str(Path(__file__).resolve().parents[1] / "tools")


def _ledger_dims():
    if _TOOLS not in sys.path:
        sys.path.insert(0, _TOOLS)
    return importlib.import_module("opdocs").LEDGER_DIMS


# --------------------------------------------------------------------------- #
# 1. 登録面: 台帳を足したら opassist にも載っているか
# --------------------------------------------------------------------------- #
def test_every_documented_ledger_is_reachable_from_opassist():
    """docs を出す台帳は、入力補助(op_run/op_assist)からも引けなければならない。

    2026-09-06 の実測: dem / piv / profile の 3 族 54 op が opassist にだけ
    無く、`op_run("dem_slope", ...)` が "not in any ledger" で落ちていた。
    登録面は 台帳 / opdocs / typed_catalog / PARAM_HINTS / TYPE_CHECKS に
    加えて **opassist._LEDGERS** の 6 つある。
    """
    declared = {m for m, _ in A._LEDGERS}
    for key, info in _ledger_dims().items():
        assert info["registry"] in declared, (
            "台帳 %r (%s) が opassist._LEDGERS に無い —— docs には出るが "
            "op_run / op_assist / op_find から引けない" % (key, info["registry"]))


def test_new_families_are_actually_answerable_by_the_assist_layer():
    for name in ("dem_slope", "piv_cross_correlate", "profile_thickness"):
        assert A._ledger_entry(name)[0] is not None, name
        spec = A.assist(name, measure=False)
        assert spec["op"] == name and spec["ledger"]


# --------------------------------------------------------------------------- #
# 2. fullseye.op —— 882 op への属性アクセス
# --------------------------------------------------------------------------- #
def test_op_namespace_covers_the_whole_registry():
    names = dir(fs.op)
    registered = {o.name for o in ops.REGISTRY}                   # 1.x の一覧は旧名を全部残し、新しい公開名を足す
    assert set(names) == registered | {canonical(n) for n in registered} and len(names) == len(set(names)) == len(fs.op) >= 870
    assert all(n in ops.RT for n in names)
    assert all(o.name in fs.op for o in ops.REGISTRY)            # 旧名でも引ける
    assert names == sorted(names)
    assert "gray_erosion" in fs.op and "no_such_op_xyz" not in fs.op


def test_op_namespace_matches_apply_exactly():
    img = np.zeros((16, 16))
    img[5:11, 5:11] = 1.0
    for name in ("gray_erosion", "gray_dilation", "sobel_amp", "gauss_filter"):
        for a in (0.0, 0.3, 0.9):
            got = fs.op[name](img, a=a)
            want = fs.apply(img, name, a=a)
            assert np.array_equal(got, want), (name, a)


def test_op_namespace_carries_the_ops_own_doc():
    doc = fs.op.gray_erosion.__doc__
    assert "収縮" in doc and "morphology" in doc and "gray_erosion" in doc
    assert fs.op.gray_erosion.__name__ == "gray_erosion"


def test_op_namespace_is_fail_closed_on_unknown_names():
    with pytest.raises(AttributeError, match="op_find"):
        _ = fs.op.definitely_not_an_op


def test_the_three_colliding_names_are_different_things():
    """``lowpass`` / ``highpass`` / ``fill_holes`` は両側にあるが**別物**。

    882 名前を 1092 名前へ混ぜなかった理由そのもの。混ぜていれば、どちらかが
    もう一方を静かに上書きし、例外ではなく違う答えが返っていた。
    """
    both = [o.name for o in ops.REGISTRY if hasattr(fs, o.name)]
    assert sorted(both) == ["fill_holes", "highpass", "lowpass"]
    for name in both:
        assert fs.op[name] is not getattr(fs, name)
    # fs.fill_holes は網(mesh)の穴埋め、fs.op.fill_holes は 2-D 領域の穴埋め。
    mask = np.zeros((32, 32))
    mask[8:24, 8:24] = 1.0
    mask[14:18, 14:18] = 0.0
    filled = fs.op.fill_holes(mask)
    assert filled.sum() > mask.sum(), "2-D 側の fill_holes が穴を埋めていない"
    mesh_doc = (fs.fill_holes.__doc__ or "").lower()
    assert "boundary loop" in mesh_doc and "(v, f)" in mesh_doc, \
        "fs.fill_holes は網の境界ループを閉じる op のはず(2-D の穴埋めではない)"


# --------------------------------------------------------------------------- #
# 3. op_find —— 両方の系統が出て、呼び方が判る
# --------------------------------------------------------------------------- #
def test_find_reaches_the_2d_registry():
    hits = fs.op_find("erosion", limit=10)
    assert hits, "erosion で 1 件も出ない(882 op が検索から消えている)"
    assert any(h["op"] == "gray_erosion" for h in hits)
    assert all(h["call"] in ("run", "apply") for h in hits)


def test_find_still_reaches_the_ledgers_and_marks_the_call_style():
    hits = fs.op_find("dem_slope", limit=5)
    top = hits[0]
    assert top["op"] == "dem_slope" and top["call"] == "run"
    reg = [h for h in fs.op_find("gray_erosion", limit=5) if h["op"] == "gray_erosion"]
    assert reg and reg[0]["call"] == "apply" and reg[0]["ledger"] == "ops"


def test_find_prefers_the_ledger_when_a_name_exists_on_both_sides():
    hits = fs.op_find("fill_holes", limit=10)
    names = [h["op"] for h in hits]
    assert names[0] == "fill_holes"
    # 同名は 1 件だけ(台帳側)。二重に出すと利用者はどちらを呼ぶか決められない。
    assert names.count("fill_holes") == 1


# --------------------------------------------------------------------------- #
# 4. fullseye.ledger —— 型つき台帳 894 op への属性アクセス
# --------------------------------------------------------------------------- #
def _ledger_names():
    names = set()
    for mod_name, table in A._LEDGERS:
        mod = importlib.import_module(mod_name)
        names.update(getattr(mod, table, {}))
    return names


def test_ledger_namespace_covers_every_ledger_op():
    """台帳に載っている op は 1 つ残らず ``fs.ledger`` から呼べること。

    2026-09-06 実測: 894 op のうち ``fullseye`` 直下に名前が出ているのは
    **499 個だけ**で、残り 395 個は ``op_run`` からしか届かなかった。左右
    非対称性の PoC が ``fs.reflect_points`` で AttributeError を踏んで露見。
    """
    names = _ledger_names()
    assert len(names) > 800, len(names)
    assert set(dir(fs.ledger)) == names
    for probe in ("reflect_points", "reflection_symmetry_score", "chamfer_distance",
                  "hausdorff_distance", "dem_slope", "piv_cross_correlate"):
        assert probe in fs.ledger, probe


def test_ledger_namespace_applies_the_result_adapters():
    """宣言 out 型どおりの値が返ること(素の返りではなく ``call`` を通す)。"""
    import numpy as np
    import opspiv
    adapted = [n for n in opspiv.RESULT_ADAPTERS if n in fs.ledger]
    assert adapted, "adapter つきの op が無い —— 前提が変わった"
    a = np.zeros((64, 64))
    a[24:40, 24:40] = 1.0
    b = np.roll(a, 2, axis=1)
    got = fs.ledger.piv_cross_correlate(a, b, window=16)
    raw = opspiv.get("piv_cross_correlate")(a, b, window=16)
    assert isinstance(raw, tuple) and len(raw) == 2, type(raw)
    assert isinstance(got, np.ndarray) and got.shape[0] == 2, (type(got), got.shape)


def test_ledger_namespace_is_fail_closed_and_points_at_the_other_tier():
    with pytest.raises(AttributeError, match="fullseye.op"):
        _ = fs.ledger.definitely_not_a_ledger_op



def _check_new_pair_mixups():
    """``local_std`` / ``companding_mu_law`` を取り違えたときに何が起きるか。

    ★**`fs.op.companding_mu_law` に双極性の信号を渡すと、負の側がまるごと 0 に
    潰れる** —— 例外も警告も出ない。2-D 版は入力が ``[0,1]`` である前提で clip
    するためで、出力は「正しく圧伸された信号」の形をしている。実測で信号の
    46.9 % を占める負の半分が **100 % 0 になった**。1-D 版(`fs.ledger`)は
    符号を保つ。名前が同じで挙動が違うので、ここで数値ごと固定する。
    """
    import warnings
    bipolar = np.sin(np.linspace(0.0, 20.0, 256))
    assert bipolar.min() < -0.9 and bipolar.max() > 0.9

    one_d = np.asarray(fs.ledger.companding_mu_law(bipolar))
    assert one_d.min() < -0.5, "1-D 版が符号を保っていない"

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        two_d = np.asarray(fs.op.companding_mu_law(bipolar))
    neg = bipolar < 0.0
    assert float((two_d[neg] == 0.0).mean()) == 1.0, (
        "2-D 版が負の側を潰さなくなった —— 挙動が変わったなら、この門と "
        "docstring の警告を書き直すこと(直ったのなら歓迎すべき変化)")

    # 逆向き(1-D 実装に 2-D を渡す)は両方とも正しく鳴る
    img2 = np.zeros((32, 32))
    for name in ("local_std", "companding_mu_law"):
        with pytest.raises(ValueError):
            getattr(fs.ledger, name)(img2)

def test_the_two_namespaces_overlap_in_exactly_five_names():
    """台帳と 2-D レジストリで同名なのは 5 件
    (``fill_holes`` / ``lowpass`` / ``highpass`` / ``local_std`` / ``companding_mu_law``)。

    ★2026-09-08 に 1 -> 3 へ増えた。``ops1d``(dsp 16 + funct1d 23)を台帳へ
    繋いだためで、**衝突そのものは前からあった** —— `fs.lowpass` は以前から
    dsp の 1-D バターワースで、`fs.op.lowpass` は 2-D 画像の周波数フィルタ。
    台帳に出したことで、この門が初めてそれを見えるようにした。

    ★★重要なのは名前の数ではなく**取り違えたときの挙動**なので、そちらを固定する:

    * `fs.ledger.lowpass`(1-D)に 2-D 画像を渡す → **ValueError**(正しく鳴る)。
    * `fs.op.lowpass`(2-D)に 1-D 信号を渡す → **鳴らない**。警告 1 本を出して
      **入力をそのまま返す**(fail-soft の恒等)。フィルタしていない信号は
      フィルタした信号に見えるので、これは黙って嘘をつく方向。
      ファサードの既定方針(`on_error`)がそうなっているためで、
      `on_error="raise"` を渡せば鳴る。ここではその**非対称**を固定して、
      方針が変わったら気づけるようにする。
    """
    both = _ledger_names() & {o.name for o in ops.REGISTRY}
    assert both == {"fill_holes", "lowpass", "highpass",
                    "local_std", "companding_mu_law"}, sorted(both)
    assert fs.ledger.fill_holes is not fs.op.fill_holes
    assert fs.ledger.lowpass is not fs.op.lowpass

    # ★2026-09-17 に 3 -> 5。1-D の局所標準偏差と mu 則圧伸を足したため。
    #   新しい 2 件は **1-D 実装に 2-D を渡すと ValueError で鳴る**(既存の
    #   `lowpass` と同じ、正しい向き)。危ないのは逆で、下でその 1 つを固定する。
    _check_new_pair_mixups()

    img = np.zeros((32, 32))
    sig = np.sin(np.linspace(0.0, 20.0, 256))

    # 1-D の op に 2-D を渡すと鳴る
    for name in ("lowpass", "highpass"):
        with pytest.raises(ValueError):
            getattr(fs.ledger, name)(img, rate=100.0, cutoff=10.0)

    # 2-D の op に 1-D を渡しても鳴らない —— 素通しで返る(この非対称が本体)
    import warnings
    # ★フォールバックの警告は op ごとに 1 回だけ。同じワーカーで先に別の試験が fs.op.lowpass の
    #   フォールバックを起こしていると、ここで警告が来ず落ちた(2026-10-01、-n 6 の全体スイートだけで再現・単独では緑)。
    #   試験の順序に依存しないよう、1 回目の警告をもう一度出せる状態に戻してから見る。
    import backend_safe
    backend_safe.clear_fallbacks(reset_warnings=True)
    for name in ("lowpass", "highpass"):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            out = getattr(fs.op, name)(sig)
        assert np.shape(out) == sig.shape
        # ★素通しですらない: フォールバックは画像の契約 [0,1] へ**切り詰めて**返す。
        #   負の半分が 0 になった信号は「フィルタした信号」に見えるので、
        #   これは黙って嘘をつく。max|差| = 1.0、最小値 -1.0 -> 0.0。
        assert out.min() == 0.0 and sig.min() < -0.9
        assert np.max(np.abs(out - sig)) > 0.9
        assert np.allclose(out[sig > 0.0], sig[sig > 0.0])   # 正の側は素通し
        assert any("degraded to a fallback" in str(x.message) for x in w)


def test_ledger_namespace_exposes_the_raw_return_through_dot_raw():
    """adapter が捨てる 2 番目以降に ``.raw`` で届くこと(2026-09-06)。

    ``flow, info = fs.ledger.piv_cross_correlate(a, b)`` は例外を出さずに
    (2, R, C) を第 1 軸で開き、``flow`` が dy 成分だけになる。実際に PoC が
    それで踏んで、ずれ推定を 0.12 → 0.74 画素にした。
    """
    import numpy as np
    rng = np.random.default_rng(0)
    a = rng.random((96, 96))
    b = np.roll(a, 2, axis=1)
    adapted = fs.ledger.piv_cross_correlate(a, b, window=16)
    raw = fs.ledger.piv_cross_correlate.raw(a, b, window=16)
    assert isinstance(adapted, np.ndarray) and adapted.shape[0] == 2
    assert isinstance(raw, tuple) and len(raw) == 2
    assert np.array_equal(raw[0], adapted, equal_nan=True)
    assert isinstance(raw[1], dict)
    assert np.isfinite(adapted).any(), "全部 nan —— 窓か入力の選び方を見直すこと"
    # adapter が無い op でも .raw は同じものを返す(呼び分けを覚えなくてよい)
    plain = fs.ledger.dem_slope(np.zeros((8, 8)), 5.0)
    assert np.array_equal(fs.ledger.dem_slope.raw(np.zeros((8, 8)), 5.0), plain)


def test_op_find_answers_japanese_queries():
    """★和文の複数語クエリが構造的に 0 件だった(2026-09-08 に修正)。

    `poc_search_sweep_width` が踏んだ。語の切り出しが ``[a-z0-9]+`` の ASCII
    限定で ``_WORD_RE.findall("点 検出") == []`` になり、語幹の段が空回り、
    部分一致は空白ごと含む文字列を探すので当たらない。採点対象の doc も
    docstring の**1 行目だけ**だった。docstring の大半が日本語で、6 言語を
    配っている製品でこれが立っていた。

    ここで固定するのは 3 つ: (1) 和文で当たること (2) 副画素重心つきの点目標
    検出 ``star_detect`` が**上位**に出ること (3) ★**英語の並び順を変えて
    いない**こと —— 和文の段は「既存の点が 0 のときだけ」参照する追加の段。
    """
    import fullseye as fs

    for q in ("スポット 検出", "小さい目標 検出", "漂流 捜索"):
        hits = [h["op"] for h in fs.op_find(q)]
        assert hits, "和文クエリ %r が 0 件" % q
        assert "star_detect" in hits[:3], (q, hits[:5])

    # 英語の既存の並びは変わらない(語幹の段より下に足しただけ)
    en = [h["op"] for h in fs.op_find("erosion")]
    assert en and any("erosion" in n for n in en[:3]), en[:5]

    # 当たらない和文は 0 件のまま(何でも拾う段にしていない)
    assert fs.op_find("寿司 天丼") == []


@pytest.mark.parametrize("words", ["remove noise region", "領域のノイズを消す", "remove_noise_region"])
def test_the_op_that_was_remove_noise_region_is_found_in_the_first_three(words):
    """統合で名前が opening_circle になった。旧名の言葉でも 3 位以内に出て、旧名の案内が付く。"""
    from fullseye.mcp.catalog import Catalog
    from fullseye.opsearch import search_ops
    rows = search_ops(words, k=10)["ops"][:3]
    found = [r for r in rows if r["name"] == "opening_circle"]
    assert found, [r["name"] for r in rows]
    if words.isascii():
        assert "remove_noise_region" in found[0]["alias_note"]
    if " " not in words and words.isascii():
        for hits, key in ((fs.op_find(words, limit=3), "op"), (Catalog.load().search(words, limit=3)["ops"], "name")):
            assert "opening_circle" in [r[key] for r in hits]
