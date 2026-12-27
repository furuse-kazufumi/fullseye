# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Formulas of operations as LaTeX, for the help pages, the formula window and reports.

op の説明に出す数式の表。1 行 = 式と、式の記号が op のどの引数・返り値か。試験は op の実際の返り値と式の計算を比べるので、
**式と実装がずれるとここで落ちる**。足し方: 行を 1 つ足し、``tests/test_formula_help_2026_12_27.py`` の ``CASES`` に入力の例を 1 つ足す。
"""
from __future__ import annotations

import re

#: op -> (LaTeX, {記号: (何か, 単位)})。最初の記号が答え: ``return`` か、返り値の表の鍵。ほかは op の引数、または引数から作る式(``two_theta / 2``)。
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
                       r"\theta": ("two_theta / 2", "deg")}),
    "psnr": (r"P = 10 \log_{10}\frac{R^2}{E}", {"P": ("return", "dB"), "R": ("data_range", ""), "E": ("mse(a, b)", "")}),
    "spc_capability": (r"C_{pk} = \min\left(\frac{U - \mu}{3\sigma}, \frac{\mu - L}{3\sigma}\right)",
                       {"C_{pk}": ("cpk", ""), "U": ("usl", ""), "L": ("lsl", ""), r"\mu": ("mean(signal)", ""), r"\sigma": ("sigma", "")}),
    # --- 光学・撮像素子
    "gaussian_beam": (r"w = w_0 \sqrt{1 + \left(\frac{\lambda z}{\pi n w_0^2}\right)^2}",
                      {"w": ("radius_um", "µm"), "w_0": ("waist_um", "µm"), r"\lambda": ("wavelength_um", "µm"), "z": ("distance_mm", "mm"), "n": ("n_medium", "")}),
    "defocus_from_shift": (r"W = \frac{\delta}{8 \lambda N^2}", {"W": ("return", ""), r"\delta": ("shift_um", "µm"), r"\lambda": ("wavelength_um", "µm"), "N": ("f_number", "")}),
    "mtf_diffraction": (r"M = \frac{2}{\pi} \left(\arccos(\lambda N \nu) - \lambda N \nu \sqrt{1 - (\lambda N \nu)^2}\right)",
                        {"M": ("return[1, 1]", ""), r"\lambda": ("wavelength_um", "µm"), "N": ("f_number", ""), r"\nu": ("return[1, 0]", "1/mm")}),
    "mtf_tangential_sagittal": (r"\nu_N = \frac{1}{2 p}", {r"\nu_N": ("nyquist_cpmm", "1/mm"), "p": ("pixel_pitch_um", "µm")}),
    "pixel_shift_resolution_budget": (r"Q = \frac{\lambda N}{p}", {"Q": ("Q", ""), r"\lambda": ("wavelength_um", "µm"), "N": ("f_number", ""), "p": ("pitch_um", "µm")}),
    "fiber_numerical_aperture": (r"A = \sqrt{n_1^2 - n_2^2}", {"A": ("na", ""), "n_1": ("n_core", ""), "n_2": ("n_clad", "")}),
    "fiber_v_number": (r"V = \frac{2 \pi a A}{\lambda}", {"V": ("v", ""), "a": ("core_radius_um", "µm"), "A": ("na", ""), r"\lambda": ("wavelength_nm", "nm")}),
    "brewster_angle_deg": (r"\theta_B = \arctan\frac{n_2}{n_1}", {r"\theta_B": ("return", "deg"), "n_1": ("n1", ""), "n_2": ("n2", "")}),
    "critical_angle_deg": (r"\theta_c = \arcsin\frac{n_2}{n_1}", {r"\theta_c": ("return", "deg"), "n_1": ("n1", ""), "n_2": ("n2", "")}),
    "fresnel_dielectric": (r"R = \frac{1}{2} \left(\left(\frac{n_1 c_i - n_2 c_t}{n_1 c_i + n_2 c_t}\right)^2 + \left(\frac{n_1 c_t - n_2 c_i}{n_1 c_t + n_2 c_i}\right)^2\right)",
                           {"R": ("return", ""), "n_1": ("n1", ""), "n_2": ("n2", ""), "c_i": ("cos_i", ""), "c_t": ("sqrt(1 - (n1 / n2)**2 * (1 - cos_i**2))", "")}),
    "prism_min_deviation_deg": (r"D = 2 \arcsin\left(n \sin\frac{A}{2}\right) - A", {"D": ("return", "deg"), "n": ("glass", ""), "A": ("apex_deg", "deg")}),
    "grating_dispersion": (r"\beta = \arcsin(m G \lambda - \sin\alpha)",
                           {r"\beta": ("beta_deg", "deg"), "m": ("order", ""), "G": ("groove_density_per_mm", "1/mm"), r"\lambda": ("wavelength_nm", "nm"), r"\alpha": ("incidence_deg", "deg")}),
    "wave_grating_orders": (r"\theta_m = \arcsin\left(\sin\theta_i + \frac{m \lambda}{d}\right)",
                            {r"\theta_m": ("angle_deg", "deg"), r"\theta_i": ("arcsin(sin_in)", "rad"), "m": ("orders", ""), r"\lambda": ("wavelength_nm", "nm"), "d": ("pitch_um", "µm")}),
    "moire_magnification": (r"P = \frac{p_1 p_2}{\sqrt{p_1^2 + p_2^2 - 2 p_1 p_2 \cos\varphi}}",
                            {"P": ("moire_period_um", "µm"), "p_1": ("p_mask_um", "µm"), "p_2": ("p_wafer_um", "µm"), r"\varphi": ("twist_mrad", "mrad")}),
    "moire_talbot_gap": (r"Z = \frac{2 p^2}{\lambda}", {"Z": ("talbot_length_um", "µm"), "p": ("p_mask_um", "µm"), r"\lambda": ("wavelength_um", "µm")}),
    "speckle_reduction": (r"C = \frac{1}{\sqrt{N P}}", {"C": ("contrast_diversity", ""), "N": ("n_patterns", ""), "P": ("polarizations", "")}),
    "lf_disparity_to_depth": (r"Z = \frac{f B}{\left|s\right|}", {"Z": ("return", ""), "f": ("focal_px", ""), "B": ("baseline", ""), "s": ("slope", "")}),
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
                {"S": ("snr", ""), "N": ("stages", ""), r"\eta": ("eta", ""), r"\mu_p": ("photons_per_stage", ""), r"\sigma_d": ("sigma_d", ""), r"\sigma_q": ("sqrt(sigma_q2)", ""), "K": ("K", "")}),
    "tdi_sync_mtf": (r"M = \left|\frac{\sin(\pi \nu N s)}{\pi \nu N s}\right|", {"M": ("mtf_scan", ""), r"\nu": ("frequency_cyc_px", ""), "N": ("stages", ""), "s": ("sync_error", "")}),
    # --- 照明
    "relative_illumination": (r"E = (\cos\theta)^p", {"E": ("return[-1, 1]", ""), r"\theta": ("half_angle_deg", "deg"), "p": ("exponent", "")}),
    "irradiance_map": (r"E_1 = \frac{I (\cos\theta_e)^m \cos\theta_i}{d^2}",
                       {"E_1": ("return[0, 0]", ""), "I": ("light['intensity']", ""), "m": ("light['cos_exponent']", ""), "d": ("norm(light['emitters'][0])", ""),
                        r"\theta_e": ("arccos(-dot(light['emitters'][0], light['directions'][0]) / norm(light['emitters'][0]))", "rad"),
                        r"\theta_i": ("arccos(light['emitters'][0][2] / norm(light['emitters'][0]))", "rad")}),
    "solid_angle_light": (r"\Omega = 2 \pi (1 - \cos\alpha)", {r"\Omega": ("solid_angle['solid_angle_sr']", "sr"), r"\alpha": ("half_angle_deg", "deg")}),
    "coaxial_illumination": (r"\eta = R (1 - R - A)", {r"\eta": ("round_trip", ""), "R": ("reflectance", ""), "A": ("absorptance", "")}),
    "illumination_uniformity": (r"U = \frac{E_{min}}{E_{max}}", {"U": ("uniformity", ""), "E_{min}": ("return['min']", ""), "E_{max}": ("return['max']", "")}),
    "render_lambertian": (r"I = \rho \left(\max(0, c) + a\right)", {"I": ("return", ""), r"\rho": ("albedo", ""), "c": ("dot(normals, light) / norm(light)", ""), "a": ("ambient", "")}),
    # --- 合否・統計・不確かさ
    "spc_xbar_r": (r"U = m + A_2 R", {"U": ("xbar_ucl", ""), "m": ("mean(subgroups)", ""), "A_2": ("return['a2']", ""), "R": ("mean(ptp(subgroups, axis=1))", "")}),
    "spc_cusum": (r"C_i = \max(0, C_{i-1} + x_i - T - k)", {"C_i": ("c_plus[1]", ""), "C_{i-1}": ("return['c_plus'][0]", ""), "x_i": ("signal[1]", ""), "T": ("target", ""), "k": ("k", "")}),
    "spc_ewma": (r"U = T + L \sigma \sqrt{\frac{\lambda}{2 - \lambda} \left(1 - (1 - \lambda)^{2 i}\right)}",
                 {"U": ("ucl[-1]", ""), "T": ("target", ""), "L": ("L", ""), r"\sigma": ("sigma", ""), r"\lambda": ("lam", ""), "i": ("len(signal)", "")}),
    "spc_mt_distance": (r"D = \sqrt{\frac{Q}{p}}", {"D": ("md", ""), "Q": ("((data[0] - mean) / std) @ inv_corr @ ((data[0] - mean) / std)", ""), "p": ("len(mean)", "")}),
    "spc_mt_sn_ratio": (r"\eta = -10 \log_{10} m", {r"\eta": ("sn_ratio_db", "dB"), "m": ("mean(1 / md**2)", "")}),
    "gum_standard_uncertainty": (r"u = \frac{a}{k}", {"u": ("u", ""), "a": ("table['halfwidth']", ""), "k": ("return['divisor']", "")}),
    "gum_expanded": (r"U = k u_c", {"U": ("expanded", ""), "k": ("return['coverage_factor']", ""), "u_c": ("sqrt(sum((table['sensitivity'] * table['u'])**2))", "")}),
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
    "circularity": (r"C = \min\left(1, \frac{A}{\pi d^2}\right)", {"C": ("return", ""), "A": ("area(v)", "px^2"), "d": ("farthest(v)", "px")}),
    "compactness": (r"C = \max\left(1, \frac{P^2}{4 \pi A}\right)", {"C": ("return", ""), "P": ("perimeter(v)", "px"), "A": ("area(v)", "px^2")}),
    "convexity": (r"C = \frac{A}{A_c}", {"C": ("return", ""), "A": ("area(v)", "px^2"), "A_c": ("hull_area(v)", "px^2")}),
    "eccentricity": (r"S = \frac{\pi a^2}{A} - 1", {"S": ("return[2]", ""), "a": ("half_major(v)", "px"), "A": ("area(v)", "px^2")}),
    "roundness": (r"R = 1 - \frac{\sigma}{\mu}", {"R": ("return", ""), r"\sigma": ("std(edge_distances(v))", "px"), r"\mu": ("mean(edge_distances(v))", "px")}),
    "height_width_ratio": (r"r = \frac{h}{w}", {"r": ("return", ""), "h": ("height(v)", "px"), "w": ("width(v)", "px")}),
    "area_holes": (r"r = \frac{A_f - A}{A_f}", {"r": ("return", ""), "A_f": ("filled_area(v)", "px^2"), "A": ("area(v)", "px^2")}),
    "moments_region_2nd": (r"\eta = \frac{\mu_{20} + \mu_{02}}{A^2}",
                           {r"\eta": ("return", ""), r"\mu_{20}": ("central_moment(v, 2, 0)", "px^4"), r"\mu_{02}": ("central_moment(v, 0, 2)", "px^4"), "A": ("area(v)", "px^2")}),
    "blob_features": (r"C = \min\left(1, \frac{4 \pi A}{P^2}\right)", {"C": ("circularity", ""), "A": ("return['area']", ""), "P": ("return['perimeter']", "")}),
}

#: op -> 教科書でよく見る形(LaTeX)。op の計算がそれと違う物だけ。ヘルプでは op の式の下に「教科書の形」として並べる。
TEXTBOOK = {
    "scherrer_size": r"L = \frac{K \lambda}{\beta \cos\theta}",
    "render_lambertian": r"I = \rho \max(0, c)",
    "spc_cusum": r"C_i = \max(0, C_{i-1} + x_i - T - k \sigma)",
    "spc_mt_distance": r"D = \sqrt{Q}",
    "msa_gauge_rr": r"n = \left\lfloor\sqrt{2} \frac{V}{G}\right\rfloor",
    "fit_circle_geometric": r"s = \sqrt{\frac{S}{n - 3}}",
    "circularity": r"C = \frac{4 \pi A}{P^2}",
    "blob_features": r"C = \frac{4 \pi A}{P^2}",
}


def op_formula(op):
    """op の説明の数式を LaTeX で返す(記号がどの引数かの表と、要る package も)。

    Parameters
    ----------
    op : str
        op の名前。式を持つ op はまだ一部だけ(:data:`OP_FORMULAS`)。

    Returns
    -------
    dict
        ``latex``、``symbols``(記号 -> ``{"is", "unit", "plain"}``: 引数か返り値の名前、その単位、字だけの記号)、``packages``(要る package)、``textbook``(op の計算が教科書の式と違う時だけ、教科書の形。同じなら空の字)。

    Examples
    --------
    >>> import formula
    >>> formula.op_formula("beer_lambert_transmittance")["latex"]
    'T = e^{- \\\\sigma L}'
    """
    import formula_tree
    if op not in OP_FORMULAS:
        raise formula_tree.FormulaError("there is no formula for %r%s; there is one for %s" % (op, formula_tree.close_names(str(op), list(OP_FORMULAS), ""), ", ".join(OP_FORMULAS)))
    source, symbols = OP_FORMULAS[op]
    tree = formula_tree.parse(source)
    return {"latex": formula_tree.latex(tree), "symbols": {formula_tree.latex(formula_tree.parse(k)): {"is": v, "unit": unit, "plain": plain_symbol(k)}
                                                             for k, (v, unit) in symbols.items()}, "packages": formula_tree.packages(tree),
            "textbook": formula_tree.latex(formula_tree.parse(TEXTBOOK[op])) if op in TEXTBOOK else ""}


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
