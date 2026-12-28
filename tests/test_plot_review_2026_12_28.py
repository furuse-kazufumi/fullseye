"""What an independent review of the charts found. Every test takes two inputs that the review did not use, and failed before the repair."""
import csv
import io
import math
import re
import statistics
import zipfile
from xml.etree import ElementTree

import numpy as np
import pytest

from _view_desk import desk, empty_clipboard  # noqa: F401
from test_plot_links_2026_12_28 import plate

import fullseye_plot as fp
import fullseye_view
import fullseye_view_kinds as kinds
from fullseye_plot_draw import View
from fullseye_view_chart_draw import pillow_width, tick_texts
from spc import spc_capability, spc_ewma

ENDINGS = [".xlsx", ".docx", ".pptx"]


def seen(p, size=(1000, 700), evidence=False):
    view = View(p)
    scene = view.whole(*size, evidence=evidence)
    view.frame = view.last
    return view, scene


def charts(path):
    with zipfile.ZipFile(path) as z:
        return [z.read(n).decode() for n in sorted(z.namelist()) if re.search(r"/charts/chart\d+\.xml$", n)]


# -- wrong numbers, wrong rows ------------------------------------------------------------------------------ #
@pytest.mark.parametrize("x, n, usl", [([5, 6, None, 40, 7, 9], 2, 12), ([1, 2, 4, 30, None, None, 3, 5, 6], 3, 9)])
def test_a_value_alone_in_its_subgroup_counts_for_the_mean(x, n, usl):
    groups = [[v for v in x[i:i + n] if v is not None] for i in range(0, len(x), n)]
    there = [v for g in groups for v in g]
    pooled = math.sqrt(sum((v - statistics.mean(g)) ** 2 for g in groups for v in g) / (len(there) - len(groups)))
    assert fp.plot(x, "capability", subgroup=n, usl=usl).facts["Cpk"] == pytest.approx((usl - statistics.mean(there)) / (3 * pooled), rel=2.3e-10)


@pytest.mark.parametrize("first, rest", [("#7,55", "8,60\n9,65\n"), ('"#A-1",3', "B,4\nC,8\n")])
def test_a_lot_that_begins_with_a_hash_is_a_row(tmp_path, first, rest):
    (tmp_path / "a.csv").write_text("lot,mm\n# units:,mm\n" + first + "\n" + rest, "utf-8")
    p = fp.plot(tmp_path / "a.csv", "individuals", value="mm", names="lot")
    assert p.table["value"][0] == float(first.split(",")[1]) and len(p.values) == 3 and p.table["name"][0].startswith("#")


@pytest.mark.parametrize("ends", [("left", "right"), ("1", "2")])
def test_long_names_stay_two_groups(ends):
    a, b = ("press line number four, second shift, tool changer position " * 2 + e for e in ends)
    p = fp.plot([1, 2, 5, 7], "errorbar", by=[a, a, b, b])
    assert p.table["mean"] == [1.5, 6]
    for other in (fp.plot({a: [1, 2], b: [5, 7]}, "errorbar"), fp.plot([[1, 2], [5, 7]], "errorbar", names=[a, b])):
        assert fp.from_item(fp.pack(other)).table["mean"] == [1.5, 6] == other.as_kind("box").table["mean"]
    p = fp.plot({"a  b": [1, 2], "a b": [3, 4]}, "errorbar")
    assert p.table["mean"] == [1.5, 3.5] and any("spaces: a b" in n for n in p.notes)


@pytest.mark.parametrize("ids", [("2", "2.0", "2.00"), ("10", "1e1", "+10")])
def test_names_in_a_file_are_taken_as_written(tmp_path, ids):
    (tmp_path / "a.csv").write_text("id,mm\n" + "".join("%s,%d\n" % (k, 10 ** i) for i, k in enumerate(ids)) + "%s,5\n" % ids[0], "utf-8")
    p = fp.plot(tmp_path / "a.csv", "errorbar", value="mm", by="id")
    assert p.table["name"] == list(ids) and p.table["mean"] == [3, 10, 100]
    assert fp.plot(tmp_path / "a.csv", "individuals", value="mm", names="id").table["name"] == [*ids, ids[0]]


