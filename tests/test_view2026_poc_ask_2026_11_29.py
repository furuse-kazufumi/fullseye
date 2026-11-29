# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ViEW のページの、展示ごとの相談(説明文の横の小さな「?」、2026-11-29)。

作者の言葉(2026-11-29):
* 「展示ごとの相談は作るとしたら大変ですか?」「作っちゃいましょう。」
* 「別に右下固定でなくても、PoCの説明文の横に?アイコンをつけてもよい。」「小さめの?アイコンにしておけば問題ないでしょう。」
* 「これで発表時に個別のPoCの説明がだいぶ省けるはずです。正直個別のPoCの中身はそこまで把握しきれていない部分が多いので。」

守ること:
* 答えの正確さが第一。AI に渡すのは **台帳の確認済みの説明そのまま**(要約しない・書き足さない)。
  展示 1 本につき小さなテキスト 1 枚(``docs/view2026/ask/<id>.<ja|en>.txt``)を配り、相談文にも同じ文を貼る。
* 説明のある展示の全部に「?」が 1 つずつ。押した展示と、欄に出る題・読みに行くテキストが食い違わない。
* 質問つきで開く URL は長さに上限がある。説明は入る分だけ載せ、コピーする相談文には全文を入れる。
* 書いた文をこのサイトへ送らない。読みに行くのは説明のテキスト(同じサイトの静的ファイル)だけ。

作者の言葉(2026-11-29、続き): 「geminiとかはfullseyeのページは見えてなかったですね。同じような事は有るでしょう。」
* AI が公開ページを読めない場合がある。課題からの相談でも、用途別の索引の写し(``ask/capabilities.<ja|en>.txt``)を
  コピーする相談文に貼る。URL の相談文には「読めず、写しも無ければ、読めないと答える」を入れる(推測で答えさせない)。
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
NOTES = DOCS / "view2026" / "ask"
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi", "fr")
_spec = importlib.util.spec_from_file_location("gen_view2026_pages_poc_ask", ROOT / "tools" / "gen_view2026_pages.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

_KANA = re.compile(r"[぀-ヿ]")
_BUTTON = re.compile(r'<button type="button" class="vq" data-ask="([a-z0-9_]+)" title="([^"]*)" aria-label="([^"]*)">\?</button>')


def _public() -> dict:
    return gen.public_data(gen.load())


def _expected_ask_ids(public: dict) -> set:
    """説明を配る id を、生成器と別の道筋で数える(台帳を読み直す。``gen.ask_ids`` を期待値に使うと、
    生成器が黙って何本か落としても両辺が同じだけ減って通る —— 2026-11-29 の独立レビュー)。"""
    ledger = json.loads((DOCS / "articles" / "exhibits" / "poc_captions.json").read_text(encoding="utf-8"))["exhibits"]
    in_ledger = {e["id"] for e in ledger}
    return {e["id"] for e in public["exhibits"]} | {r["id"] for r in public["all"] if r["id"] in in_ledger}


def _expected_viewer_ask_id(it: dict, expected_asked: set):
    """「触って見る」の 1 本が指すべき説明の id(生成器の ``_viewer_ask_id`` を使わずに書く)。
    場を掃引する 3-D(``<名前>_field``)は、元の展示 ``poc_<名前>`` の説明。ほかは自分の id の説明。"""
    want = "poc_" + it["id"][:-len("_field")] if it["id"].endswith("_field") else it["id"]
    return want if want in expected_asked else None


def _page(lang: str, name: str) -> str:
    sub = "" if lang == "ja" else lang + "/"
    return (DOCS / "view2026" / (sub + name)).read_text(encoding="utf-8")


def _script(lang: str, name: str = "index.md") -> str:
    page = _page(lang, name)
    a = page.index("<script>", page.index('<details class="vask"')) + len("<script>")
    return page[a:page.index("</script>", a)]


def test_every_public_exhibit_has_a_note_in_ja_and_en_and_nothing_else_is_there():
    data = gen.load()
    public = gen.public_data(data)
    notes = gen.ask_notes(data)
    captioned = gen.ask_caption_rows(public)
    expected = _expected_ask_ids(public)
    assert len(public["exhibits"]) >= 50, "説明のある展示が急に減った(門の範囲が黙って縮んでいないか)"
    assert len(captioned) >= 250, "説明を配る一覧の PoC が急に減った(図の説明文の台帳を読めているか)"
    assert gen.ask_ids(public) == expected, "説明を配る id が、台帳から数えたものと違う: %s" % sorted(gen.ask_ids(public) ^ expected)[:8]
    assert {path.name.split(".")[0] for path in notes} == expected | {gen.ASK_INDEX_NAME}
    assert len(notes) == 2 * (len(public["exhibits"]) + len(captioned)) + 2, \
        "展示と一覧の PoC の 1 本につき ja と en、ほかに索引の写しが ja と en"
    assert set(NOTES.iterdir()) == set(notes), "台帳に無い展示のテキストが残っているか、足りない"
    for path, text in notes.items():
        assert path.read_text(encoding="utf-8") == text, "%s が古い —— py -3.11 tools/gen_view2026_pages.py" % path.name
        limit = 80_000 if path.name.startswith(gen.ASK_INDEX_NAME + ".") else 40_000
        assert 300 < len(text.encode("utf-8")) < limit, (path.name, len(text.encode("utf-8")))


@pytest.mark.parametrize("lang", gen.ASK_NOTE_LANGS)
def test_the_index_copy_lists_every_capability_with_its_operators(lang):
    """索引の写しは docs/capabilities/*.md の題・連鎖・例をそのまま 1 行ずつ(op の実在は tests/test_capabilities.py が検める)。"""
    import gen_capabilities_index as cap_index     # tools/ は生成器が sys.path に足す
    caps = cap_index.load_all()
    text = gen.ask_capability_index(lang)
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert len(caps) >= 90
    assert len(lines) == len(caps), (len(caps), len(lines))
    for c, line in zip(caps, lines):
        title = c["title"] if lang == "ja" else c["title_en"]
        assert line.startswith("- %s: " % title), c["id"]
        if c.get("pipeline"):
            assert " → ".join(c["pipeline"]) in line, c["id"]
        else:
            assert ", ".join(c["ops"]) in line, c["id"]
        assert c["examples"][0] in line, c["id"]
    # 写しは貼るには重くしない(限界の欄を入れると日本語で 3 万字になった)
    assert len(text) < 30_000, len(text)
    cap, ops = gen.ASK_DOCS[lang]
    head = text.split("\n\n")[0]
    assert "https://furuse.work/" + cap in head and "https://furuse.work/" + ops in head
    assert (ROOT / "docs" / cap.replace(".html", ".md")).is_file() and (ROOT / "docs" / ops.replace(".html", ".md")).is_file()
    if lang != "ja":
        assert not _KANA.search(text), "英語の写しにかなが残っている"


def test_a_question_that_cannot_be_grounded_says_so_in_eight_languages():
    """AI がページを読めないときに推測で答えさせない 1 文と、貼った写しを根拠にさせる 1 文。8 言語。"""
    assert set(gen.ASK_ROBUST_TEXT) == set(LANGS)
    for lang in LANGS:
        r = gen.ASK_ROBUST_TEXT[lang]
        assert set(r) == {"noread", "index"} and all(v.strip() for v in r.values()), lang
        prompt = gen.ask_prompt(lang)
        assert prompt.endswith(r["noread"]) and prompt.count("{q}") == 1, lang
        page = _page(lang, "index.md")
        assert 'data-index="%s"' % gen._attr(r["index"]) in page, lang
        if lang != "ja":
            assert not _KANA.search("".join(r.values()) + gen.ASK_TEXT[lang]["copied"]), lang
        if lang not in ("ja", "en"):
            assert all(r[k] != gen.ASK_ROBUST_TEXT["en"][k] for k in r), "%s: 英語のまま" % lang
    for k in ("noread", "index"):
        assert len({gen.ASK_ROBUST_TEXT[lang][k] for lang in LANGS}) == len(LANGS), k
    assert len({gen.ASK_TEXT[lang]["copied"] for lang in LANGS}) == len(LANGS)
    assert "ページを読めない" in gen.ASK_TEXT["ja"]["copied"] and "cannot read" in gen.ASK_TEXT["en"]["copied"]


@pytest.mark.parametrize("lang", gen.ASK_NOTE_LANGS)
def test_a_note_is_the_ledger_text_verbatim_with_the_short_parts_first(lang):
    public = _public()
    more = _page(lang, "more.md")
    for e in public["exhibits"]:
        text = gen.ask_note(public, e, lang)
        assert text.count("\n---\n") == 1, e["id"]
        body, foot = text.split("\n---\n")
        lead, see, num = e["lead"][lang].strip(), e["see"][lang].strip(), e["num"][lang].strip()
        assert text.startswith(e["label"][lang] + "\n"), e["id"]
        assert lead and see and lead in body and see in body, e["id"]
        # URL には先頭から入る分だけ載る。短くて大事なもの(lead・数字・真値)を、長い説明より前に置く。
        assert body.index(lead) < body.index(see), e["id"]
        if num:
            assert num in body and body.index(num) < body.index(see), e["id"]
        if e.get("truth"):
            assert e["truth"][lang] in body and body.index(e["truth"][lang]) < body.index(see), e["id"]
        for op in e.get("ops") or []:
            assert "`%s`" % op in body, (e["id"], op)
        src = gen._source(public, e)
        if src:
            assert src in body, e["id"]
            head = public["repo"] + "/blob/master/"
            if src.startswith(head):
                assert (ROOT / src[len(head):]).is_file(), "%s: 説明が指すスクリプトが無い %s" % (e["id"], src)
                assert "https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/" + src[len(head):] in body
        anchor = gen._anchor(e["id"])
        page = "https://furuse.work/view2026/%smore.html#%s" % ("" if lang == "ja" else lang + "/", anchor)
        assert page in foot and 'id="%s"' % anchor in more, e["id"]
        assert "furuse-kazufumi/fullseye" in foot and "Apache-2.0" in foot
        assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/](?!/)|/home/|/Users/", text), "%s: 手元の経路が入っている" % e["id"]
        if lang != "ja":
            assert not _KANA.search(text), "%s: 英語の説明にかなが残っている" % e["id"]


