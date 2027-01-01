"""The cards of the operator search show words, not the marks of a docstring; formulas keep their asterisks."""
import re

import pytest

import studio_search as S


@pytest.mark.parametrize("raw, shown", [
    ("same contract as :func:`lowpass`.", "same contract as lowpass."),
    ("see :func:`~pkg.mod.name` and :data:`KINDS`", "see name and KINDS"),
    (":meth:`the words <pkg.mod.Name.run>`", "the words"),
    (":py:func:`a.b`; :func:lowpass", "a.b; lowpass"),
    ("between *low* and *high* Hz", "between low and high Hz"),
    ("*low*와 *high* Hz", "low와 high Hz"),
    ("画像を**同じ形**で、*段差*を返す", "画像を同じ形で、段差を返す"),
    ("(世界坐标系)**仅凭几何**预测", "(世界坐标系)仅凭几何预测"),
    ("with ``a`` and `b`", "with a and b"),
    ("CIE L\\*a\\*b\\*", "CIE L*a*b*"),
])
def test_marks_are_taken_away(raw, shown):
    assert S.plain_marks(raw) == shown


@pytest.mark.parametrize("text", [
    "x ** (0.3 + 2.5*a)", "z -> z**2 + c", "4*pi*a*U*sin(alpha + beta)", "r*(1 + k*r^2)", "1/E* = (1 - v1)/E1", "sqrt(gz**2 + gy**2 + gx**2)",
    "4π*a*b*c", "A\\B = max(a, -b)", "f: a -> b", "ratio 1:2:3", "|F| and |q|", "h*up, w*up", "rows [a .. 1-a]"])
def test_formulas_stay(text):
    assert S.plain_marks(text) == text


def test_no_card_of_any_operator_has_a_mark():
    left = []
    for row in S._index()["rows"]:
        for lang in ("ja", "en", "zh", "tw", "ko", "de"):
            text = S._card_text(row["n"], lang, "", S.canonical_sort(row.get("i") or ""))
            if re.search(r":(?:func|data|class|meth|mod|attr|exc|ref):|`|★", text) or re.search(r"(?<![\w)²*])\*[^\W\d]\w+\*(?![\w*])", text):
                left.append((row["n"], lang, text[:80]))
    assert left == []


def test_a_power_is_not_turned_into_a_product():
    assert "z**2 + c" in S._card_text("cplx_escape_time", "en")         # was "z2 + c"
    assert "x ** (0.3" in S._card_text("gamma_image", "en")
