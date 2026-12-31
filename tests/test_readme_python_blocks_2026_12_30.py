"""The examples of README.md run as they are written. / README の例は、写しただけで動く。

Every Python block is copied into an empty folder and run in a new process, with every warning an error. Until 1.4.3 three
blocks were allowed to lean on names and files that the page did not show, because the test handed them over; a reader who
copied them got a NameError. Now a block makes its own small data, and nothing is handed over. ``LEFT_OUT`` is the only way
past the test: the first line of the block, and why it cannot run here.
"""
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: first line of code after the imports -> why the block cannot run in this test
LEFT_OUT: dict[str, str] = {}


def _blocks(language="python"):
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    return re.findall(r"^```%s\n(.*?)^```" % language, text, re.M | re.S)


def _first(block):
    """The first line of code that is not an import, without its comment. / import でない最初の行(注を除く)。"""
    lines = (line.split("  #")[0].rstrip() for line in block.splitlines())
    return next(line for line in lines if line and not line.startswith(("import ", "from ", "#")))


def _run(arguments, folder):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1", "QT_QPA_PLATFORM": "offscreen"}
    return subprocess.run([sys.executable, *arguments], cwd=folder, env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def test_the_blocks_are_found_and_every_exception_is_still_there():
    firsts = [_first(b) for b in _blocks()]
    assert len(firsts) >= 4 and len(set(firsts)) == len(firsts)
    assert set(LEFT_OUT) <= set(firsts), "LEFT_OUT names a block that README.md does not have"
    assert all(LEFT_OUT.values()) and len(firsts) - len(LEFT_OUT) >= 4


@pytest.mark.parametrize("number", range(len(_blocks())))
def test_a_block_runs_in_an_empty_folder_without_a_warning(number, tmp_path):
    block = _blocks()[number]
    if _first(block) in LEFT_OUT:
        pytest.skip(LEFT_OUT[_first(block)])
    if "read_frames(" in block:
        pytest.importorskip("PIL")
    (tmp_path / "block.py").write_text(block + "\nimport fullseye\nassert not fullseye.fallbacks(), fullseye.fallbacks()\n",
                                       encoding="utf-8")
    done = _run(["-W", "error", "block.py"], tmp_path)
    assert done.returncode == 0, "%s\n%s" % (block, done.stderr[-1500:])
    assert done.stderr == "", done.stderr[-1500:]


def test_the_command_line_examples_run_one_after_another_in_an_empty_folder(tmp_path):
    pytest.importorskip("PIL")
    blocks = [b for b in _blocks("bash") if "python -m fullseye apply" in b]
    assert len(blocks) == 1
    commands = [shlex.split(line, comments=True) for line in blocks[0].splitlines()]
    assert len(commands) >= 5 and all(c[0] == "python" for c in commands)
    for command in commands:
        done = _run(command[1:], tmp_path)
        assert done.returncode == 0, "%s\n%s" % (command, (done.stdout + done.stderr)[-1500:])
    assert (tmp_path / "out.png").stat().st_size > 0


def test_the_repository_scripts_are_shown_for_every_system():
    """The three scripts exist, and are started in a way that works outside Windows too. / Windows だけの書き方にしない。"""
    blocks = [b for b in _blocks("bash") if "baseline.py" in b]
    assert len(blocks) == 1
    commands = [shlex.split(line, comments=True) for line in blocks[0].splitlines()]
    assert [c[:2] for c in commands] == [["python", name] for name in ("baseline.py", "evolve.py", "robust.py")]
    for command in commands:
        assert (ROOT / command[1]).is_file()
        done = _run([str(ROOT / command[1]), "--help"], ROOT)
        assert done.returncode == 0 and all(flag in done.stdout for flag in command if flag.startswith("--")), done.stderr[-800:]
