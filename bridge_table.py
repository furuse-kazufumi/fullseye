# -*- coding: utf-8 -*-
"""bridge_table — a table of measurements to pandas, CSV and Excel, and back, with its units and its reasons.

The form in the middle is the one that :func:`object_table` returns: a dict with one array per column, ``columns`` (their
order), ``units``, ``missing`` (why a value is not there), ``spacing`` and ``notes``. A plain ``{name: values}`` works too.

* :func:`table_save` / :func:`table_open` — ``.csv`` and ``.xlsx``.
* :func:`table_frame` / :func:`table_from_frame` — a pandas ``DataFrame``; the rest travels in ``DataFrame.attrs``.

In both kinds of file the table itself is plain: ``pandas.read_excel(path)`` and ``pandas.read_csv(path, comment="#")`` give
the columns, Excel and Power BI see one header row in the workbook. What a file cannot hold is refused or named in ``notes``.

A column comes back with its values, its type and its gaps. Types: yes/no, whole numbers, numbers with a point, text, and times without a time zone
(``datetime64``). A gap is ``nan`` among numbers with a point and ``NaT`` among times; the other types have no such value, there the column is a
``numpy.ma.MaskedArray``, and ``tolist()`` gives ``None``. An empty text is a value, not a gap.
"""
from __future__ import annotations

import datetime
import json
import os
import re
from typing import Any, Mapping, Optional

import numpy as np

__all__ = ["table_save", "table_open", "table_frame", "table_from_frame"]

_KEYS = ("n", "columns", "units", "spacing", "missing", "notes")
_UNKNOWN = "unknown"
_XLSX_ROWS = 1_048_575                                          # below the header, a limit of the format
_DATES = ("s", "ms", "us", "ns")                               # the steps of time that numpy and pandas share
_OLD_KINDS = {"b": "bool", "i": "int64", "u": "uint64", "f": "float64", "U": "str"}      # how the first files named the types; they had no gap in a text
_WHOLE = re.compile(r"[+-]?[0-9]+\Z")
_TIME = re.compile(r"-?\d{4,}-\d\d-\d\d(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,9})?)?)?\Z")
_WORDS = {"true": True, "false": False, "1": True, "0": False, "1.0": True, "0.0": False}
_ESCAPE = re.compile("_(?=x[0-9A-Fa-f]{4}_)|[\x00-\x08\x0b-\x1f\ufffe\uffff]")      # what a workbook writes as _xHHHH_ (ECMA-376, ST_Xstring)
_PLACES = "row and col are pixel centres, the first pixel is 0, rows go down; angles are counter-clockwise on the screen"


def _gaps(a) -> np.ndarray:
    """Where a column has no value."""
    if isinstance(a, np.ma.MaskedArray):
        return np.ma.getmaskarray(a)
    return np.isnan(a) if a.dtype.kind == "f" else np.isnat(a) if a.dtype.kind == "M" else np.zeros(a.shape, bool)


def _with_gaps(a, gone):
    """The column *a* without the values at *gone*."""
    gone = np.asarray(gone, bool)
    if not gone.any():
        return a
    a = a.copy()
    a[gone] = {"f": np.nan, "M": np.datetime64("NaT"), "U": "", "b": False}.get(a.dtype.kind, 0)
    return a if a.dtype.kind in "fM" else np.ma.MaskedArray(a, mask=gone)


def _nothing(v) -> bool:
    return v is None or v is np.ma.masked or type(v).__name__ in ("NAType", "NaTType") or (
        isinstance(v, (float, np.floating)) and v != v) or (isinstance(v, np.datetime64) and bool(np.isnat(v)))


def _whole(values):
    """Whole numbers as int64 or uint64, or None when they do not fit."""
    for kind in (np.int64, np.uint64):
        if not values or (min(values) >= np.iinfo(kind).min and max(values) <= np.iinfo(kind).max):
            return np.array(values, kind)
    return None


def _exact(v) -> bool:
    try:
        return int(float(v)) == int(v)
    except OverflowError:
        return False


