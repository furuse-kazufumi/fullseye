"""Pasteable shell command rendering helpers / 貼り付け可能な shell 表示を作る補助。"""
from __future__ import annotations

import re
from collections.abc import Sequence


_POWERSHELL_SAFE = re.compile(r"[A-Za-z0-9_./:\\+-]+\Z")


def quote_powershell_arg(value: str) -> str:
    """Quote one literal PowerShell argument; PowerShell の引数を一つ安全に引用する。"""
    value = str(value)
    if value and _POWERSHELL_SAFE.fullmatch(value):
        return value
    return "'" + value.replace("'", "''") + "'"


def render_powershell_command(argv: Sequence[str]) -> str:
    """Render one argv as a pasteable command; argv 一組を貼り付け可能な一文にする。"""
    parts = [quote_powershell_arg(part) for part in argv]
    if not parts:
        return ""
    prefix = "& " if parts[0].startswith("'") else ""
    return prefix + " ".join(parts)
