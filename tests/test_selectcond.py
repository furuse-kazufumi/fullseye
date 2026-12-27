# -*- coding: utf-8 -*-
"""selectcond: the answers against a second reading of the same condition, the language, missing values, refusals."""
import random

import numpy as np
import pytest

import selectcond as S

TABLE = {"area": [120, 300, 250, 900], "circularity": [0.9, 0.85, 0.4, None],
         "closed": [True, False, True, True], "kind": ["a", "b", None, "a"], "angle": [179.0, 5.0, 90.0, 0.0]}


def kept(cond, table=TABLE, **kw):
    r = S.select_rows(table, cond, **kw)
    assert sorted(r.kept.tolist() + r.dropped.tolist()) == list(range(r.count))
    assert len(r.reasons()) == r.dropped.size and all(r.reasons())
    assert np.array_equal(np.flatnonzero(r.keep), r.kept) and len(r) == r.kept.size
    # the text that comes back means the same
    again = S.select_rows(table, r.condition, **kw)
    assert again.condition == r.condition and again.kept.tolist() == r.kept.tolist()
    assert again.missing.tolist() == r.missing.tolist()
    return r.kept.tolist()


# ---- against Python itself ---------------------------------------------------------------------------------- #
def _random_text(rng, depth):
    """(text of the condition, function row -> True / False / None) written independently of the module."""
    pick = rng.random()
    if depth == 0 or pick < 0.3:
        name = rng.choice("abc")
        op = rng.choice(["<", "<=", ">", ">=", "==", "!="])
        x = rng.randint(0, 6)
        py = {"<": lambda v: v < x, "<=": lambda v: v <= x, ">": lambda v: v > x, ">=": lambda v: v >= x,
              "==": lambda v: v == x, "!=": lambda v: v != x}[op]
        return "%s %s %d" % (name, op, x), lambda row: None if row[name] is None else py(row[name])
    if pick < 0.4:
        name, lo = rng.choice("abc"), rng.randint(0, 4)
        hi = lo + rng.randint(0, 3)
        out = rng.random() < 0.5
        return ("%s %sin [%d, %d]" % (name, "not " if out else "", lo, hi),
                lambda row: None if row[name] is None else (lo <= row[name] <= hi) != out)
    if pick < 0.55:
        t, f = _random_text(rng, depth - 1)
        return "not (%s)" % t, lambda row: None if f(row) is None else not f(row)
    parts = [_random_text(rng, depth - 1) for _ in range(rng.randint(2, 3))]
    word = "and" if pick < 0.8 else "or"
    decides = word == "or"

    def answer(row):
        got = [f(row) for _, f in parts]
        return decides if decides in got else (None if None in got else not decides)
    return (" %s " % word).join("(%s)" % t for t, _ in parts), answer


def test_random_conditions_equal_a_second_evaluation():
    rng = random.Random(5)
    rows = [{n: rng.choice([None] + list(range(7))) for n in "abc"} for _ in range(60)]
    table = {n: [r[n] for r in rows] for n in "abc"}
    some = 0
    for _ in range(400):
        text, answer = _random_text(rng, 3)
        want = [answer(r) for r in rows]
        assert kept(text, table) == [i for i, w in enumerate(want) if w is True], text
        got = S.select_rows(table, text)
        assert got.missing.tolist() == [i for i, w in enumerate(want) if w is None], text
        assert kept(text, table, missing="keep") == [i for i, w in enumerate(want) if w is not False], text
        some += 0 < got.kept.size < 60
    assert some > 200                                  # the conditions did divide the rows


def test_precedence_equals_python():
    rng = random.Random(9)
    table = {n: [rng.random() < 0.5 for _ in range(64)] for n in "pqrs"}
    for text in ("p or q and r", "not p and q", "p and not q or r and not s", "not (p or q) and r or s",
                 "p or q or r and s", "not not p", "p AND q Or NOT r"):
        want = [i for i in range(64) if eval(text.lower(), {}, {n: table[n][i] for n in "pqrs"})]
        assert kept(text, table) == want, text


