# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""All rays and numbers of one state of a lens: :func:`compute`. The model asks for it after every change. No Qt."""
from __future__ import annotations

import math

import numpy as np

import fullseye_view_lens_trace as tracing

INF = float("inf")
NAN = float("nan")


class Result:
    """Made by :func:`compute`, never changed afterwards.

    ``rays``: a ``Rays`` with the index (wave * fields + field) * each + k; the first ``fan`` of each block are the rays in the drawing.
    ``dev_y`` (wave, field, k) and ``dev_x``: tangential and sagittal aberration; ``spot_x``, ``spot_y``: the spots; all relative to the chief ray of the main
    wavelength (in both directions), in mm, or in arcmin when the light leaves for infinity (``goal`` is inf). ``rms``: per field, about the centre of the spot.
    ``semi``: free radius of every surface; ``reasons``: {(reason, surface): count}; ``trouble``: why there are no rays.
    """


def _hexapolar(rings):
    points = [(0.0, 0.0)] + [(r / rings * math.cos(2 * math.pi * j / (6 * r)), r / rings * math.sin(2 * math.pi * j / (6 * r)))
                             for r in range(1, rings + 1) for j in range(6 * r)]
    return np.array(points).T


def sag(surface, y):
    """Height of the surface over the plane of its vertex, in the direction of z."""
    import raytrace as RT
    c = 0.0 if math.isinf(surface["R"]) else 1.0 / surface["R"]
    with np.errstate(invalid="ignore"):
        return RT._sag(np.asarray(y, float) ** 2, c, surface["k"], surface["asph"], RT._xtra(surface))


def _first_order(system, r):
    import raytrace as RT
    try:
        with np.errstate(all="ignore"):
            r.para = RT.paraxial_trace(system)
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        r.trouble = str(exc)
        r.para = dict.fromkeys(("efl", "bfl", "ffl", "pp_front", "pp_rear", "image_mm", "magnification", "ep_position", "ep_radius", "xp_position",
                                "xp_radius", "fno", "na_image"), NAN)
        r.para.update({k: {"y": [NAN] * len(system["surfaces"]), "u": [NAN] * len(system["surfaces"])} for k in ("marginal", "chief")})


def compute(system, fields, waves, primary, rays=21, rings=5, side="object", warm=None, draft=False):
    """Trace everything the window shows. *warm*: ``warm`` of the result before (a drag). *draft*: fewer points in spots and sagittal curves."""
    r = Result()
    r.system, r.fields, r.waves, r.primary, r.side, r.draft = system, list(fields), list(waves), primary, side, draft
    r.trouble, r.warm, r.rays, r.path = "", None, None, None
    surf = system["surfaces"]
    _first_order(system, r)
    image = system["image_mm"] if system["image_mm"] is not None else surf[-1]["t"] if surf[-1]["t"] is not None else r.para["image_mm"]
    r.auto_image = system["image_mm"] is None and surf[-1]["t"] is None
    z, sign, places, signs = 0.0, 1.0, [], []
    for s in surf:
        places.append(z)
        sign = -sign if s["mirror"] else sign
        signs.append(sign)
        z += sign * (s["t"] or 0.0)
    r.z, r.signs, r.end = np.array(places), signs, sign
    ap = surf[system["stop"]]["ap"]
    size = r.size = max(float(np.ptp(r.z)), 4.0 * ap, 1e-6)
    distant = math.isfinite(image) and abs(image) > 1e4 * size
    # A given distance is what it is. A focus that is found so far behind a small lens is light that leaves parallel.
    r.angular = bool(system.get("afocal")) or not math.isfinite(image) or distant and r.auto_image and abs(image) > 1e4
    r.distant = distant and not r.angular                        # counts as it is, but the drawing ends before it
    r.image_mm = INF if r.angular else image
    r.virtual = not r.angular and image < 0.0
    r.shown_mm = image if not r.angular and not r.distant and image >= 0.0 else 0.6 * size
    r.image_z = float(r.z[-1] + sign * (r.shown_mm if r.angular else image))
    r.end_z = float(r.z[-1] + sign * r.shown_mm)
    r.far = math.isinf(system["object_mm"])
    r.goal = r.image_mm
    r.q, r.middle = np.linspace(-1.0, 1.0, rays), rays // 2
    r.qx = np.linspace(-1.0, 1.0, 9 if draft else rays)
    r.heads = np.asarray(fields, float)
    r.rms, r.lost, r.reasons, r.why = [NAN] * len(fields), 0, {}, None
    try:
        if r.trouble:
            raise ValueError(r.trouble)
        got, each = _trace_all(r, _hexapolar(2 if draft else rings), ap, warm)
        _judge(r, got, each)
    except (ValueError, ZeroDivisionError, np.linalg.LinAlgError) as exc:
        r.trouble, r.rays, r.why = str(exc) or type(exc).__name__, None, None
        r.rms, r.lost, r.reasons = [NAN] * len(fields), 0, {}
    r.semi = _semi(system, r)
    r.crossing = _crossing(system, r)
    return r


