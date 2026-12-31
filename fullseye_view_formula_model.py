# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The formula window without Qt: what is shown, and where each part of it stands.

``show(r"\\frac{4\\pi A}{P^2}", kind="formula")`` one formula; a list of them, numbered and aligned at the =; with ``values=`` the formula, the
formula with its numbers, and the answer. Text is taken as a formula only when ``kind="formula"`` is said, never by its looks.

数式の窓の、Qt を使わない半分。値の中身は ``{"lines": [{"latex", "label", "values", "unit", "name", "digits", "answer", "units"}]}``。
``values`` の各記号は ``{"value", "error", "unit", "name", "from": {"op", "window", "region"}}``。``from`` は、後で画像の窓の領域と結ぶ時の置き場所。
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import os
import re
from defs_io import _open_temporary

from fullseye_view_kinds import _name_to_read

OPTIONS = ("values", "unit", "name", "digits", "answer", "units")
FILES = (".tex",)
MAX_LINES, MAX_FILE = 200, 200_000
FIELDS = ("latex", "label", *OPTIONS)
#: (ja, zh, tw, ko, de, hi)
WORDS = {
    "formula": ("式", "公式", "公式", "식", "Formel", "सूत्र"),
    "with values": ("値を入れた式", "代入数值", "代入數值", "값을 넣은 식", "mit Werten", "मानों के साथ"),
    "answer": ("答え", "结果", "結果", "답", "Ergebnis", "उत्तर"),
    "symbol": ("記号", "符号", "符號", "기호", "Zeichen", "चिह्न"),
    "name": ("名前", "名称", "名稱", "이름", "Name", "नाम"),
    "value": ("値", "数值", "數值", "값", "Wert", "मान"),
    "unit": ("単位", "单位", "單位", "단위", "Einheit", "इकाई"),
    "before": ("前の値", "之前的值", "先前的值", "이전 값", "vorher", "पहले का मान"),
    "measured by": ("測った op", "测量算子", "測量運算子", "측정한 op", "gemessen mit", "मापने वाला op"),
    "region": ("領域", "区域", "區域", "영역", "Region", "क्षेत्र"),
    "window": ("窓", "窗口", "視窗", "창", "Fenster", "विंडो"),
    "error": ("誤差", "误差", "誤差", "오차", "Fehler", "त्रुटि"),
    "rounded": ("答えは丸める前の値から計算。見えている数は丸めてある。", "结果由舍入前的数值计算;显示的数字已舍入。", "結果由捨入前的數值計算;顯示的數字已捨入。",
                "답은 반올림 전 값으로 계산. 보이는 수는 반올림한 것.", "Das Ergebnis kommt aus den ungerundeten Werten; die gezeigten Zahlen sind gerundet.",
                "उत्तर पूर्णांकन से पहले के मानों से है; दिखाई गई संख्याएँ पूर्णांकित हैं।"),
    "selected": ("選択中", "已选择", "已選擇", "선택됨", "gewählt", "चयनित"),
    "copied": ("コピーした", "已复制", "已複製", "복사함", "kopiert", "कॉपी किया"),
    "not copied: %s": ("コピーできない: %s", "未复制:%s", "未複製:%s", "복사 못 함: %s", "nicht kopiert: %s", "कॉपी नहीं हुआ: %s"),
    "saved: %s": ("保存した: %s", "已保存:%s", "已儲存:%s", "저장함: %s", "gespeichert: %s", "सहेजा: %s"),
    "not saved: %s": ("保存できない: %s", "未保存:%s", "未儲存:%s", "저장 못 함: %s", "nicht gespeichert: %s", "सहेजा नहीं गया: %s"),
    "Copy LaTeX": ("LaTeX をコピー", "复制 LaTeX", "複製 LaTeX", "LaTeX 복사", "LaTeX kopieren", "LaTeX कॉपी करें"),
    "Copy for Word (trial)": ("Word 用にコピー(試し)", "复制到 Word(试用)", "複製到 Word(試用)", "Word용 복사(시험)", "Für Word kopieren (Versuch)", "Word के लिए कॉपी करें (परीक्षण)"),
    "Not yet tried with Word itself. The sure way is to save as .docx.": (
        "実物の Word に貼れるかは未確認。確かな道は .docx の保存。", "尚未用真正的 Word 验证。可靠的方法是保存为 .docx。", "尚未用真正的 Word 驗證。可靠的方法是儲存為 .docx。",
        "실제 Word에서는 아직 확인하지 않음. 확실한 방법은 .docx로 저장.", "Mit Word selbst noch nicht erprobt. Sicher ist das Speichern als .docx.",
        "असली Word में अभी जाँचा नहीं गया। पक्का तरीका .docx में सहेजना है।"),
    "Copy as picture": ("画像をコピー", "复制为图片", "複製為圖片", "그림으로 복사", "Als Bild kopieren", "चित्र के रूप में कॉपी करें"),
    "Copy as SVG": ("SVG をコピー", "复制为 SVG", "複製為 SVG", "SVG로 복사", "Als SVG kopieren", "SVG के रूप में कॉपी करें"),
    "Save…": ("保存…", "保存…", "儲存…", "저장…", "Speichern…", "सहेजें…"),
    "Larger": ("拡大", "放大", "放大", "크게", "Größer", "बड़ा"),
    "Smaller": ("縮小", "缩小", "縮小", "작게", "Kleiner", "छोटा"),
    "Normal size": ("標準の大きさ", "标准大小", "標準大小", "기본 크기", "Normale Größe", "सामान्य आकार"),
    "Select nothing": ("選択を解く", "取消选择", "取消選擇", "선택 해제", "Auswahl aufheben", "चयन हटाएँ"),
}
_AT = {"ja": 0, "zh": 1, "tw": 2, "ko": 3, "de": 4, "hi": 5}


