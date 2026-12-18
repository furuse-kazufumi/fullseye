# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Adapter: the first version of fullseye's ``realrun`` package, in another checkout.

The first version has the same ``RunSet`` API as the current one, so this is the
``fullseye`` adapter with its own name and its own checkout:

    --impl fullseye_v1:root=DIR[,lib=PATH][,native=off]

* ``root`` -- checkout of the first version (default ``$RRBENCH_FULLSEYE_V1_ROOT``); the
  adapter reports itself unavailable without one;
* ``lib``  -- its compiled layer, if one was built (the first version loads
  ``build/realrun_native/librealrun_morph.so`` of its checkout by default and falls back to
  its numpy engines when there is none);
* ``native=off`` -- its numpy engines only.
"""
import importlib.util
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("rrb_fullseye_base_for_v1",
                                               os.path.join(_HERE, "fullseye.py"))
_base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_base)
_base.name = "fullseye_v1"
_ROOT = {"set": False}


def configure(root=None, native="auto", lib=None, label="fullseye_v1"):
    if root is None:
        root = os.environ.get("RRBENCH_FULLSEYE_V1_ROOT")
    _ROOT["set"] = root is not None
    if root is None:
        root = os.path.join(_HERE, "no-first-version-checkout")
    _base.configure(root=root, native=native, lib=lib, label=label)


def available():
    if not _ROOT["set"]:
        return False, "give root=DIR (or $RRBENCH_FULLSEYE_V1_ROOT): a first-version checkout"
    return _base.available()


def __getattr__(attr):
    # name, threaded, supports, prepare, run, to_dense, set_threads, describe
    return getattr(_base, attr)