def _listed(values, empty="f"):
    """A column from single values as Python has them; ``None`` when one type cannot hold them all exactly. *empty*: the type when all are missing."""
    gone = [_nothing(v) for v in values]
    there = [v for v, g in zip(values, gone) if not g]
    kinds = {"b" if isinstance(v, (bool, np.bool_)) else "i" if isinstance(v, (int, np.integer)) else "f" if isinstance(v, (float, np.floating)) else
             "U" if isinstance(v, str) else "M" if isinstance(v, (datetime.date, np.datetime64)) else "?" for v in there}
    kind = empty if not there else kinds.pop() if len(kinds) == 1 else "f" if kinds == {"i", "f"} else "?"
    if kind == "i":
        a = _whole([int(v) for v in there])
        if a is None:
            return None
        if any(isinstance(v, (float, np.floating)) for v in values) and all(map(_exact, there)):
            kind = "f"                                                            # nan among them: numbers with a point, as numpy has it
    elif kind == "f":
        if not all(_exact(v) for v in there if isinstance(v, (int, np.integer))):
            return None
    elif kind == "b":
        a = np.array(there, bool)
    elif kind == "U":
        if any(v.endswith("\0") for v in there):                                  # numpy would drop it
            return None
        a = np.array([str(v) for v in there], dtype=str) if there else np.zeros(0, "U1")
    elif kind == "M":
        if any(getattr(v, "tzinfo", None) is not None for v in there):
            return None
        a = np.array([v.to_datetime64() if hasattr(v, "to_datetime64") else np.datetime64(v) for v in there])
    if kind == "f":
        return np.array([np.nan if g else float(v) for v, g in zip(values, gone)], np.float64)
    if kind == "?":
        return None
    out = np.zeros(len(values), a.dtype)
    out[~np.array(gone, bool)] = a
    return _with_gaps(out, gone)


def _column(op, name, values):
    """One column in the form that the head of this file describes."""
    if isinstance(values, (list, tuple)) and not any(isinstance(v, (list, tuple, np.ndarray)) and v is not np.ma.masked for v in values):
        a = _listed(list(values))                                                 # numpy alone would make text of [1, "a"], and round [2**60 + 1, 0.5]
    else:
        a = values if isinstance(values, np.ma.MaskedArray) else np.asarray(values)
        if a.ndim != 1:
            raise ValueError("%s: column %r must be one-dimensional, got shape %s" % (op, name, a.shape))
        if a.dtype.kind == "O":
            a = _listed(a.tolist(), "f" if len(a) else "U")
    if a is None:
        raise ValueError("%s: column %r mixes types, or has numbers that no type holds; use numbers, yes/no, times without a zone, or text" % (op, name))
    kind = a.dtype.kind
    if kind not in "biufUM":
        raise ValueError("%s: column %r holds %s; use numbers, yes/no, times without a zone, or text" % (op, name, a.dtype))
    gone = _gaps(a)
    if isinstance(a, np.ma.MaskedArray):
        a, gone = np.ma.getdata(a), gone | _gaps(np.ma.getdata(a))
    want = a.dtype.newbyteorder("=")
    if kind == "f":
        if np.isinf(a[~gone]).any():
            raise ValueError("%s: column %r has an infinite value, which files cannot hold" % (op, name))
        if a.dtype.itemsize > 8:
            want = np.dtype(np.float64)
    elif kind == "M":
        unit, count = np.datetime_data(a.dtype)
        want = np.dtype("M8[%s]" % (unit if unit in _DATES else "ns" if unit in ("ps", "fs", "as") else "s"))
        if unit == "generic":
            a = np.full(a.shape, "NaT", want)
    b = a.astype(want)
    if want != a.dtype and not (b.astype(a.dtype)[~gone] == a[~gone]).all():
        raise ValueError("%s: column %r holds %s, finer or longer than a table can hold" % (op, name, a.dtype))
    return _with_gaps(b, gone)


def _plain_values(a) -> list:
    """The values as Python has them, ``None`` for a gap; times as text."""
    if a.dtype.kind == "M":
        from selectcond import _time_texts
        return _time_texts(a)
    return [None if g else v for v, g in zip(np.ma.getdata(a).tolist(), _gaps(a).tolist())]


def _parts(table: Any, op: str) -> tuple:
    """(columns as {name: 1-D array}, units, missing, spacing, notes) of either form."""
    if not isinstance(table, Mapping) or not table:
        raise ValueError("%s: a table is a dict {column name: values}, or what object_table returns" % op)
    names = list(table["columns"]) if "columns" in table and "units" in table else list(table)
    cols, size = {}, None
    for name in names:
        if not isinstance(name, str) or not name or name != name.strip() or name.startswith("#") or not name.isprintable():
            raise ValueError("%s: %r cannot be the name of a column" % (op, name))
        a = _column(op, name, table[name])
        size = len(a) if size is None else size
        if len(a) != size:
            raise ValueError("%s: column %r has %d rows, the first one %d" % (op, name, len(a), size))
        cols[name] = a
    own = table.get("units") if "columns" in table else None
    units = {n: str((own or {}).get(n) or _UNKNOWN) for n in names}
    notes = [str(v) for v in (table.get("notes") or [])] if own is not None else []
    without = [n for n in names if units[n] == _UNKNOWN]
    if without:
        notes.append("no unit given for: " + ", ".join(without))
    missing = {}
    for name, why in ((table.get("missing") or {}) if own is not None else {}).items():
        missing[name] = [{"reason": str(w["reason"]), "labels": [int(v) for v in w["labels"]]} for w in why]
    spacing = table.get("spacing") if own is not None else None
    if spacing is not None:
        spacing = np.asarray(spacing, float).tolist()
    return cols, units, missing, spacing, list(dict.fromkeys(notes))


