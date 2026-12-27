# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""数式を組む(formula*.py)の門: 読む・組む・書き出す。式の一覧は、代表の式 + 手引き(docs/ops)に在る実物の式。"""
import glob
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import zipfile
import zlib
from xml.etree import ElementTree as ET

import numpy as np
import pytest

import formula
import formula_report
import formula_set
import formula_tree
from formula_tree import FormulaError, latex, parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: 日本語を含まない代表の式。
PLAIN = [
    r"C = \frac{4\pi A}{P^2} = \frac{4\pi \times 812.4\,\mathrm{px}^2}{(103.7\,\mathrm{px})^2} = 0.949 \pm 0.006",
    r"\sigma = \sqrt{\frac{1}{N-1}\sum_{i=1}^{N}\left(z_i-\bar{z}\right)^2}", r"\int_0^\infty e^{-x^2}\,dx = \frac{\sqrt{\pi}}{2}",
    r"\begin{bmatrix} u \\ v \\ 1 \end{bmatrix} \sim \begin{bmatrix} f_x & 0 & c_x \\ 0 & f_y & c_y \\ 0 & 0 & 1 \end{bmatrix}\begin{bmatrix} R & t \end{bmatrix} X",
    r"g(x)=\begin{cases} 1 & x \ge T \\ 0 & \text{otherwise} \end{cases}",
    r"\begin{aligned} r &= \sqrt{(x-x_0)^2+(y-y_0)^2} \\ \theta &= \operatorname{atan2}(y-y_0,\,x-x_0) \end{aligned}",
    r"\begin{gathered} a + b \\ [c] \end{gathered}".replace(r"\\ [", r"\\ {}["), r"\lim_{n\to\infty}\left(1+\frac{x}{n}\right)^n = e^x",
    r"x = \frac{-b\pm\sqrt{b^2-4ac}}{2a}", r"\sqrt[3]{\frac{a}{b}} + \sqrt{x} + \sqrt{y} + \sqrt{f}", r"\binom{n}{k} = \frac{n!}{k!\,(n-k)!}",
    r"\oint_{\partial S} \mathbf{F}\cdot d\ell = \iint_S (\nabla\times\mathbf{F})\cdot d\mathbf{A}",
    r"\det\begin{pmatrix} a & b \\ c & d \end{pmatrix} = \begin{vmatrix} a & b \\ c & d \end{vmatrix} = ad - bc",
    r"f''(x) + 2\zeta\omega_n f'(x) + \omega_n^2 f(x) = 0", r"\hat{x} = (A^\top A)^{-1}A^\top b,\quad \vec{v},\ \tilde{I},\ \dot{q},\ \ddot{q},\ \overline{AB},\ \underline{x+y}",
    r"T_{ij}^{kl} + {}_a^b X_c^d + e^{e^{e^x}} + x_{1_{2_3}}", r"45^\circ + 20\,^\circ\mathrm{C} + 3.2\,µ\mathrm{m} + 5\,\%",
    r"\left\{ \left[ \left( \left| \frac{a}{\frac{b}{c}} \right| \right) \right] \right\}", r"\prod_{k=1}^{K} p_k^{n_k} \quad \bigcup_{i} R_i \quad \max_{x\in\Omega} f(x)",
    r"\left( \begin{matrix} 1 \\ 2 \\ 3 \\ 4 \\ 5 \\ 6 \\ 7 \end{matrix} \right]", r"\mathbb{R}^n,\ \mathcal{L}(\theta),\ \mathbf{A}^{-1},\ \boldsymbol{\Sigma},\ \varepsilon,\ \varphi",
    r"-1 + (-x) = a - b \times -c", r"\frac{\partial u}{\partial t} = D\nabla^2 u", r"\Bigl( \bigl( x \bigr) \Bigr) \Biggl[ \biggl[ y \biggr] \Biggr]",
    r"\begin{Vmatrix} a \\ b \end{Vmatrix}_2 \le \lVert a \rVert + \lvert b \rvert", r"\sum\nolimits_{i} a_i + \int\limits_0^1 f + \textstyle\sum_{j} b_j",
    r"\begin{Bmatrix} \alpha & \beta \end{Bmatrix} \Rightarrow \lfloor x \rfloor \ne \lceil x \rceil", r"\sin^2\theta + \cos^2\theta = 1, \log_{10} x, \arg\max_t s(t)",
    r"T_f V_c P^2 f_x W_a \Gamma_j^2 \psi^* f^{-1} j_f", r"\tfrac{1}{2} m v^2 + \dfrac{a}{b}", r"π r² ≤ 2 ± √".replace("²", "^2").replace(" ± √", " ± 1"),
]
JAPANESE = [r"\sigma_\text{面} = \frac{\text{良品}}{\text{全数}} \times 100\,\%", r"g=\begin{cases} 1 & \text{明るい} \\ 0 & それ以外 \end{cases}"]


