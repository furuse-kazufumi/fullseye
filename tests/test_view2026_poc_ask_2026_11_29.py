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
    assert len(public["exhibits"]) >= 50, "説明のある展示が急に減った(門の範囲が黙って縮んでいないか)"
    assert len(notes) == 2 * len(public["exhibits"]) + 2, "展示 1 本につき ja と en、ほかに索引の写しが ja と en"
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
    assert len(caps) >= 90 and len(lines) == len(caps), (len(caps), len(lines))
    for c, line in zip(caps, lines):
        title = c["title"] if lang == "ja" else c["title_en"]
        assert line.startswith("- %s: " % title), c["id"]
        if c.get("pipeline"):
            assert " → ".join(c["pipeline"]) in line, c["id"]
        else:
            assert ", ".join(c["ops"]) in line, c["id"]
        assert c["examples"][0] in line, c["id"]
        if lang == "ja" and c.get("limits"):
            assert " ".join(str(c["limits"]).split()) in line, c["id"]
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


@pytest.mark.parametrize("lang", LANGS)
def test_every_described_exhibit_has_one_small_button_that_names_it(lang):
    public = _public()
    by_id = {e["id"]: e for e in public["exhibits"]}
    main = [e["id"] for e in public["exhibits"] if e["tier"] in gen.MAIN_TIERS]
    note_lang = gen.ask_note_lang(lang)
    assert note_lang == (lang if lang in ("ja", "en") else "en")
    for name, expected in (("index.md", main), ("more.md", list(by_id))):
        page = _page(lang, name)
        found = _BUTTON.findall(page)
        assert len(expected) >= 25 and sorted(pid for pid, _t, _a in found) == sorted(expected), (lang, name)
        assert page.count('class="vq"') == len(expected), "%s %s: 形の違う「?」がある" % (lang, name)
        for pid, title, aria in found:
            label = by_id[pid]["label"][lang]
            assert title == gen._attr(gen.ASK_POC_TEXT[lang]["btn"]), (lang, pid)
            assert aria == gen._attr("%s: %s" % (gen.ASK_POC_TEXT[lang]["btn"], label)), (lang, pid)
            assert (NOTES / ("%s.%s.txt" % (pid, note_lang))).is_file(), (lang, pid)
            # 「?」は、その展示のカード(題が同じ)の中に在る。スクリプトは題をカードから読む。
            at = page.index('class="vq" data-ask="%s"' % pid)
            card = page[page.rindex('<div class="vc', 0, at):at]
            assert card.count('<div class="vh">') == 1 and ">%s</a>" % gen._esc(label) in card, (lang, name, pid)
        js = _script(lang, name)
        assert 'var NOTES = "%sask/"' % ("" if lang == "ja" else "../") in js, (lang, name)
        assert 'NOTE_URL = "https://furuse.work/view2026/ask/"' in js and 'NOTE_LANG = "%s"' % note_lang in js


def test_the_button_is_small_and_wears_the_icon_colours():
    rule = re.search(r"\.vq\{([^}]*)\}", gen.ASK_STYLE).group(1)
    assert "width:20px" in rule and "height:20px" in rule
    c = gen.ASK_ICON_COLORS
    assert "border:2px solid %s" % c["teal"] in rule and "background:%s" % c["navy"] in rule and "color:%s" % c["pale"] in rule
    assert ".vq::after{" in gen.ASK_STYLE, "指で押せる広さ(見た目より広い当たり判定)が無い"
    assert "@media print{.vask,.vq{display:none}}" in gen.ASK_STYLE


def test_the_texts_exist_in_eight_languages_and_keep_their_placeholders():
    keys = set(gen.ASK_POC_TEXT["ja"])
    assert keys == {"btn", "lead", "ph", "q", "clear", "none", "prompt"}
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
                     "data-index": "INDEX-INTRO"};
els["vask"].querySelector = function (sel) { return sel.indexOf(":checked") >= 0 && picked ? {value: picked} : null; };
els["vask-q"].attrs.placeholder = "PH";
els["vask-lead"].hidden = false;
els["vask-go"].href = "https://www.perplexity.ai/";
let picked = "pplx";
const copied = [], fetched = [];
globalThis.document = {getElementById: function (i) { return els[i] || null; }, createElement: function () { return el("tmp"); },
                       addEventListener: function (t, f) { docListeners[t] = f; },
                       body: {appendChild() {}, removeChild() {}}, execCommand: function () { return false; }};
