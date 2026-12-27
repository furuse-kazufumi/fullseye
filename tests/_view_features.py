"""A small scene with known sizes for the tests of the feature window."""
import numpy as np
import pytest


@pytest.fixture
def scene():
    """Three rectangles and a disc with a hole; the picture has another grey value in each."""
    labels = np.zeros((100, 140), np.int32)
    labels[10:20, 10:30] = 3                                     # 20 x 10 = 200
    labels[40:70, 10:20] = 7                                     # 10 x 30 = 300
    labels[80:84, 60:64] = 9                                     # 4 x 4 = 16
    y, x = np.mgrid[:100, :140]
    r = np.hypot(y - 40, x - 90)
    labels[(r <= 20) & (r >= 5)] = 12
    picture = np.full(labels.shape, 20, np.uint8)
    for number, grey in ((3, 100), (7, 150), (9, 200), (12, 250)):
        picture[labels == number] = grey
    return labels, picture


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(scope="module")
def pane_type(app):
    from PySide6 import QtCore, QtGui, QtWidgets
    from fullseye_view_features_pane import pane_class
    return pane_class(QtWidgets, QtGui, QtCore)


@pytest.fixture
def pane(app, pane_type, scene):
    from fullseye_view_features_model import pack
    pane = pane_type()
    pane.resize(1000, 500)
    pane.show()
    pane.set_content(pack(scene[0], image=scene[1]), 1)
    app.processEvents()
    yield pane
    pane.release()
    pane.close()
    pane.deleteLater()
    app.processEvents()