def _in_guides():
    found = []
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "ops", "**", "*.md"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            found += [s.strip() for s in re.findall(r"\$\$(.+?)\$\$", fh.read(), re.S)]
    return found


GUIDES = _in_guides()


def _has_japanese(s):
    return any(ord(c) > 0x2E7F for c in s)


def _font_here():
    try:
        next(formula_set._text_fonts())
        return True
    except StopIteration:
        return False


def _drawable(formulas):
    here = _font_here()
    return [s for s in formulas if here or not _has_japanese(s)]


def test_the_list_is_long_enough():
    assert len(GUIDES) >= 50 and len(PLAIN) + len(GUIDES) >= 80


@pytest.mark.parametrize("source", PLAIN + JAPANESE + GUIDES)
def test_latex_comes_back_to_the_same_tree_and_the_same_latex(source):
    tree = parse(source)
    text = latex(tree)
    again = parse(text)
    assert again.key() == tree.key()
    assert latex(again) == text


def test_every_formula_is_drawn_inside_its_picture_and_no_two_glyphs_overlap():
    """はみ出し 0 と、違う部品どうしの重なり(両方が覆う面積)の上限。``\\!``(字を寄せる指示)のある式は、重なりだけ見ない。"""
    seen = 0
    for source in _drawable(PLAIN + JAPANESE + GUIDES):
        box = formula_set.typeset(source, 40)
        assert len(box.marks) > 0, source
        left, top, width, height = formula_set.frame(box, 2)
        total = np.zeros((height, width))
        for m in box.marks:
            x0, y0, x1, y1 = formula_set.mark_rect(m)
            assert x0 >= left + 1.99 and x1 <= left + width - 1.99 and y1 <= top - 1.99 and y0 >= top - height + 1.99, source
        nodes = {}
        for m in box.marks:
            got = formula_set.mark_coverage(m, left, top)
            if got is not None:
                r, c, a = got
                layer = nodes.setdefault(id(m[-1]), np.zeros((height, width)))
                a = a[:height - r, :width - c]
                np.maximum(layer[r:r + a.shape[0], c:c + a.shape[1]], a, out=layer[r:r + a.shape[0], c:c + a.shape[1]])
        if "\\!" not in source:
            for layer in nodes.values():
                total += layer
            assert np.maximum(total - 1.0, 0.0).sum() < 1.0, (source, float(np.maximum(total - 1.0, 0.0).sum()))
        seen += 1
    assert seen >= 80


def _centre(box, text, which=0):
    marks = [m for m in box.marks if m[0] == "glyph" and m[-1].text == text]
    x0, y0, x1, y1 = formula_set.mark_rect(marks[which])
    return (x0 + x1) / 2, (y0 + y1) / 2, marks[which][5]


def test_scripts_stand_on_their_side():
    box = formula_set.typeset("x_a^b", 100)
    x, a, b = _centre(box, "x"), _centre(box, "a"), _centre(box, "b")
    assert a[0] > x[0] and b[0] > x[0] and a[1] < x[1] < b[1]
    assert a[2] == b[2] == pytest.approx(70.0)
    s = formula_set.typeset(r"\sum_a^b x", 100)
    n, a, b = _centre(s, "∑"), _centre(s, "a"), _centre(s, "b")
    assert abs(a[0] - n[0]) < 5 and abs(b[0] - n[0]) < 5 and a[1] < n[1] - 60 and b[1] > n[1] + 60
    t = formula_set.typeset(r"\textstyle\sum_a^b x", 100)
    assert _centre(t, "a")[0] > _centre(t, "∑")[0] + 40


