"""jointeffort: gravity torque, cost, and the cheapest pose for a hand target.

Gates: gravity torque equals the gradient of the potential energy (finite differences) and the two-link closed form;
the cheapest pose matches the two-link closed form (both elbow branches) and a brute force over the left-over joint of
a three-link arm (closed form for the other two joints at each angle of the first); on a seven-joint arm it is no
worse than any pose found with the third joint held on a grid, and its cost gradient inside the hand-on-target poses
is zero.
"""
import json
import math

import numpy as np
import pytest

import jointeffort as J

D2R = math.pi / 180
BASE_XZ = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])   # joint axes along world y
DH7 = np.array([[0, -math.pi / 2, 0.34, 0], [0, math.pi / 2, 0, 0], [0, math.pi / 2, 0.40, 0], [0, -math.pi / 2, 0, 0],
                [0, -math.pi / 2, 0.40, 0], [0, math.pi / 2, 0, 0], [0, 0, 0.126, 0]])
MASS7 = np.array([4.0, 4.0, 3.0, 2.7, 1.7, 1.8, 0.3])
LIM7 = np.array([170, 120, 170, 120, 170, 120, 175])[:, None] * D2R * np.array([-1, 1])


def _coms(dh):
    out = []
    for a, al, d, _ in dh:
        rx = np.array([[1, 0, 0], [0, math.cos(al), -math.sin(al)], [0, math.sin(al), math.cos(al)]])
        out.append(-0.5 * (rx.T @ np.array([a, 0, d])))     # half way to the previous joint, in this link's frame
    return np.array(out)


def _arm7(base=None):
    return J.arm_chain(DH7, MASS7, _coms(DH7), joint_limits_rad=LIM7, base=base)


def _down(x, y, z, yaw=0.0):
    T = np.eye(4)
    c, s = math.cos(yaw), math.sin(yaw)
    T[:3, :3] = [[c, s, 0], [s, -c, 0], [0, 0, -1]]
    T[:3, 3] = [x, y, z]
    return T


def _two_link(l1, l2, m1, m2):
    return J.arm_chain([[l1, 0, 0, 0], [l2, 0, 0, 0]], [m1, m2], [[-l1 / 2, 0, 0], [-l2 / 2, 0, 0]], base=BASE_XZ)


def _closed_two_link(l1, l2, x, z):
    c2 = (x * x + z * z - l1 * l1 - l2 * l2) / (2 * l1 * l2)
    out = []
    for s in (1, -1):
        q2 = s * math.acos(max(-1.0, min(1.0, c2)))
        out.append(np.array([math.atan2(z, x) - math.atan2(l2 * math.sin(q2), l1 + l2 * math.cos(q2)), q2]))
    return out


def test_torque_is_gradient_of_potential_and_two_link_formula():
    ch = _arm7(base=np.array([[0, -1, 0, 0.3], [1, 0, 0, -0.7], [0, 0, 1, 1.1], [0, 0, 0, 1.0]]))   # off-centre base
    rng = np.random.default_rng(0)
    for _ in range(5):
        q = rng.uniform(-2, 2, 7)
        tau = J.gravity_torque(ch, q, payload_kg=2.5, payload_com_m=(0.01, -0.02, 0.05))
        V = lambda qq: J.potential_energy(ch, qq, payload_kg=2.5, payload_com_m=(0.01, -0.02, 0.05))
        fd = np.array([(V(q + h) - V(q - h)) / 2e-6 for h in np.eye(7) * 1e-6])
        scale = 9.80665 * (MASS7.sum() + 2.5) * ch["reach_m"]
        assert np.abs(tau - fd).max() <= 1e-7 * scale
    l1, l2, m1, m2, mp, g = 0.4, 0.3, 3.0, 2.0, 1.0, 9.80665
    ch2 = _two_link(l1, l2, m1, m2)
    q = np.array([0.3, -0.7])
    t2 = g * (m2 * l2 / 2 + mp * l2) * math.cos(q[0] + q[1])
    t1 = g * (m1 * l1 / 2 + (m2 + mp) * l1) * math.cos(q[0]) + t2
    assert np.allclose(J.gravity_torque(ch2, q, payload_kg=mp), [t1, t2], rtol=1e-12, atol=0)


