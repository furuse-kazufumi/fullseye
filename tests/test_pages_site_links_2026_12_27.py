"""サイトの切れたリンクの直し(2026-12-27)のテスト。

1. ``tools/pages_site.py links``: リポジトリに在ってサイトに無い物へのリンクを GitHub の URL にする。
2. 門 6(切れた内部リンク)と門 8(そのうちリポジトリにも無い物)。
3. ``tools/md_prose_links.py``: ``[mm](縦 = …)`` のような地の文がリンクに化けるのを防ぐ。
"""
import importlib
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
TOOL = os.path.join(TOOLS, "pages_site.py")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
ps = importlib.import_module("pages_site")
prose = importlib.import_module("md_prose_links")

BLOB = "https://github.com/furuse-kazufumi/fullseye/blob/master/"
TREE = "https://github.com/furuse-kazufumi/fullseye/tree/master/"
PAGE = "ops/2d/guides/hand.html"  # 元は docs/ops/2d/guides/hand.md = 根まで ../ が 4 つ
UP = "../../../../"

REPO = {
    "README.md", "examples/a.py", "examples/c_api/hello/main.c", "examples/日本語 の例.py", "examples/a&b.py",
    "tests/test_a.py", "docs/index.md", "docs/ops/2d/guides/hand.md", "docs/ops/2d/x.md", "docs/_note.md",
    "docs/articles/assets/pruned.png", "docs/articles/assets/_part.md",
}
SITE = {"index.html": "<p>top</p>", "ops/2d/x.html": "<p>x</p>", "file.pdf": "x"}
BUILT = set(SITE) | {PAGE, "articles/assets/pruned.png"}

#: 書き換える href → 書き換えた後。
REWRITTEN = {
    UP + "examples/a.py": BLOB + "examples/a.py",
    UP + "examples/a.py#L10-L20": BLOB + "examples/a.py#L10-L20",
    UP + "examples/a.py?plain=1#L3": BLOB + "examples/a.py?plain=1#L3",
    UP + "examples/c_api/hello": TREE + "examples/c_api/hello",
    UP + "examples/c_api/hello/": TREE + "examples/c_api/hello",
    UP + "examples/日本語 の例.py": BLOB + "examples/%E6%97%A5%E6%9C%AC%E8%AA%9E%20%E3%81%AE%E4%BE%8B.py",
    UP + "examples/%E6%97%A5%E6%9C%AC%E8%AA%9E%20%E3%81%AE%E4%BE%8B.py":
        BLOB + "examples/%E6%97%A5%E6%9C%AC%E8%AA%9E%20%E3%81%AE%E4%BE%8B.py",
    UP + "examples/a&amp;b.py?x=1&amp;y=2": BLOB + "examples/a%26b.py?x=1&amp;y=2",
    "../../../_note.md": BLOB + "docs/_note.md",
    "/_note.md": BLOB + "docs/_note.md",
    "https://furuse.work/_note.md": BLOB + "docs/_note.md",
    "/articles/assets/_part.md": BLOB + "docs/articles/assets/_part.md",
}
#: そのままにする href。
KEPT = [
    "https://example.com/examples/a.py", "//example.com/examples/a.py", "mailto:a@example.com", "#top", "", "?q=1",
    "../x.html", "../x", "/", "/file.pdf", "../../../index.html#a",     # サイトに在る
    UP + "examples/A.py",                                               # 大文字小文字が違う = GitHub でも 404
    UP + "examples/none.py", "none.html",                               # どこにも無い
    UP + "../examples/a.py", UP + "../../etc/passwd",                   # リポジトリの外へ出る
    "/articles/assets/pruned.png",                                      # 組んだ直後には在った(門 1 の仕事)
]


def rewrite(text, page=PAGE, repo=REPO):
    files = {**dict.fromkeys(SITE, 1), page: 1}
    return ps.rewrite_page(page, text, files, ps.dirs_of(files), BUILT, repo, ps.dirs_of(repo) - {""})


@pytest.mark.parametrize("href", REWRITTEN)
def test_link_to_a_repository_file_goes_to_github(href):
    new, done = rewrite(f'<p><a class="k" href="{href}" title="t">z</a></p>')
    assert new == f'<p><a class="k" href="{REWRITTEN[href]}" title="t">z</a></p>'
    assert len(done) == 1
    assert rewrite(new) == (new, [])  # 2 度目は何もしない


