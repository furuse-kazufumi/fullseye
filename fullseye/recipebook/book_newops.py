"""Coverage recipes for the operators the first recipe round reported missing (2026-11-03).

Each item of the MISSING_OPS lists of book_2d / book_3d / book_measure / book_optics was checked across
every layer first (2-D registry and its HALCON aliases, every ledger, the ``fullseye`` facade, plain
module functions, ``opsearch.search_ops`` with synonyms). Most of them **existed** under another name
or vocabulary; those get a recipe here that uses the existing op:

* watershed basins, one label per object      -> ``hierarchical_watershed`` (segmentation, ``basins`` / ``n_basins``)
* watersheds_marker with a mask               -> ``blob_split`` (blob: labels = the mask, seeds = the markers,
                                                  priority high-first, so pass the inverted landscape)
* polar unwrap about a given centre / radii   -> ``polar_unwrap`` (3d: ``center=(row, col)``, ``r_in``, ``r_out``)
* grey volume -> binary volume                 -> ``vol_threshold`` (2-D registry, sort ``volume``; ``a`` is the level)
* TDOA + mic spacing -> bearing                -> ``tdoa_bearing`` (drive: GCC delay and asin(cΔt/d) in one op)
* PSD peak of surface_psd's pairs             -> ``spectral_stats`` (optics: ``peak_nm`` is the x of the peak in
                                                  the unit of the pairs' first column — here cycles/length)

Three were really missing and were added in the same change (their recipes need the regenerated
OP_GRAPH / docs/ops to pass the "op is in OP_GRAPH" and family checks):

* ``fit_circle_xld`` (shape2d)        — circle per XLD contour: row, col, radius (HALCON fit_circle_contour_xld)
* ``wave_dominant_frequency`` (math)  — strongest non-DC 2-D FFT peak: cycles/px, period, angle
* ``find_surface_pose`` (3d)          — ppf.py was on the facade only; now a ledger op ``points × points -> pose``

Samples carry the ``nw_`` prefix; every one is synthetic with a closed-form answer.
"""
from __future__ import annotations

import math

import numpy as np

from fullseye.recipebook.common import rng


# =================================================================================================
# samples
# =================================================================================================
def _coverage_disk(n, discs, sub=8):
    """Grey image of discs drawn by sub-pixel coverage (the edge greys carry the true boundary)."""
    yy, xx = np.mgrid[0:n, 0:n]
    off = (np.arange(sub) + 0.5) / sub - 0.5
    img = np.zeros((n, n))
    for (cy, cx, r, level) in discs:
        cov = np.zeros((n, n))
        for dy in off:
            for dx in off:
                cov += ((yy + dy - cy) ** 2 + (xx + dx - cx) ** 2 <= r * r)
        img = np.maximum(img, level * cov / (sub * sub))
    return img


def nw_bore(variant: int):
    """A round bore / washer (bright disc on dark), drawn by coverage. Truth = centre (row, col), radius."""
    cy, cx, r = (50.3, 44.6, 20.5) if variant == 0 else (41.7, 52.2, 14.25)
    img = 0.15 + 0.7 * _coverage_disk(96, [(cy, cx, r, 1.0)])
    return {"value": img, "aux": {}, "truth": {"row": cy, "col": cx, "radius": r}}


def nw_touching(variant: int):
    """k = 3 + variant touching discs r = 10 px, 16 px apart on one row (they merge into one component)."""
    k = 3 + int(variant)
    n = 96
    yy, xx = np.mgrid[0:n, 0:n]
    m = np.zeros((n, n), bool)
    for i in range(k):
        m |= (yy - 48) ** 2 + (xx - (16 + 16 * i)) ** 2 <= 10 ** 2
    img = np.where(m, 0.8, 0.15) + 0.01 * rng(variant, 61).standard_normal((n, n))
    return {"value": np.clip(img, 0.0, 1.0), "aux": {}, "truth": {"count": k}}


def nw_two_grey_parts(variant: int):
    """Two touching parts of different grey (0.45 / 0.85) on 0.1: one mask, two markers.

    Left part = rectangle rows 20..59, cols 10..(c-1); right part = rectangle cols c..(c+w-1); the
    marker of each is a 3x3 patch in its middle. Truth = total mask area and Σ label·area for labels
    1 (left) and 2 (right) — a watershed restricted to the mask keeps the background at 0.
    """
    c = 34 + 6 * int(variant)
    w = 22 - 4 * int(variant)
    img = np.full((80, 80), 0.1)
    img[20:60, 10:c] = 0.45
    img[20:60, c:c + w] = 0.85
    markers = np.zeros((80, 80), np.int32)
    markers[38:41, (10 + c) // 2 - 1:(10 + c) // 2 + 2] = 1
    markers[38:41, c + w // 2 - 1:c + w // 2 + 2] = 2
    a1, a2 = 40 * (c - 10), 40 * w
    return {"value": img, "aux": {"markers": markers},
            "truth": {"area": float(a1 + a2), "weighted": float(a1 + 2 * a2), "n": 2}}


def nw_offcentre_ring(variant: int):
    """A thin bright ring (Gaussian profile, σ 1.5 px) of radius R about an off-centre point.

    Truth = the column of the unwrapped image (r_in 10, r_out 40, 61 radii -> 0.5 px per column) where
    the ring lies: (R − 10) / 0.5.
    """
    cy, cx, R = (70.0, 52.0, 25.0) if variant == 0 else (58.0, 71.0, 31.0)
    yy, xx = np.mgrid[0:128, 0:128]
    img = 0.1 + 0.8 * np.exp(-((np.hypot(yy - cy, xx - cx) - R) ** 2) / (2 * 1.5 ** 2))
    return {"value": img, "aux": {"center": [cy, cx]}, "truth": {"ring_col": (R - 10.0) / 0.5}}


def nw_grey_spheres(variant: int):
    """Spheres (r 4 voxels) on a 0.1 background: bright ones 0.8 and dim ones 0.4.

    vol_count binarises at a fixed 0.5 and sees only the bright ones; thresholding at 0.25 first
    counts all of them. Truth = all spheres (3 + variant).
    """
    centres = [(8, 0.8), (20, 0.4), (32, 0.8)] + ([(44, 0.4)] if variant else [])
    zz, yy, xx = np.mgrid[0:24, 0:24, 0:52]
    v = np.full((24, 24, 52), 0.1)
    for c, b in centres:
        v[(zz - 12) ** 2 + (yy - 12) ** 2 + (xx - c) ** 2 <= 16] = b
    v = np.clip(v + 0.02 * rng(variant, 62).standard_normal(v.shape), 0.0, 1.0)
    return {"value": v, "aux": {}, "truth": {"count": len(centres)}}


def _frac_delay(x, s):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x))
    return np.fft.irfft(X * np.exp(-2j * np.pi * f * s), len(x))


def nw_hand_and_camera(variant: int):
    """A robot hand turned about z over its base (mm, quaternion wxyz) and a camera mounted beside it.

    Truth = the camera in the base, by hand: x = tx + a cos θ − b sin θ, y = ty + a sin θ + b cos θ, z = tz + c.
    """
    theta = math.radians(90.0 if variant == 0 else -35.0)
    tx, ty, tz = (100.0, 200.0, 300.0) if variant == 0 else (420.0, -80.0, 250.0)
    a, b, c = 60.0, 15.0, 40.0
    hand = np.array([math.cos(theta / 2), 0.0, 0.0, math.sin(theta / 2), tx, ty, tz])
    mount = np.eye(4)
    mount[:3, 3] = a, b, c
    return {"value": hand, "aux": {"mount": mount},
            "truth": {"x": tx + a * math.cos(theta) - b * math.sin(theta), "y": ty + a * math.sin(theta) + b * math.cos(theta), "z": tz + c}}


