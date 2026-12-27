"""Built packages do not belong in the repository (two of 1.1.1 lay in ``dist_fix6/`` until 1.3.7)."""
from __future__ import annotations

import os
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_no_wheel_or_source_archive_is_tracked():
    if not os.path.exists(os.path.join(ROOT, ".git")):
        pytest.skip("not a git checkout")
    run = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True)
    if run.returncode:
        pytest.skip("git does not list the files: " + run.stderr.decode(errors="replace").strip())
    files = run.stdout.decode("utf-8").split("\0")
    assert len(files) > 1000                                      # the list is the one of the whole tree
    built = [f for f in files if f.lower().endswith((".whl", ".tar.gz")) or f.startswith("dist")]
    assert built == []
