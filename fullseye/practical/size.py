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
otherwise unknown, with the reason. When the light, the focus or the roundness is not that of the master, nothing is judged.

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
from fullseye.judge import judge

EDGE = 0.05        # px, half width: what is left of the bias of one edge on a sharp photo (table in docs/practical/size.md)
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
            return _circle_once(image, x, y, r)
    raise ValueError("the edge near the given circle is no circle")


def _circle_once(image, x, y, r, strict=True, p=None):
    """Centre and radius from the edge points; the points far from the circle (dirt, a glint) are left out."""
    if p is None:
        got, _ = _edges(image, "circle", (y, x, r), max(4.0, 0.35 * r))
        p = np.asarray(got["edge_points"], float).reshape(-1, 2)
        if got["params"] is None or len(p) < 8:
            raise ValueError("no closed edge was found near the given circle")
    for _ in range(3):
        fit = fs.ledger.fit_circle_geometric(p)
        d = np.hypot(p[:, 0] - fit["cy"], p[:, 1] - fit["cx"]) - fit["r"]
        keep = np.abs(d - np.median(d)) < max(0.3, 4 * 1.4826 * np.median(np.abs(d - np.median(d))))
        if keep.all() or keep.sum() < 8:
            break
        p = p[keep]
    a = np.arctan2(p[:, 0] - fit["cy"], p[:, 1] - fit["cx"])
    seen = len(np.unique(np.floor((a + np.pi) / (2 * np.pi) * 24).astype(int) % 24)) / 24
    if strict and seen < 0.75:
        raise ValueError("only %.0f %% of the circle has an edge" % (100 * seen))
    normals = np.stack([np.sin(a), np.cos(a)], 1)
    width, *levels = _profile(image, p, normals, half=min(8.0, 0.8 * fit["r"]))
    bend = min(((width / 2.563) ** 2 + 1.0) / (2 * fit["r"]), 0.2 * fit["r"])       # sigma^2 / 2r, sigma = blur of the photo and of the op
    return {"points": p + bend * normals, "centre": (float(fit["cy"]), float(fit["cx"])), "r": float(fit["r"] + bend), "rms": float(np.std(d)),
            "normals": normals, "width": width, "levels": levels, "n": max(3.0, 2 * np.pi * fit["r"] * seen / CORR), "bend": float(bend),
            "ways": _ways(image, p, normals, fit["r"]) if strict else None}


def _line(image, at, along, length, reach):
    """A straight edge through ``at`` in the direction ``along``: a point, the direction, and the scatter."""
    a, b = at - along * length / 2, at + along * length / 2
    got, _ = _edges(image, "line", (*a, *b), reach)
    p = np.asarray(got["edge_points"], float).reshape(-1, 2)
    if got["params"] is None or len(p) < 6:
        raise ValueError("no straight edge was found near one end")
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
    width, *levels = _profile(image, p, np.repeat(normal[None], len(p), 0))
    return {"points": p, "rms": float(np.std(d)), "n": max(3.0, length / CORR), "width": width, "levels": levels,
            "ways": _ways(image, p, np.repeat(normal[None], len(p), 0))}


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
    a = np.asarray(fs.imgio.load(str(source)) if isinstance(source, (str, Path)) else source)
    a = a / float(np.iinfo(a.dtype).max) if a.dtype.kind in "iu" else np.asarray(a, float)
    a = a[..., :3].mean(-1) if a.ndim == 3 else a
    if a.ndim != 2 or min(a.shape) < 32 or not np.isfinite(a).all():
        raise ValueError("a photo of at least 32 x 32 finite pixels is needed")
    return a


def run(source, items, scale=None, master=None) -> dict:
    """Measure ``items``; judge them against ``master``. See the head of this module for the forms of ``items``, ``scale`` and ``master``."""
    if master is not None:
        if scale is not None:
            raise ValueError("give a master or a scale, not both: the master is the scale")
        return _against(source, items, [master] if isinstance(master, (str, Path)) or getattr(master, "ndim", 0) else list(master))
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
        H, u_scale = np.diag([k, k, 1.0]), float(scale.get("u", 0.0)) / k
        if "u" not in scale:
            blocked = "how sure mm_per_px is was not given: add u, its standard uncertainty (0 only when it is exact)"
    else:
        blocked = "the scale is not known: give mm_per_px, a circle of known diameter, or a board"

    def world(points):                                                # (row, col) in px -> (x, y) in mm
        q = np.asarray(points, float)[:, ::-1]
        return _apply(H, straight(q, lens) if plane else q)
    unit, out, circles = "mm" if plane or "circle" in scale or "mm_per_px" in scale else "px", {}, {}
    for it in items:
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
            c["U"] = 2 * float(np.sqrt(sum(u ** 2 for u in c["u_parts"].values())))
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
    return {"items": out, "verdict": "unknown", "unit": unit, "notes": notes, "H": H, "image": image}