def nw_mic_pair(variant: int):
    """Broadband source at a known bearing θ, two mics d = 0.2 m apart, 48 kHz, c = 343 m/s.

    The right channel is the left delayed by Δt = d sin θ / c (fractional delay in the frequency
    domain) — truth = θ (deg) and Δt (s).
    """
    theta = 25.0 if variant == 0 else -40.0
    fs, d, c = 48000.0, 0.2, 343.0
    src = rng(variant, 63).standard_normal(4096)
    dt = d * math.sin(math.radians(theta)) / c
    left = src
    right = _frac_delay(src, dt * fs)
    return {"value": left, "aux": {"right": right, "fs": fs, "d": d},
            "truth": {"bearing_deg": theta, "delay": dt}}


def nw_feed_marks(variant: int):
    """A turned / milled surface: feed marks of wavelength λ (mm) plus fine roughness, dx = 0.01 mm.

    Truth = the PSD peak spatial frequency q = 1/λ (cycles/mm) and λ itself.
    """
    lam = 0.08 if variant == 0 else 0.125
    dx = 0.01
    yy, xx = np.mgrid[0:128, 0:128]
    z = 0.5e-3 * np.sin(2 * np.pi * xx * dx / lam) + 0.02e-3 * rng(variant, 64).standard_normal((128, 128))
    return {"value": z, "aux": {"dx": dx}, "truth": {"q_peak": 1.0 / lam, "wavelength": lam}}


def nw_grating(variant: int):
    """Stripes cos(2π(x cosθ + y sinθ)/p) — truth = θ (deg) and p (px)."""
    theta, p = (30.0, 8.0) if variant == 0 else (115.0, 11.0)
    th = math.radians(theta)
    yy, xx = np.mgrid[0:64, 0:64]
    img = 0.5 + 0.4 * np.cos(2 * np.pi * (xx * math.cos(th) + yy * math.sin(th)) / p)
    img = np.clip(img + 0.02 * rng(variant, 65).standard_normal(img.shape), 0.0, 1.0)
    return {"value": img, "aux": {}, "truth": {"angle_deg": theta, "period": p}}


def _rot(axis, deg):
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    t = math.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def nw_bracket_scene(variant: int):
    """Model = an L-bracket with a boss (no rotational symmetry); scene = the same part moved by a known
    (R, t), 10 % of its points dropped, 0.005 noise, 40 clutter points 3 units above, order shuffled.
    Truth = (R, t).

    ★Honest scope (2026-11-03 probes): the scene reuses the model's own sampling. With 30 % of this coarse
    model dropped, or with a scene resampled independently on the same surfaces, the point-to-point ICP
    refinement slides on the plates: 1-3 deg / 0.03-0.07 translation error (the model spacing, 0.33-0.5).
    A denser model of the same part (372 points) made the vote flip to a 170-175 deg wrong pose and took
    13-17 s — reported as a finding on ppf, not hidden by this sample."""
    g = np.linspace(0.0, 1.0, 7)
    base = np.array([[x * 3.0, y * 2.0, 0.0] for x in g for y in g])
    wall = np.array([[0.0, y * 2.0, z * 1.5] for y in g for z in g[1:]])
    th = np.linspace(0.0, 2 * np.pi, 16, endpoint=False)
    boss = np.array([[2.2 + 0.35 * math.cos(a), 0.6 + 0.35 * math.sin(a), z] for a in th for z in (0.3, 0.6, 0.9)])
    model = np.vstack([base, wall, boss])
    R, t = ((_rot((0.0, 0.0, 1.0), 35.0), np.array([0.5, -0.3, 0.2])) if variant == 0
            else (_rot((1.0, 1.0, 0.3), 65.0), np.array([-0.4, 0.8, 0.1])))
    g2 = rng(variant, 66)
    keep = g2.permutation(len(model))[: int(round(0.9 * len(model)))]
    scene = model[keep] @ R.T + t + 0.005 * g2.standard_normal((len(keep), 3))
    scene = np.vstack([scene, g2.uniform(-1.0, 4.0, (40, 3)) + np.array([0.0, 0.0, 3.0])])
    scene = scene[g2.permutation(len(scene))]
    return {"value": model, "aux": {"scene": scene},
            "truth": {"tx": float(t[0]), "ty": float(t[1]), "tz": float(t[2]),
                      "r00": float(R[0, 0]), "r12": float(R[1, 2])}}


# ---- 2026-11-04 統合: D1 / D4 / D2 の族(acceptance / matchreg / symbol)に 1 本ずつ ------------------
def nw_probe_sphere(variant: int):
    """VDI/VDE 2634-2 の探針の球(呼び径 25 mm)を、半径方向の雑音 σ だけを足した点群で撮る。

    中心は z = 800 mm 付近、400 点。真値: PS(大きさの誤差)= 0、PF(形状の誤差 = 半径の幅)は雑音の
    幅で決まり σ の数倍以内(上限 8σ)。雑音 0 なら両方 0(閉形式)。

    門は ``between`` で真値の幅をそのまま渡す(2026-11-05 敵対的検証 第 2 巡 D3): 以前は
    ``approx pf_max ± 0.16`` で、雑音 0 の variant 0 は PF 0〜0.32 mm を、σ = 0.02 の variant 1 は
    16σ まで通していた(主張の 8σ の 2 倍)。いまは

    * PS: 雑音 0 は ±1e-9(閉形式の 0)、σ = 0.02 は ±0.5σ(PS の標準偏差は 2σ/√400 = 0.1σ の 5 倍)。
    * PF: 雑音 0 は [0, 1e-9]、σ = 0.02 は [2σ, 8σ](400 点の幅は約 5.8σ。下限は「雑音を測った」
      こと、上限は主張の 8σ)。
    """
    sigma = 0.0 if variant == 0 else 0.02
    g = rng(variant, 67)
    u = g.standard_normal((400, 3))
    u /= np.linalg.norm(u, axis=1)[:, None]
    centre = np.array([3.0, -2.0, 800.0]) if variant == 0 else np.array([-40.0, 25.0, 760.0])
    pts = centre + u * (12.5 + sigma * g.standard_normal((400, 1)))
    ps_tol = 0.5 * sigma if sigma > 0.0 else 1e-9
    return {"value": pts, "aux": {"diameter": 25.0},
            "truth": {"ps": 0.0, "ps_lo": -ps_tol, "ps_hi": ps_tol,
                      "pf_min": 2.0 * sigma, "pf_max": max(8.0 * sigma, 1e-9)}}


def nw_shifted_pair(variant: int):
    """滑らかな模様と、それを既知の (dy, dx) だけずらした像(3 次スプラインの補間)。

    真値: register_ecc(並進)の warp の平行移動 = (dx, dy)(列が先、``warp[0, 2]`` = dx)。
    """
    from scipy import ndimage as ndi
    dy, dx = (2.3, -1.7) if variant == 0 else (-3.1, 0.8)
    base = ndi.gaussian_filter(rng(variant, 68).random((96, 96)), 3.0)
    base = (base - base.min()) / np.ptp(base)
    moving = ndi.shift(base, (dy, dx), order=3, mode="nearest")
    return {"value": base, "aux": {"moving": moving}, "truth": {"dx": dx, "dy": dy}}