def _buttons(page: str) -> dict:
    """ページの「?」を置き場所ごとに分ける。card = 展示のカードの説明文の横、viewer = 触って見るの 1 本、
    cell = 絵の角(一覧のタイルと動画)。各要素は (id, title, aria-label, そこまでの文脈)。"""
    out = {"card": [], "viewer": [], "cell": []}
    for m in _BUTTON.finditer(page):
        line = page[page.rfind("\n", 0, m.start()) + 1:m.start()]
        if line.startswith('<div class="vcell">'):
            out["cell"].append((m.group(1), m.group(2), m.group(3), line))
            continue
        ctx = page[page.rindex('<div class="vc', 0, m.start()):m.start()]
        out["viewer" if ctx.startswith('<div class="vc vv">') else "card"].append((m.group(1), m.group(2), m.group(3), ctx))
    return out


@pytest.mark.parametrize("lang", LANGS)
def test_every_described_exhibit_has_one_small_button_that_names_it(lang):
    public = _public()
    by_id = {e["id"]: e for e in public["exhibits"]}
    main = [e["id"] for e in public["exhibits"] if e["tier"] in gen.MAIN_TIERS]
    note_lang = gen.ask_note_lang(lang)
    assert note_lang == (lang if lang in ("ja", "en") else "en")
    for name, expected in (("index.md", main), ("more.md", list(by_id))):
        page = _page(lang, name)
        kinds = _buttons(page)
        found = [(pid, title, aria) for pid, title, aria, _ctx in kinds["card"]]
        assert len(expected) >= 25 and sorted(pid for pid, _t, _a in found) == sorted(expected), (lang, name)
        assert page.count('class="vq"') == sum(len(v) for v in kinds.values()), "%s %s: 形の違う「?」がある" % (lang, name)
        assert page.count("<button") == page.count('<button type="button"'), "%s %s: type の無いボタンがある" % (lang, name)
        for pid, title, aria, card in kinds["card"]:
            label = by_id[pid]["label"][lang]
            assert title == gen._attr(gen.ASK_POC_TEXT[lang]["btn"]), (lang, pid)
            assert aria == gen._attr("%s: %s" % (gen.ASK_POC_TEXT[lang]["btn"], label)), (lang, pid)
            assert (NOTES / ("%s.%s.txt" % (pid, note_lang))).is_file(), (lang, pid)
            # 「?」は、その展示のカード(題が同じ)の中に在る。スクリプトは題をカードから読む。
            assert card.count('<div class="vh">') == 1 and ">%s</a>" % gen._esc(label) in card, (lang, name, pid)
        js = _script(lang, name)
        assert 'var NOTES = "%sask/"' % ("" if lang == "ja" else "../") in js, (lang, name)
        assert 'NOTE_URL = "https://furuse.work/view2026/ask/"' in js and 'NOTE_LANG = "%s"' % note_lang in js


@pytest.mark.parametrize("lang", LANGS)
def test_every_gallery_tile_that_has_a_ledger_text_carries_its_own_button(lang):
    """ぜんぶ見るのタイル 1 枚ずつに「?」(作者 2026-11-29: 「動画で見るや触って見るやぜんぶ見るには個別の?マークは無いのね」)。
    ボタンはリンクの外(リンクの中にボタンは置けない)。説明の文が台帳に無いタイルには付けない。"""
    public = _public()
    main = {e["id"] for e in public["exhibits"] if e["tier"] in gen.MAIN_TIERS}
    rows = [r for r in public["all"] if r["id"] not in main]
    asked = _expected_ask_ids(public)
    note_lang, btn = gen.ask_note_lang(lang), gen.ASK_POC_TEXT[lang]["btn"]
    page = _page(lang, "more.md")
    a = page.index('<section aria-labelledby="vall-heading">')
    block = page[a:page.index("</section>", a)]
    cells = {}
    for line in block.split("\n"):
        if "<a id=" not in line:
            continue
        m = re.fullmatch(r'<div class="vcell">(<a id="(a-[a-z0-9-]+)" href="[^"]*">.*</a>)(.*)</div>', line)
        assert m, "タイルが 1 行 1 枚の形でない: %s" % line[:160]
        assert "<button" not in m.group(1), "リンクの中にボタンがある: %s" % line[:160]
        assert m.group(2) not in cells, "同じ錨のタイルが 2 枚: %s" % m.group(2)
        cells[m.group(2)] = m.group(3)
    assert len(rows) >= 250 and len(cells) == len(rows), (lang, len(rows), len(cells))
    bare = []
    for r in rows:
        tail = cells[gen._tile_anchor(r["id"])]
        if r["id"] not in asked:
            assert tail == "", "%s: 説明の無いタイルに「?」がある" % r["id"]
            bare.append(r["id"])
            continue
        m = _BUTTON.fullmatch(tail)
        assert m and m.group(1) == r["id"], (lang, r["id"], tail[:120])
        assert m.group(2) == gen._attr(btn), (lang, r["id"])
        assert m.group(3) == gen._attr("%s: %s" % (btn, r["label"][lang])), (lang, r["id"])
        assert (NOTES / ("%s.%s.txt" % (r["id"], note_lang))).is_file(), (lang, r["id"])
    assert bare == [], "説明の無いタイルが出来た(図の説明文の台帳に足すか、ここに名前を書いて理由を残すこと): %s" % bare
    assert len(_buttons(page)["cell"]) == len(rows) - len(bare), "一覧の外に、絵の角の「?」がある"


@pytest.mark.parametrize("lang", LANGS)
def test_every_video_and_viewer_card_has_a_button_for_its_exhibit(lang):
    """動画で見る(表紙)は 1 本ずつ絵の角に、触って見る(表紙とおまけ)は 1 行の説明の末尾に「?」。"""
    public = _public()
    asked = _expected_ask_ids(public)
    by_id = {e["id"]: e for e in public["exhibits"]}
    note_lang, btn = gen.ask_note_lang(lang), gen.ASK_POC_TEXT[lang]["btn"]
    cover, more = _page(lang, "index.md"), _page(lang, "more.md")
    videos = [(row, by_id[row["exhibit_id"]]) for row in gen.load_youtube_data()["videos"]
              if gen.youtube_url_for(by_id[row["exhibit_id"]], lang) == row["url"]]
    lines = [line for line in cover.split("\n") if 'class="vyt-link"' in line]
    assert len(videos) >= 5 and len(lines) == len(videos), (lang, len(videos), len(lines))
    for (row, e), line in zip(videos, lines):
        assert line.startswith('<div class="vcell"><a class="vyt-link" href="%s"' % row["url"]), line[:120]
        m = _BUTTON.search(line)
        assert m and line.endswith("</a>" + m.group(0) + "</div>") and m.group(1) == e["id"], (lang, e["id"])
        assert m.group(3) == gen._attr("%s: %s" % (btn, e["label"][lang])), (lang, e["id"])
        assert (NOTES / ("%s.%s.txt" % (e["id"], note_lang))).is_file(), (lang, e["id"])
    assert len(_buttons(cover)["cell"]) == len(videos), "表紙の絵の角の「?」は動画だけ"

    items = [(it, "viewers/%s.html?lang=%s" % (it["id"], lang)) for it in public["viewers"]["items"]]
    if lang in gen.FIELD_VIEWER_LANGS:
        items += [(it, "%s?lang=%s" % (it["path"], lang)) for it in public["field_viewers"]["items"]]
    cards = [line for page in (cover, more) for line in page.split("\n") if line.startswith('<div class="vc vv">')]
    assert len(items) >= 12 and len(cards) == len(items), (lang, len(items), len(cards))
    bare = []
    for it, link in items:
        mine = [line for line in cards if link in line]
        assert len(mine) == 1, (lang, it["id"], len(mine))
        ask_id = _expected_viewer_ask_id(it, asked)
        assert gen._viewer_ask_id(it, asked) == ask_id, "%s: 別の展示の説明を指している" % it["id"]
        if ask_id is None:
            assert 'class="vq"' not in mine[0], "%s: 説明の無い 1 本に「?」がある" % it["id"]
            bare.append(it["id"])
            continue
        title = it["title"].get(lang, it["title"]["en"])
        found = _BUTTON.findall(mine[0])
        assert len(found) == 1 and found[0][0] == ask_id, (lang, it["id"], found)
        assert found[0][2] == gen._attr("%s: %s" % (btn, title)), (lang, it["id"])
        # スクリプトは題をカードの見出しから読む。見出しはボタンより前に 1 つ
        head = mine[0][:mine[0].index('class="vq"')]
        assert head.count('<div class="vh">') == 1 and ">%s</a></div>" % gen._esc(title) in head, (lang, it["id"])
        assert (NOTES / ("%s.%s.txt" % (ask_id, note_lang))).is_file(), (lang, it["id"])
    # 説明の文がどの台帳にも無い 1 本(一覧にも展示にも載っていない)。増えたら、ここに名前を書いて理由を残す
    assert bare == ["poc_asteroid_curvature"], "説明の無い「触って見る」が変わった: %s" % bare
    assert len(_buttons(cover)["viewer"]) + len(_buttons(more)["viewer"]) == len(items) - len(bare)
    # 場を掃引する 3-D は、元の展示の説明を使う
    assert gen._viewer_ask_id({"id": "industrial_oct_field"}, asked) == "poc_industrial_oct"
    assert gen._viewer_ask_id({"id": "zzz_nothing_field"}, asked) is None


