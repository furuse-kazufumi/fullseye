"""Signed statics, branch selection and fail-closed targets. 符号付きの静力学、分枝の選択と失敗条件。"""

import math

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

import armkin as A
import jointeffort as J

BASE_XZ = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])
DH7 = [(0, .34, 0, -90), (0, 0, 0, 90), (0, .40, 0, 90), (0, 0, 0, -90),
       (0, .40, 0, -90), (0, 0, 0, 90), (0, .126, 0, 0)]
MASS7 = np.array([4.0, 4.0, 3.0, 2.7, 1.7, 1.8, .3])
LIM7 = np.array([170, 120, 170, 120, 170, 120, 175])[:, None] * [-1, 1]
COM7 = np.array([[.009, -.012, -.1], [0, 0, 0], [0, -.2, 0], [0, 0, 0],
                 [0, .2, 0], [0, 0, 0], [0, 0, -.063]])


def _iiwa(base=None):
    return A.arm_from_dh(DH7, convention="standard", length_unit="m", angle_unit="deg", limits=LIM7, base_pose=base)


def _planar(lengths):
    return A.arm_from_dh([(0, 0, l, 0) for l in lengths], convention="standard", length_unit="m", angle_unit="rad",
                         limits=[[-math.pi, math.pi]] * len(lengths), base_pose=BASE_XZ)


def _wrap(q):
    return np.arctan2(np.sin(q), np.cos(q))


def test_signed_torque_matches_link_formula():
    arm = _planar([.4, .3])
    q = np.array([[.3, -.7], [2.5, -.2]])
    m, c, p, g = [3, 2], [[-.20, 0, 0], [-.15, 0, 0]], 1., 9.80665
    t2 = g * (2 * .15 + p * .3) * np.cos(q.sum(axis=1))
    t1 = g * (3 * .2 + (2 + p) * .4) * np.cos(q[:, 0]) + t2
    tau = J.gravity_torque(arm, q, m, c, payload_kg=p)
    np.testing.assert_allclose(tau, np.column_stack([t1, t2]), atol=1e-13, rtol=0)
    assert tau[0].min() > 0 > tau[1].max()


def test_energy_gradient_with_rotated_base_and_offset_payload():
    B = np.eye(4)
    B[:3, :3] = Rotation.from_euler("xyz", [.3, -.4, .1]).as_matrix()
    B[:3, 3] = [.3, -.7, 1.1]
    arm = A.arm_with_tool(_iiwa(B), .10, direction=(1, 0, 1), offset_m=(.013, -.004, .01))
    q = np.random.default_rng(0).uniform(-2, 2, (2, 3, 7))
    kwargs = dict(payload_kg=2.5, payload_com_m=(.01, -.02, .05))
    tau = J.gravity_torque(arm, q, MASS7, COM7, **kwargs)
    h = np.eye(7) * 1e-5
    def energy(x):
        return J.potential_energy(arm, x, MASS7, COM7, **kwargs)
    fd = np.stack([(energy(q + x) - energy(q - x)) / 2e-5 for x in h], axis=-1)
    np.testing.assert_allclose(tau, fd, atol=8e-9, rtol=0)


def test_hanging_is_free_and_scale_does_not_depend_on_load():
    arm = _planar([.4, .3])
    m, c = [3, 2], [[-.2, 0, 0], [-.15, 0, 0]]
    hang = [-math.pi / 2, 0]
    r = J.effort_cost(arm, hang, m, c, payload_kg=5, start_rad=hang)
    assert np.abs(r["torque_Nm"]).max() < 1e-13 and r["cost"] < 1e-26
    results = [J.effort_cost(arm, [0, 0], m, c, payload_kg=p) for p in (0, 1, 5)]
    assert len({r["torque_scale_Nm"] for r in results}) == 1
    assert results[0]["cost"] < results[1]["cost"] < results[2]["cost"]


