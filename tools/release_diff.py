# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0.
"""Record or compare the Fullseye release surface offline.

    python tools/release_diff.py --source RELEASE_DIR --record release.json
    python tools/release_diff.py --source . --against release.json --allow reasons.json

Use the release's interpreter for an installed release, or point --source at an
unpacked source tree or wheel. Use the same optional dependencies on both sides.
The allow file maps exact regression lines (without their status) to reasons. A reason
may be {"reason": ..., "query": ..., "hit": ...}: it counts only while HIT is in the top of QUERY.
Empty inventories and drops of more than a tenth of an inventory are fatal.

公開面をオフラインで採取・比較する。展開したソースや wheel は --source で選ぶ。
両側で同じ任意依存を用い、許可表には差分行をそのままキーにして理由を書く。
問いと答えを添えた理由は、その答えが上位に在る間だけ効く。
空の一覧と、一割を超える件数減少は許可表があっても失敗する。
"""
from __future__ import annotations

import argparse
import importlib
import inspect
import json
import os
import re
import runpy
import sys
import tempfile
import tomllib
import warnings
from contextlib import chdir
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUERY_FIXTURE = ROOT / "tests/data/rag_eval_queries.json"
EVERYDAY_QUERIES = (
    "remove salt and pepper noise",
    "blur a noisy image",
    "reduce noise while preserving edges",
    "find connected components",
    "measure the area of a blob",
    "count objects in an image",
)
TOP_K = 3


def _read_json(path):
    def unique_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError(f"{path} contains duplicate keys")
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _package_metadata(root):
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
        if project.get("name", "").lower() == "fullseye":
            return (project["version"], project["requires-python"], project["classifiers"],
                    project["optional-dependencies"], project["scripts"])
    distributions = list(metadata.distributions(name="fullseye", path=[str(root)]))
    if len(distributions) != 1:
        raise ValueError(f"Expected one Fullseye distribution at {root}")
    dist = distributions[0]
    return (dist.version, dist.metadata["Requires-Python"], dist.metadata.get_all("Classifier", ()),
            dist.metadata.get_all("Provides-Extra", ()),
            {e.name: e.value for e in dist.entry_points if e.group == "console_scripts"})


def _commands(scripts):
    import imgevolve

    def subcommands(parser, prefix):
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, child in action.choices.items():
                    command = f"{prefix} {name}"
                    yield command
                    yield from subcommands(child, command)
            elif action.dest == "action" and not action.option_strings and action.choices:
                yield from (f"{prefix} {name}" for name in action.choices)

    # Resolve entry points but do not invoke them. / 入口は解決するが起動はしない。
    for name, target in scripts.items():
        if not callable(metadata.EntryPoint(name, target, "console_scripts").load()):
            raise ValueError(f"CLI entry point {name} is not callable")
    return sorted(set(scripts) | (
        set(subcommands(imgevolve._argument_parser(), "fullseye")) if "fullseye" in scripts else set()
    ))


def _parameter(parameter):
    # The kind uses inspect.Parameter's enum value. / 引数の種別は inspect.Parameter の列挙値で記録する。
    row = [parameter.name, int(parameter.kind)]
    if parameter.default is not parameter.empty:
        default = parameter.default
        try:
            row.append(json.loads(_json(default)))
        except (TypeError, ValueError):
            row.append({"repr": re.sub(r" at 0x[0-9a-fA-F]+(?=>)", "", repr(default))})
    return row


def _operators(fs):
    import opassist

    knobs = [_parameter(inspect.signature(fs.apply).parameters[name]) for name in ("a", "b")]
    operators = {}
    for op in fs.list_ops(include_algo=True, include_ledger=True):
        name, tier = op["name"], op["tier"]
        if tier in ("registry", "nary"):
            params = knobs
        elif tier == "ledger":
            _, entry = opassist._ledger_entry(name)
            params = [_parameter(p) for p in inspect.signature(entry["func"]).parameters.values()]
        else:
            # Algorithms accept a single packed input via run_algo. / 汎用アルゴリズムには束ねた入力を渡す。
            params = []
        operators[name] = params
    return operators


