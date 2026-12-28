"""Charts of measured values: the numbers against published examples and against formulas written here, the drawing read back, refusals, Office."""
import csv
import io
import math
import posixpath
import re
import zipfile
from xml.etree import ElementTree

import numpy as np
import pytest

from _view_desk import desk, empty_clipboard  # noqa: F401

import fullseye
import fullseye_plot as fp
from fullseye_plot_draw import View
from fullseye_plot_words import _OWN
from fullseye_view_chart_words import LANGUAGES

# NIST/SEMATECH e-Handbook of Statistical Methods, 6.3.2.2 (individuals), 6.3.2.3 (CUSUM), 6.3.2.4 (EWMA)
FLOW = [49.6, 47.6, 49.9, 51.3, 47.8, 51.2, 52.6, 52.4, 53.6, 52.1]
CUSUM = [324.925, 324.675, 324.725, 324.350, 325.350, 325.225, 324.125, 324.525, 325.225, 324.600,
         324.625, 325.150, 328.325, 327.250, 327.825, 328.500, 326.675, 327.775, 326.875, 328.350]
EWMA = [52.0, 47.0, 53.0, 49.3, 50.1, 47.0, 51.0, 50.1, 51.2, 50.5, 49.6, 47.6, 49.9, 51.3, 47.8, 51.2, 52.6, 52.4, 53.6, 52.1]
Z = [50.60, 49.52, 50.56, 50.18, 50.16, 49.21, 49.75, 49.85, 50.26, 50.33, 50.11, 49.36, 49.52, 50.05, 49.38, 49.92, 50.73, 51.23, 51.94, 51.99]
S_HIGH = [0, 0, 0, 0, .03, 0, 0, 0, 0, 0, 0, 0, 3.01, 4.94, 7.45, 10.63, 11.99, 14.44, 16.00, 19.04]
S_LOW = [0, .01, 0, .33, 0, 0, .56, .72, .17, .25, .31, 0, 0, 0, 0, 0, 0, 0, 0, 0]
rng = np.random.default_rng(11)


def made(kind):
    groups = 10 + 0.03 * np.random.default_rng(4).standard_normal((25, 5))
    groups[17] += 0.07
    if kind in ("xbar_r", "capability"):
        return fp.plot(groups, kind, **({"lsl": 9.9, "usl": 10.08, "target": 10.0} if kind == "capability" else {}))
    values = groups.ravel()[:60].copy()
    values[17] += 0.2
    values[8] = np.nan
    return fp.plot(values, kind, **({"target": 10.0} if kind != "individuals" else {}))


# -- numbers --------------------------------------------------------------------------------- #
def test_individuals_as_in_the_nist_handbook():
    facts = fp.plot(FLOW, "individuals").facts
    assert [round(facts[k], 4) for k in ("centre", "UCL", "LCL")] == [50.81, 55.8041, 45.8159]


def test_cusum_as_in_the_nist_handbook():
    p = fp.plot(CUSUM, "cusum", target=325, sigma=0.635, k=0.5, h=4.1959 / 0.635)
    assert p.facts["k"] == pytest.approx(0.3175) and p.facts["h"] == pytest.approx(4.1959)
    assert np.allclose(p.table["c_plus"], S_HIGH, atol=0.0051) and np.allclose(p.table["c_minus"], S_LOW, atol=0.0051)
    assert [o["number"] for o in p.outside] == list(range(14, 21))                 # the seven groups marked there


def test_ewma_as_in_the_nist_handbook():
    p = fp.plot(EWMA, "ewma", target=50, sigma=2.0539, lam=0.3)
    assert np.allclose(p.table["ewma"], Z, atol=0.0051)
    assert p.facts["UCL"] == pytest.approx(52.5884, abs=1e-4) and p.facts["LCL"] == pytest.approx(47.4115, abs=1.1e-4)


