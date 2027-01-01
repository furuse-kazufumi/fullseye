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
    keep: str | None
    same_answer: bool
    arguments: str
    since: str
    status: str
    source: str | None = None
    future: bool = False
    rewrite: bool = True
    reason: str = ""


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

    @property
    def rewriteable(self):
        return self.same_answer and all(row.rewrite for row in self.steps)

    @property
    def future(self):
        return self.steps[0].future


def _identifier(name):
    return isinstance(name, str) and re.fullmatch(r"[a-z][a-z_0-9]*", name) and not keyword.iskeyword(name)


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
        if (not isinstance(item, dict) or not {"old", "keep", "same_answer", "arguments", "since", "status"} <= item.keys()
                or item.keys() - Upgrade.__dataclass_fields__.keys()):
            raise ValueError("Invalid operator-name upgrade fields")
        row = Upgrade(**item)
        if (not _identifier(row.old) or not (_identifier(row.keep) or (row.keep is None and row.future))
                or row.old in rows or type(row.same_answer) is not bool
                or type(row.future) is not bool or type(row.rewrite) is not bool
                or (row.source is not None and (row.source != row.old or row.keep is None
                                                or row.arguments != "identity"))
                or (row.keep is None and row.same_answer)
                or not isinstance(row.reason, str)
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
def shipped():
    """同梱の移行表。 / Shipped proposals and approved routes."""
    return load(Path(__file__).with_name("data") / "OP_NAME_UPGRADES.json")


def routes():
    """同梱の承認済み経路。 / Shipped approved routes."""
    return shipped()[1]


@lru_cache(maxsize=1)
def _new_spellings():
    # 新しい名前は実装を借りるだけで、既存の組を統合しない。
    # A new spelling can use a registered implementation independently of any merge.
    return {row.keep: row.source for row in shipped()[0] if row.source}


@dataclass(frozen=True)
class _Environment:
    """部品の有無が決まった環境での、名前の表。 / The names of one state of the registry."""

    key: tuple
    kept: dict            # 旧名 → 残す名 / legacy spelling -> kept name
    aliases: dict         # 残す名 → 旧名 / kept name -> legacy spellings
    new_names: dict       # 登録名 → 新しい公開名 / registered name -> new public name
    special: frozenset    # 一覧と検索で手を加える名前 / names that listings and searches rewrite
    plain: frozenset      # 登録名のまま実行する名前 / names that run without any resolution
    public: tuple         # op_names() の答え / the answer of op_names()


_ENVIRONMENT = None


def environment():
    """名前の表を 1 回だけ作り、登録・部品・移行表が変わったら作り直す。

    Build the tables once. A new registration, another registry or another migration table rebuilds them.
    """
    import ops

    current, registry, by_name = _ENVIRONMENT, ops.REGISTRY, ops._BY_NAME
    if current is not None:
        key = current.key
        if (key[0] is registry and key[1] == len(registry) and key[2] is by_name and key[3] == len(by_name)
                and key[4] is routes):
            return current
    return _build_environment(registry, by_name)


def _build_environment(registry, by_name):
    global _ENVIRONMENT
    key = registry, len(registry), by_name, len(by_name), routes
    table, kept, aliases = routes(), {}, {}
    for old, route in table.items():
        if route.same_answer and not route.future and not unavailable(old):
            aliases.setdefault(route.keep, []).append(old)
            if not unavailable(route.keep):
                kept[old] = route.keep
    new_names = {source: name for name, source in _new_spellings().items()}
    registered = [op.name for op in registry]
    plain = frozenset(name for name in registered if name == normalize(name) and name in by_name and (
        name not in table or (table[name].same_answer and not table[name].future)))
    # 1.x の一覧は旧名を全部残し、新しい名前を足す(まとめるのは検索とヘルプ)。 / Listings keep every old name in 1.x.
    public = registered + [new_names[name] for name in registered if name in new_names]
    _ENVIRONMENT = _Environment(key, kept, aliases, new_names, frozenset((*kept, *aliases, *new_names, "cv_cc_count")),
                                plain, tuple(sorted(public)))
    return _ENVIRONMENT


def source_name(name):
    """新しい公開名の登録元。 / Registered implementation behind a new public name."""
    return _new_spellings().get(name, name)


def normalize(name):
    """表記を正規化する。 / Normalize an operator spelling."""
    return name.strip().lower().replace("-", "_") if isinstance(name, str) else name


def _registered(name):
    import api
    import ops

    return name in ops._BY_NAME or name in api._nary_by_name()


def unavailable(name):
    """この環境に部品が無くて登録されていない演算子か。 / Whether a shipped operator lacks its backend here.

    そのような旧名は残す名の実装で答えず、旧名のまま断る。
    Such a legacy name keeps its own refusal: another implementation may give a different answer.
    """
    source = source_name(name)
    if _registered(source):
        return False
    import api

    return api._shipped_index().get(source, {}).get("tier", "ledger") != "ledger"


def resolve(name, lookup, *, equivalent=False, exact_checked=False):
    """利用可能な実装と引数順を返す。 / Find an available implementation and its knob order.

    既存名が優先。機能表では同等な旧名も探す。 / Preserve exact entries, with optional
    reverse lookup for capability tables.
    """
    if not isinstance(name, str):
        return None, False
    if not exact_checked and (result := lookup(name)) is not None:
        return result, False
    normalized = normalize(name)
    if normalized != name and (result := lookup(normalized)) is not None:
        return result, False
    source = source_name(normalized)
    if source != normalized and (result := lookup(source)) is not None:
        return result, False
    route = routes().get(normalized)
    if route and route.same_answer and unavailable(normalized):
        return None, False
    if route and route.same_answer:
        result = lookup(source_name(route.keep))
        if result is not None:
            return result, route.swap
    if equivalent:
        keep = route.keep if route and route.same_answer else normalized
        if keep != normalized and (result := lookup(keep)) is not None:
            return result, route.swap
        for old, other in routes().items():
            if other.same_answer and other.keep == keep and (result := lookup(old)) is not None:
                return result, other.swap != bool(route and route.swap)
    return None, False


def has_upgrade(name):
    """保存時に残す移行名。 / Identify migration spellings to preserve in saved programs."""
    key = normalize(name)
    return isinstance(key, str) and (key in routes() or source_name(key) != key)


def canonical(name):
    """検索用の残す名。旧名か残す名の部品が無い環境では、渡した名前。 / Preferred name for discovery.

    When either spelling lacks its backend here, the given name is returned unchanged.
    """
    return environment().kept.get(normalize(name), name) if isinstance(name, str) else name


def visible(name):
    """同じ答えの旧名を一覧から除く。 / Suppress equivalent legacy names in listings."""
    return canonical(name) == name


def discovery_rows(rows, key="name", *, query="", every=False):
    """登録名を変更せず公開一覧を作る。*every* は旧名の行も残す。 / Project public names; *every* keeps the rows of old names."""
    names = environment()
    new_names, hidden, special = names.new_names, names.kept, names.special
    for row in rows:
        name = row[key]
        if name not in special:
            yield row
            continue
        # connection の検索結果を維持する。 / Preserve discovery for the HALCON query connection.
        if name == "cv_cc_count" and normalize(query) == "connection":
            continue
        if row.get("dim", row.get("d", "2d")) != "2d" or row.get("tier", "registry") in ("ledger", "z_algo"):
            yield row
            continue
        if every or name not in hidden:
            yield row
        if name in new_names:
            yield {**row, key: new_names[name]}


def aliases_for(name):
    """現在の互換名。 / Current compatibility spellings."""
    return environment().aliases.get(name, ())


def names_for(name):
    """検索語に旧名を含める。 / Include legacy spellings in the searchable names."""
    aliases = aliases_for(name)
    return " ".join((name, *aliases)) if aliases else name


def alias_text(name, *, query=""):
    """検索結果に表示する別名。 / Alias label for search results."""
    aliases = aliases_for(name)
    if not aliases:
        return ""
    label = "also known as " + ", ".join(aliases)
    old = normalize(query)
    if old in aliases:
        label += f" ({old} → {name}, same answer: yes)"
    return label


@lru_cache(maxsize=1)
def _history():
    path = Path(__file__).with_name("data") / "OP_NAME_UPGRADE_HISTORY.json"
    return json.loads(path.read_text(encoding="utf-8"))


def history_for(name):
    """指定名の判断履歴を返す。 / Return the decision history for a spelling."""
    key = normalize(name)
    return [row for row in _history() if key in (row["old"], row["keep"])]


_WARNED = set()
_LOCK = Lock()


def notice(name):
    """旧名の初回利用を知らせる。 / Notify on the first use of each old name."""
    name = normalize(name)
    route = routes().get(name) if isinstance(name, str) else None
    if route is None or (route.same_answer and not route.future):
        return
    with _LOCK:
        if name in _WARNED:
            return
        _WARNED.add(name)
    if route.future:
        recovery = (f"Use {route.keep!r} to keep today's result." if route.rewriteable else
                    "There is no verified name that keeps today's result.")
        text = f"Fullseye operator {name!r} will follow its name in 2.0.0. {recovery}"
    else:
        text = f"Fullseye operator {name!r}: changing to {route.keep!r} changes results."
    warnings.warn(text, FutureWarning, stacklevel=3)


def install_facade(namespace):
    """旧実装を保ち、足りない互換入口は表から作る。 / Preserve old implementations and synthesize missing aliases."""
    for old, route in routes().items():
        original = namespace.get(old)
        target = namespace.get(route.keep) or namespace.get(source_name(route.keep))
        if not callable(target) and not (original and route.future and route.keep is None):
            # 画像演算子は元から fs.op 側。 / Image operators already live under fs.op.
            continue
        if not callable(target):
            if route.future and route.keep is None:
                target = original
            else:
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
    return [(old, route) for old, route in routes().items()
            if name in (old, route.keep) or source_name(route.keep) == name]


_NOTES = {
    "ja": ("{old} → {keep}（{since} 以降）", "引数 a と b を交換します。", "結果が変わります。手動で確認してください。"),
    "en": ("{old} → {keep} (since {since})", "Swap arguments a and b.", "Results differ. Review manually."),
    "zh": ("{old} → {keep}（自 {since} 起）", "交换参数 a 和 b。", "结果不同，请手动检查。"),
    "tw": ("{old} → {keep}（自 {since} 起）", "交換參數 a 和 b。", "結果不同，請手動檢查。"),
    "ko": ("{old} → {keep} ({since}부터)", "인수 a와 b를 바꾸세요.", "결과가 다릅니다. 직접 확인하세요."),
    "de": ("{old} → {keep} (seit {since})", "Argumente a und b vertauschen.", "Die Ergebnisse unterscheiden sich. Manuell prüfen."),
    "hi": ("{old} → {keep} ({since} से)", "आर्ग्युमेंट a और b की जगह बदलें।", "नतीजे अलग हैं। स्वयं जाँचें।"),
}

_MERGED_HERE = {
    "en": "Merged here: {old} (since {since}).",
    "ja": "ここに統合: {old}（{since} 以降）。",
    "zh": "已合并到此处：{old}（自 {since} 起）。",
    "tw": "已合併至此處：{old}（自 {since} 起）。",
    "ko": "여기에 병합됨: {old} ({since}부터).",
    "de": "Hier zusammengeführt: {old} (seit {since}).",
    "hi": "यहाँ विलय हुआ: {old} ({since} से)।",
}


def notes(name, lang="en", *, mark="`"):
    """指定言語で移行案内を作る。 / Render migration notes in the requested help language."""
    heading, swap, review = _NOTES.get(lang, _NOTES["en"])
    alias, future, recovery, missing = _POLICY.get(lang, _POLICY["en"])
    result = []
    for old, route in note_rows(name):
        before, keep = f"{mark}{old}{mark}", f"{mark}{route.keep}{mark}"
        if route.future:
            result.append(future.format(old=before) + " " + (recovery.format(keep=keep) if route.rewriteable else missing))
        elif route.same_answer:
            text = (_MERGED_HERE.get(lang, _MERGED_HERE["en"]).format(old=before, since=route.steps[0].since)
                    if name == route.keep
                    else alias.format(old=before, keep=keep))
            result.append(text + (f" {swap}" if route.swap else ""))
        else:
            result.append(heading.format(old=before, keep=keep, since=route.steps[0].since) + f" {review}")
    return result


_POLICY = {
    "en": ("{keep}, also known as {old}.", "{old} will follow its name in 2.0.0.",
           "Use {keep} to keep today's result.", "There is no verified name that keeps today's result."),
    "ja": ("{keep} の互換別名は {old}。", "2.0.0 では {old} の処理が名前どおりになります。",
           "現在の結果を得るには {keep} を使ってください。", "現在の結果を保つ確認済みの別名はありません。"),
    "zh": ("{keep} 的兼容别名是 {old}。", "{old} 在 2.0.0 中将按其名称执行。",
           "使用 {keep} 保留当前结果。", "没有已验证的名称可保留当前结果。"),
    "tw": ("{keep} 的相容別名是 {old}。", "{old} 在 2.0.0 中將按其名稱執行。",
           "使用 {keep} 保留目前結果。", "沒有已驗證的名稱可保留目前結果。"),
    "ko": ("{keep}의 호환 별칭은 {old}입니다.", "{old}은 2.0.0에서 이름에 맞게 동작합니다.",
           "현재 결과를 유지하려면 {keep}을 사용하세요.", "현재 결과를 유지하는 검증된 이름이 없습니다."),
    "de": ("{keep}, auch bekannt als {old}.", "{old} folgt ab 2.0.0 seinem Namen.",
           "Für das bisherige Ergebnis verwenden Sie {keep}.", "Für das bisherige Ergebnis gibt es keinen bestätigten Namen."),
    "hi": ("{keep} का संगत उपनाम {old} है।", "{old} का व्यवहार 2.0.0 में उसके नाम के अनुरूप होगा।",
           "मौजूदा नतीजा बनाए रखने के लिए {keep} का उपयोग करें।", "मौजूदा नतीजा बनाए रखने वाला कोई सत्यापित नाम नहीं है।"),
}
