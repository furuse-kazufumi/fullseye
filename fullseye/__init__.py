"""fullseye — evolvable HALCON-parity image-operator library + pipeline designer.

Public package facade. Import this from any project::

    import fullseye
    out = fullseye.apply(frame, "gauss_filter")        # numpy in, numpy out
    seg = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

The engine modules (``ops``, ``backends*``, ``evolve``, ``scale`` ...) live one
directory up as flat modules for historical reasons; this facade puts that
directory on ``sys.path`` and re-exports the stable API defined in ``api.py``.
Everything here works on numpy arrays with no file I/O (see :func:`apply`).
"""
from __future__ import annotations

import os
import sys
import warnings

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _installed_modules_first() -> None:
    """``python -m fullseye ...`` (``.sdk``, ``.rag_setup`` ...): look in the working folder last instead of first.

    ``-m`` puts the working folder at the front of ``sys.path``, and the modules of Fullseye have plain names such as ``api``. They are now
    always those next to this package. The folder stays on the path, at the end: a module of the person that has no namesake is still found.
    One that has the name of a module of Fullseye, of an installed package or of the standard library is not read by these commands; none of
    them runs a program of the person, so nothing of theirs is replaced. A program that is started by itself (``python my.py``) and imports
    Fullseye keeps the order that Python gives it. A checkout that is started from its own folder keeps its order, too.

    ``-m`` は作業フォルダを先頭に置く。fullseye の部品はいつもこの package の隣の物を読み、作業フォルダは最後に探す。
    同じ名前の無い利用者の部品は今までどおり読める。同じ名前の物は、これらの命令では読まない(利用者のプログラムを動かす命令は無い)。
    ``python my.py`` のように自分で始めたプログラムと、開発用の木の根からの起動では、順番を変えない。
    """
    import os
    import sys

    def _module_started() -> str:
        """The name after ``-m`` when Python was started with one and is importing it now, else ``""``.

        ``python -m NAME`` で起動して import 中なら NAME、そうでなければ空。
        """
        if sys.argv[:1] != ["-m"]:                             # what sys.argv[0] is until the module itself runs
            return ""
        words = iter(list(getattr(sys, "orig_argv", None) or [])[1:])
        for word in words:
            if word in ("-W", "-X", "--check-hash-based-pycs"):
                next(words, None)
            elif word.startswith("-") and not word.startswith(("--", "-W", "-X")) and "m" in word:
                return word.partition("m")[2] or next(words, "")   # -m NAME, -mNAME, -um NAME
            elif not word.startswith("-"):
                break
        return ""

    name = _module_started()
    if (name != "fullseye" and not name.startswith("fullseye.")) or name == "fullseye.mcp":      # the server drops the folder altogether, below
        return
    if getattr(sys.flags, "safe_path", False) or not sys.path:
        return
    try:
        first, cwd, root = (os.path.normcase(os.path.realpath(p)) for p in (sys.path[0] or os.getcwd(), os.getcwd(), _ROOT))
    except (OSError, ValueError):
        return
    if first == cwd and first != root:
        sys.path.append(sys.path.pop(0))


_installed_modules_first()
del _installed_modules_first


def _show_command() -> None:
    """``python -m fullseye show FILE`` (``view``, ``windows``) runs here, before the operators are loaded: it answers at once.

    ``python -m fullseye show FILE`` は演算子を読み込む前に終える(1 枚を見せるだけなので待たせない)。
    """
    import sys

    words = list(getattr(sys, "orig_argv", None) or [])
    if sys.argv[:1] != ["-m"] or sys.argv[1:2] not in (["show"], ["view"], ["windows"], ["chart"]) or "-m" not in words:
        return
    if words[words.index("-m") + 1:] != ["fullseye"] + sys.argv[1:]:
        return                                             # a script of its own that only has these words as arguments
    sys.path.insert(0, _ROOT)
    from fullseye_view import cli
    raise SystemExit(cli(sys.argv[1:]))


_show_command()
del _show_command


def _mcp_module_invocation() -> bool:
    """Return whether this import is the real ``python -m fullseye.mcp`` path.

    ``python -m fullseye.mcp`` の本物の起動経路で import 中かを返す。
    """
    import sys

    argv = list(getattr(sys, "orig_argv", None) or [])
    if sys.argv[:1] != ["-m"] or "-m" not in argv:
        return False
    at = argv.index("-m")
    return argv[at + 1:at + 2] == ["fullseye.mcp"]


def _distribution_package_roots() -> set[str]:
    """Return canonical package directories declared by the installed distribution.

    Wheel installs declare ``site-packages/fullseye`` through the distribution
    metadata.  A PEP 610 editable install instead declares its checkout in
    ``direct_url.json``; both are accepted.  Missing or malformed metadata is
    intentionally an empty allow-list, so the caller can fail closed.

    wheel は metadata に ``site-packages/fullseye`` を記録する。PEP 610 の
    editable install は ``direct_url.json`` に checkout を記録するので、両方を
    許可する。metadata が無い・壊れている場合は空の許可表を返し、呼び出し側を
    fail-closed にする。
    """
    import importlib.metadata as metadata
    import json
    import os
    from urllib.parse import unquote, urlparse
    from urllib.request import url2pathname

    roots: set[str] = set()
    try:
        dist = metadata.distribution("fullseye")
    except metadata.PackageNotFoundError:
        return roots

    def add(path: str) -> None:
        try:
            candidate = os.path.normcase(os.path.realpath(path))
        except (OSError, ValueError):
            return
        if os.path.isfile(os.path.join(candidate, "__init__.py")):
            roots.add(candidate)

    add(str(dist.locate_file("fullseye")))
    try:
        direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
        parsed = urlparse(str(direct_url.get("url", "")))
        editable = bool(direct_url.get("dir_info", {}).get("editable"))
        if editable and parsed.scheme == "file":
            add(os.path.join(url2pathname(unquote(parsed.path)), "fullseye"))
    except (OSError, TypeError, ValueError):
        pass
    return roots


def _require_installed_package_for_mcp() -> None:
    """Fail closed when ``-m`` selects a package outside the installed allow-list.

    ``python -m fullseye.mcp`` can select a package from cwd or from another
    ``sys.path`` entry.  Once this package has been selected, compare its
    directory with the installed wheel directory or the PEP 610 editable source
    directory recorded for the ``fullseye`` distribution.  If it is not one of
    those declared locations, stop before loading any MCP code.

    This check cannot run before Python chooses the top-level ``fullseye``
    package: a wholly attacker-controlled ``cwd/fullseye`` can replace this file
    and execute first.  Use the ``fullseye-mcp`` console script (the default
    registration command) or ``python -P -m fullseye.mcp``; both keep cwd out of
    that initial package lookup.  The check still protects accidental copied or
    stale package trees that execute this code.

    ``python -m fullseye.mcp`` は通常 cwd を ``site-packages`` より前に置く。この
    package が選ばれた後に、wheel の場所または PEP 610 editable install が記録した
    source と実際の package directory を比べる。cwd に限らず登録済みの場所に
    一致しなければ MCP code を読む前に止める。

    ただし、Python が完全に攻撃者管理の ``cwd/fullseye`` を最初に選んだ場合、この
    file 自体を置換できるため検査より先にその code が走る。既定の
    ``fullseye-mcp`` console script、または ``python -P -m fullseye.mcp`` を使う。
    どちらも最初の package lookup から cwd を外す。この検査は、この code を実行した
    偶発的な copied/stale package tree を fail-closed にする。
    """
    import os

    try:
        package_dir = os.path.normcase(os.path.realpath(os.path.dirname(__file__)))
    except (OSError, ValueError):
        raise RuntimeError(
            "refusing to start fullseye MCP: cannot canonicalize the selected package "
            "directory; only an installed wheel or a PEP 610 editable checkout is "
            "accepted. This prevents an untrusted package location from starting the "
            "MCP server. Use fullseye-mcp, or run `pip install -e .` and then use "
            "python -P -m fullseye.mcp.\n"
            "fullseye MCP の起動を拒否しました: 選ばれた package の場所を正規化できず、"
            "installed wheel または PEP 610 の editable checkout だけを受け入れます。"
            "信頼できない場所の package が MCP サーバを起動することを防ぐためです。"
            "fullseye-mcp を使うか、`pip install -e .` の後に "
            "python -P -m fullseye.mcp を使ってください。") from None
    if package_dir not in _distribution_package_roots():
        raise RuntimeError(
            "refusing to start fullseye MCP: selected package directory %r is not an "
            "installed wheel or a PEP 610 editable checkout. This prevents a copied or "
            "untrusted package from starting the MCP server. Use fullseye-mcp, or run "
            "`pip install -e .` and then use python -P -m fullseye.mcp.\n"
            "fullseye MCP の起動を拒否しました: 選ばれた package directory %r は "
            "installed wheel または PEP 610 の editable checkout ではありません。"
            "コピーまたは信頼できない package が MCP サーバを起動することを防ぐためです。"
            "fullseye-mcp を使うか、`pip install -e .` の後に "
            "python -P -m fullseye.mcp を使ってください。" % (package_dir, package_dir))


if _mcp_module_invocation():
    _require_installed_package_for_mcp()


def _drop_the_cwd_entry_for_the_mcp_server() -> None:
    """``python -m fullseye.mcp`` で起動した時だけ、``sys.path[0]``(cwd)を外す。他の使い方では何もしない。

    ★2026-11-15(外部レビュー、Codex の指摘 2 の兄弟): ``-m`` は cwd を sys.path の先頭に置く。MCP のクライアントは
    サーバをプロジェクトのフォルダで起動するので、そこに置かれた ``scipy.py`` / ``opsoptics.py`` を、サーバが起動の
    時に本物より先に import した(手元で再現)。fullseye の置き場所そのものが cwd の時(ソースの木の根で起動した時)は
    外さない。``fullseye/`` という名のフォルダが cwd にあると、この関数より前に乗っ取られる —— それは登録の命令に
    ``-P``(Python 3.11 の safe path)を付けて防ぐ。"""
    import os
    import sys
    if getattr(sys.flags, "safe_path", False) or not sys.path:
        return
    # ★2026-11-22(独立レビュー): script.py の引数に ``-m fullseye.mcp`` があるだけで、
    #   script.py のフォルダを外していた。パッケージの import 中に sys.argv[0] が ``-m`` の本物の -m 起動だけに限る。
    if not _mcp_module_invocation():
        return
    try:
        first = os.path.normcase(os.path.realpath(sys.path[0] or os.getcwd()))
        cwd = os.path.normcase(os.path.realpath(os.getcwd()))
        root = os.path.normcase(os.path.realpath(_ROOT))
    except (OSError, ValueError):
        return
    if first == cwd and first != root:
        del sys.path[0]


