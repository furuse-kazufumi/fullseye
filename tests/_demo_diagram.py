"""Draws the diagram window off screen into PNG files: ``QT_QPA_PLATFORM=offscreen python demo_diagram.py [folder]``.

The drawing functions here are small on purpose, one per kind of diagram, only for this demo and the tests: real ones come from other
modules. What they draw is real: how ``fullseye show`` decides and talks (from the sources of the window service), an SPI transfer bit by
bit, and for the large one the imports inside the installed packages, read from their files.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from fullseye_diagram_format import Axis, Drawing, Line, Shape, Signal, Step, Text, text_width


# --------------------------------------------------------------------------- #
# one small drawing function per kind
# --------------------------------------------------------------------------- #
FLOW = """
file([fullseye show FILE]) --> read[read the file]
read --> kind{a drawing?}
kind -- yes --> pack[check and pack as JSON]
kind -- no --> picture[pack as picture]
pack --> screen{is there a screen?}
picture --> screen
screen -- no --> why([say why, exit code 1])
screen -- yes --> run{viewer runs?}
run -- no --> start[start the viewer]
run -- yes --> window([show in the window])
start --> window
"""
_NODE = re.compile(r"\s*(\w+)\s*(?:(\(\[|\[|\{)(.*?)(\]\)|\]|\}))?\s*")


def flow(text, title=""):
    """``a[box] --> b{question}``, ``a -- word --> b``: boxes in rows by their distance from the start."""
    nodes, edges = {}, []

    def node(part):
        found = _NODE.fullmatch(part)
        if not found:
            raise ValueError("%r is no node: write name[words]" % part.strip())
        name, form, words = found.group(1), found.group(2), found.group(3)
        if form or name not in nodes:
            nodes[name] = ({"([": "pill", "{": "diamond", "[": "round", None: "round"}[form], words or name)
        return name
    for line in filter(str.strip, text.splitlines()):
        found = re.fullmatch(r"(.*?)\s*--(?:\s+(.+?)\s+--)?>\s*(.*)", line)
        if found:
            edges.append((node(found.group(1)), node(found.group(3)), found.group(2) or ""))
        else:
            node(line)
    row = dict.fromkeys(nodes, 0)
    for _round in nodes:
        for a, b, _w in edges:
            if row[b] <= row[a] and row[a] + 1 < len(nodes):
                row[b] = row[a] + 1
    rows = {}
    for name in nodes:
        rows.setdefault(row[name], []).append(name)
    place, elements = {}, []
    for r, names in rows.items():
        sizes = [text_width(nodes[n][1]) * (1.3 if nodes[n][0] == "diamond" else 1) + (60 if nodes[n][0] == "diamond" else 36) for n in names]
        x = -(sum(sizes) + 40 * (len(names) - 1)) / 2
        for n, w in zip(names, sizes):
            place[n] = (x, r * 104.0, w, 60 if nodes[n][0] == "diamond" else 44)
            x += w + 40
    lines = []
    for a, b, word in edges:
        (ax, ay, aw, ah), (bx, by, bw, bh) = place[a], place[b]
        x0, x1, y0, y1 = ax + aw / 2, bx + bw / 2, ay + 30 + ah / 2, by + 30 - bh / 2
        lane = y1 - 16
        points = [[x0, y0], [x1, y1]] if abs(x0 - x1) < 1 else [[x0, y0], [x0, lane], [x1, lane], [x1, y1]]
        one = "%s-%s" % (a, b)
        lines.append(Line(one, points, a, b, "arrow"))
        if word:
            lines.append(Text(one + ".word", (x0 + x1) / 2 if len(points) == 4 else x0, lane if len(points) == 4 else (y0 + y1) / 2, word, 12, back=True, of=one))
    for n, (form, words) in nodes.items():
        x, y, w, h = place[n]
        role = "accent" if form == "pill" else "warn" if form == "diamond" else "node"
        elements += [Shape(n, x, y + 30 - h / 2, w, h, form, role=role), Text(n + ".text", x + w / 2, y + 30, words, role=role, of=n)]
    return Drawing("flow", title, lines + elements)


TALK = """
Person > fullseye show: fullseye show flow.json
fullseye show > viewer: header and JSON over the socket
viewer > window: open, put it where it covers no other
window > viewer: painted
viewer > fullseye show: shown in window W1
fullseye show > Person: exit code 0
Person > window: click on a box
window > viewer: marked: its identifier
Person > fullseye show: fullseye windows
fullseye show > viewer: list
viewer > fullseye show: W1.value=kind "a drawing?"
"""


def sequence(text, title=""):
    """``A > B: words``: one line per message, one step per message."""
    messages = [re.fullmatch(r"\s*(.+?)\s*>\s*(.+?)\s*:\s*(.*)", line).groups() for line in text.splitlines() if line.strip()]
    people = list(dict.fromkeys(p for a, b, _w in messages for p in (a, b)))
    gaps = [150.0] * len(people)
    for a, b, words in messages:                                 # room for the longest words between neighbours
        i, j = sorted((people.index(a), people.index(b)))
        gaps[i] = max(gaps[i], (text_width(words, 13) + 50) / (j - i))
    x, at = 0.0, {}
    for p, gap in zip(people, gaps):
        at[p], x = x, x + gap
    bottom, elements, steps = 80 + 44 * len(messages), [], []
    for p in people:
        w = max(96, text_width(p, 14, True) + 30)
        elements += [Line(p + ".life", [[at[p], 40], [at[p], bottom]], role="muted", dash="dash", of=p),
                     Shape(p, at[p] - w / 2, 0, w, 40, "round", role="accent"), Text(p + ".name", at[p], 20, p, bold=True, role="accent", of=p)]
    for n, (a, b, words) in enumerate(messages):
        y, one = 80 + 44 * n, "m%d" % (n + 1)
        elements += [Line(one, [[at[a], y], [at[b], y]], a, b, "arrow", width=1.7), Text(one + ".text", (at[a] + at[b]) / 2, y - 14, words, 13, back=True, of=one)]
        steps.append(Step([one], "%s → %s: %s" % (a, b, words)))
    return Drawing("sequence", title, elements, steps)


def states(title=""):
    """The life of the viewer process, as ``fullseye_view_service`` has it."""
    boxes = {"off": (0, 140, "not running", "muted"), "ready": (230, 140, "ready, no window", "node"), "open": (560, 40, "windows open", "ok"),
             "kept": (560, 240, "client gone,\nwindows wait", "warn"), "end": (870, 140, "ends", "error")}
    ways = [("off", "ready", "first show", None), ("ready", "open", "show", None), ("open", "ready", "last window closed", None),
            ("open", "kept", "MCP server ends", None), ("kept", "open", "server is back", None), ("kept", "end", "10 minutes", None),
            ("ready", "end", "20 s without a window", [(300, 350), (930, 350)])]
    size = {n: (150, 52) for n in boxes}
    middle = {n: (x + 75, y + 26) for n, (x, y, _t, _r) in boxes.items()}
    elements = []
    for a, b, words, way in ways:
        (ax, ay), (bx, by) = middle[a], middle[b]
        side = 14 if (b, a) in [w[:2] for w in ways] else 0       # both directions: side by side
        dx, dy = bx - ax, by - ay
        n = (dx * dx + dy * dy) ** 0.5
        ox, oy = -dy / n * side, dx / n * side
        points = [_edge((ax, ay), (bx, by), size[a], ox, oy), _edge((bx, by), (ax, ay), size[b], ox, oy)]
        if way:
            points = [[ax - 5, ay + 26], [way[0][0], way[0][1]], [way[1][0], way[1][1]], [bx, by + 26]]
        one = "%s>%s" % (a, b)
        tx, ty = (615, 366) if way else ((points[0][0] + points[1][0]) / 2, (points[0][1] + points[1][1]) / 2)
        if not way and abs(dx) < 1:                              # beside an upright line
            elements += [Line(one, points, a, b, "arrow"), Text(one + ".text", tx + (8 if ox > 0 else -8), ty, words, 12, "start" if ox > 0 else "end", of=one)]
        else:
            shift = (14 if oy > 0 else -14) if side else -12 if not way and abs(dy) < 1 else 0
            elements += [Line(one, points, a, b, "arrow", curve="smooth" if way else "straight"), Text(one + ".text", tx, ty + shift, words, 12, back=True, of=one)]
    for n, (x, y, words, role) in boxes.items():
        elements += [Shape(n, x, y, 150, 52, "pill" if n in ("off", "end") else "round", role=role), Text(n + ".text", x + 75, y + 26, words, role=role, of=n)]
    walk = [("off",), ("off>ready", "ready"), ("ready>open", "open"), ("open>kept", "kept"), ("kept>open", "open"), ("open>ready", "ready"), ("ready>end", "end")]
    said = {f"{a}>{b}": w for a, b, w, _way in ways}
    return Drawing("state", title, elements, [Step(list(w), boxes[w[-1]][2].replace("\n", " ") if len(w) == 1 else said[w[0]]) for w in walk])


def _edge(a, b, size, ox, oy):
    """Where the line from the middle *a* to *b*, moved aside by (ox, oy), leaves the box."""
    x, y = a[0] + ox, a[1] + oy
    dx, dy = b[0] - a[0], b[1] - a[1]
    along = min(((size[0] / 2 - ox * (1 if dx > 0 else -1)) / abs(dx)) if dx else 9, ((size[1] / 2 - oy * (1 if dy > 0 else -1)) / abs(dy)) if dy else 9)
    return [x + dx * along, y + dy * along]


def spi(sent=(0x9F, 0, 0, 0), answered=(None, 0xEF, 0x40, 0x17), title="Read JEDEC ID, SPI mode 0, 1 MHz"):
    """One SPI transfer, bit by bit: the question 0x9F (read the identifier) and the answer of a W25Q64 flash memory."""
    bits = [b >> i & 1 for b in sent for i in range(7, -1, -1)]
    replies = [None if b is None else b >> i & 1 for b in answered for i in range(7, -1, -1)]
    start, half = 1.0, 0.5
    end = start + len(bits) + 1.0
    clock = ([0.0], [0])
    for i in range(len(bits)):
        clock[0].extend((start + i + half, start + i + 1))
        clock[1].extend((1, 0))
    waves = [("CS#", [0, start - half, end - half], [1, 0, 1]), ("SCLK", *clock),
             ("MOSI", [0, *(start + i for i in range(len(bits))), start + len(bits)], [None, *bits, None]),
             ("MISO", [0, *(start + i for i in range(len(bits))), start + len(bits)], [None, *replies, None])]
    words = [("byte", [0, *(start + 8 * i for i in range(len(sent))), start + 8 * len(sent)],
              [None, *("0x%02X" % (q if a is None else a) for q, a in zip(sent, answered)), None])]
    return timing(waves, words, end, "µs", title)


def timing(waves, words, end, unit, title=""):
    """Waves of 0, 1 and not known, and rows with words."""
    left, wide, row, elements, signals = 80.0, max(700.0, 26.0 * end), 48.0, [], []

    def x(t):
        return left + t / end * wide
    height = row * (len(waves) + len(words))
    for t in range(0, int(end) + 1, 2 if end > 20 else 1):
        elements += [Line("grid%d" % t, [[x(t), 0], [x(t), height]], role="muted", width=0.6, dash="dot"), Text("grid%d.text" % t, x(t), height + 14, str(t), 11, role="muted", of="grid%d" % t)]
    elements.append(Text("unit", x(end) + 14, height + 14, unit, 11, "start", role="muted"))
    for n, (name, times, levels) in enumerate(waves):
        low, high, points, last = row * n + 38, row * n + 12, [], None
        for i, (t, v) in enumerate(zip(times, levels)):
            y = (low + high) / 2 if v is None else high if v else low
            if last is not None and y != last:
                points.append([x(t), last])
            if y != last:
                points.append([x(t), y])
            last = y
        points.append([x(end), last])
        elements += [Line(name, points, role=("accent", "plain", "ok", "warn")[n % 4], width=1.8), Text(name + ".name", left - 14, (low + high) / 2, name, 13, "end", True, of=name)]
        signals.append(Signal(name, name, list(times), list(levels)))
    for n, (name, times, levels) in enumerate(words, len(waves)):
        y = row * n + 25
        elements += [Line(name, [[left, y], [x(end), y]], role="muted"), Text(name + ".name", left - 14, y, name, 13, "end", True, of=name)]
        for i, (t, v) in enumerate(zip(times, levels)):
            if v is not None:
                a, b, one = x(t), x(times[i + 1] if i + 1 < len(times) else end), "%s%d" % (name, i)
                elements += [Shape(one, a, y - 13, b - a, 26, "hexagon", role="note"), Text(one + ".text", (a + b) / 2, y, v, 13, mono=True, role="note", of=one)]
        signals.append(Signal(name, name, list(times), list(levels)))
    return Drawing("timing", title, elements, axis=Axis(0, end, left, x(end), 0, height, unit), signals=signals)


def blocks(title=""):
    """A station that inspects parts with a camera."""
    parts = {"light": (0, 0, "ring light", "warn", "ellipse"), "camera": (0, 110, "camera\n12 Mpx", "accent", "round"), "encoder": (0, 220, "encoder", "node", "round"),
             "trigger": (220, 220, "trigger\nboard", "node", "round"), "grab": (220, 110, "frame\ngrabber", "node", "round"),
             "find": (450, 40, "find the edges", "ok", "round"), "measure": (450, 130, "measure", "ok", "round"), "judge": (450, 220, "judge", "ok", "round"),
             "store": (700, 40, "results", "note", "cylinder"), "plc": (700, 210, "PLC", "error", "round"), "screen": (700, 130, "window", "accent", "round")}
    ways = [("encoder", "trigger", "A/B"), ("trigger", "grab", "line"), ("trigger", "light", "flash"), ("camera", "grab", "CXP-12"), ("grab", "find", "picture"), ("find", "measure", ""),
            ("measure", "judge", "µm"), ("measure", "store", ""), ("judge", "plc", "good / bad"), ("measure", "screen", "")]
    w, h, elements = 130.0, 56.0, [Shape("pc", 420, 0, 190, 300, "round", role="group"), Text("pc.text", 515, 18, "inspection PC", 12, role="group", of="pc")]
    for a, b, words in ways:
        (ax, ay), (bx, by) = parts[a][:2], parts[b][:2]
        if a == "trigger" and b == "light":
            points = [[220 + 30, 220], [220 + 30, 190], [175, 190], [175, 28], [130, 28]]
        elif ax == bx:
            points = [[ax + w / 2, ay + (h if by > ay else 0)], [ax + w / 2, by + (0 if by > ay else h)]]
        else:
            y0, y1, half = ay + h / 2, by + h / 2, (ax + w + bx) / 2
            points = [[ax + w, y0], [bx, y1]] if y0 == y1 else [[ax + w, y0], [half, y0], [half, y1], [bx, y1]]
        one = "%s-%s" % (a, b)
        elements.append(Line(one, points, a, b, "arrow"))
        if words:
            tx, ty = (175, 100) if a == "trigger" and b == "light" else ((points[0][0] + points[-1][0]) / 2, (points[0][1] + points[-1][1]) / 2)
            elements.append(Text(one + ".text", tx + 8, ty, words, 11, "start", of=one) if ax == bx else Text(one + ".text", tx, ty, words, 11, back=True, of=one))
    for n, (x, y, words, role, form) in parts.items():
        elements += [Shape(n, x, y, w, h, form, role=role), Text(n + ".text", x + w / 2, y + h / 2 + (5 if form == "cylinder" else 0), words, role=role, of=n)]
    return Drawing("block", title, elements)


def imports(limit=5000, packages=("fullseye", "numpy", "PIL", "networkx", "matplotlib", "pandas", "asyncio", "email", "xml", "importlib", "multiprocessing",
                                 "http", "json", "logging", "concurrent", "unittest", "ctypes", "urllib", "encodings"), title="Imports inside the installed packages"):
    """What imports what in the installed packages, read from their source files: a real drawing with up to *limit* elements."""
    folder = Path(os.__file__).parent
    roots = [Path(p) for p in sys.path if p and Path(p).is_dir() and Path(p).name in ("site-packages", "dist-packages")] + [folder]
    files = {}
    for package in packages:
        for root in roots:
            for path in sorted((root / package).rglob("*.py")) if (root / package).is_dir() else ():
                if "test" not in str(path.relative_to(root)):
                    files[".".join(path.relative_to(root).with_suffix("").parts).removesuffix(".__init__")] = path
    links = {}
    for name, path in files.items():
        try:
            tree = ast.parse(path.read_text("utf-8"))
        except (SyntaxError, UnicodeDecodeError, ValueError):
            continue
        used = set()
        for at in ast.walk(tree):
            if isinstance(at, ast.Import):
                used |= {a.name for a in at.names}
            elif isinstance(at, ast.ImportFrom):
                base = at.module or ""
                if at.level:
                    parts = name.split(".")
                    parts = parts[:len(parts) - at.level + (path.name == "__init__.py")]
                    base = ".".join(parts + ([base] if base else []))
                used |= {base} | {base + "." + a.name for a in at.names}
        links[name] = sorted((used & set(files)) - {name})
    names = sorted(links, key=lambda n: (packages.index(n.split(".")[0]), n))
    names = names[:max(1, int(limit * 0.27))]                    # two elements for a box, one for a line
    across = max(1, round((len(names) * 0.32) ** 0.5))
    place = {n: (i % across * 300.0, i // across * 96.0) for i, n in enumerate(names)}
    roles = dict(zip(packages, ("accent", "ok", "warn", "note", "node", "error")))
    lines, boxes = [], []
    for n in names:
        x, y = place[n]
        role = roles.get(n.split(".")[0], "plain")
        boxes += [Shape(n, x, y, 210, 40, "round", role=role), Text(n + "/text", x + 105, y + 20, n, 13, role=role, width=194, of=n)]
    room = limit - len(boxes)
    for n in names:
        for other in links[n]:
            if other in place and len(lines) < room:
                (ax, ay), (bx, by) = place[n], place[other]
                lane = ax + 210 + 12 + (len(lines) % 11) * 6
                level = by - 10 - (len(lines) % 5) * 6
                lines.append(Line("%s>%s" % (n, other), [[ax + 210, ay + 20], [lane, ay + 20], [lane, level], [bx + 105, level], [bx + 105, by]], n, other, "arrow", role="muted", width=1.2))
    return Drawing("flow", title, lines + boxes)


# --------------------------------------------------------------------------- #
# pictures of the window
# --------------------------------------------------------------------------- #
class Studio:
    """The pane with the line of the window below it, as the service shows it."""

    def __init__(self):
        from PySide6 import QtCore, QtGui, QtWidgets

        import fullseye_diagram_pane
        import studio_theme
        self.core, self.widgets, self.module, self.theme = QtCore, QtWidgets, fullseye_diagram_pane, studio_theme
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["demo"])
        self.app.setStyle("Fusion")
        self.make = fullseye_diagram_pane.pane_class(QtWidgets, QtGui, QtCore)

    def window(self, drawing, size, theme="instrument", language="en"):
        from fullseye_diagram_model import pack
        self.theme.set_current(theme)
        self.module.language(language)
        frame = self.widgets.QWidget()
        box = self.widgets.QVBoxLayout(frame)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        pane, line = self.make(frame), self.widgets.QLabel(frame)
        line.setMinimumWidth(1)
        line.setStyleSheet("background: %s; color: %s; padding: 3px 8px;" % (self.theme.colour("chrome"), self.theme.colour("muted")))
        pane.status.connect(line.setText)
        box.addWidget(pane, 1)
        box.addWidget(line)
        frame.resize(*size)
        frame.setAttribute(self.core.Qt.WidgetAttribute.WA_ShowWithoutActivating)
        frame.show()
        pane.set_content(pack(drawing), 1)
        self.app.processEvents()
        frame.pane = pane
        return frame

    def picture(self, frame, path):
        self.core.QThread.msleep(100)                            # the small map of a large drawing comes a moment later
        self.app.processEvents()
        frame.grab().save(str(path))
        print(path)


def main(folder="demo"):
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    studio = Studio()
    w = studio.window(flow(FLOW, "fullseye show FILE"), (900, 760))
    w.pane.command("select kind")
    studio.picture(w, folder / "1_flow_selected_dark.png")
    w = studio.window(sequence(TALK, "fullseye show and the viewer"), (1000, 640), "panel", "ja")
    w.pane.command("step 4")
    studio.picture(w, folder / "2_sequence_step_light_ja.png")
    w = studio.window(states("The viewer process"), (1000, 520), "instrument", "de")
    w.pane.command("step 4")
    studio.picture(w, folder / "3_states_step_dark_de.png")
    w = studio.window(spi(), (1280, 420), "panel")
    w.pane.command("cursor 9.5 25")
    studio.picture(w, folder / "4_timing_two_cursors_light.png")
    w = studio.window(blocks("Inspection station"), (1000, 520))
    w.pane.command("only measure")
    w.pane.command("highlight judge")
    studio.picture(w, folder / "5_blocks_marks_dark.png")
    big = imports()
    w = studio.window(big, (1280, 800))
    studio.picture(w, folder / "6_imports_5000_whole_dark.png")
    w.pane.command("find numpy.linalg")
    w.pane.command("select numpy.linalg")
    studio.picture(w, folder / "7_imports_5000_found_dark.png")
    w = studio.window(spi(), (480, 360), "instrument", "fr")
    w.pane.command("cursor 9.5 10.5")
    w.pane.command("zoom 1.2")
    w.pane.command("center 260 120")
    studio.picture(w, folder / "8_timing_480x360_dark_fr.png")
    w = studio.window(flow(FLOW), (480, 360), "panel", "zh")
    w.pane.search("viewer")
    studio.picture(w, folder / "9_flow_480x360_find_light_zh.png")
    subprocess.run([sys.executable, __file__, str(folder), "4k"], env=dict(os.environ, QT_SCALE_FACTOR="2"), check=True)


def main_4k(folder):
    """A window over a whole 4K screen with 200 % scaling: 1920 x 1080 units, 3840 x 2160 pixels."""
    studio = Studio()
    w = studio.window(sequence(TALK), (1920, 1080), "panel", "ko")
    w.pane.command("step 6")
    studio.picture(w, Path(folder) / "10_sequence_4k_200_percent_light_ko.png")


if __name__ == "__main__":
    main_4k(sys.argv[1]) if sys.argv[2:] == ["4k"] else main(*sys.argv[1:2])
