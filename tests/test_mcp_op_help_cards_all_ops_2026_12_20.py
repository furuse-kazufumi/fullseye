# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M3(F8): MCP の ``fullseye_op_help``・``fullseye_op_cards`` の不具合 3 件。

1. ``op_help`` が、版を選べない名前(同名で型違い)で ``KeyError: 'nearest'`` を出していた。wheel には
   ``docs/ops`` のノートが無いので、wheel では 888 本で落ちていた(ソースの木では 6 本)。今は型の指定が
   無ければ全部の版を返し、``in_sort``・``out_sort`` で 1 つを選べる。指定した型の版が無い時は
   ``isError`` と在る版の一覧。知らない型は他の道具と同じ -32602。知らない名前は ``isError``。
2. ``op_cards`` が NaN・無限大の既定値を持つ 7 本で、厳密な JSON にできなかった。MCP の返りでだけ ``null``
   にし、場所を ``non_finite``(``fullseye_inspect`` と同じ、場所の文字列の list)、元の値を
   ``non_finite_values`` に書く。Python の ``opsearch.op_cards`` と同梱の JSON は変えない。
3. ``op_cards`` の ``executable`` が ``find_ops`` と 319 本で食い違っていた(× でつないだ入力の 318 本と
   ``identity``)。両方を ``opsearch.mcp_runnable_keys()`` の同じ鍵で判定する。319 本は直す前に MCP の
   ``fullseye_pipeline`` で全部走ることを確かめた(記録 ``reports_1218/FIND1/m3/flip_run.json``)。

