"""What the second review of 1.3.7 found in the arm, the MT method, the learned scores and the pose from marks."""
import json

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import anomaly_patch as AN
import armkin as AK
import armpath as AP
import mtmethod as mt
import posefit as pf


# ---------------------------------------------------------------- arm: a part of the body may be called like the tool
def _one_joint():
    arm = AK.arm_from_dh([(0, 0, 0.3, 0)] * 2, convention="standard", length_unit="m", angle_unit="rad")
    arm["body"] = (("housing", 0, (0, 0, 0.35), (0.2, 0, 0.35), 0.01), ("NAME", 1, (0, 0, 0.1), (0.08, 0, 0.32), 0.012))
    return arm


def _named(arm, name):
    return {**arm, "body": tuple((name if b[0] == "NAME" else b[0], *b[1:]) for b in arm["body"])}


def _renamed(answer, name):
    return json.dumps({k: v for k, v in answer.items() if k != "apart"}, default=float, sort_keys=True).replace('"%s"' % name, '"NAME"')


@pytest.mark.parametrize("name", ["tool", "tool mount", "sheet", "floor"])
@pytest.mark.parametrize("tool", [None, dict(length_m=0.07), dict(length_m=0.07, offset_m=(0.03, -0.05, 0.02))])
def test_the_name_of_a_part_of_the_body_changes_no_gap(name, tool):
    """Before: a body rod called ``tool`` was left out of the comparison with the sheet: +0.120 m for -0.012 m."""
    arm = _one_joint() if tool is None else AK.arm_with_tool(_one_joint(), **tool)
    H = np.eye(4)
    H[2, 3] = 0.22
    q = np.array([[0.0, 0.3], [0.4, -2.0], [1.0, 2.8]])
    kw = dict(floor_z_m=0.0, sheet_pose=H, sheet_size_m=((-1, 1), (-1, 1)))
    plain, other = (AP.arm_clearance(_named(arm, n), q, **kw) for n in ("gripper body", name))
    assert other["sheet"]["gap_m"] == pytest.approx(-0.012, abs=1e-12) and other["sheet"]["parts"] == name
    if tool is None and name.startswith("tool"):
        assert _renamed(other, name) == _renamed(plain, "gripper body")
    for key in ("floor", "sheet", "self"):
        assert (other[key] is None) == (plain[key] is None) and (plain[key] is None or other[key]["gap_m"] == plain[key]["gap_m"])
    assert other["pairs"] == plain["pairs"]


def test_a_name_that_means_two_parts_leaves_none_of_them_out():
    arm = AK.arm_with_tool(_named(_one_joint(), "tool"), 0.5, direction=(0, 0, -1))
    with pytest.raises(ValueError, match="a part of the body and also the tool"):
        AP.arm_clearance(arm, [0.0, 0.0], floor_z_m=0.0, mounted="tool")
    near = {**arm, "apart": (("housing", "tool"),)}                 # said of the two parts of the body, not of the tool
    q = [[0.0, 0.0], [0.5, 0.5]]
    assert AP.arm_clearance(near, q)["pairs"]["compared"] + 1 == AP.arm_clearance(arm, q)["pairs"]["compared"]
    alone = _named(_one_joint(), "tool")
    assert AP.arm_clearance(alone, [0.0, 0.0], floor_z_m=0.2, mounted="tool")["floor"]["parts"] == "housing"


# ---------------------------------------------------------------- MT method
def _score(rest, row):
    d = row - rest.mean(0)
    return d @ np.linalg.solve(np.atleast_2d(np.cov(rest, rowvar=False)), d) / rest.shape[1]


@pytest.mark.parametrize("shrink", [0, 0.1, 0.35, 0.8])
@pytest.mark.parametrize("weights", [(-4, 1), (1, -1, 2), (0.5, 1, 1, -3)])
@pytest.mark.parametrize("off", [3.0, 80.0])
def test_a_sum_of_items_that_the_others_do_not_vary_in_sets_no_limit(shrink, weights, off):
    """Before, with shrinking: the part got a distance from the share of the shrinking alone, and that became the limit."""
    w = np.array(weights, float)
    x = np.random.default_rng(3).normal(size=(24, len(w)))
    x[:, -1] = 7 - x[:, :-1] @ w[:-1] / w[-1]
    x[17, -1] += off
    s = mt.mt_space({"i%d" % j: v for j, v in enumerate(x.T)}, shrink=shrink)
    assert s["p"] == len(w) and np.flatnonzero(np.isnan(s["md_sq_new"])).tolist() == [17]
    assert mt.mt_limit(s)["limit"] < 20


def test_two_parts_off_the_line_measure_each_other_with_shrinking_too():
    x = np.random.default_rng(1).normal(size=(30, 2))
    x[:, 1] = 2 * x[:, 0]
    x[[4, 9], 1] += [1.0, -1.5]
    for shrink in (0.2, 1):
        assert np.isfinite(mt.mt_space({"a": x[:, 0], "b": x[:, 1]}, shrink=shrink)["md_sq_new"]).all()


