"""What the second independent review found in the charts of a table (bars, areas, radar, pie, tree map, waterfall, two scales, bubbles, heat map,
contour lines). Two inputs for each that the review did not use; every test failed before the repair."""
import io
import math
import re
import zipfile

import numpy as np
import pytest

import fullseye_plot as fp
import fullseye_plot_more as more
from fullseye_plot_draw import View


def seen(plot, size=(960, 600), evidence=False):
    view = View(plot)
    scene = view.whole(*size, evidence=evidence)
    view.frame = view.last
    return view, scene, view.frame["panels"][0]


def click(view, x, y):
    view.press(x, y)
    view.release()
    return view.selection()


def notes(plot, words):
    return [n for n in plot.notes if words in n]


# -- heat map ----------------------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("shape, cell, base, value", [((1, 2500), (0, 1777), 0.0, 5.0), ((1500, 3), (611, 1), 70.0, 2.0)])
def test_no_cell_is_lost_where_cells_are_smaller_than_a_pixel(shape, cell, base, value):
    z = np.full(shape, base)
    z[cell] = value
    p = fp.plot(z, "heatmap")
    view, scene, place = seen(p, (480, 400))
    pixels = next(s for s in scene if s[0] == "image")[5]
    odd = np.argwhere((pixels != np.median(pixels, (0, 1)).astype(np.uint8)).any(2))
    assert len(np.unique(odd[:, 0 if shape[0] > shape[1] else 1])) == 1
    assert "Wherecellsaresmaller" in "".join(s[3] for s in scene if s[0] == "text").replace(" ", "")
    x, y, w, h = place["box"]
    i, j = odd[len(odd) // 2]
    spot = x + (j + 0.5) * w / pixels.shape[1], y + (i + 0.5) * h / pixels.shape[0]
    assert click(view, *spot)["values"] == [value]               # the click finds the cell that gave the colour
    colours = np.asarray(p.picture(480, 400).convert("RGB")).reshape(-1, 3)
    assert (colours == pixels[i, j, :3]).all(1).any()


@pytest.mark.parametrize("z, texts", [([[20.05, 20.06], [20.07, 20.08]], ["20.05", "20.06", "20.07", "20.08"]), ([[4.567, 4.568, 4.569]], ["4.567", "4.568", "4.569"])])
def test_the_numbers_in_the_cells_keep_four_digits(z, texts):
    svg = fp.plot(z, "heatmap").svg()
    assert all(">%s<" % t in svg for t in texts)


@pytest.mark.parametrize("x", [[2e9, 2e9 + 0.0005, 2e9 + 0.001], [0.1, 0.1 + 1e-14, 0.2]])
def test_two_places_of_a_grid_keep_two_heads(tmp_path, x):
    z = np.arange(6.0).reshape(2, 3)
    p = fp.plot(z, "heatmap", x=x, y=[1, 2])
    p.save(tmp_path / "a.xlsx")
    with zipfile.ZipFile(tmp_path / "a.xlsx") as z:
        text = "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xml"))
    assert all(re.search(">%s<" % re.escape(more._plain(v)), text) for v in x) and [float(more._plain(v)) for v in x] == x


# -- contour lines ------------------------------------------------------------------------------------------------------------------ #
def bilinear(z, u, v):
    return z[0][0] * (1 - u) * (1 - v) + z[0][1] * u * (1 - v) + z[1][1] * u * v + z[1][0] * (1 - u) * v


@pytest.mark.parametrize("z, level, ends", [([[9, 1], [0, 3]], 2, {"RT", "BL"}), ([[1, 7], [2, -6]], 0.5, {"BR"})])
def test_lines_follow_the_field_of_the_colours(z, level, ends):
    lines = more._contour_lines(np.array(z, float), level, 8)
    assert len(lines) >= 1
    found = set()
    for line in lines:
        assert bilinear(z, *line.T) == pytest.approx(np.full(len(line), level), abs=1e-9) and len(line) == 9
        found.add("".join(sorted("L" if u < 1e-9 else "R" if u > 1 - 1e-9 else "T" if v < 1e-9 else "B" for u, v in line[[0, -1]])))
    assert found == ends


