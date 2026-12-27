"""Practical series: measure holes, widths and distances in photos and judge them against tolerances, by comparison with a master.

Camera, lamp and fixture stay as they are. Take a photo of a part whose sizes are known (the master) at least five times, laid down again
each time, then the parts:

    from fullseye.practical import size
    items = [{"name": "hole A", "circle": [300, 350, 40], "master": 8.002, "u_master": 0.001, "nominal": 8.0, "tol": 0.05},
             {"name": "hole B", "circle": [700, 350, 25], "master": 5.001, "u_master": 0.001, "nominal": 5.0, "tol": 0.05},
             {"name": "width", "across": [500, 100, 500, 600], "master": 50.010, "u_master": 0.002, "nominal": 50.0, "tol": 0.1},
             {"name": "pitch", "between": ["hole A", "hole B"], "master": 40.0, "u_master": 0.002, "nominal": 40.0, "tol": 0.05}]
    r = size.run("part.png", items, master=["master1.png", "master2.png", "master3.png", "master4.png", "master5.png"])

``circle`` (x, y, radius) and ``across`` (from one edge to the other) are rough places in the first photo of the master, in px; they are
followed in the others when the part is shifted or turned a little. ``master`` is the size from its certificate, ``u_master`` the standard
uncertainty. The master must be made like the parts, with the same chamfer and surface: 0.1 mm more chamfer looks like another size, and no photo
tells the two apart. The answer is that size plus the difference seen: what lamp, chamfer and blur do to an edge is in both photos and cancels.

Every value comes with U (95 %, ``gum_expanded``): repetition (the scatter of the photos of the master, the largest part as a rule), master,
scale, sight (how differently the edges look), view (by how much the photo is larger or smaller somewhere than that of the master: a camera
that came nearer or tilted, or a part that is larger as a whole; one photo cannot tell which, so then the answer is unknown). OK = all of value - U .. value + U is inside of the tolerance, NG = all of it is outside,
otherwise unknown, with the reason. Round marks on the fixture (``anchor``) take out what the camera did; a part that leans against the fixture
is then seen in how it narrows to one side and in its holes, which become oval, and makes U larger. When the light, the focus or the roundness is not that of the master, nothing is judged.

Without a master there is an estimate and never OK or NG: ``size.run(photo, items, scale=...)``, where ``scale`` is ``mm_per_px`` with its
standard uncertainty ``u``; or ``circle`` with a known ``diameter`` in the plane of the part; or ``board``, a photo of a checkerboard there
(``corners`` = inner corners across and down, ``pitch`` in mm), which removes the tilt of the camera and the bend of the lens. Without a board
give ``lens``, the largest distortion in percent. ``tilt`` = the largest tilt in degrees (2), ``distance`` = camera to part in mm (infinity
for a telecentric lens; a wide phone lens is assumed): a tilted camera shows the near side larger. Its U: noise, edge, light, scale, tilt, lens.

A circle with ``"outer": True`` is taken at the outermost edge that goes round (a coin, a stamped part), otherwise at the strongest.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

import fullseye as fs

EDGE = 0.05        # px, half width: what is left of the bias of one edge on a sharp photo (table in docs/practical/size.md)
STILL = 5e-5       # share of the size: what a fixed camera may move without a trace in the photo (15 um nearer at 300 mm)
LENS = 3.0         # %: distortion at the corner of the photo that is allowed for when ``lens`` is not given
SHIFT, TURN = 0.05, 15.0                   # share of the longer side, degrees: a part that lies farther from the place of the master is not judged
FORM = 0.03        # share of the step: when the brightness across an edge differs more from that of the master, the edge is not judged
SLIP = 60.0        # px: an edge whose form differs by a share d of the step may lie up to 60 d elsewhere (345 drawn edges with other chamfers)
BLUNT = 0.02       # px^2: a smaller change of the width of an edge (its variance) from the master is not seen for sure; twice that in a piece of it
ALIKE = 0.1        # px: the chamfers of two good parts are never more alike than this; ``edge_tol`` when that is larger
BARE = 0.003       # share of the step: an edge nearer than this to a blurred step has no chamfer (drawn: 0.0009 without, 0.007 and more with one)
CHAMFER = 2.5      # px: a chamfer that changes the width of an edge by v px^2 moves it by up to CHAMFER * sqrt(v) (765 drawn photos, guide section 7)
NEAR = 9.0         # px: once an edge is found, only this far beside it is searched, so that the next edge is not taken for dirt
RIM = 0.5          # px: a stretch of an edge that lies farther off its circle or line than that of the master is dirt or a chip
CORR = 3.0         # px: neighbouring edge points share the noise of the blur, so only one point in this length counts
OVAL = 0.006       # long over short axis - 1 of a circle: more is a tilt (about 6 degrees) or a hole that is not round


def _profile(image, points, normals, half=8.0):
    """The mean brightness along the normals, 0.25 px apart, the width of the edge from 10 to 90 % of the step, and the two levels."""
    from scipy import ndimage
    t = np.arange(-half, half + 0.1, 0.25)
    at = points[:, :, None] + normals[:, :, None] * t
    mean = np.nanmean(ndimage.map_coordinates(image, [at[:, 0], at[:, 1]], order=1, mode="nearest"), axis=0)
    a, b = float(mean[:6].mean()), float(mean[-6:].mean())
    if abs(b - a) < 1e-6:
        return np.inf, a, b
    q = np.maximum.accumulate((mean - a) / (b - a))
    return float(np.interp(0.9, q, t) - np.interp(0.1, q, t)), a, b


def _ways(image, points, normals, r=None):
    """Where the edge lies (px along the normal from ``points``) by other fair rules: the steepest place after a stronger blur, and the
    places where the brightness is 35, 50 and 65 % of the way between the two sides. On a clean edge they agree; a chamfer, a halo or a
    glint moves them apart, and with other light the photo would have given one of the others."""
    from scipy import ndimage
    half = 7.0 if r is None else float(np.clip(0.6 * r, 3.0, 7.0))
    t = np.arange(-half, half + 0.05, 0.1)
    at = points[:, :, None] + normals[:, :, None] * t
    lines = ndimage.map_coordinates(image, [at[:, 0], at[:, 1]], order=1, mode="nearest")
    n = max(5, len(t) // 7)
    a, b = np.median(lines[:, :n], 1), np.median(lines[:, -n:], 1)
    good = np.abs(b - a) > 0.3 * np.median(np.abs(b - a))
    q = (lines[good] - a[good, None]) / (b - a)[good, None]
    middle = len(t) // 2

    def cross(level):                                                 # the crossing nearest to the point that was measured
        up = (q[:, :-1] < level) != (q[:, 1:] < level)
        far = np.where(up, np.abs(np.arange(q.shape[1] - 1) - middle), 10 ** 6)
        return float(np.median(t[far.argmin(1)][far.min(1) < 10 ** 6])) + 0.05 if up.any() else 0.0
    rise = []
    for sigma in (1.0, 2.0, 3.0):
        g = np.gradient(ndimage.gaussian_filter1d(q, sigma * 10, axis=1), axis=1)
        k = np.abs(t) < half - 1.5
        rise.append(float(np.median(t[k][np.abs(g[:, k]).argmax(1)])))
    low, mid, high = cross(0.35), cross(0.5), cross(0.65)
    return np.array([rise[1] - rise[0], rise[2] - rise[0], mid, (low + high) / 2 - mid])


def _ring(fit):
    """Places every px along a fitted circle, the normals there, and where they are (0 to 1)."""
    n = max(24, int(2 * np.pi * fit["r"]))
    a = (np.arange(n) + 0.5) / n
    v = np.stack([np.sin(2 * np.pi * a - np.pi), np.cos(2 * np.pi * a - np.pi)], 1)
    return (fit["cy"], fit["cx"]) + fit["r"] * v, v, a


def _goes_on(image, mid, direction, normal, at, inside):
    """Whether the same edge is there at each place ``at`` (px along the line): the step of the places ``inside``, within 2 px of the line."""
    from scipy import ndimage
    t = np.arange(-6.0, 6.5, 0.5)
    q = mid + at[:, None, None] * direction + t[:, None] * normal
    a = ndimage.gaussian_filter(ndimage.map_coordinates(image, [q[..., 0], q[..., 1]], order=1, mode="constant", cval=np.nan), (2.0, 1.0), mode="nearest")
    step = np.nan_to_num(np.abs(np.gradient(a, axis=1)))
    usual = np.nanmedian(a[inside, -1] - a[inside, 0])
    return (np.abs((a[:, -1] - a[:, 0]) / usual - 1) < 0.25) & (np.abs(t[step.argmax(1)]) <= 2.0)


def _row(image, p, mid, direction, normal):
    """The same along a fitted line: as far as its points go, and farther on both sides (to three times the length) while the same edge goes on."""
    s = (p - mid) @ direction
    core, more = (s.min(), s.max()), max(np.ptp(s), 30.0)
    at = np.arange(core[0] - more, core[1] + more + 1.0)
    inside = (at >= core[0]) & (at <= core[1])
    same = _goes_on(image, mid, direction, normal, at, inside)
    first, last = int(np.nonzero(inside)[0][0]), int(np.nonzero(inside)[0][-1])
    while first > 0 and same[first - 1]:
        first -= 1
    while last < len(at) - 1 and same[last + 1]:
        last += 1
    first, last = first + (3 if first and first < np.nonzero(inside)[0][0] - 3 else 0), last - (3 if last > np.nonzero(inside)[0][-1] + 3 else 0)      # not into a corner
    at = at[first:last + 1]
    return mid + at[:, None] * direction, np.repeat(normal[None], len(at), 0), (np.arange(len(at)) + 0.5) / len(at)


def _shape(image, points, normals, where, groups, r=None):
    """The form of the edge, first the whole of it, then in ``groups`` pieces (``where`` from 0 to 1): the brightness across it, every 0.1 px
    from the measured edge, from 0 on one side to 1 on the other."""
    from scipy import ndimage
    half = 7.0 if r is None else float(np.clip(0.6 * r, 3.0, 7.0))
    t = np.arange(-70, 71) * 0.1
    at = points[:, :, None] + normals[:, :, None] * np.clip(t, -half, half)
    lines, n = ndimage.map_coordinates(image, [at[:, 0], at[:, 1]], order=1, mode="nearest"), int(round((8.0 - half) * 10)) + 5
    k, out = np.clip((np.asarray(where) * groups).astype(int), 0, groups - 1), np.full((groups + 1, len(t)), np.nan)
    for g in range(groups + 1):
        v = np.sort(lines if g == 0 else lines[k == g - 1], 0)
        if len(v) >= 5:
            q = v[len(v) // 5:len(v) - len(v) // 5].mean(0)           # without the highest and lowest fifth: dirt, a glint
            a, b = q[:n].mean(), q[-n:].mean()
            if abs(b - a) > 1e-6:
                out[g] = ndimage.gaussian_filter1d((q - a) / (b - a), 5.0)
    return out


def _lay(moved, f) -> tuple:
    """Lay a form, given at all whole shifts (``moved``), on the form ``f``: what is left, the slope and the bend of ``f``, and how much of each it takes."""
    from scipy import ndimage
    near = moved[((moved - f) ** 2).sum(1).argmin()] - f
    slope, bend = ndimage.gaussian_filter1d(f, 2.0, order=1), ndimage.gaussian_filter1d(f, 2.0, order=2)          # a little shift, a little blur
    return near, slope, bend, np.linalg.lstsq(np.c_[slope, bend], near, rcond=None)[0]


def _shifts(p) -> np.ndarray:
    return np.array([p[np.clip(np.arange(len(p)) + d, 0, len(p) - 1)] for d in range(-25, 26)])


def _wider(p, q) -> float:
    """By how much (px^2, variance) the edge ``p`` is wider than ``q``: blunter above 0, sharper below. Blur, a movement and a chamfer all do it."""
    return 0.02 * float(_lay(_shifts(p), q)[3][1]) if np.isfinite(p).all() and np.isfinite(q).all() else np.nan


def _bare(p) -> bool:
    """Whether the form ``p`` is that of a step and a round blur, nothing else: an edge without a chamfer that can be seen."""
    from scipy import ndimage, optimize, special
    if not np.isfinite(p).all():
        return False
    t = np.arange(len(p)) * 0.1

    def off(q):                                                        # place, blur, height, level; smoothed as in _shape
        return ndimage.gaussian_filter1d(special.ndtr((t - q[0]) / q[1]), 1.0) * q[2] + q[3] - p
    fit = optimize.least_squares(off, [t[-1] / 2, 1.0, 1.0, 0.0], bounds=([0, 0.05, 0.5, -0.5], [t[-1], 5, 2, 0.5]))
    return bool(np.abs(fit.fun).max() < BARE)


def _unlike(p, q, more=0.0) -> float:
    """How far the form ``p`` of an edge is from ``q`` (share of the step) once they lie on each other: 0 = the same edge. Blur is made alike
    only as far as the focus wanders from photo to photo (0.45 px), for a chamfer that vanishes looks just like a better focus.
    ``more`` (px): a chamfer that much wider or narrower is still the same: ``q`` is pulled apart, or pushed together, at any one place."""
    if not (np.isfinite(p).all() and np.isfinite(q).all()):
        return np.nan
    t = np.arange(len(p), dtype=float)
    forms = [q]
    if more > 0:
        for cut in range(30, 111, 8):
            for wide in np.linspace(-10 * more, 10 * more, 7):
                forms.append(np.interp(np.where(t < cut, t, np.maximum(t - wide, cut)), t, q))
    best, moved = np.inf, _shifts(p)
    for f in forms:
        near, slope, bend, c = _lay(moved, f)
        blur = float(np.clip(c[1], -10.0, 10.0))                       # half of (4.5 x 0.1 px) squared
        shift = c[0] if blur == c[1] else slope @ (near - blur * bend) / (slope @ slope)
        best = min(best, float(np.abs(near - shift * slope - blur * bend).max()))
    return best


def _edges(image, kind, shape, reach):
    model = fs.ledger.create_metrology_model()
    add = {"circle": fs.ledger.add_metrology_object_circle_measure, "line": fs.ledger.add_metrology_object_line_measure}[kind]
    length = 2 * np.pi * shape[2] if kind == "circle" else np.hypot(shape[2] - shape[0], shape[3] - shape[1])
    add(model, *shape, n=int(np.clip(length / 2, 16, 400)))
    step = float(np.percentile(image, 99) - np.percentile(image, 1))
    return fs.ledger.apply_metrology_model(model, image, measure_length=reach, sigma=1.0, threshold=0.04 * step)[0], step


def _rim(image, x, y, r):
    """Edge points (row, col) on the outermost circle near the rough one. A coin or a part with a pattern has stronger edges inside than at
    its rim, so all edges on each ray are kept, and the largest circle that has an edge in at least 85 % of the directions is
    the rim. When a circle farther out fits as well as a pattern would, the rim is not clear and nothing is measured."""
    from scipy import ndimage
    n = int(np.clip(2 * np.pi * r / 3, 72, 720))
    a = np.arange(n) * 2 * np.pi / n
    t = np.arange(0.8 * r, 1.2 * r + 0.25, 0.5)
    smooth = ndimage.gaussian_filter(image, 1.0)
    ray = ndimage.map_coordinates(smooth, [y + np.sin(a)[:, None] * t, x + np.cos(a)[:, None] * t], order=1, mode="constant", cval=np.nan)
    g = np.abs(np.gradient(ray, axis=1))
    g = np.where(np.isfinite(g), g, 0.0)
    top = (g[:, 1:-1] >= g[:, :-2]) & (g[:, 1:-1] > g[:, 2:]) & (g[:, 1:-1] > 0.15 * np.percentile(g.max(1), 50))
    k, j = np.nonzero(top)
    left, mid, right = g[k, j], g[k, j + 1], g[k, j + 2]
    rho = t[j + 1] + 0.5 * 0.5 * (left - right) / np.maximum(left - 2 * mid + right, -np.inf) * (left - 2 * mid + right < 0)
    p = np.c_[y + np.sin(a[k]) * rho, x + np.cos(a[k]) * rho]
    if len(p) < 24:
        raise ValueError("no closed edge was found near the given circle")

    angle = a[k]
    waves = np.c_[np.ones_like(angle), np.cos(angle), np.sin(angle), np.cos(2 * angle), np.sin(2 * angle)]      # a circle off centre, a bit oval
    rng, found = np.random.default_rng(0), []
    third = [np.nonzero(k * 3 // n == i)[0] for i in range(3)]
    if min(map(len, third)) == 0:
        raise ValueError("only a part of the circle has an edge")
    wide = max(1.0, 0.006 * r)
    for _ in range(4000):
        q = [rng.choice(i) for i in third]
        if abs(np.linalg.det(waves[q, :3])) < 0.1:
            continue
        w = np.linalg.solve(waves[q, :3], rho[q])
        if np.hypot(w[1], w[2]) < 0.1 * r and 0.85 * r < w[0] < 1.15 * r:
            found.append((len(np.unique(k[np.abs(waves[:, :3] @ w - rho) < wide])) / n, *w))
    good = []
    for _, *w in sorted(found, reverse=True)[:200]:
        w = np.r_[w, 0.0, 0.0]
        for tol in (wide, wide, 1.5, 1.5, 1.5):
            near = np.abs(waves @ w - rho) < max(tol, 1.5)
            if near.sum() < 24:
                break
            w = np.linalg.lstsq(waves[near], rho[near], rcond=None)[0]
        near = np.abs(waves @ w - rho) < 1.5
        good.append((len(np.unique(k[near])) / n, w[0], near))
    clear = [f for f in good if f[0] >= 0.85]
    if not clear:
        raise ValueError("the rim is not clear: no circle has an edge all the way round (best %.0f %%)" % (100 * max((f[0] for f in good), default=0)))
    outer = max(f[1] for f in clear)
    pick = max((f for f in clear if f[1] > outer - 2.0), key=lambda f: f[0])
    if any(f[0] >= 0.6 and f[1] > pick[1] + max(3.0, 0.01 * r) for f in good):
        raise ValueError("the rim is not clear: more than one circle fits (a shadow, a pattern in the background)")
    rival = max(abs(f[1] - pick[1]) for f in good if f[0] >= 0.95 * pick[0] and abs(f[1] - pick[1]) < 0.02 * r)      # nearly as good: part of U
    return p[pick[2]], rival


def _circle(image, x, y, r, outer=False):
    """The circle nearest to the rough one: measured again from what was found, until it stays."""
    if outer:
        p, rival = _rim(image, x, y, r)
        c = _circle_once(image, x, y, r, p=p)
        c["ways"] = np.r_[c["ways"], rival]
        return c
    given = np.array([x, y, r], float)
    for _ in range(8):
        c = _circle_once(image, x, y, r, strict=False)
        now = np.array([c["centre"][1], c["centre"][0], c["r"]])
        moved, (x, y, r) = np.abs(now - (x, y, r)).max(), now
        if np.hypot(*(now - given)[:2]) > given[2] or not 0.5 < r / given[2] < 2:
            raise ValueError("no circle of this size was found near the given place")
        if moved < 0.3:
            return _circle_once(image, x, y, r, reach=float(np.clip(0.35 * r, 4.0, NEAR)))
    raise ValueError("the edge near the given circle is no circle")


def _pieces(where, off, length):
    """Median distance from the fitted edge in each piece (up to 24, two points or more in each); ``where`` runs from 0 to 1 along the edge."""
    n = int(np.clip(np.clip(length / 2, 16, 400) // 2, 4, 24))
    k = np.clip((np.asarray(where) * n).astype(int), 0, n - 1)
    return np.array([np.median(off[k == i]) if np.any(k == i) else np.nan for i in range(n)])


def _circle_once(image, x, y, r, strict=True, p=None, reach=None):
    """Centre and radius from the edge points; the points far from the circle (dirt, a glint) are left out."""
    if p is None:
        got, _ = _edges(image, "circle", (y, x, r), reach or max(4.0, 0.35 * r))
        p = np.asarray(got["edge_points"], float).reshape(-1, 2)
        if got["params"] is None or len(p) < 8:
            raise ValueError("no closed edge was found near the given circle")
    every = p
    for _ in range(3):
        fit = fs.ledger.fit_circle_geometric(p)
        d = np.hypot(p[:, 0] - fit["cy"], p[:, 1] - fit["cx"]) - fit["r"]
        keep = np.abs(d - np.median(d)) < max(0.3, 4 * 1.4826 * np.median(np.abs(d - np.median(d))))
        if keep.all() or keep.sum() < 8:
            break
        p = p[keep]
    q = every - (fit["cy"], fit["cx"])
    pieces = _pieces((np.arctan2(q[:, 0], q[:, 1]) + np.pi) / (2 * np.pi), np.hypot(*q.T) - fit["r"], 2 * np.pi * r)
    a = np.arctan2(p[:, 0] - fit["cy"], p[:, 1] - fit["cx"])
    seen = len(np.unique(np.floor((a + np.pi) / (2 * np.pi) * 24).astype(int) % 24)) / 24
    if strict and seen < 0.75:
        raise ValueError("only %.0f %% of the circle has an edge" % (100 * seen))
    normals = np.stack([np.sin(a), np.cos(a)], 1)
    width, *levels = _profile(image, p, normals, half=min(8.0, 0.8 * fit["r"]))
    bend = min(((width / 2.563) ** 2 + 1.0) / (2 * fit["r"]), 0.2 * fit["r"])       # sigma^2 / 2r, sigma = blur of the photo and of the op
    return {"points": p + bend * normals, "centre": (float(fit["cy"]), float(fit["cx"])), "r": float(fit["r"] + bend), "rms": float(np.std(d)), "pieces": pieces,
            "normals": normals, "width": width, "levels": levels, "n": max(3.0, 2 * np.pi * fit["r"] * seen / CORR), "bend": float(bend),
            "form": _shape(image, *_ring(fit), 4, fit["r"]) if strict else None, "ways": _ways(image, p, normals, fit["r"]) if strict else None}


def _line(image, at, along, length, reach):
    """A straight edge through ``at`` in the direction ``along``: a point, the direction, and the scatter."""
    a, b = at - along * length / 2, at + along * length / 2
    got, _ = _edges(image, "line", (*a, *b), reach)
    p = np.asarray(got["edge_points"], float).reshape(-1, 2)
    if got["params"] is None or len(p) < 6:
        raise ValueError("no straight edge was found near one end")
    if reach > NEAR:                                                   # once more, only near what was found
        mid, direction = np.median(p, 0), np.linalg.svd(p - np.median(p, 0))[2][0]
        direction = direction * (1.0 if direction @ along > 0 else -1.0)
        if direction @ along > 0.9:
            return _line(image, at + ((mid - at) @ (n := np.array([-direction[1], direction[0]]))) * n, direction, length, NEAR)
    else:                                                              # the ends where the edge has stopped (a corner of the part) are left out
        normal, where = np.array([-along[1], along[0]]), np.arange(-length / 2, length / 2 + 0.5)
        good = np.nonzero(_goes_on(image, at + np.median((p - at) @ normal) * normal, along, normal, where, np.ones(len(where), bool)))[0]
        if len(good) and where[good[-1]] - where[good[0]] >= max(8.0, 0.4 * length):
            low, high = (where[good[0]] + (4 if good[0] > 2 else 0), where[good[-1]] - (4 if good[-1] < len(where) - 3 else 0))
            inner = ((p - at) @ along >= low) & ((p - at) @ along <= high)
            if inner.sum() >= 6:
                p, at, length = p[inner], at + (low + high) / 2 * along, high - low
    every = p
    for _ in range(3):
        mid = p.mean(0)
        direction = np.linalg.svd(p - mid)[2][0]
        direction = direction * (1.0 if direction @ along > 0 else -1.0)      # one side stays one side in every photo
        normal = np.array([-direction[1], direction[0]])
        d = (p - mid) @ normal
        keep = np.abs(d - np.median(d)) < max(0.3, 4 * 1.4826 * np.median(np.abs(d - np.median(d))))
        if keep.all() or keep.sum() < 6:
            break
        p = p[keep]
    pieces = _pieces((every - at) @ direction / length + 0.5, (every - mid) @ normal, length)
    width, *levels = _profile(image, p, np.repeat(normal[None], len(p), 0))
    return {"points": p, "rms": float(np.std(d)), "n": max(3.0, length / CORR), "pieces": pieces, "width": width, "levels": levels,
            "form": _shape(image, *_row(image, p, mid, direction, normal), 2), "ways": _ways(image, p, np.repeat(normal[None], len(p), 0))}


def _board(scale):
    """The plane of a checkerboard: px (row, col) to mm, and how well the corners fit (px)."""
    image = _read(scale["board"])
    cols, rows = scale["corners"]
    found = np.asarray(fs.ledger.find_checkerboard_corners(image, (cols, rows)), float).reshape(-1, 2)
    want = np.asarray(fs.ledger.checkerboard_points((cols, rows), float(scale["pitch"])), float).reshape(-1, 2)
    return found, want


def _homography(src, dst):
    def norm(q):
        c, s = q.mean(0), np.sqrt(2) / np.mean(np.hypot(*(q - q.mean(0)).T))
        return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1.0]])
    A, B = norm(src), norm(dst)
    p, q = (np.c_[u, np.ones(len(u))] @ M.T for u, M in ((src, A), (dst, B)))
    rows = np.concatenate([np.c_[p, 0 * p, -q[:, :1] * p], np.c_[0 * p, p, -q[:, 1:2] * p]])
    return np.linalg.inv(B) @ np.linalg.svd(rows)[2][-1].reshape(3, 3) @ A


def _apply(H, q):
    w = np.c_[q, np.ones(len(q))] @ H.T
    return w[:, :2] / w[:, 2:]


def _read(source):
    if isinstance(source, (str, Path)):
        if not Path(source).is_file():
            raise ValueError("%s: there is no such file" % source)
        try:
            source = fs.imgio.load(str(source))
        except Exception as e:                                         # every decoder has its own errors
            raise ValueError("%s cannot be read as a photo" % source) from e
    a = np.asarray(source)
    a = a / float(np.iinfo(a.dtype).max) if a.dtype.kind in "iu" else np.asarray(a, float)
    a = a[..., :3].mean(-1) if a.ndim == 3 else a
    if a.ndim != 2 or min(a.shape) < 32 or not np.isfinite(a).all():
        raise ValueError("a photo of at least 32 x 32 finite pixels is needed")
    return a


KEYS = ("name", "circle", "across", "between", "outer", "master", "u_master", "nominal", "tol", "min", "max")


def _checked(items) -> list[dict]:
    """The items, or a sentence that says which one is wrong and how."""
    if not isinstance(items, (list, tuple)) or not items or not all(isinstance(i, dict) and isinstance(i.get("name"), str) and i["name"] for i in items):
        raise ValueError("a list of items is needed, each with a name")
    names = [it["name"] for it in items]
    if len(set(names)) != len(names):
        raise ValueError("every item needs a name of its own")
    for it in items:
        odd = [k for k in it if k not in KEYS]
        if odd:
            raise ValueError("item %s: the word %s is not known (known: %s)" % (it["name"], ", ".join(map(str, odd)), ", ".join(KEYS)))
        if sum(k in it for k in ("circle", "across", "between")) != 1:
            raise ValueError("item %s: an item needs one of circle, across, between" % it["name"])
        if ("nominal" in it) != ("tol" in it):
            raise ValueError("item %s: nominal and tol go together" % it["name"])
        for k, n in (("circle", 3), ("across", 4), ("master", 0), ("u_master", 0), ("nominal", 0), ("tol", 0), ("min", 0), ("max", 0)):
            if k in it:
                v = it[k] if n else [it[k]]
                if not isinstance(v, (list, tuple, np.ndarray)) or len(v) != max(n, 1) or not all(isinstance(q, (int, float, np.number)) and not isinstance(q, bool) and np.isfinite(q) for q in v):
                    raise ValueError("item %s: %s has to be %s" % (it["name"], k, "%d numbers" % n if n else "a number"))
                if (k in ("u_master", "tol") and v[0] < 0) or (k == "master" and v[0] <= 0):
                    raise ValueError("item %s: %s is too small (%s)" % (it["name"], k, v[0]))
        low, high = _room(it)
        if low > high:
            raise ValueError("item %s: no size fits all of its tolerances (at least %g and at most %g): check nominal, tol, min and max" % (it["name"], low, high))
        if "between" in it:
            lost = [q for q in it["between"] if q not in {i["name"] for i in items if "circle" in i}]
            if len(it["between"]) != 2 or lost:
                raise ValueError("item %s: between needs the names of two circles of the list" % it["name"])
    return list(items)


def run(source, items, scale=None, master=None, edge_tol=None, anchor=None, height_tol=None, distance=None, lens=None) -> dict:
    """Measure ``items``; judge them against ``master``. See the head of this module for the forms of ``items``, ``scale`` and ``master``."""
    items = _checked(items)
    if master is not None:
        if scale is not None:
            raise ValueError("give a master or a scale, not both: the master is the scale")
        return _against(source, items, [master] if isinstance(master, (str, Path)) or getattr(master, "ndim", 0) else list(master), edge_tol, anchor, height_tol, distance, lens)
    if any(q is not None for q in (edge_tol, anchor, height_tol, distance, lens)):
        raise ValueError("edge_tol, height_tol, distance, lens and anchor belong to a comparison with a master")
    return _alone(source, items, scale)


def _alone(source, items, scale=None) -> dict:
    """One photo without a master: an estimate with its uncertainty, never OK or NG."""
    image, scale = _read(source), dict(scale or {})
    H, u_scale, plane, notes, blocked = np.diag([1.0, 1.0, 1.0]), 0.0, False, [], ""
    here = np.array(image.shape) / 2                                   # (row, col): where the scale holds
    if "board" in scale:
        found, want = _board(scale)
        found, middle = found[:, ::-1], np.array(image.shape[::-1]) / 2 - 0.5            # (x, y)

        def straight(q, k):                                           # one number for the bend of the lens, in units of half the picture
            d = np.asarray(q, float) - middle
            return middle + d * (1 + k * np.sum(d ** 2, 1, keepdims=True) / np.max(middle) ** 2)

        def left(k):
            q = straight(found, k[0])
            return (_apply(np.linalg.inv(_homography(q, want)), want) - q).ravel()
        from scipy.optimize import least_squares
        lens = float(least_squares(left, [0.0], x_scale=0.01).x[0])
        H, plane = _homography(straight(found, lens), want), True
        fit = float(np.sqrt(np.mean(left([lens]) ** 2) * 2))
        u_scale = float(np.hypot(fit, 0.02) / np.ptp(found, 0).min())
        if fit > 0.15:
            blocked = "the board does not fit a plane (%.2f px): the lens bends the picture, so it must be calibrated first" % fit
        notes.append("board: %d corners fit a plane within %.3f px, distortion %.2f %%" % (len(found), fit, 100 * lens))
    elif "circle" in scale:
        ref = _circle(image, *scale["circle"], outer=bool(scale.get("outer")))
        k, here = float(scale["diameter"]) / (2 * ref["r"]), np.array(ref["centre"])
        H = np.diag([k, k, 1.0])
        u_ref = np.linalg.norm([2 * ref["rms"] / np.sqrt(ref["n"]), 2 * EDGE / np.sqrt(3), 2 * np.abs(ref["ways"]).max() / np.sqrt(3)]) / (2 * ref["r"])
        u_scale = float(np.hypot(u_ref, float(scale.get("u_diameter", 0.0)) / float(scale["diameter"])))
        notes.append("scale %.6f mm/px from the known circle" % k)
        if "u_diameter" not in scale:
            notes.append("the known diameter is taken as exact: u_diameter was not given")
    elif "mm_per_px" in scale:
        k = float(scale["mm_per_px"])
        if not k > 0:
            raise ValueError("mm_per_px must be above 0")
        H, u_scale = np.diag([k, k, 1.0]) @ scale.get("view", np.eye(3)), float(scale.get("u", 0.0)) / k
        if "u" not in scale:
            blocked = "how sure mm_per_px is was not given: add u, its standard uncertainty (0 only when it is exact)"
    else:
        blocked = "the scale is not known: give mm_per_px, a circle of known diameter, or a board"

    def world(points):                                                # (row, col) in px -> (x, y) in mm
        q = np.asarray(points, float)[:, ::-1]
        return _apply(H, straight(q, lens) if plane else q)
    unit, out, circles = "mm" if plane or "circle" in scale or "mm_per_px" in scale else "px", {}, {}
    for it in sorted(items, key=lambda q: "between" in q):             # a distance needs its circles first
        name = it["name"]
        try:
            if "circle" in it:
                c = _circle(image, *it["circle"], outer=bool(it.get("outer")))
                w = world(c["points"])
                fit = fs.ledger.fit_circle_geometric(w[:, ::-1])
                a = np.arctan2(w[:, 1] - fit["cy"], w[:, 0] - fit["cx"])
                rad = np.hypot(w[:, 1] - fit["cy"], w[:, 0] - fit["cx"])
                _, p, q = np.linalg.lstsq(np.c_[np.ones_like(a), np.cos(2 * a), np.sin(2 * a)], rad, rcond=None)[0]
                per_px, noise = fit["r"] / c["r"], c["rms"] / np.sqrt(c["n"])
                c.update(value=2 * fit["r"], xy=np.array([fit["cx"], fit["cy"]]), light=2 * float(np.abs(c["ways"]).max()), oval=float(2 * np.hypot(p, q) / fit["r"]), oval_xy=np.array([p, q]) * 2 / fit["r"], per_px=per_px,
                         parts=(2 * noise, float(np.hypot(2 * EDGE / np.sqrt(3), 0.5 * c["bend"]))), noise_oval=4 * c["rms"] / np.sqrt(c["n"]) / c["r"])
                circles[name] = c
            elif "across" in it:
                x1, y1, x2, y2 = map(float, it["across"])
                a, b = np.array([y1, x1]), np.array([y2, x2])
                size = np.hypot(*(b - a))
                n = (b - a) / size
                along = np.array([-n[1], n[0]])
                sides = [_line(image, q, along, float(it.get("length", max(12.0, 0.2 * size))), min(0.35 * size, 25.0)) for q in (a, b)]
                p, q = (world(s["points"]) for s in sides)
                d = np.linalg.svd(np.r_[p - p.mean(0), q - q.mean(0)])[2][0]
                turn = [np.linalg.svd(v - v.mean(0))[2][0] for v in (p, q)]
                value = abs(float((q.mean(0) - p.mean(0)) @ np.array([-d[1], d[0]])))
                skew = float(np.degrees(np.arccos(min(1.0, abs(turn[0] @ turn[1])))))
                px = abs(float((sides[1]["points"].mean(0) - sides[0]["points"].mean(0)) @ n))
                c = {"value": value, "per_px": value / px, "sides": sides, "skew": skew, "light": float(sum(np.abs(s["ways"]).max() for s in sides)), "width": max(s["width"] for s in sides),
                     "parts": (float(np.hypot(*(s["rms"] / np.sqrt(s["n"]) for s in sides))), np.sqrt(2) * EDGE / np.sqrt(3))}
            elif "between" in it:
                p, q = (circles[k] for k in it["between"])
                c = {"of": list(it["between"]), "value": float(np.hypot(*(p["xy"] - q["xy"]))), "per_px": (p["per_px"] + q["per_px"]) / 2, "width": max(p["width"], q["width"]),
                     "parts": (np.sqrt(2) * float(np.hypot(p["rms"] / np.sqrt(p["n"]), q["rms"] / np.sqrt(q["n"]))), 0.02)}
            else:
                raise ValueError("an item needs circle, across or between")
        except (KeyError, ValueError) as e:
            c = {"value": None, "U": None, "why": "%s was not measured" % e if isinstance(e, KeyError) else str(e)}
        c["spec"] = {k: float(it[k]) for k in ("min", "max", "nominal", "tol") if k in it}
        out[name] = c
    out = {it["name"]: out[it["name"]] for it in items}
    # What one photo without a board cannot exclude goes into U: a tilt (as far as the largest circle allows it) and the bend of the lens.
    tilt = lens_part = 0.0
    if not plane:
        angle = np.radians(float(scale.get("tilt", 2.0)))             # 2 degrees do not show in one photo
        steep = max([angle] + [np.sqrt(2 * c["oval"]) for c in circles.values() if c["oval"] > 3 * c["noise_oval"]])
        focal = float(scale["distance"]) / H[0, 0] if "distance" in scale and unit == "mm" else 0.75 * max(image.shape)
        tilt = max([angle ** 2] + [2 * c["oval"] for c in circles.values() if c["oval"] > 3 * c["noise_oval"]])
        notes.append("no board: a tilt of %.1f degrees is allowed for" % np.degrees(np.sqrt(tilt)))
        lens_part = float(scale.get("lens", 0.0)) / 100
        if "lens" not in scale and not blocked:
            blocked = "the bend of the lens is not known: give lens (largest distortion in %, from the data sheet), or use a board"
    for name, c in out.items():
        if c.get("value") is not None:
            bent = lens_part * (3 if name in circles else 1)          # the local scale changes three times as much as a long distance
            at = np.mean([c["centre"]] if "centre" in c else [circles[k]["centre"] for k in c["of"]] if "of" in c else [v["points"].mean(0) for v in c["sides"]], 0)
            near = 0.0 if plane else steep * float(np.hypot(*(at - here))) / focal / np.sqrt(2)      # size of the tilt known, direction not
            c["u_parts"] = {"noise": c["parts"][0] * c["per_px"], "edge": c["parts"][1] * c["per_px"], "scale": c["value"] * u_scale,
                            "light": c.get("light", 0.0) * c["per_px"] / np.sqrt(3), "tilt": c["value"] * float(np.hypot(tilt / np.sqrt(3), near)), "lens": c["value"] * bent / np.sqrt(3)}
            c["U"], c["seen"] = None, 2 * float(np.sqrt(sum(u ** 2 for u in c["u_parts"].values())))      # not an U: light and chamfer are not in it
    ovals = [c["oval"] for c in circles.values() if c["oval"] > max(OVAL, 3 * c["noise_oval"])]
    for name, c in out.items():
        why = c.get("why") or blocked
        if not why and c["width"] > 8:
            why = "the edge is blurred over %.0f px: focus, and take it again" % c["width"]
        if not why and ovals and len(ovals) == len(circles):
            why = "every circle is oval (%.1f %%): the camera is tilted; put a board in the plane of the part" % (100 * max(ovals))
        if not why and c.get("skew", 0) > 1.0:
            why = "the two edges are not parallel (%.1f degrees)" % c["skew"]
        c["verdict"], c["reason"] = "unknown", why or "an estimate only: without a master the light and the chamfer of the edge are part of the size"
    return {"items": out, "verdict": "unknown", "unit": unit, "notes": notes, "H": H, "image": image, "estimate": True}


def _most(parts) -> str:
    """The part that makes U large: standard uncertainties count about twice, the height is added as it is."""
    return max(parts, key=lambda k: parts[k] * (1 if k == "height" else 2))


def _room(it) -> tuple:
    """The smallest and the largest size that all tolerances of an item together allow."""
    around = (it["nominal"] - it["tol"], it["nominal"] + it["tol"]) if "tol" in it else (-np.inf, np.inf)
    return max(around[0], it.get("min", -np.inf)), min(around[1], it.get("max", np.inf))


def _limits(c, unit="mm") -> None:
    """OK when all of value - U .. value + U is inside of the tolerance, NG when all of it is outside, otherwise unknown."""
    sp = c["spec"]
    if not sp:
        c["verdict"], c["reason"] = "not judged", "no tolerance was given"
        return
    (low, high), most, slip = _room(sp), _most(c["u_parts"]), 1e-9 * abs(c["value"])      # slip: 7.95 + 0.05 is not 8.0 to the last bit
    if low - slip <= c["value"] - c["U"] and c["value"] + c["U"] <= high + slip:
        c["verdict"], c["reason"] = "OK", ""
    elif c["value"] + c["U"] < low - slip or c["value"] - c["U"] > high + slip:
        c["verdict"], c["reason"] = "NG", "all of value +- U lies outside of the tolerance"
    elif 2 * c["U"] > high - low:
        c["verdict"], c["reason"] = "unknown", "the tolerance is narrower than the measurement (U = %.4f %s, mostly from the %s)" % (c["U"], unit, most)
    else:
        c["verdict"], c["reason"] = "unknown", "a limit lies inside of value +- U (U = %.4f %s, mostly from the %s)" % (c["U"], unit, most)


# ---- against a master ----

PX = {"mm_per_px": 1.0, "u": 0.0, "lens": 0.0, "tilt": 0.0, "distance": float("inf")}      # sizes in px, everything else cancels in the difference


def _follow(first, other):
    """The turn and shift (2 x 3, on (x, y)) that take a place in ``first`` to the same place in ``other``, how alike the two are, and
    the mapping (3 x 3) that also lets the plane tilt and the camera come nearer."""
    k = max(1, int(round(max(first.shape) / 400)))
    small = [a[:a.shape[0] // k * k, :a.shape[1] // k * k].reshape(a.shape[0] // k, k, -1, k).mean((1, 3)) for a in (first, other)]
    try:
        t = fs.ledger.register_ecc(*small, motion="euclidean", levels=None)
    except ValueError as e:
        raise ValueError("the part was not found where the master lay: %s" % e) from e
    w = np.asarray(t["warp"], float)[:2].copy()
    w[:, 2] = w[:, 2] * k + (k - 1) / 2 * (1 - w[:, :2].sum(1))       # from the centres of the k x k pixels back to those of the photo
    try:
        plane = np.asarray(fs.ledger.register_ecc(*small, motion="homography", levels=1, warp_init=t["warp"])["warp"], float)
    except ValueError:
        return w, float(t["metric"]), None
    up = np.array([[k, 0, (k - 1) / 2], [0, k, (k - 1) / 2], [0, 0, 1.0]])
    return w, float(t["metric"]), up @ plane @ np.linalg.inv(up)


def _stretch(it, plane, places) -> float:
    """By how much (as a share) the picture is larger at this item than in the first photo of the master."""
    def length(p, q):
        a, b = _apply(plane, np.array([p, q], float))
        return np.hypot(*(a - b)) / np.hypot(*np.subtract(p, q))
    if plane is None:
        return np.nan
    if "circle" in it:
        x, y, r = it["circle"]
        return (length((x - r, y), (x + r, y)) + length((x, y - r), (x, y + r))) / 2 - 1
    a = np.reshape(it["across"], (2, 2)) if "across" in it else [places[n] for n in it["between"]]
    return length(*a) - 1


def _fixture(first, here):
    """The mapping (3 x 3, on (x, y)) that lays the marks of a photo on those of the first photo; both are lists of edge points (row, col).

    The middle of a round mark seen at an angle is not the middle of its picture, so the middles are taken again after the edge points were laid over."""
    def middles(H):
        fits = [fs.ledger.fit_circle_geometric(_apply(H, p[:, ::-1])[:, ::-1]) for p in here]
        return np.array([(q["cx"], q["cy"]) for q in fits])
    goal, H = np.array([(q["cx"], q["cy"]) for q in map(fs.ledger.fit_circle_geometric, first)]), np.eye(3)
    for _ in range(4):
        H = _homography(middles(H), goal) @ H
    return H / H[2, 2]


def _no_marks(image, marks):
    """The photo without the marks of the fixture (each filled with the brightness round it), so that only the part is left to be followed."""
    out = image.copy()
    y, x = np.mgrid[:image.shape[0], :image.shape[1]]
    for c in marks:
        d = np.hypot(y - c["centre"][0], x - c["centre"][1]) / c["r"]
        ring = (d > 1.5) & (d < 1.8)
        out[d <= 1.5] = np.median(image[ring]) if ring.any() else np.median(image)
    return out


def _ovals(now, before) -> tuple | None:
    """How much longer than wide (share) the holes became against the master, all of them together, the better seen ones counting more, and
    how sure that is (one sigma); None without a hole."""
    rows = []
    for name, c in now.items():
        old = [q[name] for q in before]
        if "oval_xy" in c and all("oval_xy" in q for q in old):
            usual = np.array([q["oval_xy"] for q in old])
            sure = max(c["noise_oval"], float(np.hypot(*usual.std(0, ddof=1))) if len(usual) > 1 else 0.0, 1e-9)
            rows.append((c["oval_xy"] - usual.mean(0), 1 / sure ** 2))
    if not rows:
        return None
    ways, weight = np.array([q[0] for q in rows]), np.array([q[1] for q in rows])
    return float(np.hypot(*(weight @ ways / weight.sum()))), float(1 / np.sqrt(weight.sum()))


def _leaning(items, planes, marks, places, ovals) -> np.ndarray:
    """By how much (as a share, half width) each item may look larger or smaller because the part leans against the fixture.

    The side that is nearer looks larger; how fast that changes along the part is seen in ``planes`` (the part, once the camera is taken
    out), whatever its size. Where the part touches the fixture is not seen: anywhere from the lowest mark to the item itself. A leaning
    part also looks shorter by tilt^2 / 2, and, when the camera does not look straight down either, longer or shorter by tilt x tilt of the
    camera: the higher edge moves sideways against the fixture. Both together stretch the part one way only, so what they do to a length is
    at most what they do to the holes (``ovals``: how much longer than wide they became, and one sigma of it); without a hole, in how
    much more the part shrank one way than the other, which a part of another shape does as well. It may add to the nearer side or take
    away from it. It is not reckoned from the first: a telecentric lens shows no nearer side."""
    middle = np.mean(marks, 0)
    C = np.array([[1, 0, middle[0]], [0, 1, middle[1]], [0, 0, 1.0]])
    seen = [np.linalg.inv(C) @ H @ C for H in planes]
    seen = np.array([H / H[2, 2] for H in seen])
    slope = seen[-1, 2, :2] - seen[:-1, 2, :2].mean(0)                 # share per px; it grows towards the side that is farther away
    way = [np.linalg.svd(H[:2, :2])[1] for H in seen]
    short, unsure = ovals if ovals is not None else (float(abs(way[-1][0] / way[-1][1] - np.mean([q[0] / q[1] for q in way[:-1]]))), 0.0)
    low, out = max((marks - middle) @ slope), []
    for it in items:
        at = np.mean([it["circle"][:2]] if "circle" in it else np.reshape(it["across"], (2, 2)) if "across" in it else [places[q] for q in it["between"]], 0) - middle
        high, flat = (_stretch(it, C @ np.array([[1, 0, 0], [0, 1, 0], [*slope, 1 - rest]]) @ np.linalg.inv(C), places) for rest in (low, at @ slope))
        near = max(abs(high), abs(flat))
        out.append(max(near, short + unsure, float(np.hypot(near + short, unsure))))      # both may go the same way; the noise of the holes goes any way
    return np.array(out)


def _moved(items, w):
    out = []
    for it in items:
        it = {k: v for k, v in it.items() if k not in ("nominal", "tol", "min", "max")}
        if "circle" in it:
            x, y, r = map(float, it["circle"])
            it["circle"] = [*(w[:, :2] @ (x, y) + w[:, 2]), r]
        elif "across" in it:
            a = np.reshape(np.asarray(it["across"], float), (2, 2))
            it["across"] = list((a @ w[:, :2].T + w[:, 2]).ravel())
        out.append(it)
    return out


def _sight(c):
    """What the light and the focus make of an edge: the other places of the edge, the levels beside it, its width."""
    v = c["sides"] if "sides" in c else [c]
    return {"ways": np.concatenate([q["ways"] for q in v]), "levels": np.concatenate([q["levels"] for q in v]), "width": c["width"]} if "ways" in v[0] else None


def _forms(c, all_items) -> list:
    """The forms of the edges an item rests on, one array for each edge."""
    return [q["form"] for q in (c["sides"] if "sides" in c else [all_items[k] for k in c["of"]] if "of" in c else [c])]


def _form_change(c, now, olds, more) -> tuple:
    """(largest difference of the form of the edges from the master, its limit, how many px the size may be wrong by it)."""
    mine, theirs = _forms(c, now), [_forms(q, b) for q, b in olds]
    worst, limit, px = 0.0, 0.0, 0.0
    for i, part in enumerate(mine):
        forms = np.array([q[i] for q in theirs])
        rest = [forms[np.arange(len(forms)) != k].mean(0) for k in range(len(forms))] if len(forms) > 2 else []
        own = np.array([[_unlike(forms[k, g], rest[k][g]) for g in range(len(part))] for k in range(len(rest))] or [[0.0] * len(part)])
        far = np.array([_unlike(part[g], forms[:, g].mean(0), more) for g in range(len(part))])
        shift = []
        for d, usual, least in ((far[:1], own[:, :1], FORM), (far[1:], own[:, 1:], 1.5 * FORM)):      # the whole edge; its pieces, which are noisier
            usual = max(0.3 * least, float(np.nanmax(usual, initial=0.0)))
            d = np.where(np.isfinite(d), d, 1.0 if least == FORM else 0.0)
            most = max(least, 1.3 * usual)
            if not limit or d.max() / most > worst / limit:
                worst, limit = float(d.max()), most
            shift.append(float(np.maximum(0, SLIP * (d - 0.5 * usual if least == FORM else d - 1.2 * usual)).mean()))
        px += (1 if "sides" in c or "of" in c else 2) * max(shift)
    return worst, limit, px


def _blunt_change(c, now, olds, more) -> tuple:
    """(largest change of the width of the edges, px^2, its limit, how many px the size may be wrong by it, in words).

    What ``_unlike`` takes for a little blur can just as well be another chamfer, and that moves the edge. The limit is what one more photo of
    the master would show (95 %), or the most that the chamfer allowed for (``more`` px) can do: a chamfer w px wide adds at most w^2 / 4 to the
    variance s^2 of the edge, so e px more add at most e s + e^2 / 4, and only e^2 / 4 when the master has none."""
    from scipy.stats import t as student
    mine, theirs = _forms(c, now), [_forms(q, b) for q, b in olds]
    n, px, seen, e = len(theirs), 0.0, [], max(more, ALIKE)
    wide = float(np.mean([q["width"] for q, _ in olds])) / 2.563      # sigma of the edge of the master
    for i, part in enumerate(mine):
        forms = np.array([q[i] for q in theirs])
        mean, groups = forms.mean(0), range(len(part))
        wider = np.nan_to_num([_wider(part[g], mean[g]) for g in groups])
        own = np.nan_to_num([[_wider(f[g], mean[g]) for g in groups] for f in forms])
        given = e ** 2 / 4 + (0.0 if all(_bare(q) for q in mean) else e * wide)
        limit = np.maximum(BLUNT * np.r_[1.0, np.full(len(part) - 1, 2.0)], given)           # the whole edge, then its pieces, which are noisier
        if n > 1:
            limit = np.maximum(limit, student.ppf(0.975, n - 1) * np.sqrt(1 + 1 / n) * own.std(0, ddof=1))
        off = np.where(np.abs(wider) > limit, CHAMFER * np.sqrt(np.abs(wider)), 0.0)
        px += (1 if "sides" in c or "of" in c else 2) * max(float(off[0]), float(off[1:].mean()))
        seen += list(zip(wider, limit))
    worst = max(seen, key=lambda q: abs(q[0]) / q[1])
    ways = {bool(v > 0) for v, limit in seen if abs(v) > limit}
    return abs(float(worst[0])), float(worst[1]), px, "" if not ways else "blunter in places and sharper in others" if len(ways) == 2 else "blunter" if True in ways else "sharper"


def known_px(before, name) -> float:
    return float(np.mean([q[name]["value"] for q in before]))


def _bumps(c, n=None) -> np.ndarray:
    """The edge in pieces (``n`` round a circle or along each side): how far each lies off, px, nan where no edge was found."""
    every = [q["pieces"] for q in (c["sides"] if "sides" in c else [c])]
    return np.concatenate([q[np.arange(n or len(q)) * len(q) // (n or len(q))] for q in every])


def _against(source, items, masters, edge_tol=None, anchor=None, height_tol=None, distance=None, lens=None) -> dict:
    """The size of the master plus what the part differs from it: what light, chamfer and blur do to an edge is in both, and cancels."""
    if not masters:
        raise ValueError("no photo of the master was given")
    if edge_tol is not None and not (np.isfinite(edge_tol) and edge_tol >= 0):
        raise ValueError("edge_tol is a tolerance in mm, 0 or more, got %r" % (edge_tol,))
    if (height_tol is None) != (distance is None):
        raise ValueError("height_tol and distance go together: the thickness counts as size x height_tol / distance (camera to part)")
    if height_tol is not None and not (np.isfinite(distance) and 0 <= height_tol < distance):
        raise ValueError("height_tol has to be 0 or more and smaller than distance, both in mm, got %r and %r" % (height_tol, distance))
    if anchor is not None and (len(anchor) < 4 or any(len(q) != 3 for q in anchor)):
        raise ValueError("anchor needs at least 4 round marks (x, y, radius) on the fixture: fewer do not show a tilt")
    if lens is not None and not (np.isfinite(lens) and 0 <= lens <= 20):
        raise ValueError("lens is the distortion at the corner in %%, 0 to 20, got %r" % (lens,))
    for it in items:                                                   # a slip of the pen, not a part of another size
        if "master" in it and "nominal" in it and abs(it["master"] - it["nominal"]) > 0.1 * abs(it["nominal"]) + it["tol"]:
            raise ValueError("item %s: the master (%g) and the size wanted (%g) differ by more than 10 %%: check the numbers and the unit" % (it["name"], it["master"], it["nominal"]))
    part, all_photos, photos = _read(source), len(masters), []
    for m in map(_read, masters):
        if not any(m.shape == q.shape and np.array_equal(m, q) for q in photos):
            photos.append(m)
    first = photos[0]
    seen, places, notes, planes, turns, marks = [], [], [], [], [], []
    if len(photos) < all_photos:
        notes.append("%d photos of the master were given, but only %d are different: the same photo counts once" % (all_photos, len(photos)))
    spots = {it["name"]: it["circle"][:2] for it in items if "circle" in it}
    bare = first                                                      # the first photo, without its marks when there are any
    for a in photos + [part]:
        if a.shape != first.shape:
            raise ValueError("the photos of master and part must have one size, got %s and %s" % (first.shape, a.shape))
        view, only = np.eye(3), a
        if anchor is not None:                                         # marks that do not move show what the camera did, apart from the part
            marks.append([_circle(a, *q) for q in anchor])
            view, only = _fixture([q["points"] for q in marks[0]], [q["points"] for q in marks[-1]]), _no_marks(a, marks[-1])
        bare = only if a is first else bare
        w, alike, plane = (np.eye(2, 3), 1.0, np.eye(3)) if a is first else _follow(bare, only)
        turns.append(w)
        planes.append(None if plane is None else view @ plane)         # with marks: what the part alone did
        if alike < 0.6:
            raise ValueError("%s does not look like the first photo of the master (correlation %.2f)" % ("the part" if a is part else "a photo of the master", alike))
        middle = np.array(first.shape[::-1]) / 2
        places.append(w[:, :2] @ middle + w[:, 2] - middle)
        seen.append(_alone(a, _moved(items, w), {**PX, "view": view})["items"])
    now, before, n, out, wide_edges = seen[-1], seen[:-1], len(photos), {}, {}
    if 1 < n < 5:
        notes.append("%d photos of the master: U falls quickly up to about 5, each with the master placed again" % n)
    # A camera that came nearer or tilted looks like a larger part. The largest change anywhere in the photo, along and across, counts for
    # every item: at one item a tilt can hide behind a part that is smaller by the same amount. That nothing is seen is no proof that
    # nothing moved, so STILL is always there.
    high, wide = first.shape
    probe = [{"across": (x - dx, y - dy, x + dx, y + dy)} for x in (0.25 * wide, 0.5 * wide, 0.75 * wide) for y in (0.25 * high, 0.5 * high, 0.75 * high) for dx, dy in ((20, 0), (0, 20))]
    grown = np.array([[_stretch(it, h, spots) for it in items + probe] for h in planes])
    change = np.abs(grown[-1] - grown[:-1].mean(0))
    oval = _ovals(now, before)
    # a part that is longer just as much as a tilt makes it shorter changes nothing there, but its holes become oval, which counts once it is seen for sure
    moved = STILL + max(float(change.max()), sum(oval) if oval and oval[0] > 3 * oval[1] else 0.0)
    # The lens: a part that lies elsewhere is drawn by another piece of the lens, and marks that stay in their place do not show it.
    middle, corner = np.array([wide, high]) / 2 - 0.5, np.hypot(wide, high) / 2

    def drawn(it, at):                                                 # length in a photo whose corner is off by 1 %
        x, y, r = it["circle"] if "circle" in it else (0, 0, 0)
        a = ([((x - r, y), (x + r, y)), ((x, y - r), (x, y + r))] if "circle" in it else [np.reshape(it["across"], (2, 2))] if "across" in it else [[at[q] for q in it["between"]]])
        a = np.array(a, float) - middle
        a = a * (1 + 0.01 * np.sum(a ** 2, -1, keepdims=True) / corner ** 2)
        return float(np.mean(np.hypot(*(a[:, 0] - a[:, 1]).T)))
    lay = []
    for w in turns:
        there = _moved(items, w)
        at = {q["name"]: q["circle"][:2] for q in there if "circle" in q}
        lay.append([drawn(q, at) for q in there])
    lay = np.array(lay)
    bent = (LENS if lens is None else float(lens)) * np.abs(lay[-1] / lay[:-1].mean(0) - 1)
    turned = np.degrees([np.arctan2(w[1, 0], w[0, 0]) for w in turns])
    off = (float(np.hypot(*(places[-1] - np.mean(places[:-1], 0)))), SHIFT * max(first.shape)), (float(abs(turned[-1] - turned[:-1].mean())), TURN)
    if marks:                                                         # what is left of the camera: how well the marks are seen (0.05 px at each end)
        moved = STILL + 0.15 / float(np.ptp([q["centre"] for q in marks[0]], 0).min())
    known = {it["name"]: float(it["master"]) / float(np.mean([q[it["name"]]["value"] for q in before])) for it in items
             if "master" in it and all(q[it["name"]]["value"] is not None for q in before)}
    usual_k = float(np.median(list(known.values()))) if known else None
    if known:
        odd = [name for name, k in known.items() if not 0.7 < k / usual_k < 1.4]
        if odd:
            odd = list(known) if len(known) < 3 else odd
            raise ValueError("the sizes of the master do not fit together: mm per px is %s; check master of %s" % (", ".join("%s %.4g" % q for q in known.items()), ", ".join(odd)))
        odd = [name for name, k in known.items() if abs(k / usual_k - 1) > 0.01 and abs(k / usual_k - 1) * known_px(before, name) > 2.5]
        if odd and len(known) > 2:
            notes.append("mm per px at %s is not that of the other items: a wide chamfer, or a slip in master" % ", ".join(odd))
    leans = usual_leans = np.zeros(len(items))
    if marks and any(h is None for h in planes):
        leans = leans + np.nan
    elif marks:
        round_ = np.array([q["centre"][::-1] for q in marks[0]])
        leans = usual_leans = _leaning(items, planes, round_, spots, oval)
        if n > 2:                                                      # how much each photo of the master seems to lean against the others
            rest = [[i for i in range(n) if i != q] for q in range(n)]
            usual_leans = np.max([_leaning(items, [planes[i] for i in r + [q]], round_, spots, _ovals(before[q], [before[i] for i in r])) for q, r in enumerate(rest)], 0)
        lying = [it["name"] for it, q in zip(items, leans) if q > 2 * moved]
        if lying:
            notes.append("%s: the part seems to lean against the fixture, U was made larger for it: look whether something lies under the part" % ", ".join(lying))
    for j, it in enumerate(items):
        name = it["name"]
        c, old = dict(now[name]), [q[name] for q in before]
        c["spec"] = {k: float(it[k]) for k in ("min", "max", "nominal", "tol") if k in it}
        c["verdict"], c["reason"], c["U"], c["px"] = "unknown", c.get("why", ""), None, c["value"]
        out[name] = c
        if c["value"] is None:
            continue
        c["value"] = None
        if "master" not in it:
            c["reason"] = "the size of the master was not given for this item (master, and its standard uncertainty u_master)"
            continue
        if any(q["value"] is None for q in old):
            c["reason"] = "in a photo of the master: %s" % next(q["reason"] for q in old if q["value"] is None)
            continue
        size, m = float(it["master"]), np.array([q["value"] for q in old])
        k = size / m.mean()                                            # mm per px, wrong by the edge bias at most, and only used on the difference
        c["value"], c["per_px"] = size + k * (c["px"] - m.mean()), k
        mine, theirs = _sight(c), [_sight(q) for q in old]
        other = 0.0
        if mine:
            ways = np.abs(mine["ways"] - np.mean([q["ways"] for q in theirs], 0))
            other = float(ways.reshape(-1, len(ways) // len(c.get("sides", [0]))).max(1).sum()) * (1 if "sides" in c else 2)
        form, blunt = (g(c, now, list(zip(old, before)), 0.0 if edge_tol is None else float(edge_tol) / k) for g in (_form_change, _blunt_change))
        other = max(other, form[2], blunt[2])
        view = moved * size
        lean = float(leans[j]) * size / np.sqrt(3)
        if not np.isfinite(view + lean):
            c["reason"] = "whether the camera stayed where it was could not be told from the photos"
            continue
        half = fs.ledger.gum_standard_uncertainty({"halfwidth": [abs(c["value"] - size) * 2 / m.mean(), view], "distribution": ["rectangular"] * 2})["u"]
        # ``sight`` is the largest change of any way to find the edge, a limit already: with k = 2 it goes into U as it is, not 1.15 times
        scatter = float(m.std(ddof=1)) * k * np.sqrt(1 + 1 / n) if n > 1 else 0.0       # one reading of the part, n of the master
        far = np.abs(m - np.median(m))
        if n > 2 and far.max() > max(1.0, 8 * float(np.median(far))):
            c["reason"] = "photo %d of the master reads %.2f px differently from the others: another part, or dirt" % (int(far.argmax()) + 1, far.max())
            continue
        # both edges of a hole or a width may lie anywhere between the two ends of the chamfer; between two centres half of that
        bevel = 0.0 if edge_tol is None else float(edge_tol) * (1 if "between" in it else 2) / np.sqrt(3)
        c["u_parts"] = {"repetition": scatter, "master": float(it.get("u_master", 0.0)), "scale": float(half[0]), "sight": other * k / 2, "view": float(half[1]), "edge form": bevel, "lens": bent[j] * size / np.sqrt(3), "tilt": lean}
        if n < 2:
            c["reason"] = "one photo of the master does not show how much a reading scatters: place it again for each photo, at least 5"
            continue
        def expanded(**other):
            parts = list({**c["u_parts"], **other}.values())
            return float(np.ravel(fs.ledger.gum_expanded({"u": parts, "sensitivity": [1.0] * len(parts), "dof": [n - 1] + [np.inf] * (len(parts) - 1)})["expanded"])[0]) if sum(parts) else 0.0
        c["U"] = expanded()
        if lean and leans[j] > usual_leans[j]:
            # a part that is seen to lean is off one way, and other errors come on top: what is more than the photos of the master show is added in full
            usual = float(usual_leans[j]) * size
            c["U"] = max(c["U"], expanded(tilt=usual / np.sqrt(3)) + float(leans[j]) * size - usual)
        if height_tol is not None:                                     # all parts of a lot may be thicker: this goes one way, so it is added in full
            c["u_parts"]["height"] = c["value"] * float(height_tol) / (float(distance) - float(height_tol))
            c["U"] += c["u_parts"]["height"]
        c["checks"], why = {"place": off[0], "turn": off[1], "form": (100 * form[0], 100 * form[1]), "blunt": blunt[:2]}, ""
        if off[0][0] > off[0][1] or off[1][0] > off[1][1]:
            why = "the part does not lie where the master lay (%.0f px, %.1f degrees away): put it in the same place" % (off[0][0], off[1][0])
        if mine:                                                       # was the photo taken as those of the master?
            level, width = np.mean([q["levels"] for q in theirs], 0), float(np.mean([q["width"] for q in theirs]))
            step = np.abs(np.diff(level.reshape(-1, 2), axis=1)).min()
            # what the photos of the master differ among themselves is allowed, three times
            light = 100 * np.abs(mine["levels"] - level).max() / step
            c["checks"]["light"] = (light, max(25.0, 300 * np.max(np.std([q["levels"] for q in theirs], 0, ddof=1)) / step))
            c["checks"]["focus"] = (abs(mine["width"] - width), max(0.7, 0.3 * width, 3 * np.std([q["width"] for q in theirs], ddof=1)) + (0.0 if edge_tol is None else float(edge_tol) / k))
            fine = min(len(v["pieces"]) for q in [c, *old] for v in (q["sides"] if "sides" in q else [q]))      # a size at the border of two numbers of pieces
            bumps, theirs_too = _bumps(c, fine), np.array([_bumps(q, fine) for q in old])
            mean = np.where(np.isfinite(theirs_too), theirs_too, 0).sum(0) / np.maximum(np.isfinite(theirs_too).sum(0), 1)
            own = float(np.nanmax(np.abs(theirs_too - mean), initial=0))
            gone = np.isnan(bumps) & ~np.isnan(theirs_too).any(0)
            rough = float(np.nanmax(np.abs(bumps - mean), initial=0))
            c["checks"]["edge"] = (rough, max(RIM, 1.5 * own))
            if light > c["checks"]["light"][1]:
                why = why or "the light is not that of the master (brightness beside the edge moved by %.0f %% of the step)" % light
            elif c["checks"]["focus"][0] > c["checks"]["focus"][1]:
                why = why or "the focus is not that of the master (edge %.1f px wide, master %.1f px)" % (mine["width"], width)
            elif form[0] <= form[1] and rough > c["checks"]["edge"][1] or rough > 3 or np.any(gone & np.roll(gone, 1)):
                why = why or "a piece of the edge is not where it should be (%.1f px off, %d pieces without an edge): dirt or a chip, wipe it and take the photo again" % (rough, gone.sum())
        if "oval_xy" in c:
            usual = np.array([q["oval_xy"] for q in old])
            turn = float(np.hypot(*(c["oval_xy"] - usual.mean(0))))
            c["checks"]["tilt"] = (100 * turn, 100 * max(OVAL, 4 * c["noise_oval"], 3 * float(np.hypot(*usual.std(0, ddof=1)))))
            if turn > c["checks"]["tilt"][1] / 100:
                why = why or "more oval than the master by %.1f %%: the part or the camera is tilted, or it is not round" % (100 * turn)
        if form[0] > form[1]:
            why = why or ("the edge does not look like that of the master (%.1f %% of the step, allowed %.1f): other light, focus, finish or chamfer. "
                          "Take master and part under the same light, or give the tolerance of the chamfer (edge_tol)") % (100 * form[0], 100 * form[1])
        if "u_master" not in it:
            why = "how sure the size of the master is was not given: add u_master, the standard uncertainty from its certificate"
        if why:
            c["reason"] = why
            continue
        _limits(c)
        if blunt[3]:
            wide_edges.setdefault(blunt[3], []).append(name)
            if c["verdict"] == "unknown" and _most(c["u_parts"]) == "sight":
                c["reason"] = "the edge is %s than that of the master: chamfer, focus or movement may be the cause. The size may be wrong by it, so U is larger (U = %.4f mm), too large for a verdict" % (blunt[3], c["U"])
    for how, names in wide_edges.items():
        notes.append("%s: the edge is %s than that of the master, U was made larger for it. Chamfer, focus or movement may be the cause: look at the part" % (", ".join(names), how))
    verdicts = [c["verdict"] for c in out.values()]
    whole = "NG" if "NG" in verdicts else "unknown" if "unknown" in verdicts else "OK" if "OK" in verdicts else "not judged"
    if edge_tol is None and any(v in ("OK", "NG") for v in verdicts):
        notes.append("without edge_tol a wider or narrower chamfer can give a wrong OK or NG: give its tolerance (--edge-tol 0.1)")
    long = [it["name"] for it in items if not marks and it.get("master", 0) > 25 and np.ptp(_room(it)) <= 0.2 + 1e-9]
    if long:
        notes.append("%s: longer than 25 mm with a tolerance of 0.1 mm or less needs marks on the fixture (anchor)" % ", ".join(long))
    left_out = [k for k, c in out.items() if c["verdict"] == "not judged"]
    if left_out and whole != "not judged":
        notes.append("no tolerance, so not part of the verdict: %s" % ", ".join(left_out))
    return {"items": out, "verdict": whole, "unit": "mm", "notes": notes, "image": part, "masters": n, "edge_tol": edge_tol, "anchor": bool(marks), "lens": lens,
            "scale": None if usual_k is None else {"mm_per_px": usual_k, "shows": [usual_k * wide, usual_k * high]},
            "height_tol": height_tol, "distance": distance, "unseen": ("edge" if edge_tol is None else "") + ("height" if height_tol is None else "")}


UNSEEN = {"edgeheight": ("面取りと厚みの違いは見ていない", "differences in chamfer and thickness were not looked at"),
          "edge": ("面取りの違いは見ていない", "a different chamfer was not looked at"), "height": ("厚みの違いは見ていない", "a different thickness was not looked at")}
WORDS = {"OK": ("OK", "OK"), "NG": ("NG", "NG"), "unknown": ("決められない", "unknown"), "not judged": ("判定していない", "not judged")}


CHECKS = {"form": ("縁の見え方の違い [段差の %]", "form of the edge [% of the step]"), "blunt": ("縁の鈍さ・鋭さの違い(超えたら U を広げる) [px²]", "blunter or sharper edge (above the limit U is larger) [px²]"), "place": ("置き場所の違い [px]", "place [px]"), "turn": ("回りの違い [度]", "turn [degrees]"), "edge": ("縁のでこぼこ [px]", "bumps of the edge [px]"), "light": ("明るさの違い [段差の %]", "light [% of the step]"), "focus": ("ピントの違い [縁の幅 px]", "focus [px of edge width]"), "tilt": ("傾きの違い [丸さ %]", "tilt [% oval]")}
PARTS = {"repetition": "置き直しのばらつき", "master": "見本の校正", "scale": "1 画素の mm", "sight": "縁の見え方", "view": "カメラの動き", "edge form": "面取りの公差", "height": "厚みの公差",
         "noise": "ノイズ", "edge": "縁の位置", "light": "光", "tilt": "傾き", "lens": "レンズの歪み", "the part": "部品の写真", "a photo of the master": "見本の写真",
         "blunter": "鈍い", "sharper": "鋭い", "blunter in places and sharper in others": "所により鈍く、所により鋭い"}
#: what is said while measuring -> the same in Japanese; a test looks that no sentence is missing
JA = {
    "no closed edge was found near the given circle":
        "指定した円の近くに、閉じた縁が見つからない",
    "only a part of the circle has an edge":
        "円の一部にしか縁がない",
    "the rim is not clear: no circle has an edge all the way round (best %.0f %%)":
        "外の縁がはっきりしない。一周つながった縁がない(一番よくて {0} %)",
    "the rim is not clear: more than one circle fits (a shadow, a pattern in the background)":
        "外の縁がはっきりしない。合う円が 2 つ以上ある(影、背景の模様)",
    "no circle of this size was found near the given place":
        "指定した場所の近くに、この大きさの円がない",
    "the edge near the given circle is no circle":
        "指定した円の近くの縁が、円の形でない",
    "only %.0f %% of the circle has an edge":
        "円の {0} % にしか縁がない",
    "no straight edge was found near one end":
        "片方の端の近くに、まっすぐな縁がない",
    "a photo of at least 32 x 32 finite pixels is needed":
        "32 x 32 画素以上の写真が要る(無限大や非数は不可)",
    "give a master or a scale, not both: the master is the scale":
        "見本と縮尺は、どちらか 1 つだけ渡す。見本があれば縮尺は要らない",
    "edge_tol, height_tol, distance, lens and anchor belong to a comparison with a master":
        "edge_tol、height_tol、distance、lens、anchor は、見本と比べる時だけ使える",
    "board: %d corners fit a plane within %.3f px, distortion %.2f %%":
        "格子板: 角 {0} 個が平面に {1} px 以内で合う。ゆがみ {2} %",
    "the board does not fit a plane (%.2f px): the lens bends the picture, so it must be calibrated first":
        "格子板が平面に合わない({0} px)。レンズで絵が曲がっているので、先に校正する",
    "scale %.6f mm/px from the known circle":
        "寸法の分かっている円から、1 画素 = {0} mm",
    "the known diameter is taken as exact: u_diameter was not given":
        "円の直径は誤差なしとした(u_diameter が渡されていない)",
    "mm_per_px must be above 0":
        "mm_per_px は 0 より大きい数にする",
    "how sure mm_per_px is was not given: add u, its standard uncertainty (0 only when it is exact)":
        "mm_per_px がどれだけ確かかが渡されていない。その標準不確かさ u を足す(誤差がない時だけ 0)",
    "the scale is not known: give mm_per_px, a circle of known diameter, or a board":
        "縮尺が分からない。mm_per_px か、直径の分かっている円か、格子板を渡す",
    "%s: there is no such file":
        "{0}: このファイルがない",
    "%s cannot be read as a photo":
        "{0} を写真として読めない",
    "a list of items is needed, each with a name":
        "名前(name)の付いた項目の列が要る",
    "item %s: the word %s is not known (known: %s)":
        "項目 {0}: 知らない名前 {1} がある(使える名前: {2})",
    "item %s: an item needs one of circle, across, between":
        "項目 {0}: circle、across、between のどれか 1 つが要る",
    "item %s: nominal and tol go together":
        "項目 {0}: nominal と tol は両方書く",
    "item %s: %s has to be %s":
        "項目 {0}: {1} は{2}で書く",
    "%d numbers":
        "数 {0} 個",
    "a number":
        "数",
    "item %s: %s is too small (%s)":
        "項目 {0}: {1} が小さすぎる({2})",
    "item %s: no size fits all of its tolerances (at least %g and at most %g): check nominal, tol, min and max":
        "項目 {0}: 全部の公差に合う寸法がない({1} 以上で {2} 以下)。nominal、tol、min、max を確かめる",
    "item %s: between needs the names of two circles of the list":
        "項目 {0}: between には、同じ列にある circle の項目の名前を 2 つ書く",
    "lens is the distortion at the corner in %%, 0 to 20, got %r":
        "lens は写真の隅の歪み(%)で、0 から 20(渡された値: {0})",
    "item %s: the master (%g) and the size wanted (%g) differ by more than 10 %%: check the numbers and the unit":
        "項目 {0}: 見本の寸法 {1} と、ほしい寸法 {2} が 10 % より大きく違う。数と単位を確かめる",
    "%d photos of the master were given, but only %d are different: the same photo counts once":
        "見本の写真は {0} 枚渡されたが、違う写真は {1} 枚。同じ写真は 1 枚と数えた",
    "the sizes of the master do not fit together: mm per px is %s; check master of %s":
        "見本の寸法どうしが合わない。1 画素の mm: {0}。master を確かめる項目: {1}",
    "mm per px at %s is not that of the other items: a wide chamfer, or a slip in master":
        "{0} の 1 画素の mm が、ほかの項目と合わない。面取りが広いか、master の書き間違い",
    "photo %d of the master reads %.2f px differently from the others: another part, or dirt":
        "見本の {0} 枚目だけ、読みが {1} px 違う。別の部品か、ごみ",
    "the part does not lie where the master lay (%.0f px, %.1f degrees away): put it in the same place":
        "部品が見本と同じ場所にない({0} px、{1} 度の違い)。見本と同じ場所に置いて撮り直す",
    "a piece of the edge is not where it should be (%.1f px off, %d pieces without an edge): dirt or a chip, wipe it and take the photo again":
        "縁の一部が、あるはずの所にない(外れ {0} px、縁のない所 {1} か所)。ごみか欠け。拭いて撮り直す",
    "%s is not text: save it as UTF-8":
        "{0} は文字のファイルでない。UTF-8 で保存する",
    "%s is not valid JSON at line %d, column %d: look for a missing comma, quote or bracket":
        "{0} の {1} 行 {2} 文字目で JSON の書き方が違う。カンマ、引用符、かっこの抜けを確かめる",
    "an item needs circle, across or between":
        "測る項目には circle、across、between のどれかが要る",
    "%s was not measured":
        "{0} が測れていない",
    "no board: a tilt of %.1f degrees is allowed for":
        "格子板なし: {0} 度までの傾きを見込んだ",
    "the bend of the lens is not known: give lens (largest distortion in %, from the data sheet), or use a board":
        "レンズの曲がりが分からない。lens(仕様書の最大のゆがみ %)を渡すか、格子板を使う",
    "the edge is blurred over %.0f px: focus, and take it again":
        "縁が {0} px の幅でぼけている。ピントを合わせて撮り直す",
    "every circle is oval (%.1f %%): the camera is tilted; put a board in the plane of the part":
        "どの円も {0} % つぶれている。カメラが傾いている。部品と同じ面に格子板を置く",
    "the two edges are not parallel (%.1f degrees)":
        "2 つの縁が平行でない({0} 度)",
    "an estimate only: without a master the light and the chamfer of the edge are part of the size":
        "目安だけ。見本がないと、光と面取りの分が寸法に混じる",
    "no tolerance was given":
        "公差が渡されていない",
    "a limit lies inside of value +- U (U = %.4f %s, mostly from the %s)":
        "公差の境が 値 ± U の中にある(U = {0} {1}、一番大きい元は{2})",
    "the tolerance is narrower than the measurement (U = %.4f %s, mostly from the %s)":
        "公差が測定の確かさより狭い(U = {0} {1}、一番大きい元は{2})",
    "all of value +- U lies outside of the tolerance":
        "値 ± U がすべて公差の外",
    "the part was not found where the master lay: %s":
        "見本のあった場所に部品が見つからない: {0}",
    "no photo of the master was given":
        "見本の写真が渡されていない",
    "edge_tol is a tolerance in mm, 0 or more, got %r":
        "edge_tol は 0 以上の mm にする(渡された値: {0})",
    "anchor needs at least 4 round marks (x, y, radius) on the fixture: fewer do not show a tilt":
        "anchor には治具の丸い目印(x, y, 半径)が 4 つ以上要る。少ないと傾きが分からない",
    "every item needs a name of its own":
        "測る項目には、それぞれ別の名前が要る",
    "the photos of master and part must have one size, got %s and %s":
        "見本と部品の写真は同じ画素数にする({0} と {1})",
    "%s does not look like the first photo of the master (correlation %.2f)":
        "{0}が見本の 1 枚目と似ていない(相関 {1})",
    "%d photos of the master: U falls quickly up to about 5, each with the master placed again":
        "見本の写真が {0} 枚。置き直して 5 枚まで増やすと、U が大きく下がる",
    "height_tol and distance go together: the thickness counts as size x height_tol / distance (camera to part)":
        "height_tol と distance は両方渡す。厚みの違いは 寸法 × height_tol ÷ distance(カメラから部品まで)で効く",
    "height_tol has to be 0 or more and smaller than distance, both in mm, got %r and %r":
        "height_tol は 0 以上で distance より小さい mm にする(渡された値: {0} と {1})",
    "the size of the master was not given for this item (master, and its standard uncertainty u_master)":
        "この項目の見本の寸法が渡されていない(master と、その標準不確かさ u_master)",
    "in a photo of the master: %s":
        "見本の写真で: {0}",
    "whether the camera stayed where it was could not be told from the photos":
        "カメラが動いていないかを、写真から確かめられない",
    "one photo of the master does not show how much a reading scatters: place it again for each photo, at least 5":
        "見本 1 枚では、読みのばらつきが分からない。置き直して 5 枚以上撮る",
    "the edge does not look like that of the master (%.1f %% of the step, allowed %.1f): other light, focus, finish or chamfer. Take master and part under the same light, or give the tolerance of the chamfer (edge_tol)":
        "縁の見え方が見本と違う(照明・ピント・仕上げ・面取り。違い {0} %、限り {1} %)。見本と部品を同じ照明で撮り直す。面取りの公差があれば --edge-tol で渡す",
    "the edge is %s than that of the master: chamfer, focus or movement may be the cause. The size may be wrong by it, so U is larger (U = %.4f mm), too large for a verdict":
        "縁が見本より{0}。面取り・ピント・動きの可能性。その分だけ寸法が外れているかもしれないので U を広げた(U = {1} mm)。この幅では合否を決められない",
    "%s: the edge is %s than that of the master, U was made larger for it. Chamfer, focus or movement may be the cause: look at the part":
        "{0}: 縁が見本より{1}ので U を広げた。面取り・ピント・動きの可能性。部品を見て確かめる",
    "without edge_tol a wider or narrower chamfer can give a wrong OK or NG: give its tolerance (--edge-tol 0.1)":
        "面取りの幅が見本と違うと、OK / NG を間違える事がある。図面の公差を --edge-tol 0.1 のように渡す",
    "%s: longer than 25 mm with a tolerance of 0.1 mm or less needs marks on the fixture (anchor)":
        "{0}: 25 mm より長く公差が ±0.1 mm 以下の寸法には、治具の目印(--anchor)が要る",
    "%s: the part seems to lean against the fixture, U was made larger for it: look whether something lies under the part":
        "{0}: 部品が治具に対して傾いているらしいので U を広げた。部品の下に何か挟まっていないかを見る",
    "how sure the size of the master is was not given: add u_master, the standard uncertainty from its certificate":
        "見本の寸法がどれだけ確かかが渡されていない。校正証明書の標準不確かさ u_master を足す",
    "the light is not that of the master (brightness beside the edge moved by %.0f %% of the step)":
        "明るさが見本と違う(縁の隣の明るさが、段差の {0} % 動いた)",
    "the focus is not that of the master (edge %.1f px wide, master %.1f px)":
        "ピントが見本と違う(縁の幅 {0} px、見本は {1} px)",
    "more oval than the master by %.1f %%: the part or the camera is tilted, or it is not round":
        "見本より {0} % つぶれている。部品かカメラが傾いているか、穴が丸くない",
    "no tolerance, so not part of the verdict: %s":
        "公差がないので、全体の判定に入れていない: {0}",
    "%s has to hold a list of items, each with a name":
        "{0} には、名前の付いた項目の列を書く",
    "say what to measure: --circle X,Y,R or --across X1,Y1,X2,Y2 or --items FILE":
        "測る所を渡す: --circle X,Y,R か --across X1,Y1,X2,Y2 か --items ファイル",
}


def say(text, lang: str = "ja") -> str:
    """A reason or a note in the language of the reader. A sentence that is not in the table stays as it is."""
    import re
    if lang != "ja":
        return str(text)
    for en, ja in JA.items():
        m = re.fullmatch("".join("%" if q == "%%" else "(.+?)" if re.fullmatch(r"%[\d.]*[a-z]", q) else re.escape(q) for q in re.split(r"(%%|%[\d.]*[dfgrs])", en)), str(text), re.S)
        if m:
            return ja.format(*(PARTS.get(g) or say(g) for g in m.groups()))
    return str(text)


def value_text(r: dict, c: dict, lang: str = "ja") -> str:
    """The size as it has to be shown: an estimate has three digits and no +-, for nobody knows how far off it is."""
    k = lang != "ja"
    if c["value"] is None:
        return "-"
    if r.get("estimate"):
        return ("目安 %s %s(どれだけ外れるかは分からない。見本が要る)", "about %s %s (how far off is not known: a master is needed)")[k] % (_three(c["value"]), r["unit"])
    return "%.4f %s" % (c["value"], r["unit"]) + (" ± %.4f" % c["U"] if c["U"] is not None else ("(U は不明)", " (U not known)")[k])


def _three(v) -> str:
    return "%.*f" % (max(0, 2 - int(np.floor(np.log10(max(abs(v), 1e-9))))), v)


def verdict_text(r: dict, verdict: str, lang: str = "ja") -> str:
    """The verdict as it has to be shown: without ``edge_tol`` and ``height_tol`` an OK or NG never stands alone."""
    k = lang != "ja"
    return WORDS[verdict][k] + (("(%s)", " (%s)")[k] % UNSEEN[r["unseen"]][k] if r.get("unseen") and verdict in ("OK", "NG") else "")


COLOURS = {"OK": (0.0, 0.62, 0.45), "NG": (0.90, 0.35, 0.0), "unknown": (0.94, 0.78, 0.1), "not judged": (0.55, 0.55, 0.55)}


def answer_picture(r: dict, lang: str = "en"):
    """The photo with the measured edge points, the sizes and the verdicts."""
    pic = np.repeat(np.clip(r["image"], 0, 1)[..., None], 3, 2)
    size = max(12, int(min(pic.shape[:2]) / 32))

    def points(p, colour):
        q = np.round(p).astype(int)
        for dy in (0, 1):
            for dx in (0, 1):
                pic[np.clip(q[:, 0] + dy, 0, pic.shape[0] - 1), np.clip(q[:, 1] + dx, 0, pic.shape[1] - 1)] = colour
    labels, busy = [], np.zeros(pic.shape[:2], bool)                  # busy: where a label would hide what was measured
    y, x = np.mgrid[:pic.shape[0], :pic.shape[1]]
    for name, c in r["items"].items():
        if c["value"] is None:
            continue
        colour = COLOURS[c["verdict"]]
        text = "%s  %s  %s" % (name, _three(c["value"]) if r.get("estimate") else "%.3f" % c["value"], WORDS[c["verdict"]][lang != "ja"])
        if "points" in c:
            points(c["points"], colour)
            busy |= np.hypot(y - c["centre"][0], x - c["centre"][1]) < c["r"] + 3
            labels.append((text, np.array([c["centre"][0] - c["r"] - size, c["centre"][1]])))
            continue
        ends = [q["points"].mean(0) for q in c["sides"]] if "sides" in c else [np.array(r["items"][k]["centre"]) for k in c["of"]]
        for q in c.get("sides", []):
            points(q["points"], colour)
            busy[tuple(np.clip(np.round(q["points"]).astype(int), 0, np.array(busy.shape) - 1).T)] = True
        points(np.linspace(*ends, int(np.hypot(*(ends[1] - ends[0])))), colour)
        labels.append((text, ends[0] * 0.7 + ends[1] * 0.3 if "sides" in c else ends[0] * 0.5 + ends[1] * 0.5 + (size, 0)))

    def ems(t):
        return 0.64 * sum(2 if ord(q) > 0x2e80 else 1 for q in t)
    most = (pic.shape[1] - 14) / 9                                     # so many ems fit at the smallest letters, 9 px
    for text, (y, x) in labels:
        while ems(text) > most and len(text) > 1:
            text = text[1:]                                           # a very long name loses its beginning, the verdict stays
        font = max(9, min(size, int((pic.shape[1] - 14) / ems(text))))
        half, tall = int(ems(text) * font / 2) + 6, size + 4
        ys, xs = np.mgrid[tall:max(pic.shape[0] - tall, tall + 1):4, half:max(pic.shape[1] - half, half + 1):8].reshape(2, -1)
        total = np.pad(np.cumsum(np.cumsum(busy, 0), 1), ((1, 0), (1, 0)))
        a, b, d, e = ys - tall, np.minimum(ys + tall, busy.shape[0]), xs - half, np.minimum(xs + half, busy.shape[1])
        hides = total[b, e] - total[a, e] - total[b, d] + total[a, d]
        k = int(np.lexsort((np.hypot(ys - y, xs - x), hides))[0])     # the nearest place that hides nothing; if there is none, the least
        y, x = int(ys[k]), int(xs[k])
        busy[y - tall:y + tall, x - half:x + half] = True
        pic = fs.annotate.text_box(pic, text, (x, y), font_size=font, anchor="cm", box_alpha=0.75)
    below = ("全体: ", "all: ")[lang != "ja"] + verdict_text(r, r["verdict"], lang)
    font = max(9, min(size, int((pic.shape[1] - 14) / ems(below))))
    strip = np.concatenate([pic, np.full((2 * size + 12, pic.shape[1], 3), 0.1)])
    return fs.annotate.text_box(strip, below, (8, pic.shape[0] + size + 6), font_size=font, anchor="lm", box_alpha=0.0)


def chart(r: dict):
    """One line for each item: the tolerance as a band, value +- U as a bar, all in units of the tolerance."""
    text_box = fs.annotate.text_box
    shown = [(n, c) for n, c in r["items"].items() if c["value"] is not None and c["U"] is not None and c["spec"]]
    pic = np.ones((60 + 46 * max(1, len(shown)), 900, 3))
    pic[30:-30, 400:701] = (0.86, 0.93, 0.98)
    for x in (400, 550, 700):
        pic[30:-30, x] = (0.4, 0.6, 0.8)
    if not shown:
        pic = text_box(pic, "no size with a known U and a tolerance", (450, 53), font_size=14, anchor="cm")
    for i, (n, c) in enumerate(shown):
        sp, y = c["spec"], 53 + 46 * i
        low = sp["nominal"] - sp["tol"] if "tol" in sp else sp.get("min", c["value"] - 2 * c["U"])
        high = sp["nominal"] + sp["tol"] if "tol" in sp else sp.get("max", c["value"] + 2 * c["U"])
        a, b, m = (int(np.clip(400 + 300 * (v - low) / max(high - low, 1e-12), 255, 845)) for v in (c["value"] - c["U"], c["value"] + c["U"], c["value"]))
        colour = COLOURS[c["verdict"]]
        pic[y - 4:y + 5, a:b + 1] = colour
        pic[y - 11:y + 12, m - 1:m + 2] = (0.1, 0.1, 0.1)
        pic = text_box(pic, "%s  %.3f +-%.3f" % (n, c["value"], c["U"]), (8, y), font_size=14, anchor="lm")
    return pic


def check_rows(r: dict, lang: str = "ja") -> list[dict]:
    """How far the photo of the part is from those of the master, with the limit above which nothing is judged."""
    k = lang != "ja"
    return [{("項目", "item")[k]: n, **{h: v for a, names in CHECKS.items() for h, v in ((names[k], "-" if a not in c["checks"] else round(float(c["checks"][a][0]), 3)),
             (("限り: ", "limit: ")[k] + names[k].split(" [")[0], "-" if a not in c["checks"] else round(float(c["checks"][a][1]), 3)))}} for n, c in r["items"].items() if c.get("checks") is not None]


def rows(r: dict, lang: str = "ja") -> list[dict]:
    """One row for each item, as a person reads it."""
    k, out = lang != "ja", []
    for n, c in r["items"].items():
        sp, most = c["spec"], _most(c["u_parts"]) if c.get("u_parts") else ""
        tol = "%g ± %g" % (sp["nominal"], sp["tol"]) if "tol" in sp else " .. ".join("%g" % sp[q] if q in sp else "" for q in ("min", "max")) if sp else "-"
        out.append({("項目", "item")[k]: n, ("値", "value")[k] + " [%s]" % r["unit"]: "-" if c["value"] is None else (("目安 ", "about ")[k] + _three(c["value"]) if r.get("estimate") else round(c["value"], 4)),
                    "U (95 %)": (("不明", "not known")[k] if c["value"] is not None else "-") if c["U"] is None else round(c["U"], 4), ("公差", "tolerance")[k]: tol, ("判定", "verdict")[k]: verdict_text(r, c["verdict"], lang),
                    ("理由", "reason")[k]: say(c["reason"], lang),
                    ("U の一番大きい元", "largest part of U")[k]: "-" if c["U"] is None else most if k else PARTS.get(most, most)})
    return out


def write(r: dict, folder, lang: str = "ja") -> dict:
    """report.html (one file), report.xlsx, table.csv, result.json, answer.png and chart.png. Nothing is touched when one cannot be written."""
    import base64
    import csv
    import html
    import json
    folder, k = Path(folder), lang != "ja"
    folder.mkdir(parents=True, exist_ok=True)
    files = {n: folder / f for n, f in (("answer", "answer.png"), ("chart", "chart.png"), ("table", "table.csv"), ("json", "result.json"), ("html", "report.html"), ("xlsx", "report.xlsx"))}
    from fullseye.practical.count import writable
    writable(folder, [p.name for p in files.values()])
    answer, bars, table, checks = answer_picture(r, lang), chart(r), rows(r, lang), check_rows(r, lang)
    fs.imgio.save(str(files["answer"]), answer)
    fs.imgio.save(str(files["chart"]), bars)
    with open(files["table"], "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(table[0]))
        w.writeheader()
        w.writerows(table)
    files["json"].write_text(json.dumps(plain(r, lang), ensure_ascii=False, indent=1), "utf-8")
    whole = verdict_text(r, r["verdict"], lang)
    facts = [{("条件", "condition")[k]: a, "": b} for a, b in (
        (("見本の写真", "photos of the master")[k], r.get("masters", 0)), (("面取りの公差 [mm]", "tolerance of the chamfer [mm]")[k], ("渡されていない", "not given")[k] if r.get("edge_tol") is None else r["edge_tol"]),
        (("厚みの公差 [mm] / カメラまでの距離 [mm]", "tolerance of the thickness [mm] / distance to the camera [mm]")[k], ("渡されていない", "not given")[k] if r.get("height_tol") is None else "%g / %g" % (r["height_tol"], r["distance"])),
        (("1 画素の mm", "mm per px")[k], "%.3g" % r["scale"]["mm_per_px"] if r.get("scale") else "-"),
        (("写っている広さ [mm]", "the photo shows [mm]")[k], "%.3g x %.3g" % tuple(r["scale"]["shows"]) if r.get("scale") else "-"),
        (("レンズの隅の歪み [%]", "distortion at the corner [%]")[k], ("渡されていない(%g と見込んだ)", "not given (%g allowed for)")[k] % LENS if r.get("lens") is None else "%g" % r["lens"]),
        (("治具の目印", "marks on the fixture")[k], ("あり", "yes")[k] if r.get("anchor") else ("なし", "none")[k]))] + [{("条件", "condition")[k]: ("注意", "note")[k], "": say(n, lang)} for n in r["notes"]]

    def cells(data):
        return "<table><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % html.escape(n) for n in data[0]), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(x)) for x in d.values()) for d in data))
    pictures = "".join("<img alt='%s' src='data:image/png;base64,%s'>" % (n, base64.b64encode(files[n].read_bytes()).decode()) for n in ("chart", "answer"))
    title = ("寸法を測って合否", "Measure and judge")[k]
    files["html"].write_text("<!doctype html><html lang='%s'><meta charset='utf-8'><title>%s</title><style>body{font:15px/1.6 'Yu Gothic UI',sans-serif;max-width:1000px;margin:2em auto;"
                             "padding:0 1em}img{max-width:100%%}table{border-collapse:collapse;margin:.6em 0}td,th{border-bottom:1px solid #ccc;padding:.2em .8em;text-align:left}</style>"
                             "<h1>%s: %s</h1>%s<p>%s</p>%s%s%s</html>" % (("ja", "en")[k], title, title, html.escape(whole), cells(table), (
                                 "帯は公差、棒は 値 ± U。棒がすべて帯の中なら OK、すべて外なら NG", "band = tolerance, bar = value ± U; OK when all of the bar lies in the band, NG when all of it lies outside")[k], pictures, "<h2>%s</h2>%s" % (("見本の写真との違い(限りを超えると判定しない。鈍さ・鋭さは U を広げる)", "Difference from the photos of the master (above the limit nothing is judged; for a blunter or sharper edge U is larger)")[k], cells(checks)) if checks else "", cells(facts)), "utf-8")
    try:
        from fullseye.xlsxio import save_xlsx_report
        save_xlsx_report([(("結果", "result")[k], table, "table"), (("線図", "chart")[k], bars, "color"), (("絵", "picture")[k], answer, "color"), (("条件", "conditions")[k], facts, "table")] + ([(("見本との違い", "difference")[k], checks, "table")] if checks else []),
                         str(files["xlsx"]), title="%s: %s" % (title, whole), max_rows=10 ** 6)
    except ImportError:
        files.pop("xlsx")
    return {n: str(p) for n, p in files.items()}


def plain(r: dict, lang: str = "en") -> dict:
    """The answer as plain numbers and words (JSON): for files and for the MCP tool."""
    def number(v):
        return None if v is None or not np.isfinite(v) else round(float(v), 6)
    return {"verdict": r["verdict"], "verdict_text": verdict_text(r, r["verdict"], lang), "unit": r["unit"], "masters": r.get("masters", 0), "edge_tol": r.get("edge_tol"), "height_tol": r.get("height_tol"), "distance": r.get("distance"),
            "anchor": bool(r.get("anchor")), "lens": r.get("lens"), "scale": None if not r.get("scale") else {"mm_per_px": number(r["scale"]["mm_per_px"]), "shows": [number(q) for q in r["scale"]["shows"]]}, "notes": [say(n, lang) for n in r["notes"]], "estimate": bool(r.get("estimate")),
            "items": [{"name": n, "value": float(_three(c["value"])) if r.get("estimate") and c["value"] is not None else number(c["value"]), "U": number(c["U"]),
                       "value_text": value_text(r, c, lang), "u_reason": "" if c["U"] is not None else ("見本がないので、どれだけ外れるかは分からない", "how far off it is is not known without a master")[lang != "ja"] if r.get("estimate") and c["value"] is not None else say(c["reason"], lang),
                       "tolerance": c["spec"], "verdict": c["verdict"], "verdict_text": verdict_text(r, c["verdict"], lang),
                       "reason": say(c["reason"], lang), "u_parts": {} if c["U"] is None else {a: number(b) for a, b in c["u_parts"].items()},
                       "checks": {a: {"value": number(v), "limit": number(m), "unit": CHECKS[a][1].split("[")[1][:-1]} for a, (v, m) in (c.get("checks") or {}).items()}} for n, c in r["items"].items()]}


# ---- the sample, and the command ----

def sample() -> tuple:
    """Drawn: (part, photos of the master, items). In the part hole A is 0.10 mm too large (true 8.10), hole B is right (5.00); 0.1 mm per px."""
    def draw(seed, a=80.0, b=50.0):
        rng, n, im = np.random.default_rng(seed), 4, np.zeros((360, 520))
        dx, dy = rng.uniform(-6, 6, 2) if seed else (0.0, 0.0)
        y, x = np.mgrid[:360, :520].astype(float)
        for sy in (np.arange(n) + 0.5) / n - 0.5:
            for sx in (np.arange(n) + 0.5) / n - 0.5:
                u, v = x + sx - 260 - dx, y + sy - 180 - dy
                val = np.where((np.abs(u) < 220) & (np.abs(v) < 140), 0.7, 0.15)
                for cx, d in ((-110, a), (110, b)):
                    q = np.hypot(u - cx, v)
                    val[q < d / 2] = 0.15
                    ring = (q >= d / 2) & (q < d / 2 + 2)              # a chamfer of 0.2 mm, lit from the lower right
                    val[ring] = 0.7 * (0.6 + 0.5 * (0.87 * (u[ring] - cx) + 0.5 * v[ring]) / q[ring])
                im += val / n ** 2
        return np.clip(fs.apply(im, "gaussian", a=0.7 / 2.7) + rng.normal(0, 0.004, im.shape), 0, 1)
    items = [{"name": "A", "circle": [150, 180, 42], "master": 8.0, "u_master": 0.001, "nominal": 8.0, "tol": 0.05},
             {"name": "B", "circle": [370, 180, 27], "master": 5.0, "u_master": 0.001, "nominal": 5.0, "tol": 0.05}]
    return draw(9, a=81.0), [draw(i) for i in range(5)], items


def read_items(path) -> list[dict]:
    """The list of items from a JSON file as Windows writes it, too: UTF-8 with or without a mark, UTF-16, or Shift-JIS."""
    import json
    if not Path(path).is_file():
        raise ValueError("%s: there is no such file" % path)
    data, text = Path(path).read_bytes(), None
    for code in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp932"):
        try:
            text = data.decode(code)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("%s is not text: save it as UTF-8" % path)
    try:
        items = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError("%s is not valid JSON at line %d, column %d: look for a missing comma, quote or bracket" % (path, e.lineno, e.colno)) from e
    if not isinstance(items, list) or not all(isinstance(i, dict) and "name" in i for i in items):
        raise ValueError("%s has to hold a list of items, each with a name" % path)
    return items


def main(argv=None) -> int:
    import argparse
    import json
    import sys

    def numbers(count):
        def read(text):
            v = [float(q) for q in text.split(",")]
            if len(v) != count:
                raise argparse.ArgumentTypeError("%d numbers with commas are needed, got %r" % (count, text))
            return v
        return read
    p = argparse.ArgumentParser(prog="fullseye size", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo", nargs="?", help="the part; left out: a drawn sample with a known answer")
    p.add_argument("--master", nargs="+", metavar="PHOTO", help="photos of the master, at least 5, laid down again each time")
    p.add_argument("--items", help="a JSON file: the list of items as above; or one item with the options below")
    p.add_argument("--circle", type=numbers(3), metavar="X,Y,R")
    p.add_argument("--across", type=numbers(4), metavar="X1,Y1,X2,Y2")
    for name, text in (("master-size", "certified size of the master, mm"), ("u-master", "its standard uncertainty, mm"), ("nominal", "size wanted, mm"), ("tol", "tolerance +-, mm"),
                       ("edge-tol", "how much the chamfer or rounding of the edges may differ between part and master, mm"),
                       ("height-tol", "how much the thickness may differ between part and master, mm; needs --distance"), ("distance", "from the camera to the part, mm"), ("lens", "distortion of the lens at the corner of the photo, %%; 3 is allowed for when it is not given")):
        p.add_argument("--" + name, type=float, help=text)
    p.add_argument("--anchor", nargs="+", type=numbers(3), metavar="X,Y,R", help="4 or more round marks on the fixture, in the plane of the part")
    p.add_argument("--mm-per-px", type=float, help="without a master: an estimate only")
    p.add_argument("--out", default="size_out")
    p.add_argument("--lang", choices=("ja", "en"), default="ja")
    a = p.parse_args(argv)
    k = a.lang != "ja"
    try:
        scale, masters = None, a.master
        if a.photo is None:
            photo, masters, items = sample()
        else:
            photo = a.photo
            if a.items:
                items = read_items(a.items)
            elif a.circle or a.across:
                items = [{"name": "size", **({"circle": a.circle} if a.circle else {"across": a.across}),
                          **{n: v for n, v in (("master", a.master_size), ("u_master", a.u_master), ("nominal", a.nominal), ("tol", a.tol)) if v is not None}}]
            else:
                raise ValueError("say what to measure: --circle X,Y,R or --across X1,Y1,X2,Y2 or --items FILE")
            if not masters:
                scale = {"mm_per_px": a.mm_per_px} if a.mm_per_px else None
        r = run(photo, items, scale, masters, a.edge_tol, a.anchor, a.height_tol, a.distance, a.lens)
    except (ValueError, OSError) as e:
        print("size: %s" % say(e, a.lang), file=sys.stderr)
        return 2
    if r.get("scale"):
        print(("1 画素 = 約 %.3g mm、写っている広さ = 約 %.3g x %.3g mm(実物と違えば、単位か master の書き間違い)", "1 px = about %.3g mm, the photo shows about %.3g x %.3g mm (if that is wrong, so are the unit or master)")[k]
              % (r["scale"]["mm_per_px"], *r["scale"]["shows"]))
    print(("判定: ", "verdict: ")[k] + verdict_text(r, r["verdict"], a.lang))
    for n, c in r["items"].items():
        print("  %s  %s  %s%s" % (n, value_text(r, c, a.lang), verdict_text(r, c["verdict"], a.lang),
                                 "  " + say(c["reason"], a.lang) if c["reason"] else ""))
    for n in r["notes"]:
        print(("注意: ", "note: ")[k] + say(n, a.lang))
    sys.stdout.flush()
    try:
        print(("報告書: ", "report: ")[k] + write(r, a.out, a.lang)["html"])
    except OSError as e:
        print(("size: 報告書は書けませんでした。答えは上のとおりです。%s", "size: the report was not written, the answer above holds. %s")[k] % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
