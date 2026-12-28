# -*- coding: utf-8 -*-
"""A table of object_table in the Excel and Markdown reports: one row per object, not one row per key of the dict."""
import numpy as np
import pytest

import fullseye as fs


def _table(n=2):
    lab = np.zeros((40, 12 * n + 4), int)
    for i in range(n):
        lab[5:25, 2 + 12 * i:10 + 12 * i] = i + 1
    lab[30, 1] = n + 1                                              # one pixel: no circularity
    return fs.object_table(lab, features="area circularity", spacing=0.1)


def _cells(path):
    openpyxl = pytest.importorskip("openpyxl")
    return [r for r in openpyxl.load_workbook(path).active.iter_rows(values_only=True) if any(c is not None for c in r)]


def test_excel_has_a_row_per_object_with_units_and_reasons(tmp_path):
    t, p = _table(), str(tmp_path / "r.xlsx")
    fs.save_xlsx_report([("parts", t, "table"), ("other", {"a": 1}, "table")], p)
    rows = _cells(p)
    names = list(t["columns"])
    assert list(rows[1][:len(names)]) == names
    assert list(rows[2][:len(names)]) == [t["units"][n] for n in names]
    for k in range(t["n"]):
        assert len(names) > 1
        for j, n in enumerate(names):
            v, want = rows[3 + k][j], t[n][k]
            assert v is None if want != want else v == pytest.approx(want, rel=1e-15)
    text = [r[0] for r in rows[3 + t["n"]:]]
    assert any(str(x).startswith("circularity: no value for 3") for x in text)
    assert ("key", "value") in [r[:2] for r in rows]                # any other dict is written as before


def test_excel_says_when_it_cuts(tmp_path):
    p = str(tmp_path / "r.xlsx")
    fs.save_xlsx_report([("parts", _table(5), "table")], p, max_rows=2)
    assert len(_cells(p)) > 2
    assert any("6" in str(r[0]) and "2" in str(r[0]) and "…" in str(r[0]) for r in _cells(p))


def test_markdown_has_a_row_per_object():
    from fullseye.mdio import to_markdown
    t = _table()
    lines = to_markdown(t, "table").splitlines()
    head = next(x for x in lines if "label" in x)
    assert "area [mm^2]" in head or "area [%s]" % t["units"]["area"] in head
    assert sum(x.startswith("|") for x in lines) == t["n"] + 2
    assert "circularity: no value for 3" in lines[-1] or any("circularity: no value for 3" in x for x in lines)
    assert "... 4 more rows" in to_markdown(_table(5), "table", max_rows=2)
