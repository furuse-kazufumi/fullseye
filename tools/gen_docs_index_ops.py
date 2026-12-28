#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""索引(`docs/README*.md`)に「オペレータを探す」節を差し込む。

    py -3.11 tools/gen_docs_index_ops.py

## なぜ要るか(2026-09-06)

索引は設計文書へのリンク表だけで、**`docs/ops/` へのリンクが 1 本も無かった**
(`grep -c "ops/" docs/README.md` → 0)。そこには op ノートが 1,839 本と
族ガイドが 48 本あり、**この repo でいちばん大きい中身**で、公開サイト
<https://furuse.work/> を訪ねる人がまず見たいものである。入口が無ければ
在るものは無いのと同じ。

数(op 数・族の数)は動くので、**台帳から生成**してマーカーの間に差し込む。
`<!-- ops-index:start -->` と `<!-- ops-index:end -->` の外は手書きのまま残す。

同じファイルに、絵つきの入口(showcase)・PoC の事例(poc-cases)・PoC の折り畳みリスト(poc-index)・「C / C++ から使う」(capi、
2026-11-30)・文書の地図(docmap)の節も差し込む。どれも目印の間だけを書き換える。
"""
from __future__ import annotations

import io
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "tools"))

import opdocs as OD  # noqa: E402
from poc_collection import (  # noqa: E402
    POST_DATA,
    VIEW_DATA,
    load as load_poc_ledger,
    post_exhibits,
    validate_split,
)

START, END = "<!-- ops-index:start -->", "<!-- ops-index:end -->"
PSTART, PEND = "<!-- poc-index:start -->", "<!-- poc-index:end -->"
CASE_START, CASE_END = "<!-- poc-cases:start -->", "<!-- poc-cases:end -->"
GH = "https://github.com/furuse-kazufumi/fullseye/blob/master/examples/%s.py"

#: 言語 -> (節題, 導入文, 表の見出し 2 つ(2026-11-30 から未使用。表をやめて折り畳みリストにした), 開き方の 1 文)
POC_L10N = {
    "": ("PoC シリーズ — 真値つきで実問題を解いた {n} 本",
         "どれも**真値を閉形式か合成で厳密に持ち、ゼロ点(何もしない場合)を必ず併記**"
         "します。壊れ方は 1 つの指標に畳まず別々に数え、原因は対照群で分けます。"
         "全文と実行手順は [examples/README.md](../examples/README.md)。",
         ("分野", "PoC と、そこで分かったこと"),
         "分野を押すと開きます。"),
    "en": ("PoC series — {n} real problems solved against a ground truth",
           "Every one carries a closed-form or synthetic ground truth and a null "
           "model. Failure modes are counted separately, never folded into one "
           "number, and causes are separated with a control group. Full list: "
           "[examples/README.md](../examples/README.md).",
           ("field", "PoC and what it showed"),
           "Press a field to open it."),
    "zh": ("PoC 系列 — 带真值求解的 {n} 个实际问题",
           "每一个都具有闭式或合成的真值，并必定附带零点(什么都不做)。失败模式分开计数，"
           "原因用对照组区分。完整列表: [examples/README.md](../examples/README.md)。",
           ("领域", "PoC 与其结论"),
           "点按领域即可展开。"),
    "tw": ("PoC 系列 — 帶真值求解的 {n} 個實際問題",
           "每一個都具有閉式或合成的真值，並必定附上零點(什麼都不做)。失敗方式分開計數，"
           "原因以對照組區分。完整列表: [examples/README.md](../examples/README.md)。",
           ("領域", "PoC 與其結論"),
           "點按領域即可展開。"),
    "ko": ("PoC 시리즈 — 참값을 두고 푼 실제 문제 {n}건",
           "모두 닫힌 형태 또는 합성으로 엄밀한 참값을 가지며, 제로 포인트(아무것도 하지 "
           "않는 경우)를 반드시 함께 적습니다. 전체 목록: "
           "[examples/README.md](../examples/README.md).",
           ("분야", "PoC와 알아낸 것"),
           "분야를 누르면 펼쳐집니다."),
    "de": ("PoC-Serie — {n} reale Aufgaben mit Grundwahrheit",
           "Jede hat eine geschlossene oder synthetische Grundwahrheit und ein "
           "Nullmodell. Fehlerarten werden getrennt gezählt. Vollständige Liste: "
           "[examples/README.md](../examples/README.md).",
           ("Feld", "PoC und Befund"),
           "Ein Feld antippen, um es zu öffnen.")}

#: 例の台帳(``examples2d.EXAMPLES``)の ``task`` -> (ja, en)。★2026-11-30 から PoC の節(``build_poc``)は使わない
#: (分け方を ViEW の一覧の分類に替えた。``task`` 37 種のうち名前が在るのはこの 23 種)。いま読む所は無い。
TASK_L = {"metrology": ("計測", "metrology"), "diagnostics": ("診断", "diagnostics"),
          "photometry": ("測光", "photometry"), "imaging_quality": ("撮像品質", "imaging quality"),
          "flow": ("動き", "motion"), "segmentation": ("領域分割", "segmentation"),
          "morphology": ("形態", "morphology"), "geometry": ("幾何", "geometry"),
          "separation": ("分離", "separation"), "calibration": ("校正", "calibration"),
          "decoding": ("読み取り", "decoding"), "depth": ("深度", "depth"),
          "registration": ("位置合わせ", "registration"), "restoration": ("復元", "restoration"),
          "upscaling": ("超解像", "super-resolution"), "forensics": ("改ざん検出", "forensics"),
          "terrain": ("地形", "terrain"), "tomography": ("断層", "tomography"),
          "color": ("色", "colour"), "rectification": ("正対化", "rectification"),
          "vibration": ("振動", "vibration"), "ranging": ("測距", "ranging"),
          "appearance": ("見え方", "appearance")}

#: ViEW2026 のページの生成物(tools/gen_view2026_pages.py と tools/gen_view2026_thumbs.py が書く)。トップページは
#: これを借りる: 説明のテキスト(AI に読ませる小さな 1 枚)が在る PoC のリンクにだけ ``data-ask`` を付け(公開サイトでは
#: そこに小さな「?」が出る)、小さな絵を添える。説明の無い PoC(ViEW で取り下げた物など)は、絵も「?」も出さない。
VIEW = os.path.join(_ROOT, "docs", "view2026")
VIEW_SITE = "https://furuse.work/view2026/"
SSTART, SEND = "<!-- showcase:start -->", "<!-- showcase:end -->"
#: 言語 -> ViEW のページの言語(README の言語コード "" は ja)。
VIEW_LANG = {"": "ja", "en": "en", "zh": "zh", "tw": "tw", "ko": "ko", "de": "de"}
#: 入口の「動画で見る」の題(tools/gen_view2026_pages.py の VIDEO_TEXT と同じ文。試験が一致を見る)。
VIDEO_H = {"ja": "動画で見る", "en": "Watch the videos", "zh": "观看视频", "tw": "觀看影片", "ko": "동영상으로 보기",
           "de": "Videos ansehen"}
#: 入口の 4 枚目(絵だけの一覧)に使う絵。
ALL_CARD_IMG = "poc_flybrain_pointcloud"
#: 「?」のリンク(小さな絵つき)。GitHub・PyPI・記事ではスクリプトが動かないので、ボタンでなくリンクで書く。
#: 行き先は公開サイトの ``…?ask=<id>``(開いたページの欄が、その展示を選んだ状態で開く)。公開サイトの中では、
#: 欄のスクリプトがページを移らずその場で開く。文言は tools/gen_view2026_pages.py の ASK_POC_TEXT / ASK_TEXT と
#: 同じ文(試験が一致を見る)。
ASK_ICON = "assets/img/ask.svg"
#: 「?」を直前の名前と同じ行に留める包み(tools/gen_view2026_pages.py の ASK_GLUE と同じ。試験が一致を見る。
#: 様式 ``.vqw{white-space:nowrap}`` はトップページに差し込む ask/head.html に在る。GitHub では class が落ち、ただの空白になる)。
ASK_GLUE = '<span class="vqw">&nbsp;%s</span>'
ASK_BTN = {"ja": "この展示を AI に聞く", "en": "Ask an AI about this exhibit", "zh": "向 AI 询问这个展示",
           "tw": "向 AI 詢問這個展示", "ko": "이 전시를 AI에게 묻기", "de": "Eine KI zu diesem Exponat fragen"}
ASK_H = {"ja": "AI に相談する", "en": "Ask an AI", "zh": "向 AI 咨询", "tw": "向 AI 諮詢", "ko": "AI에게 상담하기",
         "de": "Eine KI fragen"}
TOP_SITE = "https://furuse.work/"

#: 新しい PoC の事例ページ。ja/en 以外は英語ページへ送る(訳の無いページを作らない)。
POC_PAGE = {"": "pocs/", "en": "pocs/en/", "zh": "pocs/en/", "tw": "pocs/en/",
            "ko": "pocs/en/", "de": "pocs/en/"}
POC_CASES_L10N = {
    "": ("PoC の事例", "ViEW2026 の発表とは別に追加した PoC の事例です。新しいものから表示します。", "PoC の事例を一覧で見る"),
    "en": ("PoC Cases", "PoC cases added separately from the ViEW2026 presentation, newest first.", "Browse all PoC cases"),
    "zh": ("PoC 案例", "与 ViEW2026 发布分开的 PoC 案例，按最新顺序显示。", "查看全部 PoC 案例"),
    "tw": ("PoC 案例", "與 ViEW2026 發表分開的 PoC 案例，依最新順序顯示。", "查看全部 PoC 案例"),
    "ko": ("PoC 사례", "ViEW2026 발표와 별도로 추가한 PoC 사례를 최신순으로 표시합니다.", "모든 PoC 사례 보기"),
    "de": ("PoC-Beispiele", "PoC-Beispiele außerhalb der ViEW2026-Präsentation, neueste zuerst.", "Alle PoC-Beispiele ansehen"),
}
POC_CASES_IMAGE = "assets/img/fullseye_256.png"
TOP_POC_LIMIT = 3


def _top_url(lang: str, tail: str = "") -> str:
    """その言語のトップページ(公開サイト)。"""
    return TOP_SITE + ("" if lang == "" else "README.%s.html" % lang) + tail


def _ask_link(lang: str, pid: str, name: str) -> str:
    """PoC 1 本の「?」のリンク。*name* は HTML エスケープ前の名前。"""
    import html as _html
    btn = ASK_BTN[VIEW_LANG[lang]]
    return ('<a class="vqa" href="%s" title="%s" aria-label="%s"><img src="%s" alt="?" width="20" height="20"></a>'
            % (_view_url(lang, "more.html?ask=" + pid), _html.escape(btn, quote=True),
               _html.escape("%s: %s" % (btn, name), quote=True), ASK_ICON))


_NOTE_CACHE: dict = {}


def _has_note(pid: str) -> bool:
    """その PoC の説明のテキスト(ja と en)が公開されているか。開いて確かめる(在るだけの空ファイルを数えない。
    開くので、tools/regen_all.py の実測にも「ViEW の生成器の出力を読む」と出る —— 順序の門が効く)。"""
    if pid not in _NOTE_CACHE:
        ok = True
        for x in ("ja", "en"):
            try:
                with io.open(os.path.join(VIEW, "ask", "%s.%s.txt" % (pid, x)), encoding="utf-8") as f:
                    ok = ok and bool(f.read(1))
            except OSError:
                ok = False
        _NOTE_CACHE[pid] = ok
    return _NOTE_CACHE[pid]


def _view_url(lang: str, tail: str = "") -> str:
    v = VIEW_LANG[lang]
    return VIEW_SITE + ("" if v == "ja" else v + "/") + tail


def _view_anchor(pid: str) -> str:
    """おまけページの展示の詳細の錨(tools/gen_view2026_pages.py の ``_anchor`` と同じ。試験が一致を見る)。"""
    return "d-" + pid.replace("_", "-")


def _view_data() -> tuple:
    import json
    with io.open(os.path.join(VIEW, "exhibits.json"), encoding="utf-8") as f:
        data = json.load(f)
    with io.open(os.path.join(VIEW, "youtube_videos.json"), encoding="utf-8") as f:
        videos = json.load(f)
    return data, videos


def _thumb(pid: str) -> str:
    """ViEW の表紙用の絵(docs/ からの相対)。無ければ生成を止める(空のタイルを出さない)。"""
    rel = "view2026/thumbs/%s.jpg" % pid
    if not os.path.isfile(os.path.join(_ROOT, "docs", rel)):
        raise RuntimeError("トップページの入口に使う絵が無い: docs/%s" % rel)
    return rel


#: 入口の節を置く場所の目印(この節の直前の区切り線 ``---`` の手前に入れる)。
SHOWCASE_BEFORE = "<!-- trust-block:start -->"


def place_showcase(text: str, block: str) -> str:
    """入口の節を、決まった場所へ入れ直す: 冒頭の案内(はじめに読む文書・できること一覧へのリンク)の後ろ、
    「どう確かめているか」の節の前の区切り線の直前。

    ★2026-11-30: 初めは冒頭の動く絵の直後に入れた。約 40 行あるので、「できること一覧」へのリンクが先頭 30 行から
    押し出され、tests/test_capabilities.py の「一覧へのリンクは、はじめの方に」(作者の要望)が全量の CI で赤になった。
    入口の方を後ろへ動かす。置き場所の正本はここ: 生成のたびに節を抜いてから入れ直すので、手で動かしても戻る。
    """
    nl = chr(10)
    # Remove the adjacent generated PoC-case block before relocating the showcase.
    # 入口を移す前に隣の生成ブロックを外し、再実行でも位置判定を壊さない。
    if CASE_START in text or CASE_END in text:
        if text.count(CASE_START) != 1 or text.count(CASE_END) != 1:
            raise RuntimeError("PoC の事例ブロックの目印が重複している")
        # Older generated output placed this block between the showcase and trust
        # marker.  Remove only that legacy position; the current position is after
        # trust and must remain while the showcase is normalised.
        if CASE_START in text[:text.index(SHOWCASE_BEFORE)]:
            head, rest = text.split(CASE_START, 1)
            text = head.rstrip(nl) + nl + nl + rest.split(CASE_END, 1)[1].lstrip(nl)
    if SSTART in text and SEND in text:
        head, rest = text.split(SSTART, 1)
        text = head.rstrip(nl) + nl + nl + rest.split(SEND, 1)[1].lstrip(nl)   # 前後の段落を空行 1 つで繋ぎ直す
        if not head.strip():
            raise RuntimeError("入口の節がファイルの先頭に在る(想定していない形)")
    lines = text.split(nl)
    at = next((k for k, line in enumerate(lines) if line.strip() == SHOWCASE_BEFORE), None)
    if at is None:
        raise RuntimeError("入口の節を置く目印が無い: %s" % SHOWCASE_BEFORE)
    rule = max((k for k in range(at) if lines[k].strip() == "---"), default=None)
    if rule is None or any(line.strip() for line in lines[rule + 1:at]):
        raise RuntimeError("目印の前に区切り線 --- が無い(トップページの形が変わった)")
    while rule > 0 and not lines[rule - 1].strip():
        rule -= 1                       # 区切り線の前の空行は付け直す
        del lines[rule]
    lines[rule:rule] = [""] + block.split(nl) + [""]
    return nl.join(lines)


def place_poc_cases(text: str, block: str) -> str:
    """Place generated case tiles before the historical ViEW PoC list.

    The function removes and reinserts only its own marker block, so running the
    top-page generator repeatedly is byte-stable.  自分の目印の範囲だけを外して
    凍結済み ViEW PoC の一覧の前へ戻すため、繰り返し実行しても安定する。
    """
    nl = chr(10)
    if CASE_START in text or CASE_END in text:
        if text.count(CASE_START) != 1 or text.count(CASE_END) != 1:
            raise RuntimeError("PoC の事例ブロックの目印が重複している")
        head, rest = text.split(CASE_START, 1)
        text = head.rstrip(nl) + nl + nl + rest.split(CASE_END, 1)[1].lstrip(nl)
    lines = text.split(nl)
    at = next((k for k, line in enumerate(lines) if line.strip() == PSTART), None)
    if at is None:
        raise RuntimeError("PoC の事例を置く歴史的 PoC 一覧の目印が無い: %s" % PSTART)
    while at > 0 and not lines[at - 1].strip():
        del lines[at - 1]
        at -= 1
    lines[at:at] = [""] + block.split(nl) + [""]
    return nl.join(lines)


def build_showcase(lang: str = "") -> str:
    """トップページの冒頭に置く、絵つきの入口 4 枚と、見どころ(ViEW の目玉の展示)のタイル。

    ★2026-11-30(作者、スマートフォンで見て): 「トップページより ViEW2026 向けページの方がかなり完成度高い」
    「トップページも画像いっぱい欲しくなる」「親切さが大事」。それまでは冒頭の動く絵の後、すぐ表が続いていた。
    文言は ViEW の台帳(exhibits.json)の 8 言語の文をそのまま使う(新しく訳さない)。表で書くのは、GitHub 上では
    普通の表として並ぶから。公開サイトでは様式(共通レイアウトが差し込む)が格子に変える。リンクは公開サイトの
    絶対 URL(GitHub 上で見ても、公開サイトで見ても同じ所へ行く)。
    """
    import html as _html
    data, videos = _view_data()
    v = VIEW_LANG[lang]
    shown = [e for e in data["exhibits"] if _has_note(e["id"])]          # 説明の在る展示だけ(取り下げを出さない)
    video = next(r for r in videos["videos"] if r["language"] == "all" and _has_note(r["exhibit_id"]))
    viewer = next(i for i in data["viewers"]["main_ids"] if _has_note(i))
    if not _has_note(ALL_CARD_IMG):
        raise RuntimeError("入口の 4 枚目の絵の展示が公開されていない: %s" % ALL_CARD_IMG)
    cards = [(_view_url(lang), _thumb("fullseye_intro"), "Fullseye — ViEW2026"),
             (_view_url(lang, "#videos"), _thumb(video["exhibit_id"]), VIDEO_H[v]),
             (_view_url(lang, "#viewers"), _thumb(viewer), data["viewers"]["h"][v]),
             (_view_url(lang, "more.html#vall-heading"), "view2026/thumbs/all/%s.jpg" % ALL_CARD_IMG,
              data["ui"]["h_all"][v])]
    out = [SSTART, "", '<table class="vent"><tr>']
    out += ['<td align="center" width="25%%"><a href="%s"><img src="%s" alt="" width="200" height="200"><br><b>%s</b></a></td>'
            % (url, img, _html.escape(title, quote=False)) for url, img, title in cards]
    # 課題からの相談(右下の「?」と同じ欄)への入口。リンクなので GitHub 上でも使える(公開サイトのトップページで欄が開く)
    out += ["</tr></table>", "",
            '<p class="vaskline"><a href="%s"><img src="%s" alt="?" width="20" height="20"> %s</a></p>'
            % (_top_url(lang, "?ask"), ASK_ICON, _html.escape(ASK_H[v], quote=False)), "",
            "## " + data["ui"]["h_highlights"][v], "", '<table class="vhl">']
    rows = [e for e in shown if e.get("tier") == "showcase"]
    if len(rows) < 8:
        raise RuntimeError("見どころの展示が %d 本しか無い(台帳の tier か、説明のテキストの生成を確かめること)" % len(rows))
    for i in range(0, len(rows), 4):
        out.append("<tr>")
        out += ['<td align="center" width="25%%"><a href="%s"><img src="%s" alt="" width="160" height="160" loading="lazy">'
                '<br>%s</a></td>' % (_view_url(lang, "more.html#" + _view_anchor(e["id"])), _thumb(e["id"]),
                                     _html.escape(e["label"][v], quote=False)) for e in rows[i:i + 4]]
        out.append("</tr>")
    out += ["</table>", "", SEND]
    return chr(10).join(out)


def _post_poc_rows() -> list[dict]:
    """Load and validate the post-ViEW ledger used by the top page.

    The top page must not silently omit an unowned PoC.  It shares the same
    exactly-one-collection gate as the post-ViEW page generator.
    トップだけが別の所属判定を持たないよう、一覧生成器と同じ門を通す。
    """
    view, post = load_poc_ledger(VIEW_DATA), load_poc_ledger(POST_DATA)
    bad = validate_split(view, post)
    if bad:
        raise RuntimeError("PoC collection split failed:\n  " + "\n  ".join(bad))
    return post_exhibits(post)


def build_poc_cases(lang: str = "") -> str:
    """Build the six-language top-page entrance for the PoC case collection.

    The collection link is always present, while at most ``TOP_POC_LIMIT`` newest
    ledger rows become additional tiles.  Missing media uses the existing logo, so
    an empty ledger and a row without a figure remain valid HTML.
    一覧への入口は常に出し、台帳の新しい事例だけを追加タイルにする。
    """
    import html as _html

    heading, intro, all_label = POC_CASES_L10N[lang]
    page = POC_PAGE[lang]
    cards = [(page, POC_CASES_IMAGE, all_label)]
    for row in _post_poc_rows()[:TOP_POC_LIMIT]:
        title_lang = "ja" if lang == "" else "en"
        image = row.get("media_path") or POC_CASES_IMAGE
        cards.append((page + "#" + row["id"], image, row["title"][title_lang]))
    out = [CASE_START, "", "## " + heading, "", intro, "", '<table class="vent">']
    for i in range(0, len(cards), 4):
        out.append("<tr>")
        out += ['<td align="center" width="25%%"><a href="%s"><img src="%s" alt="" width="160" height="160" loading="lazy"><br><b>%s</b></a></td>'
                % (_html.escape(url, quote=True), _html.escape(image, quote=True),
                   _html.escape(title, quote=False))
                for url, image, title in cards[i:i + 4]]
        out.append("</tr>")
    out += ["</table>", "", CASE_END]
    return chr(10).join(out)


#: 展示の字幕(`docs/articles/exhibits/poc_captions.json`)。ja/en の題を持つ。
_CAPTIONS = None


def _poc_titles() -> dict:
    """id -> {"ja": 題, "en": 題}。無ければ空。"""
    global _CAPTIONS
    if _CAPTIONS is None:
        import json
        path = os.path.join(_ROOT, "docs", "articles", "exhibits", "poc_captions.json")
        try:
            with io.open(path, encoding="utf-8") as f:
                data = json.load(f)
            _CAPTIONS = {e["id"]: {"ja": e.get("title_ja", ""), "en": e.get("title_en", "")}
                         for e in data.get("exhibits", []) if e.get("id")}
            # ViEW2026 の後の PoC は別の台帳 / PoCs after ViEW2026 are in a list of their own
            with io.open(os.path.join(_ROOT, "docs", "pocs", "exhibits.json"), encoding="utf-8") as f:
                for e in json.load(f)["exhibits"]:
                    _CAPTIONS.setdefault(e["id"], {"ja": e["title"]["ja"], "en": e["title"]["en"]})
        except (OSError, ValueError, KeyError):
            _CAPTIONS = _CAPTIONS or {}
    return _CAPTIONS


def _poc_name(rec, lang: str) -> str:
    """PoC 1 件の 1 行説明を、その言語で。

    ★`examples2d.EXAMPLES` の ``name`` は日本語しか無い。それをどの言語版にも
    そのまま出していたので、英語版 README の PoC 表 27 行が丸ごと日本語だった
    (2026-09-09 実測)。展示の字幕には ``title_en`` が 117 件そろっているので
    そちらを使う。英語すら無いものは日本語のまま出し、`(ja)` を添える ——
    黙って日本語に落ちると「訳したつもり」になる。
    """
    if lang == "":
        return rec["name"]
    en = _poc_titles().get(rec["id"], {}).get("en", "").strip()
    if en:
        return en
    return rec["name"] + " _(ja)_"


def _poc_item(rec, lang: str) -> str:
    """折り畳みリストの 1 行(素の HTML): 小さな絵 + id + 名前 + 「?」のリンク。
    「?」は、説明のテキストが在る PoC にだけ付ける(説明の無い PoC を AI に聞かせない)。絵は在れば付ける
    (説明の無い PoC も、絵が無いと行頭がそろわない。2026-12-02)。「?」は直前の名前と同じ行に留める(``ASK_GLUE``)。"""
    import html as _html
    plain = _poc_name(rec, lang)
    mark = " _(ja)_"                      # 生の HTML の中では Markdown の斜体が効かない。HTML の印に替える
    tail = " <em>(ja)</em>" if plain.endswith(mark) else ""
    plain = plain[:-len(mark)] if tail else plain
    pid, img, ask = rec["id"], "", ""
    if _has_note(pid):
        ask = ASK_GLUE % _ask_link(lang, pid, plain)
    if os.path.isfile(os.path.join(VIEW, "thumbs", "all", pid + ".jpg")):
        img = '<img src="view2026/thumbs/all/%s.jpg" alt="" width="64" height="64" loading="lazy"> ' % pid
    return '<li><a href="%s">%s<code>%s</code></a> %s%s%s</li>' % (
        GH % pid, img, pid, _html.escape(plain, quote=False), tail, ask)


#: PoC の節の最後の分類(ViEW の一覧に無い PoC)の名前。ViEW のページの言語 -> 名前。
POC_OTHER = {"ja": "そのほか", "en": "Other", "zh": "其他", "tw": "其他", "ko": "기타", "de": "Sonstiges"}


def _poc_sections(pocs: list, lang: str) -> list:
    """PoC を ViEW の一覧と同じ分類に分ける。``[(見出しの名前(HTML エスケープ前), [PoC の行(id 順)…])…]``。

    分類とその順は ViEW の台帳(``docs/view2026/exhibits.json``)の ``groups``、どの分類かは ``all`` の行の
    ``group``。``all`` に行が在り、かつ説明のテキストが公開されている(``_has_note``)PoC だけをその分類へ入れ、
    それ以外は最後の「そのほか」へ入れる(この決め方の理由は ``build_poc`` の説明)。PoC が 1 本も無い分類と、
    0 本の「そのほか」は返さない。台帳の ``groups`` に無い分類を指す行が在れば止める(黙って落とさない)。
    """
    data, _videos = _view_data()
    v = VIEW_LANG[lang]
    group_of = {row["id"]: row["group"] for row in data["all"]}
    names = [(g["id"], g["name"][v]) for g in data["groups"]]
    known = {gid for gid, _name in names}
    by, other = {}, []
    for r in sorted(pocs, key=lambda x: x["id"]):
        gid = group_of.get(r["id"])
        if gid is None or not _has_note(r["id"]):
            other.append(r)
            continue
        if gid not in known:
            raise RuntimeError("ViEW の台帳(exhibits.json)の groups に無い分類: %s(%s)" % (gid, r["id"]))
        by.setdefault(gid, []).append(r)
    out = [(name, by[gid]) for gid, name in names if gid in by]
    if other:
        out.append((POC_OTHER[v], other))
    return out


def build_poc(lang: str = "") -> str:
    """トップページの PoC の節。分類ごとの折り畳みリスト(``<details>``)。

    ★2026-11-30(作者、スマートフォンで見て): 「表がサイズ的に見づらい。折り畳みできるリスト化をした方がいい」
    「PoC ごとに小さい「?」マークがあるといい」。それまでは 2 列の表で、1 つのセルに最大 75 本を ``<br>`` で
    並べていた。素の HTML だけで書く(このページは GitHub 上でも表示され、そこでは button / style / script が
    落ちる)。途中に空行を置かない(GitHub は空行で HTML の塊を終え、残りを Markdown として読む)。
    小さな「?」は、絵つきのリンク(``_ask_link``)。GitHub 上では公開サイトへ飛び、公開サイトの中ではその場で欄が開く。

    ★分け方は ViEW の一覧(おまけページの「ぜんぶ見る」)と同じ(2026-11-30、公開前レビューの指摘を受けた作者の決定)。
    それまでは例の台帳(``examples2d.EXAMPLES``)の ``task`` 37 種で分けていて、「光学 (2)」の中身が複眼の 2 本だけ、
    「断層・3-D」と「断層」が別々、運転とコネクトームが「総合・そのほか (48)」に埋もれていた。

    * 分類とその並びは、ViEW の台帳(``docs/view2026/exhibits.json``)の ``groups`` の順。見出しはその言語の
      ``name``(HTML エスケープする)。分類の中は id 順。PoC が 1 本も無い分類(ロボットの 2 つなど)は出さない。
    * どの分類へ入れるか: 台帳の ``all`` に行が在り、**かつ**説明のテキスト(ja と en)が公開されている
      (``_has_note``。「?」を付けるかどうかと同じ判定)PoC は、その行の ``group`` の分類へ。それ以外
      (ViEW の一覧に無い PoC)は、最後の「そのほか」(``POC_OTHER``)へ。0 本なら「そのほか」は出さない。
    * なぜ ``all`` に在るかどうかだけで決めないか: 生の ``all`` には、ViEW で取り下げた PoC も載っている。公開の
      一覧は ``tools/gen_view2026_pages.py`` の ``public_data`` が、取り下げの台帳と Fullseye 使用の門で外して
      作り、説明のテキストは公開した物にだけ書かれる(古い物は消される)。ここではその結果(説明の有無)を読み、
      取り下げの台帳と門をもう一度読まない。公開の一覧と食い違わないことは、tests/test_top_page_2026_11_30.py が
      ``public_data`` から数え直して見る(この関数の中身を期待値に使わない)。
    """
    import html as _html
    import examples2d as EX

    title, intro, _cols, how = POC_L10N[lang]
    pocs = [r for r in EX.EXAMPLES if r["id"].startswith("poc_")]
    out = [PSTART, "", "## " + title.format(n=len(pocs)), "", intro + " " + how, ""]
    for name, rows in _poc_sections(pocs, lang):
        out += ['<details class="vpoc"><summary><b>%s</b> (%d)</summary>' % (_html.escape(name, quote=False), len(rows)),
                "<ul>"]
        out += [_poc_item(r, lang) for r in rows]
        out += ["</ul>", "</details>", ""]
    out += [PEND]
    return chr(10).join(out)

#: 言語 → (節題, 導入文, 表の見出し 3 つ, 検索の案内)
L10N = {
    "": ("オペレータを探す",
         "**{total:,} 本の op ノート**(呼び出し方・型の契約・HALCON 対応・文献・"
         "来歴)と **{nguide} 本の族ガイド**があります。次元ごとの入口:",
         ("次元", "op 数", "入口"),
         "名前で引くなら `py -3.11 imgevolve.py ops --search edge`、"
         "全 op の対応表は [OP_CATALOG.md](OP_CATALOG.md)、次元をまたぐ入口は [ops/INDEX.md](ops/INDEX.md)。"),
    "en": ("Find an operator",
           "**{total:,} per-operator notes** (call form, type contract, HALCON "
           "counterpart, references, provenance) and **{nguide} family guides**. "
           "Entry points by dimension:",
           ("dimension", "ops", "entry"),
           "Search by name with `py -3.11 imgevolve.py ops --search edge`; the "
           "full cross-library table is [OP_CATALOG.md](OP_CATALOG.md) and the cross-dimension entry point is [ops/INDEX.md](ops/INDEX.md)."),
    "zh": ("查找算子",
           "共有 **{total:,} 篇算子说明**(调用形式、类型契约、HALCON 对应、参考文献、"
           "来源)与 **{nguide} 篇族指南**。按维度的入口:",
           ("维度", "算子数", "入口"),
           "按名称检索用 `py -3.11 imgevolve.py ops --search edge`;"
           "全部算子的对照表见 [OP_CATALOG.md](OP_CATALOG.md)，跨维度入口见 [ops/INDEX.md](ops/INDEX.md)。"),
    "tw": ("尋找運算子",
           "共有 **{total:,} 篇運算子說明**(呼叫方式、型別契約、HALCON 對應、參考文獻、"
           "來源)與 **{nguide} 篇族群指南**。依維度的入口:",
           ("維度", "運算子數", "入口"),
           "依名稱搜尋請用 `py -3.11 imgevolve.py ops --search edge`;"
           "全部運算子的對照表見 [OP_CATALOG.md](OP_CATALOG.md)，跨維度入口見 [ops/INDEX.md](ops/INDEX.md)。"),
    "ko": ("연산자 찾기",
           "**{total:,}개의 연산자 노트**(호출 형식, 타입 계약, HALCON 대응, 참고문헌, "
           "출처)와 **{nguide}개의 패밀리 가이드**가 있습니다. 차원별 입구:",
           ("차원", "연산자 수", "입구"),
           "이름으로 찾으려면 `py -3.11 imgevolve.py ops --search edge`, "
           "전체 대응표는 [OP_CATALOG.md](OP_CATALOG.md), 차원을 가로지르는 입구는 [ops/INDEX.md](ops/INDEX.md)."),
    "de": ("Einen Operator finden",
           "**{total:,} Operator-Notizen** (Aufrufform, Typvertrag, HALCON-Pendant, "
           "Literatur, Provenienz) und **{nguide} Familien-Leitfäden**. "
           "Einstiegspunkte nach Dimension:",
           ("Dimension", "Ops", "Einstieg"),
           "Nach Namen suchen mit `py -3.11 imgevolve.py ops --search edge`; "
           "die vollständige Tabelle ist [OP_CATALOG.md](OP_CATALOG.md), der dimensionsübergreifende Einstieg [ops/INDEX.md](ops/INDEX.md)."),
}

#: 次元 → 短い説明(日本語のみ。他言語では次元名だけ出す)。
DIM_JA = {
    "2d": "進化する 2-D op(`fullseye.op.<名前>`)",
    "3d": "点群 / メッシュ / 体積 / SDF / 6-DoF",
    "optics": "レンズ・収差・光線追跡・照明設計",
    "annotate": "図注(軸・凡例・注記)",
    "reprconv": "表現の橋渡し(型と型のあいだ)",
    "gfx2d": "描画", "math": "数値・線形代数", "imgmetrics": "画質の指標",
    "piv": "粒子画像流速測定 + DIC", "blob": "2-D の連結成分解析",
    "dem": "地形", "acoustics": "音響", "quat": "四元数・単元信号",
    "photon": "光子計数 / dToF", "lightfield": "ライトフィールド",
    "tomography": "断層", "imgforensics": "改ざん検出",
    "shapestat": "形態統計", "videostream": "動画ストリーム",
    "astrostack": "天体スタック", "measure1d": "サブピクセル計測",
    "shape2d": "2-D の形の記述とワープ", "specular": "鏡面分離",
    "profile": "断面形状", "volcolor": "体積の色",
    "colortransport": "色の輸送", "interferometry": "干渉計",
    "motionmag": "モーション拡大", "rangedoppler": "FMCW レンジドップラー",
    "roughness": "表面粗さ", "cadmap": "CAD 対応づけ", "camview": "カメラの目",
    "planeconv": "平面の上の行き来",
    "solidconv": "平らな形と立体の行き来",
    "posetree": "座標の木",
}


def _records():
    """★`opdocs` の一次情報。**見つからなければ落とす**。

    最初の版は ``OD.records() if hasattr(OD, "records") else None`` と書いて
    いた。実体の名前は ``_records`` なので ``hasattr`` はいつも False になり、
    **表が空・「0 本の op ノート」と書かれた索引が 6 言語ぶん公開された**。
    在るものを無いことにする fail-soft は、この repo が繰り返し踏んでいる形
    (`feedback_failsoft_hides_permanently_dead_ops`)。名前が変わったら
    AttributeError で落ちるほうが良い。
    """
    recs, _idx2d, _op_fam, _fam_ops = OD._records()
    assert recs, "opdocs._records() が空 —— 台帳が読めていない"
    return recs


def _rows():
    """[(dim, n_ops, guide_stem or None)] を大きい順で返す。"""
    out = []
    counts = {}
    for r in _records():
        counts[r["dim"]] = counts.get(r["dim"], 0) + 1
    for dim in sorted(counts, key=lambda d: (-counts[d], d)):
        fam = None
        meta = OD.LEDGER_DIMS.get(dim)
        if meta:
            g = os.path.join(_ROOT, "docs", "ops", dim, "guides",
                             meta["family"] + ".md")
            if os.path.exists(g):
                fam = meta["family"]
        out.append((dim, counts[dim], fam))
    return out


def _note_substance():
    """★ノートが**実際に中身か**を数える(2026-09-06、ユーザーの指摘
    「生成物が正しいのか確かめて、中身が空とかなってたら意味ない」)。

    それまでの検査は「生成物と commit 済みが一致するか」しか見ておらず、
    **生成器が空を吐いても両方が空で一致して緑**になった。構造(見出しや
    frontmatter)が揃っていることと、読んで役に立つことは別なので、
    分けて数える。

    返り値 (総数, 実行できる例が 1 本以上, 使い方が 120 字以上)。
    """
    import glob
    total = ex = use = 0
    base = os.path.join(_ROOT, "docs", "ops")
    for q in glob.glob(os.path.join(base, "**", "*.md"), recursive=True):
        qq = q.replace("\\", "/")
        # ★2026-10-07: 言語版の目次 INDEX.<lang>.md もノートではない(以前は 5 本を数えて 3089 本を 3094 本と書いていた)
        if "/guides/" in qq or re.fullmatch(r"(INDEX|SAMPLES)(\.[a-z]{2})?\.md", os.path.basename(q)):
            continue
        total += 1
        txt = io.open(q, encoding="utf-8").read()
        if "## 実行できる例" in txt:
            body = txt.split("## 実行できる例", 1)[1].split(chr(10) + "## ")[0]
            if "](../" in body:
                ex += 1
        if "## 使い方" in txt:
            body = txt.split("## 使い方", 1)[1].split(chr(10) + "## ")[0]
            if len(body.strip()) >= 120:
                use += 1
    return total, ex, use


def ledger_names() -> set:
    """型つき台帳の op 名(``docs/OP_INDEX.json`` の ledger 層 = ``fullseye.list_ops`` の ledger 層)。

    索引から読む: ``list_ops`` は鎖の後段(gen_mcp_data)が書く ``op_knob.json`` も読むので、ここで呼ぶと
    regen_all の順序の検査が落ちる。中身が同じことは tests/test_redteam2_claims_2026_11_05.py が見る。
    """
    import json
    with open(os.path.join(_ROOT, "docs", "OP_INDEX.json"), encoding="utf-8") as fh:
        return {o["name"] for o in json.load(fh)["ops"] if o["tier"] == "ledger"}


def _honest(lang: str) -> str:
    """**網羅していないことを索引そのものに書く。** 数は毎回数え直す。

    2026-09-06 にユーザーから「全 op を網羅してない。」と指摘された。実測で
    ノートは進化 registry と型つき台帳をほぼ覆うが、**1 行ファサード
    ``fullseye.<名前>`` から見ると半分**しか無い(残りは補助関数・クラス・
    再輸出モジュールを含む)。数字を出さずに「全 op」と書かないこと。
    """
    import fullseye as fs
    import ops as _ops

    # ★ノートの集合は**台帳から**取る(ファイルを数え上げない)。
    # 2026-09-06 の敵対的レビュー(Codex)で、ファイルを glob して stem を
    # 数える版が `docs/ops/SAMPLES.md`(op ノートではない)を 1 本混ぜており、
    # 索引は 1,842、RAG ガイドは 1,843 と**食い違う数を同時に公開**していた。
    # ノートは records から 1:1 で生成されるので、records の名前が「ノートの
    # ある名前」の定義そのもの。ファイルとの一致は
    # `tests/test_docs_index_reachable.py` が別に見る(消えた/余った を検出)。
    noted = {r["name"] for r in _records()}
    reg = {getattr(o, "name", str(o)) for o in _ops.REGISTRY}
    # ★2026-11-05(敵対的検証 第 2 巡 D5b): 分母を ``typed_catalog.catalog()`` から取っていた
    #   (2832)。あれは**連鎖ファザーと registry の橋の型カタログ**で、台帳ではない —— 台帳に無い
    #   complexops 12 本(cx_fft 等、op_run は断る)を含み、ファザーに向かないファイル I/O 31 本を
    #   含まない。README 冒頭の「2,846 in the typed ledgers」、OP_INDEX の ledger 層、op_run が
    #   引ける集合と同じ ``list_ops`` の ledger 層で数える(同じ問いに 2 つの分母を出さない)。
    led = ledger_names()
    # ★`dir(fullseye)` ではなく `__all__`。dir はモジュール属性(os / sys /
    # warnings / annotations)を含み、しかも**他のテストが import した後は
    # 1 つ増える**(1094 → 1095)ので、全体スイートでだけドリフト門が落ちた
    # (2026-09-06)。公開面はファサードが `__all__` で宣言している 1,091 名。
    fac = set(fs.__all__)
    t = {"": "**網羅の実測**: 進化 op {r[1]}/{r[0]}、型つき台帳 {l[1]}/{l[0]}、"
             "1 行ファサード `fullseye.<名前>` {f[1]}/{f[0]}。"
             "**ファサード側はまだ半分**(残りは補助関数・クラス・再輸出モジュール)。",
         "en": "**Measured coverage**: evolvable ops {r[1]}/{r[0]}, typed ledger "
               "{l[1]}/{l[0]}, one-line facade `fullseye.<name>` {f[1]}/{f[0]} — "
               "**the facade is only half covered** (the rest are helpers, classes "
               "and re-exported modules).",
         "zh": "**实测覆盖**: 演化算子 {r[1]}/{r[0]}、类型化台账 {l[1]}/{l[0]}、"
               "单行门面 `fullseye.<名称>` {f[1]}/{f[0]} —— **门面侧仅覆盖一半**。",
         "tw": "**實測涵蓋**: 演化運算子 {r[1]}/{r[0]}、型別台帳 {l[1]}/{l[0]}、"
               "單行門面 `fullseye.<名稱>` {f[1]}/{f[0]} —— **門面側僅涵蓋一半**。",
         "ko": "**실측 커버리지**: 진화 연산자 {r[1]}/{r[0]}, 타입 원장 {l[1]}/{l[0]}, "
               "한 줄 파사드 `fullseye.<이름>` {f[1]}/{f[0]} — **파사드는 아직 절반**.",
         "de": "**Gemessene Abdeckung**: evolvierbare Ops {r[1]}/{r[0]}, typisiertes "
               "Ledger {l[1]}/{l[0]}, Fassade `fullseye.<name>` {f[1]}/{f[0]} — "
               "**die Fassade ist erst zur Hälfte abgedeckt**."}
    n, ex, use = _note_substance()
    sub = {"": "**ノートの中身の実測**: %d 本のうち、実行できる例が付いているのは "
               "**%d 本**(%d 本は例ゼロ)、使い方の説明が 120 字以上あるのは "
               "**%d 本**(%d 本は 1 行の要約だけ)。構造(呼び出し・型・"
               "次に繋がる op)は %d 本すべてにある。",
           "en": "**Measured substance**: of %d notes, **%d** link at least one "
                 "runnable example (%d have none) and **%d** have a usage section "
                 "of 120+ characters (%d are a one-line summary). The structure "
                 "(call form, types, ops that chain next) is present in all %d.",
           "zh": "**内容实测**: %d 篇中，附有可运行示例的 **%d** 篇(%d 篇没有)，"
                 "用法说明 120 字以上的 **%d** 篇(%d 篇仅一行)。"
                 "结构(调用形式、类型、可衔接算子)%d 篇全有。",
           "tw": "**內容實測**: %d 篇中，附有可執行範例的 **%d** 篇(%d 篇沒有)，"
                 "用法說明 120 字以上的 **%d** 篇(%d 篇僅一行)。"
                 "結構(呼叫形式、型別、可銜接運算子)%d 篇全有。",
           "ko": "**내용 실측**: %d건 중 실행 가능한 예제가 붙은 것은 **%d**건"
                 "(%d건은 없음), 사용법이 120자 이상인 것은 **%d**건"
                 "(%d건은 한 줄 요약). 구조(호출 형식·타입·다음 연산자)는 %d건 모두.",
           "de": "**Gemessener Inhalt**: von %d Notizen verweisen **%d** auf "
                 "mindestens ein lauffähiges Beispiel (%d ohne), **%d** haben einen "
                 "Nutzungsabschnitt ab 120 Zeichen (%d nur eine Zeile). Die Struktur "
                 "(Aufrufform, Typen, anschließbare Ops) haben alle %d."}
    line = t[lang].format(r=(len(reg), len(reg & noted)),
                          l=(len(led), len(led & noted)),
                          f=(len(fac), len(fac & noted)))
    return line + chr(10) + chr(10) + (sub[lang] % (n, ex, n - ex, use, n - use, n))


#: ★索引は人だけでなく **AI の検索面**でもある(2026-09-06 のユーザーの指摘
#: 「索引って RAG としても使われる部分だよね?」)。op ノートは AI コーディング
#: 支援の検索コーパスを兼ねるので、**機械が読む入口**を索引に明示する。
#: 半分しか無いものを「全 op」と書くと、RAG は残り半分について自信満々に
#: 間違える —— だから `_honest()` の実測行はこの節から外さない。
RAG_L10N = {
    "": "**AI から引くなら**: 機械可読の索引 [`OP_INDEX.json`](OP_INDEX.json)、"
        "使い方は [AI_RAG_GUIDE.md](AI_RAG_GUIDE.md)"
        "(`pip install fullseye` → `fullseye-rag search \"エッジ\"`、"
        "Claude Code なら `py -3.11 tools/setup_claude_rag.py`)。",
    "en": "**Retrieving from an AI assistant**: the machine-readable index is "
          "[`OP_INDEX.json`](OP_INDEX.json); how to use it is in "
          "[AI_RAG_GUIDE.en.md](AI_RAG_GUIDE.en.md) "
          "(`pip install fullseye`, then `fullseye-rag search \"edge\"`).",
    "zh": "**供 AI 检索**: 机器可读索引 [`OP_INDEX.json`](OP_INDEX.json)，"
          "用法见 [AI_RAG_GUIDE.zh.md](AI_RAG_GUIDE.zh.md)（`pip install fullseye`，然后运行 `fullseye-rag search \"edge\"`）。",
    "tw": "**供 AI 檢索**: 機器可讀索引 [`OP_INDEX.json`](OP_INDEX.json)，"
          "用法見 [AI_RAG_GUIDE.tw.md](AI_RAG_GUIDE.tw.md)（`pip install fullseye`，再執行 `fullseye-rag search \"edge\"`）。",
    "ko": "**AI 검색용**: 기계가 읽는 색인 [`OP_INDEX.json`](OP_INDEX.json), "
          "사용법은 [AI_RAG_GUIDE.ko.md](AI_RAG_GUIDE.ko.md) (`pip install fullseye`, `fullseye-rag search \"edge\"`).",
    "de": "**Abruf durch KI-Assistenten**: der maschinenlesbare Index ist "
          "[`OP_INDEX.json`](OP_INDEX.json), die Anleitung steht in "
          "[AI_RAG_GUIDE.de.md](AI_RAG_GUIDE.de.md) (`pip install fullseye`, dann `fullseye-rag search \"edge\"`).",
}


def build(lang: str = "") -> str:
    title, intro, cols, tail = L10N[lang]
    rows = _rows()
    total = sum(n for _, n, _ in rows)
    nguide = _nguide()
    out = [START, "", "## " + title, "",
           intro.format(total=total, nguide=nguide), "",
           _honest(lang), "",
           "| %s | %s | %s |" % cols, "|---|---:|---|"]
    for dim, n, fam in rows:
        entry = "[INDEX](ops/%s/INDEX.md)" % dim
        if fam:
            entry += " · [%s](ops/%s/guides/%s.md)" % (
                "ガイド" if lang == "" else "guide", dim, fam)
        note = (" — " + DIM_JA[dim]) if (lang == "" and dim in DIM_JA) else ""
        out.append("| `%s`%s | %d | %s |" % (dim, note, n, entry))
    out += ["", tail, "", RAG_L10N[lang], "", END]
    return chr(10).join(out)



# --------------------------------------------------------------------------- #
# C / C++ から使う —— トップページに、対応コンパイラ・最小例・ビルド手順への入口を置く   #
# --------------------------------------------------------------------------- #
CSTART, CEND = "<!-- capi:start -->", "<!-- capi:end -->"
#: C SDK の台帳(tools/gen_c_api_ops.py の生成物)。C から呼べる op の数はここから読む。
CAPI_OPS_JSON = os.path.join(_ROOT, "fullseye", "data", "C_API_OPS.json")
#: トップページに差し込む最小の例(実物)の置き場。横の CMakeLists.txt はリンクだけにする(差し込まない: その 1 行目の
#: cmake_minimum_required の版は「宣言した下限」で、その版で確かめたという意味ではない)。
CAPI_EXAMPLE_DIR = ("examples", "c_api", "hello_c")
CAPI_TREE = "https://github.com/furuse-kazufumi/fullseye/tree/master/examples/c_api"
CAPI_BLOB = "https://github.com/furuse-kazufumi/fullseye/blob/master/examples/c_api"
#: ビルドの 3 行(docs/C_API.md の「5 分で動かす」と同じ行。試験が一致を見る)。
CAPI_BUILD = ("pip install fullseye",
              'cmake -S . -B build -Dfullseye_DIR="$(python -m fullseye.sdk --cmakedir)"',
              "cmake --build build")
#: 実測の版と日付。正本は docs/C_API.md の「対応コンパイラと確認の状況」(その元は 2026-11-30 の実測の報告)。
#: tests/test_top_page_capi_2026_11_30.py が、ここの値が 1 つ残らず C_API.md のその節に在ることを見る。
CAPI_FACTS = {"date": "2026-11-30", "msvc0": "19.38", "msvc1": "19.44", "gcc": "16.1.0", "python": "3.11.9",
              "pybind11": "2.13.6", "cmake": "4.4.1", "release": "1.3.11", "fix_release": "1.2.1",
              "old_release": "1.2.0", "bad_cmake": "3.31"}

#: 言語 -> 節の文言。``rows`` は確認済みのコンパイラの表(環境, コンパイラ, 確かめ方)。Windows 11 x64 の行は版と日付を
#: 必ず持ち、「CI」と書かない(版つきの確認は手元 1 台の実測)。CI の行(windows-2022)は版を書かない(job が見るのは
#: ランナーに入っている版)。★2026-12-01(作者:「それはアピールできる要素なのよ」): PR #384 で windows-2022 の job
#: (MSVC と MinGW-w64 gcc)が push と PR のたびに走るようになったので、表に CI の行を足した。
#: 日本語の文書へのリンクには、ほかの言語では ``_(ja)_`` を添える(docmap と同じ印)。
#: ``intro`` は 3 文まで: 何であるか(開発用のプレビュー SDK。ViEW の表紙・C_API.md の冒頭と同じ位置づけ)・Python が
#: 要ること・DLL を配らないこと。``c_summary`` は折り畳みの見出しで、素の文字だけ(``<summary>`` の中の Markdown は
#: GitHub では解釈されない)。``c_lead`` は折り畳みの中の、例の前の 1 文。
#: 文言を変えたら、tests/test_top_page_capi_2026_11_30.py の指紋を、実測の報告の「書いてはいけないこと」に照らして
#: 読み直してから打ち直すこと。
CAPI_L10N = {
    "": {
        "h": "C / C++ から使う",
        "intro": "Fullseye の op のうち **{n}** 個(C SDK の台帳 {total} 行中)を C の関数として呼べる、開発用のプレビュー SDK "
                 "です(C++ には RAII の薄い層 `fullseye.hpp`)。pybind11 で **CPython 3.11 を同じプロセスに埋め込む**方式"
                 "なので、ビルドにも実行にも、Fullseye を入れた Python 3.11 の環境が要ります(Python 無しでは動きません)。"
                 "DLL は配りません —— ヘッダ・ブリッジのソース・CMake の設定が `pip install fullseye` に入っていて、"
                 "利用者のコンパイラでビルドします。",
        "build": "ビルドは 3 行です:",
        "c_summary": "最小の C の例を開く(hello.c の実物、{lines} 行)",
        "c_lead": "[`examples/c_api/hello_c/hello.c`]({blob}/hello_c/hello.c) の実物です。同じフォルダの "
                  "[`CMakeLists.txt`]({blob}/hello_c/CMakeLists.txt) と一緒に写して使います。",
        "cols": ("環境", "コンパイラ", "確かめ方"),
        "rows": (("Linux", "GCC", "CI が push と PR のたびにビルド・実行し、Python と照合"),
                 ("Windows(CI の windows-2022)", "MSVC(Visual Studio 2022)・MinGW-w64 gcc(ランナーに入っている版)",
                  "CI が push と PR のたびにビルド・実行し、Python と照合"),
                 ("Windows 11 x64", "MSVC {msvc0}・{msvc1}(Visual Studio 2022 / Build Tools 2022、Release と Debug)",
                  "{date} に 1 台で実測: ビルド・実行し、出力が Python と一致"),
                 ("Windows 11 x64", "MinGW-w64 gcc {gcc}(WinLibs、UCRT)", "同上")),
        "cond": "実測の条件は CPython {python} x64・pybind11 {pybind11}・CMake {cmake}。{fix_release} からは、Visual Studio 2022 "
                "に同梱の CMake {bad_cmake} でも configure できます({old_release} を Windows で使うときは **CMake 4 系**で。"
                "回避の仕方と、まだ確かめていない環境は [C_API.md](C_API.md#compilers) に)。",
        "links": ("使い方の全文(対応コンパイラ・Windows の手順・うまく動かないとき): [C_API.md](C_API.md)",
                  "C から呼べる op の一覧: [C_API_OPS.md](C_API_OPS.md)",
                  "そのまま写して使える例: [examples/c_api]({tree}) —— C は [hello_c]({tree}/hello_c)、C++ は "
                  "[hello_cpp]({tree}/hello_cpp)、Studio で保存したパイプラインを C++ から動かす例は "
                  "[hello_pipeline]({tree}/hello_pipeline)"),
    },
    "en": {
        "h": "Use it from C / C++",
        "intro": "A preview development SDK: **{n}** Fullseye operators (of the {total} rows in the C SDK ledger) can be "
                 "called as C functions, and C++ gets a thin RAII layer, `fullseye.hpp`. It **embeds CPython 3.11 in the "
                 "same process** through pybind11, so building and running both need a Python 3.11 environment with "
                 "Fullseye installed (it does not run without Python). No DLL is shipped: the headers, the bridge source "
                 "and the CMake config come with `pip install fullseye`, and your own compiler builds the bridge.",
        "build": "Three lines build it:",
        "c_summary": "Show the smallest C program (the real hello.c, {lines} lines)",
        "c_lead": "This is the real [`examples/c_api/hello_c/hello.c`]({blob}/hello_c/hello.c); copy it together with "
                  "the [`CMakeLists.txt`]({blob}/hello_c/CMakeLists.txt) beside it.",
        "cols": ("platform", "compiler", "how it was checked"),
        "rows": (("Linux", "GCC", "CI builds, runs and compares with Python on every push and pull request"),
                 ("Windows (CI, windows-2022)", "MSVC (Visual Studio 2022) and MinGW-w64 gcc (the versions on the runner)",
                  "CI builds, runs and compares with Python on every push and pull request"),
                 ("Windows 11 x64", "MSVC {msvc0} and {msvc1} (Visual Studio 2022 / Build Tools 2022, Release and Debug)",
                  "measured on one PC on {date}: built, run, output identical to Python"),
                 ("Windows 11 x64", "MinGW-w64 gcc {gcc} (WinLibs, UCRT)", "same")),
        "cond": "Measured with CPython {python} x64, pybind11 {pybind11} and CMake {cmake}. From {fix_release}, the CMake "
                "{bad_cmake} bundled with Visual Studio 2022 configures too (with {old_release} on Windows, use "
                "**CMake 4.x**; the workaround and the environments not verified yet are listed in "
                "[C_API.md](C_API.md#compilers) _(ja)_).",
        "links": ("Full guide (compilers, the Windows steps, troubleshooting): [C_API.md](C_API.md) _(ja)_",
                  "Operators callable from C: [C_API_OPS.md](C_API_OPS.md)",
                  "Examples to copy: [examples/c_api]({tree}) — C: [hello_c]({tree}/hello_c), C++: "
                  "[hello_cpp]({tree}/hello_cpp), a pipeline saved in Studio run from C++: "
                  "[hello_pipeline]({tree}/hello_pipeline)"),
    },
    "zh": {
        "h": "从 C / C++ 调用",
        "intro": "这是开发用的预览版 SDK：Fullseye 的算子中有 **{n}** 个（C SDK 台账共 {total} 行）可以作为 C 函数调用，"
                 "C++ 另有一层薄的 RAII 封装 `fullseye.hpp`。SDK 通过 pybind11 **在同一进程内嵌入 CPython 3.11**，"
                 "因此构建和运行都需要装有 Fullseye 的 Python 3.11 环境（没有 Python 无法运行）。不发布 DLL：头文件、"
                 "桥接源码和 CMake 配置随 `pip install fullseye` 一起安装，由使用者自己的编译器构建。",
        "build": "构建分三行：",
        "c_summary": "展开最小的 C 示例（hello.c 原文，{lines} 行）",
        "c_lead": "这是 [`examples/c_api/hello_c/hello.c`]({blob}/hello_c/hello.c) 的原文；请连同同一目录下的 "
                  "[`CMakeLists.txt`]({blob}/hello_c/CMakeLists.txt) 一起复制使用。",
        "cols": ("环境", "编译器", "确认方式"),
        "rows": (("Linux", "GCC", "CI 在每次 push 和 PR 时构建、运行并与 Python 比对"),
                 ("Windows（CI，windows-2022）", "MSVC（Visual Studio 2022）、MinGW-w64 gcc（运行器上的版本）",
                  "CI 在每次 push 和 PR 时构建、运行并与 Python 比对"),
                 ("Windows 11 x64", "MSVC {msvc0}、{msvc1}（Visual Studio 2022 / Build Tools 2022，Release 与 Debug）",
                  "{date} 在一台 PC 上实测：构建、运行，输出与 Python 一致"),
                 ("Windows 11 x64", "MinGW-w64 gcc {gcc}（WinLibs，UCRT）", "同上")),
        "cond": "实测条件为 CPython {python} x64、pybind11 {pybind11}、CMake {cmake}。自 {fix_release} 起，Visual Studio 2022 "
                "自带的 CMake {bad_cmake} 也能完成 configure（在 Windows 上使用 {old_release} 时，请用 **CMake 4 系列**；"
                "规避方法与尚未确认的环境见 [C_API.md](C_API.md#compilers) _(ja)_）。",
        "links": ("完整用法（支持的编译器、Windows 步骤、故障排查）：[C_API.md](C_API.md) _(ja)_",
                  "可从 C 调用的算子一览：[C_API_OPS.md](C_API_OPS.md)",
                  "可直接复制使用的示例：[examples/c_api]({tree}) —— C：[hello_c]({tree}/hello_c)，C++："
                  "[hello_cpp]({tree}/hello_cpp)，从 C++ 运行 Studio 保存的流水线："
                  "[hello_pipeline]({tree}/hello_pipeline)"),
    },
    "tw": {
        "h": "從 C / C++ 呼叫",
        "intro": "這是開發用的預覽版 SDK：Fullseye 的運算子中有 **{n}** 個（C SDK 台帳共 {total} 列）可以當作 C 函式呼叫，"
                 "C++ 另有一層薄的 RAII 封裝 `fullseye.hpp`。SDK 透過 pybind11 **在同一行程內嵌入 CPython 3.11**，"
                 "因此建置與執行都需要裝有 Fullseye 的 Python 3.11 環境（沒有 Python 無法執行）。不發布 DLL：標頭檔、"
                 "橋接原始碼與 CMake 設定隨 `pip install fullseye` 一起安裝，由使用者自己的編譯器建置。",
        "build": "建置分三行：",
        "c_summary": "展開最小的 C 範例（hello.c 原文，{lines} 行）",
        "c_lead": "這是 [`examples/c_api/hello_c/hello.c`]({blob}/hello_c/hello.c) 的原文；請連同同一資料夾下的 "
                  "[`CMakeLists.txt`]({blob}/hello_c/CMakeLists.txt) 一起複製使用。",
        "cols": ("環境", "編譯器", "確認方式"),
        "rows": (("Linux", "GCC", "CI 在每次 push 與 PR 時建置、執行並與 Python 比對"),
                 ("Windows（CI，windows-2022）", "MSVC（Visual Studio 2022）、MinGW-w64 gcc（執行器上的版本）",
                  "CI 在每次 push 與 PR 時建置、執行並與 Python 比對"),
                 ("Windows 11 x64", "MSVC {msvc0}、{msvc1}（Visual Studio 2022 / Build Tools 2022，Release 與 Debug）",
                  "{date} 在一台 PC 上實測：建置、執行，輸出與 Python 一致"),
                 ("Windows 11 x64", "MinGW-w64 gcc {gcc}（WinLibs，UCRT）", "同上")),
        "cond": "實測條件為 CPython {python} x64、pybind11 {pybind11}、CMake {cmake}。自 {fix_release} 起，Visual Studio 2022 "
                "內附的 CMake {bad_cmake} 也能完成 configure（在 Windows 上使用 {old_release} 時，請用 **CMake 4 系列**；"
                "迴避方法與尚未確認的環境見 [C_API.md](C_API.md#compilers) _(ja)_）。",
        "links": ("完整用法（支援的編譯器、Windows 步驟、疑難排解）：[C_API.md](C_API.md) _(ja)_",
                  "可從 C 呼叫的運算子一覽：[C_API_OPS.md](C_API_OPS.md)",
                  "可直接複製使用的範例：[examples/c_api]({tree}) —— C：[hello_c]({tree}/hello_c)，C++："
                  "[hello_cpp]({tree}/hello_cpp)，從 C++ 執行 Studio 儲存的管線："
                  "[hello_pipeline]({tree}/hello_pipeline)"),
    },
    "ko": {
        "h": "C / C++에서 사용하기",
        "intro": "Fullseye의 연산자 가운데 **{n}**개(C SDK 대장 {total}행 중)를 C 함수로 호출할 수 있는 개발용 프리뷰 "
                 "SDK입니다(C++에는 얇은 RAII 계층 `fullseye.hpp`). pybind11로 **CPython 3.11을 같은 프로세스에 "
                 "임베드**하는 방식이므로, 빌드와 실행 모두에 Fullseye가 설치된 Python 3.11 환경이 필요합니다"
                 "(Python 없이는 동작하지 않습니다). DLL은 배포하지 않으며, 헤더·브리지 소스·CMake 설정이 "
                 "`pip install fullseye`에 들어 있어 사용자의 컴파일러로 빌드합니다.",
        "build": "빌드는 세 줄입니다:",
        "c_summary": "가장 작은 C 예제 펼치기(hello.c 원본, {lines}줄)",
        "c_lead": "[`examples/c_api/hello_c/hello.c`]({blob}/hello_c/hello.c) 원본 그대로입니다. 같은 폴더의 "
                  "[`CMakeLists.txt`]({blob}/hello_c/CMakeLists.txt)와 함께 복사해 사용합니다.",
        "cols": ("환경", "컴파일러", "확인 방법"),
        "rows": (("Linux", "GCC", "CI가 push와 PR마다 빌드·실행하고 Python과 대조"),
                 ("Windows(CI, windows-2022)", "MSVC(Visual Studio 2022)·MinGW-w64 gcc(러너에 설치된 버전)",
                  "CI가 push와 PR마다 빌드·실행하고 Python과 대조"),
                 ("Windows 11 x64", "MSVC {msvc0}·{msvc1}(Visual Studio 2022 / Build Tools 2022, Release와 Debug)",
                  "{date}에 PC 1대에서 실측: 빌드·실행하고 출력이 Python과 일치"),
                 ("Windows 11 x64", "MinGW-w64 gcc {gcc}(WinLibs, UCRT)", "위와 같음")),
        "cond": "실측 조건은 CPython {python} x64, pybind11 {pybind11}, CMake {cmake}입니다. {fix_release}부터는 "
                "Visual Studio 2022에 포함된 CMake {bad_cmake}로도 configure할 수 있습니다(Windows에서 {old_release} "
                "버전을 쓸 때는 **CMake 4 계열**을 사용하세요. 우회 방법과 아직 확인하지 않은 환경은 "
                "[C_API.md](C_API.md#compilers) _(ja)_ 참고).",
        "links": ("전체 사용법(지원 컴파일러, Windows 절차, 문제 해결): [C_API.md](C_API.md) _(ja)_",
                  "C에서 호출할 수 있는 연산자 목록: [C_API_OPS.md](C_API_OPS.md)",
                  "그대로 복사해 쓸 수 있는 예제: [examples/c_api]({tree}) — C: [hello_c]({tree}/hello_c), C++: "
                  "[hello_cpp]({tree}/hello_cpp), Studio에서 저장한 파이프라인을 C++에서 실행: "
                  "[hello_pipeline]({tree}/hello_pipeline)"),
    },
    "de": {
        "h": "Aus C / C++ verwenden",
        "intro": "Ein Entwicklungs-SDK im Vorschaustatus: **{n}** Fullseye-Operatoren (von {total} Zeilen des "
                 "C-SDK-Registers) lassen sich als C-Funktionen aufrufen, für C++ gibt es eine dünne RAII-Schicht, "
                 "`fullseye.hpp`. Das SDK **bettet CPython 3.11 über pybind11 in denselben Prozess ein**; zum Bauen und "
                 "zum Ausführen ist daher eine Python-3.11-Umgebung mit installiertem Fullseye nötig (ohne Python läuft "
                 "es nicht). Es wird keine DLL ausgeliefert: Header, Bridge-Quelltext und CMake-Konfiguration kommen mit "
                 "`pip install fullseye`, und Ihr eigener Compiler baut die Bridge.",
        "build": "Gebaut wird in drei Zeilen:",
        "c_summary": "Das kleinste C-Programm anzeigen (die echte hello.c, {lines} Zeilen)",
        "c_lead": "Dies ist die echte Datei [`examples/c_api/hello_c/hello.c`]({blob}/hello_c/hello.c); zusammen mit der "
                  "[`CMakeLists.txt`]({blob}/hello_c/CMakeLists.txt) daneben kopieren.",
        "cols": ("Umgebung", "Compiler", "Art der Prüfung"),
        "rows": (("Linux", "GCC", "CI baut, startet und vergleicht mit Python bei jedem Push und Pull Request"),
                 ("Windows (CI, windows-2022)", "MSVC (Visual Studio 2022) und MinGW-w64 gcc (die Versionen des Runners)",
                  "CI baut, startet und vergleicht mit Python bei jedem Push und Pull Request"),
                 ("Windows 11 x64", "MSVC {msvc0} und {msvc1} (Visual Studio 2022 / Build Tools 2022, Release und Debug)",
                  "am {date} auf einem PC gemessen: gebaut, ausgeführt, Ausgabe identisch mit Python"),
                 ("Windows 11 x64", "MinGW-w64 gcc {gcc} (WinLibs, UCRT)", "wie oben")),
        "cond": "Gemessen mit CPython {python} x64, pybind11 {pybind11} und CMake {cmake}. Ab {fix_release} lässt sich "
                "auch mit dem in Visual Studio 2022 enthaltenen CMake {bad_cmake} konfigurieren (mit {old_release} unter "
                "Windows bitte **CMake 4.x** verwenden; Abhilfe und die noch nicht geprüften Umgebungen stehen in "
                "[C_API.md](C_API.md#compilers) _(ja)_).",
        "links": ("Vollständige Anleitung (Compiler, Schritte unter Windows, Fehlersuche): [C_API.md](C_API.md) _(ja)_",
                  "Aus C aufrufbare Operatoren: [C_API_OPS.md](C_API_OPS.md)",
                  "Beispiele zum Kopieren: [examples/c_api]({tree}) — C: [hello_c]({tree}/hello_c), C++: "
                  "[hello_cpp]({tree}/hello_cpp), eine in Studio gespeicherte Pipeline aus C++ ausführen: "
                  "[hello_pipeline]({tree}/hello_pipeline)"),
    },
}


def _capi_counts() -> tuple:
    """C SDK の台帳の (C から呼べる op の数, 台帳の行数)。ページの数は手で書かず、ここから差し込む。

    台帳の要約の数(``n_callable`` / ``n_ops``)と行の数が食い違えば止める(片方だけ古い台帳を写さない)。
    """
    import json
    with io.open(CAPI_OPS_JSON, encoding="utf-8") as f:
        ledger = json.load(f)
    n, total = ledger["n_callable"], ledger["n_ops"]
    if n != sum(1 for row in ledger["ops"] if row["callable"]) or total != len(ledger["ops"]) or not 0 < n <= total:
        raise RuntimeError("C_API_OPS.json: n_callable / n_ops が行の数と合わない —— py -3.11 tools/gen_c_api_ops.py")
    return n, total


def _capi_example(name: str) -> str:
    """最小の例の実物(``examples/c_api/hello_c/<name>``)。写して手で書かない —— 例を直せばページも変わる。

    このページは Jekyll が Liquid として読むので、二重の波括弧などの印を含む例は止める(黙って崩れたページを出さない)。
    コードの囲み(バッククォート 3 つ)を含む例も止める。
    """
    with io.open(os.path.join(_ROOT, *CAPI_EXAMPLE_DIR, name), encoding="utf-8", newline="") as f:
        text = f.read().replace(chr(13) + chr(10), chr(10)).strip(chr(10))
    for mark in ("{" + "{", "{" + "%", "`" * 3):
        if mark in text:
            raise RuntimeError("%s に %r が在る(トップページに差し込めない)" % (name, mark))
    if not text.strip():
        raise RuntimeError("%s が空" % name)
    return text


def build_capi(lang: str = "") -> str:
    """トップページの「C / C++ から使う」の節。

    ★2026-11-30(作者): 「C/C++関連の説明がちょっと少ないな」「msvcとgccの両方から呼べるはずだよね」
    「C/C++SDKの使い方とかも載ってると良いね」。それまでサイト上の説明は、ViEW の表紙の 1 文と、文書地図の表の
    3 行だけで、対応コンパイラ・最小例・ビルド手順への入口がトップページに無かった。

    * 何ができるか(pybind11 で CPython を埋め込む方式で、実行にも Python が要ることを先に書く)、ビルドの 3 行、
      確認済みのコンパイラの短い表、最小の C の例(折り畳み)、入口のリンク。
    * ★2026-11-30(作者・独立レビュー): トップページは「一目で分かる」が方針。見えている所は、説明 3 文・ビルドの
      3 行・コンパイラの表と条件・リンクに抑え、40 行を超える C の例は ``<details markdown="1">`` に畳む
      (前後に空行。GitHub でも Jekyll の kramdown でも開閉できる形で、docs/view2026/index.md と同じ書き方)。
      説明の最初の文で「開発用のプレビュー SDK」と位置づける(ViEW の表紙・C_API.md の冒頭と同じ)。
    * 例は ``examples/c_api/hello_c/hello.c`` の実物を読んで差し込む(行数も実物から数える)。op の数は C SDK の
      台帳から読む。
    * 表の版と日付(``CAPI_FACTS``)は 2026-11-30 の実測の物で、正本は docs/C_API.md。版を書かずに「MSVC で動く」
      「MinGW で動く」とは書かない。確かめていない環境(MSYS2・ARM64・Python 3.12 以降など)はここに並べず、
      C_API.md の一覧へ送る。
    * 折り畳みの 3 つのタグ(details / summary)のほかは、素の Markdown だけ(このページは GitHub 上でも表示される)。
    """
    t = CAPI_L10N[lang]
    n, total = _capi_counts()
    example = _capi_example("hello.c")
    facts = dict(CAPI_FACTS, tree=CAPI_TREE, blob=CAPI_BLOB, lines=example.count(chr(10)) + 1)
    fence = "`" * 3
    out = [CSTART, "", "## " + t["h"], "", t["intro"].format(n=n, total=total), "", t["build"], "",
           fence + "text", *CAPI_BUILD, fence, "",
           "| %s | %s | %s |" % t["cols"], "|---|---|---|"]
    out += ["| %s | %s | %s |" % tuple(cell.format(**facts) for cell in row) for row in t["rows"]]
    summary = t["c_summary"].format(**facts)
    if any(mark in summary for mark in "`*_[]<>&"):
        raise RuntimeError("折り畳みの見出しは素の文字だけにする(Markdown も HTML も書かない): %r" % summary)
    out += ["", t["cond"].format(**facts), "",
            '<details markdown="1">', "<summary>%s</summary>" % summary, "",
            t["c_lead"].format(**facts), "", fence + "c", example, fence, "", "</details>", ""]
    out += ["- " + line.format(**facts) for line in t["links"]]
    out += ["", CEND]
    return chr(10).join(out)


def place_capi(text: str, block: str) -> str:
    """「C / C++ から使う」の節を入れ直す: 「オペレータを探す」の節(``<!-- ops-index:end -->``)の直後。

    置き場所の正本はここ(``place_showcase`` と同じ作り): 生成のたびに節を抜いてから入れ直すので、手で動かしても戻る。
    """
    nl = chr(10)
    if text.count(CSTART) != text.count(CEND) or text.count(CSTART) > 1:
        raise RuntimeError("capi の目印の数が合わない(start %d / end %d)" % (text.count(CSTART), text.count(CEND)))
    if CSTART in text:
        head, rest = text.split(CSTART, 1)
        text = head.rstrip(nl) + nl + nl + rest.split(CEND, 1)[1].lstrip(nl)
    if text.count(END) != 1:
        raise RuntimeError("「オペレータを探す」の節の終わりの目印が 1 つでない: %s" % END)
    head, rest = text.split(END, 1)
    return head + END + nl + nl + block + nl + nl + rest.lstrip(nl)


# --------------------------------------------------------------------------- #
# ドキュメント地図 —— 索引から 1 本も辿れない文書を作らない                       #
# --------------------------------------------------------------------------- #
DSTART, DEND = "<!-- docmap:start -->", "<!-- docmap:end -->"

#: 主題 -> (キー, 日本語見出し, 英語見出し, そこに置く文書)。**順序が表示順**。
#: 新しい文書はここに足す。足し忘れても「そのほか」に必ず出るので消えない。
DOC_GROUPS = [
    ("start", "はじめに・使い方", "Getting started", [
        "GETTING_STARTED.md", "INSTALL.md", "STUDIO_GUIDE.md", "STUDIO_UX.md",
        "EXAMPLES.md", "EXAMPLES_3D.md", "GALLERY.md", "REPRODUCE.md",
        "CONSUMER_APPLICATIONS.md", "3DGS_USAGE.md", "TERRAIN_WALK.md",
        "GSPLAT_NATIVE_WINDOWS.md", "PARAM_BUNDLE.md"]),
    ("ref", "オペレータのリファレンス", "Operator reference", [
        "OPERATORS.md", "OP_CATALOG.md", "OP_CATALOG.en.md", "OP_CATALOG.zh.md", "OP_COMBINATION_MATRIX.md",
        "CONVERSION_MATRIX.md", "CONNECTIVITY.md", "MATCH_3D_MATRIX.md",
        "GENERAL_ALGORITHMS.md", "ADDING_OPS.md", "WAVE0_STABLE_SLOTS.md"]),
    ("rag", "AI から引く(RAG)", "Retrieval for AI assistants", [
        "AI_RAG_GUIDE.md"]),
    ("literature", "文献層(製造・運転・光学計測の知識 → 使う op)", "Literature layer (manufacturing, driving and optical-metrology knowledge → ops)", [
        "literature/INDEX.md", "literature/mech_design.md", "literature/mechatronics_parts.md",
        "literature/manufacturing_processes.md", "literature/driving_simulation.md", "literature/sensor_simulation.md",
        "literature/optical_metrology.md", "literature/OSS_LANDSCAPE.md", "literature/oss_landscape_notes.md"]),
    ("perception", "知覚・センサ", "Perception and sensors", [
        "PERCEPTION.md", "PERCEPTION_PHYSICAL_AI.md", "PERCEPTION_REALDATA.md",
        "SENSOR_PLAYBOOK.md", "HIGHSPEED_VISION.md",
        "SAMPLE_IMAGE_REFERENCES.md", "BBB_SENSING.md"]),
    ("halcon", "HALCON との対応", "HALCON correspondence", [
        "HALCON_PARITY.md", "HALCON_COVERAGE.md", "HALCON_COVERAGE_HONEST.md",
        "HDEVELOP_FIDELITY.md", "HDEVELOP_DEV_OPS.md", "LIB_COVERAGE.md"]),
    ("fscript", "Fullseye Script", "Fullseye Script", [
        "FSCRIPT_DECISION.md", "FSCRIPT_LANGUAGE.md", "FSCRIPT_MEASUREMENTS.md"]),
    ("quality", "品質・正直さ", "Quality and honesty", [
        "KNOWN_ISSUES.md", "STATUS.md", "ACCURACY_BENCH.md", "BENCH_VS_OPENCV.md",
        "PARITY_CROSSBACKEND.md", "CHAIN_FUZZ.md", "PROVENANCE.md", "OP_COUNT_HISTORY.md",
        "REFERENCES.md", "AUDIT_2026_08_12.md", "RELEASE_CHECKLIST.md",
        "I18N.md", "VALIDATION_CONTRIBUTING.md", "POC_QUALITY_CRITERIA.md"]),
    ("perf", "性能・GPU", "Performance and GPU", [
        "GPU_ACCEL_PLAN.md", "GPU_OPTIMIZATION_PATTERNS.md",
        "design/FAST_TWINS.md", "design/PERF_MEMORY_VIDEO_SURVEY.md"]),
    ("design", "設計・アーキテクチャ", "Design and architecture", [
        "ENGINE.md", "EVOLUTION_ENVIRONMENT.md", "INTEGRATION.md",
        "UNIFIED_API_REQUIREMENTS.md", "design/TRIZ_DESIGN_PATTERN_MATRIX.md",
        "EVIS_VISION_OSS_GAP.md", "INDUSTRY_SIGNALS.md"]),
    ("history", "作業記録・計画(履歴。**その日付時点の値**で、いまの値ではない)",
     "Working notes and plans (historical; numbers are as of their date)", [
        "V13.md", "V14.md", "SESSION_2026_08_14.md",
        "STUDIO_REVIEW_2026_08_14.md", "NEXT_SESSION.md",
        "NEXT_OPS_PLAN_2026-08-31.md", "PLAN_0_1_9.md",
        "ARTICLE_INTEGRATION_TODO.md", "ARTICLE_RESTRUCTURE_PLAN.md",
        "ARTICLE_GPU_SHAPEMATCH.md", "FULLSEYE_OP_ARTICLE_SPEC.md"]),
]

DOC_L10N = {
    "": ("ドキュメント地図 — 全 {n} 本",
         "**索引から 1 本も辿れない文書を作らない**ための全体地図です"
         "(`docs/ops/` の op ノート {nops:,} 本と族ガイド {nguide} 本は上の"
         "「オペレータを探す」から、記事は [articles/](articles/README.md) から"
         "辿れます)。到達できない文書が 1 本でもあれば "
         "`tests/test_docs_index_reachable.py` が落ちます。"
         "**本文はほとんどが日本語**です。", ("文書", "内容")),
    "en": ("Document map — all {n}",
           "The complete map, so that **no document is unreachable from this "
           "index** (the {nops:,} per-op notes and {nguide} family guides under "
           "`docs/ops/` are reached from the operator section above; articles "
           "from [articles/](articles/README.md)). One unreachable file fails "
           "`tests/test_docs_index_reachable.py`. **Most bodies are in "
           "Japanese.**", ("document", "what it covers")),
    "zh": ("文档地图 — 共 {n} 篇",
           "完整地图，确保**没有任何文档无法从索引到达**(`docs/ops/` 下的 {nops:,} 篇"
           "算子说明与 {nguide} 篇族群指南从上面的「查找算子」进入; 文章见 "
           "[articles/](articles/README.md))。**正文多为日语。**",
           ("文档", "内容")),
    "tw": ("文件地圖 — 共 {n} 篇",
           "完整地圖，確保**沒有任何文件無法從索引到達**(`docs/ops/` 下的 {nops:,} 篇"
           "運算子說明與 {nguide} 篇族群指南從上面的「尋找運算子」進入; 文章見 "
           "[articles/](articles/README.md))。**內文多為日文。**",
           ("文件", "內容")),
    "ko": ("문서 지도 — 전 {n}건",
           "**색인에서 닿지 않는 문서를 만들지 않기** 위한 전체 지도입니다"
           "(`docs/ops/`의 연산자 노트 {nops:,}건과 패밀리 가이드 {nguide}건은 위의 "
           "「연산자 찾기」에서, 기사는 [articles/](articles/README.md)에서). "
           "**본문은 대부분 일본어입니다.**", ("문서", "내용")),
    "de": ("Dokumentkarte — alle {n}",
           "Die vollständige Karte, damit **kein Dokument vom Index aus "
           "unerreichbar ist** (die {nops:,} Operator-Notizen und {nguide} "
           "Familien-Leitfäden unter `docs/ops/` über den Operator-Abschnitt "
           "oben; Artikel über [articles/](articles/README.md)). **Die Texte "
           "sind überwiegend japanisch.**", ("Dokument", "Inhalt")),
}


def _doc_title(rel: str) -> str:
    """front matterか本文の題を返す /
    Return the front-matter or body title."""
    path = os.path.join(_ROOT, "docs", rel)
    title, body = _frontmatter(path)
    if title:
        return title.replace("|", "/")
    for line in body:
        t = line.strip()
        if t.startswith("# "):
            t = t[2:].strip()
        elif (not t) or t.startswith(("<", "---", "!", "[", "#", "**")):
            continue
        t = t.replace("|", "/")
        return t if len(t) <= 150 else t[:147] + "..."
    return ""


#: 日本語であることの印。かな **と漢字**を見る。
#: ★2026-09-14: 長らく かな だけを見ていたので、「Studio 北極星」「実測記録」
#: のように **漢字だけで書かれた題に印が付かなかった** —— 非日本語版の読者は
#: それを英語の題だと思ってクリックする(印を付けないのは「読めない」という
#: 事実を隠すことで、無訳より悪い、というのがこの関数の趣旨そのもの)。
#: 題は常に日本語版ファイルから取る(``_doc_title(rel)``)ので、漢字を足しても
#: 中国語の題を誤って日本語と呼ぶことは起きない。
_KANA = re.compile(r"[぀-ヿ一-鿿]")


def _doc_label(rel: str, lang: str) -> str:
    """地図に出す 1 行。**日本語だけの文書には印を付ける**。

    ★英題に差し替えるのは嘘になる —— リンク先は本当に日本語で書かれている。
    非日本語版の読者に必要なのは「訳された題」ではなく「これは読めない」という
    事実なので、題はそのまま出し、`(ja)` を添える。実測 2026-09-09: 英語版
    README の 71 行の日本語のうち、44 行がこの地図(残りは PoC 表)。
    """
    title = _doc_title(rel)
    if lang == "":
        return title
    # ★2026-10-11: 訳文ファイル(`X.zh.md` など)の題は**その言語**で書かれている。以前は
    #   日本語版と同じく漢字で判定して `(ja)` を付けていたので、中国語版の索引で中国語の文書が
    #   「読めない日本語」と表示されていた。印は**ファイルの言語**で付け、自分の言語なら付けない。
    m = _TRANS_SUFFIX.search(rel)
    if m:
        own = m.group(1)
        if own == lang or not _KANA.search(title):
            return title
        return title + " _(%s)_" % own
    if not _KANA.search(title):
        return title
    # ★2026-10-11: 日本語の原文に**この言語の訳がある**なら、訳の題と訳へのリンクを先に出す
    #   (以前は英訳があっても英語版の索引が日本語の題と日本語版へのリンクしか出さず、
    #   読める版があることが索引から分からなかった)。原文が日本語であることの印は残す。
    for code in (lang, "en"):
        tr = rel[:-3] + ".%s.md" % code
        if os.path.isfile(os.path.join(_ROOT, "docs", tr)):
            return "%s → [`%s`](%s) · %s _(ja)_" % (_doc_title(tr), os.path.basename(tr), tr,
                                                   _ORIGINAL[lang])
    return title + " _(ja)_"


#: 訳文ファイルの接尾辞(`GETTING_STARTED.zh.md` の `zh`)。
_TRANS_SUFFIX = re.compile(r"\.(en|zh|tw|ko|de|hi)\.md$")

#: 「原文」の語(訳へのリンクの後ろに、元の日本語版がこの行のリンク先だと添える)。
_ORIGINAL = {"en": "original", "zh": "原文", "tw": "原文", "ko": "원문", "de": "Original",
             "hi": "मूल"}


#: 地図から外す部分木。**それぞれ専用の節が面倒を見る**もの以外は外さない。
_DOCMAP_SKIP, _DOCMAP_FILE_SKIP = ("ops", "articles"), {"SESSION_SUMMARY.md"}


def _all_docs() -> list:
    """`docs/` 以下の md を**再帰で**すべて(README* と ops/ articles/ を除く)。

    最初の版は「直下」と `design/` の 2 階層だけを見ていた(Codex の敵対的
    レビュー、2026-09-06)。新しく `docs/howto/` を切ったら地図から丸ごと
    落ちるうえ、地図の検査もこの同じ関数を見ていたので**検査は緑のまま**に
    なる。深さを決め打ちせず、外す部分木のほうを明示する。
    """
    base = os.path.join(_ROOT, "docs")
    out = []
    for root, dirs, files in os.walk(base):
        rel_root = os.path.relpath(root, base).replace(os.sep, "/")
        if rel_root == ".":
            dirs[:] = [d for d in dirs if d not in _DOCMAP_SKIP]
        dirs.sort()
        for f in sorted(files):
            if not f.endswith(".md") or f.startswith("README") or f in _DOCMAP_FILE_SKIP:
                continue
            rel = f if rel_root == "." else rel_root + "/" + f
            out.append(rel)
    return sorted(out)


def _nguide() -> int:
    """族ガイドの本数。**`*.md` だけ数える**。

    最初の版は `len(os.listdir(guides))` で、隠しファイルや画像や一時ファイルが
    あればそのぶん「ガイドが N 本あります」と水増しされた(Codex の敵対的
    レビュー、2026-09-06)。いまは 0 本だが、数える対象は明示しておく。
    """
    base = os.path.join(_ROOT, "docs", "ops")
    n = 0
    for d in sorted(os.listdir(base)):
        g = os.path.join(base, d, "guides")
        if os.path.isdir(g):
            # 訳(`<name>.<lang>.md`)は別のガイドではない(2026-11-06、1.0.0 の文書の門)
            n += len([f for f in os.listdir(g) if f.endswith(".md")
                      and not re.search(r"\.[a-z]{2}\.md$", f)])
    return n


def build_docmap(lang: str = "") -> str:
    title, intro, cols = DOC_L10N[lang]
    have = _all_docs()
    assigned, groups = set(), []
    for _key, ja, en, names in DOC_GROUPS:
        gone = [n for n in names if n not in have]
        assert not gone, (
            "DOC_GROUPS に書いてある文書が見つからない(消えた? 改名した?): %s "
            "—— tools/gen_docs_index_ops.py の DOC_GROUPS を直すこと" % gone)
        assigned.update(names)
        groups.append((ja if lang == "" else en, list(names)))
    rest = [n for n in have if n not in assigned]
    if rest:
        groups.append(("そのほか" if lang == "" else "Other", rest))

    out = [DSTART, "", "## " + title.format(n=len(have)), "",
           intro.format(nops=len(_records()), nguide=_nguide()), ""]
    for head, rows in groups:
        if not rows:
            continue
        out.append("**%s**(%d)" % (head, len(rows)))
        out.append("")
        out.append("| %s | %s |" % cols)
        out.append("|---|---|")
        for n in rows:
            out.append("| [`%s`](%s) | %s |" % (n, n, _doc_label(n, lang)))
        out.append("")
    out.append(DEND)
    return chr(10).join(out)


# --------------------------------------------------------------------------- #
# 記事の棚 —— docs/articles/ 以下を 1 本残らず並べる                             #
# --------------------------------------------------------------------------- #
ASTART, AEND = "<!-- articles:start -->", "<!-- articles:end -->"


def _article_rows():
    """docs/articles 以下の md を (グループ, 相対パス) で返す。README 自身は除く。"""
    base = os.path.join(_ROOT, "docs", "articles")
    rows = []
    for root, dirs, files in os.walk(base):
        dirs.sort()   # ★os.walk の並びは OS 依存(Linux CI だけドリフト門が落ちる)
        for f in sorted(files):
            if not f.endswith(".md"):
                continue
            rel = os.path.relpath(os.path.join(root, f), base).replace("\\", "/")
            if rel == "README.md":   # 書き込み先だけ除く(exhibits/README は載せる)
                continue
            if rel.startswith("exhibits/"):
                grp = "exhibits"
            elif rel.startswith("assets/"):
                grp = "assets"
            else:
                grp = "articles"
            rows.append((grp, rel))
    rows.sort()       # 念のため最終順序も固定する
    return rows


ART_HEAD = {
    "articles": ("記事", "記事本文。長文の原稿はここが正本で、Qiita などへは"
                 "ここから出す。"),
    "exhibits": ("展示(exhibits)", "記事の「紙面の科学館」章の単一真実源。"
                 "`<id>.ja.md` / `<id>.en.md` の 2 枚組で、本文は "
                 "`tools/build_exhibits.py` が組み立てる。`wingpoc.*` だけは "
                 "`poc_captions.json` + 各 PoC の図から `tools/gen_wingpoc_gallery.py` "
                 "が生成する(PoC 展示館の記事も同時に出る)。"),
    "assets": ("図版まわりの資料", "図版の出典表記と、記事へ差し込む断片"
               "(`_*_snippet.md`)。断片は生成物で、手で編集しない。"),
}


def build_articles() -> str:
    rows = _article_rows()
    out = [ASTART, "",
           "## この下にあるもの(全 %d 本 —— 生成)" % len(rows), "",
           "`py -3.11 tools/gen_docs_index_ops.py` が "
           "`docs/articles/` を歩いて作ります。**ここから辿れない文書を作らない**"
           "ための一覧なので、手で足し引きしないでください。", ""]
    for key in ("articles", "exhibits", "assets"):
        got = [r for g, r in rows if g == key]
        if not got:
            continue
        head, note = ART_HEAD[key]
        out += ["**%s**(%d) —— %s" % (head, len(got), note), "",
                "| ファイル | 見出し |", "|---|---|"]
        for rel in got:
            out.append("| [`%s`](%s) | %s |" % (rel, rel, _articles_title(rel)))
        out.append("")
    out.append(AEND)
    return chr(10).join(out)


def _articles_title(rel: str) -> str:
    path = os.path.join(_ROOT, "docs", "articles", rel)
    with io.open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    start = 0
    # ★Qiita 投稿用の frontmatter(--- で挟んだ YAML)は題ではない。中の `title:` 行は
    #   下の走査では見出しにも読み飛ばし対象にも当たらず、そのまま索引の見出しになって
    #   しまう(「title: '…'」と並ぶ)。挟まれた範囲ごと読み飛ばす。
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() == "---":
                start = j + 1
                break
    in_comment = False
    for line in lines[start:]:
        t = line.strip()
        if in_comment:                      # 複数行 HTML コメントの途中(追記手順など)
            if "-->" in t:
                in_comment = False
            continue
        if t.startswith("<!--") and "-->" not in t:
            in_comment = True
            continue
        if t.startswith("#"):
            t = t.lstrip("#").strip()
        elif (not t) or t.startswith(("<!--", "---", "!", "[", ">")):   # > は言語切替行
            continue
        t = t.replace("|", "/")
        return t if len(t) <= 120 else t[:117] + "..."
    return ""


def _frontmatter(path: str) -> tuple[str, list[str]]:
    """front matterのtitleと本文を返す / Return its title and body."""
    with io.open(path, encoding="utf-8") as f:
        lines = f.readlines()
    if not lines or lines[0].strip() != "---":
        return "", lines
    title = ""
    for index, line in enumerate(lines[1:], 1):
        text = line.strip()
        if text == "---":
            return title, lines[index + 1:]
        if text.startswith("title:"):
            title = text.split(":", 1)[1].strip().strip("\"'")
    return "", lines


def write_articles() -> None:
    p = os.path.join(_ROOT, "docs", "articles", "README.md")
    s = io.open(p, encoding="utf-8").read()
    block = build_articles()
    if ASTART in s and AEND in s:
        head, rest = s.split(ASTART, 1)
        s = head + block + rest.split(AEND, 1)[1]
    else:
        s = s.rstrip() + chr(10) * 2 + block + chr(10)
    io.open(p, "w", encoding="utf-8", newline=chr(10)).write(s)
    print("wrote articles listing -> docs/articles/README.md")

def main() -> int:
    for lang in L10N:
        name = "README.md" if not lang else "README.%s.md" % lang
        p = os.path.join(_ROOT, "docs", name)
        s = io.open(p, encoding="utf-8").read()
        block = build(lang)
        pblock = build_poc(lang)
        sblock = build_showcase(lang)
        cblock = build_poc_cases(lang)
        s = place_showcase(s, sblock)
        s = place_poc_cases(s, cblock)
        if PSTART in s and PEND in s:
            h2, r2 = s.split(PSTART, 1)
            s = h2 + pblock + r2.split(PEND, 1)[1]
        else:
            sep = chr(10) + "---" + chr(10)
            i2 = s.index(sep) + len(sep)
            s = s[:i2] + chr(10) + pblock + chr(10) + s[i2:]
        if START in s and END in s:
            head, rest = s.split(START, 1)
            s = head + block + rest.split(END, 1)[1]
        else:
            # 「使い方」表の直前(最初の `---` の後)へ入れる
            i = s.index("\n---\n") + len("\n---\n")
            s = s[:i] + "\n" + block + "\n" + s[i:]
        s = place_capi(s, build_capi(lang))
        dblock = build_docmap(lang)
        if DSTART in s and DEND in s:
            h3, r3 = s.split(DSTART, 1)
            s = h3 + dblock + r3.split(DEND, 1)[1]
        else:
            s = s.rstrip() + chr(10) * 2 + dblock + chr(10)
        io.open(p, "w", encoding="utf-8", newline=chr(10)).write(s)
        print("wrote showcase+ops+capi+poc+docmap ->", name)
    write_articles()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
