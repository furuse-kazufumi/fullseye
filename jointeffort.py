"""Gravity and motion costs on an armkin model. armkin の腕モデルに作用する重力と移動の費用。"""

from __future__ import annotations

import itertools
import math

import numpy as np

import armfamilies as _fam
import armkin as _ak
from reasons import reason

__all__ = ["gravity_torque", "potential_energy", "effort_cost", "least_effort_pose"]
PROVISIONAL = tuple(__all__)

_G = 9.80665
_GRID = 96
_ROUNDOFF = 64 * np.finfo(float).eps


def _load(arm, masses_kg, com_m, payload_kg, payload_com_m, g_mps2):
    """Validate inertial inputs. 慣性の入力を検査する。"""
    arm = _ak._check_arm(arm)
    if np.any(arm["prismatic"]):
        raise ValueError("effort requires an arm with revolute joints")
    mass = _ak._finite("masses_kg", masses_kg, (arm["n"],))
    centres = _ak._finite("com_m", com_m, (arm["n"], 3))
    payload = float(_ak._finite("payload_kg", payload_kg, ()))
    point = _ak._finite("payload_com_m", payload_com_m, (3,))
    g = float(_ak._finite("g_mps2", g_mps2, ()))
    if np.any(mass < 0) or payload < 0 or g < 0:
        raise ValueError("masses_kg, payload_kg and g_mps2 must be nonnegative")
    return arm, (mass, centres, payload, point, g)


def _angles(arm, q_rad):
    """Accept any batch shape. 任意のバッチ形状を受ける。"""
    q = _ak._finite("q_rad", q_rad)
    if q.shape[-1:] != (arm["n"],):
        raise ValueError("q_rad must end with one angle per joint")
    return q


def _centres(links, tip, local, point):
    """Transform centres of mass to the world frame. 重心を世界座標に移す。"""
    com = (links[..., :3, :3] @ local[..., None])[..., 0] + links[..., :3, 3]
    payload = tip[:, :3, :3] @ point + tip[:, :3, 3]
    return com, payload


def _torque(axes, links, tip, load):
    """Sum the supporting moments from the tip back to the base. 先端側から支持モーメントを合計する。"""
    mass, local, payload, point, g = load
    com, hand = _centres(links, tip, local, point)
    origin = axes[:, :, :2, 3] - axes[:, :1, :2, 3]
    first = (com[..., :2] - axes[:, :1, :2, 3]) * mass[:, None]
    first = np.cumsum(first[:, ::-1], axis=1)[:, ::-1]
    first += payload * (hand[:, None, :2] - axes[:, :1, :2, 3])
    downstream = np.cumsum(mass[::-1])[::-1] + payload
    arm = first - origin * downstream[:, None]
    z = axes[:, :, :2, 2]
    return g * (z[..., 0] * arm[..., 1] - z[..., 1] * arm[..., 0])


def gravity_torque(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=_G):
    """重力に抗して姿勢を保つ関節トルク（N m）。Signed joint torques that hold the arm and payload still (N m).

    Each centre of mass in com_m is in its armkin link frame, and payload_com_m is in the tool tip frame.
    q_rad can have leading batch dimensions. World +z is up. Revolute joints only. Joint limits do not restrict evaluation.
    各重心はリンク座標系、荷の重心は手先座標系。世界 +z が上。回転関節のみ。範囲外の角度も評価できる。
    The result is dV/dq, with no friction, dynamics or actuator model. 戻り値は位置エネルギーの勾配。
    """
    arm, load = _load(arm, masses_kg, com_m, payload_kg, payload_com_m, g_mps2)
    q = _angles(arm, q_rad)
    tau = _torque(*_ak._forward(arm, q.reshape(-1, arm["n"])), load)
    return _ak._finite("gravity torque", tau).reshape(q.shape)


def potential_energy(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=_G):
    """世界座標の高さから重力位置エネルギー（J）を求める。Gravitational potential energy (J) from world z.

    Uses the same armkin model, batch shapes and link-local centres as gravity_torque. Zero is world z = 0.
    回転関節のみ。gravity_torque と同じリンク座標系の重心を使う。基準面は世界 z = 0。
    """
    arm, load = _load(arm, masses_kg, com_m, payload_kg, payload_com_m, g_mps2)
    mass, local, payload, point, g = load
    q = _angles(arm, q_rad)
    _, links, tip = _ak._forward(arm, q.reshape(-1, arm["n"]))
    com, hand = _centres(links, tip, local, point)
    energy = g * (com[..., 2] @ mass + payload * hand[:, 2])
    return _ak._finite("potential energy", energy).reshape(q.shape[:-1])[()]