def _registry_probe(fs, op, sample_input, overrides):
    import numpy as np

    override = overrides.get(op.name)
    sample = override[0]() if override else sample_input(
        op.in_sort, np.random.default_rng(20261028), structured=True)
    if sample is None:
        raise ValueError("no representative input")
    result = fs.apply(sample, op.name, device="cpu", on_error="raise")
    if result is None:
        raise ValueError("returned no value")
    arrays = result.values() if isinstance(result, dict) else (result,)
    if any(isinstance(a, np.ndarray) and a.dtype.kind in "fc" and
           not np.isfinite(a).all() for a in arrays):
        raise ValueError("returned nonfinite values")


def _mcp_status(fs, operators, edges):
    import ops
    from fullseye.mcp.opworker import _ledger_module

    # Keep the generators' import path setup out of the release. / 生成器の探索パスを対象版に混ぜない。
    path = sys.path[:]
    try:
        import chain_fuzz  # noqa: F401 - used by op_probe / op_probe が使う
        from gen_op_facets import _mcp_unsafe_parameter
    finally:
        sys.path[:] = path
    fixtures = runpy.run_path(str(ROOT / "op_probe.py"))
    status = dict.fromkeys(operators, "not in the MCP graph")
    with tempfile.TemporaryDirectory(prefix="release-probes-") as scratch, chdir(scratch), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for edge in edges:
            name = edge["op"]
            if not edge.get("verified_executable"):
                reasons = (edge.get("not_executable_in_mcp"), edge.get("mcp_rejection_detail"),
                           edge.get("mcp_probe"), edge.get("verification", {}).get("reason"))
                status[name] = ": ".join(str(reason) for reason in reasons if reason) or "not verified"
                continue
            executor = edge["executor"]
            try:
                if executor["kind"] == "registry":
                    op = ops._BY_NAME[executor["alias"]]
                    if (op.fn.__module__, op.fn.__qualname__) != (executor["module"], executor["callable"]):
                        raise ValueError("registry target differs from the MCP graph")
                    params = [{"name": p.name, "type": str(p.annotation)}
                              for p in inspect.signature(op.fn).parameters.values()]
                    unsafe = _mcp_unsafe_parameter(params)
                    if unsafe:
                        raise ValueError(f"unsafe parameter: {unsafe}")
                    _registry_probe(fs, op, fixtures["sample_input"], fixtures["OP_PROBE_OVERRIDE"])
                elif executor.get("isolation") == "worker":
                    module = _ledger_module(executor["ledger_module"])
                    fn = getattr(module, executor["ledger_table"])[executor["key"]]["func"]
                    if not callable(fn):
                        raise ValueError("worker ledger target is not callable")
                elif executor["kind"] == "python":
                    fn = getattr(importlib.import_module(executor["module"]), executor["callable"])
                    if not callable(fn):
                        raise ValueError("Python target is not callable")
                elif executor["kind"] != "identity":
                    raise ValueError(f"unknown executor {executor['kind']}")
            except Exception as exc:
                # Keep the observed reason on the affected op. / 実測した理由を該当する演算子に残す。
                detail = " ".join(str(exc).split())[:180]
                status[name] = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
            else:
                status[name] = None
    return status


def _snapshot(source):
    # Select the target package before importing any Fullseye modules. / 対象を選んでから読み込む。
    if source is not None:
        source = source.resolve()
        if not (source / "fullseye/__init__.py").is_file():
            raise ValueError(f"No unpacked Fullseye package at {source}")
        sys.path[:] = [str(source), *(p for p in sys.path if p and Path(p).resolve() != ROOT)]
    import fullseye as fs
    from fullseye import opsearch, recipesearch
    from fullseye.mcp import server
    from fullseye.mcp.catalog import Catalog

    root = Path(fs.__file__).resolve().parents[1]
    if source is not None and root != source:
        raise ValueError(f"Loaded Fullseye from {root}, expected {source}")
    print(f"Reading Fullseye at {root}", flush=True)
    version, requires, classifiers, extras, scripts = _package_metadata(root)
    if version != fs.__version__:
        raise ValueError(f"Fullseye metadata version {version} disagrees with imported version {fs.__version__}")
    operators = _operators(fs)
    mcp = _mcp_status(fs, operators, opsearch._graph()["edges"])
    catalog = Catalog.load(with_facade=False)
    recipes = []
    for recipe in recipesearch.load_recipe_index()["recipes"]:
        stages = recipe["stages"]
        if (recipe.get("runner") == "mcp" and all(mcp.get(stage["op"], "unknown") is None for stage in stages)
                and server.validate_pipeline(stages, recipe["input_sort"], catalog)["valid"]):
            recipes.append(recipe["name"])
    queries = {row["q"] for row in _read_json(QUERY_FIXTURE)["queries"]} | set(EVERYDAY_QUERIES)
    search = {query: [row["name"] for row in fs.search_ops(query, k=TOP_K)["ops"]] for query in sorted(queries)}
    from fullseye._name_upgrades import canonical

    # Merged names that still work but are listed under the shared name. / 今も使え、共通の名前で一覧に出る旧名。
    renamed = {op.name: canonical(op.name) for op in sys.modules["ops"].REGISTRY
               if op.name not in operators and canonical(op.name) in operators and fs.find_op(op.name) is not None}
    return {"renamed": renamed, "version": version, "api": sorted({name for name in fs.__all__ if hasattr(fs, name)}),
            "operators": operators, "mcp": mcp, "recipes": sorted(recipes), "commands": _commands(scripts),
            "search": search, "extras": sorted(re.sub(r"[-_.]+", "-", e).lower() for e in extras),
            "python": {"requires": requires, "versions": sorted({
                c.rsplit(" :: ", 1)[-1] for c in classifiers if c.startswith("Programming Language :: Python :: 3.")
            })}}


