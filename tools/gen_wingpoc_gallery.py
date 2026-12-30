# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""gen_wingpoc_gallery — PoC シリーズの「展示館」記事(ja / en)を**データから**組み立てる。

    py -3.11 tools/gen_wingpoc_gallery.py            # 翼 + 記事 + サムネを生成
    py -3.11 tools/gen_wingpoc_gallery.py --check    # 生成物が最新かだけ確かめる(exit 1 = 要再生成)

**単一真実源**は 2 つ:

1. ``docs/articles/exhibits/poc_captions.json`` —— 展示室(wing)・展示(exhibit)ごとの
   題とキャプション(ja / en)・数字の出所・追加日・使う図。**新しい PoC を足すときは
   ここに 1 エントリ足して再生成するだけ**(ユーザー方針 2026-09-07「PoC も記事も
   どんどん増やす。追加しやすい構成で」)。
2. ``docs/articles/assets/poc/<poc_id>/figures.json`` —— その PoC を
   ``FULLSEYE_FIGURE_DIR`` 付きで走らせたときの図(examplefig が書く)。**図は PoC
   スクリプト自身の出力**で、記事のために別に描かない(モックアップ禁止)。

生成物:

* ``docs/articles/exhibits/wingpoc.ja.md`` / ``wingpoc.en.md`` —— 展示館の翼(他の翼と同じ
  形式: ``## N. 題`` / 画像(サムネ → クリックで等倍)/ 斜体キャプション / 静止サムネと
  生成元の HTML コメント)。
* ``docs/articles/fullseye_poc_museum_qiita_ja.md`` / ``_en.md`` —— Qiita に出す記事本体
  (入口ホール + 「最近の追加」+ 翼 + 閉館の挨拶)。
* ``docs/articles/assets/poc/<poc_id>/<fig>_720.jpg`` —— 幅 720 px の JPEG サムネ(q92)。

規律(fail-closed): キャプションの無い展示・図の無い展示・存在しない PoC id・ローカルパス
が混ざれば生成せずに落ちる。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import io
import json
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "tools"))
from exhibit_glossary import glossary_line, load_glossary
from md_prose_links import escape as escape_prose_links
import share_alike

EXHIBITS = os.path.join(_ROOT, "docs", "articles", "exhibits")
ASSETS = os.path.join(_ROOT, "docs", "articles", "assets", "poc")
CAPTIONS = os.path.join(EXHIBITS, "poc_captions.json")
RAW = "https://raw.githubusercontent.com/furuse-kazufumi/fullseye/master/docs/articles/assets/poc/"
GH = "https://github.com/furuse-kazufumi/fullseye/blob/master/"
THUMB_W = 720
JPEG_Q = 92
OUT_WING = {L: os.path.join(EXHIBITS, "wingpoc.%s.md" % L) for L in ("ja", "en")}
#: 総合案内。★既存の Qiita 枠がこのファイルを指しているので、名前を変えない ――
#: 外部リンク・LGTM・ストックはこの URL に付いている。館の入口に充てるのが筋。
OUT_ARTICLE = {"ja": os.path.join(_ROOT, "docs", "articles", "fullseye_poc_museum_qiita_ja.md"),
               "en": os.path.join(_ROOT, "docs", "articles", "fullseye_poc_museum_qiita_en.md")}
LEDGER = os.path.join(EXHIBITS, "exhibit_numbers.json")
VIEW2026_A_OP_IDS = {
    "poc_phase_measuring_deflectometry", "poc_industrial_oct",
    "poc_hyperspectral_foreign_matter", "poc_thin_film_reflectometry",
    "poc_cad_scan_deviation", "poc_telecentric_metrology",
    "poc_tem_ctf_thon_rings", "poc_virtual_sem_kv_cd_bse",
    "poc_dual_energy_xray", "poc_weld_radiograph_porosity",
    "poc_good_sample_variation_model", "poc_code_matching_breakdown",
    "poc_fourier_ptychography", "poc_photoelasticity",
}


def part_path(slug: str, lang: str) -> str:
    """棟 1 つの記事の置き場。"""
    return os.path.join(_ROOT, "docs", "articles",
                        "fullseye_poc_museum_%s_qiita_%s.md" % (slug, lang))


def _numbers() -> dict:
    """収蔵番号 ``id -> "2026.037"``。台帳が唯一の出どころ。"""
    with open(LEDGER, encoding="utf-8") as fh:
        return {k: v["no"] for k, v in json.load(fh)["issued"].items()}


