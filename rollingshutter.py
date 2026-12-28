"""Rolling shutter: the distortion from rows read one after another while things move, and taking it out.

The time for row ``r`` is ``(r - reference_row) * line_time_s`` for ``read_from="top"`` and
``(reference_row - r) * line_time_s`` for ``read_from="bottom"``. Choose the direction in the supplied array.
入力配列での読み出し順を指定する。``top`` は上の行から、``bottom`` は下の行から。
Whatever moves in the image plane meanwhile lands on each row where it was at that row's time: a conveyor shears the picture, a turn
bends straight lines, a vibration makes them wavy.

Motion is a dict, or a list of them (their displacements add):

* ``{"kind": "translation", "velocity_px_s": (v_row, v_col)}``: a conveyor or a panning camera;
* ``{"kind": "rotation", "omega_deg_s": w, "center_rc": (r, c)}``: turning in the image plane, counter-clockwise
  as seen (rows down), about ``center_rc`` (default the image centre);
* ``{"kind": "vibration", "amplitude_px": (a_row, a_col), "frequency_hz": f, "phase_deg": p}``: displacement
  ``a (sin(2 pi f t + p) - sin p)``.

``rs_distort(image, motion, line_time_s)`` makes the rolling-shutter picture of an image taken all at once at
``t = 0`` (to test with); ``rs_correct(image, motion, line_time_s)`` takes the distortion out and says per pixel
whether it could: ``flags`` 0 corrected, 1 not seen (the point was outside the frame at its row's time, or rows
fold over: the motion along the columns of rows is near one row per row time), 2 the correction there depends on
depth (``depth=`` given and the motion changes by more than ``depth_tolerance_px`` within 1 px: a depth step, where
points may hide each other). Without ``depth`` every point is taken to move alike, which holds for a part on a
conveyor seen face on, and for a camera rotation; a camera moving past a scene of different depths breaks it,
and the result says so.

``rs_estimate_motion(image_a, image_b, frame_interval_s, line_time_s)`` reads a constant translation and rotation
from two pictures of the same scene a known time apart (block matching, least squares).
``rs_estimate_from_line(points_rc, line_time_s, true_angle_deg=None)`` reads it from points on one edge known to
be straight: the vibration along the columns (bending of the edge, sinusoid fitted over a grid of frequencies),
and with the edge's true angle also the translation along the columns.

Where to find ``line_time_s``. In an industrial camera's data sheet it is the "line period", "row time", "line
readout time" or "sensor readout time / rows" (some give it as the step of the exposure time). Take the value for the
pixel format and link speed in use: a slower format or cable makes it longer. If only the frame's readout time is
given, divide it by the number of rows *read* (with binning or a region of interest, those rows). ``1 / frame rate /
rows`` is only right when the camera runs at its highest rate; at any lower rate it is too long. To measure it, take
a picture of a plain surface lit by an LED driven at a known frequency f (1 kHz, exposure well below 1 ms): the bands
are ``P`` rows apart and ``line_time_s = 1 / (f P)``. Under a global shutter every row is exposed at once: the
picture is not distorted and none of this is needed (the data sheet says "global shutter"; no bands appear in the
test above). A flash in a dark room, shorter than the time in which all rows are exposed together, does the same.

What it does not do: motion blur within a row's exposure, lens distortion, a speed that changes faster than the
model. The notes give the errors measured, also outside the model.
"""
from __future__ import annotations

import math

import numpy as np
from lazy_scipy import ndimage

#: The search for the row a point was read at stops when it has settled; at most this many passes (rows near folding).
_MAX_PASSES = 60

_KINDS = ("translation", "rotation", "vibration")
#: Optional standard deviations, as the estimates give them; rs_correct turns them into a position error.
_SD_KEYS = {"translation": {"velocity_sd_px_s"}, "rotation": {"omega_sd_deg_s"},
            "vibration": {"displacement_sd_px", "fit_covariance", "rows_measured", "other_fits"}}


def _image(a, op):
    x = np.asarray(a, dtype=np.float64)
    if x.ndim not in (2, 3) or x.shape[0] < 4 or x.shape[1] < 4 or (x.ndim == 3 and x.shape[2] > 4):
        raise ValueError("%s: image must be (H, W) or (H, W, C) with C <= 4 and H, W >= 4 (got shape %s)"
                         % (op, x.shape))
    if np.any(np.isinf(x)) or not np.any(np.isfinite(x)):
        raise ValueError("%s: image must have finite values (NaN marks pixels that were not read; infinity, or "
                         "NaN alone, is refused)" % op)
    return x


def _pos(v, name, op, allow_zero=False):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(f) or f < 0 or (f == 0 and not allow_zero):
        raise ValueError("%s: %s must be a finite number above 0 (got %r)" % (op, name, v))
    return f


def _motions(motion, shape, op):
    ms = [motion] if isinstance(motion, dict) else list(motion) if isinstance(motion, (list, tuple)) else None
    if not ms:
        raise ValueError("%s: motion must be a dict or a list of dicts with kind %s" % (op, ", ".join(_KINDS)))
    out = []
    H, W = shape
    for m in ms:
        if not isinstance(m, dict) or m.get("kind") not in _KINDS:
            raise ValueError("%s: each motion needs kind %s (got %r)" % (op, " / ".join(_KINDS), m))
        k = m["kind"]
        need = {"translation": {"velocity_px_s"}, "rotation": {"omega_deg_s"},
                "vibration": {"amplitude_px", "frequency_hz"}}[k]
        allowed = need | {"kind"} | ({"center_rc"} if k == "rotation" else set()) | (
            {"phase_deg"} if k == "vibration" else set()) | _SD_KEYS[k]
        if not need <= set(m) or not set(m) <= allowed:
            raise ValueError("%s: %s takes %s (got %s)" % (op, k, ", ".join(sorted(allowed - {"kind"})),
                                                           ", ".join(sorted(set(m) - {"kind"}))))
        q = {"kind": k}
        if k == "translation":
            q["v"] = _pair(m["velocity_px_s"], "velocity_px_s", op)
        elif k == "rotation":
            q["w"] = math.radians(_finite(m["omega_deg_s"], "omega_deg_s", op))
            q["c"] = _pair(m.get("center_rc", ((H - 1) / 2.0, (W - 1) / 2.0)), "center_rc", op)
        else:
            q["a"] = _pair(m["amplitude_px"], "amplitude_px", op)
            q["f"] = _pos(m["frequency_hz"], "frequency_hz", op)
            q["p"] = math.radians(_finite(m.get("phase_deg", 0.0), "phase_deg", op))
        sd = {"translation": "velocity_sd_px_s", "rotation": "omega_sd_deg_s", "vibration": "displacement_sd_px"}[k]
        if m.get(sd) is not None:
            q["sd"] = (np.radians([_finite(m[sd], sd, op)] * 2) if k == "rotation" else _pair(m[sd], sd, op))
            if np.any(q["sd"] < 0):
                raise ValueError("%s: %s must not be negative (got %r)" % (op, sd, m[sd]))
        if m.get("fit_covariance") is not None:
            q["cov"] = np.asarray(m["fit_covariance"], dtype=np.float64)
            if q["cov"].shape != (4, 4) or not np.all(np.isfinite(q["cov"])) or np.any(np.diag(q["cov"]) < 0):
                raise ValueError("%s: fit_covariance must be the 4 x 4 matrix rs_estimate_from_line gives" % op)
        if m.get("other_fits") is not None:
            q["others"] = np.asarray(m["other_fits"], dtype=np.float64).reshape(-1, 4)
            if not np.all(np.isfinite(q["others"])):
                raise ValueError("%s: other_fits must be finite rows (sine, cosine, frequency, speed)" % op)
        if m.get("rows_measured") is not None:
            q["rows"] = np.sort(_pair(m["rows_measured"], "rows_measured", op))
        out.append(q)
    return out


def _error_parts(ms, t, r, c, scale, e_motion, e_time):
    """How far a point lands off (px) for a share *e_motion* of error in the motion, a share *e_time* in the line
    time, and for the standard deviations written in the motions.

    Motions of one kind are one motion (two translations are one speed) and their errors add with their signs; those
    of different kinds add in size, the worst they can do together. The line time is tried over the whole range up
    to its error, not from the speed at t: where a vibration turns round the speed is 0 and the error is not."""
    if sum(m["kind"] == "rotation" for m in ms) > 1:
        return _error_parts_turns(ms, t, r, c, scale, e_motion, e_time)
    motion = sd = 0.0
    for kind in _KINDS:
        some = [m for m in ms if m["kind"] == kind]
        if not some:
            continue
        # a vibration grows with its amplitude; the others with their speed
        dr, dc = _disp(some, t, r, c, scale) if kind == "vibration" else _rate(some, t, r, c, scale)
        motion = motion + np.hypot(dr, dc) * (1.0 if kind == "vibration" else np.abs(t))
        for m in some:
            if "cov" in m:
                # sine and cosine part, frequency and the straight part of one fit: they are bound to each other
                w = 2 * np.pi * m["f"] * t
                a, b = m["a"][1] * math.cos(m["p"]), m["a"][1] * math.sin(m["p"])
                part = [np.sin(w), np.cos(w) - 1.0, 2 * np.pi * t * (a * np.cos(w) - b * np.sin(w)), t]
                sd = sd + scale ** 2 * np.maximum(
                    sum(m["cov"][i, j] * part[i] * part[j] for i in range(4) for j in range(4)), 0.0)
            if len(m.get("others", ())):
                # vibrations the edge cannot tell from this one: any of them may be the true one
                own = m["a"][1] * (np.sin(2 * np.pi * m["f"] * t + m["p"]) - math.sin(m["p"]))
                sd = sd + scale ** 2 * np.max([(a * np.sin(2 * np.pi * f * t) + b * (np.cos(2 * np.pi * f * t) - 1.0)
                                                + v * t - own) ** 2 for a, b, f, v in m["others"]], axis=0)
            if "sd" not in m:
                continue
            if kind == "vibration":
                sd = sd + np.sum(m["sd"] ** 2) * scale ** 2
            elif kind == "rotation":
                sd = sd + (m["sd"][0] * t) ** 2 * ((r - m["c"][0]) ** 2 + (c - m["c"][1]) ** 2)
            else:
                shared = sum(q["cov"][3, 3] for q in ms if "cov" in q)     # in that fit's covariance already
                sd = sd + max(float(np.sum(m["sd"] ** 2)) - shared, 0.0) * (scale * t) ** 2
    steady = [m for m in ms if m["kind"] != "vibration"]
    shaking = [m for m in ms if m["kind"] == "vibration"]
    vr, vc = _rate(steady, t, r, c, scale) if steady else (0.0, 0.0)
    time = 0.0 * motion
    if shaking and e_time:
        # tried so closely that the way between two trials bends by a hundredth of a pixel or so, which is added: the
        # value is never too small
        speed = 2 * np.pi * max(m["f"] for m in shaking) * float(np.max(np.abs(t)))
        n = int(np.clip(math.ceil(speed * e_time / 0.1), 1, 400))
        d0 = _disp(shaking, t, 0.0, 0.0, scale)
        for e in e_time * np.linspace(-1.0, 1.0, 2 * n + 1):
            d1 = _disp(shaking, t * (1.0 + e), 0.0, 0.0, scale)
            time = np.maximum(time, np.hypot(vr * t * e + d1[0] - d0[0], vc * t * e + d1[1] - d0[1]))
        bend = sum(np.hypot(*m["a"]) * (2 * np.pi * m["f"] * t) ** 2 for m in shaking)
        time = time + scale * bend * (e_time / n) ** 2 / 8.0
    elif e_time:
        time = np.hypot(vr, vc) * np.abs(t) * e_time
    return e_motion * motion, time, np.sqrt(sd + 0.0 * t)