def test_hanging_arm_costs_nothing():
    flip = np.diag([1.0, -1.0, -1.0, 1.0])                  # the arm's zero angles point straight down
    ch = _arm7(base=flip)
    tau = J.gravity_torque(ch, np.zeros(7), payload_kg=5.0)
    assert np.abs(tau).max() <= 1e-12 * 9.80665 * 20 * ch["reach_m"]
    assert J.effort_cost(ch, np.zeros(7), payload_kg=5.0)["cost"] <= 1e-24
    q = np.array([0, 0.4, 0, 0, 0, 0, 0])                   # lift the upper arm: the cost rises with the payload
    c = [float(J.effort_cost(ch, q, payload_kg=p, motion_weight=0.0, torque_scale_Nm=1.0)["cost"]) for p in (0, 1, 5)]
    assert c[0] < c[1] < c[2]


@pytest.mark.parametrize("payload", [0.0, 1.0, 5.0])
def test_two_link_matches_closed_form(payload):
    l1, l2 = 0.4, 0.3
    ch = _two_link(l1, l2, 3.0, 2.0)
    rng = np.random.default_rng(1)
    for _ in range(8):
        r, a = rng.uniform(0.15, 0.68), rng.uniform(-math.pi, math.pi)
        x, z = r * math.cos(a), r * math.sin(a)
        for w in (0.0, 0.05):
            sols = _closed_two_link(l1, l2, x, z)
            cs = [float(J.effort_cost(ch, q, payload_kg=payload, motion_weight=w)["cost"]) for q in sols]
            best = sols[int(np.argmin(cs))]
            res = J.least_effort_pose(ch, np.array([x, 0.0, z]), payload_kg=payload, motion_weight=w,
                                      task_mask=[1, 0, 1, 0, 0, 0], n_starts=16)
            assert res["reached"] and res["redundancy"] == 0
            assert np.abs(J._wrap(res["q_rad"] - best)).max() <= 1e-6


def test_three_link_matches_brute_force_over_left_over_joint():
    L, M = [0.35, 0.3, 0.2], [3.0, 2.0, 1.0]
    ch = J.arm_chain([[l, 0, 0, 0] for l in L], M, [[-l / 2, 0, 0] for l in L], base=BASE_XZ)
    q1 = np.linspace(-math.pi, math.pi, 40001)
    for x, z, pk, w in ((0.5, 0.2, 0.0, 0.0), (-0.3, -0.4, 1.0, 0.05), (0.1, 0.6, 5.0, 0.0)):
        ex, ez = x - L[0] * np.cos(q1), z - L[0] * np.sin(q1)
        c3 = (ex ** 2 + ez ** 2 - L[1] ** 2 - L[2] ** 2) / (2 * L[1] * L[2])
        ok = np.abs(c3) <= 1
        brute = np.inf
        for s in (1, -1):
            q3 = s * np.arccos(np.clip(c3, -1, 1))
            q2 = np.arctan2(ez, ex) - np.arctan2(L[2] * np.sin(q3), L[1] + L[2] * np.cos(q3)) - q1
            Q = np.stack([q1, J._wrap(q2), q3], -1)[ok]
            brute = min(brute, float(J.effort_cost(ch, Q, payload_kg=pk, motion_weight=w)["cost"].min()))
        res = J.least_effort_pose(ch, np.array([x, 0.0, z]), payload_kg=pk, motion_weight=w,
                                  task_mask=[1, 0, 1, 0, 0, 0], n_starts=32)
        assert res["reached"] and res["redundancy"] == 1
        assert res["cost"] <= brute + 1e-8 * max(brute, 1e-3)
        assert res["cost"] >= brute - 1e-6 * max(brute, 1e-3)      # the grid's step bounds how much lower it can be