@pytest.mark.parametrize("z, level", [([[1, 10], [4, 0]], 3.5), ([[4, 0], [1, 9]], 3.2)])
def test_a_saddle_goes_the_way_the_colours_go(z, level):
    from scipy.ndimage import label
    v, u = np.mgrid[0:1:1001j, 0:1:1001j]
    parts = label(bilinear(z, u, v) >= level)[0]                 # independent: is the high part one piece from corner to corner?
    first = z[0][0] >= level
    joined = parts[0, 0] == parts[-1, -1] if first else parts[0, -1] == parts[-1, 0]
    around = {"RT", "BL"} if first == joined else {"LT", "BR"}   # the corners that the two lines cut off
    ends = {"".join(sorted("L" if u < 1e-9 else "R" if u > 1 - 1e-9 else "T" if v < 1e-9 else "B" for u, v in line[[0, -1]])) for line in more._contour_lines(np.array(z, float), level)}
    assert ends == around


@pytest.mark.parametrize("z, levels", [([[-3, 9], [-3, 9]], [6]), ([[-8, 2], [-8, 2]], [-4])])
def test_the_bands_change_their_colour_at_zero(z, levels):
    view, scene, _place = seen(fp.plot(z, "contour", levels=levels))
    pictures = [s[5] for s in scene if s[0] == "image"]
    row, field = pictures[0][5].astype(int), z[0][0] + (z[0][1] - z[0][0]) * (np.arange(pictures[0].shape[1]) + 0.5) / pictures[0].shape[1]
    assert (row[field > 0, 0] > row[field > 0, 2]).all() and (row[field < 0, 0] < row[field < 0, 2]).all()
    assert len(np.unique(pictures[1].reshape(-1, 4), axis=0)) == 3               # the scale at the right shows the same three


@pytest.mark.parametrize("z, levels, empty", [([[1, 1, 1], [7, 7, 7], [1, 1, 1]], [7, 9], "9"), ([[0, 4, 4], [0, 4, 4]], [4, 4.5, 2], "4.5"),
                                              ([[0, 1, None, 8], [1, 0, None, 9]], [5], "5")])
def test_the_note_about_levels_agrees_with_the_lines(z, levels, empty):
    p = fp.plot(z, "contour", levels=levels)
    assert notes(p, "There is no line at") == ["There is no line at: " + empty]


# -- tables: names, columns ----------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("series, keys", [(["number", "number (value)"], ["number (value 2)", "number (value)"]), (["name (value)", "name"], ["name (value)", "name (value 2)"])])
def test_every_column_stays_in_the_table(series, keys):
    p = fp.plot([[1, 2], [3, 5]], "bar", series=series, names=["p", "q"])
    assert list(p.table) == ["number", "name", *keys] and p.table["name"] == ["p", "q"] and [p.table[k] for k in keys] == [[1, 3], [2, 5]]


@pytest.mark.parametrize("name, kind, derived", [("to", "waterfall", [6, 4, 9]), ("share_percent", "pie", None)])
def test_a_column_with_the_name_of_a_result(name, kind, derived):
    values = [6, -2, 5] if kind == "waterfall" else [6, 2, 5]
    t = fp.plot({name: values}, kind).table
    assert t[name + " (value)"] == values and t[name] == (derived or pytest.approx([100 * v / 13 for v in values]))


@pytest.mark.parametrize("series", [("dent", "dent "), ("a  b", "a b")])
def test_series_that_differ_in_spaces_are_two(series):
    p = fp.plot({series[0]: [1, 2], series[1]: [5, 6]}, "bar")
    assert p.table[series[0]] == [1, 2] and p.table[series[1]] == [5, 6] and notes(p, "only in their spaces")
    view, _scene, _place = seen(fp.from_item(fp.pack(p)))
    view.do("select series " + series[0])
    assert view.selection()["series"] == [series[0]] or series[0].strip() == series[1].strip()


@pytest.mark.parametrize("table, kind, good", [({"lot": ["a", "b"], "ok": [4, 6], "later": [None, None]}, "bar", "ok"),
                                               ({"made": [4, 6, 1], "bad": [float("nan")] * 3}, "combo", "made"),
                                               ({"lot": ["a", "b", "c"], "ok": [4, 6, 1], "later": [None] * 3}, "radar", "ok")])