def test_counterbalancing_payload_can_reduce_torque_and_cost():
    arm = _planar([.3, .65])
    m, c, q = [8, .5], [[-.15, 0, 0], [-.325, 0, 0]], [0, math.pi]
    a, b = [J.effort_cost(arm, q, m, c, payload_kg=p, start_rad=q) for p in (0, .5)]
    assert b["torque_scale_Nm"] == a["torque_scale_Nm"]
    assert b["cost"] < a["cost"]
    assert np.linalg.norm(b["torque_Nm"]) < np.linalg.norm(a["torque_Nm"])


@pytest.mark.parametrize("payload", [0., 1., 5.])
def test_planar_two_link_matches_both_closed_form_branches(payload):
    arm = _planar([.4, .3])
    masses, com = [3, 2], [[-.20, 0, 0], [-.15, 0, 0]]
    for x, z in ((.6, .06), (.2, -.4), (-.31, -.25)):
        angle = math.acos((x * x + z * z - .4 ** 2 - .3 ** 2) / (2 * .4 * .3))
        el = np.array([angle, -angle])
        sols = _wrap(np.column_stack((np.arctan2(z, x) - np.arctan2(.3 * np.sin(el), .4 + .3 * np.cos(el)), el)))
        cs = J.effort_cost(arm, sols, masses, com, payload_kg=payload)["cost"]
        r = J.least_effort_pose(arm, [x, 0, z], masses, com, payload_kg=payload)
        assert r["reached"]
        np.testing.assert_allclose(r["q_rad"], sols[np.argmin(cs)], atol=2e-7, rtol=0)


def test_partial_task_redundancy_matches_planar_grid():
    l1, l2, l3 = .35, .3, .2
    arm = _planar([l1, l2, l3])
    m, centres = [3, 2, 1], [[-l1 / 2, 0, 0], [-l2 / 2, 0, 0], [-l3 / 2, 0, 0]]
    x, z = .5, .2
    q1 = np.linspace(-math.pi, math.pi, 40001)
    ex, ez = x - l1 * np.cos(q1), z - l1 * np.sin(q1)
    cos3 = (ex ** 2 + ez ** 2 - l2 ** 2 - l3 ** 2) / (2 * l2 * l3)
    good = np.abs(cos3) <= 1
    q3 = np.arccos(cos3[good]) * np.array([1, -1])[:, None]
    q2 = np.arctan2(ez[good], ex[good]) - np.arctan2(l3 * np.sin(q3), l2 + l3 * np.cos(q3)) - q1[good]
    grid = np.stack((np.broadcast_to(q1[good], q3.shape), _wrap(q2), q3), axis=-1)
    truth = J.effort_cost(arm, grid, m, centres, motion_weight=0)["cost"].min()
    r = J.least_effort_pose(arm, [x, 0, z], m, centres, task_mask=[1, 0, 1, 0, 0, 0], motion_weight=0)
    assert r["reached"] and abs(r["cost"] - truth) < 2e-8


def test_all_full_turns_compared_and_near_preference():
    arm = A.arm_preset()
    q = np.array([.21, -1.2, .9, -.67, -1.1, .24])
    tip = A.arm_fk(arm, q)["tip"]
    arm["limits"] = np.column_stack((q - .04, q + math.tau + .04))
    m, c = np.zeros(6), np.zeros((6, 3))
    start = q + math.tau
    r = J.least_effort_pose(arm, tip, m, c, start_rad=start)
    assert r["reached"] and r["candidate_count"] >= 2 ** 6
    candidates = np.stack([item["q_rad"] for item in r["candidates"]])
    turns = np.round((candidates - q) / math.tau, decimals=8)
    assert np.count_nonzero(np.isin(turns, (0, 1)).all(axis=1)) == 2 ** 6
    np.testing.assert_allclose(r["q_rad"], start, atol=2e-12, rtol=0)
    assert r["runner_up"] is r["candidates"][1]
    assert r["cost_lead"] == pytest.approx(.01 * math.tau ** 2)
    assert r["motion_part"] < 1e-24

    m, c = np.ones(6), np.zeros((6, 3))
    arm = A.arm_preset()
    branches = A.arm_ik(arm, tip)
    opposite = branches["q_rad"][branches["ok"]]
    start = opposite[np.argmax(np.linalg.norm(opposite - q, axis=1))]
    cheap = J.least_effort_pose(arm, tip, m, c, start_rad=start, motion_weight=0)
    near = J.least_effort_pose(arm, tip, m, c, start_rad=start, motion_weight=0, near_cost_slack=2.0)
    assert near["best_cost"] == cheap["best_cost"]
    assert near["motion_rad"] < cheap["motion_rad"] and near["motion_rad"] < 1e-10
    assert near["cost"] >= cheap["cost"]


