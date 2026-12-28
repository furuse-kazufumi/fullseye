# -*- coding: utf-8 -*-
"""The bridges to other tools: what goes out comes back the same, and the other side's own reader sees the same thing."""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from bridge_picture import picture_from, picture_to
from bridge_regions import _outlines, annotation_labels, annotation_make, annotations_read, annotations_write
from bridge_ros import ros_from_text, ros_message, ros_text, ros_value
from bridge_table import table_frame, table_from_frame, table_open, table_save
from cloudio import cloud_make
from objtable import object_table
from selectcond import select_rows

RNG = np.random.default_rng


# ---------------------------------------------------------------- pictures ---
def test_opencv_and_pillow_give_the_same_picture(tmp_path):
    cv2 = pytest.importorskip("cv2")
    from PIL import Image
    rgb = RNG(0).integers(0, 256, (13, 17, 3), np.uint8)
    path = str(tmp_path / "a.png")
    Image.fromarray(rgb).save(path)
    seen = [picture_from(cv2.imread(path), colors="bgr"), picture_from(Image.open(path)),
            picture_from(np.moveaxis(rgb, -1, 0), colors="rgb", axes="CHW")]
    for a in seen:
        assert a.dtype == np.float64 and np.array_equal(a, rgb / 255.0)
    back = picture_to(seen[0], colors="bgr")
    assert np.array_equal(back, cv2.imread(path)) and back.flags.c_contiguous and back.flags.writeable
    cv2.circle(back, (5, 5), 3, (0, 0, 255), -1)                                    # OpenCV draws into it
    assert np.array_equal(np.asarray(picture_to(seen[0], colors="rgb", pillow=True)), rgb)


@pytest.mark.parametrize("top,kind", [(255, np.uint8), (4095, np.uint16), (65535, np.uint16)])
def test_every_value_comes_back(top, kind):
    a = np.arange(top + 1).astype(kind).reshape(1, -1)
    out = picture_to(picture_from(a, top=top), colors="gray", top=top)
    assert out.dtype == kind and np.array_equal(out, a)


@pytest.mark.parametrize("a,kw,say", [
    (np.zeros((4, 4, 3), np.uint8), {}, "colors='bgr'"),
    (np.full((4, 4), 4095, np.uint16), {}, "4095"),
    (np.full((4, 4), 200.0), {}, "top=255"),
    (np.full((4, 4), -0.1), {}, "outside"),
    (np.full((4, 4), np.nan), {}, "not finite"),
    (np.zeros((3, 8, 9), np.uint8), {"colors": "rgb"}, "axes='CHW'"),
    (np.zeros((4, 4, 4), np.uint8), {"colors": "rgba"}, "transparent"),
    (np.zeros((4, 4), np.uint8), {"colors": "rgb"}, "3 values"),
])
def test_what_is_not_said_is_asked(a, kw, say):
    with pytest.raises(ValueError, match=say):
        picture_from(a, **kw)


def test_pillow_traps():
    from PIL import Image
    im = Image.fromarray(np.zeros((4, 6, 3), np.uint8))
    im.getexif()[274] = 6
    with pytest.raises(ValueError, match="exif_transpose"):
        picture_from(im)
    with pytest.raises(ValueError, match="CMYK"):
        picture_from(Image.new("CMYK", (3, 3)))
    with pytest.raises(ValueError, match="clip"):
        picture_to(np.full((2, 2), 1.2), colors="gray")
    with pytest.raises(ValueError, match="picture_from"):
        picture_to(np.full((2, 2), 200, np.uint8), colors="gray")
    with pytest.raises(ValueError, match="grey"):
        picture_to(np.zeros((2, 2, 3)), colors="gray")


# ------------------------------------------------------------------ tables ---
def _table():
    lab = np.zeros((40, 60), np.int32)
    lab[5:25, 5:15], lab[30, 30], lab[0:3, 50:60] = 1, 2, 9
    return object_table(lab, spacing=0.1)