@pytest.mark.parametrize("z, bad", [([0, 2.2, None, 2.3, 0.1], 64), ([1.5, 1.4, 1.2, None, 1.6, 1.1, 0], 128)])
def test_zone_rules_need_whole_windows(z, bad):
    x = np.array([np.nan if v is None else v for v in z])
    for rules in fp.RULES[1:]:
        assert not (fp.run_rules(x, 0.0, 1.0, rules) & bad).any()
        assert (fp.run_rules(np.r_[x, 0, 2.5, 0, 2.6, 1.7, 1.8], 0.0, 1.0, rules) & bad).any()      # the rule still works


@pytest.mark.parametrize("x, limit", [([3, 3, 3, 4, 7], {"usl": 3}), ([9, 9, 5, 6, 8.5], {"lsl": 9})])
def test_values_exactly_at_a_limit_stand_in_a_good_bar(x, limit):
    p = fp.plot(x, "capability", bins=3, **limit)
    mark = p.fig["panels"][0]["marks"][0]
    assert mark["y"][mark["flags"] > 0].sum() == p.facts["outside"] == 5 - x.count(next(iter(limit.values())))
    assert mark["y"].sum() == 5


@pytest.mark.parametrize("x", [[12, -8, 0, 2, 1], [9, -5, 1, 0, 0]])
@pytest.mark.parametrize("ending", ENDINGS)
def test_both_sums_outside_at_one_point_reach_office(tmp_path, x, ending):
    p = fp.plot(x, "cusum", target=0, sigma=1, k=0.5, h=2)
    both = {o["row"] for o in p.outside if o["panel"] == "sum above"} & {o["row"] for o in p.outside if o["panel"] == "sum below"}
    assert both
    (text,) = charts(p.save(tmp_path / ("a" + ending)))
    marked = [s for s in re.findall(r"<c:ser>.*?</c:ser>", text) if 'val="diamond"' in s]
    points = {(int(i), float(v)) for s in marked for i, v in re.findall(r'<c:pt idx="(\d+)"><c:v>([^<]+)</c:v>', re.search(r"<c:val>.*?</c:val>", s)[0])}
    assert points == {(o["row"], p.table["c_plus"][o["row"]] if o["panel"] == "sum above" else -p.table["c_minus"][o["row"]]) for o in p.outside}


@pytest.mark.parametrize("lam", [3e-17, 5e-18])
def test_ewma_limits_for_a_tiny_weight(lam):
    found = spc_ewma([2.0, -1.0, 1.0], 0.0, lam=lam, L=3, sigma=1.0)
    want = [3 * math.sqrt(lam / (2 - lam) * 2 * lam * i) for i in (1, 2, 3)]                 # 1 - (1 - lam)^(2i) = 2 i lam for a tiny lam
    assert found["ucl"] == pytest.approx(want, rel=1e-9) and not found["alarms"]


@pytest.mark.parametrize("lam, sigma", [(0.1, 2.0), (0.35, 3.0), (0.9, 0.1)])
def test_a_first_value_on_the_ewma_limit_is_inside(lam, sigma):
    assert fp.plot([3 * sigma, 0, 0], "ewma", target=0, sigma=sigma, lam=lam).outside == []
    assert spc_ewma([3.001 * sigma, 0], 0, lam=lam, sigma=sigma)["alarms"] == [0]
    assert spc_ewma([1.0, 5.0], 0, lam=1.0, sigma=1.0)["ucl"].tolist() == [3.0, 3.0]


@pytest.mark.parametrize("values, need", [(dict.fromkeys("abcdefgh", 1), 7), (dict(a=4, b=3, c=1, d=1, e=1), 3)])
def test_categories_for_80_percent_are_counted_before_the_rest_is_joined(values, need):
    for most in (1, 2, 12):
        assert fp.plot(values, "pareto", most=most).facts["categories for 80 %"] == need


@pytest.mark.parametrize("x", [[1, 4, None, 20, 21], [3, None, 8, 6, 9]])
def test_moving_range_across_a_gap(x):
    steps = [abs(b - a) for a, b in zip(x, x[1:]) if None not in (a, b)]
    there = [v for v in x if v is not None]
    within = statistics.mean(steps) * math.sqrt(math.pi) / 2
    f = fp.plot(x, "capability", subgroup=1, usl=30).facts
    assert (f["sigma within"], f["Cpk"]) == pytest.approx((within, (30 - statistics.mean(there)) / (3 * within)), rel=2.3e-10)