@pytest.mark.parametrize("lang", gen.ASK_NOTE_LANGS)
def test_a_gallery_note_is_the_caption_ledger_text_verbatim(lang):
    """一覧の PoC の説明は、図の説明文の台帳(poc_captions.json)の題・概要・図の説明そのまま(要約しない)。"""
    public = _public()
    more = _page(lang, "more.md")
    rows = gen.ask_caption_rows(public)
    described = {e["id"] for e in public["exhibits"]}
    assert len(rows) >= 250
    with_figure, with_run = [], 0
    for row, cap in rows:
        assert row["id"] == cap["id"] and row["id"] not in described
        text = gen.ask_caption_note(public, row, cap, lang)
        assert text == (NOTES / ("%s.%s.txt" % (row["id"], lang))).read_text(encoding="utf-8"), row["id"]
        assert text.count("\n---\n") == 1, row["id"]
        body, foot = text.split("\n---\n")
        title, lead, caption = (cap["%s_%s" % (k, lang)].strip() for k in ("title", "lead", "caption"))
        assert text.startswith(row["label"][lang] + "\n"), row["id"]
        words = gen.ASK_NOTE_TEXT[lang]
        assert title and caption and "%s: %s" % (words["desc"], caption) in body, row["id"]
        # 題は 1 行目(タイルの題)の次。大文字小文字と記号だけが違うなら 1 行目だけ(同じ題を 2 行並べない)
        lines = body.split("\n")
        if gen._same_title(title, row["label"][lang]):
            assert title not in lines[1:], "%s: 同じ題が 2 行ある" % row["id"]
        else:
            assert lines[2] == title, row["id"]
        # 看板の図を差し替えた展示は、その図の説明も入れる(台帳の caption は古い図の説明板のまま)
        figure = (cap.get("figure_caption_" + lang) or "").strip()
        if figure:
            assert "%s: %s" % (words["fig"], figure) in body and body.index(caption) < body.index(figure), row["id"]
            with_figure.append(row["id"])
        else:
            assert words["fig"] + ":" not in body, row["id"]
        assert "図の説明: " not in body.replace(words["fig"] + ": ", "") and "Figure caption: " not in body, \
            "%s: PoC 全体の説明を「図の説明」と名乗っている" % row["id"]
        if lead:             # 概要は台帳の多くの行で空。在れば、長い図の説明より前に置く(URL には先頭から入る分だけ載る)
            assert lead in body and body.index(lead) < body.rindex(caption), row["id"]
        else:
            assert "\n\n\n" not in text, "%s: 空の概要のぶんの空行が残っている" % row["id"]
        for op in cap.get("ops") or []:
            assert "`%s`" % op in body, (row["id"], op)
        if cap.get("run"):
            # 台帳は Windows のランチャー(py -3.11)。説明には、どの OS でも通じる python で出す
            run = cap["run"].replace("py -3.11 ", "python ")
            assert "py -3.11 " in cap["run"] and "%s: %s" % (words["run"], run) in body, row["id"]
            assert "%s: %s" % (words["run"], cap["run"]) not in body, "%s: 動かし方が Windows のランチャーのまま" % row["id"]
            assert "python examples/%s.py" % row["id"] in run and "py -3.11" not in run, (row["id"], run)
            with_run += 1
        src = gen._source(public, row)
        head = public["repo"] + "/blob/master/"
        assert src.startswith(head) and src in body, row["id"]
        assert (ROOT / src[len(head):]).is_file(), "%s: 説明が指すスクリプトが無い %s" % (row["id"], src)
        assert "https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/" + src[len(head):] in body
        anchor = gen._tile_anchor(row["id"])
        page = "https://furuse.work/view2026/%smore.html#%s" % ("" if lang == "ja" else lang + "/", anchor)
        assert page in foot and 'id="%s"' % anchor in more, row["id"]
        assert "furuse-kazufumi/fullseye" in foot and "Apache-2.0" in foot
        assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/](?!/)|/home/|/Users/", text), "%s: 手元の経路が入っている" % row["id"]
        if lang != "ja":
            # 台帳の英語の文が引いている日本語(路面の文字など)のほかに、かなを足さない
            allowed = set(_KANA.findall(cap["title_en"] + cap["lead_en"] + cap["caption_en"]
                                        + (cap.get("figure_caption_en") or "")))
            assert set(_KANA.findall(text)) <= allowed, "%s: 英語の説明にかなが残っている" % row["id"]
    assert len(with_figure) >= 10, "看板の図の説明を持つ展示を数え損ねている: %d" % len(with_figure)
    assert with_run >= 200, "動かし方の在る展示を数え損ねている: %d" % with_run
    assert sum(1 for _row, cap in rows if cap["lead_" + lang].strip()) >= 20, "概要の在る行まで空として扱っていないか"


def test_the_button_is_small_and_wears_the_icon_colours():
    rule = re.search(r"\.vq\{([^}]*)\}", gen.ASK_STYLE).group(1)
    assert "width:20px" in rule and "height:20px" in rule
    c = gen.ASK_ICON_COLORS
    assert "border:2px solid %s" % c["teal"] in rule and "background:%s" % c["navy"] in rule and "color:%s" % c["pale"] in rule
    assert ".vq::after{" in gen.ASK_STYLE, "指で押せる広さ(見た目より広い当たり判定)が無い"
    assert "@media print{.vask,.vq{display:none}}" in gen.ASK_STYLE
    # 絵の角に重ねる「?」: 包む div が基準。左上(右上は ▶ の印)。当たり判定は隣のタイルへはみ出さない
    # 規則は全文で照合する。値を 1 つ変えるだけで、絵が開かなくなる(当たり判定が全面を覆う)か、「?」が押せなくなる
    # (絵の裏に回る)。実際のブラウザで測った配置(2026-11-29 の独立レビュー: 8 言語 × 2 ページ × 3 幅)はこの値のもの。
    rules = dict(re.findall(r"(\.vcell[^{]*)\{([^}]*)\}", gen.ASK_STYLE))
    assert rules == {
        ".vcell": "position:relative",
        ".vcell>.vq": "position:absolute;left:5px;top:5px;margin:0;box-shadow:0 0 0 1px rgba(255,255,255,.8)",
        ".vcell>.vq::after": "left:-5px;top:-5px;right:-11px;bottom:-11px",
    }, rules
    assert "z-index" not in gen.ASK_STYLE.split(".vq{")[1], "「?」の重なりの順は、文書の順(リンクの後ろ)で決まる"
    assert gen.ASK_STYLE.index(".vq::after{") < gen.ASK_STYLE.index(".vcell>.vq::after{"), "後に書いた規則が勝つ"


def test_the_texts_exist_in_eight_languages_and_keep_their_placeholders():
    keys = set(gen.ASK_POC_TEXT["ja"])
    assert keys == {"btn", "lead", "ph", "q", "clear", "none", "cut", "wait", "nonote", "unknown", "prompt"}
    for lang in LANGS:
        t = gen.ASK_POC_TEXT[lang]
        assert set(t) == keys and all(t[k].strip() for k in keys), lang
        prompt = gen.ask_poc_prompt(lang)
        for mark in ("{label}", "{q}", "{url}", "{note}"):
            assert prompt.count(mark) == 1, (lang, mark)
        assert "{site}" not in prompt and gen.ASK_IDENT in prompt, lang
        assert prompt.index("{label}") < prompt.index("{q}") < prompt.index("{note}"), "%s: 質問は説明より前(説明は切れても質問は残る)" % lang
        assert prompt.count("\n---\n") == 2, lang
        if lang != "ja":
            assert not _KANA.search("".join(t.values())), lang
        if lang not in ("ja", "en"):
            assert all(t[k] != gen.ASK_POC_TEXT["en"][k] for k in keys), "%s: 英語のまま" % lang
    for k in keys:
        assert len({gen.ASK_POC_TEXT[lang][k] for lang in LANGS}) == len(LANGS), k
    # 文言は欄の属性で渡る(スクリプトは data-unknown などを読む)。8 言語 × 2 ページ
    for lang in LANGS:
        for name in ("index.md", "more.md"):
            assert _page(lang, name).count(' data-unknown="%s">' % gen._attr(gen.ASK_POC_TEXT[lang]["unknown"])) == 1, (lang, name)
    assert "見つかりませんでした" in gen.ASK_POC_TEXT["ja"]["unknown"] and "課題から相談" in gen.ASK_POC_TEXT["ja"]["unknown"]