def _same(a, b, digits=0):
    assert a["columns"] == b["columns"] and a["units"] == b["units"] and a["n"] == b["n"]
    for n in a["columns"]:
        assert a[n].dtype.kind == b[n].dtype.kind, n
        if digits and a[n].dtype.kind == "f":
            assert np.allclose(a[n], b[n], rtol=digits, atol=0, equal_nan=True), n
        else:
            assert np.array_equal(a[n], b[n], equal_nan=a[n].dtype.kind == "f"), n
    assert {k: [(w["reason"], w["labels"].tolist()) for w in v] for k, v in a["missing"].items()} == \
           {k: [(w["reason"], w["labels"].tolist()) for w in v] for k, v in b["missing"].items()}
    assert a["spacing"] == b["spacing"] and a["notes"] == b["notes"]


@pytest.mark.parametrize("ending", ["csv", "xlsx"])
def test_table_through_a_file(tmp_path, ending):
    t = _table()
    path = str(tmp_path / ("t." + ending))
    assert table_save(t, path)["rows"] == 3
    _same(t, table_open(path), digits=0 if ending == "csv" else 1e-15)                 # Excel: 16 digits
    pd = pytest.importorskip("pandas")
    f = pd.read_excel(path) if ending == "xlsx" else pd.read_csv(path, comment="#")
    assert list(f.columns) == t["columns"] and f["area"].tolist() == pytest.approx(t["area"].tolist(), rel=1e-15)
    assert np.allclose(f["circularity"], t["circularity"], rtol=1e-15, equal_nan=True)


def test_table_through_pandas():
    pd = pytest.importorskip("pandas")
    t = _table()
    f = table_frame(t)
    _same(t, table_from_frame(f))
    assert len(pd.concat([f, f])) == 6                                               # attrs must not break pandas
    small = table_from_frame(f[f["area"] > 0.02])
    assert small["label"].tolist() == [1, 9]
    odd = table_from_frame(pd.DataFrame({"a": pd.array([1, None], dtype="Int64"), "b": ["x", None]}))
    assert odd["a"].tolist() == [1, None] and odd["b"].tolist() == ["x", None]                # a gap stays a gap: not nan, not an empty text


def test_table_changed_in_excel_still_selects(tmp_path):
    xl = pytest.importorskip("openpyxl")
    path = str(tmp_path / "t.xlsx")
    table_save(_table(), path)
    book = xl.load_workbook(path)
    ws = book["table"]
    ws.delete_rows(3)
    ws.cell(1, ws.max_column + 1, "verdict")
    for row, v in ((2, "ok"), (3, "=1+1")):
        c = ws.cell(row, ws.max_column, v)
        c.data_type = "s"
    book.save(path)
    t = table_open(path)
    assert t["label"].tolist() == [1, 9] and t["label"].dtype.kind == "i" and t["verdict"].tolist() == ["ok", "=1+1"]
    assert t["units"]["verdict"] == "unknown" and t["units"]["area"] == _table()["units"]["area"]
    assert len(t["notes"]) >= 1
    assert any("verdict" in v for v in t["notes"])
    assert select_rows(t, "width > 1.5") is not None


def test_plain_tables_and_refusals(tmp_path):
    p = tmp_path / "foreign.csv"
    p.write_text("name,width\nscrew,3.5\nnut,\n", encoding="utf-8")
    t = table_open(str(p))
    assert t["name"].tolist() == ["screw", "nut"] and np.isnan(t["width"][1]) and t["units"]["width"] == "unknown"
    x = str(tmp_path / "x.xlsx")
    table_save({"f": ["=1+1", "@x"], "yes": [True, False]}, x)
    assert table_open(x)["f"].tolist() == ["=1+1", "@x"] and table_open(x)["yes"].dtype == bool
    for bad, say in (({"a": [1, 2], "b": [1]}, "rows"), ({"a": [np.inf]}, "infinite"), ({"n": [1]}, "rename"), ({}, "table is")):
        with pytest.raises(ValueError, match=say):
            table_save(bad, x)
    with pytest.raises(ValueError, match="2\\*\\*53"):
        table_save({"t": np.array([2 ** 60])}, x)
    big = str(tmp_path / "t.csv")
    table_save({"t": np.array([2 ** 60 + 1])}, big)
    assert table_open(big)["t"][0] == 2 ** 60 + 1
    with pytest.raises(ValueError, match="xlsx or .csv"):
        table_save({"a": [1]}, str(tmp_path / "t.txt"))
    for ending in ("csv", "xlsx"):
        e = str(tmp_path / ("empty." + ending))
        table_save({"a": np.zeros(0), "s": np.zeros(0, "U3")}, e)
        assert table_open(e)["n"] == 0


