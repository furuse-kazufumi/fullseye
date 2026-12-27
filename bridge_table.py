# -*- coding: utf-8 -*-
"""bridge_table — a table of measurements to pandas, CSV and Excel, and back, with its units and its reasons.

The form in the middle is the one that :func:`object_table` returns: a dict with one array per column, ``columns`` (their
order), ``units``, ``missing`` (why a value is not there), ``spacing`` and ``notes``. A plain ``{name: values}`` works too.

* :func:`table_save` / :func:`table_open` — ``.csv`` and ``.xlsx``.
* :func:`table_frame` / :func:`table_from_frame` — a pandas ``DataFrame``; the rest travels in ``DataFrame.attrs``.

In both kinds of file the table itself is plain: ``pandas.read_excel(path)`` and ``pandas.read_csv(path, comment="#")`` give
the columns, Excel and Power BI see one header row in the workbook. What a file cannot hold is refused or named in ``notes``.
"""
from __future__ import annotations

import datetime
import json
import os
from typing import Any, Mapping, Optional

import numpy as np

__all__ = ["table_save", "table_open", "table_frame", "table_from_frame"]

_KEYS = ("n", "columns", "units", "spacing", "missing", "notes")
_UNKNOWN = "unknown"
_XLSX_ROWS = 1_048_575                                          # below the header, a limit of the format
_PLACES = "row and col are pixel centres, the first pixel is 0, rows go down; angles are counter-clockwise on the screen"


def _parts(table: Any, op: str) -> tuple:
    """(columns as {name: 1-D array}, units, missing, spacing, notes) of either form."""
    if not isinstance(table, Mapping) or not table:
        raise ValueError("%s: a table is a dict {column name: values}, or what object_table returns" % op)
    names = list(table["columns"]) if "columns" in table and "units" in table else list(table)
    cols, size = {}, None
    for name in names:
        if not isinstance(name, str) or not name or name != name.strip() or name.startswith("#") or not name.isprintable():
            raise ValueError("%s: %r cannot be the name of a column" % (op, name))
        a = np.asarray(table[name])
        if a.ndim != 1:
            raise ValueError("%s: column %r must be one-dimensional, got shape %s" % (op, name, a.shape))
        size = len(a) if size is None else size
        if len(a) != size:
            raise ValueError("%s: column %r has %d rows, the first one %d" % (op, name, len(a), size))
        if a.dtype.kind == "O":
            if not all(isinstance(v, str) for v in a.tolist()):
                raise ValueError("%s: column %r mixes types; use numbers, yes/no or text" % (op, name))
            a = a.astype(str) if len(a) else np.zeros(0, "U1")
        if a.dtype.kind not in "biufU":
            raise ValueError("%s: column %r holds %s; use numbers, yes/no or text" % (op, name, a.dtype))
        if a.dtype.kind == "f" and np.isinf(a).any():
            raise ValueError("%s: column %r has an infinite value, which files cannot hold" % (op, name))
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
    values = [[None if isinstance(v, float) and v != v else v for v in a.tolist()] for a in cols.values()]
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


def _restored(name, a, kind, notes):
    """The type a column had: files know numbers and text only."""
    if kind == "b" and a.dtype.kind != "b":
        words = {"true": True, "false": False, "1": True, "0": False, "1.0": True, "0.0": False}
        got = [words.get(str(v).lower()) for v in a.tolist()]
        if None not in got:
            return np.array(got, bool)
    elif kind in ("i", "u") and a.dtype.kind == "f" and np.isfinite(a).all() and (a == np.rint(a)).all():
        return a.astype(np.int64)
    elif kind in (None, a.dtype.kind) or (kind in "iu" and a.dtype.kind in "iu"):
        return a
    elif kind == "U":
        return a.astype(str)
    elif kind == "f" and a.dtype.kind in "iu":
        return a.astype(np.float64)
    notes.append("column %r is no longer what it was when it was written; it was read as %s" % (name, a.dtype))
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
    frame = pd.DataFrame(cols)
    frame.attrs.update(units=units, missing=missing, spacing=spacing, notes=notes)
    return frame