def word(text, lang="en"):
    row = WORDS.get(text)
    return row[_AT[lang]] if row and lang in _AT else text


# --------------------------------------------------------------------------- #
# value -> message
# --------------------------------------------------------------------------- #
_READ = ("equation", "align", "alignat", "flalign", "eqnarray", "gather", "multline", "displaymath", "math")


def _one_line(text):
    """A ``multline`` as one formula: its own ``\\\\`` go, those of a matrix inside it stay."""
    out, depth = [], 0
    for part in re.split(r"(\\begin\{[^{}]*\}|\\end\{[^{}]*\}|\\\\(?:\*|(?=\s*\[))(?:\s*\[[^\]]*\])?|\\\\|\\shove(?:left|right)(?![A-Za-z])|\\.)", text, flags=re.S):
        depth += part.startswith("\\begin{") - part.startswith("\\end{")
        if depth == 0 and part.startswith("\\\\"):
            part = " "
        out.append("" if part.startswith("\\shove") else part)
    return "".join(out).strip()


def read_tex(source):
    """``(formulas, note)`` of a small ``.tex`` text: every ``\\[..\\]``, ``$$..$$`` and equation or align block; without any of them the whole text is one formula.
    ``note`` names every other environment and its line, so that nothing is left out in silence.     Nothing is run and no other file is read."""
    text = re.sub(r"(?<!\\)((?:\\\\)*)%[^\n]*\n?", r"\1", source)
    body = re.search(r"\\begin\{document\}(.*?)\\end\{document\}", text, re.S)
    first = source.count("\n", 0, source.find("\\begin{document}")) if body else 0
    text = body[1] if body else text
    skipped, rest = [], source[source.find("\\begin{document}") + 16:] if body else source
    taken = r"\\\[(?s:.*?)\\\]|\$\$(?s:.*?)\$\$|\\begin\{(%s)(\*?)\}(?s:.*?)\\end\{\1\2\}" % "|".join(_READ)
    rest = re.sub(r"(?<!\\)((?:\\\\)*)%[^\n]*", r"\1", rest)
    rest = re.sub(taken, lambda m: "\n" * m[0].count("\n"), rest)                           # 行の番号は元のファイルのまま
    for m in re.finditer(r"\\begin\{([^{}]*)\}", rest):
        skipped.append("%s (line %d)" % (m[1][:40], first + 1 + rest.count("\n", 0, m.start())))
    more = " and %d more" % (len(skipped) - 20) if len(skipped) > 20 else ""
    note = "not read from the file: " + ", ".join(skipped[:20]) + more if skipped else ""
    found = []
    pattern = r"\\\[(.*?)\\\]|\$\$(.*?)\$\$|\\begin\{(%s)(\*?)\}(.*?)\\end\{\3\4\}" % "|".join(_READ)
    for m in re.finditer(pattern, text, re.S):
        inside = m[1] if m[1] is not None else m[2] if m[2] is not None else m[5]
        inside = re.sub(r"\\(label|tag\*?)\{[^{}]*\}|\\(nonumber|notag)(?![A-Za-z])", "", inside).strip()
        if m[3] == "alignat":
            inside = re.sub(r"^\s*\{\d+\}", "", inside)
        if m[3] == "eqnarray":                                                            # a &=& b -> a &= b
            inside = re.sub(r"&([^&\\]*)&", r"&\1", inside)
        if m[3] in ("align", "alignat", "flalign", "eqnarray", "gather"):
            name = "gathered" if m[3] == "gather" else "aligned"
            inside = "\\begin{%s} %s \\end{%s}" % (name, inside, name)
        if m[3] == "multline":                                                            # 1 本の式を折っただけなので、つなぐ
            inside = _one_line(inside)
        if inside:
            found.append(inside)
    if not found and (body or "\\documentclass" in source):
        raise ValueError("the file has no displayed formula: \\[ ... \\], $$ ... $$ or \\begin{equation}" + ("; " + note if note else ""))
    text = text.strip()
    if not found and text.startswith("$") and text.endswith("$") and len(text) > 2:
        text = text[1:-1]
    return (found, note) if found else ([text], "")


