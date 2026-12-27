"""tools/pages_site.py(Pages の配備物から参照されない assets を外す道具)のテスト(2026-11-11)。

legacy 方式の配備物が 1.54 GB になり、上限 1 GB を超えて deploy が 10 分で落ちた。Actions 方式に変え、
組んだ ``_site`` から参照されない ``articles/assets/**`` を外してから配備する(.github/workflows/pages.yml)。
ここでは小さな偽のサイトで、緩い読み方(prune)と厳密な読み方(check)の両方を、内側の関数と CLI で通す。
"""
import html
import importlib.util
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "pages_site.py")
_spec = importlib.util.spec_from_file_location("pages_site", TOOL)
ps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ps)

A = "articles/assets/"

#: 参照のしかた → それで参照される assets(残るべきもの)。
REFERENCED = {
    "img_src": A + "img_src.png",
    "srcset_1x": A + "s1.png",
    "srcset_2x": A + "s2.png",
    "srcset_640w": A + "w640.png",
    "srcset_1280w": A + "w1280.png",
    "source_src": A + "clip.mp4",
    "poster": A + "poster.png",
    "data_src": A + "lazy.gif",
    "css_file_url": A + "bg_css.png",
    "style_attr_url": A + "bg_attr.png",
    "style_tag_url": A + "bg_tag.png",
    "abs_furuse": A + "abs1.gif",
    "abs_github_io": A + "abs2.gif",
    "root_relative": A + "rootrel.png",
    "nested_dotdot": A + "deep/nested.png",
    "pct_space": A + "with space.png",
    "pct_japanese": A + "日本語.png",
    "query": A + "q.png",
    "fragment": A + "frag.svg",
    "amp_entity": A + "a&b.png",
    "a_href": A + "download.zip",
    "link_href": A + "style.css",
    "script_src": A + "app.js",
}
UNREFERENCED = [A + "unused.png", A + "poc/big/unused.gif", A + "UPPER.png"]
OUTSIDE = ["ops/_fig/unreferenced.png", "articles/unreferenced.md.txt", "orphan.png"]

INDEX_HTML = """<!doctype html><html><head>
<link rel="stylesheet" href="articles/assets/style.css">
<script src="/articles/assets/app.js"></script>
<style>.x{background:url("articles/assets/bg_tag.png")}</style>
</head><body>
<img src="articles/assets/img_src.png">
<img srcset="articles/assets/s1.png 1x, articles/assets/s2.png 2x" src="articles/assets/img_src.png">
<img srcset="articles/assets/w640.png 640w,articles/assets/w1280.png 1280w">
<video poster="articles/assets/poster.png"><source src="articles/assets/clip.mp4" type="video/mp4"></video>
<img data-src="articles/assets/lazy.gif">
<div style="background-image:url('articles/assets/bg_attr.png')"></div>
<img src="https://furuse.work/articles/assets/abs1.gif">
<img src="https://furuse-kazufumi.github.io/fullseye/articles/assets/abs2.gif">
<img src="/articles/assets/rootrel.png">
<img src="articles/assets/with%20space.png">
<img src="articles/assets/%E6%97%A5%E6%9C%AC%E8%AA%9E.png">
<img src="articles/assets/q.png?v=3">
<img src="articles/assets/frag.svg#icon">
<img src="articles/assets/a&amp;b.png">
<a href="articles/assets/download.zip">zip</a>
<a href="view2026/">ViEW</a>
<a href="https://example.com/x.png">external</a>
<a href="#top">self</a>
</body></html>
"""
NESTED_HTML = '<html><body><img src="../../articles/assets/deep/nested.png"></body></html>'
CSS = ".bg{background:url(../assets/bg_css.png)}\n"

# ---- 門 7 の模擬の部品(相談の欄。2026-11-30)----

#: 共通レイアウトが欄を差し込むトップページ → 欄の言語。道具の定数(ps.ASK_TOP_PAGES)とは別に書き下す
#: (同じ式から作ると、片方を縮めたときにもう片方も縮んで検算にならない)。
TOP_PAGES = {"index.html": "ja", "README.en.html": "en", "README.zh.html": "zh", "README.tw.html": "tw",
             "README.ko.html": "ko", "README.de.html": "de"}
#: 欄を本文に自分で持つ ViEW の 16 ページ → 欄の言語。
VIEW_PAGES = {
    "view2026/index.html": "ja", "view2026/more.html": "ja",
    "view2026/en/index.html": "en", "view2026/en/more.html": "en",
    "view2026/zh/index.html": "zh", "view2026/zh/more.html": "zh",
    "view2026/tw/index.html": "tw", "view2026/tw/more.html": "tw",
    "view2026/ko/index.html": "ko", "view2026/ko/more.html": "ko",
    "view2026/de/index.html": "de", "view2026/de/more.html": "de",
    "view2026/hi/index.html": "hi", "view2026/hi/more.html": "hi",
    "view2026/fr/index.html": "fr", "view2026/fr/more.html": "fr",
}
#: 模擬の欄の見出し(言語ごとに違うことだけが要る。道具は文言を持たず、docs の写しから読む)。
ASK_H = {"ja": "AI に相談する", "en": "Ask an AI", "zh": "向 AI 咨询", "tw": "向 AI 諮詢", "ko": "AI에게 상담하기",
         "de": "Eine KI fragen", "hi": "AI से पूछें", "fr": "Demander à une IA"}
#: 欄の様式の模擬(本物は docs/_includes/ask/head.html。トップページでは head、ViEW のページでは本文に在る)。
ASK_STYLE = "<style>\n.vask{position:fixed;right:14px;bottom:14px;z-index:30}\n.vask-p{position:absolute}\n</style>"
#: 模擬のサイトの html のページ数: index.html・view2026/ja/page.html・トップページの残り 5 本・ViEW の 16 ページ。
N_MOCK_PAGES = 23


def ask_box(lang, heading=None):
    """相談の欄の模擬。本物と同じ骨組み(details#vask.vask > summary[title, aria-label] と p > b、後ろに script)。"""
    h = ASK_H[lang] if heading is None else heading
    return (f'<details class="vask" id="vask" data-empty="x"><summary title="{h}" aria-label="{h}">'
            '<svg viewBox="0 0 48 48"><text x="24" y="30">?</text></svg></summary>'
            f'<div class="vask-p"><p><b>{h}</b></p>'
            '<p id="vask-poc" hidden><button type="button" id="vask-poc-x">x</button><b id="vask-poc-name"></b></p>'
            '</div></details>'
            '<script>(function () { var box = document.getElementById("vask"); if (!box) { return; } })();</script>')


def ask_include(lang):
    """``docs/_includes/ask/<lang>.html`` の模擬(本物と同じく Liquid の raw で包む)。"""
    return "{% raw %}\n" + ask_box(lang) + "\n{% endraw %}\n"


def top_page(lang, style=ASK_STYLE, boxes=1):
    """共通レイアウトが組んだトップページの模擬(head に欄の様式、本文の終わりに ``lang`` の欄を ``boxes`` 個)。"""
    return (f'<!DOCTYPE html><html><head><meta charset="UTF-8"><title>T</title>{style}</head>'
            f'<body><div class="markdown-body">top</div>{ask_box(lang) * boxes}</body></html>')


def view_page(lang, body="ok", boxes=1):
    """ViEW のページの模擬(欄と様式を本文に自分で持つ。head には無い)。"""
    return f'<html><head><title>V</title></head><body>{body}{ASK_STYLE}{ask_box(lang) * boxes}</body></html>'


def ask_tail(page):
    """``page`` が欄を持つはずのページなら、本文の終わりに置く欄(ページを書き直す試験が門 7 を通るように)。"""
    if page in TOP_PAGES:
        return ask_box(TOP_PAGES[page])
    if page in VIEW_PAGES:
        return ASK_STYLE + ask_box(VIEW_PAGES[page])
    return ""


# index.html は ja のトップページ: head に欄の様式、本文の終わりに欄(共通レイアウトが差し込む形)。
INDEX_HTML = INDEX_HTML.replace("</head>", ASK_STYLE + "\n</head>").replace("</body>", ask_box("ja") + "\n</body>")


def make_site(root):
    """偽のサイト(``_site``)と、同じ中身の repo の docs を作る。(site, docs) を返す。

    門 7 が通る形にしてある: トップページ 6 本(index.html は INDEX_HTML)と ViEW の 16 ページが欄を 1 個ずつ持ち、
    ほかのページ(view2026/ja/page.html)は持たない。docs の側にだけ、欄の正本の写し
    (``_includes/ask/<lang>.html``。Jekyll は配信しないのでサイトには無い)を置く。
    """
    site = root / "_site"
    docs = root / "docs"
    files = {
        "index.html": INDEX_HTML,
        "view2026/ja/page.html": NESTED_HTML,
        "articles/css/site.css": CSS,
        "CNAME": "furuse.work\n",
    }
    files.update({rel: top_page(lang) for rel, lang in TOP_PAGES.items() if rel != "index.html"})
    files.update({rel: view_page(lang) for rel, lang in VIEW_PAGES.items()})
    blobs = list(REFERENCED.values()) + UNREFERENCED + OUTSIDE
    for base in (site, docs):
        for rel, text in files.items():
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        for i, rel in enumerate(blobs):
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x" * (100 + i))
    for lang in TOP_PAGES.values():
        p = docs / "_includes" / "ask" / (lang + ".html")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(ask_include(lang), encoding="utf-8")
    return site, docs


def site_files(site):
    return set(ps.walk_files(str(site)))


def run_cli(*args):
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


def check_args(site, docs, max_bytes=10**9, min_pages=1, min_kept=1, extra=()):
    return ["check", "--site", str(site), "--source-docs", str(docs), "--max-bytes", str(max_bytes),
            "--min-pages", str(min_pages), "--min-kept-assets", str(min_kept), *extra]


# ---- prune(緩い読み方) ----

@pytest.mark.parametrize("kind", sorted(REFERENCED))
def test_each_reference_kind_keeps_its_asset(tmp_path, kind):
    site, _docs = make_site(tmp_path)
    plan = ps.plan_prune(str(site))
    assert REFERENCED[kind] not in plan["remove"], kind
    ps.apply_prune(str(site), plan["remove"])
    assert REFERENCED[kind] in site_files(site), kind


def test_unreferenced_assets_are_removed_and_outside_is_untouched(tmp_path):
    site, _docs = make_site(tmp_path)
    plan = ps.plan_prune(str(site))
    assert sorted(plan["remove"]) == sorted(UNREFERENCED)
    ps.apply_prune(str(site), plan["remove"])
    after = site_files(site)
    assert not (set(UNREFERENCED) & after)
    for rel in OUTSIDE + ["CNAME", "index.html"]:
        assert rel in after, rel
    # 空になったディレクトリは消える(assets の下だけ)
    assert not (site / "articles" / "assets" / "poc").exists()
    assert (site / "articles" / "assets").is_dir()


def test_case_only_difference_is_not_a_reference(tmp_path):
    # case.html は upper.png を参照し、実在するのは UPPER.png。Linux の配信では 404 なので残さない。
    # (偽サイトの index.html から移した。門 5 が入ったので、既定の偽サイトは切れた assets 参照を持たない)
    site, docs = make_site(tmp_path)
    for base in (site, docs):
        _write(base, "case.html", '<img src="articles/assets/upper.png">')
    plan = ps.plan_prune(str(site))
    assert A + "UPPER.png" in plan["remove"]
    files = ps.walk_files(str(site))
    assert A + "upper.png" not in files  # os.walk の集合は大文字小文字を区別する
    # check も大文字小文字を区別する: repo にも無い assets への参照として門 5 で落ちる
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate5_no_broken_asset_links"] and not rep["ok"]
    assert [(b["page"], b["target"]) for b in rep["broken_asset_links"]] == [("case.html", A + "upper.png")]


def test_without_apply_nothing_is_removed_cli(tmp_path):
    site, _docs = make_site(tmp_path)
    before = site_files(site)
    rep_path = tmp_path / "prune.json"
    r = run_cli("prune", "--site", str(site), "--report-json", str(rep_path))
    assert r.returncode == 0, r.stderr
    assert site_files(site) == before
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["applied"] is False
    assert rep["removed_assets"] == len(UNREFERENCED)


