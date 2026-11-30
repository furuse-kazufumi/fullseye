"""ViEW のページから、現地の発表のポスターを取れること(作者 2026-11-30)。

作者: 「ポスターを並べて一枚にしたものも、ViEW2026向けページから取れるといいかもね」

ポスター(A3 横 9 枚、3 列 × 3 段)を 1 ページに並べた PDF と、その絵を ``docs/view2026/poster/`` に置き、表紙の
「発表」の行と、論文の折り畳みにリンクを出す。ポスターは日本語だけなので、ほかの言語のページでは (ja) の印を付ける。
組む道具と元の 9 枚はリポジトリの外に在る(ここには出来上がりだけ)。
"""
from __future__ import annotations

import copy
import importlib.util
import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs" / "view2026"
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi", "fr")
PDF = "poster/fullseye_view2026_poster_ja.pdf"
PNG = "poster/fullseye_view2026_poster_ja.png"

_spec = importlib.util.spec_from_file_location("gen_view2026_pages_poster", ROOT / "tools" / "gen_view2026_pages.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


def test_the_poster_is_one_pdf_page_and_one_picture_of_nine_landscape_sheets():
    d = G.load()
    assert d["langs"] == list(LANGS)
    assert {k: v for k, v in d["poster"].items() if k != "_"} == {"pdf": PDF, "png": PNG, "sheets": 9}
    assert sorted(p.name for p in (BASE / "poster").iterdir()) == sorted([Path(PDF).name, Path(PNG).name]), "置いた物とリンクする物が同じ"
    pdf, png = (BASE / PDF).read_bytes(), (BASE / PNG).read_bytes()
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    assert 500_000 < len(pdf) < G.POSTER_MAX_BYTES and 500_000 < len(png) < G.POSTER_MAX_BYTES
    # 1 ページ(印刷用の 9 ページの物を、そのまま置いていない)
    assert len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf)) == 1
    # 絵: A3 横(297:210)を 3 列 × 3 段 = 横長。字が読める大きさ
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and png[12:16] == b"IHDR"
    w, h = struct.unpack(">II", png[16:24])
    assert w >= 3600 and 1.38 < w / h < 1.43, (w, h)
    # PDF の情報の欄は、題・著者・主題・キーワードだけ(手元の経路や連絡先を載せていない)
    info = re.findall(rb"<</Title\((.*?)>>", pdf, re.S)
    assert len(info) == 1 and len(info[0]) < 400, info
    assert info[0].startswith(b"Fullseye - ViEW2026 IS2-19 poster") and b"/Author(Kazufumi Furuse)" in info[0]
    for mark in (b"@", b"\\", b":/", b"Users", b"/Creator(", b"/Producer("):
        assert mark not in info[0].replace(rb"\(", b"").replace(rb"\)", b""), mark   # 題の中の括弧は \( \) と書かれる
    for mark in (b"puruy", b"view2026_poster_2026", b"imgevolve"):  # 作業フォルダの名前(圧縮されていない所に出ていない)
        assert mark not in pdf, mark


def test_the_cover_of_every_language_links_the_poster_next_to_the_session_line():
    d = G.load()
    n = 0
    for lang in LANGS:
        ui = {k: v.get(lang, "") for k, v in d["ui"].items()}
        rel = "" if lang == "ja" else "../"
        mark = "" if lang == "ja" else " " + G.JA_MARK
        links = "[%s](%s%s) · [%s](%s%s)%s" % (ui["poster_pdf"], rel, PDF, ui["poster_png"], rel, PNG, mark)
        assert G._poster_links(d, ui, lang) == links, lang
        page = G.page_path(lang)
        text = page.read_text(encoding="utf-8")
        lines = text.split("\n")
        assert lines.count(ui["session"] + " · " + links) == 1, "%s: 発表の日時の行の後ろに 1 回" % lang
        assert lines.count("- " + links) == 1, "%s: 論文の折り畳みの中に 1 回" % lang
        assert text.count(PDF) == 2 and text.count(PNG) == 2, lang
        # リンクの先が、そのページから見て実在する
        for target in (PDF, PNG):
            assert (page.parent / (rel + target)).resolve() == (BASE / target).resolve() and (BASE / target).is_file(), (lang, target)
        assert "9" in ui["poster_pdf"] and "PDF" in ui["poster_pdf"], lang
        n += 1
    assert n == 8
    assert len({d["ui"]["poster_pdf"][lang] for lang in LANGS}) == 8, "言語ごとに違う文(写し間違いが無い)"


def test_no_poster_in_the_ledger_means_no_link_and_a_broken_one_is_refused():
    d = G.load()
    assert G.validate_poster(d) == []
    ui = {k: v.get("ja", "") for k, v in d["ui"].items()}
    gone = copy.deepcopy(d)
    del gone["poster"]
    assert G.validate_poster(gone) == [] and G._poster_links(gone, ui, "ja") == ""
    assert "poster/" not in G.build(gone, "ja") and "poster/" not in G.build(gone, "en")
    cases = {
        "missing": ({"pdf": "poster/nope.pdf", "png": PNG}, "poster.pdf: ファイルが無い: poster/nope.pdf"),
        "outside": ({"pdf": "paper/101.pdf", "png": PNG}, "poster.pdf: poster/ の下の pdf でない: 'paper/101.pdf'"),
        "swapped": ({"pdf": PNG, "png": PNG}, "poster.pdf: poster/ の下の pdf でない: %r" % PNG),
        "no_png": ({"pdf": PDF}, "poster.png: poster/ の下の png でない: ''"),
    }
    assert len(cases) == 4
    for name, (poster, want) in cases.items():
        bad = copy.deepcopy(d)
        bad["poster"] = poster
        assert G.validate_poster(bad) == [want], name
        assert want in G.validate(bad), name
    no_ui = copy.deepcopy(d)
    del no_ui["ui"]["poster_png"]
    assert G.validate_poster(no_ui) == ["ui.poster_png が無い(ポスターのリンクの文言)"]


@pytest.mark.parametrize("kind, data, want", [
    ("pdf", b"\x89PNG\r\n\x1a\n" + b"x" * 60_000, "中身が pdf でない"),
    ("png", b"%PDF-1.7\n" + b"x" * 60_000, "中身が png でない"),
    ("pdf", b"%PDF-1.7\n" + b"x" * 100, "大きさ 109 バイトが範囲の外"),
    ("png", b"\x89PNG\r\n\x1a\n" + b"x" * 4_100_000, "が範囲の外"),
], ids=["png_named_pdf", "pdf_named_png", "too_small", "too_big"])
def test_the_poster_files_must_be_what_their_names_say(tmp_path, monkeypatch, kind, data, want):
    d = copy.deepcopy(G.load())
    (tmp_path / "poster").mkdir()
    for k in ("pdf", "png"):
        (tmp_path / "poster" / ("p." + k)).write_bytes(data if k == kind else (BASE / d["poster"][k]).read_bytes())
    d["poster"] = {"pdf": "poster/p.pdf", "png": "poster/p.png"}
    monkeypatch.setattr(G, "BASE", tmp_path)
    bad = G.validate_poster(d)
    assert len(bad) == 1 and bad[0].startswith("poster.%s: " % kind) and want in bad[0], bad
