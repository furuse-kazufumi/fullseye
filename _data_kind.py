"""Compatibility for data-kind names at public boundaries / データ種の公開名の互換層。"""

import argparse
import dataclasses
import re
import sys
import warnings
from functools import wraps
from inspect import Parameter, signature
from threading import Lock


MISSING = object()
_seen = set()
_lock = Lock()


class AliasConflict(ValueError):
    """Two spellings supplied different values / 新旧の名前に異なる値が指定された。"""

    def __init__(self, old, new):
        self.old, self.new = old, new
        super().__init__(f"conflicting values for {old!r} and {new!r}")


def resolve_alias(old, new, legacy=MISSING, preferred=MISSING):
    """Select the supplied value / 省略と明示値を区別し、新旧が一致することを確かめる。"""
    if legacy is MISSING:
        return preferred
    if preferred is MISSING:
        return legacy
    if legacy is not preferred and legacy != preferred:
        raise AliasConflict(old, new)
    return preferred


def deprecation_notice(surface, old, new):
    """Return a notice once per spelling and interface / 入口ごとに各旧名を一度だけ知らせる。"""
    key = (surface, old)
    with _lock:
        if key in _seen:
            return None
        _seen.add(key)
    return {"code": "deprecated_data_kind_name", "old": old, "new": new,
            "message": f"{old!r} is deprecated. Use {new!r}."}


def warn_legacy(old, new):
    """Warn the caller of a Python alias / Python の旧名を使った呼び出し元に知らせる。"""
    notice = deprecation_notice("python", old, new)
    if notice is not None:
        warnings.warn(notice["message"], DeprecationWarning, stacklevel=3)


def add_kind_flag(parser, old, new, *, help_text, value_type=str, legacy_type=None, old_prefixes=()):
    """Register separate CLI slots / 新旧の CLI 旗を別々の引数として登録する。"""
    parser.add_argument(new, type=value_type, default=MISSING, help=help_text)
    parser.add_argument(old, *old_prefixes, type=legacy_type or value_type, default=MISSING, help=argparse.SUPPRESS)


def resolve_kind_flag(parser, args, old, new, *, default=None):
    """Reconcile CLI spellings and notify on stderr / CLI の新旧を照合し、通知は標準エラーへ出す。"""
    old_dest = old[2:].replace("-", "_")
    new_dest = new[2:].replace("-", "_")
    legacy = vars(args).pop(old_dest)
    if legacy is not MISSING:
        notice = deprecation_notice("cli", old, new)
        if notice is not None:
            print(notice["message"], file=sys.stderr)
    try:
        value = resolve_alias(old, new, legacy, getattr(args, new_dest))
    except AliasConflict as exc:
        parser.error(str(exc))
    setattr(args, new_dest, default if value is MISSING else value)


def deprecated_name(fn, old, new=None):
    """Keep a callable under an old name / 呼び出し可能な旧名を残す。"""
    @wraps(fn)
    def call(*args, **kwargs):
        warn_legacy(old, new or fn.__name__)
        return fn(*args, **kwargs)

    call.__name__ = old
    call.__qualname__ = fn.__qualname__.rsplit(fn.__name__, 1)[0] + old
    return call


def kind_keywords(**aliases):
    """Accept legacy keywords at the same argument slots / 旧キーワードを同じ引数位置に対応させる。"""
    return _keyword_aliases(aliases)


def _keyword_aliases(aliases, *, legacy_signature=False):
    def decorate(fn):
        sig = signature(fn)
        positional = [p.name for p in sig.parameters.values()
                      if p.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)]
        fields = [(old, new, old if legacy_signature else new) for old, new in aliases.items()]
        slots = [(old, new, target, positional.index(target) if target in positional else None)
                 for old, new, target in fields]

        @wraps(fn)
        def call(*args, **kwargs):
            # replace() reconstructs the instance with its stored field names.
            # replace() は保存フィールドの名前でインスタンスを再構築する。
            replacing = legacy_signature and sys._getframe(1).f_code is _DATACLASS_REPLACE
            for old, new, target, slot in slots:
                has_position = slot is not None and slot < len(args)
                if old in kwargs and not replacing:
                    warn_legacy(old, new)
                legacy = kwargs.pop(old, MISSING)
                preferred = kwargs.pop(new, MISSING)
                value = resolve_alias(old, new, legacy, preferred)
                if has_position:
                    resolve_alias(old, new, args[slot], value)
                elif value is not MISSING:
                    kwargs[target] = value
            return fn(*args, **kwargs)

        if legacy_signature:
            call.__signature__ = sig.replace(parameters=[
                p.replace(name=aliases[p.name]) if p.name in aliases else p
                for p in sig.parameters.values()
            ])
        return call
    return decorate


_DATACLASS_REPLACE = getattr(dataclasses, "_replace", dataclasses.replace).__code__


def kind_fields(**aliases):
    """Keep dataclass storage and add data-kind properties / 保存するフィールドを保ち、別名を足す。"""
    def decorate(cls):
        cls.__init__ = _keyword_aliases(aliases, legacy_signature=True)(cls.__init__)
        for old, new in aliases.items():
            # Keep the real fields available for dataclass utilities and inherited defaults.
            # dataclass の標準操作とサブクラスの既定値のため、元のフィールドはそのまま使う。
            setattr(cls, new, _field_alias(old))
        return cls
    return decorate


def _field_alias(old):
    return property(lambda obj: getattr(obj, old),
                    lambda obj, value: setattr(obj, old, value),
                    lambda obj: delattr(obj, old))


PORT_NAMES = {"in_sort": "in_kind", "in_sorts": "in_kinds", "out_sort": "out_kind"}


_PROSE_KIND = re.compile(
    r"(<code\b[^>]*>[a-z][\w-]*</code>|`{1,2}[a-z][\w-]*`{1,2}|"
    r"\b(?:input/output|in/out|input|output|declared|two|both|own|ledger|"
    r"image|region|points|rgbimage|qimage|cimage|table|feature|mesh|sprite))"
    r"(\s+)sort(s?)\b"
)
_PROSE_KIND_LABEL = re.compile(r"(\(|\bthe |\bof )sort(?=\s+(?:<code\b|`))")


def data_kind_prose(text):
    """Update terminology in operator notes and help / 演算子ノートとヘルプの用語を更新する。"""
    text = _PROSE_KIND.sub(r"\1\2data kind\3", text)
    text = _PROSE_KIND_LABEL.sub(r"\1data kind", text)
    return text.replace("data sort", "data kind").replace("the sort for which", "the data kind for which")


def with_kind_keys(row, aliases=PORT_NAMES):
    """Copy a metadata row with additive aliases / メタデータの行に新しい鍵を足す。"""
    return {**row, **{new: row[old] for old, new in aliases.items() if old in row}}
