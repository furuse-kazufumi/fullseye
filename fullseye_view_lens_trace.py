# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Real rays through a lens, many at once: every field, wavelength and pupil point in one pass, with the reason when a ray is lost.

Why not ``raytrace.trace_rays`` alone: it takes one wavelength per call and marks a lost ray only as "not valid". The largest data of the
window (40 surfaces, 3 wavelengths) then takes about 35 ms per picture before anything is drawn, and nobody knows why a ray is missing.
The conventions are those of ``raytrace``; the tests compare both to 1e-9 mm. Aspheric shapes, the normal on them and the path in an ideal lens come from
``raytrace`` itself. Lengths in mm, light starts towards +z, the first vertex is z = 0. NumPy only, no Qt.
"""
from __future__ import annotations

import math

import numpy as np

import raytrace as RT

INF = float("inf")
OK, CLIPPED, MISSED, BEHIND, TOTAL, NO_IMAGE, NOT_AIMED, PUPIL = range(8)
_MIN_DZ = 1e-3                                                   # as in raytrace: a ray almost parallel to the image never reaches it
_index_cache: dict = {}


def index_of(medium, wavelength):
    """``raytrace.refractive_index`` with a memory: the same few glasses are asked for in every picture of a drag."""
    key = (repr(medium), wavelength)
    if key not in _index_cache:
        if len(_index_cache) > 4000:
            _index_cache.clear()
        _index_cache[key] = float(RT.refractive_index(medium, wavelength))
    return _index_cache[key]


def is_plain(system):
    """No mirror, tilt or decentre: the lens can also be used from its other side."""
    return not any(s["mirror"] or tuple(s["tilt"]) != (0.0, 0.0) or tuple(s["decenter"]) != (0.0, 0.0) for s in system["surfaces"])


class Path:
    """The surfaces in the order in which the light meets them, as numbers.

    *image_mm*: distance from the last vertex to the plane where the rays end. *reverse*: the light comes from the image side; then
    z counts from the last vertex towards the object, and :meth:`back` gives the usual z.
    """

    def __init__(self, system, waves, image_mm, reverse=False, object_mm=None):
        surf = system["surfaces"]
        count = len(surf)
        z, sign, places = 0.0, 1.0, []
        for s in surf:
            places.append(z)
            if s["mirror"]:
                sign = -sign
            z += sign * (s["t"] or 0.0)
        media = [RT._object_medium(system)] + [s["n"] for s in surf]
        index = np.array([[index_of(m, w) for w in waves] for m in media])
        for i, s in enumerate(surf):
            if s["mirror"]:                                      # light stays in the medium in front of a mirror
                index[i + 1] = index[i]
        self.reverse, self.length = reverse, places[-1]
        order = range(count - 1, -1, -1) if reverse else range(count)
        turn = -1.0 if reverse else 1.0
        self.order = list(order)
        self.z = np.array([places[-1] - places[i] if reverse else places[i] for i in order])
        self.index = index[::-1] if reverse else index
        self.stop = count - 1 - system["stop"] if reverse else system["stop"]
        self.object_mm = system["object_mm"] if object_mm is None else object_mm
        self.stop_ap = surf[system["stop"]]["ap"]
        self.parts = []
        for i in order:
            s = surf[i]
            c = 0.0 if math.isinf(s["R"]) else turn / s["R"]
            odd = s.get("odd", ())
            extra = None if not s.get("a2") and not odd else (turn * s.get("a2", 0.0), tuple(turn * b for b in odd))
            zern = s.get("zernike_sag")
            turned = tuple(s["tilt"]) != (0.0, 0.0) or tuple(s["decenter"]) != (0.0, 0.0)
            self.parts.append({"c": c, "k": s["k"], "ap": s["ap"], "cut": None if s["ap"] is None else s["ap"] * s.get("clip_scale", 1.0),
                               "asph": tuple(turn * a for a in s["asph"]), "extra": extra,
                               "astig": (turn * zern[0], turn * zern[1], s["ap"]) if zern else None, "f": s.get("f"), "mirror": s["mirror"],
                               "frame": (RT._rot(*s["tilt"]), np.array([*s["decenter"], places[i]])) if turned else None})
        end = 1.0                                                # direction of the light behind the last surface
        for s in surf:
            end = -end if s["mirror"] else end
        self.end = end
        self.image_z = self.z[-1] + end * image_mm
        flat = reverse or math.isinf(system.get("image_R", INF))
        self.image_c, self.image_k = (0.0, 0.0) if flat else (1.0 / system["image_R"], system.get("image_k", 0.0))

    def back(self, z):
        """z of the light path -> z from the first vertex."""
        return self.length - z if self.reverse else z


class Rays:
    """What :func:`trace` returns. First index: 0 = start, 1 ... S = surfaces, S + 1 = image; second index: the ray.

    ``x, y, z`` points (behind a loss: the place of the loss), ``deg`` angle to the axis in the meridional plane after each surface,
    ``cos_i, cos_t`` at the surfaces, ``why`` / ``at`` reason and surface of the loss (0-based, in the order of the light, -1: none),
    ``path`` geometric and ``opl`` optical length, ``stub`` direction (y, z) of the light after total reflection.
    """


def trace(path, P, D, wave, upto=None, apertures=True, keep=True):
    """*P*, *D* (3, R) start points and unit directions, *wave* (R,) index of the wavelength. *upto*: stop after so many surfaces."""
    x, y, z = (np.array(v, float) for v in P)
    L, M, N = (np.array(v, float) for v in D)
    count = len(path.parts) if upto is None else upto
    R = x.size
    why, at = np.zeros(R, np.int8), np.full(R, -1)
    out = Rays()
    if keep:
        X, Y, Z = (np.empty((count + 2, R)) for _ in range(3))
        deg, cos_i, cos_t = np.empty((count + 1, R)), np.empty((count, R)), np.empty((count, R))
        X[0], Y[0], Z[0] = x, y, z
        deg[0] = np.degrees(np.arctan2(M, N))
        length, opl = np.zeros(R), np.zeros(R)
        ends, stub = np.array([x, y, z]), np.zeros((2, R))
    with np.errstate(all="ignore"):
        for i, part in enumerate(path.parts[:count]):
            frame, c, k = part["frame"], part["c"], part["k"]
            start = (x, y, z)
            n1, n2 = path.index[i][wave], path.index[i + 1][wave]
            if frame is None:
                xl, yl, zl, Ll, Ml, Nl = x, y, z - path.z[i], L, M, N
            else:
                turn, off = frame
                xl, yl, zl = turn.T @ (np.array([x, y, z]) - off[:, None])
                Ll, Ml, Nl = turn.T @ np.array([L, M, N])
            before = (xl, yl, zl)
            t = -zl / Nl                                         # to the plane of the vertex, then to the surface: exact for far objects
            xl, yl, zl = xl + t * Ll, yl + t * Ml, np.zeros(R)
            flat_z = z + t * N
            if part["asph"] or part["extra"] is not None or part["astig"] is not None:
                p3, d3 = np.array([xl, yl, zl]).T, np.array([Ll, Ml, Nl]).T
                more = RT._intersect_surface(p3, d3, c, k, part["asph"], part["extra"], part["astig"])
                p3 = p3 + more[:, None] * d3
                nx, ny, nz = RT._surface_normal(p3, c, k, part["asph"], part["extra"], part["astig"]).T
                xl, yl, zl = p3.T
                t = t + more
                hit = np.isfinite(t)
            elif c != 0.0 and part["f"] is None:
                b = c * (xl * Ll + yl * Ml) - Nl
                r2 = xl * xl + yl * yl
                more = c * r2 / (np.copysign(np.sqrt(b * b - c * c * (1.0 + k * Nl * Nl) * r2), Nl) - b)
                xl, yl, zl = xl + more * Ll, yl + more * Ml, more * Nl
                t = t + more
                nx, ny, nz = -c * xl, -c * yl, 1.0 - c * (1.0 + k) * zl
                hit = nz > 0.0                                   # the sheet of the vertex; NaN (no intersection) is false
                if k != 0.0:
                    size = np.sqrt(nx * nx + ny * ny + nz * nz)
                    nx, ny, nz = nx / size, ny / size, nz / size
            else:
                nx, ny, nz = np.zeros(R), np.zeros(R), np.ones(R)
                hit = np.isfinite(t)
            ci = nx * Ll + ny * Ml + nz * Nl
            side = np.copysign(1.0, ci)
            nx, ny, nz, ci = nx * side, ny * side, nz * side, ci * side
            good = hit & (t >= -1e-9)
            clipped = total = None
            if apertures and part["cut"] is not None:
                clipped = np.hypot(xl, yl) > part["cut"] * (1.0 + (1e-6 if i == path.stop else 1e-12))
                good &= ~clipped
            if part["mirror"]:
                Lo, Mo, No, ct = Ll - 2 * ci * nx, Ml - 2 * ci * ny, Nl - 2 * ci * nz, ci
            elif part["f"] is not None:
                Lo, Mo, No = Ll / np.abs(Nl) - xl / part["f"], Ml / np.abs(Nl) - yl / part["f"], np.sign(Nl)
                size = np.sqrt(Lo * Lo + Mo * Mo + 1.0)
                Lo, Mo, No, ct = Lo / size, Mo / size, No / size, 1.0 / size
            else:
                mu = n1 / n2
                s2 = mu * mu * (1.0 - ci * ci)
                total = s2 > 1.0
                good &= ~total
                ct = np.sqrt(1.0 - s2)
                g = ct - mu * ci
                Lo, Mo, No = mu * Ll + g * nx, mu * Ml + g * ny, mu * Nl + g * nz
            alive = why == 0
            lost = alive & ~good
            if frame is None:
                x, y, z, L, M, N = xl, yl, zl + path.z[i], Lo, Mo, No
            else:
                x, y, z = turn @ np.array([xl, yl, zl]) + off[:, None]
                L, M, N = turn @ np.array([Lo, Mo, No])
            if keep:
                step = np.abs(t)
                X[i + 1], Y[i + 1], Z[i + 1] = x, y, z
                deg[i + 1] = np.degrees(np.arctan2(M, N))
                cos_i[i], cos_t[i] = ci, ct
                run = alive & np.isfinite(t) & (t >= -1e-9)
                length[run] += step[run]
                opl[run] += (n1 * step)[run]
                if part["f"] is not None:
                    far = -path.object_mm if i == 0 and not math.isinf(path.object_mm) else None
                    extra = RT._ideal_phase(np.array(before).T, np.array([Ll, Ml, Nl]).T, np.array([xl, yl, zl]).T, part["f"], n1, far)
                    opl[run] += extra[run]
            if lost.any():
                reason = np.full(R, MISSED, np.int8)
                if total is not None:
                    reason[total] = TOTAL
                if clipped is not None:
                    reason[clipped] = CLIPPED
                reason[hit & (t < -1e-9)] = BEHIND
                reason[~hit] = MISSED
                why[lost], at[lost] = reason[lost], i
                if keep:
                    x0, y0, z0 = start
                    forward = (flat_z - z0) * np.where(np.isfinite(N), 1.0, 1.0)
                    there = np.isin(reason, (CLIPPED, TOTAL)) & np.isfinite(x)
                    near = ~there & (reason == MISSED) & np.isfinite(forward) & (np.abs(forward) < 1e6)
                    for row, now, old, slope in ((0, x, x0, Ll), (1, y, y0, Ml), (2, z, z0, Nl)):
                        flat = old - before[2] / Nl * slope if frame is None else old
                        ends[row, lost] = np.where(there, now, np.where(near, flat, old))[lost]
                    if total is not None:
                        hard = lost & (reason == TOTAL)
                        stub[0, hard] = (Ml - 2 * ci * ny)[hard]
                        stub[1, hard] = (Nl - 2 * ci * nz)[hard]
                bad = why != 0
                L = np.where(bad, np.nan, L)
        if not keep:
            out.x, out.y, out.why, out.at = np.where(why == 0, x, np.nan), np.where(why == 0, y, np.nan), why, at
            return out
        if path.image_c == 0.0:
            t = (path.image_z - z) / N
        else:
            pi, di = np.array([x, y, path.end * (z - path.image_z)]).T, np.array([L, M, path.end * N]).T
            t = RT._intersect_conic(pi, di, path.image_c, path.image_k)
        lost = (why == 0) & ~(np.isfinite(t) & (path.end * N > _MIN_DZ))
        ends[:, lost] = np.array([x, y, z])[:, lost]
        why[lost], at[lost] = NO_IMAGE, count
        run = why == 0
        X[-1], Y[-1], Z[-1] = x + t * L, y + t * M, z + t * N
        length[run] += np.abs(t[run])
        opl[run] += (path.index[count][wave] * np.abs(t))[run]
        gone = why != 0
        if gone.any():                                           # behind a loss every point is the place of the loss: nothing to skip in the drawing
            late = np.arange(count + 2)[:, None] >= np.where(gone, at + 1, count + 2)[None, :]
            for full, row in ((X, 0), (Y, 1), (Z, 2)):
                np.copyto(full, np.broadcast_to(ends[row], full.shape), where=late)
            np.copyto(deg, np.nan, where=late[:-1])
        out.x, out.y, out.z, out.deg, out.cos_i, out.cos_t = X, Y, Z, deg, cos_i, cos_t
        out.why, out.at, out.path, out.opl, out.stub = why, at, length, opl, stub
        out.L, out.M, out.N = np.where(gone, np.nan, L), np.where(gone, np.nan, M), np.where(gone, np.nan, N)
    return out


def _to_plane(path, got, distance, curved=True):
    """How far along each ray (mm, negative: backwards) from the last surface to the image at *distance* behind the last vertex, wherever the
    drawing ends. *curved*: with the curvature of the image surface, which belongs to light from the object side."""
    z = path.z[-1] + path.end * distance
    with np.errstate(all="ignore"):
        if path.image_c == 0.0 or not curved:
            return (z - got.z[-2]) / got.N
        P = np.array([got.x[-2], got.y[-2], path.end * (got.z[-2] - z)]).T
        return RT._intersect_conic(P, np.array([got.L, got.M, path.end * got.N]).T, path.image_c, path.image_k)


# --------------------------------------------------------------------------- #
# launch: through the stop, not through an ideal pupil
# --------------------------------------------------------------------------- #
def launch(path, field, u, lead):
    """Start points and directions. Object at infinity: *u* (2, R) = position in the plane of the first vertex, *field* = angle in degrees;
    otherwise *u* = slopes (dx/dz, dy/dz) from the object point at the height *field*."""
    if math.isinf(path.object_mm):
        angle = np.radians(field)
        D = np.array([np.zeros_like(angle), np.sin(angle), np.cos(angle)])
        back = -lead / D[2]
        return np.array([u[0], u[1] + back * D[1], np.full(angle.shape, -lead)]), D
    D = np.array([u[0], u[1], np.ones_like(u[0])])
    D /= np.sqrt((D * D).sum(0))
    return np.array([np.zeros_like(field), field, np.full(field.shape, -path.object_mm)]), D


def stop_gain(path, lead, wave=0):
    """d(height at the stop) / d(launch coordinate) and / d(field) near the axis (field: tangent of the angle, or object height)."""
    small = 1e-4 * path.stop_ap
    far = math.isinf(path.object_mm)
    tiny = 1e-5
    if far:
        u, field = np.array([[0.0, 0.0], [small, 0.0]]), np.array([0.0, math.degrees(math.atan(tiny))])
        scale = np.array([small, tiny])
    else:
        slope = small / max(path.object_mm, 1.0)
        u, field = np.array([[0.0, 0.0], [slope, 0.0]]), np.array([0.0, small])
        scale = np.array([slope, small])
    P, D = launch(path, field, u, lead)
    y = trace(path, P, D, np.full(2, wave), upto=path.stop + 1, apertures=False, keep=False).y
    P, D = launch(path, np.zeros(1), np.zeros((2, 1)), lead)
    y0 = trace(path, P, D, np.full(1, wave), upto=path.stop + 1, apertures=False, keep=False).y[0]
    gain = (y - y0) / scale
    return float(gain[0]), float(gain[1])


def aim(path, field, target, wave, lead, warm=None, tolerance=1e-9, steps=16):
    """Launch coordinates *u* (2, R) of rays that cross the stop at *target* (2, R) mm. Broyden's method for every ray by itself.

    Returns ``(u, inverse, good, gain)``; hand ``(u, inverse, gain)`` back as *warm* for the next picture of a drag. *good* is false for a ray that is
    lost on its way to the stop or cannot be aimed.
    """
    warm = warm if warm is not None and warm[0].shape == target.shape else None
    gain, per_field = warm[2] if warm is not None else stop_gain(path, lead)           # during a drag that of its beginning is near enough
    if not (math.isfinite(gain) and abs(gain) > 1e-12):
        raise ValueError("the stop cannot be seen from the object side: rays cannot be aimed at it")
    drive = np.tan(np.radians(field)) if math.isinf(path.object_mm) else field
    centre = np.array([np.zeros_like(drive), -per_field * drive / gain])
    guess = centre + target / gain

    def miss(u, some=slice(None)):
        """How far the rays *some* pass from their targets at the stop."""
        target_, wave_ = target[:, some], wave[some]
        P, D = launch(path, field[some], u, lead)
        r = trace(path, P, D, wave_, upto=path.stop + 1, apertures=False, keep=False)
        frame = path.parts[path.stop]["frame"]
        if frame is not None:                                    # the position in the frame of a tilted stop; its z is of no interest
            full = trace(path, P, D, wave_, upto=path.stop + 1, apertures=False)
            x, y, _ = frame[0].T @ (np.array([full.x[path.stop + 1], full.y[path.stop + 1], full.z[path.stop + 1]]) - frame[1][:, None])
            return np.where(r.why == 0, np.array([x, y]), np.nan) - target_
        return np.array([r.x, r.y]) - target_

    if warm is not None:
        u, inverse = warm[0].copy(), warm[1].copy()
    else:
        u, inverse = guess.copy(), np.zeros((2, 2, field.size))
        inverse[0, 0] = inverse[1, 1] = 1.0 / gain
    f = miss(u)
    lost = np.isnan(f[1])
    for part in (1.0, 0.7, 0.4, 0.1):                             # lost before the stop: begin nearer to the middle of the pupil
        if not lost.any():
            break
        some = np.nonzero(lost)[0]
        u[:, some] = centre[:, some] + part * target[:, some] / gain
        inverse[:, :, some] = 0.0
        inverse[0, 0, some] = inverse[1, 1, some] = 1.0 / gain
        f[:, some] = miss(u[:, some], some)
        lost = np.isnan(f[1])
    reach = abs(2.0 * path.stop_ap / gain)
    size = tolerance * path.stop_ap
    pull = np.ones(field.size)
    for _ in range(steps):                                       # only the rays that are not there yet: one that never arrives costs little
        with np.errstate(invalid="ignore"):
            some = np.nonzero(~(np.abs(f).max(0) <= size))[0]
        if some.size == 0:
            break
        fs, back = f[:, some], inverse[:, :, some]
        du = -np.einsum("ijr,jr->ir", back, fs) * pull[some]
        far = np.sqrt((du * du).sum(0))
        du = np.where(np.isfinite(du), du * np.minimum(1.0, reach / np.maximum(far, 1e-300)), 0.0)
        f2 = miss(u[:, some] + du, some)
        fine = np.isfinite(f2[1]) & np.isfinite(fs[1])
        pull[some] = np.where(fine, np.minimum(1.0, pull[some] * 2.0), pull[some] * 0.3)
        change = f2 - fs
        v = np.einsum("ijr,jr->ir", back, change)
        with np.errstate(all="ignore"):
            below = (du * v).sum(0)
            row = np.einsum("ir,ijr->jr", du, back)
            step = np.einsum("ir,jr->ijr", (du - v) / below, row)
        step = np.where(fine & (np.abs(below) > 1e-30), step, 0.0)
        inverse[:, :, some] = back + np.where(np.isfinite(step), step, 0.0)
        u[:, some], f[:, some] = np.where(fine, u[:, some] + du, u[:, some]), np.where(fine, f2, fs)
    with np.errstate(invalid="ignore"):
        good = np.abs(f).max(0) < max(1e-6, 3.0 * tolerance) * path.stop_ap
    return np.where(good, u, guess), inverse, good, (gain, per_field)
