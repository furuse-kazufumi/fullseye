"""What the second independent review found in the control charts, the charts of groups and the reading of files. Two inputs for each that the
review did not use; every test failed before the repair."""
import csv
import io
import math
import re
import statistics
import zipfile

import numpy as np
import pytest

import fullseye_plot as fp
from fullseye_plot_draw import View
from fullseye_view_text import table_columns
from spc import spc_capability, spc_ewma


def file(tmp_path, text, name="a.csv"):
    path = tmp_path / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


# -- the reading of files: which lines are rows, names as they stand there, nothing left out without a word ------------------------ #
@pytest.mark.parametrize("text, names, values", [
    ('lot,mm\n"# 7a",40\nB,2\nC,3\n', ["# 7a", "B", "C"], [40, 2, 3]),
    ('lot,mm\n# units:,mm\n# source: gauge, bench 2\n"# source: x",8\n#9,1\nC,3\n', ["# source: x", "#9", "C"], [8, 1, 3])])
def test_a_row_that_begins_with_a_hash_is_a_row(tmp_path, text, names, values):
    p = fp.plot(file(tmp_path, text), "individuals", value="mm", names="lot")
    assert p.table["name"] == names and p.table["value"] == values
    assert p.facts["read"]["skipped"] == (["2: # units:,mm (note)", "3: # source: gauge, bench 2 (note)"] if "units" in text else [])


@pytest.mark.parametrize("ids", [("Press 1", "Press  1"), ("B", " B")])
def test_names_that_differ_in_spaces_are_two(tmp_path, ids):
    p = fp.plot(file(tmp_path, 'g,v\n"%s",1\n"%s",10\n"%s",3\n' % (*ids, ids[0])), "errorbar", value="v", by="g")
    assert p.table["name"] == list(ids) and p.table["mean"] == [2, 10] and any("only in their spaces" in n for n in p.notes)
    again = fp.from_item(fp.pack(p))
    assert again.table["mean"] == [2, 10] == again.as_kind("box").table["mean"]


@pytest.mark.parametrize("data, names", [(b"g,v\n\x90,5\n\x91,9\n\x90,7\n", ["\x90", "\u2018"]), (b"g,v\n\x81-,5\n\x8d-,9\n\x81-,7\n", ["\x81-", "\x8d-"])])
def test_unknown_letters_stay_different_names(tmp_path, data, names):
    path = file(tmp_path, data)
    p = fp.plot(path, "errorbar", value="v", by="g")
    assert p.table["name"] == names == list(dict.fromkeys(table_columns(path)[1][0])) and p.table["mean"] == [6, 9]
    assert "fit no known encoding" in " ".join(p.notes)
    with pytest.raises(ValueError, match="not written in utf-8"):
        fp.plot(path, "errorbar", value="v", by="g", encoding="utf-8")


@pytest.mark.parametrize("last", ['"power cut",', "x9,"])
def test_a_last_row_without_a_value_is_a_missing_value(tmp_path, last):
    p = fp.plot(file(tmp_path, "id,v\n1,4\n2,6\n3,5\n%s\n" % last), "individuals", value="v", names="id")
    assert p.table["value"] == [4, 6, 5, None] and any("Missing" in n for n in p.notes)


@pytest.mark.parametrize("text, said", [("t,v\n1,4\n2,6\n3,5\nEnd of data\n", "5: End of data"), ("t,v\n1,4\n2,6\n\n3,5\nEND,\n", "4: –; 6: END")])
def test_a_line_that_is_left_out_is_said(tmp_path, text, said):
    p = fp.plot(file(tmp_path, text), "individuals", value="v")
    assert p.table["value"] == [4, 6, 5]
    for one in (p, fp.from_item(fp.pack(p)), p.as_kind("ewma")):
        assert [said in n for n in one.notes].count(True) == 1