def test_few_parts_for_many_items_keep_their_distances():
    """With fewer parts than items some sum is always constant; the shrinking is there for that."""
    x = np.random.default_rng(0).normal(size=(10, 14))
    assert np.isfinite(mt.mt_space({"i%d" % j: v for j, v in enumerate(x.T)})["md_sq_new"]).all()


@pytest.mark.parametrize("far", [1.8e4, -3e5, 2e7])
@pytest.mark.parametrize("p", [1, 2])
def test_a_true_spread_is_not_called_none_because_a_part_is_far_away(far, p):
    """Before: next to 18230, a standard deviation of 0.076 around 10 counted as none."""
    x = np.random.default_rng(5).normal(10, 0.08, (14, p))
    x[6, 0] = far
    t = {"i%d" % j: v for j, v in enumerate(x.T)}
    want = [_score(np.delete(x, i, 0), x[i]) for i in range(14)]
    assert mt.mt_space(t, shrink=0)["md_sq_new"] == pytest.approx(want, rel=1e-6)
    assert np.isfinite(mt.mt_space(t, shrink=0.3)["md_sq_new"]).all()


def test_dust_of_the_rounding_is_still_no_spread():
    x = np.r_[0.1 + 0.2 - 0.3, 0, 0, 1e-17, 0, -1e-17, 0, 5.0]
    assert np.isnan(mt.mt_space({"a": x})["md_sq_new"]).tolist() == [False] * 7 + [True]


@pytest.mark.parametrize("seed", [708, 1, 2])
def test_bad_parts_that_are_unknown_anyway_do_not_choose_the_items(seed):
    """Before: they brought a second item into the distance and moved the limit from 6.24 to 5.15."""
    r = np.random.default_rng(seed)
    x = np.concatenate([r.normal(size=(48, 2)), r.normal(size=(12, 2)) + [4.7, 0], r.normal(size=(24, 2)) + [0, 11.5]])
    t = {"warp": x[:, 0], "thickness": x[:, 1], "holes": np.r_[np.zeros(60), np.full(24, 3)]}
    known, every = (mt.mt_optimize(t, range(1, 49), range(49, n), folds=4, miss_cost=5) for n in (61, 85))
    assert every["space"]["items"] == known["space"]["items"] and every["limit"]["limit"] == known["limit"]["limit"]
    a, b = known["compare"]["samples"]["md"], every["compare"]["samples"]["md"]
    assert a["missed_bad"].tolist() == b["missed_bad"].tolist() and b["unknown_bad"].tolist() == list(range(61, 85))
    f, g = (mt.mt_items(t, range(1, 49), range(49, n)) for n in (61, 85))
    assert f["use"] == g["use"] and f["gain"].tolist() == g["gain"].tolist() and "24 bad parts have no say" in " | ".join(g["notes"])
    none = mt.mt_optimize(t, range(1, 49), range(61, 85), folds=4)
    assert set(none["space"]["items"]) == {"warp", "thickness"} and "nothing to choose the items by" in " | ".join(none["notes"])


@pytest.mark.filterwarnings("error")
def test_a_limit_of_zero_drops_measured_parts_and_does_not_make_them_unknown():
    """Before: distance / 0 was nan or infinite, and all 16 rows were called unknown."""
    x = np.zeros(16)
    x[np.random.default_rng(0).permutation(np.arange(12))] = [-3, -2, -1, 1, 2, 3] * 2
    o = mt.mt_optimize({"reading": x}, range(1, 13), range(13, 17), folds=2, shrink=0, miss_cost=10)
    w = o["compare"]["held_back"]["md"]
    assert o["limit"]["limit"] == 0
    assert [w[k].tolist() for k in ("dropped_good", "missed_bad", "unknown_good", "unknown_bad")] == [list(range(1, 13)), [], [], []]


# ---------------------------------------------------------------- learned scores: the pixel scale
KW = dict(patch=6, stride=4, scales=(1.2,), groups=("intensity", "gradient"))
FIT = {"bank": lambda s: AN.patchbank_fit(s, coreset=0.5, **KW), "dist": lambda s: AN.patchdist_fit(s, shrinkage=0.15, pool="global", **KW)}
SCORE = {"bank": AN.patchbank_score, "dist": AN.patchdist_score}


def _frames(seed=0):
    y, x = np.indices((40, 48))
    r = np.random.default_rng(seed)
    return np.rint(np.clip(110 + 30 * np.sin(x / 4) + 25 * np.cos(y / 5) + r.normal(0, 5, (6, 40, 48)), 0, 255)).astype(np.uint8)


