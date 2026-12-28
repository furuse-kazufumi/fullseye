# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Plain words into a condition: ``面積が200以上で、丸い順に3個`` -> ``area >= 200 then top(circularity, 3)``. Fixed rules, on this computer, no AI model.

Nothing is used silently: :func:`read` gives a :class:`Reading` with the condition as text, to be shown and accepted by the person. Every word must be
known: when one is not, or when the sentence can mean two things, there is no condition but the reason and, where there are, the possible ones
(``choices``). A word without a number ("large", "round") gets a border from the data, the third of the regions at that end, and is listed in
``guesses``. The words of all languages of the window are in one table; adding a way to say something is adding a line there.
"""
from __future__ import annotations

import difflib
import math
import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np

import selectcond
from fullseye_view_conditions import _number, number_text
from fullseye_view_features_measure import COLUMNS

# kinds: F column, V adjective (column, direction), S superlative, C comparison, I the same made with "larger"/"smaller" (means the area when no
# column is named), NOT, DROP before what goes, OUT behind it, KEEP, AND, OR, THEN, SEP, STOP, ORDER, ABOUT, HAS, EDGE, AREA, "" words without meaning here
_TABLE = """
F area | 面积 면적 大きさ サイズ 面積 size area aire surface fläche größe 大小 크기
F rect_length | 長さ length longueur länge 长度 長度 길이
F rect_width | 幅 太さ width largeur breite 宽度 寬度 너비 폭
F circularity | 丸さ 円形度 円らしさ circularity roundness rondeur rundheit circularité 圆度 圓度 圓形度 원형도
F eccentricity | 細長さ elongation 細長度 细长度 길쭉함
F mean | 明るさ 濃度 平均濃度 輝度 brightness gray grey luminosité helligkeit 亮度 灰度 밝기
F orientation_deg | 向き 角度 傾き 方向 orientation direction angle richtung winkel ausrichtung 각도 방향
F perimeter | 周囲長 周長 周长 perimeter périmètre umfang 둘레
F holes | 穴の数 穴 holes hole löcher loch trous trou 孔 孔数 孔數 구멍 구멍이
F contrast | コントラスト contrast contraste kontrast 对比度 對比度 대비
V area + | 大きい 大きな 大きく large big große großen großer grandes grands 大的 큰
V area - | 小さい 小さな 小さく small tiny kleine kleinen petites petits 小的 작은
V circularity + | rund 丸い 丸く round runde runden rondes ronds 圆的 圓的 圆形的 둥근
V eccentricity + | 細長い 細長く elongated längliche länglichen allongées allongés 细长的 細長的 细长 細長 길쭉한
V mean + | 明るい 明るく bright helle hellen claires clairs 亮的 밝은
V mean - | 暗い 暗く dark dunkle dunklen sombres 暗的 어두운
V rect_length + | 長い 長く long lange langen longues longs 长的 長的 긴
V rect_length - | 短い 短く short kurze kurzen courtes courts 短的 짧은
V rect_width + | 太い 太く 幅の広い 広い wide thick breite breiten larges 宽的 寬的 넓은 굵은
V rect_width - | 細い 細く 幅の狭い 狭い narrow thin schmale schmalen étroites 窄的 좁은 가는
V x - | 左の方 左側 左寄り
V x + | 右の方 右側 右寄り
V y - | 上の方 上側 上寄り
V y + | 下の方 下側 下寄り
S area + | largest biggest größten größte plus_grandes plus_grands 最大的 最大 가장_큰
S area - | smallest kleinsten kleinste plus_petites plus_petits 最小的 最小 가장_작은
S circularity + | roundest rundesten plus_rondes 最圆的 最圓的 가장_둥근
S eccentricity + | most_elongated 最细长的 最細長的
S mean + | brightest hellsten 最亮的 가장_밝은
S mean - | darkest dunkelsten 最暗的 가장_어두운
S rect_length + | longest längsten plus_longues 最长的 最長的 가장_긴
S rect_length - | shortest kürzesten 最短的
C >= | nicht_kleiner_als nicht_weniger_als nicht_unter 以上 at_least no_less_than not_less_than or_more or_over mindestens au_moins d'au_moins 至少 不小于 不小於 不少于 不少於 不低于 이상 ≥
C <= | 以下 at_most no_more_than not_more_than up_to or_less or_fewer or_below no_larger_than not_larger_than no_greater_than not_greater_than höchstens au_plus d'au_plus nicht_größer_als nicht_mehr_als 至多 不大于 不大於 不超过 不超過 이하 ≤
C > | 超 を超える を超え 超える 超え more_than greater_than over above exceeding mehr_als über supérieure_à supérieures_à supérieur_à supérieurs_à plus_de 大于 大於 超过 超過 高于 高於 초과
C < | 未満 を下回る less_than fewer_than below under weniger_als unter inférieure_à inférieures_à inférieur_à inférieurs_à moins_de 小于 小於 低于 低於 미만
C == | ちょうど と等しい に等しい exactly equal_to genau gleich exactement 等于 等於 恰好 정확히
I > | より大きい より大きく より大きな larger_than bigger_than größer_als plus_grandes_que plus_grande_que plus_grand_que plus_grands_que 보다_큰 보다_크고
I < | より小さい より小さく より小さな smaller_than kleiner_als plus_petites_que plus_petite_que plus_petit_que plus_petits_que 보다_작은 보다_작고
NOT | 無くて なくて ではない でない じゃない ない 無い なし not no nicht keine non 이_아닌 가_아닌 아닌 없는
DROP | remove drop exclude discard without except except_for everything_except all_except ohne außer entferne sans sauf enlever retirer 去掉 去除 不要 排除 删除 刪除 除了
OUT | を外す を外して を除く を除いて を除外 を除外する は要らない はいらない は不要 は除く は外す を取り除く を消す 以外 外す 外して 除く 除いて 要らない いらない 不要 entfernen weglassen 은_제외 는_제외 을_제외 를_제외 제외 제외하고 빼고
KEEP | だけ残す を残す を残して 残す 残して だけ のみ だけを表示 keep only show nur seulement garder 只要 保留 만
AND | かつ で て and und et 且 并且 並且 而且 和 이고 고 그리고
OR | または 又は もしくは か or oder ou 或 或者 또는
THEN | and_then then puis dann 然后 然後
SEP | 、 , ，
STOP | 。 ; ；
ORDER | 順に 順で 順 方から 순서로 순으로
ABOUT | 約 およそ だいたい くらい くらいの ぐらい ぐらいの 程度 程度の about around roughly approximately ungefähr etwa environ 大约 大約 左右 약 정도
HAS | がある のある ある with mit avec 有 있는
EDGE | 縁に触れている 縁に触れてい 縁に触れた 縁に触れる 端に触れている 端に触れてい 端に触れた 縁に接触している 縁に接触してい 縁に接触 境界に触れている 境界に触れてい touching_the_border touching_the_edge touch_the_border at_the_border at_the_edge on_the_border am_rand touchent_le_bord au_bord 接触边界的 接觸邊界的 接触边界 接觸邊界 경계에_닿은 경계에_닿는
AREA overlap | 枠に重なる 枠に重なっている 枠と重なる 枠と重なっている 範囲に重なる 範囲に重なっている 範囲と重なる overlapping_the_area overlap_the_area overlapping_the_frame 与范围重叠 與範圍重疊 범위와_겹치는
AREA inside | 枠の中 枠の中に入る 枠の中にある 枠内 枠に収まる 枠に入る 範囲の中 範囲の中に入る 範囲の中にある 範囲内 inside_the_area inside_the_frame within_the_area completely_in_the_area 范围内 範圍內 범위_안에_있는 ganz_im_bereich dans_la_zone
AREA apart | 枠に重ならない 枠と重ならない 枠の外 枠の外にある 範囲に重ならない 範囲と重ならない 範囲の外 範囲の外にある 範囲外 outside_the_area outside_the_frame 范围外 範圍外 범위_밖에_있는 außerhalb_des_bereichs hors_de_la_zone
- | 物 もの 領域 粒 部品 が は を の に も です な the ones one regions region objects object things parts blobs that which are is of in a an all everything have has their die der das den alle regionen region teile les le la l' celles ceux qui des de régions pièces 的 在 之间 之間 区域 區域 个 個 이 가 은 는 을 를 의 것 것은 것을 영역 영역은
"""
_UNITS = {"px": ("px", 1), "ピクセル": ("px", 1), "px2": ("px", 2), "px^2": ("px", 2), "画素": ("px", 0), "像素": ("px", 0), "픽셀": ("px", 0), "mm": ("mm", 1), "mm2": ("mm", 2),
          "mm^2": ("mm", 2), "cm": ("cm", 1), "cm2": ("cm", 2), "m": ("m", 1), "μm": ("um", 1), "um": ("um", 1), "μm2": ("um", 2), "um2": ("um", 2), "ミリ": ("mm", 1),
          "度": ("deg", 0), "°": ("deg", 0), "deg": ("deg", 0), "degrees": ("deg", 0), "grad": ("deg", 0), "도": ("deg", 0), "%": ("%", 0), "個": ("n", 0), "つ": ("n", 0), "个": ("n", 0), "개": ("n", 0)}
_METRES = {"um": 1e-6, "µm": 1e-6, "μm": 1e-6, "mm": 1e-3, "cm": 1e-2, "m": 1.0}
_NUM = r"[-+]?(?:\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
_NUM_COMMA = r"[-+]?(?:\d+(?:[.,]\d+)?)"                         # German, French: 0,8
_UNIT = "(?:%s)" % "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))
#: between two numbers, and what may stand before the first and behind the second
_BETWEEN = r"\s*(?:から|~|〜|–|-|到|至|에서|to|and|bis|und|et|à)\s*"
_FIRST, _LAST = r"(?:(?:between|from|zwischen|von|entre|de|在)\s+|在)", r"(?:\s*(?:までの間|の間|まで|之间|之間|까지|사이))?"


def _plain(text):
    return unicodedata.normalize("NFKC", str(text)).casefold().replace("µ", "μ")


def _lexicon():
    found = {}
    for line in _TABLE.strip().splitlines():
        kind, words = line.split(" | ")
        kind = tuple(kind.split())
        for word in words.split():
            found.setdefault(_plain(word.replace("_", " ")), kind)
    return found


_WORDS = _lexicon()
_latin = lambda c: c.isalpha() and unicodedata.name(c, "").startswith("LATIN")  # noqa: E731
_LONGEST = sorted(_WORDS, key=len, reverse=True)
_BY_FIRST: dict = {}
for _w in _LONGEST:
    _BY_FIRST.setdefault(_w[0], []).append(_w)


@dataclass
class Reading:
    """What was understood. *where*: the condition, empty when it must be asked back. *problems*: ``[(key, value)]``, reasons for the person.
    *choices*: conditions that can be meant. *guesses*: ``[(column, ">=" or "<=", border)]``, borders that came from the data and not from the person."""

    where: str = ""
    problems: list = field(default_factory=list)
    choices: list = field(default_factory=list)
    guesses: list = field(default_factory=list)

    @property
    def sure(self):
        return bool(self.where) and not self.problems


class _Ask(Exception):
    def __init__(self, key, value="", choices=()):
        super().__init__(key)
        self.key, self.value, self.choices = key, value, list(choices)


def _value(text, comma):
    if comma:
        if re.fullmatch(r"[-+]?\d{1,3}\.\d{3}", text):           # 2.000: two thousand or two?
            raise _Ask("ask number", text)
        return float(text.replace(",", "."))
    return float(text.replace(",", ""))


def _tokens(text, comma):
    """``[(kind, ...)]``; a word that is not known ends it with a question."""
    out, at, number = [], 0, _NUM_COMMA if comma else _NUM
    one = r"(%s)(?:\s*(%s)(?![a-z0-9]))?" % (number, _UNIT)
    pair = re.compile(r"(%s)?%s%s%s%s" % (_FIRST, one, _BETWEEN, one, _LAST))
    single = re.compile(one)
    while at < len(text):
        if text[at].isspace():
            at += 1
            continue
        fresh = at == 0 or not text[at - 1].isdigit()
        found = pair.match(text, at) if fresh else None
        if found and (found.group(1) or not re.fullmatch(r"\s*(?:and|und|et)\s*", text[found.end(3) if found.group(3) else found.end(2):found.start(4)])):
            a, b = _value(found.group(2), comma), _value(found.group(4), comma)
            out.append(("RANGE", a, b, found.group(3) or found.group(5), found.group(5)))
            at = found.end()
            continue
        found = single.match(text, at)
        if found and fresh:
            out.append(("NUM", _value(found.group(1), comma), found.group(2)))
            at = found.end()
            continue
        for word in _BY_FIRST.get(text[at], ()):
            end = at + len(word)
            if text.startswith(word, at) and not (_latin(word[-1]) and end < len(text) and _latin(text[end])) and not (
                    _latin(word[0]) and at and _latin(text[at - 1])):
                out.append(_WORDS[word])
                at = end
                break
        else:
            lost = re.match(r"[a-zà-ÿœ'’-]+|[^\s\d、。,;a-z]+|.", text[at:]).group()
            near = difflib.get_close_matches(lost, _LONGEST, 3, 0.6)
            raise _Ask("ask word", lost + (" (%s?)" % ", ".join(near) if near else ""))
    return [t for t in out if t != ("-",)]


_SLOT = {"F": "f", "V": "v", "S": "v", "C": "c", "I": "c", "NUM": "num", "RANGE": "range", "ABOUT": "about", "HAS": "has", "EDGE": "edge", "AREA": "edge", "ORDER": "order"}


def _clauses(tokens):
    """Clauses (dicts) and what joins them (texts), in the order of the sentence."""
    out, now, before = [], {}, 0

    def close():
        nonlocal now
        if now:
            out.append(now)
        now = {}
    for token in tokens:
        kind = token[0]
        if kind == "NOT":
            if before is not None and not now and out and isinstance(out[-1], dict) and out[-1].get("open"):
                out[-1]["not"] = out[-1].get("not", 0) + 1
            else:
                now["not"] = now.get("not", 0) + 1
            continue
        if kind in _SLOT:
            slot = _SLOT[kind]
            full = any(s in now for s in ("c", "range")) and ("num" in now or "range" in now) or "v" in now and "num" in now
            if "has" in now and "f" in now and slot in ("f", "v") and "num" not in now:      # with holes, large
                close()
            said = slot in now or slot in ("num", "range") and ("num" in now or "range" in now) or full and slot in ("f", "v") and "f" in now
            if said or "edge" in now or slot == "edge" and set(now) - {"not"}:
                if slot == "v" and set(now) <= {"v", "not"} and kind == "V" or slot != "v" or full:
                    close()
                else:
                    close()
            now[slot] = token[1:] or (True,)
            if kind == "S":
                now["super"] = True
            if kind == "I":
                now["implied"] = True
            continue
        close()
        out.append(kind)
    close()
    return out


class _Reader:
    def __init__(self, model):
        self.model, self.guesses = model, []

    def inside(self, key, value, unit):
        """A number in the unit of the table; what cannot be converted is asked."""
        if key not in self.model.keys:
            raise _Ask("ask picture", key)
        column, model = COLUMNS[key], self.model
        if unit is None:
            return value
        base, power = _UNITS[unit]
        if base == "n":
            if key == "holes":
                return value
            raise _Ask("ask unit", "%s %s" % (number_text(value), unit))
        if base == "deg":
            if column.unit == "°":
                return value
            raise _Ask("ask unit", "%s %s" % (number_text(value), unit))
        if base == "%" or not column.power or power and power != column.power:
            raise _Ask("ask unit", "%s %s" % (number_text(value), unit))
        table = {"µm": "um", "μm": "um"}.get(model.unit, model.unit)
        if base == table:
            return value
        if base == "px":
            return float("%.12g" % (value * model.factor(key)))
        if table in _METRES:
            return float("%.12g" % (value * (_METRES[base] / _METRES[table]) ** column.power))
        raise _Ask("ask unit", "%s %s" % (number_text(value), unit))

    def guess(self, key, way):
        """A border for a word without a number: the third of the regions at that end."""
        if key not in self.model.keys:
            raise _Ask("ask picture", key)
        values = self.model.value(key)
        values = values[np.isfinite(values)]
        if not len(values):
            raise _Ask("ask picture", key)
        value = float(np.quantile(values, 2 / 3 if way == "+" else 1 / 3))
        value = _number(self.model.rounded(key, value, self.model.part_of(key, value)))
        self.guesses.append((key, ">=" if way == "+" else "<=", value))
        return ("cmp", *self.guesses[-1][:2], ("num", value))

    def clause(self, c, before):
        """The condition of one clause. *before*: the column of the clause before, for "... and less than 800"."""
        nots = c.get("not", 0)
        if nots > 1:
            raise _Ask("ask two ways")
        key, way = c["f"][0] if "f" in c else None, None
        wrap = (lambda n: ("not", n)) if nots else (lambda n: n)
        if "v" in c:
            adjective, way = c["v"]
            if key is None or key == adjective:
                key = adjective
            elif adjective != "area":                            # "the length is large" is fine, "the length is round" is not
                raise _Ask("ask two ways")
        if "edge" in c:
            if set(c) - {"edge", "not", "has"}:
                raise _Ask("ask two ways")
            if c["edge"][0] is not True:
                from fullseye_view_pattern import WAYS
                if self.model.pattern is None:
                    raise _Ask("ask area")
                if nots:                                         # not completely in it: partly, or not at all?
                    raise _Ask("ask two ways")
                return WAYS[c["edge"][0]], None
            return wrap(("cmp", "border", "==", ("num", 1))), None
        if way is not None and key == "holes":                   # large holes, or many?
            raise _Ask("ask two ways")
        if way is not None and ("num" in c or "order" in c) and "c" not in c:
            if "num" not in c or nots or c["num"][0] < 1 or c["num"][0] % 1 or c["num"][1] and _UNITS[c["num"][1]][0] != "n" or "about" in c or not ("super" in c or "order" in c):
                raise _Ask("ask how many")
            if key not in self.model.keys:
                raise _Ask("ask picture", key)
            return ("top" if way == "+" else "bottom", key, int(c["num"][0])), key
        if way is not None:
            if "c" in c or "range" in c or "super" in c or "order" in c or "about" in c or "has" in c and "f" in c:
                raise _Ask("ask two ways")
            return wrap(self.guess(key, way)), key
        if key == "holes" and "num" not in c and "range" not in c and "c" not in c:
            return (("cmp", "holes", "==", ("num", 0)) if nots else ("cmp", "holes", ">=", ("num", 1))), key
        if "num" not in c and "range" not in c:
            raise _Ask("ask number for", key or "")
        if "order" in c or "has" in c and key != "holes":
            raise _Ask("ask two ways")
        if key is None:
            if "implied" in c:                                   # "larger than" speaks of the area, unless another column has just been named
                if before not in (None, "area"):
                    value = c["num"][0]
                    raise _Ask("ask column", number_text(value))
                key = "area"
            else:
                key = before
            if key is None:
                raise _Ask("ask column", number_text(c["num"][0] if "num" in c else c["range"][0]))
        if "range" in c:
            if "c" in c or "about" in c:
                raise _Ask("ask two ways")
            low, high = self.inside(key, c["range"][0], c["range"][2]), self.inside(key, c["range"][1], c["range"][3])
            if low > high:
                raise _Ask("ask nothing", "%s – %s" % (number_text(low), number_text(high)))
            return wrap(("in", key, _number(low), _number(high), False)), key
        value = _number(self.inside(key, *c["num"]))
        if "about" in c:
            if "c" in c:
                raise _Ask("ask two ways")
            if value == 0:
                raise _Ask("ask two ways")
            return wrap(("near", key, value, (10, True))), key
        if "c" not in c:
            if key != "holes":
                raise _Ask("ask compare", number_text(value))
            return wrap(("cmp", key, "==", ("num", value))), key
        return wrap(("cmp", key, c["c"][0], ("num", value))), key

    def sentence(self, parts):
        """Clauses and joining words into one condition."""
        groups, now, drop, before, joins = [], [], False, None, []

        def end(goes):
            nonlocal now
            if goes and len(now) > 1:                            # does "remove" mean the last one, or what meets all of them?
                both = [n for g, d in groups for n in ([self.negated(g[0])] if d else g)]
                raise _Ask("ask two ways", choices=[self.text(both + now[:-1] + [self.negated(now[-1])]), self.text(both + [("not", ("and", tuple(now)))])])
            if goes and not now:
                raise _Ask("ask two ways")
            if now:
                groups.append((now, goes))
            now = []
        for part in parts:
            if isinstance(part, dict):
                node, before = self.clause(part, before)
                now.append(node)
            elif part in ("DROP",):
                end(drop)
                drop = True
            elif part == "OUT":
                if drop:
                    raise _Ask("ask two ways")
                end(True)
            elif part in ("SEP", "STOP", "KEEP"):
                if drop or part != "SEP":
                    end(drop)
                    drop = False
            elif part in ("AND", "OR", "THEN"):
                joins.append(part)
        end(drop)
        nodes = [n for g, d in groups for n in ([self.negated(g[0])] if d else g)]
        if not nodes:
            raise _Ask("ask nothing said")
        if "OR" in joins:
            if len(nodes) == 2 and len(joins) == 1 and not any(d for _, d in groups) and not any(n[0] in ("top", "bottom") for n in nodes):
                return str(selectcond.Condition(("or", tuple(nodes))))
            raise _Ask("ask mixed")
        return self.text(nodes, True)

    @staticmethod
    def negated(node):
        if node[:2] == ("cmp", "pattern_overlap_share"):         # out goes what is completely in it, or also what is partly in it?
            raise _Ask("ask two ways", choices=[str(selectcond.Condition(n)) for n in (("cmp", "pattern_overlap", "==", ("num", 0)), ("not", node))])
        if node[:3] == ("cmp", "holes", ">=") and node[3] == ("num", 1):
            return ("cmp", "holes", "==", ("num", 0))
        return node[1] if node[0] == "not" else ("not", node)

    def text(self, nodes, ask=False):
        """All of these; a ranking comes last and is made among what is left."""
        ranks = [n for n in nodes if n[0] in ("top", "bottom")]
        rest = _spans([n for n in nodes if n not in ranks])
        steps = ([("and", tuple(rest)) if len(rest) > 1 else rest[0]] if rest else []) + ranks
        out = str(selectcond.Condition(("then", tuple(steps)) if len(steps) > 1 else steps[0]))
        if ask and (len(ranks) > 1 or ranks and nodes[-1] is not ranks[0]):      # first the five roundest, or first the large ones?
            raise _Ask("ask order", choices=[out, " then ".join(str(selectcond.Condition(n)) for n in nodes)])
        return out


def _spans(nodes):
    """``area >= 200`` and ``area <= 800`` are a range; one that nothing can meet is asked."""
    out = []
    for node in nodes:
        for i, old in enumerate(out):
            if node[0] == old[0] == "cmp" and node[1] == old[1] and {node[2][0], old[2][0]} == {"<", ">"}:
                low, high = (old, node) if old[2][0] == ">" else (node, old)
                if low[3][1] > high[3][1]:
                    raise _Ask("ask nothing", "%s, %s" % (_said(low), _said(high)))
                if (low[2], high[2]) == (">=", "<="):
                    out[i] = ("in", node[1], low[3][1], high[3][1], False)
                    break
        else:
            out.append(node)
    return out


def _said(node):
    return str(selectcond.Condition(node))


def read(model, text, language=None):
    """Read plain words for the table of *model*. Nothing in the model is changed."""
    from fullseye_view_features_words import language as of_the_window
    reader, plain = _Reader(model), _plain(text).strip().rstrip(".!?")
    try:
        parts = _clauses(_tokens(plain, (language or of_the_window()) in ("de", "fr")))
        where = reader.sentence(parts)
        for key, _, value in reader.guesses:
            if not math.isfinite(value):
                raise _Ask("ask picture", key)
        return Reading(where, guesses=reader.guesses)
    except _Ask as ask:
        return Reading("", [(ask.key, ask.value)], list(dict.fromkeys(ask.choices)), reader.guesses)


def reason(problem):
    """A problem as a sentence in the language of the window."""
    from fullseye_view_features_words import word
    key, value = problem
    text = word(key)
    return text.replace("{}", str(value)) if "{}" in text else text


def condition_of(model, text):
    """For commands and programs: the condition that *text* says, or ``ValueError`` with what has to be decided. A guessed border is never used
    there without being named: the caller gives the condition from the message."""
    found = read(model, text)
    if not found.sure:
        raise ValueError("%s%s" % ("; ".join(map(reason, found.problems)), "; possible: " + " | ".join(found.choices) if found.choices else ""))
    if found.guesses:
        raise ValueError("read as %s, but nobody gave the border for %s: it is the third of the regions at that end. Use this condition, or put your own number"
                         % (found.where, ", ".join(dict.fromkeys(k for k, _, _ in found.guesses))))
    return found.where


def looks_spoken(text):
    """Is this meant as words? A comparison sign or a bracket makes it a condition that has a mistake."""
    return isinstance(text, str) and not re.search(r"[<>=!()\[\]*/`]|≤|≥|≠", _plain(text)) and bool(re.search(r"\w", text))