_drop_the_cwd_entry_for_the_mcp_server()
del _drop_the_cwd_entry_for_the_mcp_server
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# The extended backends run a wavelet transform at build() time which emits a
# benign pywt boundary UserWarning; keep the consumer's import clean.
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from api import (  # noqa: E402,F401
        run_tiled, tile_info, TilingError,
        apply, run_pipeline, resolve_device, explain_device, explain_pipeline, last_device_decision, cuda_available, find_op, near_op_names, list_ops, op_names, categories, knob_summary,
        fallbacks, fallback_counts, fallback_overflow, clear_fallbacks, FullseyeFallbackWarning, strict_mode,
        set_match_template, FAILED_BACKENDS, ambiguous_aliases, reset_gpu, gpu_open_ops,
        reset_fast, fast_open_ops, MissingBackendError, UnknownOperatorError, MissingDependencyError,
        read_image, write_image, RT, REGISTRY, __version__, version,
        features_sift_fast, features_orb_fast, features_match_fast,
        native_routes, native_route_status, clear_native_routes,
        stereo, disparity_map, disparity_subpixel, lr_consistency,
        depth_from_disparity, reproject_to_points,
        census_transform, disparity_census, disparity_sgm,
        speckle_filter, fill_disparity, disparity_confidence,
        terrain, elevation_map, traversability, foothold_score, fill_gaps,
        ground_surface, ground_plane, detect_obstacles,
        fuse_elevation, slope_map, roughness_map, surface_normals,
        step_edges, foothold_candidates,
        locomotion, contact_points, com_from_silhouette, support_polygon,
        com_support_margin, gait_phase,
        occupancy, occupancy_grid_2d, inflate_obstacles, clearance_map,
        line_of_sight, frontier_cells,
        imgio, to_float01, to_uint8, apply_cmap, colorize_depth,
        colorize_disparity, colorize_labels, colorize_height, colorize_flow,
        shaded_relief, overlay_mask, save, load, save_ply, COLORMAPS,
        colorize_categorical, colorize_bivariate, colorize_significance,
        NORMS, QUALITATIVE, PERCEPTUAL_SAFE, CVD_SAFE, CYCLIC,
        detect, segment_objects, object_descriptor, nearest_prototype, draw_objects,
        registration, kabsch, icp, point_to_plane_icp, apply_transform,
        icp_gated, point_to_plane_icp_gated,
        ncc_map_partial, ncc_locate_ex, shape_locate_fine,
        pca_align, register, feature_register,
        ppf, PoseHypothesis, ppf_model, surface_match, find_surface_pose,
        ppf_pose_hypotheses, pose_nms_symmetry,
        bop, BOPPoseEstimate, read_bop_camera, read_bop_scene_image, read_bop_model,
        read_bop_models_info, bop_symmetry_transforms, write_bop_results_csv,
        read_bop_results_csv, write_bop_val_targets, evaluate_bop19_pose,
        pointcloud, estimate_normals, voxel_downsample,
        remove_statistical_outliers, remove_radius_outliers, fpfh,
        pcseg, fit_plane, fit_plane_ransac, fit_sphere_ransac, fit_cylinder_ransac,
        plane_distance, height_above_plane, remove_ground,
        euclidean_clusters, region_growing, aabb, obb, crop_box, crop_sphere,
        farthest_point_sampling, curvature, curvature_descriptors, centroid, principal_axes,
        pocviewer, write_viewer, viewer_spec, viewer_text, viewer_number, viewer_mesh_tab,
        viewer_points_tab, viewer_frames_tab, viewer_split_tab, viewer_anim3d_tab,
        viewer_export_strings, viewer_motion_gate, viewer_motion_gate_data, viewer_quality_gate_data,
        mesh, read_mesh, read_points, write_mesh, write_points, sample_surface,
        fileio, table_write_csv, table_read_csv,
        mesh_write_ply, mesh_read_ply, mesh_write_stl, mesh_read_stl,
        mesh_write_obj, mesh_read_obj, mesh_write_off, mesh_read_off,
        points_write_xyz, points_read_xyz,
        e57_write, e57_read,
        archive_probe, archive_list, archive_extract, archive_create,
        astro_fits_write, astro_fits_read,
        em_mrc_write, em_mrc_read,
        nrrd_write, nrrd_read,
        nifti_write, nifti_read,
        ome_tiff_write, ome_tiff_read,
        mesh_to_points, voxelize, bounds, recenter, normalize_scale,
        meshio_opt, read_gltf, read_gltf_merged, read_las, read_pcd, formats_available,
        volio, read_volume, write_volume, list_dicom_series, VolumeMeta,
        raster, read_raster, to01, read_depth, read_pfm, write_pfm, save16,
        render3d, render_mesh, look_at, intrinsics_from_fov, auto_view,
        mesh_to_sdf, voxelize_solid, marching_cubes,
        camera, intrinsic_matrix, decompose_intrinsics, projection_matrix,
        project_points, backproject, depth_to_points, normals_from_depth,
        normals_from_depth_edgeaware,
        triangulate, reprojection_error, solve_pnp, rodrigues, rotation_log,
        fundamental_matrix, essential_matrix, essential_from_fundamental,
        decompose_essential, recover_pose, epipolar_lines,
        distort_points, undistort_points, distort_image, undistort_image, estimate_distortion, stereo_rectify,
        camera_calibration,
        odometry, rgbd_odometry, pnp_odometry, integrate_trajectory,
        umeyama_align, trajectory_error,
        grasp, Grasp, sample_antipodal_grasps, grasps_from_mesh, force_closure,
        ferrari_canny_quality, approach_vector_from_normals, rank_grasps,
        grasp_pose, collision_free,
        meshrepair, is_watertight, is_edge_manifold, boundary_edges, weld_vertices,
        remove_degenerate_faces, orient_consistent, fill_holes, smooth_taubin,
        decimate_qem, convex_hull, inertia_tensor, components,
        volops, vol_frangi, vol_sato, vol_hessian_blobness, vol_distance_transform,
        vol_label, vol_region_props, vol_gradient_magnitude, vol_local_maxima, vol_watershed,
        vol_reduce_domain, vol_bounding_box, vol_crop_domain, vol_uncrop,
        vol_boundary, vol_boundary_points, vol_tiled_map,
        vol_local_std, vol_local_thickness, vol_euler_number,
        vol_granulometry, vol_orientation_coherence,
        volregion, VolRLE, vol_rle_encode, vol_rle_decode, vol_rle_volume,
        vol_rle_bbox, vol_rle_centroid, vol_rle_union, vol_rle_intersect,
        vol_rle_difference, vol_rle_components,
        volgray, vol_window_level, vol_equalize, vol_gamma, vol_stretch,
        volxform, vol_resize, vol_rotate, vol_affine,
        volprobe, PreparedVolProbe, prepare_vol_probe,
        vol_profile_line, vol_edge_probe, vol_wall_thickness,
        volfreq, vol_fft_lowpass, vol_fft_highpass, vol_fft_bandpass,
        volrestore, vol_gaussian_psf, vol_richardson_lucy,
        handpose, hand_landmarks, finger_flexions, hand_skeleton_edges, draw_hand_landmarks,
        complexops, cx_fft, cx_ifft, cx_magnitude, cx_phase, cx_real, cx_imag,
        cx_log_magnitude, cx_from_mag_phase, phase_unwrap, cx_wiener_deconvolve,
        cx_apply_transfer_function, cx_bandpass,
        specops, BandMeta, read_envi, write_envi, spec_band, spec_rgb_composite,
        spec_nearest_band, spec_band_ratio, spec_index, spec_angle_mapper, spec_pca,
        spec_mnf, spec_unmix, spec_endmembers_ppi, spec_continuum_removal,
        spec_pansharpen, spec_decorrelation_stretch, spec_fuse,
        stain_unmix, stain_recompose, stain_vectors_from_patches, STAIN_VECTORS,
        SAMPLE_PHOTOS, sample_photo, sample_photo_rgb, sample_photo_raw,
        sample_stereo_pair, sample_photo_credit,
        sem_metal_layer_cache, sem_metal_layer_root, sem_metal_layer_pairs,
        sem_metal_layer_credit, e57_bunny_cache, e57_bunny_files,
        walnut_cbct_projection_indices, walnut_cbct_cache, walnut_cbct_write_manifest,
        walnut_cbct_root, walnut_cbct_credit,
        dtu_pv_irt_cache, dtu_pv_irt_root, dtu_pv_irt_frame, dtu_pv_irt_load, dtu_pv_irt_credit,
        deformreg, warp_by_field, demons_register, field_magnitude, residual_ssd,
        synthetic_scene, warp_homography, corner_error, condition_homography,
        warp_parametric, synthesize_moving, smooth_test_field,
        videops, temporal_mean, temporal_median, temporal_std, temporal_max,
        temporal_min, frame_difference, background_subtraction, temporal_gradient,
        motion_energy, moving_average, spatiotemporal_gaussian, spatiotemporal_sobel,
        per_frame, flicker_reduce, optical_flow_sequence,
        pose, pose_descriptor, skeleton_nodes, principal_axis,
        flow, optical_flow_lk, optical_flow_hs, warp_by_flow,
        dic_displacement, strain_from_displacement, stress_from_strain, stress_uncertainty,
        flow_magnitude, flow_angle, track_points,
        motion, frame_motion_energy, dominant_motion, flow_from_model,
        residual_motion, motion_segments, motion_energy_series, detect_events,
        sceneflow, flow_divergence, flow_curl, focus_of_expansion, time_to_contact,
        looming, ego_translation_from_flow, scene_flow,
        features, harris_corners, fast_corners, describe_patches,
        match_descriptors, match_keypoints,
        events, simulate_events, event_count, event_image, event_rate,
        event_rate_map, time_surface, warp_frame, contrast_maximization,
        video, read_frames, iter_frames, frame_pairs, write_video, probe,
        recipes, recipe, measure, line_profile, distance, angle,
        orient2d, orient3d, incircle, insphere, grid_axes,
        orient2d_exact, orient3d_exact, incircle_exact, insphere_exact,
        point_in_polygon, point_in_convex_polygon, is_convex_polygon,
        points_in_polygon, polygon_select_at, polygon_select_in, angle_wrap,
        point_in_tetrahedron, point_in_convex_polytope,
        is_delaunay_2d, mesh_orientation_consistent,
        PrecisionUnion,
        # 構造色・ガラス/鏡面・加工面(2026-09-04): 色を塗らず**波長から**作る族。
        cie_xyz_from_wavelength, spectrum_to_srgb, thin_film_reflectance,
        grating_wavelengths, grating_rgb, thin_film_rgb, ward_anisotropic,
        fresnel_dielectric, fresnel_conductor, brewster_angle_deg, critical_angle_deg,
        metal_optical_constants, metal_mirror_rgb, beer_lambert_transmittance,
        slab_transmittance, refract_rays, prism_min_deviation_deg,
        finish_catalog, tangent_field, micro_normals, blast_normals, finish_shade,
        material_catalog, oren_nayar, clearcoat_shade, metallic_flake_normals,
        sheen_shade, weave_normals, wood_grain, wetness, corrosion_mask,
        subsurface_approx, rough_transmission,
        op_find, op_run, op_path, op_assist, op_presets, op_producers,
        op_consumers, op_accepts, op_data_kinds, op_sorts,
        region_perimeter_estimate, fit_line, fit_circle, fit_circle_geometric, roundness_profile, fit_curve_principal_axis, phase_correlation_shift, fit_ellipse, fit_rectangle2, fit_rectangle2_lsq,
        fit_line3, fit_plane3, fit_sphere3, fit_circle3, fit_surface_principal_axes,
        smallest_box3, smallest_box3_axis, fit_box3, smallest_sphere3, inner_box3,
        measure3d, regionprops3d, ops3d, pipeline3d,
        algo, algo_ops, algo_categories, find_algo, run_algo,
        algo_to_python, algo_to_c, algo_difftest,
        synth, learn_features, synthesize_like, match_histogram,
        radial_power_spectrum, feature_distance, patch_novelty, pyramid_stat_distance,
        funct1d, smooth_funct_1d_gauss, smooth_funct_1d_mean,
        derivate_funct_1d, integrate_funct_1d,
        zero_crossings_funct_1d, local_min_max_funct_1d,
        funct_1d_to_pairs, abs_funct_1d, negate_funct_1d, scale_y_funct_1d,
        compose_funct_1d, num_points_funct_1d, distance_funct_1d,
        sample_funct_1d, get_pair_funct_1d, invert_funct_1d,
        transform_funct_1d, x_range_funct_1d, y_range_funct_1d,
        get_y_value_funct_1d, create_funct_1d_array, create_funct_1d_pairs,
        match_funct_1d_trans,
        mathops, mat_solve, mat_lstsq, mat_svd, mat_eigh, mat_pinv, mat_cond,
        mat_lu, mat_qr, mat_cholesky, mat_eig,
        stat_describe, stat_histogram, stat_covariance, stat_correlation,
        stat_zscore,
        interp_linear, interp_cubic, interp_scattered,
    poly_fit, poly_eval, poly_roots,
        cplx_contour_circle, cplx_poly_eval, cplx_contour_integral,
        cplx_winding_number, cplx_cauchy_value, cplx_argument_principle,
        cplx_laurent_coeffs, cplx_joukowski, cplx_mobius, cplx_cr_residual,
        # 複素平面を「面」で見る(2026-09-22)—— 曲線の層に対する領域の層
        cplx_plane_grid, cplx_rational_field, cplx_domain_colour,
        cplx_newton_basins, cplx_escape_time, mandelbrot_interior,
        potential_flow_joukowski, joukowski_circulation,
        # 定理が門になる図(2026-09-23)
        circle_packing_apollonian, ford_circles,
        phyllotaxis_pattern, neighbour_index_gaps,
        ifs_fractal, ifs_similarity_dimension,
        space_filling_curve, curve_locality,
        # 波動 —— 膜の固有モード・干渉・回折(2026-09-23)
        wave_membrane_mode, wave_mode_frequencies, wave_nodal_lines,
        wave_two_slit, wave_fringe_period, wave_grating_orders,
        wave_dominant_frequency,
        # 力学系 —— 積む・断面・指数・分岐(2026-09-23)
        ode_flow_states, ode_vector_field_grid, dynsys_poincare_section,
        dynsys_lyapunov_spectrum, dynsys_bifurcation_map,
        dynsys_correlation_dimension,
        # フーリエ以外の積分変換と s 領域(2026-10-03)
        abel_transform,
        abel_inverse,
        abel_inverse_image,
        abel_revolve,
        HankelPlan,
        hankel_transform,
        tf_poles_zeros,
        tf_freq_response,
        tf_impulse_response,
        tf_step_response,
        tf_bilinear,
        laplace_inverse_talbot,
        laplace_inverse_func,
        humanoid_walk_clip,   # 運転の世界を歩くヒューマノイド(MJCF → 歩行 1 周期、mujoco が要るので台帳の外、2026-10-03)
        peg_scene_build, peg_set_pose, peg_wrist_render, peg_scene_close, peg_contact_state, peg_two_point_depth_sim, peg_depth_sample_offset, peg_insertion_run, peg_insertion_grid,   # 柔らかい手首のペグ挿入(mujoco が要るので台帳の外、2026-10-04)
        puck_challenge_mjcf, puck_mujoco_run,   # エアホッケーの外部シムの台と MuJoCo の走行(mujoco が要るので台帳の外、2026-10-04)
        pegfail_scene_build, pegfail_episode_run, pegfail_failure_grid,   # ペグ挿入の失敗注入 → 検出 → 回復の走行(mujoco が要るので台帳の外、2026-10-04)
        heap_mujoco_pour, heap_mujoco_discharge,   # 粉体の剛体球の山と排出率(MuJoCo の第 2 実装、mujoco が要るので台帳の外、2026-10-05)
        pegtactile_episode_run, pegtactile_prefetch, pegtactile_process_episode, pegtactile_cutaway_xml,   # ペグ挿入を 2 本指の膜で読む走行と後処理(mujoco が要るので台帳の外、2026-10-05)
        cutting_mujoco_wrist,   # 柔らかい手首の刃を MuJoCo で押し下げて描く(mujoco が要るので台帳の外、2026-10-05)
        diabolo_mujoco_simulate,   # ディアボロの第 2 実装 MuJoCo の空間テンドン(mujoco が要るので台帳の外、2026-10-05)
        pegsym_scene_build, pegsym_views, pegsym_insert_try, pegsym_search_run, pegsym_two_point_depth_sim, pegsym_scene_close,   # 角・六角ペグの対称性で探索を 1/n に(mujoco が要るので台帳の外、2026-10-05)
        polish_scene_build, polish_stroke_run, polish_scene_close,   # 研削・研磨・拭き取り: 工具を手首のばねで押して動かす(mujoco が要るので台帳の外、2026-10-05)
        scoop_mujoco_fill, scoop_mujoco_pour,   # 粉体のすくい(椀の球の個数)と注ぎ(樋を傾ける)の MuJoCo の第 2 実装(mujoco が要るので台帳の外、2026-10-05)
        hankel_image, dct_transform, wavelet_filters, dwt_transform, dwt_inverse,
        unpack_lsb, piv_outlier_mask_stream, monogenic_metrics,
        # 数値計算の古典と特殊関数(2026-10-03)
        erf,
        erfc,
        bessel,
        gauss_quadrature,
        gauss_cubature,
        chebyshev_coeffs_nd, chebyshev_eval_nd,
        low_discrepancy,
        chebyshev_nodes,
        interp_barycentric,
        integrate_hamiltonian,
        # スペクトル推定(2026-10-03)
        lomb_scargle,
        music_doa,
        esprit_doa,
        ula_snapshots,
        n_sources_mdl,
        hilbert_analytic,
        # 推定と統計の古典(2026-10-03)
        assign_hungarian,
        hist_distance,
        stat_ttest_paired,
        stat_ttest_welch,
        stat_ks_test,
        stat_chi2_gof,
        crlb_gaussian,
        kalman_smooth,
        mat_expm,
        mat_logm,
        se3_exp,
        se3_log,
        # 離散幾何と位相の古典(2026-10-03)
        mesh_euler_characteristic,
        angle_defect,
        delaunay_triangulate,
        geodesic_heat,
        geodesic_heat_grid,
        mesh_torus,
        nurbs_curve, nurbs_circle, nurbs_surface, nurbs_revolve,
        visiondesign, system_geometry, resolving_power, system_feasibility,
        image_formation, detectability_limit,
        defectgen, defect_scratch, defect_pits, defect_crack, defect_blob,
        surface_texture, composite_defect, defect_stats,
        visionlab, VisionSystem, render_part, inspection_sweep, detection_report,
        lightfield, lf_synthesize, lf_from_mla, lf_to_mla, lf_stats,
        lf_subaperture, lf_center_view, lf_views, lf_epi,
        lf_refocus, lf_focal_stack, lf_aperture_mask, lf_synthetic_aperture,
        lf_depth_from_focus, lf_epi_slope, lf_disparity_to_depth,
        lf_all_in_focus, lf_plenoptic_design,
        photoncount, photon_sample, photon_statistics, photon_uncertainty,
        anscombe_transform, anscombe_inverse,
        spad_deadtime_apply, spad_deadtime_correct, tcspc_coates_correct,
        tcspc_simulate, tcspc_irf_convolve, tcspc_background_subtract,
        tcspc_stats, dtof_depth, dtof_cube_simulate, dtof_cube_depth,
        lifetime_fit, lifetime_phasor,
        specularity, motionmag, pose_quat, quatimage, rangedoppler,
        acoustics, interferometry, flyvision, spc, graphinv, treemorph, segcompare, textregion, vxcore, residue, doe, multivar, sensitivity, simcal, simcalcheck, converge, mcphoton, deconvstop, codematch,
        gfx2d, alpha_composite, alpha_composite_premul, blend_mode, bloom,
        chromatic_aberration, color_grade, color_lut, dither, film_grain,
        layer_stack, light_mask, linear_to_srgb, nine_slice, normal_map_decode,
        normal_map_shade, palette_quantize, parallax_layers, particle_emit,
        particle_render, particle_step, premultiply, radial_light,
        shadow_cast_2d, sprite_blit, sprite_sheet_slice, sprite_synthesize,
        sprite_transform, srgb_to_linear, tilemap_render, unpremultiply,
        vignette, viewport, BLEND_MODES,
        raw_black_level, raw_dead_pixel_mask, raw_dead_pixel_correct, lens_shading_gain, lens_shading_correct, awb_gains,
        rgb_apply_gains, raw_apply_gains, raw_demosaic_bilinear, color_correction_matrix, hue_saturation, brightness_contrast, BAYER_PATTERNS,
        cadmap, cad_pixel_to_surface, cad_surface_to_pixel,
        cad_defect_to_cad, cad_visible_faces,
        palette, semantic_palette, role_color, role_rgb8, diverging_lut,
        assert_not_red_green_pair, ROLES, ROLE_MARKERS, SCHEMES,
        imgmetrics, opsimgmetrics,
        rgb_to_lab, lab_to_rgb, rgb_to_xyz, xyz_to_lab,
        delta_e_2000, delta_e_76, delta_e_map,
        mse, rmse, psnr, ssim, ssim_map, ms_ssim,
        joint_histogram, image_entropy, joint_entropy,
        mutual_information, normalized_mutual_information,
        compressed_size, ncd, compare_images, data_range_of, measure_with, metrics_table,
        D65_WHITE, MS_SSIM_WEIGHTS, CIEDE2000_TEST_PAIRS,
        colortransport, opscolortransport,
        wasserstein_1d, transport_plan_1d, histogram_match, color_transfer,
        sinkhorn, sinkhorn_distance, sinkhorn_divergence, transport_cost,
        apply_transport, gaussian_transport_map, poisson_blend,
        COLOR_TRANSFER_METHODS,
        imgforensics, opsimgforensics,
        perceptual_hash, hash_distance, sensor_fingerprint, fingerprint_correlate,
        fingerprint_strength_map, error_level_map, jpeg_quality_estimate,
        jpeg_ghost_map, jpeg_ghost_quality, noise_inconsistency_map,
        copy_move_regions, watermark_embed, watermark_extract, watermark_capacity,
        null_distribution, evidence_quantile,
        astrostack, opsastrostack,
        synth_starfield, synth_frame_series, frame_quality, lucky_select, noise_sigma,
        sigma_clip_stack, drizzle_resample, cosmic_ray_reject, cosmic_ray_reject_stack,
        star_detect, psf_fit, aperture_photometry, frame_align, align_frames,
        STACK_MODES, PSF_MODELS, ALIGN_MODELS, NOISE_METHODS,
        metriccontract, fssystem, fsthreads, blas_threads,
        MetricContractError, Attempt, attempt, attempt_all,
        DIRECTIONS, worst_case, value_or_worst, best_of, rank_attempts,
        set_system, get_system, query_system, system, reset_system, system_snapshot,
        glyphops, glyph_fonts, glyph_render, glyph_render_text, glyph_normalise,
        glyph_skeleton_chamfer, glyph_distance, glyph_typeface_noise_floor,
        glyph_ink_colors, glyph_stroke_thickness, glyph_match_stroke_weight,
        glyph_edge_transition_width, glyph_replace,
        glyph_rendering_noise_floor, glyph_split_cells, glyph_correct_spec,
        glyph_find_plate, glyph_rewrite_line, glyph_find_text_lines, glyph_make_spec,
        annotate, opsannotate, measure_text, text_box, arrow, leader_line,
        label_points, crosshair, legend_box, color_bar, scale_bar,
        axes_transform, data_to_pixel, nice_ticks, axes_frame, grid_lines,
        ticks, plot_series, overlay_labels, zoom_inset, compare_frame,
        panel_grid, rounded_rect, filled_polygon, arc, ellipse,
        annotate_leader_layout, annotate_leader, annotate_markers, annotate_legend,
        annotate_dimension_layout, annotate_dimension, annotate_angle_layout,
        annotate_angle, annotate_scale_bar_layout, annotate_scale_bar,
        annotate_orientation, annotate_inset_layout, annotate_inset,
        annotate_outline_layout, annotate_outline, annotate_text_path_layout,
        annotate_text_path, annotate_table_layout, annotate_table,
        annotate_invert_visibility, annotate_invert,
        annotate_invert_path, annotate_colorbar, annotate_panel_label,
        annotate_figure_grid_layout, annotate_figure_grid,
        annotate3d,
        meshres, mesh_edge_stats, mesh_detail_map, mesh_split_long_edges, mesh_isotropic_remesh,
        mesh_sample_points, mesh_lod_chain, mesh_select_lod, mesh_reduction_report,
        contourfeat, contour_features, contour_select, line_features, line_select, line_parallel_pairs,
        bridge_picture, picture_from, picture_to,
        bridge_table, table_save, table_open, table_frame, table_from_frame,
        bridge_regions, annotation_make, annotation_labels, annotations_write, annotations_read,
        bridge_ros, ros_message, ros_value, ros_text, ros_from_text,
        bridge_result, result_make, result_check, result_text, result_read, result_table, result_schema,
        bridge_send, ResultSender,
        cloudio, cloud_make, cloud_points, cloud_take, cloud_merge, cloud_read, cloud_write,
        gssel, gs_read, gs_write, gs_take, gs_to_cloud, gs_features, gs_select, gs_remove_floaters,
        cloudsel, cloud_features, cloud_select, cloud_remove_outliers, cloud_select_in, cloud_select_near,
        cloud_groups, cloud_select_groups,
        grouping, group_kmeans, group_density, group_mixture, group_count, group_assign, group_pixels, group_labelimage,
        group_label_convert,
        object_table, object_select, object_items, object_suggest, object_learn, object_judge,
        mt_space, mt_distance, mt_items, mt_limit, mt_ranges, mt_optimize,
        selectcond, select_rows, condition_names, ConditionError,
        mesh_decimate_preserving, pc_density, pc_poisson_disk, pc_fill_sparse,
        pc_density_equalize, pc_lod_chain, pc_thinning_report,
        videostream, opsvideostream,
        FrameRing, StatefulOp, TemporalMedianWindow, MovingAverageWindow,
        BackgroundSubtractionWindow, FrameDifference, ExponentialBackground, RunningStats,
        OpticalFlowStream, VideoPipeline, stream_replay,
        MotionHistoryImage, ThreeFrameDifference, RunningGaussianForeground,
        TemporalBilateral, Deflicker, SceneCutDetection,
        temporal_median_window, moving_average_window, background_subtraction_window,
        frame_difference_causal, exponential_background, exponential_foreground,
        running_mean_std, optical_flow_magnitude_stream,
        motion_history_image, motion_energy_image, three_frame_difference,
        running_gaussian_foreground, running_gaussian_background,
        temporal_bilateral, deflicker, scene_cut_detection,
        annotate3d_project, annotate3d_arrow, annotate3d_label, annotate3d_scale_bar,
        annotate3d_axes, annotate3d_bbox, annotate3d_measure, project_anchors,
        drawlist, DrawList, DrawListError, diff_command_lists, format_diff,
        flush_buffer, default_text_metrics, measured_text_metrics,
        COMMAND_SPECS, TEXT_ADVANCE_RATIO,
        drawstyle, DrawStyle, draw_style, current_style, set_color,
        set_line_width, set_line_style, set_draw, resolve_pattern,
        resolve_color, LINE_STYLES, DRAW_MODES,
        imagedraw, draw_line, draw_polyline, draw_circle, draw_markers,
        draw_contour, new_canvas,
        ctscan, tomography_gpu, ct_scan_geometry, shepp_logan_3d, ellipsoid_phantom,
        ellipsoid_projections, ct_forward_project, ct_adjoint_project, fdk_reconstruct,
        sirt_reconstruct, os_sart_reconstruct, tv_reconstruct, ct_dual_energy_reconstruct,
        tomography, projection_angles, sinogram_design, ellipse_phantom,
        ellipse_sinogram, radon_transform, backproject_sinogram,
        filtered_backprojection, filtered_backprojection_like, sart_reconstruct, beam_hardening_apply,
        beam_hardening_correct, ring_artifact_apply, ring_artifact_remove,
        metal_trace_interpolate, sinogram_center_of_rotation,
        sinogram_center_shift, radon_volume, fbp_volume,
        volcolor, vol_colorize_labels, vol_label_color_flicker,
        vol_label_legend, vol_label_mpr_rgb, vol_label_overlay,
        vol_label_palette, vol_label_shape_stats, vol_label_slice_rgb,
        vol_label_volume_render, vol_labels_to_meshes, vol_select_labels,
        chromatic_confocal_height, chromatic_confocal_simulate,
        csi_contrast_map, csi_design, csi_envelope, csi_height_map,
        csi_peak_position, csi_signal_simulate, csi_stack_simulate,
        angular_resample, apply_weighting, bearing_defect_frequencies,
        calibrate_sound_pressure, cepstrum, coherence, compare_recordings, envelope_spectrum, equivalent_level, istft,
        octave_bands, octave_spectrum, order_spectrum, percentile_level,
        spectral_kurtosis, stft, stft_cola_check,
        synthesize_bearing_signal, synthesize_speed_ramp,
        transfer_function, weighting_response,
        beamform_delay_sum, beamform_doa, fmcw_beat_simulate,
        fmcw_design, fmcw_range_profile, fmcw_window_apply,
        range_doppler_map, range_doppler_peaks,
        iqft2, monogenic_amplitude, monogenic_orientation,
        monogenic_phase, monogenic_signal, qft2, quat_color_filter,
        quat_color_rotate, quat_conjugate_image, quat_correlate,
        quat_image_multiply, quat_norm, quat_normalize_image,
        quaternion_to_rgb, rgb_to_quaternion, riesz_displacement,
        riesz_displacement_series, riesz_motion_magnify, riesz_transform,
        axis_angle_to_quat, convert_point_3d_cart_to_spher,
        convert_point_3d_spher_to_cart, convert_pose_type, create_pose,
        dual_quat_compose, dual_quat_conjugate, dual_quat_interpolate,
        dual_quat_normalize, dual_quat_to_pose, dual_quat_to_screw,
        dual_quat_trans_point_3d, get_pose_type, hom_mat3d_to_pose_local,
        pose_average, pose_compose, pose_invert, pose_to_dual_quat,
        pose_to_hom_mat3d_local, pose_to_quat, quat_compose,
        quat_conjugate, quat_interpolate, quat_normalize,
        quat_rotate_point_3d, quat_to_hom_mat3d, quat_to_pose,
        screw_to_dual_quat,
        band_snr, complex_steerable_decompose,
        complex_steerable_reconstruct, displacement_series,
        motion_magnify, phase_displacement, synthesize_translation,
        temporal_band_power, temporal_bandpass,
        specular_diffuse_split, specular_free_transform,
        specular_coefficient_map, illuminant_from_dichromatic_planes,
        brdf_blinn_phong, brdf_microfacet, dichromatic_render,
        photometric_stereo_robust, photometric_residual,
        polarization_render, polarization_separate,
        polarization_dolp_map, polarization_stokes, polarization_analyze,
        polarization_stokes_map,
        optics, thin_lens, abcd_matrix, abcd_trace, depth_of_field,
        relative_illumination,
        airy_pattern, angular_spectrum_propagate, fraunhofer_pattern,
        fourier_plane_filter, four_f_filter,
        gaussian_beam, defocus_from_shift, pupil_psf, pupil_blur,
        psf_to_mtf, mtf_diffraction, wavefront_stats,
    encircled_energy, ensquared_energy, energy_radii, mtf_tangential_sagittal,
        jones_element, jones_apply, stokes_from_jones,
        mueller_element, mueller_apply, stokes_analyze, mueller_partial_polarizer,
        polarization_demosaic, polarization_demosaic_color, mueller_from_intensities, mueller_checks,
        POLARIZATION_MOSAIC_LAYOUT, POLARIZATION_SWEEP_ANGLES,
        raytrace, lens_system, thick_lens, glass, refractive_index,
        example_system, paraxial_trace, trace_rays, ray_bundle,
        spot_diagram, spot_stats, ray_fan, opd_map, opd_samples,
        wavefront_from_opd, seidel_coefficients, tolerance_analysis,
        glass_catalog, sellmeier, chromatic_shift, chief_ray, with_wavelength,
        with_aiming, ray_aiming, set_vignetting,
    )
    import lensopt  # noqa: E402,F401  (damped-least-squares lens optimisation)
    from lensopt import optimize_lens, merit_function, bend_singlet  # noqa: E402,F401
    import sensorchar  # noqa: E402,F401  (EMVA 1288 camera characterisation)
    from sensorchar import (  # noqa: E402,F401
        emva_pair_statistics, emva_photon_transfer, emva_quantum_efficiency, emva_linearity_error, emva_snr_curve, emva_sensitivity_threshold, emva_dynamic_range, emva_dark_current, emva_spatial_nonuniformity, emva_defect_pixels,
        emva_highpass, emva_spectrogram, emva_total_snr, emva_exposure_for_snr, emva_photon_exposure, emva_bspline_regression, emva_ptc_linearity_check, emva_noise_whiteness, emva_filter_distortion,
    )
    import sensorgeneral  # noqa: E402,F401  (EMVA 1288 Release 4.0 General: non-linear cameras)
    from sensorgeneral import emva_general_sensitivity, emva_general_nonuniformity, emva_general_relative_qe  # noqa: E402,F401
    import edgesfr  # noqa: E402,F401  (slanted-edge SFR / MTF50 / veiling glare index from photographs)
    from edgesfr import edge_spread, sfr_from_edge, mtf50, veiling_glare_index  # noqa: E402,F401
    import illumdesign  # noqa: E402,F401  (machine-vision illumination design)
    from illumdesign import (  # noqa: E402,F401
        light_source, irradiance_map, illumination_uniformity, defect_contrast,
        lighting_sweep, illumination_design,
        solid_angle_light, solid_angle_boundaries, solid_angle_brightness, solid_angle_sweep, solid_angle_render,
        illumination_train, illumination_field, coaxial_illumination,
    )
    # 高さマップの撮像と傷の照明選定。 / Height rendering and lighting selection for grooves.
    import lightplan  # noqa: E402,F401
    from lightplan import groove, height_render, light_plan, turn_light  # noqa: E402,F401
    # 2026-10-15 近赤外の分光撮像: 反射率のキューブ (H, W, L) を撮る。キューブ型が台帳に無いので facade から出す
    #   (曲線・表を返す 5 本は opsoptics の spectral に載る)。
    from spectralrad import hyperspectral_capture_cube  # noqa: E402,F401
    import lensimage  # noqa: E402,F401  (image formation through a designed lens)
    from lensimage import (  # noqa: E402,F401
        psf_from_opd, psf_field_grid, through_focus_mtf, distortion_map, render_through_lens, defect_dataset,
        calibration_views,
    )
    from blob2d import blob_label  # noqa: E402,F401
    from image_gray import area_center_gray, gray_features  # noqa: E402,F401

    # Public coordinate/projection utilities that complement the typed omni360 ledger ops.
    from omni360 import (  # noqa: E402,F401
        anaglyph_preview, cubemap_to_dir, dir_to_cubemap, dir_to_equirect,
        equirect_to_dir, fisheye_project, fisheye_unproject, ods_from_cubemap_pair,
        panorama_scene, perspective_project, perspective_unproject, stereo_unpack,
    )
    from plenoptic import mla_sag_normal  # noqa: E402,F401
    # ★2026-10-02: 「名前の無い非公開関数」の棚卸しで、op として振る舞うのに公開経路が 1 本も無かった 18 本。
    #   どれも既存の型つき台帳の約束(台帳 = 実装モジュールの集合)に合わないので、facade(fs.<名前>)から出す。
    #   門は tests/test_hidden_ops_exposed_2026_10_02.py(定理か第 2 実装)。
    from accel_match import ncc_map_3d  # noqa: E402,F401  (3-D 正規化相互相関マップ)
    from backend_safe import gradient_normals, subpixel_refine_edges  # noqa: E402,F401
    from filters_arith import min_max_gray_n  # noqa: E402,F401
    from filters_flow import gen_gauss_bandpass, apply_bandpass  # noqa: E402,F401
    from gsplat_sugar import gaussians_to_mesh  # noqa: E402,F401  (open3d は呼んだときだけ要る)
    from imgio import ImageSaveWarning, ensure_gray, ensure_color  # noqa: E402,F401
    from normalized_threshold import image_standardize_raw  # noqa: E402,F401
    from morph_minkowski import dilation2  # noqa: E402,F401
    from objmodel3d import get_bounding_box_object_model_3d  # noqa: E402,F401
    from photometric import normals_to_gradients, integrate_gradients  # noqa: E402,F401
    from reconstruction import triangulate_points, rel_pose_to_essential_matrix  # noqa: E402,F401
    from roughcontact import love_kernel, rough_contact  # noqa: E402,F401
    from shapematch import pyr_down, image_pyramid  # noqa: E402,F401
    from symmetry3d import rotational_symmetry_score  # noqa: E402,F401
    from symmetry2d import (  # noqa: E402,F401
        center_from_symmetric_edges, reflection_axis, rotational_symmetry,
        symmetry_difference_map, symmetry_score,
    )
    # 3-D 合成パイプライン(pipeline3d が import できない環境では api 側の代役 = 呼ぶと ImportError)
    from api import (  # noqa: E402,F401
        register_pointclouds, align_cad_to_scan, measure_plane, inspect_roundness, match_sdf, register_auto)
    from engine import (  # noqa: E402,F401  (pipeline runtime)
        FullseyeEngine, PipelineFile, diagnose_stages, pipeline_states,
        load_pipeline, load_pipeline_text, pipeline_interface, pipeline_from_dict,
    )
    # 定義ファイル(JSON)の種類に依らない公開入口。Public definition-file I/O.
    from defs_io import read_def, write_def, DefinitionError  # noqa: E402,F401
    # engine-layer result state + memory-bounded stage cache (Qt-free; the browser Studio consumes these)
    from studio_result import (  # noqa: E402,F401
        StageCache, assess_validity, input_reference, resolve_input_ref, file_sha256, cache_summary_text,
    )
    import graphengine  # noqa: E402,F401  (DAG pipeline runtime)
    from graphengine import FullseyeGraph  # noqa: E402,F401
    from acquire import (  # noqa: E402,F401  (image acquisition: cameras / framegrabbers)
        Camera, list_cameras, open_framegrabber, grab_image, close_framegrabber,
    )
    from fullseye_comm import (  # noqa: E402,F401  (communication transports / industrial protocols; 旧 comm)
        open_channel, protocols, Channel,
        TcpChannel, UdpChannel, HttpChannel, ModbusTcpChannel, ModbusTcpServer,
        ModbusRtuChannel, ModbusRtuLoopback, CommError, unregister_protocol,
        modbus_build_pdu, modbus_parse_response, modbus_apply_pdu,
        modbus_crc16, modbus_rtu_frame, modbus_rtu_unframe,
    )
    from device import (  # noqa: E402,F401  (device control)
        DigitalIO, pulse, signal_result, signal_verdict, wait_input,
        open_driver, drivers, register_driver, unregister_driver, DeviceError,
    )
    import dsp  # noqa: E402,F401  (1-D signal / acoustic / vibration)
    from dsp import (  # noqa: E402,F401  (1-D signal / acoustic / vibration — beyond images)
        read_wav, write_wav, read_audio, read_wav_channels, spectrum, spectrogram, spectrogram_calibrated,
        signal_level_intervals,
        lowpass, highpass, bandpass, envelope, rms, find_peaks, peak_subbin,
        # ★1-D 版は **signal_ 接頭辞**で出す。素の名前で出すと
        #   `fs.local_std`(1-D)と `fs.ledger.local_std`(2-D)が別物を指す ——
        #   既に `lowpass` がその状態になっており(facade=dsp / ledger=2-D)、
        #   同じ罠を増やさない。次元をまたぐ同名は、呼ぶ側で見分けがつく形にする。
        local_std as signal_local_std, quantize as signal_quantize,
        companding_mu_law as signal_companding_mu_law,
        point_spectrum, signal_features,
        resample, zero_crossing_rate,
    )
    # 統一視覚 I/F(要件 F1/F2/F3): 600 の HALCON facade op を単一 registry + 章別名前空間で公開。
    # 例: fullseye.vision.contour.gen_circle_contour_xld(row=50, col=50, radius=10)
    #     fullseye.vision_ops.find("stereo") / .describe("camera_calibration")
    import unified as vision  # noqa: E402,F401
    vision_ops = vision.ops   # 単一 registry(list/find/describe/stats)
    # F5 合成: op を段組み/文のように繋ぐ(fs.Image(arr).median().sobel_amp() / fs.pipeline(...))
    Image = vision.Image          # noqa: F401  画像チェーン(§7)
    Pipeline = vision.Pipeline    # noqa: F401  汎用パイプライン
    pipeline = vision.pipeline    # noqa: F401  可変長ビルダ