def _trace_all(r, spot, ap, warm):
    """Launch and trace fan, sagittal fan and spot of every field and wavelength together."""
    import raytrace as RT
    system, n, m = r.system, len(r.q), len(r.qx)
    fields_n, waves_n = len(r.fields), len(r.waves)
    pupil = np.concatenate([np.array([np.zeros(n), r.q]), np.array([r.qx, np.zeros(m)]), spot], axis=1)
    each = pupil.shape[1]
    wave = np.repeat(np.arange(waves_n), fields_n * each)
    path = tracing.Path(system if r.shown_mm == r.image_mm else {**system, "image_R": INF}, r.waves, r.shown_mm)
    first = float(sag(system["surfaces"][0], ap))
    r.lead = lead = max(0.15 * r.size, 1.5 * abs(first) if math.isfinite(first) else 0.0, 1.0)
    if r.side == "image":
        if not tracing.is_plain(system):
            raise ValueError("rays from the image side need a lens without mirrors, tilts and decentres")
        r.heads = _from_image(path, r, lead)
        r.goal = system["object_mm"]                             # the rays now end at the object
        start = INF if r.angular or r.virtual else r.image_mm
        shown = r.goal if r.goal < 1.5 * max(r.end_z, float(r.z[-1]), 1e-9) else 0.6 * r.size
        path = tracing.Path(system, r.waves, shown, reverse=True, object_mm=start)
    field = np.tile(np.repeat(r.heads, each), waves_n)
    u, inverse, good, gain = tracing.aim(path, field, np.tile(pupil * ap, waves_n * fields_n), wave, lead, warm=warm, tolerance=3e-4 if r.draft else 1e-9, steps=5 if r.draft else 16)
    got = tracing.trace(path, *tracing.launch(path, field, u, lead), wave)
    r.path, r.warm = path, (u, inverse, gain)
    unsure = ~good & (got.why == 0)
    got.why[unsure], got.at[unsure] = tracing.NOT_AIMED, path.stop
    if system.get("vignetting") and r.side == "object":          # the file says which part of the pupil is used
        for f in range(fields_n):
            v = RT._vig_at(system, float(r.fields[f]))
            if v is None:
                continue
            outside = np.nonzero(np.hypot(*RT._vig_inverse(pupil[0], pupil[1], v)) > 1.0 + 1e-9)[0]
            at = (np.arange(waves_n)[:, None] * fields_n + f) * each + outside[None, :]
            at = at[got.why[at] == 0]
            got.why[at], got.at[at] = tracing.PUPIL, path.stop
            for row in (got.x, got.y, got.z):
                row[path.stop + 2:, at] = row[path.stop + 1, at]
            got.deg[path.stop + 1:, at] = np.nan
    return got, each


def _from_image(path, r, lead):
    """For light from the image side: the image points (or the angles behind the lens) of the fields, by their chief rays."""
    wave = np.full(r.heads.size, r.primary)
    u, _, good, _ = tracing.aim(path, r.heads, np.zeros((2, r.heads.size)), wave, lead)
    chief = tracing.trace(path, *tracing.launch(path, r.heads, u, lead), wave, apertures=False)
    if not (good & (chief.why == 0)).all():
        raise ValueError("the chief ray of a field does not get through the lens: light from the image side has no starting point")
    if r.angular or r.virtual:                                   # light returns under the angle under which it leaves
        return -np.degrees(np.arctan2(chief.M, chief.N))
    return chief.y[-2] + tracing._to_plane(path, chief, r.goal, curved=False) * chief.M       # where they really cross that plane


