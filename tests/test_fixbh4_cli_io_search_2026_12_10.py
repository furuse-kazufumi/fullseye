"""FIXBH4 CLI/I/O/search regressions / CLI・入出力・検索の回帰試験。"""
from __future__ import annotations

import json
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess

import importlib.util

import numpy as np
import pytest

import fullseye
import helpstore
from fullseye import doctor, jsonio, setup_cmd, uninstall, xlsxio
from fullseye.judge import judge
from fullseye.mcp.catalog import Catalog
from fullseye.shellquote import quote_powershell_arg, render_powershell_command


@pytest.mark.parametrize("factory", [
    lambda: ["A", "B"],
    lambda: ("A", "B"),
    lambda: {"A", "B"},
    lambda: (value for value in ("A", "B")),
    lambda: {"A": 1, "B": 2},
])
def test_membership_rules_use_the_same_materialized_values(factory):
    assert judge({"label": "B"}, {"label": {"in": factory()}}).status == "ok"
    assert judge({"label": "C"}, {"label": {"in": factory()}}).status == "ng"
    assert judge({"width": 2}, {"width": {"min": 1, "max": 3}}).status == "ok"


def test_xlsx_preserves_nonfinite_cells_as_explicit_text(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "nonfinite.xlsx"
    xlsxio.save_xlsx_report([
        ("table", [{"finite": 1.25, "nan": np.nan, "pos": np.inf, "neg": -np.inf}], "table"),
        ("matrix", np.array([[2.5, np.nan, np.inf, -np.inf]]), "matrix"),
    ], path)
    sheet = openpyxl.load_workbook(path)["Report"]
    assert [sheet.cell(3, column).value for column in range(1, 5)] == [1.25, "nan", "inf", "-inf"]
    assert [sheet.cell(6, column).value for column in range(1, 5)] == [2.5, "nan", "inf", "-inf"]


@pytest.mark.skipif(os.name != "nt", reason="PowerShell path grammar is Windows-specific")
def test_displayed_powershell_command_is_one_literal_statement(tmp_path, monkeypatch):
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    assert powershell
    special = tmp_path / "space ;$cash&('tick`) folder"
    special.mkdir()
    script = special / "echo & '$value`.ps1"
    script.write_text("param([string]$value)\n[Console]::Write($value)\n", encoding="utf-8")
    argument = "space ;$cash&('tick`) value"
    displayed = render_powershell_command((str(script), argument))
    assert displayed.startswith("& '") and "''" in displayed
    assert doctor._render_command(doctor._argv(str(script), argument))["powershell"] == displayed
    shell_specific = doctor._render_command(
        doctor._repair_commands(str(script))["unicode_space_path"][0])["powershell"]
    assert shell_specific.startswith("& '") and quote_powershell_arg(str(script)) in shell_specific

    run = subprocess.run(
        [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", displayed],
        capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout == argument

    env = dict(os.environ, FS_FIXBH4_COMMAND=displayed)
    parsed = subprocess.run([
        powershell, "-NoProfile", "-Command",
        "$t=$null;$e=$null;$a=[System.Management.Automation.Language.Parser]::ParseInput($env:FS_FIXBH4_COMMAND,[ref]$t,[ref]$e);"
        "[Console]::Write(('{0},{1}' -f $e.Count,$a.EndBlock.Statements.Count))",
    ], capture_output=True, text=True, encoding="utf-8", timeout=20, env=env)
    assert parsed.returncode == 0 and parsed.stdout == "0,1", parsed.stderr

    monkeypatch.setattr(setup_cmd.sys, "executable", str(script))
    monkeypatch.setattr(uninstall.sys, "executable", str(script))
    quoted = quote_powershell_arg(str(script))
    assert quoted in setup_cmd.guidance("en")
    assert quoted in uninstall.uv_uninstall_hint()

    probes = {name: {"installed": False, "version": ""} for name, *_ in setup_cmd.PROBES}
    info = {
        "python": "3.11", "executable": str(script), "venv": False, "fullseye": "test",
        "probes": probes, "qt": "no_dep", "skill": True, "mcp": True,
        "claude": False, "shortcut": None,
    }
    setup_out = io.StringIO()
    setup_cmd.main(["--yes", "--dry-run", "--lang", "en"], is_tty=False,
                   out=setup_out, info=info, cuda_fn=lambda: False)
    setup_text = setup_out.getvalue()
    for _name, _size, requirements in setup_cmd.planned_dependency_groups(
            info, has_cuda=False):
        assert render_powershell_command(setup_cmd.pip_command(requirements)) in setup_text

    uninstall_out = io.StringIO()
    dirs = {"start_menu": tmp_path / "start", "desktop": tmp_path / "desktop",
            "icon_dir": tmp_path / "icons"}
    uninstall.main(
        ["--uninstall", "--dry-run", "--lang", "en"], is_tty=False, out=uninstall_out,
        ledger=tmp_path / "missing.json", dirs=dirs,
        env={"FULLSEYE_CACHE_DIR": str(tmp_path / "cache")}, registry=False,
        pip_check_fn=lambda: ("ok", ""),
    )
    uninstall_command = render_powershell_command(uninstall.pip_uninstall_command())
    assert uninstall_command in uninstall_out.getvalue()


@pytest.mark.parametrize("shape", [[2.5, 3], [True, 3], [-1, 3], [0, 3], [2, 3, 4], "2,3"])
def test_contour_writer_rejects_shapes_the_reader_cannot_accept(shape):
    value = {"shape": shape, "cs": [np.array([[0.0, 1.0]])]}
    with pytest.raises(ValueError, match="shape"):
        jsonio.to_jsonable(value, "contour")
    bad_envelope = {
        "fullseye_sort": "contour", "version": 1,
        "payload": {"shape": shape, "cs": []},
    }
    with pytest.raises(ValueError, match="shape"):
        jsonio.from_jsonable(bad_envelope)
    env = jsonio.to_jsonable({"shape": [2, 3], "cs": []}, "contour")
    back, sort = jsonio.from_jsonable(env)
    assert sort == "contour" and tuple(back["shape"]) == (2, 3)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_table_json_keeps_nonfinite_values_at_every_depth(bad):
    # 1.3.9: a table with NaN or infinity can be saved; the text is still strict JSON and the values come back
    text = jsonio.to_json({"nested": [np.array([1.0, bad])]}, "table")
    json.loads(text, parse_constant=lambda name: pytest.fail("not strict JSON: " + name))
    kept, sort = jsonio.from_json(text)
    assert sort == "table"
    np.testing.assert_array_equal(kept["nested"][0], [1.0, bad])
    env = jsonio.to_jsonable({"nested": [np.array([1.0, 2.5])]}, "table")
    back, sort = jsonio.from_jsonable(env)
    assert sort == "table" and back == {"nested": [[1.0, 2.5]]}


def test_catalog_sources_mark_only_the_contract_each_door_runs():
    catalog = Catalog.load()
    names = ("lowpass", "highpass", "local_std", "companding_mu_law",
             "fill_holes", "gaussians_to_voxel")
    expected_ledger = {
        "lowpass": ("signal", "signal"),
        "highpass": ("signal", "signal"),
        "local_std": ("signal", "signal"),
        "companding_mu_law": ("signal", "signal"),
        "fill_holes": ("depth", "depth"),
        "gaussians_to_voxel": ("points", "voxel"),
    }
    for name in names:
        rows = [row for row in catalog.search(name, source="ledger", limit=100)["ops"]
                if row["name"] == name]
        assert [(row["in_sort"], row["out_sort"]) for row in rows] == [expected_ledger[name]]

    signal = np.sin(np.linspace(0.0, 4.0 * np.pi, 64))
    ledger_outputs = {
        "lowpass": fullseye.ledger.lowpass(signal, 100.0, 10.0),
        "highpass": fullseye.ledger.highpass(signal, 100.0, 10.0),
        "local_std": fullseye.ledger.local_std(signal, 3),
        "companding_mu_law": fullseye.ledger.companding_mu_law(signal),
        "fill_holes": fullseye.ledger.fill_holes(
            np.array([[1.0, 1.0, 1.0], [1.0, 0.0, 1.0], [1.0, 1.0, 1.0]]), 2.0),
    }
    # gaussians_to_voxel runs on the optional torch backend: call it only where torch is installed
    # (its ledger row above is checked everywhere). / torch が無い環境では呼ばない(台帳の行は常に検査)。
    if importlib.util.find_spec("torch") is not None:
        ledger_outputs["gaussians_to_voxel"] = fullseye.ledger.gaussians_to_voxel(
            np.array([[0.0, 0.0, 0.0]]), np.array([[0.1, 0.1, 0.1]]),
            np.array([1.0]), 4, ([-1.0] * 3, [1.0] * 3))
    assert all(np.asarray(ledger_outputs[name]).ndim == (3 if name == "gaussians_to_voxel" else 2 if name == "fill_holes" else 1)
               for name in ledger_outputs)

    expected_facade = {
        "lowpass": ("signal", "signal"),
        "highpass": ("signal", "signal"),
        "fill_holes": ("mesh", "mesh"),
    }
    for name in names:
        rows = [row for row in catalog.search(name, source="facade", limit=100)["ops"]
                if row["name"] == name]
        assert [(row["in_sort"], row["out_sort"]) for row in rows] == (
            [expected_facade[name]] if name in expected_facade else [])

    assert fullseye.lowpass is fullseye.signal_lowpass
    assert fullseye.highpass is fullseye.signal_highpass
    assert fullseye.fill_holes is fullseye.mesh_fill_holes
    assert np.asarray(fullseye.lowpass(signal, 100.0, 10.0)).ndim == 1
    assert np.asarray(fullseye.highpass(signal, 100.0, 10.0)).ndim == 1
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    faces = np.array([[0, 1, 2]], dtype=np.int64)
    mesh = fullseye.fill_holes(vertices, faces, max_boundary_len=0)
    assert isinstance(mesh, tuple) and len(mesh) == 2


def test_incomplete_help_cache_is_quarantined_and_rebuilt(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "op.html").write_text("<p>valid</p>", encoding="utf-8")
    archive = tmp_path / "help.tar.xz"
    helpstore.pack_archive(source, archive)
    cache = tmp_path / "cache"
    monkeypatch.setenv("FULLSEYE_CACHE_DIR", str(cache))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()[:helpstore.CACHE_DIGEST_HEX_CHARS]
    incomplete = cache / ("op_help-" + digest)
    incomplete.mkdir(parents=True)
    (incomplete / "partial.html").write_text("partial", encoding="utf-8")

    result = Path(helpstore._extract(archive))
    assert result == incomplete
    assert (result / ".complete").is_file()
    assert (result / "op.html").read_text(encoding="utf-8") == "<p>valid</p>"
    assert not (result / "partial.html").exists()
    assert helpstore._extract(archive) == str(result)
    assert not list(cache.glob("op_help-tmp-incomplete-*"))


def test_incomplete_help_cache_owned_by_another_process_is_not_moved(tmp_path, monkeypatch):
    dest = tmp_path / ("op_help-" + "0" * helpstore.CACHE_DIGEST_HEX_CHARS)
    dest.mkdir()
    marker = dest / ".inuse-other"
    marker.write_bytes(b"0")
    handle = marker.open("r+b")
    assert helpstore._try_file_lock(handle)
    try:
        with pytest.raises(OSError, match="in use"):
            helpstore._quarantine_incomplete_cache(str(dest))
        assert dest.is_dir() and marker.is_file()
    finally:
        helpstore._unlock_file(handle)
        handle.close()
