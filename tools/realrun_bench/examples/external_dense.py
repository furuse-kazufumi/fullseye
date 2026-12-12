#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Stand-in for an external implementation behind a subprocess.

    external_dense.py JOB.json

The job file names the operation, its parameters and the input / output ``.npz`` files
(see ``adapters/example_subprocess.py``).  Here the work is done with dense numpy; a real
external implementation would read the same files in its own language.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import rrb_exchange as X  # noqa: E402
import rrb_reference as REF  # noqa: E402


def main(path):
    with open(path) as fh:
        job = json.load(fh)
    a = X.to_dense(X.load(job["a"]))
    if job["family"] == "binary":
        out = REF.binary_op(a, job["op"], job["se"], job["r"])
    else:
        b = X.to_dense(X.load(job["b"]))
        out = REF.setop(a, b, job["op"])
    X.save(job["out"], X.from_dense(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