@pytest.mark.parametrize("names", [["=a", "'=a", "'-b"], ["@x", "'plain", "+y", " z"]])
def test_a_written_csv_is_read_with_the_same_names(tmp_path, names):
    text = fp.plot(range(1, len(names) + 1), "individuals", names=names).csv()
    written = [r["name"] for r in csv.DictReader(io.StringIO(text))]
    assert len(written) == len(names) and not [n for n in written if n[:1] in "=+-@"]
    back = fp.plot(file(tmp_path, text), "individuals", value="value", names="name")
    assert back.table["name"] == names and any("being a formula" in n for n in back.notes)


@pytest.mark.parametrize("column", [["'=a", "=a", "b"], ["'tis", "'=a", "b"]])
def test_an_apostrophe_of_another_writer_stays(tmp_path, column):
    text = "n,v\n" + "".join("%s,%d\n" % (c, i) for i, c in enumerate(column))
    assert fp.plot(file(tmp_path, text), "individuals", value="v", names="n").table["name"] == column


@pytest.mark.parametrize("head", ["a;b;c", "x\ty\tz"])
def test_a_separator_inside_a_quoted_head(tmp_path, head):
    p = fp.plot(file(tmp_path, '"%s",v\nA,3\nB,5\nC,4\n' % head), "individuals", value="v", names=head)
    assert p.table["value"] == [3, 5, 4]


@pytest.mark.parametrize("long", ["measured at the outlet, " * 12, "径" * 230])
def test_long_heads_are_whole(tmp_path, long):
    path = file(tmp_path, 'lot,"%s1","%s2"\nA,1,9\nB,7,2\nC,4,6\n' % (long, long))
    assert fp.plot(path, "individuals", value=long + "2").table["value"] == [9, 2, 6]
    from fullseye_view import pack
    assert len(set(pack(str(path), "table")["meta"]["header"])) >= 2


# -- numbers ------------------------------------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("groups", [[[1, 4], [2, 9], [None, None], [3, 5]], [[None] * 4, [5, 6, 9, 7], [4, 8, 6, 6]]])
def test_an_empty_subgroup_changes_nothing(groups):
    full = [g for g in groups if None not in g]
    a, b = (fp.plot(g, "capability", usl=15).facts for g in (groups, full))
    assert a == b


@pytest.mark.parametrize("offset, sigma, usl", [(2e9, 3e-6, 10), (-5e8, 1e-6, 4)])
def test_capability_far_from_zero(offset, sigma, usl):
    ulp = math.ulp(offset)
    steps = [0, 9, 4, 13, 7, 40]
    x, usl = [offset + s * ulp for s in steps], offset + usl * ulp
    mean, sd = statistics.mean(steps), statistics.stdev(steps)
    room = (usl - offset) / ulp - mean
    f = fp.plot(x, "capability", usl=usl, sigma=sigma).facts
    assert (f["sigma overall"], f["Ppk"], f["Cpk"]) == pytest.approx((sd * ulp, room / (3 * sd), room * ulp / (3 * sigma)), rel=2.3e-10)
    inside = statistics.mean(abs(b - a) for a, b in zip(steps, steps[1:])) * ulp * math.sqrt(math.pi) / 2
    assert spc_capability(x, None, usl, subgroup=1)["cpk"] == pytest.approx(room * ulp / (3 * inside), rel=2.3e-10)


@pytest.mark.parametrize("offset", [3e9, -1e9])
def test_error_bars_far_from_zero(offset):
    steps, ulp = [0, 3, 5, 11, 2], math.ulp(offset)
    p = fp.plot([[offset + s * ulp for s in steps]], "errorbar", error="sem")
    assert p.table["sd"][0] == pytest.approx(statistics.stdev(steps) * ulp, rel=2.3e-10)
    assert p.table["error"][0] == pytest.approx(statistics.stdev(steps) * ulp / math.sqrt(5), rel=2.3e-10)


@pytest.mark.parametrize("target, side", [(1e9, 1), (-4e9, -1)])
def test_ewma_alarm_far_from_zero(target, side):
    ulp = math.ulp(target)
    x = [target + side * 31 * ulp, target, target - side * 2 * ulp]
    sigma = 10 * ulp                                             # the first value is 3.1 sigma away
    p = fp.plot(x, "ewma", target=target, sigma=sigma, lam=0.25)
    assert spc_ewma(x, target, lam=0.25, sigma=sigma)["alarms"] == [0] == [o["row"] for o in p.outside]
    assert p.outside[0]["reasons"] == ["above the upper limit" if side > 0 else "below the lower limit"]
    assert spc_ewma([target + side * 30 * ulp, target], target, lam=0.25, sigma=sigma)["alarms"] == []


