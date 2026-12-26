"""組んだ GitHub Pages のサイト(Jekyll の ``_site``)から、どのページからも参照されていない
``articles/assets/**`` を外し、外した後のサイトを別の読み方で検める道具(stdlib だけ)。

なぜ要るか(2026-11-11): legacy 方式(``master`` の ``/docs`` を GitHub が Jekyll で組む)の配備物が
1.54 GB になり、上限 1 GB を超えて ``deploy`` が 10 分のタイムアウトで時々落ちた。
``actions/deploy-pages`` の timeout は 600000 ms が上限で延ばせないので、配備物を小さくするしかない。
``docs/articles/assets`` の大半は Qiita の記事が raw URL で読むためにあり、Pages からは参照されない。
repo からは消さない(Qiita が読む)。配備物からだけ外す。

三つの働きのうち、消す側と検める側を**別々の読み方**で実装する(同じ読み方で消して同じ読み方で検めると検算にならない)。

``prune``(緩い字句の読み方)
    サイトの下の全テキスト(html/css/js/json/svg/xml/txt/md …)を字句に切り、相対・ルート相対・
    絶対(``https://furuse.work/…`` など)の参照の候補を作る。URL エンコード・``?query``・``#fragment``・
    HTML の実体参照を外した形も候補にし、ページの場所からとサイトの根からの両方で解決を試す
    (迷ったら残す側に倒す)。サイトに実在するファイルに解決できたものを「参照されている」とし、
    ``articles/assets/`` の下で参照されていないファイルを消す(``--apply`` が無ければ数えるだけ)。
    ``articles/assets/`` の外は、参照されていなくても触らない。

``links``(正規表現で ``<a>`` の開始タグだけを読む)
    リポジトリに在ってサイトに無い物(``examples/*.py`` など)への ``<a href>`` を、サイトの html の中でだけ
    ``https://github.com/…/blob/master/<path>``(フォルダは ``tree``)に書き換える。元の md は、GitHub と手元で
    読む人のために相対リンクのまま。リポジトリの中身は ``git ls-tree`` の一覧(``--repo-list``)で知る。
    書き換えた結果は ``check`` が別の読み方で数え直す。

``check``(``html.parser`` で属性を読む厳密な読み方)
    門 1: 厳密に読んだ参照のうち、解決先が ``articles/assets/`` の下で ``--source-docs``(repo の docs)に
          実在するものは、サイトにも実在すること(repo を真値にする。prune の結果は真値に使わない)。
          ``--built-list``(``snapshot`` が prune の前に書いた os.walk の一覧)を渡すと、repo にあっても
          Jekyll が元から配信しないもの(パスの要素が ``_`` か ``.`` で始まる名前だけ)は門 1 でなく報告に分ける。
          いまのサイトが一覧の部分集合でなければ、一覧の取り違えとして終了コード 2。
          ``--source-docs`` の assets が ``--min-kept-assets`` 未満でも終了コード 2(違う docs を渡した)。
          どこでも解決できない assets への参照は、報告だけの切れたリンクに数える(assets の分は別に数える)。
          ``<base href>`` はそのページの相対 URL の起点に使い(base 自身は参照に数えない)、
          ``<meta http-equiv="refresh" content="…;url=…">`` の ``url=`` も参照に数える。
          ``--source-docs`` と ``--site`` が同じか、片方がもう片方の中にあれば終了コード 2。
    門 2: サイトの総バイト数が ``--max-bytes`` 以下。
    門 3: 読んだ html のページ数が ``--min-pages`` 以上、残った assets が ``--min-kept-assets`` 以上
          (空のサイト・違うディレクトリを通さない床)。
    門 4: html の ``<link rel="stylesheet">``・``<script src>``・アイコンの ``<link>``(``rel`` に ``icon`` /
          ``apple-touch-icon`` / ``apple-touch-icon-precomposed`` の語があるもの。2026-11-13 に favicon を
          足したときから)のうちサイト内を指すものが全部実在し、ルート相対の参照が ``/fullseye/`` で
          始まるページが 0(baseurl が repo 名に倒れた印)。サイト内の stylesheet が 0 本のサイトも落とす
          (空を通さない)。アイコンには床を置かない(本数と見本のページの href を要約に出す)。
    門 6: assets 以外で解決できない内部リンクが ``MAX_BROKEN_INTERNAL_LINKS`` 件以下(2026-12-27 から 0)。
    門 8: そのうち、サイトにもリポジトリ(``--repo-list``)にも無い所へのリンクが
          ``MAX_BROKEN_NOWHERE_LINKS`` 件以下(0)。門 6 だけが落ちたら、リポジトリには在るのに
          ``links`` が書き換えなかった物(画像の ``src`` など)。``--repo-list`` が無ければ全部を数える。
    門 7: 相談の欄(右下の「?」= ``<details class="vask" id="vask">``)が、入るべきページにだけ入っている。
          トップページ 6 本(``index.html`` = ja と ``README.<en|zh|tw|ko|de>.html``)にちょうど 1 個ずつ在り、
          その見出し(欄の ``<summary>`` の ``title``・``aria-label`` と ``<p><b>…</b>``)が、``--source-docs`` の
          ``_includes/ask/<lang>.html`` を同じ読み方で読んだものと一致し、``<head>`` の中に欄の様式(``.vask{`` を
          含む ``<style>``)が在る。ViEW の 16 ページ(``view2026/`` の ``index.html``・``more.html`` と、
          ``en zh tw ko de hi fr`` の下の同名 2 枚)にもちょうど 1 個ずつ。ほかの全ページには 0 個。
          欄の様式が ``<head>`` に在るのはトップページだけ(ViEW のページは本文に持つ)。
          この 22 ページのどれかがサイトに無い・``_includes/ask/<lang>.html`` から見出しを読めない・見出しが
          言語どうしで同じ、も落とす(空を通さない)。共通レイアウトの Liquid は手元で実行できず、別の言語の
          欄が出る・全ページに入る(ViEW で 2 個になる)壊し方を repo の側の試験は見つけなかった
          (2026-11-30 の公開前レビューの指摘 4)。
          ``ops/`` の下のページ(op の索引・op のヘルプ・ガイド。約 4,000 ページ)は欄を埋め込まず、共通の
          スクリプト ``assets/ask/<lang>.js`` と様式 ``assets/ask/ask.css`` を読み込む(スクリプトが欄を足す)。
          ``ops/`` の下の html はどれも、その言語(経路の ``.<lang>.``。無ければ ja)のスクリプトをちょうど 1 本・
          様式を ``<head>`` にちょうど 1 本読み込み、ほかのページはどちらも読み込まない。``--source-docs`` の
          ``ops/`` の下の md 1 本につき組んだページが 1 本在り(docs の側から数える)、読み込む 8 本のファイルが
          サイトに在って ``--source-docs`` の物と同じ中身であること。

対象外(読まない): JS が文字列を組み立てて作る URL、fetch した JSON の中身から作る URL。prune は json・js の
字句を緩く拾うので多くは残るが、check はそれを検めない(2026-11-11 の調査では view2026 に無かった)。

URL の読み方はブラウザ(WHATWG URL、http(s))に合わせる: 先頭の ``../`` が根を越えるときは根で止める
(サイトの根の外へは出ない)。バックスラッシュは ``/`` と読む。prune と check の両方が同じ規則で解く(2026-11-11 の
独立レビュー R1。どちらか片方だけだと、prune が消して check が通す形が残る)。

判定は ``os.walk`` で集めた相対パス(posix 形)の集合で行う。``os.path.exists`` は使わない
(Windows は大文字小文字を区別しないので、Linux の配信と結果が変わる)。

終了コード: 0 = 通過 / 1 = 門が落ちた / 2 = 使い方・入力の誤り(サイトのディレクトリが無い等)。
"""
from __future__ import annotations

import argparse
import functools
import html
import json
import os
import posixpath
import re
import sys
import time
from html.parser import HTMLParser
from urllib.parse import quote, unquote

#: prune の対象。この下だけを消す。
ASSETS_PREFIX = "articles/assets/"

#: 門 2 で足す、配備の tar の 1 ファイルあたりの見出しの見積もり(ustar の 512 B の見出し + 末尾の詰め物
#: の平均 512 B)。GitHub の 1 GB の上限は tar の大きさに掛かるので、中身の合計だけでは甘い。
TAR_HEADER_BYTES = 1024

#: 門 6 の上限。2026-12-27 の Pages の成果物では 6,566 件で、内訳は「リポジトリに在ってサイトに無い物」
#: 6,519 件(``links`` が GitHub の URL に書き換える)と「どこにも無い物」47 件(角括弧の直後の丸括弧が
#: リンクに化けた地の文。``tools/md_prose_links.py`` で元を直した)。どちらも 0 になるので 0。
MAX_BROKEN_INTERNAL_LINKS = 0

#: 門 8 の上限: 門 6 のうち、サイトにもリポジトリにも無い所へのリンク。
MAX_BROKEN_NOWHERE_LINKS = 0

#: 緩い読み方で読むテキストの拡張子。
TEXT_EXT = (".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".json", ".jsonl", ".svg", ".xml",
            ".txt", ".md", ".webmanifest", ".map", ".csv", ".tsv", ".yml", ".yaml")

#: html として厳密に読む拡張子。
HTML_EXT = (".html", ".htm")

#: このサイトそのものを指す絶対 URL の頭(後ろはサイトの根からのパス)。
SITE_HOSTS = (
    "https://furuse.work/", "http://furuse.work/", "//furuse.work/",
    "https://www.furuse.work/", "http://www.furuse.work/", "//www.furuse.work/",
    "https://furuse-kazufumi.github.io/fullseye/", "http://furuse-kazufumi.github.io/fullseye/",
    "//furuse-kazufumi.github.io/fullseye/",
)

