---
title: "おまけ:そのほかの PoC — ViEW2026"
description: "本ページの展示ほど仕上げていない作例も含みます。各展示の数字は PoC の実行記録から採りました。"
lang: ja
image: /view2026/thumbs/fullseye_intro.jpg
---

<div class="vlang" markdown="1">

**日本語** · [English](en/more.md) · [简体中文](zh/more.md) · [繁體中文](tw/more.md) · [한국어](ko/more.md) · [Deutsch](de/more.md) · [हिन्दी](hi/more.md) · [Français](fr/more.md)

</div>

# おまけ:そのほかの PoC

本ページの展示ほど仕上げていない作例も含みます。各展示の数字は PoC の実行記録から採りました。

[本ページへ戻る](index.md)

<style>
.vlang { font-size: 14px; line-height: 2; }
.vg { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 12px 0 20px; }
.vg.vs { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
@media (min-width: 600px) { .vg { grid-template-columns: repeat(3, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
@media (min-width: 900px) { .vg { grid-template-columns: repeat(4, minmax(0, 1fr)); } .vg.vs { grid-template-columns: repeat(7, minmax(0, 1fr)); } }
.vg a, .vser a { display: block; position: relative; text-decoration: none; color: inherit; }
.vg a[id] { scroll-margin-top: 12px; }
.vg a[id]:target { outline: 3px solid #F5A524; outline-offset: 2px; border-radius: 6px; }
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
.vcredit { font-size: 12px; line-height: 1.6; color: #57606a; }
.vmc details { border-top: 1px solid #d0d7de; padding-top: 4px; }
.vmc details > summary { font-weight: 600; }
.vyt span small { color: #57606a; }
</style>

<nav class="vtoc" aria-label="Contents"><a href="#vall-heading">ぜんぶ見る</a> · <a href="#viewers-more">触って見る(そのほか)</a> · <a href="#exhibit-details">本ページの展示の詳細(全文)</a> · <a href="#capabilities">できること</a> · <a href="#more-exhibits">何が見えるか・測った数字</a></nav>

<section id="business-card-pictures" aria-labelledby="business-card-pictures-heading">
<h2 id="business-card-pictures-heading">名刺の絵</h2>

名刺の裏の絵は、ここから辿れます。

<div class="vg vs">
<a class="vcard-picture" href="#d-anatomical-hand"><img src="../view2026/thumbs/anatomical_hand.jpg" alt="実解剖メッシュから組み立てた手の骨格" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-plateau-venue-lod2"><img src="../articles/assets/thumbs/itokawa_regolith_hero_720.jpg" alt="会場の建物と小惑星イトカワを同じ物差しで ―― PLATEAU の CityGML LOD2 をメッシュに" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-poc-photoelasticity"><img src="../view2026/thumbs/poc_photoelasticity.jpg" alt="押した円板の応力が縞で見える(光弾性、合成)" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-science-dino-three-views"><img src="../view2026/thumbs/science_dino_three_views.jpg" alt="Triceratops 骨格標本を三通りに見る" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-material-optical-library"><img src="../view2026/thumbs/all/poc_material_optical_library.jpg" alt="材料の光学物性ライブラリ(86 種が同じ表から)" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-evis-stereo-depth"><img src="../view2026/thumbs/evis_stereo_depth.jpg" alt="両眼ステレオで豆までの距離を測る(シミュレータ)" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#d-poc-3d-sensor-modalities"><img src="../view2026/thumbs/poc_3d_sensor_modalities.jpg" alt="同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-flybrain-pointcloud"><img src="../articles/assets/poc/poc_flybrain_pointcloud/02_rotation_first_frame_720.jpg" alt="ハエの脳を細胞体の点で描く" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-driving-school"><img src="../articles/assets/poc/poc_driving_school/03_lidar_sweep_720.jpg" alt="教習所" loading="lazy" width="200" height="200"></a>
<a class="vcard-picture" href="#a-poc-real-coin-metrology"><img src="../articles/assets/science_watershed_foam_thumb.jpg" alt="実写のコイン" loading="lazy" width="200" height="200"></a>
</div>
<p class="vcredit">絵の元データ — <a href="#d-anatomical-hand">実解剖メッシュから組み立てた手の骨格</a>: <a href="https://github.com/MyoHub/myo_sim" target="_blank" rel="noopener">MyoSuite <code>myo_sim</code> bone meshes (Apache-2.0)</a> · <a href="#a-poc-plateau-venue-lod2">会場の建物と小惑星イトカワを同じ物差しで ―― PLATEAU の CityGML LOD2 をメッシュに</a>: NASA PDS Gaskell Itokawa Shape Model V1.1 (public domain) · <a href="#d-science-dino-three-views">Triceratops 骨格標本を三通りに見る</a>: Smithsonian Institution, Triceratops horridus 3-D scan (CC0) · <a href="#a-poc-flybrain-pointcloud">ハエの脳を細胞体の点で描く</a>: <a href="https://male-cns.janelia.org/" target="_blank" rel="noopener">Male CNS dataset v1.0, Janelia FlyEM / Google Research (CC BY 4.0)</a> · <a href="#a-poc-real-coin-metrology">実写のコイン</a>: scikit-image sample image coins</p>
</section>

<section aria-labelledby="vall-heading">
<h2 id="vall-heading">ぜんぶ見る</h2>

PoC 285 本と、ロボットの例 2 本。絵を押すと、図や動画が開きます。

<details class="vall" open><summary><b>ロボットの目(Fullseye が知覚を担当)</b> (2)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-evis-stereo-depth" href="../articles/assets/media/evis_stereo_fullseye.mp4"><img src="thumbs/all/evis_stereo_depth.jpg" alt="ヒューマノイドの両眼" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ヒューマノイドの両眼</span></a><button type="button" class="vq" data-ask="evis_stereo_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ヒューマノイドの両眼">?</button></div>
<div class="vcell"><a id="a-evis-bean-track" href="../articles/assets/media/evis_bean_track_fullseye.mp4"><img src="thumbs/all/evis_bean_track.jpg" alt="箸先カメラの豆追跡" loading="lazy" width="200" height="200"><b>&#9654;</b><span>箸先カメラの豆追跡</span></a><button type="button" class="vq" data-ask="evis_bean_track" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 箸先カメラの豆追跡">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>産業検査</b> (50)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-barcode-1d" href="../articles/assets/poc/poc_barcode_1d/01_misread_split.png"><img src="thumbs/all/poc_barcode_1d.jpg" alt="1 次元バーコード" loading="lazy" width="200" height="200"><span>1 次元バーコード</span></a><button type="button" class="vq" data-ask="poc_barcode_1d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 1 次元バーコード">?</button></div>
<div class="vcell"><a id="a-poc-battery-electrode-tortuosity" href="../articles/assets/poc/poc_battery_electrode_tortuosity/01_scene.png"><img src="thumbs/all/poc_battery_electrode_tortuosity.jpg" alt="電極の屈曲度" loading="lazy" width="200" height="200"><span>電極の屈曲度</span></a><button type="button" class="vq" data-ask="poc_battery_electrode_tortuosity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電極の屈曲度">?</button></div>
<div class="vcell"><a id="a-poc-bearing-diagnosis" href="../articles/assets/poc/poc_bearing_diagnosis/01_envelope_vs_raw.png"><img src="thumbs/all/poc_bearing_diagnosis.jpg" alt="軸受の異常診断" loading="lazy" width="200" height="200"><span>軸受の異常診断</span></a><button type="button" class="vq" data-ask="poc_bearing_diagnosis" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 軸受の異常診断">?</button></div>
<div class="vcell"><a id="a-poc-bump-coplanarity" href="../articles/assets/poc/poc_bump_coplanarity/01_scene.png"><img src="thumbs/all/poc_bump_coplanarity.jpg" alt="バンプ共平面性" loading="lazy" width="200" height="200"><span>バンプ共平面性</span></a><button type="button" class="vq" data-ask="poc_bump_coplanarity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: バンプ共平面性">?</button></div>
<div class="vcell"><a id="a-poc-crack-width" href="../articles/assets/poc/poc_crack_width/05_real_crack_rebin.png"><img src="thumbs/all/poc_crack_width.jpg" alt="ひび割れ幅" loading="lazy" width="200" height="200"><span>ひび割れ幅</span></a><button type="button" class="vq" data-ask="poc_crack_width" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ひび割れ幅">?</button></div>
<div class="vcell"><a id="a-poc-fabric-defect" href="../articles/assets/poc/poc_fabric_defect/06_real_defects.png"><img src="thumbs/all/poc_fabric_defect.jpg" alt="織物の欠陥" loading="lazy" width="200" height="200"><span>織物の欠陥</span></a><button type="button" class="vq" data-ask="poc_fabric_defect" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 織物の欠陥">?</button></div>
<div class="vcell"><a id="a-poc-leak-localization" href="../articles/assets/poc/poc_leak_localization/01_scene.png"><img src="thumbs/all/poc_leak_localization.jpg" alt="音で漏水探知" loading="lazy" width="200" height="200"><span>音で漏水探知</span></a><button type="button" class="vq" data-ask="poc_leak_localization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 音で漏水探知">?</button></div>
<div class="vcell"><a id="a-poc-machine-condition-fusion" href="../articles/assets/poc/poc_machine_condition_fusion/01_scene_machine.png"><img src="thumbs/all/poc_machine_condition_fusion.jpg" alt="設備保全の融合" loading="lazy" width="200" height="200"><span>設備保全の融合</span></a><button type="button" class="vq" data-ask="poc_machine_condition_fusion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 設備保全の融合">?</button></div>
<div class="vcell"><a id="a-poc-matrix-code-reading" href="../articles/assets/poc/poc_matrix_code_reading/01_symbol_and_errors.png"><img src="thumbs/all/poc_matrix_code_reading.jpg" alt="2 値コードを読む" loading="lazy" width="200" height="200"><span>2 値コードを読む</span></a><button type="button" class="vq" data-ask="poc_matrix_code_reading" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2 値コードを読む">?</button></div>
<div class="vcell"><a id="a-poc-moire-screen" href="../articles/assets/poc/poc_moire_screen/01_failure_split_plot.png"><img src="thumbs/all/poc_moire_screen.jpg" alt="モアレとムラ" loading="lazy" width="200" height="200"><span>モアレとムラ</span></a><button type="button" class="vq" data-ask="poc_moire_screen" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: モアレとムラ">?</button></div>
<div class="vcell"><a id="a-poc-print-registration" href="../articles/assets/poc/poc_print_registration/01_plates.png"><img src="thumbs/all/poc_print_registration.jpg" alt="印刷の版ずれ" loading="lazy" width="200" height="200"><span>印刷の版ずれ</span></a><button type="button" class="vq" data-ask="poc_print_registration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 印刷の版ずれ">?</button></div>
<div class="vcell"><a id="a-poc-real-texture-invariance" href="../articles/assets/poc/poc_real_texture_invariance/01_textures.png"><img src="thumbs/all/poc_real_texture_invariance.jpg" alt="実写テクスチャ回転" loading="lazy" width="200" height="200"><span>実写テクスチャ回転</span></a><button type="button" class="vq" data-ask="poc_real_texture_invariance" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写テクスチャ回転">?</button></div>
<div class="vcell"><a id="a-poc-recycling-sorting" href="../articles/assets/poc/poc_recycling_sorting/01_scene.png"><img src="thumbs/all/poc_recycling_sorting.jpg" alt="廃棄物の材質選別" loading="lazy" width="200" height="200"><span>廃棄物の材質選別</span></a><button type="button" class="vq" data-ask="poc_recycling_sorting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 廃棄物の材質選別">?</button></div>
<div class="vcell"><a id="a-poc-solder-fillet-aoi" href="../articles/assets/poc/poc_solder_fillet_aoi/01_ring_lut.png"><img src="thumbs/all/poc_solder_fillet_aoi.jpg" alt="はんだの AOI" loading="lazy" width="200" height="200"><span>はんだの AOI</span></a><button type="button" class="vq" data-ask="poc_solder_fillet_aoi" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: はんだの AOI">?</button></div>
<div class="vcell"><a id="a-poc-spc" href="../articles/assets/poc/poc_spc/01_spc_xbar_chart.png"><img src="thumbs/all/poc_spc.jpg" alt="統計的工程管理" loading="lazy" width="200" height="200"><span>統計的工程管理</span></a><button type="button" class="vq" data-ask="poc_spc" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 統計的工程管理">?</button></div>
<div class="vcell"><a id="a-poc-mt-hidden-fault" href="../articles/assets/poc/poc_mt_hidden_fault/01_mt_hidden_cloud.png"><img src="thumbs/all/poc_mt_hidden_fault.jpg" alt="MT 法の異常検知" loading="lazy" width="200" height="200"><span>MT 法の異常検知</span></a><button type="button" class="vq" data-ask="poc_mt_hidden_fault" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: MT 法の異常検知">?</button></div>
<div class="vcell"><a id="a-poc-text-region-truth" href="../articles/assets/poc/poc_text_region_truth/01_text_region_scene.png"><img src="thumbs/all/poc_text_region_truth.jpg" alt="文字領域の検出" loading="lazy" width="200" height="200"><span>文字領域の検出</span></a><button type="button" class="vq" data-ask="poc_text_region_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 文字領域の検出">?</button></div>
<div class="vcell"><a id="a-poc-thermal-drift-metrology" href="../articles/assets/poc/poc_thermal_drift_metrology/01_separate_drifts.png"><img src="thumbs/all/poc_thermal_drift_metrology.jpg" alt="カメラの熱ドリフト" loading="lazy" width="200" height="200"><span>カメラの熱ドリフト</span></a><button type="button" class="vq" data-ask="poc_thermal_drift_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラの熱ドリフト">?</button></div>
<div class="vcell"><a id="a-poc-thermal-radiometry" href="../articles/assets/poc/poc_thermal_radiometry/01_floor.png"><img src="thumbs/all/poc_thermal_radiometry.jpg" alt="熱画像と温度" loading="lazy" width="200" height="200"><span>熱画像と温度</span></a><button type="button" class="vq" data-ask="poc_thermal_radiometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 熱画像と温度">?</button></div>
<div class="vcell"><a id="a-poc-thermography-ndt" href="../articles/assets/poc/poc_thermography_ndt/01_depth_table.png"><img src="thumbs/all/poc_thermography_ndt.jpg" alt="熱画像の欠陥深さ" loading="lazy" width="200" height="200"><span>熱画像の欠陥深さ</span></a><button type="button" class="vq" data-ask="poc_thermography_ndt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 熱画像の欠陥深さ">?</button></div>
<div class="vcell"><a id="a-poc-veiling-glare" href="../articles/assets/poc/poc_veiling_glare/01_verdict.png"><img src="thumbs/all/poc_veiling_glare.jpg" alt="迷光とコントラスト" loading="lazy" width="200" height="200"><span>迷光とコントラスト</span></a><button type="button" class="vq" data-ask="poc_veiling_glare" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 迷光とコントラスト">?</button></div>
<div class="vcell"><a id="a-poc-emva1288-sensor" href="../articles/assets/poc/poc_emva1288_sensor/01_raw_dark_flat_saturation.png"><img src="thumbs/all/poc_emva1288_sensor.jpg" alt="EMVA 1288 測定" loading="lazy" width="200" height="200"><span>EMVA 1288 測定</span></a><button type="button" class="vq" data-ask="poc_emva1288_sensor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: EMVA 1288 測定">?</button></div>
<div class="vcell"><a id="a-poc-emva1288-in-camera-processing" href="../articles/assets/poc/poc_emva1288_in_camera_processing/01_datasheet_lies.png"><img src="thumbs/all/poc_emva1288_in_camera_processing.jpg" alt="前処理がデータシートを嘘にする" loading="lazy" width="200" height="200"><span>前処理がデータシートを嘘にする</span></a><button type="button" class="vq" data-ask="poc_emva1288_in_camera_processing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 前処理がデータシートを嘘にする">?</button></div>
<div class="vcell"><a id="a-poc-web-roll-periodicity" href="../articles/assets/poc/poc_web_roll_periodicity/01_scene_web.png"><img src="thumbs/all/poc_web_roll_periodicity.jpg" alt="搬送ロールの傷" loading="lazy" width="200" height="200"><span>搬送ロールの傷</span></a><button type="button" class="vq" data-ask="poc_web_roll_periodicity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 搬送ロールの傷">?</button></div>
<div class="vcell"><a id="a-poc-weld-bead-profile" href="../articles/assets/poc/poc_weld_bead_profile/05_real_laser_line.png"><img src="thumbs/all/poc_weld_bead_profile.jpg" alt="溶接ビード断面" loading="lazy" width="200" height="200"><span>溶接ビード断面</span></a><button type="button" class="vq" data-ask="poc_weld_bead_profile" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 溶接ビード断面">?</button></div>
<div class="vcell"><a id="a-poc-weld-bead-scan-angle" href="../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png"><img src="thumbs/all/poc_weld_bead_scan_angle.jpg" alt="溶接ビード走査" loading="lazy" width="200" height="200"><span>溶接ビード走査</span></a><button type="button" class="vq" data-ask="poc_weld_bead_scan_angle" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 溶接ビード走査">?</button></div>
<div class="vcell"><a id="a-poc-weld-radiograph-porosity" href="../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png"><img src="thumbs/all/poc_weld_radiograph_porosity.jpg" alt="溶接の気孔" loading="lazy" width="200" height="200"><span>溶接の気孔</span></a><button type="button" class="vq" data-ask="poc_weld_radiograph_porosity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 溶接の気孔">?</button></div>
<div class="vcell"><a id="a-poc-glyph-typo-detection" href="../articles/assets/poc/poc_glyph_typo_detection/01_sign_before_after.png"><img src="thumbs/all/poc_glyph_typo_detection.jpg" alt="画像の誤字検出" loading="lazy" width="200" height="200"><span>画像の誤字検出</span></a><button type="button" class="vq" data-ask="poc_glyph_typo_detection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画像の誤字検出">?</button></div>
<div class="vcell"><a id="a-poc-print-layer-inspection" href="../articles/assets/poc/poc_print_layer_inspection/01_slice_stack.png"><img src="thumbs/all/poc_print_layer_inspection.jpg" alt="3D プリント層検査" loading="lazy" width="200" height="200"><span>3D プリント層検査</span></a><button type="button" class="vq" data-ask="poc_print_layer_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 3D プリント層検査">?</button></div>
<div class="vcell"><a id="a-poc-agv-fleet" href="../articles/assets/poc/poc_agv_fleet/01_agv_naive_vs_adg.mp4"><img src="thumbs/all/poc_agv_fleet.jpg" alt="AGV の倉庫" loading="lazy" width="200" height="200"><b>&#9654;</b><span>AGV の倉庫</span></a><button type="button" class="vq" data-ask="poc_agv_fleet" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: AGV の倉庫">?</button></div>
<div class="vcell"><a id="a-poc-am-thermal-to-ct" href="../articles/assets/poc/poc_am_thermal_to_ct/01_melt_pool_frames.mp4"><img src="thumbs/all/poc_am_thermal_to_ct.jpg" alt="積層造形と CT" loading="lazy" width="200" height="200"><b>&#9654;</b><span>積層造形と CT</span></a><button type="button" class="vq" data-ask="poc_am_thermal_to_ct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 積層造形と CT">?</button></div>
<div class="vcell"><a id="a-poc-symmetry-self-reference-inspection" href="../articles/assets/poc/poc_symmetry_self_reference_inspection/01_self_reference_defect.png"><img src="thumbs/all/poc_symmetry_self_reference_inspection.jpg" alt="2-D対称性の自己参照検査" loading="lazy" width="200" height="200"><span>2-D対称性の自己参照検査</span></a><button type="button" class="vq" data-ask="poc_symmetry_self_reference_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2-D対称性の自己参照検査">?</button></div>
<div class="vcell"><a id="a-poc-si-wafer-pl-defect-visibility" href="../articles/assets/poc/poc_si_wafer_pl_defect_visibility/01_pl_groove_vs_diffusion_length.png"><img src="thumbs/all/poc_si_wafer_pl_defect_visibility.jpg" alt="PL 像の溝と拡散長" loading="lazy" width="200" height="200"><span>PL 像の溝と拡散長</span></a><button type="button" class="vq" data-ask="poc_si_wafer_pl_defect_visibility" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: PL 像の溝と拡散長">?</button></div>
<div class="vcell"><a id="a-poc-dense-bubble-count" href="../articles/assets/poc/poc_dense_bubble_count/12_pair_merging.gif"><img src="thumbs/all/poc_dense_bubble_count.jpg" alt="密集した泡を数える(決まらなければ区間)" loading="lazy" width="200" height="200"><b>&#9654;</b><span>密集した泡を数える(決まらなければ区間)</span></a><button type="button" class="vq" data-ask="poc_dense_bubble_count" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 密集した泡を数える(決まらなければ区間)">?</button></div>
<div class="vcell"><a id="a-poc-grating-interferometry" href="../articles/assets/poc/poc_grating_interferometry/12_real_three_images.png"><img src="thumbs/all/poc_grating_interferometry.jpg" alt="格子干渉計(暗視野で見える繊維・割れ・気孔)" loading="lazy" width="200" height="200"><span>格子干渉計(暗視野で見える繊維・割れ・気孔)</span></a><button type="button" class="vq" data-ask="poc_grating_interferometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 格子干渉計(暗視野で見える繊維・割れ・気孔)">?</button></div>
<div class="vcell"><a id="a-poc-dual-energy-xray" href="../articles/assets/poc/poc_dual_energy_xray/13_real_tray_xray.png"><img src="thumbs/all/poc_dual_energy_xray.jpg" alt="肉の中の骨片とガラスを 2 つのエネルギーで見つける(デュアルエナジー X 線)" loading="lazy" width="200" height="200"><span>肉の中の骨片とガラスを 2 つのエネルギーで見つける(デュアルエナジー X 線)</span></a><button type="button" class="vq" data-ask="poc_dual_energy_xray" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 肉の中の骨片とガラスを 2 つのエネルギーで見つける(デュアルエナジー X 線)">?</button></div>
<div class="vcell"><a id="a-poc-code-matching-breakdown" href="../articles/assets/poc/poc_code_matching_breakdown/05_highlight_sweep.gif"><img src="thumbs/all/poc_code_matching_breakdown.jpg" alt="照明と遮蔽に強い符号の照合" loading="lazy" width="200" height="200"><b>&#9654;</b><span>照明と遮蔽に強い符号の照合</span></a><button type="button" class="vq" data-ask="poc_code_matching_breakdown" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明と遮蔽に強い符号の照合">?</button></div>
<div class="vcell"><a id="a-poc-patch-anomaly" href="../articles/assets/poc/poc_patch_anomaly/01_anomaly_maps.png"><img src="thumbs/all/poc_patch_anomaly.jpg" alt="良品だけから学ぶパッチ特徴の異常検知(古典特徴の分布と記憶)" loading="lazy" width="200" height="200"><span>良品だけから学ぶパッチ特徴の異常検知(古典特徴の分布と記憶)</span></a><button type="button" class="vq" data-ask="poc_patch_anomaly" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 良品だけから学ぶパッチ特徴の異常検知(古典特徴の分布と記憶)">?</button></div>
<div class="vcell"><a id="a-poc-braid-homotopy-classes" href="../articles/assets/poc/poc_braid_homotopy_classes/01_braid_classes_spacetime.gif"><img src="thumbs/all/poc_braid_homotopy_classes.jpg" alt="複数ロボットの計画を組紐の回り方で分ける" loading="lazy" width="200" height="200"><b>&#9654;</b><span>複数ロボットの計画を組紐の回り方で分ける</span></a><button type="button" class="vq" data-ask="poc_braid_homotopy_classes" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 複数ロボットの計画を組紐の回り方で分ける">?</button></div>
<div class="vcell"><a id="a-poc-wavefront-aberration-limits" href="../articles/assets/poc/poc_wavefront_aberration_limits/01_aberration_limits.png"><img src="thumbs/all/poc_wavefront_aberration_limits.jpg" alt="収差の形で変わる Maréchal 近似の限界" loading="lazy" width="200" height="200"><span>収差の形で変わる Maréchal 近似の限界</span></a><button type="button" class="vq" data-ask="poc_wavefront_aberration_limits" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 収差の形で変わる Maréchal 近似の限界">?</button></div>
<div class="vcell"><a id="a-poc-mueller-dofp-observability" href="../articles/assets/poc/poc_mueller_dofp_observability/01_observability.png"><img src="thumbs/all/poc_mueller_dofp_observability.jpg" alt="4 方位偏光カメラに見えない Mueller 行列の 7 次元" loading="lazy" width="200" height="200"><span>4 方位偏光カメラに見えない Mueller 行列の 7 次元</span></a><button type="button" class="vq" data-ask="poc_mueller_dofp_observability" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4 方位偏光カメラに見えない Mueller 行列の 7 次元">?</button></div>
<div class="vcell"><a id="a-poc-slanted-edge-sfr-limits" href="../articles/assets/poc/poc_slanted_edge_sfr_limits/01_sfr_limits.png"><img src="thumbs/all/poc_slanted_edge_sfr_limits.jpg" alt="斜めエッジ SFR はガンマで MTF50 を誤る" loading="lazy" width="200" height="200"><span>斜めエッジ SFR はガンマで MTF50 を誤る</span></a><button type="button" class="vq" data-ask="poc_slanted_edge_sfr_limits" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 斜めエッジ SFR はガンマで MTF50 を誤る">?</button></div>
<div class="vcell"><a id="a-poc-threshold-transfer-after-normalization" href="../articles/assets/poc/poc_threshold_transfer_after_normalization/01_threshold_transfer.png"><img src="thumbs/all/poc_threshold_transfer_after_normalization.jpg" alt="生の輝度しきい値は照明ごとに合わせ直すが、kσ と P-tile はそのまま移る" loading="lazy" width="200" height="200"><span>生の輝度しきい値は照明ごとに合わせ直すが、kσ と P-tile はそのまま移る</span></a><button type="button" class="vq" data-ask="poc_threshold_transfer_after_normalization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 生の輝度しきい値は照明ごとに合わせ直すが、kσ と P-tile はそのまま移る">?</button></div>
<div class="vcell"><a id="a-poc-hdr-glossy-metal-inspection" href="../articles/assets/poc/poc_hdr_glossy_metal_inspection/02_results.png"><img src="thumbs/all/poc_hdr_glossy_metal_inspection.jpg" alt="光沢金属の 2 本の傷は露出 1 回では両方見えず、応答を測った HDR で見える" loading="lazy" width="200" height="200"><span>光沢金属の 2 本の傷は露出 1 回では両方見えず、応答を測った HDR で見える</span></a><button type="button" class="vq" data-ask="poc_hdr_glossy_metal_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光沢金属の 2 本の傷は露出 1 回では両方見えず、応答を測った HDR で見える">?</button></div>
<div class="vcell"><a id="a-poc-symbol-package-1d" href="../articles/assets/poc/poc_symbol_package_1d/01_ean13_defocus.png"><img src="thumbs/all/poc_symbol_package_1d.jpg" alt="90 % 読めるぼけでも、バーコードの印字品質は F" loading="lazy" width="200" height="200"><span>90 % 読めるぼけでも、バーコードの印字品質は F</span></a><button type="button" class="vq" data-ask="poc_symbol_package_1d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 90 % 読めるぼけでも、バーコードの印字品質は F">?</button></div>
<div class="vcell"><a id="a-poc-symbol-part-dpm" href="../articles/assets/poc/poc_symbol_part_dpm/01_dpm_datamatrix.png"><img src="thumbs/all/poc_symbol_part_dpm.jpg" alt="ドットピーンの Data Matrix は、ぼけると zxing-cpp に読めるようになる" loading="lazy" width="200" height="200"><span>ドットピーンの Data Matrix は、ぼけると zxing-cpp に読めるようになる</span></a><button type="button" class="vq" data-ask="poc_symbol_part_dpm" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ドットピーンの Data Matrix は、ぼけると zxing-cpp に読めるようになる">?</button></div>
<div class="vcell"><a id="a-poc-symbol-lot-ocr" href="../articles/assets/poc/poc_symbol_lot_ocr/01_lot_ocr_defocus.png"><img src="thumbs/all/poc_symbol_lot_ocr.jpg" alt="ロット番号の OCR は、学習の範囲を越えたぼけで棄却でなく誤読に変わる" loading="lazy" width="200" height="200"><span>ロット番号の OCR は、学習の範囲を越えたぼけで棄却でなく誤読に変わる</span></a><button type="button" class="vq" data-ask="poc_symbol_lot_ocr" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ロット番号の OCR は、学習の範囲を越えたぼけで棄却でなく誤読に変わる">?</button></div>
<div class="vcell"><a id="a-poc-real-typewritten-ocr" href="../articles/assets/poc/poc_real_typewritten_ocr/01_reading.png"><img src="thumbs/all/poc_real_typewritten_ocr.jpg" alt="1943 年のタイプ打ちの報告を古典 OCR で読む" loading="lazy" width="200" height="200"><span>1943 年のタイプ打ちの報告を古典 OCR で読む</span></a><button type="button" class="vq" data-ask="poc_real_typewritten_ocr" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 1943 年のタイプ打ちの報告を古典 OCR で読む">?</button></div>
<div class="vcell"><a id="a-poc-ct-casting-sparse-views" href="../articles/assets/poc/poc_ct_casting_sparse_views/01_slices.png"><img src="thumbs/all/poc_ct_casting_sparse_views.jpg" alt="鋳物の空隙の CT: RMSE で 1 位の再構成が、欠損で測る空隙の体積では 1 位でなかった(32³ の合成。2 値化した体積では逆)" loading="lazy" width="200" height="200"><span>鋳物の空隙の CT: RMSE で 1 位の再構成が、欠損で測る空隙の体積では 1 位でなかった(32³ の合成。2 値化した体積では逆)</span></a><button type="button" class="vq" data-ask="poc_ct_casting_sparse_views" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 鋳物の空隙の CT: RMSE で 1 位の再構成が、欠損で測る空隙の体積では 1 位でなかった(32³ の合成。2 値化した体積では逆)">?</button></div>
<div class="vcell"><a id="a-poc-surface-defect-classifiers" href="../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><img src="thumbs/all/poc_surface_defect_classifiers.jpg" alt="金属の表面の欠陥を学習した分類器で仕分ける ―― 研削の筋に沿う傷は 4 本に 3 本を見落とし、知らない孔は 95 % 拒否する" loading="lazy" width="200" height="200"><span>金属の表面の欠陥を学習した分類器で仕分ける ―― 研削の筋に沿う傷は 4 本に 3 本を見落とし、知らない孔は 95 % 拒否する</span></a><button type="button" class="vq" data-ask="poc_surface_defect_classifiers" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 金属の表面の欠陥を学習した分類器で仕分ける ―― 研削の筋に沿う傷は 4 本に 3 本を見落とし、知らない孔は 95 % 拒否する">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>寸法・形状計測</b> (55)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-aoi-ct-traceability" href="../articles/assets/poc/poc_aoi_ct_traceability/01_inspection_and_reconstructed_ct.png"><img src="thumbs/all/poc_aoi_ct_traceability.jpg" alt="AOI と CT の対応" loading="lazy" width="200" height="200"><span>AOI と CT の対応</span></a><button type="button" class="vq" data-ask="poc_aoi_ct_traceability" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: AOI と CT の対応">?</button></div>
<div class="vcell"><a id="a-poc-asbuilt-wall-deviation" href="../articles/assets/poc/poc_asbuilt_wall_deviation/01_scene.png"><img src="thumbs/all/poc_asbuilt_wall_deviation.jpg" alt="竣工した壁の歪み" loading="lazy" width="200" height="200"><span>竣工した壁の歪み</span></a><button type="button" class="vq" data-ask="poc_asbuilt_wall_deviation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 竣工した壁の歪み">?</button></div>
<div class="vcell"><a id="a-poc-battery-electrode-breathing" href="../articles/assets/poc/poc_battery_electrode_breathing/01_scene.png"><img src="thumbs/all/poc_battery_electrode_breathing.jpg" alt="電極の呼吸" loading="lazy" width="200" height="200"><span>電極の呼吸</span></a><button type="button" class="vq" data-ask="poc_battery_electrode_breathing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電極の呼吸">?</button></div>
<div class="vcell"><a id="a-poc-bilateral-asymmetry" href="../articles/assets/poc/poc_bilateral_asymmetry/01_floor_vs_spacing.png"><img src="thumbs/all/poc_bilateral_asymmetry.jpg" alt="左右非対称性" loading="lazy" width="200" height="200"><span>左右非対称性</span></a><button type="button" class="vq" data-ask="poc_bilateral_asymmetry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 左右非対称性">?</button></div>
<div class="vcell"><a id="a-poc-dic-strain" href="../articles/assets/poc/poc_dic_strain/05_tensile_ramp.mp4"><img src="thumbs/all/poc_dic_strain.jpg" alt="DIC ひずみ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>DIC ひずみ</span></a><button type="button" class="vq" data-ask="poc_dic_strain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: DIC ひずみ">?</button></div>
<div class="vcell"><a id="a-poc-die-tilt-tsv-overlay" href="../articles/assets/poc/poc_die_tilt_tsv_overlay/01_scene.png"><img src="thumbs/all/poc_die_tilt_tsv_overlay.jpg" alt="ダイ傾きと TSV" loading="lazy" width="200" height="200"><span>ダイ傾きと TSV</span></a><button type="button" class="vq" data-ask="poc_die_tilt_tsv_overlay" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ダイ傾きと TSV">?</button></div>
<div class="vcell"><a id="a-poc-dimensional-inspection" href="../articles/assets/poc/poc_dimensional_inspection/01_slot_bias.png"><img src="thumbs/all/poc_dimensional_inspection.jpg" alt="部品の寸法検査" loading="lazy" width="200" height="200"><span>部品の寸法検査</span></a><button type="button" class="vq" data-ask="poc_dimensional_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 部品の寸法検査">?</button></div>
<div class="vcell"><a id="a-poc-fiber-orientation" href="../articles/assets/poc/poc_fiber_orientation/01_scene.png"><img src="thumbs/all/poc_fiber_orientation.jpg" alt="繊維の配向" loading="lazy" width="200" height="200"><span>繊維の配向</span></a><button type="button" class="vq" data-ask="poc_fiber_orientation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 繊維の配向">?</button></div>
<div class="vcell"><a id="a-poc-gear-tooth-metrology" href="../articles/assets/poc/poc_gear_tooth_metrology/01_scene.png"><img src="thumbs/all/poc_gear_tooth_metrology.jpg" alt="歯車の歯形" loading="lazy" width="200" height="200"><span>歯車の歯形</span></a><button type="button" class="vq" data-ask="poc_gear_tooth_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 歯車の歯形">?</button></div>
<div class="vcell"><a id="a-poc-metal-grain-size" href="../articles/assets/poc/poc_metal_grain_size/15_real_tbm_breaks.png"><img src="thumbs/all/poc_metal_grain_size.jpg" alt="結晶粒度" loading="lazy" width="200" height="200"><span>結晶粒度</span></a><button type="button" class="vq" data-ask="poc_metal_grain_size" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 結晶粒度">?</button></div>
<div class="vcell"><a id="a-poc-multibeam-bathymetry" href="../articles/assets/poc/poc_multibeam_bathymetry/17_survey.mp4"><img src="thumbs/all/poc_multibeam_bathymetry.jpg" alt="多ビーム測深" loading="lazy" width="200" height="200"><b>&#9654;</b><span>多ビーム測深</span></a><button type="button" class="vq" data-ask="poc_multibeam_bathymetry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 多ビーム測深">?</button></div>
<div class="vcell"><a id="a-poc-particle-sizing" href="../articles/assets/poc/poc_particle_sizing/01_scene.png"><img src="thumbs/all/poc_particle_sizing.jpg" alt="粒度分布" loading="lazy" width="200" height="200"><span>粒度分布</span></a><button type="button" class="vq" data-ask="poc_particle_sizing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粒度分布">?</button></div>
<div class="vcell"><a id="a-poc-compendial-particle-microscopy" href="../articles/assets/poc/poc_compendial_particle_microscopy/01_compendial_particle_microscopy_main.png"><img src="thumbs/all/poc_compendial_particle_microscopy.jpg" alt="顕微鏡の粒子径分布" loading="lazy" width="200" height="200"><span>顕微鏡の粒子径分布</span></a><button type="button" class="vq" data-ask="poc_compendial_particle_microscopy" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 顕微鏡の粒子径分布">?</button></div>
<div class="vcell"><a id="a-poc-vial-particle-pod" href="../articles/assets/poc/poc_vial_particle_pod/01_spin_stop_tracks.png"><img src="thumbs/all/poc_vial_particle_pod.jpg" alt="回転停止後のバイアル粒子検査" loading="lazy" width="200" height="200"><span>回転停止後のバイアル粒子検査</span></a><button type="button" class="vq" data-ask="poc_vial_particle_pod" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 回転停止後のバイアル粒子検査">?</button></div>
<div class="vcell"><a id="a-poc-rail-corrugation" href="../articles/assets/poc/poc_rail_corrugation/01_planted_components.png"><img src="thumbs/all/poc_rail_corrugation.jpg" alt="レールの波状摩耗" loading="lazy" width="200" height="200"><span>レールの波状摩耗</span></a><button type="button" class="vq" data-ask="poc_rail_corrugation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レールの波状摩耗">?</button></div>
<div class="vcell"><a id="a-poc-real-coin-metrology" href="../articles/assets/poc/poc_real_coin_metrology/01_scene.png"><img src="thumbs/all/poc_real_coin_metrology.jpg" alt="実写のコイン" loading="lazy" width="200" height="200"><span>実写のコイン</span></a><button type="button" class="vq" data-ask="poc_real_coin_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のコイン">?</button></div>
<div class="vcell"><a id="a-poc-screw-thread-metrology" href="../articles/assets/poc/poc_screw_thread_metrology/01_zero_spectrum.png"><img src="thumbs/all/poc_screw_thread_metrology.jpg" alt="ねじの輪郭" loading="lazy" width="200" height="200"><span>ねじの輪郭</span></a><button type="button" class="vq" data-ask="poc_screw_thread_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ねじの輪郭">?</button></div>
<div class="vcell"><a id="a-poc-stockpile-volume" href="../articles/assets/poc/poc_stockpile_volume/07_scan_orbit.mp4"><img src="thumbs/all/poc_stockpile_volume.jpg" alt="堆積物の体積" loading="lazy" width="200" height="200"><b>&#9654;</b><span>堆積物の体積</span></a><button type="button" class="vq" data-ask="poc_stockpile_volume" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 堆積物の体積">?</button></div>
<div class="vcell"><a id="a-poc-strain-history" href="../articles/assets/poc/poc_strain_history/05_history_video.mp4"><img src="thumbs/all/poc_strain_history.jpg" alt="クリープひずみ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>クリープひずみ</span></a><button type="button" class="vq" data-ask="poc_strain_history" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: クリープひずみ">?</button></div>
<div class="vcell"><a id="a-poc-surface-roughness" href="../articles/assets/poc/poc_surface_roughness/01_surface_components.png"><img src="thumbs/all/poc_surface_roughness.jpg" alt="表面粗さ" loading="lazy" width="200" height="200"><span>表面粗さ</span></a><button type="button" class="vq" data-ask="poc_surface_roughness" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 表面粗さ">?</button></div>
<div class="vcell"><a id="a-poc-tacsim-elastic-membrane" href="../articles/assets/poc/poc_tacsim_elastic_membrane/03_tacsim_force_sweep.gif"><img src="thumbs/all/poc_tacsim_elastic_membrane.jpg" alt="視触覚センサ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>視触覚センサ</span></a><button type="button" class="vq" data-ask="poc_tacsim_elastic_membrane" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 視触覚センサ">?</button></div>
<div class="vcell"><a id="a-poc-tacsim-marker-shear" href="../articles/assets/poc/poc_tacsim_marker_shear/02_tacslip_stick_circle_shrinks.gif"><img src="thumbs/all/poc_tacsim_marker_shear.jpg" alt="触覚のせん断" loading="lazy" width="200" height="200"><b>&#9654;</b><span>触覚のせん断</span></a><button type="button" class="vq" data-ask="poc_tacsim_marker_shear" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 触覚のせん断">?</button></div>
<div class="vcell"><a id="a-poc-tactile-dipole-torque" href="../articles/assets/poc/poc_tactile_dipole_torque/02_tactorque_dipole_grows_with_M.gif"><img src="thumbs/all/poc_tactile_dipole_torque.jpg" alt="触覚双極子" loading="lazy" width="200" height="200"><b>&#9654;</b><span>触覚双極子</span></a><button type="button" class="vq" data-ask="poc_tactile_dipole_torque" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 触覚双極子">?</button></div>
<div class="vcell"><a id="a-poc-granular-heap-repose" href="../articles/assets/poc/poc_granular_heap_repose/11_granular_datum_tilt_sweep.gif"><img src="thumbs/all/poc_granular_heap_repose.jpg" alt="粉体の山" loading="lazy" width="200" height="200"><b>&#9654;</b><span>粉体の山</span></a><button type="button" class="vq" data-ask="poc_granular_heap_repose" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粉体の山">?</button></div>
<div class="vcell"><a id="a-poc-food-cutting-measure" href="../articles/assets/poc/poc_food_cutting_measure/01_cutting_track_force.gif"><img src="thumbs/all/poc_food_cutting_measure.jpg" alt="食材の切断" loading="lazy" width="200" height="200"><b>&#9654;</b><span>食材の切断</span></a><button type="button" class="vq" data-ask="poc_food_cutting_measure" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 食材の切断">?</button></div>
<div class="vcell"><a id="a-poc-tacdome-large-deformation" href="../articles/assets/poc/poc_tacdome_large_deformation/01_tacdome_press_sweep.gif"><img src="thumbs/all/poc_tacdome_large_deformation.jpg" alt="ドーム指先の接触" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ドーム指先の接触</span></a><button type="button" class="vq" data-ask="poc_tacdome_large_deformation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ドーム指先の接触">?</button></div>
<div class="vcell"><a id="a-poc-polish-wipe-measure" href="../articles/assets/poc/poc_polish_wipe_measure/01_polish_raster_wipe_coat.gif"><img src="thumbs/all/poc_polish_wipe_measure.jpg" alt="研磨と拭き取り" loading="lazy" width="200" height="200"><b>&#9654;</b><span>研磨と拭き取り</span></a><button type="button" class="vq" data-ask="poc_polish_wipe_measure" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 研磨と拭き取り">?</button></div>
<div class="vcell"><a id="a-poc-powder-scoop-pour" href="../articles/assets/poc/poc_powder_scoop_pour/03_scoop_stream_synthetic_frames.gif"><img src="thumbs/all/poc_powder_scoop_pour.jpg" alt="粉体のすくい注ぎ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>粉体のすくい注ぎ</span></a><button type="button" class="vq" data-ask="poc_powder_scoop_pour" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粉体のすくい注ぎ">?</button></div>
<div class="vcell"><a id="a-poc-powder-grinding-ae" href="../articles/assets/poc/poc_powder_grinding_ae/07_psd_fining_during_grinding.gif"><img src="thumbs/all/poc_powder_grinding_ae.jpg" alt="乳鉢の粉砕" loading="lazy" width="200" height="200"><b>&#9654;</b><span>乳鉢の粉砕</span></a><button type="button" class="vq" data-ask="poc_powder_grinding_ae" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 乳鉢の粉砕">?</button></div>
<div class="vcell"><a id="a-poc-pxrd-phase-peel" href="../articles/assets/poc/poc_pxrd_phase_peel/01_phase_peel.gif"><img src="thumbs/all/poc_pxrd_phase_peel.jpg" alt="X 線回折の相分離" loading="lazy" width="200" height="200"><b>&#9654;</b><span>X 線回折の相分離</span></a><button type="button" class="vq" data-ask="poc_pxrd_phase_peel" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: X 線回折の相分離">?</button></div>
<div class="vcell"><a id="a-poc-dose-uniformity-from-grinding" href="../articles/assets/poc/poc_dose_uniformity_from_grinding/01_cv_bias_decomposition.png"><img src="thumbs/all/poc_dose_uniformity_from_grinding.jpg" alt="薬の量の均一性" loading="lazy" width="200" height="200"><span>薬の量の均一性</span></a><button type="button" class="vq" data-ask="poc_dose_uniformity_from_grinding" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 薬の量の均一性">?</button></div>
<div class="vcell"><a id="a-poc-knife-tactile-toughness" href="../articles/assets/poc/poc_knife_tactile_toughness/06_cut_with_fingertip_pads.gif"><img src="thumbs/all/poc_knife_tactile_toughness.jpg" alt="指先で包丁を持つ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>指先で包丁を持つ</span></a><button type="button" class="vq" data-ask="poc_knife_tactile_toughness" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 指先で包丁を持つ">?</button></div>
<div class="vcell"><a id="a-poc-measurement-system-analysis" href="../articles/assets/poc/poc_measurement_system_analysis/16_breakdown_movie.gif"><img src="thumbs/all/poc_measurement_system_analysis.jpg" alt="ゲージ R&R" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ゲージ R&R</span></a><button type="button" class="vq" data-ask="poc_measurement_system_analysis" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ゲージ R&amp;R">?</button></div>
<div class="vcell"><a id="a-poc-pod-lighting" href="../articles/assets/poc/poc_pod_lighting/03_pod_curves.png"><img src="thumbs/all/poc_pod_lighting.jpg" alt="照明ごとの検出確率" loading="lazy" width="200" height="200"><span>照明ごとの検出確率</span></a><button type="button" class="vq" data-ask="poc_pod_lighting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明ごとの検出確率">?</button></div>
<div class="vcell"><a id="a-poc-laser-line-speckle-floor" href="../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png"><img src="thumbs/all/poc_laser_line_speckle_floor.jpg" alt="光切断のスペックルの床" loading="lazy" width="200" height="200"><span>光切断のスペックルの床</span></a><button type="button" class="vq" data-ask="poc_laser_line_speckle_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光切断のスペックルの床">?</button></div>
<div class="vcell"><a id="a-poc-shape-from-polarization" href="../articles/assets/poc/poc_shape_from_polarization/11_real_dome_and_lens.png"><img src="thumbs/all/poc_shape_from_polarization.jpg" alt="偏光で測る黒光沢とガラス" loading="lazy" width="200" height="200"><span>偏光で測る黒光沢とガラス</span></a><button type="button" class="vq" data-ask="poc_shape_from_polarization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 偏光で測る黒光沢とガラス">?</button></div>
<div class="vcell"><a id="a-poc-interreflection-fringe-error" href="../articles/assets/poc/poc_interreflection_fringe_error/02_direct_global.png"><img src="thumbs/all/poc_interreflection_fringe_error.jpg" alt="白い溝の相互反射と縞の誤差" loading="lazy" width="200" height="200"><span>白い溝の相互反射と縞の誤差</span></a><button type="button" class="vq" data-ask="poc_interreflection_fringe_error" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 白い溝の相互反射と縞の誤差">?</button></div>
<div class="vcell"><a id="a-poc-zernike-aberrations" href="../articles/assets/poc/poc_zernike_aberrations/06_through_focus.gif"><img src="thumbs/all/poc_zernike_aberrations.jpg" alt="ゼルニケ収差" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ゼルニケ収差</span></a><button type="button" class="vq" data-ask="poc_zernike_aberrations" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ゼルニケ収差">?</button></div>
<div class="vcell"><a id="a-poc-attention-identities" href="../articles/assets/poc/poc_attention_identities/01_attention_masks.png"><img src="thumbs/all/poc_attention_identities.jpg" alt="注意機構の恒等式" loading="lazy" width="200" height="200"><span>注意機構の恒等式</span></a><button type="button" class="vq" data-ask="poc_attention_identities" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 注意機構の恒等式">?</button></div>
<div class="vcell"><a id="a-poc-residue-crt" href="../articles/assets/poc/poc_residue_crt/03_residue_rotation_needle.gif"><img src="thumbs/all/poc_residue_crt.jpg" alt="剰余定理で位相" loading="lazy" width="200" height="200"><b>&#9654;</b><span>剰余定理で位相</span></a><button type="button" class="vq" data-ask="poc_residue_crt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 剰余定理で位相">?</button></div>
<div class="vcell"><a id="a-poc-sem-wafer-defect-edge-bias" href="../articles/assets/poc/poc_sem_wafer_defect_edge_bias/01_sem_se_bse_bias.png"><img src="thumbs/all/poc_sem_wafer_defect_edge_bias.jpg" alt="SEM の縁の太り" loading="lazy" width="200" height="200"><span>SEM の縁の太り</span></a><button type="button" class="vq" data-ask="poc_sem_wafer_defect_edge_bias" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: SEM の縁の太り">?</button></div>
<div class="vcell"><a id="a-poc-chromatic-confocal" href="../articles/assets/poc/poc_chromatic_confocal/04_spectrum_vs_height.gif"><img src="thumbs/all/poc_chromatic_confocal.jpg" alt="クロマティック共焦点(色で高さを読む)" loading="lazy" width="200" height="200"><b>&#9654;</b><span>クロマティック共焦点(色で高さを読む)</span></a><button type="button" class="vq" data-ask="poc_chromatic_confocal" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: クロマティック共焦点(色で高さを読む)">?</button></div>
<div class="vcell"><a id="a-poc-optics-drawings" href="../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><img src="thumbs/all/poc_optics_drawings.jpg" alt="光学系の図面(断面図・設置図・製作図)" loading="lazy" width="200" height="200"><span>光学系の図面(断面図・設置図・製作図)</span></a><button type="button" class="vq" data-ask="poc_optics_drawings" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光学系の図面(断面図・設置図・製作図)">?</button></div>
<div class="vcell"><a id="a-poc-pocket-interreflection" href="../articles/assets/poc/poc_pocket_interreflection/02_residuals.png"><img src="thumbs/all/poc_pocket_interreflection.jpg" alt="加工ポケットの相互反射を収束まで" loading="lazy" width="200" height="200"><span>加工ポケットの相互反射を収束まで</span></a><button type="button" class="vq" data-ask="poc_pocket_interreflection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 加工ポケットの相互反射を収束まで">?</button></div>
<div class="vcell"><a id="a-poc-noncoaxial-optics" href="../articles/assets/poc/poc_noncoaxial_optics/05_false_defect.png"><img src="thumbs/all/poc_noncoaxial_optics.jpg" alt="非共軸の光学系(半透鏡のゴースト・折り返し)" loading="lazy" width="200" height="200"><span>非共軸の光学系(半透鏡のゴースト・折り返し)</span></a><button type="button" class="vq" data-ask="poc_noncoaxial_optics" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 非共軸の光学系(半透鏡のゴースト・折り返し)">?</button></div>
<div class="vcell"><a id="a-poc-lockin-imaging" href="../articles/assets/poc/poc_lockin_imaging/01_ring_amp_phase.png"><img src="thumbs/all/poc_lockin_imaging.jpg" alt="画素ごとの直交復調(ロックイン)で法線・昼間化・熱波を読む" loading="lazy" width="200" height="200"><span>画素ごとの直交復調(ロックイン)で法線・昼間化・熱波を読む</span></a><button type="button" class="vq" data-ask="poc_lockin_imaging" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画素ごとの直交復調(ロックイン)で法線・昼間化・熱波を読む">?</button></div>
<div class="vcell"><a id="a-poc-spectrometer-illumination" href="../articles/assets/poc/poc_spectrometer_illumination/03_slit_image_smile.png"><img src="thumbs/all/poc_spectrometer_illumination.jpg" alt="分光器と照明系(帯域の幅と光源の模様)" loading="lazy" width="200" height="200"><span>分光器と照明系(帯域の幅と光源の模様)</span></a><button type="button" class="vq" data-ask="poc_spectrometer_illumination" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 分光器と照明系(帯域の幅と光源の模様)">?</button></div>
<div class="vcell"><a id="a-poc-simcal-telecentric" href="../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png"><img src="thumbs/all/poc_simcal_telecentric.jpg" alt="テレセンの実画像で撮像模型を較正" loading="lazy" width="200" height="200"><span>テレセンの実画像で撮像模型を較正</span></a><button type="button" class="vq" data-ask="poc_simcal_telecentric" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: テレセンの実画像で撮像模型を較正">?</button></div>
<div class="vcell"><a id="a-poc-robust-profile-filter" href="../articles/assets/poc/poc_robust_profile_filter/04_scratched_surface.png"><img src="thumbs/all/poc_robust_profile_filter.jpg" alt="深い傷が平均線を凹ませる量と、ロバスト化の破綻点" loading="lazy" width="200" height="200"><span>深い傷が平均線を凹ませる量と、ロバスト化の破綻点</span></a><button type="button" class="vq" data-ask="poc_robust_profile_filter" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 深い傷が平均線を凹ませる量と、ロバスト化の破綻点">?</button></div>
<div class="vcell"><a id="a-poc-sem-tem-same-particle" href="../articles/assets/poc/poc_sem_tem_same_particle/08_tem_focus_sweep.gif"><img src="thumbs/all/poc_sem_tem_same_particle.jpg" alt="同じ粒子を走査像と透過像で測る" loading="lazy" width="200" height="200"><b>&#9654;</b><span>同じ粒子を走査像と透過像で測る</span></a><button type="button" class="vq" data-ask="poc_sem_tem_same_particle" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ粒子を走査像と透過像で測る">?</button></div>
<div class="vcell"><a id="a-poc-real-sem-metal-layer" href="../articles/assets/poc/poc_real_sem_metal_layer/01_scene.png"><img src="thumbs/all/poc_real_sem_metal_layer.jpg" alt="実SEM金属配線の寸法計測" loading="lazy" width="200" height="200"><span>実SEM金属配線の寸法計測</span></a><button type="button" class="vq" data-ask="poc_real_sem_metal_layer" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実SEM金属配線の寸法計測">?</button></div>
<div class="vcell"><a id="a-poc-virtual-acceptance-3d" href="../articles/assets/poc/poc_virtual_acceptance_3d/01_acceptance_layout_and_noise.png"><img src="thumbs/all/poc_virtual_acceptance_3d.jpg" alt="買う前に受入試験をかける ―― 同じ iToF でも黒い球 1 つで不合格になる" loading="lazy" width="200" height="200"><span>買う前に受入試験をかける ―― 同じ iToF でも黒い球 1 つで不合格になる</span></a><button type="button" class="vq" data-ask="poc_virtual_acceptance_3d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 買う前に受入試験をかける ―― 同じ iToF でも黒い球 1 つで不合格になる">?</button></div>
<div class="vcell"><a id="a-poc-light-section-step-weld-floor" href="../articles/assets/poc/poc_light_section_step_weld_floor/01_height_map.png"><img src="thumbs/all/poc_light_section_step_weld_floor.jpg" alt="光切断の高さは µm で合うが、実機を決めるのはスペックルの床 20.7 µm" loading="lazy" width="200" height="200"><span>光切断の高さは µm で合うが、実機を決めるのはスペックルの床 20.7 µm</span></a><button type="button" class="vq" data-ask="poc_light_section_step_weld_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光切断の高さは µm で合うが、実機を決めるのはスペックルの床 20.7 µm">?</button></div>
<div class="vcell"><a id="a-poc-real-file-formats" href="../articles/assets/poc/poc_real_file_formats/01_stars_matched.png"><img src="thumbs/all/poc_real_file_formats.jpg" alt="実物の科学データファイルを読む" loading="lazy" width="200" height="200"><span>実物の科学データファイルを読む</span></a><button type="button" class="vq" data-ask="poc_real_file_formats" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実物の科学データファイルを読む">?</button></div>
<div class="vcell"><a id="a-poc-real-grain-skiz" href="../articles/assets/poc/poc_real_grain_skiz/01_grain_boundaries.png"><img src="thumbs/all/poc_real_grain_skiz.jpg" alt="金属組織の粒界を影響圏で引く" loading="lazy" width="200" height="200"><span>金属組織の粒界を影響圏で引く</span></a><button type="button" class="vq" data-ask="poc_real_grain_skiz" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 金属組織の粒界を影響圏で引く">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>3-D 形状</b> (18)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-battery-ct-degradation" href="../articles/assets/poc/poc_battery_ct_degradation/17_same_outline_ct.png"><img src="thumbs/all/poc_battery_ct_degradation.jpg" alt="電池の CT 劣化" loading="lazy" width="200" height="200"><span>電池の CT 劣化</span></a><button type="button" class="vq" data-ask="poc_battery_ct_degradation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 電池の CT 劣化">?</button></div>
<div class="vcell"><a id="a-poc-bev-sensor-fusion" href="../articles/assets/poc/poc_bev_sensor_fusion/01_scene_bev.png"><img src="thumbs/all/poc_bev_sensor_fusion.jpg" alt="鳥瞰図の融合" loading="lazy" width="200" height="200"><span>鳥瞰図の融合</span></a><button type="button" class="vq" data-ask="poc_bev_sensor_fusion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 鳥瞰図の融合">?</button></div>
<div class="vcell"><a id="a-poc-crop-phenotyping" href="../articles/assets/poc/poc_crop_phenotyping/01_capsule_calibration.png"><img src="thumbs/all/poc_crop_phenotyping.jpg" alt="作物の葉面積" loading="lazy" width="200" height="200"><span>作物の葉面積</span></a><button type="button" class="vq" data-ask="poc_crop_phenotyping" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 作物の葉面積">?</button></div>
<div class="vcell"><a id="a-poc-ct-void-morphology" href="../articles/assets/poc/poc_ct_void_morphology/13_section_sweep.mp4"><img src="thumbs/all/poc_ct_void_morphology.jpg" alt="接合層のボイド" loading="lazy" width="200" height="200"><b>&#9654;</b><span>接合層のボイド</span></a><button type="button" class="vq" data-ask="poc_ct_void_morphology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 接合層のボイド">?</button></div>
<div class="vcell"><a id="a-poc-dfm-thickness-overhang" href="../articles/assets/poc/poc_dfm_thickness_overhang/01_scene.png"><img src="thumbs/all/poc_dfm_thickness_overhang.jpg" alt="造形しやすさ" loading="lazy" width="200" height="200"><span>造形しやすさ</span></a><button type="button" class="vq" data-ask="poc_dfm_thickness_overhang" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 造形しやすさ">?</button></div>
<div class="vcell"><a id="a-poc-livestock-body-volume" href="../articles/assets/poc/poc_livestock_body_volume/14_hull_orbit.mp4"><img src="thumbs/all/poc_livestock_body_volume.jpg" alt="家畜の体重" loading="lazy" width="200" height="200"><b>&#9654;</b><span>家畜の体重</span></a><button type="button" class="vq" data-ask="poc_livestock_body_volume" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 家畜の体重">?</button></div>
<div class="vcell"><a id="a-poc-mesh-quality-repair" href="../articles/assets/poc/poc_mesh_quality_repair/14_decimate_orbit.mp4"><img src="thumbs/all/poc_mesh_quality_repair.jpg" alt="メッシュ修復" loading="lazy" width="200" height="200"><b>&#9654;</b><span>メッシュ修復</span></a><button type="button" class="vq" data-ask="poc_mesh_quality_repair" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: メッシュ修復">?</button></div>
<div class="vcell"><a id="a-poc-pallet-load-utilization" href="../articles/assets/poc/poc_pallet_load_utilization/01_scene.png"><img src="thumbs/all/poc_pallet_load_utilization.jpg" alt="パレット積載率" loading="lazy" width="200" height="200"><span>パレット積載率</span></a><button type="button" class="vq" data-ask="poc_pallet_load_utilization" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パレット積載率">?</button></div>
<div class="vcell"><a id="a-poc-pipe-wall-loss" href="../articles/assets/poc/poc_pipe_wall_loss/01_scene_pipe.png"><img src="thumbs/all/poc_pipe_wall_loss.jpg" alt="配管の減肉" loading="lazy" width="200" height="200"><span>配管の減肉</span></a><button type="button" class="vq" data-ask="poc_pipe_wall_loss" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 配管の減肉">?</button></div>
<div class="vcell"><a id="a-poc-print-warpage-risk" href="../articles/assets/poc/poc_print_warpage_risk/01_scene.png"><img src="thumbs/all/poc_print_warpage_risk.jpg" alt="積層の反り" loading="lazy" width="200" height="200"><span>積層の反り</span></a><button type="button" class="vq" data-ask="poc_print_warpage_risk" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 積層の反り">?</button></div>
<div class="vcell"><a id="a-poc-safety-clearance" href="../articles/assets/poc/poc_safety_clearance/01_conditions.png"><img src="thumbs/all/poc_safety_clearance.jpg" alt="人と機械の距離" loading="lazy" width="200" height="200"><span>人と機械の距離</span></a><button type="button" class="vq" data-ask="poc_safety_clearance" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 人と機械の距離">?</button></div>
<div class="vcell"><a id="a-poc-scan-to-bim-asbuilt" href="../articles/assets/poc/poc_scan_to_bim_asbuilt/01_scene_plan_section.png"><img src="thumbs/all/poc_scan_to_bim_asbuilt.jpg" alt="設計と実物の差" loading="lazy" width="200" height="200"><span>設計と実物の差</span></a><button type="button" class="vq" data-ask="poc_scan_to_bim_asbuilt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 設計と実物の差">?</button></div>
<div class="vcell"><a id="a-poc-structure-4d-deterioration" href="../articles/assets/poc/poc_structure_4d_deterioration/12_years_video.mp4"><img src="thumbs/all/poc_structure_4d_deterioration.jpg" alt="構造物の経年" loading="lazy" width="200" height="200"><b>&#9654;</b><span>構造物の経年</span></a><button type="button" class="vq" data-ask="poc_structure_4d_deterioration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 構造物の経年">?</button></div>
<div class="vcell"><a id="a-poc-symmetry-restoration" href="../articles/assets/poc/poc_symmetry_restoration/01_scene.png"><img src="thumbs/all/poc_symmetry_restoration.jpg" alt="対称性で補う" loading="lazy" width="200" height="200"><span>対称性で補う</span></a><button type="button" class="vq" data-ask="poc_symmetry_restoration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 対称性で補う">?</button></div>
<div class="vcell"><a id="a-poc-endless-zoom-and-turning-solids" href="../articles/assets/poc/poc_endless_zoom_and_turning_solids/03_zoom_loop.gif"><img src="thumbs/all/poc_endless_zoom_and_turning_solids.jpg" alt="無限ズーム" loading="lazy" width="200" height="200"><b>&#9654;</b><span>無限ズーム</span></a><button type="button" class="vq" data-ask="poc_endless_zoom_and_turning_solids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 無限ズーム">?</button></div>
<div class="vcell"><a id="a-poc-four-dimensions-by-three-d-tools" href="../articles/assets/poc/poc_four_dimensions_by_three_d_tools/03_hopf_turn.gif"><img src="thumbs/all/poc_four_dimensions_by_three_d_tools.jpg" alt="4 次元を 3-D で" loading="lazy" width="200" height="200"><b>&#9654;</b><span>4 次元を 3-D で</span></a><button type="button" class="vq" data-ask="poc_four_dimensions_by_three_d_tools" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4 次元を 3-D で">?</button></div>
<div class="vcell"><a id="a-poc-plateau-venue-lod2" href="../articles/assets/poc/poc_plateau_venue_lod2/01_venue_itokawa_top.png"><img src="thumbs/all/poc_plateau_venue_lod2.jpg" alt="会場の建物と小惑星イトカワを同じ物差しで ―― PLATEAU の CityGML LOD2 をメッシュに" loading="lazy" width="200" height="200"><span>会場の建物と小惑星イトカワを同じ物差しで ―― PLATEAU の CityGML LOD2 をメッシュに</span></a><button type="button" class="vq" data-ask="poc_plateau_venue_lod2" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 会場の建物と小惑星イトカワを同じ物差しで ―― PLATEAU の CityGML LOD2 をメッシュに">?</button></div>
<div class="vcell"><a id="a-poc-bga-ball-type-roundtrip" href="../articles/assets/poc/poc_bga_ball_type_roundtrip/01_bga_types.png"><img src="thumbs/all/poc_bga_ball_type_roundtrip.jpg" alt="画像から点群・体積・メッシュ・グラフへ渡しても、ボールの数は 3 つの型で同じ 71 個" loading="lazy" width="200" height="200"><span>画像から点群・体積・メッシュ・グラフへ渡しても、ボールの数は 3 つの型で同じ 71 個</span></a><button type="button" class="vq" data-ask="poc_bga_ball_type_roundtrip" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画像から点群・体積・メッシュ・グラフへ渡しても、ボールの数は 3 つの型で同じ 71 個">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>幾何・校正</b> (26)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-simcal-thin-film" href="../articles/assets/poc/poc_simcal_thin_film/08_real_determined_vs_combinations.png"><img src="thumbs/all/poc_simcal_thin_film.jpg" alt="実画像で薄膜の模型を較正(決まる係数と決まらない組み合わせ)" loading="lazy" width="200" height="200"><span>実画像で薄膜の模型を較正(決まる係数と決まらない組み合わせ)</span></a><button type="button" class="vq" data-ask="poc_simcal_thin_film" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実画像で薄膜の模型を較正(決まる係数と決まらない組み合わせ)">?</button></div>
<div class="vcell"><a id="a-poc-camera-calibration" href="../articles/assets/poc/poc_camera_calibration/06_real_board.png"><img src="thumbs/all/poc_camera_calibration.jpg" alt="再投影誤差が小さくても焦点距離は狂う" loading="lazy" width="200" height="200"><span>再投影誤差が小さくても焦点距離は狂う</span></a><button type="button" class="vq" data-ask="poc_camera_calibration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 再投影誤差が小さくても焦点距離は狂う">?</button></div>
<div class="vcell"><a id="a-poc-panorama-drift" href="../articles/assets/poc/poc_panorama_drift/05_chain_drift_video.mp4"><img src="thumbs/all/poc_panorama_drift.jpg" alt="パノラマのずれ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>パノラマのずれ</span></a><button type="button" class="vq" data-ask="poc_panorama_drift" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パノラマのずれ">?</button></div>
<div class="vcell"><a id="a-poc-real-stereo-depth" href="../articles/assets/poc/poc_real_stereo_depth/01_scene.png"><img src="thumbs/all/poc_real_stereo_depth.jpg" alt="実写のステレオ" loading="lazy" width="200" height="200"><span>実写のステレオ</span></a><button type="button" class="vq" data-ask="poc_real_stereo_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のステレオ">?</button></div>
<div class="vcell"><a id="a-poc-rotation-invariance-audit" href="../articles/assets/poc/poc_rotation_invariance_audit/02_rotating_coin.gif"><img src="thumbs/all/poc_rotation_invariance_audit.jpg" alt="回転不変の監査" loading="lazy" width="200" height="200"><b>&#9654;</b><span>回転不変の監査</span></a><button type="button" class="vq" data-ask="poc_rotation_invariance_audit" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 回転不変の監査">?</button></div>
<div class="vcell"><a id="a-poc-carla-bridge" href="../articles/assets/poc/poc_carla_bridge/01_carla_two_worlds.png"><img src="thumbs/all/poc_carla_bridge.jpg" alt="2 つの世界で撮る" loading="lazy" width="200" height="200"><span>2 つの世界で撮る</span></a><button type="button" class="vq" data-ask="poc_carla_bridge" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2 つの世界で撮る">?</button></div>
<div class="vcell"><a id="a-poc-driving-town" href="../articles/assets/poc/poc_driving_town/04_town_drive_through.gif"><img src="thumbs/all/poc_driving_town.jpg" alt="町を組む" loading="lazy" width="200" height="200"><b>&#9654;</b><span>町を組む</span></a><button type="button" class="vq" data-ask="poc_driving_town" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 町を組む">?</button></div>
<div class="vcell"><a id="a-poc-driving-japan-town" href="../articles/assets/poc/poc_driving_japan_town/03_japan_town_drive.gif"><img src="thumbs/all/poc_driving_japan_town.jpg" alt="実在の日本の町" loading="lazy" width="200" height="200"><b>&#9654;</b><span>実在の日本の町</span></a><button type="button" class="vq" data-ask="poc_driving_japan_town" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実在の日本の町">?</button></div>
<div class="vcell"><a id="a-poc-driving-commonroad" href="../articles/assets/poc/poc_driving_commonroad/01_commonroad_scene.png"><img src="thumbs/all/poc_driving_commonroad.jpg" alt="CommonRoad で採点" loading="lazy" width="200" height="200"><span>CommonRoad で採点</span></a><button type="button" class="vq" data-ask="poc_driving_commonroad" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: CommonRoad で採点">?</button></div>
<div class="vcell"><a id="a-poc-pegsim-insertion" href="../articles/assets/poc/poc_pegsim_insertion/04_pegsim_insert_corrected.gif"><img src="thumbs/all/poc_pegsim_insertion.jpg" alt="ペグ挿入" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ペグ挿入</span></a><button type="button" class="vq" data-ask="poc_pegsim_insertion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ペグ挿入">?</button></div>
<div class="vcell"><a id="a-poc-air-hockey-intercept" href="../articles/assets/poc/poc_air_hockey_intercept/02_airhockey_prediction_cone_narrows.gif"><img src="thumbs/all/poc_air_hockey_intercept.jpg" alt="エアホッケー" loading="lazy" width="200" height="200"><b>&#9654;</b><span>エアホッケー</span></a><button type="button" class="vq" data-ask="poc_air_hockey_intercept" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: エアホッケー">?</button></div>
<div class="vcell"><a id="a-poc-peg-failure-recovery" href="../articles/assets/poc/poc_peg_failure_recovery/05_pegfail_wrist_camera_wedging_detect_recover.gif"><img src="thumbs/all/poc_peg_failure_recovery.jpg" alt="挿入失敗の回復" loading="lazy" width="200" height="200"><b>&#9654;</b><span>挿入失敗の回復</span></a><button type="button" class="vq" data-ask="poc_peg_failure_recovery" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 挿入失敗の回復">?</button></div>
<div class="vcell"><a id="a-poc-tacscalib-sphere-lut" href="../articles/assets/poc/poc_tacscalib_sphere_lut/02_tacscalib_synthetic_relight.gif"><img src="thumbs/all/poc_tacscalib_sphere_lut.jpg" alt="触覚センサ較正" loading="lazy" width="200" height="200"><b>&#9654;</b><span>触覚センサ較正</span></a><button type="button" class="vq" data-ask="poc_tacscalib_sphere_lut" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 触覚センサ較正">?</button></div>
<div class="vcell"><a id="a-poc-peg-insertion-tactile" href="../articles/assets/poc/poc_peg_insertion_tactile/03_pegtactile_whitney_insertion_through_membranes.gif"><img src="thumbs/all/poc_peg_insertion_tactile.jpg" alt="指の膜でペグ挿入" loading="lazy" width="200" height="200"><b>&#9654;</b><span>指の膜でペグ挿入</span></a><button type="button" class="vq" data-ask="poc_peg_insertion_tactile" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 指の膜でペグ挿入">?</button></div>
<div class="vcell"><a id="a-poc-peg-symmetry-search" href="../articles/assets/poc/poc_peg_symmetry_search/01_pegsym_rotating_shapes_read_mod_2pi_over_n.gif"><img src="thumbs/all/poc_peg_symmetry_search.jpg" alt="ペグの対称性" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ペグの対称性</span></a><button type="button" class="vq" data-ask="poc_peg_symmetry_search" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ペグの対称性">?</button></div>
<div class="vcell"><a id="a-poc-reproducible-icp" href="../articles/assets/poc/poc_reproducible_icp/01_error_staircase_ozaki1.png"><img src="thumbs/all/poc_reproducible_icp.jpg" alt="ビット再現 ICP" loading="lazy" width="200" height="200"><span>ビット再現 ICP</span></a><button type="button" class="vq" data-ask="poc_reproducible_icp" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ビット再現 ICP">?</button></div>
<div class="vcell"><a id="a-poc-public-camera-heading" href="../articles/assets/poc/poc_public_camera_heading/02_yaw_sweep.gif"><img src="thumbs/all/poc_public_camera_heading.jpg" alt="公共カメラの向き" loading="lazy" width="200" height="200"><b>&#9654;</b><span>公共カメラの向き</span></a><button type="button" class="vq" data-ask="poc_public_camera_heading" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公共カメラの向き">?</button></div>
<div class="vcell"><a id="a-poc-public-camera-heading-real" href="../articles/assets/poc/poc_public_camera_heading_real/02_sunset_follow.gif"><img src="thumbs/all/poc_public_camera_heading_real.jpg" alt="カメラの向き(実写)" loading="lazy" width="200" height="200"><b>&#9654;</b><span>カメラの向き(実写)</span></a><button type="button" class="vq" data-ask="poc_public_camera_heading_real" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラの向き(実写)">?</button></div>
<div class="vcell"><a id="a-poc-real-tless-6dof" href="../articles/assets/poc/poc_real_tless_6dof/01_pose_overlay.png"><img src="thumbs/all/poc_real_tless_6dof.jpg" alt="実深度点群で既知部品の6自由度姿勢を推定する" loading="lazy" width="200" height="200"><span>実深度点群で既知部品の6自由度姿勢を推定する</span></a><button type="button" class="vq" data-ask="poc_real_tless_6dof" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実深度点群で既知部品の6自由度姿勢を推定する">?</button></div>
<div class="vcell"><a id="a-poc-calibration-truth-map" href="../articles/assets/poc/poc_calibration_truth_map/01_calibration_maps.png"><img src="thumbs/all/poc_calibration_truth_map.jpg" alt="真値つきのカメラ校正 ―― 再投影 0.044 px でも隅では 0.568 px 誤る" loading="lazy" width="200" height="200"><span>真値つきのカメラ校正 ―― 再投影 0.044 px でも隅では 0.568 px 誤る</span></a><button type="button" class="vq" data-ask="poc_calibration_truth_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 真値つきのカメラ校正 ―― 再投影 0.044 px でも隅では 0.568 px 誤る">?</button></div>
<div class="vcell"><a id="a-poc-caltab-chain-truth" href="../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png"><img src="thumbs/all/poc_caltab_chain_truth.jpg" alt="円マークの校正板を端から端まで ―― 雑音 0 でも fx は 0.45 % 外れ、その床は 2 値の重心が決める" loading="lazy" width="200" height="200"><span>円マークの校正板を端から端まで ―― 雑音 0 でも fx は 0.45 % 外れ、その床は 2 値の重心が決める</span></a><button type="button" class="vq" data-ask="poc_caltab_chain_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 円マークの校正板を端から端まで ―― 雑音 0 でも fx は 0.45 % 外れ、その床は 2 値の重心が決める">?</button></div>
<div class="vcell"><a id="a-poc-part-locate-features" href="../articles/assets/poc/poc_part_locate_features/01_part_locate_sift.png"><img src="thumbs/all/poc_part_locate_features.jpg" alt="37 度回した部品を SIFT は 0.367 px で見つけ、既存の Harris は 158 px 外す" loading="lazy" width="200" height="200"><span>37 度回した部品を SIFT は 0.367 px で見つけ、既存の Harris は 158 px 外す</span></a><button type="button" class="vq" data-ask="poc_part_locate_features" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 37 度回した部品を SIFT は 0.367 px で見つけ、既存の Harris は 158 px 外す">?</button></div>
<div class="vcell"><a id="a-poc-multimodal-mi-registration" href="../articles/assets/poc/poc_multimodal_mi_registration/01_multimodal_mi_pair.png"><img src="thumbs/all/poc_multimodal_mi_registration.jpg" alt="相関 −0.74 の可視と赤外の基板像を、相互情報量は 0.170 px で合わせる" loading="lazy" width="200" height="200"><span>相関 −0.74 の可視と赤外の基板像を、相互情報量は 0.170 px で合わせる</span></a><button type="button" class="vq" data-ask="poc_multimodal_mi_registration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 相関 −0.74 の可視と赤外の基板像を、相互情報量は 0.170 px で合わせる">?</button></div>
<div class="vcell"><a id="a-poc-sheet-deformation-ffd" href="../articles/assets/poc/poc_sheet_deformation_ffd/01_sheet_ffd_error_maps.png"><img src="thumbs/all/poc_sheet_deformation_ffd.jpg" alt="シートの変形を FFD は 0.025 px で追うが、バーコードと余白では場が決まらない" loading="lazy" width="200" height="200"><span>シートの変形を FFD は 0.025 px で追うが、バーコードと余白では場が決まらない</span></a><button type="button" class="vq" data-ask="poc_sheet_deformation_ffd" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: シートの変形を FFD は 0.025 px で追うが、バーコードと余白では場が決まらない">?</button></div>
<div class="vcell"><a id="a-poc-real-chessboard-undistort" href="../articles/assets/poc/poc_real_chessboard_undistort/01_board.png"><img src="thumbs/all/poc_real_chessboard_undistort.jpg" alt="実写の校正板で歪みを直し正面図へ" loading="lazy" width="200" height="200"><span>実写の校正板で歪みを直し正面図へ</span></a><button type="button" class="vq" data-ask="poc_real_chessboard_undistort" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の校正板で歪みを直し正面図へ">?</button></div>
<div class="vcell"><a id="a-poc-cloth-towel-corners-synth" href="../articles/assets/poc/poc_cloth_towel_corners_synth/01_towel_overlays.png"><img src="thumbs/all/poc_cloth_towel_corners_synth.jpg" alt="置かれたタオルの角・辺・折り線を古典の画像処理で見つける(合成)―― 単純な長方形の当てはめが最良で、一般の多角形が並ぶのは色度版だけ、台の色が近い所としわ 3 mm 以上で崩れる" loading="lazy" width="200" height="200"><span>置かれたタオルの角・辺・折り線を古典の画像処理で見つける(合成)―― 単純な長方形の当てはめが最良で、一般の多角形が並ぶのは色度版だけ、台の色が近い所としわ 3 mm 以上で崩れる</span></a><button type="button" class="vq" data-ask="poc_cloth_towel_corners_synth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 置かれたタオルの角・辺・折り線を古典の画像処理で見つける(合成)―― 単純な長方形の当てはめが最良で、一般の多角形が並ぶのは色度版だけ、台の色が近い所としわ 3 mm 以上で崩れる">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>撮像品質・復元</b> (24)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-zebra-stripes-fly-eye" href="../articles/assets/poc/poc_zebra_stripes_fly_eye/02_reversal_ring.gif"><img src="thumbs/all/poc_zebra_stripes_fly_eye.jpg" alt="縞に近づくハエの眼" loading="lazy" width="200" height="200"><b>&#9654;</b><span>縞に近づくハエの眼</span></a><button type="button" class="vq" data-ask="poc_zebra_stripes_fly_eye" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 縞に近づくハエの眼">?</button></div>
<div class="vcell"><a id="a-poc-camera-shake-deblur" href="../articles/assets/poc/poc_camera_shake_deblur/05_kernel_angle_sweep.mp4"><img src="thumbs/all/poc_camera_shake_deblur.jpg" alt="手ブレ補正" loading="lazy" width="200" height="200"><b>&#9654;</b><span>手ブレ補正</span></a><button type="button" class="vq" data-ask="poc_camera_shake_deblur" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 手ブレ補正">?</button></div>
<div class="vcell"><a id="a-poc-colormap-readability" href="../articles/assets/poc/poc_colormap_readability/01_gain_profile.png"><img src="thumbs/all/poc_colormap_readability.jpg" alt="疑似カラーの読み" loading="lazy" width="200" height="200"><span>疑似カラーの読み</span></a><button type="button" class="vq" data-ask="poc_colormap_readability" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 疑似カラーの読み">?</button></div>
<div class="vcell"><a id="a-poc-compound-eye" href="../articles/assets/poc/poc_compound_eye/01_compound_eye_scaling.png"><img src="thumbs/all/poc_compound_eye.jpg" alt="ハエの複眼" loading="lazy" width="200" height="200"><span>ハエの複眼</span></a><button type="button" class="vq" data-ask="poc_compound_eye" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの複眼">?</button></div>
<div class="vcell"><a id="a-poc-ct-fidelity" href="../articles/assets/poc/poc_ct_fidelity/01_recon_sweep.png"><img src="thumbs/all/poc_ct_fidelity.jpg" alt="CT 再構成の限界" loading="lazy" width="200" height="200"><span>CT 再構成の限界</span></a><button type="button" class="vq" data-ask="poc_ct_fidelity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: CT 再構成の限界">?</button></div>
<div class="vcell"><a id="a-poc-dehazing" href="../articles/assets/poc/poc_dehazing/05_haze_sweep.mp4"><img src="thumbs/all/poc_dehazing.jpg" alt="霞を剥がす" loading="lazy" width="200" height="200"><b>&#9654;</b><span>霞を剥がす</span></a><button type="button" class="vq" data-ask="poc_dehazing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 霞を剥がす">?</button></div>
<div class="vcell"><a id="a-poc-dtof-ranging" href="../articles/assets/poc/poc_dtof_ranging/01_light_front.mp4"><img src="thumbs/all/poc_dtof_ranging.jpg" alt="光子で測距" loading="lazy" width="200" height="200"><b>&#9654;</b><span>光子で測距</span></a><button type="button" class="vq" data-ask="poc_dtof_ranging" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光子で測距">?</button></div>
<div class="vcell"><a id="a-poc-focus-stacking" href="../articles/assets/poc/poc_focus_stacking/05_focus_sweep.mp4"><img src="thumbs/all/poc_focus_stacking.jpg" alt="焦点合成" loading="lazy" width="200" height="200"><b>&#9654;</b><span>焦点合成</span></a><button type="button" class="vq" data-ask="poc_focus_stacking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 焦点合成">?</button></div>
<div class="vcell"><a id="a-poc-lightfield-depth" href="../articles/assets/poc/poc_lightfield_depth/01_scene_and_depth.png"><img src="thumbs/all/poc_lightfield_depth.jpg" alt="光場から深度" loading="lazy" width="200" height="200"><span>光場から深度</span></a><button type="button" class="vq" data-ask="poc_lightfield_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光場から深度">?</button></div>
<div class="vcell"><a id="a-poc-real-deblur-honesty" href="../articles/assets/poc/poc_real_deblur_honesty/01_restore.png"><img src="thumbs/all/poc_real_deblur_honesty.jpg" alt="実写のブレ補正" loading="lazy" width="200" height="200"><span>実写のブレ補正</span></a><button type="button" class="vq" data-ask="poc_real_deblur_honesty" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のブレ補正">?</button></div>
<div class="vcell"><a id="a-poc-superresolution-limits" href="../articles/assets/poc/poc_superresolution_limits/05_growth.mp4"><img src="thumbs/all/poc_superresolution_limits.jpg" alt="超解像の限界" loading="lazy" width="200" height="200"><b>&#9654;</b><span>超解像の限界</span></a><button type="button" class="vq" data-ask="poc_superresolution_limits" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 超解像の限界">?</button></div>
<div class="vcell"><a id="a-poc-iqa-tid2013" href="../articles/assets/poc/poc_iqa_tid2013/01_tid2013_mos_vs_psnr.png"><img src="thumbs/all/poc_iqa_tid2013.jpg" alt="画質指標と TID2013" loading="lazy" width="200" height="200"><span>画質指標と TID2013</span></a><button type="button" class="vq" data-ask="poc_iqa_tid2013" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画質指標と TID2013">?</button></div>
<div class="vcell"><a id="a-poc-iqa-fsim-gmsd-vif" href="../articles/assets/poc/poc_iqa_fsim_gmsd_vif/01_iqa_tid2013_mos_vs_fsim.png"><img src="thumbs/all/poc_iqa_fsim_gmsd_vif.jpg" alt="知覚指標の一致" loading="lazy" width="200" height="200"><span>知覚指標の一致</span></a><button type="button" class="vq" data-ask="poc_iqa_fsim_gmsd_vif" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 知覚指標の一致">?</button></div>
<div class="vcell"><a id="a-poc-vanishing-detail-and-morphing-area" href="../articles/assets/poc/poc_vanishing_detail_and_morphing_area/06_morph_loop.gif"><img src="thumbs/all/poc_vanishing_detail_and_morphing_area.jpg" alt="消える細部と面積" loading="lazy" width="200" height="200"><b>&#9654;</b><span>消える細部と面積</span></a><button type="button" class="vq" data-ask="poc_vanishing_detail_and_morphing_area" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 消える細部と面積">?</button></div>
<div class="vcell"><a id="a-poc-segmentation-gauntlet" href="../articles/assets/poc/poc_segmentation_gauntlet/08_gauntlet_blobs.gif"><img src="thumbs/all/poc_segmentation_gauntlet.jpg" alt="分割の関門" loading="lazy" width="200" height="200"><b>&#9654;</b><span>分割の関門</span></a><button type="button" class="vq" data-ask="poc_segmentation_gauntlet" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 分割の関門">?</button></div>
<div class="vcell"><a id="a-poc-active-contours" href="../articles/assets/poc/poc_active_contours/06_u_shape_snakes.mp4"><img src="thumbs/all/poc_active_contours.jpg" alt="動的輪郭" loading="lazy" width="200" height="200"><b>&#9654;</b><span>動的輪郭</span></a><button type="button" class="vq" data-ask="poc_active_contours" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動的輪郭">?</button></div>
<div class="vcell"><a id="a-poc-graph-hierarchy-segmentation" href="../articles/assets/poc/poc_graph_hierarchy_segmentation/08_watershed_theta_sweep.mp4"><img src="thumbs/all/poc_graph_hierarchy_segmentation.jpg" alt="グラフ分割" loading="lazy" width="200" height="200"><b>&#9654;</b><span>グラフ分割</span></a><button type="button" class="vq" data-ask="poc_graph_hierarchy_segmentation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: グラフ分割">?</button></div>
<div class="vcell"><a id="a-poc-pixel-shift" href="../articles/assets/poc/poc_pixel_shift/12_four_shot_capture.gif"><img src="thumbs/all/poc_pixel_shift.jpg" alt="ピクセルシフト(偽色と折り返し)" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ピクセルシフト(偽色と折り返し)</span></a><button type="button" class="vq" data-ask="poc_pixel_shift" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ピクセルシフト(偽色と折り返し)">?</button></div>
<div class="vcell"><a id="a-poc-water-transparent-media" href="../articles/assets/poc/poc_water_transparent_media/04_pool_views.png"><img src="thumbs/all/poc_water_transparent_media.jpg" alt="水と透明媒質: 海の波・プールの屈折・水中の色・瓶の焦線" loading="lazy" width="200" height="200"><span>水と透明媒質: 海の波・プールの屈折・水中の色・瓶の焦線</span></a><button type="button" class="vq" data-ask="poc_water_transparent_media" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 水と透明媒質: 海の波・プールの屈折・水中の色・瓶の焦線">?</button></div>
<div class="vcell"><a id="a-poc-photograph-through-prescription" href="../articles/assets/poc/poc_photograph_through_prescription/01_chart_good_vs_detuned.png"><img src="thumbs/all/poc_photograph_through_prescription.jpg" alt="処方どおりのレンズ越しに 3 次元の場面を撮る: 被写界深度・猫の目のボケ・隅の光量・色収差・ゴースト" loading="lazy" width="200" height="200"><span>処方どおりのレンズ越しに 3 次元の場面を撮る: 被写界深度・猫の目のボケ・隅の光量・色収差・ゴースト</span></a><button type="button" class="vq" data-ask="poc_photograph_through_prescription" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 処方どおりのレンズ越しに 3 次元の場面を撮る: 被写界深度・猫の目のボケ・隅の光量・色収差・ゴースト">?</button></div>
<div class="vcell"><a id="a-poc-water-inspection-images" href="../articles/assets/poc/poc_water_inspection_images/04_bottles.png"><img src="thumbs/all/poc_water_inspection_images.jpg" alt="水が検査画像にどう写るか: プールの底のコースティクス・瓶の側面像・濡れた板・船体の水中画像" loading="lazy" width="200" height="200"><span>水が検査画像にどう写るか: プールの底のコースティクス・瓶の側面像・濡れた板・船体の水中画像</span></a><button type="button" class="vq" data-ask="poc_water_inspection_images" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 水が検査画像にどう写るか: プールの底のコースティクス・瓶の側面像・濡れた板・船体の水中画像">?</button></div>
<div class="vcell"><a id="a-poc-simcal-pixel-shift" href="../articles/assets/poc/poc_simcal_pixel_shift/02_undetermined_map_star.png"><img src="thumbs/all/poc_simcal_pixel_shift.jpg" alt="ピクセルシフトのずれと開口の較正(決まらない地図)" loading="lazy" width="200" height="200"><span>ピクセルシフトのずれと開口の較正(決まらない地図)</span></a><button type="button" class="vq" data-ask="poc_simcal_pixel_shift" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ピクセルシフトのずれと開口の較正(決まらない地図)">?</button></div>
<div class="vcell"><a id="a-poc-plenoptic-camera" href="../articles/assets/poc/poc_plenoptic_camera/03_raw_microimages.png"><img src="thumbs/all/poc_plenoptic_camera.jpg" alt="処方から撮るプレノプティックカメラ: 生のマイクロ像から撮影後の再合焦と距離へ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>処方から撮るプレノプティックカメラ: 生のマイクロ像から撮影後の再合焦と距離へ</span></a><button type="button" class="vq" data-ask="poc_plenoptic_camera" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 処方から撮るプレノプティックカメラ: 生のマイクロ像から撮影後の再合焦と距離へ">?</button></div>
<div class="vcell"><a id="a-poc-tof-camera" href="../articles/assets/poc/poc_tof_camera/01_scene_viewer.png"><img src="thumbs/all/poc_tof_camera.jpg" alt="同じ3次元場面の間接ToFと直接ToF: 多経路・混合画素・pile-up・体積誤差" loading="lazy" width="200" height="200"><span>同じ3次元場面の間接ToFと直接ToF: 多経路・混合画素・pile-up・体積誤差</span></a><button type="button" class="vq" data-ask="poc_tof_camera" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ3次元場面の間接ToFと直接ToF: 多経路・混合画素・pile-up・体積誤差">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>色・分離</b> (14)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-fiber-light-guide" href="../articles/assets/poc/poc_fiber_light_guide/03_lp_b_v_diagram.png"><img src="thumbs/all/poc_fiber_light_guide.jpg" alt="光ファイバとライトガイド(モード・分散・モード径)" loading="lazy" width="200" height="200"><span>光ファイバとライトガイド(モード・分散・モード径)</span></a><button type="button" class="vq" data-ask="poc_fiber_light_guide" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光ファイバとライトガイド(モード・分散・モード径)">?</button></div>
<div class="vcell"><a id="a-poc-nir-silicon-transmission" href="../articles/assets/poc/poc_nir_silicon_transmission/07_die_through_wafer.png"><img src="thumbs/all/poc_nir_silicon_transmission.jpg" alt="Si ウェハ越しの近赤外透過(LED の波長を選ぶ)" loading="lazy" width="200" height="200"><span>Si ウェハ越しの近赤外透過(LED の波長を選ぶ)</span></a><button type="button" class="vq" data-ask="poc_nir_silicon_transmission" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: Si ウェハ越しの近赤外透過(LED の波長を選ぶ)">?</button></div>
<div class="vcell"><a id="a-poc-material-optical-library" href="../articles/assets/poc/poc_material_optical_library/07_silicon_window_thickness.gif"><img src="thumbs/all/poc_material_optical_library.jpg" alt="材料の光学物性ライブラリ(86 種が同じ表から)" loading="lazy" width="200" height="200"><b>&#9654;</b><span>材料の光学物性ライブラリ(86 種が同じ表から)</span></a><button type="button" class="vq" data-ask="poc_material_optical_library" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 材料の光学物性ライブラリ(86 種が同じ表から)">?</button></div>
<div class="vcell"><a id="a-poc-pigment-unmixing" href="../articles/assets/poc/poc_pigment_unmixing/01_per_field_auc.png"><img src="thumbs/all/poc_pigment_unmixing.jpg" alt="顔料の層を分離" loading="lazy" width="200" height="200"><span>顔料の層を分離</span></a><button type="button" class="vq" data-ask="poc_pigment_unmixing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 顔料の層を分離">?</button></div>
<div class="vcell"><a id="a-poc-real-stain-unmix" href="../articles/assets/poc/poc_real_stain_unmix/01_separation.png"><img src="thumbs/all/poc_real_stain_unmix.jpg" alt="実写の染色分離" loading="lazy" width="200" height="200"><span>実写の染色分離</span></a><button type="button" class="vq" data-ask="poc_real_stain_unmix" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の染色分離">?</button></div>
<div class="vcell"><a id="a-poc-white-balance" href="../articles/assets/poc/poc_white_balance/01_casts.png"><img src="thumbs/all/poc_white_balance.jpg" alt="ホワイトバランス" loading="lazy" width="200" height="200"><span>ホワイトバランス</span></a><button type="button" class="vq" data-ask="poc_white_balance" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ホワイトバランス">?</button></div>
<div class="vcell"><a id="a-poc-lens-file-roundtrip" href="../articles/assets/poc/poc_lens_file_roundtrip/02_spot_diagram.png"><img src="thumbs/all/poc_lens_file_roundtrip.jpg" alt="光学設計ファイル(.zmx)の読み書き(別の 2 実装と照合)" loading="lazy" width="200" height="200"><span>光学設計ファイル(.zmx)の読み書き(別の 2 実装と照合)</span></a><button type="button" class="vq" data-ask="poc_lens_file_roundtrip" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 光学設計ファイル(.zmx)の読み書き(別の 2 実装と照合)">?</button></div>
<div class="vcell"><a id="a-poc-zoom-configurations" href="../articles/assets/poc/poc_zoom_configurations/01_zoom_configurations.png"><img src="thumbs/all/poc_zoom_configurations.jpg" alt="ズームレンズ(多構成)を 1 つの処方の差分で持つ" loading="lazy" width="200" height="200"><span>ズームレンズ(多構成)を 1 つの処方の差分で持つ</span></a><button type="button" class="vq" data-ask="poc_zoom_configurations" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ズームレンズ(多構成)を 1 つの処方の差分で持つ">?</button></div>
<div class="vcell"><a id="a-poc-lens-global-search" href="../articles/assets/poc/poc_lens_global_search/01_lens_global_search.png"><img src="thumbs/all/poc_lens_global_search.jpg" alt="硝材の置き換えと大域探索(多始点の局所最適化)" loading="lazy" width="200" height="200"><span>硝材の置き換えと大域探索(多始点の局所最適化)</span></a><button type="button" class="vq" data-ask="poc_lens_global_search" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 硝材の置き換えと大域探索(多始点の局所最適化)">?</button></div>
<div class="vcell"><a id="a-poc-lens-merit-operands" href="../articles/assets/poc/poc_lens_merit_operands/01_lens_merit_operands.png"><img src="thumbs/all/poc_lens_merit_operands.jpg" alt="要求の表で三枚玉を設計(縁厚・中心厚の境界と、硝材を変数に)" loading="lazy" width="200" height="200"><span>要求の表で三枚玉を設計(縁厚・中心厚の境界と、硝材を変数に)</span></a><button type="button" class="vq" data-ask="poc_lens_merit_operands" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 要求の表で三枚玉を設計(縁厚・中心厚の境界と、硝材を変数に)">?</button></div>
<div class="vcell"><a id="a-poc-lens-solves-afocal" href="../articles/assets/poc/poc_lens_solves_afocal/01_lens_solves_afocal.png"><img src="thumbs/all/poc_lens_solves_afocal.jpg" alt="設計の関係を「解」で持つ(絞りに追従する F/#、afocal、曲面の像面、奇数次非球面)" loading="lazy" width="200" height="200"><span>設計の関係を「解」で持つ(絞りに追従する F/#、afocal、曲面の像面、奇数次非球面)</span></a><button type="button" class="vq" data-ask="poc_lens_solves_afocal" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 設計の関係を「解」で持つ(絞りに追従する F/#、afocal、曲面の像面、奇数次非球面)">?</button></div>
<div class="vcell"><a id="a-poc-omni360-inspection" href="../articles/assets/poc/poc_omni360_inspection/08_anaglyph_and_limits.png"><img src="thumbs/all/poc_omni360_inspection.jpg" alt="全天球の検査撮影と立体表示" loading="lazy" width="200" height="200"><span>全天球の検査撮影と立体表示</span></a><button type="button" class="vq" data-ask="poc_omni360_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 全天球の検査撮影と立体表示">?</button></div>
<div class="vcell"><a id="a-poc-zmx-public-verify" href="../articles/assets/poc/poc_zmx_public_verify/01_independent_verification.png"><img src="thumbs/all/poc_zmx_public_verify.jpg" alt="公開 .zmx 処方の独立照合と検査レンズ採点" loading="lazy" width="200" height="200"><span>公開 .zmx 処方の独立照合と検査レンズ採点</span></a><button type="button" class="vq" data-ask="poc_zmx_public_verify" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開 .zmx 処方の独立照合と検査レンズ採点">?</button></div>
<div class="vcell"><a id="a-poc-lens-tolerancing" href="../articles/assets/poc/poc_lens_tolerancing/01_sensitivity.png"><img src="thumbs/all/poc_lens_tolerancing.jpg" alt="レンズの製造公差を MTF・歩留まり・補償ストロークで配分" loading="lazy" width="200" height="200"><b>&#9654;</b><span>レンズの製造公差を MTF・歩留まり・補償ストロークで配分</span></a><button type="button" class="vq" data-ask="poc_lens_tolerancing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レンズの製造公差を MTF・歩留まり・補償ストロークで配分">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>時系列を 3-D として測る</b> (22)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-beam-modal-video" href="../articles/assets/poc/poc_beam_modal_video/14_beam_video.mp4"><img src="thumbs/all/poc_beam_modal_video.jpg" alt="動画でモード同定" loading="lazy" width="200" height="200"><b>&#9654;</b><span>動画でモード同定</span></a><button type="button" class="vq" data-ask="poc_beam_modal_video" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動画でモード同定">?</button></div>
<div class="vcell"><a id="a-poc-cold-chain-excursion" href="../articles/assets/poc/poc_cold_chain_excursion/01_scene_slices.png"><img src="thumbs/all/poc_cold_chain_excursion.jpg" alt="冷蔵輸送の温度" loading="lazy" width="200" height="200"><span>冷蔵輸送の温度</span></a><button type="button" class="vq" data-ask="poc_cold_chain_excursion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 冷蔵輸送の温度">?</button></div>
<div class="vcell"><a id="a-poc-crack-width-timeseries" href="../articles/assets/poc/poc_crack_width_timeseries/11_series_video.mp4"><img src="thumbs/all/poc_crack_width_timeseries.jpg" alt="ひび割れの伸び" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ひび割れの伸び</span></a><button type="button" class="vq" data-ask="poc_crack_width_timeseries" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ひび割れの伸び">?</button></div>
<div class="vcell"><a id="a-poc-motion-magnification" href="../articles/assets/poc/poc_motion_magnification/05_magnify_video.mp4"><img src="thumbs/all/poc_motion_magnification.jpg" alt="微小振動の拡大" loading="lazy" width="200" height="200"><b>&#9654;</b><span>微小振動の拡大</span></a><button type="button" class="vq" data-ask="poc_motion_magnification" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 微小振動の拡大">?</button></div>
<div class="vcell"><a id="a-poc-particle-tracking" href="../articles/assets/poc/poc_particle_tracking/05_tracking_links.mp4"><img src="thumbs/all/poc_particle_tracking.jpg" alt="粒子追跡" loading="lazy" width="200" height="200"><b>&#9654;</b><span>粒子追跡</span></a><button type="button" class="vq" data-ask="poc_particle_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粒子追跡">?</button></div>
<div class="vcell"><a id="a-poc-template-tracking" href="../articles/assets/poc/poc_template_tracking/06_real_candle_twin.mp4"><img src="thumbs/all/poc_template_tracking.jpg" alt="同じ形の隣とは相関の差が 1 % しかない" loading="lazy" width="200" height="200"><b>&#9654;</b><span>同じ形の隣とは相関の差が 1 % しかない</span></a><button type="button" class="vq" data-ask="poc_template_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ形の隣とは相関の差が 1 % しかない">?</button></div>
<div class="vcell"><a id="a-poc-timelapse-growth" href="../articles/assets/poc/poc_timelapse_growth/05_growth_merge.mp4"><img src="thumbs/all/poc_timelapse_growth.jpg" alt="成長のタイムラプス" loading="lazy" width="200" height="200"><b>&#9654;</b><span>成長のタイムラプス</span></a><button type="button" class="vq" data-ask="poc_timelapse_growth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 成長のタイムラプス">?</button></div>
<div class="vcell"><a id="a-poc-traffic-counting" href="../articles/assets/poc/poc_traffic_counting/05_counting_video.mp4"><img src="thumbs/all/poc_traffic_counting.jpg" alt="交通量の計数" loading="lazy" width="200" height="200"><b>&#9654;</b><span>交通量の計数</span></a><button type="button" class="vq" data-ask="poc_traffic_counting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 交通量の計数">?</button></div>
<div class="vcell"><a id="a-poc-warehouse-flow" href="../articles/assets/poc/poc_warehouse_flow/01_heat_ambiguity.png"><img src="thumbs/all/poc_warehouse_flow.jpg" alt="庫内の滞留" loading="lazy" width="200" height="200"><span>庫内の滞留</span></a><button type="button" class="vq" data-ask="poc_warehouse_flow" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 庫内の滞留">?</button></div>
<div class="vcell"><a id="a-poc-xyt-event-surface" href="../articles/assets/poc/poc_xyt_event_surface/07_arrival_video.mp4"><img src="thumbs/all/poc_xyt_event_surface.jpg" alt="到達時刻面" loading="lazy" width="200" height="200"><b>&#9654;</b><span>到達時刻面</span></a><button type="button" class="vq" data-ask="poc_xyt_event_surface" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 到達時刻面">?</button></div>
<div class="vcell"><a id="a-poc-video-cube" href="../articles/assets/poc/poc_video_cube/02_cube_orbit.gif"><img src="thumbs/all/poc_video_cube.jpg" alt="動画の時空立方体" loading="lazy" width="200" height="200"><b>&#9654;</b><span>動画の時空立方体</span></a><button type="button" class="vq" data-ask="poc_video_cube" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動画の時空立方体">?</button></div>
<div class="vcell"><a id="a-poc-live4d" href="../articles/assets/poc/poc_live4d/01_beating_orbit.gif"><img src="thumbs/all/poc_live4d.jpg" alt="生体の 3D+t" loading="lazy" width="200" height="200"><b>&#9654;</b><span>生体の 3D+t</span></a><button type="button" class="vq" data-ask="poc_live4d" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 生体の 3D+t">?</button></div>
<div class="vcell"><a id="a-poc-diabolo-model-and-vision" href="../articles/assets/poc/poc_diabolo_model_and_vision/01_diabolo_throw_axis_from_image.gif"><img src="thumbs/all/poc_diabolo_model_and_vision.jpg" alt="ディアボロ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ディアボロ</span></a><button type="button" class="vq" data-ask="poc_diabolo_model_and_vision" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ディアボロ">?</button></div>
<div class="vcell"><a id="a-poc-swarm-obstacle-from-flow" href="../articles/assets/poc/poc_swarm_obstacle_from_flow/01_swarmflow_hidden_obstacle_emerges.gif"><img src="thumbs/all/poc_swarm_obstacle_from_flow.jpg" alt="群れで障害物察知" loading="lazy" width="200" height="200"><b>&#9654;</b><span>群れで障害物察知</span></a><button type="button" class="vq" data-ask="poc_swarm_obstacle_from_flow" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 群れで障害物察知">?</button></div>
<div class="vcell"><a id="a-poc-ball-bounce" href="../articles/assets/poc/poc_ball_bounce/06_rally_gif.gif"><img src="thumbs/all/poc_ball_bounce.jpg" alt="卓球の球を追う" loading="lazy" width="200" height="200"><b>&#9654;</b><span>卓球の球を追う</span></a><button type="button" class="vq" data-ask="poc_ball_bounce" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 卓球の球を追う">?</button></div>
<div class="vcell"><a id="a-poc-kendama" href="../articles/assets/poc/poc_kendama/05_catch_gif.gif"><img src="thumbs/all/poc_kendama.jpg" alt="けん玉" loading="lazy" width="200" height="200"><b>&#9654;</b><span>けん玉</span></a><button type="button" class="vq" data-ask="poc_kendama" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: けん玉">?</button></div>
<div class="vcell"><a id="a-poc-table-tennis-spin" href="../articles/assets/poc/poc_table_tennis_spin/01_side_three_serves.mp4"><img src="thumbs/all/poc_table_tennis_spin.jpg" alt="卓球の回転" loading="lazy" width="200" height="200"><b>&#9654;</b><span>卓球の回転</span></a><button type="button" class="vq" data-ask="poc_table_tennis_spin" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 卓球の回転">?</button></div>
<div class="vcell"><a id="a-poc-cd-spin-joint" href="../articles/assets/poc/poc_cd_spin_joint/01_estimates_by_mode.png"><img src="thumbs/all/poc_cd_spin_joint.jpg" alt="卓球の球の抗力と回転を軌跡から同時に読む(読めない量も測る)" loading="lazy" width="200" height="200"><span>卓球の球の抗力と回転を軌跡から同時に読む(読めない量も測る)</span></a><button type="button" class="vq" data-ask="poc_cd_spin_joint" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 卓球の球の抗力と回転を軌跡から同時に読む(読めない量も測る)">?</button></div>
<div class="vcell"><a id="a-poc-table-tennis-bounce" href="../articles/assets/poc/poc_table_tennis_bounce/01_drop_test.mp4"><img src="thumbs/all/poc_table_tennis_bounce.jpg" alt="卓球の跳ね" loading="lazy" width="200" height="200"><b>&#9654;</b><span>卓球の跳ね</span></a><button type="button" class="vq" data-ask="poc_table_tennis_bounce" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 卓球の跳ね">?</button></div>
<div class="vcell"><a id="a-poc-table-tennis-rally-loop" href="../articles/assets/poc/poc_table_tennis_rally_loop/01_landing_cloud.mp4"><img src="thumbs/all/poc_table_tennis_rally_loop.jpg" alt="ラリーと読み誤差" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ラリーと読み誤差</span></a><button type="button" class="vq" data-ask="poc_table_tennis_rally_loop" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ラリーと読み誤差">?</button></div>
<div class="vcell"><a id="a-poc-periodic-video-boundary" href="../articles/assets/poc/poc_periodic_video_boundary/02_loop.gif"><img src="thumbs/all/poc_periodic_video_boundary.jpg" alt="周期的な動画" loading="lazy" width="200" height="200"><b>&#9654;</b><span>周期的な動画</span></a><button type="button" class="vq" data-ask="poc_periodic_video_boundary" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 周期的な動画">?</button></div>
<div class="vcell"><a id="a-poc-real-bg-kalman-tracking" href="../articles/assets/poc/poc_real_bg_kalman_tracking/01_pillar_crossing.png"><img src="thumbs/all/poc_real_bg_kalman_tracking.jpg" alt="柱の裏をカルマン予測で通り抜ける" loading="lazy" width="200" height="200"><span>柱の裏をカルマン予測で通り抜ける<br><small>図: LASIESTA · CC BY-SA 4.0</small></span></a><button type="button" class="vq" data-ask="poc_real_bg_kalman_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 柱の裏をカルマン予測で通り抜ける">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>コネクトーム・神経</b> (20)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-fly-vision" href="../articles/assets/poc/poc_fly_vision/01_fly_vision_scene.png"><img src="thumbs/all/poc_fly_vision.jpg" alt="ハエの視覚前段" loading="lazy" width="200" height="200"><span>ハエの視覚前段</span></a><button type="button" class="vq" data-ask="poc_fly_vision" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの視覚前段">?</button></div>
<div class="vcell"><a id="a-poc-larval-connectome-reservoir" href="../articles/assets/poc/poc_larval_connectome_reservoir/01_adjacency_binned_connectome_vs_shuffle.png"><img src="thumbs/all/poc_larval_connectome_reservoir.jpg" alt="幼虫の配線で計算" loading="lazy" width="200" height="200"><span>幼虫の配線で計算</span></a><button type="button" class="vq" data-ask="poc_larval_connectome_reservoir" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 幼虫の配線で計算">?</button></div>
<div class="vcell"><a id="a-poc-malecns-activity-wave" href="../articles/assets/poc/poc_malecns_activity_wave/01_activity_wave_connectome_vs_shuffle.gif"><img src="thumbs/all/poc_malecns_activity_wave.jpg" alt="ハエの脳の波" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ハエの脳の波</span></a><button type="button" class="vq" data-ask="poc_malecns_activity_wave" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの脳の波">?</button></div>
<div class="vcell"><a id="a-poc-eye-to-brain" href="../articles/assets/poc/poc_eye_to_brain/01_eye_sweep.gif"><img src="thumbs/all/poc_eye_to_brain.jpg" alt="複眼から脳へ" loading="lazy" width="200" height="200"><b>&#9654;</b><span>複眼から脳へ</span></a><button type="button" class="vq" data-ask="poc_eye_to_brain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 複眼から脳へ">?</button></div>
<div class="vcell"><a id="a-poc-em-second-opinion" href="../articles/assets/poc/poc_em_second_opinion/02_suspects_on_the_cube.gif"><img src="thumbs/all/poc_em_second_opinion.jpg" alt="EM 校正の検算" loading="lazy" width="200" height="200"><b>&#9654;</b><span>EM 校正の検算</span></a><button type="button" class="vq" data-ask="poc_em_second_opinion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: EM 校正の検算">?</button></div>
<div class="vcell"><a id="a-poc-connectome-motor-bottleneck" href="../articles/assets/poc/poc_connectome_motor_bottleneck/03_activity_flow.gif"><img src="thumbs/all/poc_connectome_motor_bottleneck.jpg" alt="動きの量子化" loading="lazy" width="200" height="200"><b>&#9654;</b><span>動きの量子化</span></a><button type="button" class="vq" data-ask="poc_connectome_motor_bottleneck" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動きの量子化">?</button></div>
<div class="vcell"><a id="a-poc-microns-brain-wave" href="../articles/assets/poc/poc_microns_brain_wave/01_brain_wave.gif"><img src="thumbs/all/poc_microns_brain_wave.jpg" alt="MICrONS の波" loading="lazy" width="200" height="200"><b>&#9654;</b><span>MICrONS の波</span></a><button type="button" class="vq" data-ask="poc_microns_brain_wave" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: MICrONS の波">?</button></div>
<div class="vcell"><a id="a-poc-em-branch-territory" href="../articles/assets/poc/poc_em_branch_territory/02_territory_turning.gif"><img src="thumbs/all/poc_em_branch_territory.jpg" alt="枝の縄張り" loading="lazy" width="200" height="200"><b>&#9654;</b><span>枝の縄張り</span></a><button type="button" class="vq" data-ask="poc_em_branch_territory" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 枝の縄張り">?</button></div>
<div class="vcell"><a id="a-poc-connectome-lr-symmetry" href="../articles/assets/poc/poc_connectome_lr_symmetry/01_lr_jaccard_closed_form.png"><img src="thumbs/all/poc_connectome_lr_symmetry.jpg" alt="線虫の左右対称" loading="lazy" width="200" height="200"><span>線虫の左右対称</span></a><button type="button" class="vq" data-ask="poc_connectome_lr_symmetry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 線虫の左右対称">?</button></div>
<div class="vcell"><a id="a-poc-connectome-across-worms" href="../articles/assets/poc/poc_connectome_across_worms/02_wiring_across_development.gif"><img src="thumbs/all/poc_connectome_across_worms.jpg" alt="線虫の個体差" loading="lazy" width="200" height="200"><b>&#9654;</b><span>線虫の個体差</span></a><button type="button" class="vq" data-ask="poc_connectome_across_worms" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 線虫の個体差">?</button></div>
<div class="vcell"><a id="a-poc-connectome-across-decades" href="../articles/assets/poc/poc_connectome_across_decades/01_jaccard_across_decades.png"><img src="thumbs/all/poc_connectome_across_decades.jpg" alt="40 年前の配線図" loading="lazy" width="200" height="200"><span>40 年前の配線図</span></a><button type="button" class="vq" data-ask="poc_connectome_across_decades" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 40 年前の配線図">?</button></div>
<div class="vcell"><a id="a-poc-worm-neurites-grow" href="../articles/assets/poc/poc_worm_neurites_grow/01_neurite_length_growth.png"><img src="thumbs/all/poc_worm_neurites_grow.jpg" alt="神経突起の成長" loading="lazy" width="200" height="200"><span>神経突起の成長</span></a><button type="button" class="vq" data-ask="poc_worm_neurites_grow" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 神経突起の成長">?</button></div>
<div class="vcell"><a id="a-poc-em-split-merge-score" href="../articles/assets/poc/poc_em_split_merge_score/01_split_vs_merge_by_threshold.png"><img src="thumbs/all/poc_em_split_merge_score.jpg" alt="EM 分割の採点" loading="lazy" width="200" height="200"><span>EM 分割の採点</span></a><button type="button" class="vq" data-ask="poc_em_split_merge_score" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: EM 分割の採点">?</button></div>
<div class="vcell"><a id="a-poc-em-wiring-errors" href="../articles/assets/poc/poc_em_wiring_errors/01_proofreading_order.png"><img src="thumbs/all/poc_em_wiring_errors.jpg" alt="分割誤りと配線" loading="lazy" width="200" height="200"><span>分割誤りと配線</span></a><button type="button" class="vq" data-ask="poc_em_wiring_errors" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 分割誤りと配線">?</button></div>
<div class="vcell"><a id="a-poc-worm-synapses-vs-neurites" href="../articles/assets/poc/poc_worm_synapses_vs_neurites/01_density_by_stage.png"><img src="thumbs/all/poc_worm_synapses_vs_neurites.jpg" alt="シナプスと突起" loading="lazy" width="200" height="200"><span>シナプスと突起</span></a><button type="button" class="vq" data-ask="poc_worm_synapses_vs_neurites" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: シナプスと突起">?</button></div>
<div class="vcell"><a id="a-poc-skeleton-run-length-vs-voi" href="../articles/assets/poc/poc_skeleton_run_length_vs_voi/01_merge_size_erl_vs_voi.png"><img src="thumbs/all/poc_skeleton_run_length_vs_voi.jpg" alt="走行長と VOI" loading="lazy" width="200" height="200"><span>走行長と VOI</span></a><button type="button" class="vq" data-ask="poc_skeleton_run_length_vs_voi" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 走行長と VOI">?</button></div>
<div class="vcell"><a id="a-poc-swc-tree-truth" href="../articles/assets/poc/poc_swc_tree_truth/01_swc_projection.png"><img src="thumbs/all/poc_swc_tree_truth.jpg" alt="本物の木で骨格" loading="lazy" width="200" height="200"><span>本物の木で骨格</span></a><button type="button" class="vq" data-ask="poc_swc_tree_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 本物の木で骨格">?</button></div>
<div class="vcell"><a id="a-poc-fly-optomotor-steering" href="../articles/assets/poc/poc_fly_optomotor_steering/06_follow.gif"><img src="thumbs/all/poc_fly_optomotor_steering.jpg" alt="ハエの進路制御" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ハエの進路制御</span></a><button type="button" class="vq" data-ask="poc_fly_optomotor_steering" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの進路制御">?</button></div>
<div class="vcell"><a id="a-poc-worm-core-persists" href="../articles/assets/poc/poc_worm_core_persists/04_core_map_gif.gif"><img src="thumbs/all/poc_worm_core_persists.jpg" alt="線虫の脳の核" loading="lazy" width="200" height="200"><b>&#9654;</b><span>線虫の脳の核</span></a><button type="button" class="vq" data-ask="poc_worm_core_persists" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 線虫の脳の核">?</button></div>
<div class="vcell"><a id="a-poc-flybrain-pointcloud" href="../articles/assets/poc/poc_flybrain_pointcloud/03_rotation.gif"><img src="thumbs/all/poc_flybrain_pointcloud.jpg" alt="ハエの脳を細胞体の点で描く" loading="lazy" width="200" height="200"><b>&#9654;</b><span>ハエの脳を細胞体の点で描く</span></a><button type="button" class="vq" data-ask="poc_flybrain_pointcloud" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの脳を細胞体の点で描く">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>医用・生物</b> (9)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-bone-trabecular-thickness" href="../articles/assets/poc/poc_bone_trabecular_thickness/01_scene_truth.png"><img src="thumbs/all/poc_bone_trabecular_thickness.jpg" alt="骨梁の厚さ" loading="lazy" width="200" height="200"><span>骨梁の厚さ</span></a><button type="button" class="vq" data-ask="poc_bone_trabecular_thickness" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 骨梁の厚さ">?</button></div>
<div class="vcell"><a id="a-poc-cell-counting" href="../articles/assets/poc/poc_cell_counting/01_scene_dense.png"><img src="thumbs/all/poc_cell_counting.jpg" alt="重なる細胞の計数" loading="lazy" width="200" height="200"><span>重なる細胞の計数</span></a><button type="button" class="vq" data-ask="poc_cell_counting" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 重なる細胞の計数">?</button></div>
<div class="vcell"><a id="a-poc-colocalization-crosstalk" href="../articles/assets/poc/poc_colocalization_crosstalk/01_scene_channels.png"><img src="thumbs/all/poc_colocalization_crosstalk.jpg" alt="蛍光の共局在" loading="lazy" width="200" height="200"><span>蛍光の共局在</span></a><button type="button" class="vq" data-ask="poc_colocalization_crosstalk" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 蛍光の共局在">?</button></div>
<div class="vcell"><a id="a-poc-mri-bias-field" href="../articles/assets/poc/poc_mri_bias_field/01_controls.png"><img src="thumbs/all/poc_mri_bias_field.jpg" alt="MRI バイアス場" loading="lazy" width="200" height="200"><span>MRI バイアス場</span></a><button type="button" class="vq" data-ask="poc_mri_bias_field" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: MRI バイアス場">?</button></div>
<div class="vcell"><a id="a-poc-nuclei-ploidy" href="../articles/assets/poc/poc_nuclei_ploidy/01_histograms.png"><img src="thumbs/all/poc_nuclei_ploidy.jpg" alt="核の倍数性" loading="lazy" width="200" height="200"><span>核の倍数性</span></a><button type="button" class="vq" data-ask="poc_nuclei_ploidy" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 核の倍数性">?</button></div>
<div class="vcell"><a id="a-poc-vessel-network" href="../articles/assets/poc/poc_vessel_network/01_scene.png"><img src="thumbs/all/poc_vessel_network.jpg" alt="血管網の分岐" loading="lazy" width="200" height="200"><span>血管網の分岐</span></a><button type="button" class="vq" data-ask="poc_vessel_network" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 血管網の分岐">?</button></div>
<div class="vcell"><a id="a-poc-wound-area-tracking" href="../articles/assets/poc/poc_wound_area_tracking/06_healing_video.mp4"><img src="thumbs/all/poc_wound_area_tracking.jpg" alt="創傷面積の変化" loading="lazy" width="200" height="200"><b>&#9654;</b><span>創傷面積の変化</span></a><button type="button" class="vq" data-ask="poc_wound_area_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 創傷面積の変化">?</button></div>
<div class="vcell"><a id="a-poc-physarum-maze" href="../articles/assets/poc/poc_physarum_maze/02_maze_tubes_gif.gif"><img src="thumbs/all/poc_physarum_maze.jpg" alt="粘菌の迷路" loading="lazy" width="200" height="200"><b>&#9654;</b><span>粘菌の迷路</span></a><button type="button" class="vq" data-ask="poc_physarum_maze" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粘菌の迷路">?</button></div>
<div class="vcell"><a id="a-poc-physarum-transport" href="../articles/assets/poc/poc_physarum_transport/01_transport_tubes_gif.gif"><img src="thumbs/all/poc_physarum_transport.jpg" alt="粘菌の最適輸送" loading="lazy" width="200" height="200"><b>&#9654;</b><span>粘菌の最適輸送</span></a><button type="button" class="vq" data-ask="poc_physarum_transport" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 粘菌の最適輸送">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>天文・環境</b> (22)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-gw-detector-pseudo-simulation" href="../articles/assets/poc/poc_gw_detector_pseudo_simulation/04_power_sweep.gif"><img src="thumbs/all/poc_gw_detector_pseudo_simulation.jpg" alt="重力波望遠鏡の擬似シミュレーション" loading="lazy" width="200" height="200"><b>&#9654;</b><span>重力波望遠鏡の擬似シミュレーション</span></a><button type="button" class="vq" data-ask="poc_gw_detector_pseudo_simulation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 重力波望遠鏡の擬似シミュレーション">?</button></div>
<div class="vcell"><a id="a-poc-allsky-cloud-cover" href="../articles/assets/poc/poc_allsky_cloud_cover/01_jacobian.png"><img src="thumbs/all/poc_allsky_cloud_cover.jpg" alt="全天カメラの雲量" loading="lazy" width="200" height="200"><span>全天カメラの雲量</span></a><button type="button" class="vq" data-ask="poc_allsky_cloud_cover" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 全天カメラの雲量">?</button></div>
<div class="vcell"><a id="a-poc-astro-photometry" href="../articles/assets/poc/poc_astro_photometry/01_stack_scaling.png"><img src="thumbs/all/poc_astro_photometry.jpg" alt="星の測光精度" loading="lazy" width="200" height="200"><span>星の測光精度</span></a><button type="button" class="vq" data-ask="poc_astro_photometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 星の測光精度">?</button></div>
<div class="vcell"><a id="a-poc-change-detection-misreg" href="../articles/assets/poc/poc_change_detection_misreg/01_plot_fp_vs_shift.png"><img src="thumbs/all/poc_change_detection_misreg.jpg" alt="変化検出" loading="lazy" width="200" height="200"><span>変化検出</span></a><button type="button" class="vq" data-ask="poc_change_detection_misreg" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 変化検出">?</button></div>
<div class="vcell"><a id="a-poc-datacenter-thermal-field" href="../articles/assets/poc/poc_datacenter_thermal_field/01_scene_truth.png"><img src="thumbs/all/poc_datacenter_thermal_field.jpg" alt="3-D 熱場の復元" loading="lazy" width="200" height="200"><span>3-D 熱場の復元</span></a><button type="button" class="vq" data-ask="poc_datacenter_thermal_field" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 3-D 熱場の復元">?</button></div>
<div class="vcell"><a id="a-poc-dem-terrain" href="../articles/assets/poc/poc_dem_terrain/05_terrain_flight.mp4"><img src="thumbs/all/poc_dem_terrain.jpg" alt="地形を測る" loading="lazy" width="200" height="200"><b>&#9654;</b><span>地形を測る</span></a><button type="button" class="vq" data-ask="poc_dem_terrain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 地形を測る">?</button></div>
<div class="vcell"><a id="a-poc-exoplanet-transit" href="../articles/assets/poc/poc_exoplanet_transit/01_scene_starfield.png"><img src="thumbs/all/poc_exoplanet_transit.jpg" alt="系外惑星の通過" loading="lazy" width="200" height="200"><span>系外惑星の通過</span></a><button type="button" class="vq" data-ask="poc_exoplanet_transit" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 系外惑星の通過">?</button></div>
<div class="vcell"><a id="a-poc-geodetic-height-frames" href="../articles/assets/poc/poc_geodetic_height_frames/01_geoid_frames.png"><img src="thumbs/all/poc_geodetic_height_frames.jpg" alt="座標の高さの罠" loading="lazy" width="200" height="200"><span>座標の高さの罠</span></a><button type="button" class="vq" data-ask="poc_geodetic_height_frames" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 座標の高さの罠">?</button></div>
<div class="vcell"><a id="a-poc-leaf-disease-area" href="../articles/assets/poc/poc_leaf_disease_area/01_scene.png"><img src="thumbs/all/poc_leaf_disease_area.jpg" alt="葉の病斑" loading="lazy" width="200" height="200"><span>葉の病斑</span></a><button type="button" class="vq" data-ask="poc_leaf_disease_area" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 葉の病斑">?</button></div>
<div class="vcell"><a id="a-poc-pv-thermal-survey" href="../articles/assets/poc/poc_pv_thermal_survey/11_real_dtu_conditions.png"><img src="thumbs/all/poc_pv_thermal_survey.jpg" alt="太陽光の熱画像" loading="lazy" width="200" height="200"><span>太陽光の熱画像</span></a><button type="button" class="vq" data-ask="poc_pv_thermal_survey" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽光の熱画像">?</button></div>
<div class="vcell"><a id="a-poc-real-sky-photometry" href="../articles/assets/poc/poc_real_sky_photometry/01_scene.png"><img src="thumbs/all/poc_real_sky_photometry.jpg" alt="実写の深宇宙" loading="lazy" width="200" height="200"><span>実写の深宇宙</span></a><button type="button" class="vq" data-ask="poc_real_sky_photometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の深宇宙">?</button></div>
<div class="vcell"><a id="a-poc-river-surface-velocity" href="../articles/assets/poc/poc_river_surface_velocity/13_accumulate_pairs.gif"><img src="thumbs/all/poc_river_surface_velocity.jpg" alt="河川の表面流速" loading="lazy" width="200" height="200"><b>&#9654;</b><span>河川の表面流速</span></a><button type="button" class="vq" data-ask="poc_river_surface_velocity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 河川の表面流速">?</button></div>
<div class="vcell"><a id="a-poc-sea-ice-concentration" href="../articles/assets/poc/poc_sea_ice_concentration/01_scene.png"><img src="thumbs/all/poc_sea_ice_concentration.jpg" alt="海氷密接度" loading="lazy" width="200" height="200"><span>海氷密接度</span></a><button type="button" class="vq" data-ask="poc_sea_ice_concentration" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 海氷密接度">?</button></div>
<div class="vcell"><a id="a-poc-search-sweep-width" href="../articles/assets/poc/poc_search_sweep_width/01_scene.png"><img src="thumbs/all/poc_search_sweep_width.jpg" alt="捜索の走査幅" loading="lazy" width="200" height="200"><span>捜索の走査幅</span></a><button type="button" class="vq" data-ask="poc_search_sweep_width" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 捜索の走査幅">?</button></div>
<div class="vcell"><a id="a-poc-solar-limb-darkening" href="../articles/assets/poc/poc_solar_limb_darkening/01_scene.png"><img src="thumbs/all/poc_solar_limb_darkening.jpg" alt="周辺減光と輪郭" loading="lazy" width="200" height="200"><span>周辺減光と輪郭</span></a><button type="button" class="vq" data-ask="poc_solar_limb_darkening" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 周辺減光と輪郭">?</button></div>
<div class="vcell"><a id="a-poc-star-astrometry" href="../articles/assets/poc/poc_star_astrometry/01_snr_sweep.png"><img src="thumbs/all/poc_star_astrometry.jpg" alt="星の位置精度" loading="lazy" width="200" height="200"><span>星の位置精度</span></a><button type="button" class="vq" data-ask="poc_star_astrometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 星の位置精度">?</button></div>
<div class="vcell"><a id="a-poc-tree-ring-dendro" href="../articles/assets/poc/poc_tree_ring_dendro/01_scene.png"><img src="thumbs/all/poc_tree_ring_dendro.jpg" alt="年輪の幅" loading="lazy" width="200" height="200"><span>年輪の幅</span></a><button type="button" class="vq" data-ask="poc_tree_ring_dendro" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 年輪の幅">?</button></div>
<div class="vcell"><a id="a-poc-vegetation-cover" href="../articles/assets/poc/poc_vegetation_cover/01_mixed_pixel_response.png"><img src="thumbs/all/poc_vegetation_cover.jpg" alt="畑の緑の被覆率" loading="lazy" width="200" height="200"><span>畑の緑の被覆率</span></a><button type="button" class="vq" data-ask="poc_vegetation_cover" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 畑の緑の被覆率">?</button></div>
<div class="vcell"><a id="a-poc-water-level" href="../articles/assets/poc/poc_water_level/01_scene.png"><img src="thumbs/all/poc_water_level.jpg" alt="河川の水位" loading="lazy" width="200" height="200"><span>河川の水位</span></a><button type="button" class="vq" data-ask="poc_water_level" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 河川の水位">?</button></div>
<div class="vcell"><a id="a-poc-rover-slip-risk-path" href="../articles/assets/poc/poc_rover_slip_risk_path/03_rover_slip_update.gif"><img src="thumbs/all/poc_rover_slip_risk_path.jpg" alt="火星の車輪滑り" loading="lazy" width="200" height="200"><b>&#9654;</b><span>火星の車輪滑り</span></a><button type="button" class="vq" data-ask="poc_rover_slip_risk_path" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 火星の車輪滑り">?</button></div>
<div class="vcell"><a id="a-poc-geodetic-benchmarks-real" href="../articles/assets/poc/poc_geodetic_benchmarks_real/01_residual_sorted.png"><img src="thumbs/all/poc_geodetic_benchmarks_real.jpg" alt="2 つの高さ(実データ)" loading="lazy" width="200" height="200"><span>2 つの高さ(実データ)</span></a><button type="button" class="vq" data-ask="poc_geodetic_benchmarks_real" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2 つの高さ(実データ)">?</button></div>
<div class="vcell"><a id="a-poc-weed-rice-ratio" href="../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png"><img src="thumbs/all/poc_weed_rice_ratio.jpg" alt="水田の雑草の被度を 4 段階で" loading="lazy" width="200" height="200"><span>水田の雑草の被度を 4 段階で</span></a><button type="button" class="vq" data-ask="poc_weed_rice_ratio" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 水田の雑草の被度を 4 段階で">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>法科学・文書</b> (5)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-document-scan" href="../articles/assets/poc/poc_document_scan/01_rectify_zero_points.png"><img src="thumbs/all/poc_document_scan.jpg" alt="書類をまっすぐに" loading="lazy" width="200" height="200"><span>書類をまっすぐに</span></a><button type="button" class="vq" data-ask="poc_document_scan" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 書類をまっすぐに">?</button></div>
<div class="vcell"><a id="a-poc-forensics-roc" href="../articles/assets/poc/poc_forensics_roc/01_score_maps.png"><img src="thumbs/all/poc_forensics_roc.jpg" alt="改竄検出の ROC" loading="lazy" width="200" height="200"><span>改竄検出の ROC</span></a><button type="button" class="vq" data-ask="poc_forensics_roc" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 改竄検出の ROC">?</button></div>
<div class="vcell"><a id="a-poc-fresco-craquelure" href="../articles/assets/poc/poc_fresco_craquelure/01_ridge_ops.png"><img src="thumbs/all/poc_fresco_craquelure.jpg" alt="絵画のひび割れ網" loading="lazy" width="200" height="200"><span>絵画のひび割れ網</span></a><button type="button" class="vq" data-ask="poc_fresco_craquelure" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 絵画のひび割れ網">?</button></div>
<div class="vcell"><a id="a-poc-prnu-camera-fingerprint" href="../articles/assets/poc/poc_prnu_camera_fingerprint/01_scene.png"><img src="thumbs/all/poc_prnu_camera_fingerprint.jpg" alt="カメラ指紋" loading="lazy" width="200" height="200"><span>カメラ指紋</span></a><button type="button" class="vq" data-ask="poc_prnu_camera_fingerprint" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: カメラ指紋">?</button></div>
<div class="vcell"><a id="a-poc-video-physics-consistency" href="../articles/assets/poc/poc_video_physics_consistency/01_monocular_clip.gif"><img src="thumbs/all/poc_video_physics_consistency.jpg" alt="映像の物理整合性 ―― 弾道か推力か、時間の引き延ばし" loading="lazy" width="200" height="200"><b>&#9654;</b><span>映像の物理整合性 ―― 弾道か推力か、時間の引き延ばし</span></a><button type="button" class="vq" data-ask="poc_video_physics_consistency" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 映像の物理整合性 ―― 弾道か推力か、時間の引き延ばし">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>自動運転</b> (13)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-car-parking" href="../articles/assets/poc/poc_car_parking/04_parking_gif.gif"><img src="thumbs/all/poc_car_parking.jpg" alt="最短の曲がり方" loading="lazy" width="200" height="200"><b>&#9654;</b><span>最短の曲がり方</span></a><button type="button" class="vq" data-ask="poc_car_parking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 最短の曲がり方">?</button></div>
<div class="vcell"><a id="a-poc-driving-school" href="../articles/assets/poc/poc_driving_school/05_drive_gif.gif"><img src="thumbs/all/poc_driving_school.jpg" alt="教習所" loading="lazy" width="200" height="200"><b>&#9654;</b><span>教習所</span></a><button type="button" class="vq" data-ask="poc_driving_school" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 教習所">?</button></div>
<div class="vcell"><a id="a-poc-ttc-rss" href="../articles/assets/poc/poc_ttc_rss/06_approach_gif.gif"><img src="thumbs/all/poc_ttc_rss.jpg" alt="衝突時間と安全距離" loading="lazy" width="200" height="200"><b>&#9654;</b><span>衝突時間と安全距離</span></a><button type="button" class="vq" data-ask="poc_ttc_rss" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 衝突時間と安全距離">?</button></div>
<div class="vcell"><a id="a-poc-world-terrain" href="../articles/assets/poc/poc_world_terrain/06_drive_gif.gif"><img src="thumbs/all/poc_world_terrain.jpg" alt="世界を広げる" loading="lazy" width="200" height="200"><b>&#9654;</b><span>世界を広げる</span></a><button type="button" class="vq" data-ask="poc_world_terrain" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 世界を広げる">?</button></div>
<div class="vcell"><a id="a-poc-driving-longitudinal" href="../articles/assets/poc/poc_driving_longitudinal/01_drive_with_time.gif"><img src="thumbs/all/poc_driving_longitudinal.jpg" alt="慣性と坂" loading="lazy" width="200" height="200"><b>&#9654;</b><span>慣性と坂</span></a><button type="button" class="vq" data-ask="poc_driving_longitudinal" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 慣性と坂">?</button></div>
<div class="vcell"><a id="a-poc-driving-weather" href="../articles/assets/poc/poc_driving_weather/01_sun_day.gif"><img src="thumbs/all/poc_driving_weather.jpg" alt="太陽と天気" loading="lazy" width="200" height="200"><b>&#9654;</b><span>太陽と天気</span></a><button type="button" class="vq" data-ask="poc_driving_weather" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽と天気">?</button></div>
<div class="vcell"><a id="a-poc-driving-endless-map" href="../articles/assets/poc/poc_driving_endless_map/01_minimap_stream.mp4"><img src="thumbs/all/poc_driving_endless_map.jpg" alt="終わらない地図" loading="lazy" width="200" height="200"><b>&#9654;</b><span>終わらない地図</span></a><button type="button" class="vq" data-ask="poc_driving_endless_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 終わらない地図">?</button></div>
<div class="vcell"><a id="a-poc-driving-traffic" href="../articles/assets/poc/poc_driving_traffic/01_dashcam_occlusion.mp4"><img src="thumbs/all/poc_driving_traffic.jpg" alt="交通と死角" loading="lazy" width="200" height="200"><b>&#9654;</b><span>交通と死角</span></a><button type="button" class="vq" data-ask="poc_driving_traffic" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 交通と死角">?</button></div>
<div class="vcell"><a id="a-poc-driving-decisions" href="../articles/assets/poc/poc_driving_decisions/01_decisions_mirrors_ambulance.mp4"><img src="thumbs/all/poc_driving_decisions.jpg" alt="判断の場面" loading="lazy" width="200" height="200"><b>&#9654;</b><span>判断の場面</span></a><button type="button" class="vq" data-ask="poc_driving_decisions" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 判断の場面">?</button></div>
<div class="vcell"><a id="a-poc-driving-lateral" href="../articles/assets/poc/poc_driving_lateral/01_lateral_dashcam.mp4"><img src="thumbs/all/poc_driving_lateral.jpg" alt="横の運動" loading="lazy" width="200" height="200"><b>&#9654;</b><span>横の運動</span></a><button type="button" class="vq" data-ask="poc_driving_lateral" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 横の運動">?</button></div>
<div class="vcell"><a id="a-poc-driving-humanoids" href="../articles/assets/poc/poc_driving_humanoids/03_humanoids_crossing.mp4"><img src="thumbs/all/poc_driving_humanoids.jpg" alt="横断歩道の人型" loading="lazy" width="200" height="200"><b>&#9654;</b><span>横断歩道の人型</span></a><button type="button" class="vq" data-ask="poc_driving_humanoids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 横断歩道の人型">?</button></div>
<div class="vcell"><a id="a-poc-driving-crossing" href="../articles/assets/poc/poc_driving_crossing/01_crossing_dashcam.mp4"><img src="thumbs/all/poc_driving_crossing.jpg" alt="踏切と交差点" loading="lazy" width="200" height="200"><b>&#9654;</b><span>踏切と交差点</span></a><button type="button" class="vq" data-ask="poc_driving_crossing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 踏切と交差点">?</button></div>
<div class="vcell"><a id="a-poc-driving-pass" href="../articles/assets/poc/poc_driving_pass/01_overtake_dashcam.mp4"><img src="thumbs/all/poc_driving_pass.jpg" alt="追越しと死角" loading="lazy" width="200" height="200"><b>&#9654;</b><span>追越しと死角</span></a><button type="button" class="vq" data-ask="poc_driving_pass" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 追越しと死角">?</button></div>
</div>
</details>

<details class="vall" open><summary><b>数学の絵</b> (7)</summary>
<div class="vg vs">
<div class="vcell"><a id="a-poc-one-stroke-epicycles" href="../articles/assets/poc/poc_one_stroke_epicycles/07_epicycles.gif"><img src="thumbs/all/poc_one_stroke_epicycles.jpg" alt="一筆書きと周転円" loading="lazy" width="200" height="200"><b>&#9654;</b><span>一筆書きと周転円</span></a><button type="button" class="vq" data-ask="poc_one_stroke_epicycles" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 一筆書きと周転円">?</button></div>
<div class="vcell"><a id="a-poc-complex-plane-fields" href="../articles/assets/poc/poc_complex_plane_fields/01_rational.png"><img src="thumbs/all/poc_complex_plane_fields.jpg" alt="複素平面を面で" loading="lazy" width="200" height="200"><span>複素平面を面で</span></a><button type="button" class="vq" data-ask="poc_complex_plane_fields" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 複素平面を面で">?</button></div>
<div class="vcell"><a id="a-poc-theorems-as-pictures" href="../articles/assets/poc/poc_theorems_as_pictures/01_apollonian.png"><img src="thumbs/all/poc_theorems_as_pictures.jpg" alt="定理が門になる図" loading="lazy" width="200" height="200"><span>定理が門になる図</span></a><button type="button" class="vq" data-ask="poc_theorems_as_pictures" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 定理が門になる図">?</button></div>
<div class="vcell"><a id="a-poc-beats-fringes-and-screens" href="../articles/assets/poc/poc_beats_fringes_and_screens/01_membrane.png"><img src="thumbs/all/poc_beats_fringes_and_screens.jpg" alt="うなりは一つ" loading="lazy" width="200" height="200"><span>うなりは一つ</span></a><button type="button" class="vq" data-ask="poc_beats_fringes_and_screens" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: うなりは一つ">?</button></div>
<div class="vcell"><a id="a-poc-what-a-picture-cannot-check" href="../articles/assets/poc/poc_what_a_picture_cannot_check/01_rk4.png"><img src="thumbs/all/poc_what_a_picture_cannot_check.jpg" alt="絵で確かめられない" loading="lazy" width="200" height="200"><span>絵で確かめられない</span></a><button type="button" class="vq" data-ask="poc_what_a_picture_cannot_check" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 絵で確かめられない">?</button></div>
<div class="vcell"><a id="a-poc-illusions-and-perpetual-drawing" href="../articles/assets/poc/poc_illusions_and_perpetual_drawing/14_loop.gif"><img src="thumbs/all/poc_illusions_and_perpetual_drawing.jpg" alt="無限に描く絵" loading="lazy" width="200" height="200"><b>&#9654;</b><span>無限に描く絵</span></a><button type="button" class="vq" data-ask="poc_illusions_and_perpetual_drawing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 無限に描く絵">?</button></div>
<div class="vcell"><a id="a-poc-calipers-under-illusion" href="../articles/assets/poc/poc_calipers_under_illusion/01_caliper_on_cafe_wall.png"><img src="thumbs/all/poc_calipers_under_illusion.jpg" alt="錯視で測定器診断" loading="lazy" width="200" height="200"><span>錯視で測定器診断</span></a><button type="button" class="vq" data-ask="poc_calipers_under_illusion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 錯視で測定器診断">?</button></div>
</div>
</details>

</section>

<a id="viewers-more"></a>
## 触って見る(そのほか)

<div class="vc vv"><a class="vvi" href="viewers/poc_lidar_terrain_change.html?lang=ja"><img src="thumbs/poc_lidar_terrain_change.jpg" alt="LiDAR の地形変化" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_lidar_terrain_change.html?lang=ja">LiDAR の地形変化</a></div><p>素朴に引くと、変化の無い区画全体が 0.183 m 沈んで見える。補正すると、本当の変化だけが残る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: LiDAR の地形変化">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_template_tracking.html?lang=ja"><img src="thumbs/all/poc_template_tracking.jpg" alt="テンプレート追跡" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_template_tracking.html?lang=ja">テンプレート追跡</a></div><p>そっくりな別物体に乗り換えても、追跡は「見つけた」と報告し続ける。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_template_tracking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: テンプレート追跡">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_thermography_ndt.html?lang=ja"><img src="thumbs/all/poc_thermography_ndt.jpg" alt="パルスサーモグラフィの深さ推定" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_thermography_ndt.html?lang=ja">パルスサーモグラフィの深さ推定</a></div><p>当てはめる時間窓を 25 秒から 4 秒に切るだけで、小さい欠陥 8 個の深さの誤差の最悪値が +612 % から −14 % に縮む。外れた原因は物理でなく窓の選び方だった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thermography_ndt" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: パルスサーモグラフィの深さ推定">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_grating_interferometry.html?lang=ja"><img src="thumbs/all/poc_grating_interferometry.jpg" alt="タルボ絨毯と格子の X 線像" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_grating_interferometry.html?lang=ja">タルボ絨毯と格子の X 線像</a></div><p>吸収では割れのコントラスト雑音比が 1.34 しかないが、暗視野では 13.5 に上がり、格子を回すと繊維の向きまで読める。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_grating_interferometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: タルボ絨毯と格子の X 線像">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_phase_measuring_deflectometry.html?lang=ja"><img src="thumbs/poc_phase_measuring_deflectometry.jpg" alt="縞の鏡像で見る µm の凹み" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_phase_measuring_deflectometry.html?lang=ja">縞の鏡像で見る µm の凹み</a></div><p>写真の信号は雑音の 0.17 倍で何も見えないが、縞の鏡像から作る曲率の地図では、深さ 1 µm の凹みが雑音の 57 倍に立つ。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 縞の鏡像で見る µm の凹み">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_asteroid_curvature.html?lang=ja"><img src="thumbs/poc_asteroid_curvature.jpg" alt="小惑星の表面の曲がり具合" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_asteroid_curvature.html?lang=ja">小惑星の表面の曲がり具合</a></div><p>実在の小惑星の点群から曲率を出し、尾根や巨礫の縁を色で見る。答えの分かる球で、先に物差しを確かめてある。</p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_focus_stacking.html?lang=ja"><img src="thumbs/poc_focus_stacking.jpg" alt="焦点合成" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_focus_stacking.html?lang=ja">焦点合成</a></div><p>F値を上げるほど焦点合成像が真のテクスチャに近づく<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_focus_stacking" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 焦点合成">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_interferometry_step.html?lang=ja"><img src="thumbs/poc_interferometry_step.jpg" alt="白色干渉の段差" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_interferometry_step.html?lang=ja">白色干渉の段差</a></div><p>雑音が増えると白色干渉の段差誤差が広がる<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 白色干渉の段差">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_compound_eye.html?lang=ja"><img src="thumbs/poc_compound_eye.jpg" alt="ハエの複眼" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_compound_eye.html?lang=ja">ハエの複眼</a></div><p>視点ごとのSNRを上げるほど複眼像が無雑音像に近づく<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_compound_eye" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ハエの複眼">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_ct_void_morphology.html?lang=ja"><img src="thumbs/poc_ct_void_morphology.jpg" alt="接合層のボイド" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_ct_void_morphology.html?lang=ja">接合層のボイド</a></div><p>しきい値を上げるほどボイド判定が広がり、体積率が増える<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ct_void_morphology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 接合層のボイド">?</button></span></p></div></div>

<div class="vc vv"><a class="vvi" href="viewers/poc_active_contours.html?lang=ja"><img src="thumbs/poc_active_contours.jpg" alt="動的輪郭" loading="lazy" width="96" height="96"></a><div class="vt"><div class="vh"><a href="viewers/poc_active_contours.html?lang=ja">動的輪郭</a></div><p>反復を重ねるほどGVF輪郭が最終形へ近づく<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_active_contours" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 動的輪郭">?</button></span></p></div></div>

<a id="exhibit-details"></a>
## 本ページの展示の詳細(全文)

<a id="d-poc-industrial-oct"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../articles/assets/poc/poc_industrial_oct/story.ja.gif" alt="塗装の層の厚さを切らずに測る(工業用 OCT)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png">塗装の層の厚さを切らずに測る(工業用 OCT)</a></div>
<p class="vbrief">塗装や多層フィルムの層の厚さを、切らずに奥行き方向から見たい。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_industrial_oct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 塗装の層の厚さを切らずに測る(工業用 OCT)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 塗装や多層フィルムの層の厚さを、切らずに奥行き方向から見たい。公開されている自動車塗装の生の干渉スペクトルから透明層の厚さを求めると、同じ見本を顕微鏡で測った値と 3.6 µm 以内で一致した。論文の OCT の値との近さは同じデータの処理の再現にすぎず、分離できない薄い層には値を出さない。

- 塗装・コンフォーマルコート・接着層・多層フィルムの層の並びと、層の中の空洞・剥離を光干渉断層(OCT)で壊さずに見る。新 op 13 本(`octscan`、`opsoptics` の `oct`): `oct_design`(軸分解能 0.44 λ0²/Δλ・深さ範囲 λ0²/(4δλ)・roll-off・SNR・横分解能と焦点深度を撮る前に)/ `oct_interferogram`・`oct_bscan_simulate`(層の並び → 干渉スペクトル、屈折率と分散は材料表)/ `oct_k_linearize`・`oct_dispersion_compensate`・`oct_dispersion_estimate`・`oct_ascan`・`oct_bscan` / `oct_layer_thickness`(群屈折率で厚さ、分離できなければ拒否)・`oct_bscan_boundaries`・`oct_bscan_flatten` / `oct_from_spectra`(生のスペクトルの入口)。**実測**:  **公開の自動車塗装の生スペクトル(CC BY 4.0)を Fullseye の op だけで処理し、透明層 44.5 / 86.4 / 99.7 / 70.8 µm が、同じ見本を顕微鏡で測った値(独立の真値)と 3.6 µm 以内。論文の著者が同じ生スペクトルを同じ群屈折率 1.56 で処理した OCT の値とは 1.5 µm 以内だが、これは処理の再現で、独立の検証ではない。見本と論文の表の行の対応は論文に書かれておらず、透明層の厚さが論文の OCT に最も近い並べ替え(4! 通りから。次点とは差の和で 28.9 µm 離れる)で推定したので、論文の OCT との差はその選び方の分だけ小さく出る。論文の OCT は顕微鏡より 0.9〜3.5 µm 薄く連動しているので、顕微鏡との比較も同じ対応に依り、少し有利に出る(対応は次点と 28.9 µm 離れていて、選び方で入れ替わる心配は小さい)。屈折率 1.56 / 1.64 はテラヘルツ帯の値の借り物で、厚さの絶対値はその分不確か(2026-11-13、作者と独立の検証の指摘で書き分けた)。着色層は 4 枚中 3 枚が顕微鏡と 2.3 µm 以内(1 枚は 7.6 µm ずれて未解決)、白の見本の着色層の下は拒否、透明層の光学厚 155.6 µm の深さに水平に出る自己相関の幽霊。合成: 群屈折率で割った厚さが真値と 0.04 µm、位相屈折率なら 0.9〜1.9 % 厚い、SNR・roll-off・分散の広がりが閉形式と一致、点像の幅の 1.4 倍より薄い層は拒否、コートの厚さの地図と空洞・剥離の検出。数字の出どころ: 実データの章は同梱の生スペクトルを使い、CI も同じ値を出す(2026-11-13 の作者と独立の再実行で一致)。合成の章の数は full の実行の値で、CI の縮小の実行では掃引の点が減る。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_industrial_oct.py)

- 使った Fullseye の op: `glass` · `material_optical_constants` · `oct_ascan` · `oct_bscan` · `oct_bscan_boundaries` · `oct_bscan_flatten` · `oct_bscan_simulate` · `oct_design` · `oct_dispersion_broadening` · `oct_dispersion_compensate` · `oct_dispersion_estimate` · `oct_from_spectra` · `oct_interferogram` · `oct_k_linearize` · `oct_layer_thickness`

- 用語: OCT — 低コヒーレンス光の干渉を使って深さ方向の反射分布を測り、試料内部の断層像を非接触で得る方法。

</details>
</div>
</div>

<a id="d-poc-phase-measuring-deflectometry"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png"><img src="../articles/assets/poc/poc_phase_measuring_deflectometry/story.ja.gif" alt="拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_phase_measuring_deflectometry/03_photo_vs_pmd.png">拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)</a></div>
<p class="vbrief">光沢のある塗装面のごく浅い凹みは、拡散照明の写真ではほぼ写らない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_phase_measuring_deflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 拡散照明の写真では見えない凹みが縞の鏡像で浮かぶ(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 光沢のある塗装面のごく浅い凹みは、拡散照明の写真ではほぼ写らない。面の前の画面に縞を映し、その鏡像のゆがみから曲率を求めると、仕込んだ深さ 3 µm の凹みが浮かんだ。合成の場面での結果で、斜めから照らす写真とは比べていない。

- 光沢面(車の塗装パネル、カバーガラス)の深さ数 µm の凹みは、照明を当てた写真ではまず見えない —— 鏡は照明しか写さない。面の前の画面に位相シフト縞を出し、その鏡像を撮ると、面が 1e-3 rad 傾くだけで 30 cm 先の画面では 0.6 mm ずれる。新 op 6 本(`deflectometry`、`opsspecular` の `deflectometry`): `deflectometry_rig` / `deflectometry_screen_pattern` / `deflectometry_render`(高さ場 → 縞の鏡像。拡散成分、散乱、ガラスの裏面反射、開口積分のピント、雑音)/ `deflectometry_phase_to_slope`(絶対位相 → 法線、`match3d.normal_from_reflection`)/ `slope_to_curvature`(積分せず 1 回微分)/ `deflectometry_sensitivity`(撮る前の閉形式)。 **深さ 3 µm と 1 µm の凹み・うねり 0.8 µm・研磨ムラ 0.12 µm を仕込んだ塗装パネルで、ソフトボックスの写真の欠陥の信号は最大 0.00066(8 bit の 1 段の 0.17 倍)なのに、曲率マップの SNR は 110 と 57。勾配を積分した凹みの深さは真値と 0.5 % 以内。位相の雑音は閉形式 √(2/N)·σ/b と 1.00 倍、面の傾きの雑音は σ_u/(2d) の 0.67 倍(双線形の読み直しの √(4/9) どおり)。壊れるところ: 部品を 0.3 mm 浮かせると見かけの傾き Δz·sin θ/d(0.1 % で一致)と半径 388 m の椀が出るが凹みの深さは 0.7 % しか変わらない / 画面の距離を 2 % 間違えると深さが 2.3 % 浅い / 拡散成分 0.85 までは 1 µm の凹みが見え、0.9 で粗い縞の次数が飛び始める / 無反射コートの無いカバーガラスでは裏面の光が凹みの斜面(くさび)で逆向きに曲がり、傾きの感度が閉形式 0.246 に縮んで凹みが 1/4 の深さに見える(実測 0.246)/ 開口 8 mm では面にピントで縞の振幅が 0.60 倍、画面にピントで凹みが 0.52 倍の深さ。学習 0、較正 0、門 22 件。数字の出どころ: 合成の章の値。この PoC に縮小の版は無く、CI も同じ実行をする(2026-11-13 の作者と独立の再実行で SNR 110 / 57 を確認)。実データ(ハンマーで打った板)の章は、CI では手元の実行の記録を読む。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_phase_measuring_deflectometry.py)

- 使った Fullseye の op: `absolute_phase` · `deflectometry_phase_to_slope` · `deflectometry_render` · `deflectometry_rig` · `deflectometry_screen_pattern` · `deflectometry_sensitivity` · `fresnel_dielectric` · `integrate` · `sfp_height` · `slope_to_curvature` · `text_box` · `wrapped_phase`

</details>
</div>
</div>

<a id="d-poc-thin-film-reflectometry"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png"><img src="../articles/assets/poc/poc_thin_film_reflectometry/story.ja.gif" alt="顕微鏡写真の色から酸化膜の厚さを読む" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_thin_film_reflectometry/01_real_micrograph_thickness.png">顕微鏡写真の色から酸化膜の厚さを読む</a></div>
<p class="vbrief">シリコン上の酸化膜の厚さは、反射スペクトルの干渉縞や色から読み取れる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_thin_film_reflectometry" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 顕微鏡写真の色から酸化膜の厚さを読む">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- シリコン上の酸化膜の厚さは、反射スペクトルの干渉縞や色から読み取れる。他の研究者が公開した実物の顕微鏡写真から画素ごとに読むと、中央値は 87.4 nm だった。論文の値から求めた基準より一割ほど薄く、カメラの色の感度は分かっていない。

- Si 上の SiO₂ の膜厚を反射スペクトルの干渉縞から測る op 5 本(`filmoptics`、`opsoptics` の `film`): `multilayer_reflectance`(転送行列)/ `film_color` / `film_thickness_fft` / `film_thickness_fit` / `film_thickness_map`。膜も基板も材料表(`materials`)の鍵で引く。★主役は他人が測った実物のデータ(どちらも CC BY 4.0): Schwarz ら 2024 の顕微分光では、裸の Si の実測反射率が材料表の Si と中央値 0.4 % 差、SiO₂ の膜厚は直入射のモデルで 92.9 nm(基準 98.5 nm と −5.7 %)、残差が最小の NA 0.5 を入れると 95.8 nm(−2.7 %)。測定点の被覆率は 11 点を平均 0.6 点の誤差で読み返す。同じ試料の実物のカラー顕微鏡写真からは、裸の Si で白を合わせるだけで画素ごとの膜厚が出て中央値 87.4 nm(−11 %、カメラの分光感度は不明)。Sánchez-Arriaga ら 2023 の安価な分光器では、標準 476.3 nm が 5 本すべて 2 % 以内、198.7 nm は中央値 +6.6 % で、1 本は最良の候補が 51 nm に外れて正しい値は 2 番目の候補に残る。FFT 法は 98 nm の膜を自分で「信頼できない」と言う(下限の閉形式 554 nm)。合成の章: 1 層は Airy の式(別実装)と 3e-15、縞の本数は d·Δx と ±1、FFT の下限の閉形式 538 nm と実測 525 nm、材料の取り違え・入射角・NA の偏りは閉形式どおり。公表の色表との色相の一致は 1〜3 次で 59 %(弱い門)。模型のウェハ(彗星は縁まで半径方向、縁の盛り上がり、芯ずれの輪 —— 量は文献表に結びつけ、無いものは模型と明記)では分光 31 帯域の膜厚マップが RMS 0.17 nm、RGB は候補が複数の画素が 14 %。学習 0、門 41 件(実データの 4 つの数 87.4 nm・92.9 nm・95.8 nm・0.6 点は、物理のゆるい門とは別に、公開の桁の丸めの半分 ±0.05 で再現を門にした。実行の間の揺れは 0 と実測。2026-11-15、外部レビューの指摘で足した)。数字の出どころ: 実データ(同梱)の数字は CI の縮小の実行でも同じ値になる(2026-11-13 の作者と独立の再実行で −5.7 % と −11 % を確認)。合成の章の数は full の実行の値。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thin_film_reflectometry.py)

- 使った Fullseye の op: `annotate_colorbar` · `blackbody_spectrum` · `film_color` · `film_thickness_fft` · `film_thickness_fit` · `film_thickness_map` · `multilayer_reflectance` · `spectrum` · `text_box` · `thinning`

</details>
</div>
</div>

<a id="d-poc-registration-basin"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_registration_basin/07_real_scan_still.png"><img src="../articles/assets/poc/poc_registration_basin/story.ja.gif" alt="実物の深度では ICP の収束域が狭まる" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_registration_basin/06_real_scan_icp.mp4">実物の深度では ICP の収束域が狭まる</a></div>
<p class="vbrief">公開の実測の部品と合成の当て金で、反復最近点法が真値から始めたときと同じ行き先に戻れる初期回転の範囲を数えた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_registration_basin" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実物の深度では ICP の収束域が狭まる">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開の実測の部品と合成の当て金で、反復最近点法が真値から始めたときと同じ行き先に戻れる初期回転の範囲を数えた。数え方と乱数の種で幅があるが、成功率が半分を切る角度は全周の点より最大 31.5 度手前だった。行き先自体が真値からずれるため、これは姿勢の精度ではなく戻れる範囲の比較である。

- 公開の実測の部品(T-LESS の部品 22、構造化光センサの深度 26 フレーム、CC BY 4.0)で、反復最近点法(ICP)が『真値から始めた ICP の行き先(床)』に戻れるかを、初期回転を振って数えた。モデルの全周の点・片面の点・実測の深度を同じ判定で並べ、動画は推定中の姿勢のモデルを実機の写真に重ねる。成功率が半分を切る初期回転は、実測が全周より 7.9〜31.5 度手前(点対面。数え方 3 通り × 乱数の種 5 本の幅で、どれでも実測が狭い)。ただし実測では初め 15〜30 度でも 4〜27 % の試行が床から 3〜20 度の所で止まり(全周・片面は 0 %)、この分は戻れる範囲ではなく行き先のばらつき。20 度以上だけを失敗と数えると、片面(58.3〜66.0 度)と実測(58.3〜67.5 度)の 50 % 角は重なる。床は真値ではなく、真値から中央値 5.3 度ずれる(真値の 3 度以内に入るのは 4 %)—— 姿勢の精度ではなく、戻れる範囲の比較。細かい角度の範囲は乱数の流れで数度動く。合成の当て金では、並進ずれ 0 で 50 % を切るのは点対点 90 度・点対面 120 度。球は大域手法で 16/16 が見かけ上収束しつつ姿勢は誤り —— 残差では検出できない。数字の出どころ: 合成の数はこの PoC の実行値で、見出しの数は記録と照合する門がある。実データの数は 2026-11-15 に手元のデータで測り直して記録と一致した値で、CI はデータを持たず記録値の形だけを見る。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py)

- 使った Fullseye の op: `axes_frame` · `axes_transform` · `depth_to_points` · `estimate_normals` · `farthest_point_sampling` · `find_surface_pose` · `plot_series` · `text_box` · `ticks`

- 用語: ICP — 二つの点群で最近点対応と剛体変換の推定を交互に繰り返し、位置合わせする方法。

</details>
</div>
</div>

<a id="d-poc-hyperspectral-foreign-matter"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_hyperspectral_foreign_matter/01_real_polymer_flakes.png"><img src="../articles/assets/poc/poc_hyperspectral_foreign_matter/story.ja.gif" alt="豚バラの上の異物を近赤外の分光画像で見つける" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_hyperspectral_foreign_matter/04_real_pork_belly.png">豚バラの上の異物を近赤外の分光画像で見つける</a></div>
<p class="vbrief">公開の実画像を近赤外の分光画像として使い、豚バラの上の異物を分類した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_hyperspectral_foreign_matter" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 豚バラの上の異物を近赤外の分光画像で見つける">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開の実画像を近赤外の分光画像として使い、豚バラの上の異物を分類した。撮影を分けて画素ごとに採点すると、誤警報 1.1 % で大半を検出できた。帯域を減らすと誤警報が増え、色が同じ異物をカラーで見分けられないことは合成でだけ示した。

- 公開の実画像 2 つ(どちらも CC BY 4.0、repo には入れず取得スクリプト + キャッシュ)を Fullseye の op(`read_envi`・`spec_continuum_removal`・`spec_angle_mapper`・`spec_band_selection_fisher`)で分類し、データの正解ラベルで採点した。樹脂の破片 6 種(RODARE 3390、400〜2500 nm の分光カメラ): 連続体除去 + SAM でクラス平均の再現率 0.816(生の反射率の SAM は 0.439 —— 暗い破片は足し算のベースラインに負ける)。別の撮影の基準試料をライブラリにすると PP / PET / PE を 0.878、この PoC の材料表の物理モデルだけをライブラリにすると 0.628(当て推量 0.333)。黒い樹脂は反射率 0.03 で C-H の谷が他の 1/6。試験ヘッダの fwhm が切り出す前の450 個のまま残っていたのを fail-closed の読み手が拒否した —— 波長の札は樹脂の谷の位置で確かめ、fwhm だけ直した写しを読む。 **豚バラの上の異物 10 種(Zenodo 17242553、InGaAs ラインスキャン分光カメラ): 撮影で分けて採点(65 万画素)、SAM は AUC 0.92・誤警報 10 %、全 184 帯の LDA で検出 0.92・誤警報 1.1 %、Fisher の 6 帯で誤警報 2.1 %、3 帯では 23 % —— 合成では 3 帯で足りたのに実データでは足りない。合成(材料表の吸収帯 → Kubelka–Munk → ハロゲン × 溶融石英のレンズ × InGaAs、新 op 8 本)は壊れ方の補助: 仁と同色の異物は RGB でAUC 0.48、仁の含水率 12 % で誤排出 98 %、白板の後にランプが 200 K 下がると 49 %、カーボンブラック 1 wt % で PP と PE が 1 画素の雑音に埋もれる。合成の 1.000 と実データの 0.82〜0.92 の差が逆犯罪の大きさ。パラメータは一次情報(USGS の実測、論文、データシート)で照合し、PE の帯の強さを 2〜3 倍下げ、PET の最も深い 2 帯を足し、材料表の水の k を Segelstein 1981 に直した。数字の出どころ: 実データの数字は 2026-10-15 の手元の実行の記録値で、CI はデータを持たず記録値を印字する(2026-11-13 に手元のデータで作者と独立に再実行して一致)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_hyperspectral_foreign_matter.py)

- 使った Fullseye の op: `carbon_black_absorption` · `hyperspectral_band_weights` · `hyperspectral_capture` · `ingaas_photodiode_qe` · `kubelka_munk_reflectance` · `material_nir_absorption` · `median` · `nir_model_info` · `spectral_reflectance_from_material` · `text_box`

- 用語: SAM — 二つのスペクトルをベクトルとみなし、そのなす角で形の類似度を測る分類法で、全体の乗算には不変。

</details>
</div>
</div>

<a id="d-poc-cad-scan-deviation"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_cad_scan_deviation/01_scene.png"><img src="../articles/assets/poc/poc_cad_scan_deviation/story.ja.gif" alt="位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_cad_scan_deviation/14_align_orbit.gif">位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)</a></div>
<p class="vbrief">点群を設計形状へ合わせてから検査すると、位置合わせが偏差の一部を吸収し、外れて見える場所が移る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_cad_scan_deviation" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 位置合わせの取り方で、外れて見える場所が変わる: CAD と点群の差(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 点群を設計形状へ合わせてから検査すると、位置合わせが偏差の一部を吸収し、外れて見える場所が移る。反りを既知量で入れた部品では、真値がごく小さい中央に深さ 121 µm の読みが出た。合成の結果で、設計形状を点に置き換えて測ると欠陥のない対照でも稜線に公差外が出る。

- 解析形状の機械部品に、局所へこみ・反り・摩耗を法線方向の既知量として仕込み、既知の姿勢・雑音・欠測つきの実測点群を合成した。合わせてから符号付き偏差と公差外面積を測ると、局所へこみの読みは 3.7 % しか薄まらないのに、真値が 1.2 µm しかない部品中央に深さ 121 µm の存在しないへこみが出る(閉形式の予測 -120 µm)。 **消えるか化けるかは剛体 6 自由度が吸える偏差場に似ているかどうかで決まり、稜線では最近傍が隣の面へ飛んで、欠陥ゼロの対照でも 66.5 mm^2 の偽の公差外領域が出た。数字の出どころ: 合成の値で、この PoC に縮小の版は無く CI も同じ実行をする(2026-11-13 の作者と独立の再実行で −121.1 µm と 66.5 mm^2 を確認)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cad_scan_deviation.py)

- 使った Fullseye の op: `box_sdf` · `chamfer_distance` · `color_bar` · `esdf` · `estimate_normals` · `estimate_oriented_normals` · `face_areas` · `gicp` · `hausdorff_distance` · `icp_point2plane` · `icp_point2point_3d` · `query_distance` · `register_fpfh` · `sphere_sdf` · `text_box` · `voxel_grid_downsample`

</details>
</div>
</div>

<a id="d-poc-fourier-ptychography"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png"><img src="../articles/assets/poc/poc_fourier_ptychography/story.ja.gif" alt="4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_fourier_ptychography/01_usaf_4x_fp_20x.png">4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)</a></div>
<p class="vbrief">低倍率の対物レンズは視野が広い代わりに、細かいところが見えない。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_fourier_ptychography" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 4 倍の対物で、単色の平行光で照らした 20 倍と同じ細かさ(フーリエ・タイコグラフィ、合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 低倍率の対物レンズは視野が広い代わりに、細かいところが見えない。合成のチャートで、照明の角度を変えて撮った像を周波数空間でつなぎ直すと、単色の平行光で照らした 20 倍の対物と同じ要素まで分解した。普通の照明の同じ対物にはまだ届かず、照明の重なりが足りない条件では答えを出さずに拒否する。

- 合成の場面(R 章のほかは `fp_capture` が撮った合成のチャート)で、低倍率の対物と LED アレイで照明の角度を変えて撮った像の組を周波数空間でつなぎ、分解能と位相を反復の位相回復(収束型の演算)で得る。op 6 本(`fourierptycho`、`opsoptics` の `fpm`): `fp_design`(合成 NA・遮断周期・隣り合う瞳の重なり率・LED の数・画素の標本化・境の LED を撮る前に)/ `fp_usaf_target` / `fp_capture`(斜めの平面波 → 瞳 → 強度、雑音・収差・LED アレイのずれ・反射型の高さ)/ `fp_stack_from_images`(実データの入口)/ `fp_reconstruct`(逐次の位相回復 + 瞳の同時推定 + LED の位置の補正。収束の履歴・止めた理由・合成 NA を返し、収束しなければ拒否)/ `fp_element_contrast`(USAF の要素ごとの3 本の棒の変調)。4 倍 / NA 0.1・LED 13 × 13 で合成 NA 0.424、4 倍の 1 枚は G7 E4(5.53 µm、閉形式 λ/NA 5.32 µm)まで、FP は G9 E5(1.22 µm、閉形式 1.25 µm)まで分解し、単色の平行光で照らした 20 倍 / NA 0.40(`coherent_image`)と同じ要素。★比べる相手を普通の照明(インコヒーレント、`pupil_blur`)にして強度で読むと、20 倍 / NA 0.40 は G9 E6(1.06 µm、チャートで最も細かい要素)まで分解して FP(強度で読んでも G9 E5)より細かく、4 倍は G8 E2(3.49 µm)なので、普通の照明どうしの改善は 2.9 倍(単色の平行光どうしでは 4.5 倍)。視野の利点は閉形式の上の話で、図には描いていない(同じカメラなら 20 倍の視野の面積は 4 倍の 1/25)。位相だけの物体は帯域制限した真値と rms 0.13 rad、反射型の 20〜40 nm の段差は rms 4.0 nm。重なりを 64 → 7 % に下げると、43 % 以上は収束、32 % 以下は「2 本の初期値が別の答えに着いた」か回数切れで拒否。2 本の初期値の差は重なりに対して段差ではなく坂で増え(64 % で 0.041、7 % で 0.171)、収束の判定のしきい値 0.08 はこの掃引の 39 % と 32 % の間に置いたものなので、境が公表の下限 35 % を挟むのは公表値の独立の確認ではない。★残差だけでは見抜けない(重なり 18 % の残差は 64 % より小さい)。瞳の同時推定は収差 rms 0.12 波を 0.005 波まで戻す。LED アレイのずれ (0.6, −0.4) mm・1°・1.5 mm は (0.62, −0.36) mm・0.93°・1.25 mm と読み戻すが、補正後の復元は位相が 2 本の初期値で 0.189 食い違い、`fp_reconstruct` 自身の門で拒否される(振幅だけなら 0.047 で一致)。★k の符号の反転は位相の符号が反転した像に着き、残差は同じ(強度では区別できない)。実データ(公開の USAF の FP データ、2 倍 / NA 0.1。GPL 2.0 のため repo に入れず、データが手元にあるときの full だけで走り、CI では走らない)では、公表の装置の値からの閉形式の遮断周期 1.60 µm に対し G9 E3(1.55 µm)まで分解した(生の 1 枚は G7 E3、6.20 µm)。ただしこれは手元の 1 回の実行で、要素の位置は復元の図から手で読み、G9 E3 の変調(縦横の小さい方)0.12 はしきい値 0.1 に近い。 **数字の出どころ: 合成の章は full の実行の値。CI の縮小の実行(格子 256 画素、要素と掃引の点が少ない)では、4 倍の 1 枚が G7 E5(4.96 µm)、位相の誤差が 0.11 rad、LED の読み戻しが (0.60, −0.40) mm・1.04°・1.31 mm(位相の食い違い 0.145 で拒否)になる。見出しの数は記録と照合する門がある。学習 0、較正 0、門 33 件(実データがあるときは +4)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fourier_ptychography.py)

- 使った Fullseye の op: `coherent_image` · `fp_capture` · `fp_design` · `fp_element_contrast` · `fp_reconstruct` · `fp_stack_from_images` · `fp_usaf_target` · `pupil_blur`

</details>
</div>
</div>

<a id="d-poc-itof-multifreq"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_itof_multifreq/01_warehouse_unwrap.png"><img src="../articles/assets/poc/poc_itof_multifreq/story.ja.gif" alt="間接 ToF の距離はどこで壊れるか(合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_itof_multifreq/12_public_raw_unwrap.png">間接 ToF の距離はどこで壊れるか(合成)</a></div>
<p class="vbrief">間接 ToF は、変調した光が戻るまでの位相のずれから距離を測る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_itof_multifreq" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 間接 ToF の距離はどこで壊れるか(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 間接 ToF は、変調した光が戻るまでの位相のずれから距離を測る。合成の信号では、周波数を組み合わせると 18.7 m まで距離を一意に読める。多重反射や物の縁では、警告なしに距離が飛ぶ。

- 光を変調して戻り光との相関を 4 段の位相で測る間接 ToF(位相方式)を、生信号から距離まで通し、壊れる所まで測る。新 op 8 本(`itof`、`opsoptics` の `itof`): `itof_capture`(距離の図 → 周波数ごと 4 段のバケット、ショット雑音・背景光・余分な経路・画素の開口での混合)/ `itof_phase_amplitude` / `itof_noise_budget` / `itof_unwrap_multifreq`(次数の仮説を全部試す最尤の復号・`residue_crt`・2 周波のうなり)/ `itof_unwrap_error_rate` / `itof_multipath_separate`(等間隔の多周波の行列ペンシル)/ `itof_flying_pixel_mask` / `itof_wiggling_correct`。σ_d は SNR ≥ 3 の 11 条件で閉形式 c/(4πf)·√((B+σ_r²)/2)/A の 0.999〜1.029 倍、Lange の式とも一致。16/80/120 MHz の組は 18.7 m まで一意で、次数の誤りは σ_φ = 0.33 rad で 0.116(和集合の上界 0.132)。★同じ生信号で `residue_crt` は 0.1161 —— Wang–Xia の錨の選び方(雑音の分散が最小の帯)で最尤と同等(16 MHz を常に錨にしていた修正前は 0.556)。80/100/120 MHz の組では 7.5 m より奥の棚が何の警告も無く手前に折り返す。包装フィルムの奥の箱は 1 周波で手前に引かれ(`lighttransport.tof_multipath_phase` と一致)、20〜160 MHz の 8 周波の行列ペンシルは間隔 0.8 m で全画素を 2 cm 以内に戻すが 0.2 m 以下は分けられない。部屋の隅は全面で 8〜99 mm 奥へ伸び、輸送行列の 1 回反射と 1e-15 m で一致。箱の縁で宙に浮いた画素の 97 % に印をつけ、段差の無い画素を消すのは 0.03 %。矩形波の周期誤差 ±84.8 mm は閉形式 atan(u/(1−u)) と一致し、模型の逆引きで雑音の床(2.1 mm)まで下がる。太陽光が信号の 50 倍だと 12 m 以遠の次数の誤りが 12 % → 93 %。同じ卓上の場面を直接 ToF で撮ると縁は浮かず、フィルムの下もずれない。 **公開の実機の生データ(3 周波 × 3 段、Lawin・Forssén・Ovrén、ECCV 2016、Zenodo、CC BY 4.0)では、真値に対する 30 cm 以上の飛びが最尤 0.131・`residue_crt` 0.131(10 枚の平均、修正前は 0.293)、margin で際どい画素を捨てると 68 % を残して 0.020。学習 0、較正は周期誤差の 16 点と実データの左半分だけ、門 30 件。数字の出どころ: 実データ(公開の生データ)の数字は PoC の説明文に書かれた手元の実行の記録で、CI はデータを取得せず、2026-11-13 の確認でもデータが無く確かめていない。合成の章は CI と同じ縮小の実行で門 27 件が通った(2026-11-13)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_itof_multifreq.py)

- 使った Fullseye の op: `itof_noise_budget` · `itof_unwrap_error_rate` · `itof_capture` · `itof_phase_amplitude` · `itof_unwrap_multifreq` · `tof_multipath_phase` · `itof_multipath_separate` · `groove_profile` · `transport_matrix_radiosity` · `form_factors_2d` · `tof_transport_depth` · `itof_flying_pixel_mask` · `itof_wiggling_correct` · `dtof_cube_simulate` · `dtof_cube_depth` · `apply_cmap` · `render_points_frame` · `annotate_figure_grid`

</details>
</div>
</div>

<a id="d-poc-telecentric-metrology"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../articles/assets/poc/poc_telecentric_metrology/story.ja.gif" alt="公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png">公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致</a></div>
<p class="vbrief">段差のある部品を一枚の画像で測ると、普通のレンズでは近い面ほど大きく写る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_telecentric_metrology" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開のテレセン実画像で倍率を測り、論文の値と論文自身のばらつきの内で一致">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 段差のある部品を一枚の画像で測ると、普通のレンズでは近い面ほど大きく写る。論文で公開されたテレセントリックレンズの実画像から測った倍率は論文の値と合ったが、論文自身の値が ±0.25 % 散るので、それより細かい一致とは読まない。傾いた板の同心円の中心がずれないことが、その証拠になる。

- 主役は実画像: 論文(Stark ほか, Sci. Rep. 15, 28690, 2025、CC BY 4.0)のテレセン生画像を Fullseye の計測 op で測り、論文の値と突き合わせる。29.5° 傾いたアライメント板(円の間隔 1 mm)の 8 本のリングを、放射状の測定線(`measure_pos`)で取った線の中心へ「中心と形を共有する楕円の族」で当てると、長軸の伸びは 252.13 ± 0.04 px/mm(± は当てはめの統計誤差だけ)で論文の K1 = 252.0 px/mm と +0.05 %(論文自身の K1・K2 が ±0.25 % 散っているので、それより細かい一致とは読まない。板の間隔 1 mm は公称値)。当てた楕円が線の中心に乗っていることは、測定線と独立の読み(楕円の法線に沿った明るさの断面の半値中点)でも数えた: リングごとの中央値で最大 0.99 px(最も外のリングの長半径の 0.046 %、線の半値幅は 30〜45 px)。この 0.046 % は +0.05 % の一致と同じ桁の系統差で、± 0.04 には入っていない。線が影に入る境や画像の端では局所的に最大 8.5 px 外れ、縮めた図で楕円が線の縁に寄って見えるのはそういう所(2026-11-13、作者と独立の検証の指摘を数で切り分けた)。★テレセンの証拠: 傾いた板の同心円の中心は r² に比例してずれない(β = 0.0035 ± 0.0034 px/mm²。同じ板を通常 f=25 で写すと 1.40 で、外側のリングの中心が 101 px ずれる)—— 入射瞳は 10.5 m より遠い。★リングごとに自由な楕円を当てると、影で弧が 36〜180° しか見えない外側のリングの長半径が外挿で狂う(弧 36° のリングで 768 px、正しくは 2142 px)。★樹脂の 3D プリント球(公称半径 2.5 mm)は輪郭の閾値で半径が 8 % 動き、真値にならない(2.400 / 2.452 mm。論文の計量級の球の生画像は公開データに無い)。以下は合成の章で、失敗条件を掃引する補助。ダイのボンディングやコネクタのピンは、高さの違う面の寸法を 1 枚の画像で測る。通常のレンズは近い面ほど大きく写すので段差の上と下で同じ寸法が違って写り、テレセントリックレンズは絞りを焦点に置いて主光線を光軸に平行にしてこれを消す。新 op 7 本(`telecentric`、`opsoptics` の `telecentric`): `telecentric_lens`(同じ BK7 相当の単レンズ f = 100 mm の絞りの位置だけを変えた通常 / 物体側 / 両側テレセン)/ `chief_ray_angle`(光線を入射瞳でなく絞りへ Newton 法で狙うので、入射瞳が無限遠でも動く —— `raytrace.chief_ray` はここで止まる)/ `magnification_vs_depth` / `telecentricity_error` / `defocus_spot_vs_depth` / `vignetting_vs_field` / `lens_equivalent_pinhole`(入射瞳に置いた `render3d` のピンホール)。像面を固定して物体を +5 mm 近づけると、作動距離 75 mm の FA レンズ(f = 25 mm)は倍率 +6.9 %、通常 f = 100 mm は +1.7 %、テレセンは −0.013 % で、実光線は閉形式 L/(L − Δz) と 7e-5 で一致する。オートフォーカスで合わせ直しても m = −f/(s − f) で +2.6 % 動き、戻らない。ピン(高さ 5 mm)・電極つきのダイ・穴(深さ 5 mm)を 3 種のレンズで描くと、FA レンズは画像から測ったピン上面の径を 6.9 % 大きく読み(閉形式と 7e-4)、ワークが 6 mm 上下すると読みが 8.6 % 動き、穴の内壁が 2,053 画素見えて底が 0.948 しか見えない(円の重なりの閉形式 0.949)。両側テレセンでは底が全部見え、内壁は 0 画素。部品はアルミの治具プレート・金めっきのピン・黒い樹脂モールドと銀色のリードの質感で描き(metalfinish の削り目と金属の複素屈折率の色、surfacelib の上塗り、影と AO)、照明を同軸落射・ドーム・低角リングに変えても、描いた画像から円の計測モデル(metrology)で測ったピン上面の径は閉形式と 0.33 % 以内、6 mm の上下で通常 f=25 は +8.3〜8.4 %、両側テレセンは ±0.16 % 以内。★物体で 47 µm/画素に粗くすると低角リングでは 2 % 外れた(暗視野で上面の縁が弱い)。★テレセンでも残る: 単レンズは瞳の球面収差で物高 8 mm のテレセン度が 0.05°(h³ で育つ)、物体側テレセンの歪曲は 3 %(両側の対称な配置では 0.005 %)。絞りのずれ δ は Newton の式で入射瞳を −f²/δ に動かし、物高 0.5 mm では閉形式と 0.04 %、8 mm では 11.8 % 大きい。テレセン度 0.1° が残ると段差 5 mm で 9.2 µm ずれる(閉形式 8.7 µm)。視野は前玉で決まり、50 % 点 11.6 mm は近軸の閉形式 12.4 mm より 0.8 mm 手前(瞳収差で光束が外へずれて太る)。ぼけの RMS の傾きは \|m\|·NA/√2 と 0.5 % 以内で、22 µm を回折で潰さない NA 0.033 では被写界深度は 0.68 mm が上限。 **第二の実装として OSS の optiland(MIT)と主光線の像の高さが 9e-8 mm で一致(屈折率は同じ公開の硝材カタログの係数なので、見ているのは光線追跡と狙いの実装)。学習 0、較正 0、門 31 件。数字の出どころ: 実画像の数字は取得した画像(キャッシュ)での実行の値で、ネットの無い CI は記録値を印字する(2026-11-13 にキャッシュの画像で作者と独立に再実行して 252.13 px/mm を確認)。合成の章の数は full の実行の値。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_telecentric_metrology.py)

- 使った Fullseye の op: `add_metrology_object_circle_measure` · `annotate_scale_bar` · `apply_metrology_model` · `blast_normals` · `cast_shadow` · `chief_ray` · `chief_ray_angle` · `clearcoat_shade` · `create_metrology_model` · `defocus_spot_vs_depth` · `finish_shade` · `gen_measure_rectangle2` · `glass_catalog` · `lens_equivalent_pinhole` · `lens_system` · `magnification_vs_depth` · `measure_pos` · `metal_mirror_rgb` · `micro_normals` · `paraxial_trace` · `telecentric_lens` · `telecentricity_error` · `text_box` · `tonemap_reinhard` · `trace_rays` · `vignetting_vs_field`

</details>
</div>
</div>

<a id="d-poc-virtual-sem-kv-cd-bse"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png"><img src="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/story.ja.gif" alt="仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_virtual_sem_kv_cd_bse/05_sem_same_part_3kv_3detectors.png">仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)</a></div>
<p class="vbrief">SEM の像は表面の写真ではなく、固体の中で散乱した電子のうち外へ出てきたものの集計である。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_virtual_sem_kv_cd_bse" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 仮想 SEM: 加速電圧で像が変わる(模型を実測の反射電子の量で採点)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- SEM の像は表面の写真ではなく、固体の中で散乱した電子のうち外へ出てきたものの集計である。電子を一つずつ追う模型を組み、反射電子の量を 7 元素の実測データベースと照合した。線幅の真値つきの実画像は無く、加速電圧で線幅の読みが変わるという結果は模型の中の話である。

- 走査電子顕微鏡(SEM)の像は表面の写真ではなく、固体の中で散乱する一次電子の**相互作用の体積**から何が出てきたかの集計である。新 op 8 本(`sem_electron_mc` / `sem_yield_curve` / `sem_se_universal_curve` / `sem_line_profile` / `sem_cd_measure` / `sem_image` / `sem_charging_series` / `sem_se_escape_fraction`)と材料表の `material_electron_properties` で、一次電子を 1 個ずつ追うモンテカルロ(Joy の単散乱、弾性散乱は Browning 1994 の Mott 近似、阻止能は Joy-Luo)を組み、反射電子係数 η・到達深さ・二次電子の収率の形の 3 段を外の値(実測のデータベース・経験式・普遍曲線)で採点した。線幅・W のコントラスト・帯電の段には外の真値が無く、模型の中の結果である(帯電の電位は閉形式との一致で実測ではない。主の結果の 1 kV は η も門にしていない。2026-11-15、外部レビューの指摘で「各段を外の実測値で採点」を改めた)。反射電子係数 η は 7 元素(C〜Au)× 5/10/20/30 keV の全部が Joy のデータベースの実測の幅に余裕を足した門(余裕は絶対 0.04 と、相対 11 % + モンテカルロの統計誤差の 3σ の小さい方。C の 5 keV で ±0.021。それまでは全元素 ±0.04 で、C には緩かった)に入り、遮蔽ラザフォードに戻すと W・Au で外れる。最大の到達深さは Kanaya-Okayama の 0.83〜1.04 倍、深さは E^1.75(Si)/ E^1.52(Au)で伸びる(KO は 1.67)。二次電子の収率の形は C〜Ag の 5 元素で Lin & Joy 2005 の普遍曲線に RMS ≤ 0.076、Emax は表の −4〜+7 %(合わせていない)。W・Au は裾が厚く合わない(SE2 が主、未解決)。★ユーザーの見立て「Si の上の W は SE では見えず、反射電子の Z コントラストで浮かぶ」は条件つきで当たった: 段差の無い W を 1 kV で見たときだけ(SE +5 ± 1 %、反射電子 +85 ± 10 %。種 8 本の平均 ± 標準偏差)。5 kV では SE も +80 % —— 反射電子が表面を抜けるときに作る SE2 が Z を運ぶ。深さ 150 nm に埋もれた W は 1 kV では反射電子でも +3 %、20 kV で +154 %(情報深さ)。CD-SEM では PMMA の線(底辺 40 nm)を側壁 88 度で測ると、しきい値法の線幅が 1 kV 39.03 ± 0.10 nm / 20 kV 39.89 ± 0.03 nm(差 0.86 ± 0.04 nm)―― 低加速は側壁の上寄り(0.35 ± 0.04)、高加速は根元(0.04 ± 0.01)を測る(種 8 本の平均 ± 標準偏差、差は ± 標準誤差。8 本の全部で 1 kV が上)。ただし側壁 80 度では差が小さく向きも逆(測った高さ 0.15 対 0.20、差 −0.05、標準誤差は 0.005 未満で 8 本とも逆)で、「低加速ほど上を測る」は一般則ではない。★モンテカルロの統計誤差は 2026-11-13 に足した(作者と独立の検証の指摘): それまでは種 1 つの 1 回の値で、縮小と full で差が 1.1 ↔ 0.8 nm、測った高さが 0.41 ↔ 0.33 と動いていた。縮小版(点あたり 250 電子、種 4 本)では差 1.01 ± 0.16 nm。図の 2 つの表(線幅の表・埋もれた W の表)は、種を替えた 8 本のうちの 1 本の値のまま(88 度の線幅 39.1 / 39.9 nm、表面の W の 1 kV の反射電子 +96 %)で、平均ではない。垂直の側壁はどの電圧でも太く測る(+0.3〜+1.0 nm)。帯電は、η + δ > 1 の 0.5 kV で正に溜まって暗くなり、η + δ·F(V*) = 1 を二分法で別に解いた電位に 2e-15 V で止まる。20 kV は負に溜まり続けて明るくなる(現象論)。途中で見つけた欠陥も残す: 自由行程を出発点の材料で引いたまま材料の境界を素通りしていて、0.01 nm の Si のキャップで W の η が 0.425 → 0.329 に跳んでいた(境界で歩を切って直し、回帰の門にした)。実画像の章は未実施(線幅の真値つきの CC BY の CD-SEM 像が見つからない)。★数字の出どころ: full の実行(種 8 本、点あたり 900 電子)の値。CI の縮小の実行は種 4 本・点あたり 250 電子で、値が少し動く(例: 側壁 88 度の線幅 1 kV 39.02 ± 0.27 / 20 kV 40.03 ± 0.19 nm)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_virtual_sem_kv_cd_bse.py)

- 使った Fullseye の op: `material_electron_properties` · `sem_cd_measure` · `sem_charging_series` · `sem_electron_mc` · `sem_image` · `sem_line_profile` · `sem_se_escape_fraction` · `sem_se_universal_curve` · `sem_yield_curve` · `threshold`

</details>
</div>
</div>

<a id="d-poc-real-tum-rgbd-slam"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png"><img src="../articles/assets/poc/poc_real_tum_rgbd_slam/story.ja.gif" alt="公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_real_tum_rgbd_slam/02_trajectory.png">公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)</a></div>
<p class="vbrief">机の上を撮った公開データのひと続きの深度画像で、隣り合う画像の位置合わせをモーションキャプチャの真値と比べた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_tum_rgbd_slam" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 公開の実測 RGB-D で隣り合う画像の位置合わせを採点する ―― 等速の予測に対する誤差の比は 0.45〜0.82(分割で選ばれる外れの捨て方しだい、1 系列 32 枚)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 机の上を撮った公開データのひと続きの深度画像で、隣り合う画像の位置合わせをモーションキャプチャの真値と比べた。合わせないときより誤差は減ったが、等速の予測と比べた良さは、外れた対応の捨て方と 8 通りの画像の分け方で大きく変わった。小さな窓の平面の残差は距離とともに増えたが、距離の二乗かどうかは決められなかった。

- ミュンヘン工科大学(TUM)が公開した実測の RGB-D データ(`freiburg1_xyz`、Kinect で机の上を撮影、CC BY 4.0、Sturm・Engelhard・Endres・Burgard・Cremers、IROS 2012)から、798 枚の深度の 5 枚おき 32 枚(約 5 秒、3.9 MB)を配布されたバイト列のまま同梱し(SHA-256 固定)、真値を 2 つ外から取って採点した。★軌跡(モーションキャプチャの真値): `depth_to_organized_points`・`normals_from_depth`・`occlusion_edges` で点群と法線にし、隣り合う 2 枚 31 組を `icp_point2plane` で合わせて相対姿勢を出し、真値との差を RPE、鎖にした位置を剛体整列した差を ATE で採点した。★基準は 3 つ。「合わせない」(単位行列)は最弱で、RPE は真値の動きの大きさそのもの、ATE は経路の広がりにすぎない(真値の平均の動きを毎回足すだけの鎖も 155.7 mm)。そこで等速(直前の組の真値の相対姿勢をそのまま使う oracle)を足した。ICP の `trim`(遠い対応を捨てる割合)の候補は None / 0.1 / 0.2 / 0.3 で、前半 15 組で選び(0.2)、後半 16 組で採点した: 並進の RPE は 26.2 mm 対 合わせない 62.8 mm(比 0.42)、回転は 1.61° 対 3.69°。ただしこの比は精度が低い: 後半の二乗和の 94 % は分割の直後の 3 組(組 16〜18)で、除くと 7.4 mm(中央値 7.9 mm)、組の復元抽出による比の 95 % 区間は 0.12〜0.67。等速との比較(組 1〜30): 等速 23.8 mm、ICP(trim 0.2)19.6 mm(0.82 倍、ほぼ同じ)、trim 0.1 は 10.7 mm、既定(trim なし)36.7 mm、合わせない 60.4 mm。ATE は ICP 29.0 mm、等速の鎖 59.4 mm、合わせない 155.9 mm(経路長 1.77 m、最終のドリフト 39.3 mm)。★選択は分割しだい: 後半だけなら trim 0.1 が 13.4 mm で最良、前半で選んだ 0.2 は 26.2 mm。分割を 8 通りにすると、合わせないとの比は 前半→後半 0.42(trim 0.2)/ 後半→前半 0.11 / 偶数→奇数 0.22 / 奇数→偶数 0.12 / 4 分割の 1〜4 番目を採点 0.10・0.27・0.14・0.13(この 7 通りはどれも trim 0.1)で、本文の分割が最悪(全部の値は分割の表の図)。★見出しの数字は分割に依る: 「比 0.42」と「等速の 0.82 倍(ほぼ同じ)」は、前半→後半の 1 回の分割で trim 0.2 が選ばれた結果。ほかの 7 通りで選ばれる trim 0.1 なら、組 1〜30 で等速の 0.45 倍(10.7 mm 対 23.8 mm)。全 31 組では 0.1 が 10.6 mm、0.2 が 19.3 mm。内部パラメータを ROS の既定から IR の公称値に替えても全組の RPE は 19.3 mm → 19.7 mm。★窓の残差(雑音の測定ではない): 24×24 画素の窓 6,736 個の平面当てはめ残差(`fit_plane_3d`、深度方向)の距離区間ごとの中央値は、Z 0.66 / 0.80 / 0.98 / 1.19 / 1.42 / 1.73 / 2.86 m で 1.40 / 1.75 / 2.46 / 3.48 / 3.53 / 3.62 / 13.26 mm と単調に増えた。これはセンサの雑音に、視差の量子化・窓の中の面の凹凸・窓の広さ(窓は遠いほど広い)が混ざった量で、Khoshelham & Elberink 2012 の式 (7) の Z² の形を支持も反証もしない。2 m 以下の対数の傾きは窓と区間の取り方で 0.90〜1.31(24 画素・標準の区間で 1.07、全区間で 1.41)。同梱の深度の値から推定した視差の格子(刻み 0.00288 /m、整列度 0.65)で雑音ゼロの傾いた平面を量子化すると窓残差は傾き 1.99 で増え、1.4 m 以遠の実測の 59〜88 % を量子化だけで説明する(近い側は 30〜44 %)。窓を 12 / 24 / 48 画素にすると Z 1 m の中央値は 1.77 / 2.46 / 5.22 mm と変わり、窓によらないセンサの雑音だけの量ではない。推定器の検算: 量子化(1/5000 m)だけの傾いた平面で 0.052 mm、足した雑音 3 mm は 2.98 mm で返った。画像全体から `plane_segmentation` + `euclidean_cluster` で取った大きな面の残差は、Z 0.9〜1.1 m で 8.77 mm(53 面)と同じ距離の窓(2.46 mm)の 3.6 倍で、机の上の凹凸と面の取り方を含む。論文の本文の係数 \|m/(f b)\| = 2.85e-5 と視差の雑音 1/2 画素は本文のとおりだが、係数の単位が本文から確認できなかったので絶対値は未確認とし、門には使っていない。★門は 21 本(0 だらけ・NaN・形違いの深度は拒否、有効画素 71〜77 %、点の数の下限、真値の標本間隔、実データを読んだ印)で、結果を見てから置いた。うち 6 本は最弱の基準(合わせない)と比べるだけの、通って当然の弱い門。窓の「単調に増える」「遠い側が近い側の 1.5 倍以上」は Z でも Z² でも通り、Z² を排除できる門ではない。限界: 密な深度の真値が無く深度の絶対誤差は測れない・標本は 1 系列 32 枚・公開された SLAM 手法との直接対決はしない・真値の姿勢と深度カメラの外部パラメータは補正していない・trim は分割しだいで選択が変わる・RPE の間隔は約 0.17 秒(TUM 標準の 1 秒ではない)・fr1/xyz で既発表の手法の RPE の値とは桁も比べていない(間隔と 5 枚おきの標本が TUM の評価の作法と違い、そのままは並べられない)。★数字の出どころ: 同梱の 32 枚での実行で、CI の縮小の実行も full も同じ値を出す(処理時間だけが違う)。合わせないに対する比の 0.10〜0.42 は分割 8 通りの範囲、0.12〜0.67 は前半→後半の分割での比の 95 % ブートストラップ区間で、別の量。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_tum_rgbd_slam.py)

- 使った Fullseye の op: `depth_to_organized_points` · `normals_from_depth` · `occlusion_edges` · `icp_point2plane` · `fit_plane_3d` · `plane_segmentation` · `euclidean_cluster`

</details>
</div>
</div>

<a id="d-poc-good-sample-variation-model"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_good_sample_variation_model/01_band_width_alignment.png"><img src="../articles/assets/poc/poc_good_sample_variation_model/story.ja.gif" alt="良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_good_sample_variation_model/04_visa_explanation.png">良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない</a></div>
<p class="vbrief">良品を何枚も撮り、画素ごとのいつものばらつきから外れた所を欠陥とするのは、外観検査の古典的な方法である。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_good_sample_variation_model" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 良品のばらつきで欠陥を探す: 実画像では誤検出率が守られない">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 良品を何枚も撮り、画素ごとのいつものばらつきから外れた所を欠陥とするのは、外観検査の古典的な方法である。誤検出率を先に宣言して帯の幅を決めるようにし、公開の実画像 200 枚で採点した。位置合わせの有無が良品の枚数より効く一方、宣言した誤検出率は実画像では守られなかった。

- 外観検査の古典「良品を何枚も撮り、画素ごとにいつもの値とばらつきを覚え、外れた画素を欠陥とする」を、帯の幅を手で決めず、1 画素あたりの誤検出率を宣言して決める op 族にした(新 op 5 本 varmodel_* と、方法に依存しない評価の物差し anomeval 4 本)。正規の良品なら新しい 1 枚の偏差は t 分布の予測区間に従うので、帯の幅は閉形式で出る。合成の良品で数えた誤検出率は、画素ごとの標準偏差・全画素で 1 つの分散・経験ベイズの縮小(Smyth 2004)・中央値と MAD の 4 種とも宣言の二項 4σ の帯に入り、画素ごとに雑音が違うのに 1 つの分散を使うと外れる。良品 5 枚では標準偏差の帯の幅は 9.4 倍(t₄ の裾)になり、縮小すると 5.0 倍、5σ の傷の検出率は 0.13 → 0.52。1〜2 px ずれた良品群は拒否され、無理に通すと縁の上の帯が 22 倍に太って縁の上の傷を 1 つも見つけない。並進を 1/20 px で測って Fourier シフトで合わせると 1.07 倍に戻る。3 枚に同じ傷のある「良品」群では標準偏差は傷を見逃し(0.00)、中央値と MAD は見つける(0.98)。公開実データ VisA pcb1(CC BY 4.0、試験 200 枚)では、合わせた帯の画素 AUROC 0.808・AUPRO 0.678 に対し、合わせない帯は 0.705・0.460。ゴールデン比較は画素 AUROC 0.826 と上回るが、欠陥を 1 つずつ数える AUPRO は 0.519 で下回る。 **宣言 1e-3 の誤検出率は実画像では 3.8 % で守られず、学習に使わなかった良品で帯を測り直しても 2.4 % —— 並進で取れない撮影の違いが残る。確率的なテクスチャ(DAGM 2007、CC BY 4.0)は平均像に構造が無く、位置合わせは「測れない」と報告され、検出は偶然並み(画素 AUROC 0.465)。この方法が効く所と効かない所の両方を数で示した。数字の出どころ: 実データ(VisA・DAGM)の数字は 2026-10-18 の手元の実行の記録値で、CI はデータを持たず合成の章だけを回して記録値を印字する(2026-11-13 に手元のデータで作者と独立に再実行し、良品 5・20 枚の行まで一致)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_good_sample_variation_model.py)

- 使った Fullseye の op: `anomaly_image_auroc` · `anomaly_pixel_auroc` · `anomaly_pro` · `anomaly_region_overlap` · `dc_rpca_sparse` · `varmodel_alignment` · `varmodel_calibrate` · `varmodel_fit` · `varmodel_score`

</details>
</div>
</div>

<a id="d-poc-real-walnut-cbct"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../articles/assets/poc/poc_real_walnut_cbct/story.ja.gif" alt="実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png">実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる</a></div>
<p class="vbrief">公開されている実測のコーンビーム CT(クルミ)を、FDK と反復法で再構成した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_walnut_cbct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実測 CT: 縦ずれを無視すると別の断面を再構成してしまい、その誤りは外の参照で初めて分かる">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開されている実測のコーンビーム CT(クルミ)を、FDK と反復法で再構成した。投影 300 枚を使い配布元の参照で採点すると、縦ずれを無視した再構成は別の断面を作ることになり、参照から遠くなる。そのデータ自体に矛盾は無いので再投影の残差は変わらず、これは作りの上で当然である。

- 公開されている実測のコーンビーム CT(Der Sarkissian ほか 2019、クルミ 1 個、CC BY 4.0)を、Fullseye の撮影モードの op で再構成し、FDK と 3 つの反復法(SIRT・OS-SART・全変動 TV)を、配布元が 3 つの軌道すべてから作った参照と比べた。使ったのは中段の軌道の投影 1200 枚のうち 300 枚(1.2° 刻み)で、検出器は 6 × 6(中央面)/ 8 × 8(3-D)に束ね、取得道具が 6 GB の zip から必要な要素だけを Range 要求で取り出す(1309 要素、SHA-256 の一覧で固定)。★幾何: 配布元のベクトル 300 本を `ct_scan_geometry` の円軌道に読み替えると、SOD・SDD は装置の設定ファイルと一致し、円軌道で表せない 2 つ(検出器の面内回転 0.50°、縦のずれ 7.2 画素)は投影を `warp_parametric` で引き直して消した。★中央面: 全 300 枚の FDK は参照と RMSE 0.0023 /mm・SSIM 0.94、配布元の FDK(ASTRA、1200 枚)とは SSIM 0.96・平均の比 0.9988。配布元の FDK と参照の差 0.0009 より大きい分の大半は粗い格子(0.1 mm で作り直して箱平均すると 0.0013)。25 枚では FDK 0.0126 / SIRT 0.0056 / OS-SART 0.0055 / TV 0.0045 で、TV が最も持ちこたえる(重み 1e-05 と反復の回数 SIRT 400・OS-SART 60・TV 150 は参照を見ず、使わなかった投影への再投影誤差で選んだ)。90° の限られた角度ではどれも 300 枚の FDK の 4 倍以上悪く(TV 0.0107)、TV は平らな塊で欠けた向きを埋めるが形は参照と違う。★3-D: Fullseye の FDK と ASTRA の FDK は相関 0.9946。両方とも中央面から下端へ向かって同じだけ崩れる(中央 0.0026 → 下端 0.0101、ASTRA 0.0008 → 0.0099)。円軌道は中央面の外を測り切らない(Tuy の条件)。★幾何の取り違え: 隣接の恒等式 <Ax,y> = <x,Aᵀy> はこの装置の幾何で 1e-15 まで成り立つが、それは射影の対が整合していることしか言わない(A と Aᵀ の幾何を食い違わせると 1.1)。縦ずれを無視すると検出器の別の行、つまり回転中心で約 0.36 mm 離れた面を再構成することになり、参照との RMSE は 0.0060 に悪化する(別の面を比べた差)。その行のデータはそれ自体に矛盾が無いので、再投影の残差は 0.0850 と正しい幾何の 0.0870 と変わらない —— 作りの上で必ず起きることで、発見ではない(門も主張の検査ではなく健全性の確認として数える)。再投影の残差はどの面を再構成したかを教えないので、外の参照が要る。正しい幾何でも再投影の相対残差は 0.087 と大きく、内訳(束ね・ビーム硬化・散乱など)は切り分けていない。横に 0.3 mm で 0.0096、回転の向きを逆にすると 0.0209。面内回転 0.5° は中央面の 0.3 mm 格子ではほぼ効かない。★二重エネルギー: このデータは 1 エネルギーだけなので、第 2 エネルギーは閉形式の合成(実データではない)。雑音は同じ角度で 2 度撮った実測の投影の差から作り(物の中で模型は実測を 1.25 倍小さく見積もる)、基底 0 の雑音は 1 エネルギーの ×5.06(条件数 15.5)。白の画像は同じ束ね方で投影 1 枚より 3.5 倍静かで、白から雑音を作ると小さく見積もる。★数字の出どころ: 実データの数字は 2026-11-09 の手元の実行の記録(PoC の RECORDED)。2026-11-13 に同じデータで全部の章を走らせ直し(手元で約 15 分)、処理時間を除く全部の数字が記録と一致した。CI はデータを取得せず、合成の幾何の門 3 本だけを回すので、実データの数字は CI では確かめていない。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_walnut_cbct.py)

- 使った Fullseye の op: `ct_scan_geometry` · `fdk_reconstruct` · `sirt_reconstruct` · `os_sart_reconstruct` · `tv_reconstruct` · `ct_forward_project` · `ct_adjoint_project` · `rmse` · `ssim`

- 用語: cone-beam CT — 点の線源から円錐状に広がる X 線を平面の検出器で受け、1 回の回転で立体をまとめて撮る CT の方式。; FDK — コーンビーム CT の投影を重み付けし、行ごとにランプフィルタをかけて逆投影する近似の再構成式で、回転の中央面でだけ厳密になる。; SIRT — 全ての投影の残差を一度に逆投影して画像を少しずつ直す反復の再構成で、公式の無い撮り方にも使える。; OS-SART — 投影を順序付きの部分集合に分け、部分集合ごとに SIRT の更新をかける反復法で、初めのうち速く進む。; total variation — 画像の勾配の大きさの総和で、これを小さくする正則化は区分的に一定な像を好み、欠けたデータを平らな面で埋める。

</details>
</div>
</div>

<a id="d-poc-bottle-pattern-inverse"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png"><img src="../articles/assets/poc/poc_bottle_pattern_inverse/story.ja.gif" alt="背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_bottle_pattern_inverse/01_checker_through_bottle.png">背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量</a></div>
<p class="vbrief">透明な瓶は後ろの縞を歪めて見せる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_bottle_pattern_inverse" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 背景の縞の歪みからガラス瓶を逆に測る(シミュレーション): 同じ仮定の下の復元と、分けられない量">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 透明な瓶は後ろの縞を歪めて見せる。画素ごとに背景の位置を求め、外半径・壁厚・屈折率・液面を逆に当てはめて、充填 5 通りの真値で採点した。分けられない量も出すが、真値は自作のシミュレーションで、実物の瓶では確かめていない。

- 透明な瓶は後ろの縞を歪めて見せる。画素ごとに「背景のどこを見ているか(u)」を求め、そこから外半径・壁厚・`n_glass`・`n_liquid`・液面を逆に当てはめる(すべてシミュレーション)。新 op 2 本(`watervision`、`opsoptics` の `watervision`): `bottle_background_map`(`bottle_image` と同じ瓶・カメラで、明るさでなく背景の座標 u を返す)/ `bottle_fit_from_pattern`(u の地図から当てはめ、標準偏差・相関行列・条件数・弱い方向・`separated` の旗を返す)。★真値の開示と共有する仮定: 真値は自作のシミュレーション(R 30 mm・壁 1.5 mm・`n_glass` 1.52・水 1.333 / 油 1.47・充填 5 通り)の入力で、実物の測定ではない。観測(ベクトルのスネルの式の追跡)と当てはめの順モデル(同心円の閉形式)は別の導出だが、同心円・壁厚一様・水平の 2 次元断面・理想の針穴・完全な平面の背景・既知で誤差のない距離と画素ピッチ・分散なし・水平な液面・点の標本化、という同じ世界を仮定している。結果は「同じ仮定の下での復元」で、実瓶で測れたことの証拠ではない。近軸の 2×2 行列で中心の傾きを検算した(2.2e-5)。(1) 雑音なしで 10 構成が相対 9.5e-13、液面は行境界で 0。空の瓶と満の瓶は液面「無し」。(2) 周期 256・32・4 mm の 4 ステップ縞を 8 bit・雑音 1.5 階調で撮って u を戻し(雑音 7.1 µm = 0.11 画素)、R 1.4e-6、`n_liquid` 2.8e-6、液面 0 画素。雑音 300 回(各区間 1 行)で最大 R 1.8e-5・`n_liquid` 1.7e-5。共分散から予測した σ は経験の σ の 0.67〜1.00 倍で、過小の側に寄る。(3) 液面の 2 つの読み出し(縞の行間の不連続・背面光の明暗)は 0 画素差で一致するが、同じ行分割を共有するので独立の測定ではない。メニスカス 3 mm では明暗の 2 読みが 1.15 mm 割れ、縞の側にメニスカスは無く未検証。(4) ★分けられない量: 壁厚と `n_glass` の相関は −0.92(cond 11)。縁の画素があれば 0.1 mm の壁も戻るが、使える窓を中心 25 % にすると壁厚の相対 σ は 800 倍、0.1 mm の壁は戻らない(0.05)。「分けられた」旗は雑音だけの誤差の目安で保証ではない: しきい値は 1600 試行を見てから 1 % に置いた(0.25 では壁が外れた回の 15〜20 %、`n_glass` が 0.02 外れた回の 73〜76 % を取り逃した。1 % ではこの掃引の外れ 92 回のうち 0 回)。背景距離を未知にすると `n_liquid` との相関が −0.999。(5) ★精度 ≠ 正確さ: 雑音だけの `n_glass` の σ は 3e-5 だが、背景距離 +1 mm の誤りで 0.011(355 倍)、カメラ距離 +1 mm で 0.0029 動く。(6) ★モデル誤差(偏心)を同じ雑音の条件どうしで比べる: 内円を視線の奥行きに 0.3 mm(壁厚の 20 %)ずらした満の瓶(別に書いたスカラー追跡)は、雑音なしどうしでは `n_glass` を −0.095 動かすが、残差も 0 から 0.008 mm に増える(雑音が無ければ残差で見える)。雑音 1.5 階調どうし(同じ雑音の実現 60 回ずつ)では、残差の比は 1.00 で同心と区別できず、`n_glass` の偏り +0.020 は 1 回の当てはめの σ 0.017 と同程度(1.2 倍)で(separated は同心でも偏心でも 60 回とも偽 = 満の瓶では `n_glass` を分けられないと旗が言っている)、壁厚の推定が −0.20 mm(σ 0.075 mm の 2.6 倍)偏る。当てはめの旗 `poorly_determined` は壁厚を同心でも偏心でも 60 回とも「決まっていない」(1σ が値の約 5 %)と名指しするが、この偏りの向きと大きさは知らせず、残差も変わらない。雑音なしどうしでは、同じ偏心で壁厚は逆向きに +0.53 mm 動く(図 10 の表に両方の行がある)。前の版の「`n_glass` を −0.095 動かすのに残差も旗も気づかない」は、雑音なしの当てはめと雑音ありの残差の床を混ぜた比較だったので取り下げた(2026-11-13、作者と独立の検証の指摘)。半分の瓶では残差が 8 倍に増えて気づけるが、旗は偏心を知らない。(7) 壊して確かめる: `n_glass` を 1.4 に固定すると残差が 414 倍、スネルの向き逆で 8 万倍。縦の屈折は扱わない。学習 0、較正 0(距離は既知)、門 40 件。★数字の出どころ: full の実行の値。CI の縮小の実行では雑音の試行が各区間 1 行で 150 回(full は 300 回)、各区間の全行で 40 回(full は 60 回)に減り、(2) の雑音の最大などが動く。(6) の偏心の同じ雑音どうしの比較は CI も full も 60 回ずつで、同じ値を出す。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bottle_pattern_inverse.py)

- 使った Fullseye の op: `bottle_background_map` · `bottle_image` · `bottle_fit_from_pattern` · `fill_level_from_image`

</details>
</div>
</div>

<a id="d-poc-ai-built-inspection-scored"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../articles/assets/poc/poc_ai_built_inspection_scored/story.ja.gif" alt="AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png">AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)</a></div>
<p class="vbrief">課題を自然言語で渡し、ローカルの LLM に MCP だけでレシピを組ませ、公開の実画像の真値で採点した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ai_built_inspection_scored" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: AI に検査を組ませ、公開実データで採点する(ローカル LLM が偶然を超える検査を組めたのはひび割れ 60 回中 5 回、ろうそく 0 回)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 課題を自然言語で渡し、ローカルの LLM に MCP だけでレシピを組ませ、公開の実画像の真値で採点した。ひび割れで偶然を超える検査を組めた回はわずかで、画像の統計ひとつの基準線(AUROC 0.999)にはどれも届かなかった。ろうそくは一度も組めず、クラウドの LLM も条件はそろわないが既存のレシピに届かなかった。

- 課題を自然言語で渡し、LLM に Fullseye の MCP(minimal)だけを道具として op を探させ(索引の検索)、型の鎖を確かめさせ、開発用の 6 枚で試すよう指示してレシピ(op の列)を組ませ、公開実データの真値で採点した。AI を呼ぶのは手元の生成道具だけで、レシピは返せなかった回も含めて全部 JSON に保存し(記録の指紋を固定)、PoC と CI はそれを MCP と同じ入口で決定的に走らせる。題材はコンクリート壁のひび割れ(Özgenel 2019、CC BY 4.0、配布元のラベルで試験 400 枚)と、VisA のろうそく(CC BY 4.0、配布元の画素マスクで試験 197 枚)。「偶然を超えた」は平衡正解率の 95 % 区間の下限が 0.5 を超え、かつ 95 % 以上を NG にする偏りでないもの —— 低い線で、実用の水準ではない(2026-11-13 までは「選り分けた」と書いていた)。ひび割れは画像単位の採点で、ひびの場所に反応したかは採点していない。★自明な基準線(2026-11-13、作者と独立の検証の指摘で足した): 画像 1 枚の「画素値の中央値 − 1 パーセンタイル」という数 1 つを、開発用 6 枚だけで決めた閾値で切ると、ひび割れは検出 0.995・誤報 0.045(平衡正解率 0.975、統計量の AUROC 0.999)。op も学習も使わないこの基準線を平衡正解率で超えた列は、AI の 63 本(ローカル 60 + クラウド 3)にも、開発側の手組み(0.952)・良品学習(0.902)・既存レシピ(最良 0.840)にも無い。ひび割れの課題はそれだけ易しく、下の数字はどれもこの基準線と並べて読む。ろうそくはこの統計では解けない(検出 0.81・誤報 0.77、AUROC 0.54 = 偶然を超えない)。★統計量の選び方(2026-11-15、外部レビューの指摘で書き、選び直した): この統計量は、作者と独立の検証のスクリプトが試験 400 枚のラベルで 4 つ(標準偏差 / 中央値 − 1 % 点 / 最小 / 平均)を比べた後に採った(閾値だけが開発用 6 枚)。開発用 6 枚だけで選び直す規則(4 候補の d' の絶対値が最大、符号は d' の符号)を当てると、ひび割れでは同じ統計量が選ばれる(d' 8.30、次点 −3.24)ので数は変わらない。同じ規則はろうそくで −標準偏差を選び(d' −8.77)、試験で AUROC 0.700・検出 0.557・誤報 0.320・平衡正解率 0.618 と偶然を超える(AI のレシピで超えたものは 0 本、超えたのは良品学習だけ)。表のろうそくの基準線はひび割れの統計量をそのまま当てたもので、ろうそく用に選んだものではない。★取り直しの経緯(作者と独立の検証で発見): 第 1 便は LLM を呼ぶ道具が文脈長を渡しておらず、サーバの既定 4,096 トークンで課題文が捨てられていた疑いが強い(同じ口で 24k トークンの文の先頭を答えられないことを手元で再現)。開発用画像を読んだのは第 1 便 1 / 40 回、文脈長 32,768 の第 2 便 40 / 40 回、MCP の不備(作業場所のファイルを一覧に出さない、無い名前の拒否に読める名前を添えない、検証が a/b の範囲外を通す、a/b を params に入れた形に直し方を返さない、ひび割れ・汚れの問い合わせに bothat・`hx_plane_deviation` が出ない)も直した第 3 便 39 / 40 回。★結果(主の実験 = ローカル LLM 14B と 32B のコード向け、課題・模型ごとに 10 回 × 3 便 = 課題ごとに 60 回): ひび割れで偶然を超える検査を組めたのは 60 回中 5 回(第 1 便 1・第 2 便 3・第 3 便 1 本、模型と便ごとに 0〜2 本)で、まれにしか組めず再現しない。ひび割れで組めた中の最良(第 2 便の 14B)は検出 0.995・誤報 0.45・平衡正解率 0.773 で、クラウド LLM のどの回より高いが、自明な基準線の 0.975 には遠い。ろうそくは 60 回中 0 回。第 2・3 便の多くは canny などの縁の検出で 95 % 以上を NG にした(第 2 便 26 / 40、第 3 便 31 / 40)。この偏りを除く規則が無ければ、第 3 便のひび割れは 32B 1/10、14B 4/10 になる。MCP を直しても成功は増えず、第 2 便以降の失敗はほぼ全部が模型の弱さに帰属した(第 1 便は失敗を全部「道具」に寄せた。MCP の規則だけを当てると第 1 便の失敗 39 本のうち 23 本が MCP)。★クラウドの LLM エージェント(条件がそろっていない参考の列。回数 3、MCP は直す前): そろえた条件は同じ MCP・同じ課題文と指示文・画素なし・呼び出し 24 回まで(ローカルの道具は発言の頭でしか数えず最大 33 回まで走ったので、上限を超えた 10 回は 24 回目までで切ったレシピで採点した)。そろっていない条件は、ローカルだけにある 1 回ずつの催促、クラウドの模型の製品名は書かない方針で温度は土台が出さないこと、クラウドの 6 本が CLI の応答を自前のコマンドで切り出して読んだこと(依頼文違反。ローカルは同じ長さの応答を全文読む)。ひび割れは 3 本とも偶然を超えたが誤報は 0.32〜0.52 で、「偶然を超える」という意味でしかない(最良 検出 0.81・誤報 0.32)。ろうそくは 3 本中 1 本(検出 0.26・誤報 0.12)。★比べる基準: ひび割れでは、既存レシピ(金属のヘアラインの傷用を直さずに当てた)が検出 0.69・誤報 0.01 でクラウド LLM の最良より上。開発側の手組み(開発に使っているクラウド LLM が内部を知った上で、同じ 6 枚だけで上限なしに組んだ。人ではない)は検出 0.98・誤報 0.08、既存の良品学習(記憶バンク、良品 20 枚で学習・別の良品 10 枚で閾値を較正、MCP からは呼べない)は 0.98・0.18。ろうそくでは手組みも偶然を超えない(検出 0.63・誤報 0.73、芯の穴を外せず、黒トップハットの画像ごとの正規化で面積の順位が逆転)。良品学習は 0.53・0.13。模型の名前は一般名で書き、LLM の所在は環境変数から読んで記録しない。72B の模型は 1 回目の要求が 600 秒で返らず打ち切った。★数字の出どころ: AI・手組み・既存レシピ・良品学習の採点は 2026-11-08 の手元実行の記録、自明な基準線は 2026-11-13 の手元実行。CI はデータを持たず、記録の自己整合(指紋・回数・見出しの数字との一致)だけを確かめ、採点は再実行しない。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ai_built_inspection_scored.py)

- 使った Fullseye の op: `patchbank_fit` · `patchbank_score` · `anomaly_image_auroc` · `anomaly_region_overlap` · `bothat` · `threshold` · `hx_plane_deviation` · `select_shape` · `median` · `gaussian`

- 用語: LLM — 大量の文章で学習し、指示に応じて文やプログラムを書く大きなニューラルネット。手元の計算機で動かす小さめのものをローカル LLM と呼ぶ。; AUROC — 判定しきい値を動かしたときの偽陽性率と真陽性率の曲線下面積で、順位付け性能を0から1で表す指標。; MCP — AI のアプリが外部の道具やデータを呼び出すための公開の取り決め。道具の名前・引数の形・返り値を AI に渡し、AI はそれを呼んで結果を読む。

</details>
</div>
</div>

<a id="d-poc-3d-sensor-modalities"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_3d_sensor_modalities/01_map.png"><img src="../articles/assets/poc/poc_3d_sensor_modalities/story.ja.gif" alt="同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_3d_sensor_modalities/01_map.png">同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか</a></div>
<p class="vbrief">同じ部品を、方式の違う立体センサの模型で、つや消し・金属光沢・半透明・黒の材質ごとに測ったシミュレーションである。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_3d_sensor_modalities" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ部品を 3-D センサ 5 方式で測るシミュレーション ―― 材質ごとにどこで壊れるか">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 同じ部品を、方式の違う立体センサの模型で、つや消し・金属光沢・半透明・黒の材質ごとに測ったシミュレーションである。形の外れを共通の物差し 0.1 mm で数え、寸法表の真値と比べた。方式ごとに分解能の桁が違うので順位ではなく、どの材質のどこで壊れるかを見る。

- 展示会のブースは自社の 1 方式を最良の部品で見せる。ここでは段差 3 mm・止まり穴・斜面 26.6°・V 溝・リブ・浅い打痕(50 / 15 µm)を持つ同じ部品を、つや消し・金属光沢・半透明の樹脂・黒の 4 材質で、ステレオ・縞投影(位相シフト格子投影)・間接 ToF・光切断・照度差ステレオの 5 方式で撮り、寸法表の真値と比べた。★これはシミュレーションで、実機を測った結果ではない。また 5 方式は同じ等級の装置ではない: 縞投影・光切断・ステレオ・照度差ステレオは画素 0.05 mm の計測器の設定、間接 ToF は画素 0.4 mm・100 MHz の距離カメラの設定で、分解能が 8 倍違う。ToF が共通の物差し 0.1 mm で全面外れるのは、この部品の大きさ(40 × 24 mm)に対する道具の用途違いを示すだけで、方式の優劣ではない(同じ場面を構造化光と ToF の実機で撮った T-LESS では、物体の内側の雑音は 4.0 mm と 4.4 mm でほぼ同じ)。照度差ステレオの高さの定数は真値に合わせてあり、ほかの方式と同じ条件ではない(2026-11-13、作者と独立の検証の指摘で明記)。撮像は物理で描き(反射、影、加工の筋、内部散乱、レンズのぼけと周辺減光、コヒーレントなスペックル、鏡面の 1 回反射、V 溝の相互反射、12 bit のセンサ雑音)、形の外れは全方式に共通の物差し 0.1 mm / 1 mm で数え、一様な偏りは別に出した。三角測量の角はステレオ・縞投影・光切断とも 30°、露光はどの方式もつや消しの 8 倍までの自動露光にそろえた。★つや消しの雑音は縞投影 4.5 µm・ステレオ 6.6 µm・光切断 14.3 µm(平らな板)・ToF 1.34 mm。順は条件で動く(ステレオを ±5° にすると 20.9 µm)。ToF(画素 0.4 mm)はつや消しでも 94 % が 0.1 mm を超えて外れる。★金属光沢: 縞投影の V 溝は 56 % が鏡面の 2 回反射で外れ(つや消し 10 %)、ToF は露光が鏡面の返りに合わさって 86 % が 1 mm を超えて外れる。★半透明の樹脂: ステレオは模様がにじんで 75 % 欠測、縞投影は一様に −67 µm 沈むが平らな所の形の外れは 10 %。★照度差ステレオは段差を 2.9 mm 失う(乱数の種 3 通りで同じ)。打痕 50 µm は照度差ステレオ +7 µm・縞投影 +3 µm・光切断 −3 µm で読み、ToF は読めない。★光切断のスペックルは、同じ条件の op の独立な 2-D コヒーレント結像のシミュと 0.87〜0.96 倍で合う(画素 0.05 mm で 13 % 低い分は未解決)。Dorsch の式そのもの(10.35 µm)の 1.09〜1.38 倍、op の経験則 √(w/L) をつけた値の 0.74〜0.85 倍(縞投影と ToF の雑音の式は同じ雑音モデルの検算)。★受入試験の物差し(`poc_virtual_acceptance_3d` と同じ評価 op、直径 8 mm の球 2 つと平らな板)で探針の誤差 PF は、点を 200 にそろえて 200 回選び直した中央値でつや消しの縞投影 0.027・照度差ステレオ 0.038・ステレオ 0.380・ToF 4.87 mm。光切断は 0.104 mm(5〜95 % 0.077〜0.129、全部の点 0.173 mm)で、0.1 mm 以下とは言えない(限界)。金属光沢にすると縞投影は 0.238 mm。PF は最大 − 最小なので点が多いほど大きく、点の数に依らない残差 RMS も表に並べた。★★実データが支えるのは段差の縁の外側の向きだけ: 相関で対応を取る方式は上の面の高さのまま「太り」、ToF は物体と背景の間に「浮く」。実写ステレオ(Middlebury 2014)は太る 39 % / 浮く 9 %。T-LESS の同じ場面では、構造化光の深度センサが太る 34 % / 浮く 5 %、ToF の深度センサが浮く 48 % / 太る 18 %。深度の元の画素で数え直しても向きは同じ(浮く ToF 52 % / 構造化光 11 %)。材質の値は著者が置いた値で、材質の主張はシミュだけ。既存の方式別の深掘り(受入試験、ToF 3 本、縞の相互反射、光切断の床 2 本、実写ステレオ 2 本、照度差ステレオ)と違うのは、同じ部品・同じ材質を 5 方式とも生の画像から描いて復号し、方式をまたいで同じ物差しで並べたこと。判定の「0.1 mm で測れる」は 0.1 mm 超 5 % 以下・1 mm 超 1 % 以下・欠測 20 % 以下。★数字の出どころ: 上の数字はどれも図つきの full 実行(画素 0.05 mm、手元で約 12 分)の値で、2026-11-13 に走らせ直して一致を確かめた。CI が回す縮小版(画素 0.1 mm、図なし)では値が動く: 金属光沢の縞投影の V 溝の外れ 86 %(full 56 %)、光切断の PF 0.071 mm(full 0.104 mm)、金属光沢の縞投影の PF 0.406 mm(full 0.238 mm)。門はどちらでも通る幅で置いた。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_3d_sensor_modalities.py)

- 使った Fullseye の op: `binocular_disparity_ms` · `photometric_stereo_robust` · `integrate_normals` · `wrapped_phase` · `absolute_phase` · `itof_capture` · `itof_phase_amplitude` · `itof_flying_pixel_mask` · `laser_line_center_centroid` · `light_section_speckle_floor` · `form_factors_2d`

</details>
</div>
</div>

<a id="d-poc-photoelasticity"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_photoelasticity/01_polariscope.png"><img src="../articles/assets/poc/poc_photoelasticity/story.ja.gif" alt="押した円板の応力が縞で見える(光弾性、合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_photoelasticity/03_load_and_isoclinics.mp4">押した円板の応力が縞で見える(光弾性、合成)</a></div>
<p class="vbrief">透明な樹脂に力を加えて偏光を通すと、内部の応力が縞として見える。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_photoelasticity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 押した円板の応力が縞で見える(光弾性、合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 透明な樹脂に力を加えて偏光を通すと、内部の応力が縞として見える。円板を押しつぶした応力場を偏光像にし、縞次数が 0.5 を超えて位相が巻いた画素から応力を戻した。巻き戻した後に外れた画素の大半は巻きではなく、位相シフト光弾性で以前から知られた符号のあいまいさと同じ画素だった。

- 検光子を回すと光弾性縞が動き、円板内の平均輝度が変わる(0〜135° の範囲) **中心の縞次数 2.38(閉形式どおり)。op の偏光系は教科書の式と最大差 2.2e-16。巻き戻しの後の外れの大半が重なる符号の二義性は、位相シフト光弾性で以前から知られている問題(等色線と等傾線の相互作用。Ramji & Ramesh 2008, doi:10.61653/joast.v60i1.2008.811)で、この PoC の発見ではない。数字は、この PoC に縮小の版が無いので CI と同じ実行の値。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photoelasticity.py)

- 使った Fullseye の op: `axes_frame` · `axes_transform` · `brazilian_disc_stress` · `mueller_apply` · `mueller_element` · `photoelastic_phase_estimate` · `photoelastic_polarization_images` · `photoelastic_retardation` · `plot_series` · `polariscope_intensity` · `principal_stress` · `retardation_convert` · `text_box` · `ticks` · `unwrap_phase_2d`

- 用語: Mueller matrix — 偏光状態を表すストークスベクトルに作用し、光学素子や試料による偏光変化を記述する4×4実行列。

</details>
</div>
</div>

<a id="d-poc-equipment-selection-map"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png"><img src="../articles/assets/poc/poc_equipment_selection_map/story.ja.gif" alt="照明 × カメラ × レンズ 60 通りで同じ傷を撮る機材選びの地図(合成の試験)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_equipment_selection_map/02_equipment_at_a_glance.png">照明 × カメラ × レンズ 60 通りで同じ傷を撮る機材選びの地図(合成の試験)</a></div>
<p class="vbrief">外観検査の機材選びを、同じ傷で事前に試した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_equipment_selection_map" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明 × カメラ × レンズ 60 通りで同じ傷を撮る機材選びの地図(合成の試験)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 外観検査の機材選びを、同じ傷で事前に試した。照明・カメラ・レンズの 60 通りで撮り、何 µm の傷から見つかるかを揺れの幅つきで地図にした。合成の試験なので、実機の性能ではない。

- 外観検査の機材は照明・カメラ・レンズを別々のブースで、それぞれ最良の条件で見せられて選ぶことが多い。この PoC は同じ部品・同じ傷を、照明 6 種(同軸落射・ドーム・リング高角 70°・低角 30°・暗視野 10°・縞照明 = 位相シフトの偏向法)× カメラ 5 種(モノクロ・カラー・偏光・SWIR・ハイパースペクトル)× レンズ 2 種(テレセン・通常)で撮り、MIL-HDBK-1823A の手順で 90 % 見つかる大きさ a90/95 を出した合成の試験である。楽観側の定義: どのマスも判定閾値は採点に使う無欠陥の部位で誤検出 1 % に置いた(同じ誤検出率で比べるための定義。学習側の閾値を持ち込むと全回を合わせて 1.1 %、マスごとには最大 8 %)。露光の上限は視野 1 枚 10 ms(光子の数をそろえたのではない)、同軸の拡散面は視野の 2 倍、部位の種の組を 3 つ変えて中央値と最小〜最大を出した。★切削アルミの線傷(研磨の筋と平行)は、同軸 + テレセンが最良級(モノクロ 39 µm、カラー 34 µm)で、暗視野のモノクロはどの組でも 76〜79 µm、低角 30° のモノクロは full の予算でどの組でも 73〜74 µm(部位の少ない縮小版では種の組で × と入れ替わる)。「明視野にはテレセンが要る」は同軸の大きさで決まり、拡散面が視野と同じ大きさなら通常レンズの大きい傷の検出率は 0.80(テレセン 1.00)、視野の 2 倍なら通常レンズでも見つかる(92 µm、テレセンの 2.4 倍)。ドーム・高角は研磨の筋の暗線と取り違える。分光(物体側の画素 128 µm)は線傷には粗い。★塗装パネルの浅い凹みは、同軸・ドーム・低角 30° がどのカメラでも見つけない。縞照明は 10 マス全部で最良 21 µm、斜光(暗視野 10°)も 10 マス全部で最良 28 µm(縞の 1.3 倍で、照明は安い)。床はゆず肌で、傾きを 0.10° → 0.02° にすると縞照明の a90/95 が 22 → 4.8 µm。斜光の値は部位の少ない縮小版では大きく揺れるが、full の予算では収まる。ドームが凹みを明るい塊として写すのは、斜面にドームの穴の縁が映る位置(視野の中心から 60〜80 mm)だけで、検出率は視野の位置で 0.33〜0.92 に動く。★ラインスキャンの分光は露光の上限で答えが変わる: 斜光の凹みは視野 1 枚 10 ms(ライン速度 3 万 Hz、実機では届かない)で 214 µm、100 ms で 16 µm、1 s で 9.6 µm、帯を足すだけ(分光を使わない)でも 9.9 µm —— 勝つのは電子数のせい。★樹脂の中の黒い焼けは縞照明以外のどの組でも見つかり、低角 30°・カラー・通常 89 µm で足りる。★白い PP の中の白い PE の破片は、可視の 3 カメラでは見つからない —— 材料表で可視の吸収を同じに置いた入力で、発見ではない。SWIR の 1 帯でも差は −0.22 % で見つからず、10 nm × 71 帯の分光がドームで 678〜746 µm(同軸では 2 mm 台)で見つける。露光の上限に当たったマスは 67 個。★実データ(どちらも CC BY 4.0)が支えるのは「カメラの帯で樹脂を分けられるか」の軸だけで、画素ごとの AUC: 豚バラの上の樹脂片(Ghimpeteanu ら、Zenodo doi:10.5281/zenodo.17242553)は SWIR 1 帯 0.493(当て推量)→ 2 帯 0.937 → 6 帯 0.959 → 全 184 帯 0.994。PP と PE の破片(Arbash ら、RODARE doi:10.14278/rodare.3390)はモノクロ・カラー・SWIR 1 帯 0.63 前後に対し、20 nm に束ねた分光 950〜1650 nm が 0.882(2231 nm まで広げると学習の画素 110 では 0.754)。束ね方・窓・実データの門の閾値は実データを見てから選んだ。照明・レンズの軸と地図の µm の値は合成の中の比べ合いで、実機の性能値として読まない。材料の多く・照明の明るさ・価格帯は推定。★a90/95 の上限は Wald 法(デルタ法)で、各当てはめの欠陥の部位は 90 点(MIL-HDBK-1823A が â の試験に勧める 40 点以上。CI の縮小版は 36 点)。Wald の上限は名目より甘く、真の a90 が分かる合成データで 2000 回試すと、上限が真の a90 以上になる割合は 40 点で 0.89、100 点で 0.92(名目 0.95)。尤度比の上限にすると中央値で約 4 % 大きい(上位 1/4 は 39 % 以上)。数は Wald のまま書いた。★数字の出どころ: 説明と図の µm は full の予算(欠陥の部位 90 点、種の組 3 つ)の手元の実行の値。CI が回す縮小版(部位 36 点、種の組 2 つ)では数 µm〜10 µm 動く(2026-11-13 の縮小版: 線傷の同軸・テレセン・モノクロ 42 µm、凹みの縞照明は最良 31 µm、ゆず肌の傾き 0.10° → 0.02° で 31 → 5.0 µm)。門はどちらでも通る幅で置いた(2026-11-13、作者と独立の検証の指摘で明記)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_equipment_selection_map.py)

- 使った Fullseye の op: `pod_ahat_fit` · `pod_from_ahat` · `pod_false_call` · `wrapped_phase` · `absolute_phase` · `hyperspectral_band_weights` · `material_nir_absorption` · `nir_model_info` · `carbon_black_absorption` · `blackbody_spectrum` · `silicon_photodiode_qe` · `ingaas_photodiode_qe` · `spectral_integral` · `bandpass_spectrum`

- 用語: SWIR — おおむね1〜3 µm付近の短波赤外域で、可視光では似た材料の吸収差を捉えられる波長帯。; a90/95 — POD曲線で検出確率90%を、片側95%信頼下限でも満たす欠陥寸法。

</details>
</div>
</div>

<a id="d-poc-real-stereo-multiscanline"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png"><img src="../articles/assets/poc/poc_real_stereo_multiscanline/story.ja.gif" alt="実写のステレオで視差・面・円の姿勢" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_real_stereo_multiscanline/02_failure_map.png">実写のステレオで視差・面・円の姿勢</a></div>
<p class="vbrief">実写のステレオ対から、視差・距離・面・円の姿勢まで求めた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_multiscanline" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写のステレオで視差・面・円の姿勢">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 実写のステレオ対から、視差・距離・面・円の姿勢まで求めた。Middlebury 2014 の真値の視差で平均誤差を採点し、OpenCV と比べた。両方が有効な画素だけで比べるとほぼ同等で、差の多くはどこを無効にするかの選び方から来る。

- 実写のステレオ対(Middlebury 2014 motorcycle、真値視差つき)から、`binocular_disparity_ms` で視差を、`binocular_distance_ms` と `reconstruct_surface_stereo` で距離と面を、`get_circle_pose` で後輪のリムの姿勢を出し、真値視差と OpenCV(SGBM・reprojectImageTo3D・matchTemplate)で採点した。★bad-2 は 1/4 解像度の画素で 2 px を超える割合で、原寸の画素では 8 px にあたる(原寸換算の呼び方なら bad 8.0)。Middlebury の公式の表は原寸で数えるので、公式の bad 2.0 とは直接は比べられない(2026-11-13、作者と独立の検証の指摘で明記)。★有効画素の bad-2 4.67 %・平均誤差 0.960 px・密度 90.0 %(SGBM 7.27 % / 1.315 px / 88.4 %)。無効も誤りに数えると 14.23 %(SGBM 18.00 %)で、両方が有効な画素だけなら 4.45 % 対 4.95 % —— 差の半分は「どこを無効にするか」から来る。同じ画素の平均誤差は SGBM の方がわずかに小さく(0.918 対 0.912 px)、処理時間は SGBM の数十〜百倍余り(55〜108 倍を観測、計測の環境で揺れる)かかる。★失敗する場所: 真値から幾何で数えた遮蔽(6.9 %)は 57 % が左右一致で無効に落ちる。誤りが残るのは奥行きの段差の近く(bad-2 14.1 %)と、真値の対応で左右の明るさが食い違う面(反射・光沢の代理、11.5 %)で、それ以外は 0.85 %。「無地で壊れる」は最も平らな 1.2 % にしか当たらないが、その無地では SGBM に大きく負ける(bad-2 4.14 % 対 0.31 %、無効 14.5 % 対 0.0 %)。床のコンクリートは 0.68 % で最もよく合う。★名前の ms は多重スケールではなく複数走査線: 集約の向きを 2 → 4 にすると 5.55 → 4.67 %、op の外で 1/2 に縮めた段は 8.31 %。★距離は doffs を渡して相対誤差 中央 0.37 %、点群は OpenCV と最大 0.0006 mm で一致。★★円の姿勢は op が正しく、問題は条件の悪さ: リム(半長軸 62 px、弧 223°)で中心 23.5 mm・法線 7.74° ずれるが、真値の円の上の点を渡すと 1.2e-6°。縁の点の食い違い 0.52 px と同じ雑音で法線の誤差は中央 5.79°・95 % 点 9.39°。2 つの解は再投影の差 0.007 px で選べず、法線は 50.7° 違う。同じ縁を推定した視差で 3-D にすると 2.3 mm・1.59°。★`points_lepetit` の点で `crop_rectangle2` → `create_ncc_model` → `find_ncc_models` を引くと bad-2 13.8 %(でたらめな画素 16.3 %)、スコア 0.9 以上で 2.2 %。OpenCV の matchTemplate と最良位置が全点一致。★★MiddEval3 の訓練 15 場面(nocc)で bad-2 の中央 6.52 % 対 SGBM 10.20 %、有効画素では 14 場面で下回るが、無効も誤りに数えると 12 場面(Playroom・Playtable・Shelves は SGBM が上)。比べた SGBM は既定に近い設定で、参照側の設定は振っていない。露出・照明を変えても ms はほぼ動かない(−0.18 / +0.94 点、SGBM +4.99 / +18.08 点。照明では無効が増える)。逆に平行化だけが違う対(Playtable、縦の残差 平均 0.24 px)では ms が +12.1 点悪化し SGBM は +0.6 点 —— 縦のずれに弱い(理由は未確認)。★数字の出どころ: motorcycle の数は scikit-image 同梱の画像での実行で、CI も同じ値を出す(処理時間だけが違う)。MiddEval3 の 15 場面は手元のデータでの実行の記録値で、CI はその記録を印字する(測り直さない)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stereo_multiscanline.py)

- 使った Fullseye の op: `binocular_disparity_ms` · `binocular_distance_ms` · `reconstruct_surface_stereo` · `get_circle_pose` · `points_lepetit` · `crop_rectangle2` · `create_ncc_model` · `find_ncc_models`

</details>
</div>
</div>

<a id="d-poc-polarization-specular"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_polarization_specular/10_glare_cover.png"><img src="../articles/assets/poc/poc_polarization_specular/story.ja.gif" alt="フィルムの映り込みは偏光で 9 割消える。この照明では偏光フィルタ 1 枚で足りる(合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png">フィルムの映り込みは偏光で 9 割消える。この照明では偏光フィルタ 1 枚で足りる(合成)</a></div>
<p class="vbrief">包装フィルムの映り込みで読めない印字を、画素ごとに偏光子を持つカメラで拡散の成分と映り込みに分ける。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_polarization_specular" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: フィルムの映り込みは偏光で 9 割消える。この照明では偏光フィルタ 1 枚で足りる(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 包装フィルムの映り込みで読めない印字を、画素ごとに偏光子を持つカメラで拡散の成分と映り込みに分ける。映り込みは約 9 割消えるが、この照明では固定の偏光フィルタを付けた普通のカメラの方が印字を読みやすい。偏光カメラが追いつくのは照明を広げたときで、場面はフレネルの式で描いた合成(実写とは未照合)。

- 拡散と鏡面を s/p 成分で合成し、フレネルの式から偏光度を出して分離結果を採点した図(合成)。偏光を使う手は入射角 20 度では 1.2 倍しか勝たない。拡散成分の誤差は閉形式 `R_p`·E に一致してブリュースター角 56.31 度で 0 ―― `polarization_separate` の拡散はその分だけ系統的に大きい。 ★実物に見える場面(合成): フィルムで包んだラベルと鋼のナットを、4 方位の画素偏光子センサの生モザイク 1 枚から分ける。分離は Fullseye の `polarization_stokes_map` / `polarization_separate` で、既定(fail-closed)では当てはめた最小輻度が負の画素 0.33 %(短い露光 0.38 %、掃引の最大 0.38 %)のために拒否し、明示した許容 1 % で通した。対象の入射角中央値は 50.1 度、映り込み領域は 41237 画素、偏光度は 0.51。フィルムの映り込みは 91 %(約 9 割)消え、印字の CNR は 1.6 → 7.0。ただし全画素で撮る固定の偏光フィルタ 1 枚(角度は雑音の無い像で選んだ最良、同じ画素数にそろえた)なら 8.4 —— この場面(小さなソフトボックス 1 灯)では固定のフィルタで足りる。比 偏光カメラ / 全画素のフィルタ は、しわだけを 1 → 4 倍に深くして 0.84 → 0.96(1 に届かない)、照明だけを大きな面照明へ広げて 1.08、両方で 1.49(ただし CNR 2.3 対 1.6 でどちらも印字は読めない)。比は種と画素数で動く(512 画素・種 13 本と 1024 画素・種 4 本で、照明だけ 0.94〜1.08、両方 1.27〜1.57)。しわも照明の広さも差を広げる。1024 画素では 1 に届いたのは照明を広げたときだけだが、512 画素では互角で、種によってはしわとの順序も入れ替わる。読める水準での差は 1 割未満。同じモザイクから組んだフィルタ(図の真ん中、CNR 6.9)は全画素のものより 16〜29 % 低く、偏光カメラとの勝ち負けは種で入れ替わるので門にしていない。数字の出どころ: この PoC の合成実行値。実物に見える場面の見出しは 2026-11-15 の図つき full 実行(1024 画素)で、種と画素数による幅は同じ関数を使った 512 / 1024 画素の表から取った。見出しの数は full / reduced の記録と照合する門がある。同日に分離を PoC の中の numpy から op に替えて数を取り直した(偏光カメラの CNR 7.6 → 6.9、結論は同じで強まった)。鋼の映り込みは飽和しない露光で 29 % 消え、描画と同じ金属のフレネルの式の 28 % と合う(実装の検算、図の白いナットは飽和)。消え残りは `R_p`·E と 1 割以内(0.0389 / 0.0356、差 9.3 %)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py)

- 使った Fullseye の op: `ellipse` · `fresnel_conductor` · `fresnel_dielectric` · `fresnel_reflectance` · `measure_text` · `mueller_apply` · `mueller_element` · `ocr_font` · `polarization_dolp_map` · `polarization_render` · `polarization_separate` · `polarization_stokes` · `polarization_stokes_map` · `rmse` · `text_box`

</details>
</div>
</div>

<a id="d-poc-solar-el-inspection"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_solar_el_inspection/15_real_cover.png"><img src="../articles/assets/poc/poc_solar_el_inspection/story.ja.gif" alt="太陽電池セルの EL 実画像: 遮光マスクの暗部は出力低下を追い、全体が暗くなる欠陥は追わない" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_solar_el_inspection/10_real_el_overlay.png">太陽電池セルの EL 実画像: 遮光マスクの暗部は出力低下を追い、全体が暗くなる欠陥は追わない</a></div>
<p class="vbrief">公開の実セルの EL 像で暗部の面積を数え、I-V で測った出力の低下と順位を比べた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_solar_el_inspection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 太陽電池セルの EL 実画像: 遮光マスクの暗部は出力低下を追い、全体が暗くなる欠陥は追わない">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開の実セルの EL 像で暗部の面積を数え、I-V で測った出力の低下と順位を比べた。合成で効いたフィンガーとバスバーの割り方は縁の帯状のマスクごと消し、実データで直した版も平均の明るさだけ(順位相関 0.57)とはっきりした差が無い。セル全体が暗くなる欠陥では、どの数え方も出力の低下を追わない。

- (合成)結晶シリコンセル(フィンガー 100 本・バスバー 3 本・結晶粒 70 個)の EL 画像を閉形式で合成し、孤立領域(真値 4.77 %)・クラック 5 本・断線 8 本を植えて cos^4 ビネッティングと光子雑音で観測した。ゼロ点の大域しきい値は暗画素率 20.8 % を不活性面積率と呼ぶが、その 43 % はフィンガー/バスバー、31 % は結晶粒とビネッティングで、本物の不活性領域は 21 %。行・列プロファイルで格子を割り、種別ごとの門で取ると面積率 4.61 %(誤差 -0.15 ポイント)、クラック再現率 0.88〜1.00、断線 8/8。`sk_frangi` は画像ごとの最大値で正規化するので、校正線は画像中でいちばん強くないと尺度を固定できず(実クラックと同じ線は応答 0.69、幅 3 px の強い線は 1.00)、校正なしは欠陥ゼロの良品で偽クラック 147 px を出す。結晶粒コントラスト c=0.24 から偽クラックと帯の飲み込みが同時に始まり、クラック幅の崖 1.25 px は「幅 × 深さ」の線形則(予測 1.38 px)で読める。(実データ)公開の EL 実画像(SIPV-EL、CC BY 4.0、32 セル・マスクつき 195 枚)の暗部はセル表面に置いた遮光マスクで、自然な欠陥ではない。I-V の出力低下との順位相関は、ゼロ点 0.44、合成どおりの中央値プロファイルで割る経路 0.04(縁の帯状のマスクを丸ごと消す)、格子の細い成分だけ割る経路 0.64(窓 15 px と門の閾値は同じ実データを見てから決めた、探索的な比較)。画像処理をしない比べ手(1 − 平均の明るさの比)でも 0.57 で、細い成分だけ割る経路との差は、画像を 2000 回引き直した 95 % 区間 [-0.01, 0.17] が 0 をまたぎ、はっきりした差は無い(ゼロ点との差 [0.05, 0.35] は 0 をまたがない)。遮光マスク S1〜S6 だけではゼロ点 0.59・細い成分だけ 0.63・明るさだけ 0.61 とほぼ並ぶ。「その他の欠陥」と推定される S7(9 枚)は EL が 0.75〜0.90 倍に暗くなるのに出力低下は 8.9 % で、ゼロ点は暗部を +50 pt と過大に、細い成分だけ割る経路は +1 pt と過小に数え、面積ではどちら向きにも追えない。格子の割り算(行・列プロファイル)は Fullseye の op ではなくこの PoC の自前のコードで、暗部の判定(しきい値・連結成分の選別)と順位相関は Fullseye の op で数えた。 **数字の出どころ: 合成の数は CI も同じ実行で出す。実データの数は 2026-11-08 に取得した書庫(SHA-256 で照合)での手元の full 実行の値で、2026-11-15 に測り直して 3 桁まで一致した。CI は実データを読まず、記録値の鍵・有限・見出しとの一致を照合する(測り直しではない)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solar_el_inspection.py)

- 使った Fullseye の op: `aug_vignette` · `blob_features` · `blob_label` · `blob_select` · `gaussian` · `gray_closing` · `hysteresis_threshold` · `otsu` · `rank_spearman` · `sk_frangi` · `sk_skeleton`

</details>
</div>
</div>

<a id="d-poc-interferometry-step"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_interferometry_step/10_csi_scan_still.png"><img src="../articles/assets/poc/poc_interferometry_step/story.ja.gif" alt="白色干渉でナノメートルの段差を測る(合成)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_interferometry_step/09_csi_scan_explained.mp4">白色干渉でナノメートルの段差を測る(合成)</a></div>
<p class="vbrief">合成した走査の像で、白色干渉計が縞のコントラストのいちばん強い高さから読む段差を測り返した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_interferometry_step" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 白色干渉でナノメートルの段差を測る(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 合成した走査の像で、白色干渉計が縞のコントラストのいちばん強い高さから読む段差を測り返した。単発の測定のばらつき(標準偏差)は 10.5 nm 以上で、繰り返しの平均に残る偏りは雑音と区別できない。走査の刻みが粗すぎると、雑音が無くても誤差が残る。

- 雑音が増えると白色干渉の段差誤差が広がる **合成の走査(雑音 1 %)で段差 50〜500 nm を 40 回ずつ測り返すと、単発の測定の標準偏差は 10.5〜14.1 nm。40 回の平均の偏りは ±2.4 nm 以内だが、どの段差でも平均の標準誤差の 2 倍に届かず、雑音と区別できない(精度が 2.4 nm という意味ではない)。段差 100 nm を総合誤差 10 % 以内で測れるのは雑音 0.5 % まで。重心法(centroid)は雑音 1 % で標準偏差がガウス当てはめより小さい(4.2 対 11.8 nm)のに、段差を 19 % 縮める —— 再現性は精度ではない。位相シフト法は段差が λ/4 = 0.150 µm を越えると λ/2 跳ぶ(0.149 µm は正しく、0.151 µm で −0.300 µm)が、包絡線は跳ばない。動画の「差 +11 nm」は、段差 0.650 µm を画素の対で一度だけ読んだ値。画素ごとに独立した合成のモデルで、段差の縁のバットウイングや横方向の回折は入っていない(雑音なしの一致は同じモデルどうしの検算)。動画の文字は日本語のみ。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_interferometry_step.py)

- 使った Fullseye の op: `axes_frame` · `axes_transform` · `color_bar` · `csi_contrast_map` · `csi_design` · `csi_height_map` · `csi_stack_simulate` · `decode_fringe` · `ellipse` · `gaussian` · `measure_text` · `plot_series` · `synthesize_fringes` · `text_box` · `ticks`

</details>
</div>
</div>

<a id="d-poc-tdi-linescan"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_tdi_linescan/01_tdi_stages_defects.png"><img src="../articles/assets/poc/poc_tdi_linescan/story.ja.gif" alt="暗いラインでも TDI を積むと薄い傷が浮く(合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_tdi_linescan/11_tdi_1_vs_64_closeup.png">暗いラインでも TDI を積むと薄い傷が浮く(合成)</a></div>
<p class="vbrief">フィルムや鋼板のように流れてくるものは、ラインセンサで撮る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tdi_linescan" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 暗いラインでも TDI を積むと薄い傷が浮く(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- フィルムや鋼板のように流れてくるものは、ラインセンサで撮る。合成の冷延鋼板に薄い欠陥を仕込み、典型値のセンサの模型で暗いラインを撮ると、露光を 64 段積み重ねたときに雑音に埋もれていた傷や異物が地合いから浮かんだ。搬送と撮像の同期がずれると、積んだ像が流れてぼける。

- 合成の場面(冷延鋼板の地合いと欠陥は自分で仕込み、センサは典型値の模型、レンズは実在の型番の処方ではない自作の三枚玉の模型。実写との突き合わせはしていない)で、流れてくるフィルム・鋼板・ウェハを撮るラインセンサの TDI(時間遅延積分)を確かめる。暗いラインでは N 段ぶん露光を積む。op 6 本(`linescan`、`opsoptics` の `linescan`): `tdi_snr`(EMVA 1288 の式 21 を段数倍、電荷加算 / デジタル加算)/ `tdi_sync_mtf`(同期ずれ・ヨーの閉形式)/ `linescan_acquire`(反射率の地図を搬送して撮る: 速度誤差・ヨー・蛇行・エンコーダ同期・レンズ・雑音)/ `lens_field_profile`(像高ごとの照度と MTF を光線追跡で)/ `linescan_lens_columns` / `linescan_lens_example`。SNR と MTF の一致は、同じ模型の式と照らした実装の検算。★1 段 40 光子の暗い冷延鋼板で、2 枚撮りの時間雑音から測った SNR は式 21 と全段数で 1.2 % 以内。デジタル加算は 64 段で ×8.09(√64 = 8)、電荷加算は読み出し雑音を 1 回しか払わないので ×26.9。仕込んだ欠陥は 3 種(傷・ピンホール 4 個・異物)だけで、検出の成分が触れた種は 1 段で 0、64 段で 3(誤検出 0。ピンホールは 4 個のうち 2 個)—— 数が少ないので検出率としては読まない(検出は scipy の中央値・平滑・連結成分で組んだ)。★同期ずれ ε で像が N·ε 画素流れ、流れ方向の MTF は \|sinc(f N ε)\| —— 閉形式を先に印字し、正弦波の板で 45 条件の最大差 0.0035。速度のうねり ±3 % は自走で局所 MTF 0.637 まで落ち、エンコーダ同期で 1.000 に戻る。ヨーの幅方向のぼけ \|sinc(f N sin θ)\| はエンコーダでは直らない(9 条件で最大差 0.0017)。★同じ形の三枚玉を 57 mm の像円用(f 90)と 2/3 型用(f 35、C マウントの流用)に作って光線追跡した。ラインスキャン用は端で照度 0.976(cos⁴ だけなら 0.855、樽型歪曲 −2.9 % が ×1.111)、自作の 2/3 型の模型を流用すると像高 19.7 mm から光が届かない。像円の足りないレンズを流用すると何が起きるかを見せる章で、レンズの性能比べではない(中央の異物の CNR は C マウントの模型 2.45 がラインスキャン用 2.30 より高い)。フラットフィールド補正は列ごとのゲインなので、照度の落ちは揃えてもぼけは戻らない: 像高 14 mm の異物の CNR は C マウントで補正の前後 1.33 → 1.31(ラインスキャン用 2.49)。数字の出どころ: full の実行の値。CI の縮小の実行では掃引と板が小さくなり、同期ずれは 15 条件で最大差 0.0028、C マウントの光が届かない像高は 21.5 mm、像高 14 mm の CNR は 1.96 → 1.95(ラインスキャン用 3.07)、ピンホールは 4 個のうち 1 個になる。見出しの数は記録と照合する門がある。学習 0、較正 0、門 17 件(ほかに、定義上成り立つ照度の 3 因子の積・同じ白板で作った補正の揃い・補正の前後の変調の 3 件は検算として門に数えない)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tdi_linescan.py)

- 使った Fullseye の op: `emva_pair_statistics` · `lens_field_profile` · `lens_shading_correct` · `lens_shading_gain` · `lens_system` · `linescan_acquire` · `linescan_lens_columns` · `linescan_lens_example` · `paraxial_trace` · `relative_illumination` · `tdi_snr` · `tdi_sync_mtf`

- 用語: TDI — 移動する像に合わせて複数段の電荷または信号を加算し、ラインセンサの露光量とSNRを高める方式。

</details>
</div>
</div>

<a id="d-poc-illumination-cone-vs-na"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_illumination_cone_vs_na/02_works_by_cone.png"><img src="../articles/assets/poc/poc_illumination_cone_vs_na/story.ja.gif" alt="照明の円錐の開きで打痕や傷が見えたり消えたりする(合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_illumination_cone_vs_na/07_cone_cover.png">照明の円錐の開きで打痕や傷が見えたり消えたりする(合成)</a></div>
<p class="vbrief">鏡面に近い金属部品の浅い打痕やヘアラインの傷は、光源を替える前に、各点に届く光の円錐の開きと向きで見え方を設計できる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_illumination_cone_vs_na" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 照明の円錐の開きで打痕や傷が見えたり消えたりする(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 鏡面に近い金属部品の浅い打痕やヘアラインの傷は、光源を替える前に、各点に届く光の円錐の開きと向きで見え方を設計できる。一様な円錐とテレセンの観察の合成で、円錐の半角を 4° にすると、ヘアラインの筋が消えて傷だけが黒く残った。機材選びの地図の奥にある物理で、実写との突き合わせは未了。

- 合成の場面(各点に同じ一様な円錐が届く遠方場の照明・テレセンの観察・回折と多重反射なし)で、鏡面に近い金属部品の浅い打痕・ヘアラインの上の傷・梨地のムラが、各点に届く光の円錐の半角 α と向きを、カメラが受け取る円錐(物体側 NA、半角 β)に対してどう置くかで見えたり消えたりすることを確かめる。光源の形(リング・ドーム・同軸の拡散板など)どうしは比べていない —— 光源の形を変える前に円錐の開きと向きで明暗を設計できる、という話で、顕微鏡のケーラー照明の照明 NA と対物 NA、シュリーレン法のナイフエッジと同じ幾何。鏡面の反射は方向の球の上の等長写像なので、明るさは 2 つの球冠の交わりという閉形式になり、傾き θ が \|α − β\|/2 より小さければ見えず、(α + β)/2 を越えると暗い。op 5 本(`illumdesign` の `solid_angle_light` / `solid_angle_boundaries` / `solid_angle_brightness` / `solid_angle_sweep` / `solid_angle_render`)。閉形式とレンズの瞳の数値積分(射影立体角の重み)の差は 0.002。NA 0.033 のテレセンで、深さ 2 µm の打痕(最大傾き 0.25°)は α = β でだけ輪になり(質感なしの描画で輪のコントラスト −0.091、閉形式と 0.0001 以内。図の質感つきの像では −0.070)、α = 0.5° と 7° では閉形式の予言どおり 0 になる。ヘアラインの筋(傾きの 99 % 点 0.82°、微小面の広がりは 0.12° と置いた)を消して斜面 4° の傷だけを黒くする α は閉形式で 3.5〜6.1° と決まり、α = 4° で筋の揺れ(雑音を除いた明るさ)が α = β の 0.014 倍、傷のコントラスト −1.00。円錐を β 傾けると平らな地が 0.39 の明るさになり、打痕の左右の斜面が 0.53 と 0.25(閉形式 0.54 / 0.25)に分かれて傾きの符号が読める。梨地の斑(微小面の広がり 1.3° 対 0.8°)は α = β で −0.20、α = 7° で −0.02。露光は円錐ごとに平らな地へ合わせた(α = 0.5° は利得 10.7 倍 —— 実機ではその分だけ露光を延ばす)。★壊れる条件: 面のうねり ±0.25° があると α = β では地の揺れが打痕の沈みの 1.6 倍になり、しきい値で打痕だけを拾えない。微小面の広がり σ が 0.25° でも打痕の最良のコントラストは 0.091 から 0.031 に、1° で 0.012 に落ち、4° では α を 0.5〜3° の 4 通りから選んでも 0.001 —— 微小面の広がりが 1° を越える面では円錐の設計の効きが落ちる。照明の立体角だけを変えて同じワークを撮った比較写真は、再利用できるライセンスでは見つからなかった(実画像との突合は未了)。 **数字の出どころ: full の実行の値。CI の縮小の実行(画素と標本が少ない)では、筋の揺れが 0.006 倍、うねりの揺れが打痕の沈みの 2.1 倍、梨地の斑が α = β で −0.19 になり、門はどちらも通る。見出しの数は記録と照合する門がある。学習 0、較正 0、門 15 件(ほかに、閉形式に α = β を入れれば見えない帯が 0 になる 1 件は検算として門に数えない)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illumination_cone_vs_na.py)

- 使った Fullseye の op: `blast_normals` · `metal_mirror_rgb` · `micro_normals` · `solid_angle_boundaries` · `solid_angle_brightness` · `solid_angle_light` · `solid_angle_render` · `solid_angle_sweep` · `text_box`

</details>
</div>
</div>

<a id="d-poc-real-defect-floor"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4"><img src="thumbs/poc_real_defect_floor.jpg" alt="雑音をそろえても、実写の地では弱い欠陥の検出限界が合成の 2.03〜3.47 倍に悪化する" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_real_defect_floor/03_defect_floor_explained.mp4">雑音をそろえても、実写の地では弱い欠陥の検出限界が合成の 2.03〜3.47 倍に悪化する</a></div>
<p class="vbrief">検査の現場では、弱い欠陥がどこまで見えるかを平らな地に雑音を載せた合成画像で見積もることが多い。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_defect_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 雑音をそろえても、実写の地では弱い欠陥の検出限界が合成の 2.03〜3.47 倍に悪化する">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 検査の現場では、弱い欠陥がどこまで見えるかを平らな地に雑音を載せた合成画像で見積もることが多い。雑音の量をそろえても、実写の地では検出限界がどれも合成の 2.03 倍以上に悪くなった。限界を決めていたのは雑音ではなく、目地のような地の構造だった。

- 実写の地(レンガ)と、雑音の量をそろえた合成の地に、同じ欠陥を濃くしながら仕込む。 **雑音の量をそろえても、実写の地の検出限界は合成の 2.03〜3.47 倍(位置・振幅が既知の欠陥に対して)。数字は、この PoC に縮小の版が無いので CI と同じ実行の値(2026-11-13 の作者と独立の再実行で一致)。地は scikit-image 同梱の CC0 のテクスチャ 3 種(レンガ・草・砂利)で、製造業の部品の面ではない。白色化した検出器とは比べていない。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_defect_floor.py)

- 使った Fullseye の op: `laplace_of_gauss` · `annotate_inset` · `annotate_legend` · `ellipse` · `reflect` · `median`

</details>
</div>
</div>

<a id="d-poc-mixed-case-depalletizing"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_mixed_case_depalletizing/01_overview_same_pattern.png"><img src="../articles/assets/poc/poc_mixed_case_depalletizing/story.ja.gif" alt="混載パレットの箱を深度の段差・V 字・カラーの溝で分ける(シミュレーション)" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_mixed_case_depalletizing/08_depal_robot_video.mp4">混載パレットの箱を深度の段差・V 字・カラーの溝で分ける(シミュレーション)</a></div>
<p class="vbrief">合成の場面で、詰めて並んだ同じ柄の段ボールを、天井の深度カメラとカラーで見分けて下ろす。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_mixed_case_depalletizing" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 混載パレットの箱を深度の段差・V 字・カラーの溝で分ける(シミュレーション)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 合成の場面で、詰めて並んだ同じ柄の段ボールを、天井の深度カメラとカラーで見分けて下ろす。深度の段差では同じ柄の箱を分けられず、深度の浅い溝とカラーの暗い溝の勝ち負けは、天面の合わせ目の作り 28 通りの地図で入れ替わった。同じ柄では合わせ目が深いとカラー、切り口が広く開きテープが無く溝が浅いときだけ深度の溝が上になる。

- 大きさ・印字・テープ・ラベル・つぶれ・シュリンク包装の違う段ボールを JIS T11 パレットに 2 段に混載し、天井の RGB-D(床から 2.70 m、960 × 720)で撮る場面を 5 条件 × 10 枚作った(自作の場面で、外の実データではない)。基本の場面の箱は、縁の丸み 4 mm、天面の中央に外フラップの合わせ目の溝(0.8〜2.0 mm、すき間なし、テープはクラフト 7 割・透明 3 割)、4 割の箱は天面が 3〜8 mm ふくらむ。カラーは Blender Cycles、深度は同じ幾何から縞・パターン投影のセンサの物理(投光の影・光沢の飽和と抜け・多重反射・暗い印刷と斜面の抜け・段差の飛び点・うねり、抜けは相関した塊)で作る。天面は `depth_to_organized_points`・`bilateral_filter_depth`・`fill_holes`・`normals_from_depth`・`watersheds_marker` で切り、`ransac_plane` と `fit_rectangle2` で測る。手がかりは 5 通り(どれも同じ作者の古典的なやり方): 深度の段差 / 深度の V 字(段差で切った面を、端から端まで通る深度の浅い溝で割る。線は `crop_rectangle2` で読む)/ カラーだけ(弱い基準線)/ カラーの溝(段差で切った面を暗い溝の線で割る)/ 両方(AND)。★基本の場面の最初のコマの再現率(IoU ≥ 0.5、種 10 本の中央値)、段差 / V 字 / カラーだけ / カラーの溝 / 両方: 継ぎ目が詰まる 0.39 / 0.63 / 0.29 / 0.64 / 0.45、同じ柄 0.00 / 0.23 / 0.17 / 0.69 / 0.67、隙間あり 1.00 / 0.88 / 0.44 / 1.00 / 1.00、シュリンク 0.44 / 0.32 / 0.33 / 0.50 / 0.48、つぶれ・傾き 0.56 / 0.60 / 0.48 / 0.74 / 0.62。見なかった種 3〜9 だけでは、継ぎ目が詰まる 0.33 / 0.60 / 0.29 / 0.57 / 0.40(V 字のほうがわずかに上)、同じ柄 0.00 / 0.17 / 0.17 / 0.71 / 0.67。外れ(割りすぎ)の中央は V 字が 1 枚あたり 2.5〜9.0 件、カラーの溝は 0。継ぎ目が詰まって高さが揃うと深度の段差は消える。継ぎ目が詰まるでは V 字とカラーの溝はほぼ同じだけ見つけ、カラーの溝は割りすぎない。同じ柄では V 字が合わせ目でも割って少なくなる。★合わせ目の地図(継ぎ目が詰まる・同じ柄、種 3〜5 の中央、全部の箱の合わせ目をそろえた 28 通り): 溝の深さ 0.2 / 0.5 / 1.0 / 2.0 mm × 切り口のすき間 0 / 0.5 / 1.5 mm × テープ(クラフト / 透明 / 無し)。同じ柄では、クラフトテープかテープ無しで溝が 1 mm 以下なら V 字はカラーの溝と同じか上(クラフト 0.5 mm で 1.00 対 0.83)、溝が 2 mm になると V 字が崩れてカラーの溝が勝つ(クラフト 2 mm で 0.29 対 0.83)。すき間 1.5 mm・テープ無し・溝 1 mm 以下では、カラーの溝も合わせ目の暗い線で割って崩れ、V 字が上(溝 1 mm で V 字 1.00 対 0.71、0.2・0.5 mm で 1.00 対 0.83。すき間 0.5 mm では同点)。透明テープでは V 字がすき間なしでも 0.57〜0.67 に下がり、すき間が開くとカラーの溝も下がって升目ごとにまちまち(すき間 0.5 mm・溝 2 mm では両方とも 0.29〜0.43)。継ぎ目が詰まるでは差が小さく、0.57〜0.82 の間で入れ替わる。基本の場面は合わせ目の深い側(0.8〜2.0 mm)ですき間が無く、カラーの溝に有利に寄っていた。★場面の作りへの依存: 縁の丸みを 4 → 2 → 1 mm にすると、同じ柄の V 字は 0.29 → 0.00 → 0.00、合わせ目とふくらみを外すと 0.83(数値の描画、種 5 本)。閾値 `VALLEY_MIN` 0.5 mm は種 0〜2 を見てから置き、1.3 mm から上では V 字は効かない。主張の門(V 字・カラーの溝 > 段差、カラーだけ < カラーの溝、同じ柄で V 字 < カラーの溝、継ぎ目が詰まるでカラーの溝の外れ < V 字の外れ、成功率、地図の 3 升目)は結果を見てから置いた(基本の場面は全部の種と見なかった種の両方で、地図は種 3 本で確かめる)。隙間ありの最低線(≥ 0.85)は段差と両方に元からあり、カラーの溝は結果を見てから足した。Blender では 1.00 だが、CI の代用カラー(種 0)では 0.86 で余裕は 0.01。★1 個ずつ下ろす繰り返し(種 10 本、吸着パッド 160 × 80 mm、失敗は人が直して先へ)の成功率は 継ぎ目が詰まる 0.36 / 0.44 / 0.31 / 0.58 / 0.53、同じ柄 0.12 / 0.28 / 0.23 / 0.53 / 0.44、つぶれ・傾き 0.32 / 0.28 / 0.26 / 0.48 / 0.41、隙間あり 0.91 / 0.61 / 0.33 / 0.90 / 0.89。成否は物理の模擬ではなく規則で判定した(パッドの足跡が 2 箱にまたがる = 二重取り、足跡が縁からはみ出す・天面の当てはめ残差 6 mm 超・引きはがしのモーメント比 > 1 = 取り落とし、上に箱が載る = 引っかけ、箱 + 手先の道具 1.8 kg が可搬 12.5 kg を超える = 可搬超過 —— 11 kg の品種 D は 12.8 kg で超える)。★実データの章: HOPE(能動ステレオ式の深度カメラの実深度、val 50 枚・箱型の物体の面 325、卓上の玩具の食品箱を斜め 0.5〜1 m から)で、同じ op の組(切り分けの手順と閾値は別実装)の平面 → 矩形を BOP の真の姿勢と寸法で採点し、再現率 0.705、長辺の誤差 中央 −2.0 mm(\|誤差\| 中央 5.6 mm)、法線 2.6°、誤検出 43 件/枚(背景 1395・箱でない物 622・採点した箱の別の面 118・隠れの多い箱 19 件)。継ぎ目で割るやり方は HOPE では一度も割らなかったので、この章は見出しの主張を支えない。出典表示: Tyree, Tremblay, To, Cheng, Mosier, Smith, Birchfield, IROS 2022(BOP 形式)。同梱の `dataset_info`.md は「Licensed under the CC BY-NC-SA 4.0 license」、BOP の配布ページは「license: CC BY-SA 4.0」と食い違うので非商用に倒し、数値だけを載せて画像は出さない。動画(約 48 秒)は条件ごとに「カラーの溝」の成功の手と失敗の手を、UR10e(MuJoCo Menagerie のモデル、BSD-3-Clause、配色は無地に変更。各社とは無関係で、推薦・保証を意味しない)を走行軸に載せて逆運動学で動かして見せる。限界: 場面と閾値は同じ作者が作った(縁の丸み・合わせ目の作りに外の根拠は無い。透明テープは深度にもカラーにも素通しと仮定)。CI の代用カラーではカラーを使うやり方の順位が入れ替わるので、CI はカラーを使う主張を代用カラーでは測らない。★数字の出どころ: 上の数字はどれも 2026-11-22 の手元の full 実行(Blender のカラー、種 10 本、地図は種 3〜5)の値。最初のコマは 2026-11-15 に CPU で描き直した物で、それによりシュリンクのカラーだけが 0.35 → 0.33 に動いた。CI(縮小版)は、深度だけの主張(深度の V 字 > 深度の段差)を種 0 と調整に使っていない種 3〜5 で測り、見出しのカラーの主張(カラーの溝 vs 深度、勝ち負けは合わせ目の作りで入れ替わる)は full の記録を読む門で確かめる(測り直しではない)。手元に Blender の描画があれば縮小版でも種 3〜5 でカラーの溝 > 深度の段差を測る(2026-11-13: 継ぎ目が詰まる 0.71 対 0.45、同じ柄 0.71 対 0.00)(2026-11-13、作者と独立の検証の指摘で足した)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_mixed_case_depalletizing.py)

- 使った Fullseye の op: `depth_to_organized_points` · `bilateral_filter_depth` · `fill_holes` · `normals_from_depth` · `watersheds_marker` · `ransac_plane` · `fit_rectangle2` · `crop_rectangle2` · `area_intersection_rectangle2`

</details>
</div>
</div>

<a id="d-poc-tem-ctf-thon-rings"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png"><img src="../articles/assets/poc/poc_tem_ctf_thon_rings/story.ja.gif" alt="実写の電顕像から焦点外れを推定、著者の値と 0.21 % 以内" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_tem_ctf_thon_rings/17_real_cover.png">実写の電顕像から焦点外れを推定、著者の値と 0.21 % 以内</a></div>
<p class="vbrief">透過電子顕微鏡の像は、焦点の外し方によって細部の明暗が反転する。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_tem_ctf_thon_rings" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写の電顕像から焦点外れを推定、著者の値と 0.21 % 以内">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 透過電子顕微鏡の像は、焦点の外し方によって細部の明暗が反転する。この結像を組み立てて公開の実写から焦点外れを推定すると、著者の解析ソフトの値と 0.21 % 以内で一致した。同じ推定は材料や半導体の電顕でも膜のリングから焦点を合わせるのに使うが、確かめたのは生物試料の公開データだけ。

- 透過電子顕微鏡は薄い試料を透けた電子の位相を、球面収差 Cs と焦点外れ Δf で強度に変える。その変え方 CTF = −sin(χ + arcsin w) は周波数ごとに符号が入れ替わり、パワースペクトルに零点の同心円(Thon リング)を描く。op 11 本(`temsim`、`opsoptics` の `tem`): `tem_wavelength` / `tem_scherzer` / `tem_ctf` / `tem_ctf_profile` / `tem_projected_potential` / `tem_amorphous_film` / `tem_image_weak_phase` / `tem_multislice` / `tem_power_spectrum` / `tem_ctf_estimate` / `tem_ctf_correct`。結像は `coherent_image` に瞳 e^{iχ} を渡し、電子の散乱因子は `pxrd` の X 線の因子から Mott–Bethe で作り、リングの周期の初期値は k² について不等間隔の標本に `lomb_scargle`、フレームの位置合わせは `phase_correlation_fft`(どれも既存の op)。波長は公表値と 5 桁(300 kV で 1.9687 pm、補正なしは 13.7 % 長い)、零点は閉形式と 1.7E-12 Å⁻¹、Scherzer 焦点の最初の零点は 2.493 Å = 0.6580 Cs^¼ λ^¾、正弦位相格子の回折は `J_n`(φ₀)² と 1.6E-13。Si の平均内部ポテンシャルは中性原子の値 13.71 V に対して 13.83 V(実測 12.48 V より高いのは結合の分)。★Cu の `f_e`(0) は 10.5 % 小さい(X 線の当てはめの限界)。像が投影ポテンシャルに最もよく似る焦点は 900 Å で Scherzer 842 Å の 7 % 以内、正焦点では細部が反転する(相関 −0.30)。合成の写真 4 枚で Δf を 13 Å 以内、非点収差を 50 Å・5.2° 以内で回収し、jackknife の σ が誤差を覆う(\|誤差\| / σ は最大 2.6)。雑音だけ・線量不足・正焦点の近く・タイルが 9 枚しかなく別の谷に落ちた当てはめ、の 4 例はすべて拒否。画素寸法を 2 % 間違えると Δf は 1.039 倍(閉形式 1.0404)。ドリフトした 10 枚は和にするとずれの向きのリングが消え(当てはまりの分解能 15.6 Å)、合わせると戻る(5.3 Å)。位相反転で投影ポテンシャルとの相関は 0.09 → 0.84、ウィーナーで 0.87、Δf を 10 % 間違えると 0.10。★実写の非点収差は `part2_001` で 304 対 110 Å と合わない。CTFFIND3 も推定のソフトで真値ではなく、下の差は解析ソフトどうしの差(`part2_001` の CTFFIND3 対 RELION で 36.5 Å、Gctf 対 CTFFIND3 で平均 40 Å)と同じ桁。★実写(EMPIAR-10028、CC0)3 枚で、著者の CTFFIND3 の値と −55 / +65 / −0.5 Å(0.21 % 以内)。数字の出どころ: 合成の数は full の実行値で、見出しは full / CI の縮小実行それぞれの HEADLINE 記録と照合する。実写の数は手元の実行の記録値で、CI はデータを持たず記録値を照合して印字する。学習 0、較正 0、門 39 件(実写のデータがあるとき。CI は 34 件)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tem_ctf_thon_rings.py)

- 使った Fullseye の op: `tem_amorphous_film` · `tem_ctf` · `tem_ctf_correct` · `tem_ctf_estimate` · `tem_ctf_profile` · `tem_image_weak_phase` · `tem_multislice` · `tem_power_spectrum` · `tem_projected_potential` · `tem_scherzer` · `tem_wavelength` · `text_box`

- 用語: Thon rings — TEM像のパワースペクトルに現れる同心円で、CTFの零点と符号反転を反映し、デフォーカスや非点収差の推定に使う。; CTF — 透過電子顕微鏡で、試料の空間周波数成分が収差とデフォーカスにより像へどの符号・強さで伝わるかを表す関数。

</details>
</div>
</div>

<a id="d-poc-sam-hybrid-bonding-voids"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png"><img src="../articles/assets/poc/poc_sam_hybrid_bonding_voids/story.ja.gif" alt="接合面のボイドを超音波の位相で見つける(シミュレーション)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_sam_hybrid_bonding_voids/03_amplitude_vs_phase.png">接合面のボイドを超音波の位相で見つける(シミュレーション)</a></div>
<p class="vbrief">積み重ねたチップの接合面にできる小さなボイドを超音波顕微鏡で探す、シミュレーションである。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sam_hybrid_bonding_voids" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 接合面のボイドを超音波の位相で見つける(シミュレーション)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 積み重ねたチップの接合面にできる小さなボイドを超音波顕微鏡で探す、シミュレーションである。直径 16 µm 以上のボイドは、反射の位相の像で反転して光った。明るさの像では、小さなボイドの多くが良品に紛れる。

- 厚さ 100 µm の Si のダイの下の接合面(SiO2 1 + 1 µm、直径 40 µm・ピッチ 80 µm の Cu パッド 1 + 1 µm)に直径 5〜24 µm のボイドを置き、水 1 mm・F# 3 の集束探触子の SAM(走査型超音波顕微鏡) で撮る。エコーは層の伝達行列(Airy の再帰・時間領域の経路の和・光学の薄膜の式と 1e-12 で照合済み)。★★接合面の期待時刻で読んだ位相は、誘電体 −91°・Cu パッド +84°(薄い層は直交)、ボイドは誘電体の中 −175°・パッドの上 +159°(反転)。★★振幅の像ではボイド 12 個中 8 個が良品の画素の明るさの範囲に隠れる。直交の背景に反転のエコーが直角に足されるので、9〜16 µm のボイドの振幅の変化は 0.4〜3.5σ、位相を使う変化は 3.0〜8.9σ。位相の像で反転と読む画素は 16 µm 以上のボイドすべてで、良品 26,724 画素中 1 画素。★従来の「\|RF\| 最大の 1 点の符号」は無傷の Cu パッドで 140〜400 MHz の間に 5 回転ぶ。★最適周波数は閉形式 (k/a)·sqrt(log2(1 + a² ln2/(β k²)))(10 µm で 139.16 MHz、総当たりと一致)、表面エコーの裾がゲートに入る下限 130 MHz。★★POD(â vs a、88 個): 位相を使う検出の a90/95 は 150 / 200 / 300 MHz で 12.4 / 13.9 / 57.6 µm、振幅だけは 16.6 / 19.3 / 101.6 µm(300 MHz の値はどちらも、試したボイドの最大 34 µm の外への外挿で、優劣を比べない。300 MHz の POD 曲線は 4〜24.5 µm で位相が振幅を下回る。位相が良いと言えるのは、試した範囲の内側の 150 / 200 MHz だけ。同じ基準・同じ閾値の規則。2026-11-15、外部レビューの指摘で優劣の門から 300 MHz を外した)。1-D 平面波・縦波だけ・ガウスの横 PSF・屈折の収差なし・Si の減衰 0(未確認)・kissing bond なしの合成であることは docstring に明記。検査 16 件・約 15 秒。数字の出どころ: 合成の値で、この PoC に縮小の版は無く CI も同じ実行をする(2026-11-13 の作者と独立の再実行で a90/95 が一致)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sam_hybrid_bonding_voids.py)

- 使った Fullseye の op: `acoustic_layer_stack` · `acoustic_interface_coefficients` · `acoustic_material_table` · `pulse_echo_ascan` · `echo_phase_polarity` · `sam_cscan` · `sam_frequency_tradeoff` · `pod_ahat_fit` · `pod_from_ahat` · `pod_false_call`

- 用語: SAM — 集束した超音波を試料上で走査し、反射波の振幅・位相・到達時間から内部界面や欠陥を画像化する装置。; Airy — 平行平板内で繰り返す多重反射を無限級数として合成し、透過率を表す式。

</details>
</div>
</div>

<a id="d-poc-lidar-terrain-change"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_lidar_terrain_change/15_real_dod_still.png"><img src="../articles/assets/poc/poc_lidar_terrain_change/story.ja.gif" alt="2 時期の航空 LiDAR: 系統差を引かないと全面が掘れて見える" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_lidar_terrain_change/13_real_dod.png">2 時期の航空 LiDAR: 系統差を引かないと全面が掘れて見える</a></div>
<p class="vbrief">公開の航空 LiDAR で同じ公園を別々の年に測った地面を引き算すると、区画全体が沈んだように見え、全面が掘れたことになった。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_lidar_terrain_change" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 2 時期の航空 LiDAR: 系統差を引かないと全面が掘れて見える">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開の航空 LiDAR で同じ公園を別々の年に測った地面を引き算すると、区画全体が沈んだように見え、全面が掘れたことになった。平坦部で 0.183 m の系統差を合わせると、残るのは建物まわりの変化だけ。合成の斜面では、変化した場所が視野の大きな割合を占めると、位置合わせが変化そのものを吸い込んで土量が潰れた。

- 公開の航空 LiDAR(USGS 3DEP、セントルイス Forest Park の 500 m 四方、2012 年と 2017 年、public domain)の地面点を、Fullseye の `elevation_map` で 1 m セルの平均標高にして引き算した。そのまま引くと区画全体が 0.183 m 沈んで見え、両時期に地面点のある 130595 セルで偽の正味 −23619 m3 が立つ。平坦部(傾斜 5 度未満)の中央値で合わせると正味は +280 m3(1 セルあたり NMAD 0.049 m の 4 %)まで落ち、残るのは美術館まわりの変化域(有効セルの 2.1 %)だけ。系統差の原因は決められず(ジオイドの差で説明できるのは +0.027 m だけ)、変化域が実の変化か分類の差かも決められない。合成の斜面(傾斜 25 度、既知体積の掘削と堆積)では、予想した「斜面では cos だけ体積が縮む」は外れで、掘削体積の誤差は傾斜 0〜40 度でどれも −0.011 %。壊れたのは合わせ方のほうで、変化域が視野の 33 % もあると全対応の位置合わせが変化そのものを吸い、正味土量は真値 −30.4 m3 に対し −3.8 m3 まで潰れた(変化なしの対照ですら偽の掘削 83.8 m3)。数字の出どころ: 合成の数はこの PoC の実行値で、見出しの数は記録と照合する門がある。実データの数は 2026-11-15 の手元の実行の記録値で、CI はデータを持たず記録値の形だけを見る。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lidar_terrain_change.py)

- 使った Fullseye の op: `chamfer_distance` · `color_bar` · `dem_hillshade` · `dem_slope` · `elevation_map` · `estimate_normals` · `estimate_oriented_normals` · `fit_plane_3d` · `icp_point2point_3d` · `median` · `ransac_plane` · `text_box` · `voxel_grid_downsample`

- 用語: LiDAR — レーザー光の往復時間などから対象までの距離を測り、周囲の三次元点群を得るセンサ。

</details>
</div>
</div>

<a id="d-poc-moire-alignment"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png"><img src="../articles/assets/poc/poc_moire_alignment/story.ja.gif" alt="見えない格子 2 枚を重ね、モアレ縞で nm のずれを読む(合成)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_moire_alignment/09_overlay_cover.png">見えない格子 2 枚を重ね、モアレ縞で nm のずれを読む(合成)</a></div>
<p class="vbrief">半導体の露光では、マスクとウェハをナノメートルの精度で重ねる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_moire_alignment" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 見えない格子 2 枚を重ね、モアレ縞で nm のずれを読む(合成)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 半導体の露光では、マスクとウェハをナノメートルの精度で重ねる。カメラのぼけで見えない細かい格子どうしを重ねると縞が現れ、白色雑音だけの合成ではナノメートル刻みのずれを誤差 0.08 nm で読んだ。公表の位置合わせ精度はこれよりずっと粗く、マークの非対称やギャップなどの系統誤差で決まるが、この合成には入っていない。

- リソグラフィやナノインプリントでマスクとウェハを nm で重ねる位置合わせ。ピッチの僅かに違う 2 枚の格子(マスク 2.00 µm、ウェハ 2.04 µm)はどちらもカメラのぼけで消えるが(直接の像の標準偏差 9E-6)、重ねると周期 102 µm の縞が現れ、ずれを 50 倍に拡大する。op 8 本(`moirealign`、`opsoptics` の `moire_align`): `moire_magnification` / `moire_talbot_gap` / `moire_overlay_image` / `moire_phase`(ロックイン = 既知の周波数での最小二乗、または Takeda の FFT 法)/ `moire_phase_to_shift` / `moire_differential_shift` / `moire_mark_read`(単一・差動・2 次元の 4 象限)/ `moire_phase_crlb`。★拡大率はどちらが動くかで違い、像から測ってウェハ 50.000・マスク 51.000(よく書かれる M = `p_w`/\|Δp\| はマスクが動く場合)。1 nm の階段 11 段をモアレは誤差 RMS 0.08 nm で読み、Monte-Carlo の標準偏差は位相の下限(Rife–Boorstyn × Hann の 1.5 × 基準像の 2 倍)と比 1.00。★比べ手(解像できる 20 µm の線の相互相関 + 放物線補間)の誤差 RMS は、1 nm の階段で 1.0 nm(モアレの 12 倍)、40 nm ずらすと 6.95 nm(91 倍)と、選んだずれで変わる。**その大半は放物線の偏り(ずれの 17 % 小さく読む)**で、偶然の誤差だけなら 0.077 対 0.192 nm の 2.5 倍しか違わない(内訳を分けて出す)。カメラを粗くすると(画素 0.5 → 2 µm)相互相関は 2.3 倍悪化し、モアレは揺れの範囲で変わらない(0.080 → 0.063 nm、相互相関は 0.211 → 0.487 nm、24 回)。逆向きのピッチ差の 2 対の差動は、マーク全体の流れ 300 nm(単一の対は 300/M = 6.2 nm 狂う)と照明の傾き 30 % を 0.022 nm 以内に消し、カメラの倍率を 2 % 間違えても +0.007 nm(換算はピッチだけで決まる。相互相関は 2 % そのまま狂う)。4 象限の 2 次元マークは (11.95, −25.00) nm と読んだ。読みはピッチ 1 つ(差動は 1.01 µm)で折り返し、粗い相互相関で次数を決めると 0〜5 µm を 0.14 nm で読む。近接ギャップではタルボ距離(周期 p の格子像がレンズなしで再生する距離 2p²/λ) = 14.5 µm で縞が戻り半分で符号が反転、反転を跨ぐと読みが半周期(1020 nm)跳ぶ。★正直な限界: 0.1 nm 級は白色雑音だけの床で、公表の位置合わせ精度 10〜30 nm はマークの非対称・ギャップ・傾きなどの系統誤差が決める。数字の出どころ: 2026-11-15 の full 実行値。CI の縮小実行では一部が少し違い、見出しの数は full / reduced それぞれの記録と照合する門がある。学習 0、較正 0、門 33 件。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_moire_alignment.py)

- 使った Fullseye の op: `arrow` · `axes_frame` · `axes_transform` · `data_to_pixel` · `grid_lines` · `legend_box` · `moire_differential_shift` · `moire_magnification` · `moire_mark_read` · `moire_overlay_image` · `moire_phase` · `moire_phase_crlb` · `moire_phase_to_shift` · `moire_talbot_gap` · `nice_ticks` · `plot_series` · `text_box` · `ticks`

- 用語: Moiré — 周期や向きがわずかに異なる二つの模様を重ねたとき、差の空間周波数として現れる長周期の縞。

</details>
</div>
</div>

<a id="capabilities"></a>
## できること

102 件。それぞれ説明のページ(使い方と限界)と、走る例へのリンクです。

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><img src="../articles/assets/poc/poc_surface_defect_classifiers/story.ja.gif" alt="見つける" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">見つける</div>
<details markdown="1">
<summary>くわしく</summary>

- 領域を切り出して、選んで、数える: [説明](../capabilities/blob-and-region.md) · 例 [`poc_cell_counting`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_cell_counting.py) · [`poc_particle_sizing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_particle_sizing.py) · [`poc_real_coin_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_coin_metrology.py) · [`poc_dense_bubble_count`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dense_bubble_count.py)
- 圃場の RGB から作物と雑草を色と肌理で分け、雑草の被度を宣言した境で段階にする(学習器なし): [説明](../capabilities/crop-weed-cover-grade.md) · 例 [`poc_weed_rice_ratio`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weed_rice_ratio.py)
- X 線の 2 つのエネルギーで厚みと材質を分ける(デュアルエナジー / フォトンカウンティング: スペクトル → 窓 → 基底分解 → 実効 Z): [説明](../capabilities/dual-energy-xray-material-discrimination.md) · 例 [`poc_dual_energy_xray`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dual_energy_xray.py)
- 画像の中の文字を、正しい文字列に合わせて直す: [説明](../capabilities/fix-text-in-images.md) · 例 [`fix_text_in_image`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/fix_text_in_image.py) · [`poc_glyph_typo_detection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_glyph_typo_detection.py)
- 良品を並べて「いつもと違う」を言う(良品統計の変動モデル、誤検出率の宣言つき): [説明](../capabilities/good-sample-variation-model.md) · 例 [`poc_good_sample_variation_model`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_good_sample_variation_model.py) · [`anomaly_eval_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/anomaly_eval_metrics.py)
- OCR の前処理(傾き補正・局所 2 値化・行の切り出し): [説明](../capabilities/ocr-preprocessing.md) · 例 [`gallery2d_segmentation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/gallery2d_segmentation.py) · [`poc_matrix_code_reading`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_matrix_code_reading.py) · [`gallery2d_region`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/gallery2d_region.py)
- 良品だけから学んで外れたパッチを指す(古典特徴の「位置ごとの正規分布」と「記憶バンク」、再現率を保証する運用点): [説明](../capabilities/patch-feature-anomaly-detection.md) · 例 [`poc_patch_anomaly`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_patch_anomaly.py) · [`anomaly_eval_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/anomaly_eval_metrics.py)
- PL 像で細い溝が見えなくなる理由を、キャリア拡散の PSF と欠陥の種類で切り分ける(Si ウェハ・太陽電池の PL/EL 検査): [説明](../capabilities/pl-carrier-diffusion-visibility.md) · 例 [`poc_si_wafer_pl_defect_visibility`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_si_wafer_pl_defect_visibility.py)
- 小さな点状の目標を見つけて、副画素で位置を出す: [説明](../capabilities/point-target-detection.md) · 例 [`poc_search_sweep_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_search_sweep_width.py) · [`poc_astro_photometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_astro_photometry.py)
- 照明むら・ハイライト・遮蔽に強いテンプレート照合(明るさの変化の向きを符号にして比べ、決まらないテンプレートは拒否する): [説明](../capabilities/robust-code-matching.md) · 例 [`poc_code_matching_breakdown`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_code_matching_breakdown.py)
- ハイブリッド接合のボイドを、超音波のエコーの明るさでなく位相で見つける(走査型音響顕微鏡の C スキャン・周波数の取引・POD): [説明](../capabilities/sam-bond-voids.md) · 例 [`poc_sam_hybrid_bonding_voids`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sam_hybrid_bonding_voids.py)
- 既知の 3-D 部品を点群から 6 自由度で見つける: [説明](../capabilities/six-dof-surface-pose.md) · 例 [`poc_registration_basin`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py) · [`poc_real_tless_6dof`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_tless_6dof.py)
- 表面の凹凸欠陥を、照明の設計から検出まで: [説明](../capabilities/surface-defects-with-lighting.md) · 例 [`illumination_design_demo`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/illumination_design_demo.py) · [`photometric_stereo`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/photometric_stereo.py) · [`poc_bump_coplanarity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bump_coplanarity.py) · [`poc_surface_defect_classifiers`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_surface_defect_classifiers.py)
- 位置決め(テンプレート照合で測定線を追従させる): [説明](../capabilities/template-alignment.md) · 例 [`poc_template_tracking`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_template_tracking.py) · [`gallery2d_contour_measure`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/gallery2d_contour_measure.py) · [`poc_search_sweep_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_search_sweep_width.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_telecentric_metrology/08_real_alignment_plate.png"><img src="../articles/assets/poc/poc_telecentric_metrology/story.ja.gif" alt="測る" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">測る</div>
<details markdown="1">
<summary>くわしく</summary>

- 平面ターゲットの多視点から内部行列 K を推定する(Zhang 法): [説明](../capabilities/camera-intrinsics-calibration.md) · 例 [`camera_intrinsics_calibration`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/camera_intrinsics_calibration.py) · [`poc_caltab_chain_truth`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_caltab_chain_truth.py)
- 複素平面を「面」で見る(位相彩色・吸引域・脱出時間・翼まわりの流れ): [説明](../capabilities/complex-plane-fields.md) · 例 [`poc_complex_plane_fields`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_complex_plane_fields.py)
- 周期パターンが標本化格子で折り返す距離と、縞の上で狂う衝突時間を閉形式で測る(複眼・検査カメラ): [説明](../capabilities/compound-eye-aliasing-and-ttc.md) · 例 [`poc_zebra_stripes_fly_eye`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zebra_stripes_fly_eye.py)
- カメラのデータシートの数を EMVA 1288 の手順で測り直し、カメラの中の前処理がその数をどれだけ動かすかを見る(Linear と General): [説明](../capabilities/emva1288-camera-datasheets.md) · 例 [`poc_emva1288_sensor`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_emva1288_sensor.py) · [`poc_emva1288_in_camera_processing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_emva1288_in_camera_processing.py)
- 本来まっすぐな線から歪み係数を推定する(plumb-line、チェッカー不要): [説明](../capabilities/estimate-lens-distortion.md) · 例 [`estimate_lens_distortion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/estimate_lens_distortion.py)
- フーリエ・タイコグラフィ(LED の斜め照明の像の組 → 位相回復で高 NA の振幅と位相、収束しなければ拒否): [説明](../capabilities/fourier-ptychography.md) · 例 [`poc_fourier_ptychography`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fourier_ptychography.py)
- 地球規模の座標に載せる(ECEF・高さの基準・局所 ENU): [説明](../capabilities/geodetic-frames.md) · 例 [`poc_geodetic_height_frames`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_geodetic_height_frames.py) · [`poc_geodetic_benchmarks_real`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_geodetic_benchmarks_real.py) · [`dem_geodesy_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/dem_geodesy_tour.py)
- 格子干渉計(タルボ・ロー)で透過・微分位相・暗視野の 3 像を分ける: [説明](../capabilities/grating-interferometry.md) · 例 [`poc_grating_interferometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_grating_interferometry.py)
- 工業用 OCT(干渉スペクトル → k 線形化 → 分散補償 → A / B スキャン → 群屈折率で層厚): [説明](../capabilities/industrial-oct.md) · 例 [`poc_industrial_oct`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_industrial_oct.py)
- 円形部品の内径を mm まで測る: [説明](../capabilities/inner-diameter-in-mm.md) · 例 [`example_inner_diameter_mm`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_inner_diameter_mm.py) · [`poc_dimensional_inspection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dimensional_inspection.py) · [`poc_real_coin_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_coin_metrology.py)
- 間接 ToF(位相方式)の多周波アンラップと壊れ方(折り返し・多重反射・縁の混合・高調波・背景光): [説明](../capabilities/itof-multifreq.md) · 例 [`poc_itof_multifreq`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_itof_multifreq.py)
- レーザー光切断の誤差の床はスペックルが決める(コヒーレント結像・スペックルの統計・三角測量の不確かさ): [説明](../capabilities/laser-speckle-floor.md) · 例 [`poc_laser_line_speckle_floor`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_laser_line_speckle_floor.py)
- 要求からレンズを決める(設計が要るか、市販で足りるか): [説明](../capabilities/lens-choice-from-requirements.md) · 例 [`lens_design_start`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/lens_design_start.py)
- 凹みの相互反射で縞投影と ToF が外れる量を、撮る前に予測する(大域光輸送・直接と大域の分離・マイクロ位相シフト): [説明](../capabilities/light-transport.md) · 例 [`poc_interreflection_fringe_error`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_interreflection_fringe_error.py)
- 画素ごとの直交復調(ロックイン・時間相関イメージセンサ → 振幅・位相・直流、リング照明の法線・符号化照明の分離・熱波): [説明](../capabilities/lockin-demodulation.md) · 例 [`poc_lockin_imaging`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lockin_imaging.py)
- その数字のうち、いくつが測り方のものか(ゲージ R&R と測定の不確かさ): [説明](../capabilities/measurement-system-and-uncertainty.md) · 例 [`poc_measurement_system_analysis`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_measurement_system_analysis.py)
- モアレで位置合わせ(ピッチの僅かに違う 2 枚の格子 → 縞の位相 → nm のずれ、差動と Talbot ギャップ): [説明](../capabilities/moire-alignment.md) · 例 [`poc_moire_alignment`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_moire_alignment.py)
- 光沢面の µm の凹みを縞の鏡像で測る(位相計測デフレクトメトリ: 縞 → 位相 → 傾き → 曲率): [説明](../capabilities/phase-measuring-deflectometry.md) · 例 [`poc_phase_measuring_deflectometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_phase_measuring_deflectometry.py)
- 光弾性で応力を測る(応力場 → 縞 → 偏光像 → 位相差と主軸): [説明](../capabilities/photoelasticity.md) · 例 [`poc_photoelasticity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photoelasticity.py)
- 3-D 点群から平面度を出す: [説明](../capabilities/planarity-from-point-cloud.md) · 例 [`geometry_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/geometry_metrology.py) · [`poc_bump_coplanarity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bump_coplanarity.py) · [`poc_scan_to_bim_asbuilt`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_scan_to_bim_asbuilt.py)
- どの大きさなら見つかるか(検出確率 POD と a90/95、MIL-HDBK-1823A): [説明](../capabilities/probability-of-detection.md) · 例 [`poc_pod_lighting`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pod_lighting.py)
- 傷や突起に引きずられない平均線を引く(ロバストなガウス回帰・スプラインフィルタ、断面と面): [説明](../capabilities/robust-gaussian-spline-profile-filter.md) · 例 [`poc_robust_profile_filter`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_robust_profile_filter.py) · [`example_robust_profile_filter`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_robust_profile_filter.py)
- 微細スクラッチを見つけて、幅を測る: [説明](../capabilities/scratch-detection-and-width.md) · 例 [`example_scratch_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_scratch_width.py) · [`poc_crack_width`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crack_width.py) · [`poc_solar_el_inspection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_solar_el_inspection.py)
- SEM の明るい縁が寸法をどれだけ太らせるかを、真値つきで測る: [説明](../capabilities/sem-edge-effect-metrology.md) · 例 [`poc_sem_wafer_defect_edge_bias`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_wafer_defect_edge_bias.py)
- 同じ粒子を走査像と透過像で測り、二つの寸法偏りを比べる: [説明](../capabilities/sem-tem-same-particle.md) · 例 [`poc_sem_tem_same_particle`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_tem_same_particle.py)
- 逐次光学設計の指標(理想レンズ面 → 囲みエネルギー → 子午/球欠 MTF → スルーフォーカス MTF): [説明](../capabilities/sequential-lens-design-metrics.md) · 例 [`optical_design_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/optical_design_metrics.py) · [`poc_zoom_configurations`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_zoom_configurations.py) · [`poc_lens_global_search`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_global_search.py) · [`poc_lens_merit_operands`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_merit_operands.py) · [`poc_lens_solves_afocal`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_solves_afocal.py)
- 黒光沢とガラスの形を偏光で測る(偏光からの形状復元・曖昧さの集合・屈折率の推定): [説明](../capabilities/shape-from-polarization.md) · 例 [`poc_shape_from_polarization`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_shape_from_polarization.py)
- 実物の画像から物理モデルの係数を合わせる(sim-to-real 較正)—— 画像が決めない係数には数を出さず、決まる組み合わせと理由を返す: [説明](../capabilities/sim-to-real-calibration.md) · 例 [`simcal_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/simcal_tour.py) · [`simcal_checks_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/simcal_checks_tour.py)
- 画像から寸法をサブピクセルで測る: [説明](../capabilities/subpixel-2d-metrology.md) · 例 [`poc_dimensional_inspection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dimensional_inspection.py) · [`poc_screw_thread_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_screw_thread_metrology.py) · [`poc_calipers_under_illusion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_calipers_under_illusion.py)
- テレセントリックレンズと寸法計測(主光線の傾き → 高さで変わる倍率 → ケラレとぼけ): [説明](../capabilities/telecentric-metrology.md) · 例 [`poc_telecentric_metrology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_telecentric_metrology.py)
- 仮想の透過電子顕微鏡(電子の波長 → CTF → 位相コントラストの像 → Thon リングから焦点外れを推定 → 補正): [説明](../capabilities/tem-phase-contrast-and-ctf.md) · 例 [`poc_tem_ctf_thon_rings`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tem_ctf_thon_rings.py)
- 地形の傾き・水の流れ・見通しを測る: [説明](../capabilities/terrain-and-visibility.md) · 例 [`poc_dem_terrain`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dem_terrain.py) · [`dem_terrain_analysis_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/dem_terrain_analysis_tour.py)
- 同じ3次元場面を間接ToFと直接ToFで測る: [説明](../capabilities/tof-camera.md) · 例 [`poc_tof_camera`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tof_camera.py)
- 仮想 SEM —— 電子と固体の相互作用をモンテカルロで解き、加速電圧・検出器・帯電で像と線幅がどう変わるかを実測値で採点しながら見る: [説明](../capabilities/virtual-sem-monte-carlo.md) · 例 [`poc_virtual_sem_kv_cd_bse`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_virtual_sem_kv_cd_bse.py)
- 3-D スキャンから体積・土量を出す: [説明](../capabilities/volume-from-3d-scan.md) · 例 [`poc_stockpile_volume`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_stockpile_volume.py) · [`poc_lidar_terrain_change`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lidar_terrain_change.py)
- 絵では確かめられないもの(積分器の次数・リアプノフ指数・分岐・相関次元・極小曲面): [説明](../capabilities/what-a-picture-cannot-check.md) · 例 [`poc_what_a_picture_cannot_check`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_what_a_picture_cannot_check.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_polarization_specular/09_glare_removed_label.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_polarization_specular/10_glare_cover.png"><img src="../articles/assets/poc/poc_polarization_specular/story.ja.gif" alt="光と色" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">光と色</div>
<details markdown="1">
<summary>くわしく</summary>

- クロマティック共焦点変位センサ(硝材の分散 → 較正表 → 戻りスペクトル → 高さ・厚さ): [説明](../capabilities/chromatic-confocal-sensor.md) · 例 [`poc_chromatic_confocal`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_chromatic_confocal.py)
- 色を測る(XYZ / Lab / 色差): [説明](../capabilities/colour-and-delta-e.md) · 例 [`poc_white_balance`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_white_balance.py) · [`poc_pigment_unmixing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pigment_unmixing.py)
- 多重反射・多重散乱・反復を収束まで回す —— 収束した証拠と残りの誤差を返し、収束しなければ値を出さない: [説明](../capabilities/convergent-forward-models.md) · 例 [`converge_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/converge_tour.py)
- 光ファイバとライトガイド(ガラスの分散 → LP モード → モード径 → 照明の効率): [説明](../capabilities/fiber-and-light-guide.md) · 例 [`poc_fiber_light_guide`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_fiber_light_guide.py)
- 回折格子の分光器と顕微鏡の照明系(帯域の幅・smile / keystone・ケーラー / クリティカル・同軸のハーフミラー): [説明](../capabilities/grating-spectrometer-and-illumination.md) · 例 [`poc_spectrometer_illumination`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_spectrometer_illumination.py)
- 照明の円錐と観察の NA で、鏡面の小さな傾きを出す・消す(球冠の交わり → 傾きの帯 → 打痕・傷・梨地): [説明](../capabilities/illumination-cone-vs-na.md) · 例 [`poc_illumination_cone_vs_na`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illumination_cone_vs_na.py)
- 凹んだ部品の相互反射を、測光の真値を保ったまま収束まで数える(3-D の形態係数・漸進ラジオシティ・検査用の多重反射描画): [説明](../capabilities/interreflection-to-convergence.md) · 例 [`poc_pocket_interreflection`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pocket_interreflection.py)
- 光学設計ファイル(.zmx の逐次処方を読む・書く・分類する): [説明](../capabilities/lens-prescription-files.md) · 例 [`poc_lens_file_roundtrip`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_file_roundtrip.py)
- 材料の光学物性を 1 つの表で引く(硝材・結晶・半導体・金属・液体・プラスチック 86 種、一次文献の係数と数表、硝材カタログの取り込み口): [説明](../capabilities/material-optical-property-library.md) · 例 [`poc_material_optical_library`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_material_optical_library.py)
- 近赤外のハイパースペクトルで見た目が同じ異物を選別する(材料表の吸収帯 → 散乱層の反射 → InGaAs の帯域ごとの電子数): [説明](../capabilities/nir-hyperspectral-sorting.md) · 例 [`poc_hyperspectral_foreign_matter`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_hyperspectral_foreign_matter.py)
- 非共軸の光学系(折り返しミラー・半透鏡・傾いた平板・シャインプルーフ・ゴースト): [説明](../capabilities/noncoaxial-optics.md) · 例 [`poc_noncoaxial_optics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_noncoaxial_optics.py)
- 光の反射・屈折・干渉を計算する: [説明](../capabilities/optics-and-materials.md) · 例 [`glass_and_mirror_optics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/glass_and_mirror_optics.py) · [`appearance_structural_colour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/appearance_structural_colour.py)
- ピクセルシフト撮像(1 画素シフトで全色、半画素シフトで折り返しを消す、壊れる条件まで): [説明](../capabilities/pixel-shift-imaging.md) · 例 [`poc_pixel_shift`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pixel_shift.py)
- 偏光 4 方向で鏡面反射を除く(誘電体と金属で分ける): [説明](../capabilities/polarisation-specular-removal.md) · 例 [`example_polarization_metal`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/example_polarization_metal.py) · [`poc_polarization_specular`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py) · [`specular_photometric`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/specular_photometric.py)
- 偏光カメラの生フレームを Stokes・DoLP・Mueller に読む: [説明](../capabilities/polarization-imaging.md) · 例 [`polarization_camera_pipeline`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/polarization_camera_pipeline.py) · [`poc_polarization_specular`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_polarization_specular.py)
- Bayer の生フレームを、段ごとに説明できる式で表示画像にする: [説明](../capabilities/raw-to-display-isp.md) · 例 [`raw_to_display_isp`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/raw_to_display_isp.py)
- 光源 × 対象 × センサの分光の鎖(Planck・CIE A・LED・フィルタ・Si の QE、曲線の積と積分): [説明](../capabilities/spectral-radiometry-chain.md) · 例 [`poc_nir_silicon_transmission`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_nir_silicon_transmission.py)
- TDI ラインスキャンとラインスキャン用レンズ(段数と SNR → 同期ずれの MTF → 像高ごとの照度と MTF): [説明](../capabilities/tdi-linescan-and-lens.md) · 例 [`poc_tdi_linescan`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_tdi_linescan.py)
- 薄膜の膜厚を分光反射率で測る(転送行列 → 干渉色 → FFT・モデルあてはめ・膜厚マップ): [説明](../capabilities/thin-film-reflectometry.md) · 例 [`poc_thin_film_reflectometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_thin_film_reflectometry.py)
- 水が検査画像にどう写るか(プールの底のコースティクス・瓶の側面像と液面・濡れた面・船体の水中画像): [説明](../capabilities/water-inspection-images.md) · 例 [`poc_water_inspection_images`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_inspection_images.py) · [`poc_bottle_pattern_inverse`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bottle_pattern_inverse.py)
- 水と透明媒質(海の波・水面のフレネルと屈折・水中の色と散乱・瓶のレンズ作用): [説明](../capabilities/water-transparent-media.md) · 例 [`poc_water_transparent_media`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_water_transparent_media.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_industrial_oct/01_real_paint_bscans.png"><img src="../articles/assets/poc/poc_industrial_oct/story.ja.gif" alt="波と信号" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">波と信号</div>
<details markdown="1">
<summary>くわしく</summary>

- 配列で方向を測り、距離と速度を分ける: [説明](../capabilities/beamforming-and-range-doppler.md) · 例 [`poc_multibeam_bathymetry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_multibeam_bathymetry.py) · [`poc_bev_sensor_fusion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bev_sensor_fusion.py)
- うなりは一つ(膜のモード・干渉縞・回折次数・印刷のモアレ・墨に落とす): [説明](../capabilities/beats-fringes-and-screens.md) · 例 [`poc_beats_fringes_and_screens`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_beats_fringes_and_screens.py)
- 干渉計の共振器・量子雑音の予算・色つき雑音の中の既知波形を閉形式で設計する(重力波望遠鏡の式を検査装置の干渉計・振動計・AE に): [説明](../capabilities/gw-interferometer-quantum-noise-and-matched-filter.md) · 例 [`poc_gw_detector_pseudo_simulation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_gw_detector_pseudo_simulation.py)
- 1-D 信号の周期欠陥を見つける: [説明](../capabilities/periodic-defects-in-1d-signals.md) · 例 [`poc_web_roll_periodicity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_web_roll_periodicity.py) · [`poc_rail_corrugation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rail_corrugation.py) · [`poc_bearing_diagnosis`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bearing_diagnosis.py)
- 振動と音から異常を診断する: [説明](../capabilities/vibration-and-acoustics.md) · 例 [`poc_bearing_diagnosis`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bearing_diagnosis.py) · [`poc_rail_corrugation`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_rail_corrugation.py) · [`machine_sound_changes`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/machine_sound_changes.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_walnut_cbct/07_geometry_mistakes.png"><img src="../articles/assets/poc/poc_real_walnut_cbct/story.ja.gif" alt="形にする" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">形にする</div>
<details markdown="1">
<summary>くわしく</summary>

- コーンビーム・ヘリカル・ラミノグラフィを 1 つの幾何で再構成する(工業用 CT): [説明](../capabilities/ct-scan-modes.md) · 例 [`ct_scan_modes`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/ct_scan_modes.py)
- レンズの歪みを画像ごと補正する(たる型・糸巻き型・接線): [説明](../capabilities/lens-distortion-correction.md) · 例 [`lens_undistort`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/lens_undistort.py)
- 投影から断面を再構成する(CT): [説明](../capabilities/tomography-reconstruction.md) · 例 [`poc_ct_fidelity`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_fidelity.py) · [`poc_ct_void_morphology`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_void_morphology.py)
- シルエットから立体を彫り出す(視体積交差): [説明](../capabilities/visual-hull-from-silhouettes.md) · 例 [`space_carving`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/space_carving.py) · [`poc_livestock_body_volume`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_livestock_body_volume.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_ai_built_inspection_scored/01_crack_real.png"><img src="../articles/assets/poc/poc_ai_built_inspection_scored/story.ja.gif" alt="組み立てる" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">組み立てる</div>
<details markdown="1">
<summary>くわしく</summary>

- 位置を合わせて重ねる: [説明](../capabilities/align-and-stack.md) · 例 [`poc_astro_photometry`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_astro_photometry.py) · [`poc_registration_basin`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_registration_basin.py)
- 画像を点・点群・体積・メッシュ・グラフへ渡して戻す: [説明](../capabilities/convert-between-representations.md) · 例 [`poc_bga_ball_type_roundtrip`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_bga_ball_type_roundtrip.py) · [`representation_roundtrip`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/representation_roundtrip.py) · [`representation_conversion`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/representation_conversion.py) · [`type_connectivity_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/type_connectivity_tour.py)
- 基準画像(ゴールデン)と比べて欠陥を測り、ロットごと判定する: [説明](../capabilities/golden-compare.md) · 例 [`golden_compare`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/golden_compare.py)
- 既知の良品/不良品セットで検査レシピと仕様を配備前に検定し、余裕を測る: [説明](../capabilities/inspection-fixture.md) · 例 [`inspection_fixture`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/inspection_fixture.py)
- フォルダを一括検査し、仕様で判定し、集計・SPC・レポート・監査ログまで出す: [説明](../capabilities/inspection-workflow.md) · 例 [`inspection_workflow`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/inspection_workflow.py)
- レンズの製造公差を、MTF と歩留まりで決める: [説明](../capabilities/lens-tolerancing.md) · 例 [`poc_lens_tolerancing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_lens_tolerancing.py)
- 同じ入力の検証・近傍探索・変換核を一度だけ計算する: [説明](../capabilities/reuse-computation-results.md) · 例 [`perf_pointcloud_descriptors`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_pointcloud_descriptors.py) · [`perf_monogenic_metrics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_monogenic_metrics.py) · [`perf_prepared_volume_probe`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_prepared_volume_probe.py) · [`perf_polarization_analyze`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_polarization_analyze.py) · [`perf_hankel_plan_and_piv_stream`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/perf_hankel_plan_and_piv_stream.py)
- 科学データのファイルを読む(FITS・NIfTI・MRC・OME-TIFF・E57): [説明](../capabilities/scientific-data-files.md) · 例 [`poc_real_file_formats`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_file_formats.py)
- op の返り値(型付き)を JSON に出し、bit そのままで戻す: [説明](../capabilities/typed-results-as-json.md) · 例 [`typed_results_json`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/typed_results_json.py)
- op の返り値(型付き)を Markdown で読める形にし、JSON を埋め込んで戻す: [説明](../capabilities/typed-results-as-markdown.md) · 例 [`typed_results_markdown`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/typed_results_markdown.py)
- 型付きの検査結果を Excel(.xlsx)レポートに書き出す: [説明](../capabilities/xlsx-report.md) · 例 [`xlsx_report`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/xlsx_report.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="thumbs/driving_evolution.jpg" alt="見せる" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh">見せる</div>
<details markdown="1">
<summary>くわしく</summary>

- 結果を人が読める図にする: [説明](../capabilities/figures-and-annotation.md) · 例 [`poc_colormap_readability`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_colormap_readability.py) · [`poc_dem_terrain`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_dem_terrain.py)
- 結果を、触って見られる 1 枚の HTML にする(タブ・バッジ・3-D・動画・多言語): [説明](../capabilities/interactive-poc-viewer.md) · 例 [`interactive_poc_viewer`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/interactive_poc_viewer.py) · [`interactive_anim3d_viewer`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/interactive_anim3d_viewer.py)
- 地の色を知らずに線と領域を描く(反転色): [説明](../capabilities/inverted-colour-overlays.md) · 例 [`annotate_paper_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/annotate_paper_tour.py)
- 点群をそのまま色の絵にする: [説明](../capabilities/point-cloud-to-picture.md) · 例 [`points_render_basics`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/points_render_basics.py) · [`poc_flybrain_pointcloud`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_flybrain_pointcloud.py)
- 画像の上に、文字と表を置きたい場所へ置く: [説明](../capabilities/text-and-tables-on-images.md) · 例 [`annotate_paper_tour`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/annotate_paper_tour.py)

</details>
</div>
</div>

<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><img src="../articles/assets/poc/poc_optics_drawings/story.ja.gif" alt="描く" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh">描く</div>
<details markdown="1">
<summary>くわしく</summary>

- 写真を 1 本の線にする(点描 → 巡回路 → 回る円): [説明](../capabilities/one-stroke-drawing.md) · 例 [`poc_one_stroke_epicycles`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_one_stroke_epicycles.py)
- 光学系の図面(レンズ断面図・撮像系の設置図・単レンズの製作図を SVG / DXF で): [説明](../capabilities/optics-drawings.md) · 例 [`poc_optics_drawings`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py)
- 処方どおりのレンズ越しに 3 次元の場面を撮る(被写界深度・猫の目のボケ・隅の光量・色収差・ゴースト): [説明](../capabilities/photograph-through-prescription.md) · 例 [`poc_photograph_through_prescription`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_photograph_through_prescription.py)
- 目が嘘をつく絵を作って、測る側を採点する(錯視・無限描画・循環動画): [説明](../capabilities/pictures-that-carry-their-own-truth.md) · 例 [`poc_illusions_and_perpetual_drawing`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_illusions_and_perpetual_drawing.py)
- 処方から撮るプレノプティックカメラ: [説明](../capabilities/plenoptic-camera.md) · 例 [`poc_plenoptic_camera`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_plenoptic_camera.py)
- 定理が門になる図(アポロニウス・フォード・測地ドーム・葉序・IFS・空間充填曲線): [説明](../capabilities/theorems-as-pictures.md) · 例 [`poc_theorems_as_pictures`](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_theorems_as_pictures.py)

</details>
</div>
</div>

[PoC 以外の使用例 231 本の一覧](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/README.md)

## 図のライセンス(継承条件つき)

- **柱の裏をカルマン予測で通り抜ける**: この図は LASIESTA (C. Cuevas, E. M. Yáñez, N. García, CVIU 152, 2016; GTI, Universidad Politécnica de Madrid)(出典 https://www.gti.ssr.upm.es/data/lasiesta_database)の改変物で、CC BY-SA 4.0(https://creativecommons.org/licenses/by-sa/4.0/)。Apache-2.0 ではない。改変の内容は [NOTICE](https://github.com/furuse-kazufumi/fullseye/blob/master/NOTICE)。 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [LASIESTA](https://www.gti.ssr.upm.es/data/lasiesta_database)

<a id="more-exhibits"></a>
## 何が見えるか・測った数字

数字はどれも、各 PoC が仕込んだ真値(閉形式・解析解・公表値)に対する実測で、PoC を実行すると同じ値が印字されます。

**画像検査・外観計測**

<a id="d-poc-ct-casting-sparse-views"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_ct_casting_sparse_views/04_dual_energy.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_ct_casting_sparse_views/01_slices.png"><img src="../articles/assets/poc/poc_ct_casting_sparse_views/story.ja.gif" alt="鋳物の空隙の CT: RMSE で 1 位の再構成が、欠損で測る空隙の体積では 1 位でなかった(32³ の合成。2 値化した体積では逆)" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_ct_casting_sparse_views/04_dual_energy.png">鋳物の空隙の CT: RMSE で 1 位の再構成が、欠損で測る空隙の体積では 1 位でなかった(32³ の合成。2 値化した体積では逆)</a></div>
<p class="vbrief">アルミの鋳物の空隙を合成し、コーンビーム CT で撮って、再構成の方法を並べ、真値の楕円体で採点した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_ct_casting_sparse_views" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 鋳物の空隙の CT: RMSE で 1 位の再構成が、欠損で測る空隙の体積では 1 位でなかった(32³ の合成。2 値化した体積では逆)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- アルミの鋳物の空隙を合成し、コーンビーム CT で撮って、再構成の方法を並べ、真値の楕円体で採点した。12 投影では、画像の誤差が最下位の古典的な方法が、母材の欠けた量で測る空隙の体積では最良の反復法より正しかった。半値で白黒に分けて測ると順位は逆になり、この結論は測り方と粗い格子に依る。

- Al の鋳物(32³、0.25 mm)に楕円体の空隙 3 個(24〜84 ボクセル)を置き、コーンビーム CT を 3 条件で撮った。真値は解析的な楕円体そのもので、描いた空隙の体積は 4/3πabc と 0.2 % 以内、離散の投影は閉形式の投影と相対 L2 4.0 %(64³ で 2.6 %)、投影と逆投影の随伴性は 3.8e-16。データは閉形式の投影に雑音を足したもので、再構成と同じ離散の投影では作っていない。RMSE の順位は 360° に 36 投影で OS-SART ≈ SIRT 0.031 < TV 0.032 < FDK 0.053、12 投影と 110° では TV が 1 位(代数の良いほうに対し 0.77 / 0.78 倍)。ところが 12 投影で RMSE が最下位の FDK は、欠損で測る空隙の体積が閉形式と 0.9 % で、1 位の TV(5.9 %)より正しい。★ただし半値で 2 値化した体積では順位が逆(FDK 26.7 %、TV 7.4 %)。2 値の体積は真値そのものでも 16.7 % 偏るので欠損の側を採るが、「RMSE の 1 位が体積の 1 位とは限らない」は、この 32³・空隙 3 個・欠損で測る体積・TV の重み 3e-3 の組での話で、格子・空隙の形と数・切り分け方を振った比較はしていない(24³ に縮めると門 32 本中 8 本が別の答えになった。2026-11-15、外部レビューの指摘で絞った)。110° の FDK は空隙を 1 個も拾わない。半値で 2 値化した体積は真値そのものでも 16.7 % 偏るので、それより良く見える数字は偏りの打ち消し合いと注記した。TV の重み 3e-3 は評価に使わない較正用の鋳物で選んだ。評価用で 5 点を後知恵に回すと、限られた角度では同じ 3e-3 が最良、少数投影では 1e-2 が 2.4 % 良く、TV の欠損で測る体積誤差は重みで 2.3〜59 % に動く(FDK に負けるのはこの重みの選び方では、という条件つき)。雑音の乱数を 4 通りに振り直しても順位は反転しない。デュアルエナジーでは鉄の入れ子の体積が −8.7 %、分けた代わりに Al の基底の雑音が 41.65 倍(閉形式 41.00 倍)。単色・ガウス雑音・凸の空隙・例示の減衰係数の合成である。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_ct_casting_sparse_views.py)

- 使った Fullseye の op: `ct_scan_geometry` · `fdk_reconstruct` · `sirt_reconstruct` · `os_sart_reconstruct` · `tv_reconstruct` · `vol_rle_components` · `vol_rle_volume` · `vol_rle_centroid` · `ct_forward_project` · `ct_adjoint_project` · `ellipsoid_projections` · `shepp_logan_3d` · `ellipsoid_phantom` · `ct_dual_energy_reconstruct`

- 用語: cone-beam CT — 点の線源から円錐状に広がる X 線を平面の検出器で受け、1 回の回転で立体をまとめて撮る CT の方式。

</details>
</div>
</div>

<a id="d-poc-surface-defect-classifiers"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png"><img src="../articles/assets/poc/poc_surface_defect_classifiers/story.ja.gif" alt="金属の表面の欠陥を学習した分類器で仕分ける ―― 研削の筋に沿う傷は 4 本に 3 本を見落とし、知らない孔は 95 % 拒否する" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_surface_defect_classifiers/01_defect_patches.png">金属の表面の欠陥を学習した分類器で仕分ける ―― 研削の筋に沿う傷は 4 本に 3 本を見落とし、知らない孔は 95 % 拒否する</a></div>
<p class="vbrief">研削した金属の小片を描画で合成し、傷・打痕・汚れを学習した分類器で仕分けた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_surface_defect_classifiers" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 金属の表面の欠陥を学習した分類器で仕分ける ―― 研削の筋に沿う傷は 4 本に 3 本を見落とし、知らない孔は 95 % 拒否する">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 研削した金属の小片を描画で合成し、傷・打痕・汚れを学習した分類器で仕分けた。筋に沿う傷は 0.324 の割合でしか見つからず、原因は特定できていない。知らない孔を拒否する率は、特徴ひとつの外れ値判定のほうが高かった。

- 研削した金属の小片(96x96 px)に、傷(V 溝)・打痕(窪み)・汚れ(茶色の反射率)・腐食の孔を物理的に描いた合成画像。高さの欠陥は陰影だけを、汚れは色だけを変え、欠陥の重さは 0〜1 で振る。画素の段では、正常な金属の画素から `learn_ndim_norm` で正規分布を学び、`class_ndim_norm` で異常な画素を塗る。汚れの画素は `classify_image_class_lut` で IoU 0.915、`class_2dim_sup` で 0.729、`class_2dim_unsup` で 0.535(標準化したとき)。LUT の切れ目は、学習側の汚れの小片と真のマスクを使った教師ありの最小誤り点である。ところが学習なしの基準線(1 枚ごとの大津の 2 値化を色度にかけるだけ)は 0.939 で LUT を上回った。LUT が勝つのは、汚れの無い小片で何も塗らないこと(誤検出 0.0000、大津は画素の 0.51)だけである。領域の特徴 7 個で GMM・MLP・SVM・k-NN を学習した。種 5 本の正解率は 0.871〜0.886(±0.02)。scikit-learn の第 2 実装との差は、許容差 3·sqrt(2p(1−p)/n) の 0.41 倍以内に収まった。GMM(成分 1)は閉形式の 2 次判別と 100 % 一致する。学習に無い腐食の孔は、検証側で決めた対数密度の閾値で 94.8 % を拒否し、既知の小片の誤拒否は 6.0 % だった。しかし特徴 1 個(異常画素の連結成分の数、検証側の両側 2.5 % 点)の外れ値判定のほうが孔を 97.6 % 拒否し、誤拒否は 2.1 % だった(種 20 本の合算で 98.2 % 対 93.9 %)。照明の方位を 90・180・270° 回すと GMM の拒否率は 80.0・96.4・79.2 % と動くので、94.8 % は基準の照明 1 条件の値である。ラベルを入れ替えると正解率は 0.238 に落ちる。汚れの再現率 100 % は、色を変える欠陥が汚れだけだからで、特徴の漏れではない。研削の筋から 15° 以内の傷は、種 20 本の合算で再現率 0.324(145 本中 47、Wilson 95 % 区間 0.253〜0.404)と、45° より立った傷の 0.944 より大きく落ちる。原因は未特定で、y 方向の勾配を足しても 0.300、\|dY/dx\| の代わりにしても 0.225、照明の方位を回しても 0.050〜0.425 にとどまった(各 n = 40、基準 0.275)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_surface_defect_classifiers.py)

- 使った Fullseye の op: `class_ndim_norm` · `learn_ndim_norm` · `classify_image_class_lut` · `class_2dim_sup` · `class_2dim_unsup` · `train_class_gmm` · `classify_class_gmm` · `train_class_mlp` · `classify_class_mlp` · `train_class_svm` · `classify_class_svm` · `train_class_knn` · `classify_class_knn` · `evaluate_class_gmm`

</details>
</div>
</div>

<a id="d-poc-code-matching-breakdown"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_code_matching_breakdown/05_highlight_sweep.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_code_matching_breakdown/01_breakdown_occlusion.png"><img src="../articles/assets/poc/poc_code_matching_breakdown/story.ja.gif" alt="白飛びや隠れに強い符号の照合" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_code_matching_breakdown/05_highlight_sweep.gif">白飛びや隠れに強い符号の照合</a></div>
<p class="vbrief">テンプレート照合でよく使う正規化相互相関は、対象の一部が隠れたり光沢で白く飛んだりすると外れやすい。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_code_matching_breakdown" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 白飛びや隠れに強い符号の照合">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- テンプレート照合でよく使う正規化相互相関は、対象の一部が隠れたり光沢で白く飛んだりすると外れやすい。明るさの変化の向きを符号にして比べる照合を加え、公開の実写から切ったテンプレート 40 枚で撹乱を強めていった。符号で比べる照合は隠れに強いが、回転にはどの方法も弱かった。

- テンプレート照合の正規化相互相関(NCC)は明るさの値を比べるので、テンプレートの一部が隠れる・光沢が飛ぶ・片側だけ暗いといった局所の崩れに弱い。明るさの変化の向きを符号にして比べる照合 4 種(方向符号照合 OCM、増分符号相関 ISC、選択的相関係数 SCC、背景比較の Radial Reach Filter。文献の式から再実装)を codematch 6 op として足し、公開の実写 5 枚(CC0)から切った 32 x 32 のテンプレート 40 枚に段階的な撹乱を掛けた。当たりが半分を割る所は、遮蔽で NCC 10 %・SCC 36 %・ISC 63 %・OCM 67 %、飽和ハイライトで NCC 6 %・SCC 10 %・OCM 44 %・ISC 53 %。回転には 4 種とも弱い(7〜9°)。SCC は符号の合った画素だけを選ぶので無関係な位置でも相関が上がり(選択の偏り)、文献の式のままでは NCC より先に壊れた。無相関の使用率の期待値 + 4σ を床にして直した。 **空を切った平坦なテンプレート 11 枚では、NCC は相関 0.82 前後で 10 枚を外し、符号系は拒否するか正解する(誤答 0)。門は総当たりの第 2 実装・既存の NCC・単調変換での不変性・rot90 の可換性(巡回差を絶対差にした探針で崩れる)・正解位置の値の閉形式(1,080 試行で \|z\| ≤ 3.6)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_code_matching_breakdown.py)

- 使った Fullseye の op: `isc_match` · `ncc_locate` · `ocm_match` · `radial_reach_filter` · `reflect` · `scc_match` · `text_box`

- 用語: OCM — 各画素の輝度勾配方向を離散符号に変え、符号差でテンプレートと画像を照合する方法。

</details>
</div>
</div>

<a id="d-poc-simcal-telecentric"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png"><img src="../articles/assets/poc/poc_simcal_telecentric/story.ja.gif" alt="テレセンの実画像 1 枚で較正し、合わない所も示す" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_simcal_telecentric/02_real_model_residuals.png">テレセンの実画像 1 枚で較正し、合わない所も示す</a></div>
<p class="vbrief">公開されたテレセントリックレンズの実画像に、撮像の模型を合わせて係数を求めた。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_simcal_telecentric" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: テレセンの実画像 1 枚で較正し、合わない所も示す">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開されたテレセントリックレンズの実画像に、撮像の模型を合わせて係数を求めた。倍率は 252.14 px/mm と出て、論文の値とよく合った。合わない場所は消さずに、残差の針として画像の上に示す。

- 29.5° 傾いたアライメント板の実画像(Stark ほか Sci. Rep. 2025、CC BY 4.0)のリングの中心線に、板の傾き・向き・倍率・歪曲 k1・入射瞳までの距離の逆数 1/L(テレセン度)を持つ撮像の模型を simcal で合わせた。模型と独立な雑音(局所 2 次式の純粋誤差 1.12 px)で合わせると絶対の門(χ² の上側確率 p = 7e-9)が落ちて数を取り下げる —— 残差 1.35 px には、リングごとの滑らかな食い違い(板と縁の読み)がある。その分を白い分散として足すと 6 つの門を通り、リングのジャックナイフと Laplace の不確かさが同じ大きさになることを確かめてから数を出す: 倍率 252.14 ± 0.18 px/mm(論文の K1 = 252.0)、1/L = 0.50 ± 0.18 /m で入射瞳は 1.16 m より遠い(2σ)—— 通常の f = 100 mm(302 mm)と f = 25 mm は否定。 **合成では 8 係数を下界どおりに回収し、通常レンズの 1/L = 3.31 /m を閉形式と 0.1σ で当て、傾けない板では向きを「効かない」として返さず、低次の食い違いを入れると Laplace が 2.4 倍楽観的になるのをジャックナイフが見抜く。★1/L が 0 から 2.7σ なのは未解決。学習 0。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_simcal_telecentric.py)

</details>
</div>
</div>

<a id="d-poc-optics-drawings"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png"><img src="../articles/assets/poc/poc_optics_drawings/story.ja.gif" alt="計算から装置の設置図とレンズの図面を描く" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_optics_drawings/06_setup_ring_coaxial.png">計算から装置の設置図とレンズの図面を描く</a></div>
<p class="vbrief">検査装置の打ち合わせでは、レンズの断面図と装置の設置図が共通の言葉になる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_optics_drawings" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 計算から装置の設置図とレンズの図面を描く">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 検査装置の打ち合わせでは、レンズの断面図と装置の設置図が共通の言葉になる。光学の計算から、設置図や ISO 10110 の製作図をそのまま描き出す。描いたファイルを読み戻し、線と文字が計算と合うかで採点する。

- 外観検査・計測の打ち合わせでは、レンズの断面図と装置の設置図(作動距離・視野・照明の角度)が共通言語で、レンズの製作を頼むには ISO 10110 の製作図が要る。Fullseye は処方を実光線で評価し、撮像系の光学バジェットも出すが、図を 1 枚も出さなかった。新 op 8 本(`optdraw`、`opsoptics` の `drawing`): `lens_section_drawing`(子午断面。面は処方の sag、コバと座・絞り・像面、絞りを狙って追跡した実光線を視野ごとに色分け、EFL・BFL・全長・像高の寸法線と処方表)/ `vision_setup_drawing`(側面図と上面図。視野の錐・作動距離・DOF の帯、照明 5 種と仰角)/ `lens_element_drawing`(ISO 10110 の 3 欄の表。公差は `tolerance_analysis` の辞書から写し、同じ公差の Monte-Carlo の EFL の幅を注記)/ `drawing_svg` / `drawing_dxf`(標準ライブラリだけ。SVG は 100 % で縮尺どおり、DXF は R12 で層と線種つき)/ `drawing_raster` / `svg_entities` / `dxf_entities`(読み戻し)。門は見た目でなく、書いたファイルから読み戻した線と文字で採点する: 教科書の Cooke triplet 2 本の EFL は公表値と 7e-6 / 2e-5、面の座標は球面の sag の閉形式と 6e-7 mm、光線の折れ点は面の上に 5e-7 mm、主光線は `raytrace.chief_ray` と 5e-7 mm、寸法と処方表の数字は表示の桁で一致。入射瞳が無限遠のテレセンも描け、主光線の傾きは `telecentric.chief_ray_angle`(別の実装)と 3e-7°。製作図の `n_d`・ν_d は公開の硝材カタログ値どおり、注記の EFL は厚肉レンズの公式どおり。SVG / DXF の往復は 11 枚で 1e-6 mm、OSS の DXF ライブラリ(MIT)も 11 枚を監査エラー 0 で読んだ。★等倍の検分で、設置図の視野 28.26 mm(センサー × WD / f)と倍率 0.1429(f/(WD − f))が同じ図の中で 14 % 食い違うのが見つかった。原因は `optscene.vision_layout` がピンホールの距離に焦点距離を渡していたことで、作動距離に合焦させた像距離 f·WD/(WD − f) に直した(視野は 24.73 mm)。当時の門は視野を同じ WD / f の式で採点していて素通しした(両辺に同じ模型)。 **いまは撮った画像の上で幅 12 mm の板が 124 画素(= 12 × m / 画素 = 124.2)に写ることも見る。★壊した図(sag の符号の反転・光線を 0.01 mm ずらす・EFL の数字の書き換え・DXF の頂点の欠け・像距離を焦点距離に戻す)で門が赤になることを確かめた。学習 0、較正 0、門 53 件。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_optics_drawings.py)

</details>
</div>
</div>

<a id="d-poc-crack-width-timeseries"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_crack_width_timeseries/11_series_video.gif"><img src="thumbs/poc_crack_width_timeseries.jpg" alt="ひび割れの伸び: 2 値化で数えると速さを 2.5 倍に見誤る" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_crack_width_timeseries/11_series_video.gif">ひび割れの伸び: 2 値化で数えると速さを 2.5 倍に見誤る</a></div>
<p class="vbrief">同じ壁を年ごとに撮り直し、ひび割れの幅がどれだけ伸びたかを測る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_crack_width_timeseries" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ひび割れの伸び: 2 値化で数えると速さを 2.5 倍に見誤る">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 同じ壁を年ごとに撮り直し、ひび割れの幅がどれだけ伸びたかを測る。画素を白黒に分けて数えるやり方は、伸びる速さを +153.0 % も過大に言った。明るさの欠けを積分するやり方なら、伸びる速さはほぼ正しく出る。

- 1 px = 0.15 mm の壁を 3 年 12 期にわたり撮り返し、ひび割れの成長率 0.040 mm/年 を測る。2 値化して画素を数えるやり方は幅を 25.0 % 過小に言いながら成長率は +153.0 % 過大に言い、幅を凍結した対照群でも +0.0117 mm/年 の「成長」を出す(犯人はぼけ。要因を 1 つずつ止めて分けた)。 **輝度欠損を積分するやり方は成長率 +3.1 %、対照群では +0.0005 mm/年。★2 値化の成長率は初期の幅だけで 0.0241〜0.1038 mm/年 と動く ―― 1 画素の段差が観測窓に来たかどうかで決まる。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_crack_width_timeseries.py)

</details>
</div>
</div>

<a id="d-poc-laser-line-speckle-floor"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png"><img src="../articles/assets/poc/poc_laser_line_speckle_floor/story.ja.gif" alt="レーザー光切断の粒々(スペックル)が高さ精度の床を決める" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_laser_line_speckle_floor/01_line.png">レーザー光切断の粒々(スペックル)が高さ精度の床を決める</a></div>
<p class="vbrief">溶接ビードを測るレーザーの光条は、光が干渉してできる粒々の模様で乱れる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_laser_line_speckle_floor" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: レーザー光切断の粒々(スペックル)が高さ精度の床を決める">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 溶接ビードを測るレーザーの光条は、光が干渉してできる粒々の模様で乱れる。重心で位置を読んでも誤差は 6.4 µm 残り、式で決まる床に近い。止まった部品は何枚平均しても良くならず、動かしたときだけ下がる。

- 溶接ビード PoC の続編。同じ光条をなめらかな帯 + 加法雑音ではなくコヒーレント結像(粗面の位相 → 観察開口の瞳 → \|E\|²)で描き直した。真値は描画に入れた高さ。★★加法雑音で輝度最大の画素より 8.6 倍良かった 3 点の対数放物線は、スペックルでは輝度最大と同じ誤差(12.7 vs 13.1 µm)に落ちて重心(6.4 µm)の 2 倍悪い —— 山の 3 点はいちばん明るい粒を追う。列ごとの重心は Dorsch の床 C·λ/(2π sin u sin θ) = 6.9 µm の 0.93 倍。 **★★静止した部品は 100 枚平均しても 6.91 → 6.79 µm、部品を動かすと 1/√N(0.099 倍)。加法雑音のモデルは静止のまま下がると言ってしまう。★開口と三角測量角を振った誤差は式の線に傾き −0.94 / −0.99 で乗り、実測 / 式は 0.84〜0.90。★★画素を 4 倍にすると見た目のコントラストは 1.02 → 0.80 に鈍るが、重心は 1.6e-13 µm しか動かない。検査 17 件・図 5 枚。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_laser_line_speckle_floor.py)

</details>
</div>
</div>

<a id="d-poc-weld-bead-scan-angle"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png"><img src="../articles/assets/poc/poc_weld_bead_scan_angle/story.ja.gif" alt="溶接ビードの光切断: 角度を上げるとアンダーカットが自分の陰で欠ける" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_weld_bead_scan_angle/02_frames.png">溶接ビードの光切断: 角度を上げるとアンダーカットが自分の陰で欠ける</a></div>
<p class="vbrief">レーザーの光切断で溶接ビードの形を測るとき、光とカメラの角度を大きくすると細かく測れる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_weld_bead_scan_angle" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 溶接ビードの光切断: 角度を上げるとアンダーカットが自分の陰で欠ける">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- レーザーの光切断で溶接ビードの形を測るとき、光とカメラの角度を大きくすると細かく測れる。角度が 28 度でも、アンダーカットの溝の一部が自分の陰に入って深さが浅く出た。陰になった区間も測れたように見えるので、気づきにくい。

- すみ肉溶接の断面を閉形式で作り、余盛・脚長・のど厚・アンダーカット深さを既知関数で溶接線に沿って変えたうえで、三角測量角 θ を 15〜70 度で掃引しました。高さ分解能は 1/sinθ で良くなる一方、傾き cotθ を超えて登る面は自分の陰に入るので、遠側の母材面は幾何どおり θ = 37.0 度で背を向け、左アンダーカットはそれより早い 20.8〜34.5 度から欠け始めます(深い溝ほど早い)。 **危ないのは θ = 28 度で「測れた率」が 100 % のまま溝の区間の 25 % が欠測して深さが 27 % 過小に出ることと、さらに角度を上げると深い断面から集計を抜けて真値の平均が 0.260 → 0.047 mm と流れる生存者バイアスで、最適角は測定量ごとに 20 / 24 / 36 / 64 度とばらけます。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_bead_scan_angle.py)

</details>
</div>
</div>

<a id="d-poc-glyph-typo-detection"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_glyph_typo_detection/01_sign_before_after.png"><img src="thumbs/poc_glyph_typo_detection.jpg" alt="看板の誤字を読まずに見つけて直す" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_glyph_typo_detection/01_sign_before_after.png">看板の誤字を読まずに見つけて直す</a></div>
<p class="vbrief">掲示の画像の正しい文字列を入力で与えれば、文字を読み取らなくても誤字を見つけられる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_glyph_typo_detection" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 看板の誤字を読まずに見つけて直す">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 掲示の画像の正しい文字列を入力で与えれば、文字を読み取らなくても誤字を見つけられる。合成した掲示では、壊した 4 字をすべて見つけて誤検出はなかった。見つけた字は、正しい字に置き換えて直す。

- 正しい文字列を入力で貰えるので、6000 通りの多クラス分類は要らず、各マスを指定の 1 字と比べるだけで済む。閾値は勘で置かず、同じ字を別の書体で描いたときの距離の 95 % 点(0.058)から導いた。距離は平均でなく 99 パーセンタイル ―― 取り違えは部首を共有したまま一部だけ入れ替わるので、平均では 検 と 横 の距離が 0.0171 と書体雑音の床より下に沈み、原理的に検出できない。 **合成した掲示では壊した 4 字を全部検出して誤検出ゼロ、置換後の距離は 0.0805 から 0.0325 に下がり 4 字とも床を下回った。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_glyph_typo_detection.py)

</details>
</div>
</div>

<a id="d-poc-weed-rice-ratio"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png"><img src="../articles/assets/poc/poc_weed_rice_ratio/story.ja.gif" alt="ドローン写真で水田の雑草イネの広がりを判定" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_weed_rice_ratio/05_real_examples.png">ドローン写真で水田の雑草イネの広がりを判定</a></div>
<p class="vbrief">水田の空撮写真から、稲に紛れた雑草イネがどれだけ広がっているかを段階で判定する。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_weed_rice_ratio" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: ドローン写真で水田の雑草イネの広がりを判定">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 水田の空撮写真から、稲に紛れた雑草イネがどれだけ広がっているかを段階で判定する。深層学習を使わない線形判別で、試験用の写真 148 枚を一度だけ採点した。注釈と段階が一致したのは半分余りで、季節の違う日には崩れた。

- UAV水田RGBを16画素格子に分け、trainで10特徴の教師ありFisher LDAを学習し、valで方式を選び、test 148枚を一度だけ評価した。境界は事前に5、25、50%と宣言。 **段階一致0.574、カッパ0.424、被度相関0.826、IoU 0.397。撮影日を丸ごと外すと季節の異なる1日は日内相関0.14だった。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weed_rice_ratio.py)

</details>
</div>
</div>

<a id="d-poc-strain-history"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_strain_history/01_speckle.png"><img src="thumbs/poc_strain_history.jpg" alt="画像相関のひずみ: 隣のコマと比べて足すと誤差が 31 分の 1" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_strain_history/01_speckle.png">画像相関のひずみ: 隣のコマと比べて足すと誤差が 31 分の 1</a></div>
<p class="vbrief">部品が少しずつ伸びていく試験を、表面の斑点模様を撮って追いかけ、ひずみを測る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_strain_history" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 画像相関のひずみ: 隣のコマと比べて足すと誤差が 31 分の 1">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 部品が少しずつ伸びていく試験を、表面の斑点模様を撮って追いかけ、ひずみを測る。隣接するコマの差を足していくと、毎回基準のコマと直接比較するより誤差が 31 倍小さかった。効いていたのは比べる回数ではなく、一歩あたりの変形の大きさだった。

- 1 時間のクリープを 25 コマ撮り、隣接コマの累積と基準フレームとの直接比較でひずみ履歴を出した図。 **終端で累積 61 µε / 直接 1878 µε と累積が 31 倍良く、教科書の「時刻で入れ替わる」交点は無い(入れ替わるのは雑音の軸)。コマを 24 → 4 歩に間引くと累積は -60 → -606 µε と悪化 ―― 効くのは歩数でなく 1 歩あたりの変形量。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_strain_history.py)

</details>
</div>
</div>

<a id="d-inspection-poc-reel"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/FZC3k6uGtZE" target="_blank" rel="noopener"><img src="thumbs/inspection_poc_reel.jpg" alt="検査装置 9 種の PoC 実演" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/FZC3k6uGtZE" target="_blank" rel="noopener">検査装置 9 種の PoC 実演</a></div>
<p class="vbrief">偏光、白色干渉、OCT、フラッシュ・ロックイン熱画像、dToF、ライトフィールド、SEM/TEM、実写の地の欠陥を扱う 9 本の PoC を、易しい順につないだ。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="inspection_poc_reel" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 検査装置 9 種の PoC 実演">?</button></span></p>
<p class="vm"><a href="https://youtu.be/FZC3k6uGtZE" target="_blank" rel="noopener">YouTube で見る</a></p>
<details markdown="1">
<summary>くわしく</summary>

- 偏光、白色干渉、OCT、フラッシュ・ロックイン熱画像、dToF、ライトフィールド、SEM/TEM、実写の地の欠陥を扱う 9 本の PoC を、易しい順につないだ。各章は推定を真値の横に置き、門と限界を示し、最後は見逃しで終わる。日本語版と英語版があり、日本語のページは日本語版、ほかの言語のページは英語版を YouTube で開く。

- 9 章は偏光、白色干渉、OCT、フラッシュ・ロックイン熱画像、dToF、ライトフィールド、SEM/TEM、実写の地の欠陥を扱う。第 1・2・4〜8 章は合成、第 3 章は公開の自動車塗装 SD-OCT 生スペクトル(CC BY 4.0)、第 9 章は実写テクスチャ(CC0)に合成欠陥を加えたもの。 **第 3 章の透明層は 99.7 µm、顕微鏡の真値は 103.3 µm(見本と論文の表の行の対応は推定)。第 9 章の検出限界は実写の地で 38 %、同じ雑音量の合成の地で 13 %。**

- 使った Fullseye の op: `interferometry.csi_height_map` · `octscan.oct_from_spectra` · `photoncount.dtof_depth` · `lightfield.lf_refocus`

</details>
</div>
</div>

**三次元計測・幾何処理**

<a id="d-poc-caltab-chain-truth"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png"><img src="../articles/assets/poc/poc_caltab_chain_truth/story.ja.gif" alt="円マークの校正板を端から端まで ―― 雑音 0 でも fx は 0.45 % 外れ、その床は 2 値の重心が決める" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_caltab_chain_truth/01_caltab_chain.png">円マークの校正板を端から端まで ―― 雑音 0 でも fx は 0.45 % 外れ、その床は 2 値の重心が決める</a></div>
<p class="vbrief">真のカメラで撮像した円マークの校正板から、点の検出・姿勢の推定・カメラ校正まで通して採点した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_caltab_chain_truth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 円マークの校正板を端から端まで ―― 雑音 0 でも fx は 0.45 % 外れ、その床は 2 値の重心が決める">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 真のカメラで撮像した円マークの校正板から、点の検出・姿勢の推定・カメラ校正まで通して採点した。雑音が無くても焦点距離は 0.45 % 外れる。その床は、二値にした円マークの重心が決める。

- `create_caltab` の円マーク板(7x9、15 mm)を、真の K・樽型歪み(k1 = −0.18)・8 姿勢の合成のカメラで撮る。撮像は画素から板へ逆に引く描画(3x3 標本・ぼけ 0.7 px)で、レンズは推定と同じ Brown–Conrady 4 係数の族(実装は別)。独立なのは円の像の形と面積の標本化である。`find_caltab` で 63 点を拾い `camera_calibration_lm` で校正した。雑音 0 の検出のずれは 0.0939 px で、2 値の重心の量子化の理論値 1/sqrt(6πρ) = 0.0934 px(ρ = 6.08 px)の 1.01 倍、板を 0.6 mm 以内ずらした配置でも 0.95〜1.02 倍。この量子化が fx に rms 約 0.2 % の床を作る: 雑音 0 の fx の誤差は、この 8 視点では −0.45 % だが、板をずらした 19 配置では −0.45〜+0.33 %(rms 0.198 %、床の予測の 0.96 倍)で、符号は配置により入れ替わる。画像の雑音 σ_I = 0.05 で種 40 本を校正すると、8 個の内部・歪みの誤差はすべて共分散の 1σ の 4 倍以内(最大 3.44σ、2σ を超えた種は 22 本、種 1 だけなら 1.96σ)、白色化距離 d² は最大 18.2(χ²₈ の 99.9 % 点は 26.1)。姿勢の誤差は内部パラメータの 1σ から伝わる許容の 0.83 倍以内。雑音を 0.02〜0.2 に振ると、fx のずれは検出点のずれに比例し(log-log の傾き 1.15、種の始まりを変えて 1.04〜1.29)、共分散の利得から出した予測の 0.82〜1.14 倍になる(この比較は真値を使わない自己整合で、真値と突き合わせたのは前の 3 つの検査)。検出点のずれは画像の雑音の 0.57 乗でしか増えないので、画像の雑音を半分にしても、雑音が足す分の校正の誤差は 1/√2 にしか減らない。k2 は 1σ 0.051 が真値 0.06 と同じ大きさで、この配置・種 1 では符号まで逆に推定され、種 40 本では 26 本で負だった。全点の一様なずれ(約 0.07 px 未満)と一様な拡大は cx・fx に吸収されて見えない。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_caltab_chain_truth.py)

- 使った Fullseye の op: `create_caltab` · `project_points` · `find_caltab` · `find_marks_and_pose` · `camera_calibration_lm` · `gaussian`

</details>
</div>
</div>

<a id="d-poc-real-stereo-depth"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_real_stereo_depth/01_scene.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_real_stereo_depth/01_scene.png"><img src="../articles/assets/poc/poc_real_stereo_depth/story.ja.gif" alt="実写ステレオ: 視差の探索幅が足りないと前景が全部外れる" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_real_stereo_depth/01_scene.png">実写ステレオ: 視差の探索幅が足りないと前景が全部外れる</a></div>
<p class="vbrief">公開の実写ステレオ写真と真値視差で、距離の測り方を実際に確かめる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_real_stereo_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実写ステレオ: 視差の探索幅が足りないと前景が全部外れる">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 公開の実写ステレオ写真と真値視差で、距離の測り方を実際に確かめる。探す視差の上限を真の値より小さく置くと、前景が丸ごと外れて 95.06 % の画素が誤った。距離に直す段では、校正値を一つ無視しただけで形が反り返った。

- この博物館で初めて**実写**を通した 1 本(Middlebury 2014 motorcycle、真値視差つき)。★配布元の注記は真値の穴を NaN と書いているが実際は +inf で、`np.nanmedian` は中央視差を 42.55 px でなく 44.97 px と答える(isfinite で判定している `fill_disparity` と `apply_cmap` は正しく穴として扱った)。 **★既定 `max_disp`=16 は bad2 95.06 % ―― 真の最大視差 59.91 px を下回る設定は前景を丸ごと失うので、崖は 48 と 64 の間に立つ(幾何から先に言える)。ゼロ点 94.04 % に対し SGM 15.81 %、信頼度で下位 4 割を捨てると 6.80 %。★★距離に落とすところで形が反り返る: `depth_from_disparity` に主点オフセット doffs が無く、実写の校正値 31.086 px を無視すると距離が 1.519〜5.243 倍にばらけ、最良の単一スケール 0.3733 を掛けてなお残差 958.3 mm RMS(奥行きレンジ 2889 mm の 33.2 %)、遠い面は +1676 mm 押し出され近い面は -926 mm 引き込まれる。この PoC で doffs を引数に足した(閉形式と最大差 0 mm)。★census は実装が弱いのではなく 64 bit パックで窓が 7 で頭打ち(3/5/7 で 75.27/48.62/35.44 % と伸びている途中)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_real_stereo_depth.py)

</details>
</div>
</div>

<a id="d-poc-stockpile-volume"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_stockpile_volume/07_scan_orbit.mp4"><img src="thumbs/poc_stockpile_volume.jpg" alt="堆積物の体積: 見えない底面と裏側が誤差を決める" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_stockpile_volume/07_scan_orbit.mp4">堆積物の体積: 見えない底面と裏側が誤差を決める</a></div>
<p class="vbrief">鉱山や港の堆積物の在庫量は、山を立体スキャンして体積から出す。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_stockpile_volume" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 堆積物の体積: 見えない底面と裏側が誤差を決める">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 鉱山や港の堆積物の在庫量は、山を立体スキャンして体積から出す。見えない裏側を補間で埋めると、在庫量は +17.20 % の過大に出た。答えを決めるのは、誰も測っていない山の下の地面の仮定である。

- 山の周りを回りながら、3-D スキャンの位置を 1 → 3 か所に増やす。色は補間面と真の面の差。 **在庫量の誤差は +17.20 % → +0.05 %(真の底面、体積の真値は閉形式 3572.6089 m³)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_stockpile_volume.py)

</details>
</div>
</div>

<a id="d-anatomical-hand"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/anatomical_hand_hero.png"><img src="thumbs/anatomical_hand.jpg" alt="実解剖メッシュから組み立てた手の骨格" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/anatomical_hand_hero.png">実解剖メッシュから組み立てた手の骨格</a></div>
<p class="vbrief">MyoSuite の実解剖由来の骨メッシュを MJCF の木から組み立て、Fullseye の <code>render_beauty</code> で描く例。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="anatomical_hand" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 実解剖メッシュから組み立てた手の骨格">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- MyoSuite の実解剖由来の骨メッシュを MJCF の木から組み立て、Fullseye の `render_beauty` で描く例。

- 出典: MyoSuite `myo_sim` の実解剖骨メッシュ(Apache-2.0)。骨の配置は MJCF をたどる。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples_3d/anatomical_hand.py)

- 使った Fullseye の op: `mesh.read_mesh` · `render3d.look_at` · `render3d.intrinsics_from_fov` · `render_beauty.render_beauty`

</details>
</div>
</div>

<a id="d-science-dino-three-views"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/science_dino_terrain.png"><img src="thumbs/science_dino_three_views.jpg" alt="Triceratops 骨格標本を三通りに見る" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/science_dino_terrain.png">Triceratops 骨格標本を三通りに見る</a></div>
<p class="vbrief">Triceratops 骨格標本の実スキャンを、レントゲン風投影、標高地図、影絵から取り出す骨格の三通りで見る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="science_dino_three_views" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: Triceratops 骨格標本を三通りに見る">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- Triceratops 骨格標本の実スキャンを、レントゲン風投影、標高地図、影絵から取り出す骨格の三通りで見る。三枚は同じ標本メッシュから作る。

- 出典: Smithsonian Institution の Triceratops horridus 骨格標本スキャン(CC0)。 [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/tools/gen_science_gallery.py)

- 使った Fullseye の op: `sample_surface` · `elevation_map` · `colorize_height` · `voxelize` · `vol_gaussian` · `vol_mip` · `look_at` · `render_mesh` · `sk_skeleton`

<div class="vg vs">
<a href="../articles/assets/science_dino_xray.png"><img src="../articles/assets/science_dino_xray.png" alt="レントゲン風投影" loading="lazy" width="200" height="200"></a>
<a href="../articles/assets/science_dino_skeleton.png"><img src="../articles/assets/science_dino_skeleton.png" alt="影絵から骨格を取り出す" loading="lazy" width="200" height="200"></a>
</div>

</details>
</div>
</div>

**X線CT・ボリューム処理**

<a id="d-poc-weld-radiograph-porosity"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png"><img src="../articles/assets/poc/poc_weld_radiograph_porosity/story.ja.gif" alt="溶接 X 線像の気孔: 固定しきい値は余盛の縁まで拾う" loading="lazy" width="260" height="260"></picture></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_weld_radiograph_porosity/02_map_detections.png">溶接 X 線像の気孔: 固定しきい値は余盛の縁まで拾う</a></div>
<p class="vbrief">溶接の X 線透過像で気孔を数え損なうと、溶接の等級を間違える。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_weld_radiograph_porosity" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 溶接 X 線像の気孔: 固定しきい値は余盛の縁まで拾う">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 溶接の X 線透過像で気孔を数え損なうと、溶接の等級を間違える。固定しきい値は余盛の縁まで気孔と数え、塊を 124 個も出した。背景を推定してから検出すると本物の気孔に絞れ、等級を誤る画像が大きく減った。

- 板厚 10 mm + 円弧の余盛 + 球形気孔を Beer–Lambert(吸収による指数減衰則) で閉形式に描き、散乱・不鋭度・粒状雑音を足した透過像。固定しきい値のゼロ点は余盛のつま先を気孔に数える(塊 124 個、合計面積 15.19 mm²、真値 7.93)。検出の崖は CNR = 16.12·d² から先に予測でき、50 % 検出径は Rose の CNR = 4 では 0.50 mm と外れ、平滑化と最小面積 3 px を入れた予測 0.58 mm に対し実測 0.57 mm。背景推定 op の窓上限(矩形オープニング 9 px)は 2.0 mm から検出率 50 % を割り 2.5 mm で 0 % の崖になる ―― op を選ぶことが測定範囲を選ぶ。散乱 SPR=1 は体積径を (1+SPR)^(-1/3) で -22.6 %(予測 -20.6 %)縮める。 **等級を 1 段間違える画像はゼロ点 90 % → 体積径 23 %。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_weld_radiograph_porosity.py)

- 使った Fullseye の op: `blob_features` · `blob_label` · `blob_overlay` · `blob_select` · `estimate_noise` · `gauss_image` · `gen_measure_rectangle2` · `gray_opening_rect` · `log_image` · `measure_pairs` · `measure_pos` · `median_rect` · `sk_rolling_ball` · `xsitk_grayscale_grindpeak`

- 用語: Beer–Lambert — 均一な吸収媒体を通る光の透過率が、濃度と光路長に対して指数関数的に減るという法則。

</details>
</div>
</div>

<a id="d-poc-am-thermal-to-ct"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_am_thermal_to_ct/07_ct_hole_crown.png"><img src="thumbs/poc_am_thermal_to_ct.jpg" alt="積層造形品の実 CT で下向き面の荒れを測る" loading="lazy" width="260" height="260"></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_am_thermal_to_ct/07_ct_hole_crown.png">積層造形品の実 CT で下向き面の荒れを測る</a></div>
<p class="vbrief">金属の積層造形で作った部品を、公開の X 線 CT の断面で調べる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_am_thermal_to_ct" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 積層造形品の実 CT で下向き面の荒れを測る">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 金属の積層造形で作った部品を、公開の X 線 CT の断面で調べる。張り出した下向きの面は、上向きの面より荒れが大きく 63 マイクロメートルだった。同じ傾きどうしで比べると差は小さく、熱画像の解析との対応付けはまだ示していない。

- 熱画像は裸のIn718板上の単トラック、CTは別実験・別造形物のOverhang Part X4であり、工程前後を対応付けない。2026-10-02の記録値では、4095 DLは放射率1で1401℃、0.3で1641℃。CTと設計のDiceは0.981。 **表面は下向き63、上向き32マイクロメートルだが、同じ傾き同士では1.16倍。内部空隙は0個、検出下限は約63マイクロメートル。熱画像条件とCT欠陥の対応は示していない。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_am_thermal_to_ct.py)

</details>
</div>
</div>

**光学・干渉・偏光**

<a id="d-poc-sem-tem-same-particle"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_sem_tem_same_particle/08_tem_focus_sweep.gif"><picture><source media="(prefers-reduced-motion: reduce)" srcset="../articles/assets/poc/poc_sem_tem_same_particle/02_same_specimen_sem_tem.png"><img src="../articles/assets/poc/poc_sem_tem_same_particle/story.ja.gif" alt="同じ粒子でも SEM と TEM で粒径が数 nm ずれる" loading="lazy" width="260" height="260"></picture><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_sem_tem_same_particle/08_tem_focus_sweep.gif">同じ粒子でも SEM と TEM で粒径が数 nm ずれる</a></div>
<p class="vbrief">同じナノ粒子を、表面をなぞる電子顕微鏡と透かして見る電子顕微鏡で撮り、粒径を比べる。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_sem_tem_same_particle" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 同じ粒子でも SEM と TEM で粒径が数 nm ずれる">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 同じナノ粒子を、表面をなぞる電子顕微鏡と透かして見る電子顕微鏡で撮り、粒径を比べる。直径 52 nm の粒子でも、撮り方としきい値の置き方で読みが数 nm ずれた。どちらのずれも共通の真値で採点し、縁のぼけや焦点外れの式で説明できる。

- 同じ球形・ファセット粒子14個の台帳から二つの像を作り、面積相当径、最大傾斜、接触対の分水嶺、傾斜像の高さ、限定角再構成を共通の真値で採点する。 **52 nm粒子では走査像のしきい値径は+4.16 nm、透過像は正焦点で-0.18 nm、焦点外れ12000 nmで+9.82 nm。走査像の偏りはガウス縁の閉形式2 sqrt(2 ln 2) sigmaに一致し、透過像の暗い縁はsqrt(lambda defocus)に10%以内。反射信号の材料比は公表された反射係数、立体計測は平行投影の閉形式と完全角再構成で検算する。新opなし、学習0、較正0。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_sem_tem_same_particle.py)

</details>
</div>
</div>

**ロボット・空間知覚**

<a id="d-poc-pegsim-insertion"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/poc/poc_pegsim_insertion/04_pegsim_insert_corrected.gif"><img src="thumbs/poc_pegsim_insertion.jpg" alt="手首カメラで穴に寄せてペグを入れる(12 / 12 成功)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/poc/poc_pegsim_insertion/04_pegsim_insert_corrected.gif">手首カメラで穴に寄せてペグを入れる(12 / 12 成功)</a></div>
<p class="vbrief">柔らかい手首のロボットが、手首のカメラで穴の位置を測ってペグを差し込む。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="poc_pegsim_insertion" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 手首カメラで穴に寄せてペグを入れる(12 / 12 成功)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- 柔らかい手首のロボットが、手首のカメラで穴の位置を測ってペグを差し込む。測って寄せる動きを繰り返し、横のずれを 0.03 mm まで詰めてから下ろした。接触の力は物理シミュレータで計算し、学習は使っていない。

- 手首カメラで穴の位置を測って寄せ、柔らかい手首でペグを入れる(MuJoCo)。 **サーボ 7 回で真のずれ 2.24 → 0.03 mm。補正ありの挿入は 12 / 12 成功。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/examples/poc_pegsim_insertion.py)

</details>
</div>
</div>

<a id="d-go2-trail-footholds"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener"><img src="thumbs/go2_trail_footholds.jpg" alt="Go2 が深度で足場を選び 5 段の山道に挑む" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener">Go2 が深度で足場を選び 5 段の山道に挑む</a></div>
<p class="vbrief">MuJoCo の Go2 が、後半ほど難しくなる 5 段の山道の段 1〜4 を進むが、段 5 は足場を選んでも 6 種すべてで転倒した。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="go2_trail_footholds" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: Go2 が深度で足場を選び 5 段の山道に挑む">?</button></span></p>
<p class="vm"><a href="https://youtu.be/FBtlYrHev74" target="_blank" rel="noopener">YouTube で見る</a></p>
<details markdown="1">
<summary>くわしく</summary>

- MuJoCo の Go2 が、後半ほど難しくなる 5 段の山道の段 1〜4 を進むが、段 5 は足場を選んでも 6 種すべてで転倒した。頭の深度を点群と標高の地図へ変換し、Fullseye の地形関数で足場候補と着地点を選ぶ。制御は学習済み重みを使わないルールベースのトロット。本編は YouTube の長尺動画。

- 深度から作った標高の地図に、通れる場所、段差の縁、平らな足場候補を重ね、次の着地点を選ぶ。図はロボット、岩と段、足場候補、深度、標高の地図を一画面で示す。Go2 のモデルは MuJoCo Menagerie 収録(BSD-3-Clause)。地形は国土地理院の地理院タイルを加工(PDL1.0)。 **5 段は勾配 5°→14.5°、岩の最大 11 cm、段の最大 10 cm。段 5 は足場を選んでも 6 種すべてで転倒し、このルールベースのトロットの限界だった。学習済みの重みは使わず、真値は審判だけが使う。限界: 深度に雑音なし、自機の除去は描画 group で代用、摩擦は一様、岩は凸形、段は丸太を模した剛体。**

- 使った Fullseye の op: `terrain.elevation_map` · `terrain.fuse_elevation` · `terrain.traversability` · `terrain.foothold_score` · `terrain.step_edges` · `terrain.foothold_candidates` · `terrain.fill_gaps` · `terrain.ground_surface`

</details>
</div>
</div>

**人型ロボット**

<a id="d-g1-iroha-climb"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener"><img src="thumbs/g1_iroha_climb.jpg" alt="G1 がつづら折りの山道を登る" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener">G1 がつづら折りの山道を登る</a></div>
<p class="vbrief">MuJoCo の G1 が、公開標高データ上に設計した 5 段のつづら折りを、頭の深度カメラから勾配と足場を読んで登る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="g1_iroha_climb" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: G1 がつづら折りの山道を登る">?</button></span></p>
<p class="vm"><a href="https://youtu.be/oP1TBK9NwQM" target="_blank" rel="noopener">YouTube で見る</a></p>
<details markdown="1">
<summary>くわしく</summary>

- MuJoCo の G1 が、公開標高データ上に設計した 5 段のつづら折りを、頭の深度カメラから勾配と足場を読んで登る。制御はルールベースで、転倒も不合格の門も隠さない。本編は YouTube の長尺動画。

- 公開の 5 m 標高データ(GSI DEM5A、PDL1.0)に設計したつづら折りの道を MuJoCo Menagerie の G1 が登る。頭のカメラの理想化した雑音つき深度から Fullseye の地形関数で勾配と足場を求め、ルールベースの DCM 歩容計画と全身逆動力学 QP で、学習済み重みとモーションキャプチャなしに 5 段(勾配 4 %〜15 %)を進む。道は地形データ上の設計で、測量ではない。 **転倒 1 回を隠さず映し、固定した規則で置き直してゴールの 213 m に到達した。門は 22 件中 19 件合格、3 件不合格: 左右交互(同じ足の連続着地 7 回)、歩行中の自己接触なし、ロボットの影(基準未満 6/125 コマ、影面積÷身長の 2 乗の最小 0.00 %、基準 0.10 %)。**

- 使った Fullseye の op: `terrain.ground_plane` · `terrain.foothold_score`

</details>
</div>
</div>

**自動運転**

<a id="d-carla-iroha-haze"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener"><img src="thumbs/carla_iroha_haze.jpg" alt="霞のヘアピンを登る(CARLA)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener">霞のヘアピンを登る(CARLA)</a></div>
<p class="vbrief">CARLA の模擬カメラと LiDAR を Fullseye で読み、ルールで操舵と速さを決めて霞の山道を登る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="carla_iroha_haze" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 霞のヘアピンを登る(CARLA)">?</button></span></p>
<p class="vm"><a href="https://youtu.be/XN1mGAftSlY" target="_blank" rel="noopener">YouTube で見る</a></p>
<details markdown="1">
<summary>くわしく</summary>

- CARLA の模擬カメラと LiDAR を Fullseye で読み、ルールで操舵と速さを決めて霞の山道を登る。白線が見える距離の中で止まれる速さまで落とす。本編は YouTube の長尺動画。

- 霞の中のヘアピンを登る 11.5 秒(本編 251.5〜263 秒)。白線が見える距離からその中で止まれる速さを出し、画面の「速さを決めた理由: 見通し」のとおり目標の速さを止まれる速さ 22.8 km/h に合わせる。 出典: 地形 国土地理院 DEM5A(PDL1.0。左右反転、道路と標識は自作)、CARLA(コード MIT・アセット CC-BY)。 **本編(登り 3.38 km)で衝突 0、車線中央からのずれ 中央値 0.066 m・最大 0.418 m、標識 9 枚中 2 枚を読み読み違い 0(審判は地図と CARLA)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/driveenv.py)

- 使った Fullseye の op: `driveenv.sight_stop_speed` · `driveenv.mor_from_beta` · `driveenv.road_row_distance` · `drivelateral.curve_speed_limit` · `drivelateral.pure_pursuit_curvature` · `drivettc.ttc_from_range` · `pcseg.remove_ground` · `pcseg.euclidean_clusters` · `matching.create_ncc_model` · `matching.find_ncc_model` · `carlabridge.carla_intrinsics`

</details>
</div>
</div>

<a id="d-driving-evolution"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener"><img src="thumbs/driving_evolution.jpg" alt="部品を足す前と後(運転の 9 章)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener">部品を足す前と後(運転の 9 章)</a></div>
<p class="vbrief">Fullseye の運転の部品(すべてルールベース)を、2026-09-28 から 2026-11-05 までにどの場面で足したかを、時代順の 9 章にまとめた長尺動画の抜粋。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="driving_evolution" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 部品を足す前と後(運転の 9 章)">?</button></span></p>
<p class="vm"><a href="https://youtu.be/6J3chWv5yHg" target="_blank" rel="noopener">YouTube で見る</a></p>
<details markdown="1">
<summary>くわしく</summary>

- Fullseye の運転の部品(すべてルールベース)を、2026-09-28 から 2026-11-05 までにどの場面で足したかを、時代順の 9 章にまとめた長尺動画の抜粋。9 章のうち 7 章は、ある版が失敗する場面と、部品を足した版が越える場面を左右に並べる(第 1 章は出発点、第 8 章は到達点で、失敗と改良の対を作らない)。本編は YouTube の長尺動画。

- 第 9 章「森の影と白線」の霞の日の 11.0 秒(本編 194.6〜205.6 秒)。左(橙)は git の前の版(2026-11-02)のコードを今回 2026-11-05 の森で走らせた絵、右(青)は 2026-11-05 の版の当時の画面で、同じ地図・同じ出発点。前の版は森の影で白線を見失い、対向車線の外へ出る。失敗する側の正体は章ごとに違う(この章は git の前の版)。走行は各 1 回。前の版は 100 m で止まったので、比べた距離は 100 m と 964 m で違う。霞が無くても前の版は同じヘアピンで失敗した(原因は霞だけではない)。左右の版の差は車線認識の 4 か所と運転のスクリプトと上限速度(30 → 36 km/h)で、どれが効いたかは切り分けていない。ほかの章の限界(第 8 章の衝突 1 件、第 7 章は場面に合わせて選んだ設定)は動画の概要欄にある。この章の運転のスクリプトは非公開で、使った op は公開。 出典: 地形 国土地理院 DEM5A(PDL1.0。左右反転、道路と標識は自作)、CARLA(コード MIT・アセット CC-BY)。 **審判(地図の真値、この動画のために書いた審判)、霞の日: 前の版は車線の外へ出て 100 m で止まった(車線外 440 コマ。出たあと止まっていた時間を含む。記録は 644 コマ、止まっていたのは 243 コマ)・衝突 0、2026-11-05 の版は 964 m で車線外 0 コマ・衝突 0。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/opsdrive.py)

- 使った Fullseye の op: `driveenv.sight_stop_speed` · `driveenv.mor_from_beta` · `driveenv.road_row_distance` · `drivelateral.curve_speed_limit` · `drivelateral.pure_pursuit_curvature` · `drivettc.ttc_from_range` · `pcseg.remove_ground` · `pcseg.euclidean_clusters` · `matching.create_ncc_model` · `matching.find_ncc_model` · `carlabridge.carla_intrinsics`

</details>
</div>
</div>

<a id="d-carla-ginza-perception"></a>
<div class="vc vmc">
<a class="vcard-media" href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener"><img src="thumbs/carla_ginza_perception.jpg" alt="銀座の車載カメラから信号・車・距離を読む(CARLA)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener">銀座の車載カメラから信号・車・距離を読む(CARLA)</a></div>
<p class="vbrief">CARLA の中の銀座・中央通りを走る車のカメラ画像と深度だけから、Fullseye が信号の灯の色・車・距離を読む。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="carla_ginza_perception" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 銀座の車載カメラから信号・車・距離を読む(CARLA)">?</button></span></p>
<p class="vm"><a href="https://youtu.be/jf1ToHYNGC0" target="_blank" rel="noopener">YouTube で見る</a></p>
<details markdown="1">
<summary>くわしく</summary>

- CARLA の中の銀座・中央通りを走る車のカメラ画像と深度だけから、Fullseye が信号の灯の色・車・距離を読む。運転は CARLA の自動運転が行い、Fullseye は見るだけ。シミュレータの正解は Fullseye に渡さず、採点だけに使った。本編は YouTube の動画(日本語)。

- 日本の信号は青→黄→赤→青の順にだけ変わるとして灯ごとの履歴を追う。順序外の変化は 0.5 秒続いて初めて出し、遠い灯は同じ色を 3 コマ確かめる。一つの灯器に二色は出さず、より安全な色を確かめる間は古い色を残さず「不確か」にする。車は深度で路面より高い画素を塊にする。深度はシミュレータ値にステレオ相当の雑音を足したもので、本物のステレオ計算ではない。逆光・夜・雨は無い。出典: 地図 © OpenStreetMap contributors(ODbL)、沿道の建物 3D 都市モデル Project PLATEAU(PDL1.0)、CARLA(コード MIT・アセット CC-BY)。 **5 章・94.5 秒・5 交差点: 灯は色を出した割合 92.5 %、出したときの正解率 98.6 %、控えた分も外れに数えると 91.2 %。前方の信号は決めた割合 98.6 %、決めたときの正解率 99.4 %、控えた分も外れに数えると 98.0 %。車の再現率 86.6 %(60 m 以内・200 画素以上見える車)、距離誤差の中央値 0.22 m(雑音を足す前の深度との差)。調整に使わなかった seed 27 を凍結版 011c161(規則を固めた版)で一度だけ処理すると、色を出した灯の正解率は 99.1 %、前方の信号は控えた分も外れに数えて 89.3 %で、後続修正後の最終版の値ではない。遠い信号の判断に弱点が残る。**

- 使った Fullseye の op: `carlabridge.carla_intrinsics` · `color_pca.trans_from_rgb` · `blob2d.blob_label` · `blob2d.blob_features`

</details>
</div>
</div>

**ロボットの目(Fullseye が知覚を担当)**

<a id="d-evis-bean-track"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/media/evis_bean_track_fullseye.mp4"><img src="thumbs/evis_bean_track.jpg" alt="箸先カメラで豆を見失わずに追う(シミュレータ)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/media/evis_bean_track_fullseye.mp4">箸先カメラで豆を見失わずに追う(シミュレータ)</a></div>
<p class="vbrief">シミュレータの中で、箸先に付けたカメラの映像から Fullseye が豆を見失わずに追う。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="evis_bean_track" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 箸先カメラで豆を見失わずに追う(シミュレータ)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- シミュレータの中で、箸先に付けたカメラの映像から Fullseye が豆を見失わずに追う。見えているコマではすべて検出し、重心の位置もほぼ真値どおりだった。

- 同じ場面の箸先カメラの映像で、Fullseye が豆を検出して追う。 **見えている 163 コマすべてで検出(163 / 163)、重心の誤差は真値比で中央値 0.10 px。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/tools/gen_evis_media.py)

</details>
</div>
</div>

<a id="d-evis-stereo-depth"></a>
<div class="vc vmc">
<a class="vcard-media" href="../articles/assets/media/evis_stereo_fullseye.mp4"><img src="thumbs/evis_stereo_depth.jpg" alt="両眼ステレオで豆までの距離を測る(シミュレータ)" loading="lazy" width="260" height="260"><b>&#9654;</b></a>
<div class="vt">
<div class="vh"><a href="../articles/assets/media/evis_stereo_fullseye.mp4">両眼ステレオで豆までの距離を測る(シミュレータ)</a></div>
<p class="vbrief">シミュレータの中の筋骨格ヒューマノイドが、自分の両眼のカメラで箸の先の豆までの距離を測る。<span class="vqw">&nbsp;<button type="button" class="vq" data-ask="evis_stereo_depth" title="この展示を AI に聞く" aria-label="この展示を AI に聞く: 両眼ステレオで豆までの距離を測る(シミュレータ)">?</button></span></p>
<details markdown="1">
<summary>くわしく</summary>

- シミュレータの中の筋骨格ヒューマノイドが、自分の両眼のカメラで箸の先の豆までの距離を測る。映像はシミュレータの描画で、実機のカメラ映像ではない。

- シミュレータ上の筋骨格ヒューマノイドが箸で豆を打つ場面を、自分の両眼のカメラ(瞳孔間距離 64 mm)で描画し、Fullseye がステレオ視差 → 深度を毎コマ計算する。 **豆までの距離の誤差は中央値 0.66 %・最大 1.91 %(読める 229 / 241 コマ)。** [ソース](https://github.com/furuse-kazufumi/fullseye/blob/master/tools/gen_evis_media.py)

</details>
</div>
</div>

[本ページへ戻る](index.md)

<style>
.vask{position:fixed;right:14px;bottom:14px;z-index:30}
body{padding-bottom:72px}
.vask>summary{list-style:none;display:block;width:48px;height:48px;border-radius:50%;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.35);user-select:none}
.vask>summary::-webkit-details-marker{display:none}
.vask>summary svg{display:block}
.vask-p{position:absolute;right:0;bottom:58px;width:min(340px,calc(100vw - 28px));max-height:calc(100vh - 86px);overflow-y:auto;box-sizing:border-box;border:1px solid #d0d7de;border-radius:8px;padding:10px 12px;background:#fff;box-shadow:0 4px 16px rgba(0,0,0,.25);font-size:14px;line-height:1.5}
.vask-p p{margin:0 0 6px}
.vask-p [hidden]{display:none}
.vask-p textarea{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:6px 8px;border:1px solid #d0d7de;border-radius:6px}
.vask-p .vask-c{padding:6px 8px;border-radius:6px;background:#f6f8fa}
.vask-c button{float:right;width:24px;height:24px;margin:0 0 0 6px;padding:0;border:1px solid #d0d7de;border-radius:50%;background:#fff;color:#0D2039;font:inherit;line-height:1;cursor:pointer}
.vask-s{display:flex;flex-wrap:wrap;gap:2px 14px;margin:0 0 8px}
.vask-s label{display:inline-flex;align-items:center;gap:4px;cursor:pointer}
.vask-b{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.vask-b button,.vask-b a{font:inherit;line-height:1.2;padding:8px 12px;border:1px solid #0D2039;border-radius:6px;background:#fff;color:#0D2039;text-decoration:none;cursor:pointer}
.vask-b a{background:#0D2039;color:#fff;font-weight:700}
.vask-p .vask-k{margin:8px 0 2px;font-size:12px;color:#57606a}
.vask-p .vask-m{min-height:1.2em;color:#1a7f37}
.vask-p .vask-e{color:#9a6700}
.vask-p .vask-n{font-size:12px;color:#57606a;margin:0}
.vq{position:relative;display:none;box-sizing:border-box;width:20px;height:20px;margin:0 0 0 4px;padding:0;border:2px solid #14B8A6;border-radius:50%;background:#0D2039;color:#FFF3D6;font:700 12px/16px "Segoe UI","Helvetica Neue",Arial,sans-serif;text-align:center;vertical-align:text-bottom;cursor:pointer;-webkit-appearance:none;appearance:none}
.vq::after{content:"";position:absolute;left:-9px;top:-9px;right:-9px;bottom:-9px}
.vq:hover,.vq:focus-visible{background:#14B8A6;color:#0D2039}
@media screen{.vjs .vq{display:inline-block}}
.vqw{white-space:nowrap}
.vcell{position:relative}
.vcell>.vq{position:absolute;left:5px;top:5px;margin:0;box-shadow:0 0 0 1px rgba(255,255,255,.8)}
.vcell>.vq::after{left:-5px;top:-5px;right:-11px;bottom:-11px}
@media print{.vask,.vq{display:none}}
</style>

<details class="vask" id="vask" data-prompt="画像処理ライブラリ Fullseye(https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)で、次の課題にどう取り組めるかを教えてください。&#10;課題: {q}&#10;&#10;用途別の索引 https://furuse.work/CAPABILITIES.html と op の索引 https://furuse.work/ops/INDEX.html を読み、そこに書かれている内容だけを根拠に、(1) 使う op の組み合わせと順番、(2) 限界と注意、(3) 参考にしたページの URL を答えてください。文書に無いことは「文書に無い」と答え、op の名前を推測で作らないでください。日本語で答えてください。ページを読めず、下に索引の写しも無い場合は、推測で答えずに「ページを読めない」と答えてください。" data-empty="先に、相談したいことを書いてください。" data-copied="相談文をコピーしました。開いた AI に質問が入っていないとき、AI がページを読めないと答えたときは、貼り付けてください。" data-failed="コピーできませんでした。下の文を選んで写してください。" data-poc-prompt="画像処理ライブラリ Fullseye(https://furuse.work/ · GitHub: furuse-kazufumi/fullseye · PyPI: fullseye)の展示「{label}」について教えてください。&#10;質問: {q}&#10;&#10;この展示の公式の説明(展示の台帳の文)を下に貼ります(全文: {url})。&#10;---&#10;{note}&#10;---&#10;この説明と、説明の中のリンク先に書かれていることだけを根拠に答えてください。説明に無いことは「説明に無い」と答え、数字や op の名前を推測で作らないでください。専門外の人にも分かる言葉で、日本語で答えてください。" data-poc-q="この展示は何をしていて、何が分かるのですか。限界も教えてください。" data-poc-ph="例: この方法の限界は? ほかの材料にも使える?" data-poc-none="(説明の本文は上の URL にあります)" data-index="下は用途別の索引の写しです(1 行 = できること: 使う op の順/例のスクリプト)。上の URL を読めない場合は、この写しだけを根拠に答えてください。" data-poc-cut="(説明はここで切れています。続きは上の URL の全文にあります)" data-wait="説明を読み込んでいます。少し待って、もう一度押してください。" data-nonote="説明を読み込めませんでした。相談文には説明の URL だけが入っています。" data-unknown="その展示の説明が見つかりませんでした。課題から相談できます。">
<summary title="AI に相談する" aria-label="AI に相談する"><svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false"><circle cx="24" cy="24" r="24" fill="#0D2039"/><circle cx="24" cy="24" r="20" fill="none" stroke="#14B8A6" stroke-width="5"/><circle cx="24" cy="24" r="14.2" fill="none" stroke="#F5A524" stroke-width="3.2"/><circle cx="24" cy="24" r="10.6" fill="#FFF3D6"/><text x="24" y="30.4" text-anchor="middle" font-family="Segoe UI,Helvetica Neue,Arial,sans-serif" font-size="18" font-weight="700" fill="#0D2039">?</text></svg></summary>
<div class="vask-p">
<p><b>AI に相談する</b></p>
<p id="vask-lead">やりたい検査や計測を書くと、お使いの AI(Perplexity・ChatGPT など)が Fullseye の文書を読んで、op の組み合わせを答えます。</p>
<p id="vask-poc" class="vask-c" hidden><button type="button" id="vask-poc-x" title="展示の指定を外す" aria-label="展示の指定を外す">&#215;</button><b id="vask-poc-name"></b><br><span id="vask-poc-lead">この展示について、お使いの AI に聞けます。質問を空のままにすると、概要を聞きます。</span></p>
<textarea id="vask-q" rows="3" maxlength="300" placeholder="例: 光沢のある金属部品の細い傷を見つけたい" aria-label="相談したい課題"></textarea>
<p class="vask-k" id="vask-ai-label">どの AI で聞きますか</p>
<div class="vask-s" role="radiogroup" aria-labelledby="vask-ai-label"><label><input type="radio" name="vask-ai" value="pplx" checked> Perplexity</label><label><input type="radio" name="vask-ai" value="gpt"> ChatGPT</label><label><input type="radio" name="vask-ai" value="claude"> Claude</label></div>
<div class="vask-b"><a id="vask-go" href="https://www.perplexity.ai/" target="_blank" rel="noopener">相談する</a><button type="button" id="vask-copy">相談文をコピー</button></div>
<p id="vask-msg" class="vask-m" role="status" aria-live="polite"></p>
<textarea id="vask-out" rows="4" readonly hidden aria-label="相談文をコピー"></textarea>
<p class="vask-n">書いた文は、押したときに選んだ AI のサービスへ渡ります(このサイトには送られません)。答えは文書で確かめてください。</p>
</div>
</details>

<script>
(function () {
  var box = document.getElementById("vask");
  if (!box) { return; }
  // The small "?" buttons (button.vq) do nothing without this script, so the style hides them until it runs.
  var root = document.documentElement;
  if (root && root.classList) { root.classList.add("vjs"); }
  var q = document.getElementById("vask-q"), msg = document.getElementById("vask-msg"), out = document.getElementById("vask-out");
  var go = document.getElementById("vask-go"), lead = document.getElementById("vask-lead");
  var pocRow = document.getElementById("vask-poc"), pocName = document.getElementById("vask-poc-name"), pocX = document.getElementById("vask-poc-x");
  var SERVICES = {"pplx": ["https://www.perplexity.ai/", "https://www.perplexity.ai/search?q="], "gpt": ["https://chatgpt.com/", "https://chatgpt.com/?q="], "claude": ["https://claude.ai/new", "https://claude.ai/new?q="]};
  var NOTES = "ask/", NOTE_URL = "https://furuse.work/view2026/ask/", NOTE_LANG = "ja";
  var URL_Q = 150, POC_Q = 100, ROOM = 5200;
  var POC_L = 1300;
  var WAIT_MS = 6000;
  var PH = q.getAttribute("placeholder") || "", poc = null, INDEX = "", wanted = false, opener = null;
  var pocLead = document.getElementById("vask-poc-lead"), POC_LEAD = pocLead ? pocLead.textContent : "";
  var POC_X = pocX ? pocX.getAttribute("title") || "" : "", cleared = false, PAGE_MAX = 12000, pageMemo;
  // Under /ops/ (only the box made for those pages carries data-page-prompt): a help page or a guide is asked about as a page;
  // the index of one family is named in the general question; the top index is the general question as it is.
  var where = (function () {
    var path = typeof location !== "undefined" && location.pathname ? location.pathname : "";
    var m = /\/ops\/(?:(.*)\/)?([^\/]+?)(?:\.html)?$/.exec(path);
    if (!m || !box.getAttribute("data-page-prompt")) { return {}; }
    var url = "https://furuse.work/" + path.replace(/^\/+/, "");
    if (/^INDEX(\.[a-z]+)?$/.test(m[2])) { return m[1] ? {index: true, here: url} : {index: true}; }
    return {page: url};
  })();
  // On an index, say where one operator is asked about: on that operator's own help page.
  if (where.index && lead && box.getAttribute("data-tip")) { lead.textContent = (lead.textContent || "") + box.getAttribute("data-tip"); }
  function chosen() {
    var r = box.querySelector('input[name="vask-ai"]:checked');
    return SERVICES[r ? r.value : ""] || SERVICES["pplx"];
  }
  function size(s) { try { return encodeURIComponent(s).length; } catch (e) { return Infinity; } }
  function enc(s) { try { return encodeURIComponent(s); } catch (e) { return encodeURIComponent(s.replace(/[\uD800-\uDFFF]/g, "")); } }
  function fill(tpl, v) { return tpl.replace(/\{(label|q|url|note)\}/g, function (m, k) { return v[k]; }); }
  function load(name) {
    if (typeof fetch !== "function") { return Promise.resolve(""); }
    // Give up after a few seconds: a stalled venue network must not leave the visitor waiting. Then the question goes without the description.
    return new Promise(function (resolve) {
      var done = false, ctl = typeof AbortController === "function" ? new AbortController() : null;
      var timer = setTimeout(function () { finish(""); if (ctl) { ctl.abort(); } }, WAIT_MS);
      function finish(s) { if (!done) { done = true; clearTimeout(timer); resolve(s); } }
      fetch(NOTES + name + "." + NOTE_LANG + ".txt", ctl ? {signal: ctl.signal} : undefined)
        .then(function (r) { return r.ok ? r.text() : ""; })
        .then(function (s) { finish(s.replace(/\r\n/g, "\n")); }, function () { finish(""); });
    });
  }
  function wantIndex() {
    if (wanted) { return; }
    wanted = true;
    load("capabilities").then(function (s) { INDEX = s.trim(); if (!INDEX) { wanted = false; } });
  }
  function text(forUrl) {
    var t = (q.value || "").replace(/\s+/g, " ").trim();
    var lim = poc ? POC_Q : URL_Q;
    if (forUrl && t.length > lim) { t = t.slice(0, lim).replace(/[\uD800-\uDBFF]$/, "") + "\u2026"; }
    if (!poc) {
      if (!t) { return ""; }
      var g = box.getAttribute("data-prompt").replace("{q}", function () { return t; });
      // On the index of one family, name that index too.
      if (where.here) { g += (box.getAttribute("data-here") || "").replace("{url}", function () { return where.here; }); }
      return !forUrl && INDEX ? g + "\n\n" + box.getAttribute("data-index") + "\n" + INDEX : g;
    }
    // An exhibit and a page (a help page or a guide under /ops/) are asked about the same way, each with its own wording.
    var P = poc.page ? "data-page-" : "data-poc-";
    var tpl = box.getAttribute(P + "prompt"), note = (forUrl && poc.brief) || poc.note || box.getAttribute(P + "none"), lab = poc.label;
    // A very long title alone can overflow the link (a tile title may run past 200 characters): shorten it in the link only.
    if (forUrl && size(lab) > POC_L) {
      while (lab.length > 8 && size(lab) > POC_L) { lab = lab.slice(0, lab.length - 8); }
      lab = lab.replace(/[\uD800-\uDBFF]$/, "") + "\u2026";
    }
    var v = {label: lab, q: t || box.getAttribute(P + "q"), url: poc.url, note: note};
    var s = fill(tpl, v), lo = 0, hi = note.length, mid, part, at;
    var cut = "\n" + (box.getAttribute(P + "cut") || "\u2026");
    if (!forUrl || size(s) <= ROOM) { return s; }
    while (lo < hi) {
      mid = (lo + hi + 1) >> 1;
      v.note = note.slice(0, mid) + cut;
      if (size(fill(tpl, v)) <= ROOM) { lo = mid; } else { hi = mid - 1; }
    }
    // Never cut mid-sentence (a dropped negation or half a number changes the meaning): back up to a sentence end and say it was cut.
    part = note.slice(0, lo);
    at = Math.max(part.lastIndexOf("\u3002"), part.lastIndexOf("\n"), part.lastIndexOf(". "));
    if (at > 60) { part = part.slice(0, at + 1); }
    v.note = part.replace(/\s+$/, "") + cut;
    return fill(tpl, v);
  }
  function say(key) {
    msg.textContent = key ? (box.getAttribute("data-" + key) || "") : "";
    msg.className = key && key !== "copied" ? "vask-m vask-e" : "vask-m";
  }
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
      say(ok ? (poc && !poc.note ? "nonote" : "copied") : "failed");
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
    // Pressed before the description arrived: do not hand over a question without it; ask the visitor to wait.
    if (poc && poc.loading) { if (ev) { ev.preventDefault(); } say("wait"); return ""; }
    var s = text(false);
    if (!s) { if (ev) { ev.preventDefault(); } say("empty"); q.focus(); }
    return s;
  }
  function setPoc(p) {
    poc = p;
    if (pocRow) { pocRow.hidden = !p; }
    if (lead) { lead.hidden = !!p; }
    if (pocName) { pocName.textContent = p ? p.label : ""; }
    q.setAttribute("placeholder", p ? (box.getAttribute((p.page ? "data-page-" : "data-poc-") + "ph") || PH) : PH);
    // The line under the name and the "x" say what is chosen: an exhibit, or (under /ops/) this page.
    if (pocLead) { pocLead.textContent = p && p.page ? (box.getAttribute("data-page-lead") || POC_LEAD) : POC_LEAD; }
    if (pocX && POC_X) {
      var x = p && p.page ? (box.getAttribute("data-page-clear") || POC_X) : POC_X;
      pocX.setAttribute("title", x); pocX.setAttribute("aria-label", x);
    }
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
    go.href = row[1] ? row[1] + enc(text(true)) : row[0];
    copy(s);
  });
  if (pocX) { pocX.addEventListener("click", function () { cleared = true; setPoc(null); q.focus(); }); }
  function named(e) {
    // The accessible name is "<caption>: <name>" and the tooltip is the caption: what is left is the exhibit's name.
    var tip = e.getAttribute("title") || "", name = e.getAttribute("aria-label") || "";
    return tip && name.indexOf(tip + ": ") === 0 ? name.slice(tip.length + 2) : "";
  }
  // An exhibit id: 1 to 64 characters of [a-z0-9_], and not the name of the index copy (that file is not an exhibit).
  function okId(id) { return /^[a-z0-9_]{1,64}$/.test(id) && id !== "capabilities"; }
  function openFor(id, label, from) {
    if (!okId(id)) { return; }
    // The id is never shown as a title (anyone can write one into a link). Until the name is known the title stays empty.
    var p = {id: id, label: label || "", named: !!label, note: "", loading: true, url: NOTE_URL + id + "." + NOTE_LANG + ".txt"};
    opener = from || null;
    // A question written for another exhibit (or for this page) is not about this one: start empty.
    // Kept: text written with nothing chosen (a problem first, then the exhibit), and text for the same exhibit opened again.
    if (poc && poc.id !== id) { q.value = ""; }
    setPoc(p);
    box.open = true;
    q.focus();
    load(id).then(function (s) {
      p.note = s.split(/\r?\n---\r?\n/)[0].trim();
      p.loading = false;
      if (!p.named) {
        // Opened with only an id (a link without a name, or "?ask=<id>" in the address) and no description came back
        // (unknown or withdrawn id, offline, timed out): go back to the general question and say so.
        if (!p.note) { if (poc === p) { setPoc(null); say("unknown"); } return; }
        // Otherwise the name is the first line of the description.
        p.label = p.note.split("\n")[0].trim();
        if (poc === p && pocName) { pocName.textContent = p.label; }
      }
      if (poc === p && msg.textContent === (box.getAttribute("data-wait") || "")) { say(""); }
    });
  }
  function pageText() {
    // The text of the page as the visitor sees it. Left out: the site title the layout puts first, the footer, scripts.
    var root = document.querySelector ? document.querySelector(".markdown-body") : null, parts = [], main = [], label = "", i, c, s, em;
    if (!root || !root.children) { return null; }
    var h1s = root.querySelectorAll ? root.querySelectorAll("h1").length : 0;
    for (i = 0; i < root.children.length; i++) {
      c = root.children[i];
      if ((i === 0 && c.tagName === "H1" && h1s > 1) || /(^|\s)footer(\s|$)/.test(c.className || "")
          || c.tagName === "SCRIPT" || c.tagName === "STYLE") { continue; }
      s = (typeof c.innerText === "string" ? c.innerText : c.textContent || "");
      s = s.replace(/\r\n?/g, "\n").replace(/[ \t\u00a0]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
      if (!label && c.tagName === "H1") { label = s.replace(/\s+/g, " "); }
      // A paragraph that is one emphasised note (the caption of a figure the assistant cannot see) is left out of the short version.
      em = c.tagName === "P" && c.children && c.children.length === 1 && c.children[0].tagName === "EM"
        && (c.children[0].textContent || "").replace(/\s+/g, "").length >= s.replace(/\s+/g, "").length;
      if (s) { parts.push(s); if (!em) { main.push(s); } }
    }
    return {label: label, note: parts.join("\n\n"), brief: main.join("\n\n")};
  }
  function capped(note) {
    // A long guide: paste the head only, cut at the end of a line or a sentence, and say that it was cut.
    if (note.length <= PAGE_MAX) { return note; }
    var part = note.slice(0, PAGE_MAX).replace(/[\uD800-\uDBFF]$/, "");
    var at = Math.max(part.lastIndexOf("\n"), part.lastIndexOf("\u3002"), part.lastIndexOf(". "));
    if (at > PAGE_MAX / 2) { part = part.slice(0, at + 1); }
    return part.replace(/\s+$/, "") + "\n" + (box.getAttribute("data-page-cut") || "\u2026");
  }
  function home() {
    // What the box asks about when no exhibit is chosen: this page (a help page or a guide), unless the visitor dropped it with the "x".
    if (!where.page || cleared) { return null; }
    if (pageMemo === undefined) { pageMemo = pageText() || null; }
    if (!pageMemo || !pageMemo.label || !pageMemo.note) { return null; }
    var p = {id: "", label: pageMemo.label, named: true, note: capped(pageMemo.note), loading: false, url: where.page, page: true};
    // The link has room for the head of the text only: it carries the short version (without the figure notes).
    // The copied question carries everything.
    if (pageMemo.brief && pageMemo.brief !== pageMemo.note) { p.brief = capped(pageMemo.brief); }
    return p;
  }
  function openGeneral(from) {
    opener = from || null;
    setPoc(home());
    box.open = true;
    q.focus();
    if (!poc) { wantIndex(); }
  }
  function askOf(href) {
    // "...?ask=<id>" asks about one exhibit, a bare "...?ask" opens the box. Anything else is not ours.
    var m = /[?&]ask(?:=([a-z0-9_]*))?(?:[&#]|$)/.exec(href || "");
    return m ? {id: m[1] || ""} : null;
  }
  document.addEventListener("click", function (ev) {
    var t = ev.target && ev.target.closest ? ev.target : null;
    if (!t) { return; }
    var b = t.closest("button.vq"), a = b ? null : t.closest("a[href]");
    if (b) {
      var card = b.closest(".vc"), head = card ? card.querySelector(".vh a") : null;
      // A tile or a video has no card heading: take the name from the button itself.
      openFor(b.getAttribute("data-ask") || "", head ? head.textContent.replace(/\s+/g, " ").trim() : named(b), b);
      return;
    }
    // A "?" written as a plain link works where scripts do not run (GitHub, PyPI, articles). On this site it opens the box in place.
    var k = a ? askOf(a.getAttribute("href")) : null;
    // An id this box would not open is left to the browser, like any other link. So is a click meant for a new tab or window.
    if (!k || (k.id && !okId(k.id)) || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || ev.button) { return; }
    ev.preventDefault();
    if (k.id) { openFor(k.id, named(a), a); } else { openGeneral(a); }
  });
  box.addEventListener("change", function () { go.href = chosen()[0]; });
  box.addEventListener("toggle", function () {
    // Closing the box forgets the "x": the next opening starts from this page again (under /ops/).
    if (!box.open) { cleared = false; return; }
    q.focus();
    if (!poc) { var h = home(); if (h) { setPoc(h); } }
    if (!poc) { wantIndex(); }
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape" || !box.open) { return; }
    box.open = false;
    // Go back to the "?" that opened the box. The box sits at the end of the page: focusing its own button would strand a keyboard user there.
    var s = opener && opener.focus && opener.isConnected !== false ? opener : box.querySelector("summary");
    opener = null;
    if (s && s.focus) { s.focus(); }
  });
  var own = box.querySelector("summary");
  if (own && own.addEventListener) {
    own.addEventListener("click", function () {
      opener = null;
      // Under /ops/: choose the page before the box opens, so that its first frame already shows it ("toggle" arrives a moment later).
      if (!box.open && !poc) { var h = home(); if (h) { setPoc(h); } }
    });
  }
  // Deep link "...?ask=<id>" (or a bare "...?ask"): a "?" on GitHub, PyPI or in an article is a plain link that lands here with the box open.
  (function () {
    var k = askOf(typeof location !== "undefined" && location.search ? location.search : "");
    if (!k || (k.id && !okId(k.id))) { return; }
    // Handled once: take "ask" out of the address, so that a reload does not open the box again. Other parameters and the fragment stay.
    if (typeof history !== "undefined" && history.replaceState) {
      var rest = location.search.slice(1).split("&").filter(function (x) { return x && !/^ask(=|$)/.test(x); }).join("&");
      try { history.replaceState(history.state, "", location.pathname + (rest ? "?" + rest : "") + (location.hash || "")); } catch (e) {}
    }
    if (!k.id) { openGeneral(null); return; }
    var b = document.querySelector ? document.querySelector('button.vq[data-ask="' + k.id + '"]') : null;
    if (b && b.scrollIntoView) { b.scrollIntoView({block: "center"}); }
    if (b && b.click) { b.click(); } else { openFor(k.id, "", null); }
  })();
})();
</script>