@pytest.mark.parametrize("lam", [1e-166, 3e-200])
def test_ewma_with_an_almost_vanishing_weight(lam):
    found = spc_ewma([1.0, 1.0, 1.0], 0.0, lam=lam, sigma=1.0)
    assert found["alarms"] == [] and found["ucl"] == pytest.approx([3 * lam * math.sqrt(i) for i in (1, 2, 3)], rel=1e-9)


@pytest.mark.parametrize("size", [1e-180, 1e-300])
def test_alternating_values_may_be_tiny(size):
    x = np.array([(-1) ** i * size * (1 + i % 3) for i in range(16)])
    assert np.nonzero(fp.run_rules(x, 0.0, size * 9, "nelson") & 32)[0].tolist() == [13, 14, 15]


@pytest.mark.parametrize("x", [[4e307, 4e307, 2e307], [1e308, 5e307]])
def test_shares_of_huge_numbers(x):
    p = fp.plot({"k%d" % i: v for i, v in enumerate(x)}, "pareto")
    assert p.table["cumulative_percent"] == pytest.approx(np.cumsum(np.array(x) / 1e307) / sum(v / 1e307 for v in x) * 100)
    assert p.facts["categories for 80 %"] == 2
    with pytest.raises(ValueError, match="larger than a double"):
        fp.plot({"a": 1.7e308, "b": 1.7e308}, "pareto")


@pytest.mark.parametrize("lsl, usl", [(-1e6, 3.5), (2.5, 1e6)])
def test_a_limit_among_the_values_is_a_border(lsl, usl):
    x = [1, 2, 2.4, 2.5, 2.6, 3, 3.4, 3.5, 3.6, 4, 5]
    p = fp.plot(x, "capability", lsl=lsl, usl=usl, bins=4)
    mark = p.fig["panels"][0]["marks"][0]
    bad = sum(not lsl <= v <= usl for v in x)
    assert mark["y"][mark["flags"] > 0].sum() == p.facts["outside"] == bad
    assert any(abs(e - v) == 0 for e in mark["edges"] for v in (lsl, usl))


@pytest.mark.parametrize("base, gap", [(2.0 ** 33, 1), (0.125, 2)])
def test_limits_close_together_leave_every_bar_a_width(base, gap):
    ulp = math.ulp(base) / 2                                     # below *base*; above it only every second number exists
    x = [base + s * ulp for s in (-100, -60, -10, 60, 100)]
    p = fp.plot(x, "capability", lsl=base - 5 * ulp, usl=base + (gap - 5) * ulp, bins=5)
    mark = p.fig["panels"][0]["marks"][0]
    assert (np.diff(mark["edges"]) > 0).all() and mark["y"].sum() == 5 and np.count_nonzero(mark["y"]) >= 4
    assert mark["y"][mark["flags"] > 0].sum() == 5


@pytest.mark.parametrize("ending", [".xlsx", ".docx", ".pptx"])
@pytest.mark.parametrize("x, line", [([0, 0, 1, 1], {"target": 3.01}), ([5, 5, 9, 9], {"lsl": -7.64}), ([5, 5, 9, 9], {"lsl": -2.12})])
def test_every_line_is_inside_the_office_axis(tmp_path, x, line, ending):
    with zipfile.ZipFile(fp.plot(x, "capability", bins=1, **line).save(tmp_path / ("a" + ending))) as z:
        text = next(z.read(n).decode() for n in z.namelist() if re.search(r"/charts/chart\d+\.xml$", n))
    high, low = map(float, re.search(r'<c:axId val="103"/><c:scaling><c:orientation val="minMax"/><c:max val="([^"]+)"/><c:min val="([^"]+)"/>', text).groups())
    assert all(low <= v <= high for v in line.values())