def _cost_inputs(arm, load, torque_scale_Nm, motion_weight, start_rad, *, start_name="start_rad"):
    if torque_scale_Nm is None:
        # The scale is a fixed property of the unloaded arm. 尺度は荷を除いた腕で固定する。
        scale = load[-1] * float(load[0].sum()) * _ak._reach({**arm, "tool": np.eye(4)})
        scale = _ak._positive("torque_scale_Nm", scale or 1.0)
    else:
        scale = _ak._positive("torque_scale_Nm", torque_scale_Nm)
    weight = float(_ak._finite("motion_weight", motion_weight, ()))
    if weight < 0:
        raise ValueError("motion_weight must be nonnegative")
    near = np.zeros(arm["n"]) if start_rad is None else _ak._finite(start_name, start_rad, (arm["n"],))
    return scale, weight, near


def _parts(q, tau, scale, weight, near):
    gravity = np.sum((tau / scale) ** 2, axis=-1)
    motion = np.linalg.norm(q - near, axis=-1)
    movement = weight * motion ** 2
    return gravity + movement, gravity, movement, motion


def effort_cost(arm, q_rad, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=_G,
                torque_scale_Nm=None, motion_weight=0.01, q_start_rad=None):
    """重力トルクと現在角からの移動の費用。Cost of gravity torque and travel from the present joint angles.

    Uses the inputs and batch shapes of gravity_torque. The two cost parts are sum((torque_Nm / scale)**2)
    and motion_weight * sum((q_rad - q_start_rad)**2). Joint travel is unwrapped. The default scale is g times
    the unloaded mass and bare-arm reach (1 N m for a zero scale). The default start is zero.
    荷重によらない尺度で規格化する。移動量は角度差を一回転で折り返さない。既定の始点は零角度。
    Returns cost, gravity_part, motion_part, motion_rad (joint-space norm), torque_Nm and torque_scale_Nm.
    """
    arm, load = _load(arm, masses_kg, com_m, payload_kg, payload_com_m, g_mps2)
    q = _angles(arm, q_rad)
    cost_args = _cost_inputs(arm, load, torque_scale_Nm, motion_weight, q_start_rad, start_name="q_start_rad")
    tau = _torque(*_ak._forward(arm, q.reshape(-1, arm["n"])), load).reshape(q.shape)
    cost, gravity, movement, motion = _parts(q, tau, *cost_args)
    _ak._finite("effort cost", cost)
    return {"cost": cost, "gravity_part": gravity, "motion_part": movement, "motion_rad": motion,
            "torque_Nm": tau, "torque_scale_Nm": cost_args[0]}


def _wrap(q):
    return (q + math.pi) % math.tau - math.pi


def _turn_bounds(q, limits, lock_tol):
    low, high = limits.T
    pad = _ROUNDOFF * np.maximum(1.0, np.maximum(abs(low), abs(high)))
    pad = np.where(low == high, np.maximum(pad, lock_tol), pad)
    return np.ceil((low - pad - q) / math.tau), np.floor((high + pad - q) / math.tau)


def _all_turns(q, limits, lock_tol):
    """All legal unwrapped representations of the discrete branches. 離散分枝の範囲内にある全回転数。"""
    q = _wrap(q[np.isfinite(q).all(axis=1)])
    first, last = _turn_bounds(q, limits, lock_tol)
    turns = []
    for row, lo, hi in zip(q, first, last):
        if np.all(lo <= hi):
            shifts = itertools.product(*(range(int(a), int(b) + 1) for a, b in zip(lo, hi)))
            turns.extend(row + math.tau * np.array(list(shifts)))
    return np.clip(np.asarray(turns).reshape(-1, limits.shape[0]), *limits.T)


def _near_turns(q, limits, near, lock_tol):
    """The least travelling legal turn of each sample. 標本ごとに移動が最小の回転数を選ぶ。"""
    q = _wrap(q)
    first, last = _turn_bounds(q, limits, lock_tol)
    valid = (first <= last).all(axis=-1)
    k = np.clip(np.rint((near - q) / math.tau), first, last)
    return np.clip(q + math.tau * k, *limits.T), valid


