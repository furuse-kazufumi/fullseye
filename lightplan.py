"""Choose the lighting under which a defect stands out most from the surface around it, by computing it.

``height_render(height_mm, pixel_mm, light, *, surface="satin", camera_z_mm=300.0, shadows=False)``: the picture a
camera straight above sees of a height map under a light (an emitter set from ``illumdesign.light_source``): per
pixel, the radiance ``sum_e (albedo / pi + f_s) I0 cos^m(theta_e) cos(theta_s) / d^2`` with the GGX lobe of
``illumdesign``; with ``shadows`` each emitter is hidden where the height map itself stands in the way.

``light_plan(background_mm, pixel_mm, defect, candidates, ...)``: for each candidate light, the defect (a groove of
``width_mm``, ``depth_mm``, ``length_mm`` at ``angle_deg``, or every angle when the angle is not known) is put into
the surface, and the score is how much it changes the picture, ``sqrt(sum((I_defect - I_plain)^2) / A)`` (``A``
the defect's area in pixels), divided by how much the plain surface varies once averaged along a line as long as the
defect at its angle, ``sqrt(sd_line^2 + noise^2 / n)`` (``n`` pixels along the line; ``noise``: the camera's noise as
a fraction of full scale; exposure set so that the plain surface's median is half of full scale). Marks running along
the defect are not averaged away. Each camera pixel is drawn as ``supersample`` x ``supersample`` finer ones and
averaged, so that how the grid cuts a slanted defect changes the score little. With the angle unknown the worst angle
counts. Per candidate also: the share of saturated and of black pixels, the signed mean contrast, and for pairs of
lights the score of judging two pictures separately (the better of the two at each angle) and of one picture lit by
both. The ranking is checked again with the defect 10 % shallower and deeper and 10 % narrower and wider; when the
best candidate changes the result says it cannot decide.

Not modelled, and said in the result: light bounced between parts of the surface, light entering a translucent
material or a coating, and (unless ``shadows``) a defect's own shadow. The camera looks straight down at the middle of
the field (perspective), and the light's narrow glare is sampled at the emitters only: a lobe narrower than the
spacing of the emitters is noted.
"""
from __future__ import annotations

import math

import numpy as np

import illumdesign as _illum

_NOT_MODELLED = ("light bounced between parts of the surface (interreflection) is not computed",
                 "light entering a translucent material or a coating is not computed")


def _height(h, op, name="height_mm"):
    a = np.asarray(h, dtype=np.float64)
    if a.ndim != 2 or min(a.shape) < 8:
        raise ValueError("%s: %s must be a 2-D height map of at least 8 x 8 (got shape %s)" % (op, name, a.shape))
    if not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be finite (fill missing heights first)" % (op, name))
    return a


def _pos(v, name, op):
    v = float(v)
    if not (v > 0 and math.isfinite(v)):
        raise ValueError("%s: %s must be above 0 (got %r)" % (op, name, v))
    return v


def _light(light, op):
    if not isinstance(light, dict) or "emitters" not in light or "directions" not in light:
        raise ValueError("%s: a light must come from illumdesign.light_source" % op)
    E = np.asarray(light["emitters"], dtype=np.float64)
    D = np.asarray(light["directions"], dtype=np.float64)
    I0 = float(light.get("intensity", 1.0))
    m = float(light.get("cos_exponent", 1.0))
    return E, D, I0, m


def _grid(shape, pixel):
    H, W = shape
    y = (np.arange(H) - (H - 1) / 2.0) * pixel
    x = (np.arange(W) - (W - 1) / 2.0) * pixel
    Y, X = np.meshgrid(-y, x, indexing="ij")          # row 0 at +y, the field centred on the optical axis
    return X, Y


