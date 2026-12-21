# -*- coding: utf-8 -*-
"""The wheel gate refuses a dump that lacks a key it reads / 集計の鍵が無ければ wheel の門は NG (S2FIX C2, 2026-12-20).

``tools/ci_wheel_check.py --compare`` read the summary keys with ``.get()``. A dump without ``guide_present``,
``catalogs_missing``, ``icons_missing`` or ``unshipped_present`` on the wheel side, or without ``failed_backends`` on
the editable side, was read as "no problem" and passed (exit 0). The gate now says which side lacks which key and how
to fix it. The detection of ``fullseye/llms.txt`` (what makes ``guide_present``) is tested through ``--dump`` itself.
/ 鍵の無い集計を「問題なし」と読んでいた。どちらの側のどの鍵が無いかを出して NG にする。llms.txt の検出も試験で通す。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "ci_wheel_check.py")

pytestmark = pytest.mark.skipif(not os.path.exists(TOOL), reason="tools/ci_wheel_check.py is not here (installed copy)")

OPS = ["tb_%d" % i for i in range(100)] + ["hx_%d" % i for i in range(50)]
# Every key --dump writes, with the values of a clean wheel. Written out here, not taken from the tool.
CLEAN = {"version": "0.0.0", "catalogs_missing": [], "guide_present": True, "icons_missing": [],
         "unshipped_present": [], "ops": OPS, "failed_backends": [], "root_modules": ["fullseye"],
         "py_modules_declared": ["fullseye"]}
# The keys the comparison reads, per side (the ones the finding named are among them).
READ = [("editable", k) for k in ("py_modules_declared", "root_modules", "failed_backends", "ops")] + \
       [("wheel", k) for k in ("root_modules", "failed_backends", "ops", "catalogs_missing", "guide_present",
                               "icons_missing", "unshipped_present")]


def _env(tmp_path, **extra):
    """The child's env, with its TEMP under ``tmp_path``. The tool moves into a new ``mkdtemp`` folder each time it
    loads; it used to leave it there, and one run of this file left 48 empty fs_wheelcheck_* folders in the
    machine's TEMP (R2-regress-3). The tool now removes it (R2-failclosed-6); TEMP stays here so that a
    regression is seen by the tests below and not left in the machine's TEMP. pytest removes ``tmp_path``."""
    tmp = tmp_path / "child_tmp"
    tmp.mkdir(exist_ok=True)
    env = dict(os.environ, PYTHONUTF8="1", TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp))
    env.update(extra)
    return env


def _run(tmp_path, *args):
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, encoding="utf-8",
                          timeout=600, env=_env(tmp_path))


def _compare(tmp_path, a, b):
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    pa.write_text(json.dumps(a), encoding="utf-8")
    pb.write_text(json.dumps(b), encoding="utf-8")
    return _run(tmp_path, "--compare", str(pa), str(pb))


def test_two_clean_dumps_pass(tmp_path):
    """The control for the tests below: the complete dumps they start from pass."""
    r = _compare(tmp_path, dict(CLEAN), dict(CLEAN))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK:" in r.stdout


def _left_in_temp(tmp_path):
    return sorted(p.name for p in (tmp_path / "child_tmp").glob("fs_wheelcheck_*"))


@pytest.mark.parametrize("case", ["ok", "ng", "no_file"])
def test_the_tool_leaves_no_folder_in_temp(tmp_path, case):
    """The tool moves into a new fs_wheelcheck_* folder (so that the checkout is not importable) and left it in
    TEMP on every run: 5053 of them on one machine (R2-failclosed-6). It removes it when it exits, on a pass,
    on an NG, and on the early return for a missing dump."""
    if case == "no_file":
        r = _run(tmp_path, "--compare", str(tmp_path / "none_a.json"), str(tmp_path / "none_b.json"))
    else:
        b = dict(CLEAN)
        if case == "ng":
            del b["guide_present"]
        r = _compare(tmp_path, dict(CLEAN), b)
    assert r.returncode == (0 if case == "ok" else 1), (case, r.stdout, r.stderr)
    assert "Traceback" not in r.stderr, r.stderr[-400:]
    assert _left_in_temp(tmp_path) == [], case


@pytest.mark.parametrize("side,key", READ)
def test_a_dump_without_a_key_is_refused(tmp_path, side, key):
    a, b = dict(CLEAN), dict(CLEAN)
    del (a if side == "editable" else b)[key]
    r = _compare(tmp_path, a, b)
    assert r.returncode == 1, (side, key, r.stdout, r.stderr)
    assert "Traceback" not in r.stderr, r.stderr[-400:]
    line = [t for t in r.stdout.splitlines() if t.startswith("NG:") and key in t]
    assert line, r.stdout
    # which side, which key, and how to fix it. The side is read from the start of the line: the fix text names
    # tools/ci_wheel_check.py, so "wheel" is somewhere in every NG line (R2-regress-1).
    assert line[0].startswith("NG: %s 側" % side) and "--dump" in line[0], line


