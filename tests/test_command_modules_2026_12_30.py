"""The commands load Fullseye's own modules from the installation; the person's other modules are still found (1.4.1)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = {
    "ops": ["-m", "fullseye", "ops", "--help"], "joined": ["-mfullseye", "--help"], "with flags": ["-u", "-X", "utf8", "-Bm", "fullseye", "--help"],
    "show": ["-m", "fullseye", "show", "--help"], "doctor": ["-m", "fullseye", "doctor", "--help"], "suggest": ["-m", "fullseye", "suggest", "--help"],
    "sdk": ["-m", "fullseye.sdk", "--help"], "rag_setup": ["-m", "fullseye.rag_setup", "--help"],
    "validation_kit": ["-m", "fullseye.validation_kit", "--help"],
}


def _run(cwd, arguments, path=ROOT):
    env = dict(os.environ, PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(path))
    env.pop("PYTHONSAFEPATH", None)
    return subprocess.run([sys.executable, *arguments], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600)


@pytest.mark.parametrize("entry", ENTRIES)
def test_no_command_reads_our_names_from_the_working_folder(tmp_path, entry):
    names = [p.stem for p in ROOT.glob("*.py") if p.stem not in ("setup", "conftest")]
    assert len(names) >= 400 and {"api", "imgevolve", "_data_kind"} <= set(names)
    planted, marker = tmp_path / "project", tmp_path / "marker.txt"
    planted.mkdir()
    for name in [*names, "numpy", "scipy"]:
        (planted / (name + ".py")).write_text("open(%r, 'a').write(__name__ + chr(10))\nraise ImportError('planted')\n" % str(marker), "utf-8")
    r = _run(planted, ENTRIES[entry])
    assert not marker.exists(), marker.read_text("utf-8")
    assert r.returncode == 0, r.stderr[-800:]


@pytest.mark.parametrize("module", ["fullseye", "fullseye.probe_of_a_test"])
def test_the_persons_other_modules_are_found_last(tmp_path, module):
    """The order that a command sees, asked by a copy of the package's start."""
    source = (ROOT / "fullseye" / "__init__.py").read_text("utf-8")
    start = source[:source.index("def _show_command")]
    package = tmp_path / "installed" / "fullseye"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(start, "utf-8")
    tell = "import sys, api, mine\nprint(api.WHERE, mine.WHERE)\n"
    for name in ("__main__", "probe_of_a_test"):
        (package / (name + ".py")).write_text(tell, "utf-8")
    (package.parent / "api.py").write_text("WHERE = 'installed'\n", "utf-8")
    project = tmp_path / "project"
    project.mkdir()
    for name in ("api", "mine"):
        (project / (name + ".py")).write_text("WHERE = 'project'\n", "utf-8")
    r = _run(project, ["-m", module], package.parent)
    assert r.stdout.split() == ["installed", "project"], r.stderr[-500:]
    # a program of the person that imports the package keeps the order of Python: its own api stays its own
    (project / "program.py").write_text("import fullseye\n" + tell, "utf-8")
    for start_it in (["program.py", "-m", "fullseye"], ["-m", "program"]):
        r = _run(project, start_it, package.parent)
        assert r.stdout.split() == ["project", "project"], r.stderr[-500:]
    # a checkout started from its own folder
    (package.parent / "mine.py").write_text("WHERE = 'tree'\n", "utf-8")
    assert _run(package.parent, ["-m", module], project).stdout.split() == ["installed", "tree"]
