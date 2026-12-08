# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""信頼できない JSON を深さ制限つきで読む共通層。

Shared depth-limited loader for untrusted JSON, independent of Python's recursion limit.
"""
from __future__ import annotations

import itertools
import json
import re
from typing import Any

__all__ = ["MAX_JSON_DEPTH", "reject_duplicate_keys", "escape_json_surrogates"]

#: 配列と辞書を合わせた JSON の入れ子の上限。MCP・定義ファイル・パラメータ束で共有する。
#: Maximum combined array/object nesting, shared by MCP, definitions, and parameter bundles.
MAX_JSON_DEPTH = 64
MAX_JSON_BYTES = 2 * 1024 * 1024


class SurrogatePairError(UnicodeError):
    """隣接サロゲートを JSON が読み戻し時に 1 文字へまとめることを拒む。

    Reject adjacent surrogate code points that JSON would merge on read-back.
    """


def escape_json_surrogates(text: str) -> str:
    """JSON の孤立 UTF-16 サロゲートだけをエスケープする。

    Escape isolated UTF-16 surrogate code points in JSON text.

    JSON permits ``\\uXXXX`` escapes for these code points, while UTF-8 cannot
    encode them directly.  Adjacent high/low surrogates are rejected because
    JSON readers may merge them into one Unicode character. Other characters
    remain unchanged so normal JSON output keeps its existing UTF-8 representation.
    """
    out: list[str] = []
    for index, char in enumerate(text):
        codepoint = ord(char)
        if 0xD800 <= codepoint <= 0xDBFF and index + 1 < len(text):
            following = ord(text[index + 1])
            if 0xDC00 <= following <= 0xDFFF:
                raise SurrogatePairError(
                    "JSON cannot preserve adjacent surrogate code points as two characters"
                )
        out.append("\\u%04x" % codepoint if 0xD800 <= codepoint <= 0xDFFF else char)
    return "".join(out)


def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate JSON object keys at an untrusted JSON boundary."""
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate key %r in JSON object" % key)
        out[key] = value
    return out

_JSON_STRING = re.compile(rb'"(?:[^"\\]|\\[\s\S])*"')
_NOT_BRACKET = re.compile(rb"[^\[\]{}]+")
_DEPTH_STEP = [0] * 256
_DEPTH_STEP[ord("[")] = _DEPTH_STEP[ord("{")] = 1
_DEPTH_STEP[ord("]")] = _DEPTH_STEP[ord("}")] = -1


def _json_depth(body: str | bytes) -> int:
    """文字列内の括弧を除く最大の入れ子を返す。Return maximum JSON nesting."""
    raw = body.encode("utf-8", "surrogatepass") if isinstance(body, str) else body
    brackets = _NOT_BRACKET.sub(b"", _JSON_STRING.sub(b"", raw))
    return max(itertools.accumulate(map(_DEPTH_STEP.__getitem__, brackets)), default=0)


def _check_json_depth(body: str | bytes, *, max_depth: int = MAX_JSON_DEPTH, label: str = "JSON") -> None:
    """上限超過を解析前に断る。Reject input above *max_depth* before parsing."""
    raw = body.encode("utf-8", "surrogatepass") if isinstance(body, str) else body
    # 開き括弧の総数が上限以下なら最大深さも上限以下。Skip the scan for shallow input.
    if raw.count(b"[") + raw.count(b"{") > max_depth and _json_depth(raw) > max_depth:
        raise ValueError("%s nesting is deeper than the limit of %d levels" % (label, max_depth))


def _loads_limited(body: str | bytes, *, max_depth: int = MAX_JSON_DEPTH, label: str = "JSON", **kwargs: Any):
    """深さを先に検査する。Validate depth before parsing and hide raw ``RecursionError``."""
    raw = body.encode("utf-8") if isinstance(body, str) else body
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError("%s is %d bytes; limit is %d bytes" % (label, len(raw), MAX_JSON_BYTES))
    _check_json_depth(body, max_depth=max_depth, label=label)
    kwargs.setdefault("parse_constant", lambda value: (_ for _ in ()).throw(
        ValueError("JSON constant %s is not allowed" % value)))
    kwargs.setdefault("object_pairs_hook", reject_duplicate_keys)
    try:
        return json.loads(body, **kwargs)
    except RecursionError as exc:
        raise ValueError("%s nesting is too deep" % label) from exc
