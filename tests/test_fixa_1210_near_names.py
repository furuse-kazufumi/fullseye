# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""FIXAb near-name corpus and shared-entry-point gates."""

import argparse
import json
from pathlib import Path

import api
import fullseye
import imgevolve
import opassist
import ops
import studio
import studio_search
from conftest import _have_backend
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.server import ArgError, _resolve_op


# Measured from c5a0cd96f5 with its own opassist.py; all 947 exact names were first.
_OP_FIND_129_TOP3 = json.loads(
    (Path(__file__).parent / "data" / "op_find_129_top3.json").read_text(encoding="utf-8")
)
# 1.3.4 corrected descriptions, and two neighbours moved; the exact name is still first. The measured table stays as it is.
# 1.3.4 で説明文を直したため隣が動いた 2 件。測った表は書き換えず、理由をここに書く。
_OP_FIND_129_TOP3.update({
    # 1.4.2: the help of the new bent_sheet has the word "sharp", with the score of lattice_moire_peak, and the names of one score are in
    # alphabetical order. read_wav_channels is one more name with "channel", so the word counts a little less for short names.
    # The exact name is still first. / 1.4.2: 新しい op 2 つ(説明に sharp、名前に channel)で同じ点の並びが動いた。先頭は同じ
    "cv_sharpen": ["cv_sharpen", "xsitk_laplacian_sharpen", "bent_sheet"],
    "access_channel": ["access_channel", "dual_kvp_channels", "photon_counting_channels"],
    # 1.3.9: cone_flatten has the word "flatten" in its name; with two more ops named "edges" the edge filters of the same score
    # stand before center_from_symmetric_edges. The exact name is still first.
    # 1.3.9: cone_flatten は名前に flatten を持つ。edges を名に持つ op が 2 本増え、同じ点の縁の op が前に来た。先頭は同じ
    "xsp_detrend_flatten": ["xsp_detrend_flatten", "background_flatten", "cone_flatten"],
    "edges_image": ["edges_image", "canny", "cv_canny"],
    # 1.3.9: mesh_cut_open (a tube cut open, to be laid flat) has the word "open" in its name / 名前に open を持つ新しい op
    "reg_open": ["reg_open", "cv_open", "mesh_cut_open"],
    "cv_open": ["cv_open", "mesh_cut_open", "fast_open_ops"],
    # 1.3.8: new operators for soft bodies and for the path of an arm have the word itself in their names
    # 1.3.8: 柔らかい物と腕の経路の新しい op が、同じ語を名前に持つので隣に来た
    "xmh_soft": ["xmh_soft", "soft_box_mesh", "soft_equilibrium"],
    # 1.3.9: the functions for a rolling shutter use "motion" and "shutter" too; they stand beside the one that draws the effect
    # 1.3.9: ローリングシャッターの新しい op が同じ語を使い、隣に来た。先頭は同じ
    "simulate_motion": ["simulate_motion", "arm_motion_clearance", "aug_motion_blur"],
    "aug_rolling_shutter": ["aug_rolling_shutter", "rs_correct", "rs_distort"],
    # 1.3.8: 65 new operators use the words gauss, mean, noise, line, grad; each counts a little less. The exact name is still
    # first, and a neighbour a point or two apart changed places
    # 1.3.8: 新しい 65 本が gauss・mean・noise などの語を使い、その語の重みが少し下がった。先頭は同じで、1〜2 点差の隣が入れ替わった
    "gauss_image": ["gauss_image", "gauss_filter", "adaptive_gauss_thresh"],
    "regiongrowing_mean": ["regiongrowing_mean", "hx_region_to_mean", "mc_sequential_mean"],
    "estimate_noise": ["estimate_noise", "add_noise_distribution", "add_noise_white"],
    "hough_line_trans": ["hough_line_trans", "hough_circle_trans", "cv_hough_circles"],
    "xsp_gauss_grad_mag": ["xsp_gauss_grad_mag", "xsk2_inv_gauss_grad", "cx_from_mag_phase"],
    # 1.3.7: new operators whose text speaks of the same thing stand third (the gap to a border, features worth using);
    # the four rectangles of gray_* have the same score as before among themselves, and now one more than cv_gradient
    # 1.3.7: 新しい op が 3 番目に来た 2 件と、同じ点だった隣の順が入れ替わった 1 件。名前どおりの 1 番目は変わらない
    "sk_clear_border": ["sk_clear_border", "it_add_image_border", "arm_clearance"],
    "cv_good_features": ["cv_good_features", "cv_min_eigen", "good_shape_calibrate"],  # 1.3.9: "good" is in its name / 名前に good を持つ
    "gray_range_rect": ["gray_range_rect", "gray_closing_rect", "gray_dilation_rect"],
    # robinson_dir (the same task with another mask) now stands before kirsch_plate_stress (mechanics)
    "kirsch_dir": ["kirsch_dir", "robinson_dir", "kirsch_plate_stress"],
    # r3_region_features (it returns the compactness of 3-D regions) ties with sg_slic_superpixels
    # 1.4.3: the help of contlength names compactness, which is made from the contour length
    "compactness": ["compactness", "compactness_xld", "contlength"],
    # 1.4.3: the helps name their neighbours (border rule, input). Every newcomer belongs to the word asked for: the other
    # rectangles of grey morphology, the 3-D top-hat, the other edge-preserving filter, and the operator whose help sends
    # colour pictures to rgb1_to_gray. / 説明が隣の op を名指すようになって並びが動いた。どれも関係のある op
    "gray_closing_rect": ["gray_closing_rect", "gray_dilation_rect", "gray_erosion_rect"],
    "gray_tophat": ["gray_tophat", "morph_tophat3d", "cv_tophat"],
    "guided_filter": ["guided_filter", "dl_guided_filter", "bilateral_filter"],
    "rgb1_to_gray": ["rgb1_to_gray", "cv_adaptive_mean", "rgb3_to_gray"],
    # 1.3.5: the text of separate_touching (volumes only) sends 2-D users to blob_count by name
    # 1.3.5: separate_touching(立体用)の説明が、2-D の人に blob_count を名指しで勧めるようになった
    "blob_count": ["blob_count", "blob_count_interval", "separate_touching"],
    # 1.3.5: contour_select selects contours by conditions; it stands before blob_select (label images)
    "select_contours": ["select_contours", "select_contours_xld", "contour_select"],
    # 1.3.6: group_kmeans (rows of a table) stands next to the k-means of the grey values
    "sg_kmeans_intensity": ["sg_kmeans_intensity", "group_kmeans", "intensity"],
    # 1.3.5: with line_parallel_pairs in the ledger, contour ops stand before car parking and radiative form factors
    # 1.3.6: cloud_remove_outliers makes the word "remove" less rare; the hole ops with score 20 stand in name order now
    "sk_remove_holes": ["sk_remove_holes", "fill_holes", "section_holes"],  # 1.4.1: see below / 下を参照
    # 1.3.6: with two more ops named "remove", "noise" is the rarer word: the noise ops with score 17 stand in name order
    "remove_noise_region": ["remove_noise_region", "cloud_remove_outliers", "depth_noise"],  # 1.4.1: see below / 下を参照
    # 1.3.6: contour_select has the same score as the two behind it, "select" being less rare now
    "select_contours_xld": ["select_contours_xld", "contour_select", "contour_to_world_plane_xld"],  # 1.4.0: see below / 下を参照
    "hx_gen_parallel_contour": ["hx_gen_parallel_contour", "gen_contour_region_xld", "gen_region_contour_xld"],
    # 1.3.6: 67 new ops share the words find, region, point, select, image, contour, so each of these words counts a little
    # less; the exact name is still first, and neighbours a point or two apart changed places.
    # 1.3.6: 新しい 67 本が find・region・point などの語を使い、その語の重みが少し下がった。先頭は同じで、1〜2 点差の隣が入れ替わった。
    "scale_select_std": ["scale_select_std", "select_shape_std", "local_std"],
    "sk_find_contours": ["sk_find_contours", "sk_find_boundaries", "camera_convention_find"],
    "sk_find_boundaries": ["sk_find_boundaries", "sk_find_contours", "camera_convention_find"],
    "points_harris_binomial": ["points_harris_binomial", "binomial_filter", "cv_corner_harris"],
    "closest_point_transform": ["closest_point_transform", "dual_quat_trans_point_3d", "close_contours_xld"],
    "zoom_region": ["zoom_region", "zoom_inset", "zoom_image_factor"],
    "it_region_to_bin": ["it_region_to_bin", "bin_threshold", "plane_polygon_to_region"],
    # 1.4.0: two new edge operators have edges, sub and pix in their names, and stand beside the ones they are chosen against
    # 1.4.0: 新しい縁の op 2 本が edges・sub・pix を名に持ち、比べて選ぶ相手の隣に来た
    "edges_sub_pix_step": ["edges_sub_pix_step", "edges_color_sub_pix", "edges_color_sub_pix_dizenzo"],
    "edges_color_sub_pix_dizenzo": ["edges_color_sub_pix_dizenzo", "edges_color_sub_pix", "edges_sub_pix"],
    "edges_sub_pix": ["edges_sub_pix", "edges_sub_pix_step", "edges_color_sub_pix"],
    "edges_color_sub_pix": ["edges_color_sub_pix", "edges_color_sub_pix_dizenzo", "edges_sub_pix"],
    "edges_color": ["edges_color", "edges_color_sub_pix", "edges_color_sub_pix_dizenzo"],
    "threshold_sub_pix": ["threshold_sub_pix", "edges_color_sub_pix", "edges_color_sub_pix_dizenzo"],
    "zero_crossing_sub_pix": ["zero_crossing_sub_pix", "edges_color_sub_pix", "edges_color_sub_pix_dizenzo"],
    # 1.4.0: "sort" is no longer the word for the kind of a value, and new operators have other words; the second or third
    # neighbour of four names moved. The exact name is still first.
    # 1.4.0: 値の種類を sort と呼ばなくなり、新しい op の語も増えたので、4 件で 2〜3 番目の隣が動いた。先頭は同じ。
    "r2_sort_region": ["r2_sort_region", "hx_sort_contours", "r2_endpoints_skeleton"],
    "roundness": ["roundness", "roundness_profile", "inspect_roundness"],
    "deform_ffd": ["deform_ffd", "register_ffd", "deformation_to_points"],
    # 1.4.1: section_holes and depth_noise are new; their names have the words holes and noise. The exact name is still first.
    # 1.4.1: 新しい section_holes と depth_noise が holes・noise の語を名に持つ。先頭は同じ。
    "connect_and_holes": ["connect_and_holes", "find_marks_and_pose", "bit_and"],
    # 1.4.5: the helps of the cv operators say more about the path without OpenCV. The exact name is still first.
    # 1.4.5: cv の op の説明に OpenCV なしの道の事が増えた。先頭は同じ。
    "cv_erode": ["cv_erode", "morph_erode3d", "erosion_seq"],
    "hough_circle_trans": ["hough_circle_trans", "hough_line_trans", "cv_hough_circles"],
})