wheel と同じ「ノートが無い」状態は、試験の中で版のノートの場所を空にして作る(``Catalog.help`` は変えない)。
"""
from __future__ import annotations

import collections
import copy
import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye.mcp import server as M  # noqa: E402
from fullseye.mcp.catalog import Catalog  # noqa: E402

#: 非有限の既定値を持つカード。直す前の 7 枚と、n 項のカードに edge の引数が載って増えた ``foe_from_flow``
#: (``points × flow_scattered``、既定値 ``inf`` の引数を持つ)。
NON_FINITE_CARDS = frozenset({"csi_height_map", "lens_image_surface", "light_section_uncertainty_budget",
                              "mirror_blind_zone", "mirror_road_coverage", "overtake_permitted", "warp_by_plane",
                              "foe_from_flow"})


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


@pytest.fixture(scope="module")
def wheel_like(cat):
    """ノートの無い(wheel と同じ)カタログ。版のノートの場所を空にする。"""
    c = copy.copy(cat)
    c.entries = {}
    for name, e in cat.entries.items():
        e2 = copy.copy(e)
        e2.note_paths = []
        e2.variants = [copy.copy(v) for v in (e.variants or [])]
        for v in e2.variants:
            v.note_paths = []
        c.entries[name] = e2
    return c


def _overloaded(cat) -> list[str]:
    return sorted(n for n, e in cat.entries.items() if e.variants and len(e.variants) > 1)


def _help(cat, **args):
    return M.call_tool("fullseye_op_help", args, cat)


# ---------------------------------------------------------------------------- op_help
def test_op_help_every_name_no_exception(cat):
    names = sorted(cat.entries)
    assert len(names) >= 3853
    errors = []
    for name in names:
        try:
            _help(cat, name=name)
        except Exception as exc:                         # noqa: BLE001 - 数える
            errors.append((name, type(exc).__name__, str(exc)[:80]))
    assert not errors, "%d: %s" % (len(errors), errors[:5])


def test_op_help_without_notes_every_overloaded_name_returns_all_variants(wheel_like):
    names = _overloaded(wheel_like)
    assert len(names) >= 6
    for name in names:
        r = _help(wheel_like, name=name)
        assert not r.get("isError"), (name, r["content"][0]["text"][:200])
        sc = r["structuredContent"]
        n = len(wheel_like.entries[name].variants)
        assert sc["found"] is True and len(sc["variants"]) == n, (name, sc.get("variants"))
        assert {(v["in_sort"], v["out_sort"]) for v in sc["variants"]} == \
            {(v.in_sort, v.out_sort) for v in wheel_like.entries[name].variants}
        text = r["content"][0]["text"]
        assert text.count("# %s " % name) == n, text[:300]


def test_op_help_picks_one_variant_by_type(wheel_like):
    name = _overloaded(wheel_like)[0]
    v = wheel_like.entries[name].variants[0]
    r = _help(wheel_like, name=name, in_sort=v.in_sort, out_sort=v.out_sort)
    assert not r.get("isError")
    sc = r["structuredContent"]
    assert sc["found"] is True and sc["in_sort"] == v.in_sort and "variants" not in sc


def test_op_help_type_with_no_variant_is_an_error_with_the_variants(cat):
    r = _help(cat, name="gauss_filter", in_sort="points")
    assert r["isError"] is True
    sc = r["structuredContent"]
    assert sc["found"] is False and sc["variants"]
    assert "gauss_filter" in r["content"][0]["text"]


def test_op_help_unknown_type_is_refused_like_other_tools(cat):
    with pytest.raises(M.ArgError):
        _help(cat, name="gauss_filter", in_sort="not_a_sort_xyz")


def test_op_help_unknown_name_is_an_error(cat):
    r = _help(cat, name="no_such_op_xyz")
    assert r["isError"] is True
    sc = r["structuredContent"]
    assert sc["found"] is False and "nearest" in sc


def test_op_help_schema_has_the_type_arguments():
    props = M.TOOLS["fullseye_op_help"]["inputSchema"]["properties"]
    assert set(props) >= {"name", "in_sort", "out_sort"}
    assert props["name"] == {"type": "string", "maxLength": 120}            # 足すだけ(今の鍵は変えない)
    assert M.TOOLS["fullseye_op_help"]["inputSchema"]["required"] == ["name"]


def test_help_text_survives_a_reply_without_nearest():
    text = M._help_text({"found": False, "name": "x", "reason": "r",
                         "variants": [{"in_sort": "image", "out_sort": "image"}]})
    assert "x" in text and "image" in text


# ---------------------------------------------------------------------------- op_cards
def _all_card_names():
    from fullseye import opsearch as S
    return sorted({row["name"] for row in S._load_data(S.PKG_CARDS)["ops"]})


def test_op_cards_every_name_is_strict_json(cat):
    names = _all_card_names()
    assert len(names) >= 3853
    flagged = {}
    for name in names:
        r = M.call_tool("fullseye_op_cards", {"names": [name], "budget_tokens": 20000}, cat)
        sc = r.get("structuredContent")
        assert sc is not None, name
        json.dumps(sc, allow_nan=False)
        text = r["content"][0]["text"]
        if text.lstrip().startswith("{"):                    # 本文が JSON の時(既定の compact では要約の文)
            json.loads(text)
        assert "NaN" not in text and "Infinity" not in text, (name, text[:200])
        if sc.get("non_finite"):
            flagged[name] = sc
    assert set(flagged) == NON_FINITE_CARDS, sorted(set(flagged) ^ NON_FINITE_CARDS)
    for name, sc in flagged.items():
        assert set(sc["non_finite"]) == set(sc["non_finite_values"])
        assert all(v in ("NaN", "Infinity", "-Infinity") for v in sc["non_finite_values"].values())
        for path in sc["non_finite"]:
            assert path.startswith("cards[")


def test_op_cards_python_api_keeps_the_float_values():
    from fullseye import opsearch as S
    r = S.op_cards(["light_section_uncertainty_budget"], budget_tokens=10 ** 7)
    vals = [p.get("default") for c in r["cards"] for p in c.get("parameters", [])]
    assert any(isinstance(v, float) and not math.isfinite(v) for v in vals)


def test_op_cards_executable_matches_find_ops_for_every_card():
    from fullseye import opsearch as S
    runnable = S.mcp_runnable_keys()
    cards = S._load_data(S.PKG_CARDS)["ops"]
    assert len(cards) >= 3859
    by_name = collections.defaultdict(list)
    for c in cards:
        by_name[c["name"]].append(c)
    assert len(by_name) >= 3800
    mismatch = []
    for name in sorted(by_name):
        got = S.op_cards([name], budget_tokens=10 ** 7)["cards"]
        assert len(got) == len(by_name[name])
        for card in got:
            want = S.mcp_row_runnable({"name": name, "in_sort": card.get("in_sort"),
                                       "out_sort": card.get("out_sort")}, runnable)
            if card["executable"] != want:
                mismatch.append((name, card.get("in_sort"), card["executable"], want))
    assert not mismatch, "%d: %s" % (len(mismatch), mismatch[:5])


def test_find_ops_uses_the_same_runnable_keys(cat, monkeypatch):
    """find_ops のハンドラは ``mcp_runnable_keys`` を呼ぶ(式を 2 か所に持たない)。"""
    from fullseye import opsearch as S
    calls = []
    real = S.mcp_runnable_keys

    def spy():
        calls.append(1)
        return real()
    monkeypatch.setattr(S, "mcp_runnable_keys", spy)
    M.call_tool("fullseye_find_ops", {"query": "add image"}, cat)
    assert calls


def test_nary_card_gets_its_inputs_and_python_call():
    from fullseye import opsearch as S
    card = S.op_cards(["absolute_phase"], budget_tokens=10 ** 7)["cards"][0]
    assert card["executable"] is True
    assert card["inputs"] == ["image", "image"]
    assert card["python_call"].startswith("fringe.absolute_phase(")
    assert "mcp_unavailable" not in card


def test_next_call_of_nary_python_surface_is_still_the_list_form():
    """``_graph_edge_for_variant`` は変えない(n 項の Python の骨格が正しいまま)。"""
    from fullseye import opsearch as S
    row = {"name": "add_image", "in_sort": "image × image", "out_sort": "image"}
    assert S._next_call_skeleton(row, surface="python") == "fullseye.apply([img, img], 'add_image', 0.5, 0.5)"
