"""Conditions and the order of arm_reach on whole numbers that float64 rounds; the truth is Python's own comparison."""
import math
import operator
import random

import numpy as np
import pytest

import armkin as AK
import armreach as AR
from selectcond import select_rows

OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "==": operator.eq, "!=": operator.ne}


def _columns():
    rng = random.Random(4)
    for base in (2 ** 53, 2 ** 60, 2 ** 63, 2 ** 64, 2 ** 75):
        for kind in ("whole", "gaps", "mixed"):
            v = [base + rng.randint(-6, 6) for _ in range(9)] + [-1]
            v[0] = {"whole": v[0], "gaps": None, "mixed": 1.5}[kind]
            yield base, v
            yield base, np.array(v, object)


@pytest.mark.parametrize("base, v", list(_columns()))
def test_comparisons_and_ranks_are_exact(base, v):
    v_ = list(v)
    there = [i for i, x in enumerate(v_) if x is not None]
    for w in (base, base + 1, float(base)):
        for name, op in OPS.items():
            r = select_rows({"r": v}, "r %s %r" % (name, w))
            assert np.flatnonzero(r.keep).tolist() == [i for i in there if op(v_[i], w)], (name, w)
    for word, sign in (("top", -1), ("bottom", 1)):
        order = sorted(there, key=lambda i: (sign * v_[i], i))
        assert set(np.flatnonzero(select_rows({"r": v}, "%s(r, 3)" % word).keep)) == set(order[:3])
    s = v_[there[3]]
    assert set(np.flatnonzero(select_rows({"r": v}, "near(r, %r, 2)" % s).keep)) == {i for i in there if abs(v_[i] - s) <= 2}


def test_two_columns_of_different_types_are_compared_exactly():
    a, b = np.array([2 ** 53 + 1, 2 ** 53, 5]), np.array([2.0 ** 53, 2.0 ** 53, 5.5])
    assert select_rows({"a": a, "b": b}, "a > b").keep.tolist() == [True, False, False]
    assert select_rows({"a": a, "b": b}, "b < a").keep.tolist() == [True, False, False]


def _poses(n):
    arm = AK.arm_preset("ur5e")
    rng = np.random.default_rng(1)
    q = rng.uniform(-1.2, 1.2, (n, 6)) + [0, -1.2, 1.5, -1.0, -1.5, 0]
    return arm, np.stack([AK.arm_fk(arm, x)["tip"] for x in q])


@pytest.mark.parametrize("base", [2 ** 63 + 193, 2 ** 64 + 762, 2 ** 73 + 89])
def test_arm_reach_ranks_exactly_under_a_condition(base):
    arm, T = _poses(4)
    rank = np.array([-1, base + 3, base + 11, base + 8], object)
    assert AR.arm_reach(arm, T, "top(rank, 1)", sort="-rank", values={"rank": rank})["poses"].tolist() == [2]
    assert AR.arm_reach(arm, T, "top(rank, 2)", sort="-rank", values={"rank": rank})["poses"].tolist() == [2, 3]


@pytest.mark.parametrize("sort, last", [("rank", math.inf), ("-rank", -math.inf)])
def test_a_missing_rank_goes_after_an_infinite_one(sort, last):
    arm, T = _poses(3)
    r = AR.arm_reach(arm, T, sort=sort, values={"rank": [math.nan, last, 0.0]})
    assert r["poses"].tolist() == [2, 1, 0]