#: 緩い読み方の字句(refs.py と同じ切り方)。
LOOSE_TOKEN = re.compile(r"""[^\s"'()<>\[\]{}`,;|*\\]+""")
#: 引用符の中(空白入りのファイル名を拾う)。開いた引用符と同じ引用符で閉じる形を、二重・一重で別々に
#: 走らせる(片方の引用符が値の中にあっても、もう片方の組を壊さない。2026-11-11 の R2:
#: ``alt="Fullseye's demo" src="…/fig(1).png"`` で ``'`` と ``"`` が組になり src を拾えなかった)。
LOOSE_QUOTED = (
    re.compile(r'"([^"<>\r\n]{1,600})"'),
    re.compile(r"'([^'<>\r\n]{1,600})'"),
)
#: ``<base href>`` を緩く拾う(prune が base の下でも解決を試すため)。
LOOSE_BASE = re.compile(r"""<base\b[^>]*?\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.IGNORECASE)
#: meta refresh の content の URL(``5; url=x``・``0;URL='x'``・``url=x`` を拾う)。
META_REFRESH_URL = re.compile(r"""^\s*[\d.]*\s*[;,]?\s*(?:url\s*=\s*)?(.*)$""", re.IGNORECASE | re.DOTALL)

_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")

#: 厳密な読み方で URL として読む属性。
STRICT_URL_ATTRS = ("href", "src", "poster", "data-src")
#: 厳密な読み方で srcset として読む属性(複数・記述子つき)。
STRICT_SRCSET_ATTRS = ("srcset",)
#: 厳密な読み方の CSS url()。
STRICT_CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)'"\s][^)]*?))\s*\)""", re.IGNORECASE)


# ---------------------------------------------------------------------------
# サイトの木
# ---------------------------------------------------------------------------

class SiteError(Exception):
    """入力の誤り(終了コード 2)。"""


def walk_files(root: str) -> dict[str, int]:
    """``root`` の下の全ファイルを ``{posix 相対パス: バイト数}`` で返す(os.walk の集合)。"""
    if not os.path.isdir(root):
        raise SiteError(f"ディレクトリが無い: {root}")
    out: dict[str, int] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        rel_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
        rel_dir = "" if rel_dir == "." else rel_dir + "/"
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            if os.path.islink(full) and not os.path.isfile(full):
                continue
            out[rel_dir + fn] = os.path.getsize(full)
    return out


def dirs_of(files) -> set[str]:
    """ファイル集合から、その祖先のディレクトリ集合(posix、末尾 / なし、根は "")を作る。"""
    ds = {""}
    for p in files:
        d = posixpath.dirname(p)
        while d and d not in ds:
            ds.add(d)
            d = posixpath.dirname(d)
    return ds


def read_text(root: str, rel: str) -> str:
    with open(os.path.join(root, *rel.split("/")), "rb") as f:
        return f.read().decode("utf-8", "replace")


# ---------------------------------------------------------------------------
# 参照の解決(両方の読み方が使う小道具。候補の作り方が違う)
# ---------------------------------------------------------------------------

def _norm(path: str) -> str | None:
    """posix に正規化し、サイトの根からのパス(先頭の / なし)にする。空・根そのものは None。

    先頭の ``../`` が根を越えるときは、ブラウザ(WHATWG URL)と同じく根で止める
    (``../x`` → ``x``)。根の外へは出ない。``//`` で始まるもの(別のホスト)は None。
    以前は根を越えるものを None にしていたが、ブラウザはそのページの assets を読むので、
    prune が消して check が通す穴になっていた(2026-11-11 の R1 a)。
    """
    if not path or path.startswith("//"):
        return None
    p = posixpath.normpath("/" + path).lstrip("/")
    return p or None


def _slashes(url: str) -> str:
    """ブラウザは http(s) の URL の ``\\`` を ``/`` と読む(2026-11-11 の R1 b)。"""
    return url.replace("\\", "/")


def strip_site_host(url: str) -> tuple[str, bool] | None:
    """サイト自身の絶対 URL なら (根からのパス, True)。外のサイト・別スキームなら None。相対はそのまま。"""
    low = url.lower()
    for h in SITE_HOSTS:
        if low.startswith(h):
            return "/" + url[len(h):], True
    if url.startswith("//") or _SCHEME.match(url):
        return None
    return url, False


# ---------------------------------------------------------------------------
# (a) 緩い読み方 = prune
# ---------------------------------------------------------------------------

def _json_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _json_strings(k)
            yield from _json_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _json_strings(v)


def loose_tokens(rel: str, text: str) -> set[str]:
    """緩い字句の拾い方。生の本文と、実体参照を外した本文の両方から拾う。

    CSS の ``url(...)`` は字句(括弧で切れる)と引用符の中で拾える。引用符なしで空白を含む url() は
    CSS として無効なので、別の拾い方は持たない(2026-11-11 の変異で等価と確かめた)。
    """
    toks: set[str] = set()
    bodies = {text, html.unescape(text)}
    # \ を / と読んだ本文も拾う(ブラウザの読み方。LOOSE_TOKEN は \ で切るので、生の本文だけでは拾えない)
    bodies |= {_slashes(b.replace("\\/", "/")) for b in bodies if "\\" in b}
    for body in bodies:
        toks.update(LOOSE_TOKEN.findall(body))
        for rx in LOOSE_QUOTED:
            toks.update(m.strip() for m in rx.findall(body))
    if rel.endswith((".json", ".webmanifest", ".map")):
        try:
            toks.update(_json_strings(json.loads(text)))
        except ValueError:
            pass
    if rel.endswith(".jsonl"):
        for line in text.splitlines():
            try:
                toks.update(_json_strings(json.loads(line)))
            except ValueError:
                continue
    # JS の文字列の中の \/ を外した形
    toks.update(t.replace("\\/", "/") for t in list(toks) if "\\/" in t)
    return {t for t in toks if t and ("/" in t or "." in t)}


def loose_candidates(src: str, token: str) -> set[str]:
    """1 つの字句から、サイトの中のパスの候補を全部作る(迷ったら多めに)。"""
    return _loose_join({posixpath.dirname(src)}, *_loose_forms(token))


def _loose_join(src_dirs, absolute: frozenset, relative: tuple) -> set[str]:
    """``_loose_forms`` の結果を、参照元のディレクトリ群の下で解いた候補にする。

    字句ごとの候補作り(``_loose_forms``)を 1 回だけにし、ここでは相対のパスを参照元のディレクトリ
    (重複を除いたもの)と join するだけにする。``<base>`` が複数あるページで、字句ごとに base の候補の
    数だけ候補作りを繰り返して遅くなっていた(2.7 MB のページで 0.8 → 21.8 秒、2026-11-11 の P2)。
    """
    out = set(absolute)
    for d in src_dirs:
        for path in relative:
            c = _norm(posixpath.join(d, path))
            if c:
                out.add(c)
    # 配信と同じ解決(check の _resolve_file と同じ規則): ディレクトリ → index.html、拡張子なし → .html
    out |= {c + "/index.html" for c in out} | {c + ".html" for c in out}
    return out


@functools.lru_cache(maxsize=1 << 16)
def _loose_forms(token: str) -> tuple[frozenset, tuple]:
    """1 つの字句の、参照元に依らない候補(絶対・根からの解決)と、参照元の下で解く相対のパス。"""
    forms = {token, html.unescape(token)}
    forms |= {_slashes(f) for f in forms}
    # ``url=x``(meta refresh の content)・``href=x`` などの ``=`` の後ろも候補にする(迷ったら多めに)
    forms |= {f.split("=", 1)[1].strip().strip("'\"") for f in list(forms) if "=" in f}
    out: set[str] = set()
    for f in list(forms):
        for cut in (f, f.split("#")[0], f.split("?")[0].split("#")[0]):
            for dec in {cut, unquote(cut)}:
                forms.add(dec)
    relative: set[str] = set()
    for f in forms:
        f = f.strip()
        r = strip_site_host(f)
        if r is None:
            continue
        path, _absolute = r
        if path.startswith("/"):
            c = _norm(path)
            if c:
                out.add(c)
            if _absolute and path.startswith("//"):
                # ``https://furuse.work//articles/…``(ホストの後ろが ``//``)。配信が // を 1 つにまとめる
                # かもしれないので、まとめた形も候補にする(迷ったら残す。check 側は数えない、2026-11-11 の X18)
                c = _norm("/" + path.lstrip("/"))
                if c:
                    out.add(c)
            continue
        relative.add(path)  # 参照元のディレクトリの下(_loose_join)
        c = _norm(path)  # 根からの解決(参照元に依らない)
        if c:
            out.add(c)
    return frozenset(out), tuple(sorted(relative))


def _loose_base_srcs(rel: str, text: str) -> list[str]:
    """ページに ``<base href>`` があれば、その下で相対の字句を解くための仮の参照元を返す(迷ったら多めに)。

    base の行き先がディレクトリかファイルかは字句では決められないので、両方の形を返す
    (``X/_`` = X の下、``X`` = X の隣)。根を指す base は ``_``(根の下)。外のサイトを指す base は
    候補を作らない(ページの場所と根からの解決は、base があっても別に試すので、残す側に倒れる)。
    """
    if not rel.lower().endswith(HTML_EXT) or "<base" not in text.lower():
        return []
    out: list[str] = ["_"]
    for m in LOOSE_BASE.finditer(text):
        href = next((g for g in m.groups() if g is not None), "")
        for c in sorted(loose_candidates(rel, href)):
            out += [c + "/_", c]
    return out