def test_fraction_rule_lies_on_the_axis_between_its_parts():
    box = formula_set.typeset(r"\frac{a}{b}", 100)
    rule = next(m for m in box.marks if m[0] == "rule")
    axis = formula_set.math_glyphs().C["AxisHeight"] * 100
    assert rule[2] + rule[4] / 2 == pytest.approx(axis)
    top, low = [formula_set.mark_rect(m) for m in box.marks if m[0] == "glyph"]
    assert top[1] > rule[2] + rule[4] and low[3] < rule[2]
    assert rule[1] < min(top[0], low[0]) and rule[1] + rule[3] > max(top[2], low[2])


@pytest.mark.parametrize("rows", [1, 2, 3, 6, 12, 40])
def test_brackets_grow_with_their_content(rows):
    box = formula_set.typeset(r"\begin{pmatrix} %s \end{pmatrix}" % r" \\ ".join(["x"] * rows), 30)
    inner = [formula_set.mark_rect(m) for m in box.marks if m[-1].text == "x"]
    sign = [formula_set.mark_rect(m) for m in box.marks if m[-1].text == "pmatrix"]
    assert max(r[3] for r in sign) > max(r[3] for r in inner) - 1 and min(r[1] for r in sign) < min(r[1] for r in inner) + 1
    left = sorted(r for r in sign if r[0] < inner[0][0])                 # 継ぎ足した部品の間に隙間が無い
    left.sort(key=lambda r: r[1])
    assert len(left) > 0
    assert all(b[1] <= a[3] + 1e-6 for a, b in zip(left, left[1:]))


def test_spacing_follows_the_kind_of_the_sign():
    def gap(source):
        a, b = sorted(formula_set.mark_rect(m) for m in formula_set.typeset(source, 180).marks)[:2]
        return b[0] - a[2]
    assert gap("a+b") - gap("a{+}b") == pytest.approx(40.0)              # 4/18 em
    assert gap("a=b") - gap("a{=}b") == pytest.approx(50.0) or gap("a=b") > gap("a+b")
    assert formula_set.typeset("-1", 180).w < formula_set.typeset("0-1", 180).w - formula_set.typeset("0", 180).w - 70


def test_coverage_is_the_exact_area():
    square = np.array([(1.25, 0.5), (3.5, 0.5), (3.5, 2.25), (1.25, 2.25)])
    got = formula_set.coverage([square], 4, 5)
    want = np.outer([0.5, 1.0, 0.25, 0.0], [0.0, 0.75, 1.0, 0.5, 0.0])
    np.testing.assert_allclose(got, want, atol=1e-12)
    np.testing.assert_allclose(formula_set.coverage([square[::-1]], 4, 5), want, atol=1e-12)
    turn = np.linspace(0, 2 * np.pi, 721)[:-1]
    disc = np.stack([20 + 15 * np.cos(turn), 20 + 15 * np.sin(turn)], 1)
    assert formula_set.coverage([disc], 40, 40).sum() == pytest.approx(0.5 * 720 * 225 * np.sin(2 * np.pi / 720), rel=1e-12)


def test_picture_is_transparent_and_coloured():
    a = formula.formula_image("x^2", 40, color=(1.0, 0.5, 0.0))
    assert a.shape[2] == 4 and a[0, 0, 3] == 0.0 and a[..., 3].max() == 1.0
    np.testing.assert_array_equal(a[5, 5, :3], (1.0, 0.5, 0.0))
    b = formula.formula_image("x^2", 40, color=(1.0, 0.5, 0.0), background=(0.0, 0.0, 1.0))
    np.testing.assert_allclose(b[..., :3], a[..., :3] * a[..., 3:] + np.array([0, 0, 1.0]) * (1 - a[..., 3:]), atol=1e-12)
    assert (b[..., 3] == 1).all()


def test_svg_has_the_same_outlines_as_the_picture():
    source = r"\sqrt{\frac{a}{b}} + \sum_i x_i"
    root = ET.fromstring(formula.formula_svg(source, 40, pad=4))
    ns = "{http://www.w3.org/2000/svg}"
    box = formula_set.typeset(source, 40)
    assert (int(root.get("width")), int(root.get("height"))) == formula.formula_image(source, 40, pad=4).shape[1::-1]
    paths = root.findall(ns + "g/" + ns + "path")
    assert len(paths) == len(box.marks) and root.find(ns + "title").text == latex(parse(source))
    left, top, _, _ = formula_set.frame(box, 4)
    for m, p in zip(box.marks, paths):
        if m[0] == "glyph":                                              # 命令の点は外接箱の近くに在る
            v = np.array(re.findall(r"-?\d+(?:\.\d+)?", p.get("d")), float).reshape(-1, 2)
            x0, y0, x1, y1 = formula_set.mark_rect(m)
            assert abs(v[:, 0].min() - (x0 - left)) < 3 and abs(v[:, 1].min() - (top - y1)) < 3


