"""Charts of a table of numbers: places in the drawing read back, refusals and notes, the way back to the rows, window, Office."""
import io
import math
import re
import zipfile

import numpy as np
import pytest
from _view_desk import desk, empty_clipboard  # noqa: F401

import fullseye
import fullseye_plot as fp
import fullseye_plot_more as more
from fullseye_plot_draw import View
from fullseye_view_chart_draw import pillow_width

TABLE = {"month": ["Jan", "Feb", "Mar", "Apr"], "scratch": [12, 15, 9, 7], "dent": [8, 6, 7, 9], "dirt": [5, 9, 3, 2]}
STEPS = {"stock": 120, "in": 85, "out": -240, "scrap": -12, "back": 90}


def field():
    y, x = np.mgrid[0:18, 0:24]
    return 20 * np.exp(-((x - 8) ** 2 + (y - 7) ** 2) / 30) - 6 * np.exp(-((x - 18) ** 2 + (y - 12) ** 2) / 14)


def made(kind):
    return {
        "bar": lambda: fp.plot(TABLE, "bar", unit="pcs"), "area": lambda: fp.plot(TABLE, "area"), "radar": lambda: fp.plot(TABLE, "radar"),
        "pie": lambda: fp.plot(dict(a=50, b=30, c=15, d=5), "pie"), "treemap": lambda: fp.plot(dict(a=50, b=30, c=15, d=5), "treemap"),
        "waterfall": lambda: fp.plot(STEPS, "waterfall"), "combo": lambda: fp.plot({"m": list("abcd"), "made": [1200, 1350, 1280, 1500], "bad": [2.1, 2.2, 1.5, 1.2]}, "combo", second="bad"),
        "bubble": lambda: fp.plot({"n": list("pqrs"), "w": [1, 2, 3, 4.5], "h": [5, 3, 8, 6], "k": [10, 40, 90, 160], "line": ["A", "B", "A", "B"]}, "bubble", x="w", y="h", value="k", by="line", names="n"),
        "heatmap": lambda: fp.plot(np.arange(12.0).reshape(3, 4), "heatmap"), "contour": lambda: fp.plot(field(), "contour"),
    }[kind]()


def seen(plot, size=(1000, 700)):
    view = View(plot)
    scene = view.whole(*size)
    view.frame = view.last
    return view, scene, view.frame["panels"][0]


# -- places in the drawing ------------------------------------------------------------------------------- #
def test_bars_side_by_side_and_lying():
    p = made("bar")
    view, _scene, place = seen(p)
    hits = view.frame["hits"]
    assert len(hits) == 12
    for _k, (_x, y, _w, h), cell in hits:
        assert View.from_y(place, y) == pytest.approx(p.values[cell]) and View.from_y(place, y + h) == pytest.approx(0, abs=1e-9)
    p = fp.plot({"a long name": 12.4, "b": -3.1}, "bar", horizontal=True)
    view, _scene, place = seen(p)
    ends = [(View.from_x(place, x), View.from_x(place, x + w)) for _k, (x, _y, w, _h), _c in view.frame["hits"]]
    assert ends[0] == pytest.approx((0, 12.4), abs=1e-9) and ends[1] == pytest.approx((-3.1, 0), abs=1e-9)
    assert view.frame["hits"][0][1][1] < view.frame["hits"][1][1][1]                        # the first row is at the top


def test_stacked_bars_by_hand():
    p = fp.plot([[3, -2, 4], [-1, -5, 2]], "bar", stacked=True)
    view, _scene, place = seen(p)
    ends = {c: (View.from_y(place, y + h), View.from_y(place, y)) for _k, (_x, y, _w, h), c in view.frame["hits"]}
    for cell, want in {0: (0, 3), 1: (-2, 0), 2: (3, 7), 3: (-1, 0), 4: (-6, -1), 5: (0, 2)}.items():
        assert ends[cell] == pytest.approx(want, abs=1e-9)
    p = fp.plot([[1, 3], [2, 2]], "bar", stacked="percent")
    view, _scene, place = seen(p)
    tops = [View.from_y(place, y) for _k, (_x, y, _w, _h), _c in view.frame["hits"]]
    assert tops == pytest.approx([25, 100, 50, 100])