@pytest.mark.parametrize("pole", [False, True])
def test_elbow_circle_respects_narrow_ranges_and_a_lock(pole):
    arm = _iiwa()
    q = np.array([.4, 0.0 if pole else -.62, 1.1, .78, -.7, 1.2, .55])
    tip = A.arm_fk(arm, q)["tip"]
    arm["limits"] = np.column_stack((q - 4e-6, q + 5e-6))
    start = q + np.array([0, 4e-6, -3e-6, 2e-6, 1e-6, -3e-6, 1e-6])
    r = J.least_effort_pose(arm, tip, MASS7, COM7, start_rad=start, fixed_joints=[0], payload_kg=7)
    assert r["reached"] and "approximate" in r["note"]
    assert len(r["candidates"]) > 0
    for item in r["candidates"]:
        assert item["q_rad"][0] == start[0]
        f = A.arm_fk(arm, item["q_rad"])
        assert f["within_limits"].all()
        np.testing.assert_allclose(f["tip"], tip, atol=1e-7, rtol=0)


def test_wrist_singularity_with_a_locked_turn():
    arm = A.arm_preset()
    q = np.array([.4, -.62, 1.1, .78, 0, 1.2])
    tip = A.arm_fk(arm, q)["tip"]
    near = q + [0, .07, -.04, .09, .04, 0]
    r = J.least_effort_pose(arm, tip, np.ones(6), np.zeros((6, 3)), start_rad=near, fixed_joints=[0, 5])
    assert r["reached"]
    assert np.array_equal(r["q_rad"][[0, 5]], near[[0, 5]])
    np.testing.assert_allclose(A.arm_fk(arm, r["q_rad"])["tip"], tip, atol=1e-7, rtol=0)


def test_ik_keyword_names_without_aliases():
    arm = A.arm_preset()
    witness = [.45, -.76, .55, -.93, 1.23, -1.93]
    tip = A.arm_fk(arm, witness)["tip"]
    kwargs = dict(tip_pose=tip, start_rad=witness, pos_tol_m=1e-8, ang_tol_rad=1e-8)
    r = J.least_effort_pose(arm, masses_kg=np.zeros(6), com_m=np.zeros((6, 3)), **kwargs)
    assert r["reached"]
    np.testing.assert_allclose(r["q_rad"], witness, atol=1e-12, rtol=0)
    for name in ("target", "q_start_rad", "position_tol_m", "angle_tol_rad"):
        with pytest.raises(TypeError, match=name):
            J.least_effort_pose(arm, tip, np.zeros(6), np.zeros((6, 3)), **{name: tip})


def test_float32_pose_matches_existing_ik_validation():
    arm = A.arm_preset()
    q = [.45, -.76, .55, -.93, 1.23, -1.93]
    tip = A.arm_fk(arm, q)["tip"].astype(np.float32)
    assert A.arm_ik(arm, tip)["ok"].any()
    assert A.arm_ik_numeric(arm, tip, start_rad=q, starts=1)["ok"]
    r = J.least_effort_pose(arm, tip, np.ones(6), np.zeros((6, 3)))
    assert r["reached"]
    found = A.arm_fk(arm, r["q_rad"])["tip"]
    np.testing.assert_allclose(found, tip, atol=1e-7, rtol=0)
    tip[0, 0] += .001
    with pytest.raises(ValueError, match="rigid transform"):
        J.least_effort_pose(arm, tip, np.ones(6), np.zeros((6, 3)))