def capabilities() -> dict:
    """What this install can connect to and drive, across all three connectivity
    families: ``{"comm": [...], "acquire": [...], "device": [...]}``. Each entry
    reports ``kind`` (native / optional / scaffold), whether it is ``available``
    here, and the ``pip`` package that unlocks it. The comprehensive, honest menu
    of protocols (23), image sources (10) and device drivers (12).
    ★これら 3 つの数は ``tests/test_connectivity_doc.py`` が実装と突き合わせる ——
    2026-09-25 まで image sources は **9** のままで、zed と kinect を数えて
    いなかった(この説明文は wheel に入る)。"""
    import fullseye_comm as comm
    import acquire
    import device
    return {"comm": comm.capabilities(),
            "acquire": acquire.capabilities(),
            "device": device.capabilities()}

import opnames as _opnames  # noqa: E402  (canonical op-name aliases, phase 1 of the naming cleanup)
from fssystem import pipeline_stage_limit_message  # noqa: E402,F401


def _warn_ambiguous_ledger_name(name):
    """Opt-in FutureWarning for a bare name that means different functions behind different doors.

    Off unless the environment variable ``FULLSEYE_WARN_AMBIGUOUS_NAMES`` is set (and not ``0``):
    phase 1 keeps every old name working silently. The message names the canonical alternatives.
    """
    import os as _os
    flag = _os.environ.get("FULLSEYE_WARN_AMBIGUOUS_NAMES", "")
    if not flag or flag == "0":
        return
    import warnings as _warnings
    alts = ", ".join("%s: %s" % kv for kv in sorted(_opnames.RENAMED.get(name, {}).items()))
    _warnings.warn(
        "fullseye.ledger.%s: this name means different functions behind different doors (%s); "
        "use the canonical name to say which one you mean" % (name, alts),
        FutureWarning, stacklevel=3)


