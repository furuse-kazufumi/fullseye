"""fullseye/op_examples/*.md の例が全部走る(OPEX1、2026-12-22)/ Every example in fullseye/op_examples/*.md runs.

頁は op ごとに 1 枚、見出し 1 つに例 1 本。例が走らないのは、写して使う人と AI への約束違反なので、
例ごとに新しいプロセスと新しいフォルダで走らせる。

Each page holds the runnable examples of one op, one per "## 日本語 / English" heading (the page is the
single source for these examples; op cards, op_help and the MCP help do not link to it yet). An example that no longer runs is a
broken promise to a user or an AI client copying it, so each one is run in a fresh process and a fresh
folder, and must end without an exception (every example ends with an assert on its output).
"""
import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGES = ROOT / "fullseye" / "op_examples"
BLOCK = re.compile(r"^## (.+?)\r?\n\r?\n(?:[^\r\n]*\r?\n)*?```python\r?\n(.*?)```", re.S | re.M)
#: floor of the count: a parser that silently matches nothing must not pass (gate blind spot: an empty set).
MIN_EXAMPLES = 151


def _examples():
    out = []
    for md in sorted(PAGES.glob("*.md")):
        if md.name == "README.md":
            continue
        for m in BLOCK.finditer(md.read_text(encoding="utf-8")):
            out.append((md.stem, m.group(1).strip(), m.group(2)))
    return out


EXAMPLES = _examples()


def test_examples_are_found():
    assert len(EXAMPLES) >= MIN_EXAMPLES, len(EXAMPLES)


def test_every_example_is_a_real_program_and_headings_are_unique():
    # 空の例・同じ見出しの重複は門を素通りする(REV131B N2)/ empty blocks and duplicate headings slip through
    seen = set()
    for op, head, code in EXAMPLES:
        assert code.strip() and "assert" in code, (op, head)
        assert (op, head) not in seen, (op, head)
        seen.add((op, head))
        assert "# requires:" not in code, (op, head)   # 基本のインストールで走る / runs on the base install


def test_every_page_is_listed_and_every_link_resolves():
    index = (PAGES / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([a-z0-9_]+\.md)\)", index)       # 索引から頁へ / index to pages
    pages = [md for md in PAGES.glob("*.md") if md.name != "README.md"]
    assert len(targets) >= len(pages) >= 57, (len(pages), len(targets))   # 空で通さない / never vacuous
    for target in targets:
        assert (PAGES / target).is_file(), target
    for md in PAGES.glob("*.md"):
        if md.name == "README.md":
            continue
        assert "(%s)" % md.name in index, md.name
        for target in re.findall(r"\]\(([a-z0-9_]+\.md)\)", md.read_text(encoding="utf-8")):
            assert (PAGES / target).is_file(), (md.name, target)


def test_every_heading_has_japanese_and_english():
    for op, head, _ in EXAMPLES:
        ja, sep, en = head.partition(" / ")
        assert sep and re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", ja) and re.search(r"[A-Za-z]", en), (op, head)


@pytest.mark.parametrize("op,head,code", EXAMPLES, ids=["%s::%d" % (e[0], i) for i, e in enumerate(EXAMPLES)])
def test_example_runs(op, head, code, tmp_path):
    for line in code.splitlines():
        if line.startswith("# requires:"):
            for mod in line.split(":", 1)[1].split(","):
                pytest.importorskip(mod.strip())
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1", MPLBACKEND="Agg")
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, "%s / %s\n%s" % (op, head, r.stderr[-2000:])