# ---- the language ------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("text, want", [
    ("area > 200", [1, 2, 3]),
    ("200 < area <= 300", [1, 2]),
    ("300 >= area", [0, 1, 2]),
    ("area in [120, 250]", [0, 2]),
    ("area not in [120, 250]", [1, 3]),
    ("area in [250, inf]", [1, 2, 3]),
    ("area > angle", [1, 2, 3]),
    ("closed", [0, 2, 3]),
    ("not closed", [1]),
    ("closed == false", [1]),
    ('kind == "a"', [0, 3]),
    ("kind != 'a'", [1]),
    ("near(area, 270, 30)", [1, 2]),
    ("near(area, 100, 20%)", [0]),
    ("like(1, 20%, area)", [1, 2]),
    ("like({area: 280, circularity: 0.8}, 10%)", [1]),
    ("nearest(1, 2, area)", [1, 2]),
    ("top(area, 2)", [1, 3]),
    ("bottom(area, 1)", [0]),
    ("top(area, 99)", [0, 1, 2, 3]),
    ("closed and top(area, 2)", [3]),
    ("closed then top(area, 2)", [2, 3]),
    ("area < 900 then closed then bottom(area, 1)", [0]),
])
def test_language(text, want):
    assert kept(text) == want


def test_names_in_order_and_checked_before_computing():
    c = "b.x > 1 and (`mean gray` < c or top(a, 2)) then like(0, 1, d, a) then flag"
    assert S.condition_names(c) == ["b.x", "mean gray", "c", "a", "d", "flag"]
    assert S.condition_names("area > 3", available=iter(["row", "area"])) == ["area"]
    with pytest.raises(S.ConditionError, match="'cirularity' .did you mean circularity"):
        S.condition_names("cirularity > 0.8", available=["area", "circularity"])
    assert kept("`mean gray` > 1 and `top` < 5", {"mean gray": [1, 2], "top": [3, 4]}) == [1]
    assert kept("面積 > 1", {"面積": [1, 2]}) == [1]


def test_builders_equal_the_text():
    for made, text in [
        (S.in_range("a", 1, 2), "a in [1, 2]"), (S.in_range("a", None, 2), "a in [-inf, 2]"),
        (S.outside("a", 1, 2), "a not in [1, 2]"), (S.top("a", 3), "top(a, 3)"),
        (S.bottom("a", np.int64(3)), "bottom(a, 3)"), (S.near("a", 5, "10%"), "near(a, 5, 10%)"),
        (S.near("a", 5, 0.5), "near(a, 5, 0.5)"), (S.like(2, "7%", "a", "b"), "like(2, 7%, a, b)"),
        (S.like({"a": 1.5}, 2), "like({a: 1.5}, 2, a)"), (S.nearest(2, 3, "a"), "nearest(2, 3, a)"),
        (S.outlier("a", 5), "outlier(a, 5)"), (S.outlier("a", 2.5, "low"), "outlier(a, 2.5, low)"),
        (~S.outlier("a", 5, by="b"), "not outlier(a, 5, both, b)"),
        (S.condition({"a": (1, None), "b": (0, 1)}), "a in [1, inf] and b in [0, 1]"),
        (S.top("a", 1) & "b > 1 or c", "top(a, 1) and (b > 1 or c)"),
        (~(S.condition("a > 1") | "b"), "not (a > 1 or b)"),
        (S.condition("a > 1").then("b").then(S.top("c", 1)), "a > 1 then b then top(c, 1)"),
    ]:
        assert str(made) == text and S.condition(text) == made
    with pytest.raises(TypeError, match="&"):
        S.top("a", 1) and S.top("b", 1)


def test_ranking_ties_missing_and_large_integers():
    assert kept("top(a, 2)", {"a": [5, 7, 7, 7]}) == [1, 2]
    assert kept("bottom(a, 2)", {"a": [5, 5, 5, 1]}) == [0, 3]
    r = S.select_rows({"a": [None, 2.0, float("nan"), 1.0]}, "top(a, 3)")
    assert r.kept.tolist() == [1, 3] and r.missing.tolist() == [0, 2]
    big = np.array([2**63 - 1, 2**63 - 2, -2**63], np.int64)
    assert kept("top(a, 1)", {"a": big}) == [0] and kept("bottom(a, 1)", {"a": big}) == [2]
    assert kept("a > %d" % (2**63 - 2), {"a": big}) == [0]
    assert kept("a < %d" % 2**70, {"a": big}) == [0, 1, 2]
    assert kept("a > -1", {"a": np.array([0, 255], np.uint8)}) == [0, 1]


