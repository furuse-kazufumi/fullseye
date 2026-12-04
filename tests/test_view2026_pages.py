# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ViEW2026 案内ページ(論文の QR の行き先)の生成器の門。

★2026-10-11: ページは PoC しか載せておらず、「生成 AI の画像の文字を直す」のような
PoC でない機能(``docs/capabilities/``)は QR の先から辿れなかった(ユーザー指摘)。
ここでは「説明のページが 1 件残らず全言語のページに載る」ことと、検査が**本当に**
漏れを止めること(壊して確かめる)を見る。
"""
from __future__ import annotations

import copy
import html
import importlib.util
import json
import os
import re
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    "gen_view2026_pages", os.path.join(ROOT, "tools", "gen_view2026_pages.py"))
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

#: 翻訳した lead の数値を英語と照合する正規表現。
LEAD_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
#: 小数点を小数コンマへ置き換える言語。
DECIMAL_COMMA_LANGS = ("de", "fr")


def _section(page: str, heading: str, next_heading: str | None = None) -> str:
    """見出しから次の見出しまでを取り出す。 / Slice one section between headings."""
    start = page.index("## " + heading)
    end = page.index("## " + next_heading, start) if next_heading else len(page)
    return page[start:end]


def _lead_numbers(text: str, lang: str) -> Counter:
    """言語ごとの小数記号をそろえた lead の数値 multiset。"""
    tokens = LEAD_NUMBER_RE.findall(text)
    if lang in DECIMAL_COMMA_LANGS:
        tokens = [token.replace(",", ".") for token in tokens]
    return Counter(tokens)


def test_committed_pages_are_current():
    assert G.main(["--check"]) == 0


def test_pages_have_localized_sharing_metadata():
    """共有カードの題・説明・言語・画像は、8言語の生成物に直接入れる。"""
    d = G.load()
    for lang in d["langs"]:
        for text in (G.build(d, lang), G.build_more(d, lang)):
            front = text.split("---", 2)[1]
            title, description = G.PAGE_META[lang]
            assert "lang: " + ({"zh": "zh-CN", "tw": "zh-Hant"}.get(lang, lang)) in front
            assert "description:" in front and "image: /view2026/thumbs/fullseye_intro.jpg" in front
            assert title in front or G.MORE_TEXT[lang]["title"] in front
            assert description in front or G.MORE_TEXT[lang]["intro"] in front


def test_more_pages_show_every_exhibit_image_without_javascript():
    """8 言語のおまけを絵から読める。 / All eight extras pages work visually without JS."""
    source = G.load()
    data = G.public_data(source)
    main_ids = {e["id"] for e in data["exhibits"] if e.get("tier") in G.MAIN_TIERS}
    detail_count = sum(e["id"] in main_ids for e in data["exhibits"])
    rest_count = sum(e["id"] not in main_ids for e in data["exhibits"])
    other_viewers = [it for it in data["viewers"]["items"] if it["id"] not in data["viewers"]["main_ids"]]
    assert len(other_viewers) == 11

    for lang in data["langs"]:
        page = G.build_more(source, lang)
        first_markdown_section = page.index("\n## ")
        assert "<img " in page[:first_markdown_section], "%s: 最初の節より前に絵が無い" % lang
        assert 'class="vtoc"' in page[:first_markdown_section]
        assert "data-src" not in page
        assert "querySelectorAll(\"img[data-src]\")" not in page

        viewers = _section(page, G.MAIN_TEXT[lang]["viewers_more"], G.MAIN_TEXT[lang]["detail_h"])
        assert viewers.count('class="vc vv"') == len(other_viewers)
        assert viewers.count('class="vvi"') == len(other_viewers)
        assert viewers.count("<img ") == len(other_viewers)

        details = _section(page, G.MAIN_TEXT[lang]["detail_h"], data["ui"]["h_caps"][lang])
        listing = _section(page, data["ui"]["h_list"][lang])
        assert details.count('class="vc vmc"') == detail_count
        assert listing.count('class="vc vmc"') == rest_count
        assert details.count('<details markdown="1">') == detail_count
        assert listing.count('<details markdown="1">') == rest_count
        assert details.count('class="vbrief"') == detail_count
        assert listing.count('class="vbrief"') == rest_count
        assert details.count("<img ") >= detail_count
        assert listing.count("<img ") >= rest_count

        gallery_end = first_markdown_section
        gallery = page[:gallery_end]
        groups = re.findall(r'<details class="vall"(?: open)?>(.*?)</details>', gallery, re.DOTALL)
        # 分類は全部開いておく(作者 2026-11-29、全部開いた版を見て: 「画像が多く分かりやすくなってますね」)。
        assert len(groups) >= 10 and gallery.count('<details class="vall" open>') == len(groups)
        n_gallery_images = gallery.count("<img ")
        assert gallery.count('loading="lazy"') == n_gallery_images
        assert gallery.count('width="') >= n_gallery_images
        assert gallery.count('height="') >= n_gallery_images

        # 開いたままでも重くしない: 一覧は小さな静止画だけ(GIF 171 枚・見て回ると 69 MB だった版を置き換えた)。
        # / Open but light: the gallery carries small stills only.
        cells = "".join(groups)
        # 押した先(href)は GIF のことがある。確かめるのは一覧に並ぶ絵のほう。
        assert "<picture" not in cells and "<source" not in cells, lang
        refs = re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', cells)
        assert len(refs) == cells.count("<img"), lang
        assert len(refs) >= 280 and all("thumbs/all/" in ref and ref.endswith(".jpg") for ref in refs), lang
        paths = [(G.more_page_path(lang).parent / html.unescape(ref)).resolve() for ref in refs]
        assert all(path.is_file() for path in paths), [str(x) for x in paths if not x.is_file()][:5]
        sizes = [path.stat().st_size for path in paths]
        assert max(sizes) <= 40_000 and sum(sizes) <= 3_000_000, (max(sizes), sum(sizes))
        if lang == "ja":
            # 単色のタイルを通さない。静止画だけにした日、GIF の陰にあった灰色 1 色の絵(標準偏差 0.6)が見えた。
            import numpy as np
            from PIL import Image
            flat = []
            for path in sorted(set(paths)):
                with Image.open(path) as im:
                    std = float(np.asarray(im.convert("L"), dtype=float).std())
                if std < 8.0:
                    flat.append((path.name, round(std, 2)))
            assert not flat, flat


def test_more_cards_keep_the_visible_copy_short_and_fold_verbatim_details():
    """カードは既存leadの1文だけ。全文・数字・限界は展示ごとの閉じた詳細に逐語で残す。"""
    source = G.load()
    data = G.public_data(source)
    for lang in data["langs"]:
        page = G.build_more(source, lang)
        briefs = [html.unescape(re.sub(r"<[^>]+>", "", text)) for text in
                  re.findall(r'<p class="vbrief">(.*?)</p>', page)]
        assert len(briefs) == len(data["exhibits"])
        ceiling = 120 if lang == "ja" else 240
        assert max(len(text) for text in briefs) <= ceiling, (lang, max(map(len, briefs)))
        assert len(data["exhibits"]) >= 50
        for exhibit in data["exhibits"]:
            detail_lang = (G._detail_content_lang(lang) if exhibit["tier"] in G.MAIN_TIERS else lang)
            assert G._code_md(exhibit["see"][detail_lang]) in page, (lang, exhibit["id"], "see")
            if exhibit["num"][detail_lang]:
                assert G._code_md(exhibit["num"][detail_lang]) in page, (lang, exhibit["id"], "num")


def test_every_capability_doc_is_on_every_page():
    d = G.load()
    caps = G.view_capabilities(d)
    assert len(caps) == G.frozen_counts(d)["capabilities"]
    langs = d["langs"]
    assert langs[0] == "ja" and len(langs) >= 7   # 言語を足しても通る(ja が先頭、既存の 7 言語は残る)
    for lang in langs:
        page = G.build(d, lang)
        page += "\n" + G.build_more(d, lang)      # 「できること」はおまけページ(8 言語)
        missing = [c["id"] for c in caps if "capabilities/%s.md" % c["id"] not in page]
        assert not missing, "%s: 載っていない説明がある: %s" % (lang, missing)
        assert "fix_text_in_image" in page, "%s: 生成画像の文字を直す例が辿れない" % lang


def test_other_examples_are_counted_not_typed():
    d = G.load()
    n = G.other_example_count()
    assert n > 50
    frozen = G.frozen_counts(d)["other_examples"]
    for lang in ("ja", "en"):
        assert d["ui"]["other_examples"][lang].format(n=frozen) in G.build_more(d, lang)   # おまけページ
    assert d["ui"]["other_examples"]["de"].format(n=frozen) in G.build_more(d, "de")


def test_every_highlight_has_lead_in_all_languages_and_renders_it_first():
    d = G.load()
    assert len(d["exhibits"]) >= 13, "目玉展示の件数が縮んでいる"
    assert len(d["langs"]) >= 7, "目玉展示の対応言語が縮んでいる"
    ledger = {
        e["id"]: e for e in json.loads(
            (G.ROOT / d["all_source"]).read_text(encoding="utf-8"))["exhibits"]
    }
    for exhibit in d["exhibits"]:
        assert set(exhibit["lead"]) == set(d["langs"]), exhibit["id"]
        assert all(exhibit["lead"][lang].strip() for lang in d["langs"]), exhibit["id"]
        source = ledger.get(exhibit["id"])
        if source:
            expected_ja = source["lead_ja"] or source["caption_ja"]
            expected_en = source["lead_en"] or source["caption_en"]
            if not source["lead_en"] and re.search(r"[\u3040-\u30ff]", expected_en):
                expected_en += " _(ja)_"
            assert exhibit["lead"]["ja"] == expected_ja
            assert exhibit["lead"]["en"] == expected_en
            for lang in d["langs"][2:]:
                translated = exhibit["lead"][lang]
                assert translated == expected_en or _lead_numbers(translated, lang) == _lead_numbers(expected_en, "en")

    main_page = G.build(d, "ja")
    more_page = G.build_more(d, "ja")
    public_ids = {item["id"] for item in G.public_data(d)["exhibits"]}
    for exhibit in d["exhibits"]:
        if exhibit["id"] not in public_ids:
            continue            # Fullseye の計算を呼ばない展示は公開しない(門)
        page = more_page            # 本ページの展示の全文(lead → 見る所と数字)もおまけページにある
        if exhibit["tier"] in G.MAIN_TIERS:
            assert exhibit["lead"]["ja"] in main_page   # 本ページには lead がある
        marker = '<a id="%s"></a>' % G._anchor(exhibit["id"])
        start = page.index(marker)
        end = page.find('\n<a id="d-', start + len(marker))
        block = page[start:end if end >= 0 else None]
        lead, see = G._code_md(exhibit["lead"]["ja"]), G._code_md(exhibit["see"]["ja"])   # ページではコードらしい語が等幅になる
        lead_at = block.index(lead)
        see_at = block.find(see, lead_at + len(lead))
        assert block.index('<details markdown="1">') < lead_at
        assert lead_at < see_at, exhibit["id"]


def test_a_missing_translation_stops_the_generator():
    d = G.load()
    assert G.validate(d) == []
    broken = copy.deepcopy(d)
    cid = sorted(broken["capabilities"]["titles"])[0]
    del broken["capabilities"]["titles"][cid]
    bad = G.validate(broken)
    assert bad
    assert any(cid in b for b in bad), bad


def test_youtube_is_hidden_when_empty_and_invalid_urls_stop_generation():
    d = G.load()
    assert len(d["exhibits"]) >= 35   # 2026-11-08 ユーザーの決定で目玉を約 40 件に絞った(残りは all に移した)
    assert all("youtube_url" in e for e in d["exhibits"])
    # 空なら動画カードを出さない・空でなければ表紙と対応展示から同じ公開URLへ辿れる。
    public_ids = {e["id"] for e in G.public_data(d)["exhibits"]}
    published = [G.youtube_url_for(e, "en") for e in d["exhibits"]
                 if G.youtube_url_for(e, "en") and e["id"] in public_ids]
    assert published, "youtube_url の入った公開の展示が 1 件も無い(2026-11-06 時点でいろは坂が入っている)"
    page = G.build(d, "en") + "\n" + G.build_more(d, "en")      # 本ページかおまけページのどちらかに載る
    for url in published:
        assert page.count('href="%s"' % url) >= 2
        assert all('target="_blank" rel="noopener"' in match for match in
                   re.findall(r'<a\b[^>]*href="%s"[^>]*>' % re.escape(url), page))
    hidden = copy.deepcopy(d)
    for e in hidden["exhibits"]:
        e["youtube_url"] = ""
    hidden_page = G.build(hidden, "en") + G.build_more(hidden, "en")
    assert not any(url in hidden_page for url in published)
    broken = copy.deepcopy(d)
    broken["exhibits"][0]["youtube_url"] = "https://example.invalid/static.mp4"
    bad = G.validate(broken)
    assert len(bad) >= 1
    assert any("YouTube" in x for x in bad)


def test_no_exhibit_disappears_from_the_full_list():
    """目玉を絞っても、展示は「ぜんぶ見る」(all)から 1 本も消えない(2026-11-08、目玉を約 40 件に絞った)。"""
    d = G.load()
    ids = [e["id"] for e in d["all"]]
    assert len(ids) == len(set(ids))
    assert len(ids) >= 285, "all の件数が %d —— 目玉から外した展示を all から消していないか" % len(ids)
    featured_only = sorted({e["id"] for e in d["exhibits"]} - set(ids))
    # YouTube の本編へ飛ぶ動画と、名刺から辿るおまけ専用展示は all に重ねない。
    assert featured_only == ["anatomical_hand", "carla_ginza_perception", "carla_iroha_haze", "driving_evolution",
                             "g1_iroha_climb", "go2_trail_footholds", "inspection_poc_reel",
                             "science_dino_three_views"], featured_only
    # 門(Fullseye の計算を呼ぶか)で公開から外れる展示は、外れる理由を数えて明示する(黙って消さない)。
    public = G.public_data(d)
    dropped = sorted(({e["id"] for e in d["all"]} | {e["id"] for e in d["exhibits"]})
                     - ({e["id"] for e in public["all"]} | {e["id"] for e in public["exhibits"]}))
    assert dropped == sorted(dropped) and all(
        x in G.withdrawn_ids() or G.gate_results(d)[x].count == 0 for x in dropped), dropped


def test_a_stale_translation_stops_the_generator():
    broken = copy.deepcopy(G.load())
    broken["capabilities"]["titles"]["no-such-capability"] = {"zh": "x"}
    bad = G.validate(broken)
    assert bad
    assert any("no-such-capability" in b for b in bad)


def test_a_one_character_change_to_a_ledger_caption_stops_the_generator():
    broken = copy.deepcopy(G.load())
    item = next(e for e in broken["exhibits"] if "numbers_source" in e)
    item["see"]["ja"] += "改"
    bad = G.validate(broken)
    assert len(bad) >= 1
    assert any(item["id"] in message and "逐語一致" in message for message in bad), bad


def test_a_missing_example_stops_the_generator(monkeypatch):
    real = G.capabilities()
    assert real
    fake = copy.deepcopy(real)
    fake[0]["examples"] = ["no_such_example_script"]
    monkeypatch.setattr(G, "capabilities", lambda: fake)
    bad = G.validate(G.load())
    assert bad
    assert any("no_such_example_script" in b for b in bad)


def test_japanese_only_docs_are_marked_on_other_languages():
    d = G.load()
    page = G.build_more(d, "de")
    lines = [ln for ln in page.splitlines() if "/capabilities/" in ln]
    assert lines
    assert all(G.JA_MARK in ln for ln in lines)


def test_exhibit_with_youtube_opens_the_full_video_from_its_tile():
    """YouTube に本編がある展示は、タイルと行のリンクが YouTube の本編へ飛ぶ(2026-11-08、短い抜粋より本編)。"""
    d = G.load()
    published = [e for e in d["exhibits"] if G.youtube_url_for(e, "en")]
    assert published, "youtube_url の入った展示が 1 件も無い"
    public_ids = {e["id"] for e in G.public_data(d)["exhibits"]}
    for lang in ("ja", "en"):
        page = G.build(d, lang) + "\n" + G.build_more(d, lang)      # 本ページかおまけページのどちらかに載る
        for e in published:
            if e["id"] not in public_ids:
                continue
            url = G.youtube_url_for(e, lang)
            if e["tier"] in G.MAIN_TIERS:
                assert page.count('href="%s"' % url) >= 1, (lang, e["id"])   # 本ページはタイルから飛ぶ
            assert 'href="%s"' % url in page, (lang, e["id"])
            assert 'target="_blank" rel="noopener"' in page


def test_video_section_uses_only_measured_public_videos_without_embedding():
    """8言語の表紙から、実測台帳の公開動画とチャンネルだけへ新しいタブで辿れる。"""
    d = G.load()
    ledger = G.load_youtube_data()
    assert G.validate_youtube(d, ledger) == []
    allowed = {row["url"] for row in ledger["videos"]}
    for lang in d["langs"]:
        page = G.build(d, lang)
        section_start = page.index("## " + G.VIDEO_TEXT[lang][0])
        first_exhibit = page.index("## " + d["viewers"]["h"][lang])
        assert section_start < first_exhibit
        section = page[section_start:first_exhibit]
        linked = set(re.findall(r'href="(https://youtu\.be/[A-Za-z0-9_-]{11})"', section))
        assert linked and linked <= allowed
        assert ledger["channel_url"] in section
        assert "<iframe" not in section
        assert section.count('target="_blank" rel="noopener"') == len(linked) + 1
        for row in ledger["videos"]:
            if row["url"] in linked:
                assert G._duration(row["duration_seconds"]) in section


def test_plain_text_pipes_are_escaped_so_kramdown_does_not_build_tables() -> None:
    r"""地の文の | は \| で出す。kramdown(GFM)は | を含む行を表として読み、絶対値の縦棒(|m|)が消える。
    2026-11-29 の独立レビュー: 「くわしく」の 11 展示が表に化けていた(.md の文字列を見る試験は緑のままだった)。"""
    data = G.load()
    escaped = 0
    for lang in data["langs"]:
        for name, page in (("index", G.build(data, lang)), ("more", G.build_more(data, lang))):
            inside = None                                   # <script> / <style> の中は Markdown ではない
            for no, line in enumerate(page.splitlines(), 1):
                if inside:
                    inside = None if "</%s>" % inside in line else inside
                    continue
                m = re.match(r"<(script|style)\b", line)
                if m:
                    inside = None if "</%s>" % m.group(1) in line else m.group(1)
                    continue
                if line.startswith("<"):
                    continue                                # 生の HTML の行(kramdown は表として読まない)
                bare = re.sub(r"`[^`]*`", "", line)         # コードの印の中の | は表にならない
                escaped += bare.count("\\|")
                assert not re.search(r"(?<!\\)\|", bare), (lang, name, no, line[:120])
    assert escaped >= 100, "縦棒を含む文が 1 つも無い(門が空を見ている): %d" % escaped


def test_untranslated_video_titles_carry_an_html_mark_not_a_markdown_one() -> None:
    """「動画で見る」の題は生の HTML の中。Markdown の印 _(ja)_ は斜体にならず記号のまま出る
    (2026-11-29 の独立レビュー: 7 言語の表紙の先頭に 5 件ずつ出ていた)。HTML の印を使う。"""
    data = G.load()
    marked = 0
    assert len(data["langs"]) == 8
    for lang in data["langs"]:
        # 動画の 1 本は、絵の角の「?」を置くための div に包まれている(リンクの中にボタンは置けない)
        links = [line for line in G.build(data, lang).splitlines()
                 if line.startswith('<div class="vcell"><a class="vyt-link"')]
        assert len(links) >= 4, (lang, len(links))
        for line in links:
            assert G.JA_MARK not in line, (lang, line[:120])
            if lang != "ja" and re.search("[぀-ヿ]", line):
                assert G.JA_MARK_HTML in line, (lang, line[:120])
                marked += 1
    assert marked >= 7, "日本語の題の動画が 1 本も無い(門が空を見ている)"
