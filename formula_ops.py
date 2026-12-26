# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Formulas of operations as LaTeX, for the help pages, the formula window and reports.

op の説明に出す数式の表。1 行 = 式と、式の記号が op のどの引数・返り値か。試験は op の実際の返り値と式の計算を比べるので、
**式と実装がずれるとここで落ちる**。足し方: 行を 1 つ足し、``tests/test_formula_help_2026_12_27.py`` の ``CASES`` に入力の例を 1 つ足す。
"""
from __future__ import annotations

#: op -> (LaTeX, {記号: 引数か返り値の名前})。最初の記号が答え。
OP_FORMULAS = {
    "snell_angle": (r"\theta_t = \arcsin\frac{n_1 \sin\theta_i}{n_2}", {r"\theta_t": "return", r"\theta_i": "theta_i_deg", "n_1": "eta1", "n_2": "eta2"}),
    "distance_point_plane": (r"d = \frac{\left|n_x (p_x - q_x) + n_y (p_y - q_y) + n_z (p_z - q_z)\right|}{\sqrt{n_x^2 + n_y^2 + n_z^2}}",
                             {"d": "return", "p_x, p_y, p_z": "p", "q_x, q_y, q_z": "plane_pt", "n_x, n_y, n_z": "n"}),
    "beer_lambert_transmittance": (r"T = e^{-\sigma L}", {"T": "return", r"\sigma": "sigma_per_mm", "L": "path_mm"}),
    "airy_radius_um": (r"r = 1.22 \lambda N", {"r": "return", r"\lambda": "wavelength_nm", "N": "f_number"}),
    "thin_lens": (r"\frac{1}{f} = \frac{1}{a} + \frac{1}{b}", {"f": "focal_mm", "a": "object_mm", "b": "image_mm"}),
    "depth_of_field": (r"H = \frac{f^2}{N c} + f", {"H": "hyperfocal_mm", "f": "focal_mm", "N": "f_number", "c": "coc_mm"}),
    "triangulation_speckle_limit": (r"\delta z = \frac{C \lambda}{2 \pi \sin u \sin\theta}",
                                    {r"\delta z": "return", "C": "contrast", r"\lambda": "wavelength_um", r"\sin u": "sin_u_obs", r"\sin\theta": "sin_theta"}),
    "scherrer_size": (r"L = \frac{K \lambda}{\beta \cos\theta}", {"L": "return", "K": "K", r"\lambda": "wavelength", r"\beta": "fwhm", r"2\theta": "two_theta"}),
    "psnr": (r"\mathrm{PSNR} = 10 \log_{10}\frac{R^2}{\mathrm{MSE}}", {r"\mathrm{PSNR}": "return", "R": "data_range", r"\mathrm{MSE}": "mse(a, b)"}),
    "spc_capability": (r"C_{pk} = \min\left(\frac{U - \mu}{3\sigma}, \frac{\mu - L}{3\sigma}\right)",
                       {"C_{pk}": "cpk", "U": "usl", "L": "lsl", r"\mu": "mean(signal)", r"\sigma": "sigma"}),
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
        ``latex``、``symbols``(記号 -> 引数か返り値の名前)、``packages``(要る package)。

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
    return {"latex": formula_tree.latex(tree), "symbols": dict(symbols), "packages": formula_tree.packages(tree)}


def formula_html(source, how="svg", color="#c7ccd6", background="#12141b"):
    """A formula for a help page, or ``None`` when it cannot be drawn the same everywhere: a formula that is not read, or letters that are not among the
    glyphs of Fullseye (Japanese letters come from a font of the machine, whose outlines may not be passed on).

    how: ``"svg"`` an ``<img>`` with the outlines, which QTextBrowser and browsers show; ``"mathml"`` a ``<math>`` element, which only browsers show."""
    import html
    import urllib.parse

    import formula_set
    import formula_tree
    try:
        tree = formula_tree.parse(source)
        if any(ord(c) > 0x2E7F for n in tree.walk() if isinstance(n.text, str) for c in n.text):
            return None
        if how == "mathml":
            return formula_tree.mathml(tree)
        box = formula_set.typeset(tree, 22)
        if any(m[0] == "glyph" and m[3] is not formula_set.math_glyphs() for m in box.marks):
            return None
        picture = formula_set.svg(box, 8, color, background, formula_tree.latex(tree))
    except formula_tree.FormulaError:
        return None
    return '<p><img alt="%s" src="data:image/svg+xml,%s"></p>' % (html.escape(formula_tree.latex(tree), quote=True), urllib.parse.quote(picture, safe=" =:/,;()"))