def _is_measured(value: Any) -> bool:
    """Is this a table as :func:`object_table` returns it: arrays under the names in ``columns``, with ``units``?"""
    return (isinstance(value, Mapping) and isinstance(value.get("units"), Mapping) and isinstance(value.get("columns"), (list, tuple))
            and len(value["columns"]) > 0 and all(isinstance(n, str) and n in value for n in value["columns"]))


def _report_rows(table: Any, op: str) -> tuple:
    """``(names, units, rows, remarks)`` of a measured table, for the reports; a missing value is None, its reason is in the remarks."""
    cols, units, missing, _, notes = _parts(table, op)
    values = [_plain_values(a) for a in cols.values()]
    remarks = []
    for name, why in missing.items():
        for w in why:
            some = ", ".join(map(str, w["labels"][:10])) + (", ... (%d)" % len(w["labels"]) if len(w["labels"]) > 10 else "")
            remarks.append("%s: no value for %s: %s" % (name, some, w["reason"]))
    return list(cols), [units[n] for n in cols], [list(v) for v in zip(*values)], remarks + list(notes)


def _together(cols, units, missing, spacing, notes) -> dict:
    n = len(next(iter(cols.values()))) if cols else 0
    clash = [k for k in cols if k in _KEYS]
    if clash:
        raise ValueError("table: the column name %r is used for something else in a table; rename the column" % clash[0])
    return {"n": n, "columns": list(cols), "spacing": tuple(spacing) if isinstance(spacing, list) else spacing, "units": units, **cols,
            "missing": {k: [{"reason": w["reason"], "labels": np.asarray(w["labels"], np.int64)} for w in v] for k, v in missing.items()},
            "notes": notes}


def _type(name) -> Optional[np.dtype]:
    """The type that a file names, None when it is not one of a table."""
    name = _OLD_KINDS.get(name, name) if isinstance(name, str) else None
    if name == "str":
        return np.dtype("U1")
    if not isinstance(name, str) or not re.fullmatch(r"bool|u?int(8|16|32|64)|float(16|32|64)|datetime64\[(s|ms|us|ns)\]", name):
        return None
    return np.dtype(name)


def _type_name(a) -> str:
    return "str" if a.dtype.kind == "U" else a.dtype.name


def _cast(values, want):
    """Values of a file (texts, or what a workbook has; None = empty cell) in the type that the column had, None when they are something else now."""
    kind, out, gone = want.kind, [], []
    for v in values:
        word = v.strip() if isinstance(v, str) else v
        gap = word is None or word == "" or isinstance(word, str) and word.lower() in ("nan", "nat")
        gone.append(gap)
        if gap:
            out.append(np.datetime64("NaT") if kind == "M" else 0)
        elif kind == "b":
            word = _WORDS.get(str(word).lower())
            if word is None:
                return None
            out.append(word)
        elif kind in "iu":
            if isinstance(word, str) and _WHOLE.match(word):
                word = int(word)
            if isinstance(word, bool):
                return None
            if type(word) is not int:                                             # Excel may have made 3.0 or 1.2E+05 of it
                try:
                    word = float(word)
                except (TypeError, ValueError):
                    return None
                if not word.is_integer() or abs(word) > 2 ** 53:
                    return None
            out.append(int(word))
        elif kind == "f":
            try:
                out.append(float(word))
            except (TypeError, ValueError, OverflowError):
                return None
            if isinstance(word, bool) or not isinstance(word, float) and not np.isfinite(out[-1]):
                return None
        else:
            try:
                if isinstance(word, str) and not _TIME.match(word) or not isinstance(word, (str, datetime.date)):
                    return None
                out.append(np.datetime64(word))
            except ValueError:
                return None
    if kind in "iu":
        a = _whole(out)
        if a is None:
            return None
        fits = not out or np.iinfo(want).min <= min(out) and max(out) <= np.iinfo(want).max
        a = a.astype(want) if fits else a
    elif kind == "M":
        a = np.array(out, "M8[s]" if not out else None)
        b = a.astype(want)
        a = b if np.array_equal(b.astype(a.dtype), a, equal_nan=True) else a
    else:
        a = np.array(out, bool if kind == "b" else np.float64)
        if kind == "f":
            with np.errstate(over="ignore"):
                b = a.astype(want)
            a = b if np.array_equal(b.astype(np.float64), a) else a               # changed since then: keep every digit
    return _with_gaps(a, gone)


