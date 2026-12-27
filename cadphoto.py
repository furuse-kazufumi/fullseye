"""cadphoto.py -- compare a calculated displacement with two photographs of the real part (provisional).

The calculation is not compared with the measured strain directly: the photograph taken without load is moved by the calculated displacement and goes
through the same measurement as the real photograph.  What the measurement itself smears or gets wrong is then on both sides and drops out.
"""
from __future__ import annotations

import os

import numpy as np

__all__ = ["cad_compare_photo"]

_FLOW, _STRAIN = 21, 41                                    # windows of the measurement, pixels
_KEEP_OFF = _FLOW // 2 + _STRAIN // 2 + 1                  # what a strain value has looked at, on every side
_BORDER = 40                                               # at the edge of the picture, where the part moves in and out of sight
_BLOCK = 100                                               # squares over which the difference is averaged, pixels


def _measure(ref, cur, region):
    """Displacement (pixels) and strain (xx, yy, xy) between two photographs.  ★The only place that knows how photographs are measured: a measurement
    that leaves out what lies outside ``region`` is to be connected here, and :func:`_usable` relaxed with it."""
    from dic import strain_from_displacement
    from flow import optical_flow_lk
    del region
    u, v = optical_flow_lk(ref, cur, window=_FLOW, levels=2, iters=8)
    return u, v, np.array(strain_from_displacement(u, v, _STRAIN, "green"))


def _usable(region):
    """Pixels whose whole measuring window lies on the part, away from the edge of the picture."""
    from scipy import ndimage as ndi
    d = ndi.distance_transform_cdt(np.pad(region, 1), metric="chessboard")[1:-1, 1:-1]
    ok = d > _KEEP_OFF
    ok[:_BORDER] = ok[-_BORDER:] = ok[:, :_BORDER] = ok[:, -_BORDER:] = False
    return ok


def _picture(a, name, shape=None):
    a = np.asarray(a)
    if a.ndim != 2 or a.dtype.kind not in "uif" or min(a.shape, default=0) < 4 * _KEEP_OFF:
        raise ValueError(f"{name} must be a grey picture (rows, columns) of at least {4 * _KEEP_OFF} pixels each way")
    if shape is not None and a.shape != shape:
        raise ValueError(f"{name} has the size {a.shape}, the photograph without load {shape}")
    a = a.astype(float)
    if not np.isfinite(a).all():
        raise ValueError(f"{name} holds values that are not finite")
    return a


def _table(calc):
    """Positions (n, 2 or 3), displacements and the calculation's own table, from a result, a table or a CSV file."""
    if isinstance(calc, (str, os.PathLike)):
        with open(calc, encoding="utf-8-sig") as f:
            head = f.readline().strip()
            sep = ";" if ";" in head else "," if "," in head else None
            names = [h.strip().strip('"').lower() for h in head.split(sep)]
            keys = [("x", "x_mm"), ("y", "y_mm"), ("z", "z_mm"), ("ux", "ux_mm", "u"), ("uy", "uy_mm", "v"), ("uz", "uz_mm", "w")]
            col = [next((names.index(k) for k in q if k in names), None) for q in keys]
            if None in (col[0], col[1], col[3], col[4]):
                raise ValueError(f"the first line of the file must name the columns x, y, ux, uy (and z, uz for a solid), all in mm; it names {names}")
            try:
                D = np.atleast_2d(np.loadtxt(f, delimiter=sep, ndmin=2))
            except ValueError as e:
                raise ValueError(f"the file holds something that is not a number: {e}") from None
        if not len(D) or D.shape[1] != len(names):
            raise ValueError("the file holds no rows, or not as many columns as names")
        P, U = D[:, [c for c in col[:3] if c is not None]], D[:, [col[3], col[4]]]
        own = {}
    elif isinstance(calc, dict) and {"nodes_mm", "displacement_mm"} <= set(calc):
        P, U, own = np.asarray(calc["nodes_mm"], float), np.asarray(calc["displacement_mm"], float), calc
        if U.ndim != 2 or U.shape[1] not in (2, 3):
            raise ValueError("displacement_mm must be an (n, 2) or (n, 3) table")
        U = U[:, :2]
    else:
        raise ValueError("calculation must be the result of cad_solve_stress, {'nodes_mm', 'displacement_mm'}, or the name of a CSV file with the columns x, y, ux, uy")
    if P.ndim != 2 or P.shape[1] not in (2, 3) or len(P) != len(U) or len(P) < 4:
        raise ValueError("the calculation needs at least 4 nodes, with one position and one displacement each")
    if not (np.isfinite(P).all() and np.isfinite(U).all()):
        raise ValueError("the calculation holds values that are not finite")
    return P, U, own


