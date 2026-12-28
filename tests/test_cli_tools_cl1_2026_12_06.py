"""CL1 CLI/report regression coverage.

These tests keep every installer and output path inside ``tmp_path``.  They cover both
the rejected input and the nearby, previously supported input for each fix.
"""

import json
import os
import stat
import subprocess
from pathlib import Path

import numpy as np
import pytest

import defs_io
import realdata
from fullseye import rag_setup
from fullseye import setup_cmd
from fullseye import validation_kit
from fullseye.evaluation.manifest import summarize_video_frames, write_manifest
from fullseye.golden import compare_to_golden, golden_measure, golden_spec
from fullseye.inspect_batch import inspect_batch
from fullseye.jsonio import from_json_lines, save_json, to_json_lines
from fullseye.mcp.tasks import TaskStore
from fullseye.opsearch import required_inputs


def _repo() -> Path:
    return rag_setup.find_repo()


@pytest.mark.parametrize("kind", ["extra-file", "edited-skill", "no-skill-md"])
def test_rag_cli_uninstall_backs_up_uncertain_content(tmp_path, kind):
    target = tmp_path / kind / "skills"
    dest = target / rag_setup.SKILL_NAME
    if kind == "no-skill-md":
        dest.mkdir(parents=True)
        (dest / "user_notes.md").write_text("precious", encoding="utf-8")
    else:
        rag_setup.install(target, repo=_repo(), _auto_repo=False)
        if kind == "extra-file":
            (dest / "user_notes.md").write_text("precious", encoding="utf-8")
        else:
            (dest / "SKILL.md").write_text(
                (dest / "SKILL.md").read_text(encoding="utf-8") + "\nUSER EDIT\n",
                encoding="utf-8")
    original = {p.relative_to(dest): p.read_bytes() for p in dest.rglob("*") if p.is_file()}

    assert rag_setup.main(["--uninstall", "--target", str(target)]) == 0
    assert not dest.exists()
    backups = list((target.parent / "fullseye-skill-backups").glob("fullseye-ops-*"))
    assert len(backups) == 1
    assert {p.relative_to(backups[0]): p.read_bytes() for p in backups[0].rglob("*") if p.is_file()} == original
    assert not list(target.glob("fullseye-ops.bak-*"))


def test_rag_cli_uninstall_backup_failure_is_fail_closed(tmp_path, monkeypatch):
    target = tmp_path / "skills"
    dest = target / rag_setup.SKILL_NAME
    dest.mkdir(parents=True)
    (dest / "user_notes.md").write_text("precious", encoding="utf-8")
    forgotten = []
    from fullseye import shortcuts
    monkeypatch.setattr(shortcuts, "ledger_forget", lambda *args: forgotten.append(args))
    monkeypatch.setattr(rag_setup.shutil, "copytree",
                        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("backup failed")))

    assert rag_setup.main(["--uninstall", "--target", str(target)]) != 0
    assert dest.exists()
    assert not forgotten


def test_rag_cli_uninstall_fresh_install_does_not_create_backup(tmp_path):
    target = tmp_path / "skills"
    rag_setup.install(target, repo=_repo(), _auto_repo=False)
    assert rag_setup.main(["--uninstall", "--target", str(target)]) == 0
    assert not (target.parent / "fullseye-skill-backups").exists()


