# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What another process sends is checked before it is drawn: a picture with four sides ended the viewer with an access violation (1.3.6)."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

import fullseye_view
import fullseye_view_source as source

HERE = Path(__file__).resolve().parent / "viewer_contract"
sys.path.insert(0, str(HERE))
import contract  # noqa: E402

sys.path.remove(str(HERE))


def sent(item, **changes):
    """The item as a message has it, and the bytes behind it."""
    head = {"kind": item["kind"], "label": item["label"], "meta": json.loads(json.dumps(item["meta"])),
            "arrays": [{"dtype": a.dtype.str, "shape": list(a.shape)} for a in item["arrays"]]}
    return {**head, **changes}, b"".join(np.ascontiguousarray(a).tobytes() for a in item["arrays"])


def samples():
    """One proper item of each kind, made by the function that ``show`` uses."""
    import fullseye_diagram_model
    import fullseye_time
    import fullseye_view3d
    import fullseye_view_chart_model
    import fullseye_view_features_model
    import fullseye_view_lens_model
    import fullseye_view_text as text
    import fullseye_view_video_model
    grey = (np.arange(48 * 64) % 251).astype(np.uint8).reshape(48, 64)
    labels = np.zeros((48, 64), np.int32)
    labels[4:20, 4:30], labels[30:40, 10:50] = 1, 2
    clock = fullseye_time.Clock()
    with clock.step("one"):
        pass
    from fullseye_diagram_format import Drawing, Shape
    lens = {"surfaces": [{"R": 50.0, "t": 5.0, "n": 1.5, "ap": 10.0}, {"R": -50.0, "t": 48.0, "n": 1.0, "ap": 10.0}]}
    return {"picture": lambda: source.pack(grey), "colour": lambda: source.pack(np.dstack([grey] * 3)), "features": lambda: fullseye_view_features_model.pack(labels, image=grey),
            "chart": lambda: fullseye_view_chart_model._packed(grey), "video": lambda: fullseye_view_video_model.pack(np.stack([grey] * 4), kind="video"),
            "3d": lambda: fullseye_view3d.pack(np.random.default_rng(1).random((40, 3)), kind="3d"),
            "table": lambda: text.pack([{"a": 1, "b": 2.5}, {"a": 3, "b": 4.5}], kind="table"), "text": lambda: text.pack("hello\nworld", kind="text"),
            "number": lambda: text.pack(3.5, kind="number"), "graph": lambda: text.pack([1.0, 3.0, 2.0], kind="graph"),
            "histogram": lambda: text.pack(np.histogram([1, 1, 2, 5], 4), kind="graph"),
            "timing": lambda: fullseye_time.pack(clock.report("test")), "diagram": lambda: fullseye_diagram_model.pack(Drawing(kind="flow", elements=[Shape("a", x=0, y=0, w=60, h=30)]), kind="diagram"), "lens": lambda: fullseye_view_lens_model.pack(lens, kind="lens")}


@pytest.mark.parametrize("kind", list(samples()))
def test_what_show_sends_is_taken(kind):
    item = samples()[kind]()
    head, body = sent(item)
    back = source._received(head, body, len(body), fullseye_view.KINDS)
    assert back["kind"] == item["kind"] and len(back["arrays"]) == len(item["arrays"]) >= 1
    assert len(back["arrays"]) > 0
    for a, b in zip(back["arrays"], item["arrays"], strict=True):
        assert a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == np.ascontiguousarray(b).tobytes()


@pytest.mark.parametrize("dtype", ["|u1", "|i1", "<u2", "<i2", "<u4", "<i4", "<u8", "<i8", "<f2", "<f4", "<f8", "|b1", ">u2", ">f4"])
@pytest.mark.parametrize("shape", [[1, 1], [1, 7], [7, 1], [3, 5, 3], [3, 5, 4]])
def test_every_picture_of_the_protocol_is_taken(dtype, shape):
    body = bytes(int(np.prod(shape)) * np.dtype(dtype).itemsize)
    head = {"kind": "picture", "arrays": [{"dtype": dtype, "shape": shape}]}
    assert source._received(head, body, len(body), fullseye_view.KINDS)["arrays"][0].shape == tuple(shape)


@pytest.mark.parametrize("shape", [(2, 2, 2, 2), (4, 4, 2), (4, 4, 5), (4, 4, 1), (4,), (0, 4), ()])
def test_no_picture_reaches_qt_with_other_sides(shape):
    QtGui = pytest.importorskip("PySide6.QtGui")
    from fullseye_view_widget import qimage
    with pytest.raises(ValueError, match="no picture"):
        qimage(QtGui, np.zeros(shape, np.uint8)) if shape else qimage(QtGui, np.zeros((2, 2), np.uint16))


def bent(item):
    """The same bytes with other sides, types and numbers: in the right length, so that only the pane can notice it."""
    for i, a in enumerate(item["arrays"]):
        raw = np.ascontiguousarray(a).view(np.uint8).reshape(-1) if a.ndim else a
        n = raw.size
        shapes = [[n], [n, 1], [1, n], [1, 1, n], [1, 1, 1, n], [1] * 7 + [n]]
        shapes += [[2, n // 2]] * (n % 2 == 0) + [[2, 2, n // 4], [n // 4, 2, 2], [2, 2, 1, n // 4]] * (n % 4 == 0) + [[n // 3, 1, 3]] * (n % 3 == 0)
        for shape in shapes:
            yield i, raw.reshape(shape)
        for dtype in ("<f8", "<f4", "<i8", "<i4", "<u4", "|i1", "|b1"):
            if n % np.dtype(dtype).itemsize == 0:
                yield i, raw.view(dtype)
        for value in (0, 1, 127, 255):
            yield i, np.full_like(raw, value).view(a.dtype).reshape(a.shape)


@pytest.mark.parametrize("kind", list(samples()))
def test_no_content_ends_the_viewer(kind):
    """An error or a window, but always an answer, and the viewer goes on."""
    pytest.importorskip("PySide6")
    item = samples()[kind]()
    grey = {"dtype": "|u1", "shape": [8, 8], "fill": 9, "meta": {"low": 0, "high": 255}}
    viewer = contract.Viewer([sys.executable, str(HERE / "python_viewer.py"), "{endpoint}"])
    try:
        viewer.start()
        run = contract.Run(viewer, {}, {"grey": grey, "item": {"kind": item["kind"], "arrays": [grey]}}, 1)

        run.ask({"send": {"do": "ready"}})
        owner = next(iter(viewer.owners.values()))[1]

        def ask(arrays, meta, note):
            head, body = sent({**item, "meta": meta, "arrays": arrays})
            line = contract.Line(viewer.endpoint)
            try:
                line.send(json.dumps({"do": "show", "window": "content", "owner": owner, "item": head, "bytes": len(body)}).encode() + b"\n" + body)
                answer, _ = line.answer()
            finally:
                line.close()
            assert "error" in answer or "shown" in answer, (note, answer)
            assert viewer.process.poll() is None, note
            return answer
        assert "error" not in ask(item["arrays"], item["meta"], "as it is")
        for i, array in bent(item):
            ask([array if k == i else a for k, a in enumerate(item["arrays"])], item["meta"], (i, array.dtype.str, array.shape))
        ask(item["arrays"], {}, "no meta")
        ask([], item["meta"], "no arrays")
        ask(item["arrays"] * 2, item["meta"], "twice")
        for key in item["meta"]:
            ask(item["arrays"], {k: v for k, v in item["meta"].items() if k != key}, "without %s" % key)
        assert "error" not in ask(item["arrays"], item["meta"], "as it is, at the end")
    finally:
        viewer.close()