Object.defineProperty(globalThis, "navigator", {configurable: true, writable: true,
  value: {clipboard: {writeText: function (s) { copied.push(s); return Promise.resolve(); }}}});
globalThis.fetch = function (url) {
  fetched.push(url);
  if (mode === "fetch-fails") { return Promise.reject(new Error("offline")); }
  if (mode === "not-found") { return Promise.resolve({ok: false, text() { return Promise.resolve("<html>404</html>"); }}); }
  const body = url.indexOf("capabilities.") >= 0 ? cfg.index : cfg.note;
  return Promise.resolve({ok: true, text() { return Promise.resolve(body); }});
};
new Function(script)();
const tick = function () { return new Promise(function (r) { setTimeout(r, 5); }); };
async function click(id) {
  let prevented = false;
  els[id].listeners.click.call(els[id], {preventDefault() { prevented = true; }});
  await tick();
  return prevented;
}
async function ask(id, title) {
  const card = {querySelector: function (sel) { return sel === ".vh a" ? {textContent: title} : null; }};
  const btn = {getAttribute: function (k) { return k === "data-ask" ? id : null; },
               closest: function (sel) { return sel === "button.vq" ? btn : (sel === ".vc" ? card : null); }};
  docListeners.click({target: btn});
  await tick();
}
function state() {
  return {open: els["vask"].open, pocHidden: els["vask-poc"].hidden, leadHidden: els["vask-lead"].hidden,
          name: els["vask-poc-name"].textContent, ph: els["vask-q"].attrs.placeholder};
}
(async function () {
  const out = {};
  docListeners.click({target: {closest: function () { return null; }}});         // 「?」でない所を押しても何も起きない
  await ask("../secret", "x");                                                      // 台帳の id の形でなければ読みに行かない
  out.afterBadId = state(); out.fetchedAfterBadId = fetched.slice();
  await ask(cfg.id, "  " + cfg.label + " \n ");
  out.afterAsk = state(); out.fetched = fetched.slice();
  out.emptyPrevented = await click("vask-go");                                    // 質問は空のまま
  out.emptyHref = els["vask-go"].href;
  out.emptyCopied = copied.slice();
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


def _drive(tmp_path, lang: str, mode: str) -> tuple[dict, dict]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node が無い(CI には在る)")
    e, note = _longest(gen.ask_note_lang(lang))
    cfg = {"prompt": gen.ask_prompt(lang), "pocPrompt": gen.ask_poc_prompt(lang), "pocQ": gen.ASK_POC_TEXT[lang]["q"],
           "pocNone": gen.ASK_POC_TEXT[lang]["none"], "note": note, "id": e["id"], "label": e["label"][lang],
           "index": gen.ask_capability_index(gen.ask_note_lang(lang))}
    (tmp_path / "ask.js").write_text(_script(lang), encoding="utf-8")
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
        assert pasted.endswith("…") and body.startswith(pasted[:-1]), "切るなら先頭から(途中を抜かない)"
    full = out["emptyCopied"][-1]
    assert body in full and cfg["pocQ"] in full and url in full, "コピーする相談文に説明の全文が無い"
    assert "\n---\n" + body + "\n---\n" in full
    # 書いた文の中の印({note} など)や $& は文字のまま。説明や題に置き換わらない
    hostile = _sent(out["hostileHref"], "https://chatgpt.com/?q=")
    assert "{note} {label} {url} $& <b>x</b>" in hostile and len(out["hostileHref"]) < 6000
    # 長い質問でも URL は上限の内。質問は切っても残り、説明のほうを縮める
    long_sent = _sent(out["longHref"], "https://claude.ai/new?q=")
    assert len(out["longHref"]) < 6000, len(out["longHref"])
    n = gen.ASK_URL_QUESTION_MAX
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
    # 索引の写しも読めなければ、貼らない(404 の本文を貼らない)。相談文そのものは作れる
    assert "INDEX-INTRO" not in out["generalCopied"] and "404" not in out["generalCopied"]
    assert "general" in out["generalCopied"] and out["generalCopied"].endswith(gen.ASK_ROBUST_TEXT["ja"]["noread"])