def _qiita_items() -> dict:
    p = os.path.join(EXHIBITS, "qiita_items.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def _part_url(part: dict, lang: str, items: dict) -> str:
    """棟の記事 URL。投稿済みならその URL、まだなら GitHub の md。"""
    if part["kind"] == "external":
        key, rel = part["id"] + "." + lang, "docs/articles/" + part["article_" + lang]
    elif part["kind"] == "index":
        key, rel = lang, "docs/articles/fullseye_poc_museum_qiita_%s.md" % lang
    else:
        key = part["id"] + "." + lang
        rel = "docs/articles/fullseye_poc_museum_%s_qiita_%s.md" % (part["slug"], lang)
    return (items.get(key) or {}).get("url") or (GH + rel)

_LOCAL = re.compile(r"[A-Za-z]:\\\\|/c/dev/|/Users/|AppData")
_SCENE = re.compile(r"scene|input|overlay|montage|frame|before|after|mask|image|map|panel|track|recon|render|stack|field|labels|segment|view")


class BuildError(SystemExit):
    pass


def _load():
    with open(CAPTIONS, encoding="utf-8") as f:
        cap = json.load(f)
    import examples2d as E
    byid = {e["id"]: e for e in E.EXAMPLES}
    for ex in cap["exhibits"]:
        if ex["id"] not in byid:
            raise BuildError("poc_captions.json: %r は examples2d.EXAMPLES に無い" % ex["id"])
        for k in ("wing", "title_ja", "title_en", "caption_ja", "caption_en", "added"):
            if not ex.get(k):
                raise BuildError("poc_captions.json: %s に %s が無い" % (ex["id"], k))
        if "lead_ja" not in ex or "lead_en" not in ex:
            raise BuildError("poc_captions.json: %s に lead のキーが無い" % ex["id"])
        if bool(ex["lead_ja"]) != bool(ex["lead_en"]):
            raise BuildError("poc_captions.json: %s の lead が日英で片落ち" % ex["id"])
        for k in ("caption_ja", "caption_en", "title_ja", "title_en"):
            if _LOCAL.search(ex[k]):
                raise BuildError("ローカルパスが混ざっている: %s.%s" % (ex["id"], k))
    wings = {w["id"]: w for w in cap["wings"]}
    for ex in cap["exhibits"]:
        if ex["wing"] not in wings:
            raise BuildError("%s の wing %r が wings に無い" % (ex["id"], ex["wing"]))
    return cap, byid


def _figure_for(ex):
    """展示に使う図(ファイル名, キャプション元)。``figure`` で名前か添字を指定できる。"""
    d = os.path.join(ASSETS, ex["id"])
    mp = os.path.join(d, "figures.json")
    if not os.path.exists(mp):
        raise BuildError("%s: 図が無い(FULLSEYE_FIGURE_DIR=%s で走らせる)" % (ex["id"], d))
    with open(mp, encoding="utf-8") as f:
        figs = json.load(f)
    if not figs:
        raise BuildError("%s: figures.json が空" % ex["id"])
    want = ex.get("figure")
    if want is None:
        # 見た目重視: 「場面」の図(scene / input / overlay / montage …)があればそれを
        # 看板にし、測定のグラフは 2 枚目に回す。無ければ 1 枚目。
        scene = [g for g in figs if _SCENE.search(g["name"])]
        pick = scene[0] if scene else figs[0]
    elif isinstance(want, int):
        pick = figs[want]
    else:
        m = [g for g in figs if g["name"] == want or g["file"] == want]
        if not m:
            raise BuildError("%s: 図 %r が無い(%s)" % (ex["id"], want, [g["name"] for g in figs]))
        pick = m[0]
    if not os.path.exists(os.path.join(d, pick["file"])):
        raise BuildError("%s: %s が無い" % (ex["id"], pick["file"]))
    # 2 枚目 = 看板と違う最初の図(測定のグラフ)。「1 枚に纏めない」(ユーザー方針)。
    second = next((g for g in figs if g is not pick), None)
    return pick, figs, second


#: 1 展示に出す静止画の追加枚数。★2 枚固定をやめる(2026-09-24)
MORE_STATICS = 4


def _more_statics(figs, pick, second):
    """主図・2 枚目・動く図を除いた静止画から、間隔をあけて数枚選ぶ。

    ★先頭から詰めて取ると章の前半に偏るので、**等間隔に間引く** ——
    どの章からも 1 枚は出るようにするため。
    """
    rest = [g for g in figs
            if g is not pick and g is not second and not g.get("animated")]
    if len(rest) <= MORE_STATICS:
        return rest
    step = len(rest) / float(MORE_STATICS)
    return [rest[min(int(i * step), len(rest) - 1)] for i in range(MORE_STATICS)]


def _provenance_lines(figures, lang: str) -> list[str]:
    """表示する図の重複しない出典をページにも載せる / Render unique provenance for shown figures."""
    sources = []
    for fig in figures:
        source = str(fig.get("source", "")).strip()
        if source and source not in sources:
            sources.append(source)
    if not sources:
        return []
    heading = "### 図の出典" if lang == "ja" else "### Figure provenance"
    lines = [heading, ""]
    for source in sources:
        lines += [source, ""]
    return lines


_OPEN, _CLOSE = "(（[「『", ")）]」』"


#: 「. 」で終わっても文末ではない略語(この後では切らない)。
_ABBREV = ("e.g", "i.e", "et al", "Fig", "fig", "Figs", "vs", "U.S", "cf", "Eq", "eq", "No", "approx", "etc")


#: 括弧の手前がこれより短いと、括弧の手前で切った説明は中身が無い(「停止線:…」、7 回目の確認)。
_MIN_HEAD = 20


def _scan_sentence(t: str, n: int):
    """``t[:n]`` を 1 回なめて、括弧の外の文末(「。」と「. 」の位置の並び)と、括弧の外で開いた括弧の
    [開いた位置, 閉じた直後の位置 or None] の並びを返す。「. 」は頭文字と略語の後では文末にしない。"""
    ends = {"。": [], ". ": []}
    groups = []
    depth = 0
    for i, ch in enumerate(t[:n]):
        if ch in _OPEN:
            if depth == 0:
                groups.append([i, None])
            depth += 1
        elif ch in _CLOSE and depth > 0:
            depth -= 1
            if depth == 0:
                groups[-1][1] = i + 1
        elif depth == 0 and i > 0:
            if ch == "。":
                ends["。"].append(i + 1)
            elif ch == "." and t[i + 1:i + 2] == " ":
                head = t[:i]
                word = head.split(" ")[-1]
                initial = len(word) == 1 and word.isupper()
                abbrev = any(head.endswith(a) and (len(head) == len(a) or not head[-len(a) - 1].isalnum())
                             for a in _ABBREV)
                if not initial and not abbrev:
                    ends[". "].append(i + 1)
    return ends, groups


def _first_sentence(text: str, limit: int = 150) -> str:
    """説明の**最初の 1 文**だけを返す(記事の肥大を抑える)。

    ★文の終わりは**括弧の外の**「。」(無ければ括弧の外の「. 」)(2026-11-09、5・6 回目の確認)。以前は括弧の中の「。」で
    切っていて、「見本(上から … PE の破片。」のように括弧が閉じないまま、括弧の後ろの説明(表示倍率など)が記事から
    消えていた。「. 」は頭文字("E. ")と略語(e.g. / et al. / Fig. / vs. / U.S. など)の後では文末にしない。
    括弧の外の文末が 2 倍の長さまでに無ければ、長さで切るが**括弧の中では切らない**(開いた括弧の手前で切って「…」)。
    ★ただし括弧の手前が ``_MIN_HEAD`` 字より短いときは、手前で切ると中身が無くなる(「停止線: [(3.3, …)]」が
    「停止線:…」になった、7 回目の確認)。そのときは括弧を閉じるまで含め、その後ろの括弧の外の次の文末まで
    (3 倍の長さまで)を返す。3 倍までに括弧が閉じなければ、手前で切るしかない(中身の無い説明はテストが拾う)。
    """
    t = (text or "").strip()
    far = 3 * limit
    ends, groups = _scan_sentence(t, far)
    for mark in ("。", ". "):
        first = [e for e in ends[mark] if e <= 2 * limit]
        if first:
            return t[:first[0]].strip()
    if len(t) <= limit:
        return t
    inside = [g for g in groups if g[0] < limit and (g[1] is None or g[1] > limit)]
    if not inside:
        return t[:limit].rstrip() + "…"
    o, close = inside[0]
    if len(t[:o].strip()) >= _MIN_HEAD or close is None:
        return t[:o].rstrip() + "…"                            # 括弧の中では切らない
    later = sorted(e for m in ends.values() for e in m if e >= close)
    if later:
        return t[:later[0]].strip()
    if len(t) <= far:
        return t
    return t[:close].rstrip() + "…"


def _thumb(poc_id: str, file: str) -> str:
    """幅 720 px の JPEG サムネを作り、ファイル名を返す(既にあれば作り直さない)。

    ★**動く図(.gif)はそのまま返す**。JPEG に落とすと 1 コマ目の静止画になり、
    記事では「クリックしないと動かない絵」になってしまう ―― 動きが主題の図で
    それをやると、展示の意味が消える(2026-09-09、回転の展示で気づいた)。
    静止の完成形は別の図として同じ展示に並んでいるので、静的な受け皿もある。
    """
    if file.lower().endswith(".gif"):
        return file

    from PIL import Image

    src = os.path.join(ASSETS, poc_id, file)
    name = os.path.splitext(file)[0] + "_720.jpg"
    dst = os.path.join(ASSETS, poc_id, name)
    if _thumb_is_stale(src, dst):
        im = Image.open(src).convert("RGB")
        if im.width > THUMB_W:
            im = im.resize((THUMB_W, max(1, round(im.height * THUMB_W / im.width))), Image.LANCZOS)
        im.save(dst, "JPEG", quality=JPEG_Q, optimize=True,
                comment=(_THUMB_TAG + _sha256(src)).encode("ascii"))
    return name


#: サムネの JPEG の COM マーカーに書く「元の図の SHA-256」の前置き。
_THUMB_TAG = "fullseye-thumb-src-sha256:"
_DIRTY_CACHE: dict = {}


def _sha256(path: str) -> str:
    import hashlib
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _dirty_assets():
    """git から見て変更・未追跡の図の集合(絶対パスを正規化)。git の外なら None。"""
    if "set" not in _DIRTY_CACHE:
        import subprocess
        try:
            out = subprocess.run(
                ["git", "-C", _ROOT, "status", "--porcelain", "-z", "--untracked-files=all",
                 "--", os.path.relpath(ASSETS, _ROOT)],
                capture_output=True, check=True, timeout=120).stdout.decode("utf-8")
            paths = set()
            for rec in out.split("\0"):
                if len(rec) > 3:
                    paths.add(os.path.normcase(os.path.normpath(os.path.join(_ROOT, rec[3:]))))
            _DIRTY_CACHE["set"] = paths
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            _DIRTY_CACHE["set"] = None
    return _DIRTY_CACHE["set"]


def _thumb_is_stale(src: str, dst: str) -> bool:
    """サムネを書き直すか。★**更新時刻では決めない**(2026-10-31)。

    CI の checkout ではファイルの mtime の順が偶然で決まり、図の PNG が数 ms 後に書かれると
    「サムネが古い」と判定されて Linux の Pillow/libjpeg で作り直され、手元(Windows)で作った
    JPEG とバイト列が違うので `regen_all --check` が落ちた(同じ 1 枚で 3 回、master は偶然通過)。
    中身で決める: (1) 無ければ書く (2) JPEG の COM に元の図の SHA-256 があれば、それと一致しない
    ときだけ書く (3) 記録の無い既存のサムネは、元の図が git で変更・未追跡のときだけ書く
    (4) git の外では従来どおり更新時刻で決める。
    """
    if not os.path.exists(dst):
        return True
    from PIL import Image
    with Image.open(dst) as im:
        com = im.info.get("comment") or b""
    if isinstance(com, bytes):
        com = com.decode("ascii", "replace")
    if com.startswith(_THUMB_TAG):
        return com[len(_THUMB_TAG):] != _sha256(src)
    dirty = _dirty_assets()
    if dirty is None:
        return os.path.getmtime(dst) < os.path.getmtime(src)
    return os.path.normcase(os.path.normpath(src)) in dirty


MONTAGE = "_hero_montage.jpg"
MONTAGE_TILE = (400, 267)     # 3:2 のタイル。4 × 3 = 1600 × 801 px
MONTAGE_GRID = (4, 3)


def _hero_montage(cap: dict) -> str:
    """看板画像: 各ウィング先頭の展示の「場面」図を中央クロップして 4 × 3 に並べる。
    素材は PoC 自身の出力(モックアップ禁止)。ウィングが 12 未満なら残りは追加日の新しい
    展示で埋める。返り値はファイル名(ASSETS 直下)。"""
    from PIL import Image

    tiles = list(cap["meta"].get("hero_tiles") or [])
    if not tiles:   # 指定が無ければ各ウィング先頭の展示の場面図、足りなければ新しい順
        wings = sorted(cap["wings"], key=lambda w: w["order"])
        order, seen = [], set()
        for w in wings:
            for e in cap["exhibits"]:
                if e["wing"] == w["id"]:
                    order.append(e); seen.add(e["id"]); break
        for e in sorted(cap["exhibits"], key=lambda e: e["added"], reverse=True):
            if e["id"] not in seen:
                order.append(e); seen.add(e["id"])
        tiles = [e["id"] + "/" + _figure_for(e)[0]["file"] for e in order]
    # 雑誌の見開き風: 行の高さを揃え、図を高さに合わせて縮めて左から詰める(隙間なし)。
    # 各図は切らずに入れ、行の右端にはみ出た分だけ切る。タイルが尽きたら先頭から繰り返す。
    cols, rows = MONTAGE_GRID
    tw, th = MONTAGE_TILE
    W = cols * tw
    sheet = Image.new("RGB", (W, rows * th), (24, 24, 28))
    ims = []
    for rel in tiles:
        src = os.path.join(ASSETS, rel.replace("/", os.sep))
        if not os.path.exists(src):
            raise BuildError("hero_tiles: %s が無い" % rel)
        im = Image.open(src).convert("RGB")
        ims.append(im.resize((max(1, round(im.width * th / im.height)), th), Image.LANCZOS))
    if not ims:
        raise BuildError("hero_tiles が空")
    k = 0
    for r in range(rows):
        x = 0
        while x < W:
            im = ims[k % len(ims)]
            k += 1
            sheet.paste(im.crop((0, 0, min(im.width, W - x), th)), (x, r * th))
            x += im.width + 2   # 2 px の黒い目地
    dst = os.path.join(ASSETS, MONTAGE)
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=JPEG_Q, optimize=True)
    data = buf.getvalue()
    # 内容が同じなら書かない(mtime だけ動いて差分に見えるのを避ける)。バイトでなく画素で比べる:
    # Pillow 12 と 13 では LANCZOS の丸めと JPEG のバイトが違い(平均 0.017 段・最大 17 段、2026-10-18 実測)、
    # バイト比較だと手元(12)で作った看板が Linux の CI(13)の --check で毎回赤になる。
    if not (os.path.exists(dst) and _same_picture(dst, data)):
        io.open(dst, "wb").write(data)
    return MONTAGE