def test_areas_radar_and_two_scales():
    p = made("area")
    view, _scene, place = seen(p)
    assert [View.from_y(place, g[1]) for _k, g, _c in sorted(view.frame["hits"], key=lambda h: h[2])] == pytest.approx(np.cumsum(p.fig["cells"], 1).ravel())
    p = made("radar")
    view, _scene, place = seen(p)
    x0, y0, w, _h = place["box"]
    for _k, (x, y, _r), cell in view.frame["hits"]:
        away = math.hypot(x - x0 - w / 2, y - y0 - w / 2) / (w / 2) * place["x"][1]
        assert away == pytest.approx(p.values[cell])
        assert math.atan2(x - x0 - w / 2, y0 + w / 2 - y) % (2 * math.pi) == pytest.approx(cell // 3 * math.pi / 2, abs=1e-9)
    p = made("combo")
    view, _scene, place = seen(p)
    left, right = view.frame["scales"]
    for kind, g, cell in view.frame["hits"]:
        assert View.from_y({**place, "y": left if kind == "rect" else right}, g[1]) == pytest.approx(p.values[cell])
    p = fp.plot({"a": [5, -5, 3], "b": [1, 2, 3]}, "combo")                                 # one goes below 0: both zeros stay at one height
    view = seen(p)[0]
    parts = [-a / (b - a) for a, b in view.frame["scales"]]
    assert parts[0] == pytest.approx(parts[1]) and all(a <= v <= b for (a, b), c in zip(view.frame["scales"], p.fig["cells"].T) for v in c)


def test_pie_waterfall_and_bubbles_by_hand():
    p = made("pie")
    view = seen(p)[0]
    total = sum(_area(g) for _k, g, _c in view.frame["hits"])
    assert [_area(g) / total for _k, g, _c in view.frame["hits"]] == pytest.approx([0.5, 0.3, 0.15, 0.05], abs=1e-4)
    assert p.table["share_percent"] == pytest.approx([50, 30, 15, 5])
    p = made("waterfall")
    view, _scene, place = seen(p)
    ends = [sorted((View.from_y(place, g[1] + g[3]), View.from_y(place, g[1]))) for _k, g, _c in view.frame["hits"]]
    assert np.ravel(ends) == pytest.approx([0, 120, 120, 205, -35, 205, -47, -35, -47, 43], abs=1e-9)
    assert p.facts["sum"] == 43 and p.table["to"] == [120, 205, -35, -47, 43]
    p = made("bubble")
    view, _scene, place = seen(p)
    at = {c: g for _k, g, c in view.frame["hits"]}
    for i, (x, y) in enumerate(zip([1, 2, 3, 4.5], [5, 3, 8, 6])):
        assert (View.from_x(place, at[i][0]), View.from_y(place, at[i][1])) == (pytest.approx(x), pytest.approx(y))
    assert [at[i][2] / at[0][2] for i in range(4)] == pytest.approx([1, 2, 3, 4])           # 16 times the size is 4 times the radius


def _area(points):
    x, y = np.asarray(points).T
    return abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2


def test_tiles_have_the_areas_and_cover_the_place():
    sizes = np.sort(np.random.default_rng(1).lognormal(0, 1, 30))[::-1]
    tiles = np.array(more._squares(sizes, 5, 7, 400, 250))
    assert tiles[:, 2] * tiles[:, 3] == pytest.approx(sizes / sizes.sum() * 100000)
    cover = np.zeros((250, 400), int)
    yy, xx = np.mgrid[0:250, 0:400] + 0.5
    for x, y, w, h in tiles:
        cover += (xx + 5 > x) & (xx + 5 < x + w) & (yy + 7 > y) & (yy + 7 < y + h)
    assert (cover == 1).mean() > 0.999
    assert np.median(np.maximum(tiles[:, 2] / tiles[:, 3], tiles[:, 3] / tiles[:, 2])) < 2


# -- contour lines and heat map ----------------------------------------------------------------------------- #
def test_contour_lines_of_a_plane_and_a_cone():
    y, x = np.mgrid[0:9, 0:12]
    (line,) = more._contour_lines(2.0 * x + y, 9.3)                                          # a plane: exact
    assert 2 * line[:, 0] + line[:, 1] == pytest.approx(9.3)
    y, x = np.mgrid[-30:31, -30:31]
    (line,) = more._contour_lines(np.hypot(x, y), 20.0)
    assert np.abs(np.hypot(*(line - 30).T) - 20).max() < 0.02 and np.array_equal(line[0], line[-1])
    assert _area(line[:-1]) == pytest.approx(math.pi * 400, rel=1e-3)


def test_contour_lines_against_scikit_image():
    measure = pytest.importorskip("skimage.measure")
    z = np.random.default_rng(4).normal(size=(20, 25))
    z = (z[1:, 1:] + z[:-1, 1:] + z[1:, :-1] + z[:-1, :-1]) / 4
    for level in (-0.3, 0.05, 0.4):
        mine = np.concatenate([np.diff(v, axis=0) for v in more._contour_lines(z, level)])
        other = np.concatenate([np.diff(v, axis=0) for v in measure.find_contours(z, level)])
        points = {tuple(np.round(p, 9)) for v in more._contour_lines(z, level) for p in v}
        assert points == {tuple(np.round(p[::-1], 9)) for v in measure.find_contours(z, level) for p in v}
        assert len(mine) == len(other)                                                      # saddles may be joined the other way


def test_missing_corners_have_no_line():
    z = np.add.outer(np.zeros(5), np.arange(6.0))
    z[2, 2] = np.nan
    lines = more._contour_lines(z, 2.5)
    assert len(lines) == 2
    assert all((v[:, 1] <= 1).all() or (v[:, 1] >= 3).all() for v in lines)
    said = fp.plot(z, "contour").notes
    assert said
    assert any("missing" in n.lower() for n in said)


def test_heat_map_colours_and_axes():
    from imgio import apply_cmap
    z = np.arange(12.0).reshape(3, 4)
    p = made("heatmap")
    picture = np.asarray(p.picture(900, 600).convert("RGB"))
    place = seen(p, (900, 600))[2]
    want = np.rint(np.asarray(apply_cmap(z / 11, name="viridis", vmin=0, vmax=1)) * 255)
    for r in range(3):
        for c in range(4):
            x, y = View.to_x(place, c + 0.6), View.to_y(place, r + 0.6)                     # a corner of the cell, away from its number
            assert np.abs(picture[int(y), int(x)].astype(int) - want[r, c]).max() <= 1
    # unequal places and an axis that goes upwards
    p = fp.plot(z, "heatmap", x=[0, 1, 2, 10], y=[5, 6, 8])
    view, _scene, place = seen(p)
    assert View.to_y(place, 8) < View.to_y(place, 5) and place["x"] == pytest.approx((-0.5, 14))
    assert view.at(View.to_x(place, 7), View.to_y(place, 7.5))[1] == 11 and view.at(View.to_x(place, 0.2), View.to_y(place, 5))[1] == 0
    assert view.tell((0, 11, 0), "en")[0] == "y 8 · x 10"
    signed = more._scale_colours(np.array([-2.0, 0.0, 2.0]), -2.0, 5.0).astype(int)
    assert signed[0, 2] > signed[0, 0] and signed[2, 0] > signed[2, 2] and np.ptp(signed[1]) < 5      # blue, pale, red


# -- what is refused, what is said ---------------------------------------------------------------------------- #
@pytest.mark.parametrize("data, more_, message", [
    (dict(a=1, b=-2), dict(kind="pie"), "negative"), (dict(a=0, b=0), dict(kind="pie"), "sum is 0"), (TABLE, dict(kind="pie"), "one column"),
    (list(range(1, 30)), dict(kind="pie"), "too many"), ([[1, -1], [2, 3]], dict(kind="area"), "negative"), ([[1, 2], [2, 3]], dict(kind="radar"), "3 rows"),
    ([[1, -2], [2, 3], [1, 1]], dict(kind="radar"), "negative"), ([[1, -2], [2, 3]], dict(kind="bar", stacked="percent"), "from 0"), ([1, 2, 3], dict(kind="combo"), "second"),
    ([[1, 2], [3, 4]], dict(kind="bar", second="1"), "second"), ([1, 2], dict(kind="bar", usl=3), "usl"), ([1, 2], dict(kind="individuals", stacked=True), "stacked"),
    (np.ones((4, 4)), dict(kind="contour"), "all equal"), (np.ones((2, 2, 2)), dict(kind="heatmap"), "dimensions"), (np.eye(3), dict(kind="heatmap", x=[1, 3, 2]), "growing"),
    ([1, 2, 3], dict(kind="bubble"), "x="), ([[1, 2, -3]], dict(kind="bubble"), "negative"), ([1, float("inf")], dict(kind="bar"), "infinite"), (["a", "b"], dict(kind="bar"), "numbers"),
    (np.ones((3, 20)), dict(kind="bar"), "too many"), ([[1, 2]], dict(kind="bar", series=["a", "a"]), "same name"), ([1, 2], dict(kind="bar", names=["a"]), "1 names for 2"),
    ([float("nan")] * 3, dict(kind="bar"), "finite"), (np.eye(4), dict(kind="contour", levels=0), "levels")])
def test_refusals(data, more_, message):
    with pytest.raises(ValueError, match=message):
        fp.plot(data, **more_)


def test_notes():
    assert any("8 slices" in n for n in fp.plot([1] * 8, "pie").notes) and not made("pie").notes
    assert any("98 %" in n for n in fp.plot([50, 48], "pie", unit="%").notes) and not fp.plot([50, 48], "pie", unit="mm").notes
    assert any("units" in n for n in fp.plot([1, 2, 300], "radar").notes) and any("9 axes" in n for n in fp.plot([1] * 9, "radar").notes)
    assert "rows 2" in fp.plot([1, None, 3], "bar").notes[0] and "rows 2" in fp.plot([1, 0, 3], "treemap").notes[0]
    assert any("Where they cross" in n for n in made("combo").notes)
    assert any("40" in n for n in fp.plot(field(), "contour", levels=[5, 40]).notes)


# -- every kind ------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("kind", more.KINDS)
@pytest.mark.parametrize("lang", ["en", "ja", "de"])
@pytest.mark.parametrize("size", [(960, 600), (420, 360)])
def test_no_text_lies_on_another(kind, lang, size):
    measure = pillow_width(lang)
    names = ["a rather long name of a machine %d" % i for i in range(7)]
    r = np.random.default_rng(2).uniform(1, 90, (7, 1 if kind in ("pie", "treemap", "waterfall") else 2))
    options = dict(x=r[:, 0], y=r[:, 1]) if kind == "bubble" else dict(series=names[:r.shape[1]])
    cases = [made(kind), fp.plot(r[:, 0] if kind == "bubble" else r, kind, names=names, **options)]
    if kind == "bar":
        cases += [fp.plot(r - 40, "bar", names=names, stacked=True), fp.plot(r - 40, "bar", names=names, horizontal=True), fp.plot(r, "bar", names=names, horizontal=True, stacked="percent")]
    for p in cases:
        boxes = []
        for _k, x, y, text, _c, em, align, bold, turn in (s for s in p.scene(*size, lang=lang) if s[0] == "text"):
            wide = measure(text, em, bold)
            left = x - {"left": 0, "center": wide / 2, "right": wide}[align]
            boxes.append((x - em / 2, y - wide / 2, x + em / 2, y + wide / 2, text) if turn else (left, y - em * 0.42, left + wide, y + em * 0.42, text))
        for i, a in enumerate(boxes):
            assert a[0] >= -1 and a[2] <= size[0] + 1 and a[1] >= -1 and a[3] <= size[1] + 1, a
            for b in boxes[i + 1:]:
                assert not (a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1), (a, b)


@pytest.mark.parametrize("kind", more.KINDS)
def test_a_click_gives_the_number_and_the_window_the_same_chart(kind):
    p = made(kind)
    back = fp.from_item(fp.pack(p))
    assert back.svg() == p.svg() and back.csv() == p.csv()
    view, _scene, place = seen(p)
    if kind in ("heatmap", "contour"):
        x, y, cell = View.to_x(place, 3), View.to_y(place, 2), p.fig["cells"].shape[1] + 2
    else:
        shape, g, cell = view.frame["hits"][-1]
        x, y = (g[0] + g[2] / 2, g[1] + g[3] / 2) if shape == "rect" else g[:2] if shape == "dot" else np.mean(g, 0)
    view.press(x, y)
    view.release()
    chosen, columns = view.selection(), p.fig["cells"].shape[1]
    assert view.rows.tolist() == [cell] and chosen["rows"] == [cell // columns] and chosen["cells"] == [[cell // columns, cell % columns]] and chosen["values"] == [p.values[cell]]
    assert view.tell((0, cell, 0), "en") and len(view.draw_over(view.frame["look"], quiet=True)) > 0
    assert "selected no." in view.do("select 1..2") and view.do("select group %s" % p.fig["names"][0]) and view.selection()["rows"] == [0]
    x, y, w, h = place["box"]
    view.press(x + 0.5, y + 0.5)
    view.drag(x + w - 0.5, y + h - 0.5)
    view.release()
    assert view.rows.size == np.isfinite(p.values).sum()
    with pytest.raises(ValueError, match="whole"):
        view.do("zoom 1 2")


def test_the_family_offers_only_what_can_be_drawn():
    assert View(made("bar")).family() == ("bar", "area", "radar") and View(made("waterfall")).family() == ("bar", "area", "waterfall")
    assert View(made("pie")).family() == ("bar", "area", "radar", "pie", "treemap", "waterfall")
    view = View(made("pie"))
    view.do("select 2")
    view.do("view waterfall")
    assert view.plot.kind == "waterfall" and view.rows.tolist() == [1] and view.plot.fig["names"] == list("abcd")
    with pytest.raises(ValueError, match="expected bar, area, waterfall"):
        View(made("waterfall")).do("view pie")


def test_a_frame_in_a_heat_map_and_series():
    p = made("heatmap")
    view, _scene, place = seen(p)
    view.press(View.to_x(place, 1.8), View.to_y(place, 1.2))
    view.drag(View.to_x(place, 3.2), View.to_y(place, 2.1))
    view.release()
    assert view.rows.tolist() == [1, 2, 5, 6]
    view = seen(made("bar"))[0]
    view.do("select series dent")
    assert view.selection()["values"] == [8, 6, 7, 9] and view.selection()["series"] == ["dent"] and view.selection()["rows"] == [0, 1, 2, 3]


def test_pictures_belong_to_the_rows():
    pictures = [np.full((20, 30), v, np.uint8) for v in (10, 90, 170, 250)]
    p = fp.plot(TABLE, "bar", images=pictures)
    view = View(p)
    view.do("select group Mar")
    assert view.selection()["pictures"] == [2] and p.picture(900, 500).size == (900, 500)


def test_the_window(desk, tmp_path):  # noqa: F811
    import fullseye_view
    assert "lowest" in str(fullseye_view.show(field(), kind="contour", window="flat"))
    fullseye_view.windows("do", "flat", what="view heatmap")
    fullseye_view.windows("save", "flat", path=str(tmp_path / "a.svg"))
    assert "Heat map" in (tmp_path / "a.svg").read_text("utf-8")
    fullseye_view.show(fullseye.plot(TABLE, "bar", stacked=True), window="faults")
    assert "(Feb · scratch, Feb · dent, Feb · dirt)" in str(fullseye_view.windows("do", "faults", what="select group Feb"))


# -- Office ------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("ending", [".xlsx", ".docx", ".pptx"])
def test_office(tmp_path, ending):
    openpyxl = pytest.importorskip("openpyxl")
    from fullseye_plot_office import PICTURES, write
    from PIL import Image
    plots = [made(k) for k in more.KINDS]
    with zipfile.ZipFile(write(tmp_path / ("a" + ending), plots)) as z:
        names = z.namelist()
        charts = {int(re.search(r"chart(\d+)\.xml$", n)[1]): z.read(n).decode() for n in names if re.search(r"/charts/chart\d+\.xml$", n)}
        pictures = {int(re.search(r"chart(\d+)\.png$", n)[1]): z.read(n) for n in names if n.endswith(".png")}
        everything = " ".join(z.read(n).decode() for n in names if n.endswith(".xml"))
        if ending != ".xlsx":                                                               # what "Edit data" opens
            book = openpyxl.load_workbook(io.BytesIO(z.read(next(n for n in names if n.endswith("embeddings/chart1.xlsx")))))
            assert [c.value for c in book.active["B"]] == ["scratch", 12, 15, 9, 7]
    at = {k: i for i, k in enumerate(more.KINDS, 1)}
    assert sorted(pictures) == sorted(at[k] for k in PICTURES) and sorted(charts) == sorted(at[k] for k in more.KINDS if k not in PICTURES)
    assert all(Image.open(io.BytesIO(v)).size == (1920, 1200) for v in pictures.values())
    assert everything.count("a picture, not an Office chart") >= 3 and "can be changed here" in everything
    for kind, tag in dict(bar="barChart", area="areaChart", radar="radarChart", pie="pieChart", waterfall="barChart", combo="lineChart", bubble="bubbleChart").items():
        assert "<c:%s>" % tag in charts[at[kind]]

    def series(kind, title):
        part = next(s for s in re.findall(r"<c:ser>.*?</c:ser>", charts[at[kind]]) if "<c:v>%s</c:v></c:pt></c:strCache></c:strRef></c:tx>" % title in s)
        return [float(v) for v in re.findall(r"<c:v>([^<]+)</c:v>", re.search(r"<c:(?:val|yVal)>.*?</c:(?:val|yVal)>", part)[0])]
    assert series("bar", "dent") == [8, 6, 7, 9] and series("combo", "bad") == [2.1, 2.2, 1.5, 1.2] and series("bubble", "B") == [3, 6]
    # the visible ends of the waterfall, put together from the stacked pieces
    pieces = [[float(v) for v in re.findall(r"<c:v>([^<]+)</c:v>", re.search(r"<c:val>.*?</c:val>", s)[0])] for s in re.findall(r"<c:ser>.*?</c:ser>", charts[at["waterfall"]])]
    pieces = np.array(pieces)
    high, low = np.maximum(pieces, 0).sum(0), np.minimum(pieces, 0).sum(0)
    base = pieces[0]
    p = plots[at["waterfall"] - 1]
    for i, (a, b) in enumerate(zip(p.table["from"], p.table["to"])):
        ends = (low[i] if low[i] < 0 else base[i], high[i] if high[i] > 0 else base[i])
        assert ends == pytest.approx((min(a, b), max(a, b)))
    if ending == ".xlsx":
        book = openpyxl.load_workbook(tmp_path / "a.xlsx")
        assert [c.value for c in book["Chart %d" % at["heatmap"]]["C"]] == ["2", 1, 5, 9]


def test_office_bars_that_lie_and_shares(tmp_path):
    p = fp.plot(TABLE, "bar", horizontal=True, stacked="percent")
    with zipfile.ZipFile(p.save(tmp_path / "a.pptx")) as z:
        text = z.read("ppt/charts/chart1.xml").decode()
    assert '<c:barDir val="bar"/><c:grouping val="percentStacked"/>' in text and '<c:orientation val="maxMin"/>' in text and '<c:overlap val="100"/>' in text


@pytest.mark.parametrize("ends", [("left", "right"), ("1", "2")])
def test_long_names_are_whole_and_stay_apart(ends):
    names = ["press line number four, second shift, tool changer position " * 2 + e for e in ends]
    assert fp.from_item(fp.pack(fp.plot([1, 2], "pie", names=names))).table["name"] == names
    assert fp.plot([[1, 2], [3, 4]], "bar", series=names).fig["series"] == names


@pytest.mark.parametrize("ids", [("2", "2.0", "2.00"), ("10", "1e1", "+10")])
def test_names_in_a_file_are_as_written(tmp_path, ids):
    (tmp_path / "a.csv").write_text("id,a,b\n" + "".join("%s,%d,2\n" % (k, i + 1) for i, k in enumerate(ids)), "utf-8")
    assert fp.plot(tmp_path / "a.csv", "bar", names="id", value=["a", "b"]).table["name"] == list(ids)
    assert fp.plot(tmp_path / "a.csv", "bubble", x="a", y="b", value="a", names="id").table["name"] == list(ids)
