# -*- coding: utf-8 -*-
"""The bridges change nothing: value, type and gap come back, and what a form cannot hold is refused or said.

Tables: every type x every place of a gap x every way out and back (CSV, XLSX, pandas, JSON of a result). The expected value is always the input.
"""
import json
import math
import os
import random
import struct
import warnings
from fractions import Fraction

import numpy as np
import pytest

import fullseye as fs

BIG = 2 ** 53 + 1


# ------------------------------------------------------------------ tables ---
def _d(*v, unit="s"):
    return np.array(v, "M8[%s]" % unit)


COLUMNS = {
    "serial numbers": np.array(["0007", "0012", "7", "1e5"]),
    "words that look like others": np.array(["nan", "True", "None", "1_000"]),
    "signs": np.array(["=1+1", " x ", 'a,"b"', "\u90e8\u54c1\u3000\u0416"]),
    "line ends": np.array(["a\nb", "a\rb", "a\r\nb", "\u2028\x85"]),
    "looks like an escape": np.array(["_x0041_", "_x005F_", "_x", "x_x000D_"]),
    "empty texts": np.array(["", "a", "", "b"]),
    "whole": np.array([3, -4, 0, 5]),
    "whole, 53 bits": np.array([2 ** 53, -2 ** 53, 1, 0]),
    "whole, long": np.array([BIG, -BIG, 2 ** 63 - 1, -2 ** 63]),
    "whole, unsigned": np.array([2 ** 64 - 1, 0, BIG, 1], np.uint64),
    "int8": np.array([127, -128, 0, 1], np.int8),
    "uint16": np.array([65535, 0, 3, 1], np.uint16),
    "point": np.array([0.1 + 0.2, 1 / 3, 5e-324, 1.7976931348623157e308]),
    "point, but whole": np.array([1.0, -0.0, 1e20, 2.0 ** 60]),
    "float32": np.array([0.1, 1e-45, 3.4e38, 2], np.float32),
    "yes and no": np.array([True, False, True, True]),
    "all no": np.array([False] * 4),
    "days": _d("2026-12-27", "1999-12-31", "1900-03-01", "2100-02-28"),
    "times": _d("2026-12-27T23:59:59.999", "1970-01-01", "1899-12-31T01:00", "2262-01-01", unit="ms"),
    "times, us": _d("2026-12-27T01:02:03.456789", "1960-01-01", "0044-03-15", "9999-12-31", unit="us"),
    "times, ns": _d("2026-12-27T01:02:03.456789012", "1970-01-01", "2026-12-27", "2000-01-01", unit="ns"),
}
PLACES = {"none": [], "first": [0], "last": [3], "inside": [1, 2], "all": [0, 1, 2, 3]}


def _with_gaps(a, rows):
    if not rows:
        return a
    if a.dtype.kind in "fM":
        a = a.copy()
        a[rows] = np.nan if a.dtype.kind == "f" else "NaT"
        return a
    return np.ma.MaskedArray(a, mask=np.isin(np.arange(len(a)), rows))


def _gone(a):
    return np.ma.getmaskarray(a) if isinstance(a, np.ma.MaskedArray) else np.isnan(a) if a.dtype.kind == "f" else \
        np.isnat(a) if a.dtype.kind == "M" else np.zeros(len(a), bool)


def _the_same(got, want, what=""):
    assert got.dtype.kind == want.dtype.kind and (want.dtype.kind == "U" or got.dtype == want.dtype), (what, got.dtype, want.dtype)
    assert _gone(got).tolist() == _gone(want).tolist(), what
    x, y = np.ma.getdata(got)[~_gone(got)], np.ma.getdata(want)[~_gone(want)]
    assert x.tolist() == y.tolist(), what
    if want.dtype.kind == "f":
        assert np.signbit(x).tolist() == np.signbit(y).tolist(), what


def _csv(t, d):
    fs.table_save(t, os.path.join(d, "t.csv"))
    return fs.table_open(os.path.join(d, "t.csv"))


