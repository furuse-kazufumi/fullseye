"""Box plot, means with error bars, Pareto chart: numbers against formulas written here, places in the drawing, rows, window, Office."""
import math
import re
import statistics
import zipfile

import numpy as np
import pytest
from _view_desk import desk, empty_clipboard  # noqa: F401

import fullseye
import fullseye_plot as fp
import fullseye_plot_groups as groups
from fullseye_plot_draw import View
from fullseye_view_chart_draw import pillow_width

CASES = ["scratch"] * 9 + ["dent"] * 5 + ["dirt"] * 5 + ["chip"] * 2 + ["burr"]


def lines():
    r = np.random.default_rng(6)
    out = {"A": 10 + 0.03 * r.standard_normal(40), "B": 10.02 + 0.05 * r.standard_normal(35), "few": 10 + 0.04 * r.standard_normal(4)}
    out["A"][11] = 10.4
    return out


def made(kind):
    return fp.plot(CASES, "pareto", most=3) if kind == "pareto" else fp.plot({k: v[:12] for k, v in lines().items()} if kind == "errorbar" else lines(), kind, unit="mm")


# -- numbers ------------------------------------------------------------------------------------- #
def test_box_by_hand():
    data = lines()
    p = fp.plot(data, "box", usl=10.3)
    for g, x in enumerate(data.values()):
        t = p.table
        assert t["n"][g] == x.size and t["mean"][g] == pytest.approx(math.fsum(x) / x.size) and t["median"][g] == pytest.approx(statistics.median(x))
        q = statistics.quantiles(x.tolist(), n=4, method="inclusive")
        assert [t["q1"][g], t["q3"][g]] == pytest.approx([q[0], q[2]])
        if x.size >= 5:
            near = [v for v in x if q[0] - 1.5 * (q[2] - q[0]) <= v <= q[2] + 1.5 * (q[2] - q[0])]
            assert [t["whisker_low"][g], t["whisker_high"][g]] == pytest.approx([min(near), max(near)]) and t["far"][g] == x.size - len(near)
    first = next(o for o in p.outside if o["row"] == 11)
    assert first["reasons"] == ["above USL", "far from the box"] and first["group"] == "A"
    assert any("fewer than 5" in n for n in p.notes)
    assert {75, 76, 77, 78} <= set(p.fig["panels"][0]["marks"][0]["shown"].tolist())       # the small group is drawn value by value


@pytest.mark.parametrize("kind", groups.ERRORS)
def test_error_bars_by_hand(kind):
    x = [4.1, 3.9, 4.4, 4.0, 4.6]
    p = fp.plot([x, [1.0, 2.0, 4.0], [7.0]], "errorbar", error=kind)
    s, n = statistics.stdev(x), 5
    factor = {"sd": 1, "sem": 1 / math.sqrt(n), "ci95": 2.776445 / math.sqrt(n)}[kind]       # t(0.975, 4) of the usual tables
    assert p.table["error"][0] == pytest.approx(s * factor, rel=1e-6) and p.table["error"][2] is None
    assert any("one value has no error bar" in n for n in p.notes)
    assert {"sd": "standard deviation", "sem": "standard error", "ci95": "95 %"}[kind] in p.svg()


def test_pareto_by_hand():
    p = fp.plot(CASES + [None, ""], "pareto")
    assert p.fig["names"] == ["scratch", "dent", "dirt", "chip", "burr"] and p.table["sum"] == [9, 5, 5, 2, 1]       # ties keep their order
    assert p.table["cumulative_percent"] == pytest.approx([100 * v / 22 for v in (9, 14, 19, 21, 22)]) and p.facts["categories for 80 %"] == 3
    assert any("23, 24" in n for n in p.notes) and any("Only 22 cases" in n for n in p.notes)
    q = made("pareto")
    assert q.table["sum"] == [9, 5, 5, 3] and q.rows_of(3) == [19, 20, 21] and any("2 categories" in n for n in q.notes)
    cost = fp.plot({"a": 1.5, "b": 7.25}, "pareto", unit="EUR")
    assert cost.fig["names"] == ["b", "a"] and cost.table["sum"] == [7.25, 1.5]


def test_the_same_groups_from_all_forms():
    pandas = pytest.importorskip("pandas")
    data = lines()
    flat, names = np.concatenate(list(data.values())), [k for k, v in data.items() for _ in v]
    rows = [{"mm": v, "line": n} for v, n in zip(flat.tolist(), names)]
    ways = [fp.plot(data, "box"), fp.plot(flat, "box", by=names), fp.plot(rows, "box", value="mm", by="line"), fp.plot(pandas.DataFrame(rows), "box", value="mm", by="line"),
            fp.plot(list(data.values()), "box", names=list(data))]
    assert all(w.table == ways[0].table for w in ways) and fp.plot(rows, "pareto", by="line").table["cases"] == [40, 35, 4]
    assert fp.from_item(fp.pack(ways[0])).table == ways[0].table and ways[0].as_kind("errorbar").fig["names"] == list(data)
    x = flat.copy()
    x[75:] = np.nan
    p = fp.plot(x, "box", by=names)
    assert p.table["n"] == [40, 35, 0] and any("without a value: few" in n for n in p.notes) and fp.from_item(fp.pack(p)).table == p.table