def test_prune_report_json_fields_cli(tmp_path):
    site, _docs = make_site(tmp_path)
    rep_path = tmp_path / "prune.json"
    md = tmp_path / "summary.md"
    r = run_cli("prune", "--site", str(site), "--apply", "--report-json", str(rep_path), "--summary-md", str(md))
    assert r.returncode == 0, r.stderr
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    for key in ("texts_read", "html_pages", "kept_assets", "kept_assets_bytes", "removed_assets",
                "removed_assets_bytes", "site_bytes_before", "site_bytes_after", "applied", "seconds", "remove",
                "kept_largest"):
        assert key in rep, key
    assert rep["applied"] is True
    assert rep["html_pages"] == N_MOCK_PAGES
    # html 23 + site.css + unreferenced.md.txt + assets の中の style.css・app.js・frag.svg(assets も読む)。CNAME は読まない。
    assert rep["texts_read"] == N_MOCK_PAGES + 5
    assert rep["kept_assets"] == len(set(REFERENCED.values()))
    assert rep["removed_assets"] == len(UNREFERENCED)
    after = ps.walk_files(str(site))
    assert rep["site_bytes_after"] == sum(after.values())
    assert rep["site_bytes_before"] - rep["removed_assets_bytes"] == rep["site_bytes_after"]
    assert "残した assets" in md.read_text(encoding="utf-8")
    sizes = [b for _p, b in rep["kept_largest"]]
    assert sizes == sorted(sizes, reverse=True) and len(sizes) == rep["kept_assets"]


def test_apply_prune_refuses_paths_outside_assets(tmp_path):
    site, _docs = make_site(tmp_path)
    with pytest.raises(ps.SiteError):
        ps.apply_prune(str(site), ["orphan.png"])
    assert (site / "orphan.png").exists()


# ---- check(厳密な読み方) ----

def test_check_passes_after_prune(tmp_path):
    site, docs = make_site(tmp_path)
    ps.apply_prune(str(site), ps.plan_prune(str(site))["remove"])
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["ok"], rep["gates"]
    assert rep["missing_assets"] == []
    assert rep["html_pages"] == N_MOCK_PAGES


@pytest.mark.parametrize("kind", sorted(REFERENCED))
def test_check_sees_each_reference_kind_when_its_asset_is_deleted(tmp_path, kind):
    """厳密な読み方が、どの参照のしかたでも欠けを見つける(属性を 1 つ抜くとここで落ちる)。"""
    site, docs = make_site(tmp_path)
    os.remove(os.path.join(site, *REFERENCED[kind].split("/")))
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate1_assets_present"], kind
    assert REFERENCED[kind] in {m["target"] for m in rep["missing_assets"]}


def test_check_cli_fails_and_names_the_referring_page(tmp_path):
    site, docs = make_site(tmp_path)
    os.remove(site / "articles" / "assets" / "deep" / "nested.png")
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1
    assert "view2026/ja/page.html" in r.stderr
    assert "articles/assets/deep/nested.png" in r.stderr


def test_check_ignores_assets_not_in_repo(tmp_path):
    # 門 1 の真値は repo。repo に無い assets への参照(元から切れている)は門 1 では数えない。
    site, docs = make_site(tmp_path)
    os.remove(docs / "articles" / "assets" / "img_src.png")
    os.remove(site / "articles" / "assets" / "img_src.png")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["gates"]["gate1_assets_present"]


def test_broken_internal_links_below_the_measured_ratchet_pass(tmp_path, monkeypatch):
    site, docs = make_site(tmp_path)
    _write(site, "links.html", '<a href="no/such/page.html">broken</a>')
    monkeypatch.setattr(ps, "MAX_BROKEN_INTERNAL_LINKS", 1)  # 2026-12-27 から本番の上限は 0
    monkeypatch.setattr(ps, "MAX_BROKEN_NOWHERE_LINKS", 1)
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["ok"] and rep["gates"]["gate5_no_broken_asset_links"]
    targets = {b["target"] for b in rep["broken_internal_links"]}
    # 既知の残件は許すが、門6の上限を超えて増やすことは許さない。
    assert targets == {"no/such/page.html"}
    assert rep["broken_internal_links_count"] == 1 and rep["broken_asset_links_count"] == 0
    assert rep["gates"]["gate6_internal_link_ratchet"]


def test_one_new_broken_internal_link_over_the_ratchet_fails(tmp_path, monkeypatch):
    site, docs = make_site(tmp_path)
    assert ps.MAX_BROKEN_INTERNAL_LINKS == 0 and ps.MAX_BROKEN_NOWHERE_LINKS == 0
    _write(site, "links.html", '<a href="no/such/page.html">broken</a>')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["broken_internal_links_count"] == 1
    assert not rep["gates"]["gate6_internal_link_ratchet"]
    assert not rep["ok"]


def test_size_gate_boundary(tmp_path):
    site, docs = make_site(tmp_path)
    files = ps.walk_files(str(site))
    total = sum(files.values()) + len(files) * ps.TAR_HEADER_BYTES  # 門 2 は tar の見出しの見積もり込み
    assert ps.run_check(str(site), str(docs), total, 1, 1)["gates"]["gate2_size"]  # ちょうどは通る
    rep = ps.run_check(str(site), str(docs), total - 1, 1, 1)
    assert not rep["gates"]["gate2_size"] and not rep["ok"]
    assert rep["margin_bytes"] == -1
    assert run_cli(*check_args(site, docs, max_bytes=total)).returncode == 0
    assert run_cli(*check_args(site, docs, max_bytes=total - 1)).returncode == 1


def test_floor_gates(tmp_path):
    site, docs = make_site(tmp_path)
    assert ps.run_check(str(site), str(docs), 10**9, N_MOCK_PAGES, 1)["gates"]["gate3_min_pages"]
    assert not ps.run_check(str(site), str(docs), 10**9, N_MOCK_PAGES + 1, 1)["gates"]["gate3_min_pages"]
    n_assets = sum(1 for p in ps.walk_files(str(site)) if p.startswith(A))
    assert ps.run_check(str(site), str(docs), 10**9, 1, n_assets)["gates"]["gate3_min_kept_assets"]
    (docs / "articles" / "assets" / "extra_in_repo.png").write_bytes(b"x")  # --source-docs の床を満たす
    assert not ps.run_check(str(site), str(docs), 10**9, 1, n_assets + 1)["gates"]["gate3_min_kept_assets"]


