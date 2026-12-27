# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Results of other operations as LaTeX: a fitted line, circle, plane or polynomial, a matrix, a pose, a table of features.

ほかの op の返り値を LaTeX の文字列にする。座標は x = 列、y = 行(画像の向き、y は下向き)。
係数は有効数字を ``digits`` 桁にし、行列と表は列ごとに小数点以下の桁をそろえる。表の字は全部逃がすので、利用者の字は命令として働かない。
"""
from __future__ import annotations

import math

import numpy as np

import formula_tree
from formula_fill import number, unit_latex
from formula_tree import FormulaError

KINDS = ("line", "circle", "plane", "polynomial", "matrix", "pose", "metrology", "table")
MAX_ROWS, MAX_COLUMNS = 1000, 50


def _number(value, what):
    value = value.item() if hasattr(value, "item") and np.ndim(value) == 0 else value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FormulaError("%s is not one real number" % what)
    if not math.isfinite(value):
        raise FormulaError("%s is %s, not a finite number" % (what, value))
    return value


def _array(value, what, ndim):
    value = np.asarray(value)
    if value.dtype.kind not in "iuf" or value.ndim != ndim or value.size == 0:
        raise FormulaError("%s is %d-dimensional and holds real numbers (got %s of %s)" % (what, ndim, value.shape, value.dtype))
    if not np.isfinite(value).all():
        raise FormulaError("%s holds a value that is not finite" % what)
    return value


def _terms(pairs, digits, errors=None):
    """``[(係数, 記号)]`` を足し合わせた式。係数 0 の項は書かず、係数 1 は記号だけにする。"""
    out = ""
    for i, (c, name) in enumerate(pairs):
        error = None if errors is None else errors[i]
        if c == 0 and not error:
            continue
        shown = number(abs(c), digits, error)
        body = shown.latex if not name else name if shown.latex == "1" and not error else \
            "%s %s" % ("(%s)" % shown.latex if error and not shown.latex.startswith("(") else shown.latex, name)
        if not name and error and not shown.latex.startswith("(") and (out or c < 0):
            body = "(%s)" % body
        out += (" - " if c < 0 else " + " if out else "") + body
    return out.strip() or "0"


def _plain_number(value, digits):
    from formula_fill import Filled
    return float(Filled._written(value, digits))


def _line(r, digits, names):
    cy, cx, dy, dx = (_number(r[k], k) for k in ("cy", "cx", "dy", "dx"))
    x, y = names
    if dx == 0 and dy == 0:
        raise FormulaError("the line has no direction: dx and dy are both 0")

    def shown(name, by, a, b, at, value):
        """As many digits as it takes for the formula to pass through the centre of the line as it was given."""
        for d in range(digits, 16):
            slope, whole = (float(_plain_number(v, d)) for v in (a, b))
            if abs(slope * at + whole - value) <= 10.0 ** -(digits + 1) * max(abs(at), abs(value)):
                break
        return "%s = %s" % (name, _terms([(a, by), (b, "")], d))
    if abs(dx) >= abs(dy):                                                                # 傾きの小さい方の式。縦の線も書ける
        a = dy / dx
        return shown(y, x, a, _whole(cy - a * cx, cy, a * cx), cx, cy)
    a = dx / dy
    return shown(x, y, a, _whole(cx - a * cy, cx, a * cy), cy, cx)


def _whole(value, *parts):
    """引き算の丸め屑を 0 にする。"""
    return 0.0 if abs(value) <= 1e-13 * max(map(abs, parts)) else value


def _away(name, centre, digits):
    if centre == 0:
        return name + "^{2}"
    return "(%s %s %s)^{2}" % (name, "-" if centre > 0 else "+", number(abs(centre), digits).latex)


def _circle(row, col, radius, digits, names):
    if radius < 0:
        raise FormulaError("the radius of the circle is negative: %g" % radius)
    shown = number(radius, digits)
    return "%s + %s = %s^{2}" % (_away(names[0], col, digits), _away(names[1], row, digits), "(%s)" % shown.latex if shown.compound else shown.latex)


def _plane(r, digits):
    point, normal = _array(r[0], "the point of the plane", 1), _array(r[1], "the normal of the plane", 1)
    if point.shape != (3,) or normal.shape != (3,) or not normal.any():
        raise FormulaError("a plane is a point and a normal of 3 numbers each")
    parts = [float(p) * float(n) for p, n in zip(point, normal)]
    shown = number(_whole(math.fsum(parts), 1e-300, *parts), digits)
    return "%s = %s" % (_terms([(_whole(float(n), 1.0), s) for n, s in zip(normal, "xyz")], digits), shown.latex)


def _columns(values, digits):
    """行列の要素の字。列ごとに小数点以下をそろえ、列の最大の 1e-13 倍より小さい要素(丸め屑)は 0 と書く。"""
    out = []
    for column in np.asarray(values).T:
        top = max(abs(float(v)) for v in column)
        cells = [0 if abs(float(v)) <= 1e-13 * top else v.item() for v in column]
        shown = [number(v, digits) for v in cells]
        if any("times" in s.latex for s in shown):
            out.append([s.latex for s in shown])
            continue
        places = max(len(s.latex.partition(".")[2]) for s in shown)
        out.append([s.latex if v == 0 and places == 0 else "%.*f" % (places, 0.0 if v == 0 else v) for s, v in zip(shown, cells)])
    return [list(row) for row in zip(*out)]


def _matrix(m, digits):
    m = _array(m, "the matrix", 2)
    if m.size > formula_tree.MAX_CELLS:
        raise FormulaError("a matrix has at most %d elements, not %d" % (formula_tree.MAX_CELLS, m.size))
    return "\\begin{bmatrix} %s \\end{bmatrix}" % " \\\\ ".join(" & ".join(r) for r in _columns(m, digits))


def _pose(r, digits):
    if isinstance(r, dict):
        r = (r["R"], r["t"])
    turn, move = _array(r[0], "R", 2), np.asarray(r[1])
    if turn.shape != (3, 3) or move.size != 3:
        raise FormulaError("a pose is R (3, 3) and t (3)")
    return "R = %s , \\quad t = %s" % (_matrix(turn, digits), _matrix(_array(move.reshape(3, 1), "t", 2), digits))


def _metrology(results, digits, names):
    lines = []
    for i, r in enumerate(results, 1):
        p, kind = r.get("params"), r.get("type")
        if p is None:
            raise FormulaError("object %d of the metrology result was not fitted: %s" % (i, r.get("error", "no reason given")))
        if kind == "circle":
            lines.append(_circle(float(p["row"]), float(p["col"]), float(p["radius"]), digits, names))
        elif kind == "line":
            r1, c1, r2, c2 = (float(p[k]) for k in ("row1", "col1", "row2", "col2"))
            lines.append(_line({"cy": r1, "cx": c1, "dy": r2 - r1, "dx": c2 - c1}, digits, names))
        else:
            keys = {"ellipse": (("ra", "a"), ("rb", "b")), "rectangle2": (("l1", "l_1"), ("l2", "l_2"))}.get(kind) or (("l1", "l_1"), ("l2", "l_2"))
            words = [("(%s_{0}, %s_{0})" % names, "(%s, %s)" % (number(float(p["col"]), digits).latex, number(float(p["row"]), digits).latex)),
                     *((s, number(float(p[k]), digits).latex) for k, s in keys),
                     ("\\phi", number(math.degrees(float(p["phi"])), digits).latex + "^{\\circ}")]
            lines.append(" , \\; ".join("%s = %s" % w for w in words))
    if not lines:
        raise FormulaError("the metrology result is empty")
    return lines[0] if len(lines) == 1 else "\\begin{gathered} %s \\end{gathered}" % " \\\\ ".join(lines)


def _table(value, digits, columns, units):
    """A dict of columns (or a list of dicts) as ``tabular``. Only commands of LaTeX itself: no package."""
    if isinstance(value, (list, tuple)):
        if not value or not all(isinstance(r, dict) for r in value):
            raise FormulaError("a table is a dict of columns or a list of dicts")
        names = list(dict.fromkeys(k for r in value for k in r))
        value = {k: [r.get(k) for r in value] for k in names}
    data = {str(k): v for k, v in value.items() if np.ndim(v) == 1 and not isinstance(v, str)}
    if columns is None:
        columns = list(data)
    else:
        columns = [columns] if isinstance(columns, str) else [str(c) for c in columns]
        for c in columns:
            if c not in data:
                raise FormulaError("the table has no column %r%s; it has %s" % (c, formula_tree.close_names(c, list(data), ""), ", ".join(data)))
    if not columns:
        raise FormulaError("the table has no columns")
    if len(columns) > MAX_COLUMNS:
        raise FormulaError("a table has at most %d columns, not %d: name them with columns=" % (MAX_COLUMNS, len(columns)))
    rows = {len(data[c]) for c in columns}
    if len(rows) != 1:
        raise FormulaError("the columns have different lengths: %s" % ", ".join("%s %d" % (c, len(data[c])) for c in columns))
    if rows.pop() > MAX_ROWS:
        raise FormulaError("a table has at most %d rows" % MAX_ROWS)
    units = dict(units or {})
    for c in units:
        if c not in columns:
            raise FormulaError("there is a unit for %r, which is not a column" % c)
    cells, sides = [], []
    for c in columns:
        values = [v.item() if hasattr(v, "item") else v for v in data[c]]
        numeric = all(v is None or isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
        sides.append("r" if numeric else "l")
        if not numeric:
            cells.append(["" if v is None else "yes" if v is True else "no" if v is False else formula_tree.escape_text(v) for v in values])
            continue
        real = [v for v in values if v is not None and math.isfinite(v)]
        shown = [number(v, digits) for v in real]
        places = max([len(s.latex.partition(".")[2]) for s in shown if "times" not in s.latex], default=0)
        written = iter([s.latex if "times" in s.latex else "%.*f" % (places, abs(v) if s.latex.strip("0.") == "" else v) for s, v in zip(shown, real)])
        cells.append(["$%s$" % next(written) if v is not None and math.isfinite(v) else "--" for v in values])
    heads = [formula_tree.escape_text(c) + (" [$%s$]" % unit_latex(units[c]) if units.get(c) else "") for c in columns]
    body = [("{}" if r[0].startswith(("[", "*")) else "") + " & ".join(r) + " \\\\" for r in zip(*cells)]      # \\\\ の次の [ と * は引数に読まれる
    return "\n".join(["\\begin{tabular}{%s}" % "".join(sides), "\\hline", " & ".join(heads) + " \\\\", "\\hline", *body, "\\hline", "\\end{tabular}"])


def _guess(value):
    if isinstance(value, dict):
        if {"cy", "cx", "dy", "dx"} <= set(value):
            return "line"
        if {"cy", "cx", "r"} <= set(value):
            return "circle"
        return "pose" if {"R", "t"} <= set(value) else "table"
    if isinstance(value, (tuple, list)) and value:
        if all(isinstance(r, dict) for r in value):
            return "metrology" if all("params" in r and "type" in r for r in value) else "table"
        shapes = [np.shape(v) if not isinstance(v, dict) else None for v in value]
        if len(value) in (2, 3) and shapes[0] == (3, 3) and shapes[1] in ((3,), (3, 1)):
            return "pose"
        if len(value) == 3 and shapes == [(3,), (3,), ()]:
            return "plane"
    if np.ndim(value) == 2:
        return "matrix"
    raise FormulaError("say what this is with kind=: %s" % ", ".join(KINDS))


def result(value, kind=None, digits=4, names=("x", "y"), errors=None, columns=None, units=None):
    """``(LaTeX, kind)``. The LaTeX of a table is text mode (``tabular``), everything else is a formula."""
    if kind is not None and kind not in KINDS:
        raise FormulaError("unknown kind %r%s; use %s" % (kind, formula_tree.close_names(str(kind), KINDS, ""), ", ".join(KINDS)))
    if isinstance(digits, bool) or int(digits) != digits or not 1 <= digits <= 15:
        raise FormulaError("digits is a whole number from 1 to 15, not %r" % (digits,))
    kind, digits = kind or _guess(value), int(digits)
    if errors is not None and kind != "polynomial":
        raise FormulaError("errors= belongs to a polynomial")
    if (columns is not None or units is not None) and kind != "table":
        raise FormulaError("columns= and units= belong to a table")
    if kind == "table":
        return _table(value, digits, columns, units), kind
    names = tuple(formula_tree.latex(formula_tree.parse(str(n))) for n in names)
    if len(names) != 2:
        raise FormulaError("names= are two symbols, for example (\"x\", \"y\")")
    try:
        if kind == "line":
            text = _line(value, digits, names)
        elif kind == "circle":
            text = _circle(_number(value["cy"], "cy"), _number(value["cx"], "cx"), _number(value["r"], "r"), digits, names)
        elif kind == "plane":
            text = _plane(value, digits)
        elif kind == "pose":
            text = _pose(value, digits)
        elif kind == "matrix":
            text = _matrix(value, digits)
        elif kind == "metrology":
            text = _metrology(value, digits, names)
        else:
            c = _array(value, "the coefficients", 1)
            if errors is not None:
                errors = _array(errors, "the errors", 1)
                if errors.shape != c.shape or (errors < 0).any():
                    raise FormulaError("there is one error, not negative, for each of the %d coefficients" % c.size)
                errors = [float(e) or None for e in errors]
            if c.size > 50:
                raise FormulaError("a polynomial has at most 50 coefficients")
            top = c.size - 1
            powers = ["" if n == 0 else names[0] if n == 1 else "%s^{%d}" % (names[0], n) for n in range(top, -1, -1)]
            text = "%s = %s" % (names[1], _terms(list(zip(c.tolist(), powers)), digits, errors))
    except (KeyError, IndexError, TypeError) as exc:
        raise FormulaError("this is not the result for kind %r: %s is missing" % (kind, exc)) from None
    return formula_tree.latex(formula_tree.parse(text)), kind