@pytest.mark.parametrize("value", [False, None, "yes", "true", 1, 0, [], {}])
def test_guide_present_passes_only_when_true(tmp_path, value):
    r = _compare(tmp_path, dict(CLEAN), dict(CLEAN, guide_present=value))
    assert r.returncode == 1, (value, r.stdout, r.stderr)
    assert "llms.txt" in r.stdout


# The lists whose items are problems, per side. The editable side reads failed_backends too (R2-regress-2).
LISTS = [("wheel", k) for k in ("catalogs_missing", "icons_missing", "unshipped_present", "failed_backends")] + \
        [("editable", "failed_backends")]


@pytest.mark.parametrize("side,key", LISTS)
@pytest.mark.parametrize("value", ["", None, {}, 0])
def test_a_list_of_missing_things_must_be_a_list(tmp_path, side, key, value):
    """An empty list passes (the control above); a value that is not a list is not read as "nothing missing"."""
    a, b = dict(CLEAN), dict(CLEAN)
    (a if side == "editable" else b)[key] = value
    r = _compare(tmp_path, a, b)
    assert r.returncode == 1, (side, key, value, r.stdout, r.stderr)
    out_lines = r.stdout.splitlines()
    assert out_lines, (side, key, value, r.stderr)   # any() over no lines is False, but say why
    assert any(t.startswith("NG: %s 側" % side) and key in t and "list" in t for t in out_lines), r.stdout


@pytest.mark.parametrize("value", [None, "yes", "true", 1, 0, [], {}])
def test_a_guide_present_that_is_not_a_bool_is_a_broken_dump(tmp_path, value):
    """--dump always writes a bool. Any other value means the dump is broken, so the fix is to write the dumps again,
    not to look at package-data (R2-failclosed-4). False keeps the package-data advice (next test)."""
    r = _compare(tmp_path, dict(CLEAN), dict(CLEAN, guide_present=value))
    assert r.returncode == 1 and "Traceback" not in r.stderr, (value, r.stdout, r.stderr)
    line = [t for t in r.stdout.splitlines() if t.startswith("NG:") and "guide_present" in t]
    assert len(line) == 1, r.stdout
    assert line[0].startswith("NG: wheel 側") and "bool" in line[0] and "--dump" in line[0], line
    assert "package-data" not in r.stdout, r.stdout


def test_a_wheel_without_the_guide_points_at_package_data(tmp_path):
    r = _compare(tmp_path, dict(CLEAN), dict(CLEAN, guide_present=False))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "llms.txt" in r.stdout and "package-data" in r.stdout and "bool" not in r.stdout, r.stdout


def test_a_list_with_items_is_still_refused(tmp_path):
    r = _compare(tmp_path, dict(CLEAN), dict(CLEAN, catalogs_missing=["OP_CATALOG.md"]))
    assert r.returncode == 1 and "OP_CATALOG.md" in r.stdout, r.stdout


@pytest.mark.parametrize("side", ["editable", "wheel"])
@pytest.mark.parametrize("value", [None, 5, "text", []], ids=["null", "number", "string", "list"])
def test_a_dump_that_is_not_an_object_is_refused(tmp_path, side, value):
    """A dump that is JSON but not an object gives one NG line that names the side and says so. With only ``[]``
    the test could not tell whether the branch was there: every key read as absent, so rc=1 and NG lines came
    anyway; null or 5 gave a TypeError traceback (R2-tests-3). The side is read from the start of the line, as in
    the key tests: "wheel" is in every NG line through the fix text (R2-tests-2)."""
    a, b = dict(CLEAN), dict(CLEAN)
    if side == "editable":
        a = value
    else:
        b = value
    r = _compare(tmp_path, a, b)
    assert r.returncode == 1 and "Traceback" not in r.stderr, (r.stdout, r.stderr)
    line = [t for t in r.stdout.splitlines() if t.startswith("NG:")]
    assert len(line) == 1, r.stdout
    assert line[0].startswith("NG: %s 側" % side) and "object" in line[0] and "--dump" in line[0], line


@pytest.mark.parametrize("side", ["editable", "wheel"])
@pytest.mark.parametrize("raw", [b'{"ops": [', b"", b"\xef\xbb\xbf{}"], ids=["truncated", "empty", "bom"])
def test_a_dump_that_is_not_json_is_a_verdict_not_a_traceback(tmp_path, side, raw):
    """A dump cut short, empty, or written with a BOM is refused with one NG line that names the side, the file
    and the fix, like a dump that is not an object (R2-failclosed-5)."""
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    pa.write_text(json.dumps(CLEAN), encoding="utf-8")
    pb.write_text(json.dumps(CLEAN), encoding="utf-8")
    (pa if side == "editable" else pb).write_bytes(raw)
    r = _run(tmp_path, "--compare", str(pa), str(pb))
    assert r.returncode == 1 and "Traceback" not in r.stderr, (r.stdout, r.stderr)
    line = [t for t in r.stdout.splitlines() if t.startswith("NG:")]
    assert len(line) == 1, r.stdout
    bad = pa if side == "editable" else pb
    assert line[0].startswith("NG: %s 側" % side) and str(bad) in line[0] and "--dump" in line[0], line