def nw_ean13_label(variant: int):
    """EAN-13(JAN)のラベルを描画したもの(モジュール 4 px、variant 1 は 7 度傾けて雑音を足す)。

    真値 = 符号化した 13 桁(検査数字は encode_barcode1d が付ける)。
    """
    import barcode1d
    import symrender
    digits = "490123456789" if variant == 0 else "453987654321"
    sym = barcode1d.encode_barcode1d(digits, "ean13")
    img = symrender.render_symbol(sym, 4.0, rotate_deg=0.0 if variant == 0 else 7.0)
    if variant:
        img = np.clip(img + 0.02 * rng(variant, 69).standard_normal(img.shape), 0.0, 1.0)
    return {"value": img, "aux": {}, "truth": {"text": sym["text"]}}


def nw_stereo_shift(variant: int):
    """滑らかな模様の右画像と、それを一様な視差 d だけずらした左画像(d = 5 / 3 px)。

    真値 = 視差 d(左の画素 (r, c) は右の (r, c - d) に写る)。
    """
    from scipy import ndimage as ndi
    d = 5.0 if variant == 0 else 3.0
    right = ndi.gaussian_filter(rng(variant, 70).random((64, 96)), 1.2)
    right = (right - right.min()) / np.ptp(right)
    rr, cc = np.mgrid[0:64, 0:96].astype(float)
    left = ndi.map_coordinates(right, [rr, cc - d], order=1, mode="nearest")
    return {"value": left, "aux": {"right": right}, "truth": {"disparity": d}}


def nw_two_parts_gap(variant: int):
    """Two scanned parts whose facing faces are ``gap`` apart (x = 1 and x = 1 + gap), with 6 flying points
    in the gap that belong to part A's scan. Truth = the face-to-face gap (0.3 / 0.2 m)."""
    gap = 0.3 if variant == 0 else 0.2
    r = rng(variant, 71)
    part_a = np.r_[np.c_[np.ones(400), r.random((400, 2))], r.random((1600, 3))]
    fly_yz = np.array([[0.2, 0.2], [0.2, 0.8], [0.5, 0.5], [0.8, 0.2], [0.8, 0.8], [0.5, 0.15]])
    fly = np.c_[1.0 + gap * (0.45 + 0.1 * r.random(6)), fly_yz]
    part_b = np.r_[np.c_[np.full(400, 1.0 + gap), r.random((400, 2))], r.random((800, 3)) + [1.0 + gap, 0, 0]]
    return {"value": np.r_[part_a, fly], "aux": {"b": part_b}, "truth": {"gap": gap}}


def nw_road_alignment(variant: int):
    """A straight two-lane road along +x (samples every 0.5 m): grade g, crossfall c. Truth = the slope of the
    left lane, atan(√(g² + c²)) in degrees (the lane is a plane: z = g·x − c·y)."""
    g, c = (0.06, 0.02) if variant == 0 else (0.09, 0.025)
    s = np.arange(0.0, 40.01, 0.5)
    road = {"x": s, "y": np.zeros_like(s), "z": g * s, "s": s}
    return {"value": road, "aux": {"crossfall": c},
            "truth": {"slope_deg": math.degrees(math.atan(math.hypot(g, c)))}}


def nw_heightmap_camera(variant: int):
    """A tilted plane z = c0 + a·x + b·y (5 cm cells, 10 m × 8 m) under a camera looking straight down from 1.8 m.

    The nadir camera frame is a reflection and a shift of the world, so the back-projected points lie on a plane
    whose normal makes the same angle with the optical axis as the world plane with the vertical.
    Truth = |n_z| = 1/√(1 + a² + b²)."""
    a, b, c0 = (0.08, -0.03, 0.2) if variant == 0 else (-0.05, 0.11, 0.4)
    yy, xx = np.mgrid[0:160, 0:200]
    x, y = (xx + 0.5) * 0.05, (yy + 0.5) * 0.05
    R = np.diag([1.0, -1.0, -1.0])                                     # 真下を向く(OpenCV の軸)
    C = np.array([5.0, 4.0, 1.8 + c0 + a * 5.0 + b * 4.0])
    return {"value": c0 + a * x + b * y, "aux": {"pose": (R, -R @ C),
                                                 "K": np.array([[60.0, 0.0, 63.5], [0.0, 60.0, 47.5], [0.0, 0.0, 1.0]])},
            "truth": {"cos_tilt": 1.0 / math.sqrt(1.0 + a * a + b * b)}}


def nw_lane_stop(variant: int):
    """Two lane boundaries and a BEV stop line plus five legally spaced Japanese zebra stripes."""
    stop_s = 7.0 if variant == 0 else 9.0
    res, h, w = 0.05, 301, 101
    H = np.array([[res, 0.0, -2.5], [0.0, -res, 15.0], [0.0, 0.0, 1.0]])
    rows, cols = np.mgrid[0:h, 0:w]
    q = np.stack([cols, rows, np.ones_like(rows)], -1) @ H.T
    x, y = q[..., 0], q[..., 1]
    labels = np.zeros((h, w), np.int16)
    labels[(np.abs(y - stop_s) <= 0.15) & (np.abs(x) <= 1.60)] = 1
    for xx in (-1.5, -0.75, 0.0, 0.75, 1.5):
        labels[(np.abs(x - xx) <= 0.15) & (y >= stop_s + 0.7) & (y <= stop_s + 3.7)] = 1
    common = {"valid": True, "observed_y": np.array([0.0, 15.0]),
              "confidence": 0.95, "pixel_to_world": H}
    left = dict(common, coefficients=np.array([-1.75, 0.0, 0.0]))
    right = dict(common, coefficients=np.array([1.75, 0.0, 0.0]))
    return {"value": left, "aux": {"right": right, "labels": labels},
            "truth": {"distance": stop_s}}


def nw_plate_region(variant: int):
    """The picture of a rectangular plate with a rectangular hole, one pixel = 1 mm.  Truth: (outer - hole) x thickness."""
    outer, hole = (((10, 40, 20, 70), (20, 30, 30, 45)) if variant == 0 else ((5, 45, 12, 60), (15, 25, 22, 52)))
    region = np.zeros((60, 80), dtype=bool)
    region[outer[0]:outer[1], outer[2]:outer[3]] = True
    region[hole[0]:hole[1], hole[2]:hole[3]] = False
    area = (outer[1] - outer[0]) * (outer[3] - outer[2]) - (hole[1] - hole[0]) * (hole[3] - hole[2])
    return {"value": region, "aux": {}, "truth": {"volume": 5.0 * area}}


def nw_half_section(variant: int):
    """The half section of a turned ring; the axis is the middle of column 0, one pixel = 1 mm.

    Truth (Pappus): area x the circle that its centroid runs.  A circle of n straight pieces holds sin(t) / t of it, t = 2 pi / n."""
    r0, r1, c0, c1 = (5, 25, 4, 12) if variant == 0 else (8, 20, 9, 24)
    region = np.zeros((40, 30), dtype=bool)
    region[r0:r1, c0:c1] = True
    centre = 0.5 * (c0 + c1 - 1)                                       # x of the centroid: pixel centres are whole numbers
    t = 2.0 * math.pi / 128
    return {"value": region, "aux": {},
            "truth": {"volume": (r1 - r0) * (c1 - c0) * 2.0 * math.pi * centre * math.sin(t) / t}}


