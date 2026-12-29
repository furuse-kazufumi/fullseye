# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""mdio - typed results <-> Markdown, the companion of :mod:`fullseye.jsonio`.

JSON and Markdown are used together all the time: a result is embedded in a JSON
code fence inside a report, or a table of numbers is meant to be *read* rather
than parsed. :mod:`fullseye.jsonio` gives the machine-exact form; this module
gives the human form and the bridge between the two:

- :func:`to_markdown` renders a typed value as GitHub-flavored Markdown - a real
  table for ``table`` / ``points`` / ``matrix`` / ``signal``, a one-line summary
  for things that are not text (an ``image`` is its shape, dtype and range; a
  ``region`` is its coverage and bounding box). It never pretends to show pixels.
- :func:`json_block` wraps the *exact* JSON envelope in a ```json fence, so a
  value can live inside a Markdown document and still round-trip bit-for-bit
  (``readable=True`` by default, so the block is diff-friendly).
- :func:`extract_json` reads a Markdown string back and returns every fullseye
  envelope it finds in a fenced block as ``(value, sort)`` - other code fences
  are ignored, a malformed *fullseye* envelope fails closed.
- :func:`report` turns a list of ``(heading, value, sort)`` sections into one
  Markdown document: the readable rendering of each result, and - with
  ``with_json=True`` - the exact envelope folded underneath in a ``<details>``.

Design rules match jsonio: **fail-closed** on an unknown sort, and **exact**
wherever a machine reads it back (the JSON fence, never the rendered table).
"""
from __future__ import annotations

from _data_kind import kind_keywords as _kind_keywords

import json
import re

import numpy as np

from fullseye import jsonio as _J

__all__ = ["to_markdown", "json_block", "extract_json", "report"]

_LINE_BREAK = re.compile(r"\r\n|\n|\r")
_OPEN_FENCE = re.compile(r"( {0,3})(`{3,}|~{3,})(.*)\Z")


def _fenced_blocks(md):
    """``(info_string, content)`` of every fenced code block, per CommonMark 0.31 §4.5.

    ★2026-11-05 redteam I18: a single regex used to pair fences. An empty fence, an info string
    it did not expect (``file.py``, ``python title="a.py"``), a ``~~~`` fence holding a
    backtick line or a longer fence holding a shorter one made it pair the wrong lines, and the
    envelope after them was silently not found. Now: an opening fence is 0-3 spaces + at least
    three backticks or tildes (a backtick fence's info string may not contain a backtick); it is
    closed only by a fence of the same character, at least as long, with nothing but spaces /
    tabs after it; an unclosed fence runs to the end of the document. Up to the opening fence's
    indentation is removed from each content line."""
    lines = _LINE_BREAK.split(md)
    i = 0
    while i < len(lines):
        m = _OPEN_FENCE.match(lines[i])
        if m is None or (m.group(2)[0] == "`" and "`" in m.group(3)):
            i += 1
            continue
        indent, fence, info = len(m.group(1)), m.group(2), m.group(3).strip()
        close = re.compile(r" {0,3}" + re.escape(fence[0]) + r"{%d,}[ \t]*\Z" % len(fence))
        body, i = [], i + 1
        while i < len(lines) and not close.match(lines[i]):
            line = lines[i]
            strip = len(line) - len(line.lstrip(" "))
            body.append(line[min(strip, indent):])
            i += 1
        i += 1                                                  # past the closing fence (or the end)
        yield info, "\n".join(body)


def _fmt(x, float_fmt):
    if isinstance(x, (float, np.floating)):
        f = float(x)
        if not np.isfinite(f):
            return "NaN" if np.isnan(f) else ("inf" if f > 0 else "-inf")
        return float_fmt % f
    if isinstance(x, (bool, np.bool_)):
        return "true" if x else "false"
    return str(x)


def _cell(x, float_fmt):
    """A GFM table cell: escape the pipe so a value never breaks the column grid."""
    return _fmt(x, float_fmt).replace("|", "\\|")