def _goal_distance(r, got):
    """From the last surface along each ray to where it counts: the image, or the object for light from the image side."""
    if "goal_mm" not in r.__dict__:
        curved = r.side == "object" and not math.isinf(r.system.get("image_R", INF))
        r.goal_mm = tracing._to_plane(tracing.Path(r.system, r.waves, r.goal) if curved else r.path, got, r.goal)
    return r.goal_mm


def _judge(r, got, each):
    """Where the rays meet the image, what is lost and why."""
    path, n, m = r.path, len(r.q), len(r.qx)
    shape = (len(r.waves), len(r.fields), each)
    with np.errstate(all="ignore"):
        if math.isinf(r.goal):
            ix, iy = (np.degrees(np.arctan2(v, got.N)) * 60.0 for v in (got.L, got.M))
        elif abs(path.image_z - (path.z[-1] + path.end * r.goal)) > 1e-12:       # the rays are drawn to another plane than the one that counts
            t = _goal_distance(r, got)
            ix, iy = got.x[-2] + t * got.L, got.y[-2] + t * got.M
        else:
            ix, iy = got.x[-1], got.y[-1]
    fine = got.why == 0
    ix, iy = np.where(fine, ix, np.nan).reshape(shape), np.where(fine, iy, np.nan).reshape(shape)
    r.rays, r.each, r.fan = got, each, n
    r.why, r.at = got.why.reshape(shape)[:, :, :n], got.at.reshape(shape)[:, :, :n]
    r.chief_y = iy[r.primary, :, r.middle].copy()
    middle = []
    for v in (ix, iy):
        reference = v[r.primary, :, r.middle].copy()
        for f in np.nonzero(np.isnan(reference))[0]:             # the chief ray itself is lost: the middle of what arrives
            some = v[:, f][np.isfinite(v[:, f])]
            reference[f] = some.mean() if some.size else np.nan
        middle.append(reference[None, :, None])
    ix, iy = ix - middle[0], iy - middle[1]
    r.dev_y, r.dev_x = iy[:, :, :n], ix[:, :, n:n + m]
    r.spot_x, r.spot_y = ix[:, :, n + m:], iy[:, :, n + m:]
    r.rms = []
    for f in range(shape[1]):
        x, y = (v[:, f][np.isfinite(v[:, f])] for v in (r.spot_x, r.spot_y))
        r.rms.append(float(np.sqrt(np.mean((x - x.mean()) ** 2 + (y - y.mean()) ** 2))) if x.size else NAN)
    gone = r.why != 0
    r.lost = int(gone.sum())
    r.reasons = {}
    for why, at in zip(r.why[gone].tolist(), r.at[gone].tolist()):
        key = (why, path.order[at] if 0 <= at < len(path.order) else -1)
        r.reasons[key] = r.reasons.get(key, 0) + 1


def _semi(system, r):
    """The free radius of every surface: as given, else the largest height of a ray there."""
    surf, out = system["surfaces"], []
    for i, s in enumerate(surf):
        size = s["ap"]
        if size is None:
            size = 0.0
            if r.rays is not None:
                row = r.path.order.index(i)
                seen = (r.rays.why == 0) | (r.rays.at > row)
                size = float(np.nanmax(np.hypot(r.rays.x[row + 1], r.rays.y[row + 1])[seen], initial=0.0))
            if not size > 0.0:
                size = surf[system["stop"]]["ap"]
            if not math.isinf(s["R"]) and s["k"] > -1.0:
                size = min(size, 0.9999 * abs(s["R"]) / math.sqrt(1.0 + s["k"]))
        out.append(float(size))
    return out


def _crossing(system, r):
    """Surfaces behind which the next one begins too early at the rim (0-based)."""
    surf, found = system["surfaces"], []
    for i in range(len(surf) - 1):
        h = min(r.semi[i], r.semi[i + 1])
        a, b = r.z[i] + sag(surf[i], h), r.z[i + 1] + sag(surf[i + 1], h)
        if r.signs[i] * (b - a) < -1e-9:
            found.append(i)
    return found