def test_nearest_divides_by_the_spread_of_each_column():
    rng = np.random.default_rng(3)
    a, b = rng.normal(size=50), 1000 * rng.normal(size=50)
    d = ((a - a[7]) / a.std()) ** 2 + ((b - b[7]) / b.std()) ** 2
    assert kept("nearest(7, 6, a, b)", {"a": a, "b": b}) == sorted(np.argsort(d)[:6].tolist())


def test_circular_values():
    kw = {"periods": {"angle": 180}}
    assert kept("angle in [170, 10]", **kw) == [0, 1, 3]
    assert kept("angle not in [170, 10]", **kw) == [2]
    assert kept("angle in [-2, 2]", **kw) == [0, 3]
    assert kept("angle in [0, 180]", **kw) == [0, 1, 2, 3]
    assert kept("near(angle, 0, 2)", **kw) == [0, 3]
    assert kept("like(3, 2, angle)", **kw) == [0, 3]
    assert kept("nearest(3, 2, angle)", **kw) == [0, 3]
    assert kept("a in [170, 10]", {"a": np.array([175, 5, 90], np.uint8)}, periods={"a": 180}) == [0, 1]
    v = np.linspace(0, 180, 400, endpoint=False)
    for lo, hi in ((0.1, 0.2), (30, 77.7), (100, 20), (179.9, 0)):
        want = [i for i, x in enumerate(v) if ((lo <= x <= hi) if lo <= hi else (x >= lo or x <= hi))]
        assert kept("a in [%r, %r]" % (lo, hi), {"a": v}, periods={"a": 180}) == want
    with pytest.raises(S.ConditionError, match="upside down"):
        S.select_rows(TABLE, "angle in [170, 10]")


def test_missing_values():
    assert kept("area > 200 or circularity > 0.8") == [0, 1, 2, 3]       # decided without the missing value
    r = S.select_rows(TABLE, "not circularity > 0.8")
    assert r.kept.tolist() == [2] and r.missing.tolist() == [3]
    assert "circularity has no value" in r.reasons()[-1]
    r = S.select_rows(TABLE, "not circularity > 0.8", missing="keep")
    assert r.kept.tolist() == [2, 3] and r.missing.tolist() == [3]
    with pytest.raises(S.ConditionError, match="row 3: circularity has no value"):
        S.select_rows(TABLE, "circularity > 0.8", missing="error")
    # a value that is known and too far away decides
    r = S.select_rows({"a": [1, 9, 1], "b": [1, None, None]}, "like({a: 1, b: 1}, 0.5)")
    assert r.kept.tolist() == [0] and r.missing.tolist() == [2]
    m = np.ma.array([1, 2, 3], mask=[0, 1, 0])
    r = S.select_rows({"a": m}, "a > 0")
    assert r.kept.tolist() == [0, 2] and r.missing.tolist() == [1]
    r = S.select_rows({"a": [None, None]}, "a > 0")
    assert r.kept.size == 0 and r.missing.tolist() == [0, 1]


def test_reasons_name_the_value_and_the_part_that_failed():
    r = S.select_rows(TABLE, "area > 200 and circularity > 0.8")
    assert r.reasons() == ["area = 120 (asked: area > 200)", "circularity = 0.4 (asked: circularity > 0.8)",
                            "circularity has no value (asked: circularity > 0.8)"]
    r = S.select_rows(TABLE, "area > 200 then top(area, 1)")
    assert r.reasons()[0] == "step 1: area = 120 (asked: area > 200)"
    assert r.reasons()[1] == "step 2: area = 300, place 2 of 3 (asked: top(area, 1))"
    r = S.select_rows(TABLE, "area > 500 or kind == 'a'")
    assert r.reasons()[0].startswith("none of the alternatives holds: area = 300")
    r = S.select_rows(TABLE, "like(1, 20%, area)")
    assert r.reasons()[0] == "area = 120; the sample has area = 300 (asked: like(1, 20%, area))"
    r = S.select_rows({"a": [200.00001]}, "a < 200")
    assert r.reasons() == ["a = 200.00001 (asked: a < 200)"]
    r = S.select_rows(TABLE, "area > 200 and not closed then top(circularity, 1)")
    assert r.reasons([3, 1]) == ["step 1: closed = true (asked: not closed)", ""]
    with pytest.raises(S.ConditionError, match="no row 4"):
        r.reasons([4])