def test_floor_gates_red_on_empty_site_and_wrong_directory(tmp_path):
    site, docs = make_site(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    r = run_cli(*check_args(empty, docs))
    assert r.returncode == 1  # ページ 0・assets 0
    rep_path = tmp_path / "c.json"
    run_cli(*check_args(empty, docs, extra=("--report-json", str(rep_path))))
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert not rep["gates"]["gate3_min_pages"] and not rep["gates"]["gate3_min_kept_assets"]
    # assets だけ消えたサイト(ページはある)
    for rel in ps.walk_files(str(site)):
        if rel.startswith(A):
            os.remove(os.path.join(site, *rel.split("/")))
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate3_min_kept_assets"]
    # 無いディレクトリ
    assert run_cli(*check_args(tmp_path / "nope", docs)).returncode == 2
    assert run_cli("prune", "--site", str(tmp_path / "nope")).returncode == 2


def test_floor_of_zero_is_refused(tmp_path):
    site, docs = make_site(tmp_path)
    assert run_cli(*check_args(site, docs, min_pages=0)).returncode == 2
    assert run_cli(*check_args(site, docs, min_kept=0)).returncode == 2


def test_check_report_json_fields_cli(tmp_path):
    site, docs = make_site(tmp_path)
    rep_path = tmp_path / "c.json"
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--report-json", str(rep_path), "--summary-md", str(md))))
    assert r.returncode == 0, r.stdout + r.stderr
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    for key in ("html_pages", "strict_references", "strict_asset_references", "kept_assets", "kept_assets_bytes",
                "site_bytes", "max_bytes", "margin_bytes", "missing_assets", "broken_internal_links_count",
                "broken_internal_links", "broken_asset_links", "ask_top_pages_found", "ask_view_pages_found",
                "ask_boxes", "ask_stray_pages_count", "ask_problems_count", "ask_problems", "gates", "ok",
                "seconds"):
        assert key in rep, key
        assert set(rep["gates"]) == {"gate1_assets_present", "gate2_size", "gate3_min_pages", "gate3_min_kept_assets",
                                     "gate4_page_wiring", "gate5_no_broken_asset_links",
                                     "gate6_internal_link_ratchet", "gate7_ask_placement",
                                     "gate8_no_links_to_nowhere"}
    assert rep["strict_asset_references"] >= len(set(REFERENCED.values()))
    assert "門 1" in md.read_text(encoding="utf-8") and "門 7" in md.read_text(encoding="utf-8")


# ---- 小道具 ----

def test_parse_srcset_and_css_urls():
    assert ps.parse_srcset("a.png 1x, b.png 2x") == ["a.png", "b.png"]
    assert ps.parse_srcset(" a.png  640w ,b.png 1280w") == ["a.png", "b.png"]
    assert ps.css_urls("url(a.png) url('b c.png') url(\"d.png\")") == ["a.png", "b c.png", "d.png"]


def test_strict_resolve():
    r = ps.strict_resolve
    assert r("view2026/ja/index.html", "../../articles/assets/x.png") == "articles/assets/x.png"
    assert r("a/b.html", "/articles/assets/x.png?v=1#f") == "articles/assets/x.png"
    assert r("a/b.html", "https://FURUSE.work/articles/assets/x.png") == "articles/assets/x.png"
    assert r("a/b.html", "https://example.com/x.png") is None
    assert r("a/b.html", "mailto:x@example.com") is None
    assert r("a/b.html", "#top") is None
    # 根を越える ../ はブラウザと同じく根で止める(サイトの根の外へは出ない。2026-11-11 の R1 a で
    # 「None」から直した。None にすると、ブラウザが読む assets を prune が消して check が通した)
    assert r("a/b.html", "../../../etc/passwd") == "etc/passwd"
    assert r("index.html", "../articles/assets/x.png") == "articles/assets/x.png"
    assert r("index.html", "../") == ""
    assert r("a/b.html", "c%20d.png") == "a/c d.png"


def test_loose_reads_json_js_text_and_quoted_names(tmp_path):
    """緩い読み方の拾い方を 1 つずつ要る形で通す(どれか 1 つを抜くと、ここで 1 本が消える)。"""
    site = tmp_path / "s"
    (site / "articles" / "assets").mkdir(parents=True)
    names = ("j1.png", "j2.png", "js.png", "j3.png", "日本.png", "j&k.png", "ent&x.png", "sp ace.png")
    for n in names:
        (site / "articles" / "assets" / n).write_bytes(b"x")
    (site / "articles" / "assets" / "unused.png").write_bytes(b"x")
    # json: \u で書いた日本語の名前(json として読まないと拾えない)と、HTML の実体参照のまま入った名前
    # (& も & で書く = 本文の実体参照を外しても拾えず、json の文字列の実体参照を外して初めて拾える)
    (site / "data.json").write_text(json.dumps({"a": ["articles/assets/j1.png", "articles/assets/日本.png"],
                                                "b": "articles/assets/j3.png", "c": "articles/assets/j&amp;k.png"},
                                               ensure_ascii=True).replace("&", "\\u0026"), encoding="utf-8")
    # js: \/ で書いた区切り(字句はバックスラッシュで切れる)と、テンプレート文字列
    (site / "app.js").write_text('const v = "articles\\/assets\\/j2.png"; load(`/articles/assets/js.png`)',
                                 encoding="utf-8")
    # 引用符の外の実体参照(字句は ; で切れる)
    (site / "notes.txt").write_text("see articles/assets/ent&amp;x.png\n", encoding="utf-8")
    # 引用符の中の空白入りの名前(字句は空白で切れる)
    (site / "page.html").write_text('<img src="articles/assets/sp ace.png">', encoding="utf-8")
    plan = ps.plan_prune(str(site))
    assert plan["remove"] == ["articles/assets/unused.png"]


def test_references_count_only_from_files_that_stay(tmp_path):
    """参照されない assets の中の json が隣の gif を並べていても、残す理由にしない(json ごと消える)。
    参照された assets の中の json(や svg)が並べるものは残す(到達できるものの閉包)。"""
    site = tmp_path / "s"
    for d in ("articles/assets/dead", "articles/assets/live"):
        (site / d).mkdir(parents=True)
    (site / "articles/assets/dead/manifest.json").write_text('{"f": "a.gif"}', encoding="utf-8")
    (site / "articles/assets/dead/a.gif").write_bytes(b"x")
    (site / "articles/assets/live/manifest.json").write_text('{"f": "b.gif"}', encoding="utf-8")
    (site / "articles/assets/live/b.gif").write_bytes(b"x")
    (site / "articles/assets/live/icon.svg").write_text('<svg><image href="c.png"/></svg>', encoding="utf-8")
    (site / "articles/assets/live/c.png").write_bytes(b"x")
    (site / "index.html").write_text('<a href="articles/assets/live/manifest.json">m</a>'
                                     '<img src="articles/assets/live/icon.svg">', encoding="utf-8")
    plan = ps.plan_prune(str(site))
    assert plan["remove"] == ["articles/assets/dead/a.gif", "articles/assets/dead/manifest.json"]


# ---- workflow(.github/workflows/pages.yml)----

WF_DIR = os.path.join(ROOT, ".github", "workflows")
PAGES_WF = os.path.join(WF_DIR, "pages.yml")
#: 門 3 の床(2026-11-11 に実物 = 8bc7ab22f7 を GitHub が組んだ _site で測った値のおよそ半分)。
#: workflow の値がこれより下がったら落とす。下げるなら実物で測り直し、理由と日付を workflow に書いてから。
FLOOR_PAGES = 2200
FLOOR_KEPT = 400


def _pages_wf():
    yaml = pytest.importorskip("yaml")
    with open(PAGES_WF, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _steps(job):
    return _pages_wf()["jobs"][job]["steps"]


def test_pages_workflow_triggers_and_top_permissions():
    wf = _pages_wf()
    on = wf.get("on", wf.get(True))  # YAML 1.1 は on を True と読む
    want = {"docs/**", ".github/workflows/pages.yml", "tools/pages_site.py"}
    assert on["push"]["branches"] == ["master"]
    assert set(on["push"]["paths"]) == want
    assert set(on["pull_request"]["paths"]) == want
    assert "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read"}
    # 組むジョブは読むだけ(jekyll-build-pages の github-metadata が Pages の cname を読むのに pages: read が要る)。
    assert wf["jobs"]["build"]["permissions"] == {"contents": "read", "pages": "read"}, "組むジョブに書き込みの権限を足さない"


def test_deploy_job_runs_only_on_master_outside_pull_requests():
    job = _pages_wf()["jobs"]["deploy"]
    assert job["needs"] == "build"
    assert "github.event_name != 'pull_request'" in job["if"]
    assert "github.ref == 'refs/heads/master'" in job["if"]
    assert job["permissions"] == {"pages": "write", "id-token": "write"}
    assert job["environment"]["name"] == "github-pages"
    assert "steps.deployment.outputs.page_url" in job["environment"]["url"]
    dep = [s for s in job["steps"] if s.get("id") == "deployment"]
    assert len(dep) == 1 and dep[0]["uses"].startswith("actions/deploy-pages@")


def test_build_job_builds_prunes_checks_then_uploads_in_order():
    steps = _steps("build")
    def idx(pred):
        hits = [i for i, s in enumerate(steps) if pred(s)]
        assert len(hits) == 1, hits
        return hits[0]
    i_jek = idx(lambda s: s.get("uses", "").startswith("actions/jekyll-build-pages@"))
    i_own = idx(lambda s: "chown -R" in s.get("run", ""))
    i_snap = idx(lambda s: "pages_site.py snapshot" in s.get("run", ""))
    i_prune = idx(lambda s: "pages_site.py prune" in s.get("run", ""))
    i_check = idx(lambda s: "pages_site.py check" in s.get("run", ""))
    i_up = idx(lambda s: s.get("uses", "").startswith("actions/upload-pages-artifact@"))
    assert i_jek < i_own < i_snap < i_prune < i_check < i_up
    assert steps[i_jek]["with"] == {"source": "./docs", "destination": "./_site"}
    assert "--apply" in steps[i_prune]["run"]
    assert steps[i_up]["with"]["path"] == "_site"
    for i in (i_own, i_snap, i_prune, i_check):
        assert "if" not in steps[i] and not steps[i].get("continue-on-error"), steps[i]


def test_check_step_carries_the_size_limit_and_the_floors():
    run = next(s["run"] for s in _steps("build") if "pages_site.py check" in s.get("run", ""))
    def arg(name):
        m = re.search(r"--%s\s+(\d+)" % name, run)
        assert m, name
        return int(m.group(1))
    assert arg("max-bytes") == 1_000_000_000  # GitHub の上限 1 GB。結果を見て動かさない
    assert arg("min-pages") >= FLOOR_PAGES
    assert arg("min-kept-assets") >= FLOOR_KEPT
    assert "--source-docs docs" in run
    assert "--built-list pages-built.txt" in run


def test_pages_workflow_puts_no_expression_inside_run():
    for job, jd in _pages_wf()["jobs"].items():
        for s in jd.get("steps") or []:
            assert "${{" not in s.get("run", ""), (job, s.get("name"))


def test_every_action_in_every_workflow_is_pinned_to_a_commit_sha():
    n = 0
    for name in sorted(os.listdir(WF_DIR)):
        if not name.endswith((".yml", ".yaml")):
            continue
        with open(os.path.join(WF_DIR, name), encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                m = re.match(r"^\s*(?:-\s+)?uses:\s*(\S+)(.*)$", line)
                if not m:
                    continue
                n += 1
                assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", m.group(1)), (name, lineno, line)
                assert re.match(r"\s+#\s*v\d", m.group(2)), ("版の注記が無い", name, lineno, line)
    assert n >= 30, n  # 読み方が壊れて 0 本で通るのを防ぐ


def test_snapshot_and_built_list_separate_names_jekyll_never_served(tmp_path):
    """repo にあっても組んだ直後のサイトに無いもの(Jekyll が配信しない _ 始まり)は、--built-list を渡すと
    門 1 でなく報告に分かれる。prune が消したものは --built-list を渡しても門 1 で落ちる。"""
    site, docs = make_site(tmp_path)
    (docs / "articles" / "assets" / "_snippet.md").write_text("x", encoding="utf-8")
    page = site / "view2026" / "index.html"
    page.write_text(view_page("ja", body='<a href="../articles/assets/_snippet.md">s</a>'), encoding="utf-8")
    lst = tmp_path / "built.txt"
    r = run_cli("snapshot", "--site", str(site), "--out", str(lst))
    assert r.returncode == 0, r.stderr
    built = set(lst.read_text(encoding="utf-8").splitlines())
    assert built == site_files(site)
    # 渡さなければ repo だけが真値(厳しい側)
    assert run_cli(*check_args(site, docs)).returncode == 1
    rep_path = tmp_path / "c.json"
    r = run_cli(*check_args(site, docs, extra=("--built-list", str(lst), "--report-json", str(rep_path))))
    assert r.returncode == 0, r.stdout + r.stderr
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["built_list_used"] is True
    assert [m["target"] for m in rep["not_built_assets"]] == ["articles/assets/_snippet.md"]
    assert rep["not_built_assets_count"] == 1
    # 組んだ後に消えたもの(一覧にはある)は門 1 で落ちる
    os.remove(site / "articles" / "assets" / "poster.png")
    r = run_cli(*check_args(site, docs, extra=("--built-list", str(lst))))
    assert r.returncode == 1 and "articles/assets/poster.png" in r.stderr


def test_built_list_and_snapshot_refuse_empty(tmp_path):
    site, docs = make_site(tmp_path)
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    assert run_cli(*check_args(site, docs, extra=("--built-list", str(empty)))).returncode == 2
    assert run_cli(*check_args(site, docs, extra=("--built-list", str(tmp_path / "nope.txt")))).returncode == 2
    (tmp_path / "e").mkdir()
    assert run_cli("snapshot", "--site", str(tmp_path / "e"), "--out", str(tmp_path / "o.txt")).returncode == 2


# ---- 門 4(ページの組み方: stylesheet・script・baseurl)----

THEME_HEAD = ('<html><head><title>T | fullseye</title><meta name="generator" content="Jekyll v3.10.0">'
              '<link rel="canonical" href="https://furuse.work/view2026/">'
              '<meta property="og:url" content="https://furuse.work/view2026/">'
              '<link rel="Stylesheet" href="/assets/css/style.css?v=abc#x">'  # rel は大文字小文字を区別しない
              '<script src="https://cdn.example.com/x.js"></script></head><body>ok'
              + ask_tail("view2026/index.html") + '</body></html>')  # ViEW の表紙なので欄を本文に持つ(門 7)


def make_themed_site(tmp_path):
    site, docs = make_site(tmp_path)
    for base in (site, docs):
        (base / "assets" / "css").mkdir(parents=True)
        (base / "assets" / "css" / "style.css").write_text("body{}", encoding="utf-8")
        (base / "view2026" / "index.html").write_text(THEME_HEAD, encoding="utf-8")
    return site, docs


def test_gate4_passes_on_a_well_wired_site_and_writes_the_build_sample(tmp_path):
    site, docs = make_themed_site(tmp_path)
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--summary-md", str(md))))
    assert r.returncode == 0, r.stdout + r.stderr
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["gates"]["gate4_page_wiring"]
    assert rep["wiring_internal_stylesheets"] == 2  # index.html と view2026/index.html
    smp = rep["build_samples"]["view2026/index.html"]
    assert smp == {"stylesheet": ["/assets/css/style.css?v=abc#x"], "canonical": "https://furuse.work/view2026/",
                   "og:url": "https://furuse.work/view2026/", "title": "T | fullseye", "generator": "Jekyll v3.10.0",
                   "icon": []}
    text = md.read_text(encoding="utf-8")
    assert "組み方の見本" in text and "`view2026/index.html` canonical: `https://furuse.work/view2026/`" in text


def test_gate4_fails_when_the_theme_css_is_missing(tmp_path):
    site, docs = make_themed_site(tmp_path)
    os.remove(site / "assets" / "css" / "style.css")
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1
    assert "WIRING view2026/index.html stylesheet" in r.stderr and "assets/css/style.css" in r.stderr
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate4_page_wiring"]
    assert rep["gates"]["gate1_assets_present"]  # assets の外なので門 1 では見えない(門 4 の役目)


def test_gate4_fails_when_an_internal_script_is_missing(tmp_path):
    site, docs = make_themed_site(tmp_path)
    os.remove(site / "articles" / "assets" / "app.js")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate4_page_wiring"]
    assert {(m["kind"], m["target"]) for m in rep["wiring_missing"]} == {("script", "articles/assets/app.js")}


def test_gate4_fails_on_a_baseurl_fallen_to_the_repo_name(tmp_path):
    # url/baseurl が https://<owner>.github.io/fullseye に倒れると、全ページの CSS が /fullseye/... になる
    site, docs = make_themed_site(tmp_path)
    fallen = THEME_HEAD.replace('href="/assets/css/style.css', 'href="/fullseye/assets/css/style.css')
    (site / "view2026" / "index.html").write_text(fallen, encoding="utf-8")
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1
    assert "BASEURL view2026/index.html -> /fullseye/assets/css/style.css" in r.stderr
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["baseurl_prefixed_pages_count"] == 1


def test_gate4_counts_fullseye_prefix_even_when_the_file_exists(tmp_path):
    # 実在しても /fullseye/ 前置は furuse.work では 404 になる配置の印なので落とす(欠けの数とは別に数える)
    site, docs = make_themed_site(tmp_path)
    (site / "fullseye" / "x").mkdir(parents=True)
    (site / "fullseye" / "x" / "a.png").write_bytes(b"x")
    (site / "view2026" / "index.html").write_text(THEME_HEAD + '<img src="/fullseye/x/a.png">', encoding="utf-8")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["wiring_missing"] == [] and rep["baseurl_prefixed_pages_count"] == 1
    assert not rep["gates"]["gate4_page_wiring"]


def test_gate4_fails_on_a_site_without_any_internal_stylesheet(tmp_path):
    # 空を通さない: サイト内の stylesheet が 0 本(テーマが付かなかった)なら落とす
    site, docs = make_site(tmp_path)
    idx = site / "index.html"
    idx.write_text(idx.read_text(encoding="utf-8").replace('rel="stylesheet" ', 'rel="preload" '), encoding="utf-8")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["wiring_internal_stylesheets"] == 0
    assert rep["wiring_missing"] == [] and rep["baseurl_prefixed_pages_count"] == 0
    assert not rep["gates"]["gate4_page_wiring"]


# ---- 門 4 のアイコン(2026-11-13: favicon を docs/_includes/head-custom.html で全ページに足した)----

ICON_LINKS_HTML = ('<link rel="icon" type="image/x-icon" href="/favicon.ico" sizes="16x16 32x32 48x48">'
                   '<link rel="icon" type="image/png" href="/assets/img/fullseye_256.png" sizes="256x256">'
                   '<link rel="apple-touch-icon" href="/apple-touch-icon.png" sizes="180x180">')
ICON_FILES = ("favicon.ico", "assets/img/fullseye_256.png", "apple-touch-icon.png")


def make_iconed_site(tmp_path):
    site, docs = make_themed_site(tmp_path)
    head = THEME_HEAD.replace("</head>", ICON_LINKS_HTML + "</head>")
    for base in (site, docs):
        (base / "view2026" / "index.html").write_text(head, encoding="utf-8")
        for rel in ICON_FILES:
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"icon")
    return site, docs


def test_gate4_checks_icon_links_and_prints_them_in_the_build_sample(tmp_path):
    site, docs = make_iconed_site(tmp_path)
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--summary-md", str(md))))
    assert r.returncode == 0, r.stdout + r.stderr
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["gates"]["gate4_page_wiring"]
    assert rep["wiring_internal_icons"] == 3
    assert rep["build_samples"]["view2026/index.html"]["icon"] == [
        "/favicon.ico", "/assets/img/fullseye_256.png", "/apple-touch-icon.png"]
    assert rep["build_samples"]["index.html"]["icon"] == []
    text = md.read_text(encoding="utf-8")
    assert ("`view2026/index.html` icon: `/favicon.ico`, `/assets/img/fullseye_256.png`, "
            "`/apple-touch-icon.png`") in text
    assert "`index.html` icon: (無し)" in text
    assert "アイコン 3 本" in text


@pytest.mark.parametrize("rel", ICON_FILES)
def test_gate4_fails_when_an_icon_file_is_missing(tmp_path, rel):
    site, docs = make_iconed_site(tmp_path)
    os.remove(site / rel)
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1
    assert "WIRING view2026/index.html icon" in r.stderr and rel in r.stderr
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate4_page_wiring"]
    assert {(m["kind"], m["target"]) for m in rep["wiring_missing"]} == {("icon", rel)}


def test_gate4_counts_only_internal_icons_and_any_icon_rel_word(tmp_path):
    # data: と外のサイトのアイコンは数えない。rel は大文字小文字を区別せず、"shortcut icon" と
    # apple-touch-icon-precomposed も数える。stylesheet は icon の語を含んでもアイコンに数えない。
    site, docs = make_themed_site(tmp_path)
    head = THEME_HEAD.replace("</head>", (
        '<link rel="Shortcut Icon" href="data:image/png;base64,AAAA">'
        '<link rel="icon" href="https://example.com/x.ico">'
        '<link rel="apple-touch-icon-precomposed" href="/touch.png">'
        '<link rel="mask-icon" href="/mask.svg">'
        '</head>'))
    (site / "view2026" / "index.html").write_text(head, encoding="utf-8")
    (site / "touch.png").write_bytes(b"x")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["gates"]["gate4_page_wiring"]
    assert rep["wiring_internal_icons"] == 1  # /touch.png だけ(data: と外は数えない、mask-icon は語が違う)
    assert rep["build_samples"]["view2026/index.html"]["icon"] == [
        "data:image/png;base64,AAAA", "https://example.com/x.ico", "/touch.png"]
    os.remove(site / "touch.png")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert {(m["kind"], m["target"]) for m in rep["wiring_missing"]} == {("icon", "touch.png")}


# ---- 独立レビューの指摘(2026-11-11)----

def _write(base, rel, text="x"):
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_f1_directory_and_extensionless_asset_pages_are_kept_and_checked(tmp_path):
    """href が assets の下のディレクトリ(index.html)・拡張子なし(.html)を指す形。prune が残し、消えたら門 1。"""
    site, docs = make_site(tmp_path)
    for base in (site, docs):
        _write(base, A + "demo/index.html", "<p>demo</p>")
        _write(base, A + "page.html", "<p>page</p>")
    _write(site, "links.html", '<a href="/articles/assets/demo/">d</a><a href="/articles/assets/page">p</a>')
    plan = ps.plan_prune(str(site))
    assert A + "demo/index.html" not in plan["remove"] and A + "page.html" not in plan["remove"]
    lst = tmp_path / "built.txt"
    assert run_cli("snapshot", "--site", str(site), "--out", str(lst)).returncode == 0
    for rel in (A + "demo/index.html", A + "page.html"):
        os.remove(os.path.join(site, *rel.split("/")))
        r = run_cli(*check_args(site, docs, extra=("--built-list", str(lst))))
        assert r.returncode == 1, rel
        assert "links.html" in r.stderr
        _write(site, rel, "<p>back</p>")


def test_f1_unresolvable_asset_reference_fails_gate5_and_is_reported(tmp_path):
    """repo にも無い assets への参照は門 5 で不合格。件数と「ページ → 参照先」が報告に出る。"""
    site, docs = make_site(tmp_path)
    _write(site, "links.html", '<img src="/articles/assets/nowhere.png">')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["ok"] and not rep["gates"]["gate5_no_broken_asset_links"]
    others = [v for k, v in rep["gates"].items() if k != "gate5_no_broken_asset_links"]
    assert len(others) >= 4, others  # 空なら all() が無条件に通る
    assert all(others)  # 門 1 とは二重に数えない
    assert rep["broken_asset_links_count"] == 1
    assert [(b["page"], b["target"]) for b in rep["broken_asset_links"]] == [("links.html", A + "nowhere.png")]
    lst = tmp_path / "built.txt"  # 一覧を渡しても、どこにも無いものは門 5(門 1 ではない)
    assert run_cli("snapshot", "--site", str(site), "--out", str(lst)).returncode == 0
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--built-list", str(lst), "--summary-md", str(md))))
    assert r.returncode == 1
    assert "BROKEN_ASSET links.html -> /articles/assets/nowhere.png" in r.stderr and "MISSING" not in r.stderr
    text = md.read_text(encoding="utf-8")
    assert "門 5" in text and "**落ちた**(1 件、`links.html` → `/articles/assets/nowhere.png`)" in text


def test_f2a_built_list_must_cover_the_site(tmp_path):
    site, docs = make_site(tmp_path)
    lst = tmp_path / "built.txt"
    lst.write_text("index.html\n", encoding="utf-8")  # 無関係な・prune の後に取った一覧
    r = run_cli(*check_args(site, docs, extra=("--built-list", str(lst))))
    assert r.returncode == 2 and "--built-list" in r.stderr


def test_f2b_only_underscore_or_dot_names_may_be_not_built(tmp_path):
    site, docs = make_site(tmp_path)
    _write(docs, A + "plain_missing.md")
    _write(docs, A + "_hidden.md")
    _write(docs, A + ".dot/x.md")
    _write(site, "links.html", '<a href="articles/assets/_hidden.md">h</a><a href="articles/assets/.dot/x.md">d</a>')
    lst = tmp_path / "built.txt"
    assert run_cli("snapshot", "--site", str(site), "--out", str(lst)).returncode == 0
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1, built=set(lst.read_text(encoding="utf-8").splitlines()))
    assert rep["ok"] and rep["not_built_assets_count"] == 2
    _write(site, "links2.html", '<a href="articles/assets/plain_missing.md">p</a>')
    built = set(lst.read_text(encoding="utf-8").splitlines()) | {"links2.html"}
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1, built=built)
    assert not rep["gates"]["gate1_assets_present"]
    assert [m["target"] for m in rep["missing_assets"]] == [A + "plain_missing.md"]


