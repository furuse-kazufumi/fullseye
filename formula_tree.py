# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Formulas as a tree: read from a part of LaTeX, written as LaTeX, MathML (HTML) and OMML (Word, PowerPoint).

数式の木。LaTeX の書き方の部分集合を読み、LaTeX・MathML・OMML に書き出す。組版は :mod:`formula_set`。

TeX は起動しない。命令は下の表に在る物だけで、``\\input`` や ``\\def`` のように外を読む・命令を作る物は無い。
知らない命令は、場所と近い候補を言って :class:`FormulaError` で断る。長さ・深さ・行列の大きさには上限がある。
標準ライブラリだけで動く。
"""
from __future__ import annotations

import difflib
import html
import re
import unicodedata

MAX_LENGTH, MAX_DEPTH, MAX_CELLS = 4000, 40, 400


class FormulaError(ValueError):
    """The formula cannot be read or typeset; the message names the place and, if there are any, close names."""


class Node:
    """One part of a formula.

    kind: ``row`` 並び / ``sym`` 1 字 / ``num`` 数 / ``text`` 文 / ``name`` sin など / ``big`` 総和・積分 / ``space`` / ``frac`` / ``root`` /
    ``script`` 添字(kids = [元, 下, 上]) / ``fence`` 伸びる括弧 / ``grid`` 行列など(kids = 行の並び) / ``accent`` / ``style``
    span: 元の文字列での [始まり, 終わり)。窓が「どの字がどの記号か」を知るのに使う。
    """
    __slots__ = ("kind", "kids", "text", "cls", "opt", "span")

    def __init__(self, kind, kids=(), text="", cls="ord", opt=None, span=(0, 0)):
        self.kind, self.kids, self.text, self.cls, self.opt, self.span = kind, list(kids), text, cls, opt, span

    def key(self):
        """場所(span)を除いた中身。2 つの式が同じかを比べるのに使う。"""
        def of(v):
            return v.key() if isinstance(v, Node) else tuple(of(x) for x in v) if isinstance(v, list) else v
        return self.kind, self.text, self.cls, self.opt, tuple(of(k) for k in self.kids)

    def walk(self):
        yield self
        for k in self.kids:
            for n in (k if isinstance(k, list) else [k]):
                if n is not None:
                    yield from n.walk()


# --------------------------------------------------------------------------- #
# The words
# --------------------------------------------------------------------------- #
GREEK = dict(zip("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi chi psi omega "
                 "varepsilon vartheta varpi varrho varsigma varphi".split(), "αβγδϵζηθικλμνξπρστυϕχψωεϑϖϱςφ"))
GREEK.update(zip("Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split(), "ΓΔΘΛΞΠΣΥΦΨΩ"))


def _words(cls, text):
    return {pair.split("=")[0]: (pair.split("=")[1], cls) for pair in text.split()}


#: 命令 -> (字, 種類)。種類は前後の空きを決める(TeX と同じ分け方)。同じ字に名が 2 つある時は、先に在る方で書き出す。
SYMBOLS = {
    **_words("bin", "pm=± mp=∓ times=× cdot=⋅ div=÷ ast=∗ star=⋆ circ=∘ bullet=∙ cap=∩ cup=∪ setminus=∖ wedge=∧ land=∧ vee=∨ lor=∨ oplus=⊕ "
                    "ominus=⊖ otimes=⊗ oslash=⊘ odot=⊙"),
    **_words("rel", "leq=≤ le=≤ geq=≥ ge=≥ neq=≠ ne=≠ approx=≈ sim=∼ simeq=≃ cong=≅ equiv=≡ propto=∝ ll=≪ gg=≫ in=∈ notin=∉ ni=∋ subset=⊂ "
                    "subseteq=⊆ supset=⊃ supseteq=⊇ perp=⟂ parallel=∥ mid=∣ to=→ rightarrow=→ gets=← leftarrow=← leftrightarrow=↔ "
                    "Rightarrow=⇒ Leftarrow=⇐ Leftrightarrow=⇔ mapsto=↦"),
    **_words("ord", "infty=∞ partial=∂ nabla=∇ forall=∀ exists=∃ emptyset=∅ varnothing=∅ ell=ℓ hbar=ℏ Re=ℜ Im=ℑ top=⊤ bot=⊥ angle=∠ prime=′ vdots=⋮ aleph=ℵ"),
    **_words("inner", "ldots=… dots=… cdots=⋯ ddots=⋱"),
    "%": ("%", "ord"), "#": ("#", "ord"), "&": ("&", "ord"), "_": ("_", "ord"), "$": ("$", "ord"), "colon": (":", "punct"),
}
BIG = {"sum": "∑", "prod": "∏", "coprod": "∐", "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮", "bigcup": "⋃", "bigcap": "⋂", "bigoplus": "⨁"}
INTEGRALS = frozenset("∫∬∭∮")
NAMES = tuple("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh exp log ln lg det dim ker deg hom arg lim limsup liminf max min sup inf gcd Pr".split())
LIMIT_NAMES = frozenset("det lim limsup liminf max min sup inf gcd Pr".split())
_WIDE = {"limsup": "lim sup", "liminf": "lim inf"}
DELIMITERS = {"(": "(", ")": ")", "[": "[", "]": "]", "|": "|", ".": "", "/": "/", "<": "⟨", ">": "⟩", "\\{": "{", "\\}": "}", "\\|": "‖", "\\langle": "⟨",
              "\\rangle": "⟩", "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉", "\\lvert": "|", "\\rvert": "|", "\\lVert": "‖",
              "\\rVert": "‖", "\\vert": "|", "\\Vert": "‖", "\\lbrace": "{", "\\rbrace": "}", "\\lbrack": "[", "\\rbrack": "]"}
_OPEN = frozenset("\\{ \\langle \\lfloor \\lceil \\lvert \\lVert \\lbrace \\lbrack".split())
_CLOSE = frozenset("\\} \\rangle \\rfloor \\rceil \\rvert \\rVert \\rbrace \\rbrack".split())
#: 空き(em)。
SPACES = {",": 3 / 18, ":": 4 / 18, ">": 4 / 18, ";": 5 / 18, "!": -3 / 18, " ": 0.25, "quad": 1.0, "qquad": 2.0}
#: 環境 -> (左の括弧, 右の括弧)。
ENVIRONMENTS = {"matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"), "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"),
                "cases": ("{", ""), "aligned": ("", ""), "gathered": ("", "")}
ACCENTS = {"bar": "\u0304", "hat": "\u0302", "tilde": "\u0303", "dot": "\u0307", "ddot": "\u0308", "vec": "\u20d7", "overline": "", "underline": ""}
FONTS = {"mathrm": "rm", "mathbf": "bf", "boldsymbol": "bi", "bm": "bi", "mathcal": "cal", "mathbb": "bb", "mathit": "it"}
SIZES = {"big": 1.2, "Big": 1.8, "bigg": 2.4, "Bigg": 3.0}
_OTHER = ("frac", "dfrac", "tfrac", "binom", "sqrt", "text", "operatorname", "left", "right", "begin", "end", "limits", "nolimits", "displaystyle", "textstyle",
          "degree")
KNOWN = sorted({*GREEK, *(w for w in SYMBOLS if w.isalpha()), *BIG, *NAMES, *ACCENTS, *FONTS, *_OTHER, *(w for w in SPACES if w.isalpha()),
                *(d[1:] for d in DELIMITERS if d[1:].isalpha()), *(s + e for s in SIZES for e in ("", "l", "r", "m"))})
#: LaTeX に在るが、ここでは使えない命令 -> 代わりにする事。
_INSTEAD = {"over": "write \\frac{a}{b}", "choose": "write \\binom{n}{k}", "rm": "write \\mathrm{...}", "bf": "write \\mathbf{...}", "mbox": "write \\text{...}",
            "textrm": "write \\text{...}", "middle": "use | inside \\left ... \\right", "label": "formulas have no labels here", "tag": "formulas have no numbers here",
            "newcommand": "commands cannot be defined", "def": "commands cannot be defined", "input": "files cannot be read", "include": "files cannot be read",
            "usepackage": "packages cannot be loaded", "write": "files cannot be written", "color": "the colour is an argument of the function"}
#: \text{...} の中の字 <-> 命令。
_TEXT_COMMANDS = {"textbackslash": "\\", "textasciicircum": "^", "textasciitilde": "~", "textless": "<", "textgreater": ">", "textbar": "|"}
_TEXT_ESCAPES = {**{v: "\\" + k + "{}" for k, v in _TEXT_COMMANDS.items()}, **{c: "\\" + c for c in "%_&#${}"}}

#: 字をそのまま書いた時(π、≤ など)の読み替え。
_DIRECT = {}
for _w, (_c, _k) in SYMBOLS.items():
    if ord(_c) > 126:
        _DIRECT.setdefault(_c, ("sym", _c, _k, None))
for _w, _c in GREEK.items():
    _DIRECT[_c] = ("sym", _c, "ord", "it" if _w[0].islower() else None)
for _w, _c in BIG.items():
    _DIRECT[_c] = ("big", _c, "op", None)
_DIRECT.update({"−": ("sym", "−", "bin", None), "·": ("sym", "⋅", "bin", None), "µ": ("sym", "μ", "ord", "rm"), "Δ": ("sym", "Δ", "ord", None),
                "Å": ("sym", "Å", "ord", "rm")})


def close_names(word, among=None, sign="\\"):
    """The names close to *word* as an end of a sentence: ``"; did you mean \\frac?"`` or nothing."""
    near = difflib.get_close_matches(word, list(KNOWN if among is None else among), 3, 0.6)
    return "; did you mean %s?" % ", ".join(sign + n for n in near) if near else ""


# --------------------------------------------------------------------------- #
# LaTeX -> tree
# --------------------------------------------------------------------------- #
_TOKEN = re.compile(r"\\([A-Za-z]+|.)|[0-9]|\s+|.", re.S)
_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?|\.[0-9]+")


class _Reader:
    def __init__(self, source):
        self.source, self.depth, self.i, self.cells = source, 0, 0, 0
        self.atoms = 0
        self.tokens = [(m.group(), m.start()) for m in _TOKEN.finditer(source)]

    # -- places ------------------------------------------------------------- #
    def fail(self, message, at=None):
        if at is None:
            at = self.tokens[self.i][1] if self.i < len(self.tokens) else len(self.source)
        line_start = self.source.rfind("\n", 0, at) + 1
        line = self.source[line_start:].split("\n", 1)[0]
        cut = max(0, at - line_start - 60)
        raise FormulaError("%s (character %d)\n  %s\n  %s^" % (message, at + 1, line[cut:cut + 100], " " * (at - line_start - cut)))

    def here(self):
        return self.tokens[self.i][1] if self.i < len(self.tokens) else len(self.source)

    def skip(self):
        while self.i < len(self.tokens) and self.tokens[self.i][0].isspace():
            self.i += 1

    def peek(self):
        self.skip()
        return self.tokens[self.i][0] if self.i < len(self.tokens) else None

    def take(self):
        token = self.peek()
        if token is None:
            self.fail("the formula ends too early")
        self.i += 1
        return token, self.tokens[self.i - 1][1]

    def end(self):
        """直前に読んだ字の終わり。"""
        token, at = self.tokens[self.i - 1]
        return at + len(token)

    # -- pieces ------------------------------------------------------------- #
    def plain(self, command):
        """``{...}`` as characters, for ``\\text``. An escaped character is one character; a command is refused."""
        token, start = self.take()
        if token != "{":
            self.fail("%s needs {...}" % command, start)
        out = []
        while self.i < len(self.tokens):
            token, at = self.tokens[self.i]
            self.i += 1
            if token == "}":
                return "".join(out)
            if token == "{":
                if self.i < len(self.tokens) and self.tokens[self.i][0] == "}":       # {} は空(-{}- の合字よけ)
                    self.i += 1
                    continue
                self.fail("a { inside %s{...} is written \\{" % command, at)
            if token[0] == "\\" and len(token) > 1:
                word = token[1:]
                if word in _TEXT_COMMANDS:
                    out.append(_TEXT_COMMANDS[word])
                    if self.i < len(self.tokens) and self.tokens[self.i][0].isspace():  # TeX は命令の後の空白を捨てる
                        self.i += 1
                elif word in "%_&#${} ":
                    out.append(word)
                else:
                    self.fail("%s is a command; only characters are possible inside %s{...}. A backslash is written \\textbackslash{}" % (token, command), at)
            elif token in "%#$&^_~":
                self.fail("%s has a special meaning in LaTeX; inside %s{...} write %s" % (token, command, _TEXT_ESCAPES[token]), at)
            else:
                out.append(" " if token.isspace() else token)
        self.fail("} is missing", start)

    def group(self):
        """An argument: ``{...}`` or one character, always as a row."""
        if self.peek() == "{":
            _, start = self.take()
            row = self.row(("}",))
            if self.peek() is None:
                self.fail("} is missing", start)
            self.take()
            while len(row.kids) == 1 and row.kids[0].kind == "row":                    # {{x}} は {x}
                row = row.kids[0]
            return row
        if self.peek() in ("^", "_", "}", "&", "\\\\"):
            self.fail("something is missing before %s" % self.peek())
        start = self.here() if self.peek() else 0
        atom = self.atom(single=True)
        if atom.kind == "style":
            self.fail("%s cannot stand here; write {...}" % ("\\" + atom.text), start)
        while atom.kind == "row" and len(atom.kids) == 1 and atom.kids[0].kind == "row":
            atom = atom.kids[0]
        if atom.kind == "row":
            return atom
        return Node("row", [atom], span=(start, self.end()))

    def row(self, stop=()):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.fail("the formula is nested more than %d deep" % MAX_DEPTH)
        self.skip()
        start, out = self.here(), []
        while True:
            token = self.peek()
            if token is None or token in stop:
                break
            if token in ("^", "_", "'"):
                self.script(out)
                continue
            if token in ("\\limits", "\\nolimits"):
                _, at = self.take()
                if not out or out[-1].kind not in ("big", "name"):
                    self.fail("%s belongs directly after \\sum, \\int, \\lim ..." % token, at)
                out[-1].opt = token[1:]
                continue
            if token in ("}", "&", "\\\\", "\\right", "\\end"):
                self.fail("%s without its beginning" % token if token not in ("&", "\\\\") else
                          "%s is possible only inside \\begin{...} ... \\end{...}, for example aligned" % token)
            node = self.atom()
            if node.kind == "space" and node.opt is None:
                continue
            out.append(node)
        self.depth -= 1
        return Node("row", out, span=(start, max(start, self.end() if self.i else 0)))

    def script(self, out):
        token, at = self.take()
        base = out.pop() if out and out[-1].kind not in ("space", "style") else Node("row", span=(at, at))
        if base.kind != "script":
            base = Node("script", [base, None, None], cls=base.cls, span=base.span)
        place = 1 if token == "_" else 2
        if token == "'":
            marks = 1
            while self.i < len(self.tokens) and self.tokens[self.i][0] == "'":
                self.i += 1
                marks += 1
            new = Node("row", [Node("sym", text="′") for _ in range(marks)], span=(at, self.end()))
            if self.peek() == "^":                                                       # f'^2
                self.take()
                new.kids += self.group().kids
        else:
            new = self.group()
        if base.kids[place] is not None:
            self.fail("two %s at one place; group them with {...}" % ("subscripts" if place == 1 else "superscripts"), at)
        base.kids[place] = new
        base.span = (base.span[0], self.end())
        out.append(base)

    def delimiter(self, command):
        token, at = self.take()
        if token not in DELIMITERS:
            self.fail("%s needs a bracket such as ( [ \\{ | or . for none, not %s" % (command, token), at)
        return DELIMITERS[token]

    def atom(self, single=False):
        token, at = self.take()
        self.atoms += 1                                                                   # 波括弧の無い入れ子(\\sqrt\\sqrt x)も同じ上限で数える
        if self.atoms > MAX_DEPTH:
            self.fail("the formula is nested more than %d deep" % MAX_DEPTH)
        node = self._atom(token, at, single)
        self.atoms -= 1
        node.span = (at, self.end())
        return node

    def _atom(self, token, at, single):
        if token == "{":
            self.i -= 1
            return self.group()
        if token[0] != "\\" or len(token) == 1:
            return self.character(token, at, single)
        word = token[1:]
        if word in GREEK:
            return Node("sym", text=GREEK[word], opt="it" if word[0].islower() else None)
        if word in SYMBOLS:
            return Node("sym", text=SYMBOLS[word][0], cls=SYMBOLS[word][1])
        if word in BIG:
            return Node("big", text=BIG[word], cls="op")
        if word in NAMES:
            return Node("name", text=word, cls="op")
        if word in SPACES or word.isspace():
            return Node("space", opt=SPACES.get(word, 0.25))
        if token in DELIMITERS:
            return Node("sym", text=DELIMITERS[token], cls="open" if token in _OPEN else "close" if token in _CLOSE else "ord")
        if word in ("frac", "dfrac", "tfrac"):
            return Node("frac", [self.group(), self.group()], text=word, cls="inner")
        if word == "binom":
            return Node("fence", [Node("row", [Node("frac", [self.group(), self.group()], text="binom", cls="inner")])], opt=("(", ")"), cls="ord", text="binom")
        if word == "sqrt":
            index = None
            if self.peek() == "[":
                _, start = self.take()
                index = self.row(("]",))
                if self.peek() is None:
                    self.fail("] is missing", start)
                self.take()
                while len(index.kids) == 1 and index.kids[0].kind == "row":
                    index = index.kids[0]
                index = index if index.kids else None
            return Node("root", [self.group(), index])
        if word == "text":
            return Node("text", text=self.plain(token))
        if word == "operatorname":
            star = self.peek() == "*"
            if star:
                self.take()
            return Node("name", text=self.plain(token), cls="op", opt="limits" if star else "own")
        if word in FONTS:
            return self.styled(self.group(), FONTS[word], token, at)
        if word in ACCENTS:
            return Node("accent", [self.group()], text=word)
        if word == "degree":
            return Node("script", [Node("row"), None, Node("row", [Node("sym", text="∘", cls="bin")])])
        if word in ("displaystyle", "textstyle"):
            return Node("style", text=word)
        if word == "left":
            left = self.delimiter(token)
            body = self.row(("\\right",))
            if self.peek() is None:
                self.fail("\\left without \\right", at)
            self.take()
            return Node("fence", [body], opt=(left, self.delimiter("\\right")), cls="inner")
        size = re.fullmatch("([bB]igg?)([lrm]?)", word)
        if size:
            return Node("sym", text=self.delimiter(token), opt=SIZES[size[1]], cls={"l": "open", "r": "close", "m": "rel", "": "ord"}[size[2]])
        if word == "begin":
            return self.grid(at)
        if word in _INSTEAD:
            self.fail("%s is not possible here: %s" % (token, _INSTEAD[word]), at)
        self.fail("unknown command %s%s" % (token, close_names(word) if word.isalpha() else ""), at)

    def character(self, token, at, single):
        if token.isdigit() and token.isascii() or token == "." and not single:
            found = _NUMBER.match(self.source, at)
            if found and not single:
                while self.i < len(self.tokens) and self.tokens[self.i][1] < found.end():
                    self.i += 1
                return Node("num", text=found.group())
            return Node("num" if token != "." else "sym", text=token)
        if token in "+*":
            return Node("sym", text=token.replace("*", "∗"), cls="bin")
        if token == "-":
            return Node("sym", text="−", cls="bin")
        if token in "=<>:":
            return Node("sym", text=token, cls="rel")
        if token in "([":
            return Node("sym", text=token, cls="open")
        if token in ")]!?":
            return Node("sym", text=token, cls="close")
        if token in ",;":
            return Node("sym", text=token, cls="punct")
        if token in "/|.@\"`":
            return Node("sym", text=token)
        if token == "~":
            return Node("space", opt=0.25)
        if token == "%":
            self.fail("% starts a comment in LaTeX; write \\%", at)
        if token in "#$":
            self.fail("%s has a special meaning in LaTeX; write \\%s, and leave out the $ around the formula" % (token, token), at)
        if token == "\\":
            self.fail("a single \\ at the end", at)
        if token in _DIRECT:
            kind, text, cls, opt = _DIRECT[token]
            return Node(kind, text=text, cls=cls, opt=opt)
        if token in "°":
            return Node("script", [Node("row"), None, Node("row", [Node("sym", text="∘", cls="bin")])])
        if token.isalpha() and token.isascii():
            return Node("sym", text=token, opt="it")
        if unicodedata.category(token)[0] == "C":
            self.fail("the character U+%04X cannot be drawn" % ord(token), at)
        text = token                                                                    # 日本語など: 続く限り 1 つの文として
        while not single and self.i < len(self.tokens):
            c = self.tokens[self.i][0]
            if len(c) != 1 or ord(c) < 0x250 or c in _DIRECT or unicodedata.category(c)[0] == "C":
                break
            text += c
            self.i += 1
        return Node("text", text=text)

    def styled(self, row, style, command, at):
        """``\\mathrm{...}`` など。字だけなら 1 つの塊、ほかは中の英字・ギリシャ文字に書体を付ける。"""
        if style == "rm" and row.kids and all(k.kind in ("sym", "num") and (k.text.isalnum() and k.text.isascii()) for k in row.kids):
            return Node("text", text="".join(k.text for k in row.kids), opt="rm")
        for node in row.walk():
            if node.kind == "sym" and node.text.isalpha() or node.kind == "num":
                if style == "bf" and "α" <= node.text <= "ϵ":                              # TeX では太字にならない
                    self.fail("%s has no form of %s in LaTeX; write \\boldsymbol{...}" % (command, node.text), at)
                if (style in ("cal", "bb") and node.text.islower() or style == "cal" and node.kind == "num") and node.text.isascii():  # TeX では別の印になる
                    self.fail("%s has capital letters only in LaTeX, not %s" % (command, node.text), at)
                if style != "rm" and any(letter(c, style) == c and not (c.isdigit() and style == "it") and c != "." for c in node.text):
                    self.fail("%s has no form of %s" % (command, node.text), at)
                if node.kind == "sym" or style not in ("it", "rm"):                      # 数は元から立っていて、斜体は無い
                    node.opt = style
        return row.kids[0] if len(row.kids) == 1 else row

    def grid(self, at):
        name = self.plain("\\begin")
        if name not in ENVIRONMENTS:
            hint = {"align": "aligned", "align*": "aligned", "split": "aligned", "equation": None, "equation*": None, "gather": "gathered", "gather*": "gathered",
                    "array": "matrix"}.get(name, "")
            self.fail("unknown environment %s%s" % (name, "; write %s" % hint if hint else "; leave it out" if hint is None else
                                                   close_names(name, ENVIRONMENTS, "")), at)
        rows = [[]]
        while True:
            rows[-1].append(self.row(("&", "\\\\", "\\end")))
            self.cells += 1
            if self.cells > MAX_CELLS:
                self.fail("more than %d cells in one formula" % MAX_CELLS)
            token = self.peek()
            if token is None:
                self.fail("\\end{%s} is missing" % name, at)
            _, place = self.take()
            if token == "\\\\":
                if self.peek() in ("[", "*"):
                    self.fail("LaTeX takes a %s directly after \\\\ as an option; write \\\\ {}%s" % (self.peek(), self.peek()))
                rows.append([])
            elif token == "\\end":
                if self.plain("\\end") != name:
                    self.fail("\\begin{%s} is closed by another \\end" % name, place)
                break
        for cells in rows:                                                              # 「\\ {}[」の {} は守りだけなので落とす
            first = cells[0].kids if cells else []
            if len(first) > 1 and first[0].kind == "row" and not first[0].kids and first[1].text in ("[", "∗"):
                del first[0]
        if len(rows) > 1 and len(rows[-1]) == 1 and not rows[-1][0].kids:                # 終わりの \\
            rows.pop()
        if name == "cases" and max(map(len, rows)) > 2:
            self.fail("cases has at most two columns", at)
        if name == "gathered" and max(map(len, rows)) > 1:
            self.fail("gathered has one column; use aligned", at)
        return Node("grid", rows, text=name, cls="inner" if name in ("cases",) else "ord" if ENVIRONMENTS[name][0] == "" else "inner")


def again(source):
    """:func:`parse` for LaTeX that this module wrote from a formula within the limit: with its spaces, its values and its steps it is longer."""
    return parse(source, 16 * MAX_LENGTH)


def parse(source, limit=MAX_LENGTH):
    """The tree of a formula. *source* is LaTeX without the ``$`` signs; a :class:`Node` is returned as it is."""
    if isinstance(source, Node):
        return source
    if not isinstance(source, str):
        raise TypeError("a formula is a string of LaTeX, not %s" % type(source).__name__)
    size = len(source) if len(source) <= limit else len(source) - sum(map(source.count, " {}"))  # latex() が足す空きと波括弧は数えない
    if size > limit or len(source) > 16 * MAX_LENGTH:
        raise FormulaError("the formula has %d characters; at most %d are read" % (size, limit))
    reader = _Reader(source)
    tree = reader.row()
    if not any(n.kind not in ("row", "space", "style") for n in tree.walk()):
        raise FormulaError("the formula is empty")
    return tree


def bare(node):
    """The element below an index or an exponent."""
    return node.kids[0] if node.kind == "script" else node


def argument_end(kids, i, wide=False):
    """Where the argument of a function (``sin``, ``\\operatorname{...}``) ends that begins at ``kids[i]``; *i* itself when there is none.

    The one place that says it, for the value, MathML and Office. A bracket directly after the function is the whole argument. Otherwise the
    argument is the product up to the next sign, bracket or function: ``\\sin 2x \\cos y`` is sin(2x) cos(y). ``\\sin\\cos x`` is sin(cos x).
    *wide*: after ``\\lim`` and the like the product goes on over brackets and functions, as after a sum."""
    n = len(kids)
    while i < n and kids[i].kind == "space":
        i += 1
    if i >= n or kids[i].kind == "style" or kids[i].cls in ("bin", "rel", "close", "punct"):
        return i

    def tail(j):                                                                          # % と ! は、直前の数のもの
        while j < n and kids[j].kind == "sym" and kids[j].text in ("%", "!"):
            j += 1
        return j

    def closing(at):                                                                      # at の括弧(か |)の閉じる側の次。無ければ at
        depth, wait = 0, True                                                             # wait: 次は項の始まり(その | は開く側)
        for j in range(at, n):
            k = bare(kids[j])
            if k.kind == "space":
                continue
            opens = k.kind == "sym" and (k.cls == "open" or k.text == "|" and k.cls != "close" and wait)
            closes = k.kind == "sym" and not opens and (k.cls == "close" and k.text not in ("!", "?") or k.text == "|")
            depth += opens - closes
            if closes and depth == 0:
                return j + 1
            wait = opens or k.cls in ("bin", "rel", "punct", "op") or k.kind == "sym" and k.text == "/"
        return at
    first = bare(kids[i])
    if first.kind == "name":
        return argument_end(kids, i + 1, has_limits(first))
    if first.kind == "fence":
        return tail(i + 1)
    if first.kind == "sym" and (first.cls == "open" or first.text == "|"):
        return tail(max(closing(i), i + 1))
    wide, end = wide or first.kind == "big", i
    while i < n:
        k, b = kids[i], bare(kids[i])
        if k.kind == "space":
            i += 1
            continue
        if k.kind == "style" or k.cls in ("bin", "rel", "close", "punct") or b.kind == "sym" and b.text in ("/", "%"):
            break
        bracket = b.kind == "sym" and (b.cls == "open" or b.text == "|")
        if not wide and (bracket or k.cls == "op" or b.kind in ("fence", "name", "big")):
            break
        if bracket and closing(i) == i:
            break
        i = end = tail(closing(i) if bracket else i + 1)
    return end


_GROUPED = re.compile(r"(?:[1-9][0-9]{0,2}(?: [0-9]{3})+|[0-9]+)(?:\.(?:[0-9]{3} )+[0-9]{1,3}|\.[0-9]+)?")


def opened(kids):
    """*kids* with every ``{...}`` opened: braces are not drawn, so ``5{-3}`` is 5 - 3. Where the reader of the drawing and the writer of the
    braces would disagree (``a/{b+c}``, drawn a/b+c), the group is refused."""
    out = []
    for i, k in enumerate(kids):
        if k.kind != "row":
            out.append(k)
            continue
        inside = opened(k.kids)
        solid = [n for n in inside if n.kind not in ("space", "style")]
        before = next((n for n in reversed(out) if n.kind not in ("space", "style")), None)
        after = next((n for n in kids[i + 1:] if n.kind not in ("space", "style") and (n.kind != "row" or n.kids)), None)
        depth, signs = 0, []
        for at, n in enumerate(solid):
            b = bare(n)
            depth += (b.cls == "open") - (b.cls == "close" and b.text not in ("!", "?")) if b.kind == "sym" else 0
            if depth == 0 and n.kind == "sym" and n.text in ("+", "−") and (at == 0 or solid[at - 1].cls not in ("bin", "rel", "open", "punct")):
                signs.append(at)
        fine = True
        if len(signs) > (0 in signs) or signs and before is not None:
            free = before is None or before.text == "+" or before.cls in ("rel", "open", "punct")
            term = before is not None and before.cls not in ("bin", "op") and before.text != "/" and signs[0] == 0
            fine = (free or term) and (len(solid) == 1 or after is None or after.cls in ("rel", "close", "punct") and after.text not in ("!", "%") or after.text in ("+", "−"))
            if len(solid) > 1 and signs == [0] and before is not None and before.text in ("×", "⋅", "∗", "÷", "/", "−"):    # a \\times {-b}
                fine, inside = True, [Node("fence", [k], opt=("(", ")"), cls="inner", span=k.span)]
                solid = inside
        if fine and before is not None and bare(before).kind == "name" and solid:
            fine = argument_end(solid, 0, has_limits(bare(before))) == len(solid)
        if not fine:
            raise FormulaError("the braces of {%s} are not drawn, so the formula reads differently without them; write \\left(%s\\right)" % ((latex(k),) * 2))
        out += inside
    return out


def joined_numbers(kids):
    """*kids* without spaces, with the digits that are drawn as one number as one ``num``: ``1\\,000`` is 1000 and ``1 000`` (drawn as 1000) too.

    Numbers beside each other that are not groups of three digits (``2\\,30``) have no single meaning and are refused."""
    kids = opened(kids)
    out, gap, run = [], "", []                                                            # run: いま読んでいる数の [字, 空き, 字 ...]

    def flush():
        if len(run) > 1:
            text = "".join(run)
            if not _GROUPED.fullmatch(text):
                raise FormulaError("%s are numbers beside each other: write \\times between them, or groups of three digits as in 1\\,000" % text.replace(" ", "\\,"))
            out[-1] = Node("num", text=text.replace(" ", ""), opt=out[-1].opt, span=out[-1].span)
        run.clear()
    for k in kids:
        if k.kind == "style":
            continue
        if k.kind == "space":
            gap += " " if 0 < k.opt <= 0.25 else "" if k.opt == 0 else "  "
            continue
        if k.kind == "script" and k.kids[0].kind == "num" and run:                       # 1\\,000^2 の指数は、数の全体に付く
            run += [gap, k.kids[0].text]
            flush()
            out[-1] = Node("script", [out[-1], *k.kids[1:]], cls=k.cls, span=k.span)
        elif k.kind == "num":
            if run:
                run += [gap, k.text]
            else:
                run.append(k.text)
                out.append(k)
        else:
            flush()
            out.append(k)
        gap = ""
    flush()
    return out


def _split_lines(tree):
    """``(formula, lines)``: a formula with lines of plain text below it (``gathered`` with only ``\\text`` from its second line on), taken apart.
    ``lines`` holds one row for each line; it is empty for every other formula."""
    if len(tree.kids) == 1 and tree.kids[0].kind == "grid" and tree.kids[0].text == "gathered" and len(tree.kids[0].kids) > 1:
        first, *rest = [row[0] for row in tree.kids[0].kids]
        if all(len(r.kids) == 1 and r.kids[0].kind == "text" for r in rest) and not all(k.kind == "text" for k in first.kids):
            return first, rest
    return tree, []


# --------------------------------------------------------------------------- #
# tree -> LaTeX
# --------------------------------------------------------------------------- #
def _first(table):
    out = {}
    for word, value in table.items():
        out.setdefault(value[0] if isinstance(value, tuple) else value, "\\" + word)
    return out


_TO_SYMBOL = {**_first(SYMBOLS), **_first(GREEK), "−": "-", "∗": "*", ":": ":"}
_TO_KIND = {}                                                            # (字, 種類) -> 命令。\perp と \bot、: と \colon のように、同じ字でも空きが違う
for _w, _v in SYMBOLS.items():
    _TO_KIND.setdefault(_v, "\\" + _w)
_TO_BIG = _first(BIG)
_TO_DELIMITER = {"(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "/": "/", "": ".", "{": "\\{", "}": "\\}", "‖": "\\|", "⟨": "\\langle", "⟩": "\\rangle", "⌊": "\\lfloor",
                 "⌋": "\\rfloor", "⌈": "\\lceil", "⌉": "\\rceil"}
_TO_FONT = {"rm": "mathrm", "bf": "mathbf", "bi": "boldsymbol", "cal": "mathcal", "bb": "mathbb"}
_TO_SPACE = {v: "\\" + k for k, v in reversed(list(SPACES.items()))}


def escape_text(text):
    """*text* as the inside of ``\\text{...}``: every character stands for itself and none acts as a command.

    利用者の字を式に入れる時は必ずここを通す。``\\ { } $ & # % _ ^ ~ < > |`` を逃がし、``--`` などの合字も止める。"""
    out, last = [], ""
    for c in str(text):
        if c in "\r\n\t":
            c = " "
        if unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn"):
            raise FormulaError("the character U+%04X cannot be written in LaTeX" % ord(c))
        if c == last and c in "-'`,":
            out.append("{}")
        elif c == "`" and last in "?!" and last:
            out.append("{}")
        out.append("\\ " if c == " " and last == " " else _TEXT_ESCAPES.get(c, c))
        last = c
    return "".join(out)


