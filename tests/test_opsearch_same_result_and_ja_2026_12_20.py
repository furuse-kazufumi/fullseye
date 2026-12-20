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


# ---------------------------------------------------------------- FIND1 M5 (1): 名前の書き方・ラテン文字のアクセント
def _sample_names(step: int) -> list[str]:
    """索引の op 名を等間隔に(詰めた形がほかの名前と重なる物は除く)。"""
    rows = opsearch.load_index()["rows"]
    names = sorted({r["n"] for r in rows})
    joined: dict[str, set] = {}
    for n in names:
        joined.setdefault(n.replace("_", ""), set()).add(n)
    return [n for n in names[::step] if len(joined[n.replace("_", "")]) == 1]


def _forms(name: str) -> dict[str, str]:
    return {"hyphen": name.replace("_", "-"),
            "camel": "".join(w[:1].upper() + w[1:] for w in name.split("_")),
            "joined": name.replace("_", ""),
            "upper": name.upper()}


@pytest.mark.parametrize("form", ["hyphen", "camel", "joined", "upper"])
def test_an_op_name_written_any_way_is_the_first_row(form):
    """ハイフン・CamelCase・詰めた形でも、名前の完全一致と同じく先頭(土台では CamelCase と詰めた形の 86% が外れた)。"""
    names = _sample_names(64)
    assert len(names) >= 50
    bad = []
    for name in names:
        q = _forms(name)[form]
        res = opsearch.search_ops(q, 1, _rescue=False)
        top = res["ops"][0] if res["ops"] else {}
        if top.get("name") != name and name not in (top.get("same_as") or ()):
            bad.append((q, top.get("name")))
    assert not bad, bad[:10]


def test_a_name_with_separators_keeps_its_current_exact_row():
    """今の鍵(空白 → ``_``)で当たっていた名前は、今と同じ行が先頭。"""
    for q in ("gauss_filter", "gauss filter", "GAUSS FILTER", "telecentric lens"):
        res = opsearch.search_ops(q, 1, _rescue=False)
        assert res["ops"][0]["name"] == q.lower().replace(" ", "_"), q


@pytest.mark.parametrize("query", ["ötsu", "ÖTSU", "Ötsu"])
def test_latin_accents_in_the_query_find_the_same_ops(query):
    """``ötsu``・``ÖTSU`` は ``otsu`` と同じ op(土台は 0 件。説明の段の ``desc_query`` と同じ畳み方)。"""
    plain = [o["name"] for o in opsearch.search_ops("otsu", 10)["ops"]]
    assert plain
    assert [o["name"] for o in opsearch.search_ops(query, 10)["ops"]] == plain


def test_accented_words_the_index_has_are_kept():
    """語彙に在るアクセントつきの語(ドイツ語の要約の語)はそのまま。語彙に無い時だけ畳む。"""
    vocab = {"glättu": 1.0, "otsu": 1.0}
    assert opsearch._vocab_tokens(["glättu", "ötsu", "edge"], "", vocab) == ["glättu", "otsu", "edge"]
    ix = opsearch.load_index()
    german = [t for t in ix["idf"] if not t.isascii() and opsearch._strip_latin_marks(t) != t]
    assert german, "the index has German words with umlauts"
    for tok in german[:50]:
        assert opsearch._vocab_tokens([tok], "", ix["idf"]) == [tok]


# ---------------------------------------------------------------- FIND1 M5: Studio の検索の理由
@pytest.mark.parametrize("query", ["ötsu", "ÖTSU", "GaussFilter", "gaussfilter", "Gauss-Filter", "MeanImage",
                                   "telecentric lens", "fill holes", "テレセントリックレンズの歪みを測る", "穴を埋める"])
def test_every_studio_search_row_says_why_it_matched(query):
    """Studio の検索の全部の行で、当たった理由(``studio_search._why``)が空でない。

    M5 (1) で、アクセントつき(``ötsu``)・CamelCase・詰めた形の問いが行を返すようになった。理由を作る
    側が今の切り分けのままだと、その行の理由が空になる(``GaussFilter`` → ``gauss_filter`` の理由が空)。
    """
    import studio_search
    res = studio_search.search_grouped(query, k=20)
    rows = [h for g in ("applicable", "needs_preprocessing", "other") for h in res[g]]
    assert rows, query
    empty = [h["name"] for h in rows if not h.get("why")]
    assert not empty, (query, empty)