def nw_part_seen_by_camera(variant: int):
    """Two marks on a part at known places, and where a tilted camera (30 degrees, 0.8 m away) sees them.

    Pixels and depths are written out here from x_cam = R X + t and u = fx x / z + cx; the recipe has to find X again."""
    marks = np.array([[0.10, 0.05, 0.02], [-0.08, 0.12, 0.05]] if variant == 0 else [[0.03, -0.09, 0.01], [0.12, 0.02, 0.07]])
    a = math.radians(30.0)
    down = np.diag([1.0, -1.0, -1.0])                                  # looks at the table; x right, y down, z forward
    R = np.array([[1.0, 0.0, 0.0], [0.0, math.cos(a), -math.sin(a)], [0.0, math.sin(a), math.cos(a)]]) @ down
    pose = np.eye(4)
    pose[:3, :3], pose[:3, 3] = R, (0.0, 0.0, 0.8)
    K = np.array([[900.0, 0.0, 319.5], [0.0, 900.0, 239.5], [0.0, 0.0, 1.0]])
    seen = marks @ R.T + pose[:3, 3]
    uv = np.column_stack([900.0 * seen[:, 0] / seen[:, 2] + 319.5, 900.0 * seen[:, 1] / seen[:, 2] + 239.5])
    return {"value": K, "aux": {"pose": pose, "uv": uv, "depth": seen[:, 2]},
            "truth": {"x0": marks[0, 0], "y0": marks[0, 1], "z0": marks[0, 2], "x1": marks[1, 0], "z1": marks[1, 2]}}


SAMPLES = {
    "nw_plate_region": nw_plate_region, "nw_half_section": nw_half_section,
    "nw_part_seen_by_camera": nw_part_seen_by_camera,
    "nw_lane_stop": nw_lane_stop,
    "nw_heightmap_camera": nw_heightmap_camera,
    "nw_road_alignment": nw_road_alignment,
    "nw_two_parts_gap": nw_two_parts_gap,
    "nw_bore": nw_bore, "nw_touching": nw_touching, "nw_two_grey_parts": nw_two_grey_parts,
    "nw_offcentre_ring": nw_offcentre_ring, "nw_grey_spheres": nw_grey_spheres, "nw_mic_pair": nw_mic_pair,
    "nw_feed_marks": nw_feed_marks, "nw_grating": nw_grating, "nw_bracket_scene": nw_bracket_scene,
    "nw_probe_sphere": nw_probe_sphere, "nw_shifted_pair": nw_shifted_pair, "nw_ean13_label": nw_ean13_label,
    "nw_stereo_shift": nw_stereo_shift, "nw_hand_and_camera": nw_hand_and_camera,
}