def test_f2c_source_docs_needs_the_assets_floor(tmp_path):
    site, _docs = make_site(tmp_path)
    wrong = tmp_path / "wrong_docs"
    wrong.mkdir()
    _write(wrong, "index.md")
    r = run_cli(*check_args(site, wrong))
    assert r.returncode == 2 and "--source-docs" in r.stderr


def test_f6_size_gate_counts_tar_headers_and_reports_percent(tmp_path):
    site, docs = make_site(tmp_path)
    files = ps.walk_files(str(site))
    total = sum(files.values())
    est = total + len(files) * ps.TAR_HEADER_BYTES
    rep = ps.run_check(str(site), str(docs), est, 1, 1)
    assert rep["gates"]["gate2_size"] and rep["site_bytes_with_tar_headers"] == est
    assert rep["tar_header_estimate_bytes"] == len(files) * 1024
    assert not ps.run_check(str(site), str(docs), est - 1, 1, 1)["gates"]["gate2_size"]
    assert not ps.run_check(str(site), str(docs), total, 1, 1)["gates"]["gate2_size"]  # 中身だけでは足りない
    md = tmp_path / "s.md"
    run_cli(*check_args(site, docs, extra=("--summary-md", str(md))))
    assert "1 GB まで残り" in md.read_text(encoding="utf-8") and " %)" in md.read_text(encoding="utf-8")


def test_f8_www_host_and_extensionless_html_resolution(tmp_path):
    assert ps.strict_resolve("a/b.html", "https://www.furuse.work/articles/assets/x.png") == "articles/assets/x.png"
    assert ps.loose_candidates("a/b.html", "https://www.furuse.work/articles/assets/x.png") >= {"articles/assets/x.png"}
    files = {"page.html": 1, "d/index.html": 1, "f.txt": 1}
    dirs = ps.dirs_of(files)
    assert ps._resolve_file("page", files, dirs) == "page.html"
    assert ps._resolve_file("d", files, dirs) == "d/index.html"
    assert ps._resolve_file("d/", files, dirs) == "d/index.html"
    assert ps._resolve_file("f.txt", files, dirs) == "f.txt"
    assert ps._resolve_file("f.txt/", files, dirs) is None
    assert ps._resolve_file("nope", files, dirs) is None
    assert ps._resolves_in("page", files, dirs)
    site, docs = make_site(tmp_path)
    _write(site, "about.html", "<p>a</p>")
    _write(site, "links.html", '<a href="about">a</a><img src="https://www.furuse.work/articles/assets/abs1.gif">')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert "about" not in {b["target"] for b in rep["broken_internal_links"]}
    os.remove(site / "articles" / "assets" / "abs1.gif")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert "links.html" in {m["page"] for m in rep["missing_assets"]}


def test_workflow_concurrency_is_per_job():
    jobs = _pages_wf()["jobs"]
    assert "concurrency" not in _pages_wf()
    assert jobs["deploy"]["concurrency"] == {"group": "pages", "cancel-in-progress": False}
    b = jobs["build"]["concurrency"]
    assert b["group"].startswith("pages-build-") and "github.ref" in b["group"]
    assert "pull_request" in b["cancel-in-progress"]


# ---- 独立レビュー 2 回目の指摘(2026-11-11、R1〜R4)----

def _prune_keeps_and_check_catches(tmp_path, page, body, target):
    """``page`` の ``body`` が ``target`` を読む形: prune が残し、消したら check(--built-list)が exit 1。"""
    site, docs = make_site(tmp_path)
    for base in (site, docs):
        _write(base, target, "<p>t</p>" if target.endswith(".html") else "T")
        # 門 4 が要るテーマの CSS を付ける(index.html を書き換えても門 4 で落ちないように)。
        # 欄を持つはずのページ(index.html・view2026/index.html)には欄も付ける(門 7 で落ちないように)。
        _write(base, page, '<html><head><link rel="stylesheet" href="/articles/css/site.css">'
               + (ASK_STYLE if page in TOP_PAGES else "") + '</head><body>'
               + body + ask_tail(page) + "</body></html>")
    plan = ps.plan_prune(str(site))
    assert target not in plan["remove"], (page, body)
    lst = tmp_path / "built.txt"
    assert run_cli("snapshot", "--site", str(site), "--out", str(lst)).returncode == 0
    assert run_cli(*check_args(site, docs, extra=("--built-list", str(lst)))).returncode == 0
    os.remove(os.path.join(site, *target.split("/")))
    r = run_cli(*check_args(site, docs, extra=("--built-list", str(lst))))
    assert r.returncode == 1, (page, body, r.stdout[-400:])
    assert "MISSING " + page in r.stderr


def test_r1a_dotdot_over_the_root_is_clamped_like_a_browser(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "index.html", '<img src="../articles/assets/over.png">',
                                   A + "over.png")


def test_r1a_dotdot_over_the_root_from_a_nested_page(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "view2026/index.html",
                                   '<img src="../../../articles/assets/over3.png">', A + "over3.png")


def test_r1b_backslash_is_read_as_slash(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "index.html", '<img src="/articles\\assets\\bs.png">',
                                   A + "bs.png")
    assert ps.strict_resolve("a/b.html", "..\\articles\\assets\\x.png") == "articles/assets/x.png"
    assert ps.strict_resolve("a/b.html", "\\\\example.com\\x.png") is None  # \\host = //host(外)