# Missing optional families may be filtered only when their backend is unavailable.
# optional 族を表から外してよいのは、その backend が本当に無い時だけ。
_OPTIONAL_FAMILY_REQUIREMENTS = {
    "dl_": ("torch",),
    "xkor_": ("torch", "kornia"),
    "xmh_": ("mahotas",),
    "xwt_": ("pywt",),
    "xsitk_": ("SimpleITK",),
    "xcv3_": ("cv2.xfeatures2d",),
}


def _assert_missing_ops_need_an_unavailable_backend(names):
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
        "pinned operators disappeared without an unavailable backend: %r" % unexplained
    )


def _mutation_table(op):
    """Build a deterministic table of one-edit and suffix/format mutations."""
    rows = []
    for i in range(len(op)):
        rows.extend(((op[:i] + op[i + 1:], "delete"),
                     (op[:i] + "x" + op[i:], "insert")))
        if i + 1 < len(op):
            rows.append((op[:i] + op[i + 1] + op[i] + op[i + 2:], "transpose"))
    for count in (1, 2, 3):
        if len(op) > count + 3:
            rows.append((op[:-count], "suffix-truncate"))
    if "_" in op:
        rows.append((op.replace("_", ""), "underscore-removed"))
    rows.append((op.upper(), "case"))
    seen = set()
    return [(value, kind) for value, kind in rows
            if value and value != op and not (value in seen or seen.add(value))]


