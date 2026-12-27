# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Formulas of operations as LaTeX, for the help pages, the formula window and reports.

op の説明に出す数式の表。1 行 = 式と、式の記号が op のどの引数・返り値か。試験は op の実際の返り値と式の計算を比べるので、
**式と実装がずれるとここで落ちる**。足し方: 行を 1 つ足し、``tests/test_formula_help_2026_12_27.py`` の ``CASES`` に入力の例を 1 つ足す。
"""
from __future__ import annotations

import re

#: 式の下に書く断り(英語 -> 日本語)。式の計算そのものは変わらないが、知らないと読み違える事。
NOTES = {
    "sigma: the one passed; with subgroup, the spread inside the subgroups; with neither, the standard deviation of all values (n - 1)":
        "σ: 渡した sigma。subgroup を渡した時は群の中の広がり。どちらも無い時は全部の値の標準偏差(n - 1)",
    "of the points that are left after the floor(exclude_fraction n) points farthest from a first fit are taken out and the fit is repeated":
        "最初の当てはめから遠い順に floor(exclude_fraction n) 点を外し、当てはめ直した残りの点についての値",
    "of the largest connected piece in v": "v の中で一番大きいひと続きの塊についての値",
    "for a surface that faces the light squarely": "灯に正対した面についての値",
    "for the part itself, whose normal is tilted by tilt_deg from the axis of the light": "部品の面についての値。面の法線は灯の軸から tilt_deg だけ傾く",
}
CAPABILITY_SIGMA, EXCLUDED, LARGEST, FACING, ON_THE_PART = NOTES

#: 「何か」に出てくる言葉のうち、名前だけでは分からない物(英語, 日本語)。
WORDS = {
    "area": ("number of pixels of the largest connected piece", "一番大きい塊の画素の数"),
    "perimeter": ("length of its outline", "その輪郭の長さ"),
    "hull_area": ("number of pixels of its convex hull", "その凸包の画素の数"),
    "filled_area": ("number of its pixels with the holes filled", "穴を埋めた時の画素の数"),
    "half_major": ("long half axis of the ellipse with the same second moments", "2 次モーメントが同じ楕円の長い方の半径"),
    "half_minor": ("short half axis of the ellipse with the same second moments", "2 次モーメントが同じ楕円の短い方の半径"),
    "height": ("number of rows it spans", "またがる行の数"),
    "width": ("number of columns it spans", "またがる列の数"),
    "edge_distances": ("distances from its centre of gravity to each of its edge pixels", "重心から縁の画素それぞれまでの距離"),
    "farthest": ("distance from its centre of gravity to its farthest edge pixel", "重心から一番遠い縁の画素までの距離"),
    "central_moment": ("sum over its pixels of (row - mean row)^p (column - mean column)^q", "画素ごとの (行 - 行の平均)^p (列 - 列の平均)^q の和"),
    "mse": ("mean of the squared differences", "差の二乗の平均"),
    "type_range": ("range of the number type: 255 for uint8, 65535 for uint16, 1 for bool and for numbers from 0 to 1", "数の型の幅: uint8 は 255、uint16 は 65535、bool と 0 から 1 の実数は 1"),
    "refractive_index": ("index of the glass at that wavelength; a number is used as it is", "その波長でのガラスの屈折率。数を渡した時はその数"),
    "kept": ("the points that are left after the exclusion", "外した後に残った点"),
    "hyperfocal": ("hyperfocal distance in mm from the focal length (mm), the f-number and the circle of confusion (µm)", "焦点距離(mm)・F 値・許容錯乱円(µm)から決まる過焦点距離(mm)"),
    "surface_point": ("position of the pixel on the part, here the first one", "その画素の部品の上の位置(ここでは最初の画素)"),
    "surface_normal": ("normal of the part at that pixel", "その画素での部品の法線"),
    "angle_of": ("angle between two directions", "2 つの向きのなす角"),
    "sum_over_emitters": ("sum of the single-emitter term max(0, cos theta_e)^m max(0, cos theta_i) / d^2 over all emitters", "光源 1 つ分の項 max(0, cos θ_e)^m max(0, cos θ_i) / d^2 の、全部の光源についての和"),
    "parallel": ("the sine of the angle between the two directions is below 1e-9", "2 つの向きのなす角の正弦が 1e-9 より小さい"),
}

#: op -> (LaTeX, {記号: (何か, 単位)}, 成り立つ条件, 断り)。後の 2 つは省ける。**条件は op の引数だけで書く**(省いた引数は op の既定値)。
#: 引数で計算が変わる op は、既定の枝をここに、ほかの枝を :data:`MORE_FORMULAS` に書き、どの引数でもどれか 1 つが成り立つ形にする。最初の記号が答え: ``return`` か、返り値の表の鍵。ほかは op の引数、または引数から作る式(``two_theta / 2``)。
#: 表や配列を返す op では ``return[行, 列]`` や ``return['鍵']`` も書ける(配列だけなら最初の要素)。定数は数を書く。
#: 単位は引数が受け取る単位そのまま。値と一緒に渡せば formula_values が換算する。
OP_FORMULAS = {
    "snell_angle": (r"\theta_t = \arcsin\frac{n_1 \sin\theta_i}{n_2}", {r"\theta_t": ("return", "deg"), r"\theta_i": ("theta_i_deg", "deg"), "n_1": ("eta1", ""), "n_2": ("eta2", "")}),
    "distance_point_plane": (r"d = \frac{\left|n_x (p_x - q_x) + n_y (p_y - q_y) + n_z (p_z - q_z)\right|}{\sqrt{n_x^2 + n_y^2 + n_z^2}}",
                             {"d": ("return", ""), **{"%s_%s" % (s, c): ("%s[%d]" % (v, i), "") for s, v in (("p", "p"), ("q", "plane_pt"), ("n", "n")) for i, c in enumerate("xyz")}}),
    "beer_lambert_transmittance": (r"T = e^{-\sigma L}", {"T": ("return", ""), r"\sigma": ("sigma_per_mm", "1/mm"), "L": ("path_mm", "mm")}),
    "airy_radius_um": (r"r = 1.22 \lambda N", {"r": ("return", "µm"), r"\lambda": ("wavelength_nm", "nm"), "N": ("f_number", "")}),
    "thin_lens": (r"b = \frac{a f}{a - f}", {"b": ("image_mm", "mm"), "a": ("object_mm", "mm"), "f": ("focal_mm", "mm")}),
    "depth_of_field": (r"H = \frac{f^2}{N c} + f", {"H": ("hyperfocal_mm", "mm"), "f": ("focal_mm", "mm"), "N": ("f_number", ""), "c": ("coc_mm", "mm")}),
    "triangulation_speckle_limit": (r"\delta_z = \frac{C \lambda}{2 \pi \sin u \sin\theta}",
                                    {r"\delta_z": ("delta_z_um", "µm"), "C": ("contrast", ""), r"\lambda": ("wavelength_um", "µm"), "u": ("arcsin(sin_u_obs)", "rad"),
                                     r"\theta": ("arcsin(sin_theta)", "rad")}),
    "scherrer_size": (r"L = \frac{K \lambda}{\sqrt{\beta^2 - \beta_0^2} \cos\theta}",
                      {"L": ("return", "Å"), "K": ("K", ""), r"\lambda": ("wavelength", "Å"), r"\beta": ("fwhm", "deg"), r"\beta_0": ("instrumental_fwhm", "deg"),
                       r"\theta": ("two_theta / 2", "deg")}, "combine == 'gauss'"),
    "psnr": (r"P = 10 \log_{10}\frac{R^2}{E}", {"P": ("return", "dB"), "R": ("data_range or type_range(a)", ""), "E": ("mse(a, b)", "")}, "mse(a, b) > 0"),
    "spc_capability": (r"C_{pk} = \min\left(\frac{U - \mu}{3\sigma}, \frac{\mu - L}{3\sigma}\right)",
                       {"C_{pk}": ("cpk", ""), "U": ("usl", ""), "L": ("lsl", ""), r"\mu": ("mean(signal)", ""), r"\sigma": ("return['std']", "")}, "", CAPABILITY_SIGMA),
    # --- 光学・撮像素子
    "gaussian_beam": (r"w = w_0 \sqrt{1 + \left(\frac{\lambda z}{\pi n w_0^2}\right)^2}",
                      {"w": ("radius_um", "µm"), "w_0": ("waist_um", "µm"), r"\lambda": ("wavelength_um", "µm"), "z": ("distance_mm", "mm"), "n": ("n_medium", "")}),
    "defocus_from_shift": (r"W = \frac{\delta}{8 \lambda N^2}", {"W": ("return", ""), r"\delta": ("shift_um", "µm"), r"\lambda": ("wavelength_um", "µm"), "N": ("f_number", "")}),
    "mtf_diffraction": (r"M = \frac{2}{\pi} \left(\arccos(\lambda N \nu) - \lambda N \nu \sqrt{1 - (\lambda N \nu)^2}\right)",
                        {"M": ("return[1, 1]", ""), r"\lambda": ("wavelength_um", "µm"), "N": ("f_number", ""), r"\nu": ("return[1, 0]", "1/mm")}),
    "mtf_tangential_sagittal": (r"\nu_N = \frac{1}{2 p}", {r"\nu_N": ("nyquist_cpmm", "1/mm"), "p": ("pixel_pitch_um", "µm")}),
    "pixel_shift_resolution_budget": (r"Q = \frac{\lambda N}{p}", {"Q": ("Q", ""), r"\lambda": ("wavelength_um", "µm"), "N": ("f_number", ""), "p": ("pitch_um", "µm")}),
    "fiber_numerical_aperture": (r"A = \sqrt{n_1^2 - n_2^2}", {"A": ("na", ""), "n_1": ("return['n_core']", ""), "n_2": ("return['n_clad']", "")}),
    "fiber_v_number": (r"V = \frac{2 \pi a A}{\lambda}", {"V": ("v", ""), "a": ("core_radius_um", "µm"), "A": ("na", ""), r"\lambda": ("wavelength_nm", "nm")}),
    "brewster_angle_deg": (r"\theta_B = \arctan\frac{n_2}{n_1}", {r"\theta_B": ("return", "deg"), "n_1": ("n1", ""), "n_2": ("n2", "")}),
    "critical_angle_deg": (r"\theta_c = \arcsin\frac{n_2}{n_1}", {r"\theta_c": ("return", "deg"), "n_1": ("n1", ""), "n_2": ("n2", "")}),
    "fresnel_dielectric": (r"R = \frac{1}{2} \left(\left(\frac{n_1 c_i - n_2 c_t}{n_1 c_i + n_2 c_t}\right)^2 + \left(\frac{n_1 c_t - n_2 c_i}{n_1 c_t + n_2 c_i}\right)^2\right)",
                           {"R": ("return", ""), "n_1": ("n1", ""), "n_2": ("n2", ""), "c_i": ("abs(cos_i)", ""), "c_t": ("sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))", "")},
                           "polarization == 'unpolarized' and n1 * sqrt(1 - cos_i**2) <= n2"),
    "prism_min_deviation_deg": (r"D = 2 \arcsin\left(n \sin\frac{A}{2}\right) - A", {"D": ("return", "deg"), "n": ("refractive_index(glass, wavelength_nm)", ""), "A": ("apex_deg", "deg")}),
    "grating_dispersion": (r"\beta = \arcsin(m G \lambda - \sin\alpha)",
                           {r"\beta": ("beta_deg", "deg"), "m": ("order", ""), "G": ("groove_density_per_mm", "1/mm"), r"\lambda": ("wavelength_nm", "nm"), r"\alpha": ("incidence_deg", "deg")}),
    "wave_grating_orders": (r"\theta_m = \arcsin\left(\sin\theta_i + \frac{m \lambda}{d}\right)",
                            {r"\theta_m": ("angle_deg", "deg"), r"\theta_i": ("arcsin(sin_in)", "rad"), "m": ("orders", ""), r"\lambda": ("wavelength_nm", "nm"), "d": ("pitch_um", "µm")}),
    "moire_magnification": (r"P = \frac{p_1 p_2}{\sqrt{p_1^2 + p_2^2 - 2 p_1 p_2 \cos\varphi}}",
                            {"P": ("moire_period_um", "µm"), "p_1": ("p_mask_um", "µm"), "p_2": ("p_wafer_um", "µm"), r"\varphi": ("twist_mrad", "mrad")}),
    "moire_talbot_gap": (r"Z = \frac{2 p^2}{\lambda}", {"Z": ("talbot_length_um", "µm"), "p": ("p_mask_um", "µm"), r"\lambda": ("wavelength_um", "µm")}),
    "speckle_reduction": (r"C = \frac{1}{\sqrt{N P}}", {"C": ("contrast_diversity", ""), "N": ("n_patterns", ""), "P": ("polarizations", "")}),
    "lf_disparity_to_depth": (r"Z = \frac{f B}{\left|s\right|}", {"Z": ("return", ""), "f": ("focal_px", ""), "B": ("baseline", ""), "s": ("slope", "")}, "abs(slope) >= min_slope"),
    "emva_photon_exposure": (r"\mu_p = \frac{E A t \lambda}{h c}",
                             {r"\mu_p": ("return", ""), "E": ("irradiance", "µW/cm^2"), "A": ("area_um2", "µm^2"), "t": ("t_exp_ms", "ms"), r"\lambda": ("wavelength_um", "µm"),
                              "h": ("6.6260755e-34", "J s"), "c": ("2.99792458e8", "m/s")}),
    "emva_snr_curve": (r"S = \frac{\eta \mu_p}{\sqrt{\sigma_d^2 + \frac{\sigma_q^2}{K^2} + \eta \mu_p}}",
                       {"S": ("return[0, 1]", ""), r"\eta": ("eta", ""), r"\mu_p": ("mu_p", ""), r"\sigma_d": ("sigma_d", ""), r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")}),
    "emva_total_snr": (r"S = \frac{\eta \mu_p}{\sqrt{\sigma_d^2 + D^2 + \frac{\sigma_q^2}{K^2} + \eta \mu_p + (P \eta \mu_p)^2}}",
                       {"S": ("return[0, 2]", ""), r"\eta": ("eta", ""), r"\mu_p": ("mu_p", ""), r"\sigma_d": ("sigma_d", ""), "D": ("dsnu_e", ""), "P": ("prnu", ""),
                        r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")}),
    "emva_exposure_for_snr": (r"\mu_p = \frac{S^2}{2 \eta} \left(1 + \sqrt{1 + \frac{4 \left(\sigma_d^2 + \frac{\sigma_q^2}{K^2}\right)}{S^2}}\right)",
                              {r"\mu_p": ("return", ""), "S": ("snr", ""), r"\eta": ("eta", ""), r"\sigma_d": ("sigma_d", ""), r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")}),
    "emva_sensitivity_threshold": (r"\mu_{min} = \frac{1}{\eta} \left(\sqrt{\sigma_d^2 + \frac{\sigma_q^2}{K^2} + \frac{1}{4}} + \frac{1}{2}\right)",
                                   {r"\mu_{min}": ("mu_p_min", ""), r"\eta": ("eta", ""), r"\sigma_d": ("sigma_d", ""), r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")}),
    "emva_dynamic_range": (r"D = 20 \log_{10}\frac{\mu_{sat}}{\mu_{min}}", {"D": ("dB", "dB"), r"\mu_{sat}": ("mu_p_sat", ""), r"\mu_{min}": ("mu_p_min", "")}),
    "tdi_snr": (r"S = \frac{N \eta \mu_p}{\sqrt{\sigma_d^2 + \frac{\sigma_q^2}{K^2} + N \eta \mu_p}}",
                {"S": ("snr", ""), "N": ("stages", ""), r"\eta": ("eta", ""), r"\mu_p": ("photons_per_stage", ""), r"\sigma_d": ("sigma_d", ""), r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")}, "architecture == 'charge'"),
    "tdi_sync_mtf": (r"M = \left|\frac{\sin(\pi \nu N s)}{\pi \nu N s}\right|", {"M": ("mtf_scan[-1]", ""), r"\nu": ("return['frequency'][-1]", ""), "N": ("stages", ""),
                                                                                "s": ("1 + sync_error - cos(radians(yaw_deg))", "")}, "1 + sync_error != cos(radians(yaw_deg))"),
    # --- 照明
    "relative_illumination": (r"E = (\cos\theta)^p", {"E": ("return[-1, 1]", ""), r"\theta": ("half_angle_deg", "deg"), "p": ("exponent", "")}),
    "irradiance_map": (r"E = \frac{I \left(\max(0, \cos\theta_e)\right)^m \max(0, \cos\theta_i)}{d^2}",
                       {"E": ("return[0, 0]", ""), "I": ("light['intensity']", ""), "m": ("light['cos_exponent']", ""), "d": ("norm(surface_point(size_mm, shape, height, z_mm) - light['emitters'][0])", ""),
                        r"\theta_e": ("angle_of(surface_point(size_mm, shape, height, z_mm) - light['emitters'][0], light['directions'][0])", "rad"),
                        r"\theta_i": ("angle_of(light['emitters'][0] - surface_point(size_mm, shape, height, z_mm), surface_normal(size_mm, shape, height, facing))", "rad")},
                       "len(light['emitters']) == 1"),
    "solid_angle_light": (r"\Omega = 2 \pi (1 - \cos\alpha)", {r"\Omega": ("solid_angle['solid_angle_sr']", "sr"), r"\alpha": ("half_angle_deg", "deg")}),
    "coaxial_illumination": (r"\eta = R (1 - R - A)", {r"\eta": ("round_trip", ""), "R": ("reflectance", ""), "A": ("absorptance", "")}),
    "illumination_uniformity": (r"U = \frac{E_{min}}{E_{max}}", {"U": ("uniformity", ""), "E_{min}": ("return['min']", ""), "E_{max}": ("return['max']", "")}),
    "render_lambertian": (r"I = \rho \left(\max(0, c) + a\right)", {"I": ("return", ""), r"\rho": ("albedo", ""), "c": ("dot(normals, light) / norm(light)", ""), "a": ("ambient", "")}),
    # --- 合否・統計・不確かさ
    "spc_xbar_r": (r"U = m + A_2 R", {"U": ("xbar_ucl", ""), "m": ("mean(subgroups)", ""), "A_2": ("return['a2']", ""), "R": ("mean(ptp(subgroups, axis=1))", "")}),
    "spc_cusum": (r"C_i = \max(0, C_{i-1} + x_i - T - k)", {"C_i": ("c_plus[1]", ""), "C_{i-1}": ("return['c_plus'][0]", ""), "x_i": ("signal[1]", ""), "T": ("target", ""), "k": ("k", "")}),
    "spc_ewma": (r"U = T + L \sigma \sqrt{\frac{\lambda}{2 - \lambda} \left(1 - (1 - \lambda)^{2 i}\right)}",
                 {"U": ("ucl[-1]", ""), "T": ("target", ""), "L": ("L", ""), r"\sigma": ("sigma or std(signal, ddof=1)", ""), r"\lambda": ("lam", ""), "i": ("len(signal)", "")}),
    "spc_mt_distance": (r"D = \sqrt{\frac{Q}{p}}", {"D": ("md", ""), "Q": ("((data[0] - average(data, 0)) / sqrt(var(data, 0, ddof=1))) @ inv(corrcoef(data, rowvar=False)) @ ((data[0] - average(data, 0)) / sqrt(var(data, 0, ddof=1)))", ""), "p": ("shape(data)[1]", "")},
                        "mean is None"),
    "spc_mt_sn_ratio": (r"\eta = -10 \log_{10} m", {r"\eta": ("sn_ratio_db", "dB"), "m": ("mean(1 / md**2)", "")}),
    "gum_standard_uncertainty": (r"u = \frac{a}{k}", {"u": ("u", ""), "a": ("table[halfwidth]", ""), "k": ("return['divisor']", "")}),
    "gum_expanded": (r"U = k u_c", {"U": ("expanded", ""), "k": ("return['coverage_factor']", ""), "u_c": ("return['u_combined']", "")}),
    "msa_gauge_rr": (r"n = 1.41 \frac{V}{G}", {"n": ("ndc", ""), "V": ("return['sigma'][3]", ""), "G": ("return['sigma'][2]", "")}),
    "trials_for_all_success": (r"n = \left\lceil\frac{\ln(1 - C)}{\ln p}\right\rceil", {"n": ("return", ""), "C": ("confidence", ""), "p": ("p_min", "")}),
    "rmse": (r"e = \sqrt{E}", {"e": ("return", ""), "E": ("mse(a, b)", "")}),
    # --- 寸法・形
    "fit_circle_geometric": (r"s = \sqrt{\frac{S}{n}}", {"s": ("rms", ""), "S": ("sum((hypot(points[:, 0] - return['cy'], points[:, 1] - return['cx']) - return['r'])**2)", ""), "n": ("len(points)", "")}),
    "distance_point_line": (r"h = \frac{\sqrt{c_x^2 + c_y^2 + c_z^2}}{\sqrt{d_x^2 + d_y^2 + d_z^2}}",
                            {"h": ("return", ""), **{"%s_%s" % (s, c): (v % i, "") for s, v in (("c", "cross(p - line_pt, d)[%d]"), ("d", "d[%d]")) for i, c in enumerate("xyz")}}),
    "angle_line_plane": (r"\varphi = \arcsin\frac{\left|s\right|}{a b}", {r"\varphi": ("return", "deg"), "s": ("dot(d, n)", ""), "a": ("norm(d)", ""), "b": ("norm(n)", "")}),
    "profile_params": (r"R_{sk} = \frac{m_3}{R_q^3}", {"R_{sk}": ("Rsk", ""), "m_3": ("mean((p - mean(p))**3)", ""), "R_q": ("return['Rq']", "")}),
    # --- 領域と輪郭の特徴量。area は画素の数、farthest は重心から縁の画素までの最大の距離
    "circularity": (r"C = \min\left(1, \frac{A}{\pi d^2}\right)", {"C": ("return", ""), "A": ("area(v)", "px^2"), "d": ("farthest(v)", "px")}, "", LARGEST),
    "compactness": (r"C = \max\left(1, \frac{P^2}{4 \pi A}\right)", {"C": ("return", ""), "P": ("perimeter(v)", "px"), "A": ("area(v)", "px^2")}, "", LARGEST),
    "convexity": (r"C = \frac{A}{A_c}", {"C": ("return", ""), "A": ("area(v)", "px^2"), "A_c": ("hull_area(v)", "px^2")}, "", LARGEST),
    "eccentricity": (r"S = \frac{\pi a^2}{A} - 1", {"S": ("return[2]", ""), "a": ("half_major(v)", "px"), "A": ("area(v)", "px^2")}, "", LARGEST),
    "roundness": (r"R = 1 - \frac{\sigma}{\mu}", {"R": ("return", ""), r"\sigma": ("std(edge_distances(v))", "px"), r"\mu": ("mean(edge_distances(v))", "px")}, "", LARGEST),
    "height_width_ratio": (r"r = \frac{h}{w}", {"r": ("return", ""), "h": ("height(v)", "px"), "w": ("width(v)", "px")}, "", LARGEST),
    "area_holes": (r"r = \frac{A_f - A}{A_f}", {"r": ("return", ""), "A_f": ("filled_area(v)", "px^2"), "A": ("area(v)", "px^2")}, "", LARGEST),
    "moments_region_2nd": (r"\eta = \frac{\mu_{20} + \mu_{02}}{A^2}",
                           {r"\eta": ("return", ""), r"\mu_{20}": ("central_moment(v, 2, 0)", "px^4"), r"\mu_{02}": ("central_moment(v, 0, 2)", "px^4"), "A": ("area(v)", "px^2")}, "", LARGEST),
    "blob_features": (r"C = \min\left(1, \frac{4 \pi A}{P^2}\right)", {"C": ("circularity", ""), "A": ("return['area']", ""), "P": ("return['perimeter']", "")}),
    # --- 撮像系の設計・光学(2 便目)
    "optical_budget": (r"m = \frac{f}{s - f}", {"m": ("magnification", ""), "f": ("focal_mm", "mm"), "s": ("working_distance_mm", "mm")}),
    "interface_budget": (r"F = \frac{G}{w h b}", {"F": ("max_fps", ""), "G": ("return['gbps'] * 1e9", ""), "w": ("sensor['width']", ""), "h": ("sensor['height']", ""), "b": ("sensor['bit_depth']", "")}, "line_scan == False"),
    "fresnel_reflectance": (r"R = \frac{1}{2} \left(\left(\frac{n_1 c_i - n_2 c_t}{n_1 c_i + n_2 c_t}\right)^2 + \left(\frac{n_1 c_t - n_2 c_i}{n_1 c_t + n_2 c_i}\right)^2\right)",
                            {"R": ("return", ""), "n_1": ("eta1", ""), "n_2": ("eta2", ""), "c_i": ("abs(cos_i)", ""), "c_t": ("sqrt(1 - (eta1 / eta2)**2 * (1 - cos_i**2))", "")}, "eta1 * sqrt(1 - cos_i**2) <= eta2"),
    "abcd_trace": (r"y_2 = A y_1 + B \theta_1", {"y_2": ("height_mm", "mm"), "A": ("matrix[0][0]", ""), "y_1": ("height_mm", "mm"), "B": ("matrix[0][1]", "mm"), r"\theta_1": ("angle_mrad", "mrad")}),
    "wavefront_stats": (r"S = e^{-(2 \pi \sigma)^2}", {"S": ("strehl", ""), r"\sigma": ("return['rms_waves']", "")}),
    "stokes_analyze": (r"p = \frac{\sqrt{s_1^2 + s_2^2 + s_3^2}}{s_0}", {"p": ("dop", ""), **{"s_%d" % i: ("stokes[%d]" % i, "") for i in range(4)}}),
    "speckle_statistics": (r"C = \frac{\sigma}{\mu}", {"C": ("contrast", ""), r"\sigma": ("return['std']", ""), r"\mu": ("return['mean']", "")}),
    "fabry_perot_response": (r"F = \frac{\pi \sqrt{r_1 r_2}}{1 - r_1 r_2}", {"F": ("finesse", ""), "r_1": ("return['r1']", ""), "r_2": ("return['r2']", "")}),
    "oct_design": (r"l = \frac{2 \ln 2}{\pi} \frac{\lambda^2}{n w}",
                   {"l": ("axial_resolution_um", "µm"), r"\lambda": ("center_nm", "nm"), "n": ("n_group", ""), "w": ("bandwidth_nm", "nm")}),
    "itof_noise_budget": (r"\sigma_d = \frac{c}{4 \pi f A} \sqrt{\frac{2 (B + r^2)}{K}}",
                          {r"\sigma_d": ("depth_sigma", "m"), "c": ("299792458.0", "m/s"), "f": ("frequency_hz", "Hz"), "A": ("return['amplitude']", ""), "B": ("return['offset']", ""),
                           "r": ("read_noise_e", ""), "K": ("n_phases", "")}),
    "photon_uncertainty": (r"u = \sqrt{\max(n, n_0)}", {"u": ("return", ""), "n": ("counts", ""), "n_0": ("zero_floor", "")}, "relative == False"),
    # --- 直線・平面・3-D の当てはめと、間の距離・角(2 便目)
    "fit_line3": (r"s = \sqrt{\frac{S}{n}}", {"s": ("rms", ""), "S": ("sum(cross(points - return['center'], return['direction'])**2)", ""), "n": ("len(points)", "")}),
    "fit_plane3": (r"s = \sqrt{\frac{S}{n}}", {"s": ("rms", ""), "S": ("sum(((points - return['center']) @ return['normal'])**2)", ""), "n": ("len(points)", "")}),
    "fit_sphere3": (r"s = \sqrt{\frac{S}{n}}", {"s": ("rms", ""), "S": ("sum((sqrt(sum((points - return['center'])**2, axis=1)) - return['r'])**2)", ""), "n": ("len(points)", "")}),
    "plane_flatness_error": (r"F = d_{max} - d_{min}", {"F": ("f", ""), "d_{max}": ("amax((kept(points, exclude_fraction) - return['center']) @ return['normal'])", ""),
                                                        "d_{min}": ("amin((kept(points, exclude_fraction) - return['center']) @ return['normal'])", "")}, "", EXCLUDED),
    "sphere_probing_error": (r"P_F = r_{max} - r_{min}", {"P_F": ("pf", ""), "r_{max}": ("amax(sqrt(sum((kept(points, exclude_fraction) - return['center'])**2, axis=1)))", ""),
                                                          "r_{min}": ("amin(sqrt(sum((kept(points, exclude_fraction) - return['center'])**2, axis=1)))", "")}, "", EXCLUDED),
    "distance_line_line": (r"h = \frac{\left|s\right|}{c}", {"h": ("return", ""), "s": ("dot(p2 - p1, cross(d1, d2))", ""), "c": ("norm(cross(d1, d2))", "")}, "not parallel(d1, d2)"),
    "angle_3points": (r"\varphi = \arccos\frac{s}{l_1 l_2}", {r"\varphi": ("return", "deg"), "s": ("dot(a - b, c - b)", ""), "l_1": ("norm(a - b)", ""), "l_2": ("norm(c - b)", "")}),
    "angle_between_lines": (r"\varphi = \arccos\frac{\left|s\right|}{l_1 l_2}", {r"\varphi": ("return", "deg"), "s": ("dot(d1, d2)", ""), "l_1": ("norm(d1)", ""), "l_2": ("norm(d2)", "")}),
    # --- 画質・色(2 便目)
    "mse": (r"E = \frac{S}{n}", {"E": ("return", ""), "S": ("sum((a - b)**2)", ""), "n": ("size(a)", "")}),
    "delta_e_76": (r"E = \sqrt{(L_1 - L_2)^2 + (a_1 - a_2)^2 + (b_1 - b_2)^2}",
                   {"E": ("return", ""), **{"%s_%d" % (c, k): ("lab%d[%d]" % (k, i), "") for i, c in enumerate("Lab") for k in (1, 2)}}),
}

#: op -> 2 つめからの式。1 つの op がいくつも答えを返す時に使う。書き方は :data:`OP_FORMULAS` の 1 行と同じ。
MORE_FORMULAS = {
    "optical_budget": [
        (r"p_o = \frac{p}{m}", {"p_o": ("pixel_object_um", "µm"), "p": ("pixel_um", "µm"), "m": ("return['magnification']", "")}),
        (r"d = 2.44 \lambda N (1 + m)", {"d": ("airy_diameter_um", "µm"), r"\lambda": ("wavelength_nm", "nm"), "N": ("return['f_number']", ""), "m": ("return['magnification']", "")}),
        (r"D = \frac{2 s (H - f) (s - f)}{(H + s - 2 f) (H - s)} + \frac{4 \lambda N^2 (1 + m)^2}{m^2}",
         {"D": ("dof_um", "µm"), "s": ("working_distance_mm", "mm"), "H": ("hyperfocal(focal_mm, return['f_number'], coc_um or pixel_um)", "mm"), "f": ("focal_mm", "mm"),
          r"\lambda": ("wavelength_nm", "nm"), "N": ("return['f_number']", ""), "m": ("return['magnification']", "")},
         "working_distance_mm < hyperfocal(focal_mm, f_number or 1 / (2 * na), coc_um or pixel_um)"),
        (r"D = \infty", {"D": ("dof_um", "µm")}, "working_distance_mm >= hyperfocal(focal_mm, f_number or 1 / (2 * na), coc_um or pixel_um)")],
    "abcd_trace": [(r"\theta_2 = C y_1 + D \theta_1", {r"\theta_2": ("angle_mrad", "mrad"), "C": ("matrix[1][0]", "1/mm"), "y_1": ("height_mm", "mm"), "D": ("matrix[1][1]", ""), r"\theta_1": ("angle_mrad", "mrad")})],
    "stokes_analyze": [(r"p_l = \frac{\sqrt{s_1^2 + s_2^2}}{s_0}", {"p_l": ("dolp", ""), **{"s_%d" % i: ("stokes[%d]" % i, "") for i in range(3)}})],
    "fabry_perot_response": [(r"\nu_F = \frac{c}{2 L}", {r"\nu_F": ("fsr_hz", "Hz"), "c": ("299792458.0", "m/s"), "L": ("length_m", "m")})],
    "itof_noise_budget": [(r"d_{max} = \frac{c}{2 f}", {"d_{max}": ("ambiguity_range", "m"), "c": ("299792458.0", "m/s"), "f": ("frequency_hz", "Hz")})],
    "sphere_probing_error": [(r"P_S = D - D_c", {"P_S": ("ps", ""), "D": ("return['diameter']", ""), "D_c": ("calibrated_diameter", "")}, "", EXCLUDED)],
    "thin_lens": [(r"m = \frac{f}{f - a}", {"m": ("magnification", ""), "f": ("focal_mm", "mm"), "a": ("object_mm", "mm")})],
    "depth_of_field": [
        (r"s_n = \frac{s (H - f)}{H + s - 2 f}", {"s_n": ("near_mm", "mm"), "s": ("subject_mm", "mm"), "H": ("return['hyperfocal_mm']", "mm"), "f": ("focal_mm", "mm")}),
        (r"s_f = \frac{s (H - f)}{H - s}", {"s_f": ("far_mm", "mm"), "s": ("subject_mm", "mm"), "H": ("return['hyperfocal_mm']", "mm"), "f": ("focal_mm", "mm")}, "subject_mm < hyperfocal(focal_mm, f_number, coc_mm * 1000)"),
        (r"s_f = \infty", {"s_f": ("far_mm", "mm")}, "subject_mm >= hyperfocal(focal_mm, f_number, coc_mm * 1000)")],
    "gaussian_beam": [
        (r"z_R = \frac{\pi n w_0^2}{\lambda}", {"z_R": ("rayleigh_mm", "mm"), "n": ("n_medium", ""), "w_0": ("waist_um", "µm"), r"\lambda": ("wavelength_um", "µm")}),
        (r"\theta = \frac{\lambda}{\pi n w_0}", {r"\theta": ("divergence_mrad", "mrad"), r"\lambda": ("wavelength_um", "µm"), "n": ("n_medium", ""), "w_0": ("waist_um", "µm")})],
    "fiber_numerical_aperture": [(r"\alpha = \arcsin(\min(1, A))", {r"\alpha": ("acceptance_half_angle_deg", "deg"), "A": ("return['na']", "")})],
    "grating_dispersion": [
        (r"P = \frac{\cos\beta}{\left|m\right| G f}", {"P": ("reciprocal_linear_dispersion_nm_per_mm", "nm/mm"), r"\beta": ("return['beta_deg']", "deg"), "m": ("order", ""),
                                                      "G": ("groove_density_per_mm", "1/mm"), "f": ("focal_length_mm", "mm")}),
        (r"R = \left|m\right| G W", {"R": ("resolving_power", ""), "m": ("order", ""), "G": ("groove_density_per_mm", "1/mm"), "W": ("illuminated_width_mm", "mm")})],
    "moire_magnification": [(r"M = \frac{p_1}{\left|p_2 - p_1\right|}", {"M": ("magnification_wafer", ""), "p_1": ("p_mask_um", "µm"), "p_2": ("p_wafer_um", "µm")})],
    "solid_angle_light": [(r"\Omega_p = \pi (\sin\alpha)^2", {r"\Omega_p": ("solid_angle['projected_solid_angle_sr']", "sr"), r"\alpha": ("half_angle_deg", "deg")}, "", FACING),
                          (r"\Omega_n = \pi (\sin\alpha)^2 \cos\tau", {r"\Omega_n": ("solid_angle['part_projected_solid_angle_sr']", "sr"), r"\alpha": ("half_angle_deg", "deg"),
                                                                        r"\tau": ("tilt_deg", "deg")}, "", ON_THE_PART)],
    "coaxial_illumination": [(r"g = \frac{(1 - R - A)^2 r}{R}", {"g": ("ghost_ratio", ""), "R": ("reflectance", ""), "A": ("absorptance", ""), "r": ("back_reflectance", "")})],
    "spc_capability": [
        (r"C_p = \frac{U - L}{6 \sigma}", {"C_p": ("cp", ""), "U": ("usl", ""), "L": ("lsl", ""), r"\sigma": ("return['std']", "")}, "", CAPABILITY_SIGMA),
        (r"P_{pk} = \min\left(\frac{U - \mu}{3 s}, \frac{\mu - L}{3 s}\right)",
         {"P_{pk}": ("ppk", ""), "U": ("usl", ""), "L": ("lsl", ""), r"\mu": ("mean(signal)", ""), "s": ("std(signal, ddof=1)", "")}),
        (r"P_p = \frac{U - L}{6 s}", {"P_p": ("pp", ""), "U": ("usl", ""), "L": ("lsl", ""), "s": ("std(signal, ddof=1)", "")})],
    "spc_xbar_r": [
        (r"L = m - A_2 R", {"L": ("xbar_lcl", ""), "m": ("mean(subgroups)", ""), "A_2": ("return['a2']", ""), "R": ("mean(ptp(subgroups, axis=1))", "")}),
        (r"U_R = D_4 R", {"U_R": ("r_ucl", ""), "D_4": ("return['d4']", ""), "R": ("mean(ptp(subgroups, axis=1))", "")})],
    "msa_gauge_rr": [(r"g = \frac{G}{T}", {"g": ("pct_grr", "%"), "G": ("return['sigma'][2]", ""), "T": ("return['sigma'][4]", "")})],
    "profile_params": [(r"R_{ku} = \frac{m_4}{R_q^4}", {"R_{ku}": ("Rku", ""), "m_4": ("mean((p - mean(p))**4)", ""), "R_q": ("return['Rq']", "")})],
    "eccentricity": [
        (r"A_n = \frac{a}{b}", {"A_n": ("return[0]", ""), "a": ("half_major(v)", "px"), "b": ("half_minor(v)", "px")}, "", LARGEST),
        (r"B = \frac{\pi a b}{A}", {"B": ("return[1]", ""), "a": ("half_major(v)", "px"), "b": ("half_minor(v)", "px"), "A": ("area(v)", "px^2")}, "", LARGEST)],
    "blob_features": [(r"D = 2 \sqrt{\frac{A}{\pi}}", {"D": ("equiv_diameter", ""), "A": ("return['area']", "")})],
    "fresnel_dielectric": [
        (r"R = \left(\frac{n_1 c_i - n_2 c_t}{n_1 c_i + n_2 c_t}\right)^2", {"R": ("return", ""), "n_1": ("n1", ""), "n_2": ("n2", ""), "c_i": ("abs(cos_i)", ""), "c_t": ("sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))", "")},
         "polarization == 's' and n1 * sqrt(1 - cos_i**2) <= n2"),
        (r"R = \left(\frac{n_1 c_t - n_2 c_i}{n_1 c_t + n_2 c_i}\right)^2", {"R": ("return", ""), "n_1": ("n1", ""), "n_2": ("n2", ""), "c_i": ("abs(cos_i)", ""), "c_t": ("sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))", "")},
         "polarization == 'p' and n1 * sqrt(1 - cos_i**2) <= n2"),
        (r"R = 1", {"R": ("return", "")}, "n1 * sqrt(1 - cos_i**2) > n2")],
    "fresnel_reflectance": [(r"R = 1", {"R": ("return", "")}, "eta1 * sqrt(1 - cos_i**2) > eta2")],
    "scherrer_size": [
        (r"L = \frac{K \lambda}{(\beta - \beta_0) \cos\theta}",
         {"L": ("return", "Å"), "K": ("K", ""), r"\lambda": ("wavelength", "Å"), r"\beta": ("fwhm", "deg"), r"\beta_0": ("instrumental_fwhm", "deg"), r"\theta": ("two_theta / 2", "deg")},
         "combine == 'lorentz'")],
    "psnr": [(r"P = \infty", {"P": ("return", "dB")}, "mse(a, b) == 0")],
    "lf_disparity_to_depth": [(r"Z = Z_0", {"Z": ("return", ""), "Z_0": ("far_depth", "")}, "abs(slope) < min_slope")],
    "tdi_snr": [
        (r"S = \frac{N \eta \mu_p}{\sqrt{N \left(\sigma_d^2 + \frac{\sigma_q^2}{K^2}\right) + N \eta \mu_p}}",
         {"S": ("snr", ""), "N": ("stages", ""), r"\eta": ("eta", ""), r"\mu_p": ("photons_per_stage", ""), r"\sigma_d": ("sigma_d", ""), r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")},
         "architecture == 'digital'")],
    "tdi_sync_mtf": [(r"M = 1", {"M": ("mtf_scan[-1]", "")}, "1 + sync_error == cos(radians(yaw_deg))")],
    "irradiance_map": [
        (r"E = I S", {"E": ("return[0, 0]", ""), "I": ("light['intensity']", ""),
                      "S": ("sum_over_emitters(light, surface_point(size_mm, shape, height, z_mm), surface_normal(size_mm, shape, height, facing))", "")}, "len(light['emitters']) > 1")],
    "spc_mt_distance": [(r"D = \sqrt{\frac{Q}{p}}", {"D": ("md", ""), "Q": ("((data[0] - mean) / std) @ inv_corr @ ((data[0] - mean) / std)", ""), "p": ("len(mean)", "")}, "mean is not None")],
    "gum_expanded": [
        (r"u_c = \sqrt{S}", {"u_c": ("u_combined", ""), "S": ("sum((table[sensitivity] * table[u])**2)", "")}, "correlation is None"),
        (r"u_c = \sqrt{S}", {"u_c": ("u_combined", ""), "S": ("(table[sensitivity] * table[u]) @ correlation @ (table[sensitivity] * table[u])", "")}, "correlation is not None")],
    "interface_budget": [
        (r"F = \frac{G}{w b}", {"F": ("max_fps", ""), "G": ("return['gbps'] * 1e9", ""), "w": ("sensor['width']", ""), "b": ("sensor['bit_depth']", "")}, "line_scan == True")],
    "photon_uncertainty": [(r"u = \frac{1}{\sqrt{\max(n, n_0)}}", {"u": ("return", ""), "n": ("counts", ""), "n_0": ("zero_floor", "")}, "relative == True")],
    "distance_line_line": [
        (r"h = \frac{a}{l}", {"h": ("return", ""), "a": ("norm(cross(p2 - p1, d1))", ""), "l": ("norm(d1)", "")}, "parallel(d1, d2)")],
}

#: 教科書の形だけに出る記号。op の値ではなく、その形が指す物。
TEXTBOOK_SYMBOLS = {"circularity": {"P": ("perimeter(v)", "px")}, "spc_cusum": {r"\sigma": ("std(signal, ddof=1)", "")}}

#: op -> 教科書でよく見る形(LaTeX)。op の計算がそれと違う物だけ。ヘルプでは op の式の下に「教科書の形」として並べる。
TEXTBOOK = {
    "scherrer_size": r"L = \frac{K \lambda}{\beta \cos\theta}",
    "render_lambertian": r"I = \rho \max(0, c)",
    "spc_cusum": r"C_i = \max(0, C_{i-1} + x_i - T - k \sigma)",
    "spc_mt_distance": r"D = \sqrt{Q}",
    "msa_gauge_rr": r"n = \left\lfloor\sqrt{2} \frac{V}{G}\right\rfloor",
    "fit_circle_geometric": r"s = \sqrt{\frac{S}{n - 3}}",
    "fit_plane3": r"s = \sqrt{\frac{S}{n - 3}}",
    "fit_line3": r"s = \sqrt{\frac{S}{2 n - 4}}",
    "fit_sphere3": r"s = \sqrt{\frac{S}{n - 4}}",
    "circularity": r"C = \frac{4 \pi A}{P^2}",
    "blob_features": r"C = \frac{4 \pi A}{P^2}",
}


def op_formula(op, arguments=None):
    """op の説明の数式を LaTeX で返す(記号がどの引数かの表と、要る package も)。

    Parameters
    ----------
    op : str
        op の名前。式を持つ op はまだ一部だけ(:data:`OP_FORMULAS`)。
    arguments : dict or None
        op に渡した引数。引数で計算が変わる op では、その引数で成り立つ式だけを返す(省いた引数は op の既定値と見なす)。
        ``None`` なら全部の枝を、既定の枝を先にして返す。渡した引数だけでは決まらない枝も残す。

    Returns
    -------
    dict
        ``latex``(式。条件や断りがあれば、すぐ下の行に書く。窓・LaTeX・報告書のどこへ渡しても付いて行く)、``formula``(式だけ)、
        ``when``(成り立つ条件。いつでも成り立つなら空の字)、``note``(断り。無ければ空の字)、
        ``symbols``(記号 -> ``{"is", "unit", "plain", "means"}``: 引数か返り値の名前、その単位、字だけの記号、``is`` に出てくる言葉の説明)、
        ``packages``(要る package)、``textbook``(op の計算が教科書の式と違う時だけ、教科書の形。同じなら空の字)、``textbook_symbols``(その形だけに出る記号)、
        ``more``(同じ op のほかの答えの式と、ほかの引数での式。``latex`` から ``packages`` までの表の並び。無ければ空)。

    Examples
    --------
    >>> import formula
    >>> formula.op_formula("beer_lambert_transmittance")["latex"]
    'T = e^{- \\\\sigma L}'
    >>> formula.op_formula("photon_uncertainty", {"relative": True})["formula"]
    'u = \\\\frac{1}{\\\\sqrt{\\\\max ( n, n_{0} )}}'
    """
    import formula_tree
    if op not in OP_FORMULAS:
        raise formula_tree.FormulaError("there is no formula for %r%s; there is one for %s" % (op, formula_tree.close_names(str(op), list(OP_FORMULAS), ""), ", ".join(OP_FORMULAS)))
    rows = [OP_FORMULAS[op], *MORE_FORMULAS.get(op, ())]
    if arguments is not None:
        given = _all_arguments(op, arguments)
        rows = [row for row in rows if len(row) < 3 or _holds(row[2], given)] or rows

    def table(symbols):
        return {formula_tree.latex(formula_tree.parse(k)): {"is": v, "unit": unit, "plain": plain_symbol(k), "means": "; ".join("%s: %s" % (w, WORDS[w][0]) for w in _words_in(v))}
                for k, (v, unit) in symbols.items()}

    def one(source, symbols, when="", note=""):
        tree = formula_tree.parse(source)
        shown = formula_tree.parse(_with_lines(source, (["only when " + when] if when else []) + ([note] if note else [])))
        return {"latex": formula_tree.latex(shown), "formula": formula_tree.latex(tree), "when": when, "note": note, "symbols": table(symbols), "packages": formula_tree.packages(shown)}
    return {**one(*rows[0]), "textbook": formula_tree.latex(formula_tree.parse(TEXTBOOK[op])) if op in TEXTBOOK else "", "textbook_symbols": table(TEXTBOOK_SYMBOLS.get(op, {})),
            "more": [one(*row) for row in rows[1:]]}


def _words_in(what):
    """The words of :data:`WORDS` that a "what it is" uses, in their order."""
    return [w for w in dict.fromkeys(re.findall(r"([A-Za-z_]\w*)\(", what)) if w in WORDS]


def _with_lines(source, lines, width=64):
    """The formula with lines of plain text below it, as one formula. :func:`formula_tree._split_lines` takes them apart again."""
    import textwrap
    if not lines:
        return source
    text = [r"\text{%s}" % re.sub(r"([_%&#$])", r"\\\1", part).replace("^", r"\textasciicircum{}") for line in lines for part in textwrap.wrap(line, width)]
    return r"\begin{gathered} %s \end{gathered}" % r" \\ ".join([source, *text])


def _all_arguments(op, arguments):
    """The arguments with the defaults of the operation for those that were left out."""
    import inspect

    import numpy as np

    import formula_tree
    import fullseye
    if not isinstance(arguments, dict):
        raise formula_tree.FormulaError("the arguments are a dict: {\"polarization\": \"s\"}, not %s" % type(arguments).__name__)
    call = getattr(fullseye.ledger, op, None)
    known = {k: p.default for k, p in inspect.signature(call).parameters.items()} if call is not None else dict.fromkeys(("v", "a", "b"), inspect.Parameter.empty)
    strange = [k for k in arguments if k not in known]
    if strange:
        raise formula_tree.FormulaError("%s has no argument %r%s; it has %s" % (op, strange[0], formula_tree.close_names(str(strange[0]), list(known), ""), ", ".join(known)))
    given = {k: v for k, v in known.items() if v is not inspect.Parameter.empty}
    given.update(arguments)
    return {k: np.asarray(v) if isinstance(v, (list, tuple)) else v.lower() if isinstance(v, str) else v for k, v in given.items()}      # op は "S" も読む


def _holds(when, given):
    """Whether the condition holds for these arguments (for an array: for one of its values); True when they do not decide it."""
    import numpy as np

    def hyperfocal(focal_mm, f_number, coc_um):
        return focal_mm ** 2 / (f_number * coc_um * 0.001) + focal_mm

    def parallel(a, b):
        return np.linalg.norm(np.cross(a, b)) < 1e-9 * np.linalg.norm(a) * np.linalg.norm(b)

    def mse(a, b):
        return np.mean((np.asarray(a, dtype=float) - np.asarray(b, dtype=float)) ** 2)
    if not when:
        return True
    names = {"abs": np.abs, "sqrt": np.sqrt, "cos": np.cos, "radians": np.radians, "len": len, "hyperfocal": hyperfocal, "parallel": parallel, "mse": mse}
    parts = when.split(" and ")                                        # 配列の引数でも、条件ごとに見られる
    held = True
    for part in parts:
        try:
            held = held & np.asarray(eval(part, {"__builtins__": {}, **names}, given), dtype=bool)  # noqa: S307 - 字はこの表の物だけ。渡された引数は値として使うだけ
        except Exception:                                             # noqa: BLE001 - 要る引数が渡されていない、または読めない: この条件では決められない
            continue
    return bool(np.any(held))


def plain_symbol(source):
    """A symbol as plain characters: ``\\theta_t`` is ``θ_t``, ``C_{pk}`` is ``C_pk``."""
    import formula_tree

    def text(n):
        if n.kind == "script":
            return text(n.kids[0]) + "".join(mark + text(k) for mark, k in zip("_^", n.kids[1:]) if k is not None)
        return n.text if n.kind in ("sym", "num", "text", "name") else "".join(text(k) for k in n.kids if k is not None)
    return text(formula_tree.parse(source))


_IN_PAGE = re.compile(r'<code class="formula">(.*?)</code>', re.S)


def typeset_page(page, color="#c7ccd6", how="svg"):
    """A help page with its formulas typeset. The archive holds them as LaTeX, so a page is typeset when it is opened."""
    import html
    if 'class="formula"' not in page:
        return page
    return _IN_PAGE.sub(lambda m: formula_html(html.unescape(m[1]), how, color, None) or m[0], page)


def formula_html(source, how="svg", color="#c7ccd6", background=None):
    """A formula for a help page, or ``None`` when it cannot be drawn the same everywhere: a formula that is not read, or letters that are not among the
    glyphs of Fullseye (Japanese letters come from a font of the machine, whose outlines may not be passed on).

    how: ``"latex"`` a ``<code>`` element that :func:`typeset_page` typesets later, ``"svg"`` an ``<img>`` with the outlines, which QTextBrowser and browsers show; ``"mathml"`` a ``<math>`` element, which only browsers show."""
    import html
    import urllib.parse

    import formula_set
    import formula_tree
    try:
        tree = formula_tree.parse(source)
        if any(ord(c) > 0x2E7F for n in tree.walk() if isinstance(n.text, str) for c in n.text):
            return None
        if how == "latex":
            return '<code class="formula">%s</code>' % html.escape(" ".join(source.split()))
        if how == "mathml":
            return formula_tree.mathml(tree)
        box = formula_set.typeset(tree, 22)
        if any(m[0] == "glyph" and m[3] is not formula_set.math_glyphs() for m in box.marks):
            return None
        picture = formula_set.svg(box, 8, color, background, formula_tree.latex(tree))
    except formula_tree.FormulaError:
        return None
    return '<img alt="%s" src="data:image/svg+xml,%s">' % (html.escape(formula_tree.latex(tree), quote=True), urllib.parse.quote(picture, safe=" =:/,;()"))
