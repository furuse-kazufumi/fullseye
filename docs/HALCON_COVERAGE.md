# HALCON operator coverage (measured vs the real reference)

Source: `https://www.mvtec.com/doc/halcon/2605/en/` (version 2605).
Ground truth: **2313 operators across 30 top-level chapters** (218 TOC pages), mined by `halcon_scrape.py`.

**imgevolve maps to 1017 / 2313 HALCON operators (44.0%)**: 388 through `Op.halcon` on the evolvable registry ops, 595 through perception facades (`fullseye/data/halcon_facade_map.json`, not registry ops) and 34 through typed-ledger ops (`opassist.ledger_halcon_map()`, not registry ops) (each name counted once, in that order; the registry has 949 ops).

One imgevolve op claims one nearest HALCON operator, so coverage counts
distinct real operators with an analogue. This number is grounded in the
scraped reference, not memory; it grows with each new `Op.halcon`, facade
entry or ledger mapping that names a real operator.

**17 more HALCON names are partial analogues and are not counted** (the function carries the name but does only part of the operator's job; listed below).

## Partial analogues (named, not counted as covered)

| HALCON operator | Fullseye function | what it does | what it does not do |
|---|---|---|---|
| apply_bead_inspection_model | `final_genuine.apply_bead_inspection_model` | reads the bead across the path at every pixel: 'missing', 'offset' (the path point lies outside the bead), and 'narrow' / 'wide' with width_tol; the verdict is 'unsure' where bead and ground cannot be told apart | no overflow class; the width is not judged next to sharp corners; a bead off centre by less than half its width is not reported |
| apply_texture_inspection_model | `final_genuine.apply_texture_inspection_model` | Mahalanobis distance of the two local features, thresholded into a defect mask | no multi-scale texture features; defects outside mean/variance changes are not modelled |
| binocular_calibration | `caltab.binocular_calibration` | Zhang calibration of the left and right camera, each on its own | no joint estimation of the relative pose between the two cameras |
| calibrate_sheet_of_light | `final_genuine.calibrate_sheet_of_light` | one linear pixel-to-height scale fitted to known step heights | no geometric calibration of the light plane, camera and movement axis |
| camera_calibration | `calib.camera_calibration` | Zhang closed-form intrinsics K (fx, fy, cx, cy, skew) from >= 3 views of a planar target, fail-closed | no lens distortion and no joint non-linear refinement of K, distortion and extrinsics |
| create_bead_inspection_model | `final_genuine.create_bead_inspection_model` | stores the reference centre path, the nominal width and a tolerance | no bead appearance model |
| create_local_deformable_model | `shapematch.create_local_deformable_model` | keeps the template and a rigid shape model of it (create_shape_model) | no deformation model (control grid / deformation parameters) is built |
| create_ocv_proj | `final_genuine.create_ocv_proj` | per-pixel mean and standard-deviation template of the training images | no character segmentation or projection model (HALCON OCV) |
| create_shape_model_3d | `matching3d.create_shape_model_3d` | stores the 3-D points, the camera parameters and the number of views | no views are precomputed: no view sphere, no 2-D shape models per view |
| create_texture_inspection_model | `final_genuine.create_texture_inspection_model` | mean and covariance of two local features (patch mean and variance) over good images | no multi-scale texture features and no training stage (HALCON's texture inspection model) |
| do_ocv_simple | `final_genuine.do_ocv_simple` | compares one cropped character with the training images (shape, ink, overlap, pieces, edge blur, contrast) and answers ok, defect or unsure | no character segmentation, no projection model, no choice of what to adapt |
| find_box_3d | `objmodel3d.find_box_3d` | one PCA-oriented bounding box of the whole point cloud | no box search in a scene: no segmentation, no side-length matching, no score |
| find_deformable_surface_model | `matching3d.find_deformable_surface_model` | rigid point-pair-feature (PPF) surface matching (calls ppf.surface_match) | no deformation: the model is matched as a rigid body |
| find_local_deformable_model | `shapematch.find_local_deformable_model` | rigid shape match, then a dense optical-flow field on the matched patch | no deformation model optimised jointly with the match (HALCON's local deformable matching) |
| find_planar_uncalib_deformable_model | `shapematch.find_planar_uncalib_deformable_model` | calls find_local_deformable_model (rigid shape match, then optical flow) | no planar perspective / deformation model is estimated |
| find_shape_model_3d | `matching3d.find_shape_model_3d` | projects the model for n_views rotations about one axis and keeps the best NCC position | no search over a view sphere, no full 6-DoF pose, no edge-based 3-D shape matching |
| measure_profile_sheet_of_light | `final_genuine.measure_profile_sheet_of_light` | per-column intensity-weighted centroid of the laser line, in pixel rows | no Steger / Gaussian-fit line centre, no light-plane geometry, no 3-D points |

## Per-chapter coverage (ranked by gap)

Rows are counted per chapter and HALCON lists 87 operators under more than one chapter, so the rows sum to 1082 covered / 2411 total while the headline counts each operator once (1017 / 2313). Same reference version (2605) for the table and the headline.

| chapter | covered | total | gap |
|---|---|---|---|
| Graphics | 14 | 174 | 160 |
| Tuple | 6 | 165 | 159 |
| System | 2 | 141 | 139 |
| Classification | 9 | 99 | 90 |
| OCR | 7 | 96 | 89 |
| Legacy | 26 | 110 | 84 |
| Deep Learning | 4 | 88 | 84 |
| Matching | 35 | 96 | 61 |
| File | 2 | 53 | 51 |
| 3D Matching | 11 | 59 | 48 |
| Inspection | 8 | 55 | 47 |
| Develop | 0 | 37 | 37 |
| Control | 0 | 34 | 34 |
| Calibration | 35 | 68 | 33 |
| 3D Reconstruction | 48 | 76 | 28 |
| Identification | 1 | 27 | 26 |
| 2D Metrology | 10 | 32 | 22 |
| Image Source | 3 | 25 | 22 |
| Image | 92 | 110 | 18 |
| Object | 1 | 16 | 15 |
| Tools | 94 | 108 | 14 |
| Transformations | 105 | 118 | 13 |
| Matrix | 46 | 57 | 11 |
| 3D Object Model | 40 | 51 | 11 |
| XLD | 88 | 97 | 9 |
| 1D Measuring | 11 | 20 | 9 |
| Filters | 188 | 196 | 8 |
| Segmentation | 49 | 53 | 4 |
| Morphology | 42 | 44 | 2 |
| Regions | 105 | 106 | 1 |

## Build targets — biggest gaps first (sample uncovered operators)

- **Graphics** (14/174): add_scene_3d_camera, add_scene_3d_instance, add_scene_3d_label, add_scene_3d_light, attach_background_to_window, attach_drawing_object_to_window, clear_drawing_object, clear_scene_3d, clear_window, close_window, convert_coordinates_image_to_window, convert_coordinates_window_to_image
- **Tuple** (6/165): clear_handle, copy_dict, create_dict, dict_to_json, get_dict_object, get_dict_param, get_dict_tuple, get_handle_object, get_handle_param, get_handle_tuple, handle_to_integer, integer_to_handle
- **System** (2/141): activate_compute_device, broadcast_condition, clear_barrier, clear_condition, clear_event, clear_message, clear_message_queue, clear_mutex, clear_serial, clear_serialized_item, close_io_channel, close_io_device
- **Classification** (9/99): add_class_train_data_gmm, add_class_train_data_knn, add_class_train_data_mlp, add_class_train_data_svm, add_sample_class_gmm, add_sample_class_knn, add_sample_class_mlp, add_sample_class_svm, add_sample_class_train_data, clear_class_gmm, clear_class_knn, clear_class_lut
- **OCR** (7/96): append_ocr_trainf, apply_deep_ocr, clear_lexicon, clear_ocr_class_cnn, clear_ocr_class_knn, clear_ocr_class_mlp, clear_ocr_class_svm, clear_text_model, clear_text_result, concat_ocr_trainf, create_deep_ocr, create_ocr_class_knn
- **Legacy** (26/110): approx_chain, approx_chain_simple, clear_component_model, clear_rectangle, clear_training_components, close_ocr, cluster_model_components, copy_metrology_object, create_component_model, create_ocr_class_box, create_text_model, create_trained_component_model
- **Deep Learning** (4/88): add_dl_pruning_batch, apply_dl_model, clear_dl_model, create_dl_layer_activation, create_dl_layer_affine_grid, create_dl_layer_anchors, create_dl_layer_batch_normalization, create_dl_layer_box_proposals, create_dl_layer_box_targets, create_dl_layer_class_id_conversion, create_dl_layer_concat, create_dl_layer_convolution
- **Matching** (35/96): apply_deep_counting_model, clear_deformable_model, clear_descriptor_model, clear_ncc_model, clear_shape_model, create_deep_counting_model, create_local_deformable_model, deserialize_deformable_model, deserialize_descriptor_model, deserialize_ncc_model, deserialize_shape_model, find_local_deformable_model
- **File** (2/53): close_file, copy_file, delete_file, deserialize_handle, deserialize_image, deserialize_object, deserialize_region, deserialize_tuple, deserialize_xld, file_exists, fnew_line, fread_bytes
- **3D Matching** (11/59): add_deformable_surface_model_reference_point, add_deformable_surface_model_sample, apply_deep_matching_3d, apply_dl_model, clear_deformable_surface_matching_result, clear_deformable_surface_model, clear_shape_model_3d, clear_surface_matching_result, clear_surface_model, create_deep_matching_3d, create_shape_model_3d, deserialize_deformable_surface_model
- **Inspection** (8/55): add_texture_inspection_model_image, apply_bead_inspection_model, apply_texture_inspection_model, clear_bead_inspection_model, clear_structured_light_model, clear_texture_inspection_model, clear_texture_inspection_result, clear_train_data_variation_model, clear_variation_model, close_ocv, create_bead_inspection_model, create_ocv_proj
- **Develop** (0/37): dev_clear_obj, dev_clear_window, dev_close_inspect_ctrl, dev_close_tool, dev_close_window, dev_disp_text, dev_display, dev_error_var, dev_get_exception_data, dev_get_preferences, dev_get_system, dev_get_window

## Version awareness (HALCON's op set changes between releases)
Operator counts per scraped release: v12=2147, v13=2176, v2311=2381, v2411=2387, v2505=2411, v2605=2313 (union 2466). Coverage above is vs the primary scrape; the classification below is honest about which claimed `Op.halcon` names are stable vs release-specific.

- **979** claimed names exist in **all** scraped releases (stable).
- **55 version-drift** (real, but only some releases): `adapt_shape_model_high_noise` (in 2311/2411/2505/2605); `add_image_border` (in 2311/2411/2505/2605); `apply_texture_inspection_model` (in 13/2311/2411/2505/2605); `area_intersection_rectangle2` (in 2311/2411/2505/2605); `bilateral_filter` (in 13/2311/2411/2505/2605); `convol_channels` (in 2605); `create_generic_shape_model` (in 2311/2411/2505/2605); `create_structured_light_model` (in 2311/2411/2505/2605); `create_texture_inspection_model` (in 13/2311/2411/2505/2605); `crop_rectangle2` (in 2311/2411/2505/2605); `decode_structured_light_pattern` (in 2311/2411/2505/2605); `distance_cc_min_points` (in 2311/2411/2505/2605); `distance_point_line` (in 2311/2411/2505/2605); `distance_point_pluecker_line` (in 2311/2411/2505/2605); `dual_quat_compose` (in 13/2311/2411/2505/2605); `dual_quat_conjugate` (in 13/2311/2411/2505/2605); `dual_quat_interpolate` (in 13/2311/2411/2505/2605); `dual_quat_normalize` (in 13/2311/2411/2505/2605); `dual_quat_to_hom_mat3d` (in 13/2311/2411/2505/2605); `dual_quat_to_pose` (in 13/2311/2411/2505/2605); `dual_quat_to_screw` (in 13/2311/2411/2505/2605); `dual_quat_trans_line_3d` (in 13/2311/2411/2505/2605); `dual_quat_trans_point_3d` (in 2311/2411/2505/2605); `edges_object_model_3d` (in 13/2311/2411/2505/2605); `equ_histo_image_rect` (in 2311/2411/2505/2605); `find_box_3d` (in 2311/2411/2505/2605); `find_generic_shape_model` (in 2311/2411/2505/2605); `find_ncc_models` (in 13/2311/2411/2505/2605); `find_surface_model_image` (in 13/2311/2411/2505/2605); `flush_buffer` (in 13/2311/2411/2505/2605); `fuse_object_model_3d` (in 2311/2411/2505/2605); `gen_canonical_variates_trans` (in 2605); `gen_image_warp_map` (in 2505/2605); `gen_savitzky_golay_filter` (in 2605); `gen_structured_light_pattern` (in 2311/2411/2505/2605); `guided_filter` (in 13/2311/2411/2505/2605); `height_width_ratio` (in 2311/2411/2505/2605); `height_width_ratio_xld` (in 2311/2411/2505/2605); `interleave_channels` (in 13/2311/2411/2505/2605); `intersection_region_contour_xld` (in 2411/2505/2605); `mean_image_shape` (in 2311/2411/2505/2605); `pluecker_line_to_point_direction` (in 2311/2411/2505/2605); `pluecker_line_to_points` (in 2311/2411/2505/2605); `point_direction_to_pluecker_line` (in 2311/2411/2505/2605); `point_pluecker_line_to_hom_mat3d` (in 2311/2411/2505/2605); `points_to_pluecker_line` (in 2311/2411/2505/2605); `pose_to_dual_quat` (in 13/2311/2411/2505/2605); `reconstruct_surface_structured_light` (in 2311/2411/2505/2605); `rectangularity_xld` (in 2311/2411/2505/2605); `refine_surface_model_pose_image` (in 13/2311/2411/2505/2605); `screw_to_dual_quat` (in 13/2311/2411/2505/2605); `segment_image_mser` (in 13/2311/2411/2505/2605); `test_region_points` (in 2411/2505/2605); `uncalibrated_photometric_stereo` (in 2311/2411/2505/2605); `watersheds_marker` (in 2311/2411/2505/2605)
- **0** claimed names exist in **no** scraped release — genuine bad names / library-specific / voxel-3D, not version drift.

## Honest reading
- HALCON's ~2313 operators include large non-algorithmic chapters (Graphics / Tuple / System / File / Develop / Control) an algorithm-design engine does not target; real algorithmic headroom is smaller than the raw gap.
- Many operators are parametric variants of one family (collapse to fewer).
- Coverage counts a *nearest analogue*, not signature-level parity; per-operator typed stubs (`data/halcon_stubs.json`, with real Python signatures from the `mvtec-halcon` binding when available) track what is named vs implemented.
