"""imgevolve — single CLI entry point (designed to be usable by a future agent).

A future Claude Code session should be able to *use* this HALCON-parity library
without re-reading the source. Discover and invoke everything from here:

    py -3.11 imgevolve.py ops                    # list every implemented operator
    py -3.11 imgevolve.py ops --search edge      # search by name / halcon / category
    py -3.11 imgevolve.py ops --data-kind region  # filter by input data kind
    py -3.11 imgevolve.py search "remove noise"  # say what you want to do (ja/en/zh/tw/ko/de/hi)
    py -3.11 imgevolve.py has gauss_filter       # is a HALCON op implemented? how to call it
    py -3.11 imgevolve.py apply gauss_filter in.png out.png --a 0.6
    py -3.11 imgevolve.py apply add_image a.png out.png --input2 b.png   # n-ary op (two inputs)
    py -3.11 imgevolve.py pipeline in.png out.png --ops "gauss_filter,sobel_amp,otsu"
    py -3.11 imgevolve.py upgrade-check project --json  # inspect source and saved pipelines for 2.0 changes
    py -3.11 imgevolve.py show out.png           # show a picture in a window (returns at once, the window stays)
    py -3.11 imgevolve.py apply gauss_filter in.png out.png --show          # compute, write and show
    py -3.11 imgevolve.py pipeline in.png out.png --ops "gauss_filter,otsu" --show steps   # ... every step
    py -3.11 imgevolve.py windows                # the open windows: list, place, front, tile, zoom, save, close
    py -3.11 imgevolve.py coverage               # honest coverage numbers
    py -3.11 imgevolve.py index                  # (re)write docs/OP_INDEX.json (machine-readable)
    py -3.11 imgevolve.py algo list              # general-algorithm tier (sorts/reductions)
    py -3.11 imgevolve.py algo run quicksort --seq 3,1,2   # -> [1.0, 2.0, 3.0]
    py -3.11 imgevolve.py algo emit-c mergesort  # standalone, compilable C
    py -3.11 imgevolve.py algo difftest all      # honest gate (Python==oracle, C==Python bit-for-bit)
    py -3.11 imgevolve.py synth in.png out.png   # learn a texture -> synthesise a similar image
    py -3.11 imgevolve.py synth in.png out.png --method patch --size 320x320

Data kinds: image (gray H*W [0,1]) / color (H*W*3 RGB) / region (binary) / feature
(scalar) / contour (XLD) / volume (3-D). `apply` loads the input to match the
op's input data kind and serialises the output by its output data kind (feature -> printed,
contour -> point count + optional raster).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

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
    rows = [{"name": o.name, "halcon": o.halcon, "in_sort": o.in_kind,
             "out_sort": o.out_kind, "category": o.category, "tier": "registry",
             "module": ops.OP_MODULE.get(o.name, "ops"),
             "requires": ops.module_requirements(ops.OP_MODULE.get(o.name, "ops"))}
            for o in ops.REGISTRY]
    # ★握り潰さない(2026-09-06 の敵対的レビュー)。`imgops_nary` は numpy と
    # scipy しか要らない一次モジュールなので、import に失敗するのは「壊れた
    # checkout」であって「その環境には無い機能」ではない。以前は
    # `except Exception: pass` で、**この関数が生成器と検査の両方を兼ねている**
    # ため、17 op が丸ごと消えた索引を CI が緑のまま公開できた。
    import imgops_nary as NA
    rows += [{"name": o.name, "halcon": o.halcon, "in_sort": o.in_kinds[0],
              "out_sort": o.out_kind, "category": "nary", "tier": "nary",
              "arity": o.arity, "in_sorts": list(o.in_kinds)}
             for o in NA.build_nary()]
    assert len(rows) > len(ops.REGISTRY), "nary 層が空(build_nary が何も返さない)"
    return rows


# ---- image I/O ------------------------------------------------------------- #
#: 復号器が 1 つも無い時の 1 行(%s = 呼ばれ方に合わせた CLI 名)。ASCII だけで書く(cp932 の端末でも同じ文で出る)。
_NO_IMAGE_CODEC = ("%s: reading and writing image files needs OpenCV or Pillow, and neither is installed here. "
                   'Install one:  pip install "fullseye[opencv]"   (or:  pip install Pillow)')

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


def _as_mask(g, path):
    """The picture as a mask (above 0.5); a label picture that would lose labels is named with its file."""
    import api as _api
    _api._warn_if_labels_are_lost(g, os.path.basename(str(path)))
    return (g > 0.5).astype(np.float64)


def _from_window(path, sort):
    """``window:before`` as an input: the picture that this window shows (:func:`fullseye.windows`). ``None`` for a file."""
    from fullseye_view import ViewError, source_window, window_image
    name = source_window(path)
    if name is None:
        return None
    try:
        v, facts = window_image(name, sort if sort in ("color", "region") else "image")
    except (ValueError, OSError, ViewError) as exc:
        raise SystemExit("cannot read %s: %s" % (path, exc)) from None
    if facts["grey_from_colour"]:
        print("%s: %s shows a colour picture; this op computes with grey, so its grey version is used" % (facts["window"], facts["name"]),
              file=sys.stderr)
    return v


def _imread(path, sort, *, legacy_float=True, scale_op=None, exact_float=False):
    """Read a file or window with the requested channels / ファイル・窓を指定の色数で読む。"""
    shown = _from_window(path, sort)
    if shown is not None:
        return shown
    _image_codec()
    import imgio
    options = {}
    if scale_op and sort in ("image", "color"):
        from backend_safe import _notice
        options["_scale_notice"] = lambda dtype, note: _notice(scale_op, note["en"], slot=f"file:{dtype}")
    try:
        image = imgio.load(path, color=sort == "color", _legacy_float=legacy_float, _exact_float=exact_float, **options)
    except FileNotFoundError:
        raise SystemExit("cannot read %s: the path does not exist; check the path and current directory, "
                         "then run `fullseye doctor`." % path) from None
    except OSError as exc:
        raise SystemExit("cannot read %s (%s)" % (path, exc)) from None
    except ValueError as exc:
        _cli_decode_error(path, exc)
    return _as_mask(image, path) if sort == "region" else image


def _exact_output(args):
    """Whether output requests float samples / 出力が浮動小数標本を要求するか。"""
    return bool(args.out and (args.output_depth == "float" or args.out.lower().endswith(".npy")))


def _input_sort(a, sort):
    """How to read the input file: as *sort*, or with ``--channel-mode split`` as RGB when it is in colour."""
    if a.channel_mode is None:
        return sort
    from fullseye_view import source_window
    if source_window(a.inp) is not None:
        raise SystemExit("--channel-mode split reads image files, not windows; save the picture first")
    _check_cli_input_readable(a.inp)
    import imgio
    try:
        return "color" if imgio._file_is_color(a.inp) else sort
    except ValueError as e:
        raise SystemExit(str(e)) from None


def _channel_values(values) -> str:
    """The list of a split call: ``R=.. G=.. B=..`` for numbers, else what it holds."""
    if isinstance(values[0], (int, float, np.number)):
        return " ".join("%s=%s" % cv for cv in zip("RGB", values))
    return "%d x %s, one per channel" % (len(values), type(values[0]).__name__)


def _imwrite(path, v, depth=None, *, report=None):
    """Save CLI output and tell the caller about clipping / CLI 出力を保存しクリップを伝える。"""
    import imgio
    try:
        imgio._save_cli(path, v, depth, report=report or imgio._warn_image_save)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        raise SystemExit("cannot write %s (%s)" % (path, exc)) from None


def _add_output_depth(p, *, false_colour_default=False):
    """Describe this command's save modes / このコマンドの保存方式を案内する。"""
    default_help = ("omitted: grey outside [0, 1] or non-finite grey becomes false colour "
                    "and RGB(A) clips, with affected pixel count and range; "
                    "use np.clip(image, 0, 1) and replace NaN first for display; 8: clip to [0, 1]"
                    if false_colour_default else
                    "omitted or 8: clip to [0, 1], reporting affected pixels and range")
    p.add_argument("--output-depth", choices=("8", "16", "float"),
                   help=default_help + "; 16: normalized PNG/TIFF; float: float32 TIFF keeps samples "
                        "outside [0, 1], NaN and infinity; use .npy to keep the exact array")