def _file(value):
    if isinstance(value, os.PathLike) or isinstance(value, str) and "\n" not in value and value.strip().lower().endswith(".tex"):
        path = os.path.abspath(os.path.expanduser(os.fspath(value).strip()))
        if os.path.splitext(path)[1].lower() != ".tex":
            raise ValueError("a file with formulas ends in .tex")
        path = _name_to_read(path)
        if not os.path.isfile(path):
            raise FileNotFoundError("no file %s" % path)
        if os.path.getsize(path) > MAX_FILE:
            raise ValueError("%s is larger than 200 kB" % path)
        with open(path, encoding="utf-8-sig") as fh:
            try:
                return path, fh.read()
            except UnicodeDecodeError:
                raise ValueError("%s is not written in UTF-8" % path) from None
    return None, None


def _line(value, shared):
    """One entry of the list in its full form; everything is checked here, in the program that calls ``show``."""
    import formula_fill
    import formula_tree
    if isinstance(value, dict):
        value = {("latex" if k == "formula" else k): v for k, v in value.items()}
        if "substituted" in value or "symbols" in value:
            raise ValueError("this is the answer of formula_values; hand over the formula and its values: show(FORMULA, kind=\"formula\", values={...})")
        strange = [k for k in value if k not in FIELDS]
        if strange or "latex" not in value:
            raise ValueError("a formula in a list is a text, (label, text) or a dict with %s%s" % (", ".join(FIELDS), "; not %r" % strange[0] if strange else ""))
        entry = dict(value)
    elif isinstance(value, (tuple, list)) and len(value) == 2 and all(isinstance(v, str) for v in value):
        entry = {"label": value[0], "latex": value[1]}
    elif isinstance(value, str):
        entry = {"latex": value}
    else:
        raise ValueError("a formula is a text in LaTeX, not %s" % type(value).__name__)
    entry = {**{k: v for k, v in shared.items() if v is not None}, **{k: v for k, v in entry.items() if v is not None}}
    out = {"latex": formula_tree.latex(formula_tree.parse(entry["latex"])), "label": str(entry.get("label") or "")[:200]}
    if entry.get("values") is None:
        wrong = [k for k in OPTIONS if k in entry and k != "values"]
        if wrong:
            raise ValueError("%s needs values={\"A\": 812.4, ...}" % wrong[0])
        return out
    f = formula_fill.Filled(entry["latex"], entry["values"], entry.get("unit") or "", entry.get("name") or "", entry.get("digits") or 4, entry.get("answer"),
                            entry.get("units", True))
    out.update(values=f.symbols, unit=f.unit, name=f.name, digits=f.digits, units=f.units)
    if entry.get("answer") is not None:
        out["answer"] = {k: v for k, v in formula_fill.symbol_of("the answer", entry["answer"]).items() if k in ("value", "error")}
    return out


