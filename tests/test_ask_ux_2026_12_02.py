"""公開サイトの「?」(AI に聞く)の使い勝手の直し(2026-12-02)。

公開前の独立レビュー(review_view4 #7・#10・#11、review_view5 C-8、review_view6 #13・#14)で見つかった 5 件:

1. 「?」だけが次の行の先頭に落ちて孤立する(幅 360 の日本語の表紙で 35 個中 6 個、トップページの PoC のリストで
   315 個中 32 個)。素の半角空白も ``&nbsp;`` だけでも、Chrome は「?」の前で行を折る。改行しない空白と「?」を
   ``white-space:nowrap`` の span(``.vqw``)に入れると 0 になる(実ブラウザで確かめた数字は報告に書いた)。
2. スクリプトが動かないと、ボタンの「?」(``button.vq``)は押しても何もしない。既定で隠し、欄のスクリプトが
   ``<html>`` に ``vjs`` を付けたときだけ出す。リンクの「?」(``a.vqa``、``?ask=`` へ飛ぶ)はスクリプト無しでも働くので隠さない。
3. 展示 A に書いた質問が、展示 B の相談にそのまま残る。別の展示(またはページ)から移ったら質問を空にする。
   何も選ばずに書いた課題と、同じ展示を開き直したときの質問は残す。
4. 説明のテキストが CRLF で届いても、素性の行(``---`` の後ろ)を相談文に入れない。
5. トップページの PoC のリストで、説明の無い PoC には絵も付かず、行頭がそろわなかった。絵は在れば付ける。
"""
from __future__ import annotations

import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
VIEW = DOCS / "view2026"
LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi", "fr")
TOP_LANGS = ("", "en", "zh", "tw", "ko", "de")


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


V = _load("gen_view2026_pages_ask_ux", "tools/gen_view2026_pages.py")
G = _load("gen_docs_index_ops_ask_ux", "tools/gen_docs_index_ops.py")

_BUTTON = re.compile(r'<button type="button" class="vq" data-ask="[a-z0-9_]+" title="[^"]*" aria-label="[^"]*">\?</button>')
_LINK = re.compile(r'<a class="vqa" href="[^"]+" title="[^"]*" aria-label="[^"]*"><img src="assets/img/ask\.svg" alt="\?" '
                   r'width="20" height="20"></a>')
GLUE_HEAD, GLUE_TAIL = '<span class="vqw">&nbsp;', "</span>"


def _page(lang: str, name: str) -> str:
    return (VIEW / ("" if lang == "ja" else lang) / name).read_text(encoding="utf-8")


def _readme(lang: str) -> str:
    return (DOCS / ("README.md" if lang == "" else "README.%s.md" % lang)).read_text(encoding="utf-8")


def _css_rules(css: str) -> dict:
    """``<style>`` の中の規則を {セレクタ: 宣言} に。@media の中は ``@media (…) セレクタ`` の鍵にする。"""
    body = css.replace("<style>", "").replace("</style>", "")
    out = {}
    for m in re.finditer(r"(@media[^{]+)\{((?:[^{}]+\{[^}]*\})+)\}|([^{}@]+)\{([^}]*)\}", body):
        if m.group(1):
            for sel, decl in re.findall(r"([^{}]+)\{([^}]*)\}", m.group(2)):
                out[m.group(1).strip() + " " + sel.strip()] = decl
        else:
            out[m.group(3).strip()] = m.group(4)
    return out


# ---- 1. 「?」を直前の文字と同じ行に留める ----

def test_the_glue_is_one_definition_in_both_generators_and_its_style_is_nowrap():
    assert V.ASK_GLUE == G.ASK_GLUE == GLUE_HEAD + "%s" + GLUE_TAIL
    rules = _css_rules(V.ASK_STYLE)
    assert rules[".vqw"] == "white-space:nowrap", rules.get(".vqw")
    # トップページに差し込む様式(head.html)と ops の下のページの様式(ask.css)は、欄の様式をそのまま持つ
    head = (DOCS / "_includes" / "ask" / "head.html").read_text(encoding="utf-8")
    assert head.count(V.ASK_STYLE) == 1
    assert (DOCS / "assets" / "ask" / "ask.css").read_text(encoding="utf-8").count(".vqw{white-space:nowrap}") == 1


@pytest.mark.parametrize("lang", ["ja", "en", "hi"])
def test_the_inline_button_is_glued_and_the_corner_button_is_bare(lang):
    e = {"id": "poc_x", "label": {lang: "T"}}
    bare = V._ask_button_bare(e, lang)
    assert _BUTTON.fullmatch(bare), bare
    assert V._ask_button(e, lang) == GLUE_HEAD + bare + GLUE_TAIL
    assert not V._ask_button(e, lang).startswith(" "), "頭の素の空白で、「?」の前に折り返しの機会ができる"