def test_an_empty_column_does_not_stop_the_others(table, kind, good):
    columns = [k for k in table if k != "lot"]
    p = fp.plot(table, kind, value=columns)
    assert p.table[good] == table[good] and p.table[columns[1]] == [None] * len(table[good]) and "<svg" in p.svg()
    with pytest.raises(ValueError, match="no finite value"):
        fp.plot({k: [None] * 3 for k in "ab"}, "bar", value=["a", "b"])


# -- sums and shares ------------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("values", [[1e17, 3, 3, -1e17, 5], [0.1] * 10 + [-1.0, 2 ** 60, 1.0, -2 ** 60]])
def test_the_steps_the_sum_and_the_label_are_one_number(values):
    p = fp.plot(values, "waterfall")
    exact = [math.fsum(values[:i + 1]) for i in range(len(values))]
    assert p.table["to"] == exact and p.table["from"] == [0, *exact[:-1]] and p.facts["sum"] == exact[-1]
    view, scene, place = seen(p)
    grey = [s for s in scene if s[0] == "rect" and s[6] == 0.75]
    assert view.from_y(place, grey[-1][2]) == pytest.approx(max(exact[-1], 0), abs=1e-6 * max(values))


@pytest.mark.parametrize("kind, values, share", [("pie", [3e307, 1e307], [75, 25]), ("treemap", [1e308, 2e307, 4e307], [62.5, 12.5, 25])])
def test_shares_of_very_large_numbers(kind, values, share):
    p = fp.plot(values, kind)
    assert p.table["share_percent"] == pytest.approx(share)
    view, _scene, _place = seen(p)
    assert more.tell(view, (0, 1, 0), "en")[-1] == "%.1f %%" % share[1]


@pytest.mark.parametrize("row", [[1.5e308, 0.5e308], [6e307, 6e307, 1.2e308]])
def test_percent_bars_of_very_large_numbers(row):
    p = fp.plot([row, [1] * len(row)], "bar", stacked="percent")
    view, _scene, place = seen(p)
    tall = [view.from_y(place, g[1]) - view.from_y(place, g[1] + g[3]) for _k, g, cell in view.frame["hits"] if cell < len(row)]
    assert tall == pytest.approx([100 * (v / max(row)) / sum(w / max(row) for w in row) for v in row])
    with pytest.raises(ValueError, match="larger than a double"):
        fp.plot([row, row], "bar", stacked=True)


# -- marks ----------------------------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("rows, there", [(500, [3, 250, 499]), (900, [0, 2, 640])])
def test_a_lone_value_of_a_dense_area_has_a_mark(rows, there):
    v = np.full(rows, np.nan)
    v[there] = 5
    view, scene, place = seen(fp.plot(v, "area"))
    marks = [s[1] for s in scene if s[0] == "dot"]
    assert marks == pytest.approx([view.to_x(place, i + 1) for i in there])


@pytest.mark.parametrize("rows, row, horizontal", [(380, 41, True), (300, 222, True)])
def test_a_click_in_the_middle_of_a_thin_bar_is_that_bar(rows, row, horizontal):
    view, _scene, _place = seen(fp.plot(np.linspace(3, 9, rows), "bar", horizontal=horizontal))
    x, y, w, h = view.frame["hits"][row][1]
    assert click(view, x + w / 2, y + h / 2)["rows"] == [row]


@pytest.mark.parametrize("kind, row", [("area", 77), ("combo", 150)])
def test_a_click_on_a_point_among_many_is_that_point(kind, row):
    view, _scene, _place = seen(fp.plot(np.full((300, 1 if kind == "area" else 2), 2.0), kind), (400, 300))
    x, y = [g for k, g, _c in view.frame["hits"] if k == "dot"][row][:2]
    assert click(view, x, y)["rows"] == [row]


@pytest.mark.parametrize("sizes", [[4e4, 1, 0, 100], [900, 9, 0.01, 0]])
def test_the_area_of_every_bubble_is_its_size(sizes):
    p = fp.plot([[i, i % 3, s] for i, s in enumerate(sizes)], "bubble")
    view, scene, place = seen(p)
    x, _y, w, _h = place["box"]
    r = {round(view.from_x(place, s[1])): s[3] for s in scene if s[0] == "dot" and x < s[1] < x + w and s[4]}
    assert [r[i] ** 2 / r[0] ** 2 for i in range(4)] == pytest.approx([s / sizes[0] for s in sizes])
    small = [i for i, s in enumerate(sizes) if s <= sizes[0] / 2500]
    assert len(small) >= 1
    assert notes(p, "cross")[0].endswith("rows " + ", ".join(str(i + 1) for i in small))
    assert sum(s[0] == "line" and s[3] == 1.5 for s in scene) == 2 * len(small)
    for i in small:
        assert click(view, view.to_x(place, i), view.to_y(place, i % 3))["rows"] == [i]


