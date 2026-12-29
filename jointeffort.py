"""Choosing an arm's joint angles by effort: the static gravity torque a pose costs, plus how far it moves.

numpy only.

The idea: an arm hanging straight down from the shoulder costs nothing; holding heavy parts away from the body
costs more, and so does moving a long way. Among the joint angles that put the hand at the same position and
orientation (a 7-joint arm has a one-parameter family of them; a 6-joint arm a few separate ones), the cheapest is
chosen.

Arm: revolute joints in standard Denavit-Hartenberg form. Joint i turns frame i-1 into frame i by
``Rz(q_i + theta_offset_i) Tz(d_i) Tx(a_i) Rx(alpha_i)``. Link i (the body moved by joint i) has mass ``masses_kg[i]``
and its centre of mass ``com_m[i]`` in frame i. ``base`` (4, 4) places frame 0 in the world; ``tool`` (4, 4) places the
hand (tool centre) in the last frame. The world's "up" is +z and gravity is ``g_mps2`` downwards. A payload of
``payload_kg`` sits at ``payload_com_m`` in the tool frame.

Gravity torque: the joint torques that hold the arm still, tau = dV/dq with V = sum m g height (N m; positive turns
the joint the positive way). Zero for every joint when every centre of mass lies on the vertical through each joint
axis it hangs from, for example an arm hanging straight down.

Cost: ``sum((tau_i / torque_scale_Nm) ** 2) + motion_weight * sum((q_i - q_start_i) ** 2)``.
``torque_scale_Nm`` defaults to g times the total mass (arm and payload) times the arm's reach, about the largest
torque a fully stretched arm could need; ``q_start_rad`` defaults to the zero angles; ``motion_weight`` is per rad
squared.

Ops:
  * ``arm_chain(dh, masses_kg, com_m, *, joint_limits_rad=None, base=None, tool=None)``: checked arm description.
  * ``arm_forward(chain, q_rad)``: frames, hand pose, centres of mass (q may carry leading batch axes).
  * ``gravity_torque(chain, q_rad, *, payload_kg=0.0, payload_com_m=(0, 0, 0), g_mps2=9.80665)``.
  * ``effort_cost(chain, q_rad, ...)``: the cost and its parts.
  * ``ik_solve(chain, target, q_init_rad, *, task_mask=None, fixed_joints=None, ...)``: damped least squares to a
    hand pose (or a part of it), from one or many starting angles.
  * ``least_effort_pose(chain, target, ...)``: many starts, then for a redundant arm a descent of the cost that keeps
    the hand on the target; returns the cheapest pose and the other poses found.
"""
from __future__ import annotations

import math

import numpy as np

G_STANDARD = 9.80665


# ---------------------------------------------------------------- checks
def _finite(a, name, op, shape=None):
    a = np.asarray(a, dtype=np.float64)
    if shape is not None and a.shape != shape:
        raise ValueError("%s: %s must have shape %s, got %s" % (op, name, shape, a.shape))
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be finite" % (op, name))
    return a


def _rigid(T, name, op):
    T = _finite(T, name, op, (4, 4))
    R = T[:3, :3]
    if (np.abs(R @ R.T - np.eye(3)).max() > 1e-9 or abs(np.linalg.det(R) - 1) > 1e-9
            or np.abs(T[3] - [0, 0, 0, 1]).max() > 0):
        raise ValueError("%s: %s must be a rigid transform (rotation and translation)" % (op, name))
    return T


def arm_chain(dh, masses_kg, com_m, *, joint_limits_rad=None, base=None, tool=None):
    """Check and pack an arm. ``dh`` (n, 4): a_m, alpha_rad, d_m, theta_offset_rad per joint."""
    op = "arm_chain"
    dh = _finite(dh, "dh", op)
    if dh.ndim != 2 or dh.shape[1] != 4 or dh.shape[0] < 1:
        raise ValueError("arm_chain: dh must have shape (n, 4) with n >= 1")
    n = dh.shape[0]
    m = _finite(masses_kg, "masses_kg", op, (n,))
    if np.any(m < 0):
        raise ValueError("arm_chain: masses_kg must be >= 0")
    c = _finite(com_m, "com_m", op, (n, 3))
    if joint_limits_rad is None:
        lim = np.tile([-math.pi, math.pi], (n, 1))
    else:
        lim = _finite(joint_limits_rad, "joint_limits_rad", op, (n, 2))
        if np.any(lim[:, 0] >= lim[:, 1]):
            raise ValueError("arm_chain: each joint limit needs low < high")
    B = np.eye(4) if base is None else _rigid(base, "base", op)
    T = np.eye(4) if tool is None else _rigid(tool, "tool", op)
    reach = float(np.sum(np.hypot(dh[:, 0], dh[:, 2])) + np.linalg.norm(T[:3, 3]))
    return {"dh": dh, "masses_kg": m, "com_m": c, "joint_limits_rad": lim, "base": B, "tool": T, "n": n,
            "reach_m": reach}


