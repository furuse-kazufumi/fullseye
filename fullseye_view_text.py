# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Text in colour, tables, numbers and graphs for the windows of ``fullseye.show``.

色つきの文字・表・数値・グラフを、``fullseye.show`` の窓に出すための部品。渡し方はどれも同じ::

    show(text="## Result\\n<span style='color:red'>5 of 37</span> grains are too large")
    show(table=[{"grain": 1, "area": 812.4}, {"grain": 2, "area": 640.0}], units={"area": "px"}, limits={"area": [0, 800]})
    show(number=3.02, name="Width", unit="mm", limits=[2.95, 3.05])
    show(graph={"before": [3, 5, 4], "after": [2, 2, 1]}, xlabel="grain", ylabel="error [px]")
    show(text="step 3 done\\n", window="log", append=True)

The file has two halves. The first one runs in the program that calls ``show`` and needs NumPy only: :func:`pack` turns
a value into the message for the viewer and refuses what cannot be shown, with one plain sentence. The second one
(:func:`pane_class`) runs in the viewer process; Qt is handed in by the caller. Everything that ``show``, the command
line and the MCP server need to offer the four words is in one place, see "for show, the command line and MCP".

Nothing here loads anything: text is taken as text. Scripts, pictures and links inside it are never run, read or opened.
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import ast
import csv
import difflib
import contextlib
import functools
import html
import io
import json
import math
import os
import re
import unicodedata
from typing import NamedTuple

import numpy as np

import studio_theme
import fullseye_view_kinds as kinds
import fullseye_view_tips as tips
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _guard_paint

KINDS = ("text", "table", "number", "graph")
#: The words that belong to each kind, besides ``title`` and ``append``.
OPTIONS = {
    "text": ("format",),
    "table": ("columns", "units", "limits", "marks", "digits", "encoding", "delimiter", "decimal", "header", "skip_footer"),
    "number": ("name", "unit", "limits", "state", "digits"),
    "graph": ("x", "names", "style", "xlabel", "ylabel", "limits", "log", "bins", "encoding", "delimiter", "decimal", "header", "skip_footer"),
}
TABLE_FILES = (".csv", ".tsv")
TEXT_FILES = (".txt", ".md", ".markdown", ".log", ".out", ".err")
FILES = {"table": TABLE_FILES, "text": TEXT_FILES}
COLUMN_FILES = TABLE_FILES + (".json", ".txt", ".dat")           # what a table or a graph can be read from when it is asked for by its word
MAX_TEXT = 8_000_000                                             # characters; a longer text keeps its end
MAX_LINES = 200_000
MAX_ROWS = 5_000_000
MAX_COLUMNS = 1000
MAX_TILES = 48
MAX_SERIES = 24
MAX_POINTS = 20_000_000


# --------------------------------------------------------------------------- #
# good / not good
# --------------------------------------------------------------------------- #
#: 0 = no judgement, then the states. A value that could not be judged is never counted as good or as not good.
NONE, GOOD, WARN, BAD, ERROR = range(5)
STATE_NAMES = ("", "ok", "warning", "not ok", "error")
#: The word in the window (English key) and the sign that goes with it into copied text.
STATE_WORDS = ("", "OK", "warning", "not OK", "error")
STATE_SIGNS = ("", "\u2713", "\u26a0\ufe0e", "\u2717", "?")
_STATES = {
    GOOD: "ok|okay|o.k.|good|pass|passed|true|accept|accepted|fine|green|合格|良|良品|良好|正常|可|합격|양품|정상|통과|i.o.|i. o.|io|gut|"
          "bestanden|ठीक|पास|○|◯|〇|\u2713|\u2714|\u2705|\U0001f7e2",
    WARN: "warn|warning|caution|attention|check|yellow|注意|警告|要確認|要注意|주의|경고|확인|warnung|achtung|prüfen|चेतावनी|△|▲|\u26a0|\U0001f7e1",
    BAD: "ng|n.g.|n/g|not ok|not good|bad|fail|failed|false|reject|rejected|defect|defective|red|不合格|不良|不良品|不可|異常|异常|불합격|불량|"
         "비정상|이상|n.i.o.|n. i. o.|nio|schlecht|durchgefallen|ठीक नहीं|ख़राब|खराब|फेल|फ़ेल|×|✕|\u2717|\u2718|\u274c|\u2716|\U0001f534",
    ERROR: "error|err|timeout|not judged|エラー|判定不能|未判定|错误|錯誤|오류|미판정|fehler|nicht geprüft|त्रुटि",
}
_STATE_OF = {word: state for state, words in _STATES.items() for word in words.split("|")}
#: Columns that hold a judgement when all of their values are such words; in the second group ``True`` means not good.
_JUDGE_NAMES = frozenset("ok|good|pass|passed|valid|result|judge|judgement|judgment|status|state|verdict|quality|check|mark|accepted|判定|合否|良否|"
                         "結果|状態|判定結果|结果|状态|判斷|狀態|판정|결과|상태|합부|ergebnis|urteil|zustand|bewertung|परिणाम|स्थिति".split("|"))
_DEFECT_NAMES = frozenset("ng|bad|fail|failed|defect|defective|error|reject|rejected|不良|不合格|異常|불량|불합격".split("|"))


def state_code(value):
    """The state that a word, a sign or a bool stands for: 0 for an empty one, ``None`` when it is something else."""
    if value is None:
        return NONE
    if isinstance(value, (bool, np.bool_)):
        return GOOD if value else BAD
    if isinstance(value, str):
        word = " ".join(value.replace("\ufe0f", "").replace("\ufe0e", "").lower().split())
        if word in ("", "-", "none", "n/a"):
            return NONE
        return _STATE_OF.get(word)
    return None


def _state(value, what):
    code = state_code(value)
    if code is None:
        raise ValueError('%s: %r is no state; use "ok", "ng", "warning" or "error"' % (what, value))
    return code


def _limits(rule, what):
    """``[low, high]`` with ``None`` for an open end, from the forms that people write; also the rules of ``fullseye.judge``."""
    right = '%s: limits are [low, high], with null for an open end, or {"min": 2.95, "max": 3.05}' % what
    if isinstance(rule, dict):
        names = {"min": "min", "max": "max", "low": "min", "high": "max", "lo": "min", "hi": "max", "lower": "min", "upper": "max"}
        if set(rule) <= {"nominal", "tol"} and "nominal" in rule:
            middle, tolerance = _number(rule["nominal"]), _number(rule.get("tol", 0))
            if middle is None or tolerance is None:
                raise ValueError(right)
            return [middle - tolerance, middle + tolerance]
        if not rule or not set(rule) <= set(names):
            raise ValueError(right)
        ends = {names[k]: v for k, v in rule.items()}
        low, high = ends.get("min"), ends.get("max")
    elif isinstance(rule, (list, tuple, np.ndarray)) and len(rule) == 2:
        low, high = rule
    else:
        raise ValueError(right)
    result = [None if v is None else _number(v) for v in (low, high)]
    if any(v is None and w is not None for v, w in zip(result, (low, high))) or result == [None, None]:
        raise ValueError(right)
    result = [None if v is None or math.isinf(v) else v for v in result]
    if None not in result and result[0] > result[1]:
        result.reverse()
    return result


def _judge(value, limits):
    """State of one number against ``[low, high]``."""
    if value is None or not math.isfinite(value):
        return ERROR
    low, high = limits
    return BAD if (low is not None and value < low) or (high is not None and value > high) else GOOD


# --------------------------------------------------------------------------- #
# numbers
# --------------------------------------------------------------------------- #
def _number(value):
    """A Python int or float, or ``None``. ``bool`` and text are no numbers."""
    if isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, np.ndarray):
        value = value.item() if value.size == 1 and value.dtype.kind in "iuf" else None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, (int, float)):
        return value
    if hasattr(value, "item") and not isinstance(value, (list, tuple, dict, str)):
        try:
            return _number(value.item())                         # a tensor with one element
        except (TypeError, ValueError, RuntimeError):
            return None
    if type(value).__name__ in ("Decimal", "Fraction"):
        return float(value)
    return None


