# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The size of a unit and what it measures, for the values that go into a formula.

``size("nm") -> (1e-9, {"m": 1})``。次元は基本単位の指数の表。角(rad deg mrad …)と割合(% ppm)は数そのものなので空の表。
画素(px)・階調(DN)・ビットは、長さや数と黙って混ざらないように、それ自身を基本単位にする。知らない単位は断る。
"""
from __future__ import annotations

import difflib
import math
import re

from formula_tree import FormulaError

_PREFIX = {"Y": 24, "Z": 21, "E": 18, "P": 15, "T": 12, "G": 9, "M": 6, "k": 3, "h": 2, "da": 1, "d": -1, "c": -2, "m": -3, "µ": -6, "u": -6, "n": -9, "p": -12, "f": -15,
           "a": -18, "z": -21, "y": -24}
_J = {"kg": 1, "m": 2, "s": -2}


def _of(size, **dims):
    return size, dims


#: SI の接頭辞が付く単位
_SI = {
    "m": _of(1.0, m=1), "g": _of(1e-3, kg=1), "s": _of(1.0, s=1), "A": _of(1.0, A=1), "K": _of(1.0, K=1), "mol": _of(1.0, mol=1), "cd": _of(1.0, cd=1),
    "rad": _of(1.0), "sr": _of(1.0), "Hz": _of(1.0, s=-1), "N": _of(1.0, kg=1, m=1, s=-2), "Pa": _of(1.0, kg=1, m=-1, s=-2), "J": (1.0, _J), "W": _of(1.0, kg=1, m=2, s=-3),
    "C": _of(1.0, A=1, s=1), "V": _of(1.0, kg=1, m=2, s=-3, A=-1), "F": _of(1.0, kg=-1, m=-2, s=4, A=2), "Ω": _of(1.0, kg=1, m=2, s=-3, A=-2),
    "S": _of(1.0, kg=-1, m=-2, s=3, A=2), "Wb": _of(1.0, kg=1, m=2, s=-2, A=-1), "T": _of(1.0, kg=1, s=-2, A=-1), "H": _of(1.0, kg=1, m=2, s=-2, A=-2),
    "lm": _of(1.0, cd=1), "lx": _of(1.0, cd=1, m=-2), "Bq": _of(1.0, s=-1), "Gy": _of(1.0, m=2, s=-2), "Sv": _of(1.0, m=2, s=-2),
    "eV": (1.602176634e-19, _J), "L": _of(1e-3, m=3), "l": _of(1e-3, m=3), "bar": _of(1e5, kg=1, m=-1, s=-2), "px": _of(1.0, px=1), "bit": _of(1.0, bit=1), "B": _of(8.0, bit=1),
}
_TURN = 2 * math.pi
#: 接頭辞の付かない単位
_PLAIN = {
    "deg": _of(math.pi / 180), "degree": _of(math.pi / 180), "degrees": _of(math.pi / 180), "°": _of(math.pi / 180), "arcmin": _of(math.pi / 10800), "arcsec": _of(math.pi / 648000),
    "turn": _of(_TURN), "%": _of(1e-2), "ppm": _of(1e-6), "ppb": _of(1e-9), "dB": _of(1.0), "lp": _of(1.0), "cycle": _of(1.0), "cycles": _of(1.0), "count": _of(1.0), "counts": _of(1.0),
    "min": _of(60.0, s=1), "h": _of(3600.0, s=1), "d": _of(86400.0, s=1), "rpm": _of(1 / 60, s=-1), "in": _of(0.0254, m=1), "inch": _of(0.0254, m=1), "ft": _of(0.3048, m=1),
    "Å": _of(1e-10, m=1), "t": _of(1e3, kg=1), "atm": _of(101325.0, kg=1, m=-1, s=-2), "ohm": _SI["Ω"], "pixel": _SI["px"], "pixels": _SI["px"], "DN": _of(1.0, DN=1),
    "radian": _of(1.0), "radians": _of(1.0), "frame": _of(1.0, frame=1), "frames": _of(1.0, frame=1),
}


def _word(word):
    word = word.replace("μ", "µ")
    if word in _PLAIN:
        return _PLAIN[word]
    if word in _SI:
        return _SI[word]
    for cut in (2, 1):
        if word[:cut] in _PREFIX and word[cut:] in _SI:
            size, dims = _SI[word[cut:]]
            return size * 10.0 ** _PREFIX[word[:cut]] if _PREFIX[word[:cut]] >= 0 else size / 10.0 ** -_PREFIX[word[:cut]], dims
    near = difflib.get_close_matches(word, [*_PLAIN, *_SI, "mm", "um", "nm", "mrad", "ms"], 1, 0.6)
    raise FormulaError("the unit %r is not known, so it cannot be converted%s; leave the units away to compute with the numbers alone" % (word, ", did you mean %r?" % near[0] if near else ""))


def times(a, b, power=1):
    """The dimensions of ``a * b**power``."""
    out = {k: a.get(k, 0) + power * b.get(k, 0) for k in {**a, **b}}
    return {k: round(v, 12) for k, v in out.items() if abs(v) > 1e-12}


def size(unit):
    """``(size in base units, dimensions)`` of ``"N*m"``, ``"µm^2"``, ``"W/(m*K)"``; ``""`` is the plain number 1."""
    from formula_fill import _DOWN, _UNIT, unit_latex
    unit = str(unit).strip()
    unit_latex(unit)                                                                       # 書けない単位はここで断る
    if re.search(r"(°|deg)\s*[CF]\b", unit):
        raise FormulaError("a temperature in °C or °F has another zero; give it in K")
    tokens, at = [], 0
    while at < len(unit):
        m = _UNIT.match(unit, at)
        tokens.append((m.lastgroup, m.group().strip()))
        at = m.end()

    def product(i):
        total, dims, slash, over = 1.0, {}, False, False
        while i < len(tokens) and tokens[i][0] != "close":
            what, text = tokens[i]
            if what == "sign":
                over = text == "/"
                if slash and not over:
                    raise FormulaError("the unit %r can mean two things; put the units below the / in brackets" % unit)
                slash, i = slash or over, i + 1
                continue
            if slash and not over:
                raise FormulaError("the unit %r can mean two things; put the units below the / in brackets" % unit)
            if what == "open":
                s, d, i = product(i + 1)
            else:
                s, d = (1.0, {}) if what == "one" else _word(text)
            i += 1
            if i < len(tokens) and tokens[i][0] == "power":
                p = int("".join(_DOWN.get(c, c) for c in tokens[i][1] if c not in "^{} "))
                if abs(p) > 12:
                    raise FormulaError("the unit %r has a power above 12" % unit)
                s, d, i = s ** p, times({}, d, p), i + 1
            total, dims, over = total / s if over else total * s, times(dims, d, -1 if over else 1), False
        return total, dims, i

    total, dims, _ = product(0)
    return total, dims


def name(dims):
    """Dimensions as a unit for a message: ``{"kg": 1, "s": -2}`` is ``kg*s^-2``."""
    return "*".join(k + ("" if v == 1 else "^%g" % v) for k, v in dims.items()) or "a plain number"


def of_answer(dims, given):
    """A unit for *dims* made of the units that were given with the values (``mm`` stays ``mm``); base units for the rest."""
    base = {}
    for unit in given:
        try:
            _, d = size(unit)
        except FormulaError:
            continue
        if dims and d == dims:
            return unit
        for word in re.findall(r"[A-Za-zµμΩÅ]+", unit):
            _, d = _word(word)
            if len(d) == 1 and set(d.values()) == {1}:
                base.setdefault(next(iter(d)), word)
    if any(v != int(v) for v in dims.values()):
        raise FormulaError("the answer has the unit %s, which has no name; check the formula" % name(dims))
    return "*".join(base.get(k, k) + ("" if v == 1 else "^%d" % v) for k, v in dims.items())
