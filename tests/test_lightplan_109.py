"""Choosing a light by computing how well a defect shows (R109 H)."""
import json
import math

import numpy as np
import pytest

import illumdesign as I
from lightplan import groove, height_render, light_plan, turn_light


def ring(zenith_deg, scale=1.0, n=48):
    return I.light_source("ring", radius_mm=100 * scale * math.tan(math.radians(zenith_deg)), height_mm=100.0 * scale,
                          n=n)


def test_best_ring_angle_is_twice_the_groove_slope():
    # a glossy flat part with one V-groove: its flank mirrors a ring at zenith 2 x slope into the camera
    slope = 10.0
    w = 0.6
    d = w / 2 * math.tan(math.radians(slope))
    cands = {"z%d" % z: ring(z, n=72) for z in (14, 17, 20, 23, 26)}
    r = light_plan(np.zeros((96, 96)), 0.02, {"width_mm": w, "depth_mm": d, "length_mm": 1.0, "angle_deg": 0.0},
                   cands, surface="glossy", pairs=False, check_size=False)
    assert r["best"] == "z20"


def test_same_scores_in_other_units_and_far_origin():
    rng = np.random.default_rng(0)
    bg = rng.normal(0, 3e-4, (64, 64))
    dfc = {"width_mm": 0.08, "depth_mm": 0.002, "length_mm": 0.6, "angle_deg": 30.0}
    cands = {"a": ring(30), "b": ring(70)}
    a = light_plan(bg, 0.02, dfc, cands, pairs=False, check_size=False, surface="satin")
    k = 1000.0                                        # the same in micrometres
    b = light_plan(bg * k, 0.02 * k, {kk: (v * k if kk != "angle_deg" else v) for kk, v in dfc.items()},
                   {"a": ring(30, k), "b": ring(70, k)}, camera_z_mm=300.0 * k, pairs=False, check_size=False, surface="satin")
    c = light_plan(bg + 1e6, 0.02, dfc, cands, pairs=False, check_size=False, surface="satin")
    # at 1e9 mm a float holds heights to about 1e-7 mm only, a third of this texture's 3e-4 mm: close, not equal
    e = light_plan(bg + 1e9, 0.02, dfc, cands, pairs=False, check_size=False, surface="satin")
    assert len(a["table"]) == len(b["table"]) == len(c["table"]) == len(e["table"]) == len(cands)
    for x, y, z, f in zip(a["table"], b["table"], c["table"], e["table"]):
        assert x["light"] == y["light"] == z["light"] == f["light"]
        assert x["score"] == pytest.approx(y["score"], rel=1e-9, abs=0)
        assert x["score"] == pytest.approx(z["score"], rel=1e-6, abs=0)
        assert x["score"] == pytest.approx(f["score"], rel=1e-3, abs=0)


def test_mirrored_defect_on_a_symmetric_setup_scores_the_same():
    cands = {"r": ring(40)}
    base = {"width_mm": 0.08, "depth_mm": 0.002, "length_mm": 0.6}
    s = [light_plan(np.zeros((64, 64)), 0.02, dict(base, angle_deg=a, center_mm=c), cands, pairs=False,
                    check_size=False, surface="satin")["table"][0]["score"] for a, c in ((25.0, (0.1, 0.05)), (155.0, (-0.1, 0.05)))]
    assert s[0] == pytest.approx(s[1], rel=1e-6, abs=0)


def test_unknown_angle_takes_the_worst_and_pairs_judged_apart_help():
    bar = I.light_source("bar", radius_mm=100.0, height_mm=40.0, n=24, length_mm=60.0)
    cands = {"bar y": bar, "bar x": turn_light(bar, -90.0)}
    r = light_plan(np.zeros((64, 64)), 0.02, {"width_mm": 0.08, "depth_mm": 0.002, "length_mm": 0.6,
                                              "angle_deg": None}, cands, surface="satin", n_angles=8,
                   check_size=False)
    best = r["table"][0]
    assert best["score"] == pytest.approx(min(best["score_by_angle"]), rel=1e-12, abs=0)
    pr = r["pairs"][0]
    assert pr["separate"] >= max(x["score"] for x in r["table"]) * (1 - 1e-12)
    assert "combined" in pr
    json.loads(json.dumps(r))                          # plain numbers only