# ---- the result: a file, a window, or both ---------------------------------- #
def _add_show(p):
    """``--show`` and the options of the window for a command that computes a picture."""
    from fullseye_view import add_colour_options, add_show_options
    p.add_argument("--show", nargs="?", const="result", choices=("result", "steps"),
                   help="show the result in a window; `--show steps` shows every step in the same window, one after the other"
                        " / 結果を窓に出す(steps = 途中の画像も順に)")
    add_show_options(p)
    add_colour_options(p)
    p.set_defaults(usage_error=p.error)


def _add_channel_mode(p):
    p.add_argument("--channel-mode", choices=["split"], default=None,
                   help="split: read a colour file as RGB and run the operator(s) on each channel by itself; images are "
                        "stacked, numbers printed per channel; masks, alpha and colour operators are refused "
                        "(default: the file is read as the operator needs it, usually grey)")


def _course(a, title=None):
    """What the person sees of this command: ``None`` (nothing) or a :class:`fullseye_view.Steps`.

    ``window:NAME`` as the output, and ``--window`` / ``--place`` / ``--screen``, mean ``--show`` too.
    """
    from fullseye_view import Steps, ViewError, source_window, target
    out = source_window(a.out) if a.out else None
    if out is not None:
        a.window, a.out = a.window or out, None
    elif not (a.show or a.window or a.place or a.screen or a.lut or a.range):
        return None
    try:
        if a.place:
            from fullseye_view_place import parse
            parse(a.place)
        sources = {source_window(p) for p in (a.inp, getattr(a, "input2", None)) if p} - {None}
        if not (a.window or a.place or a.screen) and len(sources) == 1:      # what comes from one window goes back into it
            a.window = target("window:" + sources.pop(), must=True)
        else:
            a.window = target(a.window)
        return Steps(a.show or "result", title=title, window=a.window, place=a.place, screen=a.screen, colours={"lut": a.lut, "range": a.range})
    except (ValueError, ViewError) as exc:
        a.usage_error(str(exc))


def _tell(course, a):
    """Print what the person sees now. A window that cannot open is no failure of the command: the file is written."""
    if course is not None:
        answer = course.done()
        if a.out:
            answer["file"] = os.path.abspath(a.out)
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(errors="backslashreplace")
        print(answer)


def _with_times(a):
    """The command, and after it the line with the times when they were asked for (exit code 4: slower than --limit)."""
    code = a.fn(a)
    if code or getattr(a, "report", None) is None:
        return code
    import fullseye_time_cli
    return fullseye_time_cli.finish(a)


def _clock(a):
    """The clock of ``apply`` and ``pipeline``; it measures nothing unless an option such as --time asks for it."""
    import fullseye_time_cli
    try:
        return fullseye_time_cli.start(a)
    except (OSError, ValueError) as exc:
        a.usage_error(str(exc))


def _where(a):
    return " -> %s" % a.out if a.out else ""


# ---- subcommands ----------------------------------------------------------- #
def _print_by_meaning(query, *, data_kind="", names=None, no_name_match=False):
    """意味の近い機能を 5 件、呼び方つきで出す。出した件数を返す。 / Print up to five functions close in meaning, with their calls.

    ``ops --search`` で名前が 1 件も当たらない時と ``search`` は、どちらもここを通る。
    ``names`` を渡すと、その名前だけに絞る(``--image-only``)。
    """
    from fullseye.opsearch import detect_lang, search_ops
    ja = detect_lang(query) == "ja"
    found = search_ops(query, 5 if names is None else 50, in_kind=data_kind or None)["ops"]
    found = [o for o in found if names is None or o["name"] in names][:5]
    if not found:
        print("意味の近い機能も見つかりません。別の言葉で探してください。" if ja else
              "No function close in meaning either. Try other words.")
        return 0
    if no_name_match:
        print("名前では一致なし。意味の近い機能:" if ja else "No name matches. Functions close in meaning:")
    else:
        print("意味の近い機能:" if ja else "Functions close in meaning:")
    for o in found:
        text = " ".join((o["summary"] or "").split())
        print("%s  %s -> %s" % (o["name"], o["in_kind"] or "-", o["out_kind"] or "-"))
        if text:
            print("    " + (text if len(text) <= 160 else text[:157] + "..."))
        if o.get("alias_note"):
            print("    " + o["alias_note"])
        print("    %s" % o["next_call"])
    print(("詳しい呼び方: %s has %s" if ja else "How to call it in full: %s has %s") % (_prog(), found[0]["name"]))
    return len(found)


def cmd_search(a):
    """やりたい事の言葉で探す。 / Find functions by what they do."""
    query = " ".join(a.query)
    if not query.strip():
        a.usage_error("say what you want to do, for example: search \"remove noise\"")
    return 0 if _print_by_meaning(query) else 1


