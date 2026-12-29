"""便の担当範囲と kind 比較箇所を検査する。Check wave ownership and kind comparison sites."""

from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from dataclasses import asdict, dataclass
from inspect import unwrap
import json
import os
from pathlib import Path, PurePosixPath

from json_strict import read_untrusted
from tools.conv_gate import ROOT, shipped_rows

_KEYS = frozenset(("in_kind", "out_kind", "in_kinds", "out_kinds", "data_kind",
                   "in_sort", "out_sort", "in_sorts", "out_sorts"))
_OPERATORS = (ast.Eq, ast.NotEq, ast.In, ast.NotIn)
_SKIP_PREFIXES = ("tests", "examples", ".", "docs", "build", "__pycache__", "_cx")


@dataclass(frozen=True)
class Owner:
    """モジュールまたは関数の担当。Ownership of a module or a qualified function."""

    stage: int
    wave: str
    file: str
    function: str | None = None


def load_owners(path: Path) -> tuple[tuple[Owner, ...], dict[str, str]]:
    """担当と理由付き免除を読む。Read owner assignments and reasoned tool exemptions."""
    data = read_untrusted(path)
    if not isinstance(data, dict) or data.keys() != {"owners", "exempt_tools"}:
        raise ValueError("owner table requires owners and exempt_tools")
    items, exempt = data["owners"], data["exempt_tools"]
    if not isinstance(items, list) or not isinstance(exempt, dict):
        raise ValueError("invalid owner table")
    owners = []
    for row in items:
        if not isinstance(row, dict) or set(row) - {"stage", "wave", "file", "function"}:
            raise ValueError("invalid owner row")
        try:
            owner = Owner(**row)
        except TypeError as exc:
            raise ValueError("owner row requires stage, wave, and file") from exc
        if type(owner.stage) is not int or owner.stage < 1 or not isinstance(owner.wave, str) or not owner.wave.strip():
            raise ValueError("owner requires a positive stage and a wave name")
        if not _source_path(owner.file) or (owner.function is not None and
                (not isinstance(owner.function, str) or not all(part.isidentifier() for part in owner.function.split(".")))):
            raise ValueError("owner requires a Python source path and optional qualified function name")
        owners.append(owner)
    if any(not _source_path(file) or not file.startswith("tools/") or not isinstance(reason, str) or not reason.strip()
           for file, reason in exempt.items()):
        raise ValueError("tool exemptions require a tools source file and a reason")
    validate_owners(owners)
    return tuple(owners), exempt


def _source_path(file) -> bool:
    if not isinstance(file, str) or "\\" in file or ":" in file:
        return False
    path = PurePosixPath(file)
    return not path.is_absolute() and ".." not in path.parts and path.suffix == ".py" and path.as_posix() == file


def _within(function: str, scope: str | None) -> bool:
    return scope is None or function == scope or function.startswith(scope + ".")


def validate_owners(owners) -> None:
    """同じ段の二便の重なりを断る。Reject overlapping scopes held by different waves at one stage."""
    stages = defaultdict(list)
    for owner in owners:
        others = stages[owner.stage, owner.file]
        for other in others:
            if owner.wave != other.wave and (
                _within(owner.function or "", other.function) or _within(other.function or "", owner.function)
            ):
                raise ValueError(f"stage {owner.stage}: {owner.file} overlaps between {other.wave} and {owner.wave}")
        others.append(owner)


def direct_example_imports(root: Path, modules) -> tuple[tuple[str, ...], int]:
    """公開例の直接 import を数える。Count example files directly importing implementation modules."""
    hits = []
    examples = sorted((root / "examples").rglob("*.py"))
    for path in examples:
        tree = ast.parse(path.read_bytes(), filename=str(path))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module)
        if names.intersection(modules):
            hits.append(path.relative_to(root).as_posix())
    return tuple(hits), len(examples)


@dataclass(frozen=True)
class Site:
    """型の比較を行う位置。Source location of a kind comparison."""

    file: str
    line: int
    function: str
    column: int


class _SiteVisitor(ast.NodeVisitor):
    def __init__(self, file):
        self.file = file
        self.scope = []
        self.sites = []

    def visit_ClassDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef

    def visit_Compare(self, node):
        if any(isinstance(op, _OPERATORS) for op in node.ops) and any(
            value in _KEYS for value in (
                item.attr if isinstance(item, ast.Attribute)
                else item.id if isinstance(item, ast.Name)
                else item.value if isinstance(item, ast.Constant) and isinstance(item.value, str)
                else None for item in ast.walk(node)
            )
        ):
            self.sites.append(Site(self.file, node.lineno, ".".join(self.scope), node.col_offset + 1))
        self.generic_visit(node)


def comparison_sites(root: Path) -> tuple[Site, ...]:
    """監査と同じ比較構文をファイル・行番号で列挙する。List audited kind comparisons by file and line."""
    sites = []
    for directory, subdirs, files in os.walk(root):
        relative = Path(directory).relative_to(root)
        if relative == Path("."):
            subdirs[:] = [name for name in subdirs if not name.startswith(_SKIP_PREFIXES)]
        else:
            subdirs[:] = [name for name in subdirs if name != "__pycache__"]
        for file in sorted(files):
            if file.endswith(".py"):
                path = Path(directory) / file
                visitor = _SiteVisitor(path.relative_to(root).as_posix())
                visitor.visit(ast.parse(path.read_bytes(), filename=str(path)))
                sites.extend(visitor.sites)
    return tuple(sorted(sites, key=lambda site: (site.file, site.line, site.column)))


def describe_site(site: Site, owners, exemptions) -> dict:
    """比較の担当便、免除、未割当を示す。Report a comparison's owner, exemption, or unassigned status."""
    row = dict(asdict(site), location=f"{site.file}:{site.line}")
    if site.file == "ops.py" and site.function == "_candidates":
        return dict(row, excluded="Frozen genome candidate selection is owned by X0.")
    if site.file in exemptions:
        return dict(row, exempt=exemptions[site.file])
    matches = sorted(
        (owner for owner in owners if owner.file == site.file and _within(site.function, owner.function)),
        key=lambda owner: (owner.stage, owner.wave),
    )
    if not matches:
        return dict(row, unknown="No wave owns this comparison in the current plan.")
    return dict(row, waves=list(dict.fromkeys(owner.wave for owner in matches)))


def main(argv=None) -> int:
    """担当表、例、比較箇所を報告する。Report ownership, examples, and comparison sites."""
    parser = argparse.ArgumentParser(description="Check wave ownership and kind comparison sites.")
    parser.add_argument("--table", type=Path, default=ROOT / "tools/conv_ownership.json")
    args = parser.parse_args(argv)
    try:
        owners, exemptions = load_owners(args.table)
        modules = {getattr(unwrap(row.function), "__module__", "") for row in shipped_rows()}
        imports, example_count = direct_example_imports(ROOT, modules)
        sites = [describe_site(site, owners, exemptions) for site in comparison_sites(ROOT)]
        print(json.dumps({"example_files": example_count, "direct_imports": len(imports),
                          "comparison_sites": len(sites), "sites": sites}, indent=2))
    except (OSError, SyntaxError, ValueError) as exc:
        parser.exit(1, f"Convention ownership gate failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
