# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Continuous families of inverse solutions for ``jointeffort``. ``jointeffort`` だけが使う逆解の連続した族。

``arm_ik`` and ``arm_ik_pen`` keep the arithmetic of ``armkin``: among equally good
postures the last bit decides which one is returned, so this variant stays separate.
同じ良さの姿勢では最後の 1 ビットで選ばれる解が変わるため、公開済みの ``armkin`` の計算とは分けておく。
"""
from __future__ import annotations

import math

import numpy as np
from armkin import (
    _OK,
    _SINGULAR,
    _UNREACHABLE,
    _acos,
    _char_length,
    _forward,
    _meet,
    _rot,
    _turn,
    _z_to,
)

_POLE_EPS = 128 * np.finfo(float).eps


def _three_angles(R, first, middle, last, sign, tol, free_first=0.0):
    """Factor three axis rotations, including a free first angle at a pole. 三軸の回転に分け、極では第一角を指定。"""
    image = R @ last
    fm, lm = float(first @ middle), float(last @ middle)
    A = float(first @ last) - fm * lm
    B = float(first @ np.cross(middle, last))
    phase = math.atan2(B, A)
    if max(abs(fm), abs(lm)) < 1e-14:
        # The transverse component retains precision at both poles. 両極でも横成分の桁を保つ。
        sine = np.linalg.norm(np.cross(first, image), axis=-1)
        d = np.arctan2(sine, image @ first)
    else:
        d = _acos((image @ first - fm * lm) / math.hypot(A, B))
        sine = np.abs(np.sin(d))
    y = phase + sign * d
    Rm = _rot(middle, y)
    x, radius = _turn(first, Rm @ last, image)
    x = np.where(radius <= _POLE_EPS, free_first, x)
    # Recover the last angle from the residual, avoiding a second ill-conditioned angle at a pole.
    # 残りの回転から最後の角度を求め、極で二度不安定な角度を計算するのを避ける。
    probe = np.cross(last, np.eye(3)[np.argmin(np.abs(last))])
    remaining = np.swapaxes(_rot(first, x) @ Rm, -1, -2) @ R
    z, _ = _turn(last, probe, remaining @ probe)
    return x, y, z, (radius < tol) | (sine < tol), np.isnan(d)


def _closed_form(arm: dict, st: dict, T: np.ndarray, tol: float, *, swivel=None, families=None) -> tuple[np.ndarray, np.ndarray]:
    """All branches: q (N, 8, 6) and codes (N, 8). Branch bits: 4 = shoulder, 2 = wrist, 1 = elbow."""
    N = len(T)
    o, w, W = st["o"], st["w"], st["W"]
    L = _char_length(arm)
    G = T @ np.linalg.inv(st["M"])                     # the motion of the arm from q = 0, in the base frame
    code = np.zeros((N, 8), np.int8)
    q = np.empty((N, 8, 6))
    shoulder, wrist, elbow = (np.array([(b >> k) & 1 for b in range(8)]) * 2.0 - 1.0 for k in (2, 1, 0))
    # joint 1: the coordinate of W along axis 2 is not changed by the joints after joint 1
    p = np.einsum("nij,j->ni", G[:, :3, :3], W) + G[:, :3, 3] - o[0]
    ex = np.cross(w[1], w[0])
    px, py = p @ ex, p @ w[1]
    c = float((W - o[0]) @ w[1])
    r = np.hypot(px, py)
    lost = r < tol * L
    a = _acos(c / np.where(lost, 1.0, r))
    # rotating by -q1 takes the angle psi of (px, py) to psi - q1 (ex, w1, w0 is right-handed: ex x w1 = w0)
    sgn = float(np.cross(ex, w[1]) @ w[0])
    psi = np.arctan2(py, px)
    q[:, :, 0] = sgn * (psi[:, None] - (math.pi / 2 + shoulder * a[:, None]))
    if swivel is not None:
        q[lost, :, 0] = np.asarray(swivel)[lost, None] if abs(c) < tol * L else np.nan
    # the two answers for joint 1 fall together: W lies at the closest distance to axis 1
    edge1 = np.abs(np.sin(a)) < tol
    code[lost | edge1] = _SINGULAR
    code[np.isnan(a) & ~lost] = _UNREACHABLE
    R1 = _rot(w[0], -q[:, :, 0])
    R = R1 @ G[:, None, :3, :3]                        # motion with joint 1 taken away
    t = np.einsum("nbij,nj->nbi", R1, G[:, :3, 3] - o[0]) + o[0]

    def three(Rw, sign):
        """Rw = Rot(first, x) Rot(w5, y) Rot(w6, z) -> x, y, z, singular, unreachable."""
        free_first = 0.0 if swivel is None else np.asarray(swivel)[:, None]
        return _three_angles(Rw, st["first"], w[4], w[5], sign, tol, free_first)

    def planar(P, elbow_sign):
        """P = Rot(w2, q2 about o2) Rot(w3, q3 about o3) V, both axes parallel -> q2, q3."""
        flat = np.eye(3) - np.outer(w[1], w[1])
        u, v = flat @ (o[2] - o[1]), flat @ (V - o[2])
        lu, lv = float(np.linalg.norm(u)), float(np.linalg.norm(v))
        if min(lu, lv) < 1e-9 * L:
            raise ValueError("arm_ik: two of the axes 2, 3 and the wrist fall together; there is no elbow")
        D = (P - o[1]) @ flat
        d2 = np.sum(D * D, axis=-1)
        h = _acos((d2 - lu * lu - lv * lv) / (2 * lu * lv))
        s3 = 1.0 if float(w[1] @ w[2]) > 0 else -1.0
        start = math.atan2(float(np.cross(u, v) @ w[1]), float(u @ v))
        about = elbow_sign * h - start                # angle about w2 / 第2軸まわりの角度
        k = _rot(w[1], about) @ v + u
        q2, away = _turn(w[1], k, D)
        folded = away <= _POLE_EPS * L
        if swivel is not None:
            q2 = np.where(folded, np.asarray(swivel)[:, None], q2)
        return q2, s3 * about, (np.abs(np.sin(h)) < tol) | (away < tol * L), np.isnan(h), folded

    ur = st["kind"] == "ur"
    P = R @ W + t                                     # the wrist intersection / 手首軸の交点
    if ur:
        Rw = R
        x, q[:, :, 4], q[:, :, 5], sw, uw = three(R, wrist)
        back = R @ np.swapaxes(_rot(w[4], q[:, :, 4]) @ _rot(w[5], q[:, :, 5]), -1, -2)
        V = o[3]                                       # W is fixed by joints 5 and 6
        q[:, :, 1], q[:, :, 2], se, ue, folded = planar(back @ (V - W) + P, elbow)
        s3, s4 = (1.0 if float(w[1] @ w[k]) > 0 else -1.0 for k in (2, 3))
        q[:, :, 3] = s4 * (x - q[:, :, 1] - s3 * q[:, :, 2])
    else:
        V = W
        q[:, :, 1], q[:, :, 2], se, ue, folded = planar(P, elbow)
        Rw = np.swapaxes(_rot(w[1], q[:, :, 1]) @ _rot(w[2], q[:, :, 2]), -1, -2) @ R
        q[:, :, 3], q[:, :, 4], q[:, :, 5], sw, uw = three(Rw, wrist)
    if families is not None:
        # For a single target with a free wrist angle, retain the fixed geometry and vary only the coupled angles.
        # 手首角が自由な単一目標では固定の幾何を保存し、連動する角だけを変える。
        image = Rw[0] @ w[5]
        pole = (np.linalg.norm(np.cross(st["first"], image), axis=-1) <= _POLE_EPS) & ~lost[0]
        if ur:
            fold = folded[0] & ~pole
        else:
            fold = folded[0]
        families["other"] = np.flatnonzero(fold | (lost[0] & (abs(c) <= tol * L)))
        slots = np.arange(len(pole))
        indices = np.flatnonzero(pole & (((slots & 2) == 0) | ~pole[slots ^ 2]))
        if len(indices):
            sign = np.sign(image[indices] @ st["first"])
            base = q[0, indices]

            def wrist_family(phase, branch):
                angle, branch = np.broadcast_arrays(phase, branch)
                out = base[branch].copy()
                out[..., 3] = angle
                out[..., 5] -= sign[branch] * angle
                if ur:
                    centred = _rot(w[1], angle) @ (V - W) + P[0, indices[branch]]
                    out[..., 1], out[..., 2], _, _, _ = planar(centred, elbow[indices[branch]])
                    out[..., 3] = s4 * (angle - out[..., 1] - s3 * out[..., 2])
                return out

            families["wrist"] = (wrist_family, base[:, 5], sign)
            if ur:
                def wrist_lock_phases(joint, angle):
                    """Crossings of a locked planar joint. 固定した平面関節角を通る位相。"""
                    axis = w[1]
                    flat = np.eye(3) - np.outer(axis, axis)
                    u, v = flat @ (o[2] - o[1]), flat @ (V - o[2])
                    centre = (P[0, indices] - o[1]) @ flat
                    offset = flat @ (V - W)
                    # The lock gives |centre + Rot(axis, phase) offset| = radius.
                    # 固定角を代入すると、回転する偏位を含む距離の式になる。
                    if joint == 1:
                        centre -= _rot(axis, angle) @ u
                        radius = np.linalg.norm(v)
                    elif joint == 2:
                        radius = np.linalg.norm(u + _rot(axis, s3 * angle) @ v)
                    else:
                        offset -= _rot(axis, -s4 * angle) @ v
                        radius = np.linalg.norm(u)
                    return _phase_roots(2 * (centre @ offset), 2 * (centre @ np.cross(axis, offset)),
                                        radius**2 - (centre**2).sum(axis=1) - offset @ offset)

                families["wrist_lock_phases"] = wrist_lock_phases
    free = code == _OK
    code[free & (sw | se)] = _SINGULAR
    code[free & (uw | ue)] = _UNREACHABLE
    return q, code


def _phase_roots(a, b, c):
    """Roots of a cos(t) + b sin(t) = c. 一次の三角方程式の解。"""
    radius = np.hypot(a, b)
    use = (radius > 32 * np.finfo(float).eps) & (np.abs(c) <= radius + 1e-14)
    offset = np.arctan2(b[use], a[use])
    delta = np.arccos(np.clip(c[use] / radius[use], -1.0, 1.0))
    return np.r_[offset - delta, offset + delta]


class _ElbowCircle:
    """Eight IK branches over the elbow circle of a spherical shoulder and wrist. 球状肩・手首の肘円の八分枝。"""

    def __init__(self, arm, target):
        axes, _, home = _forward(arm, np.zeros((1, 7)))
        o, w = axes[0, :, :3, 3], axes[0, :, :3, 2]
        length_tol = 1e-9 * _char_length(arm)
        S = _meet(o[0], w[0], o[1], w[1], length_tol)
        W = _meet(o[4], w[4], o[5], w[5], length_tol)
        message = "least_effort_pose: a seven-joint elbow circle requires a spherical shoulder and wrist and a centred elbow"
        if S is None or W is None or np.abs(np.sum(w[:-1] * w[1:], axis=1)).max() > 1e-9:
            raise ValueError(message)
        E = o[3] + ((S - o[3]) @ w[3]) * w[3]
        upper, fore = np.linalg.norm(E - S), np.linalg.norm(W - E)
        if (min(upper, fore) <= length_tol or
                max(np.linalg.norm(np.cross(E - S, w[2])), np.linalg.norm(np.cross(W - E, w[4])),
                    np.linalg.norm(np.cross(S - o[2], w[2])), np.linalg.norm(np.cross(W - o[6], w[6]))) > length_tol):
            raise ValueError(message)

        G = target @ np.linalg.inv(home[0])
        delta = G[:3, :3] @ W + G[:3, 3] - S
        distance = np.linalg.norm(delta)
        inner, outer = abs(upper - fore), upper + fore
        self.possible = distance > length_tol and inner - length_tol <= distance <= outer + length_tol
        if not self.possible:
            return
        direction = delta / distance
        d = np.clip(distance, inner, outer)
        roundoff = _POLE_EPS * outer
        if d - inner <= roundoff and inner > 0:
            d = inner
        if outer - d <= roundoff:
            d = outer
        self.extended = d == outer
        # Heron's formula retains the radius near a straight or fully folded elbow.
        # ヘロンの公式は伸び切った肘や折り畳んだ肘の近くでも半径を保つ。
        radius = math.sqrt(max((outer - d) * (outer + d) * (d - inner) * (d + inner), 0.0)) / (2 * d)
        along = (d * d + (upper - fore) * outer) / (2 * d)
        side = _z_to(direction)[:, 0]
        u = (along * direction + radius * side) / upper
        tangent = (radius * direction - along * side) / upper
        basis = np.column_stack((u, tangent, np.cross(u, tangent)))
        U, V = (E - S) / upper, (W - E) / fore
        bend_axis = np.cross(w[3], U)
        signs = np.array([-1.0, 1.0])
        bend = math.atan2(radius * d, along * (d - along) - radius * radius)
        self.elbows = signs * bend - math.atan2(bend_axis @ V, U @ V)
        self.axes = w
        self.shoulder = np.stack([basis @ np.stack([U, s * bend_axis, np.cross(U, s * bend_axis)]) for s in signs])
        self.back = _rot(w[3], -self.elbows)
        self.goal = G[:3, :3]
        self.direction = direction
        self.shoulder_point = S
        self.side = side
        self.elbow_offset = (E - o[3]) @ w[3]

    def phase(self, joint_pose):
        """Phase of an elbow point. 肘の位置を円周上の角度で表す。"""
        p = joint_pose[:3, 3] + self.elbow_offset * joint_pose[:3, 2] - self.shoulder_point
        return math.atan2(p @ np.cross(self.direction, self.side), p @ self.side)

    def rotations(self, phase, bend):
        shoulder = _rot(self.direction, phase) @ self.shoulder[bend]
        wrist = self.back[bend] @ np.swapaxes(shoulder, -1, -2) @ self.goal
        return shoulder, wrist

    def joints(self, phase, branch):
        """Angles for pairs of phases and branch indices. 円周角と分枝番号の組の関節角。"""
        phase, branch = np.broadcast_arrays(phase, branch)
        bend, shoulder_sign, wrist_sign = branch // 4, 2 * ((branch // 2) % 2) - 1, 2 * (branch % 2) - 1
        shoulder, wrist = self.rotations(phase, bend)
        w = self.axes
        a, b, c, _, _ = _three_angles(shoulder, *w[:3], shoulder_sign, 0.0)
        e, f, g, _, _ = _three_angles(wrist, *w[4:], wrist_sign, 0.0)
        return np.stack((a, b, c, self.elbows[bend], e, f, g), axis=-1)

    def limit_phases(self, limits, near):
        """Phases crossing a limit or turn seam, and closest approaches to the Euler poles.

        関節限界と回転数の切り替え、およびオイラー角の極に最も近い円周角。
        """
        # Every rotation matrix on the circle is affine in cos(phi) and sin(phi).
        # 円周上の回転行列の各成分は cos(phi) と sin(phi) の一次式。
        orbit = _rot(self.direction, np.array([0.0, math.pi, math.pi / 2]))[:, None] @ self.shoulder
        wrist = self.back @ orbit.swapaxes(-1, -2) @ self.goal
        cuts = np.column_stack((limits, near + math.pi))
        events = []
        poles = []
        for matrices, axes, angles in ((orbit, self.axes[:3], cuts[:3]), (wrist, self.axes[4:], cuts[4:])):
            first, middle, last = axes
            constant = (matrices[0] + matrices[1]) / 2
            components = np.stack((constant, matrices[0] - constant, matrices[2] - constant))
            forward, backward = components @ last, components.swapaxes(-1, -2) @ first
            normals_first = _rot(first, angles[0]) @ middle
            normals_last = _rot(last, -angles[2]) @ middle
            invariant = forward @ first
            middle_at = _rot(middle, angles[1]) @ last @ first
            for (k, a, b), level in ((forward @ normals_first.T, 0), (backward @ normals_last.T, 0),
                                      (invariant[..., None], middle_at)):
                a, b, c = np.broadcast_arrays(a, b, level - k)
                events.append(_phase_roots(a, b, c))
            extrema = np.arctan2(invariant[2], invariant[1])
            poles.extend([extrema, extrema + math.pi])
        return np.concatenate(events), np.concatenate(poles)
