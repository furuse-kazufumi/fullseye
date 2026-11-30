"""``ops/`` の下のページ(op の索引・op のヘルプ・ガイド)の右下の「?」(作者 2026-11-30)。

作者: 「オペレータを探すの各INDEXのページにも「?」がほしいな」「operatorのhelpのページにもそれぞれ「?」があると尚よい」
「ガイドのページにも「?」があるほうが便利だよね」

- 約 4,000 ページあるので欄は埋め込まない。ページは共通のスクリプト ``assets/ask/<lang>.js`` と様式 ``assets/ask/ask.css``
  を読み込み、スクリプトが欄を本文の終わりに足す(tools/gen_view2026_pages.py の生成物)。
- op のヘルプとガイド: 欄は**そのページを選んだ状態**で開き、相談文にそのページの本文を貼る(どこにも読みに行かない)。
  × で課題からの相談に替わり、欄を閉じて開き直すとまたそのページから。
- 族の索引(``ops/<族>/INDEX.html``): 課題からの相談に「いま見ている一覧」の URL を 1 文で足す。
- 根の索引(``ops/INDEX*.html``): 課題からの相談のまま。

欄のスクリプトは Node で実際に動かす(模擬の DOM)。どのページに・どの言語の物が入るか(共通レイアウトの Liquid)は
手元で実行できないので、組んだサイトで tools/pages_site.py check の門 7 が見る(tests/test_pages_site_tool_2026_11_11.py)。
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
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OPS = DOCS / "ops"
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi", "fr")
SITE = "https://furuse.work/"
PPLX = "https://www.perplexity.ai/search?q="
_KANA = re.compile(r"[぀-ヿ]")


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V = _load("gen_view2026_pages_ops_ask", "tools/gen_view2026_pages.py")
PS = _load("pages_site_ops_ask", "tools/pages_site.py")


class _Box(HTMLParser):
    """欄の HTML から、欄の属性と、id を持つ要素の一覧を読む。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.attrs: dict | None = None
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "details" and a.get("id") == "vask":
            self.attrs = a
        if a.get("id"):
            self.ids.append(a["id"])


def _box(lang: str, page: bool = True) -> tuple[_Box, str, str]:
    """(欄を読んだもの, 欄のスクリプトの本文, 欄の HTML)。*page* = ``ops/`` の下のページ用の欄。"""
    lines = V._ask_block(lang, notes=V.ASK_TOP_NOTES, page=page)
    cut = lines.index("")
    box = "".join(lines[:cut])
    p = _Box()
    p.feed(box)
    p.close()
    script = lines[cut + 1]
    assert script.startswith("<script>\n") and script.endswith("</script>")
    return p, script[len("<script>\n"):-len("</script>")], box


def _page_attrs(a: dict) -> dict:
    return {k: v for k, v in a.items() if k.startswith("data-page-") or k in ("data-here", "data-tip")}


# ---- 文言 ----

def test_the_page_wording_exists_in_eight_languages_and_keeps_its_placeholders():
    assert tuple(V.ASK_PAGE_TEXT) == LANGS == tuple(V.ASK_TEXT)
    keys = {"lead", "ph", "q", "clear", "none", "cut", "here", "tip", "prompt"}
    seen: dict[str, set] = {}
    for lang in LANGS:
        g = V.ASK_PAGE_TEXT[lang]
        assert set(g) == keys, lang
        assert all(isinstance(v, str) and v and v.strip() == v for v in g.values()), lang
        p = V.ask_page_prompt(lang)
        for mark in ("{label}", "{q}", "{url}", "{note}"):
            assert p.count(mark) == 1, (lang, mark)
        assert "{site}" not in p and p.count(V.ASK_IDENT) == 1, lang
        assert p.count("\n---\n{note}\n---\n") == 1, "%s: 本文は区切りの間に、そのまま貼る" % lang
        assert p.index("{label}") < p.index("{q}") < p.index("{url}") < p.index("{note}"), lang
        assert g["here"].count("{url}") == 1 and "{" not in g["here"].replace("{url}", ""), lang
        assert V.ask_here(lang) == ("" if lang in ("ja", "zh", "tw") else " ") + g["here"], lang
        for k in ("lead", "ph", "q", "clear", "none", "cut", "tip"):
            assert "{" not in g[k] and "\n" not in g[k], (lang, k)
        assert "?" in g["tip"] and V.ask_tip(lang) == ("" if lang in ("ja", "zh", "tw") else " ") + g["tip"], lang
        assert "×" in g["lead"], "%s: 課題からの相談への替え方(×)を書いてある" % lang
        if lang != "ja":
            assert not _KANA.search("".join(g.values())), "%s: 日本語が残っている" % lang
        for k, v in g.items():
            seen.setdefault(k, set()).add(v)
    assert sorted(seen) == sorted(keys)
    for k, vals in seen.items():
        assert len(vals) == len(LANGS), "%s: 言語どうしで同じ文が在る(写し間違い)" % k
    # 作らせない・無いことは無いと言わせる(展示の相談と同じ決まり)
    ja = V.ASK_PAGE_TEXT["ja"]["prompt"]
    assert "だけを根拠に" in ja and "「このページには無い」" in ja and "推測で作らないでください" in ja
    assert "「文書に無い」" not in ja, "貼った本文より広い範囲(文書の全体)を否定させない"
    assert "上の URL を開けない場合は、貼った本文だけを根拠にし" in ja and "「続きを読めない」" in ja
    assert 4000 <= V.ASK_PAGE_MAX <= 20000


