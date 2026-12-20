# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M1: the shared name core ``fullseye.opdiscover`` (word splitting, word forms, name matching).

名前の照合の核の単体の試験。3 つの入口(CLI ``ops --search``・``list_ops(search=)``・MCP
``fullseye_search_ops``)は、名前の書き方(空白・ハイフン・CamelCase・詰めた形・単複・前後の空白・
アクセント)の違いを、ここの同じ関数で吸収する。

門の中身:

* 語の区切り・語形・照合の種類(``exact``・``legacy``・``words``・``joined``)を見本で決める。
* **今の規則で当たる物は、全部今も当たる**: 全部の行 × 約 500 語で、入口の今の式(この試験の中に
  独立に写した物)が真なら、核の答えも ``None`` でない。新しい照合は足すだけ。
* 畳み方は ``api._fold`` と同じ。op の本数は同梱の索引から数える。facade の関数の判定は
  ``Catalog.coverage()`` の数と合う。
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opdiscover as od  # noqa: E402


def _index_rows() -> list[dict]:
    import fullseye
    path = os.path.join(os.path.dirname(fullseye.__file__), "data", "OP_INDEX.json")
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)["ops"]
    assert len({r["name"] for r in rows}) >= 3853          # 索引が縮んで門が素通りしないこと
    return rows


# ---------------------------------------------------------------- 語の区切り
@pytest.mark.parametrize("text, words", [
    ("gauss_filter", ["gauss", "filter"]),
    ("gauss filter", ["gauss", "filter"]),
    ("gauss-filter", ["gauss", "filter"]),
    ("GaussFilter", ["gauss", "filter"]),
    ("gaussFilter", ["gauss", "filter"]),
    ("  Gauss   Filter  ", ["gauss", "filter"]),
    ("HTTPServer", ["http", "server"]),
    ("ÖTSU", ["otsu"]),
    ("ötsu", ["otsu"]),
    ("Gauss3D", ["gauss3d"]),                              # 数字の前後では割らない
    ("a.b/c,d:e(f)g", ["a", "b", "c", "d", "e", "f", "g"]),
    ("ＧａｕｓｓＦｉｌｔｅｒ", ["gauss", "filter"]),          # 全角は NFKC で半角へ
    ("", []),
    ("   ", []),
    ("_-_", []),
    (None, []),
])
def test_query_words(text, words):
    assert od.query_words(text) == words


def test_fold_is_the_api_fold():
    import api
    samples = ["Gauss", "ÖTSU", "ötsu", "Straße", "バーコード", "ｶﾞｳｽ", "ﬁlter", "Ångström", "  x  ", "",
               "telecentric lens", "İstanbul", "ΣΊΣΥΦΟΣ"]
    for s in samples:
        assert od.fold(s) == api._fold(s), s


# ---------------------------------------------------------------- 語形
@pytest.mark.parametrize("word, forms", [
    ("holes", ("holes", "hole")),
    ("boxes", ("boxes", "box")),
    ("patches", ("patches", "patch")),
    ("classes", ("classes", "class")),
    ("filters", ("filters", "filter")),
    ("edges", ("edges", "edge")),
    ("images", ("images", "image")),
    ("contours", ("contours", "contour")),
    ("bodies", ("bodies", "body")),
    ("lenses", ("lenses", "lense", "lens")),
    ("lens", ("lens",)),
    ("axis", ("axis",)),
    ("gauss", ("gauss",)),
    ("radius", ("radius",)),
    ("series", ("series",)),
    ("bias", ("bias",)),
    ("its", ("its",)),                                     # 4 字未満は割らない
    ("3ds", ("3ds",)),                                     # ラテン文字だけでない語は割らない
    ("ガウス", ("ガウス",)),
    ("filter", ("filter",)),
])
def test_word_forms(word, forms):
    assert od.word_forms(word) == forms


# ---------------------------------------------------------------- 照合の種類
@pytest.mark.parametrize("query, name, halcon, legacy, kind", [
    ("gauss_filter", "gauss_filter", "", True, "exact"),
    ("gauss filter", "gauss_filter", "", False, "exact"),
    ("gauss-filter", "gauss_filter", "", False, "exact"),
    ("GaussFilter", "gauss_filter", "", False, "exact"),
    ("  gauss_filter  ", "gauss_filter", "", False, "exact"),
    ("telecentric lens", "telecentric_lens", "", False, "exact"),
    ("gauss", "gauss_filter", "", True, "legacy"),
    ("filter gauss", "gauss_filter", "", False, "words"),
    ("fill holes", "fill_hole_x", "", False, "words"),     # 単数形で当たる
    ("lines color", "lines_x", "lines_color", False, "words"),   # HALCON 名でも当たる
    ("gaussfilter", "gauss_filter", "", False, "joined"),
    ("gaussfilter", "gauss_filter_xyz", "", False, "joined"),
    ("edgeimg", "edge_img_x", "", False, "joined"),         # 6 字以上は部分文字列で
    ("sobel", "so_bel", "", False, "joined"),               # 6 字未満は名前全体と一致する時だけ
    ("sobel", "so_bel_x", "", False, None),
    ("zzzz", "gauss_filter", "", False, None),
    ("", "gauss_filter", "", True, "legacy"),               # 語の無い問いは今の規則だけで決める
    ("   ", "gauss_filter", "", False, None),
    ("filter", "gauss", "", False, None),
    ("optics", "telecentric_lens", "", False, None),        # 分類・層には新しい照合を当てない
])
def test_name_match_kinds(query, name, halcon, legacy, kind):
    assert od.name_match(query, name, halcon, legacy=legacy) == kind


