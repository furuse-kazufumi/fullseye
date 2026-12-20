# -*- coding: utf-8 -*-
"""FIND1 M2: the description stage, the function stage and the zero-hit line of the shared core.

説明の段・関数の段・0 件の 1 行の核(``fullseye.opdiscover``)を単体で確かめる。入口ごとの見え方は
``test_cli_ops_search``・``test_list_ops_search``・``test_mcp_search_ops_description``・
``test_discovery_folding_and_filters`` が見る。
"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opdiscover as od  # noqa: E402
from fullseye import opsearch  # noqa: E402


def _index_names() -> set[str]:
    import fullseye
    with open(os.path.join(os.path.dirname(fullseye.__file__), "data", "OP_INDEX.json"), encoding="utf-8") as fh:
        return {r["name"] for r in json.load(fh)["ops"]}


# ---------------------------------------------------------------- desc_query
@pytest.mark.parametrize("raw, want", [
    ("ÖTSU", "OTSU"), ("  ötsu ", "otsu"), ("otsu", "otsu"), ("Gauß", "Gauß"),
    ("バーコード", "バーコード"), ("エッジ", "エッジ"), ("ノイズを取る", "ノイズを取る"),
    ("テレセントリックレンズの歪みを測る", "テレセントリックレンズの歪みを測る"), ("   ", ""), (None, ""),
])
def test_desc_query_drops_only_latin_accents(raw, want):
    assert od.desc_query(raw) == want


def test_desc_query_keeps_decomposed_kana_voiced():
    import unicodedata
    assert od.desc_query(unicodedata.normalize("NFD", "バーコード")) == "バーコード"


# ---------------------------------------------------------------- Text / HOW_TO_FIND / zero_hint
def test_text_has_the_g1_shape():
    t = od.Text("a", "あ")
    assert (t.en, t.ja) == ("a", "あ") and t.in_lang("ja") == "あ" and t.in_lang("en") == "a" and t.in_lang(None) == "a"


def test_how_to_find_has_the_zero_item_in_both_languages():
    z = od.HOW_TO_FIND["zero"]
    assert "does not mean" in z.en and "limit" in z.en and "fullseye_find_ops" in z.en
    assert "無い" in z.ja and "limit" in z.ja and "fullseye_find_ops" in z.ja


@pytest.mark.parametrize("lang, part", [("en", "en"), ("ja", "ja"), (None, "both")])
def test_zero_hint_names_the_filters_and_says_zero_is_not_absent(lang, part):
    line = od.zero_hint("zzzz", "cli", filters=("--sort image",), lang=lang)
    z = od.HOW_TO_FIND["zero"]
    assert '"zzzz"' in line and "--sort image" in line
    if part in ("en", "both"):
        assert z.en in line
    if part in ("ja", "both"):
        assert z.ja in line
    assert "no such op" not in line.lower()


def test_zero_hint_when_only_names_were_searched_says_so():
    line = od.zero_hint("zzzz", "cli", name_only=True, lang="en")
    assert "no op name matched" in line and "description" in line and "not searched" in line


def test_zero_hint_when_the_description_search_failed_does_not_claim_zero_descriptions():
    line = od.zero_hint("zzzz", "cli", description_error="OSError: gone", lang="en")
    assert "did not run" in line and "OSError: gone" in line
    assert "or description matched" not in line


# ---------------------------------------------------------------- functions (outside the op index)
def test_facade_functions_are_the_callables_outside_the_index():
    from fullseye.mcp.catalog import Catalog
    rows = od.facade_functions()
    names = [r["name"] for r in rows]
    assert len(names) == len(set(names)) >= 600
    assert not set(names) & _index_names()
    assert len(names) == Catalog.load().coverage()["facade_not_in_index"]
    assert len(rows) >= 600
    for r in rows:
        assert r["kind"] == "function" and r["executable"] is False and r["call"] == "fullseye.%s(...)" % r["name"]
        assert "not an op" in r["note"]


def test_function_stage_finds_a_function_by_its_name_spellings():
    for q in ("connection_opts", "connection opts", "connection-opts", "ConnectionOpts"):
        res = od.function_stage(q)
        assert res["functions"] and res["functions"][0]["name"] == "connection_opts", (q, res)
        assert res["functions"][0]["match"] == "exact"


def test_function_stage_is_bounded_and_says_when_it_cut():
    res = od.function_stage("image", limit=2)
    assert res["returned"] == len(res["functions"]) <= 2
    assert res["truncated"] == (res["total"] > res["returned"])


def test_function_stage_blank_query_is_empty():
    assert od.function_stage("  ") == {"total": 0, "returned": 0, "truncated": False, "functions": []}


# ---------------------------------------------------------------- description_stage
def test_description_stage_does_not_run_for_a_blank_query(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("search_ops must not run")
    monkeypatch.setattr(opsearch, "search_ops", boom)
    res = od.description_stage("   ")
    assert res["ops"] == [] and res["error"] is None and res["ran"] is False


def test_description_stage_folds_latin_accents():
    a = [r["name"] for r in od.description_stage("otsu")["ops"]]
    b = [r["name"] for r in od.description_stage("ÖTSU")["ops"]]
    assert a and a == b


def test_description_stage_excludes_and_keeps():
    full = [r["name"] for r in od.description_stage("telecentric lens", limit=21)["ops"]]
    assert "telecentric_lens" in full
    cut = od.description_stage("telecentric lens", exclude={"telecentric_lens"}, limit=20,
                               keep=lambda r: r["category"] != "nothing")
    assert "telecentric_lens" not in [r["name"] for r in cut["ops"]]
    assert [r["name"] for r in cut["ops"]] == [n for n in full if n != "telecentric_lens"][:20]


def test_description_stage_limit_and_truncated():
    res = od.description_stage("edge", limit=3)
    assert res["returned"] == len(res["ops"]) == 3 and res["truncated"] is True
    with pytest.raises(ValueError):
        od.description_stage("edge", limit=0)


def test_description_stage_reports_an_error_instead_of_zero(monkeypatch):
    def broken(*a, **k):
        raise OSError("index unreadable")
    monkeypatch.setattr(opsearch, "search_ops", broken)
    res = od.description_stage("edge")
    assert res["ops"] == [] and res["ran"] is False and "OSError" in res["error"] and "index unreadable" in res["error"]
    with pytest.raises(OSError):
        od.description_stage("edge", raise_errors=True)


# ---------------------------------------------------------------- discover
def test_discover_puts_the_three_stages_together():
    import imgevolve
    import api
    rows = imgevolve._all_ops() + api.ledger_rows()
    res = od.discover("telecentric lens", rows, legacy=od.legacy_substring("telecentric lens"))
    names = [h.row["name"] for h in res["name_matches"]]
    assert "telecentric_lens" in names
    desc = [d["row"]["name"] for d in res["description_matches"]["ops"]]
    assert desc and not set(desc) & set(names)
    assert len(res["description_matches"]["ops"]) > 0
    assert all(d["summary"] is not None and isinstance(d["score"], float) for d in res["description_matches"]["ops"])
    assert res["n_ops"] == od.op_count() == len(_index_names())
    assert res["hint"] is None
    only = od.discover("telecentric lens", rows, legacy=od.legacy_substring("telecentric lens"), name_only=True)
    assert only["description_matches"] is None and only["functions"] is None
    assert [h.row["name"] for h in only["name_matches"]] == names


def test_discover_zero_gives_the_hint():
    res = od.discover("zzzzqqxxv", [], legacy=od.legacy_substring("zzzzqqxxv"), lang="en")
    assert res["hint"] and od.HOW_TO_FIND["zero"].en in res["hint"]