def cmd_ops(a):
    """op の一覧。

    ★2026-09-25: この一覧はレジストリと n-ary しか見ておらず、``--search msa`` が
    **``0 ops match`` と言い切って**いた —— 台帳には 4 件在るのに。同じ欠陥は
    ``has`` では 2026-09-20 に(N131「発見面と判定面が別だった」)、``api.list_ops``
    では 2026-09-25 に塞がれており、**この一覧だけが 3 面目として残っていた**。

    既定の並びは据え置き(画像の語彙)。ただし**台帳に当たりが在るのに黙らない** ——
    件数の下に何件隠れているかを出す。0 件と「0 件に見えているだけ」は別物である。
    """
    import api as _api
    from fullseye._name_upgrades import alias_text, canonical, discovery_rows, names_for

    if a.include_ledger and a.image_only:
        # Opposite requests. --image-only used to win without a word. / 逆向きの 2 つの旗は黙って片方を勝たせない。
        print("%s: error: --include-ledger and --image-only cannot be used together "
              "(the first adds the typed-ledger ops, the second leaves them out)" % _prog(), file=sys.stderr)
        raise SystemExit(2)
    rows = list(discovery_rows(_all_ops(), query=a.search, every=not (a.search or "").strip()))  # 検索だけが 1 行にまとめる / only a search folds
    ledger = _api.ledger_rows()
    kw = _api._fold(a.search or "")                      # 大小とアクセントを畳む(GenSpark N85 / N132)
    query_name = kw.strip()
    preferred = canonical(query_name)

    # A search or a sort filter looks in every tier: "0 ops match" must never be a statement about the image vocabulary
    # alone (2026-12-18: `ops --search telecentric` said 0 while 7 ops exist; 2,889 of 3,853 ops are typed-ledger).
    # A plain listing keeps the image vocabulary, and says how many ops it leaves out.
    # 検索語や型の絞り込みがあれば全層を探す。素の一覧だけは従来の画像の語彙で、省いた件数を示す。
    # A blank search word (`--search " "`) is not a filter: it lists the image vocabulary, as it did in 1.3.0.
    # 空白だけの検索語は絞り込みに数えない(1.3.0 と同じ一覧)。照合そのものは変えない。
    _filtered = bool(kw.strip() or a.data_kind)
    _all_tiers = bool(a.include_ledger or _filtered) and not a.image_only
    shown = rows + (ledger if _all_tiers else [])
    def _hit(r):
        if a.data_kind:
            from fullseye.opsearch import normalize_data_kind
            # Preserve an exact legacy row spelling (mask/video/seq) before
            # falling back to the graph alias. / 行に実在する語を優先する。
            exact = _api._fold(a.data_kind) == _api._fold(r["in_sort"] or "")
            canonical = normalize_data_kind(a.data_kind) == normalize_data_kind(r["in_sort"])
            if not (exact or canonical):
                return False
        return not kw or kw in _api._fold(
            (r["name"] if r["tier"] == "ledger" else names_for(r["name"]))
            + " " + (r["halcon"] or "") + " " + (r["category"] or ""))

    # "ops --search 'show a png'": showing, reading and saving a picture and the windows come first, with the command.
    # 見せる・読む・保存する・窓を閉じる、と読める問いだけ、その関数と打ち方を先に出す。ほかの検索の出力は変わらない。
    everyday = []
    if kw.strip() and not a.data_kind and not a.image_only:
        import fullseye_view_words
        from fullseye.opsearch import detect_lang
        everyday = fullseye_view_words.rows(a.search, "cli", detect_lang(a.search))
    for row in everyday:
        print("%s: %s\n    %s" % (row["name"], row["summary"], row["next_call"]))
    everyday_names = {row["name"] for row in everyday}

    # The image vocabulary first, in the 1.3.0 order; typed-ledger rows after it. Sorting on the tier name alone put
    # "ledger" before "nary" / "registry", so once a search looked in every tier, `ops --search gaussian | head` showed
    # 13 ledger rows before `gaussian` (RV-REG-1). / 画像の語彙を 1.3.0 の順で先に、台帳の行はその後に。
    for r in sorted(shown, key=lambda r: (preferred != query_name and r["name"] != preferred,
                                         r["tier"] == "ledger", r["tier"], r["in_sort"] or "", r["name"])):
        if not _hit(r) or r["name"] in everyday_names:
            continue
        print("%-26s %-8s->%-8s  halcon=%-24s [%s/%s]"
              % (r["name"], r["in_sort"] or "-", r["out_sort"] or "-", r["halcon"] or "-",
                 r["tier"], r["category"]))
        if kw and r["tier"] == "registry" and (label := alias_text(r["name"])):
            print("    " + label)
    n_shown = len(everyday) + sum(1 for r in shown if _hit(r) and r["name"] not in everyday_names)
    print("--- %d ops match ---" % n_shown)
    hidden = 0 if _all_tiers else sum(1 for r in ledger if _hit(r))
    if not _all_tiers:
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
    if kw.strip() and not n_shown and not hidden:
        _print_by_meaning(a.search, data_kind=a.data_kind, no_name_match=True,
                          names={r["name"] for r in rows} if a.image_only else None)
    return 0


def _disposition(op):
    p = os.path.join(HERE, "docs", "OP_DISPOSITION.json")
    if not os.path.exists(p):
        return None
    return json.load(open(p, encoding="utf-8"))["dispositions"].get(op)


def cmd_has(a):
    from fullseye._name_upgrades import canonical, discovery_rows, history_for, notes

    if getattr(a, "history", False):
        history = history_for(a.op)
        if not history:
            print("No operator-name history for %r." % a.op)
            return 1
        for row in history:
            evidence = row["evidence"]
            print("{version} {date} | {event} | {old} → {keep} | {reason}".format(**row)
                  + " | {probes} probes, {differences} differences, {commit}".format(**evidence))
        return 0

    for line in notes(a.op, mark=""):
        print(line)
    a.op = canonical(a.op)
    rows = list(discovery_rows(_all_ops(), query=a.op))
    q = a.op.lower()
    hits = [r for r in rows if q in (r["name"].lower(), (r["halcon"] or "").lower())]
    import api as _api
    from opassist import ledger_halcon_map

    if not hits:
        for name, halcon in ledger_halcon_map().items():
            if halcon.lower() == q:
                row = _api._shipped_index().get(name, {})
                print("IMPLEMENTED (typed ledger): name=%s  %s->%s  tier=ledger"
                      % (name, row.get("in_sort", "?"), row.get("out_sort", "?")))
                print("  call: python: fullseye.ledger.%s(<inputs>)" % name)
                return 0
    exact = _api._shipped_index().get(a.op) or {}
    if not exact:
        # 公開済みの索引より新しい台帳も引ける / The live ledger can contain newer operators than the shipped index.
        from opassist import _ledger_entry

        ledger, entry = _ledger_entry(a.op)
        if entry is not None:
            inputs = entry.get("in", [])
            exact = {"tier": "ledger", "ledger": ledger, "module": entry.get("module"),
                     "in_sort": " × ".join(inputs), "out_sort": entry.get("out")}
    if hits and exact.get("tier") == "ledger" and not any(r["name"] == a.op for r in hits):
        # ★2026-12-25: `has measure_pairs` listed only m1_measure_pairs (a count under the same HALCON name), not the op of this very name.
        print("IMPLEMENTED (typed ledger): name=%s  %s->%s  ledger=%s  module=%s  tier=ledger"
              % (a.op, exact.get("in_sort") or "?", exact.get("out_sort") or "?", exact.get("ledger"), exact.get("module")))
        print("  call: python: fullseye.op_run(%r, <inputs>)   — fullseye.op_assist(%r) shows inputs and parameters" % (a.op, a.op))
        print("  another op has the same HALCON name; apply and pipelines take it by its own name:")
    if not hits:
        # ★2026-09-20(GenSpark 第 37 報 N131): 台帳 op(`color_lut`)と汎用アルゴリズム(`quicksort`)は索引に
        # 載っているのに `has` が「unknown」と答えていた —— 発見面(索引)と判定面(registry + nary)が別だった。
        # 索引(同梱複製)の台帳行と algo 層をここで引く。
        row = exact
        if row.get("tier") == "ledger":
            print("IMPLEMENTED (typed ledger): name=%s  %s->%s  ledger=%s  module=%s  tier=ledger"
                  % (a.op, row.get("in_sort") or "?", row.get("out_sort") or "?", row.get("ledger"), row.get("module")))
            print("  call: python: fullseye.op_run(%r, <inputs>)   — fullseye.op_assist(%r) shows inputs and parameters"
                  % (a.op, a.op))
            return 0
        try:
            import algo as _algo
            aop = _algo.find_algo(a.op)
        except Exception:                                # noqa: BLE001 - algo tier optional
            aop = None
        if aop is not None:
            print("IMPLEMENTED (general-algorithm tier): name=%s  %s->%s  tier=algo" % (aop.name, aop.in_kind, aop.out_kind))
            print("  call: %s algo run %s --seq 3,1,2   (python: fullseye.list_ops(include_algo=True); not an image op)"
                  % (_prog(), aop.name))
            return 0
        # ★2026-11-11(外部監査 v1.0.0): 索引に在る op が optional 依存(extra)の不足で登録されていないとき、
        #   「unknown op」と言っていた(`apply` は MissingBackendError で正しく案内する)。在るが足りない、と言う。
        import api as _api
        import opnames as _opnames
        hint = _api._explain_unregistered(_opnames.REGISTRY_ALIASES.get(a.op, a.op))
        if hint is not None:
            print("EXISTS but not available in this environment: %s" % hint)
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
        # imshow・view・destroyAllWindows など、ほかの道具で覚えた名前には、打つコマンドまで答える。
        import fullseye_view_words
        word = "close windows" if a.op.lower() == "windows" else a.op.rsplit(".", 1)[-1].replace("_", " ")
        for row in (fullseye_view_words.rows(word, "cli")
                    or (fullseye_view_words.rows("show", "cli") if "show_image" in near_names else [])):
            print("  %s: %s" % (row["summary"].rstrip("."), row["next_call"]))
        from fullseye import taskwords
        function = taskwords.function_row(a.op)
        if function is not None:
            print("PUBLIC FUNCTION (no operator, so not for apply or a pipeline): %s" % a.op)
            print("  call: python: %s" % function["next_call"])
            print("  " + function["summary"])
            return 0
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
            named = _api.find_op(r["name"])
            alias = _api.find_op(r["halcon"]) if r["halcon"] else None
            nm = r["halcon"] if named is not None and alias is named else r["name"]
            print("  call: fullseye apply %s <in> <out> --a A --b B   (installed CLI; in a checkout: py -3.11 imgevolve.py apply %s ...)"
                  % (nm, nm))
            print("        python: fullseye.apply(img, %r, a, b)" % r["name"])
        else:
            print("  n-ary (%d inputs) — use imgops_nary.build_nary() programmatically" % r.get("arity", 2))
    return 0


