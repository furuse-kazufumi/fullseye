# Fullseye のファイル形式棚卸し

この表は `tools/audit_file_formats.py` が実装モジュール、`docs/OP_INDEX.json`、テストを静的走査して生成する。
拡張子や関数を手で数えた表ではない。`—` は、ソース上で対応する公開関数または検証を確認できなかったことを示す。

| 形式 | 拡張子 | 読む関数 | 書く関数 | 公開 op | 依存 | テスト | 独立の読み手で検証 |
|---|---|---|---|---|---|---|---|
| Zemax glass catalog | `.agf` | `materials.read_glass_catalog_agf` | — | `read_glass_catalog_agf` | stdlib / core | `tests/test_infrared_lens_without_visible_index_2026_12_27.py`<br>`tests/test_lensfile.py`<br>+2 | — |
| XYZ text | `.asc` | `cloudio.cloud_read`<br>`mesh.read_points` | `mesh.write_points` | `cloud_read` | stdlib / core | `tests/test_abi_apply.py`<br>`tests/test_abi_wheel.py`<br>+38 | — |
| AVI video | `.avi` | — | `fullseye_view_video_work.write_moving`<br>`video.write_video` | — | optional: PIL, imageio | `tests/test_gen_visionlab_video.py`<br>`tests/test_gif_frame_time_2026_12_27.py`<br>+5 | — |
| BMP | `.bmp` | `raster.read_raster` | `fullseye_view_widget.save_picture` | — | optional: PIL, cv2, imageio, tifffile | `tests/test_iqatid.py`<br>`tests/test_raster.py`<br>+5 | — |
| CSV | `.csv` | `bop.read_bop_results_csv`<br>`cutting.cut_force_csv_load`<br>`fileio.table_read_csv`<br>`grind.ae_read_csv` | `bop.write_bop_results_csv`<br>`fileio.table_write_csv` | `ae_read_csv`<br>`cut_force_csv_load`<br>`table_read_csv`<br>`table_write_csv` | stdlib / core | `tests/test_audit_extra_2026_11_04.py`<br>`tests/test_audit_file_formats.py`<br>+37 | `csv`<br>`pandas` |
| DICOM | `.dcm` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_execution_record.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+9 | — |
| DICOM | `.dicom` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_fileio_fi5_2026_12_05.py`<br>`tests/test_public_api.py`<br>+8 | — |
| ASTM E57 | `.e57` | `cloudio.cloud_read`<br>`fileio.e57_read` | `fileio.e57_write` | `cloud_read`<br>`e57_read`<br>`e57_write` | optional: pye57 | `tests/test_audit_file_formats.py`<br>`tests/test_cloud.py`<br>+4 | `pye57` |
| FITS | `.fits` | `fileio.astro_fits_read` | `fileio.astro_fits_write` | `astro_fits_read`<br>`astro_fits_write` | stdlib / core | `tests/test_fileio_scientific.py`<br>`tests/test_fixbh5_2026_12_10.py`<br>+2 | `astropy` |
| GIF | `.gif` | — | `examplefig.save_gif`<br>`fullseye_view_video_work.write_moving`<br>`fullseye_view_widget.save_picture`<br>`projmap.save_gif`<br>+1 | `video_write_gif` | optional: PIL, fullseye, mujoco, tifffile | `tests/test_article_media_tool_2026_11_11.py`<br>`tests/test_docs_index_reachable.py`<br>+27 | — |
| glTF | `.gltf` | `meshio_opt.read_gltf`<br>`meshio_opt.read_gltf_merged` | — | — | stdlib / core | `tests/test_fileio_fi3_2026_12_05.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+4 | — |
| Radiance HDR | `.hdr` | `volio.read_volume` | `specops.write_envi`<br>`volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_caps_before_conversion_2026_11_24.py`<br>`tests/test_envi_wavelength_units_2026_12_27.py`<br>+15 | — |
| IMG | `.img` | `volio.read_volume` | `specops.write_envi`<br>`volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_envi_wavelength_units_2026_12_27.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+13 | — |
| JPEG | `.jpeg` | `raster.read_raster` | `fullseye_view_widget.save_picture` | — | optional: PIL, cv2, imageio, tifffile | `tests/test_docs_index_reachable.py`<br>`tests/test_imgforensics.py`<br>+6 | — |
| JPEG | `.jpg` | `raster.read_raster` | `fullseye_view_widget.save_picture` | — | optional: PIL, cv2, imageio, tifffile | `tests/test_ask_ux_2026_12_02.py`<br>`tests/test_docs_index_reachable.py`<br>+29 | — |
| JSON | `.json` | `backends_auto.load_specs`<br>`defs_io.read_json`<br>`engine.load_pipeline`<br>`fullseye.c_api_bridge.pipeline_load_json`<br>+2 | `defs_io.write_json_atomic`<br>`fullseye.jsonio.save_json`<br>`fullseye.parambundle.save_params`<br>`studio_params_model.write_bundle_atomic` | — | optional: cv2, fullseye, skimage, yaml | `tests/test_accel_bridge.py`<br>`tests/test_accel_label.py`<br>+294 | — |
| LAS | `.las` | `cloudio.cloud_read`<br>`meshio_opt.read_las` | — | `cloud_read` | stdlib / core | `tests/test_accel_label.py`<br>`tests/test_backends.py`<br>+25 | — |
| LAZ | `.laz` | `cloudio.cloud_read` | — | `cloud_read` | stdlib / core | `tests/test_cloud.py`<br>`tests/test_meshio_opt.py`<br>+1 | — |
| M4V | `.m4v` | — | `video.write_video` | — | optional: PIL, imageio | `tests/test_gen_visionlab_video.py`<br>`tests/test_gif_frame_time_2026_12_27.py`<br>+4 | — |
| MetaImage | `.mha` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_fileio_fi5_2026_12_05.py`<br>`tests/test_public_api.py`<br>+8 | — |
| MetaImage | `.mhd` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_fileio_fi5_2026_12_05.py`<br>`tests/test_public_api.py`<br>+8 | — |
| Matroska video | `.mkv` | — | `video.write_video` | — | optional: PIL, imageio | `tests/test_gen_visionlab_video.py`<br>`tests/test_gif_frame_time_2026_12_27.py`<br>+5 | — |
| MODEL | `.model` | `printpath.read_3mf` | — | `read_3mf` | stdlib / core | `tests/test_fixbh11_2026_12_10.py`<br>`tests/test_ledger_probe_fresh_cwd.py`<br>+26 | — |
| MOV | `.mov` | — | `video.write_video` | — | optional: PIL, imageio | `tests/test_anomaly_patch.py`<br>`tests/test_astrostack_median.py`<br>+34 | — |
| MP4 | `.mp4` | — | `fullseye_view_video_work.write_moving`<br>`video.write_video` | — | optional: PIL, imageio | `tests/test_docs_index_reachable.py`<br>`tests/test_examplefig_gif.py`<br>+14 | — |
| MRC | `.mrc` | `fileio.em_mrc_read` | `fileio.em_mrc_write` | `em_mrc_read`<br>`em_mrc_write` | stdlib / core | `tests/test_fileio_scientific.py`<br>`tests/test_mrc_start_and_angles_2026_12_27.py`<br>+1 | `mrcfile` |
| NHDR | `.nhdr` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_fileio_fi5_2026_12_05.py`<br>`tests/test_public_api.py`<br>+8 | — |
| NIfTI | `.nii` | `fileio.nifti_read`<br>`volio.read_volume` | `fileio.nifti_write`<br>`volio.write_volume` | `nifti_read`<br>`nifti_write` | optional: SimpleITK, tifffile | `tests/test_fileio_fi3_2026_12_05.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+12 | `nibabel` |
| NIfTI | `.nii.gz` | `fileio.nifti_read`<br>`volio.read_volume` | `fileio.nifti_write`<br>`volio.write_volume` | `nifti_read`<br>`nifti_write` | optional: SimpleITK, tifffile | `tests/test_fileio_fi3_2026_12_05.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+12 | `nibabel` |
| NumPy array | `.npy` | `cloudio.cloud_read`<br>`fullseye.mcp.opworker.decode_tree`<br>`fullseye_view_source.read_picture`<br>`mesh.read_points`<br>+2 | `fullseye_view_video_work.write_moving`<br>`fullseye_view_widget.save_picture`<br>`mesh.write_points`<br>`studio_display.save_outputs`<br>+1 | `cloud_read`<br>`read_events` | optional: PIL, SimpleITK, tifffile | `tests/test_capabilities.py`<br>`tests/test_cli_tools_cl1_2026_12_06.py`<br>+68 | — |
| NumPy archive | `.npz` | `cloudio.cloud_read`<br>`mesh.read_points`<br>`motionio.read_events`<br>`volio.read_volume` | `carlabridge.carla_scene_save`<br>`cloudio.cloud_write`<br>`mesh.write_points`<br>`volio.write_volume` | `carla_scene_save`<br>`cloud_read`<br>`cloud_write`<br>`read_events` | optional: SimpleITK, tifffile | `tests/test_carlabridge.py`<br>`tests/test_cloud.py`<br>+31 | — |
| NRRD | `.nrrd` | `fileio.nrrd_read`<br>`volio.read_volume` | `fileio.nrrd_write`<br>`volio.write_volume` | `nrrd_read`<br>`nrrd_write` | optional: SimpleITK, tifffile | `tests/test_audit_extra_2026_11_04.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+11 | `nrrd` |
| Wavefront OBJ | `.obj` | `driveworld.read_obj_colored`<br>`fileio.mesh_read_obj`<br>`mesh.read_mesh`<br>`mesh.read_points` | `fileio.mesh_write_obj`<br>`mesh.write_mesh` | `mesh_read_obj`<br>`mesh_write_obj` | stdlib / core | `tests/test_abi_apply.py`<br>`tests/test_audit_0_7_1_fixes_2026_10_21.py`<br>+41 | `trimesh` |
| Geomview OFF | `.off` | `fileio.mesh_read_off`<br>`mesh.read_mesh`<br>`mesh.read_points` | `fileio.mesh_write_off`<br>`mesh.write_mesh` | `mesh_read_off`<br>`mesh_write_off` | stdlib / core | `tests/test_audit_file_formats.py`<br>`tests/test_cloud.py`<br>+17 | `trimesh` |
| OME-TIFF | `.ome.tif` | `fileio.ome_tiff_read` | `fileio.ome_tiff_write` | `ome_tiff_read`<br>`ome_tiff_write` | optional: tifffile | `tests/test_fileio_scientific.py`<br>`tests/test_redteam_io_2026_11_05.py`<br>+1 | — |
| OME-TIFF | `.ome.tiff` | `fileio.ome_tiff_read` | `fileio.ome_tiff_write` | `ome_tiff_read`<br>`ome_tiff_write` | optional: tifffile | `tests/test_fileio_scientific.py`<br>`tests/test_redteam_io_2026_11_05.py`<br>+1 | — |
| PART | `.part` | — | `fullseye_view_video_work.write_moving` | — | optional: PIL | `tests/test_c_api_natural_sdk.py`<br>`tests/test_ci_local_tool_2026_11_10.py`<br>+33 | — |
| PBM | `.pbm` | — | `imgio.save` | — | optional: PIL, cv2 | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+186 | — |
| PCL PCD | `.pcd` | `cloudio.cloud_read`<br>`mesh.read_points`<br>`meshio_opt.read_pcd` | `cloudio.cloud_write` | `cloud_read`<br>`cloud_write` | optional: pypcd4 | `tests/test_cloud.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+8 | — |
| PFM | `.pfm` | `fullseye_view_source.read_picture`<br>`raster.read_depth`<br>`raster.read_pfm`<br>`raster.read_raster` | `imgio.save`<br>`raster.write_pfm` | — | optional: PIL, cv2, imageio, tifffile | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+188 | — |
| PGM | `.pgm` | — | `imgio.save` | — | optional: PIL, cv2 | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+186 | — |
| Stanford PLY | `.ply` | `bop.read_bop_model`<br>`cloudio.cloud_read`<br>`fileio.mesh_read_ply`<br>`gsplatnp.gs_read_file`<br>+3 | `cloudio.cloud_write`<br>`fileio.mesh_write_ply`<br>`gsplat_train_native.save_gaussians_ply`<br>`gssel.gs_write`<br>+3 | `cloud_read`<br>`cloud_write`<br>`gs_read`<br>`gs_read_file`<br>+3 | 必須: PIL, gsplat, torch<br>optional: numpy | `tests/test_audit_file_formats.py`<br>`tests/test_bop_official_golden_2026_11_23.py`<br>+27 | `plyfile`<br>`trimesh` |
| PNG | `.png` | `raster.read_depth`<br>`raster.read_raster` | `fullseye_view_widget.save_picture`<br>`imgio.save`<br>`studio_display.save_outputs` | — | optional: PIL, cv2, imageio, tifffile | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+234 | — |
| PPM | `.ppm` | — | `imgio.save` | — | optional: PIL, cv2 | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+186 | — |
| XYZ text | `.pts` | `cloudio.cloud_read`<br>`mesh.read_points` | `mesh.write_points` | `cloud_read` | stdlib / core | `tests/test_cloud.py`<br>`tests/test_fileio_fi3_2026_12_05.py`<br>+8 | — |
| PY | `.py` | — | `studio_pymode.atomic_write_text` | — | 必須: PySide6 | `tests/test_abi_apply.py`<br>`tests/test_abi_conformance.py`<br>+513 | — |
| RAW raster | `.raw` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_article_media_tool_2026_11_11.py`<br>`tests/test_fileio_fi5_2026_12_05.py`<br>+23 | — |
| 3D Gaussian splat | `.splat` | `gsplatnp.gs_read_file`<br>`gssel.gs_read` | `gssel.gs_write` | `gs_read`<br>`gs_read_file`<br>`gs_write` | stdlib / core | `tests/test_fixbh9_contours_round2_2026_12_10.py`<br>`tests/test_gssel.py`<br>+5 | — |
| STL | `.stl` | `fileio.mesh_read_stl`<br>`mesh.read_mesh`<br>`mesh.read_points` | `fileio.mesh_write_stl`<br>`mesh.write_mesh` | `mesh_read_stl`<br>`mesh_write_stl` | stdlib / core | `tests/test_audit_file_formats.py`<br>`tests/test_cloud.py`<br>+13 | `stl`<br>`trimesh` |
| TIFF | `.tif` | `bop.read_bop_scene_image`<br>`raster.read_depth`<br>`raster.read_raster`<br>`volio.read_volume` | `fullseye_view_video_work.write_moving`<br>`fullseye_view_widget.save_picture`<br>`imgio.save`<br>`volio.write_volume` | — | optional: PIL, SimpleITK, cv2, imageio, tifffile | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+193 | — |
| TIFF | `.tiff` | `fileio.ome_tiff_read`<br>`raster.read_depth`<br>`raster.read_raster`<br>`volio.read_volume` | `fileio.ome_tiff_write`<br>`fullseye_view_video_work.write_moving`<br>`fullseye_view_widget.save_picture`<br>`imgio.save`<br>+1 | `ome_tiff_read`<br>`ome_tiff_write` | optional: PIL, SimpleITK, cv2, imageio, tifffile | `tests/test_acquire.py`<br>`tests/test_acquire_contract.py`<br>+192 | — |
| TMP | `.tmp` | — | `defs_io.atomic_write`<br>`studio_display.save_outputs` | — | stdlib / core | `tests/test_ci_local_tool_2026_11_10.py`<br>`tests/test_fileio_fi3_2026_12_05.py`<br>+8 | — |
| TOML | `.toml` | `studio_params_model.read_bundle` | — | — | stdlib / core | `tests/test_c_api_sdk_static.py`<br>`tests/test_ci_local_tool_2026_11_10.py`<br>+53 | — |
| Text/XYZ | `.txt` | `cloudio.cloud_read`<br>`mesh.read_points` | `mesh.write_points` | `cloud_read` | stdlib / core | `tests/test_acquire_contract.py`<br>`tests/test_anim3d_i18n_builders_2026_10_25.py`<br>+74 | — |
| VOL | `.vol` | `volio.read_volume` | `volio.write_volume` | — | optional: SimpleITK, tifffile | `tests/test_caps_before_conversion_2026_11_24.py`<br>`tests/test_click_select_angle_2026_12_27.py`<br>+50 | — |
| WAV | `.wav` | `dsp.read_wav` | `dsp.write_wav` | `read_wav`<br>`write_wav` | stdlib / core | `tests/test_chain_type_contracts.py`<br>`tests/test_docstring_audit_wave1_2026_10_22.py`<br>+27 | — |
| WebM video | `.webm` | — | `video.write_video` | — | optional: PIL, imageio | `tests/test_gen_visionlab_video.py`<br>`tests/test_gif_frame_time_2026_12_27.py`<br>+4 | — |
| WEBP | `.webp` | — | `fullseye_view_video_work.write_moving`<br>`fullseye_view_widget.save_picture` | — | optional: PIL, tifffile | `tests/test_docs_index_reachable.py`<br>`tests/test_no_stray_root_images_2026_11_01.py`<br>+2 | — |
| Excel workbook | `.xlsx` | — | `fullseye.xlsxio.save_xlsx_report` | — | optional: openpyxl | `tests/test_cli_tools_cl1_2026_12_06.py`<br>`tests/test_fileio_fi3_2026_12_05.py`<br>+6 | — |
| XML | `.xml` | `safe_xml.safe_xml_parse`<br>`safe_xml.safe_xml_parse_zip_member`<br>`studio_params_model.read_bundle` | `studio_params_model.write_bundle_atomic` | — | optional: yaml | `tests/test_anatomical_hand.py`<br>`tests/test_ci_folded_run_no_comment_2026_11_03.py`<br>+21 | — |
| XYZ point cloud | `.xyz` | `cloudio.cloud_read`<br>`fileio.points_read_xyz`<br>`mesh.read_points` | `fileio.points_write_xyz`<br>`mesh.write_points` | `cloud_read`<br>`points_read_xyz`<br>`points_write_xyz` | stdlib / core | `tests/test_anim3d_raster_gate_2026_10_26.py`<br>`tests/test_audit_file_formats.py`<br>+19 | — |
| YAML | `.yaml` | `studio_params_model.read_bundle` | `studio_params_model.write_bundle_atomic` | — | optional: yaml | `tests/test_ci_folded_run_no_comment_2026_11_03.py`<br>`tests/test_fixbh4_studio_2026_12_10.py`<br>+9 | — |
| YML | `.yml` | `studio_params_model.read_bundle` | `studio_params_model.write_bundle_atomic` | — | optional: yaml | `tests/test_abi_wheel.py`<br>`tests/test_c_api_ci_workflow_2026_11_30.py`<br>+26 | — |

## 集計

形式（拡張子） **63**、読みあり **48**、書きあり **57**、読み書き対 **42**、公開 op あり **28**、テストあり **63**、独立の読み手による検証あり **11**。

集計値も上表から生成しており、文書内に別の手書き件数は持たない。