def test_xbar_r_limits_are_three_sigma_of_the_mean():
    """The table constants against the integrals that define them."""
    from scipy.integrate import quad
    from scipy.stats import norm
    for n in (2, 5, 9):
        d2 = quad(lambda x: 1 - norm.cdf(x) ** n - norm.sf(x) ** n, -10, 10)[0]
        groups = 5 + rng.standard_normal((30, n))
        p = fp.plot(groups)
        spread = np.mean(groups.max(1) - groups.min(1))
        assert p.kind == "xbar_r"
        assert p.facts["UCL"] - p.facts["centre"] == pytest.approx(3 * spread / d2 / math.sqrt(n), rel=2e-3)
        assert p.facts["centre"] == pytest.approx(sum(groups.ravel()) / groups.size)


def test_capability_by_hand():
    x = 10 + 0.03 * rng.standard_normal((40, 5))
    p = fp.plot(x, "capability", lsl=9.9, usl=10.08)
    v, mean = x.ravel(), x.mean()
    s = math.sqrt(sum((a - mean) ** 2 for a in v) / (v.size - 1))
    within = np.mean(x.max(1) - x.min(1)) / 2.32593                                # d2 for n = 5
    assert p.facts["Ppk"] == pytest.approx(min(10.08 - mean, mean - 9.9) / (3 * s))
    assert p.facts["Pp"] == pytest.approx(0.18 / (6 * s))
    assert p.facts["Cpk"] == pytest.approx(min(10.08 - mean, mean - 9.9) / (3 * within), rel=1e-5)
    low, high = p.facts["Ppk 95 %"]
    assert low < p.facts["Ppk"] < high
    assert sum(p.table["count"]) == 200 and p.facts["outside"] == int(((v < 9.9) | (v > 10.08)).sum())
    bars = p.fig["panels"][0]["marks"][0]                                          # the curve has the area of the bars
    curve = p.fig["panels"][0]["marks"][1]
    assert np.trapezoid(curve["y"], curve["x"]) == pytest.approx(200 * np.diff(bars["edges"])[0], rel=2e-3)


def test_no_bar_holds_good_and_bad_values():
    x = np.r_[np.linspace(0, 1, 101), 0.25, 0.25, 0.75, 0.75]                      # some exactly at the limits: they are good
    p = fp.plot(x, "capability", lsl=0.25, usl=0.75)
    bars = p.fig["panels"][0]["marks"][0]
    bad = (x < 0.25) | (x > 0.75)
    assert 0.25 in bars["edges"] and 0.75 in bars["edges"]
    for i in range(bars["y"].size):
        kinds = set(bad[bars["of"] == i].tolist())
        assert len(kinds) <= 1 and (not kinds or kinds.pop() == bool(bars["flags"][i]))
    assert {o["row"] for o in p.outside} == set(np.nonzero(bad)[0].tolist())


def slow_rules(z):
    """The eight tests of Nelson, written out for one point after the other."""
    out = []
    for i in range(len(z)):
        def last(n, z=z, i=i):
            return z[i - n + 1:i + 1] if i + 1 >= n else None
        found = set()
        w = last(9)
        if w is not None and (all(v > 0 for v in w) or all(v < 0 for v in w)):
            found.add(8)
        w = last(6)
        if w is not None and (all(b > a for a, b in zip(w, w[1:])) or all(b < a for a, b in zip(w, w[1:]))):
            found.add(16)
        w = last(14)
        if w is not None and all((b - a) * (c - b) < 0 for a, b, c in zip(w, w[1:], w[2:])):
            found.add(32)
        for need, n, far, bit in ((2, 3, 2, 64), (4, 5, 1, 128)):
            w = last(n)
            if w is not None and any(side * z[i] > far and sum(side * v > far for v in w) >= need for side in (1, -1)):
                found.add(bit)
        w = last(15)
        if w is not None and all(abs(v) < 1 for v in w):
            found.add(256)
        w = last(8)
        if w is not None and all(abs(v) > 1 for v in w):
            found.add(512)
        out.append(sum(found))
    return out


def test_run_rules_against_a_slow_version():
    seen = 0
    for seed in range(60):
        r = np.random.default_rng(seed)
        z = r.standard_normal(80) * (0.4, 1, 2)[seed % 3] + (0, 0.8)[seed % 2]
        z[20:36] = (-1.0) ** np.arange(16) * (0.3 + 0.01 * np.arange(16)) if seed % 5 == 0 else z[20:36]
        bits = fp.run_rules(z, 0.0, 1.0, "nelson")
        assert bits.tolist() == slow_rules(z.tolist())
        seen |= int(np.bitwise_or.reduce(bits))
    assert seen == 8 | 16 | 32 | 64 | 128 | 256 | 512                              # each rule has really been met