def _find_op(_ops, key):
    """CLI と API の名前解決を共有する。 / Use the API resolver for CLI calls."""
    import api

    return api.find_op(key)


def _refuse_other_op(name, op):
    """``apply measure_pairs``: the name of a typed operator does not run another op that shares its HALCON name."""
    import api as _api
    try:
        _api._refuse_other_op(name, op)
    except _api.UnknownOperatorError as exc:
        raise SystemExit(exc.args[0]) from None


class _RefusedValue(SystemExit, ValueError):
    """One line on the terminal; still a ``ValueError`` for code that calls :func:`main` and catches it."""


class _RefusedType(SystemExit, TypeError):
    """One line on the terminal; still a ``TypeError`` for code that calls :func:`main` and catches it."""


def _in_one_line(what, call, *args, **kwargs):
    """Run an entry of the facade; an input or a chain it refuses becomes one line on stderr and exit code 1, not a traceback."""
    try:
        return call(*args, **kwargs)
    except (ValueError, TypeError) as exc:
        kind = _RefusedValue if isinstance(exc, ValueError) else _RefusedType
        raise kind("cannot run %s: %s" % (what, exc)) from None


def _apply_nary(a, nop):
    """``apply <nary op> A OUT --input2 B``: the n-ary tier from the CLI (GenSpark N60, 2026-09-20)."""
    import api as _api
    if sys.argv[1] == "--version":
        print("fullseye %s" % _api.__version__)
        return 0
    if not a.input2:
        raise SystemExit("%r takes %d inputs (%s): pass the second image with --input2 PATH, e.g.\n  %s apply %s %s %s --input2 <second.png>"
                         % (nop.name, nop.arity, " + ".join(nop.in_kinds), _prog(), nop.name, a.inp, a.out))
    if nop.arity != 2:
        raise SystemExit("%r takes %d inputs; the CLI carries two (--input2). Use fullseye.apply([...], %r) in Python."
                         % (nop.name, nop.arity, nop.name))
    course = _course(a)
    if course is None and not a.out:
        a.usage_error("the following arguments are required: out (a file to write; or --show)")
    xs = [_imread(a.inp, nop.in_kinds[0], scale_op=nop.name, exact_float=_exact_output(a)),
          _imread(a.input2, nop.in_kinds[1], scale_op=None if nop.name in _api._NARY_KERNEL_SECOND else nop.name,
                  exact_float=_exact_output(a))]
    out = _in_one_line(nop.name, _api.apply, xs, nop.name, a.a, a.b, on_error="raise", show=course)
    if a.out:
        _imwrite(a.out, out, a.output_depth)
    print("applied %s (%s -> %s)%s" % (nop.name, " + ".join(nop.in_kinds), nop.out_kind, _where(a)))
    _tell(course, a)
    return 0


def _apply_show(a):
    """``fullseye apply show_image in.png [out.png]``: the same as ``fullseye show in.png``."""
    from fullseye_view import cli_show, source_window
    window = a.window or (source_window(a.out) if a.out else None)
    if a.out and source_window(a.out) is None:
        import api as _api
        from fullseye_view_source import read_picture
        _check_cli_input_readable(a.inp)
        try:
            _api.write_image(a.out, read_picture(a.inp)[0])
        except (OSError, ValueError) as exc:
            raise SystemExit("cannot write %s (%s)" % (a.out, exc)) from None
    return cli_show([a.inp] + ["--%s=%s" % (k, v) for k, v in (("window", window), ("place", a.place), ("screen", a.screen)) if v])


def _add_memory_limit(p):
    p.add_argument("--memory-limit", type=int, default=None, metavar="MIB",
                   help="for a picture that does not fit in memory: run in tiles within this many MiB (256 is plenty), "
                        "from a .tif/.npy file into a .tif/.npy file; same bits as without it, or a refusal")


def _run_tiled(a, stages):
    """``--memory-limit``: a file in, a file out, never the whole picture in memory."""
    import api as _api
    import fullseye_time_cli
    if a.output_depth is not None:
        raise SystemExit("--memory-limit chooses its own output depth")
    if not a.out:
        a.usage_error("--memory-limit needs an output file (.tif or .npy)")
    if a.show is not None:
        raise SystemExit("--memory-limit does not go with --show: the picture is never in memory as a whole")
    if fullseye_time_cli.asked(a):
        raise SystemExit("--memory-limit does not go with --time and its limits: times are measured with the picture in memory")
    try:
        _api.run_tiled(a.inp, stages, out=a.out, channel_mode=a.channel_mode, memory_limit=a.memory_limit * 2 ** 20)
    except (ValueError, TypeError, OSError) as exc:
        raise SystemExit(str(exc)) from None
    print("tiled %s%s" % (" -> ".join(s[0] for s in stages), _where(a)))
    return 0