def _inventories(record):
    return {"API name": record["api"], "operator": record["operators"], "MCP entry": record["mcp"],
            "MCP operator": [name for name, reason in record["mcp"].items() if reason is None],
            "MCP recipe": record["recipes"], "CLI command": record["commands"],
            "search query": record["search"],
            "search result": [(query, hit) for query, hits in record["search"].items() for hit in hits],
            "package extra": record["extras"],
            "Python version": record["python"]["versions"]}


def _sanity(record, previous=None):
    groups = _inventories(record)
    old_sizes = {key: len(value) for key, value in _inventories(previous).items()} if previous else {}
    problems = []
    if not record["version"] or not record["python"]["requires"]:
        problems.append("Package version or Requires-Python is empty")
    if not isinstance(record["mcp"], dict) or any(
        value is not None and (not isinstance(value, str) or not value.strip()) for value in record["mcp"].values()
    ):
        problems.append("MCP entries must contain a reason or null for a usable operator")
    for key, values in groups.items():
        count, old = len(values), old_sizes.get(key, 0)
        if count == 0:
            problems.append(f"{key} inventory is empty")
        elif count * 10 < old * 9:
            problems.append(f"{key} inventory shrank from {old} to {count}")
    for query, hits in record["search"].items():
        if not 0 < len(hits) <= TOP_K:
            problems.append(f"Invalid top {TOP_K} result count for {_json(query)}: {len(hits)}")
    return problems


def _compare(old, new):
    """Return losses and additions by public surface. / 公開面の喪失と追加を返す。"""
    losses, additions = {}, set()
    renamed = new.get("renamed", {})

    def compare_names(label, before, after, by_operator=False):
        for name in set(before) - set(after):
            if by_operator and renamed.get(name) in after:
                additions.add(f"{label} {name} is now listed as {renamed[name]}; the old name still works")
                continue
            losses[f"{label} removed: {name}"] = ""
        additions.update(f"{label} added: {name}" for name in set(after) - set(before))

    new_groups = _inventories(new)
    for label, before in _inventories(old).items():
        if label not in ("MCP operator", "search result"):
            compare_names(label, before, new_groups[label], label in ("operator", "MCP entry"))
    for name, previous_reason in old["mcp"].items():
        if name in new["mcp"] and previous_reason is None and new["mcp"][name] is not None:
            losses[f"MCP operator became unusable: {name}"] = new["mcp"][name]
    additions.update(f"MCP operator became usable: {name}" for name, reason in new["mcp"].items()
                     if reason is None and (name not in old["mcp"] or old["mcp"][name] is not None))

    for name in old["operators"].keys() & new["operators"].keys():
        before = {p[0]: p[1:] for p in old["operators"][name]}
        after = {p[0]: p[1:] for p in new["operators"][name]}
        compare_names(f"Operator {name} parameter", before, after)
        for param in before.keys() & after.keys():
            if before[param][0] != after[param][0]:
                old_kind = inspect._ParameterKind(before[param][0]).name.lower()
                new_kind = inspect._ParameterKind(after[param][0]).name.lower()
                losses[f"Operator {name} parameter kind changed: {param} {old_kind} -> {new_kind}"] = ""
            if _json(before[param][1:]) != _json(after[param][1:]):
                old_default = _json(before[param][1]) if len(before[param]) > 1 else "required"
                new_default = _json(after[param][1]) if len(after[param]) > 1 else "required"
                losses[f"Operator {name} parameter default changed: {param} {old_default} -> {new_default}"] = ""

    for query in old["search"].keys() & new["search"].keys():
        compare_names(f"Search {_json(query)} top {TOP_K}", old["search"][query], new["search"][query], True)
    if old["python"]["requires"] != new["python"]["requires"]:
        losses[f"Requires-Python changed: {old['python']['requires']} -> {new['python']['requires']}"] = ""
    return losses, sorted(additions)