def _error_parts_turns(ms, t, r, c, scale, e_motion, e_time):
    """:func:`_error_parts` for several rotations: together they may enlarge or shrink the picture, so the place each
    pixel would have come from with the changed motion is worked out in full, not from the speeds."""
    dr, dc = _disp(ms, t, r, c, scale)
    r2, c2 = r + dr, c + dc

    def off(changed, at):
        y, x = _undo(changed, at, r2, c2, scale)
        d = np.hypot(y - r, x - c)
        return np.where(np.isfinite(d), d, np.inf)

    def grown(m, e):
        k = {"translation": "v", "rotation": "w", "vibration": "a"}[m["kind"]]
        return dict(m, **{k: m[k] * (1.0 + e)})

    zero = 0.0 * dr
    steps = np.linspace(-1.0, 1.0, 9)[[0, 1, 2, 3, 5, 6, 7, 8]]
    motion = zero
    for kind in _KINDS if e_motion else ():
        if any(m["kind"] == kind for m in ms):
            motion = motion + np.max([off([grown(m, e) if m["kind"] == kind else m for m in ms], t)
                                      for e in e_motion * steps], axis=0)
    fast = max([2 * np.pi * m["f"] for m in ms if m["kind"] == "vibration"] + [abs(m["w"]) for m in ms
                                                                              if m["kind"] == "rotation"])
    n = int(np.clip(math.ceil(fast * float(np.max(np.abs(t))) * e_time / 0.05), 4, 60))
    time = zero
    for e in e_time * np.linspace(-1.0, 1.0, 2 * n + 1) if e_time else ():
        time = np.maximum(time, off(ms, t * (1.0 + e)))
    # the written deviations, as if alone, times how much undoing the turns enlarges
    a = 1.0 + sum(np.cos(m["w"] * t) - 1.0 for m in ms if m["kind"] == "rotation")
    b = sum(np.sin(m["w"] * t) for m in ms if m["kind"] == "rotation")
    sd = zero
    for m in ms:
        sd = sd + _error_parts([m], t, r, c, scale, 0.0, 0.0)[2] ** 2
    return motion, time, np.sqrt(sd / np.maximum(a * a + b * b, 1e-12))


def _finite(v, name, op):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(f):
        raise ValueError("%s: %s must be finite (got %r)" % (op, name, v))
    return f


def _pair(v, name, op):
    a = np.asarray(v, dtype=np.float64)
    if a.shape != (2,) or not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be two finite numbers (row, col) (got %r)" % (op, name, v))
    return a


def _disp(ms, t, r, c, scale):
    """Displacement (row, col) at time t of the points (r, c) of the frame at t = 0; *scale* multiplies the
    translation and vibration (depth)."""
    dr = np.zeros(np.broadcast(t, r, c).shape)
    dc = np.zeros_like(dr)
    for m in ms:
        if m["kind"] == "translation":
            dr = dr + scale * m["v"][0] * t
            dc = dc + scale * m["v"][1] * t
        elif m["kind"] == "vibration":
            s = np.sin(2 * np.pi * m["f"] * t + m["p"]) - math.sin(m["p"])
            dr = dr + scale * m["a"][0] * s
            dc = dc + scale * m["a"][1] * s
        else:
            th = m["w"] * t
            y, x = r - m["c"][0], c - m["c"][1]
            # counter-clockwise as seen with rows down
            dc = dc + (x * np.cos(th) + y * np.sin(th) - x)
            dr = dr + (-x * np.sin(th) + y * np.cos(th) - y)
    return dr, dc


def _rate(ms, t, r, c, scale):
    """The speed (row, col) in px/s at time t of the points (r, c) of the frame at t = 0: d/dt of :func:`_disp`."""
    vr = np.zeros(np.broadcast(t, r, c).shape)
    vc = np.zeros_like(vr)
    for m in ms:
        if m["kind"] == "translation":
            vr = vr + scale * m["v"][0]
            vc = vc + scale * m["v"][1]
        elif m["kind"] == "vibration":
            s = 2 * np.pi * m["f"] * np.cos(2 * np.pi * m["f"] * t + m["p"])
            vr = vr + scale * m["a"][0] * s
            vc = vc + scale * m["a"][1] * s
        else:
            th = m["w"] * t
            y, x = r - m["c"][0], c - m["c"][1]
            vc = vc + m["w"] * (-x * np.sin(th) + y * np.cos(th))
            vr = vr - m["w"] * (x * np.cos(th) + y * np.sin(th))
    return vr, vc


def _undo(ms, t, r, c, scale):
    """The points of the frame at t = 0 that are seen at (r, c) at time t: the inverse of :func:`_disp`, exact.

    At one time the motion is ``x = M p + q`` with M the identity plus (each rotation minus the identity)."""
    a = np.ones(np.shape(t))
    b = np.zeros(np.shape(t))
    qr, qc = np.zeros(np.shape(t)), np.zeros(np.shape(t))
    sr, sc = np.zeros(np.shape(t)), np.zeros(np.shape(t))
    for m in ms:
        if m["kind"] == "rotation":
            co, si = np.cos(m["w"] * t) - 1.0, np.sin(m["w"] * t)
            a, b = a + co, b + si
            qr = qr - (co * m["c"][0] - si * m["c"][1])
            qc = qc - (si * m["c"][0] + co * m["c"][1])
        else:
            dr, dc = _disp([m], t, 0.0, 0.0, 1.0)
            sr, sc = sr + dr, sc + dc
    y, x = r - qr - scale * sr, c - qc - scale * sc
    det = a * a + b * b
    det = np.where(det > 1e-12, det, np.nan)                               # rotations that cancel the picture
    return (a * y + b * x) / det, (a * x - b * y) / det


def _row_and_speed(ms, t, r, c, scale):
    """The row part of :func:`_disp` and of :func:`_rate` together, with one sine and one cosine per motion."""
    d = v = 0.0
    for m in ms:
        if m["kind"] == "translation":
            d, v = d + scale * m["v"][0] * t, v + scale * m["v"][0]
        elif m["kind"] == "vibration":
            w = 2 * np.pi * m["f"]
            d = d + scale * m["a"][0] * (np.sin(w * t + m["p"]) - math.sin(m["p"]))
            v = v + scale * m["a"][0] * w * np.cos(w * t + m["p"])
        else:
            si, co = np.sin(m["w"] * t), np.cos(m["w"] * t)
            y, x = r - m["c"][0], c - m["c"][1]
            d = d + (y * co - x * si - y)
            v = v - m["w"] * (x * co + y * si)
    return d, v


def _row_read(ms, pr, pc, ref, lt, H, scale):
    """The row at which the points (pr, pc) are read: the root r of ``r = pr + D_row(t(r))``.

    A translation is solved in closed form. Otherwise Newton steps kept inside a bracket: a point that is seen once
    has its root between the first row and the last, and is always found. Rows that fold over have several roots or
    none; there the steps are tried without a bracket and the caller checks what is left."""
    if np.isscalar(scale) and all(m["kind"] == "translation" for m in ms):
        v = scale * sum(m["v"][0] for m in ms)
        k = 1.0 - v * lt
        return (pr - v * ref * lt) / (k if abs(k) > 1e-12 else np.nan)

    if np.isscalar(scale) and np.shape(pr)[0] > 64 and np.shape(pc)[-1] > 1:
        # some rows at a time stay in the cache
        return np.concatenate([_row_read(ms, pr[k:k + 64], pc, ref, lt, H, scale) for k in range(0, len(pr), 64)])

    def miss(r):
        d, v = _row_and_speed(ms, (r - ref) * lt, pr, pc, scale)
        return r - pr - d, 1.0 - v * lt

    shape = np.broadcast(pr, pc, scale).shape
    lo, hi = np.zeros(shape), np.full(shape, H - 1.0)
    held = (miss(np.zeros((1, 1)))[0] <= 1e-9) & (miss(np.full((1, 1), H - 1.0))[0] >= -1e-9)
    held = np.broadcast_to(held, shape)
    r = np.clip(np.broadcast_to(pr, shape), 0.0, H - 1.0)
    for _ in range(_MAX_PASSES):
        g, slope = miss(r)
        slope = np.broadcast_to(slope, shape)
        lo, hi = np.where(g <= 0, np.maximum(lo, r), lo), np.where(g >= 0, np.minimum(hi, r), hi)
        with np.errstate(divide="ignore", invalid="ignore"):
            new = r - g / np.where(np.abs(slope) > 0.05, slope, 1.0)
        out = held & ~((new >= lo) & (new <= hi))
        new = np.where(out, 0.5 * (lo + hi), new)
        new = np.clip(new, -4.0 * H, 5.0 * H)
        step = float(np.max(np.abs(new - r)))
        r = new
        if step < 1e-6 and held.all() or step < 1e-9:                      # a Newton step from there: rounding
            break
    return r


def _row_read_depth(ms, scale, pr, pc, ref, lt, r, sc, lost):
    """The row read and the scale there for the pixels *lost* (flat index), found by halving between the first row and
    the last where the row misses to different sides; the others keep what they have."""
    H, W = scale.shape
    y, x = lost // W, lost % W
    yf, xf = y.astype(np.float64), x.astype(np.float64)

    def miss(row):
        t = (row - ref) * lt
        z = scale[np.clip(np.rint(row), 0, H - 1).astype(np.int64), x]
        for _ in range(12):                                                # the column it is read at, by its own depth
            new = _sample(scale, row, xf + _disp(ms, t, yf, xf, z)[1])[0]
            new = np.where(np.isfinite(new), new, z)
            if np.max(np.abs(new - z)) < 1e-12:
                break
            z = new
        return row - yf - _disp(ms, t, yf, xf, z)[0], z

    held = (miss(np.zeros(len(lost)))[0] <= 0) & (miss(np.full(len(lost), H - 1.0))[0] >= 0)
    y, x, yf, xf = (v[held] for v in (y, x, yf, xf))
    if not len(y):
        return r, sc
    lo, hi = np.zeros(len(y)), np.full(len(y), H - 1.0)
    for _ in range(46):
        mid = 0.5 * (lo + hi)
        under = miss(mid)[0] <= 0
        lo, hi = np.where(under, mid, lo), np.where(under, hi, mid)
    mid = 0.5 * (lo + hi)
    off, z = miss(mid)
    good = np.abs(off) < 1e-6
    r, sc = np.array(r, dtype=np.float64), np.array(np.broadcast_to(sc, (H, W)), dtype=np.float64)
    r[y[good], x[good]], sc[y[good], x[good]] = mid[good], z[good]
    return r, sc


def _sample(img, r, c):
    """Bilinear sample at (r, c); NaN outside [0, H-1] x [0, W-1] (to a billionth of a pixel: rounding does not lose
    the border). A value in which a NaN pixel has a share is NaN (a share below 1e-9 is rounding and is left out)."""
    H, W = img.shape[:2]
    e = 1e-9
    inside = (r >= -e) & (r <= H - 1 + e) & (c >= -e) & (c <= W - 1 + e)
    rr = np.clip(np.where(inside, r, 0.0), 0, H - 1)
    cc = np.clip(np.where(inside, c, 0.0), 0, W - 1)
    r0 = np.minimum(np.floor(rr).astype(np.int64), H - 2)
    c0 = np.minimum(np.floor(cc).astype(np.int64), W - 2)
    fr, fc = rr - r0, cc - c0

    def mix(v):
        a, b = (fr[..., None], fc[..., None]) if v.ndim == 3 else (fr, fc)
        return (v[r0, c0] * (1 - a) * (1 - b) + v[r0 + 1, c0] * a * (1 - b) + v[r0, c0 + 1] * (1 - a) * b
                + v[r0 + 1, c0 + 1] * a * b)

    lost = np.isnan(img)
    if lost.any():
        share = mix(lost.astype(np.float64))
        v = np.where(share > 1e-9, np.nan, mix(np.where(lost, 0.0, img)) / np.maximum(1.0 - share, 0.5))
    else:
        v = mix(img)
    return np.where(inside[..., None] if img.ndim == 3 else inside, v, np.nan), inside


def _signed_line_time(line_time_s, read_from, op):
    """Seconds from one row to the row below it: negative when the sensor reads from the bottom up."""
    if read_from not in ("top", "bottom"):
        raise ValueError("%s: read_from must be 'top' or 'bottom' (got %r)" % (op, read_from))
    lt = _pos(line_time_s, "line_time_s", op)
    return lt if read_from == "top" else -lt