@_kind_keywords(sort="data_kind")
def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", **options):
    """The message for the window; ``None`` when *value* is not said to be a formula."""
    if kind != "formula":
        return None
    import numpy as np
    (path, text), note = _file(value), ""
    if path is not None:
        value, note = read_tex(text)
    several = isinstance(value, list) or isinstance(value, tuple) and not (len(value) == 2 and all(isinstance(v, str) for v in value))
    entries = list(value) if several else [value]
    if not entries:
        raise ValueError("the list of formulas is empty")
    if len(entries) > MAX_LINES:
        raise ValueError("a window shows at most %d formulas, not %d" % (MAX_LINES, len(entries)))
    if len(entries) > 1 and options.get("values") is not None:
        raise ValueError("values belong to one formula; in a list write {\"latex\": ..., \"values\": {...}} for each")
    lines = []
    for number, entry in enumerate(entries, 1):
        try:
            lines.append(_line(entry, options))
        except ValueError as exc:
            if len(entries) == 1:
                raise
            raise ValueError("formula %d: %s" % (number, exc)) from None
    meta = {"lines": lines, "title": str(title or "")[:200]}
    if path is not None:
        meta["path"] = path
    if note:
        meta["note"] = note
    return {"kind": "formula", "label": "", "meta": meta, "arrays": [np.zeros(1)]}


# --------------------------------------------------------------------------- #
# Where everything stands
# --------------------------------------------------------------------------- #
class Part:
    """One box of the drawing: ``box`` at ``x`` with its baseline at ``y``; ``line`` and ``step`` say what it belongs to."""
    __slots__ = ("box", "x", "y", "line", "step")

    def __init__(self, box, x, y, line, step):
        self.box, self.x, self.y, self.line, self.step = box, x, y, line, step


class Line:
    """One formula with its steps. A step is ``(caption, left, sign, right)``: nodes; left is empty in the second and third step."""

    def __init__(self, entry):
        import formula_fill
        import formula_tree
        self.entry, self.label, self.filled, self.owner = entry, entry.get("label", ""), None, {}
        Node = formula_tree.Node
        if "values" in entry:
            f = self.filled = formula_fill.Filled(entry["latex"], entry["values"], entry["unit"], entry["name"], entry["digits"], entry.get("answer"), entry["units"], again=True)
            answer, below = formula_tree.parse(f.answer).kids, f.below
            self.owner = {**f.owner, **{id(n): "=" for k in [*f.left, *answer] for n in k.walk()}}      # "=" は答えの記号
            sign = Node("sym", text="=" if f.sign == "=" else "≈", cls="rel")
            equal = Node("sym", text="=", cls="rel")
            if f.left:
                self.steps = [("formula", f.left, equal, f.right.kids), ("with values", [], equal, f.filled.kids), ("answer", [], sign, answer)]
            else:
                self.steps = [("formula", [], None, f.right.kids), ("with values", [], equal, f.filled.kids), ("answer", [], sign, answer)]
        else:
            tree, below = formula_tree._split_lines(formula_tree.again(entry["latex"]))
            tree = tree.kids
            at = next((i for i, k in enumerate(tree) if k.kind == "sym" and k.cls == "rel" and i), None)
            if at is None or at == len(tree) - 1:
                self.steps = [("", [], None, tree)]
            else:
                self.steps = [("", tree[:at], tree[at], tree[at + 1:])]
        words = " ".join(k.text for row in below for k in row.kids).split()        # 成り立つ条件は、式のすぐ下(値があれば答えの下)に、窓の幅で折って出す
        if words:
            self.steps.append(("", [], None, [Node("text", text=w + " ") for w in words]))

    @property
    def latex(self):
        return self.filled.aligned() if self.filled else self.entry["latex"]

    def text(self):
        """One line for a list and for an AI."""
        return "".join([self.filled.lines()[2], *(" (%s)" % s for s in self.filled.below_text)]) if self.filled else self.entry["latex"]


def _breaks(nodes):
    """Places where a long row may be broken: before a relation (first choice), else before + and - between two terms, last of all inside brackets."""
    first, second, last, depth = [], [], [], 0
    for i, k in enumerate(nodes):
        base = k.kids[0] if k.kind == "script" else k
        depth += (base.cls == "open") - (base.cls == "close") if base.kind == "sym" else 0
        if i and k.kind == "sym" and k.cls == "rel" and depth <= 0:
            first.append(i)
        elif i and k.kind == "sym" and k.text in "+−±∓" and nodes[i - 1].cls not in ("bin", "rel", "open", "punct") and nodes[i - 1].kind != "style":
            (last if depth > 0 else second).append(i)                                      # f(x + 1) の中では、ほかに無い時だけ折る
    return first, second, last


