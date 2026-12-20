# -*- coding: utf-8 -*-
"""FIND1: opsearch remembers its derived tables without changing a result.

search_ops は行ごとの目的語の組・同一実装の表・見本の表を毎回作り直していた
(10 個の問いで 3.1 秒のうち約 2.7 秒)。覚えた値は元の物と組で持ち、元が ``is`` で
同じ時だけ使う。ここでは (1) 覚えた値を使っても返りが同じ (2) 元を差し替えた時・
戻した時に古い値が出ない (3) 実際に覚えている、を確かめる。全数(約 26,700 個の問い)の
比べは記録の側(FIND1 の PROGRESS.md)。
"""
from __future__ import annotations

import copy
import json

import pytest

from fullseye import opsearch


_QUERIES = ("threshold", "テレセントリックレンズの歪みを測る", "measure surface roughness",
            "edges", "remove small regions", "穴を埋める", "telecentric", "fill holes")


def _fresh(monkeypatch):
    """Forget every remembered table (the index and data loaders stay cached)."""
    monkeypatch.setattr(opsearch, "_MEMO", {})


def test_remembered_tables_are_reused():
    assert opsearch._identity_tables() is opsearch._identity_tables()
    assert opsearch._probe_map() is opsearch._probe_map()


@pytest.mark.parametrize("query", _QUERIES)
def test_search_result_is_the_same_cold_and_warm(monkeypatch, query):
    _fresh(monkeypatch)
    cold = json.dumps(opsearch.search_ops(query, 110), sort_keys=True, ensure_ascii=False, default=repr)
    warm = json.dumps(opsearch.search_ops(query, 110), sort_keys=True, ensure_ascii=False, default=repr)
    assert cold == warm


def test_identity_tables_follow_a_replaced_graph(monkeypatch):
    before, _ = opsearch._identity_tables()
    assert "decode_fringe" in before
    g = copy.deepcopy(opsearch._graph())
    g["edges"] = [e for e in g["edges"] if e["op"] != "decode_fringe"]
    with monkeypatch.context() as m:
        m.setitem(opsearch._CACHE, "json:OP_GRAPH.json", g)
        during, _ = opsearch._identity_tables()
        assert "decode_fringe" not in during
    after, _ = opsearch._identity_tables()
    assert "decode_fringe" in after
    assert after == before


def test_probe_map_follows_a_replaced_probe_table(monkeypatch):
    real = opsearch._probe_map()
    assert real
    data = opsearch._load_data(opsearch.PKG_PROBE)
    fake = dict(data, ops=data["ops"][:3])
    with monkeypatch.context() as m:
        m.setitem(opsearch._CACHE, "data:" + opsearch.PKG_PROBE, fake)
        assert len(opsearch._probe_map()) <= 3
    assert opsearch._probe_map() == real


def test_purpose_groups_follow_a_replaced_row():
    rows = [{"n": "a", "s": {"en": "measure the diameter of a hole"}},
            {"n": "b", "s": {"en": "nothing here"}}]
    first = opsearch._row_purpose_groups_cached(rows, 0)
    assert first == frozenset(opsearch._row_purpose_groups(rows[0]))
    rows[0] = {"n": "a", "s": {"en": "nothing here"}}
    assert opsearch._row_purpose_groups_cached(rows, 0) == frozenset(opsearch._row_purpose_groups(rows[0]))
    other = [dict(r) for r in rows]
    assert opsearch._row_purpose_groups_cached(other, 1) == frozenset(opsearch._row_purpose_groups(other[1]))


def test_purpose_groups_follow_a_replaced_group_table(monkeypatch):
    rows = [{"n": "a", "s": {"en": "zzqqx widget"}}]
    assert opsearch._row_purpose_groups_cached(rows, 0) == frozenset()
    monkeypatch.setattr(opsearch, "_PURPOSE_GROUPS", (("zz_test", ("zzqqx",)),))
    assert opsearch._row_purpose_groups_cached(rows, 0) == frozenset({"zz_test"})
