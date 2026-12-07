"""Studio slice 8: deterministic folder batch application."""
import csv
import ctypes
import os
from pathlib import Path
import subprocess

import numpy as np
import pytest

import imgio
import studio_batch as batch


def _directory_link(link, target):
    try:
        link.symlink_to(target, target_is_directory=True)
        return True
    except (AttributeError, NotImplementedError, OSError):
        if os.name == "nt":
            result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                                    capture_output=True, text=True)
            if result.returncode == 0:
                return True
    return False


def _images(tmp_path, count=5):
    root = tmp_path / "inputs"; root.mkdir()
    files = []
    for index in range(count):
        path = root / ("part_%03d.png" % index)
        imgio.save(str(path), np.full((4, 5), index, np.uint8)); files.append(path.resolve())
    (root / "broken.png").write_bytes(b"not an image")
    (root / "notes.txt").write_text("ignore", encoding="utf-8")
    return root, files


def test_listing_and_preview_are_deterministic(tmp_path):
    root, files = _images(tmp_path)
    listed = batch.list_inputs(root)
    assert listed == [root.resolve() / "broken.png", *files]
    assert batch.preview_pick(listed, "first") == listed[0]
    assert batch.preview_pick(listed, "middle") == listed[3]
    assert batch.preview_pick(listed, "last") == listed[-1]
    assert batch.preview_pick(listed, files[1]) == files[1]
    with pytest.raises(ValueError, match="not in the input set"):
        batch.preview_pick(listed, root / "notes.txt")


def test_listing_breaks_casefold_ties_by_original_relative_name(tmp_path):
    (tmp_path / "ss.png").write_bytes(b"x")
    (tmp_path / "ß.png").write_bytes(b"x")
    got = [path.name for path in batch.list_inputs(tmp_path)]
    assert got == sorted(("ss.png", "ß.png"), key=lambda name: (name.casefold(), name))


def test_output_policies_and_recursive_mirroring(tmp_path):
    root, _ = _images(tmp_path, 1)
    nested = root / "sub"; nested.mkdir()
    source = nested / "deep.png"; imgio.save(str(source), np.ones((2, 2), np.uint8))
    out = tmp_path / "out"
    target = batch.output_path(source, root, out, "skip")
    assert target == out.resolve() / "sub" / "deep.png"
    target.parent.mkdir(parents=True); target.write_bytes(b"old")
    assert batch.output_path(source, root, out, "overwrite") == target
    assert batch.output_path(source, root, out, "suffix").name == "deep_1.png"
    assert source.resolve() in batch.list_inputs(root, recursive=True)
    with pytest.raises(ValueError, match="unknown"):
        batch.output_path(source, root, out, "rename")


def test_skip_never_runs_or_writes_existing_target(tmp_path):
    root, files = _images(tmp_path, 1)
    out = tmp_path / "out"; out.mkdir()
    target = out / files[0].name; target.write_bytes(b"keep")
    plan = batch.BatchPlan(files, out, "skip", folder=root)
    called = []
    result = batch.run_batch(plan, lambda path: called.append(path),
                             should_stop=lambda: False, on_progress=lambda *_: None)
    assert called == []
    assert target.read_bytes() == b"keep"
    assert result.statuses[files[0]] == "skipped"


