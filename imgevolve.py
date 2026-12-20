"""imgevolve — single CLI entry point (designed to be usable by a future agent).

A future Claude Code session should be able to *use* this HALCON-parity library
without re-reading the source. Discover and invoke everything from here:

    py -3.11 imgevolve.py ops                    # list every implemented operator
    py -3.11 imgevolve.py ops --search edge      # search by name / halcon / category
    py -3.11 imgevolve.py ops --sort region      # filter by input sort
    py -3.11 imgevolve.py has gauss_filter       # is a HALCON op implemented? how to call it
    py -3.11 imgevolve.py apply gauss_filter in.png out.png --a 0.6
    py -3.11 imgevolve.py apply add_image a.png out.png --input2 b.png   # n-ary op (two inputs)
    py -3.11 imgevolve.py pipeline in.png out.png --ops "gauss_filter,sobel_amp,otsu"
    py -3.11 imgevolve.py coverage               # honest coverage numbers
    py -3.11 imgevolve.py index                  # (re)write docs/OP_INDEX.json (machine-readable)
    py -3.11 imgevolve.py algo list              # general-algorithm tier (sorts/reductions)
    py -3.11 imgevolve.py algo run quicksort --seq 3,1,2   # -> [1.0, 2.0, 3.0]
    py -3.11 imgevolve.py algo emit-c mergesort  # standalone, compilable C
    py -3.11 imgevolve.py algo difftest all      # honest gate (Python==oracle, C==Python bit-for-bit)
    py -3.11 imgevolve.py synth in.png out.png   # learn a texture -> synthesise a similar image
    py -3.11 imgevolve.py synth in.png out.png --method patch --size 320x320

Sorts: image (gray H*W [0,1]) / color (H*W*3 RGB) / region (binary) / feature
(scalar) / contour (XLD) / volume (3-D). `apply` loads the input to match the
op's in_sort and serialises the output by its out_sort (feature -> printed,
contour -> point count + optional raster).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load_registry():
    import ops
    return ops


def _all_ops():
    """Every operator across the three tiers, as uniform dicts."""
    ops = _load_registry()
    # ★module / requires(2026-09-19): 「unknown operator」が backend 不足を隠していた
    # (外部レビュー #1)。索引が出自と optional 依存を持てば、core 環境の
    # ``api._resolve`` が同梱の複製(fullseye/data/OP_INDEX.json)から不足 extra を
    # 案内できる。requires は AST で静的に読むので、生成環境に依らず同じ値。
    rows = [{"name": o.name, "halcon": o.halcon, "in_sort": o.in_sort,
             "out_sort": o.out_sort, "category": o.category, "tier": "registry",
             "module": ops.OP_MODULE.get(o.name, "ops"),
             "requires": ops.module_requirements(ops.OP_MODULE.get(o.name, "ops"))}
            for o in ops.REGISTRY]
    # ★握り潰さない(2026-09-06 の敵対的レビュー)。`imgops_nary` は numpy と
    # scipy しか要らない一次モジュールなので、import に失敗するのは「壊れた
    # checkout」であって「その環境には無い機能」ではない。以前は
    # `except Exception: pass` で、**この関数が生成器と検査の両方を兼ねている**
    # ため、17 op が丸ごと消えた索引を CI が緑のまま公開できた。
    import imgops_nary as NA
    rows += [{"name": o.name, "halcon": o.halcon, "in_sort": o.in_sorts[0],
              "out_sort": o.out_sort, "category": "nary", "tier": "nary",
              "arity": o.arity, "in_sorts": list(o.in_sorts)}
             for o in NA.build_nary()]
    assert len(rows) > len(ops.REGISTRY), "nary 層が空(build_nary が何も返さない)"
    return rows


# ---- image I/O ------------------------------------------------------------- #
def _to01_by_dtype(im):
    """Integer samples / their dtype max (uint8 /255, uint16 /65535); float as is."""
    im = np.asarray(im)
    if im.dtype.kind in "ui":
        return im.astype(np.float64) / float(np.iinfo(im.dtype).max)
    return im.astype(np.float64)


#: 復号器が 1 つも無い時の 1 行(%s = 呼ばれ方に合わせた CLI 名)。ASCII だけで書く(cp932 の端末でも同じ文で出る)。
_NO_IMAGE_CODEC = ("%s: reading and writing image files needs OpenCV or Pillow, and neither is installed here. "
                   'Install one:  pip install "fullseye[opencv]"   (or:  pip install "fullseye[pil]")')

_SUPPORTED_IMAGE_FORMATS = "PNG, JPEG, BMP, TIFF (and formats supported by the installed reader)"


def _check_cli_input_readable(path):
    """Classify a CLI input path before a decoder sees it / デコーダの前に入力を分類する。"""
    if not os.path.exists(path):
        raise SystemExit("cannot read %s: the path does not exist; check the path and current directory, "
                         "then run `fullseye doctor`." % path)
    if os.path.isdir(path):
        raise SystemExit("cannot read %s: the path is a directory; choose an image file, "
                         "then run `fullseye doctor` if the problem remains." % path)
    try:
        with open(path, "rb") as fh:
            fh.read(1)
    except PermissionError:
        raise SystemExit("cannot read %s: permission denied; check file permissions, "
                         "then run `fullseye doctor`." % path) from None
    except OSError as exc:
        raise SystemExit("cannot read %s: the file is not readable (%s); check permissions and "
                         "run `fullseye doctor`." % (path, exc)) from None


def _cli_decode_error(path, exc=None):
    """Explain a readable file that no installed image decoder accepts / 読めるが画像でない場合の案内。"""
    detail = " (%s)" % exc if exc else ""
    raise SystemExit("cannot read %s: the file is not a supported or decodable image%s. "
                     "Supported formats include %s; check the file and run `fullseye doctor`."
                     % (path, detail, _SUPPORTED_IMAGE_FORMATS)) from None


def _image_codec() -> str:
    """CLI の画像の読み書きに使う部品: ``"cv2"``(在れば)か ``"pil"``(cv2 が無い時)。

    ★2026-11-13(配布物の検証 M2): ``pip install fullseye`` だけ(numpy と scipy)で ``fullseye apply`` /
    ``pipeline`` が ``No module named 'cv2'`` の生の traceback で落ちていた(``fullseye --help`` の最初の例)。
    ``[pil]`` や ``[gui]`` を入れても直らなかった(ここは cv2 を直に import していた)。cv2 が無ければ Pillow に倒し、
    どちらも無ければ、どの extra を入れればよいかを 1 行で言って止める(``SystemExit`` = rc 1、traceback なし)。
    """
    try:
        import cv2  # noqa: F401
        return "cv2"
    except ImportError:
        pass
    try:
        import PIL.Image  # noqa: F401
        return "pil"
    except ImportError:
        raise SystemExit(_NO_IMAGE_CODEC % _prog()) from None


#: Pillow が 16 bit の灰を持つ形(``np.asarray`` で uint16 になる)
_PIL_16BIT_MODES = ("I;16", "I;16L", "I;16B", "I;16N")


def _imread_pil(path, sort):
    """cv2 の無い環境の読み込み(Pillow)。約束は cv2 の経路と同じ: color は RGB、灰は 16 bit の標本を保って
    dtype の最大値で割る、region は 0.5 で 2 値、EXIF の向きを守る(``cv2.imread`` と同じ)。"""
    from PIL import Image, ImageOps
    _check_cli_input_readable(path)
    try:
        with Image.open(path) as im0:
            im = ImageOps.exif_transpose(im0)
            if im.mode in _PIL_16BIT_MODES or im.mode == "I":
                a = np.asarray(im)
                if a.dtype.kind == "i" and a.size and a.min() >= 0 and a.max() <= 65535:
                    a = a.astype(np.uint16)          # 32 bit の箱に入った 16 bit の標本(古い Pillow の "I")
                g = _to01_by_dtype(a)
                if sort == "color":
                    return np.repeat(g[:, :, None], 3, axis=2)
            elif sort == "color":
                return _to01_by_dtype(np.asarray(im.convert("RGB")))
            else:
                g = _to01_by_dtype(np.asarray(im.convert("L")))
    except (OSError, ValueError) as e:              # 壊れた・画像でない(UnidentifiedImageError も OSError)
        _cli_decode_error(path, e)
    return (g > 0.5).astype(np.float64) if sort == "region" else g


def _imread(path, sort):
    _check_cli_input_readable(path)
    if _image_codec() == "pil":
        return _imread_pil(path, sort)
    # ★2026-10-24: IMREAD_COLOR / IMREAD_GRAYSCALE alone demote a 16-bit file to
    #   8 bits (cv2 drops the low byte) and the result was then divided by 255.
    #   IMREAD_ANYDEPTH keeps the samples; scaling follows the decoded dtype.
    import cv2
    if sort == "color":
        im = cv2.imread(path, cv2.IMREAD_COLOR | cv2.IMREAD_ANYDEPTH)
        if im is None:
            _cli_decode_error(path)
        return _to01_by_dtype(im[:, :, ::-1])                  # BGR->RGB
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE | cv2.IMREAD_ANYDEPTH)
    if im is None:
        _cli_decode_error(path)
    g = _to01_by_dtype(im)
    return (g > 0.5).astype(np.float64) if sort == "region" else g


def _imwrite(path, v):
    path = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(path)) or "."
    ext = os.path.splitext(path)[1].lower()
    if not ext:
        raise SystemExit("cannot write %s (output path has no image extension)" % path)
    if not os.path.isdir(parent):
        raise SystemExit("cannot write %s (parent directory does not exist)" % path)
    codec = _image_codec()
    v = np.asarray(v)
    fd, tmp = tempfile.mkstemp(prefix=".%s." % os.path.basename(path), suffix=ext, dir=parent)
    os.close(fd)
    try:
        if codec == "pil":
            if v.ndim == 3 and v.shape[-1] == 1:
                v = v[:, :, 0]
            out = np.clip(np.asarray(v, np.float64) * 255, 0, 255).astype(np.uint8)    # RGB のまま(Pillow は RGB)
            from PIL import Image
            Image.fromarray(out).save(tmp)
        else:
            import cv2
            if v.ndim == 3 and v.shape[-1] == 3:
                out = np.clip(v * 255, 0, 255).astype(np.uint8)[:, :, ::-1]     # RGB->BGR
            else:
                out = np.clip(np.asarray(v, np.float64) * 255, 0, 255).astype(np.uint8)
            try:
                ok, encoded = cv2.imencode(ext, out)
            except cv2.error as e:
                raise OSError(str(e).strip().splitlines()[-1][:160]) from None
            if not ok:
                raise OSError("encoder returned false")
            with open(tmp, "wb") as fh:
                fh.write(np.asarray(encoded, np.uint8).tobytes())
        os.replace(tmp, path)
    except (OSError, ValueError, KeyError, TypeError) as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise SystemExit("cannot write %s (%s)" % (path, e)) from None


# ---- subcommands ----------------------------------------------------------- #
def _positive_int(text):
    """argparse type: an int of 1 or more (`ops --limit`). / 1 以上の整数。"""
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("expected an integer of 1 or more, got %r" % (text,)) from None
    if value < 1:
        raise argparse.ArgumentTypeError("expected an integer of 1 or more, got %r" % (text,))
    return value


def _ops_row_line(r, extra=""):
    """One line of `fullseye ops`: name, sorts, HALCON name, tier/category; *extra* is appended at the end.
    / ``fullseye ops`` の 1 行を作る唯一の関数(行末に足す物は *extra* で渡す)。"""
    return ("%-26s %-8s->%-8s  halcon=%-24s [%s/%s]"
            % (r["name"], r["in_sort"] or "-", r["out_sort"] or "-", r["halcon"] or "-",
               r["tier"], r["category"])) + extra


def cmd_ops(a):
    """op の一覧。

    ★2026-09-25: この一覧はレジストリと n-ary しか見ておらず、``--search msa`` が
    **``0 ops match`` と言い切って**いた —— 台帳には 4 件在るのに。同じ欠陥は
    ``has`` では 2026-09-20 に(N131「発見面と判定面が別だった」)、``api.list_ops``
    では 2026-09-25 に塞がれており、**この一覧だけが 3 面目として残っていた**。

    既定の並びは据え置き(画像の語彙)。ただし**台帳に当たりが在るのに黙らない** ——
    件数の下に何件隠れているかを出す。0 件と「0 件に見えているだけ」は別物である。

    ★2026-12-20(FIND1、REVIEW 131 の A-5・A-6): 名前の照合は ``fullseye.opdiscover`` の核を通す。
    今の規則(畳んだ問い全体が「名前 HALCON 名 分類」の部分文字列)で当たる op を今の並びで先に出し、
    その後ろに、空白・ハイフン・CamelCase・詰めた形・単複・前後の空白で書いた名前で当たる op
    (名前そのものが先)を足す。``"telecentric lens"`` は 0 件だった。``--sort`` は正規形で比べる
    (``IMAGE`` が台帳の ``image2d`` を落としていた)。

    ★2026-12-20(FIND1 M2、F1・F2): 名前の段の後ろに、説明で当たる op(``search_ops`` の順位のまま、名前の段に
    無い物を ``--limit`` 行、要約つき)と、索引の外の ``import fullseye`` で呼べる関数(op ではない印つき)を足す。
    出力の順: 名前の段 → ``--- N ops match ---``(N は名前の段の数。この形の行は 1 本だけ)→ 説明の段 → 関数の段
    → 締めの 1 行(台帳の添え書き・0 件の行・``next:`` のどれか 1 つ)。0 件の行は効いている絞り込みを書き、
    「無い」とは言わない。説明の検索が走らなかった時は理由を言い、0 件と言わない。``--name-only`` は説明の段と
    関数の段を省き、``--image-only`` は ``--name-only`` を含む(画像の語彙の従来の一覧)。素の一覧は変えない。
    """
    import api as _api
    from fullseye import opdiscover as _od
    if a.sort:
        try:
            _vocab_type("sort")(a.sort)
        except argparse.ArgumentTypeError as exc:
            print("%s: error: %s" % (_prog(), exc), file=sys.stderr)
            raise SystemExit(2) from None
    if a.include_ledger and a.image_only:
        # Opposite requests. --image-only used to win without a word. / 逆向きの 2 つの旗は黙って片方を勝たせない。
        print("%s: error: --include-ledger and --image-only cannot be used together "
              "(the first adds the typed-ledger ops, the second leaves them out)" % _prog(), file=sys.stderr)
        raise SystemExit(2)
    rows = _all_ops()
    ledger = _api.ledger_rows()
    kw = _api._fold(a.search or "")                      # 大小とアクセントを畳む(GenSpark N85 / N132)

    # A search or a sort filter looks in every tier: "0 ops match" must never be a statement about the image vocabulary
    # alone (2026-12-18: `ops --search telecentric` said 0 while 7 ops exist; 2,889 of 3,853 ops are typed-ledger).
    # A plain listing keeps the image vocabulary, and says how many ops it leaves out.
    # 検索語や型の絞り込みがあれば全層を探す。素の一覧だけは従来の画像の語彙で、省いた件数を示す。
    # A blank search word (`--search " "`) is not a filter: it lists the image vocabulary, as it did in 1.3.0.
    # 空白だけの検索語は絞り込みに数えない(1.3.0 と同じ一覧)。照合そのものは変えない。
    _filtered = bool(kw.strip() or a.sort)
    _all_tiers = bool(a.include_ledger or _filtered) and not a.image_only
    shown = rows + (ledger if _all_tiers else [])
    canonical_sort = None
    if a.sort:
        from fullseye.opsearch import normalize_sort
        # Compare in the canonical form: `--sort IMAGE` used to drop the 402 ledger ops whose sort is `image2d`
        # (A-5). / 正規形で比べる(大文字の IMAGE が台帳の image2d を落としていた)。
        canonical_sort = normalize_sort(a.sort.lower())

    def _keep(r):
        if not a.sort:
            return True
        # Preserve an exact legacy row spelling (mask/video/seq) before
        # falling back to the graph alias. / 行に実在する語を優先する。
        exact = _api._fold(a.sort) == _api._fold(r["in_sort"] or "")
        return exact or canonical_sort == normalize_sort(r["in_sort"])

    # Surrounding blanks are cut from a search word ("  telecentric  " found nothing, A-6). A blank-only word keeps
    # its 1.3.1 meaning (the plain listing). / 前後の空白は切る(空白だけの語は 1.3.1 のまま)。
    query = (a.search or "").strip() or (a.search or "")
    legacy = _od.legacy_substring(query)

    def _order(found):
        """The name stage: the old rule's hits in the old order, then the new spellings (the exact name first).
        / 名前の段: 今の規則の当たりを今の並びで先に、新しい照合の当たり(名前そのものが先)を後ろに。"""
        return ([h.row for h in found if h.legacy]
                + [h.row for h in found if not h.legacy and h.match == "exact"]
                + [h.row for h in found if not h.legacy and h.match != "exact"])

    def _pool(pool):
        return sorted(pool, key=lambda r: (r["tier"], r["in_sort"] or "", r["name"]))

    def _hits(pool):
        return _order(_od.name_stage(query, _pool(pool), legacy=legacy, keep=_keep))

    # `--name-only` skips the description and function stages; `--image-only` implies it (the image vocabulary only;
    # the description stage looks in every tier). / --name-only は説明の段と関数の段を省く。--image-only はそれを含む。
    name_only = bool(a.name_only or a.image_only)
    searching = bool(query.strip())
    found = _od.discover(query, _pool(shown), legacy=legacy, keep=_keep, limit=a.limit, name_only=name_only,
                         surface="cli")
    listed = _order(found["name_matches"])
    for r in listed:
        print(_ops_row_line(r))
    n_shown = len(listed)
    print("--- %d ops match ---" % n_shown)
    if found["description_error"]:
        # Not "0 by description": the description index could not be read. / 説明の検索が走らなかった(0 件ではない)。
        print("--- description search did not run: %s ---" % found["description_error"])
    desc = found["description_matches"]
    n_desc = len(desc["ops"]) if desc else 0
    if n_desc:
        more = ("; %d index rows matched a word; --limit N for more" % desc["total"]) if desc["truncated"] else ""
        print("--- %d more by description (ranked%s) ---" % (n_desc, more))
        for d in desc["ops"]:
            print(_ops_row_line(d["row"], ("  # " + d["summary"]) if d["summary"] else ""))
    fns = found["functions"]
    n_fns = len(fns["functions"]) if fns else 0
    if n_fns:
        cut = ("; %d of %d shown" % (n_fns, fns["total"])) if fns["truncated"] else ""
        print("--- %d functions callable as fullseye.<name> (not typed ops; they do not go in a pipeline)%s ---"
              % (n_fns, cut))
        for f in fns["functions"]:
            print("%-26s function  %s%s" % (f["name"], f["call"], ("  # " + f["doc"]) if f["doc"] else ""))
    # The closing line is one of three: the typed-ledger note, the zero-hit line, or `next:`.
    # / 締めの行は 3 つのどれか 1 つ(台帳の添え書き・0 件の行・next:)。
    if not _all_tiers:
        hidden = len(_hits(ledger))
        if hidden:
            # The note names the step that works for THIS command line, and the count that step will print.
            # (1.3.1 as first built told an --image-only search to add --include-ledger or --search: both were no-ops.)
            # 添え書きは、今の指定で実際に効く手段と、その時に出る件数を言う。
            if a.image_only and _filtered:
                step = "remove --image-only to list all %d"
            elif a.image_only:
                step = "replace --image-only with --include-ledger to list all %d"
            else:
                step = "add --include-ledger to list all %d, or give --search <word> to look in every tier"
            print("--- %d more ops are in the typed ledger (not listed here); %s ---"
                  % (hidden, step % (n_shown + hidden)))
            return 0
    filters = (["--sort %s" % a.sort] if a.sort else []) + (["--image-only"] if a.image_only else [])
    if not (n_shown or n_desc or n_fns) and (searching or filters):
        from fullseye.setup_cmd import detect_lang
        # Zero hits are not "absent": name the filters in force and what to try next (HOW_TO_FIND).
        # / 0 件は「無い」ではない。効いている絞り込みと次に試す事を言う。
        print("--- %s ---" % _od.zero_hint(query, "cli", filters=filters, name_only=name_only,
                                          description_error=found["description_error"], lang=detect_lang()))
    elif searching:
        print("--- next: fullseye help <op> ---")
    return 0


def _json_safe(value):
    """``--json`` の出力を厳密な JSON にする(NaN・無限大の既定値は文字列)。"""
    import math as _math
    if isinstance(value, float) and not _math.isfinite(value):
        return "NaN" if _math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _help_param_text(p):
    default = p.get("default")
    text = "%s=%r" % (p.get("name"), default) if default is not None else "%s" % p.get("name")
    return text + (" [%s]" % p["unit"] if p.get("unit") else "")


def _summary_one_line(text, limit=200):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _has_summary_line(name):
    """``fullseye has`` の最後に足す 1 行(FIND1 M3)。要約が無ければ何も出さない。"""
    from fullseye import opdiscover as _od
    from fullseye.setup_cmd import detect_lang
    try:
        d = _od.describe_op(name, lang=detect_lang())
    except Exception:                                    # noqa: BLE001 - 足す 1 行のために has を落とさない
        return
    text = next((v["summary"] for v in d["variants"] if v.get("summary")), "") if d["found"] else ""
    if not text and d.get("algo"):
        text = d["algo"].get("doc") or ""
    if text:
        print("  summary: %s (details: %s help %s)" % (_summary_one_line(text), _prog(), d["name"]))


def cmd_help(a):
    """``fullseye help <op>``: op 1 件の説明(FIND1 M3、F6)。

    同梱の索引とカードから作る(生きた registry でなく配布物の側。optional の依存が無い環境でも説明は出る)。
    終了コード: op・別名・汎用アルゴリズムの層は 0(この環境で使えない op も、説明を出して 0。``has`` は 1)。
    呼べる op が無い名前(HALCON の参照だけ)と知らない名前は 1。引数なしは探し方を出して 0。
    """
    from fullseye import opdiscover as _od
    from fullseye.setup_cmd import detect_lang
    lang = detect_lang()
    prog = _prog()
    if not (a.op or "").strip():
        print(_od.how_to_find("cli_help", lang))
        print()
        print("%s help <op>   read one op: summary, how to call it, whether MCP runs it, its parameters"
              " / op 1 件の説明(要約・呼び方・MCP で走るか・引数)" % prog)
        print("  (the same with fullseye help <op> in an installed CLI; JSON: --json)")
        return 0
    d = _od.describe_op(a.op, lang=lang)
    if getattr(a, "json", False):
        print(json.dumps(_json_safe(d), ensure_ascii=False, indent=1, allow_nan=False))
        return 0 if d["found"] else 1
    if d["kind"] == "algo":
        al = d["algo"]
        print("IMPLEMENTED (general-algorithm tier): name=%s  %s->%s  tier=algo" % (d["name"], al["in_sort"], al["out_sort"]))
        print("  summary: %s" % _summary_one_line(al.get("doc") or al.get("category") or d["name"], 400))
        print("  call:    %s algo run %s --seq 3,1,2   (python: fullseye.run_algo(%r, ...); not an image op)"
              % (prog, d["name"], d["name"]))
        return 0
    if d["kind"] == "reference_only":
        disp = d.get("disposition") or {}
        print("NOT genuinely implemented: %s" % d["query"])
        print("  disposition: %s" % disp.get("status"))
        print("  reason: %s  [chapter=%s, arity=%s]" % (disp.get("reason"), disp.get("chapter"), disp.get("arity")))
        if d["near"]:
            print("  near ops: %s" % ", ".join(d["near"]))
        print("  search: %s ops --search <words>" % prog)
        return 1
    if not d["found"]:
        print("unknown op: %s" % d["query"])
        if d["near"]:
            print("  did you mean: %s" % ", ".join(d["near"]))
        print("  search: %s ops --search <words>   (%s)" % (prog, _od.HOW_TO_FIND["zero"].in_lang(lang)))
        return 1
    name = d["name"]
    if not d["available"]:
        print("NOT AVAILABLE in this environment: %s" % d["unavailable"])
    if d["kind"] == "alias":
        if d.get("alias_kind") == "halcon":
            others = d["shared_alias"]
            print("%s is the HALCON name %s; shown: %s%s" % (
                d["query"], d["alias"], name,
                ("; %d other ops take the same HALCON name: %s" % (len(others), ", ".join(others))) if others else ""))
        else:
            print("%s is an alias of %s" % (d["query"], name))
    for v in d["variants"]:
        if v["tier"] == "ledger":
            print("IMPLEMENTED (typed ledger): name=%s  %s->%s  ledger=%s  module=%s  tier=ledger"
                  % (name, v["in_sort"] or "?", v["out_sort"] or "?", v["ledger"], v["module"]))
        else:
            print("IMPLEMENTED: halcon=%s  name=%s  %s->%s  tier=%s"
                  % (v["halcon"] or "-", name, v["in_sort"] or "?", v["out_sort"] or "?", v["tier"]))
        if v["summary_en"]:
            print("  summary: %s" % _summary_one_line(v["summary_en"], 400))
        if v["summary_ja"]:
            print("  要約:    %s" % _summary_one_line(v["summary_ja"], 400))
        if v["call"]:
            print("  call:    %s" % v["call"])
        print("  MCP:     %s" % ("runs in fullseye_pipeline" if v["mcp_executable"]
                                 else "not executable in MCP (%s)" % _summary_one_line(v["mcp_reason"], 160)))
        if v["parameters"]:
            print("  parameters: %s" % _summary_one_line("; ".join(_help_param_text(p) for p in v["parameters"]), 400))
        if v["cautions"]:
            print("  cautions: %s" % "; ".join(v["cautions"]))
        if v["note"]:
            print("  note:    %s" % v["note"])
    if d.get("also_halcon_of"):
        print("  also the HALCON name of: %s" % ", ".join(d["also_halcon_of"]))
    print("  more:    MCP fullseye_op_help {\"name\": %s}   |   Python: fullseye.op_assist(%r)"
          % (json.dumps(name), name))
    return 0


def _disposition(op):
    p = os.path.join(HERE, "docs", "OP_DISPOSITION.json")
    if not os.path.exists(p):
        return None
    return json.load(open(p, encoding="utf-8"))["dispositions"].get(op)


def cmd_has(a):
    rows = _all_ops()
    q = a.op.lower()
    hits = [r for r in rows if q in (r["name"].lower(), (r["halcon"] or "").lower())]
    if not hits:
        # ★2026-09-20(GenSpark 第 37 報 N131): 台帳 op(`color_lut`)と汎用アルゴリズム(`quicksort`)は索引に
        # 載っているのに `has` が「unknown」と答えていた —— 発見面(索引)と判定面(registry + nary)が別だった。
        # 索引(同梱複製)の台帳行と algo 層をここで引く。
        import api as _api
        row = _api._shipped_index().get(a.op) or {}
        if row.get("tier") == "ledger":
            print("IMPLEMENTED (typed ledger): name=%s  %s->%s  ledger=%s  module=%s  tier=ledger"
                  % (a.op, row.get("in_sort") or "?", row.get("out_sort") or "?", row.get("ledger"), row.get("module")))
            print("  call: python: fullseye.op_run(%r, <inputs>)   — fullseye.op_assist(%r) shows inputs and parameters"
                  % (a.op, a.op))
            _has_summary_line(a.op)
            return 0
        try:
            import algo as _algo
            aop = _algo.find_algo(a.op)
        except Exception:                                # noqa: BLE001 - algo tier optional
            aop = None
        if aop is not None:
            print("IMPLEMENTED (general-algorithm tier): name=%s  %s->%s  tier=algo" % (aop.name, aop.in_sort, aop.out_sort))
            print("  call: %s algo run %s --seq 3,1,2   (python: fullseye.list_ops(include_algo=True); not an image op)"
                  % (_prog(), aop.name))
            _has_summary_line(aop.name)
            return 0
        # ★2026-11-11(外部監査 v1.0.0): 索引に在る op が optional 依存(extra)の不足で登録されていないとき、
        #   「unknown op」と言っていた(`apply` は MissingBackendError で正しく案内する)。在るが足りない、と言う。
        import api as _api
        import opnames as _opnames
        hint = _api._explain_unregistered(_opnames.REGISTRY_ALIASES.get(a.op, a.op))
        if hint is not None:
            print("EXISTS but not available in this environment: %s" % hint)
            _has_summary_line(a.op)
            return 1
        # Every one of the 2313 real ops still gets a truthful response.
        d = _disposition(a.op)
        if d:
            print("NOT genuinely implemented: %s" % a.op)
            print("  disposition: %s" % d["status"])
            print("  reason: %s  [chapter=%s, arity=%d]" % (d["reason"], d["chapter"], d["arity"]))
            return 0
        near_names = _api.near_op_names(a.op)
        if near_names:
            print("  did you mean: %s" % ", ".join(near_names))
        near = [r for r in rows if q in r["name"].lower() or q in (r["halcon"] or "").lower()]
        print("unknown op: %s — neither an op name, a HALCON alias, nor a HALCON reference operator "
              "(search: %s ops --search <word>, or fullseye.op_find('<words>'))" % (a.op, _prog()))
        if near:
            print("  near:", ", ".join(sorted({r["halcon"] or r["name"] for r in near}))[:400])
        return 1
    for r in hits:
        print("IMPLEMENTED: halcon=%s  name=%s  %s->%s  tier=%s"
              % (r["halcon"], r["name"], r["in_sort"], r["out_sort"], r["tier"]))
        if r["tier"] == "registry":
            nm = r["halcon"] or r["name"]
            print("  call: fullseye apply %s <in> <out> --a A --b B   (installed CLI; in a checkout: py -3.11 imgevolve.py apply %s ...)"
                  % (nm, nm))
            print("        python: fullseye.apply(img, %r, a, b)" % r["name"])
        else:
            print("  n-ary (%d inputs) — use imgops_nary.build_nary() programmatically" % r.get("arity", 2))
    # FIND1 M3: the last line(s) say what the op does and where to read more. / 最後に要約と、詳しい説明の入口。
    for nm in dict.fromkeys(r["name"] for r in hits):
        _has_summary_line(nm)
    return 0


def _find_op(ops, key):
    # Exact op name wins; only then fall back to the HALCON alias. Several ops
    # share a halcon alias (e.g. remove_small carries halcon='select_shape'),
    # so first-match-wins on (name OR halcon) could bind `apply <name>` to an
    # unrelated op. Among halcon matches, prefer the canonical op (name==halcon).
    for o in ops.REGISTRY:
        if o.name == key:
            return o
    # Canonical alias (opnames.REGISTRY_ALIASES, phase 1): same rule and order as api.find_op.
    import opnames as _opnames
    target = _opnames.REGISTRY_ALIASES.get(key)
    if target is not None:
        return _find_op(ops, target)
    halcon_hits = [o for o in ops.REGISTRY if o.halcon == key]
    if not halcon_hits:
        return None
    for o in halcon_hits:
        if o.name == o.halcon:
            return o
    return halcon_hits[0]


def _apply_nary(a, nop):
    """``apply <nary op> A OUT --input2 B``: the n-ary tier from the CLI (GenSpark N60, 2026-09-20)."""
    import api as _api
    if sys.argv[1] == "--version":
        print("fullseye %s" % _api.__version__)
        return 0
    if not a.input2:
        raise SystemExit("%r takes %d inputs (%s): pass the second image with --input2 PATH, e.g.\n  %s apply %s %s %s --input2 <second.png>"
                         % (nop.name, nop.arity, " + ".join(nop.in_sorts), _prog(), nop.name, a.inp, a.out))
    if nop.arity != 2:
        raise SystemExit("%r takes %d inputs; the CLI carries two (--input2). Use fullseye.apply([...], %r) in Python."
                         % (nop.name, nop.arity, nop.name))
    xs = [_imread(a.inp, nop.in_sorts[0]), _imread(a.input2, nop.in_sorts[1])]
    out = _api.apply(xs, nop.name, a.a, a.b, on_error="raise")
    _imwrite(a.out, out)
    print("applied %s (%s -> %s) -> %s" % (nop.name, " + ".join(nop.in_sorts), nop.out_sort, a.out))
    return 0


def cmd_apply(a):
    ops = _load_registry()
    op = _find_op(ops, a.op)
    if op is None:
        import api as _api
        nop = _api._nary_by_name().get(a.op)
        if nop is not None:
            return _apply_nary(a, nop)
        raise SystemExit("unknown op %r (try: %s has %s)" % (a.op, _prog(), a.op))
    if a.input2:
        raise SystemExit("%r takes one input; --input2 is for the n-ary ops (see: %s ops --search nary)"
                         % (op.name, _prog()))
    v = _imread(a.inp, op.in_sort)
    # ★2026-11-05(敵対的検証 C1 の兄弟): 以前は生の ops.RT を呼び、apply の入口の契約(ノブの有限性・
    #   0..1 の範囲、空・次元、extra_checks、fallback の guard と台帳)を飛ばしていた —— `--a 5` / `--a nan`
    #   が黙って通った。n 項の枝(_apply_nary)と同じく api.apply を on_error="raise" で通す(CLI は fail-closed)。
    import api as _api
    out = _api.apply(v, op.name, a.a, a.b, on_error="raise")
    if op.out_sort == "feature":
        print("feature %s = %s" % (op.halcon or op.name, float(np.asarray(out).reshape(-1)[0])))
        return 0
    if op.out_sort == "contour":
        H, W = out["shape"]
        mask = np.zeros((H, W), np.float64)
        for c in out["cs"]:
            idx = np.clip(np.round(c).astype(int), [0, 0], [H - 1, W - 1])
            mask[idx[:, 0], idx[:, 1]] = 1.0
        _imwrite(a.out, mask)
        print("contour %s: %d contours -> %s (rasterised)" % (op.halcon or op.name, len(out["cs"]), a.out))
        return 0
    _imwrite(a.out, out)
    print("applied %s (%s->%s) -> %s" % (op.halcon or op.name, op.in_sort, op.out_sort, a.out))
    return 0


def cmd_pipeline(a):
    ops = _load_registry()
    names = [s.strip() for s in a.ops.split(",") if s.strip()]
    if not names:
        raise SystemExit("--ops must name at least one op (comma-separated), got %r" % a.ops)   # GenSpark N146: 生の IndexError だった
    resolved = []
    for nm in names:
        op = _find_op(ops, nm)
        if op is None:
            raise SystemExit("unknown op in pipeline: %r" % nm)
        resolved.append(op)
    v = _imread(a.inp, resolved[0].in_sort)
    # ★2026-11-05(敵対的検証 C1 の兄弟): 段ごとに生の ops.RT を呼んでいたので、型連鎖
    #   (gaussian,vol_gaussian)もノブも検査されなかった。run_pipeline(何も走らせる前に型連鎖とノブを
    #   検査する)を on_error="raise" で通す。
    import api as _api
    v = _api.run_pipeline(v, [(op.name, a.a, a.b) for op in resolved], on_error="raise")
    if isinstance(v, np.ndarray):
        _imwrite(a.out, v)
        print("pipeline %s -> %s %s" % (" -> ".join(names), a.out, getattr(v, "shape", "")))
    else:
        print("pipeline %s -> %s" % (" -> ".join(names), type(v).__name__))
    return 0


def cmd_run(a):
    """Run a saved pipeline (Studio JSON or an ops string) via FullseyeEngine."""
    import engine
    import imgio
    if str(a.pipeline).lower().endswith(".json"):
        eng = engine.load_pipeline(a.pipeline)
    else:
        eng = engine.FullseyeEngine.from_ops(a.pipeline, a=a.a, b=a.b)

    described_problems = None
    if a.describe or a.to_python:
        if a.to_python:
            print(eng.to_python())
        else:
            print("pipeline %r: %s -> %s" % (eng.name, eng.input_sort(), eng.output_sort()))
            for d in eng.describe():
                mark = "" if d["known"] else "   [UNKNOWN OP]"
                print("  %2d. %-24s a=%.2f b=%.2f   [%s -> %s]%s"
                      % (d["index"], d["op"], d["a"], d["b"], d["in_sort"], d["out_sort"], mark))
            described_problems = eng.validate()
            for p in described_problems:
                print("  ! %-7s stage %d: %s" % (p["severity"], p["index"], p["message"]))
        if a.inp is None:
            if described_problems is not None:
                errors = [p for p in described_problems if p["severity"] == "error"]
                if errors:
                    raise SystemExit("pipeline has errors: " + "; ".join(p["message"] for p in errors))
            return 0

    errors = [p for p in eng.validate() if p["severity"] == "error"]
    if errors:
        raise SystemExit("pipeline has errors: " + "; ".join(p["message"] for p in errors))
    if a.inp is None:
        raise SystemExit("need an input image (or use --describe / --to-python)")

    _image_codec()                  # 読み書きの部品が 1 つも無ければ 1 行で止める(imgio の ValueError の traceback にしない)
    img = imgio.load(a.inp)
    if a.stepwise:
        for i, s in enumerate(eng.run_stepwise(img)):
            shp = getattr(s, "shape", type(s).__name__)
            if a.out and isinstance(s, np.ndarray) and s.ndim in (2, 3):
                base, ext = os.path.splitext(a.out)
                imgio.save("%s_%02d%s" % (base, i, ext or ".png"), s)
            print("  step %2d  %-24s -> %s" % (i, eng.stages[i][0], shp))
        return 0

    result = eng.run(img, upto=a.upto)
    if isinstance(result, np.ndarray) and result.ndim in (2, 3):
        if a.out:
            imgio.save(a.out, result)
            print("run %s -> %s %s" % (eng.name, a.out, result.shape))
        else:
            print("run %s -> result %s (pass --out to save)" % (eng.name, result.shape))
    else:
        print("run %s -> %s = %r" % (eng.name, type(result).__name__, result))
    return 0


def cmd_coverage(a):
    import honest_summary
    return honest_summary.main()


def _prog() -> str:
    """呼ばれ方に合わせた CLI 名: console_script なら ``fullseye``、checkout なら ``py -3.11 imgevolve.py``。"""
    import re as _re
    import sys as _s
    # ★os.path.basename は実行 OS の区切りしか知らない —— Linux では ``C:\\...\\fullseye.exe`` が丸ごと 1 要素になり
    # 「fullseye で始まらない」と判定された(手元 Windows 緑・CI Linux 赤)。両方の区切りで最後の要素を取る。
    base = _re.split(r"[\\/]", _s.argv[0] or "")[-1].lower()
    if base.startswith("fullseye"):
        return "fullseye"
    # ★2026-11-11(外部ユーザー指摘): ``python -m fullseye``(argv[0] は fullseye/__main__.py)は PyPI から入れた人の入口で、
    #   imgevolve.py は checkout にしか無い。-m 経由を checkout の綴りと取り違えて、無いファイルを勧めていた。
    if base == "__main__.py" and _re.split(r"[\\/]", _s.argv[0])[-2:-1] == ["fullseye"]:
        return "python -m fullseye"
    return "py -3.11 imgevolve.py"


def cmd_parity(a):
    # ★parity.main() は自分で sys.argv を読む —— サブコマンド名 "parity" が残っていると
    # 「unrecognized arguments: parity」で落ちていた(GenSpark 第 6 報 N6)。accel / bench と同じく argv を差し替える。
    import sys as _s
    _s.argv = ["parity.py"] + (["--out", a.out] if a.out else [])
    import parity
    return parity.main()


def cmd_accel(a):
    import sys as _s
    _s.argv = ["accel.py", "--device", a.device]
    import accel
    return accel.main()


def cmd_bench(a):
    import sys as _s
    _s.argv = ["bench.py", "--n", str(a.n), "--size", str(a.size), "--device", a.device]
    import bench
    return bench.main()


def _build_op_index():
    """`docs/OP_INDEX.json` の中身をそのまま返す(書き込みはしない)。

    ★`cmd_index` から切り出した(2026-09-06)。名前を `_` で始めるのは、これが CLI と
    検査のための内部関数で、ファサードから届く公開 API ではないから
    (`tests/test_public_reachability.py` が「見えない公開名」を数えて止める)。以前は組み立てが `cmd_index` の
    中にしか無く、鮮度を確かめる検査は `_all_ops()` を呼ぶしかなかった。すると
    **tier の再分類(color)が検査から見えない**ので、検査は「ずれている」と
    言い続けるか、tier を見ないよう緩めるかの二択になる。生成物そのものを
    返す関数を 1 つ置けば、検査は**公開されるものと同じもの**と比べられる。
    """
    rows = _all_ops()
    # 握り潰さない —— color 層が黙って空になると、tier の内訳だけが静かに縮む。
    import backends_color as CL
    cov = CL.coverage()
    col = set(cov["halcon_names"])
    # ★2026-10-18(外部レビュー 0.6.0 N228 の再現で見つけた): color 層は OpenCV が要る(extra `opencv`)。
    #   素の `pip install fullseye` では空が正しいのに、ここが無条件に assert していたので `fullseye index` が
    #   AssertionError で落ちていた。黙って空になるのを止めたいのは OpenCV が在るときだけ。
    assert col or not cov.get("has_cv2"), "color 層が空(backends_color.coverage が何も返さない)"
    for r in rows:
        if r["halcon"] in col:
            r["tier"] = "color"
    rows += _ledger_rows({r["name"] for r in rows})
    _assign_gpu_tier(rows)
    return {
        "n_ops": len(rows),
        "tiers": {t: sum(1 for r in rows if r["tier"] == t) for t in
                  sorted({r["tier"] for r in rows})},
        # 台帳 op には入力ゼロ(カタログを返すだけ)のものがあり in_sort が None。
        # None を sort の語彙に混ぜない(MCP が in_sort の enum に使う)。
        "sorts": sorted({r["in_sort"] for r in rows if r["in_sort"]}
                        | {r["out_sort"] for r in rows if r["out_sort"]}),
        "ops": sorted(rows, key=lambda r: (r["tier"], r["name"])),
    }


def _assign_gpu_tier(rows) -> None:
    """各 op 行に ``gpu_tier``(4 値)を付ける。規則は ``tools/gpu_tier_rules.py``
    (型 in_sort/out_sort と正本名簿 ``fullseye/data/gpu_required.json`` から導く)。
    手書きのフラグは drift するので、索引を組むこの一点でだけ機械的に付ける。"""
    # ★2026-11-04(統合 GPU): 規則は tools/ にあるので、imgevolve.py の隣に tools/ が無い置き方(変異探針の
    # 小さな作業木: imgevolve.py だけを写し、本体は PYTHONPATH で引く)では見つからず索引が組めなかった。
    # imgevolve.py の隣を先に、無ければ sys.path の各所の tools/ を探す。
    for base in [HERE] + [p for p in sys.path if p]:
        tools = os.path.join(base, "tools")
        if os.path.isfile(os.path.join(tools, "gpu_tier_rules.py")):
            if tools not in sys.path:
                sys.path.insert(0, tools)
            break
    import gpu_tier_rules
    gpu_tier_rules.assign(rows)


def _ledger_rows(taken):
    """型付き台帳(``opassist._LEDGERS`` の 33 族)を索引の行にする。

    ★2026-09-15 まで索引は ``ops.REGISTRY`` + n-ary の 918 op だけで、**台帳の
    1,025 op(optics 124 / 3d 357 / annotate 51 / reprconv 42 …)が 1 つも載って
    いなかった**。台帳は ``fullseye.op_find``(語幹検索)と ``fullseye.ledger``
    (属性呼び出し)から届くのに、機械可読の入口からは構造的に見えない ——
    [[feedback_registered_only_gates_miss_unregistered]] と同じ形で、索引の
    件数の門は「レジストリと一致」を見ていたので欠落に盲目だった。

    族の一覧は **``opassist._LEDGERS`` を正本にする**(``fs.op_find`` /
    ``fs.ledger`` が引く集合と同じ)。ここに別の表を持つと、族を足したときに
    片方だけ増える。

    * ``tier`` は ``"ledger"``、``ledger`` に台帳モジュール名、``dim`` に
      ノートの置き場(``docs/ops/<dim>/``)、``in_sorts`` に宣言入力の全部。
    * ``in_sort`` は宣言入力の先頭(無ければ None)。台帳の型語彙(``table`` /
      ``pairs`` / ``image2d`` …)はそのまま —— 2-D の語彙に翻訳すると
      「繋がる鎖」を偽る。
    * 同名は**先に来た族が勝つ**(``fullseye.ledger`` と同じ規則。実測の重複は
      ``gaussians_to_voxel`` の ops3d / opsreprconv だけ)。2-D レジストリと同名の
      台帳 op(``ops1d`` の 2 件、``ops3d`` の 1 件)は 2-D 側の行を残す ——
      その名前で ``fullseye.apply`` が動くのはそちらだから。
    * 族の import 失敗は**握らない**。台帳は numpy/scipy だけで組める一次モジュール
      なので、失敗は「壊れた checkout」であって「無い機能」ではない。

    ★2026-09-25: 組み立ての本体は ``api.ledger_rows()`` に移した。同じ規則の表が
    2 つ在ると、族を足したときに片方だけ増える —— 実際に ``api.list_ops()`` は
    この層を 1 op も返さないまま取り残されていた(上の註の逆向きの事故)。
    """
    import api as _api
    return [r for r in _api.ledger_rows() if r["name"] not in taken]


def _index_default_out() -> str:
    """既定の書き先。checkout では ``docs/OP_INDEX.json``(生成物の正本)、``docs/`` の無い場所 —— wheel の
    site-packages —— では **カレントディレクトリ**。

    ★2026-09-20(GenSpark 第 32 報 N115 / 第 55 報 N198): wheel から ``fullseye index`` を叩くと site-packages の
    中に ``docs/OP_INDEX.json`` を作り、同梱の ``fullseye/data/OP_INDEX.json`` と別の値(その環境の生きた
    registry)を持つ「3 つ目の索引」が生まれていた。インストール先に書かない。
    """
    # ★2026-10-18(外部レビュー 0.6.0 N228): checkout の判定が「HERE に docs/ が在るか」だけだった。wheel の
    #   HERE は site-packages そのものなので、別のパッケージが site-packages/docs/ を置いていると、そこへ
    #   OP_INDEX.json を書きに行く(読み取り専用の環境では落ちる)。checkout にしか無い正本の組で判定する。
    docs = os.path.join(HERE, "docs")
    is_checkout = (os.path.isfile(os.path.join(docs, "OP_INDEX.json"))
                   and os.path.isfile(os.path.join(HERE, "tools", "regen_all.py")))
    return os.path.join(docs, "OP_INDEX.json") if is_checkout else os.path.join(os.getcwd(), "OP_INDEX.json")


def _index_vs_shipped(rows) -> list:
    """生きた registry の索引と同梱索引の差を、理由(入っていない optional backend)つきの行にする。

    数が違うのは正常(同梱 = ビルド環境、CLI = この環境)だが、**違う理由を言わない数字は 3 系統目の真実に
    見える**(第 55 報 N198)。差集合と、その op が要る backend のうちこの環境に無いものを出す。
    """
    import api as _api_
    import ops as _ops_
    shipped = _api_._shipped_index()
    if not shipped:
        return ["[index] no shipped index found to compare against"]
    live = {r["name"] for r in rows}
    missing = sorted(n for n in shipped if n not in live)
    extra = sorted(n for n in live if n not in shipped)
    lines = []
    if not missing and not extra:
        return ["[index] this environment matches the shipped index (%d ops)" % len(shipped)]
    lines.append("[index] this environment vs the shipped index (fullseye/data/OP_INDEX.json, %d ops): "
                 "%d op(s) missing here, %d only here" % (len(shipped), len(missing), len(extra)))
    if missing:
        import importlib.util
        need: dict = {}
        for n in missing:
            for m in shipped[n].get("requires") or []:
                if importlib.util.find_spec(m) is None:
                    need.setdefault(m, []).append(n)
        lines.append("[index]   missing: %s%s" % (", ".join(missing[:10]), " …" if len(missing) > 10 else ""))
        deps = _ops_.OPTIONAL_DEPS
        for m, names in sorted(need.items()):
            pip, extra_name = deps.get(m, (m, None))
            lines.append("[index]   %d of them need %r (not installed here): pip install %s"
                         % (len(names), m, ('"fullseye[%s]"' % extra_name) if extra_name else pip))
        unexplained = [n for n in missing if not any(importlib.util.find_spec(m) is None for m in (shipped[n].get("requires") or []))]
        if unexplained:
            lines.append("[index]   %d missing for another reason (fullseye.FAILED_BACKENDS / fullseye has <name>): %s"
                         % (len(unexplained), ", ".join(unexplained[:10])))
    if extra:
        lines.append("[index]   only here (newer than the shipped copy): %s%s" % (", ".join(extra[:10]), " …" if len(extra) > 10 else ""))
    return lines


def cmd_index(a):
    out = _build_op_index()
    rows = out["ops"]
    p = a.out or _index_default_out()
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    order = ["registry", "nary", "ledger", "color"]
    tiers = out["tiers"]
    shown = " / ".join("%s %d" % (t, tiers[t]) for t in order if t in tiers)
    shown += "".join(" / %s %d" % (t, n) for t, n in tiers.items() if t not in order)
    print("[index] %d ops (%s) -> %s" % (len(rows), shown, p))
    for line in _index_vs_shipped(rows):
        print(line)
    return 0


def cmd_algo(a):
    """General-algorithm tier (algo-c parity): list / run / emit C or Python / difftest.

    A separate, opt-in tier from the image ops (sequences, not rasters). See
    ``algo.py`` and ``docs/GENERAL_ALGORITHMS.md``.
    """
    import algo
    if a.action == "list":
        for op in algo.ALGO_REGISTRY:
            print("%-10s %-4s->%-6s [%-6s]  %s"
                  % (op.name, op.in_sort, op.out_sort, op.category, op.provenance))
        print("--- %d general-algorithm ops (seq/scalar tier) ---" % len(algo.ALGO_REGISTRY))
        return 0
    if a.action == "run":
        if a.op is None or algo.find_algo(a.op) is None:
            raise SystemExit("run needs a known op (try: %s algo list)" % _prog())
        if not a.seq.strip():
            # ★2026-09-20(GenSpark 第 53 報 N187、再現): --seq 無しは空列を「ソートして」[] を印字し rc 0 だった。
            raise SystemExit("run needs --seq (comma-separated numbers), e.g. %s algo run %s --seq 3,1,2" % (_prog(), a.op))
        seq = [float(x) for x in a.seq.split(",") if x.strip()]
        print(algo.run_algo(a.op, seq))
        return 0
    if a.action in ("emit-c", "emit-py"):
        import algo_codegen
        if a.op is None or algo.find_algo(a.op) is None:
            raise SystemExit("%s needs a known op (try: %s algo list)" % (a.action, _prog()))
        op = algo.ALGO_BY_NAME[a.op]
        print(algo_codegen.emit_c(op) if a.action == "emit-c" else algo_codegen.emit_python(op))
        return 0
    if a.action == "difftest":
        import algo_difftest
        cc = None if a.no_c else "auto"
        names = algo.algo_names() if a.op in (None, "all") else [a.op]
        rc = 0
        for nm in names:
            if algo.find_algo(nm) is None:
                raise SystemExit("unknown algo op: %r (try: %s algo list)" % (nm, _prog()))
            r = algo_difftest.difftest(nm, a.workdir, cc=cc)
            cb = r["c_backend"]
            extra = (" bit_identical=%s" % cb.get("c_vs_python_bit_identical")) if cb.get("status") == "ran" else ""
            print("[algo:%s] python pass=%s | C %s%s | c_verified=%s -> passed=%s"
                  % (nm, r["python_pass"], cb.get("status"), extra, r["c_verified"], r["passed"]))
            if not r["passed"]:
                rc = 1
        return rc
    return 0


def cmd_synth(a):
    """Learn a texture from an image and synthesise a NEW, similar one (synth.py)."""
    import imgio
    import synth
    _image_codec()                  # run と同じ(cv2 も Pillow も無い環境で traceback にしない)
    img = imgio.load(a.inp)
    size = None
    if a.size:
        h, w = a.size.lower().split("x")
        size = (int(h), int(w))
    out = synth.synthesize_like(img, size=size, seed=a.seed, method=a.method)
    imgio.save(a.out, out)
    d = synth.feature_distance(img, out)
    nov = synth.patch_novelty(out, img)
    pyr = synth.pyramid_stat_distance(img, out)            # per-scale marginal match
    print("synth %s -> %s  spectrum_l2=%.4f hist_chi2=%.4f pyramid=%.4f novelty=%.5f"
          % (a.method, a.out, d["spectrum_l2"], d["hist_chi2"], pyr, nov))
    return 0


def cmd_samples(a):
    """Opt-in sample datasets: list URLs / open the save folder / (optionally) fetch.

    Nothing is bundled in the wheel — you fetch each dataset from its own source,
    so fullseye never redistributes third-party data.
    """
    import sample_data as sd
    act = a.action
    if act == "where":
        print(sd.data_dir()); return 0
    if act == "open":
        print("samples folder: %s" % sd.open_dir()); return 0
    if act == "list":
        print("Sample data is NOT bundled - fetch it from the source URL below.")
        print("folder: %s   (open it with: fullseye samples open)\n" % sd.data_dir())
        for e in sd.catalog():
            if a.category and e["category"] != a.category:
                continue
            have = "[have]" if sd.verify(e["id"]) else "[    ]"
            size = ("%.0f MB" % (e["bytes"] / 1e6)) if e.get("bytes") else "?"
            print("%s %-15s %-8s %s" % (have, e["id"], e["category"], e["name"]))
            print("        %s  commercial=%s  %s" % (e["license"], e["commercial"], size))
            print("        url : %s"
                  % (e["url"] or ("(no direct URL - source page) " + e["source_page"])))
            if e.get("attribution"):
                print("        cite: %s" % e["attribution"])
        return 0
    if act == "verify":
        ids = list(sd._BY_ID) if a.all else ([a.id] if a.id else [])
        if not ids:
            print("give a sample id or --all"); return 2
        rc = 0
        for i in ids:
            ok = sd.verify(i)
            print("%-15s %s" % (i, "OK" if ok else "missing/mismatch"))
            rc = rc or (0 if ok else 1)
        return rc
    if act == "download":
        if a.all:
            ids = [e["id"] for e in sd.catalog() if e["access"] == "direct"]
        elif a.category:
            ids = [e["id"] for e in sd.catalog()
                   if e["category"] == a.category and e["access"] == "direct"]
        elif a.id:
            ids = [a.id]
        else:
            print("give a sample id, --all, or --category <cat>"); return 2
        for i in ids:
            try:
                sd.download(i, yes=a.yes)
            except Exception as ex:  # fail-closed: report and move on
                print("[%s] error: %s" % (i, ex))
        if not a.yes:
            print("\n(nothing downloaded - add --yes to opt in)")
        return 0
    print("unknown action %r" % act); return 2


def _tolerate_unencodable_output() -> None:
    """標準出力 / 標準エラーで、その符号化で書けない文字を置き換える(符号化そのものは変えない)。

    ★2026-11-13(配布物の検証 M3): 日本語 Windows で出力をパイプやファイルへ回すと標準出力は cp932(strict)になり、
    help の「—」などで ``UnicodeEncodeError``(rc=1)になっていた —— ``fullseye --help > h.txt``・
    ``fullseye has <無い名前>``・``fullseye samples list``。標準出力は ``replace``(書けない字は ``?``)、
    標準エラーは Python の既定と同じ ``backslashreplace``。Windows の端末(コンソールは UTF-8)や UTF-8 の
    パイプでは置き換える字が無いので、見た目は変わらない。``fullseye setup`` の手当てと同じ。
    """
    for name, handler in (("stdout", "replace"), ("stderr", "backslashreplace")):
        stream = getattr(sys, name, None)
        if stream is None or getattr(stream, "errors", None) not in ("strict", "surrogateescape"):
            continue
        try:
            stream.reconfigure(errors=handler)
        except (AttributeError, ValueError, OSError):   # reconfigure の無い流れ(差し替えられた stdout など)
            pass


def _auto_register_studio_shortcut(argv) -> None:
    """対話コマンドの初回だけ Studio をメニューへ置く / one-time menu registration.

    ``setup`` は登録するかを自分で尋ね、``--dry-run`` では何も変更しない。
    ここで先に登録するとその契約を破るため、setup の全ての呼び方を通さない。
    ``shortcuts`` は標準ライブラリだけで、ここから PySide6 を import しない。
    """
    if list(argv[:1]) == ["setup"]:
        return
    try:
        from fullseye import shortcuts
        shortcuts.auto_register_on_first_command()
    except Exception:       # noqa: BLE001 -- an optional convenience must not break a CLI command
        pass


def _vocab_type(field):
    """argparse adapter for the shared vocabulary gate / CLI共通語彙検査。"""
    from fullseye.opsearch import _vocab_arg
    return _vocab_arg(field)


class _CliArgumentParser(argparse.ArgumentParser):
    """Keep invalid vocabulary diagnostics to one stderr line / CLIエラーを一行にする。"""

    def error(self, message):
        if "unknown sort" in message or "unknown dim" in message or "unknown category" in message:
            self.exit(2, "%s: error: %s\n" % (self.prog, message))
        super().error(message)


def _main() -> int:
    _tolerate_unencodable_output()
    _auto_register_studio_shortcut(sys.argv[1:])
    # ★help の実行例(2026-09-19、GenSpark 第 6 報 N9 / K2): 配布物では console_script `fullseye` が入口で、
    # `py -3.11 imgevolve.py` は checkout 専用の綴り。呼ばれ方に合わせて例文を書き換える。
    # ★利用者向けの名乗りは fullseye(imgevolve は旧作業名)。checkout 開発者向けの綴りは epilog にだけ残す。
    # ★2026-11-12: 引数なしは「必須引数が無い」エラー(rc=2)でなく、次に何をするかの案内を出す(rc=0)。
    #   `fullseye setup` は対話的な初期設定(fullseye/setup_cmd.py)。自前の argparse に丸ごと渡す。
    if len(sys.argv) == 1:
        from fullseye import setup_cmd as _sc
        # 大容量の optional backend は勝手に始めず、初回通常コマンドには明示入口だけを 1 行で出す。
        # Never begin a large optional install from a normal first command: print its explicit one-line entry only.
        print(_sc.full_install_hint(_sc.detect_lang()) or "fullseye setup --yes")
        return 0
    if sys.argv[1] == "setup":
        from fullseye import setup_cmd as _sc
        return _sc.main(sys.argv[2:])
    if sys.argv[1] == "doctor":
        from fullseye import doctor as _doctor
        return _doctor.main(sys.argv[2:])
    ap = _CliArgumentParser(prog=_prog() if _prog().startswith("python -m") else None,
                                 description=__doc__.replace("py -3.11 imgevolve.py", _prog())
                                 .replace("imgevolve — single CLI", "fullseye — single CLI", 1),
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="(installed: `fullseye <cmd>` or `python -m fullseye <cmd>`; "
                                        "for developers, in a checkout: `py -3.11 imgevolve.py <cmd>`)")
    import api as _api
    # The index generator runs before OP_GRAPH is generated; avoid making that
    # maintenance entry point depend on a later generated file.
    if sys.argv[1] == "index":
        sort_choices = "generated operator vocabulary"
        category_choices = "mesh, volume, reference, image"
    else:
        from fullseye.opsearch import known_categories, known_sorts
        sort_choices = ", ".join(sorted(known_sorts() | {"any"}))
        category_choices = ", ".join(sorted(known_categories()))
    ap.add_argument("--version", action="version", version="fullseye %s" % _api.__version__)   # N19: 無かった
    sub = ap.add_subparsers(dest="cmd", required=True)

    # FIND1 M4 (F9): `ops --help` ends with how to find an op (items 1-3 of opdiscover.HOW_TO_FIND, one source).
    from fullseye import opdiscover as _od_help
    from fullseye.setup_cmd import detect_lang as _detect_lang_help
    p = sub.add_parser("ops", help="list/search implemented operators",
                       formatter_class=argparse.RawDescriptionHelpFormatter,
                       epilog=_od_help.how_to_find("cli_epilog", _detect_lang_help()))
    # ★2026-10-18(外部レビュー 0.6.0 N217): `fullseye algo list` に倣って `fullseye ops list` と打つと
    #   rc=2(unrecognized arguments)だった。`list` は既定の動作と同じなので、語として受けて同じものを出す。
    p.add_argument("action", nargs="?", choices=["list"], default="list",
                   help="`list` (the default; accepted for symmetry with `fullseye algo list`)")
    p.add_argument("--search", default="",
                   help="part of an op name, HALCON name or category (case and accents ignored); looks in every tier;"
                        " then ops whose description matches (Japanese or English; --name-only to skip)"
                        " / 名前・HALCON 名・分類の部分一致(全層を探す)。続けて説明で当たる op(日本語・英語)")
    p.add_argument("--sort", type=str, default="",
                   help="input sort (choices: %s)" % sort_choices)
    p.add_argument("--include-ledger", action="store_true",
                   help="list the typed-ledger ops too (--search and --sort already look in every tier)"
                        " / 型付き台帳の op も並べる(--search / --sort を付けた時は既定で全層を探す)")
    # `--i` was an unambiguous argparse prefix of --include-ledger until --image-only arrived (1.3.1). Kept working,
    # not advertised. / 1.3.0 で通った省略形 --i を通す(--image-only が増えて曖昧になった)。
    p.add_argument("--i", dest="include_ledger", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--image-only", action="store_true",
                   help="keep to the image vocabulary (registry and n-ary), also with --search / --sort;"
                        " not with --include-ledger / 画像の語彙(レジストリと n-ary)だけを探す・並べる")
    p.add_argument("--name-only", action="store_true",
                   help="match op names only (spaces, hyphens and CamelCase are read as parts of a name);"
                        " skip the description search / 名前だけで探す(説明の検索をしない)")
    p.add_argument("--limit", type=_positive_int, default=10, metavar="N",
                   help="how many description matches to show after the name matches (default 10)"
                        " / 名前の段の後ろに出す、説明で当たった op の行数(既定 10)")
    p.set_defaults(fn=cmd_ops)

    # FIND1 M3: read one op (defined right after `ops`; G1 adds `guide` after `has`). / op 1 件の説明。
    p = sub.add_parser("help", help="read one op: summary, how to call it, whether MCP runs it, its parameters"
                                    " (no argument: how to find an op)")
    p.add_argument("op", nargs="?", default="", help="op name, HALCON name or alias (omit to see how to search)")
    p.add_argument("--json", action="store_true", help="print the description as JSON")
    p.set_defaults(fn=cmd_help)

    p = sub.add_parser("has", help="is a HALCON op implemented + how to call it")
    p.add_argument("op")
    p.set_defaults(fn=cmd_has)

    p = sub.add_parser("apply", help="apply one operator to an image (n-ary ops such as add_image: add --input2)")
    p.add_argument("op"); p.add_argument("inp"); p.add_argument("out")
    p.add_argument("--a", type=float, default=0.5); p.add_argument("--b", type=float, default=0.5)
    p.add_argument("--input2", default="", metavar="PATH",
                   help="second input for an n-ary op: apply add_image a.png out.png --input2 b.png")
    p.set_defaults(fn=cmd_apply)

    p = sub.add_parser("pipeline", help="apply a comma-separated op sequence")
    p.add_argument("inp"); p.add_argument("out"); p.add_argument("--ops", required=True)
    p.add_argument("--a", type=float, default=0.5); p.add_argument("--b", type=float, default=0.5)
    p.set_defaults(fn=cmd_pipeline)

    p = sub.add_parser("run", help="run a saved pipeline (JSON or ops string) via FullseyeEngine")
    p.add_argument("pipeline", help="a pipeline .json (Studio 'Save pipeline') or a comma-separated ops string")
    p.add_argument("inp", nargs="?", default=None, help="input image (omit with --describe / --to-python)")
    p.add_argument("--out", default="", help="save the result here")
    p.add_argument("--upto", type=int, default=None, help="run only stages 0..N")
    p.add_argument("--stepwise", action="store_true", help="report/save each stage's result")
    p.add_argument("--describe", action="store_true", help="print pipeline I/O + validation, then exit if no input")
    p.add_argument("--to-python", action="store_true", dest="to_python", help="print the pipeline as a Python function")
    p.add_argument("--a", type=float, default=0.5); p.add_argument("--b", type=float, default=0.5)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("coverage", help="print honest coverage numbers")
    p.set_defaults(fn=cmd_coverage)

    p = sub.add_parser("index", help="(re)write machine-readable docs/OP_INDEX.json")
    p.add_argument("--out", default="")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("parity", help="cross-backend parity evidence (independent impls agree)")
    p.add_argument("--out", default="", help="output directory")
    p.set_defaults(fn=cmd_parity)

    p = sub.add_parser("accel", help="GPU-ready batch backend: parity vs CPU registry ops")
    p.add_argument("--device", default="cpu")
    p.set_defaults(fn=cmd_accel)

    p = sub.add_parser("bench", help="throughput: CPU baseline vs batch (add --device cuda on a GPU); memory ~ 2 x n x size^2 x 8 bytes (default 200 x 256^2 = ~210 MB), use --n 50 --size 128 in a small container")
    p.add_argument("--n", type=int, default=200, help="images per batch (default 200)")
    p.add_argument("--size", type=int, default=256, help="image side in pixels (default 256)")
    p.add_argument("--device", default="cpu")
    p.set_defaults(fn=cmd_bench)

    p = sub.add_parser("algo", help="general-algorithm tier (algo-c): list/run/emit-c/emit-py/difftest")
    p.add_argument("action", choices=["list", "run", "emit-c", "emit-py", "difftest"])
    p.add_argument("op", nargs="?", default=None, help="op name (or 'all' for difftest)")
    p.add_argument("--seq", default="", help="run: comma-separated numbers, e.g. --seq 3,1,2")
    p.add_argument("--workdir", default="out/algo", help="difftest: where to emit/compile")
    p.add_argument("--no-c", action="store_true", help="difftest: force the honest C skip")
    p.set_defaults(fn=cmd_algo)

    p = sub.add_parser("synth", help="learn a texture from an image and synthesise a similar one")
    p.add_argument("inp"); p.add_argument("out")
    p.add_argument("--method", default="spectral", choices=["spectral", "pyramid", "patch"])
    p.add_argument("--size", default="", help="output HxW, e.g. 256x256 (default: source size)")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(fn=cmd_synth)

    p = sub.add_parser("samples",
                       help="opt-in sample datasets (not bundled): list URLs / open folder / fetch")
    p.add_argument("action", nargs="?", default="list", choices=["list", "open", "where", "download", "verify"],
                   help="list: show datasets+URLs; open: open the save folder; "
                        "download/verify: optional convenience")
    p.add_argument("id", nargs="?", default=None, help="a sample id (see `samples list`)")
    p.add_argument("--all", action="store_true", help="apply to all direct-download entries")
    p.add_argument("--category", type=_vocab_type("category"), default="",
                   help="sample category (choices: %s)" % category_choices)
    p.add_argument("--yes", action="store_true",
                   help="opt in to actually download (otherwise only prints what would be fetched)")
    p.set_defaults(fn=cmd_samples)

    p = sub.add_parser("setup", help="interactive first-time setup: check the environment, register Studio in the "
                                     "Start menu, install optional deps, set up AI integration "
                                     "(--yes / --dry-run / --lang ja|en)")
    p.add_argument("rest", nargs="*", help=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: __import__("fullseye.setup_cmd", fromlist=["main"]).main(a.rest))

    p = sub.add_parser("doctor", help="diagnose Windows/Python startup problems; --json for automation, --fix asks first")
    p.add_argument("rest", nargs="*", help=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: __import__("fullseye.doctor", fromlist=["main"]).main(a.rest))

    a = ap.parse_args()
    return a.fn(a)


def main() -> int:
    """CLI の入口で起動例外を案内へ変え、元の traceback も残す。 / Explain startup failures without hiding tracebacks."""
    try:
        return _main()
    except (ImportError, OSError, UnicodeError) as exc:
        from fullseye import startup_errors
        startup_errors.report(exc, "CLI")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
