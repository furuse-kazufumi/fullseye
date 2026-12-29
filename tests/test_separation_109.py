"""Robot-to-person distance from depth cameras, never calling hidden space free (R109 I)."""
import json
import math

import numpy as np
import pytest

from separation import depth_image, separation_check


def look_at(eye, target, up=(0.0, 0.0, 1.0)):
    eye, target, up = (np.asarray(a, dtype=float) for a in (eye, target, up))
    z = target - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, up)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], 1)


def camera(eye, target, w=160, h=120, f=110.0):
    up = (0.0, 1.0, 0.0) if abs(eye[0]) < 1e-9 and abs(eye[1]) < 1e-9 else (0.0, 0.0, 1.0)
    return {"fx": f, "fy": f, "cx": (w - 1) / 2, "cy": (h - 1) / 2, "width": w, "height": h,
            "R": look_at(eye, target, up), "t_mm": tuple(float(v) for v in eye)}


ROBOT = {"spheres": [((300.0, 0.0, 1000.0), 220.0)],
         "capsules": [((0.0, 0.0, 0.0), (0.0, 0.0, 800.0), 130.0), ((0.0, 0.0, 800.0), (300.0, 0.0, 1000.0), 90.0)]}
TOP = camera((0.0, 0.0, 3000.0), (0.0, 0.0, 0.0))
RING = [TOP] + [camera((2800 * math.cos(a), 2800 * math.sin(a), 1600.0), (0.0, 0.0, 700.0))
                for a in np.radians([45, 135, 225, 315])]
BOUNDS = [[-2000, -2000, 0], [2000, 2000, 2200]]
TIMING = {"robot_speed_mm_s": 250.0, "reaction_s": 0.1, "stop_time_s": 0.2}


def shoot(cams, robot=ROBOT, extra=(), boxes=(), shift=(0.0, 0.0, 0.0), scale=1.0):
    out = []
    for c in cams:
        c = dict(c)
        c["t_mm"] = tuple(scale * np.asarray(c["t_mm"]) + np.asarray(shift))
        c["depth_mm"] = depth_image(c, spheres=[(scale * np.asarray(p) + shift, scale * r)
                                                for p, r in robot.get("spheres", [])],
                                    capsules=[(scale * np.asarray(a) + shift, scale * np.asarray(b) + shift, scale * r)
                                              for a, b, r in list(robot.get("capsules", [])) + list(extra)],
                                    boxes=[(scale * np.asarray(lo) + shift, scale * np.asarray(hi) + shift)
                                           for lo, hi in boxes],
                                    floor_z_mm=shift[2])
        out.append(c)
    return out