def test_baseline_and_missing_values():
    x = np.r_[rng.standard_normal(30), 6 + rng.standard_normal(30)]
    x[[4, 40]] = np.nan
    p = fp.plot(x, "individuals", baseline=30)
    first = x[:30][np.isfinite(x[:30])]
    assert p.facts["centre"] == pytest.approx(first.mean())
    steps = [abs(b - a) for a, b in zip(x[:29], x[1:30]) if not math.isnan(b - a)]
    assert p.facts["sigma"] == pytest.approx(np.mean(steps) / 1.128)
    assert p.table["value"][4] is None and p.table["moving_range"][5] is None
    assert "5, 41" in p.notes[0]
    marked = {o["number"] for o in p.outside if o["panel"] == "value"}
    assert len(marked & set(range(31, 61))) > 20
    q = fp.plot(np.where(np.arange(50).reshape(10, 5) == 12, np.nan, rng.standard_normal((10, 5))), "xbar_r")
    assert q.table["xbar"][2] is None and any("no. 3" in n for n in q.notes)


# -- refusals and notes ------------------------------------------------------------------------ #
@pytest.mark.parametrize("data, more, word", [
    ([], {}, "empty"), ([1.0], {}, "at least 2"), ([3.0] * 9, {}, "all equal"), ([np.nan] * 5, {}, "no finite"), ([1, np.inf, 2], {}, "infinite"),
    (["a", "b"], {}, "numbers"), ([True, False, True], {}, "numbers"), ([1, 2, 3], {"kind": "pie3d"}, "one of"),
    ([1, 2, 3, 4], {"kind": "xbar_r"}, "subgroup"), ([1, 2, 3, 4, 5], {"kind": "xbar_r", "subgroup": 2}, "divide"),
    ([[1, 1], [2, 2], [3, 3]], {}, "equal values"), ([1, 2, 3], {"lam": 0.2}, "belongs to ewma"), ([1, 2, 3], {"rules": "mine"}, "rules is"),
    ([1, 2, 3], {"kind": "capability", "lsl": 5, "usl": 4}, "below usl"), ([1, 2, 3], {"baseline": 9}, "baseline"), ([1, 2, 3], {"sigma": 0}, "positive"),
    (np.zeros((200, 300)), {}, "look like a picture"), ([1, 2, 3], {"names": ["a"]}, "names"), ({"a": [1, 2], "b": [3, 4]}, {}, "which column")])
def test_what_cannot_be_drawn_is_refused_with_a_sentence(data, more, word):
    with pytest.raises(ValueError, match=word):
        fp.plot(data, **more)


def test_notes_say_what_a_reader_has_to_know():
    assert any("only 10 points" in n for n in fp.plot(FLOW, "individuals").notes)
    assert any("Specification limits are not drawn" in n for n in fp.plot(FLOW, "individuals", lsl=1).notes)
    assert any("Cpk needs" in n for n in fp.plot(FLOW, "capability", usl=60).notes)
    assert any("mean of these values" in n for n in fp.plot(FLOW, "ewma").notes)
    assert "Cpk" not in fp.plot(FLOW, "capability", usl=60).facts


def test_every_word_has_all_languages():
    for key, row in _OWN.items():
        assert set(row) == set(LANGUAGES) and all(row.values()), key
        assert {t.count("%s") for t in row.values()} == {key.count("%s")}, key
    for bit, text in fp.REASONS.items():
        assert text in _OWN, bit


def test_a_table_with_columns():
    pandas = pytest.importorskip("pandas")
    rows = [{"lot": "L%d" % i, "mm": v} for i, v in enumerate(FLOW)]
    one, two, three = (fp.plot(t, "individuals", value="mm", names="lot") for t in (rows, pandas.DataFrame(rows), {k: [r[k] for r in rows] for k in rows[0]}))
    assert one.table == two.table == three.table and one.table["name"][3] == "L3" and one.quantity == "mm"


