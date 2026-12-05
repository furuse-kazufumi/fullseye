#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ViEW2026 の案内ページ(論文の QR コードの行き先)を 8 言語ぶん生成する。

Generate the ViEW2026 landing and extras pages in eight languages.

    py -3.11 tools/gen_view2026_pages.py           # 書く
    py -3.11 tools/gen_view2026_pages.py --check   # 書かずに、commit 済みと食い違えば exit 1

正本は ``docs/view2026/exhibits.json`` の 1 本だけ。展示を足す・数字を直すのはそこで 1 回。
数値と図の経路は全言語で共有し、文字列だけを訳す。出力:

* ``docs/view2026/index.md``        → https://furuse.work/view2026/      (ja、QR の行き先)
* ``docs/view2026/<lang>/index.md`` → https://furuse.work/view2026/<lang>/ (exhibits.json の langs の ja 以外)
* ``docs/view2026/more.md`` / ``en/more.md`` → ja/en の「おまけ」(本ページに載せない展示・できること・ぜんぶ見る)

ページの並び(スマートフォンで開かれる前提):

0. 触って見る —— ja/en は ``field_viewers``(場を掃引する動く 3-D)を先頭に置き、その後に ``viewers``(``docs/view2026/viewers/*.html``、``tools/build_view2026_viewers.py`` が各 PoC を
   走らせて作る自己完結の HTML)への 7 本。リンクは ``?lang=<そのページの言語>`` 付きで、ビューアが同じ言語で開く。
1. 見どころ —— 8 言語とも ``tier`` が showcase / featured の展示(合わせて ``MAIN_LIMIT`` = 30 本まで)だけ
   (2026-11-13 まで ja/en 以外は ``exhibits`` の全部だった)。押すと動画・GIF・原寸の図。
2. シリーズ記事 —— 大きいタイル(``series``)。各シリーズの Qiita 記事(公開のもの)へ。
3. できること —— ``docs/capabilities/*.md`` の全件を分類ごとに。各行から説明のページと走る例へ。
   その下に PoC 以外の使用例の一覧(``examples/README.md``)へのリンクと本数。
   ★2026-10-11 まで PoC しか載せておらず、「生成 AI の画像の文字を直す」(fix-text-in-images)
   のような**PoC でない機能は案内ページから辿れなかった**(ユーザー指摘)。
4. ぜんぶ見る —— おまけページの冒頭で ``all`` の全部を群ごとの ``<details>`` に置く。
   最初の群だけを開き、全画像は寸法つきの通常の ``loading="lazy"`` 画像にして、JS 無しでも読める。
   See everything — put every ``all`` item at the top of the extras page, open only the first group,
   and use ordinary sized lazy images that work without JavaScript.
4. 見どころの説明と、真値に対する数字。5. Fullseye とは / 試す / リンク / 論文情報(畳む)。

サムネイルは ``tools/gen_view2026_thumbs.py`` が作る。

動く 3-D(分類 ``anim3d``): 見どころの 1 本として ``media_path`` に自己完結の HTML
(``docs/view2026/anim3d/<id>.html``、``tools/anim3d_i18n.py --build`` が 8 言語で書く)を置く。
タイルと一覧のリンクは ``?lang=<そのページの言語>`` 付き(ビューアは ?lang が無ければブラウザの言語で開く)、
容量(MB)はファイルから数えてタイルと一覧に出す(スマートフォンで開く前に重さが分かるように)。
HTML が 8 言語そろっていない(``"langs"`` に足りない言語がある)なら止める。

★生成の前に検査して、通らなければ何も書かない(fail-closed):
  * 全言語の文字列がそろっている / 図・サムネイル・例のスクリプトが実在する
  * **説明文と数字に出てくる数の並びが、全言語で日本語と同じ**(訳で数字が化けない)
  * ``poc_captions.json`` の展示が 1 本残らず ``all`` に在る(新しい PoC を載せ忘れない)
  * ``docs/capabilities/*.md`` が 1 件残らず訳つきで載り、そこが挙げる例が実在する
  * シリーズの行き先は ``https://qiita.com/furuse-kazufumi/items/`` の公開記事だけ(``/private/`` を拒む)
  * 日本語以外のページに、印(``_(ja)_``)の無いかなが無い / Liquid の開き記号が無い
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
from exhibit_glossary import LEDGER as GLOSSARY_LEDGER, glossary_line, load_glossary
from poc_collection import validate_view_roster, view_roster
from poc_collection_pages import sync_pages
from view2026_fullseye_gate import inspect_catalog, withdrawn_ids
import share_alike

DOCS = ROOT / "docs"
BASE = DOCS / "view2026"
DATA = BASE / "exhibits.json"
STORY_DATA = BASE / "story_gifs.json"
YOUTUBE_DATA = BASE / "youtube_videos.json"
GH_EXAMPLE = "%s/blob/master/examples/%s.py"
QIITA = "https://qiita.com/furuse-kazufumi/items/"
C_API_DOC_URL = "https://github.com/furuse-kazufumi/fullseye/blob/master/docs/C_API.md"
C_API_OPS_PATH = Path(__file__).resolve().parents[1] / "fullseye" / "data" / "C_API_OPS.json"


def c_api_callable_count() -> int:
    """C SDK 台帳(生成物)の n_callable。ページの数は手で書かず、ここから差し込む。"""
    ledger = json.loads(C_API_OPS_PATH.read_text(encoding="utf-8"))
    n = ledger["n_callable"]
    if n != sum(row["callable"] for row in ledger["ops"]):
        raise ValueError("C_API_OPS.json: n_callable does not match the per-op rows")
    return n


def frozen_counts(d: dict) -> dict:
    """ViEW ページの凍結件数を返す。 / Return the frozen ViEW count snapshot.

    ページは履歴なので、後から op・例・機能・PoC を足しても件数表示を書き換えない。 / The page is historical: later inputs must not rewrite its count labels.
    スナップショットは現在の台帳と比較せず、内部の分割だけ検査する。
    / It is checked only for internal arithmetic, not against live repository counts.
    """
    value = d.get("frozen_counts")
    if not isinstance(value, dict):
        raise ValueError("docs/view2026/exhibits.json: frozen_counts is required")
    required = ("c_api_callable", "capabilities", "other_examples", "all_total",
                "all_poc", "all_other", "main", "more", "more_poc", "more_other", "groups")
    if any(key not in value for key in required):
        raise ValueError("docs/view2026/exhibits.json: frozen_counts is incomplete")
    scalar = {key: value[key] for key in required[:-1]}
    if any(not isinstance(n, int) or n < 0 for n in scalar.values()):
        raise ValueError("docs/view2026/exhibits.json: frozen_counts values must be non-negative integers")
    groups = value["groups"]
    if not isinstance(groups, dict) or any(not isinstance(n, int) or n < 0 for n in groups.values()):
        raise ValueError("docs/view2026/exhibits.json: frozen_counts.groups is invalid")
    if scalar["all_poc"] + scalar["all_other"] != scalar["all_total"]:
        raise ValueError("docs/view2026/exhibits.json: frozen_counts all split is inconsistent")
    if scalar["main"] + scalar["more"] != scalar["all_total"]:
        raise ValueError("docs/view2026/exhibits.json: frozen_counts page split is inconsistent")
    if scalar["more_poc"] + scalar["more_other"] != scalar["more"]:
        raise ValueError("docs/view2026/exhibits.json: frozen_counts more split is inconsistent")
    if sum(groups.values()) != scalar["more"]:
        raise ValueError("docs/view2026/exhibits.json: frozen_counts group split is inconsistent")
    return value


def frozen_capability_ids(d: dict) -> tuple[str, ...]:
    """凍結時点の ViEW に属した capability ID を返す。 / Return frozen capability IDs."""
    ids = d.get("frozen_capability_ids")
    if not isinstance(ids, list) or not ids or any(not isinstance(x, str) for x in ids):
        raise ValueError("docs/view2026/exhibits.json: frozen_capability_ids is required")
    if len(ids) != len(set(ids)):
        raise ValueError("docs/view2026/exhibits.json: frozen_capability_ids contains duplicates")
    return tuple(ids)


def view_capabilities(d: dict) -> list[dict]:
    """履歴スナップショットが指定した capability だけを読む。 / Read only frozen rows."""
    ids = frozen_capability_ids(d)
    rows = {row["id"]: row for row in capabilities()}
    missing = [cid for cid in ids if cid not in rows]
    if missing:
        raise ValueError("frozen ViEW capabilities are missing: %s" % ", ".join(missing))
    return [rows[cid] for cid in ids]
JA_MARK = "_(ja)_"                     # tools/i18n_status.py の印と同じ
JA_MARK_HTML = "<em>(ja)</em>"         # 生の HTML の塊の中(Markdown が効かず、上の印が記号のまま出る所)で使う同じ印
STORIES = json.loads(STORY_DATA.read_text(encoding="utf-8"))["entries"] if STORY_DATA.is_file() else {}
_KANA = re.compile(r"[぀-ヿ]")
_GARBLE = re.compile(r"\ufffd|\?{3,}|(?<=\d)\?(?=\d)")
_NUM = re.compile(r"\d+(?:\.\d+)?")
_LIQUID = re.compile(re.escape("{" + "{") + "|" + re.escape("{" + "%"))
#: 展示に登録できる YouTube 動画 URL。動画 ID は 11 文字で、後続のパスや query を許さない。
YOUTUBE_URL_RE = re.compile(
    r"https://(?:youtu\.be/|(?:www\.)?youtube\.com/watch\?v=)[A-Za-z0-9_-]{11}"
)

STYLE = """<style>
.vlang { font-size: 14px; line-height: 2; }
.vg { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
.vg.vs { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
@media (min-width: 600px) { .vg { grid-template-columns: repeat(3, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
@media (min-width: 900px) { .vg { grid-template-columns: repeat(4, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(7, minmax(0, 1fr)); } }
.vg a, .vser a { display: block; position: relative; text-decoration: none; color: inherit; }
.vg a[id] { scroll-margin-top: 12px; }
.vg a[id]:target { outline: 3px solid #F5A524; outline-offset: 2px; border-radius: 6px; }
.vg img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 1 / 1; object-fit: cover; border-radius: 6px; background: #222; }
.vg picture { display: block; width: 100%; aspect-ratio: 1 / 1; overflow: hidden; border-radius: 6px; background: #fff; }
.vg picture img { height: 100%; aspect-ratio: auto; object-fit: contain; border-radius: 0; background: #fff; }
.vg b { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.6); color: #fff; font-size: 12px; padding: 1px 6px; border-radius: 9px; }
.vg span { display: block; font-size: 13px; line-height: 1.3; margin-top: 3px; }
.vg.vs span { font-size: 11px; }
.vser { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
@media (min-width: 600px) { .vser { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.vser img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 8px; background: #222; }
.vser strong { display: block; font-size: 14px; margin-top: 3px; line-height: 1.3; }
.vser span { display: block; font-size: 12px; line-height: 1.3; }
details.vall { margin: 6px 0; }
details.vall > summary { font-size: 15px; padding: 6px 0; cursor: pointer; }
.vl li { margin-bottom: 8px; }
li, p, code { overflow-wrap: anywhere; }
.vintro { display: flex; gap: 20px; align-items: flex-start; margin: 14px 0; }
.vintro img { flex: 0 0 300px; width: 300px; max-width: 100%; height: auto; border-radius: 6px; }
.vintro .vt p { margin: 0 0 8px; }
.vc { display: flex; gap: 16px; align-items: flex-start; margin: 18px 0; }
.vc > a:first-child { flex: 0 0 260px; position: relative; display: block; text-decoration: none; color: inherit; }
.vc > a img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 1 / 1; object-fit: cover; border-radius: 6px; background: #222; }
.vc > a picture { display: block; width: 100%; aspect-ratio: 1 / 1; overflow: hidden; border-radius: 6px; background: #fff; }
.vc > a picture img { height: 100%; aspect-ratio: auto; object-fit: contain; border-radius: 0; background: #fff; }
.vc > a b { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.6); color: #fff; font-size: 12px; padding: 1px 6px; border-radius: 9px; }
.vc > a .vtb { position: absolute; left: 6px; bottom: 6px; max-width: calc(100% - 12px); background: rgba(0,0,0,.66); color: #fff; font-size: 12px; font-style: normal; line-height: 1.4; padding: 1px 7px; border-radius: 9px; }
.vt { flex: 1 1 auto; min-width: 0; }
.vt .vh { font-size: 17px; font-weight: 600; line-height: 1.4; margin: 0 0 6px; }
.vt p { margin: 0 0 6px; }
.vt .vm { font-size: 14px; color: #57606a; }
.vt details { font-size: 14px; margin: 4px 0; }
.vt summary { cursor: pointer; }
.vc.vv { margin: 10px 0; }
.vc.vv > a:first-child { flex-basis: 96px; }
@media (max-width: 600px) {
  .vintro { flex-direction: column-reverse; gap: 8px; }
  .vintro img { flex: 0 0 auto; width: 100%; max-width: 240px; }
  .vc { flex-direction: column; gap: 8px; }
  .vc > a:first-child { flex: 0 0 auto; width: 240px; max-width: 100%; }
  .vc.vv { flex-direction: row; gap: 12px; }
  .vc.vv > a:first-child { width: 80px; flex: 0 0 80px; }
}
</style>"""

#: おまけページだけで使う目次と詳細図。 / Contents and detail images used only on the extras page.
MORE_STYLE = """<style>
.vtoc { font-size: 14px; line-height: 1.8; margin: 8px 0 12px; }
.vcredit { font-size: 12px; line-height: 1.6; color: #57606a; }
.vmc details { border-top: 1px solid #d0d7de; padding-top: 4px; }
.vmc details > summary { font-weight: 600; }
.vyt span small { color: #57606a; }
</style>"""

#: ja の入口ページだけに置く。初回の訪問で、ブラウザの言語が ja 以外の言語なら 1 度だけそのページへ送る。
#: サイト内から来た(言語の切り替えを押した)ときと、2 回目以降は送らない。JS が無くても全部読める。
REDIRECT = """<script>
(function () {
  try {
    var k = "fullseye_view2026_lang";
    if (localStorage.getItem(k)) return;
    localStorage.setItem(k, "seen");
    if (document.referrer && document.referrer.indexOf(location.host) >= 0) return;
    var n = (navigator.language || "").toLowerCase(), t = "";
    if (n.indexOf("zh") === 0) t = /tw|hk|mo|hant/.test(n) ? "tw" : "zh";
    else if (/^(@LATIN@)/.test(n)) t = n.slice(0, 2);
    if (t) location.replace(t + "/");
  } catch (e) {}
})();
</script>"""

# ★2026-11-26(初めて使う人の手順を新しい環境で実走): 以前は `pip install fullseye` → clone → 実行 の順だった。
#   PyPI の版(当時 1.1.1 = numpy+scipy だけ)と clone した master のコードが混ざり、
#   焦点合成の PoC が使う `xcv2_lap_var`(OpenCV)が無くて exit 1(3 秒)で落ちた。
#   clone した木そのものを `[opencv]` 付きで入れると、新しい venv で PASS・23 秒・図 7 枚。
#   順序と extra は tests/test_view2026_try_steps.py が見張る。
TRY_CMD = """```
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
pip install -e ".[opencv]"
python examples/poc_focus_stacking.py
```"""


def load(path: Path = DATA) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


_GATE_CACHE: dict[tuple, dict] = {}


def _gate_key(d: dict) -> tuple:
    items = {item["id"]: item for item in d["all"]}
    items.update({item["id"]: item for item in d["exhibits"]})
    return tuple(sorted((item_id, str(item.get("source_url", ""))) for item_id, item in items.items()))


def gate_results(d: dict) -> dict:
    """展示ごとの Fullseye 使用門(例のスクリプトを静的に読み、Fullseye の計算の呼び出しを数える)。"""
    key = _gate_key(d)
    if key not in _GATE_CACHE:
        _GATE_CACHE[key] = inspect_catalog(d)
    return _GATE_CACHE[key]


def public_data(d: dict) -> dict:
    """取り下げと Fullseye 計算 0 件を、正本(exhibits.json)を変えずに生成対象から外す。"""
    public = copy.deepcopy(d)
    withdrawn = withdrawn_ids()
    results = gate_results(d)
    allowed = {item_id for item_id, result in results.items()
               if item_id not in withdrawn and result.count >= 1}
    public["exhibits"] = [item for item in public["exhibits"] if item["id"] in allowed]
    public["all"] = [item for item in public["all"] if item["id"] in allowed]
    return public


def _glossary_inputs() -> tuple[dict, dict]:
    rows = json.loads(GLOSSARY_LEDGER.read_text(encoding="utf-8"))["exhibits"]
    return {row["id"]: row for row in rows}, load_glossary()


def _media_rel(d: dict, e: dict) -> str:
    """docs/ からの相対の図の経路。"""
    return e["media_path"] if e.get("media_path") else "%s/%s/%s" % (d["media_root"], e["id"], e["media"])


def _representative_img(d: dict, e: dict, lang: str, up: str, docs: str,
                        width: int, lazy_all: bool = False, alt: str | None = None,
                        still_only: bool = False) -> str:
    """台帳に GIF があればそれを使い、動きを減らす環境では元の代表図に戻す。
    ``still_only``(「ぜんぶ見る」の一覧)は GIF を使わず、小さな静止画 ``thumbs/all/<id>.jpg`` だけを返す。"""
    story = STORIES.get(e["id"], {})
    if story.get("status") == "gif" and not still_only:
        label_lang = "ja" if lang == "ja" else "en"
        gif = docs + story["variants"][label_lang]["path"]
        # 英語版の GIF は日本語の文字の無いコマで組むことがあるので、減速時の静止画も言語ごと(2026-11-23)。
        still = docs + story.get("stills", {}).get(label_lang, story["still"])
        alt = (alt if alt is not None else story["alt"][label_lang]).replace('"', "&quot;")
        return ('<picture><source media="(prefers-reduced-motion: reduce)" srcset="%s">'
                '<img src="%s" alt="%s" loading="lazy" width="%d" height="%d"></picture>'
                % (still, gif, alt, width, width))
    alt = (alt if alt is not None else e["label"][lang]).replace('"', "&quot;")
    if lazy_all:
        return '<img src="%sthumbs/all/%s.jpg" alt="%s" loading="lazy" width="%d" height="%d">' % (
            up, e["id"], alt, width, width)
    return '<img src="%sthumbs/%s.jpg" alt="%s" loading="lazy" width="%d" height="%d">' % (
        up, e["id"], alt, width, width)


def _sa_small(e: dict, lang: str) -> str:
    """継承条件つきのデータのコマを含む展示のタイルに添える短い表記(タイル自体がリンクなので文字だけ)。"""
    s = share_alike.short_label(e["id"], lang)
    return "<br><small>%s</small>" % s if s else ""


def _source(d: dict, e: dict) -> str:
    """ソースへのリンク(``source_url`` が在ればそれ。空文字ならリンクを出さない)。"""
    if "source_url" in e:
        return e["source_url"]
    return GH_EXAMPLE % (d["repo"], e["id"])


def _is_viewer(d: dict, e: dict) -> bool:
    """図の代わりに触って見る HTML(動く 3-D)か。"""
    return _media_rel(d, e).endswith(".html")


def _viewer_mb(d: dict, e: dict) -> str:
    """HTML の容量(MB、小数 1 桁、最小 0.1)。手で書かない。"""
    return "%.1f MB" % max(0.1, (DOCS / _media_rel(d, e)).stat().st_size / 1e6)


def _viewer_langs(path: Path) -> list[str]:
    """自己完結のビューア HTML に埋めた言語の一覧(``"langs":[...]``)。"""
    m = re.search(r'"langs":\[([^\]]*)\]', path.read_text(encoding="utf-8"))
    return re.findall(r'"([a-z]{2})"', m.group(1)) if m else []


def validate(d: dict) -> list[str]:
    """問題の一覧(空なら合格)。"""
    bad = validate_view_roster(d)
    frozen_cap_ids: set[str] = set()
    for check in (frozen_counts, frozen_capability_ids):
        try:
            value = check(d)
            if check is frozen_capability_ids:
                frozen_cap_ids = set(value)
        except ValueError as exc:
            bad.append(str(exc))
    langs = d["langs"]
    if langs[0] != "ja":
        bad.append("langs の先頭は ja(QR の行き先)でなければならない")

    def full(name, tr, allow_empty=False):
        empty = [l for l in langs if not str(tr.get(l, "")).strip()]
        if allow_empty and len(empty) == len(langs):
            return
        if empty:
            bad.append("%s: 訳が無い言語 %s" % (name, empty))
        # ★2026-10-30: 2 つの展示の日本語が 10/27 から「???…」のまま載っていた(× と − も全言語で ? に)。
        #   文字コードの往復で失われた文字は ? か U+FFFD になる。どちらも訳として通さない。
        for l in langs:
            m = _GARBLE.search(str(tr.get(l, "")))
            if m:
                bad.append("%s [%s]: 文字化け(%r) —— 元の文字を復元すること" % (name, l, m.group(0)))

    for k, tr in d["ui"].items():
        if k in ("title_tr", "series_lang_note"):      # ja だけ空(日本語では要らない)
            full("ui." + k, {l: v for l, v in tr.items() if l != "ja"} | {"ja": "-"})
        else:
            full("ui." + k, tr)
    vw = d["viewers"]
    full("viewers.h", vw["h"])
    full("viewers.intro", vw["intro"])
    for it in vw["items"]:
        for field in ("title", "line"):
            missing = [l for l in ("ja", "en") if not str(it[field].get(l, "")).strip()]
            if missing:
                bad.append("viewers.%s.%s: 必須の訳が無い言語 %s" % (it["id"], field, missing))
        if not (BASE / "viewers" / (it["id"] + ".html")).is_file():
            bad.append("viewers.%s: ビューアが無い (docs/view2026/viewers/%s.html) —— "
                       "py -3.11 tools/build_view2026_viewers.py" % (it["id"], it["id"]))
        ref = Counter(_NUM.findall(vw["intro"]["ja"] + " " + it["line"]["ja"]))
        for l in langs[1:]:
            got = Counter(_NUM.findall(vw["intro"][l] + " " + it["line"].get(l, it["line"]["en"])))
            if got != ref:
                bad.append("viewers.%s [%s]: 数の並びが日本語と違う(日本語のみ %s / %s のみ %s)" % (
                    it["id"], l, sorted((ref - got).elements()), l, sorted((got - ref).elements())))
    field_ids = []
    withdrawn_media = set()
    for path in sorted(BASE.glob("withdrawn_*.json")):
        withdrawn_media.update(x.get("media_path", "") for x in json.loads(path.read_text(encoding="utf-8"))["exhibits"])
    for it in d.get("field_viewers", {}).get("items", []):
        field_ids.append(it["id"])
        for field in ("title", "line"):
            for lang in ("ja", "en"):
                text = str(it.get(field, {}).get(lang, "")).strip()
                if not text:
                    bad.append("field_viewers.%s.%s: 訳が無い言語 [%s]" % (it["id"], field, lang))
                match = _GARBLE.search(text)
                if match:
                    bad.append("field_viewers.%s.%s [%s]: 文字化け(%r)" % (it["id"], field, lang, match.group(0)))
        if not (BASE / it["path"]).is_file():
            bad.append("field_viewers.%s: リンク先が無い (%s)" % (it["id"], it["path"]))
        elif any(l not in _viewer_langs(BASE / it["path"]) for l in ("ja", "en")):
            bad.append("field_viewers.%s: ビューアに ja/en が無い" % it["id"])
        if "view2026/" + it["path"] in withdrawn_media:
            bad.append("field_viewers.%s: 取り下げた展示のビューアを指している (%s)" % (it["id"], it["path"]))
    if not field_ids or len(field_ids) != len(set(field_ids)):
        bad.append("field_viewers は 1 本以上で、重複してはならない")
    overlap = sorted(set(field_ids) & withdrawn_ids())
    if overlap:
        bad.append("field_viewers の id が取り下げ台帳と重なる: %s" % overlap)
    cats = {c["id"] for c in d["categories"]}
    for c in d["categories"]:
        full("categories." + c["id"], c)
    groups = {g["id"] for g in d["groups"]}
    for g in d["groups"]:
        full("groups." + g["id"], g["name"])
    full("paper.abstract", d["paper"]["abstract"])

    ledger_rows = json.loads((ROOT / d["all_source"]).read_text(encoding="utf-8"))["exhibits"]
    ledger = {e["id"]: e for e in ledger_rows}
    ids = [e["id"] for e in d["exhibits"]]
    if len(ids) != len(set(ids)):
        bad.append("見どころの id が重複している")
    # ★2026-11-08: 目玉の集合と並びの正本は featured_ids(build_view2026_featured_batch.py もこれだけを目玉にする)。
    if d.get("featured_ids") != ids:
        bad.append("featured_ids(目玉の正本)と exhibits の id の並びが違う —— どちらかを直すこと")
    # ★2026-11-12: 本ページ(ja/en)に載せるのは tier が showcase / featured の展示だけ(MAIN_LIMIT 本まで)。
    tiers = Counter(e.get("tier") for e in d["exhibits"])
    invalid_tiers = sorted(str(tier) for tier in tiers if tier not in {"showcase", "featured", "more"})
    if invalid_tiers:
        bad.append("tier は showcase / featured / more のいずれか: %s" % invalid_tiers)
    n_main = tiers["showcase"] + tiers["featured"]
    if not tiers["showcase"] or not tiers["featured"] or n_main > MAIN_LIMIT:
        bad.append("本ページの展示の数が合わない(showcase=%d / featured=%d、合計 %d 本以下・各 1 本以上)" %
                   (tiers["showcase"], tiers["featured"], MAIN_LIMIT))
    gate = gate_results(d)
    vids = [i["id"] for i in vw["items"]]
    main_viewers = vw.get("main_ids", [])
    if len(main_viewers) != len(set(main_viewers)) or [i for i in main_viewers if i not in vids]:
        bad.append("viewers.main_ids が重複しているか、viewers.items に無い id を含む: %s" % main_viewers)
    if len(main_viewers) + len(d.get("field_viewers", {}).get("items", [])) > MAIN_VIEWERS_LIMIT:
        bad.append("本ページの「触って見る」が %d 本を超えている" % MAIN_VIEWERS_LIMIT)
    for e in d["exhibits"]:
        if e.get("tier") not in MAIN_TIERS:
            continue
        for lang in d["langs"]:
            if not str(e.get("truth", {}).get(lang, "")).strip():
                bad.append("%s: 真値の種類(truth.%s)が無い" % (e["id"], lang))
        if not e.get("ops"):
            bad.append("%s: 本ページの展示に使った Fullseye の op が無い" % e["id"])
        if e["id"] in withdrawn_ids() or gate[e["id"]].count < 1:
            bad.append("%s: 本ページの展示が取り下げ済み、または Fullseye の計算を呼ばない(門が 0 件)" % e["id"])
    for e in d["exhibits"]:
        pid = e["id"]
        for f in ("label", "lead", "see"):
            full("%s.%s" % (pid, f), e[f])
        full("%s.num" % pid, e["num"], allow_empty=True)
        if "youtube_url" not in e:
            bad.append("%s: youtube_url 欄が無い(未公開なら空文字)" % pid)
        else:
            youtube = e["youtube_url"]
            if isinstance(youtube, dict):
                unknown = sorted(set(youtube) - set(langs))
                if "en" not in youtube:
                    bad.append("%s: youtube_url の言語別 URL に en が無い" % pid)
                if unknown:
                    bad.append("%s: youtube_url に langs に無い言語がある: %s" % (pid, unknown))
                urls = youtube.items()
            elif isinstance(youtube, str):
                urls = [("all", youtube)]
            else:
                bad.append("%s: youtube_url は文字列か言語別の object でなければならない" % pid)
                urls = []
            for youtube_lang, url in urls:
                # 言語別の object では空の値を許さない(空の en は「en 必須」をすり抜けて英語へ落ちる先が無くなる)。
                empty_allowed = isinstance(youtube, str)
                if not isinstance(url, str) or ((url or not empty_allowed) and YOUTUBE_URL_RE.fullmatch(url) is None):
                    bad.append("%s: youtube_url[%s] が YouTube の動画 URL でない: %s" %
                               (pid, youtube_lang, url))
        if e["category"] not in cats:
            bad.append("%s: category %r が categories に無い" % (pid, e["category"]))
        for detail in e.get("detail_media", []):
            full("%s.detail_media.%s" % (pid, detail.get("path", "?")), detail.get("label", {}))
            if not (DOCS / detail.get("path", "")).is_file():
                bad.append("%s: 詳細図が無い (%s)" % (pid, detail.get("path", "")))
        checks = [(DOCS / _media_rel(d, e), "図"), (BASE / "thumbs" / (pid + ".jpg"), "サムネイル")]
        if "source_url" not in e:
            checks.append((ROOT / "examples" / (pid + ".py"), "例のスクリプト"))
        for p, what in checks:
            if not p.is_file():
                bad.append("%s: %s が無い (%s)" % (pid, what, p.relative_to(ROOT).as_posix()))
        if _is_viewer(d, e) and (DOCS / _media_rel(d, e)).is_file():
            lack = [l for l in langs if l not in _viewer_langs(DOCS / _media_rel(d, e))]
            if lack:
                bad.append("%s: ビューアに無い言語 %s —— py -3.11 tools/anim3d_i18n.py --build %s --out docs/%s"
                           % (pid, lack, pid, _media_rel(d, e)))
        if "numbers_source" in e:
            src = ledger.get(pid)
            if src is None or src.get("numbers_source") != e["numbers_source"]:
                bad.append("%s: 台帳の numbers_source と一致しない —— build_view2026_featured_batch.py を再実行すること" % pid)
            else:
                if "ops" in e and src.get("ops") != e["ops"]:
                    bad.append("%s: 台帳の ops と一致しない —— build_view2026_featured_batch.py を再実行すること" % pid)
                for l in langs:
                    expected = src["caption_ja" if l == "ja" else "caption_en"]
                    got = e["see"][l] + e["num"][l]
                    # 英語のキャプションが日本語を引用している(路面標示など)行だけ、末尾の日本語の印を許す
                    if l != "ja" and _KANA.search(expected) and got == expected + " " + JA_MARK:
                        got = expected
                    if got != expected:
                        bad.append("%s [%s]: 台帳のキャプションと逐語一致しない —— build_view2026_featured_batch.py を再実行すること" % (pid, l))
        else:
            ref = Counter(_NUM.findall(e["see"]["ja"] + " " + e["num"]["ja"]))
            for l in langs[1:]:
                got = Counter(_NUM.findall(e["see"][l] + " " + e["num"][l]))
                if got != ref:
                    bad.append("%s [%s]: 数の並びが日本語と違う(日本語のみ %s / %s のみ %s)" % (
                        pid, l, sorted((ref - got).elements()), l, sorted((got - ref).elements())))

    card_rows = d.get("business_cards", [])
    if [row.get("position") for row in card_rows] != list(range(1, 13)):
        bad.append("business_cards は名刺の順に 1〜12 の 12 件でなければならない")
    exhibit_ids = set(ids)
    all_ids = {e["id"] for e in d["all"]}
    for row in card_rows:
        if not row.get("published"):
            if not str(row.get("reason_ja", "")).strip():
                bad.append("business_cards.%s: 非公開理由が無い" % row.get("position"))
            continue
        target = row.get("target_id")
        if target not in exhibit_ids | all_ids:
            bad.append("business_cards.%s: リンク先 id が無い (%s)" % (row.get("position"), target))
        if not str(row.get("target_anchor", "")).strip():
            bad.append("business_cards.%s: リンク先 anchor が無い" % row.get("position"))
        thumb = DOCS / row.get("thumb_path", "")
        if not thumb.is_file():
            bad.append("business_cards.%s: サムネイルが無い (%s)" % (row.get("position"), row.get("thumb_path", "")))

    for s in d["series"]:
        full("series.%s.label" % s["id"], s["label"])
        full("series.%s.desc" % s["id"], s["desc"])
        if not (BASE / "thumbs" / s["thumb"]).is_file():
            bad.append("series.%s: サムネイルが無い" % s["id"])
        for l, u in s["url"].items():
            if not u.startswith(QIITA) or "/private/" in u:
                bad.append("series.%s.url.%s: 公開の Qiita 記事 (%s…) でない: %s" % (s["id"], l, QIITA, u))
        if "ja" not in s["url"]:
            bad.append("series.%s: ja の URL が無い" % s["id"])

    aids = [e["id"] for e in d["all"]]
    if len(aids) != len(set(aids)):
        bad.append("all の id が重複している")
    for e in d["all"]:
        full("all.%s.label" % e["id"], e["label"])
        if e["group"] not in groups:
            bad.append("all.%s: group %r が groups に無い" % (e["id"], e["group"]))
        for p, what in ((DOCS / _media_rel(d, e), "図"), (BASE / "thumbs" / "all" / (e["id"] + ".jpg"), "サムネイル")):
            if not p.is_file():
                bad.append("all.%s: %s が無い (%s)" % (e["id"], what, p.relative_to(ROOT).as_posix()))
    try:
        caps = view_capabilities(d)
    except ValueError as exc:
        bad.append(str(exc))
        caps = []
    tr = d["capabilities"]["titles"]
    cat_names = [c["ja"] for c in d["capabilities"]["categories"]]
    for c in d["capabilities"]["categories"]:
        full("capabilities.categories." + c["ja"], c)
    if len(caps) < 30:
        bad.append("docs/capabilities/ の件数が %d —— 探す場所が縮んでいないか" % len(caps))
    for c in caps:
        cid = c["id"]
        full("capabilities.%s" % cid, {"ja": c["ja"], "en": c["en"]} | tr.get(cid, {}))
        if c["category"] not in cat_names:
            bad.append("capabilities.%s: 分類 %r の訳が無い" % (cid, c["category"]))
        if not c["examples"]:
            bad.append("capabilities.%s: 例が 1 本も無い" % cid)
        for x in c["examples"]:
            if _example_path(x) is None:
                bad.append("capabilities.%s: 例 %s が examples/ にも examples_3d/ にも無い" % (cid, x))
    extra = sorted(set(tr) - frozen_cap_ids)
    if extra:
        bad.append("capabilities.titles に、もう無い説明の訳が残っている: %s" % extra)
    src = json.loads((ROOT / d["all_source"]).read_text(encoding="utf-8"))
    frozen_caption_ids = {x["id"] for x in src["exhibits"]} & set(view_roster(d))
    missing = sorted(frozen_caption_ids - set(aids))
    if missing:
        bad.append("%s の展示が all に無い(%d 本): %s" % (d["all_source"], len(missing), missing[:10]))
    bad += validate_youtube(d, load_youtube_data())
    bad += validate_poster(d)
    return bad


#: ポスターの 1 本の大きさの上限(バイト)。ページから直に開く物なので、会場の回線でも待てる大きさに抑える。
POSTER_MAX_BYTES = 4_000_000
#: ポスターのファイルの頭(中身がその形式であること)。
POSTER_MAGIC = {"pdf": b"%PDF-", "png": b"\x89PNG\r\n\x1a\n"}


def validate_poster(d: dict) -> list[str]:
    """台帳の ``poster``(現地の発表のポスターを 1 ページに並べた PDF と、その絵)の検査。無ければ何も見ない。
    作者(2026-11-30): 「ポスターを並べて一枚にしたものも、ViEW2026向けページから取れるといいかもね」"""
    p = d.get("poster")
    if p is None:
        return []
    bad = []
    for kind, magic in POSTER_MAGIC.items():
        rel = str(p.get(kind, ""))
        path = BASE / rel
        if not re.fullmatch(r"poster/[a-z0-9_]+\.%s" % kind, rel):
            bad.append("poster.%s: poster/ の下の %s でない: %r" % (kind, kind, rel))
        elif not path.is_file():
            bad.append("poster.%s: ファイルが無い: %s" % (kind, rel))
        else:
            data = path.read_bytes()
            if not data.startswith(magic):
                bad.append("poster.%s: 中身が %s でない: %s" % (kind, kind, rel))
            if not 50_000 <= len(data) <= POSTER_MAX_BYTES:
                bad.append("poster.%s: 大きさ %d バイトが範囲の外(5 万〜%d): %s" % (kind, len(data), POSTER_MAX_BYTES, rel))
    for key in ("poster_pdf", "poster_png"):
        if key not in d["ui"]:
            bad.append("ui.%s が無い(ポスターのリンクの文言)" % key)
    return bad


def _media_kind(name: str) -> str:
    if name.endswith(".html"):
        return "kind_anim3d"
    return "kind_video" if name.endswith(".mp4") else "kind_gif" if name.endswith(".gif") else "kind_fig"


def _doc(name: str, lang: str) -> str:
    """その言語版が在ればそれを、無ければ英語版(ja は原文)。"""
    if lang != "ja":
        for cand in ("%s.%s.md" % (name, lang), "%s.en.md" % name):
            if (DOCS / cand).is_file():
                return cand
    return name + ".md"


CAP_DIR = DOCS / "capabilities"
EXAMPLE_DIRS = ("examples", "examples_3d")


def capabilities() -> list[dict]:
    """``docs/capabilities/*.md`` の前付け(id / title / title_en / category / examples)。"""
    rows = []
    for p in sorted(CAP_DIR.glob("*.md")):
        lines = p.read_text(encoding="utf-8").splitlines()
        if not lines or lines[0].strip() != "---":
            raise ValueError("%s: 前付け(---)が無い" % p.name)
        fm = {}
        for line in lines[1:]:
            if line.strip() == "---":
                break
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip()
        ex = [x.strip() for x in fm.get("examples", "").strip("[]").split(",") if x.strip()]
        rows.append({"id": p.stem, "ja": fm.get("title", ""), "en": fm.get("title_en", ""),
                     "category": fm.get("category", ""), "examples": ex})
    return rows


def _example_path(name: str) -> str | None:
    """例の repo 内の経路(``examples/`` か ``examples_3d/``)。無ければ None。"""
    for sub in EXAMPLE_DIRS:
        if (ROOT / sub / (name + ".py")).is_file():
            return "%s/%s.py" % (sub, name)
    return None


def other_example_count() -> int:
    """PoC でない使用例の本数(``examples/*.py`` から ``poc_`` と ``_`` 始まりを除く)。手で書かない。"""
    return sum(1 for p in (ROOT / "examples").glob("*.py") if not p.name.startswith(("poc_", "_")))


def counts(d: dict) -> tuple[int, int]:
    """(PoC の本数, それ以外=ロボットの例(目・身体)の本数) を all から数える。手で書かない。"""
    n_poc = sum(1 for e in d["all"] if e["id"].startswith("poc_"))
    return n_poc, len(d["all"]) - n_poc


MAIN_TIERS = ("showcase", "featured")
MAIN_VIEWERS_LIMIT = 6   # 本ページ(ja/en)の「触って見る」の本数(field_viewers + viewers.main_ids)
MAIN_LIMIT = 30          # 本ページ(8 言語)に載せる展示の上限。質が足りなければ減らしてよい

MAIN_TEXT = {
    "ja": {
        "showcase": "目玉",
        "featured": "準目玉",
        "more_top": "本ページには展示 {n} 本だけを載せています。そのほかの展示 {m} 本は[おまけページ](more.md)にあります。",
        "more": "[おまけ:そのほかの PoC](more.md)も見る。",
        "about_link": "[Fullseye について、もう少し詳しく読む](about.md)",
        "truth": "真値",
        "detail": "くわしく",
        "detail_h": "本ページの展示の詳細(全文)",
        "viewers_more": "触って見る(そのほか)",
    },
    "en": {
        "showcase": "Showcase",
        "featured": "Featured",
        "more_top": "This page shows only {n} exhibits. The other {m} are on the [Extras page](more.md).",
        "more": "See [Extras: more PoCs](more.md), too.",
        "about_link": "[Read more about Fullseye](about.md)",
        "truth": "Ground truth",
        "detail": "Details",
        "detail_h": "Details of the exhibits on the main page (full text)",
        "viewers_more": "Try it yourself (more)",
    },
    "zh": {
        "showcase": "重点展示",
        "featured": "推荐展示",
        "more_top": "本页只展示 {n} 件展品。其余 {m} 件在[附加页](more.md)。",
        "more": "也请看[附加页:其他 PoC](more.md)。",
        "truth": "真值",
        "detail": "详情",
        "detail_h": "本页展品的详情(全文)",
        "viewers_more": "亲手试试(其他)",
    },
    "tw": {
        "showcase": "重點展示",
        "featured": "推薦展示",
        "more_top": "本頁只展示 {n} 件展品。其餘 {m} 件在[附加頁](more.md)。",
        "more": "也請看[附加頁:其他 PoC](more.md)。",
        "truth": "真值",
        "detail": "詳情",
        "detail_h": "本頁展品的詳情(全文)",
        "viewers_more": "親手試試(其他)",
    },
    "ko": {
        "showcase": "주요 전시",
        "featured": "추천 전시",
        "more_top": "이 페이지에는 전시 {n}건만 실었습니다. 나머지 {m}건은 [덤 페이지](more.md)에 있습니다.",
        "more": "[덤: 그 밖의 PoC](more.md)도 보세요.",
        "truth": "참값",
        "detail": "자세히",
        "detail_h": "본 페이지 전시의 자세한 설명(전문)",
        "viewers_more": "직접 만져 보기(그 밖)",
    },
    "de": {
        "showcase": "Im Mittelpunkt",
        "featured": "Weitere Empfehlungen",
        "more_top": "Diese Seite zeigt nur {n} Exponate. Die übrigen {m} stehen auf der [Zusatzseite](more.md).",
        "more": "Siehe auch die [Zusatzseite: weitere PoCs](more.md).",
        "truth": "Ground Truth",
        "detail": "Details",
        "detail_h": "Details zu den Exponaten der Hauptseite (Volltext)",
        "viewers_more": "Selbst ausprobieren (weitere)",
    },
    "hi": {
        "showcase": "मुख्य प्रदर्शन",
        "featured": "चुने हुए प्रदर्शन",
        "more_top": "इस पृष्ठ पर केवल {n} प्रदर्शन हैं। बाकी {m} [अतिरिक्त पृष्ठ](more.md) पर हैं।",
        "more": "[अतिरिक्त पृष्ठ: और PoC](more.md) भी देखें।",
        "truth": "Ground truth",
        "detail": "विवरण",
        "detail_h": "मुख्य पृष्ठ के प्रदर्शनों का विवरण (पूरा पाठ)",
        "viewers_more": "खुद आज़माएँ (और)",
    },
    "fr": {
        "showcase": "À la une",
        "featured": "Sélection",
        "more_top": "Cette page ne présente que {n} démonstrations. Les {m} autres se trouvent sur la [page des suppléments](more.md).",
        "more": "Voir aussi la [page des suppléments : autres PoC](more.md).",
        "truth": "Vérité terrain",
        "detail": "Détails",
        "detail_h": "Détails des démonstrations de la page principale (texte intégral)",
        "viewers_more": "Essayez par vous-même (autres)",
    },
}

VIDEO_TEXT = {
    "ja": ("動画で見る", "YouTube で見る", "チャンネルを見る"),
    "en": ("Watch the videos", "Watch on YouTube", "Visit the channel"),
    "zh": ("观看视频", "在 YouTube 观看", "查看频道"),
    "tw": ("觀看影片", "在 YouTube 觀看", "查看頻道"),
    "ko": ("동영상으로 보기", "YouTube에서 보기", "채널 보기"),
    "de": ("Videos ansehen", "Auf YouTube ansehen", "Zum Kanal"),
    "hi": ("वीडियो देखें", "YouTube पर देखें", "चैनल देखें"),
    "fr": ("Voir les vidéos", "Voir sur YouTube", "Voir la chaîne"),
}

# 「できること」の各まとまりに、その機能を使う既存展示を1枚だけ添える。順は capabilities.categories と同じ。
# One existing exhibit using each capability family; order matches capabilities.categories.
CAPABILITY_EXHIBITS = (
    "poc_surface_defect_classifiers", "poc_telecentric_metrology", "poc_polarization_specular",
    "poc_industrial_oct", "poc_real_walnut_cbct", "poc_ai_built_inspection_scored",
    "driving_evolution", "poc_optics_drawings",
)
#: 場を掃引する動く 3-D(field_viewers)を「触って見る」の先頭に置く言語。ビューアの HTML がこの 2 言語だけなので、ほかの言語には置かない。
FIELD_VIEWER_LANGS = ("ja", "en")
#: 英語と同じ文でも「未翻訳」と扱わない原文の言語。
SOURCE_CONTENT_LANGS = ("ja", "en")
#: 英語を逐語で写す詳細本文(``see`` / ``num``)を、その言語の欄から読める言語。
DETAIL_CONTENT_LANGS = ("ja", "en")
#: カードで翻訳状況を確かめる欄。
TRANSLATED_CARD_FIELDS = ("label", "lead")


def _detail_content_lang(lang: str) -> str:
    """逐語の詳細本文(``see`` / ``num``)に使う言語。"""
    return lang if lang in DETAIL_CONTENT_LANGS else "en"


def _untranslated(e: dict, field: str, lang: str) -> bool:
    """題または lead が、その言語で英語のままなら True。"""
    return lang not in SOURCE_CONTENT_LANGS and e[field][lang] == e[field]["en"]


#: 読み物(about.md、手書き)がある言語。
ABOUT_LANGS = ("ja", "en")
MORE_TEXT = {
    "ja": {
        "title": "おまけ:そのほかの PoC",
        "intro": "本ページの展示ほど仕上げていない作例も含みます。各展示の数字は PoC の実行記録から採りました。",
        "back": "[本ページへ戻る](index.md)",
    },
    "en": {
        "title": "Extras: more PoCs",
        "intro": "This page also includes examples that are less polished than the exhibits on the main page. The figures for each exhibit come from its PoC run record.",
        "back": "[Back to the main page](index.md)",
    },
    "zh": {
        "title": "附加页:其他 PoC",
        "intro": "本页也包含不如主页展品完善的示例。各展品的数字取自其 PoC 的运行记录。",
        "back": "[返回主页](index.md)",
    },
    "tw": {
        "title": "附加頁:其他 PoC",
        "intro": "本頁也包含不如主頁展品完善的範例。各展品的數字取自其 PoC 的執行記錄。",
        "back": "[返回主頁](index.md)",
    },
    "ko": {
        "title": "덤: 그 밖의 PoC",
        "intro": "이 페이지에는 본 페이지의 전시만큼 다듬지 않은 예도 들어 있습니다. 각 전시의 숫자는 해당 PoC의 실행 기록에서 가져왔습니다.",
        "back": "[본 페이지로 돌아가기](index.md)",
    },
    "de": {
        "title": "Zusatzseite: weitere PoCs",
        "intro": "Diese Seite enthält auch Beispiele, die weniger ausgearbeitet sind als die Exponate der Hauptseite. Die Zahlen jedes Exponats stammen aus dem Ausführungsprotokoll seines PoC.",
        "back": "[Zurück zur Hauptseite](index.md)",
    },
    "hi": {
        "title": "अतिरिक्त पृष्ठ: और PoC",
        "intro": "इस पृष्ठ पर ऐसे उदाहरण भी हैं जो मुख्य पृष्ठ के प्रदर्शनों जितने परिष्कृत नहीं हैं। हर प्रदर्शन की संख्याएँ उसके PoC के run record से ली गई हैं।",
        "back": "[मुख्य पृष्ठ पर वापस](index.md)",
    },
    "fr": {
        "title": "Suppléments : autres PoC",
        "intro": "Cette page contient aussi des exemples moins aboutis que les démonstrations de la page principale. Les valeurs de chaque démonstration proviennent du journal d'exécution de son PoC.",
        "back": "[Retour à la page principale](index.md)",
    },
}

#: 公開ページの共有カード。題には所属名を入れず、ViEW2026 は各言語で「発表」とする。
#: Sharing-card metadata. Titles name the ViEW2026 presentation, never an affiliation.
PAGE_META = {
    "ja": ("ViEW2026 発表 — Fullseye", "ViEW2026で発表するFullseyeの画像検査・三次元計測・物理シミュレーション事例を紹介します。"),
    "en": ("ViEW2026 presentation — Fullseye", "Explore the Fullseye image-inspection, 3-D measurement, and physics-simulation examples presented at ViEW2026."),
    "zh": ("ViEW2026 发表 — Fullseye", "本页介绍ViEW2026上发表的Fullseye图像检测、三维测量与物理仿真实例。"),
    "tw": ("ViEW2026 發表 — Fullseye", "本頁介紹ViEW2026上發表的Fullseye影像檢測、三維量測與物理模擬實例。"),
    "ko": ("ViEW2026 발표 — Fullseye", "ViEW2026에서 발표하는Fullseye의 영상 검사·3차원 계측·물리 시뮬레이션 사례를 소개합니다."),
    "de": ("ViEW2026-Präsentation — Fullseye", "Diese Seite zeigt die auf der ViEW2026 präsentierten Fullseye-Beispiele für Bildprüfung, 3-D-Messung und Physiksimulation."),
    "hi": ("ViEW2026 प्रस्तुति — Fullseye", "यह पृष्ठViEW2026 में प्रस्तुतFullseye के image inspection, 3-D measurement और physics simulation उदाहरण दिखाता है।"),
    "fr": ("Présentation ViEW2026 — Fullseye", "Cette page présente les exemples Fullseye d’inspection d’images, de mesure 3D et de simulation physique présentés à ViEW2026."),
}


def _front_matter(lang: str, *, more: bool = False) -> list[str]:
    """ページ固有の SEO 情報。 / Page-specific SEO metadata."""
    title, description = PAGE_META[lang]
    if more:
        title = MORE_TEXT[lang]["title"] + " — ViEW2026"
        description = MORE_TEXT[lang]["intro"]
    yaml_lang = {"zh": "zh-CN", "tw": "zh-Hant"}.get(lang, lang)
    return ["---", "title: %s" % json.dumps(title, ensure_ascii=False),
            "description: %s" % json.dumps(description, ensure_ascii=False),
            "lang: %s" % yaml_lang, "image: /view2026/thumbs/fullseye_intro.jpg", "---", ""]


def youtube_url_for(e: dict, lang: str) -> str:
    """展示の YouTube URL を言語別に解決する。未登録なら空文字。"""
    value = e.get("youtube_url", "")
    if isinstance(value, str):
        return value
    return value.get(lang) or value.get("en", "")


# --------------------------------------------------------------------------- #
# 「AI に相談する」(2026-11-29、作者: 「fullseyeのページにAIによる相談機能をつけたらどうかな」→ 簡易版)
# --------------------------------------------------------------------------- #
# サーバーを持たない版。来場者が課題を書くと、**来場者自身の AI**(ChatGPT / Claude)に渡す相談文を作る。
# ・書いた文はこのサイトへ送らない(鍵も裏側も無い。API の費用と不正利用の心配が無い)。
# ・主な動作は「相談文をコピーして AI を開く」。ChatGPT の ``?q=`` は利用者の報告で動くだけの非公式の
#   仕組み(公式の文書が無い)なので補助。Claude も ``claude.ai/new?q=`` で入力欄に文が入る(作者が 11/29 に確認。送信は来場者が押す)。
# ・相談文は、用途から引く索引(CAPABILITIES)と op の索引を読ませ、文書に無いことは無いと答えさせる。
#   答えの質は来場者側の AI しだいで、こちらでは保証できない(欄の下に書く)。
# ★入力した文を DOM に HTML として入れない(textContent / value / href だけ)。
# ・置き方(作者 11/29): 「あくまで親切になるように補助的に置いておくものなので、あまりページに大きく占めない様に。
#   ?マークのアイコンとかで置いておけばいい」→ 右下に固定した丸い ? だけ。押したときだけ欄が開く(``<details>``)。
# ・Perplexity(作者 11/29: 「perplexityに送るとかも有るのかね?」): Web を検索して出典つきで答える作りで、この用途に
#   合う。``/search?q=`` は検索エンジンとして登録する入口(解説記事に載る形。公式の文書は見つけていない)。
# ・選び方(作者 11/29): 「相談の欄でどのAIで聞くか選べればいい」→ 欄の中で AI を 1 つ選び、ボタンは「相談する」1 つ。
# ・アイコン(作者 11/29): 「fullseyeのアイコンをベースに?マークアイコンを作れば良い」→ 的(濃紺の地・ティールの輪・
#   アンバーの輪。色は assets/make_icon.py と同じ)の中心の点を ? に替えた絵を、インライン SVG で描く(画像を足さない)。
ASK_QUESTION_MAX = 300      # 欄に書ける字数
ASK_URL_QUESTION_MAX = 150  # ``?q=`` に載せる課題の字数(URL が長くなりすぎない。200 だとヒンディー語の展示の相談で 6000 字を超えた)
ASK_SITE = "https://furuse.work/"
#: 相談文の中の名乗り(作者 11/29: 「fullseyeの質問だと認識されるのだろうか?」)。Fullseye は新しい名前で、AI が
#: 元から知っている見込みは低い。URL を読まずに検索へ回った場合でも正しいプロジェクトに行き着くよう、
#: 公式サイトに加えて GitHub のリポジトリ名と PyPI の名前を書く(言語によらない書き方)。
ASK_IDENT = ASK_SITE + " · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye"
#: 言語 → (用途別の索引, op の索引)。訳の無い言語は英語版。
ASK_DOCS = {
    "ja": ("CAPABILITIES.html", "ops/INDEX.html"),
    "en": ("CAPABILITIES.en.html", "ops/INDEX.en.html"),
    "zh": ("CAPABILITIES.en.html", "ops/INDEX.zh.html"),
    "tw": ("CAPABILITIES.en.html", "ops/INDEX.tw.html"),
    "ko": ("CAPABILITIES.en.html", "ops/INDEX.ko.html"),
    "de": ("CAPABILITIES.en.html", "ops/INDEX.de.html"),
    "hi": ("CAPABILITIES.en.html", "ops/INDEX.hi.html"),
    "fr": ("CAPABILITIES.en.html", "ops/INDEX.en.html"),
}
ASK_TEXT = {
    "ja": {
        "h": "AI に相談する",
        "lead": "やりたい検査や計測を書くと、お使いの AI(Perplexity・ChatGPT など)が Fullseye の文書を読んで、op の組み合わせを答えます。",
        "label": "相談したい課題",
        "ph": "例: 光沢のある金属部品の細い傷を見つけたい",
        "copy": "相談文をコピー", "ai": "どの AI で聞きますか", "go": "相談する",
        "note": "書いた文は、押したときに選んだ AI のサービスへ渡ります(このサイトには送られません)。答えは文書で確かめてください。",
        "empty": "先に、相談したいことを書いてください。",
        "copied": "相談文をコピーしました。開いた AI に質問が入っていないとき、AI がページを読めないと答えたときは、貼り付けてください。",
        "failed": "コピーできませんでした。下の文を選んで写してください。",
        "prompt": ("画像処理ライブラリ Fullseye({site})で、次の課題にどう取り組めるかを教えてください。\n課題: {{q}}\n\n"
                   "用途別の索引 {cap} と op の索引 {ops} を読み、そこに書かれている内容だけを根拠に、"
                   "(1) 使う op の組み合わせと順番、(2) 限界と注意、(3) 参考にしたページの URL を答えてください。"
                   "文書に無いことは「文書に無い」と答え、op の名前を推測で作らないでください。日本語で答えてください。"),
    },
    "en": {
        "h": "Ask an AI",
        "lead": "Describe the inspection or measurement you need. Your own AI assistant (Perplexity, ChatGPT and the like) reads the Fullseye docs and suggests which operators to chain.",
        "label": "What you want to do",
        "ph": "Example: find fine scratches on a glossy metal part",
        "copy": "Copy the question", "ai": "Which AI to ask", "go": "Ask",
        "note": "What you type goes to the AI service you choose when you press the button (it is not sent to this site). Check the answer against the docs.",
        "empty": "Write what you want to do first.",
        "copied": "Question copied. If the assistant that opened does not show it, or says it cannot read the pages, paste it in.",
        "failed": "Could not copy. Select the text below and copy it.",
        "prompt": ("How can I approach the following task with Fullseye, an image-processing library ({site})?\nTask: {{q}}\n\n"
                   "Read the capability index {cap} and the operator index {ops}, and answer only from what they say: "
                   "(1) which operators to chain, in order, (2) limits and caveats, (3) the URLs of the pages you used. "
                   "If the docs do not cover it, say so; do not invent operator names. Answer in English."),
    },
    "zh": {
        "h": "向 AI 咨询",
        "lead": "写下您想做的检测或测量,您自己的 AI 助手(如 Perplexity、ChatGPT)会阅读 Fullseye 文档,并给出算子的组合。",
        "label": "想咨询的课题",
        "ph": "例:想在有光泽的金属零件上找出细小划痕",
        "copy": "复制咨询内容", "ai": "选择要咨询的 AI", "go": "咨询",
        "note": "您输入的内容会在点击时发送给所选的 AI 服务(不会发送到本站)。回答请对照文档确认。",
        "empty": "请先写下想咨询的内容。",
        "copied": "已复制咨询内容。若打开的 AI 中没有显示问题,或 AI 回答无法读取页面,请粘贴。",
        "failed": "无法复制。请选中下面的文字手动复制。",
        "prompt": ("请告诉我如何用图像处理库 Fullseye({site})解决下面的问题。\n问题:{{q}}\n\n"
                   "请阅读按用途整理的索引 {cap} 和算子索引 {ops} 。请只依据其中的内容回答:"
                   "(1) 使用的算子组合及顺序,(2) 局限与注意事项,(3) 参考页面的 URL。"
                   "文档中没有的内容请回答“文档中没有”,不要臆造算子名称。请用简体中文回答。"),
    },
    "tw": {
        "h": "向 AI 諮詢",
        "lead": "寫下您想做的檢測或量測,您自己的 AI 助理(如 Perplexity、ChatGPT)會閱讀 Fullseye 文件,並給出運算子的組合。",
        "label": "想諮詢的課題",
        "ph": "例:想在有光澤的金屬零件上找出細小刮痕",
        "copy": "複製諮詢內容", "ai": "選擇要諮詢的 AI", "go": "諮詢",
        "note": "您輸入的內容會在點選時傳送給所選的 AI 服務(不會傳送到本站)。回答請對照文件確認。",
        "empty": "請先寫下想諮詢的內容。",
        "copied": "已複製諮詢內容。若開啟的 AI 中沒有顯示問題,或 AI 回答無法讀取頁面,請貼上。",
        "failed": "無法複製。請選取下方文字手動複製。",
        "prompt": ("請告訴我如何用影像處理函式庫 Fullseye({site})解決下面的問題。\n問題:{{q}}\n\n"
                   "請閱讀依用途整理的索引 {cap} 與運算子索引 {ops} 。請只依據其中的內容回答:"
                   "(1) 使用的運算子組合與順序,(2) 限制與注意事項,(3) 參考頁面的 URL。"
                   "文件中沒有的內容請回答「文件中沒有」,不要自行編造運算子名稱。請用繁體中文回答。"),
    },
    "ko": {
        "h": "AI에게 상담하기",
        "lead": "하고 싶은 검사나 계측을 적으면, 사용 중인 AI(Perplexity, ChatGPT 등)가 Fullseye 문서를 읽고 연산자 조합을 답합니다.",
        "label": "상담할 과제",
        "ph": "예: 광택 있는 금속 부품의 가는 흠집을 찾고 싶다",
        "copy": "상담 문장 복사", "ai": "어느 AI에게 물을까요", "go": "상담하기",
        "note": "입력한 내용은 버튼을 누를 때 선택한 AI 서비스로 전달됩니다(이 사이트로는 전송되지 않습니다). 답은 문서로 확인해 주세요.",
        "empty": "먼저 상담할 내용을 적어 주세요.",
        "copied": "상담 문장을 복사했습니다. 열린 AI에 질문이 들어 있지 않거나 AI가 페이지를 읽을 수 없다고 답하면 붙여 넣으세요.",
        "failed": "복사하지 못했습니다. 아래 문장을 선택해 복사하세요.",
        "prompt": ("이미지 처리 라이브러리 Fullseye({site})로 다음 과제를 어떻게 풀 수 있는지 알려 주세요.\n과제: {{q}}\n\n"
                   "용도별 색인 {cap} 과 연산자 색인 {ops} 을 읽고, 거기에 적힌 내용만을 근거로 "
                   "(1) 사용할 연산자 조합과 순서, (2) 한계와 주의점, (3) 참고한 페이지의 URL을 답해 주세요. "
                   "문서에 없는 내용은 '문서에 없음'이라고 답하고, 연산자 이름을 지어내지 마세요. 한국어로 답해 주세요."),
    },
    "de": {
        "h": "Eine KI fragen",
        "lead": "Beschreiben Sie die Prüfung oder Messung, die Sie brauchen. Ihr eigener KI-Assistent (Perplexity, ChatGPT o. Ä.) liest die Fullseye-Dokumentation und schlägt eine Operatorkette vor.",
        "label": "Ihre Aufgabe",
        "ph": "Beispiel: feine Kratzer auf einem glänzenden Metallteil finden",
        "copy": "Frage kopieren", "ai": "Welche KI fragen", "go": "Fragen",
        "note": "Ihre Eingabe geht beim Klick an den gewählten KI-Dienst (nicht an diese Website). Bitte die Antwort anhand der Dokumentation prüfen.",
        "empty": "Bitte zuerst die Aufgabe beschreiben.",
        "copied": "Frage kopiert. Falls sie im geöffneten Assistenten nicht erscheint oder er die Seiten nicht lesen kann, bitte einfügen.",
        "failed": "Kopieren nicht möglich. Bitte den Text unten markieren und kopieren.",
        "prompt": ("Wie kann ich die folgende Aufgabe mit der Bildverarbeitungsbibliothek Fullseye ({site}) angehen?\nAufgabe: {{q}}\n\n"
                   "Lies den Anwendungsindex {cap} und den Operatorindex {ops} und antworte nur auf dieser Grundlage: "
                   "(1) welche Operatoren in welcher Reihenfolge, (2) Grenzen und Hinweise, (3) die URLs der verwendeten Seiten. "
                   "Wenn die Dokumentation etwas nicht abdeckt, sag das; erfinde keine Operatornamen. Antworte auf Deutsch."),
    },
    "hi": {
        "h": "AI से पूछें",
        "lead": "जो निरीक्षण या मापन करना है वह लिखें। आपका अपना AI सहायक (Perplexity, ChatGPT आदि) Fullseye के दस्तावेज़ पढ़कर ऑपरेटरों का क्रम सुझाएगा।",
        "label": "आप क्या करना चाहते हैं",
        "ph": "उदाहरण: चमकदार धातु के पुर्ज़े पर बारीक खरोंच ढूँढनी है",
        "copy": "प्रश्न कॉपी करें", "ai": "किस AI से पूछें", "go": "पूछें",
        "note": "आपका लिखा हुआ बटन दबाने पर चुनी हुई AI सेवा को जाता है (इस साइट को नहीं भेजा जाता)। उत्तर को दस्तावेज़ों से जाँच लें।",
        "empty": "पहले लिखें कि आप क्या करना चाहते हैं।",
        "copied": "प्रश्न कॉपी हो गया। यदि खुले हुए AI सहायक में प्रश्न न दिखे, या वह कहे कि पन्ने नहीं पढ़ सकता, तो इसे पेस्ट करें।",
        "failed": "कॉपी नहीं हो सका। नीचे का पाठ चुनकर कॉपी करें।",
        "prompt": ("इमेज प्रोसेसिंग लाइब्रेरी Fullseye ({site}) से नीचे दिया गया काम कैसे किया जा सकता है, बताइए।\nकाम: {{q}}\n\n"
                   "उपयोग के अनुसार बनी सूची {cap} और ऑपरेटर सूची {ops} पढ़ें और केवल उन्हीं के आधार पर उत्तर दें: "
                   "(1) कौन-से ऑपरेटर किस क्रम में, (2) सीमाएँ और सावधानियाँ, (3) जिन पन्नों का उपयोग किया उनके URL। "
                   "जो दस्तावेज़ों में नहीं है उसके लिए कहें कि 'दस्तावेज़ों में नहीं है'; ऑपरेटर के नाम गढ़ें नहीं। हिंदी में उत्तर दें।"),
    },
    "fr": {
        "h": "Demander à une IA",
        "lead": "Décrivez le contrôle ou la mesure à réaliser. Votre propre assistant IA (Perplexity, ChatGPT, etc.) lit la documentation de Fullseye et propose un enchaînement d’opérateurs.",
        "label": "Ce que vous voulez faire",
        "ph": "Exemple : trouver de fines rayures sur une pièce métallique brillante",
        "copy": "Copier la question", "ai": "Quelle IA interroger", "go": "Demander",
        "note": "Ce que vous saisissez est transmis, au clic, au service d’IA choisi (ce texte n’est pas envoyé à ce site). Vérifiez la réponse dans la documentation.",
        "empty": "Décrivez d’abord ce que vous voulez faire.",
        "copied": "Question copiée. Si elle n’apparaît pas dans l’assistant ouvert, ou s’il dit ne pas pouvoir lire les pages, collez-la.",
        "failed": "Copie impossible. Sélectionnez le texte ci-dessous et copiez-le.",
        "prompt": ("Comment aborder la tâche suivante avec Fullseye, une bibliothèque de traitement d’images ({site}) ?\nTâche : {{q}}\n\n"
                   "Lisez l’index par usage {cap} et l’index des opérateurs {ops}, et répondez uniquement à partir de leur contenu : "
                   "(1) quels opérateurs enchaîner et dans quel ordre, (2) limites et précautions, (3) les URL des pages utilisées. "
                   "Si la documentation ne couvre pas un point, dites-le ; n’inventez pas de noms d’opérateurs. Répondez en français."),
    },
}
ASK_SERVICES = (
    # (選ぶ値, 欄に出す名前, 入口, 課題を載せて開く URL の頭 —— 無ければ載せない = 貼り付けてもらう)
    # どれも非公式の入口(公式の文書が在るのは Claude のデスクトップ版の深いリンクだけ)。効かなくなっても、
    # 相談文はコピーしてあるので貼り付ければ使える。Claude は入力欄に文が入るだけで、送信は来場者が押す。
    ("pplx", "Perplexity", "https://www.perplexity.ai/", "https://www.perplexity.ai/search?q="),
    ("gpt", "ChatGPT", "https://chatgpt.com/", "https://chatgpt.com/?q="),
    ("claude", "Claude", "https://claude.ai/new", "https://claude.ai/new?q="),
)
#: 的の色(assets/make_icon.py と同じ値。tests/test_view2026_ask_2026_11_29.py が突き合わせる)。
ASK_ICON_COLORS = {"navy": "#0D2039", "teal": "#14B8A6", "amber": "#F5A524", "pale": "#FFF3D6"}
ASK_ICON = ('<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false">'
            '<circle cx="24" cy="24" r="24" fill="%(navy)s"/>'
            '<circle cx="24" cy="24" r="20" fill="none" stroke="%(teal)s" stroke-width="5"/>'
            '<circle cx="24" cy="24" r="14.2" fill="none" stroke="%(amber)s" stroke-width="3.2"/>'
            '<circle cx="24" cy="24" r="10.6" fill="%(pale)s"/>'
            '<text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" '
            'font-size="18" font-weight="700" fill="%(navy)s">?</text></svg>') % ASK_ICON_COLORS
#: ── 展示ごとの相談(作者 2026-11-29) ──────────────────────────────────────────────────────────────
#: 「別に右下固定でなくても、PoCの説明文の横に?アイコンをつけてもよい」「小さめの?アイコンにしておけば問題ない」
#: 「これで発表時に個別のPoCの説明がだいぶ省けるはずです。正直個別のPoCの中身はそこまで把握しきれていない」
#: → 答えの正確さが第一。AI に推測させず、**台帳の確認済みの説明をそのまま渡す**。
#: ・説明は展示 1 本につき小さなテキスト 1 枚(``view2026/ask/<id>.<ja|en>.txt``、数 KB)にして配る。おまけページは
#:   約 40 万字で AI が読み切れないが、この 1 枚なら読める。相談文には同じ文を貼り、URL も書く。
#: ・``?q=`` の URL には長さの上限があるので、URL に載せる説明は入る分だけ(題・lead・数字の順に先頭から)。
#:   コピーする相談文には全文を入れる。
#: ★説明のテキストを読みに行く ``fetch`` は 1 か所だけ。行き先は台帳の id から作る同じサイトの静的ファイルで、
#:   来場者が書いた文は載せない(「書いた文はこのサイトには送られません」を保つ)。
ASK_NOTE_DIR = BASE / "ask"
#: 説明のテキストを作る言語(``see`` / ``num`` の原文がある言語。ほかの言語のページは英語版を読む)。
ASK_NOTE_LANGS = ("ja", "en")
ASK_NOTE_SITE = ASK_SITE + "view2026/ask/"
#: 展示の相談で ``?q=`` に載せる相談文の上限(URL エンコード後のバイト数)。入口の URL と合わせて 6000 字未満に収める。
ASK_POC_URL_MAX = 5200
#: 展示の相談で ``?q=`` に載せる質問の字数。題と説明が加わるので、課題からの相談(ASK_URL_QUESTION_MAX)より短くする。
ASK_POC_URL_QUESTION_MAX = 100
#: 展示の相談で ``?q=`` に載せる題の上限(URL エンコード後のバイト数)。一覧の題には 200 字を超えるものがあり
#: (ヒンディー語は 1 字 = 9 バイト)、そのままだと説明を全部削っても 6000 字を超える。字数でなくバイト数で持つのは、
#: ラテン文字の長い題まで切らないため。コピーする相談文と、貼る説明の 1 行目は全文のまま。
ASK_POC_URL_LABEL_MAX = 1300
#: 説明のテキストの読み込みを待つ時間(ミリ秒)。会場の無線が詰まって応答が来ないとき、ここで打ち切って、
#: 説明なしの相談文(題と、説明のテキストの URL)に切り替える。打ち切りが無いと「読み込んでいます」のまま進めない。
ASK_NOTE_TIMEOUT_MS = 6000
ASK_NOTE_TEXT = {
    "ja": {"num": "測った数字", "see": "何が見えるか", "ops": "使った Fullseye の op", "src": "例のスクリプト",
           "raw": "スクリプトの本文", "video": "動画", "desc": "説明", "fig": "展示館の図の説明",
           "run": "動かし方(リポジトリを取得し、`pip install -e .` を済ませてから)",
           "foot": ("これは Fullseye の ViEW2026 の展示「{label}」の説明です(Fullseye の展示の台帳から生成。展示のページ: {page})。\n"
                    "Fullseye は画像検査・三次元計測・物理シミュレーションの基盤(オープンソース、Apache-2.0)。"
                    "公式サイト {site} · GitHub furuse-kazufumi/fullseye · PyPI fullseye")},
    "en": {"num": "Measured numbers", "see": "What it shows", "ops": "Fullseye ops used", "src": "Example script",
           "raw": "Raw script", "video": "Video", "desc": "Description", "fig": "Caption of the gallery figure",
           "run": "How to run (after cloning the repository and `pip install -e .`)",
           "foot": ("This is the description of the exhibit \"{label}\" that Fullseye shows at ViEW2026 "
                    "(generated from the project's exhibit ledger; exhibit page: {page}).\n"
                    "Fullseye is an open-source (Apache-2.0) foundation for image inspection, 3-D measurement and "
                    "physical simulation. Site {site} · GitHub furuse-kazufumi/fullseye · PyPI fullseye")},
}
#: 展示の相談の文言。``prompt`` の {label} {q} {url} {note} は欄のスクリプトが 1 回の置換で埋める。
#: ``unknown`` = 題の分からないまま開いて(``...?ask=<id>`` など)説明が見つからなかったとき、展示の指定を外して
#: 課題からの相談に戻したことを知らせる文(2026-11-30 の独立レビュー: 任意の ``?ask=<文字列>`` が、展示の題として
#: 公式の欄に太字で出ていた。id は題に出さない・64 字まで・索引の写しの名前は展示として開かない)。
ASK_POC_TEXT = {
    "ja": {
        "btn": "この展示を AI に聞く",
        "lead": "この展示について、お使いの AI に聞けます。質問を空のままにすると、概要を聞きます。",
        "ph": "例: この方法の限界は? ほかの材料にも使える?",
        "q": "この展示は何をしていて、何が分かるのですか。限界も教えてください。",
        "clear": "展示の指定を外す",
        "none": "(説明の本文は上の URL にあります)",
        "cut": "(説明はここで切れています。続きは上の URL の全文にあります)",
        "wait": "説明を読み込んでいます。少し待って、もう一度押してください。",
        "nonote": "説明を読み込めませんでした。相談文には説明の URL だけが入っています。",
        "unknown": "その展示の説明が見つかりませんでした。課題から相談できます。",
        "prompt": ("画像処理ライブラリ Fullseye({site})の展示「{{label}}」について教えてください。\n質問: {{q}}\n\n"
                   "この展示の公式の説明(展示の台帳の文)を下に貼ります(全文: {{url}})。\n---\n{{note}}\n---\n"
                   "この説明と、説明の中のリンク先に書かれていることだけを根拠に答えてください。"
                   "説明に無いことは「説明に無い」と答え、数字や op の名前を推測で作らないでください。"
                   "専門外の人にも分かる言葉で、日本語で答えてください。"),
    },
    "en": {
        "btn": "Ask an AI about this exhibit",
        "lead": "Ask your own AI assistant about this exhibit. Leave the box empty to ask for an overview.",
        "ph": "Example: what are the limits of this method? Does it work on other materials?",
        "q": "What does this exhibit do, and what does it show? Please explain its limits too.",
        "clear": "Stop asking about this exhibit",
        "none": "(the full description is at the URL above)",
        "cut": "(The description is cut here; the rest is in the full text at the URL above.)",
        "wait": "Loading the description. Wait a moment and press again.",
        "nonote": "The description could not be loaded. The question carries only its URL.",
        "unknown": "No description was found for that exhibit. You can ask about your own task instead.",
        "prompt": ("I have a question about the exhibit \"{{label}}\" of Fullseye, an image-processing library ({site}).\n"
                   "Question: {{q}}\n\n"
                   "Below is the project's own description of this exhibit, from its exhibit ledger (full text: {{url}}).\n---\n{{note}}\n---\n"
                   "Answer only from this description and the pages it links to. If something is not in the description, "
                   "say so; do not invent numbers or operator names. Use plain words a non-specialist can follow, "
                   "and answer in English."),
    },
    "zh": {
        "btn": "向 AI 询问这个展示",
        "lead": "可以就这个展示向您自己的 AI 助手提问。留空则询问概要。",
        "ph": "例:这种方法的局限是什么?能用于其他材料吗?",
        "q": "这个展示做了什么,能看出什么?也请说明它的局限。",
        "clear": "取消对展示的指定",
        "none": "(说明全文见上面的 URL)",
        "cut": "(说明在此截断,其余内容见上面 URL 的全文)",
        "wait": "正在读取说明,请稍候再点一次。",
        "nonote": "未能读取说明。咨询内容中只包含说明的 URL。",
        "unknown": "未找到该展示的说明。您可以直接就自己的课题咨询。",
        "prompt": ("我想了解图像处理库 Fullseye({site})的展示“{{label}}”。\n问题:{{q}}\n\n"
                   "下面是项目方对该展示的说明(摘自展示台账)(英文,全文:{{url}})。\n---\n{{note}}\n---\n"
                   "请只依据这段说明及其中链接页面的内容回答。说明中没有的内容请回答“说明中没有”,"
                   "不要臆造数字或算子名称。请用非专业人士也能看懂的话,用简体中文回答。"),
    },
    "tw": {
        "btn": "向 AI 詢問這個展示",
        "lead": "可以就這個展示向您自己的 AI 助理提問。留空則詢問概要。",
        "ph": "例:這種方法的限制是什麼?能用於其他材料嗎?",
        "q": "這個展示做了什麼,能看出什麼?也請說明它的限制。",
        "clear": "取消對展示的指定",
        "none": "(說明全文見上面的 URL)",
        "cut": "(說明在此截斷,其餘內容見上面 URL 的全文)",
        "wait": "正在讀取說明,請稍候再點一次。",
        "nonote": "未能讀取說明。諮詢內容中只包含說明的 URL。",
        "unknown": "找不到該展示的說明。您可以直接就自己的課題諮詢。",
        "prompt": ("我想了解影像處理函式庫 Fullseye({site})的展示「{{label}}」。\n問題:{{q}}\n\n"
                   "下面是專案方對該展示的說明(摘自展示台帳)(英文,全文:{{url}})。\n---\n{{note}}\n---\n"
                   "請只依據這段說明及其中連結頁面的內容回答。說明中沒有的內容請回答「說明中沒有」,"
                   "不要自行編造數字或運算子名稱。請用非專業人士也能看懂的話,用繁體中文回答。"),
    },
    "ko": {
        "btn": "이 전시를 AI에게 묻기",
        "lead": "이 전시에 대해 사용 중인 AI에게 물을 수 있습니다. 비워 두면 개요를 묻습니다.",
        "ph": "예: 이 방법의 한계는? 다른 재료에도 쓸 수 있나?",
        "q": "이 전시는 무엇을 하고, 무엇을 알 수 있습니까? 한계도 알려 주세요.",
        "clear": "전시 지정 해제",
        "none": "(설명 전문은 위 URL에 있습니다)",
        "cut": "(설명은 여기서 잘렸습니다. 나머지는 위 URL의 전문에 있습니다)",
        "wait": "설명을 불러오는 중입니다. 잠시 후 다시 눌러 주세요.",
        "nonote": "설명을 불러오지 못했습니다. 상담 문장에는 설명의 URL만 들어 있습니다.",
        "unknown": "해당 전시의 설명을 찾지 못했습니다. 과제를 적어 상담할 수 있습니다.",
        "prompt": ("이미지 처리 라이브러리 Fullseye({site})의 전시 '{{label}}'에 대해 알려 주세요.\n질문: {{q}}\n\n"
                   "이 전시에 대한 프로젝트의 공식 설명(전시 대장의 글)을 아래에 붙입니다(영문, 전문: {{url}}).\n---\n{{note}}\n---\n"
                   "이 설명과 설명 안의 링크에 적힌 내용만을 근거로 답해 주세요. 설명에 없는 내용은 '설명에 없음'이라고 답하고, "
                   "숫자나 연산자 이름을 지어내지 마세요. 비전문가도 이해할 수 있는 말로, 한국어로 답해 주세요."),
    },
    "de": {
        "btn": "Eine KI zu diesem Exponat fragen",
        "lead": "Fragen Sie Ihren eigenen KI-Assistenten zu diesem Exponat. Bleibt das Feld leer, wird nach einem Überblick gefragt.",
        "ph": "Beispiel: Wo liegen die Grenzen dieser Methode? Funktioniert sie bei anderen Materialien?",
        "q": "Was macht dieses Exponat und was zeigt es? Bitte auch die Grenzen erklären.",
        "clear": "Exponat abwählen",
        "none": "(die vollständige Beschreibung steht unter der URL oben)",
        "cut": "(Die Beschreibung ist hier abgeschnitten; der Rest steht im Volltext unter der URL oben.)",
        "wait": "Die Beschreibung wird geladen. Bitte kurz warten und erneut drücken.",
        "nonote": "Die Beschreibung konnte nicht geladen werden. Die Frage enthält nur ihre URL.",
        "unknown": "Zu diesem Exponat wurde keine Beschreibung gefunden. Sie können stattdessen Ihre eigene Aufgabe beschreiben.",
        "prompt": ("Ich habe eine Frage zum Exponat „{{label}}“ der Bildverarbeitungsbibliothek Fullseye ({site}).\n"
                   "Frage: {{q}}\n\n"
                   "Unten steht die projekteigene Beschreibung dieses Exponats aus dem Exponatverzeichnis (englisch, Volltext: {{url}}).\n---\n{{note}}\n---\n"
                   "Antworte nur auf Grundlage dieser Beschreibung und der darin verlinkten Seiten. Wenn etwas nicht in der "
                   "Beschreibung steht, sag das; erfinde keine Zahlen oder Operatornamen. Erkläre es für Nichtfachleute "
                   "verständlich und antworte auf Deutsch."),
    },
    "hi": {
        "btn": "इस प्रदर्शन के बारे में AI से पूछें",
        "lead": "इस प्रदर्शन के बारे में अपने AI सहायक से पूछ सकते हैं। खाली छोड़ने पर सारांश पूछा जाएगा।",
        "ph": "उदाहरण: इस विधि की सीमाएँ क्या हैं? क्या यह दूसरी सामग्री पर भी चलती है?",
        "q": "यह प्रदर्शन क्या करता है और इससे क्या पता चलता है? इसकी सीमाएँ भी बताइए।",
        "clear": "प्रदर्शन का चयन हटाएँ",
        "none": "(पूरा विवरण ऊपर दिए URL पर है)",
        "cut": "(विवरण यहाँ कटा है; बाकी ऊपर दिए URL के पूरे पाठ में है)",
        "wait": "विवरण लोड हो रहा है। थोड़ा रुककर फिर दबाएँ।",
        "nonote": "विवरण लोड नहीं हो सका। प्रश्न में केवल उसका URL है।",
        "unknown": "इस प्रदर्शन का विवरण नहीं मिला। आप अपने काम के बारे में पूछ सकते हैं।",
        "prompt": ("इमेज प्रोसेसिंग लाइब्रेरी Fullseye ({site}) के प्रदर्शन \"{{label}}\" के बारे में बताइए।\nप्रश्न: {{q}}\n\n"
                   "नीचे इस प्रदर्शन का project का अपना विवरण है, प्रदर्शन-सूची से (अंग्रेज़ी में, पूरा पाठ: {{url}})।\n---\n{{note}}\n---\n"
                   "केवल इस विवरण और इसमें दिए लिंक वाले पन्नों के आधार पर उत्तर दें। जो विवरण में नहीं है उसके लिए कहें कि "
                   "'विवरण में नहीं है'; संख्याएँ या ऑपरेटर के नाम गढ़ें नहीं। ऐसे शब्दों में समझाएँ जो गैर-विशेषज्ञ भी समझ सके, "
                   "और हिंदी में उत्तर दें।"),
    },
    "fr": {
        "btn": "Interroger une IA sur cette démonstration",
        "lead": "Interrogez votre propre assistant IA sur cette démonstration. Laissez le champ vide pour demander un aperçu.",
        "ph": "Exemple : quelles sont les limites de cette méthode ? Fonctionne-t-elle sur d’autres matériaux ?",
        "q": "Que fait cette démonstration et que montre-t-elle ? Expliquez aussi ses limites.",
        "clear": "Ne plus cibler cette démonstration",
        "none": "(la description complète se trouve à l’URL ci-dessus)",
        "cut": "(La description est coupée ici ; la suite se trouve dans le texte complet à l’URL ci-dessus.)",
        "wait": "Chargement de la description. Patientez un instant puis appuyez de nouveau.",
        "nonote": "La description n’a pas pu être chargée. La question ne contient que son URL.",
        "unknown": "Aucune description n’a été trouvée pour cette démonstration. Vous pouvez poser une question sur votre propre tâche.",
        "prompt": ("J’ai une question sur la démonstration « {{label}} » de Fullseye, une bibliothèque de traitement d’images ({site}).\n"
                   "Question : {{q}}\n\n"
                   "Voici la description de cette démonstration fournie par le projet, tirée de son registre (en anglais, texte complet : {{url}}).\n---\n{{note}}\n---\n"
                   "Répondez uniquement à partir de cette description et des pages qu’elle cite. Si un point n’y figure pas, "
                   "dites-le ; n’inventez ni chiffres ni noms d’opérateurs. Expliquez en termes simples pour un non-spécialiste "
                   "et répondez en français."),
    },
}
#: ── AI が公開ページを読めないとき(作者 2026-11-29) ───────────────────────────────────────────────
#: 「geminiとかはfullseyeのページは見えてなかったですね。同じような事は有るでしょう。」
#: → URL を読ませるだけの相談文にしない。課題からの相談では、用途別の索引の写し(``view2026/ask/capabilities.<ja|en>.txt``、
#:   1 行 = できること: 使う op の順/例)を、**コピーする相談文に貼る**。質問つきの URL には長さの上限があって
#:   載らないので、URL の相談文は「読めず、写しも無ければ、読めないと答える」と頼み、来場者にはコピーした文を貼ってもらう。
#:   展示の相談は、もとから説明の本文を貼っている。
#: ``noread`` = 相談文の末尾に足す 1 文 / ``index`` = 貼った写しの前に置く 1 文。
ASK_ROBUST_TEXT = {
    "ja": {"noread": "ページを読めず、下に索引の写しも無い場合は、推測で答えずに「ページを読めない」と答えてください。",
           "index": ("下は用途別の索引の写しです(1 行 = できること: 使う op の順/例のスクリプト)。"
                     "上の URL を読めない場合は、この写しだけを根拠に答えてください。")},
    "en": {"noread": ("If you cannot open these pages and no copy of the index is pasted below, "
                      "say that you cannot read them instead of guessing."),
           "index": ("Below is a copy of the capability index (one line per capability: operators in order / example scripts)."
                     " If you cannot open the URLs above, answer from this copy only.")},
    "zh": {"noread": "如果无法打开这些页面,且下面也没有附上索引的副本,请不要猜测,直接回答“无法读取页面”。",
           "index": ("下面是按用途整理的索引的副本(英文,每行一项:依次使用的算子/示例脚本)。"
                     "如果无法打开上面的 URL,请只依据这份副本回答。")},
    "tw": {"noread": "如果無法開啟這些頁面,且下面也沒有附上索引的副本,請不要猜測,直接回答「無法讀取頁面」。",
           "index": ("下面是依用途整理的索引的副本(英文,每行一項:依序使用的運算子/範例腳本)。"
                     "如果無法開啟上面的 URL,請只依據這份副本回答。")},
    "ko": {"noread": "이 페이지들을 열 수 없고 아래에 색인 사본도 없다면, 추측하지 말고 '페이지를 읽을 수 없음'이라고 답해 주세요.",
           "index": ("아래는 용도별 색인의 사본입니다(영문, 한 줄에 한 항목: 사용할 연산자 순서 / 예제 스크립트). "
                     "위 URL을 열 수 없다면 이 사본만을 근거로 답해 주세요.")},
    "de": {"noread": ("Wenn du diese Seiten nicht öffnen kannst und unten keine Kopie des Index steht, "
                      "rate nicht, sondern sag, dass du sie nicht lesen kannst."),
           "index": ("Unten steht eine Kopie des Anwendungsindex (englisch, eine Zeile pro Fähigkeit: Operatoren in Reihenfolge / "
                     "Beispielskripte). Wenn du die URLs oben nicht öffnen kannst, "
                     "antworte nur auf Grundlage dieser Kopie.")},
    "hi": {"noread": "यदि आप ये पन्ने नहीं खोल सकते और नीचे सूची की प्रति भी नहीं है, तो अनुमान न लगाएँ; कहें कि पन्ने पढ़े नहीं जा सके।",
           "index": ("नीचे उपयोग के अनुसार बनी सूची की प्रति है (अंग्रेज़ी में, हर पंक्ति में एक क्षमता: क्रम से ऑपरेटर / उदाहरण स्क्रिप्ट)। "
                     "यदि ऊपर के URL नहीं खुलते, तो केवल इसी प्रति के आधार पर उत्तर दें।")},
    "fr": {"noread": ("Si vous ne pouvez pas ouvrir ces pages et qu’aucune copie de l’index ne figure ci-dessous, "
                      "ne devinez pas : dites que vous ne pouvez pas les lire."),
           "index": ("Voici une copie de l’index par usage (en anglais, une ligne par capacité : opérateurs dans l’ordre / "
                     "scripts d’exemple). Si vous ne pouvez pas ouvrir les URL ci-dessus, "
                     "répondez uniquement à partir de cette copie.")},
}
#: ── ページの相談(作者 2026-11-30) ─────────────────────────────────────────────────────────────────
#: 「オペレータを探すの各INDEXのページにも「?」がほしいな」「operatorのhelpのページにもそれぞれ「?」があると尚よい」
#: 「ガイドのページにも「?」があるほうが便利だよね」
#: → ``ops/`` の下の全ページ(op の索引 68 本・op のヘルプ 3,859 本・ガイド 107 本ほか)に、右下の「?」を出す。
#: ・op のヘルプとガイド: 欄は**そのページを選んだ状態**で開く。相談文には、来場者が見ているページの本文をその場で
#:   読み取って貼る(展示の相談と同じく、AI に推測させず、書いてある文をそのまま渡す)。新しいファイルは作らず、
#:   どこにも読みに行かない。× を押すと、課題からの相談に替わる(欄を閉じて開き直すと、またそのページから)。
#: ・族の索引(``ops/<族>/INDEX.html``): 課題からの相談。相談文に「いま見ている一覧」の URL を 1 文で足す。
#: ・根の索引(``ops/INDEX*.html``、7 言語): 課題からの相談のまま(相談文の op の索引が、もともとこのページ)。
#: ・索引のページ(根も族も)の欄の説明には、op 1 本ずつの質問の仕方を 1 文で足す(``tip``)。op は 1 ページに
#:   最大 964 本並ぶので、op ごとの小さな「?」は置かない(op の名前を押した先のヘルプのページが、その op の「?」)。
#: ``prompt`` の {label} {q} {url} {note} は欄のスクリプトが 1 回の置換で埋める。``here`` の {url} も同じ。
#: 貼る本文の上限(字)。長いガイド(約 2 万字)は頭だけを貼り、切ったことを書く。全文はページの URL に在る。
ASK_PAGE_MAX = 12000
ASK_PAGE_TEXT = {
    "ja": {
        "lead": "このページについて、お使いの AI に聞けます。質問を空のままにすると、概要を聞きます。やりたいことから相談するときは × を押してください。",
        "ph": "例: どんな場面で使う? 引数や用語の意味は?",
        "q": "このページの内容を、何ができるか・どう使うか・注意点の順に説明してください。",
        "clear": "このページの指定を外す(やりたいことから相談する)",
        "none": "(本文は上の URL のページにあります)",
        "cut": "(本文はここで切れています。続きは上の URL のページにあります)",
        "here": "いま見ている一覧 {url} も読んでください。",
        "tip": "op 1 本ずつの質問は、op の名前を押して開くヘルプのページの「?」からどうぞ。",
        "prompt": ("画像処理ライブラリ Fullseye({site})の文書のページ「{{label}}」について教えてください。\n質問: {{q}}\n\n"
                   "このページ({{url}})の本文を下に貼ります。\n---\n{{note}}\n---\n"
                   "この本文と、上の URL のページとそのリンク先に書かれていることだけを根拠に答えてください。"
                   "そこに無いことは「このページには無い」と答え、数字や op の名前を推測で作らないでください。"
                   "上の URL を開けない場合は、貼った本文だけを根拠にし、本文が切れている先のことは推測せず「続きを読めない」と答えてください。"
                   "専門外の人にも分かる言葉で、日本語で答えてください。"),
    },
    "en": {
        "lead": "Ask your own AI assistant about this page. Leave the box empty to ask for an overview. Press × to ask about a task of your own instead.",
        "ph": "Example: when would I use this? What do the arguments and terms mean?",
        "q": "Explain this page: what it can do, how to use it, and what to watch out for.",
        "clear": "Stop asking about this page (ask about a task instead)",
        "none": "(the text is on the page at the URL above)",
        "cut": "(The text is cut here; the rest is on the page at the URL above.)",
        "here": "Also read the list I am looking at: {url}",
        "tip": "To ask about a single operator, open its help page and press the \"?\" there.",
        "prompt": ("Please tell me about the page \"{{label}}\" in the documentation of Fullseye, an image-processing library ({site}).\n"
                   "Question: {{q}}\n\n"
                   "The text of this page ({{url}}) is pasted below.\n---\n{{note}}\n---\n"
                   "Answer only from this text, the page at the URL above and the pages it links to. "
                   "If something is not covered there, say so; do not invent numbers or operator names. "
                   "If you cannot open the URL, answer from the pasted text only, and if that text was cut, "
                   "say that you cannot read the rest instead of guessing. "
                   "Use plain words a non-specialist can follow, and answer in English."),
    },
    "zh": {
        "lead": "可以就本页向您自己的 AI 助手提问。留空则询问概要。若想从自己的课题出发咨询,请点击 ×。",
        "ph": "例:这在什么场合使用?参数和术语是什么意思?",
        "q": "请按“能做什么、怎么用、注意事项”的顺序说明本页的内容。",
        "clear": "取消指定本页(改为从课题咨询)",
        "none": "(正文见上面 URL 的页面)",
        "cut": "(正文在此处截断,其余内容见上面 URL 的页面)",
        "here": "也请阅读我正在查看的列表 {url} 。",
        "tip": "想了解单个算子,请点开它的帮助页面,再点击那里的“?”。",
        "prompt": ("请介绍图像处理库 Fullseye({site})文档中的页面“{{label}}”。\n问题:{{q}}\n\n"
                   "下面附上该页面({{url}})的正文。\n---\n{{note}}\n---\n"
                   "请只依据这段正文、上面 URL 的页面及其链接页面的内容回答。"
                   "其中没有的内容请回答“本页中没有”,不要臆造数字或算子名称。"
                   "如果无法打开上面的 URL,请只依据所附正文回答;正文被截断之后的内容请不要猜测,直接回答“无法读取后续内容”。"
                   "请用非专业人士也能理解的语言,以简体中文回答。"),
    },
    "tw": {
        "lead": "可以就本頁向您自己的 AI 助理提問。留空則詢問概要。若想從自己的課題出發諮詢,請點選 ×。",
        "ph": "例:這在什麼場合使用?參數和術語是什麼意思?",
        "q": "請依「能做什麼、怎麼用、注意事項」的順序說明本頁的內容。",
        "clear": "取消指定本頁(改為從課題諮詢)",
        "none": "(正文請見上方 URL 的頁面)",
        "cut": "(正文在此處截斷,其餘內容請見上方 URL 的頁面)",
        "here": "也請閱讀我正在查看的清單 {url} 。",
        "tip": "想了解單一運算子,請點開它的說明頁面,再點選那裡的「?」。",
        "prompt": ("請介紹影像處理函式庫 Fullseye({site})文件中的頁面「{{label}}」。\n問題:{{q}}\n\n"
                   "下面附上該頁面({{url}})的正文。\n---\n{{note}}\n---\n"
                   "請只依據這段正文、上方 URL 的頁面及其連結頁面的內容回答。"
                   "其中沒有的內容請回答「本頁中沒有」,不要自行編造數字或運算子名稱。"
                   "如果無法開啟上方的 URL,請只依據所附正文回答;正文被截斷之後的內容請不要猜測,直接回答「無法讀取後續內容」。"
                   "請用非專業人士也能理解的語言,以繁體中文回答。"),
    },
    "ko": {
        "lead": "이 페이지에 대해 사용 중인 AI에게 물어볼 수 있습니다. 질문을 비워 두면 개요를 묻습니다. 하고 싶은 과제로 상담하려면 ×를 누르세요.",
        "ph": "예: 어떤 경우에 쓰나요? 인수와 용어의 의미는?",
        "q": "이 페이지의 내용을 무엇을 할 수 있는지, 어떻게 쓰는지, 주의점의 순서로 설명해 주세요.",
        "clear": "이 페이지 지정 해제(과제로 상담하기)",
        "none": "(본문은 위 URL의 페이지에 있습니다)",
        "cut": "(본문은 여기서 잘렸습니다. 나머지는 위 URL의 페이지에 있습니다)",
        "here": "지금 보고 있는 목록 {url} 도 읽어 주세요.",
        "tip": "연산자 하나에 대한 질문은, 그 연산자의 도움말 페이지를 열어 거기의 '?'를 눌러 주세요.",
        "prompt": ("이미지 처리 라이브러리 Fullseye({site}) 문서의 페이지 \"{{label}}\"에 대해 알려 주세요.\n질문: {{q}}\n\n"
                   "이 페이지({{url}})의 본문을 아래에 붙입니다.\n---\n{{note}}\n---\n"
                   "이 본문과 위 URL의 페이지, 그리고 그 링크 대상에 적힌 내용만을 근거로 답해 주세요. "
                   "거기에 없는 내용은 '이 페이지에 없음'이라고 답하고, 숫자나 연산자 이름을 지어내지 마세요. "
                   "위 URL을 열 수 없다면 붙여 넣은 본문만을 근거로 하고, 본문이 잘린 뒤의 내용은 추측하지 말고 "
                   "'나머지는 읽을 수 없음'이라고 답해 주세요. "
                   "비전문가도 이해할 수 있는 말로, 한국어로 답해 주세요."),
    },
    "de": {
        "lead": "Fragen Sie Ihren eigenen KI-Assistenten zu dieser Seite. Lassen Sie das Feld leer, um einen Überblick zu erhalten. Für eine Frage zu Ihrer eigenen Aufgabe drücken Sie ×.",
        "ph": "Beispiel: Wann verwende ich das? Was bedeuten die Argumente und Begriffe?",
        "q": "Erkläre diese Seite: was sie kann, wie man sie verwendet und worauf zu achten ist.",
        "clear": "Nicht mehr zu dieser Seite fragen (stattdessen zu einer Aufgabe)",
        "none": "(der Text steht auf der Seite unter der URL oben)",
        "cut": "(Der Text ist hier abgeschnitten; der Rest steht auf der Seite unter der URL oben.)",
        "here": "Lies auch die Liste, die ich gerade ansehe: {url}",
        "tip": "Für Fragen zu einem einzelnen Operator öffnen Sie dessen Hilfeseite und drücken dort das „?“.",
        "prompt": ("Erkläre mir bitte die Seite „{{label}}“ aus der Dokumentation der Bildverarbeitungsbibliothek Fullseye ({site}).\n"
                   "Frage: {{q}}\n\n"
                   "Der Text dieser Seite ({{url}}) steht unten.\n---\n{{note}}\n---\n"
                   "Antworte nur auf Grundlage dieses Textes, der Seite unter der URL oben und der dort verlinkten Seiten. "
                   "Was dort nicht steht, benenne als auf dieser Seite nicht beschrieben; erfinde keine Zahlen oder Operatornamen. "
                   "Wenn du die URL nicht öffnen kannst, antworte nur anhand des eingefügten Textes; ist er abgeschnitten, "
                   "rate nicht, sondern sag, dass du den Rest nicht lesen kannst. "
                   "Antworte allgemein verständlich und auf Deutsch."),
    },
    "hi": {
        "lead": "इस पन्ने के बारे में अपने AI सहायक से पूछ सकते हैं। खाली छोड़ने पर सारांश पूछा जाएगा। अपने काम के बारे में पूछना हो तो × दबाएँ।",
        "ph": "उदाहरण: यह कब काम आता है? आर्ग्युमेंट और शब्दों का क्या अर्थ है?",
        "q": "इस पन्ने को समझाइए: यह क्या कर सकता है, कैसे उपयोग करें, और किन बातों का ध्यान रखें।",
        "clear": "इस पन्ने के बारे में पूछना बंद करें (अपने काम के बारे में पूछें)",
        "none": "(पाठ ऊपर दिए URL के पन्ने पर है)",
        "cut": "(पाठ यहाँ कट गया है; बाकी ऊपर दिए URL के पन्ने पर है।)",
        "here": "जो सूची अभी खुली है उसे भी पढ़ें: {url}",
        "tip": "किसी एक ऑपरेटर के बारे में पूछना हो तो उसका सहायता पन्ना खोलें और वहाँ का \"?\" दबाएँ।",
        "prompt": ("इमेज प्रोसेसिंग लाइब्रेरी Fullseye ({site}) के दस्तावेज़ के पन्ने \"{{label}}\" के बारे में बताइए।\nप्रश्न: {{q}}\n\n"
                   "इस पन्ने ({{url}}) का पाठ नीचे चिपकाया गया है।\n---\n{{note}}\n---\n"
                   "केवल इस पाठ, ऊपर दिए URL के पन्ने और उससे जुड़े पन्नों के आधार पर उत्तर दें। "
                   "जो इनमें नहीं है उसके लिए कहें कि 'इस पन्ने पर नहीं है'; संख्याएँ या ऑपरेटर के नाम गढ़ें नहीं। "
                   "यदि ऊपर का URL नहीं खुलता, तो केवल चिपकाए गए पाठ के आधार पर उत्तर दें; पाठ जहाँ कटा है उसके आगे का अनुमान न लगाएँ, "
                   "कहें कि 'आगे का भाग पढ़ा नहीं जा सका'। "
                   "सरल शब्दों में, हिंदी में उत्तर दें।"),
    },
    "fr": {
        "lead": "Interrogez votre propre assistant IA sur cette page. Laissez le champ vide pour demander une vue d’ensemble. Pour poser une question sur votre propre tâche, appuyez sur ×.",
        "ph": "Exemple : quand l’utiliser ? Que signifient les arguments et les termes ?",
        "q": "Expliquez cette page : ce qu’elle permet, comment l’utiliser et les points d’attention.",
        "clear": "Ne plus interroger sur cette page (poser une question sur une tâche)",
        "none": "(le texte se trouve sur la page à l’URL ci-dessus)",
        "cut": "(Le texte est coupé ici ; la suite se trouve sur la page à l’URL ci-dessus.)",
        "here": "Lisez aussi la liste que je consulte : {url}",
        "tip": "Pour une question sur un seul opérateur, ouvrez sa page d’aide et appuyez sur le « ? » qui s’y trouve.",
        "prompt": ("Parlez-moi de la page « {{label}} » de la documentation de Fullseye, une bibliothèque de traitement d’images ({site}).\n"
                   "Question : {{q}}\n\n"
                   "Le texte de cette page ({{url}}) est collé ci-dessous.\n---\n{{note}}\n---\n"
                   "Répondez uniquement à partir de ce texte, de la page à l’URL ci-dessus et des pages qu’elle cite. "
                   "Si un point n’y figure pas, dites-le ; n’inventez ni chiffres ni noms d’opérateurs. "
                   "Si vous ne pouvez pas ouvrir l’URL, répondez uniquement à partir du texte collé ; s’il est coupé, "
                   "ne devinez pas la suite et dites que vous ne pouvez pas la lire. "
                   "Utilisez des mots simples et répondez en français."),
    },
}
#: 用途別の索引の写しのファイル名(``ask/capabilities.<ja|en>.txt``)。展示の id と重ならないことは ``ask_notes`` が確かめる。
ASK_INDEX_NAME = "capabilities"
ASK_INDEX_TEXT = {
    "ja": {"head": ("Fullseye でできること(用途別の索引の写し。もとのページ: {cap})\n"
                    "1 行 = できること: 使う op の順(→ で繋ぐ。順を決めていないものは「op:」)/例のスクリプト\n"
                    "op を名前から引く索引: {ops} ・ 例のスクリプトの置き場: {examples}(一部は examples_3d/)"),
           "ops": "op: ", "ex": "例: ", "limits": "", "sep": "/"},
    "en": {"head": ("What Fullseye can do (a copy of the capability index; original page: {cap})\n"
                    "One line per capability: operators in order (joined by →; \"ops:\" when no order is fixed) / "
                    "example scripts\n"
                    "Operator index by name: {ops} · example scripts: {examples} (a few are in examples_3d/)"),
           "ops": "ops: ", "ex": "examples: ", "limits": "", "sep": " / "},
}
ASK_STYLE = """<style>
.vask{position:fixed;right:14px;bottom:14px;z-index:30}
body{padding-bottom:72px}
.vask>summary{list-style:none;display:block;width:48px;height:48px;border-radius:50%;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.35);user-select:none}
.vask>summary::-webkit-details-marker{display:none}
.vask>summary svg{display:block}
.vask-p{position:absolute;right:0;bottom:58px;width:min(340px,calc(100vw - 28px));max-height:calc(100vh - 86px);overflow-y:auto;box-sizing:border-box;border:1px solid #d0d7de;border-radius:8px;padding:10px 12px;background:#fff;box-shadow:0 4px 16px rgba(0,0,0,.25);font-size:14px;line-height:1.5}
.vask-p p{margin:0 0 6px}
.vask-p [hidden]{display:none}
.vask-p textarea{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:6px 8px;border:1px solid #d0d7de;border-radius:6px}
.vask-p .vask-c{padding:6px 8px;border-radius:6px;background:#f6f8fa}
.vask-c button{float:right;width:24px;height:24px;margin:0 0 0 6px;padding:0;border:1px solid #d0d7de;border-radius:50%;background:#fff;color:#0D2039;font:inherit;line-height:1;cursor:pointer}
.vask-s{display:flex;flex-wrap:wrap;gap:2px 14px;margin:0 0 8px}
.vask-s label{display:inline-flex;align-items:center;gap:4px;cursor:pointer}
.vask-b{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.vask-b button,.vask-b a{font:inherit;line-height:1.2;padding:8px 12px;border:1px solid #0D2039;border-radius:6px;background:#fff;color:#0D2039;text-decoration:none;cursor:pointer}
.vask-b a{background:#0D2039;color:#fff;font-weight:700}
.vask-p .vask-k{margin:8px 0 2px;font-size:12px;color:#57606a}
.vask-p .vask-m{min-height:1.2em;color:#1a7f37}
.vask-p .vask-e{color:#9a6700}
.vask-p .vask-n{font-size:12px;color:#57606a;margin:0}
.vq{position:relative;display:none;box-sizing:border-box;width:20px;height:20px;margin:0 0 0 4px;padding:0;border:2px solid #14B8A6;border-radius:50%;background:#0D2039;color:#FFF3D6;font:700 12px/16px "Segoe UI","Helvetica Neue",Arial,sans-serif;text-align:center;vertical-align:text-bottom;cursor:pointer;-webkit-appearance:none;appearance:none}
.vq::after{content:"";position:absolute;left:-9px;top:-9px;right:-9px;bottom:-9px}
.vq:hover,.vq:focus-visible{background:#14B8A6;color:#0D2039}
@media screen{.vjs .vq{display:inline-block}}
.vqw{white-space:nowrap}
.vcell{position:relative}
.vcell>.vq{position:absolute;left:5px;top:5px;margin:0;box-shadow:0 0 0 1px rgba(255,255,255,.8)}
.vcell>.vq::after{left:-5px;top:-5px;right:-11px;bottom:-11px}
@media print{.vask,.vq{display:none}}
</style>"""
ASK_SCRIPT = """<script>
(function () {
  var box = document.getElementById("vask");
  if (!box) { return; }
  // The small "?" buttons (button.vq) do nothing without this script, so the style hides them until it runs.
  var root = document.documentElement;
  if (root && root.classList) { root.classList.add("vjs"); }
  var q = document.getElementById("vask-q"), msg = document.getElementById("vask-msg"), out = document.getElementById("vask-out");
  var go = document.getElementById("vask-go"), lead = document.getElementById("vask-lead");
  var pocRow = document.getElementById("vask-poc"), pocName = document.getElementById("vask-poc-name"), pocX = document.getElementById("vask-poc-x");
  var SERVICES = {%(services)s};
  var NOTES = "%(notes)s", NOTE_URL = "%(note_site)s", NOTE_LANG = "%(note_lang)s";
  var URL_Q = %(url_max)d, POC_Q = %(poc_q)d, ROOM = %(poc_room)d;
  var POC_L = %(poc_l)d;
  var WAIT_MS = %(wait_ms)d;
  var PH = q.getAttribute("placeholder") || "", poc = null, INDEX = "", wanted = false, opener = null;
  var pocLead = document.getElementById("vask-poc-lead"), POC_LEAD = pocLead ? pocLead.textContent : "";
  var POC_X = pocX ? pocX.getAttribute("title") || "" : "", cleared = false, PAGE_MAX = %(page_max)d, pageMemo;
  // Under /ops/ (only the box made for those pages carries data-page-prompt): a help page or a guide is asked about as a page;
  // the index of one family is named in the general question; the top index is the general question as it is.
  var where = (function () {
    var path = typeof location !== "undefined" && location.pathname ? location.pathname : "";
    var m = /\\/ops\\/(?:(.*)\\/)?([^\\/]+?)(?:\\.html)?$/.exec(path);
    if (!m || !box.getAttribute("data-page-prompt")) { return {}; }
    var url = "%(site)s" + path.replace(/^\\/+/, "");
    if (/^INDEX(\\.[a-z]+)?$/.test(m[2])) { return m[1] ? {index: true, here: url} : {index: true}; }
    return {page: url};
  })();
  // On an index, say where one operator is asked about: on that operator's own help page.
  if (where.index && lead && box.getAttribute("data-tip")) { lead.textContent = (lead.textContent || "") + box.getAttribute("data-tip"); }
  function chosen() {
    var r = box.querySelector('input[name="vask-ai"]:checked');
    return SERVICES[r ? r.value : ""] || SERVICES["%(first)s"];
  }
  function size(s) { try { return encodeURIComponent(s).length; } catch (e) { return Infinity; } }
  function enc(s) { try { return encodeURIComponent(s); } catch (e) { return encodeURIComponent(s.replace(/[\\uD800-\\uDFFF]/g, "")); } }
  function fill(tpl, v) { return tpl.replace(/\\{(label|q|url|note)\\}/g, function (m, k) { return v[k]; }); }
  function load(name) {
    if (typeof fetch !== "function") { return Promise.resolve(""); }
    // Give up after a few seconds: a stalled venue network must not leave the visitor waiting. Then the question goes without the description.
    return new Promise(function (resolve) {
      var done = false, ctl = typeof AbortController === "function" ? new AbortController() : null;
      var timer = setTimeout(function () { finish(""); if (ctl) { ctl.abort(); } }, WAIT_MS);
      function finish(s) { if (!done) { done = true; clearTimeout(timer); resolve(s); } }
      fetch(NOTES + name + "." + NOTE_LANG + ".txt", ctl ? {signal: ctl.signal} : undefined)
        .then(function (r) { return r.ok ? r.text() : ""; })
        .then(function (s) { finish(s.replace(/\\r\\n/g, "\\n")); }, function () { finish(""); });
    });
  }
  function wantIndex() {
    if (wanted) { return; }
    wanted = true;
    load("%(index_name)s").then(function (s) { INDEX = s.trim(); if (!INDEX) { wanted = false; } });
  }
  function text(forUrl) {
    var t = (q.value || "").replace(/\\s+/g, " ").trim();
    var lim = poc ? POC_Q : URL_Q;
    if (forUrl && t.length > lim) { t = t.slice(0, lim).replace(/[\\uD800-\\uDBFF]$/, "") + "\\u2026"; }
    if (!poc) {
      if (!t) { return ""; }
      var g = box.getAttribute("data-prompt").replace("{q}", function () { return t; });
      // On the index of one family, name that index too.
      if (where.here) { g += (box.getAttribute("data-here") || "").replace("{url}", function () { return where.here; }); }
      return !forUrl && INDEX ? g + "\\n\\n" + box.getAttribute("data-index") + "\\n" + INDEX : g;
    }
    // An exhibit and a page (a help page or a guide under /ops/) are asked about the same way, each with its own wording.
    var P = poc.page ? "data-page-" : "data-poc-";
    var tpl = box.getAttribute(P + "prompt"), note = (forUrl && poc.brief) || poc.note || box.getAttribute(P + "none"), lab = poc.label;
    // A very long title alone can overflow the link (a tile title may run past 200 characters): shorten it in the link only.
    if (forUrl && size(lab) > POC_L) {
      while (lab.length > 8 && size(lab) > POC_L) { lab = lab.slice(0, lab.length - 8); }
      lab = lab.replace(/[\\uD800-\\uDBFF]$/, "") + "\\u2026";
    }
    var v = {label: lab, q: t || box.getAttribute(P + "q"), url: poc.url, note: note};
    var s = fill(tpl, v), lo = 0, hi = note.length, mid, part, at;
    var cut = "\\n" + (box.getAttribute(P + "cut") || "\\u2026");
    if (!forUrl || size(s) <= ROOM) { return s; }
    while (lo < hi) {
      mid = (lo + hi + 1) >> 1;
      v.note = note.slice(0, mid) + cut;
      if (size(fill(tpl, v)) <= ROOM) { lo = mid; } else { hi = mid - 1; }
    }
    // Never cut mid-sentence (a dropped negation or half a number changes the meaning): back up to a sentence end and say it was cut.
    part = note.slice(0, lo);
    at = Math.max(part.lastIndexOf("\\u3002"), part.lastIndexOf("\\n"), part.lastIndexOf(". "));
    if (at > 60) { part = part.slice(0, at + 1); }
    v.note = part.replace(/\\s+$/, "") + cut;
    return fill(tpl, v);
  }
  function say(key) {
    msg.textContent = key ? (box.getAttribute("data-" + key) || "") : "";
    msg.className = key && key !== "copied" ? "vask-m vask-e" : "vask-m";
  }
  function legacy(s) {
    var ta = document.createElement("textarea"), ok = false;
    ta.value = s; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  function copy(s) {
    var done = function (ok) {
      say(ok ? (poc && !poc.note ? "nonote" : "copied") : "failed");
      out.hidden = ok;
      if (!ok) { out.value = s; out.focus(); out.select(); }
      return ok;
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(s).then(function () { return done(true); }, function () { return done(legacy(s)); });
    }
    return Promise.resolve(done(legacy(s)));
  }
  function need(ev) {
    // Pressed before the description arrived: do not hand over a question without it; ask the visitor to wait.
    if (poc && poc.loading) { if (ev) { ev.preventDefault(); } say("wait"); return ""; }
    var s = text(false);
    if (!s) { if (ev) { ev.preventDefault(); } say("empty"); q.focus(); }
    return s;
  }
  function setPoc(p) {
    poc = p;
    if (pocRow) { pocRow.hidden = !p; }
    if (lead) { lead.hidden = !!p; }
    if (pocName) { pocName.textContent = p ? p.label : ""; }
    q.setAttribute("placeholder", p ? (box.getAttribute((p.page ? "data-page-" : "data-poc-") + "ph") || PH) : PH);
    // The line under the name and the "x" say what is chosen: an exhibit, or (under /ops/) this page.
    if (pocLead) { pocLead.textContent = p && p.page ? (box.getAttribute("data-page-lead") || POC_LEAD) : POC_LEAD; }
    if (pocX && POC_X) {
      var x = p && p.page ? (box.getAttribute("data-page-clear") || POC_X) : POC_X;
      pocX.setAttribute("title", x); pocX.setAttribute("aria-label", x);
    }
    say(""); out.hidden = true; go.href = chosen()[0];
    if (!p && box.open) { wantIndex(); }
  }
  document.getElementById("vask-copy").addEventListener("click", function () {
    var s = need(null);
    if (s) { copy(s); }
  });
  go.addEventListener("click", function (ev) {
    var s = need(ev), row = chosen();
    if (!s) { go.href = row[0]; return; }
    go.href = row[1] ? row[1] + enc(text(true)) : row[0];
    copy(s);
  });
  if (pocX) { pocX.addEventListener("click", function () { cleared = true; setPoc(null); q.focus(); }); }
  function named(e) {
    // The accessible name is "<caption>: <name>" and the tooltip is the caption: what is left is the exhibit's name.
    var tip = e.getAttribute("title") || "", name = e.getAttribute("aria-label") || "";
    return tip && name.indexOf(tip + ": ") === 0 ? name.slice(tip.length + 2) : "";
  }
  // An exhibit id: 1 to 64 characters of [a-z0-9_], and not the name of the index copy (that file is not an exhibit).
  function okId(id) { return /^[a-z0-9_]{1,64}$/.test(id) && id !== "%(index_name)s"; }
  function openFor(id, label, from) {
    if (!okId(id)) { return; }
    // The id is never shown as a title (anyone can write one into a link). Until the name is known the title stays empty.
    var p = {id: id, label: label || "", named: !!label, note: "", loading: true, url: NOTE_URL + id + "." + NOTE_LANG + ".txt"};
    opener = from || null;
    // A question written for another exhibit (or for this page) is not about this one: start empty.
    // Kept: text written with nothing chosen (a problem first, then the exhibit), and text for the same exhibit opened again.
    if (poc && poc.id !== id) { q.value = ""; }
    setPoc(p);
    box.open = true;
    q.focus();
    load(id).then(function (s) {
      p.note = s.split(/\\r?\\n---\\r?\\n/)[0].trim();
      p.loading = false;
      if (!p.named) {
        // Opened with only an id (a link without a name, or "?ask=<id>" in the address) and no description came back
        // (unknown or withdrawn id, offline, timed out): go back to the general question and say so.
        if (!p.note) { if (poc === p) { setPoc(null); say("unknown"); } return; }
        // Otherwise the name is the first line of the description.
        p.label = p.note.split("\\n")[0].trim();
        if (poc === p && pocName) { pocName.textContent = p.label; }
      }
      if (poc === p && msg.textContent === (box.getAttribute("data-wait") || "")) { say(""); }
    });
  }
  function pageText() {
    // The text of the page as the visitor sees it. Left out: the site title the layout puts first, the footer, scripts.
    var root = document.querySelector ? document.querySelector(".markdown-body") : null, parts = [], main = [], label = "", i, c, s, em;
    if (!root || !root.children) { return null; }
    var h1s = root.querySelectorAll ? root.querySelectorAll("h1").length : 0;
    for (i = 0; i < root.children.length; i++) {
      c = root.children[i];
      if ((i === 0 && c.tagName === "H1" && h1s > 1) || /(^|\\s)footer(\\s|$)/.test(c.className || "")
          || c.tagName === "SCRIPT" || c.tagName === "STYLE") { continue; }
      s = (typeof c.innerText === "string" ? c.innerText : c.textContent || "");
      s = s.replace(/\\r\\n?/g, "\\n").replace(/[ \\t\\u00a0]+\\n/g, "\\n").replace(/\\n{3,}/g, "\\n\\n").trim();
      if (!label && c.tagName === "H1") { label = s.replace(/\\s+/g, " "); }
      // A paragraph that is one emphasised note (the caption of a figure the assistant cannot see) is left out of the short version.
      em = c.tagName === "P" && c.children && c.children.length === 1 && c.children[0].tagName === "EM"
        && (c.children[0].textContent || "").replace(/\\s+/g, "").length >= s.replace(/\\s+/g, "").length;
      if (s) { parts.push(s); if (!em) { main.push(s); } }
    }
    return {label: label, note: parts.join("\\n\\n"), brief: main.join("\\n\\n")};
  }
  function capped(note) {
    // A long guide: paste the head only, cut at the end of a line or a sentence, and say that it was cut.
    if (note.length <= PAGE_MAX) { return note; }
    var part = note.slice(0, PAGE_MAX).replace(/[\\uD800-\\uDBFF]$/, "");
    var at = Math.max(part.lastIndexOf("\\n"), part.lastIndexOf("\\u3002"), part.lastIndexOf(". "));
    if (at > PAGE_MAX / 2) { part = part.slice(0, at + 1); }
    return part.replace(/\\s+$/, "") + "\\n" + (box.getAttribute("data-page-cut") || "\\u2026");
  }
  function home() {
    // What the box asks about when no exhibit is chosen: this page (a help page or a guide), unless the visitor dropped it with the "x".
    if (!where.page || cleared) { return null; }
    if (pageMemo === undefined) { pageMemo = pageText() || null; }
    if (!pageMemo || !pageMemo.label || !pageMemo.note) { return null; }
    var p = {id: "", label: pageMemo.label, named: true, note: capped(pageMemo.note), loading: false, url: where.page, page: true};
    // The link has room for the head of the text only: it carries the short version (without the figure notes).
    // The copied question carries everything.
    if (pageMemo.brief && pageMemo.brief !== pageMemo.note) { p.brief = capped(pageMemo.brief); }
    return p;
  }
  function openGeneral(from) {
    opener = from || null;
    setPoc(home());
    box.open = true;
    q.focus();
    if (!poc) { wantIndex(); }
  }
  function askOf(href) {
    // "...?ask=<id>" asks about one exhibit, a bare "...?ask" opens the box. Anything else is not ours.
    var m = /[?&]ask(?:=([a-z0-9_]*))?(?:[&#]|$)/.exec(href || "");
    return m ? {id: m[1] || ""} : null;
  }
  document.addEventListener("click", function (ev) {
    var t = ev.target && ev.target.closest ? ev.target : null;
    if (!t) { return; }
    var b = t.closest("button.vq"), a = b ? null : t.closest("a[href]");
    if (b) {
      var card = b.closest(".vc"), head = card ? card.querySelector(".vh a") : null;
      // A tile or a video has no card heading: take the name from the button itself.
      openFor(b.getAttribute("data-ask") || "", head ? head.textContent.replace(/\\s+/g, " ").trim() : named(b), b);
      return;
    }
    // A "?" written as a plain link works where scripts do not run (GitHub, PyPI, articles). On this site it opens the box in place.
    var k = a ? askOf(a.getAttribute("href")) : null;
    // An id this box would not open is left to the browser, like any other link. So is a click meant for a new tab or window.
    if (!k || (k.id && !okId(k.id)) || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || ev.button) { return; }
    ev.preventDefault();
    if (k.id) { openFor(k.id, named(a), a); } else { openGeneral(a); }
  });
  box.addEventListener("change", function () { go.href = chosen()[0]; });
  box.addEventListener("toggle", function () {
    // Closing the box forgets the "x": the next opening starts from this page again (under /ops/).
    if (!box.open) { cleared = false; return; }
    q.focus();
    if (!poc) { var h = home(); if (h) { setPoc(h); } }
    if (!poc) { wantIndex(); }
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape" || !box.open) { return; }
    box.open = false;
    // Go back to the "?" that opened the box. The box sits at the end of the page: focusing its own button would strand a keyboard user there.
    var s = opener && opener.focus && opener.isConnected !== false ? opener : box.querySelector("summary");
    opener = null;
    if (s && s.focus) { s.focus(); }
  });
  var own = box.querySelector("summary");
  if (own && own.addEventListener) {
    own.addEventListener("click", function () {
      opener = null;
      // Under /ops/: choose the page before the box opens, so that its first frame already shows it ("toggle" arrives a moment later).
      if (!box.open && !poc) { var h = home(); if (h) { setPoc(h); } }
    });
  }
  // Deep link "...?ask=<id>" (or a bare "...?ask"): a "?" on GitHub, PyPI or in an article is a plain link that lands here with the box open.
  (function () {
    var k = askOf(typeof location !== "undefined" && location.search ? location.search : "");
    if (!k || (k.id && !okId(k.id))) { return; }
    // Handled once: take "ask" out of the address, so that a reload does not open the box again. Other parameters and the fragment stay.
    if (typeof history !== "undefined" && history.replaceState) {
      var rest = location.search.slice(1).split("&").filter(function (x) { return x && !/^ask(=|$)/.test(x); }).join("&");
      try { history.replaceState(history.state, "", location.pathname + (rest ? "?" + rest : "") + (location.hash || "")); } catch (e) {}
    }
    if (!k.id) { openGeneral(null); return; }
    var b = document.querySelector ? document.querySelector('button.vq[data-ask="' + k.id + '"]') : null;
    if (b && b.scrollIntoView) { b.scrollIntoView({block: "center"}); }
    if (b && b.click) { b.click(); } else { openFor(k.id, "", null); }
  })();
})();
</script>"""


def ask_prompt(lang: str) -> str:
    """相談文のひな形(``{q}`` に来場者の課題が入る)。 / The consultation prompt template for *lang*."""
    cap, ops = ASK_DOCS[lang]
    base = ASK_TEXT[lang]["prompt"].format(site=ASK_IDENT, cap=ASK_SITE + cap, ops=ASK_SITE + ops)
    return base + ("" if lang in ("ja", "zh", "tw") else " ") + ASK_ROBUST_TEXT[lang]["noread"]


def ask_poc_prompt(lang: str) -> str:
    """展示の相談文のひな形({label} {q} {url} {note} は欄のスクリプトが埋める)。 / The per-exhibit prompt template."""
    return ASK_POC_TEXT[lang]["prompt"].format(site=ASK_IDENT)


def ask_page_prompt(lang: str) -> str:
    """ページの相談文のひな形({label} {q} {url} {note} は欄のスクリプトが埋める)。 / The per-page prompt template."""
    return ASK_PAGE_TEXT[lang]["prompt"].format(site=ASK_IDENT)


def ask_here(lang: str) -> str:
    """族の索引で、課題からの相談文の後ろに足す 1 文({url} は欄のスクリプトが埋める)。前の文との間の空白つき。"""
    return ("" if lang in ("ja", "zh", "tw") else " ") + ASK_PAGE_TEXT[lang]["here"]


def ask_tip(lang: str) -> str:
    """索引のページで、欄の説明の後ろに足す 1 文(op 1 本ずつの質問の仕方)。前の文との間の空白つき。"""
    return ("" if lang in ("ja", "zh", "tw") else " ") + ASK_PAGE_TEXT[lang]["tip"]


def ask_note_lang(lang: str) -> str:
    """そのページの言語で読ませる説明のテキストの言語。 / Which note language a page of *lang* reads."""
    return lang if lang in ASK_NOTE_LANGS else "en"


def _raw_url(url: str) -> str:
    """GitHub の blob の URL を、本文をそのまま返す raw の URL にする(ほかの URL は空文字)。"""
    m = re.fullmatch(r"https://github\.com/([^/]+/[^/]+)/blob/(.+)", url)
    return "https://raw.githubusercontent.com/%s/%s" % (m.group(1), m.group(2)) if m else ""


def ask_note(d: dict, e: dict, lang: str) -> str:
    """展示 1 本の確認済みの説明(AI に読ませる小さなテキスト)。台帳の文をそのまま並べる(要約しない)。
    ``---`` より上が説明、下がこの文の素性。 / One exhibit's verified description as a small plain-text note."""
    if lang not in ASK_NOTE_LANGS:
        raise ValueError("説明のテキストを作らない言語: %s" % lang)
    t = ASK_NOTE_TEXT[lang]
    label = e["label"][lang]
    out = [label]
    if e.get("truth"):       # 真値の種類(合成か実データか)は先頭に置く。URL に載る説明は先頭から入る分だけ
        out.append("%s: %s" % (MAIN_TEXT[lang]["truth"], e["truth"][lang]))
    out += ["", e["lead"][lang].strip(), ""]
    if e["num"][lang].strip():
        out.append("%s: %s" % (t["num"], e["num"][lang].strip()))
    out += ["", "%s: %s" % (t["see"], e["see"][lang].strip()), ""]
    if e.get("ops"):
        out.append("%s: %s" % (t["ops"], " · ".join("`%s`" % op for op in e["ops"])))
    src = _source(d, e)
    if src:
        out.append("%s: %s" % (t["src"], src))
        if _raw_url(src):
            out.append("%s: %s" % (t["raw"], _raw_url(src)))
    youtube = youtube_url_for(e, lang)
    if youtube:
        out.append("%s: %s" % (t["video"], youtube))
    page = ASK_SITE + "view2026/" + ("" if lang == "ja" else lang + "/") + "more.html#" + _anchor(e["id"])
    out += ["", "---", t["foot"].format(label=label, page=page, site=ASK_SITE), ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


def _tile_anchor(pid: str) -> str:
    """絵だけの一覧(ぜんぶ見る)のタイルの錨。 / The anchor of one gallery tile."""
    return "a-" + pid.replace("_", "-")


def ask_caption_rows(d: dict) -> list[tuple[dict, dict]]:
    """説明つきの展示でない一覧の PoC のうち、図の説明文の台帳(``all_source``)に文が在るもの [(一覧の行, 台帳の行)]。
    *d* は公開範囲に絞ったもの(``public_data``)。台帳に無い行(ロボットの動画など)は説明を作らず、「?」も付けない。
    / Gallery rows that are not described exhibits but have a text in the caption ledger."""
    ledger = {e["id"]: e for e in json.loads((ROOT / d["all_source"]).read_text(encoding="utf-8"))["exhibits"]}
    described = {e["id"] for e in d["exhibits"]}
    return [(row, ledger[row["id"]]) for row in d["all"] if row["id"] not in described and row["id"] in ledger]


def ask_ids(d: dict) -> set[str]:
    """説明のテキストを配る id(= 「?」を付けられる id)。*d* は公開範囲に絞ったもの。 / Ids that have a note."""
    return {e["id"] for e in d["exhibits"]} | {row["id"] for row, _cap in ask_caption_rows(d)}


def _same_title(a: str, b: str) -> bool:
    """大文字小文字と記号だけが違う題か(同じ題を 2 行並べない)。"""
    def key(s):
        return re.sub(r"\W+", "", s).casefold()
    return key(a) == key(b)


def ask_caption_note(d: dict, row: dict, cap: dict, lang: str) -> str:
    """絵だけの一覧の PoC 1 本の説明。図の説明文の台帳の題・概要・説明をそのまま並べる(要約しない)。
    形は ``ask_note`` と同じ(1 行目が題、``---`` より下がこの文の素性)。

    台帳の ``caption_*`` は PoC 全体の説明板で、一覧のタイルに出ている絵の説明とは限らない(タイルの絵は別の図の
    ことが多い)。だから「図の説明」と名乗らず「説明」として出す。看板の図を差し替えた展示には、その図を説明する
    ``figure_caption_*`` が別に在る(展示館の生成器はこちらを先に使う)。在れば足す —— 落とすと、来場者が絵の中の
    物(橙のマスクなど)を聞いたとき、渡した説明にその話が無い(2026-11-29 の独立レビュー)。
    「動かし方」は台帳では Windows のランチャー ``py -3.11`` で書いてある。ほかの OS でも通じる ``python`` にする
    (表紙の「試してみる」と同じ書き方)。 / One gallery PoC's note, verbatim from the caption ledger."""
    if lang not in ASK_NOTE_LANGS:
        raise ValueError("説明のテキストを作らない言語: %s" % lang)
    t = ASK_NOTE_TEXT[lang]
    label = row["label"][lang]
    title, lead, caption = (cap["%s_%s" % (k, lang)].strip() for k in ("title", "lead", "caption"))
    if not title or not caption:
        raise ValueError("図の説明文の台帳の題か図の説明が空: %s (%s)" % (row["id"], lang))
    out = [label, ""]
    if not _same_title(title, label):
        out += [title, ""]
    if lead:                 # 概要は台帳の多くの行で空(題と説明は全部に在る)
        out += [lead, ""]
    out += ["%s: %s" % (t["desc"], caption), ""]
    figure = (cap.get("figure_caption_" + lang) or "").strip()
    if figure:
        out += ["%s: %s" % (t["fig"], figure), ""]
    if cap.get("ops"):
        out.append("%s: %s" % (t["ops"], " · ".join("`%s`" % op for op in cap["ops"])))
    if cap.get("run"):
        out.append("%s: %s" % (t["run"], ask_run_command(cap["run"])))
    src = _source(d, row)
    if src:
        out.append("%s: %s" % (t["src"], src))
        if _raw_url(src):
            out.append("%s: %s" % (t["raw"], _raw_url(src)))
    page = ASK_SITE + "view2026/" + ("" if lang == "ja" else lang + "/") + "more.html#" + _tile_anchor(row["id"])
    out += ["", "---", t["foot"].format(label=label, page=page, site=ASK_SITE), ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out))


def ask_run_command(run: str) -> str:
    """台帳の「動かし方」(Windows のランチャー ``py -3.11 …``)を、どの OS でも通じる ``python …`` に。"""
    return re.sub(r"(?<![\w-])py -3\.11 ", "python ", run)


def _viewer_ask_id(it: dict, asked) -> str | None:
    """「触って見る」の 1 本が指す説明の id(場を掃引する 3-D ``*_field`` は、元の展示の説明を使う)。無ければ None。"""
    base = it["id"][:-len("_field")] if it["id"].endswith("_field") else it["id"]
    for cand in (it["id"], base, "poc_" + base):
        if cand in asked:
            return cand
    return None


def ask_notes(d: dict) -> dict:
    """公開する展示と一覧の PoC の、全部の説明のテキスト {経路: 本文}。 / Every public note, keyed by output path."""
    public = public_data(d)
    if any(e["id"] == ASK_INDEX_NAME for e in public["exhibits"] + public["all"]):
        raise ValueError("展示の id が索引の写しのファイル名と重なる: %s" % ASK_INDEX_NAME)
    notes = {ASK_NOTE_DIR / ("%s.%s.txt" % (e["id"], lang)): ask_note(public, e, lang)
             for e in public["exhibits"] for lang in ASK_NOTE_LANGS}
    notes.update({ASK_NOTE_DIR / ("%s.%s.txt" % (row["id"], lang)): ask_caption_note(public, row, cap, lang)
                  for row, cap in ask_caption_rows(public) for lang in ASK_NOTE_LANGS})
    notes.update({ASK_NOTE_DIR / ("%s.%s.txt" % (ASK_INDEX_NAME, lang)): ask_capability_index(lang, d)
                  for lang in ASK_NOTE_LANGS})
    return notes


def ask_capability_index(lang: str, d: dict | None = None) -> str:
    """用途別の索引の写し(1 行 = できること)。AI が公開ページを読めないとき、相談文に貼って根拠にしてもらう。
    中身は ``docs/capabilities/*.md``(op の実在と連鎖の型は tests/test_capabilities.py が検める)の題・連鎖・例を
    そのまま並べる(日本語は限界も。概要の段落は入れない —— 入れると 1 枚 100 KB になり、貼るには重い)。 / A one-line-per-capability copy of the capability index, pasted into the copied question."""
    if lang not in ASK_NOTE_LANGS:
        raise ValueError("索引の写しを作らない言語: %s" % lang)
    import gen_capabilities_index as cap_index
    d = load() if d is None else d
    frozen_ids = set(frozen_capability_ids(d))
    t = ASK_INDEX_TEXT[lang]
    cap, ops = ASK_DOCS[lang]
    out = [t["head"].format(cap=ASK_SITE + cap, ops=ASK_SITE + ops,
                            examples="https://github.com/furuse-kazufumi/fullseye/tree/master/examples"), ""]
    for c in cap_index.load_all():
        if c["id"] not in frozen_ids:
            continue
        chain = " → ".join(c.get("pipeline") or []) or t["ops"] + ", ".join(c["ops"])
        parts = ["%s: %s" % (c["title"] if lang == "ja" else c["title_en"], chain)]
        if c.get("examples"):
            parts.append(t["ex"] + ", ".join(c["examples"][:2]))
        if t["limits"] and c.get("limits"):
            parts.append(t["limits"] + " ".join(str(c["limits"]).split()))
        out.append("- " + t["sep"].join(parts))
    return "\n".join(out) + "\n"


def _ask_button_bare(e: dict, lang: str) -> str:
    """小さな「?」のボタンそのもの。押すと右下の欄が、この展示を選んだ状態で開く。絵の角に重ねる所(一覧のタイル・動画)はこれ。
    / The small per-exhibit "?" button alone (used on the corner of a picture)."""
    name = "%s: %s" % (ASK_POC_TEXT[lang]["btn"], e["label"][lang])
    return '<button type="button" class="vq" data-ask="%s" title="%s" aria-label="%s">?</button>' % (
        e["id"], _attr(ASK_POC_TEXT[lang]["btn"]), _attr(name))


#: 文の末尾の「?」を、直前の文字と同じ行に留める包み(改行しない空白 + 「?」を ``white-space:nowrap`` の span に入れる)。
#: 素の半角空白や ``&nbsp;`` だけでは、Chrome は「?」の前で行を折る(2026-12-02 実測: 幅 360 の日本語の表紙で 35 個中 6 個が
#: 行頭に孤立。``&nbsp;`` だけでも幅 150〜420 px の掃引で 35/271 が孤立。この包みで 0)。``vqw`` の様式は ``ASK_STYLE``。
ASK_GLUE = '<span class="vqw">&nbsp;%s</span>'


def _ask_button(e: dict, lang: str) -> str:
    """説明文の横の小さな「?」(文の末尾に付ける形。「?」だけが次の行の先頭に落ちない)。 / The inline per-exhibit "?"."""
    return ASK_GLUE % _ask_button_bare(e, lang)


def _attr(text: str) -> str:
    """属性値。改行は ``&#10;``(HTML の塊の中に空行を作ると、kramdown が塊をそこで切る)。"""
    return html.escape(text, quote=True).replace("\n", "&#10;")


def _ask_block(lang: str, notes: str | None = None, page: bool = False) -> list[str]:
    """右下の「?」(押すと「AI に相談する」の欄が開く)。サーバー無し: 来場者自身の AI に渡す相談文を作るだけ。
    説明文の横の小さな「?」(``_ask_button``)を押すと、同じ欄がその展示を選んだ状態で開く。
    *notes* は説明のテキストの置き場(既定は ViEW のページから見た相対の位置。ほかのページはサイトの根からの位置を渡す)。
    *page* = ``ops/`` の下のページ用: ページの相談の文言(``data-page-*``・``data-here``・``data-tip``)を足す。"""
    t, p = ASK_TEXT[lang], ASK_POC_TEXT[lang]
    g = ASK_PAGE_TEXT[lang]
    extra = "" if not page else (
        ' data-page-prompt="%s" data-page-q="%s" data-page-ph="%s" data-page-none="%s" data-page-cut="%s" '
        'data-page-lead="%s" data-page-clear="%s" data-here="%s" data-tip="%s"'
        % tuple(_attr(s) for s in (ask_page_prompt(lang), g["q"], g["ph"], g["none"], g["cut"], g["lead"], g["clear"],
                                   ask_here(lang), ask_tip(lang))))
    first = ASK_SERVICES[0]
    radios = "".join('<label><input type="radio" name="vask-ai" value="%s"%s> %s</label>'
                     % (key, " checked" if key == first[0] else "", name) for key, name, _href, _q in ASK_SERVICES)
    services = ", ".join('"%s": ["%s", "%s"]' % (key, href, q) for key, _name, href, q in ASK_SERVICES)
    return [
        '<details class="vask" id="vask" data-prompt="%s" data-empty="%s" data-copied="%s" data-failed="%s" '
        'data-poc-prompt="%s" data-poc-q="%s" data-poc-ph="%s" data-poc-none="%s" data-index="%s" '
        'data-poc-cut="%s" data-wait="%s" data-nonote="%s" data-unknown="%s"%s>'
        % (_attr(ask_prompt(lang)), _attr(t["empty"]), _attr(t["copied"]), _attr(t["failed"]),
           _attr(ask_poc_prompt(lang)), _attr(p["q"]), _attr(p["ph"]), _attr(p["none"]),
           _attr(ASK_ROBUST_TEXT[lang]["index"]), _attr(p["cut"]), _attr(p["wait"]), _attr(p["nonote"]), _attr(p["unknown"]),
           extra),
        '<summary title="%s" aria-label="%s">%s</summary>' % (_attr(t["h"]), _attr(t["h"]), ASK_ICON),
        '<div class="vask-p">',
        "<p><b>%s</b></p>" % html.escape(t["h"]),
        '<p id="vask-lead">%s</p>' % html.escape(t["lead"]),
        '<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="%s" aria-label="%s">&#215;</button>'
        '<b id="vask-poc-name"></b><br><span id="vask-poc-lead">%s</span></p>'
        % (_attr(p["clear"]), _attr(p["clear"]), html.escape(p["lead"])),
        '<textarea id="vask-q" rows="3" maxlength="%d" placeholder="%s" aria-label="%s"></textarea>'
        % (ASK_QUESTION_MAX, _attr(t["ph"]), _attr(t["label"])),
        '<p class="vask-k" id="vask-ai-label">%s</p>' % html.escape(t["ai"]),
        '<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label">%s</div>' % radios,
        '<div class="vask-b"><a id="vask-go" href="%s" target="_blank" rel="noopener">%s</a>'
        '<button type="button" id="vask-copy">%s</button></div>'
        % (first[2], html.escape(t["go"]), html.escape(t["copy"])),
        '<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>',
        '<textarea id="vask-out" rows="4" readonly hidden aria-label="%s"></textarea>' % _attr(t["copy"]),
        '<p class="vask-n">%s</p>' % html.escape(t["note"]),
        "</div>",
        "</details>",
        "",
        ASK_SCRIPT % {"url_max": ASK_URL_QUESTION_MAX, "poc_q": ASK_POC_URL_QUESTION_MAX,
                      "poc_l": ASK_POC_URL_LABEL_MAX, "wait_ms": ASK_NOTE_TIMEOUT_MS,
                      "poc_room": ASK_POC_URL_MAX, "services": services, "site": ASK_SITE, "page_max": ASK_PAGE_MAX,
                      "first": first[0],
                      "notes": notes if notes is not None else ("" if lang == "ja" else "../") + "ask/",
                      "note_site": ASK_NOTE_SITE, "note_lang": ask_note_lang(lang), "index_name": ASK_INDEX_NAME},
        "",
    ]


#: ── どこでも使える「?」(作者 2026-11-30) ────────────────────────────────────────────────────────────
#: 「https://furuse.work/ にも各所に「?マーク」欲しくなるよ」「githubやPyPIでも「?」が使える所では使える様にしてた方が良い」
#: → GitHub・PyPI・記事ではスクリプトが動かない。だから「?」を**小さな絵つきのリンク**にする。行き先は公開サイトの
#:   ``…/view2026/more.html?ask=<id>``(展示 1 本)か ``…/?ask``(課題からの相談)。開いたページの欄のスクリプトが
#:   ``?ask=`` を読み、その展示を選んだ状態で欄を開く。公開サイトの中のリンクは、ページを移らずその場で欄を開く。
#: トップページ(docs/README*.md)の言語。README.md が ja、ほかは README.<lang>.md。
ASK_TOP_LANGS = ("ja", "en", "zh", "tw", "ko", "de")
#: 共通レイアウトがトップページに差し込むファイルの置き場(head.html = 様式、<lang>.html = 欄とスクリプト)。
ASK_INCLUDE_DIR = DOCS / "_includes" / "ask"
#: トップページから見た説明のテキストの置き場(サイトの根から)。
ASK_TOP_NOTES = "/view2026/ask/"
#: 「?」のリンクに使う小さな絵(説明文の横のボタン ``.vq`` と同じ見た目。20 px)。
ASK_LINK_ICON = DOCS / "assets" / "img" / "ask.svg"
ASK_LINK_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20" role="img" aria-label="?">'
    '<circle cx="10" cy="10" r="9" fill="%(navy)s" stroke="%(teal)s" stroke-width="2"/>'
    '<text x="10" y="14.3" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="12" '
    'font-weight="700" fill="%(pale)s">?</text></svg>\n') % ASK_ICON_COLORS
#: トップページの様式。本文(README*.md)には書かない —— GitHub 上の表示は素の表とリストのまま。
#: 入口(``table.vent``)と見どころ(``table.vhl``)は表で書いてあり、ここで格子に変える(スマートフォンは 2 列)。
#: PoC の折り畳みリスト(``details.vpoc``)は、1 本 = 小さな絵 + id + 名前 + 「?」のリンク(``a.vqa``)。
ASK_TOP_STYLE = """<style>
.markdown-body table.vent,.markdown-body table.vhl{display:block;width:auto;max-width:none;overflow:visible;border:0;margin:12px 0 20px}
.vent tbody,.vhl tbody{display:block}
.markdown-body table.vent tr,.markdown-body table.vhl tr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;border:0;background:none}
.markdown-body table.vhl tr+tr{margin-top:8px}
@media (min-width:600px){.markdown-body table.vent tr,.markdown-body table.vhl tr{grid-template-columns:repeat(4,minmax(0,1fr))}}
.markdown-body table.vent td,.markdown-body table.vhl td{display:block;width:auto;border:0;padding:0;text-align:center;font-size:13px;line-height:1.35}
.vent a,.vhl a{display:block;text-decoration:none;color:inherit}
.vent img,.vhl img{display:block;width:100%;max-width:100%;height:auto;aspect-ratio:1/1;object-fit:cover;border-radius:6px;background:#222;margin:0 0 4px}
.vent b{font-size:15px}
.vpoc>summary{cursor:pointer;padding:4px 0}
.markdown-body .vpoc ul{list-style:none;margin:6px 0 14px;padding:0;display:grid;grid-template-columns:minmax(0,1fr);gap:8px}
@media (min-width:700px){.markdown-body .vpoc ul{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 20px}}
.markdown-body .vpoc li{display:flow-root;min-height:64px;margin:0;font-size:14px;line-height:1.45}
.vpoc li>a:first-child img{float:left;width:64px;height:64px;margin:0 10px 0 0;object-fit:cover;border-radius:6px;background:#222}
.vpoc li code{font-size:12px}
.markdown-body a.vqa{display:inline-block;margin:0 0 0 2px;line-height:0;vertical-align:text-bottom}
.markdown-body a.vqa img{display:block;width:20px;height:20px;background:none}
.vaskline{font-size:14px}
</style>"""


def _liquid_raw(body: str, what: str) -> str:
    """Jekyll の Liquid に解釈させない 1 枚にする(``raw`` で包む。中に Liquid の印が無いことも確かめる)。"""
    if "{%" in body or "{{" in body:
        raise ValueError("差し込む 1 枚に Liquid の印が入っている(%s)" % what)
    return "{% raw %}\n" + body.rstrip("\n") + "\n{% endraw %}\n"


def ask_include_head() -> str:
    """トップページの head に差し込む様式(欄と「?」の様式 + トップページの格子とリスト)。言語に依らない。"""
    return _liquid_raw(ASK_STYLE + "\n" + ASK_TOP_STYLE, "head")


def ask_include(lang: str) -> str:
    """トップページの本文の後ろに差し込む 1 枚(右下の「?」の欄 + そのスクリプト)。
    / The consultation box that the site layout includes on the top page."""
    if lang not in ASK_TOP_LANGS:
        raise ValueError("トップページの無い言語: %s" % lang)
    return _liquid_raw("\n".join(_ask_block(lang, notes=ASK_TOP_NOTES)), lang)


#: ``ops/`` の下のページ(op の索引・op のヘルプ・ガイド)の言語。根の索引 ``ops/INDEX.<lang>.md`` が 7 言語ある
#: (op のヘルプは日本語、ガイドは ja / en / zh)。共通レイアウトが、経路の ``.<lang>.`` からこの中の 1 つを選ぶ。
ASK_OPS_LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi")
#: ``ops/`` の下のページが読み込む共通のファイルの置き場(``ask.css`` = 様式、``<lang>.js`` = 欄とスクリプト)。
#: 約 4,000 ページあるので、トップページのように欄をページに埋め込まない(1 ページ約 20 KB、全部で約 80 MB になる。
#: 配備物には 1 GB の上限が在る)。ページの側は読み込みの 2 行だけで、欄はスクリプトが本文の終わりに足す。
#: この置き場は生成器の持ち物: ここに在って生成物でないファイルは、次の生成で消す(``_includes/ask/`` と同じ扱い)。
ASK_ASSET_DIR = DOCS / "assets" / "ask"
ASK_ASSET_HEAD = ('// Fullseye: the "?" box (Ask an AI) for the pages under /ops/ (operator indexes, help pages, guides).\n'
                  "// Generated by tools/gen_view2026_pages.py; do not edit by hand.\n")


def ask_asset_css() -> str:
    """``ops/`` の下のページが読み込む様式(欄と「?」の様式。``<style>`` の中身だけ)。言語に依らない。"""
    head, tail = "<style>\n", "</style>"
    if not (ASK_STYLE.startswith(head) and ASK_STYLE.endswith(tail)):
        raise ValueError("欄の様式が <style> で包まれていない")
    return ASK_STYLE[len(head):-len(tail)]


def ask_asset_js(lang: str) -> str:
    """``ops/`` の下のページが読み込むスクリプト 1 本(欄を本文の終わりに足し、欄のスクリプトを動かす)。
    / The script a page under ``ops/`` loads: it appends the box to the page and runs the box script."""
    if lang not in ASK_OPS_LANGS:
        raise ValueError("ops/ の下に無い言語: %s" % lang)
    lines = _ask_block(lang, notes=ASK_TOP_NOTES, page=True)
    cut = lines.index("")
    box, script = "".join(lines[:cut]), lines[cut + 1]
    head, tail = "<script>\n", "</script>"
    if not (box.startswith("<details ") and box.endswith("</details>") and script.startswith(head) and script.endswith(tail)):
        raise ValueError("欄の形が変わった(%s)" % lang)
    if "\u2028" in box or "\u2029" in box:
        raise ValueError("欄に行区切りの文字が入っている(%s)" % lang)
    return (ASK_ASSET_HEAD
            + "(function () {\n"
            + '  if (!document.body || document.getElementById("vask")) { return; }\n'
            + '  var holder = document.createElement("div");\n'
            + "  holder.innerHTML = %s;\n" % json.dumps(box, ensure_ascii=False)
            + "  if (holder.firstChild) { document.body.appendChild(holder.firstChild); }\n"
            + "})();\n"
            + script[len(head):-len(tail)])


def ask_assets() -> dict:
    """``ops/`` の下のページが読み込む全部 {経路: 本文}。 / Everything the pages under ``ops/`` load."""
    out = {ASK_ASSET_DIR / "ask.css": ask_asset_css()}
    out.update({ASK_ASSET_DIR / ("%s.js" % lang): ask_asset_js(lang) for lang in ASK_OPS_LANGS})
    return out


def ask_includes() -> dict:
    """共通レイアウトが差し込む全部と、「?」のリンクの絵、``ops/`` の下のページが読み込む全部 {経路: 本文}。
    / Every layout include, the link icon, and the assets of the pages under ``ops/``."""
    out = {ASK_INCLUDE_DIR / "head.html": ask_include_head(), ASK_LINK_ICON: ASK_LINK_ICON_SVG}
    out.update({ASK_INCLUDE_DIR / ("%s.html" % lang): ask_include(lang) for lang in ASK_TOP_LANGS})
    out.update(ask_assets())
    return out


def load_youtube_data(path: Path = YOUTUBE_DATA) -> dict:
    """公開動画の実測台帳を読む。 / Load the measured public-video ledger."""
    return json.loads(path.read_text(encoding="utf-8"))


def validate_youtube(d: dict, ledger: dict) -> list[str]:
    """展示URLと公開動画台帳が1本も漏れず対応するか検める。 / Validate exhibit-to-video coverage."""
    bad: list[str] = []
    rows = ledger.get("videos", [])
    by_url = {row.get("url"): row for row in rows}
    urls: set[str] = set()
    exhibits = {e["id"]: e for e in d["exhibits"]}
    for e in d["exhibits"]:
        value = e.get("youtube_url", "")
        urls.update(u for u in ([value] if isinstance(value, str) else value.values()) if u)
    if len(by_url) != len(rows):
        bad.append("youtube_videos.json: url が重複している")
    if set(by_url) != urls:
        bad.append("youtube_videos.json と exhibits.json の動画URLが違う(台帳のみ %s / 展示のみ %s)" %
                   (sorted(set(by_url) - urls), sorted(urls - set(by_url))))
    if not YOUTUBE_URL_RE.fullmatch(str(ledger.get("channel_url", ""))):
        # チャンネルURLは動画URLとは形が違うので、https://www.youtube.com/ だけを別に見る。
        if not re.fullmatch(r"https://www\.youtube\.com/@[A-Za-z0-9_.-]+", str(ledger.get("channel_url", ""))):
            bad.append("youtube_videos.json: channel_url が YouTube のチャンネルURLでない")
    for url, row in by_url.items():
        if row.get("exhibit_id") not in exhibits:
            bad.append("youtube_videos.json: exhibit_id が展示に無い: %s" % row.get("exhibit_id"))
        if not str(row.get("title", "")).strip():
            bad.append("youtube_videos.json: 題が空: %s" % url)
        if not isinstance(row.get("duration_seconds"), int) or row["duration_seconds"] < 1:
            bad.append("youtube_videos.json: 長さが正の秒数でない: %s" % url)
        if row.get("language") not in ("all", "ja", "en"):
            bad.append("youtube_videos.json: language は all/ja/en: %s" % url)
    return bad


def youtube_video_for(e: dict, lang: str, ledger: dict) -> dict | None:
    """その言語で展示から開く公開動画の実測行。 / Measured video selected for an exhibit and language."""
    url = youtube_url_for(e, lang)
    return next((row for row in ledger["videos"] if row["url"] == url), None) if url else None


def _duration(seconds: int) -> str:
    """実測秒数を m:ss へ整形する。 / Format measured seconds as m:ss."""
    return "%d:%02d" % divmod(seconds, 60)


def _youtube_block(d: dict, lang: str, up: str, docs: str, ledger: dict, asked=frozenset()) -> list[str]:
    """表紙の、埋め込みを使わない公開動画カード。*asked* に在る展示には、絵の角に「?」を付ける。
    / Non-embedded public-video cards for the cover."""
    heading, watch, channel = VIDEO_TEXT[lang]
    by_id = {e["id"]: e for e in d["exhibits"]}
    selected: list[tuple[dict, dict]] = []
    for row in ledger["videos"]:
        e = by_id[row["exhibit_id"]]
        if youtube_url_for(e, lang) == row["url"]:
            selected.append((row, e))
    out = ['<a id="videos"></a>', "## " + heading, "", '<div class="vg vyt">']
    for row, e in selected:
        image = _representative_img(d, e, lang, up, docs, 320, alt=row["title"])
        title = html.escape(row["title"]) + (" " + JA_MARK_HTML if lang != "ja" and _KANA.search(row["title"]) else "")
        out.append('<div class="vcell"><a class="vyt-link" href="%s" target="_blank" rel="noopener">%s<b>&#9654;</b>'
                   '<span>%s<br><small>%s · %s</small></span></a>%s</div>' %
                   (row["url"], image, title, _duration(row["duration_seconds"]), watch,
                    _ask_button_bare(e, lang) if e["id"] in asked else ""))
    out += ["</div>", "", '<p><a href="%s" target="_blank" rel="noopener">%s</a></p>' %
            (ledger["channel_url"], channel), ""]
    return out


def _media_fn(d: dict, lang: str, docs: str):
    """タイルと行のリンク先。YouTube に本編があればそこへ、動く 3-D の HTML はそのページの言語で開く。"""
    def media(e):
        youtube = youtube_url_for(e, lang)
        if youtube:
            return youtube
        return docs + _media_rel(d, e) + ("?lang=" + lang if _is_viewer(d, e) else "")
    return media


def _tiles(d: dict, rows: list[dict], lang: str, up: str, docs: str, media) -> list[str]:
    """見どころのタイルの格子。"""
    out = ['<div class="vg">']
    for e in rows:
        lab = e["label"][lang]
        mark = "<b>&#9654;</b>" if e["motion"] else ""
        cap = "%s · %s" % (lab, _viewer_mb(d, e)) if _is_viewer(d, e) else lab
        out.append('<a href="%s">%s%s<span>%s%s</span></a>'
                   % (media(e), _representative_img(d, e, lang, up, docs, 320), mark, cap, _sa_small(e, lang)))
    return out + ["</div>", ""]


def _anchor(pid: str) -> str:
    """おまけページの詳細の項目の錨(本ページの「くわしく」の行き先)。"""
    return "d-" + pid.replace("_", "-")


def _brief_lines(d: dict, rows: list[dict], lang: str, media) -> list[str]:
    """本ページの展示 1 本の短い説明: 題(リンク)+ lead + 真値の種類 + 「くわしく」(おまけページの全文へ)。"""
    text = MAIN_TEXT[lang]
    out = []
    for e in rows:
        out.append("- **[%s](%s)**: %s" % (e["label"][lang], media(e), e["lead"][lang]))
        out.append("  %s: %s · [%s](more.md#%s)" % (text["truth"], e["truth"][lang], text["detail"], _anchor(e["id"])))
    return out + [""]


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


#: コードらしい語 = 下線でつないだ識別子(op の名前 find_caltab、変数名 n_glass、例のファイル名 poc_dem_terrain)と、
#: ライブラリの名前から点でつないだ呼び出し(np.nanmedian)。
#: 台帳の説明文には記法なしで書かれているので、ページへ出すときに等幅にする(2026-11-13、利用者の決まり:
#: プログラムのコード・op の名前・ファイル名は等幅)。下線の無い op 名(gaussian など)は文からは見分けられないので、
#: 「使った op」の行(元からコード記法)に任せる。
_CODE_WORD = re.compile(r"(?<![\w`/.\-])(?:(?:np|fs|cv2|scipy|skimage|fullseye)(?:\.[A-Za-z_][A-Za-z0-9_]*)+"
                        r"|[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)(?![\w`])")
#: 手を付けない区間: 既にコード記法の中、リンクの行き先、URL。
_CODE_SKIP = re.compile(r"(`[^`]*`|\]\([^)]*\)|https?://\S+)")


def _code_md(text: str) -> str:
    """Markdown の文の中のコードらしい語を `...` で囲む(既に囲ってある所・リンク先・URL は触らない)。"""
    parts = _CODE_SKIP.split(text)
    # ★地の文の | は \| にする。kramdown(GFM)は | を含む行を表として読み、絶対値の縦棒(|m|)が消える
    # (2026-11-29 の独立レビュー: 「くわしく」の 11 展示が表に化けていた)。コードの印の中・リンク先・URL は触らない。
    return "".join(p if i % 2 else _CODE_WORD.sub(lambda m: "`%s`" % m.group(0), p.replace("|", "\\|"))
                   for i, p in enumerate(parts))


def _code_html(escaped: str) -> str:
    """HTML のかたまりの中(Markdown が効かない所)の文のコードらしい語を <code> で囲む。渡すのは _esc 済みの文。"""
    return _CODE_WORD.sub(lambda m: "<code>%s</code>" % m.group(0), escaped)


INTRO_IMG = ("thumbs/fullseye_intro.jpg", 640, 468)   # tools/gen_view2026_thumbs.py の build_intro が作る(元は docs/articles/assets/hero_channels.png)


def _intro(d: dict, lang: str, up: str, ui: dict) -> list[str]:
    """題と発表の日時のすぐ下: Fullseye とは(段落 + 画像 + 読み物へのリンク)。標語はこの段落に含める(同じ事を 2 回言わない)。"""
    src, w, h = INTRO_IMG
    link = ""
    if lang in ABOUT_LANGS:
        link = '<p><a href="about.html">%s</a></p>' % ("Fullseye とは(読み物)" if lang == "ja" else "About Fullseye (reading)")
    alt = html.escape(ui["intro_alt"], quote=True)
    n_c_api = frozen_counts(d)["c_api_callable"]
    c_api = '<p>%s <a href="%s"><code>C_API.md</code></a></p>' % (_esc(ui["c_api_preview"].replace("{n_c_api}", str(n_c_api))), C_API_DOC_URL)
    return ['<div class="vintro"><img src="%s%s" alt="%s" width="%d" height="%d">'
            '<div class="vt"><p>%s</p>%s%s</div></div>' %
            (up, src, alt, w, h, _esc(ui["about"]), c_api, link), ""]


def _card(d: dict, e: dict, lang: str, up: str, docs: str, media, body: str, label: str | None = None,
          badge: str = "") -> str:
    """展示 1 本 = 画像 + 題 + 本文 の 1 かたまり(PC は画像が左、スマホは画像が上)。題は 1 回だけ出す(画像の alt は題と同じ文)。
    ``badge`` はタイル(画像)の左下に重ねる短い印(本ページでは真値の種類)。"""
    lab = label or e["label"][lang]
    url = media(e)
    attrs = ' target="_blank" rel="noopener"' if YOUTUBE_URL_RE.fullmatch(url) else ""
    mark = "<b>&#9654;</b>" if e["motion"] else ""
    img = _representative_img(d, e, lang, up, docs, 260, alt=lab)
    head = '<div class="vh"><a href="%s"%s>%s</a>%s</div>' % (url, attrs, _esc(lab), _sa_small(e, lang))
    return '<div class="vc"><a href="%s"%s>%s%s%s</a><div class="vt">%s%s</div></div>' % (
        url, attrs, img, mark, badge, head, body)


def truth_badge(e: dict, lang: str) -> str:
    """タイルに重ねる真値の印(2026-11-13、独立レビューの指摘: 合成の展示は、画像と題だけを見る人にも合成と分かるように)。
    本文の「真値: …」と同じ文を、全部の展示に同じ形で出す(合成だけに付けると、印の無い展示が実データに見える)。"""
    return '<i class="vtb">%s: %s</i>' % (MAIN_TEXT[lang]["truth"], _esc(e["truth"][lang]))


def _main_cards(d: dict, rows: list[dict], lang: str, up: str, docs: str, media) -> list[str]:
    """本ページ(8 言語とも同じ形): 展示 1 本 = 画像 + 題 + lead + 真値 + くわしく。"""
    text = MAIN_TEXT[lang]
    out = []
    for e in rows:
        body = '<p>%s%s</p><p class="vm">%s: %s · <a href="more.html#%s">%s</a></p>' % (
            _code_html(_esc(e["lead"][lang])), _ask_button(e, lang), text["truth"], _esc(e["truth"][lang]),
            _anchor(e["id"]), text["detail"])
        out += [_card(d, e, lang, up, docs, media, body, label=e["label"][lang], badge=truth_badge(e, lang)), ""]
    return out


def _viewer_thumb(d: dict, it: dict, up: str, docs: str) -> str:
    """「触って見る」の 1 本に添える小さな画像(その展示のサムネイル。新しい画像は作らない)。"""
    base = it["id"][:-len("_field")] if it["id"].endswith("_field") else it["id"]
    for cand in (base, "poc_" + base):
        for sub in ("", "all/"):
            if (BASE / "thumbs" / (sub + cand + ".jpg")).is_file():
                return "%sthumbs/%s%s.jpg" % (up, sub, cand)
    folder = DOCS / d["media_root"] / base
    for pattern in ("*_720.jpg", "*.jpg", "*.png"):
        found = sorted(folder.glob(pattern)) if folder.is_dir() else []
        if found:
            return "%s%s/%s/%s" % (docs, d["media_root"], base, found[0].name)
    raise FileNotFoundError("触って見る(%s)に添える画像が無い" % it["id"])


def _viewer_cards(d: dict, items: list, lang: str, up: str, docs: str, need_img: bool = True,
                  asked=frozenset()) -> list[str]:
    """触って見る: 1 本 = 小さな画像 + 題 + 1 行の説明。items = (リンク先, 項目, 容量の注記)。
    ``need_img=False``(おまけページ)は、添える画像の無い 1 本を題と説明だけで出す。
    *asked* に説明の在る 1 本には、説明の末尾に「?」を付ける(名前はカードの題)。"""
    out = []
    for link, it, mb in items:
        title = it["title"].get(lang, it["title"]["en"])
        line = it["line"].get(lang, it["line"]["en"])
        alt = html.escape(title, quote=True)
        ask_id = _viewer_ask_id(it, asked)
        mb += _ask_button({"id": ask_id, "label": {lang: title}}, lang) if ask_id else ""
        try:
            thumb = _viewer_thumb(d, it, up, docs)
        except FileNotFoundError:
            if need_img:
                raise
            out += ['<div class="vc vv"><div class="vt"><div class="vh"><a href="%s">%s</a></div><p>%s%s</p></div></div>'
                    % (link, _esc(title), _code_html(_esc(line)), mb), ""]
            continue
        out.append('<div class="vc vv"><a class="vvi" href="%s"><img src="%s" alt="%s" loading="lazy" width="96" height="96"></a>'
                   '<div class="vt"><div class="vh"><a href="%s">%s</a></div><p>%s%s</p></div></div>'
                   % (link, thumb, alt, link, _esc(title), _code_html(_esc(line)), mb))
        out.append("")
    return out


def _item_lines(d: dict, e: dict, lang: str, up: str, docs: str, ui: dict, media,
                glossary_ledger: dict, glossary: dict,
                anchor: bool = False) -> list[str]:
    """展示 1 本を代表図、題、lead、数値、op、用語の順に出す。 / Render one exhibit with its image and text."""
    num = " **%s**" % _code_md(e["num"][lang]) if e["num"][lang].strip() else ""
    src = _source(d, e)
    link = " [%s](%s)" % (ui["source"], src) if src else ""
    kind = ui[_media_kind(_media_rel(d, e))]
    if _is_viewer(d, e):
        kind += ", " + _viewer_mb(d, e)
    youtube_url = youtube_url_for(e, lang)
    youtube = (' <a href="%s" target="_blank" rel="noopener">YouTube</a>' % youtube_url
               if youtube_url else "")
    visual = '<a class="vdetail" href="%s">%s</a>' % (
        media(e), _representative_img(d, e, lang, up, docs, 160, alt=e["label"][lang]))
    out = ["- [%s](%s) (%s): %s%s" % (e["label"][lang], media(e), kind, _code_md(e["lead"][lang]),
                                        '<a id="%s"></a>' % _anchor(e["id"]) if anchor else ""),
           "  " + visual,
           "  %s%s%s" % (_code_md(e["see"][lang]), num, link + youtube)]
    if lang in ("ja", "en") and e.get("ops"):
        label = "使った Fullseye の op" if lang == "ja" else "Fullseye ops used"
        out.append("  %s: %s" % (label, " · ".join("`%s`" % op for op in e["ops"])))
    source_exhibit = glossary_ledger.get(e["id"])
    term_line = glossary_line(source_exhibit, lang, glossary) if source_exhibit else ""
    if term_line:
        out.append("  " + term_line)
    return out


def _first_sentence(text: str) -> str:
    """既存の lead から先頭の1文だけを選ぶ(要約を書き足さない)。 / Select, never rewrite, its first sentence."""
    match = re.match(r".*?[。！？।](?:[”’\"')】」])?|.*?[.!?](?=\s|$)", text)
    return match.group(0).strip() if match else text.strip()


def _detail_copy_lines(d: dict, e: dict, lang: str, ui: dict, glossary_ledger: dict, glossary: dict) -> list[str]:
    """従来の逐語の説明・数字・限界を閉じた詳細へ移す。 / Preserve the former verbatim detail in a fold."""
    num = " **%s**" % _code_md(e["num"][lang]) if e["num"][lang].strip() else ""
    src = _source(d, e)
    link = " [%s](%s)" % (ui["source"], src) if src else ""
    out = ["- " + _code_md(e["lead"][lang]), "", "- " + _code_md(e["see"][lang]) + num + link]
    if lang in ("ja", "en") and e.get("ops"):
        label = "使った Fullseye の op" if lang == "ja" else "Fullseye ops used"
        out += ["", "- %s: %s" % (label, " · ".join("`%s`" % op for op in e["ops"]))]
    source_exhibit = glossary_ledger.get(e["id"])
    term_line = glossary_line(source_exhibit, lang, glossary) if source_exhibit else ""
    if term_line:
        out += ["", "- " + term_line]
    return out


def _more_exhibit_cards(d: dict, rows: list[dict], lang: str, up: str, docs: str, ui: dict, media,
                        *, anchors: bool = False) -> list[str]:
    """おまけの展示を、絵・題・既存leadの1文・閉じた全文で出す。 / Visual extras cards with folded verbatim detail."""
    glossary_ledger, glossary = _glossary_inputs()
    out: list[str] = []
    for e in rows:
        lab = e["label"][lang]
        url = media(e)
        attrs = ' target="_blank" rel="noopener"' if YOUTUBE_URL_RE.fullmatch(url) else ""
        mark = "<b>&#9654;</b>" if e["motion"] else ""
        if anchors:
            out += ['<a id="%s"></a>' % _anchor(e["id"])]
        # 動く 3-D(触って見る HTML)は、題の横に種類と容量を出す(スマートフォンで開く前に重さが分かるように)
        size = (" <small>(%s, %s)</small>" % (ui[_media_kind(_media_rel(d, e))], _viewer_mb(d, e))
                if _is_viewer(d, e) else "")
        out += ['<div class="vc vmc">',
                '<a class="vcard-media" href="%s"%s>%s%s</a>' %
                (url, attrs, _representative_img(d, e, lang, up, docs, 260, alt=lab), mark),
                '<div class="vt">',
                '<div class="vh"><a href="%s"%s>%s</a>%s%s</div>' %
                (url, attrs, _esc(lab), size, _sa_small(e, lang)),
                '<p class="vbrief">%s%s</p>' % (_code_html(_esc(_first_sentence(e["lead"][lang]))),
                                                _ask_button(e, lang))]
        youtube = youtube_url_for(e, lang)
        if youtube:
            out += ['<p class="vm"><a href="%s" target="_blank" rel="noopener">%s</a></p>' %
                    (youtube, VIDEO_TEXT[lang][1])]
        out += ['<details markdown="1">', '<summary>%s</summary>' % MAIN_TEXT[lang]["detail"], ""]
        out += _detail_copy_lines(d, e, lang, ui, glossary_ledger, glossary)
        if e.get("detail_media"):
            out += ["", '<div class="vg vs">']
            for detail in e["detail_media"]:
                src = docs + detail["path"]
                label = detail["label"][lang]
                out.append('<a href="%s"><img src="%s" alt="%s" loading="lazy" width="200" height="200"></a>' %
                           (src, src, _esc(label)))
            out += ["</div>"]
        out += ["", "</details>", "</div>", "</div>", ""]
    return out


def _list_by_category(d: dict, rows: list[dict], lang: str, up: str, docs: str, ui: dict, media) -> list[str]:
    """「何が見えるか・測った数字」。分類ごとに並べる。"""
    out = ["## " + ui["h_list"], "", ui["list_intro"], ""]
    if lang not in DETAIL_CONTENT_LANGS:
        out += [ui["poc_caption_lang_note"], ""]     # 訳の無い展示は英語のまま出る(訳は ja/en だけ)
    for cat in d["categories"]:
        part = [e for e in rows if e["category"] == cat["id"]]
        if not part:
            continue
        out += ["**%s**" % cat[lang], ""]
        out += _more_exhibit_cards(d, part, lang, up, docs, ui, media, anchors=True)
    return out


def _share_alike_block(d: dict, lang: str, rows: list[dict]) -> list[str]:
    """継承条件つき(CC BY-SA など)のデータのコマを含む展示の帰属表示(タイルはリンクの中なので、
    出典とライセンスへのリンクはここに置く)。判定は tools/share_alike.py の台帳から。そのページに載る展示だけ。"""
    shown = {e["id"]: e for e in rows}
    sa_rows = [(pid, shown[pid]) for ds in share_alike.DATASETS for pid in ds["pocs"] if pid in shown]
    if not sa_rows:
        return []
    out = ["## " + share_alike.HEADING.get(lang, share_alike.HEADING["en"]), ""]
    for pid, e in sa_rows:
        ds = share_alike.dataset_for(pid)
        out.append("- **%s**: %s [%s](%s) · [%s](%s)" % (
            e["label"][lang], share_alike.attribution(pid, lang), ds["license"], ds["license_url"],
            ds["name"], ds["source_url"]))
    return out + [""]


def _caps_block(d: dict, lang: str, up: str, docs: str, ui: dict, media) -> list[str]:
    """できることを8枚の絵カードにし、従来の全リンクは分類ごとの詳細に置く。"""
    caps = view_capabilities(d)
    frozen = frozen_counts(d)
    ja_note = "" if lang == "ja" else " " + JA_MARK      # 説明のページは日本語だけ
    out = ["## " + ui["h_caps"], "", ui["caps_intro"].format(n=frozen["capabilities"]), ""]
    exhibits = {e["id"]: e for e in d["exhibits"]}
    for cat, exhibit_id in zip(d["capabilities"]["categories"], CAPABILITY_EXHIBITS, strict=True):
        rows = [c for c in caps if c["category"] == cat["ja"]]
        if not rows:
            continue
        e = exhibits[exhibit_id]
        url = media(e)
        attrs = ' target="_blank" rel="noopener"' if YOUTUBE_URL_RE.fullmatch(url) else ""
        out += ['<div class="vc vmc">',
                '<a class="vcard-media" href="%s"%s>%s</a>' %
                (url, attrs, _representative_img(d, e, lang, up, docs, 260, alt=cat[lang])),
                '<div class="vt">', '<div class="vh">%s</div>' % cat[lang],
                '<details markdown="1">', '<summary>%s</summary>' % MAIN_TEXT[lang]["detail"], ""]
        for c in rows:
            title = c[lang] if lang in ("ja", "en") else d["capabilities"]["titles"][c["id"]][lang]
            exs = " · ".join("[`%s`](%s/blob/master/%s)" % (x, d["repo"], _example_path(x)) for x in c["examples"])
            out.append("- %s: [%s](%scapabilities/%s.md)%s · %s %s" % (
                title, ui["caps_doc"], docs, c["id"], ja_note, ui["caps_ex"], exs))
        out += ["", "</details>", "</div>", "</div>", ""]
    return out + [
                  "[%s](%s/blob/master/examples/README.md)" % (ui["other_examples"].format(n=frozen["other_examples"]), d["repo"]),
                  ""]


def _all_block(d: dict, lang: str, up: str, docs: str, ui: dict, media, rows_all: list[dict],
               asked=frozenset()) -> list[str]:
    """冒頭の「ぜんぶ見る」。分類は全部開いておき、絵は小さな静止画だけ(GIF は使わない)。
    / Top gallery: every group open, small still thumbnails only.

    作者(2026-11-29、全部開いた版を見て): 「画像が多く分かりやすくなってますね」→ 開いたままにする。
    その版は一覧に GIF が 171 枚あり、見て回ると合計 69 MB だった(公開前の独立レビューの指摘)。
    静止画なら 323 枚で約 2 MB。動く展示は ▶ の印で示し、押した先で動く。"""
    frozen = frozen_counts(d)
    n_poc, n_other = frozen["more_poc"], frozen["more_other"]
    out = ['<section aria-labelledby="vall-heading">', '<h2 id="vall-heading">%s</h2>' % ui["h_all"],
           "", ui["all_count"].format(n=n_poc, m=n_other), ""]
    for g in d["groups"]:
        rows = [e for e in rows_all if e["group"] == g["id"]]
        if not rows:
            continue
        cells = []
        for e in rows:
            lab = e["label"][lang]
            mark = "<b>&#9654;</b>" if e["motion"] else ""
            # 錨はリンク自身に付ける(画像の後ろの空の span に付けると、飛んだ先で画像が画面の上に外れる)。
            # 「?」はリンクの外に置く(リンクの中にボタンは入れられない)。1 枚を div で包み、絵の左上の角に重ねる。
            cells.append('<div class="vcell"><a id="%s" href="%s">%s%s<span>%s%s</span></a>%s</div>'
                         % (_tile_anchor(e["id"]), media(e),
                            _representative_img(d, e, lang, up, docs, 200, True, still_only=True),
                            mark, lab, _sa_small(e, lang),
                            _ask_button_bare(e, lang) if e["id"] in asked else ""))
        out += ['<details class="vall" open><summary><b>%s</b> (%d)</summary>' %
                (g["name"][lang], frozen["groups"][g["id"]]),
                '<div class="vg vs">'] + cells + ["</div>", "</details>", ""]
    return out + ["</section>", ""]


#: 名刺の絵の下に置く出典の行の見出し。出典そのもの(台帳の ``credit``)はデータの名前とライセンス名で、訳さない。
CARD_CREDIT_LABEL = {
    "ja": "絵の元データ", "en": "Data behind the pictures", "zh": "图片所用数据", "tw": "圖片所用資料",
    "ko": "그림의 원자료", "de": "Daten hinter den Bildern", "hi": "चित्रों के पीछे का data", "fr": "Données à l’origine des images",
}


def _business_card_block(d: dict, lang: str, docs: str, ui: dict) -> list[str]:
    """名刺裏の絵を、対応する公開展示へ結ぶ。 / Link the card pictures to verified public exhibits.
    他者のデータから作った絵は、格子の下に出典を書く(2026-11-29 の独立レビュー: ハエの脳の絵 = CC BY 4.0 に
    出典がどこにも無かった。押した先は図そのもので、出典に行き着かない)。"""
    exhibits = {e["id"]: e for e in d["exhibits"]}
    all_rows = {e["id"]: e for e in d["all"]}
    cells, credits = [], []
    for row in d["business_cards"]:
        if not row["published"]:
            continue
        target = exhibits.get(row["target_id"], all_rows.get(row["target_id"]))
        label = target["label"][lang]
        cells.append('<a class="vcard-picture" href="#%s"><img src="%s%s" alt="%s" loading="lazy" width="200" height="200"></a>' %
                     (row["target_anchor"], docs, row["thumb_path"], _esc(label)))
        if row.get("credit"):
            source = _code_html(_esc(row["credit"]))
            if row.get("credit_url"):
                source = '<a href="%s" target="_blank" rel="noopener">%s</a>' % (row["credit_url"], source)
            credits.append('<a href="#%s">%s</a>: %s' % (row["target_anchor"], _esc(label), source))
    tail = ['<p class="vcredit">%s — %s</p>' % (CARD_CREDIT_LABEL[lang], " · ".join(credits))] if credits else []
    return ['<section id="business-card-pictures" aria-labelledby="business-card-pictures-heading">',
            '<h2 id="business-card-pictures-heading">%s</h2>' % ui["business_cards_h"], "",
            ui["business_cards_intro"], "", '<div class="vg vs">'] + cells + ["</div>"] + tail + ["</section>", ""]


def _series_block(d: dict, lang: str, up: str, ui: dict) -> list[str]:
    out = ["## " + ui["h_series"] + (" " + ui["series_lang_note"] if ui["series_lang_note"] else ""), "",
           '<div class="vser">']
    for s in d["series"]:
        url = s["url"]["ja"] if lang == "ja" else s["url"].get("en", s["url"]["ja"])
        out.append('<a href="%s"><img src="%sthumbs/%s" alt="%s" loading="lazy" width="480" height="270"><strong>%s</strong><span>%s</span></a>'
                   % (url, up, s["thumb"], s["label"][lang], s["label"][lang], s["desc"][lang]))
    return out + ["</div>", ""]


def _footer(d: dict, lang: str, docs: str, ui: dict) -> list[str]:
    """畳む節(試す・リンク・論文)。"""
    out = ['<details markdown="1">', "<summary><b>%s</b> (Python 3.11)</summary>" % ui["try"], "",
           TRY_CMD, "", ui["try_after"], "", "</details>", ""]
    mcp_note = "" if lang == "ja" else " " + JA_MARK
    out += ['<details markdown="1">', "<summary><b>%s</b></summary>" % ui["links"], "",
            "- [%s](%s)" % (ui["gh"], d["repo"]),
            "- [%s](%s%s)" % (ui["gallery"], docs, _doc("GALLERY", lang)),
            "- [%s](%s%s) · [%s](%sMCP.md)%s" % (ui["rag"], docs, _doc("AI_RAG_GUIDE", lang), ui["mcp"], docs, mcp_note),
            "- [%s](%s%s)" % (ui["index"], docs, _doc("README", lang)),
            "", "</details>", ""]
    title = d["paper"]["title_ja"]
    if lang != "ja":
        title = "%s %s (%s)" % (title, JA_MARK, ui["title_tr"])
    out += ['<details markdown="1">', "<summary><b>%s</b></summary>" % ui["paper"], "",
            "- **%s**: %s" % (ui["f_title"], title),
            "- **%s**: %s" % (ui["f_author"], ui["author"]),
            "- **%s**: %s" % (ui["f_venue"], ui["venue"]),
            _pdf_line(d, ui, lang),
            *(["- " + _poster_links(d, ui, lang)] if _poster_links(d, ui, lang) else []),
            "", "**%s**: %s" % (ui["f_abstract"], d["paper"]["abstract"][lang]),
            "", "</details>", ""]
    return out


def _field_mb(item: dict) -> str:
    """field_viewers の HTML の容量(MB、小数 1 桁、最小 0.1)。手で書かない。"""
    return "%.1f MB" % max(0.1, (BASE / item["path"]).stat().st_size / 1e6)


def build(d: dict, lang: str) -> str:
    """入口ページ。8 言語とも目玉・準目玉だけ(残りはその言語の more.md)。中身と並びは全言語で同じ
    (2026-11-13。それまで ja/en 以外は全展示を分類順に並べていて、目玉の顔ぶれと順が ja/en と違っていた)。"""
    d = public_data(d)
    frozen = frozen_counts(d)
    ui = {k: v.get(lang, "") for k, v in d["ui"].items()}
    glossary_ledger, glossary = _glossary_inputs()
    up = "" if lang == "ja" else "../"            # ページから docs/view2026/ への相対
    docs = up + "../"                              # ページから docs/ への相対
    media = _media_fn(d, lang, docs)
    main_rows = [e for e in d["exhibits"] if e.get("tier") in MAIN_TIERS]
    asked = ask_ids(d)

    sw = []
    for l in d["langs"]:
        name = d["ui"]["lang_name"][l]
        sw.append("**%s**" % name if l == lang else
                  "[%s](%s)" % (name, up + ("index.md" if l == "ja" else l + "/index.md")))
    poster = _poster_links(d, ui, lang)   # 発表の日時の行の後ろに、ポスターを取る入口
    out = _front_matter(lang) + ['<div class="vlang" markdown="1">', "", " · ".join(sw), "", "</div>", "",
           "# Fullseye — ViEW2026", "", ui["session"] + (" · " + poster if poster else ""), ""]
    out += _intro(d, lang, up, ui)
    out += [ui["tap"], ""]
    out += [MAIN_TEXT[lang]["more_top"].format(n=frozen["main"], m=frozen["more"]), ""]
    out += [STYLE, ""]
    if lang == "ja":
        # 送り先の言語は exhibits.json の langs から(zh / tw は上の行で別に分ける)。
        out += [REDIRECT.replace("@LATIN@", "|".join(
            l for l in d["langs"] if l not in ("ja", "zh", "tw"))), ""]

    # 公開動画は埋め込まず、ローカルの既存サムネイルから新しいタブで開く。
    out += _youtube_block(d, lang, up, docs, load_youtube_data(), asked)

    # 0. 触って見る(各ページは自分の言語で開く)。ja/en は場を掃引する動く 3-D(field_viewers)を先頭に置く
    #    (その HTML が ja/en だけなので、ほかの言語は 8 言語のビューアだけ)。
    vw = d["viewers"]
    out += ['<a id="viewers"></a>', "## " + vw["h"][lang], "", vw["intro"][lang], ""]
    cards = []
    if lang in FIELD_VIEWER_LANGS:
        for it in d["field_viewers"]["items"]:
            cards.append(("%s%s?lang=%s" % (up, it["path"], lang), it, " (%s)" % _field_mb(it)))
    by_id = {it["id"]: it for it in vw["items"]}
    shown = [by_id[i] for i in vw["main_ids"]]    # 先頭の数本だけ(残りはおまけページ)
    cards += [("%sviewers/%s.html?lang=%s" % (up, it["id"], lang), it, "") for it in shown]
    out += _viewer_cards(d, cards, lang, up, docs, asked=asked)

    # 1. 目玉・準目玉(展示 1 本 = 画像 + 題 + lead + 真値 + くわしく)
    for tier in MAIN_TIERS:
        rows = [e for e in main_rows if e["tier"] == tier]
        if not rows:
            continue
        out += ["## " + MAIN_TEXT[lang][tier], ""]
        if any(_untranslated(e, field, lang) for e in rows for field in TRANSLATED_CARD_FIELDS):
            out += [ui["featured_en_note"], ""]      # この節に英語のままの題か lead があれば知らせる。
        out += _main_cards(d, rows, lang, up, docs, media)
    out += _series_block(d, lang, up, ui)
    out += _share_alike_block(d, lang, main_rows)
    out += [MAIN_TEXT[lang]["more"], ""]
    out += _footer(d, lang, docs, ui)
    out += [ASK_STYLE, ""] + _ask_block(lang)
    return "\n".join(out)


def build_more(d: dict, lang: str) -> str:
    """おまけページ(8 言語)。本ページに載せない展示(できること・ぜんぶ見る・残りの説明)を置く。"""
    if lang not in d["langs"]:
        raise ValueError("more.md の言語が exhibits.json の langs に無い: %s" % lang)
    d = public_data(d)
    main_ids = {e["id"] for e in d["exhibits"] if e.get("tier") in MAIN_TIERS}
    rest = [e for e in d["exhibits"] if e["id"] not in main_ids]
    rows_all = [e for e in d["all"] if e["id"] not in main_ids]
    asked = ask_ids(d)
    ui = {k: v.get(lang, "") for k, v in d["ui"].items()}
    up = "" if lang == "ja" else "../"
    docs = up + "../"
    media = _media_fn(d, lang, docs)
    sw = []
    for l in d["langs"]:
        name = d["ui"]["lang_name"][l]
        sw.append("**%s**" % name if l == lang else
                  "[%s](%s)" % (name, up + ("more.md" if l == "ja" else l + "/more.md")))
    out = _front_matter(lang, more=True) + ['<div class="vlang" markdown="1">', "", " · ".join(sw), "", "</div>", "",
           "# " + MORE_TEXT[lang]["title"], "", MORE_TEXT[lang]["intro"], "", MORE_TEXT[lang]["back"], "",
           STYLE, MORE_STYLE, ""]
    text = MAIN_TEXT[lang]
    toc = [(ui["h_all"], "vall-heading"), (text["viewers_more"], "viewers-more"),
           (text["detail_h"], "exhibit-details"), (ui["h_caps"], "capabilities"),
           (ui["h_list"], "more-exhibits")]
    out += ['<nav class="vtoc" aria-label="Contents">%s</nav>' % " · ".join(
        '<a href="#%s">%s</a>' % (anchor, html.escape(label)) for label, anchor in toc), ""]
    out += _business_card_block(d, lang, docs, ui)
    out += _all_block(d, lang, up, docs, ui, media, rows_all, asked)

    vw = d["viewers"]
    on_main = set(vw["main_ids"])
    more_viewers = [it for it in vw["items"] if it["id"] not in on_main]
    cards = [("%sviewers/%s.html?lang=%s" % (up, it["id"], lang), it, "") for it in more_viewers]
    out += ['<a id="viewers-more"></a>', "## " + text["viewers_more"], ""]
    out += _viewer_cards(d, cards, lang, up, docs, need_img=False, asked=asked)
    out += ['<a id="exhibit-details"></a>', "## " + text["detail_h"], ""]
    if lang not in DETAIL_CONTENT_LANGS:
        out += [ui["featured_detail_en_note"], ""]   # 題と lead は翻訳済み、逐語の詳細本文は英語。
    detail_lang = _detail_content_lang(lang)
    detail_rows = []
    for e in d["exhibits"]:
        if e["id"] in main_ids:
            shown = dict(e, **{
                "label": {lang: e["label"][lang]},
                "lead": {lang: e["lead"][lang]},
                "see": {lang: e["see"][detail_lang]},
                "num": {lang: e["num"][detail_lang]},
            })
            detail_rows.append(shown)
    out += _more_exhibit_cards(d, detail_rows, lang, up, docs, ui, media, anchors=True)
    out += ['<a id="capabilities"></a>']
    out += _caps_block(d, lang, up, docs, ui, media)
    out += _share_alike_block(d, lang, rest + rows_all)
    out += ['<a id="more-exhibits"></a>']
    out += _list_by_category(d, rest, lang, up, docs, ui, media)
    out += [MORE_TEXT[lang]["back"], ""]
    out += [ASK_STYLE, ""] + _ask_block(lang)
    return "\n".join(out)


def _pdf_line(d, ui, lang):
    """論文 PDF の行。exhibits.json の paper.files {lang: 相対パス} のうち実在するものを言語名で並べる。
    日本語版は 2026-11-26 まで掲載しない(無ければ pdf_note の断り書き)。訳版(en/zh)は先に置ける。"""
    files = d["paper"].get("files", {})
    rel = "" if lang == "ja" else "../"
    avail = [(l, f) for l, f in files.items() if (BASE / f).is_file()]
    if not avail:
        return "- **%s**: %s" % (ui["f_pdf"], ui["pdf_note"])
    links = " · ".join("[%s](%s%s)" % (d["ui"]["lang_name"].get(l, l), rel, f) for l, f in avail)
    if "ja" not in dict(avail):
        links += "(%s: %s)" % (d["ui"]["lang_name"]["ja"], ui["pdf_note"])
    return "- **%s**: %s" % (ui["f_pdf"], links)


def _poster_links(d, ui, lang) -> str:
    """ポスター(A3 横 9 枚を 1 ページに並べた PDF と、その絵)へのリンク。台帳に無いか、ファイルが無ければ空文字。
    ポスターは日本語だけなので、ほかの言語のページでは (ja) の印を付ける。"""
    p = d.get("poster") or {}
    if not p or not all((BASE / str(p.get(k, ""))).is_file() for k in POSTER_MAGIC):
        return ""
    rel = "" if lang == "ja" else "../"
    return "[%s](%s%s) · [%s](%s%s)%s" % (ui["poster_pdf"], rel, p["pdf"], ui["poster_png"], rel, p["png"],
                                         "" if lang == "ja" else " " + JA_MARK)


def page_path(lang: str) -> Path:
    return BASE / "index.md" if lang == "ja" else BASE / lang / "index.md"


def more_page_path(lang: str) -> Path:
    return BASE / "more.md" if lang == "ja" else BASE / lang / "more.md"


def check_page(lang: str, text: str) -> list[str]:
    bad = []
    for i, line in enumerate(text.splitlines(), 1):
        if _LIQUID.search(line):
            bad.append("%s:%d Liquid の開き記号" % (lang, i))
        if lang != "ja" and _KANA.search(line) and JA_MARK not in line and JA_MARK_HTML not in line:
            bad.append("%s:%d 印の無いかな: %s" % (lang, i, line[:60]))
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="書かずに、commit 済みと食い違えば exit 1")
    a = ap.parse_args(argv)
    d = load()
    bad = validate(d)
    pages = {page_path(lang): (lang, build(d, lang)) for lang in d["langs"]}
    pages.update({more_page_path(lang): (lang, build_more(d, lang)) for lang in d["langs"]})
    for _, (l, t) in pages.items():
        bad += check_page(l, t)
    if bad:
        print("exhibits.json の検査に落ちた(何も書いていない):\n  " + "\n  ".join(bad), file=sys.stderr)
        return 1
    drift = sync_pages({p: t for p, (_, t) in pages.items()}, check=a.check, root=ROOT)
    # 展示ごとの説明のテキスト(AI に読ませる小さな 1 枚)。台帳から消えた展示のぶんは残さない。
    notes = ask_notes(d)
    note_drift = []
    for p, t in notes.items():
        old = p.read_text(encoding="utf-8") if p.is_file() else None
        if old != t:
            note_drift.append(p.relative_to(ROOT).as_posix())
            if not a.check:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(t, encoding="utf-8", newline="\n")
    for p in sorted(ASK_NOTE_DIR.glob("*.txt")) if ASK_NOTE_DIR.is_dir() else []:
        if p not in notes:
            note_drift.append(p.relative_to(ROOT).as_posix() + " (stale)")
            if not a.check:
                p.unlink()
    # トップページに共通レイアウトから差し込む様式と相談の欄(言語ごと)、「?」のリンクの絵。
    includes = ask_includes()
    for p, t in includes.items():
        old = p.read_text(encoding="utf-8") if p.is_file() else None
        if old != t:
            note_drift.append(p.relative_to(ROOT).as_posix())
            if not a.check:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(t, encoding="utf-8", newline="\n")
    stale = sorted(ASK_INCLUDE_DIR.glob("*.html")) if ASK_INCLUDE_DIR.is_dir() else []
    stale += sorted(p for p in ASK_ASSET_DIR.iterdir() if p.is_file()) if ASK_ASSET_DIR.is_dir() else []
    for p in stale:
        if p not in includes:
            note_drift.append(p.relative_to(ROOT).as_posix() + " (stale)")
            if not a.check:
                p.unlink()
    public = public_data(d)
    frozen = frozen_counts(d)
    if a.check:
        if drift or note_drift:
            print("生成物が古い: %s —— py -3.11 tools/gen_view2026_pages.py" % (drift + note_drift), file=sys.stderr)
            return 1
        print("ok: %d pages current (highlights %d, series %d, capabilities %d, all %d = PoC %d + %d)"
              % (len(pages), len(public["exhibits"]), len(d["series"]), frozen["capabilities"],
                 frozen["all_total"], frozen["all_poc"], frozen["all_other"]))
        return 0
    print("wrote %d / %d pages: %s" % (len(drift), len(pages), drift))
    print("wrote %d / %d exhibit notes" % (len(note_drift), len(notes)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