# =================================================================================================
# recipes
# =================================================================================================
RECIPES = [
    # ------------------------------------------------ 1.3.7: coordinate frames of a robot cell
    {"name": "Robot — where the camera on the hand is, seen from the robot base (tree of frames)",
     "family": "posetree", "task": "measure", "task_class": "sensing", "halcon": None,
     "input_sort": "matrix", "sample": "nw_hand_and_camera",
     "stages": [{"op": "frame_pose", "kw": {"of": "hand", "seen_from": "base", "layout": "quaternion_translation",
                                            "quaternion": "wxyz", "unit": "mm"}},
                {"op": "frame_pose", "args": ["$aux.mount"], "kw": {"of": "camera", "seen_from": "hand", "layout": "matrix", "unit": "mm"}},
                {"op": "frame_tree", "args": [["$s1", "$s2"]], "kw": {"unit": "mm"}},
                {"op": "frame_lookup", "kw": {"of": "camera", "seen_from": "base"}}],
     "expect": [{"get": ["matrix", 0, 3], "approx": "x", "atol": 1e-9}, {"get": ["matrix", 1, 3], "approx": "y", "atol": 1e-9},
                {"get": ["matrix", 2, 3], "approx": "z", "atol": 1e-9}],
     "note": "The robot reports its hand as a quaternion and a position; the camera is bolted to the hand (a 4x4 matrix). Each pose "
             "says of what, seen from where and in which unit; the tree chains them, so no matrix is multiplied in the wrong order. "
             "Gate: the same position from the plane rotation written out by hand."},
    # ------------------------------------------------ 1.3.6: planes, solids and calibrated views
    {"name": "Measure — volume of a flat part from its picture (region, outline with holes, solid)",
     "family": "planeconv", "task": "measure", "task_class": "measurement", "halcon": None,
     "input_sort": "region", "sample": "nw_plate_region",
     "stages": [{"op": "plane_region_to_polygon"},
                {"op": "mesh_extrude_polygon", "args": ["$prev", 5.0]},
                {"op": "mesh_volume"}],
     "expect": [{"get": ["@abs", "@float"], "approx": "volume", "rtol": 1e-9}],
     "note": "From the region of a plate (1 pixel = 1 mm here) to a solid: plane_region_to_polygon follows the pixel "
             "borders and keeps the hole, mesh_extrude_polygon gives it the thickness (5 mm), mesh_volume measures it. "
             "The outline goes along the pixel borders, so the volume is the number of pixels times the thickness, "
             "exactly; lengths of slanted borders come out too long and need a smooth contour."},
    {"name": "Measure — volume of a turned part from the picture of its half section",
     "family": "solidconv", "task": "measure", "task_class": "measurement", "halcon": None,
     "input_sort": "region", "sample": "nw_half_section",
     "stages": [{"op": "plane_region_to_polygon"},
                {"op": "mesh_revolve_polygon", "kw": {"n": 128}},
                {"op": "mesh_volume"}],
     "expect": [{"get": ["@abs", "@float"], "approx": "volume", "rtol": 1e-9}],
     "note": "Turn a half section around its axis (the middle of column 0) and measure the solid. The truth is the rule of "
             "Pappus, area times the way of the centroid, times sin(t)/t because the circle has 128 straight pieces "
             "(0.04 % less than a round one). Take a larger n when that matters."},
    {"name": "Locate — world position of marks seen by a calibrated camera (pixel and depth)",
     "family": "camview", "task": "locate", "task_class": "3d", "halcon": None,
     "input_sort": "matrix", "sample": "nw_part_seen_by_camera",
     "stages": [{"op": "camera_model", "args": ["$in", [640, 480], "$aux.pose"],
                 "kw": {"axes": "opencv", "direction": "world_to_camera"}},
                {"op": "view_pixels_to_points", "args": ["$prev", "$aux.uv", "$aux.depth"]}],
     "expect": [{"get": ["points", 0, 0], "approx": "x0", "atol": 1e-9},
                {"get": ["points", 0, 1], "approx": "y0", "atol": 1e-9},
                {"get": ["points", 0, 2], "approx": "z0", "atol": 1e-9},
                {"get": ["points", 1, 0], "approx": "x1", "atol": 1e-9},
                {"get": ["points", 1, 2], "approx": "z1", "atol": 1e-9}],
     "note": "Where is the mark that the picture shows? camera_model holds the calibration (K, picture size, pose; say which "
             "convention the pose has, here opencv and world_to_camera), view_pixels_to_points turns pixels (column, row) and depths along the optical axis into world "
             "points; a pixel without a depth gets NaN and a reason. The truth is written out from the projection "
             "equation in the sample. For a depth picture pass it in place of the depths."},
    # ------------------------------------------------ lane_center_path -> stop_line_detect (lane, 2026-11-23)
    {"name": "Detect — build a lane corridor, then measure both the stop line and Japanese crosswalk",
     "family": "drive", "task": "measure", "task_class": "measurement", "halcon": None,
     "input_sort": "table", "sample": "nw_lane_stop",
     "stages": [{"op": "lane_center_path", "args": ["$in", "$aux.right"]},
                {"op": "stop_line_detect", "args": ["$aux.labels", "$prev"]}],
     "expect": [{"get": ["found"], "equals": True},
                {"get": ["distance"], "approx": "distance", "atol": 0.06},
                {"get": ["crosswalk_found"], "equals": True},
                {"get": ["crosswalk_stripe_count"], "equals": 5}],
     "note": "Both fitted boundary tables carry the same BEV pixel-to-world mapping. lane_center_path preserves it "
             "with the centre path and corridor, so stop_line_detect can measure the transverse white line and the "
             "separate Japanese crosswalk in metres. Five lane-parallel stripes with 0.45 m clear gaps span 3.3 m "
             "and must "
             "return their near/far distance, width, spacing, and confidence rather than be discarded."},
    # ------------------------------------------------ new op: heightmap_depth_camera (terrain, 2026-11-15), family drive
    {"name": "Simulate — a depth camera over a height map, then the plane back from its point cloud",
     "family": "drive", "task": "measure", "task_class": "simulation", "halcon": None,
     "input_sort": "depth", "sample": "nw_heightmap_camera",
     "stages": [{"op": "heightmap_depth_camera", "args": ["$in", "$aux.pose", "$aux.K"], "kw": {"cell": 0.05}},
                {"op": "depth_to_points", "kw": {"fx": 60.0, "fy": 60.0, "cx": 63.5, "cy": 47.5}},
                {"op": "fit_plane_3d"}],
     "expect": [{"get": [1, 2, "@abs"], "approx": "cos_tilt", "atol": 1e-9},
                {"get": [2], "between": [0.0, 1e-6]}],
     "note": "Close the perception chain on synthetic data: render a tilted plane with the depth camera (ray "
             "marching over the bilinear height map, looking straight down; on a plane the linear crossing is exact), "
             "back-project the depth to camera-frame points and fit a plane. The nadir camera frame is a reflection "
             "and a shift of the world, so the points lie exactly on a plane (residual ~1e-9) whose normal makes the "
             "world plane's tilt with the optical axis: |n_z| = 1/√(1 + a² + b²). The elevation-map round trip and the "
             "lane slope are in tests/test_heightmap_depth_camera.py and examples/heightmap_depth_camera_tour.py."},
    # ------------------------------------------------ new op: road_surface_heightmap (drivelateral, 2026-11-15), family drive
    {"name": "Simulate — a crowned road lane from its alignment, then its slope as a DEM",
     "family": "drive", "task": "measure", "task_class": "simulation", "halcon": None,
     "input_sort": "table", "sample": "nw_road_alignment",
     "stages": [{"op": "road_surface_heightmap",
                 "kw": {"cell": 0.1, "extent": [5.0, 35.0, 0.3, 2.7], "crossfall": "$aux.crossfall"}},
                {"op": "dem_slope", "kw": {"cell_size": 0.1}}],
     "expect": [{"get": ["@median"], "approx": "slope_deg", "atol": 1e-9}],
     "note": "Road surface from a centre-line table (x, y, z every 0.5 m) and the cross-section rules (2 % crown, "
             "lanes, gutter): the window is the left lane only, a plane z = g·x − c·y, so the DEM slope (Horn) is "
             "atan(√(g² + c²)) everywhere inside. The same height map feeds the depth camera and the lane-window "
             "slope chain (crop_rectangle2 -> surface_form_remove); return_truth=True adds the per-cell analytic "
             "truth (grade, cross slope, s, e)."},
    # ------------------------------------------------ new op: convex_hull_gap (hull3d, 2026-11-15), family 3d
    {"name": "Measure — clearance between two scanned parts (drop flying points, then the hull gap)",
     "family": "3d", "task": "measure", "task_class": "3d", "halcon": None,
     "input_sort": "points", "sample": "nw_two_parts_gap",
     "stages": [{"op": "radius_outlier_removal", "kw": {"radius": 0.06, "min_neighbors": 2}},
                {"op": "convex_hull_gap", "args": ["$prev", "$aux.b"]}],
     "expect": [{"get": ["separated"], "equals": True},
                {"get": ["gap"], "approx": "gap", "atol": 1e-9}],
     "note": "Assembly clearance from two scans: six flying points inside the gap make the raw hull gap look "
             "less than half its size, so drop isolated points first (radius_outlier_removal: fewer than 2 "
             "neighbours within 0.06), then "
             "convex_hull_gap returns the face-to-face gap with certified bounds (Wolfe's minimum-norm point; an "
             "independent HiGHS LP agrees). Use convex pieces: the hull of a non-convex part over-reports contact."},
    # ------------------------------------------------ new op: fit_circle_xld (shape2d), family 2d
    {"name": "Measure — bore centre and radius from a sub-pixel contour (circle fit per XLD contour)",
     "family": "2d", "task": "measure", "task_class": "measurement", "halcon": "2D Metrology",
     "input_sort": "image", "sample": "nw_bore",
     "stages": [{"op": "threshold_sub_pix", "a": 0.5, "b": 0.5}, {"op": "fit_circle_xld"}],
     "expect": [{"get": ["n_contours"], "equals": 1},
                {"get": ["row", 0], "approx": "row", "atol": 0.06},
                {"get": ["col", 0], "approx": "col", "atol": 0.06},
                {"get": ["radius", 0], "approx": "radius", "atol": 0.15}],
     "note": "HALCON threshold_sub_pix -> fit_circle_contour_xld: the iso-grey line at 0.5 of a round bore / "
             "washer as a sub-pixel XLD contour, then a geometric least-squares circle per contour (row, col, "
             "radius in px, RMS residual). The disc is drawn by pixel coverage, so the truth is the drawn circle; "
             "the ~0.08 px radius excess is the contour extraction, not the fit (exact on points on a circle)."},
    # ------------------------------------------------ new op: show_image (2026-12-25), family display
    {"name": "Show — see the smoothed picture in a window, then measure the bore in it",
     "family": "display", "task": "measure", "task_class": "measurement", "halcon": "Graphics",
     "input_sort": "image", "sample": "nw_bore",
     "stages": [{"op": "gaussian", "a": 0.1, "b": 0.5}, {"op": "show_image", "kw": {"window": "smoothed", "place": "right"}},
                {"op": "threshold_sub_pix", "a": 0.5, "b": 0.5}, {"op": "fit_circle_xld"}],
     "expect": [{"get": ["n_contours"], "equals": 1},
                {"get": ["row", 0], "approx": "row", "atol": 0.06},
                {"get": ["col", 0], "approx": "col", "atol": 0.06},
                {"get": ["radius", 0], "approx": "radius", "atol": 0.3}],
     "note": "show_image stands in the middle of a chain: the person sees the picture as it is at this place, in a small window "
             "beside the terminal, and the next op receives the very same picture, so the measured centre and radius do not "
             "change. Where no window can open (no screen, a test, CI) it only hands the picture on."},
    # ------------------------------------------------ existing: hierarchical_watershed basins
    {"name": "Inspect — count touching parts as watershed basins (one label per object)",
     "family": "segmentation", "task": "count", "task_class": "inspection", "halcon": "Segmentation",
     "input_sort": "image", "sample": "nw_touching",
     "stages": [{"op": "threshold", "a": 0.5, "b": 0.5},
                {"op": "distance_transform", "a": 0.5, "b": 0.5},
                {"op": "invert_image", "a": 0.5, "b": 0.5},
                {"op": "hierarchical_watershed", "kw": {"mask": "$s1"}}],
     "expect": [{"get": ["n_basins"], "equals": "count"}, {"get": ["labels", "@max"], "equals": "count"}],
     "note": "HALCON watersheds with 'basins' output: binarise, distance map (normalised, peak 1 at each part's "
             "centre), invert it so every part is a valley, then the dynamics watershed inside the part mask "
             "returns the basins as a label image (1..k) and their number. Touching discs r = 10 px 16 px "
             "apart: 3 / 4 basins = 3 / 4 parts, each a measurable label."},
    # ------------------------------------------------ existing: blob_split as a masked marker watershed
    {"name": "Segment — marker-controlled watershed inside a mask (two touching parts, background kept out)",
     "family": "blob", "task": "segment", "task_class": "inspection", "halcon": "Segmentation",
     "input_sort": "image", "sample": "nw_two_grey_parts",
     "stages": [{"op": "threshold", "a": 0.25, "b": 0.5},
                {"op": "blob_label", "args": ["$s1"]},
                {"op": "sobel_amp", "args": ["$in"], "a": 0.5, "b": 0.5},
                {"op": "invert_image", "a": 0.5, "b": 0.5},
                {"op": "blob_split", "args": ["$s2", "$aux.markers", "$s4"]}],
     "expect": [{"get": ["@max"], "equals": "n"}, {"get": ["@count"], "approx": "area", "atol": 0.5},
                {"get": ["@sum"], "approx": "weighted", "rtol": 0.03}],
     "note": "watersheds_marker with a mask: the part mask (grey > 0.25) as one label, two operator markers, and "
             "the gradient magnitude as the landscape. blob_split floods from the markers in descending order of "
             "its priority field, so the inverted gradient makes it a classic low-first watershed; it never "
             "leaves the mask, so the labelled area equals the mask area exactly and each part's area is right "
             "to ~3 % (the dam sits on the grey step between them)."},
    # ------------------------------------------------ existing: polar_unwrap about a given centre
    {"name": "Measure — unwrap an off-centre ring about its centre and read its radius",
     "family": "3d", "task": "measure", "task_class": "measurement", "halcon": "Transformations",
     "input_sort": "image", "sample": "nw_offcentre_ring",
     "stages": [{"op": "polar_unwrap", "kw": {"center": "$aux.center", "r_in": 10.0, "r_out": 40.0,
                                               "ntheta": 180, "nr": 61}},
                {"op": "img_to_projection_profile", "a": 0.0, "b": 0.2}],
     "expect": [{"get": ["@argmax"], "approx": "ring_col", "atol": 1.0}],
     "note": "HALCON polar_trans_image_ext with Row / Column / RadiusStart / RadiusEnd: unwrap the annulus "
             "10..40 px about the located centre (row, col) into 180 angles x 61 radii, then the mean over angle "
             "per radius; the ring's column is (R − 10) / 0.5. An off-centre ring unwraps to a straight line only "
             "about its own centre — the image-centre-only polar_trans_image cannot do this."},
    # ------------------------------------------------ existing: vol_threshold (registry, volume sort)
    {"name": "Inspect — count bright and dim inclusions in a grey volume (threshold, then count)",
     "family": "2d", "task": "count", "task_class": "inspection", "halcon": None,
     "input_sort": "volume", "sample": "nw_grey_spheres",
     "stages": [{"op": "vol_threshold", "a": 0.25, "b": 0.5}, {"op": "vol_count", "a": 0.5, "b": 0.5}],
     "expect": [{"get": [], "equals": "count"}],
     "note": "CT / confocal stack: binarise the grey volume at an explicit level (a = 0.25, absolute grey in "
             "[0, 1]) so dim inclusions (0.4) are kept as well as bright ones (0.8), then count the 6-connected "
             "components. vol_count alone binarises at a fixed 0.5 and would see only the bright spheres."},
    # ------------------------------------------------ existing: tdoa_bearing
    {"name": "Sense — bearing of a sound source from a microphone pair (time difference of arrival)",
     "family": "drive", "task": "estimate", "task_class": "sensing", "halcon": None,
     "input_sort": "signal", "sample": "nw_mic_pair",
     "stages": [{"op": "tdoa_bearing", "args": ["$in", "$aux.right", "$aux.fs", "$aux.d"]}],
     "expect": [{"get": ["bearing_deg"], "approx": "bearing_deg", "atol": 0.3},
                {"get": ["delay"], "approx": "delay", "atol": 2e-6}],
     "note": "two microphones 0.2 m apart at 48 kHz: the delay Δt from the up-sampled cross-correlation "
             "(restricted to |Δt| ≤ d/c), then the far-field bearing θ = asin(c Δt / d) with c = 343 m/s "
             "(left positive). Front/back stay ambiguous with two mics."},
    # ------------------------------------------------ existing: surface_psd -> spectral_stats
    {"name": "Measure — feed-mark wavelength of a machined surface from its areal PSD peak",
     "family": "roughness", "task": "measure", "task_class": "measurement", "halcon": None,
     "input_sort": "depth", "sample": "nw_feed_marks",
     "stages": [{"op": "surface_psd", "kw": {"dx": "$aux.dx"}}, {"op": "spectral_stats"}],
     "expect": [{"get": ["peak_nm"], "approx": "q_peak", "rtol": 0.03}],
     "note": "areal PSD of a height map (ring average, q in cycles/mm since dx is in mm), then the curve summary: "
             "the peak's abscissa is the dominant spatial frequency q = 1/λ of the feed marks (λ 0.08 / "
             "0.125 mm). spectral_stats names it peak_nm, but it is the x of the peak in the pairs' own unit."},
    # ------------------------------------------------ new op: wave_dominant_frequency (math)
    {"name": "Measure — period and direction of a stripe / grating texture (strongest 2-D FFT peak)",
     "family": "math", "task": "measure", "task_class": "measurement", "halcon": None,
     "input_sort": "image", "sample": "nw_grating",
     "stages": [{"op": "wave_dominant_frequency"}],
     "expect": [{"get": ["period_px"], "approx": "period", "rtol": 0.01},
                {"get": ["angle_deg"], "approx": "angle_deg", "atol": 0.5}],
     "note": "pitch of a grating, halftone screen, fabric weave or machining texture together with its "
             "orientation: Hann-windowed 2-D FFT, the largest non-DC peak refined by a log-parabola per axis, "
             "returned as cycles/px, period px and the wave-vector angle (deg, normal to the stripes)."},
    # ------------------------------------------------ new op: find_surface_pose (3d)
    {"name": "3D — find a known part's 6-DoF pose in a scene cloud (PPF surface matching)",
     "family": "3d", "task": "locate", "task_class": "3d", "halcon": "3D Matching",
     "input_sort": "points", "sample": "nw_bracket_scene",
     "stages": [{"op": "find_surface_pose", "args": ["$in", "$aux.scene"]}],
     "expect": [{"get": [1, 0], "approx": "tx", "atol": 0.02}, {"get": [1, 1], "approx": "ty", "atol": 0.02},
                {"get": [1, 2], "approx": "tz", "atol": 0.02}, {"get": [0, 0, 0], "approx": "r00", "atol": 0.02},
                {"get": [0, 1, 2], "approx": "r12", "atol": 0.02}],
     "note": "HALCON find_surface_model: point-pair-feature voting (Drost 2010) over the model's oriented "
             "normals finds the pose without an initial guess, then ICP refines it; the ledger returns the pose "
             "canon (R, t) with scene ≈ model R^T + t. Scene = the part moved, 10 % of its points dropped, noise "
             "0.005, 40 clutter points, shuffled — the bracket has no rotational symmetry, so the pose is unique. "
             "The scene reuses the model's sampling; an independently resampled scene is 1-3 deg off (ICP slides "
             "on the plates of this coarse model), see the sample's docstring."},
    # ------------------------------------------------ 2026-11-04: acceptance(D1、opsacceptance)
    {"name": "Accept — probing error of a 3-D sensor on a calibrated sphere (VDI/VDE 2634-2 idea: PF and PS)",
     "family": "acceptance", "task": "measure", "task_class": "measurement", "halcon": None,
     "input_sort": "points", "sample": "nw_probe_sphere",
     "stages": [{"op": "sphere_probing_error", "args": ["$in", "$aux.diameter"]}],
     "expect": [{"get": ["ps"], "between": ["ps_lo", "ps_hi"]},
                {"get": ["pf"], "between": ["pf_min", "pf_max"]}],
     "note": "acceptance test of an optical 3-D sensor before buying it: fit a sphere to the cloud of the calibrated "
             "25 mm probing sphere and report the size error PS (fitted − calibrated diameter) and the form error PF "
             "(range of radial residuals after excluding the worst 0.3 %). A noise-free cloud gives both 0 in closed "
             "form (gated at 1e-9); radial noise σ = 0.02 mm keeps PS within ±0.5σ and PF in [2σ, 8σ]."},
    # ------------------------------------------------ 2026-11-04: matchreg(D4、opsmatchreg)
    {"name": "Register — sub-pixel shift between two images by ECC (enhanced correlation coefficient)",
     "family": "matchreg", "task": "register", "task_class": "measurement", "halcon": "Matching",
     "input_sort": "image", "sample": "nw_shifted_pair",
     "stages": [{"op": "register_ecc", "args": ["$in", "$aux.moving"], "kw": {"motion": "translation"}}],
     "expect": [{"get": ["warp", 0, 2], "approx": "dx", "atol": 0.05},
                {"get": ["warp", 1, 2], "approx": "dy", "atol": 0.05}],
     "note": "align a moved image to a reference with the ECC criterion (Evangelidis & Psarakis 2008): the warp's "
             "translation column is (dx, dy) in px, columns first. The pair is a smooth texture and a cubic-spline "
             "shift of it by a known sub-pixel amount, so the truth is the shift itself."},
    # ------------------------------------------------ 2026-11-04: symbol(D2、opssymbol)
    {"name": "Read — an EAN-13 (JAN) barcode label, including a tilted and noisy one",
     "family": "symbol", "task": "decode", "task_class": "inspection", "halcon": "Bar Code",
     "input_sort": "image", "sample": "nw_ean13_label",
     "stages": [{"op": "read_barcode1d"}],
     "expect": [{"get": ["text"], "equals": "text"}],
     "note": "find_bar_code for retail labels: parallel scan lines across the bars at the estimated angle, each "
             "line decoded on its own and the text accepted only when lines agree (majority vote, so a single "
             "misread line cannot win). The label is rendered from the encoded symbol, so the truth is the 13 "
             "digits that were encoded."},
    # ------------------------------------------------ 2026-11-04 統合 GPU: mv(第 6 便、opsmv)
    {"name": "Stereo — disparity of a rectified pair by multi-scale semi-global matching",
     "family": "mv", "task": "measure", "task_class": "3d", "halcon": "3D Reconstruction",
     "input_sort": "image", "sample": "nw_stereo_shift",
     "stages": [{"op": "binocular_disparity_ms", "args": ["$in", "$aux.right"], "kw": {"max_disp": 12}}],
     "expect": [{"get": ["disparity", "@median"], "approx": "disparity", "atol": 0.1}],
     "note": "HALCON binocular_disparity_ms: a rectified left / right pair (the left image is the right one moved by "
             "a uniform disparity d of 5 / 3 px), matched by semi-global aggregation over several paths with a "
             "left-right consistency check; the median of the disparity map is d. The truth is the shift itself."},
]