def test_seven_joint_no_worse_than_grid_and_stationary():
    ch = _arm7()
    T = _down(0.45, 0.25, 0.35)
    res = J.least_effort_pose(ch, T, payload_kg=1.0)
    assert res["reached"] and res["redundancy"] == 1
    rng = np.random.default_rng(5)
    for v in np.arange(-170, 171, 20) * D2R:
        Q0 = LIM7[:, 0] + (LIM7[:, 1] - LIM7[:, 0]) * rng.random((8, 7))
        Q0[:, 2] = v
        r = J.ik_solve(ch, T, Q0, fixed_joints=[2], iterations=150, position_tol_m=1e-7, angle_tol_rad=1e-7)
        if r["reached"].any():
            c = J.effort_cost(ch, r["q_rad"][r["reached"]], payload_kg=1.0)["cost"]
            assert res["cost"] <= c.min() + 1e-9
    # the cost gradient inside the poses that keep the hand on the target is (nearly) zero
    q = res["q_rad"]
    F = J.arm_forward(ch, q)
    Jh = J._jac_hand(F["frames"], F["hand"])
    N = np.eye(7) - np.linalg.pinv(Jh) @ Jh
    f = lambda qq: J.effort_cost(ch, qq, payload_kg=1.0)["cost"]
    grad = J._num_grad(f, q)
    assert np.linalg.norm(N @ grad) <= 1e-4 * np.linalg.norm(grad)


def test_base_turned_about_vertical_and_moved_gives_same_angles():
    yaw = 0.8
    B = np.eye(4)
    B[:3, :3] = [[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]]
    B[:3, 3] = [2.0, -1.5, 0.25]
    T = _down(0.30, -0.40, 0.60, 0.7)
    a = J.least_effort_pose(_arm7(), T, payload_kg=5.0)
    b = J.least_effort_pose(_arm7(base=B), B @ T, payload_kg=5.0)
    assert abs(a["cost"] - b["cost"]) <= 1e-9 * a["cost"]
    assert np.abs(J._wrap(a["q_rad"] - b["q_rad"])).max() <= 1e-4


def test_reach_edge_and_unreachable_is_nan_not_zero():
    ch = _two_link(0.4, 0.3, 3.0, 2.0)
    for f, reach in ((0.999, True), (1.001, False)):
        res = J.least_effort_pose(ch, np.array([0.7 * f, 0.0, 0.0]), task_mask=[1, 0, 1, 0, 0, 0], n_starts=8,
                                  position_tol_m=1e-7)
        assert res["reached"] is reach
        if not reach:
            assert math.isnan(res["cost"]) and np.all(np.isnan(res["q_rad"])) and res["candidates"] == []


def test_refuses_bad_input():
    ch = _arm7()
    with pytest.raises(ValueError):
        J.gravity_torque(ch, [0, 0, np.nan, 0, 0, 0, 0])
    with pytest.raises(ValueError):
        J.gravity_torque(ch, np.zeros(6))
    with pytest.raises(ValueError):
        J.arm_chain(DH7, MASS7, _coms(DH7), base=np.diag([2.0, 1, 1, 1]))
    with pytest.raises(ValueError):
        J.least_effort_pose(ch, _down(0.4, 0, 0.4), task_mask=[0] * 6)
    with pytest.raises(ValueError):
        J.effort_cost(ch, np.zeros(7), payload_kg=-1.0)
    with pytest.raises(ValueError):
        J.least_effort_pose(ch, _down(0.4, 0, 0.4), position_tol_m=0.0)


def test_json_round_trip_and_seed():
    ch = _arm7()
    T = _down(0.55, 0.0, 0.15, -0.4)
    a = J.least_effort_pose(ch, T, payload_kg=1.0)
    out = {"q_rad": a["q_rad"].tolist(), "cost": a["cost"], "torque_Nm": a["torque_Nm"].tolist()}
    back = json.loads(json.dumps(out))
    assert np.array_equal(np.array(back["q_rad"]), a["q_rad"]) and back["cost"] == a["cost"]
    b = J.least_effort_pose(ch, T, payload_kg=1.0)
    assert np.array_equal(a["q_rad"], b["q_rad"])                    # seed 0 by default: the same answer
    c = J.least_effort_pose(ch, T, payload_kg=1.0, seed=7)
    assert abs(c["cost"] - a["cost"]) <= 1e-7 * a["cost"]            # other starts, the same cheapest pose
