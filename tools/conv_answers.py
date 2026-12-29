"""リリース間の答えを同じ入力で照合する。Compare answers across two trusted source trees on identical inputs."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import pickle
from queue import Empty, Queue
import subprocess
import sys
import tempfile
from threading import Thread
import time
import warnings
import zlib


_ROOT = Path(__file__).resolve().parents[1]
_FLOORS = {"registry": 925, "ledger": 2950, "realrun": 230, "algo": 39, "nary": 17, "fslib": 12,
           "public": 6900}
_CALL_TIMEOUT = 120
_THREAD_LIMITS = ("OMP", "OPENBLAS", "MKL", "BLIS", "VECLIB_MAXIMUM", "NUMEXPR")


class OfflineBoundary(PermissionError):
    """比較用の作業領域外の入出力を拒む。Refuse IO outside the comparison workspace."""


def _guard(root, scratch):
    # 1.4.0 の比較器と同じく、外部サービスやユーザー設定に依存させない。
    # Keep the 1.4.0 comparator's offline and scratch-only execution boundary.
    reads = tuple(map(os.path.normcase, map(str, (root, scratch, _ROOT, sys.prefix, sys.base_prefix))))
    writable = (os.path.normcase(str(scratch)),)
    devices = {"nul", "/dev/null", "/dev/urandom"}

    def path(value, writing=False):
        if not isinstance(value, (str, bytes, os.PathLike)):
            return
        raw = os.fsdecode(value)
        if raw.startswith(("\\\\", "//", "\\??\\")):
            raise OfflineBoundary("Network or device path blocked")
        if raw.lower() in devices:
            return
        resolved = os.path.normcase(os.path.abspath(raw))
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
            path(value)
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
    if type(value) is str:
        return target + value[len(source):] if value == source or value.startswith(source + os.sep) else value
    if isinstance(value, Path):
        return type(value)(_relocate(str(value), source, target))
    if type(value) is dict:
        return {key: _relocate(entry, source, target) for key, entry in value.items()}
    if type(value) in (list, tuple):
        return type(value)(_relocate(entry, source, target) for entry in value)
    return value


def _sample_value(fn, result):
    from ledger_contracts import VOLATILE_FIELDS
    from conv_answer_values import type_name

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
    from conv_answer_fixtures import seed
    from conv_answer_values import exception, normalizer, snapshot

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
        return {"status": "fallback" if fallbacks else "ok", "value": snapshot(_sample_value(fn, value), text),
                "fallbacks": fallbacks, "files": {path: data for path, data in final.items()
                                                  if path not in initial or data != initial[path]},
                "deleted_files": sorted(initial.keys() - final.keys())}
    except (TypeError, ValueError, OSError, RecursionError) as exc:
        return {"status": "snapshot", "error": exception(exc, text)}


def _call_cases(target, op_id, fixtures, root, scratch):
    from conv_answer_values import exception, normalizer

    results = []
    packets = set()
    success = None
    for i in range(3):
        if i == 2 and (success is None or sum(row["status"] == "ok" for _, _, row in results) >= 2):
            break
        with _trial(scratch) as folder:
            try:
                if i == 2:
                    original_args, original_kw, files = pickle.loads(success)
                    alternate = fixtures.alternate(target, original_args, original_kw)
                    if alternate is None:
                        break
                    packed_args = alternate
                    _restore(folder, files)
                else:
                    args, kw = fixtures.case(target, op_id, i)
                    files = _files(folder)
                    packed_args = _relocate((args, kw), str(folder), _CASE_ROOT)
                packet = pickle.dumps((*packed_args, files), protocol=5)
            except Exception as exc:
                results.append((i, None, {"status": "fixture", "error": exception(exc, normalizer(root, folder))}))
                continue
            if packet in packets:
                continue
            packets.add(packet)
            # ビルダーの共有配列は呼び出しから隔離する。Give the call fresh copies of the builder's inputs.
            args, kw, _ = pickle.loads(packet)
            args, kw = _relocate((args, kw), _CASE_ROOT, str(folder))
            result = _capture(target.fn, args, kw, f"{op_id}/{i}", root, folder, files)
            results.append((i, packet, result))
            if result["status"] == "ok" and success is None:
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
    sys.path.insert(0, str(tree / "tools"))
    sys.path.insert(0, str(tree))
    sys.path.append(str(_ROOT))
    _guard(tree, scratch)
    import api
    import fullseye
    from conv_answer_fixtures import Fixtures, groups, inventory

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

    send({name: (group, targets[name].out) for name, group in groups(targets).items()})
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
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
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

    def ask(self, command, *args):
        pickle.dump((command, *args), self.proc.stdin, protocol=5)
        self.proc.stdin.flush()
        return self.get(args[0])

    def close(self):
        self.proc.stdin.close()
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


def _compare(base, head, work, shard, only, progress):
    from tools.conv_answer_values import difference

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
        differences, uncovered, covered, one_case = {}, {}, {}, {}
        counts, outcomes = Counter(), Counter()
        covered_targets = 0
        for op_id in sorted(selected):
            source = before.get(op_id, (op_id, ""))[0]
            if zlib.crc32(source.encode("utf-8")) % shard[1] != shard[0]:
                continue
            counts[op_id.split(":", 1)[0]] += 1
            if op_id not in before:
                uncovered[op_id] = ["Absent in base tree"]
            elif op_id not in after:
                differences[op_id] = ["Missing from head tree"]
                uncovered[op_id] = differences[op_id]
            else:
                group_rows[source, after[op_id][0]].append(op_id)

        for j, ((left, right), ids) in enumerate(sorted(group_rows.items()), 1):
            cases = old.ask("capture", left)
            packets = [(i, packet) for i, packet, _ in cases if packet is not None]
            answers = iter(new.ask("replay", right, left, packets) if packets else ())
            matches, changed, reasons = 0, [], []
            label = before[left][1] in {"label", "labels", "labels1d", "labelimage", "labelvolume"}
            for i, packet, result in cases:
                if packet is None:
                    outcomes["fixture_errors"] += 1
                    reasons.append(f"Case {i+1} fixture: {': '.join(result['error'])}")
                    continue
                compared = next(answers)
                outcomes["calls_compared"] += 1
                if result["status"] == compared["status"] == "refused":
                    outcomes["refusal_pairs"] += 1
                if diff := difference(result, compared, exact=label):
                    details = f" {result.get('error', result['status'])} -> {compared.get('error', compared['status'])}" if (
                        result["status"] != compared["status"] or "error" in result or "error" in compared) else ""
                    changed.append(f"Case {i+1} {diff}{details}")
                if result["status"] == compared["status"] == "ok":
                    matches += 1
                    outcomes["answer_pairs"] += 1
                elif result["status"] != "ok":
                    reason = result.get("error", result.get("fallbacks", ()))
                    reasons.append(f"Case {i+1} {result['status']}: {reason}")
            if matches:
                covered_targets += 1
            if not reasons and matches < 2:
                reasons.append("Only one distinct synthetic setting was available" if matches else
                               "No distinct, successfully compared synthetic calls")
            for op_id in ids:
                if changed:
                    differences[op_id] = changed
                if matches:
                    covered[op_id] = matches
                    if matches == 1:
                        one_case[op_id] = reasons
                else:
                    uncovered[op_id] = reasons
            if progress and j % progress == 0:
                print(f"Compared {j}/{len(group_rows)} call targets through {left}", file=sys.stderr, flush=True)

    by_tier = Counter(op_id.split(":", 1)[0] for op_id in covered)
    population = Counter(op_id.split(":", 1)[0] for op_id in before)
    floors = {} if only else {key: bound if shard[1] == 1 else (bound * counts[key]) // max(1, population[key])
                              for key, bound in _FLOORS.items()}
    short = {key: minimum for key, minimum in floors.items() if by_tier[key] < minimum}
    return {"shipped": dict(counts), "compared_targets": len(group_rows), "covered_targets": covered_targets,
            "covered_by_tier": dict(by_tier), "outcomes": dict(outcomes),
            "coverage_floor": floors, "shortfalls": short, "covered": covered, "uncovered": uncovered,
            "one_successful_case": one_case,
            "differences": differences, "shard": [shard[0]+1, shard[1]]}


def main(argv=None):
    """2 つの checkout を指定する。Run the release gate on two checkouts."""
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--worker"]:
        _worker(*(Path(value) for value in args[1:]))
        return 0
    parser = argparse.ArgumentParser(description="Compare answers on identical synthetic inputs in two trusted trees.")
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    parser.add_argument("--report", type=Path, help="write the full report as JSON and remain quiet on a match")
    parser.add_argument("--work", type=Path, default=_ROOT / "_cx", help="parent for scratch output")
    parser.add_argument("--keep-work", action="store_true", help="keep scratch logs for diagnosis")
    parser.add_argument("--shard", type=_selection, default=(0, 1), metavar="INDEX/TOTAL",
                        help="run one deterministic portion of the target IDs")
    parser.add_argument("--id", action="append", default=[], help="compare only this ID for diagnosis, repeatable")
    parser.add_argument("--progress", type=int, default=0, metavar="N", help="report progress every N targets")
    opt = parser.parse_args(args)
    base, head = opt.base.resolve(), opt.head.resolve()
    opt.work.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    try:
        with ExitStack() as stack:
            work = Path(tempfile.mkdtemp(dir=opt.work.resolve(), prefix="conv-answers-")) if opt.keep_work else Path(
                stack.enter_context(tempfile.TemporaryDirectory(dir=opt.work.resolve(), prefix="conv-answers-")))
            report = _compare(base, head, work, opt.shard, opt.id, opt.progress)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Answer gate failed: {exc}\n")
    report["elapsed_seconds"] = round(time.perf_counter() - start, 3)
    if opt.report:
        opt.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    failed = report["differences"] or report["shortfalls"]
    if failed:
        print(f"Answer gate differences: {len(report['differences'])}. Coverage shortfalls: {report['shortfalls']}.",
              file=sys.stderr)
        for name, locations in list(report["differences"].items())[:20]:
            print(f"{name} {', '.join(locations)}", file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
