# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""トップページ(docs/README*.md、6 言語): 絵つきの入口・見どころ・PoC の折り畳みリスト・右下の「?」。

作者(2026-11-30、スマートフォンで見て):
「トップページの PoC シリーズの表がサイズ的に見づらい。折り畳みできるリスト化をした方がいい。PoC ごとに小さい「?」マークがあるといい」
「トップページより ViEW2026 向けページの方がかなり完成度高い。トップページも画像いっぱい欲しくなる。親切さが大事」。

ここで見ること:

* 本文(README*.md)は素の HTML だけ。このページは GitHub 上でもそのまま表示され、GitHub は button / style / script を
  落とす(中の文字だけが残る)。様式・相談の欄・小さな「?」は、公開サイトの共通レイアウトが差し込む。
* 差し込む物(docs/_includes/ask/*.html)は生成器の出力と同じで、Liquid に解釈される印を含まない。
* 入口と見どころが指す先(ViEW のページの錨、絵)が実在する。PoC のリストは 1 本残らず載り、絵と「?」は
  説明のテキストが在る PoC にだけ付く。
* 「?」は小さな絵つきのリンク(行き先 = 公開サイトの ...?ask=<id>)。作者(2026-11-30):
  「githubやPyPIでも「?」が使える所では使える様にしてた方が良い」—— スクリプトの動かない場所でも使える形にする。
  開いた先の欄が ?ask= を読むこと・公開サイトの中ではその場で開くことは、tests/test_view2026_poc_ask_2026_11_29.py が
  欄のスクリプトを動かして確かめる。
"""
from __future__ import annotations

import html
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
VIEW = DOCS / "view2026"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
_spec = importlib.util.spec_from_file_location("gen_view2026_pages_top", ROOT / "tools" / "gen_view2026_pages.py")
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)
import gen_docs_index_ops as G  # noqa: E402

LANGS = ("", "en", "zh", "tw", "ko", "de")          # README の言語コード("" = ja)
_KANA = re.compile(r"[぀-ヿ]")


def _name(lang: str) -> str:
    return "README.md" if not lang else "README.%s.md" % lang


def _readme(lang: str) -> str:
    return (DOCS / _name(lang)).read_text(encoding="utf-8")


def _block(text: str, a: str, b: str) -> str:
    assert text.count(a) == 1 and text.count(b) == 1, (a, text.count(a), text.count(b))
    return text.split(a, 1)[1].split(b, 1)[0]


def _pocs() -> list[dict]:
    import examples2d as EX
    return [r for r in EX.EXAMPLES if r["id"].startswith("poc_")]


def test_the_two_generators_agree_on_languages_names_and_anchors():
    """トップページの本文(gen_docs_index_ops)と、差し込む欄(gen_view2026_pages)は別の道具。写した値が食い違わないこと。"""
    assert tuple(G.VIEW_LANG[lang] for lang in LANGS) == V.ASK_TOP_LANGS
    assert set(G.VIEW_LANG) == set(LANGS) == set(G.POC_L10N)
    on_disk = sorted(p.name for p in DOCS.glob("README*.md"))
    assert on_disk == sorted(_name(lang) for lang in LANGS), "トップページの言語が増減した(差し込む欄とレイアウトも合わせること)"
    for lang in V.ASK_TOP_LANGS:
        assert G.VIDEO_H[lang] == V.VIDEO_TEXT[lang][0], lang
    assert set(G.VIDEO_H) == set(V.ASK_TOP_LANGS)
    for pid in ("poc_a_b", "go2_trail_footholds"):
        assert G._view_anchor(pid) == V._anchor(pid)
    assert G.VIEW_SITE == V.ASK_SITE + "view2026/" and G.TOP_SITE == V.ASK_SITE
    for lang in V.ASK_TOP_LANGS:
        assert G.ASK_BTN[lang] == V.ASK_POC_TEXT[lang]["btn"], lang
        assert G.ASK_H[lang] == V.ASK_TEXT[lang]["h"], lang
    assert set(G.ASK_BTN) == set(G.ASK_H) == set(V.ASK_TOP_LANGS)
    assert DOCS / G.ASK_ICON == V.ASK_LINK_ICON


def test_the_includes_are_current_and_carry_no_liquid_marks():
    everything = V.ask_includes()
    # ops/ の下のページが読み込む様式とスクリプト(assets/ask/)は tests/test_ops_pages_ask_2026_11_30.py が見る
    assets = [path for path in everything if path.parent == V.ASK_ASSET_DIR]
    assert len(assets) == 1 + len(V.ASK_OPS_LANGS)
    for path in assets:
        del everything[path]
    assert len(everything) == 2 + len(V.ASK_TOP_LANGS), "様式 1 枚 + 言語ごとの欄 + 「?」のリンクの絵"
    for path, text in everything.items():
        assert path.read_text(encoding="utf-8") == text, "%s が古い —— py -3.11 tools/gen_view2026_pages.py" % path.name
    # 「?」のリンクの絵(説明文の横のボタンと同じ色)。スクリプトも外の物の参照も持たない
    icon = everything.pop(V.ASK_LINK_ICON)
    assert icon.startswith('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"') and icon.count("<svg") == 1
    assert "<script" not in icon and "href" not in icon and "url(" not in icon
    for key in ("navy", "teal", "pale"):
        assert V.ASK_ICON_COLORS[key] in icon, key
    includes = everything
    assert set(V.ASK_INCLUDE_DIR.iterdir()) == set(includes), "差し込むファイルに過不足がある —— py -3.11 tools/gen_view2026_pages.py"
    assert len(includes) == 1 + len(V.ASK_TOP_LANGS)
    for path, text in includes.items():
        assert text.startswith("{% raw %}\n") and text.endswith("\n{% endraw %}\n"), path.name
        inner = text[len("{% raw %}\n"):-len("\n{% endraw %}\n")]
        assert "{%" not in inner and "{{" not in inner, "%s: Liquid の印が入っている" % path.name
    head = includes[V.ASK_INCLUDE_DIR / "head.html"]
    assert V.ASK_STYLE in head and V.ASK_TOP_STYLE in head and "<script" not in head
    for mark in ("table.vent", "table.vhl", ".vpoc li>a:first-child img", "a.vqa", ".vq{", ".vask{"):
        assert mark in head, mark
    for lang in V.ASK_TOP_LANGS:
        text = includes[V.ASK_INCLUDE_DIR / ("%s.html" % lang)]
        assert text.count('<details class="vask" id="vask"') == 1 and "<style" not in text, lang
        assert 'var NOTES = "/view2026/ask/"' in text, "%s: 説明のテキストの置き場がサイトの根からでない" % lang
        assert 'NOTE_LANG = "%s"' % V.ask_note_lang(lang) in text, lang
        assert text.count("<script>") == text.count("</script>") == 1, lang
        # 本文に書いた「?」のリンクをその場で開く処理と、開いたときの ?ask= を読む処理が入っている
        assert "function askOf(href)" in text and "askOf(typeof location" in text, lang
        if lang != "ja":
            assert not _KANA.search(text), "%s: 差し込む欄にかなが残っている" % lang


def _view_box(lang: str) -> list[str]:
    """同じ言語の ViEW の表紙が本文に持つ欄(``<details class="vask"`` から ``</script>`` まで)を、行に分けたもの。"""
    cover = (VIEW / ("" if lang == "ja" else lang) / "index.md").read_text(encoding="utf-8")
    a = cover.index('<details class="vask" id="vask"')
    return cover[a:cover.index("</script>", a) + len("</script>")].split("\n")


@pytest.mark.parametrize("lang", V.ASK_TOP_LANGS)
def test_each_include_is_the_box_of_its_own_language(lang):
    """差し込む欄は、その言語の文で書いてある(2026-11-30 の独立レビュー: de の欄を en の文で作る・zh と tw の欄を
    入れ替える、が緑のまま通った。それまでの試験は NOTE_LANG と「かなが無い」しか見ていなかった —— zh / tw / ko / de は
    どれも NOTE_LANG が en で、かなも無い)。"""
    text = (V.ASK_INCLUDE_DIR / ("%s.html" % lang)).read_text(encoding="utf-8")
    t, p = V.ASK_TEXT[lang], V.ASK_POC_TEXT[lang]
    h = html.escape(t["h"], quote=True)
    assert text.count('<summary title="%s" aria-label="%s">' % (h, h)) == 1, lang
    assert text.count("<p><b>%s</b></p>" % html.escape(t["h"])) == 1, lang
    assert text.count('<p id="vask-lead">%s</p>' % html.escape(t["lead"])) == 1, lang
    for key in ("ai", "go", "copy", "note"):
        assert ">%s<" % html.escape(t[key]) in text, (lang, key)
    for key in ("ph", "label", "empty", "copied", "failed"):
        assert '="%s"' % V._attr(t[key]) in text, (lang, key)
    assert '<br><span id="vask-poc-lead">%s</span></p>' % html.escape(p["lead"]) in text, lang
    for key in ("clear", "q", "ph", "none", "cut", "wait", "nonote", "unknown"):
        assert '="%s"' % V._attr(p[key]) in text, (lang, key)
    assert 'data-prompt="%s"' % V._attr(V.ask_prompt(lang)) in text, lang
    assert 'data-poc-prompt="%s"' % V._attr(V.ask_poc_prompt(lang)) in text, lang
    # ほかの言語の見出しを持たない(ViEW の 8 言語のどれも)
    others = [x for x in V.ASK_TEXT if x != lang]
    assert len(others) == 7, others
    for other in others:
        o = html.escape(V.ASK_TEXT[other]["h"], quote=True)
        assert '<summary title="%s"' % o not in text and "<p><b>%s</b></p>" % o not in text, "%s の欄に %s の見出しが在る" % (lang, other)
    # 同じ言語の ViEW の表紙の欄と、説明の置き場の行(var NOTES = ...)を除いて同じ(文言もスクリプトも 1 行ずつ突き合わせる)
    assert text.startswith("{% raw %}\n") and text.endswith("\n{% endraw %}\n"), lang
    inner = text[len("{% raw %}\n"):-len("\n{% endraw %}\n")].split("\n")
    cover = _view_box(lang)
    assert len(inner) == len(cover) >= 200, (lang, len(inner), len(cover))
    differ = [(a, b) for a, b in zip(inner, cover) if a != b]
    assert len(differ) == 1, "%s: ViEW の表紙の欄と %d 行違う: %s" % (lang, len(differ), [a[:80] for a, _b in differ[:3]])
    mine, theirs = differ[0]
    there = "ask/" if lang == "ja" else "../ask/"
    assert mine.startswith('  var NOTES = "/view2026/ask/", '), mine[:90]
    assert theirs == mine.replace('"/view2026/ask/"', '"%s"' % there, 1), (mine[:90], theirs[:90])


def _css_rules(style: str) -> list[tuple[str, str]]:
    """``<style>`` の中身を (セレクタ, 宣言) の並びにする。``@media`` の中の規則は、セレクタの前に条件を付ける。"""
    assert style.startswith("<style>\n") and style.endswith("\n</style>"), style[:20]
    out = []
    for line in style[len("<style>\n"):-len("\n</style>")].split("\n"):
        m = re.fullmatch(r"(@media [^{]+)\{(.*)\}", line)
        media, inner = (m.group(1) + " ", m.group(2)) if m else ("", line)
        found = re.findall(r"([^{}]+)\{([^{}]*)\}", inner)
        assert found and "".join("%s{%s}" % f for f in found) == inner, "読めない規則: %s" % line
        out += [(media + sel, decl) for sel, decl in found]
    return out


def test_the_top_page_style_keeps_the_rules_the_page_depends_on():
    """要の規則は全文で照合する(tests/test_view2026_poc_ask_2026_11_29.py の ``.vcell`` と同じやり方)。
    2026-11-30 の独立レビュー: ``table.vent tr`` の ``display:grid`` を外す(入口が縦 1 列の大きな絵になる)、
    ``a.vqa{display:none}``(「?」が全部消える)、「?」の絵の大きさを外す、が緑のまま通った。それまでの試験は、
    目印の文字列(``table.vent`` など)が head に在るかだけを見ていた。"""
    rules = _css_rules(V.ASK_TOP_STYLE)
    by = dict(rules)
    assert len(rules) == len(by) >= 15, "同じセレクタの規則が 2 つ在る(後ろが勝つ)か、規則を数え損ねている: %d" % len(rules)
    tr = ".markdown-body table.vent tr,.markdown-body table.vhl tr"
    want = {
        # 入口と見どころは表で書いてある(GitHub 上では普通の表)。公開サイトでは格子に変える: スマートフォンは 2 列、広ければ 4 列
        tr: "display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;border:0;background:none",
        "@media (min-width:600px) " + tr: "grid-template-columns:repeat(4,minmax(0,1fr))",
        ".markdown-body table.vhl tr+tr": "margin-top:8px",
        ".markdown-body table.vent td,.markdown-body table.vhl td":
            "display:block;width:auto;border:0;padding:0;text-align:center;font-size:13px;line-height:1.35",
        # PoC のリスト: 黒丸なし、1 列(広ければ 2 列)。1 本 = 64 px の絵 + id + 名前 + 「?」
        ".markdown-body .vpoc ul": "list-style:none;margin:6px 0 14px;padding:0;display:grid;grid-template-columns:minmax(0,1fr);gap:8px",
        "@media (min-width:700px) .markdown-body .vpoc ul": "grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 20px",
        ".vpoc li>a:first-child img": "float:left;width:64px;height:64px;margin:0 10px 0 0;object-fit:cover;border-radius:6px;background:#222",
        # 「?」のリンク: 20 px の絵。隠さない
        ".markdown-body a.vqa": "display:inline-block;margin:0 0 0 2px;line-height:0;vertical-align:text-bottom",
        ".markdown-body a.vqa img": "display:block;width:20px;height:20px;background:none",
    }
    got = {sel: decl for sel, decl in by.items() if re.search(r"vent tr|vhl tr|vent td|vhl td|\.vpoc ul|\.vpoc li>a|vqa", sel)}
    assert got == want, sorted(set(got.items()) ^ set(want.items()))
    assert "display:none" not in V.ASK_TOP_STYLE and "visibility:hidden" not in V.ASK_TOP_STYLE
    # 差し込む様式(head.html)は、この様式と欄の様式を 1 つずつ、そのまま持つ
    head = (V.ASK_INCLUDE_DIR / "head.html").read_text(encoding="utf-8")
    assert head.count(V.ASK_TOP_STYLE) == 1 and head.count(V.ASK_STYLE) == 1 and head.count("<style>") == 2


def _ask_lang_for(path: str) -> str | None:
    """共通レイアウトの Liquid と同じ選び方(経路が README. で始まるページだけ。言語は経路の .xx. から)。"""
    if path[:7] != "README.":
        return None
    for lang in ("en", "zh", "tw", "ko", "de"):
        if ".%s." % lang in path:
            return lang
    return "ja"


def test_the_layout_adds_the_box_and_the_style_to_the_top_page_only():
    layout = (DOCS / "_layouts" / "default.html").read_text(encoding="utf-8")
    head = (DOCS / "_includes" / "head-custom.html").read_text(encoding="utf-8")
    pick = "{% assign ask_head = page.path | slice: 0, 7 %}"
    for name, text in (("default.html", layout), ("head-custom.html", head)):
        assert text.count(pick) == 1 and text.count("{% if ask_head == 'README.' %}") == 1, name
    assert "{% if ask_head == 'README.' %}{% include ask/head.html %}{% endif %}" in head
    assert "{% assign ask_file = 'ask/' | append: ask_lang | append: '.html' %}" in layout
    assert layout.count("{% include {{ ask_file }} %}") == 1
    assert layout.index("{{ content }}") < layout.index("{% include {{ ask_file }} %}") < layout.index("</body>")
    for lang in ("en", "zh", "tw", "ko", "de"):
        assert "page.path contains '.%s.' %%}{%% assign ask_lang = '%s' %%}" % (lang, lang) in layout, lang
    assert "{% assign ask_lang = 'ja' %}" in layout
    # 同じ選び方を写した関数で、どのページに差し込まれるかを確かめる
    got = {p.relative_to(DOCS).as_posix(): _ask_lang_for(p.relative_to(DOCS).as_posix()) for p in DOCS.rglob("*.md")}
    assert len(got) >= 500, "docs の md を数え損ねている"
    chosen = {k: v for k, v in got.items() if v}
    assert chosen == {_name(lang): G.VIEW_LANG[lang] for lang in LANGS}, sorted(chosen)[:10]
    for lang in chosen.values():
        assert (V.ASK_INCLUDE_DIR / ("%s.html" % lang)).is_file(), lang
    # 注記は Liquid の comment に書く(HTML のコメントにすると、全ページの head に日本語のまま出る)
    assert "トップページ" not in re.sub(r"\{% comment %\}.*?\{% endcomment %\}", "", head, flags=re.S)
    assert "トップページ" not in re.sub(r"\{% comment %\}.*?\{% endcomment %\}", "", layout, flags=re.S)


def test_the_view_cover_has_the_anchors_the_entrance_links_to():
    for lang in V.ASK_TOP_LANGS:
        cover = (VIEW / ("" if lang == "ja" else lang) / "index.md").read_text(encoding="utf-8")
        more = (VIEW / ("" if lang == "ja" else lang) / "more.md").read_text(encoding="utf-8")
        for anchor in ("videos", "viewers"):
            assert cover.count('<a id="%s"></a>' % anchor) == 1, (lang, anchor)
        assert cover.index('<a id="videos"></a>') < cover.index('<a id="viewers"></a>'), lang
        assert more.count('id="vall-heading"') == 1, lang


@pytest.mark.parametrize("lang", LANGS)
def test_the_showcase_block_is_current_and_points_at_real_things(lang):
    v = G.VIEW_LANG[lang]
    text = _readme(lang)
    want = G.build_showcase(lang)
    assert G.SSTART + _block(text, G.SSTART, G.SEND) + G.SEND == want, "%s の入口が古い —— py -3.11 tools/gen_docs_index_ops.py" % _name(lang)
    # 入口は、冒頭の案内(できること一覧・堅牢性の記録へのリンク)の後ろ、「どう確かめているか」の節の前。
    # 冒頭の動く絵の直後に置くと、一覧へのリンクが先頭 30 行から押し出される(tests/test_capabilities.py、作者の要望)。
    assert text.index("articles/assets/fullseye_hero.gif") < text.index("CAPABILITIES") < text.index(G.SSTART)
    assert text.index(G.SEND) < text.index(G.SHOWCASE_BEFORE) < text.index(G.PSTART)
    between = text[text.index(G.SEND) + len(G.SEND):text.index(G.SHOWCASE_BEFORE)]
    assert between.strip() == "---", "入口の節と次の節の間は、区切り線だけ: %r" % between[:80]
    assert G.place_showcase(text, want) == text, "入れ直しても同じ場所・同じ中身(生成を 2 回回しても動かない)"
    block = _block(text, G.SSTART, G.SEND)
    site = "https://furuse.work/view2026/" + ("" if v == "ja" else v + "/")
    cover = (VIEW / ("" if v == "ja" else v) / "index.md").read_text(encoding="utf-8")
    more = (VIEW / ("" if v == "ja" else v) / "more.md").read_text(encoding="utf-8")
    cell = re.compile(r'<td align="center" width="25%"><a href="([^"]+)"><img src="([^"]+)" alt="" width="(\d+)" height="\3"'
                      r'(?: loading="lazy")?><br>(.*?)</a></td>')
    # 入口: 1 行 4 枚
    a = block.index('<table class="vent"><tr>')
    entrance = block[a:block.index("</tr></table>", a)]
    cards = cell.findall(entrance)
    assert len(cards) == 4, len(cards)
    assert entrance.count("<td") == 4
    assert [c[0] for c in cards] == [site, site + "#videos", site + "#viewers", site + "more.html#vall-heading"]
    assert [c[3] for c in cards] == ["<b>%s</b>" % html.escape(t, quote=False) for t in (
        "Fullseye — ViEW2026", V.VIDEO_TEXT[v][0], V.load()["viewers"]["h"][v], V.load()["ui"]["h_all"][v])]
    assert '<a id="videos"></a>' in cover and '<a id="viewers"></a>' in cover and 'id="vall-heading"' in more
    # 課題からの相談の入口(リンク。GitHub 上でも使える)。行き先はその言語のトップページで、?ask が欄を開く
    top = "https://furuse.work/" + ("" if not lang else "README.%s.html" % lang) + "?ask"
    line = '<p class="vaskline"><a href="%s"><img src="%s" alt="?" width="20" height="20"> %s</a></p>' % (
        top, G.ASK_ICON, html.escape(V.ASK_TEXT[v]["h"], quote=False))
    assert block.count(line) == 1 and block.index("</tr></table>") < block.index(line) < block.index("## "), _name(lang)
    # 見どころ: 公開している目玉の展示が、台帳の順に 1 枚ずつ
    public = V.public_data(V.load())
    rows = [e for e in public["exhibits"] if e.get("tier") == V.MAIN_TIERS[0]]
    b = block.index('<table class="vhl">')
    tiles = cell.findall(block[b:block.index("</table>", b)])
    assert len(rows) >= 12, len(rows)
    assert len(tiles) == len(rows), (len(rows), len(tiles))
    assert block[b:].count("<td") == len(rows)
    assert "## " + V.load()["ui"]["h_highlights"][v] in block
    for e, (href, _img, _w, label) in zip(rows, tiles):
        assert href == site + "more.html#" + V._anchor(e["id"]), (lang, e["id"])
        assert 'id="%s"' % V._anchor(e["id"]) in more, "%s: 見どころの行き先が おまけページに無い" % e["id"]
        assert label == html.escape(e["label"][v], quote=False), (lang, e["id"])
    for _href, img, _w, _label in cards + tiles:
        assert (DOCS / img).is_file(), "%s: 絵が無い %s" % (_name(lang), img)
    # 表の途中に空行を置かない(GitHub は空行で HTML の塊を終える)
    tables = re.findall(r"<table.*?</table>", block, flags=re.S)
    assert len(tables) == 2, "入口と見どころの 2 つの表"
    for table in tables:
        assert "\n\n" not in table
    if lang:
        assert not _KANA.search(block), "%s: 入口にかなが残っている" % _name(lang)


#: PoC の節の最後の分類(ViEW の公開の一覧に無い PoC)の名前。生成器の表(G.POC_OTHER)を写さず、ここに書く。
_POC_OTHER_NAME = {"ja": "そのほか", "en": "Other", "zh": "其他", "tw": "其他", "ko": "기타", "de": "Sonstiges"}
_PUBLIC_VIEW: dict = {}


def _public_view() -> dict:
    """ViEW の公開の一覧(台帳 exhibits.json から、取り下げの台帳と Fullseye 使用の門で外した後)。
    トップページの生成器(gen_docs_index_ops)とは別の道筋 —— PoC の分類の期待値は、ここから数え直す。"""
    if not _PUBLIC_VIEW:
        _PUBLIC_VIEW.update(V.public_data(V.load()))
    return _PUBLIC_VIEW


def _expected_poc_groups(pocs: list[dict], v: str) -> tuple[list, dict]:
    """PoC の節に並ぶはずの分類 ``[(見出しの名前, [id…(id 順)])…]`` と、公開の一覧の ``{id: 分類の id}``。

    ViEW の一覧(おまけページの「ぜんぶ見る」)と同じ分け方: 分類とその順は台帳の ``groups``、名前はその言語のもの、
    PoC が 0 本の分類は出ない。公開の一覧に無い PoC は、最後の「そのほか」にまとまる(0 本なら出ない)。"""
    public = _public_view()
    group_of = {row["id"]: row["group"] for row in public["all"]}
    assert len(group_of) == len(public["all"]) >= 300, "ViEW の公開の一覧を数え損ねている(id の重複か、一覧が空)"
    ids = sorted(r["id"] for r in pocs)
    want = []
    for g in public["groups"]:
        mine = [i for i in ids if group_of.get(i) == g["id"]]
        if mine:
            want.append((g["name"][v], mine))
    unlisted = [i for i in ids if i not in group_of]
    assert sum(len(mine) for _n, mine in want) == len(ids) - len(unlisted), "台帳の groups に無い分類を指す PoC が在る"
    if unlisted:
        want.append((_POC_OTHER_NAME[v], unlisted))
    return want, group_of


@pytest.mark.parametrize("lang", LANGS)
def test_the_poc_series_is_a_collapsible_list_with_a_picture_per_poc(lang):
    text = _readme(lang)
    want = G.build_poc(lang)
    assert G.PSTART + _block(text, G.PSTART, G.PEND) + G.PEND == want, "%s の PoC の節が古い —— py -3.11 tools/gen_docs_index_ops.py" % _name(lang)
    block = _block(text, G.PSTART, G.PEND)
    pocs = _pocs()
    assert len(pocs) >= 300
    v = G.VIEW_LANG[lang]
    # 分け方の期待値は、ViEW の公開の一覧から数え直す(生成器 gen_docs_index_ops の中身を期待値に使わない)
    want_groups, group_of = _expected_poc_groups(pocs, v)
    assert len(want_groups) >= 12, "PoC の分類が %d 個しか無い(ViEW の台帳の groups / all を確かめること)" % len(want_groups)
    groups = re.findall(r'<details class="vpoc"><summary><b>([^<]+)</b> \((\d+)\)</summary>\n<ul>\n(.*?)\n</ul>\n</details>', block, flags=re.S)
    assert len(groups) == block.count("<details") == block.count("</details>") >= 12, (len(groups), block.count("<details"))
    assert "| " not in block and "<br>" not in block and "<table" not in block, "表が残っている"
    site = "https://furuse.work/view2026/" + ("" if v == "ja" else v + "/")
    btn = html.escape(V.ASK_POC_TEXT[v]["btn"], quote=True)
    item = re.compile(r'<li><a href="https://github\.com/furuse-kazufumi/fullseye/blob/master/examples/(poc_[a-z0-9_]+)\.py">'
                      r'(<img src="view2026/thumbs/all/\1\.jpg" alt="" width="64" height="64" loading="lazy"> )?'
                      r'<code>\1</code></a> ([^<]+?)(?: <em>\(ja\)</em>)?'
                      r'(<span class="vqw">&nbsp;<a class="vqa" href="([^"]+)" title="([^"]*)" aria-label="([^"]*)">'
                      r'<img src="assets/img/ask\.svg" alt="\?" width="20" height="20"></a></span>)?</li>')
    seen, with_note, got_groups = [], 0, []
    for label, n, body in groups:
        lines = body.split("\n")
        assert len(lines) == int(n) and "" not in lines, "件数が合わないか、途中に空行がある"
        got_groups.append((label, []))
        for line in lines:
            m = item.fullmatch(line)
            assert m, "リストの 1 行の形が違う(エスケープ漏れ?): %s" % line[:200]
            pid, img, name, ask = m.group(1), bool(m.group(2)), m.group(3), bool(m.group(4))
            has = all((VIEW / "ask" / ("%s.%s.txt" % (pid, x))).is_file() for x in ("ja", "en"))
            assert ask == has, "%s: 説明のテキストの有無と「?」のリンクが合わない" % pid
            # 絵は在れば添える(説明の無い PoC も。絵が無いと行頭がそろわない —— 2026-12-02、review_view6 #14)
            assert img == (VIEW / "thumbs" / "all" / (pid + ".jpg")).is_file(), "%s: 在る絵が添えられていない" % pid
            assert has == (pid in group_of), "%s: 説明のテキストの有無と、ViEW の公開の一覧に在るかどうかが食い違う(生成器は説明の有無で分類を決める)" % pid
            if img:
                assert (VIEW / "thumbs" / "all" / (pid + ".jpg")).is_file(), pid
            if ask:
                # 行き先はその言語のおまけページ(そこにはどの展示の「?」も在る)。名前はリストの名前と同じ
                assert m.group(5) == site + "more.html?ask=" + pid, (lang, pid)
                assert m.group(6) == btn, (lang, pid)
                assert html.unescape(m.group(7)) == "%s: %s" % (html.unescape(btn), html.unescape(name)), (lang, pid)
            with_note += has
            seen.append(pid)
            got_groups[-1][1].append(pid)
    assert sorted(seen) == sorted(r["id"] for r in pocs), "PoC の過不足・重複"
    assert with_note >= 300, "「?」の付く PoC が急に減った(説明のテキストの生成を確かめること): %d" % with_note
    assert len(pocs) - with_note <= 6, "説明の無い PoC が増えた: %d" % (len(pocs) - with_note)
    # ---- 分類: ViEW の一覧(おまけページの「ぜんぶ見る」)と同じ名前(その言語)・同じ順・同じ中身 ----
    labels = [label for label, _ids in got_groups]
    where = {pid: k for k, (_label, ids) in enumerate(got_groups) for pid in ids}
    stray = sorted(pid for pid in seen if pid not in group_of and where[pid] != len(got_groups) - 1)
    assert not stray, "%s: ViEW の公開の一覧に無い PoC が、最後の「そのほか」以外の分類に在る: %s" % (_name(lang), stray)
    used = {group_of[pid] for pid in seen if pid in group_of}
    empty = [g["name"][v] for g in _public_view()["groups"] if g["id"] not in used]
    assert not [n for n in empty if html.escape(n, quote=False) in labels], "%s: PoC が 1 本も無い分類が出ている: %s" % (_name(lang), empty)
    want_labels = [html.escape(n, quote=False) for n, _ids in want_groups]
    assert sorted(labels) == sorted(want_labels), "%s: 分類の名前が ViEW の台帳の名前(言語 %s)と違う: ページにだけ在る %s / 台帳にだけ在る %s" % (
        _name(lang), v, sorted(set(labels) - set(want_labels)), sorted(set(want_labels) - set(labels)))
    assert labels == want_labels, "%s: 分類の順が ViEW の台帳の groups の順(一覧に無い PoC の「そのほか」は最後)と違う: %s" % (_name(lang), labels)
    for (label, ids), (_n, want_ids) in zip(got_groups, want_groups):
        assert sorted(ids) == want_ids, "%s の「%s」: 中身が ViEW の公開の一覧の分類と違う(ページにだけ在る %s / 一覧にだけ在る %s)" % (
            _name(lang), label, sorted(set(ids) - set(want_ids)), sorted(set(want_ids) - set(ids)))
        assert ids == want_ids, "%s の「%s」: 分類の中が id 順でない" % (_name(lang), label)
    assert (DOCS / G.ASK_ICON).is_file()
    if lang:
        assert not _KANA.search(block), "%s: PoC の節にかなが残っている" % _name(lang)


def test_the_top_page_text_stays_plain_for_github():
    """本文には button / style / script を書かない(GitHub 上では落ちて、中の文字だけが残る)。「?」はリンクで書く。"""
    for lang in LANGS:
        text = _readme(lang)
        for tag in ("<button", "<style", "<script", "onclick=", "<details class=\"vask\""):
            assert tag not in text, "%s に %s がある" % (_name(lang), tag)
        assert text.count("<details") == text.count("</details>") and text.count("<table") == text.count("</table>"), _name(lang)