# ----------------------------------------------------------------- regions ---
def _blobs(seed, size=(37, 53), n=6):
    """Overlapping masks with holes, pieces, corners that touch, and pixels at the rim."""
    r, out = RNG(seed), []
    for k in range(n):
        m = np.zeros(size, bool)
        for _ in range(r.integers(1, 4)):
            y, x = r.integers(0, size[0]), r.integers(0, size[1])
            m[y:y + r.integers(1, 15), x:x + r.integers(1, 20)] = True
        m &= r.random(size) > 0.12
        m[r.integers(0, size[0]), r.integers(0, size[1])] = True
        out.append(m)
    out[0][:, 0] = out[0][:, -1] = out[0][0] = True                                   # code starts and ends inside
    return out


def _masks(a):
    from objruns import regions_as_runs
    r = regions_as_runs(a["regions"], "test")
    out = np.zeros((r.n,) + a["size"], bool)
    for i, y, s, e in zip(r.elem, r.y, r.start, r.end):
        out[i, y, s:e] = True
    return out


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("fmt", ["coco", "cvat"])
def test_exact_formats_keep_every_pixel(tmp_path, seed, fmt):
    masks = _blobs(seed)
    a = annotation_make(masks, ["b", "a<&\"é", "b", "c", "c", "b"], image="läufer & \"x\".png")
    empty = annotation_make(np.zeros((5, 7), int), "b", image="good.png")
    path = str(tmp_path / "x")
    assert not annotations_write([a, empty], path, format=fmt)["notes"]
    back, none = annotations_read(path, format=fmt)
    assert np.array_equal(_masks(back), masks) and back["classes"] == a["classes"] and back["image"] == a["image"]
    assert none["size"] == (5, 7) and len(none["regions"]) == 0 and not back["notes"]
    assert object_table(back["regions"], features="area")["area"].tolist() == [m.sum() for m in masks]


@pytest.mark.parametrize("seed", range(8))
def test_pycocotools_sees_the_same(tmp_path, seed):
    pytest.importorskip("pycocotools")
    from pycocotools import mask as cm
    from pycocotools.coco import COCO
    masks = _blobs(seed)
    path = str(tmp_path / "a.json")
    annotations_write(annotation_make(masks, "dent", image="a.png", scores=[.1, .2, .3, .4, .5, 1]), path, format="coco")
    c = COCO(path)
    rows = c.loadAnns(c.getAnnIds())
    assert len(rows) == len(masks) > 0
    for r, m in zip(rows, masks):
        assert np.array_equal(c.annToMask(r).astype(bool), m) and r["area"] == m.sum()
        assert r["bbox"] == cm.toBbox(cm.encode(np.asfortranarray(m.astype(np.uint8)))).tolist()
    # and what pycocotools writes, compressed, is read here
    d = json.load(open(path, encoding="utf-8"))
    for r, m in zip(d["annotations"], masks):
        code = cm.encode(np.asfortranarray(m.astype(np.uint8)))
        r["segmentation"] = {"size": code["size"], "counts": code["counts"].decode()}
    json.dump(d, open(path, "w", encoding="utf-8"))
    back = annotations_read(path, format="coco")[0]
    assert np.array_equal(_masks(back), masks) and back["scores"].tolist() == [.1, .2, .3, .4, .5, 1]


def _solid(seed):
    from scipy.ndimage import binary_fill_holes
    return [binary_fill_holes(m) for m in _blobs(seed)]


