# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M4(F5): MCP ``fullseye_find_ops`` の既定の行数と「続きがある」。

* 直す前: ``limit`` を省くと提案 7 件(op 5 行 + レシピ 2)で、続きがあるかを返りから知る手が無かった
  (``total`` は同じ物をまとめる前の当たりの数で、返した行の数と比べられない)。
* 今: 既定はシステムの値 ``mcp_find_ops_k``(値 3・5・7・12、既定 12、締めるだけ)で、op 10 行 + レシピ 2。
  ``find_ops_k`` が既定(7)より締めてあれば、その値も上限(今の締めを緩めない)。
* 足した鍵: ``returned``(返した op の行数)・``truncated``(返していない op の行が在る)・``more``(続きが
  ある時の 1 文。本文の最後の行にも同じ文)・``functions``・``n_ops``。
* ``search_ops``(Python)の ``returned``・``truncated``・``more`` は、同じ物をまとめた後の行から作る。
"""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opdiscover as OD  # noqa: E402
from fullseye.mcp import server as S  # noqa: E402
from fullseye.mcp.catalog import Catalog  # noqa: E402
from fullseye.mcp.handles import HandleStore  # noqa: E402


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


@pytest.fixture()
def store():
    return HandleStore(roots=[])


def _find(cat, store, **args):
    r = S.call_tool("fullseye_find_ops", args, cat, store)
    assert not r.get("isError"), r
    return r


def test_system_value_mcp_find_ops_k():
    from fssystem import SYSTEM_PARAMS, get_system
    p = SYSTEM_PARAMS["mcp_find_ops_k"]
    assert tuple(p["values"]) == (3, 5, 7, 12) and p["default"] == 12 and p["tightens_only"] is True
    assert "fullseye/mcp/server.py" in p["applied_by"]
    assert get_system("mcp_find_ops_k") == 12
    assert get_system("find_ops_k") == 7            # Python・CLI の既定は 7 のまま


def test_default_is_ten_op_rows_and_two_recipes(cat, store):
    from fssystem import get_system
    r = _find(cat, store, query="edge detection")
    sc = r["structuredContent"]
    assert len(sc["proposals"]) == 12
    assert len(sc["recipes"]) <= get_system("find_ops_recipe_max")
    assert len(sc["ops"]) == 12 - get_system("find_ops_recipe_max") == 10
    assert sc["returned"] == len(sc["ops"])
    assert sc["truncated"] is True
    assert "limit" in sc["more"] and str(S.MAX_SEARCH_LIMIT) in sc["more"]
    text = r["content"][0]["text"]
    assert text.rstrip("\n").splitlines()[-1] == "more: " + sc["more"]
    assert sc["n_ops"] == OD.op_count()
    assert isinstance(sc["functions"], list)
    assert all(f.get("note") == OD.FUNCTION_NOTE for f in sc["functions"])


def test_schema_default_is_twelve():
    assert S.TOOLS["fullseye_find_ops"]["inputSchema"]["properties"]["limit"]["default"] == 12
    for profile in ("full", "minimal"):
        rows = {t["name"]: t for t in S.handle_tools_list({"profile": profile})["tools"]}
        assert rows["fullseye_find_ops"]["inputSchema"]["properties"]["limit"]["default"] == 12


def test_a_larger_limit_never_returns_fewer_op_rows(cat, store):
    counts = [len(_find(cat, store, query="edge detection", limit=n)["structuredContent"]["ops"])
              for n in (3, 5, 7, 12, 20, 40)]
    assert counts == sorted(counts), counts
    assert counts[3] == 10


def test_tightened_find_ops_k_also_caps_the_mcp_default(cat, store):
    from fssystem import system
    with system(find_ops_k=5):
        sc = _find(cat, store, query="edge detection")["structuredContent"]
        assert len(sc["proposals"]) <= 5
        schema = {t["name"]: t for t in S.handle_tools_list({"profile": "full"})["tools"]}
        assert schema["fullseye_find_ops"]["inputSchema"]["properties"]["limit"]["default"] == 5
    with system(mcp_find_ops_k=7):
        sc = _find(cat, store, query="edge detection")["structuredContent"]
        assert len(sc["proposals"]) == 7 and len(sc["ops"]) == 5


def test_not_truncated_when_every_row_fits(cat, store):
    for query in ("zzqxqq", "telecentric"):        # 0 件と、既定の行数に収まる問い(7 件)
        r = _find(cat, store, query=query)
        sc = r["structuredContent"]
        assert sc["returned"] == len(sc["ops"]) < 10 and sc["truncated"] is False and "more" not in sc
        assert "more: " not in r["content"][0]["text"]


def _fake_search(names, *, truncated):
    """検索の偽物。*truncated* が ``None`` なら ``truncated`` の鍵を付けない(既存の試験の偽物と同じ形)。"""
    def fake(query, k=None, **_kwargs):
        rows = [{"name": n, "in_sort": "image", "out_sort": "image", "summary": "s", "score": 1.0,
                 "next_call": "next"} for n in names]
        out = {"ok": True, "reason": "ok", "query": query, "lang": "en", "total": len(rows),
               "ops": rows[:k], "hint": ""}
        if truncated is not None:
            out["truncated"] = truncated or len(rows) > k
        return out
    return fake


def _runnable_names(n):
    """find_ops と同じ鍵(``opsearch.mcp_runnable_keys``)で、走る名前と走らない名前を n 個ずつ。"""
    from fullseye import opsearch as O
    keys = O.mcp_runnable_keys()
    run = sorted(k for k in keys if isinstance(k, str))
    variant_names = {k[0] for k in keys if isinstance(k, tuple)}
    not_run = sorted(x for x in OD.index_names() if x not in keys and x not in variant_names)
    return run[:n], not_run[:n]


@pytest.mark.parametrize("search_truncated", [None, False])
def test_executable_only_truncated_when_more_runnable_candidates_were_drawn(monkeypatch, cat, store,
                                                                            search_truncated):
    """引いた候補の中に、返していない走る候補が在れば truncated(検索の返りに鍵が無い偽物でも)。"""
    import fullseye.opsearch as O
    run, _ = _runnable_names(30)
    monkeypatch.setattr(O, "search_ops", _fake_search(run, truncated=search_truncated))
    sc = _find(cat, store, query="anything", executable_only=True, limit=5)["structuredContent"]
    op_limit = len(sc["ops"])
    assert op_limit >= 1 and sc["returned"] == op_limit and sc["truncated"] is True and sc["more"]


def test_executable_only_truncated_when_the_search_had_more_hits(monkeypatch, cat, store):
    import fullseye.opsearch as O
    run, not_run = _runnable_names(30)
    names = [run[0]] + not_run[:5]
    monkeypatch.setattr(O, "search_ops", _fake_search(names, truncated=True))
    sc = _find(cat, store, query="anything", executable_only=True, limit=5)["structuredContent"]
    assert sc["returned"] == len(sc["ops"]) == 1 and sc["truncated"] is True


def test_executable_only_not_truncated_when_nothing_is_left(monkeypatch, cat, store):
    import fullseye.opsearch as O
    run, not_run = _runnable_names(30)
    names = [run[0]] + not_run[:5]
    monkeypatch.setattr(O, "search_ops", _fake_search(names, truncated=False))
    sc = _find(cat, store, query="anything", executable_only=True, limit=5)["structuredContent"]
    assert sc["returned"] == 1 and sc["truncated"] is False and "more" not in sc


def test_search_ops_truncated_is_counted_after_merging_the_same_op():
    from fullseye.opsearch import search_ops
    whole = search_ops("threshold", 100000)
    n = len(whole["ops"])
    assert whole["total"] > n, "the query must have rows merged as the same op"
    assert whole["returned"] == n and whole["truncated"] is False and "more" not in whole
    exact = search_ops("threshold", n)
    assert exact["returned"] == n and exact["truncated"] is False
    short = search_ops("threshold", n - 1)
    assert short["returned"] == n - 1 and short["truncated"] is True and short["more"]
    assert [o["name"] for o in short["ops"]] == [o["name"] for o in whole["ops"][:n - 1]]