def test_overwrite_refuses_output_symlink_without_touching_outside_file(tmp_path):
    root, files = _images(tmp_path, 1)
    out = tmp_path / "out"
    out.mkdir()
    outside = tmp_path / "outside.bin"
    original = b"KEEP OUTSIDE"
    outside.write_bytes(original)
    link = out / files[0].name
    try:
        os.symlink(outside, link)
    except (AttributeError, NotImplementedError, OSError) as exc:
        pytest.skip("file symlinks unavailable: %s" % exc)
    result = batch.run_batch(
        batch.BatchPlan(files, out, "overwrite", folder=root),
        lambda _path: {"final_image": np.full((2, 2), 255, np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert result.statuses[files[0]] == "failed"
    assert link.is_symlink()
    assert outside.read_bytes() == original


def test_batch_refuses_a_linked_output_parent_without_touching_outside_file(tmp_path):
    root, _files = _images(tmp_path, 1)
    nested = root / "sub"; nested.mkdir()
    source = nested / "a.png"
    imgio.save(str(source), np.zeros((2, 2), np.uint8))
    out = tmp_path / "out"; out.mkdir()
    outside = tmp_path / "outside"; outside.mkdir()
    linked = out / "sub"
    if not _directory_link(linked, outside):
        pytest.skip("cannot create a directory symlink or junction")
    victim = outside / source.name
    victim.write_bytes(b"KEEP OUTSIDE")
    result = batch.run_batch(
        batch.BatchPlan([source], out, "overwrite", folder=root),
        lambda _path: {"final_image": np.full((2, 2), 255, np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert result.statuses[source.resolve()] == "failed"
    assert "symbolic link or reparse point" in result.failed[0][1]
    assert victim.read_bytes() == b"KEEP OUTSIDE"


def test_batch_rejects_a_linked_output_root_before_writing(tmp_path):
    root, files = _images(tmp_path, 1)
    outside = tmp_path / "outside"; outside.mkdir()
    output_link = tmp_path / "out-link"
    if not _directory_link(output_link, outside):
        pytest.skip("cannot create a directory symlink or junction")
    plan = batch.BatchPlan(files, output_link, "overwrite", folder=root)
    with pytest.raises(ValueError, match="symbolic link or reparse point"):
        batch.run_batch(plan, lambda _path: {"final_image": np.zeros((2, 2), np.uint8)},
                        should_stop=lambda: False, on_progress=lambda *_: None)


def test_failure_continues_numeric_csv_and_suffix(tmp_path):
    root, files = _images(tmp_path, 3)
    broken = root.resolve() / "broken.png"
    ordered = batch.list_inputs(root)
    out = tmp_path / "out"
    (out / files[0].name).parent.mkdir(parents=True)
    (out / files[0].name).write_bytes(b"occupied")
    progress = []

    def run_one(path):
        if path == broken:
            raise OSError("cannot decode")
        value = int(path.stem.rsplit("_", 1)[1])
        return {"final_image": np.full((3, 3), value, np.uint8),
                "numeric": {"regions": value + 2}}

    result = batch.run_batch(batch.BatchPlan(ordered, out, "suffix", folder=root), run_one,
                             should_stop=lambda: False,
                             on_progress=lambda *args: progress.append(args))
    assert result.done == 3
    assert result.failed == [(broken, "cannot decode")]
    assert (out / "part_000_1.png").is_file()
    assert len(progress) == 4
    with (out / "summary.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["status"] for row in rows] == ["failed", "ok", "ok", "ok"]
    assert rows[1]["regions"] == "2"
    assert rows[0]["error"] == "cannot decode"


def test_stop_after_two_completed_files(tmp_path):
    root, files = _images(tmp_path, 5)
    progress = []
    result = batch.run_batch(
        batch.BatchPlan(files, tmp_path / "out", "overwrite", folder=root),
        lambda path: {"final_image": np.zeros((2, 2), np.uint8), "numeric": {}},
        should_stop=lambda: len(progress) >= 2,
        on_progress=lambda *args: progress.append(args))
    assert result.done == 2
    assert result.stopped
    assert progress[-1][3] == "stopped"


def test_fail_closed_validation_and_summary(tmp_path):
    root, files = _images(tmp_path, 1)
    with pytest.raises(ValueError, match="does not exist"):
        batch.list_inputs(tmp_path / "missing")
    empty = tmp_path / "empty"; empty.mkdir()
    with pytest.raises(ValueError, match="no files"):
        batch.list_inputs(empty)
    with pytest.raises(ValueError, match="input set"):
        batch.BatchPlan(files, files[0], folder=root)
    with pytest.raises(ValueError, match="unknown"):
        batch.BatchPlan(files, tmp_path / "out", "mystery", folder=root)
    plan = batch.BatchPlan(files, root / "results", folder=root)
    assert plan.summary() == "Batch: 1 image(s), output folder results/, same-name policy: do not overwrite"
    with pytest.raises(ValueError, match="output folder is inside the selected input set"):
        batch.BatchPlan(files, root, "overwrite", folder=root)
    with pytest.raises(ValueError, match="output folder is inside the selected input set"):
        batch.BatchPlan(files, root.parent, "overwrite", folder=root)


def test_default_results_folder_runs_once_and_second_recursive_pass_is_rejected(tmp_path):
    root = tmp_path / "inputs"; (root / "sub").mkdir(parents=True)
    source = root / "a.png"; nested = root / "sub" / "b.png"
    imgio.save(str(source), np.zeros((2, 2), np.uint8))
    imgio.save(str(nested), np.ones((2, 2), np.uint8))
    files = batch.list_inputs(root, recursive=True)
    plan = batch.BatchPlan(files, root / "results", "overwrite", folder=root)
    result = batch.run_batch(
        plan, lambda path: {"final_image": np.full((2, 2), 7, np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert result.done == 2
    assert (root / "results" / "a.png").is_file()
    assert (root / "results" / "sub" / "b.png").is_file()
    second_pass = batch.list_inputs(root, recursive=True)
    assert len(second_pass) == 4
    with pytest.raises(ValueError, match="output folder is inside the selected input set"):
        batch.BatchPlan(second_pass, root / "results", "overwrite", folder=root)


def test_folder_none_allows_sibling_output(tmp_path):
    source = tmp_path / "batch-input.png"
    source.write_bytes(b"input")
    plan = batch.BatchPlan([source], tmp_path / "batch-output", "skip")
    assert plan.out_dir == (tmp_path / "batch-output").absolute()


def test_output_alias_to_input_is_rejected_without_overwrite(tmp_path):
    data = tmp_path / "data"; input_dir = data / "My Input Images"
    input_dir.mkdir(parents=True)
    source = input_dir / "a.png"; source.write_bytes(b"KEEP INPUT")
    alias = tmp_path / "alias"
    if not _directory_link(alias, data):
        pytest.skip("cannot create a directory symlink or junction")
    with pytest.raises(ValueError, match="output folder is inside the selected input set"):
        batch.BatchPlan([source], alias / "My Input Images", "overwrite", folder=input_dir)
    assert source.read_bytes() == b"KEEP INPUT"


def test_short_name_alias_to_input_is_rejected_without_overwrite(tmp_path):
    if os.name != "nt":
        pytest.skip("8.3 short names are Windows-specific")
    input_dir = tmp_path / "My Input Images"; input_dir.mkdir()
    source = input_dir / "a.png"; source.write_bytes(b"KEEP INPUT")
    get_short = ctypes.windll.kernel32.GetShortPathNameW
    get_short.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    get_short.restype = ctypes.c_uint32
    buffer = ctypes.create_unicode_buffer(32768)
    length = get_short(str(input_dir), buffer, len(buffer))
    if not length or length >= len(buffer):
        pytest.skip("volume does not provide an 8.3 short path")
    short_dir = Path(buffer.value)
    with pytest.raises(ValueError, match="output folder is inside the selected input set"):
        batch.BatchPlan([source], short_dir, "overwrite", folder=input_dir)
    assert source.read_bytes() == b"KEEP INPUT"


def test_samefile_guard_checks_all_inputs_before_writing(tmp_path, monkeypatch):
    root = tmp_path / "inputs"; (root / "sub").mkdir(parents=True)
    first = root / "a.png"; second = root / "sub" / "a.png"
    first.write_bytes(b"FIRST"); second.write_bytes(b"KEEP SECOND")
    alias = root / "alias"
    if not _directory_link(alias, root):
        pytest.skip("cannot create a directory symlink or junction")
    monkeypatch.setattr(batch, "_path_is_within", lambda _path, _root: False)
    plan = batch.BatchPlan([first, second], alias / "sub", "overwrite", folder=root)
    result = batch.run_batch(
        plan, lambda _path: {"final_image": np.full((2, 2), 9, np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert result.statuses[first.resolve()] == "failed"
    assert "same file as an input file" in result.failed[0][1]
    assert second.read_bytes() == b"KEEP SECOND"


def test_output_ancestor_alias_to_distinct_storage_is_allowed(tmp_path):
    root = tmp_path / "inputs"; root.mkdir()
    source = root / "a.png"; imgio.save(str(source), np.zeros((2, 2), np.uint8))
    storage = tmp_path / "storage"; storage.mkdir()
    alias = tmp_path / "linked-storage"
    if not _directory_link(alias, storage):
        pytest.skip("cannot create a directory symlink or junction")
    plan = batch.BatchPlan([source], alias / "results", "overwrite", folder=root)
    result = batch.run_batch(
        plan, lambda _path: {"final_image": np.full((2, 2), 4, np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert result.done == 1
    assert (storage / "results" / "a.png").is_file()
    assert source.read_bytes() != (storage / "results" / "a.png").read_bytes()


def test_dialog_plan_and_worker_submission_use_one_generation(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    import studio

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    root, files = _images(tmp_path, 2)
    model = studio.PipelineModel(np.ones((8, 8)))
    model.stages = [["gaussian", 0.5, 0.5]]
    win, model = studio.build_window(model=model)
    win._actions["batch_apply"].trigger(); app.processEvents()
    fields = win._batch_dialog_fields
    original = {path: path.read_bytes() for path in files}
    fields["folder"].setText(str(root)); fields["output"].clear()
    fields["patterns"].setText("part_*.png")
    plan = win._batch_plan_from_dialog()
    assert plan.files == files
    assert plan.policy == "skip"
    assert plan.out_dir == (root / "results").absolute()
    assert plan.summary() == "Batch: 2 image(s), output folder results/, same-name policy: do not overwrite"
    direct = batch.run_batch(
        plan, lambda _path: {"final_image": np.full((2, 2), 3, np.uint8)},
        should_stop=lambda: False, on_progress=lambda *_: None)
    assert direct.done == 2
    before = win._run_controller.generation
    generation = win._start_batch_async(plan)
    assert generation == before + 1
    assert win._batch_generation == generation
    assert win._run_snapshots[generation]["generation"] == generation
    frozen = win._run_snapshots[generation]["stages"]
    model.add_stage("invert", 0.5, 0.5)
    assert win._run_snapshots[generation]["stages"] == frozen
    win.quiesce()
    assert len(original) == 2
    assert all(path.read_bytes() == data for path, data in original.items())
    assert all((root / "results" / path.name).is_file() for path in files)
    win.close_guard = lambda: True; win.close(); app.processEvents()