def table_from_frame(frame: Any, units: Optional[Mapping[str, str]] = None) -> dict:
    """A pandas ``DataFrame`` as a table that :func:`select_rows` and :func:`table_save` take.

    Parameters
    ----------
    frame : pandas.DataFrame
        Columns of numbers, yes/no or text. An empty cell of a column of numbers becomes ``nan``.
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
    cols = {}
    for name in frame.columns:
        s = frame[name]
        if pd.api.types.is_bool_dtype(s) and not s.isna().any():
            a = s.to_numpy(bool)
        elif pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_complex_dtype(s):
            whole = pd.api.types.is_integer_dtype(s) and not s.isna().any()
            a = s.to_numpy() if whole and s.to_numpy().dtype.kind in "iu" else s.to_numpy(np.float64, na_value=np.nan)
        else:
            if s.isna().any():
                notes.append("column %r: %d empty cells became empty text" % (name, int(s.isna().sum())))
            a = np.array(["" if e else str(v) for v, e in zip(s.tolist(), s.isna().tolist())], dtype=str)
            if not (pd.api.types.is_string_dtype(s) or s.dtype == object):
                notes.append("column %r (%s) became text" % (name, s.dtype))
        cols[name] = a
    if not isinstance(frame.index, pd.RangeIndex) and (frame.index.name is not None):
        notes.append("the index %r of the frame was left out; frame.reset_index() makes it a column" % frame.index.name)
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
    to 2**53; more is refused, and numbers with a point have 16 digits there (the CSV has every bit). The CSV is UTF-8 with the mark that Excel needs; the lines after the header that begin with ``#``
    have the units and the rest: ``pandas.read_csv(path, comment="#")``.

    Examples
    --------
        >>> table_save({"width": [3.0, 4.5]}, "widths.csv")["notes"]
        ['no unit given for: width']
    """
    op = "table_save"
    path = os.fspath(path)
    cols, units, missing, spacing, notes = _parts(table, op)
    if not cols:
        raise ValueError("%s: the table has no columns" % op)
    _together(cols, units, missing, spacing, notes)                                  # refuses a name that could not come back
    from defs_io import atomic_write
    kinds = {k: v.dtype.kind for k, v in cols.items()}
    rows = len(next(iter(cols.values())))
    kind = os.path.splitext(path)[1].lower()
    if kind == ".csv":
        from fileio import table_write_csv
        extra = json.dumps({"kinds": kinds, "missing": missing, "spacing": spacing, "notes": notes}, ensure_ascii=False)
        text = table_write_csv(cols, units=units, meta={
            "source": "Fullseye table_save", "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "coordinate_meaning": _PLACES, "fullseye": extra})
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
        if a.dtype.kind in "iu" and len(a) and (int(a.max()) > 2 ** 53 or int(a.min()) < -2 ** 53):
            raise ValueError("%s: column %r has whole numbers beyond 2**53, which Excel would round; write a .csv" % (op, name))
        if a.dtype.kind == "U" and len(a) and max(map(len, a.tolist())) > 32767:
            raise ValueError("%s: column %r has a text longer than the 32767 characters of a cell" % (op, name))
    xl = _openpyxl(op)
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font
    try:
        from objitems import item_text
    except ImportError:                                                                       # pragma: no cover
        item_text = None
    book = xl.Workbook(write_only=True)

    def cell(ws, v, bold=False):
        if isinstance(v, float) and v != v:
            return None
        if not isinstance(v, str) and not bold:
            return v
        c = WriteOnlyCell(ws, value=v)
        if isinstance(v, str):
            c.data_type = "s"                                                                 # "=..." stays a text
        if bold:
            c.font = Font(bold=True)
        return c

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
    sheet("table", list(cols), zip(*(a.tolist() for a in cols.values())))
    sheet("about", ["column", "unit", "kind", "meaning"], ([n, units[n], kinds[n], str(meaning(n) or "")] for n in cols))
    if missing:
        sheet("missing", ["column", "label", "reason"], ([k, v, w["reason"]] for k, why in missing.items() for w in why for v in w["labels"]))
    sheet("notes", ["what", "text"], [["places", _PLACES], ["spacing", json.dumps(spacing)]] + [["note", v] for v in notes])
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
    book = _openpyxl(op).load_workbook(path, read_only=True, data_only=True)
    try:
        first = book.worksheets[0].iter_rows(values_only=True)
        names = list(next(first, ()))
        while names and names[-1] is None:
            names.pop()
        if not names or any(not isinstance(v, str) for v in names) or len(set(names)) != len(names):
            raise ValueError("%s: the first row must hold the names of the columns, all different, got %r" % (op, names[:8]))
        lines = [r[:len(names)] for r in first if any(v is not None for v in r)]
        own = {s.title: [r for r in s.iter_rows(min_row=2, values_only=True)] for s in book.worksheets[1:]
               if s.title in ("about", "missing", "notes")}
    finally:
        book.close()
    about = {r[0]: r for r in own.get("about", []) if r and len(r) >= 3}
    notes = [str(r[1]) for r in own.get("notes", []) if r[0] == "note"]
    spacing = next((json.loads(r[1]) for r in own.get("notes", []) if r[0] == "spacing"), None)
    cols = {}
    for i, name in enumerate(names):
        values = [r[i] if i < len(r) else None for r in lines]
        there = [v for v in values if v is not None]
        if there and all(isinstance(v, bool) for v in there) and len(there) == len(values):
            a = np.array(values, bool)
        elif all(isinstance(v, (int, float)) for v in there) and not (not there and name in about and about[name][2] == "U"):
            whole = there and len(there) == len(values) and all(isinstance(v, int) for v in there)
            a = np.array(values, np.int64) if whole else np.array([np.nan if v is None else float(v) for v in values], np.float64)
        else:
            a = np.array(["" if v is None else str(v) for v in values], dtype=str)
        cols[name] = _restored(name, a, about[name][2] if name in about else None, notes)
    missing: dict = {}
    for r in own.get("missing", []):
        missing.setdefault(r[0], {}).setdefault(r[2], []).append(int(r[1]))
    missing = {k: [{"reason": w, "labels": v} for w, v in why.items()] for k, why in missing.items() if k in cols}
    return _finished(op, cols, {n: about[n][1] for n in names if n in about}, missing, spacing, notes)


def _finished(op, cols, units, missing, spacing, notes):
    notes = [v for v in notes if not v.startswith("no unit given for: ")]
    return _together(*_parts({"columns": list(cols), "units": units or {None: ""}, **cols, "missing": missing, "spacing": spacing,
                              "notes": notes}, op))


def _open_csv(op, path):
    import csv
    import io

    from fileio import _csv_number_column, table_read_csv
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("%s: %s is not UTF-8; in Excel choose 'CSV UTF-8' when you save" % (op, path)) from exc
    lines = text.splitlines()
    if len(lines) > 1 and lines[1].lstrip('"').startswith("# units:"):
        t = table_read_csv(text)
        extra = json.loads(t["meta"].get("fullseye", "{}"))
        cols, units = t["columns"], t["units"]
    else:
        rows = [r for r in csv.reader(io.StringIO(text, newline="")) if r]
        if not rows or len(set(rows[0])) != len(rows[0]):
            raise ValueError("%s: the first line must hold the names of the columns, all different" % op)
        bad = next((i for i, r in enumerate(rows) if len(r) != len(rows[0])), None)
        if bad is not None:
            raise ValueError("%s: line %d has %d values, the header %d" % (op, bad + 1, len(rows[bad]), len(rows[0])))
        cols = {n: _csv_number_column([r[i] for r in rows[1:]]) for i, n in enumerate(rows[0])}
        units, extra = {}, {}
    notes = list(extra.get("notes") or [])
    kinds = extra.get("kinds") or {}
    cols = {n: _restored(n, a, kinds.get(n), notes) for n, a in cols.items()}
    return _finished(op, cols, units, extra.get("missing") or {}, extra.get("spacing"), notes)