class _OpNamespace:
    """進化する 2-D op(``ops.REGISTRY``)を**属性で**呼ぶ入口。
    ★数は版ごとに動くのでここに書かない —— 数えるなら ``fullseye.op_names()``。

        import fullseye as fs
        out = fs.op.gray_erosion(img)          # = fs.apply(img, "gray_erosion")
        out = fs.op.gray_erosion(img, a=0.8)   # つまみは a / b の 2 つだけ

    なぜ要るか —— この 882 op は 2026-09-06 の実測で **``dir(fullseye)`` の 1092 名前
    と 3 つしか重ならず**(``lowpass`` / ``highpass`` / ``fill_holes``)、しかもその
    3 つは**別物**である(``fs.fill_holes`` は網の穴埋め、``fs.op.fill_holes`` は
    2-D 領域の穴埋め)。つまり補完で探すと 3-D 側しか見つからず、形態学も
    エッジも閾値も、名前の文字列を知らないと一生たどり着けなかった。
    ここを別の名前空間にしたのは、1092 名前に 882 名前を混ぜると**この 3 組が
    静かに上書きし合う**ため —— 混ぜると例外ではなく、もっともらしく違う結果が出る。

    引数は :func:`fullseye.apply` にそのまま渡る(``a``, ``b``, ``coerce``,
    ``device``, ``on_error``, ``template``, ``fast``)。宣言型・プリセット・入力の
    自動生成が要るのは台帳側の op で、そちらは ``fullseye.op_run`` を使う。
    """

    __slots__ = ()

    @staticmethod
    def _names():
        return op_names()

    def __dir__(self):
        return self._names()

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        op = find_op(name)
        if op is None:
            raise _lazy_namespace_attribute_error(name, "op")

        def _call(image, a=0.5, b=0.5, **kw):
            return apply(image, name, a, b, **kw)

        _call.__name__ = name
        _call.__qualname__ = "fullseye.op." + name
        from fullseye._name_upgrades import canonical, notes

        shown = canonical(name)
        if shown != name:
            op = find_op(shown) or op
        body = op.doc or getattr(op.fn, "__doc__", None) or ""
        if not body:
            runtime = RT.get(op.name)
            body = getattr(runtime, "__doc__", None) or ""
        param_lines = []
        try:
            from param_specs import PARAM_SPECS
            spec = PARAM_SPECS.get(op.name, {})
            for knob in ("a", "b"):
                doc = (spec.get(knob) or {}).get("doc")
                if doc:
                    param_lines.append("%s: %s" % (knob, doc))
        except Exception:  # noqa: BLE001 - help must still work for old wheels
            pass
        parts = [body.strip()] if body and body.strip() else []
        parts.extend(param_lines)
        parts.append("(%s: %s -> %s. Same operation as fullseye.apply(image, %r)." %
                     (op.category, op.in_kind, op.out_kind, shown))

        parts.extend(notes(name, "ja", mark=""))
        parts.extend(notes(name, "en", mark=""))
        _call.__doc__ = "\n".join(parts)
        return _call

    def __getitem__(self, name):
        return getattr(self, name)

    def __contains__(self, name):
        return find_op(name) is not None

    def __iter__(self):
        return iter(self._names())

    def __len__(self):
        return len(self._names())

    def __repr__(self):
        return "<fullseye.op: %d 個の 2-D op(fs.op.<名前>(image) で呼ぶ)>" % len(REGISTRY)


#: 2-D op の属性アクセス入口(:class:`_OpNamespace`)。
op = _OpNamespace()