# -- the drawing says the same as the numbers ------------------------------------------------------ #
@pytest.mark.parametrize("kind", ["individuals", "xbar_r", "ewma", "cusum"])
def test_points_of_the_svg_give_the_values_back(kind):
    p = made(kind)
    view = View(p)
    scene = view.whole(1000, 700)
    from fullseye_view_chart_draw import to_svg
    root = ElementTree.fromstring(to_svg(scene))
    dots = [(float(e.get("cx")), float(e.get("cy"))) for e in root.iter("{http://www.w3.org/2000/svg}circle")]
    diamonds = [np.array([[float(v) for v in q.split(",")] for q in e.get("points").split()]).mean(0) for e in root.iter("{http://www.w3.org/2000/svg}polygon")]
    for place in view.last["panels"]:
        x, y, w, h = place["box"]
        for number, mark in enumerate(m for m in p.fig["panels"][place["panel"]]["marks"] if m["shape"] == "points" and m["name"] != "sum below"):
            inside = [(a, b) for a, b in [*dots, *diamonds] if x <= a <= x + w and y <= b <= y + h]
            found = {round(View.from_x(place, a)): View.from_y(place, b) for a, b in inside}
            unit = (place["y"][1] - place["y"][0]) / h                             # one pixel; the SVG has two decimals
            wanted = {i + 1: v for i, v in enumerate(mark["y"]) if math.isfinite(v)}
            if kind != "cusum":
                assert set(found) == set(wanted)
            for i in set(found) & set(wanted) if kind == "cusum" else wanted:
                if kind != "cusum" or not mark["flags"][i - 1]:
                    assert found[i] == pytest.approx(wanted[i], abs=0.03 * unit)


def test_limits_and_bars_in_the_pixels():
    p = made("capability")
    view = View(p)
    scene = view.whole(1000, 700)
    from fullseye_view_chart_draw import to_pillow
    pixels = np.asarray(to_pillow(scene).convert("RGB")).astype(int)
    place = view.last["panels"][0]
    x, y, w, h = place["box"]
    row = pixels[int(y + 3)]                                                       # above the bars: only the limits are red
    red = np.nonzero((row[:, 0] > 150) & (row[:, 1] < 110) & (row[:, 2] < 90))[0]
    red = red[(red > x) & (red < x + w)]
    groups = np.split(red, np.nonzero(np.diff(red) > 2)[0] + 1)
    found = [View.from_x(place, g.mean() + 0.5) for g in groups]
    one = (place["x"][1] - place["x"][0]) / w
    assert found == pytest.approx([9.9, 10.08], abs=1.0 * one)
    bars = p.fig["panels"][0]["marks"][0]
    rects = [s for s in scene if s[0] == "rect" and s[5] == view.last["look"].curves[0]]
    heights = [round(View.from_y(place, s[2]), 6) for s in rects]
    assert heights == [c for c, f in zip(bars["y"].tolist(), bars["flags"]) if c and not f]


@pytest.mark.parametrize("kind", fp.CONTROL)
@pytest.mark.parametrize("lang", ["en", "ja", "de"])
def test_no_text_lies_on_another(kind, lang):
    from fullseye_view_chart_draw import pillow_width
    measure = pillow_width(lang)
    for size in ((960, 600), (640, 440)):
        scene = made(kind).scene(*size, lang=lang)
        boxes = []
        for _k, x, y, text, _c, em, align, bold, turn in (s for s in scene if s[0] == "text"):
            wide = measure(text, em, bold)
            left = x - {"left": 0, "center": wide / 2, "right": wide}[align]
            boxes.append((x - em / 2, y - wide / 2, x + em / 2, y + wide / 2, text) if turn else (left, y - em * 0.42, left + wide, y + em * 0.42, text))
        for i, a in enumerate(boxes):
            assert a[0] >= -1 and a[2] <= size[0] + 1 and a[1] >= -1 and a[3] <= size[1] + 1, a
            for b in boxes[i + 1:]:
                assert not (a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1), (a, b)


def test_csv_holds_the_numbers_and_no_formula():
    p = fp.plot(FLOW, "individuals", names=["=1+1"] + ["b"] * 9)
    rows = list(csv.DictReader(io.StringIO(p.csv())))
    assert [float(r["value"]) for r in rows] == FLOW and rows[0]["name"] == "'=1+1"


