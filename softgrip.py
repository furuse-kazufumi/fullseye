"""softgrip.py -- a soft object between two parallel fingers: how much it flattens and how little force still holds it (provisional).

Units: mm, N, MPa.  The fingers are flat, rigid and wide.  The answer is a static one: no fast movements, no sticky or wet surfaces, and it is
not a safety rating of a gripper.
"""
from __future__ import annotations

import numpy as np

from softbody import soft_equilibrium

__all__ = ["soft_grip"]


def soft_grip(mesh, material, *, squeeze_mm, friction, axis=(1.0, 0.0, 0.0), gravity_mm_s2=(0.0, 0.0, -9806.65), steps=4, max_stress_jump=0.35) -> dict:
    """Squeeze a soft object between two parallel fingers, then let it hang from them.

    Args:
        mesh: result of ``soft_solid_mesh``.  600 to 2,000 nodes are a good size; shorter edges where the fingers touch help most (``refine``).
        material: result of ``soft_material`` with ``density_kg_m3``; ``neo_hookean`` or ``mooney_rivlin``.
        squeeze_mm: how much closer the fingers come after they touch the object, both together.
        friction: friction coefficient between finger and object.
        axis: direction from one finger to the other; must be level (at a right angle to gravity).
        gravity_mm_s2: gravity, or gravity minus the acceleration of the hand.
        steps: load steps of the squeeze: the points of the force curve.
        max_stress_jump: as in ``soft_equilibrium``.

    Returns:
        ``squeeze_curve``: table of ``squeeze_mm``, ``force_n`` (one finger), ``area_mm2`` (one finger), ``max_pressure_mpa``;
        ``grip_force_n`` at the full squeeze, ``weight_n``, ``min_force_n`` = weight / (2 friction), the least force of one finger that holds the
        object, ``min_squeeze_mm`` read from the curve (``None`` when the curve does not reach it), ``safety`` = grip force / least force,
        ``holds``, ``reason`` when it does not, ``sag_mm`` (how far the middle of the object sinks between the fingers), and ``state``: the full result
        of ``soft_equilibrium`` at the end (deformed shape, stress, overlap, friction beyond its limit, force imbalance).
        When the object does not hold, ``state`` is the squeezed shape without gravity.
        Measured: 54 s for 646 nodes on three CPU cores (a ball squeezed by a fifth) and 2 minutes for 1,200 nodes.

    Raises:
        ValueError: no density, no friction, an axis that is not level, or any refusal of ``soft_equilibrium`` during the squeeze.
    """
    a = np.asarray(axis, float)
    g = np.asarray(gravity_mm_s2, float)
    if a.shape != (3,) or not np.all(np.isfinite(a)) or np.linalg.norm(a) == 0:
        raise ValueError("axis must be a direction (x, y, z)")
    if g.shape != (3,) or not np.all(np.isfinite(g)) or np.linalg.norm(g) == 0:
        raise ValueError("gravity_mm_s2 must be 3 finite numbers, not all 0")
    a = a / np.linalg.norm(a)
    if abs(a @ g) > 1e-6 * np.linalg.norm(g):
        raise ValueError("axis must be level (at a right angle to gravity): with tilted fingers one of them carries the object")
    s = float(squeeze_mm)
    mu = float(friction)
    if not (np.isfinite(s) and s > 0):
        raise ValueError("squeeze_mm must be above 0")
    if not (np.isfinite(mu) and mu > 0):
        raise ValueError("friction must be above 0: without friction two fingers cannot hold anything")
    if not isinstance(material, dict) or material.get("density_kg_m3") is None:
        raise ValueError("the material needs density_kg_m3 for the weight")
    X = np.asarray(mesh["nodes"], float)
    P = np.concatenate([X, np.asarray(mesh.get("curved_points", np.zeros((0, 3))), float).reshape(-1, 3)])
    lo, hi = (P @ a).min(), (P @ a).max()
    if s >= hi - lo:
        raise ValueError(f"squeeze_mm={s:g} is not less than the object is thick ({hi - lo:.4g} mm)")
    mid = X.mean(axis=0) - (X.mean(axis=0) @ a) * a

    def fingers(end):
        return [{"shape": "plane", "point_mm": mid + lo * a, "normal": a, "friction": mu, "move": [{"by_mm": 0.5 * s * a, "ramp": (0.0, end)}]},
                {"shape": "plane", "point_mm": mid + hi * a, "normal": -a, "friction": mu, "move": [{"by_mm": -0.5 * s * a, "ramp": (0.0, end)}]}]

    reason = ""
    n = max(int(steps), 2)
    try:
        r = soft_equilibrium(mesh, material, contacts=fingers(0.7), gravity_mm_s2=g, gravity_ramp=(0.7, 1.0), steps=int(np.ceil(n / 0.7)),
                             max_stress_jump=max_stress_jump)
        end = 0.7
    except ValueError as e:
        if "contacts" not in str(e):
            raise
        r = soft_equilibrium(mesh, material, contacts=fingers(1.0), steps=n, max_stress_jump=max_stress_jump)
        end = 1.0
        reason = "the object slips out of the fingers"
    rows = [h for h in r["history"] if h["time"] <= end + 1e-9]
    curve = {"squeeze_mm": np.array([0.0] + [s * h["time"] / end for h in rows]),
             "force_n": np.array([0.0] + [0.5 * (h["contacts"][0]["normal_n"] + h["contacts"][1]["normal_n"]) for h in rows]),
             "area_mm2": np.array([0.0] + [0.5 * (h["contacts"][0]["area_mm2"] + h["contacts"][1]["area_mm2"]) for h in rows]),
             "max_pressure_mpa": np.array([0.0] + [max(c["max_pressure_mpa"] for c in h["contacts"]) for h in rows])}
    weight = float(r["volume_mm3"] * material["density_kg_m3"] * 1e-12 * np.linalg.norm(g))
    need = weight / (2 * mu)
    grip = float(0.5 * (r["contacts"][0]["normal_n"] + r["contacts"][1]["normal_n"]))
    # force grows like squeeze^p between two points of the curve (3/2 for a ball, 1 for a block)
    q, f = curve["squeeze_mm"], curve["force_n"]
    least = None
    if f[-1] >= need:
        k = int(np.searchsorted(f, need))
        if k <= 1:
            p = np.clip(np.log(f[2] / f[1]) / np.log(q[2] / q[1]), 1.0, 2.0) if len(f) > 2 and f[1] > 0 else 1.0
            least = float(q[1] * (need / f[1]) ** (1 / p))
        else:
            least = float(np.exp(np.interp(np.log(need), np.log(f[k - 1:k + 1]), np.log(q[k - 1:k + 1]))))
    down = g / np.linalg.norm(g)
    return {"squeeze_curve": curve, "grip_force_n": grip, "weight_n": weight, "min_force_n": need, "min_squeeze_mm": least,
            "safety": grip / need, "holds": not reason, "reason": reason, "sag_mm": float(r["mean_displacement_mm"] @ down) if not reason else None,
            "state": r}