#: 看板を「同じ絵」とみなす画素差の上限(0〜255 の平均絶対差)。タイルが 1 枚変われば桁で超える
MONTAGE_SAME_MEAN_ABS = 0.5


def _same_picture(path: str, data: bytes) -> bool:
    """既存の看板と新しい JPEG が同じ絵か(大きさが同じで、画素の平均絶対差が上限未満)。"""
    import numpy as np
    from PIL import Image
    if io.open(path, "rb").read() == data:
        return True
    a = np.asarray(Image.open(path).convert("RGB"), dtype=np.int16)
    b = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.int16)
    return a.shape == b.shape and float(np.abs(a - b).mean()) < MONTAGE_SAME_MEAN_ABS


_OP_URL = None


def _op_url_table() -> dict:
    """op 名 → docs サイトのノート URL(https://furuse.work/ops/<dim>/<cat>/<op>.html)。"""
    global _OP_URL
    if _OP_URL is not None:
        return _OP_URL
    sys.path.insert(0, os.path.join(_ROOT, "tools"))
    import opdocs as OD
    recs, _i, _f, _g = OD._records()
    tbl = {}
    for r in recs:
        p = OD._op_path(r).replace("\\", "/")
        rel = p[p.index("docs/ops/") + len("docs/"):-3] + ".html"
        tbl.setdefault(r["name"], "https://furuse.work/" + rel)
    _OP_URL = tbl
    return tbl


