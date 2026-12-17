"""出荷側の演算子人口と指紋を検査する。Check shipped operator coverage and fingerprints."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import importlib
import inspect
import json
from pathlib import Path

from fullseye.conventions.decl import check_op_id
from fullseye.conventions.warn import load_applied, load_changes

ROOT = Path(__file__).resolve().parents[1]
SHIPPED_FLOOR = 3902
VARIANTS = ("base", "repeat", "nan", "out_of_range", "empty", "color", "int_dtype", "threads4")
_STATUSES = frozenset(("ok", "exception", "skipped", "timeout", "crash", "harness_error"))


@dataclass(frozen=True)
class OperatorRow:
    """出荷表の一行。One shipped operator table entry."""

    op_id: str
    function: object

    @property
    def tier(self) -> str:
        return self.op_id.split(":", 1)[0]


def shipped_rows() -> tuple[OperatorRow, ...]:
    """名前が重なる台帳を含め、五つの表を列挙する。Enumerate five tables, including shadowed rows."""
    import algo
    import fslib
    import imgops_nary
    import opassist
    import ops

    rows = [OperatorRow(f"registry:{op.name}", op.fn) for op in ops.REGISTRY]
    rows.extend(OperatorRow(f"nary:{op.name}", op.fn) for op in imgops_nary.build_nary())
    for module, table in opassist._LEDGERS:
        for name, metadata in getattr(importlib.import_module(module), table).items():
            rows.append(OperatorRow(f"ledger:{module}:{name}", metadata.get("func")))
    rows.extend(OperatorRow(f"algo:{op.name}", algo.run_algo) for op in algo.ALGO_REGISTRY)
    rows.extend(OperatorRow(f"fslib:{name}", getattr(fslib, name, None)) for name in sorted(fslib._REGISTRY))
    return tuple(rows)


def facade_callables() -> dict[str, bool]:
    """公開 callable とクラスかどうかを返す。Inventory public facade callables and class flags."""
    import fullseye

    result = {}
    for name in dir(fullseye):
        if not name.startswith("_"):
            attr = getattr(fullseye, name)
            if callable(attr):
                result[name] = inspect.isclass(attr)
    return result


def read_exemptions(path: Path) -> dict[str, str]:
    """ID と理由の TSV を読み、重複や空欄を断る。Read unique, reasoned operator exemptions."""
    entries = {}
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        op_id, sep, reason = line.partition("\t")
        check_op_id(op_id)
        if not sep or not reason.strip() or op_id in entries:
            raise ValueError(f"{path}:{lineno}: expected a unique operator ID and a reason")
        entries[op_id] = reason.strip()
    return entries


def validate_population(rows, exemptions, *, floor: int = SHIPPED_FLOOR) -> Counter:
    """重複・欠落・未解決 ID と床を検査する。Check population floor, IDs, and reachability."""
    ids = set()
    counts = Counter()
    for row in rows:
        check_op_id(row.op_id)
        if row.op_id in ids:
            raise ValueError(f"duplicate shipped operator ID: {row.op_id}")
        if not callable(row.function):
            raise ValueError(f"shipped operator is not callable: {row.op_id}")
        ids.add(row.op_id)
        counts[row.tier] += 1
    if len(ids) < floor:
        raise ValueError(f"shipped population {len(ids)} is below {floor}")
    unknown = set(exemptions) - ids
    if unknown:
        raise ValueError(f"unknown exempt operator IDs: {', '.join(sorted(unknown))}")
    return counts


def read_fingerprints(path: Path) -> dict:
    """全変種を持つハーネスの行を読む。Read harness rows and require all variants."""
    results = {}
    with path.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            op_id = check_op_id(row["id"])
            if op_id in results:
                raise ValueError(f"{path}: duplicate fingerprint {op_id}")
            variants = row["variants"]
            if set(variants) != set(VARIANTS):
                raise ValueError(f"{path}: missing or unknown variants for {op_id}")
            for name, result in variants.items():
                status = result.get("status")
                if status not in _STATUSES or (
                    status == "ok" and not isinstance(result.get("digest"), str)
                ) or (status == "exception" and not isinstance(result.get("exc_type"), str)):
                    raise ValueError(f"{path}: incomplete fingerprint for {op_id} {name}")
            results[op_id] = variants
    return results


def fingerprint_identity(result: dict) -> tuple:
    """時間・配置に依らない比較キー。Comparison key independent of timings and scheduling."""
    return tuple(result.get(key) for key in (
        "status", "digest", "exc_type", "exc_msg", "reason", "input_mutated",
    ))


def compare_fingerprints(base, head, exemptions, *, floor: int = SHIPPED_FLOOR) -> dict:
    """同じ行集合を変種ごとに比べる。Compare every variant for identical operator populations."""
    if base.keys() != head.keys() or len(base) < floor:
        raise ValueError("fingerprint populations differ or are below the shipped floor")
    if set(exemptions) - base.keys():
        raise ValueError("fingerprint exemptions reference unknown operator IDs")
    counts = {side: {name: Counter() for name in VARIANTS} for side in ("base", "head")}
    differences = {}
    for op_id in sorted(base.keys() - set(exemptions)):
        changed = []
        for name in VARIANTS:
            before, after = base[op_id][name], head[op_id][name]
            counts["base"][name][before["status"]] += 1
            counts["head"][name][after["status"]] += 1
            if fingerprint_identity(before) != fingerprint_identity(after):
                changed.append(name)
        if changed:
            differences[op_id] = changed
    return {"rows": len(base), "exemptions": len(exemptions), "differences": differences,
            "variant_status": counts}


def main(argv=None) -> int:
    """出荷表・規約台帳または指紋比較を検査する。Validate shipped tables or fingerprint pairs."""
    parser = argparse.ArgumentParser(description="Check shipped operator coverage and fingerprints.")
    parser.add_argument("--silent-diff", type=Path, nargs=2, metavar=("BASE", "HEAD"))
    parser.add_argument("--exemptions", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.silent_diff:
            allowed = read_exemptions(args.exemptions or ROOT / "tools/conv_nondeterministic.txt")
            before, after = (read_fingerprints(path) for path in args.silent_diff)
            report = compare_fingerprints(before, after, allowed)
            print(json.dumps(report, indent=2))
            return int(bool(report["differences"]))
        allowed = read_exemptions(args.exemptions or ROOT / "tools/conv_unbuildable.txt")
        rows = shipped_rows()
        counts = validate_population(rows, allowed)
        facade = facade_callables()
        report = {"shipped": counts, "shipped_total": len(rows),
                  "facade_callables": len(facade), "facade_non_classes": sum(not item for item in facade.values()),
                  "unbuildable": len(allowed), "changes": len(load_changes()), "applied": len(load_applied())}
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Convention gate failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
