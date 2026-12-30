# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Answers of 1.4.1 that followed the help stay the same in 1.4.x: each is computed here in a second way.

help のとおりだった 1.4.1 の答えは 1.4.x で変えない。ここでは同じ答えを別の計算で確かめる。
"""
from __future__ import annotations

import math

import numpy as np
import pytest

import fullseye as fs
import ops
from backend_safe import events_since, mark
from contourfeat import contour_features
from converge import mc_sequential_mean
from match3d import distance_line_line
from objtable import object_table
from pod import pod_ahat_fit, pod_decision_tradeoff, pod_from_ahat

SEEDS = range(20)
CLOSE = dict(rel=2.3e-10)


def block(high, wide, size=(60, 60), at=(20, 20)):
    mask = np.zeros(size, int)
    mask[at[0]:at[0] + high, at[1]:at[1] + wide] = 1
    return mask


# --- two lines in the plane ----------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", SEEDS)
def test_parallel_lines_in_2d_keep_their_distance(seed):
    rng = np.random.default_rng(seed)
    angle, gap = rng.uniform(0, np.pi), rng.uniform(0.5, 20)
    along, across = np.array([math.cos(angle), math.sin(angle)]), np.array([-math.sin(angle), math.cos(angle)])
    p = rng.normal(size=2) * 10
    q = p + gap * across + rng.normal() * along
    for other in (along, along * 3.7, -along / 7, [math.cos(angle + np.pi), math.sin(angle + np.pi)]):
        assert distance_line_line(p, along, q, other) == pytest.approx(gap, rel=1e-9)


@pytest.mark.parametrize("seed", SEEDS)
def test_lines_that_cross_in_2d_have_distance_zero(seed):
    p, d, q, e = np.random.default_rng(seed).normal(size=(4, 2))
    assert distance_line_line(p, d, q, e) == 0.0                 # 1.4.1 raised an error of numpy here


def test_the_limit_for_parallel_lines_is_the_one_of_the_help():
    assert distance_line_line([0, 0], [1, 0], [0, 1], [1, 1e-10]) == pytest.approx(1.0, **CLOSE)
    assert distance_line_line([0, 0], [1, 0], [0, 1], [1, 1e-8]) == 0.0


# --- bit depth ------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("bits", range(1, 13))
def test_bit_depth_of_a_quantised_ramp(bits):
    top = 2 ** bits - 1
    picture = (np.arange(128 * 128) % (top + 1)).reshape(128, 128) / top
    assert fs.apply(picture, "effective_bit_depth") == pytest.approx(bits / 16, **CLOSE)


@pytest.mark.parametrize("seed", SEEDS)
def test_bit_depth_never_exceeds_one(seed):
    faint = np.random.default_rng(seed).random((300, 300)) * 0.01     # its steps are far finer than 16 bits
    assert fs.apply(faint, "effective_bit_depth") == 1.0


def test_bit_depth_of_two_levels_follows_the_formula():
    picture = np.where(np.indices((16, 16)).sum(0) % 2, 0.2, 0.4)
    assert fs.apply(picture, "effective_bit_depth") == pytest.approx(math.log2(1 + 1 / 0.2) / 16, **CLOSE)


# --- directions ------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("side", [4, 8, 9, 16, 31])
def test_axis_of_a_square_keeps_its_value(side):
    square = block(side, side).astype(float)
    ra, rb, phi = fs.apply(square, "elliptic_axis")
    assert ra == rb and phi == pytest.approx(math.pi / 4, **CLOSE)
    assert fs.apply(square, "orientation_region") == 0.5


@pytest.mark.parametrize("side", range(5, 25))
def test_table_gives_the_angle_of_a_nearly_square_block(side):
    names = ["orientation_deg", "phi", "rect_angle_deg"]
    lying, standing = object_table(block(side, side + 1), features=names), object_table(block(side + 1, side), features=names)
    assert [float(lying[n][0]) for n in names] == [0, 0, 0]
    assert abs(standing["orientation_deg"][0]) == abs(standing["rect_angle_deg"][0]) == 90
    exact = object_table(block(side, side), features=names)
    assert all(np.isnan(exact[n][0]) for n in names)             # a square has none, as before


@pytest.mark.parametrize("seed", SEEDS)
def test_table_and_contour_angles_of_any_region_come_from_the_moments(seed):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[:60, :60]
    turn, long, short = rng.uniform(0, np.pi), rng.uniform(7, 14), rng.uniform(6, 7)
    u, v = (xx - 30.3) * np.cos(turn) + (yy - 29.6) * np.sin(turn), (yy - 29.6) * np.cos(turn) - (xx - 30.3) * np.sin(turn)
    mask = (u / long) ** 2 + (v / short) ** 2 <= 1
    y, x = np.nonzero(mask)
    y, x = y - y.mean(), x - x.mean()
    want = -0.5 * math.degrees(math.atan2(2 * (x * y).sum(), (x * x).sum() - (y * y).sum()))
    assert math.sin(math.radians(object_table(mask.astype(int), features=["orientation_deg"])["orientation_deg"][0] - want)) == pytest.approx(0, abs=1e-9)
    outline = fs.apply(mask.astype(float), "gen_contour_region_xld")
    assert np.isfinite(contour_features(outline, ["orientation_deg"])["orientation_deg"][0])


def test_a_straight_contour_has_a_direction_but_no_ellipse():
    pytest.importorskip("cv2")
    line = {"shape": (64, 64), "cs": [np.column_stack([np.arange(10.0), np.arange(10.0) * 0.5 + 3])]}      # two rows down per column
    want = 1 - math.degrees(math.atan(2)) / 180
    assert fs.apply(line, "orientation_xld", on_error="raise") == pytest.approx(want, abs=1e-3)
    with pytest.raises(ValueError, match="collinear"):
        fs.apply(line, "elliptic_axis_xld", on_error="raise")


def test_rectangularity_of_a_turned_square_uses_the_smallest_rectangle():
    yy, xx = np.mgrid[:60, :60]
    diamond = (abs(yy - 30) + abs(xx - 30) <= 9).astype(int)
    assert object_table(diamond, features=["rectangularity"])["rectangularity"][0] > 0.98      # 1.4.1: 0.599, measured along the picture


# --- statistics ------------------------------------------------------------------------------------------------------ #
def by_the_help(draw, tol, batch):
    """The rule of the help: from the second batch on, stop where z * s / sqrt(n) <= tol."""
    seen = np.zeros(0)
    for number in range(10_000):
        seen = np.concatenate([seen, draw(np.random.default_rng((SEED[0], number)), batch)])
        if number and 1.959963984540054 * seen.std(ddof=1) / math.sqrt(len(seen)) <= tol:
            return seen.mean(), len(seen)
    raise AssertionError("did not stop")


SEED = [0]


@pytest.mark.parametrize("seed", SEEDS)
def test_sequential_mean_stops_where_the_help_says(seed):
    SEED[0] = seed
    normal = lambda rng, n: rng.normal(size=n)                   # noqa: E731
    got = mc_sequential_mean(normal, tol=0.05, batch=64, seed=seed)
    mean, n = by_the_help(normal, 0.05, 64)
    assert got["n_samples"] == n and got["mean"] == pytest.approx(mean, rel=2.3e-10, abs=1e-12)


def test_sequential_mean_of_pi_keeps_its_number_of_samples():
    got = mc_sequential_mean("pi", tol=0.01, seed=0)
    assert got["n_samples"] == 106_496 and got["ci"][0] <= math.pi <= got["ci"][1]


@pytest.mark.parametrize("seed", SEEDS)
def test_the_two_pod_functions_give_the_same_bound(seed):
    rng = np.random.default_rng(seed)
    size = rng.uniform(1, 5, 60)
    fit = pod_ahat_fit({"a": size, "ahat": 1 + 2 * size + rng.normal(0, 0.5, 60)})
    table = pod_decision_tradeoff(fit, rng.normal(0, 0.5, 40), [4.0, 5.0, 6.0])
    for row, limit in enumerate([4.0, 5.0, 6.0]):
        one = pod_from_ahat(fit, limit)
        assert table["a90"][row] == pytest.approx(one["a90"], **CLOSE)
        assert table["a90_95"][row] == pytest.approx(one["a90_95"], **CLOSE)


def test_help_says_where_the_statistics_fall_short():
    assert "88%" in mc_sequential_mean.__doc__ and "20 to 30 samples" in mc_sequential_mean.__doc__
    assert "82.5" in pod_decision_tradeoff.__doc__


# --- nothing found ---------------------------------------------------------------------------------------------------- #
def measuring(kind):
    return [o.name for o in ops.REGISTRY if o.in_kind == kind and o.out_kind in ("feature", "match") and not o.name.startswith("tb_")]


def shapes_of_nothing():
    """What a picture without a part gives, and parts too small to have a shape. / 何も写っていない画像と、形の無い小さな部分。"""
    spot, row = np.zeros((32, 32)), np.zeros((32, 32))
    spot[9, 9] = row[9, 4:20] = 1
    regions = [np.zeros((32, 32)), spot, row]
    points = [[], [[5, 6]], [[5, 6], [9, 12]]]
    contours = [{"shape": (32, 32), "cs": [np.array(p, float)] if p else []} for p in points]
    return {"region": regions, "contour": contours}


@pytest.mark.parametrize("kind", ["region", "contour"])
def test_measuring_nothing_answers_as_before_without_a_word(kind, recwarn):
    names = measuring(kind)
    assert len(names) > 30
    start = mark()
    for name in names:
        for shape in shapes_of_nothing()[kind]:
            assert np.isfinite(fs.apply(shape, name)).all(), name
    assert [e["name"] for e in events_since(start)] == []
    assert [str(w.message) for w in recwarn if "fullseye" in str(w.message)] == []


@pytest.mark.parametrize("name, value", [("area_center_xld", 0), ("convexity_xld", 0), ("diameter_xld", 0), ("contour_point_num_xld", 0), ("xg_elliptic_axis", 1)])
def test_a_picture_without_contours_measures_as_before(name, value):
    assert fs.apply({"shape": (32, 32), "cs": []}, name, on_error="raise") == value