@pytest.mark.parametrize("seed", range(8))
def test_outlines_without_holes_are_exact(tmp_path, seed):
    masks = _solid(seed)
    a = annotation_make(masks, "dent", image="a.png")
    path = str(tmp_path / "a.json")
    assert not annotations_write(a, path, format="coco-outline")["notes"]
    assert np.array_equal(_masks(annotations_read(path, format="coco")[0]), masks)
    pytest.importorskip("pycocotools")
    from pycocotools.coco import COCO
    c = COCO(path)
    assert len(c.getAnnIds()) == len(masks) > 0
    for r, m in zip(c.loadAnns(c.getAnnIds()), masks):
        assert np.array_equal(c.annToMask(r).astype(bool), m)


def test_outline_of_a_hole_a_ring_and_touching_corners():
    ring = np.ones((3, 3), bool)
    ring[1, 1] = False
    assert [len(v) if isinstance(v, list) else v for v in _outlines(ring)] == [1, 1]
    assert len(_outlines(np.eye(4, dtype=bool))[0]) == 1                              # corners join, as blob_label does
    two = np.zeros((3, 5), bool)
    two[:, 0] = two[:, 4] = True
    assert len(_outlines(two)[0]) == 2


def test_yolo_round_trip_and_what_it_loses(tmp_path):
    from PIL import Image
    lab = np.zeros((31, 47), int)
    lab[2:9, 3:14], lab[12:20, 20:31], lab[25, 0:47] = 1, 2, 3
    lab[14:16, 23:25] = 0
    a = annotation_make(lab, {1: "dent", 2: "ring", 3: "dent"}, image="sub/part.png")
    done = annotations_write(a, str(tmp_path), format="yolo", class_names=["scratch", "ring", "dent"])
    assert any("1 holes were filled" in v for v in done["notes"]) and any("size" in v for v in done["notes"])
    first = (tmp_path / "labels" / "part.txt").read_text().splitlines()[0].split()
    assert first[0] == "2" and float(first[1]) == 3 / 47 and float(first[2]) == 2 / 31
    assert len(done["notes"]) >= 2
    assert any("OpenCV" in v for v in done["notes"])                                 # fillPoly paints the line, too
    with pytest.raises(ValueError, match="how large"):
        annotations_read(str(tmp_path), format="yolo")
    (tmp_path / "images").mkdir()
    Image.new("L", (47, 31)).save(tmp_path / "images" / "part.png")
    for kw in ({}, {"sizes": (31, 47)}, {"sizes": {"part": (31, 47)}}):
        back = annotations_read(str(tmp_path), format="yolo", **kw)[0]
        want = lab.copy()
        want[14:16, 23:25] = 2
        assert np.array_equal(annotation_labels(back), want) and back["classes"] == ["dent", "ring", "dent"]
    annotations_write(a, str(tmp_path), format="yolo-box")
    b = annotations_read(str(tmp_path), format="yolo")[0]
    assert np.array_equal(annotation_labels(b), want) and "boxes" in b["notes"][0]


def test_cvat_mask_code_is_that_of_the_cvat_sdk(tmp_path):
    """``encode_mask`` of cvat-sdk, as published: counts inside the box, row by row, background first."""
    def encode_mask(bitmap):
        ny, nx = bitmap.nonzero()
        flat = bitmap[ny.min():ny.max() + 1, nx.min():nx.max() + 1].ravel()
        (at,) = np.diff(flat, prepend=[not flat[0]], append=[not flat[-1]]).nonzero()
        return (np.diff(at, prepend=[0]) if flat[0] else np.diff(at)).tolist(), nx.min(), ny.min()
    masks = _blobs(3)
    path = str(tmp_path / "a.xml")
    annotations_write(annotation_make(masks, "dent", image="a.png"), path, format="cvat")
    assert len(list(ET.parse(path).iter("mask"))) == len(masks) > 0
    for e, m in zip(ET.parse(path).iter("mask"), masks):
        code, left, top = encode_mask(m)
        assert [int(v) for v in e.attrib["rle"].split(",")] == code and (int(e.attrib["left"]), int(e.attrib["top"])) == (left, top)


