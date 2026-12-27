"""Background-oriented schlieren (BOS): the apparent shift of a background pattern seen through air of uneven density,
synthesised from a density field, and the inverse, from the measured shift back to the density.

Light bends towards the higher refractive index. With the Gladstone-Dale relation ``n - 1 = K rho`` (air: ``K`` about
2.26e-4 m^3/kg) a ray that crosses a layer of depth ``W`` in which the density varies only across the line of sight is
deflected by the angle (small angles, the layer thin against the distances)::

    eps = W K grad(rho)        (radians, a vector in the plane of the layer)

and, with the background at the distance ``Z_D`` behind the layer, meets the background ``Z_D eps`` away from where it
would have met it. A camera pixel therefore sees the background point ``x + Z_D eps / p_b`` (``p_b`` the size of an
image pixel on the background), so the pattern appears moved by ``-Z_D eps / p_b`` pixels, which is what an optical
flow or PIV between the reference and the distorted image measures (``shift_rc_px``).

``bos_synth`` makes the distorted image of a given background for a density field sampled on the image grid, and returns
the shift it applied (the truth). ``bos_measure`` measures the shift with :func:`flow.optical_flow_lk`,
:func:`flow.optical_flow_hs` or :func:`pivops.piv_cross_correlate`, turns it into the deflection and into the gradient of
the density, and integrates that gradient (a Poisson equation solved with the discrete cosine transform) into the
density change against the edge of the field.

Closed-form truth used by the tests: a Gaussian bump of temperature ``T = T0 + dT exp(-r^2 / (2 s^2))`` in air at
101325 Pa (ideal gas, ``rho = p / (R T)``, ``R`` = 287.05 J/(kg K)) with ``T0`` = 293.15 K, ``dT`` = 30 K, ``s`` = 10 mm and
``W`` = 50 mm deflects by at most 7.51e-5 rad (at ``r`` = 10.6 mm), which moves the background 0.5 m behind by 37.6 um.

Coordinates are (row, col) with the centre of a pixel at integer coordinates; ``shift_rc_px`` and ``deflection_rad`` are
stacked as (row, col) components, shape (2, H, W). Units are in the names (``_m``, ``_px``, ``_rad``, ``_kg_m3``).
numpy only here; the measurement uses the existing flow and PIV functions.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

__all__ = ["bos_synth", "bos_measure", "bos_density_from_temperature"]

_K_AIR = 2.26e-4          # Gladstone-Dale constant of air, m^3/kg (visible light)
_R_AIR = 287.05           # specific gas constant of dry air, J/(kg K)
_UNSEEN_MIN = 0.05        # a smaller share of the picture with a direction that is not seen does not change the answer
_LINES = 0.1              # weakest against strongest squared grey slope in a window: below this the pattern may be lines


def _pos(v, name, op):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x) or x <= 0.0:
        raise ValueError("%s: %s must be finite and > 0 (got %r)" % (op, name, v))
    return x


def _field(a, name, op, min_side=4):
    A = np.asarray(a, dtype=np.float64)
    if A.ndim != 2 or min(A.shape) < min_side:
        raise ValueError("%s: %s must be a 2-D array of at least %d x %d (got shape %s)" % (op, name, min_side, min_side, A.shape))
    if not np.all(np.isfinite(A)):
        raise ValueError("%s: %s must be finite" % (op, name))
    return A


def bos_density_from_temperature(temperature_k, pressure_pa=101325.0, gas_constant_j_kg_k=_R_AIR):
    """温度の分布から空気の密度を求める(理想気体)。

    Density of an ideal gas (default dry air) from its temperature: ``rho = p / (R T)`` -> array in kg/m^3.

    Raises ValueError for no temperature at all, or one that is not finite or not above 0 K.

    Example::

        import bos

        rho = bos.bos_density_from_temperature([273.15, 293.15])   # 0 and 20 degrees Celsius at 1 atm
        assert abs(rho[1] - 1.204) < 0.001
    """
    op = "bos_density_from_temperature"
    T = np.asarray(temperature_k, dtype=np.float64)
    if T.size == 0:
        raise ValueError("%s: temperature_k is empty; give at least one temperature" % op)
    if not np.all(np.isfinite(T)) or np.any(T <= 0.0):
        raise ValueError("%s: temperature_k must be finite and > 0" % op)
    return _pos(pressure_pa, "pressure_pa", op) / (_pos(gas_constant_j_kg_k, "gas_constant_j_kg_k", op) * T)


def _deflection(rho, pix_o, depth, K):
    g_r, g_c = np.gradient(rho, pix_o, edge_order=2)
    return np.stack([depth * K * g_r, depth * K * g_c])


def _cubic_sample(img, rr, cc):
    """Keys cubic convolution (a = -1/2) at (rr, cc), the border repeated."""
    H, W = img.shape
    r0 = np.floor(rr).astype(np.int64)
    c0 = np.floor(cc).astype(np.int64)
    fr, fc = rr - r0, cc - c0

    def w(t):
        t = np.abs(t)
        return np.where(t <= 1.0, (1.5 * t - 2.5) * t * t + 1.0,
                        np.where(t < 2.0, ((-0.5 * t + 2.5) * t - 4.0) * t + 2.0, 0.0))
    out = np.zeros(rr.shape)
    for i in range(-1, 3):
        wr = w(fr - i)
        ri = np.clip(r0 + i, 0, H - 1)
        for j in range(-1, 3):
            out += wr * w(fc - j) * img[ri, np.clip(c0 + j, 0, W - 1)]
    return out


def bos_synth(background, density_kg_m3, object_pixel_size_m, depth_m, background_distance_m, background_pixel_size_m,
              gladstone_dale_m3_kg=_K_AIR):
    """密度にむらのある空気を通して見た背景の画像と、背景の見かけのずれを作る(BOS の合成)。

    The image of ``background`` seen through a layer of uneven density -> dict.

    ``background``: the reference image (H, W), as the camera sees it with no flow. ``density_kg_m3``: the density of the
    layer on the same grid (only its gradient matters). ``object_pixel_size_m``: the size of an image pixel in the plane
    of the layer; ``depth_m``: the depth of the layer along the line of sight (the density is taken as constant along it);
    ``background_distance_m``: from the layer to the background; ``background_pixel_size_m``: the size of an image pixel
    on the background.

    Returns ``image`` (the distorted image, Keys cubic interpolation, the border repeated), ``shift_rc_px`` (2, H, W, the
    apparent shift of the pattern, the truth for a flow measurement from ``background`` to ``image``),
    ``deflection_rad`` (2, H, W) and ``max_shift_px``. Raises ValueError for arrays of different shape, values that are
    not finite, or lengths that are not above 0.

    Example::

        import numpy as np
        import bos
        import pivops

        r, c = np.mgrid[0:96, 0:96] - 48.0
        T = 293.15 + 30.0 * np.exp(-(r ** 2 + c ** 2) / (2 * 14.0 ** 2))       # a warm spot, 30 K above the room
        rho = bos.bos_density_from_temperature(T)
        pattern = pivops.piv_synth_particles((96, 96), density=0.08, diameter_px=2.5, seed=0)[0]
        s = bos.bos_synth(pattern, rho, 7e-4, 0.05, 2.0, 7e-4)
        assert s["image"].shape == (96, 96) and 0.1 < s["max_shift_px"] < 0.3
    """
    op = "bos_synth"
    B = _field(background, "background", op)
    rho = _field(density_kg_m3, "density_kg_m3", op)
    if B.shape != rho.shape:
        raise ValueError("%s: background %s and density_kg_m3 %s must have the same shape" % (op, B.shape, rho.shape))
    pix_o = _pos(object_pixel_size_m, "object_pixel_size_m", op)
    depth = _pos(depth_m, "depth_m", op)
    zd = _pos(background_distance_m, "background_distance_m", op)
    pix_b = _pos(background_pixel_size_m, "background_pixel_size_m", op)
    K = _pos(gladstone_dale_m3_kg, "gladstone_dale_m3_kg", op)
    eps = _deflection(rho, pix_o, depth, K)
    d = zd * eps / pix_b                                  # where each pixel now looks, in background pixels
    H, W = B.shape
    rr, cc = np.mgrid[0:H, 0:W].astype(np.float64)
    img = _cubic_sample(B, rr + d[0], cc + d[1])
    shift = -d
    return {"image": img, "shift_rc_px": shift, "deflection_rad": eps,
            "max_shift_px": float(np.max(np.hypot(shift[0], shift[1])))}


def _poisson_neumann(f_r, f_c, h):
    """rho with grad(rho) closest to (f_r, f_c) in least squares, Neumann border, via the DCT-II; mean 0."""
    H, W = f_r.shape
    # divergence on the compact stencil: the gradient averaged onto the cell faces, no flux through the border; with the
    # DCT-II eigenvalues below this is the 5-point Laplacian with a Neumann border, solved exactly
    fr = np.zeros((H + 1, W))
    fr[1:-1] = 0.5 * (f_r[1:] + f_r[:-1])
    fc = np.zeros((H, W + 1))
    fc[:, 1:-1] = 0.5 * (f_c[:, 1:] + f_c[:, :-1])
    div = (fr[1:] - fr[:-1]) / h + (fc[:, 1:] - fc[:, :-1]) / h
    F = _dct2(div)
    kr = (2.0 * np.cos(np.pi * np.arange(H) / H) - 2.0) / (h * h)
    kc = (2.0 * np.cos(np.pi * np.arange(W) / W) - 2.0) / (h * h)
    den = kr[:, None] + kc[None, :]
    den[0, 0] = 1.0
    U = F / den
    U[0, 0] = 0.0
    return _idct2(U)


def _dct1(a, axis):
    n = a.shape[axis]
    ext = np.concatenate([a, np.flip(a, axis=axis)], axis=axis)
    F = np.fft.rfft(ext, axis=axis)
    F = np.take(F, np.arange(n), axis=axis)
    shape = [1] * a.ndim
    shape[axis] = n
    tw = np.exp(-1j * np.pi * np.arange(n) / (2 * n)).reshape(shape)
    return np.real(F * tw)


def _idct1(A, axis):
    n = A.shape[axis]
    shape = [1] * A.ndim
    shape[axis] = n
    tw = np.exp(1j * np.pi * np.arange(n) / (2 * n)).reshape(shape)
    F = A * tw
    pad = [(0, 0)] * A.ndim
    pad[axis] = (0, 1)
    F = np.pad(F, pad)
    ext = np.fft.irfft(F, n=2 * n, axis=axis)
    return np.take(ext, np.arange(n), axis=axis)


def _dct2(a):
    return _dct1(_dct1(a, 0), 1)


def _idct2(A):
    return _idct1(_idct1(A, 1), 0)


def _to_pixels(f, rows, cols, H, W):
    """A field on the grid (rows, cols) read linearly at every pixel, the border repeated."""
    if f.shape == (H, W):
        return f
    g = np.stack([np.interp(np.arange(W), cols, line) for line in f])
    return np.stack([np.interp(np.arange(H), rows, line) for line in g.T], axis=1)


def _box(a, win):
    """Mean over a window of about *win* pixels round every pixel, the border repeated."""
    k = max(int(win) // 2, 1)
    for ax in (0, 1):
        pad = [(k + 1, k) if x == ax else (0, 0) for x in (0, 1)]
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax)
        n = c.shape[ax]
        a = (np.take(c, np.arange(2 * k + 1, n), axis=ax) - np.take(c, np.arange(0, n - 2 * k - 1), axis=ax)) / (2 * k + 1)
    return a


def _unseen(A, Bd, shift, rows, cols, method, win):
    """Where the pattern shows a shift across its lines only (stripes) -> (mask, unit vector across the lines (2, h, w))
    on the measured grid.

    Two things hide the shift along the lines: the method does not read it back (tried with a known shift down and one to
    the right), or what varies along them is no more than the noise between the two pictures."""
    H, W = A.shape
    g_r, g_c = np.gradient(A)
    rr_, cc_, rc_ = _box(g_r * g_r, win), _box(g_c * g_c, win), _box(g_r * g_c, win)
    mean, half = 0.5 * (rr_ + cc_), np.hypot(0.5 * (rr_ - cc_), rc_)
    strong, weak = mean + half, np.maximum(mean - half, 0.0)
    turn = 0.5 * np.arctan2(2.0 * rc_, rr_ - cc_)
    across = np.stack([np.cos(turn), np.sin(turn)])                   # (row, col), the direction the picture changes in
    if len(rows) != H or len(cols) != W:
        at = np.ix_(np.clip(np.rint(rows).astype(int), 0, H - 1), np.clip(np.rint(cols).astype(int), 0, W - 1))
        strong_g, weak_g, across_g = strong[at], weak[at], np.stack([a[at] for a in across])
    else:
        strong_g, weak_g, across_g = strong, weak, across
    textured = strong_g > 1e-4 * float(strong.max())
    lines = textured & (weak_g < _LINES * strong_g)
    if float(np.mean(lines)) <= _UNSEEN_MIN:
        return np.zeros_like(lines), across_g
    # noise of one picture from what is left between the two after the measured shift is taken out
    rr, cc = np.mgrid[0:H, 0:W].astype(np.float64)
    seen = np.where(np.isfinite(shift), shift, 0.0)
    seen = np.where(lines, across_g * np.sum(across_g * seen, axis=0), seen)
    full = np.stack([_to_pixels(k, rows, cols, H, W) for k in seen])
    left = _cubic_sample(Bd, rr + full[0], cc + full[1]) - A
    noise = 0.5 * (1.4826 * float(np.median(np.abs(left - np.median(left))))) ** 2      # variance of one picture
    along = np.stack([-across_g[1], across_g[0]])
    back = np.zeros(lines.shape)
    for a in (0, 1):                                                  # the part of a known shift along the lines read back
        d = [0.25 * (a == 0), 0.25 * (a == 1)]
        got = _measure_shift(A, _cubic_sample(A, rr - d[0], cc - d[1]), method, win)[0] / 0.25
        back += along[a] * np.sum(along * np.where(np.isfinite(got), got, 0.0), axis=0)
    # central differences of white noise have half its variance
    lines = lines & ((back < 0.5) | (weak_g < 4.0 * 0.5 * noise))
    return (lines if float(np.mean(lines)) > _UNSEEN_MIN else np.zeros_like(lines)), across_g


def _dst(a, axis):
    """Sine transform (type I) along *axis*; twice gives back the input times 2 (n + 1)."""
    n = a.shape[axis]
    a = np.moveaxis(a, axis, -1)
    z = np.zeros(a.shape[:-1] + (1,))
    F = np.fft.rfft(np.concatenate([z, a, z, -a[..., ::-1]], axis=-1), axis=-1)
    return np.moveaxis(-F.imag[..., 1:n + 1], -1, axis)


def _density_from_part(g, lines, across, h):
    """The density (0 on the edge) whose gradient agrees with *g* (2, H, W) where it was measured: everywhere, but only
    across the lines where *lines* is true. Least squares by conjugate gradients on the cells between the pixels; a weight
    of 1/1000 on the whole gradient keeps rows that nothing ties together from drifting apart."""
    H, W = lines.shape
    P = np.stack([np.where(lines, across[0] ** 2, 1.0), np.where(lines, across[1] ** 2, 1.0),
                  np.where(lines, across[0] * across[1], 0.0)])
    f = np.stack([P[0] * g[0] + P[2] * g[1], P[2] * g[0] + P[1] * g[1]])

    def cell(x):
        return 0.25 * (x[..., 1:, 1:] + x[..., 1:, :-1] + x[..., :-1, 1:] + x[..., :-1, :-1])
    Pc, fc = cell(P), cell(f)

    def grad(x):
        x = np.pad(x, 1)
        d0, d1 = x[1:] - x[:-1], x[:, 1:] - x[:, :-1]
        return np.stack([0.5 * (d0[:, 1:] + d0[:, :-1]), 0.5 * (d1[1:] + d1[:-1])]) / h

    def back(q):                                                       # the transpose of grad
        out = np.zeros((H, W))
        for sr in (0, 1):
            for sc in (0, 1):
                out[sr:H - 1 + sr, sc:W - 1 + sc] += 0.5 * ((2 * sr - 1) * q[0] + (2 * sc - 1) * q[1]) / h
        return out[1:-1, 1:-1]

    def stiff(x):
        x = np.pad(x, 1)
        return (4 * x[1:-1, 1:-1] - x[2:, 1:-1] - x[:-2, 1:-1] - x[1:-1, 2:] - x[1:-1, :-2]) / (h * h)
    n0, n1 = H - 2, W - 2
    eig = ((2.0 - 2.0 * np.cos(np.pi * np.arange(1, n0 + 1) / (n0 + 1)))[:, None]
           + (2.0 - 2.0 * np.cos(np.pi * np.arange(1, n1 + 1) / (n1 + 1)))[None, :]) / (h * h)

    def solve(r):
        return _dst(_dst(_dst(_dst(r, 0), 1) / eig, 0), 1) / (4.0 * (n0 + 1) * (n1 + 1))

    def A(x):
        q = grad(x)
        return back(np.stack([Pc[0] * q[0] + Pc[2] * q[1], Pc[2] * q[0] + Pc[1] * q[1]])) + 1e-3 * stiff(x)
    r = back(fc)
    x = np.zeros((n0, n1))
    z = solve(r)
    p, rz = z, float(np.sum(r * z))
    stop = 1e-16 * rz
    for _ in range(600):
        if rz <= stop or rz == 0.0:
            break
        q = A(p)
        a = rz / float(np.sum(p * q))
        x, r = x + a * p, r - a * q
        z = solve(r)
        rz, old = float(np.sum(r * z)), rz
        p = z + rz / old * p
    return np.pad(x, 1)


def _measure_shift(A, B, method, win):
    """The shift (row, col) of the pattern from A to B, with the rows and columns it belongs to."""
    if method == "piv":
        from pivops import piv_cross_correlate
        flow, info = piv_cross_correlate(A, B, window=win, overlap=0.75)
        return (np.asarray(flow, dtype=np.float64), np.asarray(info["rows"], dtype=np.float64),
                np.asarray(info["cols"], dtype=np.float64))
    from flow import optical_flow_hs, optical_flow_lk
    if method == "lk":
        u, v = optical_flow_lk(A, B, window=win)
    else:
        # the smoothness weight of optical_flow_hs is for grey values of a fixed spread: bring any picture to it
        k = 0.45 / max(float(np.std(A)), 1e-300)
        u, v = optical_flow_hs(k * A, k * B)
    return (np.stack([np.asarray(v, dtype=np.float64), np.asarray(u, dtype=np.float64)]),
            np.arange(A.shape[0], dtype=np.float64), np.arange(A.shape[1], dtype=np.float64))


def bos_measure(reference, distorted, object_pixel_size_m, depth_m, background_distance_m, background_pixel_size_m,
                gladstone_dale_m3_kg=_K_AIR, method="lk", window=15):
    """背景の元の画像とゆがんだ画像から、間にある空気の密度の変化を求める(BOS の計測)。

    Density change of the layer from the reference and the distorted image of the background -> dict.

    The shift of the pattern is measured with ``method``: ``"lk"`` (:func:`flow.optical_flow_lk`, ``window`` its
    window, default), ``"hs"`` (:func:`flow.optical_flow_hs`) or ``"piv"`` (:func:`pivops.piv_cross_correlate`, ``window``
    its window, rounded up to an even size of at least 8; the result is on the grid of the window centres). The other
    arguments are those of :func:`bos_synth`.

    Returns ``shift_rc_px`` and ``deflection_rad`` (2, h, w), ``density_change_kg_m3`` (h, w; the density minus its mean
    on the edge of the field, which is taken as the surrounding air; a BOS image fixes the density only up to a
    constant), ``rows_px`` / ``cols_px`` (the centres of the measured grid), ``method`` and ``shift_response`` (the measured shift is given to the reference and measured
    again: the part of it that is read back, near 1 for a good pattern), ``unseen_share`` and ``unseen_direction_deg``.

    A pattern of lines shows a shift across them only (the aperture problem). ``unseen_share`` is the part of the picture
    where the shift along the pattern cannot be seen (0 when it is 5 % or less) and ``unseen_direction_deg`` the direction
    of the lines there, 0 to 180 counterclockwise from the +column axis (None when there are none or they run in several
    directions). There ``shift_rc_px`` and ``deflection_rad`` hold only the part across the lines, and the density is
    worked out from that part and from still air all round the edge, with a warning. Of 200 compact dips in front of stripes of
    any direction ``"lk"`` read 194 within 25 % without noise and 196 with noise of 2 % of the contrast, but only 54 with
    10 %; ``"hs"`` reads them about 15 % too small, and ``"piv"`` is not for stripes. Crossed lines, or lines
    with a faint texture, are left to ``"lk"``: with ``"hs"`` and ``"piv"`` 6 of 240 dips were off by more than 25 % with no
    warning. A background of dots needs none of this.
 The integration assumes the
    field reaches the surrounding air at the edge; a flow that leaves the field makes the edge values wrong.
    Warns when a patch of the reference has no pattern (the shift there is taken as 0) and when ``shift_response`` is below 0.88 or
    above 1.2: a pattern of 1 to 2 px reads a third too small with ``"lk"``; when one direction of the pattern is read
    back worse than 0.75 or 1.35 of itself; and when ``unseen_share`` is not 0.
    Raises ValueError for images of different shape, values that are not finite, lengths not above 0 or an unknown
    method.

    Example::

        import numpy as np
        import bos
        import pivops

        r, c = np.mgrid[0:96, 0:96] - 48.0
        T = 293.15 + 30.0 * np.exp(-(r ** 2 + c ** 2) / (2 * 14.0 ** 2))       # a warm spot, 30 K above the room
        rho = bos.bos_density_from_temperature(T)
        pattern = pivops.piv_synth_particles((96, 96), density=0.08, diameter_px=2.5, seed=0)[0]
        s = bos.bos_synth(pattern, rho, 7e-4, 0.05, 2.0, 7e-4)
        m = bos.bos_measure(pattern, s["image"], 7e-4, 0.05, 2.0, 7e-4)
        dip = rho.min() - rho[0].mean()
        assert abs(m["density_change_kg_m3"].min() / dip - 1.0) < 0.1
    """
    op = "bos_measure"
    A = _field(reference, "reference", op, 16)
    Bd = _field(distorted, "distorted", op, 16)
    if A.shape != Bd.shape:
        raise ValueError("%s: reference %s and distorted %s must have the same shape" % (op, A.shape, Bd.shape))
    pix_o = _pos(object_pixel_size_m, "object_pixel_size_m", op)
    depth = _pos(depth_m, "depth_m", op)
    zd = _pos(background_distance_m, "background_distance_m", op)
    pix_b = _pos(background_pixel_size_m, "background_pixel_size_m", op)
    K = _pos(gladstone_dale_m3_kg, "gladstone_dale_m3_kg", op)
    if method not in ("lk", "hs", "piv"):
        raise ValueError("%s: method must be 'lk', 'hs' or 'piv' (got %r)" % (op, method))
    H, W = A.shape
    win = int(window)
    if method == "piv":
        win = max(8, int(math.ceil(float(window))))
        win += win % 2
    shift, rows, cols = _measure_shift(A, Bd, method, win)
    h_grid = pix_o * (float(rows[1] - rows[0]) if method == "piv" and len(rows) > 1 else (win if method == "piv" else 1.0))
    lines, across = _unseen(A, Bd, shift, rows, cols, method, win)
    unseen = float(np.mean(lines))
    heading = None
    if unseen > 0.0:
        # along the lines nothing was measured: what the method gives there is kept out of the answer
        shift = np.where(lines, across * np.sum(across * np.where(np.isfinite(shift), shift, 0.0), axis=0), shift)
        twice = np.mean(((across[0] + 1j * across[1]) ** 2)[lines])       # the lines of one direction agree
        if abs(twice) > 0.9:
            heading = float(np.degrees(0.5 * np.angle(twice))) % 180.0    # across, from +row towards +col = along, from +col up
    # the pattern is tried on a shift that is known, the one just measured: a pattern that reads too small does so again
    rr, cc = np.mgrid[0:H, 0:W].astype(np.float64)
    known = np.where(np.isfinite(shift), shift, 0.0)
    if float(np.max(np.hypot(known[0], known[1]))) < 0.02:
        known = np.stack([np.zeros(shift.shape[1:]), np.full(shift.shape[1:], 0.25)])      # nothing moved: a plain shift
    full = np.stack([_to_pixels(k, rows, cols, H, W) for k in known])
    trial = _measure_shift(A, _cubic_sample(A, rr - full[0], cc - full[1]), method, win)[0]
    trial = np.where(np.isfinite(trial), trial, 0.0)
    trial = np.where(lines, across * np.sum(across * trial, axis=0), trial)
    response = float(np.sum(trial * known) / np.sum(known * known))
    if not 0.88 <= response <= 1.2:
        warnings.warn("%s: a known shift of the size measured here is read back as %.2f of itself with this pattern and method %r, "
                      "so the density change is off by about that factor. Use dots of about 2.5 px or more, a smaller window, or "
                      "another method" % (op, response, method), stacklevel=2)
    else:
        # a strong direction of the pattern can hide that the other one is read too small
        parts = []
        for e in (across, np.stack([-across[1], across[0]])):
            k, got = np.sum(e * known, axis=0)[~lines], np.sum(e * trial, axis=0)[~lines]
            if np.sum(k * k) > 0.05 * np.sum(known * known):
                parts.append(float(np.sum(got * k) / np.sum(k * k)))
        if parts and not (min(parts) >= 0.75 and max(parts) <= 1.35):
            warnings.warn("%s: a known shift is read back well in one direction of this pattern and as %.2f of itself in the other "
                          "(method %r), so the density change is off. Use dots, or method 'lk'"
                          % (op, max(parts, key=lambda q: abs(q - 1.0)), method), stacklevel=2)
    lost = ~np.all(np.isfinite(shift), axis=0)
    # no pattern, no measurement: a flat patch of the background gives a shift of 0, which would read as still air
    k = win
    small = A[: H // k * k, : W // k * k].reshape(H // k, k, W // k, k)
    flat = float(np.mean(np.ptp(small, axis=(1, 3)) <= 0.02 * np.ptp(A))) if np.ptp(A) > 0 else 1.0
    if flat > 0.0 or np.any(lost):
        warnings.warn("%s: %.0f %% of the %d px patches of the reference have no pattern and %.0f %% of the shifts are not finite; "
                      "the shift there is taken as 0 (still air), which is a guess. Use a background with dots everywhere"
                      % (op, 100.0 * flat, k, 100.0 * float(np.mean(lost))), stacklevel=2)
        shift = np.where(np.isfinite(shift), shift, 0.0)
    eps = -shift * pix_b / zd
    g = eps / (depth * K)
    if unseen > 0.0 and min(lines.shape) >= 4:
        rho = _density_from_part(g, lines, across, h_grid)
    else:
        rho = _poisson_neumann(g[0], g[1], h_grid)
    if unseen > 0.0:
        warnings.warn("%s: in %.0f %% of the picture the pattern is lines%s, and a shift along them cannot be seen. There the shift and "
                      "the deflection are only the part across the lines, and the density is worked out from that part and from still "
                      "air all round the edge: right only if the flow stays inside the picture. Use a background of dots"
                      % (op, 100.0 * unseen, "" if heading is None else " at %.0f degrees (counterclockwise from the columns' axis)" % heading),
                      stacklevel=2)
    edge = np.concatenate([rho[0], rho[-1], rho[1:-1, 0], rho[1:-1, -1]])
    rho = rho - float(edge.mean())
    return {"shift_rc_px": shift, "deflection_rad": eps, "density_change_kg_m3": rho,
            "rows_px": rows, "cols_px": cols, "method": method, "shift_response": response,
            "unseen_share": unseen, "unseen_direction_deg": heading}