@pytest.mark.parametrize("locked", [1, 2, 3])
def test_ur_wrist_singularity_with_a_locked_planar_joint(locked):
    arm = A.arm_preset()
    witness = np.array([.3, .3, -.8, .6, 0, .4])
    tip = A.arm_fk(arm, witness)["tip"]
    start = np.zeros(6)
    start[locked] = witness[locked]
    r = J.least_effort_pose(arm, tip, np.ones(6), np.zeros((6, 3)), start_rad=start, fixed_joints=[locked])
    assert r["reached"]
    assert len(r["candidates"]) > 0
    for item in r["candidates"]:
        assert item["q_rad"][locked] == start[locked]
        found = A.arm_fk(arm, item["q_rad"])
        assert found["within_limits"].all()
        np.testing.assert_allclose(found["tip"], tip, atol=1e-7, rtol=0)


def test_sampled_wrist_miss_reports_search_limits():
    arm = A.arm_preset()
    tip = A.arm_fk(arm, [.3, .3, -.8, .6, 0, .4])["tip"]
    r = J.least_effort_pose(arm, tip, np.ones(6), np.zeros((6, 3)), fixed_joints=[0, 1])
    assert not r["reached"] and not r["candidates"]
    assert "not exhaustive" in r["note"] and "unreachable" not in r["note"]


@pytest.mark.parametrize("fixed", [(0, 2), (0, 4), (2, 4), (0, 2, 4)])
def test_extended_iiwa_solves_for_unlocked_yaw_joints(fixed):
    arm = _iiwa()
    witness = np.array([.3, 0, .4, 0, .7, 0, .5])
    tip = A.arm_fk(arm, witness)["tip"]
    start = np.zeros(7)
    start[list(fixed)] = witness[list(fixed)]
    r = J.least_effort_pose(arm, tip, MASS7, COM7, start_rad=start, fixed_joints=fixed)
    assert r["reached"]
    assert len(r["candidates"]) > 0
    for item in r["candidates"]:
        np.testing.assert_array_equal(item["q_rad"][list(fixed)], start[list(fixed)])
        found = A.arm_fk(arm, item["q_rad"])
        assert found["within_limits"].all()
        np.testing.assert_allclose(found["tip"], tip, atol=1e-7, rtol=0)


@pytest.mark.parametrize("angle", [.4, .8, 1.2, 1.6, -.8])
def test_extended_iiwa_shares_yaw_to_minimize_squared_travel(angle):
    arm = _iiwa()
    tip = A.arm_fk(arm, [0, 0, 0, 0, 0, 0, angle])["tip"]
    r = J.least_effort_pose(arm, tip, np.ones(7), np.zeros((7, 3)))
    optimum = np.array([angle / 4, 0, angle / 4, 0, angle / 4, 0, angle / 4])
    assert r["reached"] and "approximate" in r["note"]
    assert r["cost"] == pytest.approx(.01 * angle**2 / 4, abs=1e-14)
    np.testing.assert_allclose(r["q_rad"], optimum, atol=1e-12, rtol=0)
    np.testing.assert_allclose(A.arm_fk(arm, r["q_rad"])["tip"], tip, atol=1e-12, rtol=0)


def test_extended_iiwa_shares_yaw_across_a_turn_with_an_active_limit():
    arm = _iiwa()
    tip = A.arm_fk(arm, [0, 0, 0, 0, 0, 0, .8])["tip"]
    start = np.array([math.tau, 0, 0, 0, 0, 0, 0])
    arm["limits"][0, 1] = math.tau + .05
    r = J.least_effort_pose(arm, tip, np.ones(7), np.zeros((7, 3)), start_rad=start)
    assert r["reached"]
    np.testing.assert_allclose(r["q_rad"], [math.tau + .05, 0, .25, 0, .25, 0, .25], atol=1e-12, rtol=0)
    found = A.arm_fk(arm, r["q_rad"])
    assert found["within_limits"].all()
    np.testing.assert_allclose(found["tip"], tip, atol=1e-12, rtol=0)