def _ops_used(poc_id: str) -> list:
    """PoC スクリプトが実際に呼んでいる op(例索引と同じ検出規則)。手で書かない。"""
    import op_example_index as OEI
    src = io.open(os.path.join(_ROOT, "examples", poc_id + ".py"), encoding="utf-8").read()
    tbl = _op_url_table()
    return sorted(n for n in tbl if len(n) >= 4 and OEI._called(n, src))


def _figures_line(poc_id: str, lang: str) -> str:
    """その PoC が作った図の**全部**へのリンクと枚数。

    ★展示ブロックに出るのは主図と測定の図だけで、残りは repo にあるのに
    記事から辿れなかった(実測: 1,165 枚中 317 枚しか参照されていない)。
    """
    d = os.path.join(ASSETS, poc_id)
    n = 0
    if os.path.isdir(d):
        n = len([f for f in os.listdir(d)
                 if f.lower().endswith((".png", ".gif"))
                 and not f.endswith("_720.jpg") and not f.startswith("story.")])
    url = ("https://github.com/furuse-kazufumi/fullseye/tree/master/"
           "docs/articles/assets/poc/" + poc_id)
    if lang == "ja":
        return "この回が作った図は全部で **%d 枚**あります —— [全部見る](%s)" % (n, url)
    return "This run produced **%d figures** in total - [see them all](%s)" % (n, url)