@pytest.mark.parametrize("lang", LANGS)
def test_every_inline_question_mark_on_the_view_pages_is_glued(lang):
    """説明文の横・触って見るの 1 行の末尾の「?」は全部、包みの中。絵の角の「?」(タイル・動画)は包まない(絵に重ねる位置が変わる)。"""
    for name in ("index.md", "more.md"):
        page = _page(lang, name)
        glued = corner = 0
        buttons = list(_BUTTON.finditer(page))
        assert buttons, "%s %s: 「?」のボタンが 1 つも無い(生成物か正規表現が壊れた)" % (lang, name)
        for m in buttons:
            line = page[page.rfind("\n", 0, m.start()) + 1:m.start()]
            if line.startswith('<div class="vcell">'):
                assert not line.endswith(GLUE_HEAD) and page[m.end():m.end() + 6] == "</div>", (lang, name, line[-80:])
                corner += 1
                continue
            assert page[:m.start()].endswith(GLUE_HEAD) and page[m.end():].startswith(GLUE_TAIL), (lang, name, line[-120:])
            glued += 1
        assert glued >= 30 and corner >= (5 if name == "index.md" else 250), (lang, name, glued, corner)
        assert " <button" not in page, "%s %s: 素の空白の後ろのボタンが残っている" % (lang, name)


@pytest.mark.parametrize("lang", TOP_LANGS)
def test_every_question_mark_link_in_the_poc_list_is_glued(lang):
    text = _readme(lang)
    links = list(_LINK.finditer(text))
    assert len(links) >= 300, len(links)
    for m in links:
        assert text[:m.start()].endswith(GLUE_HEAD) and text[m.end():].startswith(GLUE_TAIL + "</li>"), text[m.start() - 80:m.end()]
    assert ' <a class="vqa"' not in text


# ---- 2. スクリプトが動かないと、ボタンの「?」を出さない ----

def test_the_button_is_hidden_until_the_script_marks_the_page():
    rules = _css_rules(V.ASK_STYLE)
    assert "display:none" in rules[".vq"].split(";") and "display:inline-block" not in rules[".vq"], rules[".vq"]
    assert rules["@media screen .vjs .vq"] == "display:inline-block"
    # 印刷では隠したまま(画面の規則は @media screen の中なので、印刷の規則と競らない)
    assert rules["@media print .vask,.vq"] == "display:none"
    assert ".vjs .vq" not in V.ASK_STYLE.replace("@media screen{.vjs .vq{display:inline-block}}", ""), "画面の外でも出している"
    # リンクの「?」はスクリプトが無くても働く(?ask= へ飛ぶ)。隠さない
    assert "display:none" not in V.ASK_TOP_STYLE and ".vqa" not in V.ASK_STYLE


# ---- Node で欄のスクリプトを動かす(2・3・4) ----

def _node() -> str:
    """Node の実行ファイル。手元に無ければ skip、GitHub Actions の上で無ければ失敗にする(ほかの欄の試験と同じ)。"""
    node = shutil.which("node")
    if node is None:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            pytest.fail("node が無い: GitHub Actions では、欄のスクリプトを動かす試験を skip にしない(workflow に setup-node を足すこと)")
        pytest.skip("node が無い(手元だけ skip。GitHub Actions では失敗にする)")
    return node


