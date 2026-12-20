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
    assert [r["name"] for r in rows if r["tier"] == "ledger"] == []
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
    # M2: the name rows carry "name", the description rows after them "description" (design D10).
    assert rows and rows[0]["match"] == "name" and all(r["match"] in ("name", "description") for r in rows)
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
            if n not in _names(fs.list_ops(search=form, search_in="name")):
                missed.append(form)
    assert not missed, missed[:10]


# ================================================================ M2: 説明の段・search_in・0 件の警告
import warnings  # noqa: E402

from fullseye import opdiscover as _od  # noqa: E402
from fullseye import opsearch as _opsearch  # noqa: E402


def test_description_rows_follow_the_name_rows():
    rows = fs.list_ops(search="telecentric lens")
    kinds = [r["match"] for r in rows]
    assert kinds == sorted(kinds, key=lambda k: k != "name")              # name の行が先、description が後ろ
    names = [r["name"] for r in rows if r["match"] == "name"]
    desc = [r for r in rows if r["match"] == "description"]
    assert "telecentric_lens" in names and desc
    assert not {r["name"] for r in desc} & set(names)
    assert all(isinstance(r["summary"], str) and isinstance(r["score"], float) for r in desc)
    assert len(desc) <= 10


def test_search_in_name_is_the_name_stage_only(monkeypatch):
    allrows = fs.list_ops(search="telecentric lens")

    def boom(*a, **k):
        raise AssertionError("the description index must not be read")
    monkeypatch.setattr(_opsearch, "search_ops", boom)
    only = fs.list_ops(search="telecentric lens", search_in="name")
    assert [r["name"] for r in only] == [r["name"] for r in allrows if r["match"] == "name"]
    assert {r["match"] for r in only} == {"name"}


@pytest.mark.parametrize("bad", ["names", "", None, "description"])
def test_search_in_takes_two_values(bad):
    with pytest.raises(ValueError, match="search_in"):
        fs.list_ops(search="gauss", search_in=bad)


def test_explicit_false_keeps_the_description_rows_in_the_image_vocabulary():
    rows = fs.list_ops(search="telecentric distortion", include_ledger=False)
    assert rows                                   # description rows are there (9 at M6b)
    assert all(r["tier"] != "ledger" for r in rows)


def test_description_rows_respect_the_sort():
    rows = fs.list_ops(search="absolute difference of two images", sort="image")
    desc = [r for r in rows if r["match"] == "description"]
    assert desc
    from fullseye.opsearch import normalize_sort
    assert all(normalize_sort(r["in_sort"]) == "image" or _fold(r["in_sort"]) == "image" for r in desc)


def test_zero_rows_warn_once_with_a_way_to_silence_it():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        assert fs.list_ops(search="zzzzqqxxv") == []
    got = [x for x in w if issubclass(x.category, _od.NoOpMatchWarning)]
    assert len(got) == 1 and issubclass(_od.NoOpMatchWarning, UserWarning)
    msg = str(got[0].message)
    assert '"zzzzqqxxv"' in msg and "filterwarnings" in msg and _od.HOW_TO_FIND["zero"].en in msg
    assert "NoOpMatchWarning" not in getattr(fs, "__all__", ())


def test_no_search_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error", _od.NoOpMatchWarning)
        assert fs.list_ops()
        # A blank-only word is not a search (1.3.1 returns [] for it, as before): no stages, no warning.
        assert fs.list_ops(search="   ") == []


def test_a_failed_description_search_raises_in_python(monkeypatch):
    def broken(*a, **k):
        raise OSError("index unreadable")
    monkeypatch.setattr(_opsearch, "search_ops", broken)
    with pytest.raises(OSError, match="index unreadable"):
        fs.list_ops(search="telecentric lens")
    assert fs.list_ops(search="telecentric lens", search_in="name")