def _add_operator_params(parser, *, pipeline=False):
    """CLI から渡す公開の選択。 / Named operator choices on the CLI."""
    parser.add_argument("--params", type=json.loads, default={},
                        help=("JSON object keyed by operator name" if pipeline else "JSON object of operator options"))
    if not pipeline:
        parser.add_argument("--method", help="RGB to grey formula: bt601, bt709, mean or custom")
        parser.add_argument("--weights", type=float, nargs=3, metavar=("R", "G", "B"))
        parser.add_argument("--border", help="smoothing border: constant, nearest, reflect, mirror or wrap")
        parser.add_argument("--full-scale", type=float, help="grey sensor white level in stored sample units")
        parser.add_argument("--connectivity", type=int, choices=(4, 8), help="the neighborhood used by blob_label")
        parser.add_argument("--check-connectivity", action="store_true", default=None,
                            help="report the two counts when corner contacts change them")


def _measurement_input(path, sort, sample_info):
    """表とラベルの入力単位を保つ。 / Retain sample units for tables and labels."""
    if str(path).lower().endswith(".npy"):
        return np.load(path, allow_pickle=False)
    if sort == "labels2d":
        raise ValueError("Pass a .npy file containing integer labels for object_table")
    if sort == "region":
        return _imread(path, sort)
    import imgio

    return imgio.load(path, color=sort == "color", _sample_info=sample_info)


def _print_typed_result(out, sort, path):
    if sort == "table":
        rendered = json.dumps(out, ensure_ascii=False, default=lambda value: value.tolist())
        if path:
            from pathlib import Path

            Path(path).write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
    elif path:
        if not path.lower().endswith(".npy"):
            raise ValueError("Save labels to a .npy file to retain their integer IDs")
        np.save(path, out, allow_pickle=False)
    else:
        print(json.dumps(out.tolist()))
    return 0


def cmd_apply(a):
    import fullseye_time_cli
    from fullseye._name_upgrades import has_upgrade

    if fullseye_time_cli.asked(a) and (a.op == "show_image" or a.input2):
        raise SystemExit("times are measured for operators with one input, not for %s" % a.op)
    if a.op == "show_image":                       # shows its picture; with a file name it also hands it on unchanged
        return _apply_show(a)
    ops = _load_registry()
    import api as _api

    op = _find_op(ops, a.op)
    typed = a.op in _api._op_options.LEDGER
    if typed:
        op = _api.find_op(a.op)
    options = _in_one_line(a.op, _api._merge_operator_options, a.op, a.params, method=a.method,
                           weights=a.weights, border=a.border, full_scale=a.full_scale,
                           check_connectivity=a.check_connectivity, connectivity=a.connectivity)
    if op is None:
        nop = _api._nary_by_name().get(a.op)
        if nop is not None:
            if a.channel_mode is not None:
                raise SystemExit("--channel-mode split is for operators with one input; %r takes %d" % (nop.name, nop.arity))
            return _apply_nary(a, nop)
        raise SystemExit("unknown op %r (try: %s has %s)" % (a.op, _prog(), a.op))
    if a.input2 and a.op != "object_table":
        raise SystemExit("%r takes one input; --input2 is for the n-ary ops (see: %s ops --search nary)"
                         % (op.name, _prog()))
    if typed:
        if a.channel_mode is not None or a.memory_limit is not None or fullseye_time_cli.asked(a):
            raise SystemExit("Use the ordinary apply command for typed measurement operators.")
        samples = {}
        v = _in_one_line(a.op, _measurement_input, a.inp, op.in_kind, samples)
        if a.input2:
            if "image" in options:
                raise SystemExit("Pass the object_table image once, using --input2 or --params.")
            options["image"] = _in_one_line(a.op, _measurement_input, a.input2, "image", samples)
        with _api._op_options.sample_units(samples):
            out = _in_one_line(a.op, _api.apply, v, op.name, a.a, a.b, on_error="raise", params=options)
        return _in_one_line(a.op, _print_typed_result, out, op.out_kind, a.out)
    name = a.op if has_upgrade(a.op) else op.name
    from fullseye._name_upgrades import source_name
    shown = a.op if source_name(a.op) != a.op else op.halcon or op.name     # 新しい名前は打った綴りで言う
    if a.memory_limit is not None:
        if options:
            raise SystemExit("Use the ordinary apply command for named operator options.")
        return _run_tiled(a, [(name, a.a, a.b)])
    course = _course(a)
    if course is None and not a.out and op.out_kind != "feature":
        a.usage_error("the following arguments are required: out (a file to write; or --show)")
    clock = _clock(a)
    with clock.step("read", "read"):
        v = _imread(a.inp, _input_sort(a, op.in_kind),
                    scale_op=op.name if op.in_kind in ("image", "color") else None, exact_float=_exact_output(a))
    # ★2026-11-05(敵対的検証 C1 の兄弟): 以前は生の ops.RT を呼び、apply の入口の契約(ノブの有限性・
    #   0..1 の範囲、空・次元、extra_checks、fallback の guard と台帳)を飛ばしていた —— `--a 5` / `--a nan`
    #   が黙って通った。n 項の枝(_apply_nary)と同じく api.apply を on_error="raise" で通す(CLI は fail-closed)。
    import api as _api
    _refuse_other_op(a.op, op)
    if clock:
        import fullseye_time_cli
        out = fullseye_time_cli.run(a, clock, v, [(name, a.a, a.b)], course=course, compute=lambda: _in_one_line(
            a.op, _api.apply, v, name, a.a, a.b, on_error="raise", channel_mode=a.channel_mode, params=options))
    else:
        out = _in_one_line(a.op, _api.apply, v, name, a.a, a.b, on_error="raise", show=course, channel_mode=a.channel_mode, params=options)
    if a.channel_mode is not None and isinstance(out, list):
        print("%s %s = %s" % (op.out_kind, shown, _channel_values(out)))
        a.out = None                               # one value per channel is not written to an image file
        _tell(course, a)
        return 0
    if op.out_kind == "feature":
        print("feature %s = %s" % (shown, float(np.asarray(out).reshape(-1)[0])))
        a.out = None                               # a number is not written to a file
        _tell(course, a)
        return 0
    if op.out_kind == "contour":
        H, W = out["shape"]
        mask = np.zeros((H, W), np.float64)
        for c in out["cs"]:
            idx = np.clip(np.round(c).astype(int), [0, 0], [H - 1, W - 1])
            mask[idx[:, 0], idx[:, 1]] = 1.0
        if a.out:
            with clock.step("write", "write"):
                _imwrite(a.out, mask, a.output_depth)
        print("contour %s: %d contours%s (rasterised)" % (shown, len(out["cs"]), _where(a)))
        _tell(course, a)
        return 0
    if a.out:
        with clock.step("write", "write"):
            _imwrite(a.out, out, a.output_depth)
    print("applied %s (%s->%s)%s" % (shown, op.in_kind, op.out_kind, _where(a)))
    _tell(course, a)
    return 0