def _ops_line(poc_id: str, lang: str, declared: list[str] | None = None) -> str:
    """「使用 op」行。細かい説明は書かず、ノート(ヘルプの目録)へのリンクに任せる
    (ユーザー方針 2026-09-07「ヘルプの目録へのリンクを貼っておけば細かい説明はいらない」)。"""
    tbl = _op_url_table()
    detected = _ops_used(poc_id)
    if declared is None:
        names = detected
    else:
        names = list(declared)
        if names != sorted(set(names)):
            raise BuildError("%s: ops must be sorted and unique" % poc_id)
        unknown = [name for name in names if name not in tbl]
        if unknown:
            raise BuildError("%s: unknown ops: %s" % (poc_id, ", ".join(unknown)))
        if names != detected:
            raise BuildError("%s: declared ops differ from source: declared=%s detected=%s" % (
                poc_id, names, detected))
    if not names:
        return ""
    shown = names if declared is not None else names[:24]
    links = " · ".join("[`%s`](%s)" % (n, tbl[n]) for n in shown)
    more = "" if len(names) <= 24 or declared is not None else (
        " …(他 %d)" % (len(names) - 24) if lang == "ja" else " … (+%d)" % (len(names) - 24))
    if declared is not None:
        label = "使った Fullseye の op(ノートへ): " if lang == "ja" else "Fullseye ops used (notes): "
    else:
        label = "使用 op(ノートへ): " if lang == "ja" else "Ops used (notes): "
    return label + links + more


def _sa_lines(poc_id: str, file: str, lang: str) -> list:
    """継承条件つきのデータのコマを含む図なら、図の説明の直後に置く帰属表示の行。"""
    if not share_alike.is_share_alike_file(poc_id, file):
        return []
    return ["*%s*" % share_alike.attribution(poc_id, lang), ""]


def _exhibit_md(no: str, ex: dict, lang: str, pick: dict, thumb: str, byid: dict,
                second: dict | None = None, thumb2: str | None = None,
                extras: list | None = None, more: list | None = None) -> str:
    title = ex["title_" + lang]
    # A realism pass may replace the lead figure without replacing the long exhibit
    # plaque.  Keep the detailed plaque, but let the canonical registry describe the
    # new lead image precisely in each published language.
    cap = ex.get("figure_caption_" + lang) or ex["caption_" + lang]
    lead = ex["lead_" + lang].strip() or ex["caption_" + lang]
    full = RAW + ex["id"] + "/" + pick["file"]
    th = RAW + ex["id"] + "/" + thumb
    run = ex.get("run") or ("py -3.11 examples/%s.py" % ex["id"])
    src = GH + "examples/%s.py" % ex["id"]
    term_line = glossary_line(ex, lang, load_glossary())
    lines = [
        # ★見出しは**収蔵番号**。順路番号(何番目か)は出さない —— 展示を 1 つ挟むだけで
        #   以降が全部ずれ、記事を分けるたびに番号が動くため(2026-09-25)。
        "## No.%s —— %s" % (no, title),
        "",
        lead,
        "",
        "[![%s](%s)](%s)" % (title.replace("]", ")"), th, full),
        "",
        "*↑ **%s** ―― %s*" % (title, cap),
        "",
    ] + _sa_lines(ex["id"], pick["file"], lang)
    if term_line:
        lines += [term_line, ""]
    if second is not None and thumb2 is not None:
        full2 = RAW + ex["id"] + "/" + second["file"]
        th2 = RAW + ex["id"] + "/" + thumb2
        # 図に説明が付いていなければ機械名(`auc_by_type` など)は出さない
        sub = (second.get("caption") or "").strip()
        translated_sub = (ex.get("second_figure_caption_" + lang) or sub).strip()
        # ★alt も本文の説明と同じ切り方(括弧の中で切らない)。長さだけで切ると 6400 本中 200 本が括弧の途中で
        #   終わっていた(2026-11-09、機材選びの 8 回目の確認)
        alt = _second_figure_alt(ex, sub, lang)
        if lang == "ja":
            cap_line = ("*↑ 測定の図 ―― %s*" % translated_sub) if translated_sub else "*↑ 測定の図*"
        else:
            tail = "" if ex.get("second_figure_caption_en") else " (figure labels are in Japanese; the numbers are the same)"
            cap_line = ("*↑ The measurement ―― %s%s*" % (translated_sub, tail)) if translated_sub else ("*↑ The measurement%s*" % tail)
        lines += ["[![%s](%s)](%s)" % (alt, th2, full2), "", cap_line, ""] + _sa_lines(ex["id"], second["file"], lang)
    # 看板にも 2 枚目にも入らなかった**動く図**は全部出す —— GIF を落とすと「クリックしないと
    # 動かない絵」になり、動きが主題の展示ではそれで意味が消える(2026-09-21、GIF 2 本の展示で気づいた)。
    # ★追加の静止画。説明は 1 文に切る(枚数を増やすのが目的で、詳しい
    #   説明は主図と 2 枚目が持っている)。2026-09-24 に 2 枚固定をやめた。
    for fig in (more or []):
        full4 = RAW + ex["id"] + "/" + fig["file"]
        th4 = RAW + ex["id"] + "/" + _thumb(ex["id"], fig["file"])
        sub_ = _first_sentence(fig.get("caption") or "")
        # 英語altと未訳表示を一緒に決める / Decide the English alt and translation marker together.
        alt, cap_line = _extra_figure_copy(fig, sub_, lang)
        lines += ["[![%s](%s)](%s)" % (alt, th4, full4), "", cap_line, ""] + _sa_lines(ex["id"], fig["file"], lang)
    for fig in (extras or []):
        full3 = RAW + ex["id"] + "/" + fig["file"]
        sub = (fig.get("caption") or "").strip()
        # altは英語だけにする。
        # Keep alt text English.
        # 日本語の説明を残す場合は未訳だと明示する。
        # Mark any retained Japanese caption as untranslated.
        alt, cap_line = _animation_copy(fig, sub, lang)
        lines += ["[![%s](%s)](%s)" % (alt, full3, full3), "", cap_line, ""] + _sa_lines(ex["id"], fig["file"], lang)
    shown_figures = [pick] + ([second] if second is not None else []) + list(more or []) + list(extras or [])
    lines += _provenance_lines(shown_figures, lang)
    # 生成の内幕(サムネ URL・FULLSEYE_FIGURE_DIR・数字の出所)は記事に出さない
    # (ユーザー指示 2026-09-07「読者の ROI と関係ない独自ルールは書かない」)。
    lines += [
        ("```\n%s\n```" % run),
        "",
        ("ソース: [%s](%s)" % ("examples/%s.py" % ex["id"], src)) if lang == "ja"
        else ("Source: [%s](%s)" % ("examples/%s.py" % ex["id"], src)),
        "",
        # ★展示に載るのは 1 本あたり 2 枚ほど。PoC は中央値 6 枚・最大 25 枚
        #   作っているので、**残りへの道**を必ず出す(2026-09-24、ユーザー指摘
        #   「生成した数百枚はどこにあるのか記事からは分からない」)。
        _figures_line(ex["id"], lang),
        "",
        _ops_line(ex["id"], lang, ex.get("ops") if ex["id"] in VIEW2026_A_OP_IDS else None),
        "",
    ]
    return "\n".join(lines)