_NODE = r"""
const fs = require("fs");
const script = fs.readFileSync(process.argv[2], "utf8"), cfg = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
function el(id) {
  return {id: id, value: "", textContent: "", hidden: true, open: false, href: "", attrs: {}, listeners: {}, style: {},
          getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
          setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(t, f) { this.listeners[t] = f; },
          focus() {}, select() {}};
}
const els = {}, docListeners = {};
["vask", "vask-q", "vask-msg", "vask-out", "vask-copy", "vask-go", "vask-lead", "vask-poc", "vask-poc-name", "vask-poc-x", "vask-poc-lead"]
  .forEach(function (i) { els[i] = el(i); });
els["vask"].attrs = cfg.attrs;
const summary = el("summary");
els["vask"].querySelector = function (sel) { return sel.indexOf(":checked") >= 0 ? {value: "pplx"} : (sel === "summary" ? summary : null); };
els["vask-go"].href = "https://www.perplexity.ai/";
const classes = [], copied = [];
const page = cfg.children ? {children: cfg.children.map(function (c) { return {tagName: c[0], className: "", innerText: c[1], children: []}; }),
                             querySelectorAll: function (sel) { return this.children.filter(function (c) { return c.tagName === sel.toUpperCase(); }); }} : null;
globalThis.document = {getElementById: function (i) { return cfg.noBox && i === "vask" ? null : (els[i] || null); },
                       documentElement: cfg.noRoot ? undefined : {classList: {add: function (c) { classes.push(c); }}},
                       createElement: function () { return el("tmp"); },
                       addEventListener: function (t, f) { docListeners[t] = f; },
                       querySelector: function (sel) { return sel === ".markdown-body" ? page : null; },
                       body: {appendChild() {}, removeChild() {}}, execCommand: function () { return false; }};
Object.defineProperty(globalThis, "navigator", {configurable: true, writable: true,
  value: {clipboard: {writeText: function (s) { copied.push(s); return Promise.resolve(); }}}});
globalThis.fetch = function (url) {
  const id = /\/([a-z0-9_]+)\.[a-z]+\.txt$/.exec(url)[1];
  const body = (cfg.notes[id] || "INDEX-COPY\n");
  return Promise.resolve({ok: true, text() { return Promise.resolve(body); }});
};
globalThis.location = {search: "", pathname: cfg.path || "/view2026/more.html", hash: ""};
globalThis.history = {state: null, replaceState: function () {}};
new Function(script)();
const tick = function () { return new Promise(function (r) { setTimeout(r, 5); }); };
function button(id) {
  const attrs = {"data-ask": id, "title": "TIP", "aria-label": "TIP: " + id.toUpperCase()};
  const b = {getAttribute: function (k) { return attrs[k] === undefined ? null : attrs[k]; }, focus() {},
             closest: function (sel) { return sel === "button.vq" ? b : null; }};
  return b;
}
function state() {
  return {q: els["vask-q"].value, name: els["vask-poc-name"].textContent, chosen: !els["vask-poc"].hidden, open: els["vask"].open};
}
(async function () {
  const out = {classes: classes.slice(), steps: []};
  await tick();
  for (const step of cfg.steps || []) {
    const op = step[0];
    if (op === "ask") { docListeners.click({target: button(step[1])}); await tick(); }
    else if (op === "link") {
      const a = {getAttribute: function (k) { return k === "href" ? step[1] : (k === "title" ? "TIP" : "TIP: LINKED"); }, focus() {},
                 closest: function (sel) { return sel === "a[href]" ? a : null; }};
      docListeners.click({target: a, preventDefault() {}}); await tick();
    }
    else if (op === "type") { els["vask-q"].value = step[1]; }
    else if (op === "x") { els["vask-poc-x"].listeners.click.call(els["vask-poc-x"], {}); await tick(); }
    else if (op === "open") {                         // the visitor presses the box's own "?" (the browser then fires "toggle")
      summary.listeners.click.call(summary, {}); els["vask"].open = true; els["vask"].listeners.toggle.call(els["vask"]); await tick();
    }
    else if (op === "close") { els["vask"].open = false; els["vask"].listeners.toggle.call(els["vask"]); await tick(); }
    else if (op === "go") {
      els["vask-go"].listeners.click.call(els["vask-go"], {preventDefault() {}}); await tick();
      out.steps.push({href: els["vask-go"].href, copied: copied[copied.length - 1] || null});
      continue;
    }
    else { throw new Error("unknown step " + op); }
    out.steps.push(state());
  }
  process.stdout.write(JSON.stringify(out));
})();
"""


def _box(lang: str, page: bool = False) -> tuple[dict, str]:
    """生成器が作る欄の属性(``<details class="vask" …>``)とスクリプトの本文。"""
    lines = V._ask_block(lang, notes="/view2026/ask/", page=page)
    tag = lines[0]
    assert tag.startswith('<details class="vask" id="vask" ')
    attrs = {k: html.unescape(v) for k, v in re.findall(r'([a-z-]+)="([^"]*)"', tag)}
    script = "\n".join(lines).split("<script>\n", 1)[1].rsplit("</script>", 1)[0]
    return attrs, script


