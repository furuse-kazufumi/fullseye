"""Dimensions of a cross-section in drawing terms: wall thickness, hole-to-hole distances, leg lengths, bend radii and
the flat length of a bent sheet.

numpy only. A section is a list of closed rings, each an (N, 2) array of (x, y) points in mm (for example the
contours of a mesh cut by a plane); the material is the area inside an odd number of rings. Every op refuses (raises
ValueError with the reason) when the section does not determine the quantity, rather than return a guess.

Ops:
  * ``section_wall_thickness(rings, *, opposite_deg=120.0, step_mm=None)``: the local wall thickness 2r of the
    largest circle inside the material that touches the boundary at each sample point and also touches an opposite
    wall (the normals at the two touching points at least ``opposite_deg`` apart); returns min and max with where.
  * ``section_holes(rings, *, round_tol=0.02)``: the round holes (inner rings that a circle fits within round_tol of
    their radius): centres, diameters, centre-to-centre distances, ligaments (edge to edge) and the smallest distance
    from each hole to the outside edge.
  * ``bent_sheet(rings, *, thickness_tol=0.05, k_factor=None)``: for a section of one bent sheet of constant
    thickness (an L, U, Z or similar profile): the thickness, each straight leg (outside length measured to the
    virtual sharp of the outer faces, inside length, and length between the bend tangents), each bend (angle, inner
    and outer radius) and, with ``k_factor``, the flat length sum(straight) + sum(angle * (R_in + K t)).
"""
from __future__ import annotations

import math

import numpy as np


# ---------------------------------------------------------------- rings
def _rings(rings, op):
    out = []
    for i, r in enumerate(rings):
        R = np.asarray(r, dtype=np.float64)
        if R.ndim != 2 or R.shape[1] != 2 or len(R) < 3:
            raise ValueError("%s: ring %d must be an (N >= 3, 2) array" % (op, i))
        if not np.all(np.isfinite(R)):
            raise ValueError("%s: ring %d has a non-finite point" % (op, i))
        if np.allclose(R[0], R[-1]):
            R = R[:-1]
        keep = np.r_[True, np.any(np.diff(R, axis=0) != 0, axis=1)]
        R = R[keep]
        if len(R) < 3:
            raise ValueError("%s: ring %d has fewer than 3 distinct points" % (op, i))
        out.append(R)
    if not out:
        raise ValueError("%s: no rings" % op)
    return out