def test_only_the_box_for_the_ops_pages_carries_the_page_wording():
    assert V.ASK_OPS_LANGS == ("ja", "en", "zh", "tw", "ko", "de", "hi")
    for lang in V.ASK_OPS_LANGS:
        p, _script, _html = _box(lang)
        g = V.ASK_PAGE_TEXT[lang]
        assert _page_attrs(p.attrs) == {
            "data-page-prompt": V.ask_page_prompt(lang), "data-page-q": g["q"], "data-page-ph": g["ph"],
            "data-page-none": g["none"], "data-page-cut": g["cut"], "data-page-lead": g["lead"],
            "data-page-clear": g["clear"], "data-here": V.ask_here(lang), "data-tip": V.ask_tip(lang)}, lang
        assert p.ids.count("vask-poc-lead") == 1 and p.ids.count("vask-poc-x") == 1, lang
        plain, _script2, _html2 = _box(lang, page=False)
        assert _page_attrs(plain.attrs) == {}, lang
        assert plain.ids == p.ids, "%s: 欄の骨組みは同じ" % lang
        assert {k: v for k, v in p.attrs.items() if k not in _page_attrs(p.attrs)} == plain.attrs, lang
    # ViEW のページとトップページの欄には、ページの相談の文言を持たせない(スクリプトは同じ物で、文言が無ければ働かない)
    n = 0
    for lang in LANGS:
        for path in (V.page_path(lang), V.more_page_path(lang)):
            text = path.read_text(encoding="utf-8")
            assert text.count('<details class="vask" id="vask"') == 1, path
            assert ' data-page-prompt="' not in text and ' data-here="' not in text and ' data-tip="' not in text, path
            assert text.count('<span id="vask-poc-lead">') == 1 and 'getAttribute("data-page-prompt")' in text, path
            n += 1
    for lang in V.ASK_TOP_LANGS:
        text = V.ask_include(lang)
        assert ' data-page-prompt="' not in text and ' data-here="' not in text, lang
        n += 1
    assert n == 16 + 6


# ---- 読み込む物(生成物) ----

def _node() -> str:
    """Node の実行ファイル。手元に無ければ skip、GitHub Actions の上で無ければ失敗にする(どこでも skip にすると、
    欄のスクリプトを動かす試験が 1 本も走らないまま緑になる)。"""
    node = shutil.which("node")
    if node is None:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("node が無い: GitHub Actions では、欄のスクリプトを動かす試験を skip にしない(workflow に setup-node を足すこと)")
        pytest.skip("node が無い(手元だけ skip。GitHub Actions では失敗にする)")
    return node


_PROLOGUE = re.compile(
    r'\(function \(\) \{\n'
    r'  if \(!document\.body \|\| document\.getElementById\("vask"\)\) \{ return; \}\n'
    r'  var holder = document\.createElement\("div"\);\n'
    r'  holder\.innerHTML = (".*");\n'
    r'  if \(holder\.firstChild\) \{ document\.body\.appendChild\(holder\.firstChild\); \}\n'
    r'\}\)\(\);\n')


def test_the_assets_are_current_one_script_per_language_and_one_stylesheet():
    assets = V.ask_assets()
    want = {V.ASK_ASSET_DIR / "ask.css"} | {V.ASK_ASSET_DIR / (lang + ".js") for lang in V.ASK_OPS_LANGS}
    assert set(assets) == want and len(want) == 8
    assert V.ASK_ASSET_DIR == DOCS / "assets" / "ask"
    assert set(V.ASK_ASSET_DIR.iterdir()) == want, "読み込む物に過不足がある —— py -3.11 tools/gen_view2026_pages.py"
    assert set(assets) <= set(V.ask_includes()), "生成と --check の対象に入っている"
    assert assets
    for path, text in assets.items():
        # read_text で比べる(改行を CRLF で取り出す作業木でも同じ判定。生成器の --check と同じ読み方)
        assert path.read_text(encoding="utf-8") == text, "%s が古い —— py -3.11 tools/gen_view2026_pages.py" % path.name
        assert not text.startswith("---"), "%s: 先頭が --- だと Jekyll が front matter と読む" % path.name
        assert "\r" not in text, path.name
    css = assets[V.ASK_ASSET_DIR / "ask.css"]
    assert "<style>\n" + css + "</style>" == V.ASK_STYLE and "<" not in css
    for mark in ("\n.vask-p{", "\n.vq{", "@media print{.vask,.vq{display:none}}"):
        assert css.count(mark) == 1, mark
    assert css.startswith(".vask{position:fixed;")
    headings = {lang: "<p><b>%s</b></p>" % html.escape(V.ASK_TEXT[lang]["h"]) for lang in V.ASK_OPS_LANGS}
    assert len(set(headings.values())) == len(headings)
    for lang in V.ASK_OPS_LANGS:
        js = assets[V.ASK_ASSET_DIR / (lang + ".js")]
        p, script, box = _box(lang)
        assert js.startswith(V.ASK_ASSET_HEAD) and js.endswith(script), lang
        assert "<script" not in js and "</script" not in js, lang
        m = _PROLOGUE.fullmatch(js[len(V.ASK_ASSET_HEAD):len(js) - len(script)])
        assert m, "%s: 欄を足す前置きの形が変わった" % lang
        assert json.loads(m.group(1)) == box, lang
        assert box.startswith('<details class="vask" id="vask" ') and box.endswith("</details>"), lang
        assert box.count("<details") == box.count("</details>") == 1 and "<script" not in box and "<style" not in box, lang
        assert [k for k, h in headings.items() if h in box] == [lang], "%s: その言語の欄だけ" % lang
        # 欄のスクリプトはトップページの物と同じ(説明のテキストの置き場はサイトの根から)
        assert 'var NOTES = "/view2026/ask/"' in script and 'NOTE_LANG = "%s"' % V.ask_note_lang(lang) in script, lang
        assert " PAGE_MAX = %d," % V.ASK_PAGE_MAX in script and '"%s" + path.replace' % V.ASK_SITE in script, lang
        if lang in V.ASK_TOP_LANGS:
            assert "<script>\n" + script + "</script>" in V.ask_include(lang), lang
    with pytest.raises(ValueError):
        V.ask_asset_js("fr")


