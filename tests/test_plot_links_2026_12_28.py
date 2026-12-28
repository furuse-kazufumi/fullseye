"""Charts from files, values beside a limit, and the link of a chart with a window of pictures or of regions."""
import numpy as np
import pytest
from _view_desk import ai, desk, empty_clipboard  # noqa: F401

import fullseye_plot as fp


def plate():
    labels = np.zeros((60, 90), np.int32)
    for i in range(6):
        labels[10 + 25 * (i // 3):20 + 25 * (i // 3), 10 + 28 * (i % 3):20 + i + 28 * (i % 3)] = 2 * i + 1           # numbers with gaps
    return np.where(labels > 0, 200, 40).astype(np.uint8), labels, np.array([(labels == n).sum() for n in np.unique(labels)[1:]], float)


# -- files ----------------------------------------------------------------------------------------- #
def test_csv_files(tmp_path):
    rows = [("L1", "1.25", "A"), ("L2", "", "B"), ("L3", "1.31", "A"), ("L4", "1.28", "B")]
    plain, german = tmp_path / "a.csv", tmp_path / "b.csv"
    plain.write_text("lot,mm,line\n" + "\n".join(",".join(r) for r in rows), "utf-8")
    german.write_text("lot;mm;line\n" + "\n".join(";".join(r).replace(".", ",") for r in rows), "utf-8")
    for path in (plain, german, str(plain)):
        p = fp.plot(path, "individuals", names="lot")                                      # one column of numbers: it needs no value=
        assert p.table["value"] == [1.25, None, 1.31, 1.28] and p.table["name"][2] == "L3" and p.quantity == "mm"
    assert fp.plot(plain, "box", value="mm", by="line").table["n"] == [2, 1] and fp.plot(plain, "pareto", by="line").table["sum"] == [2, 2]
    one = tmp_path / "one.csv"
    one.write_text("3.1\n3.4\n3.2\n", "utf-8")
    assert fp.plot(one).values.tolist() == [3.1, 3.4, 3.2]
    p = fp.plot(np.arange(5.0) ** 2, "individuals", names=list("abcde"))                    # what was saved can be read again
    p.save(tmp_path / "c.csv")
    assert fp.plot(tmp_path / "c.csv", "individuals", value="value", names="name").table == p.table
    two = tmp_path / "two.csv"
    two.write_text("a,b\n1,2\n3,4\n", "utf-8")
    for data, more, text in ((two, {}, "which column"), (two, {"value": "c"}, "no column"), (tmp_path / "x.png", {}, "name of a .csv")):
        with pytest.raises(ValueError, match=text):
            fp.plot(data, "individuals", **more)
    with pytest.raises(OSError):
        fp.plot(tmp_path / "none.csv")


# -- beside a limit ------------------------------------------------------------------------------------ #
def test_a_value_that_looks_equal_to_its_limit_is_explained():
    x = np.r_[10 + 0.02 * np.random.default_rng(2).standard_normal(30), 10.120094, 10.12]
    for kind in ("box", "capability"):
        p = fp.plot(x, kind, usl=10.12, lsl=9.9)
        assert 30 in {o["row"] for o in p.outside if "above USL" in o["reasons"]} and 31 not in {o["row"] for o in p.outside if "above USL" in o["reasons"]}
        assert any("31: 10.120094 (USL 10.120, +0.000094)" in n for n in p.notes), p.notes
        assert any("Exactly at the limit counts as inside, no. 32" in n for n in p.notes)
    assert not any("Outside by less" in n for n in fp.plot(np.r_[x[:30], 10.2], "box", usl=10.12).notes)


# -- links ----------------------------------------------------------------------------------------------- #
@pytest.fixture
def pair(monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    monkeypatch.setenv("FULLSEYE_LANG", "en")
    from PySide6 import QtCore, QtGui, QtWidgets

    from fullseye_plot_pane import pane_class
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test"])
    made = []

    def build(plot, other):
        pane = pane_class(QtWidgets, QtGui, QtCore)()
        pane.resize(700, 400)
        pane.set_content(fp.pack(plot), 1)
        other.resize(600, 420)
        for one in (pane, other):
            one.show()
        app.processEvents()
        made.extend((pane, other))
        pane.follow(other)
        return pane, other
    yield build, (QtWidgets, QtGui, QtCore), app
    for one in made:
        one.release()
        one.close()
    app.processEvents()


def test_link_with_a_picture(pair):
    build, qt, app = pair
    from fullseye_view_kinds import pack
    from fullseye_view_widget import pane_class as picture_class
    picture, labels, areas = plate()
    other = picture_class(*qt)()
    other.set_content(pack(picture), 1)
    p = fp.plot(areas, "individuals", image="window:plate", regions=labels)
    assert fp.pack(p)["meta"]["source"] == "window:plate"
    pane, other = build(p, other)
    QtCore = qt[2]
    import _demo_chart as demo

    def seen():
        app.processEvents()
        q = other.canvas.viewport().grab().toImage().convertToFormat(qt[1].QImage.Format.Format_RGB32)
        return np.frombuffer(q.constBits(), np.uint8).reshape(q.height(), q.bytesPerLine() // 4, 4)[:, :q.width(), :3].astype(int)
    before = seen()
    pane.command("select 5")                                                                # chart -> picture
    change = np.abs(seen() - before).sum(2) > 60
    ys, xs = np.nonzero(change)
    ratio = other.canvas.viewport().devicePixelRatioF()
    corner = other.canvas.mapFromScene(QtCore.QPointF(38, 35))
    assert change.any() and abs(xs.min() / ratio - corner.x()) < 8 and xs.max() / ratio < other.canvas.mapFromScene(QtCore.QPointF(56, 35)).x()
    spot = other.canvas.mapFromScene(QtCore.QPointF(70, 14))                                # picture -> chart: the third region
    for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        demo.mouse(other.canvas.viewport(), kind, spot.x(), spot.y())
    assert pane.marked()["rows"] == [2] and pane.marked()["pictures"] == [5]                # its number in the label image
    pane.release()
    assert not [i for i in other.canvas.scene().items() if type(i).__name__ == "Frames"]


def test_link_with_a_table_of_regions(pair):
    build, qt, app = pair
    from fullseye_view_features_pane import pane_class as features_class
    from fullseye_view_kinds import pack
    _picture, labels, areas = plate()
    other = features_class(*qt)()
    other.set_content(pack(labels, kind="features"), 1)
    pane, other = build(fp.plot(areas, "individuals", image="window:table"), other)
    pane.command("select 2,4")
    assert other.model.numbers[other.model.selected].tolist() == [3, 7]
    other._chosen(lambda: other.model.select_rows([5]))
    assert pane.marked()["rows"] == [5]
    pane.clear()
    assert not other.model.selected.any()
    pane.set_content(fp.pack(fp.plot(areas[:4], "individuals", image="window:table")), 2)
    with pytest.raises(ValueError, match="6 regions, the chart 4 values"):
        pane.follow(other)


def test_links_through_show(desk):  # noqa: F811
    import fullseye_view as view
    picture, labels, areas = plate()
    view.show(picture, window="plate")
    before = desk.look("plate")[0].astype(int)
    view.show(areas, kind="individuals", image="window:plate", regions=labels, window="areas")
    view.windows("do", "areas", what="select 5")
    assert (np.abs(desk.look("plate")[0] - before).sum(2) > 60).any()                       # the viewer, a process of its own, has linked the two
    alone = view.show(areas, kind="individuals", image="window:nobody", regions=labels, window="alone")
    assert "there is no window nobody" in str(alone)


def test_an_ai_opens_a_chart_of_a_file(ai):  # noqa: F811
    from PIL import Image
    picture, labels, areas = plate()
    (ai.root / "a.csv").write_text("hole,area\n" + "\n".join("H%d,%g" % (i, a) for i, a in enumerate(areas)), "utf-8")
    Image.fromarray(picture).save(ai.root / "p.png")
    Image.fromarray(labels.astype(np.uint8)).save(ai.root / "l.png")
    result, text = ai.call("fullseye_show", path="p.png", window="plate")
    assert not result.get("isError"), text
    result, text = ai.call("fullseye_show", path="a.csv", kind="individuals", options={"value": "area", "image": "window:plate", "regions": "l.png"}, window="areas")
    assert not result.get("isError") and "UCL" in text and "no window" not in text, text
    result, text = ai.call("fullseye_windows", action="do", window="areas", what="select 5")
    assert not result.get("isError") and "selected no. 5" in text, text
    with pytest.raises(Exception, match="name columns of the table; it has hole, area.*header="):
        ai.call("fullseye_show", path="a.csv", kind="box", options={"value": "area", "by": "nothing"}, window="b")