def test_cvat_polygons_boxes_and_the_rest(tmp_path):
    p = tmp_path / "a.xml"
    p.write_text('<annotations><version>1.1</version><image id="0" name="a.png" width="20" height="10">'
                 '<polygon label="p" points="1,1;5,1;5,4;1,4" occluded="0"/><box label="b" xtl="8" ytl="2" xbr="12" ybr="6"/>'
                 '<polyline label="l" points="0,0;3,3"/><box label="b" xtl="8" ytl="2" xbr="12" ybr="6" rotation="30"/></image></annotations>')
    a = annotations_read(str(p), format="cvat")[0]
    want = np.zeros((10, 20), int)
    want[1:4, 1:5], want[2:6, 8:12] = 1, 2
    assert np.array_equal(annotation_labels(a), want)
    assert any("polyline" in v for v in a["notes"]) and any("turned box" in v for v in a["notes"])
    p.write_text('<annotations><track id="0" label="x"/></annotations>')
    with pytest.raises(ValueError, match="tracks"):
        annotations_read(str(p), format="cvat")


def test_damaged_region_files_are_refused(tmp_path):
    a = annotation_make(np.eye(5, dtype=int), "dent", image="a.png")
    path = str(tmp_path / "a.json")
    annotations_write(a, path, format="coco")
    good = json.load(open(path))

    def broken(change, say):
        d = json.loads(json.dumps(good))
        change(d["annotations"][0], d)
        json.dump(d, open(path, "w"))
        with pytest.raises(ValueError, match=say):
            annotations_read(path, format="coco")
    broken(lambda r, d: r["segmentation"]["counts"].append(9), "add up")
    broken(lambda r, d: r["segmentation"].update(size=[9, 9]), "its picture")
    broken(lambda r, d: r["segmentation"].update(counts="~~~"), "damaged")
    broken(lambda r, d: r.update(category_id=7), "not in the file")
    broken(lambda r, d: r.update(segmentation=[[1, 2, 3]]), "three or more")
    broken(lambda r, d: d["images"][0].update(height=10 ** 9), "size")
    t = tmp_path / "labels"
    t.mkdir()
    for text, say in (("0 5 5 2 2\n", "outside 0..1"), ("4 .5 .5 .1 .1\n", "class 4"), ("0 a b\n", "numbers")):
        (t / "x.txt").write_text(text)
        with pytest.raises(ValueError, match=say):
            annotations_read(str(t / "x.txt"), format="yolo", sizes=(10, 10), class_names=["a"])


def test_annotation_refusals():
    lab = np.eye(5, dtype=int)
    for args, say in (((lab, ["a", "b"]), "2 classes for 1"), ((lab, {2: "a"}), "nothing for"), ((lab, [3]), "class is a text")):
        with pytest.raises(ValueError, match=say):
            annotation_make(*args, image="a.png")
    both = annotation_make([lab > 0, lab > 0], "a", image="a.png")
    with pytest.raises(ValueError, match="overlaps"):
        annotation_labels(both)
    with pytest.raises(ValueError, match="twice"):
        annotations_write([both, both], "x.json", format="coco")
    with pytest.raises(ValueError, match="class_names"):
        annotations_write(both, "x.json", format="coco", class_names=["b"])


# --------------------------------------------------------------------- ROS ---
def _through_ros(m):
    """Into the binary form of ROS 2 and back, with the message definitions of ``rosbags``."""
    pytest.importorskip("rosbags")
    from rosbags.typesys import Stores, get_typestore
    store = get_typestore(Stores.ROS2_JAZZY)

    def build(kind, d):
        cls, out = store.types[kind], {}
        for name, (code, what) in store.get_msgdef(kind).fields:
            v = d[name]
            if int(code) == 1:
                out[name] = v
            elif int(code) == 2:
                out[name] = build(what, v)
            else:
                inner = what[0]
                if int(inner[0]) == 2:
                    out[name] = [build(inner[1], x) for x in v]
                elif isinstance(v, bytes):
                    out[name] = np.frombuffer(v, np.uint8)
                else:
                    out[name] = v if inner[1][0] == "string" else np.asarray(v, inner[1][0])
        return cls(**out)

    def plain(o):
        if hasattr(o, "__dataclass_fields__"):
            return {k: plain(getattr(o, k)) for k in o.__dataclass_fields__ if not k.startswith("_") and k != "__msgtype__"
                    and not callable(getattr(o, k)) and k.lower() == k}
        return [plain(v) for v in o] if isinstance(o, list) else o
    raw = store.serialize_cdr(build(m["type"], m["msg"]), m["type"])
    return {"type": m["type"], "msg": plain(store.deserialize_cdr(raw, m["type"]))}