def wrap(nodes, width, measure):
    """The row as several rows that are no wider than *width*, if there are places to break. ``measure(nodes)`` is the width of a row."""
    if measure(nodes) <= width:
        return [nodes]
    if all(n.kind == "text" for n in nodes):                      # words below a formula: between any two of them
        rows = [[]]
        for n in nodes:
            if rows[-1] and measure(rows[-1] + [n]) > width:
                rows.append([])
            rows[-1].append(n)
        return rows
    first, second, last = _breaks(nodes)
    rows, start, places = [], 0, sorted(first + second + last)
    while start < len(nodes):
        if measure(nodes[start:]) <= width:
            rows.append(nodes[start:])
            break
        fit = [i for i in places if i > start and measure(nodes[start:i]) <= width]
        good = [i for i in fit if i in first and measure(nodes[start:i]) > 0.4 * width]
        cut = max(good or [i for i in fit if i not in last] or fit, default=None)
        if cut is None:                                          # not even the first piece fits: the shortest one, and the window scrolls
            cut = min((i for i in places if i > start), default=len(nodes))
        rows.append(nodes[start:cut])
        start = cut
    return rows


class Layout:
    """All parts of the formulas for a window of this *width* (the letters have *size* pixels). Pixels, y downwards."""
    MARGIN, CAPTION = 18, 18

    def __init__(self, lines, size, width, font_path=None):
        import formula_set
        import formula_tree
        self.parts, self.captions, self.bands, self.numbers = [], [], [], []
        setter, Node = formula_set.Setter(size, font_path), formula_tree.Node
        known = {}

        def box(nodes):
            key = tuple(map(id, nodes))
            if key not in known:                                  # a row that begins with a sign: the sign keeps its space
                known[key] = setter.row(([Node("row")] if nodes and nodes[0].cls in ("bin", "rel") else []) + list(nodes), 0)
            return known[key]
        gutter = self.MARGIN + (round(1.7 * 0.6 * size) if len(lines) > 1 else 0)
        left_of = [max(box(s[1]).w for s in line.steps) for line in lines]
        whole = [w for w in left_of if w <= 0.4 * width]
        common = max(whole, default=0.0) if len(lines) > 1 else 0.0
        y, right_end = 24.0, 0.0
        for number, line in enumerate(lines):
            top = y
            edge = gutter + (common if left_of[number] <= common else left_of[number])
            if line.label:
                self.captions.append((line.label, gutter, y, number, "label"))
                y += self.CAPTION + 4
            for step, (caption, left, sign, right) in enumerate(line.steps):
                if caption:
                    self.captions.append((caption, gutter, y, number, "step"))
                    y += self.CAPTION
                sign_box = box([sign]) if sign is not None else None
                space = 5 / 18 * size
                x = edge + (space + sign_box.w + space if sign_box else 0.0) if left or sign else gutter
                room = max(6 * size, width - x - self.MARGIN)
                rows = [box(r) for r in ([right] if box(right).w <= room else wrap(right, room - size, lambda n: box(n).w))]      # 続きの行は 1 字下げる
                beside = [b for b in (box(left) if left else None, sign_box) if b is not None]
                for i, b in enumerate(rows):
                    group = [b] + (beside if i == 0 else [])
                    up, down = max(g.h for g in group), max(g.d for g in group)
                    up, down = max(up, 0.7 * size), max(down, 0.2 * size)
                    base = y + 0.15 * size + up
                    if i == 0:
                        if left:
                            self.parts.append(Part(box(left), edge - box(left).w, base, number, step))
                        if sign_box:
                            self.parts.append(Part(sign_box, edge + space, base, number, step))
                        if step == 0 and len(lines) > 1:
                            self.numbers.append((str(number + 1), self.MARGIN - 6, base, number))
                    at = x + (size if i else 0.0)
                    self.parts.append(Part(b, at, base, number, step))
                    right_end = max(right_end, at + b.w)
                    y = base + down + 0.15 * size
                y += 0.2 * size
            y += 4
            self.bands.append((top - 10, y + 4))                  # 枠と字の間は、横の表と同じくらい空ける
            y += 20
        self.size, self.width, self.height = size, right_end + self.MARGIN, y

    def line_at(self, x, y):
        return next((i for i, (a, b) in enumerate(self.bands) if a <= y < b), None)

    def rects(self, owner, line=None):
        """``[(key, line, step, (x, y, w, h))]``: one rectangle for each place where a symbol or its number stands."""
        from formula_set import mark_rect
        out = []
        for part in self.parts:
            if line is not None and part.line != line:
                continue
            run, last = {}, None
            for m in part.box.marks:
                key = owner[part.line].get(id(m[-1]))
                if key is None:
                    last = None
                    continue
                x0, y0, x1, y1 = mark_rect(m)
                r = run[key][-1] if key in run else None
                if key != last and (r is None or x0 - r[2] > 0.1 * self.size or y0 > r[3] or y1 < r[1]):      # x_1^2 では、x と 1 の間に 2 が入る
                    run.setdefault(key, []).append([x0, y0, x1, y1])
                else:
                    r[:] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
                last = key
            for key, rects in run.items():
                out += [(key, part.line, part.step, (part.x + a, part.y - d, c - a, d - b)) for a, b, c, d in rects]
        return out