def test_checks_hold_the_answer_of_every_comparison():
    r = S.select_rows(TABLE, "area > 200 and not (closed or circularity > 0.8) then top(area, 1)")
    got = [(c["step"], c["condition"], c["answer"].tolist()) for c in r.checks]
    assert got == [(1, "area > 200", [0, 1, 1, 1]), (1, "closed", [1, 0, 1, 1]),
                   (1, "circularity > 0.8", [1, 1, 0, -1]), (2, "top(area, 1)", [0, 0, 0, 0])]
    assert len(r.checks) == 4
    assert all(c["answer"].dtype == np.int8 for c in r.checks)
    c = S.top("area", 1)                               # the same condition object twice, asked of different rows
    r = S.select_rows(TABLE, S.condition("area < 900").then(c).then(c))
    assert r.kept.tolist() == [1] and r.reasons([2])[0].startswith("step 2: area = 250, place 2 of 3")


# ---- outliers ----------------------------------------------------------------------------------------------- #
def test_outliers_by_hand_and_by_side():
    v = [1, 2, 3, 4, 5, 6, 7, 100, -50]                # median 4, distances 3 2 1 0 1 2 3 96 54: MAD 2
    assert kept("not outlier(a, 5)", {"a": v}) == [0, 1, 2, 3, 4, 5, 6]
    assert kept("not outlier(a, 5, high)", {"a": v}) == [0, 1, 2, 3, 4, 5, 6, 8]
    assert kept("outlier(a, 5, low)", {"a": v}) == [8]
    assert kept("outlier(a, 1.5)", {"a": v}) == [7, 8]                   # exactly 1.5 MAD (1 and 7) is not beyond
    r = S.select_rows({"a": v}, "not outlier(a, 5)")
    assert r.dropped_share == pytest.approx(2 / 9, rel=2.3e-10) and r.notes == []
    c = r.checks[0]
    assert c["share"] == pytest.approx(2 / 9, rel=2.3e-10)
    assert (c["groups"]["median"].tolist(), c["groups"]["mad"].tolist(), c["groups"]["rows"].tolist(),
            c["groups"]["outliers"].tolist(), c["groups"]["judged"].tolist()) == ([4], [2], [9], [2], [True])
    assert r.reasons()[0] == "a = 100, 48 MAD from the median 4 (asked: not outlier(a, 5))"


def test_outliers_are_not_hidden_by_themselves():
    """Three far values in twelve: 3 standard deviations around the mean find none of them, the MAD finds all."""
    v = np.array([9.8, 10.1, 10.0, 9.9, 10.2, 10.05, 9.95, 10.1, 9.9, 80.0, 90.0, 85.0])
    assert not (np.abs(v - v.mean()) > 3 * v.std()).any()
    assert kept("outlier(a, 5)", {"a": v}) == [9, 10, 11]


def test_outliers_per_group_equal_a_loop_over_the_groups():
    rng = np.random.default_rng(1)
    g = rng.integers(0, 40, 3000) * 7 - 20
    v = rng.normal(size=3000) * (1 + g % 5) + 30.0 * g
    v[rng.integers(0, 3000, 60)] += 200
    v[rng.integers(0, 3000, 20)] = np.nan
    want = np.zeros(3000, bool)
    for one in np.unique(g):
        rows = np.flatnonzero((g == one) & ~np.isnan(v))
        m = np.median(v[rows])
        want[rows] = np.abs(v[rows] - m) > 4 * np.median(np.abs(v[rows] - m))
    r = S.select_rows({"v": v, "g": g}, "outlier(v, 4, both, g)")
    assert r.kept.tolist() == np.flatnonzero(want).tolist() and 60 < want.sum() < 400
    assert r.missing.tolist() == np.flatnonzero(np.isnan(v)).tolist()
    t = r.checks[0]["groups"]
    assert t["group"].tolist() == np.unique(g).tolist() and t["outliers"].sum() == want.sum()
    # one common level does not see what stands out only inside its own group
    assert S.select_rows({"v": v, "g": g}, "outlier(v, 4)").kept.tolist() != r.kept.tolist()
    names = np.array(["part %d" % x for x in g])       # groups named by text give the same answer
    assert S.select_rows({"v": v, "g": names}, "outlier(v, 4, both, g)").kept.tolist() == r.kept.tolist()