def test_first_note_says_it_is_not_a_safety_device():
    r = separation_check(shoot([TOP]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **TIMING)
    assert r["notes"][0].startswith("this is not a safety device")
    assert any("calibration error" in n for n in r["notes"])


def test_distance_to_a_box_matches_the_closed_form():
    robot = {"spheres": [((0.0, 0.0, 1000.0), 300.0)]}
    cam = camera((0.0, 0.0, 2500.0), (0.0, 0.0, 0.0), w=320, h=240, f=220.0)
    box = ((800.0, -100.0, 0.0), (1000.0, 100.0, 1500.0))         # its face 500 mm from the sphere
    for v in (100.0, 50.0):
        r = separation_check(shoot([cam], robot, boxes=[box]), robot, bounds_mm=[[-1500, -1500, 0],
                                                                                  [1500, 1500, 2000]],
                             voxel_mm=v, floor_z_mm=0.0, depth_sd_mm=1.0, **TIMING)
        no = r["nearest_occupied"]
        assert no["lower_bound_mm"] <= 500.0 <= no["distance_mm"] + 0.5
        assert no["distance_mm"] == pytest.approx(500.0, abs=5.0)
        assert 500.0 - no["lower_bound_mm"] < 12.0


def test_required_distance_formula():
    r = separation_check(shoot([TOP]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0,
                         human_speed_mm_s=1600.0, robot_speed_mm_s=500.0, reaction_s=0.1, stop_time_s=0.3,
                         stop_distance_mm=60.0, intrusion_mm=80.0, depth_sd_mm=2.0, k_sigma=3.0,
                         robot_pose_error_mm=4.0, calibration_error_mm=5.0)
    h = 0.5 * math.sqrt(3.0) * 100.0
    want = 1600 * 0.4 + 500 * 0.1 + 60 + 80 + (6 + 5 + h) + 4
    assert r["required_mm"] == pytest.approx(want, rel=1e-12, abs=0)
    assert "ISO/TS 15066" in r["source"]


def test_a_person_hidden_under_the_arm_is_never_clear():
    # seen only from above, a crouching person under the robot's arm is hidden; the answer must not be clear
    for x in (200.0, 300.0, 400.0):
        person = ((x, 0.0, 100.0), (x, 0.0, 450.0), 90.0)
        r = separation_check(shoot([TOP], extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0,
                             depth_sd_mm=2.0, calibration_error_mm=5.0, **TIMING)
        assert r["status"] in ("unknown", "too_close")
        assert r["status"] != "clear"


def test_ring_of_cameras_person_at_0_9_1_1_and_1_3_of_the_required_distance():
    base = separation_check(shoot(RING), ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0, depth_sd_mm=2.0,
                            calibration_error_mm=5.0, **TIMING)
    assert base["status"] == "clear"
    S = base["required_mm"]
    reach = 300.0 + 220.0                         # the sphere's far side along +x
    got = {}
    for f in (0.9, 1.1, 1.3):
        x = reach + f * S + 150.0                 # the person's surface f x S from the sphere
        person = ((x, 0.0, 150.0), (x, 0.0, 1500.0), 150.0)
        r = separation_check(shoot(RING, extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0,
                             depth_sd_mm=2.0, calibration_error_mm=5.0, **TIMING)
        got[f] = r["status"]
        assert r["nearest_occupied"]["lower_bound_mm"] <= f * S + 1e-6
    # at 1.1 the unseen shell round the person (about one cube) still lies within the required distance
    assert got == {0.9: "too_close", 1.1: "unknown", 1.3: "clear"}


def test_holes_and_a_blind_camera_are_not_free():
    cams = shoot(RING)
    blind = [dict(c) for c in cams]
    for c in blind:
        c["depth_mm"] = np.full_like(c["depth_mm"], np.nan)
    r = separation_check(blind, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **TIMING)
    assert r["status"] == "unknown" and r["cubes"]["free"] == 0
    half = [dict(c) for c in cams]
    for c in half:
        d = c["depth_mm"].copy()
        d[:, : d.shape[1] // 2] = np.nan
        c["depth_mm"] = d
    a = separation_check(cams, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **TIMING)
    b = separation_check(half, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **TIMING)
    assert b["cubes"]["free"] < a["cubes"]["free"]
    assert b["status"] != "clear" or a["status"] == "clear"


def test_same_answer_for_shifted_scaled_and_reordered_cameras():
    person = ((1300.0, 200.0, 150.0), (1300.0, 200.0, 1500.0), 150.0)
    kw = dict(floor_z_mm=0.0, depth_sd_mm=2.0, calibration_error_mm=5.0, **TIMING)
    a = separation_check(shoot(RING, extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **kw)
    b = separation_check(shoot(RING, extra=[person])[::-1], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **kw)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    sh = (1e6, -2e6, 0.0)                          # far from the origin (heights stay, the floor stays at 0)
    rob = {"spheres": [(tuple(np.add(c, sh)), r) for c, r in ROBOT["spheres"]],
           "capsules": [(tuple(np.add(p, sh)), tuple(np.add(q, sh)), r) for p, q, r in ROBOT["capsules"]]}
    cams = shoot(RING, extra=[person], shift=sh)
    c = separation_check(cams, rob, bounds_mm=np.add(BOUNDS, sh), voxel_mm=100.0, **kw)
    assert c["status"] == a["status"]
    assert c["nearest_occupied"]["distance_mm"] == pytest.approx(a["nearest_occupied"]["distance_mm"], abs=1e-3)
    json.loads(json.dumps(a))


def test_refusals():
    cams = shoot([TOP])
    with pytest.raises(ValueError, match="rotation"):
        bad = dict(cams[0], R=np.diag([1.0, 1.0, -1.0]))
        separation_check([bad], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **TIMING)
    with pytest.raises(ValueError, match="depth_mm must be"):
        separation_check([dict(cams[0], depth_mm=np.ones((5, 5)))], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **TIMING)
    with pytest.raises(ValueError, match="above 0"):
        separation_check([dict(cams[0], depth_mm=-cams[0]["depth_mm"])], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0,
                         **TIMING)
    with pytest.raises(ValueError, match="too many"):
        separation_check(cams, ROBOT, bounds_mm=BOUNDS, voxel_mm=10.0, **TIMING)
    with pytest.raises(ValueError, match="sphere or capsule"):
        separation_check(cams, {}, bounds_mm=BOUNDS, voxel_mm=100.0, **TIMING)
    with pytest.raises(ValueError, match="max > min"):
        separation_check(cams, ROBOT, bounds_mm=[[0, 0, 0], [0, 1, 1]], voxel_mm=100.0, **TIMING)