def _texts(name, values, record, notes):
    """A column of text. A file has nothing in the cell for a gap and for an empty text; *record* (:func:`_blanks`) says which it was."""
    values = [None if v == "" else v for v in values]
    blank = [i for i, v in enumerate(values) if v is None]
    gone = np.array([v is None for v in values], bool)
    if record and blank:
        which, rows = ("missing", record["missing"]) if "missing" in record else ("empty", record["empty"])
        if not rows:
            gone[:] = gone if which == "empty" else False
        elif record["rows"] == len(values) and record["blank"] == len(blank) and set(rows) <= set(blank):
            picked = np.zeros(len(values), bool)
            picked[rows] = True
            gone = picked if which == "missing" else gone & ~picked
        else:
            notes.append("column %r: the table was changed, so empty texts and missing ones cannot be told apart; all count as missing" % name)
    return _with_gaps(np.array(["" if v is None else v for v in values], dtype=str) if values else np.zeros(0, "U1"), gone)


def _blanks(cols) -> dict:
    """``{column: which of the empty cells of a text column are gaps}``, or which are empty texts when those are fewer."""
    out = {}
    for name, a in cols.items():
        if a.dtype.kind == "U":
            gone = _gaps(a)
            empty = (np.ma.getdata(a) == "") & ~gone
            if gone.any() or empty.any():
                which, rows = ("missing", gone) if gone.sum() <= empty.sum() else ("empty", empty)
                out[name] = {"rows": len(a), "blank": int(gone.sum() + empty.sum()), which: np.flatnonzero(rows).tolist()}
    return out


def _restored(name, values, kind, record, notes, guess):
    """A column of a file: in the type it had when it was written, else as *guess* reads it."""
    want = _type(kind)
    if want is not None:
        if want.kind == "U" and kind in _OLD_KINDS:
            return np.array(["" if v is None else str(v) for v in values], dtype=str) if values else np.zeros(0, "U1")
        if want.kind == "U":
            return _texts(name, [v if v is None or isinstance(v, str) else str(v) for v in values], record, notes)
        a = _cast(values, want)
        if a is not None:
            return a
    a = guess(name, values, notes)
    if want is not None:
        notes.append("column %r is no longer what it was when it was written (%s); it was read as %s" % (name, kind, _type_name(a)))
    return a


def _pandas(op):
    try:
        import pandas
    except ImportError as exc:
        raise ImportError("%s needs pandas: pip install pandas" % op) from exc
    return pandas


def table_frame(table: Any) -> Any:
    """A table of measurements as a pandas ``DataFrame``: one row per object, one column per item.

    Parameters
    ----------
    table : dict
        What :func:`object_table` or :func:`table_open` returns, or ``{name: values}``.

    Returns
    -------
    pandas.DataFrame
        Units, reasons for missing values, spacing and notes are in ``frame.attrs`` (``frame.attrs["units"]["area"]``);
        whole numbers and yes/no with gaps have the types of pandas that can hold them (``Int64``, ``boolean``);
        :func:`table_from_frame` takes them back. pandas may lose ``attrs`` in a join of two frames.

    Examples
    --------
        >>> import numpy as np
        >>> lab = np.zeros((20, 20), int); lab[2:6, 3:9] = 1
        >>> table_frame(object_table(lab, features="area"))["area"].tolist()
        [24.0]
    """
    pd = _pandas("table_frame")
    cols, units, missing, spacing, notes = _parts(table, "table_frame")

    def series(a):
        if not isinstance(a, np.ma.MaskedArray):
            return a
        data, gone = np.ma.getdata(a), np.ma.getmaskarray(a)
        if a.dtype.kind == "U":
            return np.array([None if g else v for v, g in zip(data.tolist(), gone.tolist())], dtype=object)
        return (pd.arrays.BooleanArray if a.dtype.kind == "b" else pd.arrays.IntegerArray)(data, gone)
    frame = pd.DataFrame({k: series(a) for k, a in cols.items()})
    frame.attrs.update(units=units, missing=missing, spacing=spacing, notes=notes)
    return frame