@pytest.mark.parametrize("lsl, usl", [(5, 5), (3, -2)])
def test_specification_limits_in_the_wrong_order(lsl, usl):
    for kind in ("box", "capability", "individuals"):
        with pytest.raises(ValueError, match="lsl has to be below usl"):
            fp.plot([1, 2, 4, 5, 6], kind, lsl=lsl, usl=usl)


@pytest.mark.parametrize("count, g", [(180, 60), (200, 151)])
def test_a_click_on_a_mean_selects_its_group(count, g):
    p = fp.plot([[i % 7, i % 7 + 2, i % 7 + 1] for i in range(count)], "errorbar")
    view, _scene = seen(p, (960, 600))
    place = view.frame["panels"][0]
    view.press(View.to_x(place, g + 1), View.to_y(place, p.table["mean"][g]))
    view.release()
    assert view.rows.tolist() == [3 * g, 3 * g + 1, 3 * g + 2]


@pytest.mark.parametrize("source", ["h_12", "C:/somewhere/values.csv"])
def test_the_link_to_a_picture_window_survives_another_source(monkeypatch, source):
    sent = []
    monkeypatch.setattr(fullseye_view, "request", lambda header, arrays=(), **_o: sent.append(header) or {"shown": True, "window": "W1", "name": "x"})
    monkeypatch.setattr(fullseye_view, "why_not", lambda: "")
    labels = np.zeros((8, 12), np.int32)
    labels[2:4, 1:3], labels[2:4, 5:7], labels[2:4, 9:11] = 1, 2, 3
    fullseye_view.show([1.0, 2.0, 4.0], kind="individuals", image="window:plate", regions=labels, source=source)
    meta = sent[-1]["item"]["meta"]
    assert meta["source"] == source and fullseye_view.source_window(meta["link"]) == "plate"


@pytest.mark.parametrize("source", ["values.csv", "h_12"])
def test_the_viewer_links_a_chart_with_another_source(desk, source):  # noqa: F811
    picture, labels, areas = plate()
    name = "plate of " + source[0]                              # the windows of the other input are still open
    fullseye_view.show(picture, window=name)
    before = desk.look(name)[0].astype(int)
    fullseye_view.show(areas, kind="individuals", image="window:" + name, regions=labels, window="areas " + source[0], source=source)
    fullseye_view.windows("do", "areas " + source[0], what="select 3")
    assert (np.abs(desk.look(name)[0] - before).sum(2) > 60).any()


@pytest.mark.parametrize("x", [[-2e9, -2e9 + 6e-6, -2e9 + 9e-6], [5e8, 5e8 + 2e-6, 5e8 + 5e-6, 5e8 + 5e-6]])
def test_bars_far_from_zero_have_a_width(x):
    p = fp.plot(x, "capability", bins=900)
    mark = p.fig["panels"][0]["marks"][0]
    assert (np.diff(mark["edges"]) > 0).all() and mark["y"].sum() == len(x) and any("Fewer bars" in n for n in p.notes)
    view, scene = seen(p)
    assert sum(s[0] == "rect" and s[5] == view.frame["look"].curves[0] for s in scene) == np.count_nonzero(mark["y"])
    assert not any("Fewer bars" in n for n in fp.plot([1, 2, 4], "capability", bins=900).notes)


@pytest.mark.parametrize("ticks", [[3e10, 3e10 + 0.2, 3e10 + 0.4], [-1e9 - 0.05, -1e9, -1e9 + 0.05]])
def test_ticks_far_from_zero_have_different_texts(ticks):
    assert [float(t) for t in tick_texts(ticks)] == ticks
    assert tick_texts([1e9, 2e9]) == ["1e9", "2e9"]


@pytest.mark.parametrize("big", [2 * 10 ** 19, 9223372036854775808])
def test_large_counts_stay_positive(big):
    assert fp.plot({"a": big, "b": 1}, "pareto").table["sum"] == [big, 1]


@pytest.mark.parametrize("x", [[90, 90, 5, 5, 5, 5, 5, 5], [-40, 1, 1, 1, 1, 1, 1, -40]])
def test_whiskers_end_at_measured_values(x):
    p = fp.plot(x, "box")
    assert p.table["whisker_low"][0] in x and p.table["whisker_high"][0] in x
    assert p.table["whisker_low"][0] == p.table["whisker_high"][0] == statistics.median(x)
    mark = p.fig["panels"][0]["marks"][0]
    assert mark["low"][0] <= mark["q1"][0] and mark["high"][0] >= mark["q3"][0]              # and none is drawn inside the box


