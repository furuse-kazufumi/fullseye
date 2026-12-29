# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""False colours for the windows: which colour a value gets, and the bar beside the picture that says so. The numbers are never changed.

The first half needs only NumPy: :func:`settings` (what the person or the AI asks for, checked), :func:`coloured` (numbers -> RGB) and
:func:`bar` (the colour bar with ticks, histogram and the two ends, as a :class:`fullseye_diagram_format.Drawing`). The second half is the strip in
the window (:func:`strip_class`).

Values below and above the range and those that are no numbers get colours of their own, chosen as far as possible from those of the table.
"""
from __future__ import annotations

import math
import re

import numpy as np

import fullseye_view_levels
from fullseye_view_paint import _guard_paint

COUNT = 256
#: name -> (group, what the group is for). ``even``: equal steps of the value look equally large, and the brightness only rises, so it can be read without
#: seeing red and green apart and on a grey printer (measured in the tests). turbo shows more detail, but neither is true of it.
GROUPS = {"viridis": "even", "cividis": "even", "inferno": "even", "gray": "even", "turbo": "vivid", "coolwarm": "zero", "twilight": "angle"}
ALIASES = {"grey": "gray", "diverging": "coolwarm", "zero": "coolwarm", "cyclic": "twilight", "angle": "twilight", "phase": "twilight"}
OPTIONS = ("lut", "range", "unit", "steps", "reverse")
_tables = {}


def _lab(rgb):
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    x = linear @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / np.array([0.9505, 1.0, 1.089])
    f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def table(name):
    """The 256 colours of a table, (256, 3) from 0 to 1. The colours are those of ``imgio.apply_cmap``; except for turbo they are placed so that
    neighbours are equally far apart in CIELAB (the tables there have a few corner points and uneven steps)."""
    if name not in _tables:
        import imgio
        fine = imgio.apply_cmap(np.linspace(0, 1, 4096)[None], name, 0.0, 1.0)[0]
        if GROUPS[name] != "vivid":
            halves = [fine[:2048], fine[2048:]] if GROUPS[name] in ("zero", "angle") else [fine]      # the middle stays in the middle
            parts = []
            for i, half in enumerate(halves):
                way = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(_lab(half), axis=0), axis=1))])
                want = np.linspace(0, way[-1], COUNT // len(halves))
                parts.append(np.stack([np.interp(want, way, half[:, c]) for c in range(3)], 1))
            fine = np.concatenate(parts)
        else:
            fine = fine[np.linspace(0, 4095, COUNT).round().astype(int)]
        _tables[name] = fine
    return _tables[name]


_MARKS = {"magenta": (1.0, 0.0, 0.85), "cyan": (0.0, 0.95, 1.0), "red": (1.0, 0.1, 0.1), "lime": (0.3, 1.0, 0.1), "white": (1.0, 1.0, 1.0),
          "black": (0.0, 0.0, 0.0), "grey": (0.5, 0.5, 0.5), "orange": (1.0, 0.55, 0.0), "blue": (0.1, 0.25, 1.0), "brown": (0.45, 0.25, 0.1)}


def outside(name):
    """``{"under": rgb, "over": rgb, "nan": rgb}``: the colours for what the table does not hold."""
    if name == "gray":                                           # on grey any hue stands out: quiet ones, not neon
        return {"over": (0.93, 0.42, 0.22), "under": (0.24, 0.42, 0.72), "nan": (0.80, 0.35, 0.90)}
    taken, found = _lab(table(name)), {}
    for what in ("over", "under", "nan"):
        best = max((c for c in _MARKS.values() if c not in found.values()), key=lambda c: np.linalg.norm(taken - _lab(np.array(c)), axis=1).min())
        found[what] = best
        taken = np.concatenate([taken, _lab(np.array([best]))])
    return found


def number(value, what):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = math.nan
    if not math.isfinite(value):
        raise ValueError("%s is a number, for example 2.5" % what)
    return value


def limits(value, array):
    """``(low, high)`` from "0,2.5", (0, 2.5), "2%,98%" or "full"."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("full", "all", "auto"):
            return whole(array)
        value = [p for p in re.split(r"[\s,;:]+", text.replace("..", ",")) if p]
    if not isinstance(value, (list, tuple, np.ndarray)) or len(value) != 2:
        raise ValueError("range is two numbers such as 0,2.5, two percentiles such as 2%,98%, or full")
    shares = [isinstance(v, str) and v.endswith("%") for v in value]
    if any(shares):
        if not all(shares):
            raise ValueError("range mixes a number and a percentile: give 0,2.5 or 2%,98%")
        low, high = (number(v[:-1], "a percentile") for v in value)
        if not 0 <= low < high <= 100:
            raise ValueError("percentiles go from 0 to 100, the smaller one first: 2%,98%")
        good = array[np.isfinite(array)]
        low, high = (float(v) for v in np.percentile(good, [low, high])) if good.size else (0.0, 1.0)
        return (low, high) if high > low else whole(array)
    low, high = (number(v, "an end of the range") for v in value)
    if not low < high:
        raise ValueError("the range begins with its smaller number: %g,%g" % (min(low, high), max(low, high) if low != high else low + 1))
    return low, high


