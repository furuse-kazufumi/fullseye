# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""演算子名の移行表と共通の解決規則。 / Operator-name migration table and shared resolution rules."""
from __future__ import annotations

import inspect
import json
import keyword
import re
import warnings
from dataclasses import dataclass
from functools import lru_cache, wraps
from pathlib import Path
from threading import Lock
from types import MappingProxyType


@dataclass(frozen=True)
class Upgrade:
    """旧名から残す名への一段。 / One step from an old name to its successor."""

    old: str
    keep: str
    same_answer: bool
    arguments: str
    since: str
    status: str


@dataclass(frozen=True)
class Route:
    """承認済みの経路と合成したつまみ変換。 / Approved path and its composed knob conversion."""

    steps: tuple[Upgrade, ...]

    @property
    def keep(self):
        return self.steps[-1].keep

    @property
    def same_answer(self):
        return all(row.same_answer for row in self.steps)

    @property
    def swap(self):
        return sum(row.arguments == "swap_ab" for row in self.steps) % 2 == 1


def load(path):
    """提案を検証し、承認済み経路を構築する。 / Validate proposals and build approved routes."""
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate operator-name upgrade field")
        return dict(pairs)

    raw = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(raw, list):
        raise ValueError("Expected a list of operator-name upgrades")
    rows = {}
    for item in raw:
        if not isinstance(item, dict) or item.keys() != Upgrade.__dataclass_fields__.keys():
            raise ValueError("Invalid operator-name upgrade fields")
        row = Upgrade(**item)
        if (not all(isinstance(name, str) and re.fullmatch(r"[a-z][a-z_0-9]*", name)
                    and not keyword.iskeyword(name) for name in (row.old, row.keep))
                or row.old in rows or type(row.same_answer) is not bool
                or row.arguments not in ("identity", "swap_ab")
                or row.status not in ("proposed", "approved")
                or not isinstance(row.since, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", row.since)):
            raise ValueError(f"Invalid operator-name upgrade row: {row!r}")
        rows[row.old] = row

    routes = {}
    for old in rows:
        steps = {}
        name = old
        while name in rows:
            if name in steps:
                raise ValueError(f"Cycle in operator-name upgrades starting at {old}")
            steps[name] = rows[name]
            name = rows[name].keep
        if rows[old].status == "approved":
            if any(row.status != "approved" for row in steps.values()):
                raise ValueError(f"Approved upgrade {old} points through a proposal")
            routes[old] = Route(tuple(steps.values()))
    return tuple(rows.values()), MappingProxyType(routes)


@lru_cache(maxsize=1)
def routes():
    """同梱の承認済み経路。 / Shipped approved routes."""
    return load(Path(__file__).with_name("data") / "OP_NAME_UPGRADES.json")[1]


def canonical(name):
    """検索用の残す名。 / Preferred name for discovery."""
    route = routes().get(name) if isinstance(name, str) else None
    return route.keep if route else name


def visible(name):
    """同じ答えの旧名を一覧から除く。 / Suppress equivalent legacy names in listings."""
    route = routes().get(name)
    return route is None or not route.same_answer


def names_for(name):
    """検索語に旧名を含める。 / Include legacy spellings in the searchable names."""
    return " ".join((name, *(old for old, route in routes().items() if route.keep == name)))


_WARNED = set()
_LOCK = Lock()


def notice(name):
    """旧名の初回利用を知らせる。 / Notify on the first use of each old name."""
    route = routes().get(name) if isinstance(name, str) else None
    if route is None:
        return
    with _LOCK:
        if name in _WARNED:
            return
        _WARNED.add(name)
    text = ("Update the argument order." if route.swap else "Update the operator name.") if route.same_answer else (
        "The replacement changes results. Review the call manually.")
    warnings.warn(f"Fullseye operator {name!r} has a preferred name {route.keep!r} "
                  f"since {route.steps[0].since}. {text}", FutureWarning, stacklevel=3)


def install_facade(namespace):
    """旧実装を保ち、足りない互換入口は表から作る。 / Preserve old implementations and synthesize missing aliases."""
    for old, route in routes().items():
        original = namespace.get(old)
        target = namespace.get(route.keep)
        if not callable(target):
            raise ValueError(f"Operator-name upgrade {old!r} has no Fullseye callable {route.keep!r}")
        if original is not None and (old not in namespace["__all__"] or not callable(original)):
            raise ValueError(f"Operator-name upgrade {old!r} collides with a non-operator attribute")
        if original is None and not route.same_answer:
            raise ValueError(f"Operator-name upgrade {old!r} changes results and needs its legacy callable")
        if route.swap and route.same_answer:
            for fn in (target, original or target):
                params = tuple(inspect.signature(fn).parameters.values())
                if (len(params) != 3 or tuple(p.name for p in params[1:]) != ("a", "b")
                        or any(p.kind != p.POSITIONAL_OR_KEYWORD for p in params)
                        or any(p.default != 0.5 for p in params[1:])):
                    raise ValueError(f"Operator-name upgrade {old!r} needs a callable shaped (input, a=0.5, b=0.5)")
        namespace[old] = _compat(old, original or target, route.swap and original is None)


def _compat(old, fn, swap):
    @wraps(fn)
    def call(*args, **kwargs):
        notice(old)
        if not swap:
            return fn(*args, **kwargs)
        bound = inspect.signature(fn).bind(*args, **kwargs)
        bound.apply_defaults()
        bound.arguments["a"], bound.arguments["b"] = bound.arguments["b"], bound.arguments["a"]
        return fn(*bound.args, **bound.kwargs)
    call.__name__ = old
    call.__qualname__ = old
    migration = notes(old, "ja", mark="") + notes(old, "en", mark="")
    call.__doc__ = "\n\n".join(filter(None, (fn.__doc__, *migration)))
    return call


def note_rows(name):
    """ヘルプに載せる移行経路。 / Migration paths to show in operator help."""
    return [(old, route) for old, route in routes().items() if name in (old, route.keep)]


_NOTES = {
    "ja": ("{old} → {keep}（{since} 以降）", "引数 a と b を交換します。", "結果が変わります。手動で確認してください。"),
    "en": ("{old} → {keep} (since {since})", "Swap arguments a and b.", "Results differ. Review manually."),
    "zh": ("{old} → {keep}（自 {since} 起）", "交换参数 a 和 b。", "结果不同，请手动检查。"),
    "tw": ("{old} → {keep}（自 {since} 起）", "交換參數 a 和 b。", "結果不同，請手動檢查。"),
    "ko": ("{old} → {keep} ({since}부터)", "인수 a와 b를 바꾸세요.", "결과가 다릅니다. 직접 확인하세요."),
    "de": ("{old} → {keep} (seit {since})", "Argumente a und b vertauschen.", "Die Ergebnisse unterscheiden sich. Manuell prüfen."),
    "hi": ("{old} → {keep} ({since} से)", "आर्ग्युमेंट a और b की जगह बदलें।", "नतीजे अलग हैं। स्वयं जाँचें।"),
}


def notes(name, lang="en", *, mark="`"):
    """指定言語で移行案内を作る。 / Render migration notes in the requested help language."""
    heading, swap, review = _NOTES.get(lang, _NOTES["en"])
    return [heading.format(old=f"{mark}{old}{mark}", keep=f"{mark}{route.keep}{mark}", since=route.steps[0].since)
            + (f" {review}" if not route.same_answer else f" {swap}" if route.swap else "")
            for old, route in note_rows(name)]