def cmd_pipeline(a):
    from fullseye._name_upgrades import has_upgrade

    ops = _load_registry()
    names = [s.strip() for s in a.ops.split(",") if s.strip()]
    if not names:
        raise SystemExit("--ops must name at least one op (comma-separated), got %r" % a.ops)   # GenSpark N146: 生の IndexError だった
    resolved = []
    import api as _api
    for nm in names:
        op = _api._SHOW_OP if nm == _api._SHOW else (_find_op(ops, nm) or _api.find_op(nm))      # show_image shows the picture at its place in the chain
        if op is None:
            raise SystemExit("unknown op in pipeline: %r" % nm)
        if op is not _api._SHOW_OP:
            _refuse_other_op(nm, op)
        resolved.append(op)
    if not isinstance(a.params, dict) or a.params.keys() - set(names):
        raise SystemExit("--params must be a JSON object keyed by operators in --ops")
    stages = [(nm if has_upgrade(nm) else op.name, a.a, a.b)
              for nm, op in zip(names, resolved)]
    if a.memory_limit is not None:
        if a.params:
            raise SystemExit("Use the ordinary pipeline command for named operator options.")
        return _run_tiled(a, stages)
    computing = [op for op in resolved if op is not _api._SHOW_OP]
    course = _course(a)
    if course is None and not a.out and len(computing) == len(resolved) and computing[-1].out_kind not in ("feature", "table", "labels2d"):
        a.usage_error("the following arguments are required: out (a file to write; or --show)")
    clock = _clock(a)
    if clock and len(computing) < len(resolved):
        raise SystemExit("times are measured without show_image in the chain: use --show steps")
    from engine import _file_input_kind
    samples = {}
    with clock.step("read", "read"):
        kind = _file_input_kind(computing) if computing else "color"
        if computing and computing[0].name in _api._op_options.LEDGER:
            v = _in_one_line("input", _measurement_input, a.inp, _input_sort(a, kind), samples)
        else:
            scale_op = next((op.name for op in computing if op.in_kind == kind), None)
            v = _imread(a.inp, _input_sort(a, kind), scale_op=scale_op if kind in ("image", "color") else None,
                        exact_float=_exact_output(a))
    # ★2026-11-05(敵対的検証 C1 の兄弟): 段ごとに生の ops.RT を呼んでいたので、型連鎖
    #   (gaussian,vol_gaussian)もノブも検査されなかった。run_pipeline(何も走らせる前に型連鎖とノブを
    #   検査する)を on_error="raise" で通す。
    stages = [{"op": stage[0], "a": a.a, "b": a.b, "params": a.params.get(nm)} if nm in a.params else stage
              for nm, stage in zip(names, stages)]
    if clock and a.params:
        raise SystemExit("Run the pipeline with named operator options without timing flags.")
    if clock:
        import fullseye_time_cli
        picture = v
        v = fullseye_time_cli.run(a, clock, picture, stages, course=course, single=a.channel_mode is not None, compute=lambda: _in_one_line(
            "this pipeline", _api.run_pipeline, picture, stages, on_error="raise", channel_mode=a.channel_mode))
    else:
        with _api._op_options.sample_units(samples):
            v = _in_one_line("this pipeline", _api.run_pipeline, v, stages, on_error="raise", show=course, channel_mode=a.channel_mode)
    if computing and computing[-1].out_kind in ("table", "labels2d"):
        return _in_one_line(computing[-1].name, _print_typed_result, v, computing[-1].out_kind, a.out)
    if isinstance(v, (int, float, np.number)):
        print("pipeline %s = %s" % (" -> ".join(names), v))
        a.out = None
    elif isinstance(v, np.ndarray):
        if a.out:
            with clock.step("write", "write"):
                _imwrite(a.out, v, a.output_depth)
        print("pipeline %s%s %s" % (" -> ".join(names), _where(a), getattr(v, "shape", "")))
    else:
        print("pipeline %s -> %s" % (" -> ".join(names), _channel_values(v) if a.channel_mode and isinstance(v, list)
                                     else type(v).__name__))
        a.out = None
    _tell(course, a)
    return 0


def _save_run_image(path, value, depth, *, report):
    """Keep the saved-run image style unless a depth is requested / 指定がなければ従来の保存方式。"""
    if depth is not None or str(path).lower().endswith(".npy"):
        _imwrite(path, value, depth, report=report)
        return
    import imgio
    try:
        imgio.save(path, value, _report=lambda note: report(path, note))
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit("cannot write %s (%s)" % (path, exc)) from None


def cmd_run(a):
    """Run a saved pipeline (Studio JSON or an ops string) via FullseyeEngine."""
    import engine
    if str(a.pipeline).lower().endswith(".json"):
        eng = engine.load_pipeline(a.pipeline)
    else:
        eng = engine.FullseyeEngine.from_ops(a.pipeline, a=a.a, b=a.b)

    if a.channel_mode is not None and (a.stepwise or a.to_python):
        raise SystemExit("--channel-mode split goes with a plain run, not with --stepwise or --to-python")
    described_problems = None
    if a.describe or a.to_python:
        if a.to_python:
            print(eng.to_python())
        else:
            print("pipeline %r: %s -> %s" % (eng.name, eng.input_kind(), eng.output_kind()))
            for d in eng.describe():
                mark = "" if d["known"] else "   [UNKNOWN OP]"
                print("  %2d. %-24s a=%.2f b=%.2f   [%s -> %s]%s"
                      % (d["index"], d["op"], d["a"], d["b"], d["in_kind"], d["out_kind"], mark))
            described_problems = eng.validate()
            for p in described_problems:
                print("  ! %-7s stage %d: %s" % (p["severity"], p["index"], p["message"]))
        if a.inp is None:
            if described_problems is not None:
                errors = [p for p in described_problems if p["severity"] == "error"]
                if errors:
                    raise SystemExit("pipeline has errors: " + "; ".join(p["message"] for p in errors))
            return 0

    stages = _in_one_line("this pipeline", eng._stage_tuples, a.upto)
    errors = [p for p in engine.diagnose_stages(stages) if p["severity"] == "error"]
    if errors:
        raise SystemExit("pipeline has errors: " + "; ".join(p["message"] for p in errors))
    if a.inp is None:
        raise SystemExit("need an input image (or use --describe / --to-python)")

    operators = [engine.api.find_op(stage[0]) for stage in stages]
    kind = engine._file_input_kind(operators)
    scale_op = next((op.name for op in operators if op is not None and op.in_kind == kind), None)
    import api as _api

    samples = {}
    if stages and stages[0][0] in _api._op_options.LEDGER:
        img = _in_one_line("input", _measurement_input, a.inp, _input_sort(a, eng.input_kind()), samples)
    else:
        img = _imread(a.inp, _input_sort(a, "color" if kind == "color" else "image"), legacy_float=False,
                      scale_op=scale_op if kind in ("image", "color") else None, exact_float=_exact_output(a))
    from imgio import _warn_image_save

    reported = set()

    def report(path, note):
        if note not in reported:
            reported.add(note)
            _warn_image_save(path, note)

    if a.stepwise:
        with _api._op_options.sample_units(samples):
            values = eng.run_stepwise(img, upto=a.upto)
        for i, s in enumerate(values):
            shp = getattr(s, "shape", type(s).__name__)
            if a.out and isinstance(s, np.ndarray) and s.ndim in (2, 3):
                base, ext = os.path.splitext(a.out)
                _save_run_image("%s_%02d%s" % (base, i, ext or ".png"), s, a.output_depth, report=report)
            print("  step %2d  %-24s -> %s" % (i, eng.stages[i][0], shp))
        return 0

    with _api._op_options.sample_units(samples):
        result = _in_one_line("this pipeline", eng.run, img, upto=a.upto, channel_mode=a.channel_mode)
    if eng.stages:
        last = eng.stages[a.upto if a.upto is not None else -1][0]
        sort = _api.find_op(last).out_kind
        if sort in ("table", "labels2d"):
            return _in_one_line(last, _print_typed_result, result, sort, a.out)
    if isinstance(result, np.ndarray) and result.ndim in (2, 3):
        if a.out:
            _save_run_image(a.out, result, a.output_depth, report=report)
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