def _on_pixels(P, U, shape, mm, origin, y_up):
    """Displacement in pixels at every pixel; NaN outside the nodes."""
    from scipy.interpolate import CloughTocher2DInterpolator
    s = -1.0 if y_up else 1.0
    if P.shape[1] == 3 and np.ptp(P[:, 2]) > 0:            # a solid: the camera sees the face with the largest z
        top = P[:, 2] > P[:, 2].max() - 1e-6 * np.ptp(P, axis=0).max()
        if top.sum() < 10:
            raise ValueError("the calculation has no flat face at its largest z, where the camera looks; give the nodes of the seen face only")
        P, U = P[top], U[top]
    q = np.column_stack([P[:, 0] / mm + origin[0], s * P[:, 1] / mm + origin[1]])
    q, i = np.unique(q.round(9), axis=0, return_index=True)
    if np.linalg.matrix_rank(q - q.mean(0), tol=1e-6 * np.ptp(q, axis=0).max()) < 2:
        raise ValueError("the nodes of the calculation lie on one line")
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    f = CloughTocher2DInterpolator(q, np.column_stack([U[i, 0] / mm, s * U[i, 1] / mm]), rescale=False)
    out = np.empty(shape + (2,))
    for a in range(0, shape[0], 256):
        out[a:a + 256] = f(xx[a:a + 256], yy[a:a + 256])
    return out[..., 0], out[..., 1]


def _moved(ref, u, v):
    """The photograph without load, moved by a displacement in pixels."""
    from scipy import ndimage as ndi
    yy, xx = np.mgrid[0:ref.shape[0], 0:ref.shape[1]].astype(float)
    px, py = xx, yy
    for _ in range(6):
        px, py = xx - ndi.map_coordinates(u, [py, px], order=1, mode="nearest"), yy - ndi.map_coordinates(v, [py, px], order=1, mode="nearest")
    return ndi.map_coordinates(ref, [py, px], order=5, mode="mirror")


def _blocks(d, ok):
    """Means over squares that are at least half usable, (3, rows, columns)."""
    r, c = np.arange(0, ok.shape[0], _BLOCK), np.arange(0, ok.shape[1], _BLOCK)
    add = lambda a: np.add.reduceat(np.add.reduceat(a, r, axis=-2), c, axis=-1)            # noqa: E731
    n = add(ok.astype(float))
    full = add(np.ones(ok.shape))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n >= 0.5 * full, add(np.where(ok, d, 0.0)) / n, np.nan)


def _ratio(em, el, ok):
    """How many times the calculated strain fits the measured one best."""
    a, b = em[:, ok].ravel(), el[:, ok].ravel()
    s = float(b @ b)
    return float(a @ b) / s if s > 0 else float("nan")