def _xlsx(t, d):
    pytest.importorskip("openpyxl")
    fs.table_save(t, os.path.join(d, "t.xlsx"))
    return fs.table_open(os.path.join(d, "t.xlsx"))


def _pandas(t, d):
    pytest.importorskip("pandas")
    return fs.table_from_frame(fs.table_frame(t))


def _round(t, d):
    return _pandas(_csv(_pandas(t, d), d), d)


WAYS = {"csv": _csv, "xlsx": _xlsx, "pandas": _pandas, "pandas, csv, pandas": _round}


@pytest.mark.parametrize("way", list(WAYS))
@pytest.mark.parametrize("alone", [True, False])
@pytest.mark.parametrize("place", list(PLACES))
@pytest.mark.parametrize("name", list(COLUMNS))
def test_every_type_comes_back_through_every_form(tmp_path, name, place, alone, way):
    a = _with_gaps(COLUMNS[name], PLACES[place])
    t = {"columns": ["a"], "units": {"a": "mm"}, "a": a, "missing": {"a": [{"reason": "too dark\u2028", "labels": [2 ** 60]}]}, "notes": ["one\ntwo"]}
    if not alone:
        t = {**t, "columns": ["row", "a", "b"], "row": np.arange(4), "b": np.array(["x", "", "y", "z"]), "units": {"row": "1", "a": "mm", "b": "-"}}
    there = np.ma.getdata(a)[~_gone(a)].tolist() if a.dtype.kind in "iu" else []
    if way == "xlsx" and any(abs(v) > 2 ** 53 for v in there):
        with pytest.raises(ValueError, match="2\\*\\*53"):                                    # refused, not rounded
            WAYS[way](t, str(tmp_path))
        return
    got = WAYS[way](t, str(tmp_path))
    assert got["n"] == 4 and got["columns"] == t["columns"] and got["units"] == t["units"] and got["notes"] == t["notes"]
    for n in t["columns"]:
        _the_same(got[n], t[n], n)
    assert [(w["reason"], w["labels"].tolist()) for w in got["missing"]["a"]] == [("too dark\u2028", [2 ** 60])]


@pytest.mark.parametrize("way", list(WAYS))
@pytest.mark.parametrize("name", list(COLUMNS))
def test_an_empty_table_keeps_its_types(tmp_path, name, way):
    got = WAYS[way]({"a": COLUMNS[name][:0], "b": np.zeros(0, bool)}, str(tmp_path))
    assert got["n"] == 0 and got["b"].dtype == bool
    _the_same(got["a"], COLUMNS[name][:0])


@pytest.mark.parametrize("way", list(WAYS))
@pytest.mark.parametrize("gaps", [[0], [1], [3], [2, 3], [0, 1, 2, 3]])
def test_a_row_without_any_value_is_a_row(tmp_path, gaps, way):
    t = {k.replace(",", ""): _with_gaps(COLUMNS[k], gaps) for k in ("point", "whole", "serial numbers", "yes and no", "times")}
    got = WAYS[way](t, str(tmp_path))
    assert got["n"] == 4
    for k in t:
        _the_same(got[k], t[k], k)


@pytest.mark.parametrize("value", ["0007", "", "nan", BIG, 2 ** 80, -5, 0.1 + 0.2, -0.0, 5e-324, True, False, None])
def test_json_of_a_result(value):
    r = fs.result_make({"a": value}, {}, {"a": "1"} if type(value) in (int, float) else {}, part="0007", serial="0012", device="s", pipeline="p",
                       pipeline_version="1", started="2026-12-27T01:02:03.456789+09:00", finished="2026-12-27T02:02:03.456789+09:00")
    back = fs.result_read(fs.result_text(r))
    got = back["items"][0]["value"]
    assert back == r and type(got) is type(value) and got == value and (value != 0 or str(got) == str(value))
    assert (back["part"]["number"], back["part"]["serial"]) == ("0007", "0012") and back["time"]["started"] == "2026-12-27T01:02:03.456789+09:00"