# ---------------------------------------------------------------- kinematics
def _dh_mats(dh, q):
    a, al, d, off = dh.T
    th = q + off
    ct, st = np.cos(th), np.sin(th)
    ca, sa = np.cos(al), np.sin(al)
    A = np.zeros(q.shape + (4, 4))
    A[..., 0, 0] = ct
    A[..., 0, 1] = -st * ca
    A[..., 0, 2] = st * sa
    A[..., 0, 3] = a * ct
    A[..., 1, 0] = st
    A[..., 1, 1] = ct * ca
    A[..., 1, 2] = -ct * sa
    A[..., 1, 3] = a * st
    A[..., 2, 1] = sa
    A[..., 2, 2] = ca
    A[..., 2, 3] = d
    A[..., 3, 3] = 1
    return A


def _forward(ch, q):
    n = ch["n"]
    A = _dh_mats(ch["dh"], q)
    F = np.empty(q.shape[:-1] + (n + 1, 4, 4))
    F[..., 0, :, :] = ch["base"]
    for i in range(n):
        F[..., i + 1, :, :] = F[..., i, :, :] @ A[..., i, :, :]
    hand = F[..., n, :, :] @ ch["tool"]
    com = np.einsum("...kij,kj->...ki", F[..., 1:, :3, :3], ch["com_m"]) + F[..., 1:, :3, 3]
    return F, hand, com


def _q(ch, q_rad, op):
    q = _finite(q_rad, "q_rad", op)
    if q.shape[-1:] != (ch["n"],):
        raise ValueError("%s: q_rad must end in %d joint angles" % (op, ch["n"]))
    return q


def arm_forward(chain, q_rad):
    """Frames (..., n+1, 4, 4) of the base and every joint, the hand pose (..., 4, 4) and the links' centres of mass
    (..., n, 3) in the world."""
    q = _q(chain, q_rad, "arm_forward")
    F, hand, com = _forward(chain, q)
    return {"frames": F, "hand": hand, "com_world_m": com}


def _jac_point(F, p, upto):
    """Linear Jacobian (..., 3, n) of a world point p (..., 3) carried by the body after joint *upto* (joints
    0..upto move it)."""
    n = F.shape[-3] - 1
    z = F[..., :n, :3, 2]
    o = F[..., :n, :3, 3]
    J = np.cross(z, p[..., None, :] - o)
    J[..., upto + 1:, :] = 0
    return np.swapaxes(J, -1, -2)


def _payload(payload_kg, payload_com_m, op):
    pk = float(_finite(payload_kg, "payload_kg", op, ()))
    if pk < 0:
        raise ValueError("%s: payload_kg must be >= 0" % op)
    return pk, _finite(payload_com_m, "payload_com_m", op, (3,))


def _gtorque(ch, q, pk, pc, g):
    F, hand, com = _forward(ch, q)
    n = ch["n"]
    up = np.array([0.0, 0.0, 1.0])
    tau = np.zeros(q.shape)
    for j in range(n):
        if ch["masses_kg"][j] > 0:
            tau += ch["masses_kg"][j] * g * np.einsum("...ij,i->...j", _jac_point(F, com[..., j, :], j), up)
    if pk > 0:
        p = np.einsum("...ij,j->...i", hand[..., :3, :3], pc) + hand[..., :3, 3]
        tau += pk * g * np.einsum("...ij,i->...j", _jac_point(F, p, n - 1), up)
    return tau


def gravity_torque(chain, q_rad, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=G_STANDARD):
    """Joint torques (..., n) in N m that hold the arm and payload still against gravity (dV/dq)."""
    op = "gravity_torque"
    q = _q(chain, q_rad, op)
    pk, pc = _payload(payload_kg, payload_com_m, op)
    g = float(_finite(g_mps2, "g_mps2", op, ()))
    if g < 0:
        raise ValueError("gravity_torque: g_mps2 must be >= 0")
    return _gtorque(chain, q, pk, pc, g)


