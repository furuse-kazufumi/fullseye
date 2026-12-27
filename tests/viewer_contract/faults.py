# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Is the contract strict enough? Start the Python viewer with one deliberate mistake after the other (``faults.json``) and see which case notices it.

    python tests/viewer_contract/faults.py [--only NAME] [--jobs 3]
"""
from __future__ import annotations

import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import contract
import python_viewer


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", default="", help="only mistakes whose name matches this regular expression")
    parser.add_argument("--all", action="store_true", help="go on after the first case that notices the mistake (slow)")
    parser.add_argument("--jobs", type=int, default=1, help="so many viewers at the same time")
    args = parser.parse_args(argv)
    contract.START, contract.ANSWER = 40.0, 20.0                 # a mistake may be that no answer comes at all

    def one(fault):
        command = [sys.executable, str(contract.HERE / "python_viewer.py"), "--fault", fault["name"], "{endpoint}"]
        failed = [r for r in contract.run(command, tell=lambda _text: None, stop_early=not args.all) if r[2] == "failed"]
        started = not any("the viewer ended with" in r[3] or "does not listen" in r[3] for r in failed)      # a viewer that does not run proves nothing
        return fault, failed, started
    missed = 0
    with ThreadPoolExecutor(args.jobs) as pool:
        for fault, failed, started in pool.map(one, [f for f in python_viewer.faults().values() if re.search(args.only, f["name"])]):
            missed += not failed or not started
            print("| %s | %s | %s | %s |" % (fault["name"], fault["what"], "noticed" if failed and started else "NOT NOTICED" if started else "DID NOT RUN",
                                             "; ".join("%s: %s" % (f, name) for f, name, _, _ in failed[:3]) + (" and %d more" % (len(failed) - 3) if len(failed) > 3 else "")), flush=True)
    print("%d not noticed" % missed)
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