#: 2026-11-03: 項目の 1 つ(voxel -> voxel)だけは語彙の側に残る。
MISSING_OPS = [
    {"family": "3d", "need": "voxel -> voxel grey threshold (the ledger twin of the registry's vol_threshold)",
     "why": "vol_threshold exists (2-D registry, sort 'volume', a = absolute level) and the volume-sorted chain "
            "vol_threshold -> vol_count runs; but the ledger's voxel chain (vol_label, regionprops3d, "
            "skeletonize_vol) takes 'voxel', and no op turns a grey voxel volume into a binary one at a chosen "
            "level, so threshold -> label / measure in 3-D still has a type cut between 'volume' and 'voxel'"},
]

FAILED_ATTEMPTS = [
    {"family": "shape2d", "recipe": "contour -> from_xld -> elliptic_fourier (EFD of a sub-pixel contour)",
     "op": "from_xld",
     "error": "opsshape2d declares from_xld inputs ['table'], but the function requires the XLD contour dict "
              "{'shape', 'cs'} and refuses a table: fs.ledger.from_xld([[1, 2], [3, 4]]) -> ValueError: from_xld: "
              "contour must be an XLD contour dict with key 'cs', got list. The registry contour producers "
              "(threshold_sub_pix, edges_sub_pix) output 'contour', so contour -> from_xld is a type cut although "
              "the call works; the declaration should be ['contour']",
     "cause": "declaration_lie"},
]