# This is the measured table's source vocabulary.  The first 40 mutations of
# each name are retained so the table stays readable while covering 1- and
# 2-character edits, suffix truncation, underscore removal, and case changes.
TYPO_OPS = (
    "abs_image",
    "access_channel",
    "adaptive_gauss_thresh",
    "add_noise_distribution",
    "add_noise_white",
)
TYPO_CASES = [(typo, expected, kind)
              for expected in TYPO_OPS
              for typo, kind in _mutation_table(expected)[:40]]
TYPO_CASES += [
    ("zbs_image", "abs_image", "replace"),
    ("azs_image", "abs_image", "replace"),
    ("abz_image", "abs_image", "replace"),
    ("abszimage", "abs_image", "replace"),
    ("zccess_channel", "access_channel", "replace"),
    ("azcess_channel", "access_channel", "replace"),
    ("aczess_channel", "access_channel", "replace"),
    ("acczss_channel", "access_channel", "replace"),
    ("zdaptive_gauss_thresh", "adaptive_gauss_thresh", "replace"),
    ("adzptive_gauss_thresh", "adaptive_gauss_thresh", "replace"),
    ("zdd_noise_distribution", "add_noise_distribution", "replace"),
    ("adz_noise_distribution", "add_noise_distribution", "replace"),
    ("zdd_noise_white", "add_noise_white", "replace"),
    ("adz_noise_white", "add_noise_white", "replace"),
    ("add_zoise_white", "add_noise_white", "replace"),
    ("zbs_zmage", "abs_image", "replace-2"),
    ("azs_zmage", "abs_image", "replace-2"),
    ("zccess_xhannel", "access_channel", "replace-2"),
    ("adzptxve_gauss_thresh", "adaptive_gauss_thresh", "replace-2"),
    ("zdd_noise_xistribution", "add_noise_distribution", "replace-2"),
    ("zdd_noise_xhite", "add_noise_white", "replace-2"),
    # FIXAb regression and the two earlier public typo examples.
    ("gaussy", "gaussian", "suffix-typo"),
    ("gausian", "gaussian", "delete"),
    ("otsu_thresh", "otsu", "known-prefix"),
    # Known public aliases are in the same candidate pool as registry names.
    ("image_companding_mu_lax", "image_companding_mu_law", "alias"),
    ("glcm_energ", "glcm_energy", "alias"),
    ("image_fft_highpas", "image_fft_highpass", "alias"),
    ("image_fft_lowpas", "image_fft_lowpass", "alias"),
    ("image_invert_unit_rang", "image_invert_unit_range", "alias"),
    ("image_local_entrop", "image_local_entropy", "alias"),
    ("image_local_st", "image_local_std", "alias"),
    ("region_fill_hole", "region_fill_holes", "alias"),
]


