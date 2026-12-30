# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).

"""The kinds of content that a window can show. **This table is the one place where a kind is added** (docs/WINDOW_KINDS.md has an example).

``fullseye.show(value)``, ``fullseye show FILE`` and the MCP tool ``fullseye_show`` all come here with the value, perhaps the name of a
kind, and the options that were given. The window itself (place, pin, always in front, list, title, save, close) is the same for every
kind and lives in ``fullseye_view_service``.
"""
from _data_kind import _kind_keywords

import contextlib
import contextvars
import difflib
import threading
from functools import lru_cache
from inspect import signature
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


def _file_table(what):
    """``{name: path}`` of the files that the command *what* (action "do") may open, each through the check of the server / do の文が開いてよいファイルの表。

    Nothing is refused here: a title or a unit may look like the name of a file. What the check refuses is left out, and the process with the
    windows, which knows what it reads, opens only what stands in this table and refuses every other name (:func:`_only_from`)."""
    import json
    text = what if isinstance(what, str) else " ".join(map(str, what or ()))
    known = tuple({e for kind in KINDS for e in files_of(kind)} | {".npy", ".npz", ".json", ".csv", ".tsv", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"})
    names, at = {name for name in text.split() if name.lower().endswith(known)}, text.find("{")
    while at >= 0:
        try:
            value, at = json.JSONDecoder().raw_decode(text, at)
            names |= set(_strings(value))
        except (ValueError, RecursionError):                     # a brace in a title; JSON that cannot be read is refused where it is used
            at += 1
        at = text.find("{", at)
    table = {}
    for name in names:
        bare = name.strip().strip("\"'").strip()
        if bare and len(bare) <= 1000:
            try:
                table[name] = str(_name_to_read(bare))
            except (ValueError, OSError):
                pass
    return table


def _may_name(what):
    """May the command *what* name a file? Plain words and numbers do not / 名前を含みうる文か。"""
    import re
    text = what if isinstance(what, str) else " ".join(map(str, what or ()))
    return re.search(r"[{\[\"'/\\~]|\.\s*[^\W\d]|\b[A-Za-z]:", text) is not None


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

    data: module without Qt. ``pack(value, *, kind, data_kind, labels, append, title, **options)`` gives the item for the window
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
    "waveform": Kind("fullseye_view_waveform_model", "fullseye_view_waveform_pane", asked=False),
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
    # ("waveform" too: its window opens only when it is named)
    if name == "waveform":
        return False
    others = {o for other in KINDS if other not in (name, "plot", "waveform") for o in options_of(other)}
    return any(o in options_of(name) and o not in others for o in options)


@lru_cache(maxsize=64)
def _data_kind_word(pack_kind):
    """The keyword under which *pack_kind* takes the data kind; looked up once for each function.
    Viewer extensions can still declare the old keyword / 拡張ビューアの旧キーワードにも渡す。"""
    try:
        return "data_kind" if "data_kind" in signature(pack_kind).parameters else "sort"
    except (TypeError, ValueError):
        return "sort"


@_kind_keywords(sort="data_kind")
def pack(value=_MISSING, /, kind=None, *, data_kind=None, labels=False, append=False, title="", **options):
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
    if word is None:
        audio_kind = _audio_view_kind(value)
        if audio_kind == "graph":
            value, word = _waveform_graph(value), "graph"
        elif audio_kind == "picture":
            value, word = _spectrogram_picture(value), "picture"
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
        pack_kind = module.pack
        kind_key = _data_kind_word(pack_kind)
        item = pack_kind(value, kind=said, labels=labels, append=append, title=title,
                         **{kind_key: data_kind}, **options)
        if item is not None:
            return item
    if unfit:
        owners = [k for k in KINDS if unfit in options_of(k)]
        raise ValueError("%s is an option of %s: say it with kind=, or leave it out" % (unfit, ", ".join(owners)) if owners else
                         "unknown option %r; each kind has its own: %s" % (unfit, "; ".join("%s (%s)" % (k, ", ".join(options_of(k))) for k in KINDS if options_of(k))))
    return None


def _audio_view_kind(value):
    """Default view for a recorded waveform or spectrum. / 波形と周波数表の既定の表示。"""
    marker = value.get("kind") if isinstance(value, dict) else None
    if isinstance(marker, str):
        return {"wav_channels": "graph", "spectrogram_calibrated": "picture"}.get(marker)
    return None


def _waveform_graph(audio):
    """Use the existing line graph for signed samples. / 既存の折れ線グラフで符号つき標本を表示する。"""
    import numpy as np
    from dsp import _wav_channel

    series = {}
    for channel in range(1, audio["channel_count"] + 1):
        x, rate, origin = _wav_channel(audio, channel)
        series[f"Channel {channel}"] = x
    if not series or not x.size:
        raise ValueError("waveform: there are no samples to show")
    return {"x": origin + np.arange(x.size) / rate, "series": series,
            "xlabel": "Time [s]", "ylabel": "Amplitude [FS]"}


def _spectrogram_picture(spectrum):
    """Make an axes-labelled figure for the existing picture viewer. / 既存の画像表示に軸つきの図を渡す。"""
    import math

    from matplotlib import colormaps
    from matplotlib.figure import Figure

    from fullseye_view_colours import outside

    times, freqs = spectrum["times"], spectrum["freqs"]
    dt, df = spectrum["time_step"], spectrum["freq_step"]
    extent = (times[0] - dt / 2, times[-1] + dt / 2, freqs[0] - df / 2, freqs[-1] + df / 2)
    figure = Figure(figsize=(8, 4.5), dpi=100, layout="constrained")
    ax = figure.subplots()
    cmap = colormaps["viridis"]
    if "db" in spectrum:
        reference = spectrum["db_ref"]
        data, low, high = spectrum["db"], spectrum["db_floor"], max(0.0, -20 * math.log10(reference))
        label = f"Peak amplitude [dB re {reference:g} FS]"
    else:
        data, low, high = spectrum["magnitude"], 0, 1
        label = f"Peak amplitude [FS] (range {low:g}–{high:g})"
        cmap = cmap.with_extremes(over=outside("viridis")["over"])
    image = ax.imshow(data, extent=extent, origin="lower", aspect="auto",
                      interpolation="bilinear", cmap=cmap, vmin=low, vmax=high)
    ax.set(xlabel="Frame centre time [s]", ylabel="Frequency [Hz]", title=f"Channel {spectrum['channel']}",
           ylim=(0, freqs[-1]))
    figure.colorbar(image, ax=ax, label=label, extend="max")
    return figure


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