def _build_op_index(*, data_kind_keys=False):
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
    index = {
        "n_ops": len(rows),
        "tiers": {t: sum(1 for r in rows if r["tier"] == t) for t in
                  sorted({r["tier"] for r in rows})},
        # 台帳 op には入力ゼロ(カタログを返すだけ)のものがあり in_sort が None。
        # None を sort の語彙に混ぜない(MCP が in_sort の enum に使う)。
        "sorts": sorted({r["in_sort"] for r in rows if r["in_sort"]}
                        | {r["out_sort"] for r in rows if r["out_sort"]}),
        "ops": sorted(rows, key=lambda r: (r["tier"], r["name"])),
    }
    if data_kind_keys:
        from _data_kind import _with_kind_keys
        index["data_kinds"] = index["sorts"]
        index["ops"] = [_with_kind_keys(row) for row in index["ops"]]
    return index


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
    return [r for r in _api.ledger_rows(data_kind_keys=False) if r["name"] not in taken]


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
    out = _build_op_index(data_kind_keys=a.data_kind_keys)
    if a.data_kind_keys and not a.out:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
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
                  % (op.name, op.in_kind, op.out_kind, op.category, op.provenance))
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


def _data_kind_filter(field):
    """Validate without changing the declared index spelling / 検査後も台帳の綴りで照合する。"""
    def check(value):
        _vocab_type(field)(value)
        return value
    return check


class _CliArgumentParser(argparse.ArgumentParser):
    """Keep invalid vocabulary diagnostics to one stderr line / CLIエラーを一行にする。"""

    def error(self, message):
        if any(label in message for label in ("unknown sort", "unknown data kind", "unknown dim", "unknown category")):
            self.exit(2, "%s: error: %s\n" % (self.prog, message))
        super().error(message)


def _argument_parser(command="") -> argparse.ArgumentParser:
    """通常の CLI 引数を定義する / Define the main CLI arguments."""
    from fullseye import first_run
    from _data_kind import _add_kind_flag

    # ★help の実行例(2026-09-19、GenSpark 第 6 報 N9 / K2): 配布物では console_script `fullseye` が入口で、
    # `py -3.11 imgevolve.py` は checkout 専用の綴り。呼ばれ方に合わせて例文を書き換える。
    # ★利用者向けの名乗りは fullseye(imgevolve は旧作業名)。checkout 開発者向けの綴りは epilog にだけ残す。
    ap = _CliArgumentParser(prog=_prog() if _prog().startswith("python -m") else None,
                                 description=__doc__.replace("py -3.11 imgevolve.py", _prog())
                                 .replace("imgevolve — single CLI", "fullseye — single CLI", 1),
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="(installed: `fullseye <cmd>` or `python -m fullseye <cmd>`; "
                                        "for developers, in a checkout: `py -3.11 imgevolve.py <cmd>`)")
    import api as _api
    # The index generator runs before OP_GRAPH is generated; avoid making that
    # maintenance entry point depend on a later generated file.
    if command == "index":
        sort_choices = "generated operator vocabulary"
        category_choices = "mesh, volume, reference, image"
    else:
        from fullseye.opsearch import known_categories, known_data_kinds
        sort_choices = ", ".join(sorted(known_data_kinds() | {"any"}))
        category_choices = ", ".join(sorted(known_categories()))
    ap.add_argument("--version", action="version", version="fullseye %s" % _api.__version__)   # N19: 無かった
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ops", help="list/search implemented operators",
                       description=first_run.DATA_KIND_HELP.en)
    # ★2026-10-18(外部レビュー 0.6.0 N217): `fullseye algo list` に倣って `fullseye ops list` と打つと
    #   rc=2(unrecognized arguments)だった。`list` は既定の動作と同じなので、語として受けて同じものを出す。
    p.add_argument("action", nargs="?", choices=["list"], default="list",
                   help="`list` (the default; accepted for symmetry with `fullseye algo list`)")
    p.add_argument("--search", default="",
                   help="part of an op name, HALCON name or category (case and accents ignored); looks in every tier"
                        " / 名前・HALCON 名・分類の部分一致(全層を探す)")
    _add_kind_flag(p, "--sort", "--data-kind", value_type=_data_kind_filter("data_kind"),
                  legacy_type=_data_kind_filter("sort"), help_text="input data kind (choices: %s)" % sort_choices)
    p.add_argument("--include-ledger", action="store_true",
                   help="list the typed-ledger ops too (--search and --data-kind already look in every tier)"
                        " / 型付き台帳の op も並べる(--search / --data-kind を付けた時は既定で全層を探す)")
    # `--i` was an unambiguous argparse prefix of --include-ledger until --image-only arrived (1.3.1). Kept working,
    # not advertised. / 1.3.0 で通った省略形 --i を通す(--image-only が増えて曖昧になった)。
    p.add_argument("--i", dest="include_ledger", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--image-only", action="store_true",
                   help="keep to the image vocabulary (registry and n-ary), also with --search / --data-kind;"
                        " not with --include-ledger / 画像の語彙(レジストリと n-ary)だけを探す・並べる")
    p.set_defaults(fn=cmd_ops)

    p = sub.add_parser("search", help="find functions by what they do, in your own words (ja/en/zh/tw/ko/de/hi)")
    p.add_argument("query", nargs="+", help="what you want to do, for example: remove noise")
    p.set_defaults(fn=cmd_search, usage_error=p.error)

    p = sub.add_parser("has", help="is a HALCON op implemented + how to call it")
    p.add_argument("op")
    p.add_argument("--history", action="store_true", help="show the operator's name history")
    p.set_defaults(fn=cmd_has)

    p = sub.add_parser("guide", help="first-run guide, agent instructions and MCP configuration")
    first_run.add_arguments(p)
    p.set_defaults(fn=first_run.show)

    import fullseye_time_cli
    p = sub.add_parser("apply", help="apply one operator to an image (n-ary ops such as add_image: add --input2)")
    p.add_argument("op"); p.add_argument("inp", help="image file, or window:NAME for the picture that a window shows")
    p.add_argument("out", nargs="?", default=None, help="image file to write (may be left out with --show), or window:NAME")
    p.add_argument("--a", type=float, default=0.5); p.add_argument("--b", type=float, default=0.5)
    p.add_argument("--input2", default="", metavar="PATH",
                   help="second input for an n-ary op: apply add_image a.png out.png --input2 b.png")
    _add_show(p)
    _add_channel_mode(p)
    _add_memory_limit(p)
    _add_output_depth(p)
    fullseye_time_cli.add_time_options(p)
    _add_operator_params(p)
    p.set_defaults(fn=cmd_apply)

    p = sub.add_parser("pipeline", help="apply a comma-separated op sequence")
    p.add_argument("inp", help="image file, or window:NAME for the picture that a window shows")
    p.add_argument("out", nargs="?", default=None, help="image file to write (may be left out with --show), or window:NAME")
    p.add_argument("--ops", required=True)
    p.add_argument("--a", type=float, default=0.5); p.add_argument("--b", type=float, default=0.5)
    _add_show(p)
    _add_channel_mode(p)
    _add_memory_limit(p)
    _add_output_depth(p)
    fullseye_time_cli.add_time_options(p)
    _add_operator_params(p, pipeline=True)
    p.set_defaults(fn=cmd_pipeline)

    # `show`, `view` and `windows` are answered in main() before the operators are loaded; here they are listed for --help.
    from fullseye_view import show_parser, windows_parser        # main() has answered these two before it comes here
    sub.add_parser("show", aliases=["view"], add_help=False, parents=[show_parser()],
                   help="show a picture file in a window (returns at once, the window stays)")
    sub.add_parser("windows", add_help=False, parents=[windows_parser()],
                   help="the windows of this conversation: list, place, front, tile, zoom, copy, save, rename, close, do")
    sub.add_parser("chart", add_help=False, help="histogram, hue, profile or scatter of a picture, linked with its window (fullseye chart --help)")

    from fullseye.objectcmd import add_parser as add_objects
    add_objects(sub)
    from fullseye.practical import JOBS
    for word, line in JOBS.items():                                 # one job each, from the photo to the report; _main hands over
        sub.add_parser(word, add_help=False, help="%s (fullseye %s --help)" % (line, word))

    p = sub.add_parser("run", help="run a saved pipeline (JSON or ops string) via FullseyeEngine")
    p.add_argument("pipeline", help="a pipeline .json (Studio 'Save pipeline') or a comma-separated ops string")
    p.add_argument("inp", nargs="?", default=None, help="input image (omit with --describe / --to-python)")
    p.add_argument("--out", default="", help="save the result here")
    p.add_argument("--upto", type=int, default=None, help="run only stages 0..N")
    p.add_argument("--stepwise", action="store_true", help="report/save each stage's result")
    p.add_argument("--describe", action="store_true", help="print pipeline I/O + validation, then exit if no input")
    p.add_argument("--to-python", action="store_true", dest="to_python", help="print the pipeline as a Python function")
    p.add_argument("--a", type=float, default=0.5); p.add_argument("--b", type=float, default=0.5)
    _add_channel_mode(p)
    _add_output_depth(p, false_colour_default=True)
    p.set_defaults(fn=cmd_run)

    sub.add_parser("upgrade", add_help=False, help="list operator-name migration candidates")
    sub.add_parser("upgrade-check", add_help=False, help="inspect Python and saved programs for 2.0.0 changes")

    p = sub.add_parser("coverage", help="print honest coverage numbers")
    p.set_defaults(fn=cmd_coverage)

    p = sub.add_parser("index", help="(re)write machine-readable docs/OP_INDEX.json")
    p.add_argument("--out", default="")
    p.add_argument("--data-kind-keys", action="store_true",
                   help="include data-kind keys alongside legacy keys and print JSON when --out is omitted")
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

    sub.add_parser("suggest", add_help=False, help="the suggestion box: a draft of what is troublesome, wished for or liked; nothing is sent (fullseye suggest --help)")

    p = sub.add_parser("doctor", help="diagnose Windows/Python startup problems; --json for automation, --fix asks first")
    p.add_argument("rest", nargs="*", help=argparse.SUPPRESS)
    p.set_defaults(fn=lambda a: __import__("fullseye.doctor", fromlist=["main"]).main(a.rest))

    return ap


