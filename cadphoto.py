"""cadphoto.py -- compare a calculated displacement with two photographs of the real part (provisional).

The calculation is not compared with the measured strain directly: the photograph taken without load is moved by the calculated displacement and goes
through the same measurement as the real photograph.  What the measurement itself smears or gets wrong is then on both sides and drops out.
"""
from __future__ import annotations

import os
import warnings

import numpy as np

__all__ = ["cad_compare_photo"]

_FLOW, _STRAIN = 21, 41                                    # windows of the measurement, pixels
_KEEP_OFF = max(_FLOW, _STRAIN) // 2                       # nearer to an edge the windows are not full: the band that stress_from_strain marks as near_edge
_BLOCK = 100                                               # squares over which the difference is averaged, about this many pixels
_ISLAND = 0.2                                              # pixels; the noise of a displacement is 0.01 to 0.05
_ABOVE = 1.5                                               # chosen on 36 pairs of simulated photographs, checked on 126 others: none blamed (spikes/cad_stress/join_check.py)
_SMALLEST = 124                                            # smallest side of a picture


def _measure(ref, cur, region, target, moved=None):
    """Displacement, strain (xx, yy, xy) and brightness residual between two photographs; NaN where they cannot be matched.  ``region`` and ``target``: where the
    part is in the one and in the other.  ``moved``: the movement of the whole part, when it is known; islands that lock onto a wrong place are then left out.  ★The only place that knows how photographs are measured."""
    from dic import dic_displacement, strain_from_displacement
    d = dic_displacement(ref, cur, _FLOW, region=region, next_region=target)
    u, v = d["u"], d["v"]
    if moved is not None:
        off = _island(u - moved[0]) | _island(v - moved[1])
        u, v = np.where(off, np.nan, u), np.where(off, np.nan, v)
    return u, v, np.array(strain_from_displacement(u, v, _STRAIN, "green", region=region)), d["residual"]


def _island(d, step=4):
    """Points more than _ISLAND pixels off the median of their strain window: near an edge a small group can match a wrong place of the pattern.  A step in the
    displacement (a crack) stays, because each side is the majority on its own side."""
    n = _STRAIN // (2 * step)
    few = np.pad(d[::step, ::step], n, constant_values=np.nan)
    w = np.lib.stride_tricks.sliding_window_view(few, (2 * n + 1,) * 2).reshape(d[::step, ::step].shape + (-1,))
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)    # windows without a value
        m = np.nanmedian(w, axis=2)
    return abs(d - m.repeat(step, 0).repeat(step, 1)[:d.shape[0], :d.shape[1]]) > _ISLAND


def _usable(region):
    """Pixels of the part farther than half the larger window from every edge, that of the picture too."""
    from dic import _distance_to_edge
    return region & (_distance_to_edge(region) > _KEEP_OFF)


def _in_view(u, v):
    """Pixels that are still in the picture after the movement."""
    yy, xx = np.mgrid[0:u.shape[0], 0:u.shape[1]]
    return (xx + u >= 0) & (xx + u <= u.shape[1] - 1) & (yy + v >= 0) & (yy + v <= u.shape[0] - 1)


def _full(u):
    """Pixels whose strain window is at least three quarters measured; next to a larger gap the strain is as uncertain as at an edge."""
    from scipy import ndimage as ndi
    return ndi.uniform_filter(np.isfinite(u).astype(float), _STRAIN, mode="constant") >= 0.75


def _picture(a, name, shape=None):
    """Grey values, whole numbers divided by their largest value, so that full white is 1 and is known as such."""
    a = np.asarray(a)
    if a.ndim != 2 or a.dtype.kind not in "uif" or min(a.shape, default=0) < _SMALLEST:
        raise ValueError(f"{name} must be a grey picture (rows, columns) of at least {_SMALLEST} pixels each way")
    if shape is not None and a.shape != shape:
        raise ValueError(f"{name} has the size {a.shape}, the photograph without load {shape}")
    a = a.astype(float) / (np.iinfo(a.dtype).max if a.dtype.kind in "ui" else 1.0)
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


def _filled(u, known):
    """The field, continued outside the part with its nearest value."""
    from scipy import ndimage as ndi
    i = ndi.distance_transform_edt(~known, return_distances=False, return_indices=True)
    return u[tuple(i)]