def whole(array):
    good = array[np.isfinite(array)] if array.dtype.kind == "f" else array
    if not good.size:
        return 0.0, 1.0
    low, high = float(good.min()), float(good.max())
    return (low, high) if high > low else (low - 0.5, high + 0.5)


def settings(array, lut=None, range=None, unit=None, steps=None, reverse=None, old=None):      # noqa: A002 - the name of the option
    """The checked settings as a small dict, or ``None`` when no false colours are wanted. *old*: those of the window, which stay where nothing new is
    said. Data with both signs get the table around zero by themselves (``lut="auto"``)."""
    if lut is None and range is None and unit is None and steps is None and reverse is None:
        return old
    if isinstance(lut, str) and lut.strip().lower() in ("none", "off"):
        return None
    if array.ndim != 2 or array.dtype.kind not in "buif":
        raise ValueError("this picture has colours of its own (shape %s). To change its brightness or contrast change the numbers (scale or gamma) and show the result, or show "
                         "one channel: false colours need one number for each pixel" % "x".join(map(str, array.shape)))
    result = dict(old) if old else {"lut": None, "unit": "", "steps": 0, "reverse": False, "low": None, "high": None}
    name = str(lut if lut is not None else result["lut"] or "auto").strip().lower()
    if name.endswith("_r"):
        name, reverse = name[:-2], True if reverse is None else reverse
    name = ALIASES.get(name, name)
    low, high = whole(array)
    signed = low < 0 < high
    if name == "auto":
        name = "coolwarm" if signed else "viridis"
    if name not in GROUPS:
        raise ValueError("no colour table is called %r: use %s, none or auto" % (lut, ", ".join(GROUPS)))
    fresh = result["low"] is None or lut is not None and GROUPS[name] == "zero" != GROUPS.get(result["lut"])
    result["lut"] = name
    if range is not None:
        result["low"], result["high"] = limits(range, array)
    elif fresh:
        most = max(abs(low), abs(high))
        result["low"], result["high"] = (-most, most) if GROUPS[name] == "zero" and signed else (low, high)      # zero lies in the middle
    if unit is not None:
        result["unit"] = str(unit)[:20]
    if steps is not None:
        count = 0 if str(steps).strip().lower() in ("0", "none", "off", "false") else int(number(steps, "steps"))
        if count and not 2 <= count <= 64:
            raise ValueError("steps goes from 2 to 64, or 0 for a smooth table")
        result["steps"] = count
    if reverse is not None:
        result["reverse"] = reverse if isinstance(reverse, bool) else str(reverse).strip().lower() in ("1", "true", "yes", "on")
    return result


def ramp(how):
    """The 256 colours as they are used: reversed, in steps."""
    colours = table(how["lut"])
    if how.get("reverse"):
        colours = colours[::-1]
    if how.get("steps"):
        n = how["steps"]
        colours = colours[np.round(np.floor(np.arange(COUNT) * n / COUNT) * (COUNT - 1) / (n - 1)).astype(int)]
    return colours


