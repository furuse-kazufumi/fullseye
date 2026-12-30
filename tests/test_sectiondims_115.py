"""sectiondims: wall thickness, holes and bent-sheet dimensions of a cross-section, checked against sections built
from formulas (closed-form thickness, hole positions, leg lengths, bend radii and flat length)."""
import json
import math

import numpy as np
import pytest

import sectiondims as S


def rounded_rect(w, h, r, step=0.2, centre=(0.0, 0.0)):
    pts = []
    cx, cy = centre
    corners = [(w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180),
               (w / 2 - r, -h / 2 + r, 270)]
    for (x, y, a0), (x2, y2, _) in zip(corners, corners[1:] + corners[:1]):
        m = max(4, int(math.ceil(math.pi / 2 * r / step))) if r > 0 else 1
        for k in range(m):
            a = math.radians(a0 + 90 * k / m)
            pts.append((cx + x + r * math.cos(a), cy + y + r * math.sin(a)))
        a = math.radians(a0 + 90)
        p0 = np.array([cx + x + r * math.cos(a), cy + y + r * math.sin(a)])
        p1 = np.array([cx + x2 + r * math.cos(a), cy + y2 + r * math.sin(a)])
        n = max(1, int(math.ceil(np.linalg.norm(p1 - p0) / step)))
        for k in range(n):
            pts.append(tuple(p0 + (p1 - p0) * k / n))
    return np.array(pts)


def circle(c, r, n=360):
    a = 2 * np.pi * np.arange(n) / n
    return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], 1)


def bent_sheet_ring(straights, bends_deg, t, r_in, step=0.1, phi0=0.0):
    """A bent sheet from its mid-surface: straight flat lengths, signed bend angles (degrees), inner radius."""
    rm = r_in + t / 2
    pts, nrm = [], []
    p = np.zeros(2)
    phi = phi0
    for i, s in enumerate(straights):
        d = np.array([math.cos(phi), math.sin(phi)])
        n = max(2, int(math.ceil(s / step)))
        for k in range(n):
            pts.append(p + d * s * k / n)
            nrm.append(np.array([-d[1], d[0]]))
        p = p + d * s
        if i < len(bends_deg):
            th = math.radians(bends_deg[i])
            sg = 1 if th > 0 else -1
            c = p + sg * rm * np.array([-d[1], d[0]])
            m = max(8, int(math.ceil(abs(th) * rm / step)))
            for k in range(m):
                a = phi - sg * math.pi / 2 + th * k / m
                pts.append(c + rm * np.array([math.cos(a), math.sin(a)]))
                tg = np.array([-math.sin(a), math.cos(a)]) * sg
                nrm.append(np.array([-tg[1], tg[0]]))
            phi += th
            p = c + rm * np.array([math.cos(phi - sg * math.pi / 2), math.sin(phi - sg * math.pi / 2)])
    d = np.array([math.cos(phi), math.sin(phi)])
    pts.append(p)
    nrm.append(np.array([-d[1], d[0]]))
    M, N = np.array(pts), np.array(nrm)
    ring = np.vstack([M - N * t / 2, M[-1], (M + N * t / 2)[::-1], M[0]])
    out, inn = [], []
    for i, s in enumerate(straights):
        o = ii = s
        for j in (i - 1, i):
            if 0 <= j < len(bends_deg):
                h = abs(math.radians(bends_deg[j])) / 2
                o += (r_in + t) * math.tan(h)
                ii += r_in * math.tan(h)
        out.append(o)
        inn.append(ii)
    flat = lambda k: sum(straights) + sum(abs(math.radians(b)) * (r_in + k * t) for b in bends_deg)
    return ring, out, inn, flat


def _turn(R, ang, shift):
    c, s = math.cos(ang), math.sin(ang)
    return R @ np.array([[c, s], [-s, c]]) + shift


