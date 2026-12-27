# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""lensopt — damped-least-squares lens optimisation on top of ``raytrace``.

``raytrace`` *evaluates* a prescription (spots, OPD, Seidel sums); this module
*changes* it. The classic designer's loop is Levenberg–Marquardt (damped least
squares, DLS — Meiron 1965, Wynne & Wormell 1963) on a residual vector made of

* the transverse ray aberrations of a pupil-filling bundle at several field
  points and wavelengths (each ray's image-plane offset from its chief ray,
  in mm — the RMS of these is the RMS spot radius);
* constraint residuals — the effective focal length held to a target with a
  heavy weight, and optional bounds handled by clamping.

Variables are surface parameters: curvature (``"c<i>"`` — radius ``"R<i>"`` is
accepted and mapped to curvature, so a surface can pass through flat), thickness
``"t<i>"``, conic ``"k<i>"`` and even aspheric coefficients ``"A4_<i>"``,
``"A6_<i>"`` …; the Jacobian is forward-differenced (the systems here are tens
of variables, not thousands), the normal equations are damped with
``λ·diag(JᵀJ)`` (Marquardt scaling) and the damping is adapted per step.

Every step re-validates the prescription through ``raytrace.lens_system`` —
a step that produces an impossible lens (aperture beyond the conic, negative
thickness) is rejected and the damping raised, so the optimiser cannot return
a prescription the tracer would refuse. The result is deterministic.