def loose_references(site: str, files: dict[str, int]) -> tuple[set[str], int]:
    """緩い読み方で「参照されている」サイト内のファイル集合と、読んだテキストの数。

    参照を数えるのは、**配備に残るファイルから**だけ。``articles/assets/`` の外のテキストを根にして、
    そこから参照された assets のテキスト(json・svg・md など)をさらに読む(到達できるものの閉包)。
    どこからも参照されない assets の中の json が隣の gif を並べていても、その json ごと消えるので
    gif を残す理由にしない(2026-11-11、実物で assets の中の json の参照が 3 千本あった)。
    """
    refs_of: dict[str, set[str]] = {}
    n_read = 0
    for rel in files:
        if not rel.lower().endswith(TEXT_EXT):
            continue
        n_read += 1
        text = read_text(site, rel)
        hit: set[str] = set()
        srcs = [rel] + _loose_base_srcs(rel, text)
        src_dirs = sorted({posixpath.dirname(s) for s in srcs})  # 参照元のディレクトリ(重複を除く)
        for tok in loose_tokens(rel, text):
            for c in _loose_join(src_dirs, *_loose_forms(tok)):
                if c in files and c != rel:
                    hit.add(c)
        refs_of[rel] = hit
    referenced: set[str] = set()
    todo = [rel for rel in refs_of if not rel.startswith(ASSETS_PREFIX)]
    seen = set(todo)
    while todo:
        rel = todo.pop()
        for c in refs_of.get(rel, ()):
            referenced.add(c)
            if c not in seen:
                seen.add(c)
                todo.append(c)
    return referenced, n_read


def plan_prune(site: str) -> dict:
    """消す計画(何も消さない)。"""
    files = walk_files(site)
    referenced, n_read = loose_references(site, files)
    assets = {p for p in files if p.startswith(ASSETS_PREFIX)}
    kept = assets & referenced
    remove = sorted(assets - kept)
    n_html = sum(1 for p in files if p.lower().endswith(HTML_EXT))
    total = sum(files.values())
    removed_bytes = sum(files[p] for p in remove)
    return {
        "site": os.path.abspath(site),
        "texts_read": n_read,
        "html_pages": n_html,
        "assets_total": len(assets),
        "assets_total_bytes": sum(files[p] for p in assets),
        "kept_assets": len(kept),
        "kept_assets_bytes": sum(files[p] for p in kept),
        "removed_assets": len(remove),
        "removed_assets_bytes": removed_bytes,
        "site_bytes_before": total,
        "site_bytes_after": total - removed_bytes,
        "kept_largest": [[p, files[p]] for p in sorted(kept, key=lambda q: (-files[q], q))[:30]],
        "remove": remove,
    }


def apply_prune(site: str, remove) -> int:
    """``remove``(articles/assets/ の下だけ)を消し、空になった assets の下のディレクトリを消す。消した数。"""
    n = 0
    for rel in remove:
        if not rel.startswith(ASSETS_PREFIX):  # 念のため(計画の外を消さない)
            raise SiteError(f"articles/assets/ の外は消さない: {rel}")
        os.remove(os.path.join(site, *rel.split("/")))
        n += 1
    assets_root = os.path.join(site, *ASSETS_PREFIX.strip("/").split("/"))
    if os.path.isdir(assets_root):
        for dirpath, _dirnames, _filenames in os.walk(assets_root, topdown=False):
            if dirpath != assets_root and not os.listdir(dirpath):
                os.rmdir(dirpath)
    return n


# ---------------------------------------------------------------------------
# (b) 厳密な読み方 = check
# ---------------------------------------------------------------------------

def parse_srcset(value: str) -> list[str]:
    """``srcset`` の URL だけを返す(``a.png 1x, b.png 640w``)。"""
    urls = []
    for part in value.split(","):
        part = part.strip()
        if part:
            urls.append(part.split()[0])
    return urls


def css_urls(text: str) -> list[str]:
    out = []
    for a, b, c in STRICT_CSS_URL.findall(text):
        u = (a or b or c).strip()
        if u:
            out.append(u)
    return out