def test_rag_uninstall_link_only_removes_link(tmp_path):
    target = tmp_path / "skills"
    external = tmp_path / "external"
    external.mkdir()
    (external / "SKILL.md").write_text("external", encoding="utf-8")
    target.mkdir()
    try:
        os.symlink(external, target / rag_setup.SKILL_NAME, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable")
    assert rag_setup.main(["--uninstall", "--target", str(target)]) == 0
    assert external.exists() and (external / "SKILL.md").read_text(encoding="utf-8") == "external"


@pytest.mark.parametrize("broken", [False, True])
def test_rag_install_refuses_destination_symlink(tmp_path, broken, capsys):
    target = tmp_path / "skills"
    target.mkdir()
    external = tmp_path / "external"
    if not broken:
        external.mkdir()
        (external / "SKILL.md").write_text("do not touch", encoding="utf-8")
        link_target = external
    else:
        link_target = tmp_path / "missing"
    try:
        os.symlink(link_target, target / rag_setup.SKILL_NAME, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable")
    assert rag_setup.main(["--target", str(target)]) != 0
    assert "link" in capsys.readouterr().err
    if not broken:
        assert (external / "SKILL.md").read_text(encoding="utf-8") == "do not touch"
    assert not list(target.glob("fullseye-ops.bak-*"))


def test_rag_install_refuses_destination_junction(tmp_path, capsys):
    if os.name != "nt":
        pytest.skip("Windows junctions are unavailable")
    target = tmp_path / "skills"
    target.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    (external / "SKILL.md").write_text("do not touch", encoding="utf-8")
    destination = target / rag_setup.SKILL_NAME
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(destination), str(external)],
                            capture_output=True, text=True)
    if result.returncode:
        pytest.skip("directory junctions are unavailable")
    assert rag_setup.main(["--target", str(target)]) != 0
    assert "link" in capsys.readouterr().err
    assert (external / "SKILL.md").read_text(encoding="utf-8") == "do not touch"
    assert not list(target.glob("fullseye-ops.bak-*"))


