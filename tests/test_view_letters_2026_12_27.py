"""Every text in the regions window can be read, in both colour schemes, also when the pane stands in a program that has no colours of ours."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtWidgets")

CODE = r'''
import sys
import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
import studio_theme
studio_theme.set_current(sys.argv[1])
app = QtWidgets.QApplication([])
if sys.argv[2] == "sheet":
    app.setStyleSheet(studio_theme.build_qss(lang="en", text_px=QtGui.QFontMetrics(app.font()).height()))
import fullseye_view_conditions as C
from fullseye_view_features_model import pack
from fullseye_view_features_pane import pane_class
lab = np.zeros((90, 120), np.int32); lab[10:20, 10:30] = 3; lab[40:70, 10:20] = 7; lab[80:84, 60:64] = 9; lab[30:60, 60:100] = 12
p = pane_class(QtWidgets, QtGui, QtCore)(); p.resize(1200, 800); p.show(); p.set_content(pack(lab), 1)
p.set_where("area > 20 and area / perimeter > 1"); p.show_board(True); p.show_names(True)
p.board.show_proposal(C.Proposal("eccentricity > 0.43", {}, note="note")); app.processEvents(); app.processEvents()
im = p.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
a = np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine())[:, :im.width() * 3].reshape(im.height(), im.width(), 3) / 255.0
light = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4) @ [.2126, .7152, .0722]
low, seen = [], 0
for w in p.findChildren(QtWidgets.QWidget):
    if not isinstance(w, (QtWidgets.QLabel, QtWidgets.QAbstractButton, QtWidgets.QLineEdit)) or not w.isVisible() or not w.isEnabled() or not w.text().strip():
        continue
    q = w.mapTo(p, QtCore.QPoint(0, 0))
    part = light[max(0, q.y() + 3):q.y() + w.height() - 3, max(0, q.x() + 3):q.x() + w.width() - 3]
    if part.size >= 20:
        seen, ground = seen + 1, np.median(part)
        if max((part.max() + .05) / (ground + .05), (ground + .05) / (part.min() + .05)) < 3:
            low.append(w.text())
print("SEEN", seen, "LOW", low)
'''


@pytest.mark.parametrize("theme", ["instrument", "panel"])
@pytest.mark.parametrize("how", ["sheet", "bare"])
def test_every_text_can_be_read(theme, how):
    root = Path(__file__).resolve().parents[1]
    out = subprocess.run([sys.executable, "-c", CODE, theme, how], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=root,
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "FULLSEYE_LANG": "en", "PYTHONPATH": str(root), "PYTHONIOENCODING": "utf-8"})
    assert out.returncode == 0, out.stderr[-1500:]
    words = out.stdout.split()
    assert int(words[words.index("SEEN") + 1]) >= 20 and out.stdout.rstrip().endswith("LOW []"), out.stdout
