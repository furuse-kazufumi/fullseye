"""出荷演算子の網羅と結果の指紋を検査する。Check shipped operator coverage and results.

--check-call-contracts は 1.4.0 の呼び出し契約を調べる。全演算の答えは別の門で照合する。
The fast call-contract gate checks the 1.4.0 signatures and a small set of calls.
Use tools.conv_answers for the release answer comparison.

全件の計測は別途実行して照合する。Compare full capture pairs separately with
--silent-diff. Each JSONL row has an id and a variants mapping with a status per variant,
a digest for successful calls and exception details for refusals. Supply the measured
--exemptions and --unbuildable TSVs for that pair where applicable.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import importlib
import inspect
import json
from pathlib import Path
from pkgutil import iter_modules

ROOT = Path(__file__).resolve().parents[1]
SHIPPED_FLOOR = 4114
FAST_PIN = ROOT / "tests/conv/w0/fixtures/conv_fast_pin.json"
# 基準の比較で成功ダイジェストは両側とも 15,328 セル。
# Both baseline runs retained 15,328 successful digests after exemptions.
FINGERPRINT_CELL_FLOOR = 15_000
MAX_VARIANT_EXEMPTIONS = 15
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
    """出荷表と直接呼べる realrun の入口。Enumerate shipped tables and direct realrun entries."""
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
    rows.extend(_realrun_rows())
    return tuple(rows)


def _realrun_rows():
    """パッケージ・公開下位モジュール・データ型の入口。Package, public submodule and carrier entry points."""
    import realrun

    classes = set()
    for name in sorted(set(realrun.__all__)):
        attr = getattr(realrun, name)
        if callable(attr):
            yield OperatorRow(f"realrun:{name}", attr)
        if inspect.isclass(attr):
            classes.add(attr)
    for entry in sorted(iter_modules(realrun.__path__), key=lambda item: item.name):
        if entry.name.startswith("_"):
            continue
        module = importlib.import_module(f"realrun.{entry.name}")
        for name, attr in sorted(vars(module).items()):
            if name.startswith("_") or not callable(attr) or getattr(attr, "__module__", None) != module.__name__:
                continue
            yield OperatorRow(f"realrun:{entry.name}:{name}", attr)
            if inspect.isclass(attr):
                classes.add(attr)
    for cls in sorted(classes, key=lambda item: (item.__module__, item.__name__)):
        for name in sorted(vars(cls)):
            if not name.startswith("_") and callable(method := getattr(cls, name)):
                yield OperatorRow(f"realrun:{cls.__name__}:{name}", method)


def facade_callables() -> dict[str, bool]:
    """実体のある公開 callable とクラスを数える。Inventory declared facade callables and class flags."""
    import fullseye

    return {name: inspect.isclass(attr) for name, attr in vars(fullseye).items()
            if not name.startswith("_") and callable(attr)}


def read_exemptions(path: Path) -> dict[str, str]:
    """ID と理由の TSV を読み、重複や空欄を断る。Read unique, reasoned operator exemptions."""
    from fullseye.conventions.decl import check_op_id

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


def read_variant_exemptions(path: Path) -> dict[tuple[str, str], str]:
    """演算子 ID・変種・理由の TSV を読む。Read unique, reasoned variant exemptions."""
    from fullseye.conventions.decl import check_op_id

    entries = {}
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split("\t", 2)
        if len(fields) != 3 or fields[1] not in VARIANTS or not fields[2].strip():
            raise ValueError(f"{path}:{lineno}: expected an operator ID, variant, and reason")
        op_id, variant, reason = fields
        key = (check_op_id(op_id), variant)
        if key in entries:
            raise ValueError(f"{path}:{lineno}: duplicate variant exemption: {op_id} {variant}")
        entries[key] = reason.strip()
    return entries


def validate_population(rows, exemptions, *, floor: int = SHIPPED_FLOOR) -> Counter:
    """重複・欠落・未解決 ID と床を検査する。Check population floor, IDs, and reachability."""
    from fullseye.conventions.decl import check_op_id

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


def _has_digest(result: dict) -> bool:
    digest = result.get("digest")
    return isinstance(digest, str) and bool(digest.strip())


def read_fingerprints(path: Path) -> dict:
    """全変種を持つハーネスの行を読む。Read harness rows and require all variants."""
    from fullseye.conventions.decl import check_op_id
    from json_strict import loads_untrusted

    results = {}
    with path.open(encoding="utf-8") as source:
        for lineno, line in enumerate(source, 1):
            row = loads_untrusted(line, label=f"{path}:{lineno}")
            if not isinstance(row, dict) or not isinstance(row.get("variants"), dict) or "id" not in row:
                raise ValueError(f"{path}:{lineno}: expected an operator ID and variant results")
            op_id = check_op_id(row["id"])
            if op_id in results:
                raise ValueError(f"{path}: duplicate fingerprint {op_id}")
            variants = row["variants"]
            if set(variants) != set(VARIANTS):
                raise ValueError(f"{path}: missing or unknown variants for {op_id}")
            for name, result in variants.items():
                if not isinstance(result, dict):
                    raise ValueError(f"{path}: expected a fingerprint object for {op_id} {name}")
                status = result.get("status")
                if not isinstance(status, str) or status not in _STATUSES or (
                    status == "ok" and not _has_digest(result)
                ) or (status == "exception" and not isinstance(result.get("exc_type"), str)):
                    raise ValueError(f"{path}: incomplete fingerprint for {op_id} {name}")
            results[op_id] = variants
    return results


def fingerprint_identity(result: dict) -> tuple:
    """時間・配置に依らない比較キー。Comparison key independent of timings and scheduling."""
    return tuple(result.get(key) for key in (
        "status", "digest", "exc_type", "exc_msg", "reason", "input_mutated", "warnings", "fallbacks",
    ))


def compare_fingerprints(base, head, exemptions, *, unbuildable, floor: int = SHIPPED_FLOOR,
                         cell_floor: int = FINGERPRINT_CELL_FLOOR) -> dict:
    """同じ行集合を比べ、比較量と入力不能の行を検査する。Compare variants and check coverage and unbuildable rows."""
    if base.keys() != head.keys() or len(base) < floor:
        raise ValueError("fingerprint populations differ or are below the shipped floor")
    if len(exemptions) > MAX_VARIANT_EXEMPTIONS:
        raise ValueError(f"fingerprint exemptions exceed the limit of {MAX_VARIANT_EXEMPTIONS} cells")
    if any(op_id not in base or variant not in VARIANTS for op_id, variant in exemptions):
        raise ValueError("fingerprint exemptions reference unknown operator IDs or variants")
    for side, data in (("base", base), ("head", head)):
        skipped = {op_id for op_id, variants in data.items() if variants["base"]["status"] == "skipped"}
        expected = set(unbuildable)
        if skipped != expected:
            raise ValueError(f"{side} skipped rows differ from the unbuildable ledger: "
                             f"{len(skipped - expected)} unexpected, {len(expected - skipped)} missing")
        for op_id in skipped:
            if any(result["status"] != "skipped" for result in data[op_id].values()):
                raise ValueError(f"{side} unbuildable row has a non-skipped variant: {op_id}")

    counts = {side: {name: Counter() for name in VARIANTS} for side in ("base", "head")}
    digest_counts = Counter()
    differences = {}
    incomplete = []
    for op_id in sorted(base):
        changed = []
        for name in VARIANTS:
            if (op_id, name) in exemptions:
                continue
            before, after = base[op_id][name], head[op_id][name]
            counts["base"][name][before["status"]] += 1
            counts["head"][name][after["status"]] += 1
            digest_counts["base"] += before["status"] == "ok" and _has_digest(before)
            digest_counts["head"] += after["status"] == "ok" and _has_digest(after)
            if {before["status"], after["status"]} & {"timeout", "crash", "harness_error"}:
                incomplete.append((op_id, name))
            if fingerprint_identity(before) != fingerprint_identity(after):
                changed.append(name)
        if changed:
            differences[op_id] = changed
    ok_counts = {side: sum(count["ok"] for count in variants.values())
                 for side, variants in counts.items()}
    for side, ok in ok_counts.items():
        digests = digest_counts[side]
        if min(ok, digests) < cell_floor:
            raise ValueError(f"{side} fingerprint coverage is below {cell_floor} cells "
                             f"(ok: {ok}, with digest: {digests})")
    if incomplete:
        op_id, variant = incomplete[0]
        raise ValueError(f"Incomplete fingerprint run for {len(incomplete)} cells, starting with {op_id} {variant}")
    return {"rows": len(base), "exemptions": len(exemptions), "differences": differences,
            "compared_ok": ok_counts, "compared_digests": digest_counts, "variant_status": counts}


def main(argv=None) -> int:
    """出荷表・規約台帳または指紋比較を検査する。Validate shipped tables or fingerprint pairs."""
    parser = argparse.ArgumentParser(description="Check shipped operator coverage and fingerprints.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-call-contracts", "--check-fast", dest="check_contracts", action="store_true",
                       help="check 1.4.0 call contracts only (answer gate: tools.conv_answers)")
    modes.add_argument("--capture-call-contracts", "--capture-fast", dest="capture_contracts", type=Path,
                       metavar="OUTPUT", help="capture the small call-contract corpus from this checkout")
    modes.add_argument("--silent-diff", type=Path, nargs=2, metavar=("BASE", "HEAD"), help="compare full JSONL captures")
    parser.add_argument("--fast-baseline", type=Path, help="use this capture with --check-call-contracts")
    parser.add_argument("--exemptions", type=Path, help="variant exemptions for the full capture pair")
    parser.add_argument("--unbuildable", type=Path, help="input-construction failures for the full capture pair")
    args = parser.parse_args(argv)
    if (args.exemptions or args.unbuildable) and not args.silent_diff:
        parser.error("--exemptions and --unbuildable require --silent-diff")
    if args.fast_baseline and not args.check_contracts:
        parser.error("--fast-baseline requires --check-call-contracts")
    try:
        if args.check_contracts or args.capture_contracts:
            from json_strict import read_untrusted
            from tools.conv_fingerprints import capture, compare

            execution = {}
            actual = capture(execution=execution if args.check_contracts else None)
            if args.capture_contracts:
                with args.capture_contracts.open("x", encoding="utf-8", newline="\n") as target:
                    json.dump(actual, target, indent=2, sort_keys=True)
                    target.write("\n")
                return 0
            report = compare(read_untrusted(args.fast_baseline or FAST_PIN), actual)
            report.update(gate="Fast call contracts only. Release answers are checked by tools.conv_answers.",
                          execution=execution)
            print(json.dumps(report, indent=2))
            return int(bool(report["differences"]))
        if args.silent_diff:
            allowed = read_variant_exemptions(args.exemptions) if args.exemptions else {}
            unbuildable = read_exemptions(args.unbuildable) if args.unbuildable else {}
            before, after = (read_fingerprints(path) for path in args.silent_diff)
            report = compare_fingerprints(before, after, allowed, unbuildable=unbuildable)
            print(json.dumps(report, indent=2))
            return int(bool(report["differences"]))
        from fullseye.conventions.warn import load_applied, load_changes

        rows = shipped_rows()
        counts = validate_population(rows, {})
        facade = facade_callables()
        report = {"shipped": counts, "shipped_total": len(rows),
                  "facade_callables": len(facade), "facade_non_classes": sum(not item for item in facade.values()),
                  "changes": len(load_changes()), "applied": len(load_applied())}
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Convention gate failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
