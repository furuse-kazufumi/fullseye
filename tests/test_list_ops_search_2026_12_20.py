# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M1: ``fullseye.list_ops(search=...)`` の名前の段と層(REVIEW 131 の A-4・A-5)。

* A-4: ``list_ops(search="telecentric")`` が 0 行だった(``include_ledger=True`` なら 7 行)。
  既定 ``include_ledger=None`` は「検索語があれば全部の層、無ければ今と同じ」。``True``・``False`` の明示は今と同じ層。
* A-4: ``list_ops(sort="table")`` が「知らない型」と言い切っていた(台帳には 432 本)。台帳にだけ在る型は、
  その本数と ``include_ledger=True`` を文に書く。
* A-5: ``list_ops(sort="IMAGE", include_ledger=True)`` が 571 行、``"image"`` が 973 行だった。
* 検索語がある時の行は写しに ``match="name"`` を足す。検索語が無い時の行は 1 バイトも変えない。
* 今の規則(1.3.1 の式。この試験の中に写した物)の当たりは、今の並びで先に出る。
"""
from __future__ import annotations

import os
import sys
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api  # noqa: E402
import fullseye as fs  # noqa: E402


def _fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(ch)).casefold()


def _old(search: str, *, ledger: bool) -> list[str]:
    """1.3.1 の ``list_ops(search=)`` の当たりと並び(*ledger* は ``include_ledger``)。"""
    rows = api._rows() + (api.ledger_rows() if ledger else [])
    kw = _fold(search)
    hits = [r for r in rows if not kw or kw in _fold(r["name"] + " " + (r["halcon"] or "") + " " + r["category"])]
    return [r["name"] for r in sorted(hits, key=lambda r: (r["tier"], r["in_sort"] or "", r["name"]))]


def _names(rows) -> list[str]:
    return [r["name"] for r in rows]


# ---------------------------------------------------------------- A-4: 層
def test_a_search_looks_in_every_tier_by_default():
    found = _names(fs.list_ops(search="telecentric"))
    assert len(found) == len(fs.list_ops(search="telecentric", include_ledger=True)) >= 7
    assert "telecentric_lens" in found


def test_explicit_false_keeps_the_image_vocabulary():
    rows = fs.list_ops(search="telecentric", include_ledger=False)
    assert all(r["tier"] != "ledger" for r in rows)
    assert not rows


def test_no_search_is_unchanged():
    plain = fs.list_ops()
    assert plain == fs.list_ops(include_ledger=False)
    assert all("match" not in r for r in plain)
    assert {r["tier"] for r in plain} <= {"registry", "nary"}
    assert fs.list_ops(search="") == plain
    assert fs.list_ops(search=None) == plain


def test_sort_alone_does_not_widen_the_tiers():
    rows = fs.list_ops(sort="image")
    assert rows and all(r["tier"] != "ledger" for r in rows)


def test_rows_with_a_search_carry_match_name_on_a_copy():
    rows = fs.list_ops(search="gauss")
    assert rows and all(r["match"] == "name" for r in rows)
    assert all("match" not in r for r in api._rows())                # 元の行(索引と同じ形)に鍵を足さない
    assert all("match" not in r for r in api.ledger_rows())


# ---------------------------------------------------------------- 今の規則の当たりは今の並びで先
@pytest.mark.parametrize("query", ["gauss", "edge", "otsu", "ÖTSU", "msa", "telecentric", "lens", "fill_holes",
                                   "threshold", "optics", "GAUSS", "edges", "lines", "contours", "images"])
def test_old_hits_first_in_the_old_order(query):
    # 既定(全層): 前の既定(画像の語彙)の当たりが先頭に同じ並びで、その後に台帳の今の当たり。
    now = _names(fs.list_ops(search=query))
    before_default = _old(query, ledger=False)
    assert now[:len(before_default)] == before_default
    assert set(_old(query, ledger=True)) <= set(now)
    # 明示の True と False: その層の今の並びが先頭。
    assert _names(fs.list_ops(search=query, include_ledger=True))[:len(_old(query, ledger=True))] \
        == _old(query, ledger=True)
    assert _names(fs.list_ops(search=query, include_ledger=False))[:len(before_default)] == before_default


@pytest.mark.parametrize("query, op", [
    ("telecentric lens", "telecentric_lens"), ("telecentric-lens", "telecentric_lens"),
    ("TelecentricLens", "telecentric_lens"), ("  telecentric  ", "telecentric_lens"),
    ("gauss filter", "gauss_filter"), ("GaussFilter", "gauss_filter"), ("gaussfilter", "gauss_filter"),
    ("fill holes", "fill_holes"),
])
def test_name_spellings_are_found(query, op):
    assert op in _names(fs.list_ops(search=query))


def test_new_rows_come_after_the_old_ones():
    rows = fs.list_ops(search="gauss filter")
    old = _old("gauss filter", ledger=True)
    names = _names(rows)
    assert set(names[:len(old)]) == set(old)
    assert names[len(old)] == "gauss_filter"                         # 新しい当たりの中では名前そのものが先頭


def test_old_hits_stay_ahead_of_a_new_exact_name():
    old = _old("central moments", ledger=False)
    names = _names(fs.list_ops(search="central moments"))
    assert old and "central_moments" not in old
    assert names[:len(old)] == old and "central_moments" in names[len(old):]


# ---------------------------------------------------------------- A-5 と知らない型
def test_sort_case_does_not_drop_the_ledger():
    lower = fs.list_ops(sort="image", include_ledger=True)
    upper = fs.list_ops(sort="IMAGE", include_ledger=True)
    assert len(lower) == len(upper) > 571
    assert _names(lower) == _names(upper)
    assert len(fs.list_ops(sort="IMAGE")) == len(fs.list_ops(sort="image"))


def test_a_ledger_only_sort_says_how_many_and_how():
    with pytest.raises(ValueError) as ei:
        fs.list_ops(sort="table")
    n = len(fs.list_ops(sort="table", include_ledger=True))
    assert n > 0
    msg = str(ei.value)
    assert "sort 'table' has %d typed-ledger ops and none in the image vocabulary" % n in msg
    assert "include_ledger=True" in msg
    with pytest.raises(ValueError, match="unknown sort"):
        fs.list_ops(sort="no_such_sort_zz")


def test_a_ledger_only_sort_with_a_search_needs_nothing_more():
    rows = fs.list_ops(sort="table", search="msa")
    assert rows and all(r["tier"] == "ledger" for r in rows)


# ---------------------------------------------------------------- 名前の 3 形(抜き取り。全数は記録の台本)
def test_three_name_forms_are_found_sampled():
    import json
    with open(os.path.join(os.path.dirname(fs.__file__), "data", "OP_INDEX.json"), encoding="utf-8") as fh:
        names = sorted(r["name"] for r in json.load(fh)["ops"])
    assert len(names) >= 3853
    missed = []
    for n in names[::16]:
        for form in (n, n.replace("_", " "), n.replace("_", "-")):
            if n not in _names(fs.list_ops(search=form)):
                missed.append(form)
    assert not missed, missed[:10]