def test_r1b_backslash_relative_in_prune(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "articles/index.html", '<img src="assets\\rel\\bs2.png">',
                                   A + "rel/bs2.png")


def test_r1b_backslash_in_an_unquoted_attribute(tmp_path):
    """引用符の無い属性の \\(LOOSE_TOKEN は \\ で切るので、\\ を / と読んだ本文から拾う)。"""
    _prune_keeps_and_check_catches(tmp_path, "index.html", '<img src=/articles\\assets\\bs3.png>',
                                   A + "bs3.png")


def test_r1b_backslash_from_a_json_escape(tmp_path):
    """JSON の ``\\u005c``(本文には \\ が無く、json.loads の後の字句にだけ現れる)。"""
    site, _docs = make_site(tmp_path)
    _write(site, A + "j.png")
    _write(site, "data.json", '{"img": "articles\\u005cassets\\u005cj.png"}')
    assert A + "j.png" not in ps.plan_prune(str(site))["remove"]


def test_r1c_meta_refresh_url_is_a_reference(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "index.html",
                                   '<meta http-equiv="refresh" content="0;url=/articles/assets/r.html">',
                                   A + "r.html")
    m = ps.meta_refresh_url
    assert m("0;url=/a/b.html") == "/a/b.html"
    assert m("5; URL='x y.html'") == "x y.html"
    assert m(' 3 , url = "q.html" ') == "q.html"
    assert m("0") is None


def test_r1c_meta_refresh_upper_case_http_equiv(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "index.html",
                                   '<META HTTP-EQUIV="Refresh" CONTENT="1; URL=articles/assets/r2.html">',
                                   A + "r2.html")


def test_r1c_base_href_is_the_origin_of_relative_urls(tmp_path):
    _prune_keeps_and_check_catches(tmp_path, "index.html",
                                   '<base href="/articles/assets/demo2/"><img src="b.png">', A + "demo2/b.png")


def test_r1c_base_href_relative_and_file_shaped(tmp_path):
    # base が相対でファイルの形(dirname が起点)
    _prune_keeps_and_check_catches(tmp_path, "view2026/index.html",
                                   '<base href="../articles/assets/demo3/page.html"><img src="c.png">',
                                   A + "demo3/c.png")


def test_r1c_base_href_itself_is_not_a_reference_and_external_base_leaves_the_site(tmp_path):
    site, docs = make_site(tmp_path)
    _write(site, "b.html", '<base href="/articles/assets/nodir/"><img src="/articles/assets/img_src.png">')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not [b for b in rep["broken_internal_links"] if b["target"].startswith(A + "nodir")]
    assert ps.strict_resolve_in_page("a/b.html", "x.png", "https://example.com/") is None
    assert ps.strict_resolve_in_page("a/b.html", "/articles/assets/x.png", "https://example.com/") == \
        "articles/assets/x.png"
    assert ps.strict_resolve_in_page("a/b.html", "x.png", None) == "a/x.png"
    assert ps.strict_resolve_in_page("a/b.html", "x.png", "/") == "x.png"


def test_r1c_unresolvable_asset_links_are_counted_separately(tmp_path):
    site, docs = make_site(tmp_path)
    before = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    _write(site, "links.html", '<img src="/articles/assets/nowhere.png"><a href="/nope.html">n</a>')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert before["ok"] and before["broken_asset_links_count"] == 0
    assert not rep["ok"] and not rep["gates"]["gate5_no_broken_asset_links"]
    assert rep["broken_asset_links_count"] == 1
    assert rep["broken_internal_links_count"] == before["broken_internal_links_count"] + 2


def test_r2_quotes_close_with_the_same_quote_apostrophe_in_alt_paren(tmp_path):
    site, _docs = make_site(tmp_path)
    _write(site, A + "fig(1).png")
    _write(site, "p.html", '<img alt="Fullseye\'s demo" src="/articles/assets/fig(1).png">')
    assert A + "fig(1).png" not in ps.plan_prune(str(site))["remove"]


def test_r2_quotes_close_with_the_same_quote_apostrophe_in_alt_space(tmp_path):
    site, _docs = make_site(tmp_path)
    _write(site, A + "my shot.png")
    _write(site, "p.html", '<img alt="it\'s" src="/articles/assets/my shot.png">')
    assert A + "my shot.png" not in ps.plan_prune(str(site))["remove"]
    # 逆向き(一重の中に ")
    _write(site, A + "your shot.png")
    _write(site, "q.html", "<img title='a \"b\" c' src='/articles/assets/your shot.png'>")
    assert A + "your shot.png" not in ps.plan_prune(str(site))["remove"]


@pytest.mark.parametrize("shape", ["same", "docs_inside_site", "site_inside_docs"])
def test_r3_source_docs_must_not_be_the_site_or_nested(tmp_path, shape):
    site, docs = make_site(tmp_path)
    if shape == "same":
        d, s = site, site
    elif shape == "docs_inside_site":
        # docs の中身を丸ごと site/docs に写す(docs の assets の床では止まらず、入れ子の検めだけが止める)
        import shutil
        d, s = site / "docs", site
        shutil.copytree(docs, d)
    else:
        d, s = docs, docs / "view2026"
    r = run_cli(*check_args(s, d))
    assert r.returncode == 2 and "片方がもう片方の中" in r.stderr, (shape, r.stderr[-300:])


def test_r3_siblings_are_fine(tmp_path):
    site, docs = make_site(tmp_path)
    assert run_cli(*check_args(site, docs)).returncode == 0


def test_r4_m11_source_docs_floor_is_the_assets_floor_not_one(tmp_path):
    """docs の assets が 1 本以上・床未満でも exit 2(床を 1 にする変異 M11 を殺す)。"""
    site, _docs = make_site(tmp_path)
    few = tmp_path / "few_docs"
    for i in range(3):
        _write(few, A + f"f{i}.png")
    r = run_cli(*check_args(site, few, min_kept=4))
    assert r.returncode == 2 and "--source-docs" in r.stderr
    ps.run_check(str(site), str(few), 10**9, 1, 3)  # ちょうど床なら docs の床では止めない


def test_r4_m14_relative_trailing_slash_stays_a_directory(tmp_path):
    assert ps.strict_resolve("articles/index.html", "assets/demo/") == "articles/assets/demo/"
    site, docs = make_site(tmp_path)
    _write(docs, A + "demo/index.html", "<p>d</p>")
    _write(site, A + "demo.html", "<p>other</p>")  # 末尾 / を落とすと、こちらに解けてしまう
    _write(docs, A + "demo.html", "<p>other</p>")
    _write(site, "articles/links.html", '<a href="assets/demo/">d</a>')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["ok"] and A + "demo/" in {m["target"] for m in rep["missing_assets"]}


def test_r4_m17_protocol_relative_www_host_is_this_site(tmp_path):
    u = "//www.furuse.work/articles/assets/x.png"
    assert ps.strict_resolve("a/b.html", u) == "articles/assets/x.png"
    assert "articles/assets/x.png" in ps.loose_candidates("a/b.html", u)


def test_r4_m18_read_list_refuses_an_empty_list_itself(tmp_path):
    p = tmp_path / "empty.txt"
    p.write_text("\n \n\n", encoding="utf-8")
    with pytest.raises(ps.SiteError, match="一覧が空"):
        ps.read_list(str(p))


# ---- 独立レビュー 3 回目の指摘(2026-11-11、生き残った変異を殺す)----

def test_x07_only_the_first_base_href_counts(tmp_path):
    """base が 2 つあるページ: 最初の ``<base href>`` が効く(後の base で解くと欠けを見落とす)。"""
    _prune_keeps_and_check_catches(
        tmp_path, "index.html",
        '<base href="/articles/assets/b1/"><base href="/articles/assets/b2/"><img src="x.png">',
        A + "b1/x.png")


def test_x12_source_docs_through_a_symlink_to_the_site_is_refused(tmp_path):
    """``--site`` が docs を指す symlink でも、realpath で同じと見て止める(両側を realpath で解く)。"""
    site, _docs = make_site(tmp_path)
    link = tmp_path / "docs_link"
    try:
        os.symlink(str(site), str(link), target_is_directory=True)
    except (OSError, NotImplementedError) as e:  # Windows で開発者モード・権限が無いと作れない(CI の Linux では走る)
        pytest.skip(f"symlink を作れない: {e}")
    r = run_cli(*check_args(link, site))  # site 側を symlink にする(docs 側だけ realpath でも見落とさない)
    assert r.returncode == 2 and "片方がもう片方の中" in r.stderr, r.stderr[-300:]


def test_x15_gate4_resolves_stylesheet_and_script_under_the_base(tmp_path):
    """門 4 も ``<base href>`` の下で解く: base の下に無く、ページの隣にだけある CSS・JS は欠け。"""
    site = tmp_path / "_site"
    _write(site, "p/index.html", '<html><head><base href="/x/"><link rel="stylesheet" href="s.css">'
           '<script src="a.js"></script></head><body></body></html>')
    _write(site, "p/s.css", "a{}")
    _write(site, "p/a.js", "1")
    rep = ps.page_wiring(str(site), ps.walk_files(str(site)))
    assert {(m["kind"], m["target"]) for m in rep["wiring_missing"]} == {("stylesheet", "x/s.css"), ("script", "x/a.js")}
    assert not rep["ok"]


def test_x03_loose_base_srcs_returns_both_directory_and_file_shapes():
    """base の行き先はディレクトリ(``X/_``)とファイル(``X``)の両方の形で返す。

    挙動では片方を外しても等価の見込み(loose_candidates がどの候補にも ``/index.html`` を足すため)。
    両方の形を返す約束そのものをここで検める。
    """
    srcs = ps._loose_base_srcs("index.html", '<base href="/articles/assets/d/">')
    assert "_" in srcs and A + "d/_" in srcs and A + "d" in srcs


def test_x16_escaped_slash_outside_quotes_is_read_as_slash(tmp_path):
    r"""JS のテンプレート文字列の ``\/``(引用符の外)。``\/`` → ``/`` と読む(``//`` と読むと別ホストになり消える)。"""
    site, _docs = make_site(tmp_path)
    _write(site, A + "t.png")
    _write(site, "a.js", "var u = `\\/articles\\/assets\\/t.png`;")
    assert A + "t.png" not in ps.plan_prune(str(site))["remove"]


def test_x18_double_slash_after_the_host_is_kept_by_prune(tmp_path):
    """``https://furuse.work//articles/…``: prune は // をまとめた形も候補にして残す(迷ったら残す)。"""
    site, _docs = make_site(tmp_path)
    _write(site, A + "dd.png")
    _write(site, "dd.html", '<img src="https://furuse.work//articles/assets/dd.png">')
    assert A + "dd.png" not in ps.plan_prune(str(site))["remove"]
    # _norm の約束: // で始まるもの(別のホスト)は None
    assert ps._norm("//articles/assets/dd.png") is None
    assert ps._norm("/articles/assets/dd.png") == A + "dd.png"


# ---- 門 7(相談の欄がどのページに入るか。2026-11-30 の公開前レビューの指摘 4)----
# 共通レイアウト(docs/_layouts/default.html)と head-custom.html の Liquid は手元で実行できない。組んだ _site で、
# 欄がトップページ 6 本(その言語の見出し・head の様式つき)と ViEW の 16 ページにちょうど 1 個ずつ在り、ほかの
# ページに無いことを見る。模擬の _site は make_site(欄つき。部品は上の「門 7 の模擬の部品」)。

REAL_DOCS = os.path.join(ROOT, "docs")


def _gate7(site, docs):
    """門 7 だけを回す(run_check と同じ渡し方)。"""
    return ps.ask_placement(str(site), ps.walk_files(str(site)), str(docs), ps.walk_files(str(docs)))


def _ask_problems(rep):
    """門 7 に引っかかったものを {ページ: [理由, …]} にする。"""
    out = {}
    for m in rep["ask_problems"]:
        out.setdefault(m["page"], []).append(m["problem"])
    return out