@pytest.mark.parametrize("values", [np.ma.array([True, False, True], mask=[0, 1, 0]), np.ma.array([1, True, 3], mask=[0, 0, 1], dtype=object)])
def test_masked_true_and_false_are_refused(values):
    with pytest.raises(ValueError, match="no numbers"):
        fp.plot(values, sigma=1)
    assert fp.plot(np.ma.array([1, 9, 3, 4], mask=[0, 1, 0, 0]), sigma=1).table["value"] == [1, None, 3, 4]


@pytest.mark.parametrize("wish", [np.array([1, 3]), np.array([0, 2, 4], np.uint8)])
def test_exclude_may_be_an_array(wish):
    x = [2, 50, 3, 60, 4, 3, 2]
    p = fp.plot(x, exclude=wish)
    assert p.facts == fp.plot(x, exclude=wish.tolist()).facts and fp.from_item(fp.pack(p)).facts == p.facts


@pytest.mark.parametrize("shape", [(1, 3100), (2, 5000)])
def test_a_very_thin_picture_can_be_clicked(shape):
    labels = np.zeros(shape, np.int32)
    labels[:, 5:900], labels[:, 1500:1900], labels[:, 2500:3000] = 1, 2, 3
    view = View(fp.plot([1, 8, 9], image=np.uint8(labels > 0) * 180, regions=labels))
    view.whole(1450, 720, evidence=True)
    view.frame = view.last
    x, y, w, _h = view.frame["evidence"]
    em = view.frame["look"].em
    assert view.region_at(x + w * 1700.5 / shape[1], y + em * 1.8 + 0.4 * w / shape[1]) == 1


# -- a last row with the name of a sum ---------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("last, kind, names", [("Total", "individuals", None), ("合 計:", "capability", "lot"), ("Grand total", "pareto", None), ("소계", "errorbar", None)])
def test_a_last_row_that_is_a_sum_counts_and_the_note_says_so(tmp_path, last, kind, names):
    more = {"by": "lot"} if kind in ("pareto", "errorbar") else {"usl": 30.0} if kind == "capability" else {}
    p = fp.plot(file(tmp_path, "lot,mm\nA,2\nB,3\nC,4\nD,5\n%s,14\n" % last), kind, value="mm", names=names, **more)
    assert p.values.tolist() == [2, 3, 4, 5, 14]
    told = [n for n in p.notes if n.startswith("The last row, “%s”, counts as a value" % last)]
    assert len(told) == 1 and "exclude=" in told[0]
    again = fp.from_item(fp.pack(p))
    assert again.notes.count(told[0]) == 1 and (kind != "individuals" or again.as_kind("ewma").notes.count(told[0]) == 1)
    assert last in "".join(p.notes_in("ja")) and "最後の行" in "".join(p.notes_in("ja"))


@pytest.mark.parametrize("data, o", [
    ({"scratch": 12, "dent": 5, "計": 17}, {"kind": "pareto"}), ({"A": [1, 2, 4], "Total": [3, 4, 8]}, {"kind": "box"}),
    ([4.0, 5, 9], {"names": ["Mon", "Tue", "Sum"]}), ([{"k": "a", "v": 1}, {"k": "b", "v": 3}, {"k": "Summe", "v": 4}], {"value": "v"})])
def test_a_sum_at_the_end_of_other_data(data, o):
    assert sum("The last row" in n for n in fp.plot(data, **o).notes) == 1


@pytest.mark.parametrize("text, o", [
    ("lot,mm\nTotal,2\nB,3\nC,4\n", {}), ("lot,mm\nA,2\nB,3\nTotal,\n", {}), ("lot,mm\nA,2\nB,3\nC,4\nTotal,9\n", {"exclude": [3]}),
    ("lot,mm\nA,2\nB,3\nTotal valve,4\n", {}), ("lot,mm\nA,2\nsum,3\nsum,4\n", {"kind": "errorbar", "by": "lot"})])
def test_no_note_without_a_sum_among_the_values(tmp_path, text, o):
    assert not any("The last row" in n for n in fp.plot(file(tmp_path, text), **{"kind": "individuals", "value": "mm", **o}).notes)