@pytest.mark.parametrize("kind", ["bank", "dist"])
@pytest.mark.parametrize("train,wrong", [
    (lambda a: a / 255.0, lambda a: a), (lambda a: (a / 255.0).astype(np.float32), lambda a: a.astype(np.uint16) * 16),
    (lambda a: a.astype(np.uint16) * 16, lambda a: a), (lambda a: a.astype(np.uint16) * 4, lambda a: a),
    (lambda a: a, lambda a: a.astype(np.uint16) * 16), (lambda a: a, lambda a: a.astype(np.uint16) * 4), (lambda a: a.astype(np.uint16) * 257, lambda a: a),
    (lambda a: a / 255.0 * 0.004, lambda a: a)], ids=["unit-8", "unit-12", "12-8", "10-8", "8-12", "8-10", "16-8", "dark unit-8"])
def test_whole_numbers_on_another_scale_are_refused(kind, train, wrong):
    """Before: bytes against 0..1 (patchdist) and 8 against 12 bit passed, with ``scale_checked`` True."""
    a = _frames()
    m = FIT[kind](train(a[:-1]))
    assert SCORE[kind](train(a[-1:])[0], m)["scale_checked"] is True
    with pytest.raises(ValueError, match="pixel scale|fitted on float"):
        SCORE[kind](wrong(a[-1:])[0], m)


@pytest.mark.parametrize("kind", ["bank", "dist"])
@pytest.mark.parametrize("factor", [1 / 16, 1 / 4, 4])
def test_what_the_values_cannot_tell_is_not_called_checked(kind, factor):
    a = _frames().astype(float) * 4
    assert SCORE[kind](a[-1] * factor, FIT[kind](a[:-1]))["scale_checked"] is False


@pytest.mark.parametrize("kind", ["bank", "dist"])
@pytest.mark.parametrize("size,dtype", [(1.0, float), (255, np.uint8), (255, float), (4095, np.uint16), (65535, np.uint16)])
@pytest.mark.parametrize("strength", [3, 9, 20, 28])
def test_a_strong_defect_on_the_only_bright_part_is_scored(kind, size, dtype, strength):
    """Before: refused, because nearly all pixels that are not 0 are off."""
    r = np.random.default_rng(1)
    good = np.zeros((6, 37, 44))
    good[:, 11:18, 9:17] = r.uniform(0.015, 0.035, (6, 7, 8)) * size
    bad = good[-1] * strength
    good, bad = (v.astype(dtype) for v in (good, bad))
    m = FIT[kind](good[:-1])
    fine, r = SCORE[kind](good[-1], m, smooth=0.0), SCORE[kind](bad, m, smooth=0.0)
    assert fine["scale_checked"] is True and r["image_score"] > 2.5 * fine["image_score"]
    assert r["scale_checked"] is (dtype is np.uint8)                  # bytes have one scale; otherwise nobody can tell


# ---------------------------------------------------------------- pose: long and narrow marks
CAM = np.array([[1350.0, 19, 512], [0, 930, 383], [0, 0, 1]])


def _look(P, sd, seed, distance=220.0):
    r = np.random.default_rng(seed)
    A = Rotation.from_euler("xyz", [r.uniform(-40, 40), r.uniform(-40, 40), r.uniform(0, 360)], degrees=True).as_matrix()
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = A, [r.uniform(-20, 20), r.uniform(-20, 20), distance]
    h = (P @ A.T + M[:3, 3]) @ CAM.T
    return M, h[:, :2] / h[:, 2:] + r.normal(0, sd, (len(P), 2))


@pytest.mark.filterwarnings("ignore:frame_from_marks")
@pytest.mark.parametrize("width", [0.6, 0.92, 1.3])
def test_a_narrow_target_that_the_picture_resolves_is_measured(width):
    """Before: 140 x 0.92 mm, seen 3.6 pixels wide with an error of 0.015, was called one line."""
    P = np.array([[-70, -width, 0], [70, -width, 0], [70, width, 0], [-70, width, 0]]) / [1, 2, 1]
    for seed in range(25):
        M, uv = _look(P, 0.008, seed)
        r = pf.frame_from_marks(P, uv, CAM, uv_order="column_row", of="part", seen_from="camera", unit="mm", pixel_sd=0.008)
        off = []
        for c in r["candidates"] if r["ambiguous"] else [r]:
            d = np.r_[c["matrix"][:3, 3] - M[:3, 3], Rotation.from_matrix(c["matrix"][:3, :3] @ M[:3, :3].T).as_rotvec()]
            off.append(d @ np.linalg.solve(c["covariance"], d))
        assert min(off) < 60                                             # 6 on average


def test_a_narrow_target_that_the_noise_hides_is_refused_with_what_is_needed():
    P = np.array([[-70, -0.46, 0], [70, -0.46, 0], [70, 0.46, 0], [-70, 0.46, 0]])
    with pytest.raises(ValueError, match="nearly on one line: in the picture.*pixel_sd"):
        pf.frame_from_marks(P, _look(P, 0.2, 0)[1], CAM, uv_order="column_row", of="part", seen_from="camera", unit="mm", pixel_sd=0.2)
