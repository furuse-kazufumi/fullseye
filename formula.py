# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""formula — 数式を組んで描く(仮の名前。1 版の間は名前と引数が変わり得る)。

LaTeX の書き方の部分集合を読んで、背景の透ける画像・SVG・MathML にし、Word と PowerPoint には編集できる式として書き出す。
TeX も、数式の書体の導入も要らない::

    import formula
    rgba = formula.formula_image(r"C = \\frac{4\\pi A}{P^2}", font_size=40)      # (H, W, 4)、0 から 1
    formula.write_formula_docx("report.docx", [("円形度", r"C = \\frac{4\\pi A}{P^2}")])

**読めるもの**: 分数(\\frac \\dfrac \\tfrac \\binom)、根号、添字、総和・積分、伸びる括弧(\\left \\right、\\big の仲間)、行列
(matrix pmatrix bmatrix Bmatrix vmatrix Vmatrix)、場合分け(cases)、複数行のそろえ(aligned gathered)、ギリシャ文字、記号、上の印
(\\bar \\hat \\tilde \\vec \\dot \\ddot \\overline \\underline)、書体(\\mathrm \\mathbf \\boldsymbol \\mathcal \\mathbb)、\\text{...}、
空き。π や ≤ はそのまま書いてよい。日本語は \\text{...} の中か、そのまま。

**限界**: 知らない命令は、場所と近い候補を言って :class:`FormulaError` で断る(黙って落とさない)。命令の定義、外のファイル、式の番号は無い。
4,000 字・深さ 40・行列の要素 400 まで。長い式の自動の折り返しはしない(aligned で分ける)。日本語など、組み込みの字に無い字は、手元の
書体から取る。無ければ別の印に替えずに断る(``font_path=`` で書体のファイルを渡せる)。

中身は :mod:`formula_tree`(読む・書き出す)、:mod:`formula_set`(組む)、:mod:`formula_report`(ファイル)。
"""
from __future__ import annotations

import numpy as np

import formula_report
import formula_set
import formula_tree
from formula_tree import FormulaError

__all__ = ["FormulaError", "formula_image", "formula_svg", "formula_mathml", "write_formula_docx", "write_formula_pptx", "write_formula_html"]


def _colour(color):
    from annotate import _rgb
    return _rgb(color)


def _pad(pad):
    pad = float(pad)
    if not 0.0 <= pad <= 1000.0:
        raise ValueError("pad is 0 to 1000 pixels, not %g" % pad)
    return pad


def formula_image(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None):
    """数式を画像にする。背景は透ける。

    Parameters
    ----------
    latex : str
        式。LaTeX の書き方の部分集合(モジュールの説明の一覧)。``$`` は付けない。
    font_size : float
        字の大きさ(em、画素)。1 から 2000。
    color : str or sequence
        字の色。:mod:`annotate` と同じ役割名(``"emphasis"`` など)か、0 から 1 の RGB。
    background : str or sequence or None
        背景の色。None なら透ける。
    pad : float
        まわりの空き(画素)。
    font_path : str or None
        組み込みの字に無い字(日本語など)に使う書体のファイル。None なら手元の書体を探す。

    Returns
    -------
    (H, W, 4) float64
        RGB と不透明度、0 から 1。RGB は不透明度を掛けていない値。画素の不透明度は、字の線がその画素を覆う面積の割合。

    Raises
    ------
    FormulaError
        読めない式(場所と近い候補を言う)、書体に無い字、4,000 万画素を超える絵。

    Examples
    --------
    >>> import formula
    >>> rgba = formula.formula_image(r"x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}", font_size=40)
    >>> rgba.shape[2], float(rgba[0, 0, 3]), float(rgba[..., 3].max())
    (4, 0.0, 1.0)
    """
    cover, _ = formula_set.raster(formula_set.typeset(latex, font_size, font_path), _pad(pad))
    out = np.empty((*cover.shape, 4))
    ink = np.array(_colour(color))
    if background is None:
        out[..., :3], out[..., 3] = ink, cover
    else:
        out[..., :3] = np.array(_colour(background)) * (1.0 - cover[..., None]) + ink * cover[..., None]
        out[..., 3] = 1.0
    return out


def formula_svg(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None):
    """数式を SVG の文字列にする。字は全部、線(path)なので、見る側に書体が要らず、拡大しても滑らか。

    引数は :func:`formula_image` と同じ。元の LaTeX は ``<title>`` に残る。

    Examples
    --------
    >>> import formula
    >>> s = formula.formula_svg(r"E = mc^2")
    >>> s.startswith("<svg"), s.count("<path"), "<text" in s
    (True, 5, False)
    """
    def code(c):
        return "#%02x%02x%02x" % tuple(round(255 * v) for v in _colour(c))
    tree = formula_tree.parse(latex)
    return formula_set.svg(formula_set.typeset(tree, font_size, font_path), _pad(pad), code(color), None if background is None else code(background),
                           formula_tree.latex(tree))


def formula_mathml(latex, display=True):
    """数式を HTML に置ける ``<math>`` 要素(MathML)の文字列にする。``display=False`` は文の中に置く形。

    Examples
    --------
    >>> import formula
    >>> "<mfrac><mrow><mn>1</mn></mrow><mrow><mn>2</mn></mrow></mfrac>" in formula.formula_mathml(r"\\frac{1}{2}")
    True
    """
    return formula_tree.mathml(formula_tree.parse(latex), bool(display))


def write_formula_docx(path, formulas, title="", pictures=False, font_path=None):
    """数式の入った Word のファイル(.docx)を書く。式は Word の数式なので、開いて編集できる。

    Parameters
    ----------
    path : str
        書くファイル(``.docx``)。在れば置き換える(書き終えてから入れ替えるので、途中で失敗しても前の物が残る)。
    formulas : str or list
        式(LaTeX)、または ``(見出し, 式)`` の並び。200 個まで。
    title : str
        頭に置く題。
    pictures : bool
        True なら各式の横に、Fullseye が組んだ絵を置く(見比べる用)。
    font_path : str or None
        絵に使う書体(:func:`formula_image` と同じ)。

    Returns
    -------
    str
        書いたファイルの絶対パス。

    Notes
    -----
    標準ライブラリだけで書く(python-docx は要らない)。見た目は Word が決めるので、絵とは字の形や空きが少し違う。
    """
    return formula_report.write_docx(path, formulas, title, bool(pictures), font_path)


def write_formula_pptx(path, formulas, title="", pictures=False, per_slide=4, font_path=None):
    """数式の入った PowerPoint のファイル(.pptx)を書く。式は PowerPoint(2010 以降)で編集できる。

    引数は :func:`write_formula_docx` と同じ。``per_slide`` は 1 枚に並べる式の数(1 から 8)。
    数式を読めないソフトでは、同じ場所に絵が出る。
    """
    return formula_report.write_pptx(path, formulas, title, bool(pictures), per_slide, font_path)


def write_formula_html(path, formulas, title="", pictures=False, font_path=None):
    """数式の入った HTML(MathML)を書く。外の部品は読み込まない。引数は :func:`write_formula_docx` と同じ。"""
    return formula_report.write_html(path, formulas, title, bool(pictures), font_path)