def _gfm_table(headers, rows):
    head = "| " + " | ".join(str(h) for h in headers) + " |"
    rule = "| " + " | ".join("---" for _ in headers) + " |"
    body = ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join([head, rule] + body)


def _num_table(a, max_rows, max_cols, float_fmt, row_label="row"):
    a = np.atleast_2d(np.asarray(a, dtype=np.float64))
    n, m = a.shape
    cols = list(range(min(m, max_cols)))
    headers = [row_label] + ["c%d" % c for c in cols]
    rows = []
    for i in range(min(n, max_rows)):
        rows.append([str(i)] + [_cell(a[i, c], float_fmt) for c in cols])
    md = _gfm_table(headers, rows)
    notes = []
    if n > max_rows:
        notes.append("... %d more rows" % (n - max_rows))
    if m > max_cols:
        notes.append("... %d more columns" % (m - max_cols))
    if notes:
        md += "\n\n" + " / ".join(notes)
    return md


def _stats_line(a):
    a = np.asarray(a, dtype=np.float64)
    finite = a[np.isfinite(a)]
    if finite.size == 0:
        return "no finite values"
    return "min %.6g / max %.6g / mean %.6g" % (
        float(finite.min()), float(finite.max()), float(finite.mean()))


def _table_to_md(value, max_rows, max_cols, float_fmt):
    notes = []
    from bridge_table import _is_measured, _report_rows
    if _is_measured(value):                                      # object_table: one row per object, units in the header
        names, units, rows, remarks = _report_rows(value, "to_markdown")
        body = _gfm_table([_cell(n if u == "-" else "%s [%s]" % (n, u), float_fmt) for n, u in zip(names[:max_cols], units)],
                          [["" if v is None else _cell(v, float_fmt) for v in row[:max_cols]] for row in rows[:max_rows]])
        if len(rows) > max_rows:
            notes.append("... %d more rows" % (len(rows) - max_rows))
        if len(names) > max_cols:
            notes.append("... %d more columns" % (len(names) - max_cols))
        return "\n\n".join([body] + notes + [_cell(x, float_fmt) for x in remarks])
    if isinstance(value, dict):
        items = list(value.items())
        rows = [[_cell(k, float_fmt), _cell(v, float_fmt)] for k, v in items[:max_rows]]
        if len(items) > max_rows:
            notes.append("... %d more rows" % (len(items) - max_rows))
        body = _gfm_table(["key", "value"], rows)
        return body + (("\n\n" + " / ".join(notes)) if notes else "")
    if isinstance(value, (list, tuple)):
        if value and all(isinstance(r, dict) for r in value):
            headers = []
            # Collect columns from the complete table, but stop as soon as the
            # visible cap is full.  Sparse rows can otherwise create a quadratic
            # 800 x 800 rendering from a roughly 10 kB JSON envelope.
            all_headers = set()
            for r in value:
                for k in r:
                    all_headers.add(k)
                    if k not in headers and len(headers) < max_cols:
                        headers.append(k)
            rows = [[_cell(r.get(h, ""), float_fmt) for h in headers]
                    for r in value[:max_rows]]
            if len(value) > max_rows:
                notes.append("... %d more rows" % (len(value) - max_rows))
            if len(all_headers) > max_cols:
                notes.append("... %d more columns" % (len(all_headers) - max_cols))
            body = _gfm_table(headers, rows)
            return body + (("\n\n" + " / ".join(notes)) if notes else "")
        rows = [[_cell(v, float_fmt)] for v in value[:max_rows]]
        if len(value) > max_rows:
            notes.append("... %d more rows" % (len(value) - max_rows))
        body = _gfm_table(["value"], rows)
        return body + (("\n\n" + " / ".join(notes)) if notes else "")
    return "`%s`" % _fmt(value, float_fmt)