# --------------------------------------------------------------------------- #
# Refusals
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("source, place, words", [
    (r"a + \frca{1}{2}", 5, r"did you mean \\frac"), (r"\sqrt{x", 6, "} is missing"), ("50%", 3, "write"), (r"\input{a.tex}", 1, "files cannot be read"),
    (r"\def\x{1}", 1, "cannot be defined"), (r"\left( x", 1, "without"), (r"x \right)", 3, "without its beginning"), ("x^a^b", 4, "two superscripts"), ("a & b", 3, "aligned"),
    (r"\begin{align} a \end{align}", 1, "write aligned"), (r"\begin{matrix} a", 1, r"\\end{matrix} is missing"), (r"\text{a_b}", 8, "special meaning"),
    (r"\text{a\alpha}", 8, "is a command"), ("$x$", 1, "leave out the"), ("x^", 3, "ends too early"), (r"\begin{matrix} a \\ [b] \end{matrix}", 21, "option"),
    (r"\write18{dir}", 1, "files cannot be written"), (r"\mathcal{α}", 1, "no form of"), (r"\left x", 7, "needs a bracket"), ("a\\", 2, "single"), ("a\x00", 2, "cannot be drawn")])
def test_what_cannot_be_read_is_refused_with_its_place(source, place, words):
    with pytest.raises(FormulaError, match=words) as info:
        parse(source)
    assert "(character %d)" % place in str(info.value), str(info.value)


@pytest.mark.parametrize("source", ["", "   ", r"\,", "{" * 60 + "x" + "}" * 60, "x" * 4001, r"\begin{matrix}" + "&" * 401 + r"\end{matrix}", "x^" * 50 + "x"])
def test_empty_deep_and_long_formulas_are_refused(source):
    with pytest.raises(FormulaError):
        parse(source)


def test_random_input_ends_in_a_formula_or_a_plain_refusal():
    rng = random.Random(20261227)
    pieces = ["\\" + w for w in formula_tree.KNOWN] + list("{}[]()^_&%$#~'\\ |.,+-=0123456789abcxyzπ面") + ["\\\\", "\\{", "\\begin{matrix}", "\\end{matrix}", "\\begin{cases}"]
    good = 0
    for _ in range(3000):
        source = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 9)))
        try:
            tree = parse(source)
        except FormulaError:
            continue
        good += 1
        assert parse(latex(tree)).key() == tree.key(), source
        ET.fromstring(formula_tree.mathml(tree))
        ET.fromstring('<m:oMath xmlns:m="m" xmlns:w="w">%s</m:oMath>' % formula_tree.omml(tree))
        if not _has_japanese(source):
            formula_set.typeset(tree, 20)
    assert good > 300


def test_characters_of_a_person_never_act_as_commands():
    rng = random.Random(3)
    nasty = "\\{}$&#%_^~<>|-'`,\"? \u00e9面a1"
    texts = [r"\input{x}", "a\\b", "}{", "100 %", "A&B_1^2 #3 ~ $5", "--''``", "?`!`"] + ["".join(rng.choice(nasty) for _ in range(rng.randint(1, 12))) for _ in range(500)]
    assert len(texts) > 9
    for text in texts:
        tree = parse(r"\text{%s}" % formula_tree.escape_text(text))
        assert len(tree.kids) == 1, text
        assert [n.kind for n in tree.kids] == ["text"] and tree.kids[0].text == text, text


def test_a_missing_japanese_font_is_said_and_not_drawn_as_another_sign(monkeypatch):
    import annotate
    monkeypatch.setattr(annotate, "FONT_CANDIDATES", ())
    monkeypatch.setattr(annotate, "FONT_FALLBACKS", ())
    with pytest.raises(FormulaError, match=r"'面' \(U\+9762\).*fonts-noto-cjk.*font_path"):
        formula.formula_image(r"\sigma_\text{面}")
    assert formula.formula_image(r"\sigma_x").shape[2] == 4               # ほかの式は書体が無くても組める
    assert "面" in formula.formula_mathml(r"\sigma_\text{面}")             # 字の形が要らない出口は動く