def _limits(c, unit="mm") -> None:
    """OK when all of value - U .. value + U is inside of the tolerance, NG when all of it is outside, otherwise unknown."""
    sp = c["spec"]
    if not sp:
        c["verdict"], c["reason"] = "not judged", "no tolerance was given"
        return
    low, high = (judge({"v": c["value"] + k * c["U"]}, {"v": sp}) for k in (-1, 1))
    room, most = 2 * sp["tol"] if "tol" in sp else sp.get("max", np.inf) - sp.get("min", -np.inf), max(c["u_parts"], key=c["u_parts"].get)
    c["verdict"], c["reason"] = "unknown", "a limit lies inside of value +- U (U = %.4f %s, mostly from the %s)" % (c["U"], unit, most)
    if 2 * c["U"] > room:                                             # both ends can lie outside on opposite sides: that is no NG
        c["reason"] = "the tolerance is narrower than the measurement (U = %.4f %s, mostly from the %s)" % (c["U"], unit, most)
    elif low.status == high.status == "ok":
        c["verdict"], c["reason"] = "OK", ""
    elif low.status == high.status == "ng":
        c["verdict"], c["reason"] = "NG", judge({"v": c["value"]}, {"v": sp}).detail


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


def _against(source, items, masters) -> dict:
    """The size of the master plus what the part differs from it: what light, chamfer and blur do to an edge is in both, and cancels."""
    if not masters:
        raise ValueError("no photo of the master was given")
    first, part = _read(masters[0]), _read(source)
    seen, places, notes, planes = [], [], [], []
    spots = {it["name"]: it["circle"][:2] for it in items if "circle" in it}
    for a in [first] + [_read(m) for m in masters[1:]] + [part]:
        if a.shape != first.shape:
            raise ValueError("the photos of master and part must have one size, got %s and %s" % (first.shape, a.shape))
        w, alike, plane = (np.eye(2, 3), 1.0, np.eye(3)) if a is first else _follow(first, a)
        planes.append(plane)
        if alike < 0.6:
            raise ValueError("%s does not look like the first photo of the master (correlation %.2f)" % ("the part" if a is part else "a photo of the master", alike))
        middle = np.array(first.shape[::-1]) / 2
        places.append(w[:, :2] @ middle + w[:, 2] - middle)
        seen.append(_alone(a, _moved(items, w), PX)["items"])
    now, before, n, out = seen[-1], seen[:-1], len(masters), {}
    if 1 < n < 5:
        notes.append("%d photos of the master: U falls quickly up to about 5, each with the master placed again" % n)
    spread = np.ptp(np.array(places[:-1]), axis=0)
    if np.any(np.abs(places[-1] - np.mean(places[:-1], 0)) > np.maximum(2 * spread, 0.05 * max(first.shape))):
        notes.append("the part lies farther away than the master ever did: place the master there, too")
    # A camera that came nearer or tilted looks like a larger part. The largest change at any item counts for all of them: at one item a
    # tilt can hide behind a part that is smaller by the same amount.
    grown = np.array([[_stretch(it, h, spots) for it in items if "between" not in it or set(it["between"]) <= set(spots)] for h in planes])
    moved = float(np.abs(grown[-1] - grown[:-1].mean(0)).max()) if grown.size else np.nan
    for it in items:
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
            c["reason"] = "in a photo of the master: " + next(q["reason"] for q in old if q["value"] is None)
            continue
        size, m = float(it["master"]), np.array([q["value"] for q in old])
        k = size / m.mean()                                            # mm per px, wrong by the edge bias at most, and only used on the difference
        c["value"], c["per_px"] = size + k * (c["px"] - m.mean()), k
        mine, theirs = _sight(c), [_sight(q) for q in old]
        other = 0.0
        if mine:
            ways = np.abs(mine["ways"] - np.mean([q["ways"] for q in theirs], 0))
            other = float(ways.reshape(-1, len(ways) // len(c.get("sides", [0]))).max(1).sum()) * (1 if "sides" in c else 2)
        view = moved * size
        if not np.isfinite(view):
            c["reason"] = "whether the camera stayed where it was could not be told from the photos"
            continue
        half = fs.ledger.gum_standard_uncertainty({"halfwidth": [abs(c["value"] - size) * 2 / m.mean(), other * k, view], "distribution": ["rectangular"] * 3})["u"]
        scatter = float(m.std(ddof=1)) * k * np.sqrt(1 + 1 / n) if n > 1 else 0.0       # one reading of the part, n of the master
        c["u_parts"] = {"repetition": scatter, "master": float(it.get("u_master", 0.0)), "scale": float(half[0]), "sight": float(half[1]), "view": float(half[2])}
        if n < 2:
            c["reason"] = "one photo of the master does not show how much a reading scatters: place it again for each photo, at least 5"
            continue
        parts = list(c["u_parts"].values())
        c["U"] = float(np.ravel(fs.ledger.gum_expanded({"u": parts, "sensitivity": [1.0] * 5, "dof": [n - 1] + [np.inf] * 4})["expanded"])[0]) if sum(parts) else 0.0
        if "u_master" not in it:
            c["reason"] = "how sure the size of the master is was not given: add u_master, the standard uncertainty from its certificate"
            continue
        if mine:                                                       # was the photo taken as those of the master?
            level, width = np.mean([q["levels"] for q in theirs], 0), float(np.mean([q["width"] for q in theirs]))
            step = np.abs(np.diff(level.reshape(-1, 2), axis=1)).min()
            # what the photos of the master differ among themselves is allowed, three times
            usual = 3 * np.max(np.std([q["levels"] for q in theirs], 0, ddof=1))
            if np.abs(mine["levels"] - level).max() > max(0.25 * step, usual):
                c["reason"] = "the light is not that of the master (brightness beside the edge moved by %.0f %% of the step)" % (100 * np.abs(mine["levels"] - level).max() / step)
                continue
            if abs(mine["width"] - width) > max(0.7, 0.3 * width, 3 * np.std([q["width"] for q in theirs], ddof=1)):
                c["reason"] = "the focus is not that of the master (edge %.1f px wide, master %.1f px)" % (mine["width"], width)
                continue
        if "oval_xy" in c:
            usual = np.array([q["oval_xy"] for q in old])
            turn = float(np.hypot(*(c["oval_xy"] - usual.mean(0))))
            if turn > max(OVAL, 4 * c["noise_oval"], 3 * float(np.hypot(*usual.std(0, ddof=1)))):
                c["reason"] = "more oval than the master by %.1f %%: the part or the camera is tilted, or it is not round" % (100 * turn)
                continue
        _limits(c)
    verdicts = [c["verdict"] for c in out.values()]
    whole = "NG" if "NG" in verdicts else "unknown" if "unknown" in verdicts else "OK" if "OK" in verdicts else "not judged"
    left_out = [k for k, c in out.items() if c["verdict"] == "not judged"]
    if left_out and whole != "not judged":
        notes.append("no tolerance, so not part of the verdict: " + ", ".join(left_out))
    return {"items": out, "verdict": whole, "unit": "mm", "notes": notes, "image": part}


COLOURS = {"OK": (0.0, 0.62, 0.45), "NG": (0.90, 0.35, 0.0), "unknown": (0.94, 0.78, 0.1), "not judged": (0.55, 0.55, 0.55)}


def answer_picture(r: dict, zoom: int = 1):
    """The photo with the measured edge points, the sizes and the verdicts."""
    pic = np.repeat(np.clip(r["image"], 0, 1)[..., None], 3, 2)
    size = max(12, int(min(pic.shape[:2]) / 32))

    def points(p, colour):
        q = np.round(p).astype(int)
        for dy in (0, 1):
            for dx in (0, 1):
                pic[np.clip(q[:, 0] + dy, 0, pic.shape[0] - 1), np.clip(q[:, 1] + dx, 0, pic.shape[1] - 1)] = colour
    labels = []
    for name, c in r["items"].items():
        if c["value"] is None:
            continue
        colour, text = COLOURS[c["verdict"]], "%s  %.3f +-%.3f %s  %s" % (name, c["value"], c["U"] or np.nan, r["unit"], c["verdict"])
        if "sides" in c:
            ends = [s["points"].mean(0) for s in c["sides"]]
            for s in c["sides"]:
                points(s["points"], colour)
            points(np.linspace(*ends, int(np.hypot(*(ends[1] - ends[0])))), colour)
            labels.append((text, ends[0] * 0.7 + ends[1] * 0.3, colour))
        elif "points" in c:
            points(c["points"], colour)
            labels.append((text, np.array([c["centre"][0] - c["r"] - size, c["centre"][1]]), colour))
        else:
            ends = [np.array(r["items"][k]["centre"]) for k in c["of"]]
            points(np.linspace(*ends, int(np.hypot(*(ends[1] - ends[0])))), colour)
            labels.append((text, ends[0] * 0.5 + ends[1] * 0.5 + (size, 0), colour))
    for text, (y, x), _ in labels:
        half = 0.32 * size * len(text) + 6
        x, y = min(max(x, half), pic.shape[1] - half), min(max(y, size + 4), pic.shape[0] - size - 4)
        pic = fs.annotate.text_box(pic, text, (x, y), font_size=size, anchor="cm", box_alpha=0.75)
    return pic