def test_exact_wins_over_legacy_and_legacy_over_new_rules():
    # 今の規則でも当たる行は ``legacy``(名前そのものだけ ``exact``)。新しい照合は今の当たりを消さない。
    assert od.name_match("gauss", "gauss", legacy=True) == "exact"
    assert od.name_match("gauss", "gauss_filter", legacy=True) == "legacy"
    assert od.name_match("gauss", "gauss_filter", legacy=False) == "words"


def test_name_stage_keeps_input_order_and_reports_legacy():
    rows = [{"name": "b_gauss_filter", "halcon": ""}, {"name": "gauss_filter", "halcon": ""},
            {"name": "median", "halcon": "gauss filter"}, {"name": "gaussfilterx", "halcon": None}]
    hits = od.name_stage("gauss filter", rows, legacy=lambda r: "gauss filter" in (r["halcon"] or ""))
    assert [(h.row["name"], h.match, h.legacy) for h in hits] == [
        ("b_gauss_filter", "words", False), ("gauss_filter", "exact", False),
        ("median", "legacy", True), ("gaussfilterx", "words", False)]
    kept = od.name_stage("gauss filter", rows, legacy=lambda r: False, keep=lambda r: r["name"] != "gauss_filter")
    assert "gauss_filter" not in [h.row["name"] for h in kept]


# ---------------------------------------------------------------- 今の規則で当たる物は全部当たる
def _fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(ch)).casefold()


def _old_cli_hits(query: str, rows: list[dict], hays: list[str]) -> set[str]:
    """1.3.1 の ``cmd_ops`` / ``api.list_ops`` の式を、核を使わずに写した物(干し草は畳んで渡す)。"""
    kw = _fold(query or "")
    return {r["name"] for r, hay in zip(rows, hays) if not kw or kw in hay}


def _old_mcp(query: str, hay: str) -> bool:
    """1.3.1 の ``Catalog.search`` の式を写した物。"""
    toks = [t for t in re.split(r"[\s,]+", (query or "").strip().lower()) if t]
    return not toks or all(t in hay for t in toks)


def _words_500(rows: list[dict]) -> list[str]:
    """名前・HALCON 名・分類から決まった手順で取った約 500 個の問い(1 語・2 語・大文字・前後の空白)。"""
    parts = sorted({p for r in rows for p in re.split(r"[_\s]+", r["name"]) if len(p) >= 3})
    cats = sorted({r["category"] for r in rows if r.get("category")})
    names = sorted(r["name"] for r in rows)
    qs = parts[::max(1, len(parts) // 250)][:250]
    qs += names[::max(1, len(names) // 120)][:120]
    qs += [n.replace("_", " ") for n in names[5::max(1, len(names) // 60)][:60]]
    qs += cats[:40] + [q.upper() for q in qs[:20]] + ["  " + q + " " for q in qs[20:30]]
    return qs


def test_every_legacy_hit_is_still_a_hit():
    """今の式で当たる行は、核の名前の段でも全部当たる(500 語 × 全行)。写した今の式が核の ``legacy`` と同じ。"""
    rows = _index_rows()
    hays = [_fold(r["name"] + " " + (r["halcon"] or "") + " " + (r["category"] or "")) for r in rows]
    mcp_hays = [od.mcp_haystack(r["name"], r["halcon"], r["category"], None, r["tier"]) for r in rows]
    queries = _words_500(rows)
    assert len(queries) >= 450
    grew = 0
    for q in queries:
        old = _old_cli_hits(q, rows, hays)
        cli = od.legacy_substring(q)
        assert {r["name"] for r in rows if cli(r)} == old, q
        now = {h.row["name"] for h in od.name_stage(q, rows, legacy=cli)}
        assert old <= now, (q, sorted(old - now)[:5])
        grew += len(now - old)
        mcp = od.legacy_mcp(q)
        old_m = {r["name"] for r, hay in zip(rows, mcp_hays) if _old_mcp(q, hay)}
        assert {r["name"] for r, hay in zip(rows, mcp_hays) if mcp(hay)} == old_m, q
        now_m = {h.row[0]["name"] for h in od.name_stage(q, list(zip(rows, mcp_hays)), legacy=lambda t: mcp(t[1]),
                                                       fields=lambda t: (t[0]["name"], t[0]["halcon"]))}
        assert old_m <= now_m, (q, sorted(old_m - now_m)[:5])
    assert grew > 0                                        # 新しい照合が何も足さない(素通りの)核でないこと


# ---------------------------------------------------------------- 名前の 3 形が名前そのものに当たる(全 op)
def test_every_name_in_three_forms_is_exact():
    rows = _index_rows()
    for r in rows:
        n = r["name"]
        for form in (n, n.replace("_", " "), n.replace("_", "-")):
            assert od.name_match(form, n, r["halcon"], legacy=False) == "exact", (form, n)


# ---------------------------------------------------------------- op の本数・facade の関数
def test_op_count_is_the_index_name_count():
    rows = _index_rows()
    assert od.op_count() == len({r["name"] for r in rows}) >= 3853


def test_is_facade_function_and_catalog_agree():
    import inspect

    import fullseye
    from fullseye.mcp.catalog import Catalog
    assert od.is_facade_function(len) and od.is_facade_function(fullseye.list_ops)
    assert not od.is_facade_function(int) and not od.is_facade_function(os)
    assert not od.is_facade_function("list_ops")
    idx = {r["name"] for r in _index_rows()}
    names = [n for n in fullseye.__all__ if od.is_facade_function(getattr(fullseye, n, None))]
    old = [n for n in fullseye.__all__ if callable(getattr(fullseye, n, None))
           and not inspect.isclass(getattr(fullseye, n, None)) and not inspect.ismodule(getattr(fullseye, n, None))]
    assert names == old
    cov = Catalog.load().coverage()
    assert cov["facade_not_in_index"] == len(set(names) - idx) > 0