def test_each_script_is_valid_javascript():
    node = _node()
    n = 0
    for lang in V.ASK_OPS_LANGS:
        r = subprocess.run([node, "--check", str(V.ASK_ASSET_DIR / (lang + ".js"))], capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        assert r.returncode == 0, (lang, r.stderr[-600:])
        n += 1
    assert n == 7


# ---- どのページに入るか(共通レイアウト) ----

def test_the_layout_loads_the_script_and_the_stylesheet_only_under_ops():
    layout = (DOCS / "_layouts" / "default.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    head = (DOCS / "_includes" / "head-custom.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert len(PS.ASK_OPS_DIR) == 4 and PS.ASK_OPS_DIR == "ops/"
    opening = "    {% assign ask_ops = page.path | slice: 0, 4 %}\n    {% if ask_ops == 'ops/' %}\n"
    assert layout.count(opening) == 1 and layout.count("ask_ops ==") == 1
    block, rest = layout.split(opening, 1)[1].split("\n    {% endif %}\n", 1)   # 外側の if の終わり(字下げ 4)
    assert rest.startswith('    <script src="https://cdnjs.cloudflare.com/ajax/libs/anchor-js/'), "ops/ の分岐は本文の終わり、anchor-js の前"
    assert block.startswith("      {% assign ask_lang = 'ja' %}\n")
    order = re.findall(r"page\.path contains '\.([a-z]+)\.' %\}\{% assign ask_lang = '([a-z]+)' %\}", block)
    assert order == [(lang, lang) for lang in V.ASK_OPS_LANGS[1:]], "言語の分岐の並びは道具(門 7)と同じ"
    assert block.count("{% if ") == 1 and block.count("{% elsif ") == len(V.ASK_OPS_LANGS) - 2 and block.count("{% endif %}") == 1
    assert block.count("      {% assign ask_src = '/assets/ask/' | append: ask_lang | append: '.js?v=' "
                       "| append: site.github.build_revision %}\n") == 1
    assert block.endswith('\n    <script src="{{ ask_src | relative_url }}" defer></script>')
    assert layout.count("<script src=") == 2 and layout.count("/assets/ask/") == 1
    # トップページの分岐(欄の埋め込み)はそのまま、ops/ の分岐より前で閉じている
    top = layout.index("{% if ask_head == 'README.' %}")
    assert top < layout.index("{% include {{ ask_file }} %}") < layout.index(opening)
    link = ("{% assign ask_ops = page.path | slice: 0, 4 %}\n{% if ask_ops == 'ops/' %}<link rel=\"stylesheet\" "
            "href=\"{{ '/assets/ask/ask.css?v=' | append: site.github.build_revision | relative_url }}\">{% endif %}\n")
    assert head.count(link) == 1 and head.count("/assets/ask/") == 1 and head.count("ask_ops") == 2
    assert PS.ASK_ASSET_CSS == "assets/ask/ask.css" and PS.ASK_ASSET_JS == "assets/ask/{lang}.js"
    assert PS.ASK_OPS_LANGS == V.ASK_OPS_LANGS


def test_every_page_under_ops_gets_the_language_its_name_says():
    """docs の側から数える: ``ops/`` の下の md は全部、名前の ``.<lang>.`` の言語(無ければ ja)の欄になる。"""
    counts: dict[str, int] = {}
    n = 0
    for dirpath, _dirnames, filenames in os.walk(OPS):
        rel_dir = os.path.relpath(dirpath, DOCS).replace(os.sep, "/")
        for fn in filenames:
            if not fn.endswith(".md"):
                continue
            n += 1
            assert "." not in rel_dir, "%s: ディレクトリの名前に . が在ると、言語の分岐(経路に .<lang>. を含むか)が誤る" % rel_dir
            rel = rel_dir + "/" + fn
            assert rel.startswith(PS.ASK_OPS_DIR)
            stem = fn[:-len(".md")]
            lang = PS.ask_ops_lang(rel)
            if "." in stem:
                name, suffix = stem.rsplit(".", 1)
                assert "." not in name and suffix in V.ASK_OPS_LANGS[1:], "%s: 欄の無い言語の接尾辞" % rel
                assert lang == suffix, rel
            else:
                assert lang == "ja", rel
            assert PS.ask_ops_lang(rel[:-len(".md")] + ".html") == lang, rel
            counts[lang] = counts.get(lang, 0) + 1
    assert n >= 3900, n  # 読む範囲が黙って縮まない(2026-11-30 の実測 4,035 本)
    assert sorted(counts) == sorted(V.ASK_OPS_LANGS) and counts["ja"] >= 3800 and counts["en"] >= 10 and counts["zh"] >= 10
    assert (OPS / "INDEX.md").is_file()
    for lang in V.ASK_OPS_LANGS[1:]:
        assert (OPS / ("INDEX.%s.md" % lang)).is_file(), lang
    assert PS.ask_ops_lang("ops/2d/arithmetic/abs_image.html") == "ja"
    assert PS.ask_ops_lang("ops/2d/guides/colorimetry.zh.html") == "zh" and PS.ask_ops_lang("ops/INDEX.hi.html") == "hi"


# ---- 欄のスクリプトを Node で動かす ----

_NODE = r"""
const fs = require("fs");
const script = fs.readFileSync(process.argv[2], "utf8"), cfg = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
function el(id) {
  return {id: id, value: "", textContent: "", hidden: true, open: false, href: "", attrs: {}, listeners: {}, style: {}, focused: 0,
          getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
          setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(t, f) { this.listeners[t] = f; },
          focus() { this.focused += 1; }, select() {}};
}
const els = {}, docListeners = {};
["vask", "vask-q", "vask-msg", "vask-out", "vask-copy", "vask-go", "vask-lead", "vask-poc", "vask-poc-name", "vask-poc-x", "vask-poc-lead"]
  .forEach(function (i) { els[i] = el(i); });
els["vask"].attrs = cfg.attrs;
const summary = el("summary");
els["vask"].querySelector = function (sel) { return sel.indexOf(":checked") >= 0 ? {value: "pplx"} : (sel === "summary" ? summary : null); };
els["vask-q"].attrs.placeholder = "PH";
els["vask-lead"].hidden = false;
els["vask-lead"].textContent = "LEAD.";
els["vask-poc-lead"].textContent = "POC-LEAD";
els["vask-poc-x"].attrs.title = "POC-X"; els["vask-poc-x"].attrs["aria-label"] = "POC-X";
els["vask-go"].href = "https://www.perplexity.ai/";
const copied = [], fetched = [], asked = [], replaced = [];
// The page body: the direct children of .markdown-body. A child without "inner" has no innerText (the script falls back to textContent).
const page = cfg.children ? {
  children: cfg.children.map(function (c) {
    const o = {tagName: c.tag, className: c.cls || "", textContent: c.text || ""};
    if (c.inner !== undefined) { o.innerText = c.inner; }
    // "em": the paragraph is one emphasised note (<p><em>...</em></p>)
    o.children = c.em ? [{tagName: "EM", textContent: c.inner !== undefined ? c.inner : (c.text || "")}] : [];
    return o;
  }),
  querySelectorAll: function (sel) { asked.push(sel); return this.children.filter(function (c) { return c.tagName === sel.toUpperCase(); }); }} : null;
globalThis.document = {getElementById: function (i) { return els[i] || null; }, createElement: function () { return el("tmp"); },
                       addEventListener: function (t, f) { docListeners[t] = f; },
                       querySelector: function (sel) { asked.push(sel); return sel === ".markdown-body" ? page : null; },
                       body: {appendChild() {}, removeChild() {}}, execCommand: function () { return false; }};
Object.defineProperty(globalThis, "navigator", {configurable: true, writable: true,
  value: {clipboard: {writeText: function (s) { copied.push(s); return Promise.resolve(); }}}});
globalThis.fetch = function (url) { fetched.push(url); return Promise.resolve({ok: true, text() { return Promise.resolve("INDEX-COPY\n"); }}); };
globalThis.location = {search: cfg.search || "", pathname: cfg.path, hash: ""};
globalThis.history = {state: null, replaceState: function (state, title, url) { replaced.push(url); }};
new Function(script)();
const tick = function () { return new Promise(function (r) { setTimeout(r, 5); }); };
function state() {
  return {open: els["vask"].open, pocHidden: els["vask-poc"].hidden, leadHidden: els["vask-lead"].hidden,
          name: els["vask-poc-name"].textContent, ph: els["vask-q"].attrs.placeholder, pocLead: els["vask-poc-lead"].textContent,
          x: [els["vask-poc-x"].attrs.title, els["vask-poc-x"].attrs["aria-label"]], msg: els["vask-msg"].textContent};
}
async function click(id) {
  let prevented = false;
  els[id].listeners.click.call(els[id], {preventDefault() { prevented = true; }});
  await tick();
  return prevented;
}
(async function () {
  const out = [];
  await tick();
  for (const step of cfg.steps) {
    const op = step[0];
    if (op === "state") { out.push(state()); }
    else if (op === "press") { summary.listeners.click.call(summary, {}); out.push(null); }   // the click alone, before the box opens
    else if (op === "open" || op === "close") {      // the visitor presses the "?" of the box (the browser then fires "toggle")
      summary.listeners.click.call(summary, {});
      els["vask"].open = op === "open"; els["vask"].listeners.toggle.call(els["vask"]); await tick(); out.push(null);
    }
    else if (op === "esc") { docListeners.keydown({key: "Escape"}); els["vask"].listeners.toggle.call(els["vask"]); await tick(); out.push(null); }
    else if (op === "type") { els["vask-q"].value = step[1]; out.push(null); }
    else if (op === "go") {
      const p = await click("vask-go");
      out.push({prevented: p, href: els["vask-go"].href, copied: copied.length ? copied[copied.length - 1] : null, msg: els["vask-msg"].textContent});
    }
    else if (op === "copy") { await click("vask-copy"); out.push({copied: copied.length ? copied[copied.length - 1] : null, msg: els["vask-msg"].textContent}); }
    else if (op === "x") { await click("vask-poc-x"); out.push(null); }
    else if (op === "link") {                        // a "?" written as a plain link
      let prevented = false;
      const attrs = {href: step[1]};
      const a = {getAttribute: function (k) { return attrs[k] === undefined ? null : attrs[k]; }, focus() {},
                 closest: function (sel) { return sel === "a[href]" ? a : null; }};
      docListeners.click({target: a, preventDefault() { prevented = true; }});
      await tick();
      out.push({prevented: prevented});
    }
    else if (op === "lead") { out.push(els["vask-lead"].textContent); }
    else if (op === "io") { out.push({fetched: fetched.slice(), asked: asked.slice(), replaced: replaced.slice(), copies: copied.length}); }
    else { throw new Error("unknown step " + op); }
  }
  process.stdout.write(JSON.stringify(out));
})();
"""

#: op のヘルプのページの本文(``.markdown-body`` の直下の要素)の模擬。
OP_PATH = "/ops/2d/arithmetic/abs_image.html"
OP_CHILDREN = [
    {"tag": "H1", "inner": "Fullseye"},                                    # 共通レイアウトが先頭に置くサイトの題
    {"tag": "H1", "inner": " abs_image —\n 2D `arithmetic` op \n"},
    {"tag": "UL", "inner": "データ種: image → image  \r\n呼び出し: fullseye.apply(img, \"abs_image\", a=0.5, b=0.5)\n\n\n\nGPU: 鎖の中だけ"},
    {"tag": "P", "inner": "   "},                                          # 絵だけの段落(文字が無い)
    {"tag": "H2", "inner": "使い方"},
    {"tag": "P", "text": "画素値の絶対値を取る。{note} {label} {url} $& <b>x</b>"},  # innerText の無い環境(textContent で読む)
    {"tag": "DIV", "cls": "language-program highlighter-rouge", "inner": "abs_image 0.50 0.50"},
    {"tag": "DIV", "cls": "footer border-top border-gray-light mt-5", "inner": "This site is open source. Improve this page."},
    {"tag": "SCRIPT", "inner": "var x = 1;"},
    {"tag": "STYLE", "inner": ".a{}"},
]
OP_LABEL = "abs_image — 2D `arithmetic` op"
OP_NOTE = "\n\n".join([
    "abs_image —\n 2D `arithmetic` op",
    "データ種: image → image\n呼び出し: fullseye.apply(img, \"abs_image\", a=0.5, b=0.5)\n\nGPU: 鎖の中だけ",
    "使い方",
    "画素値の絶対値を取る。{note} {label} {url} $& <b>x</b>",
    "abs_image 0.50 0.50",
])


def _drive(tmp_path, lang: str, path: str, steps: list, children=None, search: str = "", page: bool = True) -> list:
    node = _node()
    box, script, _html = _box(lang, page=page)
    cfg = {"attrs": box.attrs, "path": path, "steps": steps, "search": search}
    if children is not None:
        cfg["children"] = children
    (tmp_path / "ask.js").write_text(script, encoding="utf-8")
    (tmp_path / "cfg.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "run.js").write_text(_NODE, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "run.js"), str(tmp_path / "ask.js"), str(tmp_path / "cfg.json")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    out = json.loads(r.stdout)
    assert len(out) == len(steps)
    return out


def _fill(tpl: str, **v) -> str:
    return re.sub(r"\{(label|q|url|note)\}", lambda m: v[m.group(1)], tpl)


def _sent(href: str) -> str:
    assert href.startswith(PPLX), href[:90]
    return urllib.parse.unquote(href[len(PPLX):])


_CLOSED = {"open": False, "pocHidden": True, "leadHidden": False, "name": "", "ph": "PH", "pocLead": "POC-LEAD",
           "x": ["POC-X", "POC-X"], "msg": ""}
_GENERAL = dict(_CLOSED, open=True)


def _chosen(lang: str, label: str = OP_LABEL) -> dict:
    g = V.ASK_PAGE_TEXT[lang]
    return {"open": True, "pocHidden": False, "leadHidden": True, "name": label, "ph": g["ph"], "pocLead": g["lead"],
            "x": [g["clear"], g["clear"]], "msg": ""}


@pytest.mark.parametrize("lang", ["ja", "en", "zh"])
def test_a_help_page_opens_with_that_page_chosen_and_pastes_its_text(tmp_path, lang):
    g, t = V.ASK_PAGE_TEXT[lang], V.ASK_TEXT[lang]
    typed = "  引数 a の意味は?\n {q} {note}  "
    steps = [["state"], ["open"], ["state"], ["io"], ["go"], ["type", typed], ["go"], ["copy"], ["x"], ["state"],
             ["type", "金属の傷"], ["go"], ["io"], ["close"], ["open"], ["state"], ["esc"], ["state"]]
    out = _drive(tmp_path, lang, OP_PATH, steps, children=OP_CHILDREN)
    url = SITE + OP_PATH.lstrip("/")
    assert out[0] == _CLOSED
    assert out[2] == _chosen(lang), "欄は、そのページを選んだ状態で開く"
    # ページの本文は、いま見ているページから読む。どこにも読みに行かない
    assert out[3]["fetched"] == [] and out[3]["asked"] == [".markdown-body", "h1"]
    full = _fill(V.ask_page_prompt(lang), label=OP_LABEL, q=g["q"], url=url, note=OP_NOTE)
    assert out[4]["prevented"] is False and out[4]["msg"] == t["copied"], "質問が空なら、概要を聞く"
    assert out[4]["copied"] == full and _sent(out[4]["href"]) == full
    assert OP_NOTE in full and "Fullseye\n" not in full.split("\n---\n")[1], "サイトの題・フッター・スクリプトは貼らない"
    assert "open source" not in full and "var x" not in full and ".a{}" not in full
    asked = _fill(V.ask_page_prompt(lang), label=OP_LABEL, q="引数 a の意味は? {q} {note}", url=url, note=OP_NOTE)
    assert out[6]["copied"] == asked and _sent(out[6]["href"]) == asked, "書いた質問も本文も、ひな形の印として読み直さない"
    assert out[7]["copied"] == asked and out[7]["msg"] == t["copied"]
    # × で、課題からの相談に替わる
    assert out[9] == _GENERAL
    general = V.ask_prompt(lang).replace("{q}", "金属の傷")
    assert _sent(out[11]["href"]) == general, "op のヘルプのページでは、族の索引の一言は足さない"
    assert out[11]["copied"] == general + "\n\n" + V.ASK_ROBUST_TEXT[lang]["index"] + "\nINDEX-COPY"
    assert out[12]["fetched"] == ["/view2026/ask/capabilities.%s.txt" % V.ask_note_lang(lang)]
    # 欄を閉じて開き直すと、またそのページから。Esc で閉じる
    assert out[15] == _chosen(lang)
    assert out[17]["open"] is False


def test_a_long_guide_is_pasted_from_its_head_and_says_where_it_was_cut(tmp_path):
    lang = "en"
    g = V.ASK_PAGE_TEXT[lang]
    lines = ["Line %04d: the tristimulus values depend on the illuminant. Next sentence here" % i for i in range(400)]
    body = "\n".join(lines)
    assert len(body) > 2 * V.ASK_PAGE_MAX
    children = [{"tag": "H1", "inner": "Fullseye"}, {"tag": "H1", "inner": "Colorimetry"}, {"tag": "P", "inner": body}]
    path = "/ops/2d/guides/colorimetry.en.html"
    out = _drive(tmp_path, lang, path, [["open"], ["state"], ["go"]], children=children)
    assert out[1] == _chosen(lang, "Colorimetry")
    head, note, tail = out[2]["copied"].split("\n---\n")
    full_note = "Colorimetry\n\n" + body
    assert note.endswith("\n" + g["cut"]) and g["cut"] not in tail
    kept = note[:-len("\n" + g["cut"])]
    assert full_note.startswith(kept) and V.ASK_PAGE_MAX // 2 < len(kept) <= V.ASK_PAGE_MAX
    assert (kept.endswith(".") and full_note[len(kept)] == " ") or full_note[len(kept)] == "\n", "行か文の終わりで切る"
    assert head == _fill(V.ask_page_prompt(lang), label="Colorimetry", q=g["q"], url=SITE + path.lstrip("/"), note="\x00").split("\n---\n")[0]
    # リンクに載せる分は、さらに入るだけ(頭から)。切ったことを書く
    sent = _sent(out[2]["href"])
    assert len(out[2]["href"]) < 6000 and sent.split("\n---\n")[1].endswith("\n" + g["cut"])
    assert full_note.startswith(sent.split("\n---\n")[1][:-len("\n" + g["cut"])].rstrip())


def test_the_index_of_a_family_adds_that_index_to_the_general_question(tmp_path):
    lang = "ja"
    steps = [["open"], ["state"], ["io"], ["go"], ["type", "エッジを見つけたい"], ["go"], ["copy"]]
    out = _drive(tmp_path, lang, "/ops/2d/INDEX.html", steps, children=OP_CHILDREN)
    assert out[1] == _GENERAL, "索引のページは、課題からの相談"
    assert ".markdown-body" not in out[2]["asked"], "索引のページの本文は読まない"
    assert out[2]["fetched"] == ["/view2026/ask/capabilities.ja.txt"]
    assert out[3]["prevented"] is True and out[3]["msg"] == V.ASK_TEXT[lang]["empty"]
    want = (V.ask_prompt(lang).replace("{q}", "エッジを見つけたい")
            + "いま見ている一覧 https://furuse.work/ops/2d/INDEX.html も読んでください。")
    assert _sent(out[5]["href"]) == want
    assert out[6]["copied"] == want + "\n\n" + V.ASK_ROBUST_TEXT[lang]["index"] + "\nINDEX-COPY"


@pytest.mark.parametrize("path, mode", [
    ("/ops/INDEX.html", "general"),                       # 根の索引(相談文の op の索引が、もともとこのページ)
    ("/ops/INDEX.hi.html", "general"),
    ("/ops/drive/INDEX.html", "here"),                    # 族の索引
    ("/ops/2d/INDEX", "here"),                            # .html の付かないアドレス
    ("/ops/SAMPLES.html", "page"),
    ("/ops/2d/guides/handpose.zh.html", "page"),          # ガイド
    ("/ops/3d/photometric/surface_normals", "page"),      # op のヘルプ、.html の付かないアドレス
    ("/view2026/more.html", "general"),                   # ops/ の下でないページでは、文言が在っても働かない
    ("/README.en.html", "general"),
    ("/", "general"),
])
def test_what_the_box_asks_about_follows_the_address(tmp_path, path, mode):
    lang = "en"
    out = _drive(tmp_path, lang, path, [["open"], ["state"], ["type", "find edges"], ["go"]], children=OP_CHILDREN)
    sent = _sent(out[3]["href"])
    general = V.ask_prompt(lang).replace("{q}", "find edges")
    if mode == "page":
        assert out[1] == _chosen(lang)
        assert sent == _fill(V.ask_page_prompt(lang), label=OP_LABEL, q="find edges", url=SITE + path.lstrip("/"), note=OP_NOTE)
    else:
        assert out[1] == _GENERAL
        here = " Also read the list I am looking at: " + SITE + path.lstrip("/")
        assert sent == general + (here if mode == "here" else "")


@pytest.mark.parametrize("children", [None, [], [{"tag": "P", "inner": "text without a heading"}],
                                      [{"tag": "H1", "inner": "Fullseye"}, {"tag": "H1", "inner": "  "}]],
                         ids=["no_body", "empty_body", "no_heading", "blank_heading"])
def test_a_page_without_a_heading_or_text_falls_back_to_the_general_question(tmp_path, children):
    out = _drive(tmp_path, "ja", OP_PATH, [["open"], ["state"], ["io"]], children=children)
    assert out[1] == _GENERAL
    assert out[2]["fetched"] == ["/view2026/ask/capabilities.ja.txt"]


def test_a_box_without_the_page_wording_never_asks_about_the_page(tmp_path):
    """ViEW のページやトップページの欄(文言を持たない)が ops/ の下に出ても、課題からの相談のまま。"""
    out = _drive(tmp_path, "ja", OP_PATH, [["open"], ["state"], ["io"], ["type", "傷"], ["go"]], children=OP_CHILDREN, page=False)
    assert out[1] == _GENERAL and ".markdown-body" not in out[2]["asked"]
    assert _sent(out[4]["href"]) == V.ask_prompt("ja").replace("{q}", "傷")
    out = _drive(tmp_path, "ja", "/ops/2d/INDEX.html", [["open"], ["type", "傷"], ["go"]], children=OP_CHILDREN, page=False)
    assert _sent(out[2]["href"]) == V.ask_prompt("ja").replace("{q}", "傷")


def test_a_question_mark_link_and_an_ask_address_open_the_box_on_that_page(tmp_path):
    # ...?ask つきで開いた op のヘルプのページ: 欄がそのページを選んだ状態で開き、アドレスから ask が消える
    out = _drive(tmp_path, "ja", OP_PATH, [["state"], ["io"]], children=OP_CHILDREN, search="?ask")
    assert out[0] == _chosen("ja")
    assert out[1]["replaced"] == [OP_PATH] and out[1]["fetched"] == []
    # 本文に書かれた「?」のリンク(...?ask)を押しても、同じ
    out = _drive(tmp_path, "ja", OP_PATH, [["link", SITE + "?ask"], ["state"], ["x"], ["link", SITE + "?ask"], ["state"]],
                 children=OP_CHILDREN)
    assert out[0] == {"prevented": True} and out[1] == _chosen("ja")
    assert out[4] == _GENERAL, "× で外した後は、欄を閉じるまで課題からの相談のまま"
    # 族の索引では、課題からの相談が開く
    out = _drive(tmp_path, "ja", "/ops/2d/INDEX.html", [["state"]], children=OP_CHILDREN, search="?ask")
    assert out[0] == _GENERAL


@pytest.mark.parametrize("lang, path, tip", [
    ("ja", "/ops/2d/INDEX.html", True),                   # 族の索引
    ("ja", "/ops/INDEX.html", True),                      # 根の索引
    ("hi", "/ops/INDEX.hi.html", True),
    ("en", "/ops/2d/guides/colorimetry.en.html", False),  # ガイドと op のヘルプは、そのページの相談(案内は要らない)
    ("ja", "/ops/2d/arithmetic/abs_image.html", False),
    ("ja", "/view2026/more.html", False),
])
def test_an_index_says_where_one_operator_is_asked_about(tmp_path, lang, path, tip):
    """索引のページには op が最大 964 本並ぶ。op ごとの「?」は置かず、欄の説明に 1 文で案内する。"""
    out = _drive(tmp_path, lang, path, [["lead"], ["open"], ["lead"], ["close"], ["open"], ["lead"]], children=OP_CHILDREN)
    want = "LEAD." + (V.ask_tip(lang) if tip else "")
    assert out[0] == out[2] == out[5] == want, "案内は 1 回だけ足す(開くたびに増えない)"
    # 文言を持たない欄(ViEW のページ・トップページ)では、ops/ の下に出ても足さない
    plain = _drive(tmp_path, lang, path, [["lead"]], children=OP_CHILDREN, page=False)
    assert plain[0] == "LEAD."


# ---- 公開前の独立レビュー(2026-11-30)で、緑のまま通った壊し方を塞ぐ ----

def test_the_page_is_chosen_at_the_press_before_the_box_opens(tmp_path):
    """欄の「?」を押した時点で、そのページを選ぶ(開いてから替えると、最初の 1 コマだけ課題からの相談の説明が出る)。"""
    out = _drive(tmp_path, "ja", OP_PATH, [["press"], ["state"], ["open"], ["state"]], children=OP_CHILDREN)
    assert out[1] == dict(_chosen("ja"), open=False) and out[3] == _chosen("ja")
    # 索引のページでは、押しても課題からの相談のまま
    out = _drive(tmp_path, "ja", "/ops/2d/INDEX.html", [["press"], ["state"]], children=OP_CHILDREN)
    assert out[1] == _CLOSED


def test_closing_after_the_x_keeps_the_box_general_until_it_opens_again(tmp_path):
    out = _drive(tmp_path, "ja", OP_PATH, [["open"], ["x"], ["close"], ["state"], ["open"], ["state"]], children=OP_CHILDREN)
    assert out[3] == _CLOSED, "閉じた時点では選び直さない"
    assert out[5] == _chosen("ja")


def test_a_page_with_only_its_own_heading_keeps_that_heading(tmp_path):
    """サイトの題の無いページ(レイアウトは、ページの題がサイトの題と同じとき題を置かない): 自分の H1 を捨てない。"""
    children = [{"tag": "H1", "inner": "Only title"}, {"tag": "P", "inner": "body text"}]
    out = _drive(tmp_path, "en", OP_PATH, [["open"], ["state"], ["go"]], children=children)
    assert out[1] == _chosen("en", "Only title")
    assert out[2]["copied"].split("\n---\n")[1] == "Only title\n\nbody text"


def test_the_cut_never_leaves_half_a_character(tmp_path):
    head = "T\n\n"
    body = "a" * (V.ASK_PAGE_MAX - len(head) - 1) + "\U0001F600" + "b" * 200   # 切れ目が絵文字(2 単位)の真ん中に来る
    children = [{"tag": "H1", "inner": "Fullseye"}, {"tag": "H1", "inner": "T"}, {"tag": "P", "inner": body}]
    out = _drive(tmp_path, "en", "/ops/2d/guides/x.en.html", [["open"], ["go"]], children=children)
    copied = out[1]["copied"]
    copied.encode("utf-8")                                   # 半分だけ残った文字は符号化できない
    assert copied.split("\n---\n")[1].endswith("a\n" + V.ASK_PAGE_TEXT["en"]["cut"])


def test_an_exhibit_opened_under_ops_keeps_the_exhibit_wording(tmp_path):
    """ops/ の下で展示を開いた(...?ask=<id>)とき: 説明文・×・例文は展示の物。× → 閉じる → 開く で、ページに戻る。"""
    out = _drive(tmp_path, "ja", OP_PATH, [["state"], ["io"], ["x"], ["state"], ["close"], ["open"], ["state"]],
                 children=OP_CHILDREN, search="?ask=some_exhibit")
    assert out[0]["pocHidden"] is False and out[0]["pocLead"] == "POC-LEAD" and out[0]["x"] == ["POC-X", "POC-X"]
    assert out[0]["ph"] == V.ASK_POC_TEXT["ja"]["ph"] and out[0]["name"] == "INDEX-COPY"
    assert out[1]["fetched"] == ["/view2026/ask/some_exhibit.ja.txt"]
    assert out[3] == _GENERAL
    assert out[6] == _chosen("ja")


@pytest.mark.parametrize("path, mode, url", [
    ("/ops/2d/INDEXES.html", "page", "https://furuse.work/ops/2d/INDEXES.html"),     # INDEX で始まるだけの名前は、索引でない
    ("//ops/2d/INDEX.html", "here", "https://furuse.work/ops/2d/INDEX.html"),        # AI に渡す URL に // を残さない
])
def test_odd_addresses(tmp_path, path, mode, url):
    out = _drive(tmp_path, "en", path, [["open"], ["state"], ["type", "find edges"], ["go"]], children=OP_CHILDREN)
    sent = _sent(out[3]["href"])
    if mode == "page":
        assert out[1] == _chosen("en") and "(" + url + ")" in sent
    else:
        assert out[1] == _GENERAL and sent.endswith(" Also read the list I am looking at: " + url)


#: 言語ごとの決まりの句: (これだけを根拠に, 作らない, その言語で答える, 読めないときの歯止め)
RULES = {
    "ja": ("だけを根拠に答えてください", "推測で作らないでください", "日本語で答えてください", "「続きを読めない」と答えてください"),
    "en": ("Answer only from this text", "do not invent numbers or operator names", "answer in English",
           "say that you cannot read the rest instead of guessing"),
    "zh": ("请只依据这段正文", "不要臆造数字或算子名称", "以简体中文回答", "直接回答“无法读取后续内容”"),
    "tw": ("請只依據這段正文", "不要自行編造數字或運算子名稱", "以繁體中文回答", "直接回答「無法讀取後續內容」"),
    "ko": ("내용만을 근거로 답해 주세요", "지어내지 마세요", "한국어로 답해 주세요", "'나머지는 읽을 수 없음'이라고 답해 주세요"),
    "de": ("Antworte nur auf Grundlage dieses Textes", "erfinde keine Zahlen oder Operatornamen", "auf Deutsch",
           "sag, dass du den Rest nicht lesen kannst"),
    "hi": ("केवल इस पाठ", "गढ़ें नहीं", "हिंदी में उत्तर दें", "'आगे का भाग पढ़ा नहीं जा सका'"),
    "fr": ("Répondez uniquement à partir de ce texte", "n’inventez ni chiffres ni noms d’opérateurs", "répondez en français",
           "dites que vous ne pouvez pas la lire"),
}
#: 貼った本文より広い範囲(文書の全体)を否定させる言い方(2026-11-30 のレビュー B2。リンクに載るのは本文の頭だけ)。
TOO_WIDE = ("「文書に無い」", "“文档中没有”", "「文件中沒有」", "'문서에 없음'", "nicht dokumentiert", "'दस्तावेज़ों में नहीं है'")


@pytest.mark.parametrize("lang", LANGS)
def test_every_language_keeps_the_rules_and_its_own_answer_language(lang):
    assert sorted(RULES) == sorted(LANGS)
    p = V.ask_page_prompt(lang)
    assert len(RULES[lang]) == 4
    for part in RULES[lang]:
        assert p.count(part) == 1, (lang, part)
    answers = {k: v[2] for k, v in RULES.items()}
    assert [k for k, a in answers.items() if a in p] == [lang], "%s: ほかの言語で答えさせている" % lang
    assert not [w for w in TOO_WIDE if w in p], lang
    g = V.ASK_PAGE_TEXT[lang]
    for key in ("lead", "tip", "here", "q", "clear", "ph"):
        assert len(g[key]) >= 12, (lang, key, "文になっていない")


def test_the_link_leaves_out_the_figure_notes_and_the_copied_question_keeps_them(tmp_path):
    """リンクに載るのは本文の頭だけ(日本語の op のヘルプで中央値 837 字)。図の注記(強調 1 つだけの段落。AI には図が
    見えない)が先に予算を使って「使い方」の節が載らないページが在ったので、リンクには注記を外した短い版を載せる。"""
    fig = "図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。"
    knob = "つまみ a は出力を変えない(実測: 0.1 / 0.5 / 0.9 で同一)。"
    children = [
        {"tag": "H1", "inner": "Fullseye"},
        {"tag": "H1", "inner": "abs_image — 2D op"},
        {"tag": "UL", "inner": "データ種: image → image"},
        {"tag": "P", "inner": fig, "em": True},
        {"tag": "P", "inner": knob, "em": True},
        {"tag": "P", "inner": "別の画像でも(合成シーン / 写真 / 硬貨)。"},          # 強調で始まるだけの段落は残す
        {"tag": "H2", "inner": "使い方"},
        {"tag": "P", "inner": "画素値の絶対値を取る。"},
        {"tag": "UL", "inner": "一覧の中の強調", "em": True},                          # 段落でない物は、強調 1 つでも残す
    ]
    full = "\n\n".join(c["inner"] for c in children[1:])
    brief = "\n\n".join(c["inner"] for c in children[1:] if c["inner"] not in (fig, knob))
    out = _drive(tmp_path, "ja", OP_PATH, [["open"], ["go"]], children=children)
    g = V.ASK_PAGE_TEXT["ja"]
    url = SITE + OP_PATH.lstrip("/")
    assert out[1]["copied"] == _fill(V.ask_page_prompt("ja"), label="abs_image — 2D op", q=g["q"], url=url, note=full)
    assert _sent(out[1]["href"]) == _fill(V.ask_page_prompt("ja"), label="abs_image — 2D op", q=g["q"], url=url, note=brief)
    assert fig in full and fig not in brief and "使い方\n\n画素値の絶対値を取る。" in brief
