# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The kinds of content that a window can show. **This table is the one place where a kind is added** (docs/WINDOW_KINDS.md has an example).

``fullseye.show(value)``, ``fullseye show FILE`` and the MCP tool ``fullseye_show`` all come here with the value, perhaps the name of a
kind, and the options that were given. The window itself (place, pin, always in front, list, title, save, close) is the same for every
kind and lives in ``fullseye_view_service``.
"""
import contextlib
import contextvars
import difflib
import threading
from typing import NamedTuple


# -- files that a value names --------------------------------------------------------- #
#: ``f(name, endings) -> path`` that says whether a file may be read, or ``None`` when there is nobody to ask (:func:`_checked_files`).
_CHECK = contextvars.ContextVar("fullseye_view_check", default=None)
#: How many MCP servers run in this process: above 0 no file is read by its name without a check / 動いているサーバーの数。検査が無ければ名前では読まない。
_SERVING = 0
_COUNTING = threading.Lock()


@contextlib.contextmanager
def _checked_files(check):
    """Inside of the block the readers of the windows read a file only through *check*, wherever its name stands in a value.

    ``check(name, endings)`` gives the path to read or raises a ``ValueError``.
    ブロックの中では、値やファイルの中のどこに書いた名前でも *check* を通ったファイルだけを読む。"""
    token = _CHECK.set(check)
    try:
        yield
    finally:
        _CHECK.reset(token)


@contextlib.contextmanager
def _serving():
    """The block is the MCP server: a reader that runs without a check, in another thread too, refuses / 検査なしで動いた読み手は断る。

    Counted, so that blocks may overlap and end in any order / 数えるので、重なって始まり、どの順で終わってもよい。"""
    global _SERVING
    with _COUNTING:
        _SERVING += 1
    try:
        yield
    finally:
        with _COUNTING:
            _SERVING -= 1


def _guarded():
    return _SERVING > 0 or _CHECK.get() is not None


def _name_to_read(name, endings=("",)):
    """The path that a reader may open for *name*: as it is for a person, through the check inside of the server / 読み手が開いてよいパス。"""
    check = _CHECK.get()
    if check is not None:
        return check(str(name), endings)
    if _SERVING:
        raise ValueError("no file is read by its name here")
    return name


def _strings(value):
    if isinstance(value, dict):
        value = [*value, *value.values()]
    for part in value if isinstance(value, (list, tuple)) else ():
        yield from _strings(part)
    if isinstance(value, str):
        yield value


def _without_words(value):
    """The words of insets without what is only text for the reader: the title, the texts, the tables and the names of zooms."""
    if not isinstance(value, dict):
        return value
    blocks = value.get("blocks")
    done = []
    for block in [blocks] if isinstance(blocks, dict) else blocks if isinstance(blocks, list) else ():
        if isinstance(block, dict):
            block = {k: {a: b for a, b in v.items() if a != "name"} if k == "zoom" and isinstance(v, dict) else v for k, v in block.items() if k not in ("text", "table")}
        done.append(block)
    return dict({k: v for k, v in value.items() if k != "title"}, blocks=done)


def _file_table(what):
    """``{name: path}`` of the files that the command *what* (action "do") may open, each through the check of the server / do の文が開いてよいファイルの表。

    A command with JSON that cannot be read is refused, and so is one that names a file which the check refuses. The process with the windows
    opens only what stands in this table (:func:`_only_from`), so that a name that is overlooked here is refused there."""
    import json
    text = what if isinstance(what, str) else " ".join(map(str, what or ()))
    table, at, plain = {}, 0, []
    known = {e for kind in KINDS for e in files_of(kind)} | {".npy", ".npz", ".json", ".csv", ".tsv", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
    while True:
        begin = text.find("{", at)
        plain += text[at:begin if begin >= 0 else None].split()
        if begin < 0:
            break
        try:
            value, at = json.JSONDecoder().raw_decode(text, begin)
        except (ValueError, RecursionError) as exc:
            raise ValueError("this command has JSON that cannot be read (%s)" % (exc if isinstance(exc, ValueError) else "too deep")) from None
        needed = set(_strings(_without_words(value)))
        for name in needed | set(_strings(value)):
            bare = name.strip().strip("\"'").strip()
            try:
                table[name] = str(_name_to_read(bare)) if bare and len(bare) <= 1000 else ""
            except (ValueError, OSError):
                table[name] = ""
            if not table[name] and name in needed and (bare.rstrip(". ").lower().endswith(tuple(known)) or bare[:1] in ("/", "\\", "~") or bare[1:2] == ":"
                                                       or bare.lower().startswith("file:")):
                raise ValueError(NOT_OPEN)
    for name in plain:
        try:
            table[name] = str(_name_to_read(name)) if name.lower().endswith(tuple(known)) else ""
        except (ValueError, OSError):
            pass
    return {name: path for name, path in table.items() if path}


NOT_OPEN = "a name in this command is no file that can be read in the open folders"


def _only_from(table):
    """The check of the process with the windows for a command of the MCP server: only the files of *table* / 窓の側の検査。表に無い名前は開かない。"""
    import os
    paths = {}
    for name, path in (table or {}).items():
        bare = name.strip().strip("\"'").strip()
        for form in (name, bare, path):
            paths[form] = paths[os.path.normcase(os.path.abspath(os.path.expanduser(form)))] = path

    def check(name, _endings):
        found = paths.get(name) or paths.get(os.path.normcase(os.path.abspath(name)))
        if found is None:
            raise ValueError(NOT_OPEN)
        return found
    return _checked_files(check)


class Kind(NamedTuple):
    """One kind of content.

    data: module without Qt. ``pack(value, *, kind, sort, labels, append, title, **options)`` gives the item for the window
        ``{"kind", "label", "meta", "arrays"}``, or ``None`` when *value* is something else; ``OPTIONS`` are the names of the options.
    pane: module with ``pane_class(QtWidgets, QtGui, QtCore)``, loaded by the program that holds the windows (see ``PANE`` there).
    asked: is this kind asked when only a value is given? If not, it must be named, or an option must be given that only it knows.
    """
    data: str
    pane: str
    asked: bool = True


#: Asked in this order; "picture" is the last because it refuses with a sentence what it cannot read.
KINDS = {
    "timing": Kind("fullseye_time", "fullseye_time_pane"),
    "diagram": Kind("fullseye_diagram_model", "fullseye_diagram_pane"),
    "video": Kind("fullseye_view_video_model", "fullseye_view_video_pane"),
    "lens": Kind("fullseye_view_lens_model", "fullseye_view_lens_pane"),
    "3d": Kind("fullseye_view3d", "fullseye_view3d"),
    **{kind: Kind("fullseye_view_text", "fullseye_view_text") for kind in ("text", "table", "number", "graph")},
    "chart": Kind("fullseye_view_chart_model", "fullseye_view_chart_pane", asked=False),
    "features": Kind("fullseye_view_features_model", "fullseye_view_features_pane", asked=False),
    "formula": Kind("fullseye_view_formula_model", "fullseye_view_formula_pane", asked=False),
    "plot": Kind("fullseye_plot", "fullseye_plot_pane"),
    "picture": Kind("fullseye_view_source", "fullseye_view_widget"),
}
#: Other words for a kind. The word itself is handed to ``pack``, so that "mesh" and "height" can mean different things in one kind.
ALIASES = {"image": "picture", "feature": "features", "regions": "features", "film": "video", "times": "timing", "movie": "video", "formulas": "formula", "latex": "formula",
           **dict.fromkeys(("histogram", "profile", "joint", "scatter"), "chart"), "3-d": "3d", **dict.fromkeys(("points", "mesh", "height", "depth", "volume"), "3d"),
           **dict.fromkeys(("individuals", "xbar_r", "ewma", "cusum", "capability", "box", "errorbar", "pareto", "bar", "area", "radar", "pie", "treemap", "waterfall", "combo", "bubble", "heatmap", "contour"), "plot")}


_MISSING = object()


def options_of(name):
    """The names of the options that the kind *name* takes."""
    known = getattr(__import__(KINDS[name].data), "OPTIONS", ())
    return tuple(known[name] if isinstance(known, dict) and name in known else known)


def _wrong(name, option):
    known = options_of(name)
    near = difflib.get_close_matches(option, known, 1)
    owners = [k for k in KINDS if option in options_of(k)]
    return "%s takes no option %r%s%s" % (
        name, option, ", did you mean %r?" % near[0] if near else "; it takes " + ", ".join(known) if known else "",
        " (%s belongs to %s: say it with kind=)" % (option, ", ".join(owners)) if owners else "")


def _own(name, options):
    """Is one of the *options* known to the kind *name* alone?"""
    # "plot" is shown only when it is asked for (or for a finished Plot): its many words take nothing away from the others
    others = {o for other in KINDS if other not in (name, "plot") for o in options_of(other)}
    return any(o in options_of(name) and o not in others for o in options)


def pack(value=_MISSING, /, kind=None, *, sort=None, labels=False, append=False, title="", **options):
    """The item for *value*, or ``None`` when no kind can show it. ``ValueError`` names an unknown kind or option.

    Without *kind* the kinds are asked in turn. A kind that does not know one of the *options* is left out: ``where="area > 200"``
    alone already says that a table of features is meant."""
    if value is _MISSING:                                        # pack(value=picture); beside a value it is an option of a chart
        if "value" not in options:
            raise TypeError("pack() needs a value")
        value = options.pop("value")
    options = {key: v for key, v in options.items() if v is not None}
    if kind is None and not isinstance(labels, (bool, int)) and labels is not None:      # labels="3,7": these regions of the table of features
        kind = "features"
    word = str(kind).strip().casefold() if kind is not None else None
    name = ALIASES.get(word, word)
    if word is not None and name not in KINDS:
        raise ValueError("unknown kind %r: use %s" % (kind, ", ".join([*KINDS, *(a for a, k in ALIASES.items() if k in ("3d", "chart", "plot") and a != "3-d")])))
    names, unfit = [name] if name else list(KINDS), None
    guessed = {}
    for name in names:
        module = __import__(KINDS[name].data)
        if word is None and hasattr(module, "guess"):            # one module, several kinds: it says by itself which one it is
            if module.__name__ not in guessed:
                guessed[module.__name__] = module.guess(value)
            if guessed[module.__name__] != name:
                continue
        strange = [o for o in options if o not in options_of(name)]
        if strange:
            if word is not None:
                raise ValueError(_wrong(name, strange[0]))
            unfit = unfit or strange[0]
            continue
        if word is None and not KINDS[name].asked and not _own(name, options):
            continue
        if append and name not in ("text", "table", "number", "graph"):
            raise ValueError("append adds to a text, a table or a graph, not to a %s" % name)
        said = word if word in ALIASES or word is None else name  # "mesh" as it was said, else the kind
        if word is None and hasattr(module, "guess"):
            said = name
        item = module.pack(value, kind=said, sort=sort, labels=labels, append=append, title=title, **options)
        if item is not None:
            return item
    if unfit:
        owners = [k for k in KINDS if unfit in options_of(k)]
        raise ValueError("%s is an option of %s: say it with kind=, or leave it out" % (unfit, ", ".join(owners)) if owners else
                         "unknown option %r; each kind has its own: %s" % (unfit, "; ".join("%s (%s)" % (k, ", ".join(options_of(k))) for k in KINDS if options_of(k))))
    return None


def files_of(name):
    """The file endings that belong to the kind *name* (small letters, with the dot)."""
    known = getattr(__import__(KINDS[name].data), "FILES", ())
    return tuple(known.get(name, ()) if isinstance(known, dict) else known)


#: Options that may name a file. The MCP server reads such a file only from the folders that the person has opened.
FILE_OPTIONS = frozenset(("image", "images", "colors", "compare", "source_image", "glass", "regions"))


def settings(pairs):
    """``["where=area > 200", "digits=2"]`` of the command line as options: numbers, true, false and JSON are read, the rest is text."""
    import json
    out = {}
    for pair in pairs or ():
        key, sign, value = str(pair).partition("=")
        key = key.strip().replace("-", "_")
        if not sign or not key.isidentifier():
            raise ValueError('--set takes NAME=VALUE, for example --set where="area > 200", not %r' % pair)
        try:
            out[key] = json.loads(value)
        except ValueError:
            out[key] = value
    return out
