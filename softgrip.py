"""softgrip.py -- a soft object between two parallel fingers: how much it flattens and how little force still holds it (provisional).

Units: mm, N, MPa.  The fingers are flat, rigid and wide.  The answer is a static one: no fast movements, no sticky or wet surfaces, and it is
not a safety rating of a gripper.
"""
from __future__ import annotations

import numpy as np

from softbody import _check_gravity_unit, _Body, _equilibrium

__all__ = ["soft_grip"]


def soft_grip(mesh, material, *, squeeze_mm, friction, axis=(1.0, 0.0, 0.0), gravity_mm_s2=(0.0, 0.0, -9806.65), steps=4, max_stress_jump=0.35) -> dict:
    """柔らかい物を平行な 2 本の指でつまみ、つぶれ・握る力・落とさない最小の力を返す。

    Squeeze a soft object between two parallel fingers, then let it hang from them.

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
        ``grip_force_n`` at the full squeeze (both without the part at single points, ``point_n`` of ``soft_equilibrium``), ``weight_n``, ``min_force_n`` = weight / (2 friction), the least force of one finger that holds the
        object, ``min_squeeze_mm`` read from the curve (``None`` when the curve does not reach it), ``safety`` = grip force / least force,
        ``holds``, ``reason`` when it does not, ``sag_mm`` (how far the middle of the object sinks between the fingers), and ``state``: the full result
        of ``soft_equilibrium`` at the end (deformed shape, stress, overlap, friction beyond its limit, force imbalance).
        When the object does not hold, ``state`` is the squeezed shape without gravity; its ``stable`` can be false when only a few nodes touch.
        Measured: 54 s for 646 nodes on three CPU cores (a ball squeezed by a fifth) and 2 minutes for 1,200 nodes.
        In that example the ball overlaps a finger by up to 0.14 mm at a squeeze of 6 mm (2.3 %); ``state["contacts"]`` gives the number for every call.

    Raises:
        ValueError: no density, no friction, an axis that is not level, or any refusal of ``soft_equilibrium`` during the squeeze.

    呼び出し例 / call example::

        import softbody, softgrip, softmesh
        block = softmesh.soft_box_mesh((10, 10, 10), (2, 2, 2))
        foam = softbody.soft_material("neo_hookean", young_mpa=0.05, poisson=0.45, density_kg_m3=2000, source="example value")
        r = softgrip.soft_grip(block, foam, squeeze_mm=0.5, friction=0.5, steps=2)
        assert r["holds"] and abs(r["min_force_n"] - r["weight_n"] / (2 * 0.5)) < 1e-12
    """
    a = np.asarray(axis, float)
    g = np.asarray(gravity_mm_s2, float)
    if a.shape != (3,) or not np.all(np.isfinite(a)) or np.linalg.norm(a) == 0:
        raise ValueError("axis must be a direction (x, y, z)")
    if g.shape != (3,) or not np.all(np.isfinite(g)) or np.linalg.norm(g) == 0:
        raise ValueError("gravity_mm_s2 must be 3 finite numbers, not all 0")
    _check_gravity_unit(g)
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
    if not isinstance(mesh, dict) or "nodes" not in mesh or "tets" not in mesh:
        raise ValueError("mesh must be the result of soft_solid_mesh or soft_box_mesh (a table with nodes and tets)")
    X = np.asarray(mesh["nodes"], float)
    P = np.concatenate([X, np.asarray(mesh.get("curved_points", np.zeros((0, 3))), float).reshape(-1, 3)])
    lo, hi = (P @ a).min(), (P @ a).max()
    if s >= hi - lo:
        raise ValueError(f"squeeze_mm={s:g} is not less than the object is thick ({hi - lo:.4g} mm)")
    mid = X.mean(axis=0) - (X.mean(axis=0) @ a) * a

    def fingers(end):
        return [{"shape": "plane", "point_mm": mid + lo * a, "normal": a, "friction": mu, "move": [{"by_mm": 0.5 * s * a, "ramp": (0.0, end)}]},
                {"shape": "plane", "point_mm": mid + hi * a, "normal": -a, "friction": mu, "move": [{"by_mm": -0.5 * s * a, "ramp": (0.0, end)}]}]

    weight = float(_Body(mesh, material).volume * material["density_kg_m3"] * 1e-12 * np.linalg.norm(g))
    need = weight / (2 * mu)

    def press(cs):                                       # the part at single points depends on the edge length and is mostly too large: not counted
        return 0.5 * sum(c["normal_n"] - c["point_n"] for c in cs)

    def strong_enough(h):                                # before the weight comes on; the force changes little after that
        if abs(h["time"] - 0.7) < 1e-9 and press(h["contacts"]) < 0.9 * need:
            raise ValueError("the contacts press too little to hold the weight")

    reason = ""
    n = max(int(steps), 2)
    try:
        r = _equilibrium(mesh, material, (), (), fingers(0.7), g, (0.7, 1.0), int(np.ceil(n / 0.7)), max_stress_jump, watch=strong_enough)
        end = 0.7
    except ValueError as e:
        if "contacts" not in str(e):
            raise
        # the shape without weight is for the force curve only: with a few touching nodes it can be marked unstable, which is returned, not refused
        r = _equilibrium(mesh, material, (), (), fingers(1.0), None, (0.0, 1.0), n, max_stress_jump, refuse_unstable=False)
        end = 1.0
    rows = [h for h in r["history"] if h["time"] <= end + 1e-9]
    curve = {"squeeze_mm": np.array([0.0] + [s * h["time"] / end for h in rows]),
             "force_n": np.array([0.0] + [press(h["contacts"]) for h in rows]),
             "area_mm2": np.array([0.0] + [0.5 * (h["contacts"][0]["area_mm2"] + h["contacts"][1]["area_mm2"]) for h in rows]),
             "max_pressure_mpa": np.array([0.0] + [max(c["max_pressure_mpa"] for c in h["contacts"]) for h in rows])}
    grip = float(press(r["contacts"]))
    if end == 1.0:
        reason = (f"the object slips out of the fingers: they press with {grip:.3g} N, {need:.3g} N is the least" if grip < need else
                  f"the object does not stay between the fingers although {grip:.3g} N is more than the least force of {need:.3g} N: "
                  "it turns or rolls, or too few nodes touch the fingers (use shorter edges there)")
        if grip < need <= 0.5 * sum(c["normal_n"] for c in r["contacts"]):
            reason = (f"not decided: the fingers touch mostly between the nodes, on edges or on corners, and only {grip:.3g} N of their force is "
                      f"reliable ({need:.3g} N is the least); use shorter edges where they touch")
    # force grows like squeeze^p between two points of the curve (3/2 for a ball, 1 for a block)
    q, f = curve["squeeze_mm"], curve["force_n"]
    least = None
    if f[-1] >= need:
        k = int(np.searchsorted(f, need))
        if k <= 1:
            p = np.clip(np.log(f[2] / f[1]) / np.log(q[2] / q[1]), 1.0, 2.0) if len(f) > 2 and f[1] > 0 else 1.0
            least = float(q[1] * (need / f[1]) ** (1 / p))
        elif f[k - 1] <= 0:                              # no reliable force before this row: the row itself, which is enough for sure
            least = float(q[k])
        else:
            least = float(np.exp(np.interp(np.log(need), np.log(f[k - 1:k + 1]), np.log(q[k - 1:k + 1]))))
    down = g / np.linalg.norm(g)
    return {"squeeze_curve": curve, "grip_force_n": grip, "weight_n": weight, "min_force_n": need, "min_squeeze_mm": least,
            "safety": grip / need, "holds": not reason, "reason": reason, "sag_mm": float(r["mean_displacement_mm"] @ down) if not reason else None,
            "state": r}
