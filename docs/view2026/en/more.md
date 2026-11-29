---
title: "Extras: more PoCs — ViEW2026"
description: "This page also includes examples that are less polished than the exhibits on the main page. The figures for each exhibit come from its PoC run record."
lang: en
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

[日本語](../more.md) · **English** · [简体中文](../zh/more.md) · [繁體中文](../tw/more.md) · [한국어](../ko/more.md) · [Deutsch](../de/more.md) · [हिन्दी](../hi/more.md) · [Français](../fr/more.md)

</div>

# Extras: more PoCs

This page also includes examples that are less polished than the exhibits on the main page. The figures for each exhibit come from its PoC run record.

[Back to the main page](index.md)

<style>
.vlang { font-size: 14px; line-height: 2; }
.vg { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
.vg.vs { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
@media (min-width: 600px) { .vg { grid-template-columns: repeat(3, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
@media (min-width: 900px) { .vg { grid-template-columns: repeat(4, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(7, minmax(0, 1fr)); } }
.vg a, .vser a { display: block; position: relative; text-decoration: none; color: inherit; }
.vg img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 1 / 1; object-fit: cover; border-radius: 6px; background: #222; }
.vg picture { display: block; width: 100%; aspect-ratio: 1 / 1; overflow: hidden; border-radius: 6px; background: #fff; }
.vg picture img { height: 100%; aspect-ratio: auto; object-fit: contain; border-radius: 0; background: #fff; }
.vg b { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.6); color: #fff; font-size: 12px; padding: 1px 6px; border-radius: 9px; }
.vg span { display: block; font-size: 13px; line-height: 1.3; margin-top: 3px; }
.vg.vs span { font-size: 11px; }
.vser { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
@media (min-width: 600px) { .vser { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.vser img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 8px; background: #222; }
.vser strong { display: block; font-size: 14px; margin-top: 3px; line-height: 1.3; }
.vser span { display: block; font-size: 12px; line-height: 1.3; }
details.vall { margin: 6px 0; }
details.vall > summary { font-size: 15px; padding: 6px 0; cursor: pointer; }
.vl li { margin-bottom: 8px; }
li, p, code { overflow-wrap: anywhere; }
.vintro { display: flex; gap: 20px; align-items: flex-start; margin: 14px 0; }
.vintro img { flex: 0 0 300px; width: 300px; max-width: 100%; height: auto; border-radius: 6px; }
.vintro .vt p { margin: 0 0 8px; }
.vc { display: flex; gap: 16px; align-items: flex-start; margin: 18px 0; }
.vc > a:first-child { flex: 0 0 260px; position: relative; display: block; text-decoration: none; color: inherit; }
.vc > a img { display: block; width: 100%; max-width: 100%; height: auto; aspect-ratio: 1 / 1; object-fit: cover; border-radius: 6px; background: #222; }
.vc > a picture { display: block; width: 100%; aspect-ratio: 1 / 1; overflow: hidden; border-radius: 6px; background: #fff; }
.vc > a picture img { height: 100%; aspect-ratio: auto; object-fit: contain; border-radius: 0; background: #fff; }
.vc > a b { position: absolute; top: 6px; right: 6px; background: rgba(0,0,0,.6); color: #fff; font-size: 12px; padding: 1px 6px; border-radius: 9px; }
.vc > a .vtb { position: absolute; left: 6px; bottom: 6px; max-width: calc(100% - 12px); background: rgba(0,0,0,.66); color: #fff; font-size: 12px; font-style: normal; line-height: 1.4; padding: 1px 7px; border-radius: 9px; }
.vt { flex: 1 1 auto; min-width: 0; }
.vt .vh { font-size: 17px; font-weight: 600; line-height: 1.4; margin: 0 0 6px; }
.vt p { margin: 0 0 6px; }
.vt .vm { font-size: 14px; color: #57606a; }
.vt details { font-size: 14px; margin: 4px 0; }
.vt summary { cursor: pointer; }
.vc.vv { margin: 10px 0; }
.vc.vv > a:first-child { flex-basis: 96px; }
@media (max-width: 600px) {
  .vintro { flex-direction: column-reverse; gap: 8px; }
  .vintro img { flex: 0 0 auto; width: 100%; max-width: 240px; }
  .vc { flex-direction: column; gap: 8px; }
  .vc > a:first-child { flex: 0 0 auto; width: 240px; max-width: 100%; }
  .vc.vv { flex-direction: row; gap: 12px; }
  .vc.vv > a:first-child { width: 80px; flex: 0 0 80px; }
}
</style>
<style>
.vtoc { font-size: 14px; line-height: 1.8; margin: 8px 0 12px; }
.vmc details { border-top: 1px solid #d0d7de; padding-top: 4px; }
.vmc details > summary { font-weight: 600; }
.vyt span small { color: #57606a; }
</style>

<nav class="vtoc" aria-label="Contents"><a href="#vall-heading">See everything</a> · <a href="#viewers-more">Try it yourself (more)</a> · <a href="#exhibit-details">Details of the exhibits on the main page (full text)</a> · <a href="#capabilities">What it can do</a> · <a href="#more-exhibits">What you see, and the measured number</a></nav>

<section id="business-card-pictures" aria-labelledby="business-card-pictures-heading">
<h2 id="business-card-pictures-heading">Pictures on the card</h2>

Follow the pictures on the back of the card from here.

<div class="vg vs">
<a class="vcard-picture" href="#d-anatomical-hand"><img src="../../view2026/thumbs/anatomical_hand.jpg" alt="Hand skeleton assembled from real anatomy-derived meshes" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-plateau-venue-lod2"><img src="../../articles/assets/thumbs/itokawa_regolith_hero_720.jpg" alt="The venue buildings and asteroid Itokawa on one ruler: PLATEAU CityGML LOD2 as a mesh" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-poc-photoelasticity"><img src="../../view2026/thumbs/poc_photoelasticity.jpg" alt="Stress in a squeezed disc shows as fringes (photoelasticity, synthetic)" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-science-dino-three-views"><img src="../../view2026/thumbs/science_dino_three_views.jpg" alt="Three views of a Triceratops skeleton specimen" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-material-optical-library"><img src="../../view2026/thumbs/all/poc_material_optical_library.jpg" alt="A material optical-property library (86 materials, one table)" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-evis-stereo-depth"><img src="../../view2026/thumbs/evis_stereo_depth.jpg" alt="Stereo eyes measure the distance to a bean (simulator)" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-poc-3d-sensor-modalities"><img src="../../view2026/thumbs/poc_3d_sensor_modalities.jpg" alt="Simulating five 3-D sensing methods on one part: where each breaks, by material" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-flybrain-pointcloud"><img src="../../articles/assets/poc/poc_flybrain_pointcloud/02_rotation_first_frame_720.jpg" alt="The fly brain as 126k cell bodies" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-driving-school"><img src="../../articles/assets/poc/poc_driving_school/03_lidar_sweep_720.jpg" alt="Driving school" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-real-coin-metrology"><img src="../../articles/assets/science_watershed_foam_thumb.jpg" alt="Real coins" loading="lazy" width="200" height="200"></a>
</div>
</section>

<section aria-labelledby="vall-heading">
<h2 id="vall-heading">See everything</h2>

285 PoCs plus 2 robot demos. Tap a picture to open its figure or video.

<details class="vall" open><summary><b>Robot eyes (Fullseye does the perceiving)</b> (2)</summary>
<div class="vg vs">
<a href="../../articles/assets/media/evis_stereo_fullseye.mp4"><img src="../thumbs/all/evis_stereo_depth.jpg" alt="Humanoid stereo eyes" loading="lazy" width="200" height="200"><span id="a-evis-stereo-depth"></span><b>&#9654;</b><span>Humanoid stereo eyes</span></a>
<a href="../../articles/assets/media/evis_bean_track_fullseye.mp4"><img src="../thumbs/all/evis_bean_track.jpg" alt="Chopstick-cam tracking" loading="lazy" width="200" height="200"><span id="a-evis-bean-track"></span><b>&#9654;</b><span>Chopstick-cam tracking</span></a>
</div>
</details>

<details class="vall" open><summary><b>Industrial inspection</b> (50)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_barcode_1d/01_misread_split.png"><img src="../thumbs/all/poc_barcode_1d.jpg" alt="1-D barcode" loading="lazy" width="200" height="200"><span id="a-poc-barcode-1d"></span><span>1-D barcode</span></a>
<a href="../../articles/assets/poc/poc_battery_electrode_tortuosity/01_scene.png"><img src="../thumbs/all/poc_battery_electrode_tortuosity.jpg" alt="Electrode tortuosity" loading="lazy" width="200" height="200"><span id="a-poc-battery-electrode-tortuosity"></span><span>Electrode tortuosity</span></a>
<a href="../../articles/assets/poc/poc_bearing_diagnosis/01_envelope_vs_raw.png"><img src="../thumbs/all/poc_bearing_diagnosis.jpg" alt="Bearing diagnosis" loading="lazy" width="200" height="200"><span id="a-poc-bearing-diagnosis"></span><span>Bearing diagnosis</span></a>
<a href="../../articles/assets/poc/poc_bump_coplanarity/01_scene.png"><img src="../thumbs/all/poc_bump_coplanarity.jpg" alt="Bump coplanarity" loading="lazy" width="200" height="200"><span id="a-poc-bump-coplanarity"></span><span>Bump coplanarity</span></a>
<a href="../../articles/assets/poc/poc_crack_width/05_real_crack_rebin.png"><img src="../thumbs/all/poc_crack_width.jpg" alt="Crack width" loading="lazy" width="200" height="200"><span id="a-poc-crack-width"></span><span>Crack width</span></a>
<a href="../../articles/assets/poc/poc_fabric_defect/06_real_defects.png"><img src="../thumbs/all/poc_fabric_defect.jpg" alt="Fabric defects" loading="lazy" width="200" height="200"><span id="a-poc-fabric-defect"></span><span>Fabric defects</span></a>
<a href="../../articles/assets/poc/poc_leak_localization/01_scene.png"><img src="../thumbs/all/poc_leak_localization.jpg" alt="Leak by sound" loading="lazy" width="200" height="200"><span id="a-poc-leak-localization"></span><span>Leak by sound</span></a>
<a href="../../articles/assets/poc/poc_machine_condition_fusion/01_scene_machine.png"><img src="../thumbs/all/poc_machine_condition_fusion.jpg" alt="Machine health" loading="lazy" width="200" height="200"><span id="a-poc-machine-condition-fusion"></span><span>Machine health</span></a>
<a href="../../articles/assets/poc/poc_matrix_code_reading/01_symbol_and_errors.png"><img src="../thumbs/all/poc_matrix_code_reading.jpg" alt="Matrix code" loading="lazy" width="200" height="200"><span id="a-poc-matrix-code-reading"></span><span>Matrix code</span></a>
<a href="../../articles/assets/poc/poc_moire_screen/01_failure_split_plot.png"><img src="../thumbs/all/poc_moire_screen.jpg" alt="Display moiré" loading="lazy" width="200" height="200"><span id="a-poc-moire-screen"></span><span>Display moiré</span></a>
<a href="../../articles/assets/poc/poc_print_registration/01_plates.png"><img src="../thumbs/all/poc_print_registration.jpg" alt="Print registration" loading="lazy" width="200" height="200"><span id="a-poc-print-registration"></span><span>Print registration</span></a>
<a href="../../articles/assets/poc/poc_real_texture_invariance/01_textures.png"><img src="../thumbs/all/poc_real_texture_invariance.jpg" alt="Rotating textures" loading="lazy" width="200" height="200"><span id="a-poc-real-texture-invariance"></span><span>Rotating textures</span></a>
<a href="../../articles/assets/poc/poc_recycling_sorting/01_scene.png"><img src="../thumbs/all/poc_recycling_sorting.jpg" alt="Waste sorting" loading="lazy" width="200" height="200"><span id="a-poc-recycling-sorting"></span><span>Waste sorting</span></a>
<a href="../../articles/assets/poc/poc_solder_fillet_aoi/01_ring_lut.png"><img src="../thumbs/all/poc_solder_fillet_aoi.jpg" alt="Solder AOI" loading="lazy" width="200" height="200"><span id="a-poc-solder-fillet-aoi"></span><span>Solder AOI</span></a>
<a href="../../articles/assets/poc/poc_spc/01_spc_xbar_chart.png"><img src="../thumbs/all/poc_spc.jpg" alt="SPC" loading="lazy" width="200" height="200"><span id="a-poc-spc"></span><span>SPC</span></a>
<a href="../../articles/assets/poc/poc_mt_hidden_fault/01_mt_hidden_cloud.png"><img src="../thumbs/all/poc_mt_hidden_fault.jpg" alt="MT hidden fault" loading="lazy" width="200" height="200"><span id="a-poc-mt-hidden-fault"></span><span>MT hidden fault</span></a>
<a href="../../articles/assets/poc/poc_text_region_truth/01_text_region_scene.png"><img src="../thumbs/all/poc_text_region_truth.jpg" alt="Text regions" loading="lazy" width="200" height="200"><span id="a-poc-text-region-truth"></span><span>Text regions</span></a>
<a href="../../articles/assets/poc/poc_thermal_drift_metrology/01_separate_drifts.png"><img src="../thumbs/all/poc_thermal_drift_metrology.jpg" alt="Thermal drift" loading="lazy" width="200" height="200"><span id="a-poc-thermal-drift-metrology"></span><span>Thermal drift</span></a>
<a href="../../articles/assets/poc/poc_thermal_radiometry/01_floor.png"><img src="../thumbs/all/poc_thermal_radiometry.jpg" alt="Thermal radiometry" loading="lazy" width="200" height="200"><span id="a-poc-thermal-radiometry"></span><span>Thermal radiometry</span></a>
<a href="../../articles/assets/poc/poc_thermography_ndt/01_depth_table.png"><img src="../thumbs/all/poc_thermography_ndt.jpg" alt="Thermography NDT" loading="lazy" width="200" height="200"><span id="a-poc-thermography-ndt"></span><span>Thermography NDT</span></a>
<a href="../../articles/assets/poc/poc_veiling_glare/01_verdict.png"><img src="../thumbs/all/poc_veiling_glare.jpg" alt="Veiling glare" loading="lazy" width="200" height="200"><span id="a-poc-veiling-glare"></span><span>Veiling glare</span></a>
<a href="../../articles/assets/poc/poc_emva1288_sensor/01_raw_dark_flat_saturation.png"><img src="../thumbs/all/poc_emva1288_sensor.jpg" alt="EMVA 1288 sensor" loading="lazy" width="200" height="200"><span id="a-poc-emva1288-sensor"></span><span>EMVA 1288 sensor</span></a>
<a href="../../articles/assets/poc/poc_emva1288_in_camera_processing/01_datasheet_lies.png"><img src="../thumbs/all/poc_emva1288_in_camera_processing.jpg" alt="In-camera processing vs datasheets" loading="lazy" width="200" height="200"><span id="a-poc-emva1288-in-camera-processing"></span><span>In-camera processing vs datasheets</span></a>
<a href="../../articles/assets/poc/poc_web_roll_periodicity/01_scene_web.png"><img src="../thumbs/all/poc_web_roll_periodicity.jpg" alt="Roller defects" loading="lazy" width="200" height="200"><span id="a-poc-web-roll-periodicity"></span><span>Roller defects</span></a>
<a href="../../articles/assets/poc/poc_weld_bead_profile/05_real_laser_line.png"><img src="../thumbs/all/poc_weld_bead_profile.jpg" alt="Weld bead profile" loading="lazy" width="200" height="200"><span id="a-poc-weld-bead-profile"></span><span>Weld bead profile</span></a>
<a href="../../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png"><img src="../thumbs/all/poc_weld_bead_scan_angle.jpg" alt="Weld bead scan" loading="lazy" width="200" height="200"><span id="a-poc-weld-bead-scan-angle"></span><span>Weld bead scan</span></a>
<a href="../../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png"><img src="../thumbs/all/poc_weld_radiograph_porosity.jpg" alt="Weld porosity" loading="lazy" width="200" height="200"><span id="a-poc-weld-radiograph-porosity"></span><span>Weld porosity</span></a>
<a href="../../articles/assets/poc/poc_glyph_typo_detection/01_sign_before_after.png"><img src="../thumbs/all/poc_glyph_typo_detection.jpg" alt="Glyph typos" loading="lazy" width="200" height="200"><span id="a-poc-glyph-typo-detection"></span><span>Glyph typos</span></a>
<a href="../../articles/assets/poc/poc_print_layer_inspection/01_slice_stack.png"><img src="../thumbs/all/poc_print_layer_inspection.jpg" alt="Print layers" loading="lazy" width="200" height="200"><span id="a-poc-print-layer-inspection"></span><span>Print layers</span></a>
<a href="../../articles/assets/poc/poc_agv_fleet/01_agv_naive_vs_adg.mp4"><img src="../thumbs/all/poc_agv_fleet.jpg" alt="AGV fleet" loading="lazy" width="200" height="200"><span id="a-poc-agv-fleet"></span><b>&#9654;</b><span>AGV fleet</span></a>
<a href="../../articles/assets/poc/poc_am_thermal_to_ct/01_melt_pool_frames.mp4"><img src="../thumbs/all/poc_am_thermal_to_ct.jpg" alt="AM thermal to CT" loading="lazy" width="200" height="200"><span id="a-poc-am-thermal-to-ct"></span><b>&#9654;</b><span>AM thermal to CT</span></a>
<a href="../../articles/assets/poc/poc_symmetry_self_reference_inspection/01_self_reference_defect.png"><img src="../thumbs/all/poc_symmetry_self_reference_inspection.jpg" alt="Self-referenced 2-D symmetry inspection" loading="lazy" width="200" height="200"><span id="a-poc-symmetry-self-reference-inspection"></span><span>Self-referenced 2-D symmetry inspection</span></a>
<a href="../../articles/assets/poc/poc_si_wafer_pl_defect_visibility/01_pl_groove_vs_diffusion_length.png"><img src="../thumbs/all/poc_si_wafer_pl_defect_visibility.jpg" alt="PL groove vs diffusion length" loading="lazy" width="200" height="200"><span id="a-poc-si-wafer-pl-defect-visibility"></span><span>PL groove vs diffusion length</span></a>
<a href="../../articles/assets/poc/poc_dense_bubble_count/12_pair_merging.gif"><img src="../thumbs/all/poc_dense_bubble_count.jpg" alt="Counting dense bubbles (an interval when undecidable)" loading="lazy" width="200" height="200"><span id="a-poc-dense-bubble-count"></span><b>&#9654;</b><span>Counting dense bubbles (an interval when undecidable)</span></a>
<a href="../../articles/assets/poc/poc_grating_interferometry/12_real_three_images.png"><img src="../thumbs/all/poc_grating_interferometry.jpg" alt="Grating interferometry (fibres, cracks and pores in the dark field)" loading="lazy" width="200" height="200"><span id="a-poc-grating-interferometry"></span><span>Grating interferometry (fibres, cracks and pores in the dark field)</span></a>
<a href="../../articles/assets/poc/poc_dual_energy_xray/13_real_tray_xray.png"><img src="../thumbs/all/poc_dual_energy_xray.jpg" alt="Finding bone and glass in meat with two X-ray energies (dual-energy X-ray)" loading="lazy" width="200" height="200"><span id="a-poc-dual-energy-xray"></span><span>Finding bone and glass in meat with two X-ray energies (dual-energy X-ray)</span></a>
<a href="../../articles/assets/poc/poc_code_matching_breakdown/05_highlight_sweep.gif"><img src="../thumbs/all/poc_code_matching_breakdown.jpg" alt="Code matching under light and occlusion" loading="lazy" width="200" height="200"><span id="a-poc-code-matching-breakdown"></span><b>&#9654;</b><span>Code matching under light and occlusion</span></a>
<a href="../../articles/assets/poc/poc_patch_anomaly/01_anomaly_maps.png"><img src="../thumbs/all/poc_patch_anomaly.jpg" alt="Anomaly detection from good samples only (classical patch features: distribution versus memory)" loading="lazy" width="200" height="200"><span id="a-poc-patch-anomaly"></span><span>Anomaly detection from good samples only (classical patch features: distribution versus memory)</span></a>
<a href="../../articles/assets/poc/poc_braid_homotopy_classes/01_braid_classes_spacetime.gif"><img src="../thumbs/all/poc_braid_homotopy_classes.jpg" alt="Sorting multi-robot plans by how they braid" loading="lazy" width="200" height="200"><span id="a-poc-braid-homotopy-classes"></span><b>&#9654;</b><span>Sorting multi-robot plans by how they braid</span></a>
<a href="../../articles/assets/poc/poc_wavefront_aberration_limits/01_aberration_limits.png"><img src="../thumbs/all/poc_wavefront_aberration_limits.jpg" alt="Where the Maréchal approximation fails, by aberration shape" loading="lazy" width="200" height="200"><span id="a-poc-wavefront-aberration-limits"></span><span>Where the Maréchal approximation fails, by aberration shape</span></a>
<a href="../../articles/assets/poc/poc_mueller_dofp_observability/01_observability.png"><img src="../thumbs/all/poc_mueller_dofp_observability.jpg" alt="Seven Mueller dimensions a four-angle polarisation camera cannot see" loading="lazy" width="200" height="200"><span id="a-poc-mueller-dofp-observability"></span><span>Seven Mueller dimensions a four-angle polarisation camera cannot see</span></a>
<a href="../../articles/assets/poc/poc_slanted_edge_sfr_limits/01_sfr_limits.png"><img src="../thumbs/all/poc_slanted_edge_sfr_limits.jpg" alt="Slanted-edge SFR misreads MTF50 through gamma" loading="lazy" width="200" height="200"><span id="a-poc-slanted-edge-sfr-limits"></span><span>Slanted-edge SFR misreads MTF50 through gamma</span></a>
<a href="../../articles/assets/poc/poc_threshold_transfer_after_normalization/01_threshold_transfer.png"><img src="../thumbs/all/poc_threshold_transfer_after_normalization.jpg" alt="Raw grey-level thresholds need retuning across lighting, while k-sigma and P-tile transfer" loading="lazy" width="200" height="200"><span id="a-poc-threshold-transfer-after-normalization"></span><span>Raw grey-level thresholds need retuning across lighting, while k-sigma and P-tile transfer</span></a>
<a href="../../articles/assets/poc/poc_hdr_glossy_metal_inspection/02_results.png"><img src="../thumbs/all/poc_hdr_glossy_metal_inspection.jpg" alt="No Single Exposure Shows Both Scratches on Glossy Metal; HDR with a Measured Response Does" loading="lazy" width="200" height="200"><span id="a-poc-hdr-glossy-metal-inspection"></span><span>No Single Exposure Shows Both Scratches on Glossy Metal; HDR with a Measured Response Does</span></a>
<a href="../../articles/assets/poc/poc_symbol_package_1d/01_ean13_defocus.png"><img src="../thumbs/all/poc_symbol_package_1d.jpg" alt="A Barcode Still Read 90 % of the Time at This Blur Grades F for Print Quality" loading="lazy" width="200" height="200"><span id="a-poc-symbol-package-1d"></span><span>A Barcode Still Read 90 % of the Time at This Blur Grades F for Print Quality</span></a>
<a href="../../articles/assets/poc/poc_symbol_part_dpm/01_dpm_datamatrix.png"><img src="../thumbs/all/poc_symbol_part_dpm.jpg" alt="zxing-cpp Reads a Dot-Peen Data Matrix Only Once It Is Blurred" loading="lazy" width="200" height="200"><span id="a-poc-symbol-part-dpm"></span><span>zxing-cpp Reads a Dot-Peen Data Matrix Only Once It Is Blurred</span></a>
<a href="../../articles/assets/poc/poc_symbol_lot_ocr/01_lot_ocr_defocus.png"><img src="../thumbs/all/poc_symbol_lot_ocr.jpg" alt="Past the Blur It Was Trained On, Lot-Number OCR Misreads Instead of Rejecting" loading="lazy" width="200" height="200"><span id="a-poc-symbol-lot-ocr"></span><span>Past the Blur It Was Trained On, Lot-Number OCR Misreads Instead of Rejecting</span></a>
<a href="../../articles/assets/poc/poc_real_typewritten_ocr/01_reading.png"><img src="../thumbs/all/poc_real_typewritten_ocr.jpg" alt="Reading a 1943 typewritten report with classical OCR" loading="lazy" width="200" height="200"><span id="a-poc-real-typewritten-ocr"></span><span>Reading a 1943 typewritten report with classical OCR</span></a>
<a href="../../articles/assets/poc/poc_ct_casting_sparse_views/01_slices.png"><img src="../thumbs/all/poc_ct_casting_sparse_views.jpg" alt="CT of Casting Voids: The RMSE Winner Lost on Void Volume Measured by Deficit (32³ synthetic; binarised volume reverses it)" loading="lazy" width="200" height="200"><span id="a-poc-ct-casting-sparse-views"></span><span>CT of Casting Voids: The RMSE Winner Lost on Void Volume Measured by Deficit (32³ synthetic; binarised volume reverses it)</span></a>
<a href="../../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><img src="../thumbs/all/poc_surface_defect_classifiers.jpg" alt="Sorting Metal Surface Defects with Trained Classifiers: Scratches Along the Grinding Lay Are Missed 3 Times in 4, and Unseen Pits Are 95 % Rejected" loading="lazy" width="200" height="200"><span id="a-poc-surface-defect-classifiers"></span><span>Sorting Metal Surface Defects with Trained Classifiers: Scratches Along the Grinding Lay Are Missed 3 Times in 4, and Unseen Pits Are 95 % Rejected</span></a>
</div>
</details>

<details class="vall" open><summary><b>Dimensional and shape metrology</b> (55)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_aoi_ct_traceability/01_inspection_and_reconstructed_ct.png"><img src="../thumbs/all/poc_aoi_ct_traceability.jpg" alt="AOI-to-CT matching" loading="lazy" width="200" height="200"><span id="a-poc-aoi-ct-traceability"></span><span>AOI-to-CT matching</span></a>
<a href="../../articles/assets/poc/poc_asbuilt_wall_deviation/01_scene.png"><img src="../thumbs/all/poc_asbuilt_wall_deviation.jpg" alt="As-built walls" loading="lazy" width="200" height="200"><span id="a-poc-asbuilt-wall-deviation"></span><span>As-built walls</span></a>
<a href="../../articles/assets/poc/poc_battery_electrode_breathing/01_scene.png"><img src="../thumbs/all/poc_battery_electrode_breathing.jpg" alt="Electrode breathing" loading="lazy" width="200" height="200"><span id="a-poc-battery-electrode-breathing"></span><span>Electrode breathing</span></a>
<a href="../../articles/assets/poc/poc_bilateral_asymmetry/01_floor_vs_spacing.png"><img src="../thumbs/all/poc_bilateral_asymmetry.jpg" alt="Bilateral asymmetry" loading="lazy" width="200" height="200"><span id="a-poc-bilateral-asymmetry"></span><span>Bilateral asymmetry</span></a>
<a href="../../articles/assets/poc/poc_dic_strain/05_tensile_ramp.mp4"><img src="../thumbs/all/poc_dic_strain.jpg" alt="DIC strain" loading="lazy" width="200" height="200"><span id="a-poc-dic-strain"></span><b>&#9654;</b><span>DIC strain</span></a>
<a href="../../articles/assets/poc/poc_die_tilt_tsv_overlay/01_scene.png"><img src="../thumbs/all/poc_die_tilt_tsv_overlay.jpg" alt="Die tilt and TSV" loading="lazy" width="200" height="200"><span id="a-poc-die-tilt-tsv-overlay"></span><span>Die tilt and TSV</span></a>
<a href="../../articles/assets/poc/poc_dimensional_inspection/01_slot_bias.png"><img src="../thumbs/all/poc_dimensional_inspection.jpg" alt="Dimensional check" loading="lazy" width="200" height="200"><span id="a-poc-dimensional-inspection"></span><span>Dimensional check</span></a>
<a href="../../articles/assets/poc/poc_fiber_orientation/01_scene.png"><img src="../thumbs/all/poc_fiber_orientation.jpg" alt="Fibre orientation" loading="lazy" width="200" height="200"><span id="a-poc-fiber-orientation"></span><span>Fibre orientation</span></a>
<a href="../../articles/assets/poc/poc_gear_tooth_metrology/01_scene.png"><img src="../thumbs/all/poc_gear_tooth_metrology.jpg" alt="Gear teeth" loading="lazy" width="200" height="200"><span id="a-poc-gear-tooth-metrology"></span><span>Gear teeth</span></a>
<a href="../../articles/assets/poc/poc_metal_grain_size/15_real_tbm_breaks.png"><img src="../thumbs/all/poc_metal_grain_size.jpg" alt="Grain size" loading="lazy" width="200" height="200"><span id="a-poc-metal-grain-size"></span><span>Grain size</span></a>
<a href="../../articles/assets/poc/poc_multibeam_bathymetry/17_survey.mp4"><img src="../thumbs/all/poc_multibeam_bathymetry.jpg" alt="Multibeam sonar" loading="lazy" width="200" height="200"><span id="a-poc-multibeam-bathymetry"></span><b>&#9654;</b><span>Multibeam sonar</span></a>
<a href="../../articles/assets/poc/poc_particle_sizing/01_scene.png"><img src="../thumbs/all/poc_particle_sizing.jpg" alt="Particle sizing" loading="lazy" width="200" height="200"><span id="a-poc-particle-sizing"></span><span>Particle sizing</span></a>
<a href="../../articles/assets/poc/poc_compendial_particle_microscopy/01_compendial_particle_microscopy_main.png"><img src="../thumbs/all/poc_compendial_particle_microscopy.jpg" alt="Microscopy particle sizing" loading="lazy" width="200" height="200"><span id="a-poc-compendial-particle-microscopy"></span><span>Microscopy particle sizing</span></a>
<a href="../../articles/assets/poc/poc_vial_particle_pod/01_spin_stop_tracks.png"><img src="../thumbs/all/poc_vial_particle_pod.jpg" alt="Vial particle inspection after spin stop" loading="lazy" width="200" height="200"><span id="a-poc-vial-particle-pod"></span><span>Vial particle inspection after spin stop</span></a>
<a href="../../articles/assets/poc/poc_rail_corrugation/01_planted_components.png"><img src="../thumbs/all/poc_rail_corrugation.jpg" alt="Rail corrugation" loading="lazy" width="200" height="200"><span id="a-poc-rail-corrugation"></span><span>Rail corrugation</span></a>
<a href="../../articles/assets/poc/poc_real_coin_metrology/01_scene.png"><img src="../thumbs/all/poc_real_coin_metrology.jpg" alt="Real coins" loading="lazy" width="200" height="200"><span id="a-poc-real-coin-metrology"></span><span>Real coins</span></a>
<a href="../../articles/assets/poc/poc_screw_thread_metrology/01_zero_spectrum.png"><img src="../thumbs/all/poc_screw_thread_metrology.jpg" alt="Screw threads" loading="lazy" width="200" height="200"><span id="a-poc-screw-thread-metrology"></span><span>Screw threads</span></a>
<a href="../../articles/assets/poc/poc_stockpile_volume/07_scan_orbit.mp4"><img src="../thumbs/all/poc_stockpile_volume.jpg" alt="Stockpile volume" loading="lazy" width="200" height="200"><span id="a-poc-stockpile-volume"></span><b>&#9654;</b><span>Stockpile volume</span></a>
<a href="../../articles/assets/poc/poc_strain_history/05_history_video.mp4"><img src="../thumbs/all/poc_strain_history.jpg" alt="Creep strain" loading="lazy" width="200" height="200"><span id="a-poc-strain-history"></span><b>&#9654;</b><span>Creep strain</span></a>
<a href="../../articles/assets/poc/poc_surface_roughness/01_surface_components.png"><img src="../thumbs/all/poc_surface_roughness.jpg" alt="Surface roughness" loading="lazy" width="200" height="200"><span id="a-poc-surface-roughness"></span><span>Surface roughness</span></a>
<a href="../../articles/assets/poc/poc_tacsim_elastic_membrane/03_tacsim_force_sweep.gif"><img src="../thumbs/all/poc_tacsim_elastic_membrane.jpg" alt="Tactile sensor" loading="lazy" width="200" height="200"><span id="a-poc-tacsim-elastic-membrane"></span><b>&#9654;</b><span>Tactile sensor</span></a>
<a href="../../articles/assets/poc/poc_tacsim_marker_shear/02_tacslip_stick_circle_shrinks.gif"><img src="../thumbs/all/poc_tacsim_marker_shear.jpg" alt="Tactile shear" loading="lazy" width="200" height="200"><span id="a-poc-tacsim-marker-shear"></span><b>&#9654;</b><span>Tactile shear</span></a>
<a href="../../articles/assets/poc/poc_tactile_dipole_torque/02_tactorque_dipole_grows_with_M.gif"><img src="../thumbs/all/poc_tactile_dipole_torque.jpg" alt="Tactile dipole" loading="lazy" width="200" height="200"><span id="a-poc-tactile-dipole-torque"></span><b>&#9654;</b><span>Tactile dipole</span></a>
<a href="../../articles/assets/poc/poc_granular_heap_repose/11_granular_datum_tilt_sweep.gif"><img src="../thumbs/all/poc_granular_heap_repose.jpg" alt="Powder heap" loading="lazy" width="200" height="200"><span id="a-poc-granular-heap-repose"></span><b>&#9654;</b><span>Powder heap</span></a>
<a href="../../articles/assets/poc/poc_food_cutting_measure/01_cutting_track_force.gif"><img src="../thumbs/all/poc_food_cutting_measure.jpg" alt="Food cutting" loading="lazy" width="200" height="200"><span id="a-poc-food-cutting-measure"></span><b>&#9654;</b><span>Food cutting</span></a>
<a href="../../articles/assets/poc/poc_tacdome_large_deformation/01_tacdome_press_sweep.gif"><img src="../thumbs/all/poc_tacdome_large_deformation.jpg" alt="Soft dome contact" loading="lazy" width="200" height="200"><span id="a-poc-tacdome-large-deformation"></span><b>&#9654;</b><span>Soft dome contact</span></a>
<a href="../../articles/assets/poc/poc_polish_wipe_measure/01_polish_raster_wipe_coat.gif"><img src="../thumbs/all/poc_polish_wipe_measure.jpg" alt="Polish and wipe" loading="lazy" width="200" height="200"><span id="a-poc-polish-wipe-measure"></span><b>&#9654;</b><span>Polish and wipe</span></a>
<a href="../../articles/assets/poc/poc_powder_scoop_pour/03_scoop_stream_synthetic_frames.gif"><img src="../thumbs/all/poc_powder_scoop_pour.jpg" alt="Powder scoop/pour" loading="lazy" width="200" height="200"><span id="a-poc-powder-scoop-pour"></span><b>&#9654;</b><span>Powder scoop/pour</span></a>
<a href="../../articles/assets/poc/poc_powder_grinding_ae/07_psd_fining_during_grinding.gif"><img src="../thumbs/all/poc_powder_grinding_ae.jpg" alt="Mortar grinding" loading="lazy" width="200" height="200"><span id="a-poc-powder-grinding-ae"></span><b>&#9654;</b><span>Mortar grinding</span></a>
<a href="../../articles/assets/poc/poc_pxrd_phase_peel/01_phase_peel.gif"><img src="../thumbs/all/poc_pxrd_phase_peel.jpg" alt="PXRD phases" loading="lazy" width="200" height="200"><span id="a-poc-pxrd-phase-peel"></span><b>&#9654;</b><span>PXRD phases</span></a>
<a href="../../articles/assets/poc/poc_dose_uniformity_from_grinding/01_cv_bias_decomposition.png"><img src="../thumbs/all/poc_dose_uniformity_from_grinding.jpg" alt="Dose uniformity" loading="lazy" width="200" height="200"><span id="a-poc-dose-uniformity-from-grinding"></span><span>Dose uniformity</span></a>
<a href="../../articles/assets/poc/poc_knife_tactile_toughness/06_cut_with_fingertip_pads.gif"><img src="../thumbs/all/poc_knife_tactile_toughness.jpg" alt="Tactile knife" loading="lazy" width="200" height="200"><span id="a-poc-knife-tactile-toughness"></span><b>&#9654;</b><span>Tactile knife</span></a>
<a href="../../articles/assets/poc/poc_measurement_system_analysis/16_breakdown_movie.gif"><img src="../thumbs/all/poc_measurement_system_analysis.jpg" alt="Gauge R&R" loading="lazy" width="200" height="200"><span id="a-poc-measurement-system-analysis"></span><b>&#9654;</b><span>Gauge R&R</span></a>
<a href="../../articles/assets/poc/poc_pod_lighting/03_pod_curves.png"><img src="../thumbs/all/poc_pod_lighting.jpg" alt="POD per lighting" loading="lazy" width="200" height="200"><span id="a-poc-pod-lighting"></span><span>POD per lighting</span></a>
<a href="../../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png"><img src="../thumbs/all/poc_laser_line_speckle_floor.jpg" alt="Speckle floor of a laser line" loading="lazy" width="200" height="200"><span id="a-poc-laser-line-speckle-floor"></span><span>Speckle floor of a laser line</span></a>
<a href="../../articles/assets/poc/poc_shape_from_polarization/11_real_dome_and_lens.png"><img src="../thumbs/all/poc_shape_from_polarization.jpg" alt="Shape from polarisation" loading="lazy" width="200" height="200"><span id="a-poc-shape-from-polarization"></span><span>Shape from polarisation</span></a>
<a href="../../articles/assets/poc/poc_interreflection_fringe_error/02_direct_global.png"><img src="../thumbs/all/poc_interreflection_fringe_error.jpg" alt="Interreflection and fringe error" loading="lazy" width="200" height="200"><span id="a-poc-interreflection-fringe-error"></span><span>Interreflection and fringe error</span></a>
<a href="../../articles/assets/poc/poc_zernike_aberrations/06_through_focus.gif"><img src="../thumbs/all/poc_zernike_aberrations.jpg" alt="Zernike aberrations" loading="lazy" width="200" height="200"><span id="a-poc-zernike-aberrations"></span><b>&#9654;</b><span>Zernike aberrations</span></a>
<a href="../../articles/assets/poc/poc_attention_identities/01_attention_masks.png"><img src="../thumbs/all/poc_attention_identities.jpg" alt="Attention identities" loading="lazy" width="200" height="200"><span id="a-poc-attention-identities"></span><span>Attention identities</span></a>
<a href="../../articles/assets/poc/poc_residue_crt/03_residue_rotation_needle.gif"><img src="../thumbs/all/poc_residue_crt.jpg" alt="Phase CRT" loading="lazy" width="200" height="200"><span id="a-poc-residue-crt"></span><b>&#9654;</b><span>Phase CRT</span></a>
<a href="../../articles/assets/poc/poc_sem_wafer_defect_edge_bias/01_sem_se_bse_bias.png"><img src="../thumbs/all/poc_sem_wafer_defect_edge_bias.jpg" alt="SEM edge inflation" loading="lazy" width="200" height="200"><span id="a-poc-sem-wafer-defect-edge-bias"></span><span>SEM edge inflation</span></a>
<a href="../../articles/assets/poc/poc_chromatic_confocal/04_spectrum_vs_height.gif"><img src="../thumbs/all/poc_chromatic_confocal.jpg" alt="Chromatic confocal sensor (reading height from colour)" loading="lazy" width="200" height="200"><span id="a-poc-chromatic-confocal"></span><b>&#9654;</b><span>Chromatic confocal sensor (reading height from colour)</span></a>
<a href="../../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><img src="../thumbs/all/poc_optics_drawings.jpg" alt="Optical drawings from the calculation" loading="lazy" width="200" height="200"><span id="a-poc-optics-drawings"></span><span>Optical drawings from the calculation</span></a>
<a href="../../articles/assets/poc/poc_pocket_interreflection/02_residuals.png"><img src="../thumbs/all/poc_pocket_interreflection.jpg" alt="Pocket interreflection to convergence" loading="lazy" width="200" height="200"><span id="a-poc-pocket-interreflection"></span><span>Pocket interreflection to convergence</span></a>
<a href="../../articles/assets/poc/poc_noncoaxial_optics/05_false_defect.png"><img src="../thumbs/all/poc_noncoaxial_optics.jpg" alt="Non-coaxial optics: beamsplitter ghosts and folds" loading="lazy" width="200" height="200"><span id="a-poc-noncoaxial-optics"></span><span>Non-coaxial optics: beamsplitter ghosts and folds</span></a>
<a href="../../articles/assets/poc/poc_lockin_imaging/01_ring_amp_phase.png"><img src="../thumbs/all/poc_lockin_imaging.jpg" alt="Per-pixel lock-in demodulation: ring-light normals, daylighting, thermal waves" loading="lazy" width="200" height="200"><span id="a-poc-lockin-imaging"></span><span>Per-pixel lock-in demodulation: ring-light normals, daylighting, thermal waves</span></a>
<a href="../../articles/assets/poc/poc_spectrometer_illumination/03_slit_image_smile.png"><img src="../thumbs/all/poc_spectrometer_illumination.jpg" alt="Spectrometer and illumination (bandwidth and lamp structure)" loading="lazy" width="200" height="200"><span id="a-poc-spectrometer-illumination"></span><span>Spectrometer and illumination (bandwidth and lamp structure)</span></a>
<a href="../../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png"><img src="../thumbs/all/poc_simcal_telecentric.jpg" alt="Calibrating an imaging model on a real telecentric image" loading="lazy" width="200" height="200"><span id="a-poc-simcal-telecentric"></span><span>Calibrating an imaging model on a real telecentric image</span></a>
<a href="../../articles/assets/poc/poc_robust_profile_filter/04_scratched_surface.png"><img src="../thumbs/all/poc_robust_profile_filter.jpg" alt="How far a scratch dents the mean line, and where robust filters break" loading="lazy" width="200" height="200"><span id="a-poc-robust-profile-filter"></span><span>How far a scratch dents the mean line, and where robust filters break</span></a>
<a href="../../articles/assets/poc/poc_sem_tem_same_particle/08_tem_focus_sweep.gif"><img src="../thumbs/all/poc_sem_tem_same_particle.jpg" alt="The same particles in scanning and transmission images" loading="lazy" width="200" height="200"><span id="a-poc-sem-tem-same-particle"></span><b>&#9654;</b><span>The same particles in scanning and transmission images</span></a>
<a href="../../articles/assets/poc/poc_real_sem_metal_layer/01_scene.png"><img src="../thumbs/all/poc_real_sem_metal_layer.jpg" alt="Metrology on real SEM metal layers" loading="lazy" width="200" height="200"><span id="a-poc-real-sem-metal-layer"></span><span>Metrology on real SEM metal layers</span></a>
<a href="../../articles/assets/poc/poc_virtual_acceptance_3d/01_acceptance_layout_and_noise.png"><img src="../thumbs/all/poc_virtual_acceptance_3d.jpg" alt="Acceptance-Test an Optical 3-D Sensor Before Buying It: One Black Sphere Fails the Same iToF" loading="lazy" width="200" height="200"><span id="a-poc-virtual-acceptance-3d"></span><span>Acceptance-Test an Optical 3-D Sensor Before Buying It: One Black Sphere Fails the Same iToF</span></a>
<a href="../../articles/assets/poc/poc_light_section_step_weld_floor/01_height_map.png"><img src="../thumbs/all/poc_light_section_step_weld_floor.jpg" alt="Light-Section Heights Agree to Microns, but the Real Limit Is a 20.7 µm Speckle Floor" loading="lazy" width="200" height="200"><span id="a-poc-light-section-step-weld-floor"></span><span>Light-Section Heights Agree to Microns, but the Real Limit Is a 20.7 µm Speckle Floor</span></a>
<a href="../../articles/assets/poc/poc_real_file_formats/01_stars_matched.png"><img src="../thumbs/all/poc_real_file_formats.jpg" alt="Reading real scientific data files" loading="lazy" width="200" height="200"><span id="a-poc-real-file-formats"></span><span>Reading real scientific data files</span></a>
<a href="../../articles/assets/poc/poc_real_grain_skiz/01_grain_boundaries.png"><img src="../thumbs/all/poc_real_grain_skiz.jpg" alt="Grain boundaries from zones of influence" loading="lazy" width="200" height="200"><span id="a-poc-real-grain-skiz"></span><span>Grain boundaries from zones of influence</span></a>
</div>
</details>

<details class="vall" open><summary><b>3-D shape</b> (18)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_battery_ct_degradation/17_same_outline_ct.png"><img src="../thumbs/all/poc_battery_ct_degradation.jpg" alt="Battery CT ageing" loading="lazy" width="200" height="200"><span id="a-poc-battery-ct-degradation"></span><span>Battery CT ageing</span></a>
<a href="../../articles/assets/poc/poc_bev_sensor_fusion/01_scene_bev.png"><img src="../thumbs/all/poc_bev_sensor_fusion.jpg" alt="BEV sensor fusion" loading="lazy" width="200" height="200"><span id="a-poc-bev-sensor-fusion"></span><span>BEV sensor fusion</span></a>
<a href="../../articles/assets/poc/poc_crop_phenotyping/01_capsule_calibration.png"><img src="../thumbs/all/poc_crop_phenotyping.jpg" alt="Crop leaf area" loading="lazy" width="200" height="200"><span id="a-poc-crop-phenotyping"></span><span>Crop leaf area</span></a>
<a href="../../articles/assets/poc/poc_ct_void_morphology/13_section_sweep.mp4"><img src="../thumbs/all/poc_ct_void_morphology.jpg" alt="Joint voids (CT)" loading="lazy" width="200" height="200"><span id="a-poc-ct-void-morphology"></span><b>&#9654;</b><span>Joint voids (CT)</span></a>
<a href="../../articles/assets/poc/poc_dfm_thickness_overhang/01_scene.png"><img src="../thumbs/all/poc_dfm_thickness_overhang.jpg" alt="Manufacturability" loading="lazy" width="200" height="200"><span id="a-poc-dfm-thickness-overhang"></span><span>Manufacturability</span></a>
<a href="../../articles/assets/poc/poc_livestock_body_volume/14_hull_orbit.mp4"><img src="../thumbs/all/poc_livestock_body_volume.jpg" alt="Livestock weight" loading="lazy" width="200" height="200"><span id="a-poc-livestock-body-volume"></span><b>&#9654;</b><span>Livestock weight</span></a>
<a href="../../articles/assets/poc/poc_mesh_quality_repair/14_decimate_orbit.mp4"><img src="../thumbs/all/poc_mesh_quality_repair.jpg" alt="Mesh repair" loading="lazy" width="200" height="200"><span id="a-poc-mesh-quality-repair"></span><b>&#9654;</b><span>Mesh repair</span></a>
<a href="../../articles/assets/poc/poc_pallet_load_utilization/01_scene.png"><img src="../thumbs/all/poc_pallet_load_utilization.jpg" alt="Pallet load" loading="lazy" width="200" height="200"><span id="a-poc-pallet-load-utilization"></span><span>Pallet load</span></a>
<a href="../../articles/assets/poc/poc_pipe_wall_loss/01_scene_pipe.png"><img src="../thumbs/all/poc_pipe_wall_loss.jpg" alt="Pipe wall loss" loading="lazy" width="200" height="200"><span id="a-poc-pipe-wall-loss"></span><span>Pipe wall loss</span></a>
<a href="../../articles/assets/poc/poc_print_warpage_risk/01_scene.png"><img src="../thumbs/all/poc_print_warpage_risk.jpg" alt="Print warpage" loading="lazy" width="200" height="200"><span id="a-poc-print-warpage-risk"></span><span>Print warpage</span></a>
<a href="../../articles/assets/poc/poc_safety_clearance/01_conditions.png"><img src="../thumbs/all/poc_safety_clearance.jpg" alt="Human-machine gap" loading="lazy" width="200" height="200"><span id="a-poc-safety-clearance"></span><span>Human-machine gap</span></a>
<a href="../../articles/assets/poc/poc_scan_to_bim_asbuilt/01_scene_plan_section.png"><img src="../thumbs/all/poc_scan_to_bim_asbuilt.jpg" alt="Scan-to-BIM" loading="lazy" width="200" height="200"><span id="a-poc-scan-to-bim-asbuilt"></span><span>Scan-to-BIM</span></a>
<a href="../../articles/assets/poc/poc_structure_4d_deterioration/12_years_video.mp4"><img src="../thumbs/all/poc_structure_4d_deterioration.jpg" alt="Yearly re-survey" loading="lazy" width="200" height="200"><span id="a-poc-structure-4d-deterioration"></span><b>&#9654;</b><span>Yearly re-survey</span></a>
<a href="../../articles/assets/poc/poc_symmetry_restoration/01_scene.png"><img src="../thumbs/all/poc_symmetry_restoration.jpg" alt="Symmetry repair" loading="lazy" width="200" height="200"><span id="a-poc-symmetry-restoration"></span><span>Symmetry repair</span></a>
<a href="../../articles/assets/poc/poc_endless_zoom_and_turning_solids/03_zoom_loop.gif"><img src="../thumbs/all/poc_endless_zoom_and_turning_solids.jpg" alt="Endless zoom" loading="lazy" width="200" height="200"><span id="a-poc-endless-zoom-and-turning-solids"></span><b>&#9654;</b><span>Endless zoom</span></a>
<a href="../../articles/assets/poc/poc_four_dimensions_by_three_d_tools/03_hopf_turn.gif"><img src="../thumbs/all/poc_four_dimensions_by_three_d_tools.jpg" alt="4-D with 3-D tools" loading="lazy" width="200" height="200"><span id="a-poc-four-dimensions-by-three-d-tools"></span><b>&#9654;</b><span>4-D with 3-D tools</span></a>
<a href="../../articles/assets/poc/poc_plateau_venue_lod2/01_venue_itokawa_top.png"><img src="../thumbs/all/poc_plateau_venue_lod2.jpg" alt="The venue buildings and asteroid Itokawa on one ruler: PLATEAU CityGML LOD2 as a mesh" loading="lazy" width="200" height="200"><span id="a-poc-plateau-venue-lod2"></span><span>The venue buildings and asteroid Itokawa on one ruler: PLATEAU CityGML LOD2 as a mesh</span></a>
<a href="../../articles/assets/poc/poc_bga_ball_type_roundtrip/01_bga_types.png"><img src="../thumbs/all/poc_bga_ball_type_roundtrip.jpg" alt="Carried from Image to Point Cloud, Volume, Mesh and Graph, the Ball Count Stays 71 in Three Types" loading="lazy" width="200" height="200"><span id="a-poc-bga-ball-type-roundtrip"></span><span>Carried from Image to Point Cloud, Volume, Mesh and Graph, the Ball Count Stays 71 in Three Types</span></a>
</div>
</details>

<details class="vall" open><summary><b>Geometry and calibration</b> (26)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_simcal_thin_film/08_real_determined_vs_combinations.png"><img src="../thumbs/all/poc_simcal_thin_film.jpg" alt="Calibrating a thin-film model to real images (determined coefficients vs combinations)" loading="lazy" width="200" height="200"><span id="a-poc-simcal-thin-film"></span><span>Calibrating a thin-film model to real images (determined coefficients vs combinations)</span></a>
<a href="../../articles/assets/poc/poc_camera_calibration/06_real_board.png"><img src="../thumbs/all/poc_camera_calibration.jpg" alt="Small reprojection error, wrong focal length" loading="lazy" width="200" height="200"><span id="a-poc-camera-calibration"></span><span>Small reprojection error, wrong focal length</span></a>
<a href="../../articles/assets/poc/poc_panorama_drift/05_chain_drift_video.mp4"><img src="../thumbs/all/poc_panorama_drift.jpg" alt="Panorama drift" loading="lazy" width="200" height="200"><span id="a-poc-panorama-drift"></span><b>&#9654;</b><span>Panorama drift</span></a>
<a href="../../articles/assets/poc/poc_real_stereo_depth/01_scene.png"><img src="../thumbs/all/poc_real_stereo_depth.jpg" alt="Real stereo" loading="lazy" width="200" height="200"><span id="a-poc-real-stereo-depth"></span><span>Real stereo</span></a>
<a href="../../articles/assets/poc/poc_rotation_invariance_audit/02_rotating_coin.gif"><img src="../thumbs/all/poc_rotation_invariance_audit.jpg" alt="Rotation audit" loading="lazy" width="200" height="200"><span id="a-poc-rotation-invariance-audit"></span><b>&#9654;</b><span>Rotation audit</span></a>
<a href="../../articles/assets/poc/poc_carla_bridge/01_carla_two_worlds.png"><img src="../thumbs/all/poc_carla_bridge.jpg" alt="Two worlds (CARLA)" loading="lazy" width="200" height="200"><span id="a-poc-carla-bridge"></span><span>Two worlds (CARLA)</span></a>
<a href="../../articles/assets/poc/poc_driving_town/04_town_drive_through.gif"><img src="../thumbs/all/poc_driving_town.jpg" alt="Assembling a town" loading="lazy" width="200" height="200"><span id="a-poc-driving-town"></span><b>&#9654;</b><span>Assembling a town</span></a>
<a href="../../articles/assets/poc/poc_driving_japan_town/03_japan_town_drive.gif"><img src="../thumbs/all/poc_driving_japan_town.jpg" alt="A real Japanese town" loading="lazy" width="200" height="200"><span id="a-poc-driving-japan-town"></span><b>&#9654;</b><span>A real Japanese town</span></a>
<a href="../../articles/assets/poc/poc_driving_commonroad/01_commonroad_scene.png"><img src="../thumbs/all/poc_driving_commonroad.jpg" alt="CommonRoad scoring" loading="lazy" width="200" height="200"><span id="a-poc-driving-commonroad"></span><span>CommonRoad scoring</span></a>
<a href="../../articles/assets/poc/poc_pegsim_insertion/04_pegsim_insert_corrected.gif"><img src="../thumbs/all/poc_pegsim_insertion.jpg" alt="Peg-in-hole" loading="lazy" width="200" height="200"><span id="a-poc-pegsim-insertion"></span><b>&#9654;</b><span>Peg-in-hole</span></a>
<a href="../../articles/assets/poc/poc_air_hockey_intercept/02_airhockey_prediction_cone_narrows.gif"><img src="../thumbs/all/poc_air_hockey_intercept.jpg" alt="Air hockey" loading="lazy" width="200" height="200"><span id="a-poc-air-hockey-intercept"></span><b>&#9654;</b><span>Air hockey</span></a>
<a href="../../articles/assets/poc/poc_peg_failure_recovery/05_pegfail_wrist_camera_wedging_detect_recover.gif"><img src="../thumbs/all/poc_peg_failure_recovery.jpg" alt="Peg failure recovery" loading="lazy" width="200" height="200"><span id="a-poc-peg-failure-recovery"></span><b>&#9654;</b><span>Peg failure recovery</span></a>
<a href="../../articles/assets/poc/poc_tacscalib_sphere_lut/02_tacscalib_synthetic_relight.gif"><img src="../thumbs/all/poc_tacscalib_sphere_lut.jpg" alt="Tactile calibration" loading="lazy" width="200" height="200"><span id="a-poc-tacscalib-sphere-lut"></span><b>&#9654;</b><span>Tactile calibration</span></a>
<a href="../../articles/assets/poc/poc_peg_insertion_tactile/03_pegtactile_whitney_insertion_through_membranes.gif"><img src="../thumbs/all/poc_peg_insertion_tactile.jpg" alt="Tactile peg insertion" loading="lazy" width="200" height="200"><span id="a-poc-peg-insertion-tactile"></span><b>&#9654;</b><span>Tactile peg insertion</span></a>
<a href="../../articles/assets/poc/poc_peg_symmetry_search/01_pegsym_rotating_shapes_read_mod_2pi_over_n.gif"><img src="../thumbs/all/poc_peg_symmetry_search.jpg" alt="Peg symmetry" loading="lazy" width="200" height="200"><span id="a-poc-peg-symmetry-search"></span><b>&#9654;</b><span>Peg symmetry</span></a>
<a href="../../articles/assets/poc/poc_reproducible_icp/01_error_staircase_ozaki1.png"><img src="../thumbs/all/poc_reproducible_icp.jpg" alt="Reproducible ICP" loading="lazy" width="200" height="200"><span id="a-poc-reproducible-icp"></span><span>Reproducible ICP</span></a>
<a href="../../articles/assets/poc/poc_public_camera_heading/02_yaw_sweep.gif"><img src="../thumbs/all/poc_public_camera_heading.jpg" alt="Camera heading" loading="lazy" width="200" height="200"><span id="a-poc-public-camera-heading"></span><b>&#9654;</b><span>Camera heading</span></a>
<a href="../../articles/assets/poc/poc_public_camera_heading_real/02_sunset_follow.gif"><img src="../thumbs/all/poc_public_camera_heading_real.jpg" alt="Camera heading (real)" loading="lazy" width="200" height="200"><span id="a-poc-public-camera-heading-real"></span><b>&#9654;</b><span>Camera heading (real)</span></a>
<a href="../../articles/assets/poc/poc_real_tless_6dof/01_pose_overlay.png"><img src="../thumbs/all/poc_real_tless_6dof.jpg" alt="Estimate known-part 6-DoF pose from real depth point clouds" loading="lazy" width="200" height="200"><span id="a-poc-real-tless-6dof"></span><span>Estimate known-part 6-DoF pose from real depth point clouds</span></a>
<a href="../../articles/assets/poc/poc_calibration_truth_map/01_calibration_maps.png"><img src="../thumbs/all/poc_calibration_truth_map.jpg" alt="Camera Calibration with Ground Truth: 0.044 px Reprojection, Yet 0.568 px Wrong in the Corner" loading="lazy" width="200" height="200"><span id="a-poc-calibration-truth-map"></span><span>Camera Calibration with Ground Truth: 0.044 px Reprojection, Yet 0.568 px Wrong in the Corner</span></a>
<a href="../../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png"><img src="../thumbs/all/poc_caltab_chain_truth.jpg" alt="A Circle-Mark Calibration Plate End to End: fx Is 0.45 % Off Even Without Noise, and the Binary Centroid Sets That Floor" loading="lazy" width="200" height="200"><span id="a-poc-caltab-chain-truth"></span><span>A Circle-Mark Calibration Plate End to End: fx Is 0.45 % Off Even Without Noise, and the Binary Centroid Sets That Floor</span></a>
<a href="../../articles/assets/poc/poc_part_locate_features/01_part_locate_sift.png"><img src="../thumbs/all/poc_part_locate_features.jpg" alt="SIFT Locates a Part Rotated 37 Degrees to 0.367 px; the Existing Harris Matcher Misses by 158 px" loading="lazy" width="200" height="200"><span id="a-poc-part-locate-features"></span><span>SIFT Locates a Part Rotated 37 Degrees to 0.367 px; the Existing Harris Matcher Misses by 158 px</span></a>
<a href="../../articles/assets/poc/poc_multimodal_mi_registration/01_multimodal_mi_pair.png"><img src="../thumbs/all/poc_multimodal_mi_registration.jpg" alt="Visible and Thermal Board Images Correlate at −0.74; Mutual Information Aligns Them to 0.170 px" loading="lazy" width="200" height="200"><span id="a-poc-multimodal-mi-registration"></span><span>Visible and Thermal Board Images Correlate at −0.74; Mutual Information Aligns Them to 0.170 px</span></a>
<a href="../../articles/assets/poc/poc_sheet_deformation_ffd/01_sheet_ffd_error_maps.png"><img src="../thumbs/all/poc_sheet_deformation_ffd.jpg" alt="FFD Tracks Sheet Deformation to 0.025 px, but Barcodes and Blank Margins Leave the Field Undetermined" loading="lazy" width="200" height="200"><span id="a-poc-sheet-deformation-ffd"></span><span>FFD Tracks Sheet Deformation to 0.025 px, but Barcodes and Blank Margins Leave the Field Undetermined</span></a>
<a href="../../articles/assets/poc/poc_real_chessboard_undistort/01_board.png"><img src="../thumbs/all/poc_real_chessboard_undistort.jpg" alt="Undistorting real calibration boards to a front view" loading="lazy" width="200" height="200"><span id="a-poc-real-chessboard-undistort"></span><span>Undistorting real calibration boards to a front view</span></a>
<a href="../../articles/assets/poc/poc_cloth_towel_corners_synth/01_towel_overlays.png"><img src="../thumbs/all/poc_cloth_towel_corners_synth.jpg" alt="Finding Towel Corners, Sides and Creases with Classical Image Processing (Synthetic Rendering): A Plain Rectangle Fit Is Best, the General Polygon Only Ties It in Chroma, and Everything Degrades with Close Table Colours and Wrinkles of 3 mm or More" loading="lazy" width="200" height="200"><span id="a-poc-cloth-towel-corners-synth"></span><span>Finding Towel Corners, Sides and Creases with Classical Image Processing (Synthetic Rendering): A Plain Rectangle Fit Is Best, the General Polygon Only Ties It in Chroma, and Everything Degrades with Close Table Colours and Wrinkles of 3 mm or More</span></a>
</div>
</details>

<details class="vall" open><summary><b>Image quality and restoration</b> (24)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_zebra_stripes_fly_eye/02_reversal_ring.gif"><img src="../thumbs/all/poc_zebra_stripes_fly_eye.jpg" alt="A fly's eye closing in on stripes" loading="lazy" width="200" height="200"><span id="a-poc-zebra-stripes-fly-eye"></span><b>&#9654;</b><span>A fly's eye closing in on stripes</span></a>
<a href="../../articles/assets/poc/poc_camera_shake_deblur/05_kernel_angle_sweep.mp4"><img src="../thumbs/all/poc_camera_shake_deblur.jpg" alt="Shake deblurring" loading="lazy" width="200" height="200"><span id="a-poc-camera-shake-deblur"></span><b>&#9654;</b><span>Shake deblurring</span></a>
<a href="../../articles/assets/poc/poc_colormap_readability/01_gain_profile.png"><img src="../thumbs/all/poc_colormap_readability.jpg" alt="Colormap reading" loading="lazy" width="200" height="200"><span id="a-poc-colormap-readability"></span><span>Colormap reading</span></a>
<a href="../../articles/assets/poc/poc_compound_eye/01_compound_eye_scaling.png"><img src="../thumbs/all/poc_compound_eye.jpg" alt="Fly compound eye" loading="lazy" width="200" height="200"><span id="a-poc-compound-eye"></span><span>Fly compound eye</span></a>
<a href="../../articles/assets/poc/poc_ct_fidelity/01_recon_sweep.png"><img src="../thumbs/all/poc_ct_fidelity.jpg" alt="CT reconstruction" loading="lazy" width="200" height="200"><span id="a-poc-ct-fidelity"></span><span>CT reconstruction</span></a>
<a href="../../articles/assets/poc/poc_dehazing/05_haze_sweep.mp4"><img src="../thumbs/all/poc_dehazing.jpg" alt="Dehazing" loading="lazy" width="200" height="200"><span id="a-poc-dehazing"></span><b>&#9654;</b><span>Dehazing</span></a>
<a href="../../articles/assets/poc/poc_dtof_ranging/01_light_front.mp4"><img src="../thumbs/all/poc_dtof_ranging.jpg" alt="Photon ranging" loading="lazy" width="200" height="200"><span id="a-poc-dtof-ranging"></span><b>&#9654;</b><span>Photon ranging</span></a>
<a href="../../articles/assets/poc/poc_focus_stacking/05_focus_sweep.mp4"><img src="../thumbs/all/poc_focus_stacking.jpg" alt="Focus stacking" loading="lazy" width="200" height="200"><span id="a-poc-focus-stacking"></span><b>&#9654;</b><span>Focus stacking</span></a>
<a href="../../articles/assets/poc/poc_lightfield_depth/01_scene_and_depth.png"><img src="../thumbs/all/poc_lightfield_depth.jpg" alt="Light-field depth" loading="lazy" width="200" height="200"><span id="a-poc-lightfield-depth"></span><span>Light-field depth</span></a>
<a href="../../articles/assets/poc/poc_real_deblur_honesty/01_restore.png"><img src="../thumbs/all/poc_real_deblur_honesty.jpg" alt="Real deblurring" loading="lazy" width="200" height="200"><span id="a-poc-real-deblur-honesty"></span><span>Real deblurring</span></a>
<a href="../../articles/assets/poc/poc_superresolution_limits/05_growth.mp4"><img src="../thumbs/all/poc_superresolution_limits.jpg" alt="Super-resolution" loading="lazy" width="200" height="200"><span id="a-poc-superresolution-limits"></span><b>&#9654;</b><span>Super-resolution</span></a>
<a href="../../articles/assets/poc/poc_iqa_tid2013/01_tid2013_mos_vs_psnr.png"><img src="../thumbs/all/poc_iqa_tid2013.jpg" alt="IQA vs TID2013" loading="lazy" width="200" height="200"><span id="a-poc-iqa-tid2013"></span><span>IQA vs TID2013</span></a>
<a href="../../articles/assets/poc/poc_iqa_fsim_gmsd_vif/01_iqa_tid2013_mos_vs_fsim.png"><img src="../thumbs/all/poc_iqa_fsim_gmsd_vif.jpg" alt="FSIM/GMSD/VIF" loading="lazy" width="200" height="200"><span id="a-poc-iqa-fsim-gmsd-vif"></span><span>FSIM/GMSD/VIF</span></a>
<a href="../../articles/assets/poc/poc_vanishing_detail_and_morphing_area/06_morph_loop.gif"><img src="../thumbs/all/poc_vanishing_detail_and_morphing_area.jpg" alt="Vanishing detail" loading="lazy" width="200" height="200"><span id="a-poc-vanishing-detail-and-morphing-area"></span><b>&#9654;</b><span>Vanishing detail</span></a>
<a href="../../articles/assets/poc/poc_segmentation_gauntlet/08_gauntlet_blobs.gif"><img src="../thumbs/all/poc_segmentation_gauntlet.jpg" alt="Segmentation gauntlet" loading="lazy" width="200" height="200"><span id="a-poc-segmentation-gauntlet"></span><b>&#9654;</b><span>Segmentation gauntlet</span></a>
<a href="../../articles/assets/poc/poc_active_contours/06_u_shape_snakes.mp4"><img src="../thumbs/all/poc_active_contours.jpg" alt="Active contours" loading="lazy" width="200" height="200"><span id="a-poc-active-contours"></span><b>&#9654;</b><span>Active contours</span></a>
<a href="../../articles/assets/poc/poc_graph_hierarchy_segmentation/08_watershed_theta_sweep.mp4"><img src="../thumbs/all/poc_graph_hierarchy_segmentation.jpg" alt="Graph segmentation" loading="lazy" width="200" height="200"><span id="a-poc-graph-hierarchy-segmentation"></span><b>&#9654;</b><span>Graph segmentation</span></a>
<a href="../../articles/assets/poc/poc_pixel_shift/12_four_shot_capture.gif"><img src="../thumbs/all/poc_pixel_shift.jpg" alt="Pixel shift (false colour, aliasing)" loading="lazy" width="200" height="200"><span id="a-poc-pixel-shift"></span><b>&#9654;</b><span>Pixel shift (false colour, aliasing)</span></a>
<a href="../../articles/assets/poc/poc_water_transparent_media/04_pool_views.png"><img src="../thumbs/all/poc_water_transparent_media.jpg" alt="Water and transparent media: ocean waves, pool refraction, colour under water, a bottle's caustic" loading="lazy" width="200" height="200"><span id="a-poc-water-transparent-media"></span><span>Water and transparent media: ocean waves, pool refraction, colour under water, a bottle's caustic</span></a>
<a href="../../articles/assets/poc/poc_photograph_through_prescription/01_chart_good_vs_detuned.png"><img src="../thumbs/all/poc_photograph_through_prescription.jpg" alt="Photographing a 3-D scene through the actual lens prescription: depth of field, cat's-eye bokeh, corner illumination, colour fringes, ghosts" loading="lazy" width="200" height="200"><span id="a-poc-photograph-through-prescription"></span><span>Photographing a 3-D scene through the actual lens prescription: depth of field, cat's-eye bokeh, corner illumination, colour fringes, ghosts</span></a>
<a href="../../articles/assets/poc/poc_water_inspection_images/04_bottles.png"><img src="../thumbs/all/poc_water_inspection_images.jpg" alt="How water looks in inspection images: pool-floor caustics, a bottle from the side, a wet plate, a hull under water" loading="lazy" width="200" height="200"><span id="a-poc-water-inspection-images"></span><span>How water looks in inspection images: pool-floor caustics, a bottle from the side, a wet plate, a hull under water</span></a>
<a href="../../articles/assets/poc/poc_simcal_pixel_shift/02_undetermined_map_star.png"><img src="../thumbs/all/poc_simcal_pixel_shift.jpg" alt="Calibrating pixel-shift offsets and aperture (undetermined map)" loading="lazy" width="200" height="200"><span id="a-poc-simcal-pixel-shift"></span><span>Calibrating pixel-shift offsets and aperture (undetermined map)</span></a>
<a href="../../articles/assets/poc/poc_plenoptic_camera/03_raw_microimages.png"><img src="../thumbs/all/poc_plenoptic_camera.jpg" alt="A prescription-based plenoptic camera: raw microimages to refocusing and distance" loading="lazy" width="200" height="200"><span id="a-poc-plenoptic-camera"></span><b>&#9654;</b><span>A prescription-based plenoptic camera: raw microimages to refocusing and distance</span></a>
<a href="../../articles/assets/poc/poc_tof_camera/01_scene_viewer.png"><img src="../thumbs/all/poc_tof_camera.jpg" alt="Indirect and direct time of flight on one 3-D scene: multipath, mixed pixels, pile-up and volume error" loading="lazy" width="200" height="200"><span id="a-poc-tof-camera"></span><span>Indirect and direct time of flight on one 3-D scene: multipath, mixed pixels, pile-up and volume error</span></a>
</div>
</details>

<details class="vall" open><summary><b>Colour and separation</b> (14)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_fiber_light_guide/03_lp_b_v_diagram.png"><img src="../thumbs/all/poc_fiber_light_guide.jpg" alt="Optical fibres and light guides (modes, dispersion, mode field)" loading="lazy" width="200" height="200"><span id="a-poc-fiber-light-guide"></span><span>Optical fibres and light guides (modes, dispersion, mode field)</span></a>
<a href="../../articles/assets/poc/poc_nir_silicon_transmission/07_die_through_wafer.png"><img src="../thumbs/all/poc_nir_silicon_transmission.jpg" alt="Near-infrared through a silicon wafer (choosing the LED)" loading="lazy" width="200" height="200"><span id="a-poc-nir-silicon-transmission"></span><span>Near-infrared through a silicon wafer (choosing the LED)</span></a>
<a href="../../articles/assets/poc/poc_material_optical_library/07_silicon_window_thickness.gif"><img src="../thumbs/all/poc_material_optical_library.jpg" alt="A material optical-property library (86 materials, one table)" loading="lazy" width="200" height="200"><span id="a-poc-material-optical-library"></span><b>&#9654;</b><span>A material optical-property library (86 materials, one table)</span></a>
<a href="../../articles/assets/poc/poc_pigment_unmixing/01_per_field_auc.png"><img src="../thumbs/all/poc_pigment_unmixing.jpg" alt="Pigment layers" loading="lazy" width="200" height="200"><span id="a-poc-pigment-unmixing"></span><span>Pigment layers</span></a>
<a href="../../articles/assets/poc/poc_real_stain_unmix/01_separation.png"><img src="../thumbs/all/poc_real_stain_unmix.jpg" alt="Real stain unmixing" loading="lazy" width="200" height="200"><span id="a-poc-real-stain-unmix"></span><span>Real stain unmixing</span></a>
<a href="../../articles/assets/poc/poc_white_balance/01_casts.png"><img src="../thumbs/all/poc_white_balance.jpg" alt="White balance" loading="lazy" width="200" height="200"><span id="a-poc-white-balance"></span><span>White balance</span></a>
<a href="../../articles/assets/poc/poc_lens_file_roundtrip/02_spot_diagram.png"><img src="../thumbs/all/poc_lens_file_roundtrip.jpg" alt="Lens design files (.zmx): read, analyse, fix, write back" loading="lazy" width="200" height="200"><span id="a-poc-lens-file-roundtrip"></span><span>Lens design files (.zmx): read, analyse, fix, write back</span></a>
<a href="../../articles/assets/poc/poc_zoom_configurations/01_zoom_configurations.png"><img src="../thumbs/all/poc_zoom_configurations.jpg" alt="Zoom lenses as differences of one prescription (multi-configuration)" loading="lazy" width="200" height="200"><span id="a-poc-zoom-configurations"></span><span>Zoom lenses as differences of one prescription (multi-configuration)</span></a>
<a href="../../articles/assets/poc/poc_lens_global_search/01_lens_global_search.png"><img src="../thumbs/all/poc_lens_global_search.jpg" alt="Glass substitution and multi-start global search" loading="lazy" width="200" height="200"><span id="a-poc-lens-global-search"></span><span>Glass substitution and multi-start global search</span></a>
<a href="../../articles/assets/poc/poc_lens_merit_operands/01_lens_merit_operands.png"><img src="../thumbs/all/poc_lens_merit_operands.jpg" alt="Designing a triplet from a table of requirements (edge bounds and glass as a variable)" loading="lazy" width="200" height="200"><span id="a-poc-lens-merit-operands"></span><span>Designing a triplet from a table of requirements (edge bounds and glass as a variable)</span></a>
<a href="../../articles/assets/poc/poc_lens_solves_afocal/01_lens_solves_afocal.png"><img src="../thumbs/all/poc_lens_solves_afocal.jpg" alt="Keeping a design's relations as solves (F/# that follows the stop, afocal, curved image, odd aspheres)" loading="lazy" width="200" height="200"><span id="a-poc-lens-solves-afocal"></span><span>Keeping a design's relations as solves (F/# that follows the stop, afocal, curved image, odd aspheres)</span></a>
<a href="../../articles/assets/poc/poc_omni360_inspection/08_anaglyph_and_limits.png"><img src="../thumbs/all/poc_omni360_inspection.jpg" alt="Omnidirectional inspection and stereo display" loading="lazy" width="200" height="200"><span id="a-poc-omni360-inspection"></span><span>Omnidirectional inspection and stereo display</span></a>
<a href="../../articles/assets/poc/poc_zmx_public_verify/01_independent_verification.png"><img src="../thumbs/all/poc_zmx_public_verify.jpg" alt="Independent verification and inspection scoring of public .zmx prescriptions" loading="lazy" width="200" height="200"><span id="a-poc-zmx-public-verify"></span><span>Independent verification and inspection scoring of public .zmx prescriptions</span></a>
<a href="../../articles/assets/poc/poc_lens_tolerancing/01_sensitivity.png"><img src="../thumbs/all/poc_lens_tolerancing.jpg" alt="Budget lens manufacturing tolerances by MTF, yield, and compensator travel" loading="lazy" width="200" height="200"><span id="a-poc-lens-tolerancing"></span><b>&#9654;</b><span>Budget lens manufacturing tolerances by MTF, yield, and compensator travel</span></a>
</div>
</details>

<details class="vall" open><summary><b>Time as 3-D</b> (22)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_beam_modal_video/14_beam_video.mp4"><img src="../thumbs/all/poc_beam_modal_video.jpg" alt="Modal ID from video" loading="lazy" width="200" height="200"><span id="a-poc-beam-modal-video"></span><b>&#9654;</b><span>Modal ID from video</span></a>
<a href="../../articles/assets/poc/poc_cold_chain_excursion/01_scene_slices.png"><img src="../thumbs/all/poc_cold_chain_excursion.jpg" alt="Cold-chain record" loading="lazy" width="200" height="200"><span id="a-poc-cold-chain-excursion"></span><span>Cold-chain record</span></a>
<a href="../../articles/assets/poc/poc_crack_width_timeseries/11_series_video.mp4"><img src="../thumbs/all/poc_crack_width_timeseries.jpg" alt="Crack growth" loading="lazy" width="200" height="200"><span id="a-poc-crack-width-timeseries"></span><b>&#9654;</b><span>Crack growth</span></a>
<a href="../../articles/assets/poc/poc_motion_magnification/05_magnify_video.mp4"><img src="../thumbs/all/poc_motion_magnification.jpg" alt="Motion magnification" loading="lazy" width="200" height="200"><span id="a-poc-motion-magnification"></span><b>&#9654;</b><span>Motion magnification</span></a>
<a href="../../articles/assets/poc/poc_particle_tracking/05_tracking_links.mp4"><img src="../thumbs/all/poc_particle_tracking.jpg" alt="Particle tracking" loading="lazy" width="200" height="200"><span id="a-poc-particle-tracking"></span><b>&#9654;</b><span>Particle tracking</span></a>
<a href="../../articles/assets/poc/poc_template_tracking/06_real_candle_twin.mp4"><img src="../thumbs/all/poc_template_tracking.jpg" alt="Only a 1 % correlation gap to an identical neighbour" loading="lazy" width="200" height="200"><span id="a-poc-template-tracking"></span><b>&#9654;</b><span>Only a 1 % correlation gap to an identical neighbour</span></a>
<a href="../../articles/assets/poc/poc_timelapse_growth/05_growth_merge.mp4"><img src="../thumbs/all/poc_timelapse_growth.jpg" alt="Growth time-lapse" loading="lazy" width="200" height="200"><span id="a-poc-timelapse-growth"></span><b>&#9654;</b><span>Growth time-lapse</span></a>
<a href="../../articles/assets/poc/poc_traffic_counting/05_counting_video.mp4"><img src="../thumbs/all/poc_traffic_counting.jpg" alt="Traffic counting" loading="lazy" width="200" height="200"><span id="a-poc-traffic-counting"></span><b>&#9654;</b><span>Traffic counting</span></a>
<a href="../../articles/assets/poc/poc_warehouse_flow/01_heat_ambiguity.png"><img src="../thumbs/all/poc_warehouse_flow.jpg" alt="Warehouse dwell" loading="lazy" width="200" height="200"><span id="a-poc-warehouse-flow"></span><span>Warehouse dwell</span></a>
<a href="../../articles/assets/poc/poc_xyt_event_surface/07_arrival_video.mp4"><img src="../thumbs/all/poc_xyt_event_surface.jpg" alt="Arrival-time surface" loading="lazy" width="200" height="200"><span id="a-poc-xyt-event-surface"></span><b>&#9654;</b><span>Arrival-time surface</span></a>
<a href="../../articles/assets/poc/poc_video_cube/02_cube_orbit.gif"><img src="../thumbs/all/poc_video_cube.jpg" alt="Video cube" loading="lazy" width="200" height="200"><span id="a-poc-video-cube"></span><b>&#9654;</b><span>Video cube</span></a>
<a href="../../articles/assets/poc/poc_live4d/01_beating_orbit.gif"><img src="../thumbs/all/poc_live4d.jpg" alt="Live 3D+t" loading="lazy" width="200" height="200"><span id="a-poc-live4d"></span><b>&#9654;</b><span>Live 3D+t</span></a>
<a href="../../articles/assets/poc/poc_diabolo_model_and_vision/01_diabolo_throw_axis_from_image.gif"><img src="../thumbs/all/poc_diabolo_model_and_vision.jpg" alt="Diabolo" loading="lazy" width="200" height="200"><span id="a-poc-diabolo-model-and-vision"></span><b>&#9654;</b><span>Diabolo</span></a>
<a href="../../articles/assets/poc/poc_swarm_obstacle_from_flow/01_swarmflow_hidden_obstacle_emerges.gif"><img src="../thumbs/all/poc_swarm_obstacle_from_flow.jpg" alt="Swarm obstacle" loading="lazy" width="200" height="200"><span id="a-poc-swarm-obstacle-from-flow"></span><b>&#9654;</b><span>Swarm obstacle</span></a>
<a href="../../articles/assets/poc/poc_ball_bounce/06_rally_gif.gif"><img src="../thumbs/all/poc_ball_bounce.jpg" alt="Ping-pong tracking" loading="lazy" width="200" height="200"><span id="a-poc-ball-bounce"></span><b>&#9654;</b><span>Ping-pong tracking</span></a>
<a href="../../articles/assets/poc/poc_kendama/05_catch_gif.gif"><img src="../thumbs/all/poc_kendama.jpg" alt="Kendama" loading="lazy" width="200" height="200"><span id="a-poc-kendama"></span><b>&#9654;</b><span>Kendama</span></a>
<a href="../../articles/assets/poc/poc_table_tennis_spin/01_side_three_serves.mp4"><img src="../thumbs/all/poc_table_tennis_spin.jpg" alt="Ping-pong spin" loading="lazy" width="200" height="200"><span id="a-poc-table-tennis-spin"></span><b>&#9654;</b><span>Ping-pong spin</span></a>
<a href="../../articles/assets/poc/poc_cd_spin_joint/01_estimates_by_mode.png"><img src="../thumbs/all/poc_cd_spin_joint.jpg" alt="Table-tennis drag and spin from one trajectory, and what cannot be read" loading="lazy" width="200" height="200"><span id="a-poc-cd-spin-joint"></span><span>Table-tennis drag and spin from one trajectory, and what cannot be read</span></a>
<a href="../../articles/assets/poc/poc_table_tennis_bounce/01_drop_test.mp4"><img src="../thumbs/all/poc_table_tennis_bounce.jpg" alt="Ping-pong bounce" loading="lazy" width="200" height="200"><span id="a-poc-table-tennis-bounce"></span><b>&#9654;</b><span>Ping-pong bounce</span></a>
<a href="../../articles/assets/poc/poc_table_tennis_rally_loop/01_landing_cloud.mp4"><img src="../thumbs/all/poc_table_tennis_rally_loop.jpg" alt="Rally and misreads" loading="lazy" width="200" height="200"><span id="a-poc-table-tennis-rally-loop"></span><b>&#9654;</b><span>Rally and misreads</span></a>
<a href="../../articles/assets/poc/poc_periodic_video_boundary/02_loop.gif"><img src="../thumbs/all/poc_periodic_video_boundary.jpg" alt="Periodic video" loading="lazy" width="200" height="200"><span id="a-poc-periodic-video-boundary"></span><b>&#9654;</b><span>Periodic video</span></a>
<a href="../../articles/assets/poc/poc_real_bg_kalman_tracking/01_pillar_crossing.png"><img src="../thumbs/all/poc_real_bg_kalman_tracking.jpg" alt="Tracking through a pillar with a Kalman filter" loading="lazy" width="200" height="200"><span id="a-poc-real-bg-kalman-tracking"></span><span>Tracking through a pillar with a Kalman filter<br><small>Figure: LASIESTA · CC BY-SA 4.0</small></span></a>
</div>
</details>

<details class="vall" open><summary><b>Connectome and neurons</b> (20)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_fly_vision/01_fly_vision_scene.png"><img src="../thumbs/all/poc_fly_vision.jpg" alt="Fly visual front end" loading="lazy" width="200" height="200"><span id="a-poc-fly-vision"></span><span>Fly visual front end</span></a>
<a href="../../articles/assets/poc/poc_larval_connectome_reservoir/01_adjacency_binned_connectome_vs_shuffle.png"><img src="../thumbs/all/poc_larval_connectome_reservoir.jpg" alt="Larval connectome" loading="lazy" width="200" height="200"><span id="a-poc-larval-connectome-reservoir"></span><span>Larval connectome</span></a>
<a href="../../articles/assets/poc/poc_malecns_activity_wave/01_activity_wave_connectome_vs_shuffle.gif"><img src="../thumbs/all/poc_malecns_activity_wave.jpg" alt="Fly brain wave" loading="lazy" width="200" height="200"><span id="a-poc-malecns-activity-wave"></span><b>&#9654;</b><span>Fly brain wave</span></a>
<a href="../../articles/assets/poc/poc_eye_to_brain/01_eye_sweep.gif"><img src="../thumbs/all/poc_eye_to_brain.jpg" alt="Eye to brain" loading="lazy" width="200" height="200"><span id="a-poc-eye-to-brain"></span><b>&#9654;</b><span>Eye to brain</span></a>
<a href="../../articles/assets/poc/poc_em_second_opinion/02_suspects_on_the_cube.gif"><img src="../thumbs/all/poc_em_second_opinion.jpg" alt="EM second opinion" loading="lazy" width="200" height="200"><span id="a-poc-em-second-opinion"></span><b>&#9654;</b><span>EM second opinion</span></a>
<a href="../../articles/assets/poc/poc_connectome_motor_bottleneck/03_activity_flow.gif"><img src="../thumbs/all/poc_connectome_motor_bottleneck.jpg" alt="Motor quantisation" loading="lazy" width="200" height="200"><span id="a-poc-connectome-motor-bottleneck"></span><b>&#9654;</b><span>Motor quantisation</span></a>
<a href="../../articles/assets/poc/poc_microns_brain_wave/01_brain_wave.gif"><img src="../thumbs/all/poc_microns_brain_wave.jpg" alt="MICrONS wave" loading="lazy" width="200" height="200"><span id="a-poc-microns-brain-wave"></span><b>&#9654;</b><span>MICrONS wave</span></a>
<a href="../../articles/assets/poc/poc_em_branch_territory/02_territory_turning.gif"><img src="../thumbs/all/poc_em_branch_territory.jpg" alt="Branch territories" loading="lazy" width="200" height="200"><span id="a-poc-em-branch-territory"></span><b>&#9654;</b><span>Branch territories</span></a>
<a href="../../articles/assets/poc/poc_connectome_lr_symmetry/01_lr_jaccard_closed_form.png"><img src="../thumbs/all/poc_connectome_lr_symmetry.jpg" alt="Worm L/R symmetry" loading="lazy" width="200" height="200"><span id="a-poc-connectome-lr-symmetry"></span><span>Worm L/R symmetry</span></a>
<a href="../../articles/assets/poc/poc_connectome_across_worms/02_wiring_across_development.gif"><img src="../thumbs/all/poc_connectome_across_worms.jpg" alt="Worm-to-worm wiring" loading="lazy" width="200" height="200"><span id="a-poc-connectome-across-worms"></span><b>&#9654;</b><span>Worm-to-worm wiring</span></a>
<a href="../../articles/assets/poc/poc_connectome_across_decades/01_jaccard_across_decades.png"><img src="../thumbs/all/poc_connectome_across_decades.jpg" alt="Wiring across decades" loading="lazy" width="200" height="200"><span id="a-poc-connectome-across-decades"></span><span>Wiring across decades</span></a>
<a href="../../articles/assets/poc/poc_worm_neurites_grow/01_neurite_length_growth.png"><img src="../thumbs/all/poc_worm_neurites_grow.jpg" alt="Neurite growth" loading="lazy" width="200" height="200"><span id="a-poc-worm-neurites-grow"></span><span>Neurite growth</span></a>
<a href="../../articles/assets/poc/poc_em_split_merge_score/01_split_vs_merge_by_threshold.png"><img src="../thumbs/all/poc_em_split_merge_score.jpg" alt="EM split/merge" loading="lazy" width="200" height="200"><span id="a-poc-em-split-merge-score"></span><span>EM split/merge</span></a>
<a href="../../articles/assets/poc/poc_em_wiring_errors/01_proofreading_order.png"><img src="../thumbs/all/poc_em_wiring_errors.jpg" alt="Wiring errors" loading="lazy" width="200" height="200"><span id="a-poc-em-wiring-errors"></span><span>Wiring errors</span></a>
<a href="../../articles/assets/poc/poc_worm_synapses_vs_neurites/01_density_by_stage.png"><img src="../thumbs/all/poc_worm_synapses_vs_neurites.jpg" alt="Synapses vs neurites" loading="lazy" width="200" height="200"><span id="a-poc-worm-synapses-vs-neurites"></span><span>Synapses vs neurites</span></a>
<a href="../../articles/assets/poc/poc_skeleton_run_length_vs_voi/01_merge_size_erl_vs_voi.png"><img src="../thumbs/all/poc_skeleton_run_length_vs_voi.jpg" alt="ERL vs VOI" loading="lazy" width="200" height="200"><span id="a-poc-skeleton-run-length-vs-voi"></span><span>ERL vs VOI</span></a>
<a href="../../articles/assets/poc/poc_swc_tree_truth/01_swc_projection.png"><img src="../thumbs/all/poc_swc_tree_truth.jpg" alt="SWC skeletons" loading="lazy" width="200" height="200"><span id="a-poc-swc-tree-truth"></span><span>SWC skeletons</span></a>
<a href="../../articles/assets/poc/poc_fly_optomotor_steering/06_follow.gif"><img src="../thumbs/all/poc_fly_optomotor_steering.jpg" alt="Fly steering" loading="lazy" width="200" height="200"><span id="a-poc-fly-optomotor-steering"></span><b>&#9654;</b><span>Fly steering</span></a>
<a href="../../articles/assets/poc/poc_worm_core_persists/04_core_map_gif.gif"><img src="../thumbs/all/poc_worm_core_persists.jpg" alt="Worm brain core" loading="lazy" width="200" height="200"><span id="a-poc-worm-core-persists"></span><b>&#9654;</b><span>Worm brain core</span></a>
<a href="../../articles/assets/poc/poc_flybrain_pointcloud/03_rotation.gif"><img src="../thumbs/all/poc_flybrain_pointcloud.jpg" alt="The fly brain as 126k cell bodies" loading="lazy" width="200" height="200"><span id="a-poc-flybrain-pointcloud"></span><b>&#9654;</b><span>The fly brain as 126k cell bodies</span></a>
</div>
</details>

<details class="vall" open><summary><b>Medical and biological</b> (9)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_bone_trabecular_thickness/01_scene_truth.png"><img src="../thumbs/all/poc_bone_trabecular_thickness.jpg" alt="Trabecular bone" loading="lazy" width="200" height="200"><span id="a-poc-bone-trabecular-thickness"></span><span>Trabecular bone</span></a>
<a href="../../articles/assets/poc/poc_cell_counting/01_scene_dense.png"><img src="../thumbs/all/poc_cell_counting.jpg" alt="Cell counting" loading="lazy" width="200" height="200"><span id="a-poc-cell-counting"></span><span>Cell counting</span></a>
<a href="../../articles/assets/poc/poc_colocalization_crosstalk/01_scene_channels.png"><img src="../thumbs/all/poc_colocalization_crosstalk.jpg" alt="Colocalization" loading="lazy" width="200" height="200"><span id="a-poc-colocalization-crosstalk"></span><span>Colocalization</span></a>
<a href="../../articles/assets/poc/poc_mri_bias_field/01_controls.png"><img src="../thumbs/all/poc_mri_bias_field.jpg" alt="MRI bias field" loading="lazy" width="200" height="200"><span id="a-poc-mri-bias-field"></span><span>MRI bias field</span></a>
<a href="../../articles/assets/poc/poc_nuclei_ploidy/01_histograms.png"><img src="../thumbs/all/poc_nuclei_ploidy.jpg" alt="Nuclear ploidy" loading="lazy" width="200" height="200"><span id="a-poc-nuclei-ploidy"></span><span>Nuclear ploidy</span></a>
<a href="../../articles/assets/poc/poc_vessel_network/01_scene.png"><img src="../thumbs/all/poc_vessel_network.jpg" alt="Vessel network" loading="lazy" width="200" height="200"><span id="a-poc-vessel-network"></span><span>Vessel network</span></a>
<a href="../../articles/assets/poc/poc_wound_area_tracking/06_healing_video.mp4"><img src="../thumbs/all/poc_wound_area_tracking.jpg" alt="Wound area" loading="lazy" width="200" height="200"><span id="a-poc-wound-area-tracking"></span><b>&#9654;</b><span>Wound area</span></a>
<a href="../../articles/assets/poc/poc_physarum_maze/02_maze_tubes_gif.gif"><img src="../thumbs/all/poc_physarum_maze.jpg" alt="Slime-mould maze" loading="lazy" width="200" height="200"><span id="a-poc-physarum-maze"></span><b>&#9654;</b><span>Slime-mould maze</span></a>
<a href="../../articles/assets/poc/poc_physarum_transport/01_transport_tubes_gif.gif"><img src="../thumbs/all/poc_physarum_transport.jpg" alt="Slime-mould transport" loading="lazy" width="200" height="200"><span id="a-poc-physarum-transport"></span><b>&#9654;</b><span>Slime-mould transport</span></a>
</div>
</details>

<details class="vall" open><summary><b>Astronomy and environment</b> (22)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_gw_detector_pseudo_simulation/04_power_sweep.gif"><img src="../thumbs/all/poc_gw_detector_pseudo_simulation.jpg" alt="A gravitational-wave detector in closed form" loading="lazy" width="200" height="200"><span id="a-poc-gw-detector-pseudo-simulation"></span><b>&#9654;</b><span>A gravitational-wave detector in closed form</span></a>
<a href="../../articles/assets/poc/poc_allsky_cloud_cover/01_jacobian.png"><img src="../thumbs/all/poc_allsky_cloud_cover.jpg" alt="All-sky cloud cover" loading="lazy" width="200" height="200"><span id="a-poc-allsky-cloud-cover"></span><span>All-sky cloud cover</span></a>
<a href="../../articles/assets/poc/poc_astro_photometry/01_stack_scaling.png"><img src="../thumbs/all/poc_astro_photometry.jpg" alt="Star photometry" loading="lazy" width="200" height="200"><span id="a-poc-astro-photometry"></span><span>Star photometry</span></a>
<a href="../../articles/assets/poc/poc_change_detection_misreg/01_plot_fp_vs_shift.png"><img src="../thumbs/all/poc_change_detection_misreg.jpg" alt="Change detection" loading="lazy" width="200" height="200"><span id="a-poc-change-detection-misreg"></span><span>Change detection</span></a>
<a href="../../articles/assets/poc/poc_datacenter_thermal_field/01_scene_truth.png"><img src="../thumbs/all/poc_datacenter_thermal_field.jpg" alt="3-D thermal field" loading="lazy" width="200" height="200"><span id="a-poc-datacenter-thermal-field"></span><span>3-D thermal field</span></a>
<a href="../../articles/assets/poc/poc_dem_terrain/05_terrain_flight.mp4"><img src="../thumbs/all/poc_dem_terrain.jpg" alt="Terrain (DEM)" loading="lazy" width="200" height="200"><span id="a-poc-dem-terrain"></span><b>&#9654;</b><span>Terrain (DEM)</span></a>
<a href="../../articles/assets/poc/poc_exoplanet_transit/01_scene_starfield.png"><img src="../thumbs/all/poc_exoplanet_transit.jpg" alt="Exoplanet transit" loading="lazy" width="200" height="200"><span id="a-poc-exoplanet-transit"></span><span>Exoplanet transit</span></a>
<a href="../../articles/assets/poc/poc_geodetic_height_frames/01_geoid_frames.png"><img src="../thumbs/all/poc_geodetic_height_frames.jpg" alt="Height datums" loading="lazy" width="200" height="200"><span id="a-poc-geodetic-height-frames"></span><span>Height datums</span></a>
<a href="../../articles/assets/poc/poc_leaf_disease_area/01_scene.png"><img src="../thumbs/all/poc_leaf_disease_area.jpg" alt="Leaf disease" loading="lazy" width="200" height="200"><span id="a-poc-leaf-disease-area"></span><span>Leaf disease</span></a>
<a href="../../articles/assets/poc/poc_pv_thermal_survey/11_real_dtu_conditions.png"><img src="../thumbs/all/poc_pv_thermal_survey.jpg" alt="PV thermal survey" loading="lazy" width="200" height="200"><span id="a-poc-pv-thermal-survey"></span><span>PV thermal survey</span></a>
<a href="../../articles/assets/poc/poc_real_sky_photometry/01_scene.png"><img src="../thumbs/all/poc_real_sky_photometry.jpg" alt="Real deep sky" loading="lazy" width="200" height="200"><span id="a-poc-real-sky-photometry"></span><span>Real deep sky</span></a>
<a href="../../articles/assets/poc/poc_river_surface_velocity/13_accumulate_pairs.gif"><img src="../thumbs/all/poc_river_surface_velocity.jpg" alt="River velocity" loading="lazy" width="200" height="200"><span id="a-poc-river-surface-velocity"></span><b>&#9654;</b><span>River velocity</span></a>
<a href="../../articles/assets/poc/poc_sea_ice_concentration/01_scene.png"><img src="../thumbs/all/poc_sea_ice_concentration.jpg" alt="Sea-ice cover" loading="lazy" width="200" height="200"><span id="a-poc-sea-ice-concentration"></span><span>Sea-ice cover</span></a>
<a href="../../articles/assets/poc/poc_search_sweep_width/01_scene.png"><img src="../thumbs/all/poc_search_sweep_width.jpg" alt="Sweep width" loading="lazy" width="200" height="200"><span id="a-poc-search-sweep-width"></span><span>Sweep width</span></a>
<a href="../../articles/assets/poc/poc_solar_limb_darkening/01_scene.png"><img src="../thumbs/all/poc_solar_limb_darkening.jpg" alt="Limb darkening" loading="lazy" width="200" height="200"><span id="a-poc-solar-limb-darkening"></span><span>Limb darkening</span></a>
<a href="../../articles/assets/poc/poc_star_astrometry/01_snr_sweep.png"><img src="../thumbs/all/poc_star_astrometry.jpg" alt="Star astrometry" loading="lazy" width="200" height="200"><span id="a-poc-star-astrometry"></span><span>Star astrometry</span></a>
<a href="../../articles/assets/poc/poc_tree_ring_dendro/01_scene.png"><img src="../thumbs/all/poc_tree_ring_dendro.jpg" alt="Tree rings" loading="lazy" width="200" height="200"><span id="a-poc-tree-ring-dendro"></span><span>Tree rings</span></a>
<a href="../../articles/assets/poc/poc_vegetation_cover/01_mixed_pixel_response.png"><img src="../thumbs/all/poc_vegetation_cover.jpg" alt="Vegetation cover" loading="lazy" width="200" height="200"><span id="a-poc-vegetation-cover"></span><span>Vegetation cover</span></a>
<a href="../../articles/assets/poc/poc_water_level/01_scene.png"><img src="../thumbs/all/poc_water_level.jpg" alt="River stage" loading="lazy" width="200" height="200"><span id="a-poc-water-level"></span><span>River stage</span></a>
<a href="../../articles/assets/poc/poc_rover_slip_risk_path/03_rover_slip_update.gif"><img src="../thumbs/all/poc_rover_slip_risk_path.jpg" alt="Mars rover slip" loading="lazy" width="200" height="200"><span id="a-poc-rover-slip-risk-path"></span><b>&#9654;</b><span>Mars rover slip</span></a>
<a href="../../articles/assets/poc/poc_geodetic_benchmarks_real/01_residual_sorted.png"><img src="../thumbs/all/poc_geodetic_benchmarks_real.jpg" alt="Two heights (real)" loading="lazy" width="200" height="200"><span id="a-poc-geodetic-benchmarks-real"></span><span>Two heights (real)</span></a>
<a href="../../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png"><img src="../thumbs/all/poc_weed_rice_ratio.jpg" alt="Grading weed cover in rice paddies" loading="lazy" width="200" height="200"><span id="a-poc-weed-rice-ratio"></span><span>Grading weed cover in rice paddies</span></a>
</div>
</details>

<details class="vall" open><summary><b>Forensics and documents</b> (5)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_document_scan/01_rectify_zero_points.png"><img src="../thumbs/all/poc_document_scan.jpg" alt="Document scan" loading="lazy" width="200" height="200"><span id="a-poc-document-scan"></span><span>Document scan</span></a>
<a href="../../articles/assets/poc/poc_forensics_roc/01_score_maps.png"><img src="../thumbs/all/poc_forensics_roc.jpg" alt="Forgery ROC" loading="lazy" width="200" height="200"><span id="a-poc-forensics-roc"></span><span>Forgery ROC</span></a>
<a href="../../articles/assets/poc/poc_fresco_craquelure/01_ridge_ops.png"><img src="../thumbs/all/poc_fresco_craquelure.jpg" alt="Craquelure" loading="lazy" width="200" height="200"><span id="a-poc-fresco-craquelure"></span><span>Craquelure</span></a>
<a href="../../articles/assets/poc/poc_prnu_camera_fingerprint/01_scene.png"><img src="../thumbs/all/poc_prnu_camera_fingerprint.jpg" alt="Camera fingerprint" loading="lazy" width="200" height="200"><span id="a-poc-prnu-camera-fingerprint"></span><span>Camera fingerprint</span></a>
<a href="../../articles/assets/poc/poc_video_physics_consistency/01_monocular_clip.gif"><img src="../thumbs/all/poc_video_physics_consistency.jpg" alt="Physical consistency of footage: ballistic or thrusted, time stretch" loading="lazy" width="200" height="200"><span id="a-poc-video-physics-consistency"></span><b>&#9654;</b><span>Physical consistency of footage: ballistic or thrusted, time stretch</span></a>
</div>
</details>

<details class="vall" open><summary><b>Autonomous driving</b> (13)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_car_parking/04_parking_gif.gif"><img src="../thumbs/all/poc_car_parking.jpg" alt="Car parking" loading="lazy" width="200" height="200"><span id="a-poc-car-parking"></span><b>&#9654;</b><span>Car parking</span></a>
<a href="../../articles/assets/poc/poc_driving_school/05_drive_gif.gif"><img src="../thumbs/all/poc_driving_school.jpg" alt="Driving school" loading="lazy" width="200" height="200"><span id="a-poc-driving-school"></span><b>&#9654;</b><span>Driving school</span></a>
<a href="../../articles/assets/poc/poc_ttc_rss/06_approach_gif.gif"><img src="../thumbs/all/poc_ttc_rss.jpg" alt="TTC and RSS" loading="lazy" width="200" height="200"><span id="a-poc-ttc-rss"></span><b>&#9654;</b><span>TTC and RSS</span></a>
<a href="../../articles/assets/poc/poc_world_terrain/06_drive_gif.gif"><img src="../thumbs/all/poc_world_terrain.jpg" alt="Widening the world" loading="lazy" width="200" height="200"><span id="a-poc-world-terrain"></span><b>&#9654;</b><span>Widening the world</span></a>
<a href="../../articles/assets/poc/poc_driving_longitudinal/01_drive_with_time.gif"><img src="../thumbs/all/poc_driving_longitudinal.jpg" alt="Inertia and slopes" loading="lazy" width="200" height="200"><span id="a-poc-driving-longitudinal"></span><b>&#9654;</b><span>Inertia and slopes</span></a>
<a href="../../articles/assets/poc/poc_driving_weather/01_sun_day.gif"><img src="../thumbs/all/poc_driving_weather.jpg" alt="Sun and weather" loading="lazy" width="200" height="200"><span id="a-poc-driving-weather"></span><b>&#9654;</b><span>Sun and weather</span></a>
<a href="../../articles/assets/poc/poc_driving_endless_map/01_minimap_stream.mp4"><img src="../thumbs/all/poc_driving_endless_map.jpg" alt="Endless map" loading="lazy" width="200" height="200"><span id="a-poc-driving-endless-map"></span><b>&#9654;</b><span>Endless map</span></a>
<a href="../../articles/assets/poc/poc_driving_traffic/01_dashcam_occlusion.mp4"><img src="../thumbs/all/poc_driving_traffic.jpg" alt="Traffic, blind spots" loading="lazy" width="200" height="200"><span id="a-poc-driving-traffic"></span><b>&#9654;</b><span>Traffic, blind spots</span></a>
<a href="../../articles/assets/poc/poc_driving_decisions/01_decisions_mirrors_ambulance.mp4"><img src="../thumbs/all/poc_driving_decisions.jpg" alt="Decision scenes" loading="lazy" width="200" height="200"><span id="a-poc-driving-decisions"></span><b>&#9654;</b><span>Decision scenes</span></a>
<a href="../../articles/assets/poc/poc_driving_lateral/01_lateral_dashcam.mp4"><img src="../thumbs/all/poc_driving_lateral.jpg" alt="Lateral motion" loading="lazy" width="200" height="200"><span id="a-poc-driving-lateral"></span><b>&#9654;</b><span>Lateral motion</span></a>
<a href="../../articles/assets/poc/poc_driving_humanoids/03_humanoids_crossing.mp4"><img src="../thumbs/all/poc_driving_humanoids.jpg" alt="Humanoid crossing" loading="lazy" width="200" height="200"><span id="a-poc-driving-humanoids"></span><b>&#9654;</b><span>Humanoid crossing</span></a>
<a href="../../articles/assets/poc/poc_driving_crossing/01_crossing_dashcam.mp4"><img src="../thumbs/all/poc_driving_crossing.jpg" alt="Level crossings" loading="lazy" width="200" height="200"><span id="a-poc-driving-crossing"></span><b>&#9654;</b><span>Level crossings</span></a>
<a href="../../articles/assets/poc/poc_driving_pass/01_overtake_dashcam.mp4"><img src="../thumbs/all/poc_driving_pass.jpg" alt="Overtaking" loading="lazy" width="200" height="200"><span id="a-poc-driving-pass"></span><b>&#9654;</b><span>Overtaking</span></a>
</div>
</details>

<details class="vall" open><summary><b>Mathematical pictures</b> (7)</summary>
<div class="vg vs">
<a href="../../articles/assets/poc/poc_one_stroke_epicycles/07_epicycles.gif"><img src="../thumbs/all/poc_one_stroke_epicycles.jpg" alt="Epicycle drawing" loading="lazy" width="200" height="200"><span id="a-poc-one-stroke-epicycles"></span><b>&#9654;</b><span>Epicycle drawing</span></a>
<a href="../../articles/assets/poc/poc_complex_plane_fields/01_rational.png"><img src="../thumbs/all/poc_complex_plane_fields.jpg" alt="Complex plane" loading="lazy" width="200" height="200"><span id="a-poc-complex-plane-fields"></span><span>Complex plane</span></a>
<a href="../../articles/assets/poc/poc_theorems_as_pictures/01_apollonian.png"><img src="../thumbs/all/poc_theorems_as_pictures.jpg" alt="Theorems as gates" loading="lazy" width="200" height="200"><span id="a-poc-theorems-as-pictures"></span><span>Theorems as gates</span></a>
<a href="../../articles/assets/poc/poc_beats_fringes_and_screens/01_membrane.png"><img src="../thumbs/all/poc_beats_fringes_and_screens.jpg" alt="One beat" loading="lazy" width="200" height="200"><span id="a-poc-beats-fringes-and-screens"></span><span>One beat</span></a>
<a href="../../articles/assets/poc/poc_what_a_picture_cannot_check/01_rk4.png"><img src="../thumbs/all/poc_what_a_picture_cannot_check.jpg" alt="Beyond pictures" loading="lazy" width="200" height="200"><span id="a-poc-what-a-picture-cannot-check"></span><span>Beyond pictures</span></a>
<a href="../../articles/assets/poc/poc_illusions_and_perpetual_drawing/14_loop.gif"><img src="../thumbs/all/poc_illusions_and_perpetual_drawing.jpg" alt="Endless drawing" loading="lazy" width="200" height="200"><span id="a-poc-illusions-and-perpetual-drawing"></span><b>&#9654;</b><span>Endless drawing</span></a>
<a href="../../articles/assets/poc/poc_calipers_under_illusion/01_caliper_on_cafe_wall.png"><img src="../thumbs/all/poc_calipers_under_illusion.jpg" alt="Calipers vs illusions" loading="lazy" width="200" height="200"><span id="a-poc-calipers-under-illusion"></span><span>Calipers vs illusions</span></a>
</div>
</details>

</section>

<a id="viewers-more"></a>
## Try it yourself (more)

<div class="vc vv"><a class="vvi" href="../viewers/poc_lidar_terrain_change.html?lang=en"><img src="../thumbs/poc_lidar_terrain_change.jpg" alt="LiDAR terrain change" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_lidar_terrain_change.html?lang=en">LiDAR terrain change</a></div><p>Plain differencing makes the whole unchanged block look 0.183 m lower. Correct it and only the real change is left.</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_template_tracking.html?lang=en"><img src="../thumbs/all/poc_template_tracking.jpg" alt="Template tracking" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_template_tracking.html?lang=en">Template tracking</a></div><p>Even after it switches to a look-alike object, the tracker keeps reporting 'found'.</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_thermography_ndt.html?lang=en"><img src="../thumbs/all/poc_thermography_ndt.jpg" alt="Pulse thermography depth" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_thermography_ndt.html?lang=en">Pulse thermography depth</a></div><p>Cutting the fit window from 25 s to 4 s shrinks the worst depth error among the 8 small flaws from +612 % to −14 %. The cause was the choice of window, not the physics.</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_grating_interferometry.html?lang=en"><img src="../thumbs/all/poc_grating_interferometry.jpg" alt="Talbot carpet and grating X-ray images" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_grating_interferometry.html?lang=en">Talbot carpet and grating X-ray images</a></div><p>In absorption the crack's contrast-to-noise ratio is only 1.34; in dark field it rises to 13.5, and turning the grating even reveals the fibre direction.</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_phase_measuring_deflectometry.html?lang=en"><img src="../thumbs/poc_phase_measuring_deflectometry.jpg" alt="Micron dents in a mirror image of stripes" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_phase_measuring_deflectometry.html?lang=en">Micron dents in a mirror image of stripes</a></div><p>In a photograph the signal is 0.17 times the noise and nothing shows; in the curvature map built from the mirror image of stripes, a dent 1 µm deep stands 57 times above the noise.</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_asteroid_curvature.html?lang=en"><img src="../thumbs/poc_asteroid_curvature.jpg" alt="How sharply an asteroid&#x27;s surface bends" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_asteroid_curvature.html?lang=en">How sharply an asteroid's surface bends</a></div><p>Curvature computed from the points of a real asteroid, with ridges and boulder edges shown in colour. The ruler is checked first on a sphere whose answer is known.</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_focus_stacking.html?lang=en"><img src="../thumbs/poc_focus_stacking.jpg" alt="Focus stacking" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_focus_stacking.html?lang=en">Focus stacking</a></div><p>Raising the f-number brings the focus-stacked image closer to the true texture</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_interferometry_step.html?lang=en"><img src="../thumbs/poc_interferometry_step.jpg" alt="White-light steps" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_interferometry_step.html?lang=en">White-light steps</a></div><p>More noise widens the step error in white-light interferometry</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_compound_eye.html?lang=en"><img src="../thumbs/poc_compound_eye.jpg" alt="Fly compound eye" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_compound_eye.html?lang=en">Fly compound eye</a></div><p>Higher per-view SNR brings the compound-eye image closer to its noise-free image</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_ct_void_morphology.html?lang=en"><img src="../thumbs/poc_ct_void_morphology.jpg" alt="Joint voids (CT)" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_ct_void_morphology.html?lang=en">Joint voids (CT)</a></div><p>Raising the threshold expands the segmented voids and increases their volume fraction</p></div></div>

<div class="vc vv"><a class="vvi" href="../viewers/poc_active_contours.html?lang=en"><img src="../thumbs/poc_active_contours.jpg" alt="Active contours" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="../viewers/poc_active_contours.html?lang=en">Active contours</a></div><p>More iterations bring the GVF contour closer to its final shape</p></div></div>

<a id="exhibit-details"></a>
## Details of the exhibits on the main page (full text)

<a id="d-poc-industrial-oct"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../../articles/assets/poc/poc_industrial_oct/story.en.gif" alt="Paint layer thickness without cutting (industrial OCT)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">Paint layer thickness without cutting (industrial OCT)</a></div>
<p class="vbrief">Paint and film layers are seen in depth without cutting. <button type="button" class="vq" data-ask="poc_industrial_oct" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Paint layer thickness without cutting (industrial OCT)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Paint and film layers are seen in depth without cutting. Clear coats measured from public raw spectra of car paint agree with microscope readings of the same panels within 3.6 µm. Matching the paper's OCT only reproduces the same data, and layers too thin to separate get no value.

- Optical coherence tomography sees the layer stack of paints, conformal coatings, adhesive layers and multilayer films, and voids and delaminations inside them, without cutting. Thirteen new ops (`octscan`, category `oct` of `opsoptics`): closed-form design numbers before measuring, interferogram simulators driven by the material table, k-linearisation, dispersion compensation and estimation, A- and B-scans, layer thickness through the group index (refusing layers that cannot be separated), boundary tracing, surface flattening and an entry point for raw spectra.  **Real data: public raw spectra of automotive paint panels (CC BY 4.0) processed with Fullseye ops alone give clear-coat thicknesses within 3.6 µm of the microscope measurements of the same panels (the independent truth). They are within 1.5 µm of the paper's OCT values, but those come from the same raw spectra processed with the same group index 1.56, so that agreement is a reproduction of the processing, not an independent check. The paper does not say which panel is which table row; the assignment was inferred as the permutation (of 4!) whose clear coats are closest to the paper's OCT (the runner-up is 28.9 µm worse in summed difference), which flatters the OCT comparison. The paper's OCT reads 0.9-3.5 µm thinner than the microscope and tracks it, so the microscope comparison rests on the same assignment and is slightly flattered too (the runner-up is 28.9 µm away, so the assignment itself is robust). The indices 1.56 / 1.64 are borrowed terahertz-band values, so absolute thickness carries that uncertainty (separated on 2026-11-13 after a review independent of the author). Base coats within 2.3 µm of the microscope for three of four panels (one is 7.6 µm off and unresolved), a refusal under the white base coat, and an autocorrelation ghost lying flat at the clear coat's optical thickness. Synthetic: thickness through the group index within 0.04 µm of the truth, SNR, roll-off and dispersion broadening matching the closed forms, refusal below 1.4 point-spread widths, a coating-thickness map and void/delamination detection. Where the numbers come from: the real-data chapter uses the bundled raw spectra, so CI prints the same values (an independent rerun on 2026-11-13 matched); the synthetic numbers come from the full run, and CI's reduced run sweeps fewer points.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_industrial_oct.py)

- Fullseye ops used: `glass` · `material_optical_constants` · `oct_ascan` · `oct_bscan` · `oct_bscan_boundaries` · `oct_bscan_flatten` · `oct_bscan_simulate` · `oct_design` · `oct_dispersion_broadening` · `oct_dispersion_compensate` · `oct_dispersion_estimate` · `oct_from_spectra` · `oct_interferogram` · `oct_k_linearize` · `oct_layer_thickness`

- Terms: OCT — A non-contact method that uses low-coherence interference to measure depth-resolved reflectivity and form cross-sectional images.

</details>
</div>
</div>

<a id="d-poc-phase-measuring-deflectometry"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../../articles/assets/poc/poc_phase_measuring_deflectometry/story.en.gif" alt="A dent invisible in a diffusely lit photo appears in a fringe mirror image (synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">A dent invisible in a diffusely lit photo appears in a fringe mirror image (synthetic)</a></div>
<p class="vbrief">A very shallow dent in glossy paint barely shows in a photograph under diffuse light. <button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: A dent invisible in a diffusely lit photo appears in a fringe mirror image (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A very shallow dent in glossy paint barely shows in a photograph under diffuse light. Projecting fringes on a screen facing the surface and reading how their mirror image bends gives curvature, and a planted dent 3 µm deep stands out. This is a synthetic scene, and photographs under oblique light were not compared.

- A dent a few micrometres deep in a glossy surface (a painted car panel, a cover glass) is all but invisible in a lit photograph, because a mirror only shows the light. Put a screen in front of the surface, show phase-shifted fringes and photograph their mirror image: a tilt of 1e-3 rad moves the reflected point 0.6 mm on a screen 30 cm away. Six new ops (`deflectometry`, category `deflectometry` of `opsspecular`): the rig, the screen pattern, the forward render (height field to fringe mirror image, with a diffuse fraction, scatter, the back reflection of glass, aperture-integrated focus and noise), phase to normals (via `match3d.normal_from_reflection`), slope to curvature (one derivative, no integration) and the closed-form sensitivity.  **On a painted panel with 3 µm and 1 µm dents, 0.8 µm waviness and 0.12 µm polishing marks the photograph's defect signal peaks at 0.00066 (0.17 of one 8-bit step) while the curvature map shows the dents at SNR 110 and 57, and the integrated depth is within 0.5 % of the truth. Phase noise matches sqrt(2/N) sigma/b at 1.00 and slope noise is 0.67 of `sigma_u`/(2d), the sqrt(4/9) of bilinear resampling. Where it breaks: lifting the part by 0.3 mm adds the apparent tilt dz sin(theta)/d (to 0.1 %) and a 388 m bowl while the dent depth moves 0.7 %; a 2 % screen-distance error makes dents 2.3 % shallower; a 1 µm dent survives a diffuse fraction of 0.85 and fringe orders start to jump at 0.9; on uncoated cover glass the back-surface light is bent the other way by the dent's wedge, so the slope sensitivity shrinks to the closed-form 0.246 (measured 0.246) and dents look a quarter as deep; with an 8 mm aperture, focusing on the surface leaves 0.60 of the fringe amplitude and focusing on the screen leaves 0.52 of the depth. Nothing learned, nothing calibrated, 22 gates. Where the numbers come from: the synthetic chapters; this PoC has no reduced version, so CI runs the same code (an independent rerun on 2026-11-13 reproduced SNR 110 / 57). In CI the real-data chapter (a plate struck by a hammer) reads the record of a local run.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_phase_measuring_deflectometry.py)

- Fullseye ops used: `absolute_phase` · `deflectometry_phase_to_slope` · `deflectometry_render` · `deflectometry_rig` · `deflectometry_screen_pattern` · `deflectometry_sensitivity` · `fresnel_dielectric` · `integrate` · `sfp_height` · `slope_to_curvature` · `text_box` · `wrapped_phase`

</details>
</div>
</div>

<a id="d-poc-thin-film-reflectometry"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../../articles/assets/poc/poc_thin_film_reflectometry/story.en.gif" alt="Reading oxide thickness from micrograph colours" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">Reading oxide thickness from micrograph colours</a></div>
<p class="vbrief">Oxide thickness on silicon can be read from interference fringes and colours in reflected light. <button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Reading oxide thickness from micrograph colours">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Oxide thickness on silicon can be read from interference fringes and colours in reflected light. Read per pixel from a real micrograph published by others, the central value was 87.4 nm. That is about a tenth below the reference derived from the paper, and the camera's colour sensitivity is unknown.

- Five ops (`filmoptics`, category `film` of `opsoptics`) measure the thickness of SiO₂ on silicon from the interference fringes of its reflectance; films and substrates are keys of the material table. The core is scoring on other people's measured data (both CC BY 4.0). In the microspectroscopy of Schwarz et al. (2024) the measured reflectance of bare silicon agrees with the table's silicon to 0.4 % (median); a normal-incidence fit gives 92.9 nm against the 98.5 nm reference (−5.7 %), and choosing the NA by the residual (0.5) gives 95.8 nm (−2.7 %); the coverage of the measurement spot is read back over 11 spectra with a mean error of 0.6 points. From the real colour micrograph of the same sample, a white balance on the bare silicon alone gives a per-pixel thickness map with a median of 87.4 nm (−11 %, camera sensitivities unknown). With the low-cost spectrometers of Sánchez-Arriaga et al. (2023) the 476.3 nm standard is within 2 % in all five spectra; the 198.7 nm standard reads a median of 6.6 % thick, and in one spectrum the best candidate is 51 nm while the right value is the second candidate. The FFT method flags the 98 nm film as unreliable (closed-form limit 554 nm). Synthetic chapters: Airy agreement 3e-15, fringe count within one, FFT limit 538 nm closed form versus 525 nm measured, closed-form biases for wrong index, angle and NA, 59 % hue agreement with the published colour chart in the first three orders (a weak gate), and a modelled wafer (radial comet to the edge, edge bead, off-centre rings, each tied to the literature or labelled a model) mapped within 0.17 nm RMS by a 31-band camera while 14 % of RGB pixels keep several candidates. Nothing learned, 41 gates (the four real-data numbers 87.4 nm, 92.9 nm, 95.8 nm and 0.6 points are also gated for reproduction within ±0.05, half the published last digit, apart from the loose physical gates; the run-to-run spread measured zero; added on 2026-11-15 after an outside review). Where the numbers come from: the real-data numbers (bundled data) come out the same in CI's reduced run (an independent rerun on 2026-11-13 reproduced -5.7 % and -11 %); the synthetic numbers come from the full run. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thin_film_reflectometry.py)

- Fullseye ops used: `annotate_colorbar` · `blackbody_spectrum` · `film_color` · `film_thickness_fft` · `film_thickness_fit` · `film_thickness_map` · `multilayer_reflectance` · `spectrum` · `text_box` · `thinning`

</details>
</div>
</div>

<a id="d-poc-registration-basin"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../../articles/assets/poc/poc_registration_basin/story.en.gif" alt="ICP's basin shrinks on real depth" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">ICP's basin shrinks on real depth</a></div>
<p class="vbrief">On a measured part and a synthetic bracket, we tested how far registration can start and return to the same endpoint. <button type="button" class="vq" data-ask="poc_registration_basin" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: ICP&#x27;s basin shrinks on real depth">?</button></p>
<details markdown="1">
<summary>Details</summary>

- On a measured part and a synthetic bracket, we tested how far registration can start and return to the same endpoint. Across seeds and crossing rules, success halved up to 31.5 degrees earlier than with all-around points. The endpoint is off the truth, so this measures recovery range, not pose accuracy.

- On a real part from the public T-LESS set (part 22, 26 structured-light depth frames, CC BY 4.0), we counted, over a sweep of initial rotations, how often ICP (iterative closest point) returns to where ICP started from the truth ends up (the "floor"). All-around model points, one-sided model points and measured depth are compared under the same criterion, and the video overlays the model in the currently estimated pose on the real photograph. Success falls below half 7.9 to 31.5 degrees earlier with measured depth than with all-around points (point-to-plane; the range covers 3 ways of reading the crossing and 5 random seeds, and measured depth is narrower in every one). But with measured depth, 4 to 27 % of trials started only 15 to 30 degrees off stop 3 to 20 degrees from the floor (0 % all around and one-sided): that part is scatter of the end point, not the edge of the basin. Counting only errors of 20 degrees or more as failures, the 50 % angles of one-sided points (58.3 to 66.0 degrees) and measured depth (58.3 to 67.5 degrees) overlap. The floor is not the truth: it is a median 5.3 degrees from it (only 4 % within 3 degrees of the truth), so this compares how far ICP can recover, not pose accuracy. Fine angle ranges move by a few degrees with the random stream. On the synthetic bracket, with no translation offset, success drops below 50 % at 90 degrees for point-to-point and 120 degrees for point-to-plane. With the global method a sphere converges in appearance in 16 of 16 trials with the wrong pose — undetectable from the residual. Where the numbers come from: the synthetic run of this PoC, with a gate comparing the headline numbers against their record. The real-data numbers were re-measured on local data on 2026-11-15 and matched the record; CI has no data and checks only the shape of that record. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py)

- Fullseye ops used: `axes_frame` · `axes_transform` · `depth_to_points` · `estimate_normals` · `farthest_point_sampling` · `find_surface_pose` · `plot_series` · `text_box` · `ticks`

- Terms: ICP — A registration method that alternates nearest-point correspondence with rigid-transform estimation between two point clouds.

</details>
</div>
</div>

<a id="d-poc-hyperspectral-foreign-matter"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../../articles/assets/poc/poc_hyperspectral_foreign_matter/story.en.gif" alt="Finding foreign objects on pork belly with near-infrared spectral imaging" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">Finding foreign objects on pork belly with near-infrared spectral imaging</a></div>
<p class="vbrief">Public real images were used as near-infrared spectral data to classify debris lying on pork belly. <button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Finding foreign objects on pork belly with near-infrared spectral imaging">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Public real images were used as near-infrared spectral data to classify debris lying on pork belly. Scored per pixel on separate captures, most of it was detected at 1.1 % false alarms. With fewer bands the false alarms grew, and that a colour camera fails on same-coloured matter is shown only on synthetic data.

- Two public hyperspectral datasets (both CC BY 4.0; fetched and cached, not committed) are classified with Fullseye's ops (`read_envi`, `spec_continuum_removal`, `spec_angle_mapper`, `spec_band_selection_fisher`) and scored against their own labels. Shredded plastics, six classes (RODARE 3390, a 400–2500 nm spectral camera): continuum removal + SAM reaches a mean class recall of 0.816 (0.439 on raw reflectance — dark flakes lose to additive baselines). A library from a separate scan of reference samples separates PP / PET / PE at 0.878; this PoC's material-table physics alone gives 0.628 (chance 0.333). Black plastic reflects 0.03 with a C-H trough one sixth as deep. The test header still carried 450 fwhm values for 360 bands and the fail-closed reader refused it; the wavelength labels were verified on the polymer troughs and only fwhm was fixed in a copy.  **Foreign objects on pork belly, ten classes (Zenodo 17242553, an InGaAs line-scan spectral camera): split by capture, 656k test pixels; SAM gives AUC 0.92 with 10 % false alarms, LDA on all 184 bands detects 0.92 at 1.1 % false alarms, six Fisher bands give 2.1 % and three give 23 % — three bands sufficed in simulation but not on real data. The simulation (material absorption bands, Kubelka–Munk, halogen × fused-silica lens × InGaAs; eight new ops) covers the failure modes: colour-matched foreign matter at RGB AUC 0.48, kernels at 12 % moisture 98 % rejected, a 200 K lamp drift after the white reference 49 %, and carbon black at 1 wt % burying PP vs PE in single-pixel noise. The gap between simulated 1.000 and real 0.82–0.92 is the size of the inverse crime. Parameters were checked against primary sources (USGS spectra, papers, datasheets): PE band strengths cut 2–3x, PET's two deepest bands added, and the table's water k switched to Segelstein 1981. Where the numbers come from: the real-data figures are the record of a local run on 2026-10-15; CI has no data and prints the record (an independent rerun on local data on 2026-11-13 matched).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_hyperspectral_foreign_matter.py)

- Fullseye ops used: `carbon_black_absorption` · `hyperspectral_band_weights` · `hyperspectral_capture` · `ingaas_photodiode_qe` · `kubelka_munk_reflectance` · `material_nir_absorption` · `median` · `nir_model_info` · `spectral_reflectance_from_material` · `text_box`

- Terms: SAM — A classifier that compares spectra by the angle between their vectors, making it invariant to a common multiplicative scale.

</details>
</div>
</div>

<a id="d-poc-cad-scan-deviation"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../../articles/assets/poc/poc_cad_scan_deviation/story.en.gif" alt="The alignment decides where a part looks out of tolerance: CAD versus scan (synthetic)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">The alignment decides where a part looks out of tolerance: CAD versus scan (synthetic)</a></div>
<p class="vbrief">Aligning a scan to its design absorbs part of the deviation and moves where it looks out of tolerance. <button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: The alignment decides where a part looks out of tolerance: CAD versus scan (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Aligning a scan to its design absorbs part of the deviation and moves where it looks out of tolerance. On a part with a known warp, a reading 121 µm deep appears at the centre where the true deviation is tiny. This is synthetic, and a point-sampled design shows out-of-tolerance edges even without a defect.

- An analytic machined part carries a known local dent, a bow and a wear band, all applied as exact displacements along the surface normal, and the scan is synthesized with a known pose, noise and one-sided occlusion. After alignment the signed deviation and the out-of-tolerance area show that the local dent is diluted by only 3.7 %, while a 121 um dent appears at the centre of the part where the truth is just 1.2 um (closed form predicts -120 um).  **What survives depends on how much the defect resembles the six rigid-body degrees of freedom; along the edges the nearest neighbour jumps to the adjacent face, producing 66.5 mm^2 of false out-of-tolerance area even in a defect-free control. Where the numbers come from: synthetic; this PoC has no reduced version, so CI runs the same code (an independent rerun on 2026-11-13 reproduced -121.1 µm and 66.5 mm^2).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cad_scan_deviation.py)

- Fullseye ops used: `box_sdf` · `chamfer_distance` · `color_bar` · `esdf` · `estimate_normals` · `estimate_oriented_normals` · `face_areas` · `gicp` · `hausdorff_distance` · `icp_point2plane` · `icp_point2point_3d` · `query_distance` · `register_fpfh` · `sphere_sdf` · `text_box` · `voxel_grid_downsample`

</details>
</div>
</div>

<a id="d-poc-fourier-ptychography"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../../articles/assets/poc/poc_fourier_ptychography/story.en.gif" alt="A 4x objective matches a coherently lit 20x (Fourier ptychography, synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">A 4x objective matches a coherently lit 20x (Fourier ptychography, synthetic)</a></div>
<p class="vbrief">A low-power objective sees a wide field but misses fine detail. <button type="button" class="vq" data-ask="poc_fourier_ptychography" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: A 4x objective matches a coherently lit 20x (Fourier ptychography, synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A low-power objective sees a wide field but misses fine detail. On a synthetic chart, images lit from many angles and joined in frequency space matched a 20x objective under single-colour parallel light. Under ordinary light that objective still resolves finer, and too little illumination overlap returns no answer.

- In a synthetic setup (apart from chapter R, every image is taken by `fp_capture` from a synthetic chart), a set of images taken through a low-magnification objective under LED illumination from many angles is stitched in frequency space, and the resolution and phase are recovered by iterative phase retrieval. Six ops (`fourierptycho`, category `fpm` of `opsoptics`): closed-form design numbers before measuring (synthetic NA, cut-off period, pupil overlap, LED count, sampling, LEDs on the bright-/dark-field boundary), a USAF target, a capture simulator (noise, aberrations, LED misalignment, reflective heights), an entry point for measured data, a reconstruction with joint pupil recovery and LED position correction that returns its convergence history, stop reason and synthetic NA and refuses unless it converges, and an element-by-element USAF read-out. With a 4x / NA 0.1 objective and 13 x 13 LEDs (synthetic NA 0.424) one image resolves G7 E4 (5.53 um; closed form 5.32 um) and FP resolves G9 E5 (1.22 um; closed form 1.25 um), the same element as a 20x / NA 0.40 objective under single-colour parallel light (`coherent_image`). Compared with ordinary (incoherent) illumination instead (`pupil_blur`, read in intensity), a 20x / NA 0.40 resolves G9 E6 (1.06 um, the finest element on the chart), finer than FP (G9 E5 also when FP is read in intensity), and a 4x resolves G8 E2 (3.49 um), so the gain between ordinary-illumination images is 2.9 times (4.5 times between coherent ones). The wide field is a closed-form argument and is not drawn (with the same camera a 20x sees 1/25 of the 4x area). Phase within 0.13 rad rms of the band-limited truth; reflective 20-40 nm steps within 4.0 nm rms. Lowering the pupil overlap from 64 % to 7 %, 43 % and above converge while 32 % and below are refused as non-unique or out of iterations. The disagreement between the two starts grows as a slope, not a step (0.041 at 64 %, 0.171 at 7 %), and the acceptance threshold of 0.08 was placed between 39 % and 32 % of this very sweep, so the boundary bracketing the published 35 % minimum is not an independent confirmation. The residual alone cannot tell (18 % overlap has a smaller residual than 64 %). Pupil aberrations of 0.12 waves rms are recovered to 0.005 waves. An LED array offset of (0.6, -0.4) mm, 1 deg and 1.5 mm is read back as (0.62, -0.36) mm, 0.93 deg and 1.25 mm, but after the correction the phase of the two starts still differs by 0.189 and the own gate of `fp_reconstruct` refuses the reconstruction (the amplitudes agree to 0.047). Flipping the sign of k yields the phase-conjugate image with the same residual. On public FP data of a USAF target (2x / NA 0.1; GPL 2.0, so not shipped; it runs only in a full run when the data are present, never in CI) FP resolves G9 E3 (1.55 um) against the closed-form 1.60 um from the published set-up; a single raw image resolves G7 E3 (6.20 um). That is one local run, the element positions were read by hand from the reconstruction, and the modulation of G9 E3 (the smaller of the two directions) is 0.12, close to the threshold of 0.1.  **Where the numbers come from: the synthetic chapters come from the full run. CI's reduced run (a 256-pixel grid, fewer elements and sweep points) gives G7 E5 (4.96 um) for one 4x image, 0.11 rad for the phase error and (0.60, -0.40) mm, 1.04 deg and 1.31 mm for the LED read-back (refused with a phase disagreement of 0.145). A gate compares the headline numbers with their record. Nothing learned, nothing calibrated, 33 gates (+4 with the real data).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fourier_ptychography.py)

- Fullseye ops used: `coherent_image` · `fp_capture` · `fp_design` · `fp_element_contrast` · `fp_reconstruct` · `fp_stack_from_images` · `fp_usaf_target` · `pupil_blur`

</details>
</div>
</div>

<a id="d-poc-itof-multifreq"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../../articles/assets/poc/poc_itof_multifreq/story.en.gif" alt="Where indirect ToF depth breaks (synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">Where indirect ToF depth breaks (synthetic)</a></div>
<p class="vbrief">An indirect ToF camera measures distance from the phase delay of modulated light. <button type="button" class="vq" data-ask="poc_itof_multifreq" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Where indirect ToF depth breaks (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- An indirect ToF camera measures distance from the phase delay of modulated light. On synthetic signals, combining three frequencies keeps the distance unambiguous out to 18.7 m. Multipath and object edges make the distance jump without any warning.

- Continuous-wave indirect time of flight (modulated light, correlation sampled at four phase steps) taken from raw buckets to depth and into its failure modes. Eight new ops (`itof`, category `itof` of `opsoptics`): a capture model with shot noise, ambient light, extra paths and pixel-aperture mixing; phase, amplitude and offset; the closed-form noise budget; multi-frequency unwrapping by exhaustive maximum-likelihood hypotheses, `residue_crt` or the two-frequency beat; a wrong-order probability bound; two-path separation by matrix pencil; a flying-pixel mask; and cyclic-error correction. Depth noise matches c/(4πf)·√((B+σ_r²)/2)/A to 0.999-1.029 over 11 conditions with SNR ≥ 3, and Lange's formula exactly. 16/80/120 MHz is unambiguous to 18.7 m; the wrong-order rate is 0.116 at σ_φ = 0.33 rad (union bound 0.132). On the same raw signal `residue_crt` gives 0.1161, on par with maximum likelihood, because it now picks its anchor the Wang-Xia way (the band with the smallest noise variance); anchoring on 16 MHz, as before the fix, gave 0.556. With 80/100/120 MHz, shelves beyond 7.5 m silently fold to near range. A box under packaging film is pulled forward at one frequency (matching `tof_multipath_phase`); an 8-frequency matrix pencil (20-160 MHz) recovers every pixel to 2 cm at 0.8 m separation but nothing at 0.2 m or less. A room corner reads 8-99 mm too far everywhere, matching the one-bounce transport to 1e-15 m. The mask flags 97 % of the pixels floating off box edges and removes 0.03 % of step-free pixels. The ±84.8 mm square-wave cyclic error matches atan(u/(1−u)) and inverts to the 2.1 mm noise floor. Sunlight at 50 times the signal raises far wrong-order errors from 12 % to 93 %. Direct ToF on the same tabletop neither floats edges nor shifts under the film.  **On public raw sensor data (3 frequencies × 3 steps; Lawin, Forssén, Ovrén, ECCV 2016; Zenodo; CC BY 4.0) jumps over 30 cm are 0.131 for maximum likelihood and 0.131 for `residue_crt` (10-frame average; 0.293 before the anchor fix); discarding low-margin pixels keeps 68 % at 0.020. Nothing learned; calibrated only by 16 rail points and the left half of the real data; 30 gates. Where the numbers come from: the real-data figures (public raw data) are the record of a local run written in the PoC's docstring; CI does not fetch the data, and they were not rechecked on 2026-11-13 because the data were not at hand. The synthetic chapters passed 27 gates in a reduced run as in CI (2026-11-13).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_itof_multifreq.py)

- Fullseye ops used: `itof_noise_budget` · `itof_unwrap_error_rate` · `itof_capture` · `itof_phase_amplitude` · `itof_unwrap_multifreq` · `tof_multipath_phase` · `itof_multipath_separate` · `groove_profile` · `transport_matrix_radiosity` · `form_factors_2d` · `tof_transport_depth` · `itof_flying_pixel_mask` · `itof_wiggling_correct` · `dtof_cube_simulate` · `dtof_cube_depth` · `apply_cmap` · `render_points_frame` · `annotate_figure_grid`

</details>
</div>
</div>

<a id="d-poc-telecentric-metrology"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../../articles/assets/poc/poc_telecentric_metrology/story.en.gif" alt="Magnification measured on public telecentric images agrees with the paper within the paper's own spread" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">Magnification measured on public telecentric images agrees with the paper within the paper's own spread</a></div>
<p class="vbrief">In one image, a stepped part looks larger where it is nearer through an ordinary lens. <button type="button" class="vq" data-ask="poc_telecentric_metrology" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Magnification measured on public telecentric images agrees with the paper within the paper&#x27;s own spread">?</button></p>
<details markdown="1">
<summary>Details</summary>

- In one image, a stepped part looks larger where it is nearer through an ordinary lens. The magnification measured on public real images from a telecentric lens agrees with the paper, whose own values spread by ±0.25 %, so the match is not read as finer. Ring centres on a tilted plate that do not drift are evidence.

- The lead chapter measures the paper's raw telecentric images (Stark et al., Sci. Rep. 15, 28690, 2025, CC BY 4.0) with Fullseye's metrology ops and checks them against the paper: a family of ellipses sharing one centre and shape, fitted to the eight rings of an alignment plate (1 mm spacing) tilted by 29.5°, gives 252.13 ± 0.04 px/mm (statistical fit error only) along the major axis, +0.05 % from the paper's K1 = 252.0 px/mm (the paper's own K1 and K2 spread by ±0.25 %, so the match is not read as finer than that; the 1 mm spacing is nominal). That the fitted ellipses sit on the line centres was also counted with a reading independent of the measuring lines (the half-maximum midpoint of the brightness profile along the ellipse normal): at most 0.99 px per ring in the median (0.046 % of the outermost semi-major axis; the lines are 30-45 px wide at half maximum). That 0.046 % is a systematic difference of the same order as the +0.05 % match and is not included in the ± 0.04. Where a line enters the shadow or the image border it is locally off by up to 8.5 px, which is where the ellipse looks close to the line edge in the downscaled figure. The telecentric signature: the centres of the concentric rings on the tilted plate do not drift with r² (β = 0.0035 ± 0.0034 px/mm², where a 25 mm entocentric lens would give 1.40 and move the outer centre by 101 px), so the entrance pupil lies beyond 10.5 m. Fitting a free ellipse to each ring instead fails on the outer rings whose arcs are shadowed down to 36–180°. A 3D-printed resin sphere (nominal radius 2.5 mm) is not a usable reference: its outline radius moves 8 % with the threshold. The synthetic chapters that follow sweep the failure conditions. Die bonding and connector-pin inspection measure features at different heights in one image. An ordinary (entocentric) lens magnifies nearer faces more, so the same dimension reads differently above and below a step; a telecentric lens puts the stop at a focal point so the chief rays run parallel to the axis. Seven new ops (`telecentric`, category `telecentric` of `opsoptics`): the same BK7-class singlet (f = 100 mm) with only the stop moved (entocentric, object-side and bi-telecentric), the real chief ray found by aiming at the stop itself so it works with the entrance pupil at infinity (where `raytrace.chief_ray` stops), magnification versus height, the error across a step, defocus blur, vignetting and a pinhole camera at the entrance pupil for `render3d`. Moving the object 5 mm closer on a fixed image plane changes the magnification by +6.9 % for a 25 mm machine-vision lens at 75 mm, +1.7 % for the 100 mm entocentric lens and −0.013 % for the telecentric ones; the real rays agree with L/(L − Δz) to 7e-5, and refocusing does not help (m = −f/(s − f) moves by +2.6 %). Rendered through the three lenses, a 5 mm pin top reads 6.9 % too large with the short lens (closed form to 7e-4) and its reading moves 8.6 % over a 6 mm stroke; 2,053 pixels of the bore wall show and only 0.948 of the hole bottom is visible (circle-overlap closed form 0.949), while the bi-telecentric view sees the whole bottom and no wall. The parts are rendered with real material appearance (a brushed aluminium fixture plate, a gold-plated pin, a black moulded package with tinned leads; machining marks and metal colours from complex refractive indices, a clear-coat resin, shadows and ambient occlusion), and under coaxial, dome and low-angle ring lighting a circle metrology model applied to the rendered image reads the pin top within 0.33 % of the closed form, +8.3 to 8.4 % across a 6 mm stroke for the short lens and within ±0.16 % for the bi-telecentric one; at a coarser 47 µm per pixel the low-angle ring reading drifts by 2 % because the dark-field edge is weak. What remains: the singlet's pupil spherical aberration leaves 0.05° at 8 mm field (growing as h³) and 3 % distortion for the object-side design (0.005 % bi-telecentric); a stop shift moves the entrance pupil to −f²/δ as Newton's equation says (0.04 % at 0.5 mm field, 11.8 % more at 8 mm); a residual 0.1° shifts a point 9.2 µm across a 5 mm step (closed form 8.7 µm). The front lens sets the field: the 50 % point at 11.6 mm falls 0.8 mm short of the paraxial overlap because pupil aberration shifts and widens the bundle. The blur slope matches |m|·NA/√2 within 0.5 %, and NA 0.033 (the smallest that resolves 22 µm) caps the depth of field at 0.68 mm.  **A second implementation, the open-source optiland, gives the same chief-ray image height to 9e-8 mm (with the same index from a public glass catalogue, so it checks the tracing and aiming code). Nothing learned, nothing calibrated, 31 gates. Where the numbers come from: the real-image numbers come from a run on the fetched (cached) images, and CI without network prints the record (an independent rerun on cached images on 2026-11-13 reproduced 252.13 px/mm); the synthetic numbers come from the full run.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_telecentric_metrology.py)

- Fullseye ops used: `add_metrology_object_circle_measure` · `annotate_scale_bar` · `apply_metrology_model` · `blast_normals` · `cast_shadow` · `chief_ray` · `chief_ray_angle` · `clearcoat_shade` · `create_metrology_model` · `defocus_spot_vs_depth` · `finish_shade` · `gen_measure_rectangle2` · `glass_catalog` · `lens_equivalent_pinhole` · `lens_system` · `magnification_vs_depth` · `measure_pos` · `metal_mirror_rgb` · `micro_normals` · `paraxial_trace` · `telecentric_lens` · `telecentricity_error` · `text_box` · `tonemap_reinhard` · `trace_rays` · `vignetting_vs_field`

</details>
</div>
</div>

<a id="d-poc-virtual-sem-kv-cd-bse"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.en.gif" alt="Virtual SEM: the image changes with voltage (model scored against measured backscatter)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">Virtual SEM: the image changes with voltage (model scored against measured backscatter)</a></div>
<p class="vbrief">An SEM image is not a photo of the surface but a tally of electrons escaping after scattering in the solid. <button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Virtual SEM: the image changes with voltage (model scored against measured backscatter)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- An SEM image is not a photo of the surface but a tally of electrons escaping after scattering in the solid. A model that tracks each electron was checked against measured backscatter data for 7 elements. With no real images of known linewidth, the shift of the linewidth reading with beam energy stays inside the model.

- An SEM image is not a photograph of the surface: it is a tally of what comes out of the interaction volume of primary electrons scattering inside the solid. Eight new ops (`sem_electron_mc`, `sem_yield_curve`, `sem_se_universal_curve`, `sem_line_profile`, `sem_cd_measure`, `sem_image`, `sem_charging_series`, `sem_se_escape_fraction`) and the material-table op `material_electron_properties` build a Monte Carlo that tracks electrons one by one (Joy's single scattering, Browning's 1994 Mott fit for elastic scattering, the Joy-Luo stopping power), and the first three stages (backscatter coefficient, penetration, shape of the secondary-electron yield) are scored against outside values (a measured database, an empirical range formula, a universal curve). The line-width, W-contrast and charging stages have no outside ground truth and are results inside the model (the charging potential matches a closed form, not a measurement, and the headline 1 kV results rest on a backscatter coefficient that is not gated at 1 keV; rewritten on 2026-11-15 after an outside review). The backscatter coefficient for 7 elements (C to Au) at 5/10/20/30 keV falls inside the measured bands of Joy's database widened by a margin (the smaller of 0.04 absolute and 11 % relative plus three Monte Carlo standard errors: plus or minus 0.021 for carbon at 5 keV, where a flat 0.04 used to be loose); switching back to screened Rutherford fails for W and Au. The maximum penetration is 0.83 to 1.04 of the Kanaya-Okayama range and the depth grows as E^1.75 (Si) and E^1.52 (Au) against 1.67. The shape of the secondary-electron yield matches the Lin and Joy 2005 universal curve within RMS 0.076 for C to Ag, with Emax within -4 to +7 % of their table (not fitted); W and Au have heavier tails (SE2 dominates, unresolved). The user's guess that W on Si is invisible in SE but stands out in backscatter Z contrast holds only for flush W at 1 kV (SE +5 +/- 1 %, BSE +85 +/- 10 %, mean +/- SD over 8 seeds); at 5 kV SE shows it too (+80 %) because the SE2 made by exiting backscattered electrons carries Z. W buried 150 nm deep shows +3 % at 1 kV even in backscatter and +154 % at 20 kV (information depth). For CD-SEM, a PMMA line (40 nm at the base) with an 88 degree sidewall measures 39.03 +/- 0.10 nm at 1 kV and 39.89 +/- 0.03 nm at 20 kV by threshold (difference 0.86 +/- 0.04 nm): low voltage measures high on the sidewall (0.35 +/- 0.04), high voltage at the foot (0.04 +/- 0.01) (mean +/- SD over 8 seeds, the difference +/- its standard error; 1 kV measures higher in all 8). At 80 degrees the difference is small and reversed (0.15 vs 0.20, -0.05 with a standard error below 0.005, reversed in all 8 seeds), so this is no general rule. The Monte Carlo spread was added on 2026-11-13 after a review independent of the author: before, single-seed values moved between the reduced and full runs (1.1 vs 0.8 nm, 0.41 vs 0.33). The reduced run (250 electrons per point, 4 seeds) gives 1.01 +/- 0.16 nm. The two tables among the figures (linewidths, buried W) still show one of those 8 runs (39.1 / 39.9 nm at 88 degrees, +96 % backscatter for flush W at 1 kV), not the mean. A vertical sidewall reads wide at every voltage (+0.3 to +1.0 nm). Charging: at 0.5 kV (eta + delta > 1) the insulator charges positive, darkens and stops at the potential that solves eta + delta F(V*) = 1 by an independent bisection (to 2e-15 V); at 20 kV it keeps charging negative and brightens (phenomenological). A defect found on the way is kept on record: free paths were drawn in the starting material and walked straight through material boundaries, so a 0.01 nm Si cap changed W's eta from 0.425 to 0.329 (now truncated at the boundary, with a regression gate). No real-image chapter yet: no CC BY CD-SEM images with ground-truth line widths were found. Where the numbers come from: the full run (8 seeds, 900 electrons per point). CI's reduced run uses 4 seeds and 250 electrons per point, which moves the values a little (for example 39.02 ± 0.27 / 40.03 ± 0.19 nm for the 88-degree line width at 1 / 20 kV). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_virtual_sem_kv_cd_bse.py)

- Fullseye ops used: `material_electron_properties` · `sem_cd_measure` · `sem_charging_series` · `sem_electron_mc` · `sem_image` · `sem_line_profile` · `sem_se_escape_fraction` · `sem_se_universal_curve` · `sem_yield_curve` · `threshold`

</details>
</div>
</div>

<a id="d-poc-real-tum-rgbd-slam"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../../articles/assets/poc/poc_real_tum_rgbd_slam/story.en.gif" alt="Scoring frame-to-frame alignment on public RGB-D data: error 0.45-0.82 times a constant-velocity guess, depending on the outlier trimming each split selects (one 32-frame sequence)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">Scoring frame-to-frame alignment on public RGB-D data: error 0.45-0.82 times a constant-velocity guess, depending on the outlier trimming each split selects (one 32-frame sequence)</a></div>
<p class="vbrief">On one public desk depth sequence, frame-to-frame alignment was checked against motion-capture truth. <button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Scoring frame-to-frame alignment on public RGB-D data: error 0.45-0.82 times a constant-velocity guess, depending on the outlier trimming each split selects (one 32-frame sequence)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- On one public desk depth sequence, frame-to-frame alignment was checked against motion-capture truth. Error fell below no alignment, but the gain over a steady-speed guess hinged on outlier trimming and on which of 8 splits was used. Plane residuals in small windows grew with distance, but no square law was confirmed.

- From the real RGB-D data published by the Technical University of Munich (TUM) — `freiburg1_xyz`, a desk scene captured with a Kinect, CC BY 4.0, Sturm, Engelhard, Endres, Burgard and Cremers, IROS 2012 — we ship 32 depth images (every 5th of 798, about 5 s, 3.9 MB) byte-for-byte as distributed (SHA-256 pinned) and score two externally obtained truths. Trajectory (motion-capture truth): `depth_to_organized_points`, `normals_from_depth` and `occlusion_edges` make points and normals; 31 neighbouring pairs are aligned with `icp_point2plane`; the relative pose error against the truth is the RPE, and the chained positions after a rigid alignment give the ATE. Three baselines. Not aligning (identity) is the weakest: its RPE is just the size of the true motion and its ATE just the spread of the path (a chain that adds the mean true motion every step also gives 155.7 mm). So a constant-velocity baseline was added (reuse the previous pair's true relative pose, an oracle). ICP's `trim` (the fraction of far correspondences dropped) had four candidates, None / 0.1 / 0.2 / 0.3, picked on the first 15 pairs (0.2) and scored on the last 16: translation RPE 26.2 mm against 62.8 mm for not aligning (ratio 0.42), rotation 1.61 degrees against 3.69. That ratio is imprecise: 94 % of the second half's sum of squares comes from three pairs right after the split (pairs 16-18); without them it is 7.4 mm (median 7.9 mm), and a bootstrap over pairs gives a 95 % interval of 0.12 to 0.67 for the ratio. Against constant velocity (pairs 1-30): constant velocity 23.8 mm, ICP with trim 0.2 19.6 mm (0.82 times, about the same), trim 0.1 10.7 mm, default (no trim) 36.7 mm, not aligning 60.4 mm. ATE is 29.0 mm for ICP, 59.4 mm for the constant-velocity chain and 155.9 mm for not aligning (path 1.77 m, final drift 39.3 mm). The choice depends on the split: on the second half alone trim 0.1 is best at 13.4 mm, while the 0.2 picked on the first half gives 26.2 mm. Over eight splits the ratio to not aligning is 0.42 for first-to-second (trim 0.2), 0.11 second-to-first, 0.22 even-to-odd, 0.12 odd-to-even and 0.10, 0.27, 0.14 and 0.13 when scoring folds 1 to 4 of four (trim 0.1 in all seven), so the split used here is the worst (all values are in the splits table figure). The headline numbers depend on the split: the ratio 0.42 and '0.82 times constant velocity, about the same' come from the one first-to-second split that picked trim 0.2; with the trim 0.1 picked by the other seven, ICP is 0.45 times constant velocity over pairs 1-30 (10.7 mm vs 23.8 mm). Over all 31 pairs, trim 0.1 gives 10.6 mm and 0.2 gives 19.3 mm. Replacing the ROS default intrinsics with the nominal IR values moves the all-pairs RPE from 19.3 mm to 19.7 mm. Window residuals (not a noise measurement): plane-fit residuals (`fit_plane_3d`, along the depth axis) of 6,736 windows of 24 x 24 pixels, as medians per distance bin at Z = 0.66 / 0.80 / 0.98 / 1.19 / 1.42 / 1.73 / 2.86 m, are 1.40 / 1.75 / 2.46 / 3.48 / 3.53 / 3.62 / 13.26 mm, increasing monotonically. They mix sensor noise with disparity quantisation, relief inside the window and the window's physical width (wider when farther), so they neither support nor refute the Z-squared shape of Khoshelham and Elberink 2012, Eq. (7). The log-log slope up to 2 m is 0.90 to 1.31 depending on window size and bins (1.07 for 24 pixels and the standard bins, 1.41 over all bins). Quantising a noise-free tilted plane on a disparity grid estimated from the bundled depth values (step 0.00288 per metre, alignment 0.65) gives window residuals growing with slope 1.99 and explains 59-88 % of the measured median from 1.4 m outward (30-44 % nearer). With windows of 12 / 24 / 48 pixels the median at Z = 1 m is 1.77 / 2.46 / 5.22 mm, so it is not a window-independent sensor noise. Estimator check: a tilted plane with quantisation (1/5000 m) only gives 0.052 mm, and 3 mm of added noise comes back as 2.98 mm. Large planes taken from the whole image with `plane_segmentation` plus `euclidean_cluster` leave 8.77 mm at Z = 0.9-1.1 m (53 planes), 3.6 times the 2.46 mm of windows at the same distance, because they include the desk's relief and the way planes are picked. The paper's printed coefficient |m/(f b)| = 2.85e-5 and half-pixel disparity noise are as quoted, but its unit could not be confirmed from the text, so the absolute value is marked unconfirmed and is not used in any gate. There are 21 gates (all-zero, NaN and wrong-shape depth rejected, 71-77 % valid pixels, a floor on points, the truth sampling interval, and a mark that real data was read), set after seeing the results; six of them only compare against the weakest baseline (not aligning) and pass as a matter of course. The window gates 'increases monotonically' and 'far side at least 1.5 times the near side' pass for Z and for Z-squared alike and cannot exclude Z-squared. Limits: no dense depth truth, so absolute depth error is not measured; one sequence of 32 frames; no head-to-head with published SLAM systems; the extrinsics between the pose truth and the depth camera are not corrected; the chosen trim changes with the split; the RPE interval is about 0.17 s (not TUM's standard 1 s); and no comparison, not even of magnitude, is made with RPE values published for fr1/xyz (the interval and the every-5th-frame sampling differ from TUM's evaluation protocol, so they cannot be set side by side). Where the numbers come from: the bundled 32 frames, so CI's reduced run and the full run print the same values (only the timing differs). The ratio to no alignment spans 0.10-0.42 over 8 splits, while 0.12-0.67 is the 95 % bootstrap interval of the first-to-second split's ratio; they are different quantities. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_tum_rgbd_slam.py)

- Fullseye ops used: `depth_to_organized_points` · `normals_from_depth` · `occlusion_edges` · `icp_point2plane` · `fit_plane_3d` · `plane_segmentation` · `euclidean_cluster`

</details>
</div>
</div>

<a id="d-poc-good-sample-variation-model"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../../articles/assets/poc/poc_good_sample_variation_model/story.en.gif" alt="Flagging defects from good-part variation: the declared false-alarm rate fails on real images" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">Flagging defects from good-part variation: the declared false-alarm rate fails on real images</a></div>
<p class="vbrief">A classic inspection learns the usual per-pixel variation from good parts and flags what falls outside. <button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Flagging defects from good-part variation: the declared false-alarm rate fails on real images">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A classic inspection learns the usual per-pixel variation from good parts and flags what falls outside. Here the band is set by a false-alarm rate declared in advance and scored on 200 public real images. Alignment mattered more than the number of good parts, and the declared rate was not kept.

- The inspection classic, learning every pixel's usual value and spread from many good samples and flagging what leaves the band, as an op family whose band width is derived from a declared per-pixel false-alarm rate instead of being set by hand (five new varmodel_* ops plus four method-independent anomeval metrics). For normal good samples a new pixel's deviation follows a t prediction interval, so the band width is closed-form. False-alarm rates counted on synthetic good samples fall inside the binomial 4-sigma band for per-pixel std, one pooled variance, empirical-Bayes shrinkage (Smyth 2004) and median/MAD, and the pooled variance fails when the noise differs per pixel. With five good samples the std band is 9.4 sigma wide (the t4 tail); shrinkage brings it to 5.0 and lifts the detection of 5-sigma flaws from 0.13 to 0.52. A good set shifted by 1-2 px is refused; forced through, the band on edges grows 22-fold and misses every edge flaw, and registering by a 1/20-px Fourier shift brings it back to 1.07. With three of twenty "good" samples carrying the same flaw, std misses the real flaw there (0.00) while median/MAD finds it (0.98). On the public VisA pcb1 data (CC BY 4.0, 200 test images) the registered band reaches pixel AUROC 0.808 and AUPRO 0.678 against 0.705 and 0.460 unregistered; golden comparison scores a higher pixel AUROC (0.826) but a lower AUPRO (0.519).  **The declared 1e-3 false-alarm rate is not kept on real images (3.8 %), and recalibrating on held-out good images only reaches 2.4 %: a difference between the training and test captures remains that a translation cannot remove. A stochastic texture (DAGM 2007, CC BY 4.0) has no structure in its mean image, its alignment is reported as unobservable and detection is at chance (pixel AUROC 0.465): where the method works and where it does not, both in numbers. Where the numbers come from: the real-data figures (VisA, DAGM) are the record of a local run on 2026-10-18; CI has no data, runs only the synthetic chapters and prints the record (an independent rerun on local data on 2026-11-13 matched the rows for 5 and 20 good images).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_good_sample_variation_model.py)

- Fullseye ops used: `anomaly_image_auroc` · `anomaly_pixel_auroc` · `anomaly_pro` · `anomaly_region_overlap` · `dc_rpca_sparse` · `varmodel_alignment` · `varmodel_calibrate` · `varmodel_fit` · `varmodel_score`

</details>
</div>
</div>

<a id="d-poc-real-walnut-cbct"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../../articles/assets/poc/poc_real_walnut_cbct/story.en.gif" alt="Measured CT: ignoring the vertical offset reconstructs a different slice, and only an outside reference reveals it" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">Measured CT: ignoring the vertical offset reconstructs a different slice, and only an outside reference reveals it</a></div>
<p class="vbrief">A walnut was really scanned in a cone beam and reconstructed with FDK and iterative methods. <button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Measured CT: ignoring the vertical offset reconstructs a different slice, and only an outside reference reveals it">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A walnut was really scanned in a cone beam and reconstructed with FDK and iterative methods. With 300 projections scored against the authors' reference, neglecting the vertical shift rebuilds a different slice, further away. Those data are self-consistent, so the residual after reprojecting cannot change.

- A publicly released, measured cone-beam CT scan (Der Sarkissian et al. 2019, one walnut, CC BY 4.0) is reconstructed with Fullseye's scan-mode operators, comparing FDK and three iterative methods (SIRT, OS-SART and total variation, TV) against the reference the providers built from all three of their orbits. It uses 300 of the 1200 projections of the middle orbit (1.2 degree steps), binned 6x6 for the mid-plane and 8x8 for 3-D; a fetch tool pulls only the needed members out of a 6 GB zip with HTTP Range requests (1309 members, pinned by a SHA-256 list). Geometry: read as the circular orbit of `ct_scan_geometry`, the providers' 300 vectors give the SOD and SDD of the scanner's settings file; the two things a circular orbit cannot express (a 0.50 degree in-plane detector roll and a 7.2 pixel vertical offset) are removed by resampling the projections with `warp_parametric`. Mid-plane: FDK on all 300 views scores RMSE 0.0023 /mm and SSIM 0.94 against the reference, and SSIM 0.96 with mean ratio 0.9988 against the providers' FDK (ASTRA, 1200 views). Most of the gap to that FDK's 0.0009 is the coarse grid: rebuilt at 0.1 mm and box-averaged it is 0.0013. At 25 views FDK, SIRT, OS-SART and TV give 0.0126, 0.0056, 0.0055 and 0.0045: TV holds up best, with its weight 1e-05 and the iteration counts (SIRT 400, OS-SART 60, TV 150) chosen without the reference, by the reprojection error on views they did not use. With a 90 degree range every method is over four times worse than 300-view FDK (TV 0.0107); TV fills the missing directions with flat patches whose shapes differ from the reference. 3-D: Fullseye's FDK and ASTRA's FDK correlate at 0.9946, and both degrade the same way towards the lower end (0.0026 to 0.0101 for Fullseye, 0.0008 to 0.0099 for ASTRA): a circular orbit does not fully measure the planes away from the mid-plane (Tuy's condition). Geometry mistakes: the adjoint identity <Ax,y> = <x,A^T y> holds to 1e-15 on this scanner's geometry, but it only says the projector pair is matched (mismatching the geometries of A and A^T gives 1.1). Ignoring the vertical offset means reconstructing another detector row, a plane about 0.36 mm away at the rotation centre, so the RMSE to the reference worsens to 0.0060 (a different plane is being compared). That row's data are self-consistent, so the reprojection residual stays at 0.0850 against 0.0870 for the correct geometry. This follows from the construction and is not a discovery (the gate counts as a sanity check, not a test of a claim): the residual does not say which plane was reconstructed, so an external reference is needed. Even the correct geometry leaves a relative residual of 0.087, whose sources (binning, beam hardening, scatter) are not separated. A 0.3 mm lateral shift gives 0.0096 and a reversed rotation 0.0209; the 0.5 degree roll barely matters on a 0.3 mm mid-plane grid. Dual energy: the data hold one energy, so the second energy is a closed-form synthesis, not measured data. Its noise is built from the difference of two real projections taken at the same angle (inside the object the model underestimates the measured noise by a factor 1.25); basis 0 carries 5.06 times the single-energy noise (condition number 15.5). The flat fields are 3.5 times quieter than one projection at the same binning, so noise built from them would be underestimated. Where the numbers come from: the real-data values are the record of a local run on 2026-11-09 (RECORDED in the PoC). On 2026-11-13 every chapter was rerun on the same data (about 15 minutes locally) and every number except the timings matched the record. CI does not fetch the data and runs only three synthetic geometry gates, so CI does not check the real-data numbers. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_walnut_cbct.py)

- Fullseye ops used: `ct_scan_geometry` · `fdk_reconstruct` · `sirt_reconstruct` · `os_sart_reconstruct` · `tv_reconstruct` · `ct_forward_project` · `ct_adjoint_project` · `rmse` · `ssim`

- Terms: cone-beam CT — A CT geometry in which a point source illuminates a flat-panel detector with a cone of X-rays, so one rotation records a whole volume.; FDK — An approximate cone-beam reconstruction that weights the projections, ramp-filters them row by row and back-projects them; it is exact only in the mid-plane of the orbit.; SIRT — An iterative reconstruction that back-projects the residual of all projections at once and corrects the image step by step, usable where no inversion formula exists.; OS-SART — An iterative method that splits the projections into ordered subsets and applies the SIRT update one subset at a time, which converges faster early on.; total variation — The sum of gradient magnitudes of an image; regularising with it favours piecewise-constant images and fills missing data with flat patches.

</details>
</div>
</div>

<a id="d-poc-bottle-pattern-inverse"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../../articles/assets/poc/poc_bottle_pattern_inverse/story.en.gif" alt="Reading a glass bottle back from background stripes (simulation): recovery under shared assumptions, and what cannot be separated" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">Reading a glass bottle back from background stripes (simulation): recovery under shared assumptions, and what cannot be separated</a></div>
<p class="vbrief">A transparent bottle distorts the stripes behind it. <button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Reading a glass bottle back from background stripes (simulation): recovery under shared assumptions, and what cannot be separated">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A transparent bottle distorts the stripes behind it. For each pixel we find where the background is seen, fit the bottle geometry and indices backwards, and score 5 fill states against the true values of the simulation. Quantities that are inseparable are reported too, and nothing was checked on a real bottle.

- A transparent bottle distorts the stripes behind it. For every pixel the map u says where on the background the ray lands, and radius, wall, `n_glass`, `n_liquid` and the fill line are fitted back from it (all in simulation). Two new ops (`watervision`, category `watervision` of `opsoptics`): `bottle_background_map` (the same bottle and camera as `bottle_image`, returning the background coordinate u instead of a brightness) and `bottle_fit_from_pattern` (a fit of the u map returning standard deviations, the correlation matrix, a condition number, the weakest direction and a `separated` flag). Disclosure of the truth and of the shared assumptions: the truth is the input of a simulation made here (R 30 mm, wall 1.5 mm, `n_glass` 1.52, water 1.333 or oil 1.47, five fills), not a measurement of a real bottle. The observation (a vector-Snell trace) and the forward model of the fit (a closed form on concentric circles) are separate derivations, but both assume the same world: concentric circles with a uniform wall, a horizontal 2-D section, an ideal pinhole, a perfectly flat background, exactly known distances and pixel pitch, no dispersion, a flat liquid surface and point sampling. The result is a recovery under the same assumptions, not evidence that a real bottle can be measured. A paraxial 2x2 ray matrix checks the centre slope (2.2e-5). (1) Without noise all 10 configurations come back to a relative 9.5e-13 and the fill line is exactly on the row boundary; an empty and a full bottle return no fill line. (2) Four-step stripes of periods 256, 32 and 4 mm, shot at 8 bit with 1.5 grey levels of noise, give u back (noise 7.1 um = 0.11 px): R within 1.4e-6, `n_liquid` within 2.8e-6, fill line 0 px. With 300 noise trials on one row the worst case is 1.8e-5 for R and 1.7e-5 for `n_liquid`; the sigma predicted from the covariance is 0.67 to 1.00 of the empirical one, so it leans towards an underestimate. (3) The two readings of the fill line (the jump between rows of the stripe map and the backlit brightness) agree to 0 px, but they share the same row split, so this is not an independent measurement; with a 3 mm meniscus the two brightness readings split by 1.15 mm, and the stripe side has no meniscus, so it is unchecked. (4) What cannot be separated: wall and `n_glass` correlate at -0.92 (cond 11). With the edge pixels even a 0.1 mm wall comes back, but with the usable window narrowed to the middle 25 % the relative sigma of the wall grows 800 times and a 0.1 mm wall does not come back (0.05). The `separated` flag is a rule of thumb for noise-only error, not a guarantee: its threshold was set to 1 % after looking at 1600 trials (at 0.25 it missed 15-20 % of the wrong wall estimates and 73-76 % of the trials with `n_glass` off by 0.02; at 1 % it missed 0 of the 92 wrong trials of this sweep). With the pattern distance unknown its correlation with `n_liquid` is -0.999. (5) Precision is not accuracy: noise alone gives `n_glass` a sigma of 3e-5, but a 1 mm error of the pattern distance moves it by 0.011 (355 times) and a 1 mm error of the camera distance by 0.0029. (6) A model error (eccentricity), compared like for like: an inner wall shifted 0.3 mm (20 % of the wall) along the line of sight in a full bottle (an independently written scalar trace) moves `n_glass` by -0.095 when both fits are noise-free, but the residual also grows from 0 to 0.008 mm, so without noise the residual shows it. With 1.5 grey levels of noise on both (60 trials each, same noise realisations) the residual ratio is 1.00 and cannot tell the two apart, the `n_glass` bias of +0.020 is about the single-fit sigma of 0.017 (1.2 times; separated is false in all 60 trials with and without the shift: in a full bottle the flag already says `n_glass` is not separated), and the wall estimate is biased by -0.20 mm (2.6 times its sigma of 0.075 mm). The fit's `poorly_determined` flag names the wall as not determined in all 60 trials with and without the shift (its 1-sigma is about 5 % of the value), but it does not tell the direction or size of this bias, and the residual does not change either. Noise-free, the same shift moves the wall the other way, by +0.53 mm (the table of figure 10 has both rows). The earlier wording, `n_glass` moving by -0.095 unnoticed by residual and flags, mixed a noise-free fit with a noisy residual floor and is withdrawn (2026-11-13, after a review independent of the author). In a half-filled bottle the residual grows 8 times and gives the shift away, but the flag knows nothing of eccentricity. (7) Break-it probes: fixing `n_glass` at 1.4 raises the residual 414 times and reversing Snell's law 80,000 times. Vertical refraction is not modelled. No learning, no calibration (distances are known), 40 gates. Where the numbers come from: the full run. CI's reduced run uses fewer noise trials (150 instead of 300 on one row per section, 40 instead of 60 on all rows), which moves values such as the worst cases in (2); the like-for-like eccentricity comparison in (6) uses 60 trials each in both and prints the same values. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bottle_pattern_inverse.py)

- Fullseye ops used: `bottle_background_map` · `bottle_image` · `bottle_fit_from_pattern` · `fill_level_from_image`

</details>
</div>
</div>

<a id="d-poc-ai-built-inspection-scored"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../../articles/assets/poc/poc_ai_built_inspection_scored/story.en.gif" alt="An AI assembles inspections, scored on public real data (local LLMs built an above-chance one for cracks in 5 of 60 runs, for candles in none)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">An AI assembles inspections, scored on public real data (local LLMs built an above-chance one for cracks in 5 of 60 runs, for candles in none)</a></div>
<p class="vbrief">A local LLM was given a task in words and built inspection recipes through MCP alone, scored on public real images. <button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: An AI assembles inspections, scored on public real data (local LLMs built an above-chance one for cracks in 5 of 60 runs, for candles in none)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A local LLM was given a task in words and built inspection recipes through MCP alone, scored on public real images. Few runs beat chance on cracks, and none reached a one-statistic baseline (AUROC 0.999). None worked for candle stains, and cloud LLM runs, under unmatched conditions, stayed below the existing recipes.

- A task is given in natural language and an LLM uses only Fullseye's MCP server (minimal profile) to find operators (index search), check the type chain and, as instructed, try candidates on six development images before returning a recipe (an operator chain), scored against the ground truth of public real data. Only a local generator script calls the LLM; every recipe, including runs that returned none, is saved as JSON with a pinned fingerprint and replayed deterministically through the same entry point as MCP. Tasks: cracks in concrete walls (Özgenel 2019, CC BY 4.0; 400 test images with the provider's labels) and the VisA candle set (CC BY 4.0; 197 test images with pixel masks). A recipe is 'above chance' when the lower end of the 95% interval of its balanced accuracy is above 0.5 and it does not flag 95% or more of the images; this is a low bar, not a usable inspection (until 2026-11-13 the text called it 'sorts'). Cracks are scored per image, not by whether the response lies on the crack. A trivial baseline (added on 2026-11-13 after a review independent of the author): one number per image, the median gray value minus the 1st percentile, cut at a threshold fixed on the six development images alone, detects 0.995 of the cracked images with 0.045 false alarms (balanced accuracy 0.975; AUROC of the statistic 0.999). It uses no operator and no learning, and nothing beats it in balanced accuracy: none of the 63 AI recipes (60 local, 3 cloud), nor the developer-built recipe (0.952), the learned-from-good baseline (0.902) or the existing recipes (best 0.840). The crack task is that easy, and every number below should be read next to this baseline. The same statistic does not solve the candle task (0.81 detected, 0.77 false alarms, AUROC 0.54: not above chance). How the statistic was chosen (written and re-done on 2026-11-15 after an outside review): it was taken after the independent review's script compared four statistics (standard deviation, median minus 1st percentile, minimum, mean) on the labels of the 400 test images; only the threshold came from the six development images. Re-selecting on the six development images alone (the largest |d'| of the four, sign from d') picks the same statistic for cracks (d' 8.30, runner-up -3.24), so the numbers do not change. The same rule picks the negative standard deviation for candles (d' -8.77), which on the test images gives AUROC 0.700, 0.557 detected, 0.320 false alarms and balanced accuracy 0.618, above chance; no AI recipe beats it and only the learned baseline does. The candle row of the table applies the crack statistic unchanged and was not chosen for candles. How the runs were redone (found by a review independent of the author): batch 1 sent no context length and the server default of 4,096 tokens very likely dropped the task text. The development images were read in 1 of 40 runs in batch 1, 40 of 40 in batch 2 (context 32,768) and 39 of 40 in batch 3, after fixing the MCP server (task files listed, missing names refused with readable names, out-of-range knobs rejected by the validator, a fix for knobs inside params, crack and stain queries reaching bothat and `hx_plane_deviation`). Results (the main experiment: local 14B and 32B code-tuned models, ten runs each per task in each of three batches, 60 runs per task): an above-chance crack inspection was built in 5 of 60 runs (1, 3 and 1 of 20 in batches 1-3; 0 to 2 per model and batch), so the local models rarely succeed and do not repeat it. The best of them on cracks, a batch-2 14B recipe (0.995 detected, 0.45 false alarms, balanced accuracy 0.773), beats every cloud run but is far from the trivial baseline's 0.975; for candles, 0 of 60 runs are above chance. Most batch 2 and 3 recipes were edge detectors flagging 95% or more of the images (26 of 40 and 31 of 40); without the rule that excludes them, batch-3 crack counts would be 32B 1/10, 14B 4/10. The MCP fixes did not raise success, and from batch 2 on almost every failure is attributed to the model (batch 1 failures were all attributed to the tool; the MCP rule alone would claim 23 of its 39 failures). A cloud LLM agent (a reference column whose conditions are not matched: three runs, MCP before the fixes) had the same MCP, task text, system prompt, no pixels and a 24-call cap (the local tool counted calls only at the start of a turn and ran up to 33; the 10 runs over the cap are scored with the recipe cut at call 24). Not matched: the local runs get one nudge each for answering without a trial or without JSON, the cloud model's product name is deliberately not written and its temperature is not exposed by the general-purpose coding agent that ran it, and all six cloud runs cut or parsed the printed responses with their own commands (a breach of the brief; the local models read the whole truncated response). All three cloud runs are above chance on cracks, but with 0.32-0.52 false alarms, i.e. only above chance (best 0.81 detected, 0.32 false alarms); one of three is above chance on candles (0.26, 0.12). References: on cracks, an existing recipe (the hairline-scratch recipe applied unchanged) detects 0.69 with 0.01 false alarms, above the best cloud run. The developer-built recipe (by the cloud LLM that develops this PoC, knowing the internals, from the same six images with no trial limit; not a human) detects 0.98 with 0.08 false alarms and the learned-from-good baseline (memory bank, 20 good images to learn, 10 others for the threshold; not callable through MCP) 0.98 and 0.18. On candles the developer recipe also stays at chance (0.63, 0.73: the wick hole cannot be excluded and the per-image normalisation of the black top-hat reverses the area ranking); the learned baseline gives 0.53 and 0.13. Model names are generic and the LLM endpoint is never recorded. A 72B model was stopped after its first request did not return within 600 s. Where the numbers come from: the scores of the AI, developer-built, existing and learned columns are the record of a local run on 2026-11-08, the trivial baseline that of a local run on 2026-11-13. CI has no data; it checks only that the record is self-consistent (fingerprint, run counts, headline numbers) and does not re-score. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ai_built_inspection_scored.py)

- Fullseye ops used: `patchbank_fit` · `patchbank_score` · `anomaly_image_auroc` · `anomaly_region_overlap` · `bothat` · `threshold` · `hx_plane_deviation` · `select_shape` · `median` · `gaussian`

- Terms: AUROC — The area under the receiver-operating-characteristic curve, summarizing ranking performance across thresholds on a 0-to-1 scale.; LLM — A large neural network trained on text that writes prose or code on request; a smaller one run on one's own computer is called a local LLM.; MCP — An open protocol through which an AI application calls external tools and data: it hands the AI each tool's name, argument schema and results.

</details>
</div>
</div>

<a id="d-poc-3d-sensor-modalities"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../../articles/assets/poc/poc_3d_sensor_modalities/story.en.gif" alt="Simulating five 3-D sensing methods on one part: where each breaks, by material" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">Simulating five 3-D sensing methods on one part: where each breaks, by material</a></div>
<p class="vbrief">In this simulation, models of several depth-sensing methods measure one part in matte, glossy metal, translucent and black materials. <button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Simulating five 3-D sensing methods on one part: where each breaks, by material">?</button></p>
<details markdown="1">
<summary>Details</summary>

- In this simulation, models of several depth-sensing methods measure one part in matte, glossy metal, translucent and black materials. Shape errors were counted with a common 0.1 mm yardstick and compared with the dimension table. Their resolutions differ by orders of magnitude, so read where each breaks, not a ranking.

- Trade-show booths show one method on its best part. Here one part with a 3 mm step, a blind hole, a 26.6 degree slope, a V-groove, a rib and shallow dents (50 and 15 um) is measured in four materials (matte, glossy metal, translucent resin, black) by five methods (stereo, fringe projection with phase shifting, indirect ToF, light section and photometric stereo) and compared with the dimension table. This is a simulation, not a measurement on real instruments. The five methods are also not the same class of device: fringe projection, light section, stereo and photometric stereo are set up as metrology sensors with 0.05 mm pixels, indirect ToF as a 100 MHz range camera with 0.4 mm pixels, eight times coarser. That ToF fails everywhere on the common 0.1 mm scale only shows a tool used outside its purpose for a 40 x 24 mm part, not that one method is better (on the T-LESS scene captured by real structured-light and ToF sensors the interior noise is about the same, 4.0 and 4.4 mm). Photometric stereo's height offset is fitted to the truth, so it is not on the same footing as the others (made explicit on 2026-11-13 after a review independent of the author). Imaging is rendered physically (reflection, shadows, machining texture, subsurface scattering, lens blur and vignetting, coherent speckle, one specular bounce, V-groove interreflection, 12-bit sensor noise). Shape errors are counted on one common scale for every method, 0.1 mm and 1 mm, and a uniform offset is reported separately. Stereo, fringe projection and light section all triangulate at 30 degrees, and every method uses auto-exposure capped at 8x the matte exposure. On matte, noise is 4.5 um for fringe projection, 6.6 um for stereo, 14.3 um for light section (flat plate) and 1.34 mm for ToF. The order depends on conditions (stereo at +/-5 degrees gives 20.9 um). ToF with 0.4 mm pixels has 94% of pixels off by more than 0.1 mm even on matte. On glossy metal, 56% of the V-groove is off in fringe projection from the specular double bounce (10% on matte), and ToF, whose exposure locks onto the specular return, has 86% off by more than 1 mm. On translucent resin, stereo loses its texture (75% missing), while fringe projection sinks uniformly by -67 um but its flat-area shape errors stay at 10%. Photometric stereo loses the step by 2.9 mm (the same for three random seeds). The 50 um dent is read by photometric stereo to +7 um, fringe projection to +3 um and light section to -3 um; ToF cannot read it. Light-section speckle noise agrees with the operator's independent 2-D coherent-imaging simulation under the same conditions (ratio 0.87 to 0.96; the 13% shortfall at 0.05 mm pixels is unresolved). It is 1.09 to 1.38 times the Dorsch formula itself (10.35 um) and 0.74 to 0.85 times the value with the operator's empirical sqrt(w/L) factor (the fringe and ToF noise formulas are self-consistency checks of the same noise model). Real data support only the edge behaviour: just outside a step, correlation-based methods fatten (keep the upper height) while ToF floats between object and background. Real stereo (Middlebury 2014) fattens 39% / floats 9%; on the same T-LESS scene the structured-light depth sensor fattens 34% / floats 5% and the ToF depth sensor floats 48% / fattens 18%, and counting in the depth sensors' native pixels keeps the direction (ToF floats 52%, structured light 11%). Material parameters are the author's values; the material claims are simulation only. On the acceptance-test yardstick (the same evaluation operators as `poc_virtual_acceptance_3d`, two 8 mm spheres and a flat plate) the probing form error PF on matte, as the median over 200 random 200-point subsets, is 0.027 mm for fringe projection, 0.038 for photometric stereo, 0.380 for stereo and 4.87 for ToF. Light section gives 0.104 mm (5-95%: 0.077 to 0.129; 0.173 with all points), so it cannot be said to be within 0.1 mm (a limit). On glossy metal fringe projection rises to 0.238 mm. PF is a range and grows with the point count, so the density-independent residual RMS is listed too. Unlike the earlier single-method deep dives (acceptance testing, three ToF exhibits, fringe interreflection, two light-section floors, two real-stereo exhibits, photometric stereo), this one renders the same part in the same materials from raw images for all five methods and decodes them on one yardstick. The verdict 'measurable to 0.1 mm' means at most 5% of pixels beyond 0.1 mm, at most 1% beyond 1 mm and at most 20% missing. Where the numbers come from: every number above is from the full run with figures (0.05 mm pixels, about 12 minutes locally), rerun on 2026-11-13 and matching. The reduced run that CI uses (0.1 mm pixels, no figures) gives different values: glossy-metal fringe V-groove off 86 % (full 56 %), light-section PF 0.071 mm (full 0.104 mm), glossy-metal fringe PF 0.406 mm (full 0.238 mm). The gates are set to pass at both resolutions. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_3d_sensor_modalities.py)

- Fullseye ops used: `binocular_disparity_ms` · `photometric_stereo_robust` · `integrate_normals` · `wrapped_phase` · `absolute_phase` · `itof_capture` · `itof_phase_amplitude` · `itof_flying_pixel_mask` · `laser_line_center_centroid` · `light_section_speckle_floor` · `form_factors_2d`

</details>
</div>
</div>

<a id="d-poc-photoelasticity"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../../articles/assets/poc/poc_photoelasticity/story.en.gif" alt="Stress in a squeezed disc shows as fringes (photoelasticity, synthetic)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">Stress in a squeezed disc shows as fringes (photoelasticity, synthetic)</a></div>
<p class="vbrief">Viewed through polarisers, a loaded transparent plastic shows its internal stress as fringes. <button type="button" class="vq" data-ask="poc_photoelasticity" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Stress in a squeezed disc shows as fringes (photoelasticity, synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Viewed through polarisers, a loaded transparent plastic shows its internal stress as fringes. Stress in a squeezed disc was recovered from polarisation images, even where the fringe order exceeds 0.5 and the phase wraps. Most errors after unwrapping fall on a long-known sign flip, not the wrapping.

- Rotating the analyser moves the photoelastic fringes and changes the mean intensity inside the disc (over 0–135°) **Centre fringe order 2.38, as the closed form says. The op's polariscope matches the textbook to 2.2e-16. The sign ambiguity behind most errors left after unwrapping is a long-known problem of phase-shifting photoelasticity (the isochromatic-isoclinic interaction; Ramji and Ramesh 2008, doi:10.61653/joast.v60i1.2008.811), not a finding of this PoC. This PoC has no reduced version, so the numbers come from the same run CI performs.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photoelasticity.py)

- Fullseye ops used: `axes_frame` · `axes_transform` · `brazilian_disc_stress` · `mueller_apply` · `mueller_element` · `photoelastic_phase_estimate` · `photoelastic_polarization_images` · `photoelastic_retardation` · `plot_series` · `polariscope_intensity` · `principal_stress` · `retardation_convert` · `text_box` · `ticks` · `unwrap_phase_2d`

- Terms: Mueller matrix — A real 4-by-4 matrix acting on a Stokes vector to describe how an optical element or sample changes polarization.

</details>
</div>
</div>

<a id="d-poc-equipment-selection-map"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../../articles/assets/poc/poc_equipment_selection_map/story.en.gif" alt="Equipment map: the same flaws through 60 light, camera and lens sets (synthetic test)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">Equipment map: the same flaws through 60 light, camera and lens sets (synthetic test)</a></div>
<p class="vbrief">We pre-tested visual inspection equipment on the same flaw. <button type="button" class="vq" data-ask="poc_equipment_selection_map" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Equipment map: the same flaws through 60 light, camera and lens sets (synthetic test)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- We pre-tested visual inspection equipment on the same flaw. With 60 combinations of lighting, cameras and lenses we mapped how small a flaw is found, with the spread across repeats. It is a synthetic test, not the performance of real equipment.

- Inspection equipment is usually chosen one component at a time, each shown at its best by its own vendor. This synthetic test images the same parts and flaws with six lights (coaxial, dome, 70-degree ring, 30-degree ring, 10-degree dark field, and a phase-shifted fringe screen for deflectometry) x five cameras (monochrome, colour, polarisation, SWIR, hyperspectral) x two lenses (telecentric, ordinary), and reports a90/95 (MIL-HDBK-1823A). An optimistic definition: every cell sets its threshold for a 1 % false-call rate on the flaw-free sites it is scored on (a definition for comparing at equal false-call rate; a threshold carried over from training gives 1.1 % pooled and up to 8 % in a single cell). Exposure is capped at 10 ms per field of view (photon counts are not equalised), the coaxial diffuser is twice the field width, and three site seed sets give median and min-max. Machined aluminium scratch parallel to the polishing lines: coaxial light with a telecentric lens is among the best (monochrome 39 um, colour 34 um); dark field with monochrome finds it under every seed set at 76-79 um, and a 30-degree ring with monochrome at 73-74 um at the full budget (at the small CI budget it flips to x with the seeds). Whether bright field needs a telecentric lens depends on the coaxial size: with a diffuser as wide as the field, an ordinary lens detects the largest scratches 80 % of the time (telecentric 100 %); at twice the field an ordinary lens also finds them (92 um, 2.4 times the telecentric value). Dome and high ring confuse the scratch with the polishing lines; the hyperspectral camera's 128 um pixel is too coarse. Shallow paint dent: coaxial, dome and 30-degree ring find nothing with any camera. The fringe screen finds it in all 10 cells (best 21 um) and raking dark field also in all 10 (best 28 um, 1.3 times the fringe value with a cheaper light). The floor is orange peel: cutting its slope from 0.10 to 0.02 degrees takes the fringe a90/95 from 22 to 4.8 um. Raking light wobbles at the small CI budget but settles at the full budget. The dome shows a dent as a bright blob only where its camera hole is mirrored in the slope (60-80 mm from the field centre), so detection moves between 0.33 and 0.92 across the field. The line-scan hyperspectral answer depends on the exposure cap: for the raking-light dent it is 214 um at 10 ms per field (a 30 kHz line rate no real instrument reaches), 16 um at 100 ms, 9.6 um at 1 s, and 9.9 um with the bands simply summed, so it wins on electrons. Black burn speck in resin: found by every set except the fringe screen; a 30-degree ring with a colour camera and ordinary lens (89 um) is enough. White PE fragment in white PP: no visible camera finds it, which is the input (the material table gives both the same visible absorption), not a finding; one SWIR band sees -0.22 % and fails; the 10 nm x 71 band camera finds it under the dome at 678-746 um (about 2 mm under coaxial light). 67 cells hit the exposure cap. Real data (both CC BY 4.0) support only the camera-band axis for polymers, as pixel-level AUC: plastic pieces on pork belly (Ghimpeteanu et al., Zenodo doi:10.5281/zenodo.17242553) go from 0.493 (chance) with one SWIR band to 0.937 / 0.959 / 0.994 with 2 / 6 / 184 bands; PP vs PE fragments (Arbash et al., RODARE doi:10.14278/rodare.3390) reach about 0.63 with monochrome, colour or one SWIR band and 0.882 with 950-1650 nm spectra in 20 nm bins (0.754 when extended to 2231 nm with 110 training pixels). The binning, the window and the real-data gate thresholds were chosen after seeing the data. Lighting, lens and the um values are comparisons inside this synthetic test, not hardware specs; many material values, light levels and price tiers are estimates. a90/95 is the Wald (delta-method) upper bound, and each fit uses 90 flawed sites (MIL-HDBK-1823A recommends at least 40 for a-hat data; the reduced CI run uses 36). The Wald bound is optimistic: in 2000 trials on synthetic data with a known a90, it is at or above the true a90 in 0.89 of fits with 40 sites and 0.92 with 100 (nominal 0.95). A likelihood-ratio bound would be about 4 % larger at the median (39 % or more in the top quarter). The values above are the Wald ones. Where the numbers come from: the um values in this text and the figures are from a local run at the full budget (90 flawed sites, three seed sets). The reduced run that CI uses (36 sites, two seed sets) moves them by a few um to 10 um (2026-11-13 reduced run: coaxial telecentric monochrome scratch 42 um, best fringe dent 31 um, orange-peel slope 0.10 to 0.02 degrees taking it from 31 to 5.0 um). The gates are set to pass at both budgets (made explicit on 2026-11-13 after a review independent of the author). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_equipment_selection_map.py)

- Fullseye ops used: `pod_ahat_fit` · `pod_from_ahat` · `pod_false_call` · `wrapped_phase` · `absolute_phase` · `hyperspectral_band_weights` · `material_nir_absorption` · `nir_model_info` · `carbon_black_absorption` · `blackbody_spectrum` · `silicon_photodiode_qe` · `ingaas_photodiode_qe` · `spectral_integral` · `bandpass_spectrum`

- Terms: SWIR — The short-wave infrared band, roughly around 1 to 3 µm, where material absorption can distinguish objects that look alike in visible light.; a90/95 — The flaw size at which the lower one-sided 95% confidence bound on the POD reaches 90%.

</details>
</div>
</div>

<a id="d-poc-real-stereo-multiscanline"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../../articles/assets/poc/poc_real_stereo_multiscanline/story.en.gif" alt="Disparity, surface and circle pose from real stereo" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">Disparity, surface and circle pose from real stereo</a></div>
<p class="vbrief">Using a real pair of stereo images, we compute disparity, distance, surfaces and even the pose of a circle. <button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Disparity, surface and circle pose from real stereo">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Using a real pair of stereo images, we compute disparity, distance, surfaces and even the pose of a circle. The result is scored with the true disparity that Middlebury 2014 supplies and compared with OpenCV. On pixels valid in both, the two are about equal, and most of the gap is which pixels each invalidates.

- From a real stereo pair (Middlebury 2014 motorcycle, with ground-truth disparity), `binocular_disparity_ms` gives disparity, `binocular_distance_ms` and `reconstruct_surface_stereo` give distance and surface, and `get_circle_pose` gives the pose of the rear wheel rim; all are scored against the ground-truth disparity and against OpenCV (SGBM, reprojectImageTo3D, matchTemplate). bad-2 here is the share of pixels off by more than 2 px at quarter resolution, i.e. 8 px at full resolution (bad 8.0 in full-resolution terms); Middlebury's official tables count at full resolution, so it is not directly comparable with their bad 2.0 (made explicit on 2026-11-13 after a review independent of the author). Valid-pixel bad-2 is 4.67% with mean error 0.960 px at 90.0% density (SGBM 7.27% / 1.315 px / 88.4%). Counting invalid pixels as errors gives 14.23% (SGBM 18.00%); on pixels where both are valid it is 4.45% vs 4.95%, so half of the gap comes from which pixels each method declares invalid. On those same pixels SGBM's mean error is slightly lower (0.918 vs 0.912 px), and it runs tens to over a hundred times faster (55 to 108 times observed; the ratio swings with the measuring environment). Where it breaks: occlusions (6.9%, counted geometrically from the ground truth) are 57% invalidated by the left-right check. Errors remain near depth discontinuities (bad-2 14.1%) and on surfaces whose brightness differs between the views at the true correspondence (a proxy for reflection and gloss, 11.5%); everything else is at 0.85%. 'Textureless fails' applies only to the flattest 1.2% of pixels, but there SGBM wins clearly (bad-2 0.31% vs 4.14%, invalid 0.0% vs 14.5%); the concrete floor matches best at 0.68%. The 'ms' in the name means multi-scanline, not multi-scale: going from 2 to 4 aggregation paths takes bad-2 from 5.55% to 4.67%, and a half-resolution pass run outside the operator gives 8.31%. Distance with doffs has a median relative error of 0.37%, and the point cloud matches OpenCV to 0.0006 mm. The circle pose shows the operator is right and the geometry is ill-conditioned: on the rim (semi-major axis 62 px, 223 degrees of arc) the centre is 23.5 mm and the normal 7.74 degrees off, but points taken on the true circle give 1.2e-6 degrees. Adding noise equal to the 0.52 px gap between the edge points and the true circle gives a median normal error of 5.79 degrees (95th percentile 9.39). The two solutions differ by 0.007 px in reprojection and cannot be told apart, yet their normals are 50.7 degrees apart. The same edge lifted to 3-D with the estimated disparity gives 2.3 mm and 1.59 degrees. `points_lepetit` with `crop_rectangle2`, `create_ncc_model` and `find_ncc_models` gives bad-2 13.8% (random pixels 16.3%), 2.2% above score 0.9, with best positions identical to OpenCV's matchTemplate at every point. On the 15 MiddEval3 training scenes (non-occluded) the median bad-2 is 6.52% vs SGBM 10.20%, lower in 14 scenes on valid pixels but in 12 when invalid pixels count as errors (SGBM is better on Playroom, Playtable and Shelves). The SGBM reference uses near-default settings that were not tuned. Changing exposure or lighting barely moves it (-0.18 / +0.94 points vs SGBM +4.99 / +18.08; under lighting it invalidates more pixels). But on the pair that differs only in rectification (Playtable, mean vertical residual 0.24 px) it worsens by 12.1 points while SGBM moves 0.6: it is sensitive to vertical misalignment (cause not yet verified). Where the numbers come from: the motorcycle numbers come from the images bundled with scikit-image, so CI prints the same values (only the timing differs); the 15 MiddEval3 scenes are the record of a run on local data, which CI prints without re-measuring. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stereo_multiscanline.py)

- Fullseye ops used: `binocular_disparity_ms` · `binocular_distance_ms` · `reconstruct_surface_stereo` · `get_circle_pose` · `points_lepetit` · `crop_rectangle2` · `create_ncc_model` · `find_ncc_models`

</details>
</div>
</div>

<a id="d-poc-polarization-specular"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_polarization_specular/01_raw_polarizer_mosaic.png"><img src="../../articles/assets/poc/poc_polarization_specular/story.en.gif" alt="Polarisation removes 90 % of film glare; under this light one fixed filter is enough (synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">Polarisation removes 90 % of film glare; under this light one fixed filter is enough (synthetic)</a></div>
<p class="vbrief">A camera with a polariser on every pixel splits a label behind shiny film into diffuse and glare components. <button type="button" class="vq" data-ask="poc_polarization_specular" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Polarisation removes 90 % of film glare; under this light one fixed filter is enough (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A camera with a polariser on every pixel splits a label behind shiny film into diffuse and glare components. About 90 % of the glare goes, yet under this light a fixed polarising filter reads the print better. The camera catches up only under a wider light; the scene is synthetic and unchecked against real images.

- Diffuse and specular components synthesised as s/p terms with the degree of polarisation from the Fresnel equations, and the separation scored against them (synthetic). At 20 degrees of incidence the polarisation method wins by only 1.2x. The diffuse error matches the closed form `R_p`·E exactly and vanishes at the Brewster angle of 56.31 degrees — the diffuse term of `polarization_separate` is systematically high by that amount. Realistic scene (synthetic): a film-wrapped label and a steel nut are separated from one raw mosaic of a four-angle pixel-polariser sensor with Fullseye's `polarization_stokes_map` / `polarization_separate`. With the default (fail-closed) the ops refuse, because 0.33 % of the pixels fit a negative minimum radiance (0.38 % at short exposure and 0.38 % at worst in the sweep); an explicit tolerance of 1 % lets them through. The target has a median incidence angle of 50.1 degrees, 41237 glare pixels and a degree of polarisation of 0.51. The film glare drops by 91 % (about 90 %) and the print CNR rises from 1.6 to 7.0, but one fixed polarising filter on a full-resolution camera (best angle chosen on the noiseless image, binned to the same pixel count) reaches 8.4 - under a single small softbox a fixed filter is enough. The ratio camera / full-resolution filter goes 0.84 to 0.96 when only the wrinkles deepen 1x to 4x (never reaching 1), 1.08 when only the light widens to a large area light, and 1.49 with both (but at CNR 2.3 against 1.6 neither can read the print). The ratio moves with the seed and the pixel count (13 seeds at 512 and 4 at 1024 pixels: light only 0.94-1.08, both 1.27-1.57). Both factors widen the gap; at 1024 pixels only widening the light took the ratio to 1 or above, at 512 pixels it is a tie and for some seeds the order against the wrinkles flips; at a readable level the difference is under 10 %. A filter built from the same mosaic (the middle image, CNR 6.9) is 16-29 % below the full-resolution one, and winning or losing against it flips with the seed, so it is not a gate. Where the numbers come from: this PoC's synthetic runs. The realistic-scene headlines are from the full, 1024-pixel figure run on 2026-11-15; the ranges over seeds and pixel counts come from a 512/1024-pixel table using the same function. A gate compares the headline numbers with the full/reduced records. On the same day the separation moved from numpy inside the PoC to the ops and every number was re-measured (camera CNR 7.6 to 6.9; the conclusion stands and is stronger). Steel glare measured without saturation drops by 29 %, matching the 28 % of the same metal Fresnel formula the renderer uses (an implementation check; the white nut in the figure is saturated). The remainder is within 10 % of `R_p`·E (0.0389 against 0.0356, a 9.3 % difference). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py)

- Fullseye ops used: `ellipse` · `fresnel_conductor` · `fresnel_dielectric` · `fresnel_reflectance` · `measure_text` · `mueller_apply` · `mueller_element` · `ocr_font` · `polarization_dolp_map` · `polarization_render` · `polarization_separate` · `polarization_stokes` · `polarization_stokes_map` · `rmse` · `text_box`

</details>
</div>
</div>

<a id="d-poc-solar-el-inspection"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png" alt="Real solar-cell EL images: masked dark areas track the power loss, whole-cell dimming does not" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">Real solar-cell EL images: masked dark areas track the power loss, whole-cell dimming does not</a></div>
<p class="vbrief">On public EL images of real cells, the dark area was ranked against power loss from I-V curves. <button type="button" class="vq" data-ask="poc_solar_el_inspection" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Real solar-cell EL images: masked dark areas track the power loss, whole-cell dimming does not">?</button></p>
<details markdown="1">
<summary>Details</summary>

- On public EL images of real cells, the dark area was ranked against power loss from I-V curves. The grid division that worked on synthetic cells erased edge-strip masks, and a retuned one did not clearly beat mean brightness alone (rank correlation 0.57). When the whole cell dims, no area count follows the loss.

- (Synthetic) A crystalline-silicon cell (100 fingers, 3 busbars, 70 grains) is rendered in closed form as an EL image with two electrically isolated regions (true inactive area 4.77 %), 5 cracks and 8 finger interruptions, then imaged through cos^4 vignetting and photon noise. The zero-point global threshold reports a dark-pixel fraction of 20.8 % as the inactive area, but 43 % of those pixels are fingers and busbars and 31 % are grains and vignetting; only 21 % are truly inactive. Dividing out the grid with row/column profiles and gating each defect type separately gives 4.61 % (-0.15 points), crack recall 0.88–1.00 and 8/8 interruptions. Because `sk_frangi` normalises by the per-image maximum, a calibration line only fixes the scale if it is the strongest ridge in the image (a line like the real cracks responds 0.69, a 3 px black line 1.00); without calibration the defect-free cell produces 147 px of false cracks. From grain contrast c=0.24 false cracks and swallowed interruption bands start together, and the crack-width cliff at 1.25 px follows the linear width-times-depth rule (predicted 1.38 px). (Real data) On public real EL images (SIPV-EL, CC BY 4.0, 32 cells, 195 masked images) the dark regions are opaque masks placed on the cell surface, not natural defects. Against the I-V power loss, the rank correlation is 0.44 for the zero point, 0.04 for the synthetic recipe of dividing by median profiles (it erases the edge-strip masks) and 0.64 when only the narrow grid component is divided out (the 15 px window and the gate thresholds were chosen after seeing the same data, so this is an exploratory comparison). A baseline with no image processing (1 - mean-brightness ratio) already reaches 0.57; the 95 % interval of its difference from the narrow path over 2000 image resamples is [-0.01, 0.17], which straddles 0, so there is no clear difference (against the zero point it is [0.05, 0.35], which does not). On the masks S1–S6 alone the zero point, the narrow path and brightness alone give 0.59 / 0.63 / 0.61. The 9 S7 images, inferred to be "other defects", dim to 0.75–0.90 of S0 while the power loss is 8.9 %; the zero point overcounts the dark area at +50 pt and the narrow path undercounts it at +1 pt, so no area measure tracks it in either direction. The grid division by row/column profiles is the PoC's own code, not a Fullseye op; the dark-region decision (threshold, connected-component selection) and the rank correlation use Fullseye ops.  **Where the numbers come from: the synthetic numbers come from the same run in CI. The real-data numbers are from a local full run on the archive fetched on 2026-11-08 (checked by SHA-256); a re-measurement on 2026-11-15 matched to 3 digits. CI does not read the real data; it checks the recorded values' keys, finiteness and agreement with the headline (not a re-measurement).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solar_el_inspection.py)

- Fullseye ops used: `aug_vignette` · `blob_features` · `blob_label` · `blob_select` · `gaussian` · `gray_closing` · `hysteresis_threshold` · `otsu` · `rank_spearman` · `sk_frangi` · `sk_skeleton`

</details>
</div>
</div>

<a id="d-poc-interferometry-step"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png"><img src="../../articles/assets/poc/poc_interferometry_step/01_surface_interferograms.png" alt="Nanometre steps by white-light interferometry (synthetic)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">Nanometre steps by white-light interferometry (synthetic)</a></div>
<p class="vbrief">On synthesised scans, the step a white-light interferometer reads from peak fringe contrast was measured back. <button type="button" class="vq" data-ask="poc_interferometry_step" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Nanometre steps by white-light interferometry (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- On synthesised scans, the step a white-light interferometer reads from peak fringe contrast was measured back. A single measurement scatters with a standard deviation of at least 10.5 nm, and the bias left in the mean of repeats is lost in noise. With too coarse a scan step, an error remains even without noise.

- More noise widens the step error in white-light interferometry **On synthetic scans (1 % noise), steps of 50-500 nm were each measured back 40 times: a single measurement scatters with a standard deviation of 10.5-14.1 nm. The mean bias over 40 runs stays within ±2.4 nm, but for every step it is below 2 standard errors of the mean, so it cannot be told from noise (this is not an accuracy of 2.4 nm). A 100 nm step is measured within 10 % total error only up to 0.5 % noise. At 1 % noise the centroid estimator scatters less than the Gaussian fit (4.2 versus 11.8 nm) yet shrinks the step by 19 % — repeatability is not accuracy. Phase shifting jumps by λ/2 once the step passes λ/4 = 0.150 µm (0.149 µm comes back right, 0.151 µm reads −0.300 µm off), while the envelope never jumps. The video's "difference +11 nm" is one reading of a 0.650 µm step from a pair of pixels. The synthetic model is independent per pixel: it has no batwing at the step edge and no lateral diffraction (the noise-free agreement only checks the model against itself). Video labels are in Japanese only.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_interferometry_step.py)

- Fullseye ops used: `axes_frame` · `axes_transform` · `color_bar` · `csi_contrast_map` · `csi_design` · `csi_height_map` · `csi_stack_simulate` · `decode_fringe` · `ellipse` · `gaussian` · `measure_text` · `plot_series` · `synthesize_fringes` · `text_box` · `ticks`

</details>
</div>
</div>

<a id="d-poc-tdi-linescan"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../../articles/assets/poc/poc_tdi_linescan/story.en.gif" alt="Stacking TDI stages lifts faint flaws on a dark line (synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">Stacking TDI stages lifts faint flaws on a dark line (synthetic)</a></div>
<p class="vbrief">Moving film or steel strip is imaged with a line sensor. <button type="button" class="vq" data-ask="poc_tdi_linescan" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Stacking TDI stages lifts faint flaws on a dark line (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Moving film or steel strip is imaged with a line sensor. On a synthetic steel strip with planted faint flaws and a typical sensor model, flaws hidden in noise stood out after stacking 64 stages of exposure on a dark line. If transport and capture drift out of sync, the stacked image smears.

- In a synthetic setup (texture and flaws of a cold-rolled steel strip planted by hand, a sensor model with typical values, and home-made triplet lens models that are not the prescription of any real product; no comparison with real images), this checks TDI (time-delay integration) on line sensors, which image moving material such as film, steel strip and wafers. On a dark line TDI adds N stages of exposure. Six ops (`linescan`, category `linescan` of `opsoptics`): TDI SNR from the EMVA 1288 linear model (charge-domain and digital summation), the closed-form MTF of a synchronisation error and of yaw, an acquisition that transports a reflectance map past the sensor (speed error, yaw, weave, encoder sync, lens, noise), a ray-traced profile of illumination and MTF across the image height, per-column lens maps and two example lenses. The SNR and MTF agreements below check the implementation against the same model's formulas. On a dark cold-rolled steel strip at 40 photons per stage, the SNR measured from the temporal noise of image pairs matches equation 21 within 1.2 % at every stage count. Digital summation gains exactly √N (×8.09 at 64 stages), charge summation pays the read noise once and gains ×26.9. Only 3 kinds of flaw are planted (a scratch, 4 pinholes and an inclusion): detected components touch 0 of them at one stage and 3 at 64 stages, with no false alarms (2 of the 4 pinholes are touched), too few to read as a detection rate (the detector is built from scipy's median, smoothing and connected components). A speed error ε smears the image by N·ε pixels and the scan MTF follows |sinc(f N ε)|, printed first and then measured on a sine chart: largest difference 0.0035 over 45 conditions. A ±3 % speed ripple drops the local MTF to 0.637 when free-running and encoder sync brings it back to 1.000; the cross-direction blur of yaw, |sinc(f N sin θ)|, is not removed by the encoder (largest difference 0.0017 over 9 conditions). The same triplet design made for a 57 mm line (f 90) and for a 2/3-inch format (f 35, a C-mount lens reused) was ray-traced: the line-scan lens keeps an illumination of 0.976 at the end of the sensor (cos⁴ alone gives 0.855; barrel distortion of −2.9 % adds ×1.111), while the reused 2/3-inch model delivers no light beyond 19.7 mm. This chapter shows what happens when a lens with too small an image circle is reused; it is not a lens benchmark (at the centre the C-mount model gives the higher inclusion CNR, 2.45 against 2.30). Flat-field correction is a per-column gain, so it evens the brightness but does not undo blur: the CNR of an inclusion at 14 mm stays at 1.33 to 1.31 with the C-mount lens against 2.49 with the line-scan lens. Where the numbers come from: the full run. CI's reduced run uses smaller sweeps and charts, giving a largest sync difference of 0.0028 over 15 conditions, no light beyond 21.5 mm, a CNR at 14 mm of 1.96 to 1.95 (3.07 with the line-scan lens) and 1 of the 4 pinholes. A gate compares the headline numbers with their record. Nothing learned, nothing calibrated, 17 gates (three more checks hold by construction and are not counted as gates: the product of the three illumination factors, the evenness after a correction made from the same white board, and the modulation before and after the correction). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tdi_linescan.py)

- Fullseye ops used: `emva_pair_statistics` · `lens_field_profile` · `lens_shading_correct` · `lens_shading_gain` · `lens_system` · `linescan_acquire` · `linescan_lens_columns` · `linescan_lens_example` · `paraxial_trace` · `relative_illumination` · `tdi_snr` · `tdi_sync_mtf`

- Terms: TDI — A line-sensor technique that sums charge or signals over multiple stages in step with image motion to increase exposure and SNR.

</details>
</div>
</div>

<a id="d-poc-illumination-cone-vs-na"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><img src="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png" alt="The cone of light decides whether dents and scratches show (synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">The cone of light decides whether dents and scratches show (synthetic)</a></div>
<p class="vbrief">On near-mirror metal, the width and axis of each light cone can show or hide shallow dents and hairline scratches. <button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: The cone of light decides whether dents and scratches show (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- On near-mirror metal, the width and axis of each light cone can show or hide shallow dents and hairline scratches. In a synthetic setup with uniform cones, a 4° cone half-angle hid the hairline streaks and left only the scratch dark. It is the physics behind the equipment map, not yet checked against real photos.

- In a synthetic setup (far-field illumination delivering the same uniform cone to every point, telecentric viewing, no diffraction and no inter-reflection), this checks how shallow dents, scratches on a hairline finish and satin unevenness on near-specular metal parts show or vanish with the half-angle α and axis of the cone of light reaching each point, relative to the cone the camera accepts (object-side NA, half-angle β). Lamp types (ring, dome, diffuse coaxial and so on) are not compared: the point is that the contrast can be designed through the opening and axis of the cone before changing the lamp, with the same geometry as the illumination-NA / objective-NA relation of Koehler illumination and the knife edge of schlieren optics. Reflection is an isometry of the sphere of directions, so the brightness is the intersection of two spherical caps, a closed form: slopes below |α − β|/2 do not show, slopes beyond (α + β)/2 go dark. Five ops in `illumdesign` (`solid_angle_light`, `solid_angle_boundaries`, `solid_angle_brightness`, `solid_angle_sweep`, `solid_angle_render`). The closed form agrees with the projected-solid-angle pupil integral to 0.002. Through a telecentric lens of NA 0.033 a 2 µm dent (steepest slope 0.25°) shows as a ring only with α = β (ring contrast −0.091 on the untextured rendering, within 0.0001 of the closed form; −0.070 on the textured image in the figure) and vanishes at α = 0.5° and 7°, as the closed form predicts. The closed form picks α between 3.5° and 6.1° to hide hairline marks (99th-percentile slope 0.82°, with a micro-facet spread of 0.12° assumed) while blackening a 4° scratch: at α = 4° the marks fluctuate 0.014 times as much as at α = β (noise-free brightness) and the scratch contrast is −1.00. Tilting the cone by β puts the flat ground at 0.39 and splits the dent's flanks into 0.53 and 0.25 (closed form 0.54 / 0.25), so the slope sign reads as bright or dark. Satin patches (micro-facet spread 1.3° against 0.8°) give −0.20 at α = β and −0.02 at α = 7°. Exposure is matched to the flat ground for each cone (a gain of 10.7 at α = 0.5°, which a real camera would have to make up with a longer exposure). Where it breaks: ±0.25° waviness makes the background swing 1.6 times the dent's dip at α = β, so a threshold cannot pick the dent; a micro-facet spread of 0.25° already cuts the best dent contrast from 0.091 to 0.031, 1° to 0.012, and at 4° none of the four cones tried (α from 0.5° to 3°) gets above 0.001, so on surfaces whose micro-facet spread exceeds 1° the cone design loses its grip. No comparison photographs taken with only the illumination solid angle changed were found under a reusable licence, so the check against real images is still open.  **Where the numbers come from: the full run. CI's reduced run (fewer pixels and samples) gives 0.006 for the hairline fluctuation ratio, a waviness swing of 2.1 times the dent's dip and −0.19 for the satin patches at α = β; the gates pass in both. A gate compares the headline numbers with their record. Nothing learned, nothing calibrated, 15 gates (one more check, a zero invisible band at α = β, follows from putting α = β into the closed form and is not counted as a gate).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illumination_cone_vs_na.py)

- Fullseye ops used: `blast_normals` · `metal_mirror_rgb` · `micro_normals` · `solid_angle_boundaries` · `solid_angle_brightness` · `solid_angle_light` · `solid_angle_render` · `solid_angle_sweep` · `text_box`

</details>
</div>
</div>

<a id="d-poc-real-defect-floor"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="../thumbs/poc_real_defect_floor.jpg" alt="Matched noise, yet the detection limit for weak flaws is 2.03-3.47 times worse on real backgrounds" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">Matched noise, yet the detection limit for weak flaws is 2.03-3.47 times worse on real backgrounds</a></div>
<p class="vbrief">Inspection teams often estimate how weak a flaw they can catch on a synthetic image of a flat field plus noise. <button type="button" class="vq" data-ask="poc_real_defect_floor" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Matched noise, yet the detection limit for weak flaws is 2.03-3.47 times worse on real backgrounds">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Inspection teams often estimate how weak a flaw they can catch on a synthetic image of a flat field plus noise. With matched noise, every real background raised the detection limit to at least 2.03 times the synthetic one. The limit was set not by noise but by structure in the background, such as mortar joints.

- The same planted defect grows on a real brick texture and on a synthetic background with matched noise. **Even with matched noise, the detection limit on real textures is 2.03-3.47x the synthetic one (defects of known position and amplitude). This PoC has no reduced version, so the numbers come from the same run CI performs (an independent rerun on 2026-11-13 matched). The backgrounds are 3 CC0 textures bundled with scikit-image (brick, grass, gravel), not manufactured surfaces, and no prewhitened detector was compared.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_defect_floor.py)

- Fullseye ops used: `laplace_of_gauss` · `annotate_inset` · `annotate_legend` · `ellipse` · `reflect` · `median`

</details>
</div>
</div>

<a id="d-poc-mixed-case-depalletizing"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../../articles/assets/poc/poc_mixed_case_depalletizing/story.en.gif" alt="Mixed cartons: depth step, V-groove or colour groove (simulation)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">Mixed cartons: depth step, V-groove or colour groove (simulation)</a></div>
<p class="vbrief">In simulated scenes, look-alike cartons are told apart from overhead depth and colour, then unloaded. <button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Mixed cartons: depth step, V-groove or colour groove (simulation)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- In simulated scenes, look-alike cartons are told apart from overhead depth and colour, then unloaded. A depth step splits none, and whether depth dips or dark colour lines win flips across 28 flap-seam builds. With identical prints, deep grooves favour colour; only wide, untaped cuts over shallow grooves favour depth.

- Cartons of different sizes, prints, tape, labels, crush and shrink wrap are stacked two layers high on a JIS T11 pallet and imaged by an overhead RGB-D camera (2.70 m, 960 x 720), 10 pallets for each of 5 conditions (self-made scenes, not external real data). In the base scenes each carton has a 4 mm edge radius and a flap-seam groove along the middle of its top (0.8-2.0 mm, no gap, kraft tape on 70 % and clear tape on 30 %); 40 % of the tops bulge by 3-8 mm. Colour is rendered with Blender Cycles; depth comes from the same geometry through the physics of a pattern-projection sensor. Top faces are segmented with `depth_to_organized_points`, `bilateral_filter_depth`, `fill_holes`, `normals_from_depth` and `watersheds_marker` and measured with `ransac_plane` and `fit_rectangle2`. Five cues, all classical methods by the same author: depth step / depth V-groove (a step region split along a shallow depth groove, read with `crop_rectangle2`) / colour only (a weak baseline) / colour groove (a step region split along a dark colour groove) / both (AND). Base-scene first-frame recall (IoU >= 0.5, median of 10 seeds), step / V-groove / colour only / colour groove / both: tight 0.39 / 0.63 / 0.29 / 0.64 / 0.45, identical 0.00 / 0.23 / 0.17 / 0.69 / 0.67, gaps 1.00 / 0.88 / 0.44 / 1.00 / 1.00, shrink 0.44 / 0.32 / 0.33 / 0.50 / 0.48, crushed 0.56 / 0.60 / 0.48 / 0.74 / 0.62. On the unseen seeds 3-9 alone: tight 0.33 / 0.60 / 0.29 / 0.57 / 0.40 (the V-groove slightly ahead), identical 0.00 / 0.17 / 0.17 / 0.71 / 0.67. The V-groove leaves a median 2.5-9.0 false detections per image, the colour groove none. With tight seams the V-groove and the colour groove find about as many faces and the colour groove over-splits less; with identical neighbours the V-groove also splits at the flap seam. Flap-seam map (tight and identical, median of seeds 3-5, all cartons built alike, 28 builds): groove depth 0.2 / 0.5 / 1.0 / 2.0 mm x gap 0 / 0.5 / 1.5 mm x tape (kraft / clear / none). On identical neighbours, under kraft or no tape, the V-groove matches or beats the colour groove when the groove is 1 mm or less (kraft 0.5 mm: 1.00 against 0.83) and collapses at 2 mm, where the colour groove wins (kraft 2 mm: 0.29 against 0.83). With an untaped 1.5 mm gap over a groove of 1 mm or less the colour groove also splits along the dark line of the seam and the V-groove is ahead (1 mm groove: 1.00 against 0.71; 0.2 and 0.5 mm: 1.00 against 0.83; with a 0.5 mm gap they tie). Under clear tape the V-groove drops to 0.57-0.67 even without a gap and the winner varies by cell (0.5 mm gap, 2 mm groove: both 0.29-0.43). With tight seams the differences are small, flipping within 0.57-0.82. The base scenes sat on the deep, gap-free side, which favoured the colour groove. Dependence on the scene: shrinking the edge radius from 4 to 2 to 1 mm takes V-groove recall on identical neighbours from 0.29 to 0.00 to 0.00, and without flap seams and bulges it is 0.83 (numerically rendered, 5 seeds). `VALLEY_MIN` = 0.5 mm was set after looking at seeds 0-2. The claim gates were set after seeing the results (base scenes on all and on unseen seeds, the map on 3 seeds). The gap-condition floor (>= 0.85) was already there for the step and AND; the colour groove was added after seeing the results, and with the CI stand-in colour (seed 0) it sits at 0.86, a margin of 0.01. Pick-one-and-re-image success (10 seeds, rule-based judgement): tight 0.36 / 0.44 / 0.31 / 0.58 / 0.53, identical 0.12 / 0.28 / 0.23 / 0.53 / 0.44, crushed 0.32 / 0.28 / 0.26 / 0.48 / 0.41, gaps 0.91 / 0.61 / 0.33 / 0.90 / 0.89 (footprint across two cartons = double pick; off the edge, plane residual over 6 mm or peel-moment ratio over 1 = drop; carton on top = snag; carton plus 1.8 kg of tooling above the 12.5 kg payload = overload, which the 11 kg type D exceeds at 12.8 kg). Real-data chapter: on HOPE (real depth from an active-stereo depth camera, 50 val images, 325 faces of box-shaped objects; tabletop toy grocery boxes seen obliquely at 0.5-1 m) the plane-then-rectangle measurement with the same set of operators (segmentation steps and thresholds implemented separately) gives recall 0.705, long-side error median -2.0 mm (absolute median 5.6 mm), normal error 2.6 degrees and 43 false detections per image (background 1395, non-box objects 622, other faces of scored boxes 118, heavily occluded boxes 19). It does not support the headline claim. Credit: Tyree, Tremblay, To, Cheng, Mosier, Smith, Birchfield, IROS 2022 (BOP format). The bundled `dataset_info`.md says 'Licensed under the CC BY-NC-SA 4.0 license' while the BOP download page says 'license: CC BY-SA 4.0'; we treat it as non-commercial and show numbers only. The video (about 48 s) shows, per condition, one successful and one failed pick by the colour-groove cue with a UR10e (MuJoCo Menagerie model, BSD-3-Clause, plain colours; not affiliated with, endorsed or warranted by any company) on a linear axis driven by inverse kinematics. Limits: the scenes and thresholds come from the same author (no external basis for the edge radius or the flap-seam build; clear tape is assumed transparent to both depth and colour); with the stand-in colour used in CI the ranking of the colour-based cues flips, so CI does not measure colour-based claims with it. Where the numbers come from: every number above is from a local full run on 2026-11-22 (Blender colour, 10 seeds, the map on seeds 3-5). The first frames were re-rendered on CPU on 2026-11-15, moving shrink colour-only recall from 0.35 to 0.33. The reduced CI run measures the depth-only claim (V-groove above depth step) on seed 0 and on the unseen seeds 3-5, and checks the colour part of the headline (colour groove against depth, the winner flipping with the flap-seam build) with gates that read the full-run record, not a re-measurement. Where the Blender renders are present locally, the reduced run also measures colour groove above depth step on seeds 3-5 (2026-11-13: tight 0.71 vs 0.45, identical 0.71 vs 0.00) (added on 2026-11-13 after a review independent of the author). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mixed_case_depalletizing.py)

- Fullseye ops used: `depth_to_organized_points` · `bilateral_filter_depth` · `fill_holes` · `normals_from_depth` · `watersheds_marker` · `ransac_plane` · `fit_rectangle2` · `crop_rectangle2` · `area_intersection_rectangle2`

</details>
</div>
</div>

<a id="d-poc-tem-ctf-thon-rings"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_tem_ctf_thon_rings/02_thon_rings_four_defoci.png"><img src="../../articles/assets/poc/poc_tem_ctf_thon_rings/story.en.gif" alt="Defocus from real TEM images, within 0.21 % of the authors' values" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">Defocus from real TEM images, within 0.21 % of the authors' values</a></div>
<p class="vbrief">In a transmission electron microscope, defocus flips the sign of fine detail between bright and dark. <button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Defocus from real TEM images, within 0.21 % of the authors&#x27; values">?</button></p>
<details markdown="1">
<summary>Details</summary>

- In a transmission electron microscope, defocus flips the sign of fine detail between bright and dark. Estimating defocus from public real micrographs matched the authors' own software to within 0.21 %. Materials and semiconductor TEM read focus from the same concentric rings, but only public biological data was tested.

- A TEM turns the phase of electrons that pass a thin specimen into intensity through the spherical aberration Cs and the defocus Δf. The transfer, CTF = −sin(χ + arcsin w), flips sign with spatial frequency and draws its zeros as concentric Thon rings in the power spectrum. Eleven ops (`temsim`, category `tem` of `opsoptics`): electron wavelength, Scherzer defocus, 2-D and 1-D CTF, projected potential, amorphous film, weak-phase image, multislice, power spectrum, CTF estimation and correction. Imaging reuses `coherent_image` with the pupil e^{iχ}, electron scattering factors come from the X-ray factors of `pxrd` via Mott–Bethe, `lomb_scargle` seeds the ring period from samples uneven in k², and `phase_correlation_fft` aligns frames. Wavelengths match the published values to five digits (1.9687 pm at 300 kV; 13.7 % longer without relativity), CTF zeros match the closed form to 1.7E-12 1/Å, the first zero at Scherzer focus is 2.493 Å = 0.6580 Cs^¼ λ^¾, and a sinusoidal phase grating diffracts as `J_n`(φ₀)² to 1.6E-13. The mean inner potential of Si is 13.83 V against the neutral-atom 13.71 V (above the measured 12.48 V by the bonding share); Cu's `f_e`(0) is 10.5 % low, a limit of the X-ray fit. The image best resembles the projected potential at 900 Å, within 7 % of Scherzer's 842 Å, and fine detail reverses at exact focus (correlation −0.30). Four synthetic micrographs give Δf within 13 Å and astigmatism within 50 Å and 5.2°, with jackknife errors that cover the misses (|error| / σ at most 2.6); noise only, too low a dose, near-focus and a fit trapped in a wrong valley with only nine tiles are all refused. A 2 % pixel-size error scales Δf by 1.039 (closed form 1.0404). Ten drifting frames lose the rings along the drift when summed (fit resolution 15.6 Å) and regain them when aligned (5.3 Å). Phase flipping raises the correlation with the potential from 0.09 to 0.84, Wiener to 0.87, and a 10 % defocus error drops it to 0.10. The astigmatism of the real `part2_001` does not match (304 against 110 Å). CTFFIND3 is itself an estimator, not the truth, and the differences below are of the size of software-to-software differences (36.5 Å between the authors' CTFFIND3 and RELION on `part2_001`, 40 Å on average between Gctf and CTFFIND3). On three real micrographs (EMPIAR-10028, CC0) the estimate agrees with the authors' CTFFIND3 values to −55, +65 and −0.5 Å (within 0.21 %). Where the numbers come from: the synthetic numbers are from the full run, and each full or reduced CI run compares its headlines with the corresponding HEADLINE record. The real-image numbers are the record of a local run; CI has no data and checks and prints those recorded values. Nothing learned, nothing calibrated, 39 gates with the data (34 in CI). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tem_ctf_thon_rings.py)

- Fullseye ops used: `tem_amorphous_film` · `tem_ctf` · `tem_ctf_correct` · `tem_ctf_estimate` · `tem_ctf_profile` · `tem_image_weak_phase` · `tem_multislice` · `tem_power_spectrum` · `tem_projected_potential` · `tem_scherzer` · `tem_wavelength` · `text_box`

- Terms: Thon rings — Concentric rings in a TEM image power spectrum that follow CTF zeros and sign changes and are used to estimate defocus and astigmatism.; CTF — In transmission electron microscopy, the function describing the sign and strength with which specimen spatial frequencies transfer to the image under aberration and defocus.

</details>
</div>
</div>

<a id="d-poc-sam-hybrid-bonding-voids"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.en.gif" alt="Finding bond-plane voids by ultrasonic echo phase (simulation)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">Finding bond-plane voids by ultrasonic echo phase (simulation)</a></div>
<p class="vbrief">This simulation searches for small voids in the bonding plane of stacked chips with a scanning acoustic microscope. <button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Finding bond-plane voids by ultrasonic echo phase (simulation)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- This simulation searches for small voids in the bonding plane of stacked chips with a scanning acoustic microscope. The voids of 16 um or more appeared inverted and bright in the echo-phase image. In the brightness image many small voids hide among good pixels.

- A thinned 100 um silicon die over a hybrid bond (SiO2 1 + 1 um, Cu pads 1 + 1 um of 40 um diameter at 80 um pitch) with voids of 5 to 24 um placed on pads and in the dielectric, imaged by a focused scanning acoustic microscope (1 mm of water, F/3); echoes come from a layer transfer matrix checked against a bottom-up Airy recursion (Airy multiple-reflection formula), a time-domain ray sum and the optical thin-film formula to 1e-12. Read at the expected time of the bond plane, the dielectric echo is at -91 deg and the Cu pad at +84 deg (thin layers give quadrature echoes) while voids are inverted (-175 deg in the dielectric, +159 deg on a pad). In the amplitude image 8 of 12 voids hide inside the brightness range of intact pixels: an inverted echo adds at right angles to a quadrature background, so voids of 9 to 16 um change the amplitude by 0.4 to 3.5 sigma but the phase-aware statistic by 3.0 to 8.9 sigma; the phase image flags every void of 16 um and up and 1 of 26,724 intact pixels. The conventional single-sample polarity of an intact Cu pad flips 5 times between 140 and 400 MHz. The optimal frequency has a closed form (139.16 MHz for a 10 um void, equal to brute force) and the front-echo tail sets a floor of 130 MHz. POD (a-hat vs a, 88 voids): a90/95 of the phase-aware detector is 12.4 / 13.9 / 57.6 um at 150 / 200 / 300 MHz (both 300 MHz values are extrapolated beyond the largest void tested, 34 um, so they are not compared: at 300 MHz the phase POD curve lies below the amplitude curve from 4 to 24.5 um, and the phase advantage holds only at 150 and 200 MHz, inside the tested range; 300 MHz was taken out of the superiority gate on 2026-11-15 after an outside review) against 16.6 / 19.3 / 101.6 um for amplitude only, under the same baseline and threshold rule. Synthetic: 1-D plane-wave longitudinal layers, a Gaussian lateral PSF, no refraction aberration, silicon attenuation set to 0 (unverified), no kissing bonds. Where the numbers come from: synthetic; this PoC has no reduced version, so CI runs the same code (an independent rerun on 2026-11-13 matched the a90/95 values). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sam_hybrid_bonding_voids.py)

- Fullseye ops used: `acoustic_layer_stack` · `acoustic_interface_coefficients` · `acoustic_material_table` · `pulse_echo_ascan` · `echo_phase_polarity` · `sam_cscan` · `sam_frequency_tradeoff` · `pod_ahat_fit` · `pod_from_ahat` · `pod_false_call`

- Terms: SAM — An instrument that scans focused ultrasound over a specimen and images internal interfaces or defects from echo amplitude, phase, or arrival time.; Airy — The formula for a parallel plate's transmittance obtained by summing its infinite series of multiple reflections.

</details>
</div>
</div>

<a id="d-poc-lidar-terrain-change"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_lidar_terrain_change/01_geometry.png"><img src="../../articles/assets/poc/poc_lidar_terrain_change/story.en.gif" alt="Two-epoch airborne LiDAR: without removing the offset, everything looks dug out" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">Two-epoch airborne LiDAR: without removing the offset, everything looks dug out</a></div>
<p class="vbrief">Subtracting public airborne LiDAR of one park from two years makes the whole area look sunk, as if dug away. <button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Two-epoch airborne LiDAR: without removing the offset, everything looks dug out">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Subtracting public airborne LiDAR of one park from two years makes the whole area look sunk, as if dug away. Aligning the 0.183 m offset on flat ground leaves only the change around the building. On a synthetic slope where change covers much of the scene, alignment absorbs the change and the volume collapses.

- Ground points of public airborne LiDAR (USGS 3DEP, a 500 m square of Forest Park in St. Louis, 2012 and 2017, public domain) were averaged into 1 m cells with Fullseye's `elevation_map` and subtracted. Subtracted as is, the whole block looks 0.183 m lower, and the 130595 cells with ground points in both years give a phantom net volume of −23619 m3. Aligning on the median of flat ground (slope under 5 degrees) brings the net to +280 m3 (4 % of the 0.049 m NMAD per cell), leaving only the change around the museum (2.1 % of the valid cells). The cause of the offset is unresolved (the geoid difference explains only +0.027 m), and whether the change area is real change or a classification difference cannot be told. On a synthetic slope (25 degrees, an excavation and a deposit of known volume) the expected "cos shrinkage on a slope" never appears: the excavated volume stays at −0.011 % from 0 to 40 degrees. What breaks is the registration: when the changed area covers 33 % of the scene, all-correspondence alignment absorbs the change itself and the net volume collapses from a true −30.4 m3 to −3.8 m3, while a no-change control already fabricates 83.8 m3 of phantom excavation. Where the numbers come from: the synthetic run of this PoC, with a gate comparing the headline numbers against their record. The real-data numbers are the record of a local run on 2026-11-15; CI has no data and checks only the shape of that record. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lidar_terrain_change.py)

- Fullseye ops used: `chamfer_distance` · `color_bar` · `dem_hillshade` · `dem_slope` · `elevation_map` · `estimate_normals` · `estimate_oriented_normals` · `fit_plane_3d` · `icp_point2point_3d` · `median` · `ransac_plane` · `text_box` · `voxel_grid_downsample`

- Terms: LiDAR — A sensor that measures range using laser light, commonly by time of flight, to produce a three-dimensional point cloud.

</details>
</div>
</div>

<a id="d-poc-moire-alignment"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_moire_alignment/02_one_nm_steps.png"><img src="../../articles/assets/poc/poc_moire_alignment/story.en.gif" alt="Two invisible gratings: moiré fringes read nanometre shifts (synthetic)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">Two invisible gratings: moiré fringes read nanometre shifts (synthetic)</a></div>
<p class="vbrief">Lithography must overlay a mask and a wafer to nanometres. <button type="button" class="vq" data-ask="poc_moire_alignment" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Two invisible gratings: moiré fringes read nanometre shifts (synthetic)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Lithography must overlay a mask and a wafer to nanometres. Overlaid gratings too fine for the camera make fringes, and with white noise only, a synthetic test read nanometre steps to 0.08 nm. Real alignment accuracy is far coarser, set by systematic errors such as mark asymmetry and gap, which the test leaves out.

- Alignment in lithography and nanoimprint overlays a mask and a wafer to nanometres. Two gratings of slightly different pitch (mask 2.00 µm, wafer 2.04 µm) are each erased by the camera blur (the direct image has a standard deviation of 9E-6), yet overlaid they make 102 µm fringes that magnify the shift fiftyfold. Eight ops (`moirealign`, category `moire_align` of `opsoptics`): magnification and capture range, the Talbot effect of the proximity gap, the synthetic mark image, the fringe phase by lock-in (least squares at the known frequency) or by Takeda's FFT method, phase to shift, the differential pair, reading a single, differential or four-quadrant 2-D mark, and the noise lower bound. The magnification depends on which grating moves: measured from the images 50.000 for the wafer and 51.000 for the mask (the often quoted M = `p_w`/|Δp| is the mask-moving case). Eleven 1 nm steps are read with an RMS error of 0.08 nm, and the Monte-Carlo spread matches the phase lower bound (Rife-Boorstyn times the Hann factor 1.5 times 2 for a noisy reference) with a ratio of 1.00. The baseline (a resolvable 20 µm bar mark read by cross-correlation and parabolic sub-pixel interpolation) has an RMS error of 1.0 nm on the 1 nm steps (12 times the moiré's) and 6.95 nm at a 40 nm shift (91 times), so the ratio depends on the shift chosen; most of it is the parabola's bias (it reads 17 % short), and the random error alone differs only 2.5-fold (0.077 vs 0.192 nm), with the breakdown printed. With a coarser camera (0.5 to 2 µm pixels) the correlation worsens 2.3-fold while the moiré stays within its scatter (0.080 to 0.063 nm, while correlation goes 0.211 to 0.487 nm, 24 trials). Two pairs with opposite pitch differences cancel a 300 nm drift of the whole mark (one pair alone is off by 300/M = 6.2 nm) and a 30 % illumination tilt to within 0.022 nm, and a 2 % camera-scale error moves the reading by 0.007 nm because the conversion depends only on the pitches (the correlation is off by the full 2 %). A four-quadrant 2-D mark reads (11.95, −25.00) nm. The reading wraps every pitch (1.01 µm for the differential pair); a coarse correlation fixes the order and reads 0 to 5 µm with 0.14 nm RMS. Across a proximity gap the fringes return at the Talbot length (the lensless self-image distance 2p²/λ) of 14.5 µm and flip sign at half of it, and a flip between reference and measurement makes the reading jump by half a period (1020 nm). Honest limit: the 0.1 nm figures are a white-noise floor; published alignment accuracies of 10 to 30 nm are set by systematic errors such as mark asymmetry, gap and tilt. Where the numbers come from: the full run of 2026-11-15. The reduced CI run differs slightly in some values, and a gate compares the headline numbers with the corresponding full/reduced record. Nothing learned, nothing calibrated, 33 gates. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_moire_alignment.py)

- Fullseye ops used: `arrow` · `axes_frame` · `axes_transform` · `data_to_pixel` · `grid_lines` · `legend_box` · `moire_differential_shift` · `moire_magnification` · `moire_mark_read` · `moire_overlay_image` · `moire_phase` · `moire_phase_crlb` · `moire_phase_to_shift` · `moire_talbot_gap` · `nice_ticks` · `plot_series` · `text_box` · `ticks`

- Terms: Moiré — A long-period fringe produced at the difference spatial frequency when two patterns with slightly different pitch or orientation are superposed.

</details>
</div>
</div>

<a id="capabilities"></a>
## What it can do

101 topics, each with an explanation page (how to use it, and its limits) and runnable examples.

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><img src="../../articles/assets/poc/poc_surface_defect_classifiers/story.en.gif" alt="Find" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Find</div>
<details markdown="1">
<summary>Details</summary>

- Segment regions, select them, and count: [explanation](../../capabilities/blob-and-region.md) _(ja)_ · examples [`poc_cell_counting`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cell_counting.py) · [`poc_particle_sizing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_particle_sizing.py) · [`poc_real_coin_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_coin_metrology.py) · [`poc_dense_bubble_count`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dense_bubble_count.py)
- Separating crop from weeds in field RGB by colour and texture, and grading weed cover at declared edges (no learned network): [explanation](../../capabilities/crop-weed-cover-grade.md) _(ja)_ · examples [`poc_weed_rice_ratio`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weed_rice_ratio.py)
- Separate thickness from material with two X-ray energies (dual-energy and photon-counting X-ray: spectrum, energy windows, basis decomposition, effective Z): [explanation](../../capabilities/dual-energy-xray-material-discrimination.md) _(ja)_ · examples [`poc_dual_energy_xray`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dual_energy_xray.py)
- Fix the text inside an image against the string it should read: [explanation](../../capabilities/fix-text-in-images.md) _(ja)_ · examples [`fix_text_in_image`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/fix_text_in_image.py) · [`poc_glyph_typo_detection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_glyph_typo_detection.py)
- Flag what differs from aligned good samples (a per-pixel variation model with a declared false-alarm rate): [explanation](../../capabilities/good-sample-variation-model.md) _(ja)_ · examples [`poc_good_sample_variation_model`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_good_sample_variation_model.py) · [`anomaly_eval_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/anomaly_eval_metrics.py)
- OCR pre-processing (deskew, local binarisation, line extraction): [explanation](../../capabilities/ocr-preprocessing.md) _(ja)_ · examples [`gallery2d_segmentation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/gallery2d_segmentation.py) · [`poc_matrix_code_reading`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_matrix_code_reading.py) · [`gallery2d_region`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/gallery2d_region.py)
- Flag patches that leave what good samples look like (classical features, a normal distribution per position or a memory bank, and a recall-guaranteeing operating point): [explanation](../../capabilities/patch-feature-anomaly-detection.md) _(ja)_ · examples [`poc_patch_anomaly`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_patch_anomaly.py) · [`anomaly_eval_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/anomaly_eval_metrics.py)
- Why a thin groove disappears in a PL image — the carrier-diffusion PSF and the kind of defect decide the visibility (PL/EL inspection of wafers and solar cells): [explanation](../../capabilities/pl-carrier-diffusion-visibility.md) _(ja)_ · examples [`poc_si_wafer_pl_defect_visibility`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_si_wafer_pl_defect_visibility.py)
- Find small point-like targets and locate them below the pixel: [explanation](../../capabilities/point-target-detection.md) _(ja)_ · examples [`poc_search_sweep_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_search_sweep_width.py) · [`poc_astro_photometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_astro_photometry.py)
- Template matching that survives uneven light, highlights and occlusion (compare the direction of brightness change as codes, and refuse templates that cannot fix a position): [explanation](../../capabilities/robust-code-matching.md) _(ja)_ · examples [`poc_code_matching_breakdown`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_code_matching_breakdown.py)
- Find hybrid-bond voids by the phase of the ultrasonic echo, not its brightness (scanning acoustic microscope C-scans, the frequency trade-off, POD): [explanation](../../capabilities/sam-bond-voids.md) _(ja)_ · examples [`poc_sam_hybrid_bonding_voids`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sam_hybrid_bonding_voids.py)
- Locate a known 3-D part in a point cloud with six degrees of freedom: [explanation](../../capabilities/six-dof-surface-pose.md) _(ja)_ · examples [`poc_registration_basin`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py) · [`poc_real_tless_6dof`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_tless_6dof.py)
- Surface relief defects, from lighting design to detection: [explanation](../../capabilities/surface-defects-with-lighting.md) _(ja)_ · examples [`illumination_design_demo`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/illumination_design_demo.py) · [`photometric_stereo`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/photometric_stereo.py) · [`poc_bump_coplanarity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bump_coplanarity.py) · [`poc_surface_defect_classifiers`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_surface_defect_classifiers.py)
- Locate a part by template matching and move the measurement model with it: [explanation](../../capabilities/template-alignment.md) _(ja)_ · examples [`poc_template_tracking`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_template_tracking.py) · [`gallery2d_contour_measure`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/gallery2d_contour_measure.py) · [`poc_search_sweep_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_search_sweep_width.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../../articles/assets/poc/poc_telecentric_metrology/story.en.gif" alt="Measure" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Measure</div>
<details markdown="1">
<summary>Details</summary>

- Estimate the camera intrinsic matrix K from multiple planar views (Zhang): [explanation](../../capabilities/camera-intrinsics-calibration.md) _(ja)_ · examples [`camera_intrinsics_calibration`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/camera_intrinsics_calibration.py) · [`poc_caltab_chain_truth`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_caltab_chain_truth.py)
- Seeing the complex plane as an area (domain colouring, basins, escape time, flow): [explanation](../../capabilities/complex-plane-fields.md) _(ja)_ · examples [`poc_complex_plane_fields`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_complex_plane_fields.py)
- The distance at which a periodic pattern aliases on a sampling lattice, and the time-to-contact that stripes corrupt — in closed form (compound eyes and inspection cameras): [explanation](../../capabilities/compound-eye-aliasing-and-ttc.md) _(ja)_ · examples [`poc_zebra_stripes_fly_eye`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zebra_stripes_fly_eye.py)
- Re-measure a camera's datasheet numbers with the EMVA 1288 procedure, and see how much in-camera processing moves them (Linear and General): [explanation](../../capabilities/emva1288-camera-datasheets.md) _(ja)_ · examples [`poc_emva1288_sensor`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_emva1288_sensor.py) · [`poc_emva1288_in_camera_processing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_emva1288_in_camera_processing.py)
- Estimate lens distortion coefficients from straight lines (plumb-line, no board): [explanation](../../capabilities/estimate-lens-distortion.md) _(ja)_ · examples [`estimate_lens_distortion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/estimate_lens_distortion.py)
- Fourier ptychography (oblique LED illumination, phase retrieval to a high-NA amplitude and phase, refused unless it converges): [explanation](../../capabilities/fourier-ptychography.md) _(ja)_ · examples [`poc_fourier_ptychography`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fourier_ptychography.py)
- Put measurements on the Earth (ECEF, height frames, local ENU): [explanation](../../capabilities/geodetic-frames.md) _(ja)_ · examples [`poc_geodetic_height_frames`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_geodetic_height_frames.py) · [`poc_geodetic_benchmarks_real`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_geodetic_benchmarks_real.py) · [`dem_geodesy_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/dem_geodesy_tour.py)
- Grating interferometry (Talbot / Talbot-Lau): transmission, differential phase and dark field from one phase-stepping scan: [explanation](../../capabilities/grating-interferometry.md) _(ja)_ · examples [`poc_grating_interferometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_grating_interferometry.py)
- Industrial OCT (spectral interferogram, k-linearisation, dispersion compensation, A/B-scans, layer thickness via the group index): [explanation](../../capabilities/industrial-oct.md) _(ja)_ · examples [`poc_industrial_oct`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_industrial_oct.py)
- Inner diameter of a round part, all the way to millimetres: [explanation](../../capabilities/inner-diameter-in-mm.md) _(ja)_ · examples [`example_inner_diameter_mm`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_inner_diameter_mm.py) · [`poc_dimensional_inspection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dimensional_inspection.py) · [`poc_real_coin_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_coin_metrology.py)
- Indirect time-of-flight (phase-based): multi-frequency unwrapping and how it breaks (wrapping, multipath, flying pixels, harmonics, ambient light): [explanation](../../capabilities/itof-multifreq.md) _(ja)_ · examples [`poc_itof_multifreq`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_itof_multifreq.py)
- Speckle sets the error floor of laser sheet-of-light (coherent imaging, speckle statistics and triangulation uncertainty): [explanation](../../capabilities/laser-speckle-floor.md) _(ja)_ · examples [`poc_laser_line_speckle_floor`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_laser_line_speckle_floor.py)
- Predict how far interreflection in concave parts throws fringe projection and ToF off, before measuring (global light transport, direct/global separation, micro phase shifting): [explanation](../../capabilities/light-transport.md) _(ja)_ · examples [`poc_interreflection_fringe_error`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_interreflection_fringe_error.py)
- Per-pixel lock-in demodulation (time-correlation imaging: amplitude, phase and DC; ring-light normals, coded-light separation, thermal waves): [explanation](../../capabilities/lockin-demodulation.md) _(ja)_ · examples [`poc_lockin_imaging`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lockin_imaging.py)
- How much of that number is your measuring, not your process (gauge R&R and measurement uncertainty): [explanation](../../capabilities/measurement-system-and-uncertainty.md) _(ja)_ · examples [`poc_measurement_system_analysis`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_measurement_system_analysis.py)
- Moiré alignment (two gratings of slightly different pitch, fringe phase, nanometre shift, differential pairs and the Talbot gap): [explanation](../../capabilities/moire-alignment.md) _(ja)_ · examples [`poc_moire_alignment`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_moire_alignment.py)
- Find micrometre dents on glossy surfaces from the mirror image of a fringe screen (phase-measuring deflectometry): [explanation](../../capabilities/phase-measuring-deflectometry.md) _(ja)_ · examples [`poc_phase_measuring_deflectometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_phase_measuring_deflectometry.py)
- Measure stress by photoelasticity (stress field, fringes, polarisation images, retardation and axis): [explanation](../../capabilities/photoelasticity.md) _(ja)_ · examples [`poc_photoelasticity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photoelasticity.py)
- Flatness of a surface from a 3-D point cloud: [explanation](../../capabilities/planarity-from-point-cloud.md) _(ja)_ · examples [`geometry_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/geometry_metrology.py) · [`poc_bump_coplanarity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bump_coplanarity.py) · [`poc_scan_to_bim_asbuilt`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_scan_to_bim_asbuilt.py)
- Which flaw size will you actually find (probability of detection and a90/95, MIL-HDBK-1823A): [explanation](../../capabilities/probability-of-detection.md) _(ja)_ · examples [`poc_pod_lighting`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pod_lighting.py)
- A mean line that deep scratches and spikes cannot drag (robust Gaussian-regression and spline filters, for profiles and surfaces): [explanation](../../capabilities/robust-gaussian-spline-profile-filter.md) _(ja)_ · examples [`poc_robust_profile_filter`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_robust_profile_filter.py) · [`example_robust_profile_filter`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_robust_profile_filter.py)
- Detect fine scratches and measure their width: [explanation](../../capabilities/scratch-detection-and-width.md) _(ja)_ · examples [`example_scratch_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_scratch_width.py) · [`poc_crack_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crack_width.py) · [`poc_solar_el_inspection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solar_el_inspection.py)
- Measure how much the bright SEM edge inflates a dimension, with ground truth: [explanation](../../capabilities/sem-edge-effect-metrology.md) _(ja)_ · examples [`poc_sem_wafer_defect_edge_bias`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_wafer_defect_edge_bias.py)
- Measure the same particles in scanning and transmission images and compare both size biases: [explanation](../../capabilities/sem-tem-same-particle.md) _(ja)_ · examples [`poc_sem_tem_same_particle`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_tem_same_particle.py)
- Sequential lens-design metrics (ideal lens surface, encircled energy, tangential / sagittal MTF, through-focus MTF): [explanation](../../capabilities/sequential-lens-design-metrics.md) _(ja)_ · examples [`optical_design_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/optical_design_metrics.py) · [`poc_zoom_configurations`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zoom_configurations.py) · [`poc_lens_global_search`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_global_search.py) · [`poc_lens_merit_operands`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_merit_operands.py) · [`poc_lens_solves_afocal`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_solves_afocal.py)
- Measure the shape of black-glossy and glass parts from polarisation (shape from polarisation, the ambiguity set, refractive index): [explanation](../../capabilities/shape-from-polarization.md) _(ja)_ · examples [`poc_shape_from_polarization`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_shape_from_polarization.py)
- Fit a physical model's coefficients to real images (sim-to-real calibration) — no number for a coefficient the images do not determine, the determined combination and the reason instead: [explanation](../../capabilities/sim-to-real-calibration.md) _(ja)_ · examples [`simcal_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/simcal_tour.py) · [`simcal_checks_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/simcal_checks_tour.py)
- Measure dimensions from an image, below the pixel: [explanation](../../capabilities/subpixel-2d-metrology.md) _(ja)_ · examples [`poc_dimensional_inspection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dimensional_inspection.py) · [`poc_screw_thread_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_screw_thread_metrology.py) · [`poc_calipers_under_illusion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_calipers_under_illusion.py)
- Telecentric lenses for dimensional metrology (chief-ray angle, magnification versus height, vignetting and blur): [explanation](../../capabilities/telecentric-metrology.md) _(ja)_ · examples [`poc_telecentric_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_telecentric_metrology.py)
- A virtual transmission electron microscope (electron wavelength, CTF, phase-contrast images, defocus from Thon rings, correction): [explanation](../../capabilities/tem-phase-contrast-and-ctf.md) _(ja)_ · examples [`poc_tem_ctf_thon_rings`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tem_ctf_thon_rings.py)
- Slope, flow and line of sight on a terrain: [explanation](../../capabilities/terrain-and-visibility.md) _(ja)_ · examples [`poc_dem_terrain`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dem_terrain.py) · [`dem_terrain_analysis_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/dem_terrain_analysis_tour.py)
- Measuring one 3-D scene with indirect and direct time of flight: [explanation](../../capabilities/tof-camera.md) _(ja)_ · examples [`poc_tof_camera`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tof_camera.py)
- A virtual SEM — solve the electron-solid interaction by Monte Carlo and see, scored against measured data, how voltage, detector and charging change the image and the measured line width: [explanation](../../capabilities/virtual-sem-monte-carlo.md) _(ja)_ · examples [`poc_virtual_sem_kv_cd_bse`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_virtual_sem_kv_cd_bse.py)
- Turn a 3-D scan into a volume: [explanation](../../capabilities/volume-from-3d-scan.md) _(ja)_ · examples [`poc_stockpile_volume`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_stockpile_volume.py) · [`poc_lidar_terrain_change`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lidar_terrain_change.py)
- What a picture cannot check (integrator order, Lyapunov spectrum, bifurcations, correlation dimension, minimal surfaces): [explanation](../../capabilities/what-a-picture-cannot-check.md) _(ja)_ · examples [`poc_what_a_picture_cannot_check`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_what_a_picture_cannot_check.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_polarization_specular/01_raw_polarizer_mosaic.png"><img src="../../articles/assets/poc/poc_polarization_specular/story.en.gif" alt="Light and colour" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Light and colour</div>
<details markdown="1">
<summary>Details</summary>

- Chromatic confocal displacement sensor (glass dispersion, calibration table, return spectrum, height and thickness): [explanation](../../capabilities/chromatic-confocal-sensor.md) _(ja)_ · examples [`poc_chromatic_confocal`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_chromatic_confocal.py)
- Measure colour (XYZ / Lab / colour difference): [explanation](../../capabilities/colour-and-delta-e.md) _(ja)_ · examples [`poc_white_balance`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_white_balance.py) · [`poc_pigment_unmixing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pigment_unmixing.py)
- Run inter-reflections, multiple scattering and iterations to convergence — return the evidence and the remaining error, and no value when it did not converge: [explanation](../../capabilities/convergent-forward-models.md) _(ja)_ · examples [`converge_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/converge_tour.py)
- Optical fibres and light guides (glass dispersion, LP modes, mode field diameter, illumination efficiency): [explanation](../../capabilities/fiber-and-light-guide.md) _(ja)_ · examples [`poc_fiber_light_guide`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fiber_light_guide.py)
- Grating spectrometer and microscope illumination (bandwidth, smile and keystone, Koehler and critical illumination, coaxial half mirror): [explanation](../../capabilities/grating-spectrometer-and-illumination.md) _(ja)_ · examples [`poc_spectrometer_illumination`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_spectrometer_illumination.py)
- Illumination cone versus imaging NA on specular parts (cap intersection, slope bands, dents, scratches and satin): [explanation](../../capabilities/illumination-cone-vs-na.md) _(ja)_ · examples [`poc_illumination_cone_vs_na`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illumination_cone_vs_na.py)
- Count interreflection in concave parts to convergence without losing the photometric truth (3-D view factors, progressive radiosity, an inspection render with bounces): [explanation](../../capabilities/interreflection-to-convergence.md) _(ja)_ · examples [`poc_pocket_interreflection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pocket_interreflection.py)
- Lens design files (read, write and triage sequential .zmx prescriptions): [explanation](../../capabilities/lens-prescription-files.md) _(ja)_ · examples [`poc_lens_file_roundtrip`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_file_roundtrip.py)
- One table of material optical constants (86 glasses, crystals, semiconductors, metals, liquids and plastics from primary literature, with a glass-catalogue importer): [explanation](../../capabilities/material-optical-property-library.md) _(ja)_ · examples [`poc_material_optical_library`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_material_optical_library.py)
- Sorting look-alike foreign matter with NIR hyperspectral imaging (material absorption bands, scattering-layer reflectance, InGaAs band electrons): [explanation](../../capabilities/nir-hyperspectral-sorting.md) _(ja)_ · examples [`poc_hyperspectral_foreign_matter`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_hyperspectral_foreign_matter.py)
- Non-coaxial optics (fold mirrors, beamsplitters, tilted plates, Scheimpflug and ghosts): [explanation](../../capabilities/noncoaxial-optics.md) _(ja)_ · examples [`poc_noncoaxial_optics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_noncoaxial_optics.py)
- Compute reflection, refraction and interference: [explanation](../../capabilities/optics-and-materials.md) _(ja)_ · examples [`glass_and_mirror_optics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/glass_and_mirror_optics.py) · [`appearance_structural_colour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/appearance_structural_colour.py)
- Pixel-shift imaging (full colour from 1-pixel shifts, no aliasing from half-pixel shifts, and where it breaks): [explanation](../../capabilities/pixel-shift-imaging.md) _(ja)_ · examples [`poc_pixel_shift`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pixel_shift.py)
- Remove specular reflection from a four-angle polariser sweep (dielectrics vs metals): [explanation](../../capabilities/polarisation-specular-removal.md) _(ja)_ · examples [`example_polarization_metal`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_polarization_metal.py) · [`poc_polarization_specular`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py) · [`specular_photometric`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/specular_photometric.py)
- Read a polarisation camera's raw frame into Stokes, DoLP and Mueller: [explanation](../../capabilities/polarization-imaging.md) _(ja)_ · examples [`polarization_camera_pipeline`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/polarization_camera_pipeline.py) · [`poc_polarization_specular`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py)
- Turn a Bayer raw frame into a display image, one explainable stage at a time: [explanation](../../capabilities/raw-to-display-isp.md) _(ja)_ · examples [`raw_to_display_isp`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/raw_to_display_isp.py)
- The spectral chain source × object × sensor (Planck, CIE A, LEDs, filters, Si QE, curve products and integrals): [explanation](../../capabilities/spectral-radiometry-chain.md) _(ja)_ · examples [`poc_nir_silicon_transmission`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_nir_silicon_transmission.py)
- TDI line-scan cameras and line-scan lenses (stages and SNR, synchronisation MTF, illumination and MTF across the image height): [explanation](../../capabilities/tdi-linescan-and-lens.md) _(ja)_ · examples [`poc_tdi_linescan`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tdi_linescan.py)
- Thin-film thickness by spectral reflectometry (transfer matrix, interference colour, FFT, model fit, thickness maps): [explanation](../../capabilities/thin-film-reflectometry.md) _(ja)_ · examples [`poc_thin_film_reflectometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thin_film_reflectometry.py)
- How water looks in inspection images (caustics on a pool floor, a bottle seen from the side with its fill line, a wet surface, a hull seen through water): [explanation](../../capabilities/water-inspection-images.md) _(ja)_ · examples [`poc_water_inspection_images`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_inspection_images.py) · [`poc_bottle_pattern_inverse`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bottle_pattern_inverse.py)
- Water and transparent media (ocean waves, Fresnel and refraction at the surface, colour and scattering under water, a bottle as a lens): [explanation](../../capabilities/water-transparent-media.md) _(ja)_ · examples [`poc_water_transparent_media`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_transparent_media.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../../articles/assets/poc/poc_industrial_oct/story.en.gif" alt="Waves and signals" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Waves and signals</div>
<details markdown="1">
<summary>Details</summary>

- Beamform for direction, separate range from velocity: [explanation](../../capabilities/beamforming-and-range-doppler.md) _(ja)_ · examples [`poc_multibeam_bathymetry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_multibeam_bathymetry.py) · [`poc_bev_sensor_fusion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bev_sensor_fusion.py)
- One beat (membrane modes, fringes, diffraction orders, print moire, and turning tone into ink): [explanation](../../capabilities/beats-fringes-and-screens.md) _(ja)_ · examples [`poc_beats_fringes_and_screens`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_beats_fringes_and_screens.py)
- Cavity optics, the quantum-noise budget and a known waveform in coloured noise, in closed form (the gravitational-wave detector's equations for inspection interferometers, vibrometers and AE): [explanation](../../capabilities/gw-interferometer-quantum-noise-and-matched-filter.md) _(ja)_ · examples [`poc_gw_detector_pseudo_simulation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_gw_detector_pseudo_simulation.py)
- Periodic defects in a 1-D signal: [explanation](../../capabilities/periodic-defects-in-1d-signals.md) _(ja)_ · examples [`poc_web_roll_periodicity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_web_roll_periodicity.py) · [`poc_rail_corrugation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rail_corrugation.py) · [`poc_bearing_diagnosis`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bearing_diagnosis.py)
- Diagnose faults from vibration and sound: [explanation](../../capabilities/vibration-and-acoustics.md) _(ja)_ · examples [`poc_bearing_diagnosis`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bearing_diagnosis.py) · [`poc_rail_corrugation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rail_corrugation.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../../articles/assets/poc/poc_real_walnut_cbct/story.en.gif" alt="Reconstruct and correct" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Reconstruct and correct</div>
<details markdown="1">
<summary>Details</summary>

- Reconstruct cone-beam, helical and laminography scans on one geometry (industrial CT): [explanation](../../capabilities/ct-scan-modes.md) _(ja)_ · examples [`ct_scan_modes`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/ct_scan_modes.py)
- Correct lens distortion over a whole image (barrel, pincushion, tangential): [explanation](../../capabilities/lens-distortion-correction.md) _(ja)_ · examples [`lens_undistort`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/lens_undistort.py)
- Reconstruct slices from projections (CT): [explanation](../../capabilities/tomography-reconstruction.md) _(ja)_ · examples [`poc_ct_fidelity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_fidelity.py) · [`poc_ct_void_morphology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_void_morphology.py)
- Carve a solid out of silhouettes (visual hull): [explanation](../../capabilities/visual-hull-from-silhouettes.md) _(ja)_ · examples [`space_carving`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/space_carving.py) · [`poc_livestock_body_volume`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_livestock_body_volume.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../../articles/assets/poc/poc_ai_built_inspection_scored/story.en.gif" alt="Build a workflow" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Build a workflow</div>
<details markdown="1">
<summary>Details</summary>

- Align and stack: [explanation](../../capabilities/align-and-stack.md) _(ja)_ · examples [`poc_astro_photometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_astro_photometry.py) · [`poc_registration_basin`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py)
- Carry an image through points, point clouds, volumes, meshes and graphs — and back: [explanation](../../capabilities/convert-between-representations.md) _(ja)_ · examples [`poc_bga_ball_type_roundtrip`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bga_ball_type_roundtrip.py) · [`representation_roundtrip`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/representation_roundtrip.py) · [`representation_conversion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/representation_conversion.py) · [`type_connectivity_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/type_connectivity_tour.py)
- Compare against a golden image — align, diff, count defects, judge the lot: [explanation](../../capabilities/golden-compare.md) _(ja)_ · examples [`golden_compare`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/golden_compare.py)
- Validate a recipe and spec on known good/bad sets before deployment, and measure the margins: [explanation](../../capabilities/inspection-fixture.md) _(ja)_ · examples [`inspection_fixture`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/inspection_fixture.py)
- Inspect a folder in one call — batch, judge against a spec, aggregate, SPC, report, audit log: [explanation](../../capabilities/inspection-workflow.md) _(ja)_ · examples [`inspection_workflow`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/inspection_workflow.py)
- Budget lens manufacturing tolerances by MTF and yield: [explanation](../../capabilities/lens-tolerancing.md) _(ja)_ · examples [`poc_lens_tolerancing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_tolerancing.py)
- Reuse validation, neighbourhoods and transform kernels: [explanation](../../capabilities/reuse-computation-results.md) _(ja)_ · examples [`perf_pointcloud_descriptors`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_pointcloud_descriptors.py) · [`perf_monogenic_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_monogenic_metrics.py) · [`perf_prepared_volume_probe`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_prepared_volume_probe.py) · [`perf_polarization_analyze`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_polarization_analyze.py) · [`perf_hankel_plan_and_piv_stream`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_hankel_plan_and_piv_stream.py)
- Reading scientific data files (FITS, NIfTI, MRC, OME-TIFF, E57): [explanation](../../capabilities/scientific-data-files.md) _(ja)_ · examples [`poc_real_file_formats`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_file_formats.py)
- Write typed op results as JSON and read them back bit-for-bit: [explanation](../../capabilities/typed-results-as-json.md) _(ja)_ · examples [`typed_results_json`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/typed_results_json.py)
- Render typed op results as Markdown, with an exact JSON block to read back: [explanation](../../capabilities/typed-results-as-markdown.md) _(ja)_ · examples [`typed_results_markdown`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/typed_results_markdown.py)
- Write typed inspection results to an Excel (.xlsx) report: [explanation](../../capabilities/xlsx-report.md) _(ja)_ · examples [`xlsx_report`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/xlsx_report.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="../thumbs/driving_evolution.jpg" alt="Show" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh">Show</div>
<details markdown="1">
<summary>Details</summary>

- Turn results into figures people can read: [explanation](../../capabilities/figures-and-annotation.md) _(ja)_ · examples [`poc_colormap_readability`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_colormap_readability.py) · [`poc_dem_terrain`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dem_terrain.py)
- Turn results into one self-contained page you can touch (tabs, badges, 3-D, video, languages): [explanation](../../capabilities/interactive-poc-viewer.md) _(ja)_ · examples [`interactive_poc_viewer`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/interactive_poc_viewer.py) · [`interactive_anim3d_viewer`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/interactive_anim3d_viewer.py)
- Draw lines and regions without knowing the background colour: [explanation](../../capabilities/inverted-colour-overlays.md) _(ja)_ · examples [`annotate_paper_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/annotate_paper_tour.py)
- Draw a point cloud as a colour picture: [explanation](../../capabilities/point-cloud-to-picture.md) _(ja)_ · examples [`points_render_basics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/points_render_basics.py) · [`poc_flybrain_pointcloud`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_flybrain_pointcloud.py)
- Put text and tables exactly where you want them on an image: [explanation](../../capabilities/text-and-tables-on-images.md) _(ja)_ · examples [`annotate_paper_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/annotate_paper_tour.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><img src="../../articles/assets/poc/poc_optics_drawings/story.en.gif" alt="Draw" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">Draw</div>
<details markdown="1">
<summary>Details</summary>

- Turn a photograph into a single line (stipple, tour, rotating circles): [explanation](../../capabilities/one-stroke-drawing.md) _(ja)_ · examples [`poc_one_stroke_epicycles`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_one_stroke_epicycles.py)
- Optical drawings (lens layouts, vision-setup drawings and ISO 10110 element drawings as SVG / DXF): [explanation](../../capabilities/optics-drawings.md) _(ja)_ · examples [`poc_optics_drawings`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py)
- Photographing a 3-D scene through the actual lens prescription (depth of field, cat's-eye bokeh, corner illumination, colour fringes, ghosts): [explanation](../../capabilities/photograph-through-prescription.md) _(ja)_ · examples [`poc_photograph_through_prescription`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photograph_through_prescription.py)
- Pictures that carry their own ground truth (illusions, endless drawing, seamless loops): [explanation](../../capabilities/pictures-that-carry-their-own-truth.md) _(ja)_ · examples [`poc_illusions_and_perpetual_drawing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illusions_and_perpetual_drawing.py)
- Prescription-based plenoptic camera: [explanation](../../capabilities/plenoptic-camera.md) _(ja)_ · examples [`poc_plenoptic_camera`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_plenoptic_camera.py)
- Theorems as pictures (Apollonian, Ford, geodesic dome, phyllotaxis, IFS, space-filling curves): [explanation](../../capabilities/theorems-as-pictures.md) _(ja)_ · examples [`poc_theorems_as_pictures`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_theorems_as_pictures.py)

</details>
</div>
</div>

[All 189 usage examples that are not PoCs](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/README.md)

## Figure licences (share-alike)

- **Tracking through a pillar with a Kalman filter**: This figure is adapted from LASIESTA (C. Cuevas, E. M. Yáñez, N. García, CVIU 152, 2016; GTI, Universidad Politécnica de Madrid) (source: https://www.gti.ssr.upm.es/data/lasiesta_database) and licensed CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/), not Apache-2.0; changes are listed in [NOTICE](https://github.com/furuse-kazufumi/fullseye/blob/master/NOTICE). [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [LASIESTA](https://www.gti.ssr.upm.es/data/lasiesta_database)

<a id="more-exhibits"></a>
## What you see, and the measured number

Every number is measured against ground truth the PoC planted itself (closed form, analytic solution or published value); running the PoC prints the same value.

**Inspection and appearance**

<a id="d-poc-ct-casting-sparse-views"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_ct_casting_sparse_views/04_dual_energy.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_ct_casting_sparse_views/01_slices.png"><img src="../../articles/assets/poc/poc_ct_casting_sparse_views/story.en.gif" alt="CT of Casting Voids: The RMSE Winner Lost on Void Volume Measured by Deficit (32³ synthetic; binarised volume reverses it)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_ct_casting_sparse_views/04_dual_energy.png">CT of Casting Voids: The RMSE Winner Lost on Void Volume Measured by Deficit (32³ synthetic; binarised volume reverses it)</a></div>
<p class="vbrief">Voids in a synthetic aluminium casting were scanned with cone-beam CT and rebuilt by several methods. <button type="button" class="vq" data-ask="poc_ct_casting_sparse_views" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: CT of Casting Voids: The RMSE Winner Lost on Void Volume Measured by Deficit (32³ synthetic; binarised volume reverses it)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Voids in a synthetic aluminium casting were scanned with cone-beam CT and rebuilt by several methods. With 12 views, the method last by image error sized the voids best when volume is counted as missing material. Cutting the image at half density flips that order, so the result rests on the measure and a coarse grid.

- Three ellipsoidal voids (24 to 84 voxels) sit in an aluminium casting (32³ at 0.25 mm), scanned by cone-beam CT under three conditions. The ground truth is the analytic ellipsoids themselves: the drawn void volumes match 4/3πabc within 0.2 %, the discrete projector matches the closed-form projections to 4.0 % relative L2 (2.6 % at 64³), and the projector pair is adjoint to 3.8e-16. The data are closed-form projections plus noise, not the discrete projector the reconstructions use. By RMSE, 36 views over 360° rank OS-SART ≈ SIRT 0.031 < TV 0.032 < FDK 0.053, while at 12 views and over 110° TV moves to first (0.77 and 0.78 of the better algebraic method). Yet at 12 views FDK, last by RMSE, measures void volume from the attenuation deficit within 0.9 % of the closed form, better than TV at 5.9 %. Binarised at half the aluminium value, the order reverses (FDK 26.7 %, TV 7.4 %). The deficit measure is preferred because binarising biases even the true volume by 16.7 %, but the claim that the RMSE winner need not win on volume holds for this set-up only: 32³, three voids, deficit-measured volume and a TV weight of 3e-3; grid size, void shape and count and the segmentation were not varied (at 24³, 8 of 32 gates gave a different answer; narrowed on 2026-11-15 after an outside review). Over 110° FDK finds none of the voids. Thresholding at half the aluminium value biases even the true volume by 16.7 %, so any method that looks better than that is flagged as cancelling biases. The TV weight 3e-3 was chosen on a separate calibration casting; a five-point hindsight sweep on the evaluation casting agrees over 110° but prefers 1e-2 at 12 views (2.4 % lower RMSE), and TV's deficit-based void-volume error moves from 2.3 % to 59 % with the weight (so FDK beating TV holds for this way of picking the weight). Redrawing the noise with four other seeds does not flip any ranking. Dual energy measures the steel insert at −8.7 % and pays with 41.65 times the noise in the aluminium basis (closed form 41.00). Monochromatic, Gaussian noise, convex voids and illustrative attenuation coefficients. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_casting_sparse_views.py)

- Fullseye ops used: `ct_scan_geometry` · `fdk_reconstruct` · `sirt_reconstruct` · `os_sart_reconstruct` · `tv_reconstruct` · `vol_rle_components` · `vol_rle_volume` · `vol_rle_centroid` · `ct_forward_project` · `ct_adjoint_project` · `ellipsoid_projections` · `shepp_logan_3d` · `ellipsoid_phantom` · `ct_dual_energy_reconstruct`

- Terms: cone-beam CT — A CT geometry in which a point source illuminates a flat-panel detector with a cone of X-rays, so one rotation records a whole volume.

</details>
</div>
</div>

<a id="d-poc-surface-defect-classifiers"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><img src="../../articles/assets/poc/poc_surface_defect_classifiers/story.en.gif" alt="Sorting Metal Surface Defects with Trained Classifiers: Scratches Along the Grinding Lay Are Missed 3 Times in 4, and Unseen Pits Are 95 % Rejected" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png">Sorting Metal Surface Defects with Trained Classifiers: Scratches Along the Grinding Lay Are Missed 3 Times in 4, and Unseen Pits Are 95 % Rejected</a></div>
<p class="vbrief">Synthetic ground-metal patches carry scratches, dents and stains, and learned models sort them. <button type="button" class="vq" data-ask="poc_surface_defect_classifiers" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Sorting Metal Surface Defects with Trained Classifiers: Scratches Along the Grinding Lay Are Missed 3 Times in 4, and Unseen Pits Are 95 % Rejected">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Synthetic ground-metal patches carry scratches, dents and stains, and learned models sort them. Only 0.324 of the scratches lying along the lay were found, and the cause is not identified. A single-feature outlier check rejected unseen pits more often than the learned density model did.

- Ground-metal patches (96x96 px) are rendered synthetically with scratches (V-grooves), dents (smooth pits), stains (a brown drop in reflectance) and corrosion pits. Height defects change only the shading and the stain changes only the colour, with a defect weight from 0 to 1. At pixel level, `learn_ndim_norm` learns a normal model from clean metal pixels and `class_ndim_norm` paints the anomalous ones. Stain pixels reach IoU 0.915 with `classify_image_class_lut`, 0.729 with `class_2dim_sup` and 0.535 with `class_2dim_unsup` on standardised channels. The LUT cut is supervised: the error-minimising level on training stain patches and their true masks. Yet a training-free baseline, per-image Otsu thresholding of the chroma, reaches 0.939 and beats it. The LUT's only advantage is painting nothing on a stain-free patch (false positive 0.0000 against 0.51 of the pixels for Otsu). Seven region features train GMM, MLP, SVM and k-NN classifiers. Over five seeds their accuracy is 0.871-0.886 (±0.02). Each stays within 0.41 of the tolerance 3·sqrt(2p(1−p)/n) of a scikit-learn second implementation, and the one-component GMM agrees 100 % with closed-form QDA. Corrosion pits, never trained, are 94.8 % rejected by a log-density threshold set on the validation split, with 6.0 % of known patches rejected. But a one-feature outlier test (number of anomalous connected components, two-sided 2.5 % cuts of the validation split) rejects 97.6 % of the pits with 2.1 % false rejection (98.2 % against 93.9 % over 20 seeds pooled). Rotating the lighting azimuth by 90, 180 and 270° moves the GMM rejection to 80.0, 96.4 and 79.2 %, so 94.8 % is the value of one lighting condition. Permuted labels drop the accuracy to 0.238. The stain's 100 % recall holds because it is the only defect that changes colour, not because a feature leaks the truth. Scratches within 15° of the grinding lay are recalled at 0.324 over 20 seeds pooled (47 of 145, Wilson 95 % interval 0.253-0.404), against 0.944 above 45°. The cause is unidentified: adding a y-gradient feature gives 0.300, using it instead of |dY/dx| gives 0.225, and rotating the lighting azimuth gives 0.050-0.425 (n = 40 each, baseline 0.275). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_surface_defect_classifiers.py)

- Fullseye ops used: `class_ndim_norm` · `learn_ndim_norm` · `classify_image_class_lut` · `class_2dim_sup` · `class_2dim_unsup` · `train_class_gmm` · `classify_class_gmm` · `train_class_mlp` · `classify_class_mlp` · `train_class_svm` · `classify_class_svm` · `train_class_knn` · `classify_class_knn` · `evaluate_class_gmm`

</details>
</div>
</div>

<a id="d-poc-code-matching-breakdown"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_code_matching_breakdown/05_highlight_sweep.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_code_matching_breakdown/01_breakdown_occlusion.png"><img src="../../articles/assets/poc/poc_code_matching_breakdown/story.en.gif" alt="Code matching that survives glare and occlusion" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_code_matching_breakdown/05_highlight_sweep.gif">Code matching that survives glare and occlusion</a></div>
<p class="vbrief">Normalised cross-correlation, the usual template matcher, fails when part of the target is hidden or glare washes it out. <button type="button" class="vq" data-ask="poc_code_matching_breakdown" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Code matching that survives glare and occlusion">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Normalised cross-correlation, the usual template matcher, fails when part of the target is hidden or glare washes it out. Matchers comparing the sign of brightness changes were tested on 40 templates from public real photos. They withstand occlusion far better, yet every method stays weak to rotation.

- Normalised cross-correlation (NCC) compares brightness values, so it is fragile when part of the template is occluded, saturated by a highlight or darkened on one side. Four matchers that compare the direction of brightness change as codes (orientation code matching, increment sign correlation, the selective correlation coefficient and the Radial Reach Filter, re-implemented from the published equations) are added as six codematch ops and scored on 40 templates of 32 x 32 cut from five public CC0 photographs. Half the hits are lost at 10 % occlusion for NCC, 36 % for SCC, 63 % for ISC and 67 % for OCM; at 6 %, 10 %, 44 % and 53 % saturated highlight. All four are weak to rotation (7-9 degrees). SCC selects only pixels whose codes agree, which inflates correlation at unrelated positions (selection bias); taken literally it broke before NCC, and a floor at the uncorrelated usage rate plus 4 sigma fixes it.  **On 11 flat sky templates NCC misses 10 with correlation around 0.82, while the code matchers refuse or answer correctly (no wrong answer). Gates: a brute-force second implementation, the existing NCC, invariance to monotone maps, commutation with rot90 (broken by a probe that swaps the cyclic difference for the absolute one) and a closed-form model of the values at the true position (|z| <= 3.6 over 1,080 trials).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_code_matching_breakdown.py)

- Fullseye ops used: `isc_match` · `ncc_locate` · `ocm_match` · `radial_reach_filter` · `reflect` · `scc_match` · `text_box`

- Terms: OCM — A template-matching method that quantizes each pixel's gradient orientation and compares the resulting orientation codes.

</details>
</div>
</div>

<a id="d-poc-simcal-telecentric"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png"><img src="../../articles/assets/poc/poc_simcal_telecentric/story.en.gif" alt="Calibrating on one real telecentric image, misfits shown" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png">Calibrating on one real telecentric image, misfits shown</a></div>
<p class="vbrief">An imaging model was fitted to a published real image of a tilted alignment plate seen through a telecentric lens. <button type="button" class="vq" data-ask="poc_simcal_telecentric" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Calibrating on one real telecentric image, misfits shown">?</button></p>
<details markdown="1">
<summary>Details</summary>

- An imaging model was fitted to a published real image of a tilted alignment plate seen through a telecentric lens. The magnification came out at 252.14 px/mm, close to the paper's value. Places where the model does not fit are kept and drawn as residual needles on the image.

- An imaging model with plate tilt, orientation, scale, radial distortion k1 and the inverse entrance-pupil distance 1/L (telecentricity) is calibrated with simcal on the ring centrelines of a real 29.5-degree tilted alignment plate (Stark et al., Sci. Rep. 2025, CC BY 4.0). With a noise level independent of the model (local-quadratic pure error, 1.12 px) the absolute chi-square gate fails (p = 7e-9) and the numbers are withdrawn: the 1.35 px residual carries smooth ring-by-ring discrepancy. Adding it as white variance passes all six gates, and only after checking that a ring jackknife agrees with the Laplace uncertainty are numbers reported: 252.14 ± 0.18 px/mm (paper K1 = 252.0) and 1/L = 0.50 ± 0.18 per metre, i.e. the entrance pupil is farther than 1.16 m (2 sigma), which rules out the ordinary f = 100 mm (302 mm) and f = 25 mm lenses.  **On synthetic data the eight coefficients are recovered at the bound, the ordinary lens's 1/L = 3.31 per metre within 0.1 sigma of the closed form, an untilted plate makes the orientation 'no influence', and a low-order discrepancy makes Laplace 2.4 times optimistic, which the jackknife catches. The 2.7-sigma offset of 1/L from zero is unresolved. No training.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_simcal_telecentric.py)

</details>
</div>
</div>

<a id="d-poc-optics-drawings"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><img src="../../articles/assets/poc/poc_optics_drawings/story.en.gif" alt="Setup and lens drawings straight from the optical calculation" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png">Setup and lens drawings straight from the optical calculation</a></div>
<p class="vbrief">In meetings about inspection systems, the lens layout and the setup drawing are the common language. <button type="button" class="vq" data-ask="poc_optics_drawings" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Setup and lens drawings straight from the optical calculation">?</button></p>
<details markdown="1">
<summary>Details</summary>

- In meetings about inspection systems, the lens layout and the setup drawing are the common language. The optical calculation now draws them directly, up to ISO 10110 element drawings. Each written file is read back, and its lines and text are scored against the calculation.

- In inspection and metrology meetings the lens layout and the setup drawing (working distance, field of view, lighting angles) are the common language, and ordering a lens needs an ISO 10110 element drawing. Fullseye evaluated prescriptions with real rays and produced optical budgets, but drew nothing. Eight new ops (`optdraw`, category `drawing` of `opsoptics`) draw a meridional lens layout (surface sags, edges, stop, image plane, real rays aimed at the stop and coloured by field, EFL / BFL / track / image-height dimensions and a prescription table), a side and top view of a vision setup (field-of-view cone, working distance, depth-of-field band, five light families with elevation angles) and an ISO 10110 three-field element drawing whose tolerances come from the `tolerance_analysis` dictionary, and write them as SVG (true scale at 100 %) and DXF R12 with layers and line types using only the standard library. The gates score the files read back, not the picture: two textbook Cooke triplets match their published EFL to 7e-6 and 2e-5, drawn surfaces match the closed-form sphere sag to 6e-7 mm, ray kinks lie on the surfaces to 5e-7 mm, chief rays match `raytrace.chief_ray` to 5e-7 mm and dimension texts match at the printed precision. Telecentric lenses with the entrance pupil at infinity draw too, their chief-ray angles agreeing with `telecentric.chief_ray_angle` (a separate implementation) to 3e-7 degrees. An open-source DXF library (MIT) read all eleven files with zero audit errors.  **Inspecting the setup drawing at full size exposed a real bug: the drawn field of view (sensor × WD / f) and the budget magnification f/(WD − f) disagreed by 14 % in the same drawing, because `optscene.vision_layout` placed the pinhole at the focal length instead of the image distance f·WD/(WD − f); it is fixed, and a gate now counts the pixels of a 12 mm plate in a captured image (124 px against 124.2). Broken drawings turn every gate red. No training, no calibration, 53 gates.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py)

</details>
</div>
</div>

<a id="d-poc-crack-width-timeseries"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_crack_width_timeseries/11_series_video.gif"><img src="../thumbs/poc_crack_width_timeseries.jpg" alt="Crack growth: pixel counting overstates the rate 2.5-fold" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_crack_width_timeseries/11_series_video.gif">Crack growth: pixel counting overstates the rate 2.5-fold</a></div>
<p class="vbrief">The same wall is photographed again over the years to measure how fast a crack widens. <button type="button" class="vq" data-ask="poc_crack_width_timeseries" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Crack growth: pixel counting overstates the rate 2.5-fold">?</button></p>
<details markdown="1">
<summary>Details</summary>

- The same wall is photographed again over the years to measure how fast a crack widens. Thresholding and counting pixels overstated the growth rate by +153.0 %. Integrating the loss of brightness across the crack gets the rate nearly right.

- A wall at 1 px = 0.15 mm, rephotographed for twelve epochs over three years, with a crack opening at a true 0.040 mm/yr. Thresholding and counting pixels understates the width by 25.0 % yet overstates the growth rate by +153.0 %, and invents +0.0117 mm/yr of growth in a control where the width is frozen (the culprit is blur, isolated by switching one nuisance at a time).  **Integrating the intensity deficit gives +3.1 % on the rate and +0.0005 mm/yr on the control. The thresholded rate swings from 0.0241 to 0.1038 mm/yr on initial width alone — it depends on whether a one-pixel step happens to fall inside the observation window.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crack_width_timeseries.py)

</details>
</div>
</div>

<a id="d-poc-laser-line-speckle-floor"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png"><img src="../../articles/assets/poc/poc_laser_line_speckle_floor/story.en.gif" alt="Laser speckle sets the floor of light-section height accuracy" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png">Laser speckle sets the floor of light-section height accuracy</a></div>
<p class="vbrief">When a laser line measures height, speckle, the grainy pattern of interfering light, breaks up the line. <button type="button" class="vq" data-ask="poc_laser_line_speckle_floor" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Laser speckle sets the floor of light-section height accuracy">?</button></p>
<details markdown="1">
<summary>Details</summary>

- When a laser line measures height, speckle, the grainy pattern of interfering light, breaks up the line. Reading position by the centroid still leaves an error of 6.4 µm, close to the floor the formula predicts. Averaging frames of a static part does not help; only moving the part lowers it.

- A sequel to the weld-bead scan: the same laser line, re-rendered by coherent imaging (rough-surface phase, observation pupil, |E|^2) instead of a smooth band plus additive noise; the truth is the height put into the rendering. The three-point log-parabola that beat the brightest-pixel estimator 8.6-fold under additive noise falls to the brightest pixel's error under speckle (12.7 vs 13.1 µm) and is twice as bad as the centroid (6.4 µm, 0.93 of Dorsch's floor C·λ/(2π sin u sin θ) = 6.9 µm) - three samples around the peak follow the brightest grain.  **Averaging 100 frames of a static part leaves the error at 6.91 -> 6.79 µm; moving the part gives 1/sqrt(N) (0.099). The additive-noise model wrongly promises that averaging helps. Errors over aperture and triangulation angle follow the formula with slopes -0.94 / -0.99 at 0.84-0.90 of its value. Four-times-larger pixels blunt the visible contrast from 1.02 to 0.80 yet move the centroid by 1.6e-13 µm.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_laser_line_speckle_floor.py)

</details>
</div>
</div>

<a id="d-poc-weld-bead-scan-angle"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png"><img src="../../articles/assets/poc/poc_weld_bead_scan_angle/story.en.gif" alt="Weld-bead light section: a steeper angle hides the undercut in its own shadow" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png">Weld-bead light section: a steeper angle hides the undercut in its own shadow</a></div>
<p class="vbrief">When a laser line traces a weld bead, a steeper camera angle measures height more finely. <button type="button" class="vq" data-ask="poc_weld_bead_scan_angle" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Weld-bead light section: a steeper angle hides the undercut in its own shadow">?</button></p>
<details markdown="1">
<summary>Details</summary>

- When a laser line traces a weld bead, a steeper camera angle measures height more finely. Even at 28 degrees, part of the undercut groove falls into its own shadow and its depth reads shallow. The shadowed span still looks measured, which makes the loss easy to miss.

- A fillet-weld cross-section is built in closed form with convexity, leg lengths, throat and undercut depth varied along the weld line by known functions, then the triangulation angle is swept from 15 to 70 degrees. Height resolution improves as 1/sin(theta) while any face rising steeper than cot(theta) hides in its own shadow, so the far parent plate turns away exactly at the predicted 37.0 degrees and the far undercut starts vanishing earlier, at 20.8-34.5 degrees (the deeper the groove, the sooner).  **The dangerous parts are that at 28 degrees every cross-section still reports a value while 25 % of the groove span is unmeasured and the depth reads 27 % shallow, and that raising the angle further drops the deepest cross-sections out of the average (true mean drifting 0.260 to 0.047 mm) — a survivorship bias; the optimal angle differs per measurand at 20 / 24 / 36 / 64 degrees.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_bead_scan_angle.py)

</details>
</div>
</div>

<a id="d-poc-glyph-typo-detection"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_glyph_typo_detection/01_sign_before_after.png"><img src="../thumbs/poc_glyph_typo_detection.jpg" alt="Finding and fixing typos in a sign without reading it" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_glyph_typo_detection/01_sign_before_after.png">Finding and fixing typos in a sign without reading it</a></div>
<p class="vbrief">Given the intended text, wrong characters in a sign image can be found without reading the text. <button type="button" class="vq" data-ask="poc_glyph_typo_detection" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Finding and fixing typos in a sign without reading it">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Given the intended text, wrong characters in a sign image can be found without reading the text. Each cell is compared with one specified character, so no 6000-way classifier is needed. On a synthetic sign every planted error was found with no false alarms, then replaced.

- Because the intended string is given as input, no 6000-way classification is needed: each cell is compared against one specified character. The threshold is not guessed but derived from the 95th percentile of the distance between the same character in different typefaces (0.058). The distance is the 99th percentile rather than the mean — a substitution usually keeps one radical and swaps the rest, so the mean sinks the 検/横 pair to 0.0171, below the typeface floor, making it undetectable in principle.  **On a synthetic sign all four planted errors are found with no false alarms, and after replacement the distance drops from 0.0805 to 0.0325, below the floor for all four.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_glyph_typo_detection.py)

</details>
</div>
</div>

<a id="d-poc-weed-rice-ratio"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png"><img src="../../articles/assets/poc/poc_weed_rice_ratio/story.en.gif" alt="Grading weedy rice in paddies from drone photos" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png">Grading weedy rice in paddies from drone photos</a></div>
<p class="vbrief">Aerial photos of rice paddies are graded by how much weedy rice is mixed into the crop. <button type="button" class="vq" data-ask="poc_weed_rice_ratio" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Grading weedy rice in paddies from drone photos">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Aerial photos of rice paddies are graded by how much weedy rice is mixed into the crop. A linear discriminant with no neural network was scored once on 148 held-out test images. The grade matched the annotation a little over half the time, and it broke down on a date from another season.

- UAV paddy RGB is divided into 16 px blocks. A supervised ten-feature Fisher LDA is fitted on train, the grid candidate selected on validation, and 148 test images scored once. Predeclared edges are 5/25/50%.  **Agreement is 0.574 (majority 0.345), kappa 0.424, cover correlation 0.826 and IoU 0.397 (random 0.189). Swapping R/G gives kappa -0.023. Holding out flight dates, one different-season date has within-date correlation 0.14; the bundled split measures other frames from seen flights.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weed_rice_ratio.py)

</details>
</div>
</div>

<a id="d-poc-strain-history"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_strain_history/01_speckle.png"><img src="../thumbs/poc_strain_history.jpg" alt="Image-correlation strain: chaining neighbouring frames cuts the error 31-fold" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_strain_history/01_speckle.png">Image-correlation strain: chaining neighbouring frames cuts the error 31-fold</a></div>
<p class="vbrief">A creep test is followed by photographing a speckle pattern on the part as it slowly stretches. <button type="button" class="vq" data-ask="poc_strain_history" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Image-correlation strain: chaining neighbouring frames cuts the error 31-fold">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A creep test is followed by photographing a speckle pattern on the part as it slowly stretches. Adding up the differences between neighbouring frames was 31x more accurate than comparing every frame with the first. What mattered was the deformation per step, not the number of comparisons.

- One hour of creep in 25 frames, with strain history from accumulating adjacent-frame displacements versus comparing each frame directly with the reference.  **At the end, cumulative errs by 61 µε and direct by 1878 µε — cumulative wins 31x and the textbook crossover in time never appears (it lives on the noise axis instead). Thinning from 24 to 4 steps worsens cumulative from -60 to -606 µε; what matters is the deformation per step, not the number of steps.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_strain_history.py)

</details>
</div>
</div>

<a id="d-inspection-poc-reel"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener"><img src="../thumbs/inspection_poc_reel.jpg" alt="Nine inspection-device PoCs" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener">Nine inspection-device PoCs</a></div>
<p class="vbrief">Nine PoCs progress from polarisation, white-light interferometry and OCT through flash and lock-in thermography, dToF, light field and SEM/TEM to defects on real ground. <button type="button" class="vq" data-ask="inspection_poc_reel" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Nine inspection-device PoCs">?</button></p>
<p class="vm"><a href="https://youtu.be/6XtEJW_w6Xk" target="_blank" rel="noopener">Watch on YouTube</a></p>
<details markdown="1">
<summary>Details</summary>

- Nine PoCs progress from polarisation, white-light interferometry and OCT through flash and lock-in thermography, dToF, light field and SEM/TEM to defects on real ground. Every chapter puts the estimate next to truth and shows its gate and limit, ending with misses. Japanese and English versions exist; the Japanese page links to the Japanese one on YouTube and every other page to the English one.

- The 9 chapters cover polarisation, white-light interferometry, OCT, flash and lock-in thermography, dToF, light field, SEM/TEM, and defects on real ground. Chapters 1, 2 and 4–8 are synthetic; chapter 3 uses public raw automotive-paint SD-OCT spectra (CC BY 4.0), and chapter 9 uses real photo textures (CC0) with synthetic defects. **In chapter 3 the clear coat is 99.7 µm against the microscope truth of 103.3 µm (the match between samples and the paper's table rows is our estimate). In chapter 9 the detection limit is 38 % on real ground and 13 % on synthetic ground at the same noise level.**

- Fullseye ops used: `interferometry.csi_height_map` · `octscan.oct_from_spectra` · `photoncount.dtof_depth` · `lightfield.lf_refocus`

</details>
</div>
</div>

**3-D measurement and geometry**

<a id="d-poc-caltab-chain-truth"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png"><img src="../../articles/assets/poc/poc_caltab_chain_truth/story.en.gif" alt="A Circle-Mark Calibration Plate End to End: fx Is 0.45 % Off Even Without Noise, and the Binary Centroid Sets That Floor" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png">A Circle-Mark Calibration Plate End to End: fx Is 0.45 % Off Even Without Noise, and the Binary Centroid Sets That Floor</a></div>
<p class="vbrief">A calibration plate with circular marks is imaged and taken from point detection to camera calibration, then scored against the true camera. <button type="button" class="vq" data-ask="poc_caltab_chain_truth" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: A Circle-Mark Calibration Plate End to End: fx Is 0.45 % Off Even Without Noise, and the Binary Centroid Sets That Floor">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A calibration plate with circular marks is imaged and taken from point detection to camera calibration, then scored against the true camera. Even without noise the focal length is off by 0.45 %. That floor is set by the centroid of the binarised marks.

- A `create_caltab` circle-mark plate (7x9, 15 mm pitch) is imaged by a synthetic camera with a true K, barrel distortion (k1 = −0.18) and eight poses. The image is rendered by tracing each pixel back to the plate (3x3 samples, 0.7 px blur); the lens is the same Brown–Conrady four-coefficient family as the estimator (implemented separately), so what is independent is the shape of the circle's image and the area sampling. `find_caltab` finds all 63 marks and `camera_calibration_lm` calibrates from them. Without noise the detected marks are 0.0939 px off, 1.01 times the quantisation of a binary centroid, 1/sqrt(6πρ) = 0.0934 px for ρ = 6.08 px, and 0.95-1.02 times it with the plate moved up to 0.6 mm. That quantisation sets a floor of about 0.2 % rms on fx: without noise the fx error is −0.45 % for these eight views, but over 19 layouts with the plate moved it is −0.45 to +0.33 % (rms 0.198 %, 0.96 of the floor prediction), and its sign changes with the layout. Calibrating 40 seeds at image noise σ_I = 0.05, all eight intrinsic and distortion errors are within 4 σ of the LM covariance (largest 3.44 σ; 22 seeds exceed 2 σ; seed 1 alone gives 1.96 σ), and the whitened distance d² is at most 18.2 against the χ²₈ 99.9 % point of 26.1. Pose errors are at most 0.83 of the tolerance propagated from the intrinsic 1 σ. Sweeping the noise from 0.02 to 0.2, the fx deviation grows in proportion to the detection deviation (log-log slope 1.15, 1.04-1.29 over four seed bases) at 0.82-1.14 of the gain predicted by the covariance (this comparison uses no truth: it is self-consistency, and the three checks before it are the ones against the truth). The detection deviation grows only as the 0.57 power of the image noise, so halving the image noise shrinks the part of the calibration error that noise adds by just 1/√2. k2 has a 1 σ of 0.051, as large as its true value of 0.06, and came out with the wrong sign in this layout at seed 1 and in 26 of 40 seeds. A uniform shift of all points (below about 0.07 px) or a uniform magnification is absorbed by cx and fx and cannot be seen. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_caltab_chain_truth.py)

- Fullseye ops used: `create_caltab` · `project_points` · `find_caltab` · `find_marks_and_pose` · `camera_calibration_lm` · `gaussian`

</details>
</div>
</div>

<a id="d-poc-real-stereo-depth"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_real_stereo_depth/01_scene.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_real_stereo_depth/01_scene.png"><img src="../../articles/assets/poc/poc_real_stereo_depth/story.en.gif" alt="Real stereo: too small a disparity range loses the whole foreground" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_real_stereo_depth/01_scene.png">Real stereo: too small a disparity range loses the whole foreground</a></div>
<p class="vbrief">A public real stereo photograph with true disparity is used to check depth measurement. <button type="button" class="vq" data-ask="poc_real_stereo_depth" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Real stereo: too small a disparity range loses the whole foreground">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A public real stereo photograph with true disparity is used to check depth measurement. Setting the disparity search below the true maximum loses the whole foreground, with 95.06 % of pixels wrong. When converting to distance, ignoring a single calibration value bends the shape.

- The first exhibit in this museum measured on a **real photograph** (Middlebury 2014 motorcycle, with ground-truth disparity). The distributor's own note says the holes in the truth are NaN; they are +inf, so `np.nanmedian` reports a median disparity of 44.97 px instead of 42.55 px, while `fill_disparity` and `apply_cmap` — which test with isfinite — handle them correctly.  **The default `max_disp`=16 scores bad2 95.06 %: any search range below the true maximum of 59.91 px loses the whole foreground, so the cliff sits between 48 and 64, which geometry predicts before any measurement. Against a 94.04 % null, SGM scores 15.81 %, and discarding the least confident 40 % takes it to 6.80 %. Converting to metric depth bends the scene: `depth_from_disparity` had no principal-point offset, and ignoring the real doffs of 31.086 px puts points 1.519 to 5.243 times too far — no single scale repairs it, since the best factor of 0.3733 still leaves 958.3 mm RMS over a 2889 mm range, pushing far surfaces +1676 mm out and pulling near ones -926 mm in. The argument was added here, and it reproduces the closed form exactly.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stereo_depth.py)

</details>
</div>
</div>

<a id="d-poc-stockpile-volume"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_stockpile_volume/07_scan_orbit.mp4"><img src="../thumbs/poc_stockpile_volume.jpg" alt="Stockpile volume: the unseen ground and back side set the error" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_stockpile_volume/07_scan_orbit.mp4">Stockpile volume: the unseen ground and back side set the error</a></div>
<p class="vbrief">Stockpile inventory at mines and ports comes from scanning the pile and computing its volume. <button type="button" class="vq" data-ask="poc_stockpile_volume" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Stockpile volume: the unseen ground and back side set the error">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Stockpile inventory at mines and ports comes from scanning the pile and computing its volume. Filling the hidden back side by interpolation overstated the volume by +17.20 %. The answer hinges on an assumption about the ground beneath the pile, which nobody measures.

- Orbiting a stockpile while adding 3-D scan positions from 1 to 3; colour is interpolated minus true surface. **Volume error +17.20 % -> +0.05 % (true base; ground-truth volume is closed-form 3572.6089 m³).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_stockpile_volume.py)

</details>
</div>
</div>

<a id="d-anatomical-hand"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/anatomical_hand_hero.png"><img src="../thumbs/anatomical_hand.jpg" alt="Hand skeleton assembled from real anatomy-derived meshes" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/anatomical_hand_hero.png">Hand skeleton assembled from real anatomy-derived meshes</a></div>
<p class="vbrief">An example that assembles real anatomy-derived MyoSuite bone meshes through the MJCF tree and draws them with Fullseye <code>render_beauty</code>. <button type="button" class="vq" data-ask="anatomical_hand" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Hand skeleton assembled from real anatomy-derived meshes">?</button></p>
<details markdown="1">
<summary>Details</summary>

- An example that assembles real anatomy-derived MyoSuite bone meshes through the MJCF tree and draws them with Fullseye `render_beauty`.

- Source: real anatomy-derived bone meshes from MyoSuite `myo_sim` (Apache-2.0). Bone placement follows the MJCF tree. [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/anatomical_hand.py)

- Fullseye ops used: `mesh.read_mesh` · `render3d.look_at` · `render3d.intrinsics_from_fov` · `render_beauty.render_beauty`

</details>
</div>
</div>

<a id="d-science-dino-three-views"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/science_dino_terrain.png"><img src="../thumbs/science_dino_three_views.jpg" alt="Three views of a Triceratops skeleton specimen" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/science_dino_terrain.png">Three views of a Triceratops skeleton specimen</a></div>
<p class="vbrief">A real scan of a Triceratops skeleton specimen shown three ways: X-ray-like projection, elevation map, and a skeleton extracted from its silhouette. <button type="button" class="vq" data-ask="science_dino_three_views" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Three views of a Triceratops skeleton specimen">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A real scan of a Triceratops skeleton specimen shown three ways: X-ray-like projection, elevation map, and a skeleton extracted from its silhouette. All three images come from the same specimen mesh.

- Source: Triceratops horridus skeleton specimen scan from the Smithsonian Institution (CC0). [source](https://github.com/furuse-kazufumi/fullseye/blob/master/tools/gen_science_gallery.py)

- Fullseye ops used: `sample_surface` · `elevation_map` · `colorize_height` · `voxelize` · `vol_gaussian` · `vol_mip` · `look_at` · `render_mesh` · `sk_skeleton`

<div class="vg vs">
<a href="../../articles/assets/science_dino_xray.png"><img src="../../articles/assets/science_dino_xray.png" alt="X-ray-like projection" loading="lazy" width="200" height="200"></a>
<a href="../../articles/assets/science_dino_skeleton.png"><img src="../../articles/assets/science_dino_skeleton.png" alt="Extracting a skeleton from the silhouette" loading="lazy" width="200" height="200"></a>
</div>

</details>
</div>
</div>

**X-ray CT and volumes**

<a id="d-poc-weld-radiograph-porosity"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png"><img src="../../articles/assets/poc/poc_weld_radiograph_porosity/story.en.gif" alt="Weld X-ray pores: a fixed threshold also picks the cap edge" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png">Weld X-ray pores: a fixed threshold also picks the cap edge</a></div>
<p class="vbrief">Miscounting pores in a weld radiograph leads to the wrong weld grade. <button type="button" class="vq" data-ask="poc_weld_radiograph_porosity" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Weld X-ray pores: a fixed threshold also picks the cap edge">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Miscounting pores in a weld radiograph leads to the wrong weld grade. A fixed cut-off also counts the edge of the weld cap and reports 124 blobs. Estimating the background before detection keeps only real pores, and far fewer images are graded wrongly.

- A radiograph drawn in closed form with Beer–Lambert (exponential absorption law): 10 mm plate, arc-shaped reinforcement, spherical pores, plus scatter, unsharpness and film grain. The fixed-threshold baseline counts the weld toe as pores (124 blobs, total area 15.19 mm² against 7.93 true). The detection cliff is predictable from CNR = 16.12·d²: Rose's CNR = 4 misses (0.50 mm), while the prediction that includes smoothing and the 3 px minimum area gives 0.58 mm against 0.57 mm measured. The 9 px window cap of the background-estimation op (rectangular opening) becomes a cliff: detection drops below 50 % from 2.0 mm and reaches 0 % at 2.5 mm — choosing the op chooses the measuring range. Scatter at SPR = 1 shrinks the volumetric diameter by (1+SPR)^(-1/3): -22.6 % measured against -20.6 % predicted.  **Images misgraded by one class: 90 % for the baseline, 23 % with the volumetric diameter.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_radiograph_porosity.py)

- Fullseye ops used: `blob_features` · `blob_label` · `blob_overlay` · `blob_select` · `estimate_noise` · `gauss_image` · `gen_measure_rectangle2` · `gray_opening_rect` · `identity` · `log_image` · `measure_pairs` · `measure_pos` · `median_rect` · `sk_rolling_ball` · `xsitk_grayscale_grindpeak`

- Terms: Beer–Lambert — The law stating that transmission through a homogeneous absorbing medium decreases exponentially with concentration and optical path length.

</details>
</div>
</div>

<a id="d-poc-am-thermal-to-ct"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_am_thermal_to_ct/07_ct_hole_crown.png"><img src="../thumbs/poc_am_thermal_to_ct.jpg" alt="Down-facing roughness on real CT of a metal AM part" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_am_thermal_to_ct/07_ct_hole_crown.png">Down-facing roughness on real CT of a metal AM part</a></div>
<p class="vbrief">Parts made by metal additive manufacturing are examined in public X-ray CT slices. <button type="button" class="vq" data-ask="poc_am_thermal_to_ct" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Down-facing roughness on real CT of a metal AM part">?</button></p>
<details markdown="1">
<summary>Details</summary>

- Parts made by metal additive manufacturing are examined in public X-ray CT slices. Down-facing surfaces showed a protrusion of 63 micrometres, about twice the up-facing ones. At comparable slopes the gap shrinks, and no link to the thermal images is claimed yet.

- Thermography is a single track on bare In718; CT is Overhang Part X4 from a separate experiment and build, so no linkage is claimed. Recorded values: 4095 DL is 1401 C at emissivity 1 and 1641 C at 0.3.  **CT/design Dice is 0.981; protrusion is 63 micrometres down-facing versus 32 up-facing, but only 1.16 times at comparable slope. No internal void was found above about 63 micrometres.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_am_thermal_to_ct.py)

</details>
</div>
</div>

**Optics, interferometry, polarization**

<a id="d-poc-sem-tem-same-particle"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_sem_tem_same_particle/08_tem_focus_sweep.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../../articles/assets/poc/poc_sem_tem_same_particle/02_same_specimen_sem_tem.png"><img src="../../articles/assets/poc/poc_sem_tem_same_particle/story.en.gif" alt="Same particles, sizes differ by nanometres between SEM and TEM" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_sem_tem_same_particle/08_tem_focus_sweep.gif">Same particles, sizes differ by nanometres between SEM and TEM</a></div>
<p class="vbrief">The same nanoparticles are sized in both a scanning and a transmission electron image. <button type="button" class="vq" data-ask="poc_sem_tem_same_particle" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Same particles, sizes differ by nanometres between SEM and TEM">?</button></p>
<details markdown="1">
<summary>Details</summary>

- The same nanoparticles are sized in both a scanning and a transmission electron image. Even for a 52 nm particle, the reading moved by nanometres with the imaging mode and cut-off level. Scored against a shared truth, both biases follow simple formulas for edge blur and defocus.

- One ledger of fourteen spherical and faceted particles drives both images. Area-equivalent diameter, maximum slope, watershed splitting of touching pairs, stereo height and limited-angle reconstruction are scored against the shared truth.  **For a 52 nm particle the scanning-image threshold is +4.16 nm, the transmission image is -0.18 nm at focus and +9.82 nm at 12000 nm defocus. The scanning bias follows the closed-form Gaussian rim width 2 sqrt(2 ln 2) sigma, while the dark transmission fringe follows sqrt(lambda defocus) within ten per cent. Material contrast is checked against published backscatter coefficients; 3-D measurements are checked against parallel-projection geometry and a full-angle reconstruction. No new operators, no learning and no calibration.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_tem_same_particle.py)

</details>
</div>
</div>

**Robotics and spatial perception**

<a id="d-poc-pegsim-insertion"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/poc/poc_pegsim_insertion/04_pegsim_insert_corrected.gif"><img src="../thumbs/poc_pegsim_insertion.jpg" alt="Wrist camera centres the peg on the hole (12 / 12 inserted)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/poc/poc_pegsim_insertion/04_pegsim_insert_corrected.gif">Wrist camera centres the peg on the hole (12 / 12 inserted)</a></div>
<p class="vbrief">A robot whose wrist is compliant measures the hole with its wrist camera and inserts a peg. <button type="button" class="vq" data-ask="poc_pegsim_insertion" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Wrist camera centres the peg on the hole (12 / 12 inserted)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A robot whose wrist is compliant measures the hole with its wrist camera and inserts a peg. Repeated measure-and-move steps brought the lateral offset down to 0.03 mm before lowering. Contact forces come from a physics simulator, and no learning is used.

- A wrist camera measures the hole, the arm servos over it, and a compliant wrist inserts the peg (MuJoCo). **7 servo steps cut the true offset from 2.24 to 0.03 mm; corrected insertion succeeds 12 / 12.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pegsim_insertion.py)

</details>
</div>
</div>

<a id="d-go2-trail-footholds"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="../thumbs/go2_trail_footholds.jpg" alt="Go2 chooses footholds from depth on a 5-stage mountain trail" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener">Go2 chooses footholds from depth on a 5-stage mountain trail</a></div>
<p class="vbrief">In MuJoCo, Go2 progresses through stages 1–4 of a mountain trail that becomes harder toward the end, but on stage 5 all 6 variants fall even with foothold selection. <button type="button" class="vq" data-ask="go2_trail_footholds" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Go2 chooses footholds from depth on a 5-stage mountain trail">?</button></p>
<p class="vm"><a href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener">Watch on YouTube</a></p>
<details markdown="1">
<summary>Details</summary>

- In MuJoCo, Go2 progresses through stages 1–4 of a mountain trail that becomes harder toward the end, but on stage 5 all 6 variants fall even with foothold selection. Head-camera depth is converted into a point cloud and elevation map, then Fullseye terrain functions choose foothold candidates and landing points. Control is a rule-based trot with no learned weights. The full run is a long video on YouTube.

- The elevation map built from depth is overlaid with traversable cells, step edges and flat foothold candidates to choose the next landing point. The image shows the robot, rocks and steps, foothold candidates, depth and elevation map together. The Go2 model comes from MuJoCo Menagerie (BSD-3-Clause). Terrain is derived from GSI Tiles (PDL1.0). **Across 5 stages, slope rises from 5° to 14.5°, rocks reach 11 cm and steps 10 cm. On stage 5, all 6 variants fell even with foothold selection, marking the limit of this rule-based trot. It uses no learned weights, and only the judge sees ground truth. Limits: noiseless depth, self-removal approximated with a rendering group, uniform friction, convex rocks, and rigid log-modelled steps.**

- Fullseye ops used: `terrain.elevation_map` · `terrain.fuse_elevation` · `terrain.traversability` · `terrain.foothold_score` · `terrain.step_edges` · `terrain.foothold_candidates` · `terrain.fill_gaps` · `terrain.ground_surface`

</details>
</div>
</div>

**Humanoid robots**

<a id="d-g1-iroha-climb"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="../thumbs/g1_iroha_climb.jpg" alt="G1 climbs a switchback mountain road" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener">G1 climbs a switchback mountain road</a></div>
<p class="vbrief">In MuJoCo, a G1 climbs a 5-stage switchback designed on public elevation data, reading slopes and footholds from its head depth camera. <button type="button" class="vq" data-ask="g1_iroha_climb" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: G1 climbs a switchback mountain road">?</button></p>
<p class="vm"><a href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener">Watch on YouTube</a></p>
<details markdown="1">
<summary>Details</summary>

- In MuJoCo, a G1 climbs a 5-stage switchback designed on public elevation data, reading slopes and footholds from its head depth camera. The control is rule-based, and neither the fall nor the failed gates are hidden. The full run is a long video on YouTube.

- A MuJoCo Menagerie G1 climbs a switchback road designed on public 5 m elevation data (GSI DEM5A, PDL1.0). Fullseye terrain functions derive slope and footholds from idealised noisy head-camera depth; a rule-based DCM footstep plan and whole-body inverse-dynamics QP traverse 5 stages (grades 4 % to 15 %) without learned weights or motion capture. The road is a design on terrain data, not a survey. **The 1 fall is shown, then a fixed rule sets the robot up again before it reaches the goal at 213 m. Of 22 gates, 19 pass and 3 fail: left-right alternation (7 same-foot repeats), no self contact while walking, and robot shadow (6/125 frames below threshold; minimum shadow area divided by height to power 2 is 0.00 %, threshold 0.10 %).**

- Fullseye ops used: `terrain.ground_plane` · `terrain.foothold_score`

</details>
</div>
</div>

**Autonomous driving**

<a id="d-carla-iroha-haze"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="../thumbs/carla_iroha_haze.jpg" alt="Hazy hairpins (CARLA)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener">Hazy hairpins (CARLA)</a></div>
<p class="vbrief">Fullseye reads CARLA's simulated camera and LiDAR, and rules set steering and speed to climb a hazy mountain road. <button type="button" class="vq" data-ask="carla_iroha_haze" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Hazy hairpins (CARLA)">?</button></p>
<p class="vm"><a href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener">Watch on YouTube</a></p>
<details markdown="1">
<summary>Details</summary>

- Fullseye reads CARLA's simulated camera and LiDAR, and rules set steering and speed to climb a hazy mountain road. The car slows to a speed at which it can stop within the distance where the white line is visible. The full run is a long video on YouTube.

- 11.5 s of climbing hairpins in haze (251.5–263 s of the full video). The speed at which the car can stop within the distance where the white line is visible becomes the target, 22.8 km/h, as the on-screen "speed set by: sight distance" shows. Sources: terrain GSI DEM5A (PDL1.0; mirrored, road and signs our own); CARLA (code MIT, assets CC-BY). **Full video (3.38 km climb): 0 collisions, offset from lane centre median 0.066 m, max 0.418 m; read 2 of 9 signs, 0 misreads (judged by the map and CARLA).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/driveenv.py)

- Fullseye ops used: `driveenv.sight_stop_speed` · `driveenv.mor_from_beta` · `driveenv.road_row_distance` · `drivelateral.curve_speed_limit` · `drivelateral.pure_pursuit_curvature` · `drivettc.ttc_from_range` · `pcseg.remove_ground` · `pcseg.euclidean_clusters` · `matching.create_ncc_model` · `matching.find_ncc_model` · `carlabridge.carla_intrinsics`

</details>
</div>
</div>

<a id="d-driving-evolution"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="../thumbs/driving_evolution.jpg" alt="Before and after each driving part (9 chapters)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener">Before and after each driving part (9 chapters)</a></div>
<p class="vbrief">An excerpt from a long video that shows in 9 chapters, in date order, the scenes where Fullseye's driving parts (all rule-based) were added from 2026-09-28 to 2026-11-05. <button type="button" class="vq" data-ask="driving_evolution" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Before and after each driving part (9 chapters)">?</button></p>
<p class="vm"><a href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener">Watch on YouTube</a></p>
<details markdown="1">
<summary>Details</summary>

- An excerpt from a long video that shows in 9 chapters, in date order, the scenes where Fullseye's driving parts (all rule-based) were added from 2026-09-28 to 2026-11-05. 7 of the 9 chapters put a version that fails a scene next to the version with the added part that gets through (chapter 1 is the starting point and chapter 8 the point reached, and neither is a failure-and-fix pair). The full video is on YouTube.

- 11.0 s of the hazy day in chapter 9, "Forest shadows and lane paint" (194.6–205.6 s of the full video). Left (orange): the code of the earlier git version (2026-11-02), run now in the forest of 2026-11-05. Right (blue): the screen recorded at the time with the 2026-11-05 version. Same map, same start. The earlier version loses the white line in the forest shadow and leaves the road across the oncoming lane. What the failing side is differs by chapter (here: an earlier git version). 1 run each. The earlier version stopped after 100 m, so the distances compared differ, 100 m and 964 m. Without haze the earlier version failed at the same hairpin too (haze was not the only cause). The two versions differ in 4 places of the lane detection, in the driving script and in the speed cap (30 → 36 km/h); which change mattered was not isolated. Limits of other chapters (1 collision in chapter 8; in chapter 7 the setting was chosen for that scene) are in the video description. The driving script of this chapter is private; the ops it uses are public. Sources: terrain GSI DEM5A (PDL1.0; mirrored, road and signs our own); CARLA (code MIT, assets CC-BY). **Referee (map ground truth, written for this video), hazy day: the earlier version left its lane and came to a stop after 100 m (440 frames out of lane, which includes the time it stood still after leaving. The record has 644 frames, and the car stood still in 243 of them), 0 collisions; the 2026-11-05 version drove 964 m with 0 frames out of lane and 0 collisions.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/opsdrive.py)

- Fullseye ops used: `driveenv.sight_stop_speed` · `driveenv.mor_from_beta` · `driveenv.road_row_distance` · `drivelateral.curve_speed_limit` · `drivelateral.pure_pursuit_curvature` · `drivettc.ttc_from_range` · `pcseg.remove_ground` · `pcseg.euclidean_clusters` · `matching.create_ncc_model` · `matching.find_ncc_model` · `carlabridge.carla_intrinsics`

</details>
</div>
</div>

<a id="d-carla-ginza-perception"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="../thumbs/carla_ginza_perception.jpg" alt="Reading lights, cars and distance from a Ginza dashcam (CARLA)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener">Reading lights, cars and distance from a Ginza dashcam (CARLA)</a></div>
<p class="vbrief">From only the camera image and depth of a car driving Chuo-dori in Ginza inside CARLA, Fullseye reads the traffic-light colours, the cars and their distance. <button type="button" class="vq" data-ask="carla_ginza_perception" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Reading lights, cars and distance from a Ginza dashcam (CARLA)">?</button></p>
<p class="vm"><a href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener">Watch on YouTube</a></p>
<details markdown="1">
<summary>Details</summary>

- From only the camera image and depth of a car driving Chuo-dori in Ginza inside CARLA, Fullseye reads the traffic-light colours, the cars and their distance. CARLA's own autopilot drives; Fullseye only looks. The simulator's ground truth is never given to Fullseye and is used only for scoring. The full video is on YouTube (in Japanese).

- The tracker assumes that Japanese signals change only green → yellow → red → green and keeps a history for each lamp. An out-of-order change is shown only after it persists for 0.5 s, while a distant lamp must hold the same colour for 3 frames. A signal head never shows two colours; while a safer colour is being checked, the old colour is removed and the state is marked “uncertain”. Cars are depth pixels standing above the road. Depth is simulator depth with stereo-like noise, not a real stereo calculation; there is no backlight, night or rain. Sources: map © OpenStreetMap contributors (ODbL), roadside buildings from the Project PLATEAU 3-D city model (PDL1.0), CARLA (code MIT, assets CC-BY). **Across 5 chapters, 94.5 s and 5 intersections, lamp colour was shown for 92.5 % of matched readings; accuracy when shown was 98.6 %, or 91.2 % when withheld readings count as wrong. The signal ahead was decided in 98.6 % of scored frames; accuracy when decided was 99.4 %, or 98.0 % with abstentions counted wrong. Car recall was 86.6 % (cars within 60 m with at least 200 visible pixels), and median distance error was 0.22 m (against depth before noise). On seed 27, which was not used for tuning, frozen revision 011c161 (the rules-finalised revision) was run once: shown lamp colours were 99.1 % accurate, but signal-ahead accuracy was 89.3 % with abstentions counted wrong. These are not values from the final revision after subsequent fixes; distant signals remain a weakness.**

- Fullseye ops used: `carlabridge.carla_intrinsics` · `color_pca.trans_from_rgb` · `blob2d.blob_label` · `blob2d.blob_features`

</details>
</div>
</div>

**Robot eyes (Fullseye does the perceiving)**

<a id="d-evis-bean-track"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/media/evis_bean_track_fullseye.mp4"><img src="../thumbs/evis_bean_track.jpg" alt="Chopstick-tip camera keeps the bean in sight (simulator)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/media/evis_bean_track_fullseye.mp4">Chopstick-tip camera keeps the bean in sight (simulator)</a></div>
<p class="vbrief">In a simulator, Fullseye keeps track of the bean in the video from a camera on the chopstick tip. <button type="button" class="vq" data-ask="evis_bean_track" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Chopstick-tip camera keeps the bean in sight (simulator)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- In a simulator, Fullseye keeps track of the bean in the video from a camera on the chopstick tip. It detects the bean in every frame where it is visible, and the centroid lands almost exactly on the truth.

- In the chopstick-tip camera of the same scene, Fullseye detects and tracks the bean. **Detected in all 163 visible frames (163 / 163); centroid error median 0.10 px against truth.** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/tools/gen_evis_media.py)

</details>
</div>
</div>

<a id="d-evis-stereo-depth"></a>
<div class="vc vmc">
<a class="vcard-media" href="../../articles/assets/media/evis_stereo_fullseye.mp4"><img src="../thumbs/evis_stereo_depth.jpg" alt="Stereo eyes measure the distance to a bean (simulator)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../../articles/assets/media/evis_stereo_fullseye.mp4">Stereo eyes measure the distance to a bean (simulator)</a></div>
<p class="vbrief">A musculoskeletal humanoid in a simulator measures the distance to a bean at its chopstick tip with its own two eye cameras. <button type="button" class="vq" data-ask="evis_stereo_depth" title="Ask an AI about this exhibit" aria-label="Ask an AI about this exhibit: Stereo eyes measure the distance to a bean (simulator)">?</button></p>
<details markdown="1">
<summary>Details</summary>

- A musculoskeletal humanoid in a simulator measures the distance to a bean at its chopstick tip with its own two eye cameras. The footage is rendered by the simulator, not captured by a real camera.

- In a simulator, a musculoskeletal humanoid strikes a bean with chopsticks, rendered from its own two eye cameras (64 mm apart); Fullseye computes stereo disparity -> depth every frame. **Bean-distance error: median 0.66 %, max 1.91 % (229 / 241 frames readable).** [source](https://github.com/furuse-kazufumi/fullseye/blob/master/tools/gen_evis_media.py)

</details>
</div>
</div>

[Back to the main page](index.md)

<style>
.vask{position:fixed;right:14px;bottom:14px;z-index:30}
.vask>summary{list-style:none;display:block;width:48px;height:48px;border-radius:50%;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.35);user-select:none}
.vask>summary::-webkit-details-marker{display:none}
.vask>summary svg{display:block}
.vask-p{position:absolute;right:0;bottom:58px;width:min(340px,calc(100vw - 28px));box-sizing:border-box;border:1px solid #d0d7de;border-radius:8px;padding:10px 12px;background:#fff;box-shadow:0 4px 16px rgba(0,0,0,.25);font-size:14px;line-height:1.5}
.vask-p p{margin:0 0 6px}
.vask-p [hidden]{display:none}
.vask-p textarea{width:100%;box-sizing:border-box;font:inherit;padding:6px 8px;border:1px solid #d0d7de;border-radius:6px}
.vask-p .vask-c{padding:6px 8px;border-radius:6px;background:#f6f8fa}
.vask-c button{float:right;width:22px;height:22px;margin:0 0 0 6px;padding:0;border:1px solid #d0d7de;border-radius:50%;background:#fff;color:#0D2039;font:inherit;line-height:1;cursor:pointer}
.vask-s{display:flex;flex-wrap:wrap;gap:2px 14px;margin:0 0 8px}
.vask-s label{display:inline-flex;align-items:center;gap:4px;cursor:pointer}
.vask-b{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.vask-b button,.vask-b a{font:inherit;line-height:1.2;padding:8px 12px;border:1px solid #0D2039;border-radius:6px;background:#fff;color:#0D2039;text-decoration:none;cursor:pointer}
.vask-b a{background:#0D2039;color:#fff;font-weight:700}
.vask-p .vask-k{margin:8px 0 2px;font-size:12px;color:#57606a}
.vask-p .vask-m{min-height:1.2em;color:#1a7f37}
.vask-p .vask-n{font-size:12px;color:#57606a;margin:0}
.vq{position:relative;display:inline-block;box-sizing:border-box;width:20px;height:20px;margin:0 0 0 4px;padding:0;border:2px solid #14B8A6;border-radius:50%;background:#0D2039;color:#FFF3D6;font:700 12px/16px "Segoe UI","Helvetica Neue",Arial,sans-serif;text-align:center;vertical-align:text-bottom;cursor:pointer;-webkit-appearance:none;appearance:none}
.vq::after{content:"";position:absolute;left:-9px;top:-9px;right:-9px;bottom:-9px}
.vq:hover,.vq:focus-visible{background:#14B8A6;color:#0D2039}
@media print{.vask,.vq{display:none}}
</style>

<details class="vask" id="vask" data-prompt="How can I approach the following task with Fullseye, an image-processing library (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)?&#10;Task: {q}&#10;&#10;Read the capability index https://furuse.work/CAPABILITIES.en.html and the operator index https://furuse.work/ops/INDEX.en.html, and answer only from what they say: (1) which operators to chain, in order, (2) limits and caveats, (3) the URLs of the pages you used. If the docs do not cover it, say so; do not invent operator names. Answer in English. If you cannot open these pages and no copy of the index is pasted below, say that you cannot read them instead of guessing." data-empty="Write what you want to do first." data-copied="Question copied. If the assistant that opened does not show it, or says it cannot read the pages, paste it in." data-failed="Could not copy. Select the text below and copy it." data-poc-prompt="I have a question about the exhibit &quot;{label}&quot; of Fullseye, an image-processing library (https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye).&#10;Question: {q}&#10;&#10;Below is the author&#x27;s verified description of this exhibit (full text: {url}).&#10;---&#10;{note}&#10;---&#10;Answer only from this description and the pages it links to. If something is not in the description, say so; do not invent numbers or operator names. Use plain words a non-specialist can follow, and answer in English." data-poc-q="What does this exhibit do, and what does it show? Please explain its limits too." data-poc-ph="Example: what are the limits of this method? Does it work on other materials?" data-poc-none="(the full description is at the URL above)" data-index="Below is a copy of the capability index (one line per capability: operators in order / example scripts). If you cannot open the URLs above, answer from this copy only.">
<summary title="Ask an AI" aria-label="Ask an AI"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>Ask an AI</b></p>
<p id="vask-lead">Describe the inspection or measurement you need. Your own AI assistant (Perplexity, ChatGPT and the like) reads the Fullseye docs and suggests which operators to chain.</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="Stop asking about this exhibit" aria-label="Stop asking about this exhibit">&#215;</button><b id="vask-poc-name"></b><br>Ask your own AI assistant about this exhibit. Leave the box empty to ask for an overview.</p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="Example: find fine scratches on a glossy metal part" aria-label="What you want to do"></textarea>
<p class="vask-k" id="vask-ai-label">Which AI to ask</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">Ask</a><button type="button" id="vask-copy">Copy the question</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="Copy the question"></textarea>
<p class="vask-n">Nothing you type is sent to this site. The answer comes from your own AI assistant; check it against the docs.</p>
</div>
</details>

<script>
(function () {
  var box = document.getElementById("vask");
  if (!box) { return; }
  var q = document.getElementById("vask-q"), msg = document.getElementById("vask-msg"), out = document.getElementById("vask-out");
  var go = document.getElementById("vask-go"), lead = document.getElementById("vask-lead");
  var pocRow = document.getElementById("vask-poc"), pocName = document.getElementById("vask-poc-name"), pocX = document.getElementById("vask-poc-x");
  var SERVICES = {"pplx": ["https://www.perplexity.ai/", "https://www.perplexity.ai/search?q="], "gpt": ["https://chatgpt.com/", "https://chatgpt.com/?q="], "claude": ["https://claude.ai/new", "https://claude.ai/new?q="]};
  var NOTES = "../ask/", NOTE_URL = "https://furuse.work/view2026/ask/", NOTE_LANG = "en";
  var URL_Q = 200, ROOM = 5200;
  var PH = q.getAttribute("placeholder") || "", poc = null, INDEX = "", wanted = false;
  function chosen() {
    var r = box.querySelector('input[name="vask-ai"]:checked');
    return SERVICES[r ? r.value : ""] || SERVICES["pplx"];
  }
  function size(s) { try { return encodeURIComponent(s).length; } catch (e) { return Infinity; } }
  function fill(tpl, v) { return tpl.replace(/\{(label|q|url|note)\}/g, function (m, k) { return v[k]; }); }
  function load(name) {
    if (typeof fetch !== "function") { return Promise.resolve(""); }
    return fetch(NOTES + name + "." + NOTE_LANG + ".txt").then(function (r) { return r.ok ? r.text() : ""; })
      .then(function (s) { return s; }, function () { return ""; });
  }
  function wantIndex() {
    if (wanted) { return; }
    wanted = true;
    load("capabilities").then(function (s) { INDEX = s.trim(); if (!INDEX) { wanted = false; } });
  }
  function text(forUrl) {
    var t = (q.value || "").replace(/\s+/g, " ").trim();
    if (forUrl && t.length > URL_Q) { t = t.slice(0, URL_Q).replace(/[\uD800-\uDBFF]$/, "") + "\u2026"; }
    if (!poc) {
      if (!t) { return ""; }
      var g = box.getAttribute("data-prompt").replace("{q}", function () { return t; });
      return !forUrl && INDEX ? g + "\n\n" + box.getAttribute("data-index") + "\n" + INDEX : g;
    }
    var tpl = box.getAttribute("data-poc-prompt"), note = poc.note || box.getAttribute("data-poc-none");
    var v = {label: poc.label, q: t || box.getAttribute("data-poc-q"), url: poc.url, note: note};
    var s = fill(tpl, v), lo = 0, hi = note.length, mid;
    if (!forUrl || size(s) <= ROOM) { return s; }
    while (lo < hi) {
      mid = (lo + hi + 1) >> 1;
      v.note = note.slice(0, mid) + "\u2026";
      if (size(fill(tpl, v)) <= ROOM) { lo = mid; } else { hi = mid - 1; }
    }
    v.note = note.slice(0, lo) + "\u2026";
    return fill(tpl, v);
  }
  function say(key) { msg.textContent = key ? (box.getAttribute("data-" + key) || "") : ""; }
  function legacy(s) {
    var ta = document.createElement("textarea"), ok = false;
    ta.value = s; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  function copy(s) {
    var done = function (ok) {
      say(ok ? "copied" : "failed");
      out.hidden = ok;
      if (!ok) { out.value = s; out.focus(); out.select(); }
      return ok;
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(s).then(function () { return done(true); }, function () { return done(legacy(s)); });
    }
    return Promise.resolve(done(legacy(s)));
  }
  function need(ev) {
    var s = text(false);
    if (!s) { if (ev) { ev.preventDefault(); } say("empty"); q.focus(); }
    return s;
  }
  function setPoc(p) {
    poc = p;
    if (pocRow) { pocRow.hidden = !p; }
    if (lead) { lead.hidden = !!p; }
    if (pocName) { pocName.textContent = p ? p.label : ""; }
    q.setAttribute("placeholder", p ? (box.getAttribute("data-poc-ph") || PH) : PH);
    say(""); out.hidden = true; go.href = chosen()[0];
    if (!p && box.open) { wantIndex(); }
  }
  document.getElementById("vask-copy").addEventListener("click", function () {
    var s = need(null);
    if (s) { copy(s); }
  });
  go.addEventListener("click", function (ev) {
    var s = need(ev), row = chosen();
    if (!s) { go.href = row[0]; return; }
    go.href = row[1] ? row[1] + encodeURIComponent(text(true)) : row[0];
    copy(s);
  });
  if (pocX) { pocX.addEventListener("click", function () { setPoc(null); q.focus(); }); }
  document.addEventListener("click", function (ev) {
    var b = ev.target && ev.target.closest ? ev.target.closest("button.vq") : null;
    if (!b) { return; }
    var id = b.getAttribute("data-ask") || "";
    if (!/^[a-z0-9_]+$/.test(id)) { return; }
    var card = b.closest(".vc"), head = card ? card.querySelector(".vh a") : null;
    var p = {id: id, label: head ? head.textContent.replace(/\s+/g, " ").trim() : id, note: "", url: NOTE_URL + id + "." + NOTE_LANG + ".txt"};
    setPoc(p);
    box.open = true;
    q.focus();
    load(id).then(function (s) { p.note = s.split("\n---\n")[0].trim(); });
  });
  box.addEventListener("change", function () { go.href = chosen()[0]; });
  box.addEventListener("toggle", function () { if (box.open) { q.focus(); if (!poc) { wantIndex(); } } });
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && box.open) { box.open = false; } });
})();
</script>
