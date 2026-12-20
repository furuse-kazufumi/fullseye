# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""FIND1 M4(F9・F7): 探し方の説明は 1 つの元(``fullseye.opdiscover`` の部品の表)から、どの入口にも出る。

* ``HOW_TO_FIND`` の 4 項目(どこで・何語で・見つけた後・0 件の時)は、部品の表から組み立てた CLI・Python の面の文。
* 入口: 引数なしの ``fullseye help``(4 項目)・``ops --help`` の後ろ(1〜3 項目)・0 件の 1 行(4 項目目)・
  MCP の ``instructions``(profile ごと)・道具の説明の末尾(1 文)。
* MCP の面では、その profile で広告していない道具の名前を出さない(minimal は ``fullseye_search_ops``・
  ``fullseye_op_help`` を広告しない。知らない profile は道具の名前を 1 つも出さない)。
* 直す前: MCP の ``initialize`` に ``instructions`` が無く、``server/discover`` は固定の 1 文だった。説明だけを
  読んだ AI は「op は検索で探す」「0 件は無いという意味ではない」を知る手が無かった。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fullseye import opdiscover as OD  # noqa: E402
from fullseye.mcp import server as S  # noqa: E402

ITEMS = ("where", "words", "then", "zero")
TOOL_NAME = re.compile(r"fullseye_[a-z_]+")


def _n_text() -> str:
    return "{:,}".format(OD.op_count())


def _mcp_parts(item, tools):
    """その面に出るはずの部品と、出てはいけない部品(道具の名前を持つ・CLI と Python の面だけの部品)。"""
    shown, hidden = [], []
    for part in OD.HOW_TO_FIND_ITEMS[item].parts:
        ok = OD.part_shown(part, "mcp", tools)
        (shown if ok else hidden).append(part)
    return shown, hidden


# ------------------------------------------------------------------ 元の表
def test_how_to_find_has_four_items_built_from_the_parts_table():
    assert tuple(OD.HOW_TO_FIND) == ITEMS
    assert tuple(OD.HOW_TO_FIND_ITEMS) == ITEMS
    for item in ITEMS:
        text = OD.HOW_TO_FIND[item]
        assert isinstance(text, OD.Text) and text.en and text.ja
        # CLI・Python の面(local)は全部の部品から組む。部品の文は全部、項目の文に入る。
        assert OD.render_item(item, "local", lang="en") == text.en
        assert OD.render_item(item, "local", lang="ja") == text.ja
        for part in OD.HOW_TO_FIND_ITEMS[item].parts:
            assert part.text.en.split("{}")[0] in text.en, (item, part)
            assert part.text.ja.split("{}")[0] in text.ja, (item, part)


def test_unknown_surface_is_refused():
    with pytest.raises(ValueError):
        OD.how_to_find("mcp_everything")


# ------------------------------------------------------------------ CLI の面
def test_cli_help_has_all_four_items_and_the_epilog_the_first_three():
    for lang in ("en", "ja"):
        full = OD.how_to_find("cli_help", lang)
        epilog = OD.how_to_find("cli_epilog", lang)
        for item in ITEMS:
            assert OD.HOW_TO_FIND[item].in_lang(lang) in full
        for item in ("where", "words", "then"):
            assert OD.HOW_TO_FIND[item].in_lang(lang) in epilog
        assert OD.HOW_TO_FIND["zero"].in_lang(lang) not in epilog
    assert OD.how_to_find("zero", "en") == OD.HOW_TO_FIND["zero"].en


def _run_cli(*args, lang="en"):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", FULLSEYE_LANG=lang,
               QT_QPA_PLATFORM="offscreen", FULLSEYE_NO_SHORTCUTS="1")
    return subprocess.run([sys.executable, os.path.join(ROOT, "imgevolve.py"), *args], capture_output=True,
                          cwd=ROOT, env=env, timeout=300)


@pytest.mark.parametrize("lang", ["en", "ja"])
def test_ops_help_ends_with_how_to_find_and_hides_the_short_i(lang):
    p = _run_cli("ops", "--help", lang=lang)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")[-2000:]
    out = p.stdout.decode("utf-8")
    flat = " ".join(out.split())
    for item in ("where", "words", "then"):
        assert " ".join(OD.HOW_TO_FIND[item].in_lang(lang).split()) in flat, item
    assert " --i " not in out and " --i," not in out


def test_help_without_an_op_shows_all_four_items_and_exits_0():
    p = _run_cli("help", lang="en")
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")[-2000:]
    out = p.stdout.decode("utf-8")
    for item in ITEMS:
        assert OD.HOW_TO_FIND[item].en in out, item


