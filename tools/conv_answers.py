"""リリース間の答えを同じ入力で照合する。Compare answers across two trusted source trees on identical inputs."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack, redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import pickle
from queue import Empty, Queue
import re
import subprocess
import sys
import tempfile
from threading import Thread
import time
import tomllib
import warnings
import zlib


_ROOT = Path(__file__).resolve().parents[1]
# 変更前の全数実測（比較済 ID・公開 ID）。Original full run (covered IDs, shipped IDs).
_REFERENCE_COVERAGE = {"registry": (949, 949), "ledger": (3010, 3105), "realrun": (283, 365),
                       "algo": (39, 39), "nary": (17, 17), "fslib": (12, 12), "public": (7138, 8966)}
_CALL_TIMEOUT = 120
_THREAD_LIMITS = ("OMP", "OPENBLAS", "MKL", "BLIS", "VECLIB_MAXIMUM", "NUMEXPR")
_APPROVALS = "tools/conv_answer_approvals.json"
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")


class OfflineBoundary(PermissionError):
    """比較用の作業領域外の入出力を拒む。Refuse IO outside the comparison workspace."""


def _guard(root, scratch):
    # 1.4.0 の比較器と同じく、外部サービスやユーザー設定に依存させない。
    # Keep the 1.4.0 comparator's offline and scratch-only execution boundary.
    reads = tuple(map(os.path.normcase, map(str, (root, scratch, _ROOT, sys.prefix, sys.base_prefix))))
    writable = (os.path.normcase(str(scratch)),)
    devices = {"nul", "/dev/null", "/dev/urandom"}
    # POSIX の realpath がたどる親だけを stat に許す。Allow metadata for POSIX realpath's ancestor walk.
    ancestors = {str(parent) for base in reads for parent in Path(base).parents} if os.name == "posix" else set()

    def path(value, writing=False, *, metadata=False):
        if not isinstance(value, (str, bytes, os.PathLike)):
            return
        raw = os.fsdecode(value)
        if raw.startswith(("\\\\", "//", "\\??\\")):
            raise OfflineBoundary("Network or device path blocked")
        if raw.lower() in devices:
            return
        resolved = os.path.normcase(os.path.abspath(raw))
        if metadata and resolved in ancestors:
            return
        if not any(resolved == base or resolved.startswith(base + os.sep) for base in (writable if writing else reads)):
            raise OfflineBoundary(f"Path outside comparison workspace: {raw}")

    def audit(event, args):
        if (event.startswith(("winreg.", "socket.", "os.startfile", "os.exec", "os.spawn"))
                or event in {"subprocess.Popen", "os.system", "os.fork", "os.posix_spawn"}):
            raise OfflineBoundary(f"Offline comparison blocked {event}")
        if event == "open":
            value, _, flags = args
            path(value, bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)))
        elif event in {"os.listdir", "os.scandir", "os.chdir"}:
            path(args[0])
        elif event in {"os.remove", "os.mkdir", "os.rmdir", "os.chmod", "os.utime", "os.truncate"}:
            path(args[0], True)
        elif event in {"os.symlink", "os.link", "os.rename"}:
            path(args[0], True)
            path(args[1], True)

    def checked(fn):
        def check(value, *args, **kw):
            path(value, metadata=True)
            return fn(value, *args, **kw)
        return check

    sys.addaudithook(audit)
    os.stat, os.lstat = checked(os.stat), checked(os.lstat)


@contextmanager
def _trial(scratch):
    parent = Path.cwd()
    original = tempfile.tempdir
    with tempfile.TemporaryDirectory(dir=scratch, prefix="case-") as name:
        os.chdir(name)
        tempfile.tempdir = name
        try:
            yield Path(name)
        finally:
            tempfile.tempdir = original
            os.chdir(parent)


def _files(folder):
    entries = {}
    for file in sorted(folder.rglob("*")):
        if not file.is_symlink() and (file.is_dir() or file.is_file()):
            entries[file.relative_to(folder).as_posix()] = None if file.is_dir() else file.read_bytes()
    return entries


_CASE_ROOT = "__conv_answer_case_root__"


def _relocate(value, source, target):
    # tempfile が返したパスを同じ相対ファイルに結び直す。Rebind absolute fixture paths to the identical local file.
    if isinstance(value, Path):
        return type(value)(_relocate(str(value), source, target))
    if isinstance(value, os.PathLike):
        return _relocate(os.fsdecode(value), source, target)
    if type(value) is str:
        local, prefix = os.path.normcase(value), os.path.normcase(source)
        if local == prefix or local.startswith(prefix + os.sep):
            return target + value[len(source):].replace(os.altsep or os.sep, os.sep)
        return value
    if type(value) is dict:
        return {key: _relocate(entry, source, target) for key, entry in value.items()}
    if type(value) in (list, tuple):
        return type(value)(_relocate(entry, source, target) for entry in value)
    return value


def _sample_value(fn, result):
    from ledger_contracts import VOLATILE_FIELDS
    from tools.conv_answer_values import type_name

    # 実測時間には決定値がない。値の型とフィールドの存在は比較する。
    # Keep the fields and their types for documented per-run wall-clock measurements.
    name = getattr(fn, "__name__", "")
    if name == "inspection_dataset" and isinstance(result, list):
        return [dict(row, meta={key: ("wall time", type_name(value)) if key in VOLATILE_FIELDS[name] else value
                                for key, value in row["meta"].items()}) if isinstance(row.get("meta"), dict) else row
                for row in result]
    return result


def _capture(fn, args, kw, key, root, folder, initial):
    import backend_safe
    from tools.conv_answer_fixtures import seed
    from tools.conv_answer_values import empty_answer, exception, normalizer, snapshot

    text = normalizer(root, folder)
    seed(key)
    mark = backend_safe.mark()
    try:
        value = fn(*args, **kw)
    except Exception as exc:
        return {"status": "refused", "error": exception(exc, text)}
    if events := backend_safe.events_since(mark):
        fallbacks = tuple((event["name"], event["source"], text(event["error"])) for event in events)
    else:
        fallbacks = ()
    try:
        final = _files(folder)
        return {"status": "fallback" if fallbacks else "ok", "empty_answer": empty_answer(value),
                "value": snapshot(_sample_value(fn, value), text),
                "fallbacks": fallbacks, "files": {path: data for path, data in final.items()
                                                  if path not in initial or data != initial[path]},
                "deleted_files": sorted(initial.keys() - final.keys())}
    except (TypeError, ValueError, OSError, RecursionError) as exc:
        return {"status": "snapshot", "error": exception(exc, text)}


def _call_cases(target, op_id, fixtures, root, scratch):
    from tools.conv_answer_fixtures import check_file_inputs
    from tools.conv_answer_values import exception, has_input, normalizer
    from tools.conv_fixture_audit import measure

    results = []
    packets = set()
    success = None
    alternates = None
    for i in range(4):
        if i >= 2 and (success is None or sum(metadata[2] for _, _, _, metadata in results) >= 2):
            break
        with _trial(scratch) as folder:
            try:
                if i >= 2:
                    if alternates is None:
                        original_args, original_kw, files = pickle.loads(success)
                        alternates = fixtures.alternates(target, original_args, original_kw)
                    if (packed_args := next(alternates, None)) is None:
                        break
                    _restore(folder, files)
                else:
                    args, kw = fixtures.case(target, op_id, i)
                    packed_args = _relocate((args, kw), str(folder), _CASE_ROOT)
                    files = _files(folder)
                    check_file_inputs(target, args, kw, folder, files)
                packet = pickle.dumps((*packed_args, files), protocol=5)
            except Exception as exc:
                results.append((i, None, {"status": "fixture", "error": exception(exc, normalizer(root, folder))},
                                ({}, False, False)))
                continue
            if packet in packets:
                continue
            packets.add(packet)
            # ビルダーの共有配列は呼び出しから隔離する。Give the call fresh copies of the builder's inputs.
            args, kw, _ = pickle.loads(packet)
            args, kw = _relocate((args, kw), _CASE_ROOT, str(folder))
            metrics = measure(target, args, kw)
            nonempty = has_input(args, kw)
            result = _capture(target.fn, args, kw, f"{op_id}/{i}", root, folder, files)
            usable = result["status"] == "ok" and (
                not result["empty_answer"] or not nonempty or target.returns_nothing)
            results.append((i, packet, result, (metrics, nonempty, usable)))
            if usable and success is None:
                success = packet
    return results


def _replay(fn, op_id, packets, root, scratch):
    results = []
    for i, packet in packets:
        with _trial(scratch) as folder:
            args, kw, files = pickle.loads(packet)
            args, kw = _relocate((args, kw), _CASE_ROOT, str(folder))
            _restore(folder, files)
            results.append(_capture(fn, args, kw, f"{op_id}/{i}", root, folder, files))
    return results


def _restore(folder, files):
    for name, data in files.items():
        path = folder / name
        if data is None:
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def _worker(tree, scratch):
    # Python や C の標準出力をプロトコルと分ける。Keep native and Python stdout away from the protocol.
    output = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.path.insert(0, str(_ROOT))
    _guard(tree, scratch)
    # 両側で同じ比較器を使う。Load one version of the comparator in both workers.
    from tools import conv_answer_values
    from tools.conv_answer_fixtures import Fixtures, groups, inventory

    sys.path.insert(0, str(tree))
    sys.path.insert(1, str(tree / "tools"))
    import api
    import fullseye

    if Path(fullseye.__file__).resolve() != tree / "fullseye" / "__init__.py":
        raise ValueError(f"Expected Fullseye from {tree}, imported {fullseye.__file__}")
    if Path(api.__file__).resolve() != tree / "api.py":
        raise ValueError(f"Expected API from {tree}, imported {api.__file__}")
    try:
        import cv2
    except ImportError:
        pass
    else:
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
    targets = inventory()
    fixtures = None

    def send(message):
        pickle.dump(message, output, protocol=5)
        output.flush()

    send({name: (group, targets[name].out, targets[name].returns_nothing)
          for name, group in groups(targets).items()})
    while True:
        try:
            command, *args = pickle.load(sys.stdin.buffer)
        except EOFError:
            return
        with warnings.catch_warnings(), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            warnings.simplefilter("ignore")
            if command == "capture":
                op_id, = args
                if fixtures is None:
                    fixtures = Fixtures(targets)
                send(_call_cases(targets[op_id], op_id, fixtures, tree, scratch))
            elif command == "replay":
                target, op_id, packets = args
                send(_replay(targets[target].fn, op_id, packets, tree, scratch))


class Worker:
    """一つの木を独立したプロセスに置く。Keep each checkout in its own interpreter."""

    def __init__(self, tree, scratch):
        scratch.mkdir()
        env = os.environ.copy()
        for name in ("FULLSEYE_TID2013_DATA", "FULLSEYE_AIRHOCKEY_DATA", "FULLSEYE_DATA_DIR", "FULLSEYE_KENNEY_DIR",
                     "DISPLAY", "WAYLAND_DISPLAY"):
            env.pop(name, None)
        env.update(PYTHONPATH=str(tree), PYTHONUTF8="1", PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1",
                   CI="1", QT_QPA_PLATFORM="offscreen", FULLSEYE_NO_SHORTCUTS="1", FULLSEYE_SHOW="0",
                   MPLBACKEND="Agg", MPLCONFIGDIR=str(scratch / "mpl"), XDG_CACHE_HOME=str(scratch / "cache"),
                   TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch), TORCH_HOME=str(scratch / "torch"),
                   CUDA_VISIBLE_DEVICES="-1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   OPENCV_FOR_THREADS_NUM="1", **{f"{name}_NUM_THREADS": "1" for name in _THREAD_LIMITS})
        self.log = scratch / "worker.log"
        with self.log.open("wb") as errors:
            self.proc = subprocess.Popen(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(tree), str(scratch)],
                cwd=scratch, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0)
                               | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)),
            )
        self.queue = Queue()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            while True:
                self.queue.put((pickle.load(self.proc.stdout), None))
        except (EOFError, OSError, ValueError, pickle.UnpicklingError) as exc:
            self.queue.put((None, exc))

    def get(self, label):
        try:
            value, exc = self.queue.get(timeout=_CALL_TIMEOUT)
        except Empty as exc:
            raise RuntimeError(f"Worker timed out on {label}. See {self.log}") from exc
        if exc:
            tail = self.log.read_text(encoding="utf-8", errors="replace")[-3200:]
            raise RuntimeError(f"Worker stopped on {label}. See {self.log}\n{tail}") from exc
        return value

    def send(self, command, *args):
        pickle.dump((command, *args), self.proc.stdin, protocol=5)
        self.proc.stdin.flush()

    def ask(self, command, *args):
        self.send(command, *args)
        return self.get(args[0])

    def close(self):
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.reader.join(timeout=5)
        self.proc.stdout.close()


def _selection(shard):
    i, slash, n = shard.partition("/")
    if not slash or not i.isascii() or not i.isdecimal() or not n.isascii() or not n.isdecimal():
        raise argparse.ArgumentTypeError("Use a one-based shard such as 2/4")
    if not 1 <= int(i) <= int(n):
        raise argparse.ArgumentTypeError("Shard index must lie between 1 and the shard count")
    return int(i) - 1, int(n)


def _belongs(op_id, before, shard):
    group = before[op_id][0] if op_id in before else op_id
    return zlib.crc32(group.encode("utf-8")) % shard[1] == shard[0]


def _read_approvals(path):
    from json_strict import read_untrusted

    rows = read_untrusted(path, label="answer approval ledger")
    if not isinstance(rows, list):
        raise ValueError("Expected a list in the answer approval ledger")
    allowed = {"id", "reason", "version", "old_fingerprint", "new_fingerprint"}
    approvals = {}
    for row in rows:
        if (not isinstance(row, dict) or row.keys() != allowed
                or any(not isinstance(value, str) or not value.strip() for value in row.values())
                or row["id"] in approvals or row["old_fingerprint"] == row["new_fingerprint"]
                or not all(_FINGERPRINT.fullmatch(row[field]) for field in ("old_fingerprint", "new_fingerprint"))):
            raise ValueError(f"Invalid or duplicate answer approval row: {row!r}")
        approvals[row["id"]] = row
    return approvals


def _fingerprint(answers):
    # 同じ実行環境の正規化済み値を識別する。Identify normalized answers in the same runtime environment.
    return hashlib.sha256(pickle.dumps(answers, protocol=5)).hexdigest()


def _change(locations, old, new):
    return {"locations": locations, "old_fingerprint": _fingerprint(old), "new_fingerprint": _fingerprint(new)}


def _approve(changes, ledger, version):
    approved, unmatched = {}, {}
    for op_id, row in ledger.items():
        observed = changes.get(op_id)
        if row["version"] != version:
            unmatched[op_id] = f"Approval version {row['version']} differs from {version}"
        elif observed is None:
            unmatched[op_id] = "No answer change was detected"
        elif any(row[field] != observed[field] for field in ("old_fingerprint", "new_fingerprint")):
            unmatched[op_id] = "The observed fingerprints differ from the approval"
        else:
            approved[op_id] = row | {"locations": observed["locations"]}
    pending = {op_id: change["locations"] for op_id, change in changes.items() if op_id not in approved}
    return pending, approved, unmatched


def _empty_pair(before, after, nonempty, returns_nothing):
    return (nonempty and not returns_nothing
            and before.get("empty_answer") is not None and after.get("empty_answer") is not None)


def _floors(population):
    # 旧タグの出荷数にも同じ割合を適用し、切り上げる。Apply the measured rates to the base tag and round up.
    return {tier: (97 * covered * population.get(tier, 0) + 100 * shipped - 1) // (100 * shipped)
            for tier, (covered, shipped) in _REFERENCE_COVERAGE.items()}


def _finish_coverage(report, *, enforce_floors):
    by_tier = Counter(op_id.split(":", 1)[0] for op_id in report["covered"])
    floors = _floors(report["base_population"]) if enforce_floors else {}
    report.update(covered_by_tier=dict(by_tier), coverage_floor=floors,
                  shortfalls={key: floor for key, floor in floors.items() if by_tier[key] < floor})


def _compare(base, head, work, shard, only, progress):
    from tools.conv_answer_values import difference
    from tools.conv_fixture_audit import assess

    for tree in (base, head):
        if not (tree / "fullseye" / "__init__.py").is_file() or not (tree / "api.py").is_file():
            raise ValueError(f"Expected a Fullseye source tree at {tree}")
    version = tomllib.loads((head / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    ledger = _read_approvals(head / _APPROVALS)
    with ExitStack() as stack:
        old = Worker(base, work / "base")
        stack.callback(old.close)
        before = old.get("base inventory")
        new = Worker(head, work / "head")
        stack.callback(new.close)
        after = new.get("head inventory")
        selected = set(only) if only else before.keys() | after.keys()
        if missing := selected - (before.keys() | after.keys()):
            raise ValueError(f"Unknown IDs: {', '.join(sorted(missing))}")
        group_rows = defaultdict(list)
        changes, uncovered, covered, one_case, notices = {}, {}, {}, {}, {}
        audits = defaultdict(lambda: {"checked": 0, "failed": {}})
        counts, outcomes = Counter(), Counter()
        covered_targets = two_case_targets = 0
        for op_id in sorted(selected):
            if not _belongs(op_id, before, shard):
                continue
            counts[op_id.split(":", 1)[0]] += 1
            if op_id not in before:
                uncovered[op_id] = ["Absent in base tree"]
                notices[op_id] = "New in the head tree without release-answer coverage"
            elif op_id not in after:
                uncovered[op_id] = ["Missing from head tree"]
                changes[op_id] = _change(uncovered[op_id], ("present",), ("absent",))
            else:
                group_rows[before[op_id][0], after[op_id][0]].append(op_id)

        worklist = sorted(group_rows.items())
        if worklist:
            old.send("capture", worklist[0][0][0])
        for j, ((left, right), ids) in enumerate(worklist, 1):
            cases = old.get(left)
            # 片側の再生中に次の入力を作る。Overlap one base capture with the current head replay.
            if j < len(worklist):
                old.send("capture", worklist[j][0][0])
            packets = [(i, packet) for i, packet, _, _ in cases if packet is not None]
            answers = new.ask("replay", right, left, packets) if packets else []
            replayed = iter(answers)
            matches, changed, reasons = 0, [], []
            measurements = []
            label = before[left][1] in {"label", "labels", "labels1d", "labelimage", "labelvolume"}
            returns_nothing = before[left][2] and after[right][2]
            for i, packet, result, (metrics, nonempty, _) in cases:
                if packet is None:
                    outcomes["fixture_errors"] += 1
                    reasons.append(f"Case {i+1} fixture: {': '.join(result['error'])}")
                    continue
                compared = next(replayed)
                outcomes["calls_compared"] += 1
                if result["status"] == compared["status"] == "refused":
                    outcomes["refusal_pairs"] += 1
                if diff := difference(result, compared, exact=label):
                    details = f" {result.get('error', result['status'])} -> {compared.get('error', compared['status'])}" if (
                        result["status"] != compared["status"] or "error" in result or "error" in compared) else ""
                    changed.append(f"Case {i+1} {diff}{details}")
                usable = False
                if result["status"] == compared["status"] == "ok":
                    if _empty_pair(result, compared, nonempty, returns_nothing):
                        outcomes["empty_answer_pairs"] += 1
                        kinds = f"{result['empty_answer']} / {compared['empty_answer']}"
                        reasons.append(f"Case {i+1} paired empty answers for non-empty input ({kinds})")
                    else:
                        usable = True
                if usable:
                    matches += 1
                    outcomes["answer_pairs"] += 1
                else:
                    for side, answer in (("base", result), ("head", compared)):
                        if answer["status"] != "ok":
                            reason = answer.get("error", answer.get("fallbacks", ()))
                            reasons.append(f"Case {i+1} {side} {answer['status']}: {reason}")
                measurements.append((i + 1, metrics, usable))
            if matches:
                covered_targets += 1
            if matches >= 2:
                two_case_targets += 1
            if not reasons and matches < 2:
                reasons.append("Only one distinct synthetic setting was available" if matches else
                               "No distinct, successfully compared synthetic calls")
            if changed:
                changes.update(dict.fromkeys(ids, _change(changed,
                                                          [(i, result) for i, _, result, _ in cases],
                                                          list(zip((i for i, _ in packets), answers)))))
            for check, failures in assess(measurements, reasons).items():
                audits[check]["checked"] += len(ids)
                if failures:
                    audits[check]["failed"].update(dict.fromkeys(ids, failures))
            for op_id in ids:
                if matches:
                    covered[op_id] = matches
                    if matches == 1:
                        one_case[op_id] = reasons
                else:
                    uncovered[op_id] = reasons
            if progress and j % progress == 0:
                print(f"Compared {j}/{len(group_rows)} call targets through {left}", file=sys.stderr, flush=True)

    population = Counter(op_id.split(":", 1)[0] for op_id in before)
    relevant = {op_id: row for op_id, row in ledger.items()
                if (not only or op_id in selected) and _belongs(op_id, before, shard)}
    differences, approved, unmatched = _approve(changes, relevant, version)
    diagnostics = set(only) & uncovered.keys() if only else set()
    if only and not covered:
        diagnostics.update(only)
    report = {"shipped": dict(counts), "compared_targets": len(group_rows), "covered_targets": covered_targets,
              "two_case_targets": two_case_targets, "base_population": dict(population),
              "inventory_size": len(before.keys() | after.keys()), "outcomes": dict(outcomes),
              "covered": covered, "uncovered": uncovered, "one_successful_case": one_case,
              "notices": notices, "fixture_audit": dict(audits), "version": version,
              "changes": changes, "differences": differences, "approvals": approved, "unmatched_approvals": unmatched,
              "shard": [shard[0]+1, shard[1]], "requested_without_coverage": sorted(diagnostics),
              "requested_ids": sorted(only)}
    _finish_coverage(report, enforce_floors=not only and shard[1] == 1)
    return report


def _merge(paths):
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    identity = ("base_tag", "version", "inventory_size", "base_population")
    for path, report in zip(paths, reports):
        if report.get("error") or report.get("requested_ids") or not all(key in report for key in identity):
            raise ValueError(f"Incomplete answer shard {path}: {report.get('error', 'missing full-run metadata')}")
    expected = {key: reports[0][key] for key in identity}
    shards = sorted(r["shard"] for r in reports)
    if shards != [[i, len(reports)] for i in range(1, len(reports) + 1)] or any(
            any(report[k] != v for k, v in expected.items()) for report in reports):
        raise ValueError("Expected every shard exactly once for one release comparison")
    result = expected | {"shard": [1, 1], "requested_without_coverage": [], "requested_ids": []}
    for key in ("shipped", "outcomes"):
        counts = Counter()
        for report in reports:
            counts.update(report[key])
        result[key] = dict(counts)
    for key in ("compared_targets", "covered_targets", "two_case_targets"):
        result[key] = sum(report[key] for report in reports)
    for key in ("covered", "uncovered", "one_successful_case", "notices", "changes", "differences", "approvals",
                "unmatched_approvals"):
        result[key] = {op_id: row for report in reports for op_id, row in report[key].items()}
    if (result["covered"].keys() & result["uncovered"].keys()
            or len(result["covered"]) + len(result["uncovered"]) != result["inventory_size"]
            or sum(result["shipped"].values()) != result["inventory_size"]):
        raise ValueError("Answer shard IDs overlap or are missing")
    audits = defaultdict(lambda: {"checked": 0, "failed": {}})
    for report in reports:
        for name, row in report["fixture_audit"].items():
            audits[name]["checked"] += row["checked"]
            audits[name]["failed"].update(row["failed"])
    result["fixture_audit"] = dict(audits)
    _finish_coverage(result, enforce_floors=True)
    return result


def _write_report(path, report):
    body = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if path is None:
        print(body, end="")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", delete=False) as file:
            temporary = Path(file.name)
            file.write(body.encode("utf-8"))
        try:
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    """2 つの checkout を指定する。Run the release gate on two checkouts."""
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--worker"]:
        _worker(*(Path(value) for value in args[1:]))
        return 0
    parser = argparse.ArgumentParser(description="Compare answers on identical synthetic inputs in two trusted trees.")
    parser.add_argument("paths", type=Path, nargs="+", metavar="PATH", help="base and head trees, or reports with --merge")
    parser.add_argument("--report", type=Path, help="write the full report as JSON and remain quiet on a match")
    parser.add_argument("--base-tag", help="record the release tag used for the base tree")
    parser.add_argument("--merge", action="store_true", help="merge all shard reports and enforce the coverage floors")
    parser.add_argument("--work", type=Path, default=_ROOT / "_cx", help="parent for scratch output")
    parser.add_argument("--keep-work", action="store_true", help="keep scratch logs for diagnosis")
    parser.add_argument("--shard", type=_selection, default=(0, 1), metavar="INDEX/TOTAL",
                        help="run one deterministic portion of the target IDs")
    parser.add_argument("--id", action="append", default=[], help="compare only this ID for diagnosis, repeatable")
    parser.add_argument("--progress", type=int, default=0, metavar="N", help="report progress every N targets")
    start = time.perf_counter()
    try:
        opt = parser.parse_args(args)
    except SystemExit as exc:
        if exc.code:
            output = argparse.ArgumentParser(add_help=False)
            output.add_argument("--report", type=Path)
            if path := output.parse_known_args(args)[0].report:
                _write_report(path, {"error": "Invalid answer gate arguments"})
        raise
    try:
        if opt.merge:
            report = _merge(opt.paths)
        else:
            if len(opt.paths) != 2:
                raise ValueError("Specify a base tree and a head tree")
            base, head = (path.resolve() for path in opt.paths)
            opt.work.mkdir(parents=True, exist_ok=True)
            with ExitStack() as stack:
                work = Path(tempfile.mkdtemp(dir=opt.work.resolve(), prefix="conv-answers-")) if opt.keep_work else Path(
                    stack.enter_context(tempfile.TemporaryDirectory(dir=opt.work.resolve(), prefix="conv-answers-")))
                report = _compare(base, head, work, opt.shard, opt.id, opt.progress)
            report["base_tag"] = opt.base_tag
    except Exception as exc:
        _write_report(opt.report, {"error": str(exc), "base_tag": opt.base_tag, "shard": [opt.shard[0]+1, opt.shard[1]]})
        parser.exit(1, f"Answer gate failed: {exc}\n")
    report["elapsed_seconds"] = round(time.perf_counter() - start, 3)
    _write_report(opt.report, report)
    failed = (report["differences"] or report["shortfalls"] or report["unmatched_approvals"]
              or report["requested_without_coverage"])
    if failed:
        print(f"Answer gate differences: {len(report['differences'])}. Coverage shortfalls: {report['shortfalls']}.",
              file=sys.stderr)
        for name, locations in list(report["differences"].items())[:20]:
            print(f"{name} {', '.join(locations)}", file=sys.stderr)
        for name, reason in report["unmatched_approvals"].items():
            print(f"Unmatched approval for {name}: {reason}", file=sys.stderr)
        for name in report["requested_without_coverage"]:
            print(f"No answer coverage for {name}", file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