def _turned(u, v, turn, shift):
    """The calculated displacement, then the whole part turned (radians, about the middle of the picture) and shifted.  A real turn, not a small one: adding a small
    turn to the displacement would stretch the part by half the square of the angle."""
    yy, xx = np.mgrid[0:u.shape[0], 0:u.shape[1]].astype(float)
    x, y = xx - (u.shape[1] - 1) / 2, yy - (u.shape[0] - 1) / 2
    c, s = np.cos(turn), np.sin(turn)
    return c * (x + u) - s * (y + v) + shift[0] - x, s * (x + u) + c * (y + v) + shift[1] - y


def _rigid(u, v, um, vm, ok):
    """Turn and shift that bring the calculated positions onto the measured ones (least squares)."""
    yy, xx = np.nonzero(ok)
    x, y = xx - (u.shape[1] - 1) / 2, yy - (u.shape[0] - 1) / 2
    p, q = np.array([x + u[ok], y + v[ok]]), np.array([x + um[ok], y + vm[ok]])
    a, b = p.mean(1), q.mean(1)
    p, q = p - a[:, None], q - b[:, None]
    w = float(np.arctan2((p[0] * q[1] - p[1] * q[0]).sum(), (p * q).sum()))
    c, s = np.cos(w), np.sin(w)
    return w, (float(b[0] - c * a[0] + s * a[1]), float(b[1] - s * a[0] - c * a[1]))


def _source(u, v):
    """For every pixel of the moved picture the place (row, column) it came from."""
    from scipy import ndimage as ndi
    yy, xx = np.mgrid[0:u.shape[0], 0:u.shape[1]].astype(float)
    px, py = xx, yy
    for _ in range(12):
        px, py = xx - ndi.map_coordinates(u, [py, px], order=1, mode="nearest"), yy - ndi.map_coordinates(v, [py, px], order=1, mode="nearest")
    return py, px


def _moved(ref, region, at):
    """The photograph without load moved, where the part is in it, and where it is fully black or white (a changed area of those cannot be measured)."""
    from scipy import ndimage as ndi
    out = ndi.map_coordinates(ref, at, order=5, mode="mirror")
    hard = [ndi.map_coordinates((ref == v).astype(float), at, order=1) >= 0.5 for v in (0.0, 1.0)]
    out[hard[0]], out[hard[1]] = 0.0, 1.0
    return out, ndi.map_coordinates(region.astype(float), at, order=1, mode="constant") >= 0.5, hard[0] | hard[1]


def _drawn(P, own, shape, mm, origin, y_up):
    """Pixels inside the elements of the calculation, or None when it has none.  The nodes alone do not say where the calculation has a hole or ends in a bay."""
    T = own.get("elements")
    if T is None:
        return None
    T, n = np.asarray(T), len(P)
    if T.ndim != 2 or T.dtype.kind not in "iu" or T.shape[1] not in (3, 4, 6, 10) or not len(T) or T.min() < 0 or T.max() >= n:
        return None
    if T.shape[1] in (3, 6):
        F = T[:, :3]
    else:                                                  # tetrahedra: their sides in the seen face
        F = np.concatenate([T[:, [a, b, c]] for a, b, c in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3))])
        F = F[(P[F, 2] > P[:, 2].max() - 1e-6 * np.ptp(P, axis=0).max()).all(1)]
    q = np.column_stack([P[:, 0] / mm + origin[0], (-1.0 if y_up else 1.0) * P[:, 1] / mm + origin[1]])[F]
    out = np.zeros(shape, bool)
    lo, hi = np.floor(q.min(1)).astype(int), np.ceil(q.max(1)).astype(int) + 1
    for t, (x0, y0), (x1, y1) in zip(q, np.maximum(lo, 0), np.minimum(hi, [shape[1], shape[0]])):
        if x0 < x1 and y0 < y1:
            x, y = np.arange(x0, x1) - t[0, 0], np.arange(y0, y1)[:, None] - t[0, 1]
            (a, b), (c, d) = t[1:] - t[0]
            det = a * d - b * c
            if det:
                f, g = (x * d - y * c) / det, (y * a - x * b) / det
                out[y0:y1, x0:x1] |= (f >= -1e-9) & (g >= -1e-9) & (f + g <= 1 + 1e-9)
    from scipy import ndimage as ndi
    return ndi.binary_dilation(out, np.ones((3, 3)))       # curved edges are drawn straight: one pixel more


def _cuts(ok):
    """Rows and columns at half the squares, laid over the usable part of the picture."""
    out = []
    for ax in (1, 0):
        i = np.flatnonzero(ok.any(ax))
        out.append(np.linspace(i[0], i[-1] + 1, max(int(round((i[-1] + 1 - i[0]) / _BLOCK)), 1) * 2 + 1).round().astype(int))
    return out