def test_wall_thickness_tube_and_taper():
    outer = rounded_rect(40, 30, 5)
    inner = rounded_rect(36, 26, 3)[::-1]
    r = S.section_wall_thickness([outer, inner])
    assert abs(r["min_mm"] - 2) <= 2e-3 and abs(r["max_mm"] - 2) <= 2e-3
    # a strip whose thickness grows from 1 to 3 mm over 40 mm: the largest circles that touch both long walls and
    # stay inside the end faces have diameters cos(a) / (1 - cos(a) / 40) at the thin end and
    # 3 cos(a) / (1 + cos(a) / 40) at the thick end (a: the wall's slope angle)
    strip = np.array([[0, -0.5], [40, -1.5], [40, 1.5], [0, 0.5]], float)
    r = S.section_wall_thickness([strip], step_mm=0.05, noise_mm=0.)
    ca = math.cos(math.atan(1 / 40))
    assert r["min_mm"] == pytest.approx(ca / (1 - ca / 40), abs=0.01)
    assert r["max_mm"] == pytest.approx(3 * ca / (1 + ca / 40), abs=0.01)
    assert np.mean(r["min_at"], axis=0)[0] < 1.0 and np.mean(r["max_at"], axis=0)[0] > 38.0
    # turned, moved and the ring order changed: the same answers
    r2 = S.section_wall_thickness([_turn(inner, 0.7, (100, -30)), _turn(outer, 0.7, (100, -30))])
    r1 = S.section_wall_thickness([outer, inner])
    assert r2["min_mm"] == pytest.approx(r1["min_mm"], abs=2e-3)
    assert r2["max_mm"] == pytest.approx(r1["max_mm"], abs=2e-3)


def test_holes():
    plate = np.array([[-40, -20], [40, -20], [40, 20], [-40, 20]], float)
    h1, h2, h3 = circle((-20, 0), 5)[::-1], circle((15, 5), 4)[::-1], circle((30, -10), 3, n=12)[::-1]
    r = S.section_holes([plate, h1, h2, h3])
    d = sorted(h["diameter_mm"] for h in r["holes"])
    assert [h["roundness_resolved"] for h in r["holes"]] == [True, True, False]
    assert d == pytest.approx([6, 8, 10], rel=1e-9)
    cd = np.array(r["centre_distance_mm"])
    assert cd[0, 1] == pytest.approx(math.hypot(35, 5), rel=1e-9)
    lig = np.array(r["ligament_mm"])
    assert lig[0, 1] == pytest.approx(math.hypot(35, 5) - 9, rel=1e-9)
    assert sorted(r["edge_distance_mm"]) == pytest.approx([7, 11, 15], rel=1e-9)
    json.loads(json.dumps(r))
    with pytest.raises(ValueError, match="no round hole"):
        S.section_holes([plate])


@pytest.mark.parametrize("straights,bends,t,ri", [([30, 20], [90], 2, 3), ([20, 30, 20], [90, -90], 3, 1),
                                                   ([30, 25], [120], 2, 4), ([30, 25], [45], 1, 0.5)])
def test_bent_sheet_matches_closed_form(straights, bends, t, ri):
    ring, out, inn, flat = bent_sheet_ring(straights, bends, t, ri)
    for R in (ring, np.roll(_turn(ring, 1.1, (-50, 20)), 37, axis=0)):
        r = S.bent_sheet([R], k_factor=0.4)
        assert r["thickness_mm"] == pytest.approx(t, rel=2e-3)
        assert sorted(l["outside_length_mm"] for l in r["legs"]) == pytest.approx(sorted(out), abs=2e-3)
        assert sorted(l["inside_length_mm"] for l in r["legs"]) == pytest.approx(sorted(inn), abs=2e-3)
        assert sorted(l["straight_length_mm"] for l in r["legs"]) == pytest.approx(sorted(straights), abs=2e-3)
        assert len(r["bends"]) == len(straights) - 1
        for b in r["bends"]:
            assert b["inner_radius_mm"] == pytest.approx(ri, abs=2e-3 * max(ri, 1))
            assert b["outer_radius_mm"] == pytest.approx(ri + t, abs=2e-3 * (ri + t))
        assert sorted(b["angle_deg"] for b in r["bends"]) == pytest.approx(sorted(abs(x) for x in bends), abs=0.05)
        assert r["flat_length_mm"] == pytest.approx(flat(0.4), abs=2e-3)


def test_bent_sheet_refuses():
    strip = np.array([[0, -0.5], [40, -1.5], [40, 1.5], [0, 0.5]], float)
    with pytest.raises(ValueError, match="thickness varies"):
        S.bent_sheet([strip])
    ring, *_ = bent_sheet_ring([30, 20], [90], 2, 3)
    with pytest.raises(ValueError, match="one ring"):
        S.bent_sheet([ring, circle((10, 10), 1)])
    flat_bar = np.array([[0, 0], [50, 0], [50, 2], [0, 2]], float)
    with pytest.raises(ValueError, match="legs"):
        S.bent_sheet([flat_bar])
    with pytest.raises(ValueError, match="k_factor"):
        S.bent_sheet([ring], k_factor=1.5)
    with pytest.raises(ValueError, match="non-finite"):
        S.section_wall_thickness([np.array([[0, 0], [1, np.nan], [1, 1]])])