def _sweep(joints, phase, branches, arm, load, cost_args, limits, lock_tol):
    """Sample the circle and refine each local minimum. 円周を走査し各局所最小点を絞る。"""
    near = cost_args[-1]

    def evaluate(x, branch):
        q, valid = _near_turns(joints(x, branch), limits, near, lock_tol)
        cost = np.full(q.shape[:-1], np.inf)
        good = q[valid]
        if len(good):
            torque = _torque(*_ak._forward(arm, good), load)
            cost[valid] = _parts(good, torque, *cost_args)[0]
        return q, cost

    q, cost = evaluate(phase[:, None], np.arange(branches)[None])
    prev, following = np.roll(cost, 1, axis=0), np.roll(cost, -1, axis=0)
    # Ignore numerical ripples on flat parts of the objective. 数値丸めだけの局所的な凹凸を無視する。
    lower = cost + _ROUNDOFF * np.maximum(1.0, cost)
    local = np.isfinite(cost) & (cost <= prev) & (cost <= following) & ((lower < prev) | (lower < following))
    col = np.arange(branches)
    row = np.argmin(cost, axis=0)
    local[row, col] |= np.isfinite(cost[row, col])
    row, col = np.nonzero(local)
    if not len(row):
        return q[row, col]
    before = phase[(row - 1) % len(phase)] - math.tau * (row == 0)
    after = phase[(row + 1) % len(phase)] + math.tau * (row == len(phase) - 1)
    centre = phase[row]
    best, best_cost = q[row, col], cost[row, col]
    fractions = np.linspace(0.0, 1.0, 6)[:, None]
    k = np.arange(len(col))
    for _ in range(6):
        # Batch both sides of every minimum and retain its centre, even for isolated feasible phases.
        # 孤立した可行点を失わないよう、最小点とその両側を一括で評価する。
        x = np.concatenate((before + fractions[:-1] * (centre - before),
                            centre + fractions * (after - centre)))
        qs, cs = evaluate(x, col)
        hit = np.argmin(cs, axis=0)
        better = cs[hit, k] < best_cost
        hit = np.where(better, hit, len(fractions) - 1)
        best[better], best_cost[better] = qs[hit[better], k[better]], cs[hit[better], k[better]]
        before, centre, after = x[np.maximum(hit - 1, 0), k], x[hit, k], x[np.minimum(hit + 1, len(x) - 1), k]
    return best