def table_from_frame(frame: Any, units: Optional[Mapping[str, str]] = None) -> dict:
    """A pandas ``DataFrame`` as a table that :func:`select_rows` and :func:`table_save` take.

    Parameters
    ----------
    frame : pandas.DataFrame
        Columns of numbers, yes/no, times or text; any other type becomes text, and a note says so. An empty cell stays one: ``nan`` in a column of
        numbers with a point, ``NaT`` among times, else a masked value (``None`` in ``tolist()``).
    units : dict, optional
        ``{column: unit}``; added to those in ``frame.attrs``. A column without a unit has ``"unknown"``, and a note says so.

    Returns
    -------
    dict
        ``n``, ``columns``, ``units``, ``spacing``, one array per column, ``missing`` and ``notes``.

    Examples
    --------
        >>> import pandas as pd
        >>> t = table_from_frame(pd.DataFrame({"width": [3.0, 4.5]}), units={"width": "mm"})
        >>> t["n"], t["units"]["width"]
        (2, 'mm')
    """
    op = "table_from_frame"
    pd = _pandas(op)
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("%s: a pandas DataFrame is needed, got %s" % (op, type(frame).__name__))
    unknown = [k for k in (units or {}) if k not in frame.columns]
    if unknown:
        raise ValueError("%s: units names %r, which is not a column" % (op, unknown[0]))
    if frame.columns.has_duplicates or frame.columns.nlevels > 1:
        raise ValueError("%s: the names of the columns must be simple and different from each other" % op)
    notes = [str(v) for v in frame.attrs.get("notes") or []]
    types = pd.api.types
    cols = {}
    for name in frame.columns:
        s = frame[name]
        base = getattr(s.dtype, "numpy_dtype", None) or getattr(s.dtype, "subtype", None) or s.dtype
        gone = s.isna().to_numpy(bool)
        if isinstance(s.dtype, pd.CategoricalDtype):
            a = None
        elif types.is_bool_dtype(s) and s.dtype != object:
            a = _with_gaps((s.fillna(False) if gone.any() else s).to_numpy(bool), gone)
        elif types.is_integer_dtype(s):
            a = _with_gaps((s.fillna(0) if gone.any() else s).to_numpy(np.dtype(base)), gone)
        elif types.is_numeric_dtype(s) and not types.is_complex_dtype(s):
            a = s.to_numpy(base if isinstance(base, np.dtype) and base.kind == "f" else np.float64, na_value=np.nan)
        elif types.is_datetime64_dtype(s):
            a = s.to_numpy()
        else:
            a = _listed(s.tolist(), "U") if types.is_string_dtype(s) or s.dtype == object else None
        if a is None:
            a = _with_gaps(np.array(["" if e else str(v) for v, e in zip(s.tolist(), gone.tolist())], dtype=str), gone)
            notes.append("column %r (%s) became text" % (name, s.dtype if s.dtype != object else "of mixed or other types"))
        cols[name] = a
    if frame.index.name is not None or len(frame) and not types.is_integer_dtype(frame.index):
        notes.append("the index %sof the frame was left out; frame.reset_index() makes it a column"
                     % ("%r " % frame.index.name if frame.index.name is not None else ""))
    all_units = {**(frame.attrs.get("units") or {}), **(units or {})}
    notes = [v for v in notes if not v.startswith("no unit given for: ")]
    parts = _parts({"columns": list(cols), "units": all_units or {None: ""}, **cols, "missing": frame.attrs.get("missing") or {},
                    "spacing": frame.attrs.get("spacing"), "notes": notes}, op) if cols else ({}, {}, {}, None, notes)
    return _together(*parts)


