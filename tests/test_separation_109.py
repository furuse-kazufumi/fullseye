"""Robot-to-person distance from depth cameras, never calling hidden space free (R109 I)."""
import inspect
import json
import textwrap
import math

import numpy as np
from scipy import ndimage
import pytest

import separation
from separation import depth_image


def separation_check(cameras, robot, **args):
    """Call with unstated error allowances written out as unknown and the facts about the pictures given."""
    return separation.separation_check(cameras, robot, **{**ERRORS, **FACTS, **args})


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
TIMING = {"human_speed_mm_s": 1600.0, "robot_speed_mm_s": 250.0, "reaction_s": 0.1, "stop_time_s": 0.2,
          "stop_distance_mm": 25.0, "intrusion_mm": 0.0, "max_range_mm": None}
ERRORS = {"depth_sd_mm": None, "robot_pose_error_mm": None, "calibration_error_mm": None}
FACTS = {"picture_age_s": 0, "camera_time_spread_s": 0, "raw_depth": True, "dark_objects_read_zero": False}
CHECK = dict(TIMING, smallest_object_mm=180.0)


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
    r = separation_check(shoot([TOP]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **CHECK)
    assert r["notes"][0].startswith("this is not a safety device")
    assert len(r["notes"]) > 0
    assert any("calibration error" in n for n in r["notes"])


def test_distance_to_a_box_matches_the_closed_form():
    robot = {"spheres": [((0.0, 0.0, 1000.0), 300.0)]}
    cam = camera((0.0, 0.0, 2500.0), (0.0, 0.0, 0.0), w=320, h=240, f=220.0)
    box = ((800.0, -100.0, 0.0), (1000.0, 100.0, 1500.0))         # its face 500 mm from the sphere
    for v in (100.0, 50.0):
        r = separation_check(shoot([cam], robot, boxes=[box]), robot, bounds_mm=[[-1500, -1500, 0],
                                                                                  [1500, 1500, 2000]],
                             voxel_mm=v, floor_z_mm=0.0, depth_sd_mm=1.0, **CHECK)
        no = r["nearest_occupied"]
        assert no["lower_bound_mm"] <= 500.0 <= no["distance_mm"] + 0.5
        assert no["distance_mm"] == pytest.approx(500.0, abs=5.0)
        assert 500.0 - no["lower_bound_mm"] < 12.0


def test_required_distance_formula():
    r = separation_check(shoot([TOP]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, smallest_object_mm=180.0,
                         human_speed_mm_s=1600.0, robot_speed_mm_s=500.0, reaction_s=0.1, stop_time_s=0.3,
                         stop_distance_mm=60.0, max_range_mm=None, intrusion_mm=80.0, depth_sd_mm=2.0, k_sigma=3.0,
                         robot_pose_error_mm=4.0, calibration_error_mm=5.0)
    h = 0.5 * math.sqrt(3.0) * 100.0
    want = 1600 * 0.4 + 500 * 0.1 + 60 + 80 + (6 + 5 + h) + 4
    assert r["required_mm"] == pytest.approx(want, rel=1e-12, abs=0)
    assert "choose every value" in r["source"]


def test_a_person_hidden_under_the_arm_is_never_clear():
    # seen only from above, a crouching person under the robot's arm is hidden; the answer must not be clear
    for x in (200.0, 300.0, 400.0):
        person = ((x, 0.0, 100.0), (x, 0.0, 450.0), 90.0)
        r = separation_check(shoot([TOP], extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0,
                             depth_sd_mm=2.0, calibration_error_mm=5.0, **CHECK)
        assert r["status"] in ("unknown", "too_close")
        assert r["status"] != "nothing_found_nearer"


def test_ring_of_cameras_person_at_0_9_1_1_and_1_3_of_the_required_distance():
    base = separation_check(shoot(RING), ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0, depth_sd_mm=2.0,
                            calibration_error_mm=5.0, **CHECK)
    assert base["status"] == "nothing_found_nearer"
    assert base["summary"].startswith("no object of at least 180 mm is nearer than S")
    S = base["required_mm"]
    reach = 300.0 + 220.0                         # the sphere's far side along +x
    got = {}
    for f in (0.9, 1.1, 1.3):
        x = reach + f * S + 150.0                 # the person's surface f x S from the sphere
        person = ((x, 0.0, 150.0), (x, 0.0, 1500.0), 150.0)
        r = separation_check(shoot(RING, extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0,
                             depth_sd_mm=2.0, calibration_error_mm=5.0, **CHECK)
        got[f] = r["status"]
        assert r["nearest_occupied"]["lower_bound_mm"] <= f * S + 1e-6
    assert got == {0.9: "too_close", 1.1: "nothing_found_nearer", 1.3: "nothing_found_nearer"}


def test_holes_and_a_blind_camera_are_not_free():
    cams = shoot(RING)
    blind = [dict(c) for c in cams]
    for c in blind:
        c["depth_mm"] = np.full_like(c["depth_mm"], np.nan)
    r = separation_check(blind, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **CHECK)
    assert r["status"] == "unknown" and r["cubes"]["free"] == 0
    half = [dict(c) for c in cams]
    for c in half:
        d = c["depth_mm"].copy()
        d[:, : d.shape[1] // 2] = np.nan
        c["depth_mm"] = d
    a = separation_check(cams, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **CHECK)
    b = separation_check(half, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, floor_z_mm=0.0, **CHECK)
    assert b["cubes"]["free"] < a["cubes"]["free"]
    assert b["status"] != "nothing_found_nearer" or a["status"] == "nothing_found_nearer"


def test_same_answer_for_shifted_scaled_and_reordered_cameras():
    person = ((1300.0, 200.0, 150.0), (1300.0, 200.0, 1500.0), 150.0)
    kw = dict(floor_z_mm=0.0, depth_sd_mm=2.0, calibration_error_mm=5.0, **CHECK)
    a = separation_check(shoot(RING, extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **kw)
    b = separation_check(shoot(RING, extra=[person])[::-1], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **kw)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    cams = shoot(RING, extra=[person])
    for order in ((0, 2, 4, 1, 3), (1, 3, 4, 0, 2), (3, 2, 1, 4, 0), (4, 0, 3, 1, 2)):      # sums over the cameras gave another last digit here
        b = separation_check([cams[i] for i in order], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **kw)
        assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True), order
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
        separation_check([bad], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **CHECK)
    with pytest.raises(ValueError, match="depth_mm must be"):
        separation_check([dict(cams[0], depth_mm=np.ones((5, 5)))], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **CHECK)
    with pytest.raises(ValueError, match="above 0"):
        separation_check([dict(cams[0], depth_mm=-cams[0]["depth_mm"])], ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0,
                         **CHECK)
    with pytest.raises(ValueError, match="too many"):
        separation_check(cams, ROBOT, bounds_mm=BOUNDS, voxel_mm=10.0, **CHECK)
    with pytest.raises(ValueError, match="sphere or capsule"):
        separation_check(cams, {}, bounds_mm=BOUNDS, voxel_mm=100.0, **CHECK)
    with pytest.raises(ValueError, match="max > min"):
        separation_check(cams, ROBOT, bounds_mm=[[0, 0, 0], [0, 1, 1]], voxel_mm=100.0, **CHECK)


UPRIGHT = {"capsules": [((0.0, 0.0, -180.0), (0.0, 0.0, 280.0), 110.0)]}
UPRIGHT_BOUNDS = [[-1000.0, -1000.0, 0.0], [1000.0, 1000.0, 1100.0]]


@pytest.fixture
def observed_upright():
    """Empty exact model with four low views. / 四台の低い視点で観測した正確なモデルと空の周囲。"""
    views = [TOP] + [camera((*c["t_mm"][:2], 260.0), (0.0, 0.0, 280.0)) for c in RING[1:]]
    cams = shoot(views, UPRIGHT)
    # The fixture's exact scene contains only the capsule and floor, over every pixel footprint.
    # この試験の厳密な場面では、全画素の視野にカプセルと床しかない。
    for cam in cams:
        cam["model_clear_mm"] = np.full_like(cam["depth_mm"], 5000.0)
    return cams


@pytest.mark.parametrize("voxel", [50.0, 80.0])
def test_five_views_clear_with_verified_coverage(observed_upright, voxel):
    args = dict(bounds_mm=UPRIGHT_BOUNDS, voxel_mm=voxel, floor_z_mm=0.0, calibration_error_mm=0.0, **CHECK)
    out = separation_check(observed_upright, UPRIGHT, **args)
    assert out["status"] == "nothing_found_nearer"
    assert out["nearest_occupied"] is None
    assert out["cubes"]["unknown"] == 0
    assert out["nearest_unknown"]["lower_bound_mm"] == pytest.approx(1100.0 - 280.0 - 110.0)
    raw = [dict(cam, model_clear_mm=np.full_like(cam["depth_mm"], np.nan)) for cam in observed_upright]
    raw_result = separation_check(raw, UPRIGHT, **args)
    assert raw_result["status"] == "nothing_found_nearer"
    assert raw_result["cubes"]["unknown"] > 0
    noisy = separation_check(observed_upright, UPRIGHT, **dict(args, depth_sd_mm=1.0))
    assert noisy["status"] == "nothing_found_nearer"
    assert len(noisy["notes"]) > 0
    assert any("requires zero depth" in note for note in noisy["notes"])


def test_exterior_of_clipped_bounds_is_unseen_and_floor_stays_excluded(observed_upright):
    cropped = [[-1000.0, -1000.0, 0.0], [630.0, 1000.0, 1100.0]]
    args = dict(voxel_mm=50.0, floor_z_mm=0.0, calibration_error_mm=0.0, **CHECK)
    r = separation_check(observed_upright, UPRIGHT, bounds_mm=cropped, **args)
    assert r["status"] == "unknown"
    assert r["nearest_outside"]["from"] == "bounds_mm x-max"
    assert r["nearest_outside"]["lower_bound_mm"] == pytest.approx(630.0 - 110.0)
    enough = math.ceil(110.0 + r["required_mm"])
    assert len(r["notes"]) > 0
    assert any("x-max" in note and f"at least {enough} mm" in note for note in r["notes"])
    restored = [[-1000.0, -1000.0, -150.0], [enough + args["voxel_mm"], 1000.0, 1100.0]]
    out = separation_check(observed_upright, UPRIGHT, bounds_mm=restored, **args)
    assert out["status"] == "nothing_found_nearer"
    assert out["nearest_outside"]["lower_bound_mm"] >= out["required_mm"]
    assert len(out["notes"]) > 0
    assert not any("z-min" in note for note in out["notes"])
    raised = [[-1000.0, -1000.0, 7.0], [1000.0, 1000.0, 1100.0]]
    out = separation_check(observed_upright, UPRIGHT, bounds_mm=raised, **args)
    assert out["status"] == "unknown"
    assert len(out["notes"]) > 0
    assert any("z-min" in note and "at most 0 mm" in note for note in out["notes"])


def test_out_of_bounds_measurement_still_counts():
    person = ((1000.0, 0.0, 0.0), (1000.0, 0.0, 1500.0), 150.0)
    r = separation_check(shoot(RING, extra=[person]), ROBOT, bounds_mm=[[-600, -600, 0], [600, 600, 2200]],
                         voxel_mm=50.0, floor_z_mm=0.0, calibration_error_mm=5.0, **CHECK)
    assert r["status"] == "too_close"
    assert r["nearest_occupied"]["distance_mm"] == pytest.approx(330.0, abs=1.0)
    assert r["nearest_occupied"]["where_mm"][0] >= 850.0
    assert r["nearest_occupied"]["lower_bound_mm"] < 330.0
    assert len(r["notes"]) > 0
    assert any("x-max" in note and "600 mm" in note for note in r["notes"])


def test_raised_return_survives_floor_filter_even_when_blended():
    box = ((650.0, -80.0, 0.0), (810.0, 80.0, 0.25))
    baseline = shoot(RING)
    cams = shoot(RING, boxes=[box])
    for empty, cam in zip(baseline, cams):
        a, b = empty["depth_mm"], cam["depth_mm"]
        blend = np.isfinite(a) & np.isfinite(b) & (b < a)
        b[blend] = 0.5 * (a[blend] + b[blend])
    r = separation_check(cams, ROBOT, bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0, **CHECK)
    assert r["status"] in ("too_close", "edge_pixels_only")
    near = r["nearest_occupied"] or r["nearest_edge"]
    assert near["distance_mm"] == pytest.approx(520.0, abs=18.0)
    assert near["where_mm"][2] == pytest.approx(0.125)


@pytest.mark.parametrize("voxel, margin", [(40.0, None), (50.0, 0.0)])
def test_noise_and_margins_do_not_erase_a_return_on_the_arm(voxel, margin):
    hand = ((200.0, -50.0, 1218.0), (400.0, 50.0, 1240.0))
    r = separation_check(shoot(RING, boxes=[hand]), ROBOT, bounds_mm=BOUNDS, voxel_mm=voxel, floor_z_mm=0.0,
                         calibration_error_mm=5.0, depth_sd_mm=15.0, margin_mm=margin, robot_margin_mm=margin, **CHECK)
    assert r["status"] == "few_near_readings"
    assert r["nearest_few"]["lower_bound_mm"] < 0.0
    assert r["nearest_few"]["where_mm"][2] >= 1218.0


def test_subpixel_object_in_arm_shadow_is_indistinguishable_from_empty():
    body = np.array((300.0, 0.0, 777.0))
    radius = 1.0
    centre, arm_radius = ROBOT["spheres"][0]
    empty = shoot(RING)
    hidden = shoot(RING, extra=[(body, body, radius)])
    for a, b in zip(empty, hidden):
        eye = np.asarray(a["t_mm"])
        ray = body - eye
        t = (np.asarray(centre) - eye) @ ray / (ray @ ray)
        assert 0 < t < 1
        assert np.linalg.norm(eye + t * ray - centre) + radius < arm_radius
        np.testing.assert_array_equal(a["depth_mm"], b["depth_mm"])
        # Even continuous evidence up to the known model cannot see behind it.
        # モデル面まで連続した証拠があっても、その裏側は見えない。
        a["model_clear_mm"] = b["model_clear_mm"] = np.full_like(a["depth_mm"], 5000.0)
    args = dict(bounds_mm=BOUNDS, voxel_mm=50.0, floor_z_mm=0.0, **CHECK)
    assert separation_check(empty, ROBOT, **args)["status"] == "nothing_found_nearer"
    assert separation_check(hidden, ROBOT, **args)["status"] == "nothing_found_nearer"


@pytest.mark.parametrize("shapes", [
    {"spheres": [((0, 0, 700), 50)]},
    {"capsules": [((0, 0, 650), (0, 0, 850), 50)]},
    {"boxes": [((-50, -50, 650), (50, 50, 850))]},
])
def test_camera_inside_a_solid_has_no_depth_visibility(shapes):
    cam = camera((0, 0, 700), (0, 0, 0))
    assert np.isnan(depth_image(cam, **shapes)).all()


def test_camera_inside_declared_robot_cannot_carve_from_exit_depths():
    eye = (0.0, 0.0, 1000.0)
    cam = camera(eye, (0, 0, 0))
    cam["depth_mm"] = np.full((cam["height"], cam["width"]), 500.0)
    cam["model_clear_mm"] = cam["depth_mm"] * 10
    r = separation_check(cam, {"spheres": [(eye, 150.0)]}, bounds_mm=BOUNDS, voxel_mm=100.0, **CHECK)
    assert r["status"] == "unknown"
    assert r["cubes"]["free"] == 0
    assert len(r["notes"]) > 0
    assert any("inside the robot" in note for note in r["notes"])


def test_off_axis_foreground_pixel_blocks_cell_with_unequal_focal_lengths():
    D = np.full((51, 321), 5000.0)
    D[25, 194] = 55.0
    cam = dict(fx=40., fy=17., cx=80., cy=25., width=321, height=51, R=np.eye(3), t_mm=(0, 0, 0), depth_mm=D)
    bounds = [[190.0, -20.0, 80.0], [230.0, 20.0, 120.0]]
    slope = (194.0 - cam["cx"]) / cam["fx"]
    assert slope * 55.0 < bounds[0][0] < slope * 80.0 < bounds[1][0]
    args = dict(bounds_mm=bounds, voxel_mm=40.0, margin_mm=0.0, robot_margin_mm=0.0, **CHECK)
    robot = {"spheres": [((-10000.0, 0.0, 1000.0), 50.0)]}
    r = separation_check(cam, robot, **args)
    assert r["cubes"]["unknown"] == 1
    assert r["cubes"]["free"] == r["cubes"]["occupied"] == 0
    D[25, 194] = np.nan
    assert separation_check(cam, robot, **args)["cubes"]["unknown"] == 1
    D[25, 194] = 5000.0
    assert separation_check(cam, robot, **args)["cubes"]["free"] == 1


def test_inconsistent_robot_pose_and_floor_do_not_give_clear(observed_upright):
    args = dict(bounds_mm=UPRIGHT_BOUNDS, voxel_mm=50.0, **CHECK)
    raised = separation_check(observed_upright, UPRIGHT, floor_z_mm=60.0, **args)
    assert raised["status"] == "unknown"
    assert len(raised["notes"]) > 0
    assert any("pass behind" in note for note in raised["notes"])
    above_cameras = separation_check(observed_upright, UPRIGHT, floor_z_mm=5000.0, **args)
    assert above_cameras["status"] == "unknown"
    assert len(above_cameras["notes"]) > 0
    assert any("camera evidence is unavailable" in note for note in above_cameras["notes"])
    wrong = {"capsules": [((450.0, 0.0, -180.0), (450.0, 0.0, 280.0), 110.0)]}
    shifted = separation_check(observed_upright, wrong, floor_z_mm=0.0, **args)
    assert shifted["status"] == "too_close"
    assert shifted["nearest_occupied"]["lower_bound_mm"] < shifted["required_mm"]
    assert len(shifted["notes"]) > 0
    assert any("pass behind" in note for note in shifted["notes"])


@pytest.mark.parametrize("bad", [-1.0, np.inf, -np.inf])
def test_invalid_depth_pixel_is_rejected(bad):
    cam, = shoot([TOP])
    cam["depth_mm"][0, 0] = bad
    with pytest.raises(ValueError, match="finite and above 0"):
        separation_check(cam, ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **CHECK)


def test_invalid_intrinsics_rotation_and_floor_are_rejected():
    cam, = shoot([TOP])
    args = dict(bounds_mm=BOUNDS, voxel_mm=100.0, **CHECK)
    with pytest.raises(ValueError, match="rotation"):
        separation_check(dict(cam, R=np.diag([1.0, 1.0, 1.01])), ROBOT, **args)
    with pytest.raises(ValueError, match="width and height must be integers"):
        separation_check(dict(cam, width=cam["width"] + 0.5), ROBOT, **args)
    with pytest.raises(ValueError, match="floor_z_mm must be finite"):
        separation_check(cam, ROBOT, floor_z_mm=np.nan, **args)


def test_very_large_clipped_cell_is_not_hidden_by_its_centre_inside_the_robot():
    cam = dict(TOP, depth_mm=np.full((TOP["height"], TOP["width"]), np.nan))
    robot = {"spheres": [((0.0, 0.0, 1000.0), 130.0)]}
    args = dict(bounds_mm=[[-1000, -1000, 0], [1000, 1000, 2000]], floor_z_mm=0.,
                smallest_object_mm=4200.0, **TIMING)
    r = separation_check(cam, robot, voxel_mm=2400.0, **args)
    assert r["status"] == "unknown"
    assert r["cubes"]["unknown"] == 1
    assert r["cubes"]["robot"] == 0
    assert r["nearest_outside"]["distance_mm"] == pytest.approx(1000.0 - 130.0)
    assert r["nearest_unknown"]["lower_bound_mm"] < r["required_mm"]
    with pytest.raises(ValueError, match="too many cubes"):
        separation_check(cam, robot, voxel_mm=1e-110, **args)


def test_hidden_ball_at_declared_diameter_names_a_gap():
    centre = np.array([300.0, 0.0, 680.0])
    radius = CHECK["smallest_object_mm"] / 2
    empty = shoot([TOP])
    hidden = shoot([TOP], extra=[(centre, centre, radius)])
    np.testing.assert_array_equal(empty[0]["depth_mm"], hidden[0]["depth_mm"])
    gap = np.linalg.norm(centre - ROBOT["spheres"][0][0]) - ROBOT["spheres"][0][1] - radius
    r = separation_check(hidden, ROBOT, bounds_mm=BOUNDS, voxel_mm=70.0, floor_z_mm=0.0, **CHECK)
    assert gap == 10.0 < r["required_mm"]
    assert r["status"] == "unknown"
    assert r["nearest_occupied"] is None
    assert r["nearest_unknown"]["from"] == "unseen ball centres"
    unseen = r["largest_unseen"]
    assert CHECK["smallest_object_mm"] <= unseen["diameter_mm"] <= unseen["diameter_upper_bound_mm"]
    assert np.linalg.norm(np.array(unseen["where_mm"]) - centre) < r["required_mm"]
    assert "Aim a camera" in r["summary"]


def test_smallest_object_is_required_and_reports_resolution_at_working_distance():
    cam = dict(TOP, depth_mm=np.full((TOP["height"], TOP["width"]), np.nan))
    args = dict(bounds_mm=UPRIGHT_BOUNDS, voxel_mm=50.0, floor_z_mm=0.0, **TIMING)
    with pytest.raises(TypeError, match="smallest_object_mm"):
        separation_check(cam, UPRIGHT, **args)
    r = separation_check(cam, UPRIGHT, smallest_object_mm=180.0, **args)
    assert r["smallest_supported_mm"] == pytest.approx(50.0 * math.sqrt(3))
    assert .9 * 3000.0 < r["resolution_mm"]["pixel_pitch_mm"] * 110.0 / math.sqrt(2) <= 3000.0
    low_res = dict(cam, fx=25.0, fy=40.0)
    cases = [(cam, 0., "voxel_mm"), (low_res, 0., "pixel_pitch_mm")]
    for view, sd, limiting_term in cases:
        supported = separation_check(view, UPRIGHT, smallest_object_mm=310.0, depth_sd_mm=sd, **args)
        limit = supported["smallest_supported_mm"]
        other = [value for term, value in supported["resolution_mm"].items() if term not in (limiting_term, "depth_noise_mm")]
        assert limit == supported["resolution_mm"][limiting_term] > max(other)
        with pytest.raises(ValueError, match=rf"smallest supported value of {limit} mm"):
            separation_check(view, UPRIGHT, smallest_object_mm=limit - 1., depth_sd_mm=sd, **args)


def _side_views(size, gap, width=160):
    """Five views around a ball robot, with a ball of the given diameter beside it."""
    centre = np.array([0.0, 0.0, 1500.0])
    robot = {"spheres": [(centre, 50.0)]}
    ball = (centre + [50.0 + gap + size / 2, 0.0, 0.0], size / 2)
    cams = [camera(centre + 1880.0 * np.array([0.0, math.cos(a), math.sin(a)]), centre, width, width * 3 // 4, .714 * width)
            for a in np.arange(5) * math.tau / 5 + .217]
    room = [((s * 2500 - 50, -2600, -1100), (s * 2500 + 50, 2600, 4100)) for s in (-1, 1)]
    room += [((-2600, s * 2500 - 50, -1100), (2600, s * 2500 + 50, 4100)) for s in (-1, 1)]
    room += [((-2600, -2600, z - 50), (2600, 2600, z + 50)) for z in (-1050, 4050)]
    args = dict(CHECK, bounds_mm=[centre - 260, centre + 260], voxel_mm=14.0, smallest_object_mm=float(size),
                calibration_error_mm=0.0, human_speed_mm_s=1450.0, robot_speed_mm_s=0.0, reaction_s=.06,
                stop_time_s=0.0, stop_distance_mm=0.0)
    return cams, robot, ball, room, args


def _blended(cam, balls, room):
    total = np.zeros((cam["height"], cam["width"]))
    for dx in (-.375, -.125, .125, .375):
        for dy in (-.375, -.125, .125, .375):
            total += depth_image(dict(cam, cx=cam["cx"] - dx, cy=cam["cy"] - dy), spheres=balls, boxes=room)
    return dict(cam, depth_mm=total / 16)


@pytest.mark.parametrize("size", [28.0, 37.0, 60.0, 130.0])
@pytest.mark.parametrize("gap", [40.0, 75.0, 90.0])
def test_blended_edge_pixels_are_not_evidence_of_free_space(size, gap):
    cams, robot, ball, room, args = _side_views(size, gap)
    r = separation_check([_blended(c, robot["spheres"] + [ball], room) for c in cams], robot, **args)
    assert gap < r["required_mm"] and r["status"] != "nothing_found_nearer"


def test_blended_robot_outline_is_not_an_object_or_a_contradiction():
    cams, robot, _, room, args = _side_views(130.0, 0.0)
    r = separation_check([_blended(c, robot["spheres"], room) for c in cams], robot, **dict(args, depth_sd_mm=3.0))
    assert r["status"] == "nothing_found_nearer"


@pytest.mark.parametrize("missing", [np.nan, 0.0, 6000.0, 65535.0])
def test_missing_returns_are_unseen_however_they_are_written(missing):
    cams, robot, ball, room, args = _side_views(130.0, 80.0)
    shots = []
    for c in cams:
        empty = depth_image(c, spheres=robot["spheres"], boxes=room)
        d = depth_image(c, spheres=robot["spheres"] + [ball], boxes=room)
        shots.append(dict(c, depth_mm=np.where(d != empty, missing, d)))
    r = separation_check(shots, robot, **dict(args, max_range_mm=6000.0))
    assert r["status"] == "unknown"


@pytest.mark.parametrize("name", ["max_range_mm", "human_speed_mm_s", "intrusion_mm", "stop_time_s", "stop_distance_mm",
                                  "depth_sd_mm", "robot_pose_error_mm", "calibration_error_mm"])
def test_values_chosen_by_the_user_have_no_default(name):
    args = {k: v for k, v in dict(CHECK, **ERRORS).items() if k != name}
    with pytest.raises(TypeError, match=name):
        separation.separation_check(shoot([TOP]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **args)


def test_answer_says_what_was_not_checked_and_too_close_skips_the_search(monkeypatch):
    cams, robot, ball, room, args = _side_views(130.0, 40.0)
    empty = separation_check([dict(c, depth_mm=depth_image(c, spheres=robot["spheres"], boxes=room)) for c in cams],
                             robot, **args)
    assert "smaller than 130 mm and the absence of people were not checked" in empty["summary"]
    monkeypatch.setattr("separation._unseen_balls", lambda *a: pytest.fail("search ran"))
    near = separation_check([dict(c, depth_mm=depth_image(c, spheres=robot["spheres"] + [ball], boxes=room))
                             for c in cams], robot, **args)
    assert near["status"] == "too_close" and near["largest_unseen"] is None


def test_unknown_error_allowances_are_named_in_the_answer():
    r = separation_check(shoot([TOP]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100.0, **dict(CHECK, depth_sd_mm=2.0))
    assert r["summary"].endswith("Not included, no value given: robot pose error, calibration error.")


def _two_part_robot(size, gap):
    cams, robot, ball, room, args = _side_views(size, gap)
    robot = {"spheres": robot["spheres"] + [((-70.0, 0.0, 1560.0), 45.0)]}
    return cams, robot, ball, room, dict(args, depth_sd_mm=1.0, bounds_mm=[[-420, -320, 1180], [320, 320, 1880]])


def test_blend_of_two_robot_parts_is_not_too_close():
    cams, robot, _, room, args = _two_part_robot(130.0, 0.0)
    r = separation_check([_blended(c, robot["spheres"], room) for c in cams], robot, **args)
    assert r["status"] in ("nothing_found_nearer", "edge_pixels_only")


@pytest.mark.parametrize("size", [50.0, 80.0])
@pytest.mark.parametrize("gap", [5.0, 25.0, 60.0])
def test_a_visible_hand_or_arm_is_not_set_aside_as_a_blend(size, gap):
    cams, robot, _, room, args = _two_part_robot(130.0, 0.0)
    ball = ((50.0 + gap + size / 2, 0.0, 1500.0), size / 2)
    r = separation_check([_blended(c, robot["spheres"] + [ball], room) for c in cams], robot, **args)
    assert r["status"] != "nothing_found_nearer"


ROOM_WALLS = [((-3100, -3100, -50), (-3000, 3100, 3100)), ((3000, -3100, -50), (3100, 3100, 3100)),
              ((-3100, -3100, -50), (3100, -3000, 3100)), ((-3100, 3000, -50), (3100, 3100, 3100))]


def _noisy_cell(objects=(), missing=0.0, seed=0, fixtures=None, **changes):
    """Five 160 x 120 views of the ring cell with noise growing as the square of the depth, not truncated."""
    rng = np.random.default_rng(seed)
    cams = [camera((100.0, 50.0, 2500.0), (0.0, 0.0, 500.0))]
    cams += [camera((1900 * math.cos(a), 1900 * math.sin(a), 1200.0), (0.0, 0.0, 500.0)) for a in np.arange(4) * 1.57 + .4]
    robot = {"capsules": [((0, 0, -80), (0, 0, 600), 80.0), ((0, 0, 600), (250, 0, 700), 50.0)]}
    shots = []
    for c in cams:
        z = depth_image(c, capsules=robot["capsules"] + list(objects), boxes=ROOM_WALLS, floor_z_mm=0.0)
        z = z + rng.normal(size=z.shape) * 2e-6 * z ** 2
        z[rng.random(z.shape) < missing] = np.nan
        shots.append(dict(c, depth_mm=z))
    args = dict(CHECK, smallest_object_mm=200.0, bounds_mm=[[-1100, -1100, 0], [1100, 1100, 1600]], voxel_mm=50.0,
                floor_z_mm=0.0, depth_sd_mm={"a_mm": 0.0, "b_per_mm": 2e-6}, fixtures=fixtures)
    return shots, robot, dict(args, **changes)


def test_outliers_of_growing_noise_do_not_decide_the_answer():
    shots, robot, args = _noisy_cell()
    r = separation_check(shots, robot, **args)
    assert r["status"] == "nothing_found_nearer"
    assert r["chance"]["set_aside"] > 0 and "set aside as noise" in r["summary"]
    assert 0 < r["chance"]["missed_object"] < 1e-4
    arrays = [dict(c, depth_sd_mm=2e-6 * np.square(c["depth_mm"])) for c in shots]
    assert separation_check(arrays, robot, **dict(args, depth_sd_mm=None))["status"] == "nothing_found_nearer"


@pytest.mark.parametrize("missing", [0.0, 0.2])
@pytest.mark.parametrize("radius", [20.0, 100.0])
def test_rod_and_person_stay_too_close_under_growing_noise(radius, missing):
    shots, robot, args = _noisy_cell([((450.0, 0.0, 100.0), (450.0, 0.0, 1300.0), radius)], missing)
    assert separation_check(shots, robot, **args)["status"] == "too_close"


def test_a_known_post_is_not_near_but_its_shadow_stays_unseen():
    post = ((0.0, 420.0, -80.0), (0.0, 420.0, 2300.0), 50.0)
    shots, robot, args = _noisy_cell([post])
    known = {"capsules": [post], "error_mm": 0.0}
    assert separation_check(shots, robot, **args)["status"] == "too_close"
    assert separation_check(shots, robot, **dict(args, fixtures=known))["status"] == "nothing_found_nearer"
    one = separation_check(shots[3:4], robot, **dict(args, fixtures=known))
    assert one["status"] == "unknown"
    with pytest.raises(ValueError, match="error_mm"):
        separation_check(shots, robot, **dict(args, fixtures={"capsules": [post]}))


def test_zero_means_not_measured_unless_the_caller_says_nothing_in_range():
    cams, robot, _, room, args = _side_views(130.0, 0.0)
    shots = [dict(c, depth_mm=np.nan_to_num(depth_image(c, spheres=robot["spheres"]))) for c in cams]
    args = dict(args, max_range_mm=6000.0)
    assert separation_check(shots, robot, **args)["status"] == "unknown"
    assert separation_check(shots, robot, **dict(args, zero_depth="nothing_in_range"))["status"] == "nothing_found_nearer"
    with pytest.raises(ValueError, match="needs max_range_mm"):
        separation_check(shots, robot, **dict(args, max_range_mm=None, zero_depth="nothing_in_range"))


def _shared_noise(rng, shape, width):
    """Noise that is the same over blocks of width x width pixels."""
    dy, dx = rng.integers(0, width, 2)
    values = rng.normal(size=(shape[0] // width + 2, shape[1] // width + 2))
    return np.kron(values, np.ones((width, width)))[dy:dy + shape[0], dx:dx + shape[1]]


@pytest.mark.parametrize("width", [1, 4, 8])
def test_depth_noise_measures_sd_and_the_width_noise_is_shared_over(width):
    rng = np.random.default_rng(2)
    frames = 2000.0 + 10.0 * np.stack([_shared_noise(rng, (60, 80), width) for _ in range(100)])
    frames[:, :3] = 0.0
    out = separation.depth_noise(frames)
    assert out["median_sd_mm"] == pytest.approx(10.0, rel=.05)
    assert out["noise_correlation_px"] == pytest.approx(width, rel=.1)
    assert np.isnan(out["sd_mm"][:3]).all() and out["pixels"] == 57 * 80
    with pytest.raises(ValueError, match="at least 10"):
        separation.depth_noise(frames[:5])


def test_a_block_of_shared_noise_is_a_group_only_for_independent_pixels():
    mask = np.zeros((120, 160), dtype=bool)
    mask[40:46, 50:56] = True
    deviation = np.where(mask, 3.6, 0.0)
    for width, found in ((1.0, True), (6.0, False)):
        _, _, large, chance = separation._split_by_chance(mask, deviation, mask.size, 3.0, True, width)
        assert large.any() == found and chance.sum() == (0 if found else 36)
    _, _, large, _ = separation._split_by_chance(mask, 3 * deviation, mask.size, 3.0, True, 6.0)
    assert large.sum() == 36


def test_an_empty_cell_with_shared_noise_is_answered():
    rng = np.random.default_rng(3)
    shots, robot, args = _noisy_cell()
    for c in shots:
        true = depth_image(c, capsules=robot["capsules"], boxes=ROOM_WALLS, floor_z_mm=0.0)
        c["depth_mm"] = true + 2e-6 * true ** 2 * _shared_noise(rng, true.shape, 4)
    assert separation_check(shots, robot, noise_correlation_px=4.0, **args)["status"] == "nothing_found_nearer"
    with pytest.raises(ValueError, match="1 .independent"):
        separation_check(shots, robot, noise_correlation_px=0.5, **args)


def test_rays_get_more_allowance_when_noise_is_shared():
    k = [separation._ray_sigmas(3.0, w) for w in (1.0, 2.0, 4.0, 8.0)]
    assert k[0] == 3.0 and k == sorted(k) and k[-1] < 6.0


def test_near_object_is_named_thin_and_the_reading_at_a_step_is_marked():
    rod = ((450.0, 0.0, 100.0), (450.0, 0.0, 1300.0), 20.0)
    shots, robot, args = _noisy_cell([rod])
    r = separation_check(shots, robot, **args)
    assert r["status"] == "too_close" and r["only_thinner_than_declared"] is True
    assert r["near_width_mm"] < 150 and r["nearest_occupied"]["edge_blend"] is True
    person = ((500.0, 0.0, 150.0), (500.0, 0.0, 1500.0), 150.0)
    shots, robot, args = _noisy_cell([person])
    r = separation_check(shots, robot, **args)
    assert r["status"] == "too_close" and r["only_thinner_than_declared"] is False
    assert r["nearest_clean"]["distance_mm"] >= r["nearest_occupied"]["distance_mm"]


def test_unknown_says_what_to_change():
    shots, robot, args = _noisy_cell(missing=0.4)
    few = separation_check(shots[:2], robot, **args)
    assert few["status"] == "unknown"
    assert any("no return" in a for a in few["advice"]) and any("Only 2 camera" in a for a in few["advice"])
    small = separation_check(shots, robot, **dict(args, bounds_mm=[[-400, -400, 0], [400, 400, 900]]))
    if small["status"] == "unknown":
        assert len(small["advice"]) > 0
        assert any("bounds_mm" in a and "at least" in a for a in small["advice"])
    with pytest.raises(ValueError, match="Use voxel_mm of at most 115.5"):
        separation_check(shots, robot, **dict(args, voxel_mm=150.0))


def test_chance_is_shared_by_all_cameras_and_model_edges_do_not_enlarge_a_group():
    one = separation._chance_rule(19200, 3.0, 4.0)
    eight = separation._chance_rule(19200, 3.0, 4.0, separation._CHANCE / 24)
    assert eight[1] >= one[1] and eight[2] > one[2]
    mask = np.zeros((40, 40), dtype=bool)
    mask[10:13, 10:20] = True
    deviation = np.where(mask, 3.5, 0.0)
    assert separation._split_by_chance(mask, deviation, 1600, 3.0, True, 1.0)[2].all(where=mask)
    assert not separation._split_by_chance(mask, deviation, 1600, 3.0, True, 1.0, blend=mask)[2].any()
    assert separation._split_by_chance(mask, 3 * deviation, 1600, 3.0, True, 1.0, blend=mask)[2].all(where=mask)


def test_search_stops_at_its_limit_with_unknown_and_says_so(monkeypatch):
    shots, robot, args = _noisy_cell()
    monkeypatch.setattr(separation, "_MAX_RAY_TESTS", 100)
    r = separation_check(shots, robot, **args)
    assert r["status"] == "unknown" and any("stopped at its limit" in a for a in r["advice"])


def test_age_and_spread_enlarge_what_is_needed():
    shots, robot, args = _noisy_cell()
    plain = separation_check(shots, robot, **args)
    assert plain["status"] == "nothing_found_nearer" and plain["missing_facts"] == []
    told = separation_check(shots, robot, picture_age_s=.1, **args)
    assert told["required_mm"] - plain["required_mm"] == pytest.approx(.1 * args["human_speed_mm_s"])
    late = separation_check(shots, robot, picture_age_s=.4, camera_time_spread_s=.4, **args)
    assert late["status"] == "unknown" and any("time spread" in a for a in late["advice"])
    with pytest.raises(ValueError, match="oldest picture"):
        separation_check(shots, robot, picture_age_s=.1, camera_time_spread_s=.2, **args)


@pytest.mark.parametrize("name", ["picture_age_s", "camera_time_spread_s", "raw_depth", "dark_objects_read_zero"])
def test_a_missing_fact_gives_unknown_and_names_itself(name):
    shots, robot, args = _noisy_cell()
    if name == "dark_objects_read_zero":
        args = {**args, "zero_depth": "nothing_in_range", "max_range_mm": 9000.}
    assert separation_check(shots, robot, **args)["status"] == "nothing_found_nearer"
    r = separation_check(shots, robot, **{**args, name: None})
    assert r["status"] == "unknown" and r["missing_facts"] == [name]
    assert len(r["advice"]) == 1 and name in r["advice"][0] and name in r["summary"]
    assert "=True" not in r["advice"][0] and "=False" not in r["advice"][0]


def test_summary_repeats_what_was_declared():
    shots, robot, args = _noisy_cell()
    r = separation_check(shots, robot, **{**args, "picture_age_s": .1, "camera_time_spread_s": .01})
    for words in ("oldest picture 0.1 s", "0.01 s between", "neither hole-filled nor averaged", "person at most 1600 mm/s"):
        assert words in r["summary"]
    r = separation_check(shots, robot, **{**args, "raw_depth": None})
    assert "hole-filled" not in r["summary"] and any("one trigger" in n for n in r["notes"])


def test_too_close_needs_no_facts():
    person = ((600., 0., 300.), (600., 0., 1500.), 150.)
    r = separation_check(shoot(RING, extra=[person]), ROBOT, bounds_mm=BOUNDS, voxel_mm=100., **CHECK, **dict.fromkeys(FACTS))
    assert r["status"] == "too_close"


@pytest.mark.parametrize("name, value, words", [
    ("human_speed_mm_s", 1.6, "mm/s"), ("human_speed_mm_s", 0, "above 0"), ("human_speed_mm_s", None, "must be a number"),
    ("robot_speed_mm_s", .5, "mm/s"), ("reaction_s", 100, "in s"), ("stop_time_s", 300, "in s"),
    ("stop_distance_mm", .06, "in mm"), ("intrusion_mm", .85, "in mm"), ("smallest_object_mm", .2, "in mm"),
    ("voxel_mm", .1, "too many cubes"), ("max_range_mm", 6., "in mm"), ("picture_age_s", 33, "in s"),
    ("raw_depth", False, "filled holes"), ("human_speed_mm_s", 160, "mm/s"), ("human_speed_mm_s", 16000, "mm/s"),
    ("human_speed_mm_s", 250, "pass 300"), ("robot_speed_mm_s", 5, "pass 10"), ("depth_sd_mm", .002, "in mm")])
def test_values_in_another_unit_are_refused(name, value, words):
    shots, robot, args = _noisy_cell()
    with pytest.raises(ValueError, match=words):
        separation_check(shots, robot, **{**args, name: value})


def test_robot_keys_and_depth_unit_are_checked():
    shots, robot, args = _noisy_cell()
    with pytest.raises(ValueError, match="unknown keys capsule"):
        separation_check(shots, {**robot, "capsule": []}, **args)
    with pytest.raises(ValueError, match="depth_mm in mm"):
        separation_check([dict(c, depth_mm=np.asarray(c["depth_mm"]) / 1000) for c in shots], robot, **args)


def test_copied_pixels_are_holes_and_plain_noise_is_not():
    r = np.random.default_rng(5)
    z = 3000 + r.normal(size=(120, 160)) * 5
    sigma = np.full(z.shape, 5.)
    assert separation._filled_holes(z, sigma, 1.).mean() < .001
    assert separation._filled_holes(np.round(z), sigma, 1.).mean() < .001
    z[40:70, 60:90] = z[40:70, 59:60]
    found = separation._filled_holes(z, sigma, 1.)
    assert found[40:70, 61:89].all() and found[:30].mean() < .001
    slope = 1 / (1 / 3000 + np.arange(160) * 1e-6 + np.arange(120)[:, None] * 2e-6)
    assert not separation._filled_holes(slope, sigma, 1.).any()


def test_advice_against_filling():
    shots, robot, args = _noisy_cell()
    holes = [dict(c, depth_mm=np.where(np.arange(np.shape(c["depth_mm"])[1]) % 160 > 70, np.nan, c["depth_mm"])) for c in shots]
    r = separation_check(holes, robot, **args)
    assert r["status"] == "unknown" and any("Do not fill" in a for a in r["advice"])


def test_example_in_the_help_runs_and_draws(capsys):
    # Python 3.13 and later take the common indent out of __doc__; inspect.getdoc gives the same text in every version.
    text = inspect.getdoc(separation.separation_check).split("Example / 最初の例:")[1].split("\nPass raw depth.")[0]
    space = {}
    exec(textwrap.dedent(text.strip("\n")), space)
    assert space["result"]["status"] == "nothing_found_nearer" and "nearer than S" in capsys.readouterr().out
    picture = space["picture"]
    assert picture.shape == (480, 480, 3) and picture.dtype == np.uint8
    for colour in ((110, 110, 110), (255, 226, 190), (30, 90, 200)):
        assert np.any(np.all(picture == colour, axis=-1))


@pytest.mark.parametrize("width", [1, 2, 4, 8])
@pytest.mark.parametrize("kind", ["block", "box", "gauss"])
def test_depth_noise_returns_the_size_and_width_of_made_noise(width, kind):
    r = np.random.default_rng(width)
    if kind == "block":
        e = np.repeat(np.repeat(r.normal(size=(40, 96 // width, 128 // width)), width, 1), width, 2)
    elif kind == "box":
        e = width * ndimage.uniform_filter(r.normal(size=(40, 96, 128)), (0, width, width), mode="wrap")
    else:
        s = width / math.sqrt(4 * math.pi) if width > 1 else 0
        e = ndimage.gaussian_filter(r.normal(size=(40, 96, 128)), (0, s, s), mode="wrap")
        e /= e.std()
    got = separation.depth_noise(2000 + 3 * e)
    assert got["noise_correlation_px"] == pytest.approx(width, rel=.12)
    assert got["median_sd_mm"] == pytest.approx(3, rel=.05)


def test_too_close_without_a_width_says_it_may_be_noise():
    person = ((600., 0., 300.), (600., 0., 1500.), 150.)
    args = dict(CHECK, bounds_mm=BOUNDS, voxel_mm=100., depth_sd_mm=2.)
    shots = shoot(RING, extra=[person])
    for width, said in ((None, True), (2., False)):
        r = separation_check(shots, ROBOT, noise_correlation_px=width, **args)
        assert r["status"] == "too_close" and any("clump of noise" in n for n in r["notes"]) == said


@pytest.mark.parametrize("speed, distance, words", [
    (2000., 300., None), (200., 300., "not cm/s"), (25., 3.75, None), (25., 7.5, None), (250., 0., "is 0 although"),
    (0., 0., None)])
def test_stop_distance_that_does_not_fit_the_speed_is_pointed_out(speed, distance, words):
    shots, robot, args = _noisy_cell()
    args = {**args, "robot_speed_mm_s": speed, "stop_time_s": .3, "stop_distance_mm": distance}
    r = separation_check(shots, robot, **args)
    said = [n for n in r["notes"] if "stop_distance_mm" in n]
    assert len(said) == (words is not None) and all(words in n for n in said)
    assert f"robot {speed:g} mm/s" in r["summary"]


def test_repeatability_is_accepted_as_an_error_but_pointed_out():
    shots, robot, args = _noisy_cell()
    r = separation_check(shots, robot, **{**args, "robot_pose_error_mm": .02, "calibration_error_mm": 1.})
    assert r["required_terms_mm"]["robot_pose_Z_r"] == .02
    assert sum("Repeatability" in n for n in r["notes"]) == 1
