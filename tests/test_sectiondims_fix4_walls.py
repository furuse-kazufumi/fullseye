"""Extrema at clipped wall corners. / 欠けた角に接する内接円の極値。"""
import math

import numpy as np
import pytest

import fullseye as fs


def _sample_faces(outline, intervals):
    """Sample flats short of their vertices. / 頂点を外して平面を標本化する。"""
    return np.vstack([a + np.linspace(lo, hi, count)[:, None]*(b-a)
                      for a, b, (count, lo, hi) in zip(outline, np.roll(outline, -1, axis=0), intervals)])


def _sample_polygon(points, step):
    """Sample each polygon edge, retaining each vertex. / 各頂点を残して辺を標本化する。"""
    outline = np.asarray(points)
    return np.vstack([a + (b-a)*np.arange(n)[:, None]/n
                      for a, b in zip(outline, np.roll(outline, -1, axis=0))
                      for n in [max(1, math.ceil(np.linalg.norm(b-a)/step))]])


def test_clipped_v_notch_cannot_certify_the_minimum():
    height, tip = 7.56, 3.84
    outline = np.array([[0, 0], [57, 0], [57, height], [41.1, height], [24.6, tip],
                        [15.8, height], [0, height]])
    samples = _sample_faces(outline, ((27, .26, .87), (4, .11, .88), (7, .20, .82),
                                      (8, .12, .73), (4, .25, .76), (7, .15, .72), (4, .18, .71)))
    # 頂点を直接測る場合は先端と平坦部で両極値を得る / Observed vertices resolve the tip and the flat plateau.
    exact = fs.section_wall_thickness([outline], noise_mm=0.)
    assert exact["min_mm"] == pytest.approx(tip)
    assert exact["max_mm"] == pytest.approx(height)
    sigma = .004
    rng = np.random.default_rng(19)
    theta = rng.uniform(-np.pi, np.pi)
    c, s = np.cos(theta), np.sin(theta)
    samples = samples @ [[c, s], [-s, c]] + rng.normal(0., sigma, samples.shape)
    with pytest.raises(ValueError, match="minimum.*unsupported corner"):
        fs.section_wall_thickness([samples], noise_mm=sigma)


def test_sparse_step_cannot_certify_the_maximum():
    height, low, mid = 5.95, 2.43, 3.45
    outline = np.array([[0, 0], [34.4, 0], [34.4, height], [25.6, height], [25.6, mid],
                        [13.6, mid], [13.6, low], [0, low]])
    samples = _sample_faces(outline, ((14, .19, .71), (2, .21, .86), (3, .20, .84), (2, .26, .74),
                                      (5, .15, .77), (2, .20, .74), (5, .22, .77), (2, .17, .76)))
    exact = fs.section_wall_thickness([outline], noise_mm=0.)
    assert exact["min_mm"] == pytest.approx(low)
    assert exact["max_mm"] == pytest.approx(height)
    with pytest.raises(ValueError, match="maximum.*unsupported corner"):
        fs.section_wall_thickness([samples], noise_mm=0.)


@pytest.mark.parametrize("declared", [False, True])
def test_noise_can_hide_the_flanks_of_a_small_sharp_burr(declared):
    t, sigma = 3.38, .026
    outer = [[0, 0], [14, 0], [14, 11.5], [7.045, 11.5], [7, 11.66], [6.955, 11.5], [0, 11.5]]
    inner = [[t, t], [14-t, t], [14-t, 11.5-t], [t, 11.5-t]]
    rng = np.random.default_rng(15)
    rings = [_sample_polygon(polygon, .48) for polygon in (outer, inner)]
    rings = [r+rng.normal(0., sigma, r.shape) for r in rings]
    result = fs.section_wall_thickness(rings, **({"noise_mm": sigma} if declared else {}))
    error = result["uncertainty"]
    # バリ両側の対向円は先端に向かって直径がゼロに近づく。
    # Disks touching both sides of the burr have diameter tending to zero at the tip.
    assert abs(result["min_mm"]) <= error["min_mm"]
    assert abs(result["max_mm"]-2*(2-math.sqrt(2))*t) <= error["max_mm"]


