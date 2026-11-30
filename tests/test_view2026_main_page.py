"""ViEW2026 の本ページ(8 言語とも目玉 30 本)が短く読めること、「くわしく」の行き先が実在すること、
タイルが単色でないことを守る(2026-11-12)。"""
from __future__ import annotations

import copy
import importlib.util
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("gen_view2026_pages_main", ROOT / "tools" / "gen_view2026_pages.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)

#: 画素値(0-255)の標準偏差の下限。単色の灰色・黒・白のタイルを通さない(実際の最小はこれより十分大きい)。
MIN_TILE_STD = 8.0


def _main_rows(data):
    return [e for e in G.public_data(data)["exhibits"] if e["tier"] in G.MAIN_TIERS]


def test_main_page_is_short_and_has_no_full_captions() -> None:
    data = G.load()
    for lang in data["langs"]:
        page = G.build(data, lang)
        # 右下の相談の欄(様式とスクリプト。画面では 48 px のアイコン 1 個)は本文の長さに数えず、大きさを別に抑える。
        cut = page.index(G.ASK_STYLE)
        body, ask = page[:cut], page[cut:]
        assert len(body.splitlines()) < 240, lang  # 公開動画6枚とチャンネルの節を足した後の実測は226行。
        # 実測は 251 行・18.0〜21.4 KB(リンクで書いた「?」をその場で開く処理、...?ask=<id> つきで開いたときの処理、
        # 説明の無い id を課題からの相談に戻す処理と、アドレスから ask を消す処理を足した後。いちばん大きいのは hi)
        # 2026-11-30: ops/ の下のページ(op のヘルプ・ガイド)でそのページを相談する処理を足した後の実測は 310 行・
        # 21.9〜25.3 KB(欄のスクリプトは全ページ共通。ViEW のページでは働かない分が約 60 行)。
        # 同日の独立レビューの直し(リンクに載せる短い版・押した時点で選ぶ処理)の後は 325 行・23.1〜26.5 KB。
        assert len(ask.splitlines()) < 340 and len(ask.encode("utf-8")) < 27_500, lang
        visible = re.sub(r'alt="[^"]*"', "", page)          # 画像の代替文(目に見えない)は数えない
        assert "★" not in visible, "%s: 本ページに台帳のキャプション全文が残っている" % lang
        assert ("使った Fullseye の op" if lang == "ja" else "Fullseye ops used") not in page
        assert page.count('href="more.html#d-') == len(_main_rows(data)), lang


def test_every_main_exhibit_has_lead_truth_and_a_details_link_that_exists() -> None:
    data = G.load()
    rows = _main_rows(data)
    assert len(rows) >= 10
    for lang in data["langs"]:
        main, more = G.build(data, lang), G.build_more(data, lang)
        text = G.MAIN_TEXT[lang]
        for e in rows:
            blocks = [line for line in main.splitlines()
                      if line.startswith('<div class="vc">') and ">%s</a>" % G._esc(e["label"][lang]) in line]
            assert len(blocks) == 1, (lang, e["id"])
            block = blocks[0]
            assert G._code_html(G._esc(e["lead"][lang])) in block, (lang, e["id"])
            assert "%s: %s" % (text["truth"], G._esc(e["truth"][lang])) in block, (lang, e["id"])
            link = "more.html#%s" % G._anchor(e["id"])  # 生の HTML の中なので配信される .html を指す
            assert link in block, (lang, e["id"])
            # 行き先: おまけページに錨があり、その項目に全文(キャプションと op)がある
            assert more.count('id="%s"' % G._anchor(e["id"])) == 1, (lang, e["id"])
            at = more.index('id="%s"' % G._anchor(e["id"]))
            nxt = more.find("\n- [", at + 10)
            detail = more[at:nxt if nxt >= 0 else None]
            assert G._code_md(e["see"][G._detail_content_lang(lang)]) in detail, (lang, e["id"])
            if lang in ("ja", "en"):            # 使った op の行は ja/en だけ(ほかの言語は見る所と数字まで)
                assert all(("`%s`" % op) in detail for op in e["ops"]), (lang, e["id"])


def test_every_main_tile_carries_the_truth_badge() -> None:
    """タイル(画像)の左下に真値の種類の印がある(2026-11-13、独立レビュー: 合成の展示は画像と題だけを見る人にも分かるように)。
    合成の展示だけでなく全部に付く(印の無い展示が実データに見えないように)。"""
    data = G.load()
    rows = _main_rows(data)
    assert len(rows) >= 10, len(rows)
    synthetic = [e for e in rows if e["truth"]["ja"] == "自作合成"]
    assert len(synthetic) >= 5, len(synthetic)
    assert len(data["langs"]) >= 8, data["langs"]
    for lang in data["langs"]:
        main = G.build(data, lang)
        text = G.MAIN_TEXT[lang]
        for e in rows:
            block = next(line for line in main.splitlines()
                         if line.startswith('<div class="vc">') and 'more.html#%s"' % G._anchor(e["id"]) in line)
            tile = block.split('<div class="vt">')[0]           # 画像のリンクの中だけ
            badge = '<i class="vtb">%s: %s</i>' % (text["truth"], G._esc(e["truth"][lang]))
            assert tile.count(badge) == 1, (lang, e["id"])
        assert ".vc > a .vtb {" in main, lang


def test_translation_notes_follow_the_content_that_is_still_in_english() -> None:
    """題・lead の未訳と、逐語の詳細本文が英語であることを別々の注記で知らせる。"""
    data = G.load()
    rows = _main_rows(data)
    assert len(rows) >= 10, len(rows)
    other_langs = [lang for lang in data["langs"] if lang not in G.SOURCE_CONTENT_LANGS]
    assert other_langs, "ja/en 以外の言語が無い(この試験が空振りする)"
    for lang in data["langs"]:
        main, more = G.build(data, lang), G.build_more(data, lang)
        fallback_note = data["ui"]["featured_en_note"][lang]
        detail_note = data["ui"]["featured_detail_en_note"][lang]
        detail = more.split("## " + G.MAIN_TEXT[lang]["detail_h"])[1].split("\n## ")[0]
        if lang in G.SOURCE_CONTENT_LANGS:
            assert fallback_note not in main and detail_note not in detail, lang
            continue
        untranslated_tiers = {
            e["tier"] for e in rows
            if any(G._untranslated(e, field, lang) for field in G.TRANSLATED_CARD_FIELDS)
        }
        assert main.count(fallback_note) == len(untranslated_tiers), lang
        assert detail.lstrip().startswith(detail_note), lang
        for e in rows:
            assert ">%s</a>" % e["label"][lang] in detail, (lang, e["id"])
            assert G._code_md(e["lead"][lang]) in detail, (lang, e["id"])

        translated = copy.deepcopy(data)
        translated_rows = [e for e in translated["exhibits"] if e["tier"] in G.MAIN_TIERS]
        for e in translated_rows:
            for field in G.TRANSLATED_CARD_FIELDS:
                if e[field][lang] == e[field]["en"]:
                    e[field][lang] += " [%s]" % lang
        assert fallback_note not in G.build(translated, lang), lang
        broken = copy.deepcopy(translated)
        victim = next(e for e in broken["exhibits"] if e["tier"] in G.MAIN_TIERS)
        victim["lead"][lang] = victim["lead"]["en"]
        broken_main = G.build(broken, lang)
        assert broken_main.count(fallback_note) == 1, (lang, victim["tier"])


def test_viewers_on_the_main_page_are_few_and_the_rest_are_on_the_extras_page() -> None:
    data = G.load()
    vw = data["viewers"]
    assert len(vw["main_ids"]) + len(data["field_viewers"]["items"]) <= G.MAIN_VIEWERS_LIMIT
    for lang in data["langs"]:            # 8 言語とも同じ分け方(2026-11-13。それまで ja/en 以外は全部を本ページに置いていた)
        main, more = G.build(data, lang), G.build_more(data, lang)
        up = "" if lang == "ja" else "../"
        for it in vw["items"]:
            link = "%sviewers/%s.html?lang=%s" % (up, it["id"], lang)
            if it["id"] in vw["main_ids"]:
                assert link in main and link not in more, (lang, it["id"])
            else:
                assert link in more and link not in main, (lang, it["id"])


def test_every_language_shows_the_same_exhibits_in_the_same_order() -> None:
    """8 言語の本ページは、同じ展示を同じ順で、同じ画像のかたまりで出す(中身がそろっていること)。"""
    data = G.load()
    want = [e["id"] for tier in G.MAIN_TIERS for e in _main_rows(data) if e["tier"] == tier]
    assert len(want) == len(set(want)) >= 10
    for lang in data["langs"]:
        page = G.build(data, lang)
        got = re.findall(r'href="more\.html#d-([a-z0-9-]+)"', page)
        assert got == [G._anchor(i)[2:] for i in want], lang
        assert (G.BASE / ("" if lang == "ja" else lang) / "more.md").is_file(), lang
        text = G.MAIN_TEXT[lang]
        assert set(text) >= {"showcase", "featured", "more_top", "more", "truth", "detail", "detail_h", "viewers_more"}, lang
        assert set(G.MORE_TEXT[lang]) == {"title", "intro", "back"}, lang
        rows = _main_rows(data)
        assert len(rows) >= 10
        for e in rows:
            assert e["truth"][lang].strip(), (lang, e["id"])


def _tile_sources(page: str, page_dir: Path) -> dict[str, list[Path]]:
    """本ページの目玉のタイル(<a> の中の画像)から、展示ごとに読む画像(GIF・静止画・reduced-motion 用の静止画)を集める。"""
    found: dict[str, list[Path]] = {}
    page = page.split('<div class="vser">')[0]          # シリーズ記事のタイルより前(目玉と準目玉)
    for anchor in re.findall(r'<a href="[^"]*">(?:<picture>.*?</picture>|<img [^>]*>)', page, re.S):
        refs = re.findall(r'(?:src|srcset)="([^"]+)"', anchor)
        key = None
        for ref in refs:
            match = re.search(r"thumbs/([A-Za-z0-9_-]+)\.jpg|assets/poc/([A-Za-z0-9_-]+)/", ref)
            if match:
                key = match.group(1) or match.group(2)
        assert key, anchor[:120]
        found[key] = [(page_dir / ref).resolve() for ref in refs]
    return found


def test_every_main_tile_image_exists_and_is_not_a_flat_colour() -> None:
    data = G.load()
    rows = _main_rows(data)
    for lang, page_dir in (("ja", G.BASE), ("en", G.BASE / "en")):
        tiles = _tile_sources(G.build(data, lang), page_dir)
        assert {e["id"] for e in rows} == set(tiles), lang
        assert len(tiles) >= 10, lang
        for pid, paths in tiles.items():
            assert paths, pid
            for path in paths:
                assert path.is_file(), (lang, pid, path)
                with Image.open(path) as im:
                    for frame in ImageSequence.Iterator(im):
                        gray = np.asarray(frame.convert("L"), dtype=float)
                        assert gray.std() >= MIN_TILE_STD, (lang, pid, path.name, round(float(gray.std()), 2))


def test_code_like_words_are_set_in_monospace() -> None:
    """op の名前・変数名・例のファイル名(下線でつないだ識別子)は、ページでは等幅(コード記法か <code>)で出す。"""
    assert G._code_md("find_caltab で求め、n_glass は 1.52") == "`find_caltab` で求め、`n_glass` は 1.52"
    assert G._code_md("`find_caltab` と [x_y](a_b/c_d.py) と https://e.x/a_b") == "`find_caltab` と [`x_y`](a_b/c_d.py) と https://e.x/a_b"
    assert G._code_html("uses find_caltab &amp; n_glass") == "uses <code>find_caltab</code> &amp; <code>n_glass</code>"
    assert G._code_md("深さ 0.5 mm・直径 2 mm、_(ja)_") == "深さ 0.5 mm・直径 2 mm、_(ja)_"
    data = G.load()
    assert G._code_md("実際は +inf で、np.nanmedian は") == "実際は +inf で、`np.nanmedian` は"
    bare = G._CODE_WORD
    for lang in data["langs"]:
        for page in (G.build(data, lang), G.build_more(data, lang)):
            visible = re.sub(r"```.*?```", " ", page, flags=re.S)
            visible = re.sub(r'alt="[^"]*"', " ", visible)          # 画像の代替文(目に見えない。中に -> があるとタグの終わりを取り違える)
            visible = re.sub(r"<(style|script|code)\b.*?</\1>", " ", visible, flags=re.S)
            visible = re.sub(r"`[^`\n]+`", " ", visible)
            visible = re.sub(r"!\[[^\]]*\]\([^)]*\)|\]\([^)]*\)|<[^>]+>|https?://\S+", " ", visible)
            left = sorted(set(bare.findall(visible)))
            assert not left, (lang, left[:10])