Ground truth used by the tests (``tests/test_lensopt.py``): the minimum-
spherical-aberration bending of a thin singlet (Coddington shape factor
``q = 2(n²−1)/(n+2)`` for a distant object), the plano-hyperbolic stigmatic
singlet (``k = −n²``, Descartes), and monotone merit decrease with the EFL
held to the target.
"""
from __future__ import annotations

import math

from collections.abc import Iterable

import numpy as np

import raytrace as RT

INF = float("inf")
MAX_VARIABLES = 64
MAX_ITERATIONS = 500


# --------------------------------------------------------------------------- #
# variables
# --------------------------------------------------------------------------- #
def _parse_variable(spec, n_surf):
    """``"R2"`` / ``"c2"`` / ``"t0"`` / ``"k1"`` / ``"A4_1"`` or ``{"surface": i, "param": ...}``."""
    if isinstance(spec, dict):
        kind = str(spec.get("param", "")).strip()
        idx = spec.get("surface", None)
    elif isinstance(spec, str):
        s = spec.strip()
        if "_" in s:
            kind, idx = s.split("_", 1)
        else:
            j = 0
            while j < len(s) and not s[j].isdigit():
                j += 1
            kind, idx = s[:j], s[j:]
        try:
            idx = int(idx)
        except ValueError:
            raise ValueError("cannot parse variable %r (want e.g. 'R0', 't1', 'k2', 'A4_1')" % spec)
    else:
        raise ValueError("variable must be a string like 'R0' or a dict, got %r" % type(spec).__name__)
    if idx is None or not isinstance(idx, (int, np.integer)) or isinstance(idx, bool):
        raise ValueError("variable %r needs an integer surface index" % (spec,))
    if not 0 <= idx < n_surf:
        raise ValueError("variable %r: surface index %d out of range 0..%d" % (spec, idx, n_surf - 1))
    if kind in ("R", "c"):
        return ("c", int(idx), 0)
    if kind == "t":
        return ("t", int(idx), 0)
    if kind == "k":
        return ("k", int(idx), 0)
    if kind.startswith("A") and kind[1:].isdigit():
        order = int(kind[1:])
        if order < 4 or order % 2 or order > 18:
            raise ValueError("aspheric variable %r: order must be even, 4..18" % (spec,))
        return ("A", int(idx), (order - 4) // 2)
    raise ValueError("unknown variable kind %r in %r (R/c, t, k, A4..A18)" % (kind, spec))


def _get(system, var):
    kind, i, j = var
    s = system["surfaces"][i]
    if kind == "c":
        return 0.0 if s["R"] == INF else 1.0 / s["R"]
    if kind == "t":
        return 0.0 if s["t"] is None else float(s["t"])
    if kind == "k":
        return float(s["k"])
    a = s["asph"]
    return float(a[j]) if j < len(a) else 0.0


def _bounded_value(value, kind, bounds):
    """変数を許容範囲に収める。 / Clamp an optimization variable to its limits."""
    if kind == "c":
        cmax = 1.0 / bounds["min_radius"]
        return max(-cmax, min(cmax, value))
    if kind == "t":
        value = max(bounds["min_thickness"], value)
        if bounds["max_thickness"] is not None:
            value = min(bounds["max_thickness"], value)
    return value


def _variable_limits(variables, bounds):
    """処方の再構築と同じ上下限を使う。 / Use the same limits as prescription rebuilding."""
    return np.array([[_bounded_value(v, kind, bounds) for kind, _, _ in variables] for v in (-INF, INF)])


def _difference_steps(value, h, low, high):
    """範囲内の差分刻みと逆方向の予備を返す。 / Return a feasible probe and its reverse fallback."""
    if low == high:
        return 0.0, 0.0
    backward = min(0.0, max(-h, low - value))
    if value + h <= high:
        return h, backward
    forward = max(0.0, high - value)
    return (backward, forward) if backward < 0.0 else (forward, 0.0)


def _asphere_scales(system, variables, fields):
    """非球面係数の差分刻みを決める高さ(mm、面ごと)。 / Height that sets the probe step of aspheric terms (mm, per surface).

    絞りの半径だけで決めると、テレセントリックレンズのように絞りが小さくレンズ上の光束が広い系で、刻みが形を壊すほど
    大きくなる。面に当たる光束の高さも見る。
    The stop radius alone gives a step that ruins the surface when the stop is small and the beam on the lens is wide,
    as in telecentric lenses, so the height of the beam on the surface counts too.
    """
    stop = max(1.0, float(system["surfaces"][system["stop"]]["ap"] or 1.0))
    scales = {i: stop for kind, i, _ in variables if kind == "A"}
    for field in fields if scales else ():
        try:
            points = RT.ray_bundle(system, field=field, rings=2, pupil_fill=0.98)["points"]
        except ValueError:
            continue
        for i in scales:
            heights = np.hypot(*(points[:, i + 1, :2] - system["surfaces"][i]["decenter"]).T)
            scales[i] = max(scales[i], float(np.max(heights, initial=0.0, where=np.isfinite(heights))))
    return scales


def _only_chief_left(valid, px, py):
    """瞳の中心の光線のほかに、像面へ届いた光線が 1 本も無いか。 / Whether no ray but the one at the pupil centre arrives."""
    others = np.array(valid, dtype=bool)
    others[int(np.argmin(np.square(px) + np.square(py)))] = False
    return not others.any()


def _bundle_lost(system, field, wavelength_um, rings, pupil_fill):
    """1 つの視野と波長で、主光線のほかの光線が全部欠けたか。 / Whether a field and wavelength keep the chief ray at most."""
    valid = RT.ray_bundle(system, field=field, rings=rings, wavelength_um=wavelength_um, pupil_fill=pupil_fill)["valid"]
    return _only_chief_left(valid, *RT._pupil_grid(rings))


def _no_single_gain(J, r, merit, x, lower, upper, tolerance, probe_step, residual_at, image_lost):
    """上下限の中で、どの変数も単独では評価値を *tolerance* 以上下げられないか(``status="converged"`` の条件)。

    Whether no variable alone lowers the merit by *tolerance* of its value within the bounds: the condition for
    ``status="converged"`` in ``optimize_lens`` and ``optimize_lens_operands``. *J* and *r* belong to *x*;
    ``probe_step(x, j)`` is the difference step and ``residual_at(x)`` the residual vector. It costs at most 33
    evaluations per variable and changes nothing.

    ``image_lost()`` tells whether some field and wavelength in the merit keep no ray but the chief ray. The charge for
    lost rays is constant there, so no move seems to gain, but nobody can judge the image: that is no optimum.
    Partial vignetting is allowed.
    """
    if image_lost():
        return False

    def really_gains(j, predicted_step, enough):
        """変数 j だけを実際に動かすと評価値が *enough* 以上下がるか。 / Does moving variable *j* alone gain *enough*?

        予測された変位を試し、次に両側へ、差分の刻みから 4 分の 1 ずつ縮めながら試す。
        Tries the predicted move, then moves to both sides, from the probe step down by factors of four.
        """
        def gain(h):
            xp = x.copy()
            xp[j] += h
            try:
                rp = residual_at(xp)
            except (ValueError, FloatingPointError):
                return -INF
            return merit - float(np.dot(rp, rp))

        if gain(predicted_step) >= enough:
            return True
        probe = probe_step(x, j)
        for room in (lower[j] - x[j], upper[j] - x[j]):
            h, small = math.copysign(min(probe, abs(room)), room), 0
            for _ in range(16 if room else 0):
                g = gain(h)
                if g >= enough:
                    return True
                # 変化が 2 度続けて小さければ、さらに小さな移動では届かない。
                # Two changes in a row below *enough*: a smaller move cannot reach it.
                small = small + 1 if abs(g) < enough else 0
                if small == 2:
                    break
                h /= 4.0
        return False

    # 減衰なしの座標ごとの二次モデルを調べる。 / Check the undamped one-coordinate models.
    gradient = J.T @ r
    diagonal = np.sum(J * J, axis=0)
    step = np.divide(-gradient, diagonal, out=np.zeros_like(gradient), where=diagonal > 0.0)
    step = np.clip(step, lower - x, upper - x)
    predicted_gain = -(2.0 * gradient + diagonal * step) * step
    # 差分の途中で光線が欠けると予測は意味を失う。大きな予測は実際に動かして確かめる。
    # A ray lost within the difference spoils the prediction, so a large one is checked by real moves.
    allowed = tolerance * max(merit, 1e-300)
    return not any(really_gains(j, step[j], allowed) for j in np.flatnonzero(~(predicted_gain < allowed)))


def _damped_step(matrix, gradient, x, lower, upper):
    """上下限内で連成した変位を解く。 / Solve the coupled step within the variable bounds."""
    low, high = lower - x, upper - x
    delta = np.linalg.solve(matrix, -gradient)
    if np.all((low <= delta) & (delta <= high)):
        return delta

    from scipy.optimize import lsq_linear

    # 固定変数を消去し、残りは変位の上下限を含めて解く。 / Eliminate fixed variables and solve within the remaining step limits.
    free = low < high
    delta[~free] = low[~free]
    if np.any(free):
        factor = np.linalg.cholesky(matrix[np.ix_(free, free)])
        rhs = np.linalg.solve(factor, -gradient[free] - matrix[np.ix_(free, ~free)] @ delta[~free])
        result = lsq_linear(factor.T, rhs, bounds=(low[free], high[free]), method="bvls")
        if not result.success:
            raise np.linalg.LinAlgError("bound-constrained LM step did not converge")
        delta[free] = result.x
    return delta


def _rebuild(system, values, variables, bounds):
    """A new validated system with *variables* set to *values* (ValueError if impossible)."""
    surf = [dict(s) for s in system["surfaces"]]
    for v, var in zip(values, variables):
        kind, i, j = var
        s = surf[i]
        rule = s.get("solve")
        if rule is not None and rule["target"] == kind and kind in ("c", "t"):
            raise ValueError("variable %s%d is set by a %r solve on that surface; clear the solve "
                             "(lenssolve.lens_solve_clear) before making it a variable" % (kind, i, rule["kind"]))
        if kind == "c":
            c = _bounded_value(float(v), kind, bounds)
            s["R"] = INF if abs(c) < 1e-12 else 1.0 / c
        elif kind == "t":
            s["t"] = _bounded_value(float(v), kind, bounds)
        elif kind == "k":
            s["k"] = float(v)
        else:
            a = list(s["asph"])
            while len(a) <= j:
                a.append(0.0)
            a[j] = float(v)
            s["asph"] = tuple(a)
    return RT.lens_system(surf, stop=system["stop"], object_mm=system["object_mm"],
                          wavelength_um=system["wavelength_um"], index_object=RT._object_medium(system),
                          image_mm=system["image_mm"], field=system["field"],
                          aim=system.get("aim", "paraxial"), vignetting=system.get("vignetting"),
                          **RT._system_extras(system))


def _default_variables(system):
    out = []
    for i, s in enumerate(system["surfaces"]):
        if s["R"] != INF:
            out.append(("c", i, 0))
    if not out:
        raise ValueError("no finite radius to vary; pass variables= explicitly")
    return out


# --------------------------------------------------------------------------- #
# merit
# --------------------------------------------------------------------------- #
def _fields(system, fields):
    if fields is None:
        f = float(system["field"])
        if f == 0.0:
            return [0.0]
        return [0.0, 0.7 * f, f]
    if isinstance(fields, (int, float)) and not isinstance(fields, bool):
        fields = [fields]
    fl = [RT._finite(v, "field") for v in fields]
    if not fl:
        raise ValueError("fields must not be empty")
    return fl


def _residuals(system, fields, wavelengths, rings, efl_target, efl_weight, field_weights, pupil_fill):
    """Residual vector (mm): ray offsets from the chief ray at every field / wavelength + constraints."""
    res = []
    lost = 0
    for fw, field in zip(field_weights, fields):
        for wl in wavelengths:
            b = RT.ray_bundle(system, field=field, rings=rings, wavelength_um=wl, pupil_fill=pupil_fill)
            xy = b["image_xy"]
            chief = b["chief_xy"]
            if not np.isfinite(chief).all():
                raise ValueError("the chief ray does not reach the image plane at field %r" % field)
            d = xy - chief
            bad = ~b["valid"]
            lost += int(bad.sum())
            # a vignetted / TIR ray is charged a fixed large aberration so the optimiser
            # is pushed away from prescriptions that lose rays (continuous in the rest)
            d = np.where(bad[:, None], 1.0, d)
            res.append((math.sqrt(fw) * d).ravel())
    r = np.concatenate(res)
    if efl_target is not None:
        p = RT.paraxial_trace(system)
        r = np.concatenate([r, [efl_weight * (p["efl"] - efl_target) / abs(efl_target)]])
    return r, lost


def _batch_residuals(systems, fields, wavelengths, rings, efl_target, efl_weight, field_weights, pupil_fill, device,
                     measure_spot=False):
    """:func:`_residuals` を設計案 × 視野 × 波長 × 光線で一括に(``lens_gpu``)。

    返り値 ``(r, lost, ok, by_field, spot_squares)``: r (M, 残差)、lost (M,)、ok (M,) は False なら CPU の経路へ回す案
    (主光線が届かない・テレセン)、by_field は視野ごとの RMS (M, F)。残差の並びは :func:`_residuals` と同じ。
    With *measure_spot*, ``spot_squares`` sums the unweighted squared offsets of valid rays (M,).
    """
    import lens_gpu as LG
    import torch
    lens = LG.compile_many(systems, wavelengths, device=device)
    para = LG.paraxial_batch(lens)
    M = lens.M
    res = []
    lost = torch.zeros(M, dtype=torch.int64, device=lens.device)
    ok = torch.ones(M, dtype=torch.bool, device=lens.device)
    rms = []
    spot_squares = []
    for fw, field in zip(field_weights, fields):
        b = LG.bundle_batch(lens, field=field, rings=rings, pupil_fill=pupil_fill, para=para)
        cx, cy = b["chief_x"][..., None], b["chief_y"][..., None]
        ok = ok & torch.isfinite(cx[..., 0]).all(1) & torch.isfinite(cy[..., 0]).all(1) & ~b["failed"].any(1)
        v = b["valid"]
        dx = torch.where(v, b["x"] - cx, torch.ones_like(cx))
        dy = torch.where(v, b["y"] - cy, torch.ones_like(cy))
        lost = lost + (~v).sum((1, 2))
        res.append((math.sqrt(fw) * torch.stack((dx, dy), -1)).reshape(M, -1))
        m = v.to(dx.dtype)
        n = m.sum((1, 2))
        s2 = ((dx * dx + dy * dy) * m).sum((1, 2))
        rms.append(torch.where(n > 0, torch.sqrt(s2 / n.clamp(min=1.0)), torch.full_like(n, INF)))
        if measure_spot:
            spot_squares.append(s2)
    r = torch.cat(res, 1)
    if efl_target is not None:
        p = LG.paraxial_batch(LG._at_wavelengths(lens, [lens.system["wavelength_um"]]))
        r = torch.cat([r, efl_weight * (p["efl"][:, :1] - efl_target) / abs(efl_target)], 1)
    total_squares = torch.stack(spot_squares, 1).sum(1).detach().cpu().numpy() if measure_spot else None
    return (r.detach().cpu().numpy(), lost.detach().cpu().numpy(), ok.detach().cpu().numpy(),
            torch.stack(rms, 1).detach().cpu().numpy(), total_squares)


def _resolved_device(device, n_designs, n_fields, n_wl, rings, n_surfaces):
    if device is None:
        return None
    import lens_gpu as LG
    return LG._device(device, n_designs * n_fields * n_wl * len(RT._pupil_grid(rings)[0]) * n_surfaces)


def merit_function(system, fields=None, wavelengths=None, rings=4, efl_target=None,
                   efl_weight=None, field_weights=None, pupil_fill=0.98, device=None):
    """The DLS merit ``Σ residual²`` and its parts for one prescription (``table``).

    Same residual definition as :func:`optimize_lens`: transverse ray offsets
    from the chief ray (mm) over a hexapolar pupil of *rings* rings at each of
    *fields* (default: on axis, or 0 / 0.7 / 1.0 of the system field) and
    *wavelengths* (default: the system wavelength), plus ``efl_weight·(EFL −
    efl_target)/efl_target`` when a target is given. Returns ``merit``,
    ``rms_spot`` (unweighted RMS over valid rays in mm, infinity when none reach
    the image), ``rms_by_field``, ``efl``,
    ``rays_lost`` and the residual count.

    スポット RMS は像に届いた光線で計算し、視野の重みと欠損光線の罰則は merit にだけ使う。
    Field weights and lost-ray penalties contribute only to the merit.

    *device*: ``None`` (the default) is the per-ray-bundle path; ``"auto"`` / ``"cpu"`` / ``"cuda"`` evaluates
    the same residuals as one tensor (``lens_gpu``), which needs torch.
    """
    RT._check_system(system)
    fl = _fields(system, fields)
    wls = [system["wavelength_um"]] if wavelengths is None else \
        [RT._finite(w, "wavelength", positive=True) for w in (wavelengths if isinstance(wavelengths, (list, tuple)) else [wavelengths])]
    if not wls:
        raise ValueError("wavelengths must not be empty")
    if isinstance(rings, (bool, np.bool_)) or not isinstance(rings, (int, np.integer)):
        raise ValueError("rings must be an integer, got %r" % (rings,))
    rings = int(rings)
    if rings < 1 or rings > 64:
        raise ValueError("rings must be 1..64")
    pupil_fill = RT._finite(pupil_fill, "pupil_fill", positive=True)
    if pupil_fill > 1.0:
        raise ValueError("pupil_fill must be <= 1")
    if field_weights is None:
        fw = [1.0] * len(fl)
    else:
        fw = [RT._finite(w, "field_weight", nonneg=True) for w in field_weights]
        if len(fw) != len(fl):
            raise ValueError("field_weights must match fields (%d vs %d)" % (len(fw), len(fl)))
    if efl_target is not None:
        efl_target = RT._finite(efl_target, "efl_target")
        if efl_target == 0.0:
            raise ValueError("efl_target must be non-zero")
    n_rays = len(RT._pupil_grid(rings)[0]) * len(fl) * len(wls)
    if efl_weight is None:
        efl_weight = 10.0 * math.sqrt(n_rays)              # 1 % EFL error ~ 0.1 mm rms blur equivalent
    else:
        efl_weight = RT._finite(efl_weight, "efl_weight", nonneg=True)
    done = False
    unit_weights = all(w == 1.0 for w in fw)
    spot_squares = 0.0
    dev = _resolved_device(device, 1, len(fl), len(wls), rings, len(system["surfaces"]))
    if dev is not None:
        rb, lb, okb, bf, ss = _batch_residuals([system], fl, wls, rings, efl_target, efl_weight, fw, pupil_fill, dev,
                                               measure_spot=True)
        if bool(okb[0]):
            r, lost = rb[0], int(lb[0])
            by_field = {float(f): float(v) for f, v in zip(fl, bf[0])}
            spot_squares = float(ss[0])
            done = True
    if not done:
        r, lost = _residuals(system, fl, wls, rings, efl_target, efl_weight, fw, pupil_fill)
        by_field = {}
        for field in fl:
            st = []
            for wl in wls:
                b = RT.ray_bundle(system, field=field, rings=rings, wavelength_um=wl, pupil_fill=pupil_fill)
                d = (b["image_xy"] - b["chief_xy"])[b["valid"]]
                st.append(d)
            d = np.concatenate(st) if st else np.zeros((0, 2))
            squares = d[:, 0] ** 2 + d[:, 1] ** 2
            by_field[float(field)] = float(np.sqrt(np.mean(squares))) if len(d) else INF
            if lost or not unit_weights:
                spot_squares += float(np.sum(squares))
    if unit_weights and lost == 0:
        # 既定経路の丸めを保つ。 / Keep the original reduction order for the default case.
        ray_part = r[:-1] if efl_target is not None else r
        rms_spot = float(np.sqrt(np.mean(ray_part * ray_part) * 2.0))
    else:
        valid = n_rays - lost
        rms_spot = math.sqrt(spot_squares / valid) if valid else INF
    p = RT.paraxial_trace(system)
    return {"merit": float(np.dot(r, r)), "rms_spot": rms_spot,
            "rms_by_field": by_field, "efl": p["efl"], "rays_lost": int(lost),
            "n_residuals": int(len(r)), "fields": fl, "wavelengths": wls,
            "efl_target": efl_target, "efl_weight": float(efl_weight)}


# --------------------------------------------------------------------------- #
# optimiser
# --------------------------------------------------------------------------- #
def optimize_lens(system, variables: str | dict | Iterable[str | dict] | None = None,
                  fields=None, wavelengths=None, rings=4,
                  efl_target=None, efl_weight=None, field_weights=None, iterations=30,
                  damping=1e-3, tolerance=1e-7, min_thickness=0.5, max_thickness=None,
                  min_radius=1.0, pupil_fill=0.98, device=None):
    """Damped-least-squares (Levenberg–Marquardt) optimisation of a prescription (``table``).

    *variables*: surface parameters to move — strings ``"R<i>"``/``"c<i>"``
    (curvature; a radius may pass through flat), ``"t<i>"`` (thickness),
    ``"k<i>"`` (conic), ``"A4_<i>"``, ``"A6_<i>"`` … (even aspheric
    coefficients). Default: every finite radius. *efl_target*: hold the
    effective focal length (default: the starting EFL, so a design does not
    "improve" by getting longer); pass ``0`` / ``False`` to leave it free.
    Fields / wavelengths / rings / weights as in :func:`merit_function`.

    Each iteration builds the Jacobian by finite differences (backward if the forward
    step crosses an upper bound or is invalid), solves
    ``(JᵀJ + λ diag(JᵀJ)) δ = −Jᵀr`` and accepts the step only if the merit
    falls (then λ /= 3; otherwise λ ×= 4 and retried, up to 6 times); a step
    that yields an invalid prescription counts as a failure. Two small relative
    merit gains, two rejected iterations or a rejection with λ > 1e8 trigger a
    final check. ``status="converged"`` means that no variable alone gains *tolerance*
    of the merit or more within its bounds: either its difference quotient predicts less,
    or moves to both sides are tried and gain less. Otherwise ``status="stalled"``, also when a field and
    wavelength have lost every ray but the chief ray: such an image cannot be judged.
    Budget exhaustion gives ``status="iterations"``. Thickness is clamped to
    ``[min_thickness, max_thickness]`` and ``|R| >= min_radius`` — the start
    included, so the returned system always obeys the bounds.

    *device*: ``None`` (the default) evaluates one ray bundle at a time; ``"auto"`` / ``"cpu"`` / ``"cuda"``
    evaluates all the Jacobian's columns as one tensor through ``lens_gpu`` (same residuals; torch needed).
    The accepted steps agree with the default path to rounding of the finite differences.

    Returns ``{"system": optimised prescription, "merit_initial",
    "merit_final", "rms_initial", "rms_final", "efl_initial", "efl_final",
    "history": [merit per accepted iteration], "iterations", "converged",
    "variables": [{"name", "surface", "initial", "final"}], "rays_lost"}``.
    """
    RT._check_system(system)
    n_surf = len(system["surfaces"])
    if variables is None:
        varlist = _default_variables(system)
    else:
        if isinstance(variables, (str, dict)):
            variables = [variables]
        varlist = [_parse_variable(v, n_surf) for v in variables]
    if not varlist:
        raise ValueError("at least one variable is required")
    if len(varlist) > MAX_VARIABLES:
        raise ValueError("too many variables (%d > %d)" % (len(varlist), MAX_VARIABLES))
    if len(set(varlist)) != len(varlist):
        raise ValueError("duplicate variables")
    for kind, i, _ in varlist:
        s = system["surfaces"][i]
        if kind == "t" and s["t"] is None:
            raise ValueError("t%d is the image distance (None); give it a value or vary another surface" % i)
        if kind == "k" and s["R"] == INF:
            raise ValueError("k%d: a flat has no conic constant" % i)
    if isinstance(iterations, (bool, np.bool_)) or not isinstance(iterations, (int, np.integer)):
        raise ValueError("iterations must be an integer, got %r" % (iterations,))
    iterations = int(iterations)
    if iterations < 1 or iterations > MAX_ITERATIONS:
        raise ValueError("iterations must be 1..%d" % MAX_ITERATIONS)
    lam = RT._finite(damping, "damping", positive=True)
    tolerance = RT._finite(tolerance, "tolerance", nonneg=True)
    bounds = {"min_thickness": RT._finite(min_thickness, "min_thickness", nonneg=True),
              "max_thickness": None if max_thickness is None else RT._finite(max_thickness, "max_thickness", positive=True),
              "min_radius": RT._finite(min_radius, "min_radius", positive=True)}
    if bounds["max_thickness"] is not None and bounds["max_thickness"] < bounds["min_thickness"]:
        raise ValueError("max_thickness < min_thickness")
    lower, upper = _variable_limits(varlist, bounds)
    if efl_target is None:
        efl_target = RT.paraxial_trace(system)["efl"]
        if not math.isfinite(efl_target) or efl_target == 0.0:
            efl_target = None
    elif efl_target is False or efl_target == 0:
        efl_target = None
    # the start must obey the bounds too, or a run that accepts no step would return an
    # out-of-bound prescription with metrics measured on it
    x_start = np.array([_get(system, v) for v in varlist], dtype=np.float64)
    system = _rebuild(system, x_start, varlist, bounds)
    m0 = merit_function(system, fields=fields, wavelengths=wavelengths, rings=rings, efl_target=efl_target,
                        efl_weight=efl_weight, field_weights=field_weights, pupil_fill=pupil_fill, device=device)
    fl, wls, ew, fw = m0["fields"], m0["wavelengths"], m0["efl_weight"], None
    if field_weights is None:
        fw = [1.0] * len(fl)
    else:
        fw = [float(w) for w in field_weights]

    dev = _resolved_device(device, len(varlist) + 1, len(fl), len(wls), rings, n_surf)

    def resid(sys_):
        if dev is not None:
            rb, _l, okb, _b, _ss = _batch_residuals([sys_], fl, wls, int(rings), efl_target, ew, fw, pupil_fill, dev)
            if bool(okb[0]):
                return rb[0]
        return _residuals(sys_, fl, wls, int(rings), efl_target, ew, fw, pupil_fill)[0]

    def probe_step(x_now, j, var):
        kind, i, order = var
        if kind == "A":
            # 光束の縁のサグが約 1e-4 mm 動く刻み。 / Move the sag at the edge of the beam by about 1e-4 mm.
            return 1e-4 / (ap_scales[i] ** (4 + 2 * order))
        return steps[kind] * max(1.0, abs(x_now[j]))

    def difference_steps(x_now, j, var):
        return _difference_steps(x_now[j], probe_step(x_now, j, var), lower[j], upper[j])

    def jacobian_batch(cur_sys, x_now, r_now):
        """差分をまとめて評価する。 / Evaluate the finite-difference columns in a batch."""
        cand, probes = [], []
        J_ = np.zeros((len(r_now), len(x_now)))

        def reverse_column(j, h):
            if h:
                xp_ = x_now.copy()
                xp_[j] += h
                J_[:, j] = (resid(_rebuild(cur_sys, xp_, varlist, bounds)) - r_now) / h

        for j, var in enumerate(varlist):
            h_, reverse = difference_steps(x_now, j, var)
            if not h_:
                continue
            xp_ = x_now.copy()
            xp_[j] += h_
            try:
                cand.append(_rebuild(cur_sys, xp_, varlist, bounds))
                probes.append((j, h_, reverse))
            except (ValueError, FloatingPointError):
                reverse_column(j, reverse)
        if cand:
            rb, _l, okb, _b, _ss = _batch_residuals(cand, fl, wls, int(rings), efl_target, ew, fw, pupil_fill, dev)
            for q, (j, h_, reverse) in enumerate(probes):
                if bool(okb[q]):
                    J_[:, j] = (rb[q] - r_now) / h_
                    continue
                try:                                             # 一括で追えなかった列は CPU の経路で
                    J_[:, j] = (_residuals(cand[q], fl, wls, int(rings), efl_target, ew, fw, pupil_fill)[0] - r_now) / h_
                except (ValueError, FloatingPointError):
                    reverse_column(j, reverse)
        return J_

    def jacobian(cur_sys, x_now, r_now):
        """差分でヤコビアンを組む。 / Build the Jacobian by finite differences."""
        if dev is not None:
            return jacobian_batch(cur_sys, x_now, r_now)
        J = np.zeros((len(r_now), len(x_now)))
        for j, var in enumerate(varlist):
            h, reverse = difference_steps(x_now, j, var)
            if not h:
                continue
            xp = x_now.copy()
            xp[j] += h
            try:
                rp = resid(_rebuild(cur_sys, xp, varlist, bounds))
            except (ValueError, FloatingPointError):
                if not reverse:
                    continue
                h = reverse
                xp[j] = x_now[j] + h
                rp = resid(_rebuild(cur_sys, xp, varlist, bounds))
            J[:, j] = (rp - r_now) / h
        return J

    x = np.array([_get(system, v) for v in varlist], dtype=np.float64)
    cur = system
    r = resid(cur)
    merit = float(np.dot(r, r))
    history = [merit]
    steps = {"c": 1e-5, "t": 1e-3, "k": 1e-3, "A": None}
    ap_scales = _asphere_scales(system, varlist, fl)
    small_count = 0
    rejected = 0
    for it in range(1, iterations + 1):
        J = jacobian(cur, x, r)
        JtJ = J.T @ J
        Jtr = J.T @ r
        diag = np.diag(JtJ).copy()
        diag[diag <= 0] = 1e-12
        accepted = False
        for _ in range(6):
            A = JtJ + lam * np.diag(diag)
            try:
                delta = _damped_step(A, Jtr, x, lower, upper)
            except np.linalg.LinAlgError:
                lam *= 4.0
                continue
            xn = x + delta
            try:
                sys_n = _rebuild(cur, xn, varlist, bounds)
                rn = resid(sys_n)
            except (ValueError, FloatingPointError):
                lam *= 4.0
                continue
            mn = float(np.dot(rn, rn))
            if math.isfinite(mn) and mn < merit:
                rel = (merit - mn) / max(merit, 1e-300)
                # snap the variables to what _rebuild actually applied (bounds)
                x = np.array([_get(sys_n, v) for v in varlist], dtype=np.float64)
                cur, r, merit = sys_n, rn, mn
                history.append(merit)
                lam = max(lam / 3.0, 1e-12)
                accepted = True
                rejected = 0
                small_count = small_count + 1 if rel < tolerance else 0
                break
            lam *= 4.0
        if not accepted:
            rejected += 1
        stopped = small_count >= 2 or (not accepted and (lam > 1e8 or rejected >= 2))
        if stopped:
            break

    stationary = False
    if stopped and merit <= history[0]:
        # 最後に受理した点で調べる。 / Check at the returned prescription.
        try:
            if accepted:
                J = jacobian(cur, x, r)
        except (ValueError, FloatingPointError):
            pass
        else:
            stationary = _no_single_gain(J, r, merit, x, lower, upper, tolerance,
                                         lambda x_now, j: probe_step(x_now, j, varlist[j]),
                                         lambda x_now: resid(_rebuild(cur, x_now, varlist, bounds)),
                                         lambda: any(_bundle_lost(cur, f, w, int(rings), pupil_fill)
                                                     for f, weight in zip(fl, fw) if weight > 0.0 for w in wls))
    status = ("converged" if stationary else "stalled") if stopped else "iterations"
    cur = RT._refit_clip_scale(system, cur)          # fixed while the lens moved, found again for the final shape
    mf = merit_function(cur, fields=fl, wavelengths=wls, rings=rings, efl_target=efl_target,
                        efl_weight=ew, field_weights=fw, pupil_fill=pupil_fill, device=device)
    names = {"c": "R%d", "t": "t%d", "k": "k%d"}
    vars_out = []
    for var, x0 in zip(varlist, [_get(system, v) for v in varlist]):
        kind, i, j = var
        name = ("A%d_%d" % (4 + 2 * j, i)) if kind == "A" else names[kind] % i
        v0, v1 = x0, _get(cur, var)
        if kind == "c":
            v0 = INF if v0 == 0.0 else 1.0 / v0
            v1 = INF if v1 == 0.0 else 1.0 / v1
        vars_out.append({"name": name, "surface": i, "initial": float(v0), "final": float(v1)})
    return {"system": cur, "merit_initial": m0["merit"], "merit_final": mf["merit"],
            "rms_initial": m0["rms_spot"], "rms_final": mf["rms_spot"],
            "rms_by_field": mf["rms_by_field"], "efl_initial": m0["efl"], "efl_final": mf["efl"],
            "efl_target": efl_target, "history": [float(h) for h in history],
            "iterations": int(it), "converged": status == "converged", "status": status, "variables": vars_out,
            "rays_lost": mf["rays_lost"], "damping_final": float(lam)}


def bend_singlet(focal_mm=100.0, index: float | tuple[float, float] | str = 1.5168,
                 thickness_mm=3.0, semi_aperture_mm=5.0,
                 object_mm=INF, shape_factor=None):
    """A thin singlet of given focal length at a Coddington shape factor (``table``).

    ``q = (R2 + R1)/(R2 − R1)``; the thin-lens radii for focal length *f* are
    ``R1 = 2f(n−1)/(q+1)``, ``R2 = −2f(n−1)/(1−q)``. Default *shape_factor*:
    the third-order minimum-spherical bending for a distant object,
    ``q = 2(n²−1)/(n+2)`` (Coddington) — the closed form
    :func:`optimize_lens` is checked against. Returns the prescription plus
    ``shape_factor``, ``R1``, ``R2`` and the RMS spot on axis.
    ``system["object_mm"]`` is ``inf`` for the default object at infinity (the
    lens_system convention); ``R1`` / ``R2`` are ``inf`` for a flat side (q = ±1).
    *index* is anything :func:`raytrace.refractive_index` takes: a number, an
    ``(nd, vd)`` pair, or a glass / material name such as ``"N-BK7"`` or
    ``"PMMA"`` (the radii use its d-line index, the traced lens keeps its dispersion).
    """
    f = RT._finite(focal_mm, "focal_mm")
    if f == 0.0:
        raise ValueError("focal_mm must be non-zero")
    n = RT.refractive_index(index)
    t = RT._finite(thickness_mm, "thickness_mm", nonneg=True)
    ap = RT._finite(semi_aperture_mm, "semi_aperture_mm", positive=True)
    if shape_factor is None:
        q = 2.0 * (n * n - 1.0) / (n + 2.0)
    else:
        q = RT._finite(shape_factor, "shape_factor")
    R1 = INF if abs(q + 1.0) < 1e-12 else 2.0 * f * (n - 1.0) / (q + 1.0)
    R2 = INF if abs(1.0 - q) < 1e-12 else -2.0 * f * (n - 1.0) / (1.0 - q)
    sysd = RT.lens_system([{"R": R1, "t": t, "n": index, "ap": ap}, {"R": R2, "t": None, "n": 1.0}],
                          stop=0, object_mm=object_mm)
    st = RT.spot_stats(sysd)
    p = RT.paraxial_trace(sysd)
    return {"system": sysd, "shape_factor": float(q), "R1": float(R1), "R2": float(R2),
            "efl": p["efl"], "rms_spot": st["rms_radius"], "index": float(n)}