def _group(node):
    return "{" + latex(node) + "}"


def latex(node):
    """The LaTeX of a tree; :func:`parse` reads it back to the same tree. Only commands of LaTeX with amsmath and amssymb."""
    kind, text, opt = node.kind, node.text, node.opt
    if kind == "row":
        return " ".join(_group(k) if k.kind == "row" else latex(k) for k in node.kids)
    if kind == "sym":
        if isinstance(opt, float):
            word = next(w for w, s in SIZES.items() if s == opt)
            return "\\%s%s%s" % (word, {"open": "l", "close": "r", "rel": "m"}.get(node.cls, ""), _TO_DELIMITER[text])
        if text in _TO_DELIMITER and not text.isalnum():
            if text in "|‖":
                return {"open": "\\lvert", "close": "\\rvert"}.get(node.cls, "|") if text == "|" else {"open": "\\lVert", "close": "\\rVert"}.get(node.cls, "\\|")
            return _TO_DELIMITER[text]
        if opt == "rm" and text == "μ":
            return "\\mathrm{\\mu}"
        if opt == "rm" and text == "Å":
            return "\\text{Å}"
        if opt == "it" and "Α" <= text <= "Ω":
            return "\\mathit{%s}" % _TO_SYMBOL[text]
        plain = _TO_KIND.get((text, node.cls)) or _TO_SYMBOL.get(text, text)
        return "\\%s{%s}" % (_TO_FONT[opt], plain) if opt in _TO_FONT else plain
    if kind == "num":
        return "\\%s{%s}" % (_TO_FONT[opt], text) if opt in _TO_FONT else text
    if kind == "text":
        return "\\mathrm{%s}" % text if opt == "rm" else "\\text{%s}" % escape_text(text)
    if kind == "name":
        if text in NAMES and opt not in ("own",):
            return "\\" + text + (" \\" + opt if opt else "")
        return "\\operatorname%s{%s}" % ("*" if opt == "limits" else "", escape_text(text))
    if kind == "big":
        return _TO_BIG[text] + (" \\" + opt if opt else "")
    if kind == "space":
        return _TO_SPACE[opt]
    if kind == "style":
        return "\\" + text
    if kind == "frac":
        return "\\" + text + _group(node.kids[0]) + _group(node.kids[1])
    if kind == "root":
        index = "" if node.kids[1] is None else latex(node.kids[1])
        return "\\sqrt" + ("[%s]" % ("{" + index + "}" if "]" in index else index) if index else "") + _group(node.kids[0])
    if kind == "accent":
        return "\\" + text + _group(node.kids[0])
    if kind == "fence":
        if text == "binom":
            return latex(node.kids[0].kids[0])
        return "\\left%s %s \\right%s" % (_TO_DELIMITER[opt[0]], latex(node.kids[0]), _TO_DELIMITER[opt[1]])
    if kind == "grid":
        rows = [" & ".join(map(latex, r)) for r in node.kids]
        rows = [("{}" if i and r.startswith(("[", "*")) else "") + r for i, r in enumerate(rows)]
        if rows[-1] == "" and len(rows) > 1:                                             # 空の最後の行を落とさない
            rows.append("")
        return "\\begin{%s} %s \\end{%s}" % (text, " \\\\ ".join(rows), text)
    base, low, high = node.kids
    if base.kind == "row" and not base.kids:
        if low is None and high is not None and [k.text for k in high.kids] == ["∘"]:
            return "{}^{\\circ}"
        out = "{}"
    else:
        out = _group(base) if base.kind in ("row", "script", "space") else latex(base)
    out += "_" + _group(low) if low is not None else ""
    if high is not None:
        marks = len(high.kids) if high.kids and all(k.text == "′" for k in high.kids) else 0
        out += "'" * marks if marks and low is None else "^" + _group(high)
    return out