def test_outliers_that_cannot_be_judged_are_kept_and_noted():
    r = S.select_rows({"a": [5.0] * 8 + [9.0]}, "not outlier(a, 3)")
    assert r.dropped.size == 0 and r.dropped_share == 0
    assert len(r.notes) == 1 and "MAD 0" in r.notes[0] and "see notes" in repr(r)
    assert r.checks[0]["groups"]["judged"].tolist() == [False]
    # equal up to the rounding of the type
    a = np.full(9, 0.1, np.float32)
    a[::2] = np.nextafter(a[::2], np.float32(1))
    assert "MAD 0" in S.select_rows({"a": a}, "not outlier(a, 3)").notes[0]
    r = S.select_rows({"a": [1, 2, 3, 4, 90, 1, 2, 90, 7, 7, 7, 7, 7, 8], "g": list("aaaaabbbcccccc")},
                      "not outlier(a, 3, both, g)")
    assert r.dropped.tolist() == [4]
    assert "in 1 of 3 groups of g (c)" in r.notes[0] and "MAD 0" in r.notes[0]
    assert "in 1 of 3 groups of g (b)" in r.notes[1] and "fewer than 5" in r.notes[1]
    r = S.select_rows({"a": [None] * 6}, "not outlier(a, 3)")
    assert r.missing.size == 6 and r.kept.size == 0
    r = S.select_rows({"a": []}, "not outlier(a, 3)")
    assert r.count == 0 and r.dropped_share == 0


def test_outliers_after_a_first_step_use_only_what_is_left():
    t = {"a": [1, 2, 3, 4, 5, 6, 20] + [1000] * 8, "ok": [True] * 7 + [False] * 8}
    assert kept("ok and not outlier(a, 5)", t) == [0, 1, 2, 3, 4, 5, 6]
    assert kept("ok then not outlier(a, 5)", t) == [0, 1, 2, 3, 4, 5]
    assert kept("not outlier(a, 3)", {"a": [1, 2, 3, 4, 5, float("inf")]}) == [0, 1, 2, 3, 4]


def test_no_loop_over_rows():
    """The number of Python calls does not grow with the number of rows (the answers are arrays)."""
    import sys

    def calls(n):
        rng = np.random.default_rng(0)
        t = {k: rng.random(n).astype(np.float32) for k in "abc"}
        t["d"] = list(range(n - 1)) + [None]
        t["g"] = np.arange(n) % 3
        seen = [0]

        def count(frame, event, arg):
            seen[0] += event in ("call", "c_call")
        sys.setprofile(count)
        try:
            r = S.select_rows(t, "a > 0.2 and (b in [0.1, 0.9] or not c < 0.5) and d > 3 "
                                 "then not outlier(a, 5) and not outlier(b, 5, high, g) "
                                 "then nearest({a: 1, b: 1}, 50) then top(c, 20)")
        finally:
            sys.setprofile(None)
        assert len(r) == 20
        return seen[0]
    assert calls(20000) == calls(200)


def test_only_the_named_columns_are_read_and_the_input_is_untouched():
    class Table(dict):
        def __getitem__(self, k):
            assert k in ("a", "b"), "read %s" % k
            return super().__getitem__(k)
    a = np.array([3.0, np.nan, 1.0])
    before = a.copy()
    r = S.select_rows(Table(a=a, b=[1, 2, 3], c=object()), "top(a, 1) or b > 2")
    assert r.kept.tolist() == [0, 2] and r.names == ["a", "b"]
    assert np.array_equal(a, before, equal_nan=True)
    r = S.select_rows({"a": []}, "a > 0 then top(a, 1)")
    assert r.kept.size == 0 and r.count == 0 and r.kept.dtype == np.int64


