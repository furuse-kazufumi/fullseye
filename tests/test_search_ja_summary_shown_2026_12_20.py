# -*- coding: utf-8 -*-
"""FIND1 M2: 日本語で引いた時に見える要約は日本語にする(依頼文の追記 08:30、BEFORE.md 5 節)。

索引の表示の欄 ``s.ja`` が英語のままの op が 957 本ある。その全部に、日本語の要約 ``ja_summary``
が既にある。``search_ops`` は ``lang="ja"`` の時、表示の欄に日本語が無ければ ``ja_summary`` を見せる。
``s.ja`` が日本語の op と、日本語以外で引いた時の要約は今のまま。

``search_ops`` の行の ``summary`` は MCP ``fullseye_find_ops`` の行と本文、``fullseye-rag search``、
CLI ``ops --search`` の説明の段にもそのまま写るので、それらも試験で見る。
"""
from __future__ import annotations

import contextlib
import io
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opsearch as S  # noqa: E402

JA = re.compile(r"[぀-ヿ一-鿿]")


def _shown(text: str) -> str:
    """``search_ops`` が要約を見せる時の切り方(改行を空白に、160 字を超えたら 157 字 + ...)。"""
    text = text.replace("\n", " ")
    return text[:157] + "..." if len(text) > 160 else text


@pytest.fixture(scope="module")
def first_rows():
    first = {}
    for r in S._load_data(S.PKG_SEARCH)["ops"]:
        first.setdefault(r["n"], r)
    return first


@pytest.fixture(scope="module")
def english_ja_names(first_rows):
    names = sorted(n for n, r in first_rows.items()
                   if not JA.search(((r.get("s") or {}).get("ja") or ""))
                   and JA.search(r.get("ja_summary") or ""))
    # BEFORE.md 5 節: 名前ごとに 957 本。op を足す便で動くので下限だけを置く。
    assert len(names) >= 900, len(names)
    return names


def _row(name: str, lang: str | None):
    res = S.search_ops(name.replace("_", " "), 20, lang=lang)
    for r in res["ops"]:
        if r["name"] == name:
            return r
    raise AssertionError("%s was not returned for its own name" % name)


def test_english_display_field_shows_ja_summary_when_asked_in_japanese(first_rows, english_ja_names):
    sample = english_ja_names[::8]
    assert len(sample) >= 100
    wrong = []
    for name in sample:
        r = _row(name, "ja")
        if r["summary"] != _shown(first_rows[name]["ja_summary"]) or not JA.search(r["summary"]):
            wrong.append((name, r["summary"][:60]))
    assert not wrong, wrong[:10]


def test_japanese_display_field_is_unchanged(first_rows):
    names = sorted(n for n, r in first_rows.items() if JA.search(((r.get("s") or {}).get("ja") or "")))
    assert len(names) >= 2800
    wrong = []
    for name in names[::64]:
        r = _row(name, "ja")
        if r["summary"] != _shown(first_rows[name]["s"]["ja"]):
            wrong.append(name)
    assert not wrong, wrong[:10]


def test_other_languages_are_unchanged(first_rows, english_ja_names):
    wrong = []
    for name in english_ja_names[::32]:
        s = first_rows[name].get("s") or {}
        r = _row(name, "en")
        if r["summary"] != _shown(s.get("en") or s.get("ja") or ""):
            wrong.append(name)
    assert not wrong, wrong[:10]


def test_japanese_query_without_lang_also_shows_japanese(english_ja_names, first_rows):
    """``lang`` を渡さず日本語の文で引いた時も(``_pick_lang`` が ja を選ぶ)、見える要約は日本語。"""
    name = english_ja_names[0]
    res = S.search_ops(name.replace("_", " ") + " を使う", 20)
    rows = [r for r in res["ops"] if r["name"] == name]
    assert rows and rows[0]["summary"] == _shown(first_rows[name]["ja_summary"])


def test_mcp_find_ops_rows_and_text_show_japanese(english_ja_names, first_rows):
    from fullseye.mcp import server as M
    from fullseye.mcp.catalog import Catalog

    cat = Catalog.load()
    checked = 0
    for name in english_ja_names[::96]:
        r = M.call_tool("fullseye_find_ops", {"query": name.replace("_", " "), "lang": "ja", "limit": 20}, cat)
        assert not r.get("isError"), r
        rows = [o for o in r["structuredContent"]["ops"] if o["name"] == name]
        if not rows:
            continue
        checked += 1
        assert JA.search(rows[0]["summary"]), (name, rows[0]["summary"][:80])
        text = "\n".join(c.get("text", "") for c in r.get("content", ()) if isinstance(c, dict))
        assert rows[0]["summary"][:40] in text
    assert checked >= 5


def test_cli_description_stage_shows_japanese_summary(monkeypatch):
    """CLI ``ops --search`` の説明の段の ``# 要約`` も、日本語の問いでは日本語。"""
    import imgevolve

    monkeypatch.setattr(sys, "argv", ["fullseye", "ops", "--search", "テレセントリックレンズ"])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert imgevolve.main() == 0
    notes = [line.split("  # ", 1)[1] for line in buf.getvalue().splitlines() if "  # " in line]
    assert notes, buf.getvalue()[-2000:]
    assert all(JA.search(n) for n in notes), notes