def potential_energy(chain, q_rad, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=G_STANDARD):
    """V = sum m g z (J) of the links and payload; gravity_torque is its gradient."""
    op = "potential_energy"
    q = _q(chain, q_rad, op)
    pk, pc = _payload(payload_kg, payload_com_m, op)
    g = float(_finite(g_mps2, "g_mps2", op, ()))
    F, hand, com = _forward(chain, q)
    V = g * np.einsum("k,...k->...", chain["masses_kg"], com[..., 2])
    p = np.einsum("...ij,j->...i", hand[..., :3, :3], pc) + hand[..., :3, 3]
    return V + pk * g * p[..., 2]


def _cost_parts(ch, q, pk, pc, g, scale, w, q0):
    tau = _gtorque(ch, q, pk, pc, g)
    gp = np.sum((tau / scale) ** 2, -1)
    mp = w * np.sum((q - q0) ** 2, -1)
    return gp + mp, gp, mp, tau


def _cost_args(ch, payload_kg, payload_com_m, g_mps2, torque_scale_Nm, motion_weight, q_start_rad, op):
    pk, pc = _payload(payload_kg, payload_com_m, op)
    g = float(_finite(g_mps2, "g_mps2", op, ()))
    if g < 0:
        raise ValueError("%s: g_mps2 must be >= 0" % op)
    if torque_scale_Nm is None:
        scale = g * (float(ch["masses_kg"].sum()) + pk) * ch["reach_m"]
        if scale <= 0:
            scale = 1.0
    else:
        scale = float(_finite(torque_scale_Nm, "torque_scale_Nm", op, ()))
        if scale <= 0:
            raise ValueError("%s: torque_scale_Nm must be > 0" % op)
    w = float(_finite(motion_weight, "motion_weight", op, ()))
    if w < 0:
        raise ValueError("%s: motion_weight must be >= 0" % op)
    q0 = np.zeros(ch["n"]) if q_start_rad is None else _finite(q_start_rad, "q_start_rad", op, (ch["n"],))
    return pk, pc, g, scale, w, q0


def effort_cost(chain, q_rad, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=G_STANDARD,
                torque_scale_Nm=None, motion_weight=0.01, q_start_rad=None):
    """The cost of joint angles: {cost, gravity_part, motion_part, torque_Nm, torque_scale_Nm}."""
    op = "effort_cost"
    q = _q(chain, q_rad, op)
    args = _cost_args(chain, payload_kg, payload_com_m, g_mps2, torque_scale_Nm, motion_weight, q_start_rad, op)
    c, gp, mp, tau = _cost_parts(chain, q, *args)
    return {"cost": c, "gravity_part": gp, "motion_part": mp, "torque_Nm": tau, "torque_scale_Nm": args[3]}


# ---------------------------------------------------------------- inverse kinematics
def _target(target, op):
    t = _finite(target, "target", op)
    if t.shape == (4, 4):
        return _rigid(t, "target", op)
    if t.shape == (3,):
        T = np.eye(4)
        T[:3, 3] = t
        return T
    raise ValueError("%s: target must be a (4, 4) hand pose or a (3,) hand position" % op)


def _rot_log(R):
    """Rotation vector of R (..., 3, 3)."""
    tr = np.clip((np.trace(R, axis1=-2, axis2=-1) - 1) / 2, -1.0, 1.0)
    ang = np.arccos(tr)
    v = np.stack([R[..., 2, 1] - R[..., 1, 2], R[..., 0, 2] - R[..., 2, 0], R[..., 1, 0] - R[..., 0, 1]], -1)
    s = np.sin(ang)
    small = s < 1e-6
    k = np.where(small, 0.5, ang / np.where(small, 1.0, 2 * s))
    out = v * k[..., None]
    near_pi = small & (ang > 1.0)
    if np.any(near_pi):                     # R ~ 2 a a^T - I: the axis from the largest column of (R + I) / 2
        S = ((R + np.eye(3)) / 2).reshape(-1, 3, 3)
        d = np.diagonal(S, axis1=-2, axis2=-1)
        i = np.argmax(d, -1)
        col = S[np.arange(len(S)), :, i] / np.sqrt(np.maximum(d[np.arange(len(S)), i], 1e-300))[:, None]
        out = np.where(near_pi[..., None], col.reshape(out.shape) * ang[..., None], out)
    return out