def test_coarse_island_covers_the_original_circle_with_estimated_noise():
    outer = _sample_polygon([[0, 0], [14, 0], [14, 12], [0, 12]], .61)
    hole = _sample_polygon([[2, 2], [12, 2], [12, 10], [2, 10]], .61)
    a = .17+(np.arange(9)+.21*np.sin(np.arange(9)))*(2*np.pi/9)
    radius = .78
    island = [7, 6]+radius*np.column_stack([np.cos(a), np.sin(a)])
    rng = np.random.default_rng(0)
    rings = [r+rng.normal(0., .002, r.shape) for r in (outer, hole, island)]
    result = fs.section_wall_thickness(rings)
    assert result["noise_source"] == "estimated"
    assert abs(result["min_mm"]-2*radius) <= result["uncertainty"]["min_mm"]
    assert abs(result["max_mm"]-4*(2-math.sqrt(2))) <= result["uncertainty"]["max_mm"]


@pytest.mark.parametrize("noise", [0., None])
def test_sharp_burr_on_a_sheet_end_corner_has_zero_infimum(noise):
    """The end-corner wedge admits arbitrarily small disks. / 端の角にあるバリに任意に小さい円が入る。"""
    w, t = 12., 2.
    tip = [w+.04, t+.09]
    ring = _sample_polygon([[0, 0], [w, 0], [w, t-.025], tip, [w-.025, t], [0, t]], .57)
    result = fs.section_wall_thickness([ring], noise_mm=noise)
    assert result["min_mm"] == 0.
    assert result["min_at"][0] == pytest.approx(tip)
    assert result["min_at"][1] == pytest.approx(tip)
    assert result["max_mm"] == pytest.approx(t)
    assert result["burrs"][0]["kind"] == "corner"
    assert result["min_without_burr_mm"] == pytest.approx(t)


def test_four_point_island_covers_circle_diameter_without_declared_noise():
    """Keep the circular interpretation of a coarse island. / 粗い島の点列が円を表す場合を含める。"""
    outer = _sample_polygon([[0, 0], [14, 0], [14, 12], [0, 12]], .61)
    hole = _sample_polygon([[2, 2], [12, 2], [12, 10], [2, 10]], .61)
    a = np.array([.08, 1.45, 3.19, 4.83])
    radius = .78
    island = [7, 6]+radius*np.column_stack([np.cos(a), np.sin(a)])
    result = fs.section_wall_thickness([outer, hole, island])
    assert result["noise_source"] == "estimated"
    assert abs(result["min_mm"]-2*radius) <= result["uncertainty"]["min_mm"]
    assert abs(result["max_mm"]-4*(2-math.sqrt(2))) <= result["uncertainty"]["max_mm"]


def test_round_island_does_not_widen_a_separately_resolved_frame_minimum():
    """Propagate separate component bounds. / 成分ごとの誤差幅を伝える。"""
    t = .65
    outer = _sample_polygon([[0, 0], [14, 0], [14, 12], [0, 12]], .61)
    hole = _sample_polygon([[t, t], [14-t, t], [14-t, 12-t], [t, 12-t]], .61)
    a = np.arange(6)*np.pi/3 + np.array([.02, -.04, .08, .06, -.08, -.01])
    radius = 1.5
    island = [7, 6]+radius*np.column_stack([np.cos(a), np.sin(a)])
    result = fs.section_wall_thickness([outer, hole, island])
    frame = fs.section_wall_thickness([outer, hole])
    half = result["uncertainty"]["min_mm"]
    assert abs(result["min_mm"]-t) <= half
    assert half == pytest.approx(frame["uncertainty"]["min_mm"])
    assert abs(result["max_mm"]-2*radius) <= result["uncertainty"]["max_mm"]