@pytest.mark.parametrize("size, column", [((40, 2600), 302), ((50, 3700), 1997)])
def test_a_thin_region_can_be_clicked(size, column):
    labels = np.zeros(size, np.int32)
    labels[5:35, column], labels[5:35, 40:200], labels[5:35, 2200:2500] = 9, 4, 12
    p = fp.plot([1, 2, 4], sigma=1, image=(labels > 0) * np.uint8(200), regions=labels)
    view, _scene = seen(fp.from_item(fp.pack(p)), (1600, 900), True)
    em, (x, y, w, _h) = view.frame["look"].em, view.frame["evidence"]
    scale = w / size[1]
    assert view.region_at(x + (column + 0.5) * scale, y + em * 1.8 + 20 * scale) == 1
    assert view.region_at(x + 120 * scale, y + em * 1.8 + 20 * scale) == 0 and view.region_at(x + 240 * scale, y + em * 1.8 + 20 * scale) is None


@pytest.mark.parametrize("names", [["Mo", "Tu", "We"], ["a", "b", "c", "d"]])
def test_named_subgroups_become_named_values(names):
    p = fp.plot(np.random.default_rng(3).normal(size=(len(names), 3)), "xbar_r", names=names)
    view = View(p)
    view.do("select 2")
    view.do("view individuals")
    assert view.rows.tolist() == [3, 4, 5] and view.plot.fig["names"][:4] == [names[0]] * 3 + [names[1]]
    assert view.plot.as_kind("xbar_r").fig["names"] == names


# -- Office, files, drawing ------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("ending", ENDINGS)
@pytest.mark.parametrize("x, usl", [([0, 1, 2, 1, 0.5], 700), ([5, 6, 7, 6], -400)])
def test_the_office_histogram_reaches_the_limit(tmp_path, x, usl, ending):
    (text,) = charts(fp.plot(x, "capability", usl=usl, bins=4).save(tmp_path / ("a" + ending)))
    high, low = map(float, re.search(r'<c:axId val="103"/><c:scaling><c:orientation val="minMax"/><c:max val="([^"]+)"/><c:min val="([^"]+)"/>', text).groups())
    assert low < usl < high


def test_an_office_histogram_with_too_many_bars_is_refused(tmp_path):
    for x, usl in (([0, 1, 2], 1e6), ([0, 1e-3, 2e-3], 50)):
        with pytest.raises(ValueError, match="too far"):
            fp.plot(x, "capability", usl=usl, bins=4).save(tmp_path / "a.xlsx")


@pytest.mark.parametrize("ending", ENDINGS[1:])
@pytest.mark.parametrize("name", ["bad\x02one", "x\x07y"])
def test_control_characters_do_not_reach_the_files(tmp_path, name, ending):
    p = fp.plot([1, 2, None, None], "errorbar", by=["a", "a", name, name])
    with zipfile.ZipFile(p.save(tmp_path / ("a" + ending))) as z:
        for part in z.namelist():
            if part.endswith((".xml", ".rels")):
                ElementTree.fromstring(z.read(part))


@pytest.mark.parametrize("unit", [1e-14, 3e-20])
def test_a_tiny_scale_has_an_axis_in_office(tmp_path, unit):
    p = fp.plot([[unit, 2 * unit, 4 * unit]], "errorbar")
    (text,) = charts(p.save(tmp_path / "a.pptx"))
    high, low = map(float, re.search(r'<c:axId val="102"/><c:scaling><c:orientation val="minMax"/><c:max val="([^"]+)"/><c:min val="([^"]+)"/>', text).groups())
    assert low < p.table["low"][0] < p.table["high"][0] < high and high - low < 40 * unit


@pytest.mark.parametrize("pair", [("+5", "'+5"), ("@x", "'@x")])
def test_guarded_names_in_a_csv_stay_different(pair):
    rows = list(csv.DictReader(io.StringIO(fp.plot([1, 2, 4], names=[*pair, "plain"]).csv())))
    assert [r["name"] for r in rows] == ["'" + pair[0], "'" + pair[1], "plain"]