def _blocks(d, ok, cuts):
    """Means over squares that are at least half usable, (3, rows, columns).  Neighbours overlap by half, so that a difference on the border of two squares lies in the middle of a
    third.  What was not measured counts as no difference: a square with a gap is not judged by a few pixels beside the gap, where the measurement is worst."""
    (r, c) = cuts
    ok = ok & np.isfinite(d).all(0)
    two = lambda a: a[..., 1:, 1:] + a[..., 1:, :-1] + a[..., :-1, 1:] + a[..., :-1, :-1]            # noqa: E731
    add = lambda a: two(np.add.reduceat(np.add.reduceat(a[..., r[0]:r[-1], c[0]:c[-1]], r[:-1] - r[0], axis=-2), c[:-1] - c[0], axis=-1))       # noqa: E731
    n = add(ok.astype(float))
    full = np.outer(r[2:] - r[:-2], c[2:] - c[:-2])
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n >= 0.5 * full, add(np.where(ok, d, 0.0)) / full, np.nan)


def _uneven(z):
    """How many times noisier than the others each square is, at least 1, from pairs that differ by noise only, (pairs, 3, rows, columns) in units of the common noise.
    Beside a gap at an edge it is up to twice as much."""
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)    # squares without a value
        return np.maximum(1.0, np.sqrt(np.nanmean(z ** 2, axis=(0, 1))))


def _ratio(em, el, ok):
    """How many times the calculated strain fits the measured one best."""
    ok = ok & np.isfinite(em).all(0)
    a, b = em[:, ok].ravel(), el[:, ok].ravel()
    s = float(b @ b)
    return float(a @ b) / s if s > 0 else float("nan")


