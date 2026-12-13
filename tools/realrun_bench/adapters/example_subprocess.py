# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Adapter: an implementation behind a subprocess, exchanging ``.npz`` run files.

Option ``cmd`` (default: ``examples/external_dense.py`` with this Python): the command; it
gets one argument, a JSON job file ``{"family", "op", "se", "r", "a", "b", "out"}`` whose
``a`` / ``b`` / ``out`` are exchange-format files (``rrb_exchange``).  ``prepare`` writes the
inputs; ``run`` starts the command and reads the output (both inside the timing).
"""
import json
import os
import shlex
import subprocess
import sys
import tempfile

import rrb_exchange as X

name = "subprocess"
threaded = False
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CMD = [sys.executable, os.path.join(_HERE, "examples", "external_dense.py")]
_TMP = tempfile.mkdtemp(prefix="rrbench_")


def split_command(cmd, windows=None):
    """Command string -> argv.  POSIX shell rules, except on Windows, where backslashes are
    path separators (``C:\\Python\\python.exe x.py``) and only double quotes group."""
    if windows is None:
        windows = os.name == "nt"
    if not windows:
        return shlex.split(cmd)
    lex = shlex.shlex(cmd, posix=True)
    lex.whitespace_split = True
    lex.escape = ""                 # no backslash escapes
    lex.quotes = '"'
    return list(lex)


def configure(cmd=None, label=None):
    global _CMD, name
    if cmd:
        _CMD = split_command(cmd)
    if label:
        name = label


def supports(case):
    return case.family in ("binary", "setop")


def prepare(case, inputs):
    job = {"family": case.family, "op": case.op, "se": case.params.get("se"),
           "r": case.params.get("r"), "a": os.path.join(_TMP, "a.npz"),
           "b": os.path.join(_TMP, "b.npz"), "out": os.path.join(_TMP, "out.npz")}
    X.save(job["a"], inputs.runs_a)
    if inputs.b is not None:
        X.save(job["b"], inputs.runs_b)
    path = os.path.join(_TMP, "job.json")
    with open(path, "w") as fh:
        json.dump(job, fh)
    return path, job["out"]


def run(p, case):
    subprocess.run(_CMD + [p[0]], check=True)
    return X.load(p[1])


def to_dense(result, case):
    return X.to_dense(result)