def _area(R):
    x, y = R[:, 0], R[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _inside(pts, rings):
    """Material test (even-odd over all rings) for points (M, 2)."""
    c = np.zeros(len(pts), bool)
    for R in rings:
        x0, y0 = R[:, 0], R[:, 1]
        x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
        px, py = pts[:, 0:1], pts[:, 1:2]
        cond = (y0 > py) != (y1 > py)
        xi = (x1 - x0) * (py - y0) / np.where(y1 != y0, y1 - y0, 1) + x0
        c ^= (np.sum(cond & (px < xi), axis=1) % 2).astype(bool)
    return c


def _oriented(rings):
    """Rings oriented so that the material is on the left (outer counter-clockwise, holes clockwise)."""
    out = []
    for R in rings:
        # a point just to the left of the first edge: material there means the orientation is right
        e = R[1] - R[0]
        m = 0.5 * (R[0] + R[1])
        n = np.array([-e[1], e[0]]) / max(np.linalg.norm(e), 1e-300)
        eps = 1e-6 * max(np.ptp(R[:, 0]), np.ptp(R[:, 1]), 1e-9)
        left_in = _inside((m + eps * n)[None], rings)[0]
        out.append(R if left_in else R[::-1])
    return out


def _segments(rings):
    A = np.vstack(rings)
    B = np.vstack([np.roll(R, -1, axis=0) for R in rings])
    ring_id = np.concatenate([np.full(len(R), i) for i, R in enumerate(rings)])
    return A, B, ring_id


def _seg_dist(P, A, B):
    """Distances (M, S) from points P (M, 2) to segments A-B (S, 2) and the closest points (M, S, 2)."""
    AB = B - A
    L2 = np.sum(AB * AB, axis=1)
    t = np.clip(np.einsum("msk,sk->ms", P[:, None, :] - A[None], AB) / np.where(L2 > 0, L2, 1), 0, 1)
    Q = A[None] + t[..., None] * AB[None]
    return np.linalg.norm(P[:, None, :] - Q, axis=-1), Q


def _resample(R, step):
    """Points along the closed ring R every ~step (keeping the vertices), with the unit tangent at each."""
    pts, tans = [], []
    n = len(R)
    for i in range(n):
        a, b = R[i], R[(i + 1) % n]
        L = float(np.linalg.norm(b - a))
        k = max(1, int(math.ceil(L / step)))
        t = np.arange(k) / k
        pts.append(a + t[:, None] * (b - a))
        tans.append(np.tile((b - a) / max(L, 1e-300), (k, 1)))
    return np.vstack(pts), np.vstack(tans)


# ---------------------------------------------------------------- wall thickness
def section_wall_thickness(rings, *, opposite_deg=120.0, step_mm=None):
    """Local wall thickness along the boundary (shrinking-ball medial circles). Returns {min_mm, min_at (two
    touching points), max_mm, max_at, samples, accepted}."""
    op = "section_wall_thickness"
    rings = _oriented(_rings(rings, op))
    A, B, _ = _segments(rings)
    size = max(np.ptp(A[:, 0]), np.ptp(A[:, 1]))
    if step_mm is None:
        step_mm = size / 300
    step = float(step_mm)
    if not (math.isfinite(step) and step > 0):
        raise ValueError("%s: step_mm must be > 0" % op)
    cos_lim = math.cos(math.radians(float(opposite_deg)))
    best_min, best_max = (math.inf, None), (-math.inf, None)
    accepted = 0
    total = 0
    for R in rings:
        P, T = _resample(R, step)
        N = np.stack([-T[:, 1], T[:, 0]], 1)               # inward (material on the left)
        total += len(P)
        r = np.full(len(P), size)
        q_touch = np.zeros_like(P)
        for _ in range(60):                                  # shrinking ball
            C = P + r[:, None] * N
            D, Q = _seg_dist(C, A, B)
            D[np.linalg.norm(Q - P[:, None, :], axis=-1) < 1e-9 * size] = np.inf   # the point's own segments
            j = np.argmin(D, axis=1)
            dmin = D[np.arange(len(P)), j]
            q = Q[np.arange(len(P)), j]
            shrink = dmin < r * (1 - 1e-12)
            if not shrink.any():
                break
            v = q - P
            denom = 2 * np.einsum("ij,ij->i", v, N)
            r_new = np.where(denom > 1e-300, np.einsum("ij,ij->i", v, v) / np.where(denom > 1e-300, denom, 1), r)
            r = np.where(shrink, np.minimum(r_new, r), r)
            q_touch = np.where(shrink[:, None], q, q_touch)
        # the touching point's inward normal: from the ball centre to it, reversed
        C = P + r[:, None] * N
        nq = (C - q_touch)
        nq /= np.maximum(np.linalg.norm(nq, axis=1, keepdims=True), 1e-300)
        ok = np.einsum("ij,ij->i", N, nq) <= cos_lim
        # opposite walls: the touching points are nearly a diameter apart (a ball squeezed into a corner is not)
        ok &= np.linalg.norm(q_touch - P, axis=1) >= 2 * r * math.sin(math.radians(float(opposite_deg)) / 2) * 0.999
        ok &= r > 1e-6 * size
        accepted += int(ok.sum())
        if ok.any():
            t = 2 * r
            i = int(np.argmin(np.where(ok, t, np.inf)))
            if t[i] < best_min[0]:
                best_min = (float(t[i]), (P[i].tolist(), q_touch[i].tolist()))
            i = int(np.argmax(np.where(ok, t, -np.inf)))
            if t[i] > best_max[0]:
                best_max = (float(t[i]), (P[i].tolist(), q_touch[i].tolist()))
    if accepted == 0:
        raise ValueError("%s: no point has an opposite wall (opposite_deg %g); the section is not wall-like"
                         % (op, opposite_deg))
    return {"min_mm": best_min[0], "min_at": best_min[1], "max_mm": best_max[0], "max_at": best_max[1],
            "samples": total, "accepted": accepted, "step_mm": step}


# ---------------------------------------------------------------- holes
def _fit_circle(P):
    x, y = P[:, 0], P[:, 1]
    A = np.stack([x, y, np.ones_like(x)], 1)
    b = x * x + y * y
    s, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = s[0] / 2, s[1] / 2
    R = math.sqrt(max(s[2] + cx * cx + cy * cy, 0))
    for _ in range(20):
        d = np.hypot(x - cx, y - cy)
        J = np.stack([(cx - x) / d, (cy - y) / d, -np.ones_like(d)], 1)
        step, *_ = np.linalg.lstsq(J, -(d - R), rcond=None)
        cx, cy, R = cx + step[0], cy + step[1], R + step[2]
    d = np.hypot(x - cx, y - cy)
    return np.array([cx, cy]), float(R), float(np.max(np.abs(d - R)))


def section_holes(rings, *, round_tol=0.02):
    """Round holes and the distances between them. Returns {holes: [{centre_mm, diameter_mm, roundness_mm}],
    centre_distance_mm (H, H), ligament_mm (H, H), edge_distance_mm (H,), other_inner_rings}."""
    op = "section_holes"
    rings = _rings(rings, op)
    areas = [abs(_area(R)) for R in rings]
    outer = int(np.argmax(areas))
    holes, other = [], 0
    for i, R in enumerate(rings):
        if i == outer:
            continue
        # a hole is an inner ring with material outside it, close to it
        c, rad, dev = _fit_circle(R)
        mids = 0.5 * (R + np.roll(R, -1, axis=0))                 # the edges count too, not only the vertices
        dev = max(dev, float(np.max(np.abs(np.hypot(mids[:, 0] - c[0], mids[:, 1] - c[1]) - rad))))
        if dev <= round_tol * rad and len(R) >= 8:
            holes.append({"ring": i, "centre_mm": c.tolist(), "diameter_mm": 2 * rad, "roundness_mm": 2 * dev})
        else:
            other += 1
    H = len(holes)
    if H == 0:
        raise ValueError("%s: no round hole (an inner ring that a circle fits within round_tol)" % op)
    C = np.array([h["centre_mm"] for h in holes])
    D = np.array([h["diameter_mm"] for h in holes])
    cd = np.linalg.norm(C[:, None] - C[None], axis=-1)
    lig = cd - (D[:, None] + D[None]) / 2
    np.fill_diagonal(lig, np.nan)
    Ro = rings[outer]
    A, Bp = Ro, np.roll(Ro, -1, axis=0)
    dd, _ = _seg_dist(C, A, Bp)
    edge = dd.min(axis=1) - D / 2
    return {"holes": holes, "centre_distance_mm": cd.tolist(), "ligament_mm": lig.tolist(),
            "edge_distance_mm": edge.tolist(), "other_inner_rings": other}


# ---------------------------------------------------------------- bent sheet
def _lines_and_arcs(R, straight_tol_deg, min_line):
    """Boundary pieces of a ring in order: lines (runs of edges that do not turn by more than straight_tol_deg, or
    single edges at least min_line long) and arcs (runs of shorter edges that turn the same way)."""
    n = len(R)
    E = np.roll(R, -1, axis=0) - R
    L = np.linalg.norm(E, axis=1)
    ang = np.arctan2(E[:, 1], E[:, 0])
    turn = np.angle(np.exp(1j * (ang - np.roll(ang, 1))))       # turn into edge i from edge i-1
    tol = math.radians(straight_tol_deg)
    brk = np.abs(turn) >= tol
    if not brk.any():
        raise ValueError("bent_sheet: the ring does not turn")
    first = int(np.argmax(brk))
    runs, cur = [], [first]
    for k in range(1, n):
        e = (first + k) % n
        if brk[e]:
            runs.append(cur)
            cur = [e]
        else:
            cur.append(e)
    runs.append(cur)
    pieces = []
    for r in runs:
        if len(r) >= 2 or L[r[0]] >= min_line:
            pieces.append(["line", r])
        else:
            sgn = np.sign(turn[r[0]])
            if pieces and pieces[-1][0] == "arc" and pieces[-1][2] == sgn:
                pieces[-1][1] += r
            else:
                pieces.append(["arc", list(r), sgn])
    if len(pieces) > 1 and pieces[0][0] == "arc" and pieces[-1][0] == "arc" and pieces[0][2] == pieces[-1][2]:
        pieces[0][1] = pieces[-1][1] + pieces[0][1]
        pieces.pop()
    return [(p[0], np.array(p[1])) for p in pieces]


def bent_sheet(rings, *, thickness_tol=0.05, k_factor=None, straight_tol_deg=0.05):
    """Legs, bends and flat length of one bent sheet of constant thickness (outer ring only, no holes).

    Returns {thickness_mm, legs: [{outside_length_mm, inside_length_mm, straight_length_mm, direction_deg}],
    bends: [{angle_deg, inner_radius_mm, outer_radius_mm}], flat_length_mm (with k_factor), k_factor}."""
    op = "bent_sheet"
    rings = _rings(rings, op)
    if len(rings) != 1:
        raise ValueError("%s: a bent sheet section is one ring (got %d)" % (op, len(rings)))
    R = rings[0]
    if _area(R) < 0:
        R = R[::-1]
    size = max(np.ptp(R[:, 0]), np.ptp(R[:, 1]))
    wt = section_wall_thickness([R], opposite_deg=150.0, step_mm=size / 150)
    t = wt["min_mm"]
    if wt["max_mm"] > t * (1 + thickness_tol) + 1e-9:
        raise ValueError("%s: the wall thickness varies from %.4g to %.4g mm (more than thickness_tol); not one sheet "
                         "of constant thickness" % (op, wt["min_mm"], wt["max_mm"]))
    pieces = _lines_and_arcs(R, straight_tol_deg, 0.9 * t)
    lines, arcs = [], []
    for kind, idx in pieces:
        pts = np.vstack([R[idx], R[(idx[-1] + 1) % len(R)][None]])
        if kind == "line":
            d = pts[-1] - pts[0]
            lines.append({"p0": pts[0], "p1": pts[-1], "len": float(np.linalg.norm(d)), "dir": d / np.linalg.norm(d)})
        else:
            c, rad, dev = _fit_circle(pts)
            if dev > 0.05 * rad + 1e-9:
                raise ValueError("%s: a curved run of the boundary is not a circular arc (deviation %.3g mm)"
                                 % (op, dev))
            a0 = math.atan2(*(pts[0] - c)[::-1])
            a1 = math.atan2(*(pts[-1] - c)[::-1])
            sweep = abs(math.degrees(math.atan2(math.sin(a1 - a0), math.cos(a1 - a0))))
            arcs.append({"centre": c, "radius": rad, "sweep_deg": sweep, "p0": pts[0], "p1": pts[-1]})
    # pair each arc with a concentric arc: inner and outer radius of one bend
    bends, used = [], set()
    for i, a in enumerate(arcs):
        if i in used:
            continue
        best = None
        for j, b in enumerate(arcs):
            if j == i or j in used:
                continue
            if np.linalg.norm(a["centre"] - b["centre"]) <= max(0.05 * t, 1e-6 * (a["radius"] + b["radius"])):
                if abs(abs(a["radius"] - b["radius"]) - t) <= thickness_tol * t + 1e-9:
                    best = j
                    break
        if best is None:
            # a bend with a sharp inner corner: the inner radius is 0 when the outer radius equals the thickness
            if abs(a["radius"] - t) <= thickness_tol * t:
                bends.append({"angle_deg": a["sweep_deg"], "inner_radius_mm": 0.0, "outer_radius_mm": a["radius"],
                              "centre": a["centre"]})
                used.add(i)
                continue
            raise ValueError("%s: an arc of radius %.4g mm has no concentric partner one thickness away"
                             % (op, a["radius"]))
        b = arcs[best]
        used |= {i, best}
        ri, ro = sorted((a["radius"], b["radius"]))
        bends.append({"angle_deg": 0.5 * (a["sweep_deg"] + b["sweep_deg"]), "inner_radius_mm": ri,
                      "outer_radius_mm": ro, "centre": 0.5 * (a["centre"] + b["centre"])})
    # legs: pair parallel lines one thickness apart, facing each other
    legs, lused = [], set()
    for i, a in enumerate(lines):
        if i in lused:
            continue
        for j, b in enumerate(lines):
            if j <= i or j in lused:
                continue
            if abs(abs(float(a["dir"] @ b["dir"])) - 1) > 1e-3:
                continue
            nrm = np.array([-a["dir"][1], a["dir"][0]])
            sep = abs(float((b["p0"] - a["p0"]) @ nrm))
            if abs(sep - t) <= thickness_tol * t + 1e-9:
                # overlap along the direction
                u = a["dir"]
                ia = sorted([float(a["p0"] @ u), float(a["p1"] @ u)])
                ib = sorted([float(b["p0"] @ u), float(b["p1"] @ u)])
                if min(ia[1], ib[1]) - max(ia[0], ib[0]) > 0:
                    legs.append({"a": a, "b": b, "dir": u, "nrm": nrm})
                    lused |= {i, j}
                    break
    if len(legs) < 2 or len(bends) != len(legs) - 1:
        raise ValueError("%s: found %d legs and %d bends; not a chain of straight legs joined by bends"
                         % (op, len(legs), len(bends)))
    # the outside length of a leg: from the virtual sharp of the outer faces at each joined bend to the end face
    res_legs = []
    for leg in legs:
        u = leg["dir"]
        a, b = leg["a"], leg["b"]
        sa = sorted([float(a["p0"] @ u), float(a["p1"] @ u)])
        sb = sorted([float(b["p0"] @ u), float(b["p1"] @ u)])
        res_legs.append({"leg": leg, "a_span": sa, "b_span": sb})
    for rl in res_legs:
        leg = rl["leg"]
        u, nrm = leg["dir"], leg["nrm"]
        ends = []
        for bd in bends:
            c = bd["centre"]
            # a bend joins this leg when its centre is one inner radius from one face and one outer radius from the
            # other, near an end of the leg
            da = abs(float((c - leg["a"]["p0"]) @ nrm))
            db = abs(float((c - leg["b"]["p0"]) @ nrm))
            span = rl["a_span"] + rl["b_span"]
            along = float(c @ u)
            near_end = min(abs(along - min(span)), abs(along - max(span))) <= bd["outer_radius_mm"] + t
            if near_end and abs(min(da, db) - bd["inner_radius_mm"]) <= thickness_tol * t + 1e-6 and \
                    abs(max(da, db) - bd["outer_radius_mm"]) <= thickness_tol * t + 1e-6:
                ends.append(bd)
        rl["bends"] = ends
    # virtual sharps: intersection of the outer face lines of two legs joined by a bend
    for rl in res_legs:
        leg = rl["leg"]
        outs, ins = [], []
        for bd in rl["bends"]:
            c = bd["centre"]
            fa = abs(float((c - leg["a"]["p0"]) @ leg["nrm"]))
            outer = leg["a"] if fa > abs(float((c - leg["b"]["p0"]) @ leg["nrm"])) else leg["b"]
            inner = leg["b"] if outer is leg["a"] else leg["a"]
            # partner leg
            partner = [r2 for r2 in res_legs if r2 is not rl and any(b2 is bd for b2 in r2["bends"])]
            if not partner:
                continue
            pl = partner[0]["leg"]
            pfa = abs(float((c - pl["a"]["p0"]) @ pl["nrm"]))
            pouter = pl["a"] if pfa > abs(float((c - pl["b"]["p0"]) @ pl["nrm"])) else pl["b"]
            pinner = pl["b"] if pouter is pl["a"] else pl["a"]
            outs.append(_line_x(outer, pouter))
            ins.append(_line_x(inner, pinner))
        rl["vs_out"], rl["vs_in"] = outs, ins
    result_legs = []
    for rl in res_legs:
        leg = rl["leg"]
        u = leg["dir"]
        # far end: the end of the faces away from the bends (an end face), else another bend
        pts_out = [p @ u for p in rl["vs_out"]]
        pts_in = [p @ u for p in rl["vs_in"]]
        span = rl["a_span"] + rl["b_span"]
        lo, hi = min(span), max(span)
        if len(pts_out) == 2:
            out_len = abs(pts_out[0] - pts_out[1])
            in_len = abs(pts_in[0] - pts_in[1])
        elif len(pts_out) == 1:
            far = hi if abs(hi - pts_out[0]) > abs(lo - pts_out[0]) else lo
            out_len = abs(far - pts_out[0])
            in_len = abs(far - pts_in[0])
        else:
            raise ValueError("%s: a leg is joined to no bend" % op)
        a_len = rl["a_span"][1] - rl["a_span"][0]
        b_len = rl["b_span"][1] - rl["b_span"][0]
        straight = 0.5 * (a_len + b_len)
        result_legs.append({"outside_length_mm": float(out_len), "inside_length_mm": float(in_len),
                            "straight_length_mm": float(straight),
                            "direction_deg": float(math.degrees(math.atan2(u[1], u[0])) % 180.0)})
    out = {"thickness_mm": float(t), "legs": result_legs,
           "bends": [{"angle_deg": b["angle_deg"], "inner_radius_mm": b["inner_radius_mm"],
                      "outer_radius_mm": b["outer_radius_mm"]} for b in bends],
           "k_factor": k_factor, "flat_length_mm": None}
    if k_factor is not None:
        k = float(k_factor)
        if not (0.0 <= k <= 1.0):
            raise ValueError("%s: k_factor must be in [0, 1]" % op)
        # straight parts between the bend tangents on the inner face, plus the bend allowances
        flat = 0.0
        for lg in result_legs:
            flat += lg["straight_length_mm"]
        for b in bends:
            flat += math.radians(b["angle_deg"]) * (b["inner_radius_mm"] + k * t)
        out["flat_length_mm"] = float(flat)
    return out


def _line_x(f1, f2):
    p, r = f1["p0"], f1["dir"]
    q, s = f2["p0"], f2["dir"]
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12:
        raise ValueError("bent_sheet: two joined legs are parallel")
    t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
    return p + t * r