# ---- refusals ----------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("text, words", [
    ("", "empty"), ("area = ", "expected a name"), ("area > ", "expected a name"), ("(area > 3", r"expected '\)'"),
    ("tpo(area, 3)", "did you mean top"), ("area > 3 & closed", "write 'and'"), ("area", "alone"),
    ("kind > 3", "holds text"), ("kind < 'b'", "== and !="), ("area == 'x'", "holds number"),
    ("area in [5, 1]", "upside down"), ("3 > 2", "name of a column"),
    ("near(area, 0, 5%)", "share of 0"), ("like(9, 1, area)", "4 rows"), ("like(1, 5%)", "at least one column"),
    ("like(3, 5%, circularity)", "no finite value"), ("like({area: 1}, 1, row)", "no value for row"),
    ("top(area, 0)", "whole number"), ("top(area, 2.5)", "whole number"), ("top(kind, 1)", "holds text"),
    ("area > 1 or (area > 2 then closed)", "whole steps"), ("__import__('os')", "unknown function"),
    ("closed.__class__ == 1", "unknown name"), ("2x > 3", "back quotes"), ("area > 1 closed", "expected 'and'"),
    ("not " * 100 + "closed", "levels"), ("(" * 100 + "closed" + ")" * 100, "levels"),
    ("closed or " * 5000 + "closed", "at most"), ("aera > 3", "did you mean area"), ("closed == 7", "yes/no"),
    ("area > 3 # comment", "cannot read"), ("outlier(area, 0)", "must be positive"),
    ("outlier(area, 5, kind)", "outlier.area, 5, both, kind."), ("outlier(kind, 5)", "holds text"),
])
def test_refused_with_a_reason(text, words):
    with pytest.raises(S.ConditionError, match=words):
        S.select_rows(TABLE, text)


@pytest.mark.parametrize("text, same", [
    ("area = 3", "area == 3"), ("area ≥ 3", "area >= 3"), ("area ≤ 3", "area <= 3"), ("area ≠ 3", "area != 3"), ("ａｒｅａ ＞ ３", "area > 3"),
    ("area > 3 && closed", "area > 3 and closed"), ("area > 3 || closed", "area > 3 or closed"), ("area > 3 かつ closed", "area > 3 and closed"),
    ("area > 3 または closed", "area > 3 or closed"), ("area > 3 und closed", "area > 3 and closed"), ("area * 2 > 6", "area > 3"), ("-area < -3", "area > 3"),
    ("abs(area - 3) > 0", "area != 3"), ("(area + 1) / 2 > 2", "area > 3"),
])
def test_other_ways_to_write_the_same(text, same):
    assert np.array_equal(S.select_rows(TABLE, text).kept, S.select_rows(TABLE, same).kept)
    assert S.select_rows(TABLE, str(S.condition(text))).kept.tolist() == S.select_rows(TABLE, same).kept.tolist()


def test_refused_tables():
    for table, words in [({"a": [1, 2], "b": [1]}, "different lengths: a 2, b 1"), ({"a": 3, "b": [1]}, "one value per"),
                         ({"a": [[1, 2]], "b": [1]}, "one value per row"), ({"a": [1, "x"], "b": [1, 2]}, "mixes"),
                         ({"a": [1j], "b": [1]}, "complex"), ({}, "the table is empty")]:
        with pytest.raises(S.ConditionError, match=words):
            S.select_rows(table, "a > 0 and b > 0")
    with pytest.raises(S.ConditionError, match="mapping"):
        S.select_rows([1, 2], "a > 0")
    with pytest.raises(S.ConditionError, match="missing must be"):
        S.select_rows(TABLE, "area > 0", missing="x")
    with pytest.raises(S.ConditionError, match="period"):
        S.select_rows(TABLE, "area > 0", periods={"area": 0})
    with pytest.raises(S.ConditionError, match="circular"):
        S.select_rows(TABLE, "outlier(angle, 5)", periods={"angle": 180})
    with pytest.raises(S.ConditionError, match="nan"):
        S.in_range("a", float("nan"), 1)


def test_the_package_entrance():
    import fullseye as fs
    assert fs.select_rows(TABLE, "area > 200").kept.tolist() == [1, 2, 3]
    assert fs.condition_names("area > 200") == ["area"]
    with pytest.raises(fs.ConditionError):
        fs.select_rows(TABLE, "area >")