def test_update_fullseye_skips_linked_skill(tmp_path, monkeypatch):
    from tools import update_fullseye

    external = tmp_path / "external"
    external.mkdir()
    (external / "SKILL.md").write_text("do not touch", encoding="utf-8")
    target = tmp_path / "skills"
    target.mkdir()
    try:
        os.symlink(external, target / rag_setup.SKILL_NAME, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable")
    monkeypatch.setattr(update_fullseye.rag, "default_target", lambda: target)
    result = update_fullseye.update_rag_skill(check=False)
    assert "skipped" in result and "link" in result
    assert (external / "SKILL.md").read_text(encoding="utf-8") == "do not touch"


def test_rag_install_allows_linked_ancestor(tmp_path):
    real_parent = tmp_path / "real-parent"
    real_parent.mkdir()
    linked_parent = tmp_path / "linked-parent"
    try:
        os.symlink(real_parent, linked_parent, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable")
    dest = rag_setup.install(linked_parent / "skills", repo=_repo(), _auto_repo=False)
    assert (dest / "SKILL.md").is_file()


def test_install_link_classifier_only_rejects_link_reparse_tags(monkeypatch, tmp_path):
    class FakeStat:
        st_reparse_tag = 0xA0000003

    monkeypatch.setattr(Path, "is_symlink", lambda self: False)
    monkeypatch.setattr(rag_setup.os, "lstat", lambda path: FakeStat())
    assert rag_setup._is_install_link(tmp_path / "mount-point")
    FakeStat.st_reparse_tag = 0xA000000C
    assert rag_setup._is_install_link(tmp_path / "symlink-tag")
    FakeStat.st_reparse_tag = 0x9000001A       # OneDrive/cloud reparse point
    assert not rag_setup._is_install_link(tmp_path / "cloud-placeholder")


def test_rag_install_manifest_failure_cleans_new_and_preserves_existing(tmp_path, monkeypatch, capsys):
    target = tmp_path / "skills"
    original_write_output = defs_io.write_output

    def fail_manifest(path, writer, **kwargs):
        if Path(path).name == rag_setup.MANIFEST_NAME:
            raise OSError("simulated disk full")
        return original_write_output(path, writer, **kwargs)

    monkeypatch.setattr(defs_io, "write_output", fail_manifest)
    with pytest.raises(OSError):
        rag_setup.install(target, repo=_repo(), _auto_repo=False)
    assert not (target / rag_setup.SKILL_NAME).exists()

    monkeypatch.setattr(defs_io, "write_output", original_write_output)
    dest = rag_setup.install(target, repo=_repo(), _auto_repo=False)
    before = {name: (dest / name).read_bytes() for name in ("SKILL.md", rag_setup.MARKER_NAME,
                                                             rag_setup.MANIFEST_NAME)}

    original = defs_io.write_output
    def fail_skill(path, writer, **kwargs):
        if Path(path).name == "SKILL.md" and Path(path).parent.name == rag_setup.SKILL_NAME:
            def partial(destination):
                Path(destination).write_bytes(b"PARTIAL")
                raise OSError("simulated disk full")
            return original(path, partial, **kwargs)
        return original(path, writer, **kwargs)

    monkeypatch.setattr(defs_io, "write_output", fail_skill)
    with pytest.raises(OSError):
        rag_setup.install(target, repo=_repo(), _auto_repo=False)
    for name, old in before.items():
        current = (dest / name).read_bytes()
        assert current == old
    captured = capsys.readouterr()
    assert "backed up" in captured.out
    assert "run fullseye-rag again to retry" in captured.err

    monkeypatch.setattr(defs_io, "write_output", original_write_output)
    rag_setup.install(target, repo=_repo(), _auto_repo=False)
    assert (dest / rag_setup.MANIFEST_NAME).is_file() and (dest / rag_setup.MARKER_NAME).is_file()


def test_setup_continues_after_rag_link_rejection(tmp_path):
    from test_studio_shortcuts_2026_11_12 import Fakes, _info

    fakes = Fakes()
    kwargs = fakes.kw(tty=False)
    kwargs["info"] = _info()

    def refuse_rag():
        raise rag_setup.SkillLinkError("destination is a link")

    kwargs["rag_fn"] = refuse_rag
    result = setup_cmd.main(["--yes", "--lang", "en"], **kwargs)
    assert result == 1
    assert "destination is a link" in kwargs["out"].getvalue()


def test_shared_output_writer_preserves_old_file_and_cleans_temporary(tmp_path):
    path = tmp_path / "report.json"
    path.write_bytes(b"ORIGINAL")

    def fail(destination):
        Path(destination).write_bytes(b"PARTIAL")
        raise OSError("simulated disk full")

    with pytest.raises(OSError):
        defs_io.write_output(path, fail)
    assert path.read_bytes() == b"ORIGINAL"
    assert not list(tmp_path.glob(".fullseye-write-*"))


def test_shared_output_writer_cleans_read_only_temporary(tmp_path):
    path = tmp_path / "report.json"
    path.write_bytes(b"ORIGINAL")

    def fail_with_read_only_temporary(destination):
        Path(destination).write_bytes(b"PARTIAL")
        os.chmod(destination, stat.S_IREAD)
        raise OSError("simulated disk full")

    with pytest.raises(OSError):
        defs_io.write_output(path, fail_with_read_only_temporary)
    assert path.read_bytes() == b"ORIGINAL"
    assert not list(tmp_path.glob(".fullseye-write-*"))


def test_shared_output_writer_preserves_mode_and_symlink(tmp_path):
    if os.name == "nt":
        pytest.skip("POSIX mode semantics are not portable to Windows")
    path = tmp_path / "report.txt"
    path.write_text("old", encoding="utf-8")
    path.chmod(0o640)
    defs_io.write_output(path, lambda destination: Path(destination).write_text("new", encoding="utf-8"))
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    real = tmp_path / "real.txt"
    real.write_text("old", encoding="utf-8")
    link = tmp_path / "link.txt"
    try:
        os.symlink(real, link)
    except OSError:
        pytest.skip("file symlinks are unavailable")
    defs_io.write_output(link, lambda destination: Path(destination).write_text("new", encoding="utf-8"))
    assert link.is_symlink() and real.read_text(encoding="utf-8") == "new"


def test_shared_output_writer_does_not_change_umask_during_write(tmp_path, monkeypatch):
    calls = []

    def forbidden_umask(value):
        calls.append(value)
        raise AssertionError("write_output must not call os.umask")

    monkeypatch.setattr(defs_io.os, "umask", forbidden_umask)
    defs_io.write_output(tmp_path / "new.txt", lambda destination: Path(destination).write_text("new", encoding="utf-8"))
    assert not calls


def test_shared_output_writer_uses_umask_for_new_files_and_keeps_existing_mode(tmp_path):
    if os.name == "nt":
        pytest.skip("POSIX mode semantics are not portable to Windows")
    new_path = tmp_path / "new.txt"
    old_path = tmp_path / "old.txt"
    old_path.write_text("old", encoding="utf-8")
    old_path.chmod(0o751)
    previous = os.umask(0o027)
    try:
        defs_io.write_output(new_path, lambda destination: Path(destination).write_text("new", encoding="utf-8"))
        defs_io.write_output(old_path, lambda destination: Path(destination).write_text("updated", encoding="utf-8"))
    finally:
        os.umask(previous)
    assert stat.S_IMODE(new_path.stat().st_mode) == 0o640
    assert stat.S_IMODE(old_path.stat().st_mode) == 0o751


def test_report_outputs_and_nan_report_failure_are_atomic(tmp_path, monkeypatch):
    path = tmp_path / "result.json"
    path.write_bytes(b"ORIGINAL")
    save_json({"value": 3}, "table", path)
    assert json.loads(path.read_text(encoding="utf-8"))["fullseye_sort"] == "table"
    manifest = tmp_path / "manifest.json"
    write_manifest(manifest, {"evaluation_manifest_schema": 1, "case": "x"})
    assert manifest.read_text(encoding="utf-8").endswith("\n")

    folder = tmp_path / "images"
    folder.mkdir()
    np.save(folder / "one.npy", np.zeros((4, 4)))
    report_path = folder / "report.jsonl"
    report_path.write_bytes(b"ORIGINAL")
    import fullseye.jsonio

    def refuse(items, *, readable=False):
        raise ValueError("a value that cannot be written")

    monkeypatch.setattr(fullseye.jsonio, "to_json_lines", refuse)    # NaN and own "$nonfinite" keys can be written since 1.3.9
    with pytest.raises(ValueError, match="cannot be written"):
        inspect_batch(folder, measure=lambda image: {"bad": np.nan}, report_path=report_path)
    assert report_path.read_bytes() == b"ORIGINAL"
    assert not list(folder.glob(".fullseye-write-*"))


def test_all_six_report_outputs_preserve_bytes_when_replace_fails(tmp_path, monkeypatch):
    pytest.importorskip("openpyxl")
    from fullseye.inspect_batch import _write_report

    def fail_replace(_source, _target):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(defs_io.os, "replace", fail_replace)
    rows = []
    cases = []
    for suffix, callback in (
        ("json", lambda path: save_json({"value": 3}, "table", path)),
        ("validation", lambda path: validation_kit.main(
            ["run", "blob-count", "--manifest", str(tmp_path / "truth.csv"), "--out", str(path)])),
        ("md", lambda path: _write_report(str(path), "title", {}, rows, {}, {})),
        ("jsonl", lambda path: _write_report(str(path), "title", {}, rows, {}, {})),
        ("xlsx", lambda path: __import__("fullseye.xlsxio", fromlist=["save_xlsx_report"])
         .save_xlsx_report([("value", 3, "scalar")], path)),
        ("manifest", lambda path: write_manifest(path, {"evaluation_manifest_schema": 1})),
    ):
        if suffix == "validation":
            monkeypatch.setattr(validation_kit, "run_kit", lambda *args, **kwargs: {"value": 3})
        ext = ".jsonl" if suffix == "jsonl" else "." + suffix
        path = tmp_path / (suffix + ext)
        path.write_bytes(b"ORIGINAL")
        cases.append((path, callback))

    for path, callback in cases:
        with pytest.raises(OSError):
            callback(path)
        assert path.read_bytes() == b"ORIGINAL"
    assert not list(tmp_path.glob(".fullseye-write-*"))


def test_non_regular_output_and_fd_stay_direct(tmp_path):
    destinations = []
    defs_io.write_output(os.devnull, lambda destination: destinations.append(destination))
    assert destinations == [os.devnull]
    fd = os.open(tmp_path / "fd.json", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    save_json({"value": 1}, "table", fd)       # save_json historically owns/closes the integer fd
    assert (tmp_path / "fd.json").read_text(encoding="utf-8")


def test_golden_knobs_fail_closed_and_valid_edges_remain():
    golden = np.zeros((16, 16))
    image = golden.copy()
    image[2, 2] = 1.0
    for name, value in (("threshold", np.nan), ("threshold", np.inf), ("threshold", -np.inf),
                        ("min_area", np.nan), ("min_area", np.inf), ("min_area", -np.inf),
                        ("blur", np.nan), ("blur", np.inf), ("blur", -np.inf),
                        ("max_shift", np.nan), ("max_shift", -1)):
        with pytest.raises(ValueError, match=name):
            compare_to_golden(image, golden, align=False, **{name: value})
    for name, value in (("threshold", np.nan), ("min_area", np.inf), ("blur", -np.inf),
                        ("max_shift", np.nan)):
        with pytest.raises(ValueError, match=name):
            golden_measure(golden, **{name: value})
    base = compare_to_golden(image, golden, align=False)
    edge = compare_to_golden(image, golden, align=False, threshold=0, min_area=np.float64(2.5), blur=0,
                             max_shift=np.inf)
    assert base["measurements"]["max_diff"] == edge["measurements"]["max_diff"] == 1.0
    assert golden_spec(max_shift=2)["shift_row"]["tol"] == 2.0


def test_evaluation_and_opsearch_numeric_edges():
    summary = summarize_video_frames([np.zeros((2, 2))], capture_fps=np.int64(30),
                                     playback_fps=np.float32(10))
    assert summary["capture_fps"] == 30.0
    for value in (np.nan, np.inf, 0, -1):
        with pytest.raises(ValueError):
            summarize_video_frames([np.zeros((2, 2))], capture_fps=value, playback_fps=1)
    assert required_inputs("image", max_depth=0)["solutions"]
    assert required_inputs("image", max_depth=2.0, k=1)
    for value in (np.nan, np.inf, -1, 2.5):
        with pytest.raises(ValueError):
            required_inputs("image", max_depth=value)


def test_xlsx_scalar_numpy_values_are_numeric_and_strings_stay_text(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from fullseye.xlsxio import save_xlsx_report

    values = [np.int64(3), np.int32(-2), np.uint8(4), np.float32(2.5),
              np.array(6), np.bool_(True), 7, 8.5, False]
    sections = [("v%d" % i, value, "scalar") for i, value in enumerate(values)]
    sections += [("label-%s" % label, label, "scalar")
                 for label in ("3", "1e3", "nan", "=SUM(A1)")]
    sections += [("complex", np.complex64(1 + 2j), "scalar"),
                 ("datetime", np.datetime64("2026-01-01"), "scalar"),
                 ("timedelta", np.timedelta64(5, "s"), "scalar")]
    path = tmp_path / "typed.xlsx"
    save_xlsx_report(sections, path)
    ws = openpyxl.load_workbook(path, data_only=False)["Report"]
    row = 2
    for value in values:
        cell = ws.cell(row, 1)
        assert cell.data_type == "n"
        row += 3
    for label in ("3", "1e3", "nan", "=SUM(A1)"):
        cell = ws.cell(row, 1)
        assert cell.data_type == "s" and cell.value == label
        row += 3
    assert all(ws.cell(row + 3 * i, 1).data_type == "s" for i in range(3))


def test_xlsx_python_integers_beyond_int64_keep_numeric_scalar_path(tmp_path):
    pytest.importorskip("openpyxl")
    from fullseye.xlsxio import save_xlsx_report

    values = [2 ** 70, -(2 ** 70)]
    path = tmp_path / "large-ints.xlsx"
    save_xlsx_report([(str(i), value, "scalar") for i, value in enumerate(values)], path)
    ws = __import__("openpyxl").load_workbook(path, data_only=False)["Report"]
    for row, value in zip((2, 5), values):
        assert ws.cell(row, 1).data_type == "n"
        assert np.isclose(ws.cell(row, 1).value, float(value), rtol=1e-15)


def test_accel_bridge_accepts_numpy_integer_genome():
    import accel_bridge
    python_stages = accel_bridge._as_stages([0] * 18)
    numpy_stages = accel_bridge._as_stages([np.int64(0)] * 18)
    assert [s.op for s in numpy_stages] == [s.op for s in python_stages]


def test_audit_append_adds_only_missing_boundary(tmp_path, monkeypatch):
    first = {"fullseye_sort": "table", "value": {"old": 1}}
    second = {"fullseye_sort": "table", "value": {"new": 2}}
    payload = to_json_lines([(first, "table")])
    for caller in ("inspect", "tasks", "realdata"):
        path = tmp_path / (caller + ".jsonl")
        path.write_text(payload, encoding="utf-8")
        if caller == "inspect":
            from fullseye.inspect_batch import _append_audit
            row = {"path": "x", "hash": "h", "measurements": {},
                   "verdict": None, "elapsed_ms": 0.0}
            _append_audit(path, "batch", None, None, [row])
        elif caller == "tasks":
            TaskStore(audit_path=str(path)).audit({"new": 2})
        else:
            monkeypatch.setenv(realdata.REAL_DATA_LOG_ENV, str(path))
            realdata.mark_read("new")
        assert len(path.read_text(encoding="utf-8").splitlines()) == 2

    for suffix in ("\n", "\r\n"):
        path = tmp_path / ("ending-" + str(len(suffix)))
        path.write_bytes((payload + suffix).encode("utf-8"))
        before = path.read_bytes()
        defs_io.append_text_record(path, payload + "\n")
        expected = before + payload.encode("utf-8") + os.linesep.encode("ascii")
        assert path.read_bytes() == expected
        assert path.read_bytes().count(b"\n") == before.count(b"\n") + 1
    broken = tmp_path / "broken.jsonl"
    broken.write_text(payload + "\n{broken", encoding="utf-8")
    defs_io.append_text_record(broken, payload + "\n")
    with pytest.raises(ValueError):
        from_json_lines(broken.read_text(encoding="utf-8"))


def test_audit_append_twice_is_the_historical_byte_sequence_and_handles_empty_targets(tmp_path, monkeypatch):
    from fullseye.inspect_batch import _append_audit
    import importlib
    inspect_module = importlib.import_module("fullseye.inspect_batch")

    import datetime as _datetime
    class FixedDateTime(_datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 6, 12, 0, 0, tzinfo=tz)
    monkeypatch.setattr(inspect_module._dt, "datetime", FixedDateTime)

    path = tmp_path / "audit.jsonl"
    row = {"path": "x", "hash": "h", "measurements": {}, "verdict": None, "elapsed_ms": 0.0}
    first = to_json_lines([(row, "table")]) + "\n"
    path.write_bytes(first[:-1].encode("utf-8"))
    _append_audit(path, "batch", None, None, [row])
    once = path.read_bytes()
    appended = once[len(first) - 1 + len(os.linesep):]
    _append_audit(path, "batch", None, None, [row])
    twice = path.read_bytes()
    assert twice == once + appended
    assert b"\n\n" not in twice
    assert len(twice.splitlines()) == 3

    empty = tmp_path / "empty.jsonl"
    empty.write_bytes(b"")
    defs_io.append_text_record(empty, "{}\n")
    missing = tmp_path / "missing.jsonl"
    defs_io.append_text_record(missing, "{}\n")
    assert empty.read_bytes() == missing.read_bytes() == (b"{}" + os.linesep.encode("ascii"))
    TaskStore(audit_path=os.devnull).audit({"new": 2})