# Deliberately unrelated words, including the original ``bogus`` regression.
UNRELATED = [
    "bogus", "banana", "xyzzy", "completely_unknown", "poseidon",
] + ["not_an_operator_%02d" % i for i in range(45)]


def test_typo_table_has_at_least_200_rows_and_100_percent_top_match():
    from fullseye._name_upgrades import canonical

    assert len(TYPO_CASES) >= 200
    results = [(typo, canonical(expected), api.near_op_names(typo))
               for typo, expected, _kind in TYPO_CASES]
    top_matches = sum(bool(got) and got[0] == expected for _typo, expected, got in results)
    assert top_matches == len(TYPO_CASES), (top_matches, len(TYPO_CASES))


def test_unrelated_table_has_zero_candidate_rate_100_percent():
    empty = sum(not api.near_op_names(name) for name in UNRELATED)
    assert empty == len(UNRELATED)


def test_all_name_entry_points_use_the_shared_candidate_gate(capsys):
    catalog = Catalog.load()
    typo = "gaussy"
    assert api.near_op_names(typo, n=1) == ["gaussian"]
    assert studio_search.nearest_op_names(typo, n=1) == ["gaussian"]
    assert catalog.nearest(typo, n=1) == ["gaussian"]
    assert "gaussian" in studio._did_you_mean(typo, api.op_names())

    try:
        _resolve_op(typo, catalog)
    except ArgError as exc:
        assert "gaussian" in str(exc)
    else:
        raise AssertionError("MCP accepted an unknown op")

    assert fullseye.op_find("gausian")[0]["op"] == "gaussian"
    assert opassist.find("gausian")[0]["op"] == "gaussian"

    rc = imgevolve.cmd_has(argparse.Namespace(op=typo))
    output = capsys.readouterr().out
    assert rc == 1 and "did you mean: gaussian" in output