def packages(node):
    """The LaTeX packages that :func:`latex` of this tree needs, and ``"CJK"`` when it has characters that pdfLaTeX has no font for."""
    need, cjk = {"amsmath"}, False
    for n in node.walk():
        if n.kind == "sym" and (n.opt == "bb"):
            need.add("amssymb")
        if n.kind == "num" and n.opt == "bb":                            # amssymb の \mathbb に数字は無い
            need.add("unicode-math")
        if n.kind in ("text", "name") and any(ord(c) > 0x2E7F for c in n.text):
            cjk = True
    return sorted(need) + (["CJK"] if cjk else [])


# --------------------------------------------------------------------------- #
# Characters of the mathematical alphabets
# --------------------------------------------------------------------------- #
_HOLES = {0x1D455: "ℎ", 0x1D49D: "ℬ", 0x1D4A0: "ℰ", 0x1D4A1: "ℱ", 0x1D4A3: "ℋ", 0x1D4A4: "ℐ", 0x1D4A7: "ℒ", 0x1D4A8: "ℳ", 0x1D4AD: "ℛ", 0x1D4BA: "ℯ", 0x1D4BC: "ℊ",
          0x1D4C4: "ℴ", 0x1D53A: "ℂ", 0x1D53F: "ℍ", 0x1D545: "ℕ", 0x1D547: "ℙ", 0x1D548: "ℚ", 0x1D549: "ℝ", 0x1D551: "ℤ"}