def _drive(tmp_path, steps: list, notes: dict | None = None, lang: str = "ja", **extra) -> dict:
    node = _node()
    attrs, script = _box(lang, page=bool(extra.get("children")))
    cfg = {"attrs": attrs, "steps": steps, "notes": notes or {}}
    cfg.update(extra)
    (tmp_path / "ask.js").write_text(script, encoding="utf-8")
    (tmp_path / "cfg.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "run.js").write_text(_NODE, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "run.js"), str(tmp_path / "ask.js"), str(tmp_path / "cfg.json")],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    out = json.loads(r.stdout)
    assert len(out["steps"]) == len(steps)
    return out


def test_the_script_marks_the_page_so_that_the_buttons_show(tmp_path):
    assert _drive(tmp_path, [])["classes"] == ["vjs"]
    # 欄の無いページでは付けない(ボタンを押しても開く欄が無い)。documentElement の無い環境でも落ちない
    assert _drive(tmp_path, [], noBox=True)["classes"] == []
    assert _drive(tmp_path, [], noRoot=True)["classes"] == []


NOTES = {"poc_a": "Exhibit A\nWhat A does.\n---\nsource: a", "poc_b": "Exhibit B\nWhat B does.\n---\nsource: b",
         "poc_c": "Exhibit C\nWhat C does.\n---\nsource: c"}


def test_a_question_for_one_exhibit_is_not_carried_to_the_next(tmp_path):
    out = _drive(tmp_path, [
        ["ask", "poc_a"], ["type", "about A"],
        ["ask", "poc_b"],                       # 別の展示: 空にする
        ["type", "about B"], ["ask", "poc_b"],  # 同じ展示を開き直す: 残す
        ["close"], ["ask", "poc_b"],            # 閉じてから同じ展示: 残す
        ["ask", "poc_c"],                       # 閉じずに別の展示: 空にする
        ["link", "https://furuse.work/view2026/more.html?ask=poc_a"],   # リンクの「?」でも同じ
    ], notes=NOTES)
    got = [(s["q"], s["chosen"]) for s in out["steps"]]
    assert got == [("", True), ("about A", True), ("", True), ("about B", True), ("about B", True), ("about B", True),
                   ("about B", True), ("", True), ("", True)], got


def test_a_problem_written_first_stays_when_an_exhibit_is_chosen(tmp_path):
    """課題を書いてから展示を選ぶ人のため: 何も選んでいない状態(課題からの相談)で書いた文は残す。× で外して書いた文も。"""
    out = _drive(tmp_path, [
        ["open"], ["type", "my problem"], ["ask", "poc_a"],
        ["x"], ["type", "another problem"], ["ask", "poc_b"],
    ], notes=NOTES)
    got = [(s["q"], s["chosen"]) for s in out["steps"]]
    assert got == [("", False), ("my problem", False), ("my problem", True), ("my problem", False),
                   ("another problem", False), ("another problem", True)], got


def test_a_question_about_this_page_is_not_carried_to_an_exhibit(tmp_path):
    """ops の下のページ: 欄を開くとそのページが選ばれている。そこで書いた質問は、展示の「?」を押したら空にする。"""
    out = _drive(tmp_path, [
        ["open"], ["type", "about this page"],
        ["link", "https://furuse.work/view2026/more.html?ask=poc_a"],
    ], notes=NOTES, path="/ops/2d/arithmetic/abs_image.html", children=[["H1", "Fullseye"], ["H1", "abs_image"], ["P", "text"]])
    got = [(s["q"], s["chosen"], s["name"]) for s in out["steps"]]
    assert got == [("", True, "abs_image"), ("about this page", True, "abs_image"), ("", True, "LINKED")], got


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_the_source_lines_stay_out_also_when_the_text_comes_with_crlf(tmp_path, eol):
    """説明のテキストが CRLF で届いても(Windows で checkout した作業木を配る手元のサーバー)、``---`` の後ろの素性の行は
    相談文に入れない。題は 1 行目で、行末の CR を含まない。"""
    note = eol.join(["Exhibit A", "What A does.", "---", "source: secret-footer"])
    out = _drive(tmp_path, [["link", "https://furuse.work/view2026/more.html?ask=poc_a"], ["go"]], notes={"poc_a": note})
    sent = urllib.parse.unquote(out["steps"][1]["href"])
    for text in (sent, out["steps"][1]["copied"]):
        assert "What A does." in text and "secret-footer" not in text and "\r" not in text, text[-200:]
    assert "「LINKED」" in sent


# ---- 5. トップページの PoC のリスト: 絵は在れば付ける ----

def test_a_poc_without_a_description_still_gets_its_picture_but_no_question_mark():
    import examples2d as EX
    rows = [r for r in EX.EXAMPLES if r["id"].startswith("poc_")]
    without = [r for r in rows if not G._has_note(r["id"]) and (VIEW / "thumbs" / "all" / (r["id"] + ".jpg")).is_file()]
    assert without, "説明が無く、絵の在る PoC が見つからない(試験の前提が崩れた)"
    for r in without:
        item = G._poc_item(r, "")
        assert '<img src="view2026/thumbs/all/%s.jpg"' % r["id"] in item, item[:200]
        assert "vqa" not in item and "vqw" not in item, "説明の無い PoC に「?」が付いた"
    # 生成物でも: どの言語のリストでも、絵の在る PoC には全部、絵が付いている
    for lang in TOP_LANGS:
        text = _readme(lang)
        for r in without:
            line = next(x for x in text.split("\n") if x.startswith("<li>") and "<code>%s</code>" % r["id"] in x)
            assert "thumbs/all/%s.jpg" % r["id"] in line and "vqa" not in line, (lang, line[:200])