def test_long_series_keep_their_extremes():
    x = rng.standard_normal(50_000)
    x[31_234] = 9.0
    p = fp.plot(x, "individuals")
    view = View(p)
    scene = view.whole(900, 600)
    assert sum(len(s[1]) for s in scene if s[0] == "line") < 20_000
    assert 31_234 in [o["row"] for o in p.outside]


# -- back to the rows ------------------------------------------------------------------------------- #
def test_a_click_and_a_frame_give_the_rows():
    p = made("xbar_r")
    view = View(p)
    view.whole(1000, 700)
    view.frame = view.last
    place = view.frame["panels"][0]
    at = View.to_x(place, 18), View.to_y(place, p.table["xbar"][17])
    view.press(*at)
    view.release()
    assert view.rows.tolist() == list(range(85, 90))                               # five measurements of subgroup 18
    assert view.selection()["numbers"] == [18]
    view.press(View.to_x(place, 1.5), place["box"][1] + 1)
    view.drag(View.to_x(place, 3.5), place["box"][1] + place["box"][3] - 1)
    view.release()
    assert view.rows.tolist() == list(range(5, 15))
    view.show_kind("capability")                                                    # the same rows in the histogram
    assert view.rows.tolist() == list(range(5, 15)) and view.selection()["numbers"] == list(range(6, 16))
    assert view.do("select marked") and view.do("clear") and view.selection() is None


