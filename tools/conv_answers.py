"""リリース間の答えを同じ入力で照合する。Compare answers across two trusted source trees on identical inputs."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack, redirect_stderr, redirect_stdout
import ctypes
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
_RETRY_TIMEOUT = 2 * _CALL_TIMEOUT
_THREAD_LIMITS = ("OMP", "OPENBLAS", "MKL", "BLIS", "VECLIB_MAXIMUM", "NUMEXPR")
_APPROVALS = "tools/conv_answer_approvals.json"
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")
_MEASUREMENT = _ROOT / "tools" / "CONV_ANSWER_MEASUREMENT.md"
_TOO_SLOW = "not compared: too slow"
_VERSION_SHAPE = re.compile(
    r"[0-9]+\.[0-9]+\.[0-9]+(?:(?:a|b|rc)[0-9]+)?(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[a-z0-9]+(?:[.-][a-z0-9]+)*)?"
)
_RELEASE_SHAPES = {
    # 公開されるパッケージ版はリリースごとに変わる。The reported package version changes by design.
    ("api", "version"): _VERSION_SHAPE,
}


#: The fields that tell the result of ``create_ncc_model`` from any other dict. / 型板の辞書だけが持つ欄。
_TEMPLATE_FIELDS = {"template", "t0n", "norm", "template_scale", "template_scale_exp", "version"}


class OfflineBoundary(PermissionError):
    """比較用の作業領域外の入出力を拒む。Refuse IO outside the comparison workspace."""


class WorkerTimeout(TimeoutError):
    """ワーカーが期限内に応答しなかった。A worker missed its response deadline."""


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
    from tools.conv_answer_values import type_name

    name = getattr(fn, "__name__", "")
    shape = _RELEASE_SHAPES.get((getattr(fn, "__module__", ""), name))
    if shape and type(result) is str and shape.fullmatch(result):
        return ("release version", type_name(result))
    # 型板は作った版を記録する。その欄だけを除き、ほかの欄は比べる。
    # A template records the release that made it. Only that field is left out; the others are compared.
    if type(result) is dict and _TEMPLATE_FIELDS <= result.keys() and type(result["version"]) is str \
            and _VERSION_SHAPE.fullmatch(result["version"]):
        return {**result, "version": ("release version", type_name(result["version"]))}
    # 実測時間には決定値がない。値の型とフィールドの存在は比較する。
    # Keep the fields and their types for documented per-run wall-clock measurements.
    if name == "inspection_dataset" and isinstance(result, list):
        from ledger_contracts import VOLATILE_FIELDS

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
    for i in (*range(4), *fixtures.plain_cases(target)):
        if 2 <= i < 4 and (success is None or sum(metadata[2] for _, _, _, metadata in results) >= 2):
            continue
        with _trial(scratch) as folder:
            try:
                if i >= 4:
                    packed_args, files = fixtures.plain(target, i), _files(folder)
                elif i >= 2:
                    if alternates is None:
                        original_args, original_kw, files = pickle.loads(success)
                        alternates = fixtures.alternates(target, original_args, original_kw)
                    if (packed_args := next(alternates, None)) is None:
                        continue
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
        self.sent_at = time.monotonic()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            while True:
                value = pickle.load(self.proc.stdout)
                self.queue.put((time.monotonic(), value, None))
        except (EOFError, OSError, ValueError, pickle.UnpicklingError) as exc:
            self.queue.put((time.monotonic(), None, exc))

    def get(self, label, timeout=None):
        deadline = self.sent_at + (_CALL_TIMEOUT if timeout is None else timeout)
        try:
            received_at, value, exc = self.queue.get(timeout=max(0, deadline - time.monotonic()))
        except Empty as exc:
            self.proc.kill()
            raise WorkerTimeout(f"Worker timed out on {label}. See {self.log}") from exc
        if received_at > deadline:
            self.proc.kill()
            raise WorkerTimeout(f"Worker timed out on {label}. See {self.log}")
        if exc:
            tail = self.log.read_text(encoding="utf-8", errors="replace")[-3200:]
            raise RuntimeError(f"Worker stopped on {label}. See {self.log}\n{tail}") from exc
        return value

    def send(self, command, *args):
        self.sent_at = time.monotonic()
        pickle.dump((command, *args), self.proc.stdin, protocol=5)
        self.proc.stdin.flush()

    def ask(self, command, *args, timeout=None):
        self.send(command, *args)
        return self.get(args[0], timeout)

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
        # cases は任意。その番号の例だけを承認し、指紋もその例だけから取る。
        # Optional cases limit the approval to those case numbers, and the fingerprints cover only them.
        cases = row.get("cases", [1]) if isinstance(row, dict) else None
        if (not isinstance(row, dict) or row.keys() - {"cases"} != allowed
                or not isinstance(cases, list) or not cases or cases != sorted(set(cases))
                or any(type(case) is not int or case < 1 for case in cases)
                or any(not isinstance(value, str) or not value.strip() for key, value in row.items() if key != "cases")
                or row["id"] in approvals or row["old_fingerprint"] == row["new_fingerprint"]
                or not all(_FINGERPRINT.fullmatch(row[field]) for field in ("old_fingerprint", "new_fingerprint"))):
            raise ValueError(f"Invalid or duplicate answer approval row: {row!r}")
        approvals[row["id"]] = row
    return approvals


def _fingerprint(answers):
    # 同じ実行環境の正規化済み値を識別する。Identify normalized answers in the same runtime environment.
    # 同じ値なら、同じ物を指していてもいなくても同じ指紋にする(memo は共有の有無を記録する)。
    # Equal values get equal fingerprints whether or not they share objects; the memo would record the sharing.
    stream = io.BytesIO()
    pickler = pickle.Pickler(stream, protocol=5)
    pickler.fast = True
    pickler.dump(answers)
    return hashlib.sha256(stream.getvalue()).hexdigest()


def _change(locations, old, new, cases=()):
    change = {"locations": locations, "old_fingerprint": _fingerprint(old), "new_fingerprint": _fingerprint(new)}
    if cases:
        # 答えの同じ例は、CPU や部品の版で末尾の桁が動いても指紋に入れない。
        # Cases with the same answer stay out: their last digits depend on the processor and the package versions.
        change["cases"] = list(cases)
        for field, answers in (("old_cases_fingerprint", old), ("new_cases_fingerprint", new)):
            change[field] = _fingerprint([(i, answer) for i, answer in answers if i + 1 in cases])
    return change


def _approve(changes, ledger, version):
    approved, unmatched = {}, {}
    for op_id, row in ledger.items():
        observed = changes.get(op_id)
        if row["version"] != version:
            unmatched[op_id] = f"Approval version {row['version']} differs from {version}"
        elif observed is None:
            unmatched[op_id] = "No answer change was detected"
        elif "cases" in row and row["cases"] != observed.get("cases"):
            unmatched[op_id] = f"The changed cases {observed.get('cases')} differ from the approved {row['cases']}"
        elif any(row[field] != observed[field.replace("_fingerprint", "_cases_fingerprint") if "cases" in row else field]
                 for field in ("old_fingerprint", "new_fingerprint")):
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


def _open_worker(slot, tree, scratch, label):
    for suffix, timeout in (("", None), ("-inventory-retry", _RETRY_TIMEOUT)):
        worker = Worker(tree, scratch.with_name(scratch.name + suffix))
        try:
            inventory = worker.get(label, timeout)
        except BaseException as exc:
            worker.close()
            if not isinstance(exc, WorkerTimeout) or timeout is not None:
                raise
        else:
            slot.callback(worker.close)
            return worker, inventory


def _packets(cases):
    return [(i, packet) for i, packet, _, _ in cases if packet is not None]


def _solo_request(tree, scratch, timeout, *request):
    with ExitStack() as slot:
        worker, _ = _open_worker(slot, tree, scratch, f"{request[0]} retry inventory")
        return worker.ask(*request, timeout=timeout)


def _answer_pairs(base, head, work, base_slot, head_slot, old, new, worklist):
    delayed = []
    if worklist:
        old.send("capture", worklist[0][0][0])
    for index, ((left, right), ids) in enumerate(worklist, 1):
        if old is None:
            old, _ = _open_worker(base_slot, base, work / f"base-{index}", "base inventory")
            old.send("capture", left)
        try:
            cases = old.get(left)
        except WorkerTimeout:
            base_slot.close()
            old = None
            delayed.append((index, left, right, ids, None))
            continue
        packets = _packets(cases)
        if new is None and packets:
            new, _ = _open_worker(head_slot, head, work / f"head-{index}", "head inventory")
        # 片側の再生中に次の入力を作る。Overlap one base capture with the current head replay.
        if index < len(worklist):
            old.send("capture", worklist[index][0][0])
        try:
            answers = new.ask("replay", right, left, packets) if packets else []
        except WorkerTimeout:
            head_slot.close()
            new = None
            delayed.append((index, left, right, ids, cases))
        else:
            yield left, right, ids, cases, answers

    # 再試行時はワーカーを一つだけ動かす。Run deadline retries with one worker at a time.
    base_slot.close()
    head_slot.close()
    for index, left, right, ids, cases in delayed:
        try:
            replay_timeout = _RETRY_TIMEOUT
            if cases is None:
                cases = _solo_request(base, work / f"base-retry-{index}", _RETRY_TIMEOUT, "capture", left)
                replay_timeout = None
            answers = []
            if packets := _packets(cases):
                request = ("replay", right, left, packets)
                try:
                    answers = _solo_request(head, work / f"head-solo-{index}", replay_timeout, *request)
                except WorkerTimeout:
                    if replay_timeout is not None:
                        raise
                    answers = _solo_request(head, work / f"head-retry-{index}", _RETRY_TIMEOUT, *request)
        except WorkerTimeout:
            cases, answers = None, None
        yield left, right, ids, cases, answers


def _compare(base, head, work, shard, only, progress):
    from tools.conv_answer_values import difference
    from tools.conv_fixture_audit import assess

    for tree in (base, head):
        if not (tree / "fullseye" / "__init__.py").is_file() or not (tree / "api.py").is_file():
            raise ValueError(f"Expected a Fullseye source tree at {tree}")
    version = tomllib.loads((head / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    ledger = _read_approvals(head / _APPROVALS)
    with ExitStack() as base_slot, ExitStack() as head_slot:
        old, before = _open_worker(base_slot, base, work / "base", "base inventory")
        new, after = _open_worker(head_slot, head, work / "head", "head inventory")
        selected = set(only) if only else before.keys() | after.keys()
        if missing := selected - (before.keys() | after.keys()):
            raise ValueError(f"Unknown IDs: {', '.join(sorted(missing))}")
        group_rows = defaultdict(list)
        changes, uncovered, covered, one_case, notices = {}, {}, {}, {}, {}
        not_compared = {}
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

        pairs = _answer_pairs(base, head, work, base_slot, head_slot, old, new, sorted(group_rows.items()))
        for j, (left, right, ids, cases, answers) in enumerate(pairs, 1):
            if cases is None:
                not_compared.update(dict.fromkeys(ids, "too slow"))
                uncovered.update({op_id: [_TOO_SLOW] for op_id in ids})
                outcomes["timed_out_targets"] += 1
                continue
            packets = _packets(cases)
            replayed = iter(answers)
            matches, changed, changed_cases, reasons = 0, [], [], []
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
                    changed_cases.append(i + 1)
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
                                                          list(zip((i for i, _ in packets), answers)),
                                                          changed_cases)))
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
                if op_id not in not_compared and (not only or op_id in selected) and _belongs(op_id, before, shard)}
    differences, approved, unmatched = _approve(changes, relevant, version)
    diagnostics = (set(only) & uncovered.keys()) - not_compared.keys()
    if only and not covered:
        diagnostics.update(set(only) - not_compared.keys())
    report = {"shipped": dict(counts), "compared_targets": len(group_rows) - outcomes.get("timed_out_targets", 0),
              "covered_targets": covered_targets,
              "two_case_targets": two_case_targets, "base_population": dict(population),
              "inventory_size": len(before.keys() | after.keys()), "outcomes": dict(outcomes),
              "covered": covered, "uncovered": uncovered, "one_successful_case": one_case,
              "notices": notices, "not_compared": not_compared, "fixture_audit": dict(audits), "version": version,
              "changes": changes, "differences": differences, "approvals": approved, "unmatched_approvals": unmatched,
              "shard": [shard[0]+1, shard[1]], "requested_without_coverage": sorted(diagnostics),
              "requested_ids": sorted(only)}
    _finish_coverage(report, enforce_floors=not only and shard[1] == 1)
    return report


def _merge(paths):
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    identity = ("base_tag", "base_commit", "head_commit", "head_clean", "version", "inventory_size", "base_population")
    for path, report in zip(paths, reports):
        if report.get("self_check"):
            raise ValueError(f"Self-check report cannot be merged as release evidence: {path}")
        if report.get("error") or report.get("requested_ids") or not all(key in report for key in identity):
            raise ValueError(f"Incomplete answer shard {path}: {report.get('error', 'missing full-run metadata')}")
    expected = {key: reports[0][key] for key in identity}
    shards = sorted(r["shard"] for r in reports)
    if shards != [[i, len(reports)] for i in range(1, len(reports) + 1)] or any(
            any(report[k] != v for k, v in expected.items()) for report in reports):
        raise ValueError("Expected every shard exactly once for one release comparison")
    result = expected | {"shard": [1, 1], "requested_without_coverage": [], "requested_ids": [], "self_check": False}
    for key in ("shipped", "outcomes"):
        counts = Counter()
        for report in reports:
            counts.update(report[key])
        result[key] = dict(counts)
    for key in ("compared_targets", "covered_targets", "two_case_targets"):
        result[key] = sum(report[key] for report in reports)
    for key in ("covered", "uncovered", "one_successful_case", "notices", "changes", "differences", "approvals",
                 "unmatched_approvals", "not_compared"):
        result[key] = {op_id: row for report in reports for op_id, row in report[key].items()}
    result["previously_covered_timeouts"] = sorted({op_id for report in reports
                                                   for op_id in report.get("previously_covered_timeouts", [])})
    result["previous_coverage_checked"] = all(report.get("previous_coverage_checked", False) for report in reports)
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


def _git(tree, *args):
    env = os.environ.copy()
    for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(name, None)
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "protocol.allow=never", "-C", str(tree), *args],
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), capture_output=True, check=False,
    )


def _revision(tree, ref="HEAD"):
    if not (tree / ".git").exists():
        return None
    result = _git(tree, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    return result.stdout.decode("ascii").strip() if result.returncode == 0 else None


def _git_output(tree, *args):
    result = _git(tree, *args)
    if result.returncode:
        raise ValueError(f"Cannot inspect Git tree {tree}: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def _untracked(tree):
    return tuple(name for name in _git_output(tree, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
                 if name)


def _delta(tree, commit, *options):
    return _git_output(tree, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", *options, commit, "--")


def _same_content(base, head, commit):
    if _delta(base, commit, "--binary") != _delta(head, commit, "--binary"):
        return False
    names = _untracked(base)
    if names != _untracked(head):
        return False
    for name in names:
        left, right = base / os.fsdecode(name), head / os.fsdecode(name)
        if left.is_symlink() or right.is_symlink():
            if not (left.is_symlink() and right.is_symlink() and left.readlink() == right.readlink()):
                return False
        elif left.read_bytes() != right.read_bytes():
            return False
    return True


def _identify_trees(base, head, base_tag, self_check):
    if base == head and not self_check:
        raise ValueError("Base and head resolve to the same tree. Use --self-check for diagnostics.")
    base_commit, head_commit = _revision(base), _revision(head)
    if not self_check and base_commit and base_commit == head_commit and _same_content(base, head, base_commit):
        raise ValueError("Base and head have the same commit and content. Use --self-check for diagnostics.")
    if base_tag is not None:
        if not (tag_commit := _revision(base, f"refs/tags/{base_tag}")):
            raise ValueError(f"Base tag {base_tag!r} does not exist in the base checkout")
        # 省略された追跡ファイルも検出する。Detect tracked files hidden from Git's worktree comparison.
        flagged = any(row[:1] == b"S" or row[:1].islower()
                      for row in _git_output(base, "ls-files", "-v", "-z").split(b"\0"))
        if flagged or _delta(base, tag_commit, "--name-only") or _untracked(base):
            raise ValueError(f"Base tree content does not match tag {base_tag!r}")
        base_commit = tag_commit
    head_clean = bool(head_commit and not _git_output(head, "status", "--porcelain", "--untracked-files=all"))
    return {"base_tag": base_tag, "base_commit": base_commit, "head_commit": head_commit,
            "head_clean": head_clean, "self_check": self_check}


def _previous_coverage(path, report):
    previous = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(previous, dict) or previous.get("self_check") or previous.get("release_evidence") is not True
            or previous.get("shard") != [1, 1] or not report["base_tag"] or not report["base_commit"]
            or previous.get("head_commit") != report["base_commit"] or not isinstance(previous.get("covered"), dict)):
        raise ValueError(f"Expected a complete release evidence report for base tag {report['base_tag']!r}: {path}")
    return previous["covered"].keys()


def _blas_cores():
    """The kernels that the OpenBLAS copies of NumPy and SciPy chose in this process, by file name."""
    import numpy
    import scipy.linalg  # noqa: F401 - loads the second copy

    cores = {}
    for package in ("numpy", "scipy"):
        folder = Path(numpy.__file__).resolve().parents[1] / f"{package}.libs"
        for library in sorted(folder.glob("*openblas*")):
            handle = ctypes.CDLL(str(library))
            for name in ("scipy_openblas_get_corename64_", "scipy_openblas_get_corename", "openblas_get_corename64_",
                         "openblas_get_corename"):
                if (function := getattr(handle, name, None)) is not None:
                    function.restype = ctypes.c_char_p
                    cores[library.name] = function().decode()
                    break
    return cores


def _cpu_features():
    """The variants of its loops that NumPy may choose in this process.

    A feature that is switched off by itself leaves its parts on (AVX2 without X86_V3), so only the variants count.
    """
    from numpy._core._multiarray_umath import __cpu_dispatch__, __cpu_features__

    return {name for name in __cpu_dispatch__ if __cpu_features__.get(name)}


def _require_kernels(core, cores, features):
    """固定した計算部品で動いていることを確かめる。Refuse to compare unless the pinned kernels are really in use."""
    print(f"Kernels of the answer gate: OpenBLAS {cores}; NumPy {' '.join(sorted(features)) or 'baseline'}", file=sys.stderr, flush=True)
    problems = []
    if len(cores) < 2:
        problems.append(f"expected the OpenBLAS of NumPy and of SciPy, found {len(cores)}")
    problems += [f"{name} runs {used}" for name, used in cores.items() if used.lower() != core.lower()]
    if not features & {"AVX2", "X86_V3"}:
        problems.append("this processor or NumPy lacks AVX2")
    if wide := sorted(name for name in features if name.startswith("AVX512") or name == "X86_V4"):
        problems.append(f"NumPy still uses {' '.join(wide)}")
    if problems:
        raise ValueError(f"The kernels could not be fixed to {core}: {'; '.join(problems)}")


def _c_library():
    """(name and version of the C library, name of the processor). Its sin, exp and pow give the last digit of many answers."""
    import platform

    name, version = platform.libc_ver()
    try:
        processor = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
                         if line.startswith("model name"))
    except (OSError, StopIteration):
        processor = platform.processor()
    return f"{name}-{version}" if name else "unknown", processor or "unknown"


def _require_libc(wanted, used, processor):
    """承認の指紋を作った時と同じ libm で動いていることを確かめる。Refuse to compare with another version of the C library."""
    print(f"C library of the answer gate: {used}; processor {processor}", file=sys.stderr, flush=True)
    if used != wanted:
        raise ValueError(f"The approvals were made with {wanted}, this is {used}: other mathematical functions change last digits")


def _measurement():
    document = _MEASUREMENT.read_text(encoding="utf-8")
    return json.loads(document.split("```json\n", 1)[1].split("\n```", 1)[0])


def _strength_text(measurement):
    low, high = measurement["interval_percent"]
    return (f"Independent grading caught {measurement['caught']} of {measurement['drawn']} newly drawn single slips "
            f"({measurement['detected_percent']}%, {measurement['confidence_percent']}% interval {low} to {high}%). "
            f"{measurement['limitation']}")


def _write_report(path, report, measurement):
    body = json.dumps({"measured_strength": measurement, "release_evidence": False} | report,
                      indent=2, sort_keys=True) + "\n"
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
    measurement = _measurement()
    strength = _strength_text(measurement)
    parser = argparse.ArgumentParser(description="Compare answers on identical synthetic inputs in two trusted trees.",
                                     epilog=strength)
    parser.add_argument("paths", type=Path, nargs="+", metavar="PATH", help="base and head trees, or reports with --merge")
    parser.add_argument("--report", type=Path, help="write the full JSON report to a file")
    parser.add_argument("--base-tag", help="verify the base tree against this Git tag")
    parser.add_argument("--self-check", action="store_true", help="allow a same-tree diagnostic without release evidence")
    parser.add_argument("--previous-report", type=Path, help="complete answer report for the previous release")
    parser.add_argument("--merge", action="store_true", help="merge all shard reports and enforce the coverage floors")
    parser.add_argument("--work", type=Path, default=_ROOT / "_cx", help="parent for scratch output")
    parser.add_argument("--keep-work", action="store_true", help="keep scratch logs for diagnosis")
    parser.add_argument("--shard", type=_selection, default=(0, 1), metavar="INDEX/TOTAL",
                        help="run one deterministic portion of the target IDs")
    parser.add_argument("--id", action="append", default=[], help="compare only this ID for diagnosis, repeatable")
    parser.add_argument("--require-kernels", metavar="CORE",
                        help="stop unless OpenBLAS runs the kernels of this core and NumPy uses AVX2 without AVX-512")
    parser.add_argument("--require-libc", metavar="NAME-VERSION", help="stop unless this is the C library, for example glibc-2.39")
    parser.add_argument("--progress", type=int, default=0, metavar="N", help="report progress every N targets")
    start = time.perf_counter()
    try:
        opt = parser.parse_args(args)
    except SystemExit as exc:
        if exc.code:
            output = argparse.ArgumentParser(add_help=False)
            output.add_argument("--report", type=Path)
            if path := output.parse_known_args(args)[0].report:
                _write_report(path, {"error": "Invalid answer gate arguments"}, measurement)
        raise
    try:
        if opt.merge:
            if opt.self_check or opt.base_tag is not None:
                raise ValueError("--self-check and --base-tag apply only when comparing source trees")
            report = _merge(opt.paths)
        else:
            if len(opt.paths) != 2:
                raise ValueError("Specify a base tree and a head tree")
            if opt.require_kernels:
                _require_kernels(opt.require_kernels, _blas_cores(), _cpu_features())
            if opt.require_libc:
                _require_libc(opt.require_libc, *_c_library())
            base, head = (path.resolve() for path in opt.paths)
            identity = _identify_trees(base, head, opt.base_tag, opt.self_check)
            opt.work.mkdir(parents=True, exist_ok=True)
            with ExitStack() as stack:
                work = Path(tempfile.mkdtemp(dir=opt.work.resolve(), prefix="conv-answers-")) if opt.keep_work else Path(
                    stack.enter_context(tempfile.TemporaryDirectory(dir=opt.work.resolve(), prefix="conv-answers-")))
                report = _compare(base, head, work, opt.shard, opt.id, opt.progress)
            report.update(identity)
        prior_timeouts = set(report.get("previously_covered_timeouts", []))
        if opt.previous_report:
            prior_timeouts.update(report["not_compared"].keys() & _previous_coverage(opt.previous_report, report))
        report["previously_covered_timeouts"] = sorted(prior_timeouts)
        report["previous_coverage_checked"] = bool(opt.previous_report or report.get("previous_coverage_checked"))
    except Exception as exc:
        _write_report(opt.report, {"error": str(exc), "base_tag": opt.base_tag, "self_check": opt.self_check,
                                   "shard": [opt.shard[0]+1, opt.shard[1]]}, measurement)
        parser.exit(1, f"Answer gate failed: {exc}\n{strength}\n")
    report["elapsed_seconds"] = round(time.perf_counter() - start, 3)
    failed = (report["differences"] or report["shortfalls"] or report["unmatched_approvals"]
              or report["requested_without_coverage"] or report["previously_covered_timeouts"])
    report["release_evidence"] = bool(not failed and not report["self_check"] and report["base_tag"]
                                      and report["head_clean"] and report["head_commit"]
                                      and report["shard"] == [1, 1] and not report["requested_ids"])
    _write_report(opt.report, report, measurement)
    print(strength, file=sys.stderr)
    if report["self_check"]:
        print("Self-check only. Ineligible as release evidence.", file=sys.stderr)
    for name in report["not_compared"]:
        prior = " (covered in the previous release)" if name in prior_timeouts else ""
        print(f"{name}: {_TOO_SLOW}{prior}", file=sys.stderr)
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
