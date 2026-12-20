# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M1: MCP ``fullseye_search_ops``(``Catalog.search``)の名前の段。

* 空白・ハイフン・CamelCase で書いた名前(``gauss filter``)は、語の AND で数十行に当たり、
  名前そのものの行が既定の 20 行から落ちていた(DISC1 の a2 で 3,851/3,853 が既定の外)。
  名前そのもの(``match="exact"``)の行を先頭へ上げる。集合は変えず、並びだけ。
* 今の規則(1.3.1 の式。この試験の中に写した物)で当たる行は、今の順位の鍵のまま、``exact`` の行を
  除いた順で残る。新しい照合(語形・詰めた形)で増える行はその後ろで、行に ``match`` の印が付く。
  今の規則の行には ``match`` の鍵を足さない(返りの形を今と同じに保つ)。
* ``total`` と ``by_sources`` は、返す行の全体と数が合う。
"""
from __future__ import annotations

import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye.mcp.catalog import Catalog, Variant  # noqa: E402


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


def _old_search(cat, query: str) -> list[tuple[str, str, str]]:
    """1.3.1 の ``Catalog.search`` の当たりと並び(絞り込みなし)を、核を使わずに写した物。"""
    q = (query or "").strip().lower()
    toks = [t for t in re.split(r"[\s,]+", q) if t]
    hits = []
    for e in cat.entries.values():
        variants = e.variants or [Variant(in_sort=e.in_sort, out_sort=e.out_sort, category=e.category, tier=e.tier,
                                          halcon=e.halcon, dim=e.dim, sources=set(e.sources),
                                          note_paths=list(e.note_paths), note_refs=list(e.note_refs))]
        for v in variants:
            hay = " ".join(x for x in (e.name, v.halcon, v.category, v.dim, v.tier) if x).lower()
            if toks and not all(t in hay for t in toks):
                continue
            if not toks:
                rank = 2
            elif e.name.lower() == q or (v.halcon or "").lower() == q:
                rank = 0
            elif e.name.lower().startswith(q):
                rank = 1
            else:
                rank = 2
            canonical = 0 if (v.halcon and v.halcon == e.name) else 1
            hits.append(((rank, canonical, -e.quality(), e.name, v.in_sort or "", v.out_sort or ""), e, v))
    hits.sort(key=lambda t: t[0])
    return [(e.name, v.in_sort or "", v.out_sort or "") for _, e, v in hits]


def _keys(rows) -> list[tuple[str, str, str]]:
    return [(r["name"], r["in_sort"] or "", r["out_sort"] or "") for r in rows]


@pytest.mark.parametrize("query", ["gauss filter", "gauss-filter", "GaussFilter", "telecentric lens",
                                   "fill holes", "edge", "lens", "msa", "gauss", "optics lens", "edges"])
def test_old_hits_keep_their_order_and_exact_goes_first(cat, query):
    big = cat.search(query, limit=100000)
    rows = big["ops"]
    old = _old_search(cat, query)
    exact = [r for r in rows if r.get("match") == "exact"]
    assert rows[:len(exact)] == exact                                # exact の行が先頭
    rest = [k for k in _keys(rows[len(exact):]) if k in set(old)]
    assert rest == [k for k in old if k not in set(_keys(exact))]   # 今の当たりは今の順位のまま
    assert set(old) <= set(_keys(rows))                              # 今の当たりを消さない
    assert big["total"] == len(rows) and sum(big["by_sources"].values()) == len(rows)
    for r in rows:
        assert r.get("match") in (None, "exact", "words", "joined")
        if (r["name"], r["in_sort"] or "", r["out_sort"] or "") not in set(old):
            assert r.get("match") in ("exact", "words", "joined")    # 新しい行には印がある


@pytest.mark.parametrize("query, op, kind", [
    ("gauss filter", "gauss_filter", "exact"), ("gauss-filter", "gauss_filter", "exact"),
    ("GaussFilter", "gauss_filter", "exact"), ("telecentric lens", "telecentric_lens", "exact"),
    ("fill holes", "fill_holes", "exact"),
    ("gaussfilter", "gauss_filter", "joined"),          # 詰めた形は名前そのものと数えない(先頭へは上げない)
])
def test_the_named_op_is_in_the_default_rows(cat, query, op, kind):
    from fullseye.mcp import server as M
    r = M.call_tool("fullseye_search_ops", {"query": query}, cat)
    sc = r["structuredContent"]
    names = [row["name"] for row in sc["ops"]]
    assert op in names, names
    assert [row.get("match") for row in sc["ops"] if row["name"] == op][0] == kind
    if kind == "exact":
        assert sc["ops"][0]["name"] == op


def test_old_rows_keep_their_keys(cat):
    rows = cat.search("gauss", limit=50)["ops"]
    legacy = [r for r in rows if "match" not in r]
    assert legacy, rows[:3]
    assert set(legacy[0]) == {"name", "sources", "in_sort", "out_sort", "category", "tier", "halcon", "dim",
                              "has_note"}


def test_empty_query_is_the_old_listing(cat):
    a = cat.search("", limit=100000)
    assert _keys(a["ops"]) == _old_search(cat, "")
    assert len(a["ops"]) >= 3800
    assert all("match" not in r for r in a["ops"])


def test_filters_still_apply_to_the_new_rows(cat):
    rows = cat.search("gauss filter", in_sort="image", limit=1000)["ops"]
    assert rows and all(r["in_sort"] == "image" for r in rows)
    rows = cat.search("gauss filter", source="ledger", limit=1000)["ops"]
    assert all("ledger" in r["sources"] for r in rows)


def test_three_name_forms_are_in_the_default_rows_sampled(cat, monkeypatch):
    from fullseye.mcp import server as M
    from fullseye import opdiscover
    import fullseye
    # The name forms do not lean on the description stage: run the handler as is, with that stage empty (M2).
    # / 名前の 3 形は説明の段に頼らない。ハンドラはそのまま、説明の段だけを空にする。
    monkeypatch.setattr(opdiscover, "description_stage",
                        lambda *a, **k: {"ops": [], "total": 0, "returned": 0, "truncated": False,
                                         "error": None, "ran": True})
    with open(os.path.join(os.path.dirname(fullseye.__file__), "data", "OP_INDEX.json"), encoding="utf-8") as fh:
        names = sorted(r["name"] for r in json.load(fh)["ops"])
    assert len(names) >= 3853
    missed = []
    for n in names[::16]:
        for form in (n, n.replace("_", " "), n.replace("_", "-")):
            sc = M.call_tool("fullseye_search_ops", {"query": form}, cat)["structuredContent"]
            if n not in [row["name"] for row in sc["ops"]]:
                missed.append(form)
    assert not missed, missed[:10]