def test_regions_and_images_belong_to_rows():
    labels = np.zeros((60, 90), np.int32)
    for i in range(6):
        labels[10 + 25 * (i // 3):20 + 25 * (i // 3), 10 + 28 * (i % 3):20 + i + 28 * (i % 3)] = i + 1
    areas = np.bincount(labels.ravel())[1:].astype(float)
    p = fp.plot(areas, "individuals", image=(labels > 0) * 255, regions=labels)
    view = View(p)
    from fullseye_view_chart_model import Look
    view.draw(1200, 700, Look())
    left, top, w, h = view.frame["evidence"]
    em, scale = 12.0, min(w / 90, (h - 60) / 60)
    assert view.region_at(left + 40 * scale, top + em * 1.8 + 12 * scale) == 1
    view.press(left + 40 * scale, top + em * 1.8 + 12 * scale)
    assert view.selection()["values"] == [areas[1]] and view.selection()["pictures"] == [2]
    q = fp.plot(FLOW, "individuals", images=[np.full((9, 9), i, np.uint8) for i in range(10)])
    assert View(q).picture_places([3, 4]) == [3, 4]
    with pytest.raises(ValueError, match="6 regions for 10 rows"):
        fp.plot(FLOW, "individuals", image=labels, regions=labels)


# -- window ------------------------------------------------------------------------------------------- #
def test_the_window(monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    import _demo_chart as demo
    from PySide6 import QtCore, QtGui, QtWidgets

    import fullseye_plot_pane as panes
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test"])
    pane = panes.pane_class(QtWidgets, QtGui, QtCore)()
    p = made("individuals")
    pane.set_content(fp.pack(p), 1)
    window = demo.host(pane, 900, 640)
    window.grab()
    told = []
    pane.selected.connect(told.append)
    place = pane.seen.frame["panels"][0]
    demo.mouse(pane.canvas, QtCore.QEvent.Type.MouseButtonPress, View.to_x(place, 18), View.to_y(place, p.values[17]))
    demo.mouse(pane.canvas, QtCore.QEvent.Type.MouseButtonRelease, View.to_x(place, 18), View.to_y(place, p.values[17]))
    assert told[-1]["rows"] == [17] == pane.marked()["rows"] and "no. 18" in window.line.text()
    for kind in fp.CONTROL[2:]:
        pane.show_kind(kind)
        assert np.ptp(np.asarray(pane.grab().toImage().constBits())) > 0 and pane.describe()["view"] == kind and pane.marked()["rows"] == [17]
    assert "xbar_r needs" not in window.line.text()
    pane.show_kind("individuals")
    pane.set_view(area="5,20")
    assert pane.view()["zoom"] > 1
    pane.set_content(fp.pack(p), 2)
    assert pane.marked()["rows"] == [17]                                           # the same values again
    pane.release()
    window.close()
    app.processEvents()


def test_show_takes_a_plot_or_values():
    from fullseye_view_kinds import pack
    item = pack(fullseye.plot(FLOW, "individuals", unit="l/min"))
    assert item["kind"] == "plot" and fp.from_item(item).table == fp.plot(FLOW, "individuals").table
    assert pack(FLOW, kind="cusum", target=50)["meta"]["plot"] == "cusum"
    assert pack(np.zeros((9, 9)))["kind"] == "picture" and pack([1.0, 2.0, 3.0])["kind"] == "graph"


# -- Office ------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("ending", [".xlsx", ".docx", ".pptx"])
def test_office_files_hold_real_charts_with_their_numbers(tmp_path, ending):
    openpyxl = pytest.importorskip("openpyxl")
    from fullseye_plot_office import write
    plots = [made(k) for k in fp.CONTROL]
    with zipfile.ZipFile(write(tmp_path / ("report" + ending), plots)) as z:
        names = set(z.namelist())
        for name in names:
            if name.endswith((".xml", ".rels")):
                ElementTree.fromstring(z.read(name))
            if name.endswith(".rels"):                                             # every part that is named is there
                folder = posixpath.dirname(posixpath.dirname(name))
                for target in re.findall(r'Target="([^"]+)"', z.read(name).decode()):
                    assert posixpath.normpath(posixpath.join(folder, target)) in names, (name, target)
        charts = sorted(n for n in names if "/charts/chart" in n and n.endswith(".xml"))
        assert len(charts) == 7 and not [n for n in names if n.endswith((".png", ".svg"))]
        for name in charts:
            text = z.read(name).decode()
            if ending == ".xlsx":
                book = openpyxl.load_workbook(tmp_path / "report.xlsx")
            else:
                number = re.search(r"chart(\d+)\.xml", name)[1]
                book = openpyxl.load_workbook(io.BytesIO(z.read("%s/embeddings/chart%s.xlsx" % (name.split("/")[0], number))))
            ranges = re.findall(r"<c:numRef><c:f>'([^']+)'!\$([A-Z]+)\$2:\$[A-Z]+\$(\d+)</c:f><c:numCache>(.*?)</c:numCache>", text)
            assert ranges, name
            for sheet, column, last, cache in ranges:
                cells = [book[sheet]["%s%d" % (column, r)].value for r in range(2, int(last) + 1)]
                seen = {int(i): float(v) for i, v in re.findall(r'<c:pt idx="(\d+)"><c:v>([^<]+)</c:v>', cache)}
                assert {i: float(v) for i, v in enumerate(cells) if v is not None} == seen       # sheet and chart agree


def test_the_edges_of_office_bars_are_those_of_the_chart(tmp_path):
    p = made("capability")
    p.save(tmp_path / "c.xlsx")
    with zipfile.ZipFile(tmp_path / "c.xlsx") as z:
        text = z.read("xl/charts/chart1.xml").decode()
    low, high = (float(re.search(r'<c:valAx><c:axId val="103"/>.*?<c:%s val="([^"]+)"' % k, text)[1]) for k in ("min", "max"))
    bars = int(re.search(r'<c:barChart>.*?<c:val>.*?<c:ptCount val="(\d+)"', text)[1])
    assert (high - low) / bars == pytest.approx(np.diff(p.fig["panels"][0]["marks"][0]["edges"])[0])     # the second axis fits the bars


def test_save_refuses_other_endings(tmp_path):
    with pytest.raises(ValueError, match="has to end in"):
        fp.plot(FLOW).save(tmp_path / "a.gif")
    for ending in (".png", ".svg", ".csv", ".json"):
        assert (tmp_path / ("a" + ending)).samefile(fp.plot(FLOW).save(tmp_path / ("a" + ending)))


# -- the program that holds the windows ------------------------------------------------------------------------ #
def test_the_viewer_opens_changes_and_saves_it(desk, tmp_path):
    import fullseye_view
    answer = fullseye_view.show(made("individuals"), window="limits", title="Bore 3")
    assert answer and "limits" in str(answer)
    done = fullseye_view.windows("do", "limits", what="select marked")
    assert "selected no. 18" in str(done)
    fullseye_view.windows("do", "limits", what="view cusum")
    for ending in ("png", "svg", "csv", "docx"):
        fullseye_view.windows("save", "limits", path=str(tmp_path / ("a." + ending)))
        assert (tmp_path / ("a." + ending)).stat().st_size > 1000
    assert (tmp_path / "a.csv").read_text("utf-8-sig").startswith("number,value,c_plus")
    listed = next(w for w in fullseye_view.windows()["windows"] if w["window"] == answer["window"])
    assert listed["marked"]["numbers"] and "CUSUM" in listed["note"]
    with pytest.raises(ValueError, match="select"):
        fullseye_view.windows("do", "limits", what="select everything")


# -- which points give the limits ------------------------------------------------------------------------------- #
def test_points_left_out_of_the_limits():
    x = 10 + 0.1 * np.random.default_rng(8).standard_normal(40)
    x[[7, 30]] = 12.0, 8.5
    every, some, marked = fp.plot(x, "individuals"), fp.plot(x, "individuals", exclude=[7, 30]), fp.plot(x, "individuals", exclude="marked")
    kept = np.delete(x, [7, 30])
    steps = [abs(x[i] - x[i - 1]) for i in range(1, 40) if not {i, i - 1} & {7, 30}]
    assert some.facts["centre"] == pytest.approx(kept.mean()) and some.facts["sigma"] == pytest.approx(np.mean(steps) / 1.128)
    assert marked.facts == some.facts and marked.table["value"][7] == 12.0 and marked.table["moving_range"][8] == pytest.approx(12 - x[8])
    assert {7, 30} <= {o["row"] for o in marked.outside}                            # they stay in the chart and are judged
    assert any("with the marked points" in n for n in every.notes) and any("Not used for the limits: 8, 31" in n for n in marked.notes)
    assert every.facts["sigma"] > 2 * some.facts["sigma"]
    assert marked.as_kind("cusum").fig["excluded"] == [7, 30] and marked.as_kind("cusum").facts["sigma"] == pytest.approx(some.facts["sigma"])
    assert fp.from_item(fp.pack(marked)).table == marked.table
    groups = 5 + rng.standard_normal((20, 4))
    groups[3] += 9
    p = fp.plot(groups, exclude="marked")
    assert 3 in p.fig["excluded"] and p.facts["centre"] == pytest.approx(np.delete(groups, p.fig["excluded"], 0).mean())
    assert set(range(12, 16)) <= set(p.as_kind("individuals").fig["excluded"])
    for more, text in (({"exclude": [40]}, "from 0 to 39"), ({"kind": "ewma", "exclude": "marked"}, "goes with"), ({"kind": "capability", "exclude": [1]}, "control charts")):
        with pytest.raises(ValueError, match=text):
            fp.plot(x, **{"kind": "individuals", **more})


def test_baseline_counts_in_subgroups_and_in_values():
    p = fp.plot(5 + rng.standard_normal((20, 4)), baseline=10)
    assert p.as_kind("individuals").options["baseline"] == 40 and p.as_kind("individuals").as_kind("xbar_r").table == p.table
    assert p.as_kind("capability").options["baseline"] is None


def test_the_false_alarms_that_the_note_names():
    x = np.random.default_rng(3).standard_normal((3000, 25))
    for rules, said in fp.FALSE_ALARM.items():
        share = np.mean([bool((fp.run_rules(row, 0, 1, rules) | (np.abs(row) > 3)).any()) for row in x])
        assert 100 * share == pytest.approx(said, abs=3)
    assert "about 26 %" in " ".join(fp.plot(x[0], "individuals", rules="nelson").notes)


def test_the_office_file_says_that_the_limits_stay(tmp_path):
    for ending in (".xlsx", ".docx", ".pptx"):
        with zipfile.ZipFile(made("individuals").save(tmp_path / ("a" + ending))) as z:
            place = {".xlsx": "xl/worksheets/sheet1.xml", ".docx": "word/document.xml", ".pptx": "ppt/slides/slide1.xml"}[ending]
            assert b"do not move when a value is changed" in z.read(place)