class _StrictParser(HTMLParser):
    """属性(html.parser が実体参照を外したもの)と <style> の本文から URL を集める。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls: list[str] = []
        self.base: str | None = None  # 最初の <base href>(HTML の規則: href を持つ最初の base だけが効く)
        self._in_style = False

    def handle_starttag(self, tag, attrs):
        if tag == "base":
            # base の href は読みに行く URL でなく、相対 URL の起点(参照に数えない)
            href = next((v for k, v in attrs if k == "href" and v is not None), None)
            if href is not None and self.base is None:
                self.base = href.strip()
            return
        if tag == "meta":
            a = {k: (v or "") for k, v in attrs}
            if a.get("http-equiv", "").strip().lower() == "refresh" and a.get("content"):
                u = meta_refresh_url(a["content"])
                if u:
                    self.urls.append(u)
        for name, value in attrs:
            if value is None:
                continue
            if name in STRICT_URL_ATTRS:
                self.urls.append(value.strip())
            elif name in STRICT_SRCSET_ATTRS:
                self.urls.extend(parse_srcset(value))
            elif name == "style":
                self.urls.extend(css_urls(value))
        if tag == "style":
            self._in_style = True

    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False

    def handle_data(self, data):
        if self._in_style:
            self.urls.extend(css_urls(data))


def meta_refresh_url(content: str) -> str | None:
    """``<meta http-equiv="refresh" content="0;url=x">`` の URL(無ければ None)。引用符は外す。"""
    m = META_REFRESH_URL.match(content)
    if not m:
        return None
    u = m.group(1).strip()
    if u[:1] in ("'", '"'):
        u = u[1:].split(u[0], 1)[0]
    return u.strip() or None


def strict_page(rel: str, text: str) -> tuple[list[str], str | None]:
    """1 つのファイルの厳密な参照(生の URL 文字列)と ``<base href>``(無ければ None)。html と css だけを読む。"""
    low = rel.lower()
    if low.endswith(HTML_EXT):
        p = _StrictParser()
        p.feed(text)
        p.close()
        return p.urls, p.base
    if low.endswith(".css"):
        return css_urls(text), None
    return [], None


def strict_urls(rel: str, text: str) -> list[str]:
    """1 つのファイルの厳密な参照(生の URL 文字列)。html と css だけを読む。"""
    return strict_page(rel, text)[0]


def base_src(src: str, base: str | None) -> str | None:
    """``<base href>`` を、相対 URL を解くときの仮の参照元に直す。base が無ければ ``src``。

    外のサイトを指す base なら None(そのページの相対 URL はサイトの外へ行く)。
    """
    if base is None or not base.strip():
        return src
    b = strict_resolve(src, base)
    if b is None:
        return None
    raw = _slashes(base.strip()).split("#", 1)[0].split("?", 1)[0]
    if b == "" or b.endswith("/") or raw.endswith("/"):
        # ディレクトリの下(dirname が b になる仮の名前)。ルート相対の解決は末尾の / を落とすので、
        # 生の href の末尾で見る
        return (b.rstrip("/") + "/_") if b.rstrip("/") else "_"
    return b


def strict_resolve_in_page(src: str, url: str, base: str | None) -> str | None:
    """``strict_resolve`` に ``<base href>`` を足したもの(相対 URL だけが base の影響を受ける)。"""
    pseudo = base_src(src, base)
    if pseudo is None:
        r = strip_site_host(_slashes(url.strip()))
        if r is None or r[0].startswith("/"):
            return strict_resolve(src, url)
        return None  # 外の base の下の相対 URL = 外のサイト
    return strict_resolve(pseudo, url)


def strict_resolve(src: str, url: str) -> str | None:
    """厳密な解決: 1 つの URL → サイトの根からのパス 1 つ(外のサイト・空・自分自身は None)。"""
    r = strip_site_host(_slashes(url.strip()))
    if r is None:
        return None
    path, _absolute = r
    path = path.split("#", 1)[0].split("?", 1)[0]
    if not path:
        return None
    path = unquote(path)
    if path.startswith("/"):
        return _norm(path) if path != "/" else ""
    joined = posixpath.join(posixpath.dirname(src), path)
    if joined.endswith("/") or path in (".", "./"):
        n = _norm(joined)
        return (n + "/") if n else ""
    return _norm(joined)


def strict_references(site: str, files: dict[str, int]) -> tuple[list[tuple[str, str, str]], int]:
    """[(参照元, 生の URL, 解決したパス)] と、読んだ html の数。"""
    refs = []
    n_html = 0
    for rel in files:
        low = rel.lower()
        if not low.endswith(HTML_EXT + (".css",)):
            continue
        if low.endswith(HTML_EXT):
            n_html += 1
        urls, base = strict_page(rel, read_text(site, rel))
        for url in urls:
            tgt = strict_resolve_in_page(rel, url, base)
            if tgt is not None:
                refs.append((rel, url, tgt))
    return refs, n_html


def _resolve_file(tgt: str, files, dirs) -> str | None:
    """配信で解決したときのファイル(ファイル / ディレクトリ + index.html / 拡張子なし + .html)。無ければ None。"""
    t = tgt.rstrip("/")
    if t == "":
        return "index.html" if "index.html" in files else None
    if not tgt.endswith("/") and t in files:
        return t
    if t in dirs and t + "/index.html" in files:
        return t + "/index.html"
    if not tgt.endswith("/") and t + ".html" in files:
        return t + ".html"
    return None


def _not_served_name(path: str) -> bool:
    """パスの要素のどこかが ``_`` か ``.`` で始まる(Jekyll が既定で配信しない名前)。"""
    return any(part[:1] in ("_", ".") for part in path.split("/"))


def _resolves_in(tgt: str, files, dirs) -> bool:
    """配信で解決できるか(ファイル、または ディレクトリ + index.html)。"""
    if tgt in ("", "/"):
        return "index.html" in files
    if tgt.endswith("/"):
        return tgt + "index.html" in files
    if tgt in files:
        return True
    if tgt in dirs:
        return tgt + "/index.html" in files
    return tgt + ".html" in files  # Jekyll の拡張子なし URL


# ---------------------------------------------------------------------------
# リポジトリに在ってサイトに無い物へのリンクを、GitHub の URL に書き換える
# ---------------------------------------------------------------------------

#: サイトに無い物の行き先(ファイルは blob、フォルダは tree)。
REPO_WEB = "https://github.com/furuse-kazufumi/fullseye"
REPO_BRANCH = "master"
#: リポジトリの中でサイトの根になるフォルダ(``jekyll-build-pages`` の ``source``)。
DOCS_PREFIX = "docs/"

#: html の字句: コメント・中身が文字の要素は丸ごと飛ばし、``<a>`` の開始タグだけを拾う。
_LINK_TOKEN = re.compile(
    r"""<!--.*?-->|<(script|style|textarea|title)\b.*?</\1\s*>|(?P<a><a(?=[\s/])(?:[^>"']|"[^"]*"|'[^']*')*>)""",
    re.IGNORECASE | re.DOTALL)
_ATTR = re.compile(r"""([^\s=>"'/]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s"'>]+))?""")


def read_repo_list(path: str) -> set[str]:
    """``git ls-tree -r -z --name-only HEAD`` の一覧(NUL 区切り。改行区切りも可)。

    サイトの組み立ては docs と tools しか取り出さないので、手元のファイルでなく git の木から数える。
    docs だけの一覧では「サイトに無い物」を見分けられないので、docs の中と外の両方が在ることを求める。
    """
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    except OSError as e:
        raise SiteError(f"リポジトリの一覧が読めない: {path}: {e}") from e
    out = {p for p in (text.split("\0") if "\0" in text else text.splitlines()) if p}
    inside = sum(p.startswith(DOCS_PREFIX) for p in out)
    if not inside or inside == len(out):
        raise SiteError(f"リポジトリ全体の一覧でない(docs の中 {inside} 本 / 全部で {len(out)} 本): {path}")
    return out


def repo_path(page: str, url: str) -> str | None:
    """``page`` のリンク ``url`` が指す、リポジトリの根からのパス。リポジトリの外・外のサイトなら None。

    サイトの URL の読み方(``strict_resolve``)は根を越える ``../`` を根で止めるが、元の md は
    ``docs/`` の下に在るので、ここでは止めずに ``docs/`` の外まで解く。
    """
    r = strip_site_host(_slashes(url.strip()))
    if r is None:
        return None
    path = unquote(r[0].split("#", 1)[0].split("?", 1)[0])
    if not path or path.startswith("//"):
        return None
    start = DOCS_PREFIX if path.startswith("/") else posixpath.dirname(DOCS_PREFIX + page)
    p = posixpath.normpath(posixpath.join(start, path.lstrip("/")))
    return None if p == "." or p == ".." or p.startswith("../") else p


def github_url(page: str, url: str, repo_files, repo_dirs) -> str | None:
    """リポジトリに在る物へのリンクなら GitHub の URL(``?`` ``#`` の後ろは保つ)。無ければ None。"""
    p = repo_path(page, url)
    if p in repo_files:
        kind = "blob"
    elif p in repo_dirs:
        kind = "tree"
    else:
        return None
    cut = re.search(r"[?#]", url.strip())
    return f"{REPO_WEB}/{kind}/{REPO_BRANCH}/{quote(p)}" + (url.strip()[cut.start():] if cut else "")


def rewrite_page(page: str, text: str, files, dirs, built, repo_files, repo_dirs) -> tuple[str, list[dict]]:
    """1 ページの ``<a href>`` を書き換える。(新しい本文, 書き換えた物の一覧)。

    変えない物: サイトに在る物・外の URL・同じページの ``#``・どこにも無い物(門 8 が数える)・
    組んだ直後には在った物(prune が消した assets。門 1 が数える)・``<a>`` でない参照(画像を blob の
    ページに向けても絵は出ない)・``<base>`` のあるページの相対 URL。
    """
    done: list[dict] = []
    has_base = "<base" in text.lower()

    def new_url(url: str) -> str | None:
        r = strip_site_host(_slashes(url.strip()))
        if r is None or (has_base and not r[0].startswith("/")):
            return None
        tgt = strict_resolve(page, url)
        if tgt is None or _resolves_in(tgt, files, dirs) or tgt in built:
            return None
        return github_url(page, url, repo_files, repo_dirs)

    def on_token(m: re.Match) -> str:
        tag = m.group("a")
        if tag is None:
            return m.group(0)
        for a in _ATTR.finditer(tag, 2):
            if a.group(1).lower() != "href":
                continue
            if a.group(2) is None:
                break
            raw = a.group(2)
            url = html.unescape(raw[1:-1] if raw[0] in "\"'" else raw)
            new = new_url(url)
            if new is None:
                break
            done.append({"page": page, "url": url, "to": new})
            return tag[:a.start(2)] + '"' + html.escape(new, quote=True) + '"' + tag[a.end(2):]
        return tag

    return _LINK_TOKEN.sub(on_token, text), done


def rewrite_links(site: str, built: set[str], repo_files: set[str], apply: bool) -> dict:
    """サイトの全 html で、リポジトリに在ってサイトに無い物へのリンクを GitHub の URL にする。"""
    files = walk_files(site)
    dirs = dirs_of(files)
    repo_dirs = dirs_of(repo_files) - {""}
    done: list[dict] = []
    n_html = 0
    for rel in files:
        if not rel.lower().endswith(HTML_EXT):
            continue
        n_html += 1
        full = os.path.join(site, *rel.split("/"))
        with open(full, "rb") as f:
            text = f.read().decode("utf-8", "surrogateescape")  # 読めないバイトも元のまま書き戻す
        new, hits = rewrite_page(rel, text, files, dirs, built, repo_files, repo_dirs)
        done += hits
        if hits and apply:
            with open(full, "wb") as f:
                f.write(new.encode("utf-8", "surrogateescape"))
    by_top: dict[str, int] = {}
    for d in done:
        top = d["to"][len(REPO_WEB) + 1:].split("/")[2]
        by_top[top] = by_top.get(top, 0) + 1
    return {
        "site": os.path.abspath(site),
        "applied": apply,
        "html_pages": n_html,
        "pages_changed": len({d["page"] for d in done}),
        "rewritten_count": len(done),
        "rewritten_by_top": dict(sorted(by_top.items(), key=lambda kv: (-kv[1], kv[0]))),
        "rewritten": done,
    }


# ---------------------------------------------------------------------------
# 門 4: ページの組み方(stylesheet・script・baseurl)
# ---------------------------------------------------------------------------

#: baseurl が repo 名に倒れたときの前置(https://<owner>.github.io/fullseye/ の形)。
BASEURL_FALLBACK_PREFIX = "/fullseye/"
#: 要約に「組み方の見本」を出すページ。
SAMPLE_PAGES = ("index.html", "view2026/index.html")
#: 門 4 でアイコンとして数える ``<link rel>`` の語(どれか 1 つを含めば数える。大文字小文字は区別しない)。
ICON_RELS = frozenset({"icon", "apple-touch-icon", "apple-touch-icon-precomposed"})


class _WiringParser(HTMLParser):
    """門 4 用: stylesheet とアイコンの href・script の src・``/fullseye/`` 前置の参照・見本の欄を集める。

    門 1 の ``_StrictParser`` とは別に持つ(stylesheet・script・アイコンだけを、属性の組で見る)。
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.wiring: list[tuple[str, str]] = []  # (種類, 生の URL)
        self.fullseye_prefixed: list[str] = []
        self.sample = {"stylesheet": [], "icon": [], "canonical": None, "og:url": None, "title": None,
                       "generator": None}
        self.base: str | None = None
        self._in_title = False
        self._title: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "base" and self.base is None and "href" in a:
            self.base = a["href"].strip()
        for name, value in attrs:
            if not value:
                continue
            urls = parse_srcset(value) if name in STRICT_SRCSET_ATTRS else (
                [value.strip()] if name in STRICT_URL_ATTRS else [])
            for u in urls:
                if u == BASEURL_FALLBACK_PREFIX.rstrip("/") or u.startswith(BASEURL_FALLBACK_PREFIX):
                    self.fullseye_prefixed.append(u)
        rel = a.get("rel", "").lower().split()
        if tag == "link" and "stylesheet" in rel and a.get("href"):
            self.wiring.append(("stylesheet", a["href"].strip()))
            self.sample["stylesheet"].append(a["href"].strip())
        if tag == "link" and "stylesheet" not in rel and ICON_RELS.intersection(rel) and a.get("href"):
            self.wiring.append(("icon", a["href"].strip()))
            self.sample["icon"].append(a["href"].strip())
        if tag == "link" and "canonical" in rel and self.sample["canonical"] is None:
            self.sample["canonical"] = a.get("href")
        if tag == "script" and a.get("src"):
            self.wiring.append(("script", a["src"].strip()))
        if tag == "meta":
            if a.get("property") == "og:url" and self.sample["og:url"] is None:
                self.sample["og:url"] = a.get("content")
            if a.get("name") == "generator" and self.sample["generator"] is None:
                self.sample["generator"] = a.get("content")
        if tag == "title" and self.sample["title"] is None:
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title = False
            self.sample["title"] = "".join(self._title).strip()

    def handle_data(self, data):
        if self._in_title:
            self._title.append(data)


def page_wiring(site: str, files: dict[str, int]) -> dict:
    """門 4: サイト内を指す stylesheet・script・アイコンが全部実在するか、``/fullseye/`` 前置のページが無いか。

    サイト内 = 相対・ルート相対・このサイトの絶対 URL(``strict_resolve`` が None でないもの)。
    ``?query`` と ``#fragment`` は外して、ファイルそのものが在ることを求める(ディレクトリでは足りない)。
    空を通さない: サイト内を指す stylesheet が 1 本も無いサイトは落とす(既定テーマの CSS が全ページに
    付くはずなので、0 本は組み方が壊れた印)。
    """
    missing = []
    internal = {"stylesheet": 0, "script": 0, "icon": 0}
    prefixed_pages = []
    samples = {}
    for rel in files:
        if not rel.lower().endswith(HTML_EXT):
            continue
        p = _WiringParser()
        p.feed(read_text(site, rel))
        p.close()
        for kind, url in p.wiring:
            tgt = strict_resolve_in_page(rel, url, p.base)
            if tgt is None:
                continue
            internal[kind] += 1
            if tgt not in files:
                missing.append({"page": rel, "kind": kind, "url": url, "target": tgt})
        if p.fullseye_prefixed:
            prefixed_pages.append({"page": rel, "first": p.fullseye_prefixed[0], "count": len(p.fullseye_prefixed)})
        if rel in SAMPLE_PAGES:
            samples[rel] = p.sample
    return {
        "wiring_internal_stylesheets": internal["stylesheet"],
        "wiring_internal_scripts": internal["script"],
        "wiring_internal_icons": internal["icon"],
        "wiring_missing": missing,
        "baseurl_prefixed_pages_count": len(prefixed_pages),
        "baseurl_prefixed_pages": prefixed_pages[:200],
        "build_samples": samples,
        "ok": not missing and not prefixed_pages and internal["stylesheet"] >= 1,
    }


# ---------------------------------------------------------------------------
# 門 7: 相談の欄(右下の「?」)がどのページに入るか
# ---------------------------------------------------------------------------

#: 欄の要素は ``<details class="vask" id="vask">``。欄のスクリプトは ``getElementById("vask")`` で探すので、
#: 1 ページに 2 個あると 2 個目は動かない。
ASK_ID = "vask"
ASK_CLASS = "vask"
#: 共通レイアウト(docs/_layouts/default.html)が欄を差し込むトップページ = {組んだサイトのページ: 欄の言語}。
#: 言語の一覧は道具に無かったのでここに書く(正本を持つ tools/gen_view2026_pages.py は import すると重い依存が
#: 付いてくる。この道具は配備の job で stdlib だけで動かす)。
ASK_TOP_PAGES = {
    "index.html": "ja", "README.en.html": "en", "README.zh.html": "zh", "README.tw.html": "tw",
    "README.ko.html": "ko", "README.de.html": "de",
}
#: 欄を本文に自分で持つ ViEW のページ: ``view2026/`` の直下(日本語)と、言語のディレクトリの下の index・more。
ASK_VIEW_LANGS = ("en", "zh", "tw", "ko", "de", "hi", "fr")
ASK_VIEW_PAGES = tuple(f"view2026/{sub}{name}.html" for sub in ("", *(lang + "/" for lang in ASK_VIEW_LANGS))
                       for name in ("index", "more"))
#: 欄の正本の写し(tools/gen_view2026_pages.py の生成物)の、``--source-docs`` からのパス。
ASK_INCLUDE = "_includes/ask/{lang}.html"
#: トップページの ``<head>`` の ``<style>`` に在るはずの、欄の様式の印(docs/_includes/ask/head.html の欄の規則の頭)。
ASK_STYLE_MARK = ".vask{"
#: ``ops/`` の下のページ(op の索引・op のヘルプ・ガイド)は欄を埋め込まず、共通のスクリプトと様式を読み込む。
#: 言語は共通レイアウト(docs/_layouts/default.html)と同じ決め方: 経路に ``.<lang>.`` が在ればその言語、無ければ ja。
ASK_OPS_DIR = "ops/"
ASK_OPS_LANGS = ("ja", "en", "zh", "tw", "ko", "de", "hi")
ASK_ASSET_CSS = "assets/ask/ask.css"
ASK_ASSET_JS = "assets/ask/{lang}.js"
_ASK_JS_RE = re.compile(r"(?:^|/)assets/ask/([^/]+)\.js$")
_ASK_CSS_RE = re.compile(r"(?:^|/)assets/ask/ask\.css$")
#: 報告(JSON・要約・stderr)に載せる、門 7 に引っかかったものの上限(全ページに欄が入ると数千件になる)。
#: 件数は ``ask_problems_count`` に全部数える。欄を持つはずのページの分を先に並べるので、切れるのは「ほかのページ」の分。
ASK_PROBLEMS_SHOWN = 200


class _AskParser(HTMLParser):
    """門 7 用: 相談の欄と、その見出しと、``<head>`` の中の欄の様式を読む。

    欄 = ``id`` が ``vask`` で ``class`` に ``vask`` の語を持つ ``<details>``。html.parser がタグとして読んだもの
    だけを数える(スクリプトの中の ``getElementById("vask")`` や注釈の中の文字は数えない)。
    見出し = 欄の中の最初の ``<summary>`` の ``title``・``aria-label`` と、最初の ``<p><b>…</b>`` の文字。
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.boxes: list[dict] = []  # 欄ごとの {"title", "label", "heading"}(読めた物だけ)
        self.head_style = False  # <head> の中の <style> に ASK_STYLE_MARK が在る
        self._box: dict | None = None  # いま中にいる欄
        self._depth = 0  # その欄から数えた <details> の入れ子
        self._after_p = False  # 直前に読んだタグが <p> の開始(間に空白以外の文字が無い)
        self._heading: list[str] | None = None  # 見出しの <b> の中の文字(読んでいる間だけ)
        self._in_head = False
        self._style: list[str] | None = None  # <head> の中の <style> の本文(読んでいる間だけ)
        self.scripts: list[str] = []  # 読み込んでいる欄のスクリプト assets/ask/<名前>.js の <名前>(出てきた順)
        self.css_head = 0  # <head> の中の、欄の様式 assets/ask/ask.css の読み込みの本数
        self.css_body = 0  # <head> の外の同じ読み込みの本数

    def headings(self) -> list[tuple[str, str, str]]:
        """欄ごとの見出し ``(summary の title, aria-label, <p><b> の文字)``。読めなかった所は空文字。"""
        return [(b.get("title", ""), b.get("label", ""), b.get("heading", "")) for b in self.boxes]

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "script" and a.get("src"):
            m = _ASK_JS_RE.search(a["src"].split("#", 1)[0].split("?", 1)[0])
            if m:
                self.scripts.append(m.group(1))
        elif (tag == "link" and "stylesheet" in a.get("rel", "").lower().split()
              and _ASK_CSS_RE.search(a.get("href", "").split("#", 1)[0].split("?", 1)[0])):
            if self._in_head:
                self.css_head += 1
            else:
                self.css_body += 1
        if tag == "head":
            self._in_head = True
        elif tag == "body":
            self._in_head = False
        elif tag == "style" and self._in_head:
            self._style = []
        if tag == "details" and a.get("id") == ASK_ID and ASK_CLASS in a.get("class", "").split():
            self._box = {}
            self.boxes.append(self._box)
            self._depth = 1
        elif self._box is not None:
            if tag == "details":
                self._depth += 1
            elif tag == "summary" and "title" not in self._box:
                self._box["title"] = a.get("title", "").strip()
                self._box["label"] = a.get("aria-label", "").strip()
            elif tag == "b" and self._after_p and "heading" not in self._box:
                self._heading = []
        self._after_p = tag == "p"

    def handle_endtag(self, tag):
        if tag == "head":
            self._in_head = False
        elif tag == "style" and self._style is not None:
            self.head_style = self.head_style or ASK_STYLE_MARK in "".join(self._style)
            self._style = None
        if self._box is not None:
            if tag == "b" and self._heading is not None:
                self._box["heading"] = "".join(self._heading).strip()
                self._heading = None
            elif tag == "details":
                self._depth -= 1
                if self._depth == 0:
                    self._box = None
                    self._heading = None
        self._after_p = False

    def handle_data(self, data):
        if self._style is not None:
            self._style.append(data)
        if self._heading is not None:
            self._heading.append(data)
        if data.strip():
            self._after_p = False


def read_ask(text: str) -> tuple[list[tuple[str, str, str]], bool]:
    """html の文字列から、欄ごとの見出し ``(summary の title, aria-label, <p><b> の文字)`` の一覧と、
    ``<head>`` の中に欄の様式が在るかを返す。読めなかった見出しは空文字。

    組んだページと、欄の正本の写し(``_includes/ask/<lang>.html``)の両方をこれで読む
    (文言を道具に写して持たない。写しを直せば門も付いてくる)。
    """
    p = read_ask_page(text)
    return p.headings(), p.head_style


def read_ask_page(text: str) -> _AskParser:
    """html の文字列を門 7 の読み方で読んだもの(欄・head の様式・欄のスクリプトと様式の読み込み)。"""
    p = _AskParser()
    p.feed(text)
    p.close()
    return p


def ask_ops_lang(rel: str) -> str:
    """``ops/`` の下のページの欄の言語。共通レイアウトと同じ決め方(経路に ``.<lang>.`` が在ればその言語、無ければ ja)。"""
    for lang in ASK_OPS_LANGS[1:]:
        if f".{lang}." in rel:
            return lang
    return ASK_OPS_LANGS[0]


def _ask_show(heading: tuple[str, str, str]) -> str:
    """失敗の文に出す見出し(title・aria-label・``<p><b>`` が同じ文なら 1 つにまとめる)。"""
    return " / ".join(f"「{s}」" for s in dict.fromkeys(heading))


def ask_source_headings(source_docs: str, src_files) -> tuple[dict[str, tuple[str, str, str]], list[dict]]:
    """``--source-docs`` の ``_includes/ask/<lang>.html`` から読んだ ``{言語: 見出し}`` と、読めなかったものの一覧。

    写しが無い・欄がちょうど 1 個でない・見出しのどれかが空・ほかの言語と同じ見出し、はどれも問題に数える
    (空の見出しどうしが一致して通る形と、言語を取り違えても見分けられない形を作らない)。
    """
    want: dict[str, tuple[str, str, str]] = {}
    problems: list[dict] = []
    for lang in ASK_TOP_PAGES.values():
        rel = ASK_INCLUDE.format(lang=lang)
        if rel not in src_files:
            problems.append({"page": rel, "problem": "--source-docs に無い(欄の見出しの正本を読めない)"})
            continue
        boxes, _head_style = read_ask(read_text(source_docs, rel))
        if len(boxes) != 1 or not all(boxes[0]):
            problems.append({"page": rel, "problem": f"欄の見出しを読めない(欄 {len(boxes)} 個。欄は 1 個で、"
                             "<summary> の title・aria-label と <p><b> の文字がどれも空でないこと)"})
            continue
        same = [k for k, v in want.items() if v == boxes[0]]
        if same:
            problems.append({"page": rel, "problem": f"見出し{_ask_show(boxes[0])}が {same[0]} の物と同じ"
                             "(言語を取り違えても見分けられない)"})
            continue
        want[lang] = boxes[0]
    return want, problems


def ask_placement(site: str, files: dict[str, int], source_docs: str, src_files) -> dict:
    """門 7: 相談の欄が、入るべきページにちょうど 1 個ずつ在り、ほかのページには無いこと。

    共通レイアウトの Liquid(どのページに・どの言語の欄を差し込むか)は手元で実行できず、repo の側の試験は
    レイアウトの文字列しか見られない。組んだサイトの側で数える(2026-11-30 の公開前レビューの指摘 4)。

    - トップページ(``ASK_TOP_PAGES``): 欄がちょうど 1 個。その見出しが、``source_docs`` の
      ``_includes/ask/<lang>.html`` を同じ読み方(``read_ask``)で読んだ見出しと一致する。``<head>`` の中に
      欄の様式(``ASK_STYLE_MARK`` を含む ``<style>``)が在る。
    - ViEW のページ(``ASK_VIEW_PAGES``): 欄がちょうど 1 個(本文に自分で持つ分。レイアウトが足すと 2 個になる)。
    - ほかの全ページ: 0 個。
    - トップページのほかのページ(ViEW のページも): ``<head>`` の中に欄の様式が無い(ViEW のページは様式を本文に
      持つ。head-custom.html の条件が外れると、body の余白などの規則が全ページの head に入る。欄と同じ型の壊れ方)。
    - 範囲を黙って縮めない: 上の 22 ページのどれかがサイトに無ければ落とす(無いページを 0 個で通さない)。
    - ``ops/`` の下のページ(``ASK_OPS_DIR``): 欄は埋め込まない(上の「ほかの全ページ: 0 個」のまま)。代わりに、
      その言語(``ask_ops_lang``)の欄のスクリプト ``assets/ask/<lang>.js`` をちょうど 1 本、様式
      ``assets/ask/ask.css`` を ``<head>`` にちょうど 1 本読み込む。``ops/`` の下でないページは、どちらも読み込まない。
    - ``ops/`` の下も docs の側から数える: ``source_docs`` の ``ops/`` の下の md 1 本につき、組んだページが 1 本在る。
      読み込む 8 本(様式 1 + 言語ごとのスクリプト 7)がサイトに在り、``source_docs`` の物と同じ中身。
    """
    want, problems = ask_source_headings(source_docs, src_files)
    lang_of = {v: k for k, v in want.items()}  # 見出し → 言語(取り違えた相手を失敗の文に出す)
    stray: list[dict] = []  # 欄を持たないはずのページの分(数千件になりうるので、報告では後ろに並べる)
    ops_problems: list[dict] = []  # ops/ の下のページの分(約 4,000 ページ。トップページと ViEW の分の後ろに並べる)
    n_boxes = n_top = n_view = n_stray = n_ops = n_ops_src = 0
    for rel in files:
        if not rel.lower().endswith(HTML_EXT):
            continue
        page = read_ask_page(read_text(site, rel))
        boxes, head_style = page.headings(), page.head_style
        n_boxes += len(boxes)
        mine: list[str] = []  # このページが引っかかった理由
        if rel in ASK_TOP_PAGES:
            n_top += 1
            lang = ASK_TOP_PAGES[rel]
            if len(boxes) != 1:
                mine.append(f"欄が {len(boxes)} 個(トップページにはちょうど 1 個)")
            elif lang in want and boxes[0] != want[lang]:
                other = lang_of.get(boxes[0])
                mine.append(f"欄の見出しが {lang} の物でない: {_ask_show(boxes[0])}"
                            + (f"(= {other} の見出し)" if other else "")
                            + f"。{ASK_INCLUDE.format(lang=lang)} の見出しは{_ask_show(want[lang])}")
            if not head_style:
                mine.append(f"<head> の中に欄の様式({ASK_STYLE_MARK} を含む <style>)が無い")
        else:
            if rel in ASK_VIEW_PAGES:
                n_view += 1
                if len(boxes) != 1:
                    mine.append(f"欄が {len(boxes)} 個(ViEW のページにはちょうど 1 個)")
            elif boxes:
                n_stray += 1
                mine.append(f"欄が {len(boxes)} 個(欄を持たないはずのページ)")
            if head_style:
                mine.append(f"<head> の中に欄の様式({ASK_STYLE_MARK} を含む <style>)が在る(head に入るのはトップページだけ)")
        is_ops = rel.startswith(ASK_OPS_DIR)
        if is_ops:
            n_ops += 1
            lang = ask_ops_lang(rel)
            if page.scripts != [lang]:
                got = "、".join(ASK_ASSET_JS.format(lang=s) for s in page.scripts) or "無い"
                mine.append(f"欄のスクリプトの読み込みが {got}(ops/ の下のページには "
                            f"{ASK_ASSET_JS.format(lang=lang)} がちょうど 1 本)")
            if (page.css_head, page.css_body) != (1, 0):
                mine.append(f"欄の様式 {ASK_ASSET_CSS} の読み込みが <head> に {page.css_head} 本・<head> の外に "
                            f"{page.css_body} 本(ops/ の下のページには <head> にちょうど 1 本)")
        elif page.scripts or page.css_head or page.css_body:
            mine.append("欄のスクリプトか様式(assets/ask/)を読み込んでいる(読み込むのは ops/ の下のページだけ)")
        expected = rel in ASK_TOP_PAGES or rel in ASK_VIEW_PAGES
        (problems if expected else ops_problems if is_ops else stray).extend({"page": rel, "problem": why} for why in mine)
    for rel in (*ASK_TOP_PAGES, *ASK_VIEW_PAGES):
        if rel not in files:
            problems.append({"page": rel, "problem": "サイトに無い(欄を持つはずのページ)"})
    # ops/ の下は docs の側から数える: md 1 本につき、組んだページが 1 本(無いページを「読み込み 0 本」で通さない)。
    for src in sorted(src_files):
        if src.startswith(ASK_OPS_DIR) and src.lower().endswith(".md"):
            n_ops_src += 1
            built = src[:-len(".md")] + ".html"
            if built not in files:
                ops_problems.append({"page": built, "problem": f"サイトに無い(--source-docs の {src} から組まれるはずのページ)"})
    # 読み込む物そのもの: サイトに在り、docs の物(tools/gen_view2026_pages.py の生成物)と同じ中身。
    if n_ops or n_ops_src:
        for rel in (ASK_ASSET_CSS, *(ASK_ASSET_JS.format(lang=lang) for lang in ASK_OPS_LANGS)):
            if rel not in src_files:
                problems.append({"page": rel, "problem": "--source-docs に無い(ops/ の下のページが読み込む物の正本)"})
            elif rel not in files:
                problems.append({"page": rel, "problem": "サイトに無い(ops/ の下のページが読み込む)"})
            elif read_text(site, rel) != read_text(source_docs, rel):
                problems.append({"page": rel, "problem": "サイトの物が --source-docs の物と違う"})
    problems += ops_problems
    problems += stray
    return {
        "ask_top_pages_found": n_top,
        "ask_view_pages_found": n_view,
        "ask_ops_pages_found": n_ops,
        "ask_ops_sources": n_ops_src,
        "ask_boxes": n_boxes,
        "ask_stray_pages_count": n_stray,
        "ask_problems_count": len(problems),
        "ask_problems": problems[:ASK_PROBLEMS_SHOWN],
        "ok": not problems,
    }


def read_list(path: str) -> set[str]:
    """``snapshot`` が書いた一覧(1 行 1 パス)を読む。空の一覧は誤りとして拒む(空を通さない)。"""
    try:
        with open(path, encoding="utf-8") as f:
            out = {ln.rstrip("\n") for ln in f if ln.strip()}
    except OSError as e:
        raise SiteError(f"一覧が読めない: {path}: {e}") from e
    if not out:
        raise SiteError(f"一覧が空: {path}")
    return out


def _refuse_nested(site: str, source_docs: str) -> None:
    """``--site`` と ``--source-docs`` が同じか、片方がもう片方の中なら誤り(終了コード 2)。

    組んだサイトそのものを真値に渡すと、prune の後に残ったものが真値になり門 1 が空を通す
    (2026-11-11 の R3)。
    """
    a = os.path.normcase(os.path.realpath(site))
    b = os.path.normcase(os.path.realpath(source_docs))
    try:
        common = os.path.commonpath([a, b])
    except ValueError:  # 別のドライブ
        return
    if common in (a, b):
        raise SiteError(f"--source-docs と --site が同じか、片方がもう片方の中にある: {site} / {source_docs}。"
                        "--source-docs には repo の docs を渡す")


def run_check(site: str, source_docs: str, max_bytes: int, min_pages: int, min_kept_assets: int,
              built: set[str] | None = None, repo_files: set[str] | None = None) -> dict:
    """``built`` = 組んだ直後(prune の前)のサイトのファイル一覧(``snapshot``)。

    門 1 の真値は repo(``source_docs``)。ただし ``built`` を渡すと、repo にあっても Jekyll が
    **元から配信しない**もの(``_`` で始まる名前など。prune の前のサイトにも無い)は、門 1 ではなく
    ``not_built_assets`` に数える(prune が起こした欠けではないので)。``built`` は os.walk の一覧で、
    prune の読み方の結果ではない。

    門 5: **repo にも無い** assets への参照(``broken_asset_links``)が 1 件でもあれば落とす(2026-11-11、
    PR #303 の Pages の run の実物で 0 件と確かめてから門に上げた)。切り分けは 1 本の参照につき 1 か所:
    repo にある assets を prune が消したもの(組んだ直後には在った)は門 1、repo にあるが組んだ直後の
    サイトにも無いもの(Jekyll が配信しない ``_`` 始まりの名前)は ``not_built_assets``(報告だけ)、
    どこにも無いものだけが門 5。二重には数えない。

    門 6 は assets 以外の解決できない内部リンクの全部、門 8 はそのうち ``repo_files``(リポジトリの全ファイル)にも無い物。
    ``repo_files`` が無ければ見分けられないので、全部を門 8 にも数える。

    門 7(相談の欄がどのページに入るか)は ``ask_placement``。見出しの真値は ``source_docs`` の
    ``_includes/ask/<lang>.html``(組んだサイトの側には無い。Jekyll は ``_includes`` を配信しない)。
    """
    _refuse_nested(site, source_docs)
    files = walk_files(site)
    src_files = walk_files(source_docs)
    n_src_assets = sum(1 for q in src_files if q.startswith(ASSETS_PREFIX))
    if n_src_assets < min_kept_assets:
        raise SiteError(f"--source-docs の {ASSETS_PREFIX} が {n_src_assets} 本(床 {min_kept_assets} 未満)。"
                        "repo の docs を渡しているか確かめる")
    if built is not None and not set(files) <= built:
        extra = sorted(set(files) - built)
        raise SiteError(f"--built-list に無いファイルがサイトにある({len(extra)} 本、例 {extra[0]})。"
                        "一覧は prune の前の同じサイトで取ったものか")
    dirs = dirs_of(files)
    src_dirs = dirs_of(src_files)
    built_dirs = dirs_of(built) if built is not None else None
    refs, n_html = strict_references(site, files)
    missing = []
    not_built = []
    broken = []
    for src, url, tgt in refs:
        if tgt.startswith(ASSETS_PREFIX):
            if _resolve_file(tgt, files, dirs):
                continue
            item = {"page": src, "url": url, "target": tgt}
            in_src = _resolve_file(tgt, src_files, src_dirs)
            if built is not None:
                in_built = _resolve_file(tgt, built, built_dirs)
                if in_built:
                    missing.append(item)  # 組んだ直後は解決できた = prune が消した
                elif in_src and _not_served_name(in_src):
                    not_built.append(item)  # repo にあるが Jekyll が元から配信しない名前
                elif in_src:
                    missing.append(item)  # repo にあり配信される名前なのに組んだ直後にも無い = 疑わしい
                else:
                    broken.append(item)  # どこにも無い(元から切れている)
            elif in_src:
                missing.append(item)
            else:
                broken.append(item)
        elif not _resolves_in(tgt, files, dirs):
            broken.append({"page": src, "url": url, "target": tgt})
    kept_assets = sum(1 for p in files if p.startswith(ASSETS_PREFIX))
    total = sum(files.values())
    tar_headers = len(files) * TAR_HEADER_BYTES
    total_est = total + tar_headers
    gates = {
        "gate1_assets_present": not missing,
        "gate2_size": total_est <= max_bytes,
        "gate3_min_pages": n_html >= min_pages,
        "gate3_min_kept_assets": kept_assets >= min_kept_assets,
    }
    wiring = page_wiring(site, files)
    gates["gate4_page_wiring"] = wiring.pop("ok")
    broken_assets = [b for b in broken if b["target"].startswith(ASSETS_PREFIX)]
    gates["gate5_no_broken_asset_links"] = not broken_assets
    others = [b for b in broken if not b["target"].startswith(ASSETS_PREFIX)]  # assets の分は門 5 が数える
    gates["gate6_internal_link_ratchet"] = len(others) <= MAX_BROKEN_INTERNAL_LINKS
    in_repo = (repo_files | dirs_of(repo_files)) if repo_files is not None else set()
    nowhere = [b for b in others if repo_path(b["page"], b["url"]) not in in_repo]
    gates["gate8_no_links_to_nowhere"] = len(nowhere) <= MAX_BROKEN_NOWHERE_LINKS
    ask = ask_placement(site, files, source_docs, src_files)
    gates["gate7_ask_placement"] = ask.pop("ok")
    return {
        **wiring,
        **ask,
        "site": os.path.abspath(site),
        "html_pages": n_html,
        "strict_references": len(refs),
        "strict_asset_references": sum(1 for _s, _u, t in refs if t.startswith(ASSETS_PREFIX)),
        "kept_assets": kept_assets,
        "kept_assets_bytes": sum(v for p, v in files.items() if p.startswith(ASSETS_PREFIX)),
        "site_bytes": total,
        "tar_header_estimate_bytes": tar_headers,
        "site_bytes_with_tar_headers": total_est,
        "max_bytes": max_bytes,
        "margin_bytes": max_bytes - total_est,
        "min_pages": min_pages,
        "min_kept_assets": min_kept_assets,
        "missing_assets": missing,
        "built_list_used": built is not None,
        "not_built_assets_count": len(not_built),
        "not_built_assets": not_built,
        "broken_internal_links_count": len(broken),
        "broken_asset_links_count": sum(1 for b in broken if b["target"].startswith(ASSETS_PREFIX)),
        "broken_internal_links": broken,
        "repo_list_used": repo_files is not None,
        "broken_nowhere_links_count": len(nowhere),
        "broken_nowhere_links": nowhere,
        "broken_asset_links": broken_assets[:200],
        "gates": gates,
        "ok": all(gates.values()),
    }


# ---------------------------------------------------------------------------
# 報告
# ---------------------------------------------------------------------------

def _mib(n: int) -> str:
    return f"{n / 1048576:,.1f} MiB"


def prune_summary(rep: dict) -> str:
    mode = "消した" if rep.get("applied") else "消す予定(--apply 無し、何も消していない)"
    return "\n".join([
        "## Pages: 参照されない assets を配備物から外す(prune)",
        "",
        f"- 読んだテキスト {rep['texts_read']:,} 本(うち html {rep['html_pages']:,} ページ)",
        f"- 残した assets {rep['kept_assets']:,} 本 / {_mib(rep['kept_assets_bytes'])}",
        f"- {mode} assets {rep['removed_assets']:,} 本 / {_mib(rep['removed_assets_bytes'])}",
        f"- サイトの総量 {_mib(rep['site_bytes_before'])} → {_mib(rep['site_bytes_after'])}",
        f"- 所要 {rep['seconds']:.1f} 秒",
        "",
    ])


def links_summary(rep: dict) -> str:
    by = "、".join(f"`{k}` {v:,}" for k, v in rep["rewritten_by_top"].items())
    return "\n".join([
        "## Pages: サイトに無い物へのリンクを GitHub の URL に" + ("書き換えた" if rep["applied"] else "書き換える計画"),
        "",
        f"- {rep['rewritten_count']:,} 本({rep['pages_changed']:,} / {rep['html_pages']:,} ページ): {by or 'なし'}",
        f"- 所要 {rep['seconds']:.1f} 秒",
        "",
    ])


def check_summary(rep: dict) -> str:
    g = rep["gates"]
    mark = {True: "通過", False: "**落ちた**"}
    lines = [
        "## Pages: 外した後のサイトの検査(check)",
        "",
        f"- 門 1 repo にある assets への参照が全部サイトに在る: {mark[g['gate1_assets_present']]}"
        f"(欠け {len(rep['missing_assets'])} 件 / assets への参照 {rep['strict_asset_references']:,} 件)",
        f"- 門 2 総量 {rep['site_bytes']:,} B + tar の見出しの見積もり {rep['tar_header_estimate_bytes']:,} B"
        f" = {rep['site_bytes_with_tar_headers']:,} B ≤ {rep['max_bytes']:,} B: {mark[g['gate2_size']]}"
        f"(1 GB まで残り {_mib(rep['margin_bytes'])} = {100 * rep['margin_bytes'] / rep['max_bytes']:.1f} %)",
        f"- 門 3 html {rep['html_pages']:,} ≥ {rep['min_pages']:,}: {mark[g['gate3_min_pages']]}"
        f" / 残った assets {rep['kept_assets']:,} ≥ {rep['min_kept_assets']:,}: {mark[g['gate3_min_kept_assets']]}",
        f"- 門 4 サイト内の stylesheet・script・アイコンが全部在り、`/fullseye/` 前置のページが無い: "
        f"{mark[g['gate4_page_wiring']]}"
        f"(stylesheet {rep['wiring_internal_stylesheets']:,} 本・script {rep['wiring_internal_scripts']:,} 本・"
        f"アイコン {rep['wiring_internal_icons']:,} 本、"
        f"欠け {len(rep['wiring_missing'])} 件、`/fullseye/` 前置 {rep['baseurl_prefixed_pages_count']} ページ)",
        f"- 門 5 repo にも無い assets への参照が 0 件: {mark[g['gate5_no_broken_asset_links']]}"
        f"({rep['broken_asset_links_count']:,} 件"
        + "".join(f"、`{b['page']}` → `{b['url']}`" for b in rep["broken_asset_links"][:3]) + ")",
        f"- 門 6 assets 以外の解決できない内部リンク {rep['broken_internal_links_count'] - rep['broken_asset_links_count']:,} 件 ≤ "
        f"{MAX_BROKEN_INTERNAL_LINKS:,} 件: {mark[g['gate6_internal_link_ratchet']]}",
        f"- 門 8 そのうちリポジトリにも無い所へのリンク {rep['broken_nowhere_links_count']:,} 件 ≤ "
        f"{MAX_BROKEN_NOWHERE_LINKS:,} 件: {mark[g['gate8_no_links_to_nowhere']]}"
        + "".join(f"、`{b['page']}` → `{b['url']}`" for b in rep["broken_nowhere_links"][:3]),
        f"- 門 7 相談の欄がトップページ {len(ASK_TOP_PAGES)} 本(その言語の見出し・head の様式つき)と ViEW の "
        f"{len(ASK_VIEW_PAGES)} ページにちょうど 1 個ずつ、ほかのページに 0 個(head の様式もトップページだけ): "
        f"{mark[g['gate7_ask_placement']]}"
        f"(サイトに在るトップページ {rep['ask_top_pages_found']}/{len(ASK_TOP_PAGES)}・"
        f"ViEW {rep['ask_view_pages_found']}/{len(ASK_VIEW_PAGES)}、欄 {rep['ask_boxes']:,} 個、"
        f"ほかのページで欄を持つもの {rep['ask_stray_pages_count']:,} ページ、"
        f"引っかかったもの {rep['ask_problems_count']:,} 件)",
        f"- 門 7(続き)ops/ の下のページ(op の索引・op のヘルプ・ガイド)は、その言語の欄のスクリプトと様式を "
        f"1 本ずつ読み込み、ほかのページは読み込まない(ops/ の下の html {rep['ask_ops_pages_found']:,} ページ、"
        f"docs の md {rep['ask_ops_sources']:,} 本)",
        f"- 報告だけ: repo にあるが組んだ直後のサイトにも無い assets への参照(Jekyll が配信しない名前)"
        f" {rep['not_built_assets_count']:,} 件",
        f"- 所要 {rep['seconds']:.1f} 秒",
        "",
    ]
    lines.append("### 組み方の見本(legacy の値と見比べる)")
    for page in SAMPLE_PAGES:
        smp = rep["build_samples"].get(page)
        if smp is None:
            lines.append(f"- `{page}`: (サイトに無い)")
            continue
        lines.append(f"- `{page}` stylesheet: {', '.join('`%s`' % h for h in smp['stylesheet']) or '(無し)'}")
        lines.append(f"- `{page}` icon: {', '.join('`%s`' % h for h in smp['icon']) or '(無し)'}")
        for key in ("canonical", "og:url", "title", "generator"):
            lines.append(f"- `{page}` {key}: `{smp[key]}`")
    lines.append("")
    if rep["wiring_missing"] or rep["baseurl_prefixed_pages"]:
        lines.append("### 門 4 に引っかかったもの")
        for m in rep["wiring_missing"][:100]:
            lines.append(f"- `{m['page']}` の {m['kind']} `{m['url']}` が無い(`{m['target']}`)")
        for m in rep["baseurl_prefixed_pages"][:100]:
            lines.append(f"- `{m['page']}` に `/fullseye/` 前置の参照 {m['count']} 本(例 `{m['first']}`)")
        lines.append("")
    if rep["ask_problems"]:
        lines.append("### 門 7 に引っかかったもの(ページ: 理由)")
        for m in rep["ask_problems"][:100]:
            lines.append(f"- `{m['page']}`: {m['problem']}")
        if rep["ask_problems_count"] > 100:
            lines.append(f"- …ほか {rep['ask_problems_count'] - 100:,} 件")
        lines.append("")
    if rep["broken_asset_links"]:
        lines.append("### 門 5: repo にも無い assets への参照(参照元のページ → 参照)")
        for b in rep["broken_asset_links"]:
            lines.append(f"- `{b['page']}` → `{b['url']}`(`{b['target']}`)")
        lines.append("")
    if rep["missing_assets"]:
        lines.append("### 欠けた assets(参照元のページ → 参照)")
        for m in rep["missing_assets"][:200]:
            lines.append(f"- `{m['page']}` → `{m['url']}`(`{m['target']}`)")
        lines.append("")
    return "\n".join(lines)


def _write_reports(rep: dict, summary: str, args) -> None:
    if args.report_json:
        with open(args.report_json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    if args.summary_md:
        with open(args.summary_md, "a", encoding="utf-8") as f:
            f.write(summary + "\n")
    print(summary)


def _positive_int(s: str) -> int:
    v = int(s)
    if v < 1:
        raise argparse.ArgumentTypeError("1 以上を渡す(0 では床にならない)")
    return v


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prune", help="参照されない articles/assets/** を外す(緩い読み方)")
    p.add_argument("--site", required=True)
    p.add_argument("--apply", action="store_true", help="実際に消す(無ければ数えるだけ)")
    p.add_argument("--report-json")
    p.add_argument("--summary-md", help="人が読む要約を追記するファイル($GITHUB_STEP_SUMMARY など)")
    p.add_argument("--list", action="store_true", help="消す(消した)ファイルを 1 行ずつ出す")

    n = sub.add_parser("snapshot", help="組んだ直後のサイトのファイル一覧を書く(check --built-list 用)")
    n.add_argument("--site", required=True)
    n.add_argument("--out", required=True)

    k = sub.add_parser("links", help="リポジトリに在ってサイトに無い物へのリンクを GitHub の URL にする")
    k.add_argument("--site", required=True)
    k.add_argument("--built-list", required=True, help="snapshot の一覧(prune が消した物を書き換えないため)")
    k.add_argument("--repo-list", required=True, help="git ls-tree -r -z --name-only HEAD の出力")
    k.add_argument("--apply", action="store_true", help="実際に書き換える(無ければ数えるだけ)")
    k.add_argument("--report-json")
    k.add_argument("--summary-md")

    c = sub.add_parser("check", help="外した後のサイトを検める(厳密な読み方、門 1〜8)")
    c.add_argument("--site", required=True)
    c.add_argument("--source-docs", required=True, help="repo の docs(門 1 の真値)")
    c.add_argument("--max-bytes", required=True, type=_positive_int)
    c.add_argument("--min-pages", required=True, type=_positive_int)
    c.add_argument("--min-kept-assets", required=True, type=_positive_int)
    c.add_argument("--built-list", help="snapshot の一覧(prune の前)。元から配信されない assets を門 1 から分ける")
    c.add_argument("--repo-list", help="git ls-tree -r -z --name-only HEAD の出力(門 8 でリポジトリに在る物を分ける)")
    c.add_argument("--report-json")
    c.add_argument("--summary-md")

    args = ap.parse_args(argv)
    t0 = time.monotonic()
    try:
        if args.cmd == "prune":
            rep = plan_prune(args.site)
            rep["applied"] = bool(args.apply)
            if args.apply:
                apply_prune(args.site, rep["remove"])
                after = walk_files(args.site)
                rep["site_bytes_after"] = sum(after.values())
            rep["seconds"] = time.monotonic() - t0
            if args.list:
                for r in rep["remove"]:
                    print(r)
            _write_reports(rep, prune_summary(rep), args)
            return 0
        if args.cmd == "snapshot":
            listing = sorted(walk_files(args.site))
            if not listing:
                raise SiteError(f"サイトが空: {args.site}")
            with open(args.out, "w", encoding="utf-8", newline="\n") as f:
                f.write("".join(p + "\n" for p in listing))
            print(f"snapshot: {len(listing):,} files -> {args.out}")
            return 0
        if args.cmd == "links":
            rep = rewrite_links(args.site, read_list(args.built_list), read_repo_list(args.repo_list), args.apply)
            rep["seconds"] = time.monotonic() - t0
            _write_reports(rep, links_summary(rep), args)
            return 0
        built = read_list(args.built_list) if args.built_list else None
        repo_files = read_repo_list(args.repo_list) if args.repo_list else None
        rep = run_check(args.site, args.source_docs, args.max_bytes, args.min_pages, args.min_kept_assets, built,
                        repo_files)
        rep["seconds"] = time.monotonic() - t0
        _write_reports(rep, check_summary(rep), args)
        if not rep["ok"]:
            for m in rep["missing_assets"]:
                print(f"MISSING {m['page']} -> {m['url']} ({m['target']})", file=sys.stderr)
            for b in rep["broken_asset_links"]:
                print(f"BROKEN_ASSET {b['page']} -> {b['url']} ({b['target']})", file=sys.stderr)
            if not (rep["gates"]["gate6_internal_link_ratchet"] and rep["gates"]["gate8_no_links_to_nowhere"]):
                for b in rep["broken_internal_links"][:50]:
                    print(f"BROKEN_LINK {b['page']} -> {b['url']} ({b['target']})", file=sys.stderr)
            for m in rep["wiring_missing"]:
                print(f"WIRING {m['page']} {m['kind']} -> {m['url']} ({m['target']})", file=sys.stderr)
            for m in rep["baseurl_prefixed_pages"]:
                print(f"BASEURL {m['page']} -> {m['first']}", file=sys.stderr)
            for m in rep["ask_problems"]:
                print(f"ASK {m['page']}: {m['problem']}", file=sys.stderr)
            if rep["ask_problems_count"] > len(rep["ask_problems"]):
                print(f"ASK …ほか {rep['ask_problems_count'] - len(rep['ask_problems']):,} 件", file=sys.stderr)
            return 1
        return 0
    except SiteError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