_LATIN = {"it": (0x1D434, 0x1D44E), "bf": (0x1D400, 0x1D41A), "bi": (0x1D468, 0x1D482), "cal": (0x1D49C, 0x1D4B6), "bb": (0x1D538, 0x1D552)}
_GREEK_AT = {"it": (0x1D6E2, 0x1D6FC), "bf": (0x1D6A8, 0x1D6C2), "bi": (0x1D71C, 0x1D736)}
_GREEK_MORE = "∂ϵϑϰϕϱϖ"


def letter(c, style):
    """The character of a mathematical alphabet: ``letter("x", "it")`` is the italic x. A character without one is returned as it is."""
    if style in (None, "rm") or not isinstance(style, str) or len(c) != 1:
        return c
    if c.isascii() and c.isalpha():
        code = _LATIN[style][c.islower()] + ord(c) - ord("a" if c.islower() else "A")
        return _HOLES.get(code, chr(code))
    if c.isdigit() and c.isascii():
        return chr(0x1D7CE + int(c)) if style in ("bf", "bi") else chr(0x1D7D8 + int(c)) if style == "bb" else c
    if style in _GREEK_AT:
        if "α" <= c <= "ω":
            return chr(_GREEK_AT[style][1] + ord(c) - 0x3B1)
        if "Α" <= c <= "Ω":
            return chr(_GREEK_AT[style][0] + ord(c) - 0x391)
        if c in _GREEK_MORE:
            return chr(_GREEK_AT[style][1] + 25 + _GREEK_MORE.index(c))
    return c