def test_a_font_file_can_be_given():
    matplotlib = pytest.importorskip("matplotlib")
    path = os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "DejaVuSans.ttf")
    assert formula.formula_image(r"\text{Привет}", font_path=path)[..., 3].max() == 1.0
    with pytest.raises(FormulaError, match="DejaVuSans"):
        formula.formula_image(r"\text{面}", font_path=path)
    with pytest.raises(OSError):
        formula.formula_image(r"\text{面}", font_path=path + ".missing")


def test_the_glyph_data_is_read_only_when_a_formula_is_drawn():
    code = "import formula, formula_set, sys; print(formula_set.math_glyphs.cache_info().currsize, 'fontTools' in sys.modules, 'matplotlib' in sys.modules, 'PySide6' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT}, check=True).stdout
    assert out.split() == ["0", "False", "False", "False"]


# --------------------------------------------------------------------------- #
# Glyph data and its licence
# --------------------------------------------------------------------------- #
def test_glyph_data_carries_its_licence():
    data = os.path.join(ROOT, "fullseye", "data")
    with open(os.path.join(data, "FORMULA_GLYPHS_OFL.txt"), "rb") as fh:
        text = fh.read()
    assert hashlib.sha256(text.replace(b"\r\n", b"\n")).hexdigest() == "0c8825913b60d858aacdb33c4ca6660a7d64b0d6464702efbb19313f5765861a"
    meta = formula_set.math_glyphs().meta
    assert "STIX Fonts Project Authors" in meta["copyright"] and "Open Font License" in meta["license"] and "TM Math" not in json.dumps(meta["source"])
    for name in (os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), os.path.join(ROOT, "fullseye", "THIRD_PARTY_NOTICES.md")):
        with open(name, encoding="utf-8") as fh:
            notice = fh.read()
        assert "FORMULA_GLYPHS.npz" in notice and "SIL OPEN FONT LICENSE Version 1.1" in notice and 'Reserved Font Name "TM Math"' in notice


def test_every_sign_of_the_tables_has_a_glyph():
    g = formula_set.math_glyphs()
    signs = [c for c, _ in formula_tree.SYMBOLS.values()] + list(formula_tree.GREEK.values()) + list(formula_tree.BIG.values()) + [c for c in formula_tree.ACCENTS.values() if c]
    signs += [formula_tree.letter(c, s) for s in ("it", "bf", "bi", "cal", "bb") for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"]
    assert [c for c in signs if g.find(c) is None] == []


# --------------------------------------------------------------------------- #
# Word, PowerPoint, HTML
# --------------------------------------------------------------------------- #
M = "{%s}" % formula_tree.OMML_NS


def _reading(e):
    """OMML を、別の道(この試験だけの読み手)で字の並びに戻す。"""
    k = e.tag.rsplit("}", 1)[-1]
    if k == "t":
        return e.text or ""
    inside = lambda name: "".join(_reading(c) for c in e.findall(M + name))
    if k == "f":
        return "(%s)/(%s)" % (inside("num"), inside("den"))
    if k == "rad":
        return "root[%s](%s)" % (inside("deg"), inside("e"))
    if k == "nary":
        return "%s_(%s)^(%s)(%s)" % (e.find(M + "naryPr/" + M + "chr").get(M + "val"), inside("sub"), inside("sup"), inside("e"))
    if k in ("sSup", "sSub", "sSubSup"):
        return "%s%s%s" % (inside("e"), "_(%s)" % inside("sub") if k != "sSup" else "", "^(%s)" % inside("sup") if k != "sSub" else "")
    if k == "d":
        return e.find(M + "dPr/" + M + "begChr").get(M + "val") + inside("e") + e.find(M + "dPr/" + M + "endChr").get(M + "val")
    if k == "m":
        return ";".join(",".join(_reading(c) for c in r) for r in e.findall(M + "mr"))
    return "".join(_reading(c) for c in e)


def test_word_file_holds_equations_and_pictures(tmp_path):
    path = formula.write_formula_docx(str(tmp_path / "a.docx"), [("circle & <co>", PLAIN[0]), PLAIN[1], PLAIN[3], PLAIN[4]], title="T", pictures=True)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        doc = ET.fromstring(z.read("word/document.xml"))
        names = set(z.namelist())
        links = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("word/_rels/document.xml.rels"))}
        assert {"word/" + t for t in links.values()} <= names
        png = z.read("word/media/formula1.png")
    got = [_reading(e) for e in doc.iter(M + "oMath")]
    assert got[0] == "C=(4πA)/(P^(2))=(4π×812.4\u2009px^(2))/((103.7\u2009px)^(2))=0.949±0.006"
    assert got[1] == "σ=root[]((1)/(N−1)∑_(i=1)^(N)((z_(i)−z)^(2)))"
    assert got[2] == "[u;v;1]∼[f_(x),0,c_(x);0,f_(y),c_(y);0,0,1][R,t]X"
    assert got[3] == "g(x)={1,x≥T;0,otherwise"
    size = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and size == formula.formula_image(PLAIN[0], 32).shape[1::-1]
    raw = np.frombuffer(zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]), np.uint8).reshape(size[1], -1)
    np.testing.assert_array_equal(raw[:, 4::4], np.round(formula.formula_image(PLAIN[0], 32)[..., 3] * 255))