def cad_compare_photo(photo_before, photo_after, calculation, *, mm_per_px, origin_px, region=None, still_photos=None, measured_load_n=None, y_up=False, noise_pairs=8, seed=0) -> dict:
    """計算した変位で荷重前の写真を動かし、実物の写真と同じ測定に通して比べ、写真で見える違いがあるかを雑音から決めた線で答える。

    Compare a stress calculation with photographs of the real part before and under load, both through the same measurement.

    The photograph without load is moved by the calculated displacement and then measured like the real one (:func:`fullseye.dic_displacement`), so that the errors
    of the measurement are on both sides.  Shift and turn of the camera or the part are taken out first, as a real turn; brightness and contrast are matched.  The
    limit above which a difference counts as seen comes from repeated noise, and from unloaded photographs where they are noisier, **before** the real difference is looked at; it cannot
    be set by the caller.  Of 126 simulated pairs with a right calculation (turned up to 5 degrees, shifted by up to 12 pixels, other light and patterns) none was
    reported, so the rate of false reports is below about 2.4 %; ``strain_ratio`` was off by up to 1.5 %.

    ★A difference that is not seen is not a proof: wrong supports far from the picture leave no trace in it, factors of load, Young's modulus and thickness can
    cancel, and the largest stress at an edge lies where the measurement cannot look (20 pixels from the edge of the part and of the picture).

    Args:
        photo_before: grey picture without load.  The part needs a fine random pattern.
        photo_after: grey picture under load, same camera and size.
        calculation: result of :func:`cad_solve_stress`, or ``{"nodes_mm": (n, 2 or 3), "displacement_mm": (n, 2 or 3)}``, or a CSV file of any other program
            with the columns ``x, y, ux, uy`` (``z`` too for a solid: the face with the largest z is the seen one), in mm.
        mm_per_px: size of a pixel on the part.
        origin_px: ``(column, row)`` of the calculation's point (0, 0) in the picture.
        region: true where the part is in ``photo_before``.  Default: everywhere inside the calculation; when that comes without ``elements``, holes are filled, so give it
            when there are holes.  Without it a part that is larger than the calculation is not noticed.
            Where the part is in ``photo_after`` is found from the calculation and the movement.
        still_photos: at least 3 more pictures without load.  They widen the limit where the camera is noisier than the even noise that is added
            ``noise_pairs`` times in the strength found in the pictures; they never narrow it.  The part does not move between them, so the error of reading
            between the pixels is not in them (0 without movement, 14 to 21 microstrain at a quarter of a pixel): alone they blamed a right calculation in one of
            four cases.  In 240 simulated pairs with a right calculation 3, 5 and 10 pictures, and none, blamed 0 (below 1.3 %).
            荷重なしの写真(3 枚以上)。カメラの雑音が、写真から求めた一様な雑音より大きい所でだけ限りを広げる。狭めることはない。枚数を増やしても見つけやすくはならない。
        measured_load_n: the force read from the machine.  Without it the size of the stress is not checked, whatever the picture shows.
        y_up: true when y of the calculation runs up in the picture.
        noise_pairs: repetitions for the limit, at least 4.
        seed: start of the random numbers.

    Returns:
        ``difference_seen`` (bool) and ``answer`` (the same in words, with the share of the part it holds for); ``largest_difference`` and ``limit`` (in units of the noise of a square of about 100 x 100 pixels), ``limit_from``, ``limit_samples``; ``squares`` (3, rows,
        columns: xx, yy, xy; each is half a square further than the one before); ``strain_photo``, ``strain_calculation``, ``strain_difference`` (3, rows, columns; NaN where ``usable`` is false), ``usable`` (pixels that may be
        compared), ``measured_share`` (how much of the part inside its edges was compared; the part is ``region``, whether the calculation reaches it or not),
        ``outside_share`` (how much of it has no calculation), ``not_compared`` (those pixels), ``noise_strain`` (3, for one pixel), ``smallest_strain`` (3: the
        mean difference over one square that reaches the limit); ``strain_ratio`` (photo / calculation; NaN when the calculated strain is too small to tell) with ``strain_ratio_noise``; ``stress_photo_mpa``, ``stress_calculation_mpa``
        and ``stress_difference_mpa`` (von Mises in plane stress, when the calculation brings ``young_mpa`` and ``poisson``); ``stress_size_checked`` and ``stress_size_reason``;
        ``load_ratio``; ``shift_px``, ``turn_deg``; ``notes``.

    Raises:
        ValueError: pictures of different size, a calculation that does not reach the picture, photographs that do not match each other, fewer than 3 still photographs, or no usable place left.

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
    part, drawn = np.isfinite(u), _drawn(P, own, A.shape, mm, o, y_up)
    if drawn is not None:
        part &= drawn
    whole = part
    if region is not None:
        whole = np.asarray(region)
        if whole.shape != A.shape or whole.dtype != bool:
            raise ValueError("region must be a true/false picture of the same size as the photographs")
        part = part & whole
    inner = _usable(whole)                                 # everything that should be compared, whether the calculation reaches it or not
    where = _usable(part)
    if where.sum() < _BLOCK ** 2 or not np.isfinite(_blocks(np.zeros((3,) + A.shape), where, _cuts(where))).any():
        raise ValueError(f"no place is left to compare: the calculation covers {100 * part.mean():.0f} % of the picture, and {_KEEP_OFF} pixels at every edge of the part and of the picture do not count. Check mm_per_px, origin_px and y_up")
    known = np.isfinite(u)
    u, v = _filled(u, known), _filled(v, known)

    # the movement of the whole part: first with the outline where the calculation puts it, then once more with the outline moved along
    uc, vc = u, v
    for known in (None, True):
        target = _moved(A, part, _source(uc, vc))[1]
        um, vm, em, rest = _measure(A, B, part, target, known and (uc, vc)) if target.any() else (np.full(A.shape, np.nan),) * 4
        ok = where & np.isfinite(um)
        if ok.sum() < 0.05 * where.sum():
            raise ValueError(f"the two photographs match in only {100 * ok.sum() / where.sum():.0f} % of the places to compare. Check that they show the same part, in focus, without glare, and that it moved by less than about 5 % of the picture")
        turn, shift = _rigid(u, v, um, vm, ok)
        uc, vc = _turned(u, v, turn, shift)
    C, target, hard = _moved(A, part, _source(uc, vc))
    ucm, _, ec, _ = _measure(A, C, part, target, (uc, vc))
    visible = part & _in_view(uc, vc)                    # what the movement pushed out of the picture makes a new edge
    where = _usable(visible)
    ok = where & np.isfinite(em).all(0) & np.isfinite(ec).all(0) & _full(um) & _full(ucm)
    if not where.any():
        raise ValueError("no place is left to compare: the part moved out of the picture")
    cuts = _cuts(where)
    if not np.isfinite(_blocks(em, ok, cuts)).any():
        raise ValueError(f"the photographs could be measured in only {100 * ok.sum() / where.sum():.0f} % of the places to compare, too little for one square of {_BLOCK} pixels. Check focus, pattern, light and region")

    # the limit: pairs that differ by noise only
    from scipy.stats import norm
    noise = float(np.sqrt(np.mean(rest[ok] ** 2)))         # noise of both photographs together, after the light was matched; the measured movement is used, not the calculated one
    levels = np.iinfo(np.asarray(photo_before).dtype).max if np.asarray(photo_before).dtype.kind in "ui" else 1.0
    source = f"{int(noise_pairs)} repetitions with noise of {noise * levels:.3g} grey levels, found in the photographs"
    rng = np.random.default_rng(seed)
    groups = [[_measure(A, np.where(hard, C, C + noise * rng.standard_normal(A.shape)), part, target, (uc, vc))[2] - ec for _ in range(int(noise_pairs))]]
    if stills is not None:
        # Pictures without load do not move, so the error of reading between the pixels is not in them (0 without movement, about 20
        # microstrain at a quarter of a pixel). They count where they are noisier than the repetitions, for each strain and square.
        source = f"{len(stills)} photographs without load and " + source
        groups.append([_measure(A, s, part, part, (0.0, 0.0))[2] for s in stills])
    limits = []
    for null in map(np.array, groups):
        B0 = np.array([_blocks(e, ok, cuts) for e in null])
        if not np.isfinite(B0).any(axis=(1, 2, 3)).all():
            raise ValueError("the pictures for the limit could not be measured; the photographs without load must show the same part in the same place, and the noise must be small against the pattern")
        strength = np.sqrt(np.nanmean(B0 ** 2, axis=(0, 2, 3)))
        if not (strength > 0).all():
            continue
        Z = B0 / strength[:, None, None]
        top = np.array([np.nanmax(abs(z / _uneven(np.delete(Z, k, 0)))) for k, z in enumerate(Z)])     # each pair is judged by the others, as the real one will be by all
        # The mean of the largest values of the noise pairs + _ABOVE, and at least the value that even noise of one strength passes once in 100 times among so many squares.
        limit = float(max(norm.isf(0.005 / np.isfinite(B0).any(0).sum()), top.mean() + _ABOVE))
        limits.append((limit, top, strength, _uneven(Z), np.sqrt(np.nanmean(null[:, :, ok] ** 2, axis=(0, 2))), [_ratio(ec + e, ec, ok) for e in null]))
    if not limits:
        raise ValueError("the noise of the photographs is exactly 0; give photographs from a camera, or still_photos")
    limit, top = max((x[:2] for x in limits), key=lambda x: x[0])
    sigb, sig = (np.max([x[k] for x in limits], axis=0) for k in (2, 4))
    ratio = max((x[5] for x in limits), key=lambda x: np.std(x, ddof=1))

    # only now the real difference
    d = em - ec
    each = np.array([_blocks(d, ok, cuts) / x[2][:, None, None] / x[3] for x in limits])
    squares = np.take_along_axis(each, np.where(np.isfinite(each), abs(each), np.inf).argmin(0)[None], 0)[0]   # measured with the stronger noise
    big = float(np.nanmax(abs(squares)))
    seen = big > limit
    outside = inner & ~_usable(part)                       # no calculation there, or too near to its end
    # how much the calculation itself stretches the part, against what the measurement makes of a movement without strain
    from dic import strain_from_displacement
    pure = np.array(strain_from_displacement(np.where(part, uc, np.nan), np.where(part, vc, np.nan), _STRAIN, "green", region=part))
    both = ok & np.isfinite(pure).all(0)
    rms = lambda e: float(np.sqrt(np.mean(e[:, both] ** 2))) if both.any() else 0.0            # noqa: E731
    told, floor = rms(pure), 3 * rms(ec - pure)
    known = told > floor
    hide = lambda e: np.where(ok, e, np.nan)               # noqa: E731
    out = {"difference_seen": bool(seen), "largest_difference": big, "limit": limit, "limit_from": source, "limit_samples": top, "squares": squares,
           "strain_photo": hide(em), "strain_calculation": hide(ec), "strain_difference": hide(d), "usable": ok, "noise_strain": sig,
           "strain_ratio": _ratio(em, ec, ok) if known else float("nan"), "strain_ratio_noise": float(np.std(ratio, ddof=1)) if known else float("nan"), "shift_px": shift, "turn_deg": float(np.degrees(turn)),
           "measured_share": float(ok.sum() / inner.sum()), "outside_share": float(outside.sum() / inner.sum()), "not_compared": inner & ~ok, "smallest_strain": limit * sigb}
    E, nu = own.get("young_mpa"), own.get("poisson")
    out["stress_photo_mpa"] = out["stress_calculation_mpa"] = out["stress_difference_mpa"] = None
    if E is not None and nu is not None:
        def mises(e):
            c = E / (1 - nu * nu)
            sx, sy, t = c * (e[0] + nu * e[1]), c * (e[1] + nu * e[0]), E / (1 + nu) * e[2]
            return np.sqrt(sx * sx - sx * sy + sy * sy + 3 * t * t)
        out["stress_photo_mpa"], out["stress_calculation_mpa"] = hide(mises(em)), hide(mises(ec))
        out["stress_difference_mpa"] = out["stress_photo_mpa"] - out["stress_calculation_mpa"]
    small = out["smallest_strain"] * 1e6
    size = f" (about {E * small[0] * 1e-6:.2g} MPa along x)" if E is not None else ""
    notes = [f"places nearer than {_KEEP_OFF} pixels ({_KEEP_OFF * mm:.3g} mm) to an edge of the part or of the picture are not compared; the largest stress is often there",
             "supports and loads far from the picture can be wrong without a trace in it",
             f"a difference is seen from about {small[0]:.0f} / {small[1]:.0f} / {small[2]:.0f} microstrain (xx / yy / xy){size}, as the mean over one square; a smaller one is not",
             "not found, whatever the picture shows: load, Young's modulus and thickness that are wrong by factors that cancel, for example 10 % more load on a 10 % stiffer or thicker part"]
    if seen:
        notes.append("the calculation is not the only possible reason of a difference: a changed distance to the camera, a warmer part, a moved shadow edge or paint that shines on one side look like strain too")
    ratio, spread = out["strain_ratio"], out["strain_ratio_noise"]
    if abs(ratio - 1) > max(0.02, 4 * spread):
        notes.append(f"over the whole picture the photographs show {ratio:.3f} times the calculated strain (+- {spread:.3f}): load, Young's modulus or thickness of the calculation may be off by that factor")
    if not known:
        notes.append(f"no factor between photograph and calculation is given: the calculated strain ({1e6 * told:.2g} microstrain) is too small against the errors of the measurement ({1e6 * floor:.2g})")
    share, gone = out["measured_share"], inner & ~outside & ~where
    if outside.any() and out["outside_share"] >= 0.001:
        i, j = np.nonzero(outside)
        notes.append(f"★{100 * out['outside_share']:.2g} % of the part lies where there is no calculation, or within {_KEEP_OFF} pixels of its end (between rows {i.min()} and {i.max()}, columns {j.min()} and {j.max()}): "
                     "nothing was compared there and nothing is known about it")
    if region is None and part.mean() < 0.99:
        notes.append(f"the calculation covers {100 * part.mean():.0f} % of the picture and no region was given: if the part goes on outside the calculation, nothing is known about it there")
    if gone.sum() > 0.01 * inner.sum():
        notes.append(f"{100 * gone.sum() / inner.sum():.2g} % of the part moved out of the picture or too near to its edge, and was not compared")
    blind = int((np.isfinite(_blocks(np.zeros((3,) + A.shape), where, cuts)) & ~np.isfinite(squares)).any(0).sum())
    lost = float((where & ~ok).sum() / where.sum())
    if blind or lost > 0.02:
        notes.append(f"{100 * lost:.0f} % of the places to compare could not be measured (light, focus, pattern, damage){f', {blind} squares have no value' if blind else ''}; a difference there is not ruled out")
    out["answer"] = "a difference is seen" if seen else f"no difference is seen in the {100 * share:.3g} % of the part that could be compared" + ("" if share > 0.995 else "; nothing can be said about the rest")
    if region is None and drawn is None:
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
            why = "the measured load agrees with the load of the calculation within 2 %; thickness and Young's modulus are taken from the calculation, measure them too" if same else f"the measured load is {F / L:.3f} times the load of the calculation; calculate again with the measured one"
    if checked and (seen or abs(ratio - 1) > max(0.02, 4 * spread)):
        checked, why = False, "the measured load agrees, but the photographs show another strain than the calculation"
    if checked and not known:
        checked, why = False, "the measured load agrees, but the calculated strain is too small to be checked with these photographs"
    if checked and share < 0.98:
        why += f"; only {100 * share:.3g} % of the part was compared"
    out["stress_size_checked"], out["stress_size_reason"] = checked, why
    out["notes"] = notes
    return out
