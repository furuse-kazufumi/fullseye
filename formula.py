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
from formula_ops import op_formula
from formula_tree import FormulaError

__all__ = ["FormulaError", "formula_image", "formula_svg", "formula_mathml", "formula_values", "result_latex", "op_formula", "annotate_formula", "annotate_formula_layout",
           "write_formula_docx", "write_formula_pptx", "write_formula_html"]


def _colour(color):
    from annotate import _rgb
    return _rgb(color)


def _pad(pad):
    pad = float(pad)
    if not 0.0 <= pad <= 1000.0:
        raise ValueError("pad is 0 to 1000 pixels, not %g" % pad)
    return pad


def formula_image(latex, font_size=32, color=(0.0, 0.0, 0.0), background=None, pad=4, font_path=None):
    """数式(LaTeX の文字列)を、地が透明な絵(rgba)にする。TeX も書体の導入も要らない。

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


def formula_values(latex, values, unit="", digits=4, answer=None, units=True):
    """式に測った値を入れて、式・値を入れた式・答えの 3 段にする。

    Parameters
    ----------
    latex : str
        式。``C = \\frac{4\\pi A}{P^2}`` のように = は 1 つまで(無くてもよい)。
    values : dict
        記号(LaTeX)-> 値。値は数、``(値, 誤差)``、または ``{"value", "error", "unit", "name", "from"}``。``from`` は
        どこで測ったかの覚え書き ``{"op": ..., "window": ..., "region": ...}``(数式の窓が出す)。誤差は標準不確かさ(1 σ)。
    unit : str
        答えの単位(``"mm"`` ``"px^2"`` ``"m/s"`` ``"deg"`` ``"%"``)。値に単位があれば換算して計算し、次元の合わない式と知らない単位は断る。
        省くと、値の単位から決める。長さなどの単位がどの値にも無い時は、数だけで計算して書くだけ(角と ``%`` は数なので計算に入る)。
    digits : int
        誤差の無い数を見せる桁数(有効数字、1 から 15)。
    answer : float or (float, float) or None
        答えを外で計算した時の値(と誤差)。None なら式を計算する。総和や行列のように、ここで計算しない式には要る。
    units : bool
        値を入れた式の中にも単位を書くか。False でも、単位を落とすと答えと合わなくなる式には書く(``notes`` で知らせる)。

    Returns
    -------
    dict
        ``formula`` ``substituted`` ``answer``(それぞれ単独で使える LaTeX)、``latex``(3 段を = でそろえた 1 つの式)、
        ``text``(答えだけ、普通の字)、``value``(丸める前の答え)、``error``(無ければ None)、``unit``、
        ``symbols``(記号・名前・値・単位・出どころの表)、``packages``(LaTeX で要る package)、``notes``(丸めと誤差の扱いの説明)。

    Raises
    ------
    FormulaError
        値の無い記号、式に無い記号、1 つに読めない式(``a/b c``、底の無い ``\\log``)、0 で割る式など。黙って推測しない。

    Notes
    -----
    答えは丸める前の値から出す。見えている数で計算し直すと最後の桁がずれる事がある。``±`` は誤差を渡した時だけ付き、
    答えの誤差は 1 次の伝播(記号どうしは独立)。誤差は 1 桁か 2 桁(Particle Data Group の決まり)、値は誤差と同じ位まで。
    ``|x|``・``\\min``・``\\max`` の折れ目が誤差の中にある時、誤差は上限の見積もりになる(``notes`` で知らせる)。``1\\,000`` は 1000。
    整数と小数は、根や関数や測った小数が入るまで丸めずに計算する。``{...}`` は描かれないので、``5{-3}`` は 2、``6/{1+2}`` は断る。

    Examples
    --------
    >>> import formula
    >>> r = formula.formula_values(r"C = \\frac{4\\pi A}{P^2}", {"A": (812.4, 1.5), "P": (103.7, 0.3)})
    >>> r["text"], r["answer"]
    ('0.949 ± 0.006', 'C = 0.949 \\\\pm 0.006')
    >>> formula.formula_values("d = 2r", {"r": {"value": 1.25, "unit": "mm"}}, unit="mm")["substituted"]
    'd = 2 \\\\times 1.25 \\\\, \\\\mathrm{mm}'
    """
    import formula_fill
    f = formula_fill.Filled(latex, values, unit, "", digits, answer, units)
    first, second, third = f.lines()
    whole = f.aligned()
    return {"formula": first, "substituted": second, "answer": third, "latex": whole, "text": f.plain, "value": float(f.value), "error": f.error, "unit": f.unit,
            "symbols": f.table(), "packages": formula_tree.packages(formula_tree.again(whole)), "notes": [*f.notes, *f.below_text]}


def result_latex(value, kind=None, digits=4, names=("x", "y"), errors=None, columns=None, units=None):
    """ほかの op の結果を LaTeX の文字列にする。当てはめた線・円・平面・多項式は式に、行列と姿勢は行列に、特徴量は表(tabular)に。

    Parameters
    ----------
    value : dict, tuple, list or array
        結果そのもの。:func:`measure.fit_line` と :func:`measure.fit_circle` の dict、:func:`match3d.fit_plane_3d` の組、``numpy.polyfit`` の係数
        (次数の高い方から)、2 次元の行列、:func:`camera.solve_pnp` の ``(R, t, 誤差)``、``apply_metrology_model`` の並び、``blob_features`` の dict。
    kind : str or None
        ``line`` ``circle`` ``plane`` ``polynomial`` ``matrix`` ``pose`` ``metrology`` ``table``。None なら形から決める(1 次元の係数は決められないので断る)。
    digits : int
        有効数字の桁数(1 から 15)。
    names : (str, str)
        横と縦の記号。x は列、y は行(下向き)。
    errors : sequence or None
        多項式の係数の誤差(係数と同じ並び)。渡した時だけ ``±`` が付く。
    columns, units : sequence, dict
        表に入れる列の名前と、列ごとの単位。表のほかでは使えない。

    Returns
    -------
    dict
        ``latex``、``kind``、``packages``(要る package。表は LaTeX だけで足りるので空)、``notes``(数を丸めた時の知らせ)。

    Notes
    -----
    行列と表は列ごとに小数点以下の桁をそろえる。行列で、その列の最大の 1e-13 倍より小さい要素は計算の丸め屑とみなし 0 と書く。
    表の字(列の名前、文字の列)は全部逃がすので、``\\`` や ``%`` が入っていても命令として働かない。

    Examples
    --------
    >>> import formula
    >>> formula.result_latex({"cy": 11.0, "cx": 5.0, "dy": 0.8, "dx": 1.6, "rms": 0.0})["latex"]
    'y = 0.5 x + 8.5'
    >>> formula.result_latex([1.5, 0, -2.25], kind="polynomial")["latex"]
    'y = 1.5 x^{2} - 2.25'
    >>> print(formula.result_latex({"label": [1, 2], "area": [812.4, 97.25]}, units={"area": "px^2"})["latex"])
    \\begin{tabular}{rr}
    \\hline
    label & area [$\\mathrm{px}^{2}$] \\\\
    \\hline
    $1$ & $812.40$ \\\\
    $2$ & $97.25$ \\\\
    \\hline
    \\end{tabular}
    """
    import formula_results
    text, kind = formula_results.result(value, kind, digits, names, errors, columns, units)
    if kind == "table":
        return {"latex": text, "kind": kind, "packages": ["CJK"] if any(ord(c) > 0x2E7F for c in text) else [], "notes": ["the numbers are rounded to %d digits" % int(digits)]}
    rounded = int(digits) < 15 and formula_results.result(value, kind, 15, names, errors)[0] != text
    return {"latex": text, "kind": kind, "packages": formula_tree.packages(formula_tree.parse(text)),
            "notes": ["the numbers are rounded to %d digits (a line: to as many as it needs to stay in place)" % int(digits)] if rounded else []}


# --------------------------------------------------------------------------- #
# On a picture
# --------------------------------------------------------------------------- #
def _placed(latex, xy, anchor, font_size, pad, outline, font_path):
    from annotate import _anchor_origin, _num, _pt
    pad, outline = int(_num(pad, "pad", lo=0, hi=1000)), float(_num(outline, "outline", lo=0, hi=20))
    x, y = _pt(xy, "xy")
    margin = int(np.ceil(outline))
    cover, base = formula_set.raster(formula_set.typeset(latex, font_size, font_path), margin)
    h, w = cover.shape
    x0, y0 = _anchor_origin(anchor, int(round(x)), int(round(y)), w + 2 * pad, h + 2 * pad)
    place = {"rect": (int(x0), int(y0), w + 2 * pad, h + 2 * pad), "ink_rect": (int(x0) + pad + margin, int(y0) + pad + margin, w - 2 * margin, h - 2 * margin),
             "baseline": int(y0) + pad + int(base)}
    return cover, (int(x0) + pad, int(y0) + pad), place


def annotate_formula_layout(latex, xy, anchor="lt", font_size=20, pad=6, outline=0, font_path=None):
    """:func:`annotate_formula` が描く場所を、描かずに返す。

    Returns
    -------
    dict
        ``rect`` = 板と空きを含む ``(x, y, w, h)``、``ink_rect`` = 字だけの矩形、``baseline`` = 式の基線の行。横の文字と高さをそろえるのに使う。

    Examples
    --------
    >>> import formula
    >>> lay = formula.annotate_formula_layout("E = mc^2", (100, 50), anchor="cm")
    >>> x, y, w, h = lay["rect"]
    >>> abs(x + w / 2 - 100) <= 1 and abs(y + h / 2 - 50) <= 1
    True
    """
    return _placed(latex, xy, anchor, font_size, pad, outline, font_path)[2]


def annotate_formula(img, latex, xy, anchor="lt", font_size=20, color="neutral", text_color=None, box_color=None, box_alpha=0.72, pad=6, border=0,
                     border_color=None, outline=0, outline_color=None, font_path=None, scheme="okabe_ito", min_contrast=None, style=None):
    """画像の上に数式を置く。引数の並びは :func:`annotate.annotate_table` と同じ(字の代わりに LaTeX)。

    Parameters
    ----------
    img : (H, W) or (H, W, C)
        画像。写しに描いて返す。
    latex : str
        式(モジュールの説明の一覧)。値を入れた式は :func:`formula_values` の ``latex`` をそのまま渡せる。
    xy : (x, y)
        置く場所(画素)。``anchor`` の 2 字が、矩形のどこをそこへ合わせるかを決める(``lt`` = 左上、``cm`` = 真ん中、``rb`` = 右下)。
    font_size : float
        字の大きさ(em、画素)。
    color : str or sequence
        板と枠の色の役割名。
    text_color, box_color, border_color, outline_color
        字・板・枠・縁取りの色。None なら、字は板の上で読める方の明暗、縁取りは字と反対の明暗を選ぶ。
    box_alpha : float
        板の濃さ。0 で板なし。
    outline : float
        字の縁取りの太さ(画素、0 から 20)。板なしで写真の上に置く時に使う。
    min_contrast : float or None
        字と地の明るさの比の下限。None なら :mod:`annotate` の既定。割ると例外(読めない式を黙って置かない)。

    Raises
    ------
    ValueError
        画像からはみ出す時、読めない明るさの時。

    Examples
    --------
    >>> import numpy as np, formula
    >>> out = formula.annotate_formula(np.zeros((80, 200)), r"C = \\frac{4\\pi A}{P^2}", (10, 10))
    >>> out.shape, bool(out.max() > 0.9)
    ((80, 200), True)
    """
    import annotate as an
    a = an._prep(img)
    limit = float(an.DEFAULT_MIN_CONTRAST if min_contrast is None else an._num(min_contrast, "min_contrast", lo=0))
    strength = float(an._num(box_alpha, "box_alpha", lo=0, hi=1))
    border = int(an._num(border, "border", lo=0, integer=True))
    if style is not None and not border:
        raise ValueError("style= belongs to the border; give border=1 or more")
    cover, (x, y), place = _placed(latex, xy, anchor, font_size, pad, outline, font_path)
    rect = place["rect"]
    an._check_inside(a, rect, "rect", "the formula")
    rx, ry, rw, rh = rect
    if strength > 0:
        plate = np.zeros(a.shape[:2])
        plate[ry:ry + rh, rx:rx + rw] = 1.0
        a = an._blend(a, plate, an._channel_color(a, an._rgb(an._PLATE_RGB if box_color is None else box_color, scheme), scheme), strength)
    ink = None if text_color is None else an._rgb(text_color, scheme)
    here = (slice(y, y + cover.shape[0]), slice(x, x + cover.shape[1]))
    if outline > 0:
        under = an._under_rgb(a, rect)
        if ink is None:
            ink = max((an._rgb(an._INK_RGB, scheme), an._rgb(an._PLATE_RGB, scheme)), key=lambda c: an._contrast_ratio(c, under))
        edge = an._rgb(outline_color, scheme) if outline_color is not None else \
            max((an._rgb(an._INK_RGB, scheme), an._rgb(an._PLATE_RGB, scheme)), key=lambda c: an._contrast_ratio(c, ink))
        if an._contrast_ratio(ink, edge) < limit:
            raise ValueError("the text and its outline have contrast %.2f (minimum %g): choose another outline_color" % (an._contrast_ratio(ink, edge), limit))
        weight = np.zeros(a.shape[:2])
        weight[here] = _thicker(cover, float(outline))
        a = an._blend(a, weight, an._channel_color(a, edge, scheme))
    else:
        ink = an._pick_ink(a, rect, ink, limit, scheme, "formula")
    weight = np.zeros(a.shape[:2])
    weight[here] = cover
    a = an._blend(a, weight, an._channel_color(a, ink, scheme))
    if border:
        corners = [(rx, ry), (rx + rw - 1, ry), (rx + rw - 1, ry + rh - 1), (rx, ry + rh - 1)]
        edge = an._rgb(color if border_color is None else border_color, scheme)
        a = an.imagedraw.draw_polyline(a, corners, color=an._channel_color(a, edge, scheme), closed=True, **an._style(style, border))
    return a


def _thicker(cover, radius):
    """被覆を半径 *radius* の円で太らせる。円の縁の画素は、かかる割合だけ薄くする。"""
    n, out = int(np.ceil(radius)), cover.copy()
    for dy in range(-n, n + 1):
        for dx in range(-n, n + 1):
            weight = min(1.0, radius + 1.0 - float(np.hypot(dy, dx)))
            if weight > 0 and (dy or dx):
                h, w = cover.shape
                to = out[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)]
                np.maximum(to, weight * cover[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)], out=to)
    return out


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