def table_save(table: Any, path: str) -> dict:
    """Write a table of measurements to ``.xlsx`` (Excel, Power BI) or ``.csv`` (everything else), units and reasons included.

    Parameters
    ----------
    table : dict
        What :func:`object_table`, :func:`table_open` or :func:`table_from_frame` returns, or ``{name: values}``.
    path : str
        Ends in ``.xlsx`` or ``.csv``. An existing file is replaced, in one step.

    Returns
    -------
    dict
        ``path``, ``rows``, ``columns`` and ``notes`` (for example columns without a unit).

    Notes
    -----
    The workbook has the table on the first sheet, with one header row and an empty cell where a value is missing. The sheet
    ``about`` has the unit of each column, ``missing`` the reasons, ``notes`` the rest. Excel holds 1,048,575 rows and whole numbers up
    to 2**53; more is refused. Times finer than 1/1000 s or before March 1900 are text there, as Excel cannot hold them. The CSV is UTF-8 with the mark that Excel needs; the lines after the header that begin with ``#``
    have the units and the rest: ``pandas.read_csv(path, comment="#")``.

    Examples
    --------
        >>> table_save({"width": [3.0, 4.5]}, "widths.csv")["notes"]
        ['no unit given for: width']
    """
    from argcheck import check_path_order

    check_path_order("table_save", path, table, "table", path_first=False)
    op = "table_save"
    path = os.fspath(path)
    cols, units, missing, spacing, notes = _parts(table, op)
    if not cols:
        raise ValueError("%s: the table has no columns" % op)
    _together(cols, units, missing, spacing, notes)                                  # refuses a name that could not come back
    from defs_io import atomic_write
    kinds = {k: _type_name(v) for k, v in cols.items()}
    rows = len(next(iter(cols.values())))
    kind = os.path.splitext(path)[1].lower()
    if kind == ".csv":
        from fileio import _MAX_CSV_CHARS, table_write_csv
        extra = json.dumps({"kinds": kinds, "blanks": _blanks(cols), "missing": missing, "spacing": spacing, "notes": notes})
        cells = {}
        for k, a in cols.items():
            cells[k] = np.empty(rows, object)
            if a.dtype.kind == "M":
                cells[k][:] = [None if g else v for v, g in zip(np.datetime_as_string(a).tolist(), _gaps(a).tolist())]
            else:
                cells[k][:] = np.ma.getdata(a).tolist() if a.dtype.kind == "f" else _plain_values(a)              # nan stays "NaN"
        text = table_write_csv(cells, units=units, meta={
            "source": "Fullseye table_save", "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "coordinate_meaning": _PLACES, "fullseye": extra})
        if len(text) > _MAX_CSV_CHARS:
            raise ValueError("%s: the file would have %d characters, table_open reads %d" % (op, len(text), _MAX_CSV_CHARS))
        data = text.encode("utf-8-sig")

        def put(tmp):
            with open(tmp, "wb") as f:
                f.write(data)
        atomic_write(path, put, suffix=".csv")
    elif kind == ".xlsx":
        _save_xlsx(op, path, cols, units, missing, spacing, notes, kinds, rows, atomic_write)
    else:
        raise ValueError("%s: the file name must end in .xlsx or .csv, got %r" % (op, path))
    return {"path": path, "rows": rows, "columns": list(cols), "notes": notes}


def _openpyxl(op):
    try:
        import openpyxl
    except ImportError as exc:
        raise ImportError("%s needs openpyxl for .xlsx: pip install openpyxl (or use .csv)" % op) from exc
    return openpyxl


def _save_xlsx(op, path, cols, units, missing, spacing, notes, kinds, rows, atomic_write):
    if rows > _XLSX_ROWS:
        raise ValueError("%s: Excel holds %d rows, the table has %d; write a .csv" % (op, _XLSX_ROWS, rows))
    for name, a in cols.items():
        there = np.ma.getdata(a)[~_gaps(a)]
        if a.dtype.kind in "iu" and len(there) and (int(there.max()) > 2 ** 53 or int(there.min()) < -2 ** 53):
            raise ValueError("%s: column %r has whole numbers beyond 2**53, which Excel would round; write a .csv" % (op, name))
        if a.dtype.kind == "U" and len(there) and max(map(len, there.tolist())) > 32767:
            raise ValueError("%s: column %r has a text longer than the 32767 characters of a cell" % (op, name))
    xl = _openpyxl(op)
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font
    from openpyxl.utils.datetime import from_excel, to_excel
    try:
        from objitems import item_text
    except ImportError:                                                                       # pragma: no cover
        item_text = None
    book = xl.Workbook(write_only=True)

    def cell(ws, v, bold=False):
        number = isinstance(v, float) and (v == 0 or float("%.16g" % v) != v)     # openpyxl writes 16 digits, some numbers need 17; and -0 needs its point
        if not isinstance(v, str) and not bold and not number:
            return v
        c = WriteOnlyCell(ws, value=repr(v) if number else _ESCAPE.sub(lambda m: "_x%04X_" % ord(m.group()), v))
        c.data_type = "n" if number else "s"                                                  # "=..." stays a text
        if bold:
            c.font = Font(bold=True)
        return c

    def excel_time(v):
        """A time as Excel holds it, or as text when Excel would change it."""
        t = v.astype("M8[us]").item()
        if v.astype("M8[us]").astype(v.dtype) == v and isinstance(t, datetime.datetime) and t >= datetime.datetime(1900, 3, 1) and from_excel(to_excel(t)) == t:
            return t
        return str(v)

    def values(a):
        if a.dtype.kind != "M":
            return _plain_values(a)
        return [None if g else excel_time(v) for v, g in zip(a, _gaps(a).tolist())]

    def sheet(name, head, lines, freeze=True):
        ws = book.create_sheet(name)
        if freeze:
            ws.freeze_panes = "A2"
        ws.append([cell(ws, v, True) for v in head])
        for line in lines:
            ws.append([cell(ws, v) for v in line])

    def meaning(name):
        try:
            return item_text(name) if item_text else ""
        except (KeyError, ValueError):
            return ""
    sheet("table", list(cols), zip(*(values(a) for a in cols.values())))
    sheet("about", ["column", "unit", "kind", "meaning"], ([n, units[n], kinds[n], str(meaning(n) or "")] for n in cols))
    if missing:
        sheet("missing", ["column", "label", "reason"], ([k, v, w["reason"]] for k, why in missing.items() for w in why for v in w["labels"] or [None]))
    bare = np.logical_and.reduce([_gaps(a) | ((np.ma.getdata(a) == "") if a.dtype.kind == "U" else False) for a in cols.values()])
    last = int(np.flatnonzero(~bare)[-1]) + 1 if not bare.all() else 0
    own = [["places", _PLACES], ["spacing", json.dumps(spacing)], ["rows", json.dumps([rows, rows - last])]]     # how many of them end the table empty
    for k, r in _blanks(cols).items():
        which = "missing" if "missing" in r else "empty"
        for i in range(0, max(1, len(r[which])), 2000):                                       # a cell holds 32767 characters
            own.append(["blanks", json.dumps({"column": k, **r, which: r[which][i:i + 2000]})])
    sheet("notes", ["what", "text"], own + [["note", v] for v in notes])
    atomic_write(path, book.save, suffix=".xlsx")


def table_open(path: str) -> dict:
    """Read a table back from ``.xlsx`` or ``.csv``: one written by :func:`table_save`, also after changes in Excel, or any other.

    Parameters
    ----------
    path : str
        A workbook (its first sheet, names of the columns in the first row) or a CSV file in UTF-8.

    Returns
    -------
    dict
        The form of :func:`object_table`: ``n``, ``columns``, ``units``, ``spacing``, one array per column, ``missing``, ``notes``.
        Goes into :func:`select_rows`. Units that the file does not have are ``"unknown"``, and a note names the columns. Formulas
        come as the value that Excel stored.

    Examples
    --------
        >>> saved = table_save({"width": [3.0, 4.5]}, "widths.xlsx")
        >>> table_open("widths.xlsx")["width"].tolist()
        [3.0, 4.5]
    """
    op = "table_open"
    path = os.fspath(path)
    kind = os.path.splitext(path)[1].lower()
    if kind == ".csv":
        return _open_csv(op, path)
    if kind != ".xlsx":
        raise ValueError("%s: the file name must end in .xlsx or .csv, got %r" % (op, path))
    book, plain = _workbook(op, path)
    try:
        if plain:                                                                             # but table_save itself writes as Excel does, and says how many rows
            plain = not any(r[:1] == ("rows",) for s in book.worksheets[1:] if s.title == "notes" for r in s.iter_rows(values_only=True))

        def rows_of(sheet, **more):
            return (tuple(v if plain else _unescaped(v) for v in r) for r in sheet.iter_rows(values_only=True, **more))
        first = rows_of(book.worksheets[0])
        names = list(next(first, ()))
        while names and names[-1] is None:
            names.pop()
        if not names or any(not isinstance(v, str) for v in names) or len(set(names)) != len(names):
            raise ValueError("%s: the first row must hold the names of the columns, all different, got %r" % (op, names[:8]))
        lines = [r[:len(names)] for r in first]
        own = {s.title: list(rows_of(s, min_row=2)) for s in book.worksheets[1:] if s.title in ("about", "missing", "notes")}
    finally:
        book.close()
    while lines and all(v is None for v in lines[-1]):                                        # empty rows inside the table are rows, those behind it are not
        lines.pop()
    about = {r[0]: r for r in own.get("about", []) if r and len(r) >= 3}
    said: dict = {}
    for r in own.get("notes", []):
        if len(r) >= 2:
            said.setdefault(r[0], []).append("" if r[1] is None else str(r[1]))
    notes = said.get("note", [])
    spacing = json.loads(said["spacing"][0]) if "spacing" in said else None
    if about and "rows" in said:
        count, behind = json.loads(said["rows"][0])
        if len(lines) == count - behind:                                                      # but these were written, unless somebody changed the table
            lines += [()] * behind
    records: dict = {}
    for r in map(json.loads, said.get("blanks", []) if about else []):
        which = "missing" if "missing" in r else "empty"
        records.setdefault(r["column"], {**r, which: []})[which].extend(r[which])
    cols = {}
    for i, name in enumerate(names):
        values = [r[i] if i < len(r) else None for r in lines]
        cols[name] = _restored(name, values, about[name][2] if name in about else None, records.get(name), notes, _guess_cells)
    missing: dict = {}
    for r in own.get("missing", []):
        why = missing.setdefault(r[0], {}).setdefault(r[2] or "", [])
        if r[1] is not None:
            why.append(int(r[1]))
    missing = {k: [{"reason": w, "labels": v} for w, v in why.items()] for k, why in missing.items() if k in cols}
    return _finished(op, cols, {n: about[n][1] for n in names if n in about}, missing, spacing, notes)


def _workbook(op, path):
    """The workbook with its texts as they stand in the file, and whether they are plain there.

    Excel writes a character that XML cannot hold as _xHHHH_, and the text "_x0041_" as "_x005F_x0041_" (ECMA-376, ST_Xstring); so do LibreOffice and
    XlsxWriter. openpyxl writes every text as it is, and reads the texts that a workbook shares half decoded: "_x0041_" may be either one then."""
    _openpyxl(op)
    from openpyxl.cell.text import Text
    from openpyxl.reader.excel import ExcelReader
    from openpyxl.xml.constants import ARC_APP, SHARED_STRINGS, SHEET_MAIN_NS
    from openpyxl.xml.functions import fromstring, iterparse

    class Reader(ExcelReader):
        plain = False

        def read_strings(self):
            if ARC_APP in self.valid_files:
                said = {e.tag.rpartition("}")[2]: e.text or "" for e in fromstring(self.archive.read(ARC_APP))}
                name = said.get("Application", "")
                self.plain = "openpyxl" in name.lower() or name == "Microsoft Excel" and bool(re.fullmatch(r"[23]\.\d{1,2}", said.get("AppVersion", "")))
            if self.plain:
                return super().read_strings()
            part = self.package.find(SHARED_STRINGS)
            if part is not None:
                with self.archive.open(part.PartName[1:]) as src:
                    for _, node in iterparse(src):
                        if node.tag == "{%s}si" % SHEET_MAIN_NS:
                            self.shared_strings.append(Text.from_tree(node).content)
                            node.clear()

    reader = Reader(path, read_only=True, data_only=True)
    try:
        reader.read()
    except BaseException:
        reader.archive.close()
        raise
    return reader.wb, reader.plain


def _unescaped(v):
    """A text of a workbook with its _xHHHH_ as characters; half of a pair (D800 to DFFF) is none and stays."""
    return re.sub("_x((?![dD][89a-fA-F])[0-9A-Fa-f]{4})_", lambda m: chr(int(m.group(1), 16)), v) if isinstance(v, str) and "_x" in v else v


def _guess_cells(name, values, notes):
    """The column of a workbook that does not say its type."""
    there = [v for v in values if v is not None]
    if any(isinstance(v, float) for v in there) or (len(there) < len(values) and all(type(v) is int and abs(v) <= 2 ** 53 for v in there)):
        values = [float("nan") if v is None else v for v in values]                          # Excel does not say whether 3 was 3.0
    a = _listed(values)
    if a is None and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in there):
        a = np.array([np.nan if v is None else float(v) for v in values])                    # Excel itself has no more than a float
    if a is None:
        notes.append("column %r mixes types; it was read as text" % name)
        a = _with_gaps(np.array(["" if v is None else str(v) for v in values], dtype=str), [v is None for v in values])
    return a


def _guess_texts(name, values, notes):
    """The column of a CSV file that does not say its type."""
    from fileio import _csv_number_column
    there = [v for v in values if v != ""]
    try:
        for v in there:
            float(v)
    except ValueError:
        return np.array(values, dtype=str)
    whole = [v for v in there if _WHOLE.match(v)]
    if any("_" in v for v in there) or any(len(v.lstrip("+-")) > 1 and v.lstrip("+-")[0] == "0" for v in whole):
        notes.append("column %r has numbers with zeros in front or with _, as serial numbers have; it was read as text" % name)
    elif whole and (_whole([int(v) for v in whole]) is None or len(whole) < len(there) and not all(_exact(int(v)) for v in whole)):
        notes.append("column %r has whole numbers too long for a number; it was read as text" % name)
    else:
        return _csv_number_column(values)
    return np.array(values, dtype=str)


def _finished(op, cols, units, missing, spacing, notes):
    notes = [v for v in notes if not v.startswith("no unit given for: ")]
    return _together(*_parts({"columns": list(cols), "units": units or {None: ""}, **cols, "missing": missing, "spacing": spacing,
                              "notes": notes}, op))


def _open_csv(op, path):
    import csv
    import io

    from fileio import _csv_parts
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("%s: %s is not UTF-8; in Excel choose 'CSV UTF-8' when you save" % (op, path)) from exc
    lines = io.StringIO(text, newline="")
    next(lines, "")
    if next(lines, "").lstrip('"').startswith("# units:"):
        cols, units, meta = _csv_parts(text, op)
        extra = json.loads(meta.get("fullseye", "{}"))
    else:
        rows = [r for r in csv.reader(io.StringIO(text, newline="")) if r]
        if not rows or len(set(rows[0])) != len(rows[0]):
            raise ValueError("%s: the first line must hold the names of the columns, all different" % op)
        bad = next((i for i, r in enumerate(rows) if len(r) != len(rows[0])), None)
        if bad is not None:
            raise ValueError("%s: line %d has %d values, the header %d" % (op, bad + 1, len(rows[bad]), len(rows[0])))
        cols = {n: [r[i] for r in rows[1:]] for i, n in enumerate(rows[0])}
        units, extra = {}, {}
    notes = list(extra.get("notes") or [])
    kinds, blanks = extra.get("kinds") or {}, extra.get("blanks") or {}
    cols = {n: _restored(n, v, kinds.get(n), blanks.get(n), notes, _guess_texts) for n, v in cols.items()}
    return _finished(op, cols, units, extra.get("missing") or {}, extra.get("spacing"), notes)