@pytest.mark.parametrize("rows", [[[None, 2, 50], [1, 2, 7], [3, 4, 9]], [[5, 1, 2], [6, 2, 3], [7, None, 800]]])
def test_a_bubble_without_a_place_keeps_its_size(tmp_path, rows):
    names = ["r1", "r2", "r3"]
    p = fp.plot(rows, "bubble", names=names)
    lost = next(i for i, r in enumerate(rows) if None in r)
    for one in (p, p.as_kind("bubble"), fp.from_item(fp.pack(p))):
        assert one.table["size"] == [r[2] for r in rows] and one.facts["n"] == 2 and notes(one, "rows %d" % (lost + 1))
    view, _scene, _place = seen(p)
    assert sorted(c for _k, _g, c in view.frame["hits"]) == [i for i in range(3) if i != lost]
    for ending in ("xlsx", "docx", "pptx"):
        p.save(tmp_path / ("a." + ending))
        with zipfile.ZipFile(tmp_path / ("a." + ending)) as z:
            book = z if ending == "xlsx" else zipfile.ZipFile(io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith(".xlsx")))))
            text = "".join(book.read(n).decode() for n in book.namelist() if n.endswith(".xml") and "chart" not in n)
            chart = z.read(next(n for n in z.namelist() if re.search(r"charts?/chart[^/]*\.xml$", n))).decode()
        assert all(n in text for n in names) and re.search(r">%d(\.0)?<" % rows[lost][2], text) and "<c:v>%.1f</c:v>" % rows[lost][2] not in chart


@pytest.mark.parametrize("rows, gap", [([[1, 2], [7, None], [3, 4]], 1), ([[5, 6, 7], [1, 2, 3], [None, 11, 12]], 2)])
def test_a_gap_of_stacked_areas_is_a_gap_in_office(tmp_path, rows, gap):
    p = fp.plot(rows, "area")
    p.save(tmp_path / "a.xlsx")
    with zipfile.ZipFile(tmp_path / "a.xlsx") as z:
        chart = z.read(next(n for n in z.namelist() if "charts/chart" in n)).decode()
        sheet = "".join(z.read(n).decode() for n in z.namelist() if "worksheets/sheet" in n)
    series = re.findall(r"<c:val>.*?</c:val>", chart)
    assert len(series) == len(rows[0]) and not any('<c:pt idx="%d">' % gap in s for s in series) and all('<c:pt idx="0">' in s for s in series)
    assert all(re.search(r"<v>%d(\.0)?</v>" % v, sheet) for v in rows[gap] if v is not None)       # what was measured is still there


@pytest.mark.parametrize("values", [[3e18, 2, 1, 1], [1e25, 1e10, 1, 0.5], [7, 1e-9, 1e-9]])
def test_no_tile_has_a_side_below_zero(values):
    p = fp.plot(values, "treemap")
    view, _scene, place = seen(p)
    x, y, w, h = place["box"]
    tiles = np.array([g for _k, g, _c in view.frame["hits"]])
    assert len(tiles) == len(values) and (tiles[:, 2:] > 0).all() and (tiles[:, :2] >= (x - 1e-6, y - 1e-6)).all()
    assert (tiles[:, 0] + tiles[:, 2] <= x + w + 1e-6).all() and (tiles[:, 1] + tiles[:, 3] <= y + h + 1e-6).all() and notes(p, "Too small to be seen")
    assert not re.search(r'(width|height)="(-|0")', p.svg())


@pytest.mark.parametrize("rows, words", [(36, "%d Bohrung am linken Rand"), (24, "Messstelle Nummer %d, unten im Gehäuse")])
def test_the_names_of_a_radar_do_not_overlap(rows, words):
    names = [words % i for i in range(rows)]
    view, scene, _place = seen(fp.plot(np.arange(1, rows + 1), "radar", names=names), (720, 420))
    look, boxes = view.frame["look"], []
    for s in scene:
        if s[0] == "text" and any(s[3][:6] == n[:6] for n in names):
            wide = look.measure(s[3], s[5])
            left = s[1] - wide * {"left": 0, "center": 0.5, "right": 1}[s[6]]
            boxes.append((left, s[2] - s[5] / 2, left + wide, s[2] + s[5] / 2))
    assert 8 <= len(boxes) < rows + 1
    assert not any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for i, a in enumerate(boxes) for b in boxes[:i])
    for i in range(rows):                                        # every name is found at its point
        assert more.tell(view, (0, i, 0), "en")[0] == names[i]


