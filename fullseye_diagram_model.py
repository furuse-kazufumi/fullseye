# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What a diagram window knows and can do, without Qt: the drawing, the visible part, marks, steps, time cursors, search.

Everything the mouse can do is a method here, and :meth:`DiagramModel.command` takes the same in words, so that a command line or an AI
model can do it, too. The pane (``fullseye_diagram_pane``) only draws and hands on what the person does. The format itself is in
``fullseye_diagram_format``. NumPy; Pillow only when a PNG is written.
"""
from __future__ import annotations

import bisect
import collections
import csv
import difflib
import fnmatch
import io
import json
import math
import os
import shlex
from defs_io import _open_temporary
import time
import unicodedata

import numpy as np

import fullseye_diagram_format as fmt
from fullseye_diagram_format import Drawing, DrawingError, Line, Shape, Text

KIND = "diagram"
MIN_SCALE, MAX_SCALE, MAX_FIT = 0.002, 64.0, 2.5
LARGE = 120                                                      # elements from which on the small map is worth its place

# --------------------------------------------------------------------------- #
# words that a person sees. State of ALL translations: unreviewed (written by a machine, not yet read by a native speaker).
# --------------------------------------------------------------------------- #
TRANSLATIONS = "unreviewed"
LANGUAGES = ("en", "ja", "zh", "tw", "ko", "de", "fr")           # English, Japanese, Simplified and Traditional Chinese, Korean, German, French
_TABLE = (
    ("Fit to window", "窓に合わせる", "适合窗口", "符合視窗", "창에 맞추기", "An Fenster anpassen", "Ajuster à la fenêtre"),
    ("Actual size (1:1)", "実寸 (1:1)", "实际大小 (1:1)", "實際大小 (1:1)", "실제 크기 (1:1)", "Originalgröße (1:1)", "Taille réelle (1:1)"),
    ("Zoom in", "拡大", "放大", "放大", "확대", "Vergrößern", "Zoom avant"),
    ("Zoom out", "縮小", "缩小", "縮小", "축소", "Verkleinern", "Zoom arrière"),
    ("Previous step", "前のステップ", "上一步", "上一步", "이전 단계", "Voriger Schritt", "Étape précédente"),
    ("Next step", "次のステップ", "下一步", "下一步", "다음 단계", "Nächster Schritt", "Étape suivante"),
    ("Previous edge", "前のエッジ", "上一个边沿", "上一個邊緣", "이전 에지", "Vorige Flanke", "Front précédent"),
    ("Next edge", "次のエッジ", "下一个边沿", "下一個邊緣", "다음 에지", "Nächste Flanke", "Front suivant"),
    ("Show all steps", "全ステップを表示", "显示所有步骤", "顯示所有步驟", "모든 단계 표시", "Alle Schritte zeigen", "Afficher toutes les étapes"),
    ("Small map", "全体図", "缩略图", "縮圖", "미니맵", "Übersichtskarte", "Mini-carte"),
    ("Find", "検索", "查找", "尋找", "찾기", "Suchen", "Rechercher"),
    ("Copy as picture", "画像としてコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "Copier comme image"),
    ("Copy as SVG", "SVG としてコピー", "复制为 SVG", "複製為 SVG", "SVG로 복사", "Als SVG kopieren", "Copier en SVG"),
    ("Copy identifier", "識別子をコピー", "复制标识符", "複製識別碼", "식별자 복사", "Kennung kopieren", "Copier l'identifiant"),
    ("Highlight", "強調する", "突出显示", "醒目提示", "강조", "Hervorheben", "Mettre en évidence"),
    ("Grey out the others", "ほかを薄くする", "其余变灰", "其餘變灰", "나머지 흐리게", "Übrige ausgrauen", "Griser les autres"),
    ("Clear all marks", "印をすべて消す", "清除所有标记", "清除所有標記", "모든 표시 지우기", "Alle Markierungen löschen", "Effacer les marques"),
    ("Save…", "保存…", "保存…", "儲存…", "저장…", "Speichern…", "Enregistrer…"),
    ("Export PDF…", "PDF に書き出す…", "导出 PDF…", "匯出 PDF…", "PDF로 내보내기…", "Als PDF exportieren…", "Exporter en PDF…"),
    ("The drawing is empty", "図は空です", "图为空", "圖為空", "그림이 비어 있습니다", "Die Zeichnung ist leer", "Le dessin est vide"),
    ("Click: time cursor", "クリック: 時間カーソル", "单击: 时间游标", "按一下: 時間游標", "클릭: 시간 커서", "Klick: Zeitcursor", "Clic : curseur"),
    ("Shift + click: second", "Shift + クリック: 2 本目", "Shift + 单击: 第二个", "Shift + 按一下: 第二個", "Shift + 클릭: 두 번째", "Umschalt + Klick: zweiter", "Maj + clic : second"),
    ("%d elements", "要素 %d 個", "%d 个元素", "%d 個元素", "요소 %d개", "%d Elemente", "%d éléments"),
    ("step %d of %d", "ステップ %d / %d", "第 %d 步, 共 %d 步", "第 %d 步, 共 %d 步", "단계 %d / %d", "Schritt %d von %d", "étape %d sur %d"),
    ("connected: %s", "接続先: %s", "相连: %s", "相連: %s", "연결: %s", "verbunden: %s", "relié à : %s"),
    ("not found", "見つかりません", "未找到", "找不到", "찾을 수 없음", "nicht gefunden", "introuvable"),
    ("copied", "コピーしました", "已复制", "已複製", "복사했습니다", "kopiert", "copié"),
    ("not copied: %s", "コピーできませんでした: %s", "未能复制: %s", "無法複製: %s", "복사하지 못했습니다: %s", "nicht kopiert: %s", "non copié : %s"),
    ("saved: %s", "保存しました: %s", "已保存: %s", "已儲存: %s", "저장했습니다: %s", "gespeichert: %s", "enregistré : %s"),
    ("not saved: %s", "保存できませんでした: %s", "未能保存: %s", "無法儲存: %s", "저장하지 못했습니다: %s", "nicht gespeichert: %s", "non enregistré : %s"),
    ("Click on an element first", "先に要素をクリックしてください", "请先单击一个元素", "請先按一下元素", "먼저 요소를 클릭하세요", "Zuerst auf ein Element klicken", "Cliquez d'abord sur un élément"),
)
WORDS = {row[0]: dict(zip(LANGUAGES, row)) for row in _TABLE}


def tr(text, language="en"):
    """A word of :data:`WORDS` in *language*; English for a language that is not in the table."""
    row = WORDS[text]
    return row.get(language, row["en"])


# --------------------------------------------------------------------------- #
# from a value to the message for the window (runs in the process that calls ``fullseye.show``)
# --------------------------------------------------------------------------- #
_SIGN = ('"%s"' % fmt.FORMAT).encode("ascii")


OPTIONS = ()
FILES = (".json",)


def _read(value):
    """The drawing in *value*, or ``None`` when it is something else: then other kinds of windows are asked."""
    if isinstance(value, np.ndarray):                            # what a diagram window hands on (window:NAME)
        if value.ndim != 1 or value.dtype != np.uint8 or not value[:4096].tobytes().lstrip().startswith(b"{") or _SIGN not in value[:4096].tobytes():
            return None
        return Drawing.from_json(value.tobytes())
    return fmt.as_drawing(value)


def pack(value, kind=None, **_options):
    """The message for one drawing: a :class:`Drawing` or what ``as_drawing`` makes one of, or a ``.json`` file with it. ``None`` for everything else."""
    path = ""
    if isinstance(value, os.PathLike) or isinstance(value, str) and value.lower().endswith(".json"):
        path = os.path.abspath(os.path.expanduser(os.fspath(value)))
        if not path.lower().endswith(".json"):
            return None
        if not os.path.isfile(path):
            raise FileNotFoundError("no file %s" % path)
        with open(path, "rb") as file:
            value = file.read()
        if _SIGN not in value:
            if kind is None:                                     # some other JSON file
                return None
            raise DrawingError("%s holds no drawing: \"format\": \"%s\" is missing" % (path, fmt.FORMAT))
        drawing = Drawing.from_json(value)
    else:
        drawing = _read(value)
    if drawing is None:
        return None
    body = drawing.to_json().encode("utf-8")
    meta = {"type": _kind_words(drawing), "note": drawing.title}
    if path:
        meta["path"] = path
        facts = os.stat(path)
        meta["stamp"] = [facts.st_size, facts.st_mtime_ns]
    return {"kind": KIND, "label": "", "meta": meta, "arrays": [np.frombuffer(body, np.uint8)]}


def unpack(item):
    """The drawing of a message. It stays with the message, so that small pictures and going back need not read it again."""
    if "drawing" not in item:
        item["drawing"] = Drawing.from_json(item["arrays"][0].tobytes())
    return item["drawing"]


def _kind_words(drawing):
    return "%s diagram, %d elements" % (drawing.kind, len(drawing.elements))


def follow(path, draw, show, seconds=None, pause=0.1):
    """Show ``draw(text of the file)`` again whenever the file *path* changes; ends after *seconds* or with Ctrl+C.

    *draw* turns text into a :class:`Drawing`, *show* gets it (for example ``lambda d: fullseye.show(d, window="flow")``). A text that
    cannot be drawn at the moment (half typed) leaves the last drawing; its error is the return value of the last round. Returns how
    often it was shown, and that error or ``""``."""
    end, before, count, error = None if seconds is None else time.monotonic() + seconds, None, 0, ""
    while end is None or time.monotonic() < end:
        try:
            facts = os.stat(path)
            now = (facts.st_mtime_ns, facts.st_size)
            if now != before:
                before = now
                with open(path, encoding="utf-8-sig") as file:
                    show(draw(file.read()))
                count, error = count + 1, ""
        except (OSError, ValueError) as exc:
            error = str(exc)
        except KeyboardInterrupt:
            break
        time.sleep(pause)
    return count, error


# --------------------------------------------------------------------------- #
# the visible part
# --------------------------------------------------------------------------- #
class View:
    """Which part of the drawing is seen: *scale* (pixels per unit of the drawing) and the point (*x*, *y*) in the middle."""

    def __init__(self):
        self.width, self.height = 640.0, 480.0
        self.scale, self.x, self.y, self.mode = 1.0, 0.0, 0.0, "fit"
        self.bounds = (0.0, 0.0, 320.0, 200.0)

    def resize(self, width, height):
        self.width, self.height = max(1.0, float(width)), max(1.0, float(height))
        if self.mode == "fit":
            self.fit()

    def fit(self):
        x, y, w, h = self.bounds
        self.scale = max(MIN_SCALE, min(MAX_FIT, self.width / w, self.height / h))
        self.x, self.y, self.mode = x + w / 2, y + h / 2, "fit"

    def set_scale(self, scale, at=None, mode="free"):
        """*at*: the point of the window (pixels) that keeps its place."""
        scale = max(MIN_SCALE, min(MAX_SCALE, _finite(scale, "zoom")))
        px, py = at or (self.width / 2, self.height / 2)
        u, v = self.to_drawing(px, py)
        self.scale, self.mode = scale, mode
        self.x, self.y = u - (px - self.width / 2) / scale, v - (py - self.height / 2) / scale
        self._hold()

    def zoom(self, factor, at=None):
        self.set_scale(self.scale * _finite(factor, "zoom"), at)

    def pan(self, dx, dy):
        """Move the drawing by pixels of the window."""
        self.x -= _finite(dx, "dx") / self.scale
        self.y -= _finite(dy, "dy") / self.scale
        self.mode = "free"
        self._hold()

    def center(self, x, y):
        self.x, self.y, self.mode = _finite(x, "x"), _finite(y, "y"), "free"
        self._hold()

    def show_area(self, x, y, w, h):
        self.scale = max(MIN_SCALE, min(MAX_SCALE, self.width / w, self.height / h))
        self.center(x + w / 2, y + h / 2)

    def _hold(self):
        """The drawing can never get lost: the middle of the window stays inside of it."""
        x, y, w, h = self.bounds
        self.x, self.y = max(x, min(x + w, self.x)), max(y, min(y + h, self.y))

    def to_screen(self, x, y):
        return (x - self.x) * self.scale + self.width / 2, (y - self.y) * self.scale + self.height / 2

    def to_drawing(self, px, py):
        return (px - self.width / 2) / self.scale + self.x, (py - self.height / 2) / self.scale + self.y

    def area(self):
        """(x, y, w, h) of the drawing that is seen."""
        w, h = self.width / self.scale, self.height / self.scale
        return self.x - w / 2, self.y - h / 2, w, h

    def whole(self):
        """Is everything visible?"""
        x, y, w, h = self.bounds
        a, b, c, d = self.area()
        e = 1e-6 * (w + h)
        return a <= x + e and b <= y + e and a + c >= x + w - e and b + d >= y + h - e


def _finite(value, name):
    try:
        number = float(value) if not isinstance(value, bool) else math.nan
    except (TypeError, ValueError, OverflowError):
        number = math.nan
    if not math.isfinite(number):
        raise ValueError("%s must be a number, got %r" % (name, value))
    return number


def plain(text):
    return unicodedata.normalize("NFKC", str(text)).strip().casefold()


# --------------------------------------------------------------------------- #
# the model
# --------------------------------------------------------------------------- #
class DiagramModel:
    """The state of one diagram window.

    *measure*: a function Text -> width at its full size, from the one that has fonts; without it widths are estimated. ``rendered`` counts
    changes of what is drawn (colours, elements), ``marked_count`` those of the marks on top: the pane redraws only what is needed."""

    def __init__(self, drawing=None, measure=None):
        self.measure = measure
        self.view = View()
        self.rendered = 0
        self.selected = None
        self.highlighted, self.greyed = {}, set()                # id -> colour; ids
        self.query, self.found, self.at_found = "", [], -1
        self.step = None
        self.cursors = [None, None]
        self._load(fmt.check(drawing) if drawing is not None else Drawing())
        self.view.fit()

    # -- content ------------------------------------------------------------------------ #
    def _load(self, drawing):
        self.drawing = drawing
        self.elements = drawing.elements
        self.index = {e.id: i for i, e in enumerate(self.elements)}
        self.roots, self.parts = [], {}
        for i, e in enumerate(self.elements):
            while e.of:
                e = self.elements[self.index[e.of]]
            self.roots.append(e.id)
            self.parts.setdefault(e.id, []).append(i)
        boxes = [fmt.text_box(e, self.measure(e)) if self.measure and type(e) is Text else fmt.box(e) for e in self.elements]
        self.boxes = np.array(boxes, np.float64).reshape(-1, 4)
        self.ink = np.array([fmt._ink(e) for e in self.elements], np.float64)
        self.bounds = tuple(float(v) for v in fmt._around(boxes, self.ink.tolist()))
        self.view.bounds = self.bounds
        self.links = {}                                          # id -> [index of a line that begins or ends there]
        for i, e in enumerate(self.elements):
            if type(e) is Line:
                for end in {self.root(o) for o in (e.source, e.target) if o}:
                    self.links.setdefault(end, []).append(i)
        self._first = {}
        for n, step in enumerate(drawing.steps):
            for one in step.ids:
                self._first.setdefault(one, n)
                self._first.setdefault(self.root(one), n)
        self.edges = sorted({t for s in drawing.signals for t in s.times if drawing.axis.t0 <= t <= drawing.axis.t1}) if drawing.axis else []
        self.rendered += 1

    def set_drawing(self, drawing, keep=True, checked=False):
        """Show another drawing. With *keep*, zoom, selection, marks, search, step and cursors stay where they still make sense.
        *checked*: it comes from JSON just read and need not be checked again. Returns ``{"kept": n, "added": [...], "removed": [...], "same": bool}``; same = enough elements stayed to keep the zoom."""
        drawing = drawing if checked else fmt.check(drawing)
        old, old_steps, old_kind = self.index, self.drawing.steps, self.drawing.kind
        self._load(drawing)
        kept = [i for i in self.index if i in old]
        change = {"kept": len(kept), "added": [i for i in self.index if i not in old], "removed": [i for i in old if i not in self.index],
                  "same": bool(keep and old and self.index and drawing.kind == old_kind and 3 * len(kept) >= min(len(old), len(self.index)))}
        if not keep:
            self.selected, self.query, self.step, self.cursors = None, "", None, [None, None]
            self.highlighted, self.greyed = {}, set()
        self.selected = self.root(self.selected) if self.selected in self.index else None
        self.highlighted = {i: c for i, c in self.highlighted.items() if i in self.index}
        self.greyed = {i for i in self.greyed if i in self.index}
        if self.query:
            at = self.found[self.at_found] if self.found else None
            self._search(self.query)
            self.at_found = self.found.index(at) if at in self.found else 0 if self.found else -1
        if self.step is not None:
            text = old_steps[self.step].text
            texts = [s.text for s in drawing.steps]
            if not texts:
                self.step = None
            elif self.step >= len(texts) or texts[self.step] != text:
                same = [i for i, t in enumerate(texts) if t == text]
                self.step = min(same, key=lambda i: abs(i - self.step)) if same else min(self.step, len(texts) - 1)
        axis = drawing.axis
        self.cursors = [t if axis and t is not None and axis.t0 <= t <= axis.t1 else None for t in self.cursors]
        if self.view.mode == "fit" or not change["same"]:
            self.view.fit()
        else:
            self.view._hold()
        return change

    # -- identifiers ---------------------------------------------------------------------- #
    def root(self, one):
        """The element that *one* belongs to: a click on a word means the box with the word."""
        return self.roots[self.index[one]]

    def label(self, one):
        """The words of an element: its own text, or those of its parts."""
        texts = [self.elements[i].text for i in self.parts.get(one, ()) if type(self.elements[i]) is Text]
        return " ".join(" ".join(texts).split())

    def named(self, one):
        label = self.label(one)
        return "%s \"%s\"" % (one, label if len(label) <= 60 else label[:59] + "…") if label and label != one else one

    def resolve(self, word):
        """The ids meant by *word*: an id, a pattern (``db*``), or the words written on an element. ``ValueError`` names near ones."""
        word = str(word)
        if word in self.index:
            return [self.root(word)]
        if any(c in word for c in "*?"):
            hits = [i for i in self.parts if fnmatch.fnmatchcase(plain(i), plain(word))]
            if hits:
                return hits
        hits = [i for i in self.parts if plain(i) == plain(word)] or [i for i in self.parts if plain(self.label(i)) == plain(word)]
        if hits:
            return hits
        names = {plain(n): i for i in self.parts for n in (self.label(i), i)}
        near = list(dict.fromkeys(names[n] for n in difflib.get_close_matches(plain(word), list(names)[:4000], 3, 0.6)))
        raise ValueError("no element is called %s%s" % (word, "; near: " + ", ".join(near) if near else "; the identifiers begin with "
                         + ", ".join(list(self.parts)[:5]) if self.parts else "; the drawing is empty"))

    def _all(self, words):
        words = [words] if isinstance(words, str) else list(words)
        if not words:
            raise ValueError("which element? give its identifier or the words written on it")
        return list(dict.fromkeys(i for w in words for i in self.resolve(w)))

    # -- choosing ------------------------------------------------------------------------- #
    def hit(self, x, y, tolerance=0.0):
        """The id of the element at a point of the drawing, or ``None``. *tolerance*: how far beside a line still counts."""
        if not self.elements:
            return None
        b, more = self.boxes, tolerance + self.ink
        near = np.nonzero((b[:, 0] - more <= x) & (x <= b[:, 0] + b[:, 2] + more)
                          & (b[:, 1] - more <= y) & (y <= b[:, 1] + b[:, 3] + more))[0][::-1]
        behind = None
        for i in near:
            e = self.elements[i]
            if type(e) is Text:
                return self.roots[i]
            if type(e) is Line:
                for sort, commands in fmt.line_paths(e):         # the line, then the signs at its ends
                    way = fmt.flat(commands)
                    if _distance(way, x, y) <= tolerance + (0 if sort == "solid" else e.width / 2) or sort != "line" and _inside(way[0], x, y):
                        return self.roots[i]
                continue
            outline = fmt.flat(fmt.shape_paths(e)[0][1])
            half = 0 if fmt.colors(e, fmt.LOOKS["light"])[1] == "none" else e.width / 2
            if not _inside(outline[0], x, y) and _distance(outline, x, y) > tolerance + half:
                continue
            if e.role == "group" or fmt.colors(e, fmt.LOOKS["light"])[0] == "none":         # what stands in the group comes first
                behind = behind or self.roots[i]
                continue
            return self.roots[i]
        return behind

    def select(self, one=None):
        """Mark one element and its connections; ``None`` takes the mark away. Returns the id."""
        self.selected = None if one is None else self.resolve(one)[0]
        return self.selected

    def connections(self, one=None):
        """``{"id", "lines", "in", "out", "neighbours"}``; for a line its two ends are the neighbours."""
        one = self.selected if one is None else self.resolve(one)[0]
        out = {"id": one, "lines": [], "in": [], "out": [], "neighbours": []}
        if one is None:
            return out
        e = self.elements[self.index[one]]
        if type(e) is Line:
            out["in"] = [self.root(e.source)] if e.source else []
            out["out"] = [self.root(e.target)] if e.target else []
        for i in self.links.get(one, ()):
            line = self.elements[i]
            out["lines"].append(self.roots[i])
            a, b = self.root(line.source) if line.source else None, self.root(line.target) if line.target else None
            if a == one and b:
                out["out"].append(b)
            if b == one and a:
                out["in"].append(a)
        out["neighbours"] = [i for i in dict.fromkeys(out["in"] + out["out"]) if i != one]
        for key in ("lines", "in", "out"):
            out[key] = list(dict.fromkeys(out[key]))
        return out

    def walk(self, direction):
        """Select the nearest box to the left, right, up or down of the selected one (nothing selected: the one in the middle)."""
        way = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}.get(direction)
        if way is None:
            raise ValueError("walk takes left, right, up or down, not %r" % (direction,))
        ids = [i for i in self.parts if type(self.elements[self.index[i]]) is Shape and self.elements[self.index[i]].role != "group"] or list(self.parts)
        if not ids:
            return None
        b = self.boxes[[self.index[i] for i in ids]]
        middle = b[:, :2] + b[:, 2:] / 2
        if self.selected is None:
            score = np.hypot(middle[:, 0] - self.view.x, middle[:, 1] - self.view.y)
        else:
            x, y, w, h = self.boxes[self.index[self.selected]]
            d = middle - (x + w / 2, y + h / 2)
            along, across = d @ np.array(way), np.abs(d @ np.array((way[1], way[0])))
            score = np.where((along > 1e-6) & (across <= 2 * along + 1e-6), along + 2 * across, np.inf)
        best = int(np.argmin(score))
        if np.isfinite(score[best]):
            self.selected = ids[best]
            self.reveal([ids[best]])
        return self.selected

    # -- marks ---------------------------------------------------------------------------- #
    def highlight(self, words, color=""):
        """A coloured edge around elements. *color*: "" or "#rrggbb"."""
        fmt._color(color, "highlight", "color")
        ids = self._all(words)
        self.highlighted.update(dict.fromkeys(ids, color))
        self.greyed -= set(ids)
        self.rendered += 1
        return ids

    def grey(self, words):
        """Grey out elements."""
        ids = self._all(words)
        self.greyed |= set(ids)
        for i in ids:
            self.highlighted.pop(i, None)
        self.rendered += 1
        return ids

    def only(self, words=None):
        """Grey out all but these elements and their connections (nothing given: the selected one)."""
        ids = self._all(words) if words else [self.selected] if self.selected else self._all([])
        keep = set(ids)
        for one in ids:
            c = self.connections(one)
            keep |= {*c["lines"], *c["neighbours"]}
        self.greyed = set(self.parts) - keep
        self.rendered += 1
        return ids

    def clear(self):
        """All marks away: selection, highlights, grey, search, step and cursors."""
        self.selected, self.highlighted, self.greyed, self.step, self.cursors = None, {}, set(), None, [None, None]
        self.query, self.found, self.at_found = "", [], -1
        self.rendered += 1

    # -- search --------------------------------------------------------------------------- #
    def _search(self, text):
        self.query, wanted = str(text), plain(text)
        self.found = []
        if wanted:
            hits = {self.roots[i] for i, e in enumerate(self.elements) if wanted in plain(e.id) or type(e) is Text and wanted in plain(e.text)}
            # what carries the word itself comes first, then what has it inside, at last lines that only have it in their identifier
            self.found = sorted((i for i in self.parts if i in hits), key=lambda i: (
                0 if wanted in (plain(i), plain(self.label(i))) else 1 if wanted in plain(self.label(i)) else 2, type(self.elements[self.index[i]]) is Line))
        self.at_found = 0 if self.found else -1

    def find(self, text, step=0):
        """Find *text* in words and identifiers, whatever the case and width of the letters, and bring the first hit into view.
        The same text again with *step* 1 or -1 goes on to the next or back. Returns all hits."""
        if str(text) != self.query or not step:
            self._search(text)
        elif self.found:
            self.at_found = (self.at_found + step) % len(self.found)
        if self.found:
            self.reveal([self.found[self.at_found]], readable=True)
        return list(self.found)

    def reveal(self, ids, readable=False):
        """Bring elements into view when they are not; *readable*: so near that their words can be read."""
        rows = [i for one in ids for i in self.parts.get(one, [self.index[one]])]
        if not rows:
            return
        b, view = self.boxes[rows], self.view
        x, y = b[:, :2].min(0)
        right, bottom = (b[:, :2] + b[:, 2:]).max(0)
        sizes = [self.elements[i].size for i in rows if type(self.elements[i]) is Text]
        if readable and sizes and min(sizes) * view.scale < 9:
            view.set_scale(13 / min(sizes))
            view.center((x + right) / 2, (y + bottom) / 2)
            return
        a, c, w, h = view.area()
        if x < a or y < c or right > a + w or bottom > c + h:
            if right - x > w or bottom - y > h:                  # larger than the window: only when nothing of it is seen
                if x < a + w and right > a and y < c + h and bottom > c:
                    return
            view.center((x + right) / 2, (y + bottom) / 2)

    # -- steps ---------------------------------------------------------------------------- #
    def go(self, step):
        """Step number 1, 2, ... or "next", "previous", "first", "last", "off". Returns the number, ``None`` when all is shown."""
        count = len(self.drawing.steps)
        if not count:
            raise ValueError("this drawing has no steps")
        now = -1 if self.step is None else self.step
        words = {"next": min(now + 1, count - 1), "previous": now - 1 if now > 0 else None, "back": now - 1 if now > 0 else None, "first": 0,
                 "last": count - 1, "off": None, "all": None}
        if isinstance(step, str) and plain(step) in words:
            goal = words[plain(step)]
        else:
            number = _finite(step, "step (a number, next, previous, first, last or off)")
            if number != int(number) or not 1 <= number <= count:
                raise ValueError("step must be 1 to %d, got %s" % (count, step))
            goal = int(number) - 1
        if goal != self.step:
            self.step = goal
            self.rendered += 1
        if goal is not None and self.drawing.steps[goal].ids:
            self.reveal(list(dict.fromkeys(self.root(i) for i in self.drawing.steps[goal].ids)))
        return None if goal is None else goal + 1

    def step_ids(self):
        """The elements of the present step."""
        if self.step is None:
            return set()
        return {self.elements[i].id for one in self.drawing.steps[self.step].ids for i in self.parts.get(one, [self.index[one]])}

    # -- time ----------------------------------------------------------------------------- #
    def _axis(self):
        if self.drawing.axis is None:
            raise ValueError("this drawing has no time axis")
        return self.drawing.axis

    def time_at(self, x, snap=0.0):
        """The time at *x* of the drawing, held inside the axis; an edge nearer than *snap* units attracts it."""
        a = self._axis()
        t = a.t0 + (min(max(x, a.x0), a.x1) - a.x0) / (a.x1 - a.x0) * (a.t1 - a.t0)
        if self.edges and snap:
            i = bisect.bisect_left(self.edges, t)
            near = min(self.edges[max(0, i - 1):i + 1], key=lambda e: abs(e - t))
            if abs(self.x_of(near) - x) <= snap:
                return near
        return t

    def x_of(self, t):
        a = self._axis()
        return a.x0 + (t - a.t0) / (a.t1 - a.t0) * (a.x1 - a.x0)

    def set_cursor(self, t, which=0):
        """Put time cursor 0 or 1 to the time *t*; ``None`` takes it away."""
        a = self._axis()
        if which not in (0, 1):
            raise ValueError("there are two cursors, 0 and 1, not %r" % (which,))
        if t is not None:
            t = _finite(t, "a time")
            if not a.t0 <= t <= a.t1:
                raise ValueError("the time must be from %g to %g %s, got %g" % (a.t0, a.t1, a.unit, t))
        self.cursors[which] = t
        return t

    def edge(self, direction, which=0):
        """Move a cursor to the next (1) or previous (-1) change of the selected signal, or of any."""
        self._axis()
        times = self.edges
        for s in self.drawing.signals:
            if self.selected is not None and self.root(s.id) == self.selected:
                times = [t for t in s.times if self.drawing.axis.t0 <= t <= self.drawing.axis.t1]
        t = self.cursors[which]
        if t is None:
            t = -math.inf if direction > 0 else math.inf
        i = bisect.bisect_right(times, t) if direction > 0 else bisect.bisect_left(times, t) - 1
        if 0 <= i < len(times):
            self.cursors[which] = times[i]
            x, (left, _y, width, _h) = self.x_of(times[i]), self.view.area()
            if not left <= x <= left + width:
                self.view.center(x, self.view.y)
        return self.cursors[which]

    def levels(self, t):
        """``[(name, level), ...]`` at the time *t*; ``None`` = not known. At an edge the level after it counts."""
        t = _finite(t, "a time")
        out = []
        for s in self.drawing.signals:
            i = bisect.bisect_right(s.times, t) - 1
            out.append((s.name or s.id, s.levels[i] if i >= 0 else None))
        return out

    def signal_names(self):
        """A name for each signal that no other one has: "CLK", or "CLK (left.clock)" when two are called CLK."""
        signals = self.drawing.signals
        names = [s.name or s.id for s in signals]
        count = collections.Counter(names)
        names = [n if count[n] == 1 else "%s (%s)" % (n, s.id) for n, s in zip(names, signals)]
        count = collections.Counter(names)                       # one element may draw two signals of the same name
        return [n if count[n] == 1 else "%s #%d" % (n, i + 1) for i, n in enumerate(names)]

    def _level_facts(self, t):
        """``{"time", "levels": {id: level}, "names": {id: name}}``. Two signals may have one name, so the identifier tells them apart."""
        signals, levels, names = self.drawing.signals, {}, {}
        for i, (s, (name, level)) in enumerate(zip(signals, self.levels(t))):
            key = s.id if s.id not in levels else "%s #%d" % (s.id, i + 1)      # one element may draw several signals
            levels[key], names[key] = level, name
        return {"time": t, "levels": levels, "names": names}

    def distance(self):
        """Time from the first to the second cursor, or ``None``."""
        a, b = self.cursors
        return None if a is None or b is None else b - a

    def time_words(self, t):
        unit = self.drawing.axis.unit if self.drawing.axis else ""
        return "%.6g" % t + (" " + unit if unit else "")

    def distance_words(self):
        """The distance with its rate when the unit is one of time: "2 µs (500 kHz)"."""
        d = self.distance()
        if d is None:
            return ""
        second = {"s": 1.0, "ms": 1e-3, "µs": 1e-6, "μs": 1e-6, "us": 1e-6, "ns": 1e-9, "ps": 1e-12}.get(self.drawing.axis.unit)
        rate = ""
        if second and d:
            hertz = 1 / (abs(d) * second)
            factor, word = next(((f, w) for f, w in ((1e9, "GHz"), (1e6, "MHz"), (1e3, "kHz")) if hertz >= f), (1.0, "Hz"))
            rate = " (%.4g %s)" % (hertz / factor, word)
        return self.time_words(d) + rate

    # -- what is drawn how ------------------------------------------------------------------ #
    def is_grey(self, one):
        """Is this element (or the one it belongs to) greyed out, by command or because its step is still to come?"""
        root = self.root(one)
        if root in self.greyed or one in self.greyed:
            return True
        if self.step is None:
            return False
        first = self._first.get(one, self._first.get(root))
        if first is None:                                        # in no step: always there, but a line waits for what it connects
            e = self.elements[self.index[root]]
            first = max((self._first.get(self.root(o), -1) for o in (e.source, e.target) if o), default=-1) if type(e) is Line else -1
        return first > self.step

    def look(self, theme="light"):
        """The function for ``fmt.svg``: id -> (grey, colour of the mark)."""
        colours, now = fmt.LOOKS[theme], self.step_ids()

        def of(one):
            root = self.root(one)
            mark = colours["step"] if one in now else (self.highlighted[root] or colours["highlight"]) if root in self.highlighted else ""
            return self.is_grey(one), mark
        return of

    # -- facts and words -------------------------------------------------------------------- #
    def describe(self):
        d = self.drawing
        out = {"size": [round(self.bounds[2]), round(self.bounds[3])], "type": _kind_words(d)}
        if d.title:
            out["note"] = d.title
        return out

    def marked(self):
        """What the person has marked, for the list of windows: the place, the identifier in ``value`` and ``id``; the time of the cursors."""
        out = {}
        if self.selected is not None:
            b = self.boxes[self.index[self.selected]]
            c = self.connections()
            out = {"area": [round(float(v)) for v in b], "value": self.named(self.selected) + (" <-> " + _few(c["neighbours"]) if c["neighbours"] else ""),
                   "id": self.selected, "connected": c["neighbours"][:50]}
        if self.cursors != [None, None]:
            out["times"] = list(self.cursors)
            words = self._cursor_words()
            out["value"] = "; ".join(filter(None, (out.get("value"), words)))
            if "area" not in out:
                a, t = self.drawing.axis, next(t for t in self.cursors if t is not None)
                out["point"] = [round(self.x_of(t)), round(a.y0)]
        return out or None

    def _cursor_words(self, most=12):
        parts = []
        for name, t in zip("AB", self.cursors):
            if t is not None:
                levels = [(name, level) for name, (_n, level) in zip(self.signal_names(), self.levels(t))]
                more = " and %d more" % (len(levels) - most) if len(levels) > most else ""
                parts.append("cursor %s at %s: %s%s" % (name, self.time_words(t), ", ".join("%s=%s" % (n, level_word(v)) for n, v in levels[:most]), more))
        if self.distance() is not None:
            parts.append("from A to B %s" % self.distance_words())
        return "; ".join(parts)

    def facts(self):
        """The state as plain JSON."""
        d = self.drawing
        out = {"kind": d.kind, "title": d.title, "elements": len(self.elements), "zoom": round(self.view.scale, 4), "mode": self.view.mode}
        if self.selected is not None:
            out["selected"] = dict(self.connections(), text=self.label(self.selected))
        if self.highlighted:
            out["highlighted"] = list(self.highlighted)
        if self.greyed:
            out["greyed"] = len(self.greyed)
        if self.query:
            out["find"] = {"text": self.query, "hits": len(self.found), "ids": self.found[:50]}
        if d.steps:
            out["steps"] = len(d.steps)
        if self.step is not None:
            out["step"] = {"number": self.step + 1, "text": d.steps[self.step].text, "ids": list(d.steps[self.step].ids)}
        for name, t in zip("AB", self.cursors):
            if t is not None:
                out["cursor " + name] = self._level_facts(t)
        if self.distance() is not None:
            out["distance"] = self.distance()
        return out

    def sentence(self):
        """One sentence for an AI model: what is shown, and what is marked."""
        d = self.drawing
        if not self.elements:
            return "An empty %s diagram." % d.kind
        counts = {}
        for e in self.elements:
            counts[type(e).__name__.lower()] = counts.get(type(e).__name__.lower(), 0) + 1
        text = "A %s diagram%s with %d element%s (%s)" % (d.kind, " \"%s\"" % " ".join(d.title.split()) if d.title else "", len(self.elements),
                                                        "" if len(self.elements) == 1 else "s", ", ".join("%d %s%s" % (n, w, "" if n == 1 else "s") for w, n in counts.items()))
        parts = []
        if self.selected is not None:
            near = self.connections()["neighbours"]
            parts.append("%s is selected%s" % (self.named(self.selected), ", connected with " + _few(near) if near else ", without connections"))
        if self.highlighted:
            parts.append("highlighted: " + _few(self.highlighted))
        if self.greyed:
            parts.append("%d greyed out" % len(self.greyed))
        if self.query:
            parts.append("%d found for \"%s\"%s" % (len(self.found), self.query, ": " + _few(self.found) if self.found else ""))
        if self.step is not None:
            parts.append("step %d of %d%s" % (self.step + 1, len(d.steps), ": " + " ".join(d.steps[self.step].text.split()) if d.steps[self.step].text else ""))
        elif d.steps:
            parts.append("%d steps to go through" % len(d.steps))
        if self.cursors != [None, None]:
            parts.append(self._cursor_words())
        return "; ".join([text, *parts]) + "."

    def status(self, language="en", hover=None):
        """The line below the window, for the person."""
        d, parts = self.drawing, []
        if not self.elements:
            return tr("The drawing is empty", language)
        if self.step is not None:
            words = tr("step %d of %d", language) % (self.step + 1, len(d.steps))
            parts.append(words + (": " + " ".join(d.steps[self.step].text.split()) if d.steps[self.step].text else ""))
        if hover is not None and hover != self.selected:
            parts.append(self.named(hover))
        elif self.selected is not None:
            near = self.connections()["neighbours"]
            parts.append(self.named(self.selected) + ("   ·   " + tr("connected: %s", language) % _few(near, 4) if near else ""))
        if d.axis and self.cursors != [None, None]:
            parts.append("   ".join("%s %s" % (n, self.time_words(t)) for n, t in zip("AB", self.cursors) if t is not None)
                         + ("   Δ %s" % self.distance_words() if self.distance() is not None else ""))
        parts += [tr("%d elements", language) % len(self.elements), "%.3g %%" % (self.view.scale * 100)]
        return "   ·   ".join(parts)

    # -- in words ---------------------------------------------------------------------------- #
    COMMANDS = {
        "info": "what is shown and marked",
        "select": "ID | off: mark an element and its connections",
        "walk": "left | right | up | down: select the neighbour there",
        "connections": "ID: what it is connected with",
        "find": "TEXT | next | previous | off",
        "highlight": "ID ... [#rrggbb] | off",
        "grey": "ID ... | off",
        "only": "ID ...: grey out all but these and their connections",
        "clear": "all marks away",
        "step": "next | previous | first | last | NUMBER | off",
        "cursor": "TIME [SECOND TIME] | next | previous | off",
        "fit": "whole drawing",
        "zoom": "FACTOR (1 = actual size) | in | out | fit",
        "pan": "DX DY in pixels of the window",
        "center": "ID | X Y",
    }

    def command(self, words):
        """Do what *words* say, for example ``"highlight api db*"``, ``["step", "next"]`` or ``{"do": "cursor", "args": [12.5]}``.

        An id with blanks stands in quotation marks. Returns :meth:`facts` and in ``done`` one sentence. ``ValueError`` says what is
        expected; then nothing has changed."""
        if isinstance(words, dict):
            args = words.get("args", [])
            words = [words.get("do", ""), *(args if isinstance(args, (list, tuple)) else [args])]
        if isinstance(words, str):
            try:
                words = shlex.split(words)
            except ValueError:
                raise ValueError("a quotation mark is not closed: %s" % words) from None
        words = [str(w) for w in words] if isinstance(words, (list, tuple)) else []
        name = {"gray": "grey", "dim": "grey", "mark": "highlight", "search": "find", "centre": "center", "reset": "clear", "": "info",
                "neighbours": "connections"}.get(plain(words[0]) if words else "", plain(words[0]) if words else "info")
        if name not in self.COMMANDS:
            near = difflib.get_close_matches(name, self.COMMANDS, 1)
            raise ValueError("unknown command %s%s; use %s" % (words[0], " (%s?)" % near[0] if near else "", ", ".join(self.COMMANDS)))
        args = words[1:]
        said = getattr(self, "_do_" + name)(args, plain(args[0]) if len(args) == 1 else "")
        return dict(self.facts(), done=said or self.sentence())

    def _need(self, args, low, high, name):
        if not low <= len(args) <= high:
            raise ValueError("%s takes %s" % (name, self.COMMANDS[name]))

    def _do_info(self, args, word):
        self._need(args, 0, 0, "info")

    def _do_select(self, args, word):
        self._need(args, 1, 1, "select")
        self.select(None if word in ("off", "none", "nothing") and args[0] not in self.index else args[0])
        if self.selected:
            self.reveal([self.selected])

    def _do_walk(self, args, word):
        self._need(args, 1, 1, "walk")
        self.walk(word)

    def _do_connections(self, args, word):
        self._need(args, 0, 1, "connections")
        if not args and self.selected is None:
            self._all([])
        c = self.connections(args[0] if args else None)
        return "%s: %s." % (self.named(c["id"]), "; ".join("%s %s" % (w, _few(c[k])) for w, k in (("from", "in"), ("to", "out"), ("through", "lines")) if c[k])
                            or "no connections")

    def _do_find(self, args, word):
        if not args:
            self._need(args, 1, 1, "find")
        if word in ("next", "previous") and self.query:
            self.find(self.query, 1 if word == "next" else -1)
        else:
            self.find("" if word == "off" else " ".join(args))
        if self.query and not self.found:
            return "%s was not found." % self.query

    def _do_highlight(self, args, word):
        if word == "off":
            self.highlighted = {}
            self.rendered += 1
            return None
        color = args[-1] if len(args) > 1 and args[-1].startswith("#") and args[-1] not in self.index else ""
        self.highlight(args[:-1] if color else args, color)

    def _do_grey(self, args, word):
        if word == "off":
            self.greyed = set()
            self.rendered += 1
            return None
        self.grey(args)

    def _do_only(self, args, word):
        self.only(args)

    def _do_clear(self, args, word):
        self._need(args, 0, 0, "clear")
        self.clear()

    def _do_step(self, args, word):
        self._need(args, 1, 1, "step")
        self.go(word)

    def _do_cursor(self, args, word):
        self._need(args, 1, 2, "cursor")
        self._axis()
        if word in ("next", "previous"):
            self.edge(1 if word == "next" else -1)
        elif word == "off":
            self.cursors = [None, None]
        else:
            old = list(self.cursors)
            try:
                for i, t in enumerate(args):
                    self.set_cursor(t, i)
            except ValueError:
                self.cursors = old
                raise

    def _do_fit(self, args, word):
        self._need(args, 0, 0, "fit")
        self.view.fit()

    def _do_zoom(self, args, word):
        self._need(args, 1, 1, "zoom")
        self.set_zoom(args[0])

    def _do_pan(self, args, word):
        self._need(args, 2, 2, "pan")
        self.view.pan(_finite(args[0], "DX"), _finite(args[1], "DY"))

    def _do_center(self, args, word):
        self._need(args, 1, 2, "center")
        if len(args) == 2:
            self.view.center(_finite(args[0], "X"), _finite(args[1], "Y"))
        else:
            x, y, w, h = self.boxes[self.index[self.resolve(args[0])[0]]]
            self.view.center(x + w / 2, y + h / 2)

    def set_zoom(self, value):
        """ "fit", "1:1", "in", "out", a factor, or a text such as "150%"."""
        word = plain(value).replace(" ", "")
        if word in ("fit", "whole", "all", "reset", "window"):
            self.view.fit()
        elif word in ("1:1", "actual", "original"):
            self.view.set_scale(1.0, mode="1:1")
        elif word in ("in", "+", "out", "-"):
            self.view.zoom(1.6 if word in ("in", "+") else 1 / 1.6)
        else:
            try:
                factor = float(word.rstrip("x%")) / (100 if word.endswith("%") else 1)
            except ValueError:
                factor = 0.0
            if isinstance(value, bool) or not math.isfinite(factor) or factor <= 0:
                raise ValueError('zoom is "fit", "1:1", "in", "out" or a factor such as 2, not %r' % (value,))
            self.view.set_scale(factor)

    # -- files -------------------------------------------------------------------------------- #
    hidden = frozenset()                                         # what the window does not show: "time", "selection", "map"

    def svg(self, theme="light", marks=True):
        """SVG text of the whole drawing with highlights, grey, step and time cursors as they are now."""
        return fmt.svg(self.drawing, theme, self.look(theme) if marks else None, self._cursor_svg(theme) if marks else (), self.bounds)

    def cursor_labels(self):
        """For pictures and files: ``[(x, words, side), ...]`` of the cursors; side says where the words are: start, middle or end."""
        if "time" in self.hidden:
            return []
        a, b = self.cursors
        side = ["middle", "middle"]
        if a is not None and b is not None and abs(self.x_of(a) - self.x_of(b)) < 90:
            side = ["end", "start"] if a <= b else ["start", "end"]
        return [(self.x_of(t), "%s %s" % (name, self.time_words(t)), s) for name, t, s in zip("AB", (a, b), side) if t is not None]

    def _cursor_svg(self, theme):
        out, a = [], self.drawing.axis
        for x, words, side in self.cursor_labels() if a else ():
            color = fmt.LOOKS[theme]["cursor2" if words[0] == "B" else "cursor"]
            out.append('<line x1="%.7g" y1="%.7g" x2="%.7g" y2="%.7g" stroke="%s" stroke-width="1.5"%s/>' % (
                x, a.y0, x, a.y1, color, ' stroke-dasharray="7 4"' if words[0] == "B" else ""))
            out.append('<text x="%.7g" y="%.7g" font-family="%s" font-size="11" text-anchor="%s" fill="%s">%s</text>' % (
                x, a.y0 - 5, fmt.SANS, side, color, fmt._xml(words)))
        return out

    def table(self):
        """Rows for CSV: the levels at every change of a timing chart, else one row per element."""
        d = self.drawing
        if d.signals:
            rows = [["time" + (" (%s)" % d.axis.unit if d.axis.unit else ""), *self.signal_names()]]
            for t in sorted({t for s in d.signals for t in s.times}):
                rows.append([t, *("" if v is None else v for _n, v in self.levels(t))])
            return rows
        rows = [["id", "type", "text", "part of", "source", "target", "x", "y", "width", "height"]]
        for e, b in zip(self.elements, self.boxes):
            rows.append([e.id, type(e).__name__.lower(), e.text if type(e) is Text else self.label(e.id), e.of, getattr(e, "source", ""),
                         getattr(e, "target", ""), *(round(float(v), 3) for v in b)])
        return rows

    def picture(self, scale=2.0, theme="light", marks=True, most=40_000_000):
        """The whole drawing as a Pillow image, without Qt. *scale*: pixels per unit; made smaller when more than *most* pixels came out."""
        return _pillow(self, scale, theme, marks, most)

    def save(self, path, theme="light", scale=2.0):
        """Write PNG, SVG, CSV or JSON, by the ending of *path*; completely or not at all."""
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        ext = os.path.splitext(path)[1].lower()
        if ext == ".svg":
            data = self.svg(theme).encode("utf-8")
        elif ext == ".json":
            data = (self.drawing.to_json(indent=1) + "\n").encode("utf-8")
        elif ext == ".csv":
            text = io.StringIO()
            csv.writer(text, lineterminator="\r\n").writerows(self.table())
            data = text.getvalue().encode("utf-8-sig")           # the mark at the beginning lets Excel read Japanese
        elif ext == ".png":
            space = io.BytesIO()
            self.picture(scale, theme).save(space, "PNG")
            data = space.getvalue()
        else:
            raise ValueError("%s is not a format for this window: use .png, .svg, .csv or .json (.pdf in the window)" % (ext or "a name without an ending"))
        write(path, data)
        return path


def write(path, data):
    """Write *data* to *path* completely or not at all (a temporary file in the same folder, then a rename)."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("no folder %s" % folder)
    handle, temporary = _open_temporary(prefix=".fullseye-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        if os.name != "nt":
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def level_word(level):
    return "?" if level is None else str(level)


def _few(ids, most=8):
    ids = list(ids)
    return ", ".join(ids[:most]) + (" and %d more" % (len(ids) - most) if len(ids) > most else "")


def _distance(lines, x, y):
    """How far the point is from the nearest of the polylines."""
    best = math.inf
    for line in lines:
        p = np.asarray(line)
        a, d = p[:-1], np.diff(p, axis=0)
        n = np.maximum((d * d).sum(1), 1e-30)
        t = np.clip(((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / n, 0, 1)
        if len(t):
            best = min(best, float(np.hypot(a[:, 0] + t * d[:, 0] - x, a[:, 1] + t * d[:, 1] - y).min()))
    return best


def _inside(points, x, y):
    inside, (ax, ay) = False, points[-1]
    for bx, by in points:
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
        ax, ay = bx, by
    return inside


# --------------------------------------------------------------------------- #
# PNG without Qt
# --------------------------------------------------------------------------- #
#: Fonts by system, best first: they must hold Latin and East Asian letters.
_FONTS = ("YuGothM.ttc", "meiryo.ttc", "msyh.ttc", "malgun.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJKjp-Regular.otf",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/PingFang.ttc",
          "Arial Unicode.ttf", "DejaVuSans.ttf", "segoeui.ttf", "arial.ttf")
_fonts = {}


def _font(size):
    from PIL import ImageFont
    size = max(1, round(size))
    if size not in _fonts:
        for name in [_fonts["name"]] if "name" in _fonts else _FONTS:
            try:
                _fonts[size] = ImageFont.truetype(name, size)
                _fonts["name"] = name
                break
            except OSError:
                continue
        else:
            _fonts[size] = ImageFont.load_default(size)
    return _fonts[size]


def _dashed(line, on, off):
    """The parts of a polyline that are drawn."""
    out, part, left, drawn = [], [line[0]], on, True
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        n = math.hypot(bx - ax, by - ay)
        at = 0.0
        while n - at > left:
            next_at = at + left
            # 両位相の停滞を拒否する / A zero remainder can still switch to an advancing phase.
            if next_at == at and at + max(on, off) == at:
                raise ValueError("dash pattern cannot advance along the path")
            at = next_at
            p = (ax + (bx - ax) * at / n, ay + (by - ay) * at / n)
            if drawn:
                out.append(part + [p])
            part, drawn = [p], not drawn
            left = on if drawn else off
        left -= n - at
        part.append((bx, by))
    return out + ([part] if drawn and len(part) > 1 else [])


def _pillow(model, scale, theme, marks, most):
    import base64
    import io

    from PIL import Image, ImageDraw
    if theme not in fmt.LOOKS:
        raise ValueError("theme is dark or light, not %r" % (theme,))
    colours = fmt.LOOKS[theme]
    x0, y0, w, h = model.bounds
    scale = min(_finite(scale, "scale"), math.sqrt(most / (w * h)), 30000 / w, 30000 / h)
    if scale <= 0:
        raise ValueError("scale must be larger than 0")
    over = 2 if w * h * scale * scale * 4 <= 2.5 * most else 1    # drawn twice as large for smooth edges; the letters are smooth themselves
    s = scale * over
    size = max(1, round(w * scale)), max(1, round(h * scale))
    image = Image.new("RGB", (size[0] * over, size[1] * over), colours["ground"])
    pen, look = ImageDraw.Draw(image), model.look(theme) if marks else lambda _i: (False, "")

    def scaled(line):
        return [((x - x0) * s, (y - y0) * s) for x, y in line]

    def stroke(line, color, width):
        width = max(1, round(width * s))
        if len(line) > 1:
            pen.line(scaled(line), color, width, "curve")

    def write_text(x, y, text, letters, color, anchor):
        font = _font(letters * s)
        if letters * scale >= 2:
            pen.text(((x - x0) * s, (y - y0) * s), text, color, font, anchor)
    for e in model.elements:
        grey, mark = look(e.id)
        one, two = fmt.colors(e, colours, grey)
        if type(e) is Text:
            real = max(_font(e.size * s).getlength(line) for line in e.text.split("\n")) / s
            letters, (tx, ty, tw, th) = fmt.text_fit(e, real), fmt.text_level(e, real)
            if e.turn:
                if letters * scale >= 2:
                    part = Image.new("L", (max(1, math.ceil((tw + 4) * s)), max(1, math.ceil(th * s))))
                    ImageDraw.Draw(part).multiline_text((part.width / 2, part.height / 2), fmt._BAD.sub("\ufffd", e.text), 255, _font(letters * s), "mm")
                    bx, by, bw, bh = fmt.text_box(e, real)
                    part = part.transpose(Image.Transpose.ROTATE_90)
                    image.paste(two, (round((bx + bw / 2 - x0) * s - part.width / 2), round((by + bh / 2 - y0) * s - part.height / 2)), part)
                continue
            if e.back:
                pen.rectangle([*scaled([(tx - 3, ty)])[0], *scaled([(tx + tw + 3, ty + th)])[0]], one)
            for i, line in enumerate(e.text.split("\n")):
                write_text(e.x, ty + (i + 0.5) * letters * fmt.LINE_HEIGHT, fmt._BAD.sub("\ufffd", line), letters, two, {"start": "lm", "middle": "mm", "end": "rm"}[e.anchor])
            continue
        paths = fmt.shape_paths(e) if type(e) is Shape else fmt.line_paths(e)
        below = None
        if e.alpha < 1:                                          # drawn on a copy, which then covers its part only
            box, margin = fmt.box(e), fmt._ink(e) + 12
            corner = scaled([(box[0] - margin, box[1] - margin), (box[0] + box[2] + margin, box[1] + box[3] + margin)])
            area = [min(size_, max(0, int(v))) for v, size_ in zip(corner[0], image.size)] + [max(0, min(size_, int(v) + 1)) for v, size_ in zip(corner[1], image.size)]
            below = image.crop(area) if area[2] > area[0] and area[3] > area[1] else None
        for i, (sort, commands) in enumerate(paths):
            lines = fmt.flat(commands)
            if mark and i == 0:
                for line in lines:
                    stroke(line, fmt.mix(mark, colours["ground"], 0.55), e.width + 7)
            fill = {"both": one, "line": "none", "solid": two, "ground": one}[sort]
            for line in lines:
                if fill != "none" and len(line) > 2:
                    pen.polygon(scaled(line), fill)
                if two != "none" and e.width and sort != "solid":
                    for part in _dashed(line, *fmt.DASH[e.dash]) if e.dash != "solid" and i == 0 else [line]:
                        stroke(part, two, e.width)
        if below is not None:
            image.paste(Image.blend(below, image.crop(area), e.alpha), area[:2])
        if type(e) is Shape and e.image and e.w and e.h:
            with Image.open(io.BytesIO(base64.b64decode(e.image))) as inside:
                inside = inside.convert("RGBA").resize((max(1, round(e.w * s)), max(1, round(e.h * s))), Image.Resampling.BILINEAR)
            image.paste(inside, tuple(round(v) for v in scaled([(e.x, e.y)])[0]), inside)
    if marks and model.drawing.axis:
        a = model.drawing.axis
        for x, words, side in model.cursor_labels():
            color, line = colours["cursor2" if words[0] == "B" else "cursor"], [(x, a.y0), (x, a.y1)]
            for part in _dashed(line, 7, 4) if words[0] == "B" else [line]:
                stroke(part, color, 1.5)
            write_text(x, a.y0 - 9, words, 11, color, {"start": "lm", "middle": "mm", "end": "rm"}[side])
    return image.resize(size, Image.Resampling.BOX) if over > 1 else image