_NODE = r"""
const fs = require("fs");
const script = fs.readFileSync(process.argv[2], "utf8"), cfg = JSON.parse(fs.readFileSync(process.argv[3], "utf8")), mode = process.argv[4];
function el(id) {
  return {id: id, value: "", textContent: "", hidden: true, open: false, href: "", attrs: {}, listeners: {}, style: {},
          getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
          setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(t, f) { this.listeners[t] = f; },
          focus() { this.focused = true; }, select() {}};
}
const els = {}, docListeners = {};
["vask", "vask-q", "vask-msg", "vask-out", "vask-copy", "vask-go", "vask-lead", "vask-poc", "vask-poc-name", "vask-poc-x"]
  .forEach(function (i) { els[i] = el(i); });
els["vask"].attrs = {"data-prompt": cfg.prompt, "data-empty": "EMPTY", "data-copied": "COPIED", "data-failed": "FAILED",
                     "data-poc-prompt": cfg.pocPrompt, "data-poc-q": cfg.pocQ, "data-poc-ph": "POC-PH", "data-poc-none": cfg.pocNone,
                     "data-index": "INDEX-INTRO", "data-poc-cut": "CUT-HERE", "data-wait": "WAIT", "data-nonote": "NONOTE",
                     "data-unknown": "UNKNOWN"};
els["vask"].querySelector = function (sel) { return sel.indexOf(":checked") >= 0 && picked ? {value: picked} : null; };
els["vask-q"].attrs.placeholder = "PH";
els["vask-lead"].hidden = false;
els["vask-go"].href = "https://www.perplexity.ai/";
let picked = "pplx";
const copied = [], fetched = [], selectors = [], replaced = [];
let aborted = 0;
const net = cfg.net || mode;                       // 通信の様子(既定は mode と同じ名前)
const sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
// ページに在る、その展示の「?」(cfg.pageButton のとき、document.querySelector がこれを返す)
const pageBtn = (function () {
  const attrs = {"data-ask": cfg.id, "title": "TIP: x", "aria-label": "TIP: x: " + cfg.label};
  const b = {getAttribute: function (k) { return attrs[k] === undefined ? null : attrs[k]; }, focused: 0, scrolled: [], clicks: 0,
             focus: function () { b.focused += 1; }, scrollIntoView: function (o) { b.scrolled.push(o); },
             click: function () { b.clicks += 1; docListeners.click({target: b}); },
             closest: function (sel) { return sel === "button.vq" ? b : null; }};
  return b;
})();
globalThis.document = {getElementById: function (i) { return els[i] || null; }, createElement: function () { return el("tmp"); },
                       addEventListener: function (t, f) { docListeners[t] = f; },
                       querySelector: function (sel) { selectors.push(sel); return cfg.pageButton ? pageBtn : null; },
                       body: {appendChild() {}, removeChild() {}}, execCommand: function () { return false; }};
Object.defineProperty(globalThis, "navigator", {configurable: true, writable: true,
  value: {clipboard: {writeText: function (s) { copied.push(s); return Promise.resolve(); }}}});
globalThis.fetch = function (url, opts) {
  fetched.push(url);
  if (net === "never") {             // 応答が来ない(会場の無線が詰まった)。打ち切りの合図だけ数える
    if (opts && opts.signal) { opts.signal.addEventListener("abort", function () { aborted += 1; }); }
    return new Promise(function () {});
  }
  if (net === "fetch-fails") { return Promise.reject(new Error("offline")); }
  const missing = {ok: false, text() { return Promise.resolve("<html>404</html>"); }};
  if (net === "not-found") { return Promise.resolve(missing); }
  const body = url.indexOf("capabilities.") >= 0 ? cfg.index : (url.indexOf("zzz_other") >= 0 ? "OTHER-NOTE\n---\nfoot" : cfg.note);
  // zzz_gone: 台帳に無い id(取り下げた展示・書き間違い・誰かが作ったリンク)。サーバーは 404 を返す
  const res = url.indexOf("zzz_gone") >= 0 ? missing : {ok: true, text() { return Promise.resolve(body); }};
  if (net.indexOf("slow") !== 0) { return Promise.resolve(res); }
  return new Promise(function (r) { setTimeout(function () { r(res); }, url.indexOf("zzz_") >= 0 ? 80 : 40); });
};
// ...?ask=<id> つきで開いたとき。アドレスの書き換え(history.replaceState)は、渡された行き先だけを記録する
globalThis.location = {search: cfg.search || "", pathname: "/view2026/more.html", hash: cfg.hash || ""};
globalThis.history = {state: null, replaceState: function (state, title, url) { replaced.push(url); }};
new Function(script)();
const tick = function () { return new Promise(function (r) { setTimeout(r, 5); }); };
async function clickLink(href, mods, bare) {
  // 「?」をリンクで書いた所(トップページの PoC のリストなど)。題はリンクの名前(aria-label)から説明文(title)を除いて取る
  // bare: 名前の取れないリンク(記事などに手で書かれた ...?ask=<id>)
  const attrs = {href: href, title: "TIP", "aria-label": bare ? "nameless" : "TIP: LINKED"};
  const a = {getAttribute: function (k) { return attrs[k] === undefined ? null : attrs[k]; }, focused: 0,
             focus: function () { a.focused += 1; },
             closest: function (sel) { return sel === "a[href]" ? a : null; }};
  let prevented = false;
  docListeners.click(Object.assign({target: a, preventDefault() { prevented = true; }}, mods || {}));
  await tick();
  return {prevented: prevented, a: a};
}
async function click(id) {
  let prevented = false;
  els[id].listeners.click.call(els[id], {preventDefault() { prevented = true; }});
  await tick();
  return prevented;
}
async function ask(id, title, tile) {
  const card = {querySelector: function (sel) { return sel === ".vh a" ? {textContent: title} : null; }};
  // tile: カードの外のボタン(一覧のタイル・動画)。題はボタンの名前(aria-label)から、説明文(title)を除いて取る
  const attrs = tile ? {"data-ask": id, "title": "TIP: x", "aria-label": tile === "bare" ? "nameless" : "TIP: x: " + title} : {"data-ask": id};
  const btn = {getAttribute: function (k) { return attrs[k] === undefined ? null : attrs[k]; }, focused: 0,
               focus: function () { btn.focused += 1; },
               closest: function (sel) { return sel === "button.vq" ? btn : (sel === ".vc" && !tile ? card : null); }};
  docListeners.click({target: btn});
  await tick();
  return btn;
}
function state() {
  return {open: els["vask"].open, pocHidden: els["vask-poc"].hidden, leadHidden: els["vask-lead"].hidden,
          name: els["vask-poc-name"].textContent, ph: els["vask-q"].attrs.placeholder};
}
(async function () {
  const out = {};
  if (mode === "slow") {
    await ask("zzz_other", "OTHER");               // 別の展示を押し、応答(80 ms 後)が届く前に…
    await ask(cfg.id, cfg.label);                  // …目当ての展示を押す(応答は 40 ms 後)
    out.waitPrevented = await click("vask-go");    // まだ読み込み中
    out.waitMsg = els["vask-msg"].textContent; out.waitHref = els["vask-go"].href; out.waitCopied = copied.length;
    await new Promise(function (r) { setTimeout(r, 160); });
    out.afterMsg = els["vask-msg"].textContent;
    await click("vask-go");
    out.slowHref = els["vask-go"].href; out.slowCopied = copied[copied.length - 1];
    process.stdout.write(JSON.stringify(out));
    return;
  }
  if (mode === "deep") {
    out.early = state();                           // 開いた直後(説明はまだ届いていない)
    await sleep(cfg.settle || 10);
    out.deep = state(); out.fetched = fetched.slice(); out.msg = els["vask-msg"].textContent;
    out.replaced = replaced.slice(); out.selectors = selectors.slice();
    out.button = {scrolled: pageBtn.scrolled.slice(), clicks: pageBtn.clicks};
    out.goPrevented = await click("vask-go");      // 質問は空のまま
    out.deepHref = els["vask-go"].href; out.goMsg = els["vask-msg"].textContent;
    els["vask-q"].value = "general";
    await click("vask-go");
    out.typedHref = els["vask-go"].href; out.typedCopied = copied[copied.length - 1];
    process.stdout.write(JSON.stringify(out));
    return;
  }
  if (mode === "slow-link") {
    // 題の分からない開き方(名前の取れないリンク。cfg.search が在れば 1 つ目は ...?ask=zzz_other つきで開いたページ)を、
    // 説明が届く前に続けて 3 つ: 別の展示(応答は 80 ms 後)→ 台帳に無い id(80 ms 後に 404)→ 目当ての展示(40 ms 後)
    const site = "https://furuse.work/view2026/more.html";
    if (!cfg.search) { await clickLink(site + "?ask=zzz_other", null, true); }
    out.first = state();
    await clickLink(site + "?ask=zzz_gone", null, true);
    await clickLink(site + "?ask=" + cfg.id, null, true);
    out.loading = state();
    out.waitPrevented = await click("vask-go");    // まだ読み込み中
    out.waitMsg = els["vask-msg"].textContent; out.waitCopied = copied.length;
    await sleep(200);                              // 前の 2 つの応答が、後から届く
    out.after = state(); out.afterMsg = els["vask-msg"].textContent;
    await click("vask-go");
    out.href = els["vask-go"].href; out.copied = copied[copied.length - 1]; out.fetched = fetched.slice();
    process.stdout.write(JSON.stringify(out));
    return;
  }
  if (mode === "link") {
    const site = "https://furuse.work/view2026/more.html";
    const plain = await clickLink(site + "#a-" + cfg.id);                 // ask の付かないリンクには触らない
    out.plain = {prevented: plain.prevented, state: state(), fetched: fetched.slice()};
    const bad = await clickLink(site + "?ask=../x");                       // 台帳の id の形でない
    out.bad = {prevented: bad.prevented, state: state(), fetched: fetched.slice()};
    const other = await clickLink(site + "?task=" + cfg.id);               // 似た名前の別の引数
    out.other = {prevented: other.prevented, fetched: fetched.slice()};
    const held = await clickLink(site + "?ask=" + cfg.id, {ctrlKey: true}); // 新しいタブで開く操作は邪魔しない
    out.held = {prevented: held.prevented, state: state(), fetched: fetched.slice()};
    out.mods = {};                                 // Ctrl のほかの「別の所で開く」操作: Cmd・Shift・Alt・中ボタン
    for (const m of [{metaKey: true}, {shiftKey: true}, {altKey: true}, {button: 1}]) {
      const r = await clickLink(site + "?ask=" + cfg.id, m);
      out.mods[Object.keys(m)[0]] = {prevented: r.prevented, state: state(), fetched: fetched.slice()};
    }
    out.refused = {};                              // 欄が開かない id のリンクは、ほかのリンクと同じく素通し
    for (const id of ["a".repeat(65), "capabilities"]) {
      const r = await clickLink(site + "?ask=" + id);
      out.refused[id] = {prevented: r.prevented, state: state(), fetched: fetched.slice()};
    }
    const hit = await clickLink(site + "?ask=" + cfg.id + "#x");
    out.hit = {prevented: hit.prevented, state: state(), fetched: fetched.slice()};
    docListeners.keydown({key: "Escape"});
    out.hitEsc = {open: els["vask"].open, back: hit.a.focused};
    const general = await clickLink("https://furuse.work/?ask");
    out.general = {prevented: general.prevented, state: state(), fetched: fetched.slice()};
    const waiting = clickLink(site + "?ask=" + cfg.id, null, true);          // 名前の取れないリンク
    out.bareEarly = state();                                                  // 説明が届く前
    await waiting;
    out.bare = state();
    fetched.length = 0;
    const gone = await clickLink(site + "?ask=zzz_gone", null, true);        // 名前が取れず、説明も無い
    out.gone = {prevented: gone.prevented, state: state(), msg: els["vask-msg"].textContent, fetched: fetched.slice()};
    fetched.length = 0;
    const named = await clickLink(site + "?ask=zzz_gone");                   // 名前の分かっているリンクで、説明が無い
    out.namedGone = {state: state(), msg: els["vask-msg"].textContent, fetched: fetched.slice()};
    await click("vask-go");
    out.namedGoneMsg = els["vask-msg"].textContent; out.namedGoneCopied = copied[copied.length - 1];
    process.stdout.write(JSON.stringify(out));
    return;
  }
  if (mode === "never") {
    await ask(cfg.id, cfg.label);
    out.earlyPrevented = await click("vask-go"); out.earlyMsg = els["vask-msg"].textContent;
    await new Promise(function (r) { setTimeout(r, 400); });
    out.latePrevented = await click("vask-go"); out.lateMsg = els["vask-msg"].textContent;
    out.lateHref = els["vask-go"].href; out.lateCopied = copied[copied.length - 1]; out.aborted = aborted;
    process.stdout.write(JSON.stringify(out));
    return;
  }
  if (mode === "tile") {
    const first = await ask(cfg.id, cfg.label, "tile");
    docListeners.keydown({key: "Tab"});                       // Esc でなければ何もしない
    out.afterTab = {open: els["vask"].open, back: first.focused};
    docListeners.keydown({key: "Escape"});                    // 閉じて、押した「?」へ戻る
    out.afterEsc = {open: els["vask"].open, back: first.focused};
    docListeners.keydown({key: "Escape"});                    // 閉じているときは何もしない
    out.afterEsc2 = {back: first.focused};
    fetched.length = 0;
    await ask(cfg.id, cfg.label, "tile");
    out.tile = state(); out.fetched = fetched.slice();
    await click("vask-go");
    out.tileHref = els["vask-go"].href;
    fetched.length = 0;
    const loading = ask(cfg.id, cfg.label, "bare");           // 名前の取れないボタン
    out.bareEarly = els["vask-poc-name"].textContent;         // 説明が届く前
    await loading;
    out.bare = state(); out.bareFetched = fetched.slice();
    await ask(cfg.id, "\u0915".repeat(400), "tile");
    await click("vask-go");
    out.longLabelHref = els["vask-go"].href; out.longLabelCopied = copied[copied.length - 1];
    process.stdout.write(JSON.stringify(out));
    return;
  }
  docListeners.click({target: {closest: function () { return null; }}});         // 「?」でない所を押しても何も起きない
  await ask("../secret", "x");                                                      // 台帳の id の形でなければ読みに行かない
  out.afterBadId = state(); out.fetchedAfterBadId = fetched.slice();
  await ask(cfg.id, "  " + cfg.label + " \n ");
  out.afterAsk = state(); out.fetched = fetched.slice();
  out.emptyPrevented = await click("vask-go");                                    // 質問は空のまま
  out.emptyHref = els["vask-go"].href;
  out.emptyCopied = copied.slice();
  out.emptyMsg = els["vask-msg"].textContent;
  els["vask-q"].value = "{note} {label} {url} $& <b>x</b>";
  picked = "gpt";
  await click("vask-go");
  out.hostileHref = els["vask-go"].href;
  picked = "claude";
  els["vask-q"].value = "検".repeat(300);
  await click("vask-go");
  out.longHref = els["vask-go"].href;
  await click("vask-copy");
  out.longCopied = copied[copied.length - 1];
  await click("vask-poc-x");
  out.afterClear = state();
  els["vask-q"].value = " ";
  picked = "pplx";
  out.clearedEmptyPrevented = await click("vask-go");
  out.clearedMsg = els["vask-msg"].textContent;
  els["vask-q"].value = "general";
  await click("vask-go");
  out.generalHref = els["vask-go"].href;
  out.generalCopied = copied[copied.length - 1];
  out.fetchedAll = fetched.slice();
  process.stdout.write(JSON.stringify(out));
})();
"""


