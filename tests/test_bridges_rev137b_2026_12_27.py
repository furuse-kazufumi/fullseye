# -*- coding: utf-8 -*-
"""What a bridge wrote or received earlier keeps its meaning: numbers of a sender, names in a cloud, texts of a workbook, types of an older file."""
import itertools
import json
import re
import struct
import warnings
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pytest

import fullseye as fs


# ------------------------------------------------------- the numbers of a sender ---
class Other:
    client, o = None, {"timeout": 1.0, "password": None}

    def __init__(self):
        self.got, self.up = [], True

    def deliver(self, text):
        if not self.up:
            raise ConnectionError("down")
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


def _send(folder, other, *values):
    with _sender(folder, other) as line:
        for k in values:
            line.send(_result(k))
        assert line.flush(10)


DAMAGE = {"cut": lambda b: b[:len(b) // 2], "empty": lambda b: b"", "zeros": lambda b: b"\0" * len(b), "not utf-8": lambda b: b"\xff\xfe" + b,
          "a list": lambda b: b"[]", "a text": lambda b: b'"5"', "no number": lambda b: b'{"confirmed": [], "not_sent": []}', "yes": lambda b: b'{"sequence": true}'}


@pytest.mark.parametrize("how", list(DAMAGE))
@pytest.mark.parametrize("which", [("sent.json",), ("copy_of_sent.json",), ("sent.json", "copy_of_sent.json")], ids="+".join)
def test_a_damaged_mark_never_gives_a_number_twice(tmp_path, which, how):
    other = Other()
    _send(tmp_path, other, 0, 1, 2)
    for name in which:
        (tmp_path / name).write_bytes(DAMAGE[how]((tmp_path / name).read_bytes()))
    if len(which) == 1:
        _send(tmp_path, other, 3)
        assert (tmp_path / "sent.json").read_bytes() == (tmp_path / "copy_of_sent.json").read_bytes()
    else:
        for _ in range(2):                                                                    # the folder is not left locked, and trying again does not help
            with pytest.raises(ValueError, match="empty folder as outbox=.*delivery.sequence") as e:
                _sender(tmp_path, other)
        (tmp_path / "sent.json").write_text(re.search(r"\{.*?\}", str(e.value)).group().replace("N", "3"), encoding="utf-8")       # as it says
        _send(tmp_path, other, 3)
        _send(tmp_path / "new", other)
    assert [n for n, _ in other.got] == [1, 2, 3, 4]


def test_a_damaged_mark_is_mended_at_once(tmp_path):
    """Else the second damage, before anything is sent, would be the end."""
    other = Other()
    _send(tmp_path, other, 0, 1)
    for name in ("sent.json", "copy_of_sent.json", "sent.json"):
        (tmp_path / name).write_text("")
        _send(tmp_path, other)
    _send(tmp_path, other, 2)
    assert [n for n, _ in other.got] == [1, 2, 3]


def test_the_refusal_names_the_highest_number_of_what_waits(tmp_path):
    other = Other()
    _send(tmp_path, other, 0, 1)
    other.up = False
    with pytest.warns(RuntimeWarning), _sender(tmp_path, other) as line:
        line.send(_result(2))
        line.close(0)
    for name in ("sent.json", "copy_of_sent.json"):
        (tmp_path / name).write_text("{")
    with pytest.raises(ValueError, match="highest number in this folder is 3"):
        _sender(tmp_path, other)
    other.up = True
    (tmp_path / "sent.json").write_text('{"sequence": 2}')
    _send(tmp_path, other, 3)
    assert [n for n, _ in other.got] == [1, 2, 3, 4]


def test_a_stop_between_the_two_marks(tmp_path):
    other = Other()
    _send(tmp_path, other, 0)
    old = (tmp_path / "copy_of_sent.json").read_bytes()
    _send(tmp_path, other, 1)
    (tmp_path / "copy_of_sent.json").write_bytes(old)                                            # sent.json was written, its copy not yet
    _send(tmp_path, other, 2)
    assert [n for n, _ in other.got] == [1, 2, 3]


@pytest.mark.parametrize("fails", ["sent.json", "copy_of_sent.json"])
def test_one_of_the_marks_cannot_be_written_and_the_other_gets_damaged(tmp_path, monkeypatch, fails):
    import bridge_send
    other, store = Other(), bridge_send.ResultSender._store
    _send(tmp_path, other, 0)

    def full(self, name, text):
        if name == fails:
            raise OSError("no space")
        store(self, name, text)
    with monkeypatch.context() as m:
        m.setattr(bridge_send.ResultSender, "_store", full)
        _send(tmp_path, other, 1, 2)
    (tmp_path / ("copy_of_sent.json" if fails == "sent.json" else "sent.json")).write_text("")
    _send(tmp_path, other, 3)
    assert [n for n, _ in other.got] == [1, 2, 3, 4] and len({i for _, i in other.got}) == 4


def test_folders_without_a_mark_or_with_one_only(tmp_path):
    other = Other()
    _send(tmp_path / "a", other)                                                              # used, but nothing was ever sent
    _send(tmp_path / "a", other, 0)
    assert [n for n, _ in other.got] == [1]
    (tmp_path / "a" / "copy_of_sent.json").unlink()                                              # a folder from before there was a copy
    _send(tmp_path / "a", other, 1)
    (tmp_path / "a" / "sent.json").unlink()
    _send(tmp_path / "a", other, 2)
    assert [n for n, _ in other.got] == [1, 2, 3]


# ------------------------------------------------------- the names in a cloud ------
def _cloud(fields, listed, placed):
    """*fields* ``{name: values}``, named in the message in the order *listed*, in the bytes in the order *placed*."""
    at, data = {}, b""
    for n in placed:
        at[n] = len(data)
        data += struct.pack("<%df" % len(fields[n]), *fields[n])
    return {"type": "sensor_msgs/msg/PointCloud2", "msg": {
        "header": {"frame_id": "f", "stamp": {"sec": 1, "nanosec": 0}}, "height": 1, "width": 1, "is_bigendian": False, "is_dense": True,
        "point_step": len(data), "row_step": len(data), "data": data,
        "fields": [{"name": n, "offset": at[n], "datatype": 7, "count": len(fields[n])} for n in listed]}}


@pytest.mark.parametrize("fields", [
    {"s": [1, 2, 3], "s_": [4, 5], "s_0": [6], "s__1": [7]}, {"b": [1, 2], "b_": [3, 4], "b__": [5, 6]}, {"q_1": [1], "q": [2, 3, 4], "a": [5, 6]},
    {"u": [1, 2], "u_0": [3, 4], "u_0_0": [5], "u_": [6, 7]}], ids=str)
def test_an_attribute_keeps_its_field_in_any_order(fields):
    place, answers = {"x": [10], "y": [11], "z": [12]}, []
    for listed in itertools.permutations(fields):
        for placed in (tuple(fields), listed, tuple(reversed(list(fields)))):
            v = fs.ros_value(_cloud({**place, **fields}, [*place, *listed], [*placed, *place]))
            answers.append({k: a.tolist() for k, a in v["cloud"]["attributes"].items()})
    assert len(answers) >= 18 and all(a == answers[0] for a in answers)
    assert sorted(x for a in answers[0].values() for x in a) == sorted(x for f in fields.values() for x in f)
    assert all(answers[0][n] == f for n, f in fields.items() if len(f) == 1)


def test_a_field_with_a_huge_count_is_refused_at_once():
    m = _cloud({"x": [1], "y": [2], "z": [3], "q": [4, 5]}, "xyzq", "xyzq")
    m["msg"]["fields"][3]["count"] = 4_000_000_000
    with pytest.raises(ValueError, match="does not fit"):
        fs.ros_value(m)


# ------------------------------------------------------- the texts of a workbook ---
TEXTS = ["AB_x0041_CD", "_x005F_", "_x005F_x0041_", "x005F_", "_x000D_", "_x00e9_ and _x00E9_", "_xD83D_", "_x", "plain", "_x12_"]
M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _escaped(v):
    """ECMA-376, ST_Xstring, written down here once more: what Excel writes."""
    return re.sub("_(?=x[0-9A-Fa-f]{4}_)|\r", lambda m: "_x%04X_" % ord(m.group()), v)


def _raw(path):
    """The texts of the first column as they stand in the file, by no reader of workbooks."""
    with zipfile.ZipFile(path) as z:
        shared = [e.findtext(".//{%s}t" % M) for e in ET.fromstring(z.read("xl/sharedStrings.xml"))] if "xl/sharedStrings.xml" in z.namelist() else []
        rows = ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter("{%s}row" % M)
        cells = [r[0] for r in rows]
    return [shared[int(c.findtext("{%s}v" % M))] if c.get("t") == "s" else c.findtext(".//{%s}t" % M) for c in cells]


def _by_excel(path, texts, app, shared):
    """A workbook in the form of Excel (*shared*), or of writers that put the text into the cell."""
    xl = pytest.importorskip("openpyxl")
    book = xl.Workbook()
    for v in texts:
        book.active.append([v])
    book.save(str(path) + ".base.xlsx")
    ct, rel = ("http://schemas.openxmlformats.org/package/2006/" + k for k in ("content-types", "relationships"))
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
    with zipfile.ZipFile(str(path) + ".base.xlsx") as a, zipfile.ZipFile(path, "w") as b:
        for name in a.namelist():
            root = ET.fromstring(a.read(name))
            if name == "docProps/app.xml":
                if app is None:
                    continue
                root = ET.fromstring('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                                     "<Application>%s</Application><AppVersion>%s</AppVersion></Properties>" % app)
            elif name == "xl/worksheets/sheet1.xml":
                for i, c in enumerate(root.iter("{%s}c" % M)):
                    if shared:
                        c.remove(c[0])
                        c.set("t", "s")
                        ET.SubElement(c, "{%s}v" % M).text = str(i)
                    else:
                        c[0][0].text = _escaped(texts[i])
            elif shared and name == "[Content_Types].xml":
                ET.SubElement(root, "{%s}Override" % ct, PartName="/xl/sharedStrings.xml", ContentType=kind)
            elif shared and name == "xl/_rels/workbook.xml.rels":
                ET.SubElement(root, "{%s}Relationship" % rel, Id="rId77", Target="sharedStrings.xml",
                              Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings")
            b.writestr(name, ET.tostring(root, encoding="utf-8"))
        if shared:
            sst = ET.Element("{%s}sst" % M)
            for v in texts:
                ET.SubElement(ET.SubElement(sst, "{%s}si" % M), "{%s}t" % M).text = _escaped(v)
            b.writestr("xl/sharedStrings.xml", ET.tostring(sst, encoding="utf-8"))
    return str(path)


@pytest.mark.parametrize("shared", [True, False])
@pytest.mark.parametrize("app", [("Microsoft Excel", "16.0300"), ("Microsoft Excel", "12.0000"), ("LibreOffice/24.8", "15.0000"), None], ids=str)
def test_texts_from_excel_and_others_that_escape(tmp_path, app, shared):
    texts = ["name_x0041_"] + TEXTS + ["a\rb"]
    path = _by_excel(tmp_path / "t.xlsx", texts, app, shared)
    assert _raw(path) == [_escaped(v) for v in texts]
    t = fs.table_open(path)
    assert t["columns"] == ["name_x0041_"] and t["name_x0041_"].tolist() == texts[1:]


@pytest.mark.parametrize("app", [None, ("Microsoft Excel", "3.1")], ids=["this version", "an earlier one"])
def test_texts_from_openpyxl(tmp_path, app):
    xl = pytest.importorskip("openpyxl")
    path, book = str(tmp_path / "t.xlsx"), xl.Workbook()
    for v in ["name_x0041_"] + TEXTS:
        book.active.append([v])
    book.save(path)
    if app:                                                                                   # before 3.1.3 it called itself so
        new = str(tmp_path / "u.xlsx")
        with zipfile.ZipFile(path) as a, zipfile.ZipFile(new, "w") as b:
            for name in a.namelist():
                data = a.read(name)
                if name == "docProps/app.xml":
                    data = re.sub(b"<Application>.*?</Application>", b"<Application>Microsoft Excel</Application>", data)
                    data = re.sub(b"<AppVersion>.*?</AppVersion>", b"<AppVersion>3.1</AppVersion>", data)
                    assert b">Microsoft Excel<" in data and b">3.1<" in data
                b.writestr(name, data)
        path = new
    assert _raw(path) == ["name_x0041_"] + TEXTS
    assert fs.table_open(path)["name_x0041_"].tolist() == TEXTS


def test_texts_from_pandas(tmp_path):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("openpyxl")
    path = str(tmp_path / "t.xlsx")
    pd.DataFrame({"s": TEXTS}).to_excel(path, index=False, engine="openpyxl")
    assert fs.table_open(path)["s"].tolist() == TEXTS


def test_own_texts_are_what_excel_reads(tmp_path):
    xl = pytest.importorskip("openpyxl")
    path, again = str(tmp_path / "t.xlsx"), str(tmp_path / "u.xlsx")
    texts = TEXTS + ["a\rb", "\x01"]
    fs.table_save({"name_x0041_": texts}, path)
    raw = _raw(path)
    assert [re.sub("_x([0-9A-F]{4})_", lambda m: chr(int(m.group(1), 16)), v) for v in raw] == ["name_x0041_"] + texts
    xl.load_workbook(path).save(again)                                                        # somebody opened and saved it with openpyxl
    for p in (path, again):
        assert fs.table_open(p)["name_x0041_"].tolist() == texts


# ------------------------------------------------------- the types of an older file ---
HEAD = "\ufeff%s\n# units:%s\n# source: Fullseye table_save\n# generated_at: 2026-12-26T00:00:00+00:00\n# coordinate_meaning: x\n# fullseye: %s\n"
OLD = {"released": ("b", ["True", "False", "True"], [True, False, True]), "all": ("b", ["True"] * 3, [True] * 3), "none": ("b", ["False"] * 3, [False] * 3),
       "serial": ("U", ["-000029", "1e5", "0007"], ["-000029", "1e5", "0007"]), "digits": ("U", ["12", "13", "14"], ["12", "13", "14"]),
       "word": ("U", ["True", "False", "x"], ["True", "False", "x"]), "blank": ("U", ["a", "", "c"], ["a", "", "c"]), "blanks": ("U", [""] * 3, [""] * 3),
       "batch": ("i", ["11", "-12", "13"], [11, -12, 13]), "flag": ("i", ["0", "1", "1"], [0, 1, 1]), "long": ("i", [str(2 ** 60 + 1), "2", "3"], [2 ** 60 + 1, 2, 3]),
       "unsigned": ("u", [str(2 ** 64 - 5), "2", "3"], [2 ** 64 - 5, 2, 3]), "width": ("f", ["1.0", "2.0", "3.0"], [1.0, 2.0, 3.0])}


@pytest.mark.parametrize("ending", ["csv", "xlsx"])
def test_a_file_with_the_first_names_of_the_types(tmp_path, ending):
    """The files said "b", "i", "u", "f" and "U" before they said "bool", "int64", ... """
    path = str(tmp_path / ("old." + ending))
    old = {k: v for k, v in OLD.items() if ending == "csv" or k not in ("long", "unsigned")}
    if ending == "csv":
        rows = zip(*(v[1] for v in old.values()))
        said = json.dumps({"kinds": {k: v[0] for k, v in old.items()}, "missing": {}, "spacing": None, "notes": []})
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(HEAD % (",".join(old), ",mm" * len(old), said) + "".join(",".join(r) + "\n" for r in rows))
    else:
        xl = pytest.importorskip("openpyxl")
        book = xl.Workbook()
        book.active.append(list(old))
        for r in zip(*(v[2] for v in old.values())):
            book.active.append(list(r))
        about, notes = book.create_sheet("about"), book.create_sheet("notes")
        for r in [["column", "unit", "kind", "meaning"]] + [[k, "mm", v[0], ""] for k, v in old.items()]:
            about.append(r)
        for r in (["what", "text"], ["places", "x"], ["spacing", "null"]):
            notes.append(r)
        book.save(path)
    t = fs.table_open(path)
    assert {k: t[k].tolist() for k in old} == {k: v[2] for k, v in old.items()} and t["notes"] == []
    assert {k: t[k].dtype.kind for k in old} == {k: v[0] for k, v in old.items()}
    assert fs.select_rows(t, "released == 1").kept.tolist() == [0, 2] and fs.select_rows(t, "serial == '-000029'").kept.tolist() == [0]
    fs.table_save(t, path)                                                                    # and once more in the form of today
    assert {k: v.tolist() for k, v in fs.table_open(path).items() if k in old} == {k: v[2] for k, v in old.items()}


def test_a_table_of_table_write_csv(tmp_path):
    """Published versions write CSV with ``table_write_csv``: yes and no are words there, also for ``table_read_csv``."""
    text = fs.table_write_csv({"y": [True, False], "n0": [1.5, 2.0]}, units={"y": "1", "n0": "mm"},
                              meta={"source": "s", "generated_at": "2026-12-01T00:00:00+00:00", "coordinate_meaning": "x"})
    (tmp_path / "t.csv").write_text(text, encoding="utf-8", newline="")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        t, r = fs.table_open(tmp_path / "t.csv"), fs.table_read_csv(text)["columns"]
    assert t["y"].tolist() == r["y"].tolist() == ["True", "False"] and t["n0"].tolist() == r["n0"].tolist() == [1.5, 2.0]