NOTES_JA = {
    "Measure — volume of a flat part from its picture (region, outline with holes, solid)":
        "平らな部品の体積を画像の領域から測る — plane_region_to_polygon が画素の縁をたどって穴つきの多角形にし、"
        "mesh_extrude_polygon で厚み(5 mm)を付け、mesh_volume で体積を測る。体積は画素数 × 厚みとぴったり一致する。",
    "Measure — volume of a turned part from the picture of its half section":
        "旋盤の部品の体積を半断面の画像から測る — 領域を多角形にし、mesh_revolve_polygon で軸(列 0 の中央)の"
        "まわりに回す。真値はパップスの定理(面積 × 重心の描く円周)で、128 等分の分(sin t / t)だけ小さい。",
    "Locate — world position of marks seen by a calibrated camera (pixel and depth)":
        "校正したカメラに写った印の、世界での位置を求める — camera_model に校正(K・画像の大きさ・姿勢)を持たせ、"
        "view_pixels_to_points が画素(列・行)と光軸の向きの深さを世界の点に戻す。真値は投影の式を手で書いた物。",
    "Show — see the smoothed picture in a window, then measure the bore in it":
        "平滑化した画像を窓に表示してから穴の中心と半径を測る — show_image は処理の途中に置け、その時点の画像を端末の横の"
        "小さな窓に出して、同じ画像をそのまま次の op に渡す。測った値は変わらない。画面の無い所では渡すだけ。",
    "Detect — build a lane corridor, then measure both the stop line and Japanese crosswalk":
        "左右の車線境界から中央経路と走行帯を作り、停止線と横断歩道を別々に測る — "
        "lane_center_path が両境界に共通の俯瞰画素→世界座標の対応を引き継ぎ、stop_line_detect が車線に直交する"
        "白線の幅と距離、後方に置いた空き45 cm・全幅3.3 mの等間隔5本の縞の手前/奥の距離・間隔・確信度をメートルで返す。",
    "Simulate — a depth camera over a height map, then the plane back from its point cloud":
        "高さ図を深度カメラで撮り、点群から平面を当て直す — 真下を向く深度カメラで傾いた面を撮り、depth_to_points で "
        "カメラの座標の点群にして fit_plane_3d で平面を当てる。真下のカメラの座標は世界の鏡映と平行移動なので点は平面の上に"
        "乗り(残差 1e-9 の桁)、法線と光軸の角が面の傾きになる(|n_z| = 1/√(1 + a² + b²))。",
    "Simulate — a crowned road lane from its alignment, then its slope as a DEM":
        "中心線の表と横断の決まり(拝み勾配 2 %・車線・側溝)から道の面を作り、DEM として傾斜を測る — 窓は左の車線だけで、"
        "z = g·x − c·y の平面なので dem_slope(Horn)が内側のどこでも atan(√(g² + c²)) になる。セルごとの解析の真値は "
        "return_truth=True で返る。",
    "Measure — clearance between two scanned parts (drop flying points, then the hull gap)":
        "走査した 2 部品のあいだの隙間を測る — 隙間の中の飛び点 6 点で凸包の隙間が詰まって見えるので、先に "
        "radius_outlier_removal(半径 0.06 に近傍 2 点未満)で除き、convex_hull_gap が面と面の隙間を保証つきの上下限で返す(Wolfe の "
        "最小ノルム点。独立な線形計画も一致)。非凸の部品は凸に分けてから使う。",
    "Measure — bore centre and radius from a sub-pixel contour (circle fit per XLD contour)":
        "穴の中心と半径をサブピクセル輪郭から測る — threshold_sub_pix で円板の縁を XLD 輪郭にし、"
        "fit_circle_xld で輪郭ごとに幾何距離の円を当てて中心(行・列)と半径を画素で読む"
        "(HALCON fit_circle_contour_xld)。真値は被覆率で描いた円。",
    "Inspect — count touching parts as watershed basins (one label per object)":
        "接した部品を分水嶺の盆地として数える — 二値化・距離変換・反転で部品ごとの谷を作り、"
        "hierarchical_watershed をマスクの中で回して盆地のラベル画像(1..k)と個数を得る"
        "(HALCON watersheds の basins 出力)。",
    "Segment — marker-controlled watershed inside a mask (two touching parts, background kept out)":
        "マスク付きのマーカー分水嶺 — 部品のマスクを 1 ラベル、作業者の印を種、勾配の反転を優先度にして "
        "blob_split で流す。マスクの外へは出ないので面積の合計がマスクと一致し、2 部品の面積が分かる"
        "(watersheds_marker に mask 引数が無い穴の代わり)。",
    "Measure — unwrap an off-centre ring about its centre and read its radius":
        "中心のずれたリングを、その中心で極座標展開して半径を読む — polar_unwrap に中心(行・列)と"
        "半径の範囲を渡し、角度で平均した断面の最大の列からリングの半径を得る"
        "(HALCON polar_trans_image_ext の Row/Column/Radius)。",
    "Inspect — count bright and dim inclusions in a grey volume (threshold, then count)":
        "濃淡ボリュームの明るい介在物と暗い介在物を数える — vol_threshold で明示のレベル(0.25)で"
        "二値化してから vol_count で連結成分を数える。vol_count だけだと 0.5 固定で暗い方を落とす。",
    "Sense — bearing of a sound source from a microphone pair (time difference of arrival)":
        "マイク 2 本で音源の方位を測る — tdoa_bearing が相互相関で到着時間差 Δt を取り、"
        "遠方近似 θ = asin(cΔt/d) で方位(度)にする。マイク間隔 0.2 m、48 kHz。",
    "Measure — feed-mark wavelength of a machined surface from its areal PSD peak":
        "加工面の送りマークの波長を面 PSD の山から測る — surface_psd の (q, PSD) 対を spectral_stats に"
        "渡し、山の横軸 q(cycles/mm)= 1/λ を読む。peak_nm という名前だが単位は対の横軸のまま。",
    "Measure — period and direction of a stripe / grating texture (strongest 2-D FFT peak)":
        "縞・格子・テクスチャの周期と向きを測る — wave_dominant_frequency が Hann 窓の 2-D FFT の DC 以外の"
        "最大の山を対数放物線で細かく読み、周期(画素)と波数ベクトルの向き(度)を返す。",
    "3D — find a known part's 6-DoF pose in a scene cloud (PPF surface matching)":
        "既知の部品の 6 自由度の姿勢を場面の点群から求める — find_surface_pose が点対特徴(PPF)の投票で"
        "初期値なしに姿勢を立て、ICP で詰めて (R, t) を返す(HALCON find_surface_model)。",
    "Accept — probing error of a 3-D sensor on a calibrated sphere (VDI/VDE 2634-2 idea: PF and PS)":
        "3D センサの受入試験で、校正済みの球から探針の誤差を測る — sphere_probing_error が点群に球を当て、"
        "大きさの誤差 PS(当てた直径 − 校正値)と形状の誤差 PF(最悪 0.3 % を除いた半径の残差の幅)を返す。"
        "雑音 0 なら両方 0(閉形式)。",
    "Register — sub-pixel shift between two images by ECC (enhanced correlation coefficient)":
        "2 枚の像のサブピクセルのずれを ECC で測る — register_ecc(並進)の warp の平行移動の列が"
        "(dx, dy)(列が先)。滑らかな模様を既知の量だけずらした像なので、真値はそのずれ。",
    "Read — an EAN-13 (JAN) barcode label, including a tilted and noisy one":
        "EAN-13(JAN)のラベルを読む(傾きと雑音つきも)— read_barcode1d が推定した向きで平行な走査線を"
        "引き、線ごとに復号して多数決で一致したときだけ文字列を返す。真値は符号化した 13 桁。",
    "Stereo — disparity of a rectified pair by multi-scale semi-global matching":
        "平行化したステレオ対の視差を半大域照合で測る — binocular_disparity_ms(HALCON の同名 op)が"
        "複数の経路で集約し左右の整合を確かめて視差の地図を返す。左は右を一様な視差 d(5 / 3 px)だけ"
        "ずらした像なので、地図の中央値が d になる。",
}
