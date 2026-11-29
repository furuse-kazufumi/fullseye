# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""ViEW のページの右下の「?」(押すと「AI に相談する」の欄が開く。サーバーを持たない簡易版、2026-11-29)。

作者の言葉(2026-11-29):
* 「fullseyeのページにAIによる相談機能をつけたらどうかなと思ってます」→ 簡易版(来場者自身の AI に渡す相談文を作る)。
* 「あくまで親切になるように補助的に置いておくものなので、あまりfullseyeのページに大きく占めない様に。
  ?マークのアイコンとかで置いておけばいい」「fullseyeのアイコンをベースに?マークアイコンを作れば良い」。
* 「perplexityに送るとかも有るのかね?」「相談の欄でどのAIで聞くか選べればいい」。
* 「これは質問を作った場合にfullseyeの質問だと認識されるのだろうか?」→ 相談文に公式サイト・GitHub・PyPI の名前を書く。

守ること:
* 場所を取らない: 閉じた状態は右下に固定した丸いアイコンだけ。既定で閉じている。
* 書いた文をこのサイトへ送らない(通信をしない)。HTML として DOM に入れない。
* 相談文が指す文書が実在する(無いページを AI に読ませない)。8 言語。
* 質問つきで開くリンクは非公式の仕組みなので補助。空のまま押しても課題を載せない。コピーできない環境では写せる欄を出す。
"""
from __future__ import annotations

import html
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
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi", "fr")
PAGES = ("index.md", "more.md")
_spec = importlib.util.spec_from_file_location("gen_view2026_pages_ask", ROOT / "tools" / "gen_view2026_pages.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

_URL = re.compile(r"https://furuse\.work/[A-Za-z0-9_./-]*")
_IDS = ("vask", "vask-q", "vask-ai-label", "vask-go", "vask-copy", "vask-msg", "vask-out")
_HOSTS = {"furuse.work", "www.perplexity.ai", "chatgpt.com", "claude.ai"}


def _page(lang: str, name: str = "index.md") -> str:
    sub = "" if lang == "ja" else lang + "/"
    return (DOCS / "view2026" / (sub + name)).read_text(encoding="utf-8")


def _box(lang: str, name: str = "index.md") -> str:
    """欄の HTML(``<details class="vask"`` から、その ``</details>`` まで)。"""
    page = _page(lang, name)
    a = page.index('<details class="vask"')
    b = page.index("\n</details>", a)
    return page[a:b + len("\n</details>")]


def _script(lang: str, name: str = "index.md") -> str:
    page = _page(lang, name)
    a = page.index("<script>", page.index('<details class="vask"')) + len("<script>")
    return page[a:page.index("</script>", a)]


def test_the_box_is_written_for_every_language():
    assert set(gen.ASK_TEXT) == set(LANGS) == set(gen.ASK_DOCS)
    keys = set(gen.ASK_TEXT["ja"])
    assert len(keys) >= 12, sorted(keys)
    for lang in LANGS:
        t = gen.ASK_TEXT[lang]
        assert set(t) == keys, (lang, sorted(set(t) ^ keys))
        assert all(isinstance(v, str) and v.strip() for v in t.values()), lang
    # 訳は写しでない(1 つの言語の文が、ほかの言語にそのまま入っていない)
    for key in ("h", "lead", "label", "ph", "copy", "ai", "go", "note", "empty", "copied", "failed", "prompt"):
        texts = [gen.ASK_TEXT[lang][key] for lang in LANGS]
        assert len(set(texts)) == len(LANGS), key


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("lang", LANGS)
def test_every_view_page_has_one_small_closed_help_icon(lang, name):
    page = _page(lang, name)
    for i in _IDS:
        assert page.count('id="%s"' % i) == 1, (lang, name, i, page.count('id="%s"' % i))
    box = _box(lang, name)
    t = gen.ASK_TEXT[lang]
    # 場所を取らない: 既定で閉じていて、見えるのは右下に固定した丸いアイコンだけ
    assert box.startswith('<details class="vask" id="vask" data-prompt="'), box[:80]
    # open は属性として見る(属性値の文言の中の語 —— 英語の "cannot open these pages" —— に当たらないよう、値を外してから)
    tag = re.sub(r'="[^"]*"', "", box[:box.index(">") + 1])
    assert tag.startswith("<details ") and not re.search(r"\bopen\b", tag), "%s %s: 欄が開いたまま出ている" % (lang, name)
    label = html.escape(t["h"], quote=True)
    assert '<summary title="%s" aria-label="%s"><svg ' % (label, label) in box, (lang, name)
    assert ".vask{position:fixed;" in page and "@media print{.vask,.vq{display:none}}" in page, (lang, name)
    for key in ("h", "lead", "ai", "go", "copy", "note"):
        assert html.escape(t[key]) in box, (lang, name, key)
    # 2 つのページで同じ欄(片方だけ古い文が残らない)
    assert box == _box(lang, "index.md") and _script(lang, name) == _script(lang, "index.md")


def test_the_icon_is_the_fullseye_bullseye_with_a_question_mark():
    """的(濃紺の地・ティールの輪・アンバーの輪)の中心を ? に替えた絵。色は正本 assets/make_icon.py と同じ。"""
    icon = re.search(r"<summary[^>]*>(<svg .*?</svg>)</summary>", _box("ja")).group(1)
    assert icon == gen.ASK_ICON
    brand = (ROOT / "assets" / "make_icon.py").read_text(encoding="utf-8").upper()
    assert set(gen.ASK_ICON_COLORS) == {"navy", "teal", "amber", "pale"}
    for name, colour in gen.ASK_ICON_COLORS.items():
        assert re.fullmatch(r"#[0-9A-F]{6}", colour), (name, colour)
        assert colour in brand, "%s %s は assets/make_icon.py の色でない" % (name, colour)
        assert colour in icon, name
    assert icon.count("<circle") == 4 and ">?</text>" in icon
    assert 'aria-hidden="true"' in icon, "絵は読み上げない(名前は summary の aria-label)"
    assert "<img" not in icon and "href" not in icon, "画像ファイルを足さない(インライン SVG)"


@pytest.mark.parametrize("lang", LANGS)
def test_the_visitor_picks_one_assistant_and_presses_one_button(lang):
    box = _box(lang)
    radios = re.findall(r'<input type="radio" name="vask-ai" value="([a-z]+)"( checked)?>', box)
    keys = [k for k, _name, _href, _q in gen.ASK_SERVICES]
    assert [r[0] for r in radios] == keys == ["pplx", "gpt", "claude"], radios
    assert [bool(r[1]) for r in radios] == [True, False, False], "既定は先頭(ログイン無しで使えて出典を示す Perplexity)"
    for _key, name, _href, _q in gen.ASK_SERVICES:
        assert "> %s</label>" % name in box, (lang, name)
    assert 'role="radiogroup" aria-labelledby="vask-ai-label"' in box
    links = re.findall(r"<a [^>]*>", box)
    assert links == ['<a id="vask-go" href="%s" target="_blank" rel="noopener">' % gen.ASK_SERVICES[0][2]], links
    # ボタンは「相談文をコピー」と、展示の指定を外す × の 2 つ(× は展示を選んだときだけ見える)
    assert box.count("<button") == 2 and 'id="vask-copy"' in box and 'id="vask-poc-x"' in box
    assert '<p id="vask-poc" class="vask-c" hidden>' in box, "%s: 展示の行が最初から見えている" % lang


@pytest.mark.parametrize("lang", LANGS)
def test_the_prompt_names_the_project_and_points_at_documents_that_exist(lang):
    prompt = gen.ask_prompt(lang)
    assert prompt.count("{q}") == 1, prompt
    assert not re.search(r"\{(site|cap|ops)\}", prompt), prompt
    m = re.search(r'data-prompt="([^"]*)"', _box(lang))
    assert m, lang
    assert html.unescape(m.group(1)) == prompt, lang
    # どの Fullseye かを取り違えない: 公式サイト・GitHub のリポジトリ・PyPI の名前(配布物の設定と同じ)
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'(?m)^name\s*=\s*"fullseye"', pyproject) and "furuse-kazufumi/fullseye" in pyproject
    for ident in ("https://furuse.work/", "GitHub: furuse-kazufumi/fullseye", "PyPI: fullseye"):
        assert ident in prompt, (lang, ident)
    pages = [u for u in _URL.findall(prompt) if u != "https://furuse.work/"]
    assert len(pages) >= 2, (lang, pages)
    for u in pages:
        rel = u[len("https://furuse.work/"):]
        assert rel.endswith(".html"), u
        src = DOCS / (rel[:-len(".html")] + ".md")
        assert src.is_file(), "%s: 相談文が指す %s の元 %s が無い" % (lang, u, src.relative_to(ROOT))
        assert len(src.read_text(encoding="utf-8")) > 2000, src


@pytest.mark.parametrize("lang", LANGS)
def test_no_blank_line_inside_the_box(lang):
    """★HTML の塊の中の空行は、kramdown が塊をそこで切る(欄の後半が本文として出る)。"""
    box = _box(lang)
    assert "\n\n" not in box, lang
    assert "&#10;" in box, "%s: 相談文の改行が &#10; になっていない" % lang
    assert box.count("<details") == box.count("</details>") == 1, lang
    assert box.count("<div") == box.count("</div>") == 3, lang
    assert box.count("<textarea") == box.count("</textarea>") == 2, lang
    page = _page(lang)
    assert not re.search(re.escape("{" + "{") + "|" + re.escape("{" + "%"), _script(lang)), "Liquid に取られる並びが在る"
    assert page.count("<script>") == page.count("</script>")


@pytest.mark.parametrize("lang", LANGS)
def test_what_the_visitor_types_never_becomes_markup_and_is_not_sent_anywhere(lang):
    js, box = _script(lang), _box(lang)
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                "XMLHttpRequest", "sendBeacon", "WebSocket", "new Image", "<form", "localStorage",
                "sessionStorage", "document.cookie", "<img", "<iframe"):
        assert bad not in js and bad not in box, (lang, bad)
    assert 'replace("{q}", function' in js, "%s: 課題の文中の $& が置換の記号として解釈される" % lang
    # 読みに行くのは展示の説明のテキスト 1 種だけ。行き先は台帳の id(英小文字・数字・_ だけ)から作り、書いた文は載せない。
    # 2 つ目の引数は、応答が来ないときに打ち切るための合図だけ(送る中身も、送り方の指定も無い)。
    assert js.count("fetch(") == 1, lang
    assert 'fetch(NOTES + name + "." + NOTE_LANG + ".txt", ctl ? {signal: ctl.signal} : undefined)' in js, lang
    assert "method:" not in js and "body:" not in js and "headers:" not in js, lang
    assert sorted(re.findall(r"\bload\(([^)]*)\)", js)) == ['"capabilities"', "id", "name"], "読みに行く先が増えた"
    # 展示の id は 1〜64 字の英小文字・数字・_ で、索引の写しの名前でないもの(それ以外は読みに行かず、欄も開かない)
    assert 'function okId(id) { return /^[a-z0-9_]{1,64}$/.test(id) && id !== "capabilities"; }' in js, lang
    assert 'if (!okId(id)) { return; }' in js and gen.ASK_INDEX_NAME == "capabilities", lang
    assert "textContent" in js
    assert set(re.findall(r"https://([A-Za-z0-9.-]+)", box + js)) == _HOSTS, lang
    by_key = {k: (href, q) for k, _name, href, q in gen.ASK_SERVICES}
    assert by_key["pplx"] == ("https://www.perplexity.ai/", "https://www.perplexity.ai/search?q=")
    assert by_key["gpt"] == ("https://chatgpt.com/", "https://chatgpt.com/?q=")
    assert by_key["claude"] == ("https://claude.ai/new", "https://claude.ai/new?q=")
    for key, (href, q) in by_key.items():
        assert '"%s": ["%s", "%s"]' % (key, href, q) in js, (lang, key)


@pytest.mark.parametrize("lang", LANGS)
def test_the_question_links_stay_short(lang):
    assert 0 < gen.ASK_URL_QUESTION_MAX <= gen.ASK_QUESTION_MAX
    assert 'maxlength="%d"' % gen.ASK_QUESTION_MAX in _box(lang)
    assert "var URL_Q = %d, POC_Q = %d, ROOM = %d;" % (
        gen.ASK_URL_QUESTION_MAX, gen.ASK_POC_URL_QUESTION_MAX, gen.ASK_POC_URL_MAX) in _script(lang)
    worst = gen.ask_prompt(lang).replace("{q}", "検" * gen.ASK_URL_QUESTION_MAX + "…")
    for _key, _name, _href, q in gen.ASK_SERVICES:
        if q:
            assert len(q + urllib.parse.quote(worst, safe="")) < 6000, (lang, q)


_NODE = r"""
const fs = require("fs");
const script = fs.readFileSync(process.argv[2], "utf8"), prompt = fs.readFileSync(process.argv[3], "utf8"), mode = process.argv[4];
function el(id) {
  return {id: id, value: "", textContent: "", hidden: true, open: false, href: "", attrs: {}, listeners: {}, style: {},
          getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
          setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(t, f) { this.listeners[t] = f; },
          focus() { this.focused = true; }, select() {}};
}
const els = {}, docListeners = {};
let picked = "pplx";
["vask", "vask-q", "vask-msg", "vask-out", "vask-copy", "vask-go", "vask-lead", "vask-poc", "vask-poc-name", "vask-poc-x"]
  .forEach(function (i) { els[i] = el(i); });