def _sample_sinc(img, r, c, taps=4):
    """Windowed-sinc (Lanczos, *taps* pixels to each side) sample of a grey picture at (r, c), for matching: a
    straight-line or cubic sample shifts fine texture by some hundredths of a pixel, this one by less than 0.01.
    Returns the values and whether each point lies in the picture."""
    H, W = img.shape
    inside = (r >= 0) & (r <= H - 1) & (c >= 0) & (c <= W - 1)
    r, c = np.clip(r, 0, H - 1), np.clip(c, 0, W - 1)
    r0, c0 = np.floor(r).astype(np.int64), np.floor(c).astype(np.int64)
    offs = np.arange(1 - taps, taps + 1)

    def weights(f):
        d = f[None] - offs.reshape((-1,) + (1,) * f.ndim)
        w = np.sinc(d) * np.sinc(d / taps)
        return w / w.sum(0)

    wr, wc = weights(r - r0), weights(c - c0)
    out = np.zeros(r.shape)
    for i, oi in enumerate(offs):
        ri = np.clip(r0 + oi, 0, H - 1)
        row = np.zeros(r.shape)
        for j, oj in enumerate(offs):
            row += wc[j] * img[ri, np.clip(c0 + oj, 0, W - 1)]
        out += wr[i] * row
    return out, inside


def _by_row(ms, scale):
    """True when the displacement depends on the row alone (no rotation, no depth): one column is enough."""
    return np.isscalar(scale) and all(m["kind"] != "rotation" for m in ms)


def _setup(image, motion, line_time_s, reference_row, depth, depth_ref, op, read_from):
    x = _image(image, op)
    H, W = x.shape[:2]
    lt = _signed_line_time(line_time_s, read_from, op)
    ref = (H - 1) / 2.0 if reference_row is None else _finite(reference_row, "reference_row", op)
    ms = _motions(motion, (H, W), op)
    scale = 1.0
    if depth is not None:
        z = np.asarray(depth, dtype=np.float64)
        if z.shape != (H, W) or not np.all(np.isfinite(z)) or np.any(z <= 0):
            raise ValueError("%s: depth must be (H, W), finite and above 0 (the image's shape)" % op)
        zr = float(np.median(z)) if depth_ref is None else _pos(depth_ref, "depth_ref", op)
        scale = zr / z
        if np.ptp(scale) == 0:
            scale = float(scale[0, 0])                                     # everything at one depth
    return x, H, W, lt, ref, ms, scale


def rs_distort(image, motion, line_time_s, *, reference_row=None, depth=None, depth_ref=None,
               read_from="top"):
    """Make the picture a rolling-shutter camera would take of a moving scene, to test a correction with.

    *image* is the scene taken all at once at t = 0. Returns (H, W[, C]), NaN where nothing was seen. Row r is read at
    ``(r - reference_row) * line_time_s`` for ``top`` or ``(reference_row - r) * line_time_s`` for ``bottom``
    (default reference: the middle row). ``read_from`` は入力配列での読み出し順を指定する。 With *depth*
    the translation and vibration of a point scale with ``depth_ref / depth`` (a camera moving past the scene;
    default ``depth_ref``: the median depth), the depth being that of the picture taken all at once.
    Near points hide far ones, and a gap that opens beside them is NaN. A depth step is a difference more than 4 times
    that of the neighbours beside it; nothing is mixed over it. Noise in the depth is taken as shape: 1 % of noise at
    7 px of motion put the picture off by up to 0.12 px (99 % of the pixels) and opened 2 false gaps in 10,000 pixels.
    *read_from*: ``"top"`` or ``"bottom"``, the row read first (``"bottom"``: a camera mounted upside down whose
    picture was turned back)."""
    op = "rs_distort"
    x, H, W, lt, ref, ms, scale = _setup(image, motion, line_time_s, reference_row, depth, depth_ref, op, read_from)
    rr, cc = np.ogrid[0:H, 0:W]
    rr, cc = rr.astype(np.float64), cc.astype(np.float64)
    t = (rr - ref) * lt
    if np.isscalar(scale):
        pr, pc = _undo(ms, t, rr, cc, scale)                               # the time of a row is known: exact
        return _sample(x, *np.broadcast_arrays(pr, pc))[0]
    return _render_depth(ms, t, x, rr, cc, scale)


def _steps(scale, reach):
    """Where neighbouring pixels belong to different layers -> (between columns (H, W-1), between rows (H-1, W)).

    A step is a difference more than 4 times that of the neighbours next to it (of the same sign: a slope goes on, a
    step does not) and 4 times the usual one, and worth more than 0.05 px at the largest motion *reach*."""
    out = []
    for ax in (1, 0):
        d = np.moveaxis(np.diff(scale, axis=ax), ax, 1)
        size = np.abs(d)
        near = np.zeros_like(size)
        for i, j in ((slice(1, None), slice(None, -1)), (slice(None, -1), slice(1, None))):
            near[:, i] = np.maximum(near[:, i], np.where(d[:, i] * d[:, j] > 0, size[:, j], 0.0))
        usual = float(np.median(size)) if size.size else 0.0
        out.append(np.moveaxis((size > 4.0 * np.maximum(near, usual)) & (size * reach > 0.05), 1, ax))
    return out


def _layer_weights(r, c, steps):
    """The four pixels around (r, c) and their shares, taken only from the layer of the nearest pixel, so that
    nothing is mixed over a depth step -> (r0, c0, [w00, w01, w10, w11], inside)."""
    H, W = steps[0].shape[0], steps[1].shape[1]
    e = 1e-9
    inside = (r >= -e) & (r <= H - 1 + e) & (c >= -e) & (c <= W - 1 + e)
    r, c = np.clip(np.where(inside, r, 0.0), 0, H - 1), np.clip(np.where(inside, c, 0.0), 0, W - 1)
    r0, c0 = np.minimum(r.astype(np.int64), H - 2), np.minimum(c.astype(np.int64), W - 2)
    a, b = r - r0, c - c0
    w = [(1 - a) * (1 - b), (1 - a) * b, a * (1 - b), a * b]
    # open: no step on the top, bottom, left and right side of the cell
    top, low = ~steps[0][r0, c0], ~steps[0][r0 + 1, c0]
    left, right = ~steps[1][r0, c0], ~steps[1][r0, c0 + 1]
    if not (top & low & left & right).all():
        down, over = a >= 0.5, b >= 0.5
        own, across = np.where(down, low, top), np.where(over, right, left)
        other_side, other_end = np.where(over, left, right), np.where(down, top, low)
        side = own | (across & other_end & other_side)                     # along the row, or round the other way
        end = across | (own & other_side & other_end)
        far = (own & other_side) | (across & other_end)
        for k in range(4):
            same_row, same_col = (k >= 2) == down, (k % 2 == 1) == over
            w[k] = np.where(np.where(same_row, np.where(same_col, True, side), np.where(same_col, end, far)), w[k], 0.0)
        total = w[0] + w[1] + w[2] + w[3]
        w = [v / total for v in w]
    return r0, c0, w, inside