def _escape(text):
    return html.escape(str(text), quote=True)


def shown_name(node):
    """What is drawn for a ``name`` node: ``limsup`` is drawn as two words."""
    return _WIDE.get(node.text, node.text) if node.opt != "own" else node.text


def has_limits(node):
    """Are the scripts of this node set above and below it in a displayed formula?"""
    if node.kind == "big":
        return node.opt == "limits" or node.opt != "nolimits" and node.text not in INTEGRALS
    return node.kind == "name" and (node.opt == "limits" or node.opt is None and node.text in LIMIT_NAMES)


# --------------------------------------------------------------------------- #
# tree -> MathML
# --------------------------------------------------------------------------- #
def _mathml_row(node):
    kids, out = node.kids if node.kind == "row" else [node], []
    end = {}                                                                              # 関数の引数の終わり -> 閉じる <mrow> の数
    before = None                                                                         # 直前の、空きでない要素
    for i, k in enumerate(kids):
        out.append("</mrow>" * end.pop(i, 0))
        if k.kind == "style" and i + 1 < len(kids):                                       # \\displaystyle は、この並びの終わりまで効く
            level = {"displaystyle": 'displaystyle="true" scriptlevel="0"', "textstyle": 'displaystyle="false" scriptlevel="0"',
                     "scriptstyle": 'displaystyle="false" scriptlevel="1"', "scriptscriptstyle": 'displaystyle="false" scriptlevel="2"'}[k.text]
            out.append("<mstyle %s>%s</mstyle>" % (level, _mathml_row(Node("row", kids[i + 1:]))))
            break
        if k.kind == "sym" and k.text in "+−±∓" and k.text and (before is None or before.cls in ("bin", "rel", "open", "punct", "op")):
            out.append('<mo form="prefix">%s</mo>' % k.text)                              # 符号。引き算の空きを付けない
        else:
            out.append(_mathml(k))
        before = before if k.kind == "space" else k
        base = k.kids[0] if k.kind == "script" else k
        if base.kind == "name" and i + 1 < len(kids) and kids[i + 1].kind != "space" and kids[i + 1].cls in ("ord", "op"):
            out.append('<mspace width="0.167em"/>')                                       # sin θ の間。ブラウザーは空けてくれない
        if base.kind == "name":                                                          # 引数を 1 つの塊に。U+2061 は「関数を当てる」の見えない印
            stop = argument_end(kids, i + 1, has_limits(base))
            if stop > i + 1:
                out.append("<mo>\u2061</mo><mrow>")
                end[stop] = end.get(stop, 0) + 1
    out.append("</mrow>" * sum(end.values()))
    return "<mrow>%s</mrow>" % "".join(out)