def test_gate7_page_lists_match_the_written_out_22_pages_and_the_real_docs():
    """道具の持つページの一覧 = ここに書き下した 6 + 16 ページ = 作業木の docs で欄を持つ原稿(docs の側から数える)。"""
    assert ps.ASK_TOP_PAGES == TOP_PAGES and len(TOP_PAGES) == 6
    assert sorted(ps.ASK_VIEW_PAGES) == sorted(VIEW_PAGES)
    assert len(ps.ASK_VIEW_PAGES) == len(set(ps.ASK_VIEW_PAGES)) == 16
    assert not set(ps.ASK_TOP_PAGES) & set(ps.ASK_VIEW_PAGES)
    # トップページ = docs の根の README.*(レイアウトは経路が README. で始まるページに差し込む)。
    # README.md は front matter の permalink: / で index.html に出る。
    tops = {}
    for name in sorted(os.listdir(REAL_DOCS)):
        if name.startswith("README.") and name.endswith((".md", ".html")):
            lang = name[len("README."):].rsplit(".", 1)[0] if name.count(".") >= 2 else ""
            tops["README.%s.html" % lang if lang else "index.html"] = lang or "ja"
    assert tops == ps.ASK_TOP_PAGES
    with open(os.path.join(REAL_DOCS, "README.md"), encoding="utf-8") as f:
        assert "\npermalink: /\n" in f.read(600).replace("\r\n", "\n")
    # ViEW のページ = 欄を本文に自分で持つ原稿(docs の md・html を全部読む。_includes は差し込む側なので除く)
    holders = set()
    n_read = 0
    for dirpath, dirnames, filenames in os.walk(REAL_DOCS):
        dirnames[:] = [d for d in dirnames if d not in ("_includes", "_layouts")]
        for fn in filenames:
            if fn.lower().endswith((".md", ".html", ".htm")):
                n_read += 1
                with open(os.path.join(dirpath, fn), "rb") as f:
                    if b'<details class="vask" id="vask"' in f.read():
                        rel = os.path.relpath(os.path.join(dirpath, fn), REAL_DOCS).replace(os.sep, "/")
                        holders.add(os.path.splitext(rel)[0] + ".html")
    assert n_read >= 2000, n_read  # 読む範囲が黙って縮まない(2026-11-30 の実測 4,519 本)
    assert holders == set(ps.ASK_VIEW_PAGES)


def test_gate7_passes_on_the_mock_site_and_reports_the_counts(tmp_path):
    site, docs = make_site(tmp_path)
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["gates"]["gate7_ask_placement"] and rep["ok"]
    assert (rep["ask_top_pages_found"], rep["ask_view_pages_found"], rep["ask_boxes"]) == (6, 16, 22)
    assert rep["ask_problems"] == [] and rep["ask_problems_count"] == 0 and rep["ask_stray_pages_count"] == 0
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--summary-md", str(md))))
    assert r.returncode == 0, r.stdout + r.stderr
    text = md.read_text(encoding="utf-8")
    assert "- 門 7 相談の欄がトップページ 6 本" in text and "ViEW の 16 ページにちょうど 1 個ずつ" in text
    assert "サイトに在るトップページ 6/6・ViEW 16/16、欄 22 個" in text
    assert "門 7 に引っかかったもの" not in text and "ASK " not in r.stderr


def test_gate7_reader_counts_only_the_box_element_and_reads_its_heading():
    assert ps.read_ask(top_page("tw")) == ([(ASK_H["tw"],) * 3], True)
    # ViEW のページ: 欄は 1 個、様式は本文に在るので head の様式には数えない
    assert ps.read_ask(view_page("fr")) == ([(ASK_H["fr"],) * 3], False)
    # 属性の順・引用符・ほかの class の語が違っても同じ欄
    assert len(ps.read_ask("<details id='vask' data-x=\"1\" class=\"a vask b\"><summary>?</summary></details>")[0]) == 1
    # 欄でないもの: id だけ・class だけ・別の要素・class の語が違う・id が違う・スクリプトや注釈や地の文の中の文字
    not_boxes = ('<details id="vask"></details><details class="vask"></details><div class="vask" id="vask"></div>'
                 '<details class="vask-p" id="vask"></details><details class="vask" id="vask2"></details>'
                 '<script>var s = \'<details class="vask" id="vask">\'; document.getElementById("vask");</script>'
                 '<!-- <details class="vask" id="vask"> --><pre>&lt;details class="vask" id="vask"&gt;</pre>')
    assert ps.read_ask(not_boxes) == ([], False)
    assert len(ps.read_ask(not_boxes + ask_box("ja") + ask_box("en"))[0]) == 2
    # 見出し = 欄の中の最初の summary と最初の <p><b>。欄の中の別の <details> が閉じても、欄はまだ続く
    nested = ('<details class="vask" id="vask"><details><summary title="x" aria-label="y">inner</summary></details>'
              '<p>lead <b>not a heading</b></p><p>\n<b>H &amp; h</b></p><p><b>second</b></p></details>'
              '<p><b>outside</b></p>')
    assert ps.read_ask(nested)[0] == [("x", "y", "H & h")]
    assert ps.read_ask('<p><b>before</b></p><details class="vask" id="vask"><summary>?</summary></details>'
                       '<p><b>after</b></p>')[0] == [("", "", "")]
    # 欄の様式: head の中の <style> の本文だけを見る
    assert ps.read_ask("<html><head><style>a{}</style><style>\n.vask{x:1}</style></head><body></body></html>")[1]
    assert not ps.read_ask("<html><head><style>.vq{x:1}</style></head><body><style>.vask{x:1}</style></body></html>")[1]
    assert not ps.read_ask("<html><head><meta name=\"x\" content=\".vask{\"><!-- <style>.vask{}</style> --></head>"
                           "<body></body></html>")[1]


def test_gate7_reads_the_headings_of_the_six_real_includes():
    """作業木の実物の docs/_includes/ask/<lang>.html 6 本から、道具の読み方で見出しが取れる(模擬だけにしない)。"""
    inc = os.path.join(REAL_DOCS, "_includes")
    src_files = {"_includes/" + rel: size for rel, size in ps.walk_files(inc).items()}
    want, problems = ps.ask_source_headings(REAL_DOCS, src_files)
    assert problems == []
    assert sorted(want) == sorted(TOP_PAGES.values()) and len(want) == 6
    assert len(set(want.values())) == 6  # 言語ごとに違う(zh と tw も)
    for lang in ("ja", "en", "zh", "tw", "ko", "de"):
        with open(os.path.join(inc, "ask", lang + ".html"), encoding="utf-8") as f:
            raw = f.read()
        assert raw.count('<details class="vask" id="vask"') == 1, lang
        # 別の読み方(正規表現)で読んだ見出しと一致し、どれも空でない
        m_s = re.search(r'<summary title="([^"]+)" aria-label="([^"]+)">', raw)
        m_h = re.search(r"<p><b>([^<]+)</b></p>", raw)
        assert m_s and m_h, lang
        assert want[lang] == tuple(html.unescape(s).strip() for s in (*m_s.groups(), m_h.group(1))), lang
        assert "" not in want[lang], lang


def _strip_raw(text):
    """Liquid の raw の印を外す(Jekyll が差し込むときにすること)。"""
    return text.replace("{% raw %}", "").replace("{% endraw %}", "")


def make_site_from_real_includes(root, swap=None):
    """トップページ 6 本を、作業木の実物の欄(_includes/ask/<lang>.html)と様式(ask/head.html)で組んだ模擬。

    共通レイアウトが差し込む形(様式は head、欄は本文の終わり)。docs の写しも実物。
    ``swap`` = {ページの言語: 代わりに差し込む欄の言語}(レイアウトの言語の分岐が壊れた形)。
    """
    site, docs = make_site(root)
    real = os.path.join(REAL_DOCS, "_includes", "ask")

    def read(name):
        with open(os.path.join(real, name), encoding="utf-8") as f:
            return f.read()

    head = _strip_raw(read("head.html"))
    for rel, lang in TOP_PAGES.items():
        _write(docs, "_includes/ask/%s.html" % lang, read(lang + ".html"))
        used = (swap or {}).get(lang, lang)
        _write(site, rel, '<!DOCTYPE html><html lang="x"><head><meta charset="UTF-8"><title>T</title>'
               '<link rel="stylesheet" href="/articles/css/site.css">' + head + '</head><body>'
               '<div class="container-lg px-3 my-5 markdown-body">top</div>' + _strip_raw(read(used + ".html"))
               + "</body></html>")
    return site, docs


def test_gate7_passes_with_the_real_includes_and_fails_when_zh_and_tw_are_swapped(tmp_path):
    site, docs = make_site_from_real_includes(tmp_path / "ok")
    rep = _gate7(site, docs)
    assert rep["ok"] and rep["ask_problems"] == [], rep["ask_problems"]
    assert (rep["ask_top_pages_found"], rep["ask_view_pages_found"], rep["ask_boxes"]) == (6, 16, 22)
    site, docs = make_site_from_real_includes(tmp_path / "swapped", swap={"zh": "tw", "tw": "zh"})
    rep = _gate7(site, docs)
    probs = _ask_problems(rep)
    assert not rep["ok"] and sorted(probs) == ["README.tw.html", "README.zh.html"]
    assert "欄の見出しが tw の物でない" in probs["README.tw.html"][0] and "(= zh の見出し)" in probs["README.tw.html"][0]
    assert "欄の見出しが zh の物でない" in probs["README.zh.html"][0] and "(= tw の見出し)" in probs["README.zh.html"][0]


def test_gate7_fails_when_the_tw_page_carries_the_zh_box(tmp_path):
    """レイアウトの言語の分岐が壊れて、tw のトップページに zh の欄が出た形。失敗の文にページの名前が出る。"""
    site, docs = make_site(tmp_path)
    _write(site, "README.tw.html", top_page("zh"))
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate7_ask_placement"] and not rep["ok"]
    others = [v for k, v in rep["gates"].items() if k != "gate7_ask_placement"]
    assert len(others) >= 6, others  # 空なら all() が無条件に通る
    assert all(others)  # ほかの門には見えない(門 7 の役目)
    problem = ("欄の見出しが tw の物でない: 「向 AI 咨询」(= zh の見出し)。"
               "_includes/ask/tw.html の見出しは「向 AI 諮詢」")
    assert rep["ask_problems"] == [{"page": "README.tw.html", "problem": problem}] and rep["ask_problems_count"] == 1
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--summary-md", str(md))))
    assert r.returncode == 1
    assert "ASK README.tw.html: " + problem in r.stderr
    text = md.read_text(encoding="utf-8")
    assert "ほかのページに 0 個(head の様式もトップページだけ): **落ちた**" in text and "引っかかったもの 1 件" in text
    assert "### 門 7 に引っかかったもの" in text and "- `README.tw.html`: " + problem in text


def test_gate7_fails_when_every_top_page_carries_the_ja_box(tmp_path):
    """言語の分岐が効かず、全言語のトップページに ja の欄が出た形。"""
    site, docs = make_site(tmp_path)
    for page in ("README.en.html", "README.zh.html", "README.tw.html", "README.ko.html", "README.de.html"):
        _write(site, page, top_page("ja"))
    rep = _gate7(site, docs)
    probs = _ask_problems(rep)
    assert not rep["ok"] and rep["ask_problems_count"] == 5
    assert sorted(probs) == ["README.de.html", "README.en.html", "README.ko.html", "README.tw.html", "README.zh.html"]
    assert probs["README.de.html"] == ["欄の見出しが de の物でない: 「AI に相談する」(= ja の見出し)。"
                                       "_includes/ask/de.html の見出しは「Eine KI fragen」"]


@pytest.mark.parametrize("old, new", [
    ('<summary title="Ask an AI"', '<summary title="Ask an Al"'),
    (' aria-label="Ask an AI">', ' aria-label="向 AI 咨询">'),
    ("<p><b>Ask an AI</b></p>", "<p><b>Ask AI</b></p>"),
], ids=["summary_title", "summary_aria_label", "p_b_text"])
def test_gate7_compares_each_part_of_the_heading(tmp_path, old, new):
    site, docs = make_site(tmp_path)
    page = top_page("en")
    assert page.count(old) == 1
    _write(site, "README.en.html", page.replace(old, new))
    rep = _gate7(site, docs)
    assert not rep["ok"] and list(_ask_problems(rep)) == ["README.en.html"]
    assert rep["ask_problems"][0]["problem"].startswith("欄の見出しが en の物でない: ")


