# -*- coding: utf-8 -*-
"""op の検索のカードの説明(1.4.4): 文の途中で切らない・実装の中の名前を出さない。"""
import re

import pytest

import studio_search

LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi")
_PRIVATE = re.compile(r"(?<![\w./])_(?:sh|rad|norm|rebinarise|threshold|largest_label|noise_sigma)\w*")


@pytest.mark.parametrize("lang", LANGS)
def test_every_card_is_whole_sentences_without_private_names(lang):
    rows = studio_search._index()["rows"]
    assert len(rows) > 3000
    for row in rows:
        text = studio_search._card_text(row["n"], lang)
        assert text or not (row.get("s") or {}), row["n"]
        assert not text.endswith(("…", "...")) or (row["s"].get(lang) or row["s"].get("en") or "").count("...") , (row["n"], text)
        assert not _PRIVATE.search(text), (row["n"], text)


def test_the_sentence_is_the_one_of_the_summary():
    full = "Counts the parts (8-connectivity, the branch of ``_sh_region_feat``, see e.g. ``x``). a and b are unused. " + "More. " * 60
    parts = studio_search._sentences(studio_search._without_private_remarks(full.replace("``", "")))
    assert parts[0] == "Counts the parts." and parts[1] == "a and b are unused."
    assert studio_search._sentences("A value, e.g. 3, of Fig. 2 (see x. Then y). Next one.") == [
        "A value, e.g. 3, of Fig. 2 (see x. Then y).", "Next one."]
    assert studio_search._sentences("領域を数える（8 連結。値は同じ）。a は未使用。") == ["領域を数える（8 連結。値は同じ）。", "a は未使用。"]
    # 入れ子でない括弧は、実装の名前が無ければそのまま
    assert studio_search._without_private_remarks("f(x) は (a) と（b）") == "f(x) は (a) と（b）"


def test_connect_and_holes_does_not_name_its_implementation():
    for lang in LANGS:
        assert "_sh_" not in studio_search._card_text("connect_and_holes", lang)
    import json
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "docs", "i18n", "op_summary.json"), encoding="utf-8") as f:
        row = json.load(f)["summaries"]["2d/connect_and_holes"]
    assert not [c for c, t in row.items() if "_sh_" in t]


def test_the_search_list_shows_the_whole_text(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    import studio
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    old = studio._UI_LANG["code"]
    studio._UI_LANG["code"] = "en"
    win, _model = studio.build_window(studio.PipelineModel(studio.demo_image(32)))
    try:
        win._apply_language("ja")
        win._search_ui["edit"].setText("穴を数える")
        win._search_ui["search_now"]("穴を数える")
        texts = [row["text"] for group in win._search_ui["rows"]().values() for row in group
                 if "  —  " in row["text"]]
        assert len(texts) >= 5, texts
        for text in texts:
            head = text.split("\n")[0]
            assert not head.endswith("…") and not head.endswith("..."), head
            assert "_sh_" not in head, head
    finally:
        win._apply_language(old)
        win.close_guard = lambda: True
        win.quiesce(); win.close(); app.processEvents()