@pytest.mark.parametrize("data, more, word", [
    ({"a": -1, "b": 2}, {"kind": "pareto"}, "negative"), ({"a": 0}, {"kind": "pareto"}, "sum is 0"), ([1, 2, 3], {"kind": "pareto"}, "one category per case"),
    ([], {"kind": "pareto"}, "one category"), ([[1, 2], [3]], {"kind": "box", "names": ["a", "a"]}, "different name"), ([1, 2], {"kind": "box", "by": ["a"]}, "1 names"),
    ([1, 2], {"kind": "box", "lam": 0.2}, "belongs to ewma"), ([1, 2], {"kind": "box", "baseline": 2}, "belongs to"), ([1, 2], {"kind": "errorbar", "error": "range"}, "error is"),
    ([1, 2, 3], {"kind": "individuals", "by": ["a", "b", "c"]}, "belongs to box"), ([[1, np.inf]], {"kind": "box"}, "infinite"), ({"a": [1, 2], "b": ["x", "y"]}, {"kind": "box"}, "by="),
    (np.zeros((99, 99)), {"kind": "box"}, "look like a picture"), (["a", "b"], {"kind": "pareto", "most": 0}, "most is")])
def test_refusals(data, more, word):
    with pytest.raises(ValueError, match=word):
        fp.plot(data, **more)


# -- the drawing ------------------------------------------------------------------------------------- #
def test_places_in_the_drawing():
    p = made("box")
    view = View(p)
    scene = view.whole(1000, 700)
    place, t = view.last["panels"][0], p.table
    boxes = [s for s in scene if s[0] == "rect" and s[5] == view.last["look"].curves[0]]
    assert len(boxes) == 2                                                                  # none for the small group
    for g, box in enumerate(boxes):
        assert [View.from_y(place, box[2] + box[4]), View.from_y(place, box[2])] == pytest.approx([t["q1"][g], t["q3"][g]])
        assert View.from_x(place, box[1] + box[3] / 2) == pytest.approx(g + 1)
    p = made("pareto")
    view = View(p)
    scene = view.whole(1000, 700)
    place, look = view.last["panels"][0], view.last["look"]
    bars = [s for s in scene if s[0] == "rect" and s[5] in (look.curves[0], look.muted)]
    assert [View.from_y(place, b[2]) for b in bars] == pytest.approx(p.table["sum"]) and all(b[2] + b[4] == pytest.approx(View.to_y(place, 0)) for b in bars)
    hundred = next(s for s in scene if s[0] == "text" and s[3] == "100 %")
    assert View.from_y(place, hundred[2]) == pytest.approx(22)                              # 100 % is the whole sum


@pytest.mark.parametrize("kind", fp.GROUPED)
@pytest.mark.parametrize("lang", ["en", "ja", "de"])
@pytest.mark.parametrize("size", [(960, 600), (420, 360)])
def test_no_text_lies_on_another(kind, lang, size):
    measure = pillow_width(lang)
    long = {"a rather long name of a machine %d" % i: v for i, v in enumerate(lines().values())}
    for p in (made(kind), fp.plot(long, kind) if kind != "pareto" else fp.plot({k: len(v) for k, v in long.items()}, kind)):
        boxes = []
        for _k, x, y, text, _c, em, align, bold, turn in (s for s in p.scene(*size, lang=lang) if s[0] == "text"):
            wide = measure(text, em, bold)
            left = x - {"left": 0, "center": wide / 2, "right": wide}[align]
            boxes.append((x - em / 2, y - wide / 2, x + em / 2, y + wide / 2, text) if turn else (left, y - em * 0.42, left + wide, y + em * 0.42, text))
        for i, a in enumerate(boxes):
            assert a[0] >= -1 and a[2] <= size[0] + 1 and a[1] >= -1 and a[3] <= size[1] + 1, a
            for b in boxes[i + 1:]:
                assert not (a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1), (a, b)


