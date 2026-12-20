# -*- coding: utf-8 -*-
"""FIND1: 全 op の ``next_call``(Python・MCP・CLI の 3 つの面)と ``op_cards`` のカードが、土台と同じ。

基準 ``tests/data/find1_next_call_baseline_2026_12_20.json`` は、FIND1 の前の土台
(``rel/1.3.1`` の ``b4db8d4550``。``fullseye/opsearch.py``・``fullseye/data`` は ``e53d0b4850``・
``dc76d90b0c`` と同じ)の写しで、この試験の ``collect_next_calls``・``collect_cards``・
``collect_row_keys`` をそのまま走らせて作った。

* ``next_call``: 検索の索引(``OP_SEARCH.json``)の全部の行(型違いの版を含む。名前ごとにまとめ、値は sha256 の先頭 12 桁)について、
  ``search_ops`` が行に付ける ``_next_call_skeleton(row, surface)`` の値。1 つも変わってはいけない
  (設計 5.8 節: ``_graph_edge_for_variant`` を変えると n 項の Python の骨格が誤りになる)。
* ``op_cards``: 全部の名前のカード(``json.dumps(sort_keys=True, allow_nan=True)`` の sha256)。
  変わってよいのは ``CARDS_ALLOWED_TO_CHANGE`` に名指しした名前だけ(M3 で ``executable`` と n 項の
  カードの引き当てを直した 798 枚)。
* ``search_ops``・``find_ops`` の行の鍵: 土台で全部の行に在った鍵は、今も全部の行に在る(足すのはよい)。
"""
from __future__ import annotations

import hashlib
import json
import os
import warnings

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "data", "find1_next_call_baseline_2026_12_20.json")
SURFACES = ("python", "mcp", "cli")

#: M3(``op_cards`` だけの引き当て)で変わってよいカードの名前。名指しの外が変わったら落ちる。
#: 一覧は ``tests/data/find1_op_cards_changed_2026_12_20.json``(798 枚、前後の中身は記録の ``OP_CARDS_DIFF.json``)。
#: 内訳: n 項(入力が × でつないだ型)のカードに edge が引き当たった物(``inputs``・``output``・``parameters``・
#: ``python_call`` が埋まる。そのうち 318 枚は ``executable`` が偽 → 真)と、``identity``(名前で走る op。偽 → 真)。
with open(os.path.join(HERE, "data", "find1_op_cards_changed_2026_12_20.json"), encoding="utf-8") as _fh:
    CARDS_ALLOWED_TO_CHANGE: frozenset[str] = frozenset(json.load(_fh)["changed"])
assert len(CARDS_ALLOWED_TO_CHANGE) == 798, len(CARDS_ALLOWED_TO_CHANGE)

#: 行の鍵を見る問い(英語・日本語・名前・n 項の op が出る問い)
KEY_QUERIES = ("threshold", "remove noise", "edges", "telecentric lens", "円の直径を測る",
               "add image", "point cloud plane", "barcode", "ノイズ", "gauss filter")


def _search_rows():
    from fullseye import opsearch as S
    return S._load_data(S.PKG_SEARCH)["ops"]


def _hash(obj) -> str:
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def collect_next_calls(full: bool = False) -> dict:
    """名前 → 索引の行(型違いの版)ごとの [in_sort, out_sort, python, mcp, cli] の sha256(``full`` なら中身)。"""
    from fullseye import opsearch as S
    out: dict[str, list] = {}
    for r in _search_rows():
        row = {"name": r["n"], "in_sort": S.normalize_sort(r.get("i")), "out_sort": S.normalize_sort(r.get("o"))}
        value = [row["in_sort"], row["out_sort"]] + [S._next_call_skeleton(dict(row), surface=s) for s in SURFACES]
        out.setdefault(row["name"], []).append(value if full else _hash(value))
    return out


def collect_cards(full: bool = False) -> dict:
    """名前 → カードの列の sha256(``full`` なら中身そのもの)。例外は ``"error:<型>"``。"""
    from fullseye import opsearch as S
    names = sorted({row["name"] for row in S._load_data(S.PKG_CARDS)["ops"]})
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for name in names:
            try:
                r = S.op_cards([name], budget_tokens=10 ** 7)
                value = {"cards": r.get("cards"), "missing": r.get("missing")}
                out[name] = value if full else _hash(value)
            except Exception as exc:                          # noqa: BLE001
                out[name] = "error:%s" % type(exc).__name__
    return out


def collect_row_keys() -> dict:
    """入口ごとに、問いの行の「全部の行に在る鍵」と「どれかの行に在る鍵」。"""
    import fullseye
    from fullseye.mcp import server as M
    from fullseye.mcp.catalog import Catalog
    cat = Catalog.load()
    rows = {"search_ops": [], "find_ops": []}
    for q in KEY_QUERIES:
        rows["search_ops"].extend(fullseye.search_ops(q, 20)["ops"])
        sc = M.call_tool("fullseye_find_ops", {"query": q}, cat).get("structuredContent") or {}
        rows["find_ops"].extend(sc.get("ops") or ())
    out = {}
    for entry, rs in rows.items():
        keys = [set(r) for r in rs]
        out[entry] = {"every": sorted(set.intersection(*keys)), "any": sorted(set.union(*keys)), "rows": len(rs)}
    return out


@pytest.fixture(scope="module")
def baseline():
    with open(BASELINE, encoding="utf-8") as fh:
        base = json.load(fh)
    assert len(base["next_call"]) >= 3853 and sum(map(len, base["next_call"].values())) >= 3859
    assert len(base["cards"]) >= 3853
    return base


def test_next_call_unchanged(baseline):
    now = collect_next_calls()
    assert set(now) == set(baseline["next_call"]), sorted(set(now) ^ set(baseline["next_call"]))[:20]
    changed = sorted(n for n in now if now[n] != baseline["next_call"][n])
    assert not changed, "%d ops changed next_call, first: %s" % (len(changed), changed[:20])


def test_op_cards_unchanged_outside_the_named_set(baseline):
    now = collect_cards()
    assert set(now) == set(baseline["cards"]), sorted(set(now) ^ set(baseline["cards"]))[:20]
    changed = sorted(n for n in now if now[n] != baseline["cards"][n])
    outside = [n for n in changed if n not in CARDS_ALLOWED_TO_CHANGE]
    assert not outside, "%d cards changed outside the named set: %s" % (len(outside), outside[:20])
    assert len(changed) == len(CARDS_ALLOWED_TO_CHANGE), (len(changed), len(CARDS_ALLOWED_TO_CHANGE))


def test_row_keys_kept(baseline):
    now = collect_row_keys()
    for entry, keys in baseline["row_keys"].items():
        assert set(keys["every"]) <= set(now[entry]["every"]), (entry, sorted(set(keys["every"]) - set(now[entry]["every"])))
        assert set(keys["any"]) <= set(now[entry]["any"]), (entry, sorted(set(keys["any"]) - set(now[entry]["any"])))