# -- what a row of the data is --------------------------------------------------------------------------------------------------------- #
def plate(rows):
    labels = np.zeros((30, 14 * rows), np.int32)
    for i in range(rows):
        labels[8:20, 14 * i + 3:14 * i + 11] = 5 * i + 2
    return labels


@pytest.mark.parametrize("kind, shape, cell", [("bar", (4, 3), 7), ("heatmap", (3, 5), 11)])
def test_a_cell_its_row_its_region_and_its_picture_agree(kind, shape, cell):
    values, row = np.arange(1.0, 1 + shape[0] * shape[1]).reshape(shape), cell // shape[1]
    labels = plate(shape[0])
    p = fp.plot(values, kind, image=np.uint8(labels > 0) * 90, regions=labels)
    assert p.pictures["numbers"] == [5 * i + 2 for i in range(shape[0])] and p.rows_of(cell) == [row]
    view, _scene, place = seen(p, (1200, 640), True)
    if kind == "bar":
        x, y, w, h = next(g for _k, g, c in view.frame["hits"] if c == cell)
        chosen = click(view, x + w / 2, y + h / 2)
    else:
        chosen = click(view, view.to_x(place, cell % shape[1] + 1), view.to_y(place, row + 1))
    assert chosen["rows"] == [row] and chosen["numbers"] == [cell + 1] and chosen["pictures"] == [5 * row + 2]
    x, y, w, h = view.last["evidence"]                           # and back: a click on the region chooses all numbers of its row
    em = view.frame["look"].em
    scale = min(w / labels.shape[1], (h - em * 5) / labels.shape[0])
    view.frame = view.last
    assert view.press(x + (14 * row + 7) * scale, y + em * 1.8 + 14 * scale)
    assert view.selection()["cells"] == [[row, c] for c in range(shape[1])]
    pictures = [np.full((9, 9), 20 * i, np.uint8) for i in range(shape[0])]
    view, _scene, _place = seen(fp.plot(values, kind, images=pictures), (1200, 640))
    view.select([cell])
    assert view.selection()["pictures"] == [row]
    with pytest.raises(ValueError):
        fp.plot(values, kind, images=pictures * shape[1])


@pytest.mark.parametrize("kind", ["bar", "radar"])
def test_the_linked_table_of_regions_counts_rows(kind):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui

    import fullseye_view_kinds as kinds
    from fullseye_plot_pane import pane_class
    from fullseye_view_features_pane import pane_class as table_class
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    chart, table = pane_class(QtWidgets, QtGui, QtCore)(), table_class(QtWidgets, QtGui, QtCore)()
    try:
        table.set_content(kinds.pack(plate(3), kind="features"), 1)
        chart.set_content(fp.pack(fp.plot([[1, 2], [3, 4], [5, 6]], kind, image="window:regions")), 1)
        chart.follow(table)
        chart.command("select 4")
        assert table.model.numbers[table.model.selected].tolist() == [7]
        table._row_clicked(2, "set")
        assert chart.marked()["rows"] == [2] and chart.marked()["values"] == [5, 6]
    finally:
        chart.release()
        table.release()
        app.processEvents()


# -- notes about how the data were read ------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("kind", ["bar", "pie"])
def test_notes_about_the_file_stay_with_the_chart(tmp_path, kind):
    path = tmp_path / "a.csv"
    path.write_text("Line 7\nlot,mm\nA,2\nB,3\nC,4\nTotal,9\n", encoding="utf-8")
    p = fp.plot(path, kind, value="mm", names="lot")
    for one in (p, fp.from_item(fp.pack(p)), p.as_kind("treemap")):
        assert len(notes(one, "no rows: 1: Line 7")) == 1 and len(notes(one, "The last row, “Total”, counts")) == 1 and one.values.tolist() == [2, 3, 4, 9]
