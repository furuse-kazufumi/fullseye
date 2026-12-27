# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Values in a formula: the formula, the same formula with the measured numbers, and the answer.

式に値を入れる。木を :mod:`formula_tree` で読み、値を入れた式を書き、式そのものを計算する(``eval`` は使わない)。

- 答えは丸める前の値から出す。式の中に見える数は丸めてあるので、見える数で計算し直すと最後の桁がずれる事がある。
- ``±`` は誤差が渡された時だけ付ける。答えの誤差は 1 次の伝播(記号どうしは独立とみなす)。
- 誤差の桁は Particle Data Group の決まり: 頭の 3 桁が 100 から 354 なら 2 桁、355 から 949 なら 1 桁、950 からは切り上げて 2 桁。1 桁で渡された誤差(0.3)は 1 桁のまま。値は誤差と同じ位まで。
- 値に単位が渡された時は換算して計算し(:mod:`formula_units`)、次元が合わない式と知らない単位は断る。どの値にも長さなどの単位が無い時は数だけで計算し、
  ``unit=`` は書くだけ。度・mrad・``%`` は数そのものなので、いつも計算に入る。
- 2 通りに読める式(``\\sin(x)^2`` など)は値を出さずに断る。値を入れた式は、もう一度読んで計算し、同じ答えになる時だけ出す。
"""
from __future__ import annotations

import difflib
import math
import re
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction

import formula_tree
import formula_units
from formula_tree import FormulaError, Node

MAX_SYMBOLS = 100
_DEGREES = ("deg", "°")
_SCALE = {"deg": math.pi / 180, "°": math.pi / 180, "%": 0.01}                              # 数そのものである単位
_FIELDS = ("value", "error", "unit", "name", "from")


# --------------------------------------------------------------------------- #
# Numbers and units as LaTeX and as plain characters
# --------------------------------------------------------------------------- #
_UP = dict(zip("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻"))
_DOWN = {v: k for k, v in _UP.items()}
_UNIT = re.compile(r"\s*(?:(?P<word>[A-Za-zµμΩÅ]+)|(?P<degree>°)|(?P<percent>%)|(?P<one>1(?=\s*/))|(?P<power>\^\s*-?\d+|\^\{-?\d+\}|[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+)|(?P<sign>[/·⋅*])|(?P<open>\()|(?P<close>\)))")


def unit_latex(unit):
    """``"mm^2"`` ``"m/s"`` ``"µm"`` ``"°"`` ``"%"`` ``"N·m"`` as LaTeX with upright letters. Anything else is refused."""
    unit, out, at, last = str(unit).strip(), "", 0, None
    if len(unit) > 60:
        raise FormulaError("a unit has at most 60 characters")
    while at < len(unit):
        m = _UNIT.match(unit, at)
        if not m or m.lastgroup == "power" and last not in ("word", "close"):
            raise FormulaError("the unit %r cannot be read at character %d; write it like mm, mm^2, m/s, N*m, 1/mm, deg, %%" % (unit, at + 1))
        what, text = m.lastgroup, m.group().strip()
        if what in ("word", "one", "open", "percent", "degree") and last in ("word", "power", "close", "percent"):
            out += "\\,"
        if what == "word":
            if text == "deg":
                out += "{}^{\\circ}"
            else:
                for part in re.findall("[µμ]|Ω|Å|[A-Za-z]+", text):
                    out += {"µ": "\\mathrm{\\mu}", "μ": "\\mathrm{\\mu}", "Ω": "\\Omega", "Å": "\\text{Å}"}.get(part) or "\\mathrm{%s}" % part
        elif what == "power":
            out += "^{%s}" % "".join(_DOWN.get(c, c) for c in text if c not in "^{} ")
        else:
            out += {"degree": "{}^{\\circ}", "percent": "\\%", "one": "1", "open": "(", "close": ")"}.get(what) or ("/" if text == "/" else "\\cdot ")
        at, last = m.end(), what
    try:
        return formula_tree.latex(formula_tree.parse(out)) if out else ""
    except FormulaError:
        raise FormulaError("the unit %r cannot be read" % unit) from None


def unit_plain(unit):
    """The unit for a table of plain characters: ``mm^2`` becomes ``mm²``."""
    unit = re.sub(r"\^\{?\s*(-?\d+)\}?", lambda m: "".join(_UP[c] for c in m[1]), str(unit).strip())
    return "°" if unit == "deg" else unit


def _decimal(value):
    return Decimal(repr(float(value))) if not isinstance(value, int) else Decimal(value)


def _exponent(d):
    return d.adjusted() if d else 0


def _fixed(d, places):
    return "{:f}".format(d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN))


class Shown:
    """A number as it is written: ``latex`` and ``plain`` characters without the unit, and whether digits were left out (``rounded``)."""
    __slots__ = ("latex", "plain", "rounded", "compound", "negative")

    def __init__(self, mantissa, power, rounded, error=None):
        minus = lambda s: s.replace("-", "−")                                             # noqa: E731
        zero = mantissa.startswith("-") and not mantissa.strip("-0.")
        mantissa = mantissa[1:] if zero else mantissa                                      # -0.00 と書かない
        self.latex = mantissa + (" \\pm " + error if error else "")
        self.plain = minus(mantissa) + (" ± " + error if error else "")
        if power is not None:
            if error:
                self.latex, self.plain = "(%s)" % self.latex, "(%s)" % self.plain
            self.latex += " \\times 10^{%d}" % power
            self.plain += "×10" + "".join(_UP[c] for c in str(power))
        self.rounded, self.compound, self.negative = rounded, power is not None or bool(error), mantissa.startswith("-")


def error_digits(error):
    """How many digits of *error* are written (1 or 2), and the error itself after rounding: the rule of the Particle Data Group."""
    e = _decimal(error)
    three = int(e.scaleb(2 - _exponent(e)).to_integral_value(ROUND_HALF_EVEN))              # 頭の 3 桁
    keep = 1 if 355 <= three < 950 else 2
    if e < 10 and len(e.normalize().as_tuple().digits) == 1 and three < 950:               # 0.3 と渡された物を 0.30 とは書かない
        keep = 1
    place = keep - 1 - _exponent(e)
    if three >= 950:                                                                      # 0.0097 -> 0.010
        place = 1 - (_exponent(e) + 1)
    return place


def number(value, digits=4, error=None):
    """*value* for a formula, see :class:`Shown`. Without *error*: *digits* digits, but never fewer than the whole part. Whole numbers stay whole."""
    d = _decimal(value)
    if error:
        place, e = error_digits(error), _decimal(error)
        if d and place + _exponent(d) > 14:                                               # 倍精度の 15 桁より細かい誤差: 位をそろえず、別々に書く
            a, b = number(value, 15), number(error, 2)
            out = Shown("0", None, a.rounded)
            out.latex, out.plain = "(%s \\pm %s)" % (a.latex, b.latex), "(%s ± %s)" % (a.plain, b.plain)
            out.compound, out.negative = True, a.negative
            return out
        top = max(_exponent(d), _exponent(e)) if d else _exponent(e)
        power = top if place < 0 or top >= 6 or top < -4 else None
        shift = 0 if power is None else power
        mantissa, spread = _fixed(d.scaleb(-shift), place + shift), _fixed(e.scaleb(-shift), place + shift)
        return Shown(mantissa, power, True, spread)
    top = _exponent(d)
    if isinstance(value, int) and top < 12:
        return Shown(str(value), None, False)
    power = top if d and (top >= 6 or top < -4) else None
    m = d.scaleb(-(power or 0))
    places = max(0, digits - 1 - (_exponent(m) if m else 0))
    text = _fixed(m, places)
    if power is None and m and places and _exponent(Decimal(text)) > _exponent(m):                          # 0.99999 -> 1.0000 でなく 1.000
        places -= 1
        text = _fixed(m, places)
    if power is not None and abs(Decimal(text)) >= 10:                                     # 9.9996 -> 10.00 -> 1.000 と指数 +1
        power += 1
        text = _fixed(m.scaleb(-1), places)
    back = Decimal(text)
    exact = abs(back - d.scaleb(-(power or 0))) <= abs(back) * Decimal("1e-13")
    if exact and "." in text:                                                             # ちょうどの数に 0 を足さない
        text = text.rstrip("0").rstrip(".")
    return Shown(text, power, not exact)


# --------------------------------------------------------------------------- #
# The value of a formula, with its derivatives
# --------------------------------------------------------------------------- #
def _float(x):
    """*x* as a float; infinite when it is too large."""
    try:
        return float(x)
    except OverflowError:
        return math.inf if x > 0 else -math.inf


def _exact(v):
    """Whole numbers and fractions of them stay exact, so that 10000000000000001 - 10000000000000000 is 1; from 1000 bits on they become floats."""
    if isinstance(v, (int, Fraction)) and max(abs(v.numerator).bit_length(), v.denominator.bit_length()) <= 1000:
        return Fraction(v)
    return _float(v)


class _Dual:
    """A number and its derivative by each symbol."""
    __slots__ = ("v", "d", "u")                                                           # u: 次元(formula_units)

    def __init__(self, v, d=None, u=None):
        self.v, self.d, self.u = _exact(v), d or {}, u or {}

    def chain(self, v, slope, u=None):
        return _Dual(v, {k: slope * g for k, g in self.d.items()}, self.u if u is None else u)

    def join(self, other, v, a, b, u):
        return _Dual(v, {k: (a * self.d[k] if k in self.d else 0.0) + (b * other.d[k] if k in other.d else 0.0) for k in {**self.d, **other.d}}, u)


def _sign(x):
    return (x > 0) - (x < 0)


#: 名前 -> (値, 傾き)
_FUNCTIONS = {
    "sin": (math.sin, math.cos), "cos": (math.cos, lambda x: -math.sin(x)), "tan": (math.tan, lambda x: 1 + math.tan(x) ** 2),
    "cot": (lambda x: 1 / math.tan(x), lambda x: -1 / math.sin(x) ** 2), "sec": (lambda x: 1 / math.cos(x), lambda x: math.tan(x) / math.cos(x)),
    "csc": (lambda x: 1 / math.sin(x), lambda x: -1 / (math.sin(x) * math.tan(x))),
    "arcsin": (math.asin, lambda x: 1 / math.sqrt(1 - x * x)), "arccos": (math.acos, lambda x: -1 / math.sqrt(1 - x * x)), "arctan": (math.atan, lambda x: 1 / (1 + x * x)),
    "sinh": (math.sinh, math.cosh), "cosh": (math.cosh, math.sinh), "tanh": (math.tanh, lambda x: 1 - math.tanh(x) ** 2),
    "exp": (math.exp, math.exp), "ln": (math.log, lambda x: 1 / x), "lg": (math.log10, lambda x: 1 / (x * math.log(10))),
}
_INVERSE = {"sin": "arcsin", "cos": "arccos", "tan": "arctan"}
_BRACKETS = {"(": ")", "[": "]", "{": "}", "⌊": "⌋", "⌈": "⌉", "|": "|"}


def _bare(k):
    """The element below an exponent."""
    return k.kids[0] if k.kind == "script" else k


def _is_fence(k):
    return _bare(k).kind == "fence"


class _Eval:
    """Walks over the tree. Every piece that has no single meaning is refused with a sentence, never guessed."""

    def __init__(self, find, source, errors=None):
        self.find, self.source, self.errors, self.notes = find, source, errors or {}, []

    def spread(self, value):
        """The error of *value*, to first order."""
        return math.hypot(*(_float(g) * self.errors.get(k, 0.0) for k, g in value.d.items()))

    def corner(self, what):
        note = "%s has a corner within the error of the values: the error of the answer is an upper estimate there" % what
        if note not in self.notes:
            self.notes.append(note)

    def fail(self, node, why):
        raise FormulaError("no value for %s: %s" % (formula_tree.latex(node) if node is not None else "the end of the formula", why))

    def row(self, node):
        kids = formula_tree.joined_numbers(node.kids)
        if not kids:
            raise FormulaError("an empty place has no value")
        value, i = self.sum(kids, 0, None)
        if i < len(kids):
            self.fail(kids[i], "it does not fit here")
        return value

    def sum(self, kids, i, stop):
        total = None
        while True:
            sign = 1
            if i < len(kids) and kids[i].kind == "sym" and kids[i].text in "+−":
                sign, i = (-1 if kids[i].text == "−" else 1), i + 1
            elif total is not None:
                return total, i
            term, i = self.product(kids, i, stop)
            if total is not None and total.u != term.u:
                self.fail(kids[i - 1], "it adds %s and %s; give every symbol a unit, or none" % (formula_units.name(total.u), formula_units.name(term.u)))
            total = term.chain(sign * term.v, sign) if total is None else total.join(term, total.v + sign * term.v, 1, sign, total.u)

    def starts(self, kids, i, stop):
        """Does another factor stand at *i* without a sign between?"""
        if i >= len(kids):
            return False
        k = kids[i]
        if stop is not None and _bare(k).kind == "sym" and _bare(k).text == stop:
            return False
        return k.cls not in ("bin", "rel", "close", "punct") and not (k.kind == "sym" and k.text in "/%")

    def product(self, kids, i, stop, only=False):
        """``only``: the argument of sin and the like, which ends before the next sign, bracket or function."""
        value, i = self.factor(kids, i, stop)
        divided = False
        while i < len(kids):
            k = kids[i]
            word = k.text if k.kind == "sym" else None
            if word in ("×", "⋅", "∗", "÷", "/") and not only:
                other, i = self.factor(kids, i + 1, stop, signed=True)
                if word in ("÷", "/"):
                    value, divided = self.divide(value, other, k), True
                else:
                    value, divided = value.join(other, value.v * other.v, other.v, value.v, formula_units.times(value.u, other.u)), False
            elif self.starts(kids, i, stop) and not (only and (k.kind == "name" or k.kind == "script" and k.kids[0].kind == "name" or
                                                                       k.cls == "open" or _is_fence(k) or _bare(k).text == "|")):
                if divided:
                    self.fail(k, "a/b c can mean two things; write \\frac{a}{b} c or a/(b c)")
                if k.kind == "frac" and kids[i - 1].kind == "num" and all(n.kind in ("row", "num") for part in k.kids for n in part.walk()):
                    self.fail(k, "a number before a fraction can be a product or a mixed number; write %s \\times %s or a decimal number" % (kids[i - 1].text, formula_tree.latex(k)))
                other, i = self.factor(kids, i, stop)
                value = value.join(other, value.v * other.v, other.v, value.v, formula_units.times(value.u, other.u))
            else:
                break
        return value, i

    def divide(self, a, b, node):
        if b.v == 0:
            self.fail(node, "it divides by zero")
        return a.join(b, a.v / b.v, 1 / b.v, -(a.v / b.v) / b.v, formula_units.times(a.u, b.u, -1))

    def factor(self, kids, i, stop, signed=False):
        if i >= len(kids):
            self.fail(None, "a number or a symbol is missing")
        k = kids[i]
        if signed and k.kind == "sym" and k.text == "−":
            value, i = self.factor(kids, i + 1, stop)
            return value.chain(-value.v, -1), i
        name = k if k.kind == "name" else k.kids[0] if k.kind == "script" and k.kids[0].kind == "name" else None
        if name is not None and self.find(k) is None:
            return self.function(k, name, kids, i + 1, stop)
        if k.kind == "sym" and self.find(k) is None and (k.cls == "open" or k.text == "|"):
            close = _BRACKETS.get(k.text) or self.fail(k, "this bracket has no value here")
            value, i = self.sum(kids, i + 1, close)
            if i >= len(kids) or (kids[i].kids[0] if kids[i].kind == "script" else kids[i]).text != close:
                self.fail(k, "its closing bracket is missing")
            value = self.bracket(value, k.text, k)
            if kids[i].kind == "script":
                value = self.power(value, kids[i])
            i += 1
        else:
            value, i = self.atom(k), i + 1
        while i < len(kids) and kids[i].kind == "sym" and kids[i].text in ("%", "!"):
            if kids[i].text == "%":
                value = value.chain(value.v / 100, 0.01)
            else:
                if value.v < 0 or value.v != int(value.v) or value.v > 170 or any(value.d.values()) or value.u:
                    self.fail(kids[i], "a factorial needs a whole number from 0 to 170 without an error")
                value = _Dual(math.factorial(int(value.v)))
            i += 1
        return value, i

    def bracket(self, value, left, node):
        if left == "|":
            spread = self.spread(value)
            if spread and spread >= abs(value.v):                                         # 傾きは ±1 なので、ずれは中身のずれより大きくならない
                self.corner("|x|")
            return value.chain(abs(value.v), _sign(value.v) or 1)
        if left in "⌊⌈":
            if any(value.d.values()) or value.u:
                self.fail(node, "rounding to a whole number needs a value without %s" % ("a unit" if value.u else "an error, which it would hide"))
            return _Dual(math.floor(value.v) if left == "⌊" else math.ceil(value.v))
        return value

    def function(self, node, name, kids, i, stop):
        word, low, high = name.text, None, None
        if node.kind == "script":
            low, high = node.kids[1:]
        if word in ("min", "max") and low is None and high is None:
            return self.least(node, word, kids, i)
        if word == "log" and low is None:
            self.fail(node, "\\log is read with base 10 by some and base e by others; write \\log_{10} or \\ln")
        if word not in _FUNCTIONS and word != "log" or low is not None and word != "log":
            self.fail(node, "this function is not computed; give answer= yourself")
        begin = i
        if i < len(kids) and (kids[i].cls == "open" or _is_fence(kids[i]) or _bare(kids[i]).text == "|"):
            value, i = self.factor(kids, i, stop)
            self.one_reading(node, kids[begin:i])
        else:
            value, i = self.product(kids[:formula_tree.argument_end(kids, i)], i, stop, only=True)
            if i < len(kids) and (kids[i].kind == "sym" and kids[i].text == "/" or self.starts(kids, i, stop) and _bare(kids[i]).kind != "name"):
                call, rest = formula_tree.latex(Node("row", [node, *kids[begin:i]])), "(...)" if kids[i].cls == "open" else formula_tree.latex(Node("row", kids[i:i + 2 if kids[i].text == "/" else i + 1]))
                self.fail(node, "%s %s can mean two things; write \\left(%s\\right) %s or put the whole argument in brackets" % (call, rest, call, rest))
        if value.u:
            self.fail(node, "its argument is a plain number, not %s" % formula_units.name(value.u))
        if high is not None and word in _INVERSE and [k.text for k in high.kids] == ["−", "1"]:
            word, high = _INVERSE[word], None
        f, slope = _FUNCTIONS["ln" if word == "log" else word]
        try:
            at = float(value.v)
            result = value.chain(f(at), slope(at) if value.d else 0.0)
        except (ValueError, OverflowError, ZeroDivisionError):
            self.fail(node, "not defined at %.6g" % value.v)
        if word == "log":
            base = self.row(low)
            if base.v <= 0 or base.v == 1 or base.d:
                self.fail(node, "the base of a logarithm is a positive number other than 1, without an error")
            short = {2: math.log2, 10: math.log10}.get(base.v)                            # log_10 1000 は 3 ちょうど
            result = result.chain(short(at) if short else result.v / math.log(base.v), 1 / math.log(base.v))
        return (self.raised(result, self.row(high), node) if high is not None else result), i

    def one_reading(self, node, argument):
        """``\\sin(x)^2`` is (sin x)^2 for some and sin(x^2) for others: no value, but the two ways to write what is meant."""
        last, f = argument[-1], formula_tree.latex(node)
        if last.kind == "sym" and last.text in "%!":
            self.fail(node, "%s after the bracket can belong to the function or to its argument; add brackets" % last.text)
        if last.kind != "script" or last.kids[2] is None:
            return
        inside, high = formula_tree.latex(Node("row", [*argument[:-1], last.kids[0]])), formula_tree.latex(last.kids[2])
        single = [k for k in (last.kids[0].kids[0].kids if len(argument) == 1 else argument[1:-1]) if k.kind != "space"]
        plain = formula_tree.latex(single[0]) if len(single) == 1 and single[0].kind in ("sym", "num", "text") and _bare(argument[0]).text != "|" else inside
        power = f + "^{%s}%s" % (high, inside) if node.kind == "name" and node.text != "exp" and high.isdigit() else "\\left(%s%s\\right)^{%s}" % (f, inside, high)
        self.fail(node, "%s%s^{%s} can mean two things; write %s or %s\\left(%s^{%s}\\right)" % (f, inside, high, power, f, plain, high))

    def least(self, node, word, kids, i):
        if i < len(kids) and kids[i].kind == "fence" and kids[i].opt[0] in ("(", "{"):
            inside, i = formula_tree.joined_numbers(kids[i].kids[0].kids), i + 1
            values, j = [], 0
        elif i < len(kids) and kids[i].cls == "open":
            inside, values, j = kids, [], i + 1
        else:
            self.fail(node, "write \\%s(a, b)" % word)
        while True:
            value, j = self.sum(inside, j, None)
            values.append(value)
            if value.u != values[0].u:
                self.fail(node, "it compares %s and %s" % (formula_units.name(values[0].u), formula_units.name(value.u)))
            if j < len(inside) and inside[j].text == ",":
                j += 1
                continue
            break
        if inside is kids:
            if j >= len(kids) or kids[j].cls != "close" or kids[j].kind != "sym":
                self.fail(node, "write \\%s(a, b)" % word)
            i = j + 1
        elif j < len(inside):
            self.fail(inside[j], "it does not fit here")
        best = (min if word == "min" else max)(values, key=lambda x: x.v)
        near = [v for v in values if v is best or abs(v.v - best.v) <= self.spread(v.join(best, 0, 1, -1, v.u))]
        widest = max(near, key=self.spread)                                               # 並んでいる候補のうち、いちばん大きい誤差
        if len(near) > 1 and self.spread(widest):
            self.corner("\\" + word)
        return _Dual(best.v, widest.d, best.u), i

    def power(self, base, node):
        low, high = node.kids[1:]
        if low is not None:
            self.fail(node, "there is no symbol with this subscript among the values")
        if [k.text for k in high.kids] == ["∘"]:
            return base.chain(math.radians(base.v), math.pi / 180)
        return self.raised(base, self.row(high), node)

    def raised(self, a, b, node):
        if b.u or a.u and b.d:
            self.fail(node, "an exponent is a plain number%s" % (", not " + formula_units.name(b.u) if b.u else " without an error when the base has a unit"))
        try:
            whole = isinstance(a.v, Fraction) and isinstance(b.v, Fraction) and b.v.denominator == 1 and \
                abs(b.v) * max(abs(a.v.numerator).bit_length(), a.v.denominator.bit_length()) <= 1000
            v = a.v ** int(b.v) if whole else math.pow(a.v, b.v)
        except (ValueError, OverflowError, ZeroDivisionError):
            self.fail(node, "%.6g to the power %.6g is not a real number that can be written" % (a.v, b.v))
        if b.d and a.v <= 0:
            self.fail(node, "the error of the exponent cannot be carried over for a base that is not positive")
        try:
            by_a = 0.0 if b.v == 0 or not a.d else b.v * math.pow(a.v, b.v - 1)
        except (ValueError, OverflowError, ZeroDivisionError):
            self.fail(node, "its slope at %.6g is not finite, so the error cannot be carried over" % a.v)
        return a.join(b, v, by_a, v * math.log(a.v) if b.d else 0.0, formula_units.times({}, a.u, float(b.v)))

    def atom(self, k):
        given = self.find(k)
        if given is not None:
            return given
        if k.kind == "num":
            return _Dual(Fraction(k.text))
        if k.kind == "sym" and k.text == "π":
            return _Dual(math.pi)
        if k.kind == "row":
            return self.row(k)
        if k.kind == "frac" and k.text != "binom":
            return self.divide(self.row(k.kids[0]), self.row(k.kids[1]), k)
        if k.kind == "root":
            value, index = self.row(k.kids[0]), _Dual(2) if k.kids[1] is None else self.row(k.kids[1])
            if index.v <= 0 or index.v != int(index.v) or index.d:
                self.fail(k, "the index of a root is a whole number from 1")
            odd = index.v % 2 == 1 and value.v < 0                                          # 奇数乗根は負の数にもある
            if value.v < 0 and not odd:
                self.fail(k, "the root of a negative number")
            if value.v == 0 and any(value.d.values()) and index.v > 1:
                self.fail(k, "the slope of a root at 0 is not finite, so the error cannot be carried over")
            root = math.sqrt(abs(value.v)) if index.v == 2 else float(abs(value.v)) ** (1 / float(index.v))
            return value.chain(-root if odd else root, root / float(index.v * abs(value.v)) if value.v else 0.0, formula_units.times({}, value.u, 1 / float(index.v)))
        if k.kind == "fence" and k.text != "binom" and _BRACKETS.get(k.opt[0]) == k.opt[1]:
            return self.bracket(self.row(k.kids[0]), k.opt[0], k)
        if k.kind == "script":
            base = k.kids[0]
            if base.kind == "big":
                self.fail(k, "sums, products and integrals are not computed; give answer= yourself")
            if k.kids[1] is None and base.kind == "sym" and base.text == "e" and self.find(base) is None:       # e^x の e
                return self.raised(_Dual(math.e), self.row(k.kids[2]), k)
            if k.kids[1] is not None:                                                     # f_x^2 の f_x
                inner = self.find(Node("script", [base, k.kids[1], None], cls=k.cls))
                if inner is None:
                    self.fail(k, "there is no value for this symbol with its subscript")
                return inner if k.kids[2] is None else self.power(inner, Node("script", [base, None, k.kids[2]], cls=k.cls))
            if base.kind == "row" and len(inside := formula_tree.joined_numbers(base.kids)) > 1 and formula_tree.argument_end(inside, 0) != len(inside) or \
                    base.kind == "row" and len(inside) > 1 and inside[0].cls != "open" and _bare(inside[0]).text != "|":
                self.fail(k, "the braces are not drawn, so the exponent seems to belong to the last sign only; write \\left(%s\\right)^{%s}" % (
                    formula_tree.latex(base), formula_tree.latex(k.kids[2])))
            return self.power(self.atom(base), k)
        if k.kind in ("sym", "text", "accent"):
            self.fail(k, "it is not among the values" + (". e is taken as 2.718... only as e^x; otherwise give its value" if k.text == "e" else ""))
        self.fail(k, "this is not computed; give answer= yourself")


# --------------------------------------------------------------------------- #
# The formula with its values
# --------------------------------------------------------------------------- #
def _finite(value, what):
    import numbers
    if isinstance(value, bool) or not isinstance(value, numbers.Real) and not (hasattr(value, "ndim") and value.ndim == 0):
        raise FormulaError("%s is one number, not %s" % (what, type(value).__name__))
    value = value.item() if hasattr(value, "item") else value
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise FormulaError("%s is one number, not %s" % (what, type(value).__name__))
    try:
        value = value if isinstance(value, int) and abs(value) < 10 ** 300 else float(value)
    except OverflowError:
        value = math.inf
    if not math.isfinite(value):
        raise FormulaError("%s is %s, not a finite number" % (what, value))
    return value


def _error(value, what):
    if value is None:
        return None
    value = float(_finite(value, "the error of " + what))
    if value < 0:
        raise FormulaError("the error of %s is negative" % what)
    return value or None                                                                  # 0 は「誤差は無い」


def symbol_of(key, spec):
    """One entry of the values in its full form: ``{"value", "error", "unit", "name", "from"}``."""
    if isinstance(spec, dict):
        strange = [k for k in spec if k not in _FIELDS]
        if strange:
            raise FormulaError("the value of %s has no field %r%s" % (key, strange[0], formula_tree.close_names(str(strange[0]), _FIELDS, "")))
        if "value" not in spec:
            raise FormulaError("the value of %s is missing: write {\"value\": 12.3, \"unit\": \"mm\"}" % key)
    elif isinstance(spec, (tuple, list)):
        if len(spec) != 2:
            raise FormulaError("the value of %s is a number, (value, error) or a dict" % key)
        spec = {"value": spec[0], "error": spec[1]}
    else:
        spec = {"value": spec}
    source = spec.get("from") or {}
    if not isinstance(source, dict):
        source = {"op": str(source)}
    return {"value": _finite(spec["value"], "the value of %s" % key), "error": _error(spec.get("error"), str(key)), "unit": str(spec.get("unit") or "").strip(),
            "name": str(spec.get("name") or ""), "from": {str(k): v if isinstance(v, (int, float)) else str(v) for k, v in source.items() if v is not None}}


class Filled:
    """The three steps of one formula.

    tree, filled: the formula and the formula with its numbers, as trees. ``owner`` says which node stands for which symbol
    (``id(node)`` -> key) in both; a window uses it to select a symbol and to mark a number that changed.
    """

    def __init__(self, source, values, unit="", name="", digits=4, answer=None, units=True, again=False):
        if not isinstance(values, dict):
            raise FormulaError("the values are a dict: {\"A\": 812.4, \"P\": (103.7, 0.3)}")
        if len(values) > MAX_SYMBOLS:
            raise FormulaError("more than %d values" % MAX_SYMBOLS)
        if isinstance(digits, bool) or int(digits) != digits or not 1 <= digits <= 15:
            raise FormulaError("digits is a whole number from 1 to 15, not %r" % (digits,))
        self.digits, self.units, self.unit, self.name, self.notes = int(digits), bool(units), str(unit or "").strip(), str(name or ""), []
        unit_latex(self.unit)
        source, self.below = formula_tree._split_lines(formula_tree.again(source) if again else formula_tree.parse(source))      # 式の下の字の行(成り立つ条件)は計算に入れず、答えの下に残す
        self.formula = formula_tree.latex(source)
        self.tree = formula_tree.again(self.formula)
        self.symbols, self._keys, self.owner = {}, {}, {}
        for key, spec in values.items():
            self._add(key, spec)
        self.equal = self._relation()
        self.left = [] if self.equal is None else self.tree.kids[:self.equal]
        self.right = Node("row", self.tree.kids if self.equal is None else self.tree.kids[self.equal + 1:])
        self._measured = any(formula_units.size(v["unit"])[1] for v in self.symbols.values())     # 長さなどの単位が 1 つでもあるか
        self._probe = None
        self._used = set()
        self._rounded = False
        self.filled = None
        used = {found[0] for found in map(self._match, self.right.walk()) if found}
        for key in self.symbols:
            if key not in used:
                there = [formula_tree.latex(n) for n in self.right.walk() if n.kind in ("sym", "script", "text", "accent")]
                near = difflib.get_close_matches(key, there, 1, 0.5)
                raise FormulaError("%s is not in the formula%s%s" % (key, " to the right of the =" if self.left else "", ", did you mean %s?" % near[0] if near else ""))
        self._answer(answer)
        self.filled = self._fill(self.right)
        if self.computed:
            self._read_again()

    def _add(self, key, spec):
        row = formula_tree.parse(key)
        k = row.kids[0] if len(row.kids) == 1 else None
        if k is None or k.kind not in ("sym", "script", "text", "accent") or k.cls != "ord":
            raise FormulaError("%r is not one symbol; write a name of several letters as \\mathrm{...}" % (key,))
        if k.kind == "script" and k.kids[2] is not None and any(n.text != "′" for n in k.kids[2].kids):
            raise FormulaError("%r has an exponent; give the value of the symbol alone" % (key,))
        clean = formula_tree.latex(row)
        if clean in self.symbols:
            raise FormulaError("%s is given twice" % clean)
        self.symbols[clean] = symbol_of(clean, spec)
        unit_latex(self.symbols[clean]["unit"])
        self._keys[k.key()] = clean

    def _relation(self):
        at = [i for i, k in enumerate(self.tree.kids) if k.cls == "rel" and k.kind == "sym"]
        if not at:
            return None
        if len(at) > 1 or self.tree.kids[at[0]].text != "=":
            raise FormulaError("values go into one formula of the form C = ... with one = ; found %s" % " ".join(formula_tree.latex(self.tree.kids[i]) for i in at))
        if at[0] in (0, len(self.tree.kids) - 1):
            raise FormulaError("one side of the = is empty")
        return at[0]

    # -- which node is which symbol ------------------------------------------ #
    def _match(self, node):
        """``(key, exponent)`` when *node* is one of the symbols, perhaps with an exponent; else ``None``."""
        key = self._keys.get(node.key())
        if key is not None:
            return key, None
        if node.kind == "script" and node.kids[2] is not None:
            base, low, high = node.kids
            key = self._keys.get(base.key() if low is None else Node("script", [base, low, None], cls=node.cls).key())
            if key is not None:
                return key, high
        return None

    # -- the formula with its numbers ---------------------------------------- #
    def _number(self, key):
        """The value as nodes, and whether it is a bare number and negative."""
        s = self.symbols[key]
        shown = number(s["value"], self.digits)
        self._rounded = self._rounded or shown.rounded
        kids = formula_tree.parse(shown.latex).kids
        self.owner.update((id(n), key) for k in kids for n in k.walk())
        unit = s["unit"] if self.units or s["unit"] in _SCALE else ""                       # 度と % は落とすと値が変わる
        if unit in _DEGREES:
            kids = kids[:-1] + [Node("script", [kids[-1], None, Node("row", [Node("sym", text="∘", cls="bin")])])] if not shown.compound else \
                [Node("sym", text="(", cls="open"), *kids, Node("script", [Node("sym", text=")", cls="close"), None, Node("row", [Node("sym", text="∘", cls="bin")])], cls="close")]
        elif unit:
            text = unit_latex(unit) if self._probe is None or unit == "%" else self._probe.setdefault(unit, "\\mathrm{unit%s}" % "abcdefghijklmnopqrstuvwxyz"[len(self._probe) % 26] * (1 + len(self._probe) // 26))
            kids = kids + ([] if unit == "%" else [Node("space", opt=formula_tree.SPACES[","])]) + formula_tree.parse(text).kids
        return kids, not unit and not shown.compound, shown.negative, unit in _DEGREES

    def _argument(self, kids, at):
        """The factors after sin and the like at *at*, when there are several without a bracket and a value goes into one of them."""
        k = kids[at].kids[0] if kids[at].kind == "script" else kids[at]
        if k.kind != "name" or k.text not in _FUNCTIONS and k.text != "log":
            return []
        run = kids[at + 1:formula_tree.argument_end(kids, at + 1)]
        begin = next((_bare(n) for n in run if n.kind != "space"), None)
        if begin is None or begin.kind in ("name", "fence") or begin.cls == "open" or begin.text == "|":
            return []
        several = sum(n.kind != "space" for n in run) > 1
        return run if several and any(self._match(n) for part in run for n in part.walk()) else []

    def _fill(self, node):
        if node.kind != "row":
            found = self._match(node)
            if found is not None:                                                         # 並びの外(添字の元など)
                return self._fill(Node("row", [node]))
            kids = [None if k is None else [self._fill(c) for c in k] if isinstance(k, list) else self._fill(k) for k in node.kids]
            return Node(node.kind, kids, node.text, node.cls, node.opt)
        out, last, was_value, bars = [], None, False, 0  # bars: まだ閉じていない | の数
                                            # last: 直前の、空きでない元の要素
        try:
            nodes = formula_tree.opened(node.kids)
        except FormulaError:                                                              # 計算しない式(answer=)は、書いてあるまま
            nodes = node.kids
        solid = [k for k in nodes if k.kind not in ("space", "style")]
        opening = False                                                                   # last は、開く側の | か
        inside = 0                                                                        # sin 2θ の 2θ のうち、もう書いた数
        for at, k in enumerate(nodes):
            if inside:
                inside -= 1
                continue
            if k.kind in ("space", "style"):
                out.append(self._fill(k))
                continue
            bar = _bare(k).kind == "sym" and _bare(k).text == "|"
            ends = last is not None and not (last.cls in ("bin", "rel", "open", "punct", "op") or last.kind == "sym" and last.text == "/" or opening)
            closes = bar and bars > 0 and ends
            bars += 0 if not bar else -1 if closes else 1
            begins = not (k.cls in ("bin", "rel", "close", "punct") or k.kind == "sym" and k.text in "/%!" or closes)
            found = self._match(k)
            mixed = k.kind == "frac" and last is not None and last.kind == "num" and any(self._match(n) for n in k.walk())    # 2 a/b が 2 3/4 に見える
            if begins and ends and (found or was_value or mixed):
                out.append(Node("sym", text="×", cls="bin"))
            if found is None:
                out.append(self._fill(k))
            else:
                key, high = found
                self._used.add(key)
                self.owner.update((id(n), key) for part in (k.kids[:2] if high is not None and k.kids[1] is not None else k.kids[:1] if high is not None else [k])
                                  for n in part.walk())                                    # 記号の式の側の字
                kids, bare, negative, degree = self._number(key)
                following = next(iter(solid[solid.index(k) + 1:]), None)                       # Node は同じ物かで比べる
                close = high is not None or following is not None and following.kind == "sym" and following.text == "!"
                wrap = close and not (bare and not negative) or negative and last is not None and last.cls not in ("rel", "open", "punct") and not opening or \
                    not bare and not degree and last is not None and (last.cls == "op" or last.kind == "sym" and last.text == "/")
                if wrap:
                    kids = [Node("sym", text="(", cls="open"), *kids, Node("sym", text=")", cls="close")]
                if high is not None:
                    kids[-1] = Node("script", [kids[-1], None, self._fill(high)], cls=kids[-1].cls)
                out += kids
            last, was_value, opening = k, found is not None, bar and not closes
            run = self._argument(nodes, at) if found is None else []
            if run:                                                                       # sin 2θ -> sin (2 × 30°)。括弧が無いと別の式に読める
                out += [Node("sym", text="(", cls="open"), *self._fill(Node("row", run)).kids, Node("sym", text=")", cls="close")]
                inside, last, was_value = len(run), run[-1], True
        return Node("row", out)

    # -- the answer ----------------------------------------------------------- #
    def _find(self, node):
        key = self._keys.get(node.key())
        if key is None:
            return None
        s = self.symbols[key]
        scale, dims = formula_units.size(s["unit"])
        return _Dual(s["value"] * scale if scale != 1 else s["value"], {key: scale} if s["error"] else None, dims)

    def _hidden(self, node, value=lambda s: s["value"]):
        """The symbol as it is written: its unit counts only when it is shown."""
        key = self._keys.get(node.key())
        if key is None:
            return None
        s = self.symbols[key]
        scale, dims = formula_units.size(s["unit"] if self.units or s["unit"] in _SCALE else "")
        return _Dual(value(s) * scale if scale != 1 else value(s), None, dims)

    def _read_again(self):
        """Read the formula with its numbers once more, as a reader does, and compute it: it must give what the formula gives with the same (rounded) numbers."""
        for digits in (self.digits, 15):
            keep, self.digits, owner, rounded, self._probe = self.digits, digits, dict(self.owner), self._rounded, {}
            try:
                text = formula_tree.latex(self._fill(self.right))
                units = {formula_tree.parse(v).kids[0].key(): formula_units.size(k) for k, v in self._probe.items()}
                want = _Eval(lambda n: self._hidden(n, lambda s: self._written(s["value"], digits)), self.formula).row(self.right)
            except (FormulaError, OverflowError):                                        # 丸めた数では計算できない(0 で割るなど)
                continue
            finally:
                self.digits, self.owner, self._rounded, self._probe = keep, owner, rounded, None
            try:
                got = _Eval(lambda n: _Dual(units[n.key()][0], None, units[n.key()][1]) if n.key() in units else None, text).row(formula_tree.again(text))
            except (FormulaError, OverflowError):
                got = None
            if got is None or got.u != want.u or abs(got.v - want.v) > 1e-9 * max(abs(got.v), abs(want.v)):
                raise FormulaError("the formula with the numbers in it would read differently from the formula itself: %s. Write more brackets" % self.substituted)
            return

    @staticmethod
    def _written(value, digits):
        shown = number(value, digits)
        got = _Eval(lambda n: None, "").row(formula_tree.parse(shown.latex))
        return got.v

    def _scaled(self, row, top=False):
        """Does a factor 100 multiply the formula? A 100 below a fraction line or after / does not, nor one that is a whole numerator or a term in brackets."""
        kids, below = formula_tree.joined_numbers(row.kids), 0                            # below: 「/ (」で始まった括弧の深さ
        for i, k in enumerate(kids):
            before, after = kids[i - 1] if i else None, kids[i + 1] if i + 1 < len(kids) else None
            under = before is not None and before.text in ("/", "÷")
            if below or under and k.cls == "open":
                below += (_bare(k).cls == "open") - (_bare(k).cls == "close" and _bare(k).text != "!")
                continue
            if under:
                continue
            ten = k.kind == "script" and k.kids[0].text == "10" and k.kids[2] is not None and [n.text for n in k.kids[2].kids] == ["2"]
            if (ten or k.kind == "num" and float(k.text) == 100) and (after is None or after.text != "%"):
                opened, closed = before is not None and before.cls == "open", after is not None and _bare(after).cls == "close"
                alone = (before is None or opened or before.text in ("+", "−")) and (after is None or closed or after.text in ("+", "−"))
                if not alone or opened and closed or top and not opened and not closed:
                    return True
            base = _bare(k)
            if base.kind == "row" and self._scaled(base, top) or base.kind in ("frac", "fence") and self._scaled(base.kids[0]):
                return True
        return False

    def _hundred(self):
        """``unit="%"`` with a factor 100 in the formula would count twice. A symbol that holds 100 may be a measured number: only a note."""
        if self._scaled(self.right, True):
            raise FormulaError("the formula has the factor 100 and the unit is %, which is 1/100 itself: leave out the 100, or write 100\\%")
        for key, s in self.symbols.items():
            if s["value"] == 100 and not s["unit"]:
                self.notes.append("%s is 100 and the unit of the answer is %%: if it stands for the factor 100, leave it out" % key)

    def _answer(self, answer):
        given = None if answer is None else symbol_of("the answer", answer)
        if given and given["unit"]:
            raise FormulaError("the unit of the answer is given with unit=")
        if self.unit == "%" and given is None:
            self._hundred()
        carried, self.computed = False, False
        try:
            reader = _Eval(self._find, self.formula, {k: s["error"] for k, s in self.symbols.items() if s["error"]})
            out = reader.row(self.right)
            if self._measured and out.u and not self.unit:
                self.unit = formula_units.of_answer(out.u, [v["unit"] for v in self.symbols.values()])
                self.notes.append("the unit of the answer follows from the units of the values")
            try:
                size, dims = formula_units.size(self.unit)
            except FormulaError:
                if self._measured:
                    raise
                size, dims = 1.0, {"?": 1}                                               # 数だけの計算なら、書くだけの単位は何でもよい
            if self._measured and dims != out.u:
                raise FormulaError("the formula gives %s with the units of the values, not %s" % (formula_units.name(out.u), self.unit or "a plain number"))
            scale = 1 / size if self._measured or not dims else 1.0
            value = _float(out.v * scale if scale != 1 else out.v)
            error = reader.spread(out) * scale if out.d else None
            if not math.isfinite(value) or error is not None and not math.isfinite(error):
                raise FormulaError("the answer is not a finite number")
            self.notes += reader.notes
            if error == 0:
                self.notes.append("the values have errors, but to first order they cancel or vanish here; that does not make the answer exact")
            error, carried, self.computed = error or None, bool(error), True
        except FormulaError as exc:
            if given is None:
                raise
            value = error = None
            self.notes.append("the answer was given; the formula was not computed (%s)" % exc)
        except OverflowError:
            raise FormulaError("the answer is too large") from None
        if self.computed and not self.units:                                              # 単位を書かない式は、数だけで同じ答えになる時だけ
            try:
                alone = _float(_Eval(self._hidden, self.formula).row(self.right).v) * (1.0 if dims else scale)
            except (FormulaError, OverflowError):
                alone = math.nan
            if not abs(alone - value) <= 1e-9 * max(abs(alone), abs(value)):
                self.units = True
                self.notes.append("the units are shown: without them the numbers would not give the answer")
        if given is not None:
            if value is not None and abs(value - given["value"]) > 1e-6 * max(abs(value), abs(given["value"])):
                self.notes.append("the formula gives %s with these values; the answer that is shown was given" % number(value, max(6, self.digits)).plain)
            value, error, carried = given["value"], given["error"], False
        self.value, self.error = value, error
        shown = number(value, self.digits, error)
        self.sign = "=" if error or not shown.rounded else "\\approx"
        text, plain = shown.latex, shown.plain
        if self.unit:
            if error and not text.startswith("("):
                text, plain = "(%s)" % text, "(%s)" % plain
            if self.unit in _DEGREES:
                text, plain = ("%s^{\\circ}" if not shown.compound or error else "(%s)^{\\circ}") % text, plain + "°"
            else:
                text += ("\\%" if self.unit == "%" else " \\, " + unit_latex(self.unit))
                plain += ("" if self.unit == "%" else " ") + unit_plain(self.unit)
        self.answer, self.plain = formula_tree.latex(formula_tree.parse(text)), plain
        if shown.rounded or any(number(v["value"], self.digits).rounded for v in self.symbols.values()):
            self.notes.append("the answer comes from the values before rounding; the numbers that are shown are rounded")
        if carried:
            self.notes.append("the error of the answer is carried over to first order, with the symbols taken as independent")

    # -- out ------------------------------------------------------------------ #
    @property
    def below_text(self):
        """The lines below the formula as one plain sentence in a list; empty when there are none."""
        said = " ".join(n.text for row in self.below for n in row.kids)
        return [said] if said else []

    @property
    def substituted(self):
        return formula_tree.latex(self.filled)

    def lines(self):
        """The formula, the formula with its values, and the answer; each can stand alone."""
        right = formula_tree.latex(self.right)
        left = formula_tree.latex(Node("row", self.left)) if self.left else right
        return ["%s = %s" % (left, right) if self.left else right, "%s = %s" % (left, self.substituted), "%s %s %s" % (left, self.sign, self.answer)]

    def aligned(self):
        """The three steps below each other, aligned at the =."""
        right = formula_tree.latex(self.right)
        if self.left:
            rows = [formula_tree.latex(Node("row", self.left)) + " & = " + right, "& = " + self.substituted]
        else:
            rows = [right + " & = " + self.substituted]
        text = "\\begin{aligned} %s \\end{aligned}" % " \\\\ ".join([*rows, "& %s %s" % (self.sign, self.answer)])
        text = r"\begin{gathered} %s \end{gathered}" % r" \\ ".join([text, *map(formula_tree.latex, self.below)]) if self.below else text
        return formula_tree.latex(formula_tree.again(text))

    def table(self):
        """Symbol, name, value (with its error) and unit of every symbol, as characters; the key is LaTeX."""
        out = []
        for key, s in self.symbols.items():
            out.append({"symbol": key, "name": s["name"], "value": number(s["value"], self.digits, s["error"]).plain, "unit": unit_plain(s["unit"]), "from": s["from"]})
        return out