def test_a_gap_of_a_table_is_a_gap_of_a_result():
    a = np.ma.MaskedArray([4, 5], mask=[False, True])
    for k, want in ((0, "OK"), (1, "unknown")):                                               # 1 was the value 0 and passed "max"
        r = fs.result_make({"a": a[k]}, {"a": {"max": 4}}, {"a": "1"}, part="A", device="s", pipeline="p", pipeline_version="1")
        assert r["verdict"] == want


def test_the_reported_tables(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("part,stamp\nA,9007199254740993\nB,\n", encoding="utf-8")
    assert fs.table_open(str(p))["stamp"].tolist() == [BIG, None]
    pd = pytest.importorskip("pandas")
    f = pd.DataFrame({"stamp": pd.array([BIG, None], dtype="Int64")})
    assert fs.table_from_frame(f)["stamp"].tolist() == [BIG, None]
    assert fs.table_frame(fs.table_from_frame(f))["stamp"].dtype == "Int64"


def test_files_of_others(tmp_path):
    """Ordinary files read as before; what a number cannot hold stays text, and a note says so."""
    p = tmp_path / "t.csv"
    p.write_text("a,b,c,d,e,f\n1,0.5,0007,x,1234567890123456789012345,1_0\n2,,12,,5,2\n", encoding="utf-8")
    t = fs.table_open(str(p))
    assert t["a"].tolist() == [1.0, 2.0] and t["a"].dtype == float and t["b"][0] == 0.5 and np.isnan(t["b"][1])
    assert t["c"].tolist() == ["0007", "12"] and t["d"].tolist() == ["x", ""] and t["e"][0] == "1234567890123456789012345" and t["f"][0] == "1_0"
    assert all(any(repr(k) in n for n in t["notes"]) for k in "cef") and not any("'a' has" in n for n in t["notes"])
    p.write_text("a\n0\n0.5\n-0.25\n", encoding="utf-8")
    assert fs.table_open(str(p))["a"].tolist() == [0, 0.5, -0.25]


def test_workbooks_of_others(tmp_path):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("openpyxl")
    path = str(tmp_path / "t.xlsx")
    pd.DataFrame({"a": [1.0, np.nan, 3.0], "s": ["0007", None, "x"], "t": [pd.Timestamp("2026-12-27 09:30"), pd.NaT, pd.NaT], "i": [1, 2, 3],
                  "y": [True, False, True]}).to_excel(path, index=False)
    t = fs.table_open(path)
    assert t["a"][0] == 1 and np.isnan(t["a"][1]) and t["s"].tolist() == ["0007", None, "x"] and t["i"].tolist() == [1, 2, 3] and t["y"].dtype == bool
    assert t["t"][0] == np.datetime64("2026-12-27T09:30") and np.isnat(t["t"][1])
    assert fs.select_rows(t, "t == '2026-12-27 09:30:00'").kept.tolist() == [0]                # as text, as before
    assert fs.select_rows(t, "s == 'x'").kept.tolist() == [2]


@pytest.mark.parametrize("ending", ["csv", "xlsx"])
def test_a_file_that_somebody_changed(tmp_path, ending):
    """Types stay where the new values fit; else the values win and a note says so."""
    xl = pytest.importorskip("openpyxl")
    path = str(tmp_path / ("t." + ending))
    fs.table_save({"i": np.array([1, 2, 3], np.int8), "k": [1, 2, 3], "s": ["a", "", "c"], "y": [True, False, True]}, path)
    new = {"i": 300, "k": 2.5, "s": "0009", "y": "maybe"}
    if ending == "xlsx":
        book = xl.load_workbook(path)
        for c, v in enumerate(new.values(), 1):
            book["table"].cell(4, c, v)
        book["table"].delete_rows(2)
        book.save(path)
    else:
        with open(path, encoding="utf-8", newline="") as f:
            lines = f.read().split("\n")
        lines[-2] = ",".join(map(str, new.values()))
        del lines[-4]
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
    t = fs.table_open(path)
    assert t["i"].tolist() == [2, 300] and t["i"].dtype.kind == "i" and t["k"].tolist() == [2, 2.5] and t["s"].tolist() == ["", "0009"]
    assert t["y"].tolist() == ["False", "maybe"] and any("'k'" in n for n in t["notes"]) and any("'y'" in n for n in t["notes"])


def test_pandas_types_that_a_table_has_not():
    pd = pytest.importorskip("pandas")
    f = pd.DataFrame({"o": pd.Series([True, None], dtype=object), "i": pd.Series([BIG, None], dtype=object), "m": pd.Series([1, "a"], dtype=object),
                      "c": pd.Categorical(["u", None]), "z": pd.to_datetime(["2026-12-27", None]).tz_localize("Asia/Tokyo"),
                      "k": pd.array([BIG, 1], dtype="Int64"), "y": pd.array([True, None], dtype="boolean")})
    f.index = ["p", "q"]
    t = fs.table_from_frame(f)
    assert t["o"].tolist() == [True, None] and t["o"].dtype == bool and t["i"].tolist() == [BIG, None] and t["k"].tolist() == [BIG, 1]
    assert t["y"].tolist() == [True, None] and t["c"].tolist() == ["u", None] and t["m"].tolist() == ["1", "a"]
    assert t["z"].tolist() == ["2026-12-27 00:00:00+09:00", None]
    assert all(any(repr(k) in n for n in t["notes"]) for k in "mcz") and any("index" in n for n in t["notes"])


def test_lists_and_what_is_refused(tmp_path):
    path = str(tmp_path / "t.csv")
    fs.table_save({"a": [1, None, 3], "b": ["x", None, ""], "c": [1, 2.5, None], "d": [1, float("nan"), 3]}, path)
    t = fs.table_open(path)
    assert t["a"].tolist() == [1, None, 3] and t["b"].tolist() == ["x", None, ""] and t["c"].dtype == t["d"].dtype == float
    for bad in ([1, "a"], [BIG, 0.5], [2 ** 64], [2 ** 63, -1], [True, "x"], [1j], ["a\0"], [[1], [2]], [float("inf")]):
        with pytest.raises(ValueError):
            fs.table_save({"a": bad}, path)
    with pytest.raises(ValueError, match="newline"):
        fs.table_save({"columns": ["a"], "units": {"a": "m\nm"}, "a": [1]}, path)
    assert fs.table_open(path)["n"] == 3                                                      # the old file is still there


def test_report_of_a_table_with_gaps(tmp_path):
    t = fs.table_from_frame(pytest.importorskip("pandas").DataFrame({"i": [1, 2]}))
    t = {**t, "i": np.ma.MaskedArray([1, 2], mask=[False, True])}
    from bridge_table import _report_rows
    assert _report_rows(t, "x")[2] == [[1], [None]]


# ------------------------------------------------------------------- judge ---
def _as_in_136(x, nom, tol):
    num = [int(v) if isinstance(v, (int, np.integer)) else float(v) for v in (x, nom, tol)]
    return "ng" if abs(num[0] - num[1]) > num[2] else "ok"


def test_ordinary_numbers_are_judged_as_before():
    rng = random.Random(137)
    seen = {"ok": 0, "ng": 0}
    for _ in range(60000):
        digits = rng.randint(0, 6)
        nom, tol = round(rng.uniform(-1000, 1000), digits), round(rng.uniform(0, 5), digits)
        x = rng.choice([nom + tol, nom - tol, round(nom + tol, digits), round(nom - tol, digits), nom + rng.uniform(-2, 2) * tol, round(nom)])
        x, nom, tol = (int(v) if rng.random() < 0.3 else v for v in (x, nom, tol))
        x = rng.choice([x, np.float64(x), np.float32(x)]) if isinstance(x, float) else rng.choice([x, np.int64(x)])
        got = fs.judge({"a": x}, {"a": {"nominal": nom, "tol": tol}})
        want = _as_in_136(x, nom, tol)
        assert got.status == want, (x, nom, tol)
        if want == "ng":
            v = got.result["violations"][0]
            assert v["limit"] == [float(nom - tol), float(nom + tol)] and all(isinstance(k, float) for k in v["limit"])
        seen[want] += 1
    assert min(seen.values()) > 10000


def test_long_whole_numbers_and_points_are_compared_exactly():
    rng, changed = random.Random(5), 0
    for _ in range(20000):
        base = rng.choice([2 ** 53, 2 ** 60, 10 ** 17, 2 ** 53 - 2, 10 ** 30]) * rng.choice([1, -1])
        x, nom = base + rng.randint(-4, 4), float(base + rng.randint(-4, 4))
        if rng.random() < 0.5:
            x, nom = nom, x
        tol = rng.choice([0, 0.5, 1, 1.5, 2.0, 3])
        if isinstance(x, float) and isinstance(nom, float):
            continue
        want = "ng" if abs(Fraction(x) - Fraction(nom)) > Fraction(tol) else "ok"
        got = fs.judge({"a": x}, {"a": {"nominal": nom, "tol": tol}})
        assert got.status == want, (x, nom, tol)
        json.dumps(got.result)
        changed += want != _as_in_136(x, nom, tol) if max(abs(x), abs(nom)) > 2 ** 53 else 0
    assert changed > 100                                                                      # these were wrong


@pytest.mark.parametrize("value, nominal, tol, want", [(BIG, 2.0 ** 53, 0.5, "NG"), (BIG, 2.0 ** 53, 1, "OK"), (2.0 ** 53, BIG, 0.5, "NG"),
                                                       (2 ** 53 + 2, 1.0, 2.0 ** 53, "NG"), (2 ** 53, -1.0, 2.0 ** 53, "NG"),
                                                       (1.0, 10 ** 400, 0.5, "NG"), (10 ** 400, 10 ** 400, 0.5, "OK")])
def test_nominal_through_a_result(value, nominal, tol, want):
    r = fs.result_make({"a": value}, {"a": {"nominal": nominal, "tol": tol}}, {"a": "1"}, part="A", device="s", pipeline="p", pipeline_version="1")
    back = fs.result_read(fs.result_text(r))
    assert r["verdict"] == back["verdict"] == want and fs.result_table(back)["part_verdict"][0] == want


# --------------------------------------------------------------------- ROS ---
@pytest.mark.parametrize("sliding", [["slide"], ["slide", "slide"], ("slide",) * 3, np.array(["slide", "slide"]), {"slide"}, "slide"])
def test_a_name_that_comes_twice_does_not_change_a_unit(sliding):
    path = {"joints": ["turn", "slide"], "positions": [[90, 125]], "velocities": [[180, 10]], "times": [0], "sliding": sliding}
    p = fs.ros_message(path, "JointTrajectory", frame_id="b", unit="mm", angle="deg")["msg"]["points"][0]
    assert p["positions"] == pytest.approx([math.pi / 2, 0.125]) and p["velocities"] == pytest.approx([math.pi, 0.01])
    with pytest.raises(ValueError, match="angle"):                                            # was not asked for
        fs.ros_message(path, "JointTrajectory", frame_id="b", unit="mm")


def test_paths_that_only_slide_or_only_turn():
    only = {"joints": ["a", "b"], "positions": [[1, 2]], "times": [0]}
    assert fs.ros_message({**only, "sliding": ["b", "a", "a"]}, "JointTrajectory", frame_id="b", unit="m")["msg"]["points"][0]["positions"] == [1, 2]
    assert fs.ros_message(only, "JointTrajectory", frame_id="b", angle="rad")["msg"]["points"][0]["positions"] == [1, 2]
    with pytest.raises(ValueError, match="not there"):
        fs.ros_message({**only, "sliding": "ab"}, "JointTrajectory", frame_id="b", unit="m", angle="rad")


def test_times_of_a_path_come_back():
    t = [0.0, 0.1, 1.1, 4.35, 1234567.891]
    m = fs.ros_message({"joints": ["a"], "positions": [[0]] * 5, "times": t}, "JointTrajectory", frame_id="b", angle="rad")
    assert fs.ros_value(m)["path"]["times"].tolist() == t
    with pytest.raises(ValueError, match="seconds"):
        fs.ros_message({"joints": ["a"], "positions": [[0]], "times": [2.0 ** 31]}, "JointTrajectory", frame_id="b", angle="rad")


@pytest.mark.parametrize("order", [0, 1])
def test_depth_below_zero_is_no_value(order):
    m = fs.ros_message(np.zeros((1, 6)), "Image", frame_id="c", encoding="32FC1", unit="m")
    m["msg"].update(is_bigendian=order, data=struct.pack("<>"[order] + "6f", -0.25, 0.25, 0, math.nan, math.inf, -math.inf))
    v = fs.ros_value(m)
    np.testing.assert_equal(v["depth"], [[np.nan, 0.25, 0, np.nan, np.nan, np.nan]])
    assert len(v["notes"]) == 1 and "1 pixels had a depth below 0" in v["notes"][0]
    m["msg"]["data"] = struct.pack("<>"[order] + "6f", 0, 1, 2, 3, 4, 5)
    v = fs.ros_value(m)
    assert v["depth"].tolist() == [[0, 1, 2, 3, 4, 5]] and v["notes"] == []


def _cloud(*fields):
    at, out, data = 0, [], b""
    for name, values in (("x", [1]), ("y", [2]), ("z", [3])) + fields:
        out.append({"name": name, "offset": at, "datatype": 7, "count": len(values)})
        data += struct.pack("<%df" % len(values), *values)
        at += 4 * len(values)
    return {"type": "sensor_msgs/msg/PointCloud2", "msg": {
        "header": {"frame_id": "c", "stamp": {"sec": 0, "nanosec": 0}}, "height": 1, "width": 1, "point_step": at, "row_step": at,
        "is_bigendian": False, "fields": out, "data": data, "is_dense": True}}


@pytest.mark.parametrize("fields", [(("q_0", [11]), ("q", [22, 33])), (("q", [22, 33]), ("q_0", [11])), (("q", [22, 33]), ("q_1", [11]), ("q__0", [44])),
                                    (("q", [1, 2]), ("q_", [3, 4]), ("q_0", [5]))])
def test_no_field_of_a_cloud_is_lost(fields):
    v = fs.ros_value(_cloud(*fields))
    assert sorted(float(a[0]) for a in v["cloud"]["attributes"].values()) == sorted(x for _, f in fields for x in f)
    for name, f in fields:
        if len(f) == 1:
            assert v["cloud"]["attributes"][name].tolist() == f
    assert len(v["notes"]) == sum(len(f) > 1 for _, f in fields) and "another field" in v["notes"][0]


def test_plain_fields_keep_their_names():
    v = fs.ros_value(_cloud(("q", [22, 33]), ("ring", [4])))
    assert sorted(v["cloud"]["attributes"]) == ["q_0", "q_1", "ring"] and v["notes"] == []
    with pytest.raises(ValueError, match="twice"):
        fs.ros_value(_cloud(("q", [1, 2]), ("q", [3, 4])))


@pytest.mark.parametrize("sec, nanosec, right", [(2, 10 ** 9 - 1, True), (0, 0, True), (2 ** 31 - 1, 5, True), (-1, 5, True), (np.int32(3), np.uint32(4), True),
                                                 (2, 10 ** 9, False), (2, -1, False), (2 ** 31, 0, False), (1.5, 0, False), (1, 0.5, False), ("1", 0, False),
                                                 (True, 0, False), (None, 0, False)])
def test_the_time_of_a_message(sec, nanosec, right):
    picture = fs.ros_message(np.ones((1, 1)), "Image", frame_id="c")
    path = fs.ros_message({"joints": ["a"], "positions": [[0]], "times": [0]}, "JointTrajectory", frame_id="b", angle="rad")
    picture["msg"]["header"]["stamp"] = path["msg"]["points"][0]["time_from_start"] = {"sec": sec, "nanosec": nanosec}
    if right:
        assert fs.ros_value(picture)["stamp_ns"] == int(sec) * 10 ** 9 + int(nanosec)
        assert fs.ros_value(path)["path"]["times"][0] == (int(sec) * 10 ** 9 + int(nanosec)) / 1e9
    else:
        for m in (picture, path):
            with pytest.raises(ValueError, match="sec"):
                fs.ros_value(m)


# ---------------------------------------------------------- YOLO, pictures ---
def _ignores(folder, a, b):
    (folder / a).write_text("")
    return (folder / b).exists()


@pytest.mark.parametrize("a, b", [("part.png", "PART.png"), ("\u00e9.png", "e\u0301.png"), ("a/\u00c4.png", "b/\u00e4.jpg"), ("stra\u00dfe.png", "strasse.png")])
def test_every_picture_has_its_own_label_file(tmp_path, a, b):
    mask = np.array([[0, 1], [0, 0]], np.int32)
    sets = [fs.annotation_make(mask, "dent", image=a), fs.annotation_make(mask, "scratch", image=b)]
    stem = [os.path.splitext(v.split("/")[-1])[0] for v in (a, b)]
    if _ignores(tmp_path, *stem):
        with pytest.raises(ValueError, match="share one label file"):
            fs.annotations_write(sets, str(tmp_path / "d"), format="yolo")
        assert os.listdir(tmp_path / "d" / "labels") == []
    else:
        fs.annotations_write(sets, str(tmp_path / "d"), format="yolo")
        assert sorted(v["classes"][0] for v in fs.annotations_read(str(tmp_path / "d"), format="yolo", sizes=(2, 2))) == ["dent", "scratch"]
        assert len(os.listdir(tmp_path / "d" / "labels")) == 2


@pytest.mark.skipif(os.name != "nt", reason="a colon is an ordinary letter elsewhere")
def test_a_colon_is_refused_on_windows(tmp_path):
    with pytest.raises(ValueError, match="Windows"):
        fs.annotations_write(fs.annotation_make(np.ones((2, 2), int), "dent", image="cam:1.png"), str(tmp_path / "d"), format="yolo")


@pytest.mark.parametrize("mode, order", [("I;16", "<"), ("I;16L", "<"), ("I;16B", ">")])
def test_pillow_with_16_bits(mode, order):
    from PIL import Image
    im = Image.frombytes(mode, (2, 1), struct.pack(order + "2H", 32768, 65535))
    assert fs.picture_from(im, top=65535).tolist() == [[32768 / 65535, 1.0]] and fs.picture_from(im).tolist() == [[32768 / 65535, 1.0]]


def test_the_number_of_a_region_is_exact():
    import fullseye_view_pattern as p
    assert p.read("regions %d,%d" % (BIG, BIG)) == [("regions", (BIG,))] and p.read("regions 3, 7.0 1e3") == [("regions", (3, 7, 1000))]
    for bad in ("regions 3.5", "regions nan", "regions x", "regions", "regions 1e999", "regions 1/2"):
        with pytest.raises(ValueError):
            p.read(bad)
    layers = np.array([[[0, 1, 2]]])
    for kind in (np.int64, np.uint64):
        mask = p.mask_of(p.read("regions %d" % BIG), (1, 3), layers, np.array([BIG - 1, BIG], kind))
        assert mask.tolist() == [[False, False, True]]
    with pytest.raises(ValueError, match="no region"):
        p.mask_of(p.read("regions %d" % BIG), (1, 3), layers, np.array([BIG - 1, 5]))


# ------------------------------------------------------------------ sender ---
class Other:
    """The other side, in this process: nothing is sent anywhere."""

    def __init__(self):
        self.o, self.client, self.got = {"password": None, "timeout": 1.0}, None, []

    def deliver(self, text):
        self.client = self
        r = fs.result_read(text)
        self.got.append((r["delivery"]["sequence"], r["id"]))

    def close(self):
        self.client = None


def _sender(folder, other):
    line = fs.ResultSender("mqtt://127.0.0.1:9/r", outbox=folder)
    line._line = other
    return line


def _result(k):
    return fs.result_make({"n": k}, {}, {"n": "1"}, part="A", device="s", pipeline="p", pipeline_version="1")


STEPS = ["store r_", "store r_ late", "store sent", "store sent late", "remove", "rename"]


@pytest.mark.parametrize("lasting", [False, True])
@pytest.mark.parametrize("broken", [(a,) for a in STEPS] + [(a, b) for i, a in enumerate(STEPS) for b in STEPS[i + 1:]] + [tuple(STEPS)], ids="+".join)
def test_no_failed_write_turns_the_numbers_back(tmp_path, monkeypatch, broken, lasting):
    """Every write of the sender fails, once or always, before or after its effect; then a restart. What the sender called lost is sent once more by the
    program, as a program would. No number is used for two results, no result has two numbers, the order is that of the numbers."""
    import bridge_send
    monkeypatch.setattr(bridge_send, "_WAITS", (0.01,))
    other, left = Other(), {b: 10 ** 9 if lasting else 1 for b in broken}
    store, remove, replace = bridge_send.ResultSender._store, os.remove, os.replace

    def fails(step):
        if left.get(step, 0) > 0:
            left[step] -= 1
            return True
        return False

    def bad_store(self, name, text):
        what = "store r_" if name.startswith("r_") else "store sent" if name == "sent.json" else ""
        if what and fails(what):
            raise OSError("no space")
        store(self, name, text)
        if what and fails(what + " late"):
            raise OSError("an error after the file was there")

    def bad_remove(path, *a, **k):
        if os.path.basename(path).startswith(("r_", "sent_")) and fails("remove"):
            raise PermissionError("in use")
        remove(path, *a, **k)

    def bad_replace(a, b, *more, **k):
        if os.path.basename(a).startswith("r_") and fails("rename"):
            raise PermissionError("in use")
        replace(a, b, *more, **k)

    results, again = [_result(k) for k in range(3)], []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with monkeypatch.context() as m:
            m.setattr(bridge_send.ResultSender, "_store", bad_store)
            m.setattr(os, "remove", bad_remove)
            m.setattr(os, "replace", bad_replace)
            line = _sender(tmp_path, other)
            for r in results:
                if line.send(r)["state"] == "lost":
                    again.append(r)
                line.flush(0.3)
            line.close(0.1)
        assert not (broken == ("store sent",) or broken == ("remove",)) or len(other.got) == 3    # one of the two alone holds nothing up
        for _ in range(2):                                                                    # and the restart of a restart
            line = _sender(tmp_path, other)
            for r in again:
                assert line.send(r)["state"] == "stored"
            results.append(_result(9))
            again = []
            assert line.send(results[-1])["state"] == "stored" and line.flush(10)
            line.close()
            assert line.status()["set_aside"] == 0
    numbers = [n for n, _ in other.got]
    assert numbers == sorted(numbers), other.got
    assert len({i for _, i in other.got}) == len(set(other.got)) == len(set(numbers)) == len(results)
    assert sorted(n for n in os.listdir(tmp_path) if n.startswith(("r_", "sent_", "bad_"))) == []


def test_a_mark_that_cannot_be_read_does_not_start_at_one(tmp_path, monkeypatch):
    other = Other()
    with _sender(tmp_path, other) as line:
        line.send(_result(0))
        assert line.flush(10)
    import builtins
    real = open

    def held(path, *a, **k):
        if os.path.basename(str(path)) == "sent.json":
            raise PermissionError("in use")
        return real(path, *a, **k)
    monkeypatch.setattr(builtins, "open", held)
    with pytest.raises(ValueError, match="last number"):
        _sender(tmp_path, other)
    monkeypatch.undo()
    with _sender(tmp_path, other) as line:
        line.send(_result(1))
        assert line.flush(10)
    assert [n for n, _ in other.got] == [1, 2]