class _LedgerNamespace:
    """**型つき台帳の op すべて**を属性で呼ぶ入口。
    ★数は版ごとに動くのでここに書かない —— 数えるなら
    ``fullseye.list_ops(include_ledger=True)``。

        import fullseye as fs
        fs.ledger.reflect_points(pts, plane_point, plane_normal)
        fs.ledger.dem_slope(dem, cell_size=5.0)

    なぜ要るか —— 台帳には 25 族 894 op が載っているのに、``fullseye`` の
    直下に名前が出ているのは **499 個だけ**だった(2026-09-06 実測)。残り
    **395 個**は ``op_run`` からしか呼べず、補完にも出ない。左右非対称性の
    PoC が ``fs.reflect_points`` で ``AttributeError`` を踏んだのがきっかけで、
    ``symmetry3d`` の 4 op も ``metrics3d`` の距離 5 op も、台帳には載って
    いるのに consumer から呼べない状態だった。

    ここは**台帳の宣言 out 型どおりの値**を返す(各族の ``call`` を通すので
    ``RESULT_ADAPTERS`` が適用される)。入力の自動生成・プリセット・前提
    チェックが要るなら :func:`fullseye.op_run`、進化する 2-D op なら
    :data:`fullseye.op` を使う。

    ★ **adapter はタプルの 2 番目以降を捨てる。** ``drizzle_resample`` は
    ``(sci, wht)`` の ``sci`` だけ、``piv_cross_correlate`` は ``(flow, info)`` の
    ``flow`` だけが返る。捨てられた側が要るときは ``.raw`` を使う::

        flow, info = fs.ledger.piv_cross_correlate.raw(a, b)
        sci, wht = fs.ledger.drizzle_resample.raw(frames)

    ``.raw`` を用意したのは、2026-09-06 に ``flow, info = fs.ledger.piv_...(a, b)``
    と書いた PoC が **例外なしに嘘の値**を作ったため —— 返るのは ``(2, R, C)`` の
    配列なので第 1 軸で開かれ、``flow`` が dy 成分だけになる。

    ``fullseye`` 直下に既にある 499 個は**そのまま**にしてある。名前を消すのは
    利用者のコードを壊すし、ここに全部あるので探すには困らない。台帳をまたぐ
    同名は ``gaussians_to_voxel`` の 1 つで(``ops3d`` と ``opsreprconv``)、
    ``opassist._LEDGERS`` の先に並ぶ ``ops3d`` が勝つ(``opsreprconv`` 側は正準名
    ``gaussian_set_to_voxel`` で引ける)。2-D レジストリとは**衝突する** ——
    ``lowpass`` / ``highpass`` / ``local_std`` / ``companding_mu_law`` は台帳では 1-D の
    ``dsp``、レジストリでは 2-D 画像の op で、``fill_holes`` は台帳では深度マップ、
    レジストリでは領域の穴埋め(以前ここに「1 つも衝突しない」と書いていたのは誤り)。
    4 つの入口(レジストリ / 台帳 / facade / vision)をまたいで同名が別関数を指すのは
    2026-10-07 の実測で 27 名。どれも ``opnames.py`` に入口ごとの正準名があり、
    ``tests/test_op_names_phase1.py`` がこの集合を増やさない。
    """

    __slots__ = ()

    @staticmethod
    def _tables():
        import importlib

        import opassist
        out = []
        for mod_name, table in opassist._LEDGERS:
            try:
                mod = importlib.import_module(mod_name)
            except Exception:                    # noqa: BLE001 — 任意依存の族
                continue
            entries = getattr(mod, table, None)
            if isinstance(entries, dict):
                out.append((mod, entries))
        return out

    def _resolve(self, name):
        """``(module, entry, key)`` for *name*; *key* is the name the ledger table itself uses."""
        for mod, entries in self._tables():
            if name in entries:
                return mod, entries[name], name
        # Canonical alias (opnames.LEDGER_ALIASES, phase 1): pinned to one ledger module.
        target = _opnames.LEDGER_ALIASES.get(name)
        if target is not None:
            for mod, entries in self._tables():
                if mod.__name__ == target[0] and target[1] in entries:
                    return mod, entries[target[1]], target[1]
        return None, None, None

    def _lookup(self, name):
        mod, entry, _key = self._resolve(name)
        return mod, entry

    def __dir__(self):
        names = set()
        for _mod, entries in self._tables():
            names.update(entries)
        return sorted(names)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        mod, entry, key = self._resolve(name)
        if mod is None:
            raise _lazy_namespace_attribute_error(name, "ledger")
        if name in _opnames.AMBIGUOUS_NAMES:
            _warn_ambiguous_ledger_name(name)

        fn = entry.get("func")

        def _call(*args, **kw):
            if "name" not in kw:
                return mod.call(key, *args, **kw)
            # 台帳の選択名との衝突を避け、出力アダプターを保つ。
            # Avoid binding the dispatcher name twice and keep the result adapter.
            result = fn(*args, **kw)
            adapter = getattr(mod, "RESULT_ADAPTERS", {}).get(key)
            return result if adapter is None else adapter(result)

        _call.__name__ = name
        _call.__qualname__ = "fullseye.ledger." + name
        # ★ 宣言 out 型に合わせる adapter は、タプルを返す op の**2 番目以降を
        #   捨てる**(``drizzle_resample`` の ``wht``、``piv_cross_correlate`` の
        #   ``info``)。捨てられた側が必要なとき、台帳の入口からは届かなかった。
        #   2026-09-06、超解像の PoC が ``flow, info = fs.ledger.piv_cross_correlate(...)``
        #   と書いて (2,R,C) を第 1 軸で開き、dy の 2 行目を dx として使い、
        #   ずれ推定を 0.12 → 0.74 画素にした(例外は出ない)。
        #   ``.raw`` で素の返りに届く: ``fs.ledger.piv_cross_correlate.raw(a, b)``。
        _call.raw = fn
        # ★ 署名の注釈(表示専用): ラッパーは (*args, **kw) だが、実体 ``fn`` の署名を
        #   ``__signature__`` に載せ、補完 / ``inspect.signature`` / help() で引数名と既定値が見えるようにする。
        #   束縛は実体が行う。 / The underlying op binds its arguments.
        #   アクセス時にだけ作る(import 時には何もしない)。署名が取れない実体は注釈なしで素通し。
        #   Display-only signature annotation; the call contract is unchanged; built lazily per access.
        try:
            import inspect as _inspect
            _call.__signature__ = _inspect.signature(fn)
        except (TypeError, ValueError):
            pass
        _call.__doc__ = "%s\n\n(台帳 %s / %s: %s -> %s)" % (
            (getattr(fn, "__doc__", None) or entry.get("doc") or ""),
            mod.__name__, entry.get("category"),
            entry.get("in"), entry.get("out"))
        return _call

    def __getitem__(self, name):
        return getattr(self, name)

    def __contains__(self, name):
        return self._lookup(name)[0] is not None

    def __iter__(self):
        return iter(self.__dir__())

    def __len__(self):
        return len(self.__dir__())

    def __repr__(self):
        return "<fullseye.ledger: %d 個の台帳 op(fs.ledger.<名前>(...) で呼ぶ)>" % len(self)


#: 型つき台帳 op の属性アクセス入口(:class:`_LedgerNamespace`)。
ledger = _LedgerNamespace()

# Canonical op names, phase 1 of the naming cleanup (2026-10-07). opnames.FACADE_ALIASES is the single
# source; this literal block exists so IDEs and static analysis see the names, and
# tests/test_op_names_phase1.py checks it against the table both ways. Each line binds the canonical
# name to the SAME object as the old facade name - the old names stay, unchanged.
camera_depth_to_points = depth_to_points  # opnames
camera_normals_from_depth = normals_from_depth  # opnames
camera_project_points = project_points  # opnames
camera_triangulate = triangulate  # opnames
cplx_domain_color = cplx_domain_colour  # opnames
estimate_normals_pca = estimate_normals  # opnames
euclidean_farthest_point_sampling = farthest_point_sampling  # opnames
glass_from_abbe = glass  # opnames
glyph_normalize = glyph_normalise  # opnames
histogram_match_nearest_rank = match_histogram  # opnames
histogram_match_transport = histogram_match  # opnames
image_global_entropy = image_entropy  # opnames
image_paint_mask = overlay_mask  # opnames
lens_trace_rays = trace_rays  # opnames
mesh_fill_holes = fill_holes  # opnames
mesh_mass_properties = inertia_tensor  # opnames
mesh_sample_surface = sample_surface  # opnames
mesh_vertices_taubin_smooth = smooth_taubin  # opnames
neighbor_index_gaps = neighbour_index_gaps  # opnames
optical_flow_magnitude = flow_magnitude  # opnames
points_euclidean_cluster_indices = euclidean_clusters  # opnames
points_region_growing_smoothness = region_growing  # opnames
recover_pose_from_essential = recover_pose  # opnames
reprojection_error_per_point = reprojection_error  # opnames
signal_bandpass = bandpass  # opnames
signal_highpass = highpass  # opnames
signal_lowpass = lowpass  # opnames
terrain_surface_normals = surface_normals  # opnames
vol_marker_watershed = vol_watershed  # opnames
wet_surface_color = wetness  # opnames

# op の返り値(型つき)を JSON に出し、bit そのままで戻す橋(fullseye/jsonio.py)。
# 台帳 op ではなく facade の入出力ユーティリティ(sort ごとに 1 つの JSON 形)。
from fullseye.jsonio import (  # noqa: E402,F401
    JSON_DATA_KINDS, to_jsonable, to_json, from_jsonable, from_json,
    save_json, load_json, to_json_lines, from_json_lines,
    is_envelope, as_value, apply_json,
)
# 同じ型付き結果を人が読む Markdown にし、JSON を埋め込んで戻す橋(fullseye/mdio.py)。
from fullseye.mdio import (  # noqa: E402,F401
    to_markdown, json_block, extract_json, report,
)
# 同じ材料(sections)を現場が使う Excel(.xlsx)レポートに書き出す(fullseye/xlsxio.py、
# openpyxl optional)。jsonio=機械 / mdio=読む / xlsxio=配る、の 3 系統。
from fullseye.xlsxio import (  # noqa: E402,F401
    save_xlsx_report,
)
# 検査ワークフロー層(2026-09-19): 計測 dict → 仕様照合 → 根拠つき Verdict(judge)、
# フォルダ → 一括 前処理・計測・判定 → 集計・SPC・レポート・監査ログ(inspect_batch)。
# どちらも op ではない facade(新アルゴリズム無し、既存 op/3 系統レポートの glue)。
from fullseye.judge import (  # noqa: E402,F401
    judge,
)
from fullseye.inspect_batch import (  # noqa: E402,F401
    inspect_batch, as_verdict,
)
# #3 ゴールデン比較: 基準画像と位置合わせ→差分→連結成分→計測 dict(judge / inspect_batch へ)。
from fullseye.golden import (  # noqa: E402,F401
    compare_to_golden, golden_measure, golden_spec,
)
# #4 フィクスチャ: 既知の良品/不良品セットで recipe + spec を配備前に検定し、仕様の余裕(margin)を出す。
from fullseye.fixture import (  # noqa: E402,F401
    inspection_fixture, spec_margins,
)
# 意味で op を引く(6 言語の要約・BM25、索引は fullseye/data/OP_SEARCH.json —— RAG の入口、2026-10-07)。
from fullseye.opsearch import search_ops  # noqa: E402,F401
# パラメータの束(2026-11-12): JSON / TOML / YAML から読み、op の引数だけを取り出す公開層。
# Parameter bundles are facade I/O utilities, not registry operators.
from fullseye.parambundle import (  # noqa: E402,F401
    ParamBundle, load_params, save_params, params_compare, param_grid, param_zip, sweep, run_params,
    ParamError, MissingParam,
)
from fslib import connection_opts  # noqa: E402,F401
from execution_record import (  # noqa: E402,F401  (規制実行型 / regulated execution types)
    ArtifactRef, AuditCheckpoint, AuditIntegrityError, AuditSink, AuditVerification,
    AuditWriteError, ExecutionContext, ExecutionRecord, SoftwareInventory, SoftwareProvenanceError,
    ValidationProfile, ValidationProfileError, artifact_ref, canonical_json,
    canonical_json_bytes, verify_audit_file,
)