def _longest(lang: str) -> tuple[dict, str]:
    public = _public()
    e = max(public["exhibits"], key=lambda x: len(gen.ask_note(public, x, lang)))
    return e, gen.ask_note(public, e, lang)


def _node() -> str:
    """Node の実行ファイル。手元に無ければ skip、GitHub Actions の上で無ければ失敗にする。
    どこでも skip にすると、欄のスクリプトを動かす試験が 1 本も走らないまま緑になる(2026-11-30 の独立レビュー:
    PATH から node を外して CI=1 で回すと 42 passed, 18 skipped。workflow に setup-node は無く、ubuntu-latest に
    入っている物に頼っている)。"""
    node = shutil.which("node")
    if node is None:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("node が無い: GitHub Actions では、欄のスクリプトを動かす試験を skip にしない(workflow に setup-node を足すこと)")
        pytest.skip("node が無い(手元だけ skip。GitHub Actions では失敗にする)")
    return node


def test_a_missing_node_fails_on_github_actions_and_skips_only_at_home(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(pytest.fail.Exception, match="setup-node"):
        _node()
    monkeypatch.delenv("GITHUB_ACTIONS")
    with pytest.raises(pytest.skip.Exception):
        _node()


def _drive(tmp_path, lang: str, mode: str, wait_ms: int | None = None, search: str | None = None,
           extra: dict | None = None) -> tuple[dict, dict]:
    node = _node()
    e, note = _longest(gen.ask_note_lang(lang))
    cfg = {"prompt": gen.ask_prompt(lang), "pocPrompt": gen.ask_poc_prompt(lang), "pocQ": gen.ASK_POC_TEXT[lang]["q"],
           "pocNone": gen.ASK_POC_TEXT[lang]["none"], "note": note, "id": e["id"], "label": e["label"][lang],
           "index": gen.ask_capability_index(gen.ask_note_lang(lang)),
           "search": "" if search is None else search.replace("{id}", e["id"])}
    cfg.update(extra or {})              # net = 通信の様子 / settle = 待つ時間 / hash / pageButton(台の冒頭を参照)
    script = _script(lang)
    if wait_ms is not None:              # 打ち切りを待つ試験だけ、待ち時間を短くして動かす
        slow = "var WAIT_MS = %d;" % gen.ASK_NOTE_TIMEOUT_MS
        assert script.count(slow) == 1, "待ち時間の定数が見つからない"
        script = script.replace(slow, "var WAIT_MS = %d;" % wait_ms)
    (tmp_path / "ask.js").write_text(script, encoding="utf-8")
    (tmp_path / "cfg.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "run.js").write_text(_NODE, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "run.js"), str(tmp_path / "ask.js"), str(tmp_path / "cfg.json"), mode],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1200:]
    return cfg, json.loads(r.stdout)


def _sent(href: str, head: str) -> str:
    assert href.startswith(head), href[:90]
    return urllib.parse.unquote(href[len(head):])


@pytest.mark.parametrize("lang", ["ja", "en", "hi"])
def test_pressing_the_button_asks_about_that_exhibit_with_its_verified_description(tmp_path, lang):
    """いちばん長い説明の展示で、欄のスクリプトを Node で実際に動かす。"""
    cfg, out = _drive(tmp_path, lang, "ok")
    note_lang = gen.ask_note_lang(lang)
    body = cfg["note"].split("\n---\n")[0].strip()
    url = "https://furuse.work/view2026/ask/%s.%s.txt" % (cfg["id"], note_lang)
    rel = ("" if lang == "ja" else "../") + "ask/%s.%s.txt" % (cfg["id"], note_lang)
    # 台帳の id の形でないものは読みに行かず、欄も開かない
    assert out["fetchedAfterBadId"] == [] and out["afterBadId"]["open"] is False and out["afterBadId"]["pocHidden"] is True, out
    # 押した展示が選ばれた状態で欄が開く。読みに行くのはその展示のテキスト 1 枚だけ
    assert out["fetched"] == [rel], out["fetched"]
    assert out["afterAsk"] == {"open": True, "pocHidden": False, "leadHidden": True, "name": cfg["label"], "ph": "POC-PH"}, out
    # 質問が空でも聞ける(概要を聞く)。URL には入る分だけ、コピーには説明の全文
    assert out["emptyPrevented"] is False
    sent = _sent(out["emptyHref"], "https://www.perplexity.ai/search?q=")
    assert len(out["emptyHref"]) < 6000, len(out["emptyHref"])
    assert "「%s」" % cfg["label"] in sent or '"%s"' % cfg["label"] in sent, sent[:200]
    assert cfg["pocQ"] in sent and url in sent and "furuse-kazufumi/fullseye" in sent
    assert "{" not in sent.replace(body, ""), "埋め残しの印がある"
    a, b = sent.index("\n---\n") + 5, sent.rindex("\n---\n")
    pasted = sent[a:b]
    assert len(pasted) > 150, "URL に説明がほとんど載っていない: %d 字" % len(pasted)
    if pasted != body:
        # 切るなら先頭から、文の切れ目で。切れたことを相談文に書く(否定や数字の途中で切れると意味が変わる)
        assert pasted.endswith("\nCUT-HERE"), pasted[-60:]
        part = pasted[:-len("\nCUT-HERE")]
        assert body.startswith(part) and len(part) < len(body), "途中を抜いている"
        assert part.endswith(("。", ".")) or body[len(part)] == "\n", "文の途中で切れている: %r" % part[-30:]
    assert out["emptyMsg"] == "COPIED", out["emptyMsg"]
    full = out["emptyCopied"][-1]
    assert body in full and cfg["pocQ"] in full and url in full, "コピーする相談文に説明の全文が無い"
    assert "\n---\n" + body + "\n---\n" in full
    # 書いた文の中の印({note} など)や $& は文字のまま。説明や題に置き換わらない
    hostile = _sent(out["hostileHref"], "https://chatgpt.com/?q=")
    assert "{note} {label} {url} $& <b>x</b>" in hostile and len(out["hostileHref"]) < 6000
    # 長い質問でも URL は上限の内。質問は切っても残り、説明のほうを縮める
    long_sent = _sent(out["longHref"], "https://claude.ai/new?q=")
    assert len(out["longHref"]) < 6000, len(out["longHref"])
    n = gen.ASK_POC_URL_QUESTION_MAX          # 展示の相談では、URL に載せる質問をさらに短くする
    assert "検" * n + "…" in long_sent and "検" * (n + 1) not in long_sent
    assert "検" * 300 in out["longCopied"] and body in out["longCopied"]
    # × で展示の指定を外すと、元の相談(課題が要る)に戻る
    assert out["afterClear"] == {"open": True, "pocHidden": True, "leadHidden": False, "name": "", "ph": "PH"}, out
    assert out["clearedEmptyPrevented"] is True and out["clearedMsg"] == "EMPTY"
    general = _sent(out["generalHref"], "https://www.perplexity.ai/search?q=")
    assert "general" in general and cfg["label"] not in general and "/view2026/ask/" not in general
    # 課題からの相談: 展示の指定を外したら索引の写しを読みに行き、コピーする相談文に貼る(URL には載せない)
    rel_index = ("" if lang == "ja" else "../") + "ask/capabilities.%s.txt" % note_lang
    assert out["fetchedAll"] == [rel, rel_index], out["fetchedAll"]
    assert "INDEX-INTRO" not in general and len(out["generalHref"]) < 6000
    assert general.endswith(gen.ASK_ROBUST_TEXT[lang]["noread"]), "URL の相談文は、読めなければ読めないと答えさせる"
    index = cfg["index"].strip()
    assert out["generalCopied"] == general + "\n\nINDEX-INTRO\n" + index, "コピーする相談文に索引の写しが無い"


@pytest.mark.parametrize("mode", ["fetch-fails", "not-found"])
def test_without_the_description_the_question_still_points_at_it(tmp_path, mode):
    """説明のテキストが読めなくても(圏外・404)、相談文は展示の題とテキストの URL を持つ。404 の本文は貼らない。"""
    cfg, out = _drive(tmp_path, "ja", mode)
    sent = _sent(out["emptyHref"], "https://www.perplexity.ai/search?q=")
    url = "https://furuse.work/view2026/ask/%s.ja.txt" % cfg["id"]
    assert out["afterAsk"]["open"] is True and out["afterAsk"]["name"] == cfg["label"]
    assert cfg["label"] in sent and url in sent and cfg["pocNone"] in sent
    assert "404" not in sent and cfg["note"][:40] not in sent
    assert out["emptyMsg"] == "NONOTE", "説明を読めなかったのに「コピーしました」とだけ出る: %r" % out["emptyMsg"]
    # 索引の写しも読めなければ、貼らない(404 の本文を貼らない)。相談文そのものは作れる
    assert "INDEX-INTRO" not in out["generalCopied"] and "404" not in out["generalCopied"]
    assert "general" in out["generalCopied"] and out["generalCopied"].endswith(gen.ASK_ROBUST_TEXT["ja"]["noread"])



def test_pressing_before_the_description_arrives_waits_and_never_mixes_exhibits(tmp_path):
    """説明のテキストが届く前に押しても、説明の無い相談文を渡さない。前に押した展示の説明が、後から届いても混ざらない
    (2026-11-29 の独立レビュー: どちらも、壊しても試験が緑のままだった)。"""
    cfg, out = _drive(tmp_path, "ja", "slow")
    body = cfg["note"].split("\n---\n")[0].strip()
    assert out["waitPrevented"] is True and out["waitMsg"] == "WAIT" and out["waitCopied"] == 0, out
    assert out["waitHref"] == "https://www.perplexity.ai/", "読み込み中なのに質問つきのリンクが出来ている"
    assert out["afterMsg"] == "", "読み込みが済んだら「読み込んでいます」を消す"
    sent = _sent(out["slowHref"], "https://www.perplexity.ai/search?q=")
    assert cfg["label"] in sent and body[:60] in sent and "OTHER" not in sent, sent[:300]
    assert body in out["slowCopied"] and "OTHER-NOTE" not in out["slowCopied"]


def test_a_link_written_as_question_mark_opens_the_box_in_place(tmp_path):
    """「?」をリンクで書いた所(トップページの PoC のリスト。スクリプトの動かない GitHub・PyPI でも使える形)。
    公開サイトの中では、ページを移らずその場で欄を開く。ask の付かないリンク・台帳の id の形でない物には触らない。"""
    cfg, out = _drive(tmp_path, "ja", "link")
    closed = {"open": False, "pocHidden": True, "leadHidden": False, "name": "", "ph": "PH"}
    rel = "ask/%s.ja.txt" % cfg["id"]
    assert out["plain"] == {"prevented": False, "state": closed, "fetched": []}, out["plain"]
    assert out["bad"] == {"prevented": False, "state": closed, "fetched": []}, out["bad"]
    assert out["other"] == {"prevented": False, "fetched": []}, out["other"]
    assert out["held"] == {"prevented": False, "state": closed, "fetched": []}, "Ctrl を押しながらの操作を横取りしている"
    # Cmd(macOS の新しいタブ)・Shift(新しいウィンドウ)・Alt(保存)・中ボタンも横取りしない
    assert sorted(out["mods"]) == ["altKey", "button", "metaKey", "shiftKey"], sorted(out["mods"])
    for key in ("metaKey", "shiftKey", "altKey", "button"):
        assert out["mods"][key] == {"prevented": False, "state": closed, "fetched": []}, "%s つきの操作を横取りしている" % key
    # 欄が開かない id(65 字・索引の写しの名前)のリンクは、ほかのリンクと同じく素通し(押しても何も起きないリンクにしない)
    assert sorted(out["refused"]) == ["a" * 65, "capabilities"], sorted(out["refused"])
    for bad in ("a" * 65, "capabilities"):
        assert out["refused"][bad] == {"prevented": False, "state": closed, "fetched": []}, bad
    assert out["hit"]["prevented"] is True and out["hit"]["fetched"] == [rel], out["hit"]
    assert out["hit"]["state"] == {"open": True, "pocHidden": False, "leadHidden": True, "name": "LINKED", "ph": "POC-PH"}
    assert out["hitEsc"] == {"open": False, "back": 1}, "Esc のあと、押したリンクへ戻らない"
    # ask だけのリンク(課題からの相談): 展示を選ばずに欄を開き、索引の写しを読みに行く
    assert out["general"]["prevented"] is True and out["general"]["fetched"] == [rel, "ask/capabilities.ja.txt"]
    assert out["general"]["state"] == _GENERAL
    # 名前の取れないリンク: 説明が届くまで題は空(id を題として出さない)。届いたら説明の 1 行目
    assert out["bareEarly"] == _WAITING, out["bareEarly"]
    assert out["bare"] == dict(_WAITING, name=cfg["label"]), out["bare"]
    # 名前が取れず、説明も無い(台帳に無い id): 展示の指定を外して課題からの相談に戻し、知らせを出す
    assert out["gone"] == {"prevented": True, "state": _GENERAL, "msg": "UNKNOWN", "fetched": ["ask/zzz_gone.ja.txt"]}, out["gone"]
    # 名前の分かっているリンク(ページの中のリスト)は、説明が読めなくても従来どおり: 題と URL つきの相談文に落ちる
    assert out["namedGone"] == {"state": dict(_WAITING, name="LINKED"), "msg": "", "fetched": ["ask/zzz_gone.ja.txt"]}, out["namedGone"]
    assert out["namedGoneMsg"] == "NONOTE" and "「LINKED」" in out["namedGoneCopied"], out["namedGoneMsg"]
    assert "https://furuse.work/view2026/ask/zzz_gone.ja.txt" in out["namedGoneCopied"] and cfg["pocNone"] in out["namedGoneCopied"]


@pytest.mark.parametrize("search, opened", [("?ask={id}", "poc"), ("?x=1&ask={id}&y=2", "poc"), ("?ask", "general"),
                                            ("?ask=", "general"), ("?ask=../x", None), ("?asking={id}", None),
                                            ("?task={id}", None), ("", None)])
def test_a_page_opened_with_ask_in_its_address_opens_the_box(tmp_path, search, opened):
    """スクリプトの動かない場所(GitHub・PyPI・記事)の「?」は、公開サイトの ...?ask=<id> へのリンク。
    開いたページの欄が、その展示を選んだ状態で開く。題は説明のテキストの 1 行目(ページにその展示のボタンが無くても分かる)。"""
    cfg, out = _drive(tmp_path, "ja", "deep", search=search)
    rel = "ask/%s.ja.txt" % cfg["id"]
    if opened == "poc":
        assert out["fetched"] == [rel], out["fetched"]
        # 説明が届くまで、題は空(アドレスの id を題として出さない)
        assert out["early"] == _WAITING, out["early"]
        # ページにその展示のボタンが在るかを、その id の「?」だけを指すセレクタで探す(無ければ id だけで開く)
        assert out["selectors"] == ['button.vq[data-ask="%s"]' % cfg["id"]], out["selectors"]
        assert out["button"] == {"scrolled": [], "clicks": 0}, out["button"]
        assert out["deep"] == {"open": True, "pocHidden": False, "leadHidden": True, "name": cfg["label"], "ph": "POC-PH"}, out["deep"]
        assert cfg["note"].split("\n")[0] == cfg["label"], "説明の 1 行目は展示の題(欄に出す題をここから取る)"
        sent = _sent(out["deepHref"], "https://www.perplexity.ai/search?q=")
        assert "「%s」" % cfg["label"] in sent and "https://furuse.work/view2026/ask/%s.ja.txt" % cfg["id"] in sent
    elif opened == "general":
        assert out["fetched"] == ["ask/capabilities.ja.txt"], out["fetched"]
        assert out["deep"] == {"open": True, "pocHidden": True, "leadHidden": False, "name": "", "ph": "PH"}, out["deep"]
    else:
        assert out["fetched"] == [] and out["deep"]["open"] is False, (search, out["deep"])


#: 欄の様子(台の state())。_WAITING = 展示を選んだ形で開いているが、題はまだ空 / _GENERAL = 課題からの相談 / _CLOSED = 閉じたまま
_WAITING = {"open": True, "pocHidden": False, "leadHidden": True, "name": "", "ph": "POC-PH"}
_GENERAL = {"open": True, "pocHidden": True, "leadHidden": False, "name": "", "ph": "PH"}
_CLOSED = {"open": False, "pocHidden": True, "leadHidden": False, "name": "", "ph": "PH"}


@pytest.mark.parametrize("net", ["ok", "fetch-fails", "never"])
def test_an_id_without_a_description_is_never_shown_as_a_title_and_falls_back_to_the_general_question(tmp_path, net):
    """``...?ask=<id>`` の id に説明が無い(台帳に無い id に 404・圏外・応答なし)。id を題として出さず、展示の指定を外して
    課題からの相談に戻し、知らせを出す。作られる相談文に id も、説明の URL も入らない(2026-11-30 の独立レビュー:
    ``?ask=zzz_nope`` で太字の題が zzz_nope になり、実在しない展示と 404 の URL を AI に渡す相談文が出来ていた)。"""
    gone = net == "ok"                   # ok: 台帳に無い id(台は 404 を返す)。ほかは実在の id で、通信が失敗する
    cfg, out = _drive(tmp_path, "ja", "deep", wait_ms=120 if net == "never" else None,
                      search="?ask=zzz_gone" if gone else "?ask={id}",
                      extra={"net": net, "settle": 400 if net == "never" else 10})
    pid = "zzz_gone" if gone else cfg["id"]
    assert out["early"] == _WAITING, "説明が届く前から題が出ている: %r" % out["early"]
    assert out["deep"] == _GENERAL, out["deep"]
    assert out["msg"] == "UNKNOWN", out["msg"]
    assert out["fetched"] == ["ask/%s.ja.txt" % pid, "ask/capabilities.ja.txt"], out["fetched"]
    # 課題が空なら相談文を作らない(展示の相談のように、空のまま概要を聞きに行かない)
    assert out["goPrevented"] is True and out["goMsg"] == "EMPTY" and out["deepHref"] == "https://www.perplexity.ai/", out
    sent = _sent(out["typedHref"], "https://www.perplexity.ai/search?q=")
    assert sent.startswith(cfg["prompt"].split("{q}")[0]) and "general" in sent, "課題からの相談文になっていない: %s" % sent[:160]
    for text in (sent, out["typedCopied"]):
        assert pid not in text and "/view2026/ask/" not in text and "<html>" not in text, text[:300]
    assert "「」" not in sent and cfg["pocNone"] not in sent, "展示の相談文のひな形が残っている"


@pytest.mark.parametrize("pid, opens", [("a" * 64, True), ("a" * 65, False), ("capabilities", False)])
def test_an_id_is_at_most_64_characters_and_never_the_name_of_the_index_copy(tmp_path, pid, opens):
    """長さの上限が無いと、任意の長い文が公式の欄に出せる(3000 字が通っていた)。索引の写し ``capabilities`` は展示でない
    (写し 2 万字が「展示の説明」として相談文に入っていた)。どちらも、何も開かず、アドレスにも触らない。"""
    assert gen.ASK_INDEX_NAME == "capabilities"
    cfg, out = _drive(tmp_path, "ja", "deep", search="?ask=" + pid)
    if opens:
        assert out["fetched"] == ["ask/%s.ja.txt" % pid] and out["deep"] == dict(_WAITING, name=cfg["label"]), out["deep"]
        assert out["replaced"] == ["/view2026/more.html"], out["replaced"]
    else:
        assert out["early"] == _CLOSED and out["deep"] == _CLOSED, out["deep"]
        assert out["fetched"] == [] and out["replaced"] == [] and out["selectors"] == [], out


@pytest.mark.parametrize("search, fragment, address", [
    ("?ask={id}", "", "/view2026/more.html"),
    ("?ask={id}", "#d-x", "/view2026/more.html#d-x"),
    ("?x=1&ask={id}&y=2", "#d-x", "/view2026/more.html?x=1&y=2#d-x"),
    ("?ask&lang=en", "", "/view2026/more.html?lang=en"),
    ("?ask=", "#d-x", "/view2026/more.html#d-x"),
    ("?task={id}", "#d-x", None), ("?asking=1", "", None), ("?ask=../x", "", None), ("", "#d-x", None)])
def test_the_ask_parameter_leaves_the_address_once_it_is_handled(tmp_path, search, fragment, address):
    """``?ask=`` を処理したら、アドレスから ask の引数だけを消す(ほかの引数と # は残す)。残すと、再読み込みのたびに欄が開き、
    × で外した展示も戻る。ask が無い・形が違うアドレスには触らない。"""
    _cfg, out = _drive(tmp_path, "ja", "deep", search=search, extra={"hash": fragment})
    assert out["replaced"] == ([] if address is None else [address]), out["replaced"]
    assert out["deep"]["open"] is (address is not None), out["deep"]


def test_a_deep_link_presses_the_button_of_that_exhibit_when_the_page_has_one(tmp_path):
    """おまけページにはどの展示の「?」も在る。``...?ask=<id>`` で開いたら、**その展示の**ボタンまで動いて、それを押す
    (2026-11-30 の独立レビュー: 別の展示のボタンを押す・動かない、に壊しても緑だった。台に querySelector が無かった)。"""
    cfg, out = _drive(tmp_path, "ja", "deep", search="?ask={id}", extra={"pageButton": True})
    assert out["selectors"] == ['button.vq[data-ask="%s"]' % cfg["id"]], out["selectors"]
    assert out["button"] == {"scrolled": [{"block": "center"}], "clicks": 1}, out["button"]
    assert out["fetched"] == ["ask/%s.ja.txt" % cfg["id"]], "同じ説明を 2 回読みに行っている: %s" % out["fetched"]
    # 題はボタンの名前から取れるので、説明が届く前から出ている
    assert out["early"] == dict(_WAITING, name=cfg["label"]) == out["deep"], out["early"]
    assert out["replaced"] == ["/view2026/more.html"], out["replaced"]


@pytest.mark.parametrize("search", [None, "?ask=zzz_other"])
def test_openings_without_a_name_in_a_row_never_mix_titles_or_descriptions(tmp_path, search):
    """題の分からない開き方(名前の取れないリンク・``...?ask=<id>`` つきで開いたページ)を、説明が届く前に続けて押す。
    前の展示の説明が後から届いても、題にも相談文にも混ざらない。前の id に説明が無かったと後から分かっても、
    いま選んでいる展示を外さない(2026-11-30 の独立レビュー: 題が A・相談文が B になる壊し方が緑のまま通った)。"""
    cfg, out = _drive(tmp_path, "ja", "slow-link", search=search)
    body = cfg["note"].split("\n---\n")[0].strip()
    assert out["first"] == _WAITING and out["loading"] == _WAITING, (out["first"], out["loading"])
    assert out["waitPrevented"] is True and out["waitMsg"] == "WAIT" and out["waitCopied"] == 0, out
    assert out["after"] == dict(_WAITING, name=cfg["label"]), out["after"]
    assert out["afterMsg"] == "", "前の id の知らせが、いまの展示に出ている: %r" % out["afterMsg"]
    sent = _sent(out["href"], "https://www.perplexity.ai/search?q=")
    assert "「%s」" % cfg["label"] in sent and body[:60] in sent and "OTHER" not in sent, sent[:300]
    assert body in out["copied"] and "OTHER-NOTE" not in out["copied"]
    assert out["fetched"] == ["ask/zzz_other.ja.txt", "ask/zzz_gone.ja.txt", "ask/%s.ja.txt" % cfg["id"]], out["fetched"]


def test_a_stalled_download_gives_up_and_the_question_still_goes(tmp_path):
    """説明のテキストの応答が来ないとき(失敗でも成功でもない)、待ち時間で打ち切って、説明なしの相談文に切り替える
    (2026-11-29 の独立レビュー: 打ち切りが無く、「読み込んでいます」のまま相談もコピーもできなかった)。"""
    assert 2000 <= gen.ASK_NOTE_TIMEOUT_MS <= 10000
    cfg, out = _drive(tmp_path, "ja", "never", wait_ms=120)
    assert out["earlyPrevented"] is True and out["earlyMsg"] == "WAIT", out
    assert out["latePrevented"] is False and out["lateMsg"] == "NONOTE", out
    sent = _sent(out["lateHref"], "https://www.perplexity.ai/search?q=")
    url = "https://furuse.work/view2026/ask/%s.ja.txt" % cfg["id"]
    assert cfg["label"] in sent and url in sent and cfg["pocNone"] in sent
    assert cfg["label"] in out["lateCopied"] and url in out["lateCopied"]
    assert out["aborted"] == 1, "止まった通信を打ち切っていない"


def test_escape_goes_back_to_the_button_that_opened_the_box(tmp_path):
    """Esc で欄を閉じたら、フォーカスは押した「?」へ戻る。欄は文書の末尾に在るので、欄の側へ返すと、キーボードの
    利用者はページの末尾へ飛ばされる(2026-11-29 の独立レビュー: 押したタイルへ戻るのに Shift+Tab が 573 回)。"""
    _cfg, out = _drive(tmp_path, "ja", "tile")
    assert out["afterTab"] == {"open": True, "back": 0}, out["afterTab"]
    assert out["afterEsc"] == {"open": False, "back": 1}, out["afterEsc"]
    assert out["afterEsc2"] == {"back": 1}, "閉じている欄に Esc を押して、フォーカスを動かしている"


def test_a_button_outside_any_card_takes_the_exhibit_name_from_its_own_label(tmp_path):
    """一覧のタイルと動画の「?」はカードの中に無い。題はボタンの名前から取る(取れなければ、説明の 1 行目。
    説明が届くまでは空 —— id は題として出さない。2026-11-30 の独立レビュー: 任意の ``?ask=<文字列>`` が題に出ていた)。"""
    cfg, out = _drive(tmp_path, "ja", "tile")
    assert out["tile"] == {"open": True, "pocHidden": False, "leadHidden": True, "name": cfg["label"], "ph": "POC-PH"}, out
    assert out["fetched"] == ["ask/%s.ja.txt" % cfg["id"]], out["fetched"]
    sent = _sent(out["tileHref"], "https://www.perplexity.ai/search?q=")
    assert "「%s」" % cfg["label"] in sent and "TIP" not in sent, sent[:200]
    # 名前の取れないボタン: 説明が届く前は空(id を出さない)、届いたら説明の 1 行目(展示の題)
    assert out["bareEarly"] == "", "名前の取れないボタンで、説明が届く前に題が出ている: %r" % out["bareEarly"]
    assert out["bareFetched"] == ["ask/%s.ja.txt" % cfg["id"]]
    assert out["bare"]["name"] == cfg["note"].split("\n")[0] == cfg["label"], out["bare"]["name"]
    # 長い題は、質問つきの URL の中でだけ切る(コピーする相談文は全文)
    room = gen.ASK_POC_URL_LABEL_MAX
    long_sent = _sent(out["longLabelHref"], "https://www.perplexity.ai/search?q=")
    kept = re.search("「(क+)…」", long_sent)
    assert kept and len(out["longLabelHref"]) < 6000, long_sent[:120]
    assert 9 * len(kept.group(1)) <= room < 9 * (len(kept.group(1)) + 8), "題を切りすぎか、切り足りない: %d 字" % len(kept.group(1))
    assert kept.group(1) == _url_label("क" * 400)[:-1], "試験の写しと欄のスクリプトで、題の切り方が違う"
    assert "「%s」" % ("क" * 400) in out["longLabelCopied"]
    assert "var POC_L = %d;" % room in _script("ja")


def _url_label(label: str) -> str:
    """質問つきの URL に載せる題(欄のスクリプトと同じ切り方。``safe`` は encodeURIComponent が残す記号)。"""
    def size(s):
        return len(urllib.parse.quote(s, safe="!~*'()"))
    if size(label) <= gen.ASK_POC_URL_LABEL_MAX:
        return label
    while len(label) > 8 and size(label) > gen.ASK_POC_URL_LABEL_MAX:
        label = label[:-8]
    return label + "…"


@pytest.mark.parametrize("lang", LANGS)
def test_question_links_stay_under_the_limit_for_every_exhibit(lang):
    """質問つきの URL は、8 言語・全展示・いちばん長い質問でも 6000 字未満(JavaScript と同じ計算を Python で)。
    2026-11-29 の独立レビュー: ヒンディー語の 2 本が 6,122 字になっていた(試験は 3 言語の 1 本ずつしか見ていなかった)。"""
    public = _public()
    tpl = gen.ask_poc_prompt(lang)
    question = "क" * gen.ASK_POC_URL_QUESTION_MAX + "…"
    longest = max(len(q) for _k, _n, _h, q in gen.ASK_SERVICES)
    worst = 0
    assert len(public["exhibits"]) >= 50
    # 「?」の付く全部: 展示・一覧の PoC・触って見る(題はカードの題)
    asked = _expected_ask_ids(public)
    targets = [(e["id"], e["label"][lang]) for e in public["exhibits"]]
    targets += [(row["id"], row["label"][lang]) for row, _cap in gen.ask_caption_rows(public)]
    for it in public["viewers"]["items"] + public["field_viewers"]["items"]:
        if gen._viewer_ask_id(it, asked):
            targets.append((gen._viewer_ask_id(it, asked), it["title"].get(lang, it["title"]["en"])))
    assert len(targets) >= 300, len(targets)
    cut = sorted({pid for pid, label in targets if _url_label(label) != label})
    # 1 字が 9 バイトになる文字の、220 字の題。ほかの言語・ほかの展示で切られるようになったら、題を短くすること
    assert cut == (["poc_cloth_towel_corners_synth"] if lang == "hi" else []), "題が長すぎて URL で切られる展示が変わった: %s" % cut
    for pid, label in targets:
        fixed = tpl.replace("{label}", _url_label(label)).replace("{q}", question).replace(
            "{url}", "%s%s.%s.txt" % (gen.ASK_NOTE_SITE, pid, gen.ask_note_lang(lang))).replace(
            "{note}", "\n" + gen.ASK_POC_TEXT[lang]["cut"])
        worst = max(worst, longest + len(urllib.parse.quote(fixed, safe="")))
    assert worst < 6000, (lang, worst)