def _wing_sections(lang: str, cap: dict, byid: dict, nos: dict, wings: list) -> tuple[str, int]:
    """指定した翼の展示を並べる。``(markdown, 展示数)``。

    ★番号は台帳から引く。ここで数えないのは、数えた番号は**並びを変えると動く**からで、
    動く番号は読者の索引としても外部リンクの宛先としても使えない。
    """
    exhibits = cap["exhibits"]
    parts, n = [], 0
    for w in sorted(cap["wings"], key=lambda w: w["order"]):
        if w["id"] not in wings:
            continue
        exs = [e for e in exhibits if e["wing"] == w["id"]]
        if not exs:
            continue
        #: ★解説板の「この部屋の {n} 点」は**生成で埋める**。手書きの数は腐る ――
        #:   10 翼中 9 翼が展示 53 点の頃の数を名乗ったままだった(産業検査は 10 と
        #:   書いて実際 27、2026-09-25)。例外は出ず、門も赤くならない。
        #:   `.format` は使わない(解説板に別の波括弧が在ると壊れるため)。
        placard = w["placard_" + lang].strip().replace("{n}", str(len(exs)))
        parts += ["### %s" % w["title_" + lang], "", placard, ""]
        for ex in exs:
            n += 1
            pick, figs, second = _figure_for(ex)
            thumb = _thumb(ex["id"], pick["file"])
            thumb2 = _thumb(ex["id"], second["file"]) if second is not None else None
            more = _more_statics(figs, pick, second)
            extras = [g for g in figs if g.get("animated") and g is not pick and g is not second
                      and os.path.exists(os.path.join(ASSETS, ex["id"], g["file"]))]
            parts.append(_exhibit_md(nos[ex["id"]], ex, lang, pick, thumb, byid,
                                     second, thumb2, extras, more))
    return "\n".join(parts), n


def _switch(lang: str, url: str) -> str:
    return ("> **言語 / Language**: **日本語** · [English](%s)" % url if lang == "ja"
            else "> **Language**: [日本語](%s) · **English**" % url)


def build_wing_md(lang: str, cap: dict, byid: dict, nos: dict) -> str:
    """docs サイト用の翼ページ。**全部の展示**を 1 枚に並べる(収蔵目録に当たる)。"""
    all_wings = [w["id"] for w in cap["wings"]]
    body, _n = _wing_sections(lang, cap, byid, nos, all_wings)
    return "<!-- generated -->\n\n" + body + "\n"


