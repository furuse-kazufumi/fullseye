"""関数上の宣言と識別子。Operator declaration and identifier vocabulary."""

from dataclasses import dataclass

from .border import BORDER_MODES

OP_ID_PREFIXES = ("registry:", "ledger:", "nary:", "algo:", "fslib:", "realrun:")


def check_op_id(op_id: str) -> str:
    """出荷経路の接頭辞と名前を検査する。Validate a shipped operator ID."""
    if not isinstance(op_id, str) or not op_id.startswith(OP_ID_PREFIXES):
        raise ValueError(f"invalid operator ID: {op_id!r}")
    if any(not part or not part.isidentifier() for part in op_id.split(":")[1:]):
        raise ValueError(f"invalid operator ID: {op_id!r}")
    return op_id


@dataclass(frozen=True)
class Convention:
    """値を変えず関数に付く宣言。Metadata stored on a function without wrapping it."""

    in_kind: str | tuple[str, ...]
    out_kind: str
    border: str | None = None
    color: str | None = None
    result_type: type | str | None = None
    domain_read: str | None = None
    out_domain: str | None = None
    on_empty: str | None = None


def conv(*, in_kind: str | tuple[str, ...], out_kind: str, border=None, color=None,
         result_type=None, domain_read=None, out_domain=None, on_empty=None):
    """関数の同一性と署名を保つ。Attach a declaration, preserving identity and signature."""
    kinds = (in_kind,) if isinstance(in_kind, str) else in_kind
    if not isinstance(kinds, tuple) or not all(isinstance(k, str) and k.strip() for k in kinds):
        raise ValueError("in_kind must be a kind name or a tuple of kind names")
    if not isinstance(out_kind, str) or not out_kind.strip():
        raise ValueError("out_kind must be a kind name")
    if border is not None and border not in BORDER_MODES:
        raise ValueError(f"unknown border declaration: {border!r}")
    declaration = Convention(in_kind, out_kind, border, color, result_type,
                             domain_read, out_domain, on_empty)

    def decorate(fn):
        if hasattr(fn, "__conv__"):
            raise ValueError("operator already has a convention declaration")
        fn.__conv__ = declaration
        return fn

    return decorate