def _ways(m):
    yield m
    yield ros_from_text(ros_text(m, "/t"))


def _messages():
    r = RNG(1)
    rot = np.linalg.qr(r.normal(size=(3, 3)))[0]
    rot *= np.sign(np.linalg.det(rot))
    grey, colour = r.integers(0, 256, (5, 7)) / 255, r.integers(0, 256, (5, 7, 3)) / 255
    cloud = cloud_make(r.random((6, 3)) * 500, normals=np.tile([0, 0, 1.0], (6, 1)), colors=r.integers(0, 256, (6, 3), np.uint8),
                       attributes={"label": np.arange(6), "ok": np.arange(6) > 2, "t": r.random(6)}, unit="mm")
    kw = {"frame_id": "base_link", "stamp_ns": 1_700_000_000_123_456_789}
    return {
        "grey": (ros_message(grey, "Image", **kw), lambda v: np.array_equal(v["image"], grey)),
        "bgr": (ros_message(colour, "Image", encoding="bgr8", **kw), lambda v: np.array_equal(v["image"], colour)),
        "mono16": (ros_message(grey, "Image", encoding="mono16", **kw), lambda v: np.array_equal(v["image"], grey)),
        "cloud": (ros_message(cloud, "PointCloud2", **kw), lambda v: np.allclose(v["cloud"]["points"] * 1000, cloud["points"], rtol=1e-6)
                  and np.array_equal(v["cloud"]["colors"], cloud["colors"]) and np.array_equal(v["cloud"]["attributes"]["label"], np.arange(6))
                  and np.array_equal(v["cloud"]["attributes"]["t"], cloud["attributes"]["t"]) and v["cloud"]["unit"] == "m"),
        "pose": (ros_message({"rotation": rot, "translation": [250, -3, 7.5]}, "PoseStamped", unit="mm", **kw),
                 lambda v: np.allclose(v["pose"]["rotation"], rot, atol=1e-12) and np.allclose(v["pose"]["translation"], [.25, -.003, .0075])),
        "path": (ros_message({"joints": ["turn", "slide"], "positions": [[0, 0], [90, 50]], "times": [0, 1.5], "sliding": ["slide"],
                              "velocities": [[0, 0], [60, 10]]}, "JointTrajectory", unit="mm", angle="deg", **kw),
                 lambda v: np.allclose(v["path"]["positions"][1], [np.pi / 2, 0.05]) and v["path"]["times"].tolist() == [0, 1.5]
                 and np.allclose(v["path"]["velocities"][1], [np.pi / 3, 0.01])),
    }


@pytest.mark.parametrize("name", ["grey", "bgr", "mono16", "cloud", "pose", "path"])
def test_ros_messages_come_back(name):
    m, right = _messages()[name]
    assert len(list(_ways(m))) > 1
    for got in _ways(m):
        v = ros_value(got)
        assert right(v) and v["frame_id"] == "base_link" and v["stamp_ns"] == 1_700_000_000_123_456_789


@pytest.mark.parametrize("name", ["grey", "bgr", "mono16", "cloud", "pose", "path"])
def test_ros_binary_form_of_rosbags(name):
    m, right = _messages()[name]
    assert right(ros_value(_through_ros(m)))


def test_ros_depth_units_and_missing_values():
    mm = np.array([[500.0, np.nan], [1234.4, 65535.0]])
    a = ros_message(mm, "Image", frame_id="cam", unit="mm", encoding="16UC1")
    assert len(a["notes"]) >= 1
    assert any("rounded" in v for v in a["notes"])
    d = ros_value(a)
    assert d["unit"] == "m" and np.allclose(d["depth"], [[.5, np.nan], [1.234, 65.535]], equal_nan=True)
    f = ros_value(ros_message(mm / 1000, "Image", frame_id="cam", unit="m", encoding="32FC1"))
    assert np.allclose(f["depth"] * 1000, mm, equal_nan=True)