els["vask"].attrs = {"data-prompt": prompt, "data-empty": "EMPTY", "data-copied": "COPIED", "data-failed": "FAILED"};
els["vask"].querySelector = function (sel) { return sel.indexOf(":checked") >= 0 && picked ? {value: picked} : null; };
els["vask-go"].href = "https://www.perplexity.ai/";
const copied = [];
globalThis.document = {getElementById: function (i) { return els[i] || null; }, createElement: function () { return el("tmp"); },
                       addEventListener: function (t, f) { docListeners[t] = f; },
                       body: {appendChild() {}, removeChild() {}}, execCommand: function () { return false; }};
Object.defineProperty(globalThis, "navigator", {configurable: true, writable: true,
  value: mode === "ok" ? {clipboard: {writeText: function (s) { copied.push(s); return Promise.resolve(); }}} : {}});
new Function(script)();
async function click(id) {
  let prevented = false;
  els[id].listeners.click.call(els[id], {preventDefault() { prevented = true; }});
  await new Promise(function (r) { setTimeout(r, 5); });
  return prevented;
}
function pick(key) { picked = key; els["vask"].listeners.change.call(els["vask"], {}); }
(async function () {
  const out = {};
  els["vask-q"].value = "   ";
  out.emptyPrevented = await click("vask-go");
  out.emptyMsg = els["vask-msg"].textContent;
  out.emptyHref = els["vask-go"].href;
  els["vask-q"].value = "  <b>x</b> $& a\n b  ";
  await click("vask-copy");
  out.copyMsg = els["vask-msg"].textContent;
  out.copied = copied.slice();
  out.outHidden = els["vask-out"].hidden;
  out.outValue = els["vask-out"].value;
  els["vask-q"].value = "検".repeat(300);
  out.pplxPrevented = await click("vask-go");
  out.pplxHref = els["vask-go"].href;
  pick("gpt");
  out.gptBase = els["vask-go"].href;
  out.gptPrevented = await click("vask-go");
  out.gptHref = els["vask-go"].href;
  pick("claude");
  out.claudePrevented = await click("vask-go");
  out.claudeHref = els["vask-go"].href;
  picked = "pplx";
  els["vask-q"].value = "検".repeat((+process.argv[5] || 200) - 1) + "😀😀";      // 切れ目が絵文字(サロゲート対)の真ん中
  out.emojiPrevented = await click("vask-go");
  out.emojiHref = els["vask-go"].href;
  picked = "";
  await click("vask-go");
  out.nothingPickedHref = els["vask-go"].href;
  els["vask"].open = true;
  docListeners.keydown({key: "Escape"});
  out.closedByEscape = els["vask"].open === false;
  process.stdout.write(JSON.stringify(out));
})();
"""


def _node() -> str:
    """Node の実行ファイル。手元に無ければ skip、GitHub Actions の上で無ければ失敗にする(どこでも skip にすると、
    欄のスクリプトを動かす試験が走らないまま緑になる。tests/test_view2026_poc_ask_2026_11_29.py の ``_node`` と同じ)。"""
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


@pytest.mark.parametrize("mode", ["ok", "no-clipboard"])
def test_the_script_behaves_when_driven(tmp_path, mode):
    """欄のスクリプトを Node で実際に動かす(空・コピー・写せる欄・AI の選択・質問つきのリンク・Esc で閉じる)。"""
    node = _node()
    (tmp_path / "ask.js").write_text(_script("ja"), encoding="utf-8")
    (tmp_path / "prompt.txt").write_text(gen.ask_prompt("ja"), encoding="utf-8")
    (tmp_path / "run.js").write_text(_NODE, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "run.js"), str(tmp_path / "ask.js"), str(tmp_path / "prompt.txt"), mode, str(gen.ASK_URL_QUESTION_MAX)],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads(r.stdout)
    # 空のまま押したら、課題を載せず、行き先は選んだ AI の入口のまま
    assert out["emptyPrevented"] is True and out["emptyMsg"] == "EMPTY", out
    assert out["emptyHref"] == "https://www.perplexity.ai/", out
    question = "<b>x</b> $& a b"                      # 空白は 1 つに畳む。タグも $& も文字のまま
    if mode == "ok":
        assert out["copyMsg"] == "COPIED" and out["outHidden"] is True, out
        assert len(out["copied"]) == 1 and question in out["copied"][0] and "{q}" not in out["copied"][0], out
    else:
        assert out["copyMsg"] == "FAILED" and out["outHidden"] is False, out
        assert question in out["outValue"] and "{q}" not in out["outValue"], out
    assert out["pplxPrevented"] is False and out["gptPrevented"] is False and out["claudePrevented"] is False, out
    assert out["gptBase"] == "https://chatgpt.com/", "AI を選び直したら、ボタンの行き先がその AI の入口になる"
    n = gen.ASK_URL_QUESTION_MAX
    for key, head in (("pplxHref", "https://www.perplexity.ai/search?q="), ("gptHref", "https://chatgpt.com/?q=")):
        assert out[key].startswith(head), out[key][:80]
        sent = urllib.parse.unquote(out[key][len(head):])
        assert "検" * n + "…" in sent and "検" * (n + 1) not in sent, (key, len(sent))
        assert "https://furuse.work/CAPABILITIES.html" in sent and "furuse-kazufumi/fullseye" in sent, key
    assert out["claudeHref"].startswith("https://claude.ai/new?q="), out["claudeHref"][:80]
    assert out["nothingPickedHref"].startswith("https://www.perplexity.ai/search?q="), "選択が読めなければ先頭の AI"
    assert out["closedByEscape"] is True
    # 切れ目が絵文字の真ん中でも止まらない(片割れを残すと encodeURIComponent が例外を投げ、質問なしの AI が開いていた)
    assert out["emojiPrevented"] is False and out["emojiHref"].startswith("https://www.perplexity.ai/search?q="), out
    sent = urllib.parse.unquote(out["emojiHref"][len("https://www.perplexity.ai/search?q="):], errors="strict")
    assert "検" * (gen.ASK_URL_QUESTION_MAX - 1) + "…" in sent and "�" not in sent, sent[-80:]


def test_the_box_stays_usable_on_a_phone():
    """2026-11-29 の独立レビュー: 入力欄が 14 px(iOS は 16 px 未満の入力欄に焦点が当たるとページを拡大する)、
    欄に高さの上限が無い、固定アイコンがページ末尾のリンクに重なる。"""
    style = gen.ASK_STYLE
    assert "font-size:16px" in re.search(r"\.vask-p textarea\{([^}]*)\}", style).group(1)
    panel = re.search(r"\.vask-p\{([^}]*)\}", style).group(1)
    assert "max-height:calc(100vh - 86px)" in panel and "overflow-y:auto" in panel
    assert "body{padding-bottom:72px}" in style
    assert ".vask-p .vask-e{color:" in style, "失敗の文が成功と同じ色"


@pytest.mark.parametrize("lang", LANGS)
def test_the_note_says_where_the_text_goes(lang):
    """書いた文はこのサイトには送らないが、押すと選んだ AI のサービスへ渡る。両方を書く(独立レビュー B-12)。"""
    note = gen.ASK_TEXT[lang]["note"]
    assert html.escape(note) in _box(lang), lang
    assert len(note) <= 190, (lang, len(note))        # 欄を大きくしない
    if lang == "ja":
        assert "選んだ AI のサービスへ渡ります" in note and "このサイトには送られません" in note
    if lang == "en":
        assert "AI service you choose" in note and "it is not sent to this site" in note