__all__ = [
    "op", "ledger", "connection_opts",
    "orient2d", "orient3d", "incircle", "insphere",
    "orient2d_exact", "orient3d_exact", "incircle_exact", "insphere_exact",
    "point_in_polygon", "point_in_convex_polygon", "is_convex_polygon",
    "points_in_polygon", "polygon_select_at", "polygon_select_in", "angle_wrap",
    "point_in_tetrahedron", "point_in_convex_polytope",
    "is_delaunay_2d", "mesh_orientation_consistent",
    "PrecisionUnion",
    "cie_xyz_from_wavelength", "spectrum_to_srgb", "thin_film_reflectance",
    "grating_wavelengths", "grating_rgb", "thin_film_rgb", "ward_anisotropic",
    "fresnel_dielectric", "fresnel_conductor", "brewster_angle_deg", "critical_angle_deg",
    "metal_optical_constants", "metal_mirror_rgb", "beer_lambert_transmittance",
    "slab_transmittance", "refract_rays", "prism_min_deviation_deg",
    "finish_catalog", "tangent_field", "micro_normals", "blast_normals", "finish_shade",
    "material_catalog", "oren_nayar", "clearcoat_shade", "metallic_flake_normals",
    "sheen_shade", "weave_normals", "wood_grain", "wetness", "corrosion_mask",
    "subsurface_approx", "rough_transmission",
    "rough_contact", "love_kernel",
    "op_find", "op_run", "op_path", "op_assist", "op_presets", "op_producers",
    "op_consumers", "op_accepts", "op_data_kinds", "op_sorts",
    "run_tiled", "tile_info", "TilingError",
    "apply", "run_pipeline", "find_op", "list_ops", "op_names", "categories", "knob_summary",
    "load_pipeline", "load_pipeline_text", "pipeline_interface", "PipelineFile", "pipeline_from_dict",
    "read_def", "write_def", "DefinitionError",
    "ExecutionContext", "ArtifactRef", "SoftwareInventory", "ExecutionRecord",
    "ValidationProfile", "AuditSink", "AuditCheckpoint", "AuditVerification",
    "ValidationProfileError", "SoftwareProvenanceError", "AuditWriteError", "AuditIntegrityError",
    "canonical_json", "canonical_json_bytes", "artifact_ref", "verify_audit_file",
    "fallbacks", "fallback_counts", "fallback_overflow", "clear_fallbacks", "FullseyeFallbackWarning", "ImageSaveWarning",
    "strict_mode", "set_match_template", "FAILED_BACKENDS", "ambiguous_aliases", "reset_gpu", "gpu_open_ops",
    "reset_fast", "fast_open_ops", "MissingBackendError", "UnknownOperatorError", "MissingDependencyError", "near_op_names",
    "read_image", "write_image", "image_standardize_raw", "RT", "REGISTRY", "__version__", "version",
    "stereo", "disparity_map", "disparity_subpixel", "lr_consistency",
    "depth_from_disparity", "reproject_to_points",
    "census_transform", "disparity_census", "disparity_sgm",
    "speckle_filter", "fill_disparity", "disparity_confidence",
    "terrain", "elevation_map", "traversability", "foothold_score", "fill_gaps",
    "ground_surface", "ground_plane", "detect_obstacles",
    "fuse_elevation", "slope_map", "roughness_map", "surface_normals",
    "step_edges", "foothold_candidates",
    "locomotion", "contact_points", "com_from_silhouette", "support_polygon",
    "com_support_margin", "gait_phase",
    "occupancy", "occupancy_grid_2d", "inflate_obstacles", "clearance_map",
    "line_of_sight", "frontier_cells",
    "imgio", "to_float01", "to_uint8", "apply_cmap", "colorize_depth",
    "colorize_disparity", "colorize_labels", "colorize_height", "colorize_flow",
    "shaded_relief", "overlay_mask", "save", "load", "save_ply", "COLORMAPS",
    "colorize_categorical", "colorize_bivariate", "colorize_significance",
    "NORMS", "QUALITATIVE", "PERCEPTUAL_SAFE", "CVD_SAFE", "CYCLIC",
    "detect", "segment_objects", "object_descriptor", "nearest_prototype", "draw_objects",
    "registration", "kabsch", "icp", "point_to_plane_icp", "apply_transform",
    "icp_gated", "point_to_plane_icp_gated",
    "ncc_map_partial", "ncc_locate_ex", "shape_locate_fine",
    "pca_align", "register", "feature_register",
    "ppf", "PoseHypothesis", "ppf_model", "surface_match", "find_surface_pose",
    "ppf_pose_hypotheses", "pose_nms_symmetry",
    "bop", "BOPPoseEstimate", "read_bop_camera", "read_bop_scene_image", "read_bop_model",
    "read_bop_models_info", "bop_symmetry_transforms", "write_bop_results_csv",
    "read_bop_results_csv", "write_bop_val_targets", "evaluate_bop19_pose",
    "pointcloud", "estimate_normals", "voxel_downsample",
    "remove_statistical_outliers", "remove_radius_outliers", "fpfh",
    "pcseg", "fit_plane", "fit_plane_ransac", "fit_sphere_ransac", "fit_cylinder_ransac",
    "plane_distance", "height_above_plane", "remove_ground",
    "euclidean_clusters", "region_growing", "aabb", "obb", "crop_box", "crop_sphere",
    "farthest_point_sampling", "curvature", "centroid", "principal_axes",
    "pocviewer", "write_viewer", "viewer_spec", "viewer_text", "viewer_number", "viewer_mesh_tab",
    "viewer_points_tab", "viewer_frames_tab", "viewer_split_tab", "viewer_anim3d_tab",
    "viewer_export_strings", "viewer_motion_gate", "viewer_motion_gate_data", "viewer_quality_gate_data",
    "mesh", "read_mesh", "read_points", "write_mesh", "write_points", "sample_surface",
    "fileio", "table_write_csv", "table_read_csv",
    "mesh_write_ply", "mesh_read_ply", "mesh_write_stl", "mesh_read_stl",
    "mesh_write_obj", "mesh_read_obj", "mesh_write_off", "mesh_read_off",
    "points_write_xyz", "points_read_xyz",
    "e57_write", "e57_read",
    "archive_probe", "archive_list", "archive_extract", "archive_create",
    "astro_fits_write", "astro_fits_read",
    "em_mrc_write", "em_mrc_read",
    "nrrd_write", "nrrd_read",
    "nifti_write", "nifti_read",
    "ome_tiff_write", "ome_tiff_read",
    "mesh_to_points", "voxelize", "bounds", "recenter", "normalize_scale",
    "meshio_opt", "read_gltf", "read_gltf_merged", "read_las", "read_pcd", "formats_available",
    "volio", "read_volume", "write_volume", "list_dicom_series", "VolumeMeta",
    "raster", "read_raster", "to01", "read_depth", "read_pfm", "write_pfm", "save16",
    "render3d", "render_mesh", "look_at", "intrinsics_from_fov", "auto_view",
    "mesh_to_sdf", "voxelize_solid", "marching_cubes",
    "camera", "intrinsic_matrix", "decompose_intrinsics", "projection_matrix",
    "project_points", "backproject", "depth_to_points", "normals_from_depth",
    "normals_from_depth_edgeaware",
    "triangulate", "reprojection_error", "solve_pnp", "rodrigues", "rotation_log",
    "fundamental_matrix", "essential_matrix", "essential_from_fundamental",
    "decompose_essential", "recover_pose", "epipolar_lines",
    "distort_points", "undistort_points", "distort_image", "undistort_image", "estimate_distortion", "stereo_rectify", "camera_calibration",
    "odometry", "rgbd_odometry", "pnp_odometry", "integrate_trajectory",
    "umeyama_align", "trajectory_error",
    "grasp", "Grasp", "sample_antipodal_grasps", "grasps_from_mesh", "force_closure",
    "ferrari_canny_quality", "approach_vector_from_normals", "rank_grasps",
    "grasp_pose", "collision_free",
    "meshrepair", "is_watertight", "is_edge_manifold", "boundary_edges", "weld_vertices",
    "remove_degenerate_faces", "orient_consistent", "fill_holes", "smooth_taubin",
    "decimate_qem", "convex_hull", "inertia_tensor", "components",
    "volops", "vol_frangi", "vol_sato", "vol_hessian_blobness", "vol_distance_transform",
    "vol_label", "vol_region_props", "vol_gradient_magnitude", "vol_local_maxima", "vol_watershed",
    "vol_reduce_domain", "vol_bounding_box", "vol_crop_domain", "vol_uncrop",
    "vol_boundary", "vol_boundary_points", "vol_tiled_map",
    "vol_local_std", "vol_local_thickness", "vol_euler_number",
    "vol_granulometry", "vol_orientation_coherence",
    "volregion", "VolRLE", "vol_rle_encode", "vol_rle_decode", "vol_rle_volume",
    "vol_rle_bbox", "vol_rle_centroid", "vol_rle_union", "vol_rle_intersect",
    "vol_rle_difference", "vol_rle_components",
    "volgray", "vol_window_level", "vol_equalize", "vol_gamma", "vol_stretch",
    "volxform", "vol_resize", "vol_rotate", "vol_affine",
    "volprobe", "vol_profile_line", "vol_edge_probe", "vol_wall_thickness",
    "volfreq", "vol_fft_lowpass", "vol_fft_highpass", "vol_fft_bandpass",
    "volrestore", "vol_gaussian_psf", "vol_richardson_lucy",
    "handpose", "hand_landmarks", "finger_flexions", "hand_skeleton_edges", "draw_hand_landmarks",
    "complexops", "cx_fft", "cx_ifft", "cx_magnitude", "cx_phase", "cx_real", "cx_imag",
    "cx_log_magnitude", "cx_from_mag_phase", "phase_unwrap", "cx_wiener_deconvolve",
    "cx_apply_transfer_function", "cx_bandpass",
    "specops", "stain_unmix", "stain_recompose", "stain_vectors_from_patches",
    "SAMPLE_PHOTOS", "sample_photo", "sample_photo_rgb", "sample_photo_raw",
    "sample_stereo_pair", "sample_photo_credit",
    "sem_metal_layer_cache", "sem_metal_layer_root", "sem_metal_layer_pairs",
    "sem_metal_layer_credit", "e57_bunny_cache", "e57_bunny_files",
    "walnut_cbct_projection_indices", "walnut_cbct_cache", "walnut_cbct_write_manifest",
    "walnut_cbct_root", "walnut_cbct_credit",
    "dtu_pv_irt_cache", "dtu_pv_irt_root", "dtu_pv_irt_frame", "dtu_pv_irt_load", "dtu_pv_irt_credit",
    "STAIN_VECTORS",
    "BandMeta", "read_envi", "write_envi", "spec_band", "spec_rgb_composite",
    "spec_nearest_band", "spec_band_ratio", "spec_index", "spec_angle_mapper", "spec_pca",
    "spec_mnf", "spec_unmix", "spec_endmembers_ppi", "spec_continuum_removal",
    "spec_pansharpen", "spec_decorrelation_stretch", "spec_fuse",
    "deformreg", "warp_by_field", "demons_register", "field_magnitude", "residual_ssd",
    "synthetic_scene", "warp_homography", "corner_error", "condition_homography",
    "warp_parametric", "synthesize_moving", "smooth_test_field",
    "videops", "temporal_mean", "temporal_median", "temporal_std", "temporal_max",
    "temporal_min", "frame_difference", "background_subtraction", "temporal_gradient",
    "motion_energy", "moving_average", "spatiotemporal_gaussian", "spatiotemporal_sobel",
    "per_frame", "flicker_reduce", "optical_flow_sequence",
    "pose", "pose_descriptor", "skeleton_nodes", "principal_axis",
    "flow", "optical_flow_lk", "optical_flow_hs", "warp_by_flow",
    "dic_displacement", "strain_from_displacement", "stress_from_strain", "stress_uncertainty",
    "flow_magnitude", "flow_angle", "track_points",
    "motion", "frame_motion_energy", "dominant_motion", "flow_from_model",
    "residual_motion", "motion_segments", "motion_energy_series", "detect_events",
    "sceneflow", "flow_divergence", "flow_curl", "focus_of_expansion", "time_to_contact",
    "looming", "ego_translation_from_flow", "scene_flow",
    "features", "harris_corners", "fast_corners", "describe_patches",
    "match_descriptors", "match_keypoints",
    "events", "simulate_events", "event_count", "event_image", "event_rate",
    "event_rate_map", "time_surface", "warp_frame", "contrast_maximization",
    "video", "read_frames", "iter_frames", "frame_pairs", "write_video", "probe",
    "recipes", "recipe", "measure", "line_profile", "distance", "angle",
    "region_perimeter_estimate", "fit_line", "fit_circle", "fit_circle_geometric", "roundness_profile", "fit_curve_principal_axis", "phase_correlation_shift", "fit_ellipse", "fit_rectangle2", "fit_rectangle2_lsq",
    "fit_line3", "fit_plane3", "fit_sphere3", "fit_circle3", "fit_surface_principal_axes",
    "smallest_box3", "smallest_box3_axis", "fit_box3", "smallest_sphere3", "inner_box3",
    "measure3d", "regionprops3d", "ops3d", "pipeline3d",
    "FullseyeEngine", "diagnose_stages", "graphengine", "FullseyeGraph",
    "pipeline_states", "StageCache", "assess_validity", "input_reference", "resolve_input_ref", "file_sha256",
    "cache_summary_text",
    "Camera", "list_cameras", "open_framegrabber", "grab_image", "close_framegrabber",
    "open_channel", "protocols", "capabilities", "Channel",
    "TcpChannel", "UdpChannel", "HttpChannel", "ModbusTcpChannel", "ModbusTcpServer",
    "ModbusRtuChannel", "ModbusRtuLoopback",
    "CommError", "unregister_protocol",
    "modbus_build_pdu", "modbus_parse_response", "modbus_apply_pdu",
    "modbus_crc16", "modbus_rtu_frame", "modbus_rtu_unframe",
    "DigitalIO", "pulse", "signal_result", "signal_verdict", "wait_input",
    "open_driver", "drivers", "register_driver", "unregister_driver",
    "DeviceError",
    "read_wav", "write_wav", "read_audio", "read_wav_channels", "spectrum", "spectrogram", "spectrogram_calibrated",
    "signal_level_intervals",
    "lowpass", "highpass", "bandpass", "envelope", "rms", "find_peaks",
    "signal_local_std", "signal_quantize", "signal_companding_mu_law",
    "peak_subbin", "point_spectrum", "signal_features",
    "algo", "algo_ops", "algo_categories", "find_algo", "run_algo",
    "algo_to_python", "algo_to_c", "algo_difftest",
    "synth", "learn_features", "synthesize_like", "match_histogram",
    "radial_power_spectrum", "feature_distance", "patch_novelty", "pyramid_stat_distance",
    "funct1d", "smooth_funct_1d_gauss", "smooth_funct_1d_mean",
    "derivate_funct_1d", "integrate_funct_1d",
    "zero_crossings_funct_1d", "local_min_max_funct_1d",
    "funct_1d_to_pairs", "abs_funct_1d", "negate_funct_1d", "scale_y_funct_1d",
    "compose_funct_1d", "num_points_funct_1d", "distance_funct_1d",
    "sample_funct_1d", "get_pair_funct_1d", "invert_funct_1d",
    "transform_funct_1d", "x_range_funct_1d", "y_range_funct_1d",
    "get_y_value_funct_1d", "create_funct_1d_array", "create_funct_1d_pairs",
    "match_funct_1d_trans",
    "mathops", "mat_solve", "mat_lstsq", "mat_svd", "mat_eigh", "mat_pinv", "mat_cond",
    "mat_lu", "mat_qr", "mat_cholesky", "mat_eig",
    "stat_describe", "stat_histogram", "stat_covariance", "stat_correlation",
    "stat_zscore",
    "interp_linear", "interp_cubic", "interp_scattered",
    "poly_fit", "poly_eval", "poly_roots",
    "cplx_contour_circle", "cplx_poly_eval", "cplx_contour_integral",
    "cplx_winding_number", "cplx_cauchy_value", "cplx_argument_principle",
    "cplx_laurent_coeffs", "cplx_joukowski", "cplx_mobius", "cplx_cr_residual",
    "cplx_plane_grid", "cplx_rational_field", "cplx_domain_colour",
    "cplx_newton_basins", "cplx_escape_time", "mandelbrot_interior",
    "potential_flow_joukowski", "joukowski_circulation",
    "circle_packing_apollonian", "ford_circles",
    "phyllotaxis_pattern", "neighbour_index_gaps",
    "ifs_fractal", "ifs_similarity_dimension",
    "space_filling_curve", "curve_locality",
    # 波動と力学系(2026-09-23)
    "wave_membrane_mode", "wave_mode_frequencies", "wave_nodal_lines",
    "wave_two_slit", "wave_fringe_period", "wave_grating_orders",
    "wave_dominant_frequency",
    "ode_flow_states", "ode_vector_field_grid", "dynsys_poincare_section",
    "dynsys_lyapunov_spectrum", "dynsys_bifurcation_map",
    "dynsys_correlation_dimension",
    "abel_transform", "abel_inverse", "abel_inverse_image", "abel_revolve", "hankel_transform", "tf_poles_zeros", "tf_freq_response", "tf_impulse_response", "tf_step_response", "tf_bilinear", "laplace_inverse_talbot", "laplace_inverse_func", "humanoid_walk_clip",
    "peg_scene_build", "peg_set_pose", "peg_wrist_render", "peg_scene_close", "peg_contact_state", "peg_two_point_depth_sim", "peg_depth_sample_offset", "peg_insertion_run", "peg_insertion_grid",
    "puck_challenge_mjcf", "puck_mujoco_run",
    "pegfail_scene_build", "pegfail_episode_run", "pegfail_failure_grid",
    "heap_mujoco_pour", "heap_mujoco_discharge",
    "pegtactile_episode_run", "pegtactile_prefetch", "pegtactile_process_episode", "pegtactile_cutaway_xml",
    "cutting_mujoco_wrist",
    "diabolo_mujoco_simulate",
    "pegsym_scene_build", "pegsym_views", "pegsym_insert_try", "pegsym_search_run", "pegsym_two_point_depth_sim", "pegsym_scene_close",
    "polish_scene_build", "polish_stroke_run", "polish_scene_close",
    "scoop_mujoco_fill", "scoop_mujoco_pour",
    "hankel_image", "dct_transform", "wavelet_filters", "dwt_transform", "dwt_inverse",
    "erf", "erfc", "bessel", "gauss_quadrature", "gauss_cubature", "chebyshev_coeffs_nd", "chebyshev_eval_nd", "low_discrepancy", "chebyshev_nodes", "interp_barycentric", "integrate_hamiltonian",
    "lomb_scargle", "music_doa", "esprit_doa", "ula_snapshots", "n_sources_mdl", "hilbert_analytic",
    "assign_hungarian", "hist_distance", "stat_ttest_paired", "stat_ttest_welch", "stat_ks_test", "stat_chi2_gof", "crlb_gaussian", "kalman_smooth", "mat_expm", "mat_logm", "se3_exp", "se3_log",
    "mesh_euler_characteristic", "angle_defect", "delaunay_triangulate", "geodesic_heat", "geodesic_heat_grid", "mesh_torus",
    "nurbs_curve", "nurbs_circle", "nurbs_surface", "nurbs_revolve",
    "visiondesign", "system_geometry", "resolving_power", "system_feasibility",
    "image_formation", "detectability_limit",
    "defectgen", "defect_scratch", "defect_pits", "defect_crack", "defect_blob",
    "surface_texture", "composite_defect", "defect_stats",
    "visionlab", "VisionSystem", "render_part", "inspection_sweep",
    "detection_report",
    "lightfield", "lf_synthesize", "lf_from_mla", "lf_to_mla", "lf_stats",
    "lf_subaperture", "lf_center_view", "lf_views", "lf_epi",
    "lf_refocus", "lf_focal_stack", "lf_aperture_mask", "lf_synthetic_aperture",
    "lf_depth_from_focus", "lf_epi_slope", "lf_disparity_to_depth",
    "lf_all_in_focus", "lf_plenoptic_design", "mla_sag_normal",
    "photoncount", "photon_sample", "photon_statistics", "photon_uncertainty",
    "anscombe_transform", "anscombe_inverse",
    "spad_deadtime_apply", "spad_deadtime_correct", "tcspc_coates_correct",
    "tcspc_simulate", "tcspc_irf_convolve", "tcspc_background_subtract",
    "tcspc_stats", "dtof_depth", "dtof_cube_simulate", "dtof_cube_depth",
    "lifetime_fit", "lifetime_phasor",
    # dsp の 12 名は上流で既に export 済み。ここで足すのは module 参照と
    # 漏れていた 2 つだけ(2026-09-01: 全部足して重複させた回帰)
    "dsp", "resample", "zero_crossing_rate",
    "specularity", "motionmag", "pose_quat", "quatimage", "rangedoppler",
    "acoustics", "interferometry", "flyvision", "spc", "graphinv", "treemorph", "segcompare", "textregion", "vxcore", "residue", "doe", "multivar", "sensitivity", "simcal", "simcalcheck", "converge", "mcphoton", "deconvstop", "codematch",
    "gfx2d", "alpha_composite", "alpha_composite_premul", "blend_mode", "bloom",
    "chromatic_aberration", "color_grade", "color_lut", "dither", "film_grain",
    "layer_stack", "light_mask", "linear_to_srgb", "nine_slice",
    "normal_map_decode", "normal_map_shade", "palette_quantize",
    "parallax_layers", "particle_emit", "particle_render", "particle_step",
    "premultiply", "radial_light", "shadow_cast_2d", "sprite_blit",
    "sprite_sheet_slice", "sprite_synthesize", "sprite_transform",
    "srgb_to_linear", "tilemap_render", "unpremultiply", "vignette",
    "viewport", "BLEND_MODES",
    "raw_black_level", "raw_dead_pixel_mask", "raw_dead_pixel_correct", "lens_shading_gain", "lens_shading_correct",
    "awb_gains", "rgb_apply_gains", "raw_apply_gains", "raw_demosaic_bilinear", "color_correction_matrix",
    "hue_saturation", "brightness_contrast", "BAYER_PATTERNS",
    "cadmap", "cad_pixel_to_surface", "cad_surface_to_pixel",
    "cad_defect_to_cad", "cad_visible_faces",
    "palette", "semantic_palette", "role_color", "role_rgb8", "diverging_lut", "assert_not_red_green_pair", "ROLES", "ROLE_MARKERS", "SCHEMES",
    # 差を測る層(srgb_to_linear / linear_to_srgb は gfx2d が実体なので再輸出しない)
    "imgmetrics", "opsimgmetrics",
    "rgb_to_lab", "lab_to_rgb", "rgb_to_xyz", "xyz_to_lab",
    "delta_e_2000", "delta_e_76", "delta_e_map",
    "mse", "rmse", "psnr", "ssim", "ssim_map", "ms_ssim",
    "joint_histogram", "image_entropy", "joint_entropy",
    "mutual_information", "normalized_mutual_information",
    "compressed_size", "ncd", "compare_images", "data_range_of",
    "measure_with", "metrics_table",
    "D65_WHITE", "MS_SSIM_WEIGHTS", "CIEDE2000_TEST_PAIRS",
    # 分布を運ぶ層(測る imgmetrics と対)
    "colortransport", "opscolortransport",
    "wasserstein_1d", "transport_plan_1d", "histogram_match", "color_transfer",
    "sinkhorn", "sinkhorn_distance", "sinkhorn_divergence", "transport_cost",
    "apply_transport", "gaussian_transport_map", "poisson_blend",
    "COLOR_TRANSFER_METHODS",
    # 画像フォレンジック層(断定せず証拠量を返す)
    "imgforensics", "opsimgforensics",
    "perceptual_hash", "hash_distance", "sensor_fingerprint", "fingerprint_correlate",
    "fingerprint_strength_map", "error_level_map", "jpeg_quality_estimate",
    "jpeg_ghost_map", "jpeg_ghost_quality", "noise_inconsistency_map",
    "copy_move_regions", "watermark_embed", "watermark_extract", "watermark_capacity",
    "null_distribution", "evidence_quantile",
    "astrostack", "opsastrostack",
    "synth_starfield", "synth_frame_series", "frame_quality", "lucky_select",
    "noise_sigma", "sigma_clip_stack", "drizzle_resample", "cosmic_ray_reject",
    "cosmic_ray_reject_stack", "star_detect", "psf_fit", "aperture_photometry",
    "frame_align", "align_frames",
    "STACK_MODES", "PSF_MODELS", "ALIGN_MODELS", "NOISE_METHODS",
    # 契約層(人が呼ぶ経路 / 自動で回す経路)とシステムパラメータ
    "metriccontract", "MetricContractError", "Attempt", "attempt", "attempt_all",
    "DIRECTIONS", "worst_case", "value_or_worst", "best_of", "rank_attempts",
    "fssystem", "set_system", "get_system", "query_system", "system",
    "reset_system", "system_snapshot", "pipeline_stage_limit_message",
    "fsthreads", "blas_threads",
    "annotate", "opsannotate", "measure_text", "text_box", "arrow", "leader_line",
    "label_points", "crosshair", "legend_box", "color_bar", "scale_bar",
    "axes_transform", "data_to_pixel", "nice_ticks", "axes_frame", "grid_lines",
    "ticks", "plot_series", "overlay_labels", "zoom_inset", "compare_frame",
    "panel_grid", "rounded_rect", "filled_polygon", "arc", "ellipse",
    "annotate_leader_layout", "annotate_leader", "annotate_markers", "annotate_legend",
    "annotate_dimension_layout", "annotate_dimension", "annotate_angle_layout",
    "annotate_angle", "annotate_scale_bar_layout", "annotate_scale_bar",
    "annotate_orientation", "annotate_inset_layout", "annotate_inset",
    "annotate_outline_layout", "annotate_outline", "annotate_text_path_layout",
    "annotate_text_path", "annotate_table_layout", "annotate_table",
    "annotate_invert_visibility", "annotate_invert",
    "annotate_invert_path", "annotate_colorbar", "annotate_panel_label",
    "annotate_figure_grid_layout", "annotate_figure_grid",
    "annotate3d",
    "meshres",
    "mesh_edge_stats", "mesh_detail_map", "mesh_split_long_edges", "mesh_isotropic_remesh",
    "mesh_sample_points", "mesh_lod_chain", "mesh_select_lod", "mesh_reduction_report",
    "contourfeat", "contour_features", "contour_select", "line_features", "line_select", "line_parallel_pairs",
    "bridge_picture", "picture_from", "picture_to",
    "bridge_table", "table_save", "table_open", "table_frame", "table_from_frame",
    "bridge_regions", "annotation_make", "annotation_labels", "annotations_write", "annotations_read",
    "bridge_ros", "ros_message", "ros_value", "ros_text", "ros_from_text",
    "bridge_result", "result_make", "result_check", "result_text", "result_read", "result_table", "result_schema",
    "bridge_send", "ResultSender",
    "cloudio", "cloud_make", "cloud_points", "cloud_take", "cloud_merge", "cloud_read", "cloud_write",
    "gssel", "gs_read", "gs_write", "gs_take", "gs_to_cloud", "gs_features", "gs_select", "gs_remove_floaters",
    "cloudsel", "cloud_features", "cloud_select", "cloud_remove_outliers", "cloud_select_in", "cloud_select_near",
    "cloud_groups", "cloud_select_groups",
    "grouping", "group_kmeans", "group_density", "group_mixture", "group_count", "group_assign", "group_pixels",
    "group_labelimage", "group_label_convert",
    "object_table", "object_select", "object_items", "object_suggest", "object_learn", "object_judge",
    "blob_label", "area_center_gray", "gray_features",
    "mt_space", "mt_distance", "mt_items", "mt_limit", "mt_ranges", "mt_optimize",
    "selectcond", "select_rows", "condition_names", "ConditionError",
    "mesh_decimate_preserving", "pc_density", "pc_poisson_disk", "pc_fill_sparse",
    "pc_density_equalize", "pc_lod_chain", "pc_thinning_report",
    "videostream", "opsvideostream",
    "FrameRing", "StatefulOp", "TemporalMedianWindow", "MovingAverageWindow",
    "BackgroundSubtractionWindow", "FrameDifference", "ExponentialBackground", "RunningStats",
    "OpticalFlowStream", "VideoPipeline", "stream_replay",
    "MotionHistoryImage", "ThreeFrameDifference", "RunningGaussianForeground",
    "TemporalBilateral", "Deflicker", "SceneCutDetection",
    "temporal_median_window", "moving_average_window", "background_subtraction_window",
    "frame_difference_causal", "exponential_background", "exponential_foreground",
    "running_mean_std", "optical_flow_magnitude_stream",
    "motion_history_image", "motion_energy_image", "three_frame_difference",
    "running_gaussian_foreground", "running_gaussian_background",
    "temporal_bilateral", "deflicker", "scene_cut_detection",
    "annotate3d_project", "annotate3d_arrow", "annotate3d_label",
    "annotate3d_scale_bar", "annotate3d_axes", "annotate3d_bbox", "annotate3d_measure",
    "project_anchors",
    "drawlist", "DrawList", "DrawListError", "diff_command_lists", "format_diff", "flush_buffer", "default_text_metrics", "measured_text_metrics", "COMMAND_SPECS", "TEXT_ADVANCE_RATIO",
    "drawstyle", "DrawStyle", "draw_style", "current_style", "set_color", "set_line_width", "set_line_style", "set_draw", "resolve_pattern", "resolve_color", "LINE_STYLES", "DRAW_MODES",
    "imagedraw", "draw_line", "draw_polyline", "draw_circle", "draw_markers", "draw_contour", "new_canvas",
    "ctscan", "tomography_gpu", "ct_scan_geometry", "shepp_logan_3d", "ellipsoid_phantom",
    "ellipsoid_projections", "ct_forward_project", "ct_adjoint_project", "fdk_reconstruct",
    "sirt_reconstruct", "os_sart_reconstruct", "tv_reconstruct", "ct_dual_energy_reconstruct",
    "tomography", "projection_angles", "sinogram_design", "ellipse_phantom",
    "ellipse_sinogram", "radon_transform", "backproject_sinogram",
    "filtered_backprojection", "filtered_backprojection_like", "sart_reconstruct", "beam_hardening_apply",
    "beam_hardening_correct", "ring_artifact_apply", "ring_artifact_remove",
    "metal_trace_interpolate", "sinogram_center_of_rotation",
    "sinogram_center_shift", "radon_volume", "fbp_volume",
    "volcolor", "vol_colorize_labels", "vol_label_color_flicker",
    "vol_label_legend", "vol_label_mpr_rgb", "vol_label_overlay",
    "vol_label_palette", "vol_label_shape_stats", "vol_label_slice_rgb",
    "vol_label_volume_render", "vol_labels_to_meshes", "vol_select_labels",
    "chromatic_confocal_height", "chromatic_confocal_simulate",
    "csi_contrast_map", "csi_design", "csi_envelope", "csi_height_map",
    "csi_peak_position", "csi_signal_simulate", "csi_stack_simulate",
    "angular_resample", "apply_weighting", "bearing_defect_frequencies",
    "calibrate_sound_pressure", "cepstrum", "coherence", "compare_recordings", "envelope_spectrum", "equivalent_level",
    "istft", "octave_bands", "octave_spectrum", "order_spectrum",
    "percentile_level", "spectral_kurtosis", "stft", "stft_cola_check",
    "synthesize_bearing_signal", "synthesize_speed_ramp",
    "transfer_function", "weighting_response",
    "beamform_delay_sum", "beamform_doa", "fmcw_beat_simulate",
    "fmcw_design", "fmcw_range_profile", "fmcw_window_apply",
    "range_doppler_map", "range_doppler_peaks",
    "iqft2", "monogenic_amplitude", "monogenic_orientation",
    "monogenic_phase", "monogenic_signal", "qft2", "quat_color_filter",
    "quat_color_rotate", "quat_conjugate_image", "quat_correlate",
    "quat_image_multiply", "quat_norm", "quat_normalize_image",
    "quaternion_to_rgb", "rgb_to_quaternion", "riesz_displacement",
    "riesz_displacement_series", "riesz_motion_magnify",
    "riesz_transform",
    "axis_angle_to_quat", "convert_point_3d_cart_to_spher",
    "convert_point_3d_spher_to_cart", "convert_pose_type", "create_pose",
    "dual_quat_compose", "dual_quat_conjugate", "dual_quat_interpolate",
    "dual_quat_normalize", "dual_quat_to_pose", "dual_quat_to_screw",
    "dual_quat_trans_point_3d", "get_pose_type",
    "hom_mat3d_to_pose_local", "pose_average", "pose_compose",
    "pose_invert", "pose_to_dual_quat", "pose_to_hom_mat3d_local",
    "pose_to_quat", "quat_compose", "quat_conjugate", "quat_interpolate",
    "quat_normalize", "quat_rotate_point_3d", "quat_to_hom_mat3d",
    "quat_to_pose", "screw_to_dual_quat",
    "band_snr", "complex_steerable_decompose",
    "complex_steerable_reconstruct", "displacement_series",
    "motion_magnify", "phase_displacement", "synthesize_translation",
    "temporal_band_power", "temporal_bandpass",
    "specular_diffuse_split", "specular_free_transform",
    "specular_coefficient_map", "illuminant_from_dichromatic_planes",
    "brdf_blinn_phong", "brdf_microfacet", "dichromatic_render",
    "photometric_stereo_robust", "photometric_residual",
    "polarization_render", "polarization_separate",
    "polarization_dolp_map", "polarization_stokes", "polarization_analyze",
    "polarization_stokes_map",
    "optics", "thin_lens", "abcd_matrix", "abcd_trace", "depth_of_field",
    "relative_illumination",
    "airy_pattern", "angular_spectrum_propagate", "fraunhofer_pattern",
    "fourier_plane_filter", "four_f_filter",
    "gaussian_beam", "defocus_from_shift", "pupil_psf", "pupil_blur",
    "psf_to_mtf", "mtf_diffraction", "wavefront_stats",
    "encircled_energy", "ensquared_energy", "energy_radii", "mtf_tangential_sagittal",
    "jones_element", "jones_apply", "stokes_from_jones",
    "mueller_element", "mueller_apply", "stokes_analyze", "mueller_partial_polarizer",
    "polarization_demosaic", "polarization_demosaic_color", "mueller_from_intensities", "mueller_checks",
    "POLARIZATION_MOSAIC_LAYOUT", "POLARIZATION_SWEEP_ANGLES",
    "raytrace", "lens_system", "thick_lens", "glass", "refractive_index",
    "example_system", "paraxial_trace", "trace_rays", "ray_bundle",
    "spot_diagram", "spot_stats", "ray_fan", "opd_map", "opd_samples",
    "wavefront_from_opd", "seidel_coefficients", "tolerance_analysis",
    "glass_catalog", "sellmeier", "chromatic_shift", "chief_ray", "with_wavelength",
    "with_aiming", "ray_aiming", "set_vignetting",
    "lensopt", "optimize_lens", "merit_function", "bend_singlet",
    "sensorchar", "emva_pair_statistics", "emva_photon_transfer", "emva_quantum_efficiency", "emva_linearity_error", "emva_snr_curve", "emva_sensitivity_threshold", "emva_dynamic_range", "emva_dark_current", "emva_spatial_nonuniformity", "emva_defect_pixels", "emva_highpass", "emva_spectrogram", "emva_total_snr", "emva_exposure_for_snr", "emva_photon_exposure", "emva_bspline_regression", "emva_ptc_linearity_check", "emva_noise_whiteness", "emva_filter_distortion",
    "sensorgeneral", "emva_general_sensitivity", "emva_general_nonuniformity", "emva_general_relative_qe",
    "edgesfr", "edge_spread", "sfr_from_edge", "mtf50", "veiling_glare_index",
    "illumdesign", "light_source", "irradiance_map", "illumination_uniformity",
    "defect_contrast", "lighting_sweep", "illumination_design",
    "solid_angle_light", "solid_angle_boundaries", "solid_angle_brightness", "solid_angle_sweep", "solid_angle_render",
    "illumination_train", "illumination_field", "coaxial_illumination",
    "lightplan", "height_render", "light_plan", "groove", "turn_light",
    "lensimage", "psf_from_opd", "psf_field_grid", "through_focus_mtf", "distortion_map",
    "render_through_lens", "defect_dataset", "calibration_views",
    "anaglyph_preview", "cubemap_to_dir", "dir_to_cubemap", "dir_to_equirect",
    "equirect_to_dir", "fisheye_project", "fisheye_unproject", "ods_from_cubemap_pair",
    "panorama_scene", "perspective_project", "perspective_unproject", "stereo_unpack",
    "vision", "vision_ops", "Image", "Pipeline", "pipeline",
    # ★字の検証・修正(glyph_*)。**dir() でなく __all__ が一次情報**なので
    #   ここに載せる —— dir は環境依存で、載せ忘れは全体スイートでしか出ない。
    "glyphops", "glyph_fonts", "glyph_render", "glyph_render_text",
    "glyph_normalise", "glyph_skeleton_chamfer", "glyph_distance",
    "glyph_typeface_noise_floor", "glyph_rendering_noise_floor",
    "glyph_ink_colors", "glyph_stroke_thickness", "glyph_match_stroke_weight",
    "glyph_edge_transition_width", "glyph_replace", "glyph_split_cells",
    "glyph_correct_spec", "glyph_find_plate", "glyph_rewrite_line",
    "glyph_find_text_lines", "glyph_make_spec",
    "search_ops",
    "ParamBundle", "load_params", "save_params", "params_compare", "param_grid", "param_zip", "sweep", "run_params",
    "ParamError", "MissingParam",
    "JSON_DATA_KINDS", "JSON_SORTS", "to_jsonable", "to_json", "from_jsonable", "from_json",
    "save_json", "load_json", "to_json_lines", "from_json_lines",
    "is_envelope", "as_value", "apply_json",
    "to_markdown", "json_block", "extract_json", "report",
    "save_xlsx_report",
    "judge", "inspect_batch", "as_verdict",
    "compare_to_golden", "golden_measure", "golden_spec",
    "inspection_fixture", "spec_margins",
    "ncc_map_3d", "gradient_normals", "subpixel_refine_edges", "min_max_gray_n",
    "gen_gauss_bandpass", "apply_bandpass", "gaussians_to_mesh", "ensure_gray", "ensure_color",
    "dilation2", "get_bounding_box_object_model_3d", "normals_to_gradients", "integrate_gradients",
    "triangulate_points", "rel_pose_to_essential_matrix", "pyr_down", "image_pyramid",
    "rotational_symmetry_score",
    "center_from_symmetric_edges", "reflection_axis", "rotational_symmetry",
    "symmetry_difference_map", "symmetry_score",
    "register_pointclouds", "align_cad_to_scan", "measure_plane", "inspect_roundness", "match_sdf",
    "register_auto",
]
# Canonical op names, phase 1 (bound above; opnames.FACADE_ALIASES is the source).
__all__ += [
    "camera_depth_to_points",
    "camera_normals_from_depth",
    "camera_project_points",
    "camera_triangulate",
    "cplx_domain_color",
    "estimate_normals_pca",
    "euclidean_farthest_point_sampling",
    "glass_from_abbe",
    "glyph_normalize",
    "histogram_match_nearest_rank",
    "histogram_match_transport",
    "image_global_entropy",
    "image_paint_mask",
    "lens_trace_rays",
    "mesh_fill_holes",
    "mesh_mass_properties",
    "mesh_sample_surface",
    "mesh_vertices_taubin_smooth",
    "neighbor_index_gaps",
    "optical_flow_magnitude",
    "points_euclidean_cluster_indices",
    "points_region_growing_smoothness",
    "recover_pose_from_essential",
    "reprojection_error_per_point",
    "signal_bandpass",
    "signal_highpass",
    "signal_lowpass",
    "terrain_surface_normals",
    "vol_marker_watershed",
    "wet_surface_color",
]