def _main() -> int:
    _tolerate_unencodable_output()
    argv = sys.argv[1:]
    if argv[:1] == ["upgrade"]:
        from fullseye._upgrade import main

        return main(argv[1:])
    if argv[:1] == ["upgrade-check"]:
        # 読み取り専用の検査ではショートカットを登録しない。 / Skip shortcut registration for the read-only checker.
        from fullseye.upgrade_check import _cli

        return _cli(argv[1:])
    if argv[:1] == ["guide"]:
        from fullseye import first_run

        # 表示専用の入口では登録を起動しない / Keep the guide a read-only entry point.
        parser = _CliArgumentParser(prog="fullseye guide")
        first_run.add_arguments(parser)
        return first_run.show(parser.parse_args(argv[1:]))
    _auto_register_studio_shortcut(argv)
    # ★2026-11-12: 引数なしは「必須引数が無い」エラー(rc=2)でなく、次に何をするかの案内を出す(rc=0)。
    # `fullseye setup` は対話的な初期設定(fullseye/setup_cmd.py)。自前の argparse に丸ごと渡す。
    if not argv:
        from fullseye import first_run, setup_cmd

        first_run.emit(first_run.welcome(setup_cmd.detect_lang()) + "\n")
        return 0
    if argv[0] == "setup":
        from fullseye import setup_cmd

        return setup_cmd.main(argv[1:])
    if argv[0] == "suggest":
        import fullseye_suggest

        return fullseye_suggest._main(argv[1:])
    if argv[0] == "doctor":
        from fullseye import doctor

        return doctor.main(argv[1:])
    from fullseye import practical
    if argv[0] in practical.JOBS:
        return practical.run(argv[0], argv[1:])
    # `--show` alone means the result, so a file name after it stays a file name (argparse would take it as the value).
    argv = ["--show=result" if w == "--show" and argv[i + 1:i + 2] not in (["steps"], ["result"]) else w for i, w in enumerate(argv)]
    parser = _argument_parser(argv[0])
    a = parser.parse_args(argv)
    if a.cmd == "ops":
        from _data_kind import _resolve_kind_flag
        _resolve_kind_flag(parser, a, "--sort", "--data-kind", default="")
    if getattr(a, "channel_mode", None) is None:
        return _with_times(a)
    from api import ChannelModeError
    try:
        return _with_times(a)
    except ChannelModeError as e:                    # a request without an answer, not a crash: one line, rc 1
        raise SystemExit(str(e)) from None


def main() -> int:
    """CLI の入口で起動例外を案内へ変え、元の traceback も残す。 / Explain startup failures without hiding tracebacks."""
    try:
        if sys.argv[1:2] in (["show"], ["view"], ["windows"], ["chart"]):       # answers at once: no operator is needed
            from fullseye_view import cli
            return cli(sys.argv[1:])
        return _main()
    except (ImportError, OSError, UnicodeError) as exc:
        from fullseye import startup_errors
        startup_errors.report(exc, "CLI")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
