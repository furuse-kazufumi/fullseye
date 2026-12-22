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

## 偏光(Jones・Mueller・Stokes・Fresnel) / Polarisation

- [jones_element](jones_element.md) — 偏光素子の Jones 行列 / Jones matrix of a polarisation element
- [jones_apply](jones_apply.md) — Jones ベクトルを素子に通す(マリュスの法則) / Push a Jones vector through an element (Malus's law)
- [stokes_from_jones](stokes_from_jones.md) — Jones ベクトルから Stokes ベクトルへ / Jones vector to Stokes vector
- [mueller_element](mueller_element.md) — 偏光素子の Mueller 行列 / Mueller matrix of a polarisation element
- [mueller_apply](mueller_apply.md) — Stokes ベクトルを Mueller 行列に通す / Push a Stokes vector through a Mueller matrix
- [stokes_analyze](stokes_analyze.md) — 偏光度・向き・楕円率を読む / Degree of polarisation, azimuth, ellipticity
- [mueller_partial_polarizer](mueller_partial_polarizer.md) — 消光比が有限の偏光板 / Polariser with a finite extinction ratio
- [mueller_from_intensities](mueller_from_intensities.md) — 強度の測定から Mueller 行列を求める / Mueller matrix from measured intensities
- [brewster_angle_deg](brewster_angle_deg.md) — ブリュースター角 / Brewster angle
- [fresnel_dielectric](fresnel_dielectric.md) — 誘電体界面の Fresnel 反射率 / Fresnel reflectance of a dielectric interface

## 照明・放射測定 / Illumination and radiometry

- [relative_illumination](relative_illumination.md) — 周辺光量の自然な低下(cos⁴ 則) / Natural vignetting (cosine-fourth law)
- [irradiance_map](irradiance_map.md) — 照明から部品の面への照度(逆二乗則・cos³・cos⁴・E = πL) / Irradiance on the part plane
- [illumination_uniformity](illumination_uniformity.md) — 照度の均一さの数字 / Uniformity figures of an irradiance map
- [render_lambertian](render_lambertian.md) — ランバート面の画像(cos 則) / Lambertian rendering (cosine law)
- [blackbody_spectrum](blackbody_spectrum.md) — 黒体の分光放射輝度(Planck の式) / Blackbody spectral radiance (Planck's law)
- [emva_photon_exposure](emva_photon_exposure.md) — 照度から画素あたりの光子数 / Photons per pixel from the sensor irradiance

## 干渉(位相シフト・フーリエ変換法・白色干渉) / Interferometry

- [synthesize_fringes](synthesize_fringes.md) — 既知の高さから位相シフト縞を作る / Synthesise phase-shifted fringes
- [wrapped_phase](wrapped_phase.md) — 位相シフト縞から巻き込み位相 / Wrapped phase from phase-shifted fringes
- [decode_fringe](decode_fringe.md) — 位相シフト縞から高さまで一括 / Phase-shifted fringes to height
- [fringe_ftp_phase](fringe_ftp_phase.md) — 縞 1 枚から高さ(フーリエ変換法) / Height from one fringe image (FTP)
- [csi_peak_position](csi_peak_position.md) — 白色干渉の包絡線の頂点から高さ / Height from the white-light coherence envelope

## カメラモデル / Camera model

- [project_points](project_points.md) — ピンホールの投影・視野・画素の分解能 / Pinhole projection, field of view, pixel size
- [depth_of_field](depth_of_field.md) — 被写界深度 / Depth of field
- [gen_radial_distortion_map](gen_radial_distortion_map.md) — 半径方向の歪みの逆マップ / Inverse map of radial distortion