@pytest.mark.parametrize("declared", [False, True])
def test_round_end_sag_is_independent_of_point_noise(declared):
    """A semicircular end has the plate diameter throughout. / 半円端部の直径は板厚に等しい。"""
    r, run, sigma = 1.2, 10., 1e-6
    x = np.linspace(0., run, 21)
    a = np.linspace(-np.pi/2, np.pi/2, 49)[1:-1]
    ring = np.vstack([np.c_[x, np.full_like(x, -r)], np.c_[run+r*np.cos(a), r*np.sin(a)],
                      np.c_[x[::-1], np.full_like(x, r)]])
    ring += np.random.default_rng(16).normal(0., sigma, ring.shape)
    out = fs.section_wall_thickness([ring], **({"noise_mm": sigma} if declared else {}))
    for key in ("min_mm", "max_mm"):
        assert abs(out[key]-2*r) <= out["uncertainty"][key] < .03


@pytest.mark.parametrize("declared_chord", [False, True])
def test_coarse_round_outer_boundary_and_hole_both_contribute(declared_chord):
    """Eccentric circular bounds have analytic extrema. / 偏心円環では肉厚の極値が解析的に求まる。"""
    sigma, gap, eccentricity = 1e-6, 1.6, .13
    a = np.arange(8)*np.pi/4
    outer = 4.4*np.c_[np.cos(a), np.sin(a)]
    hole = (4.4-gap)*np.c_[np.cos(a+.28), np.sin(a+.28)]+[eccentricity, 0.]
    rng = np.random.default_rng(18)
    rings = [ring+rng.normal(0., sigma, ring.shape) for ring in (outer, hole)]
    kwargs = {"chord_error_mm": 4.4*(1-math.cos(np.pi/8))} if declared_chord else {}
    out = fs.section_wall_thickness(rings, noise_mm=sigma, **kwargs)
    for key, expected in (("min_mm", gap-eccentricity), ("max_mm", gap+eccentricity)):
        assert abs(out[key]-expected) <= out["uncertainty"][key]


def test_ambiguous_circular_span_names_the_chord_input():
    """The points occupy less than half the circle. / 点列が円周の半分未満しか覆わない。"""
    a = np.linspace(-1.1, 1.1, 7)
    ring = 4.*np.c_[np.cos(a), np.sin(a)]
    with pytest.raises(ValueError, match="circular gap.*chord_error_mm"):
        fs.section_wall_thickness([ring], noise_mm=0.)
    out = fs.section_wall_thickness([ring], noise_mm=0., chord_error_mm=.01)
    assert out["max_mm"] > 2.


def test_near_corner_sample_on_a_taper_does_not_imply_a_burr():
    """A short sample gap on a straight flank leaves a positive bound. / 平坦面の短い標本間隔でも板厚下限は正。"""
    run, narrow, slope, sigma = 14., 2.6, math.radians(1.2), .027
    wide = narrow+2*run*math.tan(slope)
    ring = _sample_polygon([[0, -narrow/2], [run, -wide/2], [run, wide/2], [0, narrow/2]], .82)
    ring = np.insert(ring, 1, ring[0]+.08*(ring[1]-ring[0]), axis=0)
    ring += np.random.default_rng(27).normal(0., sigma, ring.shape)
    out = fs.section_wall_thickness([ring], noise_mm=sigma)
    expected = narrow*math.cos(slope)/(1-math.sin(slope))
    assert abs(out["min_mm"]-expected) <= out["uncertainty"]["min_mm"] < expected/3
    assert out["burrs"] == []


def test_unresolved_corner_burr_has_a_separate_plate_interval():
    """A blurred burr tip does not erase the supporting thickness. / 解像しないバリでも母材の板厚を測る。"""
    w, t, sigma = 12., 2., .015
    ring = _sample_polygon([[0., 0.], [w, 0.], [w, t-.03], [w+.05, t+.10], [w-.03, t], [0., t]], .57)
    ring += np.random.default_rng(24).normal(0., sigma, ring.shape)
    out = fs.section_wall_thickness([ring], noise_mm=sigma)
    u = out["uncertainty"]
    assert out["burrs"][0]["kind"] == "possible_corner"
    assert abs(out["min_with_burr_mm"]) <= u["min_with_burr_mm"]
    assert abs(out["min_without_burr_mm"]-t) <= u["min_without_burr_mm"] < t/2