def _pose_error(hand, T):
    ep = T[:3, 3] - hand[..., :3, 3]
    R = T[:3, :3] @ np.swapaxes(hand[..., :3, :3], -1, -2)        # rotation still to apply, in the world
    return np.concatenate([ep, _rot_log(R)], -1)


def _jac_hand(F, hand):
    n = F.shape[-3] - 1
    z = F[..., :n, :3, 2]
    o = F[..., :n, :3, 3]
    Jv = np.cross(z, hand[..., None, :3, 3] - o)
    return np.concatenate([np.swapaxes(Jv, -1, -2), np.swapaxes(z, -1, -2)], -2)


def _ik(ch, T, q, mask, free, iters, damping, pos_tol, ang_tol, clamp):
    lim = ch["joint_limits_rad"]
    q = q.copy()
    for _ in range(iters):
        F, hand, _ = _forward(ch, q)
        e = _pose_error(hand, T)[..., mask]
        J = _jac_hand(F, hand)[..., mask, :][..., :, free]
        JJt = J @ np.swapaxes(J, -1, -2) + (damping ** 2) * np.eye(J.shape[-2])
        dq = (np.swapaxes(J, -1, -2) @ np.linalg.solve(JJt, e[..., None]))[..., 0]
        nrm = np.abs(dq).max(-1, keepdims=True)
        dq = dq * np.minimum(1.0, clamp / np.maximum(nrm, 1e-300))
        q[..., free] = np.clip(q[..., free] + dq, lim[free, 0], lim[free, 1])
    F, hand, _ = _forward(ch, q)
    e = _pose_error(hand, T)
    pe = np.linalg.norm(e[..., :3] * mask[:3], axis=-1)
    ae = np.linalg.norm(e[..., 3:] * mask[3:], axis=-1)
    return q, pe, ae, (pe <= pos_tol) & (ae <= ang_tol)


def _mask(task_mask, pos_only, op):
    if task_mask is None:
        return np.array([True] * 3 + [not pos_only] * 3)
    m = np.asarray(task_mask, dtype=bool)
    if m.shape != (6,) or not m.any():
        raise ValueError("%s: task_mask must be 6 booleans (x, y, z, rx, ry, rz), at least one true" % op)
    return m


def ik_solve(chain, target, q_init_rad, *, task_mask=None, fixed_joints=None, iterations=200, damping=1e-3,
             position_tol_m=1e-9, angle_tol_rad=1e-9, step_clamp_rad=0.2):
    """Damped least squares from q_init_rad (..., n) to the target. ``task_mask`` picks the parts of the hand pose
    (x, y, z, rx, ry, rz) to match (default: all for a (4, 4) target, the position for a (3,) one);
    ``fixed_joints`` lists joints that keep their starting angle. Returns {q_rad, position_error_m,
    angle_error_rad, reached}."""
    op = "ik_solve"
    T = _target(target, op)
    mask = _mask(task_mask, np.asarray(target).shape == (3,), op)
    q = _q(chain, q_init_rad, op)
    free = np.ones(chain["n"], bool)
    if fixed_joints is not None:
        for j in fixed_joints:
            if not 0 <= int(j) < chain["n"]:
                raise ValueError("ik_solve: fixed joint %r is not a joint" % (j,))
            free[int(j)] = False
    if not free.any():
        raise ValueError("ik_solve: every joint is fixed")
    q, pe, ae, ok = _ik(chain, T, q, mask, free, int(iterations), float(damping), float(position_tol_m),
                        float(angle_tol_rad), float(step_clamp_rad))
    return {"q_rad": q, "position_error_m": pe, "angle_error_rad": ae, "reached": ok}


