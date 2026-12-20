# -*- coding: utf-8 -*-
"""FIND1 M2: the description stage folds Latin accents only, and every entry applies its own filters to it.

説明の段は、問いの大小とラテン文字のアクセントで結果が変わらない(``otsu``・``ötsu``・``ÖTSU``)。
仮名の濁点は触らない(``api._fold`` は濁点も落とすので名前の照合だけに使う)。入口の絞り込み
(CLI ``--sort``、``list_ops`` の ``sort``、MCP の ``source``・``dim``)は説明の段にも同じく効く。
"""
from __future__ import annotations

import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import imgevolve  # noqa: E402
import fullseye as fs  # noqa: E402
from fullseye import opdiscover as od  # noqa: E402
from fullseye import opsearch  # noqa: E402

_DESC_HEAD = re.compile(r"^--- \d+ more by description ")


def _cli(monkeypatch, capsys, *args) -> str:
    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", *args])
    assert imgevolve.main() == 0
    return capsys.readouterr().out


def _cli_desc(out: str) -> list[str]:
    lines = out.splitlines()
    at = next((i for i, ln in enumerate(lines) if _DESC_HEAD.match(ln)), None)
    if at is None:
        return []
    names = []
    for ln in lines[at + 1:]:
        if ln.startswith("--- "):
            break
        names.append(ln.split(" ", 1)[0])
    return names


def _cli_names(out: str) -> list[str]:
    names = []
    for ln in out.splitlines():
        if ln.startswith("--- "):
            break
        names.append(ln.split(" ", 1)[0])
    return names


def _list_desc(q, **kw) -> list[str]:
    return [r["name"] for r in fs.list_ops(search=q, **kw) if r["match"] == "description"]


def _mcp(q, **kw) -> dict:
    from fullseye.mcp import server as M
    from fullseye.mcp.catalog import Catalog
    cat = _mcp.__dict__.setdefault("cat", Catalog.load())
    return M.call_tool("fullseye_search_ops", dict(query=q, **kw), cat)["structuredContent"]


@pytest.mark.parametrize("spelling", ["ötsu", "ÖTSU", "OTSU"])
def test_accents_and_case_do_not_change_the_description_stage(monkeypatch, capsys, spelling):
    assert _list_desc(spelling) == _list_desc("otsu")
    assert _cli_desc(_cli(monkeypatch, capsys, "--search", spelling)) == _cli_desc(_cli(monkeypatch, capsys, "--search", "otsu"))
    a = [r["name"] for r in _mcp(spelling)["description_matches"]["ops"]]
    b = [r["name"] for r in _mcp("otsu")["description_matches"]["ops"]]
    assert a == b


@pytest.mark.parametrize("word", ["バーコード", "エッジ", "ノイズ"])
def test_voiced_kana_reach_search_ops_unchanged(monkeypatch, capsys, word):
    """入口を通しても、``search_ops`` を直に呼んだ時と同じ行(名前の段の行を除いて、同じ順)。"""
    direct = [r["name"] for r in opsearch.search_ops(word, 110, _rescue=False)["ops"]]
    out = _cli(monkeypatch, capsys, "--search", word)
    taken = set(_cli_names(out))
    cli = _cli_desc(out)
    assert cli and cli == [n for n in direct if n not in taken][:len(cli)]
    rows = fs.list_ops(search=word)
    taken = {r["name"] for r in rows if r["match"] == "name"}
    pool = {r["name"] for r in fs.list_ops(include_ledger=True)}
    lst = [r["name"] for r in rows if r["match"] == "description"]
    assert lst == [n for n in direct if n not in taken and n in pool][:len(lst)]


def test_sort_image_keeps_an_n_ary_op_in_the_description_stage(monkeypatch, capsys):
    """``--sort image`` は行の最初の入力の型で比べる(n 項の ``abs_diff_image`` の入力は image × image)。"""
    out = _cli(monkeypatch, capsys, "--search", "absolute difference of two images", "--sort", "image")
    assert "abs_diff_image" in _cli_desc(out), out[-800:]


def test_sort_filter_applies_to_every_description_row(monkeypatch, capsys):
    import api
    tiers = {r["name"]: r for r in imgevolve._all_ops() + api.ledger_rows()}
    from fullseye.opsearch import normalize_sort
    out = _cli(monkeypatch, capsys, "--search", "measure distance", "--sort", "table")
    desc = _cli_desc(out)
    assert desc and all(normalize_sort(tiers[n]["in_sort"]) == "table" for n in desc)


@pytest.mark.parametrize("args, must", [
    (("--search", "zzzzqqxxv", "--sort", "image"), "--sort image"),
    (("--search", "zzzzqqxxv", "--image-only"), "--image-only"),
    (("--search", "zzzzqqxxv"), None),
])
def test_the_zero_line_names_the_filters_in_force(monkeypatch, capsys, args, must):
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    last = _cli(monkeypatch, capsys, *args).splitlines()[-1]
    assert od.HOW_TO_FIND["zero"].en in last
    if must:
        assert must in last
    else:
        assert "with " not in last.split(od.HOW_TO_FIND["zero"].en)[0]


@pytest.mark.parametrize("kw, check", [
    ({"source": "registry"}, lambda r: "registry" in r["sources"]),
    ({"dim": "2d"}, lambda r: str(r["dim"]).lower() == "2d"),
])
def test_mcp_source_and_dim_apply_to_the_description_stage(kw, check):
    sc = _mcp("remove noise from an image", **kw)
    rows = sc["description_matches"]["ops"]
    assert rows and all(check(r) for r in rows)


def test_mcp_empty_query_has_no_description_error():
    sc = _mcp("")
    assert "description_error" not in sc and "hint" not in sc