@pytest.mark.parametrize("step", [None, .27])
def test_sharp_l_corner_diagonal_is_not_a_leg_face(step):
    """A sharp corner can suggest a diagonal width of sqrt(2). / 鋭い角の対角長は sqrt(2) になり得る。"""
    outline = np.array([[-1.2, 0.], [1., 0.], [1., 2.2], [0., 2.2], [0., 1.], [-1.2, 1.]])
    ring = outline if step is None else _sample_polygon(outline, step)
    a = .38
    ring = np.roll(ring[::-1] @ [[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]], 3, axis=0)
    wall = fs.section_wall_thickness([ring], noise_mm=0.)
    assert wall["dimension"] == "shape_width"
    assert wall["min_mm"] == pytest.approx(1.)
    assert wall["max_mm"] == pytest.approx(2*(2-math.sqrt(2)))
    with pytest.raises(ValueError, match="opposing leg faces|sharp corner"):
        fs.bent_sheet([ring], noise_mm=0.)


def test_independent_flat_face_noise_averages_down():
    """Denser flat samples improve the gap interval. / 平面の標本を密にすると隙間の区間が狭まる。"""
    sigma, t = .005, .4
    plate = [[0, 0], [14, 0], [14, t], [0, t]]
    theta = .383
    basis = [[math.cos(theta), math.sin(theta)], [-math.sin(theta), math.cos(theta)]]
    widths = []
    for step in (.1, .05):
        ring = _sample_polygon(plate, step) @ basis
        ring += np.random.default_rng(13).normal(0., sigma, ring.shape)
        result = fs.section_wall_thickness([ring], noise_mm=sigma)
        for k in ("min_mm", "max_mm"):
            assert abs(result[k]-t) < result["uncertainty"][k]
        widths.append(result["uncertainty"]["min_mm"])
    assert widths[1] < widths[0] < .05*t


def test_dense_flat_faces_do_not_certify_a_blurred_corner_burr():
    """Close corner samples can hide burr flanks. / 角の近接標本ではバリの両側が解像しないことがある。"""
    w, t, h, sigma = 12., .5, .01, .002
    d = h*.2
    ring = _sample_polygon([[0., 0.], [w, 0.], [w, t-d], [w+.35*h, t+h], [w-d, t], [0., t]], .05)
    rng = np.random.default_rng([812631, 9])
    theta = rng.uniform(-math.pi, math.pi)
    c, s = math.cos(theta), math.sin(theta)
    ring = ring @ [[c, s], [-s, c]]+rng.uniform(-25., 25., 2)
    ring = np.roll(ring, rng.integers(len(ring)), axis=0)[::rng.choice([-1, 1])]
    ring += rng.normal(0., sigma, ring.shape)
    out = fs.section_wall_thickness([ring], noise_mm=sigma)
    u = out["uncertainty"]
    assert out["min_mm"] <= u["min_mm"]
    assert abs(out["max_mm"]-t) <= u["max_mm"]


@pytest.mark.parametrize("offset", [0., .23])
def test_dense_round_tube_bounds_are_independent_of_sample_phase(offset):
    """The circular shell has closed-form extrema. / 円管の肉厚の極値は解析的に求まる。"""
    t, r, n = .83, 3.4, 640
    a = (np.arange(n)+.37*np.sin(np.arange(n)))*2*math.pi/n
    outer = (r+t)*np.c_[np.cos(a), np.sin(a)]
    inner = r*np.c_[np.cos(a+.13), np.sin(a+.13)]+[offset, 0.]
    out = fs.section_wall_thickness([inner[::-1], outer], noise_mm=0.)
    assert out["dimension"] == "wall_thickness"
    for k, truth in zip(("min_mm", "max_mm"), (t-offset, t+offset)):
        assert abs(out[k]-truth) <= out["uncertainty"][k] < .002