def test_powerpoint_file_holds_equations_and_a_picture_for_others(tmp_path):
    path = formula.write_formula_pptx(str(tmp_path / "a.pptx"), PLAIN[:7], title="T", per_slide=3)
    mc = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
    count = 0
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        assert sum(n.startswith("ppt/slides/slide") for n in names) == 3
        for n in sorted(names):
            if n.endswith(".rels"):
                base = os.path.dirname(os.path.dirname(n))
                for r in ET.fromstring(z.read(n)):
                    assert os.path.normpath(os.path.join(base, r.get("Target"))).replace("\\", "/") in names, (n, r.get("Target"))
            if n.startswith("ppt/slides/slide"):
                for alt in ET.fromstring(z.read(n)).iter(mc + "AlternateContent"):
                    assert len(alt.find(mc + "Choice").findall(".//" + M + "oMath")) == 1
                    assert alt.find(mc + "Fallback").findall(".//{http://schemas.openxmlformats.org/drawingml/2006/main}blip")
                    count += 1
    assert count == 7


def test_office_files_open_in_an_independent_reader(tmp_path):
    docx, pptx = pytest.importorskip("docx"), pytest.importorskip("pptx")
    d = docx.Document(formula.write_formula_docx(str(tmp_path / "a.docx"), PLAIN, pictures=True))
    assert len(d.element.body.findall(".//" + M + "oMath")) == len(d.inline_shapes) == len(PLAIN)
    p = pptx.Presentation(formula.write_formula_pptx(str(tmp_path / "a.pptx"), PLAIN, pictures=True))
    assert sum(len(s.shapes._spTree.findall(".//" + M + "oMath")) for s in p.slides) == len(PLAIN)


def test_html_page_loads_nothing_and_keeps_the_latex(tmp_path):
    path = formula.write_formula_html(str(tmp_path / "a.html"), [("<b>", PLAIN[0])], title="A & B", pictures=True)
    with open(path, encoding="utf-8") as fh:
        page = fh.read()
    assert "<b>" not in page and "&lt;b&gt;" in page and "A &amp; B" in page and "<script" not in page and "src=" not in page
    root = ET.fromstring(re.search("<math.*?</math>", page, re.S).group())
    note = next(e for e in root.iter() if e.tag.endswith("annotation"))
    assert parse(note.text).key() == parse(PLAIN[0]).key()


def test_a_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "a.docx"
    path.write_bytes(b"old")
    with pytest.raises(FormulaError, match="formula 2"):
        formula.write_formula_docx(str(path), ["x", r"\nosuch"])
    monkeypatch.setattr(formula_report.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("no")))
    with pytest.raises(OSError):
        formula.write_formula_docx(str(path), "x")
    assert path.read_bytes() == b"old" and [p.name for p in tmp_path.iterdir()] == ["a.docx"]
    with pytest.raises(ValueError, match=r"\.docx"):
        formula.write_formula_docx(str(tmp_path / "a.txt"), "x")