def test_zero_hit_line_carries_the_zero_item():
    line = OD.zero_hint("no_such_word_xyz", "cli", lang="en")
    assert OD.HOW_TO_FIND["zero"].en in line
    line = OD.zero_hint("no_such_word_xyz", "mcp")
    assert OD.HOW_TO_FIND["zero"].en in line and OD.HOW_TO_FIND["zero"].ja in line


# ------------------------------------------------------------------ MCP の面
@pytest.mark.parametrize("profile", ["full", "minimal"])
def test_mcp_instructions_come_from_the_parts_and_name_only_advertised_tools(profile):
    tools = S._profile_tool_names(profile)
    text = OD.how_to_find("mcp_instructions", profile=profile)
    assert OD.how_to_find("mcp_instructions", tools=tools) == text
    # 数字は索引から数える(OP_INDEX.json の名前の数)
    assert _n_text() in text
    assert OD.MCP_INTRO.en.format(n=_n_text()) in text and OD.MCP_INTRO.ja.format(n=_n_text()) in text
    named = TOOL_NAME.findall(text)
    assert named, (profile, text[:200])
    for name in named:
        assert name in tools, (profile, name)
    for item in ITEMS:
        shown, hidden = _mcp_parts(item, tools)
        rendered_en = OD.render_item(item, "mcp", tools=tools, lang="en")
        rendered_ja = OD.render_item(item, "mcp", tools=tools, lang="ja")
        if shown:
            assert rendered_en in text and rendered_ja in text, item
        for part in shown:
            if not part.entries:
                assert part.text.en in rendered_en and part.text.ja in rendered_ja
        for part in hidden:
            if part.entries:
                continue
            assert part.text.en not in text, (profile, item, part)
    # 0 件の文は profile によらず必ず入る
    assert OD.HOW_TO_FIND_ITEMS["zero"].lead.en.strip() in text
    if profile == "minimal":
        assert "fullseye_search_ops" not in text and "fullseye_op_help" not in text
    else:
        assert "fullseye_search_ops" in text and "fullseye_op_help" in text and "fullseye_find_ops" in text


def test_mcp_instructions_for_an_unknown_profile_name_no_tool_and_do_not_raise():
    text = OD.how_to_find("mcp_instructions", profile="Full")
    assert text and _n_text() in text
    assert TOOL_NAME.findall(text) == []
    assert OD.HOW_TO_FIND_ITEMS["zero"].lead.en.strip() in text
    assert OD.HOW_TO_FIND_ITEMS["zero"].lead.ja.strip() in text
    assert S._instructions("Full") == text


def test_mcp_tool_sentence_is_one_sentence_without_tool_names():
    line = OD.how_to_find("mcp_tool")
    assert "\n" not in line and _n_text() in line and TOOL_NAME.findall(line) == []
    assert OD.HOW_TO_FIND_ITEMS["zero"].lead.en.strip().rstrip(":").lower() in line.lower()


@pytest.mark.parametrize("profile", ["full", "minimal"])
def test_tool_descriptions_end_with_the_tool_sentence(profile):
    rows = {r["name"]: r for r in S.handle_tools_list({"profile": profile})["tools"]}
    tail = OD.how_to_find("mcp_tool")
    names = ("fullseye_find_ops", "fullseye_search_ops") if profile == "full" else ("fullseye_find_ops",)
    for name in names:
        assert rows[name]["description"].endswith(tail), (profile, name)
    if profile == "full":
        limit = rows["fullseye_find_ops"]["inputSchema"]["properties"]["limit"]
        assert tail in limit["description"]
    # 道具の表(TOOLS)には数字を書かない(広告する時に足す)
    assert _n_text() not in S.TOOLS["fullseye_find_ops"]["description"]
    # minimal は全部の道具、full は探す道具 2 つ(他の道具の説明にある名前は M4 の範囲外)
    for row in rows.values():
        if profile == "full" and row["name"] not in names:
            continue
        for name in TOOL_NAME.findall(row["description"]):
            assert name in rows, (profile, row["name"], name)


def test_initialize_and_discover_carry_the_instructions(monkeypatch):
    monkeypatch.delenv("FULLSEYE_MCP_PROFILE", raising=False)
    init = S.handle_initialize({"protocolVersion": "2025-06-18"})
    assert init["instructions"] == S._instructions("full") == OD.how_to_find("mcp_instructions", profile="full")
    assert set(init) == {"protocolVersion", "capabilities", "serverInfo", "instructions"}
    disc = S.handle_server_discover({})
    assert disc["instructions"] == init["instructions"]
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "minimal")
    assert S.handle_initialize({})["instructions"] == OD.how_to_find("mcp_instructions", profile="minimal")
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "Full")
    assert TOOL_NAME.findall(S.handle_initialize({})["instructions"]) == []