def _render_depth(ms, t, x, rr, cc, scale):
    """The picture *x* of a scene with depth (each point moves by its own *scale*), row by row at the times *t*.

    The points that can be seen at one pixel lie on a straight line in the picture, one for each scale. It is
    walked from the nearest depth to the farthest in steps of half a pixel; the first point whose own scale is the one
    it was looked for with is what is seen. Where there is none a gap opened behind a nearer part."""
    H, W = scale.shape
    sr, sc = _disp([m for m in ms if m["kind"] != "rotation"], t, 0.0, 0.0, 1.0)
    reach = np.hypot(sr, sc).ravel()                                       # px of motion per unit of scale
    steps = _steps(scale, float(reach.max()))
    top, low = float(scale.max()), float(scale.min())
    pad = 1e-9 * top
    top, low = top + pad, low - pad
    out = np.full(x.shape, np.nan)
    chunk = max(1, min(32, int(2e5 // W)))
    for i in range(0, H, chunk):
        q = slice(i, min(i + chunk, H))
        k = q.stop - q.start
        at = [np.broadcast_to(v, (k, W)).ravel() for v in (t[q], rr[q], cc)]
        near, far = (np.array(_undo(ms, *at, s)) for s in (top, low))      # the line: straight in the scale

        def place(s, sel):
            f = (top - s) / (top - low)
            return near[:, sel] + (far[:, sel] - near[:, sel]) * f

        def gap(s, sel):
            r0, c0, w, inside = _layer_weights(*place(s, sel), steps)
            own = (scale[r0, c0] * w[0] + scale[r0, c0 + 1] * w[1] + scale[r0 + 1, c0] * w[2]
                   + scale[r0 + 1, c0 + 1] * w[3])
            return np.where(inside, own - s, np.nan)

        n = int(math.ceil(2.0 * float(reach[q].max()) * (top - low))) + 1
        todo = np.arange(k * W)
        seen = np.full(k * W, np.nan)
        s0 = top
        g0 = gap(np.full(len(todo), s0), todo)
        for s1 in np.linspace(top, low, n + 1)[1:]:
            g1 = gap(np.full(len(todo), s1), todo)
            # a line that enters or leaves the picture between two trials: from outside both signs are possible
            cross = (g0 * g1 <= 0) | (np.isnan(g0) != np.isnan(g1))
            # a flat piece narrower than the step: the scale found at one end may be the answer between them
            ds = abs(s0 - s1) * (1 + 1e-9)
            flat = [np.abs(g) <= ds for g in (g0, g1)]
            cross |= flat[0] | flat[1]
            if cross.any():
                p = todo[cross]
                far_px = np.repeat(reach[q], W)[p]
                root, good = _root_between(lambda s, m: gap(s, p[m]), s0, s1, g0[cross], g1[cross])
                good &= np.abs(gap(root, p)) * far_px < 1e-6
                for s, g, some in ((s0, g0[cross], flat[0][cross]), (s1, g1[cross], flat[1][cross])):
                    guess = np.where(some, s + np.where(some, g, 0.0), s1)
                    fits = (some & (guess >= s1 - 1e-12) & (guess <= s0 + 1e-12)
                            & (np.abs(gap(guess, p)) * far_px < 1e-9) & (~good | (guess > root)))
                    root, good = np.where(fits, guess, root), good | fits
                seen[p[good]] = root[good]
                keep = np.ones(len(todo), bool)
                keep[np.flatnonzero(cross)[good]] = False
                todo, g1 = todo[keep], g1[keep]
            s0, g0 = s1, g1
            if not len(todo):
                break
        p = np.flatnonzero(np.isfinite(seen))
        if not len(p):
            continue
        r0, c0, w, _ = _layer_weights(*place(seen[p], p), steps)
        val = 0.0
        for v, dr, dc in zip(w, (0, 0, 1, 1), (0, 1, 0, 1)):
            z = x[r0 + dr, c0 + dc]
            v = v if x.ndim == 2 else v[:, None]
            val = val + np.where(v > 1e-9, v * z, 0.0)
        out[q].reshape((k * W,) + x.shape[2:])[p] = val
    return out


def _root_between(gap, s0, s1, g0, g1):
    """Zero of *gap* between s0 and s1 for each element -> (root, whether one was bracketed)."""
    n = len(g0)
    a, b = np.full(n, float(s0)), np.full(n, float(s1))
    ga, gb = g0.copy(), g1.copy()
    every = np.arange(n)
    root = np.full(n, np.nan)
    lone = np.isnan(ga) | np.isnan(gb)                                     # one end outside the picture
    if lone.any():
        for _ in range(40):                                                # the last place inside
            m = np.flatnonzero(lone)
            mid = 0.5 * (a[m] + b[m])
            g = gap(mid, m)
            to_a = np.isnan(g) == np.isnan(ga[m])
            a[m[to_a]], ga[m[to_a]] = mid[to_a], g[to_a]
            b[m[~to_a]], gb[m[~to_a]] = mid[~to_a], g[~to_a]
        first = lone & np.isnan(ga)
        a[first], ga[first] = b[first], gb[first]
        b[first], gb[first] = float(s1), g1[first]
        last = lone & ~first
        b[last], gb[last] = a[last], ga[last]
        a[last], ga[last] = float(s0), g0[last]
    ok = ga * gb <= 0
    for i in range(24):
        with np.errstate(divide="ignore", invalid="ignore"):
            line = b - gb * (b - a) / (gb - ga)
        inner = np.isfinite(line) & (line <= np.maximum(a, b)) & (line >= np.minimum(a, b))
        mid = np.where(inner & (i % 3 != 2), line, 0.5 * (a + b))
        g = gap(mid, every)
        g = np.where(np.isfinite(g), g, ga)
        done = (np.abs(g) < 1e-14) & np.isnan(root)
        root[done] = mid[done]
        to_a = g * gb <= 0
        a, ga = np.where(to_a, mid, a), np.where(to_a, g, ga)
        b, gb = np.where(to_a, b, mid), np.where(to_a, gb, g)
        if np.isfinite(root[ok]).all():
            break
    return np.where(np.isfinite(root), root, np.where(np.abs(ga) < np.abs(gb), a, b)), ok


def _may_have_left(moving, r, c, dr, dc):
    """Pixels whose place in the picture as read (r, c) is outside the frame, on a side where a part may have gone
    out: whether the part or the background belongs there is not known.

    That is so where a part touches the border at that place, and beyond it, where the motion is larger than where
    it touches and nothing of that part is left to see (it may have left altogether). Each connected part is
    judged by itself: another one still in the picture does not speak for it."""
    H, W = moving.shape
    out = np.zeros((H, W), bool)
    r, dr, dc = np.where(np.isfinite(r), r, 0.0), np.where(np.isfinite(dr), dr, 0.0), np.where(np.isfinite(dc), dc, 0.0)
    c = np.where(np.isfinite(c), c, 0.0)
    parts, _ = ndimage.label(moving, np.ones((3, 3)))
    boxes = ndimage.find_objects(parts)

    def both(v, n):
        # the pixels on both sides of a place between two
        v = np.clip(v, 0, n - 1)
        return np.floor(v + 1e-6).astype(np.int64), np.ceil(v - 1e-6).astype(np.int64)

    row, col = both(r, H), both(c, W)
    for off, edge, along, size, ax in ((c < 0, parts[:, 0], row, -dc, 0), (c > W - 1, parts[:, -1], row, dc, 0),
                                       (r < 0, parts[0], col, -dr, 1), (r > H - 1, parts[-1], col, dr, 1)):
        if not off.any():
            continue
        for k in np.unique(edge[edge > 0]):
            on = edge == k
            left = np.ones(len(edge), bool)                                # nothing of this part is left there
            left[boxes[k - 1][ax]] = ~(parts[boxes[k - 1]] == k).any(1 - ax)
            touching = off & (on[along[0]] | on[along[1]])
            most = float(size[touching].max()) if touching.any() else 0.0
            out |= touching | (off & left[along[0]] & left[along[1]] & (size >= most))
    return out


def rs_correct(image, motion, line_time_s, *, reference_row=None, depth=None, depth_ref=None,
               depth_tolerance_px=0.5, read_from="top",
               motion_error=0.0, line_time_error=0.0, moving=None):
    """Take the distortion of a rolling shutter out of a picture of a moving part, and say how far off a wrong speed would leave it.

    ``image``: the picture as read, row r at ``(r - reference_row) * line_time_s`` for ``top`` or
    ``(reference_row - r) * line_time_s`` for ``bottom``. ``read_from`` は入力配列での読み出し順を指定する。
    ``depth`` (optional, in the picture's own pixels): translation and vibration scale with ``depth_ref / depth``.
    *read_from*: ``"top"`` or ``"bottom"``, the row read first (``"bottom"``: a camera mounted upside down whose
    picture was turned back). A sensor turned by 90 degrees reads columns: turn the picture first.
    *moving* (optional, bool (H, W), the picture's own pixels): True on what moves, for a part passing in front of
    a background that stands still. The part is moved back, the rest stays where it is, and what the part hid is
    ``flags`` 1, as is a place where a part that touches the border of the picture may belong but was outside. How far a
    part reaches beyond the border cannot be told from one picture, so background there is given up with it (some 200
    pixels for a part 36 rows high that moved by up to 28 px) and the notes count it. Without it everything is moved alike, and a background that stood still comes out sheared.
    A wrong speed or a wrong line time cannot be seen in one picture, so the result always says what it would
    cost: ``error_per_percent_px`` has the largest shift left by 1 % of error in the motion (speed, turn rate,
    amplitude) and by 1 % in the line time. Give the uncertainties as shares (``motion_error=0.05`` is 5 %,
    ``line_time_error`` alike) and ``position_error_px`` is the shift per pixel they leave (both together as the
    root of the sum of squares, with the standard deviations that the estimates write into the motion). It covers
    these errors only, not a motion of another kind.
    Returns ``image`` (the picture as if taken all at once at the reference row's time; NaN where flags is 1),
    ``flags`` (0 corrected, 1 not seen, 2 depends on depth, see the module), ``row_read`` (the row each pixel came
    from), ``displacement_px`` (row, col: how far each pixel was moved back), ``error_per_percent_px``,
    ``position_error_px`` ((H, W), or None when no uncertainty was given), ``notes`` and ``checked``.
    """
    op = "rs_correct"
    x, H, W, lt, ref, ms, scale = _setup(image, motion, line_time_s, reference_row, depth, depth_ref, op, read_from)
    tol = _pos(depth_tolerance_px, "depth_tolerance_px", op)
    e_motion = _pos(motion_error, "motion_error", op, allow_zero=True)
    e_time = _pos(line_time_error, "line_time_error", op, allow_zero=True)
    if moving is not None:
        moving = np.asarray(moving)
        if moving.shape != (H, W) or moving.dtype != bool:
            raise ValueError("%s: moving must be a bool array (H, W), the image's shape (got %s %s)"
                             % (op, moving.dtype, moving.shape))
        if not moving.any():
            raise ValueError("%s: moving is False everywhere, there is nothing to correct" % op)
    by_row = _by_row(ms, scale)
    pr, pc = np.ogrid[0:H, 0:W]
    pr, pc = pr.astype(np.float64), pc.astype(np.float64)
    if by_row:
        pc = np.zeros((1, 1))                          # one column does for the whole picture
    sc = scale
    if np.isscalar(scale):
        r = _row_read(ms, pr, pc, ref, lt, H, scale)
    else:
        r = np.broadcast_to(pr, (H, W))
        for _ in range(16):                                                # what has not settled then is halved below
            t = (r - ref) * lt
            dr, dc = _disp(ms, t, pr, pc, sc)
            slope = 1.0 - _rate(ms, t, pr, pc, sc)[0] * lt
            r_new = r + (pr + dr - r) / np.where(np.abs(slope) > 0.05, slope, 1.0)
            s_now = _sample(scale, pr + dr, pc + dc)[0]
            s_now = np.where(np.isfinite(s_now), s_now, sc)
            # the depth looked up must settle too
            step = max(float(np.max(np.abs(r_new - r))), float(np.max(np.abs(s_now - sc))))
            r, sc = r_new, s_now
            if step < 1e-9:
                break
        dr, dc = _disp(ms, (r - ref) * lt, pr, pc, sc)

        def unlike(r, sc, dr, dc):
            """How far (px) the depth a pixel was moved by is from the depth at the place it is read from."""
            there = _sample(scale, pr + dr, pc + dc)[0]
            way = np.hypot(*_disp([m for m in ms if m["kind"] != "rotation"], (r - ref) * lt, 0.0, 0.0, 1.0))
            return np.where(np.isfinite(there), np.abs(there - sc) * way, 0.0)

        lost = np.flatnonzero(~((np.abs(pr + dr - r) <= 1e-6) & (r >= 0) & (r <= H - 1) & (unlike(r, sc, dr, dc) <= 1e-6)))
        if len(lost):                                                      # steep: between the first and the last row
            r, sc = _row_read_depth(ms, scale, pr, pc, ref, lt, r, sc, lost)
    t = (r - ref) * lt
    dr, dc = _disp(ms, t, pr, pc, sc)
    torn = unlike(r, sc, dr, dc) > 0.05 if not np.isscalar(scale) else False    # no depth fits: at a step
    resid = np.abs(pr + dr - r)
    # rows fold where a point keeps up with the reading, moving down about one row per row time: d(row)/d(row read) = 1 - d(dr)/dt * lt
    fold = 1.0 - _rate(ms, t, pr, pc, sc)[0] * lt
    per_motion, per_time, from_sd = _error_parts(ms, t, pr, pc, sc, 0.01, 0.01)
    by_time = _error_parts(ms, t, pr, pc, sc, 0.0, e_time)[1] if e_time else 0.0
    # the share itself matters only where turns act together; else the error grows with it in proportion
    by_motion = (_error_parts(ms, t, pr, pc, sc, e_motion, 0.0)[0]
                 if e_motion and sum(m["kind"] == "rotation" for m in ms) > 1 else 100.0 * e_motion * per_motion)
    per_motion, per_time, from_sd, by_time, by_motion = (
        np.broadcast_to(v, (H, W)) for v in (per_motion, per_time, from_sd, by_time, by_motion))
    if by_row:
        pc = np.arange(W, dtype=np.float64)[None, :]
        r, dr, dc, resid, fold = (np.broadcast_to(v, (H, W)) for v in (r, dr, dc, resid, fold))
    out, seen = _sample(x, pr + dr, pc + dc)
    seen = seen & np.isfinite(out if out.ndim == 2 else out.sum(2))        # NaN in the picture: not read there
    flags = np.zeros((H, W), np.uint8)
    bad = ~seen | ~(resid <= 0.05) | (fold < 0.2)
    still = np.zeros((H, W), bool)
    if moving is not None:
        # a pixel belongs to the part when what it would be read from does; else the still background shows there,
        # unless the part stood in front of it when its row was read
        r1 = np.clip(np.rint(pr + dr), 0, H - 1).astype(np.int64)
        c1 = np.clip(np.rint(pc + dc), 0, W - 1).astype(np.int64)
        still = ~(moving[r1, c1] & ~bad)
        hidden = _may_have_left(moving, r, np.broadcast_to(pc + dc, (H, W)), dr, dc)
        still_seen = ~moving & ~hidden & np.isfinite(x if x.ndim == 2 else x.sum(2))
        out = np.where(still[..., None] if x.ndim == 3 else still, x, out)
        bad = np.where(still, ~still_seen, bad)
        rows = np.broadcast_to(np.arange(H, dtype=np.float64)[:, None], (H, W))
        r, dr, dc, per_motion, per_time, from_sd, by_time, by_motion = (np.where(still, v, w) for v, w in (
            (rows, r), (0.0, dr), (0.0, dc), (0.0, per_motion), (0.0, per_time), (0.0, from_sd), (0.0, by_time),
            (0.0, by_motion)))
        resid = np.where(still, 0.0, resid)
    flags[bad] = 1
    notes = []
    if bad.any():
        notes.append("%d pixels were not seen (outside the frame at their row's time, NaN in the picture, or rows fold over)"
                     % int(bad.sum()))
    if moving is not None and (bad & hidden & ~moving).any():
        notes.append("%d of them show background in the picture, but a part that goes out over the border may have been "
                     "there: how wide it is outside cannot be told from one picture"
                     % int((bad & hidden & still & ~moving & np.isfinite(x if x.ndim == 2 else x.sum(2))).sum()))
    if moving is None:
        notes.append("everything in the picture is moved back alike: a background that stands still (a conveyor's "
                     "frame, a table) comes out sheared by the same amount; give moving= (True on the part) then")
    if depth is not None and not np.isscalar(scale):
        # by how much neighbours would move apart at one and the same time: the row times differ without depth too
        unit = np.hypot(*_disp([m for m in ms if m["kind"] != "rotation"], t, 0.0, 0.0, 1.0))
        pad = np.pad(np.broadcast_to(sc, (H, W)), 1, mode="edge")
        nb = np.stack([pad[i:i + H, j:j + W] for i in range(3) for j in range(3)])
        dep = (((nb.max(0) - nb.min(0)) * unit > tol) | torn) & ~bad & ~still
        flags[dep] = 2
        if dep.any():
            notes.append("%d pixels sit where the motion changes with depth by more than %g px within 1 px (a "
                         "depth step): points there may hide each other, the correction is not trusted"
                         % (int(dep.sum()), tol))
    elif depth is None and any(m["kind"] in ("translation", "vibration") for m in ms):
        notes.append("without depth every point is taken to move alike: true for a part moving on a conveyor seen "
                     "face on; a camera moving past things at different depths moves near ones more")
    ok = flags != 1
    percent = {"motion": float(per_motion[ok].max()) if ok.any() else float("nan"),
               "line_time": float(per_time[ok].max()) if ok.any() else float("nan")}
    known = e_motion > 0 or e_time > 0 or any("sd" in m or "cov" in m for m in ms)
    error = np.sqrt(by_motion ** 2 + by_time ** 2 + from_sd ** 2) if known else None
    for m in ms:
        if "rows" in m and ok.any():
            beyond = ok & ((r < m["rows"][0] - 0.5) | (r > m["rows"][1] + 0.5))
            if beyond.any():
                notes.append("the vibration was read on rows %g to %g; %d corrected pixels were read outside them, where "
                             "it is carried on and not measured%s"
                             % (m["rows"][0], m["rows"][1], int(beyond.sum()),
                                ": standard deviation up to %.3g px there" % float(error[beyond].max()) if known else ""))
    if ok.any():
        notes.append("a wrong motion or line time, or a speed that changes within the picture, does not show in the "
                     "result: every 1 %% of error in the motion "
                     "leaves up to %.3g px, every 1 %% in the line time up to %.3g px%s"
                     % (percent["motion"], percent["line_time"],
                        "; with the uncertainties given, up to %.3g px (position_error_px)" % float(error[ok].max())
                        if known else " (give motion_error and line_time_error to get it per pixel)"))
    out = np.where((flags == 1)[..., None] if out.ndim == 3 else flags == 1, np.nan, out)
    return {"image": out, "flags": flags, "row_read": np.where(bad, np.nan, r),
            "displacement_px": np.stack([dr, dc]), "error_per_percent_px": percent, "position_error_px": error,
            "notes": notes,
            "checked": ["row r read at (r - %g) * %g s; %s; fixed point, largest misfit of the row read %.2g px"
                        % (ref, lt, ", ".join(m["kind"] for m in ms), float(resid[~bad].max()) if (~bad).any()
                           else float("nan"))]}


#: Smallest share of the weaker texture direction (structure tensor eigenvalues) for a block to fix a 2-D shift:
#: below it the block is blank or stripes, and only the shift across the stripes is known.
_MIN_TEXTURE_RATIO = 0.05


#: At most this many blocks, spread over the picture: more take time and add little.
_MAX_BLOCKS = 300


def _follow(p, size_hw, T, lt, ref, r, c):
    """Where the points seen at (r, c) of the first picture are in the second, both read row by row.

    *p* = (v_row, v_col, turn in rad/s). The scene point is found from the time its row was read, and its place in
    the second picture from the time *that* row is read: with a motion along the rows the two are not T apart."""
    ms = [{"kind": "translation", "v": np.array([p[0], p[1]])},
          {"kind": "rotation", "w": p[2], "c": ((size_hw[0] - 1) / 2.0, (size_hw[1] - 1) / 2.0)}]
    if p[2] == 0:
        ms = ms[:1]
    y, x = _undo(ms, (r - ref) * lt, r, c, 1.0)
    r2 = r + 0.0 * y
    for _ in range(12):
        d, v = _row_and_speed(ms, T + (r2 - ref) * lt, y, x, 1.0)
        slope = 1.0 - v * lt
        new = r2 - (r2 - y - d) / np.where(np.abs(slope) > 0.05, slope, 1.0)
        step = float(np.max(np.abs(new - r2)))
        r2 = new
        if step < 1e-9:
            break
    return r2, x + _disp(ms, T + (r2 - ref) * lt, y, x, 1.0)[1]


def _colour_mix(x, use=None):
    """The weights of the channels of *x* for matching: those under which its edges are strongest (first principal
    direction of the channels' gradients). The mean of the channels can be flat where red and green change against each
    other. Where that mix shows stripes only, a second colour may run across them: then the first two directions are
    taken with equal strength, if the second is not mere noise."""
    s = np.zeros((x.shape[2],) * 2)
    for ax in (0, 1):
        g = np.diff(x, axis=ax)
        if use is not None:
            g = g[np.take(use, range(1, use.shape[ax]), ax) & np.take(use, range(use.shape[ax] - 1), ax)]
        g = g.reshape(-1, x.shape[2])
        g = g[np.isfinite(g).all(1)]
        s += g.T @ g
    ev, vec = np.linalg.eigh(s)
    w = vec[:, -1] if vec[:, -1].sum() >= 0 else -vec[:, -1]
    if len(ev) < 2 or not ev[-2] > 0.01 * ev[-1]:
        return w
    second = vec[:, -2] * math.sqrt(ev[-1] / ev[-2])
    small = x if use is None else x[np.ix_(use.any(1), use.any(0))]
    if not np.isfinite(small).all() or _texture_kind(small @ w) != "stripes" or _texture_kind(small @ vec[:, -2]) == "blank":
        return w
    return next((m for m in (w + second, w - second) if not _texture_kind(small @ m)), w)


def _resampled(b, w, r, c):
    """The block of *b* at (r, c), channels mixed by *w* (None: grey) -> (values, whether each point is inside)."""
    H, W = b.shape[:2]
    r0, r1 = int(np.clip(np.min(r) - 6, 0, H - 1)), int(np.clip(np.max(r) + 7, 1, H))
    c0, c1 = int(np.clip(np.min(c) - 6, 0, W - 1)), int(np.clip(np.max(c) + 7, 1, W))
    part = b[r0:r1, c0:c1]
    inside = (r >= 0) & (r <= H - 1) & (c >= 0) & (c <= W - 1)
    if not inside.all():
        return np.full(inside.shape, np.nan), inside
    return _sample_sinc(part if w is None else part @ w, r - r0, c - c0)[0], inside


def _texture_kind(p):
    """'' for a block that fixes a 2-D shift, else 'blank' (also: nothing but sensor noise, as in a clear sky) or
    'stripes'."""
    if p.std() < 1e-6:
        return "blank"
    y, x = np.mgrid[-1:1:p.shape[0] * 1j, -1:1:p.shape[1] * 1j]
    q = p - p.mean()
    q = q - x * (q * x).sum() / (x * x).sum() - y * (q * y).sum() / (y * y).sum()
    # anything seen through a lens is alike from a pixel to the next, sensor noise is not
    if max(np.mean(q[1:] * q[:-1]), np.mean(q[:, 1:] * q[:, :-1])) < 0.3 * np.mean(q * q):
        return "blank"
    gr, gc = np.gradient(p)
    ev = np.linalg.eigvalsh([[np.mean(gr * gr), np.mean(gr * gc)], [np.mean(gr * gc), np.mean(gc * gc)]])
    if ev[1] <= 1e-12:
        return "blank"
    return "stripes" if ev[0] / ev[1] < _MIN_TEXTURE_RATIO else ""


def _match(a, b, corners, size, p, T, lt, ref):
    """Shift of each block of *a* in *b* beyond what the motion *p* already says -> (centres, shifts, no peak).
    The block of *b* is resampled along *p*, so near the answer the two overlap fully and the match has no pull
    towards 0."""
    from filters_freq import phase_correlation_shift                        # noqa: PLC0415
    centres, shifts, lost, used = [], [], 0, []
    g = np.arange(size, dtype=np.float64)
    for r0, c0, w in corners:
        r2, c2 = _follow(p, a.shape[:2], T, lt, ref, r0 + g[:, None], c0 + g[None, :])
        pb, inside = _resampled(b, w, r2, c2)
        if not inside.all() or not np.isfinite(pb).all():
            continue
        try:
            pa = a[r0:r0 + size, c0:c0 + size]
            m = phase_correlation_shift(pa if w is None else pa @ w, pb)
        except ValueError:
            lost += 1
            continue
        if m.get("peak_ratio", 0) < 1.1:
            lost += 1
            continue
        used.append((r0, c0, w, m["peak_ratio"]))
        centres.append((r0 + (size - 1) / 2.0, c0 + (size - 1) / 2.0))
        shifts.append((-m["row_shift"], -m["col_shift"]))                   # image2 = shift(image1, d) gives -d
    return np.array(centres, float).reshape(-1, 2), np.array(shifts, float).reshape(-1, 2), lost, used


def _nudge(a, b, used, left, size, p, T, lt, ref, far=False):
    """The small shifts still left after *p*, block by block, from the slopes of the picture (least squares over the
    block, with a gain and an offset). The correlation steps by a hundredth of a pixel and is pulled a little towards
    0 when a block turns; this is neither. Blocks off by half a pixel or more keep the shift *left*; with
    *far* these are done instead, each starting from its own shift."""
    g = np.arange(size, dtype=np.float64)
    h = 0.5 - 0.5 * np.cos(2 * np.pi * (g + 0.5) / size)
    win = np.sqrt(np.outer(h, h)).ravel()
    out = left.copy()
    for k, (r0, c0, w, _) in enumerate(used):
        if (math.hypot(*left[k]) >= 0.5) != far:
            continue
        r2, c2 = _follow(p, a.shape[:2], T, lt, ref, r0 + g[:, None], c0 + g[None, :])
        if far:
            r2, c2 = r2 + left[k, 0], c2 + left[k, 1]
        pb, inside = _resampled(b, w, r2, c2)
        if not np.isfinite(pb).all():
            continue
        pa = a[r0:r0 + size, c0:c0 + size]
        pa = pa if w is None else pa @ w
        gr, gc = np.gradient(0.5 * (pa + pb))
        A = np.column_stack([-gr.ravel(), -gc.ravel(), pa.ravel(), np.ones(pa.size)]) * win[:, None]
        n = A.T @ A
        scale = np.sqrt(np.maximum(np.diag(n), 1e-300))
        d = np.linalg.lstsq(n / np.outer(scale, scale), (A.T @ (pb.ravel() * win)) / scale, rcond=None)[0] / scale
        if math.hypot(d[0], d[1]) < 1.0:
            out[k] = left[k] + d[:2] if far else d[:2]
    return out


#: Passes with the picture's slopes after those with the correlation.
_FINE_PASSES = 2


def _solve(centres, shifts, p, shape, T, lt, ref, turning):
    """One Gauss-Newton step from *p* to the shifts left -> (p, misfit (n, 2), kept, covariance).

    Blocks far from the rest (3 robust deviations, 0.2 px at least) do not take part; they stay in the misfit."""
    n = 3 if turning else 2
    h = (1.0 / T, 1.0 / T, 0.01 / T)
    r, c = centres[:, 0], centres[:, 1]
    r0, c0 = _follow(p, shape, T, lt, ref, r, c)
    J = np.empty((len(r), 2, n))
    for k in range(n):
        q = np.array(p, float)
        q[k] += h[k]
        r1, c1 = _follow(q, shape, T, lt, ref, r, c)
        J[:, 0, k], J[:, 1, k] = (r1 - r0) / h[k], (c1 - c0) / h[k]
    # start from the motion that most blocks agree on, tried from pairs of blocks: many may hold noise only
    pick = np.random.default_rng(0).integers(0, len(r), (300, 2))
    JJ = J[pick].reshape(len(pick), 4, n)
    try:
        tries = np.linalg.solve(np.einsum("kij,kil->kjl", JJ, JJ) + 1e-9 * np.trace(J[0].T @ J[0]) * np.eye(n),
                                np.einsum("kij,ki->kj", JJ, shifts[pick].reshape(len(pick), 4))[..., None])[..., 0]
    except np.linalg.LinAlgError:
        tries = np.linalg.lstsq(J.reshape(-1, n), shifts.ravel(), rcond=None)[0][None]
    off = np.sum((shifts[None] - np.einsum("bij,kj->kbi", J, tries)) ** 2, axis=2)
    dp = tries[int(np.argmax(np.sum(np.exp(-off / (2 * 0.5 ** 2)), axis=1)))]
    left = shifts - J @ dp
    keep = np.ones(len(r), bool)
    for _ in range(10):
        dist = np.hypot(left[:, 0], left[:, 1])
        near = dist[dist <= 2.0]
        new = dist <= max(3.0 * 1.4826 * float(np.median(near)) / 1.1774 if near.size else 0.0, 0.2)
        if new.sum() < n:
            break
        dp = np.linalg.lstsq(J[new].reshape(-1, n), shifts[new].ravel(), rcond=None)[0]
        left = shifts - J @ dp
        if np.array_equal(new, keep):
            break
        keep = new
    A = J[keep].reshape(-1, n)
    dof = max(2 * int(keep.sum()) - n, 1)
    cov = np.linalg.pinv(A.T @ A) * float(np.sum(left[keep] ** 2)) / dof
    out = np.array(p, float)
    out[:n] += dp
    return out, left, keep, cov


def _periodic(a):
    """True when the picture's spectrum has a strong isolated peak away from 0 (a grid, a mesh, a woven part)."""
    f = np.abs(np.fft.fft2(a - a.mean()))
    f[0, 0] = 0.0
    H, W = a.shape
    f[:3, :3] = f[:3, -3:] = f[-3:, :3] = f[-3:, -3:] = 0.0                # the slow shading
    return bool(f.max() > 25.0 * np.median(f) and f.max() > 0.2 * np.sqrt(np.sum(f * f)))


def rs_estimate_motion(image_a, image_b, frame_interval_s, line_time_s, *, model="translation", block_px=32,
                       reference_row=None, read_from="top", moving=None):
    """Measure the speed of a scene from two rolling-shutter pictures, with its standard deviation.

    The pictures are *frame_interval_s* apart and the motion is taken as constant. Returns a dict with ``motion``
    (for :func:`rs_correct` of *image_a*), ``residual_px`` (RMS of all blocks' misfit),
    ``blocks`` (number matched), ``blocks_left_out`` (of these, far from the rest and not in the fit),
    ``blocks_skipped``, ``other_motions`` (speeds the pictures fit nearly as well, as with a repeating pattern: which
    one is true cannot be told from the two pictures), ``blocks_apart`` (patches of blocks with a shift of their own),
    ``notes``, ``cannot_tell`` (what two pictures never show: a vibration in step with them) and ``checked``.

    *model*: ``"translation"`` or ``"translation+rotation"`` (rotation about the image centre). Blocks are matched
    by phase correlation and the motion is fitted with the time at which each row was read, over and over with
    the second picture resampled along the motion found, the last passes from the slopes of the picture. In colour
    pictures each block is matched in one mix of the channels: where its edges are strongest, or, if that shows stripes
    only, in the two strongest colour directions together (a colour with less than a tenth of the contrast is not used).
    The estimator recovered turns around 20 degrees in a synthetic benchmark. Larger turns can succeed or be refused,
    depending on the images. 合成画像の試験では約 20 度の回転を推定できた。それ以上では画像によって成功する場合と拒否される場合がある。
    The motion carries a standard deviation
    (``velocity_sd_px_s``, ``omega_sd_deg_s``) from the scatter of the blocks; :func:`rs_correct` turns it into
    ``position_error_px``. It covers the scatter of the blocks kept, not a wrong *line_time_s* or a motion of another kind.

    *moving* (bool (H, W), True on the part in *image_a*): only blocks fully on the part are used. Give it when a
    part moves in front of a background that stands still; take *block_px* well below the part's size. *read_from*
    and *reference_row* as in :func:`rs_correct`. NaN marks pixels that were not read; blocks with NaN are not used.

    Refused: fewer than 6 blocks that fix a shift (blank or striped blocks, structure tensor ratio below 0.05, and
    blocks without a clear peak do not), and blocks that agree on no motion (noise alone). Noted: half or more
    skipped, a repeating pattern (it can match a period off in every block alike), blocks that stand still while
    others move, neighbouring blocks that share another motion, a misfit that goes up and down with the row, and a
    misfit above 0.5 px."""
    from filters_freq import phase_correlation_shift                        # noqa: PLC0415
    op = "rs_estimate_motion"
    a = _image(image_a, op)
    b = _image(image_b, op)
    if a.shape != b.shape:
        raise ValueError("%s: the two pictures must have the same shape" % op)
    colour = a, b
    if a.ndim == 3:
        w = _colour_mix(a, moving if isinstance(moving, np.ndarray) and moving.shape == a.shape[:2] else None)
        a, b = a @ w, b @ w                                                # for the whole; each block has its own mix
    H, W = a.shape
    T = _pos(frame_interval_s, "frame_interval_s", op)
    lt = _signed_line_time(line_time_s, read_from, op)
    ref = (H - 1) / 2.0 if reference_row is None else _finite(reference_row, "reference_row", op)
    if model not in ("translation", "translation+rotation"):
        raise ValueError("%s: model must be 'translation' or 'translation+rotation' (got %r)" % (op, model))
    size = int(block_px)
    if size < 8 or size > min(a.shape):
        raise ValueError("%s: block_px must be from 8 to the smaller side (got %r)" % (op, block_px))
    if moving is not None:
        moving = np.asarray(moving)
        if moving.shape != (H, W) or moving.dtype != bool:
            raise ValueError("%s: moving must be a bool array (H, W), the image's shape (got %s %s)"
                             % (op, moving.dtype, moving.shape))
    step = max(size // 2, 4)
    spread = max(1.0, math.sqrt(((H - size) // step + 1) * ((W - size) // step + 1) / _MAX_BLOCKS))
    step = int(round(step * spread))
    skipped = {"blank": 0, "stripes": 0, "no peak": 0}
    corners = []
    for r0 in range(0, H - size + 1, step):
        for c0 in range(0, W - size + 1, step):
            cut = (slice(r0, r0 + size), slice(c0, c0 + size))
            if not np.isfinite(a[cut]).all() or (moving is not None and not moving[cut].all()):
                continue
            w = _colour_mix(colour[0][cut]) if colour[0].ndim == 3 else None
            why = _texture_kind(a[cut] if w is None else colour[0][cut] @ w)
            if why:
                skipped[why] += 1
            else:
                corners.append((r0, c0, w))

    def refuse(n):
        raise ValueError("%s: only %d blocks fix a shift (%s); the motion cannot be read from a blank picture or "
                         "from stripes alone%s"
                         % (op, n, ", ".join("%d %s" % (v, k) for k, v in skipped.items() if v) or "none skipped",
                            "; or the part is too small for block_px" if moving is not None else ""))

    if len(corners) < 6:
        refuse(len(corners))
    turning = model != "translation"
    seeds, close = _whole_shifts(a, b, moving)
    sure = seeds[0][2] >= 0.6 and close == 1
    tries = seeds[:3]
    if not sure and moving is None:
        # a turn or fine detail leaves little likeness in the whole: the phases alone may show the shift better
        try:
            g = phase_correlation_shift(*(np.where(np.isfinite(v), v, np.nanmean(v)) for v in (a, b)))
            tries.insert(1, (-float(g["row_shift"]), -float(g["col_shift"]), 0.0))
        except ValueError:
            pass
    answer = None

    def better(first):
        """Fit from a first motion; True when no other start is needed."""
        nonlocal answer
        got = _fit(*colour, corners, size, first, T, lt, ref, turning)
        if got is not None and (answer is None or got[-1] > 1.5 * answer[-1]):
            answer = got
        return answer is not None and (sure or answer[-1] >= 0.5 * (len(answer[1]) + answer[3]))

    done = any(better(np.array([q[0], q[1], 0.0]) / (T + q[0] * lt)) for q in tries if T + q[0] * lt > 0)
    if turning and not done:
        # a turn of more than a few degrees between the pictures: start from the turn that makes them most alike
        rows, cols = np.arange(H, dtype=np.float64)[:, None], np.arange(W, dtype=np.float64)[None]
        starts = []
        for deg in (-20.0, -16.0, -12.0, -8.0, -4.0, 4.0, 8.0, 12.0, 16.0, 20.0):
            th = math.radians(deg)
            back = _follow(np.array([0.0, 0.0, th / T]), (H, W), T, lt, ref, rows, cols)
            y, x, like = _whole_shifts(a, _sample(b, *np.broadcast_arrays(*back))[0], moving)[0][0]
            y, x = y * math.cos(th) - x * math.sin(th), y * math.sin(th) + x * math.cos(th)
            starts.append((like, np.array([y, x, th]) / T))
        starts.sort(key=lambda q: -q[0])
        any(better(q[1]) for q in starts[:2])
    if answer is None:
        refuse(0)
    p, centres, shifts, skipped["no peak"], left, keep, cov, clear, _ = answer
    if len(shifts) < 6:
        refuse(len(shifts))
    n = len(shifts)
    rms = float(np.sqrt(np.mean(np.sum(left ** 2, axis=1))))
    # matches of noise scatter over many pixels: hardly any block comes within half a pixel of a common motion
    agree = int(np.sum(np.hypot(left[:, 0], left[:, 1]) < 0.5))
    if keep.sum() < 6 or (agree < max(6, 0.15 * n) and _smooth_part(centres, left, a.shape) < 0.1 + 6.0 / n):
        raise ValueError("%s: the %d blocks agree on no motion (RMS misfit %.1f px): noise without a pattern, two "
                         "pictures of different scenes, or a shift too large to follow" % (op, n, rms))
    # neighbouring blocks share pixels, so they count for fewer; 0.01 px is what the matching itself leaves
    share = min(1.0, (step / size)) ** 2
    sd = np.sqrt(np.diag(cov) / share + 0.0)
    sd[:2] = np.hypot(sd[:2], 0.01 / T)
    motion = [{"kind": "translation", "velocity_px_s": (float(p[0]), float(p[1])),
               "velocity_sd_px_s": (float(sd[0]), float(sd[1]))}]
    if turning:
        motion.append({"kind": "rotation", "omega_deg_s": float(math.degrees(p[2])),
                       "omega_sd_deg_s": float(math.degrees(math.hypot(sd[2], 0.02 / T / math.hypot(H, W)))),
                       "center_rc": ((H - 1) / 2.0, (W - 1) / 2.0)})
    notes = []
    n_all = n + sum(skipped.values())
    if n < 0.5 * n_all:
        notes.append("only %d of %d blocks fix a shift (%s): the motion rests on part of the picture"
                     % (n, n_all, ", ".join("%d %s" % (v, k) for k, v in skipped.items() if v)))
    r2, c2 = _follow(p, a.shape, T, lt, ref, centres[:, 0], centres[:, 1])
    shift = (float(np.median(r2 - centres[:, 0])), float(np.median(c2 - centres[:, 1])))
    if seeds[0][2] < 0.6:
        # judged again with the motion found taken out of the second picture: now the likeness at 0 is the true one
        w2 = _follow(p, a.shape, T, lt, ref, np.arange(H, dtype=np.float64)[:, None], np.arange(W, dtype=np.float64)[None])
        again, close = _whole_shifts(a, _sample(b, *np.broadcast_arrays(*w2))[0], moving)
        if math.hypot(*again[0][:2]) > 3.0 and moving is None:
            raise ValueError("%s: the best motion found does not lay the two pictures on each other (they are more alike "
                             "%.0f, %.0f px from it): too large a turn or change between them, or noise alone"
                             % (op, again[0][0], again[0][1]))
        if math.hypot(*again[0][:2]) > 3.0:
            close = 1                                                      # not the pattern of this motion: no judgement
        seeds = [(q[0] + shift[0], q[1] + shift[1], q[2]) for q in again]
    others_like = [q for q in seeds[:close] if math.hypot(q[0] - shift[0], q[1] - shift[1]) > 3.0]
    other_motions = [{"velocity_px_s": (q[0] / (T + q[0] * lt), q[1] / (T + q[0] * lt)), "likeness": q[2]}
                     for q in others_like if T + q[0] * lt > 0]
    if other_motions or _periodic(np.where(np.isfinite(a), a, np.nanmean(a))):
        notes.append("a repeating pattern (a grid, a mesh, a row of like parts) can match one period off in every block "
                     "alike, and the misfit does not show it%s. Check the speed against the line's own"
                     % ("; the pictures fit nearly as well with a speed (row, col) of %s px/s"
                        % " or ".join("(%.4g, %.4g)" % q["velocity_px_s"] for q in other_motions[:3])
                        if other_motions else ""))
    total = np.hypot(r2 - centres[:, 0] + left[:, 0], c2 - centres[:, 1] + left[:, 1])
    still = int(np.sum(total < 0.3))
    fitted = float(np.median(np.hypot(r2 - centres[:, 0], c2 - centres[:, 1])))
    others = int(np.sum(~keep))
    far = int(np.sum(~keep & clear & (np.hypot(left[:, 0], left[:, 1]) > 0.5)))    # less is noise in a weak block
    if still and fitted >= 1.0:
        notes.append("%d of %d blocks stand still while the motion given is %.1f px between the pictures: a still "
                     "background? Give moving= (True on the part)" % (still, n, fitted))
    elif fitted < 0.3 and far:
        notes.append("most blocks stand still and %d move otherwise: the motion given is the background's, not the "
                     "part's. Give moving= (True on the part)" % far)
    elif far > 0.2 * n:
        notes.append("%d of %d blocks do not follow the motion given and were left out of it: parts move "
                     "differently (a still background, depth, several objects)? The motion and its deviation hold for the "
                     "blocks kept. Give moving= (True on the part)" % (far, n))
    apart = _apart(centres, left, keep | ~clear, step)
    if apart and far <= 0.2 * n and not still:
        notes.append("blocks next to each other move together, but not with the motion given: %s. A smaller part with a speed "
                     "of its own? The motion does not hold there; give moving= for one part at a time"
                     % "; ".join("%d around row %.0f, col %.0f, off by (%.2f, %.2f) px between the pictures"
                                 % (q["blocks"], *q["centre_rc"], *q["shift_px"]) for q in apart[:3]))
    wave = _wave_over_rows(centres[keep], left[keep], step, size)
    if wave > 0.05 and far <= 0.2 * n:
        notes.append("the misfit goes up and down with the row (%.2f px): a vibration, or a speed that changes, which this "
                     "motion does not hold; the correction can be off by much more than the misfit" % wave)
    if rms > 0.5:
        # noise scatters from block to block; a motion of another kind leaves a misfit that is smooth over the picture
        if _smooth_part(centres, left, a.shape) > 0.1 + 6.0 / n:
            notes.append("the blocks do not fit one %s (RMS misfit %.2f px, changing smoothly over the picture): the "
                         "motion is not constant, or parts move differently (depth, several objects)" % (model, rms))
        elif far <= 0.2 * n:
            notes.append("the blocks scatter (RMS misfit %.2f px) without a pattern: noise or weak texture; the "
                         "standard deviation given covers it" % rms)
    return {"motion": motion, "residual_px": rms, "blocks": n, "blocks_left_out": others,
            "blocks_skipped": skipped, "other_motions": other_motions,
            "blocks_apart": apart, "notes": notes,
            "cannot_tell": ["a vibration at a multiple of %.4g Hz (1 / frame_interval_s) or near one: each row is then read "
                            "at nearly the same point of it in both pictures, so it leaves no misfit and is not in "
                            "position_error_px. A third picture after another interval, or a straight edge "
                            "(rs_estimate_from_line), shows it" % (1.0 / T)],
            "checked": ["%d blocks of %d px matched by phase correlation, %s by least squares with the time of each "
                        "row" % (n, size, model)]}


def _fit(a, b, corners, size, p, T, lt, ref, turning):
    """The motion from a first one *p* -> (p, centres, shifts, no peak, misfit, kept, covariance, clear matches, number of blocks
    that agree to half a pixel), or None when hardly any block matches."""
    for _ in range(3):
        centres, shifts, lost, used = _match(a, b, corners, size, p, T, lt, ref)
        if len(shifts) < 6:
            return None
        p, left, keep, cov = _solve(centres, shifts, p, a.shape[:2], T, lt, ref, turning)
    for _ in range(_FINE_PASSES + turning):
        shifts = _nudge(a, b, used, left, size, p, T, lt, ref)
        p, left, keep, cov = _solve(centres, shifts, p, a.shape[:2], T, lt, ref, turning)
    for _ in range(3):                                                     # what the others do, for the notes
        left = _nudge(a, b, used, left, size, p, T, lt, ref, far=True)
    sure = np.array([q[3] for q in used]) >= 1.4                           # a match that stands out: not noise
    agree = float(np.sum(np.hypot(left[:, 0], left[:, 1]) < 0.5))
    return p, centres, shifts, lost, left, keep, cov, sure, agree


def _apart(centres, left, keep, step):
    """Groups of 3 or more neighbouring blocks (2 when they agree to 0.1 px) left out of the fit that share one shift -> list of dicts, largest first.
    Noise leaves out single blocks here and there; a part with its own speed leaves out a patch."""
    lone = np.flatnonzero(~keep & (np.hypot(left[:, 0], left[:, 1]) > 0.2))
    groups, todo = [], set(lone.tolist())
    while todo:
        group = [todo.pop()]
        for i in group:                                                    # grows while it is walked
            for j in list(todo):
                near = np.max(np.abs(centres[i] - centres[j])) <= 1.5 * step
                if near and math.hypot(*(left[i] - left[j])) <= max(0.25, 0.2 * math.hypot(*left[i])):
                    todo.discard(j)
                    group.append(j)
        c, d = centres[group].mean(0), np.median(left[group], axis=0)
        same = np.max(np.hypot(*(left[group] - d).T))
        if len(group) >= 3 or (len(group) == 2 and same < 0.1 and math.hypot(*d) > 0.5):
            groups.append({"blocks": len(group), "centre_rc": (float(c[0]), float(c[1])),
                           "shift_px": (float(d[0]), float(d[1]))})
    return sorted(groups, key=lambda q: -q["blocks"])


def _wave_over_rows(centres, left, step, size):
    """Amplitude (px) of a sinusoid of the row in the misfit, 0 when noise explains it (1 in 1000)."""
    rows = np.unique(centres[:, 0])
    if len(rows) < 6:
        return 0.0
    # one value per row of blocks; rows of blocks that overlap count for fewer
    mean = np.array([left[centres[:, 0] == q].mean(0) for q in rows])
    many = np.array([np.sum(centres[:, 0] == q) for q in rows], float)
    scatter = float(np.mean([np.mean((left[centres[:, 0] == q] - left[centres[:, 0] == q].mean(0)) ** 2) for q in rows]))
    expected = scatter * np.mean(1.0 / np.maximum(many - 1.0, 1.0)) * max(1.0, size / step)
    span = float(np.ptp(rows))
    best = 0.0
    for f in np.linspace(0.5 / span, 0.5 / float(np.median(np.diff(rows))), 24):
        A = np.column_stack([np.ones(len(rows)), np.sin(2 * np.pi * f * rows), np.cos(2 * np.pi * f * rows)])
        fit = A @ np.linalg.lstsq(A, mean, rcond=None)[0]
        fit = fit - fit.mean(0)
        best = max(best, float(np.sqrt(2.0 * np.max(np.mean(fit ** 2, axis=0)))))
    # the largest of some 48 means of noise stays below about 4.5 deviations of one
    return best if best > 4.5 * math.sqrt(2.0 * expected / 1.0) else 0.0


def _smooth_part(centres, left, shape):
    """The share of the misfit that a quadratic over the picture explains (about 6 / n for noise)."""
    y, x = centres[:, 0] / shape[0] - 0.5, centres[:, 1] / shape[1] - 0.5
    Q = np.column_stack([np.ones(len(y)), y, x, y * y, x * y, x * x])
    fit = Q @ np.linalg.lstsq(Q, left, rcond=None)[0]
    return float(np.sum(fit ** 2) / max(np.sum(left ** 2), 1e-30))


#: The pictures are compared as wholes at no more than this many pixels (shrunk by averaging above it).
_WHOLE_PIXELS = 300_000


def _shrink(x, ok, k):
    """Mean of the good pixels in k x k squares, and where there are any."""
    if k == 1:
        return np.where(ok, x, 0.0), ok
    H, W = x.shape[0] // k * k, x.shape[1] // k * k
    n = ok[:H, :W].reshape(H // k, k, W // k, k).sum((1, 3))
    v = np.where(ok, x, 0.0)[:H, :W].reshape(H // k, k, W // k, k).sum((1, 3))
    return v / np.maximum(n, 1), n > 0.5 * k * k


def _detail(x, ok):
    """The picture without its slow shading: each pixel minus the mean of its surroundings."""
    h = max(4, min(x.shape) // 12)

    def box(v):
        p = np.pad(v, ((h + 1, h), (h + 1, h)))
        p = p.cumsum(0).cumsum(1)
        return p[2 * h + 1:, 2 * h + 1:] - p[:-2 * h - 1, 2 * h + 1:] - p[2 * h + 1:, :-2 * h - 1] + p[:-2 * h - 1, :-2 * h - 1]

    n = box(ok.astype(np.float64))
    return np.where(ok, x - box(np.where(ok, x, 0.0)) / np.maximum(n, 1.0), 0.0)


def _whole_shifts(a, b, moving, limit=6):
    """Shifts (row, col, likeness) of the whole picture (of the part, with *moving*) from *a* to *b*, the likeliest
    first, and how many of them the pictures cannot tell apart.

    The likeness is the correlation coefficient over the pixels the two pictures share at that shift, so that a large
    shift, which leaves little in common, is judged by what is left; at least a fifth must be left."""
    k = max(1, int(math.ceil(math.sqrt(a.size / _WHOLE_PIXELS))))
    fa, ma = _shrink(a, np.isfinite(a) if moving is None else np.isfinite(a) & moving, k)
    fb, mb = _shrink(b, np.isfinite(b), k)
    if ma.sum() < 64 or mb.sum() < 64:
        return [(0.0, 0.0, 0.0)], 1
    fa, fb = _detail(fa, ma), _detail(fb, mb)
    H, W = fa.shape
    size = (2 * H, 2 * W)
    Fa, Fa2, Fm = (np.conj(np.fft.rfft2(v, size)) for v in (fa, fa * fa, ma.astype(float)))
    Gb, Gb2, Gm = (np.fft.rfft2(v, size) for v in (fb, fb * fb, mb.astype(float)))
    n, sa, sb, saa, sbb, sab = (np.fft.irfft2(p * q, size) for p, q in (
        (Fm, Gm), (Fa, Gm), (Fm, Gb), (Fa2, Gm), (Fm, Gb2), (Fa, Gb)))
    m = np.maximum(n, 1.0)
    va, vb = saa / m - (sa / m) ** 2, sbb / m - (sb / m) ** 2
    enough = n >= 0.2 * ma.sum()
    floor = 1e-6 * max(float(va[0, 0]), float(vb[0, 0]), 1e-300)
    like = np.where(enough, (sab / m - sa * sb / m ** 2) / np.sqrt(np.maximum(va, floor) * np.maximum(vb, floor)), -1.0)
    doubt = 3.0 * (1.0 - np.clip(like, -1, 1) ** 2) / np.sqrt(m / 25.0)      # neighbouring pixels go together
    score = like - np.where(enough, doubt, 0.0)
    top = np.ones(size, bool)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            if i or j:
                top &= score >= np.roll(score, (i, j), axis=(0, 1))
    at = np.argwhere(top & enough)
    at = at[np.argsort(-score[tuple(at.T)], kind="stable")][:200]
    found = []
    for i, j in at:
        d = (int(i) - size[0] * (i >= H), int(j) - size[1] * (j >= W))
        if any(math.hypot(d[0] - q[0], d[1] - q[1]) < 3 for q in found):
            continue
        fine = [float(d[0]), float(d[1])]
        for ax in (0, 1):                                                  # between the pixels: a parabola
            e = (1, 0) if ax == 0 else (0, 1)
            lo, hi = (like[(i + g * e[0]) % size[0], (j + g * e[1]) % size[1]] for g in (-1, 1))
            bend = lo - 2 * like[i, j] + hi
            if bend < 0 and min(lo, hi) > -1:
                fine[ax] += float(np.clip(0.5 * (lo - hi) / bend, -0.5, 0.5))
        found.append((fine[0], fine[1], float(like[i, j]), float(doubt[i, j]), i, j))
        if len(found) >= limit:
            break
    if not found:
        return [(0.0, 0.0, 0.0)], 1
    top_like = found[0][2]
    equal = sorted((q for q in found if q[2] >= top_like - 1e-6), key=lambda q: math.hypot(q[0], q[1]))
    found = equal + [q for q in found if q[2] < top_like - 1e-6]           # equal, as in a pure pattern: smallest first
    best = found[0]
    close = 1 + sum(q[2] >= best[2] - 0.02 - q[3] - best[3] and q[2] > 0.5 * best[2] for q in found[1:])
    return [(q[0] * k, q[1] * k, q[2]) for q in found], close


#: At most this many frequencies are tried on one edge.
_MAX_FREQUENCIES = 4000


def _like_fits(fit, fr, rss_f, f, rss, n, span, given):
    """Other frequencies that fit the points as well as *f* -> [(frequency, sum of squares)], slowest first.

    As well: the sum of squares is larger by less than 14 times the scatter of a point (chance about 1 in 1000 for the
    true one). Frequencies on the same peak as *f* are in its own deviation and are left out."""
    out = []
    limit = rss + 14.0 * max(rss / max(n - 5, 1), 1e-8)
    for k in range(len(fr)):
        left, right = rss_f[max(k - 1, 0)], rss_f[min(k + 1, len(fr) - 1)]
        q, v = float(fr[k]), rss_f[k]
        if not given or len(fr) > 40:
            if v > left or v > right or v > limit + 0.05 * abs(rss_f[0] - rss) + 4.0 * (left + right - 2 * v):
                continue
            lo, hi = float(fr[max(k - 1, 0)]), float(fr[min(k + 1, len(fr) - 1)])
            for _ in range(3):
                around = np.linspace(lo, hi, 21)
                each = [fit(x)[0] for x in around]
                j = int(np.argmin(each))
                q, v = float(around[j]), each[j]
                lo, hi = float(around[max(j - 1, 0)]), float(around[min(j + 1, 20)])
        if v <= limit and abs(q - f) > (0.5 / span if not given or len(fr) > 40 else 1e-9 * f) \
                and q * span > 0.25 and all(abs(q - x[0]) > 1e-6 * q for x in out):
            out.append((q, v))
    return sorted(out)


def rs_estimate_from_line(points_rc, line_time_s, *, true_angle_deg=None, frequencies_hz=None,
                          reference_row=None, height=None, read_from="top", angle_error_deg=0.0):
    """Read a vibration, or the sideways speed, from one edge that is straight in the scene and wavy or slanted in the picture.

    *points_rc*: points on the edge, one per row or so. Returns a dict with ``motion``
    (for :func:`rs_correct`), ``reference_row`` (hand it to :func:`rs_correct` too), ``residual_px``, ``notes``
    and ``checked``.

    The column of the edge at row r is a straight line plus ``D_col(t(r))``. A sinusoid that stands out of the
    scatter gives a vibration (chance of taking one from noise alone: about 1 in 1000); with *true_angle_deg* (the
    edge's angle in the scene, counter-clockwise from +col) the straight part gives the translation along the
    columns too. Without it the translation cannot be told from the edge's own slope, and only the vibration is
    returned. *angle_error_deg* is the uncertainty of that angle: it goes into ``velocity_sd_px_s``, and it is
    usually the largest part (at 20 us per row, 0.1 degree is 87 px/s). The vibration carries ``fit_covariance``, from
    which :func:`rs_correct` works out the standard deviation row by row (it grows outside the edge, as the frequency
    is only known so well), ``rows_measured``, the first and last row of the points, and ``other_fits`` where the points
    cannot tell its frequency from another one (rows of sine, cosine, frequency, speed; the slowest is the one given).

    *frequencies_hz*: the frequencies tried; by default from a quarter of a period in the edge's time up to half a
    period per point, close enough that no peak falls between two. ``reference_row`` as in :func:`rs_correct`
    (default the middle of *height*, or of the points: give *height*, the picture's rows, or hand the returned
    ``reference_row`` on). A lens that bends straight lines, or an edge that is not straight, is read as motion."""
    op = "rs_estimate_from_line"
    p = np.asarray(points_rc, dtype=np.float64)
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 8 or not np.all(np.isfinite(p)):
        raise ValueError("%s: points_rc must be 8 or more finite (row, col) points" % op)
    lt = _signed_line_time(line_time_s, read_from, op)
    d_angle = _pos(angle_error_deg, "angle_error_deg", op, allow_zero=True)
    if d_angle and true_angle_deg is None:
        raise ValueError("%s: angle_error_deg belongs to true_angle_deg, which is not given" % op)
    p = p[np.argsort(p[:, 0], kind="stable")]
    r, c = p[:, 0], p[:, 1]
    if np.ptp(r) < 8:
        raise ValueError("%s: the points must span 8 rows or more (a near-horizontal edge carries nothing "
                         "about the motion along the columns)" % op)
    notes = []
    if reference_row is not None:
        ref = _finite(reference_row, "reference_row", op)
    elif height is not None:
        ref = (_pos(height, "height", op) - 1) / 2.0
    else:
        ref = float(r.min() + r.max()) / 2.0
        notes.append("neither height nor reference_row given: the motion counts from row %g, the middle of the "
                     "points. Hand reference_row=%g to rs_correct, or the correction is out of step" % (ref, ref))
    t = (r - ref) * lt
    span = float(np.ptp(t))
    if frequencies_hz is None:
        gaps = np.diff(np.unique(r))
        top = 0.5 / (float(np.median(gaps)) * abs(lt))
        low = 0.25 / span
        fr = np.linspace(low, max(top, 2 * low), min(int(8 * span * top) + 2, _MAX_FREQUENCIES))
    else:
        fr = np.sort(np.atleast_1d(np.asarray(frequencies_hz, dtype=np.float64)))
        if fr.ndim != 1 or len(fr) < 1 or not np.all(np.isfinite(fr)) or not np.all(fr > 0):
            raise ValueError("%s: frequencies_hz must be positive numbers" % op)
    n = len(c)
    base = np.column_stack([np.ones_like(t), t / span])

    def fit(f):
        A = base if f is None else np.column_stack([base, np.sin(2 * np.pi * f * t), np.cos(2 * np.pi * f * t)])
        sol = np.linalg.lstsq(A, c, rcond=None)[0]
        return float(np.sum((c - A @ sol) ** 2)), sol, A

    rss0, sol0, A0 = fit(None)
    rss_f = [fit(f)[0] for f in fr]
    k = int(np.argmin(rss_f))
    f = float(fr[k])
    if len(fr) > 1:
        around = np.linspace(fr[max(k - 1, 0)], fr[min(k + 1, len(fr) - 1)], 101)
        f = float(around[int(np.argmin([fit(q)[0] for q in around]))])
    rss, sol, A = fit(f)
    others = _like_fits(fit, fr, rss_f, f, rss, n, span, frequencies_hz is not None)
    if others and others[0][0] < f and others[0][1] <= rss + 1e-8:
        # equally good: the slowest is given, the rest named
        others.append((f, rss))
        f = others.pop(0)[0]
        rss, sol, A = fit(f)
        others.sort()
    noise2 = max(rss / max(n - 5, 1), 1e-8)                     # 1e-4 px: below it, rounding of the points
    # through noise alone rss / rss0 falls below q with the chance q ** ((n - 4) / 2) for one frequency: exact for any
    # number of points, so that a few good points are enough and a few bad ones are not
    chance = (math.log(len(fr)) + 0.5 * (n - 4) * math.log(max(rss, 1e-300) / rss0)) if rss0 > 0 else 0.0
    unit = np.max(np.abs(A), axis=0)
    solid = bool(np.all(unit > 1e-9)) and np.linalg.matrix_rank(A / np.where(unit > 0, unit, 1.0), tol=1e-6) == 4
    found = solid and chance < math.log(1e-3) and (rss0 - rss) / n > 1e-6
    motion = []
    if found:
        amp = math.hypot(sol[2], sol[3])
        # what the frequency adds to the uncertainty, unless it was given
        slope = 2 * np.pi * t * (sol[2] * np.cos(2 * np.pi * f * t) - sol[3] * np.sin(2 * np.pi * f * t))
        full = np.column_stack([A, slope]) if len(fr) > 1 else A
        size = np.sqrt(np.sum(full ** 2, axis=0))
        size = np.where(size > 0, size, 1.0)
        cov = np.linalg.pinv((full / size).T @ (full / size)) * noise2 / np.outer(size, size)
        order = [2, 3, 4, 1]                                    # sine, cosine, frequency, straight part
        joint = np.zeros((4, 4))
        use = [k for k in range(4) if order[k] < full.shape[1] and (k < 3 or true_angle_deg is not None)]
        unit = np.array([1.0, 1.0, 1.0, 1.0 / span])
        for a in use:
            for b in use:
                joint[a, b] = cov[order[a], order[b]] * unit[a] * unit[b]
        motion.append({"kind": "vibration", "amplitude_px": (0.0, float(amp)), "frequency_hz": f,
                       "phase_deg": float(math.degrees(math.atan2(sol[3], sol[2]))),
                       "fit_covariance": joint.tolist(), "rows_measured": (float(r.min()), float(r.max()))})
        if others:
            rows = []
            for q, _ in others[:20]:
                z = fit(q)[1]
                rows.append([float(z[2]), float(z[3]), float(q),
                             float((z[1] - sol[1]) / span) if true_angle_deg is not None else 0.0])
            motion[0]["other_fits"] = rows
            notes.append("the points cannot tell this vibration of %.5g Hz from one of %s Hz, which fits them as well but "
                         "differs between them: the difference is in position_error_px of rs_correct. More rows of the "
                         "edge, unevenly spaced, or frequencies_hz with the one that is possible, settle it"
                         % (f, ", ".join("%.5g" % q for q, _ in others[:4]) + (" ..." if len(others) > 4 else "")))
        if height is not None and np.ptp(r) < 0.8 * (float(height) - 1):
            notes.append("the points cover rows %g to %g of %g: outside them the vibration is carried on, and its error "
                         "grows with the distance (position_error_px of rs_correct has it)"
                         % (r.min(), r.max(), float(height)))
        if f * span < 1.0:
            notes.append("less than one period of the vibration (%.2f) lies in the points: its curve is read, but "
                         "frequency, amplitude and the straight part share it and are not reliable one by one"
                         % (f * span))
        notes.append("a lens that bends straight lines, or an edge that is not straight, is read as vibration too")
    else:
        rss, sol, A = rss0, sol0, A0
        cov = np.linalg.pinv(A.T @ A) * max(rss / max(n - 2, 1), 0.0)
    if true_angle_deg is not None:
        th = math.radians(_finite(true_angle_deg, "true_angle_deg", op))
        if abs(math.sin(th)) < 1e-3:
            raise ValueError("%s: a horizontal edge carries nothing about the motion along the columns" % op)
        # in the scene d(col)/d(row) = -cot(th) (rows down); the fit's slope is d(col)/dt = that / lt + v_col
        cot = -math.cos(th) / math.sin(th)
        per_degree = math.radians(1.0) / math.sin(th) ** 2 / abs(lt)
        sd = math.hypot(math.sqrt(cov[1, 1]) / span, per_degree * d_angle)
        motion.append({"kind": "translation", "velocity_px_s": (0.0, float(sol[1] / span - cot / lt)),
                       "velocity_sd_px_s": (0.0, float(sd))})
        notes.append("an error of 0.1 degree in true_angle_deg moves the speed by %.3g px/s%s"
                     % (0.1 * per_degree, "" if d_angle else " (give angle_error_deg to have it in the deviation)"))
    else:
        notes.append("without true_angle_deg the translation along the columns is not told from the edge's own "
                     "slope; only a vibration is read")
    if not found:
        notes.append("no vibration found above the points' scatter"
                     + ("; with %d points only a clear one can be told from scatter (RMS %.2g px around the straight "
                        "line)" % (n, math.sqrt(rss0 / n)) if n < 20 else ""))
    return {"motion": motion, "reference_row": ref, "residual_px": float(math.sqrt(rss / n)), "notes": notes,
            "checked": ["%d points, straight line plus a sinusoid over %d frequencies from %.4g to %.4g Hz; a faster vibration "
                        "is not looked for and can be read as a slower one" % (n, len(fr), fr[0], fr[-1])]}