def _pole_candidates(circle, poles, arm, load, cost_args, limits, lock_tol):
    """Refine the coupled outer angles where a shoulder or wrist is exactly at a pole.

    肩・手首の極で一方が自由になる外側の二角を探索する。
    """
    ids = np.arange(8)
    matrices = circle.rotations(poles[:, None], ids // 4)
    near = cost_args[-1]
    hits = []
    for R, pair in zip(matrices, ((0, 2), (4, 6))):
        i, j = pair
        axis = circle.axes[i]
        image = R @ circle.axes[j]
        p, b = np.nonzero(np.linalg.norm(np.cross(axis, image), axis=-1) <= _fam._POLE_EPS)
        if not len(p):
            continue
        q = _wrap(circle.joints(poles[p], b))
        sign = np.sign(image[p, b] @ axis)
        _, keep = np.unique(np.round(q, decimals=11), axis=0, return_index=True)
        for base, s in zip(q[keep], sign[keep]):
            def joints(x, branch):
                out = np.broadcast_to(base, np.broadcast_shapes(x.shape, branch.shape) + base.shape).copy()
                out[..., i] = x
                out[..., j] = base[j] - s * (x - base[i])
                return out

            cuts = np.r_[limits[i], near[i], base[i] + s * (base[j] - np.r_[limits[j], near[j]])]
            phase = np.unique(_wrap(np.r_[np.linspace(-math.pi, math.pi, _GRID, endpoint=False), cuts]))
            mids = (phase + np.r_[phase[1:], phase[0] + math.tau]) / 2
            hits.extend(_sweep(joints, np.unique(np.r_[phase, _wrap(mids)]), 1, arm, load, cost_args, limits, lock_tol))
    return np.asarray(hits).reshape(-1, 7)


def _straight_candidates(circle, arm, limits, near, lock_tol):
    """Share rotation along the straight arm within locks and limits. 伸び切った腕で同軸回転を配分する。"""
    bases = _wrap(circle.joints(np.zeros(8), np.arange(8)))
    axes, _, _ = _ak._forward(arm, bases)
    length = _ak._char_length(arm)
    hits = []
    for base, frames in zip(bases, axes):
        directions, origins = frames[:, :3, 2], frames[:, :3, 3]
        axis = directions[2]
        shared = (np.linalg.norm(np.cross(directions, axis), axis=1) <= _fam._POLE_EPS) & (
            np.linalg.norm(np.cross(origins - origins[2], axis), axis=1) <= _fam._POLE_EPS * length)
        rest = ~shared
        rest_q, valid = _near_turns(base[rest], limits[rest], near[rest], lock_tol)
        if not valid:
            continue
        sign = np.sign(directions[shared] @ axis)
        start = sign * near[shared]
        low, high = np.sort(sign[:, None] * limits[shared], axis=1).T
        total = sign @ base[shared]
        first, last = _turn_bounds(total, np.array([low.sum(), high.sum()]), lock_tol)
        if first > last:
            continue
        # The travel optimum lies on one of the two turns bracketing the clipped start.
        # 移動の最小値は範囲に収めた始点を挟む二つの回転数のいずれかにある。
        k = (np.clip(start, low, high).sum() - total) / math.tau
        turns = total + math.tau * np.unique(np.clip([np.floor(k), np.ceil(k)], first, last))
        # A common shift, clipped at each bound, minimizes squared travel at the required sum.
        # 共通のずれを各範囲で切り詰めると、指定の総回転に対して移動の二乗和が最小になる。
        shifts = np.sort(np.r_[low - start, high - start])
        sums = np.clip(start + shifts[:, None], low, high).sum(axis=1)
        shift = np.interp(turns, sums, shifts)
        q = np.empty((len(turns), len(base)))
        q[:, rest] = rest_q
        q[:, shared] = sign * np.clip(start + shift[:, None], low, high)
        hits.append(q)
    return np.concatenate(hits) if hits else np.empty((0, 7))


def _circle_candidates(arm, goal, limits, load, cost_args, lock_tol):
    circle = _fam._ElbowCircle(arm, goal)
    if not circle.possible:
        return np.empty((0, 7))
    near = cost_args[-1]
    bounds, poles = circle.limit_phases(limits, near)
    joints = _ak._forward(arm, np.clip(near, *limits.T)[None])[0]
    start_phase = circle.phase(joints[0, 3])
    cuts = np.unique(_wrap(np.r_[np.linspace(-math.pi, math.pi, _GRID, endpoint=False), bounds, poles, start_phase]))
    middles = (cuts + np.r_[cuts[1:], cuts[0] + math.tau]) / 2
    # Pole neighbourhoods may contain narrow valleys even where no limit is active.
    # 関節限界に達しなくても、極の近くには狭い最小値があり得る。
    spacing = np.geomspace(1e-7, math.tau / _GRID, 7)
    offsets = (poles[:, None] + np.r_[-spacing, spacing]).ravel()
    phase = np.unique(_wrap(np.r_[cuts, middles, offsets]))
    sweep = _sweep(circle.joints, phase, 8, arm, load, cost_args, limits, lock_tol)
    at_poles = _pole_candidates(circle, poles, arm, load, cost_args, limits, lock_tol)
    candidates = [sweep, at_poles]
    if circle.extended:
        candidates.append(_straight_candidates(circle, arm, limits, near, lock_tol))
    return np.concatenate(candidates)


def _six_candidates(arm, goal, limits, load, cost_args, lock_tol):
    structure = _ak._structure(arm)
    if "why" in structure:
        raise ValueError("least_effort_pose: " + structure["why"])
    tol = _fam._POLE_EPS
    families = {}
    q, code = _fam._closed_form(arm, structure, goal[None], tol, families=families)
    candidates = [q[0, code[0] != _ak._UNREACHABLE]]
    phase = np.linspace(-math.pi, math.pi, _GRID, endpoint=False)
    near = cost_args[-1]
    if "wrist" in families:
        joints, last_at_zero, sign = families["wrist"]
        w = structure["w"]
        centred = np.clip(near, *limits.T)
        lock_cuts = []
        if structure["kind"] == "ur":
            start = np.sign(w[1] @ w[1:4].T) @ centred[1:4]
            phases = families["wrist_lock_phases"]
            lock_cuts = [phases(j, limits[j, 0]) for j in range(1, 4) if limits[j, 0] == limits[j, 1]]
        else:
            start = centred[3]
        wrist_cuts = sign[:, None] * (last_at_zero[:, None] - np.r_[limits[5], near[5]])
        angles = np.unique(_wrap(np.concatenate([phase, np.atleast_1d(start), wrist_cuts.ravel(), *lock_cuts])))
        candidates.append(_sweep(joints, angles, len(sign), arm, load, cost_args, limits, lock_tol))
    other = families["other"]
    if len(other):
        def joints(phase, branch):
            phase, branch = np.broadcast_arrays(phase, branch)
            targets = np.broadcast_to(goal, (phase.size, 4, 4))
            angles, _ = _fam._closed_form(arm, structure, targets, tol, swivel=phase.ravel())
            return angles[np.arange(phase.size), other[branch.ravel()]].reshape(phase.shape + (6,))

        angles = np.unique(_wrap(np.r_[phase, near[:2], limits[:2].ravel()]))
        candidates.append(_sweep(joints, angles, len(other), arm, load, cost_args, limits, lock_tol))
    return _all_turns(np.concatenate(candidates), limits, lock_tol), len(candidates) > 1


def _numeric_candidates(arm, goal, mask, limits, load, cost_args, pos_tol, ang_tol):
    """Reuse armkin's inverse to sample non-geometric tasks. 幾何的な全探索の対象外では armkin の逆解を使う。"""
    near = cost_args[-1]
    lo, hi = limits.T
    rng = np.random.default_rng(0)
    mid = (lo + hi) / 2
    starts = np.vstack((near, mid, rng.uniform(lo, hi, size=(32, arm["n"]))))
    length = _ak._char_length(arm)
    q, e, jac = _ak._descend(arm, goal, starts, mask, limits, length, pos_tol, ang_tol, 120, all_starts=True)
    d, a = _ak._errors(e, length)
    use = (d <= pos_tol) & (a <= ang_tol)
    q, jac = q[use], jac[use]
    free = lo < hi
    if len(q) and mask.sum() < free.sum():
        # Descend the effort along the task's null space, with armkin restoring the pose after each step.
        # ヌル空間に沿って費用を下げ、各ステップ後に armkin で目標へ戻す。
        def cost_at(x):
            flat = x.reshape(-1, arm["n"])
            tau = _torque(*_ak._forward(arm, flat), load)
            return _parts(flat, tau, *cost_args)[0].reshape(x.shape[:-1])

        h = 1e-6 * np.eye(arm["n"])
        step = np.full(len(q), 0.08)
        cost = cost_at(q)
        for _ in range(80):
            slope = (cost_at(q[:, None] + h) - cost_at(q[:, None] - h)) / 2e-6
            J = jac[:, :, free]
            down = -(np.eye(free.sum()) - np.linalg.pinv(J) @ J) @ slope[:, free, None]
            down = down[..., 0]
            trial = q.copy()
            trial[:, free] += step[:, None] * down / np.maximum(np.linalg.norm(down, axis=1, keepdims=True), 1e-15)
            trial, e, J = _ak._descend(arm, goal, trial, mask, limits, length, pos_tol, ang_tol, 10, all_starts=True)
            d, a = _ak._errors(e, length)
            score = cost_at(trial)
            better = (d <= pos_tol) & (a <= ang_tol) & (score < cost)
            q[better], jac[better], cost[better] = trial[better], J[better], score[better]
            step = np.where(better, np.minimum(step * 1.3, 0.15), step / 2)
            if step.max() < 1e-8:
                break
    return q


def _target_pose(tip_pose, task_mask):
    value = _ak._finite("tip_pose", tip_pose)
    position = value.shape == (3,)
    if not position and value.shape != (4, 4):
        raise ValueError("tip_pose must be one (4, 4) pose or one (3,) point")
    goal = _ak._hom(p=value) if position else _ak._check_poses("tip_pose", value)[0][0]
    R = goal[:3, :3]
    if np.abs(R.T @ R - np.eye(3)).max() > _ROUNDOFF or np.any(goal[3] != [0, 0, 0, 1]):
        # Remove accepted rounding before factoring the rigid transform. 許容された丸め誤差を除いて剛体変換を分解する。
        u, _, vh = np.linalg.svd(R)
        goal = _ak._hom(R=u @ vh, p=goal[:3, 3])
    if task_mask is None:
        return goal, np.array([True, True, True, not position, not position, not position])
    mask = np.asarray(task_mask)
    if (mask.shape != (6,) or not np.isin(mask, [0, 1]).all() or not mask.any()
            or (position and mask[3:].any())):
        raise ValueError("task_mask must select applicable x, y, z, rx, ry, rz components")
    return goal, mask.astype(bool)


def _pose_errors(goal, tip, mask):
    """Check the residual independently of IK. 逆解で使った誤差と独立に確かめる。"""
    p = tip[:, :3, 3]
    d = np.linalg.norm((p - goal[:3, 3])[:, mask[:3]], axis=1)
    R = goal[:3, :3] @ tip[:, :3, :3].swapaxes(-1, -2)
    if mask[3:].all():
        skew = np.stack((R[:, 2, 1] - R[:, 1, 2], R[:, 0, 2] - R[:, 2, 0], R[:, 1, 0] - R[:, 0, 1]), axis=1)
        angle = np.arctan2(np.linalg.norm(skew, axis=1), np.trace(R, axis1=1, axis2=2) - 1.0)
    elif mask[3:].any():
        from scipy.spatial.transform import Rotation
        angle = np.linalg.norm(Rotation.from_matrix(R).as_rotvec()[:, mask[3:]], axis=1)
    else:
        angle = np.zeros(len(d))
    return d, angle


def least_effort_pose(arm, tip_pose, masses_kg, com_m, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=_G,
                      torque_scale_Nm=None, motion_weight=0.01, start_rad=None, fixed_joints=(), task_mask=None,
                      pos_tol_m=1e-7, ang_tol_rad=1e-7, near_cost_slack=0.0):
    """手先の目標を満たす腕の姿勢を重力と移動で選ぶ。Choose a posture that reaches the target with low effort.

    For a full (4, 4) world-frame pose use a closed-form six-revolute arm of armkin or a seven-revolute arm
    with a spherical shoulder and wrist and centred elbow (e.g. iiwa). Finite joint limits are required.
    Six-axis discrete branches include every legal turn. Continuous singular families and the seven-axis elbow
    circle are sampled and locally refined. Other joint counts and partial tasks use sampled numerical IK.
    七軸の肘円と特異姿勢の連続解は標本探索であり、大域最適の保証はない。部分拘束も数値探索となる。

    fixed_joints holds zero-based indices at their exact start_rad value (zero by default).
    A (3,) tip_pose selects position only. Pose validation uses the rounding tolerance of arm_ik_numeric.
    姿勢入力の丸め誤差は arm_ik_numeric と同じ許容幅で検査する。
    task_mask can select individual world translation and rotation-vector components.
    Every candidate is rechecked against pos_tol_m, ang_tol_rad and the joint limits. A failed
    search gives reached=False, NaN angles/cost/torque, and an empty candidates list. Sampled misses are
    described as non-exhaustive in note.
    許容誤差と全関節の範囲を再検査する。解が見つからない場合は reached=False。標本探索の失敗は note に明記する。

    candidates are sorted by cost and include the signed torque, travelled angle norm and both cost parts.
    runner_up and cost_lead compare the first two in cost order. A positive near_cost_slack selects the least
    travelling candidate within that absolute cost of the best.候補の内訳・次点との費用差・始点に近い姿勢を返す。

    ``reasons`` は決まらなかった答えの理由の並びで、全部決まれば空。``fullseye.explain_result(result)`` で文になる。
    ``reasons`` lists why an answer is undecided and is empty when nothing is left open.
    ``fullseye.explain_result(result, lang="en")`` puts it into words.
    """
    arm, load = _load(arm, masses_kg, com_m, payload_kg, payload_com_m, g_mps2)
    cost_args = _cost_inputs(arm, load, torque_scale_Nm, motion_weight, start_rad)
    scale, _, near = cost_args
    pos_tol = _ak._positive("pos_tol_m", pos_tol_m)
    ang_tol = _ak._positive("ang_tol_rad", ang_tol_rad)
    slack = float(_ak._finite("near_cost_slack", near_cost_slack, ()))
    if slack < 0:
        raise ValueError("near_cost_slack must be nonnegative")
    goal, mask = _target_pose(tip_pose, task_mask)
    limits = arm["limits"].copy()
    if not np.isfinite(limits).all() or (limits[:, 0] >= limits[:, 1]).any():
        raise ValueError("least_effort_pose requires finite increasing joint limits")
    free = np.ones(arm["n"], dtype=bool)
    for j in () if fixed_joints is None else fixed_joints:
        if isinstance(j, (bool, np.bool_)) or not isinstance(j, (int, np.integer)) or not 0 <= j < arm["n"]:
            raise ValueError("fixed_joints must contain valid zero-based joint indices")
        free[j] = False
    lock_ok = ((near >= limits[:, 0]) & (near <= limits[:, 1]) | free).all()
    limits[~free] = near[~free, None]
    n = arm["n"]
    lock_tol = min(pos_tol / _ak._char_length(arm), ang_tol) / 4
    sampled = False
    if not lock_ok:
        q, note = np.empty((0, n)), "A fixed joint is outside its limits"
    elif not free.any():
        q, note = near[None], "All joints held at the supplied posture"
    elif mask.all() and n == 6:
        q, sampled = _six_candidates(arm, goal, limits, load, cost_args, lock_tol)
        note = ("Geometric branches and legal turns, with a sampled singular family" if sampled else
                "Geometric branches and all legal turns")
    elif mask.all() and n == 7:
        q = _circle_candidates(arm, goal, limits, load, cost_args, lock_tol)
        sampled = True
        note = "Elbow-circle branch sweep with local refinement. The cost minimum is approximate"
    else:
        q = _numeric_candidates(arm, goal, mask, limits, load, cost_args, pos_tol, ang_tol)
        sampled = True
        note = "Sampled numerical IK. The cost minimum is approximate"
    if lock_ok and free.any():
        q = np.vstack((q, near))
    q = q[np.isfinite(q).all(axis=1) & ((q >= limits[:, 0]) & (q <= limits[:, 1])).all(axis=1)]
    _, unique = np.unique(np.round(q, decimals=12), axis=0, return_index=True)
    q = q[np.sort(unique)]
    axes, links, tip = _ak._forward(arm, q)
    d, a = _pose_errors(goal, tip, mask)
    valid = (d <= pos_tol) & (a <= ang_tol)
    q, d, a = q[valid], d[valid], a[valid]
    tau = _torque(axes[valid], links[valid], tip[valid], load)
    cost, gravity, movement, motion = _parts(q, tau, *cost_args)
    rows = [
        {"q_rad": q[i], "cost": float(cost[i]), "gravity_part": float(gravity[i]), "motion_part": float(movement[i]),
         "motion_rad": float(motion[i]), "torque_Nm": tau[i], "position_error_m": float(d[i]), "angle_error_rad": float(a[i])}
        for i in np.argsort(cost, kind="stable") if np.isfinite(cost[i])
    ]
    if not rows:
        reasons = []
        for j in np.flatnonzero(~free & ((near < arm["limits"][:, 0]) | (near > arm["limits"][:, 1]))):
            lower, upper = arm["limits"][j]
            reasons.append(reason("lock_outside_range", "reached", joint=int(j), value=float(near[j]),
                                  lower=float(lower), upper=float(upper)))
        if not reasons:
            reasons.append(reason("no_posture_found" if sampled else "no_posture", "reached"))
        if sampled:
            note = "Search was not exhaustive. " + note
        return {"reached": False, "q_rad": np.full(n, np.nan), "cost": math.nan, "gravity_part": math.nan,
                "motion_part": math.nan, "motion_rad": math.nan, "torque_Nm": np.full(n, np.nan),
                "position_error_m": math.nan, "angle_error_rad": math.nan,
                "candidate_count": 0, "candidates": [], "runner_up": None, "cost_lead": None,
                "best_cost": math.nan, "torque_scale_Nm": scale, "note": "No verified posture. " + note,
                "reasons": reasons}
    best = rows[0]
    selected = best if slack == 0 else min(
        (r for r in rows if r["cost"] - best["cost"] <= slack), key=lambda r: r["motion_rad"])
    runner_up = rows[1] if len(rows) > 1 else None
    return {**selected, "reached": True, "candidate_count": len(rows), "candidates": rows, "runner_up": runner_up,
            "cost_lead": None if runner_up is None else runner_up["cost"] - best["cost"],
            "best_cost": best["cost"], "torque_scale_Nm": scale, "note": note, "reasons": []}