@_kind_keywords(sort="data_kind")
def to_markdown(value, data_kind, *, max_rows=20, max_cols=12, float_fmt="%.6g", title=None):
    """A Markdown rendering of *value* of *data_kind*. Tables and small numeric arrays
    become real GFM tables (capped at *max_rows* x *max_cols*, with a note when
    truncated); values that are not text become a one-line summary. Fail-closed on
    an unknown data kind. *title*, if given, is prepended as a bold line.

    データ種を指定して Markdown に整形する。
    """
    if data_kind not in _J.JSON_DATA_KINDS:
        raise ValueError("to_markdown: data kind %r has no Markdown rendering (have %s)"
                         % (data_kind, _J.JSON_DATA_KINDS))
    if data_kind == "table":
        body = _table_to_md(value, max_rows, max_cols, float_fmt)
    elif data_kind in ("feature", "scalar"):
        body = "`%s`" % _fmt(float(value), float_fmt)
    elif data_kind in ("region", "mask"):
        a = np.asarray(value) > 0.5
        n = int(a.sum())
        h, w = a.shape
        if n == 0:
            body = "empty region on %dx%d (0 of %d px)" % (h, w, h * w)
        else:
            rs, cs = np.where(a)
            body = ("coverage %.1f%% (%d of %d px) / bbox rows %d-%d, cols %d-%d on %dx%d"
                    % (100.0 * n / (h * w), n, h * w, int(rs.min()), int(rs.max()),
                       int(cs.min()), int(cs.max()), h, w))
    elif data_kind == "contour":
        cs = value.get("cs", [])
        total = int(sum(np.asarray(c).shape[0] for c in cs))
        sh = tuple(int(s) for s in value.get("shape", ()))
        body = "%d contour(s), %d points total on %s" % (len(cs), total, "x".join(map(str, sh)))
    elif data_kind in ("points", "keypoints", "matrix", "signal", "counts", "vector", "stokes"):
        body = _num_table(value, max_rows, max_cols, float_fmt)
    else:                                                        # image / color / volume / rgbvolume / polsweep
        a = np.asarray(value)
        body = "%s %s %s / %s" % (data_kind, "x".join(map(str, a.shape)), a.dtype, _stats_line(a))
    return ("**%s**\n\n%s" % (title, body)) if title else body


@_kind_keywords(sort="data_kind")
def json_block(value, data_kind, *, readable=True, lang="json"):
    """The exact JSON envelope for *value* wrapped in a fenced code block, ready to
    paste into a Markdown document. Round-trips through :func:`extract_json`.

    データ種つきの JSON を Markdown のコードブロックにする。
    """
    text = _J.to_json(value, data_kind, readable=readable, indent=1)
    return "```%s\n%s\n```" % (lang, text)


def extract_json(md):
    """Every fullseye envelope embedded in the Markdown string *md*, as a list of
    ``(value, sort)``. Fenced blocks that are not fullseye envelopes are ignored;
    a fenced block that *is* a fullseye envelope but malformed fails closed."""
    out = []
    for _info, block in _fenced_blocks(md):
        block = block.strip()
        if not block:
            continue
        try:
            obj = json.loads(block)
        except ValueError:
            continue                                            # not JSON -> not ours
        if not (isinstance(obj, dict) and _J.is_envelope(obj)):
            continue                                            # JSON, but not a fullseye envelope
        out.append(_J.from_jsonable(obj))                       # malformed fullseye envelope -> ValueError
    return out


def report(sections, *, title=None, with_json=False, float_fmt="%.6g"):
    """A single Markdown document from *sections*, an iterable of ``(heading, value,
    sort)``. Each section is an ``## heading`` and the readable rendering of the
    result; with ``with_json=True`` the exact envelope is folded underneath in a
    ``<details>`` so the same document is both readable and machine-recoverable
    (via :func:`extract_json`)."""
    parts = []
    if title:
        parts.append("# %s\n" % title)
    for sec in sections:
        try:
            heading, value, sort = sec
        except (TypeError, ValueError):
            raise ValueError("report: each section must be (heading, value, sort)") from None
        parts.append("## %s\n" % heading)
        parts.append(to_markdown(value, sort, float_fmt=float_fmt))
        if with_json:
            parts.append("\n<details><summary>JSON</summary>\n\n%s\n\n</details>"
                         % json_block(value, sort))
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"