def changes(before, after):
    """What has another value than in the last content of the same window: ``{(line, key): old value}``; the key of an answer is ``"="``.
    Formulas that are not the same formula are not compared."""
    out = {}
    if before is None or len(before) != len(after):
        return out
    for i, (a, b) in enumerate(zip(before, after)):
        if a.filled is None or b.filled is None or a.entry["latex"] != b.entry["latex"]:
            continue
        for key, s in b.filled.symbols.items():
            old = a.filled.symbols.get(key)
            if old is not None and (old["value"], old["error"]) != (s["value"], s["error"]):
                out[i, key] = a.filled.table()[list(a.filled.symbols).index(key)]["value"]
        if (a.filled.value, a.filled.error) != (b.filled.value, b.filled.error):
            out[i, "="] = a.filled.plain
    return out


def write(path, lines, title=""):
    """Save the formulas: ``.tex`` ``.html`` ``.docx`` ``.pptx`` ``.svg`` ``.png`` (dark letters; the ground of a PNG is transparent)."""
    import formula
    import formula_report
    ending = os.path.splitext(path)[1].lower()
    rows = [(line.label, line.latex) for line in lines]
    if ending in (".docx", ".pptx", ".html", ".htm"):
        {".docx": formula.write_formula_docx, ".pptx": formula.write_formula_pptx}.get(ending, formula.write_formula_html)(path, rows, title)
        return
    if ending == ".tex":
        data = tex(lines).encode("utf-8")
    elif ending == ".svg":
        data = formula.formula_svg(joined(lines), background=(1.0, 1.0, 1.0)).encode("utf-8")
    elif ending == ".png":
        data = formula_report.png_bytes(formula.formula_image(joined(lines), font_size=64, pad=8)[..., 3])
    else:
        raise ValueError("a formula is saved as .tex, .docx, .pptx, .html, .svg or .png, not %s" % (ending or "without an ending"))
    path = os.path.abspath(os.fspath(path))
    if not os.path.isdir(os.path.dirname(path)):
        raise FileNotFoundError("no folder %s" % os.path.dirname(path))
    handle, temporary = _open_temporary(prefix=".fullseye-", dir=os.path.dirname(path))
    try:
        with os.fdopen(handle, "wb") as fh:
            fh.write(data)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def tex(lines):
    """The formulas as a piece of LaTeX, with the packages that it needs in the first lines."""
    import formula_tree
    need = sorted({p for line in lines for p in formula_tree.packages(formula_tree.again(line.latex))})
    head = "".join("%% \\usepackage{%s}\n" % p if p != "CJK" else "% Japanese and Chinese letters need XeLaTeX or LuaLaTeX with a package such as xeCJK or luatexja\n" for p in need)
    return head + "".join("\\[\n%s\n\\]\n" % line.latex for line in lines)


def joined(lines):
    """Several formulas as one."""
    return lines[0].latex if len(lines) == 1 else "\\begin{gathered} %s \\end{gathered}" % " \\\\ ".join("{} " + line.latex for line in lines)