def test_the_ng_line_survives_a_cp932_pipe(tmp_path):
    """On a Japanese Windows, output sent to a pipe or a file is cp932, which has no U+2014 (the dash in the fix
    text). The NG line was lost to a UnicodeEncodeError (R2-failclosed-3). It is printed, and the gate stays shut."""
    pa, pb = tmp_path / "a.json", tmp_path / "b.json"
    pa.write_text(json.dumps(CLEAN), encoding="utf-8")
    b = dict(CLEAN)
    del b["guide_present"]
    pb.write_text(json.dumps(b), encoding="utf-8")
    r = subprocess.run([sys.executable, TOOL, "--compare", str(pa), str(pb)], capture_output=True, text=True,
                       encoding="cp932", errors="replace", timeout=600,
                       env=_env(tmp_path, PYTHONUTF8="0", PYTHONIOENCODING="cp932"))
    assert r.returncode == 1 and "Traceback" not in r.stderr, (r.stdout, r.stderr)
    line = [t for t in r.stdout.splitlines() if t.startswith("NG:")]
    assert len(line) == 1, r.stdout
    assert line[0].startswith("NG: wheel 側") and "guide_present" in line[0] and "--dump" in line[0], line


# ---- the side that makes guide_present: --dump's own detection of fullseye/llms.txt ------------------------------- #
# The child loads the tool from its file and runs _dump() with small stand-ins for the registry modules (fullseye,
# ops, ops3d, studio_assets), so the folder it inspects is a folder this test made. Nothing else is replaced.
_CHILD = r'''
import importlib.util, os, sys, types
tool, pkg, assets, out = sys.argv[1:5]
spec = importlib.util.spec_from_file_location("ci_wheel_check_under_test", tool)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
fs = types.ModuleType("fullseye")
fs.__file__ = os.path.join(pkg, "__init__.py")
fs.__version__ = "0.0.0"
fs.op_names = lambda: ["tb_%d" % i for i in range(100)] + ["hx_%d" % i for i in range(50)]
ops = types.ModuleType("ops")
ops.FAILED_BACKENDS = []
sa = types.ModuleType("studio_assets")
sa.__file__ = os.path.join(assets, "__init__.py")
sys.modules.update({"fullseye": fs, "ops": ops, "ops3d": types.ModuleType("ops3d"), "studio_assets": sa})
sys.exit(mod._dump(out))
'''


def _fake_install(base, guide):
    """A package folder with the catalogs and icons; ``guide`` = None (no llms.txt), b"" (empty) or the text."""
    pkg, assets = base / "fullseye", base / "studio_assets"
    pkg.mkdir(parents=True)
    assets.mkdir()
    for name in ("OP_CATALOG.md", "OP_CATALOG.en.md", "OP_CATALOG.zh.md"):
        (pkg / name).write_text("# catalog\n", encoding="utf-8")
    for name in ("fullseye.ico", "fullseye_256.png"):
        (assets / name).write_bytes(b"icon")
    if guide is not None:
        (pkg / "llms.txt").write_bytes(guide)
    return pkg, assets


def _dump(tmp_path, name, guide):
    pkg, assets = _fake_install(tmp_path / name, guide)
    out = tmp_path / (name + ".json")
    r = subprocess.run([sys.executable, "-c", _CHILD, TOOL, str(pkg), str(assets), str(out)], capture_output=True,
                       text=True, encoding="utf-8", timeout=600, env=_env(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _left_in_temp(tmp_path) == []          # --dump removes its folder too (R2-failclosed-6)
    return out, json.loads(out.read_text(encoding="utf-8"))


@pytest.mark.parametrize("guide,present", [(None, False), (b"", False), (b"# Fullseye\n> guide for agents\n", True)])
def test_dump_detects_the_agent_guide(tmp_path, guide, present):
    """no llms.txt / an empty llms.txt / a nonempty llms.txt -> guide_present False / False / True."""
    _out, data = _dump(tmp_path, "pkg", guide)
    assert data["guide_present"] is present, data
    assert data["catalogs_missing"] == [] and data["icons_missing"] == [], data   # the stand-in install is complete


def test_dumps_of_one_version_pass_and_a_missing_guide_is_refused(tmp_path):
    """Two dumps written by --dump of the same version pass --compare (the CI's `Wheel completeness` flow);
    a wheel dump whose folder has no llms.txt, or an empty one, is refused."""
    a, data_a = _dump(tmp_path, "editable", b"guide\n")
    b, _ = _dump(tmp_path, "wheel", b"guide\n")
    assert set(data_a) >= {k for _side, k in READ}, sorted(data_a)          # --dump writes every key that is read
    r = _run(tmp_path, "--compare", str(a), str(b))
    assert r.returncode == 0, r.stdout + r.stderr
    for name, guide in (("no_guide", None), ("empty_guide", b"")):
        c, _ = _dump(tmp_path, name, guide)
        r = _run(tmp_path, "--compare", str(a), str(c))
        assert r.returncode == 1 and "llms.txt" in r.stdout, (name, r.stdout, r.stderr)