def build_entrance(lang: str, cap: dict, byid: dict, nos: dict) -> str:
    """総合案内。**目次を持つのはここだけ**。

    各棟が全体の目次を持つと、棟を 1 つ足すたびに全部の記事を投稿し直すことになる。
    博物館と同じく、案内を 1 か所に置いて各棟からはそこへ 1 行返す。
    """
    ent, meta = cap["entrance"], cap["meta"]
    items = _qiita_items()
    other = "en" if lang == "ja" else "ja"
    title = ent.get("title_" + lang) or meta["title_" + lang]
    tldr = "\n".join("- " + t for t in ent["tldr_" + lang])
    gl = "\n".join("- **%s** —— %s" % (t, e) for t, e in ent["glossary_" + lang])
    latest = sorted(cap["exhibits"], key=lambda e: e["added"], reverse=True)[:8]
    lat = "\n".join(
        ("- %s — No.%s %s" % (e["added"], nos[e["id"]], e["title_" + lang])) for e in latest)
    hero_cap = ("*↑ 展示の場面図を 12 枚並べたもの。どれも PoC スクリプト自身の出力で、記事のために描いた絵は 1 枚もありません。*"
                if lang == "ja" else
                "*↑ Twelve exhibit scenes side by side. Every tile is the PoC script's own output; nothing was drawn for the article.*")
    # 棟の目次。★展示数は毎回数えて出す(手で書くと必ず古くなる)。
    counts = {}
    for e in cap["exhibits"]:
        counts[e["wing"]] = counts.get(e["wing"], 0) + 1
    rows = [("| 記事 | 展示室 | 展示数 |" if lang == "ja" else "| Article | Wings | Exhibits |"),
            "|---|---|---:|"]
    #: 目次に出す短い翼名。★区切りは ` / ` —— 翼名そのものに「・」が入るので
    #: (寸法・形状計測 / 医用・生物 / 色・分離)、「・」で繋ぐと境目が読めなくなる。
    def _short(w):
        t = w["title_" + lang].split(" ―― ")[0].split(" — ")[0].strip()
        for suffix in ("ウィング", " Wing", " wing"):
            if t.endswith(suffix):
                t = t[: -len(suffix)].strip()
        return t
    wt = {w["id"]: _short(w) for w in cap["wings"]}
    for p in meta["parts"]:
        if p["kind"] == "index":
            continue
        n = sum(counts.get(w, 0) for w in p["wings"])
        rows.append("| [%s](%s) | %s | %d |" % (p["title_" + lang], _part_url(p, lang, items),
                                                " / ".join(wt[w] for w in p["wings"]), n))
    index_note = ("この館は記事を分けています。**どの棟も単体で読めます** —— "
                  "下の表から入ってください。番号(`No.2026.037`)は**収蔵番号**で、"
                  "棟を移しても分けても変わりません。"
                  if lang == "ja" else
                  "The museum is split across several articles; **each wing reads on its own** — "
                  "pick one below. The numbers (`No.2026.037`) are accession numbers: they do not "
                  "change when an exhibit moves between articles or when an article is split.")
    parts = [
        _switch(lang, _part_url(meta["parts"][0], other, items)), "",
        "# " + title, "",
        "![%s](%s)" % ("PoC museum montage", RAW + _hero_montage(cap)), "", hero_cap, "",
        ("> 図と op の使い方は docs サイト [furuse.work](https://furuse.work/) と共通です。各展示の「使用 op」から op ノート(型契約・罠・図・Studio で走るプログラム)へ飛べます。AI に読ませるなら [AI_RAG_GUIDE](https://furuse.work/AI_RAG_GUIDE.html)。"
         if lang == "ja" else
         "> Figures and op usage are shared with the docs site [furuse.work](https://furuse.work/). The \"Ops used\" line under each exhibit jumps to the op notes (type contracts, pitfalls, figures, runnable Studio programs). For AI readers: [AI_RAG_GUIDE](https://furuse.work/AI_RAG_GUIDE.html)."), "",
        ("## TL;DR" if lang == "ja" else "## TL;DR"), "", tldr, "",
        *(([("## 版の更新(新しい順)" if lang == "ja" else "## Version updates (newest first)"), "",
            ent["news_" + lang].strip(), ""]) if "news_" + lang in ent else []),
        ("## 展示室の案内" if lang == "ja" else "## Where to go"), "", index_note, "",
        *rows, "",
        ("## 用語(先に読むと楽)" if lang == "ja" else "## Glossary (read this first)"), "", gl, "",
        ("## 展示館のテーゼ" if lang == "ja" else "## The museum's thesis"), "",
        ent["thesis_" + lang].strip(), "",
        ("## 最近の追加(新しい順)" if lang == "ja" else "## Recently added (newest first)"), "", lat, "",
    ]
    parts += _closing(ent, lang)
    return "\n".join(parts).rstrip() + "\n"


def build_part(part: dict, lang: str, cap: dict, byid: dict, nos: dict) -> str:
    """棟 1 つ。★**全体の目次は持たない** —— 案内へ 1 行返すだけ。

    棟どうしの「前 / 次」も置かない。間に棟を挿入すると両隣が壊れるため。
    """
    ent, meta, items = cap["entrance"], cap["meta"], _qiita_items()
    other = "en" if lang == "ja" else "ja"
    body, n = _wing_sections(lang, cap, byid, nos, part["wings"])
    home = _part_url(meta["parts"][0], lang, items)
    back = ("> **[紙面の計測館 総合案内](%s)** の一棟です。ほかの棟・用語・テーゼは案内にあります。"
            % home if lang == "ja" else
            "> One wing of **[A Metrology Museum on Paper — the entrance](%s)**, where the other "
            "wings, the glossary and the thesis live." % home)
    lead = (("この棟には **%d 点**を掛けています。番号は**収蔵番号**で、棟を移しても分けても変わりません。"
             % n) if lang == "ja" else
            ("**%d exhibits** hang in this wing. The numbers are accession numbers: they do not "
             "change when an exhibit moves or when an article is split." % n))
    parts = [
        _switch(lang, _part_url(part, other, items)), "",
        "# " + part["title_" + lang], "",
        back, "", lead, "",
        ("> 各展示の「使用 op」から、その op のノート(型契約・罠・図・Studio で走るプログラム)へ飛べます: [オペレータ目録](https://furuse.work/OP_CATALOG.html) / [op ノートの索引](https://furuse.work/ops/INDEX.html)。"
         if lang == "ja" else
         "> The \"Ops used\" line under each exhibit links to that op's note (type contract, pitfalls, figures, a runnable Studio program): [Operator catalogue](https://furuse.work/OP_CATALOG.html) / [Op notes index](https://furuse.work/ops/INDEX.html)."),
        "", body, "",
    ]
    parts += [ent.get("credits_" + lang, "").strip(), "",
              ent.get("cta_" + lang, "").strip(), ""]
    return "\n".join(parts).rstrip() + "\n"


