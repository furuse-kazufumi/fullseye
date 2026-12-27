# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Formulas of operations as LaTeX, for the help pages, the formula window and reports.

op の説明に出す数式の表。1 行 = 式と、式の記号が op のどの引数・返り値か。試験は op の実際の返り値と式の計算を比べるので、
**式と実装がずれるとここで落ちる**。足し方: 行を 1 つ足し、``tests/test_formula_help_2026_12_27.py`` の ``CASES`` に入力の例を 1 つ足す。
"""
from __future__ import annotations

import re

#: op -> (LaTeX, {記号: (何か, 単位)})。最初の記号が答え: ``return`` か、返り値の表の鍵。ほかは op の引数、または引数から作る式(``two_theta / 2``)。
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
        ``latex``、``symbols``(記号 -> ``{"is", "unit", "plain"}``: 引数か返り値の名前、その単位、字だけの記号)、``packages``(要る package)。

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
                                                             for k, (v, unit) in symbols.items()}, "packages": formula_tree.packages(tree)}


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