def test_established_prefix_forms_use_the_shared_candidate_gate():
    """Token prefixes stay discoverable / 既存のトークン接頭辞形を共通判定で拾う。"""
    catalog = Catalog.load()
    assert "tb_project" in catalog.nearest("project")
    assert "project" in catalog.nearest("tb_project")
    assert "canny_edge" in studio._did_you_mean("canny", ["canny_edge"])


_CURRENT_TOP3 = {
    "sk_butterworth": ["sk_butterworth", "bandpass", "highpass"],
    "sk_remove_holes": ["sk_remove_holes", "fill_holes", "section_holes"],
    # 3-D の fill_holes は独立した演算子。 / The 3-D fill_holes is a separate operator.
    "fill_holes": ["fill_holes", "fill_up", "mesh_fill_holes"],
    "area_holes": ["area_holes", "count_obj", "fill_holes"],
    "tb_highpass": ["tb_highpass", "emva_highpass", "highpass"],
    # UPG1 の基準コミットでも確認した順位。 / These rankings also occur at the pinned UPG1 baseline.
    "cv_sharpen": ["cv_sharpen", "xsitk_laplacian_sharpen", "bent_sheet"],
    "access_channel": ["access_channel", "dual_kvp_channels", "photon_counting_channels"],
}


def test_every_registered_exact_name_keeps_129_top_three_order():
    """Exact-name top three stay at 1.2.9 order / 完全一致の上位 3 件を 1.2.9 順に保つ。"""
    from fullseye._name_upgrades import canonical, discovery_rows

    registered = {op.name for op in ops.REGISTRY}
    pinned = set(_OP_FIND_129_TOP3)
    assert not registered - pinned, (
        "registered operators are absent from the 1.2.9 ranking table: %r"
        % sorted(registered - pinned)
    )
    missing = pinned - registered
    _assert_missing_ops_need_an_unavailable_backend(missing)
    failures = []
    for op in ops.REGISTRY:
        hits = fullseye.op_find(op.name, limit=3)
        # The 1.2.9 secondary order was measured on the full candidate corpus.
        # 完全な候補集合では従来の上位 3 を固定し、縮んだ環境でも完全一致の契約は全件見る。
        expected = canonical(op.name) if op.name != "fill_holes" else op.name     # その綴りの 3-D の op が先頭(1.4.4 と同じ)
        legacy_ranking = []
        for name in _OP_FIND_129_TOP3[op.name]:
            canonical_name = canonical(name)
            if canonical_name != name:
                legacy_ranking.append(canonical_name)
            else:
                legacy_ranking.extend(r["name"] for r in discovery_rows(({"name": name},)))
        legacy_ranking = _CURRENT_TOP3.get(op.name, list(dict.fromkeys(legacy_ranking))[:3])
        ranking_moved = not missing and [row["op"] for row in hits[:len(legacy_ranking)]] != legacy_ranking
        unexpected_exact = any(row["match"] == "exact" and row["op"] not in (expected, canonical(op.name))
                               and not (row["op"] == op.name and row["ledger"] != "ops") for row in hits)
        if (ranking_moved or
                not hits or hits[0]["op"] != expected or hits[0]["match"] != "exact" or
                hits[0]["score"] != 100 or any(row.get("near") for row in hits) or unexpected_exact):
            failures.append((op.name, _OP_FIND_129_TOP3[op.name],
                             [(row["op"], row["match"], row["score"])
                              for row in hits]))
    assert failures == []


def test_typo_candidate_stays_first_but_is_not_marked_exact():
    """Typo ranking stays stable / 綴り違いの順位を保ち、完全一致とは表示しない。"""
    hit = fullseye.op_find("gausian", limit=1)[0]
    assert (hit["op"], hit["match"]) == ("gaussian", "name")


def test_unknown_names_only_get_the_search_guidance():
    catalog = Catalog.load()
    for name in ("bogus", "banana", "xyzzy"):
        assert api.near_op_names(name) == []
        assert studio_search.nearest_op_names(name) == []
        assert catalog.nearest(name) == []
        assert studio._did_you_mean(name, api.op_names()) == ""
    assert fullseye.op_find("bogus") == []