def _normals(h, pixel):
    gy, gx = np.gradient(h, pixel)
    # rows run towards -y: dz/dy = -dz/drow
    n = np.stack([-gx, gy, np.ones_like(h)], axis=-1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def _shadow(h, pixel, X, Y, Lvec):
    """Visibility (0 or 1) of one emitter from every pixel: the height map must stay below the line to it."""
    H, W = h.shape
    vis = np.ones(h.shape)
    horiz = np.hypot(Lvec[..., 0], Lvec[..., 1])
    tan_e = Lvec[..., 2] / np.maximum(horiz, 1e-12)
    ux = Lvec[..., 0] / np.maximum(horiz, 1e-12)
    uy = Lvec[..., 1] / np.maximum(horiz, 1e-12)
    rng = float(np.ptp(h))
    if rng <= 0:
        return vis
    steps = int(min(max(H, W), math.ceil(rng / max(float(np.min(tan_e)), 1e-3) / pixel) + 1))
    rr, cc = np.mgrid[0:H, 0:W].astype(np.float64)
    for k in range(1, steps + 1):
        t = k * pixel
        r2 = rr - uy * t / pixel
        c2 = cc + ux * t / pixel
        inside = (r2 >= 0) & (r2 <= H - 1) & (c2 >= 0) & (c2 <= W - 1)
        r0 = np.clip(np.floor(r2).astype(int), 0, H - 2)
        c0 = np.clip(np.floor(c2).astype(int), 0, W - 2)
        fr = np.clip(r2 - r0, 0, 1)
        fc = np.clip(c2 - c0, 0, 1)
        hz = (h[r0, c0] * (1 - fr) * (1 - fc) + h[r0 + 1, c0] * fr * (1 - fc) + h[r0, c0 + 1] * (1 - fr) * fc +
              h[r0 + 1, c0 + 1] * fr * fc)
        vis = np.where(inside & (hz > h + t * tan_e + 1e-12), 0.0, vis)
    return vis


def _render(h, p, X, Y, lt, sp, cz, shadows):
    """Radiance of heights *h* (already taken from the part's plane) at the points X, Y."""
    E, D, I0, m = lt
    P = np.stack([X, Y, h], axis=-1)
    N = _normals(h, p)
    Vv = np.stack([-X, -Y, cz - h], axis=-1)
    Vv /= np.linalg.norm(Vv, axis=-1, keepdims=True)
    out = np.zeros(h.shape)
    for e in range(len(E)):
        Lv = E[e] - P
        d2 = np.sum(Lv * Lv, axis=-1)
        Lu = Lv / np.sqrt(d2)[..., None]
        cos_e = np.clip(np.sum(-Lu * D[e], axis=-1), 0.0, None)
        ndl = np.sum(Lu * N, axis=-1)
        ndv = np.sum(Vv * N, axis=-1)
        Hh = Lu + Vv
        Hh /= np.maximum(np.linalg.norm(Hh, axis=-1, keepdims=True), 1e-300)
        ndh = np.sum(Hh * N, axis=-1)
        vdh = np.sum(Hh * Vv, axis=-1)
        fs = _illum._ggx(ndl, ndv, ndh, vdh, sp["roughness"], sp["f0"])
        contrib = (sp["albedo"] / math.pi + fs) * I0 * cos_e ** m / d2 * np.clip(ndl, 0.0, None)
        if shadows:
            contrib = contrib * _shadow(h, p, X, Y, Lu)
        out += contrib
    return out


def height_render(height_mm, pixel_mm, light, *, surface="satin", camera_z_mm=300.0, shadows=False):
    """Radiance (H, W) towards a camera on the axis, ``camera_z_mm`` above the part, of a height map under *light*
    (see the module). Heights are taken from the map's median (the part's plane at 0). Returns a dict with
    ``image``, ``shadows`` (whether they were computed) and ``notes``."""
    op = "height_render"
    h = _height(height_mm, op)
    p = _pos(pixel_mm, "pixel_mm", op)
    cz = _pos(camera_z_mm, "camera_z_mm", op)
    E, D, I0, m = _light(light, op)
    sp = _illum._surface_params(surface)
    h = h - float(np.median(h))
    X, Y = _grid(h.shape, p)
    out = _render(h, p, X, Y, (E, D, I0, m), sp, cz, shadows)
    notes = list(_NOT_MODELLED)
    if not shadows:
        notes.append("shadows cast by the surface on itself are not computed")
    if len(E) > 1:
        spread = float(np.median(np.linalg.norm(E[1:] - E[:-1], axis=1)))
        lobe = sp["roughness"] ** 2 * float(np.median(np.linalg.norm(E, axis=1)))
        if lobe < spread:
            notes.append("the glare lobe (about %.3g mm wide at the light) is narrower than the spacing of the "
                         "emitters (%.3g mm): glare is seen only where a single emitter mirrors into the camera; use "
                         "more emitters"
                         % (lobe, spread))
    return {"image": out, "shadows": bool(shadows), "notes": notes}


def groove(shape, pixel_mm, width_mm, depth_mm, length_mm, angle_deg, center_mm=(0.0, 0.0)):
    """A V-shaped groove (a scratch) as a height map to add to a surface: ``depth_mm`` deep at its middle line,
    ``width_mm`` wide, ``length_mm`` long with rounded ends, its length at ``angle_deg`` counter-clockwise from +x,
    centred at ``center_mm`` (x, y; the field's middle is 0, +y towards row 0)."""
    X, Y = _grid(shape, pixel_mm)
    a = math.radians(angle_deg)
    u = (X - center_mm[0]) * math.cos(a) + (Y - center_mm[1]) * math.sin(a)
    v = -(X - center_mm[0]) * math.sin(a) + (Y - center_mm[1]) * math.cos(a)
    end = np.clip((np.abs(u) - length_mm / 2) / (width_mm / 2), 0.0, None)
    r = np.hypot(np.clip(np.abs(v) / (width_mm / 2), 0.0, None), end)
    return -depth_mm * np.clip(1.0 - r, 0.0, None)


def turn_light(light, angle_deg):
    """The same light turned about the optical axis by ``angle_deg`` (counter-clockwise seen from above): a bar
    light from another side, for example."""
    E, D, _, _ = _light(light, "turn_light")
    a = math.radians(float(angle_deg))
    R = np.array([[math.cos(a), -math.sin(a), 0.0], [math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]])
    out = dict(light)
    out["emitters"] = E @ R.T
    out["directions"] = D @ R.T
    out.pop("area", None)
    return out


def _line_sd(img, angle_deg, length_px):
    """How much the picture varies once averaged along a line as long as the defect at its angle: the variation a
    defect of that length and direction has to stand out from (marks along it are not averaged away). Worked out
    from the picture's spectrum (the average of ``n`` samples one pixel apart along the line), so no resampling
    smooths a slanted line more than a straight one."""
    n = max(1, int(round(length_px)))
    a = math.radians(angle_deg)
    F = np.fft.fft2(img - np.mean(img))
    kr = np.fft.fftfreq(img.shape[0])[:, None]
    kc = np.fft.fftfreq(img.shape[1])[None, :]
    u = kc * math.cos(a) - kr * math.sin(a)          # +y is towards row 0
    s_ = np.sin(np.pi * u)
    with np.errstate(invalid="ignore", divide="ignore"):
        H = np.where(np.abs(s_) < 1e-12, 1.0, np.sin(np.pi * n * u) / (n * s_))
    var = float(np.sum(np.abs(F) ** 2 * H ** 2)) / img.size ** 2
    return math.sqrt(max(var, 0.0)), n


def _upsample(h, ss):
    """Heights on a grid ``ss`` times finer, each fine pixel centred inside its coarse one (bilinear, edges held)."""
    if ss == 1:
        return h
    def coords(n):
        c = (np.arange(n * ss) - (ss - 1) / 2.0) / ss
        c = np.clip(c, 0, n - 1)
        i0 = np.minimum(np.floor(c).astype(int), n - 2) if n > 1 else np.zeros(c.shape, int)
        return i0, c - i0
    r0, fr = coords(h.shape[0])
    c0, fc = coords(h.shape[1])
    if h.shape[0] == 1 or h.shape[1] == 1:
        return np.kron(h, np.ones((ss, ss)))
    a = h[np.ix_(r0, c0)]
    b = h[np.ix_(r0 + 1, c0)]
    c = h[np.ix_(r0, c0 + 1)]
    d = h[np.ix_(r0 + 1, c0 + 1)]
    fr = fr[:, None]
    fc = fc[None, :]
    return a * (1 - fr) * (1 - fc) + b * fr * (1 - fc) + c * (1 - fr) * fc + d * fr * fc


def _downsample(img, ss):
    """Average ``ss`` x ``ss`` blocks: what one camera pixel collects."""
    if ss == 1:
        return img
    H, W = img.shape[0] // ss, img.shape[1] // ss
    return img.reshape(H, ss, W, ss).mean(axis=(1, 3))


def _score(img_def, img_plain, fill, noise, angle_deg=0.0, length_px=1.0):
    """*fill*: the fraction of each camera pixel the defect covers. The change is summed over the whole picture and
    divided by the defect's area (the sum of *fill*), so how the grid cuts a slanted defect does not change it."""
    scale = 0.5 / max(float(np.median(img_plain)), 1e-300)
    a, b = img_def * scale, img_plain * scale
    sd, n = _line_sd(b, angle_deg, length_px)
    den = math.sqrt(sd * sd + noise * noise / n)
    area = max(float(np.sum(fill)), 1e-300)
    d = a - b
    return {"score": math.sqrt(float(np.sum(d * d)) / area) / den,
            "mean_contrast": float(np.sum(d * fill)) / area / den,
            "saturated": float(np.mean(a >= 1.0)), "black": float(np.mean(a <= 1.0 / 255)), "plain_sd": sd,
            "scale": scale}


def light_plan(background_mm, pixel_mm, defect, candidates, *, surface="satin", camera_z_mm=300.0, noise=0.01,
               shadows=False, n_angles=12, pairs=True, check_size=True, supersample=3):
    """Rank candidate lights by how well *defect* stands out from *background_mm* -> dict (see the module).

    *defect*: ``{"width_mm", "depth_mm", "length_mm", "angle_deg"}`` and optionally ``center_mm``
    (``angle_deg`` None: not known, every angle of ``n_angles`` over 180 degrees is tried and the worst counts).
    *candidates*: a dict name -> light from ``illumdesign.light_source``. Returns ``table`` (one row per light, best
    first: ``score`` at the worst angle, ``worst_angle_deg``, ``score_by_angle``, ``mean_contrast``, ``saturated``,
    ``black``), ``pairs`` (two lights: ``separate`` = the better of two pictures judged one at a time, at the worst
    angle; ``combined`` = one picture lit by both), ``best``, ``decided`` and ``size_check`` (the best light with the
    defect 10 % shallower, deeper, narrower and wider), ``shadows``, ``notes``. *supersample*: each camera pixel is
    rendered as ``supersample`` x ``supersample`` finer ones and averaged (the background interpolated, the defect
    drawn exactly), so a slanted defect is not judged differently from a straight one only because of how the grid
    cuts it. Plain numbers and lists only, so the result can be saved as JSON.
    """
    op = "light_plan"
    bg = _height(background_mm, op, "background_mm")
    p = _pos(pixel_mm, "pixel_mm", op)
    if not isinstance(defect, dict):
        raise ValueError("%s: defect must be a dict with width_mm, depth_mm, length_mm, angle_deg" % op)
    w = _pos(defect.get("width_mm", float("nan")), "defect width_mm", op)
    dp = _pos(defect.get("depth_mm", float("nan")), "defect depth_mm", op)
    L = _pos(defect.get("length_mm", float("nan")), "defect length_mm", op)
    ang = defect.get("angle_deg")
    centre = tuple(float(v) for v in defect.get("center_mm", (0.0, 0.0)))
    if not isinstance(candidates, dict) or len(candidates) < 1:
        raise ValueError("%s: candidates must be a dict name -> light" % op)
    nz = float(noise)
    if not (nz > 0 and math.isfinite(nz)):
        raise ValueError("%s: noise must be above 0 (a camera always has some; with a perfectly even surface and no "
                         "noise any change would count as seen)" % op)
    field = (min(bg.shape) - 1) * p
    if L + w > field + 1e-9 * field:
        raise ValueError("%s: the defect (%.3g mm) does not fit in the field (%.3g mm)" % (op, L + w, field))
    if w < 2 * p * (1 - 1e-9):
        raise ValueError("%s: the defect is %.3g pixels wide; the height map needs at least 2 pixels across it"
                         % (op, w / p))
    ss = int(supersample)
    if ss < 1 or ss != supersample:
        raise ValueError("%s: supersample must be a whole number 1 or more" % op)
    bgf = _upsample(bg - np.median(bg), ss)
    pf = p / ss
    angles = [float(ang)] if ang is not None else [180.0 * k / int(n_angles) for k in range(int(n_angles))]

    render_notes = {}
    plain_fine = {}
    Xf, Yf = _grid(bgf.shape, pf)
    sp = _illum._surface_params(surface)
    cz = _pos(camera_z_mm, "camera_z_mm", op)

    def evaluate(width, depth):
        plain = {}
        for n, lt in candidates.items():
            if n not in plain_fine:
                pr = height_render(bgf, pf, lt, surface=surface, camera_z_mm=camera_z_mm, shadows=shadows)
                plain_fine[n] = pr["image"]
                for t in pr["notes"][len(_NOT_MODELLED) + (0 if shadows else 1):]:
                    render_notes.setdefault(n, t)
            plain[n] = _downsample(plain_fine[n], ss)
        per = {n: [] for n in candidates}
        imgs = {n: [] for n in candidates}
        for a in angles:
            gf = groove(bgf.shape, pf, width, depth, L, a, center_mm=centre)
            mask = _downsample((gf < -0.1 * depth).astype(float), ss)
            if shadows:
                win = (0, bgf.shape[0], 0, bgf.shape[1])
            else:                                       # only pixels next to the defect change
                rr, cc = np.nonzero(gf)
                win = (max(0, (rr.min() // ss - 1) * ss), min(bgf.shape[0], (rr.max() // ss + 2) * ss),
                       max(0, (cc.min() // ss - 1) * ss), min(bgf.shape[1], (cc.max() // ss + 2) * ss))
            r0, r1, c0, c1 = win
            q0, q1, s0, s1 = max(0, r0 - 1), min(bgf.shape[0], r1 + 1), max(0, c0 - 1), min(bgf.shape[1], c1 + 1)
            for n, lt in candidates.items():
                patch = _render(bgf[q0:q1, s0:s1] + gf[q0:q1, s0:s1], pf, Xf[q0:q1, s0:s1], Yf[q0:q1, s0:s1],
                                _light(lt, op), sp, cz, shadows)
                full = plain_fine[n].copy()
                full[r0:r1, c0:c1] = patch[r0 - q0:r0 - q0 + r1 - r0, c0 - s0:c0 - s0 + c1 - c0]
                img = _downsample(full, ss)
                per[n].append(_score(img, plain[n], mask, nz, a, L / p))
                imgs[n].append((img, mask))
        return plain, per, imgs

    plain, per, imgs = evaluate(w, dp)
    rows = []
    for n in candidates:
        sc = [r["score"] for r in per[n]]
        k = int(np.argmin(sc))
        rows.append({"light": n, "score": float(sc[k]), "worst_angle_deg": angles[k],
                     "score_by_angle": [float(s) for s in sc], "mean_contrast": per[n][k]["mean_contrast"],
                     "saturated": float(max(r["saturated"] for r in per[n])),
                     "black": float(max(r["black"] for r in per[n]))})
    rows.sort(key=lambda r: -r["score"])
    out_pairs = []
    if pairs and len(rows) > 1:
        top = [r["light"] for r in rows[:min(4, len(rows))]]
        for i in range(len(top)):
            for j in range(i + 1, len(top)):
                a, b = top[i], top[j]
                sep = [max(per[a][k]["score"], per[b][k]["score"]) for k in range(len(angles))]
                comb = []
                for k in range(len(angles)):
                    ia, mask = imgs[a][k]
                    ib, _ = imgs[b][k]
                    # one picture lit by both, each light at the strength that brought its own plain picture to half
                    sa = 0.5 / max(float(np.median(plain[a])), 1e-300)
                    sb = 0.5 / max(float(np.median(plain[b])), 1e-300)
                    comb.append(_score(sa * ia + sb * ib, sa * plain[a] + sb * plain[b], mask, nz, angles[k],
                                       L / p)["score"])
                out_pairs.append({"lights": [a, b], "separate": float(min(sep)),
                                  "separate_worst_angle_deg": angles[int(np.argmin(sep))],
                                  "combined": float(min(comb)),
                                  "combined_worst_angle_deg": angles[int(np.argmin(comb))]})
        out_pairs.sort(key=lambda r: -max(r["separate"], r["combined"]))
    best = rows[0]["light"]
    size_check = []
    decided = True
    if check_size and len(rows) > 1:
        for label, (ww, dd) in (("depth x0.9", (w, 0.9 * dp)), ("depth x1.1", (w, 1.1 * dp)),
                                ("width x0.9", (0.9 * w, dp)), ("width x1.1", (1.1 * w, dp))):
            if ww < 2 * p:
                continue
            _, per2, _ = evaluate(ww, dd)
            sc = {n: min(r["score"] for r in per2[n]) for n in candidates}
            b2 = max(sc, key=sc.get)
            size_check.append({"case": label, "best": b2, "score": float(sc[b2])})
            decided &= (b2 == best)
    notes = list(_NOT_MODELLED)
    notes.append("shadows cast by the surface on itself are %s" % ("computed" if shadows else "not computed"))
    if ang is None and len(rows) and rows[0]["score"] < 0.5 * max(max(r["score_by_angle"]) for r in rows):
        notes.append("no single light shows the defect well at every angle: the best light's worst angle scores %.3g "
                     "against %.3g at its best angle; consider two pictures (see pairs)"
                     % (rows[0]["score"], max(rows[0]["score_by_angle"])))
    if not decided:
        notes.append("the best light changes when the defect is 10 %% shallower, deeper, narrower or wider (%s): the "
                     "choice cannot be decided from this defect size" % ", ".join("%s: %s" % (c["case"], c["best"])
                                                                                  for c in size_check))
    if render_notes:
        notes.append("the glare lobe is narrower than the spacing of the emitters for %s: glare is seen only where "
                     "a single emitter mirrors into the camera, so those lights' glare is uneven; give them more "
                     "emitters" % ", ".join(sorted(render_notes)))
    for r in rows:
        if r["saturated"] > 0.01:
            notes.append("%s saturates %.1f %% of the picture at the exposure that puts the plain surface at half "
                         "scale" % (r["light"], 100 * r["saturated"]))
    return {"table": rows, "pairs": out_pairs, "best": best, "decided": bool(decided), "size_check": size_check,
            "angles_deg": angles, "shadows": bool(shadows), "noise": nz, "notes": notes,
            "checked": ["%d lights, %d angles, %s, camera %.0f mm above, noise %.3g of full scale"
                        % (len(rows), len(angles), surface if isinstance(surface, str) else "surface given",
                           float(camera_z_mm), nz)]}