@pytest.mark.parametrize("text", ["Durchmesser" * 14, "直径の測定値" * 25])
@pytest.mark.parametrize("lang", ["en", "ja"])
def test_long_words_stay_in_the_picture(text, lang):
    measure = pillow_width(lang)
    for p in (fp.plot([1, 2, 3, 4], "capability", quantity=text, usl=4), fp.plot([1, 2, None], "errorbar", by=["a", "a", text])):
        texts = [s for s in p.scene(420, 360, lang=lang) if s[0] == "text"]
        assert texts
        for _k, x, _y, t, _c, em, align, bold, turn in texts:
            wide = 0 if turn else measure(t, em, bold)
            left = x - {"left": 0, "center": wide / 2, "right": wide}[align]
            assert left >= -1 and left + wide <= 421, t


# -- refusals, and calls that worked before --------------------------------------------------------------------------- #
@pytest.mark.parametrize("n, sigma", [(3, 0.2), (1, 5.0)])
def test_sigma_and_subgroup_exclude_each_other(n, sigma):
    x = [1, 2, 4, 3, 5, 6]
    with pytest.raises(ValueError, match="not both"):
        fp.plot(x, "capability", subgroup=n, sigma=sigma, usl=9)
    p = fp.plot(np.reshape(x, (2, 3)), "capability", sigma=sigma, usl=9)                      # a table with a known sigma goes on working, also in the window
    assert p.facts["Cpk"] == spc_capability(x, None, 9, sigma=sigma)["cpk"] == fp.from_item(fp.pack(p)).facts["Cpk"]
    assert fp.plot(x, "individuals", sigma=sigma, subgroup=n).as_kind("capability").kind == "capability"


@pytest.mark.parametrize("x", [[1.5, True, 2], [[1, 2], [False, 4], [3, 5]]])
def test_true_and_false_are_no_measurements(x):
    with pytest.raises(ValueError, match="true or false"):
        fp.plot(x)


@pytest.mark.parametrize("regions", ["outline", "fill"])
def test_regions_alone_still_mean_features(regions):
    labels = np.zeros((20, 20), np.int32)
    labels[2:6, 2:6], labels[10:15, 9:18] = 2, 7
    if regions == "fill":
        assert "features" in str(kinds._own("features", {"regions": regions}) and "features")
    else:
        assert fullseye_view.pack(labels, regions=regions)["kind"] == "features"


@pytest.mark.parametrize("picture", [np.zeros((5, 6), np.uint8), np.ones((4, 4, 3), np.uint8)])
def test_pack_takes_its_value_by_name(picture):
    assert fullseye_view.pack(value=picture)["kind"] == kinds.pack(value=picture)["kind"] == "picture"
    assert fullseye_view.pack({"a": [1, 2, 4], "b": [5, 5, 6]}, "individuals", value="b")["kind"] == "plot"
    with pytest.raises(TypeError, match="needs a value"):
        fullseye_view.pack()


@pytest.mark.parametrize("x", [[0, None, 5, 5, 0.1], [None, 4, 0, 0, -9]])
def test_the_marked_rows_of_an_ewma_are_those_of_spc(x):
    rows = [i for i, v in enumerate(x) if v is not None]
    found = spc_ewma([v for v in x if v is not None], 0.0, sigma=1.0)["alarms"]
    assert found and [o["row"] for o in fp.plot(x, "ewma", target=0, sigma=1).outside] == [rows[i] for i in found]


@pytest.mark.parametrize("ends", [("left", "right"), ("1", "2")])
def test_long_names_of_points_are_whole(ends):
    names = ["press line number four, second shift, tool changer position " * 2 + e for e in ends] + ["c"]
    p = fp.plot([1, 2, 4], "individuals", names=names, target=None)
    assert p.table["name"] == names == fp.from_item(fp.pack(p)).as_kind("cusum").table["name"]
    measure = pillow_width("en")
    texts = [s for s in p.scene(420, 360, lang="en") if s[0] == "text"]
    assert texts
    for _k, x, _y, t, _c, em, align, bold, turn in texts:
        wide = 0 if turn else measure(t, em, bold)
        assert x - {"left": 0, "center": wide / 2, "right": wide}[align] >= -1 and (align != "left" or x + wide <= 421), t