# What a camera sees of a 3-D scene, and back from its pixels to 3-D (camview; the conventions are written there).
# The names are provisional and read from one place, opscamview.NAMES.
from opscamview import public as _camview_public  # noqa: E402

globals().update(_camview_public())
__all__ += list(_camview_public())

# On a plane: 3-D points, polygons with holes, regions (planeconv). Provisional names, from opsplaneconv.NAMES.
from opsplaneconv import public as _planeconv_public  # noqa: E402

globals().update(_planeconv_public())
__all__ += list(_planeconv_public())

# Solid conversions and section dimensions, from opssolidconv.NAMES. / 立体変換と断面寸法。
from opssolidconv import public as _solidconv_public  # noqa: E402

globals().update(_solidconv_public())
__all__ += list(_solidconv_public())

# Poses between named frames, chained with their errors (posetree). Provisional names, from opsposetree.NAMES.
from opsposetree import public as _posetree_public  # noqa: E402

globals().update(_posetree_public())
__all__ += list(_posetree_public())

from jointeffort import effort_cost, gravity_torque, least_effort_pose, potential_energy  # noqa: E402

__all__ += ["gravity_torque", "potential_energy", "effort_cost", "least_effort_pose"]

# Why an answer is undecided, in words: explain_result(result, lang="ja").
from reasons import explain_result  # noqa: E402