def test_ros_line_padding_big_endian_and_odd_clouds():
    body = {"header": {"stamp": {"sec": 0, "nanosec": 0}, "frame_id": "c"}, "height": 2, "width": 2, "encoding": "mono16", "is_bigendian": 1,
            "step": 6, "data": bytes([255, 255, 0, 0, 9, 9, 0, 0, 255, 255, 9, 9])}
    assert ros_value({"type": "sensor_msgs/Image", "msg": body})["image"].tolist() == [[1, 0], [0, 1]]
    rec = np.zeros(4, np.dtype({"names": ["x", "y", "z", "intensity"], "formats": [">f4"] * 4, "offsets": [0, 4, 8, 16], "itemsize": 32}))
    rec["x"], rec["intensity"] = [1, 2, np.nan, 4], [5, 6, 7, 8]
    cloud = {"header": body["header"], "height": 2, "width": 2, "is_bigendian": True, "point_step": 32, "row_step": 64, "is_dense": False,
             "data": rec.tobytes(), "fields": [{"name": n, "offset": o, "datatype": 7, "count": 1} for n, o in
                                               (("x", 0), ("y", 4), ("z", 8), ("intensity", 16))]}
    v = ros_value({"type": "sensor_msgs/msg/PointCloud2", "msg": cloud})
    assert v["cloud"]["attributes"]["intensity"].tolist() == [5, 6, 8] and "1 points without a place" in v["notes"][0]


def test_ros_refusals():
    pose = {"rotation": np.eye(3), "translation": [1, 2, 3]}
    for args, kw, say in (
            ((pose, "PoseStamped"), {}, "metres"), ((pose, "PoseStamped"), {"unit": "furlong"}, "metres"),
            ((pose, "Twist"), {}, "type must be"), ((np.zeros((3, 3)), "PointCloud2"), {}, "metres"),
            ((np.zeros((3, 3)), "Image"), {"encoding": "32FC1"}, "metres"), ((np.full((3, 3), 200.0), "Image"), {}, "0..1"),
            (({"joints": ["a"], "positions": [[1.0]], "times": [0]}, "JointTrajectory"), {}, "radians"),
            (({"joints": ["a"], "positions": [[1.0], [2.0]], "times": [1, 1]}, "JointTrajectory"), {"angle": "rad"}, "rise")):
        with pytest.raises(ValueError, match=say):
            ros_message(*args, frame_id="base", **kw)
    with pytest.raises(ValueError, match="frame"):
        ros_message(pose, "PoseStamped", frame_id="", unit="m")
    m = ros_message(np.zeros((2, 2)), "Image", frame_id="c")
    m["msg"]["height"] = 3
    with pytest.raises(ValueError, match="do not fit"):
        ros_value(m)
    p = ros_message(pose, "PoseStamped", frame_id="c", unit="m")
    p["msg"]["pose"]["orientation"] = dict.fromkeys("xyzw", 0.0)
    with pytest.raises(ValueError, match="length 0"):
        ros_value(p)


# ------------------------------------------------------ nothing is required ---
def test_import_without_the_other_tools():
    code = ("import sys\nfor m in ('pandas','openpyxl','cv2','PIL','pycocotools','rclpy','yaml','torch','rosbags'): sys.modules[m] = None\n"
            "import numpy as np, bridge_picture, bridge_table, bridge_regions, bridge_ros\n"
            "for f, a in ((bridge_table.table_frame, ({'a': [1]},)), (bridge_table.table_save, ({'a': [1]}, 'never.xlsx'))):\n"
            "    try: f(*a)\n"
            "    except ImportError as e: assert 'pip install' in str(e)\n"
            "    else: raise SystemExit('no refusal')\n"
            "bridge_ros.ros_text(bridge_ros.ros_message(np.ones((2, 2)), 'Image', frame_id='c'), '/t')\n")
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