def _mathml_grid(node):
    left, right = ENVIRONMENTS[node.text]
    columns = max(map(len, node.kids))
    side = {"cases": ["left"] * columns, "aligned": ["right", "left"] * columns}.get(node.text, ["center"] * columns)
    tight = ";padding-left:0;padding-right:0" if node.text == "aligned" else ""
    body = "".join("<mtr>%s</mtr>" % "".join('<mtd style="text-align:%s%s">%s</mtd>' % (side[j], tight, _mathml_row(c)) for j, c in enumerate(r)) for r in node.kids)
    style = ' displaystyle="true"' if node.text in ("aligned", "gathered") else ""
    table = '<mtable columnalign="%s"%s>%s</mtable>' % (" ".join(side[:columns]), style, body)
    if not left and not right:
        return table
    return "<mrow>%s%s%s</mrow>" % ("<mo>%s</mo>" % left, table, "<mo>%s</mo>" % right if right else "")


def _mathml(node):
    kind, text, opt = node.kind, node.text, node.opt
    if kind == "row":
        return _mathml_row(node)
    if kind == "sym":
        if isinstance(opt, float):
            return '<mo minsize="%.1fem" maxsize="%.1fem">%s</mo>' % (opt, opt, _escape(text)) if text else ""
        if text.isalpha() or text in "∞∂∇∅":
            plain = opt in (None, "rm") and len(text) == 1
            return "<mi%s>%s</mi>" % (' mathvariant="normal"' if plain else "", _escape(text if opt == "it" else letter(text, opt)))
        fixed = ' stretchy="false"' if node.cls in ("open", "close") or text in "|‖/" else ""
        return "<mo%s>%s</mo>" % (fixed, _escape(text))
    if kind == "num":
        return "<mn>%s</mn>" % "".join(letter(c, opt) for c in text)
    if kind == "text":
        return '<mi mathvariant="normal">%s</mi>' % _escape(text) if opt == "rm" else "<mtext>%s</mtext>" % _escape(text).replace(" ", "\u00a0")
    if kind == "name":
        return '<mi mathvariant="normal">%s</mi>' % _escape(shown_name(node))
    if kind == "big":
        return "<mo>%s</mo>" % text
    if kind == "space":
        return '<mspace width="%.3fem"/>' % opt
    if kind == "style":
        return ""
    if kind == "frac":
        more = {"dfrac": ' displaystyle="true"', "tfrac": ' displaystyle="false"', "binom": ' linethickness="0"'}.get(text, "")
        return "<mfrac%s>%s%s</mfrac>" % (more, _mathml_row(node.kids[0]), _mathml_row(node.kids[1]))
    if kind == "root":
        body = _mathml_row(node.kids[0])
        return "<msqrt>%s</msqrt>" % body if node.kids[1] is None else "<mroot>%s%s</mroot>" % (body, _mathml_row(node.kids[1]))
    if kind == "fence":
        sides = ['<mo stretchy="true">%s</mo>' % _escape(c) if c else "" for c in opt]
        return "<mrow>%s%s%s</mrow>" % (sides[0], _mathml_row(node.kids[0]), sides[1])
    if kind == "accent":
        if text in ("overline", "underline"):                                             # Chromium は線の字を伸ばさないので、罫線で引く
            side = "top" if text == "overline" else "bottom"
            return '<mrow style="border-%s:0.05em solid;padding-%s:0.12em">%s</mrow>' % (side, side, _mathml_row(node.kids[0]))
        sign = {"bar": "¯", "hat": "^", "tilde": "~", "dot": "˙", "ddot": "¨", "vec": "→"}[text]
        return '<mover>%s<mo stretchy="false">%s</mo></mover>' % (_mathml_row(node.kids[0]), sign)     # accent="true" だと Chromium では字に重なる
    if kind == "grid":
        return _mathml_grid(node)
    base, low, high = node.kids
    names = ("munder", "mover", "munderover") if has_limits(base) else ("msub", "msup", "msubsup")
    tag = names[2] if low is not None and high is not None else names[0] if low is not None else names[1]
    return "<%s>%s%s%s</%s>" % (tag, _mathml_row(base), "" if low is None else _mathml_row(low), "" if high is None else _mathml_row(high), tag)