__all__ += ["explain_result"]

# The person at the screen: show(img) or show("out.png") opens a window, windows() lists, moves and closes them.
from fullseye_view import show, show_image, windows  # noqa: E402

__all__ += ["show", "show_image", "windows"]

# What a window can take beside arrays and files: one type for every drawing (diagrams, charts, light paths, colour bars; docs/DRAWING_FORMAT.md),
# and the clock of live processing (show(cycles) opens the times, show(img, timing=cycles) puts them below the picture).
from fullseye_diagram_format import Drawing, as_drawing  # noqa: E402
from fullseye_time import Cycles  # noqa: E402

__all__ += ["Cycles", "Drawing", "as_drawing"]

# Charts of measured values: control charts, histogram with specification limits. plot(values, "individuals") computes; show(...) opens a window.
from fullseye_plot import plot  # noqa: E402

__all__ += ["plot"]

# 名前の当て推量への案内(外部 AI レビュー N223): `fullseye.Engine` / `fullseye.Graph` / `fullseye.op_info` は
#   存在したことがない(公開名は FullseyeEngine / FullseyeGraph、op の情報は op_assist / op_find)。
#   別名(alias)は足さない —— 同じものに名前が 2 つ出来るので。代わりに AttributeError の文面で本名を案内する。
#   hasattr は False のまま、表に無い名前は標準の AttributeError。
_NAME_HINTS = {
    "Engine": ("FullseyeEngine", "dict-step engine: a list of (op, a, b) stages"),
    "Graph": ("FullseyeGraph", "branch + merge DAG of operators"),
    "DAG": ("FullseyeGraph", "branch + merge DAG of operators"),
    "op_info": ("op_assist / op_find / find_op", "op spec, presets and next ops; CLI: fullseye has <name>"),
    "op_help": ("op_assist / op_find / find_op", "op spec, presets and next ops; CLI: fullseye has <name>"),
    "describe_op": ("op_assist / op_find / find_op", "op spec, presets and next ops; CLI: fullseye has <name>"),
    "get_op": ("find_op", "look an operator up by name; CLI: fullseye has <name>"),
    "search_ops": ("op_find", "search operators by words"),
    "list_operators": ("list_ops / op_names", "list operators"),
    # The same with names from other libraries: a picture is shown with show, read with read_image, written with write_image.
    **{name: ("show", "show a picture to the person in a window: fullseye.show(img) or fullseye.show('out.png')")
       for name in ("imshow", "display", "view", "show_png", "show_picture", "show_result", "display_image", "view_image",
                    "open_image", "namedWindow")},
    **{name: ("windows", "list, move, arrange and close the windows: fullseye.windows('close', 'all')")
       for name in ("close_window", "close_windows", "close_all", "destroyAllWindows", "destroyWindow", "moveWindow", "tile_windows")},
    **{name: ("read_image", "read a picture file: fullseye.read_image('in.png')") for name in ("imread", "load_image", "open_png")},
    **{name: ("write_image", "write a picture file: fullseye.write_image('out.png', img)") for name in ("imwrite", "imsave", "save_image")},
}


class _LazyNamespaceAttributeError(AttributeError):
    """Build a close-name hint only when the exception is rendered.

    ``hasattr`` and ``getattr(obj, name, default)`` intentionally discard an
    ``AttributeError`` without rendering it.  Keeping the expensive difflib
    work behind ``__str__`` preserves that fast probe path while an explicit
    traceback or ``str(exc)`` still receives the useful hint.
    / ``hasattr`` と既定値付き ``getattr`` では近い名前の計算をしない。
    """

    def __init__(self, name, namespace):
        super().__init__("fullseye.%s has no attribute %r" % (namespace, name))
        self._namespace_name = name
        self._namespace_kind = namespace
        self._rendered = None

    def __str__(self):
        if self._rendered is None:
            try:
                self._rendered = "fullseye.%s: %s" % (
                    self._namespace_kind,
                    _namespace_attr_hint(self._namespace_name, self._namespace_kind),
                )
            except Exception:                              # noqa: BLE001
                self._rendered = "fullseye.%s: %r" % (self._namespace_kind, self._namespace_name)
            self.args = (self._rendered,)
        return self._rendered

    def __reduce__(self):
        # pickle・copy は素の AttributeError(文は描いた後の物)として渡す。
        # concurrent.futures や multiprocessing の子から親へ誤りを返せるように。
        return (AttributeError, (str(self),))


def _lazy_namespace_attribute_error(name, namespace):
    """Return the cheap missing-attribute exception for a namespace probe."""
    return _LazyNamespaceAttributeError(name, namespace)


_NAMESPACE_HINT_NAMES = None


def _namespace_hint_names():
    """Index live attribute names for both namespaces / 両方の名前空間で実際に引ける名前を索引化する。"""
    global _NAMESPACE_HINT_NAMES
    if _NAMESPACE_HINT_NAMES is None or _NAMESPACE_HINT_NAMES[0] != len(REGISTRY):
        registry = {name for op in REGISTRY for name in (op.name, op.halcon) if name and not name.startswith("_")}
        registry.update(name for name in _opnames.REGISTRY_ALIASES if find_op(name) is not None)
        tables = ledger._tables()
        entries = {mod.__name__: table for mod, table in tables}
        typed = {name for table in entries.values() for name, row in table.items()
                 if not name.startswith("_") and callable(row.get("func"))}
        typed.update(alias for alias, (module, key) in _opnames.LEDGER_ALIASES.items()
                     if callable(entries.get(module, {}).get(key, {}).get("func")))
        _NAMESPACE_HINT_NAMES = (len(REGISTRY), registry, typed, tuple(sorted(registry | typed)))
    return _NAMESPACE_HINT_NAMES[1:]


def _namespace_attr_hint(name, namespace):
    """Explain a missing namespace attribute and show callable names / 呼べる名前で候補を案内する。"""
    import api as _api

    registry, typed, pool = _namespace_hint_names()
    if namespace == "op":
        if name in typed:
            return f"{name!r} is a typed-ledger operator: use fullseye.ledger.{name}(<inputs>)"
        backend = _api._explain_unregistered(name)
        if backend:
            return backend
        primary, other = registry, "ledger"
    else:
        if _api.find_op(name) is not None:
            return f"{name!r} is a 2-D registry operator: use fullseye.op.{name}(image)"
        primary, other = typed, "op"
    near = _api.near_op_names(name, candidates=pool)
    here = [f"fullseye.{namespace}.{candidate}({'image' if namespace == 'op' else '<inputs>'})"
            for candidate in near if candidate in primary]
    elsewhere = [f"fullseye.{other}.{candidate}({'image' if other == 'op' else '<inputs>'})"
                 for candidate in near if candidate not in primary]
    hint = f"{name!r} has no callable here"
    if here:
        hint += " — did you mean " + ", ".join(here) + "?"
    if elsewhere:
        hint += (" Try " if here else " — try ") + ", ".join(elsewhere) + "."
    if not near:
        hint += "."
    return hint + f" Search with fullseye.op_find({name!r})."


def _op_attr_hint(name):
    """案内の 1 文。``fullseye.<op名>`` の属性アクセスが素の AttributeError で終わらないようにする。

    ★2026-11-11(外部監査 v1.0.0): ``fullseye.access_channel`` が案内なしの AttributeError だった。op は
    facade の属性ではなく ``fullseye.apply(img, <op>)`` / ``fullseye.op.<op>`` で呼ぶ。backend(extra)が
    足りない op は、``apply`` と同じ文(``api._explain_unregistered``)で不足を言う。
    例外は AttributeError のまま(``hasattr`` は False を保ち、契約を変えない)。調べて失敗しても元の文面に戻す。
    """
    if name.startswith("_"):
        return None
    try:
        import api as _api
        if find_op(name) is not None:
            return ("%r is a 2-D operator, not a facade attribute: call fullseye.apply(img, %r) "
                    "or fullseye.op.%s(img)" % (name, name, name))
        hint = _api._explain_unregistered(name)
        if hint is not None:
            return hint
        row = _api._shipped_index().get(name) or {}
        if row.get("tier") == "ledger":
            return "%r is a typed-ledger operator. %s" % (name, _api._ledger_run_help(name))
        near = _api.near_op_names(name)
        if near:
            return "did you mean %s?" % ", ".join(repr(x) for x in near)
    except Exception:                                  # noqa: BLE001 - 案内の失敗で本来のエラーを隠さない
        return None
    return None


def __dir__():
    return sorted(set(globals()) | {"JSON_SORTS", "signal_input"})


def __getattr__(name):
    """Module-level hook: only reached when ``name`` is NOT a real attribute."""
    if name == "JSON_SORTS":
        from _data_kind import _warn_legacy        # here, not at the top: nothing may be imported before the MCP check of the package
        _warn_legacy(name, "JSON_DATA_KINDS")
        return JSON_DATA_KINDS
    if name == "signal_input":                     # loaded on first use, so that `import fullseye` stays as fast / 初めて使う時に読む
        from importlib import import_module
        return import_module("fullseye.signal_input")
    hint = _NAME_HINTS.get(name)
    if hint is not None:
        real, what = hint
        raise AttributeError(
            "module 'fullseye' has no attribute '%s'; did you mean '%s'? (%s)" % (name, real, what))
    # Close-name hints belong to the explicit ``op``/``ledger`` namespaces.
    # The facade deliberately keeps unrelated typos as the ordinary Python
    # AttributeError so ``hasattr`` and callers relying on that contract stay
    # predictable. / 近い名前の案内は明示的な名前空間だけで行う。
    hint = _op_attr_hint(name)
    if hint:
        raise AttributeError("module 'fullseye' has no attribute '%s'; %s" % (name, hint))
    raise AttributeError("module 'fullseye' has no attribute '%s'" % name)


from fullseye._name_upgrades import install_facade as _install_name_upgrades  # noqa: E402
from ops import _bind_permanent_aliases  # noqa: E402

_bind_permanent_aliases()
_install_name_upgrades(globals())
del _bind_permanent_aliases, _install_name_upgrades


# ★2026-09-20(GenSpark 第 50 報 N175 / N176): `import fullseye; fullseye.os` が通っていた —— import に使った
#   道具(os / sys / warnings と __future__ の annotations)は facade の名前ではない。tab 補完と dir() を汚さない。
del os, sys, warnings, annotations