def test_gate7_fails_when_the_layout_puts_the_box_on_every_page(tmp_path):
    """レイアウトの条件が外れて全ページに差し込まれた形: ViEW のページは 2 個、欄を持たないはずのページは 1 個。"""
    site, docs = make_site(tmp_path)
    others = ["view2026/ja/page.html", "404.html", "GETTING_STARTED.html"]
    _write(site, "404.html", "<html><head></head><body>404</body></html>")
    _write(site, "GETTING_STARTED.html", "<html><head></head><body>start</body></html>")
    for page in [*VIEW_PAGES, *others]:  # トップページは元からレイアウトが差し込むので 1 個のまま
        p = site.joinpath(*page.split("/"))
        text = p.read_text(encoding="utf-8")
        assert text.count("</body>") == 1, page
        p.write_text(text.replace("</body>", ask_box("ja") + "</body>"), encoding="utf-8")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate7_ask_placement"] and not rep["ok"]
    probs = _ask_problems(rep)
    assert sorted(probs) == sorted([*VIEW_PAGES, *others]) and len(probs) == 19
    assert probs["view2026/more.html"] == ["欄が 2 個(ViEW のページにはちょうど 1 個)"]
    assert probs["view2026/fr/index.html"] == ["欄が 2 個(ViEW のページにはちょうど 1 個)"]
    assert probs["GETTING_STARTED.html"] == ["欄が 1 個(欄を持たないはずのページ)"]
    assert probs["view2026/ja/page.html"] == ["欄が 1 個(欄を持たないはずのページ)"]
    assert rep["ask_stray_pages_count"] == 3 and rep["ask_boxes"] == 6 + 32 + 3


def test_gate7_fails_when_the_ask_style_is_put_in_the_head_of_every_page(tmp_path):
    """head-custom.html の条件が外れて、欄の様式(body の余白など)が全ページの head に入った形。"""
    site, docs = make_site(tmp_path)
    others = ["view2026/ja/page.html", "404.html"]
    _write(site, "404.html", "<html><head></head><body>404</body></html>")
    _write(site, "view2026/ja/page.html", "<html><head></head><body>page</body></html>")
    for page in [*VIEW_PAGES, *others]:  # トップページの head には元から在る
        p = site.joinpath(*page.split("/"))
        text = p.read_text(encoding="utf-8")
        assert text.count("</head>") == 1, page
        p.write_text(text.replace("</head>", ASK_STYLE + "</head>"), encoding="utf-8")
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert not rep["gates"]["gate7_ask_placement"] and not rep["ok"]
    probs = _ask_problems(rep)
    problem = "<head> の中に欄の様式(.vask{ を含む <style>)が在る(head に入るのはトップページだけ)"
    assert sorted(probs) == sorted([*VIEW_PAGES, *others]) and len(probs) == 18
    assert probs["view2026/index.html"] == [problem] and probs["view2026/hi/more.html"] == [problem]
    assert probs["404.html"] == [problem] and probs["view2026/ja/page.html"] == [problem]
    assert rep["ask_stray_pages_count"] == 0 and rep["ask_boxes"] == 22  # 欄の数は正しいまま


@pytest.mark.parametrize("page, text, problem", [
    ("index.html", top_page("ja", boxes=0), "欄が 0 個(トップページにはちょうど 1 個)"),
    ("README.de.html", top_page("de", boxes=2), "欄が 2 個(トップページにはちょうど 1 個)"),
    ("view2026/hi/index.html", view_page("hi", boxes=0), "欄が 0 個(ViEW のページにはちょうど 1 個)"),
    ("view2026/en/more.html", view_page("en", boxes=2), "欄が 2 個(ViEW のページにはちょうど 1 個)"),
    ("view2026/about.html", view_page("ja"), "欄が 1 個(欄を持たないはずのページ)"),
], ids=["top_page_has_none", "top_page_has_two", "view_page_has_none", "view_page_has_two", "other_page_has_one"])
def test_gate7_fails_on_a_wrong_number_of_boxes(tmp_path, page, text, problem):
    site, docs = make_site(tmp_path)
    _write(site, page, text)
    rep = _gate7(site, docs)
    assert not rep["ok"]
    assert _ask_problems(rep) == {page: [problem]}
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1 and "ASK %s: %s" % (page, problem) in r.stderr


@pytest.mark.parametrize("style, body_style", [
    ("", ""), ("", ASK_STYLE), ("<style>.vq{width:20px}\n.vask-p{position:absolute}</style>", ""),
], ids=["no_style", "style_only_in_body", "another_style_in_head"])
def test_gate7_fails_when_a_top_page_head_lacks_the_ask_style(tmp_path, style, body_style):
    """head-custom.html が様式(ask/head.html)を差し込まなかった形。欄は在るが、右下に固定されず本文の後ろに出る。"""
    site, docs = make_site(tmp_path)
    page = top_page("ko", style=style)
    assert page.count("<body>") == 1
    _write(site, "README.ko.html", page.replace("<body>", "<body>" + body_style))
    rep = _gate7(site, docs)
    problem = "<head> の中に欄の様式(.vask{ を含む <style>)が無い"
    assert not rep["ok"]
    assert _ask_problems(rep) == {"README.ko.html": [problem]}
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1 and "ASK README.ko.html: " + problem in r.stderr


def test_gate7_fails_when_any_of_the_22_pages_is_missing_from_the_site(tmp_path):
    """範囲が黙って縮まない: 欄を持つはずのページが 1 枚でも無ければ落ちる(無いページを 0 個で通さない)。"""
    site, docs = make_site(tmp_path)
    pages = [*TOP_PAGES, *VIEW_PAGES]
    assert len(pages) == len(set(pages)) == 22
    n = 0
    for page in pages:
        p = site.joinpath(*page.split("/"))
        text = p.read_text(encoding="utf-8")
        p.unlink()
        rep = _gate7(site, docs)
        assert not rep["ok"], page
        assert _ask_problems(rep) == {page: ["サイトに無い(欄を持つはずのページ)"]}, page
        assert rep["ask_top_pages_found"] + rep["ask_view_pages_found"] == 21, page
        p.write_text(text, encoding="utf-8")
        n += 1
    assert n == 22
    assert _gate7(site, docs)["ok"]  # 戻せば通る
    (site / "README.ko.html").unlink()
    (site / "view2026" / "fr" / "more.html").unlink()
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1
    assert "ASK README.ko.html: サイトに無い(欄を持つはずのページ)" in r.stderr
    assert "ASK view2026/fr/more.html: サイトに無い(欄を持つはずのページ)" in r.stderr


@pytest.mark.parametrize("include", [
    None,
    "{% raw %}\n<p><b>no box</b></p>\n{% endraw %}\n",
    ask_include("tw").replace("<p><b>" + ASK_H["tw"] + "</b></p>", "<p><b> </b></p>"),
    ask_include("tw").replace(' aria-label="' + ASK_H["tw"] + '"', ""),
    ask_include("tw").replace(' title="' + ASK_H["tw"] + '"', ' title=""'),
    "{% raw %}\n" + ask_box("tw") * 2 + "\n{% endraw %}\n",
], ids=["missing_file", "no_box", "empty_p_b", "no_aria_label", "empty_title", "two_boxes"])
def test_gate7_fails_when_a_heading_cannot_be_read_from_an_include(tmp_path, include):
    """欄の正本の写し(docs/_includes/ask/<lang>.html)が読めない・見出しが取れないなら、ページを見る前に落ちる。"""
    site, docs = make_site(tmp_path)
    inc = docs / "_includes" / "ask" / "tw.html"
    assert include is None or include != ask_include("tw")
    if include is None:
        inc.unlink()
    else:
        inc.write_text(include, encoding="utf-8")
    rep = _gate7(site, docs)
    assert not rep["ok"]
    assert list(_ask_problems(rep)) == ["_includes/ask/tw.html"]
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1 and "ASK _includes/ask/tw.html: " in r.stderr


def test_gate7_does_not_pass_on_empty_headings_that_match_each_other(tmp_path):
    """写しとページの両方から見出しが消えた形(空の見出しどうしの一致)を通さない。"""
    site, docs = make_site(tmp_path)
    bare = '<details class="vask" id="vask"><summary>?</summary><div class="vask-p"><p>x</p></div></details>'
    assert ps.read_ask(bare)[0] == [("", "", "")]
    (docs / "_includes" / "ask" / "de.html").write_text("{% raw %}\n" + bare + "\n{% endraw %}\n", encoding="utf-8")
    page = top_page("de")
    assert page.count(ask_box("de")) == 1
    _write(site, "README.de.html", page.replace(ask_box("de"), bare))
    rep = _gate7(site, docs)
    assert not rep["ok"] and list(_ask_problems(rep)) == ["_includes/ask/de.html"]


def test_gate7_fails_when_two_languages_share_a_heading(tmp_path):
    """zh と tw の写しが同じ見出しなら、取り違えても見分けられないので落とす(ページの側が同じ文で揃っていても)。"""
    site, docs = make_site(tmp_path)
    (docs / "_includes" / "ask" / "tw.html").write_text(ask_include("zh"), encoding="utf-8")
    _write(site, "README.tw.html", top_page("zh"))
    rep = _gate7(site, docs)
    assert not rep["ok"]
    assert _ask_problems(rep) == {"_includes/ask/tw.html": [
        "見出し「向 AI 咨询」が zh の物と同じ(言語を取り違えても見分けられない)"]}


def test_gate7_lists_the_22_pages_first_and_caps_what_it_prints(tmp_path):
    """全ページに欄が入ると数千件になる: 件数は全部数え、載せるのは上限まで。欄を持つはずのページの分を先に並べる。"""
    site, docs = make_site(tmp_path)
    for i in range(205):  # 根の直下で、名前の順ではトップページより前に来る
        _write(site, "0stray_%03d.html" % i, "<html><head></head><body>" + ask_box("ja") + "</body></html>")
    _write(site, "README.zh.html", top_page("tw"))
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["ask_problems_count"] == 206 and rep["ask_stray_pages_count"] == 205
    assert len(rep["ask_problems"]) == ps.ASK_PROBLEMS_SHOWN == 200
    assert rep["ask_problems"][0]["page"] == "README.zh.html"
    rep["seconds"] = 0.0
    text = ps.check_summary(rep)
    assert "引っかかったもの 206 件" in text and "- …ほか 106 件" in text
    r = run_cli(*check_args(site, docs))
    assert r.returncode == 1
    ask_lines = [ln for ln in r.stderr.splitlines() if ln.startswith("ASK ")]
    assert len(ask_lines) == 201 and ask_lines[0].startswith("ASK README.zh.html: ") and ask_lines[-1] == "ASK …ほか 6 件"


# ---- 門 7 の続き: ops/ の下のページ(op の索引・op のヘルプ・ガイド)が読み込む欄のスクリプトと様式(2026-11-30) ----
# 作者: 「オペレータを探すの各INDEXのページにも「?」がほしいな」「operatorのhelpのページにもそれぞれ「?」があると尚よい」
# 「ガイドのページにも「?」があるほうが便利だよね」。約 4,000 ページあるので欄は埋め込まず、ページは共通のスクリプト
# assets/ask/<lang>.js と様式 assets/ask/ask.css を読み込む(スクリプトが欄を足す)。どのページが・どの言語の物を
# 読み込むかは共通レイアウトの Liquid が決めるので、組んだ _site で見る。

OPS_PAGES = {
    "ops/INDEX.html": "ja", "ops/INDEX.en.html": "en", "ops/INDEX.zh.html": "zh", "ops/INDEX.tw.html": "tw",
    "ops/INDEX.ko.html": "ko", "ops/INDEX.de.html": "de", "ops/INDEX.hi.html": "hi",
    "ops/2d/INDEX.html": "ja", "ops/2d/arithmetic/abs_image.html": "ja",
    "ops/2d/guides/colorimetry.en.html": "en", "ops/2d/guides/colorimetry.zh.html": "zh",
}
ASK_LINK = '<link rel="stylesheet" href="/assets/ask/ask.css?v=abc123">'
ASK_LOADS = "欄のスクリプトか様式(assets/ask/)を読み込んでいる(読み込むのは ops/ の下のページだけ)"


def ask_script(lang):
    return '<script src="/assets/ask/%s.js?v=abc123" defer></script>' % lang


def ops_page(lang, scripts=None, css_head=1, css_body=0, tail=""):
    """共通レイアウトが組んだ ops/ の下のページの模擬(head に様式の読み込み、本文の終わりに欄のスクリプトの読み込み)。"""
    scripts = [lang] if scripts is None else scripts
    return ('<!DOCTYPE html><html><head><meta charset="UTF-8"><title>O</title>' + ASK_LINK * css_head + '</head><body>'
            '<div class="markdown-body">op</div>' + ASK_LINK * css_body + "".join(ask_script(s) for s in scripts) + tail
            + '<script src="https://cdnjs.cloudflare.com/ajax/libs/anchor-js/4.1.0/anchor.min.js"></script></body></html>')


def add_ops(site, docs, pages=None):
    """模擬のサイトに ops/ の下のページ(と、docs の側にそのもとの md)と、読み込む 8 本のファイルを足す。"""
    for rel, lang in (OPS_PAGES if pages is None else pages).items():
        _write(site, rel, ops_page(lang))
        _write(docs, rel[:-len(".html")] + ".md", "# op\n")
    for name in ("ask.css", *(lang + ".js" for lang in ps.ASK_OPS_LANGS)):
        for base in (site, docs):
            _write(base, "assets/ask/" + name, "/* %s */\n" % name)
    return site, docs


