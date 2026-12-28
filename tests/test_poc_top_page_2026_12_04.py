"""トップページから PoC の事例へ直接たどれることを検査する。
Check that every top-page language reaches the PoC case collection directly.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT / "tools"))
import gen_docs_index_ops as G  # noqa: E402
from poc_collection import post_exhibits  # noqa: E402


LANGS = ("", "en", "zh", "tw", "ko", "de")


def _name(lang: str) -> str:
    return "README.md" if not lang else "README.%s.md" % lang


def _block(text: str, start: str, end: str) -> str:
    assert text.count(start) == text.count(end) == 1
    return text.split(start, 1)[1].split(end, 1)[0]


@pytest.mark.parametrize("lang", LANGS)
def test_each_top_page_has_a_live_direct_poc_cases_entry(lang):
    text = (DOCS / _name(lang)).read_text(encoding="utf-8")
    block = _block(text, G.CASE_START, G.CASE_END)
    assert G.CASE_START + block + G.CASE_END == G.build_poc_cases(lang)
    page = G.POC_PAGE[lang]
    assert '<a href="%s">' % html.escape(page, quote=True) in block
    target = DOCS / page.rstrip("/") / "index.md"
    assert target.is_file(), (lang, page)
    assert block.count("<td ") >= 1
    assert "view2026/more.html" not in block


def test_empty_ledger_keeps_only_the_collection_tile(monkeypatch):
    monkeypatch.setattr(G, "_post_poc_rows", lambda: [])
    block = G.build_poc_cases("")
    assert block.count("<td ") == 1
    assert "pocs/" in block
    assert "poc_" not in block


def test_post_cases_are_sorted_newest_first_with_an_id_tie_break():
    def row(pid: str, added: str) -> dict:
        return {"id": pid, "added": added, "category": "test",
                "title": {"ja": pid, "en": pid},
                "summary": {"ja": pid, "en": pid}}

    data = {"exhibits": [row("poc_old", "2026-12-01"),
                          row("poc_same_b", "2026-12-04"),
                          row("poc_same_a", "2026-12-04")]}
    assert [r["id"] for r in post_exhibits(data)] == ["poc_same_b", "poc_same_a", "poc_old"]


def test_top_case_tiles_are_capped_and_follow_ledger_order(monkeypatch):
    rows = [{"id": "poc_new_%d" % i, "added": "2026-12-%02d" % (4 - i),
             "title": {"ja": "ja-%d" % i, "en": "en-%d" % i}}
            for i in range(G.TOP_POC_LIMIT + 1)]
    monkeypatch.setattr(G, "_post_poc_rows", lambda: rows)
    block = G.build_poc_cases("")
    assert block.count("<td ") == G.TOP_POC_LIMIT + 1
    positions = [block.index("ja-%d" % i) for i in range(G.TOP_POC_LIMIT)]
    assert positions == sorted(positions)
    assert "ja-%d" % G.TOP_POC_LIMIT not in block
    assert re.search(r"href=\"pocs/#poc_new_0\"", block)
