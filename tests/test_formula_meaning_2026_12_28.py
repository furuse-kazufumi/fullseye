# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""One formula, one meaning: LaTeX, the value, the formula with its numbers, MathML, Word and PowerPoint.

無作為に作った式を、製品とは別に書いた解析器で読み、計算・値を入れた式・MathML・Office の XML を読み戻した値と比べる。
どの読み手も同じ小さな語の列にしてから、同じ計算機で値にする。関数の引数の範囲は、XML では要素の入れ子からだけ取る。
"""
import math
import os
import random
import re
from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

import formula
import formula_tree
import fullseye_view_formula_model as window

COUNT = int(os.environ.get("FULLSEYE_FORMULA_COUNT", "2500"))
FUNCTIONS = {"sin": math.sin, "cos": math.cos, "exp": math.exp, "arctan": math.atan, "ln": math.log, "tanh": math.tanh}
VALUES = {"x": 0.7, "y": 1.3, "a": 2.5, "b": 0.4, "x_{1}": 1.7, "a_{2}": 0.9}


# -- the calculator: tokens are ("num", s) ("sym", s) ("op", c) ("sp",) ("^", tokens) ("group", tokens) ("frac", t, t) ("root", t) ("fn", name, power, tokens) --- #
def value(tokens):
    joined = []
    for t in tokens:                                                                      # 1 [空き] 000 は 1 つの数
        if t[0] == "num" and len(joined) > 1 and joined[-1] == ("sp",) and joined[-2][0] == "num" and len(t[1]) == 3:
            joined.pop()
            joined[-1] = ("num", joined[-1][1] + t[1])
        else:
            joined.append(t)
    toks, at = [t for t in joined if t != ("sp",)], 0

    def total(close):
        nonlocal at
        out, first = 0, True
        while True:
            sign = 1
            if at < len(toks) and toks[at] in (("op", "+"), ("op", "-")):
                sign = -1 if toks[at][1] == "-" else 1
                at += 1
            elif not first:
                break
            out, first = out + sign * product(), False
        assert (toks[at] if at < len(toks) else None) == (("op", close) if close else None), (toks, at)
        return out

    def product():
        nonlocal at
        out = factor()
        while at < len(toks) and not (toks[at][0] == "op" and toks[at][1] in "+-)|"):
            if toks[at] in (("op", "*"), ("op", "/")):
                at += 1
                out = out * factor() if toks[at - 1][1] == "*" else out / factor()
            else:
                out = out * factor()
        return out

    def factor():
        nonlocal at
        kind, *rest = toks[at]
        at += 1
        if kind == "num":
            out = Fraction(rest[0])
        elif kind == "sym":
            out = math.pi if rest[0] == "π" else VALUES[rest[0]]
        elif kind == "group":
            out = value(rest[0])
        elif kind == "frac":
            out = value(rest[0]) / value(rest[1])
        elif kind == "root":
            out = math.sqrt(value(rest[0]))
        elif kind == "fn":
            out = value(rest[2])
            if abs(out) > 1e5:                                                            # cos(10^{10} + y) の終わりの桁は、足す順で変わる
                raise OverflowError
            out = FUNCTIONS[rest[0]](out)
            out = out if rest[1] is None else out ** value(rest[1])
        elif kind == "op" and rest[0] in "(|":
            out = total(")" if rest[0] == "(" else "|")
            at += 1
            out = abs(out) if rest[0] == "|" else out
        elif (kind, *rest) == ("op", "-"):
            return -factor()
        else:
            raise AssertionError((toks, at))
        if at < len(toks) and toks[at][0] == "^":
            at += 1
            out = out ** value(toks[at - 1][1])
        return out
    return total(None)


# -- the readers ----------------------------------------------------------- #
def read_latex(source):
    """Written for this test from the rules of the notation; shares nothing with formula_tree."""
    words = re.findall(r"\\[A-Za-z]+|\\.|\d+(?:\.\d+)?|\S", source)
    at = 0

    def argument():
        nonlocal at
        at += 1
        if words[at - 1] == "{":
            return items("}")
        w = words[at - 1]
        if w.isdigit() and len(w) > 1:                                                    # x^23 は x^2 3
            at -= 1
            words[at:at + 1] = list(w)
            at += 1
            w = w[0]
        return [atom(w)]

    def atom(w):
        if w[0].isdigit():
            return ("num", w)
        if w == "\\pi":
            return ("sym", "π")
        if w.isalpha():
            return ("sym", w)
        return ("op", {"\\times": "*", "\\cdot": "*", "\\left": "", "\\right": ""}.get(w, w))

    def one():
        nonlocal at
        w = words[at]
        at += 1
        if w == "{":
            return ("group", items("}"))
        if w == "\\,":
            return ("sp",)
        if w == "\\frac":
            return ("frac", argument(), argument())
        if w == "\\sqrt":
            return ("root", argument())
        if w[1:] in FUNCTIONS:
            power = None
            if words[at] == "^":
                at += 1
                power = argument()
            return ("fn", w[1:], power, scope())
        if w == "\\left":
            at += 1
            opened = words[at - 1]
            inside = items("\\right")
            at += 1
            return ("group", [("op", opened), *inside, ("op", ")" if opened == "(" else "|")])
        return atom(w)

    def with_marks():
        nonlocal at
        out = [one()]
        while at < len(words) and words[at] in "^_":
            at += 1
            mark, inside = words[at - 1], argument()
            if mark == "_":
                out[0] = ("sym", "%s_{%s}" % (out[0][1], inside[0][1]))
            else:
                out.append(("^", inside))
        return out

    def scope():
        """sin (...) ends with its bracket; sin 2x ends before the next sign, bracket or function."""
        nonlocal at
        if words[at] in ("(", "\\left"):
            if words[at] == "\\left":
                return [one()]
            begin, depth = at, 0
            while True:
                depth += (words[at] == "(") - (words[at] == ")")
                at += 1
                if depth == 0:
                    break
            return read_latex(" ".join(words[begin:at]))
        out = []
        while at < len(words) and words[at] not in ("+", "-", "/", "(", ")", "|", "}", "=", "\\left", "\\right", "\\times", "\\cdot") and (not out or words[at][1:] not in FUNCTIONS):
            nested = words[at][1:] in FUNCTIONS
            out += with_marks()
            if nested:
                break
        return out

    def items(stop):
        nonlocal at
        out = []
        while at < len(words) and words[at] != stop:
            out += with_marks()
        at += 1
        return out
    return items(None)


def leaf(text):
    text = text.strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return ("num", text)
    return ("sym", text) if text.isalpha() else ("op", {"−": "-", "×": "*", "⋅": "*"}.get(text, text))


def read_mathml(node):
    out, kids, i = [], list(node), 0
    while i < len(kids):
        k, tag = kids[i], kids[i].tag.split("}")[-1]
        i += 1
        name = k[0] if tag == "msup" else k
        name = name[0] if name.tag.endswith("mrow") and len(name) == 1 else name
        if (name.text or "") in FUNCTIONS and name.tag.endswith("mi"):
            while kids[i].tag.endswith("mspace"):
                i += 1
            assert kids[i].text == "\u2061" and kids[i + 1].tag.endswith("mrow")
            out.append(("fn", name.text, read_mathml(k[1]) if tag == "msup" else None, read_mathml(kids[i + 1])))
            i += 2
        elif tag in ("mn", "mi", "mo"):
            out.append(leaf(k.text))
        elif tag == "mspace":
            out.append(("sp",))
        elif tag == "mrow":
            out.append(("group", read_mathml(k)))
        elif tag == "mfrac":
            out.append(("frac", read_mathml(k[0]), read_mathml(k[1])))
        elif tag == "msqrt":
            out.append(("root", read_mathml(k)))
        elif tag == "msub":
            out.append(("sym", "%s_{%s}" % ("".join(k[0].itertext()), "".join(k[1].itertext()))))
        elif tag == "msubsup":
            out += [("sym", "%s_{%s}" % ("".join(k[0].itertext()), "".join(k[1].itertext()))), ("^", read_mathml(k[2]))]
        elif tag == "msup":
            base = read_mathml(k[0])
            out += [*(base if len(base) == 1 else [("group", base)]), ("^", read_mathml(k[1]))]
        else:
            raise AssertionError(tag)
    return out


def read_office(node):
    M, out = "{%s}" % formula_tree.OMML_NS, []
    for k in node:
        tag = k.tag.split("}")[-1]
        part = {c.tag.split("}")[-1]: c for c in k}
        if tag == "r":
            text = part["t"].text
            out.append(("sp",) if not text.strip() else leaf(text))
        elif tag == "f":
            out.append(("frac", read_office(part["num"]), read_office(part["den"])))
        elif tag == "rad":
            out.append(("root", read_office(part["e"])))
        elif tag == "d":
            left = part["dPr"].find(M + "begChr").get(M + "val")
            out.append(("group", [("op", left), *read_office(part["e"]), ("op", part["dPr"].find(M + "endChr").get(M + "val"))]))
        elif tag == "func":
            name = part["fName"][0]
            sup = name.tag == M + "sSup"
            out.append(("fn", "".join((name.find(M + "e") if sup else name).itertext()), read_office(name.find(M + "sup")) if sup else None, read_office(part["e"])))
        elif tag in ("sSup", "sSub", "sSubSup"):
            base = [("sym", "%s_{%s}" % ("".join(part["e"].itertext()), "".join(part["sub"].itertext())))] if "sub" in part else read_office(part["e"])
            out += base if len(base) == 1 else [("group", base)]
            out += [("^", read_office(part["sup"]))] if "sup" in part else []
        else:
            raise AssertionError(tag)
    return out


def office(source, slides):
    ns = 'xmlns:m="%s" xmlns:w="w" xmlns:a="a"' % formula_tree.OMML_NS
    return ET.fromstring("<m:oMath %s>%s</m:oMath>" % (ns, formula_tree.omml(formula_tree.parse(source), slides=slides)))


def readings(source):
    """name -> value, for everything that is written from *source*."""
    web = ET.fromstring(formula.formula_mathml(source))[0][0]
    return {"mathml": value(read_mathml(web)), "word": value(read_office(office(source, False))), "slides": value(read_office(office(source, True)))}


# -- the formulas ---------------------------------------------------------- #
def make(rng, depth):
    """A sum; brackets, signs of multiplication and braces are left out wherever the notation allows it."""
    def simple():
        return rng.choice(["x", "y", "a", "b", "x_1", "a_{2}", r"\pi ", str(rng.randint(2, 9)), "0.5", r"1\,000", r"12\,500"])

    def power(base):
        return base + rng.choice(["^2", "^{2}", "^3", "^{-1}", "^{1+1}", "^{x}", "^{2^2}"])

    def atom(d):
        kind = rng.random()
        if d <= 0 or kind < 0.45:
            s = simple()
            return power(s) if rng.random() < 0.25 else s
        if kind < 0.6:
            return r"\frac{%s}{%s}" % (make(rng, d - 1), make(rng, d - 1)) if rng.random() < 0.8 else r"\frac%d%d" % (rng.randint(1, 9), rng.randint(1, 9))
        if kind < 0.68:
            return r"\sqrt{%s}" % make(rng, d - 1)
        s = rng.choice(["(%s)", r"\left(%s\right)", "(%s)", r"\left|%s\right|"]) % make(rng, d - 1)
        return power(s) if rng.random() < 0.3 else s

    def function(d):
        name = "\\" + rng.choice(sorted(FUNCTIONS)) + rng.choice(["", "", "", "^2", "^{3}"])
        name = name.split("^")[0] if name.startswith("\\exp") else name
        kind = rng.random()
        if kind < 0.35:
            return name + rng.choice(["(%s)", r"\left(%s\right)"]) % make(rng, d - 1)
        if kind < 0.45:
            return name + r"\cos " + simple()
        return name + " " + " ".join([rng.choice(["2", "0.5", "x", r"\frac{x}{2}", r"1\,000"]), *rng.sample(["x", "y^2", "a_2", r"\pi", r"\frac{a}{b}", r"\sqrt{y}"], rng.randint(0, 2))])

    def term(d):
        out, last = "", ""
        for i in range(rng.randint(1, 3)):
            new = function(d) if d > 0 and rng.random() < 0.3 else atom(d)
            digit = new.lstrip("{")[0].isdigit() or new.startswith(r"\frac")
            sign = "" if i == 0 else rng.choice([r"\times ", r"\cdot "]) if digit or "\\" + "sin" and last == "f" and not new.startswith(tuple("\\" + f for f in FUNCTIONS)) else \
                rng.choice(["", " ", r"\times "])
            if i and rng.random() < 0.08:
                sign = "/"
                out += sign + new
                break
            out, last = out + sign + new, "f" if new.startswith(tuple("\\" + f for f in FUNCTIONS)) else "a"
        return out
    return rng.choice(["", "", "", "-"]) + rng.choice(["+", "-", " - "]).join(term(depth) for _ in range(rng.randint(1, 3)))


def close(a, b):
    return abs(float(a) - float(b)) <= 2.3e-10 * max(abs(float(a)), abs(float(b)))


def steady(tokens, want):
    """Does the value stay when every symbol moves by 1e-14 of itself? cos(10^{12} x) does not: its last digits are only rounding."""
    keep = dict(VALUES)
    try:
        VALUES.update({k: v * (1 + 1e-14 * (1 + i)) for i, (k, v) in enumerate(keep.items())})
        moved = value(tokens)
        VALUES.update({k: Fraction(str(v)) for k, v in keep.items()})                     # 12500 - tiny - 12500 も、丸めだけで変わる
        return max(abs(float(moved) - float(want)), abs(float(value(tokens)) - float(want))) <= 1e-11 * abs(float(want))
    finally:
        VALUES.update(keep)


def survey(count, seed):
    """``(compared, refused, wrong)`` over random formulas that have a finite real value."""
    rng, compared, refused, wrong = random.Random(seed), 0, [], []
    while compared + len(refused) < count:
        source = make(rng, rng.randint(0, 2))
        try:
            want = value(read_latex(source))
            if isinstance(want, complex) or not 1e-6 < abs(float(want)) < 1e12 or not steady(read_latex(source), want):
                continue
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):                 # 複素数や、定義の外
            continue
        used = {k: v for k, v in VALUES.items() if ("sym", k) in flat(read_latex(source))}
        seen = readings(source)
        try:
            got = formula.formula_values(source, used, digits=15)
            seen.update(value=got["value"], filled=value(read_latex(got["substituted"].split("=")[-1])))
        except formula.FormulaError as exc:
            refused.append((source, str(exc).splitlines()[0]))
        else:
            compared += 1
        bad = {k: float(v) if not isinstance(v, complex) else v for k, v in seen.items() if isinstance(v, complex) or not close(v, want)}
        if bad:
            wrong.append((source, float(want), bad))
    return compared, refused, wrong


def flat(tokens):
    for t in tokens:
        yield t if t[0] == "sym" else None
        for part in t[1:]:
            if isinstance(part, list):
                yield from flat(part)


def test_random_formulas_have_one_meaning():
    compared, refused, wrong = survey(COUNT, 20261228)
    assert not wrong, (len(wrong), wrong[:3])
    assert compared >= 0.8 * COUNT, (compared, refused[:5])


@pytest.mark.parametrize("source, want", [
    (r"\sin 2x", math.sin(1.4)), (r"\sin 2x \cos y", math.sin(1.4) * math.cos(1.3)), (r"\sin\cos 2x", math.sin(math.cos(1.4))),
    (r"2\ln 3 x^2 + 1", 2 * math.log(3 * 0.49) + 1), (r"\sin^2 2x", math.sin(1.4) ** 2), (r"\cos(x) y", math.cos(0.7) * 1.3), (r"\sin 1\,000 x", math.sin(700)),
    (r"1\,000^2", 1e6), ("1 000 x", 700)])
def test_known_meanings(source, want):
    seen = {**readings(source), "value": formula.formula_values(source, {k: v for k, v in VALUES.items() if ("sym", k) in flat(read_latex(source))})["value"]}
    if source != "1 000 x":                                                               # 空きの無い 1 000 は、描けば 1000
        assert value(read_latex(source)) == pytest.approx(want, rel=2.3e-10)
        assert len(seen) == 4 and [v for v in seen.values() if v != pytest.approx(want, rel=2.3e-10)] == [], seen
    assert seen["value"] == pytest.approx(want, rel=2.3e-10)


def calc(source, values=None, **more):
    return formula.formula_values(source, values or {}, **more)


@pytest.mark.parametrize("source, want", [
    (r"n=1\,000", 1000), (r"n=12\,345\,678", 12345678), (r"n=1\,234.5", 1234.5), (r"n=3.141\,592\,65", 3.14159265), ("n=1 000", 1000), ("n=1~000", 1000), (r"n=\max(1\,000, 2)", 1000),
    ("n=10000000000000001-10000000000000000", 1), ("n=10^{16}+1-10^{16}", 1), (r"n=\frac{10000000000000001}{3}-\frac{10000000000000000}{3}", 1 / 3), ("n=0.3-0.2-0.1", 0),
    (r"n=(10^8+1)^2-10^{16}-2\times 10^8", 1), (r"n=\left\lfloor\log_{10}1000\right\rfloor", 3)])
def test_exact_numbers(source, want):
    assert calc(source)["value"] == pytest.approx(want, rel=2.3e-10, abs=0)


def test_given_whole_numbers_are_exact():
    assert calc("d=a-b", {"a": 10000000000000001, "b": 10000000000000000})["value"] == 1


@pytest.mark.parametrize("source", [r"n=2\,30", r"n=1\,0000", r"n=2\quad 3", r"n=0\,123", r"n=1\,00^2"])
def test_numbers_beside_each_other_are_refused(source):
    with pytest.raises(formula.FormulaError, match="beside each other"):
        calc(source)


@pytest.mark.parametrize("source, want", [("5{-3}", 2), ("5{+3}", 8), ("5{-}3", 2), ("{}-3+5", 2), ("{2+3}+1", 6), (r"5\times{-3}", -15), ("5-{-3}", 8), (r"\sin{2x}", math.sin(1.4)),
                                          ("{2x}+1", 2.4), ("{(1+2)}^2", 9), ("{x}^2", 0.49), ("2{x}{y}", 1.82), ("2^{-3}", 0.125), (r"\frac{1}{2+3}", 0.2)])
def test_braces_are_not_drawn(source, want):
    names = {k: VALUES[k] for k in "xy" if k in source.replace("times", "")}
    assert calc(source, names)["value"] == pytest.approx(want, rel=2.3e-10)


@pytest.mark.parametrize("source", ["6/{1+2}", "6-{1+2}", "{1+2}6", "{1+2}(6)", r"\sin{1+2}", "{1+2}^2", "{-2}^2", r"3\times{1+2}", "{2\\cdot 3}^2", "6/{2(3)}"])
def test_braces_that_would_change_the_drawing_are_refused(source):
    with pytest.raises(formula.FormulaError):
        calc(source)


def test_error_at_a_corner():
    rng = random.Random(5)
    draws = [(rng.gauss(0, 0.1), rng.gauss(0, 0.05)) for _ in range(20000)]
    for source, f in ((r"y=\left|x\right|", lambda p, q: abs(p)), (r"y=|x|", lambda p, q: abs(p)), (r"y=\max(x,z)", max), (r"y=\min(z,x)", min)):
        values = {"x": (0, 0.1), "z": (0, 0.05)} if "z" in source else {"x": (0, 0.1)}
        out = calc(source, values)
        spread = math.sqrt(sum(f(p, q) ** 2 for p, q in draws) / len(draws))              # 見せた値 0 からのずれ
        assert out["value"] == 0 and spread * 0.97 <= out["error"] <= 0.1 + 1e-12, source
        assert "corner" in " ".join(out["notes"])
    far = calc(r"y=|x|", {"x": (-3, 0.1)})
    assert far["value"] == 3 and far["error"] == pytest.approx(0.1) and "corner" not in " ".join(far["notes"])
    assert calc(r"y=\max(x,z)", {"x": (5, 0.1), "z": (1, 0.3)})["error"] == pytest.approx(0.1)


def test_error_that_vanishes_is_said():
    out = calc("y=x^2", {"x": (0, 0.1)})
    assert out["error"] is None and any("first order" in n for n in out["notes"])
    there = calc("y=x^2", {"x": (1, 0.1)})["notes"]
    assert there and "vanish" not in " ".join(there)


@pytest.mark.parametrize("source, values, want", [
    (r"y=\frac{30}{100}", {}, 30), (r"y=30/100", {}, 30), (r"y=\frac{100-30}{100}", {}, 70), (r"y=\frac{a}{100}", {"a": 5}, 5), (r"y=a/(100b)", {"a": 5, "b": 2}, 2.5),
    (r"y=100\%\frac{a}{b}", {"a": 1, "b": 4}, 25)])
def test_percent_with_a_hundred_that_is_no_scale(source, values, want):
    assert calc(source, values, unit="%")["value"] == pytest.approx(want, rel=2.3e-10)


@pytest.mark.parametrize("source", [r"y=100\frac{a}{b}", r"y=\frac{a}{b}\times 100", r"y=\frac{100a}{b}", r"y=\frac{a}{b} 10^2", r"y=(a/b)100", r"y=100(a-b)", r"y=100-a/b",
                                    r"y=\left(\frac{a}{b}\right)\cdot 100"])
def test_percent_with_a_scale_is_refused(source):
    with pytest.raises(formula.FormulaError, match="factor 100"):
        calc(source, {"a": 1, "b": 4}, unit="%")


def test_long_sum_in_every_form():
    source = "+".join(["1"] * 1001)
    assert calc(source)["value"] == 1001
    for entry in (source, {"latex": source, "values": {}}):
        line = window.Line(window.pack(entry, kind="formula")["meta"]["lines"][0])
        assert line.latex and (line.filled is None or line.filled.value == 1001)
    with pytest.raises(formula.FormulaError, match="at most"):
        calc("+".join(["1"] * 2101))


def test_multline_is_one_formula(tmp_path):
    path = tmp_path / "m.tex"
    for inside, want in (("1+2+3\\\\\n+4+5", 15), ("s = 1+2 \\\\[2pt] \\shoveright{{}+3} \\\\* - 1", 5)):
        path.write_text("\\begin{document}\n\\begin{multline}\n%s\n\\end{multline}\n\\end{document}\n" % inside, encoding="utf-8")
        lines = window.pack(path, kind="formula")["meta"]["lines"]
        assert len(lines) == 1 and calc(lines[0]["latex"])["value"] == want
    assert window._one_line(r"A=\begin{matrix} 1 \\ 2 \end{matrix} \\ +3") == r"A=\begin{matrix} 1 \\ 2 \end{matrix}   +3"


def test_a_product_stays_inside_its_sum_in_office():
    sums = office(r"\sum_i a \times b + 1", False)
    body = sums.find(".//{%s}nary/{%s}e" % ((formula_tree.OMML_NS,) * 2))
    assert "".join(body.itertext()) == "a×b"