def test_gate7_ops_passes_and_reports_the_counts(tmp_path):
    site, docs = add_ops(*make_site(tmp_path))
    assert set(OPS_PAGES.values()) == set(ps.ASK_OPS_LANGS) and len(ps.ASK_OPS_LANGS) == 7 and len(OPS_PAGES) == 11
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1)
    assert rep["gates"]["gate7_ask_placement"] and rep["ok"], rep["ask_problems"]
    assert (rep["ask_ops_pages_found"], rep["ask_ops_sources"]) == (11, 11)
    assert (rep["ask_top_pages_found"], rep["ask_view_pages_found"], rep["ask_boxes"]) == (6, 16, 22)
    md = tmp_path / "s.md"
    r = run_cli(*check_args(site, docs, extra=("--summary-md", str(md))))
    assert r.returncode == 0, r.stdout + r.stderr
    text = md.read_text(encoding="utf-8")
    assert "- 門 7(続き)ops/ の下のページ" in text and "ops/ の下の html 11 ページ、docs の md 11 本" in text
    # ops/ の下のページが無い模擬(make_site)では 0 と 0(読み込む物も求めない)
    site0, docs0 = make_site(tmp_path / "none")
    rep0 = _gate7(site0, docs0)
    assert rep0["ok"] and (rep0["ask_ops_pages_found"], rep0["ask_ops_sources"]) == (0, 0)


def test_gate7_ops_language_follows_the_name_like_the_layout():
    assert ps.ASK_OPS_DIR == "ops/" and ps.ASK_OPS_LANGS == ("ja", "en", "zh", "tw", "ko", "de", "hi")
    for rel, lang in OPS_PAGES.items():
        assert ps.ask_ops_lang(rel) == lang, rel
    assert ps.ask_ops_lang("ops/2d/edges/sobel.html") == "ja" and ps.ask_ops_lang("ops/SAMPLES.html") == "ja"
    assert ps.ask_ops_lang("ops/optics/guides/mv_cameras.en.html") == "en"
    # 共通レイアウトの言語の分岐(経路に .<lang>. を含むか)と同じ並び
    with open(os.path.join(REAL_DOCS, "_layouts", "default.html"), encoding="utf-8") as f:
        block = f.read().split("{% if ask_ops == 'ops/' %}", 1)[1].split("<script src=", 1)[0]
    order = re.findall(r"page\.path contains '\.([a-z]+)\.' %\}\{% assign ask_lang = '([a-z]+)' %\}", block)
    assert order == [(lang, lang) for lang in ps.ASK_OPS_LANGS[1:]] and "{% assign ask_lang = 'ja' %}" in block


def test_gate7_ops_reader_reads_the_script_and_the_stylesheet_loads():
    p = ps.read_ask_page(ops_page("en"))
    assert (p.scripts, p.css_head, p.css_body, p.headings(), p.head_style) == (["en"], 1, 0, [], False)
    assert ps.read_ask(ops_page("ja")) == ([], False)
    # 相対の参照・引数・断片・属性の順が違っても同じ物。head の外の様式は別に数える
    p = ps.read_ask_page('<html><head><link href="../../assets/ask/ask.css#x" rel="preload stylesheet"></head><body>'
                         '<script defer src="../../assets/ask/zh.js?v=1#y"></script>'
                         '<link rel="stylesheet" href="assets/ask/ask.css"></body></html>')
    assert (p.scripts, p.css_head, p.css_body) == (["zh"], 1, 1)
    # 数えないもの: 別の rel・別の名前・似た置き場・下の階層・別の拡張子・スクリプトや注釈の中の文字・ただのリンク
    not_loads = ('<html><head><link rel="preload" href="/assets/ask/ask.css"><link rel="stylesheet" href="/assets/ask/other.css">'
                 '<link rel="stylesheet" href="/assets/asks/ask.css"><meta content="/assets/ask/ask.css"></head><body>'
                 '<script src="/assets/asks/ja.js"></script><script src="/assets/ask/sub/ja.js"></script>'
                 '<script src="/assets/ask/ja.json"></script><script>var s = "/assets/ask/ja.js";</script>'
                 '<!-- <script src="/assets/ask/ja.js"></script> --><a href="/assets/ask/ja.js">x</a></body></html>')
    p = ps.read_ask_page(not_loads)
    assert (p.scripts, p.css_head, p.css_body) == ([], 0, 0)


@pytest.mark.parametrize("page, text, problem", [
    ("ops/2d/arithmetic/abs_image.html", ops_page("ja", scripts=[]),
     "欄のスクリプトの読み込みが 無い(ops/ の下のページには assets/ask/ja.js がちょうど 1 本)"),
    ("ops/2d/guides/colorimetry.en.html", ops_page("ja"),
     "欄のスクリプトの読み込みが assets/ask/ja.js(ops/ の下のページには assets/ask/en.js がちょうど 1 本)"),
    ("ops/INDEX.hi.html", ops_page("hi", scripts=["hi", "hi"]),
     "欄のスクリプトの読み込みが assets/ask/hi.js、assets/ask/hi.js(ops/ の下のページには assets/ask/hi.js がちょうど 1 本)"),
    ("ops/INDEX.html", ops_page("ja", css_head=0),
     "欄の様式 assets/ask/ask.css の読み込みが <head> に 0 本・<head> の外に 0 本(ops/ の下のページには <head> にちょうど 1 本)"),
    ("ops/2d/INDEX.html", ops_page("ja", css_head=0, css_body=1),
     "欄の様式 assets/ask/ask.css の読み込みが <head> に 0 本・<head> の外に 1 本(ops/ の下のページには <head> にちょうど 1 本)"),
    ("ops/2d/INDEX.html", ops_page("ja", tail=ask_box("ja")), "欄が 1 個(欄を持たないはずのページ)"),
    ("view2026/ja/page.html", "<html><head></head><body>page" + ask_script("ja") + "</body></html>", ASK_LOADS),
    ("404.html", "<html><head>" + ASK_LINK + "</head><body>404</body></html>", ASK_LOADS),
], ids=["no_script", "script_of_another_language", "two_scripts", "no_stylesheet", "stylesheet_outside_head",
        "box_embedded_too", "script_outside_ops", "stylesheet_outside_ops"])
def test_gate7_ops_fails_when_a_page_loads_the_wrong_thing(tmp_path, page, text, problem):
    site, docs = add_ops(*make_site(tmp_path))
    assert _gate7(site, docs)["ok"]
    _write(site, page, text)
    rep = _gate7(site, docs)
    assert not rep["ok"] and _ask_problems(rep) == {page: [problem]}


def test_gate7_ops_fails_when_the_layout_branch_is_lost_or_applies_everywhere(tmp_path):
    # 条件が外れて、ops/ の下のどのページも読み込まない
    site, docs = add_ops(*make_site(tmp_path / "lost"))
    for rel in OPS_PAGES:
        _write(site, rel, "<html><head></head><body>op</body></html>")
    rep = _gate7(site, docs)
    probs = _ask_problems(rep)
    assert not rep["ok"] and sorted(probs) == sorted(OPS_PAGES) and rep["ask_problems_count"] == 2 * len(OPS_PAGES)
    assert all(len(v) == 2 for v in probs.values()) and len(probs) == 11
    # 言語の分岐が効かず、どのページも ja の物を読み込む
    site, docs = add_ops(*make_site(tmp_path / "ja_only"))
    for rel in OPS_PAGES:
        _write(site, rel, ops_page("ja"))
    probs = _ask_problems(_gate7(site, docs))
    assert sorted(probs) == sorted(rel for rel, lang in OPS_PAGES.items() if lang != "ja") and len(probs) == 8
    # 条件が常に真で、全ページが読み込む(トップページと ViEW のページも)
    site, docs = add_ops(*make_site(tmp_path / "everywhere"))
    n = 0
    for rel in sorted(ps.walk_files(str(site))):
        if rel.endswith(".html") and not rel.startswith("ops/"):
            path = site.joinpath(*rel.split("/"))
            text = path.read_text(encoding="utf-8")
            assert text.count("</body>") == 1, rel
            path.write_text(text.replace("</body>", ask_script("ja") + "</body>"), encoding="utf-8")
            n += 1
    rep = _gate7(site, docs)
    probs = _ask_problems(rep)
    assert n == N_MOCK_PAGES and len(probs) == n and not rep["ok"]
    assert probs
    assert all(v == [ASK_LOADS] for v in probs.values())


def test_gate7_ops_counts_from_the_docs_side_and_checks_the_loaded_files(tmp_path):
    site, docs = add_ops(*make_site(tmp_path))
    _write(docs, "ops/2d/smoothing/gaussian.md", "# op\n")  # md は在るのに、組んだページが無い
    rep = _gate7(site, docs)
    assert _ask_problems(rep) == {"ops/2d/smoothing/gaussian.html": [
        "サイトに無い(--source-docs の ops/2d/smoothing/gaussian.md から組まれるはずのページ)"]}
    assert (rep["ask_ops_sources"], rep["ask_ops_pages_found"]) == (12, 11)
    (docs / "ops" / "2d" / "smoothing" / "gaussian.md").unlink()
    # 読み込む物: サイトに無い / docs に無い / 中身が違う
    (site / "assets" / "ask" / "hi.js").unlink()
    (docs / "assets" / "ask" / "ko.js").unlink()
    _write(site, "assets/ask/ask.css", "/* changed */\n")
    assert _ask_problems(_gate7(site, docs)) == {
        "assets/ask/hi.js": ["サイトに無い(ops/ の下のページが読み込む)"],
        "assets/ask/ko.js": ["--source-docs に無い(ops/ の下のページが読み込む物の正本)"],
        "assets/ask/ask.css": ["サイトの物が --source-docs の物と違う"]}
    # docs に ops/ の md が在るのに、サイトに ops/ が丸ごと無い(空を通さない)
    site2, docs2 = make_site(tmp_path / "gone")
    _write(docs2, "ops/INDEX.md", "# ops\n")
    probs = _ask_problems(_gate7(site2, docs2))
    assert probs["ops/INDEX.html"] == ["サイトに無い(--source-docs の ops/INDEX.md から組まれるはずのページ)"]
    assert len(probs) == 1 + 8  # と、読み込む 8 本が docs に無い


def test_gate7_ops_passes_with_the_real_loaded_files(tmp_path):
    """作業木の実物の docs/assets/ask/ の 8 本で組んだ模擬が通り、1 本を別の言語の物に替えると落ちる。"""
    site, docs = add_ops(*make_site(tmp_path))
    real = os.path.join(REAL_DOCS, "assets", "ask")
    names = sorted(os.listdir(real))
    assert names == sorted(["ask.css", *(lang + ".js" for lang in ps.ASK_OPS_LANGS)])
    for name in names:
        with open(os.path.join(real, name), encoding="utf-8") as f:
            text = f.read()
        _write(site, "assets/ask/" + name, text)
        _write(docs, "assets/ask/" + name, text)
    assert _gate7(site, docs)["ok"]
    with open(os.path.join(real, "zh.js"), encoding="utf-8") as f:
        _write(site, "assets/ask/tw.js", f.read())
    assert _ask_problems(_gate7(site, docs)) == {"assets/ask/tw.js": ["サイトの物が --source-docs の物と違う"]}


def test_gate7_ops_fails_on_two_stylesheets_in_the_head(tmp_path):
    site, docs = add_ops(*make_site(tmp_path))
    _write(site, "ops/INDEX.html", ops_page("ja", css_head=2))
    rep = _gate7(site, docs)
    assert not rep["ok"] and _ask_problems(rep) == {"ops/INDEX.html": [
        "欄の様式 assets/ask/ask.css の読み込みが <head> に 2 本・<head> の外に 0 本(ops/ の下のページには <head> にちょうど 1 本)"]}


def test_gate7_ops_means_the_top_directory_only(tmp_path):
    """経路の途中に ops/ を含むだけのページは、ops/ の下のページではない(読み込みを求めない)。"""
    site, docs = add_ops(*make_site(tmp_path))
    _write(site, "articles/workshops/x.html", "<html><head></head><body>x</body></html>")
    _write(site, "view2026/ops/y.html", "<html><head></head><body>y</body></html>")
    rep = _gate7(site, docs)
    assert rep["ok"], rep["ask_problems"]
    assert rep["ask_ops_pages_found"] == len(OPS_PAGES)