def test_out_of_range_lock_and_unreachable_target_fail_closed():
    arm = _planar([.4, .3])
    m, c = [3, 2], [[-.2, 0, 0], [-.15, 0, 0]]
    outside = [math.pi + .2, -.4]
    target = A.arm_fk(arm, outside)["tip"]
    r = J.least_effort_pose(arm, target, m, c, start_rad=outside)
    assert r["reached"] and A.arm_fk(arm, r["q_rad"])["within_limits"].all()
    for goal, kw in ((target, dict(fixed_joints=[0], start_rad=outside)), ([.700001, 0, 0], {}), ([.099999, 0, 0], {})):
        r = J.least_effort_pose(arm, goal, m, c, **kw)
        assert not r["reached"] and math.isnan(r["cost"]) and not r["candidates"]
        assert np.isnan(r["q_rad"]).all()
    for point in ([.699999, 0, 0], [.100001, 0, 0]):
        r = J.least_effort_pose(arm, point, m, c)
        assert r["reached"]
        np.testing.assert_allclose(A.arm_fk(arm, r["q_rad"])["tip"][:3, 3], point, atol=1e-7, rtol=0)


def test_masked_rotation_near_pi_is_checked_against_the_actual_log():
    arm = A.arm_from_dh([[0, 0, 0, 0]], convention="standard", length_unit="m", angle_unit="rad", limits=[[-4, 4]])
    theta = math.pi - 8e-7
    y, z = .8, .6
    k = math.sin(theta) / (1 - math.cos(theta))
    x = k * z * math.hypot(y, z) / math.sqrt(y * y - (k * z) ** 2)
    axis = np.array([x, y, z])
    target = np.eye(4)
    target[:3, :3] = Rotation.from_rotvec(theta * axis / np.linalg.norm(axis)).as_matrix()
    assert abs(Rotation.from_matrix(target[:3, :3]).as_rotvec()[0]) > 1e-7
    args = dict(fixed_joints=[0], task_mask=[0, 0, 0, 1, 0, 0])
    r = J.least_effort_pose(arm, target, [1], [[0, 0, 0]], **args)
    assert not r["reached"] and r["candidate_count"] == 0
    target[:3, :3] = Rotation.from_rotvec([0, theta, 0]).as_matrix()
    assert J.least_effort_pose(arm, target, [1], [[0, 0, 0]], **args)["reached"]
    assert not J.least_effort_pose(arm, target, [1], [[0, 0, 0]], fixed_joints=[0])["reached"]


@pytest.mark.parametrize("bad", [{"pos_tol_m": float("inf")}, {"ang_tol_rad": 0}, {"fixed_joints": [1.2]},
                                 {"task_mask": [0] * 6}, {"near_cost_slack": -1}, {"payload_kg": -1}, {"g_mps2": -1}])
def test_invalid_inputs_raise(bad):
    arm = _iiwa()
    with pytest.raises(ValueError):
        J.least_effort_pose(arm, np.eye(4), MASS7, COM7, **bad)


def test_facade_ledger_and_wheel_list():
    import fullseye as fs
    import opsdrive
    import tomllib
    from pathlib import Path

    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    assert "jointeffort" in tomllib.loads(pyproject.read_text(encoding="utf-8"))["tool"]["setuptools"]["py-modules"]
    arm = _planar([.4])
    inputs = (arm, [0], [3], [[-.2, 0, 0]])
    for name in J.__all__:
        assert getattr(fs, name) is getattr(J, name)
        assert opsdrive.OPSDRIVE[name]["category"] == "armkin"
        assert callable(getattr(fs.ledger, name))
    np.testing.assert_allclose(fs.ledger.gravity_torque(*inputs), [9.80665 * 3 * .2], atol=1e-13)


def test_solution_families_agree_with_the_public_inverse():
    """公開の逆解と同じ解の集合になる / The separate variant finds the same solutions as arm_ik."""
    import armfamilies as F

    rng = np.random.default_rng(5)
    arm = A.arm_preset("ur5e")
    poses = A.arm_fk(arm, rng.uniform(-3, 3, (200, 6)))["tip"]
    structure = A._structure(arm)
    q_public, code_public = A._closed_form(arm, structure, poses, 1e-6)
    q_family, code_family = F._closed_form(arm, structure, poses, 1e-6)
    assert np.array_equal(code_public, code_family)
    solved = code_public == 0
    assert solved.sum() > 400
    turn = (q_public[solved] - q_family[solved] + np.pi) % (2 * np.pi) - np.pi
    assert np.abs(turn).max() < 1e-9