def mathml(node, display=True):
    """The formula as a ``<math>`` element for HTML pages; the LaTeX is kept beside it as an annotation."""
    return ('<math xmlns="http://www.w3.org/1998/Math/MathML" display="%s"><semantics>%s<annotation encoding="application/x-tex">%s</annotation></semantics></math>'
            % ("block" if display else "inline", _mathml_row(node), _escape(latex(node))))


# --------------------------------------------------------------------------- #
# tree -> OMML (Office Math Markup Language)
# --------------------------------------------------------------------------- #
OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_PAIRS = {"(": ")", "[": "]", "{": "}", "⟨": "⟩", "⌊": "⌋", "⌈": "⌉", "|": "|", "‖": "‖"}


_TIMES = ("×", "⋅", "∗", "÷")


class _Omml:
    """*slides*: PowerPoint は字の書体を各 run に要り、いくつかの要素を持てない([MS-ODRAWXML] の Math の節)。"""

    def __init__(self, slides=False):
        self.slides, self.in_array = slides, 0

    def run(self, text, style="p", plain=False, literal=False):
        if text == "":
            return ""
        inside = ("<m:lit/>" if literal else "") + ("<m:nor/>" if plain else {
            "cal": '<m:scr m:val="script"/><m:sty m:val="p"/>', "bb": '<m:scr m:val="double-struck"/><m:sty m:val="p"/>'}.get(style, '<m:sty m:val="%s"/>' % style))
        face = ('<a:rPr lang="en-US"%s><a:latin typeface="Cambria Math"/></a:rPr>' % (' i="1"' if style == "i" else "") if self.slides else
                '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>')
        return '<m:r><m:rPr>%s</m:rPr>%s<m:t xml:space="preserve">%s</m:t></m:r>' % (inside, face, _escape(text))

    def delimited(self, left, right, body):
        return '<m:d><m:dPr><m:begChr m:val="%s"/><m:endChr m:val="%s"/></m:dPr><m:e>%s</m:e></m:d>' % (_escape(left), _escape(right), body)

    def row(self, nodes):
        nodes, out, i = self.paired(list(nodes)), [], 0
        while i < len(nodes):
            node = nodes[i]
            base = node.kids[0] if node.kind == "script" else node
            if base.kind == "big":                                       # 後ろの項を、次の関係記号・足し算の前まで抱える
                j = i + 1
                while j < len(nodes) and (nodes[j].cls not in ("rel", "punct", "bin") or nodes[j].text in _TIMES and j + 1 < len(nodes)):
                    j += 1
                while j > i + 1 and nodes[j - 1].kind == "space":
                    j -= 1
                out.append(self.nary(node, base, self.row(nodes[i + 1:j])))
                i = j
            elif base.kind == "name":
                j = i + 1
                while j < len(nodes) and nodes[j].kind == "space":
                    j += 1
                stop = argument_end(nodes, i + 1, has_limits(base))
                has = stop > j
                body = self.row(nodes[j:stop]) if has else ""
                out.append("<m:func><m:fName>%s</m:fName><m:e>%s</m:e></m:func>" % (self.one(node), body) if has else self.one(node))
                i = stop if has else i + 1
            else:
                out.append(self.one(node))
                i += 1
        return "".join(out)

    @staticmethod
    def paired(nodes):
        """``( ... )`` in a row become one bracketed part, as Word keeps them; an exponent on ``)`` then belongs to the whole."""
        stack, out = [], []
        for node in nodes:
            base = node.kids[0] if node.kind == "script" else node
            is_sign = base.kind == "sym" and base.text in "()[]{}⟨⟩⌊⌋⌈⌉|‖" and base.text != ""
            if is_sign and node.kind == "sym" and base.cls == "open":
                stack.append((len(out), base.text))
            elif is_sign and base.cls == "close" and stack and _PAIRS.get(stack[-1][1]) == base.text:
                at, left = stack.pop()
                body = Node("fence", [Node("row", out[at + 1:])], opt=(left, base.text))
                del out[at:]
                out.append(Node("script", [body, *node.kids[1:]]) if node.kind == "script" else body)
                continue
            out.append(node)
        return out

    def nary(self, node, base, body):
        low, high = (node.kids[1], node.kids[2]) if node.kind == "script" else (None, None)
        return ('<m:nary><m:naryPr><m:chr m:val="%s"/><m:limLoc m:val="%s"/>%s%s</m:naryPr><m:sub>%s</m:sub><m:sup>%s</m:sup><m:e>%s</m:e></m:nary>' % (
            base.text, "undOvr" if has_limits(base) else "subSup", '<m:subHide m:val="1"/>' if low is None else "", '<m:supHide m:val="1"/>' if high is None else "",
            "" if low is None else self.one(low), "" if high is None else self.one(high), body))

    def matrix(self, node):
        columns = max(map(len, node.kids))
        side = {"cases": "left"}.get(node.text, "center")
        align = "" if self.slides else '<m:mcJc m:val="%s"/>' % side
        rows = "".join("<m:mr>%s</m:mr>" % "".join("<m:e>%s</m:e>" % (self.one(r[j]) if j < len(r) else "") for j in range(columns)) for r in node.kids)
        return ('<m:m><m:mPr><m:plcHide m:val="1"/><m:mcs><m:mc><m:mcPr><m:count m:val="%d"/>%s</m:mcPr></m:mc></m:mcs></m:mPr>%s</m:m>' % (columns, align, rows))

    def lines(self, node):
        """式の並び。``&`` は Word の「そろえる印」なので、字としての & には印(m:lit)を付ける。"""
        self.in_array += 1
        out = "<m:eqArr>%s</m:eqArr>" % "".join("<m:e>%s</m:e>" % self.run("&").join(self.one(c) for c in r) for r in node.kids)
        self.in_array -= 1
        return out

    def one(self, node):
        kind, text, opt = node.kind, node.text, node.opt
        if kind == "row":
            return self.row(node.kids)
        if kind == "sym":
            return self.run(text, {"it": "i", "bf": "b"}.get(opt, opt if opt in ("bi", "cal", "bb") else "p"), literal=text == "&" and self.in_array > 0)
        if kind == "num":
            return self.run(text, {"bf": "b", "bi": "bi"}.get(opt, "p"))
        if kind == "text":
            return self.run(text, plain=opt != "rm", literal="&" in text and self.in_array > 0)
        if kind == "name":
            return self.run(shown_name(node))
        if kind == "space":
            return self.run("\u2003" * round(opt) if opt >= 1 else "\u00a0" if opt == 0.25 else "\u2009" if opt < 0.2 else "\u2005", plain=False) if opt > 0 else ""
        if kind == "style":
            return ""
        if kind == "frac":
            style = '<m:fPr><m:type m:val="noBar"/></m:fPr>' if text == "binom" else ""
            return "<m:f>%s<m:num>%s</m:num><m:den>%s</m:den></m:f>" % (style, self.one(node.kids[0]), self.one(node.kids[1]))
        if kind == "root":
            hide = '<m:radPr><m:degHide m:val="1"/></m:radPr>' if node.kids[1] is None else ""
            return "<m:rad>%s<m:deg>%s</m:deg><m:e>%s</m:e></m:rad>" % (hide, "" if node.kids[1] is None else self.one(node.kids[1]), self.one(node.kids[0]))
        if kind == "fence":
            return self.delimited(opt[0], opt[1], self.one(node.kids[0]))
        if kind == "accent":
            body = self.one(node.kids[0])
            if text in ("overline", "underline"):
                return '<m:bar><m:barPr><m:pos m:val="%s"/></m:barPr><m:e>%s</m:e></m:bar>' % ("top" if text == "overline" else "bot", body)
            return '<m:acc><m:accPr><m:chr m:val="%s"/></m:accPr><m:e>%s</m:e></m:acc>' % ("\u0305" if text == "bar" else ACCENTS[text], body)
        if kind == "grid":
            body = self.lines(node) if node.text in ("aligned", "gathered") else self.matrix(node)
            left, right = ENVIRONMENTS[node.text]
            return self.delimited(left, right, body) if left or right else body
        if kind == "big":
            return self.nary(node, node, "")
        base, low, high = node.kids
        if base.kind == "big":
            return self.nary(node, base, "")
        body, low, high = self.one(base), "" if low is None else self.one(low), "" if high is None else self.one(high)
        if has_limits(base):
            if low:
                body = "<m:limLow><m:e>%s</m:e><m:lim>%s</m:lim></m:limLow>" % (body, low)
            return "<m:limUpp><m:e>%s</m:e><m:lim>%s</m:lim></m:limUpp>" % (body, high) if high else body
        tag = "sSubSup" if low and high else "sSub" if low else "sSup"
        return "<m:%s><m:e>%s</m:e>%s%s</m:%s>" % (tag, body, "<m:sub>%s</m:sub>" % low if low else "", "<m:sup>%s</m:sup>" % high if high else "", tag)


def omml(node, slides=False):
    """The inside of an ``<m:oMath>`` element (the prefixes ``m`` and ``w`` or ``a`` must be declared around it)."""
    return _Omml(slides).one(node)