def test_shadows_are_said_and_change_a_grazing_light():
    g = groove((64, 64), 0.02, 0.2, 0.05, 0.8, 0.0)
    low = I.light_source("point", position=(0.0, 100.0, 5.0))
    a = height_render(g, 0.02, low)
    b = height_render(g, 0.02, low, shadows=True)
    assert not a["shadows"] and b["shadows"]
    assert len(a["notes"]) > 0
    assert any("not computed" in t and "shadow" in t for t in a["notes"])
    assert np.sum(b["image"]) < np.sum(a["image"])


def test_a_slanted_defect_is_judged_like_a_straight_one():
    # a ring is the same from every side: the score must not depend on how the pixel grid cuts the defect
    r = light_plan(np.zeros((96, 96)), 0.02, {"width_mm": 0.2, "depth_mm": 0.005, "length_mm": 1.2, "angle_deg": None},
                   {"r": ring(45)}, noise=1e-3, n_angles=8, pairs=False, check_size=False, surface="satin")
    s = r["table"][0]["score_by_angle"]
    assert max(s) / min(s) < 1.03
    one = light_plan(np.zeros((96, 96)), 0.02, {"width_mm": 0.2, "depth_mm": 0.005, "length_mm": 1.2,
                                                "angle_deg": None}, {"r": ring(45)}, noise=1e-3, n_angles=8,
                     pairs=False, check_size=False, supersample=1, surface="satin")["table"][0]["score_by_angle"]
    # 溝の解析法線で、中心だけを標本化しても傾きの差が小さい。
    # Analytic groove normals keep angular variation small even at detector centres.
    assert max(one) / min(one) < 1.03


def test_gates_and_refusals():
    cands = {"r": ring(40)}
    bg = np.zeros((64, 64))
    ok = {"length_mm": 0.6, "depth_mm": 0.002, "angle_deg": 0.0}
    light_plan(bg, 0.02, dict(ok, width_mm=0.044), cands, check_size=False, surface="satin")      # 2.2 pixels: taken
    with pytest.raises(ValueError, match="2 pixels"):
        light_plan(bg, 0.02, dict(ok, width_mm=0.036), cands, check_size=False, surface="satin")  # 1.8 pixels: refused
    with pytest.raises(ValueError, match="noise"):
        light_plan(bg, 0.02, dict(ok, width_mm=0.08), cands, noise=0.0, surface="satin")
    with pytest.raises(ValueError, match="finite"):
        light_plan(np.where(np.eye(64) > 0, np.nan, 0.0), 0.02, dict(ok, width_mm=0.08), cands, surface="satin")
    with pytest.raises(ValueError, match="does not fit"):
        light_plan(bg, 0.02, dict(ok, width_mm=0.08, length_mm=2.0), cands, surface="satin")
    # a defect exactly as long as the field is taken
    light_plan(bg, 0.02, dict(ok, width_mm=0.08, length_mm=63 * 0.02 - 0.08), cands, check_size=False, surface="satin")


def test_a_defect_along_the_lay_scores_lower_than_across():
    rng = np.random.default_rng(3)
    n = 96
    k = np.fft.fftfreq(n)
    KY, KX = np.meshgrid(k, k, indexing="ij")
    z = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * np.exp(-0.5 * ((KX * 40) ** 2 + (KY * 1.5) ** 2))))
    lay = z / z.std() * 3e-4                           # shallow marks along x
    # a quiet camera, so that the surface's own variation is what the defect has to beat
    r = light_plan(lay, 0.02, {"width_mm": 0.08, "depth_mm": 0.002, "length_mm": 1.2, "angle_deg": None},
                   {"r": ring(45)}, surface="satin", noise=1e-7, n_angles=4, pairs=False, check_size=False)
    s = r["table"][0]["score_by_angle"]                # angles 0, 45, 90, 135
    assert s[0] < 0.7 * s[2]
    assert r["table"][0]["worst_angle_deg"] == 0.0


def test_order_of_the_candidates_does_not_matter():
    cands = [("a", ring(20)), ("b", ring(50)), ("c", I.light_source("dome", radius_mm=150.0, n=48))]
    dfc = {"width_mm": 0.08, "depth_mm": 0.002, "length_mm": 0.6, "angle_deg": None}
    x = light_plan(np.zeros((64, 64)), 0.02, dfc, dict(cands), n_angles=4, check_size=False, surface="satin")
    y = light_plan(np.zeros((64, 64)), 0.02, dfc, dict(cands[::-1]), n_angles=4, check_size=False, surface="satin")
    assert [r["light"] for r in x["table"]] == [r["light"] for r in y["table"]]
    assert [r["score"] for r in x["table"]] == pytest.approx([r["score"] for r in y["table"]], rel=1e-12, abs=0)
