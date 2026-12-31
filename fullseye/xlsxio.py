# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""xlsxio — 型付きの結果を Excel(.xlsx)レポートに書き出す(jsonio / mdio の第 3 系統)。

jsonio が「機械が bit で戻せる JSON」、mdio が「人が読む Markdown」を出すのに対し、こちらは
**現場が使う .xlsx** を出す —— 測定表・数値・スカラをセルに、画像はサムネイルを埋め込む。
検査レポートを Excel で配る/貼る用途に直結する。``sections`` は mdio.report と同じ
``(見出し, value, sort)`` の列なので、同じ材料から Markdown も JSON も Excel も出せる。

openpyxl(optional 依存: ``pip install openpyxl``)を使う。無い環境では明示的に
ImportError にする(黙って別形式にしない)。画像の埋め込みに失敗しても**レポート自体は
壊さない**(その節は形・値域の 1 行要約セルに落とす、fail-soft)。
"""
from __future__ import annotations

import math
import os
import tempfile

import numpy as np

from fullseye import jsonio as _J

#: セルに素で書ける型付き結果。画像・場・ボリュームはサムネイル埋め込みか要約に回す。
_TABULAR = frozenset({"table", "points", "matrix", "signal", "vector", "keypoints", "counts"})
_SCALARISH = frozenset({"feature", "scalar"})
_IMAGELIKE = frozenset({"image", "image2d", "color", "rgb", "rgbimage", "mask", "region"})


def _require_openpyxl():
    try:
        import openpyxl                                        # noqa: F401
        from openpyxl.drawing.image import Image as XLImage    # noqa: F401
        from openpyxl.styles import Font                       # noqa: F401
    except Exception as exc:                                    # noqa: BLE001
        raise ImportError(
            "xlsxio needs openpyxl — install with: pip install openpyxl "
            "(or `pip install openpyxl`)") from exc
    return openpyxl


def _thumb(arr, longest=256):
    """大きい画像をストライドで縮めた [0,1] のサムネイル(PIL 不要)。"""
    from imgio import to_float01                                # 整数 dtype の最大値で割る(uint8 -> /255)
    raw = np.asarray(arr)
    if raw.dtype.kind not in "biuf":
        return None
    # ★ float64 に直してから [0,1] に clip すると uint8 の 0..255 が 0/1 の 2 値に潰れた
    a = to_float01(raw)
    if a.ndim < 2:
        return None
    h, w = a.shape[:2]
    # ★ 切り捨ての int() だと 1000 px が step 3 で 334 px になり longest を守らない
    step = max(1, int(np.ceil(max(h, w) / float(longest))))
    a = a[::step, ::step]
    return np.clip(a, 0.0, 1.0)


def _put(ws, row, col, value):
    """Write *value* to ``(row, col)``; a ``str`` is always stored as text, never as a formula.

    ★2026-11-05 redteam I19 (CWE-1236, formula injection): openpyxl turns any string starting
    with ``=`` into a formula, so a measured label such as ``=HYPERLINK("http://x","y")`` or a
    heading ``=1+1`` became live in the report. Text cells are forced to the string type; ``+``,
    ``-`` and ``@`` prefixes, which Excel evaluates only when typed, are stored as text the same
    way. Numbers stay numbers."""
    cell = ws.cell(row, col)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"
    return cell


def _cell_value(v):
    """Return an explicit Excel cell value; 非有限値は消さず文字列で残す。"""
    if isinstance(v, np.generic) and v.dtype.kind in "biuf":
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    return v if isinstance(v, (int, float, str)) or v is None else str(v)


def _write_tabular(ws, r, value, sort, Font, float_fmt, max_rows):
    """table / points / matrix / signal … をセルに。次に書ける行 r を返す。"""
    if sort == "table":
        from bridge_table import _is_measured, _report_rows
        if _is_measured(value):                                  # object_table: names, units, one row per object, remarks
            names, units, rows, remarks = _report_rows(value, "save_xlsx_report")
            for j, (name, unit) in enumerate(zip(names, units), 1):
                _put(ws, r, j, name).font = Font(bold=True)
                _put(ws, r + 1, j, unit).font = Font(italic=True)
            r += 2
            for row in rows[:max_rows]:
                for j, v in enumerate(row, 1):
                    _put(ws, r, j, _cell_value(v))
                r += 1
            if len(rows) > max_rows:
                _put(ws, r, 1, "… %d 行中 %d 行のみ表示" % (len(rows), max_rows))
                r += 1
            for text in remarks:
                _put(ws, r, 1, text)
                r += 1
            return r + 1
        if isinstance(value, dict):
            # dict の表は key / value の 2 列(mdio と同じ)。★ list(dict) はキー文字列の
            # 列になり、1 文字ずつのセルに綴られていた
            value = [{"key": str(k), "value": v} for k, v in value.items()]
        rows = list(value) if not isinstance(value, np.ndarray) else [
            {"c%d" % j: v for j, v in enumerate(row)} for row in np.atleast_2d(value)]
        keys: list = []
        for d in rows:
            for k in (d.keys() if isinstance(d, dict) else range(len(d))):
                if k not in keys:
                    keys.append(k)
        for j, k in enumerate(keys, 1):
            _put(ws, r, j, str(k)).font = Font(bold=True)
        r += 1
        for d in rows[:max_rows]:
            for j, k in enumerate(keys, 1):
                v = d.get(k) if isinstance(d, dict) else (d[k] if k < len(d) else None)
                _put(ws, r, j, _cell_value(v))
            r += 1
        if len(rows) > max_rows:
            _put(ws, r, 1, "… %d 行中 %d 行のみ表示" % (len(rows), max_rows))
            r += 1
        return r + 1
    a = np.atleast_2d(np.asarray(value, np.float64))
    if a.shape[0] == 1 and sort in ("signal", "vector"):
        a = a.reshape(-1, 1)                                    # 1-D は縦に並べる
    for i in range(min(a.shape[0], max_rows)):
        for j in range(a.shape[1]):
            _put(ws, r, j + 1, _cell_value(float(a[i, j])))
        r += 1
    if a.shape[0] > max_rows:
        _put(ws, r, 1, "… %d 行中 %d 行のみ表示" % (a.shape[0], max_rows))
        r += 1
    return r + 1


def save_xlsx_report(sections, path, *, title=None, float_fmt="%.6g", max_rows=1000,
                     thumbnails=True):
    """``sections`` を 1 枚の Excel シートに縦に並べて ``path`` に書き出す。

    ``sections`` は ``(見出し, value, sort)`` の列(mdio.report と同じ)。``table`` /
    ``points`` / ``matrix`` / ``signal`` / ``vector`` / ``keypoints`` / ``counts`` は
    セルの表に、``feature`` / ``scalar`` は 1 セルに、画像系(``image`` / ``color`` /
    ``region`` …)は ``thumbnails=True`` ならサムネイル PNG を埋め込む(失敗しても
    形・値域の 1 行要約に落とす=fail-soft)。書き出した ``path`` を返す。

    文字列は常に文字列型で書く(``=`` 始まりでも数式にしない、CWE-1236)。
    openpyxl が要る(``pip install openpyxl``)。未知 sort は ``ValueError``。"""
    from argcheck import check_path_order, describe_argument

    check_path_order("save_xlsx_report", path, sections, "sections", path_first=False, error=ValueError)
    openpyxl = _require_openpyxl()
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Font

    for s in sections:
        if len(s) != 3:
            raise ValueError(f"each section must be (heading, value, sort), got {describe_argument(s)}")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Report"
    r = 1
    if title:
        c = _put(ws, r, 1, str(title))
        c.font = Font(bold=True, size=14)
        r += 2
    tmpfiles: list[str] = []
    tmpdir = tempfile.mkdtemp(prefix="fs_xlsx_")
    try:
        from api import write_image
        for heading, value, sort in sections:
            hc = _put(ws, r, 1, str(heading))
            hc.font = Font(bold=True, size=12)
            r += 1
            if sort in _TABULAR:
                r = _write_tabular(ws, r, value, sort, Font, float_fmt, max_rows)
            elif sort in _SCALARISH:
                v = _J.as_value(value) if _J.is_envelope(value) else value
                if isinstance(v, np.generic) and v.dtype.kind in "biuf":
                    v = v.item()
                elif isinstance(v, np.ndarray) and v.ndim == 0 and v.dtype.kind in "biuf":
                    v = v.item()
                if isinstance(v, bool):
                    # Keep the historical numeric representation for booleans.
                    cell_value = float(v)
                elif isinstance(v, int):
                    # openpyxl cannot store arbitrary Python integers directly;
                    # this is also the pre-CL1 path for values beyond int64.
                    cell_value = float(v)
                elif isinstance(v, float):
                    cell_value = float(v) if math.isfinite(v) else str(v)
                else:
                    cell_value = str(v)
                _put(ws, r, 1, cell_value)
                r += 2
            elif sort in _IMAGELIKE:
                placed = False
                if thumbnails:
                    try:
                        th = _thumb(value)
                        if th is not None:
                            p = os.path.join(tmpdir, "img_%d.png" % r)
                            write_image(p, th)
                            tmpfiles.append(p)
                            ws.add_image(XLImage(p), ws.cell(r, 1).coordinate)
                            r += max(8, min(30, th.shape[0] // 20 + 2))    # 20 px to a row: the next heading stays clear of the picture
                            placed = True
                    except Exception:                          # noqa: BLE001 (fail-soft)
                        placed = False
                if not placed:
                    a = np.asarray(value, np.float64)
                    _put(ws, r, 1, "image %s  range [%.4g, %.4g]" % (
                        tuple(a.shape), float(a.min()) if a.size else 0.0,
                        float(a.max()) if a.size else 0.0))
                    r += 2
            else:
                raise ValueError("xlsxio: unknown sort %r (heading %r)" % (sort, heading))
        from defs_io import write_output
        write_output(path, wb.save, suffix=".xlsx")
    finally:
        for p in tmpfiles:
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass
    return path


__all__ = ["save_xlsx_report"]