def _write_record(path, record):
    # Keep one compact line per entry for review. / レビュー用に各項目を詰めて一行に書く。
    fields = []
    for name, value in sorted(record.items()):
        if name in ("operators", "mcp", "search"):
            rows = ",\n".join(f"    {_json(k)}:{_json(v)}" for k, v in sorted(value.items()))
            fields.append(f"  {_json(name)}:{{\n{rows}\n  }}")
        else:
            fields.append(f"  {_json(name)}:{_json(value)}")
    content = "{\n" + ",\n".join(fields) + "\n}\n"
    with tempfile.TemporaryDirectory(prefix=".release-record-", dir=path.resolve().parent) as scratch:
        temp = Path(scratch) / path.name
        temp.write_text(content, encoding="utf-8", newline="\n")
        temp.replace(path)


def _allowance(value):
    """許しの 1 行を (理由, 問い, 在るはずの答え) にする。 / One allowance as (reason, query, the hit it relies on)."""
    if isinstance(value, str) and value.strip():
        return value, None, None
    if isinstance(value, dict) and value.keys() == {"reason", "query", "hit"} \
            and all(isinstance(v, str) and v.strip() for v in value.values()):
        return value["reason"], value["query"], value["hit"]
    raise ValueError("The allow file must map exact regression lines to nonempty reasons")


def main(argv=None):
    """Run the release gate and return its status. / リリース門を実行して終了値を返す。"""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--record", type=Path, metavar="FILE", help="write a release record")
    action.add_argument("--against", type=Path, metavar="FILE", help="compare against a release record")
    parser.add_argument("--source", type=Path, metavar="DIR", help="unpacked release or source checkout")
    parser.add_argument("--allow", type=Path, metavar="FILE", help="JSON map of regression lines to reasons")
    args = parser.parse_args(argv)
    if args.record and args.allow:
        parser.error("--allow requires --against")
    try:
        allowed = _read_json(args.allow) if args.allow else {}
        if not isinstance(allowed, dict):
            raise ValueError("The allow file must map exact regression lines to nonempty reasons")
        allowed = {line: _allowance(value) for line, value in allowed.items()}
        baseline = _read_json(args.against) if args.against else None
        if args.against and (problems := _sanity(baseline)):
            raise ValueError("Invalid release record: " + ", ".join(problems))
        record = _snapshot(args.source)
        problems = _sanity(record, baseline)
        if args.record:
            if problems:
                raise ValueError(", ".join(problems))
            _write_record(args.record, record)
            print(f"Recorded {record['version']} in {args.record}")
            return 0
        losses, additions = _compare(baseline, record)
        allowed = {line: reason for line, (reason, query, hit) in allowed.items()
                   if query is None or hit in record["search"].get(query, [])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError) as exc:
        print(f"release_diff: {exc}", file=sys.stderr)
        return 1

    print(f"Comparing {baseline['version']} to {record['version']}")
    for line in additions:
        print(f"ADD {line}")
    for line, detail in sorted(losses.items()):
        print(f"ALLOW {line}" if line in allowed else f"FAIL {line}")
        if detail:
            print(f"  Observed: {detail}")
        if line in allowed:
            print(f"  Reason: {allowed[line]}")
    for problem in problems:
        print(f"FAIL {problem}")
    unexplained = len(losses.keys() - allowed.keys())
    print(f"{len(additions)} additions, {len(losses)} regressions, {unexplained} unexplained, {len(problems)} inventory errors")
    return int(bool(unexplained or problems))


if __name__ == "__main__":
    raise SystemExit(main())
