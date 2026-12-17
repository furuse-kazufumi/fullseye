"""変更予定と適用済みの台帳。Upcoming and applied convention change ledgers."""

from dataclasses import dataclass
from pathlib import Path
import sys
from threading import RLock
from typing import Iterable
import warnings

from json_strict import read_untrusted

from .decl import check_op_id

RULES = frozenset(f"R-{name}" for name in ("T1", "T2", *"ABCDEFGHIJKLMNOP"))
INTEGER_INPUT = frozenset(("reject", "same_int", "fimage"))
_ROOT = Path(__file__).parent
_warn_lock = RLock()
_warned_rules: set[tuple[str, str]] = set()


@dataclass(frozen=True)
class Change:
    """警告の行と整数入力の行き先。One warning row and its integer-input outcome."""

    op_id: str
    rule: str
    condition: str
    keep: str | None
    behavior_2_0: str
    integer_input: str | None

    def __post_init__(self):
        change_key(self.op_id, self.rule)
        for key in ("condition", "behavior_2_0"):
            if not isinstance(getattr(self, key), str) or not getattr(self, key).strip():
                raise ValueError(f"{self.op_id}: {key} must be nonempty text")
        if self.keep is not None and (not isinstance(self.keep, str) or not self.keep.strip()):
            raise ValueError(f"{self.op_id}: keep must be nonempty text or null")
        if self.integer_input is not None and (
            not isinstance(self.integer_input, str) or self.integer_input not in INTEGER_INPUT
        ):
            raise ValueError(f"{self.op_id}: unknown integer input outcome")


def change_key(op_id: str, rule: str) -> tuple[str, str]:
    """演算子と規則の鍵を検査する。Validate the operator/rule key."""
    check_op_id(op_id)
    if not isinstance(rule, str) or rule not in RULES:
        raise ValueError(f"{op_id}: unknown convention rule {rule!r}")
    return op_id, rule


def _read_rows(directory: Path, keys: set[str]):
    if not directory.is_dir():
        raise FileNotFoundError(directory)
    seen = set()
    for path in sorted(directory.glob("*.json")):
        rows = read_untrusted(path)
        if not isinstance(rows, list):
            raise ValueError(f"{path}: expected an array of rows")
        for row in rows:
            if not isinstance(row, dict) or row.keys() != keys:
                raise ValueError(f"{path}: unknown or missing change keys")
            key = change_key(row["op_id"], row["rule"])
            if key in seen:
                raise ValueError(f"{path}: duplicate change {key!r}")
            seen.add(key)
            yield key, row


def load_changes(directory: Path | None = None) -> tuple[Change, ...]:
    """モジュール別の告知を読む。Read and validate per-module warning rows."""
    folder = _ROOT / "changes_2_0" if directory is None else Path(directory)
    if directory is None and not folder.exists():
        return ()
    return tuple(Change(**row) for _, row in _read_rows(folder, set(Change.__dataclass_fields__)))


def load_applied(directory: Path | None = None) -> frozenset[tuple[str, str]]:
    """統合で適用済みの演算子と規則を読む。Read applied operator/rule keys."""
    folder = _ROOT / "applied_2_0" if directory is None else Path(directory)
    if directory is None and not folder.exists():
        return frozenset()
    return frozenset(key for key, _ in _read_rows(folder, {"op_id", "rule"}))


def _is_ignored(message: str, module: str, lineno: int) -> bool:
    # 最初に一致するフィルタが優先。The first matching warnings filter takes precedence.
    for action, msg_pattern, category, mod_pattern, line in warnings.filters:
        if (issubclass(FutureWarning, category)
                and (msg_pattern is None or msg_pattern.match(message))
                and (mod_pattern is None or mod_pattern.match(module))
                and line in (0, lineno)):
            return action == "ignore"
    return warnings.defaultaction == "ignore"


def warn_changes(op_id: str, changes: Iterable[Change], *, stacklevel: int = 2) -> bool:
    """未告知の規則をまとめて警告する。Warn together for applicable rules still unannounced.

    条件に当たる行を呼び出し元が選ぶ。The caller selects matching rows.
    """
    check_op_id(op_id)
    rows = tuple(changes)
    if not rows:
        return False
    if any(row.op_id != op_id for row in rows) or len({row.rule for row in rows}) != len(rows):
        raise ValueError(f"{op_id}: warning rows must belong to one operator with distinct rules")
    with _warn_lock:
        pending = [row for row in rows if (op_id, row.rule) not in _warned_rules]
        if not pending:
            return False
        parts = []
        for row in sorted(pending, key=lambda row: row.rule):
            detail = f"{row.rule} when {row.condition}: {row.behavior_2_0}"
            if row.integer_input:
                detail += f" (integer input: {row.integer_input})"
            if row.keep:
                detail += f" (keep the 1.x result with {row.keep})"
            parts.append(detail.rstrip("."))
        message = f"{op_id} changes in 2.0.0 ({' | '.join(parts)})."
        try:
            frame = sys._getframe(max(0, stacklevel - 1))
        except ValueError:
            module, lineno = "sys", 1
        else:
            module, lineno = frame.f_globals.get("__name__", "__main__"), frame.f_lineno
        if _is_ignored(message, module, lineno):
            return False
        warnings.warn(message, FutureWarning, stacklevel=stacklevel)
        _warned_rules.update((op_id, row.rule) for row in pending)
        return True