def cad_compare_photo(photo_before, photo_after, calculation, *, mm_per_px, origin_px, region=None, still_photos=None, measured_load_n=None, y_up=False, noise_pairs=8, seed=0) -> dict:
    """計算した変位で荷重前の写真を動かし、実物の写真と同じ測定に通して比べ、写真で見える違いがあるかを雑音から決めた線で答える。

    Compare a stress calculation with photographs of the real part before and under load, both through the same measurement.

    The photograph without load is moved by the calculated displacement and then measured like the real one, so that the errors of the measurement are on both
    sides.  A small shift and turn of the camera or the part is taken out first.  The limit above which a difference counts as seen comes from
    unloaded photographs or from repeated noise **before** the real difference is looked at; it cannot be set by the caller.

    ★A difference that is not seen is not a proof: wrong supports far from the picture leave no trace in it, and the largest stress at an edge lies where the
    measurement cannot look (31 pixels from the edge of the part, 40 from the edge of the picture).

    Args:
        photo_before: grey picture without load.  The part needs a fine random pattern.
        photo_after: grey picture under load, same camera and size.
        calculation: result of :func:`cad_solve_stress`, or ``{"nodes_mm": (n, 2 or 3), "displacement_mm": (n, 2 or 3)}``, or a CSV file of any other program
            with the columns ``x, y, ux, uy`` (``z`` too for a solid: the face with the largest z is the seen one), in mm.
        mm_per_px: size of a pixel on the part.
        origin_px: ``(column, row)`` of the calculation's point (0, 0) in the picture.
        region: true where the part is in ``photo_before``.  Default: everywhere inside the nodes of the calculation; that fills holes, so give it when there are holes.
        still_photos: at least 3 more pictures without load; the best source of the limit, because they hold the real noise.  Without them noise of the
            strength found in the pictures is added ``noise_pairs`` times.
        measured_load_n: the force read from the machine.  Without it the size of the stress is not checked, whatever the picture shows.
        y_up: true when y of the calculation runs up in the picture.
        noise_pairs: repetitions for the limit without still photographs, at least 4.
        seed: start of the random numbers.

    Returns:
        ``difference_seen`` (bool); ``largest_difference`` and ``limit`` (in units of the noise of a square of 100 x 100 pixels), ``limit_from``, ``limit_samples``; ``squares`` (3, rows,
        columns: xx, yy, xy); ``strain_photo``, ``strain_calculation``, ``strain_difference`` (3, rows, columns; NaN where ``usable`` is false), ``usable`` (pixels that may be
        compared), ``noise_strain`` (3, for one pixel); ``strain_ratio`` (photo / calculation) with ``strain_ratio_noise``; ``stress_photo_mpa``, ``stress_calculation_mpa``
        and ``stress_difference_mpa`` (von Mises in plane stress, when the calculation brings ``young_mpa`` and ``poisson``); ``stress_size_checked`` and ``stress_size_reason``;
        ``load_ratio``; ``shift_px``, ``turn_deg``; ``notes``.

    Raises:
        ValueError: pictures of different size, a calculation that does not reach the picture, fewer than 3 still photographs, or no usable place left.

    呼び出し例 / call example::

        import numpy as np
        import cadphoto
        from scipy import ndimage
        rng = np.random.default_rng(0)
        a = ndimage.gaussian_filter(rng.random((300, 400)), 1.8)
        a = (a - a.min()) / np.ptp(a)
        b = ndimage.shift(a, (0.3, 0.2), order=5, mode="mirror")                       # moved, not strained
        x, y = np.meshgrid(np.linspace(-1, 21, 12), np.linspace(-1, 16, 9))
        still = {"nodes_mm": np.column_stack([x.ravel(), y.ravel()]), "displacement_mm": np.zeros((x.size, 2))}
        r = cadphoto.cad_compare_photo(a + 0.01 * rng.standard_normal(a.shape), b + 0.01 * rng.standard_normal(a.shape), still, mm_per_px=0.05, origin_px=(0, 0), noise_pairs=4)
        assert not r["difference_seen"] and not r["stress_size_checked"]
    """
    A = _picture(photo_before, "photo_before")
    B = _picture(photo_after, "photo_after", A.shape)
    stills = None if still_photos is None else [_picture(p, f"still_photos[{k}]", A.shape) for k, p in enumerate(still_photos)]
    if stills is not None and len(stills) < 3:
        raise ValueError(f"still_photos needs at least 3 pictures without load, got {len(stills)}; leave it out to use repeated noise")
    if int(noise_pairs) != noise_pairs or noise_pairs < 4:
        raise ValueError(f"noise_pairs must be a whole number of at least 4, got {noise_pairs!r}")
    mm = float(mm_per_px)
    if not (np.isfinite(mm) and mm > 0):
        raise ValueError(f"mm_per_px must be above 0, got {mm_per_px!r}")
    o = np.asarray(origin_px, float)
    if o.shape != (2,) or not np.isfinite(o).all():
        raise ValueError("origin_px must be (column, row)")
    P, U, own = _table(calculation)
    u, v = _on_pixels(P, U, A.shape, mm, o, y_up)
    part = np.isfinite(u)
    if region is not None:
        R = np.asarray(region)
        if R.shape != A.shape or R.dtype != bool:
            raise ValueError("region must be a true/false picture of the same size as the photographs")
        part &= R
    ok = _usable(part)
    if ok.sum() < _BLOCK ** 2 or not np.isfinite(_blocks(np.zeros((1,) + A.shape), ok)).any():
        raise ValueError(f"no place is left to compare: the calculation covers {100 * part.mean():.0f} % of the picture, and {_KEEP_OFF} pixels at every edge of the part ({_BORDER} at the edge of the picture) do not count. Check mm_per_px, origin_px and y_up")
    u, v = np.nan_to_num(u), np.nan_to_num(v)

    um, vm, em = _measure(A, B, part)
    yy, xx = np.mgrid[0:A.shape[0], 0:A.shape[1]]
    x, y, n = xx[ok] - xx[ok].mean(), yy[ok] - yy[ok].mean(), int(ok.sum())
    M = np.vstack([np.column_stack([np.ones(n), np.zeros(n), -y]), np.column_stack([np.zeros(n), np.ones(n), x])])
    a, b, w = np.linalg.lstsq(M, np.r_[(um - u)[ok], (vm - v)[ok]], rcond=None)[0]
    uc, vc = u + a - w * (yy - yy[ok].mean()), v + b + w * (xx - xx[ok].mean())
    C = _moved(A, uc, vc)
    ec = _measure(A, C, part)[2]

    # the limit: pairs that differ by noise only
    null, ratio = [], []
    if stills is not None:
        source = f"{len(stills)} photographs without load"
        for s in stills:
            d = _measure(A, s, part)[2]
            null.append(d)
            ratio.append(_ratio(ec + d, ec, ok))
    else:
        noise = float((B - _moved(A, um, vm))[ok].std())   # noise of both photographs together; the measured movement is used, not the calculated one
        source = f"{int(noise_pairs)} repetitions with noise of {noise:.3g} grey levels, found in the photographs"
        rng = np.random.default_rng(seed)
        for _ in range(int(noise_pairs)):
            d = _measure(A, C + noise * rng.standard_normal(A.shape), part)[2] - ec
            null.append(d)
            ratio.append(_ratio(ec + d, ec, ok))
    null = np.array(null)
    sig = null[:, :, ok].std(axis=(0, 2))
    B0 = np.array([_blocks(d, ok) for d in null])
    sigb = np.sqrt(np.nanmean(B0 ** 2, axis=(0, 2, 3)))
    if not (sigb > 0).all():
        raise ValueError("the noise of the photographs is exactly 0; give photographs from a camera, or still_photos")
    top = np.nanmax(abs(B0) / sigb[:, None, None], axis=(1, 2, 3))
    limit = float(top.mean() + 3 * max(top.std(ddof=1), 0.3))

    # only now the real difference
    d = em - ec
    squares = _blocks(d, ok) / sigb[:, None, None]
    big = float(np.nanmax(abs(squares)))
    seen = big > limit
    hide = lambda e: np.where(ok, e, np.nan)               # noqa: E731
    out = {"difference_seen": bool(seen), "largest_difference": big, "limit": limit, "limit_from": source, "limit_samples": top, "squares": squares,
           "strain_photo": hide(em), "strain_calculation": hide(ec), "strain_difference": hide(d), "usable": ok, "noise_strain": sig,
           "strain_ratio": _ratio(em, ec, ok), "strain_ratio_noise": float(np.std(ratio, ddof=1)), "shift_px": (float(a), float(b)), "turn_deg": float(np.degrees(w))}
    E, nu = own.get("young_mpa"), own.get("poisson")
    out["stress_photo_mpa"] = out["stress_calculation_mpa"] = out["stress_difference_mpa"] = None
    if E is not None and nu is not None:
        def mises(e):
            c = E / (1 - nu * nu)
            sx, sy, t = c * (e[0] + nu * e[1]), c * (e[1] + nu * e[0]), E / (1 + nu) * e[2]
            return np.sqrt(sx * sx - sx * sy + sy * sy + 3 * t * t)
        out["stress_photo_mpa"], out["stress_calculation_mpa"] = hide(mises(em)), hide(mises(ec))
        out["stress_difference_mpa"] = out["stress_photo_mpa"] - out["stress_calculation_mpa"]
    notes = [f"places nearer than {_KEEP_OFF} pixels ({_KEEP_OFF * mm:.3g} mm) to an edge of the part, or {_BORDER} pixels to the edge of the picture, are not compared; the largest stress is often there",
             "supports and loads far from the picture can be wrong without a trace in it"]
    if region is None:
        notes.append("no region was given: holes inside the part were compared as if they were part of it")
    load = own.get("load_n")
    out["load_ratio"] = None
    if measured_load_n is None:
        checked, why = False, "no measured load was given: photographs show strain only, and a wrong Young's modulus gives the same picture as a wrong load"
    else:
        F = float(np.linalg.norm(np.asarray(measured_load_n, float)))
        if not (np.isfinite(F) and F > 0):
            raise ValueError("measured_load_n must be a force above 0, in N")
        L = 0.0 if load is None else float(np.linalg.norm(load))
        if L <= 0:
            checked, why = False, "the calculation does not say with which load it was made, so the measured load cannot be compared"
        else:
            out["load_ratio"] = F / L
            same = abs(F / L - 1) < 0.02
            checked = bool(same)
            why = "the measured load agrees with the load of the calculation within 2 %" if same else f"the measured load is {F / L:.3f} times the load of the calculation; calculate again with the measured one"
    out["stress_size_checked"], out["stress_size_reason"] = checked, why
    out["notes"] = notes
    return out