# ---------------------------------------------------------------- least effort
def _num_grad(f, q, h=1e-6):
    g = np.zeros_like(q)
    for i in range(q.shape[-1]):
        dq = np.zeros(q.shape[-1])
        dq[i] = h
        g[..., i] = (f(q + dq) - f(q - dq)) / (2 * h)
    return g


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def least_effort_pose(chain, target, *, payload_kg=0.0, payload_com_m=(0.0, 0.0, 0.0), g_mps2=G_STANDARD,
                      torque_scale_Nm=None, motion_weight=0.01, q_start_rad=None, task_mask=None, n_starts=64,
                      seed=0, descent_steps=400, position_tol_m=1e-7, angle_tol_rad=1e-7, distinct_rad=1e-3):
    """The cheapest joint angles that put the hand on the target.

    Starts from ``n_starts`` random angles inside the joint limits (and from q_start), solves the hand pose, then,
    where joints are left over (more joints than matched pose parts), walks down the cost inside the poses that
    keep the hand on the target (projected gradient, re-solved after every step). Returns {reached, q_rad, cost,
    gravity_part, motion_part, torque_Nm, torque_scale_Nm, redundancy, candidates (each distinct pose found, the
    cheapest first), note}. An unreachable target gives reached False and NaN values, never a zero cost."""
    op = "least_effort_pose"
    ch = chain
    T = _target(target, op)
    mask = _mask(task_mask, np.asarray(target).shape == (3,), op)
    args = _cost_args(ch, payload_kg, payload_com_m, g_mps2, torque_scale_Nm, motion_weight, q_start_rad, op)
    q0 = args[5]
    n = ch["n"]
    if int(n_starts) < 1:
        raise ValueError("least_effort_pose: n_starts must be >= 1")
    for name, v in (("position_tol_m", position_tol_m), ("angle_tol_rad", angle_tol_rad)):
        if not (math.isfinite(float(v)) and float(v) > 0):
            raise ValueError("least_effort_pose: %s must be > 0" % name)
    rng = np.random.default_rng(int(seed))
    lim = ch["joint_limits_rad"]
    Q = np.vstack([np.clip(q0, lim[:, 0], lim[:, 1])[None],
                   lim[:, 0] + (lim[:, 1] - lim[:, 0]) * rng.random((int(n_starts), n))])
    free = np.ones(n, bool)
    Q, pe, ae, ok = _ik(ch, T, Q, mask, free, 300, 1e-3, position_tol_m, angle_tol_rad, 0.2)
    redundancy = int(n - mask.sum())
    cost = lambda q: _cost_parts(ch, q, *args)[0]
    if redundancy > 0 and ok.any():
        Qd = Q[ok]
        step = np.full(len(Qd), 0.05)
        cur = cost(Qd)
        for _ in range(int(descent_steps)):
            F, hand, _ = _forward(ch, Qd)
            J = _jac_hand(F, hand)[..., mask, :]
            N = np.eye(n) - np.linalg.pinv(J) @ J
            d = -np.einsum("bij,bj->bi", N, _num_grad(cost, Qd))
            dn = np.linalg.norm(d, axis=-1, keepdims=True)
            d = d / np.where(dn > 0, dn, 1.0)
            trial = np.clip(Qd + step[:, None] * d, lim[:, 0], lim[:, 1])
            trial, _, _, tok = _ik(ch, T, trial, mask, free, 30, 1e-6, position_tol_m, angle_tol_rad, 0.05)
            tc = cost(trial)
            better = tok & (tc < cur)
            Qd[better] = trial[better]
            cur[better] = tc[better]
            step = np.where(better, np.minimum(step * 1.5, 0.2), step * 0.5)
            if np.all(step < 1e-9):
                break
        Q[ok] = Qd
    if not ok.any():
        nanv = np.full(n, np.nan)
        return {"reached": False, "q_rad": nanv, "cost": math.nan, "gravity_part": math.nan, "motion_part": math.nan,
                "torque_Nm": nanv, "torque_scale_Nm": args[3], "redundancy": redundancy, "candidates": [],
                "note": "no start reached the target within the tolerances (out of reach or outside the joint limits)"}
    Qk = Q[ok]
    c, gp, mp, tau = _cost_parts(ch, Qk, *args)
    order = np.argsort(c, kind="stable")
    cands = []
    for i in order:
        if all(np.abs(_wrap(Qk[i] - x["q_rad"])).max() > distinct_rad for x in cands):
            cands.append({"q_rad": Qk[i], "cost": float(c[i]), "gravity_part": float(gp[i]),
                          "motion_part": float(mp[i]), "torque_Nm": tau[i]})
    b = cands[0]
    note = ("redundant arm: the cost was walked down inside the hand-on-target poses" if redundancy > 0 else
            "no joints left over: the cheapest of the separate solutions found")
    return {"reached": True, "q_rad": b["q_rad"], "cost": b["cost"], "gravity_part": b["gravity_part"],
            "motion_part": b["motion_part"], "torque_Nm": b["torque_Nm"], "torque_scale_Nm": args[3],
            "redundancy": redundancy, "candidates": cands, "note": note}
