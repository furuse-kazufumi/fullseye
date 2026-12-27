"""Markdown の地の文にある ``[mm](縦 = …)`` のような「角括弧の直後の丸括弧」が、リンクに化けるのを防ぐ。

なぜ要るか(2026-12-27): 単位や区間の角括弧の直後に補足の丸括弧を書くと、Markdown はリンクと読む。
公開サイト(kramdown)は行き先に空白があってもリンクにするので、``[lpi](商業印刷の慣行値)`` のような
どこにも無いページへのリンクが 47 本できていた。文字は消えて見え、押すと 404 になる。

直し方は丸括弧の前に ``\\`` を 1 つ足すだけ(``[mm]\\(縦 = …)``)。kramdown・GitHub・Qiita のどれでも
``[mm](縦 = …)`` とそのまま見える。生成する道具は、書き出す直前の本文をこの :func:`escape` に通す。
手で書く md は ``python tools/md_prose_links.py``(見つけたら終了コード 1)で探し、自分で ``\\`` を足す。
"""
from __future__ import annotations

import os
import re
import sys

#: 触らない所: コードの囲み(行頭の ``` / ~~~)・HTML のコメント・行の中のコード。
_CODE = re.compile(
    r"^[ \t>]*(?P<fence>`{3,}|~{3,})[^\n]*\n.*?(?:^[ \t>]*(?P=fence)[`~]*[ \t\r]*$|\Z)"
    r"|<!--.*?-->"
    r"|(?<!`)(?P<tick>`+)(?!`)(?:(?!\n[ \t\r]*\n).)+?(?<!`)(?P=tick)(?!`)",
    re.DOTALL | re.MULTILINE)

#: 本物の行き先: URL・ページの中・``/`` ``./`` ``../`` 始まり・拡張子か末尾の ``/`` のある名前(題名つきも可)。
_DEST = re.compile(
    r"""\s*(?:<[^>\n]*>|(?:[a-zA-Z][a-zA-Z0-9+.-]*:|\#|/|\.{1,2}/)[^\s]*|[^\s:`]+(?:\.[A-Za-z]\w*|/)(?:[?\#][^\s]*)?)"""
    r"""(?:\s+(?:"[^"\n]*"|'[^'\n]*'))?\s*""")


def _inside(text: str, start: int) -> str | None:
    """``text[start]`` の ``(`` から対になる ``)`` までの中身(同じ行に無ければ None)。"""
    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == "\n":
            return None
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
    return None


def find(text: str) -> list[int]:
    """リンクに化ける地の文の ``(`` の位置。"""
    if "](" not in text:
        return []
    code = [m.span() for m in _CODE.finditer(text)]
    out, k = [], 0
    for m in re.finditer(r"(?<!\\)\]\(", text):
        while k < len(code) and code[k][1] <= m.start():
            k += 1
        if k < len(code) and code[k][0] <= m.start():
            continue
        dest = _inside(text, m.start() + 1)
        if dest is not None and dest.strip() and not _DEST.fullmatch(dest):
            out.append(m.start() + 1)
    return out


def escape(text: str) -> str:
    """:func:`find` の位置の ``(`` を ``\\(`` にする。本物のリンクとコードは変えない。2 度かけても同じ。"""
    parts, last = [], 0
    for i in find(text):
        parts += [text[last:i], "\\"]
        last = i
    return "".join(parts) + text[last:]


def main(argv=None) -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = (sys.argv[1:] if argv is None else argv) or [os.path.join(root, "docs")]
    n = 0
    for top in args:
        paths = [top] if os.path.isfile(top) else sorted(
            os.path.join(d, f) for d, _dirs, fs in os.walk(top) for f in fs if f.endswith(".md"))
        for p in paths:
            with open(p, encoding="utf-8") as f:
                text = f.read()
            for i in find(text):
                n += 1
                a = text.rfind("\n", 0, i) + 1
                print("%s:%d: %s" % (p.replace(os.sep, "/"), text.count("\n", 0, i) + 1, text[max(a, i - 30):i + 40]
                                     .replace("\n", " ")))
    print("リンクに化ける地の文: %d 件" % n)
    return 1 if n else 0


if __name__ == "__main__":
    raise SystemExit(main())
