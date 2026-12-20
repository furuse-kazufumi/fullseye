# -*- coding: utf-8 -*-
"""FIND1 M2: MCP ``fullseye_search_ops`` adds the description stage, ``n_ops`` and the zero-hit ``hint``.

名前の段(``ops``)は今のまま。説明で当たった op は ``description_matches`` に別に出し、0 件の時は
``hint`` で次の手を言う。説明の検索が走らなかった時は ``description_matches: null`` と
``description_error``(「説明で 0 件」と言わない)。空の問いは今と同じ一覧で、説明の段を走らせない。
"""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opdiscover as od  # noqa: E402
from fullseye import opsearch  # noqa: E402
from fullseye.mcp import server as M  # noqa: E402
from fullseye.mcp.catalog import Catalog  # noqa: E402


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


def _call(cat, **args):
    r = M.call_tool("fullseye_search_ops", args, cat)
    assert not r.get("isError"), r
    text = "\n".join(c.get("text", "") for c in r.get("content", ()) if isinstance(c, dict))
    return r["structuredContent"], text


@pytest.mark.parametrize("query", ["telecentric lens", "テレセントリックレンズの歪みを測る", "measure surface roughness"])
def test_description_matches_follow_and_do_not_repeat_the_name_rows(cat, query):
    sc, text = _call(cat, query=query)
    dm = sc["description_matches"]
    assert set(dm) == {"total", "returned", "truncated", "ops"}
    assert dm["returned"] == len(dm["ops"]) > 0 and len(dm["ops"]) <= 10
    assert not {r["name"] for r in dm["ops"]} & {r["name"] for r in sc["ops"]}
    for r in dm["ops"]:
        assert r["match"] == "description" and isinstance(r["summary"], str) and isinstance(r["score"], float)
        assert {"name", "sources", "in_sort", "out_sort", "category", "tier", "halcon", "dim", "has_note"} <= set(r)
    assert sc["n_ops"] == od.op_count()
    assert "hint" not in sc and "description_error" not in sc
    assert dm["ops"][0]["name"] in text


def test_the_name_rows_are_unchanged_by_the_description_stage(cat):
    for q in ("gauss", "edge", "telecentric lens", "otsu"):
        sc, _ = _call(cat, query=q)
        direct = cat.search(q, limit=len(cat.entries) * 2)["ops"][:20]
        assert sc["ops"] == direct


def test_zero_hits_give_a_hint_in_both_languages(cat):
    sc, text = _call(cat, query="zzzzqqxxv", in_sort="image")
    assert sc["ops"] == [] and sc["description_matches"]["ops"] == []
    z = od.HOW_TO_FIND["zero"]
    assert z.en in sc["hint"] and z.ja in sc["hint"] and "in_sort=image" in sc["hint"]
    assert sc["hint"] in text


def test_empty_query_is_the_old_listing_without_the_description_stage(cat, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the description index must not be read")
    monkeypatch.setattr(opsearch, "search_ops", boom)
    sc, _ = _call(cat, query="")
    assert "description_matches" not in sc and "description_error" not in sc and "hint" not in sc
    assert sc["ops"] == cat.search("", limit=len(cat.entries) * 2)["ops"][:20]


def test_a_failed_description_search_is_null_with_the_reason(cat, monkeypatch):
    def broken(*a, **k):
        raise OSError("index unreadable")
    monkeypatch.setattr(opsearch, "search_ops", broken)
    sc, text = _call(cat, query="zzzzqqxxv")
    assert sc["description_matches"] is None and "OSError: index unreadable" in sc["description_error"]
    assert "did not run" in sc["hint"] and "or description matched" not in sc["hint"]
    assert "OSError: index unreadable" in text
    sc, _ = _call(cat, query="gauss")
    assert sc["ops"] and sc["description_matches"] is None and "hint" not in sc


@pytest.mark.parametrize("args, check", [
    ({"in_sort": "image"}, lambda r: r["in_sort"] == "image"),
    ({"source": "ledger"}, lambda r: "ledger" in r["sources"]),
    ({"dim": "optics"}, lambda r: str(r["dim"]).lower() == "optics"),
])
def test_the_filters_apply_to_the_description_rows_too(cat, args, check):
    sc, _ = _call(cat, query="telecentric distortion", **args)
    rows = sc["description_matches"]["ops"]
    assert all(check(r) for r in rows), [(r["name"], r["in_sort"], r["sources"], r["dim"]) for r in rows]
    assert all(check(r) for r in sc["ops"])