def _closing(ent: dict, lang: str) -> list:
    """閉館部。JSON が howto/limits を別キーで持つ版と closing に見出し込みで持つ版の両方を受ける。"""
    closing = ent["closing_" + lang].strip()
    out = []
    if "howto_" + lang in ent:
        out += [("## 自分の問題に当てはめるには" if lang == "ja" else "## Bringing this to your own problem"),
                "", ent["howto_" + lang].strip(), ""]
    if "limits_" + lang in ent:
        out += [("## 正直に、まだ出来ないこと" if lang == "ja" else "## Honestly: what is not there yet"),
                "", ent["limits_" + lang].strip(), ""]
    if not re.match(r"^#+ ", closing):
        out += [("## 閉館の挨拶" if lang == "ja" else "## Closing"), ""]
    out += [closing, "", ent.get("credits_" + lang, "").strip(), "",
            ent.get("cta_" + lang, "").strip(), ""]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    cap, byid = _load()
    nos = _numbers()
    missing = sorted(e["id"] for e in cap["exhibits"] if e["id"] not in nos)
    if missing:
        raise BuildError("収蔵番号が無い展示: %s(tools/gen_exhibit_numbers.py で発行する)"
                         % ", ".join(missing))
    stale = []
    for lang in ("ja", "en"):
        out = [(OUT_WING[lang], build_wing_md(lang, cap, byid, nos)),
               (OUT_ARTICLE[lang], build_entrance(lang, cap, byid, nos))]
        for p in cap["meta"]["parts"]:
            #: ★`external` の部(手書きの数学記事)は描かない。`index` は案内なので上で出した。
            if p["kind"] != "generated":
                continue
            out.append((part_path(p["slug"], lang), build_part(p, lang, cap, byid, nos)))
        for path, raw in out:
            # ``真の減肉 [mm](縦 = …)`` がサイトでリンクに化けないようにする
            text = escape_prose_links(raw)
            if _LOCAL.search(text):
                raise BuildError("ローカルパスが混ざっている: %s" % path)
            cur = io.open(path, encoding="utf-8").read() if os.path.exists(path) else None
            if cur != text:
                stale.append(path)
            if not a.check:                                      # 同じ文でも書く: regen_all.py は書いた事を「走った」証拠に数える
                io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    if a.check:
        if stale:
            print("stale:", *stale, sep="\n  ")
            return 1
        print("up to date")
        return 0
    gen = [p for p in cap["meta"]["parts"] if p["kind"] == "generated"]
    print("wrote %d exhibits -> 案内 1 + 棟 %d(x2 言語)" % (len(cap["exhibits"]), len(gen)))
    for p in gen:
        n = sum(1 for e in cap["exhibits"] if e["wing"] in p["wings"])
        print("  %-18s %3d 展示  %s" % (p["slug"], n, os.path.basename(part_path(p["slug"], "ja"))))
    return 0


def _second_figure_alt(ex: dict, caption: str, lang: str) -> str:
    """2枚目のaltを英語化する / Return localized alt text for the second figure."""
    source = (caption or "測定の図") if lang == "ja" else (ex.get("second_figure_caption_en") or "measurement")
    return _first_sentence(source, 120).replace("]", ")")


def _extra_figure_copy(fig: dict, caption: str, lang: str) -> tuple[str, str]:
    """追加静止画のaltと説明を返す / Return alt and caption for an extra still."""
    if lang == "ja":
        return ((caption or "図").replace("]", ")"),
                ("*↑ %s*" % caption) if caption else "*↑ この回の図*")
    translated = _first_sentence(fig.get("caption_en") or "")
    alt = (translated or "figure").replace("]", ")")
    if translated:
        return alt, "*↑ %s*" % translated
    tail = " (figure labels are in Japanese; the numbers are the same)"
    return alt, (("*↑ Figure from this exhibit ―― %s%s*" % (caption, tail))
                 if caption else "*↑ Figure from this exhibit*")


def _animation_copy(fig: dict, caption: str, lang: str) -> tuple[str, str]:
    """動く図のaltと説明を返す / Return alt and caption for an animation."""
    translated = (fig.get("caption_en") or "").strip()
    if lang == "ja":
        alt = _first_sentence(caption, 120) if caption else "動く図"
        cap = ("*↑ 動く図 ―― %s*" % caption) if caption else "*↑ 動く図*"
        return alt.replace("]", ")"), cap
    alt = _first_sentence(translated, 120) if translated else "animation"
    if translated:
        return alt.replace("]", ")"), "*↑ The animation ―― %s*" % translated
    tail = " (figure labels are in Japanese; the numbers are the same)"
    cap = ("*↑ The animation ―― %s%s*" % (caption, tail)) if caption else "*↑ The animation*"
    return alt.replace("]", ")"), cap


if __name__ == "__main__":
    sys.exit(main())
