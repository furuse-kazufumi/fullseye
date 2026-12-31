"""Pin the complete operator dependency contract after SPD8.

SPD8 の遅延 import 後も、全 operator の必要依存契約を固定する。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import imgevolve

from conftest import _have_backend


ROOT = Path(__file__).resolve().parents[1]
_FULL_CONTRACT_PATH = ROOT / "docs" / "OP_INDEX.json"

# The generated full-install contract contains optional families that legitimately
# disappear on smaller installs. 生成済みの完全環境契約から消えてよい族と、その理由。
_OPTIONAL_FAMILY_REQUIREMENTS = {
    "dl_": ("torch",),
    "xkor_": ("torch", "kornia"),
    "xmh_": ("mahotas",),
    "xwt_": ("pywt",),
    "xsitk_": ("SimpleITK",),
    "xcv3_": ("cv2.xfeatures2d",),
}


_NEW_IN_1_4_3 = frozenset(("gray_features",))


_NEW_IN_1_3_5 = frozenset((
    "angle_wrap", "annotate_shapes", "annotate_shapes_layout", "blob_select_at", "blob_select_in", "detect_shapes",
    "points_in_polygon", "polygon_select_at", "polygon_select_in", "region_select_at", "region_select_in",
    "shapes_drawing", "shapes_image", "shapes_relations", "shapes_text",
))


_NEW_IN_1_3_6 = frozenset((
    "camera_convention_find", "camera_conventions", "camera_model", "camera_pose_convert", "cloud_features",
    "cloud_groups", "cloud_make", "cloud_merge", "cloud_points", "cloud_read", "cloud_remove_outliers",
    "cloud_select", "cloud_select_groups", "cloud_select_in", "cloud_select_near", "cloud_take", "cloud_write",
    "contour_features", "contour_select", "group_assign", "group_count", "group_density", "group_kmeans",
    "group_label_convert", "group_labelimage", "group_mixture", "group_pixels", "gs_features", "gs_read",
    "gs_remove_floaters", "gs_select", "gs_take", "gs_to_cloud", "gs_write", "line_features", "line_parallel_pairs",
    "line_select", "mesh_cut_by_plane", "mesh_extrude_polygon", "mesh_from_shape", "mesh_revolve_polygon",
    "mesh_shadow_region", "object_items", "object_select", "object_suggest", "object_table", "plane_frame",
    "plane_points_to_polygon", "plane_points_to_xy", "plane_polygon_to_points", "plane_polygon_to_region",
    "plane_region_to_polygon", "plane_xy_to_points", "select_rows", "view_box_to_floor", "view_carry_to_faces",
    "view_carry_to_image", "view_carry_to_points", "view_pixels_to_points", "view_pixels_to_rays",
    "view_point_uncertainty", "view_points_to_pixels", "view_ray_hits", "view_region_to_points", "view_render",
    "view_visible_points", "view_visible_share",
))


_NEW_IN_1_4_2 = {"bent_sheet", "calibrate_sound_pressure", "read_wav_channels", "section_wall_thickness", "signal_level_intervals",
                 "spectrogram_calibrated"}
_NEW_IN_1_4_1 = {"depth_image", "depth_noise", "section_holes", "separation_check", "separation_picture"}
_NEW_IN_1_4_0 = frozenset((
    "apply_metrology_model_select", "edges_color_sub_pix_dizenzo", "edges_sub_pix_step", "effort_cost",
    "find_deformable_shape_model", "gravity_torque", "least_effort_pose", "love_kernel", "measure_curved_width",
    "potential_energy", "rectify_deformable_shape_match", "rough_contact", "roundness_profile",
))


_NEW_IN_1_3_9 = frozenset((
    "cone_flatten", "cylinder_flatten", "cylinder_from_edges", "cylinder_stitch", "depth_complete",
    "duct_flow", "good_shape_calibrate", "good_shape_drift", "good_shape_inspect", "good_shape_model",
    "good_shape_outline", "mesh_cut_open", "mesh_unfold", "mesh_unfold_length", "mesh_unfold_raster",
    "mesh_unfold_to_3d", "mesh_unfold_to_flat", "rs_correct", "rs_distort", "rs_estimate_from_line",
    "rs_estimate_motion", "surface_from_edges",
))


_NEW_IN_1_3_8 = frozenset((
    "annotate_formula", "annotate_formula_layout", "arm_attach", "arm_free_path", "arm_grasp",
    "arm_gripper_clearance", "arm_motion_clearance", "arm_reach", "arm_release", "arm_scene_read",
    "arm_scene_write", "arm_srdf_read", "arm_urdf_write", "arm_with_rods", "bos_density_from_temperature",
    "bos_measure", "bos_synth", "cable_properties", "cable_shape", "cable_stiffness_from_shape",
    "cad_compare_photo", "cad_read_step", "cad_solve_stress", "dic_displacement", "drift_audit_check",
    "drift_baseline", "drift_monitor", "drop_baseline_detect", "drop_contact_angles", "drop_profile",
    "drop_shape_fit", "formula_image", "formula_mathml", "formula_svg", "formula_values", "gaussian_puff",
    "grow_surface", "illuminant_estimate", "line_defects", "line_reference", "object_judge", "object_learn",
    "op_formula", "pour_from_tilt", "result_latex", "scalar_transport_2d", "scalar_transport_3d",
    "scratch_reference", "scratch_regions", "shallow_water_2d", "slosh_modes", "slosh_period_fit",
    "soft_box_mesh", "soft_equilibrium", "soft_grip", "soft_material", "soft_solid_mesh",
    "stress_from_strain", "stress_uncertainty", "surface_image", "surface_parts", "surface_recipes",
    "tank_drain", "thacker_bowl", "white_balance",
))
_NEW_IN_1_3_7 = frozenset((
    "arm_clearance", "arm_fk", "arm_from_dh", "arm_from_urdf", "arm_ik", "arm_ik_numeric", "arm_ik_pen",
    "arm_jacobian", "arm_manipulability", "arm_path", "arm_path_error", "arm_preset", "arm_with_tool",
    "arm_writing_path", "frame_from_marks", "frame_hand_eye", "frame_lookup", "frame_pose", "frame_pose_as",
    "frame_tree", "mt_distance", "mt_items", "mt_limit", "mt_optimize", "mt_ranges", "mt_space", "text_strokes",
))


def _requires_fingerprint(rows):
    payload = "\n".join(
        "%s\t%s" % (row["name"], json.dumps(row.get("requires", []), separators=(",", ":")))
        for row in sorted(rows, key=lambda row: row["name"])
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _assert_missing_ops_need_an_unavailable_backend(names):
    """Every filtered op needs an unavailable backend / 除外 op の依存欠けを確かめる。"""
    unexplained = {}
    for name in sorted(names):
        requirements = next(
            (deps for prefix, deps in _OPTIONAL_FAMILY_REQUIREMENTS.items()
             if name.startswith(prefix)),
            (),
        )
        unavailable = [dep for dep in requirements if not _have_backend(dep)]
        if not unavailable:
            unexplained[name] = requirements
    assert not unexplained, (
        "full-contract operators disappeared without an unavailable backend: %r"
        % unexplained
    )


def test_lazy_import_preserves_all_operator_requires():
    """Lazy requirements equal the pre-SPD8 contract for this install."""
    rows = imgevolve._build_op_index()["ops"]
    full_rows = json.loads(_FULL_CONTRACT_PATH.read_text(encoding="utf-8"))["ops"]
    by_name = {row["name"]: row for row in full_rows}
    live_names = {row["name"] for row in rows}

    assert len(by_name) == len(full_rows), "the full operator contract has duplicate names"
    assert not live_names - set(by_name), (
        "the live index contains operators absent from the pre-SPD8 contract: %r"
        % sorted(live_names - set(by_name))
    )

    # Compare the same installed vocabulary on both paths. 同じ環境で生きる行だけを比較する。
    expected = [by_name[name] for name in live_names]
    assert len(rows) == len(expected)
    assert sum(bool(row.get("requires")) for row in rows) == sum(
        bool(row.get("requires")) for row in expected
    )
    assert _requires_fingerprint(rows) == _requires_fingerprint(expected)

    missing = set(by_name) - live_names
    _assert_missing_ops_need_an_unavailable_backend(missing)
    if not missing:
        # Retain the measured full-install pins. 完全環境では従来の固定値も守る。
        assert len(rows) == 4077
        assert sum(bool(row.get("requires")) for row in rows) == 471
        assert _requires_fingerprint(rows) == (
            "2279c320413c00aff32c042ca780385143a5be3a67fff941194e7c6ef22d4a09"
        )
        # Without the 1 of 1.4.3 (it needs no extra): what was measured for 1.4.2. 1.4.2 までの分は前の値のまま。
        rows = [row for row in rows if row["name"] not in _NEW_IN_1_4_3]
        assert len(rows) == 4076
        assert sum(bool(row.get("requires")) for row in rows) == 471
        assert _requires_fingerprint(rows) == (
            "8e7654c185670cde4a78ea72108001294218b19914d02329c02766753095a460"
        )
        # Without the 6 of 1.4.2 (none needs an extra): what was measured for 1.4.1. 1.4.1 までの分は前の値のまま。
        rows = [row for row in rows if row["name"] not in _NEW_IN_1_4_2]
        assert len(rows) == 4070
        assert sum(bool(row.get("requires")) for row in rows) == 471
        assert _requires_fingerprint(rows) == (
            "722aa95b4707802838d752ecae037c8e5eba7f46988530ffb1ba3cf039543b06"
        )
        # The operators of 1.4.0 without the 5 of 1.4.1: still what was measured then. 1.4.0 までの分は前の値のまま。
        rows = [row for row in rows if row["name"] not in _NEW_IN_1_4_1]
        assert len(rows) == 4065
        assert sum(bool(row.get("requires")) for row in rows) == 471
        assert _requires_fingerprint(rows) == (
            "ff609948821697640cb0d42067229c5f3bf9913a739d792bc1d159e36da7c077"
        )
        # The operators of 1.3.12 without the 13 of 1.4.0: still what was measured then. 1.3.12 までの分は前の値のまま。
        rows = [row for row in rows if row["name"] not in _NEW_IN_1_4_0]
        assert len(rows) == 4052
        assert sum(bool(row.get("requires")) for row in rows) == 469
        assert _requires_fingerprint(rows) == (
            "45e6955bdb6a3c1d0c39363215aa576e44efbcc618e99241e8729d2c61ddffed"
        )
        # The operators of 1.3.8 without those of 1.3.9: still what was measured then. 1.3.8 までの分は前の値のまま。
        before = [row for row in rows if row["name"] not in _NEW_IN_1_3_9]
        assert len(before) == 4030
        assert _requires_fingerprint(before) == (
            "a5931dfe9af490432c68a5711f680e6607671faea71d9d520618bf166d3f8c59"
        )
        # The operators of 1.3.7 without the 65 of 1.3.8: still what was measured then. 1.3.7 までの分は前の値のまま。
        before = [row for row in rows if row["name"] not in _NEW_IN_1_3_8 | _NEW_IN_1_3_9]
        assert len(before) == 3965
        assert _requires_fingerprint(before) == (
            "43de3e779bebeb25b3a23341f3fbfa609fe919dfc6e76aa80f3efa9762fa6c88"
        )
        # The operators of 1.3.6 without the 27 of 1.3.7: still what was measured then. 1.3.6 までの分は前の値のまま。
        before = [row for row in rows if row["name"] not in _NEW_IN_1_3_7 | _NEW_IN_1_3_8 | _NEW_IN_1_3_9]
        assert len(before) == 3938
        assert _requires_fingerprint(before) == (
            "7484c9a44e8e4310b781063a4b759770707269323f03fefe04a42abf72e65de1"
        )
        # The operators of 1.3.5 without the 67 of 1.3.6: still what was measured then. 1.3.5 までの分は前の値のまま。
        before = [row for row in rows if row["name"] not in _NEW_IN_1_3_6 | _NEW_IN_1_3_7 | _NEW_IN_1_3_8 | _NEW_IN_1_3_9]
        assert len(before) == 3871
        assert _requires_fingerprint(before) == (
            "8c6ce7739c050f86365b034309174680ae5925b6559dcecb1bf891db1bdac791"
        )
        # The operators of 1.3.4 without the 15 of 1.3.5: still what was measured then. 1.3.4 までの分は前の値のまま。
        before = [row for row in rows if row["name"] not in _NEW_IN_1_3_5 | _NEW_IN_1_3_6 | _NEW_IN_1_3_7 | _NEW_IN_1_3_8 | _NEW_IN_1_3_9]
        assert len(before) == 3856
        assert _requires_fingerprint(before) == (
            "a0789b57734e9ec20d7cdca2f71f07bff1c16efe4abf0b3b3eb3b717f68d3f92"
        )