def decimals_for(values, limits=()):
    """How many decimals show these numbers sensibly; ``None`` = each one by itself with 5 digits.

    Whole numbers get none, numbers with few decimals keep them, measured values get about four digits.
    """
    v = np.asarray(values)
    if v.dtype.kind in "iub":
        return 0
    single = v.dtype.itemsize <= 4
    v = np.abs(v.astype(np.float64)).ravel()
    v = v[np.isfinite(v)]
    if v.size > 200_000:
        v = np.concatenate((v[:: v.size // 100_000], [v.max()]))
    v = v[v > 0]
    if v.size == 0:
        return 0
    top, middle = float(v.max()), float(np.median(v))
    slack = 2e-7 * v if single else 1e-9 * v
    if top < 1e15:
        for d in range(4):
            if np.all(np.abs(np.round(v, d) - v) <= slack):
                return d if top < 1e10 else None
    want = 3 - math.floor(math.log10(middle))
    for limit in limits:
        if limit:                                                # limits of 2.95 need one digit more than 2.95 itself
            text = repr(float(limit))
            if "e" not in text:
                want = max(want, len(text.rstrip("0").partition(".")[2]) + 1)
    want = max(0, want)
    return None if want > 7 or want + max(0, math.log10(top)) > 12 else want


def shown_number(value, decimals=None):
    """The number as it is written in the window."""
    if value is None:
        return ""
    if isinstance(value, float) and not math.isfinite(value):
        return "NaN" if math.isnan(value) else "\u221e" if value > 0 else "-\u221e"
    if isinstance(value, int) and not decimals:
        return str(value)
    text = "%.5g" % value if decimals is None else "%.*f" % (decimals, value)
    if not text.strip("-0."):                                    # not 0.0000 for 0.0000012, and no "-0.00"
        text = "%.2g" % value if value else text.lstrip("-")
    return text


def exact_number(value):
    """The number with all of its digits, as it is copied and saved."""
    if value is None:
        return ""
    if isinstance(value, (float, np.floating)):
        text = str(value) if isinstance(value, np.floating) else repr(value)
        return text[:-2] if text.endswith(".0") else "NaN" if text == "nan" else text
    return str(int(value))


def limits_text(limits, decimals=None):
    low, high = (None if v is None else _tidy(v) for v in limits)
    if low is None:
        return "\u2264 " + high
    return "\u2265 " + low if high is None else "%s \u2026 %s" % (low, high)


def _tidy(value):
    text = "%.7g" % value
    return exact_number(float(text)) if "e" not in text else text


# --------------------------------------------------------------------------- #
# value -> message
# --------------------------------------------------------------------------- #
@_kind_keywords(sort="data_kind")
def pack(value=None, kind=None, append=False, title="", data_kind=None, labels=False, **options):
    """The message for the viewer, or ``None`` when *value* is none of the four kinds.

    *kind* is "text", "table", "number" or "graph"; without it only a value that can be nothing else is taken (see
    :func:`guess`). The other words are those of :data:`OPTIONS`; they may also stand inside *value*, for example
    ``{"rows": [...], "units": {...}}``. ``ValueError`` and ``OSError`` carry one plain sentence.
    """
    word = kind or guess(value)
    if word not in KINDS:
        return None
    known = OPTIONS[word]
    for name in options:
        if name not in known:
            near = difflib.get_close_matches(name, known, 1)
            raise ValueError("%s takes no %r%s; the words are %s" % (
                word, name, ", did you mean %r?" % near[0] if near else "", ", ".join(known)))
    given = {k: v for k, v in options.items() if v is not None}
    if word == "text" and append:
        given["append"] = True
    item = {"text": _pack_text, "table": _pack_table, "number": _pack_number, "graph": _pack_graph}[word](value, **given)
    item["meta"].update({k: v for k, v in (("append", bool(append)), ("title", str(title or "")[:200])) if v})
    item["meta"]["content"] = contents(item)
    return item


def guess(value):
    """The kind of a value that says it by itself, else ``None`` (then it may be a picture or a 3-D shape)."""
    if value is None or isinstance(value, (bytes, bool)):
        return None
    if isinstance(value, os.PathLike) or isinstance(value, str) and "\n" not in value and len(value) < 1000:
        name = os.fspath(value)
        ext = os.path.splitext(name)[1].lower()
        if ext in TABLE_FILES or ext in TEXT_FILES:
            return "table" if ext in TABLE_FILES else "text"
        wordy = " " in name.strip() and not re.search(r"\.\w{1,5}$|[\\/]", name.strip())
        return "text" if wordy or "\x1b" in name else None
    if isinstance(value, str):
        return "text"
    if hasattr(value, "status") and hasattr(value, "result"):
        return "number"
    if hasattr(value, "iloc") and hasattr(value, "columns"):
        return "table"
    if isinstance(value, np.ndarray):
        if value.dtype.names or value.dtype.kind in "OUS":
            return "table"
        return "graph" if value.ndim == 1 and value.size > 1 and value.dtype.kind in "iuf" else None
    if isinstance(value, dict) and value:
        if ("rows" in value or "columns" in value) and isinstance(value.get("columns", []), (dict, list, tuple)):
            return "table"
        plain = [v is None or isinstance(v, (str, bool, np.bool_)) or _number(v) is not None for v in value.values()]
        if all(plain):
            return "number" if len(plain) <= 6 and any(_number(v) is not None for v in value.values()) else "table"
        lengths = [np.shape(v)[0] if np.ndim(v) == 1 else -1 for v in value.values() if not isinstance(v, (dict, str))]
        if len(lengths) == len(value) and lengths[0] > 0 and len(set(lengths)) == 1:
            return "table"
        return None
    if isinstance(value, (list, tuple)) and value:
        if all(isinstance(v, dict) for v in value):
            return "table"
        if len(value) > 1 and all(_number(v) is not None for v in value):
            return "graph"
        if all(isinstance(v, (list, tuple)) for v in value) and any(isinstance(c, str) for v in value for c in v):
            return "table"
    return None


def _bytes(data):
    return np.frombuffer(data, np.uint8)


def _json(value):
    return _bytes(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8", "replace"))


#: A web address among other words / ほかの字と空白で分かれた web の住所。
_WEB_ADDRESS = re.compile(r"\shttps?://[^\s\\]+$|^https?://[^\s\\]+\s", re.IGNORECASE)


def _file(value, endings):
    """The path when *value* names a file with one of these *endings*, else ``None``. A name without a file is an error."""
    if not isinstance(value, (str, os.PathLike)):
        return None
    name = os.fspath(value)
    if not isinstance(name, str) or not name.strip() or len(name) > 1000 or "\n" in name:
        return None
    path = os.path.abspath(os.path.expanduser(name.strip().strip('"')))
    if os.path.splitext(path)[1].lower() not in endings:
        return path if isinstance(value, os.PathLike) else None
    if kinds._guarded() and not isinstance(value, os.PathLike):  # inside of the MCP server, wherever the name stands
        if _WEB_ADDRESS.search(name.strip()):
            return None                                          # "see https://a.b/c.md": words, and no file is looked for
        try:
            return kinds._name_to_read(name.strip().strip('"'), (*TABLE_FILES, *TEXT_FILES, ".json"))      # before the system sees the name
        except ValueError:
            if " " in name.strip() and not re.search(r"[\\/]", name):
                return None                                      # a sentence that ends with a file name
            raise
    if os.path.isdir(path):
        raise IsADirectoryError("%s is a folder" % path)
    if not os.path.isfile(path):
        if " " in name.strip() and not re.search(r"[\\/]", name):
            return None                                          # a sentence that ends with a file name
        raise FileNotFoundError("no file %s" % path)
    return path


def _read_text(path, encoding=None):
    return _read_letters(path, encoding)[0]


def _read_letters(path, encoding=None):
    """``(text, encoding, doubt, has it the mark of UTF-8)`` of a text file: see :func:`_decode`."""
    if os.path.getsize(path) > 400_000_000:
        raise ValueError("%s is larger than 400 MB" % path)
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        return (*_decode(data, encoding), data[:3] == b"\xef\xbb\xbf")
    except ValueError as exc:
        raise ValueError("%s: %s" % (os.path.basename(path), exc)) from None


# --------------------------------------------------------------------------- #
# text: Markdown, a little HTML, ANSI colours -> blocks of coloured runs
# --------------------------------------------------------------------------- #
def _pack_text(value, format=None, append=False):
    form = str(format or "auto").strip().lower()
    form = {"md": "markdown", "html": "markdown", "text": "plain", "txt": "plain", "raw": "plain", "log": "ansi", "terminal": "ansi"}.get(form, form)
    if form not in ("auto", "markdown", "plain", "ansi"):
        raise ValueError('text: format is "markdown", "plain" or "ansi" (or leave it out), not %r' % (format,))
    path = _file(value, TEXT_FILES)
    if path is not None:
        text = _read_text(path)
        if form == "auto" and os.path.splitext(path)[1].lower() not in (".md", ".markdown"):
            form = "ansi"
    elif isinstance(value, bytes):
        text = value.decode("utf-8", "replace")
    elif isinstance(value, (list, tuple)):
        text = "\n".join("" if v is None else str(v) for v in value)
    else:
        text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n")
    if "\\" in text:
        text = _WRITTEN_ESC.sub("\x1b", text)
    if form == "auto":
        plain = "\x1b" in text or append and not _MARKUP.search(text)   # lines of a running log need no Markdown and come quicker
        form = "ansi" if plain else "markdown"
    return _text_item(text, "ansi" if form == "plain" else form, path)


def _text_item(text, form, path=None, cut=0):
    if len(text) > MAX_TEXT or text.count("\n") > MAX_LINES:     # a tenth more than needed, so that a running log is not cut every time
        most, lines = MAX_TEXT * 9 // 10, MAX_LINES * 9 // 10
        at = max(0, len(text) - most)
        if text.count("\n", at) > lines:
            at = len(text) - sum(len(line) + 1 for line in text[at:].split("\n")[-lines:]) + 1
        at = text.find("\n", at) + 1 or at
        cut += text.count("\n", 0, at)
        text = text[at:]
    data = text.encode("utf-8", "replace")
    first = next((line.strip() for line in text.split("\n", 50)[:50] if line.strip()), "")
    meta = {"format": form, "lines": text.count("\n") + bool(text and not text.endswith("\n")), "first": plain_text(first)[:80]}
    if cut:
        meta["cut"] = cut
    if path:
        meta["path"] = path
    return {"kind": "text", "label": "", "meta": meta, "arrays": [_bytes(data)] if data else []}


def text_of(item):
    return item["arrays"][0].tobytes().decode("utf-8", "replace") if item["arrays"] else ""


class Style(NamedTuple):
    """How a piece of text looks. Colours are ``"#rrggbb"`` or ``None`` = that of the window."""

    colour: str | None = None
    ground: str | None = None
    bold: bool = False
    italic: bool = False
    under: bool = False
    strike: bool = False
    faint: bool = False
    code: bool = False
    turned: bool = False                                         # colours of text and ground exchanged
    size: float = 1.0
    script: str = ""                                             # "sub" or "super"


PLAIN = Style()

# -- ANSI ------------------------------------------------------------------------------- #
#: What makes a text worth reading as Markdown when it is added to a log.
_MARKUP = re.compile(r"(?m)^\s{0,3}(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```|\|)|\*\*\S|`[^`\n]+`|</?[a-zA-Z][^<>\n]*>")
#: ``\\x1b[31m`` as four written characters, as it arrives through JSON or a shell.
_WRITTEN_ESC = re.compile(r"\\(?:x1[bB]|u001[bB]|033|e)(?=\[[0-9;]*m)")
_ESCAPE = re.compile(r"\x1b\[([0-9;:<=>?]*)[ -/]*([@-~])"         # colours, movements of the cursor
                     r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)"      # window title, link
                     r"|\x1b[PX^_][^\x1b]*(?:\x1b\\|$)"
                     r"|\x1b[ -/]*[0-~]?")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_ANSI16 = ("#000000", "#cd3131", "#0dbc79", "#c8a000", "#2472c8", "#bc3fbc", "#11a8cd", "#c5c8cc",
           "#767676", "#f14c4c", "#23d18b", "#e5c200", "#3b8eea", "#d670d6", "#29b8db", "#ffffff")


def _ansi256(number):
    if number < 16:
        return _ANSI16[number]
    if number > 231:
        return "#%02x%02x%02x" % ((8 + 10 * (number - 232),) * 3)
    parts = number - 16
    return "#%02x%02x%02x" % tuple(0 if v == 0 else 55 + 40 * v for v in (parts // 36, parts // 6 % 6, parts % 6))


def _sgr(codes, style):
    """The style after one colour sequence ``ESC [ codes m``."""
    numbers = [int(c) if c.isdigit() else 0 for c in codes.replace(":", ";").split(";")]
    i = 0
    while i < len(numbers):
        n = numbers[i]
        if n == 0:
            style = PLAIN
        elif n in (1, 2, 3, 4, 7, 9, 21):
            style = style._replace(**{{1: "bold", 2: "faint", 3: "italic", 4: "under", 7: "turned", 9: "strike", 21: "under"}[n]: True})
        elif n == 22:
            style = style._replace(bold=False, faint=False)
        elif n in (23, 24, 27, 29):
            style = style._replace(**{{23: "italic", 24: "under", 27: "turned", 29: "strike"}[n]: False})
        elif n in (38, 48):
            rest = numbers[i + 1:]
            if rest[:1] == [5] and len(rest) > 1:
                colour, i = _ansi256(min(rest[1], 255)), i + 2
            elif rest[:1] == [2] and len(rest) > 3:
                colour, i = "#%02x%02x%02x" % tuple(min(v, 255) for v in rest[1:4]), i + 4
            else:
                break
            style = style._replace(**{"colour" if n == 38 else "ground": colour})
        elif n == 39 or n == 49:
            style = style._replace(**{"colour" if n == 39 else "ground": None})
        elif 30 <= n <= 37 or 90 <= n <= 97:
            style = style._replace(colour=_ANSI16[n - 30 if n < 90 else n - 82])
        elif 40 <= n <= 47 or 100 <= n <= 107:
            style = style._replace(ground=_ANSI16[n - 40 if n < 100 else n - 92])
        i += 1
    return style


def ansi_runs(text, style=PLAIN):
    """Output of a program -> ``([(text, Style), ...], style at the end)``. A line that was overwritten (a progress bar)
    keeps its last state; everything but colours is dropped."""
    if "\r" in text:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if "\r" in line:
                old, _, last = line.rstrip("\r").rpartition("\r")
                lines[i] = "".join(m.group() for m in _ESCAPE.finditer(old) if m.group(2) == "m") + last
        text = "\n".join(lines)
    runs, at = [], 0
    for m in _ESCAPE.finditer(text):
        if m.start() > at:
            runs.append((_CONTROL.sub("", text[at:m.start()]), style))
        if m.group(2) == "m" and not m.group(1).startswith(("?", ">", "<", "=")):
            style = _sgr(m.group(1), style)
        at = m.end()
    runs.append((_CONTROL.sub("", text[at:]), style))
    return [r for r in runs if r[0]], style


# -- Markdown and harmless HTML --------------------------------------------------------- #
_INLINE = re.compile(r"""
    (?P<ticks>`{1,4})(?!`)(?P<code>.{1,3000}?)(?<!`)(?P=ticks)(?!`)
  | \\(?P<escaped>[\\`*_{}\[\]()\#+\-.!|~<>"'&])
  | (?P<picture>!?)\[(?P<label>[^\[\]\n]{0,1000})\]\(\s*<?(?P<address>[^\s()<>]{0,2000}(?:\([^\s()<>]{0,500}\)[^\s()<>]{0,1000})?)>?(?:\s+["'][^"'\n]{0,500}["'])?\s*\)
  | <(?P<close>/?)(?P<tag>[A-Za-z][A-Za-z0-9]{0,15})(?P<more>(?:\s[^<>]{0,1000})?)/?>
  | &(?P<entity>\#\d{1,7}|\#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,30});
  | (?P<mark>\*{1,3}|_{1,3}|~~)
""", re.X | re.S)
_TAG_STYLE = {
    **dict.fromkeys(("b", "strong", "th", "summary"), {"bold": True}), **dict.fromkeys(("i", "em", "cite", "var", "dfn"), {"italic": True}),
    **dict.fromkeys(("u", "ins"), {"under": True}), **dict.fromkeys(("s", "del", "strike"), {"strike": True}),
    **dict.fromkeys(("code", "kbd", "samp", "tt"), {"code": True}), "small": {"size": 0.85}, "big": {"size": 1.2},
    "sub": {"script": "sub"}, "sup": {"script": "super"}, "mark": {"ground": "#ffe066", "colour": "#000000"}}
#: Tags that only group; their style attribute counts, the tag itself is not shown.
_GROUP_TAGS = frozenset("span font div p a center section article main header footer nav details summary html body head tbody thead tfoot table tr td "
                        "ul ol li dl dt dd blockquote figure figcaption label abbr q address aside bdi bdo wbr img h1 h2 h3 h4 h5 h6 pre".split())
_MARKS = {"*": ("italic",), "_": ("italic",), "**": ("bold",), "__": ("bold",), "***": ("bold", "italic"), "___": ("bold", "italic"), "~~": ("strike",)}


@functools.lru_cache(512)
def parse_colour(text):
    """``"red"``, ``"#c00"``, ``"rgb(200, 0, 0)"`` -> ``"#cc0000"``; ``None`` when it is no colour."""
    from PIL import ImageColor
    text = str(text).strip().lower().replace("!important", "").strip(" ;\"'")
    call = re.fullmatch(r"(rgb|hsl)a?\(\s*([\d.]+)[\s,]+([\d.]+%?)[\s,]+([\d.]+%?)(?:[\s,/]+[\d.]+%?)?\s*\)", text)
    if call:
        text = "%s(%s,%s,%s)" % call.groups()
    try:
        return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in ImageColor.getrgb(text)[:3])
    except (ValueError, TypeError):
        return None


def _style_changes(name, more):
    """What a tag changes: the harmless part of ``style="..."``, ``color=`` and ``size=``, or a colour as the tag name."""
    change = dict(_TAG_STYLE.get(name, {}))
    for key, _q, value in re.findall(r"""([\w-]+)\s*=\s*(["']?)((?<=")[^"]*|(?<=')[^']*|[^\s"'>]+)\2""", more):
        key = key.lower()
        if key in ("color", "bgcolor"):
            change["colour" if key == "color" else "ground"] = parse_colour(value)
        elif key == "size" and name == "font" and value.strip("+-").isdigit():
            change["size"] = min(2.5, max(0.7, 1 + 0.2 * (int(value) - (0 if value[0] in "+-" else 3))))
        elif key == "style":
            for part in html.unescape(value).split(";"):
                prop, _, what = (p.strip().lower() for p in part.partition(":"))
                if prop == "color":
                    change["colour"] = parse_colour(what)
                elif prop in ("background", "background-color"):
                    change["ground"] = parse_colour(what)
                elif prop == "font-weight":
                    change["bold"] = what in ("bold", "bolder") or what.isdigit() and int(what) >= 600
                elif prop == "font-style":
                    change["italic"] = what in ("italic", "oblique")
                elif prop.startswith("text-decoration"):
                    change.update({k: True for k, w in (("under", "underline"), ("strike", "line-through")) if w in what})
                elif prop == "font-family" and re.search(r"mono|consolas|courier|menlo", what):
                    change["code"] = True
                elif prop == "font-size":
                    m = re.fullmatch(r"([\d.]{1,6})\s*(px|pt|em|rem|%)?", what)
                    words = {"small": 0.85, "smaller": 0.85, "x-small": 0.75, "large": 1.2, "larger": 1.2, "x-large": 1.5, "xx-large": 2.0}
                    size = float(m[1]) / {"px": 14, "pt": 10.5, "%": 100}.get(m[2], 1) if m and m[1].strip(".") and m[1].count(".") < 2 else words.get(what)
                    if size:
                        change["size"] = min(4.0, max(0.6, size))
    if not change and name not in _GROUP_TAGS:
        colour = parse_colour(name)
        return {"colour": colour} if colour else None             # <red>text</red>
    return {k: v for k, v in change.items() if v is not None}


class _Inline:
    """One paragraph after the other -> runs. A colour that was not closed goes on in the next paragraph."""

    def __init__(self):
        self.open = []                                           # [(tag, changes)]

    def runs(self, text):
        events, waiting, at = [], [], 0                          # events: str, (tag, changes or None), (mark, True or False)
        for m in _INLINE.finditer(text):
            if m.start() > at:
                events.append(text[at:m.start()])
            at = m.end()
            if m["code"] is not None:
                events.append(("code", m["code"].strip() if m["code"].strip() else m["code"]))
            elif m["escaped"]:
                events.append(m["escaped"])
            elif m["label"] is not None:
                label, address = m["label"], m["address"]
                if m["picture"]:
                    events.append("[%s]" % (label or address))   # named, never loaded
                else:
                    events.append(("tag", "a", {"under": True}))
                    events.append(label or address)
                    events.append(("end", "a"))
                    if address and address.rstrip("/") != label.rstrip("/") and not address.startswith("#"):
                        events.append(" (%s)" % address)
            elif m["entity"]:
                events.append(html.unescape(m.group()))
            elif m["mark"]:
                self._mark(text, m, events, waiting)
            else:
                name = m["tag"].lower()
                changes = _style_changes(name, m["more"] or "")
                if name == "br":
                    events.append("\n")
                elif changes is None:
                    events.append(m.group())                     # unknown, for example List<int> or <script>: shown as written
                elif m["close"]:
                    events.append(("end", name))
                elif name == "img":
                    alt = re.search(r"""alt\s*=\s*["']([^"']*)["']""", m["more"] or "")
                    events.append("[%s]" % (alt[1] if alt else "picture"))
                elif not m.group().endswith("/>"):
                    events.append(("tag", name, changes))
        events.append(text[at:])
        return self._resolve(events)

    @staticmethod
    def _mark(text, m, events, waiting):
        """Decide whether ``**`` and its relatives open, close, or are only characters."""
        mark = m["mark"]
        before = text[m.start() - 1] if m.start() else " "
        after = text[m.end()] if m.end() < len(text) else " "
        opens, closes = not after.isspace(), not before.isspace()
        if mark[0] == "_" or len(mark) == 1:                     # my_file_name and 2*3*4 are no emphasis
            word = str.isalnum if mark[0] == "_" else lambda c: c.isascii() and c.isalnum()
            opens, closes = opens and not word(before), closes and not word(after)
        if closes:
            for i in range(len(waiting) - 1, -1, -1):
                if waiting[i][0] == mark:
                    events[waiting[i][1]] = ("on", mark)
                    events.append(("off", mark))
                    del waiting[i:]
                    return
        if opens and len(waiting) < 50:
            waiting.append((mark, len(events)))
        events.append(mark)

    def _style(self, marks):
        style = PLAIN
        for _name, changes in self.open:
            style = style._replace(**{**changes, **({"size": style.size * changes["size"]} if "size" in changes else {})})
        for mark in marks:
            style = style._replace(**dict.fromkeys(_MARKS[mark], True))
        return style

    def _resolve(self, events):
        runs, marks, style = [], [], self._style(())
        for event in events:
            if isinstance(event, str):
                if event:
                    if runs and runs[-1][1] == style:
                        runs[-1] = (runs[-1][0] + event, style)
                    else:
                        runs.append((event, style))
                continue
            what, name = event[:2]
            if what == "code":
                runs.append((name, style._replace(code=True)))
                continue
            if what == "tag" and len(self.open) < 60:
                self.open.append((name, event[2]))
            elif what == "end":
                for i in range(len(self.open) - 1, -1, -1):
                    if self.open[i][0] == name:
                        del self.open[i]
                        break
            elif what == "on":
                marks.append(name)
            elif what == "off" and name in marks:
                marks.remove(name)
            style = self._style(marks)
        return runs


_ITEM = re.compile(r"([ \t]*)(?:([-*+\u2022\u30fb])|(\d{1,4})[.)])[ \t]+(?=\S)(.*)", re.S)
_FENCE = re.compile(r"[ \t]{0,8}(`{3,}|~{3,})[ \t]*([\w+#.-]*)[^`]*$")
_RULE = re.compile(r"[ \t]{0,3}([-*_])[ \t]*(?:\1[ \t]*){2,}$")
_HEADING = re.compile(r"[ \t]{0,3}(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_TABLE_LINE = re.compile(r"[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
_COLUMNS = re.compile(r"\S {2,}\S|\t|[\u2500-\u257f]")            # two blanks inside a line, a tab or drawn lines: columns that must line up


def _from_html(text):
    """Blocks written in HTML -> the same in Markdown. Code between fences stays as it is."""
    if "<" not in text:
        return text

    def tidy(part):
        part = re.sub(r"<!--.*?-->|<!doctype[^<>]*>|<(script|style|title)\b[^<>]*>.*?</\1\s*>", "", part, flags=re.S | re.I)
        part = re.sub(r"<a\b[^<>]*?\bhref\s*=\s*[\"']([^\"'<>\s]*)[\"'][^<>]*>([^\[\]]*?)</a\s*>", r"[\2](\1)", part, flags=re.S | re.I)
        if not re.search(r"<(?:h[1-6]|p|div|li|hr|table|pre|blockquote|ul|ol|tr)\b", part, re.I):
            return part

        def table(m):
            rows = []
            for row in re.findall(r"<tr\b[^<>]*>(.*?)(?=<tr\b|</tr\s*>|$)", m[1], re.S | re.I):
                cells = re.findall(r"<t([hd])\b([^<>]*)>(.*?)(?=<t[hd]\b|</t[hd]\s*>|$)", row, re.S | re.I)
                if cells:
                    rows.append("| " + " | ".join(("<span%s>%s</span>" % (a, " ".join(c.split())) if a.strip() else " ".join(c.split()))
                                                  .replace("|", "\\|") for _t, a, c in cells) + " |")
            if not rows:
                return ""
            return "\n\n%s\n|%s\n%s\n\n" % (rows[0], "---|" * max(1, rows[0].replace("\\|", "").count("|") - 1), "\n".join(rows[1:]))

        part = re.sub(r"<table\b[^<>]*>(.*?)(?:</table\s*>|$)", table, part, flags=re.S | re.I)
        part = re.sub(r"<pre\b[^<>]*>(?:\s*<code\b[^<>]*>)?(.*?)(?:</code\s*>\s*)?</pre\s*>",
                      lambda m: "\n\n```\n%s\n```\n\n" % html.unescape(re.sub(r"</?\w[^<>]*>", "", m[1])).strip("\n"), part, flags=re.S | re.I)
        part = re.sub(r"<h([1-6])\b([^<>]*)>(.*?)</h\1\s*>",
                      lambda m: "\n\n%s <span%s>%s</span>\n\n" % ("#" * int(m[1]), m[2], " ".join(m[3].split())), part, flags=re.S | re.I)
        part = re.sub(r"<ol\b[^<>]*>(.*?)</ol\s*>", lambda m: "\n" + re.sub(r"\s*<li\b[^<>]*>\s*", "\n1. ", m[1], flags=re.I) + "\n\n", part, flags=re.S | re.I)
        part = re.sub(r"\s*<li\b[^<>]*>\s*", "\n- ", part, flags=re.I)
        part = re.sub(r"\s*</li\s*>\s*|</?ul\b[^<>]*>", "\n", part, flags=re.I)
        part = re.sub(r"<hr\b[^<>]*>", "\n\n---\n\n", part, flags=re.I)
        part = re.sub(r"<(?:p|div)\b([^<>]*)>", r"\n\n<span\1>", part, flags=re.I)
        return re.sub(r"</(?:p|div)\s*>", "</span>\n\n", part, flags=re.I)

    parts = re.split(r"(^[ \t]*(?:```|~~~).*?(?:^[ \t]*(?:```|~~~)[ \t]*$|\Z))", text, flags=re.S | re.M)
    return "".join(p if i % 2 else tidy(p) for i, p in enumerate(parts))


def _cells(line):
    """The cells of one line of a Markdown table; ``\\|`` and a bar inside `` ` `` do not separate."""
    line = line.strip()
    parts = re.split(r"(?<!\\)\|", re.sub(r"`[^`\n]*`", lambda m: m.group().replace("|", "\0"), line))
    if parts and not parts[0].strip() and line.startswith("|"):
        parts = parts[1:]
    if parts and not parts[-1].strip():
        parts = parts[:-1]
    return [p.replace("\0", "|").replace("\\|", "|").strip() for p in parts]


def markdown_blocks(text, inline=None, depth=0):
    """Markdown -> blocks: ``("p", runs)``, ``("h", level, runs)``, ``("item", depth, number or 0, runs)``, ``("code", text)``,
    ``("mono", runs)``, ``("quote", blocks)``, ``("table", alignments, rows of cells of runs)``, ``("rule",)``.

    Line breaks stay where the author has put them, as in a chat. A part whose lines are aligned with blanks is kept as it is.
    """
    if depth == 0:
        text = _CONTROL.sub("", _from_html(text))
    inline = inline or _Inline()
    lines = text.split("\n")
    blocks, para, i = [], [], 0

    def close():
        if not para:
            return
        body = "\n".join(para)
        if any(_COLUMNS.search(line.strip(" ")) for line in para) or len(para) > 1 and all(line.startswith("    ") for line in para):
            blocks.append(("mono", inline.runs(body.strip("\n"))))
        else:
            blocks.append(("p", inline.runs("\n".join(line.strip() for line in para))))
        para.clear()

    while i < len(lines):
        line = lines[i]
        i += 1
        fence = _FENCE.match(line)
        if fence:
            close()
            end = i
            while end < len(lines) and not re.match(r"[ \t]{0,8}%s{%d,}[ \t]*$" % (fence[1][0], len(fence[1])), lines[end]):
                end += 1
            blocks.append(("code", "\n".join(lines[i:end])))
            i = end + 1
            continue
        if not line.strip():
            close()
            continue
        if len(para) == 1 and re.fullmatch(r"[ \t]*(=+|-{3,})[ \t]*", line) and not _COLUMNS.search(para[0].strip()):
            title = para.pop()                                   # a title with a line of = or - below it
            blocks.append(("h", 1 if "=" in line else 2, inline.runs(title.strip())))
            continue
        heading = _HEADING.match(line)
        if heading:
            close()
            blocks.append(("h", len(heading[1]), inline.runs(heading[2])))
            continue
        if _RULE.match(line):
            close()
            blocks.append(("rule",))
            continue
        if line.lstrip().startswith(">") and depth < 5:
            close()
            quoted = [re.sub(r"^\s*> ?", "", line)]
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quoted.append(re.sub(r"^\s*> ?", "", lines[i]))
                i += 1
            blocks.append(("quote", markdown_blocks("\n".join(quoted), inline, depth + 1)))
            continue
        if "|" in line and i < len(lines) and "-" in lines[i] and _TABLE_LINE.match(lines[i]) and len(_cells(line)) == len(_cells(lines[i])):
            close()
            sides = ["center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":") else "left" for c in _cells(lines[i])]
            rows = [_cells(line)]
            i += 1
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append((_cells(lines[i]) + [""] * len(sides))[:len(sides)])
                i += 1
            blocks.append(("table", sides, [[inline.runs(c) for c in row] for row in rows]))
            continue
        item = _ITEM.match(line)
        if item and not (para and item[3] and item[3] != "1"):    # "in\n1999. ..." inside a sentence is no list
            close()
            deep = len(item[1].expandtabs(4))
            body = [item[4]]
            while i < len(lines) and lines[i].strip() and not _ITEM.match(lines[i]) and not _FENCE.match(lines[i]) \
                    and not _HEADING.match(lines[i]) and (lines[i][:1] in " \t" or not lines[i].lstrip().startswith((">", "|", "<"))):
                body.append(lines[i].strip())                    # a line that belongs to the point above
                i += 1
            words = re.sub(r"^\[([ xX])\]\s+", lambda m: "\u2610 " if m[1] == " " else "\u2611 ", "\n".join(body))
            blocks.append(("item", deep, int(item[3] or 0), inline.runs(words)))
            continue
        para.append(line)
    close()
    return _levels(blocks)


def _levels(blocks):
    """Blanks before a list point -> its depth 0, 1, 2 ..."""
    result, steps = [], []
    for block in blocks:
        if block[0] != "item":
            steps = [] if block[0] in ("h", "rule", "p") else steps
            result.append(block)
            continue
        while steps and block[1] < steps[-1]:
            steps.pop()
        if not steps or block[1] > steps[-1] + 1:
            steps.append(block[1])
        result.append(("item", min(len(steps) - 1, 8), *block[2:]))
    return result


def plain_runs(runs):
    return "".join(text for text, _style in runs)


def plain_blocks(blocks, prefix=""):
    """The blocks as plain text: tables with tabs, points with "- "."""
    out, last = [], None
    for block in blocks:
        kind = block[0]
        if last is not None and not (kind == last == "item"):
            out.append("")
        if kind in ("p", "mono"):
            out.append(plain_runs(block[1]))
        elif kind == "h":
            out.append(plain_runs(block[2]))
        elif kind == "code":
            out.append(block[1])
        elif kind == "item":
            out.append("  " * block[1] + ("%d. " % block[2] if block[2] else "- ") + plain_runs(block[3]).replace("\n", "\n" + "  " * (block[1] + 1)))
        elif kind == "quote":
            out.append(plain_blocks(block[1], "> "))
        elif kind == "table":
            out.extend("\t".join(plain_runs(cell).replace("\n", " ") for cell in row) for row in block[2])
        elif kind == "rule":
            out.append("-" * 20)
        last = kind
    return "\n".join(prefix + line for part in out for line in part.split("\n"))


def plain_text(text):
    """One line without its marks, for titles and lists."""
    if "\x1b" in text:
        text = plain_runs(ansi_runs(text)[0])
    blocks = markdown_blocks(text)
    return " ".join(plain_blocks(blocks[:1]).split()) if blocks else ""


# --------------------------------------------------------------------------- #
# table: rows, columns, files -> columns of numbers and of text
# --------------------------------------------------------------------------- #
_ROW_WORDS = ("rows", "data", "records", "table")


def _pack_table(value, columns=None, units=None, limits=None, marks=None, digits=None, **reading):
    names, cells, inside = table_columns(value, columns, **reading)
    words = {"units": units, "limits": limits, "marks": marks, "digits": digits}
    for key, given in words.items():                             # said twice: what stands beside the table counts
        words[key] = given if given is not None else inside.get(key)
    count = max((len(c) for c in cells), default=0)
    if count > MAX_ROWS or len(names) > MAX_COLUMNS:
        raise ValueError("%d rows x %d columns are more than the window takes (%d x %d)" % (count, len(names), MAX_ROWS, MAX_COLUMNS))
    arrays, heads, states = [None], [], np.zeros(count, np.uint8)
    judged = False

    def keep(array):
        arrays.append(np.ascontiguousarray(array))
        return len(arrays) - 1

    shown = [_name(n) for n in names]                            # the heads as they are drawn: one line, not endless, and still different
    shown = [s if s == n or shown.count(s) == 1 else "%s (%s)" % (s[:180], _nth(i)) for i, (s, n) in enumerate(zip(shown, names))]
    per_name = {k: _per_column(words[k], names, k, inside.get("others", ()), cells) for k in ("units", "limits", "digits")}
    for at, (name, column) in enumerate(zip(names, cells)):
        head, data, codes = _column(column)
        head.update(name=shown[at], unit=_unit(per_name["units"].get(at)))
        rule = per_name["limits"].get(at)
        column_marks = np.zeros(count, np.uint8)
        if rule is not None:
            head["limits"] = low, high = _limits(rule, name)
            numbers = np.full(count, np.nan) if head["type"] == "text" and codes is None else _numbers_of(head, data, codes, count)
            with np.errstate(invalid="ignore"):
                bad = (numbers < (-np.inf if low is None else low)) | (numbers > (np.inf if high is None else high))
            column_marks = np.where(np.isfinite(numbers), np.where(bad, BAD, GOOD), ERROR).astype(np.uint8)
            judged = True
        said = _judgement(name, column)
        if said is not None:
            head["judge"], column_marks = True, said
            judged = True
        if head["type"] == "number" and data.size:
            wanted = per_name["digits"].get(at)
            head["digits"] = decimals_for(data, head.get("limits", ())) if wanted is None else int(wanted) if wanted >= 0 else None
        if count:
            if head["type"] == "text":
                blob, ends = data
                if blob.size:
                    head["blob"] = keep(blob)
                head["ends"] = keep(ends)
            else:
                head["data"] = keep(data)
            if codes is not None:
                head["codes"] = keep(codes)
        states = np.maximum(states, column_marks)
        head["_marks"] = column_marks
        heads.append(head)
    if words["marks"] is not None:
        rows, single = _marks(words["marks"], names, count)
        judged = True
        states = np.maximum(states, rows)
        for at, array in single.items():
            heads[at]["_marks"] = np.maximum(heads[at]["_marks"], array)
            states = np.maximum(states, array)
    for head in heads:
        array = head.pop("_marks")
        if count and array.any():
            head["marks"] = keep(array)
    body = {"rows": count, "columns": heads}
    if judged and count:
        body["states"] = keep(states)
        body["result"] = not any(h.get("judge") for h in heads)  # a column of its own unless the table brings one
    arrays[0] = _json(body)
    meta = {"rows": count, "columns": len(names), "header": [n[:40] for n in shown[:12]]}
    if judged:
        meta["states"] = np.bincount(states, minlength=5)[:5].tolist()
    for key in ("path", "title", "beside"):
        if inside.get(key):
            meta[key] = str(inside[key])
    if reading_facts(inside):
        meta["read"], meta["read_notes"] = reading_facts(inside), [list(n) for n in reading_notes(inside)]
    return {"kind": "table", "label": "", "meta": meta, "arrays": arrays}


def _unit(text):
    """``unit^2`` -> with a raised 2, ``-`` and ``bool`` -> nothing, ``rad (clockwise on screen)`` -> ``rad``."""
    text = " ".join(str(text or "").split())
    if text.lower() in ("-", "1", "bool", "none", "dimensionless"):
        return ""
    if len(text) > 12:
        text = re.sub(r"\s*\([^()]*\)$", "", text)
    return re.sub(r"\^(-?\d)(?!\d)", lambda m: m.group(1).translate(str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")), text)[:40]


def table_columns(value, columns=None, **reading):
    """``(names, columns, words)`` from everything that can be a table; *words* = units and more that stood in the value.

    *reading*: how a .csv file or a text of columns is to be read, when it is not to be found out: ``encoding``, ``delimiter``, ``decimal``,
    ``header``, ``skip_footer`` (:func:`reading_words`). ``words["read"]`` says how it was read."""
    reading = reading_words(**reading)
    path = _file(value, COLUMN_FILES)
    if path is None and isinstance(value, str) and value.lstrip()[:1] in ("[", "{"):
        return table_columns(_from_json(value, "table"), columns, **reading)
    if path is None and isinstance(value, str) and "\n" in value.strip():
        reading.pop("encoding", None)                            # a text that is here already has letters
        separator = reading.pop("delimiter", None)
        names, cells, words = _read_csv(value, separator, **reading)
        return _choose(names, cells, columns, words)
    if path is not None:
        text, code, doubt, bom = _read_letters(path, reading.pop("encoding", None))
        if path.lower().endswith(".json"):
            names, cells, words = table_columns(_from_json(text, "table"), columns, **reading)
        else:
            separator = reading.pop("delimiter", None) or ("\t" if path.lower().endswith(".tsv") else None)
            names, cells, words = _read_csv(text, separator, bom=bom, **reading)
            if words.get("read"):
                words["read"] = {"encoding": code, **words["read"]}
            if doubt:
                words["doubts"] = [doubt, *words.get("doubts", [])]
            if len(names) == 1 and path.lower().endswith((".txt", ".dat")) and not any(isinstance(c, (int, float)) for c in cells[0]):
                raise ValueError("%s has no columns, it is no table: show it as text" % os.path.basename(path))
            names, cells, words = _choose(names, cells, columns, words)
        return names, cells, {**words, "path": path}
    if reading and not (isinstance(value, dict) and any(_is_source(value.get(k)) for k in _ROW_WORDS)):
        raise ValueError("%s says how a file or a text is read; these values are here already" % next(iter(reading)))
    if isinstance(value, (str, bytes)) or value is None:
        raise ValueError("table: give rows such as [{\"grain\": 1, \"area\": 812.4}, ...] or the name of a .csv file, not %r" % (value,))
    if hasattr(value, "iloc") and hasattr(value, "columns"):      # pandas
        names, cells = [_name(c) for c in value.columns], [value.iloc[:, i].to_numpy() for i in range(value.shape[1])]
        if type(value.index).__name__ != "RangeIndex":
            names, cells = [_name(value.index.name or "")] + names, [value.index.to_numpy()] + cells
        return _choose(names, cells, columns, {})
    if hasattr(value, "detach") and hasattr(value, "cpu"):
        value = value.detach().cpu().numpy()
    if isinstance(value, np.ndarray):
        if value.dtype.names:
            value = value.ravel()
            names, cells = _split([str(n) for n in value.dtype.names], [value[n] for n in value.dtype.names])
            return _choose(names, cells, columns, {})
        if value.ndim not in (1, 2):
            raise ValueError("an array of %s is no table: a table has rows and columns" % " x ".join(map(str, value.shape)))
        value = value.reshape(len(value), -1)
        cells = [value[:, i] for i in range(value.shape[1])]
        return _named(cells, columns, "value" if len(cells) == 1 else None)
    if isinstance(value, dict):
        return _from_dict(value, columns, reading)
    if hasattr(value, "_asdict"):
        return _from_dict(value._asdict(), columns)
    try:
        rows = list(value)
    except TypeError:
        raise ValueError("table: %s is no table; give a list of rows" % type(value).__name__) from None
    return _from_rows(rows, columns)


def _from_json(text, what):
    """Values written as JSON, as one JSON object per line, or in the notation of Python."""
    try:
        return json.loads(text)
    except ValueError as exc:
        problem = exc
    lines = [line for line in text.splitlines() if line.strip()]
    try:
        if len(lines) > 1 and all(line.lstrip().startswith("{") for line in lines):
            return [json.loads(line) for line in lines]
        if len(text) < 1_000_000:
            return ast.literal_eval(text.strip())
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        pass
    raise ValueError("%s: this is no valid JSON (%s). In a command line write the values into a file and give its name" % (what, problem)) from None


def _name(value):
    return " ".join(str(value).split())[:200]


def _named(cells, columns, only=None):
    names = [_name(c) for c in columns] if columns is not None else [only] if only else []
    if len(names) > len(cells):
        raise ValueError("%d column names for %d columns" % (len(names), len(cells)))
    return names + [_nth(i) for i in range(len(names), len(cells))], cells, {}


def _choose(names, cells, columns, words):
    """*columns* names the columns that are wanted, in this order."""
    if columns is None:
        return names, cells, words
    wanted = [columns] if isinstance(columns, str) else list(columns)
    found = []
    for name in wanted:
        at = _find_column(name, names)
        if at is None:
            raise ValueError(_no_column(name, names))
        found.append(at)
    return [names[i] for i in found], [cells[i] for i in found], {**words, "others": [n for i, n in enumerate(names) if i not in found]}


def _find_column(name, names):
    if name in names:
        return names.index(name)
    plain = [" ".join(n.lower().split()) for n in names]
    word = " ".join(str(name).lower().split())
    if word.isdigit() and word not in plain:                     # 2 for "column 2", a column without a name
        word = "column " + word
    return plain.index(word) if plain.count(word) == 1 else None


def _no_column(name, names):
    near = difflib.get_close_matches(str(name), names, 1)
    return "there is no column %r%s; the columns are %s" % (name, " (did you mean %r?)" % near[0] if near else "", ", ".join(names[:20]))


def _is_list(value):
    if isinstance(value, np.ndarray):
        return value.ndim > 0
    return isinstance(value, (list, tuple, range)) or hasattr(value, "to_numpy") and not hasattr(value, "columns")


def _from_dict(value, columns, reading=None):
    words = {k: value[k] for k in ("units", "limits", "marks", "digits") if isinstance(value.get(k), (dict, list, tuple, int, str))}
    inner = next((k for k in _ROW_WORDS if k in value and (_is_list(value[k]) or isinstance(value[k], dict) or hasattr(value[k], "iloc") or _is_source(value[k]))), None)
    if inner is not None and _is_source(value[inner]):           # {"rows": "data.csv", "header": 3}
        reading = {**{k: value[k] for k in READING if isinstance(value.get(k), (str, int))}, **(reading or {})}
        value = {k: v for k, v in value.items() if k not in reading}
    else:
        reading = {}
    names = next((value[k] for k in ("columns", "header", "names") if k in value), None)
    if isinstance(names, dict):                                  # the result of fullseye.table_read_csv
        found, cells, _ = table_columns(names, columns)
        return found, cells, words
    if inner is not None and set(value) <= {inner, "columns", "header", "names", "units", "limits", "marks", "digits", "title", "index", "meta"}:
        found, cells, more = table_columns(value[inner], columns if columns is not None else names, **reading)
        return found, cells, {**more, **words, **({"title": value["title"]} if isinstance(value.get("title"), str) else {})}
    for key in ("units", "limits", "marks", "digits"):           # {"a": [...], "b": [...], "units": {...}}
        if isinstance(value.get(key), dict) and any(_is_list(v) for k, v in value.items() if k != key):
            value = {k: v for k, v in value.items() if k != key}
        else:
            words.pop(key, None)
    if not value:
        return [], [], words
    if all(isinstance(v, dict) for v in value.values()):         # {"grain 1": {...}, "grain 2": {...}}
        found, cells, _ = _from_rows(list(value.values()), None)
        return _choose(["name"] + found, [[str(k) for k in value]] + cells, columns, words)
    lists = {k: v for k, v in value.items() if _is_list(v)}
    if len(lists) == len(value):
        cells = [v if isinstance(v, np.ndarray) else v.to_numpy() if hasattr(v, "to_numpy") else list(v) for v in value.values()]
        lengths = [len(c) for c in cells]
        if len(set(lengths)) > 1:
            raise ValueError("the columns of the table have different lengths: %s" % ", ".join(
                "%s has %d" % (_name(k), n) for k, n in list(zip(value, lengths))[:8]))
        found, cells = _split([_name(k) for k in value], cells)
        return _choose(found, cells, columns, words)
    among = _columns_among(value)
    if among is not None:
        found, cells = _split([_name(k) for k in among], [v if isinstance(v, np.ndarray) else list(v) for v in among.values()])
        beside = ["%s %s" % (_name(k), _cell_text(v)) for k, v in value.items()
                  if k not in among and (isinstance(v, str) or _number(v) is not None and _number(v) != len(cells[0]))]
        found, cells, more = _choose(found, cells, columns, words)
        return found, cells, {**more, "beside": ", ".join(beside[:6])[:200], "others": [*more.get("others", ()), *(words.get("units") or {})]}
    names, cells, _ = _named([[_name(k) for k in value], list(value.values())], columns or ("name", "value"))
    return names, cells, {"digits": {names[1]: -1}, **words}     # different things below each other: each number with its own digits


def _columns_among(value):
    """The columns in the result of a measurement, ``{"n": 32, "spacing": 1.0, "area": [32 values], "row": [32 values], ...}``;
    ``None`` when it is a collection of different things."""
    sizes = {k: len(v) for k, v in value.items() if isinstance(v, list) or isinstance(v, np.ndarray) and (v.ndim == 1 or v.ndim == 2 and v.shape[1] <= 4)}
    if not sizes:
        return None
    length = max(sizes.values(), key=list(sizes.values()).count)
    columns = {k: value[k] for k, n in sizes.items() if n == length}
    counted = any(_number(value.get(k)) == length for k in ("n", "count", "num", "number"))
    others = [k for k, v in value.items() if k not in columns and k != "units" and (_is_list(v) or isinstance(v, dict))]
    enough = counted or len(columns) >= 3 or len(columns) == 2 and length >= 5
    return columns if enough and len(others) < len(columns) else None


def _is_source(value):
    """Is it a text that holds a table or names its file?"""
    return isinstance(value, os.PathLike) or isinstance(value, str) and (
        value.lstrip()[:1] in ("[", "{") or "\n" in value.strip() or os.path.splitext(value.strip())[1].lower() in COLUMN_FILES)


def _from_rows(rows, columns):
    if not rows:
        return [_name(c) for c in columns or ()], [[] for _ in columns or ()], {}
    if hasattr(rows[0], "_asdict"):
        rows = [r._asdict() for r in rows]
    elif hasattr(rows[0], "__dataclass_fields__"):
        rows = [{k: getattr(r, k) for k in r.__dataclass_fields__} for r in rows]
    if all(isinstance(r, dict) for r in rows):
        keys = list(dict.fromkeys(k for r in rows for k in r))
        names, cells = _split([_name(k) for k in keys], [[r.get(k) for r in rows] for k in keys])
        return _choose(names, cells, columns, {})
    if any(isinstance(r, dict) for r in rows):
        raise ValueError("table: some rows have names and others not; give all of them as {\"name\": value, ...}")
    if not any(_is_list(r) for r in rows):
        return _named([rows], columns, "value")
    rows = [list(r) if _is_list(r) else [r] for r in rows]
    if columns is None and len(rows) > 1 and rows[0] and all(isinstance(c, str) for c in rows[0]) and len(set(rows[0])) == len(rows[0]):
        columns, rows = rows[0], rows[1:]                        # the first row holds the names
    width = max(max(map(len, rows)), len(columns or ()))
    if any(len(r) != width for r in rows):
        rows = [r + [None] * (width - len(r)) for r in rows]
    return _named([list(c) for c in zip(*rows)], columns)


def _split(names, cells):
    """A column of points or boxes becomes one column per number, named as elsewhere: centroid-0, centroid-1."""
    out = []
    for name, column in zip(names, cells):
        if isinstance(column, np.ndarray) and column.ndim == 2 and column.dtype.kind in "iufb" and 1 <= column.shape[1] <= 8:
            out += [("%s-%d" % (name, i), column[:, i]) for i in range(column.shape[1])]
            continue
        if not isinstance(column, np.ndarray) and len(column) and _is_list(column[0]) and 2 <= len(column[0]) <= 4:
            width = len(column[0])
            if all(v is None or _is_list(v) and len(v) == width and all(_number(n) is not None for n in v) for v in column):
                out += [("%s-%d" % (name, i), [None if v is None else _number(v[i]) for v in column]) for i in range(width)]
                continue
        out.append((name, column))
    return [n for n, _c in out], [c for _n, c in out]


def _per_column(given, names, what, others=(), cells=()):
    """A dict by column name, a list in the order of the columns or one value -> {column number: value}. *others*: columns that are not shown."""
    if given is None:
        return {}
    if isinstance(given, dict) and not (what == "limits" and given and set(given) <= {"min", "max", "low", "high", "nominal", "tol"} and
                                        not set(given) & set(names)):
        result = {}
        for name, value in given.items():
            at = _find_column(name, names)
            if at is None and what != "limits" and _find_column(name, others) is not None:
                continue
            if at is None:
                raise ValueError("%s: %s" % (what, _no_column(name, names)))
            result[at] = value
        return result
    if isinstance(given, (list, tuple)) and what != "limits":
        if len(given) != len(names):
            raise ValueError("%s: %d values for %d columns; give {\"column\": value}" % (what, len(given), len(names)))
        return dict(enumerate(given))
    if what == "digits" and _number(given) is not None:
        return dict.fromkeys(range(len(names)), given)
    numbers = [i for i, c in enumerate(cells) if _column(c)[0]["type"] == "number"]
    if len(numbers) == 1 or what == "limits" and len(names) == 1:
        return {numbers[0] if numbers else 0: given}             # only one column can be meant
    raise ValueError('%s: say for which column, for example {"%s": %s}' % (what, names[numbers[-1] if numbers else 0] if names else "area", {
        "units": '"mm"', "limits": "[0, 10]"}.get(what, "2")))


def _column(values):
    """One column -> ``(head, data, codes)``: numbers as an array, or text as ``(bytes, ends)``.

    codes: per cell 1 = number, 2 = empty, 0 = as the column says; only when the cells differ.
    """
    array = values if isinstance(values, np.ndarray) else None
    if array is not None and array.dtype.kind in "iuf":
        if array.dtype == np.float16:
            array = array.astype(np.float32)
        return {"type": "number"}, array.astype(array.dtype.newbyteorder("=")), None
    if array is not None and array.dtype.kind == "b":
        return {"type": "bool"}, array, None
    if array is not None and array.dtype.kind in "mM":
        values = [None if v == "NaT" else v.replace("T", " ") for v in np.datetime_as_string(array).tolist()] if array.dtype.kind == "M" \
            else [str(v) for v in array]
    elif array is not None:
        values = array.tolist()
    kinds = {type(v) for v in values}
    if float in kinds and str in kinds:                          # pandas writes NaN where a text is missing
        values = [None if type(v) is float and v != v else v for v in values]
        kinds = {type(v) for v in values}
    missing = type(None) in kinds
    kinds.discard(type(None))
    if kinds and kinds <= {bool, np.bool_}:
        codes = np.fromiter((2 if v is None else 0 for v in values), np.uint8, len(values)) if missing else None
        return {"type": "bool"}, np.fromiter((bool(v) for v in values), np.bool_, len(values)), codes
    if kinds and all(issubclass(k, (int, float, np.number)) and k not in (bool, np.bool_) for k in kinds):
        whole = all(issubclass(k, (int, np.integer)) for k in kinds)
        numbers = [0 if v is None else v for v in values]
        if not whole or all(-2 ** 63 <= v < 2 ** 63 for v in numbers):
            codes = np.fromiter((2 if v is None else 0 for v in values), np.uint8, len(values)) if missing else None
            small = kinds <= {np.float32, np.float16}
            return {"type": "number"}, np.array(numbers, np.int64 if whole else np.float32 if small else np.float64), codes
    texts, codes = [], np.zeros(len(values), np.uint8)
    for i, v in enumerate(values):
        text = _cell_text(v)
        texts.append(text)
        if v is None or isinstance(v, str) and not v:
            codes[i] = 2
        elif not isinstance(v, str) and _number(v) is not None:
            codes[i] = 1
    parts = [t.encode("utf-8", "replace") for t in texts]
    ends = np.cumsum([len(p) for p in parts], dtype=np.int64) if parts else np.zeros(0, np.int64)
    return {"type": "text"}, (_bytes(b"".join(parts)), ends), codes if codes.any() else None


def _cell_text(value):
    if isinstance(value, str):
        return value.replace("\0", "")
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "True" if value else "False"
    number = _number(value)
    if number is not None:
        return exact_number(value if isinstance(value, np.floating) else number)
    if isinstance(value, np.ndarray) and value.size > 16:
        return "[%s %s]" % (" x ".join(map(str, value.shape)), value.dtype)
    if isinstance(value, (list, tuple, np.ndarray)):
        flat = value.tolist() if isinstance(value, np.ndarray) else list(value)
        if len(flat) <= 32 and all(_number(v) is not None for v in flat):
            return ", ".join(exact_number(_number(v)) for v in flat)
        value = flat
    if isinstance(value, dict) or isinstance(value, list):
        try:
            return json.dumps(value, ensure_ascii=False, default=str)[:2000]
        except (TypeError, ValueError):
            pass
    return str(value).replace("\0", "")[:2000]


def _numbers_of(head, data, codes, count):
    """The column as floats, NaN where there is no number."""
    if head["type"] != "text":
        numbers = data.astype(np.float64)
        return numbers if codes is None else np.where(codes == 2, np.nan, numbers)
    blob, ends = data
    raw, start = blob.tobytes(), 0
    numbers = np.full(count, np.nan)
    for i, end in enumerate(ends.tolist()):
        if codes[i] == 1:
            numbers[i] = float(raw[start:end].decode().replace("\u221e", "inf"))
        start = end
    return numbers


def _judgement(name, column):
    """States when the column holds a judgement by its name and by all of its values, else ``None``."""
    word = name.lower().strip()
    if word not in _JUDGE_NAMES and word not in _DEFECT_NAMES or not len(column):
        return None
    values = column.tolist() if isinstance(column, np.ndarray) else list(column)
    codes = {}
    for v in set(values) if all(isinstance(v, (str, bool, int, float, type(None))) for v in values) else ():
        code = {"yes": GOOD, "y": GOOD, "no": BAD, "n": BAD}.get(v.strip().lower()) if isinstance(v, str) else None
        code = state_code(v) if code is None else code
        if code is None and not isinstance(v, (bool, str)) and v in (0, 1) and set(values) <= {0, 1, None}:
            code = GOOD if v else BAD
        if code is None:
            return None
        codes[v] = code
    if not codes or not any(codes.values()):
        return None
    if word in _DEFECT_NAMES and set(values) <= {True, False, None}:
        codes = {v: {GOOD: BAD, BAD: GOOD}.get(c, c) for v, c in codes.items()}
    return np.fromiter((codes[v] for v in values), np.uint8, len(values))


def _marks(marks, names, count):
    """``marks``: one word per row, ``{row: word}``, ``{row: {column: word}}`` or ``[{"row": 3, "column": "area", "mark": "ng"}]``.

    Rows are named by the number that stands at the left of the row; the first one is 1.
    """
    rows, single = np.zeros(count, np.uint8), {}
    right = 'marks: one word per row, for example ["ok", "ng", ...], or {row number: "ng"}; the first row is 1'

    def row_number(value):
        number = int(value) if isinstance(value, str) and value.strip().isdigit() else _number(value)
        if number is None or number != int(number) or not 1 <= number <= count:
            raise ValueError("marks: there is no row %r, the rows are 1 to %d" % (value, count))
        return int(number) - 1

    def set_cell(row, column, word):
        at = _find_column(column, names)
        if at is None:
            raise ValueError("marks: " + _no_column(column, names))
        single.setdefault(at, np.zeros(count, np.uint8))[row] = _state(word, "marks")

    if isinstance(marks, dict):
        for key, word in marks.items():
            row = row_number(key)
            if isinstance(word, dict):
                for column, one in word.items():
                    set_cell(row, column, one)
            else:
                rows[row] = _state(word, "marks")
        return rows, single
    if isinstance(marks, np.ndarray):
        marks = marks.tolist()
    if not isinstance(marks, (list, tuple)):
        raise ValueError(right)
    if marks and all(isinstance(m, dict) for m in marks):
        for mark in marks:
            word = next((mark[k] for k in ("mark", "state", "result") if k in mark), "ng")
            if "row" not in mark:
                raise ValueError(right)
            if mark.get("column") is None:
                rows[row_number(mark["row"])] = _state(word, "marks")
            else:
                set_cell(row_number(mark["row"]), mark["column"], word)
        return rows, single
    if len(marks) != count:
        raise ValueError("marks: %d words for %d rows. %s" % (len(marks), count, right))
    return np.fromiter((_state(m, "marks") for m in marks), np.uint8, count), single


# -- CSV -------------------------------------------------------------------------------- #
# How a text of columns becomes a table. Every question has one place, and they are asked in this order; each can be answered by the caller instead:
#   letters (_decode, encoding=) - separator (_read_csv, delimiter=) - where the table begins (_instrument, header=) - which records are rows
#   (_csv_rows, _footer, skip_footer=) - names or data in the first one (_is_head, header=) - decimal sign (_decimal_sign, decimal=) - types (_typed).
# What was found stands in words["read"]; a guess that could have come out otherwise stands in words["doubts"], too.
READING = ("encoding", "delimiter", "decimal", "header", "skip_footer")
_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_ZEROS = re.compile(r"[+-]?0\d+")                                # 007 is a name, not seven; 00.200 is a number
_GROUPS = {".": re.compile(r"[+-]?[1-9]\d{0,2}(?:[,\u00a0\u202f]\d{3})+(?:\.\d*)?"), ",": re.compile(r"[+-]?[1-9]\d{0,2}(?:[.\u00a0\u202f]\d{3})+(?:,\d*)?")}
_COMMA = re.compile(r"[+-]?(?:\d+,\d*|,\d+)(?:[eE][+-]?\d+)?")
_DIRECTIVE = re.compile(r'"?sep=(.)"?\s*', re.I)                 # what Excel understands in the first line
#: The columns of the files that ``Plot.csv`` writes: one of these sets is in every one of them.
_OWN_COLUMNS = ({"lcl", "cl", "ucl"}, {"xbar_lcl", "xbar_ucl"}, {"lcl", "ucl", "ewma"}, {"c_plus", "c_minus"}, {"from", "to"}, {"q1", "q3"}, {"sd", "error"}, {"cumulative_percent"})


def _nth(i):
    """The name of a column that has none; a bare number would look like a value."""
    return "column %d" % (i + 1)


#: The last line of some instruments, also with empty cells behind it.
_THE_END = re.compile(r"\W*(?:eof|end(?: of \w+)?|(?:データ|測定|計測|記録|検査)?の?(?:終了|終わり)|以上)\W*", re.I)
#: The same with what has ended: ``Export complete``, ``測定完了``, ``Messung beendet``.
_IS_DONE = re.compile(r"\W*(?:\w+ ){0,3}(?:complete|completed|finished|done|ended|beendet|abgeschlossen|terminée?|finie?)\W*|\w{0,12}?(?:完了|終了|完成|结束|結束|완료|종료)\W*", re.I)
#: Words before the number of the rows in a last line. Only together with that very number.
_COUNTS = frozenset(("計", "合計", "総計", "件数", "点数", "総数", "個数", "データ数", "測定数", "n", "count", "total", "totalcount", "samples", "rows", "records", "anzahl", "gesamt",
                     "nombre", "总数", "合计", "總數", "合計數", "개수", "합계"))
_GUARDED = re.compile(r"'['=+\-@\t]")


def reading_words(encoding=None, delimiter=None, decimal=None, header=None, skip_footer=None):
    """The words of the caller about how a file is to be read, checked: ``{name: value}`` of those that were given."""
    out = {}
    if encoding not in (None, ""):
        import codecs
        try:
            out["encoding"] = codecs.lookup(str(encoding)).name
        except LookupError:
            raise ValueError("encoding %r is not known; for example utf-8, cp932 (Japanese Windows), cp1252 (Western Windows), utf-16" % (encoding,)) from None
    if delimiter not in (None, ""):
        out["delimiter"] = {"tab": "\t", "\\t": "\t", "space": " ", "comma": ",", "semicolon": ";"}.get(str(delimiter).lower(), str(delimiter))
        if len(out["delimiter"]) != 1 or out["delimiter"] in "\"\r\n":
            raise ValueError("delimiter is one character such as \",\" or \";\", or \"tab\" or \"space\", got %r" % (delimiter,))
    if decimal not in (None, ""):
        if decimal not in (".", ","):
            raise ValueError("decimal is \".\" or \",\", got %r" % (decimal,))
        out["decimal"] = decimal
    if isinstance(header, str):
        header = False if header.strip().lower() in ("false", "no", "none") else int(header) if header.strip().isdigit() else header
    if header is not None:
        if header is not False and (isinstance(header, (bool, str)) or not isinstance(header, (int, np.integer)) or header < 1):
            raise ValueError("header is the number of the line with the names, counted from 1, or False when there is none; got %r" % (header,))
        out["header"] = header if header is False else int(header)
    if isinstance(skip_footer, str) and skip_footer.strip().isdigit():
        skip_footer = int(skip_footer)
    if skip_footer is not None:
        if isinstance(skip_footer, (bool, str)) or not isinstance(skip_footer, (int, np.integer)) or skip_footer < 0:
            raise ValueError("skip_footer is how many of the last lines are no rows, got %r" % (skip_footer,))
        out["skip_footer"] = int(skip_footer)
    return out


def _keep_byte(error):
    """A byte that has no letter in cp1252 stays a character of its own: two names never become one."""
    if not isinstance(error, UnicodeDecodeError):
        raise error
    return error.object[error.start:error.end].decode("latin-1"), error.end


def _decode(data, encoding=None):
    """``(text, encoding, doubt)``. UTF-16 with its mark, UTF-8, the Japanese and then the Western letters of Windows. A *doubt* is a note for the
    reader: the bytes fit two encodings, or none."""
    import codecs
    if encoding:
        try:
            return data.decode(encoding).lstrip("\ufeff"), encoding, None
        except UnicodeError as exc:
            raise ValueError("the file is not written in %s (%s)" % (encoding, exc)) from None
    for code in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8", "cp932", "cp1252"):
        try:
            text = data.decode(code).lstrip("\ufeff")
        except UnicodeDecodeError:
            continue
        if code == "cp932":
            try:
                data.decode("cp1252")
                return text, code, ("the letters fit two encodings: %s, %s", "cp932", "cp1252")
            except UnicodeDecodeError:
                pass
        return text, code, None
    codecs.register_error("fullseye.keep", _keep_byte)
    return data.decode("cp1252", "fullseye.keep"), "cp1252", ("some letters fit no encoding: %s", "cp1252")


def _unguard(cells):
    """``fullseye.plot(...).csv()`` writes a ``'`` before a text that a spreadsheet would run as a formula. Taken off only where the whole
    column is written so: then two texts stay two."""
    marked = [c.startswith("'") for c in cells]
    if not any(marked) or any(not _GUARDED.match(c) if m else c[:1] in tuple("=+-@\t") for m, c in zip(marked, cells)):
        return cells, False
    return [c[1:] if m else c for m, c in zip(marked, cells)], True


def _is_ours(names, body, text, bom):
    """Was this file written by ``Plot.csv``? Its first column counts from 1, its lines end without a carriage return, and it has the columns of
    a kind of chart or the mark of UTF-8 that ``save`` puts in front."""
    return (names[0] == "number" and "\r\n" not in text and (bom or any(own <= set(names) for own in _OWN_COLUMNS))
            and all(r and r[0] == str(i) for i, r in enumerate(body, 1)))


def _csv_rows(pieces, separator):
    """The records of the part of a CSV text that is the table: ``(rows, their lines from 1, units, notes, skipped)``.

    Below the first record a line is a note only when it begins with a ``#`` that does not stand in quotation marks, and it is a line of
    ``fullseye.table_write_csv`` (``# units:``, then ``# key: ...``) or has fewer cells than there are names. ``skipped`` has each other line."""
    skipped, units, notes = [], None, False
    limit = csv.field_size_limit(10_000_000)
    try:
        reader = csv.reader(pieces, delimiter=separator)
        head = next((r for r in reader if r), None)
        if head is None:
            return [], [], None, False, []
        at = reader.line_num
        rows, places = [head], [at]
        while at < len(pieces) and pieces[at].startswith("#"):
            line = pieces[at].strip()
            cells = next(csv.reader([line], delimiter=separator))
            if at == places[0] and cells[0].strip() == "# units:":
                units = {n.strip(): u.strip() for n, u in zip(head, cells[1:]) if u.strip()}
            elif not (units is not None and re.match(r"#[^:\"%s]+:" % re.escape(separator), line)
                      or len(cells) < len(head) or len(head) == 1 and line[1:2] in ("", " ")):
                break
            skipped.append((at + 1, line, "note"))
            at += 1
            notes = True
        blank, before = [], 0
        reader = csv.reader(pieces[at:], delimiter=separator)
        for r in reader:
            if r:
                rows.append(r)
                places.append(at + before + 1)
                skipped += [(n, "", "blank") for n in blank]
                blank = []
            else:
                blank.append(at + reader.line_num)
            before = reader.line_num
        return rows, places, units, notes, skipped
    except csv.Error as exc:
        raise ValueError("the table cannot be read: %s" % exc) from None
    finally:
        csv.field_size_limit(limit)


def _head_key(cell):
    """The name of a column as it stands in the file; only the blanks around it are no part of it."""
    return cell.strip()


def _looks_a_number(text):
    """With a point or a comma, with groups of three or without."""
    return bool(_NUMBER.fullmatch(text) or _COMMA.fullmatch(text) or _GROUPS["."].fullmatch(text) or _GROUPS[","].fullmatch(text))


def _is_moment(text):
    return bool(_TIME.fullmatch(text) or _CLOCK.fullmatch(text))


def _is_head(row, body):
    """Does the first record hold the names of the columns? Without a number in it: yes. ``Part,2025,2026`` has numbers, too, and the whole record
    decides against the ones below: a word above cells that all have digits; years; or whole numbers in even steps above numbers with decimals."""
    row, body = [c.strip() for c in row], [[c.strip() for c in r] for r in body[:20]]
    numbers = [i for i, c in enumerate(row) if _looks_a_number(c)]
    if not numbers:                                              # words; a time above times is data whose number is missing
        return not any(_is_moment(c) and any(i < len(r) and _is_moment(r[i]) for r in body) for i, c in enumerate(row))
    if len(body) < 2 or len({row[i] for i in numbers}) < len(numbers):
        return False
    below = lambda i: [r[i] for r in body if i < len(r) and r[i]]   # noqa: E731
    shape = lambda t: re.sub(r"\d+", "0", t)   # noqa: E731
    others = [i for i, c in enumerate(row) if i not in numbers and c.lower() not in _NO_VALUE]
    if any(shape(row[i]) in map(shape, below(i)) and re.search(r"\d", row[i]) for i in others):
        return False                                             # Part 01 above Part 02: one of them
    if any(not re.search(r"\d", row[i]) and len(below(i)) > 1 and all(re.search(r"\d", c) for c in below(i)) for i in others):
        return True
    if not all(row[i].isdigit() for i in numbers):
        return False
    steps = {int(row[b]) - int(row[a]) for a, b in zip(numbers, numbers[1:])}
    under = [c for i in numbers for c in below(i)]
    if all(1900 <= int(row[i]) <= 2100 for i in numbers) and len(steps) <= 1 and not any(c.isdigit() and 1900 <= int(c) <= 2100 for c in under):
        return bool(under)
    return len(numbers) > 1 and len(steps) == 1 and len(numbers) < len(row) and bool(under) and not any(c.isdigit() for c in under)


def _footer(body, width):
    """Is the last record of *body* no row but a remark: ``End of data``, ``Export complete,,`` or ``Total,5000,`` with the number of the rows?
    Its form decides against the rows above, not its words alone: ``End,`` below ``Bore 24,10.2`` is a part with a missing value. ``"maybe"``: it
    looks like a remark, but a name may stand there; the row stays and a note says so."""
    last = [c.strip() for c in body[-1]]
    filled = [i for i, c in enumerate(last) if c]
    if not filled or filled[0] or len(filled) > 2 or _looks_a_number(last[0]) or _is_moment(last[0]):
        return False
    above = body[max(0, len(body) - 200):-1]
    firsts = [r[0].strip() for r in above if r[0].strip()]
    counted = sum(_looks_a_number(c) or _is_moment(c) for c in firsts) >= max(1, 0.5 * len(firsts), len(firsts) - 3)      # numbers or times in the first column
    if len(filled) == 1:
        if not any(c.strip() for r in above[-5:] for c in r[1:]):
            return False
        ends = bool(_THE_END.fullmatch(last[0]) or _IS_DONE.fullmatch(last[0]))
        if len(last) > width or len(last) == 1 and (ends or counted) or ends and counted:
            return True
        times = sum(map(_is_moment, firsts)) >= max(1, len(firsts) - 1) and not any(c.isdigit() for c in last[0])       # no time: no name either
        return times or ("maybe" if ends or counted else False)
    at = filled[1]
    if last[at] != str(len(body) - 1) or "".join(re.split(r"[\s:：.=-]+", last[0])).casefold() not in _COUNTS:
        return False
    try:                                                         # a sum that happens to be the number of the rows counts as every other sum
        return sum(float(r[at]) for r in body[:-1] if at < len(r) and r[at].strip()) != len(body) - 1
    except ValueError:
        return True


def _decimal_sign(cells, separator):
    """``(sign, points too, doubt)`` for the whole table. A comma counts as the decimal sign when a cell shows it (``20,5``) and none shows the
    opposite. *points too*: 1.5 is a number beside 20,5. The *doubt* is a cell such as ``1,234`` that could be read either way."""
    commas = [c for c in (c.strip() for column in cells for c in column if "," in c) if _looks_a_number(c)]
    if not commas:
        return ".", True, None
    points = any(_NUMBER.fullmatch(c) and not _GROUPS[","].fullmatch(c) for c in (c.strip() for column in cells for c in column if "." in c))
    grouped = any(_GROUPS["."].fullmatch(c) and ("." in c or c.count(",") > 1) for c in commas)
    sure = any(not _GROUPS["."].fullmatch(c) for c in commas)
    if grouped or points and separator != ";":
        return ".", True, None
    if sure or separator == ";":
        doubt = next((c for c in (c.strip() for column in cells for c in column if "." in c) if _GROUPS[","].fullmatch(c) and "," not in c), None)
        return ",", points, commas[0] if separator == "," else None if points else doubt
    return ("." if separator == "," else ","), True, commas[0]


def _read_csv(text, separator=None, decimal=None, header=None, skip_footer=None, bom=False):
    """A CSV text -> ``(names, columns, words)``. Lines with ``#`` before the table are notes; ``# units: ...`` is understood.

    ``words["skipped"]`` has every line that became no row, as ``(line, text, why)``: note, above, units, blank, repeated, footer. ``words["read"]``
    says how the text was read, ``words["doubts"]`` which guess could be wrong. *header*, *skip_footer*: see :func:`reading_words`."""
    words, pieces, start, skipped, doubts, notes = {}, io.StringIO(text, newline="").readlines(), 0, [], [], []
    if skip_footer:
        filled = [i for i, line in enumerate(pieces) if line.strip()]
        if len(filled) <= skip_footer:
            raise ValueError("skip_footer=%d leaves nothing of %d lines" % (skip_footer, len(filled)))
        skipped += [(i + 1, pieces[i].strip(), "footer") for i in filled[-skip_footer:]]
        pieces = pieces[:filled[-skip_footer]]
    if header and (header > len(pieces) or not pieces[header - 1].strip()):
        raise ValueError("header=%d: there is no such line, or it is empty" % header)
    fresh = True
    while start < (header - 1 if header else len(pieces)):
        line = pieces[start].strip()
        directive = _DIRECTIVE.fullmatch(pieces[start].rstrip("\r\n")) if fresh else None
        if directive:
            separator = separator or directive.group(1)
            skipped.append((start + 1, line, "note"))
        elif line.startswith("#"):
            notes.append(line.lstrip("#").strip())
            if notes[-1]:
                skipped.append((start + 1, line, "note"))
        elif line and not header:
            break
        elif line:
            skipped.append((start + 1, line, "above"))
        fresh = fresh and not line
        start += 1
    found = _instrument([line.rstrip("\r\n") for line in pieces[start:start + 300]], separator) if header is None else None
    named, unit_row = None if header is None else bool(header), False
    if found is not None:
        separator, top, named, unit_row = found
        about = [" ".join(c for c in _line_cells(line, separator) if c) for line in pieces[start:start + top]]
        words["beside"] = ", ".join(filter(None, about))[:200]
        skipped += [(start + i + 1, line.strip(), "above") for i, line in enumerate(pieces[start:start + top]) if line.strip()]
        start += top
    if separator is None:
        lines = [line.rstrip("\r\n") for line in pieces[start:start + 40]]
        sample = lines[0] if lines else ""
        bare = re.sub(r'"(?:[^"]|"")*(?:"|$)', "", sample)       # a separator inside quotation marks separates nothing
        if len(lines) > 1 and "|" in sample and _TABLE_LINE.match(lines[1]):
            rows = [[plain_text(c) if c else "" for c in _cells(line.rstrip("\r\n"))] for i, line in enumerate(pieces[start:]) if i != 1 and "|" in line]
            names, rows = rows[0], rows[1:]                      # a table in Markdown
            width = len(names)
            return names, [_typed([r[i] if i < len(r) else "" for r in rows], decimal or ".") for i in range(width)], {}
        separator = max("\t;,|", key=lambda c: (bare.count(c), c == ","))
        if not bare.count(separator):
            separator = " " if bare == sample and _in_columns(lines) else ","
    if separator == " ":
        places = [i for i, line in enumerate(pieces[start:]) if line.strip() and not line.lstrip().startswith("#")]
        rows, units = [pieces[start + i].split() for i in places], None
        skipped += [(start + i + 1, line.strip(), "note") for i, line in enumerate(pieces[start:]) if line.lstrip().startswith("#") and line.strip("# \r\n")]
        places, noted = [i + 1 for i in places], False
        if len(rows) > 1 and len(rows[0]) == len(rows[1]) - 1 and _times([" ".join(rows[1][:2])]) is not None:   # "time value" above "2026-12-25 04:00 20.1"
            rows = rows[:1] + [[" ".join(r[:2]), *r[2:]] for r in rows[1:]]
    else:
        rows, places, units, noted, more = _csv_rows(pieces[start:], separator)
        skipped += [(start + i, line, why) for i, line, why in more]
    if units:
        words["units"] = units
    if not rows:
        return [], [], {}
    places = [start + n for n in places]
    if named is None:
        named = noted or _is_head(rows[0], rows[1:21])
    if named:
        if header is None and not noted and any(_looks_a_number(c.strip()) for c in rows[0]):
            doubts.append(("line %s is taken for names: %s", str(places[0]), ", ".join(c.strip() for c in rows[0] if _looks_a_number(c.strip()))[:40]))
        names, body, head_at, places = [_head_key(c) or (_nth(i) if found is not None else "") for i, c in enumerate(rows[0])], rows[1:], places[0], places[1:]
        if header and body and _is_unit_row(body[0], body[1:]):
            unit_row = True
        over = []
        if unit_row:
            words["units"] = {n: re.sub(r"^[\[(](.*)[\])]$", r"\1", u.strip()) for n, u in zip(names, body[0])
                              if u.strip() and u.strip().lower() not in ("no", "no.") and u.strip().lower() not in n.lower().replace("&", " ").split()}
            skipped.append((places.pop(0), separator.join(body[0]), "units"))
            over = body[0]
            body = body[1:]
        again = [i for i, r in enumerate(body) if r[0] == rows[0][0] and r == rows[0] or over and r == over] if len(rows[0]) > 1 else []
        if again:                                                # the names once more, where a second run was added to the file
            skipped += [(places[i], separator.join(body[i]), "repeated") for i in again]
            left = set(again)
            body, places = [r for i, r in enumerate(body) if i not in left], [p for i, p in enumerate(places) if i not in left]
    else:
        names, body, head_at = [_nth(i) for i in range(len(rows[0]))], rows, False
        said = notes[-1].split() if notes and separator == " " else [c.strip() for c in notes[-1].split(separator)] if notes else []
        if len(said) == len(names) and not any(_looks_a_number(c) for c in said) and found is None:
            names = [_head_key(c) for c in said]                 # numpy.savetxt writes them after a #
    last, wide = [], max(len(names), len(body[0]) if body else 0)
    kind = None
    while skip_footer is None and len(body) > 2 and wide > 1 and (kind := _footer(body, wide)) is True:
        last.insert(0, " ".join(c.strip() for c in body[-1] if c.strip()))
        skipped.append((places.pop(), separator.join(body.pop()).rstrip(separator + " "), "footer"))
    if kind == "maybe" and skip_footer is None:
        doubts.append(("the last line %s stays a row without a value", " ".join(c.strip() for c in body[-1] if c.strip())[:80]))
    if last:
        words["beside"] = words.get("beside") or ", ".join(last)[:200]
    width = max([len(names)] + [len(r) for r in body])
    names += [_nth(i) for i in range(len(names), width)]
    if any(len(r) != width for r in body):
        body = [r + [""] * (width - len(r)) for r in body]
    columns = [(list(c), False) for c in zip(*body)]
    if named and body and separator == "," and _is_ours(names, body, text, bom):
        names, columns = _unguard(names)[0], [_unguard(c) for c, _ in columns]
        if any(marked for _c, marked in columns):
            words["unguarded"] = [n for n, (_c, marked) in zip(names, columns) if marked]
    points = decimal is None
    if decimal is None:
        decimal, points, doubt = _decimal_sign([c for c, _ in columns], separator)
        if doubt:
            doubts.append(("%s is read with %s as the decimal sign", doubt, decimal))
    cells = [_typed(c, decimal, points) for c, _marked in columns] if body else [[] for _ in names]
    while len(names) > 1 and names[-1] in ("", _nth(len(names) - 1)) and body and not any(isinstance(v, (int, float)) or v and v.strip() for v in cells[-1]):
        names, cells = names[:-1], cells[:-1]                    # every line ends with the separator
    missing = {}
    for name, column in zip(names, cells):
        if any(isinstance(v, (int, float)) for v in column):
            for v in column:
                if isinstance(v, str):
                    missing.setdefault(name, {}).setdefault(v, 0)
                    missing[name][v] += 1
    for note in notes:
        key, _, rest = note.partition(":")
        if key.strip().lower() == "units" and rest.strip():
            parts = next(csv.reader([rest.strip()], delimiter=separator))
            pairs = [p.partition("=") for p in parts]
            if all(p[1] for p in pairs):
                words["units"] = {p[0].strip(): p[2].strip() for p in pairs if p[0].strip() in names}
            elif len(parts) == len(names):
                words["units"] = {n: u.strip() for n, u in zip(names, parts) if u.strip()}
    words["read"] = {"delimiter": separator, "decimal": decimal, "header": head_at}
    for key, found in (("skipped", sorted(skipped)), ("missing", missing), ("doubts", doubts)):
        if found:
            words[key] = found
    return names, cells, {k: v for k, v in words.items() if v}


def reading_facts(words):
    """How the file was read, as one small dict for the facts of a chart and the table window; nothing that was left out is left unsaid."""
    if not words.get("read"):
        return None
    skipped = words.get("skipped", ())
    out = {**words["read"], "skipped": ["%d: %s (%s)" % (n, " ".join(t.split())[:80], why) for n, t, why in skipped[:20]]}
    if len(skipped) > 20:
        out["skipped"].append("... (%d)" % len(skipped))
    if words.get("missing"):
        out["missing"] = {name[:80]: found for name, found in words["missing"].items()}
    return out


def reading_notes(words):
    """The guesses that could have come out otherwise, as ``(key, texts ...)`` of ``fullseye_plot_words``: the letters, the lines that are no rows
    (without the notes of the file and its units), the decimal sign, the names."""
    doubts = words.get("doubts", [])
    letters = [d for d in doubts if "encoding" in d[0]]
    lines = ["%d: %s" % (n, " ".join(t.split())[:40] or "–") for n, t, why in words.get("skipped", ()) if why not in ("note", "units")]
    left = [("lines of the file that are no rows: %s", "; ".join(lines[:3]) + (" … (%d)" % len(lines) if len(lines) > 3 else ""))] if lines else []
    return letters + left + [d for d in doubts if d not in letters]


_ATOM = re.compile(r"(?:[yzafpnu\u00b5\u03bcmcdhkMGT]?(?:s|V|A|W|Hz|m|g|N|Pa|bar|J|K|C|F|H|T|Wb|lm|lx|cd|mol|l|L|\u03a9|\u2126|Ohm|ohm|rad|Wh|VA|var|eV|px|B|dB|Nm)"
                   r"|\u00b0[CF]?|\u2103|deg[CF]?|%|\u2030|pp[mb]|rpm|r?/?min|h|hr|hour|sec|day|psi|in|inch|ft|counts?|cts|pulses?|pH|G|unit|NO\.?|1|-)")
_EXPONENT = re.compile(r"[\u00b2\u00b3\u207b\u00b9]+$|\^?-?\d$")


def _is_unit(text):
    """Is this a unit: mm, m/s^2, [V], degC, l/min, yyyy/mm/dd?"""
    text = re.sub(r"^[\[(](.*)[\])]$", r"\1", text.strip())
    parts = [p for p in re.split(r"[/\u00b7*.\s]", text) if p]
    return bool(parts) and len(text) <= 24 and (all(_ATOM.fullmatch(_EXPONENT.sub("", p) or p) for p in parts) or re.fullmatch(r"[-/.: yYmMdDhHsS]+", text) is not None)


def _is_unit_row(row, below):
    """The line of the units below names that the caller has pointed at: units above numbers, nothing above words."""
    row = [c.strip() for c in row]
    numeric = [i for i in range(len(row)) if any(i < len(r) and (_looks_a_number(r[i].strip()) or _is_moment(r[i].strip())) for r in below[:20])]
    units = [row[i] for i in numeric if row[i]]
    return bool(units) and sum(map(_is_unit, units)) >= 0.6 * len(units) and all(c in ("", "-") for i, c in enumerate(row) if i not in numeric)


def _line_cells(line, separator):
    if separator == " ":
        return line.split()
    return [c.strip() for c in next(csv.reader([line], delimiter=separator), [])] if line.strip(separator + " \r\n") else []


#: What stands in a column of numbers where there is none.
_NO_VALUE = frozenset(("", "nan", "n/a", "na", "#n/a", "none", "null", "-", "--", "---", "----", "*", "inf", "+inf", "-inf", "over", "+over", "-over", "overflow", "underflow",
                       "ol", "o.l.", "burnout", "burn out", "invalid", "error", "err", "#div/0!", "#value!", "#num!", "missing", "no data"))


def _is_no_value(text):
    """Is it a word that stands where a number is missing (``#N/A``, ``OVER``), or nothing?"""
    return text.strip().lower() in _NO_VALUE


def _instrument(lines, separator=None):
    """A file as loggers and measuring instruments write it: lines about the device, the names, often the units, then numbers.

    ``(separator, line where the table begins, has it names, has it units)``; ``None`` for a plain table. Empty lines count as none here: a pause
    between two runs begins no new table.
    """
    if len(lines) > 1 and lines[1].startswith("# units:"):
        return None                                              # fullseye.table_write_csv: the names stand above this line
    last = [line for line in lines if line.strip()][-20:]
    if len(last) < 2 or any('"' in line and line.count('"') % 2 for line in last):
        return None
    for c in (separator,) if separator else ("\t", ";", "|", ",", " "):
        filled = [(i, r) for i, r in enumerate(_line_cells(line, c) for line in lines) if r]
        at, rows = [i for i, _ in filled], [r for _, r in filled]
        sizes = [len(r) for r in rows[-20:]]
        width = max(sizes, key=lambda n: (sizes.count(n), n)) if sizes else 0
        if width < 2:
            continue
        known, numeric = [r for r in rows[-20:] if len(r) == width][-8:], []
        is_number = lambda t: _looks_a_number(t) or _is_moment(t)   # noqa: E731
        for i in range(width):
            here = [is_number(r[i]) for r in known if r[i].lower() not in _NO_VALUE]
            if any(here) and 2 * sum(here) >= len(here):
                numeric.append(i)
        if not numeric or c == " " and len(numeric) < width:
            continue

        def is_data(row):
            return len(row) == width and any(map(is_number, row)) and 2 * sum(is_number(row[i]) or row[i].lower() in _NO_VALUE for i in numeric) >= len(numeric)   # noqa: B023

        def is_names(row):
            return max(2, width - 1) <= len(row) <= width + 1 and all(row[i].lower() not in _NO_VALUE - {"-"} and not is_number(row[i]) for i in numeric if i < len(row))   # noqa: B023
        top = len(rows)
        while top and not is_data(rows[top - 1]) and len(rows) - top < 10:
            top -= 1                                             # "End of data" and what else stands below
        if not top or not is_data(rows[top - 1]):
            continue
        while top:
            gaps = top                                           # rows without any value: a sensor was off
            while gaps and len(rows[gaps - 1]) == width and all(rows[gaps - 1][i].lower() in _NO_VALUE for i in numeric):
                gaps -= 1
            above = gaps if gaps < top or is_data(rows[top - 1]) or is_names(rows[top - 1]) else top - 1          # one line of another form ends nothing
            if is_data(rows[top - 1]):
                top -= 1
            elif 0 < above < top and is_data(rows[above - 1]):
                top = above
            else:
                break
        if gaps and (is_names(rows[gaps - 1]) or gaps > 1 and is_names(rows[gaps - 2]) and any(map(_is_unit, filter(None, rows[gaps - 1])))):
            top = gaps                                           # the first rows have no value yet
        if top == 0:
            return None
        if not (len(rows[top - 1]) == width and is_names(rows[top - 1])) and _is_head(rows[top], rows[top + 1:top + 21]):
            return c, at[top], True, False
        names_at, units_at = top - 1 if is_names(rows[top - 1]) else None, None
        units = [t for t in rows[top - 1] if t]
        if top > 1 and is_names(rows[top - 2]) and len(rows[top - 1]) <= width + 1 and units and not any(map(is_number, units)) and \
                sum(map(_is_unit, units)) >= 0.6 * len(units):
            names_at, units_at = top - 2, top - 1
        if names_at == 0 and (units_at is None or any(t not in ("", "-") for i, t in enumerate(rows[units_at]) if i not in numeric)):
            return None
        above = rows[:top if names_at is None else names_at]
        close = above and at[len(above)] - at[len(above) - 1] == 1
        if any(len(r) >= width for r in above) and (names_at is None or close and len(numeric) < width):
            return None                                          # a table whose first lines have no numbers
        if names_at is None:
            return c, at[top], False, False
        first = rows.index(rows[names_at])                       # the same names further up: two runs in one file
        between = [r for r in rows[first:names_at] if r not in (rows[names_at], rows[units_at] if units_at else None)]
        return c, at[first if all(map(is_data, between)) else names_at], True, units_at is not None
    return None


def _in_columns(lines):
    """Do blanks separate columns here? Every line has as many words as the others (the first may have one less), and there are numbers."""
    rows = [line.split() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    if not rows or len(rows[-1]) < 2:
        return False
    body = rows[1:] or rows
    return len({len(r) for r in body}) == 1 and len(rows[0]) in (len(body[0]), len(body[0]) - 1) and any(_NUMBER.fullmatch(c) for c in body[0])


_DAY = r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})|(\d{1,2})([-/.])(\d{1,2})[-/.](\d{4})|(\d{4})(\d{2})(\d{2})(?=[T_ -]\d)"
_HOUR = r"(\d{1,3}):?(\d{2})(?::?(\d{2})(?:[.,](\d{1,9}))?)?\s*([AaPp][Mm])?\s*(Z|UTC|[+-]\d{2}:?\d{2})?"
_TIME = re.compile(r"(?:%s)(?:[T_ ,-]+%s)?" % (_DAY, _HOUR))
_CLOCK = re.compile(r"(\d{1,3}):(\d{2})(?::(\d{2})(?:[.,](\d{1,9}))?)?\s*([AaPp][Mm])?")


def _times(values):
    """``(seconds, "date" or "clock", how many could not be read)`` when these are dates or times of day, else ``None``.

    Seconds count from 1970, or from midnight for a time of day, as the clock of the file says it: a time zone moves nothing unless
    the values have different ones. 11/12/2026 can be two days: such a column is read only when another value shows which one.
    """
    import datetime
    if isinstance(values, np.ndarray) and values.dtype.kind == "M":
        seconds = values.astype("datetime64[us]").astype(np.int64) / 1e6
        return np.where(np.isnat(values), np.nan, seconds), "date", 0
    values = list(values)
    found = [None if v is None or v == "" or v != v else v if isinstance(v, (str, datetime.date, datetime.time)) else False for v in values]
    filled = [v for v in found if v is not None]
    if not filled or not isinstance(filled[0], (str, datetime.date, datetime.time)) or any(v is False for v in filled):
        return None
    if isinstance(filled[0], str) and not any(_TIME.fullmatch(v.strip()) or _CLOCK.fullmatch(v.strip()) for v in filled[:20]):
        return None
    parts, bad = [], 0
    for v in found:
        if isinstance(v, datetime.time):
            parts.append((None, v.hour, v.minute, v.second + v.microsecond / 1e6, None))
        elif isinstance(v, datetime.date):
            at = v if isinstance(v, datetime.datetime) else datetime.datetime(v.year, v.month, v.day)
            zone = at.utcoffset()
            parts.append(((at.year, at.month, at.day), at.hour, at.minute, at.second + at.microsecond / 1e6, None if zone is None else zone.total_seconds()))
        else:
            one = _time_parts(v.strip()) if v is not None else None
            bad += v is not None and one is None
            parts.append(one)
    good = [p for p in parts if p]
    if not good or bad > 0.1 * len(filled) or len({p[0] is None for p in good}) > 1:
        return None
    unsure = [p[0] for p in good if p[0] and p[0][0] == "?"]      # ("?", first, second, year)
    if unsure:
        first, second = max(p[1] for p in unsure), max(p[2] for p in unsure)
        if (first > 12) == (second > 12):
            return None
        place = (2, 1) if first > 12 else (1, 2)
        parts = [p and ((p[0][3], p[0][place[0]], p[0][place[1]]) if p[0][0] == "?" else p[0], *p[1:]) for p in parts]
    zones = {p[4] for p in good}
    seconds = np.full(len(parts), np.nan)
    for i, p in enumerate(parts):
        if p is None:
            continue
        day, hour, minute, second, zone = p
        try:
            days = datetime.date(*day).toordinal() - 719163 if day else 0
        except ValueError:
            return None
        seconds[i] = days * 86400 + hour * 3600 + minute * 60 + second - (zone or 0) * (len(zones) > 1)
    return seconds, "clock" if good[0][0] is None else "date", bad


def _time_parts(text):
    m = _TIME.fullmatch(text)
    if m:
        g = m.groups()
        day = tuple(map(int, g[:3])) if g[0] else tuple(map(int, g[7:10])) if g[7] else \
            (int(g[6]), int(g[5]), int(g[3])) if g[4] == "." else ("?", int(g[3]), int(g[5]), int(g[6]))
        g = g[10:]
    else:
        m = _CLOCK.fullmatch(text)
        if not m:
            return None
        day, g = None, (*m.groups(), None)
    hour, minute, second = int(g[0] or 0), int(g[1] or 0), int(g[2] or 0) + float("0." + (g[3] or "0"))
    if g[4]:
        hour = hour % 12 + 12 * (g[4].lower() == "pm")
    if minute > 59 or second >= 61 or day and hour > 24:
        return None
    zone = None if g[5] is None else 0.0 if g[5] in ("Z", "UTC") else (1 if g[5][0] == "+" else -1) * (int(g[5][1:3]) * 3600 + int(g[5][-2:]) * 60)
    return day, hour, minute, second, zone


class _Cells(list):
    """A column that was read from a text; ``texts`` are its cells as they stand there ("1.0" and "1" are two names)."""

    texts = ()


def _typed(cells, decimal=".", points=True):
    out = _Cells(_typed_cells(cells, decimal, points))
    out.texts = list(cells)
    return out


def _as_number(text, decimal, points):
    """The cell as Python writes the number, or ``None``: ``1.234,5`` and ``20,5`` with a decimal comma, ``1,234.5`` with a point."""
    if decimal == "," and _GROUPS[","].fullmatch(text) and (not points or "," in text or text.count(".") != 1):
        return re.sub("[.\u00a0\u202f]", "", text).replace(",", ".")
    plain = text.replace(",", ".") if decimal == "," and "." not in text else text
    if _NUMBER.fullmatch(plain):
        return plain
    return re.sub("[,\u00a0\u202f]", "", text) if decimal == "." and _GROUPS["."].fullmatch(text) else None


def _typed_cells(cells, decimal=".", points=True):
    """Cells of a text file: numbers when every one that is not empty is a number or a word for none (``#N/A``, ``OVER``), which stays."""
    texts = [c.strip() for c in cells]
    if any(_ZEROS.fullmatch(t) for t in texts):
        return cells
    numbers = [t if t.lower() in ("nan", "inf", "-inf") else _as_number(t, decimal, points) if t else None for t in texts]
    words = {t for t, n in zip(texts, numbers) if t and n is None}
    filled = [n for n in numbers if n is not None]
    if not filled or any(t.lower() not in _NO_VALUE for t in words):
        return cells
    whole = all(n.lstrip("+-").isdigit() and len(n) < 19 for n in filled)
    if words:
        return [t or None if n is None else int(n) if n.lstrip("+-").isdigit() and len(n) < 19 else float(n) for t, n in zip(texts, numbers)]
    return [None if n is None else int(n) if whole else float(n) for n in numbers]


class Table:
    """A table that has arrived in the viewer: exact and shown texts of its cells, order, marks. No Qt."""

    def __init__(self, item):
        arrays = item["arrays"]
        head = json.loads(arrays[0].tobytes().decode("utf-8"))
        self.rows, self.columns, self.item = head["rows"], head["columns"], item
        self.names = [c["name"] for c in self.columns]
        self.states = arrays[head["states"]] if "states" in head else None
        self.result = bool(head.get("result")) and self.states is not None
        self._data = [arrays[c["data"]] if "data" in c else None for c in self.columns]
        self._codes = [arrays[c["codes"]] if "codes" in c else None for c in self.columns]
        self._marks = [arrays[c["marks"]] if "marks" in c else None for c in self.columns]
        self._ends = [arrays[c["ends"]] if "ends" in c else None for c in self.columns]
        self._blob = [arrays[c["blob"]].tobytes() if "blob" in c else b"" for c in self.columns]
        whole = [a for a in (self.states, *self._data, *self._codes, *self._marks, *self._ends) if a is not None]
        if (type(self.rows) is not int or self.rows < 0 or self.rows and any(a.shape != (self.rows,) for a in whole)
                or self.rows and any(e is not None and (e.dtype.kind not in "iu" or int(e[-1]) > len(b) or (e[1:] < e[:-1]).any() or e[0] < 0)
                                     for e, b in zip(self._ends, self._blob, strict=True))):
            raise ValueError("this is not a table: its columns do not have the announced length")
        self._orders = {}

    def title(self, column):
        """Name and unit, as they stand above a copied column."""
        head = self.columns[column]
        return "%s [%s]" % (head["name"], head["unit"]) if head["unit"] else head["name"]

    def code(self, row, column):
        """0 = as the column says, 1 = a number among texts, 2 = empty."""
        codes = self._codes[column]
        return 0 if codes is None else int(codes[row])

    def value(self, row, column):
        """The value itself: number, bool, text or ``None``."""
        if self.code(row, column) == 2:
            return None
        if self.columns[column]["type"] != "text":
            return self._data[column][row].item()
        text = self._text(row, column)
        return _plain_number(text) if self.code(row, column) == 1 else text

    def _text(self, row, column):
        ends = self._ends[column]
        return self._blob[column][int(ends[row - 1]) if row else 0:int(ends[row])].decode("utf-8", "replace")

    def is_number(self, row, column):
        return self.columns[column]["type"] == "number" and self.code(row, column) == 0 or \
            self.columns[column]["type"] == "text" and self.code(row, column) == 1

    def exact(self, row, column):
        """The whole value as text: what is copied and saved."""
        if self.code(row, column) == 2:
            return ""
        kind = self.columns[column]["type"]
        if kind == "text":
            return self._text(row, column)
        value = self._data[column][row]
        return ("True" if value else "False") if kind == "bool" else exact_number(value)

    def shown(self, row, column):
        """The text in the window: numbers with the digits of their column."""
        kind, code = self.columns[column]["type"], self.code(row, column)
        if code == 2:
            return ""
        if kind == "number":
            return shown_number(self._data[column][row].item(), self.columns[column].get("digits"))
        if kind == "text" and code == 1:
            return shown_number(_plain_number(self._text(row, column)))
        return self.exact(row, column)

    def mark(self, row, column):
        """State of one cell."""
        marks = self._marks[column]
        return 0 if marks is None else int(marks[row])

    def state(self, row):
        """State of the whole row."""
        return 0 if self.states is None else int(self.states[row])

    def counts(self):
        """How many rows are good, warned, not good, not judged; ``None`` without a judgement."""
        return None if self.states is None else np.bincount(self.states, minlength=5)[:5].tolist()

    def reason(self, row, column):
        """Why a cell is marked: ``(template, value, limit)`` or ``None``."""
        limits, mark = self.columns[column].get("limits"), self.mark(row, column)
        if not limits or mark not in (BAD, ERROR):
            return None
        value = self.value(row, column)
        if mark == ERROR or not isinstance(value, (int, float)):
            return "there is no number to judge", "", ""
        low, high = limits
        if low is not None and value < low:
            return "%s is below the limit %s", self.exact(row, column), _tidy(low)
        if high is not None and value > high:
            return "%s is above the limit %s", self.exact(row, column), _tidy(high)
        return None

    # -- order ---------------------------------------------------------------------- #
    def order(self, column, descending=False):
        """Row numbers sorted by *column* (-1 = the judgement, the worst first). Empty cells are always last."""
        if self.rows == 0:
            return np.zeros(0, np.intp)
        key, empty = self._key(column)
        order = np.argsort(key, kind="stable")
        if descending:                                           # equal values keep the order that they have
            order = (len(key) - 1 - np.argsort(key[::-1], kind="stable"))[::-1]
        return np.concatenate((order[~empty[order]], np.sort(order[empty[order]])))

    def _key(self, column):
        if column in self._orders:
            return self._orders[column]
        if column < 0:
            key = np.array([4, 3, 1, 0, 2], np.uint8)[self.states]
            empty = self.states == NONE
        elif self.columns[column]["type"] != "text":
            key = self._data[column]
            codes = self._codes[column]
            empty = np.zeros(self.rows, bool) if codes is None else codes == 2
            if key.dtype.kind == "f":
                empty = empty | np.isnan(key)
        else:
            raw, start, keys = self._blob[column], 0, []
            codes = self._codes[column]
            for i, end in enumerate(self._ends[column].tolist()):
                text = raw[start:end].decode("utf-8", "replace")
                start = end
                keys.append((0, _plain_number(text)) if codes is not None and codes[i] == 1 else (1, _natural(text)))
            place = {k: i for i, k in enumerate(sorted(set(keys)))}
            key = np.fromiter((place[k] for k in keys), np.int64, self.rows)
            empty = np.zeros(self.rows, bool) if codes is None else codes == 2
        self._orders[column] = key, empty
        return key, empty

    # -- for copying and saving ------------------------------------------------------ #
    def cells(self, rows=None, columns=None, shown=False, words=STATE_WORDS):
        """``(titles, columns of texts, columns of flags)`` of the wanted part; column -1 is the judgement.

        The flags say for each cell whether it is a number: ``None`` = none, ``True`` = all, else a list.
        """
        rows = np.arange(self.rows) if rows is None else np.asarray(rows, np.intp)
        columns = ([-1] if self.result else []) + list(range(len(self.columns))) if columns is None else list(columns)
        titles, texts, flags = [], [], []
        for column in columns:
            if column < 0:
                titles.append(None)
                texts.append([words[s] for s in (self.states[rows].tolist() if self.states is not None else [0] * len(rows))])
                flags.append(None)
                continue
            head = self.columns[column]
            titles.append(self.title(column))
            data, codes = self._data[column], self._codes[column]
            if shown or head["type"] == "text" or codes is not None:
                texts.append([(self.shown if shown else self.exact)(r, column) for r in rows.tolist()])
            elif head["type"] == "bool":
                texts.append(["True" if v else "False" for v in data[rows].tolist()])
            elif data.dtype == np.float64 or data.dtype.kind in "iu":
                texts.append([exact_number(v) for v in data[rows].tolist()])
            else:
                texts.append([exact_number(v) for v in data[rows]])
            if head["type"] == "number":
                flags.append(True if codes is None or not (codes[rows] == 2).any() else (codes[rows] != 2).tolist())
            else:
                flags.append(None if codes is None or head["type"] == "bool" else (codes[rows] == 1).tolist())
        return titles, texts, flags

    def separated(self, rows=None, columns=None, names=True, separator="\t", words=STATE_WORDS, result="Result", guard=False):
        """Tab separated text (TSV), or CSV with another *separator*. *guard*: a text that a spreadsheet would take for a
        formula gets an apostrophe in front."""
        titles, texts, flags = self.cells(rows, columns, words=words)
        if guard:
            texts = [t if flag is True else [_guarded(c, bool(flag) and flag[i]) for i, c in enumerate(t)] for t, flag in zip(texts, flags)]
            titles = [t if t is None else _guarded(t) for t in titles]
        head = [result if t is None else t for t in titles]
        if separator == "\t":
            quote = lambda c: '"%s"' % c.replace('"', '""') if "\t" in c or "\n" in c or "\r" in c or c.startswith('"') else c   # noqa: E731
            texts = [t if flag is True else [quote(c) for c in t] for t, flag in zip(texts, flags)]
            lines = ["\t".join(quote(h) for h in head)] if names else []
            lines += ["\t".join(row) for row in zip(*texts)]
            return "\r\n".join(lines)
        space = io.StringIO()
        writer = csv.writer(space, delimiter=separator, lineterminator="\r\n")
        if names:
            writer.writerow(head)
        writer.writerows(zip(*texts))
        return space.getvalue()

    def markdown(self, rows=None, columns=None, words=STATE_WORDS, result="Result"):
        """A table for a chat or a Markdown file, with the digits of the window."""
        titles, texts, flags = self.cells(rows, columns, shown=True, words=words)
        clean = lambda c: " ".join(c.replace("|", "\\|").split())   # noqa: E731
        lines = ["| %s |" % " | ".join(clean(result if t is None else t) for t in titles),
                 "|%s|" % "|".join("---" if f is None else "---:" for f in flags)]
        return "\n".join(lines + ["| %s |" % " | ".join(map(clean, row)) for row in zip(*texts)]) + "\n"

    def web(self, rows=None, columns=None, names=True, report=False, words=STATE_WORDS, result="Result", family="Segoe UI"):
        """The part as an HTML table. For Excel (*report* off) every number keeps all of its digits and a text stays a text;
        for Word and PowerPoint (*report* on) it looks like the window, with lines and signs, on white paper."""
        rows = np.arange(self.rows) if rows is None else np.asarray(rows, np.intp)
        columns = ([-1] if self.result else []) + list(range(len(self.columns))) if columns is None else list(columns)
        titles, texts, flags = self.cells(rows, columns, shown=report, words=words)
        paper = studio_theme.PALETTES["panel"]
        ink = {GOOD: paper["ok"], WARN: paper["warn"], BAD: paper["err"], ERROR: paper["muted"]}
        edge = "border:.5pt solid #b8bec6;" if report else ""
        styles, alike = [], []
        for column, flag in zip(columns, flags):
            digits = None if column < 0 else self.columns[column].get("digits")
            form = "" if report or digits is None else 'mso-number-format:"0%s";' % ("\\." + "0" * digits if digits else "")
            if form and any("e" in t for t in texts[len(styles)]):
                form = ""                                        # 1.2e-09 would stand there as 0.0000: Excel chooses the digits itself
            base = edge + ("padding:2pt 6pt;" if report else "")   # the quotes are those that Excel itself writes
            styles.append((" style='%s%stext-align:right'" % (base, form), " style='%s%swhite-space:pre-wrap'" % (base, "" if report else 'mso-number-format:"\\@";')))
            alike.append(flag is True or flag is None)
        out = ['<html><head><meta charset="utf-8"></head><body><!--StartFragment--><table border="0" cellspacing="0" cellpadding="0" '
               "style=\"border-collapse:collapse;font-family:'%s',sans-serif;font-size:10pt;color:#15191e\">" % family]
        if names:
            out.append("<tr>%s</tr>" % "".join("<th style='%sbackground:#e6e9ed;font-weight:700;text-align:%s%s'>%s</th>" % (
                edge + ("padding:2pt 6pt;" if report else ""), "left" if f is None else "right", "" if report else ';mso-number-format:"\\@"',
                html.escape(result if t is None else t)) for t, f in zip(titles, flags)))
        marked = report or any(m is not None for m in self._marks)
        for i, row in enumerate(zip(*texts)):
            cells = []
            for k, text in enumerate(row):
                flag = flags[k]
                style = styles[k][0 if (flag if alike[k] else flag[i]) else 1]
                text = html.escape(text).replace("\n", "<br>")
                if marked:
                    r, c = int(rows[i]), columns[k]
                    state = self.state(r) if c < 0 else self.mark(r, c)
                    if state and (report or state != GOOD):
                        style = "%s;color:%s'" % (style[:-1], ink[state])
                        if report and text and (c < 0 or state != GOOD or self.columns[c].get("judge")):
                            text = "%s %s" % (STATE_SIGNS[state], text)
                cells.append("<td%s>%s</td>" % (style, text))
            out.append("<tr>%s</tr>" % "".join(cells))
        out.append("</table><!--EndFragment--></body></html>")
        return "".join(out)


def _guarded(text, number=False):
    return "'" + text if not number and len(text) > 1 and text[0] in "=+-@\t\r" and not _NUMBER.fullmatch(text) else text


def _plain_number(text):
    try:
        return int(text)
    except ValueError:
        return float(text.replace("\u221e", "inf"))


@functools.lru_cache(100_000)
def _natural(text):
    """"grain 9" comes before "grain 10"."""
    return tuple(int(p) if i % 2 else p for i, p in enumerate(re.split(r"(\d{1,18})", text.casefold())))


# --------------------------------------------------------------------------- #
# numbers with limits
# --------------------------------------------------------------------------- #
_TILE_WORDS = {"name": "name", "label": "name", "title": "name", "value": "value", "number": "value", "unit": "unit", "units": "unit", "limits": "limits",
               "limit": "limits", "range": "limits", "min": "min", "max": "max", "nominal": "nominal", "tol": "tol", "state": "state", "result": "state",
               "judge": "state", "status": "state", "ok": "state", "digits": "digits", "note": "note"}


def _pack_number(value, name=None, unit=None, limits=None, state=None, digits=None):
    if hasattr(value, "status") and hasattr(value, "result"):    # the Verdict of fullseye.judge
        tiles = _from_verdict(value)
        if limits is None and unit is None:
            return _number_item(tiles)
        value = [dict(name=t["name"], value=t["value"]) for t in tiles if t["value"] is not None]
    entries = _entries(value, name)
    tiles = []
    for entry in entries:
        for key, given in (("unit", unit), ("limits", limits), ("state", state), ("digits", digits)):
            if isinstance(given, dict) and (key != "limits" or not set(given) <= {"min", "max", "low", "high", "lo", "hi", "nominal", "tol"}):
                if entry.get("name") in given:
                    entry[key] = given[entry["name"]]
                elif len(entries) == 1:
                    raise ValueError('number: %s has no value for %r' % (key, entry.get("name")))
            elif given is not None:
                entry[key] = given
        tiles.append(_tile(entry))
    for key, given in (("unit", unit), ("limits", limits), ("state", state)):
        lost = [k for k in given if k not in [e.get("name") for e in entries]] if isinstance(given, dict) and len(entries) > 1 else []
        if lost and (key != "limits" or not set(given) <= {"min", "max", "low", "high", "lo", "hi", "nominal", "tol"}):
            raise ValueError("number: %s names %r, but the values are %s" % (key, lost[0], ", ".join(str(e.get("name")) for e in entries)))
    return _number_item(tiles)


def _number_item(tiles):
    if not tiles:
        raise ValueError("number: there is no value to show")
    if len(tiles) > MAX_TILES:
        raise ValueError("%d numbers are too many for large figures: show(table=...) takes them" % len(tiles))
    data = _json(tiles)
    return {"kind": "number", "label": "", "meta": {"count": len(tiles)}, "arrays": [data]}


def _entries(value, name):
    if isinstance(value, str) and value.lstrip()[:1] in ("{", "["):
        value = _from_json(value, "number")
    if isinstance(value, dict):
        if not value:
            raise ValueError("number: there is no value to show")
        words = [_TILE_WORDS.get(str(k).lower()) for k in value]
        if "value" in words and (None not in words or len(words) - words.count(None) > 1):
            key = list(value)[words.index("value")]
            if isinstance(value[key], (dict, list, tuple)):      # {"value": [3.02, 3.04], "unit": "mm"}
                return [{**{k: v for k, v in value.items() if k != key}, **one} for one in _entries(value[key], name)]
            return [{**({"name": name} if name else {}), **value}]   # one value; a wrong word beside it is refused below
        entries = []
        for key, one in value.items():
            if isinstance(one, (list, tuple)) and len(one) == 2 and isinstance(one[1], str):
                one = {"value": one[0], "unit": one[1]}          # "Width": [3.02, "mm"]
            entries.append({"name": str(key), **(one if isinstance(one, dict) else {"value": one})})
        return entries
    if _is_list(value):
        many = [v if isinstance(v, dict) else {"value": v} for v in list(value)]
        names = list(name) if isinstance(name, (list, tuple)) else []
        return [{**({"name": names[i]} if i < len(names) else {}), **v} for i, v in enumerate(many)]
    return [{"name": name, "value": value} if name else {"value": value}]


def _tile(entry):
    found = {}
    for key, given in entry.items():
        word = _TILE_WORDS.get(str(key).lower())
        if word is None:
            near = difflib.get_close_matches(str(key), _TILE_WORDS, 1)
            raise ValueError("number: %r is unknown%s; the words are name, value, unit, limits, state, digits, note" % (
                key, ", did you mean %r?" % near[0] if near else ""))
        found[word] = given
    name = _name(found.get("name") or "")
    value = found.get("value")
    number = _number(value)
    limits = found.get("limits")
    if limits is None and {"min", "max", "nominal"} & set(found):
        limits = {k: found[k] for k in ("min", "max", "nominal", "tol") if found.get(k) is not None}
    limits = _limits(limits, name or "number") if limits is not None else None
    state = NONE
    if found.get("state") is not None:
        state = _state(found["state"], name or "number")
    elif limits:
        state = _judge(number, limits)
    elif number is None and value is not None:
        state = state_code(value) or NONE
    if number is None and not isinstance(value, (str, bool, np.bool_, type(None))):
        raise ValueError("number: %s is no number but %s" % (name or "the value", type(value).__name__))
    tile = {"name": name, "unit": str(found.get("unit") or "")[:40], "state": state, "limits": limits, "value": None, "text": ""}
    if number is not None:
        digits = _number(found.get("digits"))
        if digits is None:
            digits = decimals_for([number], limits or ())
            text = shown_number(number, digits)
            if limits is None and "." in text and "e" not in text and isinstance(number, float):
                text = text.rstrip("0").rstrip(".")
            if digits and limits is not None:                    # as many digits as the limits have, one more only when it says something
                least = max((len(_tidy(v).partition(".")[2]) for v in limits if v is not None and "e" not in _tidy(v)), default=0)
                while "." in text and text.endswith("0") and len(text.partition(".")[2]) > least:
                    text = text[:-1].rstrip(".")
        else:
            text = shown_number(float(number), max(0, min(12, int(digits))))
        tile["text"], tile["exact"] = text, exact_number(number)
        tile["value"] = number if not isinstance(number, float) or math.isfinite(number) else None
    elif isinstance(value, str):
        tile["text"] = tile["exact"] = " ".join(value.split())[:200]
    elif value is not None:
        tile["text"], tile["exact"] = "", str(bool(value))
    else:
        tile["text"], tile["exact"] = "\u2013", ""
    if found.get("note"):
        tile["note"] = str(found["note"])[:200]
    return tile


def _from_verdict(verdict):
    state = {"ok": GOOD, "ng": BAD}.get(str(verdict.status).lower(), ERROR)
    result = verdict.result if isinstance(verdict.result, dict) else {}
    bad = {v.get("key") for v in result.get("violations", ()) if isinstance(v, dict)}
    first = {"name": "", "unit": "", "state": state, "limits": None, "value": None, "text": "", "exact": str(verdict.status)}
    if getattr(verdict, "detail", ""):
        first["note"] = str(verdict.detail)[:200]
    values = result.get("measurements") if isinstance(result.get("measurements"), dict) else {}
    return [first] + [_tile({"name": k, "value": v, "state": "ng" if k in bad else None}) for k, v in values.items() if _number(v) is not None]


# --------------------------------------------------------------------------- #
# graph
# --------------------------------------------------------------------------- #
_STYLES = {"line": "line", "lines": "line", "curve": "line", "plot": "line", "step": "steps", "steps": "steps", "bar": "bars", "bars": "bars",
           "column": "bars", "columns": "bars", "histogram": "histogram", "hist": "histogram", "point": "points", "points": "points",
           "scatter": "points", "dots": "points", "markers": "points"}
_GRAPH_WORDS = frozenset(OPTIONS["graph"]) | {"y", "series", "values", "counts", "edges", "absolute", "relative", "title", "type", "kind", "labels", "lines"}


def _style(word):
    style = _STYLES.get(str(word).strip().lower())
    if style is None:
        raise ValueError("graph: style is line, steps, bars, histogram or points, not %r" % (word,))
    return style


def _pack_graph(value, x=None, names=None, style=None, xlabel="", ylabel="", limits=None, log=None, bins=None, **reading):
    given, title = {"x": x, "names": names, "style": style, "xlabel": xlabel, "ylabel": ylabel, "limits": limits, "log": log, "bins": bins}, None
    path, notes = _file(value, COLUMN_FILES), {}
    value = _graph_source(value, path)
    if isinstance(value, tuple) and len(value) in (2, 3) and all(isinstance(v, np.ndarray) and v.ndim == 1 and v.dtype.kind in "iuf" for v in value[:2]) and \
            len(value[1]) == len(value[0]) + 1 and np.all(np.diff(value[1]) > 0):
        value = {"counts": value[0], "edges": value[1]}          # what numpy.histogram gives
    if isinstance(value, dict) and set(map(str, value)) & {"y", "series", "values", "counts", "absolute"} and set(map(str, value)) <= _GRAPH_WORDS | {"range", "bins"}:
        inside = dict(value)
        for key, other in (("x", "labels"), ("style", "type"), ("style", "kind")):
            if key not in inside and other in inside:
                inside[key] = inside[other]
        for key in given:
            if given[key] in (None, "") and inside.get(key) is not None:
                given[key] = inside[key]
        value = next(inside[k] for k in ("series", "y", "values", "counts", "absolute") if k in inside)
        if ("counts" in inside or "absolute" in inside) and "y" not in inside and "series" not in inside:
            given["style"] = given["style"] or "bars"
            if inside.get("edges") is not None:
                given["x"], given["style"] = inside["edges"], "edges"
        title = inside.get("title")
        reading = {**{k: inside[k] for k in READING if inside.get(k) is not None}, **reading}
        if isinstance(value, (str, os.PathLike)):                # {"y": "data.csv", "x": "time"}
            path = _file(value, COLUMN_FILES)
            value = _graph_source(value, path)
    if isinstance(value, dict) and len(value) > 1 and (given["x"] is None or isinstance(given["x"], str)):
        key = _horizontal(value, given["x"])
        if key is not None:
            given["x"], given["xlabel"] = value[key], given["xlabel"] or _name(key)
            value = {k: v for k, v in value.items() if k is not key}
    if isinstance(value, (str, os.PathLike)) or hasattr(value, "iloc") or isinstance(value, np.ndarray) and value.dtype.names or \
            isinstance(value, (list, tuple)) and value and isinstance(value[0], dict) and not {"y", "values"} & set(value[0]):
        columns, cells, said = table_columns(value, **reading)
        reading = {}
        value, given["x"], name, notes = _pick_columns(columns, cells, given["x"])
        units = said.get("units") or {}
        named = lambda n: "%s [%s]" % (n, _unit(units[n])) if _unit(units.get(n)) else n   # noqa: E731
        given["xlabel"] = given["xlabel"] or (named(name) if name else "")
        shared = {_unit(units.get(n)) for n in value}
        given["ylabel"] = given["ylabel"] or (named(*value) if len(value) == 1 else "[%s]" % next(iter(shared)) if len(shared) == 1 and any(shared) else "")
        if len(shared) > 1 and isinstance(value, dict):          # volts and degrees in one graph: the unit stands at each name
            value = {named(n): c for n, c in value.items()}
    if reading_words(**reading):
        raise ValueError("%s says how a file is read; these values are here already" % next(iter(reading_words(**reading))))
    style = given["style"]
    base = "edges" if style == "edges" else _style(style) if isinstance(style, str) else None
    series = _series(value, given["names"], given["x"], base != "histogram")
    categories, packed, arrays, time = None, [], [None], None
    if not series:
        raise ValueError("graph: there are no values to show")
    if len(series) > MAX_SERIES:
        raise ValueError("%d series are too many for one graph (at most %d); show the important ones" % (len(series), MAX_SERIES))
    if sum(len(s["y"]) for s in series) > MAX_POINTS:
        raise ValueError("more than %d million points: show every tenth, or a part" % (MAX_POINTS // 1_000_000))
    logs = _logs(given["log"])
    if base == "histogram":
        (series, finite), base = _histogram(series, given["bins"]), "edges"
        notes = {**notes, "binned": sum(int(s["y"].sum()) for s in series)}
        if finite > notes["binned"]:
            notes["outside"] = finite - notes["binned"]
    for one in series:
        own = one.get("style") or (style.get(one["name"]) if isinstance(style, dict) else None)
        kind = _style(own) if own else base or "line"
        y, xs = _values(one["y"], one["name"]), one.get("x")
        when = _times(xs) if xs is not None and len(xs) and not (isinstance(xs, np.ndarray) and xs.dtype.kind in "biufc") else None
        if when is not None and time in (None, when[1]) and categories is None:
            xs, time, lost = when
            if lost:
                notes["unread"] = max(lost, notes.get("unread", 0))
        elif xs is not None and len(xs) and not (isinstance(xs, np.ndarray) and xs.dtype.kind not in "OUS") and any(isinstance(v, str) for v in xs):
            if any(isinstance(v, str) and (_TIME.fullmatch(v.strip()) or _CLOCK.fullmatch(v.strip())) for v in xs[:20]):
                notes["as_words"] = True
            labels = [_name(v) for v in xs]
            if categories is None:
                categories = labels
            elif categories != labels:
                categories += [v for v in labels if v not in categories]
            place = {v: i for i, v in enumerate(categories)}
            xs = np.array([place[v] for v in labels], np.float64) if len(set(labels)) == len(labels) else np.arange(len(labels), dtype=np.float64)
            kind = "bars" if own is None and base is None else kind
        elif xs is not None:
            xs = _values(xs, "x")
        want = len(y) + (1 if kind == "edges" else 0)
        if xs is not None and len(xs) != want:
            if kind == "bars" and len(xs) == len(y) + 1:
                kind = "edges"
            else:
                raise ValueError("graph: x has %d values and %s has %d" % (len(xs), one["name"] or "y", len(y)))
        head = {"name": one["name"], "style": kind, "y": len(arrays)}
        arrays.append(_compact(y))
        if xs is not None:
            same = next((p["x"] for p in packed if "x" in p and np.array_equal(arrays[p["x"]], _compact(xs))), None)
            head["x"] = same if same is not None else len(arrays)
            if same is None:
                arrays.append(_compact(xs))
        packed.append(head)
    body = {"series": packed, "xlabel": str(given["xlabel"] or "")[:120], "ylabel": str(given["ylabel"] or "")[:120], "log": logs}
    if time and categories:
        raise ValueError("graph: some series have times at the horizontal axis and others have words")
    if time:
        body["time"] = time
    if categories:
        body["categories"] = categories
    if given["limits"] is not None:
        body["limits"] = _limits(given["limits"], "graph")
    arrays[0] = _json(body)
    meta = {"series": len(packed), "points": int(sum(len(s["y"]) for s in series)), **({"title": str(title)} if title else {}), **({"path": path} if path else {}), **notes}
    return {"kind": "graph", "label": "", "meta": meta, "arrays": arrays}


_ACROSS = re.compile(r"(x|t|times?|timestamps?|dates?|days?|hours?|seconds?|sec|ms|frames?|index|steps?|distance|position|depth|angle|wavelength)(?![a-z])", re.I)


def _horizontal(columns, x):
    """The key of the horizontal column in a dict of columns: the one that *x* names, one called "x", one with dates or times,
    or the first one when its name says so and it only grows ({"time": [0, 1, 2], "speed": [...]})."""
    rows = {k: v for k, v in columns.items() if _is_list(v)}
    if x is not None:
        at = _find_column(x, [_name(k) for k in rows])
        if at is None:
            raise ValueError("graph: " + _no_column(x, [_name(k) for k in rows]))
        return list(rows)[at]
    if len(rows) < 2 or len(rows) != len(columns):
        return None
    first = next(iter(rows))
    found = "x" if "x" in rows else next((k for k, v in rows.items() if len(v) and not (isinstance(v, np.ndarray) and v.dtype.kind in "biufc") and _times(v)), None)
    if found is None and _ACROSS.match(_name(first)) and all(_number(v) is not None for v in rows[first]) and np.all(np.diff(np.asarray(rows[first], float)) > 0):
        found = first
    return found


def _graph_source(value, path):
    """What a text or a .json file holds; a .csv file and a table stay what they are."""
    if path is not None and path.lower().endswith(".json"):
        return _from_json(_read_text(path), "graph")
    if isinstance(value, str) and value.lstrip()[:1] in ("{", "["):
        return _from_json(value, "graph")
    return value


def _values(values, name):
    """Numbers of one series; ``None`` becomes a gap."""
    if hasattr(values, "detach") and hasattr(values, "cpu"):
        values = values.detach().cpu().numpy()
    try:
        array = np.asarray(values)
        if array.dtype.kind not in "iufb":
            array = np.array([np.nan if v is None else v if _number(v) is not None else float("x") for v in values], np.float64)
    except (TypeError, ValueError):
        raise ValueError("graph: %s has values that are no numbers" % (name or "the series")) from None
    array = array.squeeze() if array.ndim > 1 else array
    if array.ndim > 1:
        raise ValueError("graph: %s has the shape %s; a series is one row of numbers" % (name or "the series", " x ".join(map(str, array.shape))))
    return np.atleast_1d(array)


def _compact(array):
    if array.dtype.kind == "f" and array.dtype.itemsize not in (4, 8):
        array = array.astype(np.float32 if array.dtype.itemsize < 4 else np.float64)
    return np.ascontiguousarray(array.astype(np.uint8) if array.dtype.kind == "b" else array)


def _logs(log):
    if log in (None, False, "", "none", "no", "linear"):
        return ""
    if log is True:
        return "y"
    word = str(log).lower().replace(" ", "").replace(",", "")
    if word not in ("x", "y", "xy", "yx", "both"):
        raise ValueError('graph: log is "x", "y" or "xy", not %r' % (log,))
    return "xy" if word in ("yx", "both") else word


_RUNNING = re.compile(r"#|no\.?|nr\.?|num(?:ber)?|index|idx|id|sample|row|\u756a\u53f7|", re.I)


def _grows(column, step=None):
    """Does every number follow a smaller one (*step*: exactly this much smaller)?"""
    if len(column) < 2 or isinstance(column, list) and any(v is None for v in column):
        return False
    array = np.asarray(column)
    if array.dtype.kind not in "iuf":
        return False
    steps = np.diff(array.astype(float))
    return bool(np.all(steps > 0) if step is None else np.all(steps == step))


def _pick_columns(names, cells, x):
    """The columns of a table as series: ``(series, x, name of x, notes)``. *x* names the horizontal column; without it, it is a
    column of dates or times, or the first one when it only grows or holds words. What is not drawn stands in the notes."""
    cells, words = list(cells), []
    for i, column in enumerate(cells):                           # n/a, BURNOUT: a gap in the line, and it is said
        if isinstance(column, list) and any(isinstance(v, str) for v in column) and any(_number(v) is not None for v in column):
            strange = [v for v in column if isinstance(v, str) and v.strip()]
            if all(v.strip().lower() in _NO_VALUE for v in strange):
                cells[i] = [v if _number(v) is not None else None for v in column]
                words += strange
    is_number = [_column(c)[0]["type"] == "number" for c in cells]
    at = _find_column(x, names) if isinstance(x, str) else None
    if isinstance(x, str) and at is None:
        raise ValueError("graph: " + _no_column(x, names))
    times = {i: _times(c) for i, c in enumerate(cells) if not is_number[i]} if len(names) > 1 and len(cells[0]) else {}
    clock, notes = None, {"gaps": [len(words), ", ".join(sorted(set(words)))[:60]]} if words else {}
    if x is None and len(names) > 1:
        first = np.asarray(cells[0]) if is_number[0] else None
        at = next((i for i, t in times.items() if t), None)
        if at is None and (first is None or _grows(cells[0])):
            at = 0
            if _RUNNING.fullmatch(names[0].strip()):             # "No., Time, CH1": the time is meant
                at = next((i for i in range(1, min(4, len(names))) if is_number[i] and _ACROSS.match(names[i]) and _grows(cells[i])), 0)
    if at is not None and times.get(at):                         # the date in one column, the time of day in the next
        day = at - 1 if times[at][1] == "clock" else at
        if times.get(day) and times.get(day + 1) and times[day][1] == "date" and times[day + 1][1] == "clock" and \
                np.all(times[day][0][np.isfinite(times[day][0])] % 86400 == 0):
            at, clock = day, day + 1
    if x is None and at is not None and (at or times.get(at)):   # beside the times a running number says nothing
        kept = [ok and not (_RUNNING.fullmatch(n.strip()) and _grows(c, 1)) for ok, n, c in zip(is_number, names, cells)]
        is_number = kept if any(ok for i, ok in enumerate(kept) if i != at) else is_number
    series = {n: c for i, (n, c) in enumerate(zip(names, cells)) if i != at and is_number[i]}
    lost = [n for i, n in enumerate(names) if not is_number[i] and i not in (at, clock)]
    if lost:
        notes["left_out"] = lost[:6]
    if not series:
        raise ValueError("graph: the table has no column with numbers%s" % (" besides %r" % names[at] if at is not None else ""))
    if at is None and x is None and len(names) > 1:
        notes["by_row"] = True
        return series, np.arange(1, len(cells[0]) + 1), "row", notes
    if clock is not None:
        both = times[at][0] + times[clock][0]
        when = np.full(len(both), np.datetime64("NaT", "us"))
        when[np.isfinite(both)] = np.round(both[np.isfinite(both)] * 1e6).astype(np.int64).astype("datetime64[us]")
        return series, when, "%s %s" % (names[at], names[clock]), notes
    if at is not None and not is_number[at]:
        return series, cells[at] if times.get(at) else ["" if v is None else str(v) for v in cells[at]], names[at], notes
    return series, (cells[at] if at is not None else x), names[at] if at is not None else "", notes


def _series(value, names, x, pairs):
    """``[{"name", "y", "x", "style"}]`` from a row of numbers, points, columns or a dict of rows."""
    if hasattr(value, "detach") and hasattr(value, "cpu"):
        value = value.detach().cpu().numpy()
    if isinstance(value, dict):
        if value and all(_number(v) is not None or v is None for v in value.values()):      # {"good": 32, "bad": 5}
            return [{"name": "", "y": [v for v in value.values()], "x": [str(k) for k in value]}]
        out = []
        for name, one in value.items():
            entry = {"name": _name(name), "x": x}
            if isinstance(one, dict):
                if "y" not in one:
                    raise ValueError('graph: the series %r needs "y"' % (name,))
                entry.update({k: v for k, v in one.items() if k in ("x", "y", "style")})
            else:
                entry["y"] = one
            out.append(_pair(entry, pairs))
        return out
    if isinstance(value, (list, tuple)) and value and all(isinstance(v, dict) for v in value):
        if not all("y" in v or "values" in v for v in value):
            raise ValueError('graph: every series needs "y"')
        return [_pair({"name": _name(v.get("name") or v.get("label") or ""), "y": v.get("y", v.get("values")), "x": v.get("x", x), "style": v.get("style")}, pairs)
                for v in value]
    names = [names] if isinstance(names, str) else list(names or ())
    array, listed = value if isinstance(value, np.ndarray) else None, False
    if array is None and isinstance(value, (list, tuple)) and value and _is_list(value[0]):
        if len({len(v) for v in value}) == 1:
            array = np.array([[np.nan if c is None else c for c in v] for v in value]) if not isinstance(value[0], np.ndarray) else np.array(value)
            listed = True
            if isinstance(value, tuple) and len(value) == 2 and x is None and pairs and len(names) < 2 and _grows(value[0]):      # (x, y)
                return [{"name": _name(names[0]) if names else "", "y": array[1], "x": array[0]}]
        else:                                                    # rows of different length
            return [{"name": _name(names[i]) if i < len(names) else "series %d" % (i + 1), "y": v, "x": x} for i, v in enumerate(value)]
    if array is not None and array.ndim == 2 and min(array.shape) > 1 and (pairs or listed):
        way = _across(array.shape, listed, pairs, len(names), None if x is None or isinstance(x, str) else len(x))
        if way == "points":                                      # [[x, y], ...]
            return [{"name": _name(names[0]) if names else "", "y": array[:, 1], "x": array[:, 0]}]
        array = array if way == "columns" else array.T
        return [{"name": _name(names[i]) if i < len(names) else "series %d" % (i + 1), "y": array[:, i], "x": x} for i in range(array.shape[1])]
    if array is not None and (not pairs or array.ndim == 2):     # all values of a picture, or one row
        array = array.ravel()
    return [{"name": _name(names[0]) if names else "", "y": value if array is None else array, "x": x}]


def _across(shape, listed, pairs, names, x):
    """What is one series in a block of numbers: a row, a column, or are the rows points (x, y)? *names*, *x*: how many of them there are."""
    rows, columns = shape
    if rows != columns:
        if names > 1 and names in (rows, columns):
            return "rows" if names == rows else "columns"
        if x is not None and x in (rows, columns):
            return "rows" if x == columns else "columns"
    if columns == 2 and pairs and x is None and names < 2:
        return "points"
    if listed:                                                   # [[3, 5, 4], [2, 2, 1]]: one list, one series; many lists are the rows of a table
        return "rows" if rows <= 8 or columns > MAX_SERIES >= rows else "columns"
    return "rows" if rows < columns else "columns"               # the longer side holds the values


def _pair(entry, pairs):
    y = entry["y"]
    if pairs and entry.get("x") is None and not isinstance(y, (str, dict)) and np.ndim(y) == 2 and np.shape(y)[1] == 2:
        y = np.asarray(y)
        entry.update(x=y[:, 0], y=y[:, 1])
    return entry


def _histogram(series, bins):
    """Counts of the values, all series over the same edges, and how many values there were."""
    values = []
    for one in series:
        v = _values(np.asarray(one["y"]).ravel(), one["name"]).astype(np.float64)
        values.append(v[np.isfinite(v)])
    every = np.concatenate(values) if values else np.zeros(0)
    if every.size == 0:
        raise ValueError("graph: there are no finite values to count")
    if isinstance(bins, (list, tuple, np.ndarray)):
        edges = np.asarray(bins, np.float64)
        if edges.ndim != 1 or len(edges) < 2 or not np.all(np.diff(edges) > 0):
            raise ValueError("graph: bins is a number of bars or a growing list of edges")
    else:
        count = _number(bins) if bins is not None else None
        if bins is not None and (count is None or not 1 <= count <= 10_000):
            raise ValueError("graph: bins is a number from 1 to 10000 or a growing list of edges")
        low, high = float(every.min()), float(every.max())
        whole = bool(np.all(every == np.round(every))) and high - low < 1e9
        if count is None and whole and high - low <= 60:
            edges = np.arange(low, high + 2) - 0.5               # whole numbers: one bar for each
        else:
            if count is None:
                spread = np.subtract(*np.percentile(every, [75, 25]))
                width = 2 * spread / every.size ** (1 / 3)
                count = int(min(100, max(8, math.ceil((high - low) / width)))) if width > 0 else 10
                if whole:
                    width = max(1, math.ceil((high - low + 1) / count))
                    count = math.ceil((high - low + 1) / width)
                    low, high = low - 0.5, low - 0.5 + count * width
            if low == high:
                low, high = low - 0.5, high + 0.5
            edges = np.linspace(low, high, int(count) + 1)
    return [{"name": s["name"], "y": np.histogram(v, edges)[0].astype(np.int64), "x": edges, "style": None} for s, v in zip(series, values)], every.size


def time_text(seconds, kind="date"):
    """``2026-12-25 04:05:23`` for seconds since 1970, ``04:05:23`` for a time of day; the fraction only when there is one."""
    if not math.isfinite(seconds):
        return ""
    whole, part = divmod(round(seconds * 1e6), 1_000_000)
    day, rest = divmod(whole, 86400) if kind == "date" else (0, whole)
    text = "%02d:%02d:%02d" % (rest // 3600, rest // 60 % 60, rest % 60) + (".%06d" % part).rstrip("0").rstrip(".")
    return text if kind != "date" else "%s %s" % (_day(day), text) if rest or part else _day(day)


def _day(number):
    import datetime
    try:
        return datetime.date.fromordinal(int(number) + 719163).isoformat()
    except (ValueError, OverflowError):
        return "?"


class Graph:
    """The series of an item that has arrived in the viewer. No Qt."""

    def __init__(self, item):
        head = json.loads(item["arrays"][0].tobytes().decode("utf-8"))
        self.xlabel, self.ylabel, self.log = head["xlabel"], head["ylabel"], head["log"]
        self.limits, self.categories, self.title, self.time = head.get("limits"), head.get("categories"), item["meta"].get("title", ""), head.get("time")
        self.series = []
        for one in head["series"]:
            y = item["arrays"][one["y"]]
            x = item["arrays"][one["x"]] if "x" in one else np.arange(len(y))
            if y.ndim != 1 or x.ndim != 1 or len(x) != len(y) + (one["style"] == "edges" and "x" in one):      # bins have one edge more
                raise ValueError("this is not a graph: x and y of a series do not have the same length")
            self.series.append({"name": one["name"], "style": one["style"], "x": x, "y": y})

    def rows(self):
        """``(titles, columns)`` of the values, for copying them as cells."""
        titles, columns, last = [], [], None
        for i, one in enumerate(self.series):
            x = one["x"]
            if last is None or not np.array_equal(x, last):
                titles.append(self.xlabel or "x")
                last = x
                if self.categories and one["style"] != "edges":
                    columns.append([self.categories[int(v)] if 0 <= int(v) < len(self.categories) else "" for v in x])
                elif self.time:
                    columns.append([time_text(v, self.time) for v in x[:len(one["y"])].tolist()])
                else:
                    columns.append(x[:len(one["y"])])            # a histogram: where each bar begins
            titles.append(one["name"] or (self.ylabel if len(self.series) == 1 else "") or "y" + (str(i + 1) if len(self.series) > 1 else ""))
            columns.append(one["y"])
        most = max((len(c) for c in columns), default=0)
        return titles, [list(c) + [None] * (most - len(c)) if len(c) < most else c for c in columns]


# --------------------------------------------------------------------------- #
# append=True: add to what the window shows
# --------------------------------------------------------------------------- #
def join(old, new):
    """The whole content after *new* has been added to *old*: text at the end, rows below, numbers by their name, points
    at the end of the series with the same name. When the kinds differ, *new* alone."""
    if old is None or old["kind"] != new["kind"]:
        return new
    whole = {"text": _join_text, "table": _join_tables, "number": _join_numbers, "graph": _join_graphs}[new["kind"]](old, new)
    for key in ("title", "path", "beside", "read", "read_notes"):
        if old["meta"].get(key) and key not in whole["meta"]:
            whole["meta"][key] = old["meta"][key]
    whole["meta"]["append"] = True
    whole["label"] = new["label"] or old["label"]
    whole["meta"]["content"] = contents(whole)
    return whole


def _read_said(meta, lang):
    """How the file was read, for the line below the table and for the answer of ``show``: nothing for a plain file in UTF-8."""
    read = meta.get("read")
    if not read or read.get("encoding", "utf-8") == "utf-8" and read["delimiter"] in ",\t" and read["decimal"] == "." and read["header"] == 1 and not meta["read_notes"]:
        return []
    from fullseye_plot_words import word
    sign = {"\t": "tab", " ": "space"}.get(read["delimiter"], read["delimiter"])
    return [word(key, lang, *more) for key, *more in meta["read_notes"]] + [
        word("file: %s, separator %s, decimal sign %s, names: line %s", lang, read.get("encoding", "–"), sign, read["decimal"], str(read["header"] or "–"))]


def contents(item):
    """What is in it, in one phrase for the agent: ``table, 37 rows x 5 columns: grain, area [px], round; 5 not ok, 32 ok``."""
    kind, meta = item["kind"], item["meta"]
    if kind == "text":
        return "text, %d line%s" % (meta["lines"], "" if meta["lines"] == 1 else "s")
    head = json.loads(item["arrays"][0].tobytes())
    if kind == "table":
        names = [c["name"] + (" [%s]" % c["unit"] if c["unit"] else "") for c in head["columns"][:8]] + (["..."] if len(head["columns"]) > 8 else [])
        text = "table, %d rows x %d columns" % (meta["rows"], meta["columns"]) + (": " + ", ".join(names) if names else "")
        found = ["%d %s" % (meta["states"][s], STATE_NAMES[s]) for s in (BAD, ERROR, WARN, GOOD) if meta.get("states") and meta["states"][s]]
        beside = ["beside the table: " + meta["beside"]] if meta.get("beside") else []
        return "; ".join([text, *([", ".join(found)] if found else []), *beside, *_read_said(meta, "en")])
    if kind == "number":
        return "; ".join([_tile_text(t, STATE_NAMES, exact=False) for t in head[:6]] + (["..."] if len(head) > 6 else []))
    names = [s["name"] for s in head["series"] if s["name"]]
    text = "graph, %d series, %d values" % (meta["series"], meta["points"])
    if meta.get("binned") is not None:
        text = "histogram of %d values in %d bins" % (meta["binned"], meta["points"] // meta["series"])
    text += ": " + ", ".join(names[:8]) if names else ""
    if head.get("time") and head["series"] and "x" in head["series"][0]:
        when = item["arrays"][head["series"][0]["x"]]
        when = when[np.isfinite(when)]
        text += "; %s to %s" % (time_text(float(when.min()), head["time"]), time_text(float(when.max()), head["time"])) if when.size else ""
    return "; ".join([text, *graph_notes(meta)])


def graph_notes(meta, tr=str):
    """What a graph does not show of the table that it was made from; it is never left out silently."""
    notes = [tr("drawn against the row number")] if meta.get("by_row") else []
    if meta.get("left_out"):
        notes.append(tr("not drawn: %s") % ", ".join(meta["left_out"]))
    if meta.get("outside"):
        notes.append(tr("values outside of the bins: %s") % meta["outside"])
    if meta.get("gaps"):
        notes.append(tr("cells without a number: %s (%s)") % tuple(meta["gaps"]))
    if meta.get("unread"):
        notes.append(tr("rows without a readable time: %s") % meta["unread"])
    if meta.get("as_words"):
        notes.append(tr("times not understood, drawn at equal distances"))
    return notes


def headline(item):
    """A title for a window when nobody gave one."""
    kind, meta = item["kind"], item["meta"]
    if meta.get("title"):
        return meta["title"]
    if meta.get("path"):
        return os.path.basename(meta["path"])
    if kind == "text":
        return meta["first"][:60]
    if kind == "table":
        return ", ".join(meta["header"][:5])[:80]
    head = json.loads(item["arrays"][0].tobytes())
    if kind == "number":
        if len(head) > 1:                                        # the system cuts a long title, also in the middle of a number
            return ", ".join(t["name"] for t in head if t["name"])[:80]
        return " ".join(filter(None, (head[0]["name"], head[0]["text"], head[0]["unit"])))
    return ", ".join(s["name"] for s in head["series"] if s["name"])[:80] or head["ylabel"]


def _brief_tile(tile):
    """The number for a line that is read, not copied: 0.33062271895236894 -> 0.3306227."""
    return _tidy(tile["value"]) if isinstance(tile["value"], float) and len(tile["exact"]) > 12 else tile["exact"]


def _tile_text(tile, words, exact=True):
    """``Width: 3.02 mm (2.95 ... 3.05) OK``; *exact*: with all digits of the number."""
    limits = "(%s)" % limits_text(tile["limits"]) if tile["limits"] else ""
    value = (tile["exact"] if exact else _brief_tile(tile)) if tile["text"] else ""
    word = words[tile["state"]] if value.lower() != words[tile["state"]].lower() else ""      # the word itself was the value
    body = " ".join(filter(None, (value, tile["unit"], limits, word, tile.get("note", ""))))
    return "%s: %s" % (tile["name"], body) if tile["name"] else body


def _join_text(old, new):
    first, second = text_of(old), text_of(new)
    form = old["meta"]["format"] if old["meta"]["format"] == new["meta"]["format"] else "markdown"
    between = "" if not first or first.endswith("\n") or second.startswith("\n") else "\n"
    return _text_item(first + between + second, form, cut=old["meta"].get("cut", 0))


def _join_tables(old, new):
    a, b = Table(old), Table(new)
    names = a.names + [n for n in b.names if n not in a.names]
    heads, arrays = [], [None]

    def keep(array):
        arrays.append(np.ascontiguousarray(array))
        return len(arrays) - 1

    def part(table, name, kind):
        """The cells of one table in the form *kind*; empty ones when it has no such column."""
        at = table.names.index(name) if name in table.names else None
        if at is None:
            codes = np.full(table.rows, 2, np.uint8)
            return (np.zeros(table.rows), codes, None) if kind != "text" else ((b"", np.zeros(table.rows, np.int64)), codes, None)
        head, codes = table.columns[at], table._codes[at]
        codes = np.zeros(table.rows, np.uint8) if codes is None else codes
        if kind != "text":
            return table._data[at], codes, table._marks[at]
        if head["type"] == "text":
            return (table._blob[at], table._ends[at]), codes, table._marks[at]
        texts = [table.exact(r, at).encode("utf-8") for r in range(table.rows)]
        if head["type"] == "number":
            codes = np.where(codes == 2, 2, 1).astype(np.uint8)
        return (b"".join(texts), np.cumsum([len(t) for t in texts], dtype=np.int64)), codes, table._marks[at]

    count = a.rows + b.rows
    for name in names:
        found = [t.columns[t.names.index(name)] for t in (a, b) if name in t.names and t.rows] or [t.columns[t.names.index(name)] for t in (a, b) if name in t.names]
        kinds = {h["type"] for h in found}
        kind = kinds.pop() if len(kinds) == 1 else "text"
        (one, first, m1), (two, second, m2) = part(a, name, kind), part(b, name, kind)
        head = {"name": name, "type": kind, "unit": next((h["unit"] for h in found if h["unit"]), "")}
        for key in ("limits", "judge"):
            value = next((h[key] for h in reversed(found) if h.get(key)), None)
            if value:
                head[key] = value
        if kind == "text":
            blob = one[0] + two[0]
            if blob:
                head["blob"] = keep(_bytes(blob))
            if count:
                head["ends"] = keep(np.concatenate((np.asarray(one[1], np.int64), np.asarray(two[1], np.int64) + len(one[0]))))
        elif count:
            data = np.concatenate((one, two)) if a.rows and b.rows else one if a.rows else two
            head["data"] = keep(data)
            if kind == "number":
                head["digits"] = decimals_for(data, head.get("limits", ()))
        codes = np.concatenate((first, second))
        if codes.any():
            head["codes"] = keep(codes)
        if m1 is not None or m2 is not None:
            head["marks"] = keep(np.concatenate([np.zeros(t.rows, np.uint8) if m is None else m for t, m in ((a, m1), (b, m2))]))
        heads.append(head)
    body, meta = {"rows": count, "columns": heads}, {"rows": count, "columns": len(names), "header": [n[:40] for n in names[:12]]}
    if a.states is not None or b.states is not None:
        states = np.concatenate([np.zeros(t.rows, np.uint8) if t.states is None else t.states for t in (a, b)])
        body["states"], body["result"] = keep(states), a.result or b.result
        meta["states"] = np.bincount(states, minlength=5)[:5].tolist()
    arrays[0] = _json(body)
    return {"kind": "table", "label": "", "meta": meta, "arrays": arrays}


def _join_numbers(old, new):
    tiles = json.loads(old["arrays"][0].tobytes())
    place = {t["name"]: i for i, t in enumerate(tiles)}
    for tile in json.loads(new["arrays"][0].tobytes()):
        if tile["name"] in place:
            tiles[place[tile["name"]]] = tile
        else:
            tiles.append(tile)
    return _number_item(tiles[-MAX_TILES:])


def _join_graphs(old, new):
    heads = [json.loads(i["arrays"][0].tobytes()) for i in (old, new)]
    body, arrays = {**heads[0], **{k: v for k, v in heads[1].items() if v}}, [None]
    body["series"], total = [], 0
    names = list(dict.fromkeys(s["name"] for h in heads for s in h["series"]))
    if heads[0].get("categories") != heads[1].get("categories") or heads[0].get("time") != heads[1].get("time"):
        return new                                               # other names below the bars: nothing to put behind each other
    for name in names:
        parts = [next(((s, i) for s in h["series"] if s["name"] == name), None) for h, i in zip(heads, (old, new))]
        head, item = next(p for p in reversed(parts) if p)
        ys = [p[1]["arrays"][p[0]["y"]] for p in parts if p]
        xs = [p[1]["arrays"][p[0]["x"]] if "x" in p[0] else None for p in parts if p]
        entry = {"name": name, "style": head["style"], "y": len(arrays)}
        if head["style"] == "edges" or heads[1].get("categories"):
            ys, xs = ys[-1:], xs[-1:]                            # new counts take the place of the old ones
        y = np.concatenate(ys)
        arrays.append(y)
        if any(x is not None for x in xs):
            filled, start = [], 0
            for x, one in zip(xs, ys):
                x = np.arange(start, start + len(one), dtype=np.float64) if x is None else x
                filled.append(x)
                start = int(x[-1]) + 1 if len(x) and math.isfinite(x[-1]) else start
            entry["x"] = len(arrays)
            arrays.append(np.concatenate(filled))
        total += len(y)
        body["series"].append(entry)
    arrays[0] = _json(body)
    return {"kind": "graph", "label": "", "meta": {"series": len(names), "points": total}, "arrays": arrays}


# --------------------------------------------------------------------------- #
# for show, the command line and MCP
# --------------------------------------------------------------------------- #
_VIEW_WORDS = ("format", "columns", "units", "unit", "limits", "marks", "digits", "name", "state", "x", "names", "style", "xlabel", "ylabel", "log", "bins",
               "encoding", "delimiter", "decimal", "header", "skip_footer")


def ready(value, title=None, kind=None, append=False, **words):
    """For ``show``: ``(item, title)`` when it is about a text, a table, a number or a graph, else ``(None, title)``.

    *words* holds ``text=``, ``table=``, ``number=`` or ``graph=`` and what belongs to them; *value* may also be such a thing itself.
    """
    taken = take(words)
    if taken is not None:
        kind, given, options = taken
        if value is not None and kind != "graph":
            raise ValueError("%s and something else to show in one call: call show once for each, with a window name for each" % kind)
        if value is not None:
            options["x"] = value                                 # show(graph=..., x=[...])
        value = given
    else:
        options = {k: words.pop(k) for k in _VIEW_WORDS if k in words}
        if value is None:
            raise TypeError('show what? For example show("out.png"), show(text="..."), show(table=[...]), show(number=3.02) or show(graph=[3, 5, 4])')
        kind = kind or guess(value)
    if words:
        raise TypeError("show has no argument %r" % next(iter(words)))
    options = {k: v for k, v in options.items() if v is not None}
    if kind not in KINDS:
        if options:
            raise TypeError("%s belongs to a text, a table, a number or a graph: say which, for example show(table=...)" % next(iter(options)))
        return None, title
    item = pack(value, kind, append, title or "", **options)
    return item, title or (None if append else headline(item))   # the newest line of a log is no title


def take(words):
    """Take ``text=``, ``table=``, ``number=`` or ``graph=`` with the words that belong to it out of the keyword arguments of ``show``.

    Returns ``(kind, value, options)`` for ``pack(value, kind=kind, **options)``, or ``None`` when none of the four was given.
    What belongs to the window (window, place, title ...) stays in *words*.
    """
    found = [k for k in KINDS if words.get(k) is not None]
    for kind in KINDS:
        if kind in words and kind not in found:
            del words[kind]
    if not found:
        return None
    if len(found) > 1:
        raise ValueError("%s in one call: call show once for each of them, with a window name for each" % " and ".join(found))
    kind = found[0]
    value = words.pop(kind)
    return kind, value, {k: words.pop(k) for k in _VIEW_WORDS if k in words}


_SLIPS = {"table": {"unit": "units", "limit": "limits", "column": "columns", "mark": "marks", "header": "columns"},
          "number": {"units": "unit", "limit": "limits", "label": "name"},
          "graph": {"limit": "limits", "type": "style", "kind": "style", "labels": "names", "x_label": "xlabel", "y_label": "ylabel"}}


def fold(arguments):
    """For the arguments of an MCP tool: words that belong to the value and stand beside it, ``table=[...], units={...}``, go into
    the value, ``table={"rows": [...], "units": {...}}``. Both ways of writing mean the same."""
    kind = next((k for k in ("table", "number", "graph") if arguments.get(k) is not None), None)
    for word, meant in _SLIPS.get(kind, {}).items():             # unit for units and the like
        if word in arguments and meant not in arguments and not (word == "header" and isinstance(arguments[word], (bool, int))):     # header=3 is a line
            arguments[meant] = arguments.pop(word)
    words = {k: arguments.pop(k) for k in OPTIONS.get(kind, ()) if k in arguments}
    words = {k: v for k, v in words.items() if v is not None}
    if words:
        value, inner = arguments[kind], {"table": "rows", "number": "value", "graph": "y"}[kind]
        own = {"table": (*_ROW_WORDS, "columns"), "number": ("value",), "graph": ("y", "series", "values", "counts")}[kind]
        if isinstance(value, str) and value.lstrip()[:1] == "{":
            value = _from_json(value, kind)
        arguments[kind] = {**value, **words} if isinstance(value, dict) and any(k in value for k in own) else {inner: value, **words}
    return arguments


def from_call(arguments, handle=None, path=None):
    """``(kind, value, options)`` like :func:`take`, for the arguments of an MCP tool, or ``None``.

    *handle*: ``f(text) -> value`` for a text that begins with ``fullseye://``. *path*: ``f(name) -> name`` checks that a file
    may be read (raises when not); without it no file is read.
    """
    taken = take(fold(arguments))
    if taken is None:
        return None
    kind, value, options = taken
    endings = TEXT_FILES if kind == "text" else COLUMN_FILES

    def fetch(text):
        name = text.strip()
        if name.startswith("fullseye://"):
            if handle is None:
                raise ValueError("%s: a handle cannot be shown here" % kind)
            found = handle(name)
            if isinstance(found, np.ndarray) and (found.ndim > 2 or found.ndim == 2 and found.shape[1] > 64):
                raise ValueError("%s is a picture of %s, no %s: show(handle=...) shows it" % (name, " x ".join(map(str, found.shape)), kind))
            return found
        if "\n" in name or len(name) > 1000 or os.path.splitext(name)[1].lower() not in endings or " " in name and kind == "text":
            return text
        if path is None:
            raise ValueError("%s: files cannot be read here; give the content" % kind)
        from pathlib import Path
        return Path(path(name))
    if isinstance(value, str):
        found = fetch(value)
        if kind == "text" and found is value and os.path.splitext(value.strip())[1].lower() in endings:
            options["format"] = options.get("format") or "markdown"   # a sentence that ends with the name of a file is no file
        value = found
    elif isinstance(value, dict):
        value = {k: _fetched(v, k in (*_ROW_WORDS, "columns", "y", "value", "series"), fetch) for k, v in value.items()}
    return kind, value, options


def _fetched(value, source, fetch):
    """The value itself, or what the handle or the file is that stands in its place; one level deep, for a handle for each column."""
    if isinstance(value, str):
        return fetch(value) if source or value.startswith("fullseye://") else value
    if isinstance(value, dict):
        return {k: fetch(v) if isinstance(v, str) and v.startswith("fullseye://") else v for k, v in value.items()}
    return value


@_kind_keywords(sort="data_kind")
def of_result(value, data_kind=""):
    """What a result that is no picture is shown as: a text, one number, a row of numbers as a graph, all else as a table.
    ``None`` when it fits none of them. *data_kind* is the operator's output data kind.
    表示方法を選ぶときに演算子の出力データ種を使う。"""
    if isinstance(value, str):
        return "text"
    if _number(value) is not None or isinstance(value, (bool, np.bool_)):
        return "number"
    if isinstance(value, np.ndarray) and not value.dtype.names:
        if value.dtype.kind not in "biuf" or value.ndim > 2 or value.size == 0:
            return None
        if value.size == 1:
            return "number"
        if value.ndim == 1:
            return "table" if data_kind in ("indices", "tokens", "pairs") else "graph"
        return "table" if value.shape[1] <= 64 else None
    if isinstance(value, bytes) or value is None:
        return None
    try:
        kind = guess(value) or "table"
        pack(value, kind)
    except (TypeError, ValueError, OSError):
        return None
    return kind


_MARKDOWN = re.compile(r"^#{1,6} \S|^```|^\|?[ :]*-{3,}[ :]*\||\*\*\S[^*\n]*\*\*|<(?:span|font|mark|b|i|code|br)\b", re.M)


def add_arguments(parser):
    """The four words and what belongs to them for ``argparse``."""
    group = parser.add_argument_group("text, tables, numbers and graphs", "VALUE may be a file, or - for the standard input")
    group.add_argument("--text", metavar="VALUE", help="text in colour: Markdown, <span style=color:red>, ANSI colours; a .md, .txt or .log file")
    group.add_argument("--table", metavar="VALUE", help="a .csv or .json file, or rows as JSON")
    group.add_argument("--number", metavar="VALUE", help="a value in large figures, for example 3.02")
    group.add_argument("--graph", metavar="VALUE", help="a .csv file or numbers such as 3,5,4")
    group.add_argument("--append", action="store_true", help="add to what the window shows instead of replacing it")
    group.add_argument("--name", help="name of the number")
    group.add_argument("--unit", help="unit of the number")
    group.add_argument("--limits", help="2.95,3.05 for a number or graph; area=0:800,width=2: for a table")
    group.add_argument("--units", help="units of the columns: area=px,width=mm")
    group.add_argument("--columns", help="the columns to show, in this order: grain,area")
    group.add_argument("--x", help="the column for the horizontal axis")
    group.add_argument("--style", help="line, steps, bars, histogram or points")
    group.add_argument("--xlabel", help="text at the horizontal axis")
    group.add_argument("--ylabel", help="text at the vertical axis")
    group.add_argument("--format", help="markdown, plain or ansi")
    return group


def from_arguments(args, stdin=None):
    """The parsed command line -> the keyword arguments for ``show``. ``fullseye show grains.csv --limits area=0:800`` needs none
    of the four words, ``fullseye show data.csv --x time`` is a graph, and ``fullseye show -`` shows the text that is piped in."""
    words = {k: getattr(args, k, None) for k in KINDS}
    words = {k: v for k, v in words.items() if v is not None}
    files = getattr(args, "files", None) or []
    if len(words) > 1:
        take(dict(words))                                        # says what is wrong
    if not words and files == ["-"]:
        words["text"] = files.pop()
    elif not words and len(files) == 1 and any(getattr(args, k, None) for k in ("x", "style", "xlabel", "ylabel")):
        words["graph"] = files.pop()
    kind, value = next(iter(words.items()), (None, ""))
    if value == "-":
        import sys
        stream = stdin or sys.stdin
        data = getattr(stream, "buffer", stream).read()
        value = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        value = value.lstrip("\ufeff")
        if kind == "text" and not getattr(args, "format", None) and "\x1b" not in value:
            words["format"] = "markdown" if _MARKDOWN.search(value) else "plain"   # the output of a program, or a report
    elif kind == "text" and "\n" not in value and not re.search(r"[A-Za-z]:\\", value):
        value = value.replace("\\n", "\n").replace("\\t", "\t")  # written in one argument
    if kind == "graph" and re.fullmatch(r"\s*[-+\d.eE]+(?:[\s,;]+[-+\d.eE]+)+\s*", value):
        value = [float(v) for v in re.split(r"[\s,;]+", value.strip())]
    elif kind == "number":
        value = _word_or_number(value)
    if kind:
        words[kind] = value
    for key in ("name", "unit", "style", "xlabel", "ylabel", "format"):
        if getattr(args, key, None):
            words[key] = getattr(args, key)
    if getattr(args, "x", None):
        words["x"] = args.x
    if getattr(args, "columns", None):
        words["columns"] = [c.strip() for c in args.columns.split(",")]
    if getattr(args, "units", None):
        words["units"] = dict(_pairs(args.units, "--units area=px,width=mm"))
    if getattr(args, "limits", None):
        words["limits"] = _written_limits(args.limits)
    if getattr(args, "append", False):
        words["append"] = True
    return {k: v for k, v in words.items() if v is not None}


def _pairs(text, right):
    for part in text.split(","):
        name, equal, value = part.partition("=")
        if not equal:
            raise ValueError("%r: write %s" % (text, right))
        yield name.strip(), value.strip()


def _written_limits(text):
    right = "--limits 2.95,3.05, or for a table --limits area=0:800,width=2:"

    def ends(part, separator):
        try:
            return [float(v) if v.strip() not in ("", "none", "null") else None for v in part.split(separator)]
        except ValueError:
            raise ValueError("%r: write %s" % (text, right)) from None
    if "=" in text:
        return {name: ends(value, ":") for name, value in _pairs(text, right)}
    return ends(text, ":" if ":" in text else ",")


def _word_or_number(text):
    word = text.strip()
    if _NUMBER.fullmatch(word):
        return int(word) if word.lstrip("+-").isdigit() else float(word)
    return text


# --------------------------------------------------------------------------- #
# words of the windows
# --------------------------------------------------------------------------- #
_words = None


def tr(text):
    """A word in the language of the windows: the table of this module first, then that of the picture window and Studio."""
    global _words
    code = language()
    if code == "en" or not text:
        return text
    if _words is None:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "studio_assets", "fullseye_view_text_i18n.json"), encoding="utf-8") as fh:
                _words = json.load(fh)["strings"]
        except (OSError, ValueError, KeyError):
            _words = {}
    found = _words.get(text, {}).get(code)
    if found:
        return found
    try:
        import fullseye_view_widget
        return fullseye_view_widget.tr(text)
    except ImportError:
        return text


def language():
    try:
        import fullseye_view_widget
        return fullseye_view_widget.language()
    except ImportError:
        code = os.environ.get("FULLSEYE_LANG", "en").strip().lower()
        return code if code in ("en", "ja", "zh", "tw", "ko", "de", "hi") else "en"


def _state_words():
    return tuple(tr(w) for w in STATE_WORDS)


# --------------------------------------------------------------------------- #
# colours
# --------------------------------------------------------------------------- #
#: Colours of the series: eight hues in an order in which neighbours stay apart, also for colour-blind eyes. Tested on both grounds.
_SERIES = {"panel": ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"),
           "instrument": ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263")}


def _mix(a, b, share):
    pick = lambda c: [int(c[i:i + 2], 16) for i in (1, 3, 5)]    # noqa: E731
    return "#%02x%02x%02x" % tuple(round(u + (v - u) * share) for u, v in zip(pick(a), pick(b)))


@functools.lru_cache(4096)
def readable(colour, ground, least=4.5):
    """*colour*, moved towards white or black until it can be read on *ground*."""
    if studio_theme.contrast(colour, ground) >= least:
        return colour
    goal = "#ffffff" if studio_theme.luminance(ground) < 0.18 else "#000000"
    for step in range(1, 20):
        moved = _mix(colour, goal, step / 20)
        if studio_theme.contrast(moved, ground) >= least:
            return moved
    return goal


def on_ground(ground, text):
    """The colour for text without a colour of its own on a coloured ground: that of the window, else black or white."""
    if studio_theme.contrast(text, ground) >= 4.5:
        return text
    return max(("#000000", "#ffffff"), key=lambda c: studio_theme.contrast(c, ground))


class Look:
    """Colours and sizes of one drawing: the theme of the window, or white paper for slides and reports."""

    def __init__(self, paper=False, zoom=1.0):
        name = "panel" if paper else studio_theme.current_name()
        p = studio_theme.PALETTES[name]
        self.paper, self.zoom, self.name = paper, zoom, name
        self.ground = "#ffffff" if paper else p["editor"]
        self.text, self.muted, self.accent, self.title = p["text"], p["muted"], p["accent"], p["title"]
        self.line = _mix(self.ground, p["text"], 0.22)
        self.faint_line = _mix(self.ground, p["text"], 0.10)
        self.block = _mix(self.ground, p["text"], 0.06)
        self.head = "#e6e9ed" if paper else p["bg2"] if name == "instrument" else "#e6e9ed"
        self.select, self.select_text = p["accent"], p["accent_ink"]
        self.series = _SERIES[name]
        self.states = (self.text, readable(p["ok"], self.ground), readable(p["warn"], self.ground), readable(p["err"], self.ground), self.muted)
        self.px = 14 * zoom

    def css(self, style):
        parts, size = [], style.size
        colour, ground = style.colour, style.ground
        if style.turned:
            colour, ground = ground or self.ground, colour or self.text
        if style.code:
            size *= 0.95
            parts.append("font-family:%s" % ",".join("'%s'" % f for f in studio_theme.code_families()))
            ground = ground or self.block
        if ground:
            parts.append("background-color:%s" % ground)
        if colour or style.ground or style.turned:
            parts.append("color:%s" % (readable(colour, ground or self.ground) if colour else on_ground(ground, self.text)))
        elif style.faint:
            parts.append("color:%s" % self.muted)
        if style.bold:
            parts.append("font-weight:700")
        if style.italic:
            parts.append("font-style:italic")
        if style.under or style.strike:
            parts.append("text-decoration:%s" % " ".join(w for w, on in (("underline", style.under), ("line-through", style.strike)) if on))
        if style.script:
            parts.append("vertical-align:%s" % style.script)
        if size != 1.0:
            parts.append("font-size:%dpx" % max(7, round(self.px * size)))
        return ";".join(parts)


# --------------------------------------------------------------------------- #
# blocks -> HTML for a text document of Qt (and for the clipboard)
# --------------------------------------------------------------------------- #
def web_text(blocks, look):
    """The blocks as HTML. Every piece of text is escaped; the only addresses in it are plain text."""
    out, lists = [], []                                          # lists: tags of the open lists

    def runs(parts, bold=False, size=1.0):
        done = []
        for text, style in parts:
            if bold or size != 1.0:
                style = style._replace(bold=style.bold or bold, size=style.size * size)
            css = look.css(style)
            body = html.escape(text).replace("\n", "<br>")
            done.append('<span style="%s">%s</span>' % (css, body) if css else body)
        return "".join(done)

    def close(depth=0):
        while len(lists) > depth:
            out.append("</li></%s>" % lists.pop())

    gap, before = max(4, round(look.px * 0.55)), ""
    mono = ",".join("'%s'" % f for f in studio_theme.code_families())
    for block in blocks:
        kind = block[0]
        if kind == "item":
            _kind, depth, number, words = block
            depth = min(depth, len(lists))                       # no step may be left out
            tag = "ol" if number else "ul"
            if len(lists) > depth + 1:
                close(depth + 1)
            if len(lists) == depth + 1:
                out.append("</li>")
                if lists[-1] != tag:
                    out.append("</%s><%s style=\"margin-top:0;margin-bottom:%dpx\">" % (lists.pop(), tag, gap))
                    lists.append(tag)
            else:
                out.append('<%s%s style="margin-top:%dpx;margin-bottom:%dpx">' % (tag, ' start="%d"' % number if number > 1 else "", 0, 0 if lists else gap))
                lists.append(tag)
            out.append('<li style="margin-top:1px;margin-bottom:2px">%s' % runs(words))
            before = kind
            continue
        close()
        above = gap if before in ("p", "h", "mono", "item") else 0   # a frame does not see the margin of the text above it
        before = kind
        if kind == "p":
            out.append('<p style="margin-top:0;margin-bottom:%dpx">%s</p>' % (gap, runs(block[1])))
        elif kind == "h":
            size = {1: 1.5, 2: 1.25, 3: 1.1}.get(block[1], 1.0)
            out.append('<p style="margin-top:%dpx;margin-bottom:%dpx;color:%s">%s</p>' % (
                round(look.px * 0.7) if out else 0, gap, look.title, runs(block[2], True, size)))
        elif kind == "mono":
            out.append('<p style="margin-top:0;margin-bottom:%dpx;line-height:125%%;white-space:pre-wrap;font-family:%s">%s</p>' % (gap, mono, runs(block[1])))
        elif kind == "code":
            out.append('<table width="100%%" cellspacing="0" cellpadding="%d" style="margin-top:%dpx;margin-bottom:%dpx"><tr><td style="background-color:%s">'
                       '<p style="margin:0;line-height:125%%;white-space:pre-wrap;font-family:%s;color:%s">%s</p></td></tr></table>' % (
                           round(look.px * 0.55), above, gap, look.block, mono, look.text, html.escape(block[1]).replace("\n", "<br>")))
        elif kind == "quote":
            out.append('<table width="100%%" cellspacing="0" cellpadding="0" style="margin-top:%dpx;margin-bottom:%dpx"><tr>'
                       '<td width="3" style="background-color:%s"></td><td style="padding-left:%dpx">%s</td></tr></table>' % (
                           above, gap, look.line, round(look.px * 0.7), web_text(block[1], look)))
        elif kind == "table":
            _kind, sides, rows = block
            pad, body = round(look.px * 0.35), []
            for r, row in enumerate(rows):
                cells = "".join('<td align="%s" style="border:1px solid %s;padding:%dpx %dpx;%s%s">%s</td>' % (
                    side, look.line, pad, 2 * pad, "background-color:%s;" % look.block if r == 0 else "",
                    "white-space:nowrap" if len(plain_runs(cell)) <= 24 else "", runs(cell, r == 0) or "&nbsp;")
                    for side, cell in zip(sides, row))
                body.append("<tr>%s</tr>" % cells)
            out.append('<table cellspacing="0" cellpadding="0" style="border-collapse:collapse;border:1px solid %s;margin-top:%dpx;margin-bottom:%dpx">%s</table>' % (
                look.line, above, gap, "".join(body)))
        elif kind == "rule":
            out.append('<table width="100%%" cellspacing="0" cellpadding="0" style="margin-top:%dpx;margin-bottom:%dpx"><tr>'
                       '<td height="1" style="background-color:%s;font-size:1px"></td></tr></table>' % (gap, gap, look.line))
    close()
    return "".join(out)


# --------------------------------------------------------------------------- #
# drawing with Qt's painter: signs, figures, graphs
# --------------------------------------------------------------------------- #
def draw_sign(p, QtGui, QtCore, x, y, size, state, look, on=None):
    """A sign that can be told apart without its colour: tick in a circle, cross in a square, ! in a triangle, and an empty
    circle with a stroke through it for "no value to judge"."""
    if not state:
        return
    F, Qt = QtCore.QPointF, QtCore.Qt
    p.save()
    try:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colour = QtGui.QColor(on or look.states[state])
        ink = QtGui.QColor(look.ground if on is None else look.select)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        s = size / 16.0
        at = lambda a, b: F(x + a * s, y + b * s)                    # noqa: E731
        pen = QtGui.QPen(ink, max(1.3, 2.0 * s))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if state == GOOD:
            p.drawEllipse(QtCore.QRectF(x + s, y + s, 14 * s, 14 * s))
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline([at(4.8, 8.3), at(7.1, 10.6), at(11.3, 5.8)])
        elif state == BAD:
            p.drawRoundedRect(QtCore.QRectF(x + 1.5 * s, y + 1.5 * s, 13 * s, 13 * s), 2.5 * s, 2.5 * s)
            p.setPen(pen)
            p.drawLine(at(5.3, 5.3), at(10.7, 10.7))
            p.drawLine(at(10.7, 5.3), at(5.3, 10.7))
        elif state == WARN:
            p.drawPolygon([at(8, 1), at(15.4, 14.3), at(0.6, 14.3)])
            p.setPen(pen)
            p.drawLine(at(8, 5.8), at(8, 9.3))
            p.drawPoint(at(8, 11.9))
        else:
            pen.setColor(colour)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QtCore.QRectF(x + 2 * s, y + 2 * s, 12 * s, 12 * s))
            p.drawLine(at(12.1, 3.9), at(3.9, 12.1))
    finally:
        p.restore()


def _font(QtGui, base, px, bold=False):
    font = QtGui.QFont(base)
    font.setPixelSize(max(1, round(px)))
    font.setBold(bold)
    return font


def _grid(count, width, height):
    """Columns and rows of tiles so that the figures become as large as possible."""
    best = None
    for across in range(1, count + 1):
        down = math.ceil(count / across)
        size = min(width / across / 3.1, height / down / 1.6)
        if best is None or size > best[0] + 1e-9:
            best = size, across, down
    return best[1], best[2]


def draw_numbers(p, QtGui, QtCore, width, height, tiles, look, font, words):
    """One tile for each value: name, large figure with unit, limits as a small scale, sign and word."""
    Qt, R = QtCore.Qt, QtCore.QRectF
    across, down = _grid(len(tiles), width, height)
    gap = 10 if min(width / across, height / down) > 90 else 4
    w, h = (width - gap * (across + 1)) / across, (height - gap * (down + 1)) / down
    fits = lambda text, px, bold=False: QtGui.QFontMetricsF(_font(QtGui, font, px, bold)).horizontalAdvance(text)   # noqa: E731
    alone = [not t["text"] or t["state"] != NONE and state_code(t["text"]) == t["state"] for t in tiles]   # a judgement alone: sign and word are the figure
    has_limits = any(t["limits"] for t in tiles)
    has_state = any(t["state"] and not a for t, a in zip(tiles, alone))
    has_name = any(t["name"] for t in tiles)
    has_note = any(t.get("note") for t in tiles)
    inner = w - 2 * min(16, w * 0.06)
    # one size of figures for all tiles: what stands side by side is compared
    rows = 1.0 + 0.42 * has_name + 0.55 * has_limits + 0.38 * has_state + 0.3 * has_note
    size = min(h * 0.82 / rows / 1.12, 160)
    for tile, judged in zip(tiles, alone):
        text = tile["text"] or words[tile["state"]]
        wide = fits(text, 100, True) + (fits(" " + tile["unit"], 45) if tile["unit"] else 0) + (110 if judged else 0)
        size = min(size, 100 * inner / max(wide, 1))

    def too_wide(px):
        return any(fits(t["text"] or words[t["state"]], px, True) + (px if a else 0) + (0.16 * px + fits(t["unit"], px * 0.45) if t["unit"] else 0) > inner
                   for t, a in zip(tiles, alone))
    size = max(math.floor(size), 9)
    while size > 6 and too_wide(size):                           # whole pixels and hinting: a number is never cut to "0.2..."
        size -= 1
    small = max(9.0, min(size * 0.36, 22))
    # what gives way in a small tile, in this order: the note, the words of the limits go beside the judgement, the scale, the limits. Never the judgement.
    line = lambda px: px * 1.32                                  # noqa: E731
    has_scale, beside = has_limits, False

    def needed():
        return (line(small) if has_name else 0) + size * 1.12 + (small * 0.9 if has_scale else 0) + (line(small) if has_limits and not beside else 0) + \
            (line(small) if has_state else 0) + (line(small * 0.9) if has_note else 0)
    if needed() > h - 6:
        has_note = False
    if needed() > h - 6 and has_state:
        beside = True
    if needed() > h - 6:
        has_scale = False
    if needed() > h - 6:
        has_limits, beside = False, False
    for i, tile in enumerate(tiles):
        x, y = gap + (i % across) * (w + gap), gap + (i // across) * (h + gap)
        state = tile["state"]
        p.setPen(QtGui.QPen(QtGui.QColor(look.states[state] if state in (WARN, BAD) else look.line), 1.6 if state in (WARN, BAD) else 1))
        p.setBrush(QtGui.QColor(_mix(look.ground, look.states[state], 0.09) if state in (WARN, BAD) else look.block))
        p.drawRoundedRect(R(x + 0.5, y + 0.5, w - 1, h - 1), 6, 6)
        left = x + (w - inner) / 2
        top = y + max(2, (h - needed()) / 2)
        elide = lambda text, px, bold=False, room=inner: tips.elided(p, text, room, R(x, y, w, h), QtGui.QFontMetricsF(_font(QtGui, font, px, bold)))   # noqa: E731
        if has_name:
            p.setFont(_font(QtGui, font, small))
            p.setPen(QtGui.QColor(look.muted))
            p.drawText(R(left, top, inner, line(small)), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elide(tile["name"], small))
            top += line(small)
        x0 = left
        if alone[i]:
            draw_sign(p, QtGui, QtCore, left, top + size * 0.16, size * 0.8, state, look)
            x0 += size * 1.0
        text = tile["text"] or words[state]
        p.setFont(_font(QtGui, font, size, True))
        p.setPen(QtGui.QColor(look.states[state] if alone[i] else look.text))
        if fits(text, size, True) > inner - (x0 - left) + 0.5:   # half of a number would be a wrong number
            text = "\u2026" if tile["value"] is not None else elide(text, size, True, inner - (x0 - left))
        base = top + size * 0.95
        p.drawText(QtCore.QPointF(x0, base), text)
        if tile["unit"]:
            p.setPen(QtGui.QColor(look.muted))
            x1 = x0 + fits(text, size, True) + size * 0.16
            p.setFont(_font(QtGui, font, size * 0.45))
            p.drawText(QtCore.QPointF(x1, base), elide(tile["unit"], size * 0.45, room=max(0, left + inner - x1)))
        top += size * 1.12
        if has_scale:
            if tile["limits"]:
                _scale(p, QtGui, QtCore, left, top + small * 0.35, inner, max(4.0, small * 0.32), tile, look)
            top += small * 0.9
        if has_limits:
            if tile["limits"]:
                p.setFont(_font(QtGui, font, small * 0.92))
                p.setPen(QtGui.QColor(look.muted))
                p.drawText(R(left, top, inner, line(small)), Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if beside else Qt.AlignmentFlag.AlignLeft),
                           elide(limits_text(tile["limits"]) + (" " + tile["unit"] if tile["unit"] and not beside else ""), small * 0.92, room=inner * (0.6 if beside else 1)))
            top += 0 if beside else line(small)
        if has_state:
            if state and not alone[i]:
                draw_sign(p, QtGui, QtCore, left, top + small * 0.1, small * 1.1, state, look)
                p.setFont(_font(QtGui, font, small, True))
                p.setPen(QtGui.QColor(look.states[state]))
                p.drawText(R(left + small * 1.5, top, inner - small * 1.5, line(small)), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, words[state])
            top += line(small)
        if has_note and tile.get("note"):
            p.setFont(_font(QtGui, font, small * 0.9))
            p.setPen(QtGui.QColor(look.muted))
            p.drawText(R(left, top, inner, line(small * 0.9)), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elide(tile["note"], small * 0.9))


def _scale(p, QtGui, QtCore, x, y, width, height, tile, look):
    """The allowed range as a bar and the value as a mark on it. A value far outside stands at the end."""
    low, high = tile["limits"]
    value = tile["value"]
    span = (high - low) if None not in (low, high) and high > low else abs(high if low is None else low) or 1.0
    a, b = (low if low is not None else high - span), (high if high is not None else low + span)
    first, last = a - 0.35 * span, b + 0.35 * span
    place = lambda v: x + width * min(1.0, max(0.0, (v - first) / (last - first)))   # noqa: E731
    Qt = QtCore.Qt
    p.save()
    try:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(_mix(look.ground, look.text, 0.14)))
        p.drawRoundedRect(QtCore.QRectF(x, y, width, height), height / 2, height / 2)
        left, right = x if low is None else place(a), x + width if high is None else place(b)
        p.setBrush(QtGui.QColor(_mix(look.ground, look.states[GOOD], 0.55)))
        p.drawRect(QtCore.QRectF(left, y, right - left, height))
        if value is not None:
            at = place(value)
            p.setBrush(QtGui.QColor(look.states[tile["state"]] if tile["state"] in (WARN, BAD) else look.text))
            p.setPen(QtGui.QPen(QtGui.QColor(look.ground), 1))
            p.drawRoundedRect(QtCore.QRectF(at - height * 0.42, y - height * 0.7, height * 0.84, height * 2.4), height * 0.3, height * 0.3)
    finally:
        p.restore()


# -- graph ------------------------------------------------------------------------------ #
def _whole(arrays):
    """Do these numbers only count something? Then there is no tick at 1.5."""
    for a in arrays:
        if a.dtype.kind == "f" and (a.size > 100_000 or not np.array_equal(a[np.isfinite(a)], np.round(a[np.isfinite(a)]))):
            return False
    return True


#: Qt lays out a whole line at once, and the time grows faster than its length: 1 MB without a line end took a minute. A longer line than this stands
#: in pieces, and ``CUT`` (two signs without width that the text itself does not have, see :func:`mark_for`) at the end of a piece says that the line goes on. What is copied or saved has no trace of it.
PIECE, CUT = 4096, "\u2060\u2060"


def mark_for(text):
    """What says in this text that a line goes on: a sign without width that is not in it. ``""`` = it has them all, and nothing is cut."""
    if len(text) <= PIECE:
        return ""
    whole = html.unescape(text) if "&" in text else text
    return next((sign * 2 for sign in "\u2060\u2063\u2064\u2062\u2061" if sign not in whole), "")


def in_pieces(text, column=0, cut=CUT):
    """``(text, column)``: *text* with ``CUT`` and a line end wherever a line would be longer than ``PIECE``; *column*: how much of its first
    line stands there already, and the same for what follows."""
    if not cut or column + len(text) <= PIECE:
        end = text.rfind("\n")
        return text, len(text) - end - 1 if end >= 0 else column + len(text)
    out = []
    for i, line in enumerate(text.split("\n")):
        column, at, parts = 0 if i else column, 0, []
        while column + len(line) - at > PIECE:
            end = at + PIECE - column
            blank = line.rfind(" ", max(at, end - PIECE // 8), end)
            end = blank + 1 if blank >= 0 else end
            while end < len(line) and end > at + 1 and (unicodedata.combining(line[end]) or line[end] in "\u200d\ufe0f" or line[end - 1] == "\u200d"):
                end -= 1
            parts.append(line[at:end])
            at, column = end, 0
        parts.append(line[at:])
        column += len(line) - at
        out.append((cut + "\n").join(parts))
    return "\n".join(out), column


def html_in_pieces(page, cut=CUT):
    """The same for HTML that is only shown: a paragraph longer than ``PIECE`` gets ``CUT`` and a line break; the tags stay as they are."""
    if not cut or len(page) <= PIECE:
        return page
    out, column = [], 0
    for part in re.split("(<[^>]*>)", page):
        if part.startswith("<"):
            column = column if re.match("</?(?:a|b|i|s|u|em|strong|code|span|font|del|sub|sup|img)\\b", part) else 0
        elif part:
            made, column = in_pieces(html.unescape(part), column, cut)
            part = html.escape(made, quote=False).replace(cut + "\n", cut + "<br>") if cut in made else part
        out.append(part)
    return "".join(out)


def html_whole(page, cut=CUT):
    """HTML of Qt without the pieces, for the clipboard and for files."""
    return re.sub(cut + "((?:</span>)?)</p>\\s*<p[^>]*>", "\\1", page.replace(cut + "<br />", "")).replace(cut, "") if cut and cut in page else page


def _labels(ticks, low, high):
    """``(labels, factor)`` for positions on an even axis."""
    top = max(abs(low), abs(high))
    power = 0 if 1e-2 <= top < 1e5 else 3 * math.floor(math.log10(top) / 3)
    values = ticks / 10.0 ** power
    step = float(np.min(np.diff(values))) if len(values) > 1 else abs(float(values[0])) or 1.0 if len(values) else 1.0
    digits = max(0, min(9, -math.floor(math.log10(step) + 1e-9)))
    if digits < 9 and np.any(np.abs(np.round(values, digits) - values) > 1e-6 * step):
        digits += 1
    small = str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")
    return [shown_number(float(v), digits) for v in values], "\u00d710" + str(power).translate(small) if power else ""


def _axis(low, high, count, log, whole=False):
    """``(positions, labels, factor)`` of the ticks; *factor* is written at the end of the axis when the numbers are long."""
    from annotate import nice_ticks
    if log:
        ticks = nice_ticks(low, high, scale="log")
        if len(ticks) > count:
            tens = ticks[np.isclose(np.log10(ticks) % 1, 0, atol=1e-6) | np.isclose(np.log10(ticks) % 1, 1, atol=1e-6)]
            ticks = tens[:: max(1, math.ceil(len(tens) / count))] if len(tens) > 1 else ticks
        return ticks, ["%g" % t for t in ticks], ""
    ticks = nice_ticks(low, high, max(2, count))
    if whole and np.count_nonzero(ticks == np.round(ticks)) > 1:
        ticks = ticks[ticks == np.round(ticks)]
    labels, factor = _labels(ticks, low, high)
    if len(set(labels)) < len(labels):                           # 1e12 and a little: the same digits everywhere, so a base and the difference
        unit = 10.0 ** (math.ceil(math.log10(float(ticks[-1] - ticks[0]))) + 1)
        base = float("%.15g" % (math.floor(low / unit) * unit))
        rest = np.array([float("%.6g" % (t - base)) for t in ticks])
        if len(set(rest.tolist())) == len(rest):
            labels, factor = _labels(rest, float(rest[0]), float(rest[-1]))
            factor = (factor + " " if factor else "") + ("+" if base >= 0 else "\u2212") + "%.15g" % abs(base)
    return ticks, labels, factor


_SECONDS = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800, 604800, 1209600)


def _time_axis(low, high, width, wide, kind):
    """The same for dates and times: ticks at full seconds, minutes, hours, days, months. *factor* is the day or year that all ticks share."""
    from annotate import nice_ticks
    span, day = high - low, 86400
    clock = lambda v: time_text(v, "clock")                      # noqa: E731
    if span < 2:                                                 # parts of a second
        base = math.floor(low)
        ticks = nice_ticks(low - base, high - base, max(2, int(width / (wide * 1.7)))) + base
        labels = [clock(v % day if kind == "date" else v) for v in ticks.tolist()]
    else:
        step = next((s for s in _SECONDS if span / s <= width / (wide * (1.35 if s < 60 or s >= day else 1.0))), None)
        if step is None or kind == "clock" and step >= day:
            if kind == "clock":
                ticks, labels, _ = _axis(low / 3600, high / 3600, max(2, int(width / wide)), False)
                return np.asarray(ticks) * 3600, ["%s h" % t for t in labels], ""
            first, last = _month(low), _month(high) + 1
            step = next((m for m in (1, 2, 3, 6, 12, 24, 60, 120, 240, 600, 1200, 12000) if (last - first) / m <= width / (wide * 1.2)), 12000)
            months = [m for m in range(first - first % step, last + 1, step)]
            places = [(_first_of(m), m) for m in months if 0 < m // 12 < 10000]
            places = [(v, m) for v, m in places if low <= v <= high]
            return np.array([v for v, _m in places]), ["%04d" % (m // 12) if step >= 12 else "%04d-%02d" % (m // 12, m % 12 + 1) for _v, m in places], ""
        shift = 4 * day if step >= 604800 else 0                 # weeks begin on Monday
        ticks = np.arange(math.ceil((low - shift) / step), math.floor((high - shift) / step) + 1) * float(step) + shift
        if step >= day:
            labels = [_day(v // day)[5:] for v in ticks.tolist()]
        else:
            labels = [_day(v // day)[5:] if kind == "date" and v % day == 0 else clock(v % day if kind == "date" else v)[: -3 if step >= 60 else None] for v in ticks.tolist()]
    if kind == "clock":
        return ticks, labels, ""
    first, last = _day(low // day), _day(high // day)
    if span >= 2 and step >= day:
        first, last = first[:4], last[:4]
    return ticks, labels, first if first == last else "%s \u2026 %s" % (first, last)


def _month(seconds):
    year, month, _ = map(int, _day(seconds // 86400).split("-")) if _day(seconds // 86400) != "?" else (1970, 1, 1)
    return year * 12 + month - 1


def _first_of(month):
    import datetime
    return (datetime.date(month // 12, month % 12 + 1, 1).toordinal() - 719163) * 86400.0


def _range(graph):
    """What the axes cover: ``(x0, x1, y0, y1)``, the plain numbers without room at the edges."""
    logx, logy = "x" in graph.log, "y" in graph.log
    spans = []
    for one in graph.series:
        x, y = np.asarray(one["x"], np.float64), np.asarray(one["y"], np.float64)
        good = np.isfinite(y) & (y > 0 if logy else True)
        xs = x[:-1][good] if len(x) == len(y) + 1 else x[good]
        if one["style"] == "edges":
            xs = x
        xs = xs[np.isfinite(xs) & (xs > 0 if logx else True)]
        ys = y[good]
        if len(xs) and len(ys):
            spans.append((xs.min(), xs.max(), ys.min(), ys.max()))
    if not spans:
        return None
    x0, _, y0, _ = (min(s) for s in zip(*spans))
    _, x1, _, y1 = (max(s) for s in zip(*spans))
    return float(x0), float(x1), float(y0), float(y1)


def draw_graph(p, QtGui, QtCore, width, height, graph, look, font, bare=False, hidden=()):
    """Draw the graph into *width* x *height* and return the :class:`Plot` that turns values into places. *hidden*: "legend", "limits"."""
    Qt, R, F, Colour = QtCore.Qt, QtCore.QRectF, QtCore.QPointF, QtGui.QColor
    Align = Qt.AlignmentFlag
    span = _range(graph)
    px = (12.0 if min(width / 1.5, height) >= 200 else 10.5) * (look.zoom if not bare else 1)
    face = _font(QtGui, font, px)
    metrics = QtGui.QFontMetricsF(face)
    line = metrics.height()
    p.save()
    try:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setFont(face)
        if span is None:
            p.setPen(Colour(look.muted))
            if not bare:
                p.drawText(R(0, 0, width, height), Align.AlignCenter, tr("no finite values"))
            return None
        x0, x1, y0, y1 = span
        logx, logy = "x" in graph.log, "y" in graph.log
        styles = {s["style"] for s in graph.series}
        if graph.limits:
            inside = [v for v in graph.limits if v is not None and (v > 0 or not logy)]
            y0, y1 = min([y0] + inside), max([y1] + inside)
        if styles & {"bars", "edges"} and not logy:
            y0, y1 = min(0.0, y0), max(0.0, y1)
        if y0 == y1:
            room = abs(y0) * 0.1 or 1.0
            y0, y1 = (y0 / 2, y1 * 2) if logy else (y0 - room, y1 + room)
        elif logy:
            y0, y1 = y0 / (y1 / y0) ** 0.04, y1 * (y1 / y0) ** 0.06
        else:
            room = 0.06 * (y1 - y0)
            solid = styles & {"bars", "edges"}
            y0, y1 = (y0 if solid and y0 == 0 else y0 - room), (y1 if solid and y1 == 0 else y1 + room)
        bars = [s for s in graph.series if s["style"] == "bars"]
        if graph.categories:
            x0, x1 = min(x0, 0) - 0.5, max(x1, len(graph.categories) - 1) + 0.5
        elif bars:
            half = 0.5 * min([_spacing(s["x"]) for s in bars])
            x0, x1 = x0 - half, x1 + half
        elif x0 == x1:
            x0, x1 = (x0 / 2, x1 * 2) if logx else (x0 - 0.5, x1 + 0.5)
        elif "edges" not in styles:
            x0, x1 = (x0, x1) if logx else (x0 - 0.015 * (x1 - x0), x1 + 0.015 * (x1 - x0))

        # -- room for the texts ---------------------------------------------------- #
        named = [s for s in graph.series if s["name"]]
        legend = _legend(named, metrics, width - 24, line) if len(graph.series) > 1 and named and height > 95 and not bare and "legend" not in hidden else []
        titles = height > 150 and width > 200 and not bare
        top = 8 + (line * 1.5 if graph.title and titles else 0) + (len(legend) * line * 1.35 + 4 if legend else 0)
        ticks_y, labels_y, factor_y = _axis(y0, y1, int(max(2, (height - top) / max(34, 2.6 * line))), logy, _whole([s["y"] for s in graph.series]))
        left = (0 if bare else 8 + max([metrics.horizontalAdvance(t) for t in labels_y] or [0])) + (line * 1.25 if graph.ylabel and titles else 0) + 6
        right = 8 if bare else 14
        ticks_x, labels_x, factor_x = ([], [], "") if graph.categories or bare else _time_axis(
            x0, x1, max(20.0, width - left - right), metrics.horizontalAdvance("00:00") + 24, graph.time) if graph.time else _axis(x0, x1, int(max(2, (width - left - right) / max(64, 6.5 * px))), logx, _whole([s["x"] for s in graph.series]))
        xlabel = "  ".join(filter(None, (graph.xlabel if titles else "", factor_x)))      # the factor belongs to the numbers: it is never left out
        bottom = 4 if bare else 6 + line + (line * 1.3 if xlabel else 0) + 4
        if factor_y and not bare:
            top += line
        if bare:
            left, top = 4, 4
        plot = Plot(R(left, top, max(20.0, width - left - right), max(16.0, height - top - bottom)), x0, x1, y0, y1, logx, logy)
        area = plot.area

        # -- grid and axes ----------------------------------------------------------- #
        hair = QtGui.QPen(Colour(look.faint_line), 1)
        if not bare:
            for value, label in zip(ticks_y, labels_y):
                y = round(plot.y(value)) + 0.5
                p.setPen(hair)
                p.drawLine(F(area.left(), y), F(area.right(), y))
                p.setPen(Colour(look.muted))
                p.drawText(R(0, y - line, left - 6, 2 * line), Align.AlignRight | Align.AlignVCenter, label)
            if factor_y:
                p.drawText(F(max(2.0, left - 6 - metrics.horizontalAdvance(factor_y)), area.top() - line * 0.45), factor_y)
            below = R(area.left(), area.bottom() + 4, area.width(), line * 1.1)
            if graph.categories:
                _category_labels(p, QtCore, graph.categories, plot, below, metrics)
            else:
                last = -1e9
                for value, label in zip(ticks_x, labels_x):
                    x, half = round(plot.x(value)) + 0.5, metrics.horizontalAdvance(label) / 2
                    p.setPen(QtGui.QPen(Colour(look.line), 1))
                    p.drawLine(F(x, area.bottom()), F(x, area.bottom() + 4))
                    middle = min(max(x, half + 1), width - half - 1)
                    if middle - half > last + 6:
                        p.setPen(Colour(look.muted))
                        p.drawText(R(middle - half - 2, below.top(), 2 * half + 4, below.height()), Align.AlignCenter, label)
                        last = middle + half
            if xlabel:
                p.setPen(Colour(look.muted))
                p.drawText(R(area.left(), below.bottom() + 1, area.width(), line * 1.2), Align.AlignCenter, tips.elided(p, xlabel, area.width(), R(area.left(), below.bottom() + 1, area.width(), line * 1.2), metrics))
            if graph.ylabel and titles:
                p.save()
                try:
                    p.translate(2 + line * 0.55, area.center().y())
                    p.rotate(-90)
                    p.setPen(Colour(look.muted))
                    p.drawText(R(-area.height() / 2, -line * 0.6, area.height(), line * 1.2), Align.AlignCenter,
                               tips.elided(p, graph.ylabel, area.height(), R(-area.height() / 2, -line * 0.6, area.height(), line * 1.2), metrics))
                finally:
                    p.restore()
            if graph.title and titles:
                p.setFont(_font(QtGui, font, px * 1.08, True))
                p.setPen(Colour(look.title))
                p.drawText(R(12, 5, width - 24, line * 1.4), Align.AlignLeft | Align.AlignVCenter, tips.elided(p, graph.title, int(width - 24), R(12, 5, width - 24, line * 1.4)))
                p.setFont(face)
        base = min(max(0.0, y0), y1) if not logy else y0
        p.setPen(QtGui.QPen(Colour(look.line), 1))
        y = round(plot.y(base if styles & {"bars", "edges"} else y0)) + 0.5
        p.drawLine(F(area.left(), y), F(area.right(), y))

        # -- the values --------------------------------------------------------------- #
        p.save()
        try:
            p.setClipRect(area.adjusted(-5, -5, 5, 5))
            histograms = [s for s in graph.series if s["style"] == "edges"]
            for i, one in enumerate(graph.series):
                colour = Colour(look.series[i % 8])
                kind = one["style"]
                if kind == "bars":
                    _draw_bars(p, QtGui, QtCore, plot, one, bars.index(one), len(bars), base, colour, look)
                elif kind == "edges":
                    _draw_histogram(p, QtGui, QtCore, plot, one, len(histograms), base, colour, i)
                elif kind == "points":
                    _draw_points(p, QtGui, QtCore, plot, one, colour, look, i, bare)
                else:
                    _draw_line(p, QtGui, QtCore, plot, one, colour, look, i, kind == "steps", bare)
        finally:
            p.restore()
        if graph.limits and "limits" not in hidden:
            pen = QtGui.QPen(Colour(look.muted), 1.5)
            pen.setDashPattern([4, 3])
            for value, sign in zip(graph.limits, ("\u2265 ", "\u2264 ")):
                if value is None or logy and value <= 0:
                    continue
                y = plot.y(value)
                p.setPen(pen)
                p.drawLine(F(area.left(), y), F(area.right(), y))
                if not bare and area.height() > 60:
                    text = sign + _tidy(value)
                    w = metrics.horizontalAdvance(text)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(Colour(look.ground))
                    place = R(area.right() - w - 6, y - line - 1 if y - line - 2 > area.top() else y + 2, w + 6, line)
                    p.setOpacity(0.8)
                    p.drawRect(place)
                    p.setOpacity(1.0)
                    p.setPen(Colour(look.muted))
                    p.drawText(place, Align.AlignCenter, text)
        y = 6 + (line * 1.5 if graph.title and titles else 0)
        for row in legend:
            x = 12.0
            for one, wide in row:
                i = graph.series.index(one)
                draw_key(p, QtGui, QtCore, x, y + line * 0.6, one["style"], look, i)
                p.setPen(Colour(look.text))
                p.drawText(R(x + 27, y, wide, line * 1.2), Align.AlignLeft | Align.AlignVCenter, tips.elided(p, one["name"], wide, R(x, y, wide + 27, line * 1.2), metrics))
                x += 27 + wide + 16
            y += line * 1.35
    finally:
        p.restore()
    return plot


class Plot:
    """Values -> places inside the drawing, and back."""

    def __init__(self, area, x0, x1, y0, y1, logx, logy):
        self.area, self.logx, self.logy = area, logx, logy
        self.x0, self.x1 = (math.log10(x0), math.log10(x1)) if logx else (x0, x1)
        self.y0, self.y1 = (math.log10(y0), math.log10(y1)) if logy else (y0, y1)

    def _to(self, v, log):
        if not log:
            return v
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log10(np.where(np.asarray(v, np.float64) > 0, v, np.nan))

    def x(self, v):
        return self.area.left() + (self._to(v, self.logx) - self.x0) / (self.x1 - self.x0) * self.area.width()

    def y(self, v):
        return self.area.bottom() - (self._to(v, self.logy) - self.y0) / (self.y1 - self.y0) * self.area.height()

    def value(self, x):
        v = self.x0 + (x - self.area.left()) / self.area.width() * (self.x1 - self.x0)
        return 10.0 ** v if self.logx else v


def _spacing(x):
    x = np.unique(np.asarray(x, np.float64))
    x = x[np.isfinite(x)]
    return float(np.min(np.diff(x))) if len(x) > 1 else 1.0


def _legend(series, metrics, room, line):
    """The names in rows: ``[[(series, width of the name), ...], ...]``."""
    rows, used = [[]], 0
    for one in series:
        wide = min(metrics.horizontalAdvance(one["name"]) + 2, max(60, room * 0.6))
        if rows[-1] and used + 43 + wide > room:
            rows.append([])
            used = 0
        rows[-1].append((one, wide))
        used += 43 + wide
    return rows[:5]


_DASHES = (None, (6, 2.5), (2, 2), (8, 2.5, 2, 2.5))


def _pen(QtGui, QtCore, colour, index, width=2.0):
    """Neighbouring lines differ in colour; from the ninth on also in their dashes, so that no two look the same."""
    pen = QtGui.QPen(colour, width)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap if index < 8 else QtCore.Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    dashes = _DASHES[index // 8 % len(_DASHES)]
    if dashes:
        pen.setDashPattern([d for d in dashes])
    return pen


def _marker(QtGui, QtCore, index, radius):
    """Circle, square, triangle, diamond: the shape says the series, too."""
    path, F = QtGui.QPainterPath(), QtCore.QPointF
    shape = index % 4
    if shape == 0:
        path.addEllipse(F(0, 0), radius, radius)
    elif shape == 1:
        path.addRect(QtCore.QRectF(-0.88 * radius, -0.88 * radius, 1.76 * radius, 1.76 * radius))
    else:
        points = [(0, -1.2), (1.1, 0.8), (-1.1, 0.8)] if shape == 2 else [(0, -1.25), (1.25, 0), (0, 1.25), (-1.25, 0)]
        path.addPolygon(QtGui.QPolygonF([F(a * radius, b * radius) for a, b in points]))
        path.closeSubpath()
    return path


def draw_key(p, QtGui, QtCore, x, y, style, look, index):
    """The sample before a name in the legend, 22 wide: it looks like the marks in the plot."""
    colour = QtGui.QColor(look.series[index % 8])
    if style in ("bars", "edges"):
        p.fillRect(QtCore.QRectF(x + 4, y - 5, 12, 10), colour)
        return
    if style != "points":
        p.setPen(_pen(QtGui, QtCore, colour, index))
        p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + 20, y))
    p.save()
    try:
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.translate(x + 10, y)
        p.drawPath(_marker(QtGui, QtCore, index, 3.8))
    finally:
        p.restore()


def _draw_line(p, QtGui, QtCore, plot, one, colour, look, index, steps, bare):
    x, y = np.asarray(plot.x(one["x"]), np.float64), np.asarray(plot.y(one["y"]), np.float64)
    good = np.isfinite(x) & np.isfinite(y)
    p.setPen(_pen(QtGui, QtCore, colour, index, 1.6 if bare else 2.0))
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    ends = np.flatnonzero(np.diff(np.concatenate(([0], good.astype(np.int8), [0]))))
    for start, stop in zip(ends[::2], ends[1::2]):
        a, b = x[start:stop], y[start:stop]
        if len(a) == 1:
            p.drawPoint(QtCore.QPointF(a[0], b[0]))
            continue
        if steps:
            a, b = np.repeat(a, 2)[1:], np.repeat(b, 2)[:-1]
        a, b = _thin(a, b, plot.area.width())
        p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(u, v) for u, v in zip(a.tolist(), b.tolist())]))
    if good.sum() <= min(40, plot.area.width() / 12) and not bare and not steps:
        _stamp(p, QtGui, QtCore, x[good], y[good], _marker(QtGui, QtCore, index, 3.6), colour, look)


def _thin(x, y, width):
    """A long line is reduced to what can be seen: per pixel column its first, smallest, largest and last value."""
    if len(x) <= 4 * max(width, 100):
        return x, y
    if np.any(np.diff(x) < 0):                                   # a line that runs back: only every n-th point
        step = math.ceil(len(x) / 100_000)
        return x[::step], y[::step]
    column = np.floor(x).astype(np.int64)
    first = np.flatnonzero(np.concatenate(([True], np.diff(column) != 0)))
    last = np.concatenate((first[1:], [len(x)])) - 1
    low, high = np.minimum.reduceat(y, first), np.maximum.reduceat(y, first)
    xs = np.repeat(x[first], 4)
    return xs, np.stack((y[first], low, high, y[last]), 1).ravel()


def _stamp(p, QtGui, QtCore, x, y, path, colour, look, ring=True):
    p.save()
    try:
        p.setPen(QtGui.QPen(QtGui.QColor(look.ground), 1.4) if ring else QtCore.Qt.PenStyle.NoPen)
        p.setBrush(colour)
        for u, v in zip(x.tolist(), y.tolist()):
            p.translate(u, v)
            p.drawPath(path)
            p.translate(-u, -v)
    finally:
        p.restore()


def _draw_points(p, QtGui, QtCore, plot, one, colour, look, index, bare):
    x, y = np.asarray(plot.x(one["x"]), np.float64), np.asarray(plot.y(one["y"]), np.float64)
    good = np.isfinite(x) & np.isfinite(y)
    x, y = x[good], y[good]
    many = len(x)
    if many > 3000:                                              # points on the same screen pixel are drawn once
        places = np.unique(np.stack((np.round(x), np.round(y)), 1), axis=0)
        x, y = places[:, 0], places[:, 1]
    radius = 1.6 if bare or many > 20_000 else 2.6 if many > 2000 else 4.0
    if many > 2000:
        colour = QtGui.QColor(colour)
        colour.setAlphaF(0.55)
    _stamp(p, QtGui, QtCore, x, y, _marker(QtGui, QtCore, index, radius), colour, look, ring=many <= 2000 and not bare)


def _draw_bars(p, QtGui, QtCore, plot, one, place, count, base, colour, look):
    x, y = np.asarray(one["x"], np.float64), np.asarray(one["y"], np.float64)
    slot = abs(plot.x(plot.value(plot.area.left()) + _spacing(x)) - plot.area.left()) if not plot.logx else plot.area.width() / max(1, len(x))
    each = max(1.0, min(slot * 0.78 / count, 34.0))
    gap = 2.0 if each >= 8 and count > 1 else 0.0
    zero = float(plot.y(base))
    p.save()
    try:
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(colour)
        places, tops = np.asarray(plot.x(x), np.float64), np.asarray(plot.y(y), np.float64)
        for u, v in zip(places.tolist(), tops.tolist()):
            if not (math.isfinite(u) and math.isfinite(v)) or v == zero:
                continue
            left = u + (place - count / 2) * each + gap / 2
            _bar(p, QtGui, QtCore, left, each - gap, zero, v)
    finally:
        p.restore()


def _bar(p, QtGui, QtCore, left, width, zero, end):
    """Round at the end of the value, straight at the base line."""
    r = min(4.0, width / 3, abs(end - zero))
    if width < 7 or r < 1:
        p.drawRect(QtCore.QRectF(left, min(zero, end), width, abs(end - zero)))
        return
    s = r if end < zero else -r
    path = QtGui.QPainterPath(QtCore.QPointF(left, zero))
    path.lineTo(left, end + s)
    path.quadTo(left, end, left + r, end)
    path.lineTo(left + width - r, end)
    path.quadTo(left + width, end, left + width, end + s)
    path.lineTo(left + width, zero)
    path.closeSubpath()
    p.drawPath(path)


def _draw_histogram(p, QtGui, QtCore, plot, one, count, base, colour, index):
    edges, y = np.asarray(plot.x(one["x"]), np.float64), np.asarray(plot.y(one["y"]), np.float64)
    zero = float(plot.y(base))
    y = np.where(np.isfinite(y), y, zero)
    p.save()
    try:
        if count == 1 and len(y) and (edges[-1] - edges[0]) / len(y) >= 3:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(colour)
            gap = 1.0 if (edges[-1] - edges[0]) / len(y) < 8 else 2.0
            for a, b, v in zip(edges[:-1].tolist(), edges[1:].tolist(), y.tolist()):
                if v != zero:
                    p.drawRect(QtCore.QRectF(a + gap / 2, min(v, zero), max(0.5, b - a - gap), abs(v - zero)))
        else:                                                        # many bars or several histograms: outline and a light ground
            xs, ys = _thin(np.repeat(edges, 2)[1:-1], np.repeat(y, 2), plot.area.width())
            points = [QtCore.QPointF(edges[0], zero)] + [QtCore.QPointF(a, b) for a, b in zip(xs.tolist(), ys.tolist())] + [QtCore.QPointF(edges[-1], zero)]
            ground = QtGui.QColor(colour)
            ground.setAlphaF(0.9 if count == 1 else 0.14)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(ground)
            p.drawPolygon(QtGui.QPolygonF(points))
            if count > 1:
                p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                p.setPen(_pen(QtGui, QtCore, colour, index, 1.8))
                p.drawPolyline(QtGui.QPolygonF(points))
    finally:
        p.restore()


def _category_labels(p, QtCore, names, plot, below, metrics):
    slot = plot.area.width() / max(1, plot.x1 - plot.x0)
    longest = max(metrics.horizontalAdvance(n) for n in names[:200])
    step = max(1, math.ceil(min(longest + 8, 60) / max(slot, 1e-6)))
    for i in range(0, len(names), step):
        x = plot.x(i)
        room = step * slot - 6
        p.drawText(QtCore.QRectF(x - room / 2, below.top(), room, below.height()), QtCore.Qt.AlignmentFlag.AlignCenter,
                   tips.elided(p, names[i], room, QtCore.QRectF(x - room / 2, below.top(), room, below.height()), metrics))


def graph_at(graph, plot, x, y):
    """What stands under the mouse: ``(place of the hairline, title, [(series number, text)], (px, py) or None)`` or ``None``."""
    if plot is None or not plot.area.adjusted(-8, -8, 8, 8).contains(x, y):
        return None
    if all(s["style"] == "points" for s in graph.series):        # the nearest point
        best = None
        for i, one in enumerate(graph.series):
            u, v = np.asarray(plot.x(one["x"]), np.float64), np.asarray(plot.y(one["y"]), np.float64)
            away = np.hypot(u - x, v - y)
            if not np.any(np.isfinite(away)):
                continue
            k = int(np.nanargmin(away))
            if best is None or away[k] < best[0]:
                best = float(away[k]), i, k, float(u[k]), float(v[k])
        if best is None or best[0] > 24:
            return None
        _away, i, k, u, v = best
        one = graph.series[i]
        return None, _place_text(graph, one, k), [(i, _brief(float(one["y"][k])))], (u, v)
    rows, title, hair, at = [], "", None, plot.value(x)
    for i, one in enumerate(graph.series):
        xs = np.asarray(one["x"], np.float64)
        if one["style"] == "edges":
            k = int(np.searchsorted(xs, at, "right")) - 1
            if not 0 <= k < len(one["y"]):
                continue
            title = title or "%s \u2026 %s" % ((time_text(float(xs[k]), graph.time), time_text(float(xs[k + 1]), graph.time)) if graph.time
                                               else (_brief(float(xs[k])), _brief(float(xs[k + 1]))))
            hair = float(plot.x((xs[k] + xs[k + 1]) / 2)) if hair is None and not plot.logx else hair
        else:
            away = np.abs(np.asarray(plot.x(xs), np.float64) - x)
            if not np.any(np.isfinite(away)):
                continue
            k = int(np.nanargmin(away))
            if hair is None:
                hair, title = float(plot.x(xs[k])), _place_text(graph, one, k)
            elif abs(float(plot.x(xs[k])) - hair) > 3:
                continue                                         # this series has no value here
        value = float(one["y"][k])
        rows.append((i, _brief(value)))
    return (hair, title, rows, None) if rows else None


def _place_text(graph, one, k):
    value = float(one["x"][k])
    if graph.categories:
        return graph.categories[int(value)] if 0 <= int(value) < len(graph.categories) else ""
    if graph.time:
        return time_text(value, graph.time)
    return "%s = %s" % (graph.xlabel or "x", _brief(value))


def _brief(value):
    """A value under the mouse: five digits are enough to read, the copied values have all."""
    if not math.isfinite(value) or value == round(value) and abs(value) < 1e15:
        return shown_number(int(value) if math.isfinite(value) else value)
    return "%.1f" % value if 1e4 <= abs(value) < 1e15 else _tidy(float("%.5g" % value))


# --------------------------------------------------------------------------- #
# the panes (viewer process)
# --------------------------------------------------------------------------- #
def pane_class(QtWidgets, QtGui, QtCore, kind="text"):
    """The class for one kind of content; what it offers to the window is written in ``fullseye_view_service.PANE``."""
    make = {"text": text_pane, "table": table_pane, "number": number_pane, "graph": graph_pane}.get(kind)
    if make is None:
        raise ValueError("no window for %r; the kinds are %s" % (kind, ", ".join(KINDS)))
    return make(QtWidgets, QtGui, QtCore)


#: Other words for what copy() takes; the first one of a line that the pane knows is meant.
_COPY_WORDS = {"image": ("picture",), "png": ("picture",), "visible": ("picture",), "picture light": ("light",), "light picture": ("light",),
               "report": ("light",), "slide": ("light",), "excel": ("cells",), "data": ("cells", "text"), "values": ("cells", "text"),
               "value": ("text", "cells"), "word": ("table", "text"), "powerpoint": ("table", "text"), "table": ("cells",), "text": ("tsv",),
               "plain": ("text", "tsv"), "plain text": ("plain", "text", "tsv"), "md": ("markdown",)}


@functools.lru_cache(None)
def _base(QtWidgets, QtGui, QtCore):
    Qt = QtCore.Qt

    class Bar(QtWidgets.QWidget):
        """The bar above the content: room for the buttons at the left, the judgement at the right."""

        def __init__(self, parent):
            super().__init__(parent)
            self.counts = []

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("chrome")))
                p.setPen(QtGui.QColor(studio_theme.colour("line")))
                p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
                if self.counts:
                    look = Look()
                    look.ground = studio_theme.colour("chrome")
                    look.states = (look.text, *(readable(studio_theme.colour(r), look.ground) for r in ("ok", "warn", "err", "muted")))
                    p.setFont(_font(QtGui, self.font(), 12.5, True))
                    x = self.width() - 12.0
                    for state, text in self.counts:
                        wide = p.fontMetrics().horizontalAdvance(text)
                        if x - wide - 24 < 150:
                            break
                        x -= wide
                        p.setPen(QtGui.QColor(look.states[state]))
                        p.drawText(QtCore.QRectF(x, 0, wide + 2, self.height() - 1), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
                        x -= 20
                        draw_sign(p, QtGui, QtCore, x, self.height() / 2 - 8.5, 16, state, look)
                        x -= 14

        def judge(self, counts):
            """*counts* of the states -> the signs at the right, the worst at the far right."""
            words = _state_words()
            self.counts = [(s, "%d %s" % (counts[s], words[s])) for s in (BAD, ERROR, WARN, GOOD) if counts and counts[s]]
            self.update()

    class Pane(Overlays, QtWidgets.QWidget):
        """What the four panes have in common: buttons, menu, clipboard, files, size of the text."""

        kind = ""
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        HEAD = 42                                                # the bar on which the window puts the buttons
        COPIES = ("picture", "light")                            # the words that copy() takes, the usual one first
        FILES = "PNG (*.png)"
        ENDING = ".png"

        def __init__(self, parent=None):
            super().__init__(parent)
            self.serial, self.item, self.zoom, self.dialog = 0, None, 1.0, None
            self.look = Look()
            self.file_name = self.kind + self.ENDING
            self.head = Bar(self)
            self.head.setFixedHeight(self.HEAD)
            box = QtWidgets.QVBoxLayout(self)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(0)
            box.addWidget(self.head)
            self.actions_by_name = {}
            self.canvas = self.make_view(box)
            self.setFocusProxy(self.canvas)
            self.make_actions()

        # -- a small window belongs to its content --------------------------------------- #
        def fit_head(self, mouse=False):
            """In a low window the bar goes away, and the buttons come only with the mouse."""
            low = self.height() < 190
            self.head.setVisible(not low)
            tools = self.findChild(QtWidgets.QWidget, "view_tools", Qt.FindChildOption.FindDirectChildrenOnly)   # they belong to the window
            if tools is not None:
                tools.setVisible(mouse or not low)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.fit_head()

        def enterEvent(self, event):
            super().enterEvent(event)
            self.fit_head(True)

        def leaveEvent(self, event):
            super().leaveEvent(event)
            self.fit_head()

        # -- actions -------------------------------------------------------------------- #
        def action(self, name, text, picture, run, *keys, tip=None):
            action = QtGui.QAction(tr(text), self)
            action.setToolTip(tr(tip or text) + (" (%s)" % keys[0] if keys else ""))
            if picture:
                action.setIcon(_icon(QtGui, QtCore, picture))
            if keys:
                action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
            action.triggered.connect(lambda _checked=False: run())
            self.addAction(action)
            self.actions_by_name[name] = action
            return action

        def copy_action(self, name, text, what, *keys, tip=None):
            return self.action(name, text, "copy" if keys else None, lambda: self.copy_and_say(what), *keys, tip=tip)

        def size_actions(self):
            self.action("larger", "Larger text", "zin", lambda: self.set_zoom(self.zoom * 1.15), "Ctrl+=", "Ctrl++")
            self.action("smaller", "Smaller text", "zout", lambda: self.set_zoom(self.zoom / 1.15), "Ctrl+-")
            self.action("normal", "Normal text size", None, lambda: self.set_zoom(1.0), "Ctrl+0")

        def picture_actions(self):
            self.copy_action("copy_picture", "Copy as picture", "picture")
            self.copy_action("copy_light", "Copy as picture, light colours", "light")

        def picture_names(self):
            """In the light theme there is only one kind of picture."""
            return ["copy_picture"] + (["copy_light"] if studio_theme.current_name() != "panel" else [])

        def tool_actions(self):
            return [self.actions_by_name[n] for n in ("larger", "smaller", "copy", "save") if n in self.actions_by_name]

        def menu_names(self):
            return [*self.picture_names(), None, "save"]

        def menu_actions(self):
            return [None if n is None else self.actions_by_name[n] for n in self.menu_names()]

        # -- size of the text ------------------------------------------------------------ #
        def set_zoom(self, zoom):
            zoom = min(5.0, max(0.5, zoom))
            if abs(zoom - 1) < 0.02:
                zoom = 1.0
            if zoom != self.zoom:
                self.zoom = zoom
                self.look = Look(zoom=zoom)
                self.resized_text()
                self.report()
                self.view_changed.emit()

        def resized_text(self):
            self.canvas.update()

        def view(self):
            return {"zoom": round(self.zoom, 2)} if self.zoom != 1.0 else {}

        def set_view(self, zoom=None, at=None, area=None):
            if zoom is not None:
                word = str(zoom).strip().lower()
                if word in ("fit", "1:1", "normal", "reset", "100%"):
                    self.set_zoom(1.0)
                elif word in ("in", "+", "bigger", "larger", "out", "-", "smaller"):
                    self.set_zoom(self.zoom * (1.25 if word in ("in", "+", "bigger", "larger") else 0.8))
                else:
                    try:
                        size = float(word.rstrip("x%")) / (100 if word.endswith("%") else 1)
                    except ValueError:
                        size = 0.0
                    if not 0 < size < 1000:
                        raise ValueError("zoom is the size of the text: 1 = normal, 1.5 = larger, in or out")
                    self.set_zoom(size)
            if area is not None:
                raise ValueError("area is for pictures; in a text or a table use at = number of the line or row")
            if at is not None:
                self.go_to(at)

        def go_to(self, _at):
            raise ValueError("a %s has no position to go to" % self.kind)

        # -- clipboard and files ----------------------------------------------------------- #
        def picture(self, light=False, scale=2.0):
            """``(QImage, whole)``: the content without buttons and bars; *whole* is false when only the visible part fits."""
            look = Look(True, self.zoom) if light else self.look
            width, height, draw, whole = self.drawing(look)
            scale = max(1.0, min(scale, math.sqrt(60e6 / max(1.0, width * height))))
            image = QtGui.QImage(max(1, round(width * scale)), max(1, round(height * scale)), QtGui.QImage.Format.Format_RGB32)
            image.setDotsPerMeterX(round(96 * scale / 0.0254))   # so that a report shows it as large as the window
            image.setDotsPerMeterY(round(96 * scale / 0.0254))
            image.fill(QtGui.QColor(look.ground))
            with QtGui.QPainter(image) as p:
                p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
                p.scale(scale, scale)
                draw(p)
            return image, whole

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. Only called when somebody asks for it."""
            if self.item is None:
                raise ValueError("the window is empty")
            asked = " ".join(str(what or self.COPIES[0]).lower().replace("_", " ").split())
            word = next((w for w in (asked, *_COPY_WORDS.get(asked, ())) if w in self.COPIES), None)
            if word is None:
                raise ValueError("a %s can be copied as %s, not as %r" % (self.kind, ", ".join(self.COPIES), what))
            data = QtCore.QMimeData()
            if word in ("picture", "light"):
                note = self.fill_picture(data, word == "light")
            else:
                note = self.fill(data, word)
            QtGui.QGuiApplication.clipboard().setMimeData(data)
            return note

        def fill_picture(self, data, light):
            image, whole = self.picture(light)
            data.setImageData(image)
            space = QtCore.QBuffer()
            space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
            if image.save(space, "PNG", 80):
                data.setData("image/png", space.data())
                data.setData('application/x-qt-windows-mime;value="PNG"', space.data())
            return self.without(tr("copied as a picture")) + ("" if whole else ": " + tr("only the visible part, the whole is too long"))

        def copy_and_say(self, what):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not copied: %s") % (str(exc) or type(exc).__name__))

        def save(self, path):
            """Write what is shown, completely or not at all."""
            if self.item is None:
                raise ValueError("the window is empty")
            path = os.path.abspath(os.fspath(path))
            ext = os.path.splitext(path)[1].lower() or self.ENDING
            if not os.path.isdir(os.path.dirname(path)):
                raise FileNotFoundError("no folder %s" % os.path.dirname(path))
            if ext == ".png":
                space = QtCore.QBuffer()
                space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                self.picture()[0].save(space, "PNG")
                data = bytes(space.data())
            else:
                data = self.file_data(ext)
            if data is None:
                raise ValueError("a %s cannot be saved as %s; use %s" % (self.kind, ext, " ".join(re.findall(r"\.\w+", self.FILES))))
            _write_file(path, data)

        def file_data(self, _ext):
            return None

        def save_dialog(self):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            dialog = QtWidgets.QFileDialog(self.window(), self.actions_by_name["save"].text().rstrip("\u2026."),
                                           os.path.splitext(self.file_name)[0] + self.ENDING, self.FILES)
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix(self.ENDING.lstrip("."))
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(self.save_and_say)
            self.dialog = dialog
            dialog.open()

        def save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001
                self.said.emit(tr("not saved: %s") % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(self.saved(tr("saved: %s") % os.path.basename(path), path))

        # -- for the window ---------------------------------------------------------------- #
        def data(self):
            """The numbers in the window, for ``window:NAME`` as a source."""
            raise ValueError("this window shows a %s: there are no numbers to take from it" % self.kind)

        def marked(self):
            """What the person has selected, ``None`` when nothing is."""
            return None

        @staticmethod
        def join(old, new):
            """What the window shows after ``append=True``."""
            return join(old, new)

        def set_content(self, item, serial, keep=True):
            if item["kind"] != self.kind:
                raise ValueError("this window shows a %s, not a %s" % (self.kind, item["kind"]))
            before = self.item, self.serial
            self.item, self.serial = item, serial
            try:
                self.show_item(item, before[0], keep)
            except Exception:
                self.item, self.serial = before
                raise
            self.fit_head(self.underMouse())
            self.canvas.viewport().update()
            self.report()

        def was_drawn(self):
            if self.item is not None:
                self.painted.emit(self.serial)

        def release(self):
            self.item = None

    return Pane


def _write_file(path, data):
    """A temporary file in the same folder, then a rename: never half a file."""
    from defs_io import _open_temporary
    handle, temporary = _open_temporary(prefix=".fullseye-", suffix=os.path.splitext(path)[1], dir=os.path.dirname(path))
    try:
        with os.fdopen(handle, "wb") as fh:
            fh.write(data)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _icon(QtGui, QtCore, name):
    try:
        from fullseye_view_widget import icon
        return icon(QtGui, QtCore, name)
    except ImportError:
        return QtGui.QIcon()


#: Without this Qt fills the empty part of a scroll bar with a hatched pattern.
_BARS = " QScrollBar::add-page, QScrollBar::sub-page { background:none; }"


def _sheet(selector, look, px, mono=False):
    """The style of a widget: the sheet of the application names a font for every widget, so it is said again here."""
    families = studio_theme.code_families() if mono else studio_theme.ui_families(language())
    return (("%s { background:%s; color:%s; border:none; border-radius:0; padding:0; font-family:%s; font-size:%dpx; "
            "selection-background-color:%s; selection-color:%s; }" + _BARS) % (
                selector, look.ground, look.text, ",".join('"%s"' % f for f in families), round(px), look.select, look.select_text))


# -- text ------------------------------------------------------------------------------- #
@functools.lru_cache(None)
def text_pane(QtWidgets, QtGui, QtCore):
    """Text in colour: Markdown in a text browser that opens nothing, output of programs in a fast line view."""
    Qt, Base = QtCore.Qt, _base(QtWidgets, QtGui, QtCore)
    Move, Mode = QtGui.QTextCursor.MoveOperation, QtGui.QTextCursor.MoveMode

    class Wheel:
        """What both views share: Ctrl and the wheel change the size of the text, and every drawing is reported."""

        def wheelEvent(self, event):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.pane.set_zoom(self.pane.zoom * 1.0015 ** event.angleDelta().y())
                event.accept()
            else:
                super().wheelEvent(event)

        def paintEvent(self, event):
            super().paintEvent(event)
            self.pane.was_drawn()

    class Page(Wheel, QtWidgets.QTextBrowser):
        def __init__(self, pane):
            super().__init__(pane)
            self.pane = pane
            self.setOpenLinks(False)
            self.setOpenExternalLinks(False)
            self.setUndoRedoEnabled(False)
            self.document().setDocumentMargin(14)

        def loadResource(self, _kind, _name):                    # nothing that is named in a text is ever loaded
            return None

    class Airy(QtWidgets.QPlainTextDocumentLayout):
        """The fonts with exactly two half widths in a full one have no room between their lines: this adds a little."""

        air = 4.0

        def blockBoundingRect(self, block):
            rect = super().blockBoundingRect(block)
            if rect.height() > 0:
                rect.setHeight(rect.height() + self.air)
            return rect

    class Lines(Wheel, QtWidgets.QPlainTextEdit):
        def __init__(self, pane):
            super().__init__(pane)
            self.pane = pane
            document = QtGui.QTextDocument(self)
            self.airy = Airy(document)
            document.setDocumentLayout(self.airy)
            self.setDocument(document)
            self.setReadOnly(True)
            self.setUndoRedoEnabled(False)
            self.document().setDocumentMargin(12)
            self.setWordWrapMode(QtGui.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

    class TextPane(Base):
        kind = "text"
        COPIES = ("text", "plain", "markdown", "picture", "light")
        FILES = "Text (*.txt);;Markdown (*.md);;HTML (*.html);;PNG (*.png)"
        ENDING = ".txt"

        def make_view(self, box):
            self.page, self.lines = Page(self), Lines(self)
            self.stack = QtWidgets.QStackedWidget(self)
            for view in (self.page, self.lines):
                view.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
                view.selectionChanged.connect(self.report)
                self.stack.addWidget(view)
            box.addWidget(self.stack, 1)
            self.source, self.form, self.end_style, self.blocks, self.resting = "", "", PLAIN, [], 0
            self.cut = ""                                        # see mark_for
            return self.page

        def make_actions(self):
            self.copy_action("copy", "Copy text with its colours", "text", "Ctrl+C", tip="Copy the text, or the selected part of it")
            self.copy_action("copy_text", "Copy as plain text", "plain")
            self.picture_actions()
            self.size_actions()
            self.action("select_all", "Select all", None, lambda: self.canvas.selectAll(), "Ctrl+A")
            self.action("save", "Save text\u2026", "save", self.save_dialog, "Ctrl+S")

        def menu_names(self):
            return ["copy", "copy_text", *self.picture_names(), None, "select_all", "larger", "smaller", "normal", None, "save"]

        # -- content ------------------------------------------------------------------------ #
        def show_item(self, item, old, keep):
            text, form = text_of(item), item["meta"]["format"]
            bar = self.canvas.verticalScrollBar()
            place = bar.value()
            follow = place >= bar.maximum() - 1 or place == self.resting   # at the end, or nobody has scrolled so far
            cursor = self.canvas.textCursor()
            chosen = cursor.anchor(), cursor.position()
            same = keep and old is not None and form == self.form
            grown = same and bool(self.source) and text.startswith(self.source)
            alike = same and text[:200].split("\n")[0] == self.source[:200].split("\n")[0]
            cut = mark_for(text)
            if grown and form == "ansi" and (cut == self.cut or not self.cut and len(self.source) <= PIECE):
                self.cut = cut
                self.end_style = self.add_lines(self.lines.document(), text[len(self.source):], self.look, self.end_style, self.cut)
                self.source = text
            else:
                self.source, self.form, self.cut = text, form, cut
                self.blocks = markdown_blocks(_with_tags(text)) if form == "markdown" else []
                self.canvas = self.page if form == "markdown" else self.lines
                self.setFocusProxy(self.canvas)
                self.stack.setCurrentWidget(self.canvas)
                self.render()
                if grown and chosen[0] != chosen[1]:
                    cursor = self.canvas.textCursor()
                    cursor.setPosition(chosen[0])
                    cursor.setPosition(chosen[1], Mode.KeepAnchor)
                    self.canvas.setTextCursor(cursor)
            bar = self.canvas.verticalScrollBar()
            if item["meta"].get("append") and (follow or not same):
                self.to_end(bar)
                QtCore.QTimer.singleShot(0, self, lambda: self.to_end(bar))   # once more after the lines have been laid out
            else:
                bar.setValue(place if grown or alike else 0)
                self.resting = -1 if grown else bar.value()

        def to_end(self, bar):
            bar.setValue(bar.maximum())
            self.resting = bar.value()

        def render(self):
            look = self.look
            self.lines.airy.air = round(0.25 * look.px)
            self.page.setStyleSheet(_sheet("QTextBrowser", look, look.px))
            self.lines.setStyleSheet(_sheet("QPlainTextEdit", look, look.px * 0.95, mono=True))
            self.lines.clear()
            if self.form == "markdown":
                self.page.document().setIndentWidth(round(22 * self.zoom))
                self.page.setHtml(html_in_pieces(web_text(self.blocks, look), self.cut))
            else:
                self.page.clear()
                self.lines.setTabStopDistance(8 * QtGui.QFontMetricsF(self.lines.font()).horizontalAdvance("0"))
                self.end_style = self.add_lines(self.lines.document(), self.source, look, PLAIN, self.cut)

        @staticmethod
        def add_lines(document, text, look, style, cut=""):
            """Append the output of a program; returns the colours that stay switched on."""
            runs, style = ansi_runs(text, style)
            cursor = QtGui.QTextCursor(document)
            cursor.movePosition(Move.End)
            cursor.beginEditBlock()
            formats, column = {}, 0
            for piece, one in runs:
                if one not in formats:
                    formats[one] = _char_format(QtGui, one, look)
                piece, column = in_pieces(piece, column, cut)
                cursor.insertText(piece, formats[one])
            cursor.endEditBlock()
            return style

        def resized_text(self):
            if self.item is None:
                return
            bar = self.canvas.verticalScrollBar()
            share = bar.value() / bar.maximum() if bar.maximum() else 0
            self.render()
            bar.setValue(round(share * bar.maximum()))

        def go_to(self, at):
            word = str(at).strip().lower()
            bar = self.canvas.verticalScrollBar()
            if word in ("end", "last", "bottom"):
                bar.setValue(bar.maximum())
            elif word in ("start", "first", "top", "begin"):
                bar.setValue(0)
            elif word.isdigit() and int(word) > 0:
                document = self.canvas.document()
                block, left = document.begin(), int(word) - 1    # lines count, not the pieces of a long one
                if not self.cut or self.cut not in self.source_pieces():
                    block = document.findBlockByNumber(min(int(word), document.blockCount()) - 1)
                else:
                    while left > 0 and block.next().isValid():
                        left -= not block.text().endswith(self.cut)
                        block = block.next()
                self.canvas.setTextCursor(QtGui.QTextCursor(block))
                self.canvas.ensureCursorVisible()
            else:
                raise ValueError('at is the number of a line, "start" or "end"')

        def wish(self):
            """The size for a new window: as wide as the longest line, as high as the text, both within reason."""
            document = self.canvas.document()
            most = 640 if self.form == "markdown" else 860
            if self.form == "markdown":
                document = self.document(self.look)
                document.setDocumentMargin(self.page.document().documentMargin())
            wide = min(most, max(340, document.idealWidth() + 24)) if self.form == "markdown" else min(
                most, max(340, QtGui.QFontMetricsF(self.lines.font()).horizontalAdvance("0") * (4 + max((len(line) for line in self.source.split("\n")[-300:]), default=0))))
            if self.form == "markdown":
                document.setTextWidth(wide - 14)
                high = document.size().height()
            else:
                high = (min(self.lines.blockCount(), 60) + 1) * (QtGui.QFontMetricsF(self.lines.font()).lineSpacing() + self.lines.airy.air) + 24
            return round(wide), round(min(620, max(120, high + self.HEAD + 8))), 1.0

        # -- facts ---------------------------------------------------------------------------- #
        def selected(self):
            return self.without_cuts(self.canvas.textCursor().selectedText().replace("\u2029", "\n").replace("\u2028", "\n"))

        def without_cuts(self, text):
            return text.replace(self.cut + "\n", "").replace(self.cut, "") if self.cut else text

        def source_pieces(self):
            """The text as it stands in the window: a very long line in pieces, each but the last with ``CUT`` at its end."""
            return "" if self.form == "markdown" or len(self.source) <= PIECE else self.lines.toPlainText()

        def describe(self):
            if self.item is None:
                return {}
            meta = self.item["meta"]
            facts = {"content": meta["content"], "first": meta["first"]}
            if meta.get("cut"):
                facts["note"] = "the first %d lines were left out" % meta["cut"]
            return facts

        def marked(self):
            chosen = self.selected() if self.item is not None else ""
            return {"words": 'the text "%s"' % (chosen if len(chosen) <= 200 else chosen[:200] + "...")} if chosen.strip() else None

        def report(self):
            if self.item is None:
                return
            meta, cursor = self.item["meta"], self.canvas.textCursor()
            parts = [tr("%s lines") % meta["lines"]]
            if meta.get("cut"):
                parts.append(tr("the first %s lines were left out") % meta["cut"])
            if cursor.hasSelection():
                parts.append(tr("%s characters selected") % (cursor.selectionEnd() - cursor.selectionStart()))
            if self.zoom != 1.0:
                parts.append("%d %%" % round(self.zoom * 100))
            self.status.emit("   \u00b7   ".join(parts))

        # -- clipboard and files ----------------------------------------------------------------- #
        def document(self, look, part=None):
            """The text once more in other colours; *part* = first and last line of a long output."""
            web = self.form == "markdown"
            document, font = QtGui.QTextDocument(), QtGui.QFont()
            font.setFamilies(list(studio_theme.ui_families(language()) if web else studio_theme.code_families()))
            font.setPixelSize(round(look.px * (1 if web else 0.95)))
            document.setDefaultFont(font)
            if web:
                document.setIndentWidth(round(22 * look.zoom))
                document.setHtml(html_in_pieces(web_text(self.blocks, look), self.cut))
            else:
                self.add_lines(document, self.source if part is None else "\n".join((self.source_pieces() if self.cut and self.cut in self.source_pieces() else self.source).split("\n")[part[0]:part[1]]), look, PLAIN, self.cut)
                room = QtGui.QTextBlockFormat()
                room.setLineHeight(self.lines.airy.air, QtGui.QTextBlockFormat.LineHeightTypes.LineDistanceHeight.value)
                cursor = QtGui.QTextCursor(document)
                cursor.select(QtGui.QTextCursor.SelectionType.Document)
                cursor.mergeBlockFormat(room)
            return document

        def plain(self):
            return plain_blocks(self.blocks) if self.form == "markdown" else self.without_cuts(self.lines.toPlainText())

        def web(self, everything=False):
            """The selected part, or everything, as HTML for a white page."""
            document, chosen = self.document(Look(True)), self.canvas.textCursor()
            cursor = QtGui.QTextCursor(document)
            if chosen.hasSelection() and not everything:
                last = document.characterCount() - 1
                cursor.setPosition(min(chosen.anchor(), last))
                cursor.setPosition(min(chosen.position(), last), Mode.KeepAnchor)
            else:
                cursor.select(QtGui.QTextCursor.SelectionType.Document)
            return html_whole(cursor.selection().toHtml(), self.cut)

        def fill(self, data, word):
            chosen = self.selected()
            if word == "markdown" and not chosen:
                data.setText(self.source)
                return tr("copied as Markdown")
            data.setText(chosen or self.plain())
            if word == "text":
                data.setHtml(self.web())
            note = tr("copied as plain text") if word == "plain" else tr("copied")
            return "%s: %s" % (note, tr("the selected part")) if chosen else note

        def file_data(self, ext):
            if ext in (".txt", ".log"):
                return self.plain().encode("utf-8", "replace")
            if ext in (".md", ".markdown"):
                return self.source.encode("utf-8", "replace")
            return self.web(True).encode("utf-8", "replace") if ext in (".html", ".htm") else None

        def drawing(self, look):
            width, visible = self.canvas.viewport().width(), self.canvas.viewport().height()
            start, whole, part = 0.0, True, None
            if self.form != "markdown" and self.lines.blockCount() > 300:
                first = self.lines.firstVisibleBlock().blockNumber()
                part, whole = (first, self.lines.cursorForPosition(QtCore.QPoint(1, visible - 1)).blockNumber() + 1), False
            document = self.document(look, part)
            document.setDocumentMargin(self.canvas.document().documentMargin())
            document.setTextWidth(width)
            height = document.size().height()
            if whole and height > 5000:
                start, whole, height = float(self.canvas.verticalScrollBar().value()) if self.form == "markdown" else 0.0, False, visible

            def draw(p):
                context = QtGui.QAbstractTextDocumentLayout.PaintContext()
                context.palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor(look.text))
                context.clip = QtCore.QRectF(0, start, width, height)
                p.translate(0, -start)
                p.setClipRect(context.clip)
                document.documentLayout().draw(p, context)
            return width, height, draw, whole

        @staticmethod
        def thumbnail(item, width, height):
            """The first lines as strokes in their colours, as in the margin of an editor."""
            with _small(QtGui, width, height) as (image, p, look):
                y = 4.0
                for indent, bold, line in _strokes(item):
                    x = 5.0 + indent
                    for text, style in line:
                        size = min(len(text.expandtabs(4)) * 0.95, width - 5 - x)
                        if size > 0 and text.strip():
                            colour = readable(style.colour, look.ground, 2.5) if style.colour else look.text if bold or style.bold else look.muted
                            p.fillRect(QtCore.QRectF(x, y, size, 2.6 if bold else 1.7), QtGui.QColor(colour))
                        x += size + 0.8
                    y += 5.2 if bold else 3.9
                    if y > height - 3:
                        break
            return image

    return TextPane


def _strokes(item):
    """``(indent, bold, [(text, style)])`` for the first lines of a text."""
    text = "\n".join(text_of(item)[:6000].split("\n")[:40])
    blocks = markdown_blocks(_with_tags(text)) if item["meta"]["format"] == "markdown" else [("mono", ansi_runs(text)[0])]
    for block in blocks:
        kind = block[0]
        if kind == "table":
            for row in block[2]:
                yield 0, False, [("  ".join(plain_runs(c) for c in row), PLAIN)]
        elif kind in ("code", "quote"):
            for line in (block[1] if kind == "code" else plain_blocks(block[1])).split("\n"):
                yield 4, False, [(line, PLAIN)]
        elif kind != "rule":
            line, indent = [], 5 * block[1] + 4 if kind == "item" else 0
            for piece, style in block[-1]:
                for i, part in enumerate(piece.split("\n")):
                    if i:
                        yield indent, kind == "h", line
                        line = []
                    line.append((part, style))
            yield indent, kind == "h", line


def _with_tags(text):
    """ANSI colours inside Markdown -> the tags that say the same."""
    if "\x1b" not in text:
        return text
    out = []
    for piece, style in ansi_runs(text)[0]:
        css = [c for c, on in (("color:%s" % style.colour, style.colour), ("background-color:%s" % style.ground, style.ground), ("font-weight:bold", style.bold),
                               ("font-style:italic", style.italic), ("text-decoration:underline", style.under), ("text-decoration:line-through", style.strike)) if on]
        if css:
            piece = "\n".join('<span style="%s">%s</span>' % (";".join(css), line) if line.strip() else line for line in piece.split("\n"))
        out.append(piece)
    return "".join(out)


def _char_format(QtGui, style, look):
    """The same style for a line view that is filled piece by piece."""
    form = QtGui.QTextCharFormat()
    colour, ground = style.colour, style.ground
    if style.turned:
        colour, ground = ground or look.ground, colour or look.text
    if ground:
        form.setBackground(QtGui.QColor(ground))
    form.setForeground(QtGui.QColor(readable(colour, ground or look.ground) if colour else on_ground(ground, look.text) if ground
                                    else look.muted if style.faint else look.text))
    if style.bold:
        form.setFontWeight(QtGui.QFont.Weight.Bold)
    form.setFontItalic(style.italic)
    form.setFontUnderline(style.under)
    form.setFontStrikeOut(style.strike)
    return form


@contextlib.contextmanager
def _small(QtGui, width, height):
    """An empty small picture for the strip of results: ``(image, painter, look)``. The painter ends in any case: left open, it ends the viewer."""
    look = Look()
    image = QtGui.QImage(2 * width, 2 * height, QtGui.QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(2)
    image.fill(QtGui.QColor(look.ground))
    with QtGui.QPainter(image) as p:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        yield image, p, look


# -- table ------------------------------------------------------------------------------ #
def _paint_head(p, QtGui, QtCore, rect, name, more, right, arrow, look, font, px):
    """One column heading: the name, below it unit and limits, an arrow when the table is sorted by it."""
    Qt = QtCore.Qt
    p.fillRect(rect, QtGui.QColor(look.head))
    p.setPen(QtGui.QColor(look.line))
    p.drawLine(QtCore.QPointF(rect.left(), rect.bottom() - 0.5), QtCore.QPointF(rect.right(), rect.bottom() - 0.5))
    side = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
    room = rect.adjusted(8, 0, -8 - (1.15 * px if arrow else 0), 0)
    high = rect.height() / (2 if more else 1)
    p.setFont(_font(QtGui, font, px, True))
    p.setPen(QtGui.QColor(look.text))
    metrics = p.fontMetrics()
    text = tips.elided(p, name, int(room.width()) + 1, QtCore.QRectF(rect.left(), rect.top(), rect.width(), high), metrics)
    p.drawText(QtCore.QRectF(room.left(), rect.top() + (1 if more else 0), room.width(), high), Qt.AlignmentFlag.AlignVCenter | side, text)
    if more:
        p.setFont(_font(QtGui, font, px * 0.88))
        p.setPen(QtGui.QColor(readable(look.muted, look.head)))
        p.drawText(QtCore.QRectF(rect.left() + 8, rect.top() + high - 2, rect.width() - 16, high), Qt.AlignmentFlag.AlignVCenter | side,
                   tips.elided(p, more, int(rect.width() - 16), QtCore.QRectF(rect.left(), rect.top() + high, rect.width(), high)))
    if arrow:
        x, y, s = rect.right() - 7 - 0.6 * px, rect.top() + high / 2 + (1 if more else 0), 0.3 * px * arrow
        p.save()
        try:
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(look.accent))
            p.drawPolygon([QtCore.QPointF(x - 0.38 * px, y + s * 0.6), QtCore.QPointF(x + 0.38 * px, y + s * 0.6), QtCore.QPointF(x, y - s * 0.9)])
        finally:
            p.restore()


def _paint_cell(p, QtGui, QtCore, rect, table, row, column, look, font, px, words, chosen=False):
    """One cell: a sign when it is marked, numbers at the right."""
    Qt = QtCore.Qt
    state = table.state(row) if column < 0 else table.mark(row, column)
    judge = column < 0 or bool(table.columns[column].get("judge"))
    flagged = state in (WARN, BAD, ERROR)
    if chosen:
        p.fillRect(rect, QtGui.QColor(look.select))
    elif flagged and state != ERROR:
        p.fillRect(rect, QtGui.QColor(_mix(look.ground, look.states[state], 0.13)))
    p.setPen(QtGui.QColor(look.faint_line))
    p.drawLine(QtCore.QPointF(rect.left(), rect.bottom() - 0.5), QtCore.QPointF(rect.right(), rect.bottom() - 0.5))
    text = words[state] if column < 0 else table.shown(row, column)
    number = column >= 0 and table.is_number(row, column)
    room = rect.adjusted(8, 0, -8, 0)
    if state and (judge or flagged):
        size = min(1.15 * px, rect.height() - 4)
        draw_sign(p, QtGui, QtCore, room.left(), rect.center().y() - size / 2, size, state, look, look.select_text if chosen else None)
        room.setLeft(room.left() + size + 0.4 * px)
    p.setFont(_font(QtGui, font, px, judge and state != NONE))
    p.setPen(QtGui.QColor(look.select_text if chosen else look.states[state] if flagged or judge else look.text))
    if "\n" in text:
        text = text.replace("\r", "").replace("\n", " \u21b5 ")
    metrics, wide = p.fontMetrics(), max(8, int(room.width()) + 1)
    if not number:
        text = tips.elided(p, text, wide, rect, metrics)
    elif metrics.horizontalAdvance(text) > wide:                 # as in a spreadsheet: half of a number would be a wrong number
        text = "#" * max(1, wide // max(1, metrics.horizontalAdvance("#")))
    p.drawText(room, Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if number else Qt.AlignmentFlag.AlignLeft), text)


@functools.lru_cache(None)
def table_pane(QtWidgets, QtGui, QtCore):
    """A table that can be sorted, marked and copied into a spreadsheet; only the visible cells are ever drawn."""
    Qt, Base = QtCore.Qt, _base(QtWidgets, QtGui, QtCore)
    Role, None_ = Qt.ItemDataRole, QtCore.QModelIndex()

    class Model(QtCore.QAbstractTableModel):
        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.table, self.order, self.shift = pane, None, np.zeros(0, np.intp), 0

        def show(self, table, order):
            self.beginResetModel()
            self.table, self.order, self.shift = table, order, int(table is not None and table.result)
            self.endResetModel()

        def rowCount(self, parent=None_):
            return 0 if parent.isValid() or self.table is None else len(self.order)

        def columnCount(self, parent=None_):
            return 0 if parent.isValid() or self.table is None else len(self.table.columns) + self.shift

        def data(self, index, role=Role.DisplayRole):
            if role not in (Role.DisplayRole, Role.ToolTipRole):
                return None
            row, column = int(self.order[index.row()]), index.column() - self.shift
            if role == Role.DisplayRole:
                return tr(STATE_WORDS[self.table.state(row)]) if column < 0 else self.table.shown(row, column)
            return self.pane.about(row, column) or None

        def headerData(self, section, orientation, role=Role.DisplayRole):
            if role == Role.DisplayRole and self.table is not None:
                if orientation == Qt.Orientation.Vertical:
                    return str(int(self.order[section]) + 1)
                return tr("Result") if section < self.shift else self.table.title(section - self.shift)
            return None

        def sort(self, column, order=Qt.SortOrder.AscendingOrder):
            self.pane.sort(column - self.shift if column >= 0 else None, order == Qt.SortOrder.DescendingOrder)

    class Cells(QtWidgets.QStyledItemDelegate):
        def paint(self, p, option, index):
            pane = self.parent()
            rect = QtCore.QRectF(option.rect)
            chosen = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)
            _paint_cell(p, QtGui, QtCore, rect, pane.table, int(pane.model.order[index.row()]), index.column() - pane.model.shift,
                        pane.look, pane.font(), pane.px, pane.words, chosen)

    class Header(QtWidgets.QHeaderView):
        def __init__(self, view, pane):
            super().__init__(Qt.Orientation.Horizontal, view)
            self.pane = pane
            self.setSectionsClickable(True)
            self.setSortIndicatorShown(True)
            self.setSortIndicatorClearable(True)
            self.setSectionsMovable(True)
            self.setMinimumSectionSize(28)

        def paintSection(self, p, rect, section):
            pane, arrow = self.pane, 0
            if pane.table is None:
                return
            if self.sortIndicatorSection() == section:
                arrow = 1 if self.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder else -1
            column = section - pane.model.shift
            _paint_head(p, QtGui, QtCore, QtCore.QRectF(rect), *pane.heading(column), arrow, pane.look, pane.font(), pane.px)

    class View(QtWidgets.QTableView):
        def __init__(self, pane):
            super().__init__(pane)
            self.pane = pane
            self.setHorizontalHeader(Header(self, pane))
            self.setItemDelegate(Cells(pane))
            tips.watch(self.horizontalHeader().viewport())
            tips.watch(self.viewport(), about=lambda point: self.indexAt(point).data(Role.ToolTipRole))
            self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.setShowGrid(False)
            self.setWordWrap(False)
            self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
            self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
            self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setTabKeyNavigation(False)
            self.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
            self.verticalHeader().setSectionsClickable(True)
            self.verticalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        def event(self, event):
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and not event.modifiers() & ~Qt.KeyboardModifier.ShiftModifier \
                    and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                event.accept()                                   # the arrow keys belong to the cells, not to the strip of results
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            if event.matches(QtGui.QKeySequence.StandardKey.SelectAll):
                self.selectAll()
            elif event.key() == Qt.Key.Key_Escape and self.selectionModel().hasSelection():
                self.clearSelection()
            else:
                super().keyPressEvent(event)

        def keyboardSearch(self, _text):
            pass

        def wheelEvent(self, event):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.pane.set_zoom(self.pane.zoom * 1.0015 ** event.angleDelta().y())
                event.accept()
            else:
                super().wheelEvent(event)

        @_guard_paint
        def paintEvent(self, event):
            super().paintEvent(event)
            if self.pane.table is not None and self.pane.table.rows == 0:
                with QtGui.QPainter(self.viewport()) as p:
                    p.setPen(QtGui.QColor(self.pane.look.muted))
                    p.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, tr("no rows"))
            self.pane.was_drawn()

    class TablePane(Base):
        kind = "table"
        COPIES = ("cells", "tsv", "table", "markdown", "csv", "picture", "light")
        FILES = "CSV (*.csv);;TSV (*.tsv);;Markdown (*.md);;PNG (*.png)"
        ENDING = ".csv"

        def make_view(self, box):
            self.table, self.sorted, self.words, self.px, self.pointed = None, None, _state_words(), 13.0, None
            view = View(self)
            self.model = Model(self)
            view.setModel(self.model)
            view.setSortingEnabled(True)
            view.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
            view.selectionModel().selectionChanged.connect(self.report)
            box.addWidget(view, 1)
            return view

        def make_actions(self):
            self.copy_action("copy", "Copy as cells (Excel)", "cells", "Ctrl+C", tip="Copy the table, or the selected cells, for Excel")
            self.copy_action("copy_tsv", "Copy as TSV", "tsv")
            self.copy_action("copy_table", "Copy as table (Word, PowerPoint)", "table")
            self.picture_actions()
            self.action("select_column", "Select column", None, self.select_column)
            self.action("select_all", "Select all", None, lambda: self.canvas.selectAll(), "Ctrl+A")
            self.action("original", "Original order", None, lambda: self.canvas.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder))
            self.size_actions()
            self.action("save", "Save table\u2026", "save", self.save_dialog, "Ctrl+S")

        def menu_names(self):
            return ["copy", "copy_tsv", "copy_table", *self.picture_names(), None, "select_column", "select_all", "original", None,
                    "larger", "smaller", "normal", None, "save"]

        # -- content ------------------------------------------------------------------------- #
        def show_item(self, item, old, keep):
            view, header = self.canvas, self.canvas.horizontalHeader()
            table, before = Table(item), self.table
            alike = keep and before is not None and before.names == table.names and before.result == table.result
            place = view.verticalScrollBar().value(), view.horizontalScrollBar().value()
            at_end = place[0] >= view.verticalScrollBar().maximum()
            if not alike:
                self.sorted = None
                header.blockSignals(True)
                header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
                header.blockSignals(False)
            self.table = table
            self.model.show(table, self.ordered())
            self.fit(widths=not alike)
            self.head.judge(table.counts())
            if alike:
                running = item["meta"].get("append") and at_end and self.sorted is None
                view.verticalScrollBar().setValue(view.verticalScrollBar().maximum() if running else place[0])
                view.horizontalScrollBar().setValue(place[1])
            else:
                view.scrollToTop()

        def ordered(self):
            if self.sorted is None:
                return np.arange(self.table.rows)
            return self.table.order(*self.sorted)

        def sort(self, column, descending):
            """Called by a click on a heading: up, down, and as it was."""
            self.sorted = None if column is None else (column, descending)
            if self.table is None:
                return
            chosen = self.chosen()
            self.model.layoutAboutToBeChanged.emit()
            self.model.order = self.ordered()
            self.canvas.clearSelection()
            self.model.layoutChanged.emit()
            if chosen is not None and len(chosen[0]) <= 200 and len(chosen[0]) < self.table.rows:
                self.choose(chosen[0], chosen[1])                # the selected rows stay selected where they are now
            self.report()

        def choose(self, rows, columns):
            place = np.empty(self.table.rows, np.intp)
            place[self.model.order] = np.arange(self.table.rows)
            picked, shift = QtCore.QItemSelection(), self.model.shift
            for row in place[rows].tolist():
                for column in columns:
                    index = self.model.index(row, column + shift)
                    picked.select(index, index)
            self.canvas.selectionModel().select(picked, QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)

        def heading(self, column):
            """``(name, unit and limits, numbers at the right)``."""
            if column < 0:
                return tr("Result"), "", False
            head = self.table.columns[column]
            more = [head["unit"]] if head["unit"] else []
            if head.get("limits"):
                more.append(limits_text(head["limits"]))
            return head["name"], "  ".join(more), head["type"] == "number"

        def two_lines(self):
            return any(h["unit"] or h.get("limits") for h in self.table.columns)

        def fit(self, widths=True):
            """Heights from the size of the text, widths from the cells (the first, the last and some between)."""
            self.px = 13 * self.zoom
            view, table, look = self.canvas, self.table, self.look
            normal, bold = (QtGui.QFontMetricsF(_font(QtGui, self.font(), self.px, b)) for b in (False, True))
            self.row_height = max(20, round(normal.height() + 7 * self.zoom))
            view.setStyleSheet(
                "QTableView { background:%s; border:none; border-radius:0; font-size:%dpx; } QAbstractScrollArea::corner { background:%s; } "
                "QHeaderView { background:%s; border:none; } QTableCornerButton::section { background:%s; border:none; } "
                "QHeaderView::section:vertical { background:%s; color:%s; border:none; padding:0 6px 0 4px; font-size:%dpx; }" % (
                    look.ground, round(self.px), studio_theme.colour("bg0"), look.head, look.head, look.head, readable(look.muted, look.head), max(8, round(self.px * 0.88)))
                + _BARS)
            view.verticalHeader().setDefaultSectionSize(self.row_height)
            view.verticalHeader().setMinimumSectionSize(self.row_height)
            view.verticalHeader().setFixedWidth(round(normal.horizontalAdvance(str(max(table.rows, 100)))) + 14)
            view.horizontalHeader().setFixedHeight(round((2.15 if self.two_lines() else 1) * normal.height() + 8))
            if not widths:
                return
            self.widths = [self.width_of(c, normal, bold) for c in range(-self.model.shift, len(table.columns))]
            for i, wide in enumerate(self.widths):
                view.setColumnWidth(i, wide)

        def width_of(self, column, normal, bold):
            table, words = self.table, self.words
            name, more, _right = self.heading(column)
            head = max(bold.horizontalAdvance(name) + 1.2 * self.px, normal.horizontalAdvance(more) * 0.9)
            if column < 0:
                return round(max(head, max(bold.horizontalAdvance(w) for w in words) + 1.6 * self.px) + 18)
            rows = table.rows
            sample = sorted({*range(min(rows, 60)), *range(max(0, rows - 20), rows), *range(0, rows, max(1, rows // 150))})
            texts = sorted({table.shown(r, column) for r in sample}, key=len, reverse=True)[:12]
            metrics = bold if table.columns[column].get("judge") else normal
            sign = 1.6 * self.px if table._marks[column] is not None and (table._marks[column] != GOOD).any() or table.columns[column].get("judge") else 0
            cell = max((metrics.horizontalAdvance(t[:300]) for t in texts), default=0) + sign
            return round(min(max(head, cell) + 18, 420 * self.zoom))

        def resized_text(self):
            if self.table is not None:
                self.fit()

        def wish(self):
            """The size for a new window: all columns and rows, within reason."""
            view = self.canvas
            wide = sum(self.widths) + view.verticalHeader().width() + 16
            return round(min(860, max(320, wide))), round(min(640, view.horizontalHeader().height() + self.row_height * max(2, self.table.rows) + self.HEAD + 14)), 1.0

        def go_to(self, at):
            word = str(at).strip().lower()
            if word in ("end", "last", "bottom"):
                self.canvas.scrollToBottom()
            elif word in ("start", "first", "top", "begin"):
                self.canvas.scrollToTop()
            elif word.isdigit() and 1 <= int(word) <= self.table.rows:
                row = int(np.flatnonzero(self.model.order == int(word) - 1)[0])
                self.canvas.selectRow(row)
                self.pointed = self._ranges()                    # the agent points at this row, the person has not selected it
                self.canvas.scrollTo(self.model.index(row, 0), QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)
            else:
                raise ValueError('at is the number of a row (1 to %d), "start" or "end"' % self.table.rows)

        # -- selection -------------------------------------------------------------------------- #
        def _ranges(self):
            return sorted((r.top(), r.left(), r.bottom(), r.right()) for r in self.canvas.selectionModel().selection())

        def chosen(self):
            """``(rows, columns, missing)`` of the selected cells in the order of the window, ``None`` without a selection.

            *missing*: cells inside of this grid that are not selected, as (place of the row, place of the column).
            """
            ranges = list(self.canvas.selectionModel().selection())
            if not ranges or self.table is None:
                return None
            header = self.canvas.horizontalHeader()
            columns = sorted({c for r in ranges for c in range(r.left(), r.right() + 1)}, key=header.visualIndex)
            mask = np.zeros((self.table.rows, len(columns)), bool)
            place = {c: i for i, c in enumerate(columns)}
            for r in ranges:
                for c in range(r.left(), r.right() + 1):
                    mask[r.top():r.bottom() + 1, place[c]] = True
            rows = np.flatnonzero(mask.any(axis=1))
            missing = set(map(tuple, np.argwhere(~mask[rows]).tolist())) if not mask[rows].all() else set()
            return self.model.order[rows], [c - self.model.shift for c in columns], missing

        def everything(self):
            header = self.canvas.horizontalHeader()
            order = sorted(range(self.model.columnCount()), key=header.visualIndex)
            return self.model.order, [c - self.model.shift for c in order], set()

        def select_column(self):
            index = self.canvas.indexAt(self.canvas.viewport().mapFromGlobal(QtGui.QCursor.pos()))
            index = self.canvas.currentIndex() if self.canvas.currentIndex().isValid() else index
            if index.isValid():
                self.canvas.selectColumn(index.column())

        def about(self, row, column):
            """What is worth knowing about a cell: the whole value, why it is marked."""
            if column < 0:
                reasons = [self.reason(row, c) for c in range(len(self.table.columns))]
                return "\n".join(r for r in reasons if r)
            exact, shown = self.table.exact(row, column), self.table.shown(row, column)
            unit = self.table.columns[column]["unit"]
            lines = [exact + (" " + unit if unit and exact and self.table.is_number(row, column) else "")] if exact != shown else []
            return "\n".join(filter(None, lines + [self.reason(row, column)]))

        def reason(self, row, column):
            found = self.table.reason(row, column)
            if not found:
                return ""
            text = tr(found[0])
            return "%s: %s" % (self.table.names[column], text % found[1:] if "%s" in text else text)

        def describe(self):
            if self.table is None:
                return {}
            table = self.table
            facts = {"content": self.item["meta"]["content"], "rows": table.rows, "columns": len(table.columns), "header": [n[:40] for n in table.names[:12]]}
            if self.sorted:
                facts["sorted"] = "%s, %s" % (table.names[self.sorted[0]] if self.sorted[0] >= 0 else "result", "largest first" if self.sorted[1] else "smallest first")
            return facts

        def marked(self):
            """The selected cells: how many, the numbers of the rows, the columns, the first values."""
            chosen = self.chosen()
            if chosen is None or self._ranges() == self.pointed:
                return None
            self.pointed = None
            (rows, columns, missing), table = chosen, self.table
            values = [[None if (i, k) in missing else table.value(int(r), c) if c >= 0 else STATE_NAMES[table.state(int(r))]
                       for k, c in enumerate(columns[:12])] for i, r in enumerate(rows[:12])]
            for row in values:
                row[:] = [str(v) if isinstance(v, float) and not math.isfinite(v) else v[:200] if isinstance(v, str) else v for v in row]
            names, count = [table.names[c] if c >= 0 else "result" for c in columns[:12]], len(rows) * len(columns) - len(missing)
            words = "row%s %s, column%s %s%s" % ("" if len(rows) == 1 else "s", ", ".join(str(r + 1) for r in rows[:12].tolist()) + (", ..." if len(rows) > 12 else ""),
                                                 "" if len(columns) == 1 else "s", ", ".join(names), " (%d cells)" % count if count > 1 else ", value %s" % values[0][0])
            found = table.reason(int(rows[0]), columns[0]) if count == 1 and columns[0] >= 0 else None
            why = {"why": found[0] % found[1:] if "%s" in found[0] else found[0]} if found else {}      # in English: for the program
            return {"words": words, "rows": [int(r) + 1 for r in rows[:50]], "columns": names, "values": values, **why}

        def data(self):
            table = self.table
            numbers = [table._data[i].astype(np.float64) for i, h in enumerate(table.columns) if h["type"] == "number"] if table is not None and table.rows else []
            if not numbers:
                raise ValueError("this table has no column with numbers")
            return [np.stack([np.where(codes == 2, np.nan, d) if codes is not None else d for d, codes in zip(
                numbers, [table._codes[i] for i, h in enumerate(table.columns) if h["type"] == "number"])], 1)]

        def report(self):
            if self.table is None:
                return
            table, parts = self.table, []
            parts.append(tr("%s rows \u00d7 %s columns") % (table.rows, len(table.columns)))
            chosen = self.chosen()
            if chosen is not None:
                rows, columns, missing = chosen
                if len(rows) * len(columns) == 1:
                    row, column = int(rows[0]), columns[0]
                    text = self.words[table.state(row)] if column < 0 else table.exact(row, column)
                    if column >= 0:
                        unit = table.columns[column]["unit"]
                        parts.append("%s: %s%s" % (table.names[column], " ".join(text.split())[:80], " " + unit if unit and text else ""))
                        parts.append(self.reason(row, column).partition(": ")[2])
                else:
                    parts.append(tr("%s cells selected") % (len(rows) * len(columns) - len(missing)))
                    if len(columns) == 1 and columns[0] >= 0 and table.columns[columns[0]]["type"] == "number":      # of one column: elsewhere the units differ
                        values = table._data[columns[0]][rows].astype(np.float64)
                        values = values[np.isfinite(values)]
                        if len(values):
                            parts.append(tr("sum %s") % _tidy(float(values.sum())))
                            parts.append(tr("mean %s") % _tidy(float(values.mean())))
            if self.sorted:
                name = table.names[self.sorted[0]] if self.sorted[0] >= 0 else tr("Result")
                parts.append(tr("sorted by %s") % name + (" \u2193" if self.sorted[1] else " \u2191"))
            elif chosen is None and table.item["meta"].get("beside"):   # single values that came with the table
                parts.append(table.item["meta"]["beside"])
            if chosen is None and not self.sorted:
                parts += _read_said(table.item["meta"], language())
            if self.zoom != 1.0:
                parts.append("%d %%" % round(self.zoom * 100))
            self.status.emit("   \u00b7   ".join(p for p in parts if p))

        # -- clipboard and files -------------------------------------------------------------------- #
        def fill(self, data, word):
            table, chosen = self.table, self.chosen()
            part = chosen if chosen is not None and (len(chosen[0]) * len(chosen[1]) > 1 or word == "cells") else None
            rows, columns, missing = part or self.everything()
            names = part is None or len(rows) == table.rows
            words, result = {"words": self.words, "result": tr("Result")}, len(rows) * len(columns)
            if missing:
                table = _Holes(table, missing)
            if word == "cells":
                small = result <= 300_000                        # a very large HTML table would only make the other program wait
                data.setText(table.separated(rows, columns, names, guard=not small, **words))
                if small:
                    data.setHtml(table.web(rows, columns, names, family=studio_theme.ui_families(language())[0], **words))
            elif word == "table":
                if result > 100_000:
                    raise ValueError(tr("%s cells are too many for a table in a document: select a part") % result)
                data.setText(table.separated(rows, columns, True, **words))
                data.setHtml(table.web(rows, columns, True, report=True, family=studio_theme.ui_families(language())[0], **words))
            elif word == "markdown":
                data.setText(table.markdown(rows, columns, **words))
            else:
                data.setText(table.separated(rows, columns, names, "," if word == "csv" else "\t", **words))
            if part is not None and result == 1:
                return "%s: %s" % (tr("copied"), " ".join(data.text().split())[:60])
            size = tr("%s rows \u00d7 %s columns") % (len(rows), len(columns)) if part is None or not missing else tr("%s cells") % (result - len(missing))
            return "%s: %s" % (tr("copied"), size)

        def file_data(self, ext):
            rows, columns, _missing = self.everything()
            words = {"words": self.words, "result": tr("Result")}
            if ext in (".csv", ".tsv", ".txt"):                  # the mark in front tells Excel that the file is UTF-8
                return self.table.separated(rows, columns, separator="," if ext == ".csv" else "\t", guard=True, **words).encode("utf-8-sig", "replace")
            return self.table.markdown(rows, columns, **words).encode("utf-8", "replace") if ext in (".md", ".markdown") else None

        def drawing(self, look):
            """All rows when they fit on a sensible picture, else those that can be seen."""
            view, head, high = self.canvas, self.canvas.horizontalHeader().height(), self.row_height
            sections = [(c, view.columnWidth(c)) for c in sorted(range(self.model.columnCount()), key=view.horizontalHeader().visualIndex)]
            rows, whole = range(self.table.rows), True
            if self.table.rows > 120 or sum(w for _c, w in sections) > 4000:
                first, last = max(0, view.rowAt(0)), view.rowAt(view.viewport().height() - 1)
                rows, whole = range(first, (last if last >= 0 else self.table.rows - 1) + 1), False
                left, right = view.horizontalOffset(), view.horizontalOffset() + view.viewport().width()
                sections = [(c, w) for c, w in sections if view.columnViewportPosition(c) + left < right and view.columnViewportPosition(c) + w > 0]
            width, height = sum(w for _c, w in sections), head + high * max(1, len(rows))
            sort = view.horizontalHeader().sortIndicatorSection()
            arrow = 1 if view.horizontalHeader().sortIndicatorOrder() == Qt.SortOrder.AscendingOrder else -1

            def draw(p):
                x = 0
                for c, w in sections:
                    column = c - self.model.shift
                    _paint_head(p, QtGui, QtCore, QtCore.QRectF(x, 0, w, head), *self.heading(column), arrow if c == sort else 0, look, self.font(), self.px)
                    for i, row in enumerate(rows):
                        _paint_cell(p, QtGui, QtCore, QtCore.QRectF(x, head + i * high, w, high), self.table, int(self.model.order[row]), column,
                                    look, self.font(), self.px, self.words)
                    x += w
            return width, height, draw, whole

        @staticmethod
        def thumbnail(item, width, height):
            """Heading and rows as strokes, marked rows with their colour."""
            with _small(QtGui, width, height) as (image, p, look):
                table = Table(item)
                count = max(1, min(5, len(table.columns) + table.result))
                wide = (width - 6) / count
                p.fillRect(QtCore.QRectF(3, 3, width - 6, 7), QtGui.QColor(look.head))
                for c in range(count):
                    p.fillRect(QtCore.QRectF(5 + c * wide, 5.6, wide * 0.6, 1.8), QtGui.QColor(look.text))
                for r in range(min(table.rows, int((height - 13) / 5.5))):
                    y, state = 13 + r * 5.5, table.state(r)
                    for c in range(count):
                        column = c - int(table.result)
                        if column < 0:
                            p.fillRect(QtCore.QRectF(5, y, 5, 2.6), QtGui.QColor(look.states[state] if state else look.line))
                            continue
                        size = min(1.0, max(0.12, len(table.shown(r, column)) / 9)) * wide * 0.8
                        left = 5 + c * wide + (wide - 6 - size if table.is_number(r, column) else 0)
                        mark = table.mark(r, column)
                        p.fillRect(QtCore.QRectF(left, y, size, 1.9), QtGui.QColor(look.states[mark] if mark in (WARN, BAD) else look.muted))
            return image

    return TablePane


class _Holes:
    """A table of which only some cells of a grid were selected: the others are copied as empty cells."""

    def __init__(self, table, missing):
        self.table, self.missing = table, missing

    def __getattr__(self, name):
        if name in ("separated", "web", "markdown"):             # these ask cells() below
            return functools.partial(getattr(Table, name), self)
        return getattr(self.table, name)

    def cells(self, rows=None, columns=None, shown=False, words=STATE_WORDS):
        titles, texts, flags = self.table.cells(rows, columns, shown, words)
        for row, column in self.missing:
            texts[column][row] = ""
        return titles, texts, flags


# -- number and graph --------------------------------------------------------------------- #
@functools.lru_cache(None)
def _drawn(QtWidgets, QtGui, QtCore):
    """A pane that is one drawing: it keeps the drawing and only adds what follows the mouse."""
    Qt, Base = QtCore.Qt, _base(QtWidgets, QtGui, QtCore)

    class Canvas(QtWidgets.QWidget):
        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.kept, self.mouse = pane, None, None
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setMinimumSize(40, 30)

        def viewport(self):
            return self

        @_guard_paint
        def paintEvent(self, _event):
            ratio = self.devicePixelRatioF()
            size = QtCore.QSize(round(self.width() * ratio), round(self.height() * ratio))
            if self.kept is None or self.kept.size() != size:
                kept = QtGui.QPixmap(size)
                kept.setDevicePixelRatio(ratio)
                kept.fill(QtGui.QColor(self.pane.look.ground))
                with QtGui.QPainter(kept) as p:                  # "with": when a value cannot be drawn, a painter left open would end the viewer
                    p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
                    if self.pane.item is not None:
                        self.pane.paint_all(p, self.width(), self.height(), self.pane.look, True)
                self.kept = kept
            with QtGui.QPainter(self) as p:
                p.drawPixmap(0, 0, self.kept)
                if self.mouse is not None and self.pane.item is not None:
                    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                    self.pane.paint_mouse(p, self.mouse)
            self.pane.was_drawn()

        def mouseMoveEvent(self, event):
            self.mouse = event.position()
            self.update()

        def leaveEvent(self, _event):
            self.mouse = None
            self.update()
            self.pane.report()

        def wheelEvent(self, event):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier and "larger" in self.pane.actions_by_name:
                self.pane.set_zoom(self.pane.zoom * 1.0015 ** event.angleDelta().y())
            event.accept()

    class Drawn(Base):
        def make_view(self, box):
            canvas = Canvas(self)
            tips.watch(canvas, lambda _point: tips.painted(canvas, lambda: setattr(canvas, "kept", None)))
            box.addWidget(canvas, 1)
            return canvas

        def show_item(self, item, old, keep):
            self.load(item)
            self.canvas.kept = None

        def resized_text(self):
            self.canvas.kept = None
            self.canvas.update()

        overlays_changed = resized_text

        def paint_mouse(self, p, mouse):
            pass

        def drawing(self, look):
            width, height = self.canvas.width(), self.canvas.height()
            return width, height, lambda p: self.paint_all(p, width, height, look, False), True

    return Drawn


@functools.lru_cache(None)
def number_pane(QtWidgets, QtGui, QtCore):
    """Large figures with name, unit, limits and judgement."""

    class NumberPane(_drawn(QtWidgets, QtGui, QtCore)):
        kind = "number"
        COPIES = ("text", "cells", "tsv", "picture", "light")
        FILES = "PNG (*.png);;Text (*.txt);;CSV (*.csv)"

        def make_actions(self):
            self.tiles = []
            self.copy_action("copy", "Copy as text", "text", "Ctrl+C", tip="Copy names, values and units as text and as cells")
            self.picture_actions()
            self.action("save", "Save picture\u2026", "save", self.save_dialog, "Ctrl+S")

        def menu_names(self):
            return ["copy", *self.picture_names(), None, "save"]

        def load(self, item):
            self.tiles = json.loads(item["arrays"][0].tobytes().decode("utf-8"))
            states = np.bincount([t["state"] for t in self.tiles], minlength=5)[:5].tolist()
            self.head.judge(states if len(self.tiles) > 1 else None)

        def wish(self):
            across = min(len(self.tiles), 2 if len(self.tiles) in (2, 4) else 3)
            return 300 * across + 20, 170 * math.ceil(len(self.tiles) / across) + self.HEAD, 1.0

        def paint_all(self, p, width, height, look, _live):
            draw_numbers(p, QtGui, QtCore, width, height, self.tiles, look, self.font(), _state_words())

        def describe(self):
            if self.item is None:
                return {}
            pairs = [(("name", t["name"]), ("value", t["value"] if t["value"] is not None else t["exact"]), ("unit", t["unit"]), ("limits", t["limits"]),
                      ("state", STATE_NAMES[t["state"]])) for t in self.tiles[:20]]
            return {"content": self.item["meta"]["content"], "numbers": [{k: v for k, v in one if v not in (None, "")} for one in pairs]}

        def report(self):
            if self.item is not None:
                parts = ["%s%s" % (t["name"] + ": " if t["name"] else "", " ".join(filter(None, (_brief_tile(t), t["unit"])))) for t in self.tiles[:4]]
                self.status.emit("   \u00b7   ".join(parts) + ("   \u2026" if len(self.tiles) > 4 else ""))

        def rows(self):
            """Name, value, unit, limits, judgement as a table."""
            words, tiles = _state_words(), self.tiles
            columns = {tr("Name"): [t["name"] for t in tiles], tr("Value"): [t["value"] if t["value"] is not None else t["exact"] for t in tiles],
                       tr("Unit"): [t["unit"] for t in tiles], tr("Minimum"): [(t["limits"] or [None])[0] for t in tiles],
                       tr("Maximum"): [(t["limits"] or [None])[-1] for t in tiles], tr("Result"): [words[t["state"]] for t in tiles]}
            columns = {k: v for k, v in columns.items() if any(c not in (None, "") for c in v)}
            return Table(_pack_table(columns))

        def text(self):
            """``Width: 3.02 mm (2.95 ... 3.05) OK``, one line for each value."""
            return "\n".join(_tile_text(t, _state_words()) for t in self.tiles)

        def fill(self, data, word):
            table = self.rows()
            data.setText(table.separated() if word in ("cells", "tsv") else self.text())
            if word != "tsv":
                data.setHtml(table.web(family=studio_theme.ui_families(language())[0]))
            return "%s: %s" % (tr("copied"), " ".join(self.text().split())[:80])

        def data(self):
            values = [t["value"] for t in self.tiles if t["value"] is not None]
            return [np.array(values, np.float64)] if values else super().data()

        def file_data(self, ext):
            if ext == ".csv":
                return self.rows().separated(separator=",", guard=True).encode("utf-8-sig", "replace")
            return (self.text() + "\n").encode("utf-8", "replace") if ext in (".txt", ".md") else None

        @staticmethod
        def thumbnail(item, width, height):
            with _small(QtGui, width, height) as (image, p, look):
                tiles = json.loads(item["arrays"][0].tobytes().decode("utf-8"))
                across, down = _grid(min(len(tiles), 4), width, height)
                for i, tile in enumerate(tiles[:4]):
                    rect = QtCore.QRectF(3 + i % across * (width - 4) / across, 3 + i // across * (height - 4) / down, (width - 4) / across - 2, (height - 4) / down - 2)
                    state = tile["state"]
                    p.setPen(QtCore.Qt.PenStyle.NoPen)
                    p.setBrush(QtGui.QColor(_mix(look.ground, look.states[state], 0.2) if state else look.block))
                    p.drawRoundedRect(rect, 3, 3)
                    size = min(rect.height() * 0.5, 1.7 * rect.width() / max(1, len(tile["text"]) + (2 if state else 0)))
                    if state:
                        draw_sign(p, QtGui, QtCore, rect.left() + 3, rect.center().y() - size * 0.45, size * 0.9, state, look)
                    p.setFont(_font(QtGui, QtGui.QFont(), size, True))
                    p.setPen(QtGui.QColor(look.text))
                    p.drawText(rect.adjusted(size * 1.1 if state else 0, 0, 0, 0), QtCore.Qt.AlignmentFlag.AlignCenter, tile["text"])
            return image

    return NumberPane


@functools.lru_cache(None)
def graph_pane(QtWidgets, QtGui, QtCore):
    """Lines, bars, histograms and points with axes, legend and the values under the mouse."""
    Qt = QtCore.Qt

    class GraphPane(_drawn(QtWidgets, QtGui, QtCore)):
        kind = "graph"
        COPIES = ("picture", "light", "cells", "tsv", "csv")
        FILES = "PNG (*.png);;CSV (*.csv)"

        def make_actions(self):
            self.graph = self.plot = None
            self.copy_action("copy", "Copy graph as picture", "picture", "Ctrl+C", tip="Copy the graph as a picture")
            self.copy_action("copy_light", "Copy as picture, light colours", "light")
            self.copy_action("copy_cells", "Copy the values as cells (Excel)", "cells")
            self.size_actions()
            self.action("save", "Save graph\u2026", "save", self.save_dialog, "Ctrl+S")

        def menu_names(self):
            return ["copy", *self.picture_names()[1:], "copy_cells", None, "larger", "smaller", "normal", None, "save"]

        def load(self, item):
            self.graph, self.plot = Graph(item), None
            if item["meta"].get("by_row"):
                self.graph.xlabel = tr("row")

        def wish(self):
            return 620, 400 + self.HEAD, 1.0

        def paint_all(self, p, width, height, look, live):
            plot = draw_graph(p, QtGui, QtCore, width, height, self.graph, look, self.font(), hidden=self.hidden)
            if live:
                self.plot = plot

        def present(self):
            graph = self.graph
            if graph is None:
                return ()
            return [name for name, there in (("legend", len(graph.series) > 1 and any(s["name"] for s in graph.series)), ("limits", graph.limits)) if there]

        def paint_mouse(self, p, mouse):
            """The values at this place of the horizontal axis, or of the nearest point."""
            found = graph_at(self.graph, self.plot, mouse.x(), mouse.y())
            if found is None:
                self.report()
                return
            hair, title, rows, point = found
            look, area = self.look, self.plot.area
            if hair is not None:
                p.setPen(QtGui.QPen(QtGui.QColor(look.muted), 1))
                p.drawLine(QtCore.QPointF(hair, area.top()), QtCore.QPointF(hair, area.bottom()))
            if point is not None:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QtGui.QPen(QtGui.QColor(look.text), 1.6))
                p.drawEllipse(QtCore.QPointF(*point), 6.5, 6.5)
            names = [self.graph.series[i]["name"] for i, _text in rows]
            self.status.emit("   \u00b7   ".join([title] + ["%s%s" % (n + ": " if n else "", t) for n, (_i, t) in zip(names, rows)]))
            px = 12 * self.zoom
            bold, normal = _font(QtGui, self.font(), px, True), _font(QtGui, self.font(), px)
            wide, plain = QtGui.QFontMetricsF(bold), QtGui.QFontMetricsF(normal)
            rows, names, line = rows[:12], names[:12], plain.height() * 1.15
            values = max(wide.horizontalAdvance(t) for _i, t in rows)
            width = max(plain.horizontalAdvance(title), 26 + values + 8 + max(plain.horizontalAdvance(n[:40]) for n in names)) + 16
            height = line * (len(rows) + (1 if title else 0)) + 10
            x = mouse.x() + 14 if mouse.x() + 14 + width < self.canvas.width() else mouse.x() - 14 - width
            y = min(max(4.0, mouse.y() - height / 2), self.canvas.height() - height - 4)
            p.setPen(QtGui.QPen(QtGui.QColor(look.line), 1))
            p.setBrush(QtGui.QColor(_mix(look.ground, look.text, 0.05)))
            p.drawRoundedRect(QtCore.QRectF(x, y, width, height), 4, 4)
            x, y = x + 8, y + 5
            left = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
            if title:
                p.setFont(normal)
                p.setPen(QtGui.QColor(look.muted))
                p.drawText(QtCore.QRectF(x, y, width, line), left, title)
                y += line
            for (i, text), name in zip(rows, names):
                draw_key(p, QtGui, QtCore, x, y + line / 2, self.graph.series[i]["style"], look, i)
                p.setFont(bold)
                p.setPen(QtGui.QColor(look.text))
                p.drawText(QtCore.QRectF(x + 26, y, width, line), left, text)
                p.setFont(normal)
                p.setPen(QtGui.QColor(look.muted))
                p.drawText(QtCore.QRectF(x + 26 + values + 8, y, width, line), left, name[:40])
                y += line

        def describe(self):
            if self.item is None:
                return {}
            facts = {"content": self.item["meta"]["content"], "series": [{"name": s["name"], "style": "histogram" if s["style"] == "edges" else s["style"], "values": len(s["y"])} for s in self.graph.series[:12]]}
            span = _range(self.graph)
            if span and not self.graph.categories:
                facts["x"], facts["y"] = [float("%.6g" % v) for v in span[:2]], [float("%.6g" % v) for v in span[2:]]
            facts.update((k, v) for k, v in (("xlabel", "row" if self.item["meta"].get("by_row") else self.graph.xlabel), ("ylabel", self.graph.ylabel)) if v)
            return facts

        def report(self):
            if self.item is not None:
                names, meta = ", ".join(s["name"] for s in self.graph.series if s["name"]), self.item["meta"]
                many = tr("%s values") % meta["points"] if meta.get("binned") is None else tr("%s values in %s bins") % (meta["binned"], meta["points"] // meta["series"])
                self.status.emit("   \u00b7   ".join(filter(None, (names[:120], many,
                                                                 *graph_notes(self.item["meta"], tr)))))

        def values(self):
            titles, columns = self.graph.rows()
            seen = {}
            for i, title in enumerate(titles):                   # two series may have the same name
                seen[title] = seen.get(title, 0) + 1
                titles[i] = title if seen[title] == 1 else "%s (%d)" % (title, seen[title])
            return Table(_pack_table(dict(zip(titles, columns))))

        def data(self):
            """One series as it is; several of the same length side by side."""
            rows = [np.asarray(s["y"]) for s in self.graph.series] if self.graph is not None else []
            return [np.stack(rows, 1)] if len(rows) > 1 and len({len(r) for r in rows}) == 1 else rows or super().data()

        def fill(self, data, word):
            table = self.values()
            data.setText(table.separated(separator="," if word == "csv" else "\t"))
            if word == "cells" and table.rows * len(table.columns) <= 300_000:
                data.setHtml(table.web(family=studio_theme.ui_families(language())[0]))
            return "%s: %s" % (tr("copied"), tr("%s rows \u00d7 %s columns") % (table.rows, len(table.columns)))

        def file_data(self, ext):
            if ext in (".csv", ".tsv"):
                return self.values().separated(separator="," if ext == ".csv" else "\t", guard=True).encode("utf-8-sig", "replace")
            return None

        @staticmethod
        def thumbnail(item, width, height):
            with _small(QtGui, width, height) as (image, p, look):
                draw_graph(p, QtGui, QtCore, width, height, Graph(item), look, QtGui.QFont(), bare=True)
            return image

    return GraphPane
