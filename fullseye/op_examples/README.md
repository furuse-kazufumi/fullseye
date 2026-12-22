# Fullseye op の例 / Op examples

op ごとに走る例を全部載せた頁。見出し 1 つに例 1 本。/ One page per op, one runnable example per heading.

- [lens_system](lens_system.md) — 処方(レンズの面の表)を組む / Build a lens prescription
- [lens_section_drawing](lens_section_drawing.md) — レンズの断面図(複数枚でも 1 枚の図) / Lens cross-section layout
- [lens_element_drawing](lens_element_drawing.md) — レンズの製作図(ISO 10110) / Lens manufacturing drawing (ISO 10110)
- [noncoaxial_drawing](noncoaxial_drawing.md) — 鏡・傾き・折り返しのある光学系の図 / Folded, tilted or mirrored optics layout
- [vision_setup_drawing](vision_setup_drawing.md) — 撮像系(カメラ・照明)の設置図 / Machine-vision setup drawing
- [drawing_svg](drawing_svg.md) — 図を SVG に書く / Write a drawing as SVG
- [drawing_dxf](drawing_dxf.md) — 図を DXF(CAD)に書く / Write a drawing as DXF for CAD
- [drawing_raster](drawing_raster.md) — 図を画像(PNG)にする / Render a drawing to an image
- [svg_entities](svg_entities.md) — SVG の図を読み戻す / Read a written SVG back
- [dxf_entities](dxf_entities.md) — DXF の図を読み戻す / Read a written DXF back

## 光線追跡・近軸の量 / Ray tracing and first-order optics

- [thin_lens](thin_lens.md) — 薄レンズの結像(像の位置と倍率) / Thin-lens imaging
- [thick_lens](thick_lens.md) — 厚レンズの焦点距離と主点(閉形式) / Thick lens: focal lengths and principal points
- [paraxial_trace](paraxial_trace.md) — 近軸の量(焦点距離・主点・瞳・F 値) / First-order properties of a prescription
- [trace_rays](trace_rays.md) — 実光線を像面まで追う / Trace real rays to the image plane
- [chief_ray](chief_ray.md) — 主光線を追う / Trace the chief ray
- [spot_diagram](spot_diagram.md) — スポットダイアグラム / Spot diagram

## 収差 / Aberrations

- [seidel_coefficients](seidel_coefficients.md) — 3 次(Seidel)収差の和 / Third-order (Seidel) sums
- [ray_fan](ray_fan.md) — 光線収差図 / Transverse ray-aberration fan
- [opd_map](opd_map.md) — 射出瞳の光路差(波面収差)の地図 / OPD over the exit pupil
- [wavefront_from_opd](wavefront_from_opd.md) — 波面収差の RMS・PV・ストレール比 / Wavefront RMS, PV and Strehl from the traced OPD
- [wavefront_stats](wavefront_stats.md) — Zernike 係数から RMS・PV・ストレール比 / Wavefront statistics from Zernike coefficients
- [chromatic_shift](chromatic_shift.md) — 色収差(波長ごとの焦点・像高・スポット) / Chromatic aberration per wavelength
- [distortion_map](distortion_map.md) — 歪曲と補正の格子 / Distortion and the remap grid
- [defocus_from_shift](defocus_from_shift.md) — 焦点のずれを波面収差(波)に換算 / Focus shift to defocus in waves
- [plate_focus_shift](plate_focus_shift.md) — 平行平板を通した焦点のずれと球面収差 / Focus shift and spherical aberration through a plate

## PSF・MTF・結像 / PSF, MTF and imaging

- [airy_pattern](airy_pattern.md) — 回折限界の点像(Airy) / Airy pattern
- [pupil_psf](pupil_psf.md) — 任意の形の瞳の回折 PSF / PSF of an arbitrary pupil
- [psf_from_opd](psf_from_opd.md) — 実際の瞳の回折 PSF / PSF of the real, aberrated pupil
- [encircled_energy](encircled_energy.md) — 円内エネルギー / Encircled energy
- [energy_radii](energy_radii.md) — エネルギーの割合を含む半径 / Radius holding a given energy fraction
- [mtf_diffraction](mtf_diffraction.md) — 回折限界の MTF / Diffraction-limited MTF
- [mtf_tangential_sagittal](mtf_tangential_sagittal.md) — PSF からタンジェンシャル・サジタルの MTF / Tangential and sagittal MTF from a PSF
- [through_focus_mtf](through_focus_mtf.md) — 焦点の前後での MTF / Through-focus MTF