@pytest.mark.parametrize("href", KEPT)
def test_other_links_are_left_alone(href):
    text = f'<a href="{href}">z</a>'
    assert rewrite(text) == (text, [])


def test_only_the_href_of_a_tags_is_touched():
    u = UP + "examples/a.py"
    for text in (f'<img src="{u}">', f"<!-- <a href=\"{u}\"> -->", f"<script>x = '<a href=\"{u}\">'</script>",
                 f'<style>/* <a href="{u}"> */</style>', f'<abbr href="{u}">', f'<a data-href="{u}">',
                 f'<a title="href={u}">', f"<code>&lt;a href=\"{u}\"&gt;</code>", "<a href>", "<a>",
                 f'<base href="/x/"><a href="{u}">'):
        assert rewrite(text) == (text, []), text
    for text in (f"<A HREF='{u}'>", f"<a\n  href = {u}>", f'<a title="a > b" href="{u}">'):
        new, done = rewrite(text)
        assert len(done) == 1 and f'"{BLOB}examples/a.py"' in new, text


def _write(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def _cli(*args):
    return subprocess.run([sys.executable, TOOL, *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


@pytest.fixture
def mock(tmp_path):
    site = tmp_path / "_site"
    for rel, text in SITE.items():
        _write(site, rel, text)
    page = b'\xff\r\n<a href="' + (UP + "examples/a.py").encode() + b'">a</a>\r\n<a href="none.html">n</a>'
    _write(site, PAGE, page)
    (tmp_path / "built.txt").write_text("".join(p + "\n" for p in sorted(BUILT)), encoding="utf-8")
    (tmp_path / "repo.txt").write_bytes("".join(p + "\0" for p in sorted(REPO)).encode("utf-8"))
    return tmp_path, site, page


def test_cli_rewrites_in_place_and_keeps_every_other_byte(mock):
    tmp, site, page = mock
    args = ("links", "--site", site, "--built-list", tmp / "built.txt", "--repo-list", tmp / "repo.txt",
            "--report-json", tmp / "r.json")
    full = site / PAGE
    assert _cli(*args).returncode == 0
    assert full.read_bytes() == page  # --apply が無ければ数えるだけ
    assert _cli(*args, "--apply").returncode == 0
    assert full.read_bytes() == page.replace(UP.encode() + b"examples", BLOB.encode() + b"examples")
    rep = json.loads((tmp / "r.json").read_text(encoding="utf-8"))
    assert (rep["rewritten_count"], rep["pages_changed"], rep["rewritten_by_top"]) == (1, 1, {"examples": 1})


def test_a_list_that_is_not_the_whole_repository_is_refused(mock):
    tmp, site, _page = mock
    for names in ([], ["docs/index.md"], ["examples/a.py"]):
        (tmp / "repo.txt").write_bytes("".join(p + "\0" for p in names).encode())
        r = _cli("links", "--site", site, "--built-list", tmp / "built.txt", "--repo-list", tmp / "repo.txt")
        assert r.returncode == 2, names


def test_gate8_counts_only_links_that_exist_nowhere(tmp_path):
    site, docs = tmp_path / "_site", tmp_path / "docs"
    for rel, text in SITE.items():
        _write(site, rel, text)
    _write(docs, "articles/assets/a.png", "x")
    u = UP + "examples/a.py"
    _write(site, PAGE, f'<img src="{u}"><a href="none.html">n</a>')
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1, None, REPO)
    assert rep["broken_internal_links_count"] == 2 and rep["broken_nowhere_links_count"] == 1
    assert rep["broken_nowhere_links"][0]["url"] == "none.html"
    assert not rep["gates"]["gate6_internal_link_ratchet"] and not rep["gates"]["gate8_no_links_to_nowhere"]
    _write(site, PAGE, f'<img src="{u}">')  # リポジトリには在るが書き換えられない物は門 6 だけ
    rep = ps.run_check(str(site), str(docs), 10**9, 1, 1, None, REPO)
    assert not rep["gates"]["gate6_internal_link_ratchet"] and rep["gates"]["gate8_no_links_to_nowhere"]
    # 一覧を渡さなければ見分けられないので、全部を数える
    assert ps.run_check(str(site), str(docs), 10**9, 1, 1)["broken_nowhere_links_count"] == 1


def test_workflow_rewrites_after_prune_and_before_check():
    yaml = pytest.importorskip("yaml")
    with open(os.path.join(ROOT, ".github", "workflows", "pages.yml"), encoding="utf-8") as f:
        runs = [s.get("run", "") for s in yaml.safe_load(f)["jobs"]["build"]["steps"]]
    at = [next(i for i, r in enumerate(runs) if "pages_site.py " + c in r) for c in ("snapshot", "prune", "links", "check")]
    assert at == sorted(at)
    links, check = runs[at[2]], runs[at[3]]
    assert "git ls-tree -r -z --name-only HEAD > repo-files.txt" in links and "--apply" in links
    assert "--repo-list repo-files.txt" in links and "--repo-list repo-files.txt" in check


# ---- 地の文がリンクに化ける形 ----

@pytest.mark.parametrize("text", [
    "線数 [lpi](商業印刷の慣行値)。", "[0,1](a = 0.5 で 5 と 7)", "[8.5, 0](grip)", "[0,m−1](+m)", "FWHM [eV](``None`` は線)",
    "Hu[1](`moments`)は", "[0,1](`api.py:19-22`)だが", "S∈[-1,1](cup/rut/cap)。", "[mm](横 = θ 0..360 度。±1.6 mm (内側))",
])
def test_prose_brackets_are_escaped_once(text):
    want = text.replace("](", "]\\(", 1)
    assert prose.escape(text) == want
    assert prose.escape(want) == want


@pytest.mark.parametrize("text", [
    "[a](b.md)", "[a](./b)", "[a](../../examples/a.py#L3)", "[a](#top)", "[a](/x)", "[a](https://e.com/a_(b))", "[a](図.md)",
    "[a](mailto:a@e.com)", '![a](b.png "題 名")', "[a](<b c.md>)", "[a](dir/)", "[a](b.md?x=1#y)", "`x[0](既定)`", "[]()",
    "```\nx[0](既定)\n```", "~~~py\r\nx[0](既定)\r\n~~~\r\n", "<!-- [mm](縦) -->",
])
def test_links_and_code_are_not_escaped(text):
    assert prose.escape(text) == text


def test_text_after_a_code_block_is_still_escaped():
    for nl in ("\n", "\r\n"):
        text = nl.join(["```", "x[0](既定)", "```", "線 [mm](縦)", ""])
        assert prose.escape(text) == text.replace("[mm](", "[mm]\\(")


#: 生成物は、作る道具の側で escape を通す(下の試験)。作り直し忘れは各道具の drift の門と Pages の門 6 が見つける。
GENERATED = re.compile(r"docs/(DESIGN_NOTES(\.\w+)?|OP_CATALOG(\.\w+)?|TYPE_CONNECTIVITY|IMPL_DIFFERENTIAL"
                       r"|articles/exhibits/wingpoc\.\w+|articles/fullseye_poc_museum_\w+)\.md")


def test_handwritten_docs_have_no_prose_that_turns_into_a_link():
    n, bad = 0, []
    for d, _dirs, files in os.walk(os.path.join(ROOT, "docs")):
        for f in files:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            if not f.endswith(".md") or GENERATED.fullmatch(rel):
                continue
            n += 1
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
            bad += [f"{rel}: {text[max(0, i - 30):i + 30]!r}" for i in prose.find(text)]
    assert n > 1000
    assert not bad, "角括弧の直後の ( の前に \\ を足す(tools/md_prose_links.py): " + "\n".join(bad[:10])


def test_generated_docs_go_through_the_escape(monkeypatch):
    import gen_design_notes
    import type_connectivity
    block = {"file": "a.py", "line": 1, "text": "★線数 [lpi](商業印刷の慣行値)"}
    for lang in gen_design_notes.DN_LANGS:
        assert "[lpi]\\(商業" in gen_design_notes.render([block], lang)
    assert not prose.find(type_connectivity.build()[2])
    for name in ("impl_differential", "gen_op_catalog", "gen_wingpoc_gallery"):
        with open(os.path.join(TOOLS, name + ".py"), encoding="utf-8") as f:
            assert f.read().count("escape_prose_links(") == 1, name