# -- back to the rows ---------------------------------------------------------------------------------- #
def test_clicks_and_frames_give_the_rows():
    p = made("box")
    view = View(p)
    view.whole(1000, 700)
    view.frame = view.last
    place, mark = view.frame["panels"][0], p.fig["panels"][0]["marks"][0]

    def click(x, y):
        view.press(x, y)
        view.release()
        return view.rows.tolist()
    assert click(View.to_x(place, 1), View.to_y(place, 10.4)) == [11]                       # the far value alone
    assert view.selection()["numbers"] == [12] and view.selection()["groups"] == ["A"] and "far" in view.tell(view.at(View.to_x(place, 1), View.to_y(place, 10.4)), "en")[2]
    assert click(View.to_x(place, 2), View.to_y(place, mark["y"][1])) == list(range(40, 75))     # the box: its group
    view.press(View.to_x(place, 1.6), View.to_y(place, 10.04))
    view.drag(View.to_x(place, 2.4), View.to_y(place, 10.0))
    view.release()
    assert view.rows.tolist() == [40 + i for i, v in enumerate(lines()["B"]) if 10.0 <= v <= 10.04]
    view.show_kind("errorbar")
    assert view.rows.size and view.do("select group few") and view.rows.tolist() == [75, 76, 77, 78]
    view.do("select 3")
    assert view.rows.tolist() == [2]
    with pytest.raises(ValueError, match="view: expected box, errorbar"):
        view.show_kind("cusum")
    view = View(made("pareto"))
    view.whole(1000, 700)
    view.frame = view.last
    place = view.frame["panels"][0]
    assert click(View.to_x(place, 4), View.to_y(place, 1)) == [19, 20, 21] and view.at(View.to_x(place, 4), View.to_y(place, 12)) is None


def test_the_window_and_the_strip(desk, tmp_path):  # noqa: F811
    import fullseye_view
    answer = fullseye_view.show(lines(), kind="box", window="lines")
    assert "lines" in str(answer) and "selected" in str(fullseye_view.windows("do", "lines", what="select group few"))
    listed = next(w for w in fullseye_view.windows()["windows"] if w["window"] == answer["window"])
    assert listed["marked"]["value"] == "select 76..79" and listed["marked"]["groups"] == ["few"]
    fullseye_view.windows("do", "lines", what="view errorbar")
    fullseye_view.windows("save", "lines", path=str(tmp_path / "a.svg"))
    assert "confidence" in (tmp_path / "a.svg").read_text("utf-8")
    assert fullseye_view.show(fullseye.plot(CASES, "pareto"), window="faults")
    with pytest.raises(ValueError, match="expected pareto"):
        fullseye_view.windows("do", "faults", what="view box")


def test_a_plot_goes_into_a_small_window():
    from fullseye_view_chart_draw import Scene
    small = made("pareto").scene(300, 220)                                                  # what the small windows of a picture take: {"scene": ...}
    assert isinstance(small, Scene) and small.size == (300, 220) and sum(s[0] == "rect" for s in small) > 4


# -- Office ------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("ending", [".xlsx", ".docx", ".pptx"])
def test_office(tmp_path, ending):
    openpyxl = pytest.importorskip("openpyxl")
    from fullseye_plot_office import write
    plots = [fp.plot(lines(), "box", usl=10.3), made("errorbar"), made("pareto")]
    with zipfile.ZipFile(write(tmp_path / ("a" + ending), plots)) as z:
        texts = [z.read(n).decode() for n in sorted(z.namelist()) if "/charts/chart" in n and n.endswith(".xml")]
    assert len(texts) == 3 and "<c:upDownBars>" in texts[0] and "<c:errBars>" in texts[1] and "<c:barChart>" in texts[2]

    def series(text, title):
        part = next(s for s in re.findall(r"<c:ser>.*?</c:ser>", text) if "<c:v>%s</c:v></c:pt></c:strCache></c:strRef></c:tx>" % title in s)
        return [float(v) for v in re.findall(r"<c:v>([^<]+)</c:v>", re.search(r"<c:(?:val|yVal)>.*?</c:(?:val|yVal)>", part)[0])]
    assert series(texts[0], "25 %") == [v for v, n in zip(plots[0].table["q1"], plots[0].table["n"]) if n >= 5] and series(texts[0], "marked") == [10.4]
    assert series(texts[2], "count") == [9, 5, 5, 3] and series(texts[2], "cumulative %")[-1] == pytest.approx(100)
    plus = re.search(r"<c:plus>.*?</c:plus>", texts[1])[0]
    assert [float(v) for v in re.findall(r"<c:v>([^<]+)</c:v>", plus)] == plots[1].table["error"]
    # the hidden second pair of axes has the scale of the first, else the single values would stand at wrong heights
    for text in texts[:2]:
        scales = {a: (lo, hi) for a, hi, lo in re.findall(r'<c:axId val="(\d+)"/><c:scaling><c:orientation val="minMax"/><c:max val="([^"]+)"/><c:min val="([^"]+)"/>', text)}
        assert scales["102"] == scales["104"] and scales["103"] == ("0.5", "3.5")
    if ending == ".xlsx":
        assert "do not move" in str(list(openpyxl.load_workbook(tmp_path / "a.xlsx")["Chart 1"].iter_rows(max_row=1, values_only=True)))