def coloured(array, how):
    """(H, W, 3) uint8 for the numbers *array*."""
    special = outside(how["lut"])
    colours = np.round(np.concatenate([ramp(how), [special["under"], special["over"], special["nan"]]]) * 255).astype(np.uint8)
    low, high = how["low"], how["high"]
    out = np.empty((*array.shape, 3), np.uint8)
    rows = max(1, (1 << 20) // max(1, array.shape[1]))
    for start in range(0, array.shape[0], rows):
        part = array[start:start + rows].astype(np.float64)
        with np.errstate(invalid="ignore", over="ignore"):
            t = (part / 4 - low / 4) / (high / 4 - low / 4) * COUNT                      # / 4: the difference of two huge numbers stays finite
            index = np.clip(np.nan_to_num(t, nan=0.0, posinf=COUNT, neginf=0.0), 0, COUNT - 1).astype(np.int64)
            index[part < low], index[part > high], index[np.isnan(part)] = COUNT, COUNT + 1, COUNT + 2
        out[start:start + rows] = colours[index]
    return out


def ticks(low, high, most=7):
    """Round numbers between the ends."""
    raw = (high - low) / max(1, most)
    if not raw > 0 or not math.isfinite(raw):
        return [low]
    size = 10.0 ** math.floor(math.log10(raw))
    step = next(f * size for f in (1, 2, 2.5, 5, 10) if f * size >= raw * (1 - 1e-9))
    first = math.ceil(low / step - 1e-9)
    return [round(i * step, 12 - math.floor(math.log10(step))) + 0.0 for i in range(first, first + most + 3) if i * step <= high + step * 1e-9]


def span(array, how):
    """What the bar covers: the values of the picture and the two ends, so that an end can also be pulled outwards."""
    low, high = whole(array)
    low, high = min(low, how["low"]), max(high, how["high"])
    more = (high / 4 - low / 4) * 0.12
    return max(low - more, -8e307), min(high + more, 8e307)      # their difference stays a finite number


def histogram(array, covered, bins=128):
    good = array[np.isfinite(array)] if array.dtype.kind == "f" else array
    if good.size > 2_000_000:
        good = good.reshape(-1)[::good.size // 1_000_000]
    counts, edges = fullseye_view_levels.histogram(good, bins, *covered)
    if len(counts) == bins:
        return counts
    middles = covered[0] + (np.arange(bins) + 0.5) / bins * (covered[1] - covered[0])
    return counts[np.clip(np.searchsorted(edges, middles, "right") - 1, 0, len(counts) - 1)]      # fewer values than places: broader bars


WIDTH = 108
_TOP, _LEFT, _BAR = 26, 34, 20


def place(value, covered, height):
    """The y of a value in a bar of this height."""
    return _TOP + (covered[1] - min(max(value, covered[0]), covered[1])) / (covered[1] - covered[0]) * (height - 2 * _TOP)


def worth(y, covered, height):
    return covered[1] - (y - _TOP) / max(1, height - 2 * _TOP) * (covered[1] - covered[0])


def _short(value):
    return "%.4g" % value


def bar(how, covered, counts, height, has=("under", "over"), dark=False):
    """The colour bar as a drawing of ``WIDTH`` x *height*: histogram, colours, the two ends, ticks with their unit."""
    from fullseye_diagram_format import Drawing, Line, Shape, Text
    ink, soft, ground = ("#e6e6e6", "#8a94a0", "#1b1f24") if dark else ("#202020", "#808890", "#ffffff")
    colours, special = ramp(how), outside(how["lut"])

    def hexed(rgb):
        return "#%02x%02x%02x" % tuple(int(round(float(v) * 255)) for v in rgb)
    parts = [Shape("ground", 0, 0, WIDTH, height, fill=ground, stroke="none")]
    top, bottom = _TOP, height - _TOP
    if len(counts) and max(counts):                              # the tallest one reaches the left edge; the root shows the small ones, too
        most, size = math.sqrt(max(counts)), (bottom - top) / len(counts)
        outline = [[_LEFT - 4, bottom]]
        for i, count in enumerate(counts):
            x = _LEFT - 4 - (_LEFT - 8) * math.sqrt(count) / most
            outline += [[x, bottom - i * size], [x, bottom - (i + 1) * size]]
        outline.append([_LEFT - 4, top])
        parts.append(Shape("histogram", form="polygon", points=[[round(x, 2), round(y, 2)] for x, y in outline], fill=soft, stroke="none"))
    high, low = place(how["high"], covered, height), place(how["low"], covered, height)
    parts.append(Shape("over", _LEFT, top, _BAR, max(0.0, high - top), fill=hexed(special["over"]), stroke="none"))
    parts.append(Shape("under", _LEFT, low, _BAR, max(0.0, bottom - low), fill=hexed(special["under"]), stroke="none"))
    count = how["steps"] or min(COUNT, max(2, int(low - high)))
    for i in range(count):                                       # from the upper end down; each reaches under the next one: no seams
        y = high + (low - high) * i / count
        colour = colours[min(COUNT - 1, int((1 - (i + 0.5) / count) * COUNT))]
        parts.append(Shape("c%d" % i, _LEFT, round(y, 2), _BAR, round(low - y, 2), fill=hexed(colour), stroke="none"))
    parts.append(Shape("frame", _LEFT, top, _BAR, bottom - top, fill="none", stroke=soft, width=1.0))
    ends = {"high": (high, how["high"]), "low": (low, how["low"])}
    for name, (y, _value) in ends.items():
        parts.append(Line("end " + name, [[_LEFT - 5, y], [_LEFT + _BAR + 5, y]], stroke=ink, width=2.0))
        parts.append(Shape("grip " + name, form="polygon", points=[[_LEFT + _BAR + 5, y], [_LEFT + _BAR + 11, y - 4], [_LEFT + _BAR + 11, y + 4]], fill=ink,
                           stroke="none"))
    at = _LEFT + _BAR + 13
    for name, (y, value) in ends.items():
        parts.append(Text("text " + name, at, y, _short(value), size=11, anchor="start", bold=True, color=ink))
    for value in ticks(*covered, most=max(2, int((bottom - top) / 34))):
        y = place(value, covered, height)
        if top <= y <= bottom and all(abs(y - e) > 13 for e, _value in ends.values()):
            parts.append(Line("tick %g" % value, [[_LEFT + _BAR, y], [_LEFT + _BAR + 5, y]], stroke=soft, width=1.0))
            parts.append(Text("number %g" % value, at, y, _short(value), size=11, anchor="start", color=ink))
    if how["unit"]:
        parts.append(Text("unit", WIDTH / 2, 10, "[%s]" % how["unit"], size=11, color=ink))
    return Drawing("other", "colours", parts)


def bar_image(drawing, height, scale=1.0, dark=False):
    """The drawing as an RGB array, exactly ``WIDTH`` x *height* times *scale*."""
    from fullseye_diagram_model import DiagramModel
    model = DiagramModel(drawing)
    picture = model.picture(scale, "dark" if dark else "light", marks=False).convert("RGB")
    x, y = (round(-v * scale) for v in model.bounds[:2])
    return np.asarray(picture)[y:y + round(height * scale), x:x + round(WIDTH * scale)].copy()


def with_bar(array, how):
    """The picture as shown with its bar at the right, for copying and "save as shown". Small pictures are enlarged until the bar can be read."""
    shown = coloured(array, how)
    factor = max(1, math.ceil(240 / max(1, shown.shape[0])))
    if factor > 1:
        shown = shown.repeat(factor, 0).repeat(factor, 1)
    scale = max(1.0, shown.shape[0] / 640)
    height = round(shown.shape[0] / scale)
    covered = span(array, how)
    strip = bar_image(bar(how, covered, histogram(array, covered), height), height, shown.shape[0] / height)
    side = np.full((shown.shape[0], strip.shape[1], 3), 255, np.uint8)
    side[:strip.shape[0]] = strip[:shown.shape[0]]
    return np.concatenate([shown, side], 1)


COMMANDS = "lut NAME (%s, auto, none), range LOW,HIGH (or 2%%,98%%, full), steps N, reverse, unit TEXT, colours" % ", ".join(GROUPS)


def command(text, array, old):
    """The settings after a line such as ``lut turbo; range 0,2.5``."""
    words = text if isinstance(text, str) else " ".join(map(str, text if isinstance(text, (list, tuple)) else ()))
    parts = [p.split(None, 1) for p in words.split(";") if p.strip()]
    if not parts:
        raise ValueError("what? %s" % COMMANDS)
    how = old
    for word, *rest in parts:
        word, value = word.lower(), rest[0].strip() if rest else None
        if word in ("lut", "range", "steps", "unit") and value:
            how = settings(array, old=how, **{word: value})
        elif word == "reverse":
            how = settings(array, old=how, reverse=value if value else not (how or {}).get("reverse"))
        elif word not in ("colours", "colors", "state") or value:
            raise ValueError("%r is no command here. Known: %s" % (" ".join([word, *rest])[:60], COMMANDS))
    return how


def sentence(how):
    if not how:
        return "no false colours"
    return "colours %s%s from %s to %s%s%s" % (how["lut"], " reversed" if how["reverse"] else "", _short(how["low"]), _short(how["high"]),
                                               " " + how["unit"] if how["unit"] else "", ", %d steps" % how["steps"] if how["steps"] else "")


# words of the strip; English is the key: ja, zh, tw, ko, de, hi (not read by native speakers)
WORDS = {
    "Drag an end: other limits · Double click: the whole range": (
        "端を引く: 範囲を変える · ダブルクリック: 全範囲", "拖动一端: 改变范围 · 双击: 全范围", "拖曳一端: 改變範圍 · 按兩下: 全範圍", "끝을 끌기: 범위 변경 · 두 번 클릭: 전체 범위",
        "Ende ziehen: andere Grenzen · Doppelklick: ganzer Bereich", "सिरा खींचें: सीमा बदलें · डबल क्लिक: पूरी सीमा"),
    "Right button: other colours": ("右クリック: ほかの色", "右键: 其他颜色", "右鍵: 其他顏色", "오른쪽 버튼: 다른 색", "Rechte Taste: andere Farben", "दायाँ बटन: अन्य रंग"),
    "even steps, also without red and green": ("等間隔に見える・色覚によらず読める", "等距感知・色觉障碍也可读", "等距感知・色覺障礙也可讀", "균등한 단계, 색각과 무관",
                                                 "gleiche Stufen, auch bei Rotgrünschwäche", "समान चरण, वर्णांधता में भी"),
    "vivid, steps not even": ("鮮やか・等間隔ではない", "鲜艳・非等距", "鮮豔・非等距", "선명, 균등하지 않음", "bunt, Stufen nicht gleich", "चटक, चरण असमान"),
    "around zero": ("0 が中央", "以零为中心", "以零為中心", "0이 가운데", "um null", "शून्य के आसपास"),
    "angle, phase": ("角度・位相", "角度・相位", "角度・相位", "각도・위상", "Winkel, Phase", "कोण, कला"),
    "Reverse": ("反転", "反转", "反轉", "반전", "Umkehren", "उलटें"),
    "Equal steps": ("段階表示", "分级显示", "分級顯示", "단계 표시", "Gleiche Stufen", "समान चरण"),
    "smooth": ("なめらか", "平滑", "平滑", "부드럽게", "stufenlos", "सतत"),
    "Full range": ("全範囲", "全范围", "全範圍", "전체 범위", "Ganzer Bereich", "पूरी सीमा"),
    "Colours off": ("色を付けない", "关闭伪彩色", "關閉偽彩色", "색 끄기", "Farben aus", "रंग बंद"),
    "False colours": ("疑似カラー", "伪彩色", "偽彩色", "의사 색상", "Falschfarben", "कृत्रिम रंग"),
    "colours assigned: %s": ("色は割り当て: %s", "颜色为指定: %s", "顏色為指定: %s", "색은 지정됨: %s", "Farben zugeordnet: %s", "रंग निर्धारित: %s"),
}
_GROUP_WORDS = {"even": "even steps, also without red and green", "vivid": "vivid, steps not even", "zero": "around zero", "angle": "angle, phase"}


def tr(text):
    from fullseye_view_widget import language
    code = language()
    return WORDS[text][("ja", "zh", "tw", "ko", "de", "hi").index(code)] if text in WORDS and code != "en" else text


_classes = {}


def fill_menu(menu, how, change, QtGui, QtCore):
    """The colour tables with small previews, reverse, steps, full range, off. *change* gets the new options."""
    group = None
    for name, kind in GROUPS.items():
        if kind != group:
            menu.addSection(tr(_GROUP_WORDS[kind]))
            group = kind
        look = np.repeat(np.round(table(name)[None, ::4] * 255).astype(np.uint8), 12, 0).copy()
        picture = QtGui.QImage(look.data, look.shape[1], look.shape[0], look.shape[1] * 3, QtGui.QImage.Format.Format_RGB888).copy()
        action = menu.addAction(QtGui.QIcon(QtGui.QPixmap.fromImage(picture)), name)
        action.setCheckable(True)
        action.setChecked(bool(how) and how["lut"] == name)
        action.triggered.connect(lambda _on=False, n=name: change(lut=n))
    menu.addSeparator()
    if not how:
        return
    action = menu.addAction(tr("Reverse"))
    action.setCheckable(True)
    action.setChecked(how["reverse"])
    action.triggered.connect(lambda on: change(reverse=on))
    more = menu.addMenu(tr("Equal steps"))
    for n in (0, 4, 6, 8, 10, 12, 16):
        one = more.addAction(str(n) if n else tr("smooth"))
        one.setCheckable(True)
        one.setChecked(how["steps"] == n)
        one.triggered.connect(lambda _on=False, n=n: change(steps=n))
    menu.addAction(tr("Full range")).triggered.connect(lambda: change(range="full"))
    menu.addAction(tr("Colours off")).triggered.connect(lambda: change(lut="none"))


def strip_class(QtWidgets, QtGui, QtCore):
    """The strip at the right edge: drag an end, double click for the full range, right click for the tables."""
    if "strip" in _classes:
        return _classes["strip"]
    import studio_theme

    class ColourStrip(QtWidgets.QWidget):
        changed = QtCore.Signal(dict)                            # options for settings()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.how, self.array, self.covered, self.counts, self.value, self.held, self._look = None, None, (0.0, 1.0), (), None, None, None
            self.setFixedWidth(WIDTH)
            self.setMouseTracking(True)
            import fullseye_view_tips as tips
            tips.watch(self, lambda _point: [], hint=lambda _point: (self.rect(), tr("Drag an end: other limits · Double click: the whole range") + "\n" + tr("Right button: other colours"))
                       if self.how and not self.held else None)
            self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            self.hide()

        def set(self, array, how):
            fresh = array is not self.array
            self.array, self.how, self._look = array, how, None
            if how:
                covered = span(array, how)
                if self.held is None and (fresh or covered != self.covered):       # while an end is dragged the scale stays
                    self.covered, self.counts = covered, histogram(array, covered)
                self.setAccessibleName(sentence(how))
            self.setVisible(bool(how))
            self.update()

        def mark(self, value):
            """The value under the mouse in the picture, or ``None``."""
            if value != self.value:
                self.value = value
                self.update()

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                if not self.how or self.height() < 80:
                    p.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("chrome")))
                    return
                ratio = self.devicePixelRatioF()
                key = self.height(), ratio
                if self._look is None or self._look[0] != key:
                    dark = QtGui.QColor(studio_theme.colour("chrome")).lightness() < 128
                    look = bar_image(bar(self.how, self.covered, self.counts, self.height(), dark=dark), self.height(), ratio, dark)
                    image = QtGui.QImage(look.data, look.shape[1], look.shape[0], look.shape[1] * 3, QtGui.QImage.Format.Format_RGB888).copy()
                    image.setDevicePixelRatio(ratio)
                    self._look = key, image
                p.drawImage(0, 0, self._look[1])
                if self.value is not None and math.isfinite(self.value):
                    y = min(max(place(self.value, self.covered, self.height()), _TOP), self.height() - _TOP)
                    for colour, wide in (("#000000", 3), ("#ffffff", 1)):
                        p.setPen(QtGui.QPen(QtGui.QColor(colour), wide))
                        p.drawLine(QtCore.QPointF(_LEFT - 3, y), QtCore.QPointF(_LEFT + _BAR + 3, y))

        def near(self, y):
            """The end under the mouse: "low", "high" or ``None``."""
            far = {n: abs(place(self.how[n], self.covered, self.height()) - y) for n in ("high", "low")}
            name = min(far, key=far.get)
            return name if far[name] <= 8 else None

        def mousePressEvent(self, event):
            if self.how and event.button() == QtCore.Qt.MouseButton.LeftButton:
                self.held = self.near(event.position().y())

        def mouseMoveEvent(self, event):
            if not self.how:
                return
            y = event.position().y()
            self.setCursor(QtCore.Qt.CursorShape.SplitVCursor if self.held or self.near(y) else QtCore.Qt.CursorShape.ArrowCursor)
            if self.held:
                value, least = min(max(worth(y, self.covered, self.height()), self.covered[0]), self.covered[1]), (self.covered[1] - self.covered[0]) / 200
                low, high = self.how["low"], self.how["high"]
                low, high = (min(value, high - least), high) if self.held == "low" else (low, max(value, low + least))
                self.changed.emit({"range": (low, high)})

        def mouseReleaseEvent(self, _event):
            if self.held:
                self.held = None
                self.set(self.array, self.how)

        def mouseDoubleClickEvent(self, event):
            if self.how and event.button() == QtCore.Qt.MouseButton.LeftButton:
                self.held = None
                self.changed.emit({"range": "full"})

        def contextMenuEvent(self, event):
            self.menu = QtWidgets.QMenu(self)
            fill_menu(self.menu, self.how, lambda **more: self.changed.emit(more), QtGui, QtCore)
            self.menu.popup(event.globalPos())

    _classes["strip"] = ColourStrip
    return ColourStrip
