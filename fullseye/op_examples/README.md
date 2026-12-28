# Fullseye op の例 / Op examples

op ごとに走る例を全部載せた頁。見出し 1 つに例 1 本。/ One page per op, one runnable example per heading.

## 数式 / Formulas

- [formula_values](formula_values.md) — 式に測った値を入れる / Put measured values into a formula
- [result_latex](result_latex.md) — 結果を LaTeX にする / Turn a result into LaTeX
- [annotate_formula](annotate_formula.md) — 画像の上に数式を置く / Put a formula on a picture

## 光学の図面 / Optics drawings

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

## レーザー・ビーム・スペックル・光切断 / Lasers, beams, speckle and light section

- [gaussian_beam](gaussian_beam.md) — ガウスビームの広がり(スポット径・波面の曲率・Gouy 位相) / Gaussian-beam spot size, curvature and Gouy phase
- [abcd_matrix](abcd_matrix.md) — 近軸の光学系を 1 枚の ABCD 行列に / Compose a paraxial system into one ABCD matrix
- [abcd_trace](abcd_trace.md) — 1 本の近軸光線を ABCD 行列に通す / Trace one paraxial ray through an ABCD matrix
- [fabry_perot_response](fabry_perot_response.md) — Fabry-Perot 共振器の FSR・フィネス・線幅 / Fabry-Perot FSR, finesse and linewidth
- [speckle_field](speckle_field.md) — レーザースペックルの強度像 / Laser speckle intensity image
- [speckle_statistics](speckle_statistics.md) — スペックルのコントラストと粒の大きさ / Speckle contrast and grain size
- [speckle_reduction](speckle_reduction.md) — スペックルを減らした後のコントラスト / Speckle contrast after reduction
- [triangulation_speckle_limit](triangulation_speckle_limit.md) — 三角測量のスペックルの床 / Speckle floor of laser triangulation
- [laser_line_center_centroid](laser_line_center_centroid.md) — 光条の中心(重心) / Laser-line centre by centroid
- [laser_line_center_gauss](laser_line_center_gauss.md) — 光条の中心(ガウスの当てはめ) / Laser-line centre by Gaussian fit
- [laser_line_center_steger](laser_line_center_steger.md) — 光条の中心(Steger の Hessian) / Laser-line centre by Steger's method
- [light_section_rig](light_section_rig.md) — 光切断の装置の幾何 / Light-section rig geometry
- [light_section_render](light_section_render.md) — 断面に当たった光条の像 / Image of the laser line on a profile
- [light_section_profile](light_section_profile.md) — 光条の中心から 3-D の断面へ / Triangulate line centres into a 3-D profile

## 分光・回折格子・薄膜・共焦点・OCT / Spectroscopy, gratings, thin films, confocal and OCT

- [grating_dispersion](grating_dispersion.md) — 回折格子の式・角分散・分解能・重なる次数 / Grating equation, dispersion, resolving power, order overlap
- [czerny_turner_design](czerny_turner_design.md) — Czerny–Turner 分光器の 1 次設計 / First-order Czerny–Turner spectrometer design
- [spectrometer_bandpass](spectrometer_bandpass.md) — 分光器の帯域の幅(スリット・画素・回折) / Spectrometer bandpass from slit, pixel and diffraction
- [wave_grating_orders](wave_grating_orders.md) — 回折格子が各次数を送る角度 / Where a grating sends each order
- [grating_wavelengths](grating_wavelengths.md) — 回折格子の式を波長について解く / Solve the grating equation for the wavelength
- [thin_film_reflectance](thin_film_reflectance.md) — 薄膜の分光反射率 / Spectral reflectance of a thin film
- [confocal_axial_response](confocal_axial_response.md) — 共焦点の軸方向の応答 / Confocal axial response
- [chromatic_confocal_probe](chromatic_confocal_probe.md) — クロマティック共焦点の較正表 / Chromatic confocal calibration table
- [chromatic_confocal_readout](chromatic_confocal_readout.md) — ピークの波長を高さ・厚さに読む / Peak wavelengths to heights and thickness
- [oct_design](oct_design.md) — OCT の性能を撮る前に閉形式で / OCT performance in closed form
- [oct_ascan](oct_ascan.md) — 干渉スペクトルから A スキャン / Spectral interferogram to an A-scan
- [oct_layer_thickness](oct_layer_thickness.md) — A スキャンから層の厚さ / Layer thicknesses from an A-scan

## 結像・MTF・偏光 / Imaging, MTF and polarisation

- [thin_lens](thin_lens.md) — 薄レンズの結像 / Thin-lens imaging
- [depth_of_field](depth_of_field.md) — 被写界深度 / Depth of field
- [relative_illumination](relative_illumination.md) — 周辺光量の落ち(cos⁴ 則) / Natural vignetting (cosine-fourth law)
- [mtf_diffraction](mtf_diffraction.md) — 回折限界の MTF / Diffraction-limited MTF
- [jones_element](jones_element.md) — 偏光素子のジョーンズ行列 / Jones matrix of a polarization element
- [jones_apply](jones_apply.md) — ジョーンズ行列を偏光の状態に掛ける / Apply a Jones matrix to a polarization state
- [stokes_from_jones](stokes_from_jones.md) — ジョーンズベクトルからストークスベクトル / Stokes vector from a Jones vector
- [mueller_apply](mueller_apply.md) — ミュラー行列をストークスベクトルに掛ける / Push a Stokes vector through a Mueller matrix
- [stokes_analyze](stokes_analyze.md) — ストークスベクトルを読む(偏光度・方位・楕円率) / Read a Stokes vector: degree of polarization, azimuth, ellipticity
